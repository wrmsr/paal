"""Intra-block abstract transfer functions, folding, materialization, and snapshot planning for PEA."""
import typing as ta

from ....ir.graphs import Block
from ....ir.graphs import Branch
from ....ir.graphs import ForIter
from ....ir.graphs import Jump
from ....ir.graphs import Leave
from ....ir.graphs import Raise
from ....ir.graphs import Return
from ....ir.graphs import Send
from ....ir.graphs import Yield
from ....ir.ops import BackEdge
from ....ir.ops import BoolNot
from ....ir.ops import BoxBool
from ....ir.ops import BoxFloat
from ....ir.ops import BoxInt
from ....ir.ops import CallRecord
from ....ir.ops import CheckBreaker
from ....ir.ops import Const
from ....ir.ops import DeleteField
from ....ir.ops import DictPop
from ....ir.ops import Dup
from ....ir.ops import ListAppend
from ....ir.ops import ListExtend
from ....ir.ops import ListReversePrefix
from ....ir.ops import LoadField
from ....ir.ops import LoadLocal
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import Resumed
from ....ir.ops import StoreDictItem
from ....ir.ops import StoreField
from ....ir.ops import StoreListInt
from ....ir.ops import StoreListSlice
from ....ir.ops import StoreMember
from ....ir.ops import UnpackItem
from ....ir.optraits import INIT_PURE_OPS
from ....ir.optraits import VIRTUAL_LOOP_ITER_SET
from ....ir.reps import Rep
from ....ir.states import CalleeFrame
from ....ir.states import FrameState
from ....ir.values import Phi
from ....ir.values import Value
from ....matching import CompiledMatcher
from ....matching import RuleSet
from ....matching import compile_matcher
from ...guards import is_non_clobbering
from ...refcounts.common import strip_dup_cached
from ..common import is_cold_state_op
from ..common import is_pending_safe_call
from ..common import state_has_ctor_inst
from ..common import term_state_of
from ..common import val_guaranteed_nofin
from .cfgindex import PeaCfgIndex
from .cfgindex import make_placeholder
from .effectlog import PeaEffectLog
from .effects import FoldOp
from .effects import MatRequest
from .effects import SnapshotReq
from .effects import SyntheticPhi
from .model import AllocDesc
from .model import DictDesc
from .model import FieldKey
from .model import FieldSlot
from .model import ListDesc
from .model import ObjectDesc
from .model import ObjState
from .model import RecordDesc
from .model import TupleDesc
from .model import VId
from .model import VirtualState
from .model import make_field_slot
from .stepcommon import HANDLED
from .stepcommon import PeaStepCtx
from .stepcommon import PeaStepResult
from .steprules import default_pea_step_matcher
from .tracker import PeaEscapeTracker
from .vtable import VirtualObjectTable


##


_LIST_MUT_OPS = (ListAppend, ListExtend, ListReversePrefix, StoreListInt, StoreListSlice)
_DICT_MUT_OPS = (StoreDictItem, DictPop)


