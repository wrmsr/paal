"""
Typed-Python AST -> SSA MIR compiler (`x/mircc/compiler.py`).

Parses Python function ASTs once and lowers them directly into `paal.mir.Function` SSA IR (or inline into an existing
`FunctionBuilder`), with:
  - Structured SSA construction (`if`/`elif`/`else`, `while`/`break`/`continue`, early `return`, short-circuit
    `and`/`or`, ternary `a if c else b`) producing valid `ssa_input=True` QBE IL with minimal `Phi` nodes.
  - Compile-time constant propagation & dead-branch elimination for `spec={...}` parameters and module globals.
  - Zero-cost typed `CStruct` field & inline-array indexing (`obj.ob_size`, `tup.ob_item[i]`, `keys.dk_version = 0`).
  - Hoisted entry-block `stack_alloc(size)` (`alloc8`), `@mir_inline` helper inlining, `@cold` / `unlikely(cond)`
    branch placement, `cpy.*` / `rt.*` calls, indirect function-pointer calls (`call_ptr`), and `paal/cpy` refcount
    macros (`incref`, `decref`, `sr_new`, `sr_close`, `sr_as_obj_steal`, ...).
"""
import ast
import ctypes
import dataclasses as dc
import functools
import inspect
import textwrap
import threading
import types
import typing as ta

from paal import _rt
from paal.cpy.ops import Decref
from paal.cpy.ops import Incref
from paal.cpy.ops import SrAsObjBorrow
from paal.cpy.ops import SrAsObjSteal
from paal.cpy.ops import SrBorrow
from paal.cpy.ops import SrClose
from paal.cpy.ops import SrDup
from paal.cpy.ops import SrNew
from paal.cpy.ops import SrSteal
from paal.cpy.ops import SrXClose
from paal.cpy.pipeline import legalize
from paal.mir.backend import assemble
from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import Alloc
from paal.mir.nodes import Block
from paal.mir.nodes import Call
from paal.mir.nodes import Const
from paal.mir.nodes import Conv
from paal.mir.nodes import Copy
from paal.mir.nodes import Function
from paal.mir.nodes import Jmp
from paal.mir.nodes import Jnz
from paal.mir.nodes import Phi
from paal.mir.nodes import Temp
from paal.mir.nodes import Ty
from paal.mir.nodes import Value
from paal.mir.nodes import Arg
from paal.symbols import SymbolTable
from paal.symbols import cpython_symbol_addr
from paal.targets import get_native_target

from .types import ArrayField
from .types import C_SIGS
from .types import CStruct
from .types import Field
from .types import MTYPES
from .types import MType
from .types import RT_SIGS
from .types import bool_
from .types import f64
from .types import i8
from .types import i16
from .types import i32
from .types import i64
from .types import ptr
from .types import sr
from .types import u8
from .types import u16
from .types import u32
from .types import u64
from .types import void


_FLOAT_FVAL_OFFSET = _rt.get_float_layout()['fval_offset']
_PINNED_FLOATS: dict[int, float] = {}


def _pin_float(val: float) -> int:
    import struct
    bits = struct.unpack('<q', struct.pack('<d', val))[0]
    obj = _PINNED_FLOATS.get(bits)
    if obj is None:
        obj = float(val)
        _PINNED_FLOATS[bits] = obj
    return id(obj) + _FLOAT_FVAL_OFFSET


@functools.cache
def _parse_fn(fn: types.FunctionType) -> ast.FunctionDef:
    src = textwrap.dedent(inspect.getsource(fn))
    mod = ast.parse(src)
    if len(mod.body) != 1 or not isinstance(mod.body[0], ast.FunctionDef):
        raise ValueError(f'expected a single function definition for {fn!r}')
    return mod.body[0]


def _assigned_names(stmts: list[ast.stmt]) -> list[str]:
    seen: list[str] = []
    seen_set: set[str] = set()

    def add(name: str) -> None:
        if name not in seen_set:
            seen_set.add(name)
            seen.append(name)

    def walk(nodes: list[ast.stmt]) -> None:
        for s in nodes:
            if isinstance(s, ast.Assign):
                for t in s.targets:
                    if isinstance(t, ast.Name):
                        add(t.id)
            elif isinstance(s, ast.AnnAssign):
                if isinstance(s.target, ast.Name) and s.value is not None:
                    add(s.target.id)
            elif isinstance(s, ast.AugAssign):
                if isinstance(s.target, ast.Name):
                    add(s.target.id)
            elif isinstance(s, ast.If):
                walk(s.body)
                walk(s.orelse)
            elif isinstance(s, ast.While):
                walk(s.body)
                walk(s.orelse)

    walk(stmts)
    return seen


def _resolve_symbol(name: str, syms: ta.Mapping[str, int]) -> int:
    if name in syms:
        return syms[name]
    try:
        return cpython_symbol_addr(name)
    except AttributeError:
        # Fallback to process-wide C library image (e.g. memcmp/memcpy/pow on Darwin/Linux)
        sym = getattr(ctypes.CDLL(None), name)
        addr = ctypes.cast(sym, ctypes.c_void_p).value
        if addr is None:
            raise AttributeError(f'symbol {name!r} resolved to NULL') from None
        return addr


##
# Typed IR value wrapper


@dc.dataclass(frozen=True)
class Val:
    v: Value
    mt: MType
    cval: int | float | bool | None = None  # compile-time constant if statically known


_LOAD_INTRINSICS: dict[str, MType] = {
    'load_i64': i64,
    'load_u64': u64,
    'load_i32': i32,
    'load_u32': u32,
    'load_i16': i16,
    'load_u16': u16,
    'load_i8': i8,
    'load_u8': u8,
    'load_f64': f64,
    'load_ptr': ptr,
    'load_sr': sr,
}

_STORE_INTRINSICS: dict[str, MType] = {
    'store_i64': i64,
    'store_u64': u64,
    'store_i32': i32,
    'store_u32': u32,
    'store_i16': i16,
    'store_u16': u16,
    'store_i8': i8,
    'store_u8': u8,
    'store_f64': f64,
    'store_ptr': ptr,
    'store_sr': sr,
}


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
        tbl = {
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
# Loop & return context frames


@dc.dataclass()
class _LoopCtx:
    hdr_label: str
    exit_label: str
    cont_edges: list[tuple[str, dict[str, Val]]]
    break_edges: list[tuple[str, dict[str, Val]]]


@dc.dataclass()
class _FnCtx:
    ret_mt: MType
    inline_exit: str | None  # None for top-level function (`ret`), else jump target for inlined call
    inline_returns: list[tuple[str, Val | None]]
    ns: dict[str, ta.Any]
    declared: dict[str, MType]


def _scan_declared_types(
        stmts: list[ast.stmt],
        resolve: ta.Callable[[ast.expr | None], MType],
) -> dict[str, MType]:
    out: dict[str, MType] = {}

    def walk(nodes: list[ast.stmt]) -> None:
        for s in nodes:
            if isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name):
                mt = resolve(s.annotation)
                if s.target.id in out and out[s.target.id] != mt:
                    raise TypeError(f'conflicting annotations for {s.target.id!r}: {out[s.target.id].name} vs {mt.name}')
                out[s.target.id] = mt
            elif isinstance(s, ast.If):
                walk(s.body)
                walk(s.orelse)
            elif isinstance(s, ast.While):
                walk(s.body)
                walk(s.orelse)

    walk(stmts)
    return out


