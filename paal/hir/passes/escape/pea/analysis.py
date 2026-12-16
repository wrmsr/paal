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
import dataclasses
import typing as ta

from .....utils import check
from ....ir.graphs import Block
from ....ir.graphs import Branch
from ....ir.graphs import Graph
from ....ir.graphs import Jump
from ....ir.graphs import Return
from ....ir.graphs import Send
from ....ir.graphs import Yield
from ....ir.graphs import dominators
from ....ir.ops import BoolNot
from ....ir.ops import CheckBreaker
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import ConstBool
from ....ir.ops import ConstFloat
from ....ir.ops import ConstInt
from ....ir.ops import Dup
from ....ir.ops import Generic
from ....ir.ops import GuardNoFrameObject
from ....ir.ops import GuardType
from ....ir.ops import IsNone
from ....ir.ops import LoadLocal
from ....ir.ops import MaterializeLocal
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import Resumed
from ....ir.ops import StoreLocal
from ....ir.ops import SwapLocal
from ....ir.reps import Rep
from ....ir.states import FrameState
from ....ir.values import Phi
from ....ir.values import Value
from ..common import LOCAL_TOUCH_GENERICS
from ..common import build_use_blocks
from ..common import compute_rpo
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
from .model import DictDesc
from .model import FieldKey
from .model import FieldSlot
from .model import LocalBinding
from .model import NullableEntry
from .model import ObjectDesc
from .model import ObjState
from .model import TupleDesc
from .model import VId
from .model import VirtualState
from .model import make_desc
from .stepping import _Stepper
from .stepping import make_placeholder
from .steprules import is_const_none


##


_MAX_LOOP_ITERS: int = 6


def _field_val_rep(slot: FieldSlot) -> Rep:
    if slot.vid is not None:
        return Rep.REF
    return slot.val.rep or Rep.REF


def _fields_layout_key(
        desc: ObjectDesc,
        fields: ta.Mapping[FieldKey, FieldSlot],
) -> ta.Any:
    """Layout compatibility key: unordered field-key set, or exact `(key, key-type)` insertion order for `DictDesc`."""

    if isinstance(desc, DictDesc):
        return tuple(
            (fk, (type(s.meta.obj), s.meta.obj) if isinstance(s.meta, Const) else id(s.meta))
            for fk, s in fields.items()
        )
    return frozenset(fields.keys())


def _can_promote_const_to_rep(v: Value, rep: Rep) -> bool:
    if not isinstance(v, Const):
        return False
    if rep is Rep.INT:
        return type(v.obj) is int and -(1 << 59) <= v.obj < (1 << 59)
    if rep is Rep.FLOAT:
        return type(v.obj) is float
    if rep is Rep.BOOL:
        return type(v.obj) is bool
    return False


def _merge_field_rep(reps: list[Rep], vals: list[Value]) -> Rep:
    """Choose a common SSA `Rep` for merging field values across CFG edges."""

    non_ref = {r for r in reps if r is not Rep.REF}
    if not non_ref:
        return Rep.REF
    if len(non_ref) == 1:
        target = next(iter(non_ref))
        if all(r is target or _can_promote_const_to_rep(v, target) for r, v in zip(reps, vals)):
            return target
    return Rep.REF


@dataclasses.dataclass(slots=True)
class _LoopMeta:
    header: Block
    body: set[Block]
    entry_preds: list[Block]
    back_preds: list[Block]
    # Objects forced to escape before entering `header` on re-iteration
    forced_escape_vids: set[VId] = dataclasses.field(default_factory=set)
    # Locals forced to materialize before entering `header`
    forced_escape_locals: set[int] = dataclasses.field(default_factory=set)
    # Refined loop-header field reps from prior pass: (tag, vid_or_local_idx, field_key) -> Rep
    refined_reps: dict[tuple[str, int, FieldKey], Rep] = dataclasses.field(default_factory=dict)
    # Loop-header synthetic vid allocated for rebound locals: local_idx -> (vid, desc)
    rebound_locals: dict[int, tuple[VId, ObjectDesc]] = dataclasses.field(default_factory=dict)
    # Loop-header IR Phis rebound across back-edges (sharing `syn_vid` with a matching rebound local if present!)
    rebound_phis: dict[Phi, tuple[VId, ObjectDesc, bool]] = dataclasses.field(default_factory=dict)
    # Loop-header IR Phis forced to materialize on entry/back-edges
    forced_escape_phis: set[Phi] = dataclasses.field(default_factory=set)
    # Local slots that may hold a real Python object on >=1 back-edge (so loop body cannot assume slot is NULL/virtual)
    real_slots: set[int] = dataclasses.field(default_factory=set)


