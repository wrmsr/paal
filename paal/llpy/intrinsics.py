"""Typed IR value helpers and intrinsic call lowering (`load_*`, `store_*`, refcounts, atomics, mutexes) for `llpy`."""
import ast
import types
import typing as ta

from .. import _rt
from ..cpy.ops import Decref
from ..cpy.ops import Incref
from ..cpy.ops import SrAsObjBorrow
from ..cpy.ops import SrAsObjSteal
from ..cpy.ops import SrBorrow
from ..cpy.ops import SrClose
from ..cpy.ops import SrDup
from ..cpy.ops import SrNew
from ..cpy.ops import SrSteal
from ..cpy.ops import SrTryNewCompare
from ..cpy.ops import SrTryNewCompareStrong
from ..cpy.ops import SrXClose
from ..mir.nodes import Const
from ..mir.nodes import Ty
from ..mir.nodes import Value
from ..utils import dataclasses as dc
from .astcache import _pin_cstr
from .astcache import _resolve_c_symbol
from .types import MTYPES
from .types import MType


if ta.TYPE_CHECKING:
    from .lowering import _Compiler


##
# Typed IR value wrapper & helpers


@dc.dataclass(frozen=True, slots=True)
class Val:
    v: Value
    mt: MType
    cval: int | float | bool | None = None


_LOAD_INTRINSICS: ta.Mapping[str, MType] = frozendict({
    'load_i64': MTYPES['i64'],
    'load_u64': MTYPES['u64'],
    'load_i32': MTYPES['i32'],
    'load_u32': MTYPES['u32'],
    'load_i16': MTYPES['i16'],
    'load_u16': MTYPES['u16'],
    'load_i8': MTYPES['i8'],
    'load_u8': MTYPES['u8'],
    'load_f32': MTYPES['f32'],
    'load_f64': MTYPES['f64'],
    'load_ptr': MTYPES['ptr'],
    'load_sr': MTYPES['sr'],
})

_ATOMIC_LOAD_RELAXED_INTRINSICS: ta.Mapping[str, MType] = frozendict({
    'atomic_load_i8_relaxed': MTYPES['i8'],
    'atomic_load_u8_relaxed': MTYPES['u8'],
    'atomic_load_i16_relaxed': MTYPES['i16'],
    'atomic_load_i32_relaxed': MTYPES['i32'],
    'atomic_load_u32_relaxed': MTYPES['u32'],
    'atomic_load_u64_relaxed': MTYPES['u64'],
    'atomic_load_i64_relaxed': MTYPES['i64'],
    'atomic_load_ptr_relaxed': MTYPES['ptr'],
})

_ATOMIC_STORE_RELAXED_INTRINSICS: ta.Mapping[str, MType] = frozendict({
    'atomic_store_i8_relaxed': MTYPES['i8'],
    'atomic_store_u8_relaxed': MTYPES['u8'],
    'atomic_store_i16_relaxed': MTYPES['i16'],
    'atomic_store_i32_relaxed': MTYPES['i32'],
    'atomic_store_u32_relaxed': MTYPES['u32'],
    'atomic_store_u64_relaxed': MTYPES['u64'],
    'atomic_store_i64_relaxed': MTYPES['i64'],
    'atomic_store_ptr_relaxed': MTYPES['ptr'],
})

_STORE_INTRINSICS: ta.Mapping[str, MType] = frozendict({
    'store_i64': MTYPES['i64'],
    'store_u64': MTYPES['u64'],
    'store_i32': MTYPES['i32'],
    'store_u32': MTYPES['u32'],
    'store_i16': MTYPES['i16'],
    'store_u16': MTYPES['u16'],
    'store_i8': MTYPES['i8'],
    'store_u8': MTYPES['u8'],
    'store_f32': MTYPES['f32'],
    'store_f64': MTYPES['f64'],
    'store_ptr': MTYPES['ptr'],
    'store_sr': MTYPES['sr'],
})

_I64 = MTYPES['i64']
_U64 = MTYPES['u64']
_I32 = MTYPES['i32']
_U32 = MTYPES['u32']
_F64 = MTYPES['f64']
_PTR = MTYPES['ptr']
_SR = MTYPES['sr']
_BOOL = MTYPES['bool_']
_VOID = MTYPES['void']


def _ty(mt: MType) -> Ty:
    if mt.ty is None:
        raise TypeError(f'expected value type, got {mt.name}')
    return mt.ty