##
# AST -> MIR Compiler


class _Compiler:
    def __init__(
            self,
            b: FunctionBuilder,
            syms: ta.Mapping[str, int],
            *,
            label_prefix: str = 'm',
            alloc_block: Block | None = None,
    ) -> None:
        self.b = b
        self.syms = syms
        self._lbl_prefix = label_prefix
        self._lbl_n = 0
        self._alloc_block = alloc_block  # entry block where `alloc8` instructions are hoisted
        self._env: dict[str, Val] = {}
        self._loops: list[_LoopCtx] = []
        self._fns: list[_FnCtx] = []
        self._cold_depth = 0

    @property
    def cur(self) -> Block:
        b = self.b._cur
        if b is None:
            raise RuntimeError('no current block')
        return b

    @property
    def terminated(self) -> bool:
        return self.b._cur is not None and self.b._cur.term is not None

    def new_label(self, hint: str = '') -> str:
        self._lbl_n += 1
        return f'{self._lbl_prefix}{self._lbl_n}_{hint}' if hint else f'{self._lbl_prefix}{self._lbl_n}'

    def open(self, label: str, *, cold: bool | None = None) -> Block:
        is_cold = (self._cold_depth > 0) if cold is None else cold
        return self.b.block(label, cold=is_cold)

    def _hoist_alloc8(self, size: int) -> Temp:
        t = self.b.tmp()
        blk = self._alloc_block if self._alloc_block is not None else self.b.fn.blocks[0]
        # Insert after any Phi nodes at the start of the entry block
        idx = 0
        while idx < len(blk.insts) and isinstance(blk.insts[idx], Phi):
            idx += 1
        blk.insts.insert(idx, Alloc(t, size))
        return t

    # Type annotation resolution

    def _resolve_mtype(self, ann: ast.expr | None, ns: dict[str, ta.Any]) -> MType:
        if ann is None:
            return void
        if isinstance(ann, ast.Constant) and ann.value is None:
            return void
        if isinstance(ann, ast.Name):
            if ann.id in MTYPES:
                return MTYPES[ann.id]
            obj = ns.get(ann.id)
            if isinstance(obj, MType):
                return obj
            if isinstance(obj, type) and issubclass(obj, CStruct):
                return obj.mtype()
        if isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id == 'Ptr':
            return ptr
        raise TypeError(f'unsupported mircc type annotation: {ast.dump(ann)}')

    # Conversions

    def _cast(self, val: Val, dst: MType) -> Val:
        src = val.mt
        if src == dst:
            return val
        if src.struct is not None and dst is ptr:
            return Val(val.v, ptr, val.cval)
        if src is ptr and dst.struct is not None:
            return Val(val.v, dst, val.cval)
        if src.ty == dst.ty and not src.is_float and not dst.is_float and src.bits == dst.bits:
            c = _mask_const(int(val.cval), dst) if isinstance(val.cval, (int, bool)) else None
            return Val(Const(c) if c is not None else val.v, dst, c)
        if isinstance(val.cval, (int, float, bool)):
            if dst.is_float:
                fc = float(val.cval)
                return self._f64_const(fc)
            if _is_int(dst):
                ic = _mask_const(int(val.cval), dst)
                return Val(Const(ic), dst, ic)
        b = self.b
        # Float <-> Int conversions
        if src.is_float and _is_int(dst):
            op = 'dtosi' if dst.signed else 'dtoui'
            t = b.tmp()
            b.emit(Conv(t, _ty(dst), op, val.v))
            return Val(t, dst)
        if _is_int(src) and dst.is_float:
            if src.ty is Ty.L:
                op = 'sltof' if src.signed else 'ultof'
            else:
                op = 'swtof' if src.signed else 'uwtof'
            t = b.tmp()
            b.emit(Conv(t, Ty.D, op, val.v))
            return Val(t, f64)
        # Narrowing / widening between W and L
        if src.ty is Ty.W and dst.ty is Ty.L:
            if src.bits == 1:
                op = 'extuw'
            elif src.bits == 8:
                op = 'extsb' if src.signed else 'extub'
            elif src.bits == 16:
                op = 'extsh' if src.signed else 'extuh'
            else:
                op = 'extsw' if src.signed else 'extuw'
            t = b.tmp()
            b.emit(Conv(t, Ty.L, op, val.v))
            return Val(t, dst)
        if src.ty is Ty.L and dst.ty is Ty.W:
            if dst.bits == 1:
                t = b.cmp('cnel', val.v, 0, ty=Ty.W)
                return Val(t, bool_)
            t = b.copy(val.v, ty=Ty.W)
            return Val(t, dst)
        if src.ty is Ty.W and dst.ty is Ty.W:
            if dst.bits == 1:
                t = b.cmp('cnew', val.v, 0, ty=Ty.W)
                return Val(t, bool_)
            if dst.bits == 8:
                t = b.tmp()
                b.emit(Conv(t, Ty.W, 'extsb' if dst.signed else 'extub', val.v))
                return Val(t, dst)
            if dst.bits == 16:
                t = b.tmp()
                b.emit(Conv(t, Ty.W, 'extsh' if dst.signed else 'extuh', val.v))
                return Val(t, dst)
            return Val(val.v, dst)
        raise TypeError(f'cannot cast {src.name} -> {dst.name}')

    def _f64_const(self, val: float) -> Val:
        return Val(self.b.load(_pin_float(val), ty=Ty.D), f64, val)

    def _to_cond(self, val: Val) -> Val:
        if val.mt is bool_:
            return val
        if isinstance(val.cval, (int, bool)):
            c = 1 if val.cval else 0
            return Val(Const(c), bool_, bool(c))
        if val.mt.ty is Ty.L:
            return Val(self.b.cmp('cnel', val.v, 0, ty=Ty.W), bool_)
        if val.mt.ty is Ty.W:
            return Val(self.b.cmp('cnew', val.v, 0, ty=Ty.W), bool_)
        if val.mt.is_float:
            z = self._f64_const(0.0)
            return Val(self.b.cmp('cned', val.v, z.v, ty=Ty.W), bool_)
        raise TypeError(f'cannot convert {val.mt.name} to condition')

    def _promote_pair(self, a: Val, b: Val) -> tuple[Val, Val, MType]:
        if a.mt == b.mt:
            return a, b, a.mt
        # Constant adapts to the concrete peer type when possible
        if a.cval is not None and b.cval is None and _is_int(a.mt) and _is_int(b.mt):
            return self._cast(a, b.mt), b, b.mt
        if b.cval is not None and a.cval is None and _is_int(a.mt) and _is_int(b.mt):
            return a, self._cast(b, a.mt), a.mt
        if a.mt.is_float or b.mt.is_float:
            return self._cast(a, f64), self._cast(b, f64), f64
        if a.mt.is_ptr and _is_int(b.mt):
            return a, self._cast(b, i64), a.mt
        if b.mt.is_ptr and _is_int(a.mt):
            return self._cast(a, i64), b, b.mt
        if a.mt.ty is Ty.L or b.mt.ty is Ty.L:
            target = u64 if (not a.mt.signed or not b.mt.signed) else i64
            return self._cast(a, target), self._cast(b, target), target
        target = u32 if (not a.mt.signed or not b.mt.signed) else i32
        return self._cast(a, target), self._cast(b, target), target

    # Static expression resolution (module globals / spec constants)

    def _try_const_obj(self, node: ast.expr) -> tuple[bool, ta.Any]:
        ns = self._fns[-1].ns
        if isinstance(node, ast.Name) and node.id not in self._env:
            if node.id in ns:
                return True, ns[node.id]
            if node.id in MTYPES:
                return True, MTYPES[node.id]
        if isinstance(node, ast.Attribute):
            ok, base = self._try_const_obj(node.value)
            if ok and hasattr(base, node.attr):
                return True, getattr(base, node.attr)
        if isinstance(node, ast.Subscript):
            ok_v, base = self._try_const_obj(node.value)
            ok_s, key = self._try_const_obj(node.slice)
            if ok_v and ok_s:
                return True, base[key]
        if isinstance(node, ast.Constant):
            return True, node.value
        return False, None

    # Expressions

    def _eval(self, node: ast.expr) -> Val:
        if isinstance(node, ast.Constant):
            v = node.value
            if isinstance(v, bool):
                return Val(Const(1 if v else 0), bool_, v)
            if isinstance(v, int):
                return Val(Const(v), i64, v)
            if isinstance(v, float):
                return self._f64_const(v)
            if v is None:
                return Val(Const(0), ptr, 0)
            raise TypeError(f'unsupported constant: {v!r}')

        if isinstance(node, ast.Name):
            if node.id in self._env:
                return self._env[node.id]
            if node.id == 'NULL':
                return Val(Const(0), ptr, 0)
            ns = self._fns[-1].ns
            if node.id in ns:
                val = ns[node.id]
                if isinstance(val, bool):
                    return Val(Const(1 if val else 0), bool_, val)
                if isinstance(val, int):
                    return Val(Const(val), i64, val)
                if isinstance(val, float):
                    return self._f64_const(val)
                if val is None:
                    return Val(Const(0), ptr, 0)
            raise NameError(f'undefined name in mircc: {node.id!r}')

        if isinstance(node, ast.Attribute):
            # Constant attribute access on global objects (e.g. LAY.var_size_offset)
            ok, obj = self._try_const_obj(node)
            if ok and isinstance(obj, (int, bool, float)):
                if isinstance(obj, bool):
                    return Val(Const(1 if obj else 0), bool_, obj)
                if isinstance(obj, int):
                    return Val(Const(obj), i64, obj)
                return self._f64_const(obj)
            # Typed CStruct field load: `x.field`
            base = self._eval(node.value)
            if base.mt.struct is None:
                raise TypeError(f'attribute .{node.attr} on non-struct type {base.mt.name}')
            fld = base.mt.struct.field(node.attr)
            if isinstance(fld, ArrayField):
                addr = self.b.add(base.v, fld.offset) if fld.offset else base.v
                return Val(addr, ptr)
            addr = self.b.add(base.v, fld.offset) if fld.offset else base.v
            t = self.b.load(addr, ty=_ty(fld.mtype), op=fld.mtype.load_op)
            return Val(t, fld.mtype)

        if isinstance(node, ast.Subscript):
            # Constant dict/tuple lookup at compile time (e.g. LAY['tag_offset'])
            ok, obj = self._try_const_obj(node)
            if ok and isinstance(obj, (int, bool)):
                if isinstance(obj, bool):
                    return Val(Const(1 if obj else 0), bool_, obj)
                return Val(Const(obj), i64, obj)
            # CStruct ArrayField load: `x.ob_item[i]`
            if isinstance(node.value, ast.Attribute):
                base = self._eval(node.value.value)
                if base.mt.struct is not None:
                    fld = base.mt.struct.field(node.value.attr)
                    if isinstance(fld, ArrayField):
                        idx = self._cast(self._eval(node.slice), i64)
                        addr = self._array_elem_addr(base.v, fld.offset, idx, fld.elem_size)
                        t = self.b.load(addr, ty=_ty(fld.elem_type), op=fld.elem_type.load_op)
                        return Val(t, fld.elem_type)
            raise TypeError(f'unsupported subscript expression: {ast.dump(node)}')

        if isinstance(node, ast.UnaryOp):
            operand = self._eval(node.operand)
            if isinstance(node.op, ast.USub):
                if isinstance(operand.cval, (int, float)) and not isinstance(operand.cval, bool):
                    if operand.mt.is_float:
                        return self._f64_const(-float(operand.cval))
                    ic = _mask_const(-int(operand.cval), operand.mt)
                    return Val(Const(ic), operand.mt, ic)
                if operand.mt.is_float:
                    return Val(self.b.from_bits(self.b.xor(self.b.bits(operand.v), -(1 << 63))), f64)
                return Val(self.b.sub(0, operand.v, ty=_ty(operand.mt)), operand.mt)
            if isinstance(node.op, ast.Invert):
                if isinstance(operand.cval, int) and not isinstance(operand.cval, bool):
                    ic = _mask_const(~int(operand.cval), operand.mt)
                    return Val(Const(ic), operand.mt, ic)
                return Val(self.b.xor(operand.v, -1, ty=_ty(operand.mt)), operand.mt)
            if isinstance(node.op, ast.Not):
                c = self._to_cond(operand)
                if isinstance(c.cval, bool):
                    nv = not c.cval
                    return Val(Const(1 if nv else 0), bool_, nv)
                return Val(self.b.cmp('ceqw', c.v, 0, ty=Ty.W), bool_)
            if isinstance(node.op, ast.UAdd):
                return operand
            raise TypeError(f'unsupported unary op: {node.op!r}')

        if isinstance(node, ast.BinOp):
            return self._eval_binop(node)

        if isinstance(node, ast.Compare):
            return self._eval_compare(node)

        if isinstance(node, ast.BoolOp):
            return self._eval_boolop(node)

        if isinstance(node, ast.IfExp):
            return self._eval_ifexp(node)

        if isinstance(node, ast.Call):
            return self._eval_call(node)

        raise TypeError(f'unsupported expression in mircc: {ast.dump(node)}')

    def _array_elem_addr(self, base: Value, offset: int, idx: Val, elem_size: int) -> Value:
        if isinstance(idx.cval, int):
            total = offset + idx.cval * elem_size
            return self.b.add(base, total) if total else base
        scaled = idx.v if elem_size == 1 else self.b.mul(idx.v, elem_size)
        arr = self.b.add(base, offset) if offset else base
        return self.b.add(arr, scaled)

    def _eval_binop(self, node: ast.BinOp) -> Val:
        lhs = self._eval(node.left)
        rhs = self._eval(node.right)
        lhs, rhs, mt = self._promote_pair(lhs, rhs)
        ty = _ty(mt)
        op = node.op

        # Constant fold when both sides are compile-time constants
        if isinstance(lhs.cval, (int, bool)) and isinstance(rhs.cval, (int, bool)) and _is_int(mt):
            a, b_ = int(lhs.cval), int(rhs.cval)
            res: int | None = None
            if isinstance(op, ast.Add):
                res = a + b_
            elif isinstance(op, ast.Sub):
                res = a - b_
            elif isinstance(op, ast.Mult):
                res = a * b_
            elif isinstance(op, ast.BitAnd):
                res = a & b_
            elif isinstance(op, ast.BitOr):
                res = a | b_
            elif isinstance(op, ast.BitXor):
                res = a ^ b_
            elif isinstance(op, ast.LShift):
                res = a << b_
            elif isinstance(op, ast.RShift):
                res = (a & ((1 << mt.bits) - 1)) >> b_ if not mt.signed else a >> b_
            if res is not None:
                c = _mask_const(res, mt)
                return Val(Const(c), mt, c)

        b = self.b
        if isinstance(op, ast.Add):
            return Val(b.add(lhs.v, rhs.v, ty=ty), mt)
        if isinstance(op, ast.Sub):
            return Val(b.sub(lhs.v, rhs.v, ty=ty), mt)
        if isinstance(op, ast.Mult):
            return Val(b.mul(lhs.v, rhs.v, ty=ty), mt)
        if isinstance(op, (ast.Div, ast.FloorDiv)):
            if mt.is_float or mt.signed:
                return Val(b.div(lhs.v, rhs.v, ty=ty), mt)
            # Unsigned div (uses QBE udiv via Bin or Cmp? Wait - MIR uses Div/Rem; emit udiv if needed)
            from paal.mir.nodes import Bin
            t = b.tmp()
            b.emit(_Udiv(t, ty, lhs.v, rhs.v))
            return Val(t, mt)
        if isinstance(op, ast.Mod):
            if mt.signed:
                return Val(b.rem(lhs.v, rhs.v, ty=ty), mt)
            t = b.tmp()
            b.emit(_Urem(t, ty, lhs.v, rhs.v))
            return Val(t, mt)
        if isinstance(op, ast.BitAnd):
            return Val(b.and_(lhs.v, rhs.v, ty=ty), mt)
        if isinstance(op, ast.BitOr):
            return Val(b.or_(lhs.v, rhs.v, ty=ty), mt)
        if isinstance(op, ast.BitXor):
            return Val(b.xor(lhs.v, rhs.v, ty=ty), mt)
        if isinstance(op, ast.LShift):
            return Val(b.shl(lhs.v, rhs.v, ty=ty), mt)
        if isinstance(op, ast.RShift):
            return Val(b.sar(lhs.v, rhs.v, ty=ty) if mt.signed else b.shr(lhs.v, rhs.v, ty=ty), mt)
        raise TypeError(f'unsupported binop: {op!r}')

    def _eval_compare(self, node: ast.Compare) -> Val:
        if len(node.ops) != 1:
            # Chained compare `a < b < c` -> `(a < b) and (b < c)` evaluated cleanly without double-eval
            left = self._eval(node.left)
            acc: Val | None = None
            for op, comp_node in zip(node.ops, node.comparators):
                right = self._eval(comp_node)
                step = self._cmp_pair(op, left, right)
                acc = step if acc is None else Val(self.b.and_(acc.v, step.v, ty=Ty.W), bool_)
                left = right
            assert acc is not None
            return acc
        return self._cmp_pair(node.ops[0], self._eval(node.left), self._eval(node.comparators[0]))

    def _cmp_pair(self, op: ast.cmpop, lhs: Val, rhs: Val) -> Val:
        lhs, rhs, mt = self._promote_pair(lhs, rhs)
        if isinstance(lhs.cval, (int, bool, float)) and isinstance(rhs.cval, (int, bool, float)):
            a, b_ = lhs.cval, rhs.cval
            if not mt.is_float and not mt.signed:
                mask = (1 << mt.bits) - 1
                a = int(a) & mask
                b_ = int(b_) & mask
            ans = {
                ast.Eq: a == b_,
                ast.NotEq: a != b_,
                ast.Lt: a < b_,
                ast.LtE: a <= b_,
                ast.Gt: a > b_,
                ast.GtE: a >= b_,
            }[type(op)]
            return Val(Const(1 if ans else 0), bool_, ans)
        lv = self.b.copy(lhs.v, ty=_ty(mt)) if isinstance(lhs.v, Const) and isinstance(rhs.v, Const) else lhs.v
        mnem = _cmp_mnemonic(op, mt)
        return Val(self.b.cmp(mnem, lv, rhs.v, ty=Ty.W), bool_)

    def _eval_boolop(self, node: ast.BoolOp) -> Val:
        is_and = isinstance(node.op, ast.And)
        val = self._to_cond(self._eval(node.values[0]))
        for rhs_node in node.values[1:]:
            if isinstance(val.cval, bool):
                if (is_and and not val.cval) or (not is_and and val.cval):
                    return val
                val = self._to_cond(self._eval(rhs_node))
                continue
            rhs_lbl = self.new_label('and' if is_and else 'or')
            done_lbl = self.new_label('bool_done')
            from_lhs = self.cur.label
            if is_and:
                self.b.jnz(val.v, rhs_lbl, done_lbl)
            else:
                self.b.jnz(val.v, done_lbl, rhs_lbl)
            self.open(rhs_lbl)
            rval = self._to_cond(self._eval(rhs_node))
            from_rhs = self.cur.label
            self.b.jmp(done_lbl)
            self.open(done_lbl)
            dst = self.b.tmp()
            short_c = Const(0 if is_and else 1)
            self.b.emit(Phi(dst, Ty.W, ((from_lhs, short_c), (from_rhs, rval.v))))
            val = Val(dst, bool_)
        return val

    def _eval_ifexp(self, node: ast.IfExp) -> Val:
        cond = self._to_cond(self._eval(node.test))
        if isinstance(cond.cval, bool):
            return self._eval(node.body if cond.cval else node.orelse)
        t_lbl = self.new_label('ift')
        f_lbl = self.new_label('iff')
        done_lbl = self.new_label('ifd')
        self.b.jnz(cond.v, t_lbl, f_lbl)
        self.open(t_lbl)
        vt = self._eval(node.body)
        lt = self.cur.label
        self.b.jmp(done_lbl)
        self.open(f_lbl)
        vf = self._eval(node.orelse)
        lf = self.cur.label
        self.b.jmp(done_lbl)
        self.open(done_lbl)
        # Promote to common type if needed
        if vt.mt != vf.mt:
            if vt.cval is not None and _is_int(vt.mt) and _is_int(vf.mt):
                vt = Val(Const(_mask_const(int(vt.cval), vf.mt)), vf.mt)
            elif vf.cval is not None and _is_int(vf.mt) and _is_int(vt.mt):
                vf = Val(Const(_mask_const(int(vf.cval), vt.mt)), vt.mt)
            else:
                raise TypeError(f'mismatched ternary types: {vt.mt.name} vs {vf.mt.name}')
        dst = self.b.tmp()
        self.b.emit(Phi(dst, _ty(vt.mt), ((lt, vt.v), (lf, vf.v))))
        return Val(dst, vt.mt)

    # Calls & Intrinsics

    def _eval_call(self, node: ast.Call) -> Val:
        # Namespace calls: cpy.<sym>(...) or rt.<sym>(...)
        if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
            ns_name = node.func.value.id
            sym = node.func.attr
            if ns_name == 'cpy':
                ret_mt, arg_mts = C_SIGS[sym]
                addr = _resolve_symbol(sym, self.syms)
                return self._emit_c_call(Const(addr), ret_mt, arg_mts, node.args)
            if ns_name == 'rt':
                ret_mt, arg_mts = RT_SIGS[sym]
                addr = self.syms[sym]
                return self._emit_c_call(Const(addr), ret_mt, arg_mts, node.args)

        if not isinstance(node.func, ast.Name):
            raise TypeError(f'unsupported call target: {ast.dump(node.func)}')
        name = node.func.id

        # Branch coldness hints (evaluated as inner condition)
        if name in ('unlikely', 'likely'):
            return self._to_cond(self._eval(node.args[0]))

        # Type casts: i64(x), u64(x), ptr(x), PyLong(x), ...
        if name in MTYPES:
            return self._cast(self._eval(node.args[0]), MTYPES[name])

        # Memory loads: load_i64(addr[, off])
        if name in _LOAD_INTRINSICS:
            mt = _LOAD_INTRINSICS[name]
            addr = self._addr_arg(node.args)
            return Val(self.b.load(addr, ty=_ty(mt), op=mt.load_op), mt)

        # Memory stores: store_i64(addr[, off], val)
        if name in _STORE_INTRINSICS:
            mt = _STORE_INTRINSICS[name]
            if len(node.args) == 2:
                addr = self._cast(self._eval(node.args[0]), ptr).v
                val = self._cast(self._eval(node.args[1]), mt)
            elif len(node.args) == 3:
                base = self._cast(self._eval(node.args[0]), ptr).v
                off = self._cast(self._eval(node.args[1]), i64)
                addr = self._add_off(base, off)
                val = self._cast(self._eval(node.args[2]), mt)
            else:
                raise TypeError(f'{name} expects 2 or 3 args')
            self.b.store(val.v, addr, ty=_ty(mt), op=mt.store_op)
            return Val(Const(0), void)

        # Stack allocation (always hoisted to entry block!)
        if name == 'stack_alloc':
            sz = self._eval(node.args[0])
            if not isinstance(sz.cval, int):
                raise TypeError('stack_alloc size must be a compile-time constant int')
            return Val(self._hoist_alloc8(int(sz.cval)), ptr)

        # Float bitcasts
        if name == 'f64_bits':
            v = self._cast(self._eval(node.args[0]), f64)
            return Val(self.b.bits(v.v), u64)
        if name == 'f64_from_bits':
            v = self._cast(self._eval(node.args[0]), u64)
            return Val(self.b.from_bits(v.v), f64)

        # Indirect function pointer call: call_ptr(fn_addr, ret_ty, (arg_ty, arg_val), ...)
        if name == 'call_ptr':
            fn_val = self._cast(self._eval(node.args[0]), ptr)
            ret_mt = self._resolve_mtype(node.args[1], self._fns[-1].ns)
            arg_pairs: list[tuple[Ty, Value]] = []
            for a in node.args[2:]:
                if not isinstance(a, ast.Tuple) or len(a.elts) != 2:
                    raise TypeError('call_ptr args must be (mtype, expr) tuples')
                amt = self._resolve_mtype(a.elts[0], self._fns[-1].ns)
                av = self._cast(self._eval(a.elts[1]), amt)
                arg_pairs.append((_ty(amt), av.v))
            res = self.b.call(fn_val.v, arg_pairs, ty=ret_mt.ty)
            return Val(res if res is not None else Const(0), ret_mt)

        # CPython refcount / stackref macros (expanded by paal.cpy.legalize!)
        if name == 'incref':
            obj = self._cast(self._eval(node.args[0]), ptr)
            tid = self._cast(self._eval(node.args[1]), u64)
            self.b.emit(Incref(None, (obj.v, tid.v)))
            return Val(Const(0), void)
        if name == 'decref':
            obj = self._cast(self._eval(node.args[0]), ptr)
            tid = self._cast(self._eval(node.args[1]), u64)
            self.b.emit(Decref(None, (obj.v, tid.v)))
            return Val(Const(0), void)
        if name == 'sr_new':
            obj = self._cast(self._eval(node.args[0]), ptr)
            tid = self._cast(self._eval(node.args[1]), u64)
            d = self.b.tmp()
            self.b.emit(SrNew(d, (obj.v, tid.v)))
            return Val(d, sr)
        if name == 'sr_dup':
            ref = self._cast(self._eval(node.args[0]), sr)
            tid = self._cast(self._eval(node.args[1]), u64)
            d = self.b.tmp()
            self.b.emit(SrDup(d, (ref.v, tid.v)))
            return Val(d, sr)
        if name == 'sr_steal':
            obj = self._cast(self._eval(node.args[0]), ptr)
            d = self.b.tmp()
            self.b.emit(SrSteal(d, (obj.v,)))
            return Val(d, sr)
        if name == 'sr_borrow':
            ref = self._cast(self._eval(node.args[0]), sr)
            d = self.b.tmp()
            self.b.emit(SrBorrow(d, (ref.v,)))
            return Val(d, sr)
        if name == 'sr_as_obj_borrow':
            ref = self._cast(self._eval(node.args[0]), sr)
            d = self.b.tmp()
            self.b.emit(SrAsObjBorrow(d, (ref.v,)))
            return Val(d, ptr)
        if name == 'sr_as_obj_steal':
            ref = self._cast(self._eval(node.args[0]), sr)
            tid = self._cast(self._eval(node.args[1]), u64)
            d = self.b.tmp()
            self.b.emit(SrAsObjSteal(d, (ref.v, tid.v)))
            return Val(d, ptr)
        if name == 'sr_close':
            ref = self._cast(self._eval(node.args[0]), sr)
            tid = self._cast(self._eval(node.args[1]), u64)
            self.b.emit(SrClose(None, (ref.v, tid.v)))
            return Val(Const(0), void)
        if name == 'sr_xclose':
            ref = self._cast(self._eval(node.args[0]), sr)
            tid = self._cast(self._eval(node.args[1]), u64)
            self.b.emit(SrXClose(None, (ref.v, tid.v)))
            return Val(Const(0), void)

        # Look up in caller's module globals: CStruct cast or @mir_inline / @mir_fn helper
        ns = self._fns[-1].ns
        target = ns.get(name)
        if isinstance(target, type) and issubclass(target, CStruct):
            return self._cast(self._eval(node.args[0]), target.mtype())
        if isinstance(target, types.FunctionType) and getattr(target, '_mircc_kind', None) in ('inline', 'fn'):
            arg_vals = [self._eval(a) for a in node.args]
            return self._inline_helper(target, arg_vals)
        raise NameError(f'unsupported call in mircc: {name!r}')

    def _addr_arg(self, args: list[ast.expr]) -> Value:
        base = self._cast(self._eval(args[0]), ptr).v
        if len(args) == 1:
            return base
        if len(args) == 2:
            return self._add_off(base, self._cast(self._eval(args[1]), i64))
        raise TypeError('load_* expects 1 or 2 args')

    def _add_off(self, base: Value, off: Val) -> Value:
        if isinstance(off.cval, int):
            if off.cval == 0:
                return base
            if isinstance(base, Const):
                return Const(base.value + off.cval)
            return self.b.add(base, off.cval)
        return self.b.add(base, off.v)

    def _emit_c_call(
            self,
            fn_val: Value,
            ret_mt: MType,
            arg_mts: tuple[MType, ...],
            arg_nodes: list[ast.expr],
    ) -> Val:
        if len(arg_nodes) != len(arg_mts):
            raise TypeError(f'expected {len(arg_mts)} args, got {len(arg_nodes)}')
        call_args: list[tuple[Ty, Value]] = []
        for node, amt in zip(arg_nodes, arg_mts):
            av = self._cast(self._eval(node), amt)
            call_args.append((_ty(amt), av.v))
        res = self.b.call(fn_val, call_args, ty=ret_mt.ty)
        return Val(res if res is not None else Const(0), ret_mt)

    def _inline_helper(self, fn: types.FunctionType, arg_vals: list[Val]) -> Val:
        fdef = _parse_fn(fn)
        ns = fn.__globals__
        ret_mt = self._resolve_mtype(fdef.returns, ns)
        params = fdef.args.args
        if len(arg_vals) != len(params):
            raise TypeError(f'{fn.__name__} expects {len(params)} args, got {len(arg_vals)}')

        saved_env = self._env
        saved_loops = self._loops
        exit_lbl = self.new_label(f'ret_{fn.__name__}')
        new_env: dict[str, Val] = {}
        for p, av in zip(params, arg_vals):
            pmt = self._resolve_mtype(p.annotation, ns)
            new_env[p.arg] = self._cast(av, pmt)

        self._env = new_env
        self._loops = []
        declared = _scan_declared_types(fdef.body, lambda a: self._resolve_mtype(a, ns))
        ctx = _FnCtx(ret_mt=ret_mt, inline_exit=exit_lbl, inline_returns=[], ns=ns, declared=declared)
        self._fns.append(ctx)
        self._lower_stmts(fdef.body)
        if not self.terminated:
            if ret_mt is not void:
                raise RuntimeError(f'non-void function {fn.__name__} fell off the end without return')
            ctx.inline_returns.append((self.cur.label, None))
            self.b.jmp(exit_lbl)
        self._fns.pop()
        self._env = saved_env
        self._loops = saved_loops

        if not ctx.inline_returns:
            return Val(Const(0), ret_mt)
        self.open(exit_lbl)
        if ret_mt is void:
            return Val(Const(0), void)
        if len(ctx.inline_returns) == 1:
            rv = ctx.inline_returns[0][1]
            assert rv is not None
            return rv
        dst = self.b.tmp()
        incoming = tuple((lbl, v.v) for lbl, v in ctx.inline_returns if v is not None)
        self.b.emit(Phi(dst, _ty(ret_mt), incoming))
        return Val(dst, ret_mt)

    # Statements

    def _lower_stmts(self, stmts: list[ast.stmt]) -> None:
        for s in stmts:
            if self.terminated:
                break
            self._lower_stmt(s)

    def _lower_stmt(self, s: ast.stmt) -> None:
        if isinstance(s, ast.Pass):
            return

        if isinstance(s, ast.Expr):
            # Ignore docstrings
            if isinstance(s.value, ast.Constant) and isinstance(s.value.value, str):
                return
            self._eval(s.value)
            return

        if isinstance(s, ast.AnnAssign):
            if not isinstance(s.target, ast.Name):
                raise TypeError('annotated assignment target must be a local variable')
            mt = self._resolve_mtype(s.annotation, self._fns[-1].ns)
            if s.value is None:
                self._env[s.target.id] = Val(Const(0), mt, 0)
            else:
                self._env[s.target.id] = self._cast(self._eval(s.value), mt)
            return

        if isinstance(s, ast.Assign):
            if len(s.targets) != 1:
                raise TypeError('chained assignment not supported in mircc')
            tgt = s.targets[0]
            val = self._eval(s.value)
            self._assign(tgt, val)
            return

        if isinstance(s, ast.AugAssign):
            if not isinstance(s.target, ast.Name):
                raise TypeError('augmented assignment target must be a local variable')
            cur = self._env[s.target.id]
            rhs = self._eval(s.value)
            fake = ast.BinOp(left=ast.Name(id=s.target.id, ctx=ast.Load()), op=s.op, right=s.value)
            res = self._eval_binop(fake)
            self._env[s.target.id] = self._cast(res, cur.mt)
            return

        if isinstance(s, ast.Return):
            ctx = self._fns[-1]
            if ctx.ret_mt is void:
                if s.value is not None:
                    raise TypeError('void function cannot return a value')
                if ctx.inline_exit is None:
                    self.b.ret(None)
                else:
                    ctx.inline_returns.append((self.cur.label, None))
                    self.b.jmp(ctx.inline_exit)
            else:
                if s.value is None:
                    raise TypeError(f'expected return value of type {ctx.ret_mt.name}')
                rv = self._cast(self._eval(s.value), ctx.ret_mt)
                if ctx.inline_exit is None:
                    self.b.ret(rv.v)
                else:
                    ctx.inline_returns.append((self.cur.label, rv))
                    self.b.jmp(ctx.inline_exit)
            return

        if isinstance(s, ast.If):
            self._lower_if(s)
            return

        if isinstance(s, ast.While):
            self._lower_while(s)
            return

        if isinstance(s, ast.Break):
            loop = self._loops[-1]
            loop.break_edges.append((self.cur.label, dict(self._env)))
            self.b.jmp(loop.exit_label)
            return

        if isinstance(s, ast.Continue):
            loop = self._loops[-1]
            loop.cont_edges.append((self.cur.label, dict(self._env)))
            self.b.jmp(loop.hdr_label)
            return

        raise TypeError(f'unsupported statement in mircc: {ast.dump(s)}')

    def _assign(self, tgt: ast.expr, val: Val) -> None:
        if isinstance(tgt, ast.Name):
            if tgt.id in self._env:
                self._env[tgt.id] = self._cast(val, self._env[tgt.id].mt)
            elif tgt.id in self._fns[-1].declared:
                self._env[tgt.id] = self._cast(val, self._fns[-1].declared[tgt.id])
            else:
                self._env[tgt.id] = val
            return
        if isinstance(tgt, ast.Attribute):
            base = self._eval(tgt.value)
            if base.mt.struct is None:
                raise TypeError(f'field store .{tgt.attr} on non-struct {base.mt.name}')
            fld = base.mt.struct.field(tgt.attr)
            if not isinstance(fld, Field):
                raise TypeError(f'cannot assign directly to ArrayField .{tgt.attr}')
            addr = self.b.add(base.v, fld.offset) if fld.offset else base.v
            v = self._cast(val, fld.mtype)
            self.b.store(v.v, addr, ty=_ty(fld.mtype), op=fld.mtype.store_op)
            return
        if isinstance(tgt, ast.Subscript) and isinstance(tgt.value, ast.Attribute):
            base = self._eval(tgt.value.value)
            if base.mt.struct is not None:
                fld = base.mt.struct.field(tgt.value.attr)
                if isinstance(fld, ArrayField):
                    idx = self._cast(self._eval(tgt.slice), i64)
                    addr = self._array_elem_addr(base.v, fld.offset, idx, fld.elem_size)
                    v = self._cast(val, fld.elem_type)
                    self.b.store(v.v, addr, ty=_ty(fld.elem_type), op=fld.elem_type.store_op)
                    return
        raise TypeError(f'unsupported assignment target: {ast.dump(tgt)}')

    def _lower_if(self, s: ast.If) -> None:
        cold_then = isinstance(s.test, ast.Call) and isinstance(s.test.func, ast.Name) and s.test.func.id == 'unlikely'
        cold_else = isinstance(s.test, ast.Call) and isinstance(s.test.func, ast.Name) and s.test.func.id == 'likely'
        cond = self._to_cond(self._eval(s.test))

        # Compile-time dead-branch elimination!
        if isinstance(cond.cval, bool):
            self._lower_stmts(s.body if cond.cval else s.orelse)
            return

        base_env = dict(self._env)
        then_lbl = self.new_label('then')
        else_lbl = self.new_label('else') if s.orelse else None
        merge_lbl = self.new_label('endif')

        self.b.jnz(cond.v, then_lbl, else_lbl if else_lbl is not None else merge_lbl)
        from_entry = self.cur.label

        # Then arm
        self._env = dict(base_env)
        if cold_then:
            self._cold_depth += 1
        self.open(then_lbl)
        self._lower_stmts(s.body)
        then_live = not self.terminated
        then_end_lbl = self.cur.label
        then_env = dict(self._env)
        if then_live:
            self.b.jmp(merge_lbl)
        if cold_then:
            self._cold_depth -= 1

        # Else arm
        if else_lbl is not None:
            self._env = dict(base_env)
            if cold_else:
                self._cold_depth += 1
            self.open(else_lbl)
            self._lower_stmts(s.orelse)
            else_live = not self.terminated
            else_end_lbl = self.cur.label
            else_env = dict(self._env)
            if else_live:
                self.b.jmp(merge_lbl)
            if cold_else:
                self._cold_depth -= 1
        else:
            else_live = True
            else_end_lbl = from_entry
            else_env = base_env

        if not then_live and not else_live:
            return
        self.open(merge_lbl)
        if then_live and not else_live:
            self._env = then_env
            return
        if else_live and not then_live:
            self._env = else_env
            return

        # Merge live arms with minimal Phis for variables existing in both arms
        merged: dict[str, Val] = {}
        for name, v1 in then_env.items():
            if name not in else_env:
                continue
            v2 = else_env[name]
            if v1.v == v2.v and v1.mt == v2.mt:
                merged[name] = v1
            else:
                if v1.mt != v2.mt:
                    raise TypeError(f'type mismatch merging {name!r}: {v1.mt.name} vs {v2.mt.name}')
                d = self.b.tmp()
                self.b.emit(Phi(d, _ty(v1.mt), ((then_end_lbl, v1.v), (else_end_lbl, v2.v))))
                merged[name] = Val(d, v1.mt)
        self._env = merged

    def _lower_while(self, s: ast.While) -> None:
        if s.orelse:
            raise TypeError('while ... else is not supported in mircc')
        pre_env = dict(self._env)
        mutated = [n for n in _assigned_names(s.body) if n in pre_env]

        hdr_lbl = self.new_label('loop')
        body_lbl = self.new_label('lbody')
        exit_lbl = self.new_label('lexit')
        pre_lbl = self.cur.label
        self.b.jmp(hdr_lbl)

        # Open loop header with placeholder Phis for all pre-existing mutated locals
        prev_in_loop = self.b.in_loop
        self.b.in_loop = True
        hdr_blk = self.open(hdr_lbl)
        hdr_phis: dict[str, tuple[Temp, MType, Value]] = {}
        hdr_env = dict(pre_env)
        for name in mutated:
            pv = pre_env[name]
            d = self.b.tmp()
            hdr_phis[name] = (d, pv.mt, pv.v)
            hdr_env[name] = Val(d, pv.mt)
        self._env = dict(hdr_env)

        # Loop condition
        cond = self._to_cond(self._eval(s.test))
        cond_always_true = cond.cval is True
        cond_always_false = cond.cval is False
        cond_end_lbl = self.cur.label
        cond_env = dict(self._env)

        loop_ctx = _LoopCtx(hdr_label=hdr_lbl, exit_label=exit_lbl, cont_edges=[], break_edges=[])
        if cond_always_false:
            self.b.jmp(exit_lbl)
            exit_edges: list[tuple[str, dict[str, Val]]] = [(cond_end_lbl, cond_env)]
        else:
            if cond_always_true:
                self.b.jmp(body_lbl)
                exit_edges = []
            else:
                self.b.jnz(cond.v, body_lbl, exit_lbl)
                exit_edges = [(cond_end_lbl, cond_env)]

            self.open(body_lbl)
            self._loops.append(loop_ctx)
            self._lower_stmts(s.body)
            self._loops.pop()
            if not self.terminated:
                loop_ctx.cont_edges.append((self.cur.label, dict(self._env)))
                self.b.jmp(hdr_lbl)

        self.b.in_loop = prev_in_loop

        # Patch header Phis at the very start of hdr_blk
        phi_insts: list[Phi | Copy] = []
        for name, (dst, mt, init_v) in hdr_phis.items():
            incoming: list[tuple[str, Value]] = [(pre_lbl, init_v)]
            for edge_lbl, edge_env in loop_ctx.cont_edges:
                incoming.append((edge_lbl, edge_env[name].v))
            if len(incoming) == 1:
                phi_insts.append(Copy(dst, _ty(mt), init_v))
            else:
                phi_insts.append(Phi(dst, _ty(mt), tuple(incoming)))
        hdr_blk.insts[0:0] = phi_insts

        exit_edges.extend(loop_ctx.break_edges)
        if not exit_edges:
            return

        self.open(exit_lbl)
        if len(exit_edges) == 1:
            self._env = exit_edges[0][1]
            return

        # Merge all exit edges
        merged: dict[str, Val] = {}
        common_names = set(exit_edges[0][1])
        for _, eenv in exit_edges[1:]:
            common_names &= set(eenv)
        for name in pre_env:
            if name not in common_names:
                continue
            mt = exit_edges[0][1][name].mt
            vals = [(elbl, eenv[name].v) for elbl, eenv in exit_edges]
            first_v = vals[0][1]
            if all(v == first_v for _, v in vals):
                merged[name] = exit_edges[0][1][name]
            else:
                d = self.b.tmp()
                self.b.emit(Phi(d, _ty(mt), tuple(vals)))
                merged[name] = Val(d, mt)
        self._env = merged


