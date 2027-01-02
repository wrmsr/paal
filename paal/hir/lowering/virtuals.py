"""Virtual composite & virtual iterator materialization and virtual range setup lowering."""
import typing as ta

from ... import _rt
from ...cpy.layout import object_layout
from ...llpy.lib.attrs import store_attr_values_fresh_inline as _ll_store_attr_values_fresh_inline
from ...llpy.types import MTYPES as _LL_MTYPES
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
from ..ir.ops import VirtualFunc
from ..ir.ops import VirtualList
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualSetIter
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualTupleIter
from ..ir.ops import VirtualZipIter
from ..ir.ops import is_raw_int_list_val
from ..ir.optraits import is_virtual_composite
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.values import Value
from .assets import RuntimeAssets
from .frameaddr import FrameAddressing
from .mirstate import MirEmitter


if ta.TYPE_CHECKING:
    from .guardsink import GuardDeoptSink
    from .materializer import ValueMaterializer


##


_LL = _rt.get_ll_layout()
_OBJ = object_layout()

VirtualComposite: ta.TypeAlias = (
    VirtualTuple |
    VirtualList |
    VirtualDict |
    VirtualEmptyDict |
    VirtualBoundMethod |
    VirtualFunc |
    VirtualRecord
)


def _value_to_sr(
        mir: MirEmitter,
        assets: RuntimeAssets,
        mat: ValueMaterializer,
        a: Value,
        temps_out: list[MirValue] | None = None,
) -> MirValue:
    b = mir.b
    sr: MirValue
    if a.rep in (Rep.INT, Rep.FLOAT):
        sr = b.sr_steal(mat.box(mir.val(a), a.rep))
        if temps_out is not None:
            temps_out.append(sr)

    elif a.rep is Rep.BOOL:
        sr = mir.bool_ref(mir.val(a))

    elif is_virtual_composite(a):
        sr = materialize_virtual(mir, assets, mat, a)
        if temps_out is not None:
            temps_out.append(sr)

    elif isinstance(a, (Const, Null, BoxBool)):
        sr = mir.val(a)

    else:
        sr = b.sr_borrow(mir.val(a))

    return sr


def _with_nullable_diamond(
        mir: MirEmitter,
        assets: RuntimeAssets,
        mat: ValueMaterializer,
        cold: bool,
        is_none_arg: Value,
        build_fn: ta.Callable[[], MirValue],
) -> MirValue:
    b = mir.b
    is_none_val = mir.val(is_none_arg)
    b_none_lbl = mir.cont(cold=cold)
    b_mat_lbl = mir.cont(cold=cold)
    b_join_lbl = mir.cont(cold=cold)
    b.jnz(is_none_val, b_none_lbl, b_mat_lbl)
    b.block(b_none_lbl, cold=cold)
    none_sr = assets.const(None)
    b.jmp(b_join_lbl)
    b.block(b_mat_lbl, cold=cold)
    saved_vc = mat.virt_cache
    mat.virt_cache = None
    try:
        made_sr = build_fn()
    finally:
        mat.virt_cache = saved_vc
    mat_end_lbl = check.not_none(b.cur_block).label
    b.jmp(b_join_lbl)
    b.block(b_join_lbl, cold=cold)
    res_t = b.tmp()
    b.emit(MirPhi(res_t, Ty.L, ((b_none_lbl, none_sr), (mat_end_lbl, made_sr))))
    return res_t


