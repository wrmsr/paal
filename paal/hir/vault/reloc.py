"""
Relocatable HIR lowering, `$__pt` MIR rewriting, fail-closed constant auditing, and QBE/ASM emission.

Architecture:
1. Analyze the HIR `Graph` before lowering:
   - Seed `RefSymbolizer` with every HIR provenance clue (watch dicts, globals, functions, classes, callees, cells,
     record constructors, descriptors).
   - Emit OpenJ9-style `ValidationRecord`s for every layout, type, function, global, CTarget, and RecordCtor invariant.
   - Build a complete Process-1 address -> `PatchSlot` map for all runtime helpers, direct-entry stubs, `LeafCallTable`
     entries, layout addresses, singletons, pinned objects (raw, `| 1` stackref, and `+ field_offset`), code states,
     `CTarget`s, `LoadGetSet`s, `RecordCtor` buffers, and `immutable_vectorcall`s.
   - Fail closed on any unmodeled HIR `Op` carrying non-primitive fields or large integers.
2. Run `RelocatingLowerer(Lowerer)`:
   - Wraps the unmodified `paal.hir.lowering.Lowerer` without duplicating any lowering rules!
   - Intercepts `site_words(...)` allocations, `IntToFloat(ConstInt)` newly pinned floats, `body_cells`, `deps`, and
     per-op MIR instruction ranges so 32-bit dynamic versions (`tp_version_tag`, `dk_version`, `func_version`) are
     tagged with `RelocConst(value, slot)` with 100% provenance certainty.
3. Run unmodified `legalize(ir, helpers, inline_refcounts=INLINE_REFCOUNTS)`:
   - `RelocConst` is a subclass of `MirConst`, preserving 100% of `Tag` propagation and `immortal_const` elision.
4. Rewrite post-`legalize` MIR to load every relocated address/version from `.rodata` symbol `$__pt`:
   - 64-bit slots load via `loadl ($__pt + 8*i)`; 32-bit version slots load via `loaduw ($__pt + 8*i)`.
   - Per-block CSE avoids redundant reloads within a basic block; cold blocks load inline so hot paths stay lean.
   - `Phi` incoming relocated constants are materialized at predecessor block ends.
5. Run the **Fail-Closed MIR Constant Auditor**:
   - Inspects every surviving `MirConst` in the final MIR.
   - Rejects caching if ANY constant (or `v & ~7`) falls inside any mapped virtual memory range of `/proc/self/maps`,
     or is an unaccounted large integer (`abs(v) > 0x10000`) not proven process-independent!
6. Emit QBE IL records with `DataBegin('__pt', align=8, section='".rodata"')` and assemble with `AsmOut`:
   - `amd64`: link at `base=0` -> `.text` is 100% PIC (RIP-relative to adjacent `.rodata` `$__pt`), zero load-time
     `.text` patching needed!
   - `arm64`: save raw `.text` + `Arm64RelocSpec`s targeting `'__pt'` for fast load-time `Arm64Linker` patching!
"""
import contextlib
import ctypes as ct
import functools
import struct
import sys
import types
import typing as ta

from ... import _rt
from ...asm.arches import Arch
from ...asm.bits import align_up
from ...asm.linking import Amd64Linker
from ...asm.linking import link_module
from ...asm.sections import SectionKind
from ...bytecode.decoding import UnsupportedError
from ...cpy.conventions import DEOPT_SENTINEL
from ...cpy.layout import object_layout
from ...cpy.pipeline import legalize
from ...mir.asan import asan_addrs
from ...mir.asan import instrument_asan
from ...mir.nodes import Add
from ...mir.nodes import Alloc
from ...mir.nodes import Arg
from ...mir.nodes import Bin
from ...mir.nodes import Block as MirBlock
from ...mir.nodes import Call as MirCall
from ...mir.nodes import CasB
from ...mir.nodes import Cmp
from ...mir.nodes import ColdCall
from ...mir.nodes import ColdExit
from ...mir.nodes import Comment
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Conv
from ...mir.nodes import Copy
from ...mir.nodes import Function as MirFunction
from ...mir.nodes import Inst
from ...mir.nodes import Jmp
from ...mir.nodes import Jnz
from ...mir.nodes import Load
from ...mir.nodes import Macro
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Ret
from ...mir.nodes import Store
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...mir.render import block_name
from ...mir.render import comment_text
from ...mir.render import layout as mir_layout
from ...opinfo.intrinsics import LeafCallTable
from ...opinfo.intrinsics import Oparg
from ...opinfo.intrinsics import OpargHi
from ...opinfo.intrinsics import OpargLo
from ...qbe import driver as _qbe_driver
from ...qbe import il as _qbe_il
from ...qbe import util as _qbe_util
from ...qbe.asmemit import AsmOut
from ...qbe.bits import wrap64
from ...qbe.check import QbeDieError
from ...qbe.ops import O
from ...qbe.types import StackMapLoc
from ...symbols import SymbolTable
from ...targets import Target
from ...targets import get_native_target
from ...utils import check
from ...utils import dataclasses as dc
from ..ir.graphs import Block as HirBlock
from ..ir.graphs import Branch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Leave
from ..ir.ops import AbcToken
from ..ir.ops import AllocInstance
from ..ir.ops import ArrayCacheLoad
from ..ir.ops import ArrayDoubleItem
from ..ir.ops import ArrayIntItem
from ..ir.ops import Call
from ..ir.ops import CallBound
from ..ir.ops import CallBuiltin
from ..ir.ops import CallC
from ..ir.ops import CallGetter
from ..ir.ops import CallKnown
from ..ir.ops import CallLruCache
from ..ir.ops import CallMapCtor
from ..ir.ops import CallRecord
from ..ir.ops import Const
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import DeleteField
from ..ir.ops import Generic
from ..ir.ops import GuardCell
from ..ir.ops import GuardCFunction
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardFieldIs
from ..ir.ops import GuardFunction
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardIs
from ..ir.ops import GuardNoDict
from ..ir.ops import GuardNoFrameObject
from ..ir.ops import GuardType
from ..ir.ops import GuardUnshadowed
from ..ir.ops import GuardVersionSet
from ..ir.ops import IntBinary
from ..ir.ops import IntCompareObj
from ..ir.ops import IntToFloat
from ..ir.ops import IntUnary
from ..ir.ops import IsInstance
from ..ir.ops import IsInstanceKnown
from ..ir.ops import IsSame
from ..ir.ops import IsTypeVersion
from ..ir.ops import Leaf
from ..ir.ops import LoadField
from ..ir.ops import LoadGetSet
from ..ir.ops import LoadMember
from ..ir.ops import LoadTupleItem
from ..ir.ops import MakeBoundMethod
from ..ir.ops import MakeGen1
from ..ir.ops import Op
from ..ir.ops import ReadGlobal
from ..ir.ops import Release
from ..ir.ops import StoreArrayDouble
from ..ir.ops import StoreArrayInt
from ..ir.ops import StoreField
from ..ir.ops import StoreMember
from ..ir.ops import UnboxInt
from ..ir.ops import UnboxIntIndex
from ..ir.ops import VirtualRecord
from ..ir.values import Phi as HirPhi
from ..lifting.plans import plan_delete
from ..lifting.plans import plan_delete_via_object
from ..lifting.plans import plan_method_behind_dict
from ..lifting.tracking import IMMUTABLE_TYPES
from ..lowering import mirlowering as _mirlowering
from ..lowering import resuming as _resuming
from ..lowering.deoptvm import DEOPT_TABLE_PLACEHOLDER
from ..lowering.deoptvm import DeoptTableBuilder
from ..lowering.entries import CALL_BOUND
from ..lowering.entries import CALL_FOUND
from ..lowering.entries import CALL_KNOWN
from ..lowering.entries import CALL_VEC
from ..lowering.entries import FOR_ITER_STUB
from ..lowering.entries import SEND_STUB
from ..lowering.entries import has_direct_entry
from ..lowering.entries import layout as entry_layout
from ..lowering.entries import stubs as entry_stubs
from ..lowering.frameless import FRAMELESS_MAX_MACHINE_BYTES
from ..lowering.frameless import UNBOXED_INT_DEOPT
from ..lowering.frameless import UNBOXED_INT_OK_MIN
from ..lowering.frameless import UNBOXED_INT_RESUME
from ..lowering.frameless import UNBOXED_MAX_MACHINE_BYTES
from ..lowering.frameless import can_frameless
from ..lowering.frameless import can_frameless_coro
from ..lowering.frameless import compute_unboxed_sig
from ..lowering.mirlowering import Lowerer
from ..profiling.kinds.operand_types import OperandTypes
from ..profiling.kinds.receivers import Receivers
from ..profiling.probes import the
from ..runtime.compiling import Inputs
from ..runtime.compiling import build_graph
from ..runtime.compiling import inline_refcounts_for
from ..runtime.compiling import sym_name
from .artifact import Arm64RelocSpec
from .artifact import BodyCellSlot
from .artifact import BodyCellSpec
from .artifact import CachedArtifact
from .artifact import CodeStateSlot
from .artifact import CStrSlot
from .artifact import CTargetSlot
from .artifact import DeoptTableSlot
from .artifact import DeoptTableSpec
from .artifact import DepFuncSpec
from .artifact import DepGlobalSpec
from .artifact import DepSetSlot
from .artifact import DepTypeSpec
from .artifact import FloatBitsSlot
from .artifact import FramelessPart
from .artifact import FuncVersionSlot
from .artifact import GetSetSlot
from .artifact import HelperSlot
from .artifact import HirMetadataSpec
from .artifact import ImmutableVectorcallSlot
from .artifact import KeysVersionSlot
from .artifact import ObjAddrSlot
from .artifact import PatchSlot
from .artifact import RawU64Slot
from .artifact import RecordFieldSlot
from .artifact import RecordSpec
from .artifact import RuntimeAddrSlot
from .artifact import SiteWordsSlot
from .artifact import SiteWordsSpec
from .artifact import SubtypeTableSlot
from .artifact import SubtypeTableSpec
from .artifact import TypeVersionSlot
from .epoch import current_epoch
from .keys import VariantSpec
from .keys import code_digest
from .refs import _CELL_TYPE
from .refs import CellContentsRef
from .refs import CodeConstRef
from .refs import CodeNameRef
from .refs import CodeSelfRef
from .refs import DictItemRef
from .refs import ModuleAttrRef
from .refs import ObjRef
from .refs import ObjTypeRef
from .refs import OwnGlobalAttrRef
from .refs import PrimitiveRef
from .refs import QualnameRef
from .refs import RefSymbolizer
from .refs import SingletonRef
from .refs import SymbolizeError
from .refs import TupleItemRef
from .refs import TypeAttrRef
from .validation import CellValueCheck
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
from .validation import extract_c_target
from .validation import get_unshadowed_keys_version


##


_OBJ = object_layout()
_TYPE = _rt.get_type_layout()
_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)

_CONST_VALUE_TYPES: frozenset[type] = frozenset({
    type(None),
    bool,
    int,
    float,
    str,
    bytes,
    tuple,
    frozenset,
    frozendict,
})

_PURE_KEY_SORT_RANK: dict[type, int] = {
    type(None): 0,
    bool: 1,
    int: 2,
    float: 3,
    str: 4,
    bytes: 5,
}

_IMMUTABLE_SELF_VALID_REFS: tuple[type[ObjRef], ...] = (
    SingletonRef,
    PrimitiveRef,
    CodeConstRef,
    CodeNameRef,
    CodeSelfRef,
)

_DYNAMIC_SLOT_REFS: tuple[type[ObjRef], ...] = (
    ModuleAttrRef,
    OwnGlobalAttrRef,
    DictItemRef,
    CellContentsRef,
    TupleItemRef,
)


def _pure_sort_key(obj: object) -> tuple[int, ta.Any] | None:
    tp = type(obj)
    rank = _PURE_KEY_SORT_RANK.get(tp)
    if rank is None:
        return None
    if tp is type(None):
        return (rank, 0)
    if tp is bool:
        return (rank, int(ta.cast(bool, obj)))
    if tp is float:
        return (rank, struct.pack('<d', ta.cast(float, obj)))
    return (rank, obj)


def _encode_const_value(obj: object, sym: RefSymbolizer, *, depth: int = 0) -> ObjRef | None:  # noqa: C901, PLR0911
    """Encode an immutable value constant into a process-independent `ObjRef` for `ValueEqualCheck`."""

    if depth > 4:
        return None
    tp = type(obj)
    if tp is type(None):
        return SingletonRef('None')
    if tp is bool:
        return SingletonRef('True' if obj else 'False')
    if tp is int:
        return PrimitiveRef('int', ta.cast(int, obj))
    if tp is float:
        return PrimitiveRef('float', struct.pack('<d', ta.cast(float, obj)))
    if tp is str:
        return PrimitiveRef('str', ta.cast(str, obj))
    if tp is bytes:
        return PrimitiveRef('bytes', ta.cast(bytes, obj))

    if tp is tuple:
        tup = ta.cast('tuple[object, ...]', obj)
        if len(tup) > 64:
            return None
        items: list[ObjRef] = []
        for elem in tup:
            if type(elem) in _CONST_VALUE_TYPES:
                eref = _encode_const_value(elem, sym, depth=depth + 1)
                if eref is None:
                    return None
                items.append(eref)
            else:
                try:
                    cref = sym.symbolize(elem)
                except SymbolizeError:
                    return None
                if isinstance(cref, _DYNAMIC_SLOT_REFS):
                    return None
                items.append(cref)
        return PrimitiveRef('tuple', tuple(items))

    if tp is frozenset:
        fs = ta.cast('frozenset[object]', obj)
        if len(fs) > 64:
            return None
        keyed_elems: list[tuple[tuple[int, ta.Any], ObjRef]] = []
        for elem in fs:
            skey = _pure_sort_key(elem)
            if skey is not None:
                eref = _encode_const_value(elem, sym, depth=depth + 1)
                if eref is None:
                    return None
                keyed_elems.append((skey, eref))
            else:
                try:
                    cref = sym.symbolize(elem)
                except SymbolizeError:
                    return None
                if not isinstance(cref, (SingletonRef, QualnameRef, TypeAttrRef)):
                    return None
                keyed_elems.append(((6, repr(cref)), cref))
        keyed_elems.sort(key=lambda pair: pair[0])
        return PrimitiveRef('frozenset', tuple(r for _, r in keyed_elems))

    if tp is frozendict:
        fd = ta.cast('frozendict[object, object]', obj)
        if len(fd) > 64:
            return None
        keyed_pairs: list[tuple[tuple[int, ta.Any], tuple[ObjRef, ObjRef]]] = []
        for dk, dv in fd.items():
            skey = _pure_sort_key(dk)
            if skey is None:
                return None
            kref = _encode_const_value(dk, sym, depth=depth + 1)
            if kref is None:
                return None
            if type(dv) in _CONST_VALUE_TYPES:
                vref = _encode_const_value(dv, sym, depth=depth + 1)
                if vref is None:
                    return None
            else:
                try:
                    vref = sym.symbolize(dv)
                except SymbolizeError:
                    return None
                if isinstance(vref, _DYNAMIC_SLOT_REFS):
                    return None
            keyed_pairs.append((skey, (kref, vref)))
        keyed_pairs.sort(key=lambda pair: pair[0])
        return PrimitiveRef('frozendict', tuple(p for _, p in keyed_pairs))

    return None


def _is_immortal_primitive_ref(imm_ref: ObjRef, imm_obj: object) -> bool:
    if not isinstance(imm_ref, PrimitiveRef):
        return True
    if imm_ref.kind == 'int' and -_OBJ.small_int_neg_count <= imm_ref.data < _OBJ.small_int_pos_count:
        return True
    return imm_ref.kind == 'str' and _is_immortal(imm_obj)


_LONG = _rt.get_long_layout()
_FLOAT = _rt.get_float_layout()
_LL = _rt.get_ll_layout()
_IMMUTABLETYPE = 1 << 8
_WATCHED_WORD = 3 * 8
_METHOD_FUNC = _OBJ.method_func_offset
_METHOD_SELF = _OBJ.method_self_offset

_PT_SYM = '__pt'
# Optional loop-invariant `$__pt` hoisting: hoist up to N hot loop-used `$__pt` slots into entry block (0 = disabled).
HOIST_LOOP_PT_LIMIT: int = 0


class UncacheableError(Exception):
    """Function cannot be safely persisted to the disk cache (fail closed)."""

    def __init__(self, reason: str, detail: str = '') -> None:
        super().__init__(f'{reason}: {detail}' if detail else reason)

        self.reason = reason
        self.detail = detail


##
# MIR helper nodes (confined strictly to paal/hir/vault)


@dc.dataclass(frozen=True, slots=True)
class RelocConst(MirConst):
    """
    `MirConst` carrying explicit `PatchSlot` provenance (for 32-bit version tags that might collide numerically
    with unrelated integer literals). Because it subclasses `MirConst`, `legalize()` handles it transparently.
    """

    slot: PatchSlot
    is_u32: bool = False


@dc.dataclass(frozen=True, slots=True)
class _PatchSym(MirValue):
    """Internal MIR value rendered as QBE `il.Global('__pt')`."""

    name: str = _PT_SYM


##
# Process-wide static address map & /proc/self/maps memory range auditor


def _build_runtime_addr_map(helpers: ta.Mapping[str, int]) -> dict[int, PatchSlot]:
    """Map every process-wide ASLR-shifted static/runtime address to its symbolic `PatchSlot`."""

    m: dict[int, PatchSlot] = {}
    for name, addr in helpers.items():
        if addr:
            m[addr] = HelperSlot(name)

    m[DEOPT_SENTINEL] = RuntimeAddrSlot('deopt_sentinel')
    m[ct.addressof(_mirlowering._OOM_MESSAGE)] = RuntimeAddrSlot('oom_message')  # noqa: SLF001
    for fl_name in ('_ZERO_FLOAT', '_ONE_FLOAT'):
        fobj = getattr(_mirlowering, fl_name, None)
        if type(fobj) is float:
            bits = int.from_bytes(struct.pack('<d', fobj), 'little')
            m.setdefault(id(fobj) + _FLOAT['fval_offset'], FloatBitsSlot(bits))

    abc_addr = _rt.abc_counter_addr()
    if abc_addr:
        m[abc_addr] = RuntimeAddrSlot('abc_counter')

    from ...llpy.lib.typechecks import INST_NO_ADDR  # noqa: PLC0415
    from ...llpy.lib.typechecks import INST_YES_ADDR  # noqa: PLC0415
    from ...llpy.lib.typechecks import PLAIN_CLASS_CACHE_ADDR  # noqa: PLC0415

    m[PLAIN_CLASS_CACHE_ADDR] = RuntimeAddrSlot('mod_const:paal.llpy.lib.typechecks:PLAIN_CLASS_CACHE_ADDR')
    m[INST_YES_ADDR] = RuntimeAddrSlot('mod_const:paal.llpy.lib.typechecks:INST_YES_ADDR')
    m[INST_NO_ADDR] = RuntimeAddrSlot('mod_const:paal.llpy.lib.typechecks:INST_NO_ADDR')

    # object_layout() addresses (dataclass)
    obj_lay = object_layout()
    for f in dc.fields(obj_lay):
        fname = f.name
        if fname.endswith('_addr') or fname == 'stackref_none':
            val = getattr(obj_lay, fname)
            if isinstance(val, int) and val:
                m.setdefault(val, RuntimeAddrSlot(f'obj_layout:{fname}'))
                if fname.endswith('_addr'):
                    m.setdefault(
                        val | _OBJ.stackref_tag_refcnt,
                        RuntimeAddrSlot(f'obj_layout:{fname}', tag_or=_OBJ.stackref_tag_refcnt),
                    )

    # entry_layout() addresses
    ent_lay = entry_layout()
    for fname in ent_lay._fields:
        if fname.endswith('_addr') or fname == 'stackref_none':
            val = getattr(ent_lay, fname)
            if isinstance(val, int) and val:
                m.setdefault(val, RuntimeAddrSlot(f'entry_layout:{fname}'))

    # long / float / ll layout addresses
    for tag, d in (('long_layout', _LONG), ('float_layout', _FLOAT), ('ll_layout', _LL)):
        for k, v in d.items():
            if k.endswith('_addr') and isinstance(v, int) and v:
                m.setdefault(v, RuntimeAddrSlot(f'{tag}:{k}'))
                m.setdefault(
                    v | _OBJ.stackref_tag_refcnt,
                    RuntimeAddrSlot(f'{tag}:{k}', tag_or=_OBJ.stackref_tag_refcnt),
                )

    # Pinned floats and C strings created by `@mir_inline` helpers in `paal.llpy.compiler` (if loaded)
    ll_comp = sys.modules.get('paal.llpy.compiler')
    if ll_comp is not None:
        for cname, caddr in list(getattr(ll_comp, '_RESOLVED_C_SYMS', {}).items()):
            m.setdefault(caddr, HelperSlot(cname))
        for bits, fobj in list(getattr(ll_comp, '_PINNED_FLOATS', {}).items()):
            m.setdefault(id(fobj) + _FLOAT['fval_offset'], FloatBitsSlot(bits))
        for text, cbuf in list(getattr(ll_comp, '_PINNED_CSTRS', {}).items()):
            cstr_addr = id(cbuf) + _LL['bytes_sval_offset'] if isinstance(cbuf, bytes) else ct.addressof(cbuf)
            m.setdefault(cstr_addr, CStrSlot(text))

    # Static small ints [-neg_count, pos_count) (both raw PyObject* and tagged stackref)
    for ki in range(-_OBJ.small_int_neg_count, _OBJ.small_int_pos_count):
        a = _OBJ.small_int_addr(ki)
        m.setdefault(a, RuntimeAddrSlot('small_int', arg=ki, tag_or=0))
        m.setdefault(
            a | _OBJ.stackref_tag_refcnt,
            RuntimeAddrSlot('small_int', arg=ki, tag_or=_OBJ.stackref_tag_refcnt),
        )

    # Booleans & None (raw + tagged stackref)
    for bkind, bobj in (('bool_false', False), ('bool_true', True), ('none', None)):
        a = id(bobj)
        m.setdefault(a, RuntimeAddrSlot(bkind, tag_or=0))
        m.setdefault(
            a | _OBJ.stackref_tag_refcnt,
            RuntimeAddrSlot(bkind, tag_or=_OBJ.stackref_tag_refcnt),
        )

    # ASan MIR instrumentation runtime hooks (only present on ASan builds).
    asan_map = asan_addrs()
    if asan_map is not None:
        for aname, aaddr in asan_map.items():
            m.setdefault(aaddr, RuntimeAddrSlot(f'asan:{aname}'))

    return m


