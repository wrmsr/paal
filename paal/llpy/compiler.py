"""
Typed-Python AST -> SSA MIR compiler (`paal/llpy/compiler.py`).

Parses `@mir_fn` / `@mir_inline` Python functions strictly from AST (never executing them as Python) and lowers them
to `paal.mir.Function` SSA IR — emitting either immortal native stubs in `CodeMemory` or inline MIR directly into a
caller's `FunctionBuilder` / `FrameFunctionBuilder`.
"""
import ast
import ctypes as ct
import inspect
import io
import struct
import textwrap
import threading
import types
import typing as ta

from .. import _rt
from ..clean import defer_clean_warm
from ..clean import get_scratch_cache
from ..clean import is_scratch_thread
from ..cpy.layout import object_layout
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
from ..cpy.pipeline import legalize
from ..mir.backend import assemble
from ..mir.builder import FunctionBuilder
from ..mir.nodes import Alloc
from ..mir.nodes import Block
from ..mir.nodes import Const
from ..mir.nodes import Conv
from ..mir.nodes import Copy
from ..mir.nodes import Function
from ..mir.nodes import Phi
from ..mir.nodes import Temp
from ..mir.nodes import Ty
from ..mir.nodes import Value
from ..targets import get_native_target
from ..utils import check
from ..utils import dataclasses as dc
from .types import C_SIGS
from .types import MTYPES
from .types import RT_SIGS
from .types import ArrayField
from .types import CStruct
from .types import Field
from .types import MType


##
# Relocation-free constant pools (non-GC scalar floats and C string buffers)


_FLOAT_FVAL_OFFSET = _rt.get_float_layout()['fval_offset']
_BYTES_SVAL_OFFSET = _rt.get_ll_layout()['bytes_sval_offset']
_STRUCT_Q = struct.Struct('<Q')
_STRUCT_D = struct.Struct('<d')
_PINNED_FLOATS: dict[int, float] = {}
_PINNED_CSTRS: dict[str, bytes] = {}
_POOL_LOCK = threading.Lock()


def _pin_float(val: float) -> int:
    bits = _STRUCT_Q.unpack(_STRUCT_D.pack(val))[0]
    obj = _PINNED_FLOATS.get(bits)
    if obj is None:
        with _POOL_LOCK:
            obj = _PINNED_FLOATS.get(bits)
            if obj is None:
                obj = float(val)
                _PINNED_FLOATS[bits] = obj

    return id(obj) + _FLOAT_FVAL_OFFSET


def _pin_cstr(text: str) -> int:
    buf = _PINNED_CSTRS.get(text)
    if buf is None:
        with _POOL_LOCK:
            buf = _PINNED_CSTRS.get(text)
            if buf is None:
                # Plain `bytes` is non-GC-tracked and always NUL-terminated at `id(buf) + _BYTES_SVAL_OFFSET`.
                buf = text.encode('utf-8')
                _PINNED_CSTRS[text] = buf

    return id(buf) + _BYTES_SVAL_OFFSET


##
# AST helpers (no persistent global AST cache or `linecache` pollution -> zero Python GC heap overhead)


_OPEN = io.open


def _read_fn_source(fn: types.FunctionType) -> str:
    # Read source directly from disk without populating stdlib `linecache.cache` (which would pin entire 4 MB
    # compiler-worker mimalloc segments with permanent source-line lists) and using `io.open` captured at import time
    # so user code mocking `builtins.open` is never intercepted by background JIT compile threads.
    filename = inspect.getsourcefile(fn)
    if filename is not None:
        try:
            with _OPEN(filename, encoding='utf-8') as f:
                lines = f.readlines()
            lnum = fn.__code__.co_firstlineno - 1
            if 0 <= lnum < len(lines):
                return ''.join(inspect.getblock(lines[lnum:]))
        except OSError:
            pass
    return inspect.getsource(fn)


def _parse_src(src: str, fn: types.FunctionType) -> ast.FunctionDef:
    mod = ast.parse(src)
    if len(mod.body) != 1 or not isinstance(mod.body[0], ast.FunctionDef):
        raise ValueError(f'expected a single function definition for {fn!r}')
    return mod.body[0]


def _parse_fn(fn: types.FunctionType) -> ast.FunctionDef:
    src = textwrap.dedent(_read_fn_source(fn))
    return _parse_src(src, fn)


# Cache ONLY the dedented source `str` (non-GC) globally; parsed ASTs live strictly in an ephemeral per-scratch-thread
# cache (on `paal-scratch`) or an explicit compile-scoped thread-local cache (outside `paal-scratch`) that clears when
# the scope exits (eliminating ~10,600 permanent AST/dict/list GC objects while avoiding repeated `ast.parse` calls).
_INLINE_SRC_CACHE: dict[types.FunctionType, str] = {}
_INLINE_SRC_LOCK = threading.Lock()
_SCOPED_AST_TLS = threading.local()


def push_inline_ast_cache() -> dict[types.FunctionType, ast.FunctionDef] | None:
    """Activate an ephemeral thread-local AST cache outside `paal-scratch`; returns the previous cache (if any)."""

    if is_scratch_thread():
        return None
    prev: dict[types.FunctionType, ast.FunctionDef] | None = getattr(_SCOPED_AST_TLS, 'cache', None)
    if prev is None:
        _SCOPED_AST_TLS.cache = {}
    return prev


def pop_inline_ast_cache(prev: dict[types.FunctionType, ast.FunctionDef] | None) -> None:
    """Restore/clear the ephemeral thread-local AST cache pushed by `push_inline_ast_cache()`."""

    if is_scratch_thread():
        return
    if prev is None:
        cur: dict[types.FunctionType, ast.FunctionDef] | None = getattr(_SCOPED_AST_TLS, 'cache', None)
        if cur is not None:
            cur.clear()
        _SCOPED_AST_TLS.cache = None
    else:
        _SCOPED_AST_TLS.cache = prev


def _warm_inline_src(fn: types.FunctionType) -> None:
    if fn in _INLINE_SRC_CACHE:
        return
    src = textwrap.dedent(_read_fn_source(fn))
    with _INLINE_SRC_LOCK:
        _INLINE_SRC_CACHE.setdefault(fn, src)


def _parse_inline_fn(fn: types.FunctionType) -> ast.FunctionDef:
    """Parse `@mir_inline` helper from cached source `str`, reusing AST within the active scratch/compile scope."""

    ast_cache = get_scratch_cache('llpy_inline_ast')
    if ast_cache is None:
        ast_cache = getattr(_SCOPED_AST_TLS, 'cache', None)
    if ast_cache is not None:
        cached_ast = ast_cache.get(fn)
        if cached_ast is not None:
            return cached_ast

    src = _INLINE_SRC_CACHE.get(fn)
    if src is None:
        src = textwrap.dedent(_read_fn_source(fn))
        if is_scratch_thread():
            defer_clean_warm(_warm_inline_src, fn)
        else:
            with _INLINE_SRC_LOCK:
                src = _INLINE_SRC_CACHE.setdefault(fn, src)

    parsed = _parse_src(src, fn)
    if ast_cache is not None:
        ast_cache[fn] = parsed
    return parsed


def _assigned_names(stmts: list[ast.stmt]) -> list[str]:
    seen: list[str] = []
    seen_set: set[str] = set()
    stack: list[list[ast.stmt]] = [stmts]
    while stack:
        for s in stack.pop():
            if isinstance(s, ast.Assign):
                for t in s.targets:
                    if isinstance(t, ast.Name) and t.id not in seen_set:
                        seen_set.add(t.id)
                        seen.append(t.id)

            elif isinstance(s, ast.AnnAssign):
                if isinstance(s.target, ast.Name) and s.value is not None and s.target.id not in seen_set:
                    seen_set.add(s.target.id)
                    seen.append(s.target.id)

            elif isinstance(s, ast.AugAssign):
                if isinstance(s.target, ast.Name) and s.target.id not in seen_set:
                    seen_set.add(s.target.id)
                    seen.append(s.target.id)

            elif isinstance(s, (ast.If, ast.While)):
                if s.orelse:
                    stack.append(s.orelse)
                if s.body:
                    stack.append(s.body)

    return seen


