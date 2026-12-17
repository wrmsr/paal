"""
Symbolic object references (`ObjRef`) and side-effect-free resolution across Python processes.

Every live Python object referenced by compiled HIR machine code (types, functions, codes, modules, dicts, methods,
descriptors, singletons, constants, closure cells, defaults) is represented as a pure serializable `ObjRef`.

Resolution rules (strictly side-effect-free):
- NEVER calls `getattr`, `isinstance`, `repr`, `__hash__`, `__eq__` on user objects, or `__import__`.
- Uses ONLY `type(obj)`, `sys.modules`, raw `__dict__` lookups, `cls.__mro__`, `builtins.__dict__`, and CPython
  struct descriptors (`type.__dict__[...]`, `FunctionType.__defaults__`, etc.).
- Every `ObjRef` created during saving is immediately round-trip checked (`resolve(ref) is obj`) so unresolvable or
  ambiguous references fail closed before anything reaches disk.
"""
import abc
import builtins
import collections
import functools
import io
import re
import struct
import sys
import types
import typing as ta
import weakref

from ...cpy.layout import lru_cache_layout
from ...cpy.layout import object_layout
from ...utils import dataclasses as dc
from .keys import code_digest


##


_OBJ = object_layout()
_SMALL_INT_LO = -_OBJ.small_int_neg_count
_SMALL_INT_HI = _OBJ.small_int_pos_count
_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)


def _is_canonical_primitive(obj: object) -> bool:
    """True for CPython process-wide immortal canonical primitives (small ints, already-immortal interned strs)."""

    tp = type(obj)
    if tp is int:
        v = ta.cast(int, obj)
        return _SMALL_INT_LO <= v < _SMALL_INT_HI
    if tp is str:
        s = ta.cast(str, obj)
        return _is_immortal(s) and sys.intern(s) is s
    return False


# Read class metadata through `type`'s own descriptors so custom metaclasses never run Python.
_TYPE_NAME = type.__dict__['__name__']
_TYPE_QUALNAME = type.__dict__['__qualname__']
_TYPE_MODULE = type.__dict__['__module__']
_TYPE_DICT = type.__dict__['__dict__']
_TYPE_MRO = type.__dict__['__mro__']

_CELL_TYPE = types.CellType
_PROPERTY_FGET = property.fget.__get__  # type: ignore[union-attr]
_PROPERTY_FSET = property.fset.__get__  # type: ignore[union-attr]
_CLASSMETHOD_FUNC = classmethod.__dict__['__func__'].__get__
_STATICMETHOD_FUNC = staticmethod.__dict__['__func__'].__get__
_WRAPPER_DESCR_TYPE = types.WrapperDescriptorType
_METHOD_DESCR_TYPE = types.MethodDescriptorType
_GETSET_DESCR_TYPE = types.GetSetDescriptorType
_MEMBER_DESCR_TYPE = types.MemberDescriptorType
_CLASSMETHOD_DESCR_TYPE = types.ClassMethodDescriptorType

_SGA_TYPE: type | None = getattr(ta, '_SpecialGenericAlias', None)
_UNION_TYPE: type | None = getattr(types, 'UnionType', None)


def _safe_type_module(cls: type) -> str | None:
    try:
        m = _TYPE_MODULE.__get__(cls)
    except Exception:  # noqa: BLE001
        return None

    return m if type(m) is str else None


def _safe_type_qualname(cls: type) -> str | None:
    try:
        q = _TYPE_QUALNAME.__get__(cls)
    except Exception:  # noqa: BLE001
        return None

    return q if type(q) is str else None


def _safe_type_dict(cls: type) -> ta.Mapping[str, object]:
    return ta.cast('ta.Mapping[str, object]', _TYPE_DICT.__get__(cls))


def _safe_type_mro(cls: type) -> tuple[type, ...]:
    return ta.cast('tuple[type, ...]', _TYPE_MRO.__get__(cls))


def _build_singletons() -> tuple[dict[str, object], dict[int, str]]:
    items: list[tuple[str, object]] = [
        ('None', None),
        ('True', True),
        ('False', False),
        ('Ellipsis', Ellipsis),
        ('NotImplemented', NotImplemented),
        ('empty_tuple', ()),
        ('empty_str', ''),
        ('empty_bytes', b''),
        ('empty_frozenset', frozenset()),
        ('dataclasses._HAS_DEFAULT_FACTORY', getattr(dc, '_HAS_DEFAULT_FACTORY')),
        ('object', object),
        ('type', type),
        ('int', int),
        ('float', float),
        ('bool', bool),
        ('str', str),
        ('bytes', bytes),
        ('bytearray', bytearray),
        ('complex', complex),
        ('list', list),
        ('tuple', tuple),
        ('dict', dict),
        ('frozendict', frozendict),
        ('set', set),
        ('frozenset', frozenset),
        ('sentinel', sentinel),
        ('slice', slice),
        ('range', range),
        ('memoryview', memoryview),
        ('super', super),
        ('property', property),
        ('classmethod', classmethod),
        ('staticmethod', staticmethod),
        ('enumerate', enumerate),
        ('zip', zip),
        ('map', map),
        ('filter', filter),
        ('reversed', reversed),
        ('BaseException', BaseException),
        ('Exception', Exception),
        ('StopIteration', StopIteration),
        ('AttributeError', AttributeError),
        ('KeyError', KeyError),
        ('IndexError', IndexError),
        ('TypeError', TypeError),
        ('ValueError', ValueError),
        ('RuntimeError', RuntimeError),
        ('ZeroDivisionError', ZeroDivisionError),
        ('LookupError', LookupError),
        ('NameError', NameError),
        ('UnboundLocalError', UnboundLocalError),
        ('MemoryError', MemoryError),
        ('OverflowError', OverflowError),
        ('AssertionError', AssertionError),
        ('ImportError', ImportError),
        ('OSError', OSError),
        ('NotImplementedError', NotImplementedError),
        ('NoneType', type(None)),
        ('FunctionType', types.FunctionType),
        ('MethodType', types.MethodType),
        ('CodeType', types.CodeType),
        ('ModuleType', types.ModuleType),
        ('GeneratorType', types.GeneratorType),
        ('CoroutineType', types.CoroutineType),
        ('AsyncGeneratorType', types.AsyncGeneratorType),
        ('BuiltinFunctionType', types.BuiltinFunctionType),
        ('MethodDescriptorType', types.MethodDescriptorType),
        ('WrapperDescriptorType', types.WrapperDescriptorType),
        ('GetSetDescriptorType', types.GetSetDescriptorType),
        ('MemberDescriptorType', types.MemberDescriptorType),
        ('ClassMethodDescriptorType', types.ClassMethodDescriptorType),
        ('CellType', _CELL_TYPE),
        ('weakref.ref', weakref.ref),
        ('abc.ABCMeta', abc.ABCMeta),
        ('abc.ABC', abc.ABC),
        ('abc.get_cache_token', abc.get_cache_token),
        ('functools.partial', functools.partial),
        ('collections.deque', collections.deque),
        ('io.StringIO', io.StringIO),
        ('io.BytesIO', io.BytesIO),
        ('re.Pattern', re.Pattern),
        ('re.Match', re.Match),
        ('builtins.dict', builtins.__dict__),
        ('list_iter', type(iter([]))),
        ('tuple_iter', type(iter(()))),
        ('range_iter', type(iter(range(0)))),
        ('str_iter', type(iter(''))),
        ('dict_keyiter', type(iter({}))),
        ('dict_keys', type({}.keys())),
        ('dict_values', type({}.values())),
        ('dict_items', type({}.items())),
        ('set_iter', type(iter(set()))),
        ('bytes_iter', type(iter(b''))),
    ]
    if _SGA_TYPE is not None:
        items.append(('typing._SpecialGenericAlias', _SGA_TYPE))
    if _UNION_TYPE is not None:
        items.append(('types.UnionType', _UNION_TYPE))

    # Common builtins by name.
    for bname, bval in builtins.__dict__.items():
        if bname.startswith('__') and bname.endswith('__'):
            continue
        if type(bval) in (types.BuiltinFunctionType, type):
            items.append((f'builtin:{bname}', bval))

    by_name: dict[str, object] = {}
    by_id: dict[int, str] = {}
    for name, val in items:
        by_name[name] = val
        by_id.setdefault(id(val), name)

    return by_name, by_id