def _asan_shadow_offset() -> int | None:
    if not _rt.get_build_info()['asan']:
        return None
    fn = getattr(ct.CDLL(None), '__asan_get_shadow_mapping', None)
    if fn is None:
        return None
    fn.argtypes = [ct.POINTER(ct.c_size_t), ct.POINTER(ct.c_size_t)]
    scale = ct.c_size_t()
    offset = ct.c_size_t()
    fn(ct.byref(scale), ct.byref(offset))
    return int(offset.value)


_ASAN_SHADOW_OFFSET = _asan_shadow_offset()


def _read_proc_maps() -> tuple[tuple[int, int], ...]:
    """Read live virtual memory ranges from `/proc/self/maps` for fail-closed pointer-leak auditing."""

    ranges: list[tuple[int, int]] = []
    shadow_off = _ASAN_SHADOW_OFFSET
    try:
        with open('/proc/self/maps', encoding='ascii') as f:
            for line in f:
                parts = line.split(None, 5)
                if len(parts) < 2 or parts[1].startswith('---'):
                    continue
                lo_s, hi_s = parts[0].split('-')
                lo = int(lo_s, 16)
                hi = int(hi_s, 16)
                # Exclude ASan shadow mappings (low shadow containing `shadow_off` and multi-TB anonymous high shadow)
                # so process-independent bitmasks (`1 << 31`, `1 << 40`, etc.) are not misclassified as leaked pointers.
                if (
                    shadow_off is not None and
                    len(parts) < 6 and
                    ((lo <= shadow_off < hi) or (hi - lo) >= (1 << 36))
                ):
                    continue
                ranges.append((lo, hi))
    except OSError:
        return ()

    return tuple(ranges)


def _in_mapped_memory(val: int, ranges: tuple[tuple[int, int], ...]) -> bool:
    if val < 0x10000:
        return False
    # Check both raw pointer and stackref-untagged pointer (val & ~7).
    raw = val & ~7
    return any(lo <= val < hi or lo <= raw < hi for lo, hi in ranges)


def _known_process_independent_imms() -> frozenset[int]:
    """Exact set of large (> 65536) process-independent bitmasks / flags / struct offsets emitted by lowering."""

    limit = _LONG.get('compact_value_limit', 1 << 30)
    vals: set[int] = {
        0x110000,
        0x10FFFF,
        0x00FF_00FF,           # 32/64-bit byte-swap mask (paal/hir/lowering/builtins.py)
        0x7F80_0000,           # IEEE-754 float32 infinity exponent mask (StructPack f32 overflow check)
        0x7FFF_FFFF_FFFF_FFFF,
        0x7FEF_FFFF_FFFF_FFFF,
        0x7FF0_0000_0000_0000,
        0x43A0_0000_0000_0000,  # 2.0**59 IEEE-754 double bit bound for FloatToInt (dtosi)
        0x5555_5555_5555_5555,
        0x3333_3333_3333_3333,
        0x0F0F_0F0F_0F0F_0F0F,
        0x0101_0101_0101_0101,
        0x9E37_79B9_7F4A_7C15,  # golden-ratio 64-bit hash multiplier (paal/llpy/{mappings,typechecks}.py)
        11400714785074694791,  # _PyTuple_HASH_XXPRIME_1 (paal/llpy/lib/mappings.py)
        14029467366897019727,  # _PyTuple_HASH_XXPRIME_2
        2870177450012600261,   # _PyTuple_HASH_XXPRIME_5
        2 ^ (2870177450012600261 ^ 3527539),  # 2-tuple length mix
        1546275796,            # tuplehash -1 replacement
        0xFFFF_FFFF,
        0xFFFF_FFFF_FFFF_FFFF,
        1 << 29,
        -(1 << 29),
        1 << 30,
        -(1 << 30),
        1 << 31,
        (1 << 31) - 1,
        (1 << 31) - 2,
        1 << 32,
        1 << 40,
        1 << 53,
        (1 << 54) + 1,
        1 << 59,
        -(1 << 59),
        (1 << 59) - 1,
        1 << 60,
        (1 << 60) - 1,
        1 << 63,
        *(1 << 63 | k for k in range(1, 16)),
        -(1 << 63),
        UNBOXED_INT_DEOPT,
        UNBOXED_INT_RESUME,
        UNBOXED_INT_OK_MIN,
        limit,
        limit - 1,
        2 * limit - 1,
        2 * limit - 2,
        -limit,
        _OBJ.eval_events_mask,
        ~_OBJ.eval_events_mask,
        _OBJ.immortal_refcnt_local,
        _OBJ.immortal_refcnt_local - 2,
        _OBJ.stackref_null,
        _OBJ.stackref_obj_mask,
        _LONG.get('both_compact_limit', 0),
        _LONG.get('sign_mask', 0),
        (raw_ent := _rt.get_entry_layout())['interp_monitors_offset'] + 8,
        _OBJ.monitoring_local_tools_offset + 8,
    }

    # Include all non-address structural offsets/flags/masks from layout tables (e.g. interp_monitors_offset 0x37ea8,
    # type_subclass_flag 0x80000000, etc.).
    for f in dc.fields(_OBJ):
        if not (f.name.endswith('_addr') or f.name in ('stackref_none', 'deopt_sentinel')):
            v = getattr(_OBJ, f.name)
            if isinstance(v, int):
                vals.add(v)
                vals.add(~v)

    for fname, v in raw_ent.items():
        if not (fname.endswith('_addr') or fname in ('stackref_none', 'deopt_sentinel', 'code_extra_index')):
            if isinstance(v, int):
                vals.add(v)
                vals.add(~v)

    for d in (_TYPE, _LONG, _FLOAT, _LL):
        for k, v in d.items():
            if not k.endswith('_addr') and isinstance(v, int):
                vals.add(v)
                vals.add(~v)

    # Virtual-form & resuming sentinel tags from `paal.hir.lowering.resuming` (pure bit constants, not addresses).
    for rname in (
            '_DISCARD_RESULT',
            '_PUSH_NULL',
            '_VIRT_EMPTY_DICT',
            '_VIRT_TUPLE1',
            '_VIRT_TUPLE2',
            '_VIRT_RECORD',
    ):
        rv = getattr(_resuming, rname, None)
        if isinstance(rv, int):
            vals.add(rv)

    # Add signed-32, unsigned-32, and unsigned-64 wrapped equivalents so QBE wrap64 & paal.llpy u64 forms pass cleanly.
    extra: set[int] = set()
    for v in vals:
        extra.add(wrap64(v))
        if v < 0:
            extra.add(v & 0xFFFF_FFFF_FFFF_FFFF)
        u32 = v & 0xFFFF_FFFF
        extra.add(u32)
        if u32 & 0x8000_0000:
            extra.add(u32 - (1 << 32))

    return frozenset(vals | extra)


_KNOWN_SAFE_IMMS = _known_process_independent_imms()


##
# Pre-lowering Graph Analysis


@dc.dataclass(slots=True)
class _Analysis:
    sym: RefSymbolizer
    addr_map: dict[int, PatchSlot]
    validations: list[ValidationRecord]
    records: list[RecordSpec]
    record_by_op: dict[int, int]  # id(CallRecord) -> record_index
    op_version_slots: dict[int, dict[int, PatchSlot]]  # id(Op) -> {version_int: PatchSlot}
    op_extra_imms: set[int]  # user-code ConstInt / IntBinary large immediates proven safe
    pin_refs: list[ObjRef]
    watch_dicts_refs: tuple[ObjRef, ObjRef] | None
    obj_by_id: dict[int, object]


def _state_code_and_instr(code: types.CodeType, op: Op) -> tuple[types.CodeType, ta.Any] | None:
    """Return `(active_code, active_instr)` matching `op`'s innermost spliced `CalleeFrame` (or outer `code`)."""

    if op.state is None:
        return None
    if op.state.callee is not None:
        return op.state.callee.func.__code__, op.state.callee.instr
    return code, op.state.instr


def _strip_dup(v: ta.Any) -> ta.Any:
    while type(v).__name__ == 'Dup' and getattr(v, 'args', None):
        v = v.args[0]
    return v


def _find_owner_cls(
        op: Op,
        owner_val: ta.Any,
        guarded_types: ta.Mapping[ta.Any, type],
        pins_types: ta.Sequence[type],
) -> type | None:
    if owner_val is not None:
        base = _strip_dup(owner_val)
        for cand in (owner_val, base):
            if id(cand) in guarded_types:
                return guarded_types[id(cand)]
            tp = getattr(cand, 'type', None)
            if tp is not None and issubclass(type(tp), type):
                return tp
            if isinstance(cand, Const):
                return type(cand.obj)

    return None


def _seed_reloc_pins_and_hints(
        order: list[HirBlock],
        graph: Graph,
        site_keep: ta.Sequence[object],
        sym: RefSymbolizer,
) -> tuple[dict[int, object], list[type]]:
    """Collect pinned objects/types from `graph.pins`, `site_keep`, and ops, and seed function/global hints."""

    pins_by_id: dict[int, object] = {}
    pins_types: list[type] = []
    for p in (*graph.pins, *site_keep):
        pins_by_id[id(p)] = p
        if issubclass(type(p), type) and p not in pins_types:
            pins_types.append(ta.cast(type, p))

    for blk in order:
        for op in blk.ops:
            if isinstance(op, Const):
                pins_by_id.setdefault(id(op.obj), op.obj)
                if issubclass(type(op.obj), type) and op.obj not in pins_types:
                    pins_types.append(op.obj)

            elif isinstance(op, (GuardType, IsTypeVersion)):
                pins_by_id.setdefault(id(op.cls), op.cls)
                if op.cls not in pins_types:
                    pins_types.append(op.cls)

            elif isinstance(op, GuardVersionSet):
                pins_by_id.setdefault(id(op.base), op.base)
                if op.base not in pins_types:
                    pins_types.append(op.base)
                if op.method_func is not None:
                    pins_by_id.setdefault(id(op.method_func), op.method_func)

            elif isinstance(op, GuardIs):
                pins_by_id.setdefault(id(op.obj), op.obj)
                if issubclass(type(op.obj), type) and op.obj not in pins_types:
                    pins_types.append(op.obj)

            elif isinstance(op, GuardCFunction) and op.func is not None:
                pins_by_id.setdefault(id(op.func), op.func)

            elif isinstance(op, ArrayCacheLoad):
                for oc in op.owner_classes:
                    if oc is not None:
                        pins_by_id.setdefault(id(oc), oc)
                        if oc not in pins_types:
                            pins_types.append(oc)

            elif (
                isinstance(op, (ArrayIntItem, StoreArrayInt, ArrayDoubleItem, StoreArrayDouble)) and
                op.owner_cls is not None
            ):
                pins_by_id.setdefault(id(op.owner_cls), op.owner_cls)
                if op.owner_cls not in pins_types:
                    pins_types.append(op.owner_cls)

    # Pass 1a: Seed functions & spliced callees FIRST so private/synthetic `fn.__globals__` dicts are already in
    # `sym._hints` before `GuardGlobal`/`ReadGlobal` look up their dicts!
    for blk in order:
        for op in blk.ops:
            if isinstance(op, GuardFunction):
                sym.hint_function(op.func)

            elif isinstance(op, GuardVersionSet) and type(op.method_func) is types.FunctionType:
                sym.hint_function(op.method_func)

            elif isinstance(op, MakeBoundMethod):
                sym.hint_function(op.func)

            elif isinstance(op, MakeGen1) and type(op.func) is types.FunctionType:
                sym.hint_function(op.func)

            elif isinstance(op, (CallKnown, CallBound)) and op.args and isinstance(op.args[0], Const):
                fn0 = op.args[0].obj
                if type(fn0) is types.FunctionType:
                    sym.hint_function(fn0)

            elif isinstance(op, CallGetter):
                gfn = pins_by_id.get(op.func_addr)
                if type(gfn) is types.FunctionType:
                    sym.hint_function(gfn)

            if op.state is not None and op.state.callee is not None:
                for cf in op.state.callee.chain():
                    if type(cf.func) is types.FunctionType:
                        sym.hint_function(cf.func)

        if isinstance(blk.term, (Leave, ForIter)) and blk.term.state.callee is not None:
            for cf in blk.term.state.callee.chain():
                if type(cf.func) is types.FunctionType:
                    sym.hint_function(cf.func)

    # Pass 1b: Seed provenance hints from globals & builtins lookups.
    for blk in order:
        for op in blk.ops:
            if isinstance(op, GuardGlobal):
                sym.hint_global_lookup(op.globals, op.builtins, op.global_name, op.obj)

            elif isinstance(op, ReadGlobal):
                sym.hint_dict(op.globals)
                sym.hint_dict(op.builtins)

    return pins_by_id, pins_types


