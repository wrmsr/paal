"""Field/container read, write, and virtual 2-tuple consumer stepping rules for PEA."""
import typing as ta

from .....utils import check
from ....ir.ops import CallC
from ....ir.ops import Const
from ....ir.ops import ConstInt
from ....ir.ops import DictGet
from ....ir.ops import DictItem
from ....ir.ops import DictPop
from ....ir.ops import Item
from ....ir.ops import ListAppend
from ....ir.ops import ListExtend
from ....ir.ops import ListToTuple
from ....ir.ops import LoadField
from ....ir.ops import LoadMember
from ....ir.ops import LoadTupleItem
from ....ir.ops import Null
from ....ir.ops import StoreDictItem
from ....ir.ops import StoreField
from ....ir.ops import StoreListInt
from ....ir.ops import StoreMember
from ....ir.ops import TupleCompare
from ....ir.ops import TupleEqual
from ....ir.ops import TupleItem
from ....ir.ops import UnpackList
from ....ir.optraits import VIRTUAL_OP_SET
from ....matching import RuleBuilder
from ....matching import RuleSet
from ..common import MEMBER_INT_BOUNDS
from ..common import extract_tuple_index
from .effects import FoldOp
from .model import MAX_VIRTUAL_DICT_ITEMS
from .model import MAX_VIRTUAL_LIST_LEN
from .model import AllocDesc
from .model import DictDesc
from .model import FieldKey
from .model import FieldSlot
from .model import ListDesc
from .model import ObjState
from .model import RecordDesc
from .model import TupleDesc
from .model import canon_dict_key
from .stepcommon import HANDLED
from .stepcommon import PeaStepCtx
from .stepcommon import PeaStepResult
from .stepcommon import const_int_val
from .stepcommon import emit_dict_default_fold
from .stepcommon import escape_folded_args
from .stepcommon import get_t2
from .stepcommon import get_virtual_for_write


##


# 5. Field and container read rules


_reads = RuleBuilder[PeaStepCtx, PeaStepResult](name='pea_reads')


@_reads.on(group='reads')
def _step_load_field(ctx: PeaStepCtx, op: LoadField) -> PeaStepResult | None:
    if op.landing is not None or op.keys_version or op.cold_attr:
        return None

    st = ctx.st
    recv = op.args[0]
    if recv not in st.aliases:
        return None

    vid = st.aliases[recv]
    ost = st.objects.get(vid)
    if ost is None or ost.kind not in ('virtual', 'half_virtual') or ost.fields is None:
        return None

    desc = ost.desc
    fk: FieldKey | None = None
    if isinstance(desc, AllocDesc):
        fk = ('f', op.offset)
    elif isinstance(desc, RecordDesc) and op.offset in desc.offset_to_idx:
        fk = ('r', desc.offset_to_idx[op.offset])

    if fk is None or fk not in ost.fields:
        return None

    if ctx.stepper._emit_slot_read_fold(ctx.blk, op, vid, ost.fields[fk], st, is_borrowed_read=False):  # noqa: SLF001
        return HANDLED
    return None


@_reads.on(group='reads')
def _step_load_member(ctx: PeaStepCtx, op: LoadMember) -> PeaStepResult | None:
    st = ctx.st
    recv = op.args[0]
    if recv not in st.aliases:
        return None

    vid = st.aliases[recv]
    ost = st.objects.get(vid)
    if (
            ost is None or
            ost.kind not in ('virtual', 'half_virtual') or
            ost.fields is None or
            not isinstance(ost.desc, AllocDesc)
    ):
        return None

    fk: FieldKey = ('m', op.offset, op.kind)
    if fk not in ost.fields:
        return None

    if ctx.stepper._emit_slot_read_fold(ctx.blk, op, vid, ost.fields[fk], st, is_borrowed_read=False):  # noqa: SLF001
        return HANDLED
    return None


