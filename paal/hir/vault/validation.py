"""
Load-time validation records for cached HIR native code.

Inspired by OpenJ9 SCC validation records: every assumption baked into HIR machine code (class/metaclass existence,
inline-value or `__slots__` field offsets, `GuardUnshadowed` shared-keys layout, `LoadGetSet` descriptors,
`GuardFunction` callee code/defaults/version, `CallC` `CTarget` flags, `CallRecord` layout, `GuardGlobal` bindings,
constant immortality, and required runtime setups) is re-verified in the target process BEFORE attaching machine code.

Any mismatch fails closed -> clean cache miss and normal JIT compilation.
"""
import ctypes
import functools
import sys
import threading
import types
import typing as ta

from ... import _rt
from ...cpy.layout import object_layout
from ...sites.caches import GlobalCacheCells
from ...sites.caches import RecordCtor
from ...sites.calls import _abc_shortcut
from ...sites.records import _called_as_type
from ...sites.records import _dataclass_init
from ...sites.records import _dict_store_init
from ...sites.records import _namedtuple_new
from ...utils import dataclasses as dc
from ..lifting.plans import plan_delete
from ..lifting.plans import plan_delete_via_object
from ..lifting.plans import plan_method_behind_dict
from ..lowering.entries import layout as entry_layout
from .keys import code_digest
from .refs import ObjRef
from .refs import ResolveContext
from .refs import ResolveError
from .refs import resolve_ref


##


_OBJ = object_layout()
_TYPE_LAYOUT = _rt.get_type_layout()
_INLINE_MANAGED_HEAP = (
    (1 << 9) | _TYPE_LAYOUT['inline_values_flag'] | _TYPE_LAYOUT['managed_dict_flag']
)
_IMMUTABLETYPE = 1 << 8
_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)
_PRESEED_LOCK = threading.Lock()


def _maybe_preseed_inline_keys(cls: type, keys: tuple[str, ...]) -> None:
    """
    Pre-seed a heap type's split inline shared keys (`_ht_cached_keys`) with the exact attribute order observed at
    compile time when the type has not been instantiated yet (or when CPython only pre-seeded a strict `__init__`
    prefix and later methods add trailing attributes). Safe & fail-closed: skips classes defining `__del__`, skips
    data descriptors, and never alters a diverging existing prefix (subsequent `FieldPlanCheck` / `StorePlanCheck`
    will reject any real layout mismatch).
    """

    if not keys or (cls.__flags__ & _INLINE_MANAGED_HEAP) != _INLINE_MANAGED_HEAP:
        return
    cur = _rt.type_inline_keys(cls)
    if cur is not None and len(cur) >= len(keys):
        return

    with _PRESEED_LOCK:
        cur = _rt.type_inline_keys(cls)
        if cur is not None:
            if len(cur) >= len(keys) or keys[:len(cur)] != cur:
                return
            missing = keys[len(cur):]
        else:
            missing = keys

        mro = cls.__mro__
        for base in mro[:-1]:
            btd = type.__dict__['__dict__'].__get__(base)
            if '__del__' in btd:
                return

        to_set: list[str] = []
        for fname in missing:
            is_descr = False
            for base in mro[:-1]:
                btd = type.__dict__['__dict__'].__get__(base)
                if fname in btd and hasattr(type(btd[fname]), '__set__'):
                    is_descr = True
                    break
            if not is_descr:
                to_set.append(fname)

        if not to_set:
            return

        try:
            inst: object = object.__new__(cls)
            for fname in to_set:
                object.__setattr__(inst, fname, None)
            del inst
        except Exception:  # noqa: BLE001, S110
            pass


class ValidationError(Exception):
    """A load-time assumption did not match the live process state."""


##
# Validation record types


@dc.dataclass(frozen=True, slots=True)
class ValidationRecord:
    """Base class for load-time validation records."""


@dc.dataclass(frozen=True, slots=True)
class RuntimeSetupCheck(ValidationRecord):
    """Ensure process-wide C runtime shortcut state is initialized (`'abc'` or `'partial'`)."""

    kind: str


@dc.dataclass(frozen=True, slots=True)
class TypeCheck(ValidationRecord):
    """Verify `cls_ref` resolves to a `type` with a non-zero version tag (and immutability/ctor-alloc if required)."""

    cls: ObjRef
    require_immutable: bool = False
    require_ctor_alloc: bool = False
    require_arena_basicsize: int = 0


