"""Shared low-level relocation types, runtime address mapping, and memory-range constants for `paal/hir/vault`."""
import ctypes as ct
import os
import struct
import sys
import typing as ta

from ... import _rt
from ...cpy.conventions import DEOPT_SENTINEL
from ...cpy.layout import object_layout
from ...mir.asan import asan_addrs
from ...qbe.bits import wrap64
from ...utils import dataclasses as dc
from ..lowering import resuming as _resuming
from ..lowering.entries import layout as entry_layout
from ..lowering.frameless import UNBOXED_INT_DEOPT
from ..lowering.frameless import UNBOXED_INT_OK_MIN
from ..lowering.frameless import UNBOXED_INT_RESUME
from ..lowering.lowerrecords import ONE_FLOAT
from ..lowering.lowerrecords import OOM_MESSAGE
from ..lowering.lowerrecords import ZERO_FLOAT
from .artifact import CStrSlot
from .artifact import FloatBitsSlot
from .artifact import HelperSlot
from .artifact import PatchSlot
from .artifact import RecordSpec
from .artifact import RuntimeAddrSlot
from .refs import CellContentsRef
from .refs import CodeConstRef
from .refs import CodeNameRef
from .refs import CodeSelfRef
from .refs import DictItemRef
from .refs import ModuleAttrRef
from .refs import ObjRef
from .refs import OwnGlobalAttrRef
from .refs import PrimitiveRef
from .refs import QualnameRef
from .refs import RefSymbolizer
from .refs import SingletonRef
from .refs import SymbolizeError
from .refs import TupleItemRef
from .refs import TypeAttrRef
from .validation import ValidationRecord


##


_OBJ = object_layout()
_TYPE = _rt.get_type_layout()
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

_PURE_KEY_SORT_RANK: ta.Mapping[type, int] = frozendict({
    type(None): 0,
    bool: 1,
    int: 2,
    float: 3,
    str: 4,
    bytes: 5,
})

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


class UncacheableError(Exception):
    """Function cannot be safely persisted to the disk cache (fail closed)."""

    def __init__(self, reason: str, detail: str = '') -> None:
        super().__init__(f'{reason}: {detail}' if detail else reason)

        self.reason = reason
        self.detail = detail


@dc.dataclass(slots=True)
class _Analysis:
    sym: RefSymbolizer = dc.field() | dc.field_options(repr_fn='short')
    addr_map: dict[int, PatchSlot] = dc.field() | dc.field_options(repr_fn='short')
    validations: list[ValidationRecord] = dc.field() | dc.field_options(repr_fn='short')
    records: list[RecordSpec] = dc.field() | dc.field_options(repr_fn='short')
    # id(CallRecord) -> record_index
    record_by_op: dict[int, int] = dc.field() | dc.field_options(repr_fn='short')
    op_version_slots: dict[int, dict[int, PatchSlot]] = (
        dc.field() | dc.field_options(repr_fn='short')
    )  # id(Op) -> {version_int: PatchSlot}
    op_extra_imms: set[int] = (
        dc.field() | dc.field_options(repr_fn='short')
    )  # user-code ConstInt / IntBinary large immediates proven safe
    pin_refs: list[ObjRef] = dc.field() | dc.field_options(repr_fn='short')
    watch_dicts_refs: tuple[ObjRef, ObjRef] | None = dc.field() | dc.field_options(repr_fn='or_none')
    obj_by_id: dict[int, object] = dc.field() | dc.field_options(repr_fn='short')


##
# Constant value encoding & immortality helpers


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


def _is_bounded_int_table(tup: tuple[object, ...]) -> bool:
    # QBE's per-opcode tables (PIN, ISCMP, etc.) have more than 64 entries. Bound both dimensions so the
    # larger limit cannot multiply recursively. Every leaf still goes through normal exact-value validation.
    if len(tup) > 256:
        return False
    for item in tup:
        if type(item) is tuple:
            if len(item) > 4 or any(type(v) is not int and type(v) is not bool for v in item):
                return False
        elif type(item) is not int and type(item) is not bool:
            return False
    return True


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
        if len(tup) > 64 and (depth != 0 or not _is_bounded_int_table(tup)):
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


##
# Process-wide static address map & /proc/self/maps memory range auditor


def _sync_llpy_pinned_addrs(addr_map: dict[int, PatchSlot]) -> None:
    """Populate `addr_map` with any C symbols, floats, or C strings pinned by `paal.llpy.compiler`."""

    ll_comp = sys.modules.get(f'{__name__.partition(".")[0]}.llpy.compiler')
    if ll_comp is None:
        return
    for cname, caddr in list(getattr(ll_comp, '_RESOLVED_C_SYMS', {}).items()):
        addr_map.setdefault(caddr, HelperSlot(cname))
    for bits, fobj in list(getattr(ll_comp, '_PINNED_FLOATS', {}).items()):
        addr_map.setdefault(id(fobj) + _FLOAT['fval_offset'], FloatBitsSlot(bits))
    for text, cbuf in list(getattr(ll_comp, '_PINNED_CSTRS', {}).items()):
        cstr_addr = (
            id(cbuf) + _LL['bytes_sval_offset']
            if isinstance(cbuf, bytes) else
            ct.addressof(cbuf)
        )
        addr_map.setdefault(cstr_addr, CStrSlot(text))


