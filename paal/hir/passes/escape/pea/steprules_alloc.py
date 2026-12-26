"""Allocation, lifecycle (Resumed/Unbox/Dup/Close/Release), and frame-local stepping rules for PEA."""
from .....utils import dataclasses as dc
from ....ir.graphs import Leave
from ....ir.ops import AllocInstance
from ....ir.ops import BoolOf
from ....ir.ops import BuildDict
from ....ir.ops import BuildEmptyDict
from ....ir.ops import BuildList
from ....ir.ops import BuildTuple
from ....ir.ops import CallBound
from ....ir.ops import CallKnown
from ....ir.ops import CallRecord
from ....ir.ops import Close
from ....ir.ops import Dup
from ....ir.ops import LoadLocal
from ....ir.ops import MaterializeLocal
from ....ir.ops import Release
from ....ir.ops import Resumed
from ....ir.ops import StoreLocal
from ....ir.ops import SwapLocal
from ....ir.ops import UnboxFloat
from ....ir.ops import UnboxInt
from ....ir.ops import UnboxNumber
from ....ir.reps import Rep
from ....ir.values import Value
from ....matching import RuleBuilder
from ....matching import RuleSet
from .cfgindex import make_placeholder
from .effects import FoldOp
from .model import FieldKey
from .model import FieldSlot
from .model import LocalBinding
from .model import ObjState
from .model import RecordDesc
from .model import TupleDesc
from .model import VId
from .model import canon_dict_key
from .model import make_desc
from .stepcommon import HANDLED
from .stepcommon import PeaStepCtx
from .stepcommon import PeaStepResult
from .stepcommon import finish_alloc
from .stepcommon import note_post_capture_nofin


##


# 1. Allocation-site rules


_allocs = RuleBuilder[PeaStepCtx, PeaStepResult](name='pea_allocs')


@_allocs.on(group='allocs')
def _step_alloc_instance(ctx: PeaStepCtx, op: AllocInstance) -> PeaStepResult | None:
    vt = ctx.vtable
    if op in vt.skip_allocs or vt.next_vid >= vt.config.max_candidates:
        return None

    desc = make_desc(ctx.blk, op)
    if desc is None:
        return None

    vid = vt.alloc_vid(desc, op)
    if vid in ctx.tracker.never_virtual_vids:
        return None

    return finish_alloc(ctx, op, vid, desc, {})


@_allocs.on(group='allocs')
def _step_alloc_record(ctx: PeaStepCtx, op: CallRecord) -> PeaStepResult | None:
    vt = ctx.vtable
    tr = ctx.tracker
    if op in vt.skip_allocs or vt.next_vid >= vt.config.max_candidates:
        return None

    desc = make_desc(ctx.blk, op)
    if desc is None:
        return None

    vid = vt.alloc_vid(desc, op)
    if vid in tr.never_virtual_vids:
        return None

    fields: dict[FieldKey, FieldSlot] = {}
    for k, arg in enumerate(op.args[2:]):
        slot = ctx.stepper._capture_ref_slot(vid, ctx.blk, op, arg, ctx.st, stolen=False)  # noqa: SLF001
        if slot is None:
            tr.never_virtual_vids.add(vid)
            return None
        fields[('r', k)] = slot

    return finish_alloc(ctx, op, vid, desc, fields)


@_allocs.on(group='allocs')
def _step_alloc_tuple(ctx: PeaStepCtx, op: BuildTuple) -> PeaStepResult | None:
    vt = ctx.vtable
    tr = ctx.tracker
    if op in vt.skip_allocs or vt.next_vid >= vt.config.max_candidates:
        return None

    desc = make_desc(ctx.blk, op)
    if desc is None:
        return None

    vid = vt.alloc_vid(desc, op)
    if vid in tr.never_virtual_vids:
        return None

    fields: dict[FieldKey, FieldSlot] = {}
    for k, (arg, own) in enumerate(zip(op.args, op.owned)):
        slot = ctx.stepper._capture_ref_slot(vid, ctx.blk, op, arg, ctx.st, stolen=own)  # noqa: SLF001
        if slot is None:
            tr.never_virtual_vids.add(vid)
            return None
        fields[('t', k)] = slot

    return finish_alloc(ctx, op, vid, desc, fields)


