"""Virtual composite & virtual iterator materialization and virtual range setup lowering."""
import typing as ta

from ... import _rt
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import BoxBool
from ..ir.ops import Const
from ..ir.ops import ConstInt
from ..ir.ops import Null
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDict
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualList
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualSetIter
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualTupleIter
from ..ir.optraits import is_virtual_composite
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.values import Value


if ta.TYPE_CHECKING:
    from .mirlowering import Lowerer


##


_LL = _rt.get_ll_layout()

VirtualComposite: ta.TypeAlias = (
    VirtualTuple |
    VirtualList |
    VirtualDict |
    VirtualEmptyDict |
    VirtualBoundMethod |
    VirtualRecord
)


def _value_to_sr(
        lo: Lowerer,
        a: Value,
        temps_out: list[MirValue] | None = None,
) -> MirValue:
    b = lo.b
    sr: MirValue
    if a.rep in (Rep.INT, Rep.FLOAT):
        sr = b.sr_steal(lo.box(lo.val(a), a.rep))
        if temps_out is not None:
            temps_out.append(sr)
    elif a.rep is Rep.BOOL:
        sr = lo.bool_ref(lo.val(a))
    elif is_virtual_composite(a):
        sr = materialize_virtual(lo, a)
        if temps_out is not None:
            temps_out.append(sr)
    elif isinstance(a, (Const, Null, BoxBool)):
        sr = lo.val(a)
    else:
        sr = b.sr_borrow(lo.val(a))
    return sr


def _with_nullable_diamond(
        lo: Lowerer,
        cold: bool,
        is_none_arg: Value,
        build_fn: ta.Callable[[], MirValue],
) -> MirValue:
    b = lo.b
    is_none_val = lo.val(is_none_arg)
    b_none_lbl = lo.cont(cold=cold)
    b_mat_lbl = lo.cont(cold=cold)
    b_join_lbl = lo.cont(cold=cold)
    b.jnz(is_none_val, b_none_lbl, b_mat_lbl)
    b.block(b_none_lbl, cold=cold)
    none_sr = lo.const(None)
    b.jmp(b_join_lbl)
    b.block(b_mat_lbl, cold=cold)
    saved_vc = lo._virt_cache  # noqa: SLF001
    lo._virt_cache = None  # noqa: SLF001
    try:
        made_sr = build_fn()
    finally:
        lo._virt_cache = saved_vc  # noqa: SLF001
    mat_end_lbl = check.not_none(b.cur_block).label
    b.jmp(b_join_lbl)
    b.block(b_join_lbl, cold=cold)
    res_t = b.tmp()
    b.emit(MirPhi(res_t, Ty.L, ((b_none_lbl, none_sr), (mat_end_lbl, made_sr))))
    return res_t


def _materialize_vr_alloc_stores(
        lo: Lowerer,
        v: VirtualRecord,
        fargs: ta.Sequence[Value],
        cold: bool,
) -> MirValue:
    b = lo.b
    cls_t = check.not_none(v.type)
    cls_ptr = MirConst(id(cls_t))
    tp_alloc = b.load(MirConst(id(cls_t) + _LL['type_alloc_offset']), ty=Ty.L)
    made = check.not_none(b.call(tp_alloc, [(Ty.L, cls_ptr), (Ty.L, MirConst(0))], ty=Ty.L))
    ok = lo.cont(cold=cold)
    b.jnz_nonnull(made, ok, lo.oom())
    b.block(ok, cold=cold)
    for (off, kind, _), a in zip(v.alloc_stores, fargs, strict=True):
        addr = b.add(made, off)
        if kind == 'obj':
            ptr: MirValue
            if a.rep in (Rep.INT, Rep.FLOAT):
                ptr = lo.box(lo.val(a), a.rep)
            elif a.rep is Rep.BOOL:
                ptr = b.sr_as_obj_steal(lo.bool_ref(lo.val(a)))
            elif is_virtual_composite(a):
                ptr = b.sr_as_obj_steal(materialize_virtual(lo, a))
            elif isinstance(a, (Const, BoxBool)):
                ptr = b.sr_as_obj_steal(lo.val(a))
            else:
                ptr = lo.obj(a)
                b.incref(ptr)
            b.store(ptr, addr, ty=Ty.L)
        elif kind == 'bool':
            b.store(lo.val(a), addr, ty=Ty.W, op='storeb')
        elif kind == 'f64':
            b.store(lo.val(a), addr, ty=Ty.D)
        elif kind == 'f32':
            b.store(b.truncd(lo.val(a)), addr, ty=Ty.S)
        elif kind in ('i64', 'u64'):
            b.store(lo.val(a), addr, ty=Ty.L)
        elif kind in ('i8', 'u8'):
            b.store(lo.val(a), addr, ty=Ty.W, op='storeb')
        elif kind in ('i16', 'u16'):
            b.store(lo.val(a), addr, ty=Ty.W, op='storeh')
        elif kind in ('i32', 'u32'):
            b.store(lo.val(a), addr, ty=Ty.W)
        else:
            raise ValueError(f'unknown alloc_store kind: {kind!r}')
    return b.sr_steal(made)


