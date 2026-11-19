"""
Attribute reads, typed. Where the owner's type is known or profiled - or the owner is a class, itself - and what it
has of the name is planned, the read is guards and a load, or guards and no load at all: a method is the function
(its instance beside it, for the call), a class's constant is the constant.

Every guard leaves to the interpreter at the read, which makes it itself: whatever the program has done to its
classes since the plan was made, it sees what the interpreter shows.
"""
import types

from ... import _rt
from ...bytecode.decoding import DecodedInstr
from ..ir.ops import CallGetter
from ..ir.ops import CheckBreaker
from ..ir.ops import Const
from ..ir.ops import DeleteField
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardIs
from ..ir.ops import GuardType
from ..ir.ops import GuardUnshadowed
from ..ir.ops import LoadField
from ..ir.ops import LoadTupleItem
from ..ir.ops import Null
from ..ir.ops import ReadGlobal
from ..ir.ops import StoreField
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.values import Value
from ..profiles.plans import FieldPlan
from ..profiles.plans import StorePlan
from ..profiles.plans import plan_class_attr
from ..profiles.plans import plan_class_member
from ..profiles.plans import plan_class_value
from ..profiles.plans import plan_delete
from ..profiles.plans import plan_field
from ..profiles.plans import plan_method
from ..profiles.plans import plan_property
from ..profiles.plans import plan_store
from .rules import Lifting
from .tracking import Entry
from .tracking import Inline
from .tracking import fixed_type
from .tracking import is_definition


##


def _one_parameter(code: types.CodeType) -> bool:
    # CO_OPTIMIZED alone of (CO_OPTIMIZED, CO_VARARGS, CO_VARKEYWORDS); not a generator or a coroutine; one
    # positional parameter and no keyword-only ones (paal.sites.attributes.plan_property_calls' test)
    return (
        (code.co_flags & 0x0D) == 0x01 and not (code.co_flags & 0x2A0) and
        code.co_argcount == 1 and not code.co_kwonlyargcount
    )