def _scan_declared_types(
        stmts: list[ast.stmt],
        resolve: ta.Callable[[ast.expr | None], MType],
) -> dict[str, MType]:
    out: dict[str, MType] = {}
    stack: list[list[ast.stmt]] = [stmts]
    while stack:
        for s in stack.pop():
            if isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name):
                mt = resolve(s.annotation)
                if s.target.id in out and out[s.target.id] != mt:
                    raise TypeError(
                        f'conflicting annotations for {s.target.id!r}: {out[s.target.id].name} vs {mt.name}',
                    )

                out[s.target.id] = mt

            elif isinstance(s, (ast.If, ast.While)):
                if s.orelse:
                    stack.append(s.orelse)
                if s.body:
                    stack.append(s.body)

    return out


_C_SYMBOL_ALIASES: dict[str, str] = {
    'PyUnicode_Equal': '_PyUnicode_Equal',
    'PyUnicode_JoinArray': '_PyUnicode_JoinArray',
    'PyDict_SetItem_KnownHash': '_PyDict_SetItem_KnownHash',
    'PyDict_SetItem_KnownHash_LockHeld': '_PyDict_SetItem_KnownHash_LockHeld',
    'PyDict_GetItemRef_KnownHash_LockHeld': '_PyDict_GetItemRef_KnownHash_LockHeld',
    'PyDict_MergeUniq': '_PyDict_MergeUniq',
    'PyList_ExtendInternal': '_PyList_Extend',
    'PyList_AppendTakeRefListResize': '_PyList_AppendTakeRefListResize',
    'PyEval_LoadGlobalStackRef': '_PyEval_LoadGlobalStackRef',
    'PyEval_LoadName': '_PyEval_LoadName',
    'PyEval_ImportName': '_PyEval_ImportName',
    'PyEval_LazyImportName': '_PyEval_LazyImportName',
    'PyEval_ImportFrom': '_PyEval_ImportFrom',
    'PyEval_LazyImportFrom': '_PyEval_LazyImportFrom',
    'PyLazyImport_Reify': '_PyLazyImport_Reify',
    'PyEval_GetIter': '_PyEval_GetIter',
    'PyForIter_VirtualIteratorNext': '_PyForIter_VirtualIteratorNext',
    'PyEval_GetAwaitable': '_PyEval_GetAwaitable',
    'PyEval_GetANext': '_PyEval_GetANext',
    'PyEval_UnpackIterableStackRef': '_PyEval_UnpackIterableStackRef',
    'PyEval_FormatExcCheckArg': '_PyEval_FormatExcCheckArg',
    'PyEval_FormatExcUnbound': '_PyEval_FormatExcUnbound',
    'PyEval_FormatKwargsError': '_PyEval_FormatKwargsError',
    'PyEval_CheckExceptTypeValid': '_PyEval_CheckExceptTypeValid',
    'PyEval_EvalFrameDefault': '_PyEval_EvalFrameDefault',
    'PyFunction_SetVersion': '_PyFunction_SetVersion',
    'PySuper_Lookup': '_PySuper_Lookup',
    'PyErr_SetRaisedExceptionInternal': '_PyErr_SetRaisedException',
    'PyType_LookupRef': '_PyType_LookupRef',
    'PyObjectArray_FromStackRefArray': '_PyObjectArray_FromStackRefArray',
    'PyObjectArray_Free': '_PyObjectArray_Free',
    'Py_CheckFunctionResult': '_Py_CheckFunctionResult',
    'PyGen_FetchStopIterationValue': '_PyGen_FetchStopIterationValue',
    'PyObject_LookupSpecialMethod': '_PyObject_LookupSpecialMethod',
    'PyEval_SpecialMethodCanSuggest': '_PyEval_SpecialMethodCanSuggest',
    'Py_HandlePending': '_Py_HandlePending',
}


_RESOLVED_C_SYMS: dict[str, int] = {}


def _resolve_c_symbol(name: str, syms: ta.Mapping[str, int]) -> int:
    name = _C_SYMBOL_ALIASES.get(name, name)
    if name in syms:
        return syms[name]

    cached = _RESOLVED_C_SYMS.get(name)
    if cached is not None:
        return cached

    from ..symbols import cpython_symbol_addr  # noqa: PLC0415

    try:
        addr = cpython_symbol_addr(name)
    except AttributeError:
        sym = getattr(ct.CDLL(None), name)
        val = ct.cast(sym, ct.c_void_p).value
        if val is None:
            raise AttributeError(f'symbol {name!r} resolved to NULL') from None
        addr = val

    _RESOLVED_C_SYMS[name] = addr
    return addr


##
# What an inline site says of the objects it passes (`emit_inline`'s `exact`)


_OB_TYPE_OFFSET = object_layout().ob_type_offset
_TPFLAGS_IMMUTABLETYPE = 1 << 8
_TPFLAGS_HEAPTYPE = 1 << 9


def exact_type_addr(cls: type) -> int:
    """
    What `ob_type` holds in an object that is exactly a `cls`, for the classes it can be said of once and for all: the
    interpreter's own static types. No object of one becomes anything else (`__class__` is refused) and the type lives
    as long as the process, so its address is a constant of the code. Not a heap type (a class statement's, a
    namedtuple's: `__class__` may be assigned), and not a module (the one static type whose objects may change class).
    """

    check.isinstance(cls, type)
    flags = cls.__flags__
    if (flags & _TPFLAGS_HEAPTYPE) or not (flags & _TPFLAGS_IMMUTABLETYPE) or issubclass(cls, types.ModuleType):
        raise TypeError(f'not a type an object is exactly of for good: {cls!r}')
    return id(cls)


##
# Typed IR value wrapper & helpers


@dc.dataclass(frozen=True, slots=True)
class Val:
    v: Value
    mt: MType
    cval: int | float | bool | None = None


_LOAD_INTRINSICS: dict[str, MType] = {
    'load_i64': MTYPES['i64'],
    'load_u64': MTYPES['u64'],
    'load_i32': MTYPES['i32'],
    'load_u32': MTYPES['u32'],
    'load_i16': MTYPES['i16'],
    'load_u16': MTYPES['u16'],
    'load_i8': MTYPES['i8'],
    'load_u8': MTYPES['u8'],
    'load_f64': MTYPES['f64'],
    'load_ptr': MTYPES['ptr'],
    'load_sr': MTYPES['sr'],
}

_ATOMIC_LOAD_RELAXED_INTRINSICS: dict[str, MType] = {
    'atomic_load_i8_relaxed': MTYPES['i8'],
    'atomic_load_u8_relaxed': MTYPES['u8'],
    'atomic_load_i16_relaxed': MTYPES['i16'],
    'atomic_load_i32_relaxed': MTYPES['i32'],
    'atomic_load_u32_relaxed': MTYPES['u32'],
    'atomic_load_u64_relaxed': MTYPES['u64'],
    'atomic_load_i64_relaxed': MTYPES['i64'],
    'atomic_load_ptr_relaxed': MTYPES['ptr'],
}

_ATOMIC_STORE_RELAXED_INTRINSICS: dict[str, MType] = {
    'atomic_store_i8_relaxed': MTYPES['i8'],
    'atomic_store_u8_relaxed': MTYPES['u8'],
    'atomic_store_i16_relaxed': MTYPES['i16'],
    'atomic_store_i32_relaxed': MTYPES['i32'],
    'atomic_store_u32_relaxed': MTYPES['u32'],
    'atomic_store_u64_relaxed': MTYPES['u64'],
    'atomic_store_i64_relaxed': MTYPES['i64'],
    'atomic_store_ptr_relaxed': MTYPES['ptr'],
}

_STORE_INTRINSICS: dict[str, MType] = {
    'store_i64': MTYPES['i64'],
    'store_u64': MTYPES['u64'],
    'store_i32': MTYPES['i32'],
    'store_u32': MTYPES['u32'],
    'store_i16': MTYPES['i16'],
    'store_u16': MTYPES['u16'],
    'store_i8': MTYPES['i8'],
    'store_u8': MTYPES['u8'],
    'store_f64': MTYPES['f64'],
    'store_ptr': MTYPES['ptr'],
    'store_sr': MTYPES['sr'],
}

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