@_reads.on(group='reads')
def _step_tuple_item(ctx: PeaStepCtx, op: TupleItem | LoadTupleItem) -> PeaStepResult | None:
    st = ctx.st
    recv = op.args[0]
    if recv not in st.aliases:
        return None

    vid = st.aliases[recv]
    ost = st.objects.get(vid)
    if (
            ost is None or
            ost.kind not in ('virtual', 'half_virtual') or
            ost.fields is None or
            not isinstance(ost.desc, TupleDesc)
    ):
        return None

    idx = op.index
    if not (0 <= idx < ost.desc.size):
        return None

    fk: FieldKey = ('t', idx)
    if fk not in ost.fields:
        return None

    if ctx.stepper._emit_slot_read_fold(  # noqa: SLF001
            ctx.blk,
            op,
            vid,
            ost.fields[fk],
            st,
            is_borrowed_read=op.borrowed,
    ):
        return HANDLED
    return None


@_reads.on(group='reads')
def _step_item(ctx: PeaStepCtx, op: Item) -> PeaStepResult | None:
    if op.landing is not None:
        return None
    st = ctx.st
    recv = op.args[0]
    if recv not in st.aliases:
        return None

    vid = st.aliases[recv]
    ost = st.objects.get(vid)
    if ost is None or ost.kind not in ('virtual', 'half_virtual') or ost.fields is None:
        return None

    desc = ost.desc
    fk: FieldKey | None = None
    if isinstance(desc, TupleDesc):
        idx = extract_tuple_index(op, recv, desc.size)
        if idx is not None and 0 <= idx < desc.size:
            fk = ('t', idx)

    elif isinstance(desc, ListDesc) and (op.kind is list or op.kind is None) and len(op.args) == 2:
        n_lst = len(ost.fields)
        idx_l = const_int_val(op.args[1])
        if idx_l is not None:
            if idx_l < 0:
                idx_l += n_lst
            if 0 <= idx_l < n_lst:
                fk = ('l', idx_l)

    if fk is None or fk not in ost.fields:
        return None

    if ctx.stepper._emit_slot_read_fold(  # noqa: SLF001
            ctx.blk,
            op,
            vid,
            ost.fields[fk],
            st,
            is_borrowed_read=op.borrowed,
    ):
        return HANDLED
    return None


@_reads.on(group='reads')
def _step_unpack_list(ctx: PeaStepCtx, op: UnpackList) -> PeaStepResult | None:
    st = ctx.st
    recv = op.args[0]
    if recv not in st.aliases:
        return None

    vid = st.aliases[recv]
    ost = st.objects.get(vid)
    if (
            ost is None or
            ost.kind not in ('virtual', 'half_virtual') or
            ost.fields is None or
            not isinstance(ost.desc, ListDesc)
    ):
        return None

    n_lst = len(ost.fields)
    if op.size != n_lst:
        return None

    # Reverse scratch order: `UnpackItem [0]` is `elem[size - 1]`, `UnpackItem [size - 1]` is `elem[0]`.
    st.pending_unpack = (vid, [ost.fields[('l', n_lst - 1 - k)].clone() for k in range(n_lst)])
    ctx.effects.block_folds[ctx.blk].append(FoldOp(block=ctx.blk, op=op, kind='delete', vid=vid))
    ctx.tracker.folded_vids.add(vid)
    return HANDLED


