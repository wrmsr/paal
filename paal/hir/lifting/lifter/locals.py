"""
Layer-4 lifting collaborator: `LocalsLifter`.

Extracted out of the former `LiftContext`: lifts local-variable, cell/closure (`LOAD_DEREF`/`STORE_DEREF`),
spliced-body global (`LOAD_GLOBAL`), and `POP_EXCEPT` instructions using narrow Layer 1-3 capabilities.
"""
import types
import typing as ta

from .... import _rt
from ....bytecode.codeattrs import code_cellvars
from ....bytecode.decoding import DecodedInstr
from ....utils import check
from ...ir.ops import Const
from ...ir.ops import Dup
from ...ir.ops import GuardCell
from ...ir.ops import GuardGlobal
from ...ir.ops import GuardNonNull
from ...ir.ops import LoadField
from ...ir.ops import LoadLocal
from ...ir.ops import Null
from ...ir.ops import PopExcept
from ...ir.ops import ReadGlobal
from ...ir.ops import StoreField
from ...ir.ops import StoreLocal
from ...ir.ops import SwapLocal
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualFunc
from ...ir.ops import VirtualTuple
from ...ir.reps import Rep
from ...ir.values import Phi
from ...ir.values import Value
from ..capabilities.cfgstate import CfgState
from ..capabilities.constants import _CELL_REF
from ..capabilities.constants import _HAS_DEFAULT_FACTORY
from ..capabilities.constants import _MAX_NUMBER_LOCALS
from ..capabilities.effects import FrameEffects
from ..capabilities.framemodel import FrameStateModel
from ..capabilities.graphemit import GraphEmitter
from ..capabilities.policy import CompilePolicy
from ..capabilities.scopes import LiftScopeStack
from ..tracking import NUMBERS
from ..tracking import UNBOUND
from ..tracking import Entry
from ..tracking import Inline
from ..tracking import NotInlinedError
from ..tracking import fixed_type
from ..tracking import is_definition
from ..tracking import is_pending


##


_MISSING: object = object()