@dc.dataclass(slots=True)
class _LoopCtx:
    hdr_label: str
    exit_label: str
    cont_edges: list[tuple[str, dict[str, Val]]]
    break_edges: list[tuple[str, dict[str, Val]]]


@dc.dataclass(slots=True)
class _FnCtx:
    ret_mt: MType
    inline_exit: str | None
    inline_returns: list[tuple[str, Val | None]]
    ns: dict[str, ta.Any]
    declared: dict[str, MType]


##
# AST -> SSA MIR Compiler


class _Compiler:
    def __init__(
            self,
            b: FunctionBuilder,
            syms: ta.Mapping[str, int],
            *,
            arch: str = '',
            label_prefix: str = 'm',
            alloc_block: Block | None = None,
            stub_resolver: ta.Callable[[types.FunctionType], int] | None = None,
    ) -> None:
        self.b = b
        self.syms = syms
        self.arch = arch or get_native_target().arch
        self._lbl_prefix = label_prefix
        self._lbl_n = 0
        self._alloc_block = alloc_block
        self._stub_resolver = stub_resolver
        self._env: dict[str, Val] = {}
        self._loops: list[_LoopCtx] = []
        self._fns: list[_FnCtx] = []
        self._cold_depth = 0
        self._ast_cache: dict[types.FunctionType, ast.FunctionDef] = {}
        # the objects the inline site vouched for: the MIR value that points at one -> its type's address. By the
        # value, not the name: it is the same object under a cast, another name, a helper's parameter.
        self._exact: dict[Value, int] = {}

    def _fdef(self, fn: types.FunctionType) -> ast.FunctionDef:
        fd = self._ast_cache.get(fn)
        if fd is None:
            fd = _parse_inline_fn(fn)
            self._ast_cache[fn] = fd

        return fd

    @property
    def cur(self) -> Block:
        b = self.b.cur_block
        if b is None:
            raise RuntimeError('no current block')
        return b

    @property
    def terminated(self) -> bool:
        b = self.b.cur_block
        return b is not None and b.term is not None

    def new_label(self, hint: str = '') -> str:
        self._lbl_n += 1
        return f'{self._lbl_prefix}_{self._lbl_n}_{hint}' if hint else f'{self._lbl_prefix}_{self._lbl_n}'

    def open(self, label: str, *, cold: bool | None = None) -> Block:
        is_cold = (self._cold_depth > 0) if cold is None else cold
        return self.b.block(label, cold=is_cold)

    def _hoist_alloc8(self, size: int) -> Temp:
        t = self.b.tmp()
        blk = self._alloc_block if self._alloc_block is not None else self.b.fn.blocks[0]
        idx = 0
        while idx < len(blk.insts) and isinstance(blk.insts[idx], Phi):
            idx += 1
        blk.insts.insert(idx, Alloc(t, size))
        return t

    # Type annotations

    def _resolve_mtype(self, ann: ast.expr | None, ns: dict[str, ta.Any]) -> MType:
        if ann is None:
            return _VOID
        if isinstance(ann, ast.Constant) and ann.value is None:
            return _VOID

        if isinstance(ann, ast.Name):
            if ann.id in MTYPES:
                return MTYPES[ann.id]
            obj = ns.get(ann.id)
            if isinstance(obj, MType):
                return obj
            if isinstance(obj, type) and issubclass(obj, CStruct):
                return obj.mtype()

        if isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id == 'Ptr':
            return _PTR
        raise TypeError(f'unsupported paal.llpy type annotation: {ast.dump(ann)}')

    # Conversions

    def _cast(self, val: Val, dst: MType) -> Val:
        src = val.mt
        if src == dst:
            return val
        if src.struct is not None and dst is _PTR:
            return Val(val.v, _PTR, val.cval)
        if src is _PTR and dst.struct is not None:
            return Val(val.v, dst, val.cval)

        if src.ty == dst.ty and not src.is_float and not dst.is_float and src.bits == dst.bits:
            c = _mask_const(int(val.cval), dst) if isinstance(val.cval, (int, bool)) else None
            return Val(Const(c) if c is not None else val.v, dst, c)

        if isinstance(val.cval, (int, float, bool)):
            if dst.is_float:
                return self._f64_const(float(val.cval))

            if _is_int(dst):
                ic = _mask_const(int(val.cval), dst)
                return Val(Const(ic), dst, ic)

        b = self.b
        if src.is_float and _is_int(dst):
            t = b.tmp()
            b.emit(Conv(t, _ty(dst), 'dtosi' if dst.signed else 'dtoui', val.v))
            return Val(t, dst)

        if _is_int(src) and dst.is_float:
            op = ('sltof' if src.signed else 'ultof') if src.ty is Ty.L else ('swtof' if src.signed else 'uwtof')
            t = b.tmp()
            b.emit(Conv(t, Ty.D, op, val.v))
            return Val(t, _F64)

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
                return Val(b.cmp('cnel', val.v, 0, ty=Ty.W), _BOOL)
            return Val(b.copy(val.v, ty=Ty.W), dst)

        if src.ty is Ty.W and dst.ty is Ty.W:
            if dst.bits == 1:
                return Val(b.cmp('cnew', val.v, 0, ty=Ty.W), _BOOL)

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
        return Val(self.b.load(_pin_float(val), ty=Ty.D), _F64, val)

    def _to_cond(self, val: Val) -> Val:
        if val.mt is _BOOL:
            return val

        if isinstance(val.cval, (int, bool)):
            c = 1 if val.cval else 0
            return Val(Const(c), _BOOL, bool(c))

        if val.mt.ty is Ty.L:
            return Val(self.b.cmp('cnel', val.v, 0, ty=Ty.W), _BOOL)
        if val.mt.ty is Ty.W:
            return Val(self.b.cmp('cnew', val.v, 0, ty=Ty.W), _BOOL)

        if val.mt.is_float:
            z = self._f64_const(0.0)
            return Val(self.b.cmp('cned', val.v, z.v, ty=Ty.W), _BOOL)

        raise TypeError(f'cannot convert {val.mt.name} to condition')

    def _promote_pair(self, a: Val, b: Val) -> tuple[Val, Val, MType]:
        if a.mt == b.mt:
            return a, b, a.mt
        if a.cval is not None and b.cval is None and _is_int(a.mt) and _is_int(b.mt):
            return self._cast(a, b.mt), b, b.mt
        if b.cval is not None and a.cval is None and _is_int(a.mt) and _is_int(b.mt):
            return a, self._cast(b, a.mt), a.mt
        if a.mt.is_float or b.mt.is_float:
            return self._cast(a, _F64), self._cast(b, _F64), _F64
        if a.mt.is_ptr and _is_int(b.mt):
            return a, self._cast(b, _I64), a.mt
        if b.mt.is_ptr and _is_int(a.mt):
            return self._cast(a, _I64), b, b.mt

        if a.mt.ty is Ty.L or b.mt.ty is Ty.L:
            target = _U64 if (not a.mt.signed or not b.mt.signed) else _I64
            return self._cast(a, target), self._cast(b, target), target

        target = _U32 if (not a.mt.signed or not b.mt.signed) else _I32
        return self._cast(a, target), self._cast(b, target), target

    # Static expression resolution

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
                return Val(Const(1 if v else 0), _BOOL, v)
            if isinstance(v, int):
                return Val(Const(v), _I64, v)
            if isinstance(v, float):
                return self._f64_const(v)
            if v is None:
                return Val(Const(0), _PTR, 0)
            raise TypeError(f'unsupported constant: {v!r}')

        if isinstance(node, ast.Name):
            if node.id in self._env:
                return self._env[node.id]
            if node.id == 'NULL':
                return Val(Const(0), _PTR, 0)
            ns = self._fns[-1].ns
            if node.id in ns:
                val = ns[node.id]
                if isinstance(val, bool):
                    return Val(Const(1 if val else 0), _BOOL, val)
                if isinstance(val, int):
                    return Val(Const(val), _I64, val)
                if isinstance(val, float):
                    return self._f64_const(val)
                if val is None:
                    return Val(Const(0), _PTR, 0)

            raise NameError(f'undefined name in paal.llpy: {node.id!r}')

        if isinstance(node, ast.Attribute):
            ok, obj = self._try_const_obj(node)
            if ok and isinstance(obj, (int, bool, float)):
                if isinstance(obj, bool):
                    return Val(Const(1 if obj else 0), _BOOL, obj)
                if isinstance(obj, int):
                    return Val(Const(obj), _I64, obj)
                return self._f64_const(obj)

            base = self._eval(node.value)
            if base.mt.struct is None:
                raise TypeError(f'attribute .{node.attr} on non-struct type {base.mt.name}')
            fld = base.mt.struct.field(node.attr)
            if isinstance(fld, ArrayField):
                addr = self.b.add(base.v, fld.offset) if fld.offset else base.v
                return Val(addr, _PTR)

            if node.attr == 'ob_type' and (tp := self._exact.get(base.v)) is not None:
                # known at the site: a constant like any other, and the tests on it and their dead arms fold away
                check.state(fld.offset == _OB_TYPE_OFFSET and fld.mtype is _PTR)
                return Val(Const(tp), _PTR, tp)

            addr = self.b.add(base.v, fld.offset) if fld.offset else base.v
            ld_atomic = fld.atomic if fld.atomic in ('relaxed', 'acquire') else None
            return Val(self.b.load(addr, ty=_ty(fld.mtype), op=fld.mtype.load_op, atomic=ld_atomic), fld.mtype)

        if isinstance(node, ast.Subscript):
            ok, obj = self._try_const_obj(node)
            if ok and isinstance(obj, (int, bool)):
                if isinstance(obj, bool):
                    return Val(Const(1 if obj else 0), _BOOL, obj)
                return Val(Const(obj), _I64, obj)

            if isinstance(node.value, ast.Attribute):
                base = self._eval(node.value.value)
                if base.mt.struct is not None:
                    fld = base.mt.struct.field(node.value.attr)
                    if isinstance(fld, ArrayField):
                        idx = self._cast(self._eval(node.slice), _I64)
                        addr = self._array_elem_addr(base.v, fld.offset, idx, fld.elem_size)
                        return Val(self.b.load(addr, ty=_ty(fld.elem_type), op=fld.elem_type.load_op), fld.elem_type)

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
                    return Val(self.b.from_bits(self.b.xor(self.b.bits(operand.v), -(1 << 63))), _F64)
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
                    return Val(Const(1 if nv else 0), _BOOL, nv)

                return Val(self.b.cmp('ceqw', c.v, 0, ty=Ty.W), _BOOL)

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

        raise TypeError(f'unsupported expression in paal.llpy: {ast.dump(node)}')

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
            return Val(b.div(lhs.v, rhs.v, ty=ty) if (mt.is_float or mt.signed) else b.udiv(lhs.v, rhs.v, ty=ty), mt)
        if isinstance(op, ast.Mod):
            return Val(b.rem(lhs.v, rhs.v, ty=ty) if mt.signed else b.urem(lhs.v, rhs.v, ty=ty), mt)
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
        if len(node.ops) == 1 and isinstance(node.ops[0], (ast.In, ast.NotIn)):
            comp = node.comparators[0]
            if not isinstance(comp, ast.Tuple) or not comp.elts:
                raise TypeError('`in` / `not in` requires a non-empty tuple literal in paal.llpy')
            lhs = self._eval(node.left)
            neg = isinstance(node.ops[0], ast.NotIn)
            hit = self._cmp_pair(ast.Eq(), lhs, self._eval(comp.elts[0]))
            for elt in comp.elts[1:]:
                step = self._cmp_pair(ast.Eq(), lhs, self._eval(elt))
                if isinstance(hit.cval, bool) and isinstance(step.cval, bool):
                    bval = hit.cval or step.cval
                    hit = Val(Const(1 if bval else 0), _BOOL, bval)
                else:
                    hit = Val(self.b.or_(hit.v, step.v, ty=Ty.W), _BOOL)

            if neg:
                if isinstance(hit.cval, bool):
                    nv = not hit.cval
                    return Val(Const(1 if nv else 0), _BOOL, nv)

                return Val(self.b.cmp('ceqw', hit.v, 0, ty=Ty.W), _BOOL)

            return hit

        if len(node.ops) != 1:
            left = self._eval(node.left)
            acc: Val | None = None
            for op, comp_node in zip(node.ops, node.comparators):
                right = self._eval(comp_node)
                step = self._cmp_pair(op, left, right)
                acc = step if acc is None else Val(self.b.and_(acc.v, step.v, ty=Ty.W), _BOOL)
                left = right

            return check.not_none(acc)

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
            return Val(Const(1 if ans else 0), _BOOL, ans)

        lv = self.b.copy(lhs.v, ty=_ty(mt)) if isinstance(lhs.v, Const) and isinstance(rhs.v, Const) else lhs.v
        return Val(self.b.cmp(_cmp_mnemonic(op, mt), lv, rhs.v, ty=Ty.W), _BOOL)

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
            self.b.emit(Phi(dst, Ty.W, ((from_lhs, Const(0 if is_and else 1)), (from_rhs, rval.v))))
            val = Val(dst, _BOOL)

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
        if vt.mt != vf.mt:
            if vt.cval is not None and _is_int(vt.mt) and _is_int(vf.mt):
                vt = Val(Const(_mask_const(int(vt.cval), vf.mt)), vf.mt)

            elif vf.cval is not None and _is_int(vf.mt) and _is_int(vt.mt):
                vf = Val(Const(_mask_const(int(vf.cval), vt.mt)), vt.mt)

            elif vt.mt.is_ptr and vf.mt.is_ptr:
                vt, vf = Val(vt.v, _PTR), Val(vf.v, _PTR)

            else:
                raise TypeError(f'mismatched ternary types: {vt.mt.name} vs {vf.mt.name}')

        dst = self.b.tmp()
        self.b.emit(Phi(dst, _ty(vt.mt), ((lt, vt.v), (lf, vf.v))))
        return Val(dst, vt.mt)

    # Calls & Intrinsics

    def _eval_call(self, node: ast.Call) -> Val:
        if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
            ns_name = node.func.value.id
            sym = node.func.attr
            if ns_name == 'cpy':
                ret_mt, arg_mts = C_SIGS[sym]
                c_addr = _resolve_c_symbol(sym, self.syms)
                return self._emit_c_call(Const(c_addr), ret_mt, arg_mts, node.args)

            if ns_name == 'rt':
                ret_mt, arg_mts = RT_SIGS[sym]
                return self._emit_c_call(Const(self.syms[sym]), ret_mt, arg_mts, node.args)

        if not isinstance(node.func, ast.Name):
            raise TypeError(f'unsupported call target: {ast.dump(node.func)}')
        name = node.func.id

        if name in ('unlikely', 'likely'):
            return self._to_cond(self._eval(node.args[0]))

        if name in MTYPES:
            return self._cast(self._eval(node.args[0]), MTYPES[name])

        if name in _LOAD_INTRINSICS:
            mt = _LOAD_INTRINSICS[name]
            addr = self._addr_arg(node.args)
            return Val(self.b.load(addr, ty=_ty(mt), op=mt.load_op), mt)

        if name in _ATOMIC_LOAD_RELAXED_INTRINSICS:
            mt = _ATOMIC_LOAD_RELAXED_INTRINSICS[name]
            addr = self._addr_arg(node.args)
            return Val(self.b.load(addr, ty=_ty(mt), op=mt.load_op, atomic='relaxed'), mt)

        if name in _ATOMIC_STORE_RELAXED_INTRINSICS:
            mt = _ATOMIC_STORE_RELAXED_INTRINSICS[name]
            if len(node.args) == 2:
                addr = self._cast(self._eval(node.args[0]), _PTR).v
                val = self._cast(self._eval(node.args[1]), mt)

            elif len(node.args) == 3:
                base = self._cast(self._eval(node.args[0]), _PTR).v
                off = self._cast(self._eval(node.args[1]), _I64)
                addr = self._add_off(base, off)
                val = self._cast(self._eval(node.args[2]), mt)

            else:
                raise TypeError(f'{name} expects 2 or 3 args')

            self.b.store(val.v, addr, ty=_ty(mt), op=mt.store_op, atomic='relaxed')
            return Val(Const(0), _VOID)

        if name in _STORE_INTRINSICS:
            mt = _STORE_INTRINSICS[name]
            if len(node.args) == 2:
                addr = self._cast(self._eval(node.args[0]), _PTR).v
                val = self._cast(self._eval(node.args[1]), mt)

            elif len(node.args) == 3:
                base = self._cast(self._eval(node.args[0]), _PTR).v
                off = self._cast(self._eval(node.args[1]), _I64)
                addr = self._add_off(base, off)
                val = self._cast(self._eval(node.args[2]), mt)

            else:
                raise TypeError(f'{name} expects 2 or 3 args')

            self.b.store(val.v, addr, ty=_ty(mt), op=mt.store_op)
            return Val(Const(0), _VOID)

        if name == 'stack_alloc':
            sz = self._eval(node.args[0])
            if not isinstance(sz.cval, int):
                raise TypeError('stack_alloc size must be a compile-time constant int')
            return Val(self._hoist_alloc8(int(sz.cval)), _PTR)

        if name == 'cstr':
            if not (
                    len(node.args) == 1 and
                    isinstance(node.args[0], ast.Constant) and
                    isinstance(node.args[0].value, str)
            ):
                raise TypeError('cstr expects a string literal')

            a = _pin_cstr(node.args[0].value)
            return Val(Const(a), _PTR, a)

        if name == 'f64_bits':
            v = self._cast(self._eval(node.args[0]), _F64)
            return Val(self.b.bits(v.v), _U64)

        if name == 'f64_from_bits':
            v = self._cast(self._eval(node.args[0]), _U64)
            return Val(self.b.from_bits(v.v), _F64)

        if name == 'call_ptr':
            fn_val = self._cast(self._eval(node.args[0]), _PTR)
            ret_mt = self._resolve_mtype(node.args[1], self._fns[-1].ns)
            arg_pairs: list[tuple[Ty, Value]] = []
            for arg_node in node.args[2:]:
                if not isinstance(arg_node, ast.Tuple) or len(arg_node.elts) != 2:
                    raise TypeError('call_ptr args must be (mtype, expr) tuples')
                amt = self._resolve_mtype(arg_node.elts[0], self._fns[-1].ns)
                av = self._cast(self._eval(arg_node.elts[1]), amt)
                arg_pairs.append((_ty(amt), av.v))

            res = self.b.call(fn_val.v, arg_pairs, ty=ret_mt.ty)
            return Val(res if res is not None else Const(0), ret_mt)

        if name == 'stub_call':
            ok, target_fn = self._try_const_obj(node.args[0])
            if not (ok and isinstance(target_fn, types.FunctionType)):
                raise TypeError('stub_call first argument must be a @mir_fn function')
            return self._emit_stub_call(target_fn, node.args[1:])

        # CPython refcount / stackref macros
        if name == 'incref':
            obj = self._cast(self._eval(node.args[0]), _PTR)
            tid = self._cast(self._eval(node.args[1]), _U64)
            self.b.emit(Incref(None, (obj.v, tid.v)))
            return Val(Const(0), _VOID)

        if name == 'decref':
            obj = self._cast(self._eval(node.args[0]), _PTR)
            tid = self._cast(self._eval(node.args[1]), _U64)
            self.b.emit(Decref(None, (obj.v, tid.v)))
            return Val(Const(0), _VOID)

        if name == 'sr_new':
            obj = self._cast(self._eval(node.args[0]), _PTR)
            tid = self._cast(self._eval(node.args[1]), _U64)
            d = self.b.tmp()
            self.b.emit(SrNew(d, (obj.v, tid.v)))
            return Val(d, _SR)

        if name == 'sr_dup':
            ref = self._cast(self._eval(node.args[0]), _SR)
            tid = self._cast(self._eval(node.args[1]), _U64)
            d = self.b.tmp()
            self.b.emit(SrDup(d, (ref.v, tid.v)))
            return Val(d, _SR)

        if name == 'sr_steal':
            obj = self._cast(self._eval(node.args[0]), _PTR)
            d = self.b.tmp()
            self.b.emit(SrSteal(d, (obj.v,)))
            return Val(d, _SR)

        if name == 'sr_borrow':
            ref = self._cast(self._eval(node.args[0]), _SR)
            d = self.b.tmp()
            self.b.emit(SrBorrow(d, (ref.v,)))
            return Val(d, _SR)

        if name == 'sr_as_obj_borrow':
            ref = self._cast(self._eval(node.args[0]), _SR)
            d = self.b.tmp()
            self.b.emit(SrAsObjBorrow(d, (ref.v,)))
            return Val(d, _PTR)

        if name == 'sr_as_obj_steal':
            ref = self._cast(self._eval(node.args[0]), _SR)
            tid = self._cast(self._eval(node.args[1]), _U64)
            d = self.b.tmp()
            self.b.emit(SrAsObjSteal(d, (ref.v, tid.v)))
            return Val(d, _PTR)

        if name == 'sr_close':
            ref = self._cast(self._eval(node.args[0]), _SR)
            tid = self._cast(self._eval(node.args[1]), _U64)
            self.b.emit(SrClose(None, (ref.v, tid.v)))
            return Val(Const(0), _VOID)

        if name == 'sr_xclose':
            ref = self._cast(self._eval(node.args[0]), _SR)
            tid = self._cast(self._eval(node.args[1]), _U64)
            self.b.emit(SrXClose(None, (ref.v, tid.v)))
            return Val(Const(0), _VOID)

        if name == 'sr_try_new_compare':
            src = self._cast(self._eval(node.args[0]), _PTR)
            obj = self._cast(self._eval(node.args[1]), _PTR)
            tid = self._cast(self._eval(node.args[2]), _U64)
            d = self.b.tmp()
            self.b.emit(SrTryNewCompare(d, (src.v, obj.v, tid.v)))
            return Val(d, _SR)

        if name == 'sr_try_new_compare_strong':
            src = self._cast(self._eval(node.args[0]), _PTR)
            obj = self._cast(self._eval(node.args[1]), _PTR)
            tid = self._cast(self._eval(node.args[2]), _U64)
            owner = self._cast(self._eval(node.args[3]), _PTR).v if len(node.args) > 3 else Const(0)
            d = self.b.tmp()
            self.b.emit(SrTryNewCompareStrong(d, (src.v, obj.v, tid.v, owner)))
            return Val(d, _PTR)

        if name == 'atomic_load_ptr_acquire':
            addr = self._cast(self._eval(node.args[0]), _PTR).v
            return Val(self.b.load(addr, ty=Ty.L, op='ldarl'), _PTR)

        if name == 'atomic_store_ptr_release':
            addr = self._cast(self._eval(node.args[0]), _PTR).v
            pv = self._cast(self._eval(node.args[1]), _PTR).v
            self.b.store(pv, addr, ty=Ty.L, op='stlrl')
            return Val(Const(0), _VOID)

        if name == 'atomic_load_u64_acquire':
            addr = self._cast(self._eval(node.args[0]), _PTR).v
            return Val(self.b.load(addr, ty=Ty.L, op='ldarl'), _U64)

        if name == 'atomic_store_u64_release':
            addr = self._cast(self._eval(node.args[0]), _PTR).v
            uv = self._cast(self._eval(node.args[1]), _U64).v
            self.b.store(uv, addr, ty=Ty.L, op='stlrl')
            return Val(Const(0), _VOID)

        if name == 'atomic_store_u8_release':
            addr = self._cast(self._eval(node.args[0]), _PTR).v
            uv = self._cast(self._eval(node.args[1]), MTYPES['u8']).v
            self.b.store(uv, addr, ty=Ty.W, op='stlrb')
            return Val(Const(0), _VOID)

        if name == 'casb':
            addr = self._cast(self._eval(node.args[0]), _PTR).v
            exp = self._eval(node.args[1])
            des = self._eval(node.args[2])
            if not (isinstance(exp.cval, int) and isinstance(des.cval, int)):
                raise TypeError('casb expected and desired must be compile-time integer constants')
            return Val(self.b.casb(addr, int(exp.cval), int(des.cval)), _BOOL)

        if name == 'mutex_trylock':
            if isinstance(node.args[0], ast.BinOp):
                raise TypeError(
                    'mutex_trylock takes the PyObject* directly (ob_mutex_offset is added automatically)',
                )
            mobj = self._cast(self._eval(node.args[0]), _PTR).v
            moff = _rt.get_ll_layout()['ob_mutex_offset']
            maddr = self.b.add(mobj, moff) if moff else mobj
            return Val(self.b.casb(maddr, 0, 1), _BOOL)

        if name == 'mutex_unlock':
            if isinstance(node.args[0], ast.BinOp):
                raise TypeError(
                    'mutex_unlock takes the PyObject* directly (ob_mutex_offset is added automatically)',
                )
            mobj = self._cast(self._eval(node.args[0]), _PTR).v
            moff = _rt.get_ll_layout()['ob_mutex_offset']
            maddr = self.b.add(mobj, moff) if moff else mobj
            unlocked = self.b.casb(maddr, 1, 0)
            slow_lbl = self.new_label('munlock_slow')
            done_lbl = self.new_label('munlock_done')
            self.b.jnz(unlocked, done_lbl, slow_lbl)
            self._cold_depth += 1
            self.open(slow_lbl)
            self.b.call(Const(_resolve_c_symbol('PyMutex_Unlock', self.syms)), [(Ty.L, maddr)], ty=None)
            self.b.jmp(done_lbl)
            self._cold_depth -= 1
            self.open(done_lbl)
            return Val(Const(0), _VOID)

        ns = self._fns[-1].ns
        target = ns.get(name)
        if isinstance(target, type) and issubclass(target, CStruct):
            return self._cast(self._eval(node.args[0]), target.mtype())

        if isinstance(target, types.FunctionType):
            kind = getattr(target, '_ll_kind', None)
            if kind == 'inline':
                arg_vals = [self._eval(a) for a in node.args]
                return self._inline_helper(target, arg_vals)

            if kind == 'fn':
                if self._stub_resolver is not None:
                    return self._emit_stub_call(target, node.args)
                arg_vals = [self._eval(a) for a in node.args]
                return self._inline_helper(target, arg_vals)

        raise NameError(f'unsupported call in paal.llpy: {name!r}')

    def _emit_stub_call(self, fn: types.FunctionType, arg_nodes: list[ast.expr]) -> Val:
        if self._stub_resolver is None:
            raise RuntimeError(f'stub_call({fn.__name__}) requires a stub_resolver')
        fd = self._fdef(fn)
        ns = fn.__globals__
        ret_mt = self._resolve_mtype(fd.returns, ns)
        arg_mts = tuple(self._resolve_mtype(p.annotation, ns) for p in fd.args.args)
        addr = self._stub_resolver(fn)
        return self._emit_c_call(Const(addr), ret_mt, arg_mts, arg_nodes)

    def _addr_arg(self, args: list[ast.expr]) -> Value:
        base = self._cast(self._eval(args[0]), _PTR).v
        if len(args) == 1:
            return base
        if len(args) == 2:
            return self._add_off(base, self._cast(self._eval(args[1]), _I64))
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
        fdef = self._fdef(fn)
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
            if ret_mt is not _VOID:
                raise RuntimeError(f'non-void function {fn.__name__} fell off the end without return')
            ctx.inline_returns.append((self.cur.label, None))
            self.b.jmp(exit_lbl)

        self._fns.pop()
        self._env = saved_env
        self._loops = saved_loops

        if not ctx.inline_returns:
            return Val(Const(0), ret_mt)
        self.open(exit_lbl)
        if ret_mt is _VOID:
            return Val(Const(0), _VOID)
        if len(ctx.inline_returns) == 1:
            return check.not_none(ctx.inline_returns[0][1])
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
                raise TypeError('chained assignment not supported in paal.llpy')
            self._assign(s.targets[0], self._eval(s.value))
            return

        if isinstance(s, ast.AugAssign):
            if not isinstance(s.target, ast.Name):
                raise TypeError('augmented assignment target must be a local variable')
            cur = self._env[s.target.id]
            fake = ast.BinOp(left=ast.Name(id=s.target.id, ctx=ast.Load()), op=s.op, right=s.value)
            self._env[s.target.id] = self._cast(self._eval_binop(fake), cur.mt)
            return

        if isinstance(s, ast.Return):
            ctx = self._fns[-1]
            if ctx.ret_mt is _VOID:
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

        raise TypeError(f'unsupported statement in paal.llpy: {ast.dump(s)}')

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
            st_atomic = fld.atomic if fld.atomic in ('relaxed', 'release') else None
            self.b.store(v.v, addr, ty=_ty(fld.mtype), op=fld.mtype.store_op, atomic=st_atomic)
            return

        if isinstance(tgt, ast.Subscript) and isinstance(tgt.value, ast.Attribute):
            base = self._eval(tgt.value.value)
            if base.mt.struct is not None:
                fld = base.mt.struct.field(tgt.value.attr)
                if isinstance(fld, ArrayField):
                    idx = self._cast(self._eval(tgt.slice), _I64)
                    addr = self._array_elem_addr(base.v, fld.offset, idx, fld.elem_size)
                    v = self._cast(val, fld.elem_type)
                    self.b.store(v.v, addr, ty=_ty(fld.elem_type), op=fld.elem_type.store_op)
                    return

        raise TypeError(f'unsupported assignment target: {ast.dump(tgt)}')

    def _lower_branch(
            self,
            node: ast.expr,
            true_lbl: str,
            false_lbl: str,
            true_preds: list[str],
            false_preds: list[str],
    ) -> None:
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            cname = node.func.id
            if cname in ('likely', 'unlikely') and len(node.args) == 1:
                self._lower_branch(node.args[0], true_lbl, false_lbl, true_preds, false_preds)
                return

            target = self._fns[-1].ns.get(cname)
            if isinstance(target, types.FunctionType) and getattr(target, '_ll_kind', None) == 'inline':
                fdef = self._fdef(target)
                if (
                        fdef.body
                        and isinstance(fdef.body[-1], ast.Return)
                        and fdef.body[-1].value is not None
                        and all(isinstance(st, (ast.Assign, ast.AnnAssign)) for st in fdef.body[:-1])
                ):
                    ns = target.__globals__
                    ret_mt = self._resolve_mtype(fdef.returns, ns)
                    if ret_mt is _BOOL and len(node.args) == len(fdef.args.args):
                        arg_vals = [self._eval(a) for a in node.args]
                        saved_env = self._env
                        saved_loops = self._loops
                        new_env: dict[str, Val] = {}
                        for p, av in zip(fdef.args.args, arg_vals):
                            pmt = self._resolve_mtype(p.annotation, ns)
                            new_env[p.arg] = self._cast(av, pmt)

                        self._env = new_env
                        self._loops = []
                        declared = _scan_declared_types(fdef.body, lambda a: self._resolve_mtype(a, ns))
                        ctx = _FnCtx(ret_mt=ret_mt, inline_exit=None, inline_returns=[], ns=ns, declared=declared)
                        self._fns.append(ctx)
                        self._lower_stmts(fdef.body[:-1])
                        self._lower_branch(fdef.body[-1].value, true_lbl, false_lbl, true_preds, false_preds)
                        self._fns.pop()
                        self._env = saved_env
                        self._loops = saved_loops
                        return

        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            self._lower_branch(node.operand, false_lbl, true_lbl, false_preds, true_preds)
            return

        if (
                isinstance(node, ast.Compare)
                and len(node.ops) == 1
                and isinstance(node.ops[0], (ast.In, ast.NotIn))
                and isinstance(node.comparators[0], ast.Tuple)
                and node.comparators[0].elts
        ):
            lhs = self._eval(node.left)
            neg = isinstance(node.ops[0], ast.NotIn)
            hit_lbl, miss_lbl = (false_lbl, true_lbl) if neg else (true_lbl, false_lbl)
            hit_preds, miss_preds = (false_preds, true_preds) if neg else (true_preds, false_preds)
            elts = node.comparators[0].elts
            n_elts = len(elts)
            for i, elt in enumerate(elts):
                is_last = i == n_elts - 1
                nxt_lbl = miss_lbl if is_last else self.new_label('in_next')
                step = self._cmp_pair(ast.Eq(), lhs, self._eval(elt))
                if step.cval is True:
                    self.b.jmp(hit_lbl)
                    hit_preds.append(self.cur.label)
                    return

                if step.cval is False:
                    if is_last:
                        self.b.jmp(miss_lbl)
                        miss_preds.append(self.cur.label)

                    continue

                self.b.jnz(step.v, hit_lbl, nxt_lbl)
                hit_preds.append(self.cur.label)
                if is_last:
                    miss_preds.append(self.cur.label)
                else:
                    self.open(nxt_lbl)

            return

        if isinstance(node, ast.BoolOp):
            is_and = isinstance(node.op, ast.And)
            n = len(node.values)
            for i, sub in enumerate(node.values):
                is_last = i == n - 1
                if is_and:
                    next_lbl = true_lbl if is_last else self.new_label('and')
                    tp_sub: list[str] = []
                    self._lower_branch(sub, next_lbl, false_lbl, tp_sub, false_preds)
                    if not tp_sub:
                        return

                    if is_last:
                        true_preds.extend(tp_sub)
                    else:
                        self.open(next_lbl)
                else:
                    next_lbl = false_lbl if is_last else self.new_label('or')
                    fp_sub: list[str] = []
                    self._lower_branch(sub, true_lbl, next_lbl, true_preds, fp_sub)
                    if not fp_sub:
                        return

                    if is_last:
                        false_preds.extend(fp_sub)
                    else:
                        self.open(next_lbl)

            return

        cond = self._to_cond(self._eval(node))
        if cond.cval is True:
            self.b.jmp(true_lbl)
            true_preds.append(self.cur.label)

        elif cond.cval is False:
            self.b.jmp(false_lbl)
            false_preds.append(self.cur.label)

        else:
            self.b.jnz(cond.v, true_lbl, false_lbl)
            true_preds.append(self.cur.label)
            false_preds.append(self.cur.label)

    def _lower_if(self, s: ast.If) -> None:
        cold_then = isinstance(s.test, ast.Call) and isinstance(s.test.func, ast.Name) and s.test.func.id == 'unlikely'
        cold_else = isinstance(s.test, ast.Call) and isinstance(s.test.func, ast.Name) and s.test.func.id == 'likely'

        base_env = dict(self._env)
        then_lbl = self.new_label('then')
        else_lbl = self.new_label('else') if s.orelse else None
        merge_lbl = self.new_label('endif')
        false_target = else_lbl if else_lbl is not None else merge_lbl

        true_preds: list[str] = []
        false_preds: list[str] = []
        self._lower_branch(s.test, then_lbl, false_target, true_preds, false_preds)

        if not true_preds:
            if else_lbl is not None:
                self.open(else_lbl)
                self._env = dict(base_env)
                self._lower_stmts(s.orelse)
            else:
                self.open(merge_lbl)
                self._env = dict(base_env)

            return

        if not false_preds:
            self.open(then_lbl)
            self._env = dict(base_env)
            self._lower_stmts(s.body)
            return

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

        if else_lbl is not None:
            self._env = dict(base_env)
            if cold_else:
                self._cold_depth += 1
            self.open(else_lbl)
            self._lower_stmts(s.orelse)
            else_live = not self.terminated
            else_preds = [self.cur.label]
            else_env = dict(self._env)
            if else_live:
                self.b.jmp(merge_lbl)
            if cold_else:
                self._cold_depth -= 1
        else:
            else_live = True
            else_preds = false_preds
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
                incoming = ((then_end_lbl, v1.v), *((ep, v2.v) for ep in else_preds))
                self.b.emit(Phi(d, _ty(v1.mt), incoming))
                merged[name] = Val(d, v1.mt)

        self._env = merged

    def _lower_while(self, s: ast.While) -> None:
        if s.orelse:
            raise TypeError('while ... else is not supported in paal.llpy')
        pre_env = dict(self._env)
        mutated = [n for n in _assigned_names(s.body) if n in pre_env]

        hdr_lbl = self.new_label('loop')
        body_lbl = self.new_label('lbody')
        exit_lbl = self.new_label('lexit')
        pre_lbl = self.cur.label
        self.b.jmp(hdr_lbl)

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

        merged: dict[str, Val] = {}
        common_names = set(exit_edges[0][1])
        for _, eenv in exit_edges[1:]:
            common_names &= set(eenv)

        for name in sorted(common_names):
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

    def resolve_mtype(self, ann: ast.expr | None, ns: dict[str, ta.Any]) -> MType:
        return self._resolve_mtype(ann, ns)

    def lower_top(
            self,
            fdef: ast.FunctionDef,
            ns: dict[str, ta.Any],
            ret_mt: MType,
            param_mts: list[tuple[str, MType]],
            fn_name: str,
    ) -> None:
        for pname, pmt in param_mts:
            self._env[pname] = Val(self.b.param(pname), pmt)
        declared = _scan_declared_types(fdef.body, lambda a: self._resolve_mtype(a, ns))
        self._fns.append(_FnCtx(ret_mt=ret_mt, inline_exit=None, inline_returns=[], ns=ns, declared=declared))
        self._lower_stmts(fdef.body)
        if not self.terminated:
            if ret_mt is _VOID:
                self.b.ret(None)
            else:
                raise RuntimeError(f'non-void function {fn_name} may reach end without return')

    def lower_inline_entry(
            self,
            fn: types.FunctionType,
            fdef: ast.FunctionDef,
            ns: dict[str, ta.Any],
            args: ta.Sequence[tuple[Value, MType]],
            spec_keys: set[str],
            exact: ta.Mapping[str, type] | None = None,
    ) -> Value | None:
        ret_mt = self._resolve_mtype(fdef.returns, ns)
        rt_params = [p for p in fdef.args.args if p.arg not in spec_keys]
        if len(args) != len(rt_params):
            raise TypeError(f'{fn.__name__} expects {len(rt_params)} runtime args, got {len(args)}')
        exit_lbl = self.new_label(f'inl_done_{fn.__name__}')
        exact_left = dict(exact) if exact else {}
        for p, (av, amt) in zip(rt_params, args):
            pmt = self._resolve_mtype(p.annotation, ns)
            cv = av.value if isinstance(av, Const) else None
            pv = self._env[p.arg] = self._cast(Val(av, amt, cv), pmt)
            if (cls := exact_left.pop(p.arg, None)) is not None:
                if pmt is not _PTR and pmt.struct is None:
                    raise TypeError(f'{fn.__name__}: `exact` is of an object, and {p.arg!r} is a {pmt.name}')
                tp = exact_type_addr(cls)
                # (by the parameter's own value - what its reads go through, whatever the cast made of the argument)
                if self._exact.setdefault(pv.v, tp) != tp:
                    raise TypeError(f'{fn.__name__}: {p.arg!r} is said to be exactly of two types')

        if exact_left:
            raise TypeError(f'{fn.__name__} has no runtime parameters {sorted(exact_left)}')

        declared = _scan_declared_types(fdef.body, lambda a: self._resolve_mtype(a, ns))
        ctx = _FnCtx(ret_mt=ret_mt, inline_exit=exit_lbl, inline_returns=[], ns=ns, declared=declared)
        self._fns.append(ctx)
        self._lower_stmts(fdef.body)
        if not self.terminated:
            if ret_mt is not _VOID:
                raise RuntimeError(f'non-void inlined function {fn.__name__} fell off the end')
            ctx.inline_returns.append((self.cur.label, None))
            self.b.jmp(exit_lbl)

        self._fns.pop()
        self.open(exit_lbl)
        if ret_mt is _VOID:
            return None
        if len(ctx.inline_returns) == 1:
            return check.not_none(ctx.inline_returns[0][1]).v
        dst = self.b.tmp()
        incoming = tuple((lbl, v.v) for lbl, v in ctx.inline_returns if v is not None)
        self.b.emit(Phi(dst, _ty(ret_mt), incoming))
        return dst


