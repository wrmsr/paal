"""Integer/float/bool arithmetic, generator/function/instance allocation, and closure cell-copy lowering."""
from ....llpy.lib.ints import i64_bit_count as _ll_i64_bit_count
from ....llpy.lib.ints import i64_bit_length as _ll_i64_bit_length
from ....mir.nodes import Const as MirConst
from ....mir.nodes import Phi as MirPhi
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
from ...ir.ops import IntUnary
from ...ir.ops import LoadLocal
from ...ir.ops import MakeGen1
from ...ir.ops import SetFuncAttr
from ...ir.ops import UnboxIntIndex
from ..rules import Emitter
from ..rules import lowers
from .common import COMPACT_INT_LIMIT
from .common import LL
from .common import LL_MTYPES
from .common import LONG
from .common import OBJ
from .common import emit_ll
from .common import steal_ref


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


@lowers(UnboxIntIndex)
def _unbox_int_index(e: Emitter, op: UnboxIntIndex) -> MirValue | None:
    if (fl := e.frameless) is not None and isinstance(arg0 := op.args[0], LoadLocal) and fl.is_unboxed_load(arg0):
        return fl.arg_params[arg0.index]
    b = e.b
    state = check.not_none(op.state)
    obj = e.obj(op.args[0])
    tp = b.load(b.add(obj, OBJ.ob_type_offset), ty=Ty.L)

    if op.cls is None:
        unbox, check_sub = e.cont(), e.cont(cold=True)
        b.jnz(b.cmp('ceql', tp, LONG['int_type_addr'], ty=Ty.W), unbox, check_sub)
        b.block(check_sub, cold=True)
        ok = check.not_none(b.call(e.helper('ll_is_plain_int_index'), [(Ty.L, tp)], ty=Ty.W))
        e.must(ok, state)
        b.jmp(unbox)
        b.block(unbox)
    elif op.cls is int:
        e.must(b.cmp('ceql', tp, LONG['int_type_addr'], ty=Ty.W), state)
    else:
        ok_tp = b.or_(
            b.cmp('ceql', tp, id(op.cls), ty=Ty.W),
            b.cmp('ceql', tp, LONG['int_type_addr'], ty=Ty.W),
            ty=Ty.W,
        )
        e.must(ok_tp, state)

    miss = e.leave(state)
    tag = b.load(b.add(obj, LONG['tag_offset']), ty=Ty.L)
    compact, wide, two_digit, done = e.cont(), e.cont(cold=True), e.cont(cold=True), e.cont()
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


