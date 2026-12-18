"""Unboxed integer (`IntBinary`) and floating-point (`FloatBinary`) arithmetic lowering helpers."""
from ... import _rt
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import ConstInt
from ..ir.ops import IntBinary
from ..ir.values import Value
from .rules import Emitter


##


_FLOAT = _rt.get_float_layout()
_ONE_FLOAT = 1.0


def emit_check_s59(e: Emitter, val: MirValue, miss: str) -> None:
    """Guard that signed 64-bit `val` stays in `[-2**59, 2**59 - 1]` (fits in <= 2 PyLong digits)."""

    within = e.cont()
    check_v = e.b.sar(e.b.shl(val, 4, ty=Ty.L), 4, ty=Ty.L)
    e.b.jnz(e.b.cmp('ceql', check_v, val, ty=Ty.W), within, miss)
    e.b.block(within)


def _int_binary_unchecked(
        e: Emitter,
        kind: str,
        right_arg: Value,
        left: MirValue,
        right: MirValue,
) -> MirValue | None:
    b = e.b
    if kind == 'add':
        return b.add(left, right, ty=Ty.L)
    if kind == 'sub':
        return b.sub(left, right, ty=Ty.L)
    if kind == 'mul':
        return b.mul(left, right, ty=Ty.L)
    if kind == 'lshift':
        return b.shl(left, right, ty=Ty.L)
    if kind == 'rshift':
        return b.sar(left, right, ty=Ty.L)
    if kind == 'floordiv':
        if (
            isinstance(right_arg, ConstInt) and
            right_arg.value > 0 and
            (right_arg.value & (right_arg.value - 1)) == 0
        ):
            shift = right_arg.value.bit_length() - 1
            return b.sar(left, shift, ty=Ty.L) if shift else left
        return b.div(left, right, ty=Ty.L)
    if kind == 'mod':
        if (
            isinstance(right_arg, ConstInt) and
            right_arg.value > 0 and
            (right_arg.value & (right_arg.value - 1)) == 0
        ):
            return b.and_(left, right_arg.value - 1, ty=Ty.L)
        return b.rem(left, right, ty=Ty.L)
    return None


def _int_binary_divmod(
        e: Emitter,
        kind: str,
        right_arg: Value,
        left: MirValue,
        right: MirValue,
        miss: str,
) -> MirValue:
    b = e.b
    if (
        isinstance(right_arg, ConstInt) and
        right_arg.value > 0 and
        (right_arg.value & (right_arg.value - 1)) == 0
    ):
        if kind == 'floordiv':
            shift = right_arg.value.bit_length() - 1
            return b.sar(left, shift, ty=Ty.L) if shift else left
        return b.and_(left, right_arg.value - 1, ty=Ty.L)

    ok_r = e.cont()
    b.jnz(b.cmp('csgtl', right, 0, ty=Ty.W), ok_r, miss)
    b.block(ok_r)
    nonneg, neg, done = e.cont(), e.cont(cold=True), e.cont()
    b.jnz(b.cmp('csgel', left, 0, ty=Ty.W), nonneg, neg)
    b.block(nonneg)
    res_p = b.div(left, right, ty=Ty.L) if kind == 'floordiv' else b.rem(left, right, ty=Ty.L)
    b.jmp(done)
    b.block(neg, cold=True)
    q_neg = b.sub(b.div(b.add(left, 1, ty=Ty.L), right, ty=Ty.L), 1, ty=Ty.L)
    res_n = q_neg if kind == 'floordiv' else b.sub(left, b.mul(q_neg, right, ty=Ty.L), ty=Ty.L)
    b.jmp(done)
    b.block(done)
    out_dm = b.tmp()
    b.emit(MirPhi(out_dm, Ty.L, ((nonneg, res_p), (neg, res_n))))
    return out_dm