##
# Temporary unsigned div/rem MIR Bin subclasses (until promoted to paal/mir/nodes.py)

from paal.mir.nodes import Bin


class _Udiv(Bin):
    op = 'udiv'


class _Urem(Bin):
    op = 'urem'


##
# Public entry points


def compile_ast(
        fn: types.FunctionType,
        syms: ta.Mapping[str, int],
        *,
        name: str | None = None,
        spec: ta.Mapping[str, int | bool | float] | None = None,
        inline_refcounts: bool | ta.Literal['loops', 'hot'] = 'hot',
) -> Function:
    """Compile a `@mir_fn` Python function's AST into a legalized, renderable MIR `Function`."""

    fdef = _parse_fn(fn)
    ns = dict(fn.__globals__)
    spec_map = dict(spec) if spec else {}
    ret_mt = _Compiler(FunctionBuilder('_tmp', ret=None, params=[]), syms)._resolve_mtype(fdef.returns, ns)

    params: list[tuple[Ty, str]] = []
    param_mts: list[tuple[str, MType]] = []
    for p in fdef.args.args:
        if p.arg in spec_map:
            ns[p.arg] = spec_map[p.arg]
            continue
        pmt = _Compiler(FunctionBuilder('_tmp', ret=None, params=[]), syms)._resolve_mtype(p.annotation, ns)
        params.append((_ty(pmt), p.arg))
        param_mts.append((p.arg, pmt))

    fn_name = name or fn.__name__
    b = FunctionBuilder(fn_name, ret=ret_mt.ty, params=params)
    entry = b.block('entry')
    cc = _Compiler(b, syms, label_prefix='m', alloc_block=entry)
    for pname, pmt in param_mts:
        cc._env[pname] = Val(b.param(pname), pmt)
    declared = _scan_declared_types(fdef.body, lambda a: cc._resolve_mtype(a, ns))
    cc._fns.append(_FnCtx(ret_mt=ret_mt, inline_exit=None, inline_returns=[], ns=ns, declared=declared))
    cc._lower_stmts(fdef.body)
    if not cc.terminated:
        if ret_mt is void:
            b.ret(None)
        else:
            raise RuntimeError(f'non-void function {fn_name} may reach end without return')
    return legalize(b.fn, syms, inline_refcounts=inline_refcounts)


