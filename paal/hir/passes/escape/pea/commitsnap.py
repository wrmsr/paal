"""Deferred materialization and cold `FrameState` virtual-snapshot emission for PEA commit."""
import typing as ta

from .....utils import check
from ....ir.graphs import STATE_TERM_TYPES
from ....ir.graphs import Block
from ....ir.ops import AllocInstance
from ....ir.ops import BoolNot
from ....ir.ops import BoxBool
from ....ir.ops import BoxFloat
from ....ir.ops import BoxInt
from ....ir.ops import BuildDict
from ....ir.ops import BuildEmptyDict
from ....ir.ops import BuildList
from ....ir.ops import BuildTuple
from ....ir.ops import CallRecord
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import Dup
from ....ir.ops import GuardCell
from ....ir.ops import GuardClassVersion
from ....ir.ops import GuardFunction
from ....ir.ops import ListAppend
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import StoreField
from ....ir.ops import StoreLocal
from ....ir.ops import StoreMember
from ....ir.ops import VirtualDict
from ....ir.ops import VirtualList
from ....ir.ops import VirtualRecord
from ....ir.ops import VirtualTuple
from ....ir.reps import Rep
from ....ir.states import FrameState
from ....ir.values import Value
from ..common import replace_virtual_state
from ..common import term_state_of
from .effects import MatRequest
from .effects import SnapshotReq
from .model import AllocDesc
from .model import DictDesc
from .model import FieldKey
from .model import FieldSlot
from .model import ListDesc
from .model import ObjectDesc
from .model import RecordDesc
from .model import TupleDesc
from .model import VId


if ta.TYPE_CHECKING:
    from .commit import _Committer


##


VrCache: ta.TypeAlias = dict[tuple[VId, tuple[tuple[FieldKey, ta.Any], ...]], Op]


##
# Record guards and deferred materializations


def emit_record_guards(
        cm: _Committer,
        out_ops: list[Op],
        desc: RecordDesc,
        cr: Op,
        snap: SnapshotReq | None,
        blk_vr_cache: VrCache,
) -> None:
    g = cm._g  # noqa: SLF001
    st = cr.state
    if snap is not None and st is not None:
        st = build_patched_state(cm, out_ops, st, snap, blk_vr_cache)

    out_ops.append(ta.cast(Op, g.add(GuardClassVersion(
        args=[desc.cls_val],
        version=desc.version,
        state=st,
    ))))

    out_ops.append(ta.cast(Op, g.add(GuardFunction(
        func=desc.init_fn,
        code=desc.init_fn.__code__,
        defaults=desc.init_fn.__defaults__,
        version=desc.init_ver,
        own=True,
        state=st,
    ))))

    if desc.cell_obj is not None:
        out_ops.append(ta.cast(Op, g.add(GuardCell(
            cell=desc.cell_obj,
            obj=desc.cell_want,
            state=st,
        ))))


def safe_mat_state(
        cm: _Committer,
        out_ops: list[Op],
        mr: MatRequest,
        desc: ObjectDesc,
        blk_vr_cache: VrCache,
) -> FrameState:
    """
    Return a dominating `FrameState` suitable for OOM-only unwinding on `AllocInstance`/`StoreField(fresh)`:
    never returns raw unpatched `mr.state` (which could contain deleted virtual SSA values).
    """

    if mr.state is not None:
        if mr.mat_snap is not None:
            return build_patched_state(cm, out_ops, mr.state, mr.mat_snap, blk_vr_cache)
        return FrameState(mr.state.instr, (), (), (), (), None)

    if desc.alloc_op.state is not None:
        return FrameState(desc.alloc_op.state.instr, (), (), (), (), None)

    return FrameState(cm._g.decoded.instrs[0], (), (), (), (), None)  # noqa: SLF001


def _emit_mat_tuple(cm: _Committer, out_ops: list[Op], mr: MatRequest, desc: TupleDesc) -> Value:
    g = cm._g  # noqa: SLF001
    elems: list[Value] = []
    owned_flags: list[bool] = []
    for k in range(desc.size):
        slot = mr.fields[('t', k)]
        n_before = len(out_ops)
        ev = cm._coerce_to_rep(out_ops, slot.val, Rep.REF)  # noqa: SLF001
        elems.append(ev)
        is_fresh_box = len(out_ops) > n_before and isinstance(ev, (BoxInt, BoxFloat, BoxBool))
        owned_flags.append(is_fresh_box)

    bt = ta.cast(Op, g.add(BuildTuple(args=elems, owned=tuple(owned_flags), type=tuple)))
    out_ops.append(bt)
    return bt


