"""
Forward RPO abstract interpreter for CFG-wide Partial Escape Analysis (`pea`).

Produces a pure `PeaPlan` (zero graph mutations during analysis) covering:
- `AllocInstance` (slotted classes, `no_gc` structs, `PyMemberDef`, `SoaView`)
- `CallRecord` (frozen & mutable dataclasses)
- `BuildTuple` (including 2-tuple specialized consumers, cross-type nesting, and loop-carried tuples)
- Tagged nullable merges (`Virtual | Const(None)`) without block duplication
- Cold `Resumed` spliced-call/ctor joins (clean cut-to-Leave or tuple-unpack sinking)
- Partial escape (deferred materialization only on escaping branches; `half_virtual` read-only survival past merges)
- Bounded speculative loop-header fixpoint (loop-carried mutable objects & loop-rebound locals)
"""
import typing as ta

from .....utils import check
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
from ....ir.values import Phi
from ....ir.values import Value
from ..common import LOCAL_TOUCH_GENERICS
from ..common import build_use_blocks
from ..common import compute_rpo
from ..common import doms
from ..common import find_natural_loops
from ..common import make_local_dead_checker
from ..common import term_state_of
from .effects import FoldOp
from .effects import LocalExitMat
from .effects import MatRequest
from .effects import PeaPlan
from .effects import ResumedCut
from .effects import SnapshotReq
from .effects import SyntheticPhi
from .finalize import finalize_plan
from .loopanalysis import LoopMeta
from .loopanalysis import analyze_loop
from .merging import build_block_entry_state
from .model import ObjectDesc
from .model import VId
from .model import VirtualState
from .model import make_desc
from .stepping import _Stepper
from .stepping import make_placeholder


##