def _materialize_vr_alloc_stores(
        mir: MirEmitter,
        assets: RuntimeAssets,
        mat: ValueMaterializer,
        v: VirtualRecord,
        fargs: ta.Sequence[Value],
        cold: bool,
) -> MirValue:
    b = mir.b
    cls_t = check.not_none(v.type)
    cls_ptr = MirConst(id(cls_t))
    tp_alloc = b.load(MirConst(id(cls_t) + _LL['type_alloc_offset']), ty=Ty.L)
    made = check.not_none(b.call(tp_alloc, [(Ty.L, cls_ptr), (Ty.L, MirConst(0))], ty=Ty.L))
    ok = mir.cont(cold=cold)
    b.jnz_nonnull(made, ok, mir.oom())
    b.block(ok, cold=cold)
    for (off, kind, _), a in zip(v.alloc_stores, fargs, strict=True):
        addr = b.add(made, off)
        if kind in ('obj', 'inline_obj'):
            ptr: MirValue
            if a.rep in (Rep.INT, Rep.FLOAT):
                ptr = mat.box(mir.val(a), a.rep)
            elif a.rep is Rep.BOOL:
                ptr = b.sr_as_obj_steal(mir.bool_ref(mir.val(a)))
            elif is_virtual_composite(a):
                ptr = b.sr_as_obj_steal(materialize_virtual(mir, assets, mat, a))
            elif isinstance(a, (Const, BoxBool)):
                ptr = b.sr_as_obj_steal(mir.val(a))
            else:
                ptr = mir.obj(a)
                b.incref(ptr)
            if kind == 'inline_obj':
                mir.emit_ll(
                    _ll_store_attr_values_fresh_inline,
                    [
                        (made, _LL_MTYPES['ptr']),
                        (ptr, _LL_MTYPES['ptr']),
                        (MirConst(off), _LL_MTYPES['i64']),
                    ],
                )
            else:
                b.store(ptr, addr, ty=Ty.L)

        elif kind == 'bool':
            b.store(mir.val(a), addr, ty=Ty.W, op='storeb')

        elif kind == 'f64':
            b.store(mir.val(a), addr, ty=Ty.D)

        elif kind == 'f32':
            b.store(b.truncd(mir.val(a)), addr, ty=Ty.S)

        elif kind in ('i64', 'u64'):
            b.store(mir.val(a), addr, ty=Ty.L)

        elif kind in ('i8', 'u8'):
            b.store(mir.val(a), addr, ty=Ty.W, op='storeb')

        elif kind in ('i16', 'u16'):
            b.store(mir.val(a), addr, ty=Ty.W, op='storeh')

        elif kind in ('i32', 'u32'):
            b.store(mir.val(a), addr, ty=Ty.W)

        else:
            raise ValueError(f'unknown alloc_store kind: {kind!r}')

    return b.sr_steal(made)


def _materialize_vr_body(
        mir: MirEmitter,
        assets: RuntimeAssets,
        mat: ValueMaterializer,
        v: VirtualRecord,
        fargs: ta.Sequence[Value],
        cold: bool,
) -> MirValue:
    ctor = v.ctor
    if ctor is None:
        return _materialize_vr_alloc_stores(mir, assets, mat, v, fargs, cold)

    b = mir.b
    callee = mir.obj(v.args[0])
    scratch = mir.scratch
    boxed_temps: list[MirValue] = []
    vr_srs = [_value_to_sr(mir, assets, mat, a, boxed_temps) for a in fargs]
    for k, vr_sr in enumerate(vr_srs):
        b.store(vr_sr, b.add(scratch, 8 * k), ty=Ty.L)
    made = check.not_none(b.call(
        assets.helper('ll_alloc_dataclass_unchecked'),
        [
            (Ty.L, mir.tstate),
            (Ty.L, callee),
            (Ty.L, scratch),
            (Ty.L, MirConst(ctor.nfields)),
            (Ty.L, MirConst(ctor.stores_addr)),
        ],
        ty=Ty.L,
    ))
    for t in boxed_temps:
        b.sr_close(t)
    ok = mir.cont(cold=cold)
    b.jnz_nonnull(made, ok, mir.oom())
    b.block(ok, cold=cold)
    return b.sr_steal(made)


