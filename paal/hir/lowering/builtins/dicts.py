"""`dict` / `frozendict` lookup, mutation, and construction lowering."""
from ....llpy.lib.mappings import dict_lookup_tuple2_inline as _ll_dict_lookup_tuple2_inline
from ....llpy.lib.mappings import dict_probe0_contains_gen_inline as _ll_dict_probe0_contains_gen_inline
from ....llpy.lib.mappings import dict_probe0_contains_str_inline as _ll_dict_probe0_contains_str_inline
from ....llpy.lib.mappings import dict_probe0_gen_inline as _ll_dict_probe0_gen_inline
from ....llpy.lib.mappings import dict_probe0_i64_inline as _ll_dict_probe0_i64_inline
from ....llpy.lib.mappings import dict_probe0_str_inline as _ll_dict_probe0_str_inline
from ....mir.nodes import Const as MirConst
from ....mir.nodes import Phi as MirPhi
from ....mir.nodes import Temp as MirTemp
from ....mir.nodes import Ty
from ....mir.nodes import Value as MirValue
from ....utils import check
from ...ir.ops import BuildDict
from ...ir.ops import BuildEmptyDict
from ...ir.ops import DictGet
from ...ir.ops import DictItem
from ...ir.ops import DictLookupTuple2
from ...ir.ops import DictPop
from ...ir.ops import Landing
from ...ir.ops import StoreDictItem
from ...ir.reps import Rep
from ...ir.states import FrameState
from ..rules import Emitter
from ..rules import lowers
from .common import LL_MTYPES
from .common import const_key_hash
from .common import emit_ll
from .common import exact
from .common import inline_dict_hash
from .common import key_suffix
from .common import steal_ref


##


def emit_dict_probe0_ref(
        e: Emitter,
        dict_cls: type,
        dict_obj: MirValue,
        key_obj: MirValue,
        h: MirValue,
        is_str: bool,
        is_int: bool,
) -> MirValue:
    """`dict_cls`: what `dict_obj` is exactly - `dict` or `frozendict`, by the instruction's guard."""

    if is_str:
        return check.not_none(emit_ll(
            e,
            _ll_dict_probe0_str_inline,
            [
                (dict_obj, LL_MTYPES['ptr']),
                (key_obj, LL_MTYPES['ptr']),
                (h, LL_MTYPES['i64']),
                (e.tid, LL_MTYPES['u64']),
            ],
            exact=exact(dict_obj=dict_cls),
        ))

    return check.not_none(emit_ll(
        e,
        _ll_dict_probe0_gen_inline,
        [
            (dict_obj, LL_MTYPES['ptr']),
            (key_obj, LL_MTYPES['ptr']),
            (h, LL_MTYPES['i64']),
            (MirConst(1 if is_int else 0), LL_MTYPES['i32']),
            (e.tid, LL_MTYPES['u64']),
        ],
        exact=exact(dict_obj=dict_cls),
    ))


def emit_dict_probe0_contains(
        e: Emitter,
        dict_cls: type,
        dict_obj: MirValue,
        key_obj: MirValue,
        h: MirValue,
        is_str: bool,
        is_int: bool,
) -> MirValue:
    """`dict_cls`: what `dict_obj` is exactly - `dict` or `frozendict`, by the instruction's guard."""

    if is_str:
        return check.not_none(emit_ll(
            e,
            _ll_dict_probe0_contains_str_inline,
            [
                (dict_obj, LL_MTYPES['ptr']),
                (key_obj, LL_MTYPES['ptr']),
                (h, LL_MTYPES['i64']),
                (e.tid, LL_MTYPES['u64']),
            ],
            exact=exact(dict_obj=dict_cls),
        ))

    return check.not_none(emit_ll(
        e,
        _ll_dict_probe0_contains_gen_inline,
        [
            (dict_obj, LL_MTYPES['ptr']),
            (key_obj, LL_MTYPES['ptr']),
            (h, LL_MTYPES['i64']),
            (MirConst(1 if is_int else 0), LL_MTYPES['i32']),
            (e.tid, LL_MTYPES['u64']),
        ],
        exact=exact(dict_obj=dict_cls),
    ))


