"""Unboxed integer (`IntBinary`) and floating-point (`FloatBinary`) arithmetic lowering helpers."""
from ... import _rt
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import ScalarConst
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import ConstInt
from ..ir.ops import IntBinary
from ..ir.values import Value
from .assets import RuntimeAssets
from .guardsink import GuardDeoptSink
from .lowerrecords import ONE_FLOAT
from .mirstate import MirEmitter


##


_FLOAT = _rt.get_float_layout()


def emit_check_s59(mir: MirEmitter, val: MirValue, miss: str) -> None:
    """Guard that signed 64-bit `val` stays in `[-2**59, 2**59 - 1]` (fits in <= 2 PyLong digits)."""

    within = mir.cont()
    check_v = mir.b.sar(mir.b.shl(val, 4, ty=Ty.L), 4, ty=Ty.L)
    mir.b.jnz(mir.b.cmp('ceql', check_v, val, ty=Ty.W), within, miss)
    mir.b.block(within)


def _int_binary_unchecked(
        mir: MirEmitter,
        kind: str,
        right_arg: Value,
        left: MirValue,
        right: MirValue,
) -> MirValue | None:
    b = mir.b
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
        mir: MirEmitter,
        kind: str,
        right_arg: Value,
        left: MirValue,
        right: MirValue,
        miss: str,
) -> MirValue:
    b = mir.b
    if (
        isinstance(right_arg, ConstInt) and
        right_arg.value > 0 and
        (right_arg.value & (right_arg.value - 1)) == 0
    ):
        if kind == 'floordiv':
            shift = right_arg.value.bit_length() - 1
            return b.sar(left, shift, ty=Ty.L) if shift else left
        return b.and_(left, right_arg.value - 1, ty=Ty.L)

    ok_r = mir.cont()
    b.jnz(b.cmp('csgtl', right, 0, ty=Ty.W), ok_r, miss)
    b.block(ok_r)
    nonneg, neg, done = mir.cont(), mir.cont(cold=True), mir.cont()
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
        mir: MirEmitter,
        assets: RuntimeAssets,
        l_arg: Value,
        r_arg: Value,
        left: MirValue,
        right: MirValue,
        miss: str,
) -> MirValue:
    b = mir.b
    if isinstance(r_arg, ConstInt) and -8 <= r_arg.value <= 8:
        if r_arg.value == 0:
            return MirConst(0)
        if r_arg.value == 1:
            return left
        result = b.mul(left, right, ty=Ty.L)
        emit_check_s59(mir, result, miss)
        return result

    if isinstance(l_arg, ConstInt) and -8 <= l_arg.value <= 8:
        if l_arg.value == 0:
            return MirConst(0)
        if l_arg.value == 1:
            return right
        result = b.mul(left, right, ty=Ty.L)
        emit_check_s59(mir, result, miss)
        return result

    if isinstance(left, MirConst):
        al: MirValue = ScalarConst(left.value ^ (-1 if left.value < 0 else 0))
    else:
        al = b.xor(left, b.sar(left, 63, ty=Ty.L), ty=Ty.L)

    if isinstance(right, MirConst):
        ar: MirValue = ScalarConst(right.value ^ (-1 if right.value < 0 else 0))
    else:
        ar = b.xor(right, b.sar(right, 63, ty=Ty.L), ty=Ty.L)

    if isinstance(al, MirConst) and isinstance(ar, MirConst):
        mag: MirValue = ScalarConst(al.value | ar.value)
    elif isinstance(al, MirConst) and al.value == 0:
        mag = ar
    elif isinstance(ar, MirConst) and ar.value == 0:
        mag = al
    else:
        mag = b.or_(al, ar, ty=Ty.L)

    fast, wide, done = mir.cont(), mir.cont(cold=True), mir.cont()
    b.jnz(b.cmp('cultl', mag, ScalarConst(1 << 29), ty=Ty.W), fast, wide)
    b.block(fast)
    res_f = b.mul(left, right, ty=Ty.L)
    b.jmp(done)
    b.block(wide, cold=True)
    res_w = check.not_none(b.call(assets.helper('ll_mul_s59_checked'), [(Ty.L, left), (Ty.L, right)], ty=Ty.L))
    b.jnz(b.cmp('ceql', b.sar(b.shl(res_w, 4, ty=Ty.L), 4, ty=Ty.L), res_w, ty=Ty.W), done, miss)
    b.block(done)
    out_m = b.tmp()
    b.emit(MirPhi(out_m, Ty.L, ((fast, res_f), (wide, res_w))))
    return out_m