@dc.dataclass(frozen=True, slots=True)
class InlineKeysPreseed(ValidationRecord):
    """Pre-seed an uninstantiated heap type's `_ht_cached_keys` before `FieldPlanCheck` / `StorePlanCheck`."""

    cls: ObjRef
    keys: tuple[str, ...]


@dc.dataclass(frozen=True, slots=True)
class FieldPlanCheck(ValidationRecord):
    """Verify `LoadField` / `LoadMember` / `LoadTupleItem` / `GuardFieldIs` layout offsets match Process 2."""

    cls: ObjRef
    attr: str
    plan_kind: str  # 'instance', 'slot', 'member', 'own_value', 'tuple_field', 'sga_origin', 'method_field'
    offset: int
    valid_offset: int
    tuple_index: int = -1
    has_default: bool = False
    default: ObjRef | None = None
    member_kind: str = ''


@dc.dataclass(frozen=True, slots=True)
class StorePlanCheck(ValidationRecord):
    """Verify `StoreField` / `StoreMember` target slot/inline-value/member offset matches Process 2."""

    cls: ObjRef
    attr: str
    via_object_setattr: bool
    slot: bool
    offset: int
    member_kind: str = ''


@dc.dataclass(frozen=True, slots=True)
class DeletePlanCheck(ValidationRecord):
    """Verify `DeleteField` inline-value offsets match Process 2."""

    cls: ObjRef
    attr: str
    via_object_delattr: bool
    offset: int
    valid_offset: int


@dc.dataclass(frozen=True, slots=True)
class UnshadowedCheck(ValidationRecord):
    """Verify `GuardUnshadowed`: `attr` is absent from `cls`'s shared keys and `valid_offset` matches."""

    cls: ObjRef
    attr: str
    valid_offset: int


@dc.dataclass(frozen=True, slots=True)
class NoDictCheck(ValidationRecord):
    """Verify `GuardNoDict`: lazy-dict offset on `cls` matches."""

    cls: ObjRef
    attr: str
    dict_offset: int


@dc.dataclass(frozen=True, slots=True)
class GetSetCheck(ValidationRecord):
    """Verify `LoadGetSet`: `_rt.plan_getset_attr(cls, attr)` succeeds."""

    cls: ObjRef
    attr: str


@dc.dataclass(frozen=True, slots=True)
class FuncCheck(ValidationRecord):
    """Verify a spliced or bound function's code digest, defaults, kwdefaults, vectorcall, and version."""

    func: ObjRef
    expected_digest: bytes
    has_defaults: bool
    defaults: ObjRef | None
    has_kwdefaults: bool
    kwdefaults: ObjRef | None
    own: bool
    require_version: bool


@dc.dataclass(frozen=True, slots=True)
class GlobalValueCheck(ValidationRecord):
    """Verify `name` in `(globals, builtins)` currently binds to `expected`."""

    globals_dict: ObjRef
    builtins_dict: ObjRef
    name: str
    expected: ObjRef


@dc.dataclass(frozen=True, slots=True)
class CellValueCheck(ValidationRecord):
    """Verify `cell.cell_contents is expected`."""

    cell: ObjRef
    expected: ObjRef


@dc.dataclass(frozen=True, slots=True)
class CTargetCheck(ValidationRecord):
    """Verify `CallC.target`: C callable still has the exact `PyMethodDef` flags and calling shape."""

    callable_ref: ObjRef
    flags: int
    is_method: bool
    has_cls: bool


@dc.dataclass(frozen=True, slots=True)
class LruCacheCheck(ValidationRecord):
    """Verify `CallLruCache.wrapper` is still an unbounded, untyped `functools._lru_cache_wrapper`."""

    wrapper_ref: ObjRef


@dc.dataclass(frozen=True, slots=True)
class RecordCtorCheck(ValidationRecord):
    """Verify `CallRecord`: class still plans as the exact same NamedTuple/dataclass record constructor."""

    cls: ObjRef
    kind: str
    nfields: int
    has_meta: bool
    has_cell: bool
    cell_is_setattr: bool


@dc.dataclass(frozen=True, slots=True)
class ImmortalCheck(ValidationRecord):
    """Verify `obj` is immortal in Process 2 (required whenever `legalize` elided refcounts on it)."""

    obj: ObjRef