@_reads.on(group='reads')
def _step_list_to_tuple(ctx: PeaStepCtx, op: ListToTuple) -> PeaStepResult | None:
    st = ctx.st
    recv = op.args[0]
    if recv not in st.aliases:
        return None

    vid = st.aliases[recv]
    ost = st.objects.get(vid)
    vt = ctx.vtable
    tr = ctx.tracker
    if (
            ost is None or
            ost.kind not in ('virtual', 'half_virtual') or
            ost.fields is None or
            not isinstance(ost.desc, ListDesc)
    ):
        return None

    n_lst = len(ost.fields)
    if n_lst > 16 or vt.next_vid >= vt.config.max_candidates:
        return None

    blk = ctx.blk
    t_desc = TupleDesc(cls=tuple, alloc_op=op, alloc_block=blk, size=n_lst)
    t_vid = vt.alloc_vid(t_desc, op)
    if t_vid in tr.never_virtual_vids:
        return None

    t_fields: dict[FieldKey, FieldSlot] = {}
    for k in range(n_lst):
        src_sl = ost.fields[('l', k)]
        if src_sl.vid is not None:
            t_fields[('t', k)] = FieldSlot(val=src_sl.val, vid=src_sl.vid, owned=False)
        else:
            t_sl = ctx.stepper._capture_ref_slot(t_vid, blk, op, src_sl.val, st, stolen=False)  # noqa: SLF001
            if t_sl is None:
                tr.never_virtual_vids.add(t_vid)
                return None
            t_fields[('t', k)] = t_sl

    st.objects[t_vid] = ObjState(
        vid=t_vid,
        desc=t_desc,
        kind='virtual',
        fields=t_fields,
        live_refs={op},
    )
    st.aliases[op] = t_vid
    tr.escaped_at_def_only.setdefault(t_vid, False)
    tr.folded_vids.add(vid)
    tr.folded_vids.add(t_vid)
    return HANDLED


@_reads.on(group='reads')
def _step_dict_item(ctx: PeaStepCtx, op: DictItem) -> PeaStepResult | None:
    st = ctx.st
    blk = ctx.blk
    eff = ctx.effects
    tr = ctx.tracker

    # 1. Read from virtual `DictDesc`
    recv = op.args[0]
    if not op.frozen and len(op.args) == 2 and recv in st.aliases:
        vid = st.aliases[recv]
        ost = st.objects.get(vid)
        if (
                ost is not None and
                ost.kind in ('virtual', 'half_virtual') and
                ost.fields is not None and
                isinstance(ost.desc, DictDesc)
        ):
            ck = canon_dict_key(op.args[1])
            if ck is not None and ('d', ck) in ost.fields:
                if ctx.stepper._emit_slot_read_fold(  # noqa: SLF001
                        blk,
                        op,
                        vid,
                        ost.fields[('d', ck)],
                        st,
                        is_borrowed_read=False,
                ):
                    return HANDLED

    # 2. Virtual 2-tuple key lookup (`d[(k0, k1)]`)
    if op.landing is None:
        t = get_t2(st, op.args[1])
        if t is not None and op.args[0] is not op.args[1]:
            vid, r0, r1 = t
            esc = escape_folded_args(ctx, op, (op.args[0], r0, r1), (vid,))
            if esc is not None:
                edct, er0, er1 = esc
                ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
                eff.block_folds[blk].append(FoldOp(
                    block=blk,
                    op=op,
                    kind='tuple2_dict',
                    vid=vid,
                    extra=('item', edct, er0, er1, None, op.frozen, False),
                ))
                tr.folded_vids.add(vid)
                return HANDLED

    return None


