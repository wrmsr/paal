"""`set` / `frozenset` mutation, binary operation, and construction lowering."""
import typing as ta

from ....llpy.lib.sets import set_probe0_i64_inline as _ll_set_probe0_i64_inline
from ....llpy.types import MTYPES as LL_MTYPES
from ....mir.nodes import Const as MirConst
from ....mir.nodes import Ty
from ....mir.nodes import Value as MirValue
from ....utils import check
from ...ir.ops import BuildEmptySet
from ...ir.ops import SetAdd
from ...ir.ops import SetAndLen
from ...ir.ops import SetBinop
from ...ir.ops import SetCompare
from ...ir.ops import SetDiscard
from ...ir.ops import SetIorSub
from ...ir.ops import SetIsDisjoint
from ...ir.reps import Rep
from ..assets import RuntimeAssets
from ..guardsink import GuardDeoptSink
from ..mirstate import MirEmitter
from ..rules import lowers
from .common import call_keyed_helper
from .common import const_key_hash


if ta.TYPE_CHECKING:
    from ..context import LowerRuleCtx


##


class SetLowering:
    """Narrow capability-injected lowering for `set` / `frozenset` operations."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            guards: GuardDeoptSink,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._guards = guards

    def set_add(self, op: SetAdd) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        if op.args[1].rep is Rep.INT:
            s_o = mir.obj(op.args[0])
            k = mir.val(op.args[1])
            if mir.inline_fast:
                hit_rc = check.not_none(mir.emit_ll(
                    _ll_set_probe0_i64_inline,
                    [
                        (s_o, LL_MTYPES['ptr']),
                        (k, LL_MTYPES['i64']),
                        (MirConst(0), LL_MTYPES['i32']),
                        (mir.tid, LL_MTYPES['u64']),
                    ],
                    syms={'PyMutex_Unlock': assets.address('PyMutex_Unlock')},
                ))
                done, miss = mir.cont(), mir.cont()
                b.jnz(b.cmp('ceqw', hit_rc, 1, ty=Ty.W), done, miss)
                b.block(miss)
                ok_i = check.not_none(b.call(
                    assets.helper('ll_set_add_int'),
                    [(Ty.L, s_o), (Ty.L, k), (Ty.L, mir.tstate), (Ty.L, mir.tid)],
                    ty=Ty.W,
                ))
                guards.must(ok_i, check.not_none(op.state))
                b.jmp(done)
                b.block(done)
                return None

            ok_i = check.not_none(b.call(
                assets.helper('ll_set_add_int'),
                [(Ty.L, s_o), (Ty.L, k), (Ty.L, mir.tstate), (Ty.L, mir.tid)],
                ty=Ty.W,
            ))
            guards.must(ok_i, check.not_none(op.state))
            return None

        key_v = op.args[1]
        kh = const_key_hash(mir, key_v)
        ok = call_keyed_helper(
            mir,
            assets,
            'll_set_add_pure',
            mir.obj(op.args[0]),
            key_v,
            mir.obj(key_v),
            op.key_type,
            ty=Ty.W,
            kh=kh,
        )
        guards.must(ok, check.not_none(op.state))
        return None

    def set_discard(self, op: SetDiscard) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        if op.args[1].rep is Rep.INT:
            ok_i = check.not_none(b.call(
                assets.helper('ll_set_discard_int'),
                [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.val(op.args[1])), (Ty.L, mir.scratch), (Ty.L, mir.tid)],
                ty=Ty.W,
            ))
            guards.must(ok_i, check.not_none(op.state))
            return b.load(mir.scratch, ty=Ty.L)

        key_v = op.args[1]
        kh = const_key_hash(mir, key_v)
        ok = call_keyed_helper(
            mir,
            assets,
            'll_set_discard_pure',
            mir.obj(op.args[0]),
            key_v,
            mir.obj(key_v),
            op.key_type,
            extra_args=[(Ty.L, mir.scratch)],
            ty=Ty.W,
            kh=kh,
        )
        guards.must(ok, check.not_none(op.state))
        return b.load(mir.scratch, ty=Ty.L)

    def set_binop(self, op: SetBinop) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper(f'll_set_binop_{op.op}'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1])), (Ty.L, mir.tid)],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(res)

    def set_ior_sub(self, op: SetIorSub) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper('ll_set_ior_sub'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1])), (Ty.L, mir.obj(op.args[2])), (Ty.L, mir.tid)],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(res)

    def set_and_len(self, op: SetAndLen) -> MirValue | None:
        mir = self._mir
        b = mir.b
        cnt = check.not_none(b.call(
            self._assets.helper('ll_set_and_len'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1])), (Ty.L, mir.tid)],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('csgel', cnt, 0, ty=Ty.W), check.not_none(op.state))
        return cnt

    def set_isdisjoint(self, op: SetIsDisjoint) -> MirValue | None:
        mir = self._mir
        b = mir.b
        rc = check.not_none(b.call(
            self._assets.helper('ll_set_isdisjoint_pure'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1])), (Ty.L, mir.tid)],
            ty=Ty.W,
        ))
        self._guards.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))
        return rc

    def set_compare(self, op: SetCompare) -> MirValue | None:
        mir = self._mir
        b = mir.b
        rc = check.not_none(b.call(
            self._assets.helper(f'll_set_compare_{op.cond}'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1])), (Ty.L, mir.tid)],
            ty=Ty.W,
        ))
        self._guards.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))
        return rc

    def build_empty_set(self, op: BuildEmptySet) -> MirValue | None:
        mir = self._mir
        b = mir.b
        made = check.not_none(b.call(
            self._assets.helper('ll_build_set'),
            [(Ty.L, MirConst(0)), (Ty.W, MirConst(0))],
            ty=Ty.L,
        ))
        ok = mir.cont()
        b.jnz_nonnull(made, ok, mir.oom())
        b.block(ok)
        return b.sr_steal(made)


##


@lowers(SetAdd)
def _set_add(lo: LowerRuleCtx, op: SetAdd) -> MirValue | None:
    return lo.builtins.sets.set_add(op)


@lowers(SetDiscard)
def _set_discard(lo: LowerRuleCtx, op: SetDiscard) -> MirValue | None:
    return lo.builtins.sets.set_discard(op)


@lowers(SetBinop)
def _set_binop(lo: LowerRuleCtx, op: SetBinop) -> MirValue | None:
    return lo.builtins.sets.set_binop(op)


@lowers(SetIorSub)
def _set_ior_sub(lo: LowerRuleCtx, op: SetIorSub) -> MirValue | None:
    return lo.builtins.sets.set_ior_sub(op)


@lowers(SetAndLen)
def _set_and_len(lo: LowerRuleCtx, op: SetAndLen) -> MirValue | None:
    return lo.builtins.sets.set_and_len(op)


@lowers(SetIsDisjoint)
def _set_isdisjoint(lo: LowerRuleCtx, op: SetIsDisjoint) -> MirValue | None:
    return lo.builtins.sets.set_isdisjoint(op)


@lowers(SetCompare)
def _set_compare(lo: LowerRuleCtx, op: SetCompare) -> MirValue | None:
    return lo.builtins.sets.set_compare(op)


@lowers(BuildEmptySet)
def _build_empty_set(lo: LowerRuleCtx, op: BuildEmptySet) -> MirValue | None:
    return lo.builtins.sets.build_empty_set(op)