SINGLETON_BY_NAME, SINGLETON_BY_ID = _build_singletons()


##
# ObjRef data model: compact, frozen, hashable, binary-serializable.


@dc.dataclass(frozen=True, slots=True)
class ObjRef:
    """Base class for all symbolic object references."""


@dc.dataclass(frozen=True, slots=True)
class CodeSelfRef(ObjRef):
    """The compiled `types.CodeType` object itself."""


@dc.dataclass(frozen=True, slots=True)
class CodeConstRef(ObjRef):
    """Element inside `code.co_consts` indexed by tuple path (supports nested tuples in `co_consts`)."""

    path: tuple[int, ...]


@dc.dataclass(frozen=True, slots=True)
class CodeNameRef(ObjRef):
    """Interned name string `code.co_names[index]`."""

    index: int


@dc.dataclass(frozen=True, slots=True)
class SingletonRef(ObjRef):
    """Well-known CPython immortal/builtin singleton."""

    name: str


@dc.dataclass(frozen=True, slots=True)
class OwnGlobalsDictRef(ObjRef):
    """The `globals` dict handed to `compile_one` for the compiled function."""


@dc.dataclass(frozen=True, slots=True)
class OwnBuiltinsDictRef(ObjRef):
    """The `builtins` dict handed to `compile_one` for the compiled function."""


@dc.dataclass(frozen=True, slots=True)
class OwnGlobalAttrRef(ObjRef):
    """Entry `name` looked up in `own_globals` (or `own_builtins` when `from_builtins=True`)."""

    name: str
    from_builtins: bool = False


@dc.dataclass(frozen=True, slots=True)
class ModuleRef(ObjRef):
    """Module `sys.modules[module_name]`."""

    module: str


@dc.dataclass(frozen=True, slots=True)
class ModuleDictRef(ObjRef):
    """Module dictionary `sys.modules[module_name].__dict__`."""

    module: str


@dc.dataclass(frozen=True, slots=True)
class ModuleAttrRef(ObjRef):
    """Raw dictionary entry `sys.modules[module].__dict__[name]`."""

    module: str
    name: str


@dc.dataclass(frozen=True, slots=True)
class QualnameRef(ObjRef):
    """
    Walk dot-separated `qualname` from `sys.modules[module].__dict__` via raw `__dict__` access only.
    Handles top-level classes/functions, nested classes, methods, `@classmethod`/`@staticmethod`/`@property` unwrapped
    via `unwrap` (`''`, `'classmethod'`, `'staticmethod'`, `'fget'`, `'fset'`).
    """

    module: str
    qualname: str
    unwrap: str = ''


@dc.dataclass(frozen=True, slots=True)
class TypeAttrRef(ObjRef):
    """
    Raw attribute `cls.__dict__[attr]` (or along MRO when `mro_index >= 0`), optionally unwrapped
    (`''`, `'classmethod'`, `'staticmethod'`, `'fget'`, `'fset'`).
    """

    owner: ObjRef
    attr: str
    unwrap: str = ''


@dc.dataclass(frozen=True, slots=True)
class ObjTypeRef(ObjRef):
    """Exact `type(resolve(inner))`."""

    inner: ObjRef


@dc.dataclass(frozen=True, slots=True)
class FuncCodeRef(ObjRef):
    """`func.__code__`, verified against `expected_digest` when non-empty."""

    func: ObjRef
    expected_digest: bytes = b''


@dc.dataclass(frozen=True, slots=True)
class FuncDefaultsRef(ObjRef):
    """`func.__defaults__` tuple object."""

    func: ObjRef


@dc.dataclass(frozen=True, slots=True)
class FuncKwDefaultsRef(ObjRef):
    """`func.__kwdefaults__` dict object."""

    func: ObjRef


@dc.dataclass(frozen=True, slots=True)
class FuncClosureCellRef(ObjRef):
    """`func.__closure__[index]` cell object."""

    func: ObjRef
    index: int


@dc.dataclass(frozen=True, slots=True)
class CellContentsRef(ObjRef):
    """`cell.cell_contents` of a resolved cell."""

    cell: ObjRef


@dc.dataclass(frozen=True, slots=True)
class TupleItemRef(ObjRef):
    """`tuple_obj[index]` of a resolved exact tuple."""

    owner: ObjRef
    index: int


@dc.dataclass(frozen=True, slots=True)
class DictItemRef(ObjRef):
    """`dict_obj[key]` of a resolved exact dict (string key)."""

    owner: ObjRef
    key: str


@dc.dataclass(frozen=True, slots=True)
class InstanceSlotAttrRef(ObjRef):
    """`object.__getattribute__(resolve(owner), attr)` when `owner` is a known object with safe raw dict/slot."""

    owner: ObjRef
    attr: str


