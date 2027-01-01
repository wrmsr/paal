"""
Cached HIR artifact data model and fast integrity-checked binary serialization.

Each `CachedArtifact` stores:
- Header & variant metadata (`epoch`, `code_digest`, `VariantSpec`, `qualname`)
- Relocatable machine code (`.text` bytes, `pt_offset` where `$__pt` starts, and on `arm64`, the `.text` relocation
  entries targeting `__pt`; on `amd64`, `.text` is already 100% PIC and needs zero instruction relocations)
- Per-slot `PatchSlot` table describing every 64-bit word in `$__pt`
- Runtime structure specs (`SiteWordsSpec`, `BodyCellSpec`, `DepWatchSpec`, `RecordSpec`)
- OpenJ9-style `ValidationRecord` list
- `HirEngine` metadata needed after attach (`frame_guards`, `site_leaves`, `despecialized`, `spliced_sites`, etc.)
- `pin_refs` (objects to pin in `md['pins']` for the lifetime of the attached code)

Serialization uses a compact versioned binary envelope `[MAGIC | VERSION | FLAGS | CRC32 | PAYLOAD]` with optional
zlib compression (and safe custom tagged encoding - no `pickle` execution of arbitrary callables!).
"""
import compression.zstd as _zstd
import hashlib
import marshal
import struct
import typing as ta
import zlib

from ...utils import dataclasses as dc
from .keys import VariantSpec
from .refs import CellContentsRef
from .refs import CodeConstRef
from .refs import CodeNameRef
from .refs import CodeSelfRef
from .refs import DictItemRef
from .refs import FuncClosureCellRef
from .refs import FuncCodeRef
from .refs import FuncDefaultsRef
from .refs import FuncKwDefaultsRef
from .refs import InstanceSlotAttrRef
from .refs import ModuleAttrRef
from .refs import ModuleDictRef
from .refs import ModuleRef
from .refs import ObjRef
from .refs import ObjTypeRef
from .refs import OwnBuiltinsDictRef
from .refs import OwnGlobalAttrRef
from .refs import OwnGlobalsDictRef
from .refs import PrimitiveRef
from .refs import QualnameRef
from .refs import SingletonRef
from .refs import TupleItemRef
from .refs import TypeAttrRef
from .validation import CellValueCheck
from .validation import ClassAttrCheck
from .validation import CTargetCheck
from .validation import DeletePlanCheck
from .validation import FieldPlanCheck
from .validation import FuncCheck
from .validation import GetSetCheck
from .validation import GlobalValueCheck
from .validation import ImmortalCheck
from .validation import ImmutableVectorcallCheck
from .validation import InlineKeysPreseed
from .validation import LruCacheCheck
from .validation import NoDictCheck
from .validation import RecordCtorCheck
from .validation import RuntimeSetupCheck
from .validation import StorePlanCheck
from .validation import TypeCheck
from .validation import UnshadowedCheck
from .validation import ValidationRecord
from .validation import ValueEqualCheck


