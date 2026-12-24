"""Read-only CFG, dominator, local-write, and lazy bytecode-liveness index for PEA."""
import typing as ta

from ....ir.graphs import Block
from ....ir.graphs import Graph
from ....ir.graphs import Return
from ....ir.graphs import Send
from ....ir.graphs import Yield
from ....ir.graphs import dominators
from ....ir.ops import Const
from ....ir.ops import ConstBool
from ....ir.ops import ConstFloat
from ....ir.ops import ConstInt
from ....ir.ops import Generic
from ....ir.ops import GuardType
from ....ir.ops import LoadLocal
from ....ir.ops import MaterializeLocal
from ....ir.ops import Op
from ....ir.ops import StoreLocal
from ....ir.ops import SwapLocal
from ....ir.reps import Rep
from ....ir.states import FrameState
from ....ir.values import Value
from ..common import LOCAL_TOUCH_GENERICS
from ..common import BytecodeLiveness
from ..common import build_use_blocks
from ..common import compute_rpo
from ..common import doms
from ..common import find_natural_loops
from ..common import term_state_of
from .model import LocalBinding
from .model import make_desc


##


def make_placeholder(rep: Rep, typ: type | None = None) -> Value:
    """Create a unique lightweight synthetic SSA placeholder value (never added to `graph` until commit)."""

    return Value(rep=rep, type=typ)