def emit_inline(
        fn: types.FunctionType,
        b: FunctionBuilder,
        syms: ta.Mapping[str, int],
        args: ta.Sequence[tuple[Value, MType]],
        *,
        spec: ta.Mapping[str, int | bool | float] | None = None,
        label_prefix: str = 'inl',
) -> Value | None:
    """Emit a `@mir_inline` / `@mir_fn` function inline directly into an active `FunctionBuilder`."""

    fdef = _parse_fn(fn)
    ns = dict(fn.__globals__)
    if spec:
        ns.update(spec)
    cc = _Compiler(b, syms, label_prefix=label_prefix, alloc_block=b.fn.blocks[0])
    ret_mt = cc._resolve_mtype(fdef.returns, ns)

    spec_keys = set(spec) if spec else set()
    rt_params = [p for p in fdef.args.args if p.arg not in spec_keys]
    if len(args) != len(rt_params):
        raise TypeError(f'{fn.__name__} expects {len(rt_params)} runtime args, got {len(args)}')

    exit_lbl = cc.new_label(f'inl_done_{fn.__name__}')
    for p, (av, amt) in zip(rt_params, args):
        pmt = cc._resolve_mtype(p.annotation, ns)
        cc._env[p.arg] = cc._cast(Val(av, amt), pmt)

    declared = _scan_declared_types(fdef.body, lambda a: cc._resolve_mtype(a, ns))
    ctx = _FnCtx(ret_mt=ret_mt, inline_exit=exit_lbl, inline_returns=[], ns=ns, declared=declared)
    cc._fns.append(ctx)
    cc._lower_stmts(fdef.body)
    if not cc.terminated:
        if ret_mt is not void:
            raise RuntimeError(f'non-void inlined function {fn.__name__} fell off the end')
        ctx.inline_returns.append((cc.cur.label, None))
        b.jmp(exit_lbl)
    cc._fns.pop()

    cc.open(exit_lbl)
    if ret_mt is void:
        return None
    if len(ctx.inline_returns) == 1:
        rv = ctx.inline_returns[0][1]
        assert rv is not None
        return rv.v
    dst = b.tmp()
    incoming = tuple((lbl, v.v) for lbl, v in ctx.inline_returns if v is not None)
    b.emit(Phi(dst, _ty(ret_mt), incoming))
    return dst


