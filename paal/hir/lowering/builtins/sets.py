"""`set` / `frozenset` mutation, binary operation, and construction lowering."""
from ....llpy.lib.mappings import set_probe0_i64_inline as _ll_set_probe0_i64_inline
from ....mir.nodes import Const as MirConst
from ....mir.nodes import Ty
from ....mir.nodes import Value as MirValue
from ....utils import check
from ...ir.ops import BuildEmptySet
from ...ir.ops import SetAdd
from ...ir.ops import SetAndLen
from ...ir.ops import SetBinop
from ...ir.ops import SetDiscard
from ...ir.ops import SetIorSub
from ...ir.ops import SetIsDisjoint
from ...ir.reps import Rep
from ..rules import Emitter
from ..rules import lowers
from .common import LL_MTYPES
from .common import const_key_hash
from .common import emit_ll
from .dicts import call_keyed_helper


##


@lowers(SetAdd)
def _set_add(e: Emitter, op: SetAdd) -> MirValue | None:
    b = e.b
    if op.args[1].rep is Rep.INT:
        s_o = e.obj(op.args[0])
        k = e.val(op.args[1])
        if e.inline_fast:
            hit_rc = check.not_none(emit_ll(
                e,
                _ll_set_probe0_i64_inline,
                [
                    (s_o, LL_MTYPES['ptr']),
                    (k, LL_MTYPES['i64']),
                    (MirConst(0), LL_MTYPES['i32']),
                    (e.tid, LL_MTYPES['u64']),
                ],
                syms={'PyMutex_Unlock': e.address('PyMutex_Unlock')},
            ))
            done, miss = e.cont(), e.cont()
            b.jnz(b.cmp('ceqw', hit_rc, 1, ty=Ty.W), done, miss)
            b.block(miss)
            ok_i = check.not_none(b.call(
                e.helper('ll_set_add_int'),
                [(Ty.L, s_o), (Ty.L, k), (Ty.L, e.tstate), (Ty.L, e.tid)],
                ty=Ty.W,
            ))
            e.must(ok_i, check.not_none(op.state))
            b.jmp(done)
            b.block(done)
            return None

        ok_i = check.not_none(b.call(
            e.helper('ll_set_add_int'),
            [(Ty.L, s_o), (Ty.L, k), (Ty.L, e.tstate), (Ty.L, e.tid)],
            ty=Ty.W,
        ))
        e.must(ok_i, check.not_none(op.state))
        return None

    key_v = op.args[1]
    kh = const_key_hash(e, key_v)
    ok = call_keyed_helper(e, 'll_set_add_pure', e.obj(op.args[0]), key_v, e.obj(key_v), op.key_type, ty=Ty.W, kh=kh)
    e.must(ok, check.not_none(op.state))
    return None


@lowers(SetDiscard)
def _set_discard(e: Emitter, op: SetDiscard) -> MirValue | None:
    b = e.b
    if op.args[1].rep is Rep.INT:
        ok_i = check.not_none(b.call(
            e.helper('ll_set_discard_int'),
            [(Ty.L, e.obj(op.args[0])), (Ty.L, e.val(op.args[1])), (Ty.L, e.scratch), (Ty.L, e.tid)],
            ty=Ty.W,
        ))
        e.must(ok_i, check.not_none(op.state))
        return b.load(e.scratch, ty=Ty.L)

    key_v = op.args[1]
    kh = const_key_hash(e, key_v)
    ok = call_keyed_helper(
        e,
        'll_set_discard_pure',
        e.obj(op.args[0]),
        key_v,
        e.obj(key_v),
        op.key_type,
        extra_args=[(Ty.L, e.scratch)],
        ty=Ty.W,
        kh=kh,
    )
    e.must(ok, check.not_none(op.state))
    return b.load(e.scratch, ty=Ty.L)


@lowers(SetBinop)
def _set_binop(e: Emitter, op: SetBinop) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper(f'll_set_binop_{op.op}'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(SetIorSub)
def _set_ior_sub(e: Emitter, op: SetIorSub) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper('ll_set_ior_sub'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.obj(op.args[2])), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(SetAndLen)
def _set_and_len(e: Emitter, op: SetAndLen) -> MirValue | None:
    b = e.b
    cnt = check.not_none(b.call(
        e.helper('ll_set_and_len'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    e.must(b.cmp('csgel', cnt, 0, ty=Ty.W), check.not_none(op.state))
    return cnt


@lowers(SetIsDisjoint)
def _set_isdisjoint(e: Emitter, op: SetIsDisjoint) -> MirValue | None:
    b = e.b
    rc = check.not_none(b.call(
        e.helper('ll_set_isdisjoint_pure'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.tid)],
        ty=Ty.W,
    ))
    e.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))
    return rc


@lowers(BuildEmptySet)
def _build_empty_set(e: Emitter, op: BuildEmptySet) -> MirValue | None:
    b = e.b
    made = check.not_none(b.call(
        e.helper('paal_build_set'), [(Ty.L, MirConst(0)), (Ty.W, MirConst(0))], ty=Ty.L,
    ))
    ok = e.cont()
    b.jnz_nonnull(made, ok, e.oom())
    b.block(ok)
    return b.sr_steal(made)