def _int_binary_mul(
        e: Emitter,
        l_arg: Value,
        r_arg: Value,
        left: MirValue,
        right: MirValue,
        miss: str,
) -> MirValue:
    b = e.b
    if isinstance(r_arg, ConstInt) and -8 <= r_arg.value <= 8:
        if r_arg.value == 0:
            return MirConst(0)
        if r_arg.value == 1:
            return left
        result = b.mul(left, right, ty=Ty.L)
        emit_check_s59(e, result, miss)
        return result

    if isinstance(l_arg, ConstInt) and -8 <= l_arg.value <= 8:
        if l_arg.value == 0:
            return MirConst(0)
        if l_arg.value == 1:
            return right
        result = b.mul(left, right, ty=Ty.L)
        emit_check_s59(e, result, miss)
        return result

    if isinstance(left, MirConst):
        al: MirValue = MirConst(left.value ^ (-1 if left.value < 0 else 0))
    else:
        al = b.xor(left, b.sar(left, 63, ty=Ty.L), ty=Ty.L)

    if isinstance(right, MirConst):
        ar: MirValue = MirConst(right.value ^ (-1 if right.value < 0 else 0))
    else:
        ar = b.xor(right, b.sar(right, 63, ty=Ty.L), ty=Ty.L)

    if isinstance(al, MirConst) and isinstance(ar, MirConst):
        mag: MirValue = MirConst(al.value | ar.value)
    elif isinstance(al, MirConst) and al.value == 0:
        mag = ar
    elif isinstance(ar, MirConst) and ar.value == 0:
        mag = al
    else:
        mag = b.or_(al, ar, ty=Ty.L)

    fast, wide, done = e.cont(), e.cont(cold=True), e.cont()
    b.jnz(b.cmp('cultl', mag, 1 << 29, ty=Ty.W), fast, wide)
    b.block(fast)
    res_f = b.mul(left, right, ty=Ty.L)
    b.jmp(done)
    b.block(wide, cold=True)
    res_w = check.not_none(b.call(e.helper('ll_mul_s59_checked'), [(Ty.L, left), (Ty.L, right)], ty=Ty.L))
    b.jnz(b.cmp('ceql', b.sar(b.shl(res_w, 4, ty=Ty.L), 4, ty=Ty.L), res_w, ty=Ty.W), done, miss)
    b.block(done)
    out_m = b.tmp()
    b.emit(MirPhi(out_m, Ty.L, ((fast, res_f), (wide, res_w))))
    return out_m


def emit_int_binary(e: Emitter, op: IntBinary) -> MirValue:
    b = e.b
    left, right = e.val(op.args[0]), e.val(op.args[1])
    kind = op.op
    if kind in ('min', 'max'):
        take_r, take_l, done = e.cont(), e.cont(), e.cont()
        b.jnz(b.cmp('csltl' if kind == 'min' else 'csgtl', right, left, ty=Ty.W), take_r, take_l)
        b.block(take_r)
        b.jmp(done)
        b.block(take_l)
        b.jmp(done)
        b.block(done)
        out_mm = b.tmp()
        b.emit(MirPhi(out_mm, Ty.L, ((take_r, right), (take_l, left))))
        return out_mm

    if kind in ('and', 'or', 'xor'):
        # Both operands are in [-2**59, 2**59 - 1] (bits 63..59 all equal sign bit), so bitwise ops stay in range.
        make = {'and': b.and_, 'or': b.or_, 'xor': b.xor}[kind]
        return make(left, right, ty=Ty.L)

    if not op.checked:
        unchecked = _int_binary_unchecked(e, kind, op.args[1], left, right)
        if unchecked is not None:
            return unchecked

    miss = e.leave(check.not_none(op.state))

    if kind == 'rshift':
        right_arg = op.args[1]
        if not (isinstance(right_arg, ConstInt) and 0 <= right_arg.value < 64):
            ok = e.cont()
            b.jnz(b.cmp('cultl', right, 64, ty=Ty.W), ok, miss)
            b.block(ok)
        return b.sar(left, right, ty=Ty.L)

    if kind in ('floordiv', 'mod'):
        return _int_binary_divmod(e, kind, op.args[1], left, right, miss)

    if kind == 'lshift':
        left_arg, right_arg = op.args[0], op.args[1]
        const_r = isinstance(right_arg, ConstInt) and 0 <= right_arg.value < 59
        if not const_r:
            ok = e.cont()
            b.jnz(b.cmp('cultl', right, 59, ty=Ty.W), ok, miss)
            b.block(ok)

        if isinstance(left_arg, ConstInt) and left_arg.value == 1:
            # 0 <= right < 59 guarantees 1 <= (1 << right) <= 2**58 < 2**59 with zero overflow check.
            return b.shl(left, right, ty=Ty.L)

        result = b.shl(left, right, ty=Ty.L)
        no_ovf = e.cont()
        b.jnz(b.cmp('ceql', b.sar(result, right, ty=Ty.L), left, ty=Ty.W), no_ovf, miss)
        b.block(no_ovf)
        emit_check_s59(e, result, miss)
        return result

    if kind == 'mul':
        return _int_binary_mul(e, op.args[0], op.args[1], left, right, miss)

    make = {'add': b.add, 'sub': b.sub}[kind]
    result = make(left, right, ty=Ty.L)
    # Both operands are in [-2**59, 2**59 - 1], so add/sub cannot overflow i64; check result stays in range.
    emit_check_s59(e, result, miss)
    return result