@_reads.on(group='reads')
def _step_dict_get(ctx: PeaStepCtx, op: DictGet) -> PeaStepResult | None:
    st = ctx.st
    blk = ctx.blk
    eff = ctx.effects
    tr = ctx.tracker

    # 1. Read / definite-miss from virtual `DictDesc`
    recv = op.args[0]
    if not op.frozen and len(op.args) == 3 and recv in st.aliases:
        vid = st.aliases[recv]
        ost = st.objects.get(vid)
        if (
                ost is not None and
                ost.kind in ('virtual', 'half_virtual') and
                ost.fields is not None and
                isinstance(ost.desc, DictDesc)
        ):
            ck = canon_dict_key(op.args[1])
            if ck is not None:
                fk: FieldKey = ('d', ck)
                if fk in ost.fields:
                    if ctx.stepper._emit_slot_read_fold(  # noqa: SLF001
                            blk,
                            op,
                            vid,
                            ost.fields[fk],
                            st,
                            is_borrowed_read=False,
                    ):
                        return HANDLED
                else:
                    res = emit_dict_default_fold(ctx, op, vid, op.args[2])
                    if res is not None:
                        return res

    # 2. Virtual 2-tuple key lookup (`d.get((k0, k1), default)`)
    t = get_t2(st, op.args[1])
    if t is not None and op.args[0] is not op.args[1] and op.args[2] is not op.args[1]:
        vid, r0, r1 = t
        esc = escape_folded_args(ctx, op, (op.args[0], r0, r1, op.args[2]), (vid,))
        if esc is not None:
            edct, er0, er1, edflt = esc
            ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
            eff.block_folds[blk].append(FoldOp(
                block=blk,
                op=op,
                kind='tuple2_dict',
                vid=vid,
                extra=('get', edct, er0, er1, edflt, op.frozen, False),
            ))
            tr.folded_vids.add(vid)
            return HANDLED

    return None


# 6. Field and container write rules


_writes = RuleBuilder[PeaStepCtx, PeaStepResult](name='pea_writes')


@_writes.on(group='writes')
def _step_call_c(ctx: PeaStepCtx, op: CallC) -> PeaStepResult | None:
    # `list.pop([idx])` via pure `CallC`: receiver is `op.args[1]`.
    st = ctx.st
    if not (
            op.method and
            len(op.args) in (2, 3) and
            type(op.args[0]) is Const and
            op.args[0].obj is list.pop and
            op.args[1] in st.aliases
    ):
        return None

    vid_p = st.aliases[op.args[1]]
    ost_p = st.objects.get(vid_p)
    if ost_p is None or ost_p.fields is None or not isinstance(ost_p.desc, ListDesc):
        return None

    blk = ctx.blk
    if ost_p.kind == 'half_virtual':
        ctx.stepper._escape_at_op(vid_p, blk, op, st)  # noqa: SLF001
        return HANDLED

    if ost_p.kind != 'virtual':
        return None

    n_p = len(ost_p.fields)
    if n_p <= 0:
        return None

    idx_p = n_p - 1 if len(op.args) == 2 else const_int_val(op.args[2])
    if idx_p is None:
        return None

    if idx_p < 0:
        idx_p += n_p
    if not (0 <= idx_p < n_p):
        return None

    tr = ctx.tracker
    eff = ctx.effects
    popped = ost_p.fields[('l', idx_p)]

    if vid_p in tr.vid_dtor_caps and popped.val in tr.vid_dtor_caps[vid_p]:
        for j in range(idx_p, n_p - 1):
            ost_p.fields[('l', j)] = ost_p.fields[('l', j + 1)]
        del ost_p.fields[('l', n_p - 1)]
        tr.vid_mutated_blocks.setdefault(vid_p, set()).add(blk)
        tr.vid_dtor_caps[vid_p].remove(popped.val)
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=vid_p, val=popped.val))
        tr.folded_vids.add(vid_p)
        return HANDLED

    if ctx.stepper._emit_slot_read_fold(blk, op, vid_p, popped, st, is_borrowed_read=False):  # noqa: SLF001
        for j in range(idx_p, n_p - 1):
            ost_p.fields[('l', j)] = ost_p.fields[('l', j + 1)]
        del ost_p.fields[('l', n_p - 1)]
        tr.vid_mutated_blocks.setdefault(vid_p, set()).add(blk)
        return HANDLED
    return None


