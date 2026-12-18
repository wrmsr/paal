"""
String operation lowering (`StrSlice`, `StrConcat`, `IntToStr`, `StrOrdItem`, `StrEqual`, `StrRepeat`, `Ord`, `Chr`).
"""
from ....llpy.lib.builtins import ord_fast_inline as _ll_ord_fast_inline
from ....llpy.lib.seqs import str_ord_item_inline as _ll_str_ord_item_inline
from ....mir.nodes import Const as MirConst
from ....mir.nodes import Phi as MirPhi
from ....mir.nodes import Ty
from ....mir.nodes import Value as MirValue
from ....utils import check
from ...ir.ops import Chr
from ...ir.ops import Const
from ...ir.ops import Dup
from ...ir.ops import IntToStr
from ...ir.ops import Item
from ...ir.ops import Ord
from ...ir.ops import StrConcat
from ...ir.ops import StrEqual
from ...ir.ops import StrOrdItem
from ...ir.ops import StrRepeat
from ...ir.ops import StrSlice
from ...ir.reps import Rep
from ..rules import Emitter
from ..rules import lowers
from .common import LL_MTYPES
from .common import OBJ
from .common import emit_ll
from .common import exact
from .common import is_compact_ascii


##


@lowers(StrSlice)
def _str_slice(e: Emitter, op: StrSlice) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper('paal_str_slice'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.val(op.args[1])), (Ty.L, e.val(op.args[2]))],
        ty=Ty.L,
    ))
    ok = e.cont()
    b.jnz_nonnull(res, ok, e.oom())
    b.block(ok)
    return b.sr_steal(res)


@lowers(StrConcat)
def _str_concat(e: Emitter, op: StrConcat) -> MirValue | None:
    b = e.b
    n = len(op.args)
    if n == 2:
        res = check.not_none(b.call(
            e.helper('paal_str_concat2'),
            [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
            ty=Ty.L,
        ))
    elif n == 3:
        res = check.not_none(b.call(
            e.helper('paal_str_concat3'),
            [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.obj(op.args[2]))],
            ty=Ty.L,
        ))
    else:
        scratch = e.scratch
        for k, a in enumerate(op.args):
            b.store(e.obj(a), b.add(scratch, 8 * k), ty=Ty.L)
        res = check.not_none(b.call(
            e.helper('paal_str_join_arr'),
            [(Ty.L, scratch), (Ty.L, MirConst(n))],
            ty=Ty.L,
        ))

    ok = e.cont()
    b.jnz_nonnull(res, ok, e.oom())
    b.block(ok)
    return b.sr_steal(res)


@lowers(IntToStr)
def _int_to_str(e: Emitter, op: IntToStr) -> MirValue | None:
    b = e.b
    a = op.args[0]
    if a.rep is Rep.INT:
        res = check.not_none(b.call(e.helper('paal_i64_to_str'), [(Ty.L, e.val(a))], ty=Ty.L))
    else:
        res = check.not_none(b.call(e.helper('paal_int_to_str'), [(Ty.L, e.obj(a))], ty=Ty.L))

    ok = e.cont()
    b.jnz_nonnull(res, ok, e.oom())
    b.block(ok)
    return b.sr_steal(res)


@lowers(StrOrdItem)
def _str_ord_item(e: Emitter, op: StrOrdItem) -> MirValue | None:
    b = e.b
    ch = check.not_none(emit_ll(
        e,
        _ll_str_ord_item_inline,
        [(e.obj(op.args[0]), LL_MTYPES['ptr']), (e.val(op.args[1]), LL_MTYPES['i64'])],
    ))
    e.must(b.cmp('csgel', ch, 0, ty=Ty.W), check.not_none(op.state))
    return ch