class _Analyzer:
    """Forward RPO abstract interpreter producing a pure `PeaPlan`."""

    def __init__(
            self,
            graph: Graph,
            *,
            skip_allocs: frozenset[Op] = frozenset(),
            no_half_virtual: frozenset[tuple[Op, Block]] = frozenset(),
    ) -> None:
        self.graph = graph
        self.skip_allocs = skip_allocs
        self.no_half_virtual = no_half_virtual
        self.rejected_half_virtual: set[tuple[Op, Block]] = set()
        self.order = compute_rpo(graph)
        self.rpo_idx: dict[Block, int] = {b: i for i, b in enumerate(self.order)}
        self._idom = dominators(self.order)
        self.loops_raw = find_natural_loops(self.order, self._idom)
        self._use_blocks = build_use_blocks(self.order)

        self.def_block: dict[Value, Block] = {}
        self.unmod_param_vals: set[Value] = set()
        self.frozen_unmod_params: dict[Value, Block] = {}
        self.local_backed_vals: dict[Value, tuple[int, Block, Op]] = {}
        self._local_writes: dict[int, list[tuple[Block, Op]]] = {}
        self.local_write_blocks: dict[int, set[Block]] = {}
        self.local_write_counts: dict[int, int] = {}
        self._index_defs_and_locals()

        self.vid_borrowed_locals: dict[VId, list[tuple[int, Block, Op, Block, Op]]] = {}
        self.has_local_touch_generic = any(
            isinstance(op, Generic) and op.instr.opinfo.name in LOCAL_TOUCH_GENERICS
            for b in self.order
            for op in b.ops
        )
        self._dead_checkers: dict[int, ta.Callable[[FrameState], bool]] = {}
        self.hot_dom: set[Block] = self._compute_hot_dom()

        self.loop_meta: dict[Block, LoopMeta] = {}
        for hdr, body in self.loops_raw.items():
            entry_preds = [p for p in hdr.preds if p in self.rpo_idx and p not in body]
            back_preds = [p for p in hdr.preds if p in body]
            if entry_preds and back_preds:
                self.loop_meta[hdr] = LoopMeta(
                    header=hdr,
                    body=body,
                    entry_preds=entry_preds,
                    back_preds=back_preds,
                )

        self.next_vid: int = 0
        self._alloc_to_vid: dict[Op, VId] = {}
        self.descs: dict[VId, ObjectDesc] = {}

        # Per-block exit state and recorded effects (replaced cleanly when a loop body re-iterates).
        self.in_states: dict[Block, VirtualState] = {}
        self.out_states: dict[Block, VirtualState] = {}
        self.block_folds: dict[Block, list[FoldOp]] = {}
        self.block_mats: dict[Block, list[MatRequest]] = {}
        self.block_snaps: dict[Block, list[SnapshotReq]] = {}
        self.block_phis: dict[Block, list[SyntheticPhi]] = {}
        self.block_exit_mats: dict[Block, list[LocalExitMat]] = {}
        self.block_captures: dict[Block, list[tuple[VId, Block, Op, Value, Value]]] = {}
        self.block_releases: dict[Block, list[tuple[VId, Block, Op | None, Value, bool]]] = {}
        self.block_arg_rewrites: dict[Block, list[tuple[VId | None, Op, int, Value]]] = {}
        self.block_term_rewrites: dict[Block, list[tuple[VId | None, Block, Value, bool | None]]] = {}
        self.block_phi_rewrites: dict[Block, list[tuple[VId, Phi, Block, Value, bool]]] = {}
        self.block_dead_phis: dict[Block, list[tuple[VId, Block, Phi]]] = {}

        # Global bookkeeping across blocks
        self.vid_def_block: dict[VId, Block] = {}
        self.placeholders: dict[Value, SyntheticPhi | MatRequest] = {}
        self.resumed_cuts: dict[Block, ResumedCut] = {}
        self.skipped_cold_blocks: set[Block] = set()
        self.resumed_blocks: set[Block] = set()
        self.vid_at_resumed: set[tuple[Block, VId]] = set()
        self.vid_mutated_blocks: dict[VId, set[Block]] = {}
        self.unwrapped_boxes: dict[VId, list[tuple[Block, Op]]] = {}
        self.stolen_scalar_box_loads: set[tuple[VId, Op]] = set()

        self.folded_vids: set[VId] = set()
        self.escaped_at_def_only: dict[VId, bool] = {}
        self.never_virtual_vids: set[VId] = set()
        self.vid_dtor_caps: dict[VId, list[Value]] = {}
        self.dtor_cap_owners: dict[Value, set[VId]] = {}
        self.vid_proven_nofin_caps: dict[VId, set[Value]] = {}
        self.vid_dtor_rel_blocks: dict[VId, set[Block]] = {}
        self.coupled_vids: list[tuple[VId, tuple[VId, ...]]] = []
        self.block_merge_couplings: dict[Block, list[tuple[VId, tuple[VId, ...]]]] = {}

        self.block_loops: dict[Block, set[Block]] = {b: set() for b in self.order}
        for hdr, body in self.loops_raw.items():
            for b in body:
                if b in self.block_loops:
                    self.block_loops[b].add(hdr)

        self._has_candidates = any(
            make_desc(b, op) is not None
            for b in self.order
            for op in b.ops
        )
        for b in self.order:
            self.reset_block(b)
        self.step = _Stepper(self)

    def _index_defs_and_locals(self) -> None:
        written_locals: set[int] = set()
        for b in self.order:
            for phi in b.phis:
                self.def_block[phi] = b
            for op in b.ops:
                self.def_block[op] = b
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
        for b in self.order:
            for op in b.ops:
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
                    if (
                        isinstance(op, (StoreLocal, SwapLocal)) and
                        op.args and
                        op.args[0] not in self.local_backed_vals
                    ):
                        self.local_backed_vals[op.args[0]] = (op.index, b, op)

        self._local_writes = local_writes
        self.local_write_blocks = {li: {wb for wb, _ in ws} for li, ws in local_writes.items()}
        self.local_write_counts = {li: len(ws) for li, ws in local_writes.items()}

    def doms(self, a: Block, b: Block) -> bool:
        return doms(self._idom, a, b)

    def val_dominates(self, v: Value, blk: Block) -> bool:
        db = self.def_block.get(v)
        if db is None:
            return True
        return self.doms(db, blk)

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

    def local_dead_at(self, local_idx: int, state: FrameState) -> bool:
        chk = self._dead_checkers.get(local_idx)
        if chk is None:
            chk = make_local_dead_checker(self.graph.decoded, local_idx)
            self._dead_checkers[local_idx] = chk
        return chk(state)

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

        w_list = self._local_writes.get(local_idx, ())
        if sblk is blk:
            return all(wop is sop for wb, wop in w_list if wb is blk)
        sidx = sblk.ops.index(sop)
        if any(sblk.ops.index(wop) > sidx for wb, wop in w_list if wb is sblk):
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

    def alloc_vid(self, desc: ObjectDesc, op: Op | None = None, *, def_block: Block | None = None) -> VId:
        if op is not None and op in self._alloc_to_vid:
            vid = self._alloc_to_vid[op]
            self.descs[vid] = desc
            self.vid_def_block[vid] = def_block if def_block is not None else desc.alloc_block
            return vid
        vid = self.next_vid
        self.next_vid += 1
        self.descs[vid] = desc
        self.vid_def_block[vid] = def_block if def_block is not None else desc.alloc_block
        if op is not None:
            self._alloc_to_vid[op] = vid
        return vid

    def reset_block(self, blk: Block) -> None:
        old_caps = self.block_captures.get(blk)
        if old_caps:
            for c_vid, _, _, _, cap_v in old_caps:
                caps_l = self.vid_dtor_caps.get(c_vid)
                if caps_l and cap_v in caps_l:
                    caps_l.remove(cap_v)
                owners = self.dtor_cap_owners.get(cap_v)
                if owners is not None:
                    owners.discard(c_vid)
                    if not owners:
                        self.dtor_cap_owners.pop(cap_v, None)
                proven = self.vid_proven_nofin_caps.get(c_vid)
                if proven is not None:
                    proven.discard(cap_v)

        old_merges = self.block_merge_couplings.get(blk)
        if old_merges:
            for mvid, _ in old_merges:
                self.descs.pop(mvid, None)
                self.vid_def_block.pop(mvid, None)
                self.folded_vids.discard(mvid)
                self.never_virtual_vids.discard(mvid)

        self.block_merge_couplings[blk] = []
        self.block_folds[blk] = []
        self.block_mats[blk] = []
        self.block_snaps[blk] = []
        self.block_phis[blk] = []
        self.block_exit_mats[blk] = []
        self.block_captures[blk] = []
        self.block_releases[blk] = []
        self.block_arg_rewrites[blk] = []
        self.block_term_rewrites[blk] = []
        self.block_phi_rewrites[blk] = []
        self.block_dead_phis[blk] = []

    def add_synth_phi(
            self,
            blk: Block,
            rep: Rep,
            typ: type | None,
            incoming: list[tuple[Block, Value]],
            *,
            vid: VId | None = None,
            is_loop_phi: bool = False,
    ) -> SyntheticPhi:
        ph = make_placeholder(rep, typ)
        self.def_block[ph] = blk

        # Entry-merge `SyntheticPhi`s at a loop header are loop-invariant: carry `ph` itself across every back-edge.
        if not is_loop_phi and blk in self.loop_meta:
            inc_preds = {p for p, _ in incoming}
            for be in self.loop_meta[blk].back_preds:
                if be not in inc_preds:
                    incoming.append((be, ph))

        sp = SyntheticPhi(
            block=blk,
            rep=rep,
            type=typ,
            incoming=incoming,
            placeholder=ph,
            vid=vid,
            is_loop_phi=is_loop_phi,
        )
        self.block_phis[blk].append(sp)
        self.placeholders[ph] = sp
        return sp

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

    def run(self) -> PeaPlan:
        plan = PeaPlan()
        if not self._has_candidates:
            return plan

        idx = 0
        n = len(self.order)
        visited_in_loop: set[Block] = set()
        while idx < n:
            blk = self.order[idx]
            idx += 1
            if blk in visited_in_loop or blk in self.skipped_cold_blocks:
                continue
            if blk in self.loop_meta:
                lm = self.loop_meta[blk]
                analyze_loop(self, lm)
                visited_in_loop.update(lm.body)
            else:
                self.reset_block(blk)
                in_st = build_block_entry_state(self, blk)
                if in_st is not None:
                    self.step.analyze_block(blk, in_st)

        return finalize_plan(self)