def emit_float_binary(
        e: Emitter,
        op: str,
        left: MirValue,
        right: MirValue,
        miss: str,
        *,
        const_right: float | None = None,
) -> MirValue:
    """
    One float operation on two doubles, exactly as float's own slot computes it (docs/48). Division misses on
    a zero divisor (+0.0 or -0.0, as float_div tests it) so that the interpreter raises; power fast-paths
    common constant exponents (0.5, -0.5, -1.5, 2.0, -1.0, 3.0) with inline hardware sqrtd/mul/div and
    falls back to paal_float_pow otherwise. A miss goes to `miss`, nothing taken.
    """

    b = e.b
    if op in ('add', 'sub', 'mul'):
        return {'add': b.add, 'sub': b.sub, 'mul': b.mul}[op](left, right, ty=Ty.D)

    if op in ('min', 'max'):
        take_r, take_l, done = e.cont(), e.cont(), e.cont()
        b.jnz(b.cmp('cltd' if op == 'min' else 'cgtd', right, left, ty=Ty.W), take_r, take_l)
        b.block(take_r)
        b.jmp(done)
        b.block(take_l)
        b.jmp(done)
        b.block(done)
        out_fmm = b.tmp()
        b.emit(MirPhi(out_fmm, Ty.D, ((take_r, right), (take_l, left))))
        return out_fmm

    ok = e.cont()
    if op == 'div':
        # nonzero: any bit but the sign set (a 0.0 constant would be a relocation into a data section)
        magnitude = b.and_(b.bits(right), 0x7FFF_FFFF_FFFF_FFFF)
        b.jnz(b.cmp('cnel', magnitude, 0, ty=Ty.W), ok, miss)
        b.block(ok)
        return b.div(left, right, ty=Ty.D)

    check.state(op == 'pow', op)
    if const_right in (0.5, -0.5, -1.5):
        # Strictly positive finite double: bit pattern in [1, 0x7fef_ffff_ffff_ffff].
        bits = b.bits(left)
        b.jnz(b.cmp('cultl', b.sub(bits, 1), 0x7FEF_FFFF_FFFF_FFFF, ty=Ty.W), ok, miss)
        b.block(ok)
        sq = b.sqrtd(left)
        if const_right == 0.5:
            return sq
        one = b.load(id(_ONE_FLOAT) + _FLOAT['fval_offset'], ty=Ty.D)
        if const_right == -0.5:
            return b.div(one, sq, ty=Ty.D)
        res = b.div(one, b.mul(left, sq, ty=Ty.D), ty=Ty.D)
        fin = e.cont()
        b.jnz(b.cmp('cultl', b.bits(res), 0x7FF0_0000_0000_0000, ty=Ty.W), fin, miss)
        b.block(fin)
        return res

    if const_right in (2.0, 3.0):
        res = b.mul(left, left, ty=Ty.D)
        if const_right == 3.0:
            res = b.mul(res, left, ty=Ty.D)
        abs_bits = b.and_(b.bits(res), 0x7FFF_FFFF_FFFF_FFFF)
        b.jnz(b.cmp('cultl', abs_bits, 0x7FF0_0000_0000_0000, ty=Ty.W), ok, miss)
        b.block(ok)
        return res

    if const_right == -1.0:
        mag = b.and_(b.bits(left), 0x7FFF_FFFF_FFFF_FFFF)
        b.jnz(b.cmp('cnel', mag, 0, ty=Ty.W), ok, miss)
        b.block(ok)
        one = b.load(id(_ONE_FLOAT) + _FLOAT['fval_offset'], ty=Ty.D)
        res = b.div(one, left, ty=Ty.D)
        fin = e.cont()
        abs_bits = b.and_(b.bits(res), 0x7FFF_FFFF_FFFF_FFFF)
        b.jnz(b.cmp('cultl', abs_bits, 0x7FF0_0000_0000_0000, ty=Ty.W), fin, miss)
        b.block(fin)
        return res

    res = check.not_none(b.call(e.helper('paal_float_pow'), [(Ty.D, left), (Ty.D, right)], ty=Ty.D))
    b.jnz(b.cmp('cod', res, res, ty=Ty.W), ok, miss)  # (ordered: not NaN)
    b.block(ok)
    return res