@_writes.on(group='writes')
def _step_list_append(ctx: PeaStepCtx, op: ListAppend) -> PeaStepResult | None:
    res = get_virtual_for_write(ctx, op)
    if res is None or res is HANDLED:
        return res

    vid, ost = res
    if not isinstance(ost.desc, ListDesc) or ost.fields is None:
        return None

    n_cur = len(ost.fields)
    if n_cur >= MAX_VIRTUAL_LIST_LEN:
        return None

    st = ctx.st
    val_la = op.args[1]
    if type(val_la) is Null or (type(val_la) in VIRTUAL_OP_SET and val_la not in st.aliases):
        return None

    blk = ctx.blk
    new_slot_la = ctx.stepper._capture_ref_slot(vid, blk, op, val_la, st, stolen=op.owned)  # noqa: SLF001
    if new_slot_la is None:
        return None

    tr = ctx.tracker
    ost.fields[('l', n_cur)] = new_slot_la
    tr.folded_vids.add(vid)
    tr.vid_mutated_blocks.setdefault(vid, set()).add(blk)
    ctx.effects.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
    return HANDLED


@_writes.on(group='writes')
def _step_list_extend(ctx: PeaStepCtx, op: ListExtend) -> PeaStepResult | None:
    res = get_virtual_for_write(ctx, op)
    if res is None or res is HANDLED:
        return res

    vid, ost = res
    if not isinstance(ost.desc, ListDesc) or ost.fields is None:
        return None

    st = ctx.st
    blk = ctx.blk
    tr = ctx.tracker
    eff = ctx.effects
    other_v = op.args[1]
    n_cur = len(ost.fields)

    if other_v in st.aliases:
        ovid = st.aliases[other_v]
        if ovid == vid:
            return None

        oost = st.objects.get(ovid)
        if (
                oost is not None and
                oost.kind in ('virtual', 'half_virtual') and
                oost.fields is not None and
                isinstance(oost.desc, (TupleDesc, ListDesc))
        ):
            n_add = oost.desc.size if isinstance(oost.desc, TupleDesc) else len(oost.fields)
            if n_cur + n_add > MAX_VIRTUAL_LIST_LEN:
                return None

            prefix = 't' if isinstance(oost.desc, TupleDesc) else 'l'
            added_slots: list[FieldSlot] = []
            for k in range(n_add):
                src_s = oost.fields[(prefix, k)]
                if src_s.vid is not None:
                    added_slots.append(FieldSlot(val=src_s.val, vid=src_s.vid, owned=False))
                else:
                    cap_s = ctx.stepper._capture_ref_slot(vid, blk, op, src_s.val, st, stolen=False)  # noqa: SLF001
                    if cap_s is None:
                        return None
                    added_slots.append(cap_s)

            for k, sl in enumerate(added_slots):
                ost.fields[('l', n_cur + k)] = sl
            tr.folded_vids.add(vid)
            tr.folded_vids.add(ovid)
            tr.vid_mutated_blocks.setdefault(vid, set()).add(blk)
            eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
            return HANDLED

    elif type(other_v) is Const and type(other_v.obj) is tuple:
        tup_obj = other_v.obj
        if n_cur + len(tup_obj) <= MAX_VIRTUAL_LIST_LEN:
            for k, elem_obj in enumerate(tup_obj):
                c_el = Const(obj=elem_obj, type=type(elem_obj))
                ost.fields[('l', n_cur + k)] = FieldSlot(val=c_el, owned=False)
            tr.folded_vids.add(vid)
            tr.vid_mutated_blocks.setdefault(vid, set()).add(blk)
            eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
            return HANDLED

    return None