@dc.dataclass(frozen=True, slots=True)
class PrimitiveRef(ObjRef):
    """
    Value-reconstructed immutable primitive (`int`, `float`, `str`, `bytes`, `tuple` of primitives/refs).
    Used ONLY when no identity-preserving reference exists and pointer identity across processes is not required
    (or for interned `str` / small `int` where CPython preserves identity).
    """

    kind: str  # 'int', 'float', 'str', 'bytes', 'tuple'
    data: ta.Any


##
# Side-effect-free Resolver


class ResolveError(Exception):
    """An `ObjRef` could not be resolved cleanly in the current process."""


@dc.dataclass(slots=True)
class ResolveContext:
    """Process-2 resolution context for one code object reload."""

    code: types.CodeType
    own_globals: dict[str, ta.Any] | None = None
    own_builtins: dict[str, ta.Any] | None = None
    cache: dict[ObjRef, object] = dc.field(default_factory=dict)


def _unwrap_descriptor(val: object, unwrap: str) -> object:
    if not unwrap:
        return val
    tp = type(val)
    if unwrap == 'classmethod':
        if tp is classmethod:
            return _CLASSMETHOD_FUNC(val)
        raise ResolveError(f'expected classmethod, got {tp}')

    if unwrap == 'staticmethod':
        if tp is staticmethod:
            return _STATICMETHOD_FUNC(val)
        raise ResolveError(f'expected staticmethod, got {tp}')

    if unwrap == 'fget':
        if tp is property or issubclass(tp, property):
            res = _PROPERTY_FGET(val)
            if res is None:
                raise ResolveError('property has no fget')
            return res

        raise ResolveError(f'expected property, got {tp}')

    if unwrap == 'fset':
        if tp is property or issubclass(tp, property):
            res = _PROPERTY_FSET(val)
            if res is None:
                raise ResolveError('property has no fset')
            return res

        raise ResolveError(f'expected property, got {tp}')

    if unwrap == 'cached_property':
        if tp is functools.cached_property or issubclass(tp, functools.cached_property):
            try:
                od = object.__getattribute__(val, '__dict__')
            except AttributeError:
                raise ResolveError('cached_property has no __dict__') from None

            if type(od) is dict and 'func' in od:
                return od['func']
            raise ResolveError('cached_property has no func')

        raise ResolveError(f'expected cached_property, got {tp}')

    raise ResolveError(f'unknown unwrap kind: {unwrap!r}')


def resolve_ref(ref: ObjRef, ctx: ResolveContext) -> object:
    """Resolve `ref` to a live Python object without executing any Python code."""

    if ref in ctx.cache:
        return ctx.cache[ref]
    res = _resolve_uncached(ref, ctx)
    ctx.cache[ref] = res
    return res