def _materialize_vr_body(
        lo: Lowerer,
        v: VirtualRecord,
        fargs: ta.Sequence[Value],
        cold: bool,
) -> MirValue:
    ctor = v.ctor
    if ctor is None:
        return _materialize_vr_alloc_stores(lo, v, fargs, cold)

    b = lo.b
    callee = lo.obj(v.args[0])
    scratch = lo.scratch
    boxed_temps: list[MirValue] = []
    vr_srs = [_value_to_sr(lo, a, boxed_temps) for a in fargs]
    for k, vr_sr in enumerate(vr_srs):
        b.store(vr_sr, b.add(scratch, 8 * k), ty=Ty.L)
    made = check.not_none(b.call(
        lo.helper('ll_alloc_dataclass_unchecked'),
        [
            (Ty.L, lo.tstate),
            (Ty.L, callee),
            (Ty.L, scratch),
            (Ty.L, MirConst(ctor.nfields)),
            (Ty.L, MirConst(ctor.stores_addr)),
        ],
        ty=Ty.L,
    ))
    for t in boxed_temps:
        b.sr_close(t)
    ok = lo.cont(cold=cold)
    b.jnz_nonnull(made, ok, lo.oom())
    b.block(ok, cold=cold)
    return b.sr_steal(made)


def _materialize_vl_body(lo: Lowerer, elems: ta.Sequence[Value], cold: bool) -> MirValue:
    b = lo.b
    n_el = len(elems)
    if n_el == 0:
        made_l = check.not_none(b.call(lo.helper('PyList_New'), [(Ty.L, MirConst(0))], ty=Ty.L))
        ok_l = lo.cont(cold=cold)
        b.jnz_nonnull(made_l, ok_l, lo.oom())
        b.block(ok_l, cold=cold)
        return b.sr_steal(made_l)

    vl_srs = [_value_to_sr(lo, a) for a in elems]
    scratch = lo.scratch
    for i_el, sr_el in enumerate(vl_srs):
        b.store(sr_el, b.add(scratch, 8 * i_el), ty=Ty.L)
    made_l = check.not_none(b.call(
        lo.helper('ll_make_list_steal'),
        [(Ty.L, scratch), (Ty.L, MirConst(n_el)), (Ty.L, b.tid)],
        ty=Ty.L,
    ))
    ok_l = lo.cont(cold=cold)
    b.jnz_nonnull(made_l, ok_l, lo.oom())
    b.block(ok_l, cold=cold)
    return b.sr_steal(made_l)


def _materialize_vd_body(lo: Lowerer, kv_args: ta.Sequence[Value], cold: bool) -> MirValue:
    b = lo.b
    n_pairs = len(kv_args) // 2
    if n_pairs == 0:
        made_d = check.not_none(b.call(lo.helper('PyDict_New'), [], ty=Ty.L))
        ok_d = lo.cont(cold=cold)
        b.jnz_nonnull(made_d, ok_d, lo.oom())
        b.block(ok_d, cold=cold)
        return b.sr_steal(made_d)

    vd_temps: list[MirValue] = []
    vd_srs = [_value_to_sr(lo, a, vd_temps) for a in kv_args]
    scratch = lo.scratch
    for i_kv, sr_kv in enumerate(vd_srs):
        b.store(sr_kv, b.add(scratch, 8 * i_kv), ty=Ty.L)
    made_d = check.not_none(b.call(
        lo.helper('paal_build_map'),
        [(Ty.L, scratch), (Ty.W, MirConst(n_pairs))],
        ty=Ty.L,
    ))
    for t in vd_temps:
        b.sr_close(t)
    ok_d = lo.cont(cold=cold)
    b.jnz_nonnull(made_d, ok_d, lo.oom())
    b.block(ok_d, cold=cold)
    return b.sr_steal(made_d)


