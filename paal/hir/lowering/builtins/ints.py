"""Integer/float/bool arithmetic, generator/function/instance allocation, and closure cell-copy lowering."""
import typing as ta

from ....llpy.lib.ints import i64_bit_count as _ll_i64_bit_count
from ....llpy.lib.ints import i64_bit_length as _ll_i64_bit_length
from ....llpy.types import MTYPES as LL_MTYPES
from ....mir.nodes import Const as MirConst
from ....mir.nodes import Phi as MirPhi
from ....mir.nodes import ScalarConst
from ....mir.nodes import Ty
from ....mir.nodes import Value as MirValue
from ....utils import check
from ...ir.ops import AllocInstance
from ...ir.ops import BoolBitop
from ...ir.ops import BoolToInt
from ...ir.ops import Const
from ...ir.ops import CopyFreeVars
from ...ir.ops import FloatAbs
from ...ir.ops import FloatNeg
from ...ir.ops import IntAbs
from ...ir.ops import IntArithObj
from ...ir.ops import IntBitCount
from ...ir.ops import IntBitLength
from ...ir.ops import IntBitop
from ...ir.ops import IntCompareObj
from ...ir.ops import IntMask
from ...ir.ops import IntUnary
from ...ir.ops import LoadLocal
from ...ir.ops import MakeFunction
from ...ir.ops import MakeGen1
from ...ir.ops import SetFuncAttr
from ...ir.ops import UnboxIntIndex
from ..assets import RuntimeAssets
from ..callouts import CallOutCoordinator
from ..excpads import ExceptionPads
from ..frameaddr import FrameAddressing
from ..guardsink import GuardDeoptSink
from ..mirstate import MirEmitter
from ..rules import lowers
from .common import COMPACT_INT_LIMIT
from .common import LL
from .common import LONG
from .common import OBJ
from .common import steal_ref


if ta.TYPE_CHECKING:
    from ..context import LowerRuleCtx


##


_MIR_INT_CMPS: frozendict[str, str] = frozendict({
    'lt': 'csltl',
    'le': 'cslel',
    'eq': 'ceql',
    'ne': 'cnel',
    'gt': 'csgtl',
    'ge': 'csgel',
})

# CO_GENERATOR | CO_COROUTINE | CO_ITERABLE_COROUTINE | CO_ASYNC_GENERATOR: heap frames need owned cell refs.
_CO_HEAP_FRAME = 0x20 | 0x80 | 0x100 | 0x200


def _inline_unbox_compact_int(mir: MirEmitter, arg: object, hint_cls: type | None, slow: str) -> MirValue:
    b = mir.b
    if (
        isinstance(arg, Const) and
        isinstance(arg.obj, int) and
        -COMPACT_INT_LIMIT < int(arg.obj) < COMPACT_INT_LIMIT
    ):
        return MirConst(int(arg.obj))

    obj = mir.obj(arg)  # type: ignore[arg-type]
    tp = b.load(b.add(obj, OBJ.ob_type_offset), ty=Ty.L)
    check_tag = mir.cont()
    if hint_cls is None or hint_cls is int:
        b.jnz(b.cmp('ceql', tp, LONG['int_type_addr'], ty=Ty.W), check_tag, slow)
    else:
        ok_tp = b.or_(
            b.cmp('ceql', tp, id(hint_cls), ty=Ty.W),
            b.cmp('ceql', tp, LONG['int_type_addr'], ty=Ty.W),
            ty=Ty.W,
        )
        b.jnz(ok_tp, check_tag, slow)

    b.block(check_tag)
    tag = b.load(b.add(obj, LONG['tag_offset']), ty=Ty.L)
    extract = mir.cont()
    b.jnz(b.cmp('cultl', tag, LONG['both_compact_limit'], ty=Ty.W), extract, slow)
    b.block(extract)
    digit = b.load_u32(b.add(obj, LONG['digit_offset']))
    sign = b.sub(1, b.and_(tag, LONG['sign_mask']))
    return b.mul(sign, digit)