class PeaCfgIndex:
    """Precomputed read-only CFG, dominator, definition-location, local-write, and liveness index for one `Graph`."""

    def __init__(self, graph: Graph) -> None:
        super().__init__()

        self.graph = graph
        self.order = compute_rpo(graph)
        self.rpo_idx: dict[Block, int] = {b: i for i, b in enumerate(self.order)}
        self._idom = dominators(self.order)
        self.loops_raw = find_natural_loops(self.order, self._idom)
        self._use_blocks = build_use_blocks(self.order)

        self.def_block: dict[Value, Block] = {}
        self.op_idx: dict[Op, int] = {}
        self.unmod_param_vals: set[Value] = set()
        self.frozen_unmod_params: dict[Value, Block] = {}
        self.local_backed_vals: dict[Value, tuple[int, Block, Op]] = {}
        self._local_writes: dict[int, list[tuple[Block, Op]]] = {}
        self._local_first_write_in_blk: dict[tuple[int, Block], Op] = {}
        self._local_last_write_idx_in_blk: dict[tuple[int, Block], int] = {}
        self.local_write_blocks: dict[int, set[Block]] = {}
        self.local_write_counts: dict[int, int] = {}
        self._index_defs_and_locals()

        self.has_local_touch_generic = any(
            isinstance(op, Generic) and op.instr.opinfo.name in LOCAL_TOUCH_GENERICS
            for b in self.order
            for op in b.ops
        )
        self._liveness: BytecodeLiveness | None = None
        self._liveness_built = False
        self.hot_dom: set[Block] = self._compute_hot_dom()

        self.block_loops: dict[Block, set[Block]] = {b: set() for b in self.order}
        for hdr, body in self.loops_raw.items():
            for b in body:
                if b in self.block_loops:
                    self.block_loops[b].add(hdr)

        self.has_candidates = any(
            make_desc(b, op) is not None
            for b in self.order
            for op in b.ops
        )

    def _index_defs_and_locals(self) -> None:
        written_locals: set[int] = set()
        for b in self.order:
            for phi in b.phis:
                self.def_block[phi] = b
            for j, op in enumerate(b.ops):
                self.def_block[op] = b
                self.op_idx[op] = j
                if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)):
                    written_locals.add(op.index)

        self.unmod_param_vals = {
            op
            for b in self.order
            for op in b.ops
            if (
                isinstance(op, LoadLocal) and
                0 <= op.index < self.graph.argcount and
                op.index not in written_locals
            )
        }

        local_writes: dict[int, list[tuple[Block, Op]]] = {}
        first_in_blk = self._local_first_write_in_blk
        last_idx_in_blk = self._local_last_write_idx_in_blk
        for b in self.order:
            for j, op in enumerate(b.ops):
                if (
                    isinstance(op, GuardType) and
                    op.args and
                    op.args[0] in self.unmod_param_vals and
                    op.cls is not None and
                    op.cls.__dictoffset__ == 0 and
                    getattr(getattr(op.cls, '__dataclass_params__', None), 'frozen', False) and
                    op.args[0] not in self.frozen_unmod_params
                ):
                    self.frozen_unmod_params[op.args[0]] = b

                if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)):
                    local_writes.setdefault(op.index, []).append((b, op))
                    key = (op.index, b)
                    if key not in first_in_blk:
                        first_in_blk[key] = op
                    last_idx_in_blk[key] = j
                    if (
                        isinstance(op, (StoreLocal, SwapLocal)) and
                        op.args and
                        op.args[0] not in self.local_backed_vals
                    ):
                        self.local_backed_vals[op.args[0]] = (op.index, b, op)

        self._local_writes = local_writes
        self.local_write_blocks = {li: {wb for wb, _ in ws} for li, ws in local_writes.items()}
        self.local_write_counts = {li: len(ws) for li, ws in local_writes.items()}

    def _compute_hot_dom(self) -> set[Block]:
        """Blocks that dominate all normal `Return` blocks (the unconditional hot path)."""

        ret_blks = [b for b in self.order if isinstance(b.term, Return)]
        if not ret_blks:
            return {self.graph.entry}

        common: set[Block] | None = None
        for rb in ret_blks:
            anc: set[Block] = set()
            at: Block | None = rb
            while at is not None:
                anc.add(at)
                at = self._idom.get(at)
            common = anc if common is None else (common & anc)

        return common if common is not None else {self.graph.entry}

    def record_placeholder_def(self, ph: Value, blk: Block) -> None:
        self.def_block[ph] = blk

    def doms(self, a: Block, b: Block) -> bool:
        return doms(self._idom, a, b)

    def val_dominates(self, v: Value, blk: Block) -> bool:
        db = self.def_block.get(v)
        if db is None:
            return True
        return self.doms(db, blk)

    def _get_liveness(self) -> BytecodeLiveness | None:
        if not self._liveness_built:
            self._liveness_built = True
            if self.graph.decoded is not None:
                self._liveness = BytecodeLiveness(self.graph.decoded)
        return self._liveness

    def local_dead_at(self, local_idx: int, state: FrameState) -> bool:
        lv = self._get_liveness()
        if lv is None:
            return any(p_idx == local_idx for p_idx, _ in state.pending)
        return lv.is_dead(local_idx, state)

    def iter_live_virtual_locals(
            self,
            state: FrameState | None,
            locals_: ta.Mapping[int, LocalBinding],
    ) -> list[tuple[int, LocalBinding]]:
        if not locals_:
            return []
        if state is None:
            return list(locals_.items())
        lv = self._get_liveness()
        if lv is None:
            if not state.pending:
                return list(locals_.items())
            p_set = {pi for pi, _ in state.pending}
            return [(li, lb) for li, lb in locals_.items() if li not in p_set]
        return lv.iter_live_locals(state, locals_)

    def local_dead_at_block(self, local_idx: int, blk: Block) -> bool:
        """
        True iff frame local `local_idx` is dead from entry to `blk` onward:
        - No `LoadLocal(local_idx)` is reachable in the IR from `blk` before `StoreLocal`/`SwapLocal(local_idx)`.
        - Every first leaving `FrameState` reachable from `blk` before `StoreLocal`/`SwapLocal(local_idx)` reports
          `self.local_dead_at(local_idx, st) == True`.
        """

        seen: set[Block] = {blk}
        work: list[Block] = [blk]
        while work:
            cur = work.pop()
            killed = False
            checked_state = False
            for op in cur.ops:
                if isinstance(op, LoadLocal) and op.index == local_idx:
                    return False

                if op.state is not None and not checked_state:
                    if not self.local_dead_at(local_idx, op.state):
                        return False
                    checked_state = True

                if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)) and op.index == local_idx:
                    killed = True
                    break

            if killed:
                continue

            term = cur.term
            if term is None or isinstance(term, Return):
                continue

            tstate = term_state_of(term)
            if tstate is not None and not checked_state:
                if not self.local_dead_at(local_idx, tstate):
                    return False

            if isinstance(term, (Yield, Send)):
                return False

            for s in term.successors():
                if s not in seen:
                    seen.add(s)
                    work.append(s)

        return True

    def local_intact_between(
            self,
            local_idx: int,
            sblk: Block,
            sop: Op,
            blk: Block,
            op: Op,
    ) -> bool:
        """
        True iff frame local `local_idx` written by `sop` in dominating `sblk` cannot be overwritten on any path from
        `sop` to `op` in `blk` (nor later in `blk` after `op`).
        """

        sidx = self.op_idx[sop]
        if sblk is blk:
            key = (local_idx, blk)
            first_w = self._local_first_write_in_blk.get(key)
            if first_w is None:
                return True
            return first_w is sop and self._local_last_write_idx_in_blk[key] == sidx

        if self._local_last_write_idx_in_blk.get((local_idx, sblk), -1) > sidx:
            return False

        w_blks = self.local_write_blocks.get(local_idx, set())
        if blk in w_blks:
            return False

        seen: set[Block] = {blk, sblk}
        work: list[Block] = [p for p in blk.preds if p not in seen]
        seen.update(work)
        while work:
            cur = work.pop()
            if cur in w_blks:
                return False
            for p in cur.preds:
                if p not in seen:
                    seen.add(p)
                    work.append(p)

        return True

    def const_bool_val(self, val: bool) -> Value:
        return ConstBool(value=val, rep=Rep.BOOL)

    def dummy_val(self, rep: Rep) -> Value:
        if rep is Rep.INT:
            return ConstInt(value=0, rep=Rep.INT)
        if rep is Rep.FLOAT:
            return ConstFloat(obj=0.0, rep=Rep.FLOAT)
        if rep is Rep.BOOL:
            return ConstBool(value=False, rep=Rep.BOOL)
        return Const(obj=None, rep=Rep.REF, type=type(None))