def materialize_virtual(lo: Lowerer, v: VirtualComposite) -> MirValue:
    b = lo.b
    cold = bool(b.cur_block and b.cur_block.cold)
    virt_cache = lo._virt_cache  # noqa: SLF001

    if isinstance(v, VirtualRecord):
        if virt_cache is not None and v in virt_cache:
            return b.sr_dup(virt_cache[v])
        if v.nullable:
            res = _with_nullable_diamond(lo, cold, v.args[1], lambda: _materialize_vr_body(lo, v, v.args[2:], cold))
        else:
            res = _materialize_vr_body(lo, v, v.args[1:], cold)
        if virt_cache is not None:
            virt_cache[v] = res
        return res

    if isinstance(v, VirtualList):
        if virt_cache is not None and v in virt_cache:
            return b.sr_dup(virt_cache[v])
        if v.nullable:
            res_vl = _with_nullable_diamond(lo, cold, v.args[0], lambda: _materialize_vl_body(lo, v.args[1:], cold))
        else:
            res_vl = _materialize_vl_body(lo, v.args, cold)
        if virt_cache is not None:
            virt_cache[v] = res_vl
        return res_vl

    if isinstance(v, VirtualDict):
        if virt_cache is not None and v in virt_cache:
            return b.sr_dup(virt_cache[v])
        if v.nullable:
            res_vd = _with_nullable_diamond(lo, cold, v.args[0], lambda: _materialize_vd_body(lo, v.args[1:], cold))
        else:
            res_vd = _materialize_vd_body(lo, v.args, cold)
        if virt_cache is not None:
            virt_cache[v] = res_vd
        return res_vd

    if isinstance(v, VirtualEmptyDict):
        made = check.not_none(b.call(lo.helper('PyDict_New'), [], ty=Ty.L))
        ok = lo.cont(cold=cold)
        b.jnz_nonnull(made, ok, lo.oom())
        b.block(ok, cold=cold)
        return b.sr_steal(made)

    if isinstance(v, VirtualBoundMethod):
        made = check.not_none(b.call(
            lo.helper('PyMethod_New'),
            [(Ty.L, lo.obj(v.args[0])), (Ty.L, lo.obj(v.args[1]))],
            ty=Ty.L,
        ))
        ok = lo.cont(cold=cold)
        b.jnz_nonnull(made, ok, lo.oom())
        b.block(ok, cold=cold)
        return b.sr_steal(made)

    if virt_cache is not None and v in virt_cache:
        return b.sr_dup(virt_cache[v])
    n = len(v.args)
    if n == 0:
        return lo.const(())
    scratch = lo.scratch
    vt_srs = [_value_to_sr(lo, a) for a in v.args]
    for i, sr in enumerate(vt_srs):
        b.store(sr, b.add(scratch, 8 * i), ty=Ty.L)
    made = check.not_none(b.call(
        lo.helper('ll_make_tuple_steal'),
        [(Ty.L, scratch), (Ty.L, MirConst(n)), (Ty.L, b.tid)],
        ty=Ty.L,
    ))
    ok = lo.cont(cold=cold)
    b.jnz_nonnull(made, ok, lo.oom())
    b.block(ok, cold=cold)
    res_vt = b.sr_steal(made)
    if virt_cache is not None:
        virt_cache[v] = res_vt
    return res_vt


##
# Virtual iterator slot materialization & range iterator init


def _store_mat_iter(lo: Lowerer, it: MirValue, depth: int) -> None:
    b = lo.b
    ok = lo.cont(cold=True)
    b.jnz_nonnull(it, ok, lo.oom())
    b.block(ok, cold=True)
    b.store(b.sr_steal(it), lo.slot(lo.nlp + depth), ty=Ty.L)