def _is_int(mt: MType) -> bool:
    return mt.ty in (Ty.W, Ty.L) and not mt.is_float


def _mask_const(val: int, mt: MType) -> int:
    if mt.bits == 1:
        return 1 if val else 0
    mask = (1 << mt.bits) - 1
    u = val & mask
    if mt.signed and (u & (1 << (mt.bits - 1))):
        return u - (1 << mt.bits)
    return u


def _cmp_mnemonic(op: ast.cmpop, mt: MType) -> str:
    if mt.is_float:
        tbl: dict[type[ast.cmpop], str] = {
            ast.Eq: 'ceqd',
            ast.NotEq: 'cned',
            ast.Lt: 'cltd',
            ast.LtE: 'cled',
            ast.Gt: 'cgtd',
            ast.GtE: 'cged',
        }
        return tbl[type(op)]

    suf = 'l' if mt.ty is Ty.L else 'w'
    if isinstance(op, ast.Eq):
        return f'ceq{suf}'
    if isinstance(op, ast.NotEq):
        return f'cne{suf}'
    sign = 's' if mt.signed else 'u'
    if isinstance(op, ast.Lt):
        return f'c{sign}lt{suf}'
    if isinstance(op, ast.LtE):
        return f'c{sign}le{suf}'
    if isinstance(op, ast.Gt):
        return f'c{sign}gt{suf}'
    if isinstance(op, ast.GtE):
        return f'c{sign}ge{suf}'
    raise TypeError(f'unsupported compare op: {op!r}')


##
# Intrinsic call lowerers


def try_eval_mem_intrinsic(cc: _Compiler, name: str, args: list[ast.expr]) -> Val | None:
    if name in _LOAD_INTRINSICS:
        mt = _LOAD_INTRINSICS[name]
        addr = cc.addr_arg(args)
        return Val(cc.b.load(addr, ty=_ty(mt), op=mt.load_op), mt)

    if name in _ATOMIC_LOAD_RELAXED_INTRINSICS:
        mt = _ATOMIC_LOAD_RELAXED_INTRINSICS[name]
        addr = cc.addr_arg(args)
        return Val(cc.b.load(addr, ty=_ty(mt), op=mt.load_op, atomic='relaxed'), mt)

    if name in _ATOMIC_STORE_RELAXED_INTRINSICS:
        mt = _ATOMIC_STORE_RELAXED_INTRINSICS[name]
        addr, val = _store_args(cc, name, args, mt)
        cc.b.store(val.v, addr, ty=_ty(mt), op=mt.store_op, atomic='relaxed')
        return Val(Const(0), _VOID)

    if name in _STORE_INTRINSICS:
        mt = _STORE_INTRINSICS[name]
        addr, val = _store_args(cc, name, args, mt)
        cc.b.store(val.v, addr, ty=_ty(mt), op=mt.store_op)
        return Val(Const(0), _VOID)

    if name == 'stack_alloc':
        sz = cc.eval_expr(args[0])
        if not isinstance(sz.cval, int):
            raise TypeError('stack_alloc size must be a compile-time constant int')
        return Val(cc.hoist_alloc8(int(sz.cval)), _PTR)

    if name == 'cstr':
        if not (
                len(args) == 1 and
                isinstance(args[0], ast.Constant) and
                isinstance(args[0].value, str)
        ):
            raise TypeError('cstr expects a string literal')

        a = _pin_cstr(args[0].value)
        return Val(Const(a), _PTR, a)

    if name == 'f64_bits':
        v = cc.cast_val(cc.eval_expr(args[0]), _F64)
        return Val(cc.b.bits(v.v), _U64)

    if name == 'f64_from_bits':
        v = cc.cast_val(cc.eval_expr(args[0]), _U64)
        return Val(cc.b.from_bits(v.v), _F64)

    if name == 'call_ptr':
        fn_val = cc.cast_val(cc.eval_expr(args[0]), _PTR)
        ret_mt = cc.resolve_mtype(args[1], cc.current_ns())
        arg_pairs: list[tuple[Ty, Value]] = []
        for arg_node in args[2:]:
            if not isinstance(arg_node, ast.Tuple) or len(arg_node.elts) != 2:
                raise TypeError('call_ptr args must be (mtype, expr) tuples')
            amt = cc.resolve_mtype(arg_node.elts[0], cc.current_ns())
            av = cc.cast_val(cc.eval_expr(arg_node.elts[1]), amt)
            arg_pairs.append((_ty(amt), av.v))

        res = cc.b.call(fn_val.v, arg_pairs, ty=ret_mt.ty)
        return Val(res if res is not None else Const(0), ret_mt)

    if name == 'stub_call':
        ok, target_fn = cc.try_const_obj(args[0])
        if not (ok and isinstance(target_fn, types.FunctionType)):
            raise TypeError('stub_call first argument must be a @mir_fn function')
        return cc.emit_stub_call(target_fn, args[1:])

    return None


