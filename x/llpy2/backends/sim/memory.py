"""
Mini-Miri provenance-carrying memory model, heap allocator, and C numeric helpers for `x.llpy2.backends.sim`.

Enforces dynamic safety checks at every memory access:
- NULL pointer dereference
- Out-of-bounds access (including intra-struct `Array[T, N]` sub-bounds)
- Use-after-scope (dangling stack pointers)
- Double-free, invalid-free, and use-after-free on `malloc`/`calloc`/`realloc`/`free` regions
"""
import struct
import threading
import typing as ta

from paal.tools.c.types import FloatKind
from paal.tools.c.types import FloatType
from paal.tools.c.types import IntType
from paal.tools.c.types import strip_atomic
from paal.utils import check
from paal.utils import dataclasses as dc

from ...errors import Llpy2Error
from ...sema.nodes import SGlobal
from ...sema.types import S_VOID
from ...sema.types import ArraySType
from ...sema.types import NoneSType
from ...sema.types import NullableSType
from ...sema.types import PtrSType
from ...sema.types import RefSType
from ...sema.types import ScalarSType
from ...sema.types import SemaTypeSystem
from ...sema.types import StructSType
from ...sema.types import SType
from ...sema.types import VoidSType
from ...sema.types import is_bool_st
from ...sema.types import is_float_st
from ...sema.types import strip_atomic_st


##
# Errors, memory regions, and provenance-carrying pointers.


class SimMemoryError(Llpy2Error):
    """Raised by `Llpy2Simulator` on NULL dereference, out-of-bounds, use-after-scope, or use-after-free."""


class SimRegion:
    __slots__ = ('buf', 'alive', 'name', 'is_heap', 'size')

    def __init__(self, size: int, name: str = '<mem>', *, is_heap: bool = False) -> None:
        self.size = size
        self.buf = bytearray(max(size, 1))
        self.alive = True
        self.name = name
        self.is_heap = is_heap


@dc.dataclass(frozen=True, slots=True)
class SimPtr:
    """Provenance-carrying simulated pointer (`region`, `offset`, `elem_ty`, optional sub-region bounds)."""

    region: SimRegion | None
    offset: int
    elem_ty: SType
    bound_lo: int | None = None
    bound_hi: int | None = None

    @property
    def is_null(self) -> bool:
        return self.region is None


##
# Numeric packing & C-semantics helpers.


def scalar_fmt(ty: SType, types_sys: SemaTypeSystem) -> tuple[str, int, bool]:
    raw = strip_atomic_st(ty)
    if isinstance(raw, ScalarSType):
        cty = strip_atomic(raw.ctype)
        if isinstance(cty, FloatType):
            return ('<f', 4, True) if cty.kind is FloatKind.FLOAT else ('<d', 8, True)

        if isinstance(cty, IntType):
            sz = types_sys.layout.size_of(cty)
            if cty.is_bool:
                return ('<B', 1, False)
            fmt = {
                (1, True): '<b',
                (1, False): '<B',
                (2, True): '<h',
                (2, False): '<H',
                (4, True): '<i',
                (4, False): '<I',
                (8, True): '<q',
                (8, False): '<Q',
            }[(sz, cty.signed)]
            return (fmt, sz, cty.signed)

    return ('<Q', 8, False)


def wrap_int(val: int, ty: SType, types_sys: SemaTypeSystem) -> int:
    raw = strip_atomic_st(ty)
    if is_bool_st(raw):
        return 1 if val != 0 else 0

    if not isinstance(raw, ScalarSType):
        return val & 0xFFFFFFFFFFFFFFFF

    cty = strip_atomic(raw.ctype)
    if not isinstance(cty, IntType):
        return val & 0xFFFFFFFFFFFFFFFF

    bits = types_sys.layout.size_of(cty) * 8
    mask = (1 << bits) - 1
    u = int(val) & mask
    if cty.signed and (u & (1 << (bits - 1))):
        return u - (1 << bits)
    return u


def c_trunc_div(a: int, b: int) -> int:
    q = abs(a) // abs(b)
    return -q if (a < 0) ^ (b < 0) else q


def c_trunc_rem(a: int, b: int) -> int:
    return a - c_trunc_div(a, b) * b


def is_truthy(val: ta.Any) -> bool:
    if isinstance(val, SimPtr):
        return not val.is_null
    return bool(val)