@dc.dataclass(frozen=True, slots=True)
class ImmutableVectorcallCheck(ValidationRecord):
    """Verify `_rt.immutable_vectorcall(obj)` is non-zero in Process 2."""

    callable_ref: ObjRef


##
# Helpers reused by both save-time analysis and load-time validation/relocation


def _read_word(addr: int) -> int:
    return ctypes.c_void_p.from_address(addr).value or 0


def extract_c_target(obj: object, *, is_method: bool) -> tuple[int, int, int | None, int] | None:
    """
    Extract `(meth, flags, self_addr, cls_addr)` from a C builtin/method/descriptor, matching
    `paal/hir/lifting/calls.py:CallRules._c_target`.
    """

    tp = type(obj)
    self_addr: int | None
    cls_addr = 0
    if not is_method and (tp is types.BuiltinFunctionType or id(tp) == _OBJ.cmethod_type_addr):
        ml = _read_word(id(obj) + _OBJ.cfunction_ml_offset)
        self_addr = _read_word(id(obj) + _OBJ.cfunction_self_offset)
        if id(tp) == _OBJ.cmethod_type_addr:
            cls_addr = _read_word(id(obj) + _OBJ.cmethod_class_offset)

    elif is_method and tp is types.MethodDescriptorType:
        ml = _read_word(id(obj) + _OBJ.method_descr_method_offset)
        self_addr = None
        cls_addr = id(ta.cast(ta.Any, obj).__objclass__)

    elif not is_method and tp is type and (ta.cast(type, obj).__flags__ & (1 << 8)):
        # Immutable C type invoked through a pure `ll_helper` (e.g. `array.array` -> `paal_array_new1`/`2`).
        return (0, _OBJ.meth_fastcall | _OBJ.meth_keywords, id(obj), 0)

    else:
        return None

    if not ml:
        return None
    flags = ctypes.c_int.from_address(ml + _OBJ.methoddef_flags_offset).value
    meth = _read_word(ml + _OBJ.methoddef_meth_offset)
    if not meth:
        return None
    meth_fast = cls_addr != 0 and flags == (_OBJ.meth_method | _OBJ.meth_fastcall | _OBJ.meth_keywords)
    return (meth, flags, self_addr, cls_addr if meth_fast else 0)


def replan_single_record_ctor(
        cls: type,
        nfields: int,
        expected_kind: str,
) -> tuple[RecordCtor, list[object], GlobalCacheCells | None] | None:
    """
    Re-plan a single `CallRecord` constructor for `cls` in Process 2, returning `(ctor, keep_pins, tuple_cells)`.
    Matches `paal/sites/records.py:plan_record_ctors(..., extended=True)`.
    """

    meta_addr = meta_version = 0
    keep: list[object] = []
    if type(cls) is not type:
        if not isinstance(cls, type) or not _called_as_type(cls):
            return None
        meta_addr, meta_version = id(type(cls)), _rt.type_version(type(cls))
        if not meta_version:
            return None
        keep.append(type(cls))

    if expected_kind == 'tuple':
        fn = _namedtuple_new(cls)
        if fn is None or fn.__code__.co_argcount != nfields + 1:
            return None
        version = _rt.type_version(cls)
        if version == 0:
            return None
        ctor = RecordCtor(
            id(cls),
            version,
            nfields,
            id(fn),
            id(fn.__code__),
            meta_addr=meta_addr,
            meta_version=meta_version,
        )
        cells = GlobalCacheCells((0,), alloc=_rt.global_cells_alloc, release=_rt.global_cells_release)
        keep.extend([cls, fn, fn.__code__])
        return ctor, keep, cells

    if expected_kind == 'dataclass':
        by_dict = _dict_store_init(cls)
        if by_dict is not None and by_dict[0].__code__.co_argcount == nfields + 1:
            init, field_stores = by_dict
            places = [_rt.plan_own_value(cls, st.field) for st in field_stores]
            if not any(p is None for p in places) and len({p[0] for p in places if p is not None}) == 1:
                placed: list[int] = []
                for st, place in zip(field_stores, ta.cast('list[tuple[int, int, int]]', places)):
                    placed += [place[1] << 2, st.arg]
                stores = (ctypes.c_int64 * len(placed))(*placed)
                ctor = RecordCtor(
                    id(cls),
                    ta.cast('tuple', places[0])[0],
                    len(field_stores),
                    id(init),
                    id(init.__code__),
                    kind='dataclass',
                    stores_addr=ctypes.addressof(stores),
                    meta_addr=meta_addr,
                    meta_version=meta_version,
                )
                keep.extend([cls, init, init.__code__, stores])
                return ctor, keep, None

        dc_init = _dataclass_init(cls)
        if dc_init is not None and dc_init[0].__code__.co_argcount == nfields + 1:
            init, field_stores, cell, is_setattr = dc_init
            planned = [_rt.plan_field_store(cls, st.field, cell is not None) for st in field_stores]
            if not any(p is None for p in planned) and len({p[1] for p in planned if p is not None}) == 1:
                words: list[int] = []
                for st, p in zip(field_stores, ta.cast('list[tuple[str, int, int]]', planned)):
                    kind_bits = (p[0] == 'slot') | (2 if st.arg < 0 else 0)
                    words += [(p[2] << 2) | kind_bits, st.arg if st.arg >= 0 else id(st.const)]

                stores = (ctypes.c_int64 * len(words))(*words)
                cell_addr = (id(cell) | (1 if is_setattr else 0)) if cell is not None else 0
                ctor = RecordCtor(
                    id(cls),
                    ta.cast('tuple', planned[0])[1],
                    len(field_stores),
                    id(init),
                    id(init.__code__),
                    kind='dataclass',
                    stores_addr=ctypes.addressof(stores),
                    cell_addr=cell_addr,
                    meta_addr=meta_addr,
                    meta_version=meta_version,
                )
                keep.extend([cls, init, init.__code__, stores])
                if cell is not None:
                    keep.append(cell)

                for st in field_stores:
                    if st.arg < 0:
                        keep.append(st.const)

                return ctor, keep, None

    return None


