"""
Typed, composable core lowering rules for `Lowerer._op`.

Replaces the 59-op `if/elif isinstance(op, ...)` chain in `Lowerer._op` with Layer 2C `RuleBuilder` rules compiled
to direct-passthrough `frozendict` entries, merged with `@lowers(...)` rules from `rules.py` into a single O(1)
lock-free dispatch table. Completely injector-oblivious: `Lowerer` accepts any custom `RuleSet` or `CompiledMatcher`
via its constructor.
"""
import threading
import typing as ta

from ... import _rt
from ...cpy.conventions import DEOPT_SENTINEL
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import ScalarConst
from ...mir.nodes import Ty
from ...utils import check
from ..ir.ops import BoolNot
from ..ir.ops import BoolOf
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import DictIterVal
from ..ir.ops import Dup
from ..ir.ops import EnumIdx
from ..ir.ops import ExtractOut
from ..ir.ops import FloatBinary
from ..ir.ops import FloatCompare
from ..ir.ops import FloatIterVal
from ..ir.ops import FloatSqrt
from ..ir.ops import FloatToInt
from ..ir.ops import FloatTrig
from ..ir.ops import Generic
from ..ir.ops import GetAttrDefault
from ..ir.ops import GetIter
from ..ir.ops import GuardFunction
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardIs
from ..ir.ops import GuardNoFrameObject
from ..ir.ops import GuardType
from ..ir.ops import GuardUnshadowed
from ..ir.ops import IntBinary
from ..ir.ops import IntCompare
from ..ir.ops import IntToFloat
from ..ir.ops import IntWideChain
from ..ir.ops import IsNone
from ..ir.ops import IsSame
from ..ir.ops import IsTrue
from ..ir.ops import IterItem
from ..ir.ops import LoadField
from ..ir.ops import LoadLocal
from ..ir.ops import LoadStack
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import ObjectGetAttr
from ..ir.ops import PopExcept
from ..ir.ops import RangeIdx
from ..ir.ops import ReadGlobal
from ..ir.ops import Release
from ..ir.ops import Resumed
from ..ir.ops import StoreLocal
from ..ir.ops import SwapLocal
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import UnboxNumber
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDict
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualFunc
from ..ir.ops import VirtualList
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualSetIter
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualTupleIter
from ..ir.ops import VirtualZipIter
from ..ir.ops import ZipVal
from ..ir.ops import is_raw_int_list_val
from ..ir.ops import is_s59_int
from ..ir.optraits import is_virtual_composite
from ..ir.reps import Rep
from ..ir.states import StackEntry
from ..lifting.tracking import IMMUTABLE_TYPES
from ..lifting.tracking import type_in
from ..matching import CompiledMatcher
from ..matching import RuleBuilder
from ..matching import RuleSet
from ..matching import define_matcher
from .context import LowerRuleCtx
from .entries import emit_code_local_monitors_check
from .entrymeta import layout as entry_layout
from .lowerrecords import WATCHED_WORD
from .lowerrecords import ZERO_FLOAT
from .lowerrecords import RefillSpec
from .rules import RULES
from .rules import SKIP_OUT
from .rules import LowerResult
from .rules import rules_version
from .virtuals import emit_virtual_range_iter


##


_OBJ = object_layout()
_LL = _rt.get_ll_layout()
_TSTATE_EXC_INFO_OFF: int = _LL['tstate_exc_info_offset']
_NONE_ADDR: int = _LL['none_addr']
_LONG = _rt.get_long_layout()
_FLOAT = _rt.get_float_layout()
_TYPE = _rt.get_type_layout()

_INT_COMPARES: ta.Mapping[str, str] = frozendict({
    'lt': 'csltl',
    'le': 'cslel',
    'eq': 'ceql',
    'ne': 'cnel',
    'gt': 'csgtl',
    'ge': 'csgel',
})

_FLOAT_COMPARES: ta.Mapping[str, str] = frozendict({
    'lt': 'cltd',
    'le': 'cled',
    'eq': 'ceqd',
    'ne': 'cned',
    'gt': 'cgtd',
    'ge': 'cged',
})

_IMMUTABLETYPE = 1 << 8


# 1. Locals & stack-slot rules


_locals = RuleBuilder[LowerRuleCtx, LowerResult](name='lower_locals')


@_locals.on(group='locals')
def _lower_load_local(lo: LowerRuleCtx, op: LoadLocal) -> LowerResult:
    fl = lo.callouts.frameless
    if fl is not None:
        if fl.is_unboxed_load(op) or fl.is_unboxed_float_load(op):
            return fl.arg_params[op.index]
        return fl.load_local(op.index)
    return lo.mir.b.load(lo.addr.local_slot(op.index), ty=Ty.L)


@_locals.on(group='locals')
def _lower_extract_out(lo: LowerRuleCtx, op: ExtractOut) -> LowerResult:
    b = lo.mir.b
    buf = lo.mir.val(op.args[0])
    addr = b.add(buf, 8 * op.index) if op.index else buf
    if op.rep is Rep.FLOAT:
        return b.load(addr, ty=Ty.D)
    raw = b.load(addr, ty=Ty.L)
    if op.rep is Rep.BOOL:
        return b.cmp('cnel', raw, 0, ty=Ty.W)
    if op.rep is Rep.INT:
        return raw
    return b.sr_steal(raw)


@_locals.on(group='locals')
def _lower_load_stack(lo: LowerRuleCtx, op: LoadStack) -> LowerResult:
    slot = lo.mir.nlp + op.depth
    out = lo.mir.b.load(lo.addr.stack_slot(op.depth), ty=Ty.L)
    if lo.callouts.frameless is None:
        lo.frames.held[slot] = StackEntry(op, True)
    return out