def _materialize_vl_body(
        mir: MirEmitter,
        assets: RuntimeAssets,
        mat: ValueMaterializer,
        elems: ta.Sequence[Value],
        cold: bool,
) -> MirValue:
    b = mir.b
    n_el = len(elems)
    if n_el == 0:
        made_l = check.not_none(b.call(
            assets.helper('ll_new_empty_list'),
            [(Ty.L, mir.tstate), (Ty.L, b.tid)],
            ty=Ty.L,
        ))
        ok_l = mir.cont(cold=cold)
        b.jnz_nonnull(made_l, ok_l, mir.oom())
        b.block(ok_l, cold=cold)
        return b.sr_steal(made_l)

    vl_srs = [_value_to_sr(mir, assets, mat, a) for a in elems]
    scratch = mir.scratch
    for i_el, sr_el in enumerate(vl_srs):
        b.store(sr_el, b.add(scratch, 8 * i_el), ty=Ty.L)
    made_l = check.not_none(b.call(
        assets.helper('ll_make_list_steal'),
        [(Ty.L, scratch), (Ty.L, MirConst(n_el)), (Ty.L, b.tid)],
        ty=Ty.L,
    ))
    ok_l = mir.cont(cold=cold)
    b.jnz_nonnull(made_l, ok_l, mir.oom())
    b.block(ok_l, cold=cold)
    return b.sr_steal(made_l)


def _materialize_vd_body(
        mir: MirEmitter,
        assets: RuntimeAssets,
        mat: ValueMaterializer,
        kv_args: ta.Sequence[Value],
        cold: bool,
) -> MirValue:
    b = mir.b
    n_pairs = len(kv_args) // 2
    if n_pairs == 0:
        made_d = check.not_none(b.call(
            assets.helper('ll_new_empty_dict'),
            [(Ty.L, mir.tstate), (Ty.L, b.tid)],
            ty=Ty.L,
        ))
        ok_d = mir.cont(cold=cold)
        b.jnz_nonnull(made_d, ok_d, mir.oom())
        b.block(ok_d, cold=cold)
        return b.sr_steal(made_d)

    vd_temps: list[MirValue] = []
    vd_srs = [_value_to_sr(mir, assets, mat, a, vd_temps) for a in kv_args]
    scratch = mir.scratch
    for i_kv, sr_kv in enumerate(vd_srs):
        b.store(sr_kv, b.add(scratch, 8 * i_kv), ty=Ty.L)
    made_d = check.not_none(b.call(
        assets.helper('ll_build_map'),
        [(Ty.L, scratch), (Ty.W, MirConst(n_pairs))],
        ty=Ty.L,
    ))
    for t in vd_temps:
        b.sr_close(t)
    ok_d = mir.cont(cold=cold)
    b.jnz_nonnull(made_d, ok_d, mir.oom())
    b.block(ok_d, cold=cold)
    return b.sr_steal(made_d)