def _emit_mat_list(cm: _Committer, out_ops: list[Op], mr: MatRequest) -> Value:
    g = cm._g  # noqa: SLF001
    n_lst = len(mr.fields)
    elems_l: list[Value] = []
    owned_l: list[bool] = []
    for k in range(n_lst):
        slot = mr.fields[('l', k)]
        n_before = len(out_ops)
        ev = cm._coerce_to_rep(out_ops, slot.val, Rep.REF)  # noqa: SLF001
        elems_l.append(ev)
        is_fresh_box = len(out_ops) > n_before and isinstance(ev, (BoxInt, BoxFloat, BoxBool))
        owned_l.append(is_fresh_box)

    head_n = min(n_lst, 8)
    bl = ta.cast(Op, g.add(BuildList(
        args=elems_l[:head_n],
        owned=tuple(owned_l[:head_n]),
        type=list,
    )))
    out_ops.append(bl)

    for k in range(head_n, n_lst):
        out_ops.append(ta.cast(Op, g.add(ListAppend(
            args=[bl, elems_l[k]],
            owned=owned_l[k],
        ))))

    return bl


def _emit_mat_dict(cm: _Committer, out_ops: list[Op], mr: MatRequest) -> Value:
    g = cm._g  # noqa: SLF001
    if not mr.fields:
        bd = ta.cast(Op, g.add(BuildEmptyDict(type=dict)))
        out_ops.append(bd)
        return bd

    kv_args: list[Value] = []
    kv_owned: list[bool] = []
    for slot in mr.fields.values():
        k_meta = check.isinstance(slot.meta, Const)
        k_op = ta.cast(Op, g.add(Const(obj=k_meta.obj, type=type(k_meta.obj))))
        out_ops.append(k_op)

        n_before = len(out_ops)
        vv = cm._coerce_to_rep(out_ops, slot.val, Rep.REF)  # noqa: SLF001
        is_fresh_box = len(out_ops) > n_before and isinstance(vv, (BoxInt, BoxFloat, BoxBool))

        kv_args.append(k_op)
        kv_args.append(vv)
        kv_owned.append(False)
        kv_owned.append(is_fresh_box)

    bd = ta.cast(Op, g.add(BuildDict(
        args=kv_args,
        owned=tuple(kv_owned),
        type=dict,
    )))
    out_ops.append(bd)
    return bd


def _emit_mat_alloc(
        cm: _Committer,
        out_ops: list[Op],
        mr: MatRequest,
        desc: AllocDesc,
        mat_state: FrameState,
) -> Value:
    g = cm._g  # noqa: SLF001
    # Match `instr` to `mat_state`'s own frame (outer or active spliced callee) rather than the original allocation
    # site, which may live inside a different `try`/`except` block or a spliced callee with disjoint handler offsets.
    mat_instr = mat_state.callee.instr if mat_state.callee is not None else mat_state.instr
    ai = ta.cast(Op, g.add(AllocInstance(
        cls=desc.cls,
        version=desc.version,
        instr=mat_instr,
        state=mat_state,
        type=desc.cls,
    )))
    out_ops.append(ai)

    iter_fks = (
        list(mr.fields.keys())
        if desc.cls.__dictoffset__ != 0 else
        sorted(mr.fields.keys(), key=lambda k: (k[1], k[0]))
    )
    for fk in iter_fks:
        slot = mr.fields[fk]
        if fk[0] == 'f':
            off = fk[1]
            attr, is_slot = slot.meta if isinstance(slot.meta, tuple) else ('', True)
            fv = cm._coerce_to_rep(out_ops, slot.val, Rep.REF)  # noqa: SLF001
            is_fresh_box = isinstance(fv, (BoxInt, BoxFloat, BoxBool)) and fv in out_ops
            out_ops.append(ta.cast(Op, g.add(StoreField(
                args=[ai, fv],
                offset=off,
                attr=attr,
                version=desc.version,
                slot=is_slot,
                fresh=True,
                owned=is_fresh_box,
                keeps=False,
                instr=mat_instr,
                state=mat_state,
            ))))

        elif fk[0] == 'm':
            off, mkind = fk[1], fk[2]
            attr = slot.meta if isinstance(slot.meta, str) else ''
            mv = cm._emit_const_for_sentinel(out_ops, cm._resolve(slot.val))  # noqa: SLF001
            out_ops.append(ta.cast(Op, g.add(StoreMember(
                args=[ai, mv],
                offset=off,
                kind=mkind,
                attr=attr,
                cls=desc.cls,
                via_object_setattr=(desc.cls.__setattr__ is not object.__setattr__),
                checked=False,
                state=None,
            ))))

    return ai


