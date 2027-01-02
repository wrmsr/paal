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
from ..ir.ops import IntWideChain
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

        if op.u32_wrap:
            l32: MirValue = MirConst(left.value & 0xFFFFFFFF) if isinstance(left, MirConst) else left
            r32: MirValue = MirConst(right.value & 0xFFFFFFFF) if isinstance(right, MirConst) else right
            if kind == 'lshift':
                return b.extuw(b.shl(l32, r32, ty=Ty.W))
            make32 = {
                'add': b.add,
                'sub': b.sub,
                'mul': b.mul,
                'and': b.and_,
                'or': b.or_,
                'xor': b.xor,
            }[kind]
            return b.extuw(make32(l32, r32, ty=Ty.W))

        if kind in ('and', 'or', 'xor'):
            # Both operands are in [-2**59, 2**59 - 1] (bits 63..59 all equal sign bit), so bitwise ops stay in range.
            make = {'and': b.and_, 'or': b.or_, 'xor': b.xor}[kind]
            return make(left, right, ty=Ty.L)

        if not op.checked:
            if kind == 'rshift' and op.u32_shift:
                return b.extuw(b.shr(left, right, ty=Ty.W))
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

    def emit_int_wide_chain(self, op: IntWideChain) -> MirValue:
        """
        Lower `IntWideChain`:
        - `mode == 'wrap_u64'`: exact inline 64-bit wrapping ops ending in non-negative `& mask`.
        - `mode == 'wide_i128'`: hot single-word `s59` path with out-of-line 2-word `i128` cold path (or direct
          2-word `i128` when `always_wide=True` or a constant operand exceeds `s59`).
        """

        mir = self._mir
        b = mir.b
        steps = op.steps
        miss = self._guards.leave(check.not_none(op.state)) if op.can_leave else ''

        def step_val(idx: int, cval: int | None) -> MirValue:
            if idx >= 0:
                return mir.val(op.args[idx])
            return ScalarConst(check.not_none(cval))

        if op.mode == 'wrap_u64':
            if op.can_leave:
                for s_op, s_idx, _rev, _cval in steps:
                    if s_op == 'lshift' and s_idx >= 0:
                        ok_s = mir.cont()
                        b.jnz(b.cmp('cultl', mir.val(op.args[s_idx]), 64, ty=Ty.W), ok_s, miss)
                        b.block(ok_s)
                last_idx = steps[-1][1]
                if last_idx >= 0:
                    ok_m = mir.cont()
                    b.jnz(b.cmp('csgel', mir.val(op.args[last_idx]), 0, ty=Ty.W), ok_m, miss)
                    b.block(ok_m)

            # Narrow to 32-bit `Ty.W` ops when the final reducer is a constant mask `<= 0xFFFFFFFF` and every
            # `lshift` step has a constant shift count `< 32`: exact mod `2**32`, eliminates redundant `& 0xFFFFFFFF`
            # (zero-cost `extuw` on amd64), and exposes 32-bit `(x >> (32-k)) | (x << k)` rotates to QBE's GVN.
            last_op, last_idx, _last_rev, last_c = steps[-1]
            use_u32 = (
                last_op == 'and' and
                last_idx < 0 and
                last_c is not None and
                0 <= last_c <= 0xFFFFFFFF and
                all(
                    s_op != 'lshift' or (s_idx < 0 and s_c is not None and 0 <= s_c < 32)
                    for s_op, s_idx, _s_rev, s_c in steps[:-1]
                )
            )
            if use_u32:
                cur = mir.val(op.args[0])
                for s_op, s_idx, rev, cval in steps[:-1]:
                    rhs = step_val(s_idx, cval)
                    if s_op == 'add':
                        cur = b.add(cur, rhs, ty=Ty.W)
                    elif s_op == 'sub':
                        cur = b.sub(rhs, cur, ty=Ty.W) if rev else b.sub(cur, rhs, ty=Ty.W)
                    elif s_op == 'mul':
                        cur = b.mul(cur, rhs, ty=Ty.W)
                    elif s_op == 'lshift':
                        cur = b.shl(cur, rhs, ty=Ty.W)
                    elif s_op == 'and':
                        cur = b.and_(cur, rhs, ty=Ty.W)
                    elif s_op == 'or':
                        cur = b.or_(cur, rhs, ty=Ty.W)
                    elif s_op == 'xor':
                        cur = b.xor(cur, rhs, ty=Ty.W)
                    else:
                        raise ValueError(f'unexpected wrap_u64 step op {s_op!r}')
                if last_c != 0xFFFFFFFF:
                    cur = b.and_(cur, ScalarConst(check.not_none(last_c)), ty=Ty.W)
                return b.extuw(cur)

            cur = mir.val(op.args[0])
            for s_op, s_idx, rev, cval in steps:
                rhs = step_val(s_idx, cval)
                if s_op == 'add':
                    cur = b.add(cur, rhs, ty=Ty.L)
                elif s_op == 'sub':
                    cur = b.sub(rhs, cur, ty=Ty.L) if rev else b.sub(cur, rhs, ty=Ty.L)
                elif s_op == 'mul':
                    cur = b.mul(cur, rhs, ty=Ty.L)
                elif s_op == 'lshift':
                    cur = b.shl(cur, rhs, ty=Ty.L)
                elif s_op == 'and':
                    cur = b.and_(cur, rhs, ty=Ty.L)
                elif s_op == 'or':
                    cur = b.or_(cur, rhs, ty=Ty.L)
                elif s_op == 'xor':
                    cur = b.xor(cur, rhs, ty=Ty.L)
                else:
                    raise ValueError(f'unexpected wrap_u64 step op {s_op!r}')
            return cur

        if op.mode == 'exact_i64':
            cur = mir.val(op.args[0])
            for s_op, s_idx, rev, cval in steps:
                rhs = step_val(s_idx, cval)
                if s_op == 'lshift':
                    if s_idx >= 0:
                        ok_s = mir.cont()
                        b.jnz(b.cmp('cultl', rhs, 64, ty=Ty.W), ok_s, miss)
                        b.block(ok_s)
                    shifted = b.shl(cur, rhs, ty=Ty.L)
                    ok_ovf = mir.cont()
                    b.jnz(b.cmp('ceql', b.sar(shifted, rhs, ty=Ty.L), cur, ty=Ty.W), ok_ovf, miss)
                    b.block(ok_ovf)
                    cur = shifted
                elif s_op == 'rshift':
                    if s_idx >= 0:
                        ok_s = mir.cont()
                        b.jnz(b.cmp('cultl', rhs, 64, ty=Ty.W), ok_s, miss)
                        b.block(ok_s)
                    cur = b.sar(cur, rhs, ty=Ty.L)
                elif s_op == 'and':
                    cur = b.and_(cur, rhs, ty=Ty.L)
                elif s_op == 'or':
                    cur = b.or_(cur, rhs, ty=Ty.L)
                elif s_op == 'xor':
                    cur = b.xor(cur, rhs, ty=Ty.L)
                elif s_op == 'add':
                    res_a = b.add(cur, rhs, ty=Ty.L)
                    ovf_a = b.and_(b.xor(res_a, cur, ty=Ty.L), b.xor(res_a, rhs, ty=Ty.L), ty=Ty.L)
                    ok_a = mir.cont()
                    b.jnz(b.cmp('csgel', ovf_a, 0, ty=Ty.W), ok_a, miss)
                    b.block(ok_a)
                    cur = res_a
                elif s_op == 'sub':
                    lhs_s, rhs_s = (rhs, cur) if rev else (cur, rhs)
                    res_s = b.sub(lhs_s, rhs_s, ty=Ty.L)
                    ovf_s = b.and_(b.xor(lhs_s, rhs_s, ty=Ty.L), b.xor(lhs_s, res_s, ty=Ty.L), ty=Ty.L)
                    ok_s2 = mir.cont()
                    b.jnz(b.cmp('csgel', ovf_s, 0, ty=Ty.W), ok_s2, miss)
                    b.block(ok_s2)
                    cur = res_s
                elif s_op == 'mul':
                    if s_idx < 0 and cval is not None:
                        if cval == 0:
                            cur = MirConst(0)
                        elif cval == 1:
                            pass
                        elif cval == -1:
                            ok_neg = mir.cont()
                            b.jnz(b.cmp('cnel', cur, ScalarConst(-(1 << 63)), ty=Ty.W), ok_neg, miss)
                            b.block(ok_neg)
                            cur = b.sub(0, cur, ty=Ty.L)
                        else:
                            if cval > 0:
                                lo_m = -((1 << 63) // cval)
                                hi_m = ((1 << 63) - 1) // cval
                            else:
                                ac_m = -cval
                                lo_m = -(((1 << 63) - 1) // ac_m)
                                hi_m = (1 << 63) // ac_m
                            span_m = hi_m - lo_m + 1
                            ok_cm = mir.cont()
                            b.jnz(
                                b.cmp('cultl', b.sub(cur, ScalarConst(lo_m), ty=Ty.L), ScalarConst(span_m), ty=Ty.W),
                                ok_cm,
                                miss,
                            )
                            b.block(ok_cm)
                            cur = b.mul(cur, rhs, ty=Ty.L)
                    else:
                        al = b.xor(cur, b.sar(cur, 63, ty=Ty.L), ty=Ty.L)
                        ar = b.xor(rhs, b.sar(rhs, 63, ty=Ty.L), ty=Ty.L)
                        mag = b.or_(al, ar, ty=Ty.L)
                        slow_m, ok_m = mir.cont(cold=True), mir.cont()
                        b.jnz(b.cmp('cultl', mag, ScalarConst(1 << 31), ty=Ty.W), ok_m, slow_m)
                        b.block(slow_m, cold=True)
                        ovf_m = check.not_none(b.call(
                            self._assets.helper('ll_mul_i64_ovf'),
                            [(Ty.L, cur), (Ty.L, rhs)],
                            ty=Ty.W,
                        ))
                        b.jnz(ovf_m, miss, ok_m)
                        b.block(ok_m)
                        cur = b.mul(cur, rhs, ty=Ty.L)
                else:
                    raise ValueError(f'unexpected exact_i64 step op {s_op!r}')
            return cur

        # `mode == 'wide_i128'`: validate all preconditions before entering fast/wide paths.
        if op.can_leave:
            for s_op, s_idx, _rev, _cval in steps:
                if s_op in ('lshift', 'rshift') and s_idx >= 0:
                    ok_s = mir.cont()
                    b.jnz(b.cmp('cultl', mir.val(op.args[s_idx]), 64, ty=Ty.W), ok_s, miss)
                    b.block(ok_s)
            last_op, last_idx, _, _ = steps[-1]
            if last_op == 'mod' and last_idx >= 0:
                ok_d = mir.cont()
                b.jnz(b.cmp('cnel', mir.val(op.args[last_idx]), 0, ty=Ty.W), ok_d, miss)
                b.block(ok_d)
            elif last_op == 'and' and last_idx >= 0:
                ok_m = mir.cont()
                b.jnz(b.cmp('csgel', mir.val(op.args[last_idx]), 0, ty=Ty.W), ok_m, miss)
                b.block(ok_m)

        # Constants outside `[-2**59, 2**59 - 1]` (or mul constants with `|c| >= 2**29`) skip the doomed fast check.
        eff_always_wide = op.always_wide or any(
            s_idx < 0 and s_c is not None and not (-(1 << 59) <= s_c < (1 << 59))
            for _s_op, s_idx, _rev, s_c in steps
        )
        if not eff_always_wide and steps[0][0] == 'mul' and steps[0][1] < 0:
            c0 = check.not_none(steps[0][3])
            if abs(c0) >= (1 << 29):
                eff_always_wide = True

        # Fast specialized 2-step / 3-step shapes (zero stack scratch allocs!).
        a0 = mir.val(op.args[0])
        if (
            len(steps) == 2 and
            steps[0][0] == 'mul' and
            steps[1][0] == 'mod' and
            not steps[1][2]
        ):
            b_val = step_val(steps[0][1], steps[0][3])
            b_const = steps[0][3] if steps[0][1] < 0 else None
            m_val = step_val(steps[1][1], steps[1][3])
            m_const = steps[1][3] if steps[1][1] < 0 else None
            return self._emit_wide_mul_mod(a0, b_val, b_const, m_val, m_const, eff_always_wide)

        if (
            len(steps) == 3 and
            steps[0][0] == 'mul' and
            steps[1][0] in ('add', 'sub') and
            not steps[1][2] and
            steps[2][0] == 'mod' and
            not steps[2][2]
        ):
            b_val = step_val(steps[0][1], steps[0][3])
            c_idx, c_raw = steps[1][1], steps[1][3]
            if steps[1][0] == 'add':
                c_val = step_val(c_idx, c_raw)
                sub_ok = True
            elif c_idx >= 0:
                c_val = b.sub(0, mir.val(op.args[c_idx]), ty=Ty.L)
                sub_ok = True
            elif c_raw is not None and c_raw != -(1 << 63):
                c_val = ScalarConst(-c_raw)
                sub_ok = True
            else:
                c_val = ScalarConst(0)
                sub_ok = False
            if sub_ok:
                m_val = step_val(steps[2][1], steps[2][3])
                m_const = steps[2][3] if steps[2][1] < 0 else None
                return self._emit_wide_mul_add_mod(
                    a0,
                    b_val,
                    steps[0][3] if steps[0][1] < 0 else None,
                    c_val,
                    m_val,
                    m_const,
                    eff_always_wide,
                )

        if (
            len(steps) == 2 and
            steps[0][0] == 'mul' and
            steps[1][0] == 'rshift' and
            not steps[1][2]
        ):
            b_val = step_val(steps[0][1], steps[0][3])
            k_val = step_val(steps[1][1], steps[1][3])
            return self._emit_wide_mul_rshift(
                a0,
                b_val,
                steps[0][3] if steps[0][1] < 0 else None,
                k_val,
                eff_always_wide,
                miss,
            )

        return self._emit_wide_i128_general(op, eff_always_wide, miss)

    def _emit_s59_mod_pos(self, val: MirValue, m_val: MirValue, m_const: int | None) -> tuple[str, MirValue]:
        """Emit exact Python `val % m` assuming `val` in `s59` and `m > 0`; returns `(end_block_label, res)`."""

        mir = self._mir
        b = mir.b
        if m_const is not None and m_const > 0 and (m_const & (m_const - 1)) == 0:
            return check.not_none(mir.b.cur_block).label, b.and_(val, ScalarConst(m_const - 1), ty=Ty.L)

        nonneg, neg, done = mir.cont(), mir.cont(cold=True), mir.cont()
        b.jnz(b.cmp('csgel', val, 0, ty=Ty.W), nonneg, neg)
        b.block(nonneg)
        res_p = b.rem(val, m_val, ty=Ty.L)
        b.jmp(done)
        b.block(neg, cold=True)
        r0 = b.rem(val, m_val, ty=Ty.L)
        res_n = b.add(r0, b.mul(b.cmp('cnel', r0, 0, ty=Ty.L), m_val, ty=Ty.L), ty=Ty.L)
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((nonneg, res_p), (neg, res_n))))
        return done, out

    def _emit_mul_small_test(self, a: MirValue, b_val: MirValue, b_const: int | None) -> MirValue:
        b = self._mir.b
        al = b.xor(a, b.sar(a, 63, ty=Ty.L), ty=Ty.L)
        if b_const is not None:
            ar_v = b_const ^ (-1 if b_const < 0 else 0)
            mag: MirValue = al if ar_v == 0 else b.or_(al, ScalarConst(ar_v), ty=Ty.L)
        else:
            ar = b.xor(b_val, b.sar(b_val, 63, ty=Ty.L), ty=Ty.L)
            mag = b.or_(al, ar, ty=Ty.L)
        return b.cmp('cultl', mag, ScalarConst(1 << 29), ty=Ty.W)

    def _emit_wide_mul_mod(
            self,
            a: MirValue,
            b_val: MirValue,
            b_const: int | None,
            m_val: MirValue,
            m_const: int | None,
            always_wide: bool,
    ) -> MirValue:
        mir = self._mir
        b = mir.b
        helper = self._assets.helper('ll_wide_mul_mod')
        if always_wide or (m_const is not None and m_const < 0):
            return check.not_none(b.call(helper, [(Ty.L, a), (Ty.L, b_val), (Ty.L, m_val)], ty=Ty.L))

        fast_chk, fast, wide, done = mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont()
        b.jnz(self._emit_mul_small_test(a, b_val, b_const), fast_chk, wide)
        b.block(fast_chk)
        if m_const is not None and m_const > 0:
            b.jmp(fast)
        else:
            b.jnz(b.cmp('csgtl', m_val, 0, ty=Ty.W), fast, wide)
        b.block(fast)
        prod = b.mul(a, b_val, ty=Ty.L)
        fast_end, res_f = self._emit_s59_mod_pos(prod, m_val, m_const)
        b.jmp(done)
        b.block(wide, cold=True)
        res_w = check.not_none(b.call(helper, [(Ty.L, a), (Ty.L, b_val), (Ty.L, m_val)], ty=Ty.L))
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_end, res_f), (wide, res_w))))
        return out

    def _emit_wide_mul_add_mod(
            self,
            a: MirValue,
            b_val: MirValue,
            b_const: int | None,
            c_val: MirValue,
            m_val: MirValue,
            m_const: int | None,
            always_wide: bool,
    ) -> MirValue:
        mir = self._mir
        b = mir.b
        helper = self._assets.helper('ll_wide_mul_add_mod')
        if always_wide or (m_const is not None and m_const < 0):
            return check.not_none(b.call(helper, [(Ty.L, a), (Ty.L, b_val), (Ty.L, c_val), (Ty.L, m_val)], ty=Ty.L))

        fast_chk, fast_add, fast_mod, wide, done = (
            mir.cont(),
            mir.cont(),
            mir.cont(),
            mir.cont(cold=True),
            mir.cont(),
        )
        b.jnz(self._emit_mul_small_test(a, b_val, b_const), fast_chk, wide)
        b.block(fast_chk)
        if m_const is not None and m_const > 0:
            b.jmp(fast_add)
        else:
            b.jnz(b.cmp('csgtl', m_val, 0, ty=Ty.W), fast_add, wide)
        b.block(fast_add)
        sum_v = b.add(b.mul(a, b_val, ty=Ty.L), c_val, ty=Ty.L)
        b.jnz(b.cmp('ceql', b.sar(b.shl(sum_v, 4, ty=Ty.L), 4, ty=Ty.L), sum_v, ty=Ty.W), fast_mod, wide)
        b.block(fast_mod)
        fast_end, res_f = self._emit_s59_mod_pos(sum_v, m_val, m_const)
        b.jmp(done)
        b.block(wide, cold=True)
        res_w = check.not_none(b.call(helper, [(Ty.L, a), (Ty.L, b_val), (Ty.L, c_val), (Ty.L, m_val)], ty=Ty.L))
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_end, res_f), (wide, res_w))))
        return out

    def _emit_wide_mul_rshift(
            self,
            a: MirValue,
            b_val: MirValue,
            b_const: int | None,
            k_val: MirValue,
            always_wide: bool,
            miss: str,
    ) -> MirValue:
        mir = self._mir
        b = mir.b
        helper = self._assets.helper('ll_wide_mul_rshift_s59')
        int64_min = ScalarConst(-(1 << 63))
        if always_wide:
            res_w = check.not_none(b.call(helper, [(Ty.L, a), (Ty.L, b_val), (Ty.L, k_val)], ty=Ty.L))
            ok = mir.cont()
            b.jnz(b.cmp('cnel', res_w, int64_min, ty=Ty.W), ok, miss)
            b.block(ok)
            return res_w

        fast, wide, done = mir.cont(), mir.cont(cold=True), mir.cont()
        b.jnz(self._emit_mul_small_test(a, b_val, b_const), fast, wide)
        b.block(fast)
        res_f = b.sar(b.mul(a, b_val, ty=Ty.L), k_val, ty=Ty.L)
        b.jmp(done)
        b.block(wide, cold=True)
        res_w = check.not_none(b.call(helper, [(Ty.L, a), (Ty.L, b_val), (Ty.L, k_val)], ty=Ty.L))
        b.jnz(b.cmp('cnel', res_w, int64_min, ty=Ty.W), done, miss)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast, res_f), (wide, res_w))))
        return out

    def _emit_wide_i128_body(self, op: IntWideChain, miss: str) -> MirValue:
        """Emit 2-word signed `(lo: u64, hi: i64)` execution for all steps of `op`."""

        mir = self._mir
        b = mir.b
        steps = op.steps

        def step_val(idx: int, cval: int | None) -> MirValue:
            if idx >= 0:
                return mir.val(op.args[idx])
            return ScalarConst(check.not_none(cval))

        a0 = mir.val(op.args[0])
        s0_op, s0_idx, s0_rev, s0_c = steps[0]
        r0 = step_val(s0_idx, s0_c)

        # Initialize 128-bit accumulator `(lo, hi)`.
        if s0_op == 'mul':
            buf = mir.scratch
            b.call(self._assets.helper('ll_wide_mul_into'), [(Ty.L, buf), (Ty.L, a0), (Ty.L, r0)], ty=Ty.W)
            lo: MirValue = b.load(buf, ty=Ty.L)
            hi: MirValue = b.load(b.add(buf, 8), ty=Ty.L)
        elif s0_op == 'add':
            lo = b.add(a0, r0, ty=Ty.L)
            carry = b.cmp('cultl', lo, a0, ty=Ty.L)
            hi = b.add(b.add(b.sar(a0, 63, ty=Ty.L), b.sar(r0, 63, ty=Ty.L), ty=Ty.L), carry, ty=Ty.L)
        elif s0_op == 'sub':
            lhs_s, rhs_s = (r0, a0) if s0_rev else (a0, r0)
            lo = b.sub(lhs_s, rhs_s, ty=Ty.L)
            borrow = b.cmp('cultl', lhs_s, rhs_s, ty=Ty.L)
            hi = b.sub(b.sub(b.sar(lhs_s, 63, ty=Ty.L), b.sar(rhs_s, 63, ty=Ty.L), ty=Ty.L), borrow, ty=Ty.L)
        elif s0_op == 'lshift':
            hi0 = b.sar(a0, 63, ty=Ty.L)
            lo = b.shl(a0, r0, ty=Ty.L)
            inv_k = b.sub(ScalarConst(63), r0, ty=Ty.L)
            hi = b.or_(b.shl(hi0, r0, ty=Ty.L), b.shr(b.shr(a0, 1, ty=Ty.L), inv_k, ty=Ty.L), ty=Ty.L)
        else:
            raise ValueError(f'unexpected wide_i128 start op {s0_op!r}')

        for s_op, s_idx, rev, cval in steps[1:-1]:
            rhs = step_val(s_idx, cval)
            if s_op == 'add':
                lo2 = b.add(lo, rhs, ty=Ty.L)
                c_bit = b.cmp('cultl', lo2, lo, ty=Ty.L)
                hi = b.add(b.add(hi, b.sar(rhs, 63, ty=Ty.L), ty=Ty.L), c_bit, ty=Ty.L)
                lo = lo2
            elif s_op == 'sub':
                if rev:
                    lo2 = b.sub(rhs, lo, ty=Ty.L)
                    bw = b.cmp('cultl', rhs, lo, ty=Ty.L)
                    hi = b.sub(b.sub(b.sar(rhs, 63, ty=Ty.L), hi, ty=Ty.L), bw, ty=Ty.L)
                else:
                    lo2 = b.sub(lo, rhs, ty=Ty.L)
                    bw = b.cmp('cultl', lo, rhs, ty=Ty.L)
                    hi = b.sub(b.sub(hi, b.sar(rhs, 63, ty=Ty.L), ty=Ty.L), bw, ty=Ty.L)
                lo = lo2
            elif s_op == 'or':
                lo = b.or_(lo, rhs, ty=Ty.L)
                hi = b.or_(hi, b.sar(rhs, 63, ty=Ty.L), ty=Ty.L)
            elif s_op == 'xor':
                lo = b.xor(lo, rhs, ty=Ty.L)
                hi = b.xor(hi, b.sar(rhs, 63, ty=Ty.L), ty=Ty.L)
            elif s_op == 'rshift':
                inv_k = b.sub(ScalarConst(63), rhs, ty=Ty.L)
                lo = b.or_(b.shr(lo, rhs, ty=Ty.L), b.shl(b.shl(hi, 1, ty=Ty.L), inv_k, ty=Ty.L), ty=Ty.L)
                hi = b.sar(hi, rhs, ty=Ty.L)
            else:
                raise ValueError(f'unexpected wide_i128 mid op {s_op!r}')

        last_op, last_idx, _last_rev, last_c = steps[-1]
        last_rhs = step_val(last_idx, last_c)
        if last_op == 'and':
            return b.and_(lo, last_rhs, ty=Ty.L)
        if last_op == 'mod':
            buf = mir.scratch
            b.store(lo, buf, ty=Ty.L)
            b.store(hi, b.add(buf, 8), ty=Ty.L)
            return check.not_none(
                b.call(self._assets.helper('ll_wide_mod_from'), [(Ty.L, buf), (Ty.L, last_rhs)], ty=Ty.L),
            )
        if last_op == 'rshift':
            inv_k = b.sub(ScalarConst(63), last_rhs, ty=Ty.L)
            lo_r = b.or_(b.shr(lo, last_rhs, ty=Ty.L), b.shl(b.shl(hi, 1, ty=Ty.L), inv_k, ty=Ty.L), ty=Ty.L)
            hi_r = b.sar(hi, last_rhs, ty=Ty.L)
            ok_i64 = mir.cont()
            b.jnz(b.cmp('ceql', hi_r, b.sar(lo_r, 63, ty=Ty.L), ty=Ty.W), ok_i64, miss)
            b.block(ok_i64)
            emit_check_s59(mir, lo_r, miss)
            return lo_r
        raise ValueError(f'unexpected wide_i128 end op {last_op!r}')

    def _emit_wide_i128_general(self, op: IntWideChain, always_wide: bool, miss: str) -> MirValue:
        mir = self._mir
        b = mir.b
        if always_wide:
            return self._emit_wide_i128_body(op, miss)

        steps = op.steps

        def step_val(idx: int, cval: int | None) -> MirValue:
            if idx >= 0:
                return mir.val(op.args[idx])
            return ScalarConst(check.not_none(cval))

        wide = mir.cont(cold=True)
        done = mir.cont()

        # Hot single-word `s59` path: on any overflow (or `m <= 0` for `mod`), branch directly to `wide`.
        cur = mir.val(op.args[0])
        for i, (s_op, s_idx, rev, cval) in enumerate(steps):
            rhs = step_val(s_idx, cval)
            is_last = i == len(steps) - 1
            if s_op == 'mul':
                ok_mul = mir.cont()
                b.jnz(self._emit_mul_small_test(cur, rhs, cval if s_idx < 0 else None), ok_mul, wide)
                b.block(ok_mul)
                cur = b.mul(cur, rhs, ty=Ty.L)
            elif s_op == 'lshift':
                nxt_val = b.shl(cur, rhs, ty=Ty.L)
                ok_sh1, ok_sh2 = mir.cont(), mir.cont()
                b.jnz(b.cmp('ceql', b.sar(nxt_val, rhs, ty=Ty.L), cur, ty=Ty.W), ok_sh1, wide)
                b.block(ok_sh1)
                b.jnz(b.cmp('ceql', b.sar(b.shl(nxt_val, 4, ty=Ty.L), 4, ty=Ty.L), nxt_val, ty=Ty.W), ok_sh2, wide)
                b.block(ok_sh2)
                cur = nxt_val
            elif s_op in ('add', 'sub'):
                nxt_val = (
                    b.add(cur, rhs, ty=Ty.L)
                    if s_op == 'add' else
                    (b.sub(rhs, cur, ty=Ty.L) if rev else b.sub(cur, rhs, ty=Ty.L))
                )
                ok_a = mir.cont()
                b.jnz(b.cmp('ceql', b.sar(b.shl(nxt_val, 4, ty=Ty.L), 4, ty=Ty.L), nxt_val, ty=Ty.W), ok_a, wide)
                b.block(ok_a)
                cur = nxt_val
            elif s_op == 'or':
                cur = b.or_(cur, rhs, ty=Ty.L)
            elif s_op == 'xor':
                cur = b.xor(cur, rhs, ty=Ty.L)
            elif s_op == 'and':
                cur = b.and_(cur, rhs, ty=Ty.L)
            elif s_op == 'rshift':
                cur = b.sar(cur, rhs, ty=Ty.L)
            elif s_op == 'mod' and is_last:
                m_const = cval if s_idx < 0 else None
                if m_const is not None and m_const < 0:
                    b.jmp(wide)
                    fast_end = ''
                    res_f: MirValue = cur
                    break
                if m_const is None:
                    ok_mp = mir.cont()
                    b.jnz(b.cmp('csgtl', rhs, 0, ty=Ty.W), ok_mp, wide)
                    b.block(ok_mp)
                fast_end, res_f = self._emit_s59_mod_pos(cur, rhs, m_const)
                b.jmp(done)
                break
            else:
                raise ValueError(f'unexpected wide_i128 hot step {s_op!r}')
        else:
            fast_end = check.not_none(b.cur_block).label
            res_f = cur
            b.jmp(done)

        b.block(wide, cold=True)
        res_w = self._emit_wide_i128_body(op, miss)
        wide_end = check.not_none(b.cur_block).label
        b.jmp(done)

        b.block(done)
        if not fast_end:
            return res_w
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_end, res_f), (wide_end, res_w))))
        return out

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