@_writes.on(group='writes')
def _step_store_list_int(ctx: PeaStepCtx, op: StoreListInt) -> PeaStepResult | None:
    res = get_virtual_for_write(ctx, op)
    if res is None or res is HANDLED:
        return res

    vid, ost = res
    if not isinstance(ost.desc, ListDesc) or ost.fields is None:
        return None

    idx_s = const_int_val(op.args[1])
    n_cur = len(ost.fields)
    if idx_s is None:
        return None
    if idx_s < 0:
        idx_s += n_cur
    if not (0 <= idx_s < n_cur):
        return None

    st = ctx.st
    val_s = op.args[2]
    if type(val_s) is Null or (type(val_s) in VIRTUAL_OP_SET and val_s not in st.aliases):
        return None

    blk = ctx.blk
    new_slot_s = ctx.stepper._capture_ref_slot(vid, blk, op, val_s, st, stolen=op.owned)  # noqa: SLF001
    if new_slot_s is None:
        return None

    tr = ctx.tracker
    eff = ctx.effects
    fk_l: FieldKey = ('l', idx_s)
    prev_slot_l = ost.fields[fk_l]
    prev_is_dtor_l = (
        vid in tr.vid_dtor_caps and
        prev_slot_l.val in tr.vid_dtor_caps[vid]
    )
    ost.fields[fk_l] = new_slot_s
    tr.folded_vids.add(vid)
    tr.vid_mutated_blocks.setdefault(vid, set()).add(blk)

    if prev_is_dtor_l:
        tr.vid_dtor_caps[vid].remove(prev_slot_l.val)
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=vid, val=prev_slot_l.val))
    else:
        st.null_markers[op] = vid
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
    return HANDLED


@_writes.on(group='writes')
def _step_store_dict_item(ctx: PeaStepCtx, op: StoreDictItem) -> PeaStepResult | None:
    res = get_virtual_for_write(ctx, op)
    if res is None or res is HANDLED:
        return res

    vid, ost = res
    if not isinstance(ost.desc, DictDesc) or ost.fields is None:
        return None

    k_val = op.args[1]
    ck = canon_dict_key(k_val)
    if ck is None:
        return None

    fk_d: FieldKey = ('d', ck)
    if fk_d not in ost.fields and len(ost.fields) >= MAX_VIRTUAL_DICT_ITEMS:
        return None

    st = ctx.st
    val_d = op.args[2]
    if type(val_d) is Null or (type(val_d) in VIRTUAL_OP_SET and val_d not in st.aliases):
        return None

    blk = ctx.blk
    orig_k_meta = ost.fields[fk_d].meta if fk_d in ost.fields else k_val
    new_slot_d = ctx.stepper._capture_ref_slot(  # noqa: SLF001
        vid,
        blk,
        op,
        val_d,
        st,
        stolen=op.owned,
        meta=orig_k_meta,
    )
    if new_slot_d is None:
        return None

    tr = ctx.tracker
    eff = ctx.effects
    prev_slot_d = ost.fields.get(fk_d)
    prev_is_dtor_d = (
        prev_slot_d is not None and
        vid in tr.vid_dtor_caps and
        prev_slot_d.val in tr.vid_dtor_caps[vid]
    )
    ost.fields[fk_d] = new_slot_d
    tr.folded_vids.add(vid)
    tr.vid_mutated_blocks.setdefault(vid, set()).add(blk)

    if prev_is_dtor_d and prev_slot_d is not None:
        tr.vid_dtor_caps[vid].remove(prev_slot_d.val)
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=vid, val=prev_slot_d.val))
    else:
        st.null_markers[op] = vid
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
    return HANDLED


@_writes.on(group='writes')
def _step_dict_pop(ctx: PeaStepCtx, op: DictPop) -> PeaStepResult | None:
    res = get_virtual_for_write(ctx, op)
    if res is None or res is HANDLED:
        return res

    vid, ost = res
    if not isinstance(ost.desc, DictDesc) or ost.fields is None:
        return None

    ck = canon_dict_key(op.args[1])
    if ck is None:
        return None

    blk = ctx.blk
    tr = ctx.tracker
    eff = ctx.effects
    fk_p: FieldKey = ('d', ck)
    if fk_p in ost.fields:
        popped_d = ost.fields[fk_p]
        if vid in tr.vid_dtor_caps and popped_d.val in tr.vid_dtor_caps[vid]:
            del ost.fields[fk_p]
            tr.vid_mutated_blocks.setdefault(vid, set()).add(blk)
            tr.vid_dtor_caps[vid].remove(popped_d.val)
            eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=vid, val=popped_d.val))
            tr.folded_vids.add(vid)
            return HANDLED

        if ctx.stepper._emit_slot_read_fold(blk, op, vid, popped_d, ctx.st, is_borrowed_read=False):  # noqa: SLF001
            del ost.fields[fk_p]
            tr.vid_mutated_blocks.setdefault(vid, set()).add(blk)
            return HANDLED
        return None

    if op.has_default and len(op.args) == 3:
        return emit_dict_default_fold(ctx, op, vid, op.args[2])

    return None