def _mat_vseq_or_enum(lo: Lowerer, vsi: VirtualSeqIter | VirtualEnumIter, depth: int) -> None:
    b = lo.b
    idx = b.load(lo._viter_idx[vsi], ty=Ty.L)  # noqa: SLF001
    if isinstance(vsi, VirtualSeqIter) and vsi.sliced:
        need_mat, skip_mat = lo.cont(cold=True), lo.cont(cold=True)
        b.jnz(b.cmp('cnel', idx, -2, ty=Ty.W), need_mat, skip_mat)
        b.block(need_mat, cold=True)
        end_v = b.load(lo._viter_end[vsi], ty=Ty.L)  # noqa: SLF001
        sl_helper = (
            'paal_make_bytes_slice_iter_steal' if vsi.kind is bytes else
            'paal_make_tuple_slice_iter_steal' if vsi.kind is tuple else
            'paal_make_list_slice_iter_steal'
        )
        it = check.not_none(b.call(
            lo.helper(sl_helper),
            [(Ty.L, lo.val(vsi.args[0])), (Ty.L, idx), (Ty.L, end_v)],
            ty=Ty.L,
        ))
        b.store(MirConst(-2), lo._viter_idx[vsi], ty=Ty.L)  # noqa: SLF001
        _store_mat_iter(lo, it, depth)
        b.jmp(skip_mat)
        b.block(skip_mat, cold=True)
        return

    # Always materialize a real iterator object (not 3.15's `(seq, TagInt(idx))` virtual-iterator pair):
    # `VirtualSeqIter` accepts `list`/`tuple` subclasses whose `_tp_iteritem` is NULL (e.g. Django
    # `NodeList`), and exhausted iterators carry `idx < 0`, either of which crashes
    # `_PyForIter_VirtualIteratorNext` on resume.
    if isinstance(vsi, VirtualEnumIter):
        helper_name = 'paal_make_enum_iter_steal'
    elif vsi.reverse:
        helper_name = 'paal_make_rev_iter_steal'
    else:
        helper_name = 'paal_make_seq_iter_steal'

    it = check.not_none(b.call(
        lo.helper(helper_name),
        [(Ty.L, lo.val(vsi.args[0])), (Ty.L, idx)],
        ty=Ty.L,
    ))
    _store_mat_iter(lo, it, depth)


def _mat_vtuple(lo: Lowerer, vti: VirtualTupleIter, depth: int) -> None:
    b = lo.b
    idx = b.load(lo._viter_idx[vti], ty=Ty.L)  # noqa: SLF001
    scratch = lo.scratch
    for i, a in enumerate(vti.args):
        b.store(lo.val(a), b.add(scratch, 8 * i), ty=Ty.L)
    tup = check.not_none(b.call(
        lo.helper('ll_make_tuple_steal'),
        [(Ty.L, scratch), (Ty.L, MirConst(len(vti.args))), (Ty.L, b.tid)],
        ty=Ty.L,
    ))
    tup_ok = lo.cont(cold=True)
    b.jnz_nonnull(tup, tup_ok, lo.oom())
    b.block(tup_ok, cold=True)
    helper_name = 'paal_make_rev_iter_steal' if vti.reverse else 'paal_make_seq_iter_steal'
    it = check.not_none(b.call(
        lo.helper(helper_name),
        [(Ty.L, b.sr_steal(tup)), (Ty.L, idx)],
        ty=Ty.L,
    ))
    _store_mat_iter(lo, it, depth)


def materialize_viter_slots(
        lo: Lowerer,
        state: FrameState,
        *,
        limit: int | None = None,
        sliced_only: bool = False,
) -> None:
    b = lo.b
    stack = state.stack if limit is None else state.stack[:limit]
    for depth, entry in enumerate(stack):
        ev = entry.value
        if sliced_only and not (isinstance(ev, VirtualSeqIter) and ev.sliced):
            continue

        if isinstance(ev, (VirtualSeqIter, VirtualEnumIter)):
            _mat_vseq_or_enum(lo, ev, depth)

        elif isinstance(ev, VirtualDictIter):
            pos = b.load(lo._vdict_pos[ev], ty=Ty.L)  # noqa: SLF001
            used = b.load(lo._vdict_used[ev], ty=Ty.L)  # noqa: SLF001
            rem = b.load(lo._vdict_rem[ev], ty=Ty.L)  # noqa: SLF001
            it = check.not_none(b.call(
                lo.helper('paal_make_dict_iter_steal'),
                [
                    (Ty.L, lo.val(ev.args[0])),
                    (Ty.W, MirConst(ev.mode | (4 if ev.frozen else 0))),
                    (Ty.L, pos),
                    (Ty.L, used),
                    (Ty.L, rem),
                ],
                ty=Ty.L,
            ))
            _store_mat_iter(lo, it, depth)

        elif isinstance(ev, VirtualSetIter):
            pos = b.load(lo._vset_pos[ev], ty=Ty.L)  # noqa: SLF001
            used = b.load(lo._vset_used[ev], ty=Ty.L)  # noqa: SLF001
            rem = b.load(lo._vset_rem[ev], ty=Ty.L)  # noqa: SLF001
            it = check.not_none(b.call(
                lo.helper('paal_make_set_iter_steal'),
                [(Ty.L, lo.val(ev.args[0])), (Ty.L, pos), (Ty.L, used), (Ty.L, rem)],
                ty=Ty.L,
            ))
            _store_mat_iter(lo, it, depth)

        elif isinstance(ev, VirtualTupleIter):
            _mat_vtuple(lo, ev, depth)

        elif isinstance(ev, VirtualRangeIter):
            cur = b.load(lo._vrange_cur[ev], ty=Ty.L)  # noqa: SLF001
            rem = b.load(lo._vrange_rem[ev], ty=Ty.L)  # noqa: SLF001
            step_v: MirValue = (
                MirConst(ev.args[2].value)
                if isinstance(ev.args[2], ConstInt) else
                b.load(lo._vrange_step[ev], ty=Ty.L)  # noqa: SLF001
            )
            it = check.not_none(b.call(
                lo.helper('paal_make_range_iter'),
                [(Ty.L, cur), (Ty.L, rem), (Ty.L, step_v)],
                ty=Ty.L,
            ))
            _store_mat_iter(lo, it, depth)


