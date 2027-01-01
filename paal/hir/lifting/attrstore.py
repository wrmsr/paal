"""Attribute stores and deletes, plus primitive `PyMemberDef` unboxing helpers."""
import typing as ta

from ... import _rt
from ...bytecode.decoding import DecodedInstr
from ..ir.ops import MEMBER_FLOAT_KINDS
from ..ir.ops import MEMBER_INT_KINDS
from ..ir.ops import MEMBER_STORE_LEAVES
from ..ir.ops import BoolOf
from ..ir.ops import BoolToInt
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import DeleteField
from ..ir.ops import GuardVersionSet
from ..ir.ops import IsTypeVersion
from ..ir.ops import StoreField
from ..ir.ops import StoreMember
from ..ir.ops import UnboxIntIndex
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualFunc
from ..ir.ops import VirtualTuple
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.values import Value
from .capabilities.branchpolicy import LandingBranchPolicy
from .capabilities.coercer import ValueCoercer
from .capabilities.effects import FrameEffects
from .capabilities.framemodel import FrameStateModel
from .capabilities.graphemit import GraphEmitter
from .capabilities.policy import CompilePolicy
from .capabilities.scopes import LiftScopeStack
from .inlining.common import LiftInstrFn
from .plans import StorePlan
from .plans import plan_delete
from .plans import plan_member_store
from .plans import plan_property_setter
from .plans import plan_store
from .subtypes import plan_subtype_store
from .tracking import Entry
from .tracking import Inline
from .tracking import TypeFact


if ta.TYPE_CHECKING:
    from .inlining.core import Splicer


##


_COMPACT_LIMIT = 1 << 59


def _is_plain_int_subclass(cls: type) -> bool:
    return (
        issubclass(cls, int) and
        cls is not int and
        cls is not bool and
        getattr(cls, '__index__', None) is int.__index__
    )


def can_unbox_for_member(frames: FrameStateModel, entry: Entry, kind: str) -> bool:
    """Pure check: whether `entry` can be unboxed for a primitive C `PyMemberDef` store of `kind`."""

    v = entry.value
    if kind == 'bool':
        if v.rep is Rep.BOOL:
            return True
        if v.rep is not Rep.REF:
            return False
        if isinstance(v, Const):
            return type(v.obj) is bool
        vt = frames.taken_for(entry, None)
        return vt is None or vt is bool

    if kind in MEMBER_INT_KINDS:
        if v.rep in (Rep.INT, Rep.BOOL):
            return True
        if v.rep is not Rep.REF:
            return False
        if isinstance(v, Const):
            if type(v.obj) is bool:
                return True
            return isinstance(v.obj, int) and -_COMPACT_LIMIT <= int(v.obj) < _COMPACT_LIMIT
        vt = frames.taken_for(entry, None)
        return vt is None or vt is int or vt is bool or _is_plain_int_subclass(vt)

    if kind in MEMBER_FLOAT_KINDS:
        if v.rep in (Rep.FLOAT, Rep.INT, Rep.BOOL):
            return True
        if v.rep is not Rep.REF:
            return False
        if isinstance(v, Const):
            otp = type(v.obj)
            return otp is int or otp is float or otp is bool
        vt = frames.taken_for(entry, None)
        return vt is None or vt is int or vt is float or vt is bool

    return False


def unbox_for_member(
        graph: GraphEmitter,
        frames: FrameStateModel,
        coercer: ValueCoercer,
        entry: Entry,
        kind: str,
        state: FrameState,
        *,
        profiled: type | None = None,
) -> Value:
    """Unbox `entry` to the exact scalar `Rep` required by `StoreMember(kind=kind)`."""

    v = entry.value
    if kind == 'bool':
        if v.rep is Rep.BOOL:
            return v
        if isinstance(v, Const) and type(v.obj) is bool:
            return graph.emit(ConstBool(value=v.obj))
        return graph.emit(BoolOf(args=[v], state=state))

    if kind in MEMBER_INT_KINDS:
        if v.rep is Rep.INT:
            return v
        if v.rep is Rep.BOOL:
            return graph.emit(BoolToInt(args=[v]))
        if (
            isinstance(v, Const) and
            isinstance(v.obj, int) and
            -_COMPACT_LIMIT <= int(v.obj) < _COMPACT_LIMIT
        ):
            return graph.emit(ConstInt(value=int(v.obj)))
        vt = frames.taken_for(entry, profiled)
        if vt is bool:
            bv = graph.emit(BoolOf(args=[v], state=state))
            return graph.emit(BoolToInt(args=[bv]))
        if vt is int:
            return coercer.int_of(entry, state)
        if vt is not None and _is_plain_int_subclass(vt):
            graph.pin(vt)
            return graph.emit(UnboxIntIndex(cls=vt, args=[v], state=state))
        return graph.emit(UnboxIntIndex(cls=None, args=[v], state=state))

    if v.rep is Rep.FLOAT:
        return v
    if v.rep is Rep.INT:
        return coercer.float_of(entry, int, state)
    if v.rep is Rep.BOOL:
        iv = graph.emit(BoolToInt(args=[v]))
        return coercer.float_of(Entry(iv), int, state)
    if isinstance(v, Const) and type(v.obj) is bool:
        fobj = float(v.obj)
        graph.pin(fobj)
        return graph.emit(ConstFloat(obj=fobj))

    vt = frames.taken_for(entry, profiled)
    if vt is bool:
        bv = graph.emit(BoolOf(args=[v], state=state))
        iv = graph.emit(BoolToInt(args=[bv]))
        return coercer.float_of(Entry(iv), int, state)
    return coercer.number_val(entry, vt, state)