def _resolve_uncached(ref: ObjRef, ctx: ResolveContext) -> object:  # noqa: C901, PLR0911, PLR0912
    if isinstance(ref, CodeSelfRef):
        return ctx.code

    if isinstance(ref, CodeConstRef):
        cur: object = ctx.code.co_consts
        for idx in ref.path:
            if type(cur) is not tuple or not (0 <= idx < len(cur)):
                raise ResolveError(f'invalid co_consts path {ref.path}')
            cur = cur[idx]

        return cur

    if isinstance(ref, CodeNameRef):
        names = ctx.code.co_names
        if not (0 <= ref.index < len(names)):
            raise ResolveError(f'invalid co_names index {ref.index}')
        return names[ref.index]

    if isinstance(ref, SingletonRef):
        if ref.name not in SINGLETON_BY_NAME:
            raise ResolveError(f'unknown singleton {ref.name!r}')
        return SINGLETON_BY_NAME[ref.name]

    if isinstance(ref, OwnGlobalsDictRef):
        if ctx.own_globals is None or type(ctx.own_globals) is not dict:
            raise ResolveError('own_globals not available')
        return ctx.own_globals

    if isinstance(ref, OwnBuiltinsDictRef):
        if ctx.own_builtins is None or type(ctx.own_builtins) is not dict:
            raise ResolveError('own_builtins not available')
        return ctx.own_builtins

    if isinstance(ref, OwnGlobalAttrRef):
        d = ctx.own_builtins if ref.from_builtins else ctx.own_globals
        if d is None or type(d) is not dict or ref.name not in d:
            raise ResolveError(f'own global {ref.name!r} missing')
        val = d[ref.name]
        if type(val) is types.LazyImportType:
            raise ResolveError(f'own global {ref.name!r} is a lazy import')
        return val

    if isinstance(ref, ModuleRef):
        mod = sys.modules.get(ref.module)
        if type(mod) is not types.ModuleType:
            raise ResolveError(f'module {ref.module!r} not loaded')
        return mod

    if isinstance(ref, ModuleDictRef):
        mod = sys.modules.get(ref.module)
        if type(mod) is not types.ModuleType:
            raise ResolveError(f'module {ref.module!r} not loaded')
        md = mod.__dict__
        if type(md) is not dict:
            raise ResolveError(f'module {ref.module!r} __dict__ is not dict')
        return md

    if isinstance(ref, ModuleAttrRef):
        mod = sys.modules.get(ref.module)
        if type(mod) is not types.ModuleType:
            raise ResolveError(f'module {ref.module!r} not loaded')
        md = mod.__dict__
        if type(md) is not dict or ref.name not in md:
            raise ResolveError(f'module attr {ref.module}.{ref.name} missing')
        val = md[ref.name]
        if type(val) is types.LazyImportType:
            raise ResolveError(f'module attr {ref.module}.{ref.name} is a lazy import')
        return val

    if isinstance(ref, QualnameRef):
        mod = sys.modules.get(ref.module)
        if type(mod) is not types.ModuleType:
            raise ResolveError(f'module {ref.module!r} not loaded')
        parts = ref.qualname.split('.')
        md = mod.__dict__
        if type(md) is not dict or parts[0] not in md:
            raise ResolveError(f'qualname root {ref.module}.{parts[0]} missing')
        cur = md[parts[0]]
        if type(cur) is types.LazyImportType:
            raise ResolveError(f'qualname root {ref.module}.{parts[0]} is a lazy import')
        for part in parts[1:]:
            if issubclass(type(cur), type):
                td = _safe_type_dict(ta.cast(type, cur))
                if part not in td:
                    raise ResolveError(f'qualname part {part!r} missing on {ref.module}.{ref.qualname}')
                cur = td[part]
                if type(cur) is types.LazyImportType:
                    raise ResolveError(f'qualname part {part!r} on {ref.module}.{ref.qualname} is a lazy import')
            else:
                raise ResolveError(f'non-type intermediate in {ref.module}.{ref.qualname}')

        return _unwrap_descriptor(cur, ref.unwrap)

    if isinstance(ref, TypeAttrRef):
        owner = resolve_ref(ref.owner, ctx)
        if not issubclass(type(owner), type):
            raise ResolveError(f'TypeAttrRef owner is not a type: {type(owner)}')
        td = _safe_type_dict(ta.cast(type, owner))
        if ref.attr not in td:
            raise ResolveError(f'attr {ref.attr!r} missing in type dict')
        val = td[ref.attr]
        if type(val) is types.LazyImportType:
            raise ResolveError(f'attr {ref.attr!r} in type dict is a lazy import')
        return _unwrap_descriptor(val, ref.unwrap)

    if isinstance(ref, ObjTypeRef):
        return type(resolve_ref(ref.inner, ctx))

    if isinstance(ref, FuncCodeRef):
        fn = resolve_ref(ref.func, ctx)
        if type(fn) is not types.FunctionType:
            raise ResolveError(f'FuncCodeRef target is not function: {type(fn)}')
        code = fn.__code__
        if ref.expected_digest and code_digest(code) != ref.expected_digest:
            raise ResolveError(f'function code digest mismatch for {fn.__qualname__}')
        return code

    if isinstance(ref, FuncDefaultsRef):
        fn = resolve_ref(ref.func, ctx)
        if type(fn) is not types.FunctionType:
            raise ResolveError(f'FuncDefaultsRef target is not function: {type(fn)}')
        defs = fn.__defaults__
        if defs is None:
            raise ResolveError('function __defaults__ is None')
        return defs

    if isinstance(ref, FuncKwDefaultsRef):
        fn = resolve_ref(ref.func, ctx)
        if type(fn) is not types.FunctionType:
            raise ResolveError(f'FuncKwDefaultsRef target is not function: {type(fn)}')
        kw = fn.__kwdefaults__
        if type(kw) is not dict:
            raise ResolveError('function __kwdefaults__ is not dict')
        return kw

    if isinstance(ref, FuncClosureCellRef):
        fn = resolve_ref(ref.func, ctx)
        if type(fn) is not types.FunctionType:
            raise ResolveError(f'FuncClosureCellRef target is not function: {type(fn)}')
        cl = fn.__closure__
        if cl is None or not (0 <= ref.index < len(cl)):
            raise ResolveError(f'closure index {ref.index} out of range')
        return cl[ref.index]

    if isinstance(ref, CellContentsRef):
        cell = resolve_ref(ref.cell, ctx)
        if type(cell) is not _CELL_TYPE:
            raise ResolveError(f'CellContentsRef target is not cell: {type(cell)}')

        try:
            return ta.cast(ta.Any, cell).cell_contents
        except ValueError:
            raise ResolveError('empty closure cell') from None

    if isinstance(ref, TupleItemRef):
        tup = resolve_ref(ref.owner, ctx)
        if type(tup) is not tuple or not (0 <= ref.index < len(tup)):
            raise ResolveError(f'tuple index {ref.index} out of range')
        return tup[ref.index]

    if isinstance(ref, DictItemRef):
        dobj = resolve_ref(ref.owner, ctx)
        if type(dobj) is not dict or ref.key not in dobj:
            raise ResolveError(f'dict key {ref.key!r} missing')
        return dobj[ref.key]

    if isinstance(ref, InstanceSlotAttrRef):
        owner = resolve_ref(ref.owner, ctx)
        tp = type(owner)
        # Only permit raw dict / safe CPython internal descriptors (e.g. typing._SpecialGenericAlias.__origin__).
        if _SGA_TYPE is not None and tp is _SGA_TYPE and ref.attr == '__origin__':
            return object.__getattribute__(owner, '__origin__')

        if tp is types.MethodType:
            if ref.attr == '__func__':
                return ta.cast(types.MethodType, owner).__func__
            if ref.attr == '__self__':
                return ta.cast(types.MethodType, owner).__self__

        if tp is types.BuiltinFunctionType and ref.attr == '__self__':
            return ta.cast(ta.Any, owner).__self__
        if tp is types.CodeType and ref.attr == 'co_consts':
            return ta.cast(types.CodeType, owner).co_consts
        if tp is types.CodeType and ref.attr == 'co_names':
            return ta.cast(types.CodeType, owner).co_names
        if tp is types.FunctionType and ref.attr == '__globals__':
            return ta.cast(types.FunctionType, owner).__globals__

        if tp is types.FunctionType and ref.attr == '__builtins__':
            fb: object = object.__getattribute__(owner, '__builtins__')
            if type(fb) is dict:
                return fb
            if type(fb) is types.ModuleType and type(fb.__dict__) is dict:
                return fb.__dict__
            raise ResolveError(f'unsupported function __builtins__ type {type(fb)}')

        # Safe instance __dict__ read without triggering __getattribute__ or descriptors:
        try:
            od = object.__getattribute__(owner, '__dict__')
        except AttributeError:
            raise ResolveError(f'cannot safely read {ref.attr!r} on {tp}') from None

        if type(od) is not dict or ref.attr not in od:
            raise ResolveError(f'instance dict attr {ref.attr!r} missing')
        return od[ref.attr]

    if isinstance(ref, PrimitiveRef):
        k = ref.kind
        if k == 'int':
            return int(ref.data)
        if k == 'float':
            return struct.unpack('<d', ref.data)[0]
        if k == 'str':
            return sys.intern(ref.data)
        if k == 'bytes':
            return bytes(ref.data)
        if k == 'tuple':
            return tuple(resolve_ref(item, ctx) for item in ref.data)
        if k == 'frozenset':
            return frozenset(resolve_ref(item, ctx) for item in ref.data)
        if k == 'frozendict':
            return frozendict((resolve_ref(kr, ctx), resolve_ref(vr, ctx)) for kr, vr in ref.data)
        raise ResolveError(f'unknown primitive kind {k!r}')

    raise ResolveError(f'unsupported ObjRef: {ref!r}')


##
# Symbolizer (Process 1 -> ObjRef)


class SymbolizeError(Exception):
    """An object cannot be symbolized into a verified cross-process `ObjRef`."""