##
# Patch table slot descriptors


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class PatchSlot:
    """Base class for one 64-bit word in a function's `.rodata` patch table (`$__pt`)."""


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class HelperSlot(PatchSlot):
    """`_rt.get_helper_addrs()[name] + addend` (includes direct-entry stubs and `LeafCallTable` entries)."""

    name: str
    addend: int = 0


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class RuntimeAddrSlot(PatchSlot):
    """Process-wide runtime static address (e.g. `deopt_sentinel`, `oom_message`, `obj_layout:*`, `small_int`)."""

    kind: str
    arg: int = 0
    tag_or: int = 0


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class ObjAddrSlot(PatchSlot):
    """`(id(resolve(ref)) + addend) | tag_or`."""

    ref: ObjRef
    addend: int = 0
    tag_or: int = 0


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class FloatBitsSlot(PatchSlot):
    """Address of `ob_fval` inside a pinned Process-2 float object constructed from exact IEEE-754 `bits`."""

    bits: int


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class CStrSlot(PatchSlot):
    """Address of a pinned NUL-terminated UTF-8 C string buffer constructed via `paal.llpy.compiler._pin_cstr`."""

    text: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class CodeStateSlot(PatchSlot):
    """`_rt.code_state_addr(resolve(code_ref))`."""

    code_ref: ObjRef


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class TypeVersionSlot(PatchSlot):
    """32-bit `_rt.type_version(resolve(cls_ref))` stored in low 32 bits of the patch slot."""

    cls_ref: ObjRef


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class KeysVersionSlot(PatchSlot):
    """32-bit `dk_version` of `cls_ref`'s shared keys (verified unshadowed for `attr`)."""

    cls_ref: ObjRef
    attr: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class FuncVersionSlot(PatchSlot):
    """32-bit `PyFunctionObject.func_version` of `func_ref`."""

    func_ref: ObjRef


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class CTargetSlot(PatchSlot):
    """Extracted C function field (`'meth'`, `'self'`, or `'cls'`) of `callable_ref`."""

    callable_ref: ObjRef
    is_method: bool
    field: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class GetSetSlot(PatchSlot):
    """Extracted C getset descriptor field (`'getter'` or `'closure'`) of `(cls_ref, attr)`."""

    cls_ref: ObjRef
    attr: str
    field: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class ImmutableVectorcallSlot(PatchSlot):
    """`_rt.immutable_vectorcall(resolve(callable_ref))`."""

    callable_ref: ObjRef


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class SiteWordsSlot(PatchSlot):
    """Address of freshly allocated `SiteWords` allocation `alloc_index` + `addend`."""

    alloc_index: int
    addend: int = 0


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class SubtypeTableSlot(PatchSlot):
    """Address of freshly populated `SubtypeTableSpec` table `table_index`."""

    table_index: int


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class BodyCellSlot(PatchSlot):
    """Address of freshly allocated `GlobalCacheCells` slot `cell_index` + `addend`."""

    cell_index: int
    addend: int = 0


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class DepSetSlot(PatchSlot):
    """Address of freshly allocated `DepSet` (`PaalDepBlock`) + `addend`."""

    addend: int = 0


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class RecordFieldSlot(PatchSlot):
    """
    Address/version derived from freshly replanned `RecordSpec` at `record_index`:
    `field` in `('stores', 'cell', 'tuple_cell', 'new_fn', 'new_code', 'version', 'meta_version', 'meta_ver_ptr')`.
    """

    record_index: int
    field: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class DeoptTableSlot(PatchSlot):
    """Address of the part's freshly materialized `_rt.RawWords` HIR deopt mini-VM table."""


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class RawU64Slot(PatchSlot):
    """Process-independent 64-bit immediate word stored in a `DeoptTableSpec.const_slots` entry."""

    value: int