class _Stepper:
    """Intra-block stepping, folding, materialization, and snapshot collaborator for PEA."""

    def __init__(
            self,
            cfg: PeaCfgIndex,
            vtable: VirtualObjectTable,
            tracker: PeaEscapeTracker,
            effects: PeaEffectLog,
            *,
            rules: RuleSet[PeaStepCtx, PeaStepResult] | None = None,
            matcher: CompiledMatcher[PeaStepCtx, PeaStepResult] | None = None,
    ) -> None:
        super().__init__()

        self._cfg = cfg
        self._vtable = vtable
        self._tracker = tracker
        self._effects = effects
        if matcher is not None:
            cm = matcher
        elif rules is not None:
            cm = compile_matcher(rules)
        else:
            cm = default_pea_step_matcher()
        self._step_table: ta.Mapping[type, ta.Callable[..., PeaStepResult | None]] = cm.table
        self._step_fallback_fn: ta.Callable[..., PeaStepResult | None] | None = cm.fallback

    ##
    # Intra-block transfer function

    def analyze_block(self, blk: Block, st: VirtualState) -> None:
        self._effects.in_states[blk] = st.clone()
        ctx = PeaStepCtx(self, self._cfg, self._vtable, self._tracker, self._effects, blk, st)

        for op in blk.ops:
            self._step_op(ctx, op)

        self._step_term(blk, st)
        self._effects.out_states[blk] = st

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
        if isinstance(v, (Const, Null, BoxBool)) or v in self._cfg.unmod_param_vals:
            return True
        if val_guaranteed_nofin(v, self._vtable.nofin_cache):
            return True
        seen = _seen if _seen is not None else set()
        if v in seen:
            return True
        seen.add(v)
        if v in st.read_origin:
            return self._val_is_nofin_or_param(st.read_origin[v], st, seen)
        if isinstance(v, Dup):
            return self._val_is_nofin_or_param(strip_dup_cached(v, self._vtable.dup_base_cache), st, seen)
        if isinstance(v, LoadField) and v.args and v.args[0] in self._cfg.frozen_unmod_params:
            gblk = self._cfg.frozen_unmod_params[v.args[0]]
            vblk = self._cfg.def_block.get(v)
            if vblk is not None and self._cfg.doms(gblk, vblk):
                return True
        if isinstance(v, Phi) and v.incoming:
            return all(self._val_is_nofin_or_param(inc_v, st, seen) for inc_v in v.incoming)
        ph_o = self._effects.placeholders.get(v)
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

        cfg = self._cfg
        tr = self._tracker
        eff = self._effects

        if raw_val in st.unboxed_loads:
            raw_scalar, src_vid = st.unboxed_loads[raw_val]
            if src_vid != vid:
                tr.coupled_vids.append((vid, (src_vid,)))

            if stolen and isinstance(raw_val, Op):
                tr.stolen_scalar_box_loads.add((vid, raw_val))

            return FieldSlot(
                val=raw_scalar,
                owned=False,
                stolen_from_alloc=stolen,
                meta=meta,
            )

        if raw_val in st.aliases:
            a_ost = st.objects.get(st.aliases[raw_val])
            if (
                    a_ost is not None and
                    a_ost.kind == 'escaped' and
                    (a_ost.mat_val is None or a_ost.mat_val.number >= 0)
            ):
                # Already a real heap SSA value on all paths (not virtual); capture as a normal REF so `vid`
                # never couples its virtualization to an already-escaped container.
                real_v = a_ost.mat_val if a_ost.mat_val is not None else raw_val
                slot = make_field_slot(real_v, {}, stolen_from_alloc=stolen, meta=meta)
            else:
                slot = make_field_slot(raw_val, st.aliases, stolen_from_alloc=stolen, meta=meta)
        else:
            slot = make_field_slot(raw_val, st.aliases, stolen_from_alloc=stolen, meta=meta)
        if slot.boxed_from is not None:
            tr.unwrapped_boxes.setdefault(vid, []).append((blk, slot.boxed_from))
            return slot
        if slot.vid is not None:
            if slot.vid != vid:
                # Couple outer `vid` to nested `slot.vid`: if `slot.vid` aborts during finalize while `vid` stays
                # active, a non-stolen capture would lack a `Dup` (letting a later `Release(raw_val)` free `raw_val`
                # before `nested_alias` reads or `VirtualTuple` snapshots!), and a stolen finalizable capture could
                # reorder `__del__`. Cascading triggers Round 2 with `slot.vid` skipped so the exact non-virtual
                # capture path runs (or fails closed if `max_rounds` is hit).
                tr.coupled_vids.append((vid, (slot.vid,)))
            if stolen:
                in_ost = st.objects.get(slot.vid)
                if in_ost is not None and in_ost.kind in ('virtual', 'half_virtual'):
                    in_ost.live_refs.discard(raw_val)
                # If nested `slot.vid` ends up aborted while outer `vid` stays active, deleting outer `op`
                # leaves `raw_val` with 1 stolen ref that `commit.py` must close via `_owned_captures`!
                eff.block_captures[blk].append((vid, blk, op, raw_val, raw_val))
            return slot
        v = slot.val
        if v.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL):
            return slot
        if isinstance(v, (Const, Null, BoxBool)) or v in cfg.unmod_param_vals:
            return slot
        # Check if `v` is backed by a frame local (`StoreLocal`/`SwapLocal`) that is never overwritten between `sop_b`
        # and `op` (and verified in `_finalize_plan` not to be overwritten while `vid` remains virtual!).
        if not stolen and not cfg.has_local_touch_generic and v in cfg.local_backed_vals:
            lidx_b, sblk_b, sop_b = cfg.local_backed_vals[v]
            if cfg.doms(sblk_b, blk) and (sblk_b is not blk or cfg.op_idx[sop_b] < cfg.op_idx[op]):
                if cfg.local_write_counts.get(lidx_b, 0) == 1 and not cfg.block_loops.get(sblk_b):
                    tr.vid_borrowed_locals.setdefault(vid, []).append((lidx_b, sblk_b, sop_b, blk, op))
                    return slot
                if cfg.local_intact_between(lidx_b, sblk_b, sop_b, blk, op):
                    blk_lps = cfg.block_loops.get(blk, set())
                    sblk_lps = cfg.block_loops.get(sblk_b, set())
                    if any(
                        cfg.local_write_blocks.get(lidx_b, set()).isdisjoint(cfg.loops_raw[lh])
                        for lh in blk_lps - sblk_lps
                    ):
                        tr.vid_borrowed_locals.setdefault(vid, []).append((lidx_b, sblk_b, sop_b, blk, op))
                        return slot
        # Locally-created heap REF: if not guaranteed no-finalizer/param, allow ONLY for single-block non-escaping
        # objects whose death `Release(vid)`/`Close(vid)` will release the captured ref at the exact original site!
        is_dtor = not self._val_is_nofin_or_param(v, st)
        if stolen:
            # Original deleted op stole 1 owned ref from `v` -> register `v` directly (zero extra Dup!)
            eff.block_captures[blk].append((vid, blk, op, v, v))
            slot.owned = True
            if is_dtor:
                tr.vid_dtor_caps.setdefault(vid, []).append(v)
                tr.dtor_cap_owners.setdefault(v, set()).add(vid)
            return slot

        # Borrowed ref that might be Closed/Released while `vid` lives -> emit Dup capture at `op`!
        cap_ph = make_placeholder(Rep.REF, v.type)
        cfg.record_placeholder_def(cap_ph, blk)
        eff.block_captures[blk].append((vid, blk, op, v, cap_ph))
        if is_dtor:
            tr.vid_dtor_caps.setdefault(vid, []).append(cap_ph)
            tr.dtor_cap_owners.setdefault(cap_ph, set()).add(vid)
        return FieldSlot(val=cap_ph, owned=True, meta=meta)

    @staticmethod
    def _is_uncond_from_alloc(alloc_blk: Block, cur_blk: Block) -> bool:
        """True if every normal non-deopting path from `alloc_blk` necessarily reaches `cur_blk`."""

        seen: set[Block] = set()
        b = cur_blk
        while b is not alloc_blk:
            if b in seen or len(b.preds) != 1:
                return False
            seen.add(b)
            p = b.preds[0]
            if isinstance(p.term, Jump) and p.term.target is b:
                b = p

            elif isinstance(p.term, Branch):
                other = p.term.orelse if p.term.then is b else p.term.then
                if isinstance(other.term, Leave) and not any(isinstance(o, BackEdge) for o in other.ops):
                    b = p
                else:
                    return False

            else:
                return False

        return True

    def _step_op(self, ctx: PeaStepCtx, op: Op) -> None:
        blk = ctx.blk
        st = ctx.st

        # 0. Consume `UnpackItem` immediately following a folded `UnpackList` on a virtual `ListDesc`.
        if st.pending_unpack is not None:
            if type(op) is UnpackItem:
                u_vid, u_slots = st.pending_unpack
                if 0 <= op.index < len(u_slots):
                    self._emit_slot_read_fold(blk, op, u_vid, u_slots[op.index], st, is_borrowed_read=False)
                    return
            st.pending_unpack = None

        # 1. Dispatch via the compiled O(1) PEA step table (allocs, lifecycle, locals, guards, reads, writes, tuple2).
        rule = self._step_table.get(type(op))
        if rule is not None:
            if rule(ctx, op) is HANDLED:
                return
        elif self._step_fallback_fn is not None and self._step_fallback_fn(ctx, op) is HANDLED:
            return

        # 2. Remaining / unhandled ops: escape virtual operands, update clobber/rewind state, and record snapshots.
        self._step_unhandled(blk, op, st)

    def _step_unhandled(self, blk: Block, op: Op, st: VirtualState) -> None:
        eff = self._effects
        tr = self._tracker
        for ai, a in enumerate(op.args):
            if a in st.aliases:
                vid = st.aliases[a]
                ost = st.objects.get(vid)
                if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                    self._escape_at_op(vid, blk, op, st)
                    ost = st.objects.get(vid)
                if ost is not None and ost.kind == 'escaped' and ost.mat_val is not None:
                    eff.block_arg_rewrites[blk].append((vid, op, ai, ost.mat_val))
            elif a in st.nullables:
                tr.never_virtual_vids.add(st.nullables[a].vid)
            elif a in st.folded_vals:
                fv, fvid = st.folded_vals[a]
                eff.block_arg_rewrites[blk].append((fvid, op, ai, fv))

        # Update `init_rewind_clean` for any active `AllocDesc`.
        op_tp = type(op)
        is_clean_init_op = (
            op_tp in INIT_PURE_OPS and
            (
                op.rep is not Rep.REF or
                op_tp in (Const, Null, BoxBool, BoxInt, BoxFloat, Dup) or
                (op_tp is LoadLocal and op.state is None)
            )
        )
        if not is_clean_init_op:
            for ost in st.objects.values():
                if ost.init_rewind_clean:
                    ost.init_rewind_clean = False

        # Check clobbering effect on escaped/half_virtual objects' known fields and pending virtual locals.
        is_pure_safe = (
            is_non_clobbering(op) or
            op_tp in (Resumed, BackEdge, CheckBreaker) or
            (isinstance(op, CallRecord) and op.pure) or
            (isinstance(op, Release) and not op.observed and op.quiet)
        )
        if not is_pure_safe:
            self._handle_clobbering_op(blk, op, st)
        elif (isinstance(op, StoreField) and not op.fresh) or isinstance(op, (StoreMember, DeleteField)):
            self._clobber_mutable_objects(st, (AllocDesc, RecordDesc))
        elif isinstance(op, _LIST_MUT_OPS):
            self._clobber_mutable_objects(st, (ListDesc,))
        elif isinstance(op, _DICT_MUT_OPS):
            self._clobber_mutable_objects(st, (DictDesc,))

        self._record_state_snapshot(blk, op, st)

    def _clobber_mutable_objects(
            self,
            st: VirtualState,
            desc_types: tuple[type[ObjectDesc], ...] | None = None,
    ) -> None:
        for vid, ost in list(st.objects.items()):
            if isinstance(ost.desc, TupleDesc):
                continue
            if desc_types is not None and not isinstance(ost.desc, desc_types):
                continue
            if ost.kind == 'escaped':
                ost.clobbered = True
                ost.fields = None
            elif ost.kind == 'half_virtual':
                self._materialize_half_virtual(vid, ost, st)

    def _handle_clobbering_op(self, blk: Block, op: Op, st: VirtualState) -> None:
        cfg = self._cfg
        tr = self._tracker
        # Escaped and half-virtual mutable objects may be mutated by arbitrary calls / non-quiet finalizers.
        self._clobber_mutable_objects(st)

        # Non-observed `Release` always flushes `state.pending` on its slow path and closes any materialized
        # stack virtuals; other ops are allowed when `is_pending_safe_call` classifies them as `'fl'` (anywhere)
        # or `'framed'` (cold block, locals only - framed `sync` would re-materialize stack virtuals on every hit).
        if isinstance(op, Release) and not op.observed:
            return

        if is_pending_safe_call(op, allow_framed=False) is not None:
            return

        if op.state is not None and op.state.callee is None:
            self._escape_stack_virtuals(blk, op, op.state, st)

        if not st.locals_:
            return

        can_framed_here = (
            blk not in cfg.hot_dom and
            is_pending_safe_call(op, allow_framed=True) == 'framed'
        )
        blk_loops = cfg.block_loops.get(blk, set())
        for lidx, lb in cfg.iter_live_virtual_locals(op.state, st.locals_):
            if lidx not in st.locals_:
                continue
            if lb.vid is not None:
                ost_l = st.objects.get(lb.vid)
                if ost_l is not None and ost_l.kind in ('virtual', 'half_virtual'):
                    alloc_loops = cfg.block_loops.get(ost_l.desc.alloc_block, set())
                    if can_framed_here and (not blk_loops or blk_loops <= alloc_loops):
                        continue

                    if ost_l.kind == 'half_virtual':
                        self._materialize_half_virtual(lb.vid, ost_l, st)
                        continue

                    bound_entries = [(li, lb_i) for li, lb_i in st.locals_.items() if lb_i.vid == lb.vid]
                    if any(lb_i.live_flag is not None for _, lb_i in bound_entries):
                        tr.never_virtual_vids.add(lb.vid)
                        for li, _ in bound_entries:
                            st.locals_.pop(li, None)
                        continue

                    bound_locs = tuple(sorted(li for li, _ in bound_entries))
                    self.materialize_object(lb.vid, blk, op, st, state=op.state, into_locals=bound_locs)
                    for li in bound_locs:
                        st.locals_.pop(li, None)
                        st.slot_has_real.add(li)
            elif lb.nullable is not None:
                if can_framed_here and not blk_loops:
                    continue
                tr.never_virtual_vids.add(lb.nullable.vid)
                st.locals_.pop(lidx, None)

    def _emit_slot_read_fold(
            self,
            blk: Block,
            op: Op,
            vid: VId,
            slot: FieldSlot,
            st: VirtualState,
            *,
            is_borrowed_read: bool,
    ) -> bool:
        self._tracker.folded_vids.add(vid)
        eff = self._effects

        # Nested virtual object! Propagate alias with zero allocation; if inner `slot.vid` ends up aborted during
        # finalize while outer `vid` stays active, `nested_alias` degrades cleanly to `replace_val` / `load_ref`!
        if slot.vid is not None:
            inner_ost = st.objects.get(slot.vid)

            if inner_ost is not None and inner_ost.kind in ('virtual', 'half_virtual'):
                st.aliases[op] = slot.vid
                if not is_borrowed_read:
                    inner_ost.live_refs.add(op)
                eff.block_folds[blk].append(FoldOp(
                    block=blk,
                    op=op,
                    kind='nested_alias',
                    vid=vid,
                    val=slot.val,
                    extra=(slot.vid, is_borrowed_read),
                ))
                return True

            if inner_ost is not None and inner_ost.mat_val is not None:
                eff.block_folds[blk].append(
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
                eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=vid, val=slot.val))
                return True
            return False

        # `op.rep is Rep.REF` (`LoadField` / `TupleItem` / `LoadTupleItem` / `Item` / `DictItem` / `DictGet`)
        if slot.val.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL):
            st.unboxed_loads[op] = (slot.val, vid)
            eff.block_folds[blk].append(
                FoldOp(block=blk, op=op, kind='load_scalar_box', vid=vid, val=slot.val, extra=is_borrowed_read),
            )
            return True

        st.read_origin[op] = slot.val
        eff.block_folds[blk].append(
            FoldOp(
                block=blk,
                op=op,
                kind='replace_val' if is_borrowed_read else 'load_ref',
                vid=vid,
                val=slot.val,
            ),
        )
        return True

    def _step_term(self, blk: Block, st: VirtualState) -> None:
        term = blk.term
        if term is None:
            return

        eff = self._effects
        tr = self._tracker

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
                        eff.block_term_rewrites[blk].append((vid, blk, ost.mat_val, True))
                elif ost is not None and ost.kind == 'escaped' and ost.mat_val is not None:
                    eff.block_term_rewrites[blk].append((vid, blk, ost.mat_val, None))
            elif v in st.nullables:
                tr.never_virtual_vids.add(st.nullables[v].vid)
            elif v in st.folded_vals:
                fv_r, fvid_r = st.folded_vals[v]
                eff.block_term_rewrites[blk].append((fvid_r, blk, fv_r, False))
            return

        if isinstance(term, Branch):
            c = term.cond
            if c in st.folded_vals:
                fv_b, fvid_b = st.folded_vals[c]
                eff.block_term_rewrites[blk].append((fvid_b, blk, fv_b, None))
            elif c in st.aliases:
                vid = st.aliases[c]
                ost = st.objects.get(vid)
                if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                    self._escape_at_term(vid, blk, st)
                    ost = st.objects.get(vid)
                if ost is not None and ost.kind == 'escaped' and ost.mat_val is not None:
                    eff.block_term_rewrites[blk].append((vid, blk, ost.mat_val, None))
            return

        if isinstance(term, (Yield, Send)):
            # Generators/coroutines suspend the entire frame: materialize all virtual locals & values
            for lidx, lb in list(st.locals_.items()):
                if lidx not in st.locals_:
                    continue
                if lb.vid is not None:
                    ost = st.objects.get(lb.vid)
                    if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                        if ost.kind == 'half_virtual':
                            self._materialize_half_virtual(lb.vid, ost, st)
                            continue
                        bound_entries = [(li, lb_i) for li, lb_i in st.locals_.items() if lb_i.vid == lb.vid]
                        if any(lb_i.live_flag is not None for _, lb_i in bound_entries):
                            tr.never_virtual_vids.add(lb.vid)
                            for li, _ in bound_entries:
                                st.locals_.pop(li, None)
                            continue
                        bound_locs = tuple(sorted(li for li, _ in bound_entries))
                        self.materialize_object(lb.vid, blk, None, st, state=term.state, into_locals=bound_locs)
                        for li in bound_locs:
                            st.locals_.pop(li, None)
                            st.slot_has_real.add(li)
                elif lb.nullable is not None:
                    tr.never_virtual_vids.add(lb.nullable.vid)
                    st.locals_.pop(lidx, None)
            if isinstance(term, Send):
                for a in term.operands():
                    if a in st.aliases:
                        vid = st.aliases[a]
                        ost_s = st.objects.get(vid)
                        if ost_s is not None and ost_s.kind == 'half_virtual':
                            self._materialize_half_virtual(vid, ost_s, st)
                        elif ost_s is not None and ost_s.kind == 'virtual':
                            self.materialize_object(vid, blk, None, st, state=term.state)
            self._escape_stack_virtuals(blk, None, term.state, st)
            self._record_term_snapshot(blk, st)
            return

        if isinstance(term, ForIter):
            if (
                term.state.callee is None and
                (
                    len(term.state.stack) < 2 or
                    type(term.state.stack[-2].value) not in VIRTUAL_LOOP_ITER_SET
                )
            ):
                self._escape_stack_virtuals(blk, None, term.state, st)
            self._record_term_snapshot(blk, st)
            return

        if isinstance(term, (Leave, Raise)):
            self._record_term_snapshot(blk, st)

    ##
    # Materialization & cold FrameState snapshots

    def _escape_at_op(self, vid: VId, blk: Block, op: Op, st: VirtualState) -> None:
        tr = self._tracker
        ost = st.objects.get(vid)
        if ost is None or ost.kind == 'escaped':
            return
        if ost.kind == 'half_virtual':
            self._materialize_half_virtual(vid, ost, st)
            return
        # If escaping inside its own defining block right after allocation with zero folds so far,
        # record so we can skip pointless churn during finalize if no other path stayed virtual!
        if blk is ost.desc.alloc_block and vid not in tr.folded_vids:
            tr.escaped_at_def_only[vid] = True

        # Check if any live local holds `vid` - if so, write materialized object into that local too
        # so `f_locals[idx] is escaped_obj` holds even on later deopt! Reject conditional (`live_flag`) locals
        # since an unconditional `StoreLocal` here would clobber the real object when `live_flag == False`.
        bound_entries = [(idx, lb) for idx, lb in st.locals_.items() if lb.vid == vid]
        if any(lb.live_flag is not None for _, lb in bound_entries):
            tr.never_virtual_vids.add(vid)
            return

        bound_locals = tuple(sorted(idx for idx, _ in bound_entries))
        self.materialize_object(vid, blk, op, st, state=op.state, into_locals=bound_locals)
        for idx in bound_locals:
            st.locals_.pop(idx, None)
            st.slot_has_real.add(idx)

    def _escape_stack_virtuals(
            self,
            blk: Block,
            op: Op | None,
            state: FrameState,
            st: VirtualState,
    ) -> None:
        for entry in state.stack:
            if entry.local is not None:
                continue
            v = entry.value
            if v in st.aliases:
                vid = st.aliases[v]
                if op is not None:
                    self._escape_at_op(vid, blk, op, st)
                else:
                    self._escape_at_term(vid, blk, st, state=state)
            elif v in st.nullables:
                self._tracker.never_virtual_vids.add(st.nullables[v].vid)

    def _escape_at_term(
            self,
            vid: VId,
            blk: Block,
            st: VirtualState,
            *,
            state: FrameState | None = None,
    ) -> None:
        tr = self._tracker
        ost = st.objects.get(vid)
        if ost is None or ost.kind == 'escaped':
            return
        if ost.kind == 'half_virtual':
            self._materialize_half_virtual(vid, ost, st)
            return
        if blk is ost.desc.alloc_block and vid not in tr.folded_vids:
            tr.escaped_at_def_only[vid] = True

        if isinstance(blk.term, Return):
            bound_locals: tuple[int, ...] = ()
        else:
            bound_entries = [(idx, lb) for idx, lb in st.locals_.items() if lb.vid == vid]
            if any(lb.live_flag is not None for _, lb in bound_entries):
                tr.never_virtual_vids.add(vid)
                return
            bound_locals = tuple(sorted(idx for idx, _ in bound_entries))

        self.materialize_object(vid, blk, None, st, state=state, into_locals=bound_locals)
        for idx in bound_locals:
            st.locals_.pop(idx, None)
            st.slot_has_real.add(idx)

    def _materialize_half_virtual(self, vid: VId, ost: ObjState, st: VirtualState) -> None:
        """
        Reject a `half_virtual` merge that ended up needing downstream materialization/writes/local flushes.

        Recording `(alloc_op, merge_block)` in `rejected_half_virtual` causes `analyze_graph` to re-run cleanly
        and materialize `vid` on `merge_block`'s incoming virtual edges BEFORE stepping `merge_block`, ensuring
        zero stale `pending_locals` snapshots or conditional `StoreLocal` clobbers in intervening blocks.
        """

        if ost.merge_block is not None:
            self._vtable.rejected_half_virtual.add((ost.desc.alloc_op, ost.merge_block))
        self._tracker.never_virtual_vids.add(vid)
        ost.kind = 'escaped'
        ost.clobbered = True
        ost.fields = None
        for idx, lb in list(st.locals_.items()):
            if lb.vid == vid:
                st.locals_.pop(idx, None)

    def materialize_on_preds(
            self,
            vid: VId,
            preds: list[Block],
            target_blk: Block,
            merged: VirtualState,
    ) -> None:
        """
        Materialize `vid` on every predecessor in `preds` where it is still virtual, writing each predecessor's
        own bound locals (`into_locals`) on that edge and merging into an `escaped` `ObjState` at `target_blk`.
        """

        vt = self._vtable
        tr = self._tracker
        eff = self._effects
        inc_pairs: list[tuple[Block, Value]] = []
        desc = vt.descs[vid]
        materialized_locals: set[int] = set()

        for p in preds:
            pst = eff.edge_out_state(p, target_blk)
            post = pst.objects.get(vid)
            if post is None:
                tr.never_virtual_vids.add(vid)
                return

            if post.kind == 'escaped' and post.mat_val is not None:
                inc_pairs.append((p, post.mat_val))

            elif post.kind == 'virtual':
                p_entries = [(li, lb) for li, lb in pst.locals_.items() if lb.vid == vid]
                if any(lb.live_flag is not None for _, lb in p_entries):
                    tr.never_virtual_vids.add(vid)
                    return

                p_locs = tuple(sorted(li for li, _ in p_entries))
                mval = self.materialize_object(
                    vid,
                    p,
                    None,
                    pst,
                    state=None,
                    into_locals=p_locs,
                    is_edge_mat=True,
                    edge_target=target_blk,
                )
                for li in p_locs:
                    pst.locals_.pop(li, None)
                    pst.slot_has_real.add(li)
                    materialized_locals.add(li)
                inc_pairs.append((p, mval))

            else:
                if post.kind == 'half_virtual' and post.merge_block is not None:
                    vt.rejected_half_virtual.add((desc.alloc_op, post.merge_block))
                tr.never_virtual_vids.add(vid)
                return

        for li in materialized_locals:
            merged.slot_has_real.add(li)
            lb_m = merged.locals_.get(li)
            if lb_m is not None and lb_m.vid == vid:
                merged.locals_.pop(li, None)

        if len(inc_pairs) == 1:
            mat_val = inc_pairs[0][1]
        else:
            sp = eff.add_synth_phi(target_blk, Rep.REF, desc.cls, inc_pairs, vid=vid)
            mat_val = sp.placeholder

        merged.objects[vid] = ObjState(
            vid=vid,
            desc=desc,
            kind='escaped',
            fields=None,
            mat_val=mat_val,
            clobbered=True,
        )

    def materialize_object(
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

        tr = self._tracker
        ost = st.objects[vid]
        if ost.kind == 'escaped' and ost.mat_val is not None:
            return ost.mat_val
        if ost.fields is None:
            tr.never_virtual_vids.add(vid)
            return ost.desc.alloc_op

        visiting = _visiting if _visiting is not None else set()
        if vid in visiting:
            tr.never_virtual_vids.add(vid)
            return ost.desc.alloc_op

        # Refcount multiplicity soundness check: `_emit_mat_request` allocates ONE real object (`refcnt == 1`) plus
        # `Dup`s only for `into_locals[1:]`. If multiple live owned references to `vid` coexist here (e.g. an elided
        # `Dup(orig)` stolen into a field while `orig` is still live for a later `Release`, or a live SSA alias
        # alongside a local binding or nested holder), abort `vid` so original refcounts remain exact!
        ssa_live = len(ost.live_refs)
        loc_live = len(into_locals)
        other_holders = sum(
            1
            for o_vid, o_st in st.objects.items()
            if (
                o_vid != vid and
                o_vid not in visiting and
                o_st.kind in ('virtual', 'half_virtual') and
                o_st.fields is not None and
                any(fsl.vid == vid for fsl in o_st.fields.values())
            )
        )
        if (
            ssa_live > 1 or
            (ssa_live >= 1 and (loc_live >= 1 or is_nested_mat)) or
            (is_nested_mat and loc_live >= 1) or
            other_holders > 0
        ):
            tr.never_virtual_vids.add(vid)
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
                    inner_val = self.materialize_object(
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
                    tr.never_virtual_vids.add(vid)
                    snap_fields[fk] = slot.clone()
            else:
                snap_fields[fk] = slot.clone()

        ph = make_placeholder(Rep.REF, ost.desc.cls)
        self._cfg.record_placeholder_def(
            ph,
            edge_target
            if (is_edge_mat and edge_target is not None and len(blk.successors()) > 1) else
            blk,
        )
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
        self._effects.block_mats[blk].append(req)
        self._effects.placeholders[ph] = req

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
            self._effects.block_snaps[blk].append(req)

    def _record_term_snapshot(self, blk: Block, st: VirtualState) -> None:
        tstate = term_state_of(blk.term)
        if tstate is None:
            return
        req = self._build_snapshot_req(blk, None, tstate, st)
        if req is not None:
            self._effects.block_snaps[blk].append(req)

    def _collect_nested_fields(
            self,
            fields: dict[FieldKey, FieldSlot],
            st: VirtualState,
            out_nested: dict[VId, dict[FieldKey, FieldSlot]],
            visiting: set[VId],
    ) -> None:
        for slot in fields.values():
            ivid = slot.vid
            if ivid is None:
                continue

            iost = st.objects.get(ivid)
            if iost is not None and iost.kind in ('virtual', 'half_virtual') and iost.fields is not None:
                if ivid in out_nested or ivid in visiting:
                    continue
                visiting.add(ivid)
                cloned = {fk: sl.clone() for fk, sl in iost.fields.items()}
                out_nested[ivid] = cloned
                self._collect_nested_fields(cloned, st, out_nested, visiting)

            elif iost is not None and iost.kind == 'escaped' and iost.mat_val is not None:
                # Inner object already materialized before this snapshot: point slot at its materialized value!
                slot.val = iost.mat_val
                slot.vid = None

            else:
                # Inner object escaped without a dominating `mat_val`: keep its original alloc op alive!
                self._tracker.never_virtual_vids.add(ivid)
                slot.vid = None

    def _unwind_ctor_state(
            self,
            fstate: FrameState,
            st: VirtualState,
            exclude_vid: VId | None,
    ) -> tuple[FrameState, FrameState | None, set[VId]]:
        """Iteratively unwind to the outermost clean pre-init `alloc_op.state` for spliced constructor `ctor_inst`s."""

        def _callee_depth(cf: CalleeFrame | None) -> int:
            d = 0
            while cf is not None:
                d += 1
                cf = cf.parent
            return d

        eff_state = fstate
        rewind_state: FrameState | None = None
        rewound_vids: set[VId] = set()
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
            if not cands:
                break
            cands.sort(key=lambda t: t[0])
            _, chosen_vid, chosen_st = cands[0]
            if chosen_st is eff_state:
                break
            rewind_state = chosen_st
            eff_state = chosen_st
            rewound_vids.add(chosen_vid)

        return eff_state, rewind_state, rewound_vids

    def _collect_pending_locals(
            self,
            eff_state: FrameState,
            st: VirtualState,
            exclude_vid: VId | None,
            rewound_vids: set[VId],
            nested_fields: dict[VId, dict[FieldKey, FieldSlot]],
    ) -> dict[int, tuple[VId, dict[FieldKey, FieldSlot], Value | None]]:
        """Collect virtual/nullable locals (`st.locals_`) that must be visible in `eff_state.pending`."""

        pending_locals: dict[int, tuple[VId, dict[FieldKey, FieldSlot], Value | None]] = {}
        for lidx, lb in self._cfg.iter_live_virtual_locals(eff_state, st.locals_):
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
                    cloned_n = {fk: sl.clone() for fk, sl in ost.fields.items()}
                    pending_locals[lidx] = (
                        entry.vid,
                        cloned_n,
                        BoolNot(args=[entry.is_none], rep=Rep.BOOL),
                    )
                    self._collect_nested_fields(cloned_n, st, nested_fields, {entry.vid})
        return pending_locals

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
        nullable_snaps: dict[Value, tuple[VId, Value, dict[FieldKey, FieldSlot]]] = {}
        nested_fields: dict[VId, dict[FieldKey, FieldSlot]] = {}
        escaped_val_repl: dict[Value, Value] = {}
        escaped_val_vids: dict[Value, VId] = {}
        strip_drops: set[Value] = set()
        strip_drop_vids: dict[Value, VId] = {}

        eff_state, rewind_state, rewound_vids = self._unwind_ctor_state(fstate, st, exclude_vid)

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
                        # Cold / pending-safe states materialize `cf.ctor_inst` lazily via `VirtualRecord`
                        # (sharing the same `virt_cache` object with `cf.locals[0]`). Only abort when a hot
                        # framed call inside `__init__` would eagerly materialize on every invocation.
                        if (
                                op is not None and
                                not is_cold_state_op(op) and
                                is_pending_safe_call(op, allow_framed=False) is None
                        ):
                            self._tracker.never_virtual_vids.add(vid)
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
                    isinstance(ost_n.desc, (AllocDesc, RecordDesc, ListDesc, DictDesc))
                ):
                    cloned_ns = {fk: sl.clone() for fk, sl in ost_n.fields.items()}
                    nullable_snaps[v] = (entry_n.vid, entry_n.is_none, cloned_ns)
                    self._collect_nested_fields(cloned_ns, st, nested_fields, {entry_n.vid})
                else:
                    self._tracker.never_virtual_vids.add(entry_n.vid)
            elif v in st.folded_vals:
                fv_s, fvid_s = st.folded_vals[v]
                escaped_val_repl[v] = fv_s
                escaped_val_vids[v] = fvid_s

            elif v in st.null_markers:
                nm_vid = st.null_markers[v]
                if nm_vid != exclude_vid and nm_vid not in rewound_vids:
                    if (
                        v in eff_state.drops and
                        not any(e.value is v for e in eff_state.stack) and
                        not any(pv is v for _, pv in eff_state.pending) and
                        (eff_state.callee is None or not any(cv is v for cv in eff_state.callee.values()))
                    ):
                        strip_drops.add(v)
                        strip_drop_vids[v] = nm_vid

        pending_locals = self._collect_pending_locals(eff_state, st, exclude_vid, rewound_vids, nested_fields)

        if (
            value_snaps or
            pending_locals or
            nullable_snaps or
            escaped_val_repl or
            strip_drops or
            rewind_state is not None
        ):
            if eff_state.callee is not None and (value_snaps or nullable_snaps):
                chain = eff_state.callee.chain()
                outermost = chain[0]
                if isinstance(outermost.resumed, Block):
                    base = max(0, len(eff_state.stack) - outermost.window)
                    cands_e: list[Value] = [e.value for e in eff_state.stack[base:]]
                    for cf in chain:
                        for lv in cf.locals:
                            if lv is not None:
                                cands_e.append(lv)
                        for ce in cf.stack:
                            cands_e.append(ce.value)
                        if cf.ctor_inst is not None:
                            cands_e.append(cf.ctor_inst)
                    out_exp = self._effects.block_resumed_exposed.setdefault(blk, {}).setdefault(outermost.resumed, set())  # noqa: E501
                    work_e: list[dict[FieldKey, FieldSlot]] = []
                    for cv in cands_e:
                        if cv in value_snaps:
                            svid, sflds = value_snaps[cv]
                            if svid not in out_exp:
                                out_exp.add(svid)
                                work_e.append(sflds)
                        elif cv in nullable_snaps:
                            svid, _isn, sflds = nullable_snaps[cv]
                            if svid not in out_exp:
                                out_exp.add(svid)
                                work_e.append(sflds)
                    while work_e:
                        flds_e = work_e.pop()
                        for sl_e in flds_e.values():
                            cvid = sl_e.vid
                            if cvid is not None and cvid not in out_exp:
                                out_exp.add(cvid)
                                if (nf_e := nested_fields.get(cvid)) is not None:
                                    work_e.append(nf_e)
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
