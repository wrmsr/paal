"""
Attribute reads, typed. Where the owner's type is known or profiled - or the owner is a class, itself - and what it
has of the name is planned, the read is guards and a load, or guards and no load at all: a method is the function
(its instance beside it, for the call), a class's constant is the constant.

Every guard leaves to the interpreter at the read, which makes it itself: whatever the program has done to its
classes since the plan was made, it sees what the interpreter shows.
"""
import sys
import types
import typing as ta

from ... import _rt
from ...bytecode.decoding import DecodedInstr
from ...utils import dataclasses as dc
from ..ir.ops import MEMBER_FLOAT_KINDS
from ..ir.ops import MEMBER_INT_KINDS
from ..ir.ops import MEMBER_LOAD_LEAVES
from ..ir.ops import CallGetter
from ..ir.ops import CheckBreaker
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardIs
from ..ir.ops import GuardNoDict
from ..ir.ops import GuardType
from ..ir.ops import GuardUnshadowed
from ..ir.ops import GuardVersionSet
from ..ir.ops import IsSame
from ..ir.ops import IsTypeVersion
from ..ir.ops import LoadClass
from ..ir.ops import LoadField
from ..ir.ops import LoadGetSet
from ..ir.ops import LoadMember
from ..ir.ops import LoadTupleItem
from ..ir.ops import LoadTypeName
from ..ir.ops import MakeBoundMethod
from ..ir.ops import Null
from ..ir.ops import ReadGlobal
from ..ir.ops import TypeOf
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualTuple
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.values import Phi
from ..ir.values import Value
from .attrspecial import SpecialAttrRules
from .attrstore import AttributeStoreRules
from .attrstore import can_unbox_for_member  # noqa: F401
from .attrstore import unbox_for_member  # noqa: F401
from .inlining.common import LiftInstrFn
from .plans import FieldPlan
from .plans import plan_class_attr
from .plans import plan_class_member
from .plans import plan_class_value
from .plans import plan_field
from .plans import plan_getset
from .plans import plan_member
from .plans import plan_method
from .plans import plan_method_behind_dict
from .plans import plan_own_value
from .plans import plan_property
from .rules import Lifting
from .subtypes import plan_subtype_load
from .tracking import Entry
from .tracking import TypeFact
from .tracking import fixed_type
from .tracking import is_definition


if ta.TYPE_CHECKING:
    from .inlining.core import Splicer


##


# BINARY_OP's oparg for `x[i]` (NB_SUBSCR)
_SUBSCR = 26
_OBJECT_CLASS_DESCR = object.__dict__['__class__']
_METHOD_DESCRIPTOR_FLAG = 1 << 17  # Py_TPFLAGS_METHOD_DESCRIPTOR


def _member_rep(kind: str) -> Rep:
    if kind in MEMBER_INT_KINDS:
        return Rep.INT
    if kind in MEMBER_FLOAT_KINDS:
        return Rep.FLOAT
    return Rep.BOOL


def _member_py_type(kind: str) -> type:
    if kind in MEMBER_INT_KINDS:
        return int
    if kind in MEMBER_FLOAT_KINDS:
        return float
    return bool


def _uses_object_class(cls: type) -> bool:
    """Whether `obj.__class__` on an exact instance of `cls` resolves directly to `object.__class__` (i.e. `cls`)."""

    for k in cls.__mro__:
        d = k.__dict__
        if k is not object and ('__getattribute__' in d or '__getattr__' in d):
            return False
        if '__class__' in d:
            return d['__class__'] is _OBJECT_CLASS_DESCR

    return False


def _one_parameter(code: types.CodeType) -> bool:
    # CO_OPTIMIZED alone of (CO_OPTIMIZED, CO_VARARGS, CO_VARKEYWORDS); not a generator or a coroutine; one
    # positional parameter and no keyword-only ones (paal.sites.attributes.plan_property_calls' test)
    return (
        (code.co_flags & 0x0D) == 0x01 and not (code.co_flags & 0x2A0) and
        code.co_argcount == 1 and not code.co_kwonlyargcount
    )