def _emit_mat_record(
        cm: _Committer,
        out_ops: list[Op],
        mr: MatRequest,
        desc: RecordDesc,
        mat_state: FrameState,
) -> Value:
    g = cm._g  # noqa: SLF001
    mat_instr = mat_state.callee.instr if mat_state.callee is not None else mat_state.instr
    if desc.cls.__dictoffset__ == 0:
        # Slotted dataclass: direct `AllocInstance` + `StoreField(fresh=True)` (frameless-safe & zero guards)
        ai = ta.cast(Op, g.add(AllocInstance(
            cls=desc.cls,
            version=desc.version,
            instr=mat_instr,
            state=mat_state,
            type=desc.cls,
        )))
        out_ops.append(ai)

        for off, fidx in sorted(desc.offset_to_idx.items()):
            slot = mr.fields[('r', fidx)]
            fv = cm._coerce_to_rep(out_ops, slot.val, Rep.REF)  # noqa: SLF001
            is_fresh_box = isinstance(fv, (BoxInt, BoxFloat, BoxBool)) and fv in out_ops
            out_ops.append(ta.cast(Op, g.add(StoreField(
                args=[ai, fv],
                offset=off,
                attr='',
                version=desc.version,
                slot=True,
                fresh=True,
                owned=is_fresh_box,
                keeps=False,
                instr=mat_instr,
                state=mat_state,
            ))))
        return ai

    # Dict-backed dataclass: emit unchecked `CallRecord` (`emit_record_guards` already ran all semantic guards at
    # the original allocation site, and `mat_state` from `safe_mat_state` is OOM-only and must never deopt-leave).
    fargs: list[Value] = []
    temp_boxes: list[Op] = []
    for k in range(desc.nfields):
        slot = mr.fields[('r', k)]
        fv = cm._coerce_to_rep(out_ops, slot.val, Rep.REF)  # noqa: SLF001
        fargs.append(fv)
        if isinstance(fv, (BoxInt, BoxFloat, BoxBool)) and fv in out_ops:
            temp_boxes.append(fv)

    cell_cr = desc.alloc_op.cell if isinstance(desc.alloc_op, CallRecord) else 0
    c_cls_cr = ta.cast(Op, g.add(Const(obj=desc.cls, type=type)))
    c_null_cr = ta.cast(Op, g.add(Null()))
    out_ops.append(c_cls_cr)
    out_ops.append(c_null_cr)
    cr = ta.cast(Op, g.add(CallRecord(
        args=[c_cls_cr, c_null_cr, *fargs],
        ctor=desc.ctor,
        cell=cell_cr,
        instr=mat_instr,
        pure=True,
        unchecked=True,
        state=mat_state,
        type=desc.cls,
    )))
    out_ops.append(cr)
    for tb in temp_boxes:
        out_ops.append(ta.cast(Op, g.add(Close(args=[tb]))))
    return cr


