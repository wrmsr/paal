"""`dict` / `frozendict` lookup, mutation, and construction lowering."""
import typing as ta

from ....llpy.lib.mappings import dict_lookup_tuple2_inline as _ll_dict_lookup_tuple2_inline
from ....llpy.lib.mappings import dict_probe0_gen_inline as _ll_dict_probe0_gen_inline
from ....llpy.lib.mappings import dict_probe0_i64_inline as _ll_dict_probe0_i64_inline
from ....llpy.lib.mappings import dict_probe0_str_inline as _ll_dict_probe0_str_inline
from ....mir.nodes import Const as MirConst
from ....mir.nodes import Phi as MirPhi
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
from ..assets import RuntimeAssets
from ..callouts import CallOutCoordinator
from ..guardsink import GuardDeoptSink
from ..mirstate import MirEmitter
from ..rules import lowers
from .common import LL_MTYPES
from .common import call_keyed_helper
from .common import const_key_hash
from .common import emit_ll
from .common import exact
from .common import inline_dict_hash
from .common import steal_ref


if ta.TYPE_CHECKING:
    from ..mirlowering import Lowerer


##


def _emit_dict_probe0_ref(
        mir: MirEmitter,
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
            mir,
            _ll_dict_probe0_str_inline,
            [
                (dict_obj, LL_MTYPES['ptr']),
                (key_obj, LL_MTYPES['ptr']),
                (h, LL_MTYPES['i64']),
                (mir.tid, LL_MTYPES['u64']),
            ],
            exact=exact(dict_obj=dict_cls),
        ))

    return check.not_none(emit_ll(
        mir,
        _ll_dict_probe0_gen_inline,
        [
            (dict_obj, LL_MTYPES['ptr']),
            (key_obj, LL_MTYPES['ptr']),
            (h, LL_MTYPES['i64']),
            (MirConst(1 if is_int else 0), LL_MTYPES['i32']),
            (mir.tid, LL_MTYPES['u64']),
        ],
        exact=exact(dict_obj=dict_cls),
    ))


def _emit_dict_probe0_i64(mir: MirEmitter, dict_cls: type, dict_obj: MirValue, k_i64: MirValue) -> MirValue:
    return check.not_none(emit_ll(
        mir,
        _ll_dict_probe0_i64_inline,
        [(dict_obj, LL_MTYPES['ptr']), (k_i64, LL_MTYPES['i64']), (mir.tid, LL_MTYPES['u64'])],
        exact=exact(dict_obj=dict_cls),
    ))