class AttributeRules:
    def __init__(self, lifting: Lifting) -> None:
        super().__init__()

        self._l = lifting

    def load(self, instr: DecodedInstr) -> bool:
        """LOAD_ATTR, either form."""

        lf = self._l
        st = lf.state
        owner = st.stack[-1]
        if owner.value.rep is not Rep.REF or owner.local is not None:
            return False
        name = lf.code.co_names[instr.oparg >> 1]

        v = owner.value
        if isinstance(v, Const) and type(v.obj) is types.ModuleType:
            return self._off_module(instr, name, v.obj)

        # the owner is a class, itself: known to be (a constant), or seen to be and asked
        if isinstance(v, Const) and isinstance(v.obj, type):
            return self._off_class(instr, owner, name, v.obj, known=True)
        itself = lf.profile.receiver(instr.offset)
        if itself is not None:
            return self._off_class(instr, owner, name, itself, known=False)

        fact = st.types.get(v)
        seen = lf.profile.operand_types(instr.offset)
        cls = fact.cls if fact is not None else seen[0] if seen else None
        if cls is None:
            return False
        return self._off_instance(instr, owner, name, cls)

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
        state = lf.frame_state(instr)
        if is_definition(found):
            lf.emit(GuardGlobal(global_name=name, obj=found, globals=names, builtins=names, state=state))
            lf.pin(found)
            value = Entry(lf.emit(Const(obj=found, type=fixed_type(found))))
        elif lf.inline is None:
            read = lf.emit(ReadGlobal(global_name=name, globals=names, builtins=names, own=False, state=state))
            value = Entry(read, owned=True)
        else:
            return False
        lf.pin(module)
        st.stack[-1] = value  # (the module was a constant: nothing of it to give up)
        if instr.oparg & 1:
            st.stack.append(Entry(lf.emit(Null())))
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
            lf.emit(GuardIs(args=[owner], obj=cls, state=state))
            lf.pin(cls)
        lf.emit(GuardClassVersion(args=[owner], version=version, state=state))
        if meta_version:
            # (a metaclass other than `type`: it has nothing of the name while it is as it was)
            lf.guard_type(owner, type(cls), meta_version, state)

    def _off_class(self, instr: DecodedInstr, owner: Entry, name: str, cls: type, *, known: bool) -> bool:
        lf = self._l
        st = lf.state
        method_form = bool(instr.oparg & 1)
        null = None if method_form else lf.paired_null(instr)
        state = lf.frame_state(instr)

        if method_form or null is not None:
            # for a call: (what the class has, the class or nothing)
            member = plan_class_member(cls, name)
            if member is not None:
                self._guard_class(owner.value, cls, member.version, member.meta_version, state, known=known)
                lf.pin(member.member)
                func = lf.emit(Const(obj=member.member, type=fixed_type(member.member)))
                st.stack[-1] = Entry(func)
                if null is not None:
                    lf.skip(null)
                if member.bound:
                    st.stack.append(owner)  # (a classmethod's function, and the class)
                else:
                    st.stack.append(Entry(lf.emit(Null())))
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
            held = lf.emit(Const(obj=attr.value))
            lf.emit(GuardType(args=[held], cls=type(attr.value), version=attr.value_version, state=state))
            lf.pin(type(attr.value))
        st.stack[-1] = Entry(lf.emit(Const(obj=attr.value, type=fixed_type(attr.value))))
        if owner.owned:
            lf.release(instr, [owner.value])
        return True

    # an instance

    def _field(self, instr: DecodedInstr, owner: Value, cls: type, field: FieldPlan, state: FrameState) -> Value:
        lf = self._l
        lf.guard_type(owner, cls, field.version, state)
        if field.default_version:
            # What the class has of the name, behind the instance's own value, is of a type that can change: given
            # a `__set__` it would win over the instance's value. Its type is held to the version it was planned at.
            held = lf.emit(Const(obj=field.default))
            lf.emit(GuardType(args=[held], cls=type(field.default), version=field.default_version, state=state))
            lf.pin(field.default)
            lf.pin(type(field.default))
        if field.tuple_index >= 0:
            return lf.emit(LoadTupleItem(args=[owner], index=field.tuple_index, state=state))
        if field.fallback:
            lf.pin(field.default)
        # an instance value with nothing of the name on the class, read under `except AttributeError: pass` - a
        # value made on first use and kept: its absence is the handler's body, entered with no exception made
        landing = lf.landing(instr, state) if not field.has_default and field.valid_offset else None
        return lf.emit(LoadField(
            args=[owner],
            offset=field.offset,
            valid_offset=field.valid_offset,
            has_default=field.fallback,
            default=field.default if field.fallback else None,
            landing=landing,
            state=state,
        ))

    def _off_instance(self, instr: DecodedInstr, owner: Entry, name: str, cls: type) -> bool:
        lf = self._l
        st = lf.state
        method_form = bool(instr.oparg & 1)
        null = None if method_form else lf.paired_null(instr)
        state = lf.frame_state(instr)

        if method_form or null is not None:
            # for a call: (what the type has, the owner) - the callable and its first argument, no bound method made
            method = plan_method(cls, name)
            if method is not None:
                lf.guard_type(owner.value, cls, method.version, state)
                if method.keys_version:
                    lf.emit(GuardUnshadowed(
                        args=[owner.value],
                        cls=cls,
                        keys_version=method.keys_version,
                        valid_offset=method.valid_offset,
                        state=state,
                    ))
                lf.pin(method.member)
                st.stack[-1] = Entry(lf.emit(Const(obj=method.member, type=fixed_type(method.member))))
                st.stack.append(owner)
                if null is not None:
                    lf.skip(null)
                return True

        prop = plan_property(cls, name) if lf.inline is None else None
        if prop is not None:
            # a property: the getter's body, in place of the read (docs/79) - a call of the getter with the
            # owner, which the read's one stack entry is
            lf.guard_type(owner.value, cls, prop.version, state)
            if lf.splice(instr, prop.getter, 1, 1):
                lf.pin(cls)
                if method_form:
                    lf.state.stack.append(Entry(lf.emit(Null())))
                return True
            # ... or, a body that is not spliced, the getter called - with the owner, which its stack entry is, and
            # no detour through the descriptor (docs/82: CPython's LOAD_ATTR_PROPERTY). A getter of one parameter
            # and nothing to bind, whose code has a state to be entered through.
            # (the plain form only: in the method form a NULL goes on top of the result, which the frame does not
            # have when what ran is asked after - that read stays the instruction it is)
            code = prop.getter.__code__
            entered = _rt.code_state_addr(code) if _one_parameter(code) and not method_form else 0
            if not entered:
                return False
            lf.call_out()
            st = lf.state
            result = lf.emit(CallGetter(
                args=[st.stack[-1].value], instr=instr, func_addr=id(prop.getter), state_addr=entered,
                state=lf.frame_state(instr), observed=lf.observed))
            st.stack[-1] = Entry(result, owned=True)
            for kept in (cls, prop.getter, code):
                lf.pin(kept)
            then = lf.after(instr)
            lf.emit(CheckBreaker(instr=instr, state=lf.frame_state(then)))
            lf.ran_python(then)
            return True

        field = plan_field(cls, name)
        if field is not None:
            # the instance's own value - in the method form, a callable kept in an attribute: called with nothing
            # for its self
            value = self._field(instr, owner.value, cls, field, state)
            st.stack[-1] = Entry(value, owned=True)
            if method_form:
                st.stack.append(Entry(lf.emit(Null())))
            if owner.owned:
                lf.release(instr, [owner.value])
            return True
        if method_form:
            return False

        shared = plan_class_value(cls, name)
        if shared is not None:
            # a plain value the class has, which no instance has one of its own over: `self.LIMIT`
            lf.guard_type(owner.value, cls, shared.version, state)
            if shared.keys_version:
                lf.emit(GuardUnshadowed(
                    args=[owner.value],
                    cls=cls,
                    keys_version=shared.keys_version,
                    valid_offset=shared.valid_offset,
                    state=state,
                ))
            lf.pin(shared.value)
            st.stack[-1] = Entry(lf.emit(Const(obj=shared.value, type=fixed_type(shared.value))))
            if owner.owned:
                lf.release(instr, [owner.value])
            return True
        return False

    # stores and deletes

    def store(self, instr: DecodedInstr) -> bool:
        """STORE_ATTR into an instance's own storage: its inline value, its __slots__ member."""

        lf = self._l
        st = lf.state
        body = lf.inline
        if body is not None and body.resumed is None:
            # (a body that cannot say where it has got to changes nothing that can be seen: its way out is the
            # call made again)
            return False
        owner = st.stack[-1]
        if owner.value.rep is not Rep.REF or owner.local is not None:
            return False
        fact = st.types.get(owner.value)
        seen = lf.profile.operand_types(instr.offset)
        cls = fact.cls if fact is not None else seen[1] if seen and len(seen) == 2 else None
        if cls is None:
            return False
        plan = plan_store(cls, lf.code.co_names[instr.oparg])
        if plan is None:
            return False
        if body is not None:
            return self._store_in_body(instr, body, cls, plan)
        lf.call_out()  # (what the store replaces is given up inside it: a finalizer may run)
        value, owner = st.stack[-2], st.stack[-1]
        lf.emit(StoreField(
            args=[owner.value, value.value],
            instr=instr,
            version=plan.version,
            offset=plan.offset,
            slot=plan.slot,
            state=lf.frame_state(instr),
        ))
        lf.pin(cls)
        del st.stack[-2:]
        lf.release(instr, [e.value for e in (value, owner) if e.owned])
        lf.ran_python(lf.after(instr))
        return True

    def _store_in_body(self, instr: DecodedInstr, body: Inline, cls: type, plan: StorePlan) -> bool:
        """
        The store, in the body of a call spliced in (docs/79). Nothing may run there - the body has no frame for
        anything to find - so what the store replaces is not given up inside it: it comes back as a reference of
        the body's, given up with the rest when the body is done. From here the body has done something that can
        be seen: a way out after it is not the call made again but the callee finished from where it stands.
        """

        lf = self._l
        st = lf.state
        value, owner = st.stack[-2], st.stack[-1]
        if value.value.rep is not Rep.REF or value.local is not None:
            return False  # (a machine number has no object to store: the body does not make one)
        state = lf.frame_state(instr)  # (before the store: where a guard of it misses, nothing is stored)
        was = lf.emit(StoreField(
            args=[owner.value, value.value],
            instr=instr,
            version=plan.version,
            offset=plan.offset,
            slot=plan.slot,
            keeps=True,
            rep=Rep.REF,
            state=state,
        ))
        lf.pin(cls)
        del st.stack[-2:]
        body.deferred.append(was)
        body.done = True
        lf.release(instr, [e.value for e in (value, owner) if e.owned])
        return True

    def delete(self, instr: DecodedInstr) -> bool:
        """DELETE_ATTR of an instance's own value."""

        lf = self._l
        st = lf.state
        if lf.inline is not None:
            return False
        owner = st.stack[-1]
        if owner.value.rep is not Rep.REF or owner.local is not None:
            return False
        name = lf.code.co_names[instr.oparg]
        fact = st.types.get(owner.value)
        seen = lf.profile.operand_types(instr.offset)
        cls = fact.cls if fact is not None else seen[0] if seen else None
        if cls is None:
            return False
        plan = plan_delete(cls, name)
        if plan is None:
            return False
        lf.call_out()  # (the value is given up inside the delete)
        owner = st.stack[-1]
        state = lf.frame_state(instr)
        lf.guard_type(owner.value, cls, plan.version, state)
        # under `except AttributeError: pass` - a cache cleared whether or not it was filled - the absent value is
        # the handler's body, with no exception made
        lf.emit(DeleteField(
            args=[owner.value],
            instr=instr,
            attr=name,
            offset=plan.offset,
            valid_offset=plan.valid_offset,
            landing=lf.landing(instr, state),
            state=state,
        ))
        st.stack.pop()
        if owner.owned:
            lf.release(instr, [owner.value])
        lf.ran_python(lf.after(instr))
        return True

