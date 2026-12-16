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
from ....ir.graphs import ForIter
from ....ir.graphs import Graph
from ....ir.graphs import Jump
from ....ir.graphs import Leave
from ....ir.graphs import Raise
from ....ir.graphs import Return
from ....ir.graphs import Send
from ....ir.graphs import Yield
from ....ir.graphs import dominators
from ....ir.ops import BackEdge
from ....ir.ops import BoolNot
from ....ir.ops import BoolOf
from ....ir.ops import BoolToInt
from ....ir.ops import BoxBool
from ....ir.ops import BoxFloat
from ....ir.ops import BoxInt
from ....ir.ops import BuildTuple
from ....ir.ops import CallRecord
from ....ir.ops import CheckBreaker
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import ConstBool
from ....ir.ops import ConstFloat
from ....ir.ops import ConstInt
from ....ir.ops import Contains
from ....ir.ops import DictGet
from ....ir.ops import DictItem
from ....ir.ops import Dup
from ....ir.ops import FloatBinary
from ....ir.ops import FloatCompare
from ....ir.ops import Generic
from ....ir.ops import GuardCell
from ....ir.ops import GuardCFunction
from ....ir.ops import GuardClassVersion
from ....ir.ops import GuardFieldIs
from ....ir.ops import GuardFunction
from ....ir.ops import GuardGlobal
from ....ir.ops import GuardIs
from ....ir.ops import GuardNoDict
from ....ir.ops import GuardNoFrameObject
from ....ir.ops import GuardNonNull
from ....ir.ops import GuardTupleLen
from ....ir.ops import GuardType
from ....ir.ops import GuardUnshadowed
from ....ir.ops import IntBinary
from ....ir.ops import IntCompare
from ....ir.ops import IsInstance
from ....ir.ops import IsInstanceKnown
from ....ir.ops import IsNone
from ....ir.ops import IsSame
from ....ir.ops import Length
from ....ir.ops import LoadField
from ....ir.ops import LoadLocal
from ....ir.ops import LoadMember
from ....ir.ops import MaterializeLocal
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import Resumed
from ....ir.ops import StoreField
from ....ir.ops import StoreLocal
from ....ir.ops import StoreMember
from ....ir.ops import SwapLocal
from ....ir.ops import Truth
from ....ir.ops import TupleCompare
from ....ir.ops import TupleEqual
from ....ir.ops import TypeOf
from ....ir.ops import UnboxFloat
from ....ir.ops import UnboxInt
from ....ir.ops import UnboxIntIndex
from ....ir.ops import UnboxNumber
from ....ir.reps import Rep
from ....ir.states import CalleeFrame
from ....ir.states import FrameState
from ....ir.values import Phi
from ....ir.values import Value
from ...guards import is_non_clobbering
from ..common import LOCAL_TOUCH_GENERICS
from ..common import MEMBER_INT_BOUNDS
from ..common import VIRTUAL_OPS
from ..common import build_use_blocks
from ..common import compute_rpo
from ..common import extract_tuple_index
from ..common import find_natural_loops
from ..common import is_pending_safe_call
from ..common import make_local_dead_checker
from ..common import state_has_ctor_inst
from ..common import term_state_of
from ..common import val_guaranteed_nofin
from .effects import FoldOp
from .effects import LocalExitMat
from .effects import MatRequest
from .effects import PeaPlan
from .effects import ResumedCut
from .effects import SnapshotReq
from .effects import SyntheticPhi
from .model import AllocDesc
from .model import FieldKey
from .model import FieldSlot
from .model import LocalBinding
from .model import NullableEntry
from .model import ObjectDesc
from .model import ObjState
from .model import RecordDesc
from .model import TupleDesc
from .model import VId
from .model import VirtualState
from .model import make_desc
from .model import make_field_slot


##


_MAX_LOOP_ITERS: int = 5
_MAX_CANDIDATES: int = 128

_INIT_PURE_OPS: tuple[type[Op], ...] = (
    Const,
    ConstInt,
    ConstFloat,
    ConstBool,
    Null,
    BoxBool,
    BoxInt,
    BoxFloat,
    LoadLocal,
    GuardFunction,
    GuardCell,
    GuardGlobal,
    GuardClassVersion,
    GuardType,
    GuardNoDict,
    GuardNoFrameObject,
    GuardNonNull,
    GuardIs,
    GuardCFunction,
    GuardFieldIs,
    UnboxInt,
    UnboxIntIndex,
    UnboxFloat,
    UnboxNumber,
    BoolOf,
    BoolNot,
    BoolToInt,
    IntBinary,
    IntCompare,
    FloatBinary,
    FloatCompare,
    IsSame,
    IsNone,
    LoadMember,
    Dup, Close,
)

_SAFE_TUPLE2_KEY_TYPES: tuple[type, ...] = (
    str,
    int,
    bytes,
    bool,
    type(None),
)


def _make_placeholder(rep: Rep, typ: type | None = None) -> Value:
    """Create a unique lightweight synthetic SSA placeholder value (never added to `graph` until commit)."""

    return Value(rep=rep, type=typ)


def _is_const_none(v: Value) -> bool:
    return isinstance(v, Const) and v.obj is None


def _cls_always_truthy(cls: type) -> bool:
    return (
        '__bool__' not in cls.__dict__ and
        '__len__' not in cls.__dict__ and
        all(
            '__bool__' not in b.__dict__ and
            '__len__' not in b.__dict__
            for b in cls.__mro__
            if b is not object
        )
    )


def _field_val_rep(slot: FieldSlot) -> Rep:
    if slot.vid is not None:
        return Rep.REF
    return slot.val.rep or Rep.REF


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