def materialize_virtual(
        mir: MirEmitter,
        assets: RuntimeAssets,
        mat: ValueMaterializer,
        v: VirtualComposite,
) -> MirValue:
    b = mir.b
    cold = bool(b.cur_block and b.cur_block.cold)
    virt_cache = mat.virt_cache

    if isinstance(v, VirtualRecord):
        if virt_cache is not None and v in virt_cache:
            return b.sr_dup(virt_cache[v])
        if v.nullable:
            res = _with_nullable_diamond(
                mir,
                assets,
                mat,
                cold,
                v.args[1],
                lambda: _materialize_vr_body(mir, assets, mat, v, v.args[2:], cold),
            )
        else:
            res = _materialize_vr_body(mir, assets, mat, v, v.args[1:], cold)
        if virt_cache is not None:
            virt_cache[v] = res
        return res

    if isinstance(v, VirtualList):
        if virt_cache is not None and v in virt_cache:
            return b.sr_dup(virt_cache[v])
        if v.nullable:
            res_vl = _with_nullable_diamond(
                mir,
                assets,
                mat,
                cold,
                v.args[0],
                lambda: _materialize_vl_body(mir, assets, mat, v.args[1:], cold),
            )
        else:
            res_vl = _materialize_vl_body(mir, assets, mat, v.args, cold)
        if virt_cache is not None:
            virt_cache[v] = res_vl
        return res_vl

    if isinstance(v, VirtualDict):
        if virt_cache is not None and v in virt_cache:
            return b.sr_dup(virt_cache[v])
        if v.nullable:
            res_vd = _with_nullable_diamond(
                mir,
                assets,
                mat,
                cold,
                v.args[0],
                lambda: _materialize_vd_body(mir, assets, mat, v.args[1:], cold),
            )
        else:
            res_vd = _materialize_vd_body(mir, assets, mat, v.args, cold)
        if virt_cache is not None:
            virt_cache[v] = res_vd
        return res_vd

    if isinstance(v, VirtualEmptyDict):
        made = check.not_none(b.call(
            assets.helper('ll_new_empty_dict'),
            [(Ty.L, mir.tstate), (Ty.L, b.tid)],
            ty=Ty.L,
        ))
        ok = mir.cont(cold=cold)
        b.jnz_nonnull(made, ok, mir.oom())
        b.block(ok, cold=cold)
        return b.sr_steal(made)

    if isinstance(v, VirtualBoundMethod):
        made = check.not_none(b.call(
            assets.helper('PyMethod_New'),
            [(Ty.L, mir.obj(v.args[0])), (Ty.L, mir.obj(v.args[1]))],
            ty=Ty.L,
        ))
        ok = mir.cont(cold=cold)
        b.jnz_nonnull(made, ok, mir.oom())
        b.block(ok, cold=cold)
        return b.sr_steal(made)

    if isinstance(v, VirtualFunc):
        func_obj = (
            mir.fl_state.func
            if mir.fl_state is not None
            else b.sr_as_obj_borrow(b.load(b.add(mir.frame, _OBJ.frame_funcobj_offset), ty=Ty.L))
        )
        globs = b.load(b.add(func_obj, _OBJ.function_globals_offset), ty=Ty.L)
        made = check.not_none(b.call(
            assets.helper('PyFunction_New'),
            [(Ty.L, mir.obj(v.args[0])), (Ty.L, globs)],
            ty=Ty.L,
        ))
        ok = mir.cont(cold=cold)
        b.jnz_nonnull(made, ok, mir.oom())
        b.block(ok, cold=cold)
        if len(v.args) > 1:
            scratch = mir.scratch
            c_srs = [_value_to_sr(mir, assets, mat, a) for a in v.args[1:]]
            for i, sr in enumerate(c_srs):
                b.store(sr, b.add(scratch, 8 * i), ty=Ty.L)
            tup = check.not_none(b.call(
                assets.helper('ll_make_tuple_steal'),
                [(Ty.L, scratch), (Ty.L, MirConst(len(c_srs))), (Ty.L, mir.tstate), (Ty.L, b.tid)],
                ty=Ty.L,
            ))
            ok_t = mir.cont(cold=cold)
            b.jnz_nonnull(tup, ok_t, mir.oom())
            b.block(ok_t, cold=cold)
            b.call(
                assets.helper('ll_set_function_attribute'),
                [(Ty.L, made), (Ty.W, MirConst(8)), (Ty.L, tup)],
                ty=None,
            )
        return b.sr_steal(made)

    if virt_cache is not None and v in virt_cache:
        return b.sr_dup(virt_cache[v])
    n = len(v.args)
    if n == 0:
        return assets.const(())

    scratch = mir.scratch
    vt_srs = [_value_to_sr(mir, assets, mat, a) for a in v.args]
    for i, sr in enumerate(vt_srs):
        b.store(sr, b.add(scratch, 8 * i), ty=Ty.L)
    made = check.not_none(b.call(
        assets.helper('ll_make_tuple_steal'),
        [(Ty.L, scratch), (Ty.L, MirConst(n)), (Ty.L, mir.tstate), (Ty.L, b.tid)],
        ty=Ty.L,
    ))
    ok = mir.cont(cold=cold)
    b.jnz_nonnull(made, ok, mir.oom())
    b.block(ok, cold=cold)
    res_vt = b.sr_steal(made)
    if virt_cache is not None:
        virt_cache[v] = res_vt
    return res_vt