def call_keyed_helper(
        e: Emitter,
        prefix: str,
        cont_obj: MirValue,
        key_v: object,
        key_obj: MirValue,
        key_type: type | None,
        *,
        extra_args: list[tuple[Ty, MirValue]] | None = None,
        ty: Ty = Ty.L,
        kh: tuple[str, int] | None = None,
) -> MirTemp:
    """Call `prefix + suffix` with `(cont_obj, key_obj, [MirConst(h)], *extra_args, e.tid)`."""

    tail = extra_args or []
    if kh is not None:
        suf, h = kh
        args = [(Ty.L, cont_obj), (Ty.L, key_obj), (Ty.L, MirConst(h)), *tail, (Ty.L, e.tid)]
    else:
        suf = key_suffix(key_v, key_type)
        args = [(Ty.L, cont_obj), (Ty.L, key_obj), *tail, (Ty.L, e.tid)]
    return check.not_none(e.b.call(e.helper(f'{prefix}{suf}'), args, ty=ty))


def _emit_dict_probe0_i64(e: Emitter, dict_cls: type, dict_obj: MirValue, k_i64: MirValue) -> MirValue:
    return check.not_none(emit_ll(
        e,
        _ll_dict_probe0_i64_inline,
        [(dict_obj, LL_MTYPES['ptr']), (k_i64, LL_MTYPES['i64']), (e.tid, LL_MTYPES['u64'])],
        exact=exact(dict_obj=dict_cls),
    ))