def _analyze_graph(
        code: types.CodeType,
        graph: Graph,
        *,
        helpers: ta.Mapping[str, int],
        own_globals: dict[str, ta.Any] | None,
        own_builtins: dict[str, ta.Any] | None,
        watch_dicts: tuple[int, int] | None,
        site_keep: ta.Sequence[object] = (),
) -> _Analysis:  # noqa: C901, PLR0912, PLR0915
    sym = RefSymbolizer(code, own_globals=own_globals, own_builtins=own_builtins)
    addr_map = _build_runtime_addr_map(helpers)
    validations: list[ValidationRecord] = []
    seen_validations: set[ValidationRecord] = set()
    records: list[RecordSpec] = []
    record_by_op: dict[int, int] = {}
    op_version_slots: dict[int, dict[int, PatchSlot]] = {}
    op_extra_imms: set[int] = set()
    pin_refs: list[ObjRef] = []
    seen_pin_refs: set[ObjRef] = set()
    obj_by_id: dict[int, object] = {}
    cls_by_ref: dict[ObjRef, type] = {}

    def add_val(v: ValidationRecord) -> None:
        if v not in seen_validations:
            seen_validations.add(v)
            validations.append(v)

    def add_pin(ref: ObjRef) -> None:
        if ref not in seen_pin_refs:
            seen_pin_refs.add(ref)
            pin_refs.append(ref)

    def register_obj(obj: object, *, allow_value: bool = False, extra_offsets: ta.Sequence[int] = ()) -> ObjRef:
        try:
            ref = sym.symbolize(obj, allow_value=allow_value)
        except SymbolizeError as e:
            raise UncacheableError('unsymbolizable_object', str(e)) from e

        oid = id(obj)
        obj_by_id[oid] = obj
        if issubclass(type(obj), type):
            cls_by_ref.setdefault(ref, ta.cast(type, obj))
        addr_map.setdefault(oid, ObjAddrSlot(ref, addend=0, tag_or=0))
        addr_map.setdefault(oid | _OBJ.stackref_tag_refcnt,
                            ObjAddrSlot(ref, addend=0, tag_or=_OBJ.stackref_tag_refcnt))
        for off in extra_offsets:
            addr_map.setdefault(oid + off, ObjAddrSlot(ref, addend=off, tag_or=0))
        return ref

    order: list[HirBlock] = graph.reachable()

    pins_by_id, pins_types = _seed_reloc_pins_and_hints(order, graph, site_keep, sym)

    type_by_version: dict[int, type] = {}
    for tcls in pins_types:
        v = _rt.type_version(tcls)
        if v:
            type_by_version[v] = tcls

    # Watch dicts (prologue frame->f_globals / f_builtins check).
    watch_dicts_refs: tuple[ObjRef, ObjRef] | None = None
    if watch_dicts is not None:
        if own_globals is None or own_builtins is None or (id(own_globals), id(own_builtins)) != watch_dicts:
            raise UncacheableError('watch_dicts_mismatch', 'watch_dicts do not match compile dicts')
        gref = register_obj(own_globals)
        bref = register_obj(own_builtins)
        watch_dicts_refs = (gref, bref)

    # Pass 1b: Seed provenance for class attributes (descriptors, cached_property, properties, class constants)
    # on pinned classes AND functions found in `site_keep` / module dicts so `CallKnown` codes resolve cleanly.
    for tcls in pins_types:
        try:
            cls_ref = sym.symbolize(tcls)
        except SymbolizeError:
            continue

        td = type.__dict__['__dict__'].__get__(tcls)
        for aname, aval in td.items():
            if type(aname) is str:
                sym.add_hint(aval, TypeAttrRef(cls_ref, aname))
                if type(aval) is types.FunctionType:
                    sym.hint_function(aval)

                elif type(aval) is classmethod:
                    inner = classmethod.__dict__['__func__'].__get__(aval)
                    if type(inner) is types.FunctionType:
                        sym.hint_function(inner)

                elif type(aval) is staticmethod:
                    inner = staticmethod.__dict__['__func__'].__get__(aval)
                    if type(inner) is types.FunctionType:
                        sym.hint_function(inner)

                elif type(aval) is property or issubclass(type(aval), property):
                    fg = property.fget.__get__(aval)  # type: ignore[union-attr]
                    fs = property.fset.__get__(aval)  # type: ignore[union-attr]
                    if type(fg) is types.FunctionType:
                        sym.hint_function(fg)
                    if type(fs) is types.FunctionType:
                        sym.hint_function(fs)

                elif type(aval) is functools.cached_property or issubclass(type(aval), functools.cached_property):
                    od = object.__getattribute__(aval, '__dict__')
                    if type(od) is dict and type(od.get('func')) is types.FunctionType:
                        sym.hint_function(od['func'])

    # Also seed functions in `own_globals` (and module dicts of `site_keep` codes) for `CallKnown` callee codes!
    if own_globals is not None:
        for val in own_globals.values():
            if type(val) is types.FunctionType:
                sym.hint_function(val)

    for kept in site_keep:
        if type(kept) is types.CodeType and id(kept) not in sym._hints:  # noqa: SLF001
            # Try resolving callee code via its module's functions/classes (if loaded in sys.modules)
            for mod in list(sys.modules.values()):
                if type(mod) is not types.ModuleType or type(mod.__dict__) is not dict:
                    continue

                if getattr(mod, '__file__', None) == kept.co_filename:
                    for val in mod.__dict__.values():
                        if type(val) is types.FunctionType and val.__code__ is kept:
                            sym.hint_function(val)
                            break

                        if issubclass(type(val), type):
                            for mv in type.__dict__['__dict__'].__get__(val).values():
                                if type(mv) is types.FunctionType and mv.__code__ is kept:
                                    sym.hint_function(mv)
                                    break

                                if (
                                        type(mv) is functools.cached_property or
                                        issubclass(type(mv), functools.cached_property)
                                ):
                                    od = object.__getattribute__(mv, '__dict__')
                                    cp_fn = od.get('func') if type(od) is dict else None
                                    if type(cp_fn) is types.FunctionType and cp_fn.__code__ is kept:
                                        sym.hint_function(cp_fn)
                                        break

                    break

    # Register `code` itself (+ `code_monitoring_offset` for frameless BackEdge) and `co_names` strings so
    # `generic.py`, `resuming.py`, and `frameless.py` resolve cleanly.
    register_obj(code, extra_offsets=(_OBJ.code_monitoring_offset,))
    for nm in code.co_names:
        register_obj(nm)

    # Flow-sensitive per-block narrowed type map: respects polymorphic `IsTypeVersion` -> `Branch(then, orelse)`
    # diamonds so each branch sees ONLY its own narrowed receiver type instead of overwriting globally!
    in_types = _compute_flow_types(order, pins_by_id, type_by_version)

    # Candidate attribute names across the graph (for resolving LoadField inside pure spliced bodies where
    # op.state.instr is the outer CALL rather than the callee's LOAD_ATTR).
    graph_candidate_names: list[str] = list(code.co_names)
    seen_cand_names: set[str] = set(graph_candidate_names)
    for p in graph.pins:
        if type(p) is types.CodeType:
            for nm in p.co_names:
                if nm not in seen_cand_names:
                    seen_cand_names.add(nm)
                    graph_candidate_names.append(nm)

        elif type(p) is types.FunctionType:
            for nm in p.__code__.co_names:
                if nm not in seen_cand_names:
                    seen_cand_names.add(nm)
                    graph_candidate_names.append(nm)

    # Collect `GuardVersionSet` specs so downstream `LoadField`/`LoadMember`/`StoreMember`/`StoreField`/`GuardFieldIs`
    # know their layout is already verified across all live subclasses by `SubtypeTableSpec` (including empty abstract
    # bases such as `mir.nodes.Inst` that do not declare the slot themselves).
    vset_specs: set[tuple[type, str, str, int, str]] = set()
    vset_slot_specs: set[tuple[type, int]] = set()
    for blk in order:
        for op in blk.ops:
            if isinstance(op, GuardVersionSet):
                vset_specs.add((op.base, op.attr, op.kind, op.offset, op.member_kind))
                if op.kind == 'slot':
                    vset_slot_specs.add((op.base, op.offset))
                for ea, ek, eo, emk in op.extra_checks:
                    vset_specs.add((op.base, ea, ek, eo, emk))
                    if ek == 'slot':
                        vset_slot_specs.add((op.base, eo))

    # Pass 2: Register every op's objects, addresses, version slots, and validation records!
    for blk in order:
        guarded_types = dict(in_types.get(blk, {}))
        for op in blk.ops:
            _step_flow_type(op, guarded_types, pins_by_id, type_by_version)

            # Spliced callee frames (func + code_state_addr for resuming.py:609)
            if op.state is not None and op.state.callee is not None:
                for cf in op.state.callee.chain():
                    fref = register_obj(cf.func)
                    add_pin(fref)
                    cf_code = cf.func.__code__
                    cref = register_obj(cf_code)
                    add_pin(cref)
                    c_state = _rt.code_state_addr(cf_code)
                    if c_state:
                        addr_map.setdefault(c_state, CodeStateSlot(cref))
                    for nm in cf_code.co_names:
                        register_obj(nm)

            if isinstance(op, ConstInt):
                op_extra_imms.add(op.value)
                op_extra_imms.add(wrap64(op.value))
                op_extra_imms.add(op.value - 1)
                op_extra_imms.add(op.value + 1)
                op_extra_imms.add(-op.value)

            elif isinstance(op, Const):
                # Constants from co_consts or resolved objects (allow_value=True ONLY for pure non-identity
                # values? No: wait — Const may be compared by identity via `is`, so prefer exact ref first;
                # only int/float/str/bytes/tuple not in co_consts fall back to allow_value).
                ref = register_obj(op.obj, allow_value=True)
                add_pin(ref)

            elif isinstance(op, ConstFloat):
                fval = op.obj
                bits = int.from_bytes(struct.pack('<d', fval), 'little')
                addr = id(fval) + _FLOAT['fval_offset']
                try:
                    fref = sym.symbolize(fval)
                    addr_map.setdefault(addr, ObjAddrSlot(fref, addend=_FLOAT['fval_offset']))
                    add_pin(fref)
                except SymbolizeError:
                    addr_map.setdefault(addr, FloatBitsSlot(bits))

            elif isinstance(op, GuardIs):
                ref = register_obj(op.obj)
                add_pin(ref)

            elif isinstance(op, GuardCFunction):
                if op.func is None:
                    raise UncacheableError('guard_cfunction_none')
                fref = register_obj(op.func)
                add_pin(fref)
                ml = ct.c_void_p.from_address(id(op.func) + _OBJ.cfunction_ml_offset).value or 0
                cself = ct.c_void_p.from_address(id(op.func) + _OBJ.cfunction_self_offset).value or 0
                if ml:
                    addr_map.setdefault(ml, CTargetSlot(fref, False, 'ml'))
                if cself:
                    addr_map.setdefault(cself, CTargetSlot(fref, False, 'cself'))

            elif isinstance(op, GuardType):
                cls_ref = register_obj(op.cls)
                add_pin(cls_ref)
                is_imm = op.cls in IMMUTABLE_TYPES or bool(op.cls.__flags__ & _IMMUTABLETYPE)
                add_val(TypeCheck(cls_ref, require_immutable=is_imm))
                op_version_slots.setdefault(id(op), {})[op.version] = TypeVersionSlot(cls_ref)

            elif isinstance(op, GuardVersionSet):
                base_ref = register_obj(op.base)
                add_pin(base_ref)
                if op.method_func is not None:
                    mref = register_obj(op.method_func)
                    add_pin(mref)

            elif isinstance(op, IsTypeVersion):
                cls_ref = register_obj(op.cls)
                add_pin(cls_ref)
                is_imm = op.cls in IMMUTABLE_TYPES
                add_val(TypeCheck(cls_ref, require_immutable=is_imm))
                op_version_slots.setdefault(id(op), {})[op.version] = TypeVersionSlot(cls_ref)

            elif isinstance(op, GuardClassVersion):
                cls_obj = (
                    op.args[0].obj if (op.args and isinstance(op.args[0], Const))
                    else type_by_version.get(op.version)
                )
                if cls_obj is None or not issubclass(type(cls_obj), type):
                    raise UncacheableError('guard_class_version_unknown_cls', f'ver={op.version}')
                cls_ref = register_obj(cls_obj)
                add_pin(cls_ref)
                add_val(TypeCheck(cls_ref))
                op_version_slots.setdefault(id(op), {})[op.version] = TypeVersionSlot(cls_ref)

            elif isinstance(op, GuardUnshadowed):
                cls_ref = register_obj(op.cls, extra_offsets=(_OBJ.heaptype_cached_keys_offset,))
                add_pin(cls_ref)
                attr_name = op.attr
                sci = _state_code_and_instr(code, op)
                if not attr_name and sci is not None:
                    sc, sc_instr = sci
                    if sc_instr.opinfo.name == 'LOAD_ATTR' and (sc_instr.oparg >> 1) < len(sc.co_names):
                        attr_name = sc.co_names[sc_instr.oparg >> 1]

                got: tuple[int, int] | None = None
                if attr_name:
                    got = get_unshadowed_keys_version(op.cls, attr_name)

                if got is None or got[0] != op.keys_version or got[1] != op.valid_offset:
                    # Pure spliced body where op.state.instr is the outer CALL: find a matching unshadowed attr on cls.
                    for cand in _cls_candidate_attrs(op.cls, graph_candidate_names):
                        cand_got = get_unshadowed_keys_version(op.cls, cand)
                        if cand_got is not None and cand_got[0] == op.keys_version and cand_got[1] == op.valid_offset:
                            attr_name = cand
                            got = cand_got
                            break

                if not attr_name or got is None or got[0] != op.keys_version or got[1] != op.valid_offset:
                    raise UncacheableError('guard_unshadowed_plan_mismatch', f'{op.cls}.{attr_name!r}')
                if op.managed_dict and op.attr:
                    add_pin(register_obj(op.attr))
                add_val(UnshadowedCheck(cls_ref, attr_name, op.valid_offset))
                op_version_slots.setdefault(id(op), {})[op.keys_version] = KeysVersionSlot(cls_ref, attr_name)

            elif isinstance(op, GuardNoDict):
                owner_cls = _find_owner_cls(op, op.args[0] if op.args else None, guarded_types, pins_types)
                attr_name = ''
                sci = _state_code_and_instr(code, op)
                if sci is not None:
                    sc, sc_instr = sci
                    if sc_instr.opinfo.name == 'LOAD_ATTR' and (sc_instr.oparg >> 1) < len(sc.co_names):
                        attr_name = sc.co_names[sc_instr.oparg >> 1]

                if owner_cls is None:
                    raise UncacheableError('guard_no_dict_unverified', f'off={op.offset}')
                cands_nd = ([attr_name] if attr_name else []) + _cls_candidate_attrs(owner_cls, graph_candidate_names)
                matched_nd = ''
                for cand in cands_nd:
                    pm = plan_method_behind_dict(owner_cls, sys.intern(cand))
                    if pm is not None and pm.dict_offset == op.offset:
                        matched_nd = cand
                        break

                if not matched_nd:
                    raise UncacheableError('guard_no_dict_mismatch', f'{owner_cls}.{attr_name}')
                cls_ref = register_obj(owner_cls)
                add_pin(cls_ref)
                add_val(NoDictCheck(cls_ref, matched_nd, op.offset))

            elif isinstance(op, LoadField):
                if op.attr:
                    add_pin(register_obj(op.attr))
                if op.cold_attr:
                    add_pin(register_obj(op.cold_attr))
                def_ref: ObjRef | None = None
                if op.has_default:
                    def_ref = register_obj(op.default, allow_value=True)
                    add_pin(def_ref)

                if op.keys_version and op.cls is not None:
                    cls_ref = register_obj(op.cls, extra_offsets=(_OBJ.heaptype_cached_keys_offset,))
                    add_pin(cls_ref)
                    got_kv = get_unshadowed_keys_version(op.cls, op.attr)
                    if got_kv is None or got_kv[0] != op.keys_version or got_kv[1] != op.valid_offset:
                        raise UncacheableError('load_field_keys_mismatch', f'{op.cls}.{op.attr!r}')
                    add_val(UnshadowedCheck(cls_ref, op.attr, op.valid_offset))
                    op_version_slots.setdefault(id(op), {})[op.keys_version] = KeysVersionSlot(cls_ref, op.attr)
                else:
                    owner_lf = op.cls or _find_owner_cls(op, op.args[0] if op.args else None, guarded_types, pins_types)
                    if (
                        op.valid_offset == 0 and
                        owner_lf is not None and
                        (
                            (op.attr and (owner_lf, op.attr, 'slot', op.offset, '') in vset_specs) or
                            (not op.attr and (owner_lf, op.offset) in vset_slot_specs)
                        )
                    ):
                        add_pin(register_obj(owner_lf))
                    else:
                        _record_load_field_validation(
                            op,
                            code,
                            guarded_types,
                            pins_types,
                            graph_candidate_names,
                            register_obj,
                            add_pin,
                            add_val,
                            def_ref,
                        )

            elif isinstance(op, LoadTupleItem):
                owner_cls = _find_owner_cls(op, op.args[0] if op.args else None, guarded_types, pins_types)
                attr_name = ''
                sci = _state_code_and_instr(code, op)
                if sci is not None:
                    sc, sc_instr = sci
                    if sc_instr.opinfo.name == 'LOAD_ATTR' and (sc_instr.oparg >> 1) < len(sc.co_names):
                        attr_name = sc.co_names[sc_instr.oparg >> 1]

                if owner_cls is None:
                    raise UncacheableError('load_tuple_item_unverified', f'idx={op.index}')
                cands_lt = ([attr_name] if attr_name else []) + _cls_candidate_attrs(owner_cls, graph_candidate_names)
                matched_lt = ''
                for cand in cands_lt:
                    pt = _rt.plan_tuple_field(owner_cls, sys.intern(cand))
                    if pt is not None and pt[1] == op.index:
                        matched_lt = cand
                        break

                if not matched_lt:
                    raise UncacheableError('load_tuple_item_mismatch', f'{owner_cls}.{attr_name}')
                cls_ref = register_obj(owner_cls)
                add_pin(cls_ref)
                add_val(FieldPlanCheck(cls_ref, matched_lt, 'tuple_field', 0, 0, tuple_index=op.index))

            elif isinstance(op, LoadMember):
                owner_cls = op.cls or _find_owner_cls(op, op.args[0] if op.args else None, guarded_types, pins_types)
                if owner_cls is None or not op.attr:
                    raise UncacheableError('load_member_unverified', f'+{op.offset} {op.kind}')
                cls_ref = register_obj(owner_cls)
                add_pin(cls_ref)
                if (owner_cls, op.attr, 'member', op.offset, op.kind) not in vset_specs:
                    pm_attr = _rt.plan_member_attr(owner_cls, sys.intern(op.attr))
                    if pm_attr is None or pm_attr[1] != op.offset or pm_attr[2] != op.kind:
                        raise UncacheableError('load_member_mismatch', f'{owner_cls}.{op.attr} +{op.offset} {op.kind}')
                    add_val(FieldPlanCheck(cls_ref, op.attr, 'member', op.offset, 0, member_kind=op.kind))

            elif isinstance(op, StoreMember):
                owner_cls = op.cls or _find_owner_cls(op, op.args[0] if op.args else None, guarded_types, pins_types)
                if owner_cls is None or not op.attr:
                    raise UncacheableError('store_member_unverified', f'+{op.offset} {op.kind}')
                cls_ref = register_obj(owner_cls)
                add_pin(cls_ref)
                if op.via_object_setattr or (owner_cls, op.attr, 'store_member', op.offset, op.kind) not in vset_specs:
                    pms = _rt.plan_member_store(owner_cls, sys.intern(op.attr), op.via_object_setattr)
                    if pms is None or pms[1] != op.offset or pms[2] != op.kind:
                        raise UncacheableError('store_member_mismatch', f'{owner_cls}.{op.attr} +{op.offset} {op.kind}')
                    add_val(StorePlanCheck(
                        cls_ref,
                        op.attr,
                        op.via_object_setattr,
                        True,
                        op.offset,
                        member_kind=op.kind,
                    ))

            elif isinstance(op, GuardFieldIs):
                obj_ref = register_obj(op.obj)
                add_pin(obj_ref)
                owner_gfi = _find_owner_cls(op, op.args[0] if op.args else None, guarded_types, pins_types)
                if op.valid_offset == 0 and owner_gfi is not None and (owner_gfi, op.offset) in vset_slot_specs:
                    add_pin(register_obj(owner_gfi))
                else:
                    _record_guard_field_is_validation(
                        op,
                        code,
                        guarded_types,
                        pins_types,
                        graph_candidate_names,
                        register_obj,
                        add_pin,
                        add_val,
                    )

            elif isinstance(op, StoreField):
                if op.attr:
                    add_pin(register_obj(op.attr))
                sci = _state_code_and_instr(code, op)

                if not op.fresh:
                    if op.version == 0 and op.slot:
                        sf_vcls = op.cls or _find_owner_cls(
                            op,
                            op.args[0] if op.args else None,
                            guarded_types,
                            pins_types,
                        )
                        if (
                            sf_vcls is None or
                            not op.attr or
                            (sf_vcls, op.attr, 'store_slot', op.offset, '') not in vset_specs
                        ):
                            raise UncacheableError('store_field_vset_unverified', f'{sf_vcls}.{op.attr!r} +{op.offset}')
                        add_pin(register_obj(sf_vcls))
                        continue

                    sf_cls = type_by_version.get(op.version)
                    if sf_cls is None and op.slot and op.offset == _OBJ.cell_ref_offset:
                        if _rt.type_version(_CELL_TYPE) == op.version:
                            sf_cls = _CELL_TYPE

                    if sf_cls is None:
                        raise UncacheableError('store_field_unknown_cls', f'ver={op.version}')
                    cls_ref = register_obj(sf_cls)
                    add_pin(cls_ref)
                    if sf_cls is _CELL_TYPE and op.slot and op.offset == _OBJ.cell_ref_offset:
                        # STORE_DEREF writes directly to PyCellObject.ob_ref (cell_ref_offset is in epoch).
                        add_val(TypeCheck(cls_ref))
                        op_version_slots.setdefault(id(op), {})[op.version] = TypeVersionSlot(cls_ref)
                        continue

                    attr_name = op.attr
                    via_setattr = False
                    if not attr_name and sci is not None:
                        sc, sc_instr = sci
                        iname_op = sc_instr.opinfo.name
                        if iname_op == 'STORE_ATTR' and sc_instr.oparg < len(sc.co_names):
                            attr_name = sc.co_names[sc_instr.oparg]

                        elif iname_op == 'CALL':
                            for cand in sc.co_consts:
                                if type(cand) is str:
                                    ps = _rt.plan_field_store(sf_cls, sys.intern(cand), True)
                                    if (
                                            ps is not None and ps[1] == op.version and
                                            ps[2] == op.offset and (ps[0] == 'slot') == op.slot
                                    ):
                                        attr_name = cand
                                        via_setattr = True
                                        break

                    cands_sf = (
                        ([attr_name] if attr_name else []) +
                        _cls_candidate_attrs(sf_cls, graph_candidate_names)
                    )
                    matched_sf = ''
                    matched_via = via_setattr
                    for cand in cands_sf:
                        icand = sys.intern(cand)
                        if not via_setattr:
                            ps_c = _rt.plan_store_attr(sf_cls, icand)
                            if ps_c is not None and ps_c[2] == op.offset and (ps_c[0] == 'slot') == op.slot:
                                matched_sf, matched_via = cand, False
                                break

                        ps_c = _rt.plan_field_store(sf_cls, icand, True)
                        if ps_c is not None and ps_c[2] == op.offset and (ps_c[0] == 'slot') == op.slot:
                            matched_sf, matched_via = cand, True
                            break

                    if not matched_sf:
                        raise UncacheableError('store_field_plan_mismatch', f'{sf_cls}.{attr_name!r} +{op.offset}')
                    add_val(StorePlanCheck(cls_ref, matched_sf, matched_via, op.slot, op.offset))
                    op_version_slots.setdefault(id(op), {})[op.version] = TypeVersionSlot(cls_ref)

                else:
                    # Fresh store on newly allocated AllocInstance!
                    owner_cls = _find_owner_cls(op, op.args[0] if op.args else None, guarded_types, pins_types)
                    if owner_cls is None:
                        raise UncacheableError('store_field_fresh_no_cls', f'+{op.offset}')
                    cls_ref = register_obj(owner_cls)
                    add_pin(cls_ref)
                    attr_name = op.attr
                    if not attr_name and sci is not None:
                        sc, sc_instr = sci
                        if sc_instr.opinfo.name == 'STORE_ATTR' and sc_instr.oparg < len(sc.co_names):
                            attr_name = sc.co_names[sc_instr.oparg]

                        elif sc_instr.opinfo.name == 'CALL':
                            for cand in sc.co_consts:
                                if type(cand) is str:
                                    ps = _rt.plan_field_store(owner_cls, sys.intern(cand), True)
                                    if ps is not None and ps[2] == op.offset and (ps[0] == 'slot') == op.slot:
                                        attr_name = cand
                                        break

                    cands_fr = (
                        ([attr_name] if attr_name else []) +
                        _cls_candidate_attrs(owner_cls, graph_candidate_names)
                    )
                    matched_fr = ''
                    matched_fr_via = False
                    for cand in cands_fr:
                        icand = sys.intern(cand)
                        ps_c = _rt.plan_store_attr(owner_cls, icand)
                        if ps_c is not None and ps_c[2] == op.offset and (ps_c[0] == 'slot') == op.slot:
                            matched_fr, matched_fr_via = cand, False
                            break

                        ps_c = _rt.plan_field_store(owner_cls, icand, True)
                        if ps_c is not None and ps_c[2] == op.offset and (ps_c[0] == 'slot') == op.slot:
                            matched_fr, matched_fr_via = cand, True
                            break

                    if not matched_fr:
                        raise UncacheableError('store_field_fresh_mismatch', f'{owner_cls}.{attr_name!r} +{op.offset}')
                    add_val(StorePlanCheck(cls_ref, matched_fr, matched_fr_via, op.slot, op.offset))

            elif isinstance(op, DeleteField):
                add_pin(register_obj(op.attr))
                owner_cls = _find_owner_cls(op, op.args[0] if op.args else None, guarded_types, pins_types)
                if owner_cls is None:
                    raise UncacheableError('delete_field_no_cls', op.attr)
                pd = (
                    plan_delete_via_object(owner_cls, sys.intern(op.attr))
                    if op.via_object_delattr else
                    plan_delete(owner_cls, sys.intern(op.attr))
                )
                if pd is None or pd.offset != op.offset or pd.valid_offset != op.valid_offset:
                    raise UncacheableError('delete_field_mismatch', f'{owner_cls}.{op.attr}')
                cls_ref = register_obj(owner_cls)
                add_pin(cls_ref)
                add_val(DeletePlanCheck(cls_ref, op.attr, op.via_object_delattr, op.offset, op.valid_offset))

            elif isinstance(op, LoadGetSet):
                owner_cls = _find_owner_cls(op, op.args[0] if op.args else None, guarded_types, pins_types)
                matched_cls: type | None = None
                gs_cands: list[type] = ([owner_cls] if owner_cls is not None else []) + list(pins_types)
                for gs_cls in gs_cands:
                    pg = _rt.plan_getset_attr(gs_cls, sys.intern(op.attr))
                    if pg is not None and pg[1] == op.getter_addr and pg[2] == op.closure_addr:
                        matched_cls = gs_cls
                        break

                if matched_cls is None:
                    raise UncacheableError('load_getset_unknown_cls', op.attr)
                cls_ref = register_obj(matched_cls)
                add_pin(cls_ref)
                add_val(GetSetCheck(cls_ref, op.attr))
                addr_map.setdefault(op.getter_addr, GetSetSlot(cls_ref, op.attr, 'getter'))
                if op.closure_addr:
                    addr_map.setdefault(op.closure_addr, GetSetSlot(cls_ref, op.attr, 'closure'))

            elif isinstance(op, GuardCell):
                cell_ref = register_obj(op.cell, extra_offsets=(_OBJ.cell_ref_offset,))
                obj_ref = register_obj(op.obj)
                add_pin(cell_ref)
                add_pin(obj_ref)
                add_val(CellValueCheck(cell_ref, obj_ref))
                if not isinstance(obj_ref, _IMMUTABLE_SELF_VALID_REFS):
                    if type(op.obj) in _CONST_VALUE_TYPES:
                        eval_ref = _encode_const_value(op.obj, sym)
                        if eval_ref is None:
                            raise UncacheableError('unvalidatable_const_cell', type(op.obj).__name__)
                        add_val(ValueEqualCheck(obj_ref, eval_ref))
                    elif isinstance(obj_ref, _DYNAMIC_SLOT_REFS):
                        add_val(ValueEqualCheck(ObjTypeRef(obj_ref), register_obj(type(op.obj))))

            elif isinstance(op, GuardGlobal):
                gref = register_obj(op.globals)
                bref = register_obj(op.builtins)
                nref = register_obj(op.global_name)
                oref = register_obj(op.obj)
                add_pin(oref)
                add_pin(nref)
                add_val(GlobalValueCheck(gref, bref, op.global_name, oref))
                if not isinstance(oref, _IMMUTABLE_SELF_VALID_REFS):
                    if type(op.obj) in _CONST_VALUE_TYPES:
                        eval_ref = _encode_const_value(op.obj, sym)
                        if eval_ref is None:
                            raise UncacheableError('unvalidatable_const_global', type(op.obj).__name__)
                        add_val(ValueEqualCheck(oref, eval_ref))
                    elif isinstance(oref, _DYNAMIC_SLOT_REFS):
                        add_val(ValueEqualCheck(ObjTypeRef(oref), register_obj(type(op.obj))))

            elif isinstance(op, ReadGlobal):
                register_obj(op.globals)
                register_obj(op.builtins)
                add_pin(register_obj(op.global_name))

            elif isinstance(op, GuardFunction):
                ent = entry_layout()
                fref = register_obj(op.func, extra_offsets=(
                    _OBJ.function_version_offset,
                    _OBJ.function_code_offset,
                    _OBJ.function_defaults_offset,
                    _OBJ.function_kwdefaults_offset,
                    ent.function_vectorcall_offset,
                ))
                cref = register_obj(op.code, extra_offsets=(_OBJ.code_monitoring_offset,))
                add_pin(fref)
                add_pin(cref)
                dref: ObjRef | None = None
                if op.defaults is not None:
                    dref = register_obj(op.defaults)
                    add_pin(dref)

                kwref: ObjRef | None = None
                if op.kwdefaults is not None:
                    kwref = register_obj(op.kwdefaults)
                    add_pin(kwref)

                add_val(FuncCheck(
                    func=fref,
                    expected_digest=code_digest(op.code),
                    has_defaults=op.defaults is not None,
                    defaults=dref,
                    has_kwdefaults=op.kwdefaults is not None,
                    kwdefaults=kwref,
                    own=op.own,
                    require_version=not op.own,
                ))
                if not op.own:
                    op_version_slots.setdefault(id(op), {})[op.version] = FuncVersionSlot(fref)

            elif isinstance(op, MakeBoundMethod):
                fref = register_obj(op.func)
                add_pin(fref)

            elif isinstance(op, AllocInstance):
                cls_ref = register_obj(op.cls, extra_offsets=(_LL['type_alloc_offset'],))
                add_pin(cls_ref)
                add_val(TypeCheck(
                    cls_ref,
                    require_ctor_alloc=True,
                    require_arena_basicsize=op.cls.__basicsize__ if op.args else 0,
                ))

            elif isinstance(op, UnboxIntIndex):
                if op.cls is not None:
                    cls_ref = register_obj(op.cls)
                    add_pin(cls_ref)
                    add_val(TypeCheck(cls_ref))

            elif isinstance(op, IntCompareObj):
                for c in (op.cls_l, op.cls_r):
                    if c is not None:
                        cls_ref = register_obj(c)
                        add_pin(cls_ref)
                        add_val(TypeCheck(cls_ref))

            elif isinstance(op, (IsInstance, IsInstanceKnown)):
                if op.abc_cached:
                    add_val(RuntimeSetupCheck('abc'))

                for c in op.exact_types:
                    cls_ref = register_obj(c)
                    add_pin(cls_ref)
                    add_val(TypeCheck(cls_ref))

            elif isinstance(op, AbcToken):
                add_val(RuntimeSetupCheck('abc'))
                addr_map.setdefault(op.addr, RuntimeAddrSlot('abc_counter'))

            elif isinstance(op, CallMapCtor):
                add_val(RuntimeSetupCheck('partial'))

            elif isinstance(op, CallKnown):
                cobj = pins_by_id.get(op.code_addr)
                if type(cobj) is not types.CodeType:
                    raise UncacheableError('call_known_unknown_code', f'{op.code_addr:#x}')
                cref = register_obj(cobj)
                add_pin(cref)
                addr_map.setdefault(op.state_addr, CodeStateSlot(cref))

            elif isinstance(op, CallBound):
                fn0 = op.args[0].obj if (op.args and isinstance(op.args[0], Const)) else None
                if type(fn0) is not types.FunctionType:
                    raise UncacheableError('call_bound_unknown_func')
                cref = register_obj(fn0.__code__)
                add_pin(cref)
                addr_map.setdefault(op.state_addr, CodeStateSlot(cref))

            elif isinstance(op, CallGetter):
                gfn = pins_by_id.get(op.func_addr)
                if type(gfn) is not types.FunctionType:
                    raise UncacheableError('call_getter_unknown_func', f'{op.func_addr:#x}')
                fref = register_obj(gfn)
                cref = register_obj(gfn.__code__)
                add_pin(fref)
                add_pin(cref)
                addr_map.setdefault(op.state_addr, CodeStateSlot(cref))

            elif isinstance(op, MakeGen1):
                if type(op.func) is not types.FunctionType:
                    raise UncacheableError('make_gen1_unknown_func')
                fref = register_obj(op.func)
                cref = register_obj(op.func.__code__)
                add_pin(fref)
                add_pin(cref)
                addr_map.setdefault(op.state_addr, CodeStateSlot(cref))

            elif isinstance(op, CallBuiltin):
                bobj = pins_by_id.get(op.func_addr)
                if bobj is None:
                    # Try all standard builtins + known builtin methods
                    # (`list.sort`, `list.clear`, `object.__init__`, `weakref.ref`).
                    import builtins as _bi  # noqa: PLC0415
                    import weakref as _wr  # noqa: PLC0415
                    for bcand in (*_bi.__dict__.values(), _wr.ref, object.__init__, list.sort, list.clear):
                        if id(bcand) == op.func_addr:
                            bobj = bcand
                            break

                if bobj is None:
                    raise UncacheableError('call_builtin_unknown_target', f'{op.kind}')
                add_pin(register_obj(bobj))

            elif isinstance(op, CallLruCache):
                wref = register_obj(op.wrapper)
                add_pin(wref)
                add_val(LruCacheCheck(wref))

            elif isinstance(op, CallC):
                if op.target is not None:
                    callee_obj = (
                        op.bound_descr if op.bound_descr is not None else
                        (op.args[0].obj if (op.args and isinstance(op.args[0], Const)) else None)
                    )
                    if callee_obj is None:
                        raise UncacheableError('call_c_target_no_const_callee')
                    cal_ref = register_obj(callee_obj)
                    add_pin(cal_ref)
                    is_method = op.bound_descr is not None or op.target.self_addr is None
                    extracted = extract_c_target(callee_obj, is_method=is_method)
                    if extracted is None or extracted[0] != op.target.meth or extracted[1] != op.target.flags:
                        raise UncacheableError('call_c_target_extract_mismatch')
                    add_val(CTargetCheck(cal_ref, op.target.flags, is_method, op.target.cls_addr != 0))
                    if op.target.meth:
                        addr_map.setdefault(op.target.meth, CTargetSlot(cal_ref, is_method, 'meth'))
                    if op.target.self_addr:
                        addr_map.setdefault(op.target.self_addr, CTargetSlot(cal_ref, is_method, 'self'))
                    if op.target.cls_addr:
                        addr_map.setdefault(op.target.cls_addr, CTargetSlot(cal_ref, is_method, 'cls'))
                    if op.bound_ml:
                        addr_map.setdefault(op.bound_ml, CTargetSlot(cal_ref, True, 'ml'))
                    for _, g_types in op.arg_guards:
                        for g_cls in g_types:
                            if id(g_cls) not in addr_map:
                                g_ref = register_obj(g_cls)
                                add_pin(g_ref)

            elif isinstance(op, VirtualRecord) and op.ctor is None:
                rcls_t = op.type
                if rcls_t is None or not issubclass(type(rcls_t), type):
                    raise UncacheableError('virtual_record_unknown_cls')
                cls_ref = register_obj(rcls_t, extra_offsets=(_LL['type_alloc_offset'],))
                add_pin(cls_ref)
                add_val(TypeCheck(cls_ref, require_ctor_alloc=True))
                for st_off, st_kind, st_attr in op.alloc_stores:
                    if st_kind == 'obj':
                        cands_vr = (
                            ([st_attr] if st_attr else []) +
                            _cls_candidate_attrs(rcls_t, graph_candidate_names)
                        )
                        matched_vr = ''
                        matched_vr_via = False
                        for cand in cands_vr:
                            icand = sys.intern(cand)
                            ps_c = _rt.plan_store_attr(rcls_t, icand)
                            if ps_c is not None and ps_c[2] == st_off and ps_c[0] == 'slot':
                                matched_vr, matched_vr_via = cand, False
                                break

                            ps_c = _rt.plan_field_store(rcls_t, icand, True)
                            if ps_c is not None and ps_c[2] == st_off and ps_c[0] == 'slot':
                                matched_vr, matched_vr_via = cand, True
                                break

                        if not matched_vr:
                            raise UncacheableError('virtual_record_slot_mismatch', f'{rcls_t}.{st_attr!r} +{st_off}')
                        add_val(StorePlanCheck(cls_ref, matched_vr, matched_vr_via, True, st_off))
                    else:
                        if not st_attr:
                            raise UncacheableError('virtual_record_member_no_attr', f'{rcls_t} +{st_off} {st_kind}')
                        iattr = sys.intern(st_attr)
                        pms_f = _rt.plan_member_store(rcls_t, iattr, False)
                        if pms_f is not None and pms_f[1] == st_off and pms_f[2] == st_kind:
                            add_val(StorePlanCheck(cls_ref, st_attr, False, True, st_off, member_kind=st_kind))
                        else:
                            pms_t = _rt.plan_member_store(rcls_t, iattr, True)
                            if pms_t is None or pms_t[1] != st_off or pms_t[2] != st_kind:
                                raise UncacheableError(
                                    'virtual_record_member_mismatch', f'{rcls_t}.{st_attr} +{st_off} {st_kind}',
                                )
                            add_val(StorePlanCheck(cls_ref, st_attr, True, True, st_off, member_kind=st_kind))

            elif isinstance(op, (CallRecord, VirtualRecord)):
                ctor = check.not_none(op.ctor)
                rcls = pins_by_id.get(ctor.type_addr)
                if rcls is None or not issubclass(type(rcls), type):
                    raise UncacheableError('call_record_unknown_cls', f'{ctor.type_addr:#x}')
                rcls_t = ta.cast(type, rcls)
                cls_ref = register_obj(rcls_t)
                add_pin(cls_ref)
                rec_idx = len(records)
                records.append(RecordSpec(cls_ref, ctor.kind, ctor.nfields))
                record_by_op[id(op)] = rec_idx
                add_val(RecordCtorCheck(
                    cls=cls_ref,
                    kind=ctor.kind,
                    nfields=ctor.nfields,
                    has_meta=bool(ctor.meta_addr),
                    has_cell=bool(ctor.cell_addr),
                    cell_is_setattr=bool(ctor.cell_addr & 1),
                ))
                if ctor.meta_addr:
                    meta_ref = register_obj(type(rcls_t), extra_offsets=(_TYPE['version_offset'],))
                    add_pin(meta_ref)
                    op_version_slots.setdefault(id(op), {})[ctor.meta_version] = (
                        RecordFieldSlot(rec_idx, 'meta_version')
                    )

                op_version_slots.setdefault(id(op), {})[ctor.version] = RecordFieldSlot(rec_idx, 'version')
                if ctor.stores_addr:
                    addr_map[ctor.stores_addr] = RecordFieldSlot(rec_idx, 'stores')
                if ctor.cell_addr:
                    addr_map[ctor.cell_addr] = RecordFieldSlot(rec_idx, 'cell')
                if isinstance(op, CallRecord) and op.cell:
                    addr_map[op.cell] = RecordFieldSlot(rec_idx, 'tuple_cell')
                addr_map.setdefault(ctor.new_fn_addr, RecordFieldSlot(rec_idx, 'new_fn'))
                addr_map.setdefault(ctor.new_code_addr, RecordFieldSlot(rec_idx, 'new_code'))

            elif isinstance(op, Call) and op.vectorcall:
                callee_obj = op.args[0].obj if (op.args and isinstance(op.args[0], Const)) else None
                if callee_obj is None:
                    raise UncacheableError('call_vectorcall_no_const')
                cal_ref = register_obj(callee_obj)
                add_pin(cal_ref)
                add_val(ImmutableVectorcallCheck(cal_ref))
                addr_map.setdefault(op.vectorcall, ImmutableVectorcallSlot(cal_ref))

            elif isinstance(op, ArrayCacheLoad):
                for oc in op.owner_classes:
                    if oc is not None:
                        add_pin(register_obj(oc))
                for slot, aidx, field_off, tc_ord in op.specs:
                    packed = (slot & 0xFF) | ((tc_ord & 0xFF) << 8) | (field_off << 16)
                    op_extra_imms.add(packed)
                    op_extra_imms.add(wrap64(packed))
                    if field_off >= 0:
                        oc = op.owner_classes[aidx] if 0 <= aidx < len(op.owner_classes) else None
                        _validate_field_read_common(
                            op,
                            field_off,
                            0,
                            '',
                            '',
                            False,
                            None,
                            code,
                            oc,
                            graph_candidate_names,
                            register_obj,
                            add_pin,
                            add_val,
                            err_prefix='array_cache_load',
                        )

            elif isinstance(op, (ArrayIntItem, StoreArrayInt, ArrayDoubleItem, StoreArrayDouble)):
                if op.cache_slot >= 0 and op.owner_cls is not None:
                    add_pin(register_obj(op.owner_cls))
                    if op.field_off >= 0:
                        _validate_field_read_common(
                            op,
                            op.field_off,
                            0,
                            '',
                            '',
                            False,
                            None,
                            code,
                            op.owner_cls,
                            graph_candidate_names,
                            register_obj,
                            add_pin,
                            add_val,
                            err_prefix='array_cache_op',
                        )

            elif isinstance(op, Leaf):
                # Register any `LeafCallTable` entries (`helpers[table] + idx * 8`).
                for intr in op.instr.opinfo.recipe:
                    if isinstance(intr, LeafCallTable):
                        base = helpers[intr.table]
                        if isinstance(intr.index, Oparg):
                            idx_val = op.instr.oparg

                        elif isinstance(intr.index, OpargHi):
                            idx_val = op.instr.oparg >> 4

                        elif isinstance(intr.index, OpargLo):
                            idx_val = op.instr.oparg & 15

                        else:
                            raise UncacheableError('leaf_call_table_unknown_index', repr(intr.index))

                        addr_map.setdefault(base + idx_val * 8, HelperSlot(intr.table, addend=idx_val * 8))

        # Also register spliced callee frames carried solely by a `Leave` / `ForIter` terminator (e.g. cold-branch
        # `Leave` inside a pure spliced callee calling `paal_hir_note_resume` with `callee_sa`).
        if isinstance(blk.term, (Leave, ForIter)) and blk.term.state.callee is not None:
            for cf in blk.term.state.callee.chain():
                fref = register_obj(cf.func)
                add_pin(fref)
                cf_code = cf.func.__code__
                cref = register_obj(cf_code)
                add_pin(cref)
                c_state = _rt.code_state_addr(cf_code)
                if c_state:
                    addr_map.setdefault(c_state, CodeStateSlot(cref))
                for nm in cf_code.co_names:
                    register_obj(nm)

    # Prepend `InlineKeysPreseed` records for every inline-values class whose `_ht_cached_keys` layout is checked,
    # so cold-boot `preload_modules` can pre-seed plain (non-dataclass) classes and trailing method-assigned attributes
    # in exact compile-time order before `FieldPlanCheck` / `StorePlanCheck` / `DeletePlanCheck` / `UnshadowedCheck`.
    preseeds: list[ValidationRecord] = []
    seen_preseed_cls: set[ObjRef] = set()
    for vrec in validations:
        p_cref: ObjRef | None = None
        if isinstance(vrec, FieldPlanCheck) and vrec.plan_kind in ('instance', 'own_value'):
            p_cref = vrec.cls
        elif isinstance(vrec, StorePlanCheck) and not vrec.slot:
            p_cref = vrec.cls
        elif isinstance(vrec, (DeletePlanCheck, UnshadowedCheck)):
            p_cref = vrec.cls
        if p_cref is not None and p_cref not in seen_preseed_cls:
            seen_preseed_cls.add(p_cref)
            tcls_p = cls_by_ref.get(p_cref)
            if tcls_p is not None:
                ikeys = _rt.type_inline_keys(tcls_p)
                if ikeys:
                    preseeds.append(InlineKeysPreseed(p_cref, ikeys))
    if preseeds:
        validations = preseeds + validations

    return _Analysis(
        sym=sym,
        addr_map=addr_map,
        validations=validations,
        records=records,
        record_by_op=record_by_op,
        op_version_slots=op_version_slots,
        op_extra_imms=op_extra_imms,
        pin_refs=pin_refs,
        watch_dicts_refs=watch_dicts_refs,
        obj_by_id=obj_by_id,
    )


