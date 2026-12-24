"""Per-block abstract state table and reversible effect recorder for PEA."""
from ....ir.graphs import Block
from ....ir.ops import Op
from ....ir.reps import Rep
from ....ir.values import Phi
from ....ir.values import Value
from .cfgindex import PeaCfgIndex
from .cfgindex import make_placeholder
from .effects import FoldOp
from .effects import LocalExitMat
from .effects import MatRequest
from .effects import SnapshotReq
from .effects import SyntheticPhi
from .model import VId
from .model import VirtualState
from .tracker import PeaEscapeTracker
from .vtable import VirtualObjectTable


##


class PeaEffectLog:
    """Per-block abstract entry/exit states and resettable effect records accumulated during PEA analysis."""

    def __init__(
            self,
            cfg: PeaCfgIndex,
            vtable: VirtualObjectTable,
            tracker: PeaEscapeTracker,
    ) -> None:
        super().__init__()

        self._cfg = cfg
        self._vtable = vtable
        self._tracker = tracker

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
        self.block_merge_couplings: dict[Block, list[tuple[VId, tuple[VId, ...]]]] = {}
        self.block_resumed_exposed: dict[Block, dict[Block, set[VId]]] = {}

        self.placeholders: dict[Value, SyntheticPhi | MatRequest] = {}

        for b in cfg.order:
            self.reset_block(b)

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

    def exposed_at_resumed(self, rblk: Block) -> set[VId]:
        out: set[VId] = set()
        for by_r in self.block_resumed_exposed.values():
            if (vs := by_r.get(rblk)) is not None:
                out.update(vs)
        return out

    def reset_block(self, blk: Block) -> None:
        vtable = self._vtable
        tracker = self._tracker
        if self.edge_out_states:
            for key in [k for k in self.edge_out_states if k[0] is blk or k[1] is blk]:
                self.edge_out_states.pop(key, None)

        old_caps = self.block_captures.get(blk)
        if old_caps:
            for c_vid, _, _, _, cap_v in old_caps:
                caps_l = tracker.vid_dtor_caps.get(c_vid)
                if caps_l and cap_v in caps_l:
                    caps_l.remove(cap_v)

                owners = tracker.dtor_cap_owners.get(cap_v)
                if owners is not None:
                    owners.discard(c_vid)
                    if not owners:
                        tracker.dtor_cap_owners.pop(cap_v, None)

                proven = tracker.vid_proven_nofin_caps.get(c_vid)
                if proven is not None:
                    proven.discard(cap_v)

        old_merges = self.block_merge_couplings.get(blk)
        if old_merges:
            for mvid, _ in old_merges:
                vtable.descs.pop(mvid, None)
                vtable.vid_def_block.pop(mvid, None)
                tracker.folded_vids.discard(mvid)
                tracker.never_virtual_vids.discard(mvid)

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
        self._cfg.record_placeholder_def(ph, blk)

        # Entry-merge `SyntheticPhi`s at a loop header are loop-invariant: carry `ph` itself across every back-edge.
        if not is_loop_phi and blk in self._vtable.loop_meta:
            inc_preds = {p for p, _ in incoming}
            for be in self._vtable.loop_meta[blk].back_preds:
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