def get_unshadowed_keys_version(cls: type, attr: str) -> tuple[int, int] | None:
    """
    Verify `attr` is unshadowed on `cls` and return `(keys_version, valid_offset)`.
    Works for both `plan_method` and `plan_class_value` cases without running user code.
    """

    iname = sys.intern(attr)
    pm = _rt.plan_instance_method(cls, iname, True)
    if pm is not None:
        _, _, kv, vo, _ = pm
        if kv and vo:
            return (kv, vo)

    pc = _rt.plan_class_value(cls, iname, True)
    if pc is not None:
        _, kv, vo, _, _ = pc
        if kv and vo:
            return (kv, vo)

    return None


def ensure_runtime_setup(kind: str) -> bool:
    """Run required C runtime one-time setup (`'abc'` or `'partial'`) in Process 2."""

    if kind == 'abc':
        res = _abc_shortcut()
        return res is not None and bool(_rt.abc_counter_addr())

    if kind == 'partial':
        return bool(_rt.partial_setup(functools.partial))
    return False


##
# Validator engine


def validate_record(rec: ValidationRecord, ctx: ResolveContext) -> None:  # noqa: C901, PLR0912
    """Validate one `ValidationRecord` against live Process 2 state; raise `ValidationError` on any mismatch."""

    try:
        _validate_inner(rec, ctx)
    except ResolveError as e:
        raise ValidationError(f'resolve failed for {type(rec).__name__}: {e}') from e