def _record_val_type(cur: dict[ta.Any, type], val: ta.Any, cls: type) -> None:
    cur[id(val)] = cls
    base = _strip_dup(val)
    cur[id(base)] = cls
    if type(base).__name__ == 'LoadLocal':
        cur[('local', getattr(base, 'index'))] = cls


def _step_flow_type(
        op: Op,
        cur: dict[ta.Any, type],
        pins_by_id: ta.Mapping[int, object],
        type_by_version: ta.Mapping[int, type] | None = None,
) -> None:
    """Update a block-local narrowed type map for one HIR `Op` (including `_strip_dup` & local-slot tracking)."""

    op_name = type(op).__name__
    if isinstance(op, GuardType) and op.args:
        _record_val_type(cur, op.args[0], op.cls)

    elif isinstance(op, GuardVersionSet) and op.args:
        _record_val_type(cur, op.args[0], op.base)

    elif isinstance(op, GuardUnshadowed) and op.args:
        _record_val_type(cur, op.args[0], op.cls)

    elif isinstance(op, GuardIs) and op.args:
        arg0 = op.args[0]
        t_obj = type(arg0.obj) if isinstance(arg0, Const) else type(op.obj)
        _record_val_type(cur, arg0, t_obj)

    elif isinstance(op, StoreField) and not op.fresh and op.args and type_by_version:
        sf_cls = type_by_version.get(op.version)
        if sf_cls is not None:
            _record_val_type(cur, op.args[0], sf_cls)

    elif isinstance(op, AllocInstance):
        cur[id(op)] = op.cls

    elif isinstance(op, (CallRecord, VirtualRecord)):
        if op.ctor is None:
            if op.type is not None:
                cur[id(op)] = op.type
        else:
            rcls = pins_by_id.get(op.ctor.type_addr)
            if rcls is not None and issubclass(type(rcls), type):
                cur[id(op)] = ta.cast(type, rcls)

    elif op_name == 'LoadLocal':
        lkey = ('local', getattr(op, 'index'))
        if lkey in cur:
            cur[id(op)] = cur[lkey]

    elif op_name in ('StoreLocal', 'SwapLocal'):
        lkey = ('local', getattr(op, 'index'))
        if op.args:
            a0 = op.args[0]
            b0 = _strip_dup(a0)
            if id(a0) in cur:
                cur[lkey] = cur[id(a0)]

            elif id(b0) in cur:
                cur[lkey] = cur[id(b0)]

            elif (arg0_t := getattr(b0, 'type', None)) is not None:
                cur[lkey] = arg0_t

            else:
                cur.pop(lkey, None)
        else:
            cur.pop(lkey, None)

    elif op_name == 'DeleteLocal':
        cur.pop(('local', getattr(op, 'index')), None)

    elif op.type is not None and issubclass(type(op.type), type):
        cur[id(op)] = op.type

    elif op_name == 'Dup' and op.args:
        a0 = op.args[0]
        b0 = _strip_dup(a0)
        if id(a0) in cur:
            cur[id(op)] = cur[id(a0)]

        elif id(b0) in cur:
            cur[id(op)] = cur[id(b0)]