##
# Public entry points


def compile_ast(
        fn: ta.Callable[..., ta.Any],
        syms: ta.Mapping[str, int],
        *,
        name: str | None = None,
        spec: ta.Mapping[str, int | bool | float] | None = None,
        arch: str | None = None,
        inline_refcounts: bool | ta.Literal['loops', 'hot'] = 'hot',
        stub_resolver: ta.Callable[[types.FunctionType], int] | None = None,
) -> Function:
    """Compile a `@mir_fn` Python function's AST into a legalized, renderable MIR `Function`."""

    fn_obj = check.isinstance(fn, types.FunctionType)
    fdef = _parse_fn(fn_obj)
    ns = dict(fn_obj.__globals__)
    spec_map = dict(spec) if spec else {}
    a = arch or get_native_target().arch
    probe = _Compiler(FunctionBuilder('_tmp', ret=None, params=[]), syms, arch=a)
    ret_mt = probe.resolve_mtype(fdef.returns, ns)

    params: list[tuple[Ty, str]] = []
    param_mts: list[tuple[str, MType]] = []
    for p in fdef.args.args:
        if p.arg in spec_map:
            ns[p.arg] = spec_map[p.arg]
            continue

        pmt = probe.resolve_mtype(p.annotation, ns)
        params.append((_ty(pmt), p.arg))
        param_mts.append((p.arg, pmt))

    fn_name = name or fn.__name__
    b = FunctionBuilder(fn_name, ret=ret_mt.ty, params=params)
    entry = b.block('entry')
    cc = _Compiler(b, syms, arch=a, label_prefix='m', alloc_block=entry, stub_resolver=stub_resolver)
    cc.lower_top(fdef, ns, ret_mt, param_mts, fn_name)
    return legalize(b.fn, syms, inline_refcounts=inline_refcounts)