class ArithLowering:
    """Capability-injected lowering collaborator for `IntBinary` and `FloatBinary`."""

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

    def emit_int_binary(self, op: IntBinary) -> MirValue:
        mir = self._mir
        b = mir.b
        left, right = mir.val(op.args[0]), mir.val(op.args[1])
        kind = op.op
        if kind in ('min', 'max'):
            take_r, take_l, done = mir.cont(), mir.cont(), mir.cont()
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
            unchecked = _int_binary_unchecked(mir, kind, op.args[1], left, right)
            if unchecked is not None:
                return unchecked

        miss = self._guards.leave(check.not_none(op.state))

        if kind == 'rshift':
            right_arg = op.args[1]
            if not (isinstance(right_arg, ConstInt) and 0 <= right_arg.value < 64):
                ok = mir.cont()
                b.jnz(b.cmp('cultl', right, 64, ty=Ty.W), ok, miss)
                b.block(ok)
            return b.sar(left, right, ty=Ty.L)

        if kind in ('floordiv', 'mod'):
            return _int_binary_divmod(mir, kind, op.args[1], left, right, miss)

        if kind == 'lshift':
            left_arg, right_arg = op.args[0], op.args[1]
            const_r = isinstance(right_arg, ConstInt) and 0 <= right_arg.value < 59
            if not const_r:
                ok = mir.cont()
                b.jnz(b.cmp('cultl', right, 59, ty=Ty.W), ok, miss)
                b.block(ok)

            if isinstance(left_arg, ConstInt) and left_arg.value == 1:
                # 0 <= right < 59 guarantees 1 <= (1 << right) <= 2**58 < 2**59 with zero overflow check.
                return b.shl(left, right, ty=Ty.L)

            result = b.shl(left, right, ty=Ty.L)
            no_ovf = mir.cont()
            b.jnz(b.cmp('ceql', b.sar(result, right, ty=Ty.L), left, ty=Ty.W), no_ovf, miss)
            b.block(no_ovf)
            emit_check_s59(mir, result, miss)
            return result

        if kind == 'mul':
            return _int_binary_mul(mir, self._assets, op.args[0], op.args[1], left, right, miss)

        make = {'add': b.add, 'sub': b.sub}[kind]
        result = make(left, right, ty=Ty.L)
        # Both operands are in [-2**59, 2**59 - 1], so add/sub cannot overflow i64; check result stays in range.
        emit_check_s59(mir, result, miss)
        return result

    def emit_float_binary(
            self,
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
        falls back to ll_float_pow otherwise. A miss goes to `miss`, nothing taken.
        """

        mir = self._mir
        b = mir.b
        if op in ('add', 'sub', 'mul'):
            return {'add': b.add, 'sub': b.sub, 'mul': b.mul}[op](left, right, ty=Ty.D)

        if op in ('min', 'max'):
            take_r, take_l, done = mir.cont(), mir.cont(), mir.cont()
            b.jnz(b.cmp('cltd' if op == 'min' else 'cgtd', right, left, ty=Ty.W), take_r, take_l)
            b.block(take_r)
            b.jmp(done)
            b.block(take_l)
            b.jmp(done)
            b.block(done)
            out_fmm = b.tmp()
            b.emit(MirPhi(out_fmm, Ty.D, ((take_r, right), (take_l, left))))
            return out_fmm

        ok = mir.cont()
        if op == 'div':
            # nonzero: any bit but the sign set (a 0.0 constant would be a relocation into a data section)
            magnitude = b.and_(b.bits(right), ScalarConst(0x7FFF_FFFF_FFFF_FFFF))
            b.jnz(b.cmp('cnel', magnitude, 0, ty=Ty.W), ok, miss)
            b.block(ok)
            return b.div(left, right, ty=Ty.D)

        check.state(op == 'pow', op)
        if const_right in (0.5, -0.5, -1.5):
            # Strictly positive finite double: bit pattern in [1, 0x7fef_ffff_ffff_ffff].
            bits = b.bits(left)
            b.jnz(b.cmp('cultl', b.sub(bits, 1), ScalarConst(0x7FEF_FFFF_FFFF_FFFF), ty=Ty.W), ok, miss)
            b.block(ok)
            sq = b.sqrtd(left)
            if const_right == 0.5:
                return sq
            one = b.load(id(ONE_FLOAT) + _FLOAT['fval_offset'], ty=Ty.D)
            if const_right == -0.5:
                return b.div(one, sq, ty=Ty.D)
            res = b.div(one, b.mul(left, sq, ty=Ty.D), ty=Ty.D)
            fin = mir.cont()
            b.jnz(b.cmp('cultl', b.bits(res), ScalarConst(0x7FF0_0000_0000_0000), ty=Ty.W), fin, miss)
            b.block(fin)
            return res

        if const_right in (2.0, 3.0):
            res = b.mul(left, left, ty=Ty.D)
            if const_right == 3.0:
                res = b.mul(res, left, ty=Ty.D)
            abs_bits = b.and_(b.bits(res), ScalarConst(0x7FFF_FFFF_FFFF_FFFF))
            b.jnz(b.cmp('cultl', abs_bits, ScalarConst(0x7FF0_0000_0000_0000), ty=Ty.W), ok, miss)
            b.block(ok)
            return res

        if const_right == -1.0:
            mag = b.and_(b.bits(left), ScalarConst(0x7FFF_FFFF_FFFF_FFFF))
            b.jnz(b.cmp('cnel', mag, 0, ty=Ty.W), ok, miss)
            b.block(ok)
            one = b.load(id(ONE_FLOAT) + _FLOAT['fval_offset'], ty=Ty.D)
            res = b.div(one, left, ty=Ty.D)
            fin = mir.cont()
            abs_bits = b.and_(b.bits(res), ScalarConst(0x7FFF_FFFF_FFFF_FFFF))
            b.jnz(b.cmp('cultl', abs_bits, ScalarConst(0x7FF0_0000_0000_0000), ty=Ty.W), fin, miss)
            b.block(fin)
            return res

        res = check.not_none(b.call(self._assets.helper('ll_float_pow'), [(Ty.D, left), (Ty.D, right)], ty=Ty.D))
        b.jnz(b.cmp('cod', res, res, ty=Ty.W), ok, miss)  # (ordered: not NaN)
        b.block(ok)
        return res