class LocalsLifter:
    """Narrow capability-injected lifter for local slots, closure cells, spliced globals, and `POP_EXCEPT`."""

    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            frames: FrameStateModel,
            effects: FrameEffects,
            cfg: CfgState,
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._frames = frames
        self._effects = effects
        self._cfg = cfg

    def load_fast(self, index: int, *, borrow: bool, instr: DecodedInstr | None = None, guard: bool = True) -> None:
        frames = self._frames
        st = frames.state
        ctx = self._scopes.inline
        if ctx is not None:
            if index >= len(st.locals) or index in ctx.maybe_unbound:
                raise NotInlinedError('maybe unbound or freevar local')
            cur = st.locals[index]
            if not isinstance(cur, Value):
                raise NotInlinedError('unbound local')

            if cur.rep is not Rep.REF or borrow:
                st.stack.append(Entry(cur, owned=False))
            else:
                st.stack.append(Entry(frames.owned(Entry(cur, owned=False)), owned=True))
            return

        if guard and ((st.needs_frame_guard_mask >> index) & 1):
            self._effects.flush_frame_guard(check.not_none(instr))

        cur = st.locals[index]
        if is_pending(cur) and index in st.live:
            frames.materialize_local(index)
            cur = None

        if is_pending(cur):
            if borrow:
                st.stack.append(Entry(ta.cast(Value, cur), owned=False, local=index))
                return
            cur = frames.materialize_local(index)

        elif not isinstance(cur, Value):
            cur = st.locals[index] = self._graph.emit_at(LoadLocal(index=index))

        if borrow:
            st.stack.append(Entry(cur, owned=False))
        else:
            st.stack.append(Entry(frames.owned(Entry(cur, owned=False)), owned=True))

    def load_fast_check(self, index: int, instr: DecodedInstr) -> None:
        frames = self._frames
        st = frames.state
        ctx = self._scopes.inline
        if ctx is not None:
            if (
                    index >= len(st.locals) or
                    index in ctx.maybe_unbound or
                    not isinstance(st.locals[index], Value) or
                    isinstance(st.locals[index], (Null, Phi))
            ):
                raise NotInlinedError('LOAD_FAST_CHECK of maybe_unbound local')
            self.load_fast(index, borrow=False, instr=instr)
            return

        if (st.needs_frame_guard_mask >> index) & 1:
            self._effects.flush_frame_guard(instr)

        cur = st.locals[index]
        if is_pending(cur) and index in st.live:
            frames.materialize_local(index)
            cur = None

        if is_pending(cur):
            self.load_fast(index, borrow=False, instr=instr)
            return

        val = cur if isinstance(cur, Value) else self._graph.emit_at(LoadLocal(index=index))
        self._graph.emit_at(GuardNonNull(args=[val], state=frames.frame_state_at(instr)))
        st.locals[index] = val
        st.stack.append(Entry(frames.owned(Entry(val, owned=False)), owned=True))

    def delete_fast_in_body(self, index: int, instr: DecodedInstr) -> bool:
        ctx = self._scopes.inline
        st = self._frames.state
        if ctx is None:
            if self._policy.observed:
                return False
            if any(e.local == index for e in st.stack):
                return False
            cur = st.locals[index]
            stale = bool((st.needs_frame_guard_mask >> index) & 1)
            if stale or not isinstance(cur, Value) or not st.droppable(cur):
                return False
            st.live.pop(index, None)
            self._graph.emit_at(StoreLocal(index=index, args=[self._graph.emit_at(Null())]))
            st.locals[index] = UNBOUND
            return True

        if index >= len(st.locals) or index in ctx.maybe_unbound:
            return False
        cur = st.locals[index]
        if not isinstance(cur, Value) or any(e.local == index for e in st.stack):
            return False

        if index in ctx.owned_locals:
            if ctx.in_loop and any(e.value is cur and not e.owned for e in st.stack):
                return False
            ctx.owned_locals.discard(index)
            if ctx.in_loop:
                self._effects.release(instr, [cur])
            else:
                ctx.deferred.append(cur)

        st.locals[index] = UNBOUND
        return True

    def load_fast_and_clear(self, index: int, instr: DecodedInstr) -> bool:
        if self._scopes.inline is not None:
            return self.load_fast_and_clear_in_body(index)
        if self._policy.observed:
            return False

        frames = self._frames
        st = frames.state
        if any(e.local == index for e in st.stack):
            frames.materialize_local(index)

        cur = st.locals[index]
        st.live.pop(index, None)
        stale = bool((st.needs_frame_guard_mask >> index) & 1)
        if stale and is_pending(cur):
            self._effects.flush_frame_guard(instr)
        st.needs_frame_guard_mask &= ~(1 << index)

        if cur is UNBOUND and not stale:
            st.stack.append(Entry(self._graph.emit_at(Null()), owned=False))
            return True

        if is_pending(cur):
            self._graph.emit_at(StoreLocal(index=index, args=[self._graph.emit_at(Null())]))
            st.stack.append(Entry(ta.cast(Value, cur), owned=False))
            st.locals[index] = UNBOUND
            return True

        old = self._graph.emit_at(SwapLocal(index=index, args=[self._graph.emit_at(Null())]))
        st.stack.append(Entry(old, owned=True))
        st.locals[index] = UNBOUND
        return True

    def load_fast_and_clear_in_body(self, index: int) -> bool:
        ctx = self._scopes.inline
        if ctx is None:
            return False
        st = self._frames.state
        if index in ctx.maybe_unbound:
            raise NotInlinedError('LOAD_FAST_AND_CLEAR of maybe_unbound local')
        cur = st.locals[index]
        if cur is UNBOUND:
            st.stack.append(Entry(self._graph.emit_at(Null()), owned=False))
        elif isinstance(cur, Value):
            was_owned = index in ctx.owned_locals
            ctx.owned_locals.discard(index)
            st.stack.append(Entry(cur, owned=was_owned))
        else:
            raise NotInlinedError('LOAD_FAST_AND_CLEAR')

        st.locals[index] = UNBOUND
        return True

    def store_fast(self, index: int, *, instr: DecodedInstr | None = None, guard: bool = True) -> Value | None:
        frames = self._frames
        st = frames.state
        ctx = self._scopes.inline
        if guard and ctx is None and ((st.needs_frame_guard_mask >> index) & 1) and st.droppable(st.locals[index]):
            self._effects.flush_frame_guard(check.not_none(instr))

        entry = st.stack.pop()
        if any(e.local == index for e in st.stack):
            frames.materialize_local(index)

        if ctx is not None:
            ctx.maybe_unbound.discard(index)
            old_owned: Value | None = None
            if index in ctx.owned_locals:
                ctx.owned_locals.discard(index)
                old_val = ta.cast(Value, st.locals[index])
                if ctx.in_loop:
                    old_owned = old_val
                else:
                    ctx.deferred.append(old_val)

            if (
                    isinstance(entry.value, Null) or
                    (
                        isinstance(entry.value, Phi) and
                        all(isinstance(x, Null) or x is entry.value for x in entry.value.incoming)
                    )
            ):
                st.locals[index] = UNBOUND

            elif (
                    isinstance(entry.value, (VirtualTuple, VirtualEmptyDict)) or
                    (entry.value.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL) and entry.local is None)
            ):
                st.locals[index] = entry.value

            else:
                st.locals[index] = frames.owned(entry)
                ctx.owned_locals.add(index)

            return old_owned

        old = st.locals[index]
        old_safe = st.droppable(old)
        st.live.pop(index, None)
        st.needs_frame_guard_mask &= ~(1 << index)
        if (
                entry.value.rep in NUMBERS and
                entry.local is None and
                old_safe and
                (is_pending(old) or sum(1 for v in st.locals if is_pending(v)) < _MAX_NUMBER_LOCALS)
        ):
            st.locals[index] = entry.value
            return None

        value = frames.owned(entry)
        if isinstance(value, Null):
            st.locals[index] = UNBOUND
        elif isinstance(value, SwapLocal):
            st.locals[index] = None
        else:
            st.locals[index] = value

        if old_safe:
            self._graph.emit_at(StoreLocal(index=index, args=[value]))
            return None

        return self._graph.emit_at(SwapLocal(index=index, args=[value]))

    def store_fast_store_fast(self, instr: DecodedInstr) -> None:
        st = self._frames.state
        i1, i2 = instr.oparg >> 4, instr.oparg & 15
        if (
                self._scopes.inline is None and
                (
                    (((st.needs_frame_guard_mask >> i1) & 1) and st.droppable(st.locals[i1])) or
                    (i2 != i1 and ((st.needs_frame_guard_mask >> i2) & 1) and st.droppable(st.locals[i2]))
                )
        ):
            self._effects.flush_frame_guard(instr)

        self._effects.release(
            instr,
            [
                self.store_fast(i1, instr=instr, guard=False),
                self.store_fast(i2, instr=instr, guard=False),
            ],
        )

    def store_fast_load_fast(self, instr: DecodedInstr) -> None:
        st = self._frames.state
        dst_i, src_i = instr.oparg >> 4, instr.oparg & 15
        if (
                self._scopes.inline is None and
                (
                    (((st.needs_frame_guard_mask >> dst_i) & 1) and st.droppable(st.locals[dst_i])) or
                    (src_i != dst_i and ((st.needs_frame_guard_mask >> src_i) & 1))
                )
        ):
            self._effects.flush_frame_guard(instr)

        old = self.store_fast(dst_i, instr=instr, guard=False)
        self.load_fast(src_i, borrow=False, instr=instr, guard=False)
        self._effects.release(instr, [old])

    def load_deref(self, instr: DecodedInstr) -> bool:
        ctx = self._scopes.inline
        if ctx is not None:
            return self.load_free(instr, ctx)

        cell = self._graph.emit_at(LoadLocal(index=instr.oparg))
        value = self._graph.emit_at(LoadField(
            args=[cell],
            cls=types.CellType,
            offset=_CELL_REF,
            valid_offset=0,
            state=self._frames.frame_state_at(instr),
        ))
        self._frames.state.stack.append(Entry(value, owned=True))
        return True

    def store_deref(self, instr: DecodedInstr) -> bool:
        if self._scopes.inline is not None or self._policy.observed:
            return False
        ver = _rt.type_version(types.CellType)
        if not ver:
            return False

        frames = self._frames
        st = frames.state
        val = st.stack[-1]
        if (
                val.local is not None or
                val.value.rep is not Rep.REF or
                isinstance(val.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc))
        ):
            st.stack[-1] = val = frames.as_object(val)

        state = frames.frame_state_at(instr)
        cell = self._graph.emit_at(LoadLocal(index=instr.oparg))
        was = self._graph.emit_at(StoreField(
            args=[cell, val.value],
            instr=instr,
            version=ver,
            offset=_CELL_REF,
            attr='',
            slot=True,
            keeps=True,
            owned=val.owned,
            rep=Rep.REF,
            state=state,
        ))
        st.stack.pop()
        self._effects.release(instr, [was])
        return True

    def load_free(self, instr: DecodedInstr, body: Inline) -> bool:
        code = self._scopes.code
        at = instr.oparg - (code.co_nlocals + len(code_cellvars(code)))
        if body.local_cells is not None:
            if not 0 <= at < len(body.local_cells):
                return False
            cell_val = body.local_cells[at]
            # A non-resumable splice keeps the caller's CALL as its frame state. Preserve the cell owner
            # for vault validation because that instruction no longer identifies this LOAD_DEREF.
            value = self._graph.emit_at(LoadField(
                args=[cell_val],
                cls=types.CellType,
                offset=_CELL_REF,
                valid_offset=0,
                state=self._frames.frame_state_at(instr),
            ))
            self._frames.state.stack.append(Entry(value, owned=True))
            return True

        if body.func is None:
            return False
        closure = body.func.__closure__
        if closure is None or not 0 <= at < len(closure):
            return False

        cell = closure[at]
        self._graph.pin(cell)
        state = self._frames.frame_state_at(instr)
        try:
            held = cell.cell_contents
        except ValueError:
            return False

        if is_definition(held) or held is _HAS_DEFAULT_FACTORY:
            self._graph.emit_at(GuardCell(cell=cell, obj=held, state=state))
            self._graph.pin(held)
            self._frames.state.stack.append(Entry(self._graph.emit_at(Const(obj=held, type=fixed_type(held)))))
            return True

        where = self._graph.emit_at(Const(obj=cell))
        value = self._graph.emit_at(LoadField(
            args=[where],
            cls=types.CellType,
            offset=_CELL_REF,
            valid_offset=0,
            state=state,
        ))
        self._frames.state.stack.append(Entry(value, owned=True))
        return True

    def body_global(self, instr: DecodedInstr) -> bool:
        ctx = self._scopes.inline
        if ctx is None or not _rt.global_watch_available():
            return False

        func = ctx.func
        raw_bi: object = _MISSING
        if func is not None:
            globals_ = func.__globals__
            builtins_ = func.__builtins__  # type: ignore[attr-defined,unused-ignore]
        elif self._policy.dicts is not None:
            globals_, builtins_ = self._policy.dicts
            if type(globals_) is not dict:
                return False
            raw_bi = globals_.get('__builtins__', _MISSING)
            if type(raw_bi) is dict:
                builtins_ = raw_bi
            elif type(raw_bi) is types.ModuleType:
                builtins_ = raw_bi.__dict__
            else:
                return False
        else:
            return False

        if type(globals_) is not dict or type(builtins_) is not dict:
            return False

        name = self._scopes.code.co_names[instr.oparg >> 1]
        from_builtins = False
        if name in globals_:
            found = globals_[name]
        elif name in builtins_:
            found = builtins_[name]
            from_builtins = True
        else:
            return False

        if type(found) is types.LazyImportType:
            return False

        st = self._frames.state
        state = self._frames.frame_state_at(instr)
        if func is None and from_builtins:
            # Local functions (`lambda` / `<genexpr>`) capture `globals['__builtins__']` at `MAKE_FUNCTION`, not the
            # enclosing function's `__builtins__`. Watch `globals['__builtins__']` (0 hot insns via DepSet).
            self._graph.emit_at(GuardGlobal(
                global_name='__builtins__',
                obj=raw_bi,
                globals=globals_,
                builtins=builtins_,
                state=state,
            ))
            self._graph.pin(raw_bi)
        # Read large tables through the callee's watched cell, as an out-of-line call would. Baking the
        # entire table into each caller can make an otherwise portable splice impossible to validate.
        if (type(found) is tuple or type(found) is frozendict) and len(found) > 64:
            value = self._graph.emit_at(ReadGlobal(
                global_name=name,
                globals=globals_,
                builtins=builtins_,
                own=False,
                state=state,
            ))
            st.stack.append(Entry(value, owned=True))
        else:
            self._graph.emit_at(GuardGlobal(
                global_name=name,
                obj=found,
                globals=globals_,
                builtins=builtins_,
                state=state,
            ))
            self._graph.pin(found)
            st.stack.append(Entry(self._graph.emit_at(Const(obj=found, type=fixed_type(found)))))
        if func is not None:
            self._graph.pin(func)
        if instr.oparg & 1:
            st.stack.append(Entry(self._graph.emit_at(Null())))
        return True

    def pop_except(self, instr: DecodedInstr) -> bool:
        cfg = self._cfg
        if (
                self._scopes.inline is not None or
                self._policy.observed or
                (not cfg.in_stopval_landing and instr.offset not in cfg.landing_pop_except_offsets)
        ):
            return False
        st = self._frames.state
        if not st.stack:
            return False
        self._frames.settle(1)
        top = st.stack.pop()
        val = top.value
        if val.rep is not Rep.REF:
            st.stack.append(top)
            return False
        if not top.owned:
            val = self._graph.emit_at(Dup(args=[val], type=val.type))
        state = self._frames.frame_state(instr)
        then = self._scopes.after(instr)
        self._graph.emit_at(PopExcept(args=[val], next_offset=then.resume_offset, state=state))
        return True
