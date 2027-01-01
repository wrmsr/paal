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
from ..ir.ops import VirtualFunc
from ..ir.ops import VirtualTuple
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.values import Phi
from ..ir.values import Value
from .attrspecial import SpecialAttrRules
from .attrstore import AttributeStoreRules
from .attrstore import can_unbox_for_member  # noqa: F401
from .attrstore import unbox_for_member  # noqa: F401
from .capabilities.branchpolicy import LandingBranchPolicy
from .capabilities.coercer import ValueCoercer
from .capabilities.effects import FrameEffects
from .capabilities.framemodel import FrameStateModel
from .capabilities.graphemit import GraphEmitter
from .capabilities.policy import CompilePolicy
from .capabilities.scopes import LiftScopeStack
from .inlining.common import LiftInstrFn
from .plans import FieldPlan
from .plans import exact_plain_params
from .plans import plan_class_attr
from .plans import plan_class_member
from .plans import plan_class_value
from .plans import plan_dunder_method
from .plans import plan_field
from .plans import plan_getset
from .plans import plan_member
from .plans import plan_method
from .plans import plan_method_behind_dict
from .plans import plan_own_value
from .plans import plan_property
from .plans import uses_object_class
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


class AttributeRules:
    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            frames: FrameStateModel,
            coercer: ValueCoercer,
            effects: FrameEffects,
            branches: LandingBranchPolicy,
            splicer: Splicer,
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._frames = frames
        self._effects = effects
        self._branches = branches
        self._splicer = splicer
        self._special = SpecialAttrRules(graph, scopes, policy, frames, effects, splicer)
        self._stores = AttributeStoreRules(graph, scopes, policy, frames, coercer, effects, branches, splicer)

    def load(self, instr: DecodedInstr, lift_instr: LiftInstrFn) -> bool:
        """LOAD_ATTR, either form."""

        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        st = frames.state
        owner = st.stack[-1]
        name = scopes.code.co_names[instr.oparg >> 1]
        if (
                owner.value.rep is Rep.INT and
                (instr.oparg & 1) and
                name in ('bit_length', 'bit_count') and
                not self._policy.observed
        ):
            method = getattr(int, name)
            graph.pin(method)
            st.stack[-1] = Entry(graph.emit(Const(obj=method, type=type(method))))
            st.stack.append(owner)
            return True

        if (
                isinstance(owner.value, VirtualEmptyDict) and
                (instr.oparg & 1) and
                name in ('values', 'keys', 'items') and
                not self._policy.observed
        ):
            method = getattr(dict, name)
            graph.pin(method)
            st.stack[-1] = Entry(graph.emit(Const(obj=method, type=type(method))))
            st.stack.append(owner)
            return True

        if owner.value.rep is not Rep.REF or owner.local is not None:
            return False
        if isinstance(owner.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc)):
            owner = st.stack[-1] = frames.as_object(owner)

        v = owner.value
        if isinstance(v, Const) and type(v.obj) is types.ModuleType:
            return self._off_module(instr, name, v.obj)

        # the owner is a class, itself: known to be (a constant), or seen to be and asked
        if isinstance(v, Const) and isinstance(v.obj, type):
            if self._off_class(instr, owner, name, v.obj, known=True):
                if scopes.inline is not None and scopes.profile.receiver(instr.offset) is None:
                    scopes.inline.monomorphized = True
                return True

            if scopes.inline is None and not (instr.oparg & 1):
                self._effects.mark_no_frameless_attr(instr.offset)
            return False

        itself = scopes.profile.receiver(instr.offset)
        if itself is not None:
            if self._off_class(instr, owner, name, itself, known=False):
                return True
            if scopes.inline is None and not (instr.oparg & 1):
                self._effects.mark_no_frameless_attr(instr.offset)
            return False

        poly_classes = scopes.profile.receiver_classes(instr.offset)
        if poly_classes is not None:
            if self._polymorphic_class(instr, owner, name, poly_classes):
                return True

        known = frames.known_type(v)
        seen = scopes.profile.operand_types(instr.offset)
        cls = known if known is not None else seen[0] if seen else None
        if cls is None:
            if name == '__class__' and not (instr.oparg & 1) and scopes.paired_null(instr) is None:
                res = graph.emit(LoadClass(args=[v], state=frames.frame_state(instr)))
                st.stack[-1] = Entry(res, owned=True)
                if owner.owned:
                    self._effects.release(instr, [v])
                return True

            if (
                    name in ('__name__', '__qualname__') and not (instr.oparg & 1) and
                    scopes.paired_null(instr) is None and isinstance(v, TypeOf) and
                    (tver := _rt.type_version(type))
            ):
                frames.guard_type(v, type, tver, frames.frame_state(instr))
                res = graph.emit(LoadTypeName(args=[v], qualname=(name == '__qualname__')))
                st.stack[-1] = Entry(res, owned=True)
                if owner.owned:
                    self._effects.release(instr, [v])
                return True

            poly = scopes.profile.receiver_types(instr.offset)
            samples = scopes.profile.receiver_sample_types(instr.offset)
            if samples is not None and self._subtype_load(instr, owner, name, samples, allow_method=poly is None):
                return True
            if poly is not None:
                return self._polymorphic(instr, owner, name, poly, lift_instr)
            hint_cls = frames.hint_type(v)
            if hint_cls is not None:
                return self._off_instance(instr, owner, name, hint_cls, lift_instr)
            return False

        if (
                cls is type and
                name in ('__name__', '__qualname__') and
                not (instr.oparg & 1) and
                scopes.paired_null(instr) is None and
                (tver := _rt.type_version(type))
        ):
            frames.guard_type(v, type, tver, frames.frame_state(instr))
            res = graph.emit(LoadTypeName(args=[v], qualname=(name == '__qualname__')))
            st.stack[-1] = Entry(res, owned=True)
            if owner.owned:
                self._effects.release(instr, [v])
            return True

        if not self._off_instance(instr, owner, name, cls, lift_instr):
            if scopes.inline is None and not (instr.oparg & 1):
                self._effects.mark_no_frameless_attr(instr.offset)
            return False
        if scopes.inline is not None and known is not None and (not seen or seen[0] is None):
            scopes.inline.monomorphized = True
        return True

    def _polymorphic_class(self, instr: DecodedInstr, owner: Entry, name: str, classes: tuple[type, ...]) -> bool:
        """Polymorphic inline cache (2 to 6 classes) for `cls.attr` when Receivers recorded distinct class objects."""

        if len(classes) < 2 or len({id(c) for c in classes}) != len(classes):
            return False
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        method_form = bool(instr.oparg & 1)
        null = None if method_form else scopes.paired_null(instr)
        use_paired_null = (
            null is not None and
            all(plan_class_member(c, name) is not None for c in classes)
        )
        owner_v = owner.value

        arms: list[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]] = []
        last_i = len(classes) - 1
        for i, cls in enumerate(classes):
            def make_cond(c: type = cls) -> Value:
                graph.pin(c)
                return graph.emit(IsSame(
                    args=[owner_v, graph.emit(Const(obj=c, type=type))],
                ))

            def run_arm(c: type = cls, checked: bool = i < last_i) -> bool:
                return self._off_class(
                    instr,
                    frames.state.stack[-1],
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
            scopes.skip(null)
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

        if len(classes) < 2 or len({id(c) for c in classes}) != len(classes):
            return False
        versions = tuple(_rt.type_version(c) for c in classes)
        if not all(versions):
            return False
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        method_form = bool(instr.oparg & 1)
        null = None if method_form else scopes.paired_null(instr)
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
                graph.pin(c)
                return graph.emit(IsTypeVersion(args=[owner_v], cls=c, version=v))

            def run_arm(c: type = cls, v: int = ver, checked: bool = i < last_i) -> bool:
                if checked:
                    frames.state.types[owner_v] = TypeFact(c, v)
                return self._off_instance(
                    instr,
                    frames.state.stack[-1],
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
            scopes.skip(null)

        if method_form or use_paired_null:
            fn_val = frames.state.stack[-2].value
            if (
                    isinstance(fn_val, Phi) and len(fn_val.incoming) == len(classes) and
                    all(isinstance(c, Const) for c in fn_val.incoming)
            ):
                frames.state.poly_types[fn_val] = tuple(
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

        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        st = frames.state
        method_form = bool(instr.oparg & 1)
        null = None if method_form else scopes.paired_null(instr)
        can_method = allow_method and (method_form or null is not None)
        sp = plan_subtype_load(samples, name, allow_method=can_method)
        if sp is None:
            return False
        if sp.kind == 'member' and method_form:
            return False

        state = frames.frame_state(instr)
        v = owner.value
        graph.pin(sp.base)
        graph.emit(GuardVersionSet(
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
            val = graph.emit(LoadMember(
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
                self._effects.release(instr, [v])
            return True

        if sp.kind == 'slot':
            graph.pin(name)
            val = graph.emit(LoadField(
                args=[v],
                offset=sp.offset,
                valid_offset=0,
                attr=name,
                cls=sp.base,
                state=state,
            ))
            st.stack[-1] = Entry(val, owned=True)
            if method_form:
                st.stack.append(Entry(graph.emit(Null())))
            if owner.owned:
                self._effects.release(instr, [v])
            return True

        graph.pin(sp.method_func)
        st.stack[-1] = Entry(graph.emit(Const(obj=sp.method_func, type=fixed_type(sp.method_func))))
        st.stack.append(owner)
        if null is not None:
            scopes.skip(null)
        return True

    # a module

    def _off_module(self, instr: DecodedInstr, name: str, module: types.ModuleType) -> bool:
        graph = self._graph
        frames = self._frames
        st = frames.state
        names = module.__dict__
        if type(names) is not dict or name not in names or not _rt.global_watch_available():
            return False
        found = names[name]
        if type(found) is types.LazyImportType:
            return False
        state = frames.frame_state(instr)
        if is_definition(found):
            graph.emit(GuardGlobal(
                global_name=name,
                obj=found,
                globals=names,
                builtins=names,
                state=state,
            ))
            graph.pin(found)
            value = Entry(graph.emit(Const(obj=found, type=fixed_type(found))))
        else:
            read = graph.emit(ReadGlobal(
                global_name=name,
                globals=names,
                builtins=names,
                own=False,
                state=state,
            ))
            value = Entry(read, owned=True)

        graph.pin(module)
        st.stack[-1] = value  # (the module was a constant: nothing of it to give up)
        if instr.oparg & 1:
            st.stack.append(Entry(graph.emit(Null())))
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
        graph = self._graph
        if not known:
            graph.emit(GuardIs(args=[owner], obj=cls, state=state))
            graph.pin(cls)

        graph.emit(GuardClassVersion(args=[owner], version=version, state=state))
        if meta_version:
            # (a metaclass other than `type`: it has nothing of the name while it is as it was)
            self._frames.guard_type(owner, type(cls), meta_version, state)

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
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        st = frames.state
        method_form = bool(instr.oparg & 1)
        null = None if (method_form or not allow_paired_null) else scopes.paired_null(instr)
        state = frames.frame_state(instr)

        if method_form or null is not None:
            # for a call: (what the class has, the class or nothing)
            member = plan_class_member(cls, name)
            if member is not None:
                self._guard_class(owner.value, cls, member.version, member.meta_version, state, known=known)
                graph.record_class_assumption('class_member', cls, name, member.member, flag=member.bound)
                graph.pin(member.member)
                func = graph.emit(Const(obj=member.member, type=fixed_type(member.member)))
                st.stack[-1] = Entry(func)
                if null is not None and skip_paired_null:
                    scopes.skip(null)

                if member.bound:
                    st.stack.append(owner)  # (a classmethod's function, and the class)
                else:
                    st.stack.append(Entry(graph.emit(Null())))
                    if owner.owned:
                        self._effects.release(
                            instr,
                            [owner.value],
                            then=scopes.after(null) if null is not None else None,
                        )

                return True

            if name == '__new__' and type(cls) is type and (ver := _rt.type_version(cls)):
                found_new: object = None
                for k in cls.__mro__:
                    if '__new__' in k.__dict__:
                        found_new = k.__dict__['__new__']
                        break
                if found_new is object.__new__:
                    self._guard_class(owner.value, cls, ver, 0, state, known=known)
                    graph.record_class_assumption('ctor_new', cls, '__new__', object.__new__)
                    graph.pin(object.__new__)
                    func = graph.emit(Const(obj=object.__new__, type=fixed_type(object.__new__)))
                    st.stack[-1] = Entry(func)
                    if null is not None and skip_paired_null:
                        scopes.skip(null)
                    st.stack.append(Entry(graph.emit(Null())))
                    if owner.owned:
                        self._effects.release(
                            instr,
                            [owner.value],
                            then=scopes.after(null) if null is not None else None,
                        )
                    return True

            if method_form:
                return False

        attr = plan_class_attr(cls, name)
        if attr is None:
            return False
        self._guard_class(owner.value, cls, attr.version, attr.meta_version, state, known=known)
        graph.record_class_assumption('class_attr', cls, name, attr.value)
        graph.pin(attr.value)
        if attr.value_version:
            # (the value's own type, where that can change: given a `__get__`, the read would be its to answer)
            held = graph.emit(Const(obj=attr.value))
            graph.emit(GuardType(
                args=[held],
                cls=type(attr.value),
                version=attr.value_version,
                state=state,
            ))
            graph.pin(type(attr.value))

        st.stack[-1] = Entry(graph.emit(Const(obj=attr.value, type=fixed_type(attr.value))))
        if owner.owned:
            self._effects.release(instr, [owner.value])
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
        graph = self._graph
        self._frames.guard_type(owner, cls, field.version, state)
        if field.default_version:
            held = graph.emit(Const(obj=field.default))
            graph.emit(GuardType(
                args=[held],
                cls=type(field.default),
                version=field.default_version,
                state=state,
            ))
            graph.pin(field.default)
            graph.pin(type(field.default))

        if field.tuple_index >= 0:
            return graph.emit(LoadTupleItem(args=[owner], index=field.tuple_index, state=state))
        if field.fallback:
            graph.pin(field.default)
        if cold_attr:
            graph.pin(cold_attr)
        use_md = bool(field.valid_offset) and self._policy.use_managed_dict(instr, cls)
        attr = name if use_md else ''
        if attr:
            graph.pin(attr)

        landing = (
            self._branches.landing(instr, state)
            if (not field.has_default and _rt.has_generic_getattr(cls)) else None
        )
        return graph.emit(LoadField(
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
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        st = frames.state
        method = plan_method(cls, name)
        if method is not None:
            frames.guard_type(owner.value, cls, method.version, state)
            graph.record_class_assumption('method', cls, name, method.member, extra_obj=method.bound_cls)
            if method.keys_version:
                use_md = self._policy.use_managed_dict(instr, cls)
                if use_md:
                    graph.pin(name)
                graph.emit(GuardUnshadowed(
                    args=[owner.value],
                    cls=cls,
                    keys_version=method.keys_version,
                    valid_offset=method.valid_offset,
                    attr=name,
                    managed_dict=use_md,
                    state=state,
                ))

            graph.pin(method.member)
            st.stack[-1] = Entry(graph.emit(Const(
                obj=method.member, type=fixed_type(method.member),
            )))
            if method.bound_cls is not None:
                graph.pin(method.bound_cls)
                st.stack.append(Entry(graph.emit(Const(
                    obj=method.bound_cls, type=fixed_type(method.bound_cls),
                ))))
                if owner.owned:
                    self._effects.release(
                        instr,
                        [owner.value],
                        then=scopes.after(null) if null is not None else None,
                    )
            else:
                st.stack.append(owner)

            if null is not None and skip_paired_null:
                scopes.skip(null)
            return True

        lazy = plan_method_behind_dict(cls, name)
        if lazy is not None:
            frames.guard_type(owner.value, cls, lazy.version, state)
            graph.record_class_assumption('method_lazy', cls, name, lazy.member)
            graph.emit(GuardNoDict(args=[owner.value], offset=lazy.dict_offset, state=state))
            graph.pin(lazy.member)
            st.stack[-1] = Entry(graph.emit(Const(obj=lazy.member, type=fixed_type(lazy.member))))
            st.stack.append(owner)
            if null is not None and skip_paired_null:
                scopes.skip(null)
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
        graph = self._graph
        scopes = self._scopes
        policy = self._policy
        frames = self._frames
        effects = self._effects
        if not policy.can_call_out(instr):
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
            graph.pin(cls)
            graph.record_class_assumption(
                'property',
                cls,
                scopes.code.co_names[instr.oparg >> 1],
                prop.getter,
                extra_obj=prop.prop_obj,
            )
            if method_form:
                frames.state.stack.append(Entry(graph.emit(Null())))
            return True

        if prop.prop_obj is not None:
            return False

        code = prop.getter.__code__
        if method_form and (policy.observed or scopes.inline is not None):
            return False
        entered = _rt.code_state_addr(code) if exact_plain_params(code, 1) else 0
        if not entered:
            return False
        frames.guard_type(owner.value, cls, prop.version, state)
        graph.record_class_assumption(
            'property',
            cls,
            scopes.code.co_names[instr.oparg >> 1],
            prop.getter,
            extra_obj=prop.prop_obj,
        )
        effects.call_out()
        st = frames.state
        owner_entry = st.stack[-1]
        then = scopes.after(instr)
        result = graph.emit(CallGetter(
            args=[owner_entry.value],
            instr=instr,
            func_addr=id(prop.getter),
            state_addr=entered,
            code_addr=id(code),
            window=1,
            result_kind='push_null' if method_form else '',
            state=frames.frame_state(instr, next_instr=then),
            observed=policy.observed,
        ))
        st.stack[-1] = Entry(result, owned=True)
        if method_form:
            st.stack.append(Entry(graph.emit(Null())))
        for kept in (cls, prop.getter, code):
            graph.pin(kept)

        if scopes.inline is not None:
            if owner_entry.owned and owner_entry.value.rep is Rep.REF:
                effects.release(instr, [owner_entry.value])
        else:
            graph.emit(CheckBreaker(instr=instr, state=frames.frame_state(then)))

        effects.ran_python(then)
        return True

    def _off_instance_getattribute(
            self,
            instr: DecodedInstr,
            owner: Entry,
            name: str,
            cls: type,
            state: FrameState,
            method_form: bool,
    ) -> bool:
        graph = self._graph
        scopes = self._scopes
        policy = self._policy
        frames = self._frames
        effects = self._effects
        if policy.observed or issubclass(cls, type) or not policy.can_call_out(instr):
            return False
        if method_form and scopes.inline is not None:
            return False
        dunder = plan_dunder_method(cls, '__getattribute__')
        if dunder is None:
            return False
        code = dunder.func.__code__
        entered = _rt.code_state_addr(code) if exact_plain_params(code, 2) else 0
        if not entered:
            return False

        ga_owner: type | None = None
        ga_descr: object = None
        has_getattr = False
        for k in cls.__mro__:
            if k is object:
                break
            if '__getattr__' in k.__dict__:
                ga_owner = k
                ga_descr = k.__dict__['__getattr__']
                has_getattr = True
                break
        if has_getattr and ga_descr is None:
            return False

        frames.guard_type(owner.value, cls, dunder.version, state)
        graph.record_class_assumption(
            'dunder',
            cls,
            '__getattribute__',
            dunder.func,
            flag=has_getattr,
        )
        if has_getattr:
            graph.record_class_assumption(
                'getattr_hook',
                cls,
                '__getattr__',
                ga_descr,
            )
        effects.call_out()
        st = frames.state
        owner_entry = st.stack[-1]
        then = scopes.after(instr)
        name_v = graph.emit(Const(obj=name, type=str))
        result = graph.emit(CallGetter(
            args=[owner_entry.value, name_v],
            instr=instr,
            func_addr=id(dunder.func),
            state_addr=entered,
            code_addr=id(code),
            window=1,
            result_kind='push_null' if method_form else '',
            getattr_hook=has_getattr,
            getattr_addr=id(ga_descr) if has_getattr else 0,
            state=frames.frame_state(instr, next_instr=then),
            observed=False,
        ))
        st.stack[-1] = Entry(result, owned=True)
        if method_form:
            st.stack.append(Entry(graph.emit(Null())))
        for kept in (cls, dunder.func, code, name):
            graph.pin(kept)
        if has_getattr:
            graph.pin(ga_descr)
            if ga_owner is not None and ga_owner is not cls:
                graph.pin(ga_owner)

        if scopes.inline is not None:
            if owner_entry.owned and owner_entry.value.rep is Rep.REF:
                effects.release(instr, [owner_entry.value])
        else:
            graph.emit(CheckBreaker(instr=instr, state=frames.frame_state(then)))

        effects.ran_python(then)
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
        graph = self._graph
        scopes = self._scopes
        st = self._frames.state
        use_cold = (
            field.has_default and
            not field.fallback and
            field.valid_offset > 0 and
            field.tuple_index < 0 and
            not self._policy.observed and
            scopes.inline is None and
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
            cold_next_offset=scopes.after(instr).resume_offset if use_cold else -1,
        )
        if (
            scopes.inline is not None and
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
                        (nxt := scopes.next_in_block(instr)) is not None and
                        nxt.opinfo.name == 'LOAD_ATTR'
                    )
                )
            ):
                graph.emit(GuardIs(
                    args=[value],
                    obj=cur,
                    state=dc.replace(state, drops=(*state.drops, value)),
                ))
                graph.pin(cur)
                graph.emit(Close(args=[value]))
                scopes.inline.monomorphized = True
                st.stack[-1] = Entry(graph.emit(Const(obj=cur, type=fixed_type(cur))))
                if method_form:
                    st.stack.append(Entry(graph.emit(Null())))
                return True

        if use_cold:
            st.clear_types()
        st.stack[-1] = Entry(value, owned=True)
        if method_form:
            st.stack.append(Entry(graph.emit(Null())))
        if owner.owned:
            self._effects.release(instr, [owner.value])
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
        graph = self._graph
        frames = self._frames
        st = frames.state
        frames.guard_type(owner.value, cls, shared.version, state)
        graph.record_class_assumption('class_value', cls, name, shared.value)
        graph.pin(shared.value)
        if shared.value_version:
            held = graph.emit(Const(obj=shared.value))
            graph.emit(GuardType(
                args=[held],
                cls=type(shared.value),
                version=shared.value_version,
                state=state,
            ))
            graph.pin(type(shared.value))

        if shared.keys_version and self._policy.use_managed_dict(instr, cls):
            graph.pin(name)
            graph.pin(cls)
            got = graph.emit(LoadField(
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
                graph.emit(GuardUnshadowed(
                    args=[owner.value],
                    cls=cls,
                    keys_version=shared.keys_version,
                    valid_offset=shared.valid_offset,
                    attr=name,
                    managed_dict=False,
                    state=state,
                ))

            st.stack[-1] = Entry(graph.emit(Const(
                obj=shared.value, type=fixed_type(shared.value),
            )))

        if method_form:
            st.stack.append(Entry(graph.emit(Null())))
        if owner.owned:
            self._effects.release(instr, [owner.value])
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
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        st = frames.state
        method_form = bool(instr.oparg & 1)
        null = None if (method_form or not allow_paired_null) else scopes.paired_null(instr)
        state = frames.frame_state(instr)

        if name == '__class__' and not method_form and null is None and uses_object_class(cls):
            ver = _rt.type_version(cls)
            if ver:
                frames.guard_type(owner.value, cls, ver, state)
                graph.record_class_assumption('object_class', cls, '__class__')
                graph.pin(cls)
                st.stack[-1] = Entry(graph.emit(Const(obj=cls, type=fixed_type(cls))))
                if owner.owned:
                    self._effects.release(instr, [owner.value])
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
            frames.guard_type(owner.value, cls, getset.version, state)
            got = graph.emit(LoadGetSet(
                args=[owner.value],
                attr=name,
                getter_addr=getset.getter_addr,
                closure_addr=getset.closure_addr,
            ))
            st.stack[-1] = Entry(got, owned=True)
            if owner.owned:
                self._effects.release(instr, [owner.value])
            return True

        if (member := plan_member(cls, name)) is not None and not method_form and null is None:
            frames.guard_type(owner.value, cls, member.version, state)
            got = graph.emit(LoadMember(
                args=[owner.value],
                offset=member.offset,
                kind=member.kind,
                attr=name,
                cls=cls,
                rep=_member_rep(member.kind),
                type=_member_py_type(member.kind),
                state=state if member.kind in MEMBER_LOAD_LEAVES else None,
            ))
            graph.pin(cls)
            st.stack[-1] = Entry(got, owned=False)
            if owner.owned:
                self._effects.release(instr, [owner.value])
            return True

        if (shared := plan_class_value(cls, name)) is not None:
            return self._off_instance_shared(instr, owner, name, cls, shared, state, method_form)

        if not method_form and null is None:
            method = plan_method(cls, name)
            if method is not None and type(method.member) is types.FunctionType:
                frames.guard_type(owner.value, cls, method.version, state)
                graph.record_class_assumption('method', cls, name, method.member, extra_obj=method.bound_cls)
                if method.keys_version:
                    use_md = self._policy.use_managed_dict(instr, cls)
                    if use_md:
                        graph.pin(name)
                    graph.emit(GuardUnshadowed(
                        args=[owner.value],
                        cls=cls,
                        keys_version=method.keys_version,
                        valid_offset=method.valid_offset,
                        attr=name,
                        managed_dict=use_md,
                        state=state,
                    ))

                graph.pin(method.member)
                if method.bound_cls is not None:
                    graph.pin(method.bound_cls)
                    recv: Value = graph.emit(Const(
                        obj=method.bound_cls, type=fixed_type(method.bound_cls),
                    ))
                else:
                    recv = owner.value

                bm = graph.emit(MakeBoundMethod(args=[recv], func=method.member))
                st.stack[-1] = Entry(bm, owned=True)
                if owner.owned:
                    self._effects.release(instr, [owner.value])
                return True

        return self._off_instance_getattribute(instr, owner, name, cls, state, method_form)

    # an instance's own value, read through its dict

    def own_value(self, instr: DecodedInstr) -> bool:
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        st = frames.state
        if instr.oparg & 1 or scopes.code.co_names[instr.oparg >> 1] != '__dict__':
            return False
        const = scopes.next_in_block(instr)
        subscr = scopes.next_in_block(const) if const is not None else None
        if const is None or subscr is None or const.opinfo.name != 'LOAD_CONST' or \
                subscr.opinfo.name != 'BINARY_OP' or subscr.oparg != _SUBSCR:
            return False

        name = scopes.code.co_consts[const.oparg]
        owner = st.stack[-1]
        if type(name) is not str or owner.value.rep is not Rep.REF or owner.local is not None:
            return False
        fact = st.types.get(owner.value)
        seen = scopes.profile.operand_types(instr.offset)
        cls = fact.cls if fact is not None else seen[0] if seen else None
        if cls is None:
            return False
        plan = plan_own_value(cls, sys.intern(name))
        if plan is None:
            return False
        state = frames.frame_state(instr)
        frames.guard_type(owner.value, cls, plan.version, state)
        use_md = bool(plan.valid_offset) and self._policy.use_managed_dict(instr, cls)
        iname = sys.intern(name) if use_md else ''
        if iname:
            graph.pin(iname)
        value = graph.emit(LoadField(
            args=[owner.value],
            offset=plan.offset,
            valid_offset=plan.valid_offset,
            attr=iname,
            managed_dict=use_md,
            state=state,
        ))
        st.stack[-1] = Entry(value, owned=True)
        scopes.take(const)
        scopes.take(subscr)
        if owner.owned:
            self._effects.release(instr, [owner.value], then=scopes.after(subscr))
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