def emit_inline(
        fn: ta.Callable[..., ta.Any],
        b: FunctionBuilder,
        syms: ta.Mapping[str, int],
        args: ta.Sequence[tuple[Value, MType]],
        *,
        spec: ta.Mapping[str, int | bool | float] | None = None,
        arch: str | None = None,
        label_prefix: str = 'inl',
        stub_resolver: ta.Callable[[types.FunctionType], int] | None = None,
        exact: ta.Mapping[str, type] | None = None,
) -> Value | None:
    """
    Emit a `@mir_inline` / `@mir_fn` function inline directly into an active `FunctionBuilder`.

    What the site knows and the function would otherwise find out as it runs is said here, and the function is
    compiled for it - tests on it decided, the arms not taken never lowered:

     - `spec`: a parameter's value, a constant (the parameter is not passed). A `Const` among `args` does the same.
     - `exact`: a parameter's object is exactly of a type - `{'dict_obj': frozendict}` - where the code around the
       site has seen to it (a guard, how the object was made). Every read of that object's `ob_type` is then the
       type's address, in the function and in what it inlines. Only for the types `exact_type_addr` takes.
    """

    fn_obj = check.isinstance(fn, types.FunctionType)
    fdef = _parse_inline_fn(fn_obj)
    ns = dict(fn_obj.__globals__)
    if spec:
        ns.update(spec)
    a = arch or get_native_target().arch
    cc = _Compiler(b, syms, arch=a, label_prefix=label_prefix, alloc_block=b.fn.blocks[0], stub_resolver=stub_resolver)
    return cc.lower_inline_entry(fn_obj, fdef, ns, args, set(spec) if spec else set(), exact)