def emit_virtual_range_iter(lo: Lowerer, op: VirtualRangeIter) -> MirValue:
    b = lo.b
    start_v = lo.val(op.args[0])
    stop_v = lo.val(op.args[1])
    step_arg = op.args[2]
    b.store(start_v, lo._vrange_cur[op], ty=Ty.L)  # noqa: SLF001
    rem_home = lo._vrange_rem[op]  # noqa: SLF001
    if isinstance(step_arg, ConstInt):
        sv = step_arg.value
        if sv == 1:
            b.store(b.sub(stop_v, start_v), rem_home, ty=Ty.L)
        elif sv == -1:
            b.store(b.sub(start_v, stop_v), rem_home, ty=Ty.L)
        elif sv > 0:
            diff = b.sub(stop_v, start_v)
            pos, done = lo.cont(), lo.cont()
            b.store(MirConst(0), rem_home, ty=Ty.L)
            b.jnz(b.cmp('csgtl', diff, 0, ty=Ty.W), pos, done)
            b.block(pos)
            b.store(b.div(b.add(diff, sv - 1), sv), rem_home, ty=Ty.L)
            b.jmp(done)
            b.block(done)
        elif sv < 0:
            nsv = -sv
            diff = b.sub(start_v, stop_v)
            pos, done = lo.cont(), lo.cont()
            b.store(MirConst(0), rem_home, ty=Ty.L)
            b.jnz(b.cmp('csgtl', diff, 0, ty=Ty.W), pos, done)
            b.block(pos)
            b.store(b.div(b.add(diff, nsv - 1), nsv), rem_home, ty=Ty.L)
            b.jmp(done)
            b.block(done)
        else:
            lo.must(MirConst(0), check.not_none(op.state))
    else:
        step_v = lo.val(step_arg)
        lo.must(b.cmp('cnel', step_v, 0, ty=Ty.W), check.not_none(op.state))
        b.store(step_v, lo._vrange_step[op], ty=Ty.L)  # noqa: SLF001
        b.store(MirConst(0), rem_home, ty=Ty.L)
        pos_s, neg_s, pos_ok, neg_ok, done = (lo.cont() for _ in range(5))
        b.jnz(b.cmp('csgtl', step_v, 0, ty=Ty.W), pos_s, neg_s)
        b.block(pos_s)
        diff_p = b.sub(stop_v, start_v)
        b.jnz(b.cmp('csgtl', diff_p, 0, ty=Ty.W), pos_ok, done)
        b.block(pos_ok)
        b.store(b.div(b.add(diff_p, b.sub(step_v, 1)), step_v), rem_home, ty=Ty.L)
        b.jmp(done)
        b.block(neg_s)
        neg_step = b.sub(0, step_v)
        diff_n = b.sub(start_v, stop_v)
        b.jnz(b.cmp('csgtl', diff_n, 0, ty=Ty.W), neg_ok, done)
        b.block(neg_ok)
        b.store(b.div(b.add(diff_n, b.sub(neg_step, 1)), neg_step), rem_home, ty=Ty.L)
        b.jmp(done)
        b.block(done)

    return lo.const(None)