def _compute_flow_types(
        order: list[HirBlock],
        pins_by_id: ta.Mapping[int, object],
        type_by_version: ta.Mapping[int, type] | None = None,
) -> dict[HirBlock, dict[ta.Any, type]]:  # noqa: C901, PLR0912
    """
    Compute per-block entry narrowed-type maps via forward dataflow over the HIR CFG.
    Handles:
    - `IsTypeVersion(x, cls)` / `IsInstance(x, (cls,))` / `IsInstanceKnown(x, (cls,))` -> `Branch(cond, then, orelse)`
      narrowing `x` (and `_strip_dup(x)`) to `cls` ONLY along `then`;
    - Correlated `IsSame(phi, Const(obj))` branches (emitted by polymorphic method dispatch where `passes/guards.py`
      elides the redundant `GuardType` inside the spliced callee body because the phi-selected function proves which
      `IsTypeVersion` arm ran!).
    """

    order_set = set(order)
    preds: dict[HirBlock, list[HirBlock]] = {b: [] for b in order}
    phi_def: dict[int, tuple[HirBlock, HirPhi]] = {}
    for b in order:
        for phi in b.phis:
            phi_def[id(phi)] = (b, phi)

        if b.term is not None:
            for s in b.term.successors():
                if s in order_set:
                    preds[s].append(b)

    in_types: dict[HirBlock, dict[ta.Any, type]] = {}
    out_types: dict[HirBlock, dict[ta.Any, type]] = {}
    in_phi_cands: dict[HirBlock, dict[int, frozenset[int]]] = {}

    def simple_edge_env(pred: HirBlock, succ: HirBlock, env: dict[ta.Any, type]) -> dict[ta.Any, type]:
        if isinstance(pred.term, Branch) and succ is pred.term.then:
            cond = pred.term.cond
            if isinstance(cond, IsTypeVersion) and cond.args:
                res = dict(env)
                _record_val_type(res, cond.args[0], cond.cls)
                return res

            if isinstance(cond, (IsInstance, IsInstanceKnown)) and len(cond.exact_types) == 1 and cond.args:
                res = dict(env)
                _record_val_type(res, cond.args[0], cond.exact_types[0])
                return res

        return env

    def edge_transfer(
            pred: HirBlock,
            succ: HirBlock,
    ) -> tuple[dict[int, type], dict[int, frozenset[int]]]:
        env = simple_edge_env(pred, succ, out_types[pred])
        pcands = dict(in_phi_cands.get(pred, {}))
        if isinstance(pred.term, Branch) and isinstance(pred.term.cond, IsSame) and len(pred.term.cond.args) == 2:
            a0, a1 = pred.term.cond.args
            phi_arg: HirPhi | None = None
            const_arg: Const | None = None
            if isinstance(a0, HirPhi) and isinstance(a1, Const):
                phi_arg, const_arg = a0, a1

            elif isinstance(a1, HirPhi) and isinstance(a0, Const):
                phi_arg, const_arg = a1, a0

            if phi_arg is not None and const_arg is not None and id(phi_arg) in phi_def:
                join_b, _ = phi_def[id(phi_arg)]
                target = const_arg.obj
                is_then = succ is pred.term.then
                cur_set = pcands.get(id(phi_arg), frozenset(range(len(phi_arg.incoming))))
                if is_then:
                    new_set = frozenset(
                        i
                        for i in cur_set
                        if not (isinstance(inc := phi_arg.incoming[i], Const) and inc.obj is not target)
                    )
                else:
                    new_set = frozenset(
                        i
                        for i in cur_set
                        if not (isinstance(inc := phi_arg.incoming[i], Const) and inc.obj is target)
                    )

                pcands[id(phi_arg)] = new_set
                # Intersect narrowed types across the surviving incoming edges of `phi_arg`!
                surv_envs: list[dict[int, type]] = []
                for idx in new_set:
                    if idx < len(join_b.preds) and join_b.preds[idx] in out_types:
                        jp = join_b.preds[idx]
                        surv_envs.append(simple_edge_env(jp, join_b, out_types[jp]))

                if surv_envs:
                    if env is out_types[pred]:
                        env = dict(env)
                    first_s = surv_envs[0]
                    for vid, cls in first_s.items():
                        if all(se.get(vid) is cls for se in surv_envs[1:]):
                            env.setdefault(vid, cls)

        return env, pcands

    for _pass in range(5):
        changed = False
        for b in order:
            transfers = [edge_transfer(p, b) for p in preds[b] if p in out_types]
            if not transfers:
                env: dict[int, type] = {}
                pcands: dict[int, frozenset[int]] = {}

            elif len(transfers) == 1:
                env = dict(transfers[0][0])
                pcands = dict(transfers[0][1])

            else:
                first_env = transfers[0][0]
                env = {
                    vid: cls for vid, cls in first_env.items()
                    if all(t[0].get(vid) is cls for t in transfers[1:])
                }
                first_pc = transfers[0][1]
                pcands = {}
                for pid, cset in first_pc.items():
                    if all(pid in t[1] for t in transfers[1:]):
                        merged = set(cset)
                        for t in transfers[1:]:
                            merged |= t[1][pid]
                        pcands[pid] = frozenset(merged)

            for phi in b.phis:
                inc_types: set[type | None] = set()
                for idx, v in enumerate(phi.incoming):
                    if v is phi:
                        continue
                    bv = _strip_dup(v)
                    vt = getattr(bv, 'type', None)
                    if vt is None and isinstance(bv, Const):
                        vt = type(bv.obj)

                    if vt is None and idx < len(b.preds) and b.preds[idx] in out_types:
                        jp = b.preds[idx]
                        se = simple_edge_env(jp, b, out_types[jp])
                        vt = se.get(id(v)) or se.get(id(bv))

                    elif vt is None and idx < len(b.preds) and b.preds[idx] not in out_types:
                        continue

                    inc_types.add(vt)

                if len(inc_types) == 1:
                    only_t = next(iter(inc_types))
                    if only_t is not None and issubclass(type(only_t), type):
                        env[id(phi)] = only_t

            if in_types.get(b) != env or in_phi_cands.get(b) != pcands:
                in_types[b] = env
                in_phi_cands[b] = pcands
                changed = True

            cur = dict(env)
            for op in b.ops:
                _step_flow_type(op, cur, pins_by_id, type_by_version)

            if out_types.get(b) != cur:
                out_types[b] = cur
                changed = True

        if not changed:
            break

    return in_types


def _record_guard_field_is_validation(
        op: GuardFieldIs,
        code: types.CodeType,
        guarded_types: ta.Mapping[int, type],
        pins_types: ta.Sequence[type],
        graph_names: ta.Sequence[str],
        register_obj: ta.Callable[..., ObjRef],
        add_pin: ta.Callable[[ObjRef], None],
        add_val: ta.Callable[[ValidationRecord], None],
) -> None:
    """Validate `GuardFieldIs` (both direct emissions and `LoadField + GuardIs + Close` fusions from `refcounts.py`)."""

    owner_cls = _find_owner_cls(op, op.args[0] if op.args else None, guarded_types, pins_types)

    # 1. `MethodType.__func__` / `__self__` (fused from spliced bound-method calls!)
    if owner_cls is types.MethodType and op.valid_offset == 0 and op.offset in (_METHOD_FUNC, _METHOD_SELF):
        add_val(FieldPlanCheck(
            register_obj(types.MethodType),
            '__func__' if op.offset == _METHOD_FUNC else '__self__',
            'method_field',
            op.offset,
            0,
        ))
        return

    # 2. `CellType.ob_ref` (fused from `LOAD_DEREF` / `LOAD_CLASSDEREF` — e.g. `super()` `__class__` cell!)
    sci_gfi = _state_code_and_instr(code, op)
    if (
        op.valid_offset == 0 and
        op.offset == _OBJ.cell_ref_offset and
        (
            owner_cls is _CELL_TYPE or
            (sci_gfi is not None and sci_gfi[1].opinfo.name in ('LOAD_DEREF', 'LOAD_CLASSDEREF'))
        )
    ):
        add_val(FieldPlanCheck(register_obj(_CELL_TYPE), 'cell_contents', 'cell_field', op.offset, 0))
        return

    # 3. `typing._SpecialGenericAlias.__origin__`
    sga_lay = _rt.sga_origin_layout()
    if (
            sga_lay is not None and
            sga_lay[1] == op.offset and
            sga_lay[2] == op.valid_offset and
            owner_cls is getattr(ta, '_SpecialGenericAlias', None)
    ):
        add_val(RuntimeSetupCheck('abc'))
        add_val(FieldPlanCheck(register_obj(owner_cls), '__origin__', 'sga_origin', op.offset, op.valid_offset))
        return

    # 4. General field validation (covers `property.fget` and fused `LoadField + GuardIs` on instance/slot/own_value).
    _validate_field_read_common(
        op,
        op.offset,
        op.valid_offset,
        '',
        '',
        False,
        None,
        code,
        owner_cls,
        graph_names,
        register_obj,
        add_pin,
        add_val,
        err_prefix='guard_field_is',
    )


def _cls_candidate_attrs(cls: type, graph_names: ta.Sequence[str]) -> list[str]:
    """Collect candidate field names for `cls` (its MRO's `__slots__`, `__init__` names, and `graph_names`)."""

    out: list[str] = []
    seen: set[str] = set()

    def add(s: object) -> None:
        if type(s) is str and s not in seen:
            seen.add(s)
            out.append(s)

    for nm in graph_names:
        add(nm)

    for base in type.__dict__['__mro__'].__get__(cls):
        td = type.__dict__['__dict__'].__get__(base)
        slots = td.get('__slots__')
        if type(slots) is str:
            add(slots)

        elif type(slots) in (tuple, list):
            for s in slots:
                add(s)

        for k, v in td.items():
            add(k)
            if type(v) is types.FunctionType:
                for nm in v.__code__.co_names:
                    add(nm)

    return out


def _record_load_field_validation(
        op: LoadField,
        code: types.CodeType,
        guarded_types: ta.Mapping[int, type],
        pins_types: ta.Sequence[type],
        graph_names: ta.Sequence[str],
        register_obj: ta.Callable[..., ObjRef],
        add_pin: ta.Callable[[ObjRef], None],
        add_val: ta.Callable[[ValidationRecord], None],
        def_ref: ObjRef | None,
) -> None:  # noqa: C901, PLR0912
    owner_cls = _find_owner_cls(op, op.args[0] if op.args else None, guarded_types, pins_types)

    # Special case 1: MethodType im_func / im_self loads from inlining._splice_profiled_call
    if (
            owner_cls is types.MethodType and
            op.valid_offset == 0 and
            op.offset in (_METHOD_FUNC, _METHOD_SELF)
    ):
        add_val(FieldPlanCheck(
            register_obj(types.MethodType),
            '__func__' if op.offset == _METHOD_FUNC else '__self__',
            'method_field',
            op.offset,
            0,
        ))
        return

    # Special case 2: CellType `ob_ref` load (`LOAD_DEREF` top-level or spliced `_load_free` on `Const(cell)`)
    sci_lf = _state_code_and_instr(code, op)
    if (
        op.valid_offset == 0 and
        op.offset == _OBJ.cell_ref_offset and
        (
            owner_cls is _CELL_TYPE or
            (sci_lf is not None and sci_lf[1].opinfo.name in ('LOAD_DEREF', 'LOAD_CLASSDEREF'))
        )
    ):
        add_val(FieldPlanCheck(register_obj(_CELL_TYPE), 'cell_contents', 'cell_field', op.offset, 0))
        return

    # Determine attr name: explicit `op.attr` / `op.cold_attr`, or `LOAD_ATTR` co_names, or `own_value` `LOAD_CONST`.
    _validate_field_read_common(
        op,
        op.offset,
        op.valid_offset,
        op.attr,
        op.cold_attr,
        op.has_default,
        def_ref,
        code,
        owner_cls,
        graph_names,
        register_obj,
        add_pin,
        add_val,
        err_prefix='load_field',
    )


def _validate_field_read_common(
        op: Op,
        offset: int,
        valid_offset: int,
        attr: str,
        cold_attr: str,
        has_default: bool,
        def_ref: ObjRef | None,
        code: types.CodeType,
        owner_cls: type | None,
        graph_names: ta.Sequence[str],
        register_obj: ta.Callable[..., ObjRef],
        add_pin: ta.Callable[[ObjRef], None],
        add_val: ta.Callable[[ValidationRecord], None],
        *,
        err_prefix: str,
) -> None:  # noqa: C901, PLR0912
    attr_name = attr or cold_attr
    is_own_value = False
    sci = _state_code_and_instr(code, op)
    if not attr_name and sci is not None:
        sc, instr = sci
        if instr.opinfo.name == 'LOAD_ATTR' and (instr.oparg >> 1) < len(sc.co_names):
            cand_name = sc.co_names[instr.oparg >> 1]
            if cand_name == '__dict__':
                is_own_value = True
                from ...bytecode.codeattrs import code_instructions  # noqa: PLC0415

                ins_list = list(code_instructions(sc))
                for idx, di in enumerate(ins_list):
                    if di.offset == instr.offset and idx + 1 < len(ins_list):
                        nxt = ins_list[idx + 1]
                        if nxt.opname == 'LOAD_CONST' and type(nxt.argval) is str:
                            attr_name = nxt.argval
                        break
            else:
                attr_name = cand_name

    if owner_cls is None:
        raise UncacheableError(f'{err_prefix}_no_owner', f'attr={attr_name!r} +{offset}')

    cls_ref = register_obj(owner_cls)
    add_pin(cls_ref)

    # Candidate names: exact `attr_name` first if known, then unique bijection match by `(offset, valid_offset)`
    # across candidate attrs (handles spliced `@property` bodies where `instr` is the outer property `LOAD_ATTR`!).
    cands: list[str] = []
    if attr_name:
        cands.append(attr_name)

    for cn in _cls_candidate_attrs(owner_cls, graph_names):
        if cn != attr_name:
            cands.append(cn)

    if issubclass(owner_cls, property) and 'fget' not in cands:
        cands.insert(0, 'fget')

    for cname in cands:
        iname = sys.intern(cname)
        if is_own_value:
            po = _rt.plan_own_value(owner_cls, iname)
            if po is not None and po[1] == offset and po[2] == valid_offset:
                add_val(FieldPlanCheck(cls_ref, cname, 'own_value', offset, valid_offset))
                return

        if valid_offset > 0:
            pi = _rt.plan_instance_attr(owner_cls, iname)
            if pi is not None and pi[1] == offset and pi[2] == valid_offset:
                add_val(FieldPlanCheck(
                    cls_ref, cname, 'instance', offset, valid_offset,
                    has_default=has_default, default=def_ref,
                ))
                return

            po = _rt.plan_own_value(owner_cls, iname)
            if po is not None and po[1] == offset and po[2] == valid_offset:
                add_val(FieldPlanCheck(cls_ref, cname, 'own_value', offset, valid_offset))
                return
        else:
            ps = _rt.plan_slot_attr(owner_cls, iname)
            if ps is not None and ps[1] == offset:
                add_val(FieldPlanCheck(cls_ref, cname, 'slot', offset, 0))
                return

    raise UncacheableError(f'{err_prefix}_plan_mismatch', f'{owner_cls}.{attr_name!r} +{offset}/{valid_offset}')


##
# RelocatingLowerer (subclasses Lowerer cleanly with zero rule duplication)


def _tag_inst_versions(inst: Inst, ver_map: ta.Mapping[int, PatchSlot], op: Op) -> Inst:
    """Replace 32-bit version `MirConst` operands emitted by `op` with `RelocConst(val, slot, is_u32=True)`."""

    if isinstance(inst, Cmp) and inst.op in ('ceqw', 'cnew') and isinstance(inst.rhs, MirConst):
        slot = ver_map.get(inst.rhs.value)
        if slot is not None:
            return dc.replace(inst, rhs=RelocConst(inst.rhs.value, slot, is_u32=True))

    elif isinstance(inst, MirCall) and isinstance(op, StoreField):
        # `StoreField` passes `(Ty.W, MirConst(op.version))` as arg 2 to `paal_store_attr_*`.
        new_args: list[Arg] | None = None
        for idx, a in enumerate(inst.args):
            if a.ty is Ty.W and isinstance(a.val, MirConst) and a.val.value in ver_map:
                if new_args is None:
                    new_args = list(inst.args)
                new_args[idx] = Arg(Ty.W, RelocConst(a.val.value, ver_map[a.val.value], is_u32=True))

        if new_args is not None:
            return dc.replace(inst, args=tuple(new_args))

    return inst