@dc.dataclass(frozen=True, slots=True)
class CompiledStub:
    name: str
    addr: int
    size: int
    mem: _rt.CodeMemory


def compile_stub(
        fn: ta.Callable[..., ta.Any],
        syms: ta.Mapping[str, int],
        *,
        name: str | None = None,
        spec: ta.Mapping[str, int | bool | float] | None = None,
        arch: str | None = None,
        via_text: bool = False,
        fast: bool = False,
        stub_resolver: ta.Callable[[types.FunctionType], int] | None = None,
) -> CompiledStub:
    """Compile a `@mir_fn` function into executable `CodeMemory` (retaining zero AST/MIR objects)."""

    a = arch or get_native_target().arch
    mir_fn = compile_ast(fn, syms, name=name, spec=spec, arch=a, stub_resolver=stub_resolver)
    code = assemble(mir_fn, arch=a, via_text=via_text, fast=fast)
    stub_name = name or fn.__name__

    mem = _rt.CodeMemory(len(code), pool='stubs')
    mem.write(0, code)
    mem.make_executable()
    return CompiledStub(name=stub_name, addr=mem.addr, size=len(code), mem=mem)


class StubRegistry:
    """Thread-safe registry & immortal cache of pure-Python MIR-compiled native stubs."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        # Separate dicts so registering a plain sub-stub (`spec is None`) allocates zero GC-tracked tuples.
        self._def_fns: dict[str, types.FunctionType] = {}
        self._def_specs: dict[str, dict[str, int | bool | float]] = {}
        self._fast: set[str] = set()
        self._fn_names: dict[types.FunctionType, str] = {}
        # Keyed by non-GC `str` (`f'{name}:{arch}'`) -> non-GC `_rt.CodeMemory` so lazy stub compilation on an
        # ephemeral scratch thread leaves zero surviving GC-tracked objects!
        self._compiled_mems: dict[str, _rt.CodeMemory] = {}
        self._in_flight: dict[str, tuple[int, threading.Event]] = {}

    def register(
            self,
            name: str,
            fn: ta.Callable[..., ta.Any],
            *,
            spec: dict[str, int | bool | float] | None = None,
            fast: bool = False,
    ) -> None:
        fn_obj = check.isinstance(fn, types.FunctionType)
        self._def_fns[name] = fn_obj
        if spec is not None:
            self._def_specs[name] = spec
        else:
            self._def_specs.pop(name, None)
        if fast:
            self._fast.add(name)
        else:
            self._fast.discard(name)

        if spec is None and fn_obj not in self._fn_names:
            self._fn_names[fn_obj] = name

    def names(self) -> tuple[str, ...]:
        return tuple(self._def_fns)

    def has(self, name: str) -> bool:
        return name in self._def_fns

    def get_def(self, name: str) -> tuple[types.FunctionType, dict[str, int | bool | float] | None]:
        return self._def_fns[name], self._def_specs.get(name)

    @property
    def _defs(self) -> dict[str, tuple[types.FunctionType, dict[str, int | bool | float] | None]]:
        return {k: (fn, self._def_specs.get(k)) for k, fn in self._def_fns.items()}

    def get_compiled_addr(self, key: str) -> int | None:
        mem = self._compiled_mems.get(key)
        return mem.addr if mem is not None else None

    def store_compiled_mem(self, key: str, mem: _rt.CodeMemory) -> int:
        with self._lock:
            existing = self._compiled_mems.setdefault(key, mem)
        return existing.addr

    def resolve_addr(self, name: str, syms: ta.Mapping[str, int], *, arch: str | None = None) -> int | None:
        fn = self._def_fns.get(name)
        if fn is None:
            return None
        spec = self._def_specs.get(name)

        a = arch or get_native_target().arch
        key = f'{name}:{a}'
        hit = self._compiled_mems.get(key)
        if hit is not None:
            return hit.addr
        tid = threading.get_ident()
        while True:
            with self._lock:
                hit = self._compiled_mems.get(key)
                if hit is not None:
                    return hit.addr
                inflight = self._in_flight.get(key)
                if inflight is None:
                    ev = threading.Event()
                    self._in_flight[key] = (tid, ev)
                    break

                owner_tid, ev = inflight
                if owner_tid == tid:
                    raise RuntimeError(f'cyclic paal.llpy stub dependency on {name!r}')

            ev.wait()

        try:
            def _resolve_sub(sub_fn: types.FunctionType) -> int:
                with self._lock:
                    sub_name = self._fn_names.get(sub_fn)
                    if sub_name is None:
                        sub_name = f'_ll_{sub_fn.__name__}'
                        self.register(sub_name, sub_fn)

                return check.not_none(self.resolve_addr(sub_name, syms, arch=a))

            prev_disabled = _rt.is_thread_disabled()
            if not prev_disabled:
                _rt.set_thread_disabled(True)
            try:
                stub = compile_stub(
                    fn,
                    syms,
                    name=name,
                    spec=spec,
                    arch=a,
                    fast=name in self._fast,
                    stub_resolver=_resolve_sub,
                )
            finally:
                if not prev_disabled:
                    _rt.set_thread_disabled(False)
            return self.store_compiled_mem(key, stub.mem)
        finally:
            with self._lock:
                self._in_flight.pop(key, None)
                ev.set()