def _dict_item_i64_landing(
        e: Emitter,
        dict_cls: type,
        dict_obj: MirValue,
        k_i64: MirValue,
        landing: Landing,
        state: FrameState,
) -> MirValue:
    b = e.b
    if e.inline_fast:
        fast = _emit_dict_probe0_i64(e, dict_cls, dict_obj, k_i64)
        fast_sr = b.sr_steal(fast)
        fast_blk = check.not_none(b.cur_block).label
        not_hit, slow, absent, done = e.cont(cold=True), e.cont(cold=True), e.cont(cold=True), e.cont()
        b.jnz(b.cmp('cugtl', fast, 1, ty=Ty.W), done, not_hit)
        b.block(not_hit, cold=True)
        b.jnz_nonnull(fast, slow, absent)
        b.block(slow, cold=True)
        item = check.not_none(b.call(
            e.helper('ll_dict_get_status_i64'),
            [(Ty.L, dict_obj), (Ty.L, k_i64), (Ty.L, e.tid)],
            ty=Ty.L,
        ))
        e.must(b.cmp('cnel', item, 1, ty=Ty.W), state)
        slow_hit = e.cont(cold=True)
        b.jnz_nonnull(item, slow_hit, absent)
        b.block(slow_hit, cold=True)
        slow_sr = b.sr_steal(item)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(absent, cold=True)
        e.land(landing, state)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
        return out

    item = check.not_none(b.call(
        e.helper('ll_dict_get_status_i64'),
        [(Ty.L, dict_obj), (Ty.L, k_i64), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', item, 1, ty=Ty.W), state)
    there, absent = e.cont(), e.cont(cold=True)
    b.jnz_nonnull(item, there, absent)
    b.block(absent, cold=True)
    e.land(landing, state)
    b.block(there)
    return b.sr_steal(item)


def _dict_item_i64(e: Emitter, op: DictItem, dict_obj: MirValue, state: FrameState) -> MirValue:
    b = e.b
    k_i64 = e.val(op.args[1])
    dict_cls: type = frozendict if op.frozen else dict

    if op.landing is not None:
        return _dict_item_i64_landing(e, dict_cls, dict_obj, k_i64, op.landing, state)

    if e.inline_fast:
        fast = _emit_dict_probe0_i64(e, dict_cls, dict_obj, k_i64)
        fast_sr = b.sr_steal(fast)
        fast_blk = check.not_none(b.cur_block).label
        done, slow = e.cont(), e.cont(cold=True)
        b.jnz(b.cmp('cugtl', fast, 1, ty=Ty.W), done, slow)
        b.block(slow, cold=True)
        e.must(b.cmp('cnel', fast, 0, ty=Ty.W), state)
        item = check.not_none(b.call(
            e.helper('ll_dict_get_exact_i64'),
            [(Ty.L, dict_obj), (Ty.L, k_i64), (Ty.L, e.tid)],
            ty=Ty.L,
        ))
        e.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
        slow_sr = b.sr_steal(item)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
        return out

    item = check.not_none(b.call(
        e.helper('ll_dict_get_exact_i64'),
        [(Ty.L, dict_obj), (Ty.L, k_i64), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
    return b.sr_steal(item)


def _dict_item_ref(e: Emitter, op: DictItem, dict_obj: MirValue, state: FrameState) -> MirValue:
    b = e.b
    key_v = op.args[1]
    key_obj = e.obj(key_v)
    kh = const_key_hash(e, key_v)
    dict_cls: type = frozendict if op.frozen else dict

    if op.landing is not None:
        if e.inline_fast and (ih := inline_dict_hash(e, key_v, key_obj, op.key_type)) is not None:
            fast = emit_dict_probe0_ref(e, dict_cls, dict_obj, key_obj, *ih)
            fast_sr = b.sr_steal(fast)
            fast_blk = check.not_none(b.cur_block).label
            not_hit, slow, absent, done = e.cont(cold=True), e.cont(cold=True), e.cont(cold=True), e.cont()
            b.jnz(b.cmp('cugtl', fast, 1, ty=Ty.W), done, not_hit)
            b.block(not_hit, cold=True)
            b.jnz_nonnull(fast, slow, absent)
            b.block(slow, cold=True)
            item = call_keyed_helper(e, 'll_dict_get_status', dict_obj, key_v, key_obj, op.key_type, kh=kh)
            e.must(b.cmp('cnel', item, 1, ty=Ty.W), state)
            slow_hit = e.cont(cold=True)
            b.jnz_nonnull(item, slow_hit, absent)
            b.block(slow_hit, cold=True)
            slow_sr = b.sr_steal(item)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(absent, cold=True)
            e.land(op.landing, state)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
            return out

        item = call_keyed_helper(e, 'll_dict_get_status', dict_obj, key_v, key_obj, op.key_type, kh=kh)
        e.must(b.cmp('cnel', item, 1, ty=Ty.W), state)
        there, absent = e.cont(), e.cont(cold=True)
        b.jnz_nonnull(item, there, absent)
        b.block(absent, cold=True)
        e.land(op.landing, state)
        b.block(there)
        return b.sr_steal(item)

    if e.inline_fast and (ih := inline_dict_hash(e, key_v, key_obj, op.key_type)) is not None:
        fast = emit_dict_probe0_ref(e, dict_cls, dict_obj, key_obj, *ih)
        fast_sr = b.sr_steal(fast)
        fast_blk = check.not_none(b.cur_block).label
        done, slow = e.cont(), e.cont(cold=True)
        b.jnz(b.cmp('cugtl', fast, 1, ty=Ty.W), done, slow)
        b.block(slow, cold=True)
        e.must(b.cmp('cnel', fast, 0, ty=Ty.W), state)
        item = call_keyed_helper(e, 'll_dict_get_exact', dict_obj, key_v, key_obj, op.key_type, kh=kh)
        e.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
        slow_sr = b.sr_steal(item)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
        return out

    item = call_keyed_helper(e, 'll_dict_get_exact', dict_obj, key_v, key_obj, op.key_type, kh=kh)
    e.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
    return b.sr_steal(item)


@lowers(DictItem)
def _dict_item(e: Emitter, op: DictItem) -> MirValue | None:
    state = check.not_none(op.state)
    dict_obj = e.obj(op.args[0])
    if op.args[1].rep is Rep.INT:
        return _dict_item_i64(e, op, dict_obj, state)
    return _dict_item_ref(e, op, dict_obj, state)


@lowers(DictLookupTuple2)
def _dict_lookup_tuple2(e: Emitter, op: DictLookupTuple2) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    dict_obj = e.obj(op.args[0])
    k0_obj = e.obj(op.args[1])
    k1_obj = e.obj(op.args[2])
    mode_i = 0 if op.mode == 'get' else (1 if op.mode == 'item' else 2)
    def_obj = e.obj(op.args[3]) if op.mode == 'get' else MirConst(0)
    dict_cls: type = frozendict if op.frozen else dict
    fast = check.not_none(emit_ll(
        e,
        _ll_dict_lookup_tuple2_inline,
        [
            (dict_obj, LL_MTYPES['ptr']),
            (k0_obj, LL_MTYPES['ptr']),
            (k1_obj, LL_MTYPES['ptr']),
            (def_obj, LL_MTYPES['ptr']),
            (MirConst(mode_i), LL_MTYPES['i32']),
            (e.tid, LL_MTYPES['u64']),
        ],
        exact=exact(dict_obj=dict_cls, k0=op.k0_cls, k1=op.k1_cls),
    ))
    fast_blk = check.not_none(b.cur_block).label
    contended = e.cont(cold=True)
    done = e.cont()
    b.jnz(b.cmp('ceql', fast, 1, ty=Ty.W), contended, done)
    b.block(contended, cold=True)
    slow = check.not_none(b.call(
        e.helper('ll_dict_lookup_tuple2_locked'),
        [
            (Ty.L, dict_obj),
            (Ty.L, k0_obj),
            (Ty.L, k1_obj),
            (Ty.L, def_obj),
            (Ty.W, MirConst(mode_i)),
            (Ty.L, e.tid),
        ],
        ty=Ty.L,
    ))
    slow_blk = check.not_none(b.cur_block).label
    b.jmp(done)
    b.block(done)
    res = b.tmp()
    b.emit(MirPhi(res, Ty.L, ((fast_blk, fast), (slow_blk, slow))))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), state)
    if op.mode == 'contains':
        return b.cmp('ceql' if op.negate else 'cnel', res, MirConst(id(None)), ty=Ty.W)
    return b.sr_steal(res)


def _dict_get_i64(
        e: Emitter,
        dict_cls: type,
        dict_obj: MirValue,
        k_i64: MirValue,
        def_obj: MirValue,
        state: FrameState,
) -> MirValue:
    b = e.b
    if e.inline_fast:
        fast = _emit_dict_probe0_i64(e, dict_cls, dict_obj, k_i64)
        fast_sr = b.sr_steal(fast)
        fast_blk = check.not_none(b.cur_block).label
        not_hit, miss, slow, done = e.cont(), e.cont(), e.cont(cold=True), e.cont()
        b.jnz(b.cmp('cugtl', fast, 1, ty=Ty.W), done, not_hit)
        b.block(not_hit)
        b.jnz_nonnull(fast, slow, miss)
        b.block(miss)
        miss_sr = b.sr_new(def_obj)
        miss_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(slow, cold=True)
        item = check.not_none(b.call(
            e.helper('ll_dict_get_default_i64'),
            [(Ty.L, dict_obj), (Ty.L, k_i64), (Ty.L, def_obj), (Ty.L, e.tid)],
            ty=Ty.L,
        ))
        e.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
        slow_sr = b.sr_steal(item)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (miss_blk, miss_sr), (slow_blk, slow_sr))))
        return out

    item = check.not_none(b.call(
        e.helper('ll_dict_get_default_i64'),
        [(Ty.L, dict_obj), (Ty.L, k_i64), (Ty.L, def_obj), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
    return b.sr_steal(item)


@lowers(DictGet)
def _dict_get(e: Emitter, op: DictGet) -> MirValue | None:
    b = e.b
    dict_obj = e.obj(op.args[0])
    def_obj = e.obj(op.args[2])
    dict_cls: type = frozendict if op.frozen else dict
    state = check.not_none(op.state)

    if op.args[1].rep is Rep.INT:
        return _dict_get_i64(e, dict_cls, dict_obj, e.val(op.args[1]), def_obj, state)

    key_v = op.args[1]
    key_obj = e.obj(key_v)
    kh = const_key_hash(e, key_v)
    extra = [(Ty.L, def_obj)]

    if e.inline_fast and (ih := inline_dict_hash(e, key_v, key_obj, op.key_type)) is not None:
        fast = emit_dict_probe0_ref(e, dict_cls, dict_obj, key_obj, *ih)
        fast_sr = b.sr_steal(fast)
        fast_blk = check.not_none(b.cur_block).label
        not_hit, miss, slow, done = e.cont(), e.cont(), e.cont(cold=True), e.cont()
        b.jnz(b.cmp('cugtl', fast, 1, ty=Ty.W), done, not_hit)
        b.block(not_hit)
        b.jnz_nonnull(fast, slow, miss)
        b.block(miss)
        miss_sr = b.sr_new(def_obj)
        miss_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(slow, cold=True)
        item = call_keyed_helper(e, 'll_dict_get_default', dict_obj, key_v, key_obj, op.key_type, extra_args=extra, kh=kh)  # noqa: E501
        e.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
        slow_sr = b.sr_steal(item)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (miss_blk, miss_sr), (slow_blk, slow_sr))))
        return out

    item = call_keyed_helper(e, 'll_dict_get_default', dict_obj, key_v, key_obj, op.key_type, extra_args=extra, kh=kh)
    e.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
    return b.sr_steal(item)


@lowers(DictPop)
def _dict_pop(e: Emitter, op: DictPop) -> MirValue | None:
    def_arg: MirValue = e.obj(op.args[2]) if op.has_default else MirConst(0)
    key_v = op.args[1]
    kh = const_key_hash(e, key_v)
    val = call_keyed_helper(
        e,
        'll_dict_pop_pure',
        e.obj(op.args[0]),
        key_v,
        e.obj(key_v),
        op.key_type,
        extra_args=[(Ty.L, def_arg)],
        kh=kh,
    )
    e.must(e.b.cmp('cnel', val, 0, ty=Ty.W), check.not_none(op.state))
    return e.b.sr_steal(val)


@lowers(StoreDictItem)
def _store_dict_item(e: Emitter, op: StoreDictItem) -> MirValue | None:
    b = e.b
    dct, key, val = op.args
    if key.rep is Rep.INT:
        ok = check.not_none(b.call(
            e.helper('ll_store_subscr_dict_int_keep'),
            [
                (Ty.L, e.obj(dct)),
                (Ty.L, e.val(key)),
                (Ty.L, steal_ref(e, val, op.owned)),
                (Ty.L, e.scratch),
                (Ty.L, e.tstate),
                (Ty.L, e.tid),
            ],
            ty=Ty.W,
        ))
        e.must(ok, check.not_none(op.state))
        return b.load(e.scratch, ty=Ty.L)

    kh = const_key_hash(e, key)
    ok = call_keyed_helper(
        e,
        'll_store_subscr_dict_pure_keep',
        e.obj(dct),
        key,
        e.obj(key),
        op.key_type,
        extra_args=[(Ty.L, steal_ref(e, val, op.owned)), (Ty.L, e.scratch)],
        ty=Ty.W,
        kh=kh,
    )
    e.must(ok, check.not_none(op.state))
    return b.load(e.scratch, ty=Ty.L)


@lowers(BuildEmptyDict)
def _build_empty_dict(e: Emitter, op: BuildEmptyDict) -> MirValue | None:
    b = e.b
    made = check.not_none(b.call(
        e.helper('ll_new_empty_dict'),
        [(Ty.L, e.tstate), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    ok = e.cont()
    b.jnz_nonnull(made, ok, e.oom())
    b.block(ok)
    return b.sr_steal(made)


@lowers(BuildDict)
def _build_dict(e: Emitter, op: BuildDict) -> MirValue | None:
    b = e.b
    n_pairs = len(op.args) // 2
    for i, arg in enumerate(op.args):
        b.store(b.sr_borrow(e.val(arg)), b.add(e.scratch, 8 * i), ty=Ty.L)
    made = check.not_none(b.call(
        e.helper('ll_build_map'), [(Ty.L, e.scratch), (Ty.W, MirConst(n_pairs))], ty=Ty.L,
    ))
    for arg, is_owned in zip(op.args, op.owned, strict=True):
        if is_owned:
            b.sr_xclose(e.val(arg))
    ok = e.cont()
    b.jnz_nonnull(made, ok, e.oom())
    b.block(ok)
    return b.sr_steal(made)