##
# Virtual iterator slot materialization & range iterator init


def _store_mat_iter(
        mir: MirEmitter,
        addr: FrameAddressing,
        it: MirValue,
        depth: int,
) -> None:
    b = mir.b
    ok = mir.cont(cold=True)
    b.jnz_nonnull(it, ok, mir.oom())
    b.block(ok, cold=True)
    b.store(b.sr_steal(it), addr.slot(mir.nlp + depth), ty=Ty.L)


def _mat_viter_int_list(
        mir: MirEmitter,
        mat: ValueMaterializer,
        v: Value,
        viter_temps: list[MirValue],
) -> MirValue:
    b = mir.b
    vc = mat.virt_cache
    if vc is not None and v in vc:
        return mat.materialize_int_list(v)
    t = mat.materialize_int_list(v)
    if vc is not None:
        viter_temps.append(t)
        return b.sr_borrow(t)
    return t


def _mat_vseq_or_enum(
        mir: MirEmitter,
        assets: RuntimeAssets,
        addr: FrameAddressing,
        mat: ValueMaterializer,
        vsi: VirtualSeqIter | VirtualEnumIter,
        depth: int,
        viter_temps: list[MirValue],
) -> None:
    b = mir.b
    vi = mir.viter
    idx = b.load(vi.idx[vsi], ty=Ty.L)
    if isinstance(vsi, VirtualSeqIter) and vsi.sliced:
        need_mat, skip_mat = mir.cont(cold=True), mir.cont(cold=True)
        b.jnz(b.cmp('cnel', idx, -2, ty=Ty.W), need_mat, skip_mat)
        b.block(need_mat, cold=True)
        end_v = b.load(vi.end[vsi], ty=Ty.L)
        sl_helper = (
            'll_make_bytes_slice_iter_steal' if vsi.kind is bytes else
            'll_make_tuple_slice_iter_steal' if vsi.kind is tuple else
            'll_make_list_slice_iter_steal'
        )
        it = check.not_none(b.call(
            assets.helper(sl_helper),
            [(Ty.L, mir.val(vsi.args[0])), (Ty.L, idx), (Ty.L, end_v)],
            ty=Ty.L,
        ))
        b.store(MirConst(-2), vi.idx[vsi], ty=Ty.L)
        _store_mat_iter(mir, addr, it, depth)
        b.jmp(skip_mat)
        b.block(skip_mat, cold=True)
        return

    # Always materialize a real iterator object (not 3.15's `(seq, TagInt(idx))` virtual-iterator pair):
    # `VirtualSeqIter` accepts `list`/`tuple` subclasses whose `_tp_iteritem` is NULL (e.g. Django
    # `NodeList`), and exhausted iterators carry `idx < 0`, either of which crashes
    # `_PyForIter_VirtualIteratorNext` on resume.
    if isinstance(vsi, VirtualEnumIter):
        helper_name = 'll_make_enum_iter_steal'
    elif vsi.reverse:
        helper_name = 'll_make_rev_iter_steal'
    else:
        helper_name = 'll_make_seq_iter_steal'

    seq_sr = (
        _mat_viter_int_list(mir, mat, vsi.args[0], viter_temps)
        if is_raw_int_list_val(vsi.args[0]) else
        mir.val(vsi.args[0])
    )
    it = check.not_none(b.call(
        assets.helper(helper_name),
        [(Ty.L, seq_sr), (Ty.L, idx)],
        ty=Ty.L,
    ))
    _store_mat_iter(mir, addr, it, depth)


