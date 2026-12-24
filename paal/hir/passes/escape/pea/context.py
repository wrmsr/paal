"""
Shared analysis state (`PeaContext`), loop metadata (`LoopMeta`), and localized tuning (`PeaConfig`) for PEA.

`PeaContext` sits at the bottom of the PEA collaborator DAG: `_Stepper`, `merging`, `loopanalysis`, `finalize`, and
`_Analyzer` all point downward to `PeaContext` and never create reference cycles.
"""
import typing as ta

from .....utils import dataclasses as dc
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
from ..common import BytecodeLiveness
from ..common import build_use_blocks
from ..common import compute_rpo
from ..common import doms
from ..common import find_natural_loops
from ..common import term_state_of
from .effects import FoldOp
from .effects import LocalExitMat
from .effects import MatRequest
from .effects import ResumedCut
from .effects import SnapshotReq
from .effects import SyntheticPhi
from .model import FieldKey
from .model import LocalBinding
from .model import ObjectDesc
from .model import VId
from .model import VirtualState
from .model import make_desc


##


MAX_LOOP_ITERS: int = 6
MAX_ANALYSIS_ROUNDS: int = 4
MAX_CANDIDATES: int = 128


@dc.dataclass(frozen=True, slots=True)
class PeaConfig:
    """Localized tuning knobs for Partial Escape Analysis."""

    max_rounds: int = MAX_ANALYSIS_ROUNDS
    max_loop_iters: int = MAX_LOOP_ITERS
    max_candidates: int = MAX_CANDIDATES


DEFAULT_PEA_CONFIG = PeaConfig()


def make_placeholder(rep: Rep, typ: type | None = None) -> Value:
    """Create a unique lightweight synthetic SSA placeholder value (never added to `graph` until commit)."""

    return Value(rep=rep, type=typ)


@dc.dataclass(slots=True)
class LoopMeta:
    """Per-natural-loop convergence metadata tracked across bounded speculative fixpoint iterations."""

    header: Block = dc.field() | dc.field_options(repr_fn='short')
    body: set[Block] = dc.field() | dc.field_options(repr_fn='short')
    entry_preds: list[Block] = dc.field() | dc.field_options(repr_fn='short')
    back_preds: list[Block] = dc.field() | dc.field_options(repr_fn='short')
    # Objects forced to escape before entering `header` on re-iteration
    forced_escape_vids: set[VId] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    # Locals forced to materialize before entering `header`
    forced_escape_locals: set[int] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    # Refined loop-header field reps from prior pass: (tag, vid_or_local_idx, field_key) -> Rep
    refined_reps: dict[tuple[str, int, FieldKey], Rep] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    # Loop-header synthetic vid allocated for rebound locals: local_idx -> (vid, desc)
    rebound_locals: dict[int, tuple[VId, ObjectDesc]] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    # Loop-header IR Phis rebound across back-edges (sharing `syn_vid` with a matching rebound local if present!)
    rebound_phis: dict[Phi, tuple[VId, ObjectDesc, bool]] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    # Loop-header IR Phis forced to materialize on entry/back-edges
    forced_escape_phis: set[Phi] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    # Local slots that may hold a real Python object on >=1 back-edge (so loop body cannot assume slot is NULL/virtual)
    real_slots: set[int] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')


##


class PeaContext:
    """Shared CFG index, per-block effect recorder, and global PEA analysis bookkeeping (zero collaborator refs)."""

    def __init__(
            self,
            graph: Graph,
            *,
            skip_allocs: frozenset[Op] = frozenset(),
            no_half_virtual: frozenset[tuple[Op, Block]] = frozenset(),
            config: PeaConfig = DEFAULT_PEA_CONFIG,
    ) -> None:
        super().__init__()

        self.graph = graph
        self.config = config
        self.skip_allocs = skip_allocs
        self.no_half_virtual = no_half_virtual
        self.rejected_half_virtual: set[tuple[Op, Block]] = set()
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

        self.vid_borrowed_locals: dict[VId, list[tuple[int, Block, Op, Block, Op]]] = {}
        self.has_local_touch_generic = any(
            isinstance(op, Generic) and op.instr.opinfo.name in LOCAL_TOUCH_GENERICS
            for b in self.order
            for op in b.ops
        )
        self._liveness: BytecodeLiveness | None = None
        self._liveness_built = False
        self.nofin_cache: dict[Value, bool] = {}
        self.dup_base_cache: dict[Value, Value] = {}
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
        self.edge_out_states: dict[tuple[Block, Block], VirtualState] = {}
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
        self.block_resumed_exposed: dict[Block, dict[Block, set[VId]]] = {}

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

        self.has_candidates = any(
            make_desc(b, op) is not None
            for b in self.order
            for op in b.ops
        )
        for b in self.order:
            self.reset_block(b)

    #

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

    #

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

    #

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

    def edge_out_state(self, pred: Block, target: Block) -> VirtualState:
        """
        Return the mutable exit state along edge `pred -> target`.

        When `pred` has multiple successors, edge materializations commit into a split `pea_edge` block that dominates
        only `target`'s incoming arm from `pred` (never sibling successors of `pred`), so isolate edge mutations in a
        per-edge clone of `out_states[pred]`.
        """

        if len(pred.successors()) <= 1:
            return self.out_states[pred]
        key = (pred, target)
        st = self.edge_out_states.get(key)
        if st is None:
            st = self.out_states[pred].clone()
            self.edge_out_states[key] = st
        return st

    def edge_out_state_ro(self, pred: Block, target: Block) -> VirtualState:
        """Read-only view of exit state along `pred -> target` (preferring any isolated per-edge clone)."""

        return self.edge_out_states.get((pred, target), self.out_states[pred])

    def reset_block(self, blk: Block) -> None:
        if self.edge_out_states:
            for key in [k for k in self.edge_out_states if k[0] is blk or k[1] is blk]:
                self.edge_out_states.pop(key, None)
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
        self.block_resumed_exposed[blk] = {}

    def exposed_at_resumed(self, rblk: Block) -> set[VId]:
        out: set[VId] = set()
        for by_r in self.block_resumed_exposed.values():
            if (vs := by_r.get(rblk)) is not None:
                out.update(vs)
        return out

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
