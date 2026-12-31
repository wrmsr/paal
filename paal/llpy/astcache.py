"""
Relocation-free constant pools, source/AST caching, C symbol resolution, and static type-address helpers for `llpy`.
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
from ..cpy.layout import object_layout
from ..utils import check
from ..workers.threads import defer_clean_warm
from ..workers.threads import is_scratch_thread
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


# Cache ONLY the dedented source `str` (non-GC) globally; parsed ASTs live strictly in caller-owned `AstCache`
# instances cleared at the end of a compile (eliminating ~10,600 permanent AST/dict/list GC objects while avoiding
# repeated `ast.parse` calls).
_INLINE_SRC_CACHE: dict[types.FunctionType, str] = {}
_INLINE_SRC_LOCK = threading.Lock()


def _warm_inline_src(fn: types.FunctionType) -> None:
    if fn in _INLINE_SRC_CACHE:
        return

    src = textwrap.dedent(_read_fn_source(fn))
    with _INLINE_SRC_LOCK:
        _INLINE_SRC_CACHE.setdefault(fn, src)


def _get_inline_src(fn: types.FunctionType) -> str:
    src = _INLINE_SRC_CACHE.get(fn)
    if src is not None:
        return src

    src = textwrap.dedent(_read_fn_source(fn))
    if is_scratch_thread():
        defer_clean_warm(_warm_inline_src, fn)
    else:
        with _INLINE_SRC_LOCK:
            src = _INLINE_SRC_CACHE.setdefault(fn, src)

    return src


class AstCache:
    """Ephemeral, caller-owned cache of parsed `ast.FunctionDef` trees for `llpy` helpers."""

    __slots__ = ('_defs',)

    def __init__(self) -> None:
        super().__init__()

        self._defs: dict[types.FunctionType, ast.FunctionDef] = {}

    def get(self, fn: types.FunctionType) -> ast.FunctionDef:
        cached = self._defs.get(fn)
        if cached is not None:
            return cached

        parsed = _parse_src(_get_inline_src(fn), fn)
        self._defs[fn] = parsed
        return parsed

    def clear(self) -> None:
        self._defs.clear()


def _parse_fn(fn: types.FunctionType, ast_cache: AstCache | None = None) -> ast.FunctionDef:
    if ast_cache is not None:
        return ast_cache.get(fn)

    return _parse_src(_get_inline_src(fn), fn)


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


_C_SYMBOL_ALIASES: ta.Mapping[str, str] = frozendict({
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
    'Py_Instrument': '_Py_Instrument',
    'PyFunction_SetVersion': '_PyFunction_SetVersion',
    'PySuper_Lookup': '_PySuper_Lookup',
    'PyErr_SetRaisedExceptionInternal': '_PyErr_SetRaisedException',
    'PyType_LookupRef': '_PyType_LookupRef',
    'PyObjectArray_FromStackRefArray': '_PyObjectArray_FromStackRefArray',
    'PyObjectArray_Free': '_PyObjectArray_Free',
    'Py_CheckFunctionResult': '_Py_CheckFunctionResult',
    'PyGen_FetchStopIterationValue': '_PyGen_FetchStopIterationValue',
    'PyGen_SetStopIterationValue': '_PyGen_SetStopIterationValue',
    'PyObject_LookupSpecialMethod': '_PyObject_LookupSpecialMethod',
    'PyEval_SpecialMethodCanSuggest': '_PyEval_SpecialMethodCanSuggest',
    'Py_HandlePending': '_Py_HandlePending',
})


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