def emit_mat_request(
        cm: _Committer,
        blk: Block,
        out_ops: list[Op],
        mr: MatRequest,
        blk_vr_cache: VrCache,
) -> None:
    g = cm._g  # noqa: SLF001
    desc = cm._plan.descs[mr.vid]  # noqa: SLF001
    mat_state = safe_mat_state(cm, out_ops, mr, desc, blk_vr_cache)

    if isinstance(desc, TupleDesc):
        mat_op = _emit_mat_tuple(cm, out_ops, mr, desc)

    elif isinstance(desc, ListDesc):
        mat_op = _emit_mat_list(cm, out_ops, mr)

    elif isinstance(desc, DictDesc):
        mat_op = _emit_mat_dict(cm, out_ops, mr)

    elif isinstance(desc, AllocDesc):
        mat_op = _emit_mat_alloc(cm, out_ops, mr, desc, mat_state)

    elif isinstance(desc, RecordDesc):
        mat_op = _emit_mat_record(cm, out_ops, mr, desc, mat_state)

    else:
        raise TypeError(f'unsupported ObjectDesc: {type(desc).__name__}')

    cm._repl[mr.placeholder] = mat_op  # noqa: SLF001

    # If bound in frame local(s), transfer ownership of `mat_op` into the first local (zero Dup) and
    # `Dup(mat_op)` into any additional aliased locals so `f_locals[idx] is mat_op` holds with balanced refcounts.
    if mr.into_locals:
        out_ops.append(ta.cast(Op, g.add(StoreLocal(index=mr.into_locals[0], args=[mat_op]))))
        for extra_idx in mr.into_locals[1:]:
            d = ta.cast(Op, g.add(Dup(args=[mat_op], type=desc.cls)))
            out_ops.append(d)
            out_ops.append(ta.cast(Op, g.add(StoreLocal(index=extra_idx, args=[d]))))

    elif mr.is_nested_mat:
        cm._nested_mats.append(mat_op)  # noqa: SLF001


##
# Cold FrameState virtual snapshot construction and patching