@lowers(IntBitop)
def _int_bitop(e: Emitter, op: IntBitop) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper(f'll_int_bitop_{op.op}'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(IntArithObj)
def _int_arith_obj(e: Emitter, op: IntArithObj) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper(f'll_int_arith_{op.op}'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(IntBitLength)
def _int_bit_length(e: Emitter, op: IntBitLength) -> MirValue | None:
    b = e.b
    if op.unboxed:
        return check.not_none(emit_ll(e, _ll_i64_bit_length, [(e.val(op.args[0]), LL_MTYPES['i64'])]))

    res = check.not_none(b.call(e.helper('ll_int_bit_length'), [(Ty.L, e.obj(op.args[0]))], ty=Ty.L))
    e.must(b.cmp('csgel', res, 0, ty=Ty.W), check.not_none(op.state))
    return res


@lowers(IntBitCount)
def _int_bit_count(e: Emitter, op: IntBitCount) -> MirValue | None:
    b = e.b
    if op.unboxed:
        return check.not_none(emit_ll(e, _ll_i64_bit_count, [(e.val(op.args[0]), LL_MTYPES['i64'])]))

    res = check.not_none(b.call(e.helper('ll_int_bit_count'), [(Ty.L, e.obj(op.args[0]))], ty=Ty.L))
    e.must(b.cmp('csgel', res, 0, ty=Ty.W), check.not_none(op.state))
    return res


@lowers(IntUnary)
def _int_unary(e: Emitter, op: IntUnary) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper(f'll_int_unary_{op.op}'),
        [(Ty.L, e.obj(op.args[0]))],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(FloatNeg)
def _float_neg(e: Emitter, op: FloatNeg) -> MirValue | None:
    b = e.b
    return b.from_bits(b.xor(b.bits(e.val(op.args[0])), -(1 << 63)))


@lowers(FloatAbs)
def _float_abs(e: Emitter, op: FloatAbs) -> MirValue | None:
    b = e.b
    return b.from_bits(b.and_(b.bits(e.val(op.args[0])), 0x7FFF_FFFF_FFFF_FFFF))


@lowers(IntAbs)
def _int_abs(e: Emitter, op: IntAbs) -> MirValue | None:
    b = e.b
    x = e.val(op.args[0])
    mask = b.sar(x, 63, ty=Ty.L)
    res = b.sub(b.xor(x, mask, ty=Ty.L), mask, ty=Ty.L)
    if op.checked:
        chk = b.sar(b.shl(res, 4, ty=Ty.L), 4, ty=Ty.L)
        e.must(b.cmp('ceql', chk, res, ty=Ty.W), check.not_none(op.state))
    return res


@lowers(BoolBitop)
def _bool_bitop(e: Emitter, op: BoolBitop) -> MirValue | None:
    b = e.b
    lv, rv = e.val(op.args[0]), e.val(op.args[1])
    if op.op == 'and':
        return b.and_(lv, rv, ty=Ty.W)
    if op.op == 'or':
        return b.or_(lv, rv, ty=Ty.W)
    return b.xor(lv, rv, ty=Ty.W)


@lowers(BoolToInt)
def _bool_to_int(e: Emitter, op: BoolToInt) -> MirValue | None:
    return e.b.extuw(e.val(op.args[0]))


def _inline_unbox_compact_int(e: Emitter, arg: object, hint_cls: type | None, slow: str) -> MirValue:
    b = e.b
    if (
        isinstance(arg, Const) and
        isinstance(arg.obj, int) and
        -COMPACT_INT_LIMIT < int(arg.obj) < COMPACT_INT_LIMIT
    ):
        return MirConst(int(arg.obj))

    obj = e.obj(arg)  # type: ignore[arg-type]
    tp = b.load(b.add(obj, OBJ.ob_type_offset), ty=Ty.L)
    check_tag = e.cont()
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
    extract = e.cont()
    b.jnz(b.cmp('cultl', tag, LONG['both_compact_limit'], ty=Ty.W), extract, slow)
    b.block(extract)
    digit = b.load_u32(b.add(obj, LONG['digit_offset']))
    sign = b.sub(1, b.and_(tag, LONG['sign_mask']))
    return b.mul(sign, digit)


@lowers(IntCompareObj)
def _int_compare_obj(e: Emitter, op: IntCompareObj) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    home = e.meet_w
    slow, done = e.cont(cold=True), e.cont()

    va = _inline_unbox_compact_int(e, op.args[0], op.cls_l, slow)
    vb = _inline_unbox_compact_int(e, op.args[1], op.cls_r, slow)
    if isinstance(va, MirConst) and isinstance(vb, MirConst):
        va = b.copy(va)
    b.store(b.cmp(_MIR_INT_CMPS[op.cond], va, vb, ty=Ty.W), home, ty=Ty.W)
    b.jmp(done)

    b.block(slow, cold=True)
    rc = check.not_none(b.call(
        e.helper(f'll_int_cmp_{op.cond}'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
        ty=Ty.W,
    ))
    e.must(b.cmp('csgew', rc, 0, ty=Ty.W), state)
    b.store(rc, home, ty=Ty.W)
    b.jmp(done)

    b.block(done)
    return b.load(home, ty=Ty.W)


@lowers(MakeGen1)
def _make_gen1(e: Emitter, op: MakeGen1) -> MirValue | None:
    b = e.b
    gen = check.not_none(b.call(
        e.helper('ll_make_gen1'),
        [(Ty.L, e.tstate), (Ty.L, b.copy(id(op.func))), (Ty.L, e.obj(op.args[0])), (Ty.L, b.copy(op.state_addr))],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', gen, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(gen)


@lowers(SetFuncAttr)
def _set_func_attr(e: Emitter, op: SetFuncAttr) -> MirValue | None:
    b = e.b
    func, attr = op.args
    stolen = b.sr_as_obj_steal(steal_ref(e, attr, op.owned))
    b.call(
        e.helper('ll_set_function_attribute'),
        [(Ty.L, e.obj(func)), (Ty.W, MirConst(op.oparg)), (Ty.L, stolen)],
        ty=None,
    )
    return None


@lowers(AllocInstance)
def _alloc_instance(e: Emitter, op: AllocInstance) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)

    if op.args:
        arena_obj = e.obj(op.args[0])
        cls_ptr = MirConst(id(op.cls))
        basicsize = op.cls.__basicsize__
        if basicsize <= LL['arena_max_obj_size'] and basicsize >= 32 and (basicsize & 7) == 0:
            obj = check.not_none(b.call(
                e.helper('ll_arena_alloc_fast'),
                [(Ty.L, e.tstate), (Ty.L, arena_obj), (Ty.L, cls_ptr), (Ty.L, MirConst(basicsize)), (Ty.L, b.tid)],
                ty=Ty.L,
            ))
        else:
            obj = check.not_none(b.call(
                MirConst(LL['arena_alloc_slow_addr']),
                [(Ty.L, arena_obj), (Ty.L, cls_ptr)],
                ty=Ty.L,
            ))
    else:
        tp_alloc = b.load(MirConst(id(op.cls) + LL['type_alloc_offset']), ty=Ty.L)
        obj = check.not_none(b.call(tp_alloc, [(Ty.L, MirConst(id(op.cls))), (Ty.L, MirConst(0))], ty=Ty.L))

    ok, err = e.cont(), e.cont(cold=True)
    b.jnz_nonnull(obj, ok, err)
    b.block(err, cold=True)
    if e.frameless is not None:
        e.emit_frameless_throw(op.instr, state)
    elif state.callee is not None:
        e.emit_pure_callee_raised(op.instr, state)
    else:
        exc = check.not_none(b.call(e.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
        e.call_out_aside(op.instr, state)
        b.call(e.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)
        b.jmp(e.raised(op.instr, state))

    b.block(ok)
    return b.sr_steal(obj)


@lowers(CopyFreeVars)
def _copy_free_vars(e: Emitter, op: CopyFreeVars) -> MirValue | None:
    b = e.b
    func = (
        e.frameless.func
        if e.frameless is not None
        else b.sr_as_obj_borrow(b.load(b.add(e.frame, OBJ.frame_funcobj_offset), ty=Ty.L))
    )
    closure = b.load(b.add(func, OBJ.function_closure_offset), ty=Ty.L)
    borrow = not (e.code.co_flags & _CO_HEAP_FRAME)
    for i in range(op.count):
        cell = b.load(b.add(closure, OBJ.tuple_items_offset + 8 * i), ty=Ty.L)
        b.store(b.sr_borrow(cell) if borrow else b.sr_new(cell), e.local_slot(op.base + i), ty=Ty.L)
    return None