@_allocs.on(group='allocs')
def _step_alloc_list(ctx: PeaStepCtx, op: BuildList) -> PeaStepResult | None:
    vt = ctx.vtable
    tr = ctx.tracker
    if op in vt.skip_allocs or vt.next_vid >= vt.config.max_candidates:
        return None

    desc = make_desc(ctx.blk, op)
    if desc is None:
        return None

    vid = vt.alloc_vid(desc, op)
    if vid in tr.never_virtual_vids:
        return None

    fields: dict[FieldKey, FieldSlot] = {}
    for k, (arg, own) in enumerate(zip(op.args, op.owned)):
        slot = ctx.stepper._capture_ref_slot(vid, ctx.blk, op, arg, ctx.st, stolen=own)  # noqa: SLF001
        if slot is None:
            tr.never_virtual_vids.add(vid)
            return None
        fields[('l', k)] = slot

    return finish_alloc(ctx, op, vid, desc, fields)


@_allocs.on(group='allocs')
def _step_alloc_empty_dict(ctx: PeaStepCtx, op: BuildEmptyDict) -> PeaStepResult | None:
    vt = ctx.vtable
    if op in vt.skip_allocs or vt.next_vid >= vt.config.max_candidates:
        return None

    desc = make_desc(ctx.blk, op)
    if desc is None:
        return None

    vid = vt.alloc_vid(desc, op)
    if vid in ctx.tracker.never_virtual_vids:
        return None

    return finish_alloc(ctx, op, vid, desc, {})


@_allocs.on(group='allocs')
def _step_alloc_dict(ctx: PeaStepCtx, op: BuildDict) -> PeaStepResult | None:
    vt = ctx.vtable
    tr = ctx.tracker
    if op in vt.skip_allocs or vt.next_vid >= vt.config.max_candidates:
        return None

    desc = make_desc(ctx.blk, op)
    if desc is None:
        return None

    vid = vt.alloc_vid(desc, op)
    if vid in tr.never_virtual_vids:
        return None

    fields: dict[FieldKey, FieldSlot] = {}
    n_pairs = len(op.args) // 2
    for k_i in range(n_pairs):
        k_val = op.args[2 * k_i]
        v_val = op.args[2 * k_i + 1]
        v_own = op.owned[2 * k_i + 1]
        ck = canon_dict_key(k_val)
        if ck is None:
            tr.never_virtual_vids.add(vid)
            return None

        fk_d: FieldKey = ('d', ck)
        orig_key_meta = fields[fk_d].meta if fk_d in fields else k_val
        # Duplicate key in a dict literal overwriting a non-nofin value -> bail to preserve `__del__`.
        if (
                fk_d in fields and
                vid in tr.vid_dtor_caps and
                fields[fk_d].val in tr.vid_dtor_caps[vid]
        ):
            tr.never_virtual_vids.add(vid)
            return None

        slot = ctx.stepper._capture_ref_slot(  # noqa: SLF001
            vid,
            ctx.blk,
            op,
            v_val,
            ctx.st,
            stolen=v_own,
            meta=orig_key_meta,
        )
        if slot is None:
            tr.never_virtual_vids.add(vid)
            return None
        fields[fk_d] = slot

    return finish_alloc(ctx, op, vid, desc, fields)