##
# Address space, globals/TLS, reads/writes, and built-in libc hooks.


class SimMemory:
    """Owns simulated address space, globals, TLS, string pool, value conversion, and Mini-Miri libc hooks."""

    def __init__(
            self,
            *,
            types: SemaTypeSystem,
            globals_: ta.Sequence[SGlobal] = (),
    ) -> None:
        super().__init__()

        self._types = types
        self._atomic_lock = threading.Lock()
        self._tls = threading.local()

        self._next_addr: int = 0x1000_0000
        self._region_base: dict[int, int] = {}
        self._regions_by_base: list[tuple[int, int, SimRegion]] = []

        self._global_regs: dict[str, tuple[SimRegion, SGlobal]] = {}
        self._tls_specs: dict[str, SGlobal] = {}
        self._str_pool: dict[str, SimPtr] = {}

        for sg in globals_:
            if sg.thread_local:
                self._tls_specs[sg.name] = sg
            elif not sg.extern:
                self._global_regs[sg.name] = (self.init_global_region(sg), sg)

    @property
    def atomic_lock(self) -> threading.Lock:
        return self._atomic_lock

    def register_region(self, reg: SimRegion) -> int:
        rid = id(reg)
        existing = self._region_base.get(rid)
        if existing is not None:
            return existing

        base = self._next_addr
        stride = ((max(reg.size, 1) + 63) // 64) * 64 + 64
        self._next_addr += stride
        self._region_base[rid] = base
        self._regions_by_base.append((base, base + max(reg.size, 1), reg))
        return base

    def alloc_region(self, size: int, name: str, *, is_heap: bool = False) -> SimRegion:
        reg = SimRegion(size, name=name, is_heap=is_heap)
        self.register_region(reg)
        return reg

    def ptr_to_int(self, p: SimPtr) -> int:
        if p.is_null or p.region is None:
            return 0
        return self.register_region(p.region) + p.offset

    def int_to_ptr(self, addr: int, elem_ty: SType) -> SimPtr:
        if addr == 0:
            return SimPtr(None, 0, elem_ty)

        for lo, hi, reg in reversed(self._regions_by_base):
            if lo <= addr <= hi:
                return SimPtr(reg, addr - lo, elem_ty)

        raise SimMemoryError(f'cast of unknown integer address {addr:#x} to pointer')

    def intern_cstr(self, text: str, elem_ty: SType) -> SimPtr:
        existing = self._str_pool.get(text)
        if existing is not None:
            return existing

        raw = text.encode('utf-8') + b'\x00'
        reg = SimRegion(len(raw), name=f'cstr:{text!r}')
        reg.buf[:len(raw)] = raw
        self.register_region(reg)
        existing = SimPtr(reg, 0, elem_ty)
        self._str_pool[text] = existing
        return existing

    def init_global_region(self, sg: SGlobal) -> SimRegion:
        sz = self._types.size_of(sg.ty)
        reg = self.alloc_region(sz, name=f'global:{sg.name}')
        if sg.init is not None and sg.init != 0:
            self.write_scalar(SimPtr(reg, 0, sg.ty), sg.ty, sg.init)
        return reg

    def get_global_region(self, name: str) -> SimRegion:
        return self._global_regs[name][0]

    def get_tls_region(self, name: str) -> SimRegion:
        tbl: dict[str, SimRegion] | None = getattr(self._tls, 'regs', None)
        if tbl is None:
            tbl = {}
            self._tls.regs = tbl

        reg = tbl.get(name)
        if reg is None:
            sg = self._tls_specs[name]
            reg = self.init_global_region(sg)
            tbl[name] = reg

        return reg

    def alloc_struct(self, struct_name: str, **fields: ta.Any) -> SimPtr:
        """Allocate a zero-initialized struct in simulator memory and populate named fields."""

        st = self._types.lookup_struct(struct_name)
        if st is None:
            raise Llpy2Error(f'unknown struct {struct_name!r} in Llpy2Simulator')

        sz = self._types.size_of(st)
        reg = self.alloc_region(sz, name=f'alloc:{struct_name}', is_heap=True)
        base = SimPtr(reg, 0, st)

        for fname, fval in fields.items():
            off, fty = self._types.field_info(st, fname)
            self.write_value(SimPtr(reg, off, fty), fty, fval)

        return base

    ##
    # Checked memory reads, writes, and conversions.

    def check_access(self, ptr: SimPtr, size: int, op_name: str) -> SimRegion:
        if ptr.is_null or ptr.region is None:
            raise SimMemoryError(f'NULL pointer dereference in {op_name}')

        reg = ptr.region
        if not reg.alive:
            kind = 'use-after-free' if reg.is_heap else 'use-after-scope'
            raise SimMemoryError(f'{kind} accessing dead memory region {reg.name!r} in {op_name}')

        lo = ptr.bound_lo if ptr.bound_lo is not None else 0
        hi = ptr.bound_hi if ptr.bound_hi is not None else reg.size
        if ptr.offset < lo or ptr.offset + size > hi:
            raise SimMemoryError(
                f'out-of-bounds access in {op_name}: offset {ptr.offset}..{ptr.offset + size} '
                f'outside [{lo}..{hi}) of {reg.name!r}',
            )

        return reg

    def read_scalar(self, ptr: SimPtr, ty: SType) -> ta.Any:
        raw = strip_atomic_st(ty)
        if isinstance(raw, (PtrSType, RefSType, NullableSType)):
            reg = self.check_access(ptr, 8, 'load(ptr)')
            addr = struct.unpack_from('<Q', reg.buf, ptr.offset)[0]
            elem = raw.elem.elem if isinstance(raw, NullableSType) else raw.elem
            return self.int_to_ptr(addr, elem)

        fmt, sz, _ = scalar_fmt(raw, self._types)
        reg = self.check_access(ptr, sz, 'load')
        val = struct.unpack_from(fmt, reg.buf, ptr.offset)[0]
        if is_bool_st(raw):
            return bool(val)
        return val

    def write_scalar(self, ptr: SimPtr, ty: SType, val: ta.Any) -> None:
        raw = strip_atomic_st(ty)
        if isinstance(raw, (PtrSType, RefSType, NullableSType)):
            reg = self.check_access(ptr, 8, 'store(ptr)')
            addr = self.ptr_to_int(val) if isinstance(val, SimPtr) else int(val)
            struct.pack_into('<Q', reg.buf, ptr.offset, addr & 0xFFFFFFFFFFFFFFFF)
            return

        fmt, sz, _ = scalar_fmt(raw, self._types)
        reg = self.check_access(ptr, sz, 'store')
        if is_float_st(raw):
            struct.pack_into(fmt, reg.buf, ptr.offset, float(val))
        else:
            struct.pack_into(fmt, reg.buf, ptr.offset, wrap_int(int(val), raw, self._types))

    def read_value(self, ptr: SimPtr, ty: SType) -> ta.Any:
        if isinstance(ty, StructSType):
            sz = self._types.size_of(ty)
            reg = self.check_access(ptr, sz, f'load({ty.name})')
            copy_reg = SimRegion(sz, name=f'val:{ty.name}')
            copy_reg.buf[:sz] = reg.buf[ptr.offset:ptr.offset + sz]
            return SimPtr(copy_reg, 0, ty)

        if isinstance(ty, ArraySType):
            sz = self._types.size_of(ty)
            return SimPtr(ptr.region, ptr.offset, ty.elem, bound_lo=ptr.offset, bound_hi=ptr.offset + sz)

        return self.read_scalar(ptr, ty)

    def write_value(self, ptr: SimPtr, ty: SType, val: ta.Any) -> None:
        if isinstance(ty, StructSType):
            sz = self._types.size_of(ty)
            dreg = self.check_access(ptr, sz, f'store({ty.name})')
            sp = check.isinstance(val, SimPtr)
            sreg = self.check_access(sp, sz, f'copy({ty.name})')
            dreg.buf[ptr.offset:ptr.offset + sz] = sreg.buf[sp.offset:sp.offset + sz]
            return

        self.write_scalar(ptr, ty, val)

    def convert(self, val: ta.Any, src_ty: SType, dst_ty: SType) -> ta.Any:
        del src_ty
        clean_dst = strip_atomic_st(dst_ty)

        if isinstance(clean_dst, (StructSType, VoidSType, NoneSType)):
            return val

        if is_bool_st(clean_dst):
            return is_truthy(val)

        if isinstance(clean_dst, (PtrSType, RefSType, NullableSType)):
            elem = clean_dst.elem.elem if isinstance(clean_dst, NullableSType) else clean_dst.elem
            if isinstance(val, SimPtr):
                return SimPtr(val.region, val.offset, elem, bound_lo=val.bound_lo, bound_hi=val.bound_hi)
            return self.int_to_ptr(int(val), elem)

        if is_float_st(clean_dst):
            return float(val)

        if isinstance(val, SimPtr):
            return wrap_int(self.ptr_to_int(val), clean_dst, self._types)

        return wrap_int(int(val), clean_dst, self._types)

    ##
    # Built-in Mini-Miri libc extern hooks.

    def builtin_extern_hooks(self) -> dict[str, ta.Callable[..., ta.Any]]:
        return {
            'malloc': self._builtin_malloc,
            'calloc': self._builtin_calloc,
            'realloc': self._builtin_realloc,
            'free': self._builtin_free,
            'memcpy': self._builtin_memcpy,
            'memset': self._builtin_memset,
            'strlen': self._builtin_strlen,
            'sched_yield': self._builtin_sched_yield,
        }

    def _builtin_malloc(self, size: int) -> SimPtr:
        sz = max(int(size), 1)
        reg = self.alloc_region(sz, name=f'heap_malloc({sz})', is_heap=True)
        return SimPtr(reg, 0, S_VOID)

    def _builtin_calloc(self, nmemb: int, size: int) -> SimPtr:
        total = max(int(nmemb) * int(size), 1)
        reg = self.alloc_region(total, name=f'heap_calloc({total})', is_heap=True)
        return SimPtr(reg, 0, S_VOID)

    def _builtin_realloc(self, ptr: SimPtr, new_size: int) -> SimPtr:
        nsz = max(int(new_size), 1)
        new_reg = self.alloc_region(nsz, name=f'heap_realloc({nsz})', is_heap=True)

        if isinstance(ptr, SimPtr) and not ptr.is_null and ptr.region is not None:
            old = ptr.region
            if not old.is_heap or ptr.offset != 0:
                raise SimMemoryError(
                    f'invalid realloc() on non-heap or interior pointer {ptr.region.name}+{ptr.offset}',
                )
            if not old.alive:
                raise SimMemoryError(f'use-after-free in realloc() of {old.name}')
            n_copy = min(old.size, nsz)
            new_reg.buf[:n_copy] = old.buf[:n_copy]
            old.alive = False

        return SimPtr(new_reg, 0, S_VOID)

    def _builtin_free(self, ptr: SimPtr) -> None:
        if not isinstance(ptr, SimPtr) or ptr.is_null or ptr.region is None:
            return

        reg = ptr.region
        if not reg.is_heap or ptr.offset != 0:
            raise SimMemoryError(f'invalid free() on non-heap or interior pointer {reg.name}+{ptr.offset}')
        if not reg.alive:
            raise SimMemoryError(f'double-free of {reg.name}')

        reg.alive = False

    def _builtin_memcpy(self, dst: SimPtr, src: SimPtr, n: int) -> SimPtr:
        n_int = int(n)
        if n_int > 0:
            self.check_access(src, n_int, 'memcpy(src)')
            self.check_access(dst, n_int, 'memcpy(dst)')
            dreg = check.not_none(dst.region)
            sreg = check.not_none(src.region)
            dreg.buf[dst.offset:dst.offset + n_int] = sreg.buf[src.offset:src.offset + n_int]
        return dst

    def _builtin_memset(self, dst: SimPtr, byte_val: int, n: int) -> SimPtr:
        n_int = int(n)
        if n_int > 0:
            self.check_access(dst, n_int, 'memset')
            dreg = check.not_none(dst.region)
            b = int(byte_val) & 0xFF
            dreg.buf[dst.offset:dst.offset + n_int] = bytes([b]) * n_int
        return dst

    def _builtin_strlen(self, s: SimPtr) -> int:
        if s.is_null or s.region is None:
            raise SimMemoryError('NULL pointer passed to strlen')

        reg = s.region
        if not reg.alive:
            raise SimMemoryError(f'use-after-free/scope in strlen on {reg.name!r}')

        idx = s.offset
        while idx < reg.size and reg.buf[idx] != 0:
            idx += 1

        return idx - s.offset

    def _builtin_sched_yield(self) -> int:
        return 0