class RelocatingLowerer(Lowerer):
    """Thin subclass of `Lowerer` capturing `site_words`, `IntToFloat` floats, and per-op version provenance."""

    @property
    def relocating(self) -> bool:
        return True

    def __init__(self, *args: ta.Any, analysis: _Analysis, **kwargs: ta.Any) -> None:
        self._analysis = analysis
        self.site_word_specs: list[SiteWordsSpec] = []
        self.subtype_table_specs: list[SubtypeTableSpec] = []
        self._watched_globals_specs: list[DepGlobalSpec] = []
        self._watched_types_specs: list[DepTypeSpec] = []
        self._watched_funcs_specs: list[DepFuncSpec] = []
        self._body_cell_specs: list[BodyCellSpec] = []
        super().__init__(*args, **kwargs)
        self._capture_post_init_structures()

    def _capture_post_init_structures(self) -> None:
        an = self._analysis

        # Capture DepSet watched globals/types/funcs & register DepSet address.
        if self.deps.has_deps:
            daddr = self.deps.addr
            an.addr_map[daddr] = DepSetSlot(0)
            for blk in self._graph.reachable():
                for op in blk.ops:
                    if op not in self._watched_ops:
                        continue

                    if isinstance(op, GuardGlobal):
                        gref = an.sym.symbolize(op.globals)
                        bref = an.sym.symbolize(op.builtins)
                        oref = an.sym.symbolize(op.obj)
                        spec = DepGlobalSpec(gref, bref, op.global_name, oref)
                        if spec not in self._watched_globals_specs:
                            self._watched_globals_specs.append(spec)

                    elif isinstance(op, GuardClassVersion):
                        cls_obj = op.args[0].obj if (op.args and isinstance(op.args[0], Const)) else None
                        if cls_obj is None:
                            raise UncacheableError('dep_type_no_cls')
                        cref = an.sym.symbolize(cls_obj)
                        tspec = DepTypeSpec(cref)
                        if tspec not in self._watched_types_specs:
                            self._watched_types_specs.append(tspec)

                    elif isinstance(op, GuardFunction):
                        fref = an.sym.symbolize(op.func)
                        fspec = DepFuncSpec(fref, op.own)
                        if fspec not in self._watched_funcs_specs:
                            self._watched_funcs_specs.append(fspec)

                    elif isinstance(op, CallKnown) and op.args and isinstance(op.args[0], Const):
                        fref = an.sym.symbolize(op.args[0].obj)
                        fspec = DepFuncSpec(fref, own=True)
                        if fspec not in self._watched_funcs_specs:
                            self._watched_funcs_specs.append(fspec)

        # Capture body_cells (`GlobalCacheCells`) in exact allocation order!
        if self.body_cells is not None:
            order = self._graph.reachable()
            cell_guards = [
                op for blk in order for op in blk.ops
                if isinstance(op, (GuardGlobal, ReadGlobal)) and op not in self._watched_ops
            ]
            for idx, guard in enumerate(cell_guards):
                caddr = self._body_cell[guard]
                an.addr_map[caddr] = BodyCellSlot(idx, addend=0)
                an.addr_map[caddr + _WATCHED_WORD] = BodyCellSlot(idx, addend=_WATCHED_WORD)
                gref = an.sym.symbolize(guard.globals)
                bref = an.sym.symbolize(guard.builtins)
                if isinstance(guard, GuardGlobal):
                    oref = an.sym.symbolize(guard.obj)
                    self._body_cell_specs.append(BodyCellSpec(gref, bref, guard.global_name, True, oref))
                else:
                    self._body_cell_specs.append(BodyCellSpec(gref, bref, guard.global_name, False, None))

    def site_words(self, count: int = 1, initial: int = 0) -> int:
        idx = len(self.site_word_specs)
        addr = super().site_words(count, initial)
        self.site_word_specs.append(SiteWordsSpec(count, initial))
        for k in range(count):
            self._analysis.addr_map[addr + 8 * k] = SiteWordsSlot(idx, addend=8 * k)
        return addr

    def subtype_table(self, op: GuardVersionSet) -> int:
        key = (
            id(op.base),
            op.attr,
            op.kind,
            op.offset,
            op.member_kind,
            id(op.method_func),
            op.mask,
            op.extra_checks,
        )
        existing = self._subtype_tables.get(key)
        if existing is not None:
            return existing
        addr = super().subtype_table(op)
        an = self._analysis
        base_ref = an.sym.symbolize(op.base)
        method_ref = an.sym.symbolize(op.method_func) if op.method_func is not None else None
        idx = len(self.subtype_table_specs)
        self.subtype_table_specs.append(SubtypeTableSpec(
            base_ref=base_ref,
            attr=op.attr,
            kind=op.kind,
            offset=op.offset,
            member_kind=op.member_kind,
            method_ref=method_ref,
            mask=op.mask,
            extra_checks=op.extra_checks,
        ))
        an.addr_map[addr] = SubtypeTableSlot(idx)
        return addr

    def _op(self, op: Op) -> None:
        pins_before = len(self._graph.pins)
        ver_map = self._analysis.op_version_slots.get(id(op))
        blk_before = len(self._b.fn.blocks) - 1
        inst_before = len(self._b.fn.blocks[blk_before].insts)
        super()._op(op)

        # Capture newly pinned float from `IntToFloat(ConstInt(v))`.
        if isinstance(op, IntToFloat) and len(self._graph.pins) > pins_before:
            for new_p in self._graph.pins[pins_before:]:
                if type(new_p) is float:
                    bits = int.from_bytes(struct.pack('<d', new_p), 'little')
                    self._analysis.addr_map[id(new_p) + _FLOAT['fval_offset']] = FloatBitsSlot(bits)

        # Tag version immediates emitted by this exact op!
        if ver_map:
            blocks = self._b.fn.blocks
            for bi in range(blk_before, len(blocks)):
                blk = blocks[bi]
                start = inst_before if bi == blk_before else 0
                for ii in range(start, len(blk.insts)):
                    blk.insts[ii] = _tag_inst_versions(blk.insts[ii], ver_map, op)


##
# Post-legalize MIR -> $__pt rewriter + Fail-Closed Constant Auditor


def _lookup_slot(val: MirValue, addr_map: ta.Mapping[int, PatchSlot]) -> tuple[PatchSlot, bool] | None:
    if isinstance(val, RelocConst):
        return (val.slot, val.is_u32)

    if isinstance(val, MirConst):
        slot = addr_map.get(val.value)
        if slot is not None:
            return (slot, False)

    return None


def _rewrite_mir_with_patch_table(
        fn: MirFunction,
        addr_map: ta.Mapping[int, PatchSlot],
        extra_safe_imms: ta.AbstractSet[int],
) -> tuple[MirFunction, tuple[PatchSlot, ...]]:  # noqa: C901, PLR0912, PLR0915
    """
    Replace every relocated `MirConst` / `RelocConst` in `fn` with a load from `.rodata` symbol `$__pt`,
    then run the fail-closed constant auditor over every remaining `MirConst`.
    """

    if asan_addrs() is not None:
        fn = instrument_asan(fn)

    slots: list[PatchSlot] = []
    slot_to_idx: dict[PatchSlot, int] = {}

    def intern_slot(slot: PatchSlot) -> int:
        idx = slot_to_idx.get(slot)
        if idx is None:
            idx = len(slots)
            slots.append(slot)
            slot_to_idx[slot] = idx

        return idx

    tmp_n = 0

    def new_tmp(prefix: str = 'pt') -> Temp:
        nonlocal tmp_n
        tmp_n += 1
        return Temp(f'{prefix}{tmp_n}')

    # Pre-collect Phi incoming constants that need materialization in their predecessor blocks.
    pred_inserts: dict[str, list[tuple[PatchSlot, bool, Temp]]] = {}
    phi_rewrites: dict[int, tuple[tuple[str, MirValue], ...]] = {}

    for blk in fn.blocks:
        for inst in blk.insts:
            if not isinstance(inst, MirPhi):
                continue
            changed = False
            new_inc: list[tuple[str, MirValue]] = []
            for plbl, pval in inst.incoming:
                found = _lookup_slot(pval, addr_map)
                if found is not None:
                    slot, is_u32 = found
                    intern_slot(slot)
                    t = new_tmp('ptp')
                    pred_inserts.setdefault(plbl, []).append((slot, is_u32, t))
                    new_inc.append((plbl, t))
                    changed = True
                else:
                    new_inc.append((plbl, pval))

            if changed:
                phi_rewrites[id(inst)] = tuple(new_inc)

    def emit_load(out_insts: list[Inst], slot: PatchSlot, is_u32: bool, dst: Temp | None = None) -> Temp:
        idx = intern_slot(slot)
        off = idx * 8
        addr_val: MirValue
        if off == 0:
            addr_val = _PatchSym()
        else:
            p = new_tmp('pta')
            out_insts.append(Add(p, Ty.L, _PatchSym(), MirConst(off)))
            addr_val = p

        d = dst if dst is not None else new_tmp('ptv')
        if is_u32:
            out_insts.append(Load(d, Ty.W, addr_val, op='loaduw'))
        else:
            out_insts.append(Load(d, Ty.L, addr_val, op=None))

        return d

    # Optional loop-invariant `$__pt` hoisting: because `$__pt` is immutable `.rodata`, loads used inside hot
    # `blk.loop` blocks can be hoisted once into `fn.blocks[0]` (strictly dominating every block, placed after all
    # leading `Alloc`s so QBE's entry-block alloc invariant is preserved!).
    hoisted: dict[tuple[int, bool], Temp] = {}
    hoist_insts: list[Inst] = []
    if HOIST_LOOP_PT_LIMIT > 0 and fn.blocks:
        loop_uses: dict[tuple[PatchSlot, bool], int] = {}

        def _count_v(v: MirValue) -> None:
            found = _lookup_slot(v, addr_map)
            if found is not None:
                loop_uses[found] = loop_uses.get(found, 0) + 1

        for blk in fn.blocks:
            if not blk.loop or blk.cold:
                continue

            for inst in blk.insts:
                if isinstance(inst, Copy):
                    _count_v(inst.src)

                elif isinstance(inst, (Bin, Cmp)):
                    _count_v(inst.lhs)
                    _count_v(inst.rhs)

                elif isinstance(inst, Load):
                    _count_v(inst.addr)

                elif isinstance(inst, Store):
                    _count_v(inst.val)
                    _count_v(inst.addr)

                elif isinstance(inst, Conv):
                    _count_v(inst.src)

                elif isinstance(inst, MirCall):
                    _count_v(inst.fn)
                    for a in inst.args:
                        _count_v(a.val)

        if loop_uses:
            ranked = sorted(loop_uses.items(), key=lambda kv: -kv[1])[:HOIST_LOOP_PT_LIMIT]
            for (slot, is_u32), _cnt in ranked:
                idx = intern_slot(slot)
                t = emit_load(hoist_insts, slot, is_u32, dst=new_tmp('pth'))
                hoisted[(idx, is_u32)] = t

    new_blocks: list[MirBlock] = []
    for b_idx, blk in enumerate(fn.blocks):
        out_insts: list[Inst] = []
        # Per-block CSE of loaded `$__pt` slots (seeded with entry-hoisted loop-invariant slots!).
        blk_cache: dict[tuple[int, bool], Temp] = dict(hoisted) if b_idx > 0 else {}
        hoist_inserted = (b_idx != 0) or not hoist_insts

        def materialize(v: MirValue) -> MirValue:
            found = _lookup_slot(v, addr_map)
            if found is None:
                return v
            slot, is_u32 = found
            idx = intern_slot(slot)
            key = (idx, is_u32)
            cached = blk_cache.get(key)
            if cached is not None:
                return cached
            t = emit_load(out_insts, slot, is_u32)
            blk_cache[key] = t
            return t

        for inst in blk.insts:
            if not hoist_inserted and not isinstance(inst, Alloc):
                out_insts.extend(hoist_insts)
                blk_cache.update(hoisted)
                hoist_inserted = True

            if isinstance(inst, MirPhi):
                if id(inst) in phi_rewrites:
                    out_insts.append(dc.replace(inst, incoming=phi_rewrites[id(inst)]))
                else:
                    out_insts.append(inst)

            elif isinstance(inst, Copy):
                src = materialize(inst.src)
                out_insts.append(dc.replace(inst, src=src) if src is not inst.src else inst)

            elif isinstance(inst, (Bin, Cmp)):
                lhs = materialize(inst.lhs)
                rhs = materialize(inst.rhs)
                out_insts.append(
                    dc.replace(inst, lhs=lhs, rhs=rhs) if (lhs is not inst.lhs or rhs is not inst.rhs) else inst,
                )

            elif isinstance(inst, Load):
                addr = materialize(inst.addr)
                out_insts.append(dc.replace(inst, addr=addr) if addr is not inst.addr else inst)

            elif isinstance(inst, Store):
                val = materialize(inst.val)
                addr = materialize(inst.addr)
                out_insts.append(
                    dc.replace(inst, val=val, addr=addr) if (val is not inst.val or addr is not inst.addr) else inst,
                )

            elif isinstance(inst, CasB):
                addr = materialize(inst.addr)
                packed = materialize(inst.packed)
                out_insts.append(
                    dc.replace(inst, addr=addr, packed=packed)
                    if (addr is not inst.addr or packed is not inst.packed) else inst,
                )

            elif isinstance(inst, Conv):
                src = materialize(inst.src)
                out_insts.append(dc.replace(inst, src=src) if src is not inst.src else inst)

            elif isinstance(inst, MirCall):
                fn_v = materialize(inst.fn)
                new_args = tuple(Arg(a.ty, materialize(a.val)) for a in inst.args)
                out_insts.append(dc.replace(inst, fn=fn_v, args=new_args))

            elif isinstance(inst, ColdCall):
                h_slot = addr_map.get(inst.handler)
                if h_slot is None:
                    raise UncacheableError('coldmap_unknown_handler', f'{inst.handler:#x}')
                h_idx = intern_slot(h_slot)
                if inst.ctx == DEOPT_TABLE_PLACEHOLDER:
                    c_slot: PatchSlot = DeoptTableSlot()
                else:
                    found_c = addr_map.get(inst.ctx)
                    if found_c is None:
                        raise UncacheableError('coldmap_unknown_ctx', f'{inst.ctx:#x}')
                    c_slot = found_c
                c_idx = intern_slot(c_slot)
                new_vals = tuple(materialize(v) for v in inst.vals)
                out_insts.append(dc.replace(
                    inst,
                    handler=0,
                    ctx=0,
                    vals=new_vals,
                    handler_sym=_PT_SYM,
                    handler_off=8 * h_idx,
                    handler_indirect=True,
                    ctx_sym=_PT_SYM,
                    ctx_off=8 * c_idx,
                    ctx_indirect=True,
                ))

            else:
                out_insts.append(inst)

        # If entry block had only Alloc instructions, insert hoisted loads before terminator.
        if not hoist_inserted:
            out_insts.extend(hoist_insts)
            blk_cache.update(hoisted)
            hoist_inserted = True

        # Materialize any Phi incoming constants targeting successor blocks from this block.
        for slot, is_u32, dst_t in pred_inserts.get(blk.label, ()):
            idx = intern_slot(slot)
            key = (idx, is_u32)
            cached = blk_cache.get(key)
            if cached is not None:
                out_insts.append(Copy(dst_t, Ty.W if is_u32 else Ty.L, cached))
            else:
                emit_load(out_insts, slot, is_u32, dst=dst_t)
                blk_cache[key] = dst_t

        # Rewrite terminator operands if needed (e.g., Ret(DEOPT_SENTINEL) or Ret(small_int_addr)!).
        term = blk.term
        if isinstance(term, Ret) and term.value is not None:
            rv = materialize(term.value)
            if rv is not term.value:
                term = Ret(rv)

        elif isinstance(term, Jnz):
            cv = materialize(term.cond)
            if cv is not term.cond:
                term = dc.replace(term, cond=cv)

        elif isinstance(term, ColdExit):
            h_slot = addr_map.get(term.handler)
            if h_slot is None:
                raise UncacheableError('coldmap_unknown_handler', f'{term.handler:#x}')
            h_idx = intern_slot(h_slot)
            if term.ctx == DEOPT_TABLE_PLACEHOLDER:
                c_slot_t: PatchSlot = DeoptTableSlot()
            else:
                found_ct = addr_map.get(term.ctx)
                if found_ct is None:
                    raise UncacheableError('coldmap_unknown_ctx', f'{term.ctx:#x}')
                c_slot_t = found_ct
            c_idx = intern_slot(c_slot_t)
            new_vals_t = tuple(materialize(v) for v in term.vals)
            term = dc.replace(
                term,
                handler=0,
                ctx=0,
                vals=new_vals_t,
                handler_sym=_PT_SYM,
                handler_off=8 * h_idx,
                handler_indirect=True,
                ctx_sym=_PT_SYM,
                ctx_off=8 * c_idx,
                ctx_indirect=True,
            )

        nb = MirBlock(blk.label, insts=out_insts, term=term, cold=blk.cold, loop=blk.loop)
        new_blocks.append(nb)

    new_fn = MirFunction(fn.name, fn.ret, list(fn.params), new_blocks, meta=dict(fn.meta))
    _audit_surviving_constants(new_fn, extra_safe_imms, tuple(slots))
    return new_fn, tuple(slots)