def build_virtual_snapshot_op(
        cm: _Committer,
        out_ops: list[Op],
        vid: VId,
        fields: dict[FieldKey, FieldSlot],
        cache: dict[VId, Op],
        blk_vr_cache: VrCache,
        nested_fields: ta.Mapping[VId, dict[FieldKey, FieldSlot]] = {},
        _visiting: set[VId] | None = None,
        *,
        nullable_flag: Value | None = None,
) -> Op:
    """Build (or reuse across dominated blocks) a `VirtualRecord`/`VirtualTuple` op capturing `vid`'s fields."""

    if nullable_flag is None and vid in cache:
        return cache[vid]
    visiting = _visiting if _visiting is not None else set()
    visiting.add(vid)

    g = cm._g  # noqa: SLF001
    desc = cm._plan.descs[vid]  # noqa: SLF001

    def _snap_val(slot: FieldSlot) -> Value:
        if (
            slot.vid is not None and
            slot.vid in cm._plan.active_vids and  # noqa: SLF001
            slot.vid not in visiting and
            slot.vid in nested_fields
        ):
            return build_virtual_snapshot_op(
                cm,
                out_ops,
                slot.vid,
                nested_fields[slot.vid],
                cache,
                blk_vr_cache,
                nested_fields,
                visiting,
            )
        rv = cm._resolve(slot.val)  # noqa: SLF001
        return cm._emit_const_for_sentinel(out_ops, rv)  # noqa: SLF001

    def _lookup_dom_vr(key: ta.Any) -> Op | None:
        for def_b, cached_op in cm._dom_vr_cache.get(key, ()):  # noqa: SLF001
            if cm._doms(def_b, cm._cur_blk):  # noqa: SLF001
                return cached_op
        return None

    nf_val: Value | None = None
    if nullable_flag is not None:
        nf_val = cm._emit_const_for_sentinel(out_ops, cm._resolve(nullable_flag))  # noqa: SLF001

    if isinstance(desc, TupleDesc):
        targs = [_snap_val(fields[('t', k)]) for k in range(desc.size)]
        dom_sig: ta.Any = ('tuple', vid, desc.size, tuple(targs))
        if (cached := _lookup_dom_vr(dom_sig)) is not None:
            cache[vid] = cached
            return cached

        vt = ta.cast(Op, g.add(VirtualTuple(args=targs)))
        out_ops.append(vt)
        cache[vid] = vt
        cm._dom_vr_cache.setdefault(dom_sig, []).append((cm._cur_blk, vt))  # noqa: SLF001
        return vt

    if isinstance(desc, ListDesc):
        n_lst_s = len(fields)
        lvals = [_snap_val(fields[('l', k)]) for k in range(n_lst_s)]
        dom_sig = ('list', vid, nf_val, tuple(lvals))
        if (cached := _lookup_dom_vr(dom_sig)) is not None:
            if nf_val is None:
                cache[vid] = cached
            return cached

        largs = [nf_val, *lvals] if nf_val is not None else lvals
        vl = ta.cast(Op, g.add(VirtualList(
            args=largs,
            nullable=(nf_val is not None),
        )))
        out_ops.append(vl)
        if nf_val is None:
            cache[vid] = vl
        cm._dom_vr_cache.setdefault(dom_sig, []).append((cm._cur_blk, vl))  # noqa: SLF001
        return vl

    if isinstance(desc, DictDesc):
        d_items: list[tuple[object, type, Value]] = []
        for slot in fields.values():
            k_meta = check.isinstance(slot.meta, Const)
            d_items.append((k_meta.obj, type(k_meta.obj), _snap_val(slot)))

        dom_sig = ('dict', vid, nf_val, tuple(d_items))
        if (cached := _lookup_dom_vr(dom_sig)) is not None:
            if nf_val is None:
                cache[vid] = cached
            return cached

        dargs: list[Value] = [nf_val] if nf_val is not None else []
        for k_obj, k_cls, v_snap in d_items:
            k_op = ta.cast(Op, g.add(Const(obj=k_obj, type=k_cls)))
            out_ops.append(k_op)
            dargs.append(k_op)
            dargs.append(v_snap)

        vd = ta.cast(Op, g.add(VirtualDict(
            args=dargs,
            nullable=(nf_val is not None),
        )))
        out_ops.append(vd)
        if nf_val is None:
            cache[vid] = vd
        cm._dom_vr_cache.setdefault(dom_sig, []).append((cm._cur_blk, vd))  # noqa: SLF001
        return vd

    if isinstance(desc, RecordDesc):
        fvals_r = [_snap_val(fields[('r', k)]) for k in range(desc.nfields)]
        dom_sig = ('record', vid, desc.cls, desc.ctor, nf_val, tuple(fvals_r))
        if (cached := _lookup_dom_vr(dom_sig)) is not None:
            if nf_val is None:
                cache[vid] = cached
            return cached

        c_cls_r = ta.cast(Op, g.add(Const(obj=desc.cls, type=type)))
        out_ops.append(c_cls_r)
        rargs = [c_cls_r, nf_val, *fvals_r] if nf_val is not None else [c_cls_r, *fvals_r]
        vr = ta.cast(Op, g.add(VirtualRecord(
            args=rargs,
            ctor=desc.ctor,
            type=desc.cls,
            owned_mask=0,
            nullable=(nf_val is not None),
        )))
        out_ops.append(vr)
        if nf_val is None:
            cache[vid] = vr
        cm._dom_vr_cache.setdefault(dom_sig, []).append((cm._cur_blk, vr))  # noqa: SLF001
        return vr

    check.isinstance(desc, AllocDesc)
    store_items: list[tuple[int, str, str, Value]] = []
    for fk, slot in fields.items():
        if fk[0] == 'f':
            off = fk[1]
            attr, is_slot = slot.meta if isinstance(slot.meta, tuple) else ('', True)
            st_kind = 'obj' if is_slot else 'inline_obj'
            store_items.append((off, st_kind, attr, _snap_val(slot)))
        elif fk[0] == 'm':
            off, mkind = fk[1], fk[2]
            attr = slot.meta if isinstance(slot.meta, str) else ''
            store_items.append((off, mkind, attr, _snap_val(slot)))

    if desc.cls.__dictoffset__ == 0:
        store_items.sort(key=lambda it: it[0])
    alloc_stores = tuple((off, kind, attr) for off, kind, attr, _ in store_items)
    fvals_a = tuple(v for _, _, _, v in store_items)
    dom_sig = ('alloc', vid, desc.cls, alloc_stores, nf_val, fvals_a)
    if (cached := _lookup_dom_vr(dom_sig)) is not None:
        if nf_val is None:
            cache[vid] = cached
        return cached

    c_cls = ta.cast(Op, g.add(Const(obj=desc.cls, type=type)))
    out_ops.append(c_cls)
    a_args = [c_cls, nf_val, *fvals_a] if nf_val is not None else [c_cls, *fvals_a]
    vr_a = ta.cast(Op, g.add(VirtualRecord(
        args=a_args,
        ctor=None,
        alloc_stores=alloc_stores,
        type=desc.cls,
        owned_mask=0,
        nullable=(nf_val is not None),
    )))
    out_ops.append(vr_a)
    if nf_val is None:
        cache[vid] = vr_a
    cm._dom_vr_cache.setdefault(dom_sig, []).append((cm._cur_blk, vr_a))  # noqa: SLF001
    return vr_a