##
# Per-artifact runtime allocation specs & reloc metadata


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class SiteWordsSpec:
    count: int
    initial: int
    values: tuple[int, ...] = ()


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class SubtypeTableSpec:
    base_ref: ObjRef
    attr: str
    kind: str
    offset: int
    member_kind: str
    method_ref: ObjRef | None
    mask: int
    extra_checks: tuple[tuple[str, str, int, str], ...] = ()


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class BodyCellSpec:
    globals_ref: ObjRef
    builtins_ref: ObjRef
    name: str
    is_guard: bool
    expected_ref: ObjRef | None = None


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class DepGlobalSpec:
    globals_ref: ObjRef
    builtins_ref: ObjRef
    name: str
    expected_ref: ObjRef


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class DepTypeSpec:
    cls_ref: ObjRef


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class DepFuncSpec:
    func_ref: ObjRef
    own: bool


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class RecordSpec:
    cls_ref: ObjRef
    kind: str
    nfields: int


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Arm64RelocSpec:
    offset: int
    kind: str
    addend: int


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class DeoptTableSpec:
    """Relocatable HIR deopt mini-VM table (`consts[]` resolved via `PatchSlot`, `sites`/`locs`/`code` verbatim)."""

    const_slots: tuple[PatchSlot, ...]
    n_sites: int
    n_locs: int
    sites_bytes: bytes = dc.field() | dc.field_options(repr_fn='short')
    locs_bytes: bytes = dc.field() | dc.field_options(repr_fn='short')
    code_bytes: bytes = dc.field() | dc.field_options(repr_fn='short')


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class HirMetadataSpec:
    """`HirEngine` metadata fields restored verbatim onto the attached code state."""

    kind: str
    tier: str
    qualname: str
    typed: int
    generic: int
    leaves: int
    sides: int
    has_loop: bool
    observed: bool
    held_back: bool
    settled: bool
    use_deps: bool
    direct_entry_eligible: bool
    frame_guards: tuple[int, ...]
    site_leaves: tuple[int, ...]
    int_binary_sites: tuple[int, ...]
    inline_attr_sites: tuple[int, ...]
    despecialized: tuple[int, ...]
    spliced_sites: tuple[int, ...]
    quiet_sites: tuple[int, ...]
    big_int_sites: tuple[int, ...]
    managed_dict_sites: tuple[int, ...]
    reprofilable_sites: tuple[tuple[int, str], ...]
    bitop_int_sites: tuple[int, ...] = ()


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class FramelessPart:
    """Relocatable secondary register-passing `fast_frameless_entry` body bundled inside a `CachedArtifact`."""

    text_bytes: bytes = dc.field() | dc.field_options(repr_fn='short')
    pt_offset: int
    patch_slots: tuple[PatchSlot, ...]
    arm64_relocs: tuple[Arm64RelocSpec, ...] = dc.field() | dc.field_options(repr_fn='short')
    site_words: tuple[SiteWordsSpec, ...]
    body_cells: tuple[BodyCellSpec, ...]
    dep_globals: tuple[DepGlobalSpec, ...]
    dep_types: tuple[DepTypeSpec, ...]
    dep_funcs: tuple[DepFuncSpec, ...]
    subtype_tables: tuple[SubtypeTableSpec, ...] = ()
    deopt_table: DeoptTableSpec | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class CachedArtifact:
    """Complete relocatable, self-validating compiled HIR artifact for one code variant."""

    epoch: str
    code_digest: bytes = dc.field() | dc.field_options(repr_fn='short')
    variant: VariantSpec
    text_bytes: bytes = dc.field() | dc.field_options(repr_fn='short')
    pt_offset: int
    patch_slots: tuple[PatchSlot, ...]
    arm64_relocs: tuple[Arm64RelocSpec, ...] = dc.field() | dc.field_options(repr_fn='short')
    validations: tuple[ValidationRecord, ...]
    site_words: tuple[SiteWordsSpec, ...]
    body_cells: tuple[BodyCellSpec, ...]
    dep_globals: tuple[DepGlobalSpec, ...]
    dep_types: tuple[DepTypeSpec, ...]
    dep_funcs: tuple[DepFuncSpec, ...]
    records: tuple[RecordSpec, ...]
    pin_refs: tuple[ObjRef, ...]
    hir_meta: HirMetadataSpec
    watch_dicts_refs: tuple[ObjRef, ObjRef] | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    frameless: FramelessPart | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    subtype_tables: tuple[SubtypeTableSpec, ...] = ()
    unboxed: FramelessPart | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    unboxed_sig: int = 0
    deopt_table: DeoptTableSpec | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')


##
# Safe, self-contained binary codec (no pickle!)


_MAGIC = b'PAALCC01'
_FLAG_ZLIB = 1 << 0
_FLAG_ZSTD = 1 << 1


class ArtifactFormatError(Exception):
    """Corrupt, truncated, or incompatible cached artifact bytes."""