def _validate_inner(rec: ValidationRecord, ctx: ResolveContext) -> None:  # noqa: C901, PLR0912
    if isinstance(rec, RuntimeSetupCheck):
        if not ensure_runtime_setup(rec.kind):
            raise ValidationError(f'runtime setup {rec.kind!r} unavailable')
        return

    if isinstance(rec, TypeCheck):
        cls = resolve_ref(rec.cls, ctx)
        if not issubclass(type(cls), type):
            raise ValidationError(f'expected type, got {type(cls)}')
        tcls = ta.cast(type, cls)
        if _rt.type_version(tcls) == 0:
            raise ValidationError(f'type_version is 0 for {tcls}')
        if rec.require_immutable and not (tcls.__flags__ & _IMMUTABLETYPE):
            raise ValidationError(f'type {tcls} is no longer immutable')
        if rec.require_ctor_alloc and not (_rt.plan_ctor_alloc(tcls) or _rt.plan_list_subclass_alloc(tcls)):
            raise ValidationError(f'type {tcls} is no longer ctor-allocatable')
        if rec.require_arena_basicsize:
            if not _rt.is_arena_struct_type(tcls) or tcls.__basicsize__ != rec.require_arena_basicsize:
                raise ValidationError(
                    f'type {tcls} arena layout mismatch: basicsize={tcls.__basicsize__} '
                    f'expected={rec.require_arena_basicsize}',
                )
        return

    if isinstance(rec, InlineKeysPreseed):
        cls = resolve_ref(rec.cls, ctx)
        if issubclass(type(cls), type):
            _maybe_preseed_inline_keys(ta.cast(type, cls), rec.keys)
        return

    if isinstance(rec, FieldPlanCheck):
        if rec.plan_kind in ('method_field', 'cell_field'):
            # Build-constant MethodType / CellType C struct offsets (verified by epoch).
            return

        if rec.plan_kind == 'sga_origin':
            sga_lay = _rt.sga_origin_layout()
            if sga_lay is None:
                raise ValidationError('sga_origin_layout unavailable')
            _, val_off, valid_off = sga_lay
            if val_off != rec.offset or valid_off != rec.valid_offset:
                raise ValidationError(
                    f'sga_origin offset mismatch: {(val_off, valid_off)} != {(rec.offset, rec.valid_offset)}',
                )

            return

        cls = resolve_ref(rec.cls, ctx)
        if not issubclass(type(cls), type):
            raise ValidationError(f'FieldPlanCheck cls is not type: {type(cls)}')
        tcls = ta.cast(type, cls)
        iname = sys.intern(rec.attr)
        if rec.plan_kind == 'instance':
            planned = _rt.plan_instance_attr(tcls, iname)
            if planned is None:
                raise ValidationError(f'plan_instance_attr({tcls}, {iname!r}) returned None')

            if len(planned) == 3:
                _, off, voff = planned
                if rec.has_default:
                    raise ValidationError(f'expected default for {tcls}.{iname}')
            else:
                _, off, voff, def_obj, _def_ver, fallback = planned
                if rec.has_default:
                    if not fallback or rec.default is None:
                        raise ValidationError(f'fallback mismatch for {tcls}.{iname}')
                    if resolve_ref(rec.default, ctx) is not def_obj:
                        raise ValidationError(f'default object mismatch for {tcls}.{iname}')

            if off != rec.offset or voff != rec.valid_offset:
                raise ValidationError(
                    f'instance field offset mismatch for {tcls}.{iname}: '
                    f'{(off, voff)} != {(rec.offset, rec.valid_offset)}',
                )

            return

        if rec.plan_kind == 'slot':
            ps_slot = _rt.plan_slot_attr(tcls, iname)
            if ps_slot is None or ps_slot[1] != rec.offset or rec.valid_offset != 0:
                raise ValidationError(f'slot offset mismatch for {tcls}.{iname}: {ps_slot} != {rec.offset}')
            return

        if rec.plan_kind == 'member':
            pm_attr = _rt.plan_member_attr(tcls, iname)
            if pm_attr is None or pm_attr[1] != rec.offset or pm_attr[2] != rec.member_kind or rec.valid_offset != 0:
                raise ValidationError(
                    f'member layout mismatch for {tcls}.{iname}: {pm_attr} != {(rec.offset, rec.member_kind)}',
                )
            return

        if rec.plan_kind == 'own_value':
            po = _rt.plan_own_value(tcls, iname)
            if po is None or po[1] != rec.offset or po[2] != rec.valid_offset:
                raise ValidationError(f'own_value offset mismatch for {tcls}.{iname}: {po}')
            return

        if rec.plan_kind == 'tuple_field':
            pt = _rt.plan_tuple_field(tcls, iname)
            if pt is None or pt[1] != rec.tuple_index:
                raise ValidationError(f'tuple_field mismatch for {tcls}.{iname}: {pt} != {rec.tuple_index}')
            return

        raise ValidationError(f'unknown FieldPlanCheck kind {rec.plan_kind!r}')

    if isinstance(rec, StorePlanCheck):
        cls = resolve_ref(rec.cls, ctx)
        if not issubclass(type(cls), type):
            raise ValidationError(f'StorePlanCheck cls is not type: {type(cls)}')
        tcls = ta.cast(type, cls)
        iname = sys.intern(rec.attr)
        if rec.member_kind:
            pm_store = _rt.plan_member_store(tcls, iname, rec.via_object_setattr)
            if pm_store is None or pm_store[1] != rec.offset or pm_store[2] != rec.member_kind:
                raise ValidationError(
                    f'member store plan mismatch for {tcls}.{iname}: {pm_store} != {(rec.offset, rec.member_kind)}',
                )
            return

        if rec.via_object_setattr:
            ps_store = _rt.plan_field_store(tcls, iname, True)
        else:
            ps_store = _rt.plan_store_attr(tcls, iname)

        if ps_store is None:
            raise ValidationError(f'store plan returned None for {tcls}.{iname}')
        kind, _, off = ps_store
        if (kind == 'slot') != rec.slot or off != rec.offset:
            raise ValidationError(f'store plan mismatch for {tcls}.{iname}: {(kind, off)} != {(rec.slot, rec.offset)}')
        return

    if isinstance(rec, DeletePlanCheck):
        cls = resolve_ref(rec.cls, ctx)
        if not issubclass(type(cls), type):
            raise ValidationError(f'DeletePlanCheck cls is not type: {type(cls)}')
        tcls = ta.cast(type, cls)
        iname = sys.intern(rec.attr)
        pd = plan_delete_via_object(tcls, iname) if rec.via_object_delattr else plan_delete(tcls, iname)
        if pd is None or pd.offset != rec.offset or pd.valid_offset != rec.valid_offset:
            raise ValidationError(f'delete plan mismatch for {tcls}.{iname}')
        return

    if isinstance(rec, UnshadowedCheck):
        cls = resolve_ref(rec.cls, ctx)
        if not issubclass(type(cls), type):
            raise ValidationError(f'UnshadowedCheck cls is not type: {type(cls)}')
        got = get_unshadowed_keys_version(ta.cast(type, cls), rec.attr)
        if got is None or got[1] != rec.valid_offset:
            raise ValidationError(f'unshadowed check failed for {cls}.{rec.attr}')
        return

    if isinstance(rec, NoDictCheck):
        cls = resolve_ref(rec.cls, ctx)
        if not issubclass(type(cls), type):
            raise ValidationError(f'NoDictCheck cls is not type: {type(cls)}')
        pm = plan_method_behind_dict(ta.cast(type, cls), sys.intern(rec.attr))
        if pm is None or pm.dict_offset != rec.dict_offset:
            raise ValidationError(f'no-dict check failed for {cls}.{rec.attr}')
        return

    if isinstance(rec, GetSetCheck):
        cls = resolve_ref(rec.cls, ctx)
        if not issubclass(type(cls), type):
            raise ValidationError(f'GetSetCheck cls is not type: {type(cls)}')
        pg = _rt.plan_getset_attr(ta.cast(type, cls), sys.intern(rec.attr))
        if pg is None:
            raise ValidationError(f'plan_getset_attr failed for {cls}.{rec.attr}')
        return

    if isinstance(rec, FuncCheck):
        fn = resolve_ref(rec.func, ctx)
        if type(fn) is not types.FunctionType:
            raise ValidationError(f'FuncCheck target is not function: {type(fn)}')
        if code_digest(fn.__code__) != rec.expected_digest:
            raise ValidationError(f'FuncCheck code digest mismatch for {fn.__qualname__}')

        if rec.has_defaults:
            if rec.defaults is None or fn.__defaults__ is not resolve_ref(rec.defaults, ctx):
                raise ValidationError(f'FuncCheck defaults mismatch for {fn.__qualname__}')

        elif fn.__defaults__ is not None:
            raise ValidationError(f'FuncCheck expected None defaults for {fn.__qualname__}')

        if rec.has_kwdefaults:
            if rec.kwdefaults is None or fn.__kwdefaults__ is not resolve_ref(rec.kwdefaults, ctx):
                raise ValidationError(f'FuncCheck kwdefaults mismatch for {fn.__qualname__}')

        elif fn.__kwdefaults__ is not None:
            raise ValidationError(f'FuncCheck expected None kwdefaults for {fn.__qualname__}')

        elay = entry_layout()
        vc = _read_word(id(fn) + elay.function_vectorcall_offset)
        if rec.own:
            if vc not in (elay.function_default_vectorcall_addr, elay.function_paal_vectorcall_addr):
                raise ValidationError(f'FuncCheck unexpected vectorcall for {fn.__qualname__}')
        else:
            if vc != elay.function_default_vectorcall_addr:
                raise ValidationError(f'FuncCheck non-default vectorcall for {fn.__qualname__}')

        if rec.require_version:
            fver = ctypes.c_uint32.from_address(id(fn) + _OBJ.function_version_offset).value
            cver = _rt.code_version(fn.__code__)
            if not fver or not cver or fver != cver:
                raise ValidationError(f'FuncCheck version mismatch ({fver} vs {cver}) for {fn.__qualname__}')

        return

    if isinstance(rec, GlobalValueCheck):
        g = resolve_ref(rec.globals_dict, ctx)
        b = resolve_ref(rec.builtins_dict, ctx)
        exp = resolve_ref(rec.expected, ctx)
        if type(g) is not dict or type(b) is not dict:
            raise ValidationError('GlobalValueCheck dict is not dict')

        if rec.name in g:
            found = g[rec.name]

        elif rec.name in b:
            found = b[rec.name]

        else:
            raise ValidationError(f'global {rec.name!r} missing')

        if type(found) is types.LazyImportType:
            raise ValidationError(f'global {rec.name!r} is a lazy import')
        if found is not exp:
            raise ValidationError(f'global {rec.name!r} identity mismatch')
        return

    if isinstance(rec, CellValueCheck):
        cell = resolve_ref(rec.cell, ctx)
        exp = resolve_ref(rec.expected, ctx)
        try:
            got = ta.cast(ta.Any, cell).cell_contents
        except (AttributeError, ValueError) as e:
            raise ValidationError(f'cell empty or invalid: {e}') from e

        if got is not exp:
            raise ValidationError('cell contents mismatch')
        return

    if isinstance(rec, CTargetCheck):
        obj = resolve_ref(rec.callable_ref, ctx)
        extracted = extract_c_target(obj, is_method=rec.is_method)
        if extracted is None:
            raise ValidationError(f'extract_c_target failed for {type(obj)}')
        _, flags, _, cls_addr = extracted
        if flags != rec.flags or (cls_addr != 0) != rec.has_cls:
            raise ValidationError(f'CTarget flags/cls mismatch: {flags} != {rec.flags}')
        return

    if isinstance(rec, LruCacheCheck):
        from ...cpy.layout import lru_cache_layout as _lru_layout  # noqa: PLC0415

        lay = _lru_layout()
        wobj = resolve_ref(rec.wrapper_ref, ctx)
        if not lay.valid or type(wobj) is not lay.wrapper_type:
            raise ValidationError(f'LruCacheCheck failed for {type(wobj)}')
        w_any: ta.Any = wobj
        if w_any.cache_info().maxsize is not None or w_any.cache_parameters().get('typed'):
            raise ValidationError(f'LruCacheCheck failed for {type(wobj)}')
        return

    if isinstance(rec, RecordCtorCheck):
        cls = resolve_ref(rec.cls, ctx)
        if not issubclass(type(cls), type):
            raise ValidationError(f'RecordCtorCheck cls is not type: {type(cls)}')
        ctor_planned = replan_single_record_ctor(ta.cast(type, cls), rec.nfields, rec.kind)
        if ctor_planned is None:
            raise ValidationError(f'replan_single_record_ctor failed for {cls}')
        ctor, _, _ = ctor_planned
        if (
                ctor.kind != rec.kind or ctor.nfields != rec.nfields or
                bool(ctor.meta_addr) != rec.has_meta or
                bool(ctor.cell_addr) != rec.has_cell or
                bool(ctor.cell_addr & 1) != rec.cell_is_setattr
        ):
            raise ValidationError(f'RecordCtorCheck shape mismatch for {cls}')

        return

    if isinstance(rec, ImmortalCheck):
        obj = resolve_ref(rec.obj, ctx)
        if not _is_immortal(obj):
            raise ValidationError(f'object {type(obj).__name__} is not immortal in target process')
        return

    if isinstance(rec, ImmutableVectorcallCheck):
        obj = resolve_ref(rec.callable_ref, ctx)
        if not _rt.immutable_vectorcall(obj):
            raise ValidationError(f'immutable_vectorcall returned 0 for {type(obj).__name__}')
        return

    raise ValidationError(f'unknown validation record: {type(rec).__name__}')


def validate_all(records: ta.Sequence[ValidationRecord], ctx: ResolveContext) -> None:
    """Validate every record in order (runtime setups first); raises `ValidationError` on first failure."""

    for rec in records:
        if isinstance(rec, RuntimeSetupCheck):
            validate_record(rec, ctx)

    for rec in records:
        if not isinstance(rec, RuntimeSetupCheck):
            validate_record(rec, ctx)