def _build_runtime_addr_map(helpers: ta.Mapping[str, int]) -> dict[int, PatchSlot]:
    """Map every process-wide ASLR-shifted static/runtime address to its symbolic `PatchSlot`."""

    m: dict[int, PatchSlot] = {}
    for name, addr in helpers.items():
        if addr:
            m[addr] = HelperSlot(name)

    m[DEOPT_SENTINEL] = RuntimeAddrSlot('deopt_sentinel')
    m[ct.addressof(OOM_MESSAGE)] = RuntimeAddrSlot('oom_message')
    for fobj in (ZERO_FLOAT, ONE_FLOAT):
        bits = int.from_bytes(struct.pack('<d', fobj), 'little')
        m.setdefault(id(fobj) + _FLOAT['fval_offset'], FloatBitsSlot(bits))

    abc_addr = _rt.abc_counter_addr()
    if abc_addr:
        m[abc_addr] = RuntimeAddrSlot('abc_counter')

    from ...llpy.lib.containers import ACCUMULATE_TYPE_ADDR  # noqa: PLC0415
    from ...llpy.lib.containers import CHAIN_TYPE_ADDR  # noqa: PLC0415
    from ...llpy.lib.containers import DEQUE_ITER_TYPE_ADDR  # noqa: PLC0415
    from ...llpy.lib.containers import METHOD_WRAPPER_TYPE_ADDR  # noqa: PLC0415
    from ...llpy.lib.containers import SRE_MATCH_TYPE_ADDR  # noqa: PLC0415
    from ...llpy.lib.containers import ZIP_TYPE_ADDR  # noqa: PLC0415
    from ...llpy.lib.typechecks import INST_NO_ADDR  # noqa: PLC0415
    from ...llpy.lib.typechecks import INST_YES_ADDR  # noqa: PLC0415
    from ...llpy.lib.typechecks import PLAIN_CLASS_CACHE_ADDR  # noqa: PLC0415

    m[ACCUMULATE_TYPE_ADDR] = RuntimeAddrSlot('mod_const:paal.llpy.lib.containers:ACCUMULATE_TYPE_ADDR')
    m[CHAIN_TYPE_ADDR] = RuntimeAddrSlot('mod_const:paal.llpy.lib.containers:CHAIN_TYPE_ADDR')
    m[DEQUE_ITER_TYPE_ADDR] = RuntimeAddrSlot('mod_const:paal.llpy.lib.containers:DEQUE_ITER_TYPE_ADDR')
    m[METHOD_WRAPPER_TYPE_ADDR] = RuntimeAddrSlot('mod_const:paal.llpy.lib.containers:METHOD_WRAPPER_TYPE_ADDR')
    m[SRE_MATCH_TYPE_ADDR] = RuntimeAddrSlot('mod_const:paal.llpy.lib.containers:SRE_MATCH_TYPE_ADDR')
    m[ZIP_TYPE_ADDR] = RuntimeAddrSlot('mod_const:paal.llpy.lib.containers:ZIP_TYPE_ADDR')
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

    _sync_llpy_pinned_addrs(m)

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
    fn = getattr(ct.CDLL(None), '__asan_get_shadow_mapping', None)
    if fn is None:
        return None
    fn.argtypes = [ct.POINTER(ct.c_size_t), ct.POINTER(ct.c_size_t)]
    scale = ct.c_size_t()
    offset = ct.c_size_t()
    fn(ct.byref(scale), ct.byref(offset))
    return int(offset.value)


def _has_tsan_runtime() -> bool:
    return bool(_rt.get_build_info()['tsan']) or hasattr(ct.CDLL(None), '__tsan_init')


_ASAN_SHADOW_OFFSET = _asan_shadow_offset()
_HAS_SANITIZER_SHADOW = _ASAN_SHADOW_OFFSET is not None or _has_tsan_runtime()


def _read_proc_maps() -> tuple[tuple[int, int], ...]:
    """Read live virtual memory ranges from `/proc/self/maps` for fail-closed pointer-leak auditing."""

    ranges: list[tuple[int, int]] = []
    shadow_off = _ASAN_SHADOW_OFFSET
    has_san = _HAS_SANITIZER_SHADOW
    try:
        # Use raw `os.open`/`os.read` instead of `builtins.open` so background vault saves never interfere with user
        # code or tests that monkey-patch `builtins.open` (e.g. `unittest.mock.patch('builtins.open')`).
        fd = os.open('/proc/self/maps', os.O_RDONLY)
        try:
            chunks: list[bytes] = []
            while True:
                chunk = os.read(fd, 65536)
                if not chunk:
                    break
                chunks.append(chunk)
        finally:
            os.close(fd)
        raw = b''.join(chunks).decode('ascii')
    except OSError:
        return ()

    for line in raw.splitlines():
        parts = line.split(None, 5)
        if len(parts) < 2 or parts[1].startswith('---'):
            continue
        lo_s, hi_s = parts[0].split('-')
        lo = int(lo_s, 16)
        hi = int(hi_s, 16)
        # Exclude ASan/TSan shadow mappings (ASan low shadow containing `shadow_off` and multi-TB anonymous
        # high/TSan shadow regions) so process-independent bitmasks (`1 << 31`, `1 << 40`, `1 << 45`, etc.)
        # are not misclassified as leaked pointers.
        if (
                has_san and
                len(parts) < 6 and
                (
                    (shadow_off is not None and lo <= shadow_off < hi) or
                    (hi - lo) >= (1 << 36)
                )
        ):
            continue
        ranges.append((lo, hi))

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
        raw_ent['tcs_fl_depth_mask'] + 1,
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