@_writes.on(group='writes')
def _step_store_field(ctx: PeaStepCtx, op: StoreField) -> PeaStepResult | None:
    res = get_virtual_for_write(ctx, op)
    if res is None or res is HANDLED:
        return res

    vid, ost = res
    if ost.fields is None:
        return None

    desc = ost.desc
    if isinstance(desc, AllocDesc):
        if desc.version and op.version and op.version != desc.version:
            return None
        # Forbid overlapping member offset.
        if any(fk[0] == 'm' and fk[1] == op.offset for fk in ost.fields):
            return None
        fk: FieldKey = ('f', op.offset)
        meta: ta.Any = (op.attr, op.slot)
    elif isinstance(desc, RecordDesc) and op.offset in desc.offset_to_idx:
        fk = ('r', desc.offset_to_idx[op.offset])
        meta = None
    else:
        return None

    st = ctx.st
    val = op.args[1]
    if type(val) is Null or (type(val) in VIRTUAL_OP_SET and val not in st.aliases):
        return None

    blk = ctx.blk
    new_slot = ctx.stepper._capture_ref_slot(vid, blk, op, val, st, stolen=op.owned, meta=meta)  # noqa: SLF001
    if new_slot is None:
        return None

    tr = ctx.tracker
    eff = ctx.effects
    prev_slot = ost.fields.get(fk)
    # If overwriting a non-nofin captured field, preserve exact `__del__` ordering.
    prev_is_dtor = (
        prev_slot is not None and
        vid in tr.vid_dtor_caps and
        prev_slot.val in tr.vid_dtor_caps[vid]
    )
    if prev_is_dtor and not op.keeps:
        tr.never_virtual_vids.add(vid)
        return None

    ost.fields[fk] = new_slot
    tr.folded_vids.add(vid)
    tr.vid_mutated_blocks.setdefault(vid, set()).add(blk)

    if op.keeps:
        if prev_is_dtor and prev_slot is not None:
            tr.vid_dtor_caps[vid].remove(prev_slot.val)
            eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=vid, val=prev_slot.val))
        else:
            st.null_markers[op] = vid
            eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
    else:
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
    return HANDLED


@_writes.on(group='writes')
def _step_store_member(ctx: PeaStepCtx, op: StoreMember) -> PeaStepResult | None:
    res = get_virtual_for_write(ctx, op)
    if res is None or res is HANDLED:
        return res

    vid, ost = res
    if not isinstance(ost.desc, AllocDesc) or ost.fields is None:
        return None

    if ('f', op.offset) in ost.fields:
        return None

    mv = op.args[1]
    if type(mv) in VIRTUAL_OP_SET:
        return None

    m_infallible = (not op.checked) or op.kind in ('i64', 'f64', 'bool')
    if not m_infallible and (bounds := MEMBER_INT_BOUNDS.get(op.kind)) is not None:
        m_infallible = (
            (type(mv) is ConstInt and bounds[0] <= mv.value <= bounds[1]) or
            (type(mv) is LoadMember and mv.kind == op.kind)
        )

    blk = ctx.blk
    tr = ctx.tracker
    eff = ctx.effects
    if not m_infallible:
        if op.kind not in MEMBER_INT_BOUNDS or op.state is None:
            return None
        ctx.stepper._record_state_snapshot(blk, op, ctx.st)  # noqa: SLF001
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='checked_member', vid=vid, val=mv, extra=op.kind))
    else:
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))

    ost.fields[('m', op.offset, op.kind)] = FieldSlot(val=mv, owned=False, meta=op.attr)
    tr.folded_vids.add(vid)
    tr.vid_mutated_blocks.setdefault(vid, set()).add(blk)
    return HANDLED