class IntLowering:
    """Narrow capability-injected lowering for int/float/bool helpers and instance/generator/closure allocation."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            addr: FrameAddressing,
            guards: GuardDeoptSink,
            exc: ExceptionPads,
            callouts: CallOutCoordinator,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._addr = addr
        self._guards = guards
        self._exc = exc
        self._callouts = callouts

    def unbox_int_index(self, op: UnboxIntIndex) -> MirValue | None:
        mir = self._mir
        if (fl := mir.fl_state) is not None and isinstance(arg0 := op.args[0], LoadLocal) and fl.is_unboxed_load(arg0):
            return fl.arg_params[arg0.index]
        b = mir.b
        guards = self._guards
        state = check.not_none(op.state)
        obj = mir.obj(op.args[0])
        tp = b.load(b.add(obj, OBJ.ob_type_offset), ty=Ty.L)

        if op.cls is None:
            unbox, check_sub = mir.cont(), mir.cont(cold=True)
            b.jnz(b.cmp('ceql', tp, LONG['int_type_addr'], ty=Ty.W), unbox, check_sub)
            b.block(check_sub, cold=True)
            ok = check.not_none(b.call(self._assets.helper('ll_is_plain_int_index'), [(Ty.L, tp)], ty=Ty.W))
            guards.must(ok, state)
            b.jmp(unbox)
            b.block(unbox)
        elif op.cls is int:
            guards.must(b.cmp('ceql', tp, LONG['int_type_addr'], ty=Ty.W), state)
        else:
            ok_tp = b.or_(
                b.cmp('ceql', tp, id(op.cls), ty=Ty.W),
                b.cmp('ceql', tp, LONG['int_type_addr'], ty=Ty.W),
                ty=Ty.W,
            )
            guards.must(ok_tp, state)

        miss = guards.leave(state)
        tag = b.load(b.add(obj, LONG['tag_offset']), ty=Ty.L)
        compact, wide, two_digit, done = mir.cont(), mir.cont(cold=True), mir.cont(cold=True), mir.cont()
        b.jnz(b.cmp('cultl', tag, LONG['both_compact_limit'], ty=Ty.W), compact, wide)
        b.block(compact)
        digit = b.load_u32(b.add(obj, LONG['digit_offset']))
        sign = b.sub(1, b.and_(tag, LONG['sign_mask']))
        val1 = b.mul(sign, digit)
        b.jmp(done)
        b.block(wide, cold=True)
        three_digit_limit = (LONG['both_compact_limit'] >> 1) * 3
        b.jnz(b.cmp('cultl', tag, three_digit_limit, ty=Ty.W), two_digit, miss)
        b.block(two_digit, cold=True)
        d0 = b.load_u32(b.add(obj, LONG['digit_offset']))
        d1 = b.load_u32(b.add(obj, LONG['digit_offset'] + 4))
        mag = b.or_(b.shl(d1, 30, ty=Ty.L), d0)
        sign2 = b.sub(1, b.and_(tag, LONG['sign_mask']))
        val2 = b.mul(sign2, mag)
        b.jnz(b.cmp('ceql', b.sar(b.shl(val2, 4, ty=Ty.L), 4, ty=Ty.L), val2, ty=Ty.W), done, miss)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((compact, val1), (two_digit, val2))))
        return out

    def int_bitop(self, op: IntBitop) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper(f'll_int_bitop_{op.op}'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1]))],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(res)

    def int_arith_obj(self, op: IntArithObj) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper(f'll_int_arith_{op.op}'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1]))],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(res)

    def int_bit_length(self, op: IntBitLength) -> MirValue | None:
        mir = self._mir
        b = mir.b
        if op.unboxed:
            return check.not_none(mir.emit_ll(_ll_i64_bit_length, [(mir.val(op.args[0]), LL_MTYPES['i64'])]))

        res = check.not_none(b.call(self._assets.helper('ll_int_bit_length'), [(Ty.L, mir.obj(op.args[0]))], ty=Ty.L))
        self._guards.must(b.cmp('csgel', res, 0, ty=Ty.W), check.not_none(op.state))
        return res

    def int_bit_count(self, op: IntBitCount) -> MirValue | None:
        mir = self._mir
        b = mir.b
        if op.unboxed:
            return check.not_none(mir.emit_ll(_ll_i64_bit_count, [(mir.val(op.args[0]), LL_MTYPES['i64'])]))

        res = check.not_none(b.call(self._assets.helper('ll_int_bit_count'), [(Ty.L, mir.obj(op.args[0]))], ty=Ty.L))
        self._guards.must(b.cmp('csgel', res, 0, ty=Ty.W), check.not_none(op.state))
        return res

    def int_mask(self, op: IntMask) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper('ll_int_and_u59'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, MirConst(op.mask))],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('csgel', res, 0, ty=Ty.W), check.not_none(op.state))
        return res

    def int_unary(self, op: IntUnary) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper(f'll_int_unary_{op.op}'),
            [(Ty.L, mir.obj(op.args[0]))],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(res)

    def float_neg(self, op: FloatNeg) -> MirValue | None:
        mir = self._mir
        b = mir.b
        return b.from_bits(b.xor(b.bits(mir.val(op.args[0])), ScalarConst(-(1 << 63))))

    def float_abs(self, op: FloatAbs) -> MirValue | None:
        mir = self._mir
        b = mir.b
        return b.from_bits(b.and_(b.bits(mir.val(op.args[0])), ScalarConst(0x7FFF_FFFF_FFFF_FFFF)))

    def int_abs(self, op: IntAbs) -> MirValue | None:
        mir = self._mir
        b = mir.b
        x = mir.val(op.args[0])
        mask = b.sar(x, 63, ty=Ty.L)
        res = b.sub(b.xor(x, mask, ty=Ty.L), mask, ty=Ty.L)
        if op.checked:
            chk = b.sar(b.shl(res, 4, ty=Ty.L), 4, ty=Ty.L)
            self._guards.must(b.cmp('ceql', chk, res, ty=Ty.W), check.not_none(op.state))
        return res

    def bool_bitop(self, op: BoolBitop) -> MirValue | None:
        mir = self._mir
        b = mir.b
        lv, rv = mir.val(op.args[0]), mir.val(op.args[1])
        if op.op == 'and':
            return b.and_(lv, rv, ty=Ty.W)
        if op.op == 'or':
            return b.or_(lv, rv, ty=Ty.W)
        return b.xor(lv, rv, ty=Ty.W)

    def bool_to_int(self, op: BoolToInt) -> MirValue | None:
        return self._mir.b.extuw(self._mir.val(op.args[0]))

    def int_compare_obj(self, op: IntCompareObj) -> MirValue | None:
        mir = self._mir
        b = mir.b
        state = check.not_none(op.state)
        home = mir.meet_w
        slow, done = mir.cont(cold=True), mir.cont()

        va = _inline_unbox_compact_int(mir, op.args[0], op.cls_l, slow)
        vb = _inline_unbox_compact_int(mir, op.args[1], op.cls_r, slow)
        if isinstance(va, MirConst) and isinstance(vb, MirConst):
            va = b.copy(va)
        b.store(b.cmp(_MIR_INT_CMPS[op.cond], va, vb, ty=Ty.W), home, ty=Ty.W)
        b.jmp(done)

        b.block(slow, cold=True)
        rc = check.not_none(b.call(
            self._assets.helper(f'll_int_cmp_{op.cond}'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1]))],
            ty=Ty.W,
        ))
        self._guards.must(b.cmp('csgew', rc, 0, ty=Ty.W), state)
        b.store(rc, home, ty=Ty.W)
        b.jmp(done)

        b.block(done)
        return b.load(home, ty=Ty.W)

    def make_gen1(self, op: MakeGen1) -> MirValue | None:
        mir = self._mir
        b = mir.b
        gen = check.not_none(b.call(
            self._assets.helper('ll_make_gen1'),
            [
                (Ty.L, mir.tstate),
                (Ty.L, b.copy(id(op.func))),
                (Ty.L, mir.obj(op.args[0])),
                (Ty.L, b.copy(op.state_addr)),
            ],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('cnel', gen, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(gen)

    def make_function(self, op: MakeFunction) -> MirValue | None:
        mir = self._mir
        b = mir.b
        func_obj = (
            mir.fl_state.func
            if mir.fl_state is not None
            else b.sr_as_obj_borrow(b.load(b.add(mir.frame, OBJ.frame_funcobj_offset), ty=Ty.L))
        )
        globs = b.load(b.add(func_obj, OBJ.function_globals_offset), ty=Ty.L)
        made = check.not_none(b.call(
            self._assets.helper('PyFunction_New'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, globs)],
            ty=Ty.L,
        ))
        ok = mir.cont()
        b.jnz_nonnull(made, ok, mir.oom())
        b.block(ok)
        return b.sr_steal(made)

    def set_func_attr(self, op: SetFuncAttr) -> MirValue | None:
        mir = self._mir
        b = mir.b
        func, attr = op.args
        stolen = b.sr_as_obj_steal(steal_ref(mir, attr, op.owned))
        b.call(
            self._assets.helper('ll_set_function_attribute'),
            [(Ty.L, mir.obj(func)), (Ty.W, MirConst(op.oparg)), (Ty.L, stolen)],
            ty=None,
        )
        return None

    def alloc_instance(self, op: AllocInstance) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        callouts = self._callouts
        b = mir.b
        state = check.not_none(op.state)

        tp_alloc = b.load(MirConst(id(op.cls) + LL['type_alloc_offset']), ty=Ty.L)
        obj = check.not_none(b.call(tp_alloc, [(Ty.L, MirConst(id(op.cls))), (Ty.L, MirConst(0))], ty=Ty.L))

        ok, err = mir.cont(), mir.cont(cold=True)
        b.jnz_nonnull(obj, ok, err)
        b.block(err, cold=True)
        if mir.fl_state is not None:
            callouts.emit_frameless_throw(op.instr, state)
        elif state.callee is not None:
            callouts.emit_pure_callee_raised(op.instr, state)
        else:
            exc = check.not_none(b.call(assets.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
            callouts.call_out_aside(op.instr, state)
            b.call(assets.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)
            b.jmp(self._exc.raised(op.instr, state))

        b.block(ok)
        return b.sr_steal(obj)

    def copy_free_vars(self, op: CopyFreeVars) -> MirValue | None:
        mir = self._mir
        b = mir.b
        func = (
            mir.fl_state.func
            if mir.fl_state is not None
            else b.sr_as_obj_borrow(b.load(b.add(mir.frame, OBJ.frame_funcobj_offset), ty=Ty.L))
        )
        closure = b.load(b.add(func, OBJ.function_closure_offset), ty=Ty.L)
        borrow = not (mir.code.co_flags & _CO_HEAP_FRAME)
        for i in range(op.count):
            cell = b.load(b.add(closure, OBJ.tuple_items_offset + 8 * i), ty=Ty.L)
            b.store(b.sr_borrow(cell) if borrow else b.sr_new(cell), self._addr.local_slot(op.base + i), ty=Ty.L)
        return None


##


@lowers(UnboxIntIndex)
def _unbox_int_index(lo: LowerRuleCtx, op: UnboxIntIndex) -> MirValue | None:
    return lo.builtins.ints.unbox_int_index(op)


@lowers(IntBitop)
def _int_bitop(lo: LowerRuleCtx, op: IntBitop) -> MirValue | None:
    return lo.builtins.ints.int_bitop(op)


@lowers(IntArithObj)
def _int_arith_obj(lo: LowerRuleCtx, op: IntArithObj) -> MirValue | None:
    return lo.builtins.ints.int_arith_obj(op)


@lowers(IntBitLength)
def _int_bit_length(lo: LowerRuleCtx, op: IntBitLength) -> MirValue | None:
    return lo.builtins.ints.int_bit_length(op)


@lowers(IntBitCount)
def _int_bit_count(lo: LowerRuleCtx, op: IntBitCount) -> MirValue | None:
    return lo.builtins.ints.int_bit_count(op)


@lowers(IntMask)
def _int_mask(lo: LowerRuleCtx, op: IntMask) -> MirValue | None:
    return lo.builtins.ints.int_mask(op)


@lowers(IntUnary)
def _int_unary(lo: LowerRuleCtx, op: IntUnary) -> MirValue | None:
    return lo.builtins.ints.int_unary(op)


@lowers(FloatNeg)
def _float_neg(lo: LowerRuleCtx, op: FloatNeg) -> MirValue | None:
    return lo.builtins.ints.float_neg(op)


@lowers(FloatAbs)
def _float_abs(lo: LowerRuleCtx, op: FloatAbs) -> MirValue | None:
    return lo.builtins.ints.float_abs(op)


@lowers(IntAbs)
def _int_abs(lo: LowerRuleCtx, op: IntAbs) -> MirValue | None:
    return lo.builtins.ints.int_abs(op)


@lowers(BoolBitop)
def _bool_bitop(lo: LowerRuleCtx, op: BoolBitop) -> MirValue | None:
    return lo.builtins.ints.bool_bitop(op)


@lowers(BoolToInt)
def _bool_to_int(lo: LowerRuleCtx, op: BoolToInt) -> MirValue | None:
    return lo.builtins.ints.bool_to_int(op)


@lowers(IntCompareObj)
def _int_compare_obj(lo: LowerRuleCtx, op: IntCompareObj) -> MirValue | None:
    return lo.builtins.ints.int_compare_obj(op)


@lowers(MakeGen1)
def _make_gen1(lo: LowerRuleCtx, op: MakeGen1) -> MirValue | None:
    return lo.builtins.ints.make_gen1(op)


@lowers(MakeFunction)
def _make_function(lo: LowerRuleCtx, op: MakeFunction) -> MirValue | None:
    return lo.builtins.ints.make_function(op)


@lowers(SetFuncAttr)
def _set_func_attr(lo: LowerRuleCtx, op: SetFuncAttr) -> MirValue | None:
    return lo.builtins.ints.set_func_attr(op)


@lowers(AllocInstance)
def _alloc_instance(lo: LowerRuleCtx, op: AllocInstance) -> MirValue | None:
    return lo.builtins.ints.alloc_instance(op)


@lowers(CopyFreeVars)
def _copy_free_vars(lo: LowerRuleCtx, op: CopyFreeVars) -> MirValue | None:
    return lo.builtins.ints.copy_free_vars(op)