@_allocs.on(group='allocs')
def _step_alloc_multi_ret(ctx: PeaStepCtx, op: CallKnown | CallBound) -> PeaStepResult | None:
    if not (op.ret_ub_sig and op.ret_shape is not None and not op.unboxed_sig):
        return None

    blk = ctx.blk
    st = ctx.st
    vt = ctx.vtable
    tr = ctx.tracker
    cfg = ctx.cfg

    # `op` is a real Python call: ALWAYS run operand escaping, clobbering, and pre-call state snapshots first!
    ctx.stepper._step_unhandled(blk, op, st)  # noqa: SLF001

    if op in vt.skip_allocs or vt.next_vid >= vt.config.max_candidates:
        return HANDLED

    desc = make_desc(blk, op)
    if not isinstance(desc, (TupleDesc, RecordDesc)):
        return HANDLED

    out_reps = op.ret_shape.out_reps
    existing_vid = vt._alloc_to_vid.get(op)  # noqa: SLF001
    existing_desc = vt.descs.get(existing_vid) if existing_vid is not None else None
    if isinstance(existing_desc, (TupleDesc, RecordDesc)) and len(existing_desc.out_placeholders) == len(out_reps):
        phs = existing_desc.out_placeholders
    else:
        phs = tuple(make_placeholder(rep) for rep in out_reps)
        for ph in phs:
            cfg.record_placeholder_def(ph, blk)
    desc = dc.replace(desc, out_placeholders=phs)

    vid = vt.alloc_vid(desc, op)
    if vid in tr.never_virtual_vids:
        return HANDLED

    key_tag = 't' if isinstance(desc, TupleDesc) else 'r'
    fields: dict[FieldKey, FieldSlot] = {}
    for k, (rep, ph) in enumerate(zip(out_reps, phs, strict=True)):
        is_ref = rep is Rep.REF
        fields[(key_tag, k)] = FieldSlot(
            val=ph,
            owned=is_ref,
            stolen_from_alloc=is_ref,
        )
        if is_ref:
            caps_l = tr.vid_dtor_caps.setdefault(vid, [])
            if ph not in caps_l:
                caps_l.append(ph)
            tr.dtor_cap_owners.setdefault(ph, set()).add(vid)

    st.objects[vid] = ObjState(
        vid=vid,
        desc=desc,
        kind='virtual',
        fields=fields,
        init_rewind_clean=False,
        live_refs={op},
    )
    st.aliases[op] = vid
    tr.escaped_at_def_only.setdefault(vid, False)
    return HANDLED


# 2. Lifecycle, scalar unbox, Dup, Close, and Release rules


_lifecycle = RuleBuilder[PeaStepCtx, PeaStepResult](name='pea_lifecycle')


@_lifecycle.on(group='lifecycle')
def _step_resumed(ctx: PeaStepCtx, op: Resumed) -> PeaStepResult | None:
    tr = ctx.tracker
    blk = ctx.blk
    tr.resumed_blocks.add(blk)
    for vid_r, ost_r in ctx.st.objects.items():
        if ost_r.kind in ('virtual', 'half_virtual'):
            tr.vid_at_resumed.add((blk, vid_r))
    # A `Resumed` block that already exits via `Leave` (e.g. cut in an earlier PEA pass) is only entered after
    # the spliced call's deopt exit flushed all live virtual locals into `frame->localsplus` and ran the callee
    # in CPython (which may have mutated them). Clear `st.locals_` so ops/`Leave` here never re-flush stale
    # `VirtualRecord` snapshots over the live materialized frame locals.
    if isinstance(blk.term, Leave) and ctx.st.locals_:
        ctx.st.slot_has_real.update(ctx.st.locals_.keys())
        ctx.st.locals_.clear()
    return None


@_lifecycle.on(group='lifecycle')
def _step_unbox_scalar(
        ctx: PeaStepCtx,
        op: UnboxInt | UnboxFloat | UnboxNumber | BoolOf,
) -> PeaStepResult | None:
    st = ctx.st
    arg0 = op.args[0]
    if arg0 in st.unboxed_loads:
        raw, u_vid = st.unboxed_loads[arg0]
        if (
                (type(op) is UnboxInt and raw.rep is Rep.INT) or
                (type(op) in (UnboxFloat, UnboxNumber) and raw.rep is Rep.FLOAT) or
                (type(op) is BoolOf and raw.rep is Rep.BOOL)
        ):
            ctx.effects.block_folds[ctx.blk].append(
                FoldOp(block=ctx.blk, op=op, kind='replace_val', vid=u_vid, val=raw),
            )
            st.folded_vals[op] = (raw, u_vid)
            return HANDLED

    if ctx.tracker.dtor_cap_owners and not (isinstance(op, (UnboxInt, UnboxFloat)) and op.maybe_null):
        note_post_capture_nofin(ctx, op)

    return None


@_lifecycle.on(group='lifecycle')
def _step_dup(ctx: PeaStepCtx, op: Dup) -> PeaStepResult | None:
    st = ctx.st
    blk = ctx.blk
    eff = ctx.effects
    src = op.args[0]

    if src in st.aliases:
        vid = st.aliases[src]
        ost = st.objects.get(vid)
        if ost is not None and ost.kind in ('virtual', 'half_virtual'):
            st.aliases[op] = vid
            ost.live_refs.add(op)
            eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
            ctx.tracker.folded_vids.add(vid)
            return HANDLED

    elif src in st.nullables:
        st.nullables[op] = st.nullables[src]
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=st.nullables[src].vid))
        return HANDLED

    return None