def _audit_surviving_constants(
        fn: MirFunction,
        extra_safe_imms: ta.AbstractSet[int],
        slots: tuple[PatchSlot, ...],
) -> None:  # noqa: C901
    """
    Fail-closed security & soundness check: verify NO unrelocated Process-1 pointer or unknown large immediate
    survived rewriting into the final MIR!
    """

    maps = _read_proc_maps()
    safe = _KNOWN_SAFE_IMMS | extra_safe_imms

    # Track temps loaded from `HelperSlot('paal_hir_push_callee')` and `HelperSlot('paal_hir_frameless_push_deopt')`
    # so we can surgically recognize their packed 64-bit `shape` bitfield arguments while STILL forbidding any value
    # inside `/proc/self/maps`!
    push_callee_slots = {
        idx for idx, s in enumerate(slots)
        if isinstance(s, HelperSlot) and s.name == 'paal_hir_push_callee'
    }
    fl_push_slots = {
        idx for idx, s in enumerate(slots)
        if isinstance(s, HelperSlot) and s.name == 'paal_hir_frameless_push_deopt'
    }
    push_callee_temps: set[str] = set()
    fl_push_temps: set[str] = set()
    if push_callee_slots or fl_push_slots:
        for blk in fn.blocks:
            addr_slot: dict[str, int] = {}
            for inst in blk.insts:
                if isinstance(inst, Add) and isinstance(inst.lhs, _PatchSym) and isinstance(inst.rhs, MirConst):
                    addr_slot[inst.dst.name] = inst.rhs.value // 8

                elif isinstance(inst, Load):
                    sidx = 0 if isinstance(inst.addr, _PatchSym) else (
                        addr_slot.get(inst.addr.name, -1) if isinstance(inst.addr, Temp) else -1
                    )
                    if sidx in push_callee_slots:
                        push_callee_temps.add(inst.dst.name)
                    if sidx in fl_push_slots:
                        fl_push_temps.add(inst.dst.name)

                elif isinstance(inst, Copy) and isinstance(inst.src, Temp):
                    if inst.src.name in push_callee_temps:
                        push_callee_temps.add(inst.dst.name)
                    if inst.src.name in fl_push_temps:
                        fl_push_temps.add(inst.dst.name)

    def check_val(v: MirValue, where: str, *, allow_packed_shape: bool = False) -> None:
        if isinstance(v, RelocConst):
            raise UncacheableError('unrewritten_reloc_const', f'{v} in {where}')
        if not isinstance(v, MirConst):
            return
        val = v.value
        if _in_mapped_memory(val, maps):
            raise UncacheableError('leaked_process_address', f'{val:#x} in {where}')
        if allow_packed_shape:
            return

        if abs(val) > 0x10000 and val not in safe:
            # Allow build-constant bool delta (`id(True) - id(False)`) explicitly verified by epoch.
            if val == (id(True) - id(False)):
                return
            raise UncacheableError('unaccounted_large_immediate', f'{val:#x} ({val}) in {where}')

    for blk in fn.blocks:
        for inst in blk.insts:
            if isinstance(inst, Copy):
                check_val(inst.src, f'{blk.label}:Copy')

            elif isinstance(inst, (Bin, Cmp)):
                # Skip `$__pt + 8*i` offsets generated by our own rewriter!
                if not isinstance(inst.lhs, _PatchSym):
                    check_val(inst.lhs, f'{blk.label}:{type(inst).__name__}.lhs')
                    check_val(inst.rhs, f'{blk.label}:{type(inst).__name__}.rhs')

            elif isinstance(inst, Load):
                check_val(inst.addr, f'{blk.label}:Load')

            elif isinstance(inst, Store):
                check_val(inst.val, f'{blk.label}:Store.val')
                check_val(inst.addr, f'{blk.label}:Store.addr')

            elif isinstance(inst, CasB):
                check_val(inst.addr, f'{blk.label}:CasB.addr')
                check_val(inst.packed, f'{blk.label}:CasB.packed')

            elif isinstance(inst, Conv):
                check_val(inst.src, f'{blk.label}:Conv')

            elif isinstance(inst, MirCall):
                check_val(inst.fn, f'{blk.label}:Call.fn')
                is_push_callee = isinstance(inst.fn, Temp) and inst.fn.name in push_callee_temps
                is_fl_push = isinstance(inst.fn, Temp) and inst.fn.name in fl_push_temps
                for aidx, a in enumerate(inst.args):
                    check_val(
                        a.val,
                        f'{blk.label}:Call.arg',
                        allow_packed_shape=((is_push_callee and aidx == 4) or (is_fl_push and aidx == 3)),
                    )

            elif isinstance(inst, MirPhi):
                for _, pv in inst.incoming:
                    check_val(pv, f'{blk.label}:Phi')

            elif isinstance(inst, ColdCall):
                if not (inst.handler_sym == _PT_SYM and inst.handler_indirect and inst.handler == 0):
                    check_val(MirConst(inst.handler), f'{blk.label}:ColdCall.handler')
                if not (inst.ctx_sym == _PT_SYM and inst.ctx_indirect and inst.ctx == 0):
                    check_val(MirConst(inst.ctx), f'{blk.label}:ColdCall.ctx')
                for v in inst.vals:
                    check_val(v, f'{blk.label}:ColdCall.val')

        term = blk.term
        if isinstance(term, Ret) and term.value is not None:
            check_val(term.value, f'{blk.label}:Ret')

        elif isinstance(term, Jnz):
            check_val(term.cond, f'{blk.label}:Jnz')

        elif isinstance(term, ColdExit):
            if not (term.handler_sym == _PT_SYM and term.handler_indirect and term.handler == 0):
                check_val(MirConst(term.handler), f'{blk.label}:ColdExit.handler')
            if not (term.ctx_sym == _PT_SYM and term.ctx_indirect and term.ctx == 0):
                check_val(MirConst(term.ctx), f'{blk.label}:ColdExit.ctx')
            for v in term.vals:
                check_val(v, f'{blk.label}:ColdExit.val')


##
# Render rewritten MIR to QBE IL records + compile/link with QBE & ASM


_CLS: ta.Mapping[Ty, _qbe_il.Cls] = {
    Ty.W: _qbe_il.Cls.W,
    Ty.L: _qbe_il.Cls.L,
    Ty.S: _qbe_il.Cls.S,
    Ty.D: _qbe_il.Cls.D,
}
_LOAD_OPS: ta.Mapping[Ty, O] = {ty: _qbe_il.MNEMONICS[f'load{ty.value}'] for ty in Ty}
_STORE_OPS: ta.Mapping[Ty, O] = {ty: _qbe_il.MNEMONICS[f'store{ty.value}'] for ty in Ty}

_ASM_ARCHES = {
    'arm64': Arch.ARM64,
    'amd64': Arch.AMD64,
}


def _make_qbe_target(arch: str) -> ta.Any:
    if arch == 'amd64':
        from ...qbe.amd64 import targ as amd64_targ  # noqa: PLC0415

        return amd64_targ.t_amd64_sysv()

    if arch == 'arm64':
        from ...qbe.arm64 import targ as arm64_targ  # noqa: PLC0415

        return arm64_targ.t_arm64()

    raise UncacheableError('unsupported_arch', arch)


def _render_reloc_records(fn: MirFunction, n_slots: int) -> list[_qbe_il.Record]:
    """Render `fn` (containing `_PatchSym`) plus `.rodata` `$__pt` data definition to QBE IL records."""

    cold = {b.label for b in fn.blocks if b.cold}
    out: list[_qbe_il.Record] = []
    temps: dict[str, _qbe_il.Temp] = {}
    ints: dict[int, _qbe_il.Int] = {}
    pt_global = _qbe_il.Global(_PT_SYM)

    def get_int(v: int) -> _qbe_il.Int:
        c = ints.get(v)
        if c is None:
            c = ints[v] = _qbe_il.Int(wrap64(v))
        return c

    def get_val(v: MirValue) -> _qbe_il.Operand:
        if isinstance(v, Temp):
            t = temps.get(v.name)
            if t is None:
                t = temps[v.name] = _qbe_il.Temp(v.name)
            return t

        if isinstance(v, _PatchSym):
            return pt_global
        if isinstance(v, MirConst):
            return get_int(v.value)
        raise TypeError(v)

    def bname(lbl: str) -> str:
        return block_name(lbl, cold)

    def cold_target(addr: int, sym: str | None, off: int, indirect: bool) -> _qbe_il.ColdTarget:
        if sym is not None:
            return _qbe_il.ColdTarget(_qbe_il.SymRef(sym, off), indirect=indirect)
        return _qbe_il.ColdTarget(get_int(addr), indirect=False)

    params = tuple(_qbe_il.Param(_CLS[p.ty], p.temp.name) for p in fn.params)
    out.append(_qbe_il.FuncBegin(fn.name, _CLS[fn.ret] if fn.ret is not None else None, params))
    for blk in mir_layout(fn):
        term = check.not_none(blk.term)
        out.append(_qbe_il.Label(bname(blk.label)))
        for inst in blk.insts:
            if isinstance(inst, Comment):
                out.append(_qbe_il.Comment(comment_text(inst.text).strip()))

            elif isinstance(inst, Macro):
                raise TypeError(f'unexpanded macro {type(inst).__name__}')

            elif isinstance(inst, Copy):
                out.append(_qbe_il.Ins(O.copy, (get_val(inst.src),), _qbe_il.Def(inst.dst.name, _CLS[inst.ty])))

            elif isinstance(inst, MirPhi):
                out.append(_qbe_il.Phi(
                    _qbe_il.Def(inst.dst.name, _CLS[inst.ty]),
                    tuple((bname(lbl), get_val(v)) for lbl, v in inst.incoming),
                ))

            elif isinstance(inst, (Bin, Cmp)):
                out.append(_qbe_il.Ins(
                    _qbe_il.MNEMONICS[inst.op],
                    (get_val(inst.lhs), get_val(inst.rhs)),
                    _qbe_il.Def(inst.dst.name, _CLS[inst.ty]),
                ))

            elif isinstance(inst, Load):
                op = _qbe_il.MNEMONICS[inst.op] if inst.op is not None else _LOAD_OPS[inst.ty]
                out.append(_qbe_il.Ins(op, (get_val(inst.addr),), _qbe_il.Def(inst.dst.name, _CLS[inst.ty])))

            elif isinstance(inst, Store):
                op = _qbe_il.MNEMONICS[inst.op] if inst.op is not None else _STORE_OPS[inst.ty]
                out.append(_qbe_il.Ins(op, (get_val(inst.val), get_val(inst.addr))))

            elif isinstance(inst, CasB):
                out.append(_qbe_il.Ins(
                    O.casb,
                    (get_val(inst.addr), get_val(inst.packed)),
                    _qbe_il.Def(inst.dst.name, _qbe_il.Cls.W),
                ))

            elif isinstance(inst, Alloc):
                out.append(_qbe_il.Ins(O.alloc8, (get_int(inst.size),), _qbe_il.Def(inst.dst.name, _qbe_il.Cls.L)))

            elif isinstance(inst, Conv):
                out.append(_qbe_il.Ins(
                    _qbe_il.MNEMONICS[inst.op],
                    (get_val(inst.src),),
                    _qbe_il.Def(inst.dst.name, _CLS[inst.ty]),
                ))

            elif isinstance(inst, MirCall):
                args = tuple(_qbe_il.Arg(_CLS[a.ty], get_val(a.val)) for a in inst.args)
                dst = _qbe_il.Def(inst.dst.name, _CLS[check.not_none(inst.ty)]) if inst.dst is not None else None
                out.append(_qbe_il.Call(get_val(inst.fn), args, dst))

            elif isinstance(inst, ColdCall):
                h_t = cold_target(inst.handler, inst.handler_sym, inst.handler_off, inst.handler_indirect)
                c_t = cold_target(inst.ctx, inst.ctx_sym, inst.ctx_off, inst.ctx_indirect)
                dst_cm = _qbe_il.Def(inst.dst.name, _qbe_il.Cls.L) if inst.dst is not None else None
                out.append(_qbe_il.ColdMap(
                    inst.site_id, h_t, c_t, tuple(get_val(v) for v in inst.vals), is_ret=False, dst=dst_cm,
                ))

            else:
                raise TypeError(inst)

        if isinstance(term, Jmp):
            out.append(_qbe_il.Jmp(bname(term.target)))

        elif isinstance(term, Jnz):
            out.append(_qbe_il.Jnz(get_val(term.cond), bname(term.if_true), bname(term.if_false)))

        elif isinstance(term, Ret):
            out.append(_qbe_il.Ret(None if term.value is None else get_val(term.value)))

        elif isinstance(term, ColdExit):
            h_t = cold_target(term.handler, term.handler_sym, term.handler_off, term.handler_indirect)
            c_t = cold_target(term.ctx, term.ctx_sym, term.ctx_off, term.ctx_indirect)
            out.append(_qbe_il.ColdMap(
                term.site_id, h_t, c_t, tuple(get_val(v) for v in term.vals), is_ret=True, dst=None,
            ))

        else:
            raise TypeError(term)

    out.append(_qbe_il.FuncEnd())

    if n_slots > 0:
        out.append(_qbe_il.DataBegin(
            name=_PT_SYM,
            align=8,
            linkage=_qbe_il.Linkage(section='".rodata"'),
        ))
        out.append(_qbe_il.DataItem(_qbe_il.Size.Z, _qbe_il.Int(8 * n_slots)))
        out.append(_qbe_il.DataEnd())

    return out


def _assemble_relocatable(
        fn: MirFunction,
        n_slots: int,
        arch: str,
        *,
        worker: ta.Any = None,
        stackmaps_out: dict[int, tuple[StackMapLoc, ...]] | None = None,
) -> tuple[bytes, int, tuple[Arm64RelocSpec, ...]]:
    """
    Compile `fn` + `$__pt` through QBE & ASM into `(text_bytes, pt_offset, arm64_relocs)`.
    - On `amd64`: links at `base=0`, returning 100% PIC `text_bytes` (padded up to `pt_offset`), `arm64_relocs=()`.
    - On `arm64`: returns raw `.text` (padded up to `pt_offset`) + `Arm64RelocSpec`s targeting `'__pt'`.
    When `worker` (a `RelocWorkerClient` or `RelocWorkerPool`) is supplied, QBE+ASM runs in an isolated subprocess
    (falling back in-process on any pipe error).
    """

    records = _render_reloc_records(fn, n_slots)
    if worker is not None:
        cm = worker.lease() if hasattr(worker, 'lease') else contextlib.nullcontext(worker)
        with cm as cli:
            if hasattr(cli, 'run_records'):
                wres = cli.run_records(records, fn.name, n_slots, arch, stackmaps_out=stackmaps_out)
            else:
                il_text = _qbe_il.render(records)
                wres = cli.run(il_text, fn.name, n_slots, arch, stackmaps_out=stackmaps_out)
        if wres is not None:
            return wres

    ctx = _qbe_util.Context()
    _qbe_util.set_target(ctx, _make_qbe_target(arch))
    ctx.options['ssa_input'] = True
    ctx.options['comments'] = False
    ctx.options['textonly'] = True
    ctx.options['trusted_ir'] = True
    out = AsmOut(_ASM_ARCHES[arch])
    _qbe_driver.Driver(ctx, None, asm=out).build(records, '<paal-cache>')
    mod = out.finish(ctx)
    if stackmaps_out is not None:
        stackmaps_out.update(out.stackmaps.get(fn.name, {}))

    sections = {s.kind: s for s in mod.sections}
    text_sec = sections.get(SectionKind.TEXT)
    if text_sec is None:
        raise UncacheableError('empty_text_section')
    fn_sym = mod.symbols.get(fn.name)
    if fn_sym is None or fn_sym.defn is None or getattr(fn_sym.defn, 'offset', -1) != 0:
        raise UncacheableError('nonzero_entry_offset', f'fn={fn.name}')

    if n_slots == 0:
        if text_sec.relocations:
            raise UncacheableError('unexpected_relocations', f'count={len(text_sec.relocations)}')
        return bytes(text_sec.data), len(text_sec.data), ()

    if arch == 'amd64':
        linked = link_module(Amd64Linker(), mod, base=0)
        pt_off = linked.symbols[_PT_SYM]
        if linked.symbols[fn.name] != 0:
            raise UncacheableError('amd64_nonzero_entry_offset')
        # Keep only `.text` + alignment pad up to `pt_off` (the zero-filled `.rodata` `$__pt` is materialized on load!).
        return linked.data[:pt_off], pt_off, ()

    if arch == 'arm64':
        pt_off = align_up(len(text_sec.data), 8)
        relocs: list[Arm64RelocSpec] = []
        for r in text_sec.relocations:
            if r.target != _PT_SYM:
                raise UncacheableError('arm64_unexpected_reloc_target', repr(r.target))
            relocs.append(Arm64RelocSpec(r.offset, r.kind.value, r.addend))

        pad = bytes(pt_off - len(text_sec.data))
        return bytes(text_sec.data) + pad, pt_off, tuple(relocs)

    raise UncacheableError('unsupported_arch', arch)


def _build_deopt_table_spec(
        deopt_table: DeoptTableBuilder,
        addr_map: ta.Mapping[int, PatchSlot],
        stackmaps: ta.Mapping[int, tuple[StackMapLoc, ...]],
) -> DeoptTableSpec | None:
    """Audit and serialize `deopt_table` into a relocatable `DeoptTableSpec` (fail-closed on any unknown address)."""

    if not deopt_table.has_sites:
        return None
    maps = _read_proc_maps()
    const_slots: list[PatchSlot] = []
    for ce in deopt_table.const_entries:
        if isinstance(ce.mir_const, RelocConst):
            const_slots.append(ce.mir_const.slot)
        elif ce.is_ptr:
            slot = addr_map.get(ce.value)
            if slot is None:
                raise UncacheableError('deopt_table_unknown_ptr', f'{ce.value:#x}')
            const_slots.append(slot)
        elif _in_mapped_memory(ce.value, maps):
            slot = addr_map.get(ce.value)
            if slot is None:
                raise UncacheableError('deopt_table_leaked_ptr', f'{ce.value:#x}')
            const_slots.append(slot)
        else:
            const_slots.append(RawU64Slot(ce.value))

    return DeoptTableSpec(
        const_slots=tuple(const_slots),
        n_sites=deopt_table.n_sites,
        n_locs=deopt_table.n_locs,
        sites_bytes=deopt_table.pack_sites_bytes(),
        locs_bytes=deopt_table.pack_locs_bytes(stackmaps),
        code_bytes=deopt_table.pack_code_bytes(),
    )


##
# Top-level compile_relocatable entrypoint