# Closed registry of serializable dataclasses (tag -> cls).
_DC_CLASSES: tuple[type, ...] = (
    # Variant & top-level specs
    VariantSpec,
    SiteWordsSpec,
    SubtypeTableSpec,
    BodyCellSpec,
    DepGlobalSpec,
    DepTypeSpec,
    DepFuncSpec,
    RecordSpec,
    Arm64RelocSpec,
    DeoptTableSpec,
    HirMetadataSpec,
    FramelessPart,
    CachedArtifact,
    # ObjRef subclasses
    CodeSelfRef,
    CodeConstRef,
    CodeNameRef,
    SingletonRef,
    OwnGlobalsDictRef,
    OwnBuiltinsDictRef,
    OwnGlobalAttrRef,
    ModuleRef,
    ModuleDictRef,
    ModuleAttrRef,
    QualnameRef,
    TypeAttrRef,
    ObjTypeRef,
    FuncCodeRef,
    FuncDefaultsRef,
    FuncKwDefaultsRef,
    FuncClosureCellRef,
    CellContentsRef,
    TupleItemRef,
    DictItemRef,
    InstanceSlotAttrRef,
    PrimitiveRef,
    # PatchSlot subclasses
    HelperSlot,
    RuntimeAddrSlot,
    ObjAddrSlot,
    FloatBitsSlot,
    CStrSlot,
    CodeStateSlot,
    TypeVersionSlot,
    KeysVersionSlot,
    FuncVersionSlot,
    CTargetSlot,
    GetSetSlot,
    ImmutableVectorcallSlot,
    SiteWordsSlot,
    SubtypeTableSlot,
    BodyCellSlot,
    DepSetSlot,
    RecordFieldSlot,
    DeoptTableSlot,
    RawU64Slot,
    # ValidationRecord subclasses
    RuntimeSetupCheck,
    TypeCheck,
    FieldPlanCheck,
    StorePlanCheck,
    DeletePlanCheck,
    UnshadowedCheck,
    NoDictCheck,
    GetSetCheck,
    FuncCheck,
    GlobalValueCheck,
    CellValueCheck,
    CTargetCheck,
    LruCacheCheck,
    RecordCtorCheck,
    ImmortalCheck,
    ImmutableVectorcallCheck,
    InlineKeysPreseed,
    ValueEqualCheck,
    ClassAttrCheck,
)

_DC_TO_TAG: ta.Mapping[type, int] = frozendict({cls: i for i, cls in enumerate(_DC_CLASSES)})
_DC_FIELDS: tuple[tuple[str, ...], ...] = tuple(
    tuple(f.name for f in dc.fields(cls)) for cls in _DC_CLASSES
)
_DC_ARITIES: tuple[int, ...] = tuple(len(fs) for fs in _DC_FIELDS)
_N_DC = len(_DC_CLASSES)
_PRIMITIVE_TYPES = frozenset({
    type(None),
    bool,
    int,
    str,
    bytes,
})


def _to_tree(obj: object) -> ta.Any:
    tp = type(obj)
    if type(tp) is type and tp in _PRIMITIVE_TYPES:
        return obj
    if tp is tuple:
        return (0, *(_to_tree(x) for x in ta.cast('tuple[object, ...]', obj)))
    tag = _DC_TO_TAG.get(tp)
    if tag is not None:
        return (tag + 1, *(_to_tree(getattr(obj, fn)) for fn in _DC_FIELDS[tag]))
    raise ArtifactFormatError(f'unserializable type: {tp}')


_MAX_TREE_DEPTH = 64


def _from_tree(node: object, _depth: int = 0) -> ta.Any:
    if _depth > _MAX_TREE_DEPTH:
        raise ArtifactFormatError('maximum tree nesting depth exceeded')
    if type(node) is not tuple:
        if type(type(node)) is type and type(node) in _PRIMITIVE_TYPES:
            return node
        raise ArtifactFormatError(f'unexpected serialized type: {type(node)}')

    if not node or type(node[0]) is not int:
        raise ArtifactFormatError('corrupt tuple tag')
    tag = node[0]
    if tag:
        idx = tag - 1
        if not (0 <= idx < _N_DC):
            raise ArtifactFormatError(f'bad dataclass tag {idx}')
        if len(node) - 1 != _DC_ARITIES[idx]:
            raise ArtifactFormatError(f'bad arity for {_DC_CLASSES[idx].__name__}')

    # Most records are leaves. Keep the validated tuple for these and recurse only for nested fields.
    fields = node[1:]
    next_depth = _depth + 1
    for x in fields:
        if type(type(x)) is not type or type(x) not in _PRIMITIVE_TYPES:
            decoded = [
                v if (type(type(v)) is type and type(v) in _PRIMITIVE_TYPES) else _from_tree(v, next_depth)
                for v in fields
            ]
            return _DC_CLASSES[idx](*decoded) if tag else tuple(decoded)
    return _DC_CLASSES[idx](*fields) if tag else fields