@_lifecycle.on(group='lifecycle')
def _step_close(ctx: PeaStepCtx, op: Close) -> PeaStepResult | None:
    st = ctx.st
    blk = ctx.blk
    cfg = ctx.cfg
    tr = ctx.tracker
    eff = ctx.effects
    arg = op.args[0]

    if arg in st.null_markers:
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=st.null_markers[arg]))
        return HANDLED

    if arg in st.aliases:
        vid = st.aliases[arg]
        ost = st.objects.get(vid)
        if ost is not None and ost.kind in ('virtual', 'half_virtual'):
            ost.live_refs.discard(arg)
            dtor_caps = tr.vid_dtor_caps.get(vid)
            if (
                    dtor_caps and
                    ost.kind == 'virtual' and
                    cfg.doms(ost.desc.alloc_block, blk) and
                    cfg.block_loops.get(blk, set()) == cfg.block_loops.get(ost.desc.alloc_block, set()) and
                    blk not in tr.vid_dtor_rel_blocks.get(vid, ())
            ):
                tr.vid_dtor_rel_blocks.setdefault(vid, set()).add(blk)
                eff.block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='release_dtors', vid=vid, extra=list(dtor_caps)),
                )
            else:
                eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
            tr.folded_vids.add(vid)
            return HANDLED

    if arg in st.nullables:
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=st.nullables[arg].vid))
        return HANDLED

    return None


@_lifecycle.on(group='lifecycle')
def _step_release(ctx: PeaStepCtx, op: Release) -> PeaStepResult | None:
    if op.observed:
        return None

    st = ctx.st
    blk = ctx.blk
    cfg = ctx.cfg
    tr = ctx.tracker
    eff = ctx.effects

    strip: set[Value] = set()
    strip_vids: dict[Value, VId] = {}
    for arg in op.args:
        if arg in st.null_markers:
            nm_vid = st.null_markers[arg]
            strip.add(arg)
            strip_vids[arg] = nm_vid

        elif arg in st.aliases:
            vid = st.aliases[arg]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                strip.add(arg)
                strip_vids[arg] = vid
                tr.folded_vids.add(vid)

        elif arg in st.nullables:
            nvid = st.nullables[arg].vid
            strip.add(arg)
            strip_vids[arg] = nvid
            tr.folded_vids.add(nvid)

    if not strip:
        return None

    # Only `op.args[0]` is released on the hot path (`op.args[1:]` are only closed on a cold leave).
    if op.args and op.args[0] in strip_vids and op.args[0] not in st.null_markers:
        pvid = strip_vids[op.args[0]]
        post = st.objects.get(pvid)
        if post is not None and post.kind in ('virtual', 'half_virtual'):
            post.live_refs.discard(op.args[0])

        dtor_caps = tr.vid_dtor_caps.get(pvid)
        still_live_in_state = (
            op.state is not None and
            any(st.aliases.get(sv) == pvid for sv in op.state.values())
        )
        if (
                dtor_caps and
                post is not None and
                post.kind == 'virtual' and
                not still_live_in_state and
                cfg.doms(post.desc.alloc_block, blk) and
                cfg.block_loops.get(blk, set()) == cfg.block_loops.get(post.desc.alloc_block, set()) and
                blk not in tr.vid_dtor_rel_blocks.get(pvid, ())
        ):
            tr.vid_dtor_rel_blocks.setdefault(pvid, set()).add(blk)
            ctx.stepper._record_state_snapshot(blk, op, st, exclude_vid=pvid)  # noqa: SLF001
            eff.block_folds[blk].append(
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
            return HANDLED

    ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
    eff.block_folds[blk].append(
        FoldOp(block=blk, op=op, kind='strip_release', strip_args=strip, strip_arg_vids=strip_vids),
    )
    return HANDLED


# 3. Frame local rules


_locals = RuleBuilder[PeaStepCtx, PeaStepResult](name='pea_locals')


@_locals.on(group='locals')
def _step_load_local(ctx: PeaStepCtx, op: LoadLocal) -> PeaStepResult | None:
    if op.state is not None or ctx.cfg.has_local_touch_generic:
        return None

    st = ctx.st
    blk = ctx.blk
    eff = ctx.effects
    lb = st.locals_.get(op.index)
    if lb is None:
        return None

    if lb.vid is not None:
        ost = st.objects.get(lb.vid)
        if ost is not None and ost.kind in ('virtual', 'half_virtual'):
            st.aliases[op] = lb.vid
            eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=lb.vid))
            ctx.tracker.folded_vids.add(lb.vid)
            return HANDLED

    elif lb.nullable is not None:
        st.nullables[op] = lb.nullable
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=lb.nullable.vid))
        return HANDLED

    return None