def compile_relocatable(
        code: types.CodeType,
        made: Inputs,
        *,
        target: Target | None = None,
        direct_entries: bool = True,
        settled: bool = True,
        use_deps: bool = True,
        entry_mode: str | None = None,
        reloc_worker: ta.Any = None,
        cache_store: ta.Any = None,
        read_only: bool = False,
) -> CachedArtifact:
    """
    Build a complete, self-validating, relocatable `CachedArtifact` for `code` and `made` (`Inputs`).
    Raises `UncacheableError` (fail-closed) if any object, layout, or constant cannot be safely relocated.
    """

    if made.recording is not None:
        raise UncacheableError('recording_not_cached', 'only settled/non-recording optimizing compiles are cached')

    tgt = target if target is not None else get_native_target()
    arch = tgt.arch
    emode = entry_mode if entry_mode is not None else (_rt.entry_mode() or 'eval_frame')

    graph = build_graph(code, made, direct_entries=direct_entries)
    try:
        helpers: SymbolTable
        if cache_store is not None and (target is None or target.arch == get_native_target().arch):
            from .stubs_cache import CachingSymbolTable  # noqa: PLC0415

            helpers = CachingSymbolTable(_rt.get_helper_addrs(), store=cache_store, target=tgt, read_only=read_only)
        else:
            helpers = SymbolTable(_rt.get_helper_addrs())

        if direct_entries:
            if target is None or target.arch == get_native_target().arch:
                entries = entry_stubs(helpers, tgt)
                helpers[CALL_KNOWN] = entries.known
                helpers[CALL_FOUND] = entries.found
                helpers[CALL_BOUND] = entries.bound
                helpers[CALL_VEC] = entries.vec
                helpers[FOR_ITER_STUB] = entries.for_iter
                helpers[SEND_STUB] = entries.send
            else:
                # Cross-arch compilation (e.g. compiling arm64 on an amd64 host): assign deterministic placeholder
                # non-colliding addresses for the 6 stubs so MIR rewriting maps them to HelperSlot(CALL_*).
                stub_base = 0x7FFF_EE00_0000
                for si, sname in enumerate((CALL_KNOWN, CALL_FOUND, CALL_BOUND, CALL_VEC, FOR_ITER_STUB, SEND_STUB)):
                    helpers[sname] = stub_base + si * 0x1000

        own_g = made.dicts[0] if made.dicts is not None else None
        own_b = made.dicts[1] if made.dicts is not None else None
        watch_dicts = made.site_plans.watch_dicts if made.site_plans is not None else None

        analysis = _analyze_graph(
            code,
            graph,
            helpers=helpers,
            own_globals=own_g,
            own_builtins=own_b,
            watch_dicts=watch_dicts,
            site_keep=made.site_plans.keepalive if made.site_plans is not None else (),
        )

        # Snapshot the pure pre-lowering addr_map so an optional secondary frameless lowerer starts with a clean
        # address map (independent `SiteWordsSlot`, `BodyCellSlot`, and `DepSetSlot` allocations).
        base_addr_map = dict(analysis.addr_map)

        # Cross-arch compiles cannot attach native DepSet watchers for another arch; match `compiling.py` rule.
        lowerer = RelocatingLowerer(
            graph,
            code,
            helpers=helpers,
            name=sym_name(code, made.tier.kind),
            notes=None,
            header=None,
            site_plans=made.site_plans,
            force_leave=None,
            force_side=None,
            direct_entries=direct_entries,
            use_deps=use_deps and made.use_deps and target is None,
            arch=arch,
            analysis=analysis,
        )

        try:
            ir = lowerer.lower()

            # Record immortal checks for any object whose refcounts `legalize` may elide.
            # If an object was symbolized as a value-reconstructed `PrimitiveRef` that won't be immortal in Process 2
            # (e.g. non-small `int`, `float`, `bytes`, `tuple`), remove it from `ir.meta['immortal']` BEFORE `legalize`
            # so `legalize` emits normal refcounting instead of assuming immortality across processes!
            imm_set = ir.meta.get('immortal')
            if imm_set:
                drop_imm: set[int] = set()
                for imm_addr in list(imm_set):
                    imm_obj = analysis.obj_by_id.get(imm_addr)
                    if imm_obj is None:
                        continue
                    imm_ref = analysis.sym.symbolize(imm_obj, allow_value=True)
                    if not _is_immortal_primitive_ref(imm_ref, imm_obj):
                        drop_imm.add(imm_addr)
                        continue

                    chk = ImmortalCheck(imm_ref)
                    if chk not in analysis.validations:
                        analysis.validations.append(chk)

                if drop_imm:
                    ir.meta['immortal'] = set(imm_set) - drop_imm

            leaves = lowerer.leaves
            sides = lowerer.sides
            site_word_specs = tuple(lowerer.site_word_specs)
            subtype_table_specs = tuple(lowerer.subtype_table_specs)
            body_cell_specs = tuple(lowerer._body_cell_specs)  # noqa: SLF001
            dep_globals = tuple(lowerer._watched_globals_specs)  # noqa: SLF001
            dep_types = tuple(lowerer._watched_types_specs)  # noqa: SLF001
            dep_funcs = tuple(lowerer._watched_funcs_specs)  # noqa: SLF001
            has_deps = lowerer.deps.has_deps
            # Release Process-1's temporary DepSet right away (artifact only keeps specs; body_cells frees on __del__).
            if lowerer.deps.has_deps:
                lowerer.deps.release()
            lowerer.body_cells = None

        finally:
            lowerer.dispose()

        mir: MirFunction | None = None
        rewritten_mir: MirFunction | None = None

        try:
            inline_rc = inline_refcounts_for(ir, made.tier.speculates)
            mir = legalize(ir, helpers, inline_refcounts=inline_rc)

            # `SymbolTable` lazily resolves CPython symbols and `paal/llpy` stubs during `lower` & `legalize`;
            # also pick up any newly pinned floats/cstrs from `paal.llpy.compiler`.
            for hname, haddr in helpers.items():
                if haddr:
                    analysis.addr_map.setdefault(haddr, HelperSlot(hname))

            ll_comp = sys.modules.get('paal.llpy.compiler')
            if ll_comp is not None:
                for cname, caddr in list(getattr(ll_comp, '_RESOLVED_C_SYMS', {}).items()):
                    analysis.addr_map.setdefault(caddr, HelperSlot(cname))
                for bits, fobj in list(getattr(ll_comp, '_PINNED_FLOATS', {}).items()):
                    analysis.addr_map.setdefault(id(fobj) + _FLOAT['fval_offset'], FloatBitsSlot(bits))
                for text, cbuf in list(getattr(ll_comp, '_PINNED_CSTRS', {}).items()):
                    cstr_addr = (
                        id(cbuf) + _LL['bytes_sval_offset']
                        if isinstance(cbuf, bytes)
                        else ct.addressof(cbuf)
                    )
                    analysis.addr_map.setdefault(cstr_addr, CStrSlot(text))

            rewritten_mir, patch_slots = _rewrite_mir_with_patch_table(
                mir, analysis.addr_map, analysis.op_extra_imms,
            )
            normal_smaps: dict[int, tuple[StackMapLoc, ...]] = {}
            text_bytes, pt_offset, arm64_relocs = _assemble_relocatable(
                rewritten_mir, len(patch_slots), arch, worker=reloc_worker, stackmaps_out=normal_smaps,
            )
            deopt_table_spec = _build_deopt_table_spec(lowerer.deopt_table, analysis.addr_map, normal_smaps)

        finally:
            if rewritten_mir is not None and rewritten_mir is not mir:
                rewritten_mir.dispose()
            if mir is not None:
                mir.dispose()
            ir.dispose()

        # Optional secondary frameless register-passing entry (mirrors `paal/hir/runtime/compiling.py`).
        frameless_part: FramelessPart | None = None
        fl_coro_start = None

        if (
            direct_entries and made.tier.speculates and
            len(text_bytes) <= FRAMELESS_MAX_MACHINE_BYTES and
            (
                (has_direct_entry(code) and can_frameless(graph, code)) or
                (fl_coro_start := can_frameless_coro(graph, code)) is not None
            )
        ):
            fl_analysis = _Analysis(
                sym=analysis.sym,
                addr_map=dict(base_addr_map),
                validations=analysis.validations,
                records=analysis.records,
                record_by_op=analysis.record_by_op,
                op_version_slots=analysis.op_version_slots,
                op_extra_imms=analysis.op_extra_imms,
                pin_refs=analysis.pin_refs,
                watch_dicts_refs=analysis.watch_dicts_refs,
                obj_by_id=analysis.obj_by_id,
            )

            fl_lowerer = RelocatingLowerer(
                graph,
                code,
                helpers=helpers,
                name=sym_name(code, made.tier.kind) + '_fl',
                notes=None,
                header=None,
                site_plans=made.site_plans,
                force_leave=None,
                force_side=None,
                direct_entries=direct_entries,
                use_deps=use_deps and made.use_deps and target is None,
                arch=arch,
                frameless=True,
                coro_start=fl_coro_start,
                analysis=fl_analysis,
            )

            try:
                fl_ir: MirFunction | None = fl_lowerer.lower()
                fl_sw = tuple(fl_lowerer.site_word_specs)
                fl_st = tuple(fl_lowerer.subtype_table_specs)
                fl_bc = tuple(fl_lowerer._body_cell_specs)  # noqa: SLF001
                fl_dg = tuple(fl_lowerer._watched_globals_specs)  # noqa: SLF001
                fl_dt = tuple(fl_lowerer._watched_types_specs)  # noqa: SLF001
                fl_df = tuple(fl_lowerer._watched_funcs_specs)  # noqa: SLF001
                if fl_lowerer.deps.has_deps:
                    fl_lowerer.deps.release()
                fl_lowerer.body_cells = None
            except (UnsupportedError, UncacheableError):
                fl_ir = None
                fl_sw = ()
                fl_st = ()
                fl_bc = ()
                fl_dg = ()
                fl_dt = ()
                fl_df = ()
            finally:
                fl_lowerer.dispose()

            if fl_ir is not None:
                fl_mir: MirFunction | None = None
                fl_rw: MirFunction | None = None

                try:
                    fl_imm = fl_ir.meta.get('immortal')
                    if fl_imm:
                        drop_fl_imm: set[int] = set()
                        for imm_addr in list(fl_imm):
                            imm_obj = analysis.obj_by_id.get(imm_addr)
                            if imm_obj is None:
                                continue
                            imm_ref = analysis.sym.symbolize(imm_obj, allow_value=True)
                            if not _is_immortal_primitive_ref(imm_ref, imm_obj):
                                drop_fl_imm.add(imm_addr)
                                continue

                            chk = ImmortalCheck(imm_ref)
                            if chk not in analysis.validations:
                                analysis.validations.append(chk)

                        if drop_fl_imm:
                            fl_ir.meta['immortal'] = set(fl_imm) - drop_fl_imm

                    fl_mir = legalize(
                        fl_ir, helpers, inline_refcounts=inline_refcounts_for(fl_ir, made.tier.speculates),
                    )
                    for hname, haddr in helpers.items():
                        if haddr:
                            fl_analysis.addr_map.setdefault(haddr, HelperSlot(hname))

                    ll_comp2 = sys.modules.get('paal.llpy.compiler')
                    if ll_comp2 is not None:
                        for cname, caddr in list(getattr(ll_comp2, '_RESOLVED_C_SYMS', {}).items()):
                            fl_analysis.addr_map.setdefault(caddr, HelperSlot(cname))
                        for bits, fobj in list(getattr(ll_comp2, '_PINNED_FLOATS', {}).items()):
                            fl_analysis.addr_map.setdefault(id(fobj) + _FLOAT['fval_offset'], FloatBitsSlot(bits))
                        for text, cbuf in list(getattr(ll_comp2, '_PINNED_CSTRS', {}).items()):
                            cstr_addr = (
                                id(cbuf) + _LL['bytes_sval_offset']
                                if isinstance(cbuf, bytes) else
                                ct.addressof(cbuf)
                            )
                            fl_analysis.addr_map.setdefault(cstr_addr, CStrSlot(text))

                    fl_rw, fl_slots = _rewrite_mir_with_patch_table(
                        fl_mir,
                        fl_analysis.addr_map,
                        fl_analysis.op_extra_imms,
                    )
                    fl_smaps: dict[int, tuple[StackMapLoc, ...]] = {}
                    fl_text, fl_pt_off, fl_relocs = _assemble_relocatable(
                        fl_rw,
                        len(fl_slots),
                        arch, worker=reloc_worker, stackmaps_out=fl_smaps,
                    )
                    fl_deopt_spec = _build_deopt_table_spec(fl_lowerer.deopt_table, fl_analysis.addr_map, fl_smaps)
                    frameless_part = FramelessPart(
                        text_bytes=fl_text,
                        pt_offset=fl_pt_off,
                        patch_slots=fl_slots,
                        arm64_relocs=fl_relocs,
                        site_words=fl_sw,
                        body_cells=fl_bc,
                        dep_globals=fl_dg,
                        dep_types=fl_dt,
                        dep_funcs=fl_df,
                        subtype_tables=fl_st,
                        deopt_table=fl_deopt_spec,
                    )

                except (UncacheableError, QbeDieError):
                    frameless_part = None

                finally:
                    if fl_rw is not None and fl_rw is not fl_mir:
                        fl_rw.dispose()
                    if fl_mir is not None:
                        fl_mir.dispose()
                    fl_ir.dispose()

        # Optional tertiary typed unboxed-int frameless entry (mirrors `paal/hir/runtime/compiling.py`).
        unboxed_part: FramelessPart | None = None
        unboxed_sig: int = 0
        if (
                frameless_part is not None and
                fl_coro_start is None and
                len(text_bytes) <= UNBOXED_MAX_MACHINE_BYTES
        ):
            cand_ub_sig = compute_unboxed_sig(graph, code)

            if cand_ub_sig != 0:
                ub_analysis = _Analysis(
                    sym=analysis.sym,
                    addr_map=dict(base_addr_map),
                    validations=analysis.validations,
                    records=analysis.records,
                    record_by_op=analysis.record_by_op,
                    op_version_slots=analysis.op_version_slots,
                    op_extra_imms=analysis.op_extra_imms,
                    pin_refs=analysis.pin_refs,
                    watch_dicts_refs=analysis.watch_dicts_refs,
                    obj_by_id=analysis.obj_by_id,
                )

                ub_lowerer = RelocatingLowerer(
                    graph,
                    code,
                    helpers=helpers,
                    name=sym_name(code, made.tier.kind) + '_ub',
                    notes=None,
                    header=None,
                    site_plans=made.site_plans,
                    force_leave=None,
                    force_side=None,
                    direct_entries=direct_entries,
                    use_deps=use_deps and made.use_deps and target is None,
                    arch=arch,
                    frameless=True,
                    unboxed_sig=cand_ub_sig,
                    analysis=ub_analysis,
                )

                try:
                    ub_ir: MirFunction | None = ub_lowerer.lower()
                    ub_sw = tuple(ub_lowerer.site_word_specs)
                    ub_st = tuple(ub_lowerer.subtype_table_specs)
                    ub_bc = tuple(ub_lowerer._body_cell_specs)  # noqa: SLF001
                    ub_dg = tuple(ub_lowerer._watched_globals_specs)  # noqa: SLF001
                    ub_dt = tuple(ub_lowerer._watched_types_specs)  # noqa: SLF001
                    ub_df = tuple(ub_lowerer._watched_funcs_specs)  # noqa: SLF001
                    if ub_lowerer.deps.has_deps:
                        ub_lowerer.deps.release()
                    ub_lowerer.body_cells = None

                except (UnsupportedError, UncacheableError):
                    ub_ir = None
                    ub_sw = ()
                    ub_st = ()
                    ub_bc = ()
                    ub_dg = ()
                    ub_dt = ()
                    ub_df = ()

                finally:
                    ub_lowerer.dispose()

                if ub_ir is not None:
                    ub_mir: MirFunction | None = None
                    ub_rw: MirFunction | None = None
                    try:
                        ub_imm = ub_ir.meta.get('immortal')
                        if ub_imm:
                            drop_ub_imm: set[int] = set()
                            for imm_addr in list(ub_imm):
                                imm_obj = analysis.obj_by_id.get(imm_addr)
                                if imm_obj is None:
                                    continue
                                imm_ref = analysis.sym.symbolize(imm_obj, allow_value=True)
                                if not _is_immortal_primitive_ref(imm_ref, imm_obj):
                                    drop_ub_imm.add(imm_addr)
                                    continue
                                chk = ImmortalCheck(imm_ref)
                                if chk not in analysis.validations:
                                    analysis.validations.append(chk)
                            if drop_ub_imm:
                                ub_ir.meta['immortal'] = set(ub_imm) - drop_ub_imm

                        ub_mir = legalize(
                            ub_ir, helpers, inline_refcounts=inline_refcounts_for(ub_ir, made.tier.speculates),
                        )
                        for hname, haddr in helpers.items():
                            if haddr:
                                ub_analysis.addr_map.setdefault(haddr, HelperSlot(hname))

                        ll_comp3 = sys.modules.get('paal.llpy.compiler')
                        if ll_comp3 is not None:
                            for cname, caddr in list(getattr(ll_comp3, '_RESOLVED_C_SYMS', {}).items()):
                                ub_analysis.addr_map.setdefault(caddr, HelperSlot(cname))
                            for bits, fobj in list(getattr(ll_comp3, '_PINNED_FLOATS', {}).items()):
                                ub_analysis.addr_map.setdefault(id(fobj) + _FLOAT['fval_offset'], FloatBitsSlot(bits))
                            for text, cbuf in list(getattr(ll_comp3, '_PINNED_CSTRS', {}).items()):
                                cstr_addr = (
                                    id(cbuf) + _LL['bytes_sval_offset']
                                    if isinstance(cbuf, bytes)
                                    else ct.addressof(cbuf)
                                )
                                ub_analysis.addr_map.setdefault(cstr_addr, CStrSlot(text))

                        ub_rw, ub_slots = _rewrite_mir_with_patch_table(
                            ub_mir, ub_analysis.addr_map, ub_analysis.op_extra_imms,
                        )
                        ub_smaps: dict[int, tuple[StackMapLoc, ...]] = {}
                        ub_text, ub_pt_off, ub_relocs = _assemble_relocatable(
                            ub_rw, len(ub_slots), arch, worker=reloc_worker, stackmaps_out=ub_smaps,
                        )
                        ub_deopt_spec = _build_deopt_table_spec(ub_lowerer.deopt_table, ub_analysis.addr_map, ub_smaps)
                        unboxed_part = FramelessPart(
                            text_bytes=ub_text,
                            pt_offset=ub_pt_off,
                            patch_slots=ub_slots,
                            arm64_relocs=ub_relocs,
                            site_words=ub_sw,
                            body_cells=ub_bc,
                            dep_globals=ub_dg,
                            dep_types=ub_dt,
                            dep_funcs=ub_df,
                            subtype_tables=ub_st,
                            deopt_table=ub_deopt_spec,
                        )
                        unboxed_sig = cand_ub_sig

                    except (UncacheableError, QbeDieError):
                        unboxed_part = None
                        unboxed_sig = 0

                    finally:
                        if ub_rw is not None and ub_rw is not ub_mir:
                            ub_rw.dispose()
                        if ub_mir is not None:
                            ub_mir.dispose()
                        ub_ir.dispose()

        # Compute exact HirEngine metadata fields (mirrors `paal/hir/runtime/compiling.py:compile_code`).
        frame_guards: set[int] = set()
        site_leaves: set[int] = set()
        int_binary_sites: set[int] = set()
        bitop_int_sites: set[int] = set()
        inline_attr_sites: set[int] = set()
        _bitop_ops = frozenset(('lshift', 'rshift', 'and', 'or', 'xor'))
        ops_list = [op for b in graph.reachable() for op in b.ops if op.rep is not None or isinstance(op, Generic)]
        n_generic = sum(1 for op in ops_list if isinstance(op, Generic))
        for block in graph.reachable():
            for op in block.ops:
                if isinstance(op, Release) and op.quiet and not op.observed and op.state is not None:
                    site_leaves.add(op.state.instr.resume_offset)

                elif isinstance(op, (GuardNoFrameObject, Release)):
                    frame_guards.add(check.not_none(op.state).instr.offset)

                elif isinstance(op, Generic):
                    site_leaves.add(op.instr.offset)

                elif op.state is not None:
                    site_leaves.add(op.state.instr.offset)
                    if isinstance(op, (IntBinary, IntUnary, UnboxInt)) and op.state.callee is None:
                        int_binary_sites.add(op.state.instr.offset)
                        if (
                            (isinstance(op, IntUnary) and op.op == 'invert') or
                            (isinstance(op, IntBinary) and op.op in _bitop_ops)
                        ):
                            bitop_int_sites.add(op.state.instr.offset)

                    elif (
                        isinstance(op, (LoadField, GuardUnshadowed)) and
                        op.state.callee is None and
                        op.valid_offset > 0 and
                        not op.managed_dict
                    ):
                        inline_attr_sites.add(op.state.instr.offset)

            if isinstance(block.term, ForIter):
                frame_guards.add(block.term.body_at.offset)
                frame_guards.add(block.term.exhausted_at.offset)

        recv_probe = the(Receivers)
        op_probe = the(OperandTypes)
        arith_ops = frozenset({0, 1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 18, 19, 20, 21, 22, 23, 24, 25})
        reprof: list[tuple[int, str]] = []
        for instr in graph.decoded.instrs:
            if instr.offset in graph.despecialized or instr.offset in graph.spliced:
                continue

            if recv_probe.watches(instr) is not None:
                reprof.append((instr.offset, Receivers.name))

            elif (
                    (instr.opinfo.name == 'COMPARE_OP' or
                     (instr.opinfo.name == 'BINARY_OP' and instr.oparg in arith_ops) or
                     instr.opinfo.name in ('STORE_SUBSCR', 'UNARY_INVERT', 'UNARY_NEGATIVE')) and
                    op_probe.watches(instr) is not None
            ):
                reprof.append((instr.offset, OperandTypes.name))

        hir_meta = HirMetadataSpec(
            kind=made.tier.kind,
            tier=made.tier.name,
            qualname=code.co_qualname,
            typed=len(ops_list) - n_generic,
            generic=n_generic,
            leaves=leaves,
            sides=sides,
            has_loop=any(b.loop for b in graph.blocks),
            observed=graph.observed,
            held_back=bool(graph.held_back),
            settled=settled,
            use_deps=has_deps,
            direct_entry_eligible=has_direct_entry(code),
            frame_guards=tuple(sorted(frame_guards)),
            site_leaves=tuple(sorted(site_leaves)),
            int_binary_sites=tuple(sorted(int_binary_sites)),
            inline_attr_sites=tuple(sorted(inline_attr_sites)),
            despecialized=tuple(sorted(graph.despecialized)),
            spliced_sites=tuple(sorted(graph.spliced)),
            quiet_sites=tuple(sorted(made.spliced.quiet)),
            big_int_sites=tuple(sorted(made.big_ints)),
            managed_dict_sites=tuple(sorted(made.managed_dict)),
            reprofilable_sites=tuple(sorted(reprof)),
            bitop_int_sites=tuple(sorted(bitop_int_sites)),
        )

        variant = VariantSpec(
            arch=arch,
            kind=made.tier.kind,
            entry_mode=emode,
            direct_entries=direct_entries,
            observed=graph.observed,
            watched_dicts=watch_dicts is not None,
        )

        return CachedArtifact(
            epoch=current_epoch(),
            code_digest=code_digest(code),
            variant=variant,
            text_bytes=text_bytes,
            pt_offset=pt_offset,
            patch_slots=patch_slots,
            arm64_relocs=arm64_relocs,
            validations=tuple(analysis.validations),
            site_words=site_word_specs,
            body_cells=body_cell_specs,
            dep_globals=dep_globals,
            dep_types=dep_types,
            dep_funcs=dep_funcs,
            records=tuple(analysis.records),
            pin_refs=tuple(analysis.pin_refs),
            hir_meta=hir_meta,
            watch_dicts_refs=analysis.watch_dicts_refs,
            frameless=frameless_part,
            subtype_tables=subtype_table_specs,
            unboxed=unboxed_part,
            unboxed_sig=unboxed_sig,
            deopt_table=deopt_table_spec,
        )

    finally:
        # Break Graph cycles cleanly across every allocated block and phi so non-GC IR frees immediately.
        graph.dispose()