def _pack_blob(ver: int, obj: object, *, compress: bool) -> bytes:
    payload = marshal.dumps(_to_tree(obj), 4)
    flags = 0
    if compress and len(payload) > 256:
        z = _zstd.compress(payload, level=3)
        if len(z) < len(payload):
            payload = z
            flags |= _FLAG_ZSTD

    crc = zlib.crc32(payload) & 0xFFFF_FFFF
    return _MAGIC + struct.pack('<BBI', ver, flags, crc) + payload


def _unpack_blob(data: bytes, expected_ver: int) -> ta.Any:
    if len(data) < 14 or data[:8] != _MAGIC:
        raise ArtifactFormatError('bad magic')
    ver, flags, crc = struct.unpack_from('<BBI', data, 8)
    if ver != expected_ver:
        raise ArtifactFormatError(f'unsupported binary version {ver}')
    payload = data[14:]
    if (zlib.crc32(payload) & 0xFFFF_FFFF) != crc:
        raise ArtifactFormatError('CRC32 mismatch')

    if flags & _FLAG_ZSTD:
        try:
            payload = _zstd.decompress(payload)
        except Exception as e:  # noqa: BLE001
            raise ArtifactFormatError(f'zstd error: {e}') from e
    elif flags & _FLAG_ZLIB:
        try:
            payload = zlib.decompress(payload)
        except zlib.error as e:
            raise ArtifactFormatError(f'zlib error: {e}') from e

    try:
        # Local CRC32-verified primitive-tree blob; `_from_tree` strictly enforces closed primitive & dataclass types.
        tree = marshal.loads(payload)  # noqa: S302
    except Exception as e:  # noqa: BLE001
        raise ArtifactFormatError(f'marshal error: {e}') from e

    return _from_tree(tree)


def variant_subkey(artifact: CachedArtifact) -> bytes:
    """16-byte deterministic subkey distinguishing distinct compile variants of the same `code_digest`."""

    raw = marshal.dumps(_to_tree((artifact.variant, artifact.watch_dicts_refs)), 4)
    return hashlib.sha256(raw).digest()[:16]


def encode_artifact(artifact: CachedArtifact, *, compress: bool = True) -> bytes:
    """Serialize `artifact` into a CRC32-checked binary blob."""

    return _pack_blob(1, artifact, compress=compress)


def _check_artifact_shape(obj: object) -> CachedArtifact:
    if (
            not isinstance(obj, CachedArtifact) or
            type(obj.epoch) is not str or
            type(obj.code_digest) is not bytes or
            not isinstance(obj.variant, VariantSpec) or
            type(obj.variant.cpu_caps) is not int or
            type(obj.text_bytes) is not bytes or
            type(obj.pt_offset) is not int or
            obj.pt_offset < 0 or
            type(obj.patch_slots) is not tuple or
            type(obj.validations) is not tuple
    ):
        raise ArtifactFormatError(f'malformed CachedArtifact: {type(obj).__name__}')
    return obj


def decode_artifact(data: bytes) -> CachedArtifact:
    """Verify magic/CRC32 and deserialize a `CachedArtifact`."""

    return _check_artifact_shape(_unpack_blob(data, 1))


def encode_variants(variants: ta.Sequence[CachedArtifact], *, compress: bool = True) -> bytes:
    """Serialize a tuple of variant artifacts for one `CodeKey`."""

    return _pack_blob(2, tuple(variants), compress=compress)


def decode_variants(data: bytes) -> tuple[CachedArtifact, ...]:
    """Verify magic/CRC32 and deserialize variant artifacts for one `CodeKey`."""

    obj = _unpack_blob(data, 2)
    if type(obj) is not tuple:
        raise ArtifactFormatError('expected tuple of CachedArtifact')
    return tuple(_check_artifact_shape(x) for x in obj)