class _Analyzer:
    """Forward RPO abstract interpreter producing a pure `PeaPlan`."""

    def __init__(self, graph: Graph) -> None:
        self._g = graph
        self._order = compute_rpo(graph)
        self._rpo_idx: dict[Block, int] = {b: i for i, b in enumerate(self._order)}
        self._idom = dominators(self._order)
        self._loops_raw = find_natural_loops(self._order, self._idom)
        self._use_blocks = build_use_blocks(self._order)

        # Map each value to its defining block (for dominance checks) and collect unmodified parameter loads
        self._def_block: dict[Value, Block] = {}
        written_locals: set[int] = set()
        for b in self._order:
            for phi in b.phis:
                self._def_block[phi] = b
            for op in b.ops:
                self._def_block[op] = b
                if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)):
                    written_locals.add(op.index)
        self._unmod_param_vals: set[Value] = {
            op
            for b in self._order
            for op in b.ops
            if isinstance(op, LoadLocal)
            and 0 <= op.index < graph.argcount
            and op.index not in written_locals
        }
        # Track unmodified parameters proven (by a dominating `GuardType`) to be frozen slotted dataclasses:
        # fields loaded from them are guaranteed kept alive by the caller for the entire call (rc >= 2 -> nofin)!
        self._frozen_unmod_params: dict[Value, Block] = {}
        # Track values backed by a frame local (`StoreLocal`/`SwapLocal`) so inner-loop / write-once locals
        # don't need redundant `Dup`/`Close` captures (preserving loop-invariant `ArrayBuf` hoisting!).
        local_writes: dict[int, list[tuple[Block, Op]]] = {}
        self._local_backed_vals: dict[Value, tuple[int, Block, Op]] = {}
        for b in self._order:
            for op in b.ops:
                if (
                    isinstance(op, GuardType) and
                    op.args and
                    op.args[0] in self._unmod_param_vals and
                    op.cls is not None and
                    op.cls.__dictoffset__ == 0 and
                    getattr(getattr(op.cls, '__dataclass_params__', None), 'frozen', False) and
                    op.args[0] not in self._frozen_unmod_params
                ):
                    self._frozen_unmod_params[op.args[0]] = b
                if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)):
                    local_writes.setdefault(op.index, []).append((b, op))
                    if (
                        isinstance(op, (StoreLocal, SwapLocal)) and
                        op.args and
                        op.args[0] not in self._local_backed_vals
                    ):
                        self._local_backed_vals[op.args[0]] = (op.index, b, op)
        self._local_writes: dict[int, list[tuple[Block, Op]]] = local_writes
        self._local_write_blocks: dict[int, set[Block]] = {
            li: {wb for wb, _ in ws}
            for li, ws in local_writes.items()
        }
        self._local_write_counts: dict[int, int] = {li: len(ws) for li, ws in local_writes.items()}
        self._vid_borrowed_locals: dict[VId, list[tuple[int, Block, Op, Block, Op]]] = {}

        # Locals touched by LOCAL_TOUCH_GENERICS anywhere cannot be virtualized in `locals_`
        self._has_local_touch_generic = any(
            isinstance(op, Generic) and op.instr.opinfo.name in LOCAL_TOUCH_GENERICS
            for b in self._order
            for op in b.ops
        )
        # Locals referenced by `e.local` in any FrameState cannot be skipped cleanly unless handled;
        # we check deadness via bytecode liveness lazily per local index.
        self._dead_checkers: dict[int, ta.Callable[[FrameState], bool]] = {}

        # Blocks strictly dominating every normal return (hot spine — framed calls here avoid pending flush)
        self._hot_dom: set[Block] = self._compute_hot_dom()

        # Precompute natural loop metadata
        self._loop_meta: dict[Block, _LoopMeta] = {}
        for hdr, body in self._loops_raw.items():
            entry_preds = [p for p in hdr.preds if p in self._rpo_idx and p not in body]
            back_preds = [p for p in hdr.preds if p in body]
            if entry_preds and back_preds:
                self._loop_meta[hdr] = _LoopMeta(
                    header=hdr,
                    body=body,
                    entry_preds=entry_preds,
                    back_preds=back_preds,
                )

        self._next_vid: int = 0
        self._alloc_to_vid: dict[Op, VId] = {}
        self._descs: dict[VId, ObjectDesc] = {}

        # Per-block exit state and recorded effects (replaced cleanly when a loop body re-iterates!)
        self._in_states: dict[Block, VirtualState] = {}
        self._out_states: dict[Block, VirtualState] = {}
        self._block_folds: dict[Block, list[FoldOp]] = {}
        self._block_mats: dict[Block, list[MatRequest]] = {}
        self._block_snaps: dict[Block, list[SnapshotReq]] = {}
        self._block_phis: dict[Block, list[SyntheticPhi]] = {}
        self._block_exit_mats: dict[Block, list[LocalExitMat]] = {}
        self._block_captures: dict[Block, list[tuple[VId, Block, Op, Value, Value]]] = {}
        self._block_releases: dict[Block, list[tuple[VId, Block, Op | None, Value, bool]]] = {}
        self._block_arg_rewrites: dict[Block, list[tuple[VId | None, Op, int, Value]]] = {}
        self._block_term_rewrites: dict[Block, list[tuple[VId | None, Block, Value, bool | None]]] = {}
        self._block_phi_rewrites: dict[Block, list[tuple[VId, Phi, Block, Value, bool]]] = {}
        self._block_dead_phis: dict[Block, list[tuple[VId, Block, Phi]]] = {}

        # Global bookkeeping across blocks
        self._placeholders: dict[Value, SyntheticPhi | MatRequest] = {}
        self._resumed_cuts: dict[Block, ResumedCut] = {}  # keyed by p_cold
        self._skipped_cold_blocks: set[Block] = set()
        self._resumed_blocks: set[Block] = set()
        self._vid_at_resumed: set[tuple[Block, VId]] = set()
        self._vid_mutated_blocks: dict[VId, set[Block]] = {}  # vid -> blocks where StoreField/StoreMember mutated it
        self._unwrapped_boxes: dict[VId, list[tuple[Block, Op]]] = {}

        # Benefit tracking: vids that gained at least one fold or avoided allocation on >=1 path
        self._folded_vids: set[VId] = set()
        self._escaped_at_def_only: dict[VId, bool] = {}
        self._never_virtual_vids: set[VId] = set()
        # Non-nofin captured fields per vid (only allowed when every normal return path from alloc_block passes
        # through an explicit `release_dtors` site for `vid`!)
        self._vid_dtor_caps: dict[VId, list[Value]] = {}
        self._vid_dtor_rel_blocks: dict[VId, set[Block]] = {}
        # Coupled synthetic vids: `(derived_vid, src_vids)` — if any `src_vid` aborts, `derived_vid` must abort too!
        self._coupled_vids: list[tuple[VId, tuple[VId, ...]]] = []
        # Map block -> set of natural-loop headers containing that block (for loop-invariant framed call check)
        self._block_loops: dict[Block, set[Block]] = {b: set() for b in self._order}
        for hdr, body in self._loops_raw.items():
            for b in body:
                if b in self._block_loops:
                    self._block_loops[b].add(hdr)

        # Pre-check which candidates exist (fast bail-out if 0 candidates!)
        self._has_candidates = any(
            make_desc(b, op) is not None
            for b in self._order
            for op in b.ops
        )
        for b in self._order:
            self._reset_block(b)

    def _doms(self, a: Block, b: Block) -> bool:
        at: Block | None = b
        while at is not None:
            if at is a:
                return True
            at = self._idom.get(at)
        return False

    def _val_dominates(self, v: Value, blk: Block) -> bool:
        db = self._def_block.get(v)
        if db is None:
            return True
        return self._doms(db, blk)

    def _compute_hot_dom(self) -> set[Block]:
        """Blocks that dominate all normal `Return` blocks (the unconditional hot path)."""

        ret_blks = [b for b in self._order if isinstance(b.term, Return)]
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

    def _local_dead_at(self, local_idx: int, state: FrameState) -> bool:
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
          `self._local_dead_at(local_idx, st) == True` (and at least one such state or `Return` is reached).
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
                    if not self._local_dead_at(local_idx, op.state):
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
                if not self._local_dead_at(local_idx, tstate):
                    return False
            if isinstance(term, (Yield, Send)):
                return False
            for s in term.successors():
                if s not in seen:
                    seen.add(s)
                    work.append(s)
        return True

    def _local_intact_between(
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
        w_blks = self._local_write_blocks.get(local_idx, set())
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

    def _alloc_vid(self, desc: ObjectDesc, op: Op | None = None) -> VId:
        if op is not None and op in self._alloc_to_vid:
            vid = self._alloc_to_vid[op]
            self._descs[vid] = desc
            return vid
        vid = self._next_vid
        self._next_vid += 1
        self._descs[vid] = desc
        if op is not None:
            self._alloc_to_vid[op] = vid
        return vid

    def _reset_block(self, blk: Block) -> None:
        self._block_folds[blk] = []
        self._block_mats[blk] = []
        self._block_snaps[blk] = []
        self._block_phis[blk] = []
        self._block_exit_mats[blk] = []
        self._block_captures[blk] = []
        self._block_releases[blk] = []
        self._block_arg_rewrites[blk] = []
        self._block_term_rewrites[blk] = []
        self._block_phi_rewrites[blk] = []
        self._block_dead_phis[blk] = []

    def _add_synth_phi(
            self,
            blk: Block,
            rep: Rep,
            typ: type | None,
            incoming: list[tuple[Block, Value]],
            *,
            vid: VId | None = None,
            is_loop_phi: bool = False,
    ) -> SyntheticPhi:
        ph = _make_placeholder(rep, typ)
        self._def_block[ph] = blk
        sp = SyntheticPhi(
            block=blk,
            rep=rep,
            type=typ,
            incoming=incoming,
            placeholder=ph,
            vid=vid,
            is_loop_phi=is_loop_phi,
        )
        self._block_phis[blk].append(sp)
        self._placeholders[ph] = sp
        return sp

    ##
    # Top-level RPO driver with loop-header fixpoint

    def run(self) -> PeaPlan:
        plan = PeaPlan()
        if not self._has_candidates:
            return plan

        # Analyze in RPO, delegating natural loops to `_analyze_loop`.
        idx = 0
        n = len(self._order)
        visited_in_loop: set[Block] = set()
        while idx < n:
            blk = self._order[idx]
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
                    self._analyze_block(blk, in_st)

        return self._finalize_plan()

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
                len(self._block_mats.get(ep, ())),
                len(self._block_phis.get(ep, ())),
                self._out_states[ep].clone() if ep in self._out_states else None,
            )
            for ep in lm.entry_preds
        }

        for iteration in range(_MAX_LOOP_ITERS):
            # Restore entry_preds to clean pre-loop snapshot
            for ep, (nm, np_, ost_ep) in entry_snap.items():
                if ep in self._block_mats:
                    del self._block_mats[ep][nm:]
                if ep in self._block_phis:
                    del self._block_phis[ep][np_:]
                if ost_ep is not None:
                    self._out_states[ep] = ost_ep.clone()

            # Clear effects on all blocks in loop body for this pass
            for b in sorted_body:
                self._reset_block(b)
                self._out_states.pop(b, None)
                self._in_states.pop(b, None)
                self._skipped_cold_blocks.discard(b)
                self._resumed_cuts.pop(b, None)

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
                    self._analyze_block(hdr, hdr_st)
                elif b in inner_headers:
                    self._analyze_loop(self._loop_meta[b])
                    visited_inner.update(self._loop_meta[b].body)
                else:
                    in_st = self._build_block_entry_state(b)
                    if in_st is not None:
                        self._analyze_block(b, in_st)

            # Inspect back-edge exit states to verify speculation & wire back-edge Phi inputs
            need_rerun = False
            live_backs = [be for be in lm.back_preds if be in self._out_states]
            if not live_backs:
                break

            # 1. Check virtual objects carried from entry
            for vid, field_phi_map in hdr_field_phis.items():
                if vid in lm.forced_escape_vids:
                    continue
                ok_all = True
                for be in live_backs:
                    bst = self._out_states[be]
                    bost = bst.objects.get(vid)
                    if bost is None or bost.kind != 'virtual' or bost.fields is None:
                        ok_all = False
                        break
                    if set(bost.fields.keys()) != set(field_phi_map.keys()):
                        ok_all = False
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
                        bslot = self._out_states[be].objects[vid].fields[fk]  # type: ignore[index]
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
                candidate_locals.update(self._out_states[be].locals_.keys())

            for lidx in sorted(candidate_locals):
                if lidx in lm.forced_escape_locals or self._has_local_touch_generic:
                    continue
                if lidx in hdr_local_phis:
                    syn_vid, l_field_phis = hdr_local_phis[lidx]
                    syn_desc = self._descs[syn_vid]
                    ok_l = True
                    for be in live_backs:
                        blb = self._out_states[be].locals_.get(lidx)
                        if blb is None or blb.vid is None:
                            ok_l = False
                            break
                        bost = self._out_states[be].objects.get(blb.vid)
                        if (
                            bost is None or
                            bost.kind != 'virtual' or
                            bost.fields is None or
                            bost.desc.merge_key() != syn_desc.merge_key() or
                            set(bost.fields.keys()) != set(l_field_phis.keys())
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
                            bvid = self._out_states[be].locals_[lidx].vid
                            bvid = check.not_none(bvid)
                            bslot = self._out_states[be].objects[bvid].fields[fk]  # type: ignore[index]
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
                    be_descs: list[tuple[ObjectDesc, set[FieldKey]]] = []
                    all_be_virt = True
                    for be in live_backs:
                        blb = self._out_states[be].locals_.get(lidx)
                        if blb is None or blb.vid is None:
                            all_be_virt = False
                            break
                        bost = self._out_states[be].objects.get(blb.vid)
                        if bost is None or bost.kind != 'virtual' or bost.fields is None:
                            all_be_virt = False
                            break
                        be_descs.append((bost.desc, set(bost.fields.keys())))
                    if not all_be_virt or not be_descs:
                        continue
                    first_mk, first_keys = be_descs[0][0].merge_key(), be_descs[0][1]
                    if not all(d.merge_key() == first_mk and ks == first_keys for d, ks in be_descs[1:]):
                        continue
                    # Check entry preds: either all have a compatible virtual in `lidx`, or all have `lidx` unset
                    entry_states = [self._out_states[ep] for ep in lm.entry_preds if ep in self._out_states]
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
                        set(eost.fields.keys()) == first_keys
                        for es in entry_states
                    )
                    # Skip if all entry preds AND all back-edges already hold the EXACT SAME vid (handled by Step 1!)
                    entry_vids_set = {
                        es.locals_[lidx].vid
                        for es in entry_states
                        if lidx in es.locals_ and es.locals_[lidx].vid is not None
                    }
                    be_vids_set = {
                        self._out_states[be].locals_[lidx].vid
                        for be in live_backs
                    }
                    if len(entry_vids_set) == 1 and be_vids_set == entry_vids_set:
                        continue
                    if entry_all_unset or entry_all_compat:
                        syn_vid = self._alloc_vid(be_descs[0][0])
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
                                bvid_s = check.not_none(self._out_states[be].locals_[lidx].vid)
                                bf = check.not_none(self._out_states[be].objects[bvid_s].fields)
                                all_s.append(bf[fk])
                            mrep = _merge_field_rep([_field_val_rep(s) for s in all_s], [s.val for s in all_s])
                            lm.refined_reps.setdefault(('local', lidx, fk), mrep)
                        need_rerun = True

            # 2b. Loop-Header Local Soundness Invariant:
            # Every virtual/nullable local live into `hdr` that was NOT in `hdr_local_phis` AND NOT just promoted
            # into `lm.rebound_locals` MUST still hold the exact same binding on EVERY live back-edge!
            hdr_in_st = self._in_states[hdr]
            for lidx, lb_hdr in hdr_in_st.locals_.items():
                if lidx in hdr_local_phis or lidx in lm.rebound_locals or lidx in lm.forced_escape_locals:
                    continue
                if lb_hdr.vid is not None:
                    if not all(
                        (blb := self._out_states[be].locals_.get(lidx)) is not None and
                        blb.vid == lb_hdr.vid
                        for be in live_backs
                    ):
                        lm.forced_escape_locals.add(lidx)
                        need_rerun = True
                elif lb_hdr.nullable is not None:
                    if not all(
                        (blb := self._out_states[be].locals_.get(lidx)) is not None and
                        blb.nullable == lb_hdr.nullable
                        for be in live_backs
                    ):
                        self._never_virtual_vids.add(lb_hdr.nullable.vid)
                        lm.forced_escape_locals.add(lidx)
                        need_rerun = True

            # 3. Verify & wire loop-header IR `Phi`s (`hdr_phi_phis`, `hdr_opt_phis`, and shared `rebound_phis`)
            pred_idx_h = {p: i for i, p in enumerate(hdr.preds)}
            # 3a. Standalone rebound IR Phis (not sharing a syn_vid with a rebound local)
            for phi, (syn_vid_p, p_field_phis) in hdr_phi_phis.items():
                if phi in lm.forced_escape_phis:
                    continue
                syn_desc_p = self._descs[syn_vid_p]
                ok_p = True
                for be in live_backs:
                    inc_be = phi.incoming[pred_idx_h[be]]
                    bvid_p = self._out_states[be].aliases.get(inc_be)
                    if bvid_p is None:
                        ok_p = False
                        break
                    bost_p = self._out_states[be].objects.get(bvid_p)
                    if (
                        bost_p is None or
                        bost_p.kind != 'virtual' or
                        bost_p.fields is None or
                        bost_p.desc.merge_key() != syn_desc_p.merge_key() or
                        set(bost_p.fields.keys()) != set(p_field_phis.keys())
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
                        bvid_p = check.not_none(self._out_states[be].aliases.get(inc_be))
                        bslot_p = self._out_states[be].objects[bvid_p].fields[fk]  # type: ignore[index]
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
                    (bvid_x := self._out_states[be].aliases.get(phi.incoming[pred_idx_h[be]])) is not None and
                    (blb_x := self._out_states[be].locals_.get(owner_lidx)) is not None and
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
                    be_vids_phi.append(self._out_states[be].aliases.get(inc_be))
                # Case 1: Loop-invariant (every back-edge passes `entry_vid` or `phi` itself)
                if all(bv == entry_vid for bv in be_vids_phi):
                    self._block_dead_phis[hdr].append((entry_vid, hdr, phi))
                    continue
                # Case 2: All back-edges pass compatible virtual objects!
                entry_ost_p = self._in_states[hdr].objects.get(entry_vid)
                if (
                    entry_ost_p is not None and entry_ost_p.fields is not None and
                    all(bv is not None for bv in be_vids_phi) and
                    all(
                        (bo := self._out_states[be].objects.get(check.not_none(bv))) is not None and
                        bo.kind == 'virtual' and
                        bo.fields is not None and
                        bo.desc.merge_key() == entry_ost_p.desc.merge_key() and
                        set(bo.fields.keys()) == set(entry_ost_p.fields.keys())
                        for be, bv in zip(live_backs, be_vids_phi)
                    )
                ):
                    # Check if a rebound local already has the EXACT same back-edge vids -> share its `syn_vid`!
                    shared_sv: tuple[VId, ObjectDesc] | None = None
                    for li_r, (sv_r, desc_r) in lm.rebound_locals.items():
                        if (
                            desc_r.merge_key() == entry_ost_p.desc.merge_key() and
                            all(
                                (blb_r := self._out_states[be].locals_.get(li_r)) is not None and
                                blb_r.vid == bv
                                for be, bv in zip(live_backs, be_vids_phi)
                            )
                        ):
                            shared_sv = (sv_r, desc_r)
                            break
                    if shared_sv is not None:
                        lm.rebound_phis[phi] = (shared_sv[0], shared_sv[1], True)
                    else:
                        syn_vid_new = self._alloc_vid(entry_ost_p.desc)
                        lm.rebound_phis[phi] = (syn_vid_new, entry_ost_p.desc, False)
                        for fk in entry_ost_p.fields:
                            all_sp = [entry_ost_p.fields[fk]] + [
                                check.not_none(self._out_states[be].objects[check.not_none(bv)].fields)[fk]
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
                        pst_be = self._out_states[be]
                        bvid_f = pst_be.aliases.get(inc_be)
                        if bvid_f is not None:
                            bost_f = pst_be.objects.get(bvid_f)
                            if bost_f is not None and bost_f.kind == 'virtual':
                                p_locs_f = tuple(sorted(li for li, lb in pst_be.locals_.items() if lb.vid == bvid_f))
                                mv_f = self._materialize_object(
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
                                self._block_phi_rewrites[hdr].append(
                                    (bvid_f, phi, be, mv_f, bool(p_locs_f) and isinstance(inc_be, Dup)),
                                )
                            elif bost_f is not None and bost_f.kind == 'escaped' and bost_f.mat_val is not None:
                                self._block_phi_rewrites[hdr].append(
                                    (bvid_f, phi, be, bost_f.mat_val, isinstance(inc_be, Dup)),
                                )

            if not need_rerun:
                break

            # On final fallback iteration, force-escape all remaining loop-entry virtuals so we converge cleanly.
            if iteration == _MAX_LOOP_ITERS - 2:
                lm.forced_escape_vids.update(hdr_field_phis.keys())
                lm.forced_escape_locals.update(hdr_local_phis.keys())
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
        live_entries = [ep for ep in lm.entry_preds if ep in self._out_states]
        if not live_entries:
            return None, {}, {}, {}, {}, {}

        # Merge entry predecessors into `base` (skipping IR Phis on `hdr` — handled below with back-edge awareness!)
        base = self._merge_predecessors(hdr, live_entries, skip_ir_phis=True)
        hdr_field_phis: dict[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot]]] = {}
        hdr_local_phis: dict[int, tuple[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot | None]]]] = {}
        hdr_live_phis: dict[int, SyntheticPhi] = {}
        hdr_phi_phis: dict[Phi, tuple[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot]]]] = {}
        hdr_opt_phis: dict[Phi, VId] = {}

        # Materialize any forced-escape objects on entry_preds before entering `hdr` (preserving bound frame locals!)
        for vid in list(lm.forced_escape_vids):
            ost = base.objects.get(vid)
            if ost is not None and ost.kind == 'virtual':
                bound_locs = tuple(sorted(li for li, lb in base.locals_.items() if lb.vid == vid))
                self._materialize_on_preds(vid, live_entries, hdr, base, into_locals=bound_locs)
                for li in bound_locs:
                    base.locals_.pop(li, None)
                    base.slot_has_real.add(li)

        for lidx in list(lm.forced_escape_locals):
            lb = base.locals_.get(lidx)
            if lb is not None and lb.vid is not None:
                vid_l = lb.vid
                bound_locs_l = tuple(sorted(li for li, lb2 in base.locals_.items() if lb2.vid == vid_l))
                self._materialize_on_preds(vid_l, live_entries, hdr, base, into_locals=bound_locs_l)
                for li in bound_locs_l:
                    base.locals_.pop(li, None)
                    base.slot_has_real.add(li)

        # Materialize entry incoming values of any `forced_escape_phis`
        pred_idx_h = {p: i for i, p in enumerate(hdr.preds)}
        for phi in list(lm.forced_escape_phis):
            for ep in live_entries:
                inc_ep = phi.incoming[pred_idx_h[ep]]
                pst_ep = self._out_states[ep]
                evid_f = pst_ep.aliases.get(inc_ep)
                if evid_f is not None:
                    eost_f = pst_ep.objects.get(evid_f)
                    if eost_f is not None and eost_f.kind == 'virtual':
                        bound_locs_f = tuple(sorted(li for li, lb in pst_ep.locals_.items() if lb.vid == evid_f))
                        mv_f = self._materialize_object(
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
                        self._block_phi_rewrites[hdr].append(
                            (evid_f, phi, ep, mv_f, bool(bound_locs_f) and isinstance(inc_ep, Dup)),
                        )
                    elif eost_f is not None and eost_f.kind == 'escaped' and eost_f.mat_val is not None:
                        self._block_phi_rewrites[hdr].append(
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
                        ep_lb = self._out_states[ep].locals_.get(lidx)
                        ep_val = (
                            self._out_states[ep].objects[ep_lb.vid].fields[fk].val  # type: ignore[index]
                            if (ep_lb is not None and ep_lb.vid is not None) else init_slot.val
                        )
                        inc.append((ep, ep_val))
                    else:
                        inc.append((ep, self._dummy_val(rep)))
                sp = self._add_synth_phi(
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
                lphi = self._add_synth_phi(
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
                    self._block_dead_phis[hdr].append((syn_vid_p, hdr, phi))
                    continue
                fkeys_p = sorted(
                    (fk for (tag, pid, fk) in lm.refined_reps if tag == 'phi' and pid == id(phi)),
                    key=str,
                )
                e_inc0 = phi.incoming[pred_idx_h[live_entries[0]]]
                evid0 = self._out_states[live_entries[0]].aliases.get(e_inc0)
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
                                    self._out_states[ep].objects[
                                        check.not_none(self._out_states[ep].aliases.get(phi.incoming[pred_idx_h[ep]]))
                                    ].fields,
                                )[fk].val,
                            )
                            for ep in live_entries
                        ]
                        sp_p = self._add_synth_phi(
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
                    )
                    base.aliases[phi] = syn_vid_p
                    self._block_dead_phis[hdr].append((syn_vid_p, hdr, phi))
                    hdr_phi_phis[phi] = (syn_vid_p, p_phis)
                continue

            # Unclassified IR Phi: if all entry preds supply the same virtual vid, optimistically alias to it
            entry_vids_phi = [self._out_states[ep].aliases.get(phi.incoming[pred_idx_h[ep]]) for ep in live_entries]
            if all(v is not None and v == entry_vids_phi[0] for v in entry_vids_phi):
                evid_o = check.not_none(entry_vids_phi[0])
                eost_o = base.objects.get(evid_o)
                if eost_o is not None and eost_o.kind == 'virtual':
                    base.aliases[phi] = evid_o
                    hdr_opt_phis[phi] = evid_o
                elif eost_o is not None and eost_o.kind == 'escaped' and eost_o.mat_val is not None:
                    for ep in live_entries:
                        ep_ost = self._out_states[ep].objects.get(evid_o)
                        if ep_ost is not None and ep_ost.mat_val is not None:
                            inc_o = phi.incoming[pred_idx_h[ep]]
                            self._block_phi_rewrites[hdr].append(
                                (evid_o, phi, ep, ep_ost.mat_val, isinstance(inc_o, Dup)),
                            )
            elif any(v is not None for v in entry_vids_phi):
                # Mixed virtual/non-virtual on entry -> force materialize entry arms
                for ep, v in zip(live_entries, entry_vids_phi):
                    if v is not None:
                        pst_ep = self._out_states[ep]
                        eost_ep = pst_ep.objects.get(v)
                        inc_e = phi.incoming[pred_idx_h[ep]]
                        if eost_ep is not None and eost_ep.kind == 'virtual':
                            bound_locs_e = tuple(sorted(li for li, lb in pst_ep.locals_.items() if lb.vid == v))
                            mv_e = self._materialize_object(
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
                            self._block_phi_rewrites[hdr].append(
                                (v, phi, ep, mv_e, bool(bound_locs_e) and isinstance(inc_e, Dup)),
                            )
                        elif eost_ep is not None and eost_ep.kind == 'escaped' and eost_ep.mat_val is not None:
                            self._block_phi_rewrites[hdr].append(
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
                sp = self._add_synth_phi(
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
            if f_phis:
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

        live_preds = [p for p in blk.preds if p in self._out_states and p not in self._skipped_cold_blocks]
        if not live_preds:
            return None

        # Single predecessor: apply branch narrowing (e.g. `if p is not None:` on NullableEntry!)
        if len(live_preds) == 1:
            pred = live_preds[0]
            st = self._out_states[pred].clone()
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
                    st = self._out_states[hot_pred].clone()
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
                    self._folded_vids.add(entry.vid)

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
        pred_states = [self._out_states[p] for p in live_preds]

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
                    merged.objects[vid] = ObjState(vid=vid, desc=desc, kind='virtual', fields=mfields)
                else:
                    # Incompatible field sets -> materialize on all preds
                    self._materialize_on_preds(vid, live_preds, blk, merged)

            elif all(k == 'escaped' for k in kinds):
                # Escaped + Escaped: merge mat_val via Phi if different, preserve known fields if none clobbered
                mvals = [o.mat_val for o in osts]
                if all(mv is not None and mv is mvals[0] for mv in mvals):
                    mval = mvals[0]
                elif all(mv is not None for mv in mvals):
                    sp = self._add_synth_phi(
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

            else:
                # Partial escape merge! Some preds are 'virtual' (hot) and some are 'escaped' (cold)!
                # If all escaped preds have non-clobbered known fields (e.g. `ListAppend`), form `half_virtual`
                # so read-only uses after `blk` need ZERO materialization on the hot virtual edges!
                all_have_fields = all(not o.clobbered and o.fields is not None for o in osts)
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
                    )
                    self._folded_vids.add(vid)
                else:
                    # Escaped pred was clobbered -> materialize on virtual edges and merge as escaped
                    # Preserve any frame locals bound to `vid` on the virtual pred(s)!
                    bound_m: set[int] = set()
                    for ps_m in pred_states:
                        for li_m, lb_m in ps_m.locals_.items():
                            if lb_m.vid == vid:
                                bound_m.add(li_m)
                    bound_t = tuple(sorted(bound_m))
                    self._materialize_on_preds(vid, live_preds, blk, merged, into_locals=bound_t)
                    for li_m in bound_t:
                        merged.slot_has_real.add(li_m)
                        for ps_m in pred_states:
                            if li_m in ps_m.locals_ and ps_m.locals_[li_m].vid == vid:
                                ps_m.locals_.pop(li_m, None)
                                ps_m.slot_has_real.add(li_m)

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

        for lidx in sorted(all_locals):
            lbs = [ps.locals_.get(lidx) for ps in pred_states]
            if all(lb is not None and lb.vid is not None for lb in lbs):
                vids_seq = tuple(check.not_none(lb.vid) for lb in lbs if lb is not None)
                vids_l = set(vids_seq)

                if len(vids_l) == 1:
                    vid = next(iter(vids_l))
                    ost = merged.objects.get(vid)
                    if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                        merged.locals_[lidx] = LocalBinding(vid=vid)
                        continue

                elif vids_seq in merged_vid_map:
                    mv_vid = merged_vid_map[vids_seq]
                    mv_ost = merged.objects.get(mv_vid)
                    if mv_ost is not None and mv_ost.kind in ('virtual', 'half_virtual'):
                        merged.locals_[lidx] = LocalBinding(vid=mv_vid)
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
                        mv_vid = self._alloc_vid(v_osts_l[0].desc)  # type: ignore[union-attr]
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
                            self._coupled_vids.append((mv_vid, tuple(dict.fromkeys(vids_seq))))
                            self._folded_vids.add(mv_vid)
                            for sv in vids_l:
                                self._folded_vids.add(sv)
                            merged.locals_[lidx] = LocalBinding(vid=mv_vid)
                            continue

                # If `lidx` is dead from `blk` onward, leave unbound without forcing materialization!
                if self._local_dead_at_block(lidx, blk):
                    continue

                # Fallback: materialize any still-virtual pred's local on its incoming edge into `lidx`!
                for p, ps, lb in zip(live_preds, pred_states, lbs):
                    if lb is not None and lb.vid is not None:
                        post = ps.objects.get(lb.vid)
                        if post is not None and post.kind == 'virtual':
                            self._materialize_object(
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
                            self._never_virtual_vids.add(lb.vid)

            elif any(lb is not None and lb.vid is not None for lb in lbs):
                # Local is virtual on some pred(s) (e.g. `b_hot`), materialized in slot on other(s) (`b_rare`!)
                virt_vids = {lb.vid for lb in lbs if lb is not None and lb.vid is not None}
                if len(virt_vids) == 1:
                    vid = check.not_none(next(iter(virt_vids)))
                    ost = merged.objects.get(vid)
                    if ost is not None and ost.kind == 'half_virtual':
                        # On `b_rare`, real slot already holds `p_mat`; on `b_hot`, local is virtual `vid`!
                        # Synthesize `live_flag` (`True` on virtual preds, `False` on materialized preds) so
                        # `_materialize_vr` only materializes on deopt when coming from `b_hot`!
                        flag_inc = [
                            (p, self._const_bool_val(lb is not None and lb.vid == vid))
                            for p, lb in zip(live_preds, lbs)
                        ]
                        lphi = self._add_synth_phi(blk, Rep.BOOL, bool, flag_inc, vid=vid)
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
                            self._materialize_object(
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
                            self._never_virtual_vids.add(lb.vid)

            elif all(lb is not None and lb.nullable is not None for lb in lbs):
                entries = {lb.nullable for lb in lbs if lb is not None}
                if len(entries) == 1:
                    merged.locals_[lidx] = LocalBinding(nullable=next(iter(entries)))
                else:
                    for lb in lbs:
                        if lb is not None and lb.nullable is not None:
                            self._never_virtual_vids.add(lb.nullable.vid)

            elif any(lb is not None and lb.nullable is not None for lb in lbs):
                for lb in lbs:
                    if lb is not None and lb.nullable is not None:
                        self._never_virtual_vids.add(lb.nullable.vid)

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
        key_set = set(first_fields.keys())
        if not all(o.fields is not None and set(o.fields.keys()) == key_set for o in osts[1:]):
            return None

        out: dict[FieldKey, FieldSlot] = {}
        for fk in sorted(key_set, key=str):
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
            sp = self._add_synth_phi(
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
                    self._block_dead_phis[blk].append((vid, blk, phi))
                elif merged.objects[vid].mat_val is not None:
                    # Escaped on all preds -> rewrite each incoming to its pred's mat_val
                    for p, ps, inc_i in zip(live_preds, pred_states, incs):
                        post = ps.objects.get(vid)
                        if post is not None and post.mat_val is not None:
                            self._block_phi_rewrites[blk].append(
                                (vid, phi, p, post.mat_val, isinstance(inc_i, Dup)),
                            )
            return

        # Compatible Virtual + Virtual merge (different VIds with identical `desc.merge_key()` & field keys)!
        if phi.rep is Rep.REF and all(v is not None for v in vids):
            vids_seq = tuple(check.not_none(v) for v in vids)
            if vids_seq in merged_vid_map:
                mv_vid = merged_vid_map[vids_seq]
                merged.aliases[phi] = mv_vid
                self._block_dead_phis[blk].append((mv_vid, blk, phi))
                self._folded_vids.add(mv_vid)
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
                mv_vid = self._alloc_vid(v_osts_c[0].desc)  # type: ignore[union-attr]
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
                    )
                    merged.aliases[phi] = mv_vid
                    merged_vid_map[vids_seq] = mv_vid
                    self._coupled_vids.append((mv_vid, tuple(dict.fromkeys(vids_seq))))
                    self._block_dead_phis[blk].append((mv_vid, blk, phi))
                    self._folded_vids.add(mv_vid)
                    for sv in set(vids_seq):
                        self._folded_vids.add(sv)
                    return

        # Check for Tagged Nullable Virtual Merge: `Virtual(vid)` on some pred(s) + `Const(None)` on remaining pred(s)!
        if phi.rep is Rep.REF and any(v is not None for v in vids):
            virt_indices = [i for i, v in enumerate(vids) if v is not None]
            none_indices = [i for i, v in enumerate(vids) if v is None and _is_const_none(incs[i])]
            if len(virt_indices) + len(none_indices) == len(live_preds) and none_indices:
                # All virtual arms must agree on compatible ObjectDesc and same field keys
                v_osts = [pred_states[i].objects[vids[i]] for i in virt_indices]  # type: ignore[index]
                if (
                    all(o.kind == 'virtual' and o.fields is not None for o in v_osts) and
                    all(o.desc.merge_key() == v_osts[0].desc.merge_key() for o in v_osts[1:]) and
                    all(
                        o.fields is not None and
                        v_osts[0].fields is not None and
                        set(o.fields.keys()) == set(v_osts[0].fields.keys())
                        for o in v_osts[1:]
                    )
                ):
                    # Build dominating fields for the virtual object at `blk` (pad `None` arms with dummy constants
                    # whenever a field value from a virtual arm does not dominate `blk`!).
                    if len({o.vid for o in v_osts}) == 1:
                        nv_vid = v_osts[0].vid
                        nv_desc = v_osts[0].desc
                    else:
                        nv_vid = self._alloc_vid(v_osts[0].desc)
                        nv_desc = v_osts[0].desc

                    fkeys = sorted(v_osts[0].fields.keys(), key=str)  # type: ignore[union-attr]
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
                            sp = self._add_synth_phi(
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
                        is_none_phi = self._add_synth_phi(blk, Rep.BOOL, bool, is_none_inc, vid=nv_vid)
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
                        self._coupled_vids.append((nv_vid, tuple(dict.fromkeys(o.vid for o in v_osts))))
                        self._block_dead_phis[blk].append((nv_vid, blk, phi))
                        self._folded_vids.add(nv_vid)
                        for o in v_osts:
                            self._folded_vids.add(o.vid)
                        return

        # Otherwise: any virtual arm feeding this IR `Phi` must materialize on its incoming edge (preserving locals)!
        for p, ps, inc, vid_m in zip(live_preds, pred_states, incs, vids):
            if vid_m is not None:
                ost = ps.objects.get(vid_m)
                if ost is not None and ost.kind == 'virtual':
                    p_locs = tuple(sorted(li for li, lb in ps.locals_.items() if lb.vid == vid_m))
                    mval = self._materialize_object(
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
                    self._block_phi_rewrites[blk].append(
                        (vid_m, phi, p, mval, bool(p_locs) and isinstance(inc, Dup)),
                    )
                elif ost is not None and ost.kind == 'escaped' and ost.mat_val is not None:
                    self._block_phi_rewrites[blk].append((vid_m, phi, p, ost.mat_val, isinstance(inc, Dup)))
            elif inc in ps.nullables:
                # Nullable feeding an un-narrowed Phi -> abort its virtual object
                self._never_virtual_vids.add(ps.nullables[inc].vid)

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
                pst = self._out_states[p]
                if isinstance(inc, Resumed) and p.ops and p.ops[0] is inc:
                    cold_cand.append((idx, p, inc))
                elif inc in pst.aliases:
                    vid_i = pst.aliases[inc]
                    ost_i = pst.objects.get(vid_i)
                    if ost_i is not None and ost_i.kind == 'virtual':
                        virt_arms.append((idx, p, inc, vid_i))
                    else:
                        other_non_none = True
                elif _is_const_none(inc):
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
                self._resumed_cuts[cold_p] = cut
                self._skipped_cold_blocks.add(cold_p)
                for _, _, _, v_i in virt_arms:
                    self._folded_vids.add(v_i)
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

        pst_cold = self._out_states.get(p_cold)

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

    ##
    # Intra-block transfer function

    def _analyze_block(self, blk: Block, st: VirtualState) -> None:
        self._in_states[blk] = st.clone()

        for op in blk.ops:
            self._step_op(blk, op, st)

        self._step_term(blk, st)
        self._out_states[blk] = st

    def _val_is_nofin_or_param(
            self,
            v: Value,
            st: VirtualState,
            _seen: set[Value] | None = None,
    ) -> bool:
        """
        True iff releasing a reference to `v` inside this frame can NEVER trigger a Python `__del__` / weakref callback:
        - scalars (`INT`/`FLOAT`/`BOOL`), `Const`/`Null`/`BoxBool`, unmodified parameters (caller keeps alive!),
        - `val_guaranteed_nofin(v)` (known no-finalizer, no-weakref class),
        - folded REF reads whose underlying field value satisfies this property,
        - `SyntheticPhi` placeholders whose incoming values all satisfy this property.
        """

        if v.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL):
            return True
        if isinstance(v, (Const, Null, BoxBool)) or v in self._unmod_param_vals:
            return True
        if val_guaranteed_nofin(v):
            return True
        seen = _seen if _seen is not None else set()
        if v in seen:
            return True
        seen.add(v)
        if v in st.read_origin:
            return self._val_is_nofin_or_param(st.read_origin[v], st, seen)
        if isinstance(v, Dup):
            return self._val_is_nofin_or_param(v.args[0], st, seen)
        if isinstance(v, LoadField) and v.args and v.args[0] in self._frozen_unmod_params:
            gblk = self._frozen_unmod_params[v.args[0]]
            vblk = self._def_block.get(v)
            if vblk is not None and self._doms(gblk, vblk):
                return True
        if isinstance(v, Phi) and v.incoming:
            return all(self._val_is_nofin_or_param(inc_v, st, seen) for inc_v in v.incoming)
        ph_o = self._placeholders.get(v)
        if isinstance(ph_o, SyntheticPhi) and ph_o.incoming:
            return all(self._val_is_nofin_or_param(inc_v, st, seen) for _, inc_v in ph_o.incoming)
        return False

    def _capture_ref_slot(
            self,
            vid: VId,
            blk: Block,
            op: Op,
            raw_val: Value,
            st: VirtualState,
            *,
            stolen: bool = False,
            meta: ta.Any = None,
    ) -> FieldSlot | None:
        """
        Build a `FieldSlot` for storing `raw_val` into virtual object `vid` at `op`.
        Returns `None` if `raw_val` is a locally-created potentially-finalizable ref whose `__del__` ordering
        could change under virtualization.
        """

        slot = make_field_slot(raw_val, st.aliases, stolen_from_alloc=stolen, meta=meta)
        if slot.boxed_from is not None:
            self._unwrapped_boxes.setdefault(vid, []).append((blk, slot.boxed_from))
            return slot
        if slot.vid is not None:
            if stolen:
                # If nested `slot.vid` ends up aborted while outer `vid` stays active, deleting outer `op`
                # leaves `raw_val` with 1 stolen ref that `commit.py` must close via `_owned_captures`!
                self._block_captures[blk].append((vid, blk, op, raw_val, raw_val))
            return slot
        v = slot.val
        if v.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL):
            return slot
        if isinstance(v, (Const, Null, BoxBool)) or v in self._unmod_param_vals:
            return slot
        # Check if `v` is backed by a frame local (`StoreLocal`/`SwapLocal`) that is never overwritten between `sop_b`
        # and `op` (and verified in `_finalize_plan` not to be overwritten while `vid` remains virtual!).
        if not stolen and not self._has_local_touch_generic and v in self._local_backed_vals:
            lidx_b, sblk_b, sop_b = self._local_backed_vals[v]
            if self._doms(sblk_b, blk) and (sblk_b is not blk or sblk_b.ops.index(sop_b) < blk.ops.index(op)):
                if self._local_write_counts.get(lidx_b, 0) == 1 and not self._block_loops.get(sblk_b):
                    self._vid_borrowed_locals.setdefault(vid, []).append((lidx_b, sblk_b, sop_b, blk, op))
                    return slot
                if self._local_intact_between(lidx_b, sblk_b, sop_b, blk, op):
                    blk_lps = self._block_loops.get(blk, set())
                    sblk_lps = self._block_loops.get(sblk_b, set())
                    if any(
                        self._local_write_blocks.get(lidx_b, set()).isdisjoint(self._loops_raw[lh])
                        for lh in blk_lps - sblk_lps
                    ):
                        self._vid_borrowed_locals.setdefault(vid, []).append((lidx_b, sblk_b, sop_b, blk, op))
                        return slot
        # Locally-created heap REF: if not guaranteed no-finalizer/param, allow ONLY for single-block non-escaping
        # objects whose death `Release(vid)`/`Close(vid)` will release the captured ref at the exact original site!
        is_dtor = not self._val_is_nofin_or_param(v, st)
        if stolen:
            # Original deleted op stole 1 owned ref from `v` -> register `v` directly (zero extra Dup!)
            self._block_captures[blk].append((vid, blk, op, v, v))
            slot.owned = True
            if is_dtor:
                self._vid_dtor_caps.setdefault(vid, []).append(v)
            return slot
        # Borrowed ref that might be Closed/Released while `vid` lives -> emit Dup capture at `op`!
        cap_ph = _make_placeholder(Rep.REF, v.type)
        self._def_block[cap_ph] = blk
        self._block_captures[blk].append((vid, blk, op, v, cap_ph))
        if is_dtor:
            self._vid_dtor_caps.setdefault(vid, []).append(cap_ph)
        return FieldSlot(val=cap_ph, owned=True, meta=meta)

    def _step_op(self, blk: Block, op: Op, st: VirtualState) -> None:
        # 0. `Resumed` marks a cold resume block after an interpreter fallback of a spliced call: record which
        #    pre-existing virtual objects are live here.
        if isinstance(op, Resumed):
            self._resumed_blocks.add(blk)
            for vid_r, ost_r in st.objects.items():
                if ost_r.kind in ('virtual', 'half_virtual'):
                    self._vid_at_resumed.add((blk, vid_r))

        # 1. Allocation sites
        desc = make_desc(blk, op)
        if desc is not None and self._next_vid < _MAX_CANDIDATES:
            vid = self._alloc_vid(desc, op)
            if vid not in self._never_virtual_vids:
                fields: dict[FieldKey, FieldSlot] = {}
                capture_ok = True
                if isinstance(desc, RecordDesc):
                    for k, a in enumerate(op.args[2:]):
                        slot = self._capture_ref_slot(vid, blk, op, a, st, stolen=False)
                        if slot is None:
                            capture_ok = False
                            break
                        fields[('r', k)] = slot
                elif isinstance(desc, TupleDesc):
                    bt_op = check.isinstance(op, BuildTuple)
                    for k, (a, own) in enumerate(zip(bt_op.args, bt_op.owned)):
                        slot = self._capture_ref_slot(vid, blk, op, a, st, stolen=own)
                        if slot is None:
                            capture_ok = False
                            break
                        fields[('t', k)] = slot

                if capture_ok:
                    st.objects[vid] = ObjState(
                        vid=vid,
                        desc=desc,
                        kind='virtual',
                        fields=fields,
                        init_rewind_clean=(isinstance(desc, AllocDesc) and op.state is not None),
                    )
                    st.aliases[op] = vid
                    self._escaped_at_def_only.setdefault(vid, False)
                    # Patch `op.state` if any OTHER virtual object is live in `op.state`
                    self._record_state_snapshot(blk, op, st, exclude_vid=vid)
                    return
                self._never_virtual_vids.add(vid)

        # 2. Direct unbox folding on scalar `LoadField`s (`UnboxInt(lf)` -> raw scalar!)
        if isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber, BoolOf)) and op.args[0] in st.unboxed_loads:
            raw, u_vid = st.unboxed_loads[op.args[0]]
            if (
                (isinstance(op, UnboxInt) and raw.rep is Rep.INT) or
                (isinstance(op, (UnboxFloat, UnboxNumber)) and raw.rep is Rep.FLOAT) or
                (isinstance(op, BoolOf) and raw.rep is Rep.BOOL)
            ):
                self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=u_vid, val=raw))
                st.folded_vals[op] = (raw, u_vid)
                return

        # 3. `Dup` alias propagation
        if isinstance(op, Dup):
            src = op.args[0]
            if src in st.aliases:
                vid = st.aliases[src]
                ost = st.objects.get(vid)
                if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                    st.aliases[op] = vid
                    self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                    self._folded_vids.add(vid)
                    return
            elif src in st.nullables:
                st.nullables[op] = st.nullables[src]
                self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=st.nullables[src].vid))
                return

        # 4. `Close` / `Release` of virtual or nullable values (or dead scalar-unboxed LoadField!)
        if isinstance(op, Close):
            arg = op.args[0]
            if arg in st.null_markers:
                self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=st.null_markers[arg]))
                return
            if arg in st.aliases:
                vid = st.aliases[arg]
                ost = st.objects.get(vid)
                if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                    dtor_caps = self._vid_dtor_caps.get(vid)
                    if (
                        dtor_caps and
                        ost.kind == 'virtual' and
                        self._doms(ost.desc.alloc_block, blk) and
                        self._block_loops.get(blk, set()) == self._block_loops.get(ost.desc.alloc_block, set()) and
                        blk not in self._vid_dtor_rel_blocks.get(vid, ())
                    ):
                        self._vid_dtor_rel_blocks.setdefault(vid, set()).add(blk)
                        self._block_folds[blk].append(
                            FoldOp(block=blk, op=op, kind='release_dtors', vid=vid, extra=list(dtor_caps)),
                        )
                    else:
                        self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                    self._folded_vids.add(vid)
                    return
            if arg in st.nullables:
                self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=st.nullables[arg].vid))
                return

        if isinstance(op, Release) and not op.observed:
            strip: set[Value] = set()
            strip_vids: dict[Value, VId] = {}
            for a in op.args:
                if a in st.null_markers:
                    nm_vid = st.null_markers[a]
                    strip.add(a)
                    strip_vids[a] = nm_vid
                elif a in st.aliases:
                    vid = st.aliases[a]
                    ost = st.objects.get(vid)
                    if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                        strip.add(a)
                        strip_vids[a] = vid
                        self._folded_vids.add(vid)
                elif a in st.nullables:
                    nvid = st.nullables[a].vid
                    strip.add(a)
                    strip_vids[a] = nvid
                    self._folded_vids.add(nvid)
            if strip:
                # If the primary arg `op.args[0]` belongs to a virtual object (NOT a null marker!) with non-nofin
                # captured fields AND `pvid` is no longer live in `op.state`, emit `Release` for those fields right
                # at this original `Release` site to preserve exact `__del__` ordering!
                if op.args and op.args[0] in strip_vids and op.args[0] not in st.null_markers:
                    pvid = strip_vids[op.args[0]]
                    post = st.objects.get(pvid)
                    dtor_caps = self._vid_dtor_caps.get(pvid)
                    still_live_in_state = (
                        op.state is not None and
                        any(st.aliases.get(sv) == pvid for sv in op.state.values())
                    )
                    if (
                        dtor_caps and
                        post is not None and
                        post.kind == 'virtual' and
                        not still_live_in_state and
                        self._doms(post.desc.alloc_block, blk) and
                        self._block_loops.get(blk, set()) == self._block_loops.get(post.desc.alloc_block, set()) and
                        blk not in self._vid_dtor_rel_blocks.get(pvid, ())
                    ):
                        self._vid_dtor_rel_blocks.setdefault(pvid, set()).add(blk)
                        self._record_state_snapshot(blk, op, st, exclude_vid=pvid)
                        self._block_folds[blk].append(
                            FoldOp(
                                block=blk,
                                op=op,
                                kind='release_dtors',
                                vid=pvid,
                                strip_args=strip,
                                strip_arg_vids=strip_vids,
                                extra=list(dtor_caps),
                            ),
                        )
                        return
                self._record_state_snapshot(blk, op, st)
                self._block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='strip_release', strip_args=strip, strip_arg_vids=strip_vids),
                )
                return

        # 5. Frame local reads & writes (`LoadLocal`, `StoreLocal`, `SwapLocal`, `MaterializeLocal`)
        if isinstance(op, LoadLocal) and op.state is None and not self._has_local_touch_generic:
            lb = st.locals_.get(op.index)
            if lb is not None:
                if lb.vid is not None:
                    ost = st.objects.get(lb.vid)
                    if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                        st.aliases[op] = lb.vid
                        self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=lb.vid))
                        self._folded_vids.add(lb.vid)
                        return
                elif lb.nullable is not None:
                    st.nullables[op] = lb.nullable
                    self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=lb.nullable.vid))
                    return

        if isinstance(op, (StoreLocal, SwapLocal)):
            idx = op.index
            val = op.args[0]
            if not self._has_local_touch_generic:
                # Case A: storing a virtual object into a fresh (non-real-holding) local
                if val in st.aliases:
                    vid = st.aliases[val]
                    ost = st.objects.get(vid)
                    if ost is not None and ost.kind == 'virtual':
                        if idx not in st.slot_has_real:
                            # If `SwapLocal` previously held another virtual object `old_vid`, alias `op` to `old_vid`
                            # so the subsequent `Close(op)`/`Release(op)` strips cleanly!
                            prev_lb = st.locals_.get(idx)
                            if isinstance(op, SwapLocal) and prev_lb is not None and prev_lb.vid is not None:
                                st.aliases[op] = prev_lb.vid
                            elif isinstance(op, SwapLocal):
                                # Slot was guaranteed NULL (fresh local) -> `SwapLocal` returned NULL
                                st.null_markers[op] = vid  # strip Close/Release of NULL swap cleanly
                            st.locals_[idx] = LocalBinding(vid=vid, store_op=op)
                            self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                            self._folded_vids.add(vid)
                            return
                # Case B: storing a `NullableEntry` into a fresh local
                elif val in st.nullables and idx not in st.slot_has_real:
                    entry = st.nullables[val]
                    # Emit `StoreLocal idx Const(None)` so deopt when `is_none == True` (`live == False`) finds
                    # `None` already in `localsplus[idx]` instead of an uninitialized NULL slot!
                    st.locals_[idx] = LocalBinding(nullable=entry, store_op=op)
                    if isinstance(op, SwapLocal):
                        st.nullables[op] = entry
                    self._block_folds[blk].append(
                        FoldOp(block=blk, op=op, kind='store_none', vid=entry.vid, val=entry.none_val, extra=idx),
                    )
                    return

            # Non-virtual store (or local already holds a real object) -> clear virtual binding of `idx`
            if val in st.aliases:
                vid = st.aliases[val]
                ost = st.objects.get(vid)
                if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                    self._escape_at_op(vid, blk, op, st)
                    ost = st.objects.get(vid)
                if ost is not None and ost.kind == 'escaped' and ost.mat_val is not None:
                    self._block_arg_rewrites[blk].append((vid, op, 0, ost.mat_val))
            elif val in st.nullables:
                self._never_virtual_vids.add(st.nullables[val].vid)
            st.locals_.pop(idx, None)
            st.slot_has_real.add(idx)
            self._record_state_snapshot(blk, op, st)
            return

        if isinstance(op, MaterializeLocal):
            st.locals_.pop(op.index, None)
            st.slot_has_real.add(op.index)
            self._record_state_snapshot(blk, op, st)
            return

        # 6. Guards, type/identity/truth/length folds on virtual or nullable values
        if self._try_fold_query_or_guard(blk, op, st):
            return

        # 7. Field & element reads (`LoadField`, `LoadMember`, `TupleItem`, `LoadTupleItem`, `Item`)
        if self._try_fold_read(blk, op, st):
            return

        # 8. Field & member writes (`StoreField`, `StoreMember`)
        if self._try_fold_write(blk, op, st):
            return

        # 9. Specialized 2-tuple consumers (`TupleEqual`, `TupleCompare`, `DictGet`, `DictItem`, `Contains`)
        if self._try_fold_tuple2_consumer(blk, op, st):
            return

        # 10. All remaining ops:
        # First check if any operand escapes a virtual/half_virtual/nullable object, or references an already-escaped
        # or folded value that must be rewritten to its materialized/folded SSA value!
        for ai, a in enumerate(op.args):
            if a in st.aliases:
                vid = st.aliases[a]
                ost = st.objects.get(vid)
                if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                    self._escape_at_op(vid, blk, op, st)
                    ost = st.objects.get(vid)
                if ost is not None and ost.kind == 'escaped' and ost.mat_val is not None:
                    self._block_arg_rewrites[blk].append((vid, op, ai, ost.mat_val))
            elif a in st.nullables:
                self._never_virtual_vids.add(st.nullables[a].vid)
            elif a in st.folded_vals:
                fv, fvid = st.folded_vals[a]
                self._block_arg_rewrites[blk].append((fvid, op, ai, fv))

        # Update `init_rewind_clean` for any active `AllocDesc`
        is_clean_init_op = (
            isinstance(op, _INIT_PURE_OPS) and
            (
                op.rep is not Rep.REF or
                isinstance(op, (Const, Null, BoxBool, BoxInt, BoxFloat, Dup)) or
                (isinstance(op, LoadLocal) and op.state is None)
            )
        )
        if not is_clean_init_op:
            for ost in st.objects.values():
                if ost.init_rewind_clean:
                    ost.init_rewind_clean = False

        # Check clobbering effect on escaped objects' known fields and pending virtual locals!
        # (`Resumed`, `BackEdge`, `CheckBreaker`, `CallRecord(pure=True)`, and quiet `Release` never run Python;
        # non-observed non-quiet `Release` flushes `state.pending` & checks `frame_obj` on its slow path so virtual
        # locals stay safe in `state.pending`, though escaped heap objects may be mutated by a finalizer.)
        is_pure_safe = (
            is_non_clobbering(op) or
            isinstance(op, (Resumed, BackEdge, CheckBreaker)) or
            (isinstance(op, CallRecord) and op.pure) or
            (isinstance(op, Release) and not op.observed and op.quiet)
        )
        if not is_pure_safe:
            # Escaped mutable objects may be mutated by arbitrary calls / non-quiet finalizers
            for ost in st.objects.values():
                if ost.kind == 'escaped' and not isinstance(ost.desc, TupleDesc):
                    ost.clobbered = True
                    ost.fields = None

            # Pending virtual locals across side-effecting ops:
            # Non-observed `Release` always flushes `state.pending` on its slow path; other ops are allowed when
            # `is_pending_safe_call` classifies them as `'fl'` (anywhere) or `'framed'` (cold block).
            is_non_obs_rel = isinstance(op, Release) and not op.observed
            if not is_non_obs_rel and st.locals_:
                ps_fl = is_pending_safe_call(op, allow_framed=False)
                if ps_fl is None:
                    # Check `'framed'` safety per virtual local: never flush an outer loop-invariant object inside an
                    # inner loop body on every iteration (would turn 1 alloc into N allocs!).
                    can_framed_here = (
                        blk not in self._hot_dom and
                        is_pending_safe_call(op, allow_framed=True) == 'framed'
                    )
                    blk_loops = self._block_loops.get(blk, set())
                    for lidx, lb in list(st.locals_.items()):
                        if lb.vid is not None:
                            ost = st.objects.get(lb.vid)
                            if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                                if op.state is not None and self._local_dead_at(lidx, op.state):
                                    continue
                                alloc_loops = self._block_loops.get(ost.desc.alloc_block, set())
                                if can_framed_here and (not blk_loops or blk_loops <= alloc_loops):
                                    continue
                                self._materialize_object(lb.vid, blk, op, st, state=op.state, into_locals=(lidx,))
                                st.locals_.pop(lidx, None)
                                st.slot_has_real.add(lidx)
                        elif lb.nullable is not None:
                            if op.state is not None and self._local_dead_at(lidx, op.state):
                                continue
                            if can_framed_here and not blk_loops:
                                continue
                            self._never_virtual_vids.add(lb.nullable.vid)
                            st.locals_.pop(lidx, None)

        # Record cold FrameState snapshots for any virtual values / pending locals live at `op.state`
        self._record_state_snapshot(blk, op, st)

    def _try_fold_query_or_guard(self, blk: Block, op: Op, st: VirtualState) -> bool:
        if isinstance(op, GuardType) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                desc = ost.desc
                if desc.cls is op.cls:
                    if not op.version or op.version == desc.version or desc.cls is tuple:
                        self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                    else:
                        self._record_state_snapshot(blk, op, st)
                        self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='guard_cls_ver', vid=vid))
                    self._folded_vids.add(vid)
                    return True
                return False

        if isinstance(op, GuardType) and op.args[0] in st.nullables and op.state is not None:
            arg_n = op.args[0]
            entry = st.nullables[arg_n]
            ost = st.objects.get(entry.vid)
            if (
                ost is not None and
                ost.kind == 'virtual' and
                ost.desc.cls is op.cls and
                op.cls is not type(None) and
                (not op.version or op.version == ost.desc.version or op.cls is tuple)
            ):
                self._record_state_snapshot(blk, op, st, exclude_vid=entry.vid)
                self._block_folds[blk].append(FoldOp(
                    block=blk,
                    op=op,
                    kind='guard_not_none',
                    vid=entry.vid,
                    val=entry.is_none,
                    extra=entry.none_val,
                ))
                # Narrow `arg_n` to non-null virtual `entry.vid` for the remainder of `blk`!
                del st.nullables[arg_n]
                st.aliases[arg_n] = entry.vid
                for li_n, lb_n in list(st.locals_.items()):
                    if lb_n.nullable is entry:
                        st.locals_[li_n] = LocalBinding(vid=entry.vid, live_flag=None)
                self._folded_vids.add(entry.vid)
                return True

        if isinstance(op, GuardNonNull) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                self._folded_vids.add(vid)
                return True

        if isinstance(op, GuardNoDict) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if (
                ost is not None and
                ost.kind in ('virtual', 'half_virtual') and
                (ost.desc.cls.__dictoffset__ == 0 or isinstance(ost.desc, RecordDesc))
            ):
                self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                self._folded_vids.add(vid)
                return True

        if isinstance(op, GuardUnshadowed) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind in ('virtual', 'half_virtual') and op.cls is ost.desc.cls and op.attr:
                if (
                    (isinstance(ost.desc, RecordDesc) and op.attr not in ost.desc.ctor.field_names) or
                    (isinstance(ost.desc, AllocDesc) and ost.desc.cls.__dictoffset__ == 0)
                ):
                    self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                    self._folded_vids.add(vid)
                    return True

        if isinstance(op, GuardTupleLen) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind in ('virtual', 'half_virtual') and isinstance(ost.desc, TupleDesc):
                if op.size == ost.desc.size:
                    self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                    self._folded_vids.add(vid)
                    return True

        if isinstance(op, IsNone):
            arg = op.args[0]
            if arg in st.aliases:
                vid = st.aliases[arg]
                ost = st.objects.get(vid)
                if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                    self._block_folds[blk].append(
                        FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=False),
                    )
                    self._folded_vids.add(vid)
                    return True
            if arg in st.nullables:
                entry = st.nullables[arg]
                self._block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='replace_val', vid=entry.vid, val=entry.is_none),
                )
                st.folded_vals[op] = (entry.is_none, entry.vid)
                self._folded_vids.add(entry.vid)
                return True

        if isinstance(op, IsSame):
            a, b = op.args[0], op.args[1]
            va = st.aliases.get(a)
            vb = st.aliases.get(b)

            # Check Nullable `is None`
            if a in st.nullables and _is_const_none(b):
                entry = st.nullables[a]
                self._block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='replace_val', vid=entry.vid, val=entry.is_none),
                )
                st.folded_vals[op] = (entry.is_none, entry.vid)
                return True

            if b in st.nullables and _is_const_none(a):
                entry = st.nullables[b]
                self._block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='replace_val', vid=entry.vid, val=entry.is_none),
                )
                st.folded_vals[op] = (entry.is_none, entry.vid)
                return True

            oa = st.objects.get(va) if va is not None else None
            ob = st.objects.get(vb) if vb is not None else None
            a_virt = oa is not None and oa.kind == 'virtual'
            b_virt = ob is not None and ob.kind == 'virtual'

            if a_virt and b_virt:
                va = check.not_none(va)
                vb = check.not_none(vb)
                self._block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='const_bool', vid=va, const_val=(va == vb)),
                )
                self._folded_vids.add(va)
                self._folded_vids.add(vb)
                return True

            if a_virt or b_virt:
                # Fresh unescaped virtual object can never be identical to any pre-existing/escaped object!
                v_hit = va if a_virt else vb
                v_hit = check.not_none(v_hit)
                self._block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='const_bool', vid=v_hit, const_val=False),
                )
                self._folded_vids.add(v_hit)
                return True

        if isinstance(op, TypeOf) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                self._block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='const_ref', vid=vid, const_val=ost.desc.cls),
                )
                self._folded_vids.add(vid)
                return True

        if isinstance(op, (IsInstance, IsInstanceKnown)) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                if isinstance(op.args[1], Const) and isinstance(op.args[1].obj, type) and not op.abc_cached:
                    res = issubclass(ost.desc.cls, op.args[1].obj)
                    self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=res))
                    self._folded_vids.add(vid)
                    return True

        if isinstance(op, Length) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind in ('virtual', 'half_virtual') and isinstance(ost.desc, TupleDesc):
                self._block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='const_int', vid=vid, const_val=ost.desc.size),
                )
                self._folded_vids.add(vid)
                return True

        if isinstance(op, Truth) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                if isinstance(ost.desc, TupleDesc):
                    self._block_folds[blk].append(
                        FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=bool(ost.desc.size)),
                    )
                    self._folded_vids.add(vid)
                    return True
                if _cls_always_truthy(ost.desc.cls):
                    self._block_folds[blk].append(
                        FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=True),
                    )
                    self._folded_vids.add(vid)
                    return True

        return False

    def _try_fold_read(self, blk: Block, op: Op, st: VirtualState) -> bool:
        if not op.args:
            return False

        recv = op.args[0]
        if recv not in st.aliases:
            return False

        vid = st.aliases[recv]
        ost = st.objects.get(vid)
        if ost is None or ost.kind not in ('virtual', 'half_virtual') or ost.fields is None:
            return False

        desc = ost.desc
        fk: FieldKey | None = None

        if isinstance(op, LoadField) and op.landing is None and not op.keys_version and not op.cold_attr:
            if isinstance(desc, AllocDesc):
                fk = ('f', op.offset)

            elif isinstance(desc, RecordDesc) and op.offset in desc.offset_to_idx:
                fk = ('r', desc.offset_to_idx[op.offset])

        elif isinstance(op, LoadMember) and isinstance(desc, AllocDesc):
            fk = ('m', op.offset, op.kind)

        elif isinstance(desc, TupleDesc) and (idx := extract_tuple_index(op, recv, desc.size)) is not None:
            if 0 <= idx < desc.size:
                fk = ('t', idx)

        if fk is None or fk not in ost.fields:
            return False

        slot = ost.fields[fk]
        self._folded_vids.add(vid)

        # Nested virtual object! Propagate alias with zero allocation; if inner `slot.vid` ends up aborted during
        # finalize while outer `vid` stays active, `nested_alias` degrades cleanly to `replace_val` / `load_ref`!
        is_borrowed_read = bool(getattr(op, 'borrowed', False))
        if slot.vid is not None:
            inner_ost = st.objects.get(slot.vid)

            if inner_ost is not None and inner_ost.kind in ('virtual', 'half_virtual'):
                st.aliases[op] = slot.vid
                self._block_folds[blk].append(FoldOp(
                    block=blk,
                    op=op,
                    kind='nested_alias',
                    vid=vid,
                    val=slot.val,
                    extra=(slot.vid, is_borrowed_read),
                ))
                return True

            if inner_ost is not None and inner_ost.mat_val is not None:
                self._block_folds[blk].append(
                    FoldOp(
                        block=blk,
                        op=op,
                        kind='replace_val' if is_borrowed_read else 'load_ref',
                        vid=vid,
                        val=inner_ost.mat_val,
                    ),
                )
                return True

            return False

        # Exact-rep match (e.g. `LoadMember` reading scalar `INT`/`FLOAT`/`BOOL`)
        if op.rep is not Rep.REF:
            if slot.val.rep is op.rep:
                self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=vid, val=slot.val))
                return True
            return False

        # `op.rep is Rep.REF` (`LoadField` / `TupleItem` / `LoadTupleItem` / `Item`)
        if slot.val.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL):
            st.unboxed_loads[op] = (slot.val, vid)
            self._block_folds[blk].append(
                FoldOp(block=blk, op=op, kind='load_scalar_box', vid=vid, val=slot.val, extra=is_borrowed_read),
            )
            return True

        st.read_origin[op] = slot.val
        self._block_folds[blk].append(
            FoldOp(
                block=blk,
                op=op,
                kind='replace_val' if is_borrowed_read else 'load_ref',
                vid=vid,
                val=slot.val,
            ),
        )
        return True

    def _try_fold_write(self, blk: Block, op: Op, st: VirtualState) -> bool:
        if not isinstance(op, (StoreField, StoreMember)) or op.args[0] not in st.aliases:
            return False
        vid = st.aliases[op.args[0]]
        ost = st.objects.get(vid)
        if ost is None or ost.fields is None:
            return False

        # Writing to a `half_virtual` object requires materializing on the virtual edges first!
        if ost.kind == 'half_virtual':
            self._escape_at_op(vid, blk, op, st)
            return True
        if ost.kind != 'virtual':
            return False

        desc = ost.desc
        if isinstance(op, StoreField):
            if isinstance(desc, AllocDesc):
                if desc.version and op.version and op.version != desc.version:
                    return False
                # Forbid overlapping member offset
                if any(fk[0] == 'm' and fk[1] == op.offset for fk in ost.fields):
                    return False
                fk: FieldKey = ('f', op.offset)
                meta: ta.Any = (op.attr, op.slot)
            elif isinstance(desc, RecordDesc) and op.offset in desc.offset_to_idx:
                fk = ('r', desc.offset_to_idx[op.offset])
                meta = None
            else:
                return False

            val = op.args[1]
            if isinstance(val, Null) or (isinstance(val, VIRTUAL_OPS) and val not in st.aliases):
                return False
            new_slot = self._capture_ref_slot(vid, blk, op, val, st, stolen=op.owned, meta=meta)
            if new_slot is None:
                return False

            prev_slot = ost.fields.get(fk)
            # If overwriting a non-nofin captured field, preserve exact `__del__` ordering!
            prev_is_dtor = (
                prev_slot is not None and
                vid in self._vid_dtor_caps and
                prev_slot.val in self._vid_dtor_caps[vid]
            )
            if prev_is_dtor and not op.keeps:
                # Top-level overwrite of a non-nofin field (e.g. `h.item = 0` on `_WithFinalizer`) -> abort `vid`
                # so the original `StoreField` runs `__del__` at the exact overwrite point!
                self._never_virtual_vids.add(vid)
                return False

            ost.fields[fk] = new_slot
            self._folded_vids.add(vid)
            self._vid_mutated_blocks.setdefault(vid, set()).add(blk)

            # Handle `op.keeps` (the previous field value returned by `StoreField` for subsequent `Close`/`Release`):
            if op.keeps:
                if prev_is_dtor and prev_slot is not None:
                    self._vid_dtor_caps[vid].remove(prev_slot.val)
                    self._block_folds[blk].append(
                        FoldOp(block=blk, op=op, kind='replace_val', vid=vid, val=prev_slot.val),
                    )
                elif prev_slot is None or prev_slot.vid is not None or prev_slot.val.rep is not Rep.REF or isinstance(
                        prev_slot.val, Const,
                ):
                    # Previous slot was uninitialized, scalar, const, or virtual -> no real old ref to release!
                    st.null_markers[op] = vid
                    self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                else:
                    # Previous owned REF will be closed cleanly by `_close_owned_captures` when dead; delete `op`
                    # and mark it in `null_markers` so its `Release(op)` strips cleanly without double-freeing!
                    st.null_markers[op] = vid
                    self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
            else:
                self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
            return True

        # `StoreMember` on `AllocDesc`
        if isinstance(op, StoreMember) and isinstance(desc, AllocDesc):
            if ('f', op.offset) in ost.fields:
                return False
            mv = op.args[1]
            if isinstance(mv, VIRTUAL_OPS):
                return False
            m_infallible = (not op.checked) or op.kind in ('i64', 'f64', 'bool')
            if not m_infallible and (bounds := MEMBER_INT_BOUNDS.get(op.kind)) is not None:
                m_infallible = (
                    (isinstance(mv, ConstInt) and bounds[0] <= mv.value <= bounds[1]) or
                    (isinstance(mv, LoadMember) and mv.kind == op.kind)
                )
            if not m_infallible:
                if op.kind not in MEMBER_INT_BOUNDS or op.state is None:
                    return False
                self._record_state_snapshot(blk, op, st)
                self._block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='checked_member', vid=vid, val=mv, extra=op.kind),
                )
            else:
                self._block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
            ost.fields[('m', op.offset, op.kind)] = FieldSlot(val=mv, owned=False, meta=op.attr)
            self._folded_vids.add(vid)
            self._vid_mutated_blocks.setdefault(vid, set()).add(blk)
            return True

        return False

    def _try_fold_tuple2_consumer(self, blk: Block, op: Op, st: VirtualState) -> bool:
        """Fold `TupleEqual`, `TupleCompare`, `DictGet`, `DictItem`, `Contains` on virtual 2-tuples."""

        def _slot_ref(s: FieldSlot) -> Value | None:
            if s.val.rep is Rep.REF:
                return s.val
            if s.boxed_from is not None and s.boxed_from.rep is Rep.REF:
                return s.boxed_from
            return None

        def _get_t2(v: Value) -> tuple[VId, Value, Value] | None:
            if v not in st.aliases:
                return None
            vid = st.aliases[v]
            ost = st.objects.get(vid)
            if (
                ost is None or
                ost.kind not in ('virtual', 'half_virtual') or
                not isinstance(ost.desc, TupleDesc) or
                ost.desc.size != 2 or ost.fields is None
            ):
                return None
            s0 = ost.fields.get(('t', 0))
            s1 = ost.fields.get(('t', 1))
            if s0 is None or s1 is None or s0.vid is not None or s1.vid is not None:
                return None
            r0 = _slot_ref(s0)
            r1 = _slot_ref(s1)
            if r0 is None or r1 is None:
                return None
            return vid, r0, r1

        if isinstance(op, TupleEqual):
            t0 = _get_t2(op.args[0])
            t1 = _get_t2(op.args[1])
            if (t0 is not None) != (t1 is not None):
                vid, r0, r1 = t0 if t0 is not None else t1  # type: ignore[misc]
                other = op.args[1] if t0 is not None else op.args[0]
                self._record_state_snapshot(blk, op, st)
                self._block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='tuple2_eq', vid=vid, extra=(r0, r1, other)),
                )
                self._folded_vids.add(vid)
                return True

        if isinstance(op, TupleCompare) and op.left_n == 0 and op.right_n == 0:
            t0 = _get_t2(op.args[0])
            t1 = _get_t2(op.args[1])
            if t0 is not None and t1 is not None and op.args[0] is not op.args[1]:
                v0, a0, a1 = t0
                v1, b0, b1 = t1
                self._record_state_snapshot(blk, op, st)
                self._block_folds[blk].append(FoldOp(
                    block=blk,
                    op=op,
                    kind='tuple2_cmp',
                    vid=v0,
                    extra=(2, 2, [a0, a1, b0, b1]),
                ))
                self._folded_vids.add(v0)
                self._folded_vids.add(v1)
                return True
            elif (t0 is not None) != (t1 is not None):
                if t0 is not None:
                    vid, r0, r1 = t0
                    self._record_state_snapshot(blk, op, st)
                    self._block_folds[blk].append(FoldOp(
                        block=blk, op=op, kind='tuple2_cmp', vid=vid, extra=(2, 0, [r0, r1, op.args[1]]),
                    ))
                    self._folded_vids.add(vid)
                    return True
                else:
                    t1 = check.not_none(t1)
                    vid, r0, r1 = t1
                    self._record_state_snapshot(blk, op, st)
                    self._block_folds[blk].append(FoldOp(
                        block=blk, op=op, kind='tuple2_cmp', vid=vid, extra=(0, 2, [op.args[0], r0, r1]),
                    ))
                    self._folded_vids.add(vid)
                    return True

        if isinstance(op, DictGet):
            t = _get_t2(op.args[1])
            if t is not None and op.args[0] is not op.args[1] and op.args[2] is not op.args[1]:
                vid, r0, r1 = t
                self._record_state_snapshot(blk, op, st)
                self._block_folds[blk].append(FoldOp(
                    block=blk, op=op, kind='tuple2_dict', vid=vid,
                    extra=('get', op.args[0], r0, r1, op.args[2], op.frozen, False),
                ))
                self._folded_vids.add(vid)
                return True

        if isinstance(op, DictItem) and op.landing is None:
            t = _get_t2(op.args[1])
            if t is not None and op.args[0] is not op.args[1]:
                vid, r0, r1 = t
                self._record_state_snapshot(blk, op, st)
                self._block_folds[blk].append(FoldOp(
                    block=blk, op=op, kind='tuple2_dict', vid=vid,
                    extra=('item', op.args[0], r0, r1, None, op.frozen, False),
                ))
                self._folded_vids.add(vid)
                return True

        if isinstance(op, Contains) and op.kind in (dict, frozendict):
            t = _get_t2(op.args[0])
            if t is not None and op.args[1] is not op.args[0]:
                vid, r0, r1 = t
                self._record_state_snapshot(blk, op, st)
                self._block_folds[blk].append(FoldOp(
                    block=blk, op=op, kind='tuple2_dict', vid=vid,
                    extra=('contains', op.args[1], r0, r1, None, op.kind is frozendict, op.negate),
                ))
                self._folded_vids.add(vid)
                return True

        return False

    def _step_term(self, blk: Block, st: VirtualState) -> None:
        term = blk.term
        if term is None:
            return

        if isinstance(term, Return):
            v = term.value
            if v in st.aliases:
                vid = st.aliases[v]
                ost = st.objects.get(vid)
                if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                    self._escape_at_term(vid, blk, st)
                    ost = st.objects.get(vid)
                    if ost is not None and ost.mat_val is not None:
                        # Freshly materialized specifically for `Return`: transfer ownership directly!
                        self._block_term_rewrites[blk].append((vid, blk, ost.mat_val, True))
                elif ost is not None and ost.kind == 'escaped' and ost.mat_val is not None:
                    self._block_term_rewrites[blk].append((vid, blk, ost.mat_val, None))
            elif v in st.nullables:
                self._never_virtual_vids.add(st.nullables[v].vid)
            elif v in st.folded_vals:
                fv_r, fvid_r = st.folded_vals[v]
                self._block_term_rewrites[blk].append((fvid_r, blk, fv_r, False))
            return

        if isinstance(term, Branch):
            c = term.cond
            if c in st.folded_vals:
                fv_b, fvid_b = st.folded_vals[c]
                self._block_term_rewrites[blk].append((fvid_b, blk, fv_b, None))
            elif c in st.aliases:
                vid = st.aliases[c]
                ost = st.objects.get(vid)
                if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                    self._escape_at_term(vid, blk, st)
                    ost = st.objects.get(vid)
                if ost is not None and ost.kind == 'escaped' and ost.mat_val is not None:
                    self._block_term_rewrites[blk].append((vid, blk, ost.mat_val, None))
            return

        if isinstance(term, (Yield, Send)):
            # Generators/coroutines suspend the entire frame: materialize all virtual locals & values
            for lidx, lb in list(st.locals_.items()):
                if lb.vid is not None:
                    ost = st.objects.get(lb.vid)
                    if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                        self._materialize_object(lb.vid, blk, None, st, state=term.state, into_locals=(lidx,))
                        st.locals_.pop(lidx, None)
                        st.slot_has_real.add(lidx)
                elif lb.nullable is not None:
                    self._never_virtual_vids.add(lb.nullable.vid)
                    st.locals_.pop(lidx, None)
            if isinstance(term, Send):
                for a in term.operands():
                    if a in st.aliases:
                        vid = st.aliases[a]
                        if st.objects.get(vid) is not None and st.objects[vid].kind in ('virtual', 'half_virtual'):
                            self._materialize_object(vid, blk, None, st, state=term.state)
            self._record_term_snapshot(blk, st)
            return

        if isinstance(term, (Leave, Raise, ForIter)):
            self._record_term_snapshot(blk, st)

    ##
    # Materialization & cold FrameState snapshots

    def _escape_at_op(self, vid: VId, blk: Block, op: Op, st: VirtualState) -> None:
        ost = st.objects.get(vid)
        if ost is None or ost.kind == 'escaped':
            return
        if ost.kind == 'half_virtual':
            self._materialize_half_virtual(vid, ost, st)
            return
        # If escaping inside its own defining block right after allocation with zero folds so far,
        # record so we can skip pointless churn during finalize if no other path stayed virtual!
        if blk is ost.desc.alloc_block and vid not in self._folded_vids:
            self._escaped_at_def_only[vid] = True
        # Check if any live local holds `vid` — if so, write materialized object into that local too
        # so `f_locals[idx] is escaped_obj` holds even on later deopt!
        bound_locals = tuple(sorted(idx for idx, lb in st.locals_.items() if lb.vid == vid))
        self._materialize_object(vid, blk, op, st, state=op.state, into_locals=bound_locals)
        for idx in bound_locals:
            st.locals_.pop(idx, None)
            st.slot_has_real.add(idx)

    def _escape_at_term(self, vid: VId, blk: Block, st: VirtualState) -> None:
        ost = st.objects.get(vid)
        if ost is None or ost.kind == 'escaped':
            return
        if ost.kind == 'half_virtual':
            self._materialize_half_virtual(vid, ost, st)
            return
        if blk is ost.desc.alloc_block and vid not in self._folded_vids:
            self._escaped_at_def_only[vid] = True
        bound_locals = (
            () if isinstance(blk.term, Return) else
            tuple(sorted(idx for idx, lb in st.locals_.items() if lb.vid == vid))
        )
        self._materialize_object(vid, blk, None, st, state=None, into_locals=bound_locals)
        for idx in bound_locals:
            st.locals_.pop(idx, None)
            st.slot_has_real.add(idx)

    def _materialize_half_virtual(self, vid: VId, ost: ObjState, st: VirtualState) -> None:
        """Promote a `half_virtual` object to `escaped` by materializing on its virtual edges at `ost.merge_block`."""

        mblk = ost.merge_block
        est = ost.edge_states
        if mblk is None or est is None:
            self._never_virtual_vids.add(vid)
            return
        inc_pairs: list[tuple[Block, Value]] = []
        for pred, (ek, mval, efields) in est.items():
            if ek == 'escaped' and mval is not None:
                inc_pairs.append((pred, mval))
            elif ek == 'virtual' and efields is not None:
                pst = self._out_states[pred]
                p_locs = tuple(sorted(idx for idx, lb in pst.locals_.items() if lb.vid == vid))
                emval = self._materialize_object(
                    vid,
                    pred,
                    None,
                    pst,
                    state=None,
                    into_locals=p_locs,
                    is_edge_mat=True,
                    edge_target=mblk,
                )
                for idx in p_locs:
                    pst.locals_.pop(idx, None)
                    pst.slot_has_real.add(idx)
                inc_pairs.append((pred, emval))
            else:
                self._never_virtual_vids.add(vid)
                return
        sp = self._add_synth_phi(mblk, Rep.REF, ost.desc.cls, inc_pairs, vid=vid)
        ost.kind = 'escaped'
        ost.mat_val = sp.placeholder
        ost.edge_states = None
        for idx, lb in list(st.locals_.items()):
            if lb.vid == vid:
                st.locals_.pop(idx, None)
                st.slot_has_real.add(idx)

    def _materialize_on_preds(
            self,
            vid: VId,
            preds: list[Block],
            target_blk: Block,
            merged: VirtualState,
            *,
            into_locals: tuple[int, ...] = (),
    ) -> None:
        """Materialize `vid` on every predecessor in `preds` where it is still virtual, merging into `escaped`."""

        inc_pairs: list[tuple[Block, Value]] = []
        desc = self._descs[vid]
        for p in preds:
            pst = self._out_states[p]
            post = pst.objects.get(vid)
            if post is None:
                self._never_virtual_vids.add(vid)
                return
            if post.kind == 'escaped' and post.mat_val is not None:
                inc_pairs.append((p, post.mat_val))
            elif post.kind == 'virtual':
                mval = self._materialize_object(
                    vid,
                    p,
                    None,
                    pst,
                    state=None,
                    into_locals=into_locals,
                    is_edge_mat=True,
                    edge_target=target_blk,
                )
                inc_pairs.append((p, mval))
            else:
                self._never_virtual_vids.add(vid)
                return
        if len(inc_pairs) == 1:
            mat_val = inc_pairs[0][1]
        else:
            sp = self._add_synth_phi(target_blk, Rep.REF, desc.cls, inc_pairs, vid=vid)
            mat_val = sp.placeholder
        merged.objects[vid] = ObjState(
            vid=vid,
            desc=desc,
            kind='escaped',
            fields=None,
            mat_val=mat_val,
            clobbered=True,
        )

    def _materialize_object(
            self,
            vid: VId,
            blk: Block,
            before_op: Op | None,
            st: VirtualState,
            *,
            state: FrameState | None,
            into_locals: tuple[int, ...] = (),
            is_edge_mat: bool = False,
            edge_target: Block | None = None,
            is_nested_mat: bool = False,
            _visiting: set[VId] | None = None,
    ) -> Value:
        """Record a `MatRequest` for `vid` (recursively materializing any nested virtual fields first)."""

        ost = st.objects[vid]
        if ost.kind == 'escaped' and ost.mat_val is not None:
            return ost.mat_val
        if ost.fields is None:
            self._never_virtual_vids.add(vid)
            return ost.desc.alloc_op

        visiting = _visiting if _visiting is not None else set()
        if vid in visiting:
            self._never_virtual_vids.add(vid)
            return ost.desc.alloc_op
        visiting.add(vid)

        # Build a clean patched SnapshotReq for `state` (BEFORE marking `vid` escaped!) so `AllocInstance` /
        # `StoreField(fresh)` never retain dangling deleted virtual SSA values in their OOM state!
        mat_snap = (
            self._build_snapshot_req(blk, before_op, state, st)
            if state is not None else None
        )

        # Recursively materialize any nested virtual objects held in `ost.fields`
        snap_fields: dict[FieldKey, FieldSlot] = {}
        for fk, slot in ost.fields.items():
            if slot.vid is not None:
                inner_ost = st.objects.get(slot.vid)
                if inner_ost is not None and inner_ost.kind == 'virtual':
                    inner_locs = tuple(sorted(li for li, lb in st.locals_.items() if lb.vid == slot.vid))
                    inner_val = self._materialize_object(
                        slot.vid,
                        blk,
                        before_op,
                        st,
                        state=state,
                        into_locals=inner_locs,
                        is_edge_mat=is_edge_mat,
                        edge_target=edge_target,
                        is_nested_mat=True,
                        _visiting=visiting,
                    )
                    for li in inner_locs:
                        st.locals_.pop(li, None)
                        st.slot_has_real.add(li)
                    snap_fields[fk] = FieldSlot(val=inner_val, owned=True, meta=slot.meta)
                elif inner_ost is not None and inner_ost.mat_val is not None:
                    snap_fields[fk] = FieldSlot(val=inner_ost.mat_val, owned=True, meta=slot.meta)
                else:
                    self._never_virtual_vids.add(vid)
                    snap_fields[fk] = slot.clone()
            else:
                snap_fields[fk] = slot.clone()

        ph = _make_placeholder(Rep.REF, ost.desc.cls)
        self._def_block[ph] = blk
        req = MatRequest(
            vid=vid,
            block=blk,
            before_op=before_op,
            fields=snap_fields,
            state=state,
            placeholder=ph,
            into_locals=into_locals,
            is_edge_mat=is_edge_mat,
            edge_target=edge_target,
            mat_snap=mat_snap,
            is_nested_mat=is_nested_mat,
        )
        self._block_mats[blk].append(req)
        self._placeholders[ph] = req

        ost.kind = 'escaped'
        ost.mat_val = ph
        ost.init_rewind_clean = False
        return ph

    def _record_state_snapshot(
            self,
            blk: Block,
            op: Op,
            st: VirtualState,
            *,
            exclude_vid: VId | None = None,
    ) -> None:
        if op.state is None:
            return
        req = self._build_snapshot_req(blk, op, op.state, st, exclude_vid=exclude_vid)
        if req is not None:
            self._block_snaps[blk].append(req)

    def _record_term_snapshot(self, blk: Block, st: VirtualState) -> None:
        tstate = term_state_of(blk.term)
        if tstate is None:
            return
        req = self._build_snapshot_req(blk, None, tstate, st)
        if req is not None:
            self._block_snaps[blk].append(req)

    def _collect_nested_fields(
            self,
            fields: dict[FieldKey, FieldSlot],
            st: VirtualState,
            out_nested: dict[VId, dict[FieldKey, FieldSlot]],
            visiting: set[VId],
    ) -> None:
        for slot in fields.values():
            ivid = slot.vid
            if ivid is None or ivid in out_nested or ivid in visiting:
                continue
            iost = st.objects.get(ivid)
            if iost is not None and iost.kind in ('virtual', 'half_virtual') and iost.fields is not None:
                visiting.add(ivid)
                cloned = {fk: sl.clone() for fk, sl in iost.fields.items()}
                out_nested[ivid] = cloned
                self._collect_nested_fields(cloned, st, out_nested, visiting)

    def _build_snapshot_req(
            self,
            blk: Block,
            op: Op | None,
            fstate: FrameState,
            st: VirtualState,
            *,
            exclude_vid: VId | None = None,
    ) -> SnapshotReq | None:
        value_snaps: dict[Value, tuple[VId, dict[FieldKey, FieldSlot]]] = {}
        pending_locals: dict[int, tuple[VId, dict[FieldKey, FieldSlot], Value | None]] = {}
        nullable_snaps: dict[Value, tuple[VId, Value, dict[FieldKey, FieldSlot]]] = {}
        nested_fields: dict[VId, dict[FieldKey, FieldSlot]] = {}
        escaped_val_repl: dict[Value, Value] = {}
        escaped_val_vids: dict[Value, VId] = {}
        strip_drops: set[Value] = set()
        strip_drop_vids: dict[Value, VId] = {}
        rewind_state: FrameState | None = None
        rewound_vids: set[VId] = set()

        # First pass: iteratively unwind to the outermost clean pre-init `alloc_op.state` whenever any virtual
        # `AllocDesc` appears as `ctor_inst` in `eff_state` (handles nested constructor splicing cleanly!).
        def _callee_depth(cf: CalleeFrame | None) -> int:
            d = 0
            while cf is not None:
                d += 1
                cf = cf.parent
            return d

        eff_state = fstate
        for _ in range(8):
            cands: list[tuple[int, VId, FrameState]] = []
            for v in set(eff_state.values()):
                if v not in st.aliases:
                    continue
                vid = st.aliases[v]
                if vid == exclude_vid:
                    continue
                ost = st.objects.get(vid)
                if (
                    ost is not None and
                    ost.kind in ('virtual', 'half_virtual') and
                    isinstance(ost.desc, AllocDesc) and
                    state_has_ctor_inst(eff_state, v)
                ):
                    if ost.init_rewind_clean and ost.desc.alloc_op.state is not None:
                        cands.append((_callee_depth(ost.desc.alloc_op.state.callee), vid, ost.desc.alloc_op.state))
                    else:
                        # Cannot rewind after external side-effect inside `__init__` -> abort `vid`
                        self._never_virtual_vids.add(vid)
            if not cands:
                break
            cands.sort(key=lambda t: t[0])
            _, chosen_vid, chosen_st = cands[0]
            if chosen_st is eff_state:
                break
            rewind_state = chosen_st
            eff_state = chosen_st
            rewound_vids.add(chosen_vid)

        # Scan the EFFECTIVE FrameState (`rewind_state` if rewound, else `fstate`) so any OTHER virtual objects
        # referenced inside `rewind_state` (e.g. an outer `drops v_outer` or virtual arg) are handled cleanly!
        for v in set(eff_state.values()):
            if v in st.aliases:
                vid = st.aliases[v]
                if vid == exclude_vid or vid in rewound_vids:
                    continue
                ost = st.objects.get(vid)
                if ost is None:
                    continue
                if ost.kind == 'escaped' and ost.mat_val is not None:
                    escaped_val_repl[v] = ost.mat_val
                    escaped_val_vids[v] = vid
                    continue
                if ost.kind in ('virtual', 'half_virtual') and ost.fields is not None:
                    if isinstance(ost.desc, AllocDesc) and state_has_ctor_inst(eff_state, v):
                        self._never_virtual_vids.add(vid)
                        continue
                    if v in eff_state.drops and not any(
                            e.value is v for e in eff_state.stack
                    ) and not any(pv is v for _, pv in eff_state.pending) and (
                            eff_state.callee is None or not any(cv is v for cv in eff_state.callee.values())
                    ):
                        strip_drops.add(v)
                        strip_drop_vids[v] = vid
                    else:
                        cloned_f = {fk: sl.clone() for fk, sl in ost.fields.items()}
                        value_snaps[v] = (vid, cloned_f)
                        self._collect_nested_fields(cloned_f, st, nested_fields, {vid})
            elif v in st.nullables:
                entry_n = st.nullables[v]
                if entry_n.vid == exclude_vid:
                    continue
                ost_n = st.objects.get(entry_n.vid)
                if (
                    ost_n is not None and
                    ost_n.kind == 'virtual' and
                    ost_n.fields is not None and
                    isinstance(ost_n.desc, (AllocDesc, RecordDesc))
                ):
                    cloned_ns = {fk: sl.clone() for fk, sl in ost_n.fields.items()}
                    nullable_snaps[v] = (entry_n.vid, entry_n.is_none, cloned_ns)
                    self._collect_nested_fields(cloned_ns, st, nested_fields, {entry_n.vid})
                else:
                    self._never_virtual_vids.add(entry_n.vid)
            elif v in st.folded_vals:
                fv_s, fvid_s = st.folded_vals[v]
                escaped_val_repl[v] = fv_s
                escaped_val_vids[v] = fvid_s

        # Check virtual locals (`st.locals_`) that must be visible in `eff_state.pending`!
        for lidx, lb in st.locals_.items():
            if any(pi == lidx for pi, _ in eff_state.pending):
                continue
            if self._local_dead_at(lidx, eff_state):
                continue
            if lb.vid is not None:
                if lb.vid == exclude_vid or lb.vid in rewound_vids:
                    continue
                ost = st.objects.get(lb.vid)
                if ost is not None and ost.kind in ('virtual', 'half_virtual') and ost.fields is not None:
                    cloned_p = {fk: sl.clone() for fk, sl in ost.fields.items()}
                    pending_locals[lidx] = (lb.vid, cloned_p, lb.live_flag)
                    self._collect_nested_fields(cloned_p, st, nested_fields, {lb.vid})
            elif lb.nullable is not None:
                entry = lb.nullable
                ost = st.objects.get(entry.vid)
                if ost is not None and ost.kind == 'virtual' and ost.fields is not None:
                    # Conditional pending local: live when `not is_none`!
                    cloned_n = {fk: sl.clone() for fk, sl in ost.fields.items()}
                    pending_locals[lidx] = (
                        entry.vid,
                        cloned_n,
                        BoolNot(args=[entry.is_none], rep=Rep.BOOL),
                    )
                    self._collect_nested_fields(cloned_n, st, nested_fields, {entry.vid})

        if (
            value_snaps or
            pending_locals or
            nullable_snaps or
            escaped_val_repl or
            strip_drops or
            rewind_state is not None
        ):
            return SnapshotReq(
                block=blk,
                op=op,
                value_snaps=value_snaps,
                pending_locals=pending_locals,
                nullable_snaps=nullable_snaps,
                nested_fields=nested_fields,
                escaped_val_repl=escaped_val_repl,
                escaped_val_vids=escaped_val_vids,
                rewind_state=rewind_state,
                strip_drops=strip_drops,
                strip_drop_vids=strip_drop_vids,
            )
        return None

    ##
    # Plan finalization & benefit pruning

    def _finalize_plan(self) -> PeaPlan:
        plan = PeaPlan(
            descs=dict(self._descs),
            placeholders=dict(self._placeholders),
            unwrapped_boxes=dict(self._unwrapped_boxes),
        )

        # Precompute transitive derived-vid family for each vid (compatible merges / nullables)
        derived_children: dict[VId, list[VId]] = {}
        for d_vid, s_vids in self._coupled_vids:
            for src_v in s_vids:
                derived_children.setdefault(src_v, []).append(d_vid)

        def _vid_family(root: VId) -> set[VId]:
            fam = {root}
            stk = [root]
            while stk:
                cur_v = stk.pop()
                for ch_v in derived_children.get(cur_v, ()):
                    if ch_v not in fam:
                        fam.add(ch_v)
                        stk.append(ch_v)
            return fam

        # Collect all candidate vids that actually achieved a win (not aborted, not trivially escaping in def block
        # with zero folds!)
        active: set[VId] = set()
        for vid, desc in self._descs.items():
            if vid in self._never_virtual_vids:
                plan.aborted_vids.add(vid)
                continue
            # If `vid` borrowed a local-backed value without `Dup`, verify the backing local is never overwritten
            # while `vid` (or any derived compatible-merge/nullable vid) is still virtual!
            if vid in self._vid_borrowed_locals:
                fam = _vid_family(vid)
                borrow_ok = True
                for lidx_b, _, _, _, _ in self._vid_borrowed_locals[vid]:
                    for wb in self._local_write_blocks.get(lidx_b, ()):
                        in_st = self._in_states.get(wb)
                        if in_st is None:
                            continue
                        if any(
                            ((ost_w := in_st.objects.get(fv)) is not None and ost_w.kind == 'virtual') or
                            any(ne.vid == fv for ne in in_st.nullables.values()) or
                            any(lb.vid == fv for lb in in_st.locals_.values())
                            for fv in fam
                        ):
                            borrow_ok = False
                            break
                    if not borrow_ok:
                        break
                if not borrow_ok:
                    plan.aborted_vids.add(vid)
                    continue
            # Any vid holding potentially-finalizable (non-nofin) captured fields MUST be explicitly released at its
            # original Release/Close site(s) along every normal return path (and never materialized or double-released)!
            if self._vid_dtor_caps.get(vid):
                has_any_mat_d = any(
                    mr.vid == vid
                    for b in self._order
                    for mr in self._block_mats.get(b, ())
                )
                rel_blks = self._vid_dtor_rel_blocks.get(vid)
                dtor_ok = False
                if rel_blks and not has_any_mat_d:
                    # 1. Verify no normal Return/Yield/Send path from `desc.alloc_block` bypasses `rel_blks`.
                    dtor_ok = True
                    seen_d: set[Block] = {desc.alloc_block}
                    work_d: list[Block] = [desc.alloc_block]
                    while work_d and dtor_ok:
                        cur_d = work_d.pop()
                        if cur_d in rel_blks:
                            continue
                        t_d = cur_d.term
                        if isinstance(t_d, (Return, Yield, Send)):
                            dtor_ok = False
                            break
                        if isinstance(t_d, (Leave, Raise)) or t_d is None:
                            continue
                        for s_d in t_d.successors():
                            if s_d not in seen_d:
                                seen_d.add(s_d)
                                work_d.append(s_d)
                    # 2. Verify no `rel_blk` can reach another `rel_blk` (no double-release!).
                    if dtor_ok and len(rel_blks) > 1:
                        for rb in rel_blks:
                            seen_r: set[Block] = set()
                            work_r = list(rb.successors())
                            while work_r and dtor_ok:
                                cur_r = work_r.pop()
                                if cur_r in rel_blks:
                                    dtor_ok = False
                                    break
                                if cur_r not in seen_r:
                                    seen_r.add(cur_r)
                                    work_r.extend(cur_r.successors())
                if not dtor_ok:
                    plan.aborted_vids.add(vid)
                    continue
            if self._escaped_at_def_only.get(vid, False) and vid not in self._folded_vids:
                plan.aborted_vids.add(vid)
                continue
            # Skip pointless churn: if `vid` is materialized right back in its own `alloc_block` (at a single
            # `MatRequest` in `alloc_block`) and folded NO reads/guards/tuple2 ops (only init stores/StoreLocal/Dup!),
            # aborting `vid` keeps the original allocation untouched and prevents multi-round ping-pong.
            vid_mats = [
                mr
                for b in self._order
                for mr in self._block_mats.get(b, ())
                if mr.vid == vid
            ]
            # Never re-materialize a pre-existing virtual object inside a `Resumed` block (the interpreter already
            # materialized it before `Resumed` ran, so emitting `AllocInstance` + `StoreLocal` overwrites it!).
            if any(mr.block in self._resumed_blocks and mr.block is not desc.alloc_block for mr in vid_mats):
                plan.aborted_vids.add(vid)
                continue
            has_mat_in_alloc = any(mr.block is desc.alloc_block for mr in vid_mats)
            has_meaningful_fold = any(
                fo.vid == vid and (
                    fo.kind != 'delete' or
                    not isinstance(fo.op, (StoreField, StoreMember, StoreLocal, SwapLocal, Dup))
                )
                for b in self._order
                for fo in self._block_folds.get(b, ())
            )
            if has_mat_in_alloc and not has_meaningful_fold:
                plan.aborted_vids.add(vid)
                continue
            has_mat_elsewhere = any(
                mr.block is not desc.alloc_block or mr.before_op is not None
                for mr in vid_mats
            )
            if vid in self._folded_vids or not vid_mats or has_mat_elsewhere:
                active.add(vid)
            else:
                plan.aborted_vids.add(vid)

        # Precompute placeholder -> owning VId map (`MatRequest`, `SyntheticPhi`, and `Dup` capture placeholders)
        ph_owner: dict[Value, VId] = {
            ph: src_rec.vid
            for ph, src_rec in self._placeholders.items()
            if src_rec.vid is not None
        } | {
            cap_ph: c_vid
            for b in self._order
            for c_vid, _, _, _, cap_ph in self._block_captures.get(b, ())
            if cap_ph.number < 0
        }

        def _val_has_dead_ph(v: Value | None) -> bool:
            if v is None:
                return False
            if v in ph_owner and ph_owner[v] not in active:
                return True
            if isinstance(v, Op):
                return any(a in ph_owner and ph_owner[a] not in active for a in v.args)
            return False

        # Universal abort-propagation fixpoint:
        # 1. Coupled derived vids (compatible merges / nullables) abort if any source vid aborted.
        # 2. If any active vid's effects reference a placeholder owned by an aborted vid -> abort that vid too.
        # 3. If an active vid's snapshot references an inactive nested vid -> abort outer vid.
        # 4. If any KEPT op, KEPT IR Phi, or KEPT terminator references a deleted value owned by an active `vid`
        #    (in args, Phi incoming, terminator operands, or `state` without a covering `SnapshotReq`) -> abort `vid`!
        changed = True
        while changed:
            changed = False
            for derived_vid, src_vids in self._coupled_vids:
                if derived_vid in active and any(sv not in active for sv in src_vids):
                    active.discard(derived_vid)
                    plan.aborted_vids.add(derived_vid)
                    changed = True

            # Abort any active vid whose effects depend on a placeholder belonging to an aborted vid!
            for b in self._order:
                for mr in self._block_mats.get(b, ()):
                    if mr.vid in active and any(_val_has_dead_ph(sl.val) for sl in mr.fields.values()):
                        active.discard(mr.vid)
                        plan.aborted_vids.add(mr.vid)
                        changed = True

                for fo in self._block_folds.get(b, ()):
                    if fo.vid is not None and fo.vid in active and _val_has_dead_ph(fo.val):
                        active.discard(fo.vid)
                        plan.aborted_vids.add(fo.vid)
                        changed = True

                for sp in self._block_phis.get(b, ()):
                    if sp.vid is not None and sp.vid in active and any(_val_has_dead_ph(iv) for _, iv in sp.incoming):
                        active.discard(sp.vid)
                        plan.aborted_vids.add(sp.vid)
                        changed = True

                for lem in self._block_exit_mats.get(b, ()):
                    if lem.vid in active and (
                        _val_has_dead_ph(lem.live_flag) or
                        any(_val_has_dead_ph(sl.val) for sl in lem.fields.values())
                    ):
                        active.discard(lem.vid)
                        plan.aborted_vids.add(lem.vid)
                        changed = True

                for sn in self._block_snaps.get(b, ()):
                    for v_s, flds in sn.value_snaps.values():
                        if v_s in active and any(_val_has_dead_ph(sl.val) for sl in flds.values()):
                            active.discard(v_s)
                            plan.aborted_vids.add(v_s)
                            changed = True

                    for v_p, flds, lf in sn.pending_locals.values():
                        if (
                            v_p in active and
                            (_val_has_dead_ph(lf) or any(_val_has_dead_ph(sl.val) for sl in flds.values()))
                        ):
                            active.discard(v_p)
                            plan.aborted_vids.add(v_p)
                            changed = True

                    for v_n, is_n, flds in sn.nullable_snaps.values():
                        if (
                            v_n in active and
                            (_val_has_dead_ph(is_n) or any(_val_has_dead_ph(sl.val) for sl in flds.values()))
                        ):
                            active.discard(v_n)
                            plan.aborted_vids.add(v_n)
                            changed = True

                for rw_vid, _, _, nv in self._block_arg_rewrites.get(b, ()):
                    if rw_vid is not None and rw_vid in active and _val_has_dead_ph(nv):
                        active.discard(rw_vid)
                        plan.aborted_vids.add(rw_vid)
                        changed = True

                for t_vid, _, nv, _ in self._block_term_rewrites.get(b, ()):
                    if t_vid is not None and t_vid in active and _val_has_dead_ph(nv):
                        active.discard(t_vid)
                        plan.aborted_vids.add(t_vid)

                        changed = True
                for p_vid, _, _, nv, _ in self._block_phi_rewrites.get(b, ()):
                    if p_vid in active and _val_has_dead_ph(nv):
                        active.discard(p_vid)
                        plan.aborted_vids.add(p_vid)
                        changed = True

            rewritten_arg_pairs: set[tuple[Op, int]] = {
                (rw_op, ai)
                for b in self._order
                for rw_vid, rw_op, ai, _ in self._block_arg_rewrites.get(b, ())
                if rw_vid is None or rw_vid in active
            }

            active_phi_rewrites: set[tuple[Phi, Block]] = {
                (ir_phi, pred_blk)
                for b in self._order
                for p_vid, ir_phi, pred_blk, _, _ in self._block_phi_rewrites.get(b, ())
                if p_vid in active
            }

            active_term_rewrites: set[Block] = {
                tblk
                for b in self._order
                for t_vid, tblk, _, _ in self._block_term_rewrites.get(b, ())
                if t_vid is None or t_vid in active
            }

            active_cut_preds: set[Block] = {
                p_cold for p_cold, cut in self._resumed_cuts.items() if cut.vid in active
            }

            # Build current map: deleted/unreplaced SSA value -> owning active vid
            del_val_owner: dict[Value, VId] = {}
            for vid in active:
                desc = self._descs[vid]
                del_val_owner[desc.alloc_op] = vid

            active_dead_phis: set[Phi] = set()
            for b in self._order:
                for fo in self._block_folds.get(b, ()):
                    if fo.vid is not None and fo.vid in active:
                        if fo.kind == 'delete':
                            del_val_owner[fo.op] = fo.vid

                        elif fo.kind == 'nested_alias':
                            inner_vid = fo.extra[0]
                            if inner_vid in active:
                                del_val_owner[fo.op] = fo.vid

                for dp_vid, _, dp_phi in self._block_dead_phis.get(b, ()):
                    if dp_vid in active:
                        del_val_owner[dp_phi] = dp_vid
                        active_dead_phis.add(dp_phi)

            for cut in self._resumed_cuts.values():
                if cut.vid in active and len(cut.b_join.preds) == 2:
                    del_val_owner[cut.join_phi] = cut.vid
                    active_dead_phis.add(cut.join_phi)

            # Verify every local-backed borrow's backing `StoreLocal`/`SwapLocal` was NOT itself deleted!
            for b_vid in list(active):
                if b_vid in self._vid_borrowed_locals:
                    if any(sop_b in del_val_owner for _, _, sop_b, _, _ in self._vid_borrowed_locals[b_vid]):
                        active.discard(b_vid)
                        plan.aborted_vids.add(b_vid)
                        changed = True

            # Verify no active `ResumedCut`'s `Leave` state references a deleted value owned by an active vid!
            for cut in self._resumed_cuts.values():
                if cut.vid not in active:
                    continue

                cut_st: FrameState | None = None
                c_repl: dict[Value, Value] = {}

                if cut.mode == 'cut' and cut.cut_idx < len(cut.p_cold.ops):
                    cut_st = cut.p_cold.ops[cut.cut_idx].state

                elif cut.leave_op is not None:
                    cut_st = cut.leave_op.state
                    if cut.mode != 'is_none_branch' and cut.p_cold in cut.b_join.preds:
                        c_idx = cut.b_join.preds.index(cut.p_cold)
                        c_repl = {q: q.incoming[c_idx] for q in cut.b_join.phis}

                if cut_st is not None:
                    for sv in cut_st.values():
                        if sv is cut.join_phi and cut.mode != 'cut':
                            continue

                        rsv = c_repl.get(sv, sv)
                        if rsv in del_val_owner:
                            bad_vid = del_val_owner[rsv]

                            if bad_vid in active:
                                active.discard(bad_vid)
                                plan.aborted_vids.add(bad_vid)
                                changed = True

            # Verify pre-existing virtual objects live across a non-cut `Resumed` block are not mutated inside the
            # spliced call (which would leave `rblk` with stale pre-call virtual fields if the interpreter ran it!).
            for rblk, rvid in self._vid_at_resumed:
                if rvid not in active or rblk in active_cut_preds or isinstance(rblk.term, Leave):
                    continue

                mut_blks = self._vid_mutated_blocks.get(rvid)
                if not mut_blks:
                    continue

                # Check if `rvid` was mutated in any block reachable from the `branch` pred's other (spliced) arm
                # and NOT dominating `rblk` (i.e. inside the spliced call itself!).
                mutated_in_splice = any(not self._doms(mb, rblk) for mb in mut_blks)
                if mutated_in_splice:
                    reach_r: set[Block] = {rblk}
                    work_r2: list[Block] = [rblk]
                    while work_r2:
                        cb = work_r2.pop()
                        for sb in cb.successors():
                            if sb not in reach_r:
                                reach_r.add(sb)
                                work_r2.append(sb)

                    used_after_resumed = False
                    for rb in reach_r:
                        if rb in active_cut_preds:
                            continue

                        if any(mr.vid == rvid for mr in self._block_mats.get(rb, ())):
                            used_after_resumed = True
                            break

                        if any(
                            fo.vid == rvid and not isinstance(fo.op, (Close, Release))
                            for fo in self._block_folds.get(rb, ())
                        ):
                            used_after_resumed = True
                            break

                        for sn_r in self._block_snaps.get(rb, ()):
                            if sn_r.rewind_state is not None:
                                continue
                            if (
                                any(v_s == rvid for v_s, _ in sn_r.value_snaps.values()) or
                                any(v_p == rvid for v_p, _, _ in sn_r.pending_locals.values()) or
                                any(v_n == rvid for v_n, _, _ in sn_r.nullable_snaps.values()) or
                                rvid in sn_r.nested_fields
                            ):
                                used_after_resumed = True
                                break

                        if used_after_resumed:
                            break

                    if used_after_resumed:
                        active.discard(rvid)
                        plan.aborted_vids.add(rvid)
                        changed = True

            # Map op -> set of args stripped by an active `strip_release` FoldOp
            stripped_rel_args: dict[Op, set[Value]] = {}
            folded_active_ops: set[Op] = set()

            for b in self._order:
                for fo in self._block_folds.get(b, ()):
                    if fo.kind == 'strip_release':
                        kept_s = {
                            a
                            for a in fo.strip_args
                            if a not in fo.strip_arg_vids or fo.strip_arg_vids[a] in active
                        }
                        if kept_s:
                            stripped_rel_args[fo.op] = kept_s
                            if fo.op.args and fo.op.args[0] in kept_s:
                                # Entire Release will be deleted!
                                folded_active_ops.add(fo.op)

                    elif fo.vid is None or fo.vid in active:
                        folded_active_ops.add(fo.op)

            # Map op / term-block -> SnapshotReq (if any) so we know which `state` values are covered
            snap_by_op: dict[Op, SnapshotReq] = {}
            snap_by_term: dict[Block, SnapshotReq] = {}
            for b in self._order:
                for sn in self._block_snaps.get(b, ()):
                    if sn.op is not None:
                        snap_by_op[sn.op] = sn
                    else:
                        snap_by_term[b] = sn

            active_alloc_set: set[Op] = {self._descs[vid].alloc_op for vid in active}

            # `VirtualRecord(ctor=None)` only materializes `__slots__` offsets, not managed-dict inline values:
            # abort any non-slot `AllocDesc` that still requires a non-rewound `SnapshotReq` on a KEPT op/terminator!
            for vid_ns in list(active):
                desc_ns = self._descs[vid_ns]
                if not (isinstance(desc_ns, AllocDesc) and desc_ns.cls.__dictoffset__ != 0):
                    continue

                needs_non_slot_vr = False
                for b_sn in self._order:
                    if b_sn in active_cut_preds:
                        continue

                    for sn_chk in self._block_snaps.get(b_sn, ()):
                        if sn_chk.rewind_state is not None:
                            continue

                        if (
                            sn_chk.op is not None and
                            (sn_chk.op in folded_active_ops or sn_chk.op in active_alloc_set)
                        ):
                            continue

                        if (
                            any(v_s == vid_ns for v_s, _ in sn_chk.value_snaps.values()) or
                            any(v_p == vid_ns for v_p, _, _ in sn_chk.pending_locals.values()) or
                            any(v_n == vid_ns for v_n, _, _ in sn_chk.nullable_snaps.values()) or
                            vid_ns in sn_chk.nested_fields
                        ):
                            needs_non_slot_vr = True
                            break

                    if needs_non_slot_vr:
                        break

                if needs_non_slot_vr:
                    active.discard(vid_ns)
                    plan.aborted_vids.add(vid_ns)
                    changed = True

            for b in self._order:
                if b in active_cut_preds:
                    # Cut `Resumed` blocks still retain their prefix ops (and cloned `cut.prefix_ops`),
                    # so verify none of those kept ops reference a deleted value!
                    cut = self._resumed_cuts[b]
                    kept_cut_ops = b.ops[:cut.cut_idx] if cut.mode == 'cut' else b.ops

                    for op in kept_cut_ops:
                        if op in active_alloc_set or op in folded_active_ops:
                            continue

                        s_rel = stripped_rel_args.get(op)
                        for ai, a in enumerate(op.args):
                            if s_rel is not None and a in s_rel:
                                continue

                            if a in del_val_owner and (op, ai) not in rewritten_arg_pairs:
                                bad_vid = del_val_owner[a]
                                if bad_vid in active:
                                    active.discard(bad_vid)
                                    plan.aborted_vids.add(bad_vid)
                                    changed = True

                        if op.state is not None:
                            sn_op = snap_by_op.get(op)
                            eff_op_st = (
                                sn_op.rewind_state
                                if (sn_op is not None and sn_op.rewind_state is not None) else op.state
                            )

                            for sv in eff_op_st.values():
                                if sv in del_val_owner:
                                    bad_vid = del_val_owner[sv]
                                    if bad_vid not in active:
                                        continue

                                    covered = (
                                        sn_op is not None and (
                                            sv in sn_op.value_snaps or
                                            sv in sn_op.nullable_snaps or
                                            sv in sn_op.escaped_val_repl or
                                            sv in sn_op.strip_drops
                                        )
                                    )

                                    if not covered:
                                        active.discard(bad_vid)
                                        plan.aborted_vids.add(bad_vid)
                                        changed = True

                    if cut.prefix_ops and b in cut.b_join.preds:
                        c_idx_p = cut.b_join.preds.index(b)
                        c_repl_p: dict[Value, Value] = {q: q.incoming[c_idx_p] for q in cut.b_join.phis}

                        for pop in cut.prefix_ops:
                            for a in pop.args:
                                ra = c_repl_p.get(a, a)
                                if ra in del_val_owner:
                                    bad_vid = del_val_owner[ra]
                                    if bad_vid in active:
                                        active.discard(bad_vid)
                                        plan.aborted_vids.add(bad_vid)
                                        changed = True

                            if pop.state is not None:
                                for sv in pop.state.values():
                                    rsv = c_repl_p.get(sv, sv)
                                    if rsv in del_val_owner:
                                        bad_vid = del_val_owner[rsv]
                                        if bad_vid in active:
                                            active.discard(bad_vid)
                                            plan.aborted_vids.add(bad_vid)
                                            changed = True
                    continue

                # Check kept IR Phis on `b`
                for phi in b.phis:
                    if phi in active_dead_phis:
                        continue

                    for pi, p_in in enumerate(b.preds):
                        if p_in in active_cut_preds or (phi, p_in) in active_phi_rewrites:
                            continue

                        inc_v = phi.incoming[pi]
                        if inc_v in del_val_owner:
                            bad_vid = del_val_owner[inc_v]
                            if bad_vid in active:
                                active.discard(bad_vid)
                                plan.aborted_vids.add(bad_vid)
                                changed = True

                for op in b.ops:
                    if op in active_alloc_set or op in folded_active_ops:
                        continue

                    s_rel = stripped_rel_args.get(op)
                    for ai, a in enumerate(op.args):
                        if s_rel is not None and a in s_rel:
                            continue

                        if a in del_val_owner and (op, ai) not in rewritten_arg_pairs:
                            bad_vid = del_val_owner[a]
                            if bad_vid in active:
                                active.discard(bad_vid)
                                plan.aborted_vids.add(bad_vid)
                                changed = True

                    # Check effective `op.state` (using `rewind_state` if rewound!) for uncovered references!
                    if op.state is not None:
                        sn_op = snap_by_op.get(op)
                        eff_op_st = (
                            sn_op.rewind_state
                            if (sn_op is not None and sn_op.rewind_state is not None) else op.state
                        )

                        for sv in eff_op_st.values():
                            if sv in del_val_owner:
                                bad_vid = del_val_owner[sv]
                                if bad_vid not in active:
                                    continue

                                covered = (
                                    sn_op is not None and (
                                        sv in sn_op.value_snaps or
                                        sv in sn_op.nullable_snaps or
                                        sv in sn_op.escaped_val_repl or
                                        sv in sn_op.strip_drops
                                    )
                                )

                                if not covered:
                                    active.discard(bad_vid)
                                    plan.aborted_vids.add(bad_vid)
                                    changed = True

                # Check kept terminator non-state operands & `term.state`!
                term = b.term
                if term is not None:
                    if b not in active_term_rewrites:
                        if isinstance(term, Return):
                            term_val_ops: tuple[Value, ...] = (term.value,)
                        elif isinstance(term, Branch):
                            term_val_ops = (term.cond,)
                        else:
                            term_val_ops = ()

                        for tv in term_val_ops:
                            if tv in del_val_owner:
                                bad_vid = del_val_owner[tv]
                                if bad_vid in active:
                                    active.discard(bad_vid)
                                    plan.aborted_vids.add(bad_vid)
                                    changed = True

                    tstate = term_state_of(term)
                    if tstate is not None:
                        sn_t = snap_by_term.get(b)
                        eff_t_st = sn_t.rewind_state if (sn_t is not None and sn_t.rewind_state is not None) else tstate

                        for sv in eff_t_st.values():
                            if sv in del_val_owner:
                                bad_vid = del_val_owner[sv]
                                if bad_vid not in active:
                                    continue

                                covered_t = (
                                    sn_t is not None and
                                    (
                                        sv in sn_t.value_snaps or
                                        sv in sn_t.nullable_snaps or
                                        sv in sn_t.escaped_val_repl or
                                        sv in sn_t.strip_drops
                                    )
                                )
                                if not covered_t:
                                    active.discard(bad_vid)
                                    plan.aborted_vids.add(bad_vid)
                                    changed = True

                # If any SnapshotReq for an active vid references an aborted nested vid, abort outer vid
                for snap in self._block_snaps.get(b, ()):
                    for vid, fields in snap.value_snaps.values():
                        if vid in active:
                            for sl in fields.values():
                                if sl.vid is not None and sl.vid not in active:
                                    active.discard(vid)
                                    plan.aborted_vids.add(vid)
                                    changed = True

                    for vid, fields, _ in snap.pending_locals.values():
                        if vid in active:
                            for sl in fields.values():
                                if sl.vid is not None and sl.vid not in active:
                                    active.discard(vid)
                                    plan.aborted_vids.add(vid)
                                    changed = True

                    for vid, _, fields in snap.nullable_snaps.values():
                        if vid in active:
                            for sl in fields.values():
                                if sl.vid is not None and sl.vid not in active:
                                    active.discard(vid)
                                    plan.aborted_vids.add(vid)
                                    changed = True

        plan.active_vids = active
        if not active:
            return plan

        def _filter_snap(sn: SnapshotReq) -> SnapshotReq | None:
            vsnaps = {k: v for k, v in sn.value_snaps.items() if v[0] in active}
            plocs = {k: v for k, v in sn.pending_locals.items() if v[0] in active}
            nsnaps = {k: v for k, v in sn.nullable_snaps.items() if v[0] in active}
            nfields = {k: v for k, v in sn.nested_fields.items() if k in active}
            sdrops = {
                v for v in sn.strip_drops
                if v not in sn.strip_drop_vids or sn.strip_drop_vids[v] in active
            }
            erepl = {
                k: v for k, v in sn.escaped_val_repl.items()
                if (
                    (k not in sn.escaped_val_vids or sn.escaped_val_vids[k] in active) and
                    (
                        (v not in self._placeholders) or
                        (isinstance(ph_o := self._placeholders[v], MatRequest) and ph_o.vid in active) or
                        (isinstance(ph_o, SyntheticPhi) and (ph_o.vid is None or ph_o.vid in active))
                    )
                )
            }

            if vsnaps or plocs or nsnaps or erepl or sdrops or sn.rewind_state is not None:
                return SnapshotReq(
                    block=sn.block,
                    op=sn.op,
                    value_snaps=vsnaps,
                    pending_locals=plocs,
                    nullable_snaps=nsnaps,
                    nested_fields=nfields,
                    escaped_val_repl=erepl,
                    rewind_state=sn.rewind_state,
                    extra_drops=sn.extra_drops,
                    strip_drops=sdrops,
                )

            return None

        # Assemble effects in RPO order, filtering to active vids only
        for b in self._order:
            for sp in self._block_phis.get(b, ()):
                if sp.vid is None or sp.vid in active:
                    plan.synth_phis.append(sp)

            for mr in self._block_mats.get(b, ()):
                if mr.vid in active:
                    if mr.mat_snap is not None:
                        mr.mat_snap = _filter_snap(mr.mat_snap)
                    plan.mat_requests.append(mr)

            for fo in self._block_folds.get(b, ()):
                if fo.kind == 'strip_release':
                    kept_strip = {
                        a for a in fo.strip_args
                        if a not in fo.strip_arg_vids or fo.strip_arg_vids[a] in active
                    }

                    if kept_strip:
                        plan.folds.append(FoldOp(
                            block=fo.block,
                            op=fo.op,
                            kind='strip_release',
                            vid=fo.vid,
                            strip_args=kept_strip,
                        ))

                elif fo.vid is None or fo.vid in active:
                    plan.folds.append(fo)

            for sn in self._block_snaps.get(b, ()):
                fsn = _filter_snap(sn)
                if fsn is not None:
                    plan.snapshots.append(fsn)

            for cap in self._block_captures.get(b, ()):
                if cap[0] in active:
                    plan.field_captures.append(cap)

            for rel in self._block_releases.get(b, ()):
                if rel[0] in active:
                    plan.field_releases.append(rel)

            for ar in self._block_arg_rewrites.get(b, ()):
                if ar[0] is None or ar[0] in active:
                    plan.op_arg_rewrites.append(ar)

            for tr in self._block_term_rewrites.get(b, ()):
                if tr[0] is None or tr[0] in active:
                    plan.term_val_rewrites.append(tr)

            for pr in self._block_phi_rewrites.get(b, ()):
                if pr[0] in active:
                    plan.phi_inc_rewrites.append(pr)

            for dp in self._block_dead_phis.get(b, ()):
                if dp[0] in active:
                    plan.dead_ir_phis.append(dp)

        for cut in self._resumed_cuts.values():
            if cut.vid in active:
                plan.resumed_cuts.append(cut)

        return plan


def analyze_graph(graph: Graph) -> PeaPlan:
    return _Analyzer(graph).run()
