"""CFG ordering, exception landings, cold-branch pruning, and block/terminator lifting."""
import types
import typing as ta

from .... import _rt
from ....bytecode.codeattrs import code_bytes
from ....bytecode.decoding import Block as DecodedBlock
from ....bytecode.decoding import DecodedInstr
from ....bytecode.decoding import UnsupportedError
from ....bytecode.decoding import decode
from ....sites.handlers import handler_unseen_info
from ....utils import check
from ...ir.graphs import Block
from ...ir.graphs import Branch
from ...ir.graphs import ForIter
from ...ir.graphs import Jump
from ...ir.graphs import Leave
from ...ir.graphs import Raise
from ...ir.graphs import ResumePoint
from ...ir.graphs import Return
from ...ir.graphs import Send
from ...ir.graphs import Term
from ...ir.graphs import Yield
from ...ir.ops import BackEdge
from ...ir.ops import Call
from ...ir.ops import CallBuiltin
from ...ir.ops import CallC
from ...ir.ops import CallKnown
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import GuardGlobal
from ...ir.ops import IsNone
from ...ir.ops import IsTrue
from ...ir.ops import Landing
from ...ir.ops import LoadStack
from ...ir.reps import Rep
from ...ir.states import FrameState
from ...ir.values import Phi
from ...ir.values import Value
from ...profiling.kinds.branches import Branches
from ...profiling.kinds.operand_types import OperandTypes
from ...profiling.kinds.receivers import Receivers
from ..errors import HirUnsupportedError
from ..tracking import NO_FINALIZER
from ..tracking import UNBOUND
from ..tracking import Entry
from ..tracking import State
from ..tracking import TypeFact
from .constants import _CODEUNIT
from .constants import _COLD_BRANCH_MIN
from .constants import _COLD_CONST_RET_PRE
from .constants import _COLD_HARMFUL_OPS
from .constants import _COMMON_CONSTANTS
from .constants import _INTERPRETED
from .constants import _ITER_ELEM_TYPES
from .constants import _LOOP_KINDS
from .constants import _VIRTUAL_CONTAINER_OPS
from .constants import _VIRTUAL_STACK_OPS


if ta.TYPE_CHECKING:
    from .core import Lifter


##