@dc.dataclass(frozen=True)
class CompiledStub:
    name: str
    addr: int
    size: int
    mem: _rt.CodeMemory


def compile_stub(
        fn: types.FunctionType,
        syms: ta.Mapping[str, int] | None = None,
        *,
        name: str | None = None,
        spec: ta.Mapping[str, int | bool | float] | None = None,
        arch: str | None = None,
        via_text: bool = False,
) -> CompiledStub:
    """Compile a `@mir_fn` function into executable `CodeMemory`."""

    if syms is None:
        syms = SymbolTable(_rt.get_helper_addrs())
    if arch is None:
        arch = get_native_target().arch
    mir_fn = compile_ast(fn, syms, name=name, spec=spec)
    code = assemble(mir_fn, arch=arch, via_text=via_text)
    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()
    return CompiledStub(name=name or fn.__name__, addr=mem.addr, size=len(code), mem=mem)


class StubCache:
    """Thread-safe immortal cache of compiled native stubs."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stubs: dict[tuple[str, str], CompiledStub] = {}

    def get(
            self,
            fn: types.FunctionType,
            syms: ta.Mapping[str, int],
            *,
            name: str | None = None,
            spec: ta.Mapping[str, int | bool | float] | None = None,
            arch: str | None = None,
    ) -> CompiledStub:
        a = arch or get_native_target().arch
        n = name or fn.__name__
        key = (n, a)
        hit = self._stubs.get(key)
        if hit is not None:
            return hit
        with self._lock:
            hit = self._stubs.get(key)
            if hit is not None:
                return hit
            stub = compile_stub(fn, syms, name=n, spec=spec, arch=a)
            self._stubs[key] = stub
            return stub