def _mat_vtuple(
        mir: MirEmitter,
        assets: RuntimeAssets,
        addr: FrameAddressing,
        vti: VirtualTupleIter,
        depth: int,
) -> None:
    b = mir.b
    idx = b.load(mir.viter.idx[vti], ty=Ty.L)
    scratch = mir.scratch
    for i, a in enumerate(vti.args):
        b.store(mir.val(a), b.add(scratch, 8 * i), ty=Ty.L)
    tup = check.not_none(b.call(
        assets.helper('ll_make_tuple_steal'),
        [(Ty.L, scratch), (Ty.L, MirConst(len(vti.args))), (Ty.L, mir.tstate), (Ty.L, b.tid)],
        ty=Ty.L,
    ))
    tup_ok = mir.cont(cold=True)
    b.jnz_nonnull(tup, tup_ok, mir.oom())
    b.block(tup_ok, cold=True)
    helper_name = 'll_make_rev_iter_steal' if vti.reverse else 'll_make_seq_iter_steal'
    it = check.not_none(b.call(
        assets.helper(helper_name),
        [(Ty.L, b.sr_steal(tup)), (Ty.L, idx)],
        ty=Ty.L,
    ))
    _store_mat_iter(mir, addr, it, depth)


def materialize_viter_slots(
        mir: MirEmitter,
        assets: RuntimeAssets,
        addr: FrameAddressing,
        mat: ValueMaterializer,
        state: FrameState,
        *,
        limit: int | None = None,
        sliced_only: bool = False,
) -> None:
    b = mir.b
    vi = mir.viter
    stack = state.stack if limit is None else state.stack[:limit]
    viter_temps: list[MirValue] = []
    for depth, entry in enumerate(stack):
        ev = entry.value
        if sliced_only and not (isinstance(ev, VirtualSeqIter) and ev.sliced):
            continue

        if isinstance(ev, (VirtualSeqIter, VirtualEnumIter)):
            _mat_vseq_or_enum(mir, assets, addr, mat, ev, depth, viter_temps)

        elif isinstance(ev, VirtualDictIter):
            pos = b.load(vi.dict_pos[ev], ty=Ty.L)
            used = b.load(vi.dict_used[ev], ty=Ty.L)
            rem = b.load(vi.dict_rem[ev], ty=Ty.L)
            it = check.not_none(b.call(
                assets.helper('ll_make_dict_iter_steal'),
                [
                    (Ty.L, mir.val(ev.args[0])),
                    (Ty.W, MirConst(ev.mode | (4 if ev.frozen else 0))),
                    (Ty.L, pos),
                    (Ty.L, used),
                    (Ty.L, rem),
                ],
                ty=Ty.L,
            ))
            _store_mat_iter(mir, addr, it, depth)

        elif isinstance(ev, VirtualSetIter):
            pos = b.load(vi.set_pos[ev], ty=Ty.L)
            used = b.load(vi.set_used[ev], ty=Ty.L)
            rem = b.load(vi.set_rem[ev], ty=Ty.L)
            it = check.not_none(b.call(
                assets.helper('ll_make_set_iter_steal'),
                [(Ty.L, mir.val(ev.args[0])), (Ty.L, pos), (Ty.L, used), (Ty.L, rem)],
                ty=Ty.L,
            ))
            _store_mat_iter(mir, addr, it, depth)

        elif isinstance(ev, VirtualTupleIter):
            _mat_vtuple(mir, assets, addr, ev, depth)

        elif isinstance(ev, VirtualZipIter):
            idx = b.load(vi.idx[ev], ty=Ty.L)
            seq_vals: list[MirValue] = []
            for a in ev.args:
                if isinstance(a, VirtualTuple):
                    t_tup = materialize_virtual(mir, assets, mat, a)
                    for e in a.args:
                        if e.rep is Rep.REF and not isinstance(e, (Const, Null, BoxBool)):
                            b.sr_xclose(mir.val(e))
                    seq_vals.append(t_tup)
                elif is_raw_int_list_val(a):
                    seq_vals.append(_mat_viter_int_list(mir, mat, a, viter_temps))
                else:
                    seq_vals.append(mir.val(a))
            while len(seq_vals) < 4:
                seq_vals.append(b.sr_null())
            flags = len(ev.args) | (8 if ev.strict else 0)
            it = check.not_none(b.call(
                assets.helper('ll_make_zip_iter_steal'),
                [
                    (Ty.L, seq_vals[0]),
                    (Ty.L, seq_vals[1]),
                    (Ty.L, seq_vals[2]),
                    (Ty.L, seq_vals[3]),
                    (Ty.L, idx),
                    (Ty.L, MirConst(flags)),
                ],
                ty=Ty.L,
            ))
            _store_mat_iter(mir, addr, it, depth)

        elif isinstance(ev, VirtualRangeIter):
            cur = b.load(vi.range_cur[ev], ty=Ty.L)
            rem = b.load(vi.range_rem[ev], ty=Ty.L)
            step_v: MirValue = (
                MirConst(ev.args[2].value)
                if isinstance(ev.args[2], ConstInt) else
                b.load(vi.range_step[ev], ty=Ty.L)
            )
            it = check.not_none(b.call(
                assets.helper('ll_make_range_iter'),
                [(Ty.L, cur), (Ty.L, rem), (Ty.L, step_v)],
                ty=Ty.L,
            ))
            _store_mat_iter(mir, addr, it, depth)

    for vt_sr in viter_temps:
        b.sr_xclose(vt_sr)