##


class AttributeStoreRules:
    """STORE_ATTR and DELETE_ATTR lifting rules (inline values, __slots__, primitive members, property setters)."""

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
        self._coercer = coercer
        self._effects = effects
        self._branches = branches
        self._splicer = splicer

    #

    def store(self, instr: DecodedInstr, lift_instr: LiftInstrFn) -> bool:
        """STORE_ATTR into an instance's own storage: its inline value, its __slots__ member."""

        scopes = self._scopes
        frames = self._frames
        st = frames.state
        body = scopes.inline
        if body is not None and body.resumed is None:
            # (a body that cannot say where it has got to changes nothing that can be seen: its way out is the
            # call made again)
            return False

        owner = st.stack[-1]
        if owner.value.rep is not Rep.REF or owner.local is not None:
            return False

        fact = st.types.get(owner.value)
        seen = scopes.profile.operand_types(instr.offset)
        cls = fact.cls if fact is not None else seen[-1] if seen else None
        if cls is None:
            samples = scopes.profile.receiver_sample_types(instr.offset)
            if samples is not None and self._subtype_store(instr, owner, samples):
                return True

            poly = scopes.profile.receiver_types(instr.offset)
            if poly is not None:
                return self._polymorphic_store(instr, owner, poly, lift_instr)

            hint_cls = frames.hint_type(owner.value)
            if hint_cls is None:
                return False
            cls = hint_cls

        return self._store_for(instr, cls, lift_instr)

    def _subtype_store(self, instr: DecodedInstr, owner: Entry, samples: tuple[type, ...]) -> bool:
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        st = frames.state
        body = scopes.inline
        name = scopes.code.co_names[instr.oparg]
        sp = plan_subtype_store(samples, name)
        if sp is None:
            return False

        value = st.stack[-2]
        if sp.kind == 'store_member':
            if not can_unbox_for_member(frames, value, sp.member_kind):
                return False

            state = frames.frame_state(instr)
            seen = scopes.profile.operand_types(instr.offset)
            prof_val_t = seen[0] if seen and len(seen) >= 2 else None
            graph.pin(sp.base)
            graph.emit(GuardVersionSet(
                base=sp.base,
                attr=name,
                kind=sp.kind,
                offset=sp.offset,
                member_kind=sp.member_kind,
                versions=sp.versions,
                mask=sp.mask,
                args=[owner.value],
                state=state,
            ))
            raw_val = unbox_for_member(
                graph,
                frames,
                self._coercer,
                value,
                sp.member_kind,
                state,
                profiled=prof_val_t,
            )
            graph.emit(StoreMember(
                args=[owner.value, raw_val],
                offset=sp.offset,
                kind=sp.member_kind,
                attr=name,
                cls=sp.base,
                state=state if sp.member_kind in MEMBER_STORE_LEAVES else None,
            ))
            del st.stack[-2:]
            if body is not None and not (body.parent_frame is None and owner.value is body.ctor_inst):
                body.done = True

            to_rel_m: list[Value | None] = [
                e.value
                for e in (value, owner)
                if e.owned and e.value.rep is Rep.REF
            ]
            if to_rel_m:
                self._effects.release(instr, to_rel_m)
            return True

        if body is not None or self._policy.observed:
            return False

        if (
            value.local is not None or
            value.value.rep is not Rep.REF or
            isinstance(value.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc))
        ):
            st.stack[-2] = value = frames.as_object(value)

        state = frames.frame_state(instr)
        graph.pin(sp.base)
        graph.pin(name)
        graph.emit(GuardVersionSet(
            base=sp.base,
            attr=name,
            kind=sp.kind,
            offset=sp.offset,
            versions=sp.versions,
            mask=sp.mask,
            args=[owner.value],
            state=state,
        ))
        steal = value.owned and value.value is not owner.value
        was = graph.emit(StoreField(
            args=[owner.value, value.value],
            instr=instr,
            version=0,
            offset=sp.offset,
            attr=name,
            cls=sp.base,
            slot=True,
            keeps=True,
            owned=steal,
            rep=Rep.REF,
            state=state,
        ))
        del st.stack[-2:]

        to_rel: list[Value | None] = [was]
        if value.owned and not steal:
            to_rel.append(value.value)
        if owner.owned:
            to_rel.append(owner.value)
        self._effects.release(instr, to_rel)
        return True

    def _store_for(self, instr: DecodedInstr, cls: type, lift_instr: LiftInstrFn) -> bool:
        graph = self._graph
        scopes = self._scopes
        policy = self._policy
        frames = self._frames
        effects = self._effects
        st = frames.state
        body = scopes.inline
        owner = st.stack[-1]
        name = scopes.code.co_names[instr.oparg]
        plan = plan_store(cls, name)
        if plan is None:
            mplan = plan_member_store(cls, name)
            if mplan is not None:
                return self._store_member(instr, cls, name, mplan)

            setter = plan_property_setter(cls, name)
            if setter is not None and policy.can_call_out(instr):
                if self._splicer.splice(
                    instr,
                    setter.setter,
                    2,
                    2,
                    lift_instr=lift_instr,
                    swap_pair=True,
                    discard_result=True,
                    guard_self=(owner.value, cls, setter.version),
                ):
                    graph.pin(cls)
                    graph.record_class_assumption('property_setter', cls, name, setter.setter)
                    return True

            return False

        if body is not None:
            return self._store_in_body(instr, body, cls, plan)

        if not policy.observed:
            value, owner = st.stack[-2], st.stack[-1]
            if (
                value.local is not None or
                value.value.rep is not Rep.REF or
                isinstance(value.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc))
            ):
                st.stack[-2] = value = frames.as_object(value)

            if not plan.slot:
                graph.pin(name)
            steal = value.owned and value.value is not owner.value
            was = graph.emit(StoreField(
                args=[owner.value, value.value],
                instr=instr,
                version=plan.version,
                offset=plan.offset,
                attr='' if plan.slot else name,
                slot=plan.slot,
                keeps=True,
                owned=steal,
                rep=Rep.REF,
                state=frames.frame_state(instr),
            ))
            graph.pin(cls)
            del st.stack[-2:]

            to_rel: list[Value | None] = [was]
            if value.owned and not steal:
                to_rel.append(value.value)
            if owner.owned:
                to_rel.append(owner.value)
            effects.release(instr, to_rel)
            return True

        effects.call_out()  # (what the store replaces is given up inside it: a finalizer may run)
        value, owner = st.stack[-2], st.stack[-1]
        if not plan.slot:
            graph.pin(name)
        graph.emit(StoreField(
            args=[owner.value, value.value],
            instr=instr,
            version=plan.version,
            offset=plan.offset,
            attr='' if plan.slot else name,
            slot=plan.slot,
            state=frames.frame_state(instr),
        ))
        graph.pin(cls)
        del st.stack[-2:]
        effects.release(instr, [e.value for e in (value, owner) if e.owned])
        effects.ran_python(scopes.after(instr))
        return True

    def _store_member(
            self,
            instr: DecodedInstr,
            cls: type,
            name: str,
            mplan: ta.Any,
    ) -> bool:
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        st = frames.state
        body = scopes.inline
        value, owner = st.stack[-2], st.stack[-1]
        if not can_unbox_for_member(frames, value, mplan.kind):
            return False

        state = frames.frame_state(instr)
        seen = scopes.profile.operand_types(instr.offset)
        prof_val_t = seen[0] if seen and len(seen) >= 2 else None
        frames.guard_type(owner.value, cls, mplan.version, state)
        raw_val = unbox_for_member(
            graph,
            frames,
            self._coercer,
            value,
            mplan.kind,
            state,
            profiled=prof_val_t,
        )
        graph.emit(StoreMember(
            args=[owner.value, raw_val],
            offset=mplan.offset,
            kind=mplan.kind,
            attr=name,
            cls=cls,
            state=state if mplan.kind in MEMBER_STORE_LEAVES else None,
        ))
        graph.pin(cls)
        del st.stack[-2:]
        if body is not None and not (not body.in_loop and owner.value is body.ctor_inst):
            body.done = True

        to_rel_m: list[Value | None] = [
            e.value
            for e in (value, owner)
            if e.owned and e.value.rep is Rep.REF
        ]
        if to_rel_m:
            self._effects.release(instr, to_rel_m)
        return True

    def _polymorphic_store(
            self,
            instr: DecodedInstr,
            owner: Entry,
            classes: tuple[type, ...],
            lift_instr: LiftInstrFn,
    ) -> bool:
        """Polymorphic inline cache (2 to 6 types) for STORE_ATTR when Receivers recorded distinct owner types."""

        if len(classes) < 2 or len(set(classes)) != len(classes):
            return False
        versions = tuple(_rt.type_version(c) for c in classes)
        if not all(versions):
            return False

        graph = self._graph
        scopes = self._scopes
        policy = self._policy
        frames = self._frames
        st = frames.state
        name = scopes.code.co_names[instr.oparg]
        has_field = [plan_store(c, name) is not None for c in classes]
        has_member = [plan_member_store(c, name) is not None for c in classes]
        if not all(f or m for f, m in zip(has_field, has_member)):
            return False

        if any(has_field):
            if scopes.inline is None and not policy.observed:
                value = st.stack[-2]
                if (
                    value.local is not None or
                    value.value.rep is not Rep.REF or
                    isinstance(value.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc))
                ):
                    st.stack[-2] = frames.as_object(value)

            elif scopes.inline is None and policy.observed:
                self._effects.call_out()
                owner = st.stack[-1]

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
                return self._store_for(instr, c, lift_instr)

            arms.append((make_cond if i < last_i else None, run_arm, f'store {cls.__name__}'))

        return self._splicer.split_polymorphic(arms, join_note='store join')

    def _store_in_body(self, instr: DecodedInstr, body: Inline, cls: type, plan: StorePlan) -> bool:
        """
        The store, in the body of a call spliced in (docs/79). Nothing may run there - the body has no frame for
        anything to find - so what the store replaces is not given up inside it: it comes back as a reference of
        the body's, given up with the rest when the body is done. From here the body has done something that can
        be seen: a way out after it is not the call made again but the callee finished from where it stands.
        """

        graph = self._graph
        frames = self._frames
        st = frames.state
        value, owner = st.stack[-2], st.stack[-1]
        if value.local is not None:
            return False

        if value.value.rep is not Rep.REF or isinstance(value.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc)):
            # (a machine number or virtual *args/**kwargs is given its object here: made by a call that runs
            # nothing, and the body's own to give up once it is stored)
            st.stack[-2] = value = frames.as_object(value)

        state = frames.frame_state(instr)  # (before the store: where a guard of it misses, nothing is stored)
        name = self._scopes.code.co_names[instr.oparg]
        if not plan.slot:
            graph.pin(name)

        steal = value.owned and value.value is not owner.value
        was = graph.emit(StoreField(
            args=[owner.value, value.value],
            instr=instr,
            version=plan.version,
            offset=plan.offset,
            attr='' if plan.slot else name,
            slot=plan.slot,
            keeps=True,
            owned=steal,
            rep=Rep.REF,
            state=state,
        ))
        graph.pin(cls)
        del st.stack[-2:]
        if not (not body.in_loop and owner.value is body.ctor_inst):
            body.done = True

        rel_in: list[Value | None] = [owner.value] if owner.owned else []
        if value.owned and not steal:
            rel_in.append(value.value)

        if body.in_loop:
            self._effects.release(instr, [was, *rel_in])
        else:
            body.deferred.append(was)
            self._effects.release(instr, rel_in)

        return True

    #

    def delete(self, instr: DecodedInstr) -> bool:
        """DELETE_ATTR of an instance's own value."""

        scopes = self._scopes
        frames = self._frames
        effects = self._effects
        st = frames.state
        if not self._policy.can_call_out(instr):
            return False

        owner = st.stack[-1]
        if owner.value.rep is not Rep.REF or owner.local is not None:
            return False

        name = scopes.code.co_names[instr.oparg]
        fact = st.types.get(owner.value)
        seen = scopes.profile.operand_types(instr.offset)
        cls = fact.cls if fact is not None else seen[0] if seen else None
        if cls is None:
            return False

        plan = plan_delete(cls, name)
        if plan is None:
            return False

        effects.call_out()  # (the value is given up inside the delete)
        owner = st.stack[-1]
        then = scopes.after(instr)
        state = frames.frame_state(instr, next_instr=then)
        frames.guard_type(owner.value, cls, plan.version, state)

        # under `except AttributeError: pass` - a cache cleared whether or not it was filled - the absent value is
        # the handler's body, with no exception made
        self._graph.emit(DeleteField(
            args=[owner.value],
            instr=instr,
            attr=name,
            offset=plan.offset,
            valid_offset=plan.valid_offset,
            landing=self._branches.landing(instr, state),
            state=state,
        ))
        st.stack.pop()
        if owner.owned:
            effects.release(instr, [owner.value])
        effects.ran_python(then)
        return True