@_locals.on(group='locals')
def _step_store_or_swap_local(ctx: PeaStepCtx, op: StoreLocal | SwapLocal) -> PeaStepResult:
    st = ctx.st
    blk = ctx.blk
    tr = ctx.tracker
    eff = ctx.effects
    idx = op.index
    val = op.args[0]

    for other_ost in st.objects.values():
        if other_ost.init_rewind_clean:
            other_ost.init_rewind_clean = False

    if not ctx.cfg.has_local_touch_generic:
        # Case A: storing a virtual object into a fresh (non-real-holding) local
        if val in st.aliases:
            vid = st.aliases[val]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind == 'virtual' and idx not in st.slot_has_real:
                ost.live_refs.discard(val)
                prev_lb = st.locals_.get(idx)
                if type(op) is SwapLocal and prev_lb is not None and prev_lb.vid is not None:
                    st.aliases[op] = prev_lb.vid
                    prev_ost = st.objects.get(prev_lb.vid)
                    if prev_ost is not None and prev_ost.kind in ('virtual', 'half_virtual'):
                        prev_ost.live_refs.add(op)
                elif type(op) is SwapLocal:
                    # Slot was guaranteed NULL (fresh local) -> `SwapLocal` returned NULL.
                    st.null_markers[op] = vid
                st.locals_[idx] = LocalBinding(vid=vid, store_op=op)
                eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                tr.folded_vids.add(vid)
                return HANDLED

        # Case B: storing a `NullableEntry` into a fresh local
        elif val in st.nullables and idx not in st.slot_has_real:
            entry = st.nullables[val]
            st.locals_[idx] = LocalBinding(nullable=entry, store_op=op)
            if type(op) is SwapLocal:
                st.nullables[op] = entry
            eff.block_folds[blk].append(
                FoldOp(block=blk, op=op, kind='store_none', vid=entry.vid, val=entry.none_val, extra=idx),
            )
            return HANDLED

    # Non-virtual store (or local already holds a real object) -> clear virtual binding of `idx`.
    if val in st.aliases:
        vid = st.aliases[val]
        ost = st.objects.get(vid)
        if ost is not None and ost.kind in ('virtual', 'half_virtual'):
            ctx.stepper._escape_at_op(vid, blk, op, st)  # noqa: SLF001
            ost = st.objects.get(vid)
        if ost is not None and ost.kind == 'escaped' and ost.mat_val is not None:
            eff.block_arg_rewrites[blk].append((vid, op, 0, ost.mat_val))
    elif val in st.nullables:
        tr.never_virtual_vids.add(st.nullables[val].vid)

    st.locals_.pop(idx, None)
    st.slot_has_real.add(idx)
    ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
    return HANDLED


@_locals.on(group='locals')
def _step_materialize_local(ctx: PeaStepCtx, op: MaterializeLocal) -> PeaStepResult:
    st = ctx.st
    for other_ost in st.objects.values():
        if other_ost.init_rewind_clean:
            other_ost.init_rewind_clean = False
    st.locals_.pop(op.index, None)
    st.slot_has_real.add(op.index)
    ctx.stepper._record_state_snapshot(ctx.blk, op, st)  # noqa: SLF001
    return HANDLED


ALLOC_STEP_RULES: RuleSet[PeaStepCtx, PeaStepResult] = _allocs.build()
LIFECYCLE_STEP_RULES: RuleSet[PeaStepCtx, PeaStepResult] = _lifecycle.build()
LOCAL_STEP_RULES: RuleSet[PeaStepCtx, PeaStepResult] = _locals.build()