def _store_args(cc: _Compiler, name: str, args: list[ast.expr], mt: MType) -> tuple[Value, Val]:
    if len(args) == 2:
        addr = cc.cast_val(cc.eval_expr(args[0]), _PTR).v
        val = cc.cast_val(cc.eval_expr(args[1]), mt)
        return addr, val

    if len(args) == 3:
        base = cc.cast_val(cc.eval_expr(args[0]), _PTR).v
        off = cc.cast_val(cc.eval_expr(args[1]), _I64)
        addr = cc.add_off(base, off)
        val = cc.cast_val(cc.eval_expr(args[2]), mt)
        return addr, val

    raise TypeError(f'{name} expects 2 or 3 args')


def try_eval_refcount_intrinsic(cc: _Compiler, name: str, args: list[ast.expr]) -> Val | None:
    if name == 'incref':
        obj = cc.cast_val(cc.eval_expr(args[0]), _PTR)
        tid = cc.cast_val(cc.eval_expr(args[1]), _U64)
        cc.b.emit(Incref(None, (obj.v, tid.v)))
        return Val(Const(0), _VOID)

    if name == 'decref':
        obj = cc.cast_val(cc.eval_expr(args[0]), _PTR)
        tid = cc.cast_val(cc.eval_expr(args[1]), _U64)
        cc.b.emit(Decref(None, (obj.v, tid.v)))
        return Val(Const(0), _VOID)

    if name == 'sr_new':
        obj = cc.cast_val(cc.eval_expr(args[0]), _PTR)
        tid = cc.cast_val(cc.eval_expr(args[1]), _U64)
        d = cc.b.tmp()
        cc.b.emit(SrNew(d, (obj.v, tid.v)))
        return Val(d, _SR)

    if name == 'sr_dup':
        ref = cc.cast_val(cc.eval_expr(args[0]), _SR)
        tid = cc.cast_val(cc.eval_expr(args[1]), _U64)
        d = cc.b.tmp()
        cc.b.emit(SrDup(d, (ref.v, tid.v)))
        return Val(d, _SR)

    if name == 'sr_steal':
        obj = cc.cast_val(cc.eval_expr(args[0]), _PTR)
        d = cc.b.tmp()
        cc.b.emit(SrSteal(d, (obj.v,)))
        return Val(d, _SR)

    if name == 'sr_borrow':
        ref = cc.cast_val(cc.eval_expr(args[0]), _SR)
        d = cc.b.tmp()
        cc.b.emit(SrBorrow(d, (ref.v,)))
        return Val(d, _SR)

    if name == 'sr_as_obj_borrow':
        ref = cc.cast_val(cc.eval_expr(args[0]), _SR)
        d = cc.b.tmp()
        cc.b.emit(SrAsObjBorrow(d, (ref.v,)))
        return Val(d, _PTR)

    if name == 'sr_as_obj_steal':
        ref = cc.cast_val(cc.eval_expr(args[0]), _SR)
        tid = cc.cast_val(cc.eval_expr(args[1]), _U64)
        d = cc.b.tmp()
        cc.b.emit(SrAsObjSteal(d, (ref.v, tid.v)))
        return Val(d, _PTR)

    if name == 'sr_close':
        ref = cc.cast_val(cc.eval_expr(args[0]), _SR)
        tid = cc.cast_val(cc.eval_expr(args[1]), _U64)
        cc.b.emit(SrClose(None, (ref.v, tid.v)))
        return Val(Const(0), _VOID)

    if name == 'sr_xclose':
        ref = cc.cast_val(cc.eval_expr(args[0]), _SR)
        tid = cc.cast_val(cc.eval_expr(args[1]), _U64)
        cc.b.emit(SrXClose(None, (ref.v, tid.v)))
        return Val(Const(0), _VOID)

    if name == 'sr_try_new_compare':
        src = cc.cast_val(cc.eval_expr(args[0]), _PTR)
        obj = cc.cast_val(cc.eval_expr(args[1]), _PTR)
        tid = cc.cast_val(cc.eval_expr(args[2]), _U64)
        d = cc.b.tmp()
        cc.b.emit(SrTryNewCompare(d, (src.v, obj.v, tid.v)))
        return Val(d, _SR)

    if name == 'sr_try_new_compare_strong':
        src = cc.cast_val(cc.eval_expr(args[0]), _PTR)
        obj = cc.cast_val(cc.eval_expr(args[1]), _PTR)
        tid = cc.cast_val(cc.eval_expr(args[2]), _U64)
        owner = cc.cast_val(cc.eval_expr(args[3]), _PTR).v if len(args) > 3 else Const(0)
        d = cc.b.tmp()
        cc.b.emit(SrTryNewCompareStrong(d, (src.v, obj.v, tid.v, owner)))
        return Val(d, _PTR)

    return None