def analyze_graph(graph: Graph) -> PeaPlan:
    skip_allocs: set[Op] = set()
    no_half_virtual: set[tuple[Op, Block]] = set()
    best_plan: PeaPlan | None = None

    for _round in range(4):
        ana = _Analyzer(
            graph,
            skip_allocs=frozenset(skip_allocs),
            no_half_virtual=frozenset(no_half_virtual),
        )
        try:
            plan = ana.run()
            if best_plan is None or len(plan.active_vids) > len(best_plan.active_vids):
                best_plan = plan

            new_no_hv = ana.rejected_half_virtual - no_half_virtual
            cascaded = plan.aborted_vids - plan.root_aborted_vids
            new_skips = (
                {
                    ana.descs[v].alloc_op
                    for v in plan.root_aborted_vids
                    if v in ana.descs and ana.descs[v].alloc_op not in skip_allocs
                }
                if (cascaded and plan.root_aborted_vids) else set()
            )
            if not new_no_hv and not new_skips:
                return best_plan

            no_half_virtual.update(new_no_hv)
            skip_allocs.update(new_skips)
        finally:
            # Break the `_Analyzer <-> _Stepper` cycle so `Block`s release deterministically with GC disabled.
            del ana.step._a  # noqa: SLF001
            del ana.step

    return check.not_none(best_plan)