class DictLowering:
    """Narrow capability-injected lowering for `dict` / `frozendict` operations."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            guards: GuardDeoptSink,
            callouts: CallOutCoordinator,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._guards = guards
        self._callouts = callouts

    def _dict_item_i64_landing(
            self,
            dict_cls: type,
            dict_obj: MirValue,
            k_i64: MirValue,
            landing: Landing,
            state: FrameState,
    ) -> MirValue:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        if mir.inline_fast:
            fast = _emit_dict_probe0_i64(mir, dict_cls, dict_obj, k_i64)
            fast_sr = b.sr_steal(fast)
            fast_blk = check.not_none(b.cur_block).label
            not_hit, slow, absent, done = mir.cont(cold=True), mir.cont(cold=True), mir.cont(cold=True), mir.cont()
            b.jnz(b.cmp('cugtl', fast, 1, ty=Ty.W), done, not_hit)
            b.block(not_hit, cold=True)
            b.jnz_nonnull(fast, slow, absent)
            b.block(slow, cold=True)
            item = check.not_none(b.call(
                assets.helper('ll_dict_get_status_i64'),
                [(Ty.L, dict_obj), (Ty.L, k_i64), (Ty.L, mir.tid)],
                ty=Ty.L,
            ))
            guards.must(b.cmp('cnel', item, 1, ty=Ty.W), state)
            slow_hit = mir.cont(cold=True)
            b.jnz_nonnull(item, slow_hit, absent)
            b.block(slow_hit, cold=True)
            slow_sr = b.sr_steal(item)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(absent, cold=True)
            self._callouts.land(landing, state)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
            return out

        item = check.not_none(b.call(
            assets.helper('ll_dict_get_status_i64'),
            [(Ty.L, dict_obj), (Ty.L, k_i64), (Ty.L, mir.tid)],
            ty=Ty.L,
        ))
        guards.must(b.cmp('cnel', item, 1, ty=Ty.W), state)
        there, absent = mir.cont(), mir.cont(cold=True)
        b.jnz_nonnull(item, there, absent)
        b.block(absent, cold=True)
        self._callouts.land(landing, state)
        b.block(there)
        return b.sr_steal(item)

    def _dict_item_i64(self, op: DictItem, dict_obj: MirValue, state: FrameState) -> MirValue:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        k_i64 = mir.val(op.args[1])
        dict_cls: type = frozendict if op.frozen else dict

        if op.landing is not None:
            return self._dict_item_i64_landing(dict_cls, dict_obj, k_i64, op.landing, state)

        if mir.inline_fast:
            fast = _emit_dict_probe0_i64(mir, dict_cls, dict_obj, k_i64)
            fast_sr = b.sr_steal(fast)
            fast_blk = check.not_none(b.cur_block).label
            done, slow = mir.cont(), mir.cont(cold=True)
            b.jnz(b.cmp('cugtl', fast, 1, ty=Ty.W), done, slow)
            b.block(slow, cold=True)
            guards.must(b.cmp('cnel', fast, 0, ty=Ty.W), state)
            item = check.not_none(b.call(
                assets.helper('ll_dict_get_exact_i64'),
                [(Ty.L, dict_obj), (Ty.L, k_i64), (Ty.L, mir.tid)],
                ty=Ty.L,
            ))
            guards.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
            slow_sr = b.sr_steal(item)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
            return out

        item = check.not_none(b.call(
            assets.helper('ll_dict_get_exact_i64'),
            [(Ty.L, dict_obj), (Ty.L, k_i64), (Ty.L, mir.tid)],
            ty=Ty.L,
        ))
        guards.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
        return b.sr_steal(item)

    def _dict_item_ref(self, op: DictItem, dict_obj: MirValue, state: FrameState) -> MirValue:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        key_v = op.args[1]
        key_obj = mir.obj(key_v)
        kh = const_key_hash(mir, key_v)
        dict_cls: type = frozendict if op.frozen else dict

        if op.landing is not None:
            if mir.inline_fast and (ih := inline_dict_hash(mir, key_v, key_obj, op.key_type)) is not None:
                fast = _emit_dict_probe0_ref(mir, dict_cls, dict_obj, key_obj, *ih)
                fast_sr = b.sr_steal(fast)
                fast_blk = check.not_none(b.cur_block).label
                not_hit, slow, absent, done = mir.cont(cold=True), mir.cont(cold=True), mir.cont(cold=True), mir.cont()
                b.jnz(b.cmp('cugtl', fast, 1, ty=Ty.W), done, not_hit)
                b.block(not_hit, cold=True)
                b.jnz_nonnull(fast, slow, absent)
                b.block(slow, cold=True)
                item = call_keyed_helper(
                    mir,
                    assets,
                    'll_dict_get_status',
                    dict_obj,
                    key_v,
                    key_obj,
                    op.key_type,
                    kh=kh,
                )
                guards.must(b.cmp('cnel', item, 1, ty=Ty.W), state)
                slow_hit = mir.cont(cold=True)
                b.jnz_nonnull(item, slow_hit, absent)
                b.block(slow_hit, cold=True)
                slow_sr = b.sr_steal(item)
                slow_blk = check.not_none(b.cur_block).label
                b.jmp(done)
                b.block(absent, cold=True)
                self._callouts.land(op.landing, state)
                b.block(done)
                out = b.tmp()
                b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
                return out

            item = call_keyed_helper(mir, assets, 'll_dict_get_status', dict_obj, key_v, key_obj, op.key_type, kh=kh)
            guards.must(b.cmp('cnel', item, 1, ty=Ty.W), state)
            there, absent = mir.cont(), mir.cont(cold=True)
            b.jnz_nonnull(item, there, absent)
            b.block(absent, cold=True)
            self._callouts.land(op.landing, state)
            b.block(there)
            return b.sr_steal(item)

        if mir.inline_fast and (ih := inline_dict_hash(mir, key_v, key_obj, op.key_type)) is not None:
            fast = _emit_dict_probe0_ref(mir, dict_cls, dict_obj, key_obj, *ih)
            fast_sr = b.sr_steal(fast)
            fast_blk = check.not_none(b.cur_block).label
            done, slow = mir.cont(), mir.cont(cold=True)
            b.jnz(b.cmp('cugtl', fast, 1, ty=Ty.W), done, slow)
            b.block(slow, cold=True)
            guards.must(b.cmp('cnel', fast, 0, ty=Ty.W), state)
            item = call_keyed_helper(mir, assets, 'll_dict_get_exact', dict_obj, key_v, key_obj, op.key_type, kh=kh)
            guards.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
            slow_sr = b.sr_steal(item)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
            return out

        item = call_keyed_helper(mir, assets, 'll_dict_get_exact', dict_obj, key_v, key_obj, op.key_type, kh=kh)
        guards.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
        return b.sr_steal(item)

    def dict_item(self, op: DictItem) -> MirValue | None:
        state = check.not_none(op.state)
        dict_obj = self._mir.obj(op.args[0])
        if op.args[1].rep is Rep.INT:
            return self._dict_item_i64(op, dict_obj, state)
        return self._dict_item_ref(op, dict_obj, state)

    def dict_lookup_tuple2(self, op: DictLookupTuple2) -> MirValue | None:
        mir = self._mir
        b = mir.b
        state = check.not_none(op.state)
        dict_obj = mir.obj(op.args[0])
        k0_obj = mir.obj(op.args[1])
        k1_obj = mir.obj(op.args[2])
        mode_i = 0 if op.mode == 'get' else (1 if op.mode == 'item' else 2)
        def_obj = mir.obj(op.args[3]) if op.mode == 'get' else MirConst(0)
        dict_cls: type = frozendict if op.frozen else dict
        fast = check.not_none(emit_ll(
            mir,
            _ll_dict_lookup_tuple2_inline,
            [
                (dict_obj, LL_MTYPES['ptr']),
                (k0_obj, LL_MTYPES['ptr']),
                (k1_obj, LL_MTYPES['ptr']),
                (def_obj, LL_MTYPES['ptr']),
                (MirConst(mode_i), LL_MTYPES['i32']),
                (mir.tid, LL_MTYPES['u64']),
            ],
            exact=exact(dict_obj=dict_cls, k0=op.k0_cls, k1=op.k1_cls),
        ))
        fast_blk = check.not_none(b.cur_block).label
        contended = mir.cont(cold=True)
        done = mir.cont()
        b.jnz(b.cmp('ceql', fast, 1, ty=Ty.W), contended, done)
        b.block(contended, cold=True)
        slow = check.not_none(b.call(
            self._assets.helper('ll_dict_lookup_tuple2_locked'),
            [
                (Ty.L, dict_obj),
                (Ty.L, k0_obj),
                (Ty.L, k1_obj),
                (Ty.L, def_obj),
                (Ty.W, MirConst(mode_i)),
                (Ty.L, mir.tid),
            ],
            ty=Ty.L,
        ))
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        res = b.tmp()
        b.emit(MirPhi(res, Ty.L, ((fast_blk, fast), (slow_blk, slow))))
        self._guards.must(b.cmp('cnel', res, 0, ty=Ty.W), state)
        if op.mode == 'contains':
            return b.cmp('ceql' if op.negate else 'cnel', res, MirConst(id(None)), ty=Ty.W)
        return b.sr_steal(res)

    def _dict_get_i64(
            self,
            dict_cls: type,
            dict_obj: MirValue,
            k_i64: MirValue,
            def_obj: MirValue,
            state: FrameState,
    ) -> MirValue:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        if mir.inline_fast:
            fast = _emit_dict_probe0_i64(mir, dict_cls, dict_obj, k_i64)
            fast_sr = b.sr_steal(fast)
            fast_blk = check.not_none(b.cur_block).label
            not_hit, miss, slow, done = mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont()
            b.jnz(b.cmp('cugtl', fast, 1, ty=Ty.W), done, not_hit)
            b.block(not_hit)
            b.jnz_nonnull(fast, slow, miss)
            b.block(miss)
            miss_sr = b.sr_new(def_obj)
            miss_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(slow, cold=True)
            item = check.not_none(b.call(
                assets.helper('ll_dict_get_default_i64'),
                [(Ty.L, dict_obj), (Ty.L, k_i64), (Ty.L, def_obj), (Ty.L, mir.tid)],
                ty=Ty.L,
            ))
            guards.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
            slow_sr = b.sr_steal(item)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (miss_blk, miss_sr), (slow_blk, slow_sr))))
            return out

        item = check.not_none(b.call(
            assets.helper('ll_dict_get_default_i64'),
            [(Ty.L, dict_obj), (Ty.L, k_i64), (Ty.L, def_obj), (Ty.L, mir.tid)],
            ty=Ty.L,
        ))
        guards.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
        return b.sr_steal(item)

    def dict_get(self, op: DictGet) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        dict_obj = mir.obj(op.args[0])
        def_obj = mir.obj(op.args[2])
        dict_cls: type = frozendict if op.frozen else dict
        state = check.not_none(op.state)

        if op.args[1].rep is Rep.INT:
            return self._dict_get_i64(dict_cls, dict_obj, mir.val(op.args[1]), def_obj, state)

        key_v = op.args[1]
        key_obj = mir.obj(key_v)
        kh = const_key_hash(mir, key_v)
        extra = [(Ty.L, def_obj)]

        if mir.inline_fast and (ih := inline_dict_hash(mir, key_v, key_obj, op.key_type)) is not None:
            fast = _emit_dict_probe0_ref(mir, dict_cls, dict_obj, key_obj, *ih)
            fast_sr = b.sr_steal(fast)
            fast_blk = check.not_none(b.cur_block).label
            not_hit, miss, slow, done = mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont()
            b.jnz(b.cmp('cugtl', fast, 1, ty=Ty.W), done, not_hit)
            b.block(not_hit)
            b.jnz_nonnull(fast, slow, miss)
            b.block(miss)
            miss_sr = b.sr_new(def_obj)
            miss_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(slow, cold=True)
            item = call_keyed_helper(
                mir,
                assets,
                'll_dict_get_default',
                dict_obj,
                key_v,
                key_obj,
                op.key_type,
                extra_args=extra,
                kh=kh,
            )
            guards.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
            slow_sr = b.sr_steal(item)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (miss_blk, miss_sr), (slow_blk, slow_sr))))
            return out

        item = call_keyed_helper(
            mir,
            assets,
            'll_dict_get_default',
            dict_obj,
            key_v,
            key_obj,
            op.key_type,
            extra_args=extra,
            kh=kh,
        )
        guards.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
        return b.sr_steal(item)

    def dict_pop(self, op: DictPop) -> MirValue | None:
        mir = self._mir
        def_arg: MirValue = mir.obj(op.args[2]) if op.has_default else MirConst(0)
        key_v = op.args[1]
        kh = const_key_hash(mir, key_v)
        val = call_keyed_helper(
            mir,
            self._assets,
            'll_dict_pop_pure',
            mir.obj(op.args[0]),
            key_v,
            mir.obj(key_v),
            op.key_type,
            extra_args=[(Ty.L, def_arg)],
            kh=kh,
        )
        self._guards.must(mir.b.cmp('cnel', val, 0, ty=Ty.W), check.not_none(op.state))
        return mir.b.sr_steal(val)

    def store_dict_item(self, op: StoreDictItem) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        dct, key, val = op.args
        if key.rep is Rep.INT:
            ok = check.not_none(b.call(
                assets.helper('ll_store_subscr_dict_int_keep'),
                [
                    (Ty.L, mir.obj(dct)),
                    (Ty.L, mir.val(key)),
                    (Ty.L, steal_ref(mir, val, op.owned)),
                    (Ty.L, mir.scratch),
                    (Ty.L, mir.tstate),
                    (Ty.L, mir.tid),
                ],
                ty=Ty.W,
            ))
            guards.must(ok, check.not_none(op.state))
            return b.load(mir.scratch, ty=Ty.L)

        kh = const_key_hash(mir, key)
        ok = call_keyed_helper(
            mir,
            assets,
            'll_store_subscr_dict_pure_keep',
            mir.obj(dct),
            key,
            mir.obj(key),
            op.key_type,
            extra_args=[(Ty.L, steal_ref(mir, val, op.owned)), (Ty.L, mir.scratch)],
            ty=Ty.W,
            kh=kh,
        )
        guards.must(ok, check.not_none(op.state))
        return b.load(mir.scratch, ty=Ty.L)

    def build_empty_dict(self, op: BuildEmptyDict) -> MirValue | None:
        mir = self._mir
        b = mir.b
        made = check.not_none(b.call(
            self._assets.helper('ll_new_empty_dict'),
            [(Ty.L, mir.tstate), (Ty.L, mir.tid)],
            ty=Ty.L,
        ))
        ok = mir.cont()
        b.jnz_nonnull(made, ok, mir.oom())
        b.block(ok)
        return b.sr_steal(made)

    def build_dict(self, op: BuildDict) -> MirValue | None:
        mir = self._mir
        b = mir.b
        n_pairs = len(op.args) // 2
        for i, arg in enumerate(op.args):
            b.store(b.sr_borrow(mir.val(arg)), b.add(mir.scratch, 8 * i), ty=Ty.L)
        made = check.not_none(b.call(
            self._assets.helper('ll_build_map'),
            [(Ty.L, mir.scratch), (Ty.W, MirConst(n_pairs))],
            ty=Ty.L,
        ))
        for arg, is_owned in zip(op.args, op.owned, strict=True):
            if is_owned:
                b.sr_xclose(mir.val(arg))
        ok = mir.cont()
        b.jnz_nonnull(made, ok, mir.oom())
        b.block(ok)
        return b.sr_steal(made)


##


@lowers(DictItem)
def _dict_item(lo: Lowerer, op: DictItem) -> MirValue | None:
    return lo.builtins.dicts.dict_item(op)


@lowers(DictLookupTuple2)
def _dict_lookup_tuple2(lo: Lowerer, op: DictLookupTuple2) -> MirValue | None:
    return lo.builtins.dicts.dict_lookup_tuple2(op)


@lowers(DictGet)
def _dict_get(lo: Lowerer, op: DictGet) -> MirValue | None:
    return lo.builtins.dicts.dict_get(op)


@lowers(DictPop)
def _dict_pop(lo: Lowerer, op: DictPop) -> MirValue | None:
    return lo.builtins.dicts.dict_pop(op)


@lowers(StoreDictItem)
def _store_dict_item(lo: Lowerer, op: StoreDictItem) -> MirValue | None:
    return lo.builtins.dicts.store_dict_item(op)


@lowers(BuildEmptyDict)
def _build_empty_dict(lo: Lowerer, op: BuildEmptyDict) -> MirValue | None:
    return lo.builtins.dicts.build_empty_dict(op)


@lowers(BuildDict)
def _build_dict(lo: Lowerer, op: BuildDict) -> MirValue | None:
    return lo.builtins.dicts.build_dict(op)