def try_eval_atomic_intrinsic(cc: _Compiler, name: str, args: list[ast.expr]) -> Val | None:
    if name == 'atomic_load_ptr_acquire':
        addr = cc.cast_val(cc.eval_expr(args[0]), _PTR).v
        return Val(cc.b.load(addr, ty=Ty.L, op='ldarl'), _PTR)

    if name == 'atomic_store_ptr_release':
        addr = cc.cast_val(cc.eval_expr(args[0]), _PTR).v
        pv = cc.cast_val(cc.eval_expr(args[1]), _PTR).v
        cc.b.store(pv, addr, ty=Ty.L, op='stlrl')
        return Val(Const(0), _VOID)

    if name == 'atomic_load_u64_acquire':
        addr = cc.cast_val(cc.eval_expr(args[0]), _PTR).v
        return Val(cc.b.load(addr, ty=Ty.L, op='ldarl'), _U64)

    if name == 'atomic_store_u64_release':
        addr = cc.cast_val(cc.eval_expr(args[0]), _PTR).v
        uv = cc.cast_val(cc.eval_expr(args[1]), _U64).v
        cc.b.store(uv, addr, ty=Ty.L, op='stlrl')
        return Val(Const(0), _VOID)

    if name == 'atomic_store_u8_release':
        addr = cc.cast_val(cc.eval_expr(args[0]), _PTR).v
        uv = cc.cast_val(cc.eval_expr(args[1]), MTYPES['u8']).v
        cc.b.store(uv, addr, ty=Ty.W, op='stlrb')
        return Val(Const(0), _VOID)

    if name == 'casb':
        addr = cc.cast_val(cc.eval_expr(args[0]), _PTR).v
        exp = cc.eval_expr(args[1])
        des = cc.eval_expr(args[2])
        if not (isinstance(exp.cval, int) and isinstance(des.cval, int)):
            raise TypeError('casb expected and desired must be compile-time integer constants')
        return Val(cc.b.casb(addr, int(exp.cval), int(des.cval)), _BOOL)

    if name == 'mutex_trylock':
        if isinstance(args[0], ast.BinOp):
            raise TypeError(
                'mutex_trylock takes the PyObject* directly (ob_mutex_offset is added automatically)',
            )
        mobj = cc.cast_val(cc.eval_expr(args[0]), _PTR).v
        moff = _rt.get_ll_layout()['ob_mutex_offset']
        maddr = cc.b.add(mobj, moff) if moff else mobj
        return Val(cc.b.casb(maddr, 0, 1), _BOOL)

    if name == 'mutex_unlock':
        if isinstance(args[0], ast.BinOp):
            raise TypeError(
                'mutex_unlock takes the PyObject* directly (ob_mutex_offset is added automatically)',
            )
        mobj = cc.cast_val(cc.eval_expr(args[0]), _PTR).v
        moff = _rt.get_ll_layout()['ob_mutex_offset']
        maddr = cc.b.add(mobj, moff) if moff else mobj
        unlocked = cc.b.casb(maddr, 1, 0)
        slow_lbl = cc.new_label('munlock_slow')
        done_lbl = cc.new_label('munlock_done')
        cc.b.jnz(unlocked, done_lbl, slow_lbl)
        cc.enter_cold()
        cc.open(slow_lbl)
        cc.b.call(Const(_resolve_c_symbol('PyMutex_Unlock', cc.syms)), [(Ty.L, maddr)], ty=None)
        cc.b.jmp(done_lbl)
        cc.leave_cold()
        cc.open(done_lbl)
        return Val(Const(0), _VOID)

    return None