class _Analyzer:
    """Forward RPO abstract interpreter producing a pure `PeaPlan`."""

    def __init__(
            self,
            graph: Graph,
            *,
            skip_allocs: frozenset[Op] = frozenset(),
            no_half_virtual: frozenset[tuple[Op, Block]] = frozenset(),
    ) -> None:
        self._g = graph
        self.skip_allocs = skip_allocs
        self.no_half_virtual = no_half_virtual
        self.rejected_half_virtual: set[tuple[Op, Block]] = set()
        self.order = compute_rpo(graph)
        self._rpo_idx: dict[Block, int] = {b: i for i, b in enumerate(self.order)}
        self._idom = dominators(self.order)
        self.loops_raw = find_natural_loops(self.order, self._idom)
        self._use_blocks = build_use_blocks(self.order)

        # Map each value to its defining block (for dominance checks) and collect unmodified parameter loads
        self.def_block: dict[Value, Block] = {}
        written_locals: set[int] = set()
        for b in self.order:
            for phi in b.phis:
                self.def_block[phi] = b
            for op in b.ops:
                self.def_block[op] = b
                if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)):
                    written_locals.add(op.index)
        self.unmod_param_vals: set[Value] = {
            op
            for b in self.order
            for op in b.ops
            if isinstance(op, LoadLocal)
            and 0 <= op.index < graph.argcount
            and op.index not in written_locals
        }
        # Track unmodified parameters proven (by a dominating `GuardType`) to be frozen slotted dataclasses:
        # fields loaded from them are guaranteed kept alive by the caller for the entire call (rc >= 2 -> nofin)!
        self.frozen_unmod_params: dict[Value, Block] = {}
        # Track values backed by a frame local (`StoreLocal`/`SwapLocal`) so inner-loop / write-once locals
        # don't need redundant `Dup`/`Close` captures (preserving loop-invariant `ArrayBuf` hoisting!).
        local_writes: dict[int, list[tuple[Block, Op]]] = {}
        self.local_backed_vals: dict[Value, tuple[int, Block, Op]] = {}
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
        self._local_writes: dict[int, list[tuple[Block, Op]]] = local_writes
        self.local_write_blocks: dict[int, set[Block]] = {
            li: {wb for wb, _ in ws}
            for li, ws in local_writes.items()
        }
        self.local_write_counts: dict[int, int] = {li: len(ws) for li, ws in local_writes.items()}
        self.vid_borrowed_locals: dict[VId, list[tuple[int, Block, Op, Block, Op]]] = {}

        # Locals touched by LOCAL_TOUCH_GENERICS anywhere cannot be virtualized in `locals_`
        self.has_local_touch_generic = any(
            isinstance(op, Generic) and op.instr.opinfo.name in LOCAL_TOUCH_GENERICS
            for b in self.order
            for op in b.ops
        )
        # Locals referenced by `e.local` in any FrameState cannot be skipped cleanly unless handled;
        # we check deadness via bytecode liveness lazily per local index.
        self._dead_checkers: dict[int, ta.Callable[[FrameState], bool]] = {}

        # Blocks strictly dominating every normal return (hot spine — framed calls here avoid pending flush)
        self.hot_dom: set[Block] = self._compute_hot_dom()

        # Precompute natural loop metadata
        self._loop_meta: dict[Block, _LoopMeta] = {}
        for hdr, body in self.loops_raw.items():
            entry_preds = [p for p in hdr.preds if p in self._rpo_idx and p not in body]
            back_preds = [p for p in hdr.preds if p in body]
            if entry_preds and back_preds:
                self._loop_meta[hdr] = _LoopMeta(
                    header=hdr,
                    body=body,
                    entry_preds=entry_preds,
                    back_preds=back_preds,
                )

        self.next_vid: int = 0
        self._alloc_to_vid: dict[Op, VId] = {}
        self.descs: dict[VId, ObjectDesc] = {}

        # Per-block exit state and recorded effects (replaced cleanly when a loop body re-iterates!)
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
        self.resumed_cuts: dict[Block, ResumedCut] = {}  # keyed by p_cold
        self._skipped_cold_blocks: set[Block] = set()
        self.resumed_blocks: set[Block] = set()
        self.vid_at_resumed: set[tuple[Block, VId]] = set()
        self.vid_mutated_blocks: dict[VId, set[Block]] = {}  # vid -> blocks where StoreField/StoreMember mutated it
        self.unwrapped_boxes: dict[VId, list[tuple[Block, Op]]] = {}
        self.stolen_scalar_box_loads: set[tuple[VId, Op]] = set()

        # Benefit tracking: vids that gained at least one fold or avoided allocation on >=1 path
        self.folded_vids: set[VId] = set()
        self.escaped_at_def_only: dict[VId, bool] = {}
        self.never_virtual_vids: set[VId] = set()
        # Non-nofin captured fields per vid (only allowed when every normal return path from alloc_block passes
        # through an explicit `release_dtors` site for `vid`!)
        self.vid_dtor_caps: dict[VId, list[Value]] = {}
        self.dtor_cap_owners: dict[Value, set[VId]] = {}
        self.vid_proven_nofin_caps: dict[VId, set[Value]] = {}
        self.vid_dtor_rel_blocks: dict[VId, set[Block]] = {}
        # Coupled synthetic vids:
        # - `coupled_vids`: `(derived_vid, src_vids)` one-way dependency (if any `src_vid` aborts, `derived_vid` aborts)
        # - `block_merge_couplings`: per-block bidirectional merge couplings `(merged_vid, src_vids)` (cleared on
        #   `_reset_block` so superseded loop-iteration synthetic vids are cleaned up, and propagated bidirectionally
        #   in `finalize_plan` so aborting a merged/nullable vid ALWAYS aborts its source allocations too!).
        self.coupled_vids: list[tuple[VId, tuple[VId, ...]]] = []
        self.block_merge_couplings: dict[Block, list[tuple[VId, tuple[VId, ...]]]] = {}
        # Map block -> set of natural-loop headers containing that block (for loop-invariant framed call check)
        self.block_loops: dict[Block, set[Block]] = {b: set() for b in self.order}
        for hdr, body in self.loops_raw.items():
            for b in body:
                if b in self.block_loops:
                    self.block_loops[b].add(hdr)

        # Pre-check which candidates exist (fast bail-out if 0 candidates!)
        self._has_candidates = any(
            make_desc(b, op) is not None
            for b in self.order
            for op in b.ops
        )
        for b in self.order:
            self._reset_block(b)
        self._step = _Stepper(self)

    def doms(self, a: Block, b: Block) -> bool:
        at: Block | None = b
        while at is not None:
            if at is a:
                return True
            at = self._idom.get(at)
        return False

    def _val_dominates(self, v: Value, blk: Block) -> bool:
        db = self.def_block.get(v)
        if db is None:
            return True
        return self.doms(db, blk)

    def _compute_hot_dom(self) -> set[Block]:
        """Blocks that dominate all normal `Return` blocks (the unconditional hot path)."""

        ret_blks = [b for b in self.order if isinstance(b.term, Return)]
        if not ret_blks:
            return {self._g.entry}
        common: set[Block] | None = None
        for rb in ret_blks:
            anc: set[Block] = set()
            at: Block | None = rb
            while at is not None:
                anc.add(at)
                at = self._idom.get(at)
            common = anc if common is None else (common & anc)
        return common if common is not None else {self._g.entry}

    def local_dead_at(self, local_idx: int, state: FrameState) -> bool:
        chk = self._dead_checkers.get(local_idx)
        if chk is None:
            chk = make_local_dead_checker(self._g.decoded, local_idx)
            self._dead_checkers[local_idx] = chk
        return chk(state)

    def _local_dead_at_block(self, local_idx: int, blk: Block) -> bool:
        """
        True iff frame local `local_idx` is dead from entry to `blk` onward:
        - No `LoadLocal(local_idx)` is reachable in the IR from `blk` before `StoreLocal`/`SwapLocal(local_idx)`.
        - Every first leaving `FrameState` reachable from `blk` before `StoreLocal`/`SwapLocal(local_idx)` reports
          `self.local_dead_at(local_idx, st) == True` (and at least one such state or `Return` is reached).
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

    def _reset_block(self, blk: Block) -> None:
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

        # Entry-merge `SyntheticPhi`s at a loop header (not loop-carried `is_loop_phi=True` phis patched by
        # `_process_loop`) are loop-invariant: carry `ph` itself across every back-edge so `commit.py` never fills
        # a missing back-edge with a dummy `Const(None)` / `ConstInt(0)`.
        if not is_loop_phi and blk in self._loop_meta:
            inc_preds = {p for p, _ in incoming}
            for be in self._loop_meta[blk].back_preds:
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

    ##
    # Top-level RPO driver with loop-header fixpoint

    def run(self) -> PeaPlan:
        plan = PeaPlan()
        if not self._has_candidates:
            return plan

        # Analyze in RPO, delegating natural loops to `_analyze_loop`.
        idx = 0
        n = len(self.order)
        visited_in_loop: set[Block] = set()
        while idx < n:
            blk = self.order[idx]
            idx += 1
            if blk in visited_in_loop or blk in self._skipped_cold_blocks:
                continue
            if blk in self._loop_meta:
                lm = self._loop_meta[blk]
                self._analyze_loop(lm)
                visited_in_loop.update(lm.body)
            else:
                self._reset_block(blk)
                in_st = self._build_block_entry_state(blk)
                if in_st is not None:
                    self._step.analyze_block(blk, in_st)

        return finalize_plan(self)

    def _analyze_loop(self, lm: _LoopMeta) -> None:
        """
        Speculative bounded fixpoint over natural loop `lm`:
        - Assumes virtual objects live into `lm.header` stay virtual around the loop.
        - Re-iterates up to `_MAX_LOOP_ITERS` if a loop-entry virtual escapes inside the loop, a local is rebound to
          a compatible virtual allocation on a back-edge, or a field Phi refines its `Rep` (e.g. `Const(0)` -> `INT`).
        """

        hdr = lm.header
        sorted_body = sorted(lm.body, key=lambda b: self._rpo_idx[b])
        # Nested inner loops inside `lm.body` (headers other than `hdr`)
        inner_headers = {b for b in sorted_body if b is not hdr and b in self._loop_meta}

        # Snapshot entry_preds' pre-loop mat/phi lists and out_states so loop re-iterations never duplicate effects!
        entry_snap = {
            ep: (
                len(self.block_mats.get(ep, ())),
                len(self.block_phis.get(ep, ())),
                self.out_states[ep].clone() if ep in self.out_states else None,
            )
            for ep in lm.entry_preds
        }

        for iteration in range(_MAX_LOOP_ITERS):
            # Restore entry_preds to clean pre-loop snapshot
            for ep, (nm, np_, ost_ep) in entry_snap.items():
                if ep in self.block_mats:
                    del self.block_mats[ep][nm:]
                if ep in self.block_phis:
                    del self.block_phis[ep][np_:]
                if ost_ep is not None:
                    self.out_states[ep] = ost_ep.clone()

            # Clear effects on all blocks in loop body for this pass
            for b in sorted_body:
                self._reset_block(b)
                self.out_states.pop(b, None)
                self.in_states.pop(b, None)
                self._skipped_cold_blocks.discard(b)
                self.resumed_cuts.pop(b, None)

            # Build optimistic entry state at `hdr` from entry_preds only
            (
                hdr_st,
                hdr_field_phis,
                hdr_local_phis,
                hdr_live_phis,
                hdr_phi_phis,
                hdr_opt_phis,
            ) = self._build_loop_header_state(lm)
            if hdr_st is None:
                return

            # Walk `sorted_body` in RPO
            visited_inner: set[Block] = set()
            for b in sorted_body:
                if b in visited_inner or b in self._skipped_cold_blocks:
                    continue
                if b is hdr:
                    self._step.analyze_block(hdr, hdr_st)
                elif b in inner_headers:
                    self._analyze_loop(self._loop_meta[b])
                    visited_inner.update(self._loop_meta[b].body)
                else:
                    in_st = self._build_block_entry_state(b)
                    if in_st is not None:
                        self._step.analyze_block(b, in_st)

            # Inspect back-edge exit states to verify speculation & wire back-edge Phi inputs
            need_rerun = False
            live_backs = [be for be in lm.back_preds if be in self.out_states]
            if not live_backs:
                break

            # 1. Check virtual objects carried from entry
            for vid, field_phi_map in hdr_field_phis.items():
                if vid in lm.forced_escape_vids:
                    continue
                hdr_ost_1 = self.in_states[hdr].objects.get(vid)
                hdr_lkey_1 = (
                    _fields_layout_key(hdr_ost_1.desc, hdr_ost_1.fields)
                    if (hdr_ost_1 is not None and hdr_ost_1.fields is not None) else None
                )
                ok_all = True
                for be in live_backs:
                    bst = self.out_states[be]
                    bost = bst.objects.get(vid)
                    if bost is None or bost.kind != 'virtual' or bost.fields is None:
                        ok_all = False
                        break
                    if (
                        hdr_lkey_1 is None or
                        _fields_layout_key(bost.desc, bost.fields) != hdr_lkey_1
                    ):
                        ok_all = False
                        break
                    # Any nested-virtual field (not in `field_phi_map`) must stay bound to the same nested vid!
                    if hdr_ost_1 is not None and hdr_ost_1.fields is not None:
                        for fk_nv, hslot_nv in hdr_ost_1.fields.items():
                            if hslot_nv.vid is not None and bost.fields[fk_nv].vid != hslot_nv.vid:
                                ok_all = False
                                break
                        if not ok_all:
                            break
                if not ok_all:
                    lm.forced_escape_vids.add(vid)
                    need_rerun = True
                    continue

                # Wire back-edge incoming values & check rep refinement
                for fk, (sp, init_slot) in field_phi_map.items():
                    be_vals: list[tuple[Block, Value]] = []
                    be_reps: list[Rep] = []
                    for be in live_backs:
                        bslot = self.out_states[be].objects[vid].fields[fk]  # type: ignore[index]
                        if bslot.vid is not None:
                            ok_all = False
                            break
                        be_vals.append((be, bslot.val))
                        be_reps.append(_field_val_rep(bslot))
                    if not ok_all:
                        lm.forced_escape_vids.add(vid)
                        need_rerun = True
                        break
                    all_vals = [init_slot.val, *(v for _, v in be_vals)]
                    all_reps = [_field_val_rep(init_slot), *be_reps]
                    want_rep = _merge_field_rep(all_reps, all_vals)
                    if want_rep is not sp.rep:
                        lm.refined_reps[('vid', vid, fk)] = want_rep
                        need_rerun = True
                    else:
                        sp.incoming.extend(be_vals)

            # 2. Check locals rebound on back-edges (e.g. `pair = (pair[1], pair[0] + 1)` or `cur = _SlotPair(...)`)
            # Detect new locals bound to compatible virtuals on back-edges
            candidate_locals: set[int] = set(hdr_local_phis.keys())
            for be in live_backs:
                candidate_locals.update(self.out_states[be].locals_.keys())

            for lidx in sorted(candidate_locals):
                if lidx in lm.forced_escape_locals or self.has_local_touch_generic:
                    continue
                if lidx in hdr_local_phis:
                    syn_vid, l_field_phis = hdr_local_phis[lidx]
                    syn_desc = self.descs[syn_vid]
                    hdr_ost_l = self.in_states[hdr].objects.get(syn_vid)
                    hdr_lkey_l = (
                        _fields_layout_key(syn_desc, hdr_ost_l.fields)
                        if (hdr_ost_l is not None and hdr_ost_l.fields is not None) else None
                    )
                    ok_l = True
                    for be in live_backs:
                        blb = self.out_states[be].locals_.get(lidx)
                        if blb is None or blb.vid is None:
                            ok_l = False
                            break
                        bost = self.out_states[be].objects.get(blb.vid)
                        if (
                            bost is None or
                            bost.kind != 'virtual' or
                            bost.fields is None or
                            bost.desc.merge_key() != syn_desc.merge_key() or
                            set(bost.fields.keys()) != set(l_field_phis.keys()) or
                            (hdr_lkey_l is not None and _fields_layout_key(bost.desc, bost.fields) != hdr_lkey_l)
                        ):
                            ok_l = False
                            break
                    if not ok_l:
                        lm.forced_escape_locals.add(lidx)
                        lm.rebound_locals.pop(lidx, None)
                        need_rerun = True
                        continue

                    for fk, (sp, init_slot_l) in l_field_phis.items():
                        be_vals_l: list[tuple[Block, Value]] = []
                        be_reps_l: list[Rep] = []
                        for be in live_backs:
                            bvid = self.out_states[be].locals_[lidx].vid
                            bvid = check.not_none(bvid)
                            bslot = self.out_states[be].objects[bvid].fields[fk]  # type: ignore[index]
                            if bslot.vid is not None:
                                ok_l = False
                                break
                            be_vals_l.append((be, bslot.val))
                            be_reps_l.append(_field_val_rep(bslot))
                        if not ok_l:
                            lm.forced_escape_locals.add(lidx)
                            lm.rebound_locals.pop(lidx, None)
                            need_rerun = True
                            break
                        all_vals_l = ([init_slot_l.val] if init_slot_l is not None else []) + [v for _, v in be_vals_l]
                        all_reps_l = ([_field_val_rep(init_slot_l)] if init_slot_l is not None else []) + be_reps_l
                        want_rep_l = _merge_field_rep(all_reps_l, all_vals_l)
                        if want_rep_l is not sp.rep:
                            lm.refined_reps[('local', lidx, fk)] = want_rep_l
                            need_rerun = True
                        else:
                            sp.incoming.extend(be_vals_l)
                    if lidx in hdr_live_phis and not need_rerun:
                        lphi = hdr_live_phis[lidx]
                        for be in live_backs:
                            lphi.incoming.append((be, self._const_bool_val(True)))
                else:
                    # Not yet tracked as rebound local at `hdr`: check if all back-edges bind `lidx` to compatible
                    # virtuals and entry either binds a compatible virtual or leaves `lidx` unbound (fresh local).
                    if lidx < self._g.argcount:
                        continue
                    be_descs: list[tuple[ObjectDesc, ta.Any]] = []
                    all_be_virt = True
                    for be in live_backs:
                        blb = self.out_states[be].locals_.get(lidx)
                        if blb is None or blb.vid is None:
                            all_be_virt = False
                            break
                        bost = self.out_states[be].objects.get(blb.vid)
                        if bost is None or bost.kind != 'virtual' or bost.fields is None:
                            all_be_virt = False
                            break
                        be_descs.append((bost.desc, _fields_layout_key(bost.desc, bost.fields)))
                    if not all_be_virt or not be_descs:
                        continue
                    first_mk, first_keys = be_descs[0][0].merge_key(), be_descs[0][1]
                    if not first_keys:
                        continue
                    if not all(d.merge_key() == first_mk and ks == first_keys for d, ks in be_descs[1:]):
                        continue
                    # Check entry preds: either all have a compatible virtual in `lidx`, or all have `lidx` unset
                    entry_states = [self.out_states[ep] for ep in lm.entry_preds if ep in self.out_states]
                    if not entry_states:
                        continue
                    entry_all_unset = all(
                        lidx not in es.locals_ and lidx not in es.slot_has_real
                        for es in entry_states
                    )
                    entry_all_compat = all(
                        (elb := es.locals_.get(lidx)) is not None and
                        elb.vid is not None and
                        (eost := es.objects.get(elb.vid)) is not None and
                        eost.kind == 'virtual' and
                        eost.fields is not None and
                        eost.desc.merge_key() == first_mk and
                        _fields_layout_key(eost.desc, eost.fields) == first_keys
                        for es in entry_states
                    )
                    # Skip if all entry preds AND all back-edges already hold the EXACT SAME vid (handled by Step 1!)
                    entry_vids_set = {
                        es.locals_[lidx].vid
                        for es in entry_states
                        if lidx in es.locals_ and es.locals_[lidx].vid is not None
                    }
                    be_vids_set = {
                        self.out_states[be].locals_[lidx].vid
                        for be in live_backs
                    }
                    if len(entry_vids_set) == 1 and be_vids_set == entry_vids_set:
                        continue
                    if entry_all_unset or entry_all_compat:
                        syn_vid = self.alloc_vid(be_descs[0][0], def_block=hdr)
                        lm.rebound_locals[lidx] = (syn_vid, be_descs[0][0])
                        # Seed initial field reps from BOTH entry (if compat) AND all back-edges!
                        for fk in first_keys:
                            all_s: list[FieldSlot] = []
                            if entry_all_compat:
                                for es in entry_states:
                                    evid = check.not_none(es.locals_[lidx].vid)
                                    ef = check.not_none(es.objects[evid].fields)
                                    all_s.append(ef[fk])
                            for be in live_backs:
                                bvid_s = check.not_none(self.out_states[be].locals_[lidx].vid)
                                bf = check.not_none(self.out_states[be].objects[bvid_s].fields)
                                all_s.append(bf[fk])
                            mrep = _merge_field_rep([_field_val_rep(s) for s in all_s], [s.val for s in all_s])
                            lm.refined_reps.setdefault(('local', lidx, fk), mrep)
                        need_rerun = True

            # 2b. Loop-Header Local Soundness Invariant:
            # Every virtual/nullable local live into `hdr` that was NOT in `hdr_local_phis` AND NOT just promoted
            # into `lm.rebound_locals` MUST still hold the exact same binding on EVERY live back-edge!
            hdr_in_st = self.in_states[hdr]
            for lidx, lb_hdr in hdr_in_st.locals_.items():
                if lidx in hdr_local_phis or lidx in lm.rebound_locals or lidx in lm.forced_escape_locals:
                    continue

                if lb_hdr.vid is not None:
                    if not all(
                        (blb := self.out_states[be].locals_.get(lidx)) is not None and
                        blb.vid == lb_hdr.vid
                        for be in live_backs
                    ):
                        lm.forced_escape_locals.add(lidx)
                        need_rerun = True

                elif lb_hdr.nullable is not None:
                    if not all(
                        (blb := self.out_states[be].locals_.get(lidx)) is not None and
                        blb.nullable == lb_hdr.nullable
                        for be in live_backs
                    ):
                        self.never_virtual_vids.add(lb_hdr.nullable.vid)
                        lm.forced_escape_locals.add(lidx)
                        need_rerun = True

            # 2c. Back-Edge `slot_has_real` & Unaccounted-Local Soundness Invariant:
            # 1) If ANY back-edge ends with a real Python object in local slot `lidx` (`lidx in out_st.slot_has_real`),
            #    iteration >= 1 enters `hdr` with a live real object in `localsplus[lidx]`: NO `StoreLocal`/`SwapLocal`
            #    in the loop body may assume `localsplus[lidx]` is NULL/virtual and delete itself!
            # 2) If ANY back-edge carries an unaccounted virtual/nullable local `lidx` (not in `hdr_local_phis`,
            #    `lm.rebound_locals`, or identical to `hdr_in_st.locals_[lidx]`) AND `lidx` is NOT dead at `hdr`,
            #    force `lidx` into `lm.real_slots` so the next iteration sees the real stored object, not NULL!
            new_real_slots: set[int] = {
                lidx
                for be in live_backs
                for lidx in self.out_states[be].slot_has_real
                if lidx not in hdr_in_st.slot_has_real
            }

            for be in live_backs:
                be_st = self.out_states[be]
                for lidx, blb in be_st.locals_.items():
                    if (
                        lidx in hdr_in_st.slot_has_real or
                        lidx in new_real_slots or
                        lidx in hdr_local_phis or
                        lidx in lm.rebound_locals
                    ):
                        continue

                    hlb = hdr_in_st.locals_.get(lidx)
                    if hlb is not None and (
                        (hlb.vid is not None and blb.vid == hlb.vid) or
                        (hlb.nullable is not None and blb.nullable == hlb.nullable)
                    ):
                        continue

                    if not self._local_dead_at_block(lidx, hdr):
                        new_real_slots.add(lidx)

            if new_real_slots:
                lm.real_slots.update(new_real_slots)
                lm.forced_escape_locals.update(new_real_slots)
                for lidx in new_real_slots:
                    lm.rebound_locals.pop(lidx, None)
                need_rerun = True

            # 3. Verify & wire loop-header IR `Phi`s (`hdr_phi_phis`, `hdr_opt_phis`, and shared `rebound_phis`)
            pred_idx_h = {p: i for i, p in enumerate(hdr.preds)}
            # 3a. Standalone rebound IR Phis (not sharing a syn_vid with a rebound local)
            for phi, (syn_vid_p, p_field_phis) in hdr_phi_phis.items():
                if phi in lm.forced_escape_phis:
                    continue
                syn_desc_p = self.descs[syn_vid_p]
                hdr_ost_p = self.in_states[hdr].objects.get(syn_vid_p)
                hdr_lkey_p = (
                    _fields_layout_key(syn_desc_p, hdr_ost_p.fields)
                    if (hdr_ost_p is not None and hdr_ost_p.fields is not None) else None
                )
                ok_p = True
                for be in live_backs:
                    inc_be = phi.incoming[pred_idx_h[be]]
                    bvid_p = self.out_states[be].aliases.get(inc_be)
                    if bvid_p is None:
                        ok_p = False
                        break
                    bost_p = self.out_states[be].objects.get(bvid_p)
                    if (
                        bost_p is None or
                        bost_p.kind != 'virtual' or
                        bost_p.fields is None or
                        bost_p.desc.merge_key() != syn_desc_p.merge_key() or
                        set(bost_p.fields.keys()) != set(p_field_phis.keys()) or
                        (hdr_lkey_p is not None and _fields_layout_key(bost_p.desc, bost_p.fields) != hdr_lkey_p)
                    ):
                        ok_p = False
                        break
                if not ok_p:
                    lm.forced_escape_phis.add(phi)
                    lm.rebound_phis.pop(phi, None)
                    need_rerun = True
                    continue
                for fk, (sp, init_slot_p) in p_field_phis.items():
                    be_vals_p: list[tuple[Block, Value]] = []
                    be_reps_p: list[Rep] = []
                    for be in live_backs:
                        inc_be = phi.incoming[pred_idx_h[be]]
                        bvid_p = check.not_none(self.out_states[be].aliases.get(inc_be))
                        bslot_p = self.out_states[be].objects[bvid_p].fields[fk]  # type: ignore[index]
                        if bslot_p.vid is not None:
                            ok_p = False
                            break
                        be_vals_p.append((be, bslot_p.val))
                        be_reps_p.append(_field_val_rep(bslot_p))
                    if not ok_p:
                        lm.forced_escape_phis.add(phi)
                        lm.rebound_phis.pop(phi, None)
                        need_rerun = True
                        break
                    all_vals_p = [init_slot_p.val, *(v for _, v in be_vals_p)]
                    all_reps_p = [_field_val_rep(init_slot_p), *be_reps_p]
                    want_rep_p = _merge_field_rep(all_reps_p, all_vals_p)
                    if want_rep_p is not sp.rep:
                        lm.refined_reps[('phi', id(phi), fk)] = want_rep_p
                        need_rerun = True
                    else:
                        sp.incoming.extend(be_vals_p)

            # 3b. Verify shared rebound IR Phis (sharing `syn_vid` with a rebound local!)
            for phi, (syn_vid_s, _, is_shared) in list(lm.rebound_phis.items()):
                if not is_shared or phi in lm.forced_escape_phis:
                    continue
                # Check that `syn_vid_s` is still in `lm.rebound_locals` and back-edge incoming matches that local!
                owner_lidx = next((li for li, (sv, _) in lm.rebound_locals.items() if sv == syn_vid_s), None)
                if owner_lidx is None or not all(
                    (bvid_x := self.out_states[be].aliases.get(phi.incoming[pred_idx_h[be]])) is not None and
                    (blb_x := self.out_states[be].locals_.get(owner_lidx)) is not None and
                    blb_x.vid == bvid_x
                    for be in live_backs
                ):
                    lm.forced_escape_phis.add(phi)
                    lm.rebound_phis.pop(phi, None)
                    need_rerun = True

            # 3c. Check optimistic (unclassified) IR Phis on `hdr` against back-edge incoming values!
            for phi, entry_vid in hdr_opt_phis.items():
                if phi in lm.forced_escape_phis or phi in lm.rebound_phis:
                    continue
                be_vids_phi: list[VId | None] = []
                for be in live_backs:
                    inc_be = phi.incoming[pred_idx_h[be]]
                    be_vids_phi.append(self.out_states[be].aliases.get(inc_be))
                # Case 1: Loop-invariant (every back-edge passes `entry_vid` or `phi` itself)
                if all(bv == entry_vid for bv in be_vids_phi):
                    self.block_dead_phis[hdr].append((entry_vid, hdr, phi))
                    continue
                # Case 2: All back-edges pass compatible virtual objects!
                entry_ost_p = self.in_states[hdr].objects.get(entry_vid)
                if (
                    entry_ost_p is not None and entry_ost_p.fields is not None and
                    all(bv is not None for bv in be_vids_phi) and
                    all(
                        (bo := self.out_states[be].objects.get(check.not_none(bv))) is not None and
                        bo.kind == 'virtual' and
                        bo.fields is not None and
                        bo.desc.merge_key() == entry_ost_p.desc.merge_key() and
                        _fields_layout_key(bo.desc, bo.fields) == _fields_layout_key(
                            entry_ost_p.desc, entry_ost_p.fields,
                        )
                        for be, bv in zip(live_backs, be_vids_phi)
                    )
                ):
                    # Check if a rebound local already has the EXACT same back-edge vids -> share its `syn_vid`!
                    shared_sv: tuple[VId, ObjectDesc] | None = None
                    for li_r, (sv_r, desc_r) in lm.rebound_locals.items():
                        if (
                            desc_r.merge_key() == entry_ost_p.desc.merge_key() and
                            all(
                                (blb_r := self.out_states[be].locals_.get(li_r)) is not None and
                                blb_r.vid == bv
                                for be, bv in zip(live_backs, be_vids_phi)
                            )
                        ):
                            shared_sv = (sv_r, desc_r)
                            break
                    if shared_sv is not None:
                        lm.rebound_phis[phi] = (shared_sv[0], shared_sv[1], True)
                    else:
                        syn_vid_new = self.alloc_vid(entry_ost_p.desc, def_block=hdr)
                        lm.rebound_phis[phi] = (syn_vid_new, entry_ost_p.desc, False)
                        for fk in entry_ost_p.fields:
                            all_sp = [entry_ost_p.fields[fk]] + [
                                check.not_none(self.out_states[be].objects[check.not_none(bv)].fields)[fk]
                                for be, bv in zip(live_backs, be_vids_phi)
                            ]
                            mrep_p = _merge_field_rep([_field_val_rep(s) for s in all_sp], [s.val for s in all_sp])
                            lm.refined_reps.setdefault(('phi', id(phi), fk), mrep_p)
                    need_rerun = True
                else:
                    # Incompatible or non-virtual back-edge -> force materialize `phi`!
                    lm.forced_escape_phis.add(phi)
                    need_rerun = True

            # 3d. Rewrite back-edge incoming values for any `forced_escape_phis`
            if not need_rerun:
                for phi in lm.forced_escape_phis:
                    for be in live_backs:
                        inc_be = phi.incoming[pred_idx_h[be]]
                        pst_be = self.out_states[be]
                        bvid_f = pst_be.aliases.get(inc_be)
                        if bvid_f is not None:
                            bost_f = pst_be.objects.get(bvid_f)
                            if bost_f is not None and bost_f.kind == 'virtual':
                                p_locs_f = tuple(sorted(li for li, lb in pst_be.locals_.items() if lb.vid == bvid_f))
                                mv_f = self._step.materialize_object(
                                    bvid_f,
                                    be,
                                    None,
                                    pst_be,
                                    state=None,
                                    into_locals=p_locs_f,
                                    is_edge_mat=True,
                                    edge_target=hdr,
                                )
                                for li in p_locs_f:
                                    pst_be.locals_.pop(li, None)
                                    pst_be.slot_has_real.add(li)
                                self.block_phi_rewrites[hdr].append(
                                    (bvid_f, phi, be, mv_f, bool(p_locs_f) and isinstance(inc_be, Dup)),
                                )
                            elif bost_f is not None and bost_f.kind == 'escaped' and bost_f.mat_val is not None:
                                self.block_phi_rewrites[hdr].append(
                                    (bvid_f, phi, be, bost_f.mat_val, isinstance(inc_be, Dup)),
                                )

            if not need_rerun:
                break

            # On final fallback iteration, force-escape all remaining loop-entry virtuals so we converge cleanly.
            if iteration == _MAX_LOOP_ITERS - 2:
                lm.forced_escape_vids.update(hdr_field_phis.keys())
                lm.forced_escape_locals.update(hdr_local_phis.keys())
                lm.real_slots.update(hdr_local_phis.keys())
                lm.real_slots.update(lm.rebound_locals.keys())
                lm.forced_escape_locals.update(lm.rebound_locals.keys())
                for b_loc in sorted_body:
                    for op_loc in b_loc.ops:
                        if isinstance(op_loc, (StoreLocal, SwapLocal)):
                            lm.real_slots.add(op_loc.index)
                            lm.forced_escape_locals.add(op_loc.index)
                lm.forced_escape_phis.update(hdr_phi_phis.keys())
                lm.forced_escape_phis.update(hdr_opt_phis.keys())
                lm.forced_escape_phis.update(lm.rebound_phis.keys())
                lm.rebound_locals.clear()
                lm.rebound_phis.clear()

    def _const_bool_val(self, val: bool) -> Value:
        # Sentinel ConstBool marker (materialized as ConstBool op in commit where needed)
        return ConstBool(value=val, rep=Rep.BOOL)

    def _build_loop_header_state(
            self,
            lm: _LoopMeta,
    ) -> tuple[
        VirtualState | None,
        dict[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot]]],
        dict[int, tuple[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot | None]]]],
        dict[int, SyntheticPhi],
        dict[Phi, tuple[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot]]]],
        dict[Phi, VId],
    ]:
        hdr = lm.header
        live_entries = [ep for ep in lm.entry_preds if ep in self.out_states]
        if not live_entries:
            return None, {}, {}, {}, {}, {}

        # Merge entry predecessors into `base` (skipping IR Phis on `hdr` — handled below with back-edge awareness!)
        base = self._merge_predecessors(hdr, live_entries, skip_ir_phis=True)
        hdr_field_phis: dict[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot]]] = {}
        hdr_local_phis: dict[int, tuple[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot | None]]]] = {}
        hdr_live_phis: dict[int, SyntheticPhi] = {}
        hdr_phi_phis: dict[Phi, tuple[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot]]]] = {}
        hdr_opt_phis: dict[Phi, VId] = {}

        # Materialize any forced-escape objects (plus any virtual whose `def_block` does not dominate `hdr`,
        # e.g. when a `Dispatch` exception handler enters the loop bypassing `alloc_block`) on `live_entries`!
        non_dom_vids = [
            vid
            for vid, ost in base.objects.items()
            if ost.kind == 'virtual' and not self.doms(self.vid_def_block[vid], hdr)
        ]
        for vid in list(lm.forced_escape_vids) + non_dom_vids:
            ost = base.objects.get(vid)
            if ost is not None and ost.kind == 'virtual':
                self._step.materialize_on_preds(vid, live_entries, hdr, base)

        for lidx, lb_nd in list(base.locals_.items()):
            if lb_nd.nullable is not None and not self.doms(self.vid_def_block[lb_nd.nullable.vid], hdr):
                self.never_virtual_vids.add(lb_nd.nullable.vid)
                base.locals_.pop(lidx, None)
                base.slot_has_real.add(lidx)

        for lidx in list(lm.forced_escape_locals):
            lb = base.locals_.get(lidx)
            if lb is not None and lb.vid is not None:
                vid_l = lb.vid
                self._step.materialize_on_preds(vid_l, live_entries, hdr, base)
            elif lb is not None and lb.nullable is not None:
                self.never_virtual_vids.add(lb.nullable.vid)
                base.locals_.pop(lidx, None)
                base.slot_has_real.add(lidx)

        base.slot_has_real.update(lm.real_slots)

        # Materialize entry incoming values of any `forced_escape_phis`
        pred_idx_h = {p: i for i, p in enumerate(hdr.preds)}
        for phi in list(lm.forced_escape_phis):
            for ep in live_entries:
                inc_ep = phi.incoming[pred_idx_h[ep]]
                pst_ep = self.out_states[ep]
                evid_f = pst_ep.aliases.get(inc_ep)
                if evid_f is not None:
                    eost_f = pst_ep.objects.get(evid_f)
                    if eost_f is not None and eost_f.kind == 'virtual':
                        bound_locs_f = tuple(sorted(li for li, lb in pst_ep.locals_.items() if lb.vid == evid_f))
                        mv_f = self._step.materialize_object(
                            evid_f,
                            ep,
                            None,
                            pst_ep,
                            state=None,
                            into_locals=bound_locs_f,
                            is_edge_mat=True,
                            edge_target=hdr,
                        )
                        for li in bound_locs_f:
                            pst_ep.locals_.pop(li, None)
                            pst_ep.slot_has_real.add(li)
                            base.locals_.pop(li, None)
                            base.slot_has_real.add(li)
                        if evid_f in base.objects:
                            base.objects[evid_f].kind = 'escaped'
                            base.objects[evid_f].mat_val = mv_f
                            base.objects[evid_f].fields = None
                            base.objects[evid_f].clobbered = True
                        self.block_phi_rewrites[hdr].append(
                            (evid_f, phi, ep, mv_f, bool(bound_locs_f) and isinstance(inc_ep, Dup)),
                        )
                    elif eost_f is not None and eost_f.kind == 'escaped' and eost_f.mat_val is not None:
                        self.block_phi_rewrites[hdr].append(
                            (evid_f, phi, ep, eost_f.mat_val, isinstance(inc_ep, Dup)),
                        )

        # Build speculative loop-header Phis for rebound locals
        for lidx, (syn_vid, syn_desc) in lm.rebound_locals.items():
            # Determine field keys from refined_reps
            fkeys = sorted(
                (fk for (tag, li, fk) in lm.refined_reps if tag == 'local' and li == lidx),
                key=str,
            )
            if not fkeys:
                continue
            entry_lb = base.locals_.get(lidx)
            entry_ost = base.objects.get(entry_lb.vid) if (entry_lb is not None and entry_lb.vid is not None) else None
            new_fields: dict[FieldKey, FieldSlot] = {}
            l_phis: dict[FieldKey, tuple[SyntheticPhi, FieldSlot | None]] = {}
            for fk in fkeys:
                rep = lm.refined_reps[('local', lidx, fk)]
                init_slot = entry_ost.fields.get(fk) if (entry_ost is not None and entry_ost.fields is not None) else None  # noqa: E501
                inc: list[tuple[Block, Value]] = []
                for ep in live_entries:
                    if init_slot is not None:
                        ep_lb = self.out_states[ep].locals_.get(lidx)
                        ep_val = (
                            self.out_states[ep].objects[ep_lb.vid].fields[fk].val  # type: ignore[index]
                            if (ep_lb is not None and ep_lb.vid is not None) else init_slot.val
                        )
                        inc.append((ep, ep_val))
                    else:
                        inc.append((ep, self._dummy_val(rep)))
                sp = self.add_synth_phi(
                    hdr,
                    rep,
                    init_slot.val.type if init_slot is not None else None,
                    inc,
                    vid=syn_vid,
                    is_loop_phi=True,
                )
                meta = init_slot.meta if init_slot is not None else None
                new_fields[fk] = FieldSlot(
                    val=sp.placeholder,
                    owned=(rep is Rep.REF),
                    meta=meta,
                )
                l_phis[fk] = (sp, init_slot)

            live_flag: Value | None = None
            if entry_ost is None:
                # Local was unbound on entry -> conditional `live_flag` Phi (False on entry, True on back-edges)
                lphi = self.add_synth_phi(
                    hdr,
                    Rep.BOOL,
                    bool,
                    [(ep, self._const_bool_val(False)) for ep in live_entries],
                    vid=syn_vid,
                    is_loop_phi=True,
                )
                hdr_live_phis[lidx] = lphi
                live_flag = lphi.placeholder

            base.objects[syn_vid] = ObjState(
                vid=syn_vid,
                desc=syn_desc,
                kind='virtual',
                fields=new_fields,
            )
            base.locals_[lidx] = LocalBinding(vid=syn_vid, live_flag=live_flag)
            hdr_local_phis[lidx] = (syn_vid, l_phis)

        # Build speculative loop-header bindings for IR `Phi`s on `hdr`
        for phi in hdr.phis:
            if phi in lm.forced_escape_phis:
                continue
            if phi in lm.rebound_phis:
                syn_vid_p, syn_desc_p, is_shared = lm.rebound_phis[phi]
                if is_shared and syn_vid_p in base.objects:
                    base.aliases[phi] = syn_vid_p
                    self.block_dead_phis[hdr].append((syn_vid_p, hdr, phi))
                    continue
                fkeys_p = sorted(
                    (fk for (tag, pid, fk) in lm.refined_reps if tag == 'phi' and pid == id(phi)),
                    key=str,
                )
                e_inc0 = phi.incoming[pred_idx_h[live_entries[0]]]
                evid0 = self.out_states[live_entries[0]].aliases.get(e_inc0)
                eost0 = base.objects.get(evid0) if evid0 is not None else None
                if fkeys_p and eost0 is not None and eost0.fields is not None:
                    new_fields_p: dict[FieldKey, FieldSlot] = {}
                    p_phis: dict[FieldKey, tuple[SyntheticPhi, FieldSlot]] = {}
                    for fk in fkeys_p:
                        rep_p = lm.refined_reps[('phi', id(phi), fk)]
                        init_slot_p = eost0.fields[fk]
                        inc_p = [
                            (
                                ep,
                                check.not_none(
                                    self.out_states[ep].objects[
                                        check.not_none(self.out_states[ep].aliases.get(phi.incoming[pred_idx_h[ep]]))
                                    ].fields,
                                )[fk].val,
                            )
                            for ep in live_entries
                        ]
                        sp_p = self.add_synth_phi(
                            hdr,
                            rep_p,
                            init_slot_p.val.type if rep_p is Rep.REF else None,
                            inc_p,
                            vid=syn_vid_p,
                            is_loop_phi=True,
                        )
                        new_fields_p[fk] = FieldSlot(
                            val=sp_p.placeholder,
                            owned=(rep_p is Rep.REF),
                            meta=init_slot_p.meta,
                        )
                        p_phis[fk] = (sp_p, init_slot_p)
                    base.objects[syn_vid_p] = ObjState(
                        vid=syn_vid_p,
                        desc=syn_desc_p,
                        kind='virtual',
                        fields=new_fields_p,
                        live_refs={phi},
                    )
                    base.aliases[phi] = syn_vid_p
                    self.block_dead_phis[hdr].append((syn_vid_p, hdr, phi))
                    hdr_phi_phis[phi] = (syn_vid_p, p_phis)
                continue

            # Unclassified IR Phi: if all entry preds supply the same virtual vid, optimistically alias to it
            entry_vids_phi = [self.out_states[ep].aliases.get(phi.incoming[pred_idx_h[ep]]) for ep in live_entries]
            if all(v is not None and v == entry_vids_phi[0] for v in entry_vids_phi):
                evid_o = check.not_none(entry_vids_phi[0])
                eost_o = base.objects.get(evid_o)
                if eost_o is not None and eost_o.kind == 'virtual':
                    base.aliases[phi] = evid_o
                    hdr_opt_phis[phi] = evid_o
                elif eost_o is not None and eost_o.kind == 'escaped' and eost_o.mat_val is not None:
                    for ep in live_entries:
                        ep_ost = self.out_states[ep].objects.get(evid_o)
                        if ep_ost is not None and ep_ost.mat_val is not None:
                            inc_o = phi.incoming[pred_idx_h[ep]]
                            self.block_phi_rewrites[hdr].append(
                                (evid_o, phi, ep, ep_ost.mat_val, isinstance(inc_o, Dup)),
                            )
            elif any(v is not None for v in entry_vids_phi):
                # Mixed virtual/non-virtual on entry -> force materialize entry arms
                for ep, v in zip(live_entries, entry_vids_phi):
                    if v is not None:
                        pst_ep = self.out_states[ep]
                        eost_ep = pst_ep.objects.get(v)
                        inc_e = phi.incoming[pred_idx_h[ep]]
                        if eost_ep is not None and eost_ep.kind == 'virtual':
                            bound_locs_e = tuple(sorted(li for li, lb in pst_ep.locals_.items() if lb.vid == v))
                            mv_e = self._step.materialize_object(
                                v,
                                ep,
                                None,
                                pst_ep,
                                state=None,
                                into_locals=bound_locs_e,
                                is_edge_mat=True,
                                edge_target=hdr,
                            )
                            for li in bound_locs_e:
                                pst_ep.locals_.pop(li, None)
                                pst_ep.slot_has_real.add(li)
                                base.locals_.pop(li, None)
                                base.slot_has_real.add(li)
                            self.block_phi_rewrites[hdr].append(
                                (v, phi, ep, mv_e, bool(bound_locs_e) and isinstance(inc_e, Dup)),
                            )
                        elif eost_ep is not None and eost_ep.kind == 'escaped' and eost_ep.mat_val is not None:
                            self.block_phi_rewrites[hdr].append(
                                (v, phi, ep, eost_ep.mat_val, isinstance(inc_e, Dup)),
                            )

        # Build speculative loop-header Phis for objects carried live into `hdr` (e.g. mutable `acc` before loop)
        rebound_entry_vids = {
            base.locals_[li].vid for li in lm.rebound_locals if li in base.locals_
        } | {
            sv for sv, _, _ in lm.rebound_phis.values()
        }
        for vid, ost in list(base.objects.items()):
            if ost.kind != 'virtual' or ost.fields is None or vid in lm.forced_escape_vids or vid in rebound_entry_vids:
                continue
            # Only create loop Phis for objects that can be mutated (AllocDesc/RecordDesc) and are actually referenced
            if isinstance(ost.desc, TupleDesc):
                continue
            f_phis: dict[FieldKey, tuple[SyntheticPhi, FieldSlot]] = {}
            new_fields_v: dict[FieldKey, FieldSlot] = {}
            for fk, slot in ost.fields.items():
                if slot.vid is not None:
                    new_fields_v[fk] = slot.clone()
                    continue
                rep = lm.refined_reps.get(('vid', vid, fk), _field_val_rep(slot))
                inc_v = [(ep, slot.val) for ep in live_entries]
                sp = self.add_synth_phi(
                    hdr,
                    rep,
                    slot.val.type if rep is Rep.REF else None,
                    inc_v,
                    vid=vid,
                    is_loop_phi=True,
                )
                new_fields_v[fk] = FieldSlot(
                    val=sp.placeholder,
                    owned=(rep is Rep.REF and not isinstance(slot.val, Const)),
                    meta=slot.meta,
                )
                f_phis[fk] = (sp, slot)
            ost.fields = new_fields_v
            hdr_field_phis[vid] = f_phis

        return base, hdr_field_phis, hdr_local_phis, hdr_live_phis, hdr_phi_phis, hdr_opt_phis

    def _dummy_val(self, rep: Rep) -> Value:
        if rep is Rep.INT:
            return ConstInt(value=0, rep=Rep.INT)
        if rep is Rep.FLOAT:
            return ConstFloat(obj=0.0, rep=Rep.FLOAT)
        if rep is Rep.BOOL:
            return ConstBool(value=False, rep=Rep.BOOL)
        return Const(obj=None, rep=Rep.REF, type=type(None))

    ##
    # Entry state construction & CFG state merging

    def _build_block_entry_state(self, blk: Block) -> VirtualState | None:
        if blk is self._g.entry:
            st = VirtualState()
            st.slot_has_real.update(range(self._g.argcount))
            return st

        live_preds = [p for p in blk.preds if p in self.out_states and p not in self._skipped_cold_blocks]
        if not live_preds:
            return None

        # Irreducible loop entry: a reachable back-edge pred (`rpo_idx[p] >= rpo_idx[blk]`) bypassed natural-loop
        # dominance (e.g. a `Dispatch` exception handler jumping into a loop). Materialize all incoming virtuals
        # on `live_preds` and mark all local slots conservatively as `slot_has_real`!
        blk_rpo = self._rpo_idx[blk]
        has_irred_back = any(
            p in self._rpo_idx and self._rpo_idx[p] >= blk_rpo and p not in self._skipped_cold_blocks
            for p in blk.preds
        )
        if has_irred_back:
            st = self._merge_predecessors(blk, live_preds, skip_ir_phis=True)
            for vid, ost in list(st.objects.items()):
                if ost.kind == 'virtual':
                    self._step.materialize_on_preds(vid, live_preds, blk, st)

                elif ost.kind == 'half_virtual':
                    if ost.merge_block is not None:
                        self.rejected_half_virtual.add((ost.desc.alloc_op, ost.merge_block))
                    self.never_virtual_vids.add(vid)

            for lidx, lb_ir in list(st.locals_.items()):
                if lb_ir.nullable is not None:
                    self.never_virtual_vids.add(lb_ir.nullable.vid)
                st.locals_.pop(lidx, None)
                st.slot_has_real.add(lidx)

            st.nullables.clear()
            st.slot_has_real.update(range(self._g.nlocalsplus))
            return st

        # Single predecessor: apply branch narrowing (e.g. `if p is not None:` on NullableEntry!)
        if len(live_preds) == 1:
            pred = live_preds[0]
            st = self.out_states[pred].clone()
            self._apply_branch_narrowing(pred, blk, st)
            # Also resolve trivial 1-pred Phis (if another pred was cut via ResumedCut!)
            if blk.phis and len(blk.preds) > 1:
                p_idx = blk.preds.index(pred)
                for phi in blk.phis:
                    inc = phi.incoming[p_idx]
                    if inc in st.aliases:
                        st.aliases[phi] = st.aliases[inc]
                    elif inc in st.nullables:
                        st.nullables[phi] = st.nullables[inc]
            return st

        # Check for cold `Resumed` spliced-call/ctor join BEFORE merging (handles 2+ pred joins too, e.g.
        # `phi(Const(None), virtual, Resumed)` for nullable inline properties!).
        if len(live_preds) >= 2 and blk.phis:
            cut_pred = self._try_resumed_join_cut(blk, live_preds)
            if cut_pred is not None:
                rem_preds = [p for p in live_preds if p is not cut_pred]
                if len(rem_preds) == 1:
                    hot_pred = rem_preds[0]
                    st = self.out_states[hot_pred].clone()
                    self._apply_branch_narrowing(hot_pred, blk, st)
                    h_idx = blk.preds.index(hot_pred)
                    for phi in blk.phis:
                        inc = phi.incoming[h_idx]
                        if inc in st.aliases:
                            st.aliases[phi] = st.aliases[inc]
                        elif inc in st.nullables:
                            st.nullables[phi] = st.nullables[inc]
                    return st
                return self._merge_predecessors(blk, rem_preds)

        return self._merge_predecessors(blk, live_preds)

    def _apply_branch_narrowing(self, pred: Block, succ: Block, st: VirtualState) -> None:
        """If `pred` ends in `Branch(cond, then, orelse)` testing `NullableEntry.is_none`, narrow `st` along `succ`."""

        term = pred.term
        if not isinstance(term, Branch):
            return
        cond_ent = st.folded_vals.get(term.cond)
        cond = cond_ent[0] if cond_ent is not None else term.cond
        # Handle `BoolNot(is_none)` too
        inverted = False
        if isinstance(cond, BoolNot):
            sub_ent = st.folded_vals.get(cond.args[0])
            cond = sub_ent[0] if sub_ent is not None else cond.args[0]
            inverted = True
        is_then = (succ is term.then)
        if succ is term.then and succ is term.orelse:
            return
        cond_is_true = (not is_then) if inverted else is_then

        # Narrow any `nullables` entry matching `cond`
        for val, entry in list(st.nullables.items()):
            if entry.is_none is cond:
                del st.nullables[val]
                if cond_is_true:
                    # `is_none == True` -> `val` is `Const(None)`
                    st.folded_vals[val] = (entry.none_val, entry.vid)
                else:
                    # `is_none == False` -> `val` is non-null `Virtual(entry.vid)`!
                    st.aliases[val] = entry.vid
                    self.folded_vids.add(entry.vid)

        for lidx, lb in list(st.locals_.items()):
            if lb.nullable is not None and lb.nullable.is_none is cond:
                entry = lb.nullable
                if cond_is_true:
                    del st.locals_[lidx]
                else:
                    st.locals_[lidx] = LocalBinding(vid=entry.vid, live_flag=None)

    def _merge_predecessors(
            self,
            blk: Block,
            live_preds: list[Block],
            *,
            skip_ir_phis: bool = False,
    ) -> VirtualState:
        """Merge abstract states from `live_preds` into a unified `VirtualState` at `blk`."""

        merged = VirtualState()
        pred_states = [self.out_states[p] for p in live_preds]

        # Union of slot_has_real across all preds
        for ps in pred_states:
            merged.slot_has_real.update(ps.slot_has_real)

        # 1. Merge tracked objects present in ALL live_preds
        common_vids = set(pred_states[0].objects.keys())
        for ps in pred_states[1:]:
            common_vids &= set(ps.objects.keys())

        for vid in sorted(common_vids):
            osts = [ps.objects[vid] for ps in pred_states]
            desc = osts[0].desc
            kinds = [o.kind for o in osts]

            if all(k == 'virtual' for k in kinds):
                # Virtual + Virtual: merge fields with SyntheticPhis!
                mfields = self._merge_virtual_fields(blk, vid, live_preds, osts)
                if mfields is not None:
                    merged.objects[vid] = ObjState(
                        vid=vid,
                        desc=desc,
                        kind='virtual',
                        fields=mfields,
                        live_refs=set().union(*(o.live_refs for o in osts)),
                    )
                else:
                    # Incompatible field sets -> materialize on all preds
                    self._step.materialize_on_preds(vid, live_preds, blk, merged)

            elif all(k == 'escaped' for k in kinds):
                # Escaped + Escaped: merge mat_val via Phi if different, preserve known fields if none clobbered
                mvals = [o.mat_val for o in osts]
                if all(mv is not None and mv is mvals[0] for mv in mvals):
                    mval = mvals[0]
                elif all(mv is not None for mv in mvals):
                    sp = self.add_synth_phi(
                        blk,
                        Rep.REF,
                        desc.cls,
                        [(p, mv) for p, mv in zip(live_preds, mvals) if mv is not None],
                        vid=vid,
                    )
                    mval = sp.placeholder
                else:
                    mval = None
                all_clean = all(not o.clobbered and o.fields is not None for o in osts)
                mfields = self._merge_virtual_fields(blk, vid, live_preds, osts) if all_clean else None
                merged.objects[vid] = ObjState(
                    vid=vid,
                    desc=desc,
                    kind='escaped',
                    fields=mfields,
                    mat_val=mval,
                    clobbered=(mfields is None),
                )

            elif all(k == 'half_virtual' for k in kinds):
                # Diamond after a `half_virtual` merge: preserve `merge_block` and `edge_states` ONLY when every
                # predecessor comes from the exact same `merge_block` and fields stay compatible!
                mblk_hv = osts[0].merge_block
                all_have_fields = all(not o.clobbered and o.fields is not None for o in osts)
                mfields = (
                    self._merge_virtual_fields(blk, vid, live_preds, osts)
                    if (
                        mblk_hv is not None and
                        all(o.merge_block is mblk_hv for o in osts) and
                        (desc.alloc_op, mblk_hv) not in self.no_half_virtual and
                        all_have_fields
                    )
                    else None
                )
                if mfields is not None:
                    merged.objects[vid] = ObjState(
                        vid=vid,
                        desc=desc,
                        kind='half_virtual',
                        fields=mfields,
                        merge_block=mblk_hv,
                        edge_states=osts[0].edge_states,
                        live_refs=set().union(*(o.live_refs for o in osts)),
                    )
                    self.folded_vids.add(vid)
                else:
                    for o in osts:
                        if o.merge_block is not None:
                            self.rejected_half_virtual.add((desc.alloc_op, o.merge_block))
                    self.never_virtual_vids.add(vid)

            elif any(k == 'half_virtual' for k in kinds):
                # Never nest `half_virtual` with `virtual` or `escaped`: reject the upstream `half_virtual` merge so
                # the next round materializes cleanly on its virtual edges before entering `blk`.
                for o in osts:
                    if o.kind == 'half_virtual' and o.merge_block is not None:
                        self.rejected_half_virtual.add((desc.alloc_op, o.merge_block))
                self.never_virtual_vids.add(vid)

            else:
                # Partial escape merge! Some preds are 'virtual' (hot) and some are 'escaped' (cold)!
                # If all escaped preds have non-clobbered known fields (e.g. `ListAppend`), form `half_virtual`
                # so read-only uses after `blk` need ZERO materialization on the hot virtual edges!
                allow_hv = (desc.alloc_op, blk) not in self.no_half_virtual
                all_have_fields = allow_hv and all(not o.clobbered and o.fields is not None for o in osts)
                mfields = self._merge_virtual_fields(blk, vid, live_preds, osts) if all_have_fields else None
                if mfields is not None:
                    edge_st: dict[
                        Block,
                        tuple[
                            ta.Literal['virtual', 'escaped'],
                            Value | None,
                            dict[FieldKey, FieldSlot] | None,
                        ],
                    ] = {}  # noqa: E501
                    for p, o in zip(live_preds, osts):
                        ek: ta.Literal['virtual', 'escaped'] = 'virtual' if o.kind == 'virtual' else 'escaped'
                        edge_st[p] = (ek, o.mat_val, o.fields)
                    merged.objects[vid] = ObjState(
                        vid=vid,
                        desc=desc,
                        kind='half_virtual',
                        fields=mfields,
                        merge_block=blk,
                        edge_states=edge_st,
                        live_refs=set().union(*(o.live_refs for o in osts if o.kind == 'virtual')),
                    )
                    self.folded_vids.add(vid)
                else:
                    # Escaped pred was clobbered (or `half_virtual` rejected) -> materialize on virtual edges!
                    self._step.materialize_on_preds(vid, live_preds, blk, merged)

        # 2. Merge SSA aliases common to all preds
        common_aliases = set(pred_states[0].aliases.keys())
        for ps in pred_states[1:]:
            common_aliases &= set(ps.aliases.keys())
        for val in common_aliases:
            vids = {ps.aliases[val] for ps in pred_states}
            if len(vids) == 1:
                vid = next(iter(vids))
                if vid in merged.objects:
                    merged.aliases[val] = vid

        # 3. Merge existing IR `Phi`s on `blk` (same virtual, compatible Virtual+Virtual, Virtual+None -> NullableEntry,
        # or edge materialization!)
        merged_vid_map: dict[tuple[VId, ...], VId] = {}
        if not skip_ir_phis:
            for phi in blk.phis:
                self._merge_ir_phi(blk, phi, live_preds, pred_states, merged, merged_vid_map)

        # 4. Merge frame locals (`locals_`) — enforce Local Merge Soundness Invariant:
        #    no virtual local may EVER silently vanish without materializing into its slot on its virtual pred(s)!
        all_locals: set[int] = set()
        for ps in pred_states:
            all_locals.update(ps.locals_.keys())

        def _merge_live_flags(target_vid: VId, cur_lbs: list[LocalBinding | None]) -> Value | None:
            flags = [lb.live_flag for lb in cur_lbs if lb is not None]
            if all(f is None for f in flags):
                return None

            if all(f is flags[0] for f in flags):
                return flags[0]

            flag_inc = [
                (p, f if f is not None else self._const_bool_val(True))
                for p, f in zip(live_preds, flags)
            ]
            return self.add_synth_phi(blk, Rep.BOOL, bool, flag_inc, vid=target_vid).placeholder

        for lidx in sorted(all_locals):
            lbs = [ps.locals_.get(lidx) for ps in pred_states]
            if all(lb is not None and lb.vid is not None for lb in lbs):
                vids_seq = tuple(check.not_none(lb.vid) for lb in lbs if lb is not None)
                vids_l = set(vids_seq)

                if len(vids_l) == 1:
                    vid = next(iter(vids_l))
                    ost = merged.objects.get(vid)
                    if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                        merged.locals_[lidx] = LocalBinding(vid=vid, live_flag=_merge_live_flags(vid, lbs))
                        continue

                elif vids_seq in merged_vid_map:
                    mv_vid = merged_vid_map[vids_seq]
                    mv_ost = merged.objects.get(mv_vid)
                    if mv_ost is not None and mv_ost.kind in ('virtual', 'half_virtual'):
                        merged.locals_[lidx] = LocalBinding(vid=mv_vid, live_flag=_merge_live_flags(mv_vid, lbs))
                        continue

                else:
                    # Try merging compatible different virtual objects bound to the same local across preds!
                    v_osts_l = [ps.objects.get(v) for ps, v in zip(pred_states, vids_seq)]
                    if (
                        all(
                            o is not None and o.kind == 'virtual' and o.fields is not None
                            for o in v_osts_l
                        ) and
                        all(
                            o.desc.merge_key() == v_osts_l[0].desc.merge_key()  # type: ignore[union-attr]
                            for o in v_osts_l[1:]
                        )
                    ):
                        mv_vid = self.alloc_vid(v_osts_l[0].desc, def_block=blk)  # type: ignore[union-attr]
                        mfields_l = self._merge_virtual_fields(
                            blk,
                            mv_vid,
                            live_preds,
                            ta.cast(list[ObjState], v_osts_l),
                        )
                        if mfields_l is not None:
                            merged.objects[mv_vid] = ObjState(
                                vid=mv_vid,
                                desc=v_osts_l[0].desc,  # type: ignore[union-attr]
                                kind='virtual',
                                fields=mfields_l,
                            )
                            merged_vid_map[vids_seq] = mv_vid
                            src_t = tuple(dict.fromkeys(vids_seq))
                            self.coupled_vids.append((mv_vid, src_t))
                            self.block_merge_couplings[blk].append((mv_vid, src_t))
                            self.folded_vids.add(mv_vid)
                            for sv in vids_l:
                                self.folded_vids.add(sv)
                            merged.locals_[lidx] = LocalBinding(vid=mv_vid, live_flag=_merge_live_flags(mv_vid, lbs))
                            continue

                # If `lidx` is dead from `blk` onward, leave unbound without forcing materialization!
                if self._local_dead_at_block(lidx, blk):
                    continue

                # Fallback: materialize any still-virtual pred's local on its incoming edge into `lidx`!
                for p, ps, lb in zip(live_preds, pred_states, lbs):
                    if lb is not None and lb.vid is not None:
                        post = ps.objects.get(lb.vid)
                        if post is not None and post.kind == 'virtual':
                            if lb.live_flag is not None:
                                self.never_virtual_vids.add(lb.vid)
                                continue
                            self._step.materialize_object(
                                lb.vid,
                                p,
                                None,
                                ps,
                                state=None,
                                into_locals=(lidx,),
                                is_edge_mat=True,
                                edge_target=blk,
                            )
                            ps.locals_.pop(lidx, None)
                            ps.slot_has_real.add(lidx)
                            merged.slot_has_real.add(lidx)
                        elif post is not None and post.kind == 'half_virtual':
                            if post.merge_block is not None:
                                self.rejected_half_virtual.add((post.desc.alloc_op, post.merge_block))
                            self.never_virtual_vids.add(lb.vid)

            elif any(lb is not None and lb.vid is not None for lb in lbs):
                # Local is virtual on some pred(s) (e.g. `b_hot`), materialized in slot on other(s) (`b_rare`!)
                virt_vids = {lb.vid for lb in lbs if lb is not None and lb.vid is not None}
                if len(virt_vids) == 1:
                    vid = check.not_none(next(iter(virt_vids)))
                    ost = merged.objects.get(vid)
                    if ost is not None and ost.kind == 'half_virtual':
                        # On `b_rare`, real slot already holds `p_mat`; on `b_hot`, local is virtual `vid`!
                        # Synthesize `live_flag` (`True` or pred's `live_flag` on virtual preds, `False` on
                        # materialized preds) so `_materialize_vr` only materializes on deopt when virtual!
                        flag_inc = [
                            (
                                p,
                                (
                                    lb.live_flag
                                    if lb.live_flag is not None else self._const_bool_val(True)
                                )
                                if (lb is not None and lb.vid == vid) else self._const_bool_val(False),
                            )
                            for p, lb in zip(live_preds, lbs)
                        ]
                        lphi = self.add_synth_phi(blk, Rep.BOOL, bool, flag_inc, vid=vid)
                        merged.locals_[lidx] = LocalBinding(vid=vid, live_flag=lphi.placeholder)
                        continue

                # If `lidx` is dead from `blk` onward (e.g. conditional `tm = tmps[a0]` unused after `if`),
                # leave unbound without forcing materialization on the taken arm!
                if self._local_dead_at_block(lidx, blk):
                    continue

                # Fallback: materialize every virtual pred's local on its incoming edge into `lidx`!
                for p, ps, lb in zip(live_preds, pred_states, lbs):
                    if lb is not None and lb.vid is not None:
                        post = ps.objects.get(lb.vid)
                        if post is not None and post.kind == 'virtual':
                            if lb.live_flag is not None:
                                self.never_virtual_vids.add(lb.vid)
                                continue
                            self._step.materialize_object(
                                lb.vid,
                                p,
                                None,
                                ps,
                                state=None,
                                into_locals=(lidx,),
                                is_edge_mat=True,
                                edge_target=blk,
                            )
                            ps.locals_.pop(lidx, None)
                            ps.slot_has_real.add(lidx)
                            merged.slot_has_real.add(lidx)
                        elif post is not None and post.kind == 'half_virtual':
                            if post.merge_block is not None:
                                self.rejected_half_virtual.add((post.desc.alloc_op, post.merge_block))
                            self.never_virtual_vids.add(lb.vid)

            elif all(lb is not None and lb.nullable is not None for lb in lbs):
                entries = {lb.nullable for lb in lbs if lb is not None}
                if len(entries) == 1:
                    merged.locals_[lidx] = LocalBinding(nullable=next(iter(entries)))
                else:
                    for lb in lbs:
                        if lb is not None and lb.nullable is not None:
                            self.never_virtual_vids.add(lb.nullable.vid)

            elif any(lb is not None and lb.nullable is not None for lb in lbs):
                for lb in lbs:
                    if lb is not None and lb.nullable is not None:
                        self.never_virtual_vids.add(lb.nullable.vid)

        return merged

    def _merge_virtual_fields(
            self,
            blk: Block,
            vid: VId,
            live_preds: list[Block],
            osts: list[ObjState],
    ) -> dict[FieldKey, FieldSlot] | None:
        """
        Merge fields across `osts` (same `vid` or compatible objects), emitting `SyntheticPhi`s where values differ.
        """

        first_fields = osts[0].fields
        if first_fields is None:
            return None
        layout_key = _fields_layout_key(osts[0].desc, first_fields)
        if not all(o.fields is not None and _fields_layout_key(o.desc, o.fields) == layout_key for o in osts[1:]):
            return None

        out: dict[FieldKey, FieldSlot] = {}
        iter_keys = (
            list(first_fields.keys())
            if isinstance(osts[0].desc, DictDesc) else
            sorted(first_fields.keys(), key=str)
        )
        for fk in iter_keys:
            slots = [o.fields[fk] for o in osts]  # type: ignore[index]
            if all(s.vid is not None and s.vid == slots[0].vid for s in slots):
                out[fk] = slots[0].clone()
                continue
            if any(s.vid is not None for s in slots):
                # Mixed nested-virtual and non-virtual -> cannot merge fields directly
                return None
            if all(s.val is slots[0].val for s in slots):
                out[fk] = slots[0].clone()
                continue
            vals = [s.val for s in slots]
            reps = [_field_val_rep(s) for s in slots]
            mrep = _merge_field_rep(reps, vals)
            sp = self.add_synth_phi(
                blk,
                mrep,
                slots[0].val.type if mrep is Rep.REF and all(s.val.type is slots[0].val.type for s in slots) else None,
                list(zip(live_preds, vals)),
                vid=vid,
            )
            out[fk] = FieldSlot(
                val=sp.placeholder,
                owned=(mrep is Rep.REF),
                meta=slots[0].meta,
            )
        return out

    def _merge_ir_phi(
            self,
            blk: Block,
            phi: Phi,
            live_preds: list[Block],
            pred_states: list[VirtualState],
            merged: VirtualState,
            merged_vid_map: dict[tuple[VId, ...], VId],
    ) -> None:
        """
        Classify an IR `Phi` on `blk` (same virtual, compatible different virtuals, `Virtual | Const(None)`,
        or force edge materialization).
        """

        pred_idx = {p: i for i, p in enumerate(blk.preds)}
        incs = [phi.incoming[pred_idx[p]] for p in live_preds]

        vids = [ps.aliases.get(inc) for ps, inc in zip(pred_states, incs)]
        if all(v is not None and v == vids[0] for v in vids):
            vid = check.not_none(vids[0])
            if vid in merged.objects:
                merged.aliases[phi] = vid
                if merged.objects[vid].kind in ('virtual', 'half_virtual'):
                    m_ost = merged.objects[vid]
                    any_owned_inc = any(
                        (po := ps.objects.get(vid)) is not None and inc_i in po.live_refs
                        for ps, inc_i in zip(pred_states, incs)
                    )
                    if any_owned_inc:
                        for inc_i in incs:
                            m_ost.live_refs.discard(inc_i)
                        m_ost.live_refs.add(phi)
                    self.block_dead_phis[blk].append((vid, blk, phi))
                elif merged.objects[vid].mat_val is not None:
                    # Escaped on all preds -> rewrite each incoming to its pred's mat_val
                    for p, ps, inc_i in zip(live_preds, pred_states, incs):
                        post = ps.objects.get(vid)
                        if post is not None and post.mat_val is not None:
                            self.block_phi_rewrites[blk].append(
                                (vid, phi, p, post.mat_val, isinstance(inc_i, Dup)),
                            )
            return

        # Compatible Virtual + Virtual merge (different VIds with identical `desc.merge_key()` & field keys)!
        if phi.rep is Rep.REF and all(v is not None for v in vids):
            vids_seq = tuple(check.not_none(v) for v in vids)
            if vids_seq in merged_vid_map:
                mv_vid = merged_vid_map[vids_seq]
                merged.aliases[phi] = mv_vid
                if any(
                    (po := ps.objects.get(sv)) is not None and inc_i in po.live_refs
                    for ps, sv, inc_i in zip(pred_states, vids_seq, incs)
                ):
                    merged.objects[mv_vid].live_refs.add(phi)
                self.block_dead_phis[blk].append((mv_vid, blk, phi))
                self.folded_vids.add(mv_vid)
                return
            v_osts_c = [ps.objects.get(v) for ps, v in zip(pred_states, vids_seq)]
            if (
                all(
                    o is not None and o.kind == 'virtual' and o.fields is not None
                    for o in v_osts_c
                ) and
                all(
                    o.desc.merge_key() == v_osts_c[0].desc.merge_key()  # type: ignore[union-attr]
                    for o in v_osts_c[1:]
                )
            ):
                mv_vid = self.alloc_vid(v_osts_c[0].desc, def_block=blk)  # type: ignore[union-attr]
                mfields_c = self._merge_virtual_fields(
                    blk,
                    mv_vid,
                    live_preds,
                    ta.cast(list[ObjState], v_osts_c),
                )
                if mfields_c is not None:
                    merged.objects[mv_vid] = ObjState(
                        vid=mv_vid,
                        desc=v_osts_c[0].desc,  # type: ignore[union-attr]
                        kind='virtual',
                        fields=mfields_c,
                        live_refs={phi},
                    )
                    merged.aliases[phi] = mv_vid
                    merged_vid_map[vids_seq] = mv_vid
                    src_t_p = tuple(dict.fromkeys(vids_seq))
                    self.coupled_vids.append((mv_vid, src_t_p))
                    self.block_merge_couplings[blk].append((mv_vid, src_t_p))
                    self.block_dead_phis[blk].append((mv_vid, blk, phi))
                    self.folded_vids.add(mv_vid)
                    for sv in set(vids_seq):
                        self.folded_vids.add(sv)
                    return

        # Check for Tagged Nullable Virtual Merge: `Virtual(vid)` on some pred(s) + `Const(None)` on remaining pred(s)!
        if phi.rep is Rep.REF and any(v is not None for v in vids):
            virt_indices = [i for i, v in enumerate(vids) if v is not None]
            none_indices = [i for i, v in enumerate(vids) if v is None and is_const_none(incs[i])]
            if len(virt_indices) + len(none_indices) == len(live_preds) and none_indices:
                # All virtual arms must agree on compatible ObjectDesc and same field keys
                v_osts = [pred_states[i].objects[vids[i]] for i in virt_indices]  # type: ignore[index]
                if (
                    all(o.kind == 'virtual' and o.fields is not None for o in v_osts) and
                    all(o.desc.merge_key() == v_osts[0].desc.merge_key() for o in v_osts[1:]) and
                    all(
                        o.fields is not None and
                        v_osts[0].fields is not None and
                        _fields_layout_key(o.desc, o.fields) == _fields_layout_key(v_osts[0].desc, v_osts[0].fields)
                        for o in v_osts[1:]
                    )
                ):
                    # Build dominating fields for the virtual object at `blk` (pad `None` arms with dummy constants
                    # whenever a field value from a virtual arm does not dominate `blk`!).
                    if len({o.vid for o in v_osts}) == 1:
                        nv_vid = v_osts[0].vid
                        nv_desc = v_osts[0].desc
                    else:
                        nv_vid = self.alloc_vid(v_osts[0].desc, def_block=blk)
                        nv_desc = v_osts[0].desc

                    fkeys = (
                        list(v_osts[0].fields.keys())  # type: ignore[union-attr]
                        if isinstance(nv_desc, DictDesc) else
                        sorted(v_osts[0].fields.keys(), key=str)  # type: ignore[union-attr]
                    )
                    nv_fields: dict[FieldKey, FieldSlot] = {}
                    ok_nv = True
                    for fk in fkeys:
                        v_slots = [o.fields[fk] for o in v_osts]  # type: ignore[index]
                        if any(s.vid is not None for s in v_slots):
                            ok_nv = False
                            break
                        if (
                            all(s.val is v_slots[0].val for s in v_slots) and
                            self._val_dominates(v_slots[0].val, blk)
                        ):
                            nv_fields[fk] = v_slots[0].clone()
                        else:
                            v_reps = [_field_val_rep(s) for s in v_slots]
                            v_vals = [s.val for s in v_slots]
                            mrep = _merge_field_rep(v_reps, v_vals)
                            dummy = self._dummy_val(mrep)
                            inc_pairs: list[tuple[Block, Value]] = []
                            vi_map = dict(zip(virt_indices, v_slots))
                            for pi, p in enumerate(live_preds):
                                if pi in vi_map:
                                    inc_pairs.append((p, vi_map[pi].val))
                                else:
                                    inc_pairs.append((p, dummy))
                            sp = self.add_synth_phi(
                                blk,
                                mrep,
                                v_slots[0].val.type if mrep is Rep.REF else None,
                                inc_pairs,
                                vid=nv_vid,
                            )
                            nv_fields[fk] = FieldSlot(
                                val=sp.placeholder,
                                owned=(mrep is Rep.REF),
                                meta=v_slots[0].meta,
                            )

                    if ok_nv:
                        is_none_inc = [
                            (p, self._const_bool_val(pi in none_indices))
                            for pi, p in enumerate(live_preds)
                        ]
                        is_none_phi = self.add_synth_phi(blk, Rep.BOOL, bool, is_none_inc, vid=nv_vid)
                        merged.objects[nv_vid] = ObjState(
                            vid=nv_vid,
                            desc=nv_desc,
                            kind='virtual',
                            fields=nv_fields,
                        )
                        entry = NullableEntry(
                            is_none=is_none_phi.placeholder,
                            vid=nv_vid,
                            none_val=Const(obj=None, rep=Rep.REF, type=type(None)),
                            merge_block=blk,
                        )
                        merged.nullables[phi] = entry
                        src_t_n = tuple(dict.fromkeys(o.vid for o in v_osts))
                        self.coupled_vids.append((nv_vid, src_t_n))
                        self.block_merge_couplings[blk].append((nv_vid, src_t_n))
                        self.block_dead_phis[blk].append((nv_vid, blk, phi))
                        self.folded_vids.add(nv_vid)
                        for o in v_osts:
                            self.folded_vids.add(o.vid)
                        return

        # Otherwise: any virtual arm feeding this IR `Phi` must materialize on its incoming edge (preserving locals)!
        for p, ps, inc, vid_m in zip(live_preds, pred_states, incs, vids):
            if vid_m is not None:
                ost = ps.objects.get(vid_m)
                if ost is not None and ost.kind == 'virtual':
                    p_locs = tuple(sorted(li for li, lb in ps.locals_.items() if lb.vid == vid_m))
                    mval = self._step.materialize_object(
                        vid_m,
                        p,
                        None,
                        ps,
                        state=None,
                        into_locals=p_locs,
                        is_edge_mat=True,
                        edge_target=blk,
                    )
                    for li in p_locs:
                        ps.locals_.pop(li, None)
                        ps.slot_has_real.add(li)
                        merged.slot_has_real.add(li)
                    self.block_phi_rewrites[blk].append(
                        (vid_m, phi, p, mval, bool(p_locs) and isinstance(inc, Dup)),
                    )
                elif ost is not None and ost.kind == 'escaped' and ost.mat_val is not None:
                    self.block_phi_rewrites[blk].append((vid_m, phi, p, ost.mat_val, isinstance(inc, Dup)))
            elif inc in ps.nullables:
                # Nullable feeding an un-narrowed Phi -> abort its virtual object
                self.never_virtual_vids.add(ps.nullables[inc].vid)

    def _try_resumed_join_cut(self, b_join: Block, live_preds: list[Block]) -> Block | None:
        """
        Detect a spliced-call/ctor merge (2 or more preds, e.g. `phi(virtual_val, Resumed)` or
        `phi(Const(None), virtual_val, Resumed)`) whose cold `p_cold` `Resumed` block can be redirected straight
        to `Leave`. Returns `p_cold` if cut, else `None`.
        """

        if len(b_join.preds) < 2 or len(live_preds) != len(b_join.preds):
            return None
        if not all(isinstance(p.term, Jump) and p.term.target is b_join for p in live_preds):
            return None

        # Find a Phi joining >=1 virtual arm (plus optional `Const(None)` / compatible virtual arms) with one `Resumed`
        for phi in b_join.phis:
            cold_cand: list[tuple[int, Block, Value]] = []
            virt_arms: list[tuple[int, Block, Value, VId]] = []
            other_non_none = False
            for idx, p in enumerate(b_join.preds):
                inc = phi.incoming[idx]
                pst = self.out_states[p]
                if isinstance(inc, Resumed) and p.ops and p.ops[0] is inc:
                    cold_cand.append((idx, p, inc))
                elif inc in pst.aliases:
                    vid_i = pst.aliases[inc]
                    ost_i = pst.objects.get(vid_i)
                    if ost_i is not None and ost_i.kind == 'virtual':
                        virt_arms.append((idx, p, inc, vid_i))
                    else:
                        other_non_none = True
                elif is_const_none(inc):
                    pass
                else:
                    other_non_none = True

            if len(cold_cand) != 1 or not virt_arms or other_non_none:
                continue

            cold_idx, cold_p, cold_v = cold_cand[0]
            hot_idx, _, hot_v, hot_vid = virt_arms[0]
            hot_vals_set = {hv for _, _, hv, _ in virt_arms}
            # Require no other Phi on `b_join` consumes any virtual hot value from `cold_p`
            if any(q.incoming[cold_idx] in hot_vals_set for q in b_join.phis):
                continue

            cut = self._plan_resumed_cut(hot_vid, b_join, hot_idx, cold_p, phi, hot_v, cold_v)
            if cut is not None:
                self.resumed_cuts[cold_p] = cut
                self._skipped_cold_blocks.add(cold_p)
                for _, _, _, v_i in virt_arms:
                    self.folded_vids.add(v_i)
                return cold_p

        return None

    def _plan_resumed_cut(
            self,
            vid: VId,
            b_join: Block,
            hot_idx: int,
            p_cold: Block,
            join_phi: Phi,
            hot_v: Value,
            cold_v: Value,
    ) -> ResumedCut | None:
        """Plan how to redirect cold `Resumed` block `p_cold` to `Leave` so `vid` stays 100% virtual."""

        pst_cold = self.out_states.get(p_cold)

        def _has_virt_ref(st_chk: FrameState, *, forbid_phi: bool = False) -> bool:
            for v in st_chk.values():
                if v is hot_v or (forbid_phi and v is join_phi):
                    return True
                if pst_cold is not None and v in pst_cold.aliases:
                    v_id = pst_cold.aliases[v]
                    v_ost = pst_cold.objects.get(v_id)
                    if v_ost is not None and v_ost.kind in ('virtual', 'half_virtual'):
                        return True
            return False

        # Mode 1 ('cut'): cut inside `p_cold` at `CheckBreaker` or `GuardType(cold_v)`.
        for k_c in range(1, len(p_cold.ops)):
            cop = p_cold.ops[k_c]
            if isinstance(cop, CheckBreaker) or (isinstance(cop, GuardType) and cop.args[0] is cold_v):
                if (
                    cop.state is not None and
                    not _has_virt_ref(cop.state) and
                    all(
                        isinstance(tail_op, (CheckBreaker, GuardNoFrameObject)) or
                        (isinstance(tail_op, GuardType) and tail_op.args[0] is cold_v)
                        for tail_op in p_cold.ops[k_c:]
                    )
                ):
                    return ResumedCut(
                        vid=vid,
                        mode='cut',
                        b_join=b_join,
                        hot_idx=hot_idx,
                        p_cold=p_cold,
                        join_phi=join_phi,
                        cut_idx=k_c,
                    )
                break
            if not (isinstance(cop, Close) or (isinstance(cop, Release) and not cop.observed)):
                break

        # Mode 2 ('join_leave' / 'join_leave_after_release'): `p_cold` has only `[Resumed, (Close|Release)*]`
        if all(
            isinstance(cop, Close) or (isinstance(cop, Release) and not cop.observed)
            for cop in p_cold.ops[1:]
        ):
            prefix: list[Op] = []
            gt: Op | None = None
            for op in b_join.ops:
                if (isinstance(op, LoadLocal) and op.state is None) or isinstance(op, (Const, Null)):
                    prefix.append(op)
                    continue
                if op.state is not None:
                    gt = op
                break
            if (
                gt is not None and
                gt.state is not None and
                gt.state.callee is None and
                not gt.state.pending and
                not _has_virt_ref(gt.state)
            ):
                join_defs: set[Value] = set(b_join.ops)
                prefix_set: set[Value] = set(prefix)
                if all(v not in join_defs or v in prefix_set for v in gt.state.values()):
                    return ResumedCut(
                        vid=vid,
                        mode='join_leave',
                        b_join=b_join,
                        hot_idx=hot_idx,
                        p_cold=p_cold,
                        join_phi=join_phi,
                        cut_idx=len(p_cold.ops),
                        leave_op=gt,
                        prefix_ops=tuple(prefix),
                    )

            # Mode 2b: `SwapLocal`/`StoreLocal` prefix + non-observed `Release` -> Leave
            p_st: list[Op] = []
            rel_op: Release | None = None
            for op in b_join.ops:
                if (
                    (isinstance(op, LoadLocal) and op.state is None) or
                    isinstance(op, (Const, Null, SwapLocal, StoreLocal, Close))
                ):
                    p_st.append(op)
                    continue
                if isinstance(op, Release) and not op.observed:
                    rel_op = op
                break
            if (
                rel_op is not None and
                rel_op.state is not None and
                rel_op.state.callee is None and
                not _has_virt_ref(rel_op.state, forbid_phi=True)
            ):
                join_defs2: set[Value] = set(b_join.ops)
                p_st_set: set[Value] = set(p_st)
                if (
                    all(v not in join_defs2 or v in p_st_set for op_s in p_st for v in op_s.operands()) and
                    all(v not in join_defs2 or v in p_st_set for v in (*rel_op.args, *rel_op.state.values()))
                ):
                    return ResumedCut(
                        vid=vid,
                        mode='join_leave_after_release',
                        b_join=b_join,
                        hot_idx=hot_idx,
                        p_cold=p_cold,
                        join_phi=join_phi,
                        cut_idx=len(p_cold.ops),
                        leave_op=rel_op,
                        prefix_ops=(*p_st, rel_op),
                    )

            # Mode 2c ('is_none_branch'): `b_join` is `[IsNone(join_phi)] + Branch(is_none, then=b_none, orelse=b_nn)`
            # where `b_none` has no Phis and `b_nn` starts with non-observed `Release(join_phi)` -> emit
            # `IsNone(cold_v); branch b_none b_cold_nn (Release cold_v; leave)` directly on `p_cold`!
            if (
                    len(b_join.ops) == 1 and
                    isinstance(b_join.ops[0], IsNone) and
                    b_join.ops[0].args[0] is join_phi and
                    isinstance(b_join.term, Branch) and
                    b_join.term.cond is b_join.ops[0] and
                    not b_join.term.then.phis and
                    b_join.term.orelse.ops and
                    isinstance(rel_nn := b_join.term.orelse.ops[0], Release) and
                    not rel_nn.observed and
                    rel_nn.args == [join_phi] and
                    rel_nn.state is not None and
                    rel_nn.state.callee is None and
                    not _has_virt_ref(rel_nn.state, forbid_phi=True)
            ):
                return ResumedCut(
                    vid=vid,
                    mode='is_none_branch',
                    b_join=b_join,
                    hot_idx=hot_idx,
                    p_cold=p_cold,
                    join_phi=join_phi,
                    cut_idx=len(p_cold.ops),
                    leave_op=rel_nn,
                    extra=(b_join.term.then, cold_v),
                )

        return None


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
            # Break the `_Analyzer <-> _PeaStepper` cycle so `Block`s release deterministically with GC disabled.
            del ana._step._a  # noqa: SLF001
            del ana._step  # noqa: SLF001

    return check.not_none(best_plan)