class RefSymbolizer:
    """
    Converts live Process-1 Python objects into verified `ObjRef`s.

    Maintains a HIR-context provenance table (`hints`: `id(obj) -> ObjRef`) seeded from the function's own `code`,
    `dicts`, `GuardGlobal`, `GuardFunction`, `GuardCell`, `CallKnown`, etc., so module-level aliases, compiled regexes,
    closure cells, defaults, and arbitrary user-script globals resolve in O(1) without heap scanning.
    """

    def __init__(
            self,
            code: types.CodeType,
            *,
            own_globals: dict[str, ta.Any] | None = None,
            own_builtins: dict[str, ta.Any] | None = None,
    ) -> None:
        super().__init__()

        self._code = code
        self._own_globals = own_globals
        self._own_builtins = own_builtins
        self._verify_ctx = ResolveContext(code, own_globals=own_globals, own_builtins=own_builtins)
        self._hints: dict[int, ObjRef] = {}
        self._fallback_hints: dict[int, ObjRef] = {}
        self._memo: dict[int, ObjRef] = {}
        self._in_progress: set[int] = set()
        self._deep_globals_index: dict[int, ObjRef] | None = None

        # Seed code self, co_names, co_consts (including nested tuples), and own dicts.
        self._hints[id(code)] = CodeSelfRef()
        for idx, name in enumerate(code.co_names):
            if not _is_canonical_primitive(name):
                self._hints.setdefault(id(name), CodeNameRef(idx))
        self._seed_consts(code.co_consts, ())
        if own_globals is not None:
            gref = self._module_dict_ref_or_own(own_globals, is_own_globals=True)
            self._hints.setdefault(id(own_globals), gref)

        if own_builtins is not None:
            if own_builtins is builtins.__dict__:
                self._hints.setdefault(id(own_builtins), SingletonRef('builtins.dict'))
            else:
                self._hints.setdefault(id(own_builtins), OwnBuiltinsDictRef())

    def _seed_consts(self, tup: tuple[object, ...], prefix: tuple[int, ...]) -> None:
        for idx, val in enumerate(tup):
            path = (*prefix, idx)

            # Only hint non-singleton, non-canonical objects (prefer SingletonRef / PrimitiveRef so canonical
            # primitives never alias to code constants or mutable module globals).
            if id(val) not in SINGLETON_BY_ID and not _is_canonical_primitive(val):
                self._hints.setdefault(id(val), CodeConstRef(path))
            if type(val) is tuple:
                self._seed_consts(val, path)

    def _module_dict_ref_or_own(self, d: dict[str, ta.Any], *, is_own_globals: bool = False) -> ObjRef:
        if d is builtins.__dict__:
            return SingletonRef('builtins.dict')
        mname = d.get('__name__')
        if type(mname) is str:
            mod = sys.modules.get(mname)
            if type(mod) is types.ModuleType and mod.__dict__ is d:
                return ModuleDictRef(mname)

        if is_own_globals and d is self._own_globals:
            return OwnGlobalsDictRef()
        if d is self._own_builtins:
            return OwnBuiltinsDictRef()
        raise SymbolizeError('dict is neither a sys.modules dict nor own_globals/own_builtins')

    def add_hint(self, obj: object, ref: ObjRef) -> None:
        """Register a verified structural provenance hint `id(obj) -> ref` (first valid hint wins)."""

        oid = id(obj)
        if oid in self._hints or oid in SINGLETON_BY_ID or _is_canonical_primitive(obj):
            return
        if self._verify(ref, obj):
            self._hints[oid] = ref

    def add_fallback_hint(self, obj: object, ref: ObjRef) -> None:
        """
        Register a verified mutable-dict fallback hint `id(obj) -> ref`.

        Consulted only AFTER canonical identity resolution (modules, types, functions, codes, builtins, descriptors,
        enums) so aliased globals (e.g. `F = fn_b` or `CLS = Sub`) resolve to their canonical `QualnameRef` rather than
        a tautological lookup of the global slot itself.
        """

        oid = id(obj)
        if oid in self._fallback_hints or oid in SINGLETON_BY_ID or _is_canonical_primitive(obj):
            return
        if self._verify(ref, obj):
            self._fallback_hints[oid] = ref

    def hint_dict(self, d: dict[str, ta.Any]) -> ObjRef | None:
        oid = id(d)
        if oid in self._hints:
            return self._hints[oid]
        if oid in SINGLETON_BY_ID:
            return SingletonRef(SINGLETON_BY_ID[oid])

        try:
            ref = self._module_dict_ref_or_own(d, is_own_globals=(d is self._own_globals))
        except SymbolizeError:
            return None

        if self._verify(ref, d):
            self._hints[oid] = ref
            return ref

        return None

    def hint_global_lookup(self, gdict: dict[str, ta.Any], bdict: dict[str, ta.Any], name: str, obj: object) -> None:
        """Record a fallback provenance hint that `obj` was found as `name` in `(gdict, bdict)` (from `GuardGlobal`)."""

        if id(obj) in self._fallback_hints or id(obj) in SINGLETON_BY_ID or _is_canonical_primitive(obj):
            return

        if type(gdict) is dict and name in gdict and gdict[name] is obj:
            dref = self.hint_dict(gdict)
            if isinstance(dref, ModuleDictRef):
                self.add_fallback_hint(obj, ModuleAttrRef(dref.module, name))
                return

            if isinstance(dref, OwnGlobalsDictRef):
                self.add_fallback_hint(obj, OwnGlobalAttrRef(name, from_builtins=False))
                return

            if dref is not None:
                self.add_fallback_hint(obj, DictItemRef(dref, name))
                return

        if type(bdict) is dict and name in bdict and bdict[name] is obj:
            bref = self.hint_dict(bdict)
            if isinstance(bref, SingletonRef) and bref.name == 'builtins.dict':
                self.add_fallback_hint(obj, ModuleAttrRef('builtins', name))
                return

            if isinstance(bref, ModuleDictRef):
                self.add_fallback_hint(obj, ModuleAttrRef(bref.module, name))
                return

            if isinstance(bref, OwnBuiltinsDictRef):
                self.add_fallback_hint(obj, OwnGlobalAttrRef(name, from_builtins=True))
                return

            if bref is not None:
                self.add_fallback_hint(obj, DictItemRef(bref, name))

    def hint_code_consts(self, code_obj: types.CodeType, code_ref: ObjRef) -> None:
        """Seed non-primitive `co_consts` entries of a spliced/callee `CodeType` via `InstanceSlotAttrRef`."""

        cc_ref = InstanceSlotAttrRef(code_ref, 'co_consts')
        stack: list[tuple[tuple[object, ...], ObjRef, int]] = [(code_obj.co_consts, cc_ref, 0)]
        while stack:
            tup, parent_ref, depth = stack.pop()
            if depth > 3:
                continue
            for idx, val in enumerate(tup):
                oid = id(val)
                item_ref = TupleItemRef(parent_ref, idx)
                if (
                        oid not in SINGLETON_BY_ID and
                        oid not in self._hints and
                        not _is_canonical_primitive(val) and
                        type(val) is not str
                ):
                    self._hints[oid] = item_ref
                if type(val) is tuple and len(val) <= 32:
                    stack.append((val, item_ref, depth + 1))

    def hint_function(self, fn: types.FunctionType) -> None:
        """Seed provenance for a function's code, co_consts, defaults, kwdefaults, and closure cells."""

        try:
            fref = self.symbolize(fn)
        except SymbolizeError:
            return

        code_ref = FuncCodeRef(fref, code_digest(fn.__code__))
        self.add_hint(fn.__code__, code_ref)
        self.hint_code_consts(fn.__code__, code_ref)
        g = fn.__globals__
        if type(g) is dict:
            gref = self.hint_dict(g)
            if gref is None:
                # Private/synthetic globals dict (e.g. dataclasses/namedtuple/omcore codegen exec()):
                gref = InstanceSlotAttrRef(fref, '__globals__')
                self.add_hint(g, gref)

            if id(g) in self._hints:
                for gk, gv in list(g.items()):
                    if (
                            type(gk) is str and
                            id(gv) not in SINGLETON_BY_ID and
                            id(gv) not in self._fallback_hints and
                            not _is_canonical_primitive(gv)
                    ):
                        self.add_fallback_hint(gv, DictItemRef(self._hints[id(g)], gk))

        fb = object.__getattribute__(fn, '__builtins__')
        if type(fb) is dict and id(fb) not in SINGLETON_BY_ID and id(fb) not in self._hints:
            if self.hint_dict(fb) is None:
                self.add_hint(fb, InstanceSlotAttrRef(fref, '__builtins__'))

        defs = fn.__defaults__
        if defs is not None:
            dref = FuncDefaultsRef(fref)
            self.add_hint(defs, dref)
            for i, item in enumerate(defs):
                self.add_hint(item, TupleItemRef(dref, i))

        kw = fn.__kwdefaults__
        if type(kw) is dict:
            kwref = FuncKwDefaultsRef(fref)
            self.add_hint(kw, kwref)
            for k, v in kw.items():
                if type(k) is str:
                    self.add_hint(v, DictItemRef(kwref, k))

        cl = fn.__closure__
        if cl is not None:
            for i, cell in enumerate(cl):
                cref = FuncClosureCellRef(fref, i)
                self.add_hint(cell, cref)
                try:
                    val = cell.cell_contents
                except ValueError:
                    continue

                self.add_hint(val, CellContentsRef(cref))

    def _verify(self, ref: ObjRef, expected: object) -> bool:
        try:
            got = resolve_ref(ref, self._verify_ctx)
        except ResolveError:
            return False

        return got is expected

    def symbolize(self, obj: object, *, allow_value: bool = False) -> ObjRef:
        """
        Return a verified `ObjRef` resolving to `obj`.

        When `allow_value=False` (default, required for identity guards, types, functions, dicts, pinned refs), the
        resolved object in Process 1 MUST satisfy `resolve(ref) is obj`.
        """

        oid = id(obj)
        if oid in self._memo:
            return self._memo[oid]
        if oid in self._in_progress:
            raise SymbolizeError(f'cyclic ObjRef for {type(obj).__name__}')
        self._in_progress.add(oid)
        try:
            ref = self._symbolize_inner(obj, allow_value=allow_value)
            self._memo[oid] = ref
            return ref
        finally:
            self._in_progress.discard(oid)

    def _symbolize_inner(self, obj: object, *, allow_value: bool) -> ObjRef:  # noqa: C901, PLR0911, PLR0912
        oid = id(obj)

        # 1. Exact singletons first (None, True, False, builtin types/functions, etc.)
        if oid in SINGLETON_BY_ID:
            return SingletonRef(SINGLETON_BY_ID[oid])

        # 1b. Canonical process-wide immortal primitives (small ints, already-immortal interned strs).
        # Must precede hints and own_globals scans so constants never alias mutable globals or unrelated co_consts.
        tp = type(obj)
        if tp is int:
            v = ta.cast(int, obj)
            if _SMALL_INT_LO <= v < _SMALL_INT_HI:
                return PrimitiveRef('int', v)
        if tp is str:
            s = ta.cast(str, obj)
            if _is_immortal(s) and sys.intern(s) is s:
                return PrimitiveRef('str', s)

        # 2. Pre-seeded structural hints (code self, co_consts, co_names, own dicts, function internals)
        if oid in self._hints:
            href = self._hints[oid]
            if self._verify(href, obj):
                return href

        if tp is types.LazyImportType:
            raise SymbolizeError('cannot symbolize LazyImportType')

        # 3. Modules
        if tp is types.ModuleType:
            mname = getattr(obj, '__name__', None)
            if type(mname) is str:
                mref = ModuleRef(mname)
                if self._verify(mref, obj):
                    return mref

        # 4. Module dicts / own dicts
        if tp is dict:
            dref = self.hint_dict(ta.cast('dict[str, ta.Any]', obj))
            if dref is not None:
                return dref

        # 5. Classes (types & metaclasses)
        if issubclass(tp, type):
            cls = ta.cast(type, obj)
            tref = self._symbolize_type(cls)
            if tref is not None:
                return tref

        # 6. Python functions (top-level, methods, @classmethod, @staticmethod, @property fget/fset)
        if tp is types.FunctionType:
            fn = ta.cast(types.FunctionType, obj)
            fref = self._symbolize_function(fn)
            if fref is not None:
                return fref

        # 6b. Code objects (`types.CodeType`): look up owning function in `own_globals` or loaded module matching
        # `co_filename` (zero heap scan — only inspects dicts of already-loaded modules matching that filename).
        if tp is types.CodeType:
            cref = self._symbolize_code(ta.cast(types.CodeType, obj))
            if cref is not None:
                return cref

        # 7. Builtin functions / C methods (with module, type, or hinted __self__)
        if tp is types.BuiltinFunctionType or tp.__name__ == 'builtin_function_or_method':
            bref = self._symbolize_builtin_fn(obj)
            if bref is not None:
                return bref

        # 8. Method / wrapper / getset / member / classmethod descriptors (`obj.__objclass__`, `obj.__name__`)
        if tp in (
                _METHOD_DESCR_TYPE,
                _WRAPPER_DESCR_TYPE,
                _GETSET_DESCR_TYPE,
                _MEMBER_DESCR_TYPE,
                _CLASSMETHOD_DESCR_TYPE,
        ):
            owner_cls = getattr(obj, '__objclass__', None)
            dname = getattr(obj, '__name__', None)
            if owner_cls is not None and issubclass(type(owner_cls), type) and type(dname) is str:
                owner_ref = self.symbolize(owner_cls)
                cand = TypeAttrRef(owner_ref, dname)
                if self._verify(cand, obj):
                    return cand

        # 9. `typing._SpecialGenericAlias` (e.g. `typing.Mapping`, `typing.Sequence`)
        if _SGA_TYPE is not None and tp is _SGA_TYPE:
            sref = self._symbolize_typing_alias(obj)
            if sref is not None:
                return sref

        # 10. Enum members (`enum.Enum` / `enum.IntEnum` / `enum.Flag` — ubiquitous in `paal/qbe` & `paal/asm`!)
        eref = self._symbolize_enum_member(obj, tp)
        if eref is not None:
            return eref

        # 10b. `functools.cached_property` (and similar function-wrapping descriptors with `.func` on a class)
        if tp is functools.cached_property:
            inner_fn = object.__getattribute__(obj, 'func')
            if type(inner_fn) is types.FunctionType:
                mod = inner_fn.__module__
                qname = inner_fn.__qualname__
                if type(mod) is str and type(qname) is str and '<locals>' not in qname:
                    qcand = QualnameRef(mod, qname)
                    if self._verify(qcand, obj):
                        return qcand

        # 10c. `functools._lru_cache_wrapper` (module-level or class-level `@functools.cache` / `@lru_cache`)
        if tp is lru_cache_layout().wrapper_type:
            inner = getattr(obj, '__wrapped__', None)
            if type(inner) is types.FunctionType:
                mod = inner.__module__
                qname = inner.__qualname__
                if type(mod) is str and type(qname) is str and '<locals>' not in qname:
                    qcand = QualnameRef(mod, qname)
                    if self._verify(qcand, obj):
                        return qcand

        # 10d. Mutable-dict fallback provenance hints (from GuardGlobal / function globals; checked after canonical
        # refs so aliased functions/classes/enums/primitives resolve to their canonical identity, not the mutable slot).
        if oid in self._fallback_hints:
            fhref = self._fallback_hints[oid]
            if self._verify(fhref, obj):
                return fhref

        # 11. Own-globals direct scan fallback (O(|own_globals|), ONLY when own_globals is a single module dict)
        if self._own_globals is not None:
            gref = self._find_in_dict(self._own_globals, obj)
            if gref is not None:
                return gref
            gref2 = self._find_in_own_globals_deep(obj)
            if gref2 is not None:
                return gref2

        # 12. Primitives (exact identity for interned str / small int, or value-reconstructed if `allow_value`)
        if tp is str:
            s = ta.cast(str, obj)
            if sys.intern(s) is s:
                return PrimitiveRef('str', s)
            if allow_value:
                return PrimitiveRef('str', s)

        if tp is int:
            v = ta.cast(int, obj)
            if _SMALL_INT_LO <= v < _SMALL_INT_HI:
                return PrimitiveRef('int', v)
            if allow_value:
                return PrimitiveRef('int', v)

        if tp is float and allow_value:
            return PrimitiveRef('float', struct.pack('<d', ta.cast(float, obj)))

        if tp is bytes and allow_value:
            return PrimitiveRef('bytes', ta.cast(bytes, obj))

        if tp is tuple and allow_value:
            items = tuple(self.symbolize(x, allow_value=True) for x in ta.cast('tuple[object, ...]', obj))
            return PrimitiveRef('tuple', items)

        raise SymbolizeError(f'cannot symbolize {tp.__module__}.{tp.__qualname__} at {oid:#x}')

    def _symbolize_type(self, cls: type) -> ObjRef | None:
        mod = _safe_type_module(cls)
        qname = _safe_type_qualname(cls)
        if mod and qname and '<locals>' not in qname:
            cand = QualnameRef(mod, qname)
            if self._verify(cand, cls):
                return cand

        # Dynamically created classes (e.g. NamedTuple / dataclass / enum) may live in own_globals under another name.
        if self._own_globals is not None:
            cand2 = self._find_in_dict(self._own_globals, cls)
            if cand2 is not None:
                return cand2

        if mod and mod in sys.modules:
            m = sys.modules[mod]
            if type(m) is types.ModuleType and type(m.__dict__) is dict:
                cand3 = self._find_in_dict(m.__dict__, cls)
                if cand3 is not None:
                    return cand3

        return None

    def _symbolize_function(self, fn: types.FunctionType) -> ObjRef | None:
        mod = fn.__module__
        qname = fn.__qualname__
        if type(mod) is str and type(qname) is str and '<locals>' not in qname:
            for unwrap in ('', 'classmethod', 'staticmethod', 'fget', 'fset', 'cached_property'):
                cand = QualnameRef(mod, qname, unwrap=unwrap)
                if self._verify(cand, fn):
                    return cand

        # Dataclass / NamedTuple generated `__init__`/`__new__`/`__eq__` often have `__module__` of defining module
        # or `fn.__globals__` pointing to that module even when `__qualname__` lacks the class prefix!
        gdict = fn.__globals__
        if type(gdict) is dict:
            # Check top-level module dict
            found = self._find_in_dict(gdict, fn)
            if found is not None:
                return found

            # Check classes in `gdict` whose `__dict__` holds `fn` under `fn.__name__` (covers dataclass/NamedTuple
            # generated methods whose `__qualname__` is `'__init__'` or `'__create_fn__.<locals>.__init__'`!).
            fname = fn.__name__
            if type(fname) is str:
                mref = self.hint_dict(gdict)
                if isinstance(mref, (ModuleDictRef, OwnGlobalsDictRef)):
                    for v in gdict.values():
                        if not issubclass(type(v), type):
                            continue
                        td = _safe_type_dict(ta.cast(type, v))
                        if fname not in td:
                            continue
                        raw = td[fname]
                        for unwrap in ('', 'classmethod', 'staticmethod', 'fget', 'fset', 'cached_property'):
                            try:
                                if _unwrap_descriptor(raw, unwrap) is fn:
                                    cls_ref = self.symbolize(v)
                                    tcand = TypeAttrRef(cls_ref, fname, unwrap=unwrap)
                                    if self._verify(tcand, fn):
                                        return tcand
                            except (ResolveError, SymbolizeError):
                                continue

        return None

    def _symbolize_code(self, cobj: types.CodeType) -> ObjRef | None:
        """Resolve an arbitrary `types.CodeType` to `FuncCodeRef(owner_func, digest)` via its defining module."""

        def check_dict(d: dict[str, ta.Any]) -> ObjRef | None:
            for val in list(d.values()):
                vtp = type(val)
                if vtp is types.FunctionType and val.__code__ is cobj:
                    try:
                        fref = self.symbolize(val)
                    except SymbolizeError:
                        continue

                    cand = FuncCodeRef(fref, code_digest(cobj))
                    if self._verify(cand, cobj):
                        return cand

                elif issubclass(vtp, type):
                    td = _safe_type_dict(ta.cast(type, val))
                    for mv in td.values():
                        for unwrap in ('', 'classmethod', 'staticmethod', 'fget', 'fset', 'cached_property'):
                            try:
                                raw = _unwrap_descriptor(mv, unwrap)
                            except ResolveError:
                                continue

                            if type(raw) is types.FunctionType and raw.__code__ is cobj:
                                try:
                                    fref = self.symbolize(raw)
                                except SymbolizeError:
                                    continue

                                cand = FuncCodeRef(fref, code_digest(cobj))
                                if self._verify(cand, cobj):
                                    return cand

            return None

        if self._own_globals is not None:
            found = check_dict(self._own_globals)
            if found is not None:
                return found

        fname = cobj.co_filename
        for mod in list(sys.modules.values()):
            if type(mod) is not types.ModuleType or type(mod.__dict__) is not dict:
                continue

            if getattr(mod, '__file__', None) == fname:
                found = check_dict(mod.__dict__)
                if found is not None:
                    return found

        return None

    def _symbolize_builtin_fn(self, obj: object) -> ObjRef | None:
        bself = getattr(obj, '__self__', None)
        bname = getattr(obj, '__name__', None)
        if type(bname) is not str:
            return None

        if type(bself) is types.ModuleType:
            mname = getattr(bself, '__name__', None)
            if type(mname) is str:
                cand = ModuleAttrRef(mname, bname)
                if self._verify(cand, obj):
                    return cand

        if bself is not None and issubclass(type(bself), type):
            try:
                owner_ref = self.symbolize(bself)
            except SymbolizeError:
                return None

            # E.g. `dict.fromkeys` (class method descriptor bound to type)
            tcand = TypeAttrRef(owner_ref, bname)
            if self._verify(tcand, obj):
                return tcand

        return None

    def _symbolize_typing_alias(self, obj: object) -> ObjRef | None:
        # Look up by `_name` in `typing` module's dict (e.g. `typing.Mapping`, `typing.Sequence`).
        tname = object.__getattribute__(obj, '_name') if hasattr(obj, '_name') else None
        if type(tname) is str:
            cand = ModuleAttrRef('typing', tname)
            if self._verify(cand, obj):
                return cand

        return None

    def _symbolize_enum_member(self, obj: object, tp: type) -> ObjRef | None:
        # Check if `tp` is an Enum subclass via raw `_member_map_` in `tp.__dict__` (zero user code executed).
        td = _safe_type_dict(tp)
        mmap = td.get('_member_map_')
        if type(mmap) is not dict:
            return None

        try:
            cls_ref = self.symbolize(tp)
        except SymbolizeError:
            return None

        for mname, mval in mmap.items():
            if mval is obj and type(mname) is str:
                cand = TypeAttrRef(cls_ref, mname)
                if self._verify(cand, obj):
                    return cand

        return None

    def _find_in_own_globals_deep(self, obj: object) -> ObjRef | None:
        """
        Lazy 1-level-deep lookup across classes and directly imported modules in `self._own_globals`.
        Catches cross-module tables (`il.OP_INFO`, `frozenset`s, class-dict integer constants like `O.add`) using
        raw `__dict__` access ONLY (zero `getattr`, zero imports, zero heap scans), built lazily once on first miss.
        """

        idx = self._deep_globals_index
        if idx is None:
            idx = {}
            self._deep_globals_index = idx
            g = self._own_globals
            if g is not None:
                gref = self.hint_dict(g)
                for k, v in list(g.items()):
                    if type(k) is not str:
                        continue
                    vtp = type(v)
                    if issubclass(vtp, type):
                        owner_ref: ObjRef | None = None
                        if isinstance(gref, ModuleDictRef):
                            owner_ref = ModuleAttrRef(gref.module, k)

                        elif isinstance(gref, OwnGlobalsDictRef):
                            owner_ref = OwnGlobalAttrRef(k, from_builtins=False)

                        if owner_ref is not None:
                            for ak, av in _safe_type_dict(ta.cast(type, v)).items():
                                if type(ak) is str and id(av) not in SINGLETON_BY_ID:
                                    idx.setdefault(id(av), TypeAttrRef(owner_ref, ak))

                    elif vtp is types.ModuleType:
                        mname = getattr(v, '__name__', None)
                        md = v.__dict__
                        if type(mname) is str and sys.modules.get(mname) is v and type(md) is dict:
                            for mk, mv in list(md.items()):
                                if type(mk) is not str:
                                    continue
                                if id(mv) not in SINGLETON_BY_ID:
                                    idx.setdefault(id(mv), ModuleAttrRef(mname, mk))

                                if issubclass(type(mv), type):
                                    mcls_ref = ModuleAttrRef(mname, mk)
                                    for ak, av in _safe_type_dict(ta.cast(type, mv)).items():
                                        if type(ak) is str and id(av) not in SINGLETON_BY_ID:
                                            idx.setdefault(id(av), TypeAttrRef(mcls_ref, ak))

        cand = idx.get(id(obj))
        if cand is not None and self._verify(cand, obj):
            return cand
        return None

    def _find_in_dict(self, d: dict[str, ta.Any], obj: object) -> ObjRef | None:
        dref = self.hint_dict(d)
        if dref is None:
            return None

        for k, v in d.items():
            if v is obj and type(k) is str:
                if isinstance(dref, ModuleDictRef):
                    cand: ObjRef = ModuleAttrRef(dref.module, k)

                elif isinstance(dref, OwnGlobalsDictRef):
                    cand = OwnGlobalAttrRef(k, from_builtins=False)

                elif isinstance(dref, SingletonRef) and dref.name == 'builtins.dict':
                    cand = ModuleAttrRef('builtins', k)

                else:
                    cand = DictItemRef(dref, k)

                if self._verify(cand, obj):
                    return cand

        return None