def build_patched_state(
        cm: _Committer,
        out_ops: list[Op],
        st: FrameState,
        snap: SnapshotReq,
        blk_vr_cache: VrCache,
) -> FrameState:
    vr_cache: dict[VId, Op] = {}
    cur = snap.rewind_state if snap.rewind_state is not None else st
    if snap.escaped_val_repl:
        resolved_erepl = {
            k: cm._emit_const_for_sentinel(out_ops, cm._resolve(v))  # noqa: SLF001
            for k, v in snap.escaped_val_repl.items()
        }
        cur = cur.replaced(resolved_erepl)

    if snap.strip_drops:
        cur = FrameState(
            cur.instr,
            cur.stack,
            cur.pending,
            cur.live,
            tuple(v for v in cur.drops if v not in snap.strip_drops),
            cur.callee,
        )

    # Group value_snaps by `vid` so aliases share the same `VirtualRecord`/`VirtualTuple` op (preserving identity)
    by_vid: dict[VId, tuple[set[Value], dict[FieldKey, FieldSlot]]] = {}
    for val, (vid, fields) in snap.value_snaps.items():
        entry = by_vid.get(vid)
        if entry is None:
            by_vid[vid] = ({val}, fields)
        else:
            entry[0].add(val)

    for vid, (targets, fields) in by_vid.items():
        vr_op = build_virtual_snapshot_op(
            cm,
            out_ops,
            vid,
            fields,
            vr_cache,
            blk_vr_cache,
            snap.nested_fields,
        )
        cur = replace_virtual_state(cur, targets, vr_op)

    if snap.nullable_snaps:
        n_by_key: dict[tuple[VId, Value], tuple[set[Value], dict[FieldKey, FieldSlot]]] = {}
        for val, (vid, is_n, fields) in snap.nullable_snaps.items():
            nkey = (vid, is_n)
            nentry = n_by_key.get(nkey)
            if nentry is None:
                n_by_key[nkey] = ({val}, fields)
            else:
                nentry[0].add(val)

        for (vid, is_n), (targets, fields) in n_by_key.items():
            nvr_op = build_virtual_snapshot_op(
                cm,
                out_ops,
                vid,
                fields,
                vr_cache,
                blk_vr_cache,
                snap.nested_fields,
                nullable_flag=is_n,
            )
            cur = replace_virtual_state(cur, targets, nvr_op)

    for lidx, (vid, fields, live_flag) in sorted(snap.pending_locals.items()):
        vr_op = build_virtual_snapshot_op(
            cm,
            out_ops,
            vid,
            fields,
            vr_cache,
            blk_vr_cache,
            snap.nested_fields,
        )
        add_live: tuple[int, Value] | None = None
        if live_flag is not None:
            if isinstance(live_flag, BoolNot) and live_flag.number < 0:
                arg = cm._resolve(live_flag.args[0])  # noqa: SLF001
                bn = ta.cast(Op, cm._g.add(BoolNot(args=[arg])))  # noqa: SLF001
                out_ops.append(bn)
                add_live = (lidx, bn)
            else:
                add_live = (lidx, cm._resolve(live_flag))  # noqa: SLF001

        cur = replace_virtual_state(
            cur,
            frozenset(),
            vr_op,
            add_pending=(lidx, vr_op),
            add_live=add_live,
        )

    return cur


def apply_snapshot(
        cm: _Committer,
        blk: Block,
        out_ops: list[Op],
        op: Op,
        snap: SnapshotReq,
        blk_vr_cache: VrCache,
) -> None:
    if op.state is None:
        return
    op.state = build_patched_state(cm, out_ops, op.state, snap, blk_vr_cache)


def apply_term_snapshot(
        cm: _Committer,
        blk: Block,
        out_ops: list[Op],
        term: ta.Any,
        snap: SnapshotReq,
        blk_vr_cache: VrCache,
) -> None:
    ts = term_state_of(term)
    if ts is None:
        return
    if isinstance(term, STATE_TERM_TYPES):
        term.state = build_patched_state(cm, out_ops, ts, snap, blk_vr_cache)