# 7. Virtual 2-tuple comparison consumer rules


_tuple2 = RuleBuilder[PeaStepCtx, PeaStepResult](name='pea_tuple2')


@_tuple2.on(group='tuple2')
def _step_tuple_equal(ctx: PeaStepCtx, op: TupleEqual) -> PeaStepResult | None:
    st = ctx.st
    t0 = get_t2(st, op.args[0])
    t1 = get_t2(st, op.args[1])
    if (t0 is not None) != (t1 is not None):
        vid, r0, r1 = t0 if t0 is not None else check.not_none(t1)
        other = op.args[1] if t0 is not None else op.args[0]
        esc = escape_folded_args(ctx, op, (r0, r1, other), (vid,))
        if esc is not None:
            er0, er1, eother = esc
            ctx.stepper._record_state_snapshot(ctx.blk, op, st)  # noqa: SLF001
            ctx.effects.block_folds[ctx.blk].append(
                FoldOp(block=ctx.blk, op=op, kind='tuple2_eq', vid=vid, extra=(er0, er1, eother)),
            )
            ctx.tracker.folded_vids.add(vid)
            return HANDLED
    return None


@_tuple2.on(group='tuple2')
def _step_tuple_compare(ctx: PeaStepCtx, op: TupleCompare) -> PeaStepResult | None:
    if op.left_n != 0 or op.right_n != 0:
        return None

    st = ctx.st
    blk = ctx.blk
    tr = ctx.tracker
    eff = ctx.effects
    t0 = get_t2(st, op.args[0])
    t1 = get_t2(st, op.args[1])

    if t0 is not None and t1 is not None and op.args[0] is not op.args[1]:
        v0, a0, a1 = t0
        v1, b0, b1 = t1
        esc = escape_folded_args(ctx, op, (a0, a1, b0, b1), (v0, v1))
        if esc is not None:
            ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
            eff.block_folds[blk].append(FoldOp(
                block=blk,
                op=op,
                kind='tuple2_cmp',
                vid=v0,
                extra=(2, 2, esc),
            ))
            tr.folded_vids.add(v0)
            tr.folded_vids.add(v1)
            return HANDLED

    if (t0 is not None) != (t1 is not None):
        if t0 is not None:
            vid, r0, r1 = t0
            esc = escape_folded_args(ctx, op, (r0, r1, op.args[1]), (vid,))
            if esc is None:
                return None
            ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
            eff.block_folds[blk].append(FoldOp(
                block=blk,
                op=op,
                kind='tuple2_cmp',
                vid=vid,
                extra=(2, 0, esc),
            ))
        else:
            vid, r0, r1 = check.not_none(t1)
            esc = escape_folded_args(ctx, op, (op.args[0], r0, r1), (vid,))
            if esc is None:
                return None
            ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
            eff.block_folds[blk].append(FoldOp(
                block=blk,
                op=op,
                kind='tuple2_cmp',
                vid=vid,
                extra=(0, 2, esc),
            ))
        tr.folded_vids.add(vid)
        return HANDLED

    return None


READ_STEP_RULES: RuleSet[PeaStepCtx, PeaStepResult] = _reads.build()
WRITE_STEP_RULES: RuleSet[PeaStepCtx, PeaStepResult] = _writes.build()
TUPLE2_STEP_RULES: RuleSet[PeaStepCtx, PeaStepResult] = _tuple2.build()
