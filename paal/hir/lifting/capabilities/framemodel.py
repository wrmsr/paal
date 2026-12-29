"""
Layer-2 lifting capability: `FrameStateModel` interface and `StandardFrameStateModel` implementation.

Owns the abstract interpreter frame `State`, type-fact / speculative-hint tracking, `FrameState` construction,
number/virtual/local materialization, and `settle`/`can_elide_empty_kwargs` queries.
"""
import abc
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ....utils import check
from ....utils.abstract import Abstract
from ...ir.graphs import Block
from ...ir.ops import AllocInstance
from ...ir.ops import BoxBool
from ...ir.ops import BoxFloat
from ...ir.ops import BoxInt
from ...ir.ops import BuildDict
from ...ir.ops import BuildEmptyDict
from ...ir.ops import BuildTuple
from ...ir.ops import Const
from ...ir.ops import Dup
from ...ir.ops import GuardType
from ...ir.ops import MakeFunction
from ...ir.ops import MaterializeLocal
from ...ir.ops import Null
from ...ir.ops import SetFuncAttr
from ...ir.ops import VirtualBoundMethod
from ...ir.ops import VirtualDict
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualFunc
from ...ir.ops import VirtualTuple
from ...ir.reps import Rep
from ...ir.states import CalleeFrame
from ...ir.states import FrameState
from ...ir.states import StackEntry
from ...ir.values import Phi
from ...ir.values import Value
from ..tracking import NUMBERS
from ..tracking import SAFE
from ..tracking import UNBOUND
from ..tracking import Entry
from ..tracking import Inline
from ..tracking import NotInlinedError
from ..tracking import State
from ..tracking import TypeFact
from ..tracking import is_pending
from .cfgstate import CfgState
from .constants import _CO_VARARGS
from .constants import _CO_VARKEYWORDS
from .graphemit import GraphEmitter
from .inliningstate import InliningState
from .policy import CompilePolicy
from .scopes import LiftScopeStack


##


class FrameStateModel(Abstract):
    """Abstract frame state, type facts, `FrameState` snapshots, boxing, and local/virtual materialization."""

    @property
    @abc.abstractmethod
    def state(self) -> State:
        raise NotImplementedError

    @state.setter
    @abc.abstractmethod
    def state(self, value: State) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def known_type(self, v: Value) -> type | None:
        raise NotImplementedError

    @abc.abstractmethod
    def hint_type(self, v: Value) -> type | None:
        raise NotImplementedError

    @abc.abstractmethod
    def type_of(self, entry: Entry) -> type | None:
        raise NotImplementedError

    @abc.abstractmethod
    def taken_for(self, entry: Entry, profiled: type | None) -> type | None:
        raise NotImplementedError

    @abc.abstractmethod
    def guard_type(self, v: Value, cls: type, version: int, state: FrameState) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def frame_state(self, instr: DecodedInstr, *, next_instr: DecodedInstr | None = None) -> FrameState:
        raise NotImplementedError

    @abc.abstractmethod
    def frame_state_at(
            self,
            instr: DecodedInstr,
            state: State | None = None,
            *,
            next_instr: DecodedInstr | None = None,
    ) -> FrameState:
        raise NotImplementedError

    @abc.abstractmethod
    def box_number(self, v: Value, *, block: Block | None = None, state: State | None = None) -> Value:
        raise NotImplementedError

    @abc.abstractmethod
    def materialize_local(self, index: int, *, block: Block | None = None, state: State | None = None) -> Value:
        raise NotImplementedError

    @abc.abstractmethod
    def materialize_locals(self) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def materialize_virtual_empty_dict(
            self,
            v: VirtualEmptyDict,
            *,
            block: Block | None = None,
            state: State | None = None,
            inline: Inline | None = None,
            take_local: int | None = None,
            skip_entry: Entry | None = None,
    ) -> tuple[Value, bool]:
        raise NotImplementedError

    @abc.abstractmethod
    def boxed(self, entry: Entry, *, block: Block | None = None, state: State | None = None) -> Entry:
        raise NotImplementedError

    @abc.abstractmethod
    def as_object(self, entry: Entry) -> Entry:
        raise NotImplementedError

    @abc.abstractmethod
    def materialize_stack(self, *, skip_top: int = 0) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def owned(self, entry: Entry, *, block: Block | None = None, state: State | None = None) -> Value:
        raise NotImplementedError

    @abc.abstractmethod
    def settle(self, depth: int) -> Value:
        raise NotImplementedError

    @abc.abstractmethod
    def can_elide_empty_kwargs(self, instr: DecodedInstr) -> bool:
        raise NotImplementedError