@_locals.on(group='locals')
def _lower_store_local(lo: LowerRuleCtx, op: StoreLocal) -> LowerResult | None:
    b = lo.mir.b
    addr = lo.addr.slot(op.index)
    old = b.load(addr, ty=Ty.L)
    b.store(lo.mir.val(op.args[0]), addr, ty=Ty.L)
    b.sr_xclose(old)
    return None


@_locals.on(group='locals')
def _lower_swap_local(lo: LowerRuleCtx, op: SwapLocal) -> LowerResult:
    addr = lo.addr.local_slot(op.index)
    out = lo.mir.b.load(addr, ty=Ty.L)
    lo.mir.b.store(lo.mir.val(op.args[0]), addr, ty=Ty.L)
    return out


@_locals.on(group='locals')
def _lower_pop_except(lo: LowerRuleCtx, op: PopExcept) -> LowerResult | None:
    mir = lo.mir
    b = mir.b
    val_sr = mir.val(op.args[0])
    val_obj = b.sr_as_obj_borrow(val_sr)
    ei = b.load(b.add(mir.tstate, _TSTATE_EXC_INFO_OFF), ty=Ty.L)
    old = b.load(ei, ty=Ty.L)
    chk_old, chk_same, close_same, slow, done = (
        mir.cont(),
        mir.cont(),
        mir.cont(cold=True),
        mir.cont(cold=True),
        mir.cont(),
    )
    # Fast path 1: no outer handled exception (`val == None` and `ei->exc_value == NULL`).
    b.jnz(b.cmp('ceql', val_obj, _NONE_ADDR, ty=Ty.W), chk_old, chk_same)
    b.block(chk_old)
    b.jnz(b.cmp('ceql', old, 0, ty=Ty.W), done, slow)
    # Fast path 2: nested `except` inside a zero-overhead landing (`val == old`, `old != NULL`): `val_sr` holds an
    # extra reference alongside `ei->exc_value`, so `sr_close` drops refcount >= 2 -> >= 1 without `__del__`.
    b.block(chk_same)
    b.jnz(b.cmp('ceql', val_obj, old, ty=Ty.W), close_same, slow)
    b.block(close_same, cold=True)
    b.sr_close(val_sr)
    b.jmp(done)
    # Slow path: real `PUSH_EXC_INFO` ran; restore `ei->exc_value` via `ll_pop_except`.
    b.block(slow, cold=True)
    state = check.not_none(op.state)
    made = lo.frames.order_frame(state)
    b.set_instr_ptr(state.instr.offset)
    b.call(
        lo.assets.helper('ll_pop_except'),
        [(Ty.L, mir.tstate), (Ty.L, b.sr_as_obj_steal(val_sr))],
        ty=None,
    )
    frame_obj = b.load(b.add(b.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
    left, ok_back = mir.cont(cold=True), mir.cont(cold=True)
    b.jnz_nonnull(frame_obj, left, ok_back)
    b.block(left, cold=True)
    lo.locks.emit_unlock_all_array_locks()
    lo.mat.materialize_viter_slots(state)
    lo.mat.close_owned_vrs(state)
    for v in state.drops:
        b.sr_xclose(mir.val(v))
    b.set_instr_ptr(op.next_offset)
    lo.locks.emit_free_all_int_lists()
    b.ret(DEOPT_SENTINEL)
    b.block(ok_back, cold=True)
    for form in made:
        b.sr_close(form)
    b.jmp(done)
    b.block(done)
    return None


@_locals.on(group='locals')
def _lower_materialize_local(lo: LowerRuleCtx, op: MaterializeLocal) -> LowerResult | None:
    mir = lo.mir
    if is_virtual_composite(op.args[0]):
        return lo.mat.materialize_vr(
            op.index,
            op.args[0],
            mir.val(op.args[1]) if len(op.args) > 1 else None,
        )
    if is_raw_int_list_val(op.args[0]):
        return lo.mat.materialize_local_int_list(
            op.index,
            op.args[0],
            mir.val(op.args[1]) if len(op.args) > 1 else None,
        )
    return lo.mat.materialize_local(
        op.index,
        mir.val(op.args[0]),
        check.not_none(op.args[0].rep),
        mir.val(op.args[1]) if len(op.args) > 1 else None,
    )


# 2. Constants & null rules


_consts = RuleBuilder[LowerRuleCtx, LowerResult](name='lower_consts')


@_consts.on(group='consts')
def _lower_const(lo: LowerRuleCtx, op: Const) -> LowerResult:
    return lo.assets.const(op.obj)


@_consts.on(group='consts')
def _lower_const_int(lo: LowerRuleCtx, op: ConstInt) -> LowerResult:
    return ScalarConst(op.value) if lo.mir.relocating else MirConst(op.value)


@_consts.on(group='consts')
def _lower_const_bool(lo: LowerRuleCtx, op: ConstBool) -> LowerResult:
    return MirConst(1 if op.value else 0)


@_consts.on(group='consts')
def _lower_const_float(lo: LowerRuleCtx, op: ConstFloat) -> LowerResult:
    return lo.mir.b.load(id(op.obj) + _FLOAT['fval_offset'], ty=Ty.D)


@_consts.on(group='consts')
def _lower_null(lo: LowerRuleCtx, op: Null) -> LowerResult:
    return lo.mir.b.sr_null()


# 3. Reference-count rules


_refs = RuleBuilder[LowerRuleCtx, LowerResult](name='lower_refs')


@_refs.on(group='refs')
def _lower_dup(lo: LowerRuleCtx, op: Dup) -> LowerResult:
    return lo.mir.b.sr_dup(lo.mir.val(op.args[0]))


@_refs.on(group='refs')
def _lower_close(lo: LowerRuleCtx, op: Close) -> LowerResult | None:
    lo.mir.b.sr_xclose(lo.mir.val(op.args[0]))
    return None


@_refs.on(group='refs')
def _lower_release(lo: LowerRuleCtx, op: Release) -> LowerResult | None:
    lo.releases.emit_release(op, leave=lo.mir.forced_leave)
    return None


# 4. Boxing, unboxing, and numeric conversion rules


_box = RuleBuilder[LowerRuleCtx, LowerResult](name='lower_box')


@_box.on(group='box')
def _lower_unbox_int(lo: LowerRuleCtx, op: UnboxInt) -> LowerResult:
    fl = lo.callouts.frameless
    if fl is not None and fl.is_unboxed_load(op.args[0]):
        return fl.arg_params[op.args[0].index]
    return lo.guards.unbox_int(op)


@_box.on(group='box')
def _lower_unbox_float(lo: LowerRuleCtx, op: UnboxFloat) -> LowerResult:
    fl = lo.callouts.frameless
    if fl is not None and fl.is_unboxed_float_load(op.args[0]):
        return fl.arg_params[op.args[0].index]
    mir = lo.mir
    guards = lo.guards
    state = check.not_none(op.state)
    miss = guards.leave(state)
    guards.present(op, miss)
    obj = mir.obj(op.args[0])
    rec_miss = guards.miss_leave(state, op.args[0], obj, miss)
    guards.guard_type(obj, _FLOAT['float_type_addr'], rec_miss)
    return mir.b.load(mir.b.add(obj, _FLOAT['fval_offset']), ty=Ty.D)


@_box.on(group='box')
def _lower_unbox_number(lo: LowerRuleCtx, op: UnboxNumber) -> LowerResult:
    mir = lo.mir
    b = mir.b
    miss = lo.guards.leave(check.not_none(op.state))
    obj = mir.obj(op.args[0])
    tp = b.load(b.add(obj, _TYPE['ob_type_offset']), ty=Ty.L)
    is_float, check_int, compact, done = mir.cont(), mir.cont(), mir.cont(), mir.cont()
    b.jnz(b.cmp('ceql', tp, _FLOAT['float_type_addr'], ty=Ty.W), is_float, check_int)
    b.block(is_float)
    f0 = b.load(b.add(obj, _FLOAT['fval_offset']), ty=Ty.D)
    b.jmp(done)
    b.block(check_int)
    b.jnz(b.cmp('cnel', tp, _LONG['int_type_addr'], ty=Ty.W), miss, compact)
    b.block(compact)
    tag = b.load(b.add(obj, _LONG['tag_offset']), ty=Ty.L)
    small, wide = mir.cont(), mir.cont(cold=True)
    b.jnz(b.cmp('cultl', tag, _LONG['both_compact_limit'], ty=Ty.W), small, wide)
    b.block(small)
    digit = b.load_u32(b.add(obj, _LONG['digit_offset']))
    sign = b.sub(1, b.and_(tag, _LONG['sign_mask']))
    f1 = b.sltof(b.mul(sign, digit))
    b.jmp(done)
    b.block(wide, cold=True)
    fv = check.not_none(b.call(lo.assets.helper('ll_unbox_number_wide'), [(Ty.L, obj)], ty=Ty.D))
    b.jnz(b.cmp('ceqd', fv, fv, ty=Ty.W), done, miss)
    b.block(done)
    out_n = b.tmp()
    b.emit(MirPhi(out_n, Ty.D, ((is_float, f0), (small, f1), (wide, fv))))
    return out_n


@_box.on(group='box')
def _lower_int_to_float(lo: LowerRuleCtx, op: IntToFloat) -> LowerResult:
    mir = lo.mir
    b = mir.b
    arg = op.args[0]
    if isinstance(arg, ConstInt):
        if op.exact and abs(arg.value) > (1 << 53):
            b.jmp(lo.guards.leave(check.not_none(op.state)))
            b.block(mir.cont())
        fobj = float(arg.value)
        mir.graph.pins.append(fobj)
        return b.load(id(fobj) + _FLOAT['fval_offset'], ty=Ty.D)
    val = mir.val(arg)
    if op.exact:
        ok = mir.cont()
        miss = lo.guards.leave(check.not_none(op.state))
        b.jnz(b.cmp('cultl', b.add(val, ScalarConst(1 << 53)), ScalarConst((1 << 54) + 1), ty=Ty.W), ok, miss)
        b.block(ok)
    return b.sltof(val)


@_box.on(group='box')
def _lower_float_to_int(lo: LowerRuleCtx, op: FloatToInt) -> LowerResult:
    mir = lo.mir
    b = mir.b
    miss = lo.guards.leave(check.not_none(op.state))
    arg_d = mir.val(op.args[0])
    abs_bits = b.and_(b.bits(arg_d), ScalarConst(0x7FFF_FFFF_FFFF_FFFF))
    ok = mir.cont()
    b.jnz(b.cmp('cultl', abs_bits, ScalarConst(0x43A0_0000_0000_0000), ty=Ty.W), ok, miss)
    b.block(ok)
    return b.dtosi(arg_d)


@_box.on(group='box')
def _lower_box_int(lo: LowerRuleCtx, op: BoxInt) -> LowerResult:
    return lo.mat.box_int_sr(lo.mir.val(op.args[0]))


@_box.on(group='box')
def _lower_box_float(lo: LowerRuleCtx, op: BoxFloat) -> LowerResult:
    return lo.mir.b.sr_steal(lo.mat.box(lo.mir.val(op.args[0]), Rep.FLOAT))


@_box.on(group='box')
def _lower_box_bool(lo: LowerRuleCtx, op: BoxBool) -> LowerResult:
    return lo.mir.bool_ref(lo.mir.val(op.args[0]))


# 5. Arithmetic & comparison rules


_arith = RuleBuilder[LowerRuleCtx, LowerResult](name='lower_arith')


@_arith.on(group='arith')
def _lower_int_binary(lo: LowerRuleCtx, op: IntBinary) -> LowerResult:
    return lo.arith.emit_int_binary(op)


@_arith.on(group='arith')
def _lower_int_wide_chain(lo: LowerRuleCtx, op: IntWideChain) -> LowerResult:
    return lo.arith.emit_int_wide_chain(op)


@_arith.on(group='arith')
def _lower_float_binary(lo: LowerRuleCtx, op: FloatBinary) -> LowerResult:
    miss = lo.guards.leave(check.not_none(op.state)) if op.op in ('div', 'pow') else ''
    const_r = op.args[1].obj if isinstance(op.args[1], ConstFloat) else None
    return lo.arith.emit_float_binary(
        op.op,
        lo.mir.val(op.args[0]),
        lo.mir.val(op.args[1]),
        miss,
        const_right=const_r,
    )


@_arith.on(group='arith')
def _lower_float_sqrt(lo: LowerRuleCtx, op: FloatSqrt) -> LowerResult:
    mir = lo.mir
    b = mir.b
    miss = lo.guards.leave(check.not_none(op.state))
    arg_d = mir.val(op.args[0])
    zero_d = b.load(id(ZERO_FLOAT) + _FLOAT['fval_offset'], ty=Ty.D)
    ok = mir.cont()
    b.jnz(b.cmp('cged', arg_d, zero_d, ty=Ty.W), ok, miss)
    b.block(ok)
    return b.sqrtd(arg_d)


@_arith.on(group='arith')
def _lower_float_trig(lo: LowerRuleCtx, op: FloatTrig) -> LowerResult:
    mir = lo.mir
    b = mir.b
    miss = lo.guards.leave(check.not_none(op.state))
    arg_d = mir.val(op.args[0])
    abs_bits = b.and_(b.bits(arg_d), ScalarConst(0x7FFF_FFFF_FFFF_FFFF))
    ok = mir.cont()
    b.jnz(b.cmp('cultl', abs_bits, ScalarConst(0x7FF0_0000_0000_0000), ty=Ty.W), ok, miss)
    b.block(ok)
    return check.not_none(b.call(lo.assets.helper(op.op), [(Ty.D, arg_d)], ty=Ty.D))


@_arith.on(group='arith')
def _lower_int_compare(lo: LowerRuleCtx, op: IntCompare) -> LowerResult:
    return lo.mir.b.cmp(_INT_COMPARES[op.cond], lo.mir.val(op.args[0]), lo.mir.val(op.args[1]), ty=Ty.W)


@_arith.on(group='arith')
def _lower_float_compare(lo: LowerRuleCtx, op: FloatCompare) -> LowerResult:
    return lo.mir.b.cmp(_FLOAT_COMPARES[op.cond], lo.mir.val(op.args[0]), lo.mir.val(op.args[1]), ty=Ty.W)


# 6. Boolean & identity predicates


_bools = RuleBuilder[LowerRuleCtx, LowerResult](name='lower_bools')


@_bools.on(group='bools')
def _lower_is_true(lo: LowerRuleCtx, op: IsTrue) -> LowerResult:
    return lo.mir.b.sr_is_true(lo.mir.val(op.args[0]))


@_bools.on(group='bools')
def _lower_is_none(lo: LowerRuleCtx, op: IsNone) -> LowerResult:
    return lo.mir.b.sr_is_none(lo.mir.val(op.args[0]))


@_bools.on(group='bools')
def _lower_is_same(lo: LowerRuleCtx, op: IsSame) -> LowerResult:
    return lo.mir.b.cmp('ceql', lo.mir.obj(op.args[0]), lo.mir.obj(op.args[1]), ty=Ty.W)


@_bools.on(group='bools')
def _lower_bool_of(lo: LowerRuleCtx, op: BoolOf) -> LowerResult:
    mir = lo.mir
    b = mir.b
    out = b.sr_is_true(mir.val(op.args[0]))
    either = b.or_(out, b.sr_is_false(mir.val(op.args[0])), ty=Ty.W)
    lo.guards.must(either, check.not_none(op.state))
    return out


@_bools.on(group='bools')
def _lower_bool_not(lo: LowerRuleCtx, op: BoolNot) -> LowerResult:
    return lo.mir.b.cmp('ceqw', lo.mir.val(op.args[0]), 0, ty=Ty.W)


# 7. Guards, fields, and globals


_guards = RuleBuilder[LowerRuleCtx, LowerResult](name='lower_guards')


@_guards.on(group='guards')
def _lower_guard_type(lo: LowerRuleCtx, op: GuardType) -> LowerResult | None:
    fl = lo.callouts.frameless
    if fl is not None and (
        (op.cls is int and fl.is_unboxed_load(op.args[0])) or
        (op.cls is float and fl.is_unboxed_float_load(op.args[0]))
    ):
        return SKIP_OUT

    if (
            isinstance(op.args[0], Const) and
            type(op.args[0].obj) is op.cls and
            (op.cls.__flags__ & _IMMUTABLETYPE)
    ):
        return SKIP_OUT

    mir = lo.mir
    b = mir.b
    obj = mir.obj(op.args[0])
    tp = b.load(b.add(obj, _TYPE['ob_type_offset']), ty=Ty.L)
    state = check.not_none(op.state)
    if type_in(op.cls, IMMUTABLE_TYPES) or (op.cls.__flags__ & _IMMUTABLETYPE) or lo.deps.is_watched(op):
        lo.guards.must_recording(b.cmp('ceql', tp, id(op.cls), ty=Ty.W), op.args[0], obj, state)
    else:
        version = b.load_u32(b.add(tp, _TYPE['version_offset']), atomic='relaxed')
        lo.guards.must_recording(b.cmp('ceqw', version, op.version, ty=Ty.W), op.args[0], obj, state)
    return None


@_guards.on(group='guards')
def _lower_guard_unshadowed(lo: LowerRuleCtx, op: GuardUnshadowed) -> LowerResult | None:
    mir = lo.mir
    guards = lo.guards
    b = mir.b
    state = check.not_none(op.state)
    obj = mir.obj(op.args[0])
    valid = b.load(b.add(obj, op.valid_offset), ty=Ty.W, op='loadub', atomic='relaxed')
    if op.managed_dict and op.attr:
        if lo.locks.has_raw_locks:
            # Never call blocking `ll_managed_dict_lacks` (`ll_dict_probe_locked` -> `PyCriticalSection_Begin`) while
            # a loop-scoped `ObjectLock`/`ArrayBuf`/`ArrayCache` lock slot exists on this frame: deopt cleanly first.
            guards.must(valid, state)
            keys = b.load(b.copy(id(op.cls) + _OBJ.heaptype_cached_keys_offset), ty=Ty.L)
            keys_version = b.load_u32(b.add(keys, _OBJ.dictkeys_version_offset), atomic='relaxed')
            guards.must(b.cmp('ceqw', keys_version, op.keys_version, ty=Ty.W), state)
        else:
            inline_ok, slow_dict, done = mir.cont(), mir.cont(cold=True), mir.cont()
            b.jnz(valid, inline_ok, slow_dict)
            b.block(slow_dict, cold=True)
            lacks = check.not_none(b.call(
                lo.assets.helper('ll_managed_dict_lacks'),
                [(Ty.L, obj), (Ty.L, b.copy(id(op.attr))), (Ty.L, b.tid)],
                ty=Ty.W,
            ))
            guards.must(lacks, state)
            b.jmp(done)
            b.block(inline_ok)
            keys = b.load(b.copy(id(op.cls) + _OBJ.heaptype_cached_keys_offset), ty=Ty.L)
            keys_version = b.load_u32(b.add(keys, _OBJ.dictkeys_version_offset), atomic='relaxed')
            guards.must(b.cmp('ceqw', keys_version, op.keys_version, ty=Ty.W), state)
            b.jmp(done)
            b.block(done)
    else:
        guards.must(valid, state)
        keys = b.load(b.copy(id(op.cls) + _OBJ.heaptype_cached_keys_offset), ty=Ty.L)
        keys_version = b.load_u32(b.add(keys, _OBJ.dictkeys_version_offset), atomic='relaxed')
        guards.must(b.cmp('ceqw', keys_version, op.keys_version, ty=Ty.W), state)
    return None


@_guards.on(group='guards')
def _lower_load_field(lo: LowerRuleCtx, op: LoadField) -> LowerResult:
    return lo.fields.emit_load_field(op)


@_guards.on(group='guards')
def _lower_object_getattribute(lo: LowerRuleCtx, op: ObjectGetAttr) -> LowerResult:
    return lo.fields.emit_object_getattribute(op)


@_guards.on(group='guards')
def _lower_getattr_default(lo: LowerRuleCtx, op: GetAttrDefault) -> LowerResult:
    return lo.fields.emit_getattr_default(op)


@_guards.on(group='guards')
def _lower_guard_is(lo: LowerRuleCtx, op: GuardIs) -> LowerResult | None:
    obj = lo.mir.obj(op.args[0])
    lo.guards.must_recording(
        lo.mir.b.cmp('ceql', obj, id(op.obj), ty=Ty.W), op.args[0], obj, check.not_none(op.state))
    return None


@_guards.on(group='guards')
def _lower_guard_global(lo: LowerRuleCtx, op: GuardGlobal) -> LowerResult | None:
    if lo.deps.is_watched(op):
        return SKIP_OUT
    mir = lo.mir
    b = mir.b
    cell = lo.deps.body_cell[op]
    word = b.load(b.copy(cell + WATCHED_WORD), ty=Ty.L, op='ldarl')
    same = mir.cont()
    miss = lo.guards.leave(
        check.not_none(op.state),
        RefillSpec(id(op.globals), id(op.builtins), id(op.global_name), cell),
    )
    b.jnz(b.cmp('ceql', b.and_(word, -4), id(op.obj), ty=Ty.W), same, miss)
    b.block(same)
    return None


@_guards.on(group='guards')
def _lower_read_global(lo: LowerRuleCtx, op: ReadGlobal) -> LowerResult:
    return lo.fields.emit_read_global(op)


@_guards.on(group='guards')
def _lower_guard_function(lo: LowerRuleCtx, op: GuardFunction) -> LowerResult | None:
    mir = lo.mir
    guards = lo.guards
    b = mir.b
    state = check.not_none(op.state)
    if lo.deps.is_watched(op):
        if op in lo.deps.skip_mon_ops:
            return SKIP_OUT

        lay = entry_layout()
        vectorcall = b.load(b.copy(id(op.func) + lay.function_vectorcall_offset), ty=Ty.L, atomic='relaxed')
        if op.own:
            vc_ok, vc_ours = mir.cont(), mir.cont()
            b.jnz(b.cmp('ceql', vectorcall, lay.function_default_vectorcall_addr, ty=Ty.W), vc_ok, vc_ours)
            b.block(vc_ours)
            guards.must(b.cmp('ceql', vectorcall, lay.function_rt_vectorcall_addr, ty=Ty.W), state)
            b.jmp(vc_ok)
            b.block(vc_ok)
        else:
            guards.must(b.cmp('ceql', vectorcall, lay.function_default_vectorcall_addr, ty=Ty.W), state)

        emit_code_local_monitors_check(
            b,
            mir.cont,
            mir.tstate,
            id(op.code),
            lo.assets.helper('ll_code_local_monitors_active'),
            guards.leave(state),
        )
        return SKIP_OUT

    func_at = id(op.func)
    if not op.own:
        version = b.load_u32(b.copy(func_at + _OBJ.function_version_offset))
        guards.must(b.cmp('ceqw', version, op.version, ty=Ty.W), state)
    else:
        lay = entry_layout()
        guards.must(b.cmp(
            'ceql', b.load(b.copy(func_at + _OBJ.function_code_offset), ty=Ty.L), id(op.code), ty=Ty.W),
            state)
        guards.must(b.cmp(
            'ceql', b.load(b.copy(func_at + _OBJ.function_defaults_offset), ty=Ty.L),
            id(op.defaults) if op.defaults is not None else 0, ty=Ty.W), state)
        guards.must(b.cmp(
            'ceql', b.load(b.copy(func_at + _OBJ.function_kwdefaults_offset), ty=Ty.L),
            id(op.kwdefaults) if op.kwdefaults is not None else 0, ty=Ty.W), state)
        vectorcall = b.load(b.copy(func_at + lay.function_vectorcall_offset), ty=Ty.L, atomic='relaxed')
        ours, made_with = mir.cont(), mir.cont()
        b.jnz(b.cmp('ceql', vectorcall, lay.function_rt_vectorcall_addr, ty=Ty.W), ours, made_with)
        b.block(made_with)
        guards.must(b.cmp('ceql', vectorcall, lay.function_default_vectorcall_addr, ty=Ty.W), state)
        b.jmp(ours)
        b.block(ours)

    emit_code_local_monitors_check(
        b,
        mir.cont,
        mir.tstate,
        id(op.code),
        lo.assets.helper('ll_code_local_monitors_active'),
        guards.leave(state),
    )
    return None


@_guards.on(group='guards')
def _lower_guard_no_frame_object(lo: LowerRuleCtx, op: GuardNoFrameObject) -> LowerResult | None:
    if lo.callouts.frameless is None:
        mir = lo.mir
        b = mir.b
        frame_obj = b.load(b.add(b.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
        none = mir.cont()
        b.jnz_nonnull(frame_obj, lo.guards.leave(check.not_none(op.state)), none)
        b.block(none)
    return None


# 8. Iterators, generators, and virtual objects


_iters = RuleBuilder[LowerRuleCtx, LowerResult](name='lower_iters')


@_iters.on(group='iters')
def _lower_resumed(lo: LowerRuleCtx, op: Resumed) -> LowerResult:
    mir = lo.mir
    b = mir.b
    if lo.callouts.frameless is not None:
        return b.sr_null()
    out = b.sr_steal(b.load(check.not_none(mir.resumed_home), ty=Ty.L))
    if op.observed:
        lo.frames.left(op.depth, op, out)
    return out


@_iters.on(group='iters')
def _lower_get_iter(lo: LowerRuleCtx, op: GetIter) -> LowerResult:
    mir = lo.mir
    b = mir.b
    it = check.not_none(b.call(lo.assets.helper('PyObject_GetIter'), [(Ty.L, mir.obj(op.args[0]))], ty=Ty.L))
    ok = mir.cont()
    b.jnz_nonnull(it, ok, mir.oom())
    b.block(ok)
    return b.sr_steal(it)


@_iters.on(group='iters')
def _lower_iter_item(lo: LowerRuleCtx, op: IterItem) -> LowerResult:
    return lo.mir.b.load(check.not_none(lo.mir.iter_home), ty=Ty.L)


@_iters.on(group='iters')
def _lower_enum_idx(lo: LowerRuleCtx, op: EnumIdx) -> LowerResult:
    return lo.mir.b.load(check.not_none(lo.mir.viter.enum_idx_home), ty=Ty.L)


@_iters.on(group='iters')
def _lower_dict_iter_val(lo: LowerRuleCtx, op: DictIterVal) -> LowerResult:
    return lo.mir.b.load(check.not_none(lo.mir.viter.dict_val_home), ty=Ty.L)


@_iters.on(group='iters')
def _lower_zip_val(lo: LowerRuleCtx, op: ZipVal) -> LowerResult:
    return lo.mir.b.load(
        lo.mir.viter.zip_val_homes[op.index],
        ty=Ty.D if op.rep is Rep.FLOAT else Ty.L,
    )


@_iters.on(group='iters')
def _lower_range_idx(lo: LowerRuleCtx, op: RangeIdx) -> LowerResult:
    return lo.mir.b.load(check.not_none(lo.mir.viter.range_idx_home), ty=Ty.L)


@_iters.on(group='iters')
def _lower_float_iter_val(lo: LowerRuleCtx, op: FloatIterVal) -> LowerResult:
    return lo.mir.b.load(check.not_none(lo.mir.viter.float_iter_home), ty=Ty.D)


_virtuals = RuleBuilder[LowerRuleCtx, LowerResult](name='lower_virtuals')


@_virtuals.on(group='virtuals')
def _lower_virtual_noop(
        lo: LowerRuleCtx,
        op: (
            VirtualTuple |
            VirtualList |
            VirtualDict |
            VirtualEmptyDict |
            VirtualBoundMethod |
            VirtualFunc |
            VirtualRecord
        ),
) -> LowerResult:
    return SKIP_OUT


@_virtuals.on(group='virtuals')
def _lower_virtual_seq_iter(lo: LowerRuleCtx, op: VirtualSeqIter) -> LowerResult:
    mir = lo.mir
    b = mir.b
    vidx = mir.viter.idx[op]
    if is_raw_int_list_val(op.args[0]):
        if op.reverse:
            sz = b.load(b.add(mir.val(op.args[0]), 8), ty=Ty.L)
            b.store(b.sub(sz, 1), vidx, ty=Ty.L)
        else:
            b.store(MirConst(0), vidx, ty=Ty.L)
        return lo.assets.const(None)

    if op.sliced:
        vend = mir.viter.end[op]
        size_off = _OBJ.unicode_length_offset if op.kind is str else _OBJ.var_size_offset
        sz = b.load(b.add(mir.obj(op.args[0]), size_off), ty=Ty.L, atomic='relaxed')

        if op.none_mask & 1:
            b.store(MirConst(0), vidx, ty=Ty.L)
        else:
            sl_start = mir.val(op.args[1])
            b.store(sl_start, vidx, ty=Ty.L)
            neg_s, pos_s, s_done = mir.cont(), mir.cont(), mir.cont()
            b.jnz(b.cmp('csltl', sl_start, 0, ty=Ty.W), neg_s, pos_s)
            b.block(neg_s)
            adj_s = b.add(sl_start, sz)
            b.store(adj_s, vidx, ty=Ty.L)
            s_zero = mir.cont()
            b.jnz(b.cmp('csltl', adj_s, 0, ty=Ty.W), s_zero, s_done)
            b.block(s_zero)
            b.store(MirConst(0), vidx, ty=Ty.L)
            b.jmp(s_done)
            b.block(pos_s)
            s_cap = mir.cont()
            b.jnz(b.cmp('csgtl', sl_start, sz, ty=Ty.W), s_cap, s_done)
            b.block(s_cap)
            b.store(sz, vidx, ty=Ty.L)
            b.jmp(s_done)
            b.block(s_done)

        if op.none_mask & 2:
            b.store(sz, vend, ty=Ty.L)
        else:
            sl_stop = mir.val(op.args[2])
            b.store(sl_stop, vend, ty=Ty.L)
            neg_e, pos_e, e_done = mir.cont(), mir.cont(), mir.cont()
            b.jnz(b.cmp('csltl', sl_stop, 0, ty=Ty.W), neg_e, pos_e)
            b.block(neg_e)
            adj_e = b.add(sl_stop, sz)
            b.store(adj_e, vend, ty=Ty.L)
            e_zero = mir.cont()
            b.jnz(b.cmp('csltl', adj_e, 0, ty=Ty.W), e_zero, e_done)
            b.block(e_zero)
            b.store(MirConst(0), vend, ty=Ty.L)
            b.jmp(e_done)
            b.block(pos_e)
            e_cap = mir.cont()
            b.jnz(b.cmp('csgtl', sl_stop, sz, ty=Ty.W), e_cap, e_done)
            b.block(e_cap)
            b.store(sz, vend, ty=Ty.L)
            b.jmp(e_done)
            b.block(e_done)

    elif op.reverse:
        size_off = _OBJ.unicode_length_offset if op.kind is str else _OBJ.var_size_offset
        sz = b.load(b.add(mir.obj(op.args[0]), size_off), ty=Ty.L, atomic='relaxed')
        b.store(b.sub(sz, 1), vidx, ty=Ty.L)

    else:
        b.store(MirConst(0), vidx, ty=Ty.L)

    return mir.val(op.args[0])


@_virtuals.on(group='virtuals')
def _lower_virtual_enum_iter(lo: LowerRuleCtx, op: VirtualEnumIter) -> LowerResult:
    lo.mir.b.store(MirConst(0), lo.mir.viter.idx[op], ty=Ty.L)
    return lo.mir.val(op.args[0])


@_virtuals.on(group='virtuals')
def _lower_virtual_tuple_iter(lo: LowerRuleCtx, op: VirtualTupleIter) -> LowerResult:
    init_idx = len(op.args) - 1 if op.reverse else 0
    lo.mir.b.store(MirConst(init_idx), lo.mir.viter.idx[op], ty=Ty.L)
    return lo.assets.const(None)


@_virtuals.on(group='virtuals')
def _lower_virtual_zip_iter(lo: LowerRuleCtx, op: VirtualZipIter) -> LowerResult:
    mir = lo.mir
    b = mir.b
    b.store(MirConst(0), mir.viter.idx[op], ty=Ty.L)
    for j, (k, a) in enumerate(zip(op.kinds, op.args)):
        if k is not range:
            continue
        s_home, st_home, l_home = mir.viter.zip_range[(op, j)]
        if isinstance(a, Const) and type(a.obj) is range:
            r = a.obj
            if r.step != 0 and is_s59_int(r.start) and is_s59_int(r.stop) and is_s59_int(r.step):
                rlen = len(r)
                rend = r.start + (rlen - 1) * r.step if rlen > 0 else r.start
                if is_s59_int(rlen) and is_s59_int(rend):
                    b.store(MirConst(r.start), s_home, ty=Ty.L)
                    b.store(MirConst(r.step), st_home, ty=Ty.L)
                    b.store(MirConst(rlen), l_home, ty=Ty.L)
                    continue
        rc = check.not_none(b.call(
            lo.assets.helper('ll_range_unpack'),
            [(Ty.L, mir.obj(a)), (Ty.L, mir.scratch)],
            ty=Ty.W,
        ))
        ok_r, bad_r, done_r = mir.cont(), mir.cont(cold=True), mir.cont()
        b.jnz(rc, ok_r, bad_r)
        b.block(ok_r)
        b.store(b.load(mir.scratch, ty=Ty.L), s_home, ty=Ty.L)
        b.store(b.load(b.add(mir.scratch, 8), ty=Ty.L), st_home, ty=Ty.L)
        b.store(b.load(b.add(mir.scratch, 16), ty=Ty.L), l_home, ty=Ty.L)
        b.jmp(done_r)
        b.block(bad_r, cold=True)
        b.store(MirConst(-1), l_home, ty=Ty.L)
        b.jmp(done_r)
        b.block(done_r)
    return lo.assets.const(None)


@_virtuals.on(group='virtuals')
def _lower_virtual_range_iter(lo: LowerRuleCtx, op: VirtualRangeIter) -> LowerResult:
    return emit_virtual_range_iter(lo.mir, lo.assets, lo.guards, op)


@_virtuals.on(group='virtuals')
def _lower_virtual_dict_iter(lo: LowerRuleCtx, op: VirtualDictIter) -> LowerResult:
    mir = lo.mir
    b = mir.b
    d_obj = mir.obj(op.args[0])
    used = b.load(b.add(d_obj, _OBJ.dict_used_offset), ty=Ty.L)
    b.store(MirConst(0), mir.viter.dict_pos[op], ty=Ty.L)
    b.store(used, mir.viter.dict_used[op], ty=Ty.L)
    b.store(used, mir.viter.dict_rem[op], ty=Ty.L)
    return SKIP_OUT


@_virtuals.on(group='virtuals')
def _lower_virtual_set_iter(lo: LowerRuleCtx, op: VirtualSetIter) -> LowerResult:
    mir = lo.mir
    b = mir.b
    s_obj = mir.obj(op.args[0])
    used = b.load(b.add(s_obj, _OBJ.set_used_offset), ty=Ty.L)
    b.store(MirConst(0), mir.viter.set_pos[op], ty=Ty.L)
    b.store(used, mir.viter.set_used[op], ty=Ty.L)
    b.store(used, mir.viter.set_rem[op], ty=Ty.L)
    return SKIP_OUT


# 9. Generic fallback op


_generic = RuleBuilder[LowerRuleCtx, LowerResult](name='lower_generic')


@_generic.on(group='generic')
def _lower_generic(lo: LowerRuleCtx, op: Generic) -> LowerResult | None:
    return lo.generic.emit_generic(op)


# Public composable RuleSets & cached lock-free dispatch table


LOCAL_LOWER_RULES: RuleSet[LowerRuleCtx, LowerResult] = _locals.build()
CONST_LOWER_RULES: RuleSet[LowerRuleCtx, LowerResult] = _consts.build()
REF_LOWER_RULES: RuleSet[LowerRuleCtx, LowerResult] = _refs.build()
BOX_LOWER_RULES: RuleSet[LowerRuleCtx, LowerResult] = _box.build()
ARITH_LOWER_RULES: RuleSet[LowerRuleCtx, LowerResult] = _arith.build()
BOOL_LOWER_RULES: RuleSet[LowerRuleCtx, LowerResult] = _bools.build()
GUARD_LOWER_RULES: RuleSet[LowerRuleCtx, LowerResult] = _guards.build()
ITER_LOWER_RULES: RuleSet[LowerRuleCtx, LowerResult] = _iters.build()
VIRTUAL_LOWER_RULES: RuleSet[LowerRuleCtx, LowerResult] = _virtuals.build()
GENERIC_LOWER_RULES: RuleSet[LowerRuleCtx, LowerResult] = _generic.build()


def default_core_lower_rules() -> RuleSet[LowerRuleCtx, LowerResult]:
    """Return the immutable `RuleSet` covering all 59 core HIR ops owned by `Lowerer`."""

    return RuleSet.of(
        *LOCAL_LOWER_RULES.rules,
        *CONST_LOWER_RULES.rules,
        *REF_LOWER_RULES.rules,
        *BOX_LOWER_RULES.rules,
        *ARITH_LOWER_RULES.rules,
        *BOOL_LOWER_RULES.rules,
        *GUARD_LOWER_RULES.rules,
        *ITER_LOWER_RULES.rules,
        *VIRTUAL_LOWER_RULES.rules,
        *GENERIC_LOWER_RULES.rules,
        name='lower_core',
    )


default_core_lower_matcher: ta.Callable[[], CompiledMatcher[LowerRuleCtx, LowerResult]] = define_matcher(
    default_core_lower_rules,
    module=__name__,
)


def default_lower_rules() -> RuleSet[LowerRuleCtx, LowerResult]:
    """Return a unified immutable `RuleSet` combining all `@lowers(...)` rules and all 59 core lowering rules."""

    rb = RuleBuilder[LowerRuleCtx, LowerResult](name='lower_registered')
    for cls, rule in RULES.items():
        rb.dispatch(cls, rule, name=f'lowers_{cls.__name__}', group='registered')
    return rb.build() + default_core_lower_rules()


_TABLE_LOCK = threading.Lock()
_TABLE_VER: int = -1
_TABLE_CACHE: ta.Mapping[type, ta.Callable[[LowerRuleCtx, ta.Any], LowerResult | None]] = frozendict()


def default_lower_table() -> ta.Mapping[type, ta.Callable[[LowerRuleCtx, ta.Any], LowerResult | None]]:
    """
    Return the unified, lock-free `frozendict` dispatch table covering both `@lowers(...)` rules and all 59 core
    lowering rules. Automatically refreshes if an external module (such as `recording.py`) registers a new `@lowers`
    rule after initial import.
    """

    global _TABLE_VER, _TABLE_CACHE
    ver = rules_version()
    if _TABLE_VER == ver and _TABLE_CACHE:
        return _TABLE_CACHE
    with _TABLE_LOCK:
        ver = rules_version()
        if _TABLE_VER == ver and _TABLE_CACHE:
            return _TABLE_CACHE
        core = default_core_lower_matcher().table
        merged: dict[type, ta.Callable[[LowerRuleCtx, ta.Any], LowerResult | None]] = dict(RULES)
        for cls, fn in core.items():
            check.state(cls not in merged, f'Duplicate lowering rule for {cls.__name__}')
            merged[cls] = fn
        _TABLE_CACHE = frozendict(merged)
        _TABLE_VER = ver
        return _TABLE_CACHE