def emit_virtual_range_iter(
        mir: MirEmitter,
        assets: RuntimeAssets,
        guards: GuardDeoptSink,
        op: VirtualRangeIter,
) -> MirValue:
    b = mir.b
    vi = mir.viter
    start_v = mir.val(op.args[0])
    stop_v = mir.val(op.args[1])
    step_arg = op.args[2]
    b.store(start_v, vi.range_cur[op], ty=Ty.L)
    rem_home = vi.range_rem[op]
    if isinstance(step_arg, ConstInt):
        sv = step_arg.value
        if sv == 1:
            b.store(b.sub(stop_v, start_v), rem_home, ty=Ty.L)

        elif sv == -1:
            b.store(b.sub(start_v, stop_v), rem_home, ty=Ty.L)

        elif sv > 0:
            diff = b.sub(stop_v, start_v)
            pos, done = mir.cont(), mir.cont()
            b.store(MirConst(0), rem_home, ty=Ty.L)
            b.jnz(b.cmp('csgtl', diff, 0, ty=Ty.W), pos, done)
            b.block(pos)
            b.store(b.div(b.add(diff, sv - 1), sv), rem_home, ty=Ty.L)
            b.jmp(done)
            b.block(done)

        elif sv < 0:
            nsv = -sv
            diff = b.sub(start_v, stop_v)
            pos, done = mir.cont(), mir.cont()
            b.store(MirConst(0), rem_home, ty=Ty.L)
            b.jnz(b.cmp('csgtl', diff, 0, ty=Ty.W), pos, done)
            b.block(pos)
            b.store(b.div(b.add(diff, nsv - 1), nsv), rem_home, ty=Ty.L)
            b.jmp(done)
            b.block(done)

        else:
            guards.must(MirConst(0), check.not_none(op.state))

    else:
        step_v = mir.val(step_arg)
        guards.must(b.cmp('cnel', step_v, 0, ty=Ty.W), check.not_none(op.state))
        b.store(step_v, vi.range_step[op], ty=Ty.L)
        b.store(MirConst(0), rem_home, ty=Ty.L)
        pos_s, neg_s, pos_ok, neg_ok, done = (mir.cont() for _ in range(5))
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

    return assets.const(None)