class StandardFrameStateModel(FrameStateModel):
    """Concrete Layer-2 `FrameStateModel` depending on `GraphEmitter`, `LiftScopeStack`, `CompilePolicy`, `CfgState`."""

    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            cfg: CfgState,
            inlining_state: InliningState,
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._cfg = cfg
        self._inlining_state = inlining_state
        self._state: State = None  # type: ignore[assignment]
        self._hint_types: dict[Value, type | None] = {}

    @property
    def state(self) -> State:
        return self._state

    @state.setter
    def state(self, value: State) -> None:
        self._state = value

    def known_type(self, v: Value) -> type | None:
        fact = self._state.types.get(v)
        return fact.cls if fact is not None else v.type

    def hint_type(self, v: Value) -> type | None:
        if not self._policy.speculates or self._policy.observed:
            return None
        if isinstance(v, AllocInstance):
            return v.cls
        return self._hint_types.get(v)

    def type_of(self, entry: Entry) -> type | None:
        v = entry.value
        if v.rep is Rep.INT:
            return int
        if v.rep is Rep.FLOAT:
            return float
        if v.rep is Rep.BOOL:
            return bool
        if v.type is not None:
            return v.type
        if v in self._state.ints:
            return int
        if v in self._state.floats:
            return float
        return None

    def taken_for(self, entry: Entry, profiled: type | None) -> type | None:
        known = self.type_of(entry)
        return known if known is not None else profiled

    def guard_type(self, v: Value, cls: type, version: int, state: FrameState) -> None:
        st = self._state
        if st.types.get(v) == TypeFact(cls, version):
            return
        self._graph.emit_at(GuardType(args=[v], cls=cls, version=version, state=state))
        st.types[v] = TypeFact(cls, version)
        hints = self._hint_types
        if v not in hints:
            hints[v] = cls
        elif hints[v] is not cls:
            hints[v] = None
        self._graph.pin(cls)

    @staticmethod
    def _virtual_drops(stack: ta.Sequence[Entry]) -> list[Value]:
        out: list[Value] = []
        for e in stack:
            if isinstance(e.value, VirtualBoundMethod):
                out.append(e.value.args[0])
                if e.value.obj_owned:
                    out.append(e.value.args[1])
        return out

    def frame_state(self, instr: DecodedInstr, *, next_instr: DecodedInstr | None = None) -> FrameState:
        return self.frame_state_at(instr, next_instr=next_instr)

    def frame_state_at(
            self,
            instr: DecodedInstr,
            state: State | None = None,
            *,
            next_instr: DecodedInstr | None = None,
    ) -> FrameState:
        st = state if state is not None else self._state
        ctx = self._scopes.inline
        if ctx is not None:
            own = [*ctx.deferred, *(ta.cast(Value, st.locals[i]) for i in sorted(ctx.owned_locals))]
            own += [e.value for e in st.stack if e.owned and e.value.rep is Rep.REF]
            own += self._virtual_drops(st.stack)
            cs = ctx.call_state
            if ctx.resumed is None:
                return FrameState(cs.instr, cs.stack, cs.pending, cs.live, (*cs.drops, *own), cs.callee)

            if any(v is not UNBOUND and not isinstance(v, Value) for v in st.locals):
                raise NotInlinedError('a local of the body that is not a value')

            callee = CalleeFrame(
                check.not_none(ctx.func),
                instr,
                tuple(v if isinstance(v, Value) else None for v in st.locals),
                tuple(StackEntry(e.value, e.owned, e.local) for e in st.stack),
                ctx.resumed,
                ctx.done or (ctx.parent_frame is not None and ctx.parent_frame.done),
                ctx.window,
                ctx.quiet,
                ctx.parent_frame,
                next_instr.resume_offset if next_instr is not None else -1,
                next_instr is not None and instr.opinfo.name == 'GET_ITER',
                ctx.ctor_inst,
            )
            return FrameState(cs.instr, cs.stack, cs.pending, cs.live, (*cs.drops, *own), callee)

        return FrameState(
            instr,
            tuple(StackEntry(e.value, e.owned, e.local) for e in st.stack),
            tuple((i, ta.cast(Value, v)) for i, v in enumerate(st.locals) if is_pending(v)),
            tuple((i, flag) for i, flag in sorted(st.live.items()) if is_pending(st.locals[i])),
            tuple(self._virtual_drops(st.stack)),
        )

    def box_number(self, v: Value, *, block: Block | None = None, state: State | None = None) -> Value:
        st = state if state is not None else self._state
        if v.rep is Rep.INT:
            box = self._graph.emit_at(BoxInt(args=[v]), block=block)
            st.ints[box] = v
        else:
            box = self._graph.emit_at(BoxFloat(args=[v]), block=block)
            st.floats[box] = v
        return box

    def materialize_local(self, index: int, *, block: Block | None = None, state: State | None = None) -> Value:
        """A pending local gets its object. Borrows of the local on the stack become borrows of that."""

        st = state if state is not None else self._state
        v = ta.cast(Value, st.locals[index])
        flag = st.live.pop(index, None)
        obj: Value
        if flag is not None:
            obj = self._graph.emit_at(MaterializeLocal(index=index, args=[v, flag]), block=block)
            st.locals[index] = None
            return obj

        if (inline := self._scopes.inline) is not None:
            obj = self.box_number(v, block=block, state=st)
            inline.owned_locals.add(index)
        else:
            obj = self._graph.emit_at(
                MaterializeLocal(
                    index=index,
                    args=[v],
                    type=int if v.rep is Rep.INT else float,
                ),
                block=block,
            )
            (st.ints if v.rep is Rep.INT else st.floats)[obj] = v

        st.locals[index] = obj
        for e in st.stack:
            if e.local == index:
                e.value, e.owned, e.local = obj, False, None

        return obj

    def materialize_locals(self) -> None:
        for index, v in enumerate(self._state.locals):
            if is_pending(v):
                self.materialize_local(index)

    def materialize_virtual_empty_dict(
            self,
            v: VirtualEmptyDict,
            *,
            block: Block | None = None,
            state: State | None = None,
            inline: Inline | None = None,
            take_local: int | None = None,
            skip_entry: Entry | None = None,
    ) -> tuple[Value, bool]:
        st = state if state is not None else self._state
        ctx = inline if inline is not None else (
            self._scopes.inline if (state is None or state is self._state) else None
        )
        d = self._graph.emit_at(BuildEmptyDict(), block=block)
        slots = [i for i, lv in enumerate(st.locals) if lv is v] if ctx is not None else []

        if take_local is not None and ctx is not None:
            st.locals[take_local] = d
            for sk in slots:
                if sk == take_local:
                    continue
                dk = self._graph.emit_at(Dup(args=[d], type=dict), block=block)
                st.locals[sk] = dk
                ctx.owned_locals.add(sk)
            for e in st.stack:
                if e.value is v:
                    e.value, e.owned = d, False
            return d, True

        if slots and ctx is not None:
            st.locals[slots[0]] = d
            ctx.owned_locals.add(slots[0])
            for sk in slots[1:]:
                dk = self._graph.emit_at(Dup(args=[d], type=dict), block=block)
                st.locals[sk] = dk
                ctx.owned_locals.add(sk)
            for e in st.stack:
                if e.value is v:
                    e.value, e.owned = d, False
            return d, False

        for e in st.stack:
            if e is not skip_entry and e.value is v:
                dk = self._graph.emit_at(Dup(args=[d], type=dict), block=block)
                e.value, e.owned = dk, True
        return d, True

    def boxed(self, entry: Entry, *, block: Block | None = None, state: State | None = None) -> Entry:
        st = state if state is not None else self._state
        v = entry.value
        if entry.local is not None:
            return Entry(self.materialize_local(entry.local, block=block, state=st), owned=False)

        if isinstance(v, VirtualEmptyDict):
            d, own = self.materialize_virtual_empty_dict(v, block=block, state=st, skip_entry=entry)
            return Entry(d, owned=own)

        if isinstance(v, VirtualDict):
            if not v.args:
                return Entry(self._graph.emit_at(BuildEmptyDict(), block=block), owned=True)
            elems_d = [self.boxed(Entry(a, owned=False), block=block, state=st) for a in v.args]
            made_d = self._graph.emit_at(
                BuildDict(
                    args=[e.value for e in elems_d],
                    owned=tuple(e.owned for e in elems_d),
                ),
                block=block,
            )
            return Entry(made_d, owned=True)

        if isinstance(v, VirtualFunc):
            fn = self._graph.emit_at(MakeFunction(args=[v.args[0]]), block=block)
            if len(v.args) > 1:
                cells = [self.boxed(Entry(a, owned=False), block=block, state=st) for a in v.args[1:]]
                tup = self._graph.emit_at(
                    BuildTuple(args=[e.value for e in cells], owned=tuple(e.owned for e in cells)),
                    block=block,
                )
                self._graph.emit_at(SetFuncAttr(args=[fn, tup], oparg=8, owned=True), block=block)
            return Entry(fn, owned=True)

        if isinstance(v, VirtualTuple):
            if not v.args:
                return Entry(self._graph.emit_at(Const(obj=(), type=tuple), block=block), owned=False)
            elems = [self.boxed(Entry(a, owned=False), block=block, state=st) for a in v.args]
            made = self._graph.emit_at(
                BuildTuple(args=[e.value for e in elems], owned=tuple(e.owned for e in elems)),
                block=block,
            )
            return Entry(made, owned=True)

        if v.rep is Rep.REF:
            return entry
        if v.rep in NUMBERS:
            return Entry(self.box_number(v, block=block, state=st), owned=True)
        return Entry(self._graph.emit_at(BoxBool(args=[v]), block=block), owned=False)

    def as_object(self, entry: Entry) -> Entry:
        return self.boxed(entry)

    def materialize_stack(self, *, skip_top: int = 0) -> None:
        st = self._state
        limit = len(st.stack) - skip_top if skip_top else len(st.stack)
        for at in range(limit):
            st.stack[at] = self.boxed(st.stack[at])

    def owned(self, entry: Entry, *, block: Block | None = None, state: State | None = None) -> Value:
        st = state if state is not None else self._state
        boxed = self.boxed(entry, block=block, state=st)
        v = boxed.value
        if boxed.owned or isinstance(v, (Const, Null, BoxBool)):
            return v

        dup = self._graph.emit_at(Dup(args=[v], type=v.type), block=block)
        if v in st.ints:
            st.ints[dup] = st.ints[v]
        if v in st.floats:
            st.floats[dup] = st.floats[v]
        return dup

    def _one_constant(self, v: Value, through: set[Value]) -> Value | None:
        if isinstance(v, (Const, Null)):
            return v
        cfg = self._cfg
        if not isinstance(v, Phi) or len(v.incoming) != cfg.preds.get(cfg.phi_home.get(v, ''), -1):
            return None

        through.add(v)
        found: Value | None = None
        for incoming in v.incoming:
            if incoming in through:
                continue
            one = self._one_constant(incoming, through)
            if one is None or (found is not None and one is not found):
                return None
            found = one

        return found

    def settle(self, depth: int) -> Value:
        st = self._state
        entry = st.stack[-depth]
        if isinstance(entry.value, Phi) and entry.local is None:
            one = self._one_constant(entry.value, set())
            if one is not None:
                st.stack[-depth] = Entry(one)

        return st.stack[-depth].value

    def can_elide_empty_kwargs(self, instr: DecodedInstr) -> bool:
        scopes = self._scopes
        if not self._policy.speculates or instr.oparg != 0:
            return False
        if scopes.inline is None and instr.offset in scopes.root.despecialized:
            return False

        site = scopes.site(instr)
        if site is None or site[1] + 3 >= len(site[0].instrs):
            return False
        load, merge, call = site[0].instrs[site[1] + 1:site[1] + 4]
        if (
                load.opinfo.name not in ('LOAD_FAST', 'LOAD_FAST_BORROW') or
                (merge.opinfo.name, merge.oparg) != ('DICT_MERGE', 1) or
                call.opinfo.name != 'CALL_FUNCTION_EX'
        ):
            return False

        lv = self._state.locals[load.oparg]
        if scopes.inline is not None:
            return (
                isinstance(lv, VirtualEmptyDict) or
                (isinstance(lv, BuildDict) and lv in self._inlining_state.fresh_varkw_dicts)
            )
        code = scopes.code
        if not (code.co_flags & _CO_VARKEYWORDS):
            return False
        varkw_idx = code.co_argcount + code.co_kwonlyargcount + bool(code.co_flags & _CO_VARARGS)
        return (
            load.oparg == varkw_idx and
            (
                lv is None or
                lv is SAFE or
                (
                    isinstance(lv, Value) and
                    lv.rep is Rep.REF and
                    not isinstance(lv, VirtualTuple)
                )
            )
        )