def _str_equal_const(
        e: Emitter,
        op: StrEqual,
        a0: object,
        lhs: MirValue,
        rhs: MirValue,
        s: str,
) -> MirValue:
    b = e.b
    if not s:
        length = b.load(b.add(lhs, OBJ.unicode_length_offset), ty=Ty.L)
        return b.cmp('cnel' if op.negate else 'ceql', length, 0, ty=Ty.W)

    if len(s) == 1 and ord(s) < 128:
        src_a0 = a0.args[0] if isinstance(a0, Dup) else a0
        if (
            isinstance(src_a0, Item) and
            src_a0.kind is str and
            id(s) == OBJ.ascii_strings_addr + ord(s) * OBJ.ascii_strings_stride
        ):
            return b.cmp('cnel' if op.negate else 'ceql', lhs, rhs, ty=Ty.W)

        home = e.meet_w
        check_ascii, check_byte, done = e.cont(), e.cont(), e.cont()
        b.store(MirConst(1 if op.negate else 0), home, ty=Ty.W)
        length = b.load(b.add(lhs, OBJ.unicode_length_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', length, 1, ty=Ty.W), check_ascii, done)
        b.block(check_ascii)
        b.jnz(is_compact_ascii(e, lhs), check_byte, done)
        b.block(check_byte)
        ch = b.load(b.add(lhs, OBJ.ascii_object_size), ty=Ty.W, op='loadub')
        b.store(b.cmp('cnew' if op.negate else 'ceqw', ch, ord(s), ty=Ty.W), home, ty=Ty.W)
        b.jmp(done)
        b.block(done)
        return b.load(home, ty=Ty.W)

    home = e.meet_w
    not_same, slow, done = e.cont(), e.cont(cold=True), e.cont()
    b.store(MirConst(0 if op.negate else 1), home, ty=Ty.W)
    b.jnz(b.cmp('ceql', lhs, rhs, ty=Ty.W), done, not_same)
    b.block(not_same)
    b.store(MirConst(1 if op.negate else 0), home, ty=Ty.W)
    length = b.load(b.add(lhs, OBJ.unicode_length_offset), ty=Ty.L)
    b.jnz(b.cmp('ceql', length, len(s), ty=Ty.W), slow, done)
    b.block(slow, cold=True)
    equal = check.not_none(b.call(e.helper('_PyUnicode_Equal'), [(Ty.L, lhs), (Ty.L, rhs)], ty=Ty.W))
    b.store(b.cmp('ceqw' if op.negate else 'cnew', equal, 0, ty=Ty.W), home, ty=Ty.W)
    b.jmp(done)
    b.block(done)
    return b.load(home, ty=Ty.W)


@lowers(StrEqual)
def _str_equal(e: Emitter, op: StrEqual) -> MirValue | None:
    b = e.b
    a0, a1 = op.args[0], op.args[1]
    if isinstance(a0, Const) and not isinstance(a1, Const):
        a0, a1 = a1, a0
    lhs, rhs = e.obj(a0), e.obj(a1)

    if isinstance(a1, Const) and type(a1.obj) is str:
        return _str_equal_const(e, op, a0, lhs, rhs, a1.obj)

    home = e.meet_w
    not_same, slow, done = e.cont(), e.cont(cold=True), e.cont()
    b.store(MirConst(0 if op.negate else 1), home, ty=Ty.W)
    b.jnz(b.cmp('ceql', lhs, rhs, ty=Ty.W), done, not_same)
    b.block(not_same)
    b.store(MirConst(1 if op.negate else 0), home, ty=Ty.W)
    l0 = b.load(b.add(lhs, OBJ.unicode_length_offset), ty=Ty.L)
    l1 = b.load(b.add(rhs, OBJ.unicode_length_offset), ty=Ty.L)
    b.jnz(b.cmp('ceql', l0, l1, ty=Ty.W), slow, done)
    b.block(slow, cold=True)
    equal = check.not_none(b.call(e.helper('_PyUnicode_Equal'), [(Ty.L, lhs), (Ty.L, rhs)], ty=Ty.W))
    b.store(b.cmp('ceqw' if op.negate else 'cnew', equal, 0, ty=Ty.W), home, ty=Ty.W)
    b.jmp(done)
    b.block(done)
    return b.load(home, ty=Ty.W)


@lowers(StrRepeat)
def _str_repeat(e: Emitter, op: StrRepeat) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper('ll_str_repeat'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.val(op.args[1]))],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(Ord)
def _ord(e: Emitter, op: Ord) -> MirValue | None:
    b = e.b
    ch = check.not_none(emit_ll(
        e,
        _ll_ord_fast_inline,
        [(e.obj(op.args[0]), LL_MTYPES['ptr'])],
        exact=exact(obj=op.kind),
    ))
    e.must(b.cmp('csgel', ch, 0, ty=Ty.W), check.not_none(op.state))
    return ch


@lowers(Chr)
def _chr(e: Emitter, op: Chr) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    v = e.val(op.args[0])
    fast, slow, done = e.cont(), e.cont(cold=True), e.cont()
    b.jnz(b.cmp('cultl', v, 128, ty=Ty.W), fast, slow)
    b.block(fast)
    fast_obj = b.add(OBJ.ascii_strings_addr, b.mul(v, OBJ.ascii_strings_stride, ty=Ty.L))
    fast_sr = b.or_(fast_obj, OBJ.stackref_tag_refcnt)
    fast_blk = check.not_none(b.cur_block).label
    b.jmp(done)
    b.block(slow, cold=True)
    if e.frameless is not None:
        b.jmp(e.leave(state))
        b.block(done)
        return fast_sr

    e.must(b.cmp('cultl', v, 0x110000, ty=Ty.W), state)
    slow_obj = check.not_none(b.call(e.helper('PyUnicode_FromOrdinal'), [(Ty.W, b.copy(v, ty=Ty.W))], ty=Ty.L))
    e.must(b.cmp('cnel', slow_obj, 0, ty=Ty.W), state)
    slow_sr = b.sr_steal(slow_obj)
    slow_blk = check.not_none(b.cur_block).label
    b.jmp(done)
    b.block(done)
    out = b.tmp()
    b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
    return out