class ControlLifter:
    """Handles CFG traversal, exception landings, cold-branch pruning, and block terminators for `Lifter`."""

    _ELIDABLE_EXCS: ta.ClassVar[tuple[tuple[str, type[BaseException]], ...]] = (
        ('AttributeError', AttributeError),
        ('KeyError', KeyError),
    )

    def __init__(self, lifter: Lifter) -> None:
        super().__init__()
        self._lf = lifter

    # exception landings

    def find_landings(self, order: ta.Sequence[DecodedBlock]) -> None:
        lf = self._lf
        # Only in code compiled for its dicts: the handler's exception name is then a name of those dicts, which a
        # guard at each read holds to the builtin (see `landing`).
        if not lf._watched or lf._dicts is None or not _rt.global_watch_available():  # noqa: SLF001
            return
        globals_, builtins_ = lf._dicts  # noqa: SLF001
        if type(globals_) is not dict or type(builtins_) is not dict:
            return
        avail = [
            exc_name
            for exc_name, exc_cls in self._ELIDABLE_EXCS
            if globals_.get(exc_name, builtins_.get(exc_name)) is exc_cls
        ]
        if not avail:
            return
        seen: set[int] = set()
        for block in order:
            for instr in block.instrs:
                h = instr.handler
                if h is None or h.target in seen:
                    continue
                seen.add(h.target)
                entry = lf._by_label.get(f'bb{h.target}')  # noqa: SLF001
                if entry is None or len(entry.successors) != 2:
                    continue

                for exc_name in avail:
                    info = handler_unseen_info(
                        lf._decoded,  # noqa: SLF001
                        h,
                        lf._code.co_names,  # noqa: SLF001
                        lf._code.co_consts,  # noqa: SLF001
                        exc_name,
                    )
                    if info is not None and all(g in globals_ or g in builtins_ for g in info.globals_read):
                        # (handler match's first block branches to re-raise when taken, else into body)
                        lf._landings[h.target] = (entry.successors[1], exc_name, info)  # noqa: SLF001
                        break

    def landing(self, instr: DecodedInstr, state: FrameState, exc_name: str = 'AttributeError') -> Landing | None:
        lf = self._lf
        if lf._inline is not None:  # noqa: SLF001
            if lf._inline.parent_frame is not None or instr.handler is not None:  # noqa: SLF001
                return None
            caller_instr = lf._inline.call_state.instr  # noqa: SLF001
            h = caller_instr.handler
            lasti_off = caller_instr.offset
        else:
            h = instr.handler
            lasti_off = instr.offset

        if h is None:
            return None
        found = lf._landings.get(h.target)  # noqa: SLF001
        if found is None or found[1] != exc_name:
            return None
        info = found[2]
        if info.int_locals or info.scalar_locals:
            if lf._inline is not None:  # noqa: SLF001
                return None
            st_locals = lf._state.locals  # noqa: SLF001
            for idx in info.int_locals:
                lv = st_locals[idx]
                if not (isinstance(lv, Value) and (lv.rep is Rep.INT or lf.known_type(lv) is int)):
                    return None

            for idx in info.scalar_locals:
                lv = st_locals[idx]
                if lv is UNBOUND:
                    continue
                if not (
                        isinstance(lv, Value) and
                        (
                            lv.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL) or
                            lf.known_type(lv) in (int, float, str, bytes, bool, type(None))
                        )
                ):
                    return None

        exc_cls = AttributeError if exc_name == 'AttributeError' else KeyError
        globals_, builtins_ = check.not_none(lf._dicts)  # noqa: SLF001
        if exc_name in globals_ and type(globals_[exc_name]) is types.LazyImportType:
            return None
        resolved_globals: list[tuple[str, object]] = []
        for gname in info.globals_read:
            if gname in globals_:
                gval = globals_[gname]
            elif gname in builtins_:
                gval = builtins_[gname]
            else:
                return None

            if type(gval) is types.LazyImportType:
                return None
            resolved_globals.append((gname, gval))

        ar = lf._arena  # noqa: SLF001
        lf._emit(ar.alloc(  # noqa: SLF001
            GuardGlobal,
            global_name=exc_name,
            obj=exc_cls,
            globals=globals_,
            builtins=builtins_,
            own=True,
            state=state,
        ))
        for gname, gval in resolved_globals:
            lf.pin(gval)
            lf._emit(ar.alloc(  # noqa: SLF001
                GuardGlobal,
                global_name=gname,
                obj=gval,
                globals=globals_,
                builtins=builtins_,
                own=True,
                state=state,
            ))

        return Landing(
            entry=lf._landing_entries[found[0]],  # noqa: SLF001
            level=h.level,
            lasti=lasti_off if h.lasti else None,
        )

    # graph shape

    @staticmethod
    def cut(block: DecodedBlock) -> int | None:
        """
        Where in a block the interpreter takes the frame for good: at an instruction this code never runs
        (_INTERPRETED) - the index of the first, if the block has one. Nothing of the block after it is lifted, and
        the block goes nowhere.
        """

        for at, instr in enumerate(block.instrs):
            if instr.opinfo.name in _INTERPRETED:
                return at
        return None

    def ways(self, block: DecodedBlock) -> tuple[str, ...]:
        """
        Where a block can go: the bytecode's own edges, and - from any instruction of it a handler protects - the
        handler. For the order blocks are lifted in and for what a loop consists of; nothing is carried along the
        way to a handler, which finds what it needs in the frame.
        """

        lf = self._lf
        cut = self.cut(block)
        ways = list(block.successors) if cut is None else []
        for instr in block.instrs if cut is None else block.instrs[:cut + 1]:
            if instr.handler is not None:
                label = f'bb{instr.handler.target}'
                if label in lf._by_label and label not in ways:  # noqa: SLF001
                    ways.append(label)

        return tuple(ways)

    def order(self) -> list[DecodedBlock]:
        """The blocks reached from the entry - handlers too, from what they protect - in reverse postorder."""

        lf = self._lf
        entry = lf._by_label[lf._decoded.entry_label]  # noqa: SLF001
        seen = {entry.label}
        post: list[DecodedBlock] = []
        stack: list[tuple[DecodedBlock, int]] = [(entry, 0)]
        ways = {b.label: self.ways(b) for b in lf._decoded.blocks}  # noqa: SLF001
        while stack:
            block, i = stack.pop()
            if i < len(ways[block.label]):
                stack.append((block, i + 1))
                nxt = lf._by_label[ways[block.label][i]]  # noqa: SLF001
                if nxt.label not in seen:
                    seen.add(nxt.label)
                    stack.append((nxt, 0))
            else:
                post.append(block)

        post.reverse()
        return post

    # block pattern recognizers & lifting

    def await_target(self, block: DecodedBlock) -> str | None:
        """
        Recognize an immediate `await <call>` tail (`CALL`/`CALL_KW`, `GET_AWAITABLE`, `PUSH_NULL`,
        `LOAD_COMMON_CONSTANT None` / `LOAD_CONST None` -> `SEND(end, yield)` -> `YIELD_VALUE 1` ->
        `JUMP_BACKWARD_NO_INTERRUPT(send)` with `end` starting at `END_SEND`). Returns `end_label` so a
        direct-awaited coroutine can skip coroutine allocation and `SEND`.
        """

        lf = self._lf
        if lf._inline is not None or lf._recorder is not None or lf._observed:  # noqa: SLF001
            return None
        instrs = block.instrs
        if len(instrs) < 4 or len(block.successors) != 1 or instrs[-1].opinfo.control != 'next':
            return None
        call_ins, await_ins, null_ins, none_ins = instrs[-4], instrs[-3], instrs[-2], instrs[-1]
        none_ok = (
            (none_ins.opinfo.name == 'LOAD_COMMON_CONSTANT' and _COMMON_CONSTANTS[none_ins.oparg] is None) or
            (none_ins.opinfo.name == 'LOAD_CONST' and lf._code.co_consts[none_ins.oparg] is None)  # noqa: SLF001
        )
        if (
                call_ins.opinfo.name not in ('CALL', 'CALL_KW') or
                await_ins.opinfo.name != 'GET_AWAITABLE' or
                await_ins.oparg not in (0, 1, 2) or
                null_ins.opinfo.name != 'PUSH_NULL' or
                not none_ok
        ):
            return None

        send_lbl = block.successors[0]
        send_blk = lf._by_label.get(send_lbl)  # noqa: SLF001
        if (
                send_blk is None or
                len(send_blk.instrs) != 1 or
                send_blk.instrs[0].opinfo.name != 'SEND' or
                len(send_blk.successors) != 2 or
                self.cut(send_blk) is not None
        ):
            return None

        end_lbl, yield_lbl = send_blk.successors
        end_blk = lf._by_label.get(end_lbl)  # noqa: SLF001
        yield_blk = lf._by_label.get(yield_lbl)  # noqa: SLF001
        if (
                end_blk is None or
                not end_blk.instrs or
                end_blk.instrs[0].opinfo.name != 'END_SEND' or
                yield_blk is None or
                len(yield_blk.instrs) != 1 or
                yield_blk.instrs[0].opinfo.name != 'YIELD_VALUE' or
                yield_blk.instrs[0].oparg != 1 or
                len(yield_blk.successors) != 1
        ):
            return None

        res_blk = lf._by_label.get(yield_blk.successors[0])  # noqa: SLF001
        if (
                res_blk is None or
                not res_blk.instrs or
                res_blk.instrs[-1].opinfo.name != 'JUMP_BACKWARD_NO_INTERRUPT' or
                res_blk.successors != (send_lbl,)
        ):
            return None

        # Ensure `send_blk` is only entered from this block and its own yield-resume loop.
        if lf._preds.get(send_lbl, 0) != 2:  # noqa: SLF001
            return None
        return end_lbl

    def any_all_genexpr_target(self, block: DecodedBlock) -> tuple[object, str, str] | None:
        """
        Recognize CPython 3.15's bytecode-inlined `any(<genexpr>)` / `all(<genexpr>)` loop immediately following
        `CALL 0; PUSH_NULL` at the end of `block`:
            CALL 0, PUSH_NULL -> for_blk(FOR_ITER -> ex_lbl, body_lbl)
            body_lbl: TO_BOOL, POP_JUMP_IF_{TRUE|FALSE}(short_lbl, back_lbl)
            back_lbl: JUMP_BACKWARD -> for_blk
        Returns `(any|all, ex_lbl, short_lbl)` when matched and `for_blk` is only entered from `block` + `back_lbl`.
        """

        lf = self._lf
        if lf._inline is not None or lf._recorder is not None or lf._observed:  # noqa: SLF001
            return None
        if (
                len(block.instrs) < 2 or
                block.instrs[-2].opinfo.name != 'CALL' or
                block.instrs[-2].oparg != 0 or
                block.instrs[-1].opinfo.name != 'PUSH_NULL'
        ):
            return None
        if len(block.successors) != 1 or block.instrs[-1].opinfo.control != 'next':
            return None
        for_lbl = block.successors[0]
        if lf._preds.get(for_lbl, 0) != 2:  # noqa: SLF001
            return None
        for_blk = lf._by_label.get(for_lbl)  # noqa: SLF001
        if (
                for_blk is None or
                len(for_blk.instrs) != 1 or
                for_blk.instrs[0].opinfo.name != 'FOR_ITER' or
                len(for_blk.successors) != 2 or
                self.cut(for_blk) is not None
        ):
            return None

        ex_lbl, body_lbl = for_blk.successors
        body_blk = lf._by_label.get(body_lbl)  # noqa: SLF001
        if (
                body_blk is None or
                len(body_blk.instrs) != 2 or
                body_blk.instrs[0].opinfo.name != 'TO_BOOL' or
                body_blk.instrs[1].opinfo.name not in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE') or
                len(body_blk.successors) != 2
        ):
            return None

        short_lbl, back_lbl = body_blk.successors
        back_blk = lf._by_label.get(back_lbl)  # noqa: SLF001
        if (
                back_blk is None or
                len(back_blk.instrs) != 1 or
                back_blk.instrs[0].opinfo.name != 'JUMP_BACKWARD' or
                back_blk.successors != (for_lbl,)
        ):
            return None

        reducer: object = any if body_blk.instrs[1].opinfo.name == 'POP_JUMP_IF_TRUE' else all
        return reducer, ex_lbl, short_lbl

    def block(self, block: DecodedBlock) -> None:
        lf = self._lf
        if block.label not in lf._joins and block.label not in lf._entry_states:  # noqa: SLF001
            return  # unreachable block (e.g. SEND/YIELD_VALUE loop bypassed by direct await)
        target = lf._blocks[block.label]  # noqa: SLF001
        lf._cur = target  # noqa: SLF001
        lf._state = st = (  # noqa: SLF001
            lf._joins_lifter.open_join(block)  # noqa: SLF001
            if block.label in lf._joins else  # noqa: SLF001
            lf._entry_states.pop(block.label)  # noqa: SLF001
        )
        if len(st.stack) != block.entry_depth:
            raise HirUnsupportedError(
                'stack',
                f'{block.label} entered {len(st.stack)} deep, expected {block.entry_depth}',
            )

        cut = self.cut(block)
        if cut is not None:
            for instr in block.instrs[:cut]:
                lf._instr(instr)  # noqa: SLF001
            lf._materialize_locals()  # noqa: SLF001
            lf._materialize_stack()  # noqa: SLF001
            lf._cur.term = lf._arena.alloc(Leave, state=lf._frame_state(block.instrs[cut]))  # noqa: SLF001
            return

        if (end_lbl := self.await_target(block)) is not None:
            self._lift_await_block(block, end_lbl)
            return

        if (aa_info := self.any_all_genexpr_target(block)) is not None:
            self._lift_any_all_block(block, aa_info)
            return

        last = block.instrs[-1]
        control = last.opinfo.control
        instrs_body = (
            block.instrs if (control == 'next' and lf._recorder is None) else block.instrs[:-1]  # noqa: SLF001
        )
        idx_i = 0
        while idx_i < len(instrs_body):
            ins = instrs_body[idx_i]
            if (
                    lf._inline is None and  # noqa: SLF001
                    lf._recorder is None and  # noqa: SLF001
                    ins.opinfo.name == 'CALL' and
                    ins.oparg == 0 and
                    idx_i + 1 < len(instrs_body) and
                    instrs_body[idx_i + 1].opinfo.name == 'CALL' and
                    instrs_body[idx_i + 1].oparg == 1 and
                    lf._inliner.try_fuse_genexpr(ins, instrs_body[idx_i + 1])  # noqa: SLF001
            ):
                idx_i += 2
                continue

            lf._instr(ins)  # noqa: SLF001
            idx_i += 1

        if control != 'next' and lf._recorder is not None:  # noqa: SLF001
            lf._recorder.before(last)  # noqa: SLF001

        fn = lf._control_table.get(control)  # noqa: SLF001
        if fn is None:
            fn = lf._control_fallback  # noqa: SLF001
        lf._cur.term = check.not_none(check.not_none(fn)((self, block), last))  # noqa: SLF001

    def _lift_await_block(self, block: DecodedBlock, end_lbl: str) -> None:
        lf = self._lf
        for instr in block.instrs[:-4]:
            lf._instr(instr)  # noqa: SLF001
        lf._await_end = lf._by_label[end_lbl].instrs[0]  # noqa: SLF001
        lf._await_done = False  # noqa: SLF001
        try:
            lf._instr(block.instrs[-4])  # noqa: SLF001
        finally:
            lf._await_end = None  # noqa: SLF001

        if lf._await_done:  # noqa: SLF001
            lf._await_done = False  # noqa: SLF001
            lf._cur.term = lf._arena.alloc(  # noqa: SLF001
                Jump, target=lf._edge(lf._cur, end_lbl, lf._state, two_way=False),  # noqa: SLF001
            )
            return

        lf._instr(block.instrs[-3])  # noqa: SLF001
        lf._instr(block.instrs[-2])  # noqa: SLF001
        lf._instr(block.instrs[-1])  # noqa: SLF001
        lf._cur.term = lf._arena.alloc(  # noqa: SLF001
            Jump, target=lf._edge(lf._cur, block.successors[0], lf._state, two_way=False),  # noqa: SLF001
        )

    def _lift_any_all_block(self, block: DecodedBlock, aa_info: tuple[object, str, str]) -> None:
        lf = self._lf
        for ins in block.instrs[:-2]:
            lf._instr(ins)  # noqa: SLF001
        aa_reducer, aa_ex_lbl, aa_short_lbl = aa_info
        if lf._inliner.try_fuse_any_all_genexpr(block.instrs[-2], aa_reducer, aa_ex_lbl, aa_short_lbl):  # noqa: SLF001
            return
        lf._instr(block.instrs[-2])  # noqa: SLF001
        lf._instr(block.instrs[-1])  # noqa: SLF001
        lf._cur.term = lf._arena.alloc(  # noqa: SLF001
            Jump, target=lf._edge(lf._cur, block.successors[0], lf._state, two_way=False),  # noqa: SLF001
        )

    # control-rule terminator handlers

    def term_next(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        lf = self._lf
        if lf._recorder is not None:  # noqa: SLF001
            lf._instr(last)  # noqa: SLF001
        return lf._arena.alloc(  # noqa: SLF001
            Jump, target=lf._edge(lf._cur, block.successors[0], lf._state, two_way=False),  # noqa: SLF001
        )

    def term_jump(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        lf = self._lf
        if last.opinfo.name == 'JUMP_BACKWARD':
            # the periodic check, with locals pending: written back on the way that may run Python, by the
            # lowering - which then asks after the frame itself (ops.BackEdge)
            if lf._observed:  # noqa: SLF001
                lf._materialize_locals()  # noqa: SLF001
            lf._materialize_stack()  # noqa: SLF001
            lf._emit(lf._arena.alloc(BackEdge, instr=last, state=lf._frame_state(last)))  # noqa: SLF001
            if lf._observed:  # noqa: SLF001
                lf._forget()  # noqa: SLF001

        return lf._arena.alloc(  # noqa: SLF001
            Jump, target=lf._edge(lf._cur, block.successors[0], lf._state, two_way=False),  # noqa: SLF001
        )

    def term_return(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        lf = self._lf
        entry = lf._state.stack.pop()  # noqa: SLF001
        if entry.local is not None or type(entry.value) in _VIRTUAL_STACK_OPS:
            entry = lf._boxed(entry)  # noqa: SLF001
        return lf._arena.alloc(Return, value=entry.value, owned=entry.owned)  # noqa: SLF001

    def term_raise(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        lf = self._lf
        lf._materialize_locals()  # noqa: SLF001
        lf._materialize_stack()  # noqa: SLF001
        return lf._arena.alloc(Raise, instr=last, state=lf._frame_state(last))  # noqa: SLF001

    # cold-branch pruning & handler queries

    @staticmethod
    def _is_const_return_block(blk: DecodedBlock) -> bool:
        if not blk.instrs:
            return False
        if blk.instrs[-1].opinfo.control != 'return':
            return False
        return all(i.opinfo.name in _COLD_CONST_RET_PRE for i in blk.instrs[:-1])

    def _is_always_raising_call_block(self, blk: DecodedBlock) -> bool:
        """
        True for tiny zero-sample cold blocks (e.g. `check(False)` / `die(...)` / `err(...)`) whose only call is to
        a known global function proven by its decoded bytecode to raise unconditionally (or on constant falsy arg 0).
        Safe as a pure cold-branch-pruning heuristic because pruning emits `Leave` to run the exact bytecode.
        """

        lf = self._lf
        if lf._dicts is None or not blk.instrs or len(blk.instrs) > 8:  # noqa: SLF001
            return False
        first = blk.instrs[0]
        if first.opinfo.name != 'LOAD_GLOBAL':
            return False
        gname = lf._code.co_names[first.oparg >> 1]  # noqa: SLF001
        globals_, builtins_ = lf._dicts  # noqa: SLF001
        if type(globals_) is not dict or type(builtins_) is not dict:
            return False
        fn = globals_.get(gname)
        if fn is None and gname not in globals_:
            fn = builtins_.get(gname)
        if type(fn) is not types.FunctionType:
            return False
        code = fn.__code__
        if len(code_bytes(code)) > 160:
            return False
        try:
            dec = decode(code, refuse_instrumented=True)
        except UnsupportedError:
            return False
        if any(i.handler is not None for i in dec.instrs):
            return False
        if not any(b.instrs and b.instrs[-1].opinfo.control in ('raise', 'reraise') for b in dec.blocks):
            return False

        # Case 1: unconditional raiser (zero `return` blocks anywhere in callee, e.g. `die(...)`, `err(...)`).
        if not any(b.instrs and b.instrs[-1].opinfo.control == 'return' for b in dec.blocks):
            return True

        # Case 2: assertion helper (`if not cond: raise ...`) invoked with a constant falsy arg 0.
        if len(blk.instrs) < 3:
            return False
        a0 = blk.instrs[1]
        falsy_arg0 = False
        if a0.opinfo.name == 'LOAD_CONST':
            c = lf._code.co_consts[a0.oparg]  # noqa: SLF001
            falsy_arg0 = c is False or c is None or (type(c) is int and c == 0)
        elif a0.opinfo.name == 'LOAD_SMALL_INT':
            falsy_arg0 = a0.oparg == 0
        elif a0.opinfo.name == 'LOAD_COMMON_CONSTANT':
            c = _COMMON_CONSTANTS[a0.oparg]
            falsy_arg0 = c is False or c is None
        if not falsy_arg0:
            return False

        by_lbl = {b.label: b for b in dec.blocks}
        eb = by_lbl.get(dec.entry_label)
        if eb is None or len(eb.successors) != 2:
            return False
        e_ins = [i for i in eb.instrs if i.opinfo.name != 'RESUME']
        if not (
                len(e_ins) in (2, 3) and
                e_ins[0].opinfo.name in ('LOAD_FAST', 'LOAD_FAST_BORROW') and
                e_ins[0].oparg == 0 and
                e_ins[-1].opinfo.name == 'POP_JUMP_IF_TRUE' and
                (len(e_ins) == 2 or e_ins[1].opinfo.name == 'TO_BOOL')
        ):
            return False

        # Verify every reachable block on the falsy (`fall`) arm ends in `raise`/`reraise` (never `return`).
        seen: set[str] = set()
        work = [eb.successors[1]]
        saw_raise = False
        while work:
            lbl = work.pop()
            if lbl in seen:
                continue
            seen.add(lbl)
            b = by_lbl.get(lbl)
            if b is None or not b.instrs:
                return False
            ctrl = b.instrs[-1].opinfo.control
            if ctrl == 'return':
                return False
            if ctrl in ('raise', 'reraise'):
                saw_raise = True
                continue
            if not b.successors:
                return False
            work.extend(b.successors)
        return saw_raise

    def _cold_arm_worth_pruning(
            self,
            cold_lbl: str,
            hot_lbl: str,
            by_label: ta.Mapping[str, DecodedBlock],
            *,
            in_inline: bool,
    ) -> bool:
        lf = self._lf
        if cold_lbl == hot_lbl:
            return False
        blk = by_label.get(cold_lbl)
        if blk is None:
            return False

        if (
                len(blk.instrs) == 1 and
                blk.instrs[0].opinfo.control == 'jump' and
                len(blk.successors) == 1 and
                blk.successors[0] != hot_lbl
        ):
            nxt = by_label.get(blk.successors[0])
            if nxt is not None:
                blk = nxt

        if not in_inline and self._is_always_raising_call_block(blk):
            return True

        if not in_inline and len(lf._code.co_code) > 512:  # noqa: SLF001
            # In large non-frameless functions, pruning a mid-function non-terminating cold branch risks kicking
            # hundreds of lines of hot code into `_PyEval_EvalFrameDefault` on a single rare case; only prune
            # terminating arms (`return`/`raise`) there.
            if not blk.instrs or blk.instrs[-1].opinfo.control not in ('return', 'raise', 'reraise'):
                return False

        for instr in blk.instrs:
            name = instr.opinfo.name
            if name in _COLD_HARMFUL_OPS or name in _INTERPRETED:
                return True
            if name in ('LOAD_ATTR', 'STORE_ATTR') and lf.profile.read(Receivers, instr.offset) is None:
                return True
            if (
                    name in ('BINARY_OP', 'BINARY_SUBSCR', 'STORE_SUBSCR') and
                    lf._profile.read(OperandTypes, instr.offset) is None  # noqa: SLF001
            ):
                return True

        if in_inline and self._is_const_return_block(blk):
            hot_blk = by_label.get(hot_lbl)
            if hot_blk is not None and not self._is_const_return_block(hot_blk):
                return True

        return False

    def is_reraise_only_handler(self, instr: DecodedInstr) -> bool:
        lf = self._lf
        if instr.handler is None:
            return False
        start = f'bb{instr.handler.target}'
        if start not in lf._by_label:  # noqa: SLF001
            return False
        seen: set[str] = set()
        work = [start]
        while work:
            lbl = work.pop()
            if lbl in seen:
                continue
            seen.add(lbl)
            if len(seen) > 16:
                return False
            blk = lf._by_label.get(lbl)  # noqa: SLF001
            if blk is None or not blk.instrs:
                return False
            for ins in blk.instrs:
                if ins.opinfo.name in ('CHECK_EXC_MATCH', 'POP_EXCEPT', 'CLEANUP_THROW'):
                    return False
            ctrl = blk.instrs[-1].opinfo.control
            if ctrl == 'reraise':
                continue
            if ctrl in ('return', 'yield', 'send'):
                return False
            for s in blk.successors:
                if s not in seen:
                    work.append(s)
        return bool(seen)

    def is_cold_exc_handler(self, instr: DecodedInstr) -> bool:
        """
        Whether `instr.handler` starts with a profiled `except <Exc>:` match (`CHECK_EXC_MATCH` ->
        `POP_JUMP_IF_FALSE`) whose `Branches` counter recorded zero executions during first-tier profiling.
        """

        lf = self._lf
        if instr.handler is None or not lf._speculates:  # noqa: SLF001
            return False
        lbl = f'bb{instr.handler.target}'
        if lf._inline is None:  # noqa: SLF001
            blk = lf._by_label.get(lbl)  # noqa: SLF001
        else:
            blk = next((b for b in lf._decoded.blocks if b.label == lbl), None)  # noqa: SLF001
        if blk is None or not blk.instrs:
            return False
        last = blk.instrs[-1]
        if last.opinfo.name != 'POP_JUMP_IF_FALSE':
            return False
        if not any(i.opinfo.name == 'CHECK_EXC_MATCH' for i in blk.instrs):
            return False
        counts = lf._profile.read(Branches, last.offset)  # noqa: SLF001
        return counts is not None and sum(counts) == 0

    def cold_branch_way(
            self,
            last: DecodedInstr,
            when_set: str,
            when_clear: str,
            by_label: ta.Mapping[str, DecodedBlock],
            *,
            in_inline: bool,
    ) -> int | None:
        lf = self._lf
        if lf._recorder is not None or lf._observed:  # noqa: SLF001
            return None
        if last.offset in (lf._callee_despecialized if in_inline else lf._despecialized):  # noqa: SLF001
            return None
        counts = lf._profile.read(Branches, last.offset)  # noqa: SLF001
        if counts is None:
            return None

        name = last.opinfo.name
        if name in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE'):
            if counts[0] != 0 or counts[3] != 0:
                return None
            c0, c1 = counts[2], counts[1]
        elif name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE'):
            c0, c1 = counts[0], counts[1] + counts[2] + counts[3]
        else:
            return None

        if c0 == 0 and c1 >= _COLD_BRANCH_MIN:
            cold, cold_lbl, hot_lbl = 0, when_set, when_clear
        elif c1 == 0 and c0 >= _COLD_BRANCH_MIN:
            cold, cold_lbl, hot_lbl = 1, when_clear, when_set
        else:
            return None

        if not self._cold_arm_worth_pruning(cold_lbl, hot_lbl, by_label, in_inline=in_inline):
            return None

        if not in_inline:
            # Never prune a top-level branch arm that can reach an unopened loop header, exception handler, or
            # yield/send resume point. Reaching an already-opened enclosing loop header (e.g. a cold `elif` tail
            # continuing the loop) is safe: simply stop walking past that header.
            cur_site = lf._site(last)  # noqa: SLF001
            cur_label = cur_site[0].label if cur_site is not None else ''
            seen: set[str] = set()
            work = [cold_lbl]
            while work:
                lbl = work.pop()
                if lbl in seen or lbl == hot_lbl:
                    continue
                seen.add(lbl)
                if lbl in lf._loops:  # noqa: SLF001
                    if (
                            lbl in lf._joins and  # noqa: SLF001
                            lf._joins[lbl].opened and  # noqa: SLF001
                            cur_label in lf._loop_members.get(lbl, ())  # noqa: SLF001
                    ):
                        continue
                    return None
                if lbl in lf._handlers or lbl in lf._landing_entries:  # noqa: SLF001
                    return None
                blk = by_label.get(lbl)
                if blk is not None:
                    if blk.instrs and blk.instrs[-1].opinfo.control in ('yield', 'send'):
                        return None
                    for s in self.ways(blk):
                        if s not in seen:
                            work.append(s)

        return cold

    # complex terminators

    def branch(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        lf = self._lf
        st = lf._state  # noqa: SLF001
        ar = lf._arena  # noqa: SLF001
        taken, fall = block.successors
        name = last.opinfo.name
        top = st.stack[-1]
        cond: Value
        when_set, when_clear = taken, fall
        ran = False
        given_up: Value | None = None
        close_on_hot: Value | None = None
        cold_way: int | None = None
        pre_state: FrameState | None = None

        if (
                name in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE') and
                top.value.rep in (Rep.BOOL, Rep.REF) and
                type(top.value) not in _VIRTUAL_STACK_OPS
        ):
            # What these two pop is True or False itself: the compiler puts a TO_BOOL before them unless the
            # instruction before makes one of the two (a comparison, `in`, `is`, `not`), and the interpreter's own
            # test is which of the two objects it is. So is this one, whatever is known of the value's type; and
            # the reference, to an object nobody counts, is simply dropped.
            if name == 'POP_JUMP_IF_FALSE':
                when_set, when_clear = fall, taken
            if not isinstance(top.value, (Const, ConstBool)):
                by_lbl = lf._by_label  # noqa: SLF001
                cold_way = self.cold_branch_way(last, when_set, when_clear, by_lbl, in_inline=False)
                if cold_way is not None:
                    pre_state = lf._frame_state(last)  # noqa: SLF001
            st.stack.pop()
            cond = top.value if top.value.rep is Rep.BOOL else lf.emit(ar.alloc(IsTrue, args=[top.value]))

        elif (
                name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE') and
                top.value.rep is Rep.REF and
                type(top.value) not in _VIRTUAL_STACK_OPS
        ):
            # Which object it is, asked; then the reference given up. None is nobody's to count: only on the way
            # where the value is something else is there anything to give up - there, on that edge, where it is a
            # reference of the stack's own to an object whose release may run something.
            if name == 'POP_JUMP_IF_NOT_NONE':
                when_set, when_clear = fall, taken
            if not isinstance(top.value, (Const, ConstBool)) and type(top.value) not in _VIRTUAL_CONTAINER_OPS:
                by_lbl = lf._by_label  # noqa: SLF001
                cold_way = self.cold_branch_way(last, when_set, when_clear, by_lbl, in_inline=False)
                if cold_way is not None:
                    pre_state = lf._frame_state(last)  # noqa: SLF001
            st.stack.pop()
            cond = lf._emit(ar.alloc(IsNone, args=[top.value]))  # noqa: SLF001
            if top.owned and lf._type_of(top) not in NO_FINALIZER:  # noqa: SLF001
                given_up = top.value
            elif cold_way is not None and top.owned and top.value.rep is Rep.REF:
                close_on_hot = top.value
            else:
                lf._release_number(top)  # noqa: SLF001

        else:
            cond = lf._generic(last)  # noqa: SLF001
            ran = name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE')  # (a value not None is closed)

        source = lf._cur  # noqa: SLF001
        ways: list[Block] = []
        if ran and lf._observed:  # noqa: SLF001
            lf._forget()  # noqa: SLF001
            ran = False

        for way, label in enumerate((when_set, when_clear)):
            if way == cold_way and pre_state is not None:
                cold_blk = lf._graph.new_block('cold branch')  # noqa: SLF001
                cold_blk.preds = [source]
                cold_blk.loop = source.loop
                cold_blk.term = ar.alloc(Leave, state=pre_state)
                ways.append(cold_blk)

            elif ran:
                ways.append(self._guarded_edge(source, label, st.copy()))

            elif given_up is not None and way == 1:
                ways.append(self._releasing_edge(source, label, st.copy(), last, given_up))

            elif close_on_hot is not None and way == 1:
                edge = lf._graph.new_block('edge')  # noqa: SLF001
                edge.preds = [source]
                edge.loop = source.loop
                lf._emit(ar.alloc(Close, args=[close_on_hot]), block=edge)  # noqa: SLF001
                edge.term = ar.alloc(Jump, target=lf._edge(edge, label, st.copy(), two_way=False))  # noqa: SLF001
                ways.append(edge)

            else:
                ways.append(lf._edge(source, label, st.copy(), two_way=True))  # noqa: SLF001

        return ar.alloc(Branch, cond=cond, then=ways[0], orelse=ways[1])

    def _releasing_edge(self, source: Block, label: str, state: State, at: DecodedInstr, value: Value) -> Block:
        """An edge through a block of its own that first gives up `value`: what the branch `at` tested and popped."""

        lf = self._lf
        edge = lf._graph.new_block('edge')  # noqa: SLF001
        edge.preds = [source]
        edge.loop = source.loop
        outer = (lf._cur, lf._state)  # noqa: SLF001
        lf._cur, lf._state = edge, state  # noqa: SLF001
        try:
            lf._release(at, [value], then=lf._by_label[label].instrs[0])  # noqa: SLF001
            lf._cur.term = lf._arena.alloc(  # noqa: SLF001
                Jump, target=lf._edge(lf._cur, label, lf._state, two_way=False),  # noqa: SLF001
            )
        finally:
            lf._cur, lf._state = outer  # noqa: SLF001

        return edge

    def _guarded_edge(self, source: Block, label: str, state: State, *, note: str = 'edge') -> Block:
        """An edge through a block of its own that first asks whether Python, having run, took a frame object."""

        lf = self._lf
        edge = lf._graph.new_block(note)  # noqa: SLF001
        edge.preds = [source]
        edge.loop = source.loop
        lf._ran_python(lf._by_label[label].instrs[0], block=edge, state=state)  # noqa: SLF001
        edge.term = lf._arena.alloc(Jump, target=lf._edge(edge, label, state, two_way=False))  # noqa: SLF001
        return edge

    def yield_term(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        """
        The frame is left - by YIELD_VALUE, or by RETURN_GENERATOR, which is the interpreter's to run (it makes the
        generator). Whoever resumes it comes in through the dispatch, to the instruction after: with the frame as
        it was left there, by this code or by the interpreter, of which nothing is known but how deep its stack is.
        """

        lf = self._lf
        lf._materialize_locals()  # noqa: SLF001
        lf._materialize_stack()  # noqa: SLF001
        state = lf._frame_state(last)  # noqa: SLF001
        label = block.successors[0]
        check.not_none(lf._dispatch).resumes.append(  # noqa: SLF001
            # (the instruction after: where the frame's instr_ptr is left)
            ResumePoint(last.offset + _CODEUNIT, self.enter_from_frame(label, 'resume')),
        )
        if last.opinfo.name == 'YIELD_VALUE':
            return lf._arena.alloc(Yield, instr=last, state=state)  # noqa: SLF001
        return lf._arena.alloc(Leave, state=state)  # noqa: SLF001

    def enter_from_frame(self, label: str, note: str) -> Block:
        """
        A way into the block `label` from outside the graph - a resumption, a landing pad - as a block of its own:
        nothing is known of the frame but how deep its stack is, and what is on it is the stack's own.
        """

        lf = self._lf
        ar = lf._arena  # noqa: SLF001
        target = lf._by_label[label]  # noqa: SLF001
        entry = lf._graph.new_block(note)  # noqa: SLF001
        entry.preds = [check.not_none(lf._dispatch_at)]  # noqa: SLF001
        entry.loop = lf._blocks[label].loop  # noqa: SLF001
        state = State(
            [
                Entry(lf.emit_at(ar.alloc(LoadStack, depth=d), block=entry), owned=True)
                for d in range(target.entry_depth)
            ],
            [None] * lf._nlocalsplus,  # noqa: SLF001
            {},
            {},
        )
        entry.term = ar.alloc(Jump, target=lf._edge(entry, label, state, two_way=False))  # noqa: SLF001
        return entry

    def send_term(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        lf = self._lf
        ar = lf._arena  # noqa: SLF001
        # (the receiver's code is Python: it runs with nothing pending, and each way out asks after the frame)
        lf._materialize_locals()  # noqa: SLF001
        lf._materialize_stack()  # noqa: SLF001
        st = lf._state  # noqa: SLF001
        st.clear_types()
        source = lf._cur  # noqa: SLF001
        state = lf._frame_state(last)  # noqa: SLF001
        finished_label, yielded_label = block.successors
        idx_mut = len(st.stack) >= 2 and not lf.is_static_null(st.stack[-2].value)
        ways: list[Block] = []
        for label, note in ((finished_label, 'send finished'), (yielded_label, 'send yielded')):
            after = st.copy()
            edge = lf._graph.new_block(note)  # noqa: SLF001
            edge.preds = [source]
            edge.loop = source.loop
            # 3.15 SEND may mutate the virtual-iterator index slot in place; reload if not statically Null.
            if idx_mut:
                after.stack[-2] = Entry(
                    lf._emit(ar.alloc(LoadStack, depth=len(st.stack) - 2), block=edge),  # noqa: SLF001
                    owned=True,
                )
            # the value sent has been given up; what came back is in its place
            after.stack[-1] = Entry(
                lf._emit(ar.alloc(LoadStack, depth=len(st.stack) - 1), block=edge),  # noqa: SLF001
                owned=True,
            )
            lf._ran_python(lf._by_label[label].instrs[0], block=edge, state=after)  # noqa: SLF001
            edge.term = ar.alloc(Jump, target=lf._edge(edge, label, after, two_way=False))  # noqa: SLF001
            ways.append(edge)

        return ar.alloc(Send, instr=last, state=state, finished=ways[0], yielded=ways[1])

    def for_iter(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        lf = self._lf
        ar = lf._arena  # noqa: SLF001
        # (run with locals pending: where the iterator's `__next__` is Python, the lowering writes them back before
        # it and asks after the frame when it returns - on that path alone. `observed`: with none pending, and the
        # frame read again each way out)
        if lf._observed:  # noqa: SLF001
            lf._materialize_locals()  # noqa: SLF001
        lf._materialize_stack()  # noqa: SLF001
        st = lf._state  # noqa: SLF001
        st.clear_types()
        source = lf._cur  # noqa: SLF001
        state = lf._frame_state(last)  # noqa: SLF001
        exhausted_label, body_label = block.successors
        # 3.15 FOR_ITER may mutate the virtual-iterator index slot (stack[-1]) in place; reload when not statically
        # Null so SSA never aliases the pre-step tagged index with the post-step tagged index.
        idx_mut = bool(st.stack) and not lf.is_static_null(st.stack[-1].value)
        # each way out through a block of its own; the item the body's way leaves on the frame is picked up in its
        body_state = st.copy()
        body_edge = lf._graph.new_block('for body')  # noqa: SLF001
        body_edge.preds = [source]
        body_edge.loop = source.loop
        if idx_mut:
            body_state.stack[-1] = Entry(
                lf._emit(ar.alloc(LoadStack, depth=len(st.stack) - 1), block=body_edge),  # noqa: SLF001
                owned=True,
            )
        elem_cls: type | None = None
        if not lf._observed and len(st.stack) >= 2:  # noqa: SLF001
            it_v = st.stack[-2].value
            it_cls = it_v.type
            if (
                    it_cls is None and
                    isinstance(it_v, Phi) and
                    lf._phi_home.get(it_v) == block.label and  # noqa: SLF001
                    block.label in lf._loop_members and  # noqa: SLF001
                    block.label not in lf._loop_reentered and  # noqa: SLF001
                    it_v.incoming and
                    (cand := it_v.incoming[0].type) is not None and
                    cand in _ITER_ELEM_TYPES and
                    all(inc.type is cand for inc in it_v.incoming)
            ):
                it_cls = cand
                lf._typed_loop_phis[it_v] = cand  # noqa: SLF001
            if it_cls is not None:
                elem_cls = _ITER_ELEM_TYPES.get(it_cls)

        item_v = lf.emit_at(
            ar.alloc(LoadStack, depth=len(st.stack), non_null=True, type=elem_cls),
            block=body_edge,
        )
        body_state.stack.append(Entry(item_v, owned=True))
        if elem_cls is not None and (ever := _rt.type_version(elem_cls)):
            body_state.types[item_v] = TypeFact(elem_cls, ever)
        if lf._observed:  # noqa: SLF001
            lf._forget(block=body_edge, state=body_state)  # noqa: SLF001
        body_target = lf._edge(body_edge, body_label, body_state, two_way=False)  # noqa: SLF001
        body_edge.term = ar.alloc(Jump, target=body_target)

        exhausted_edge = lf._graph.new_block('for exhausted')  # noqa: SLF001
        exhausted_edge.preds = [source]
        exhausted_state = st.copy()
        if idx_mut:
            exhausted_state.stack[-1] = Entry(
                lf._emit(ar.alloc(LoadStack, depth=len(st.stack) - 1), block=exhausted_edge),  # noqa: SLF001
                owned=True,
            )
        if lf._observed:  # noqa: SLF001
            lf._forget(block=exhausted_edge, state=exhausted_state)  # noqa: SLF001
        exhausted_edge.term = ar.alloc(
            Jump, target=lf._edge(exhausted_edge, exhausted_label, exhausted_state, two_way=False),  # noqa: SLF001
        )
        return ar.alloc(
            ForIter,
            instr=last,
            state=state,
            exhausted=exhausted_edge,
            body=body_edge,
            exhausted_at=lf._by_label[exhausted_label].instrs[0],  # noqa: SLF001
            body_at=lf._by_label[body_label].instrs[0],  # noqa: SLF001
            kind=self.loop_kind(last),
        )

    def loop_kind(self, for_iter: DecodedInstr) -> str | None:
        """
        What the loop `for_iter` steps has been made over: what its GET_ITER - the nearest one before it in the
        bytecode - was handed, where that has been one type of those the lowering has a path for. (A wrong answer
        costs time and nothing else: the lowering asks the iterator itself.)
        """

        lf = self._lf
        if lf._state is not None and len(lf._state.stack) >= 2:  # noqa: SLF001
            top_v = lf._state.stack[-2].value  # noqa: SLF001
            if isinstance(top_v, CallKnown) and top_v.is_generator:
                return 'generator'
            if isinstance(top_v, Call) and not isinstance(top_v, (CallC, CallBuiltin)):
                return 'generator'
            if top_v.type is types.GeneratorType:
                return 'generator'

        before = [i for i in lf.decoded.instrs if i.offset < for_iter.offset and i.opinfo.name == 'GET_ITER']
        if not before:
            return None
        seen = lf._profile.operand_types(before[-1].offset)  # noqa: SLF001
        if seen is None or len(seen) != 1 or seen[0] is None:
            return None
        return _LOOP_KINDS.get(seen[0])