class AttributeRules:
    def __init__(self, lifting: Lifting, splicer: Splicer) -> None:
        super().__init__()

        self._l = lifting
        self._splicer = splicer
        self._special = SpecialAttrRules(lifting, splicer)
        self._stores = AttributeStoreRules(lifting, splicer)

    def load(self, instr: DecodedInstr, lift_instr: LiftInstrFn) -> bool:
        """LOAD_ATTR, either form."""

        lf = self._l
        st = lf.state
        owner = st.stack[-1]
        name = lf.code.co_names[instr.oparg >> 1]
        if (
                owner.value.rep is Rep.INT and
                (instr.oparg & 1) and
                name in ('bit_length', 'bit_count') and
                not lf.observed
        ):
            method = getattr(int, name)
            lf.pin(method)
            st.stack[-1] = Entry(lf.emit(self._l.arena.alloc(Const, obj=method, type=type(method))))
            st.stack.append(owner)
            return True

        if owner.value.rep is not Rep.REF or owner.local is not None:
            return False
        if isinstance(owner.value, (VirtualTuple, VirtualEmptyDict)):
            owner = st.stack[-1] = lf.as_object(owner)

        v = owner.value
        if isinstance(v, Const) and type(v.obj) is types.ModuleType:
            return self._off_module(instr, name, v.obj)

        # the owner is a class, itself: known to be (a constant), or seen to be and asked
        if isinstance(v, Const) and isinstance(v.obj, type):
            if self._off_class(instr, owner, name, v.obj, known=True):
                if lf.inline is not None and lf.profile.receiver(instr.offset) is None:
                    lf.inline.monomorphized = True
                return True

            return False

        itself = lf.profile.receiver(instr.offset)
        if itself is not None:
            return self._off_class(instr, owner, name, itself, known=False)

        poly_classes = lf.profile.receiver_classes(instr.offset)
        if poly_classes is not None:
            if self._polymorphic_class(instr, owner, name, poly_classes):
                return True

        known = lf.known_type(v)
        seen = lf.profile.operand_types(instr.offset)
        cls = known if known is not None else seen[0] if seen else None
        if cls is None:
            if name == '__class__' and not (instr.oparg & 1) and lf.paired_null(instr) is None:
                res = lf.emit(self._l.arena.alloc(LoadClass, args=[v], state=lf.frame_state(instr)))
                st.stack[-1] = Entry(res, owned=True)
                if owner.owned:
                    lf.release(instr, [v])
                return True

            if (
                    name in ('__name__', '__qualname__') and not (instr.oparg & 1) and
                    lf.paired_null(instr) is None and isinstance(v, TypeOf) and
                    (tver := _rt.type_version(type))
            ):
                lf.guard_type(v, type, tver, lf.frame_state(instr))
                res = lf.emit(self._l.arena.alloc(LoadTypeName, args=[v], qualname=(name == '__qualname__')))
                st.stack[-1] = Entry(res, owned=True)
                if owner.owned:
                    lf.release(instr, [v])
                return True

            poly = lf.profile.receiver_types(instr.offset)
            samples = lf.profile.receiver_sample_types(instr.offset)
            if samples is not None and self._subtype_load(instr, owner, name, samples, allow_method=poly is None):
                return True
            if poly is not None:
                return self._polymorphic(instr, owner, name, poly, lift_instr)
            hint_cls = lf.hint_type(v)
            if hint_cls is not None:
                return self._off_instance(instr, owner, name, hint_cls, lift_instr)
            return False

        if (
                cls is type and
                name in ('__name__', '__qualname__') and
                not (instr.oparg & 1) and
                lf.paired_null(instr) is None and
                (tver := _rt.type_version(type))
        ):
            lf.guard_type(v, type, tver, lf.frame_state(instr))
            res = lf.emit(self._l.arena.alloc(LoadTypeName, args=[v], qualname=(name == '__qualname__')))
            st.stack[-1] = Entry(res, owned=True)
            if owner.owned:
                lf.release(instr, [v])
            return True

        if not self._off_instance(instr, owner, name, cls, lift_instr):
            return False
        if lf.inline is not None and known is not None and (not seen or seen[0] is None):
            lf.inline.monomorphized = True
        return True

    def _polymorphic_class(self, instr: DecodedInstr, owner: Entry, name: str, classes: tuple[type, ...]) -> bool:
        """Polymorphic inline cache (2 to 6 classes) for `cls.attr` when Receivers recorded distinct class objects."""

        if len(classes) < 2 or len(set(classes)) != len(classes):
            return False
        lf = self._l
        method_form = bool(instr.oparg & 1)
        null = None if method_form else lf.paired_null(instr)
        use_paired_null = (
            null is not None and
            all(plan_class_member(c, name) is not None for c in classes)
        )
        owner_v = owner.value

        arms: list[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]] = []
        last_i = len(classes) - 1
        for i, cls in enumerate(classes):
            def make_cond(c: type = cls) -> Value:
                lf.pin(c)
                return lf.emit(self._l.arena.alloc(
                    IsSame, args=[owner_v, lf.emit(self._l.arena.alloc(Const, obj=c, type=type))],
                ))

            def run_arm(c: type = cls, checked: bool = i < last_i) -> bool:
                return self._off_class(
                    instr,
                    lf.state.stack[-1],
                    name,
                    c,
                    known=checked,
                    allow_paired_null=use_paired_null,
                    skip_paired_null=False,
                )

            arms.append((make_cond if i < last_i else None, run_arm, f'cls {cls.__name__}'))

        if not self._splicer.split_polymorphic(arms, join_note='cls attr join'):
            return False
        if use_paired_null and null is not None:
            lf.skip(null)
        return True

    def _polymorphic(
            self,
            instr: DecodedInstr,
            owner: Entry,
            name: str,
            classes: tuple[type, ...],
            lift_instr: LiftInstrFn,
    ) -> bool:
        """Polymorphic inline cache (2 to 4 types) for LOAD_ATTR when Receivers recorded distinct instance types."""

        if len(classes) < 2 or len(set(classes)) != len(classes):
            return False
        versions = tuple(_rt.type_version(c) for c in classes)
        if not all(versions):
            return False
        lf = self._l
        method_form = bool(instr.oparg & 1)
        null = None if method_form else lf.paired_null(instr)
        use_paired_null = (
            null is not None and
            all(
                plan_method(c, name) is not None or plan_method_behind_dict(c, name) is not None
                for c in classes
            )
        )
        owner_v = owner.value

        arms: list[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]] = []
        last_i = len(classes) - 1
        for i, (cls, ver) in enumerate(zip(classes, versions)):
            def make_cond(c: type = cls, v: int = ver) -> Value:
                lf.pin(c)
                return lf.emit(self._l.arena.alloc(IsTypeVersion, args=[owner_v], cls=c, version=v))

            def run_arm(c: type = cls, v: int = ver, checked: bool = i < last_i) -> bool:
                if checked:
                    lf.state.types[owner_v] = TypeFact(c, v)
                return self._off_instance(
                    instr,
                    lf.state.stack[-1],
                    name,
                    c,
                    lift_instr,
                    allow_paired_null=use_paired_null,
                    skip_paired_null=False,
                )

            arms.append((make_cond if i < last_i else None, run_arm, f'attr {cls.__name__}'))

        if not self._splicer.split_polymorphic(arms, join_note='attr join'):
            return False
        if use_paired_null and null is not None:
            lf.skip(null)

        if method_form or use_paired_null:
            fn_val = lf.state.stack[-2].value
            if (
                    isinstance(fn_val, Phi) and len(fn_val.incoming) == len(classes) and
                    all(isinstance(c, Const) for c in fn_val.incoming)
            ):
                lf.state.poly_types[fn_val] = tuple(
                    (c.obj, owner_v, TypeFact(cls, ver))
                    for c, cls, ver in zip(fn_val.incoming, classes, versions)
                    if isinstance(c, Const)
                )

        return True

    def _subtype_load(
            self,
            instr: DecodedInstr,
            owner: Entry,
            name: str,
            samples: tuple[type, ...],
            *,
            allow_method: bool,
    ) -> bool:
        """
        Base-class `GuardVersionSet` load for polymorphic/megamorphic `__slots__`, primitive `PyMemberDef`,
        or megamorphic unshadowable inherited methods sharing a common base class.
        """

        lf = self._l
        st = lf.state
        method_form = bool(instr.oparg & 1)
        null = None if method_form else lf.paired_null(instr)
        can_method = allow_method and (method_form or null is not None)
        sp = plan_subtype_load(samples, name, allow_method=can_method)
        if sp is None:
            return False
        if sp.kind == 'member' and method_form:
            return False

        state = lf.frame_state(instr)
        v = owner.value
        lf.pin(sp.base)
        lf.emit(self._l.arena.alloc(
            GuardVersionSet,
            base=sp.base,
            attr=name,
            kind=sp.kind,
            offset=sp.offset,
            member_kind=sp.member_kind,
            method_func=sp.method_func,
            versions=sp.versions,
            mask=sp.mask,
            args=[v],
            state=state,
        ))
        if sp.kind == 'member':
            val = lf.emit(self._l.arena.alloc(
                LoadMember,
                args=[v],
                offset=sp.offset,
                kind=sp.member_kind,
                attr=name,
                cls=sp.base,
                rep=_member_rep(sp.member_kind),
                state=state if sp.member_kind in MEMBER_LOAD_LEAVES else None,
            ))
            st.stack[-1] = Entry(val)
            if owner.owned:
                lf.release(instr, [v])
            return True

        if sp.kind == 'slot':
            lf.pin(name)
            val = lf.emit(self._l.arena.alloc(
                LoadField,
                args=[v],
                offset=sp.offset,
                valid_offset=0,
                attr=name,
                cls=sp.base,
                state=state,
            ))
            st.stack[-1] = Entry(val, owned=True)
            if method_form:
                st.stack.append(Entry(lf.emit(self._l.arena.alloc(Null))))
            if owner.owned:
                lf.release(instr, [v])
            return True

        lf.pin(sp.method_func)
        st.stack[-1] = Entry(lf.emit(self._l.arena.alloc(Const, obj=sp.method_func, type=fixed_type(sp.method_func))))
        st.stack.append(owner)
        if null is not None:
            lf.skip(null)
        return True

    # a module

    def _off_module(self, instr: DecodedInstr, name: str, module: types.ModuleType) -> bool:
        """
        A name read off a module that is itself a constant here - `check.state`, `os.path`: the module's dict is
        the module's for good, so the name is read as a global of that dict is. A definition is a guard on the
        name's watched cell and the object as a constant (a function so read is one a call can splice); anything
        else is the value from the cell. Only a name the dict has now: one it lacks is the module's `__getattr__`'s,
        or an error, and the interpreter's either way.
        """

        lf = self._l
        st = lf.state
        names = module.__dict__
        if type(names) is not dict or name not in names or not _rt.global_watch_available():
            return False
        found = names[name]
        if type(found) is types.LazyImportType:
            return False
        state = lf.frame_state(instr)
        if is_definition(found):
            lf.emit(self._l.arena.alloc(
                GuardGlobal,
                global_name=name,
                obj=found,
                globals=names,
                builtins=names,
                state=state,
            ))
            lf.pin(found)
            value = Entry(lf.emit(self._l.arena.alloc(Const, obj=found, type=fixed_type(found))))
        else:
            read = lf.emit(self._l.arena.alloc(
                ReadGlobal,
                global_name=name,
                globals=names,
                builtins=names,
                own=False,
                state=state,
            ))
            value = Entry(read, owned=True)

        lf.pin(module)
        st.stack[-1] = value  # (the module was a constant: nothing of it to give up)
        if instr.oparg & 1:
            st.stack.append(Entry(lf.emit(self._l.arena.alloc(Null))))
        return True

    # a class, itself

    def _guard_class(
            self,
            owner: Value,
            cls: type,
            version: int,
            meta_version: int,
            state: FrameState,
            *,
            known: bool,
    ) -> None:
        lf = self._l
        if not known:
            lf.emit(self._l.arena.alloc(GuardIs, args=[owner], obj=cls, state=state))
            lf.pin(cls)

        lf.emit(self._l.arena.alloc(GuardClassVersion, args=[owner], version=version, state=state))
        if meta_version:
            # (a metaclass other than `type`: it has nothing of the name while it is as it was)
            lf.guard_type(owner, type(cls), meta_version, state)

    def _off_class(
            self,
            instr: DecodedInstr,
            owner: Entry,
            name: str,
            cls: type,
            *,
            known: bool,
            allow_paired_null: bool = True,
            skip_paired_null: bool = True,
    ) -> bool:
        lf = self._l
        st = lf.state
        method_form = bool(instr.oparg & 1)
        null = None if (method_form or not allow_paired_null) else lf.paired_null(instr)
        state = lf.frame_state(instr)

        if method_form or null is not None:
            # for a call: (what the class has, the class or nothing)
            member = plan_class_member(cls, name)
            if member is not None:
                self._guard_class(owner.value, cls, member.version, member.meta_version, state, known=known)
                lf.pin(member.member)
                func = lf.emit(self._l.arena.alloc(Const, obj=member.member, type=fixed_type(member.member)))
                st.stack[-1] = Entry(func)
                if null is not None and skip_paired_null:
                    lf.skip(null)

                if member.bound:
                    st.stack.append(owner)  # (a classmethod's function, and the class)
                else:
                    st.stack.append(Entry(lf.emit(self._l.arena.alloc(Null))))
                    if owner.owned:
                        lf.release(instr, [owner.value], then=lf.after(null) if null is not None else None)

                return True

            if name == '__new__' and type(cls) is type and (ver := _rt.type_version(cls)):
                found_new: object = None
                for k in cls.__mro__:
                    if '__new__' in k.__dict__:
                        found_new = k.__dict__['__new__']
                        break
                if found_new is object.__new__:
                    self._guard_class(owner.value, cls, ver, 0, state, known=known)
                    lf.pin(object.__new__)
                    func = lf.emit(self._l.arena.alloc(Const, obj=object.__new__, type=fixed_type(object.__new__)))
                    st.stack[-1] = Entry(func)
                    if null is not None and skip_paired_null:
                        lf.skip(null)
                    st.stack.append(Entry(lf.emit(self._l.arena.alloc(Null))))
                    if owner.owned:
                        lf.release(instr, [owner.value], then=lf.after(null) if null is not None else None)
                    return True

            if method_form:
                return False

        attr = plan_class_attr(cls, name)
        if attr is None:
            return False
        self._guard_class(owner.value, cls, attr.version, attr.meta_version, state, known=known)
        lf.pin(attr.value)
        if attr.value_version:
            # (the value's own type, where that can change: given a `__get__`, the read would be its to answer)
            held = lf.emit(self._l.arena.alloc(Const, obj=attr.value))
            lf.emit(self._l.arena.alloc(
                GuardType,
                args=[held],
                cls=type(attr.value),
                version=attr.value_version,
                state=state,
            ))
            lf.pin(type(attr.value))

        st.stack[-1] = Entry(lf.emit(self._l.arena.alloc(Const, obj=attr.value, type=fixed_type(attr.value))))
        if owner.owned:
            lf.release(instr, [owner.value])
        return True

    # an instance

    def _field(
            self,
            instr: DecodedInstr,
            owner: Value,
            cls: type,
            name: str,
            field: FieldPlan,
            state: FrameState,
            *,
            cold_attr: str = '',
            cold_method_form: bool = False,
            cold_next_offset: int = -1,
    ) -> Value:
        lf = self._l
        lf.guard_type(owner, cls, field.version, state)
        if field.default_version:
            # What the class has of the name, behind the instance's own value, is of a type that can change: given
            # a `__set__` it would win over the instance's value. Its type is held to the version it was planned at.
            held = lf.emit(self._l.arena.alloc(Const, obj=field.default))
            lf.emit(self._l.arena.alloc(
                GuardType,
                args=[held],
                cls=type(field.default),
                version=field.default_version,
                state=state,
            ))
            lf.pin(field.default)
            lf.pin(type(field.default))

        if field.tuple_index >= 0:
            return lf.emit(self._l.arena.alloc(LoadTupleItem, args=[owner], index=field.tuple_index, state=state))
        if field.fallback:
            lf.pin(field.default)
        if cold_attr:
            lf.pin(cold_attr)
        use_md = bool(field.valid_offset) and lf.use_managed_dict(instr, cls)
        attr = name if use_md else ''
        if attr:
            lf.pin(attr)

        # an instance value with nothing of the name on the class, read under `except AttributeError: pass` - a
        # value made on first use and kept: its absence is the handler's body, entered with no exception made
        landing = lf.landing(instr, state) if not field.has_default and field.valid_offset else None
        return lf.emit(self._l.arena.alloc(
            LoadField,
            args=[owner],
            offset=field.offset,
            valid_offset=field.valid_offset,
            attr=attr,
            managed_dict=use_md,
            has_default=field.fallback,
            default=field.default if field.fallback else None,
            landing=landing,
            cold_attr=cold_attr,
            cold_instr=instr if cold_attr else None,
            cold_method_form=cold_method_form,
            cold_next_offset=cold_next_offset,
            state=state,
        ))

    def _off_instance_method(
            self,
            instr: DecodedInstr,
            owner: Entry,
            name: str,
            cls: type,
            state: FrameState,
            null: DecodedInstr | None,
            skip_paired_null: bool,
    ) -> bool:
        lf = self._l
        st = lf.state
        # for a call: (what the type has, the owner) - the callable and its first argument, no bound method made
        method = plan_method(cls, name)
        if method is not None:
            lf.guard_type(owner.value, cls, method.version, state)
            if method.keys_version:
                use_md = lf.use_managed_dict(instr, cls)
                if use_md:
                    lf.pin(name)
                lf.emit(lf.arena.alloc(
                    GuardUnshadowed,
                    args=[owner.value],
                    cls=cls,
                    keys_version=method.keys_version,
                    valid_offset=method.valid_offset,
                    attr=name,
                    managed_dict=use_md,
                    state=state,
                ))

            lf.pin(method.member)
            st.stack[-1] = Entry(lf.emit(lf.arena.alloc(
                Const, obj=method.member, type=fixed_type(method.member),
            )))
            if method.bound_cls is not None:
                lf.pin(method.bound_cls)
                st.stack.append(Entry(lf.emit(lf.arena.alloc(
                    Const, obj=method.bound_cls, type=fixed_type(method.bound_cls),
                ))))
                if owner.owned:
                    lf.release(instr, [owner.value], then=lf.after(null) if null is not None else None)
            else:
                st.stack.append(owner)

            if null is not None and skip_paired_null:
                lf.skip(null)
            return True

        lazy = plan_method_behind_dict(cls, name)
        if lazy is not None:
            # (a type whose instances get a dict on first use - `io.StringIO`: the type's method, while the
            # instance has none)
            lf.guard_type(owner.value, cls, lazy.version, state)
            lf.emit(lf.arena.alloc(GuardNoDict, args=[owner.value], offset=lazy.dict_offset, state=state))
            lf.pin(lazy.member)
            st.stack[-1] = Entry(lf.emit(lf.arena.alloc(Const, obj=lazy.member, type=fixed_type(lazy.member))))
            st.stack.append(owner)
            if null is not None and skip_paired_null:
                lf.skip(null)
            return True

        return False

    def _off_instance_property(
            self,
            instr: DecodedInstr,
            owner: Entry,
            cls: type,
            prop: ta.Any,
            state: FrameState,
            method_form: bool,
            lift_instr: LiftInstrFn,
    ) -> bool:
        lf = self._l
        # a property: the getter's body, in place of the read (docs/79) - a call of the getter with the
        # owner, which the read's one stack entry is
        if not lf.can_call_out(instr):
            return False
        guard_prop = (
            (prop.prop_obj, prop.prop_version, prop.fget_offset, prop.fget_valid_offset, prop.getter)
            if prop.prop_obj is not None else None
        )
        if self._splicer.splice(
            instr,
            prop.getter,
            1,
            1,
            lift_instr=lift_instr,
            guard_self=(owner.value, cls, prop.version),
            guard_prop=guard_prop,
        ):
            lf.pin(cls)
            if method_form:
                lf.state.stack.append(Entry(lf.emit(lf.arena.alloc(Null))))
            return True

        if prop.prop_obj is not None:
            return False

        # ... or, a body that is not spliced, the getter called - with the owner, which its stack entry is, and
        # no detour through the descriptor (docs/82: CPython's LOAD_ATTR_PROPERTY). A getter of one parameter
        # and nothing to bind, whose code has a state to be entered through.
        # (the plain form only: in the method form a NULL goes on top of the result, which the frame does not
        # have when what ran is asked after - that read stays the instruction it is)
        code = prop.getter.__code__
        entered = _rt.code_state_addr(code) if _one_parameter(code) and not method_form else 0
        if not entered:
            return False
        lf.guard_type(owner.value, cls, prop.version, state)
        lf.call_out()
        st = lf.state
        owner_entry = st.stack[-1]
        then = lf.after(instr)
        result = lf.emit(lf.arena.alloc(
            CallGetter,
            args=[owner_entry.value],
            instr=instr,
            func_addr=id(prop.getter),
            state_addr=entered,
            state=lf.frame_state(instr, next_instr=then),
            observed=lf.observed,
        ))
        st.stack[-1] = Entry(result, owned=True)
        for kept in (cls, prop.getter, code):
            lf.pin(kept)

        if lf.inline is not None:
            if owner_entry.owned and owner_entry.value.rep is Rep.REF:
                lf.release(instr, [owner_entry.value])
        else:
            lf.emit(lf.arena.alloc(CheckBreaker, instr=instr, state=lf.frame_state(then)))

        lf.ran_python(then)
        return True

    def _off_instance_field(
            self,
            instr: DecodedInstr,
            owner: Entry,
            name: str,
            cls: type,
            field: FieldPlan,
            state: FrameState,
            method_form: bool,
    ) -> bool:
        lf = self._l
        st = lf.state
        # Non-data descriptor on the class (e.g. `@cached_property`, `@dispatch.method(instance_cache=True)`):
        # on first access per instance the inline slot is NULL; call `PyObject_GetAttr` on a cold side path so
        # fresh instances populate the cache without triggering deopt storms.
        use_cold = (
            field.has_default and
            not field.fallback and
            field.valid_offset > 0 and
            field.tuple_index < 0 and
            not lf.observed and
            lf.inline is None and
            not (type(field.default).__flags__ & _METHOD_DESCRIPTOR_FLAG)
        )
        value = self._field(
            instr,
            owner.value,
            cls,
            name,
            field,
            state,
            cold_attr=name if use_cold else '',
            cold_method_form=method_form if use_cold else False,
            cold_next_offset=lf.after(instr).resume_offset if use_cold else -1,
        )
        if (
            lf.inline is not None and
            isinstance(owner.value, Const) and
            type(owner.value.obj) is cls and
            not field.has_default
        ):
            try:
                cur = object.__getattribute__(owner.value.obj, name)
            except AttributeError:
                cur = None

            if (
                cur is not None and
                (
                    is_definition(cur) or
                    (
                        not method_form and
                        (nxt := lf.next_in_block(instr)) is not None and
                        nxt.opinfo.name == 'LOAD_ATTR'
                    )
                )
            ):
                lf.emit(lf.arena.alloc(
                    GuardIs,
                    args=[value],
                    obj=cur,
                    state=dc.replace(state, drops=(*state.drops, value)),
                ))
                lf.pin(cur)
                lf.emit(lf.arena.alloc(Close, args=[value]))
                lf.inline.monomorphized = True
                st.stack[-1] = Entry(lf.emit(lf.arena.alloc(Const, obj=cur, type=fixed_type(cur))))
                if method_form:
                    st.stack.append(Entry(lf.emit(lf.arena.alloc(Null))))
                return True

        if use_cold:
            st.clear_types()
        st.stack[-1] = Entry(value, owned=True)
        if method_form:
            st.stack.append(Entry(lf.emit(lf.arena.alloc(Null))))
        if owner.owned:
            lf.release(instr, [owner.value])
        return True

    def _off_instance_shared(
            self,
            instr: DecodedInstr,
            owner: Entry,
            name: str,
            cls: type,
            shared: ta.Any,
            state: FrameState,
            method_form: bool,
    ) -> bool:
        lf = self._l
        st = lf.state
        # a plain value the class has, which no instance has one of its own over: `self.LIMIT`, `self.Nested(...)`
        lf.guard_type(owner.value, cls, shared.version, state)
        lf.pin(shared.value)
        if shared.value_version:
            held = lf.emit(lf.arena.alloc(Const, obj=shared.value))
            lf.emit(lf.arena.alloc(
                GuardType,
                args=[held],
                cls=type(shared.value),
                version=shared.value_version,
                state=state,
            ))
            lf.pin(type(shared.value))

        if shared.keys_version and lf.use_managed_dict(instr, cls):
            # Materialized `__dict__` (`valid == 0`) may hold an instance value shadowing the class default:
            # probe the managed dict via `ll_load_managed_dict` with `shared.value` as fallback (0 deopts!).
            lf.pin(name)
            lf.pin(cls)
            got = lf.emit(lf.arena.alloc(
                LoadField,
                args=[owner.value],
                offset=0,
                valid_offset=shared.valid_offset,
                attr=name,
                managed_dict=True,
                has_default=True,
                default=shared.value,
                keys_version=shared.keys_version,
                cls=cls,
                state=state,
            ))
            st.stack[-1] = Entry(got, owned=True)
        else:
            if shared.keys_version:
                lf.emit(lf.arena.alloc(
                    GuardUnshadowed,
                    args=[owner.value],
                    cls=cls,
                    keys_version=shared.keys_version,
                    valid_offset=shared.valid_offset,
                    attr=name,
                    managed_dict=False,
                    state=state,
                ))

            st.stack[-1] = Entry(lf.emit(lf.arena.alloc(
                Const, obj=shared.value, type=fixed_type(shared.value),
            )))

        if method_form:
            st.stack.append(Entry(lf.emit(lf.arena.alloc(Null))))
        if owner.owned:
            lf.release(instr, [owner.value])
        return True

    def _off_instance(
            self,
            instr: DecodedInstr,
            owner: Entry,
            name: str,
            cls: type,
            lift_instr: LiftInstrFn,
            *,
            allow_paired_null: bool = True,
            skip_paired_null: bool = True,
    ) -> bool:
        lf = self._l
        st = lf.state
        method_form = bool(instr.oparg & 1)
        null = None if (method_form or not allow_paired_null) else lf.paired_null(instr)
        state = lf.frame_state(instr)

        if name == '__class__' and not method_form and null is None and _uses_object_class(cls):
            ver = _rt.type_version(cls)
            if ver:
                lf.guard_type(owner.value, cls, ver, state)
                lf.pin(cls)
                st.stack[-1] = Entry(lf.emit(lf.arena.alloc(Const, obj=cls, type=fixed_type(cls))))
                if owner.owned:
                    lf.release(instr, [owner.value])
                return True

        if (method_form or null is not None) and self._off_instance_method(
            instr,
            owner,
            name,
            cls,
            state,
            null,
            skip_paired_null,
        ):
            return True

        if (prop := plan_property(cls, name)) is not None:
            return self._off_instance_property(instr, owner, cls, prop, state, method_form, lift_instr)

        if (field := plan_field(cls, name)) is not None:
            return self._off_instance_field(instr, owner, name, cls, field, state, method_form)

        if (getset := plan_getset(cls, name)) is not None and not method_form:
            lf.guard_type(owner.value, cls, getset.version, state)
            got = lf.emit(lf.arena.alloc(
                LoadGetSet,
                args=[owner.value],
                attr=name,
                getter_addr=getset.getter_addr,
                closure_addr=getset.closure_addr,
            ))
            st.stack[-1] = Entry(got, owned=True)
            if owner.owned:
                lf.release(instr, [owner.value])
            return True

        if (member := plan_member(cls, name)) is not None and not method_form and null is None:
            lf.guard_type(owner.value, cls, member.version, state)
            got = lf.emit(lf.arena.alloc(
                LoadMember,
                args=[owner.value],
                offset=member.offset,
                kind=member.kind,
                attr=name,
                cls=cls,
                rep=_member_rep(member.kind),
                type=_member_py_type(member.kind),
                state=state if member.kind in MEMBER_LOAD_LEAVES else None,
            ))
            lf.pin(cls)
            st.stack[-1] = Entry(got, owned=False)
            if owner.owned:
                lf.release(instr, [owner.value])
            return True

        if (shared := plan_class_value(cls, name)) is not None:
            return self._off_instance_shared(instr, owner, name, cls, shared, state, method_form)

        if not method_form and null is None:
            method = plan_method(cls, name)
            if method is not None and type(method.member) is types.FunctionType:
                lf.guard_type(owner.value, cls, method.version, state)
                if method.keys_version:
                    use_md = lf.use_managed_dict(instr, cls)
                    if use_md:
                        lf.pin(name)
                    lf.emit(lf.arena.alloc(
                        GuardUnshadowed,
                        args=[owner.value],
                        cls=cls,
                        keys_version=method.keys_version,
                        valid_offset=method.valid_offset,
                        attr=name,
                        managed_dict=use_md,
                        state=state,
                    ))

                lf.pin(method.member)
                if method.bound_cls is not None:
                    lf.pin(method.bound_cls)
                    recv: Value = lf.emit(lf.arena.alloc(
                        Const, obj=method.bound_cls, type=fixed_type(method.bound_cls),
                    ))
                else:
                    recv = owner.value

                bm = lf.emit(lf.arena.alloc(MakeBoundMethod, args=[recv], func=method.member))
                st.stack[-1] = Entry(bm, owned=True)
                if owner.owned:
                    lf.release(instr, [owner.value])
                return True

        return False

    # an instance's own value, read through its dict

    def own_value(self, instr: DecodedInstr) -> bool:
        """
        `obj.__dict__['name']` - LOAD_ATTR `__dict__`, a constant str, BINARY_OP `[]`, one after another: the
        instance's own value of the name, whatever the class has of it. (How a property that shadows its field
        reads the field: a dataclass library's generated getters are this one line, and with it an instruction of
        the graph their bodies are spliced where they are read.) Read as an instance value is, past the type's
        guard; an instance with no value of the name, or whose values are no longer inline, leaves at the read of
        `__dict__` - the interpreter makes the dict and finds the value, or raises KeyError.
        """

        lf = self._l
        st = lf.state
        if instr.oparg & 1 or lf.code.co_names[instr.oparg >> 1] != '__dict__':
            return False
        const = lf.next_in_block(instr)
        subscr = lf.next_in_block(const) if const is not None else None
        if const is None or subscr is None or const.opinfo.name != 'LOAD_CONST' or \
                subscr.opinfo.name != 'BINARY_OP' or subscr.oparg != _SUBSCR:
            return False

        name = lf.code.co_consts[const.oparg]
        owner = st.stack[-1]
        if type(name) is not str or owner.value.rep is not Rep.REF or owner.local is not None:
            return False
        fact = st.types.get(owner.value)
        seen = lf.profile.operand_types(instr.offset)
        cls = fact.cls if fact is not None else seen[0] if seen else None
        if cls is None:
            return False
        plan = plan_own_value(cls, sys.intern(name))
        if plan is None:
            return False
        state = lf.frame_state(instr)
        lf.guard_type(owner.value, cls, plan.version, state)
        use_md = bool(plan.valid_offset) and lf.use_managed_dict(instr, cls)
        iname = sys.intern(name) if use_md else ''
        if iname:
            lf.pin(iname)
        value = lf.emit(self._l.arena.alloc(
            LoadField,
            args=[owner.value],
            offset=plan.offset,
            valid_offset=plan.valid_offset,
            attr=iname,
            managed_dict=use_md,
            state=state,
        ))
        st.stack[-1] = Entry(value, owned=True)
        lf.take(const)
        lf.take(subscr)
        if owner.owned:
            lf.release(instr, [owner.value], then=lf.after(subscr))
        return True

    # special methods, super(), stores and deletes

    def load_special(self, instr: DecodedInstr) -> bool:
        return self._special.load_special(instr)

    def load_super(self, instr: DecodedInstr, lift_instr: LiftInstrFn) -> bool:
        return self._special.load_super(instr, lift_instr)

    def store(self, instr: DecodedInstr, lift_instr: LiftInstrFn) -> bool:
        return self._stores.store(instr, lift_instr)

    def delete(self, instr: DecodedInstr) -> bool:
        return self._stores.delete(instr)
