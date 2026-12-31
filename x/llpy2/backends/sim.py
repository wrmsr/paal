"""
Pure-Python C-ABI Simulator / Mini-Miri (`Llpy2Simulator`) executing typed `SModule` / `SFn` directly!

Built on the unified `x.llpy2.sema` frontend so generics (`Vec[T]`, `Slice[T]`, `HashMap[K, V]`, `Arena`),
ownership/region checks, RAII `with`, atomics, TLS, and C headers all work identically to AOT ELF64 and MIR!

Safety checks enforced dynamically at every memory access:
- NULL pointer dereference
- Out-of-bounds access (including intra-struct `Array[T, N]` sub-bounds!)
- Use-after-scope (dangling stack pointers)
- Built-in Mini-Miri heap allocator (`malloc`/`calloc`/`realloc`/`free`) catching double-free, invalid-free, and
  use-after-free / stale pointer after `realloc`!
"""
import struct
import threading
import typing as ta

from paal.tools.c.targets import TargetSpec
from paal.tools.c.targets import host_target
from paal.tools.c.types import FloatKind
from paal.tools.c.types import FloatType
from paal.tools.c.types import IntType
from paal.tools.c.types import strip_atomic
from paal.utils import check
from paal.utils import dataclasses as dc

from ..cimport import CHeaderModule
from ..decls import ExternFn
from ..decls import GlobalVar
from ..decls import get_fn_meta
from ..errors import Llpy2Error
from ..sema.builder import SemaBuilder
from ..sema.checker import OwnershipChecker
from ..sema.nodes import SAddrOf
from ..sema.nodes import SAssign
from ..sema.nodes import SAtomicKind
from ..sema.nodes import SAtomicOp
from ..sema.nodes import SAugAssign
from ..sema.nodes import SBinOp
from ..sema.nodes import SBinOpKind
from ..sema.nodes import SBoolOp
from ..sema.nodes import SBreak
from ..sema.nodes import SCall
from ..sema.nodes import SCast
from ..sema.nodes import SCmpOp
from ..sema.nodes import SCompare
from ..sema.nodes import SConst
from ..sema.nodes import SContinue
from ..sema.nodes import SCStr
from ..sema.nodes import SDeref
from ..sema.nodes import SDrop
from ..sema.nodes import SEnumMatch
from ..sema.nodes import SExpr
from ..sema.nodes import SExprStmt
from ..sema.nodes import SField
from ..sema.nodes import SFn
from ..sema.nodes import SForRange
from ..sema.nodes import SGlobal
from ..sema.nodes import SGlobalRef
from ..sema.nodes import SIf
from ..sema.nodes import SIfExp
from ..sema.nodes import SIndex
from ..sema.nodes import SIndirectCall
from ..sema.nodes import SMatch
from ..sema.nodes import SModule
from ..sema.nodes import SMove
from ..sema.nodes import SReturn
from ..sema.nodes import SStackAlloc
from ..sema.nodes import SStmt
from ..sema.nodes import SStructInit
from ..sema.nodes import SUnary
from ..sema.nodes import SUnaryOp
from ..sema.nodes import SVar
from ..sema.nodes import SVarDecl
from ..sema.nodes import SWhile
from ..sema.nodes import SWith
from ..sema.nodes import SZeroInit
from ..sema.types import S_U32
from ..sema.types import S_VOID
from ..sema.types import ArraySType
from ..sema.types import PtrSType
from ..sema.types import RefSType
from ..sema.types import ScalarSType
from ..sema.types import SemaTypeSystem
from ..sema.types import StructSType
from ..sema.types import SType
from ..sema.types import VoidSType
from ..sema.types import decay_st
from ..sema.types import is_bool_st
from ..sema.types import is_float_st
from ..sema.types import strip_atomic_st


##
# Simulator errors, control-flow signals, and provenance-carrying memory regions.


class SimMemoryError(Llpy2Error):
    """Raised by `Llpy2Simulator` on NULL dereference, out-of-bounds, use-after-scope, or use-after-free."""


class _ReturnSignal(BaseException):
    def __init__(self, value: ta.Any) -> None:
        super().__init__()
        self.value = value


class _BreakSignal(BaseException):
    pass


class _ContinueSignal(BaseException):
    pass


class _SimRegion:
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

    region: _SimRegion | None
    offset: int
    elem_ty: SType
    bound_lo: int | None = None
    bound_hi: int | None = None

    @property
    def is_null(self) -> bool:
        return self.region is None


##
# Numeric packing & C-semantics helpers.


def _scalar_fmt(ty: SType, types_sys: SemaTypeSystem) -> tuple[str, int, bool]:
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


def _wrap_int(val: int, ty: SType, types_sys: SemaTypeSystem) -> int:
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


def _c_trunc_div(a: int, b: int) -> int:
    q = abs(a) // abs(b)
    return -q if (a < 0) ^ (b < 0) else q


def _c_trunc_rem(a: int, b: int) -> int:
    return a - _c_trunc_div(a, b) * b


def _is_truthy(val: ta.Any) -> bool:
    if isinstance(val, SimPtr):
        return not val.is_null
    return bool(val)


##
# Unified `SModule` Simulator.


class Llpy2Simulator:
    """
    Executes `x.llpy2` functions directly in pure Python over `SModule` with exact C-ABI memory layouts,
    built-in Mini-Miri heap & stack safety checks, atomics, TLS, and optional static ownership checking.
    """

    def __init__(
            self,
            *,
            target: TargetSpec | None = None,
            structs: ta.Sequence[type] = (),
            globals_: ta.Sequence[GlobalVar] = (),
            externs: ta.Mapping[str, ta.Callable[..., ta.Any]] = (),  # type: ignore[assignment]
            extern_decls: ta.Sequence[ExternFn] = (),
            functions: ta.Sequence[ta.Callable[..., ta.Any]] = (),
            cheaders: ta.Sequence[CHeaderModule] = (),
            specs: ta.Mapping[str, ta.Mapping[str, int | float | bool]] | None = None,
            check_ownership: bool = True,
    ) -> None:
        super().__init__()

        self._target = target if target is not None else host_target()
        self._builder = SemaBuilder(target=self._target, cheaders=cheaders)
        self._mod = self._builder.build_module(
            module_name='<sim>',
            structs=structs,
            globals_=globals_,
            externs=extern_decls,
            functions=functions,
            specs=specs,
        )
        if check_ownership:
            OwnershipChecker().check_module(self._mod)

        self._types = self._builder.types
        self._fns: dict[str, SFn] = {f.name: f for f in self._mod.functions}
        self._extern_hooks: dict[str, ta.Callable[..., ta.Any]] = dict(externs) if externs else {}
        self._atomic_lock = threading.Lock()
        self._tls = threading.local()

        # Pointer <-> integer address map so `cast(u64, ptr)` <-> `cast(Ptr[T], addr)` round-trips cleanly!
        self._next_addr: int = 0x1000_0000
        self._region_base: dict[int, int] = {}
        self._regions_by_base: list[tuple[int, int, _SimRegion]] = []

        # Allocate globals and string literals.
        self._global_regs: dict[str, tuple[_SimRegion, SGlobal]] = {}
        self._tls_specs: dict[str, SGlobal] = {}
        self._str_pool: dict[str, SimPtr] = {}

        for sg in self._mod.globals_:
            if sg.thread_local:
                self._tls_specs[sg.name] = sg
            elif not sg.extern:
                self._global_regs[sg.name] = (self._init_global_region(sg), sg)

        # Register built-in Mini-Miri heap allocator hooks unless user supplied custom ones.
        for name, hook in (
            ('malloc', self._builtin_malloc),
            ('calloc', self._builtin_calloc),
            ('realloc', self._builtin_realloc),
            ('free', self._builtin_free),
            ('memcpy', self._builtin_memcpy),
            ('memset', self._builtin_memset),
            ('strlen', self._builtin_strlen),
            ('sched_yield', self._builtin_sched_yield),
        ):
            self._extern_hooks.setdefault(name, hook)

        # Keep inputs around so `call(..., spec=...)` can build ad-hoc specialized functions.
        self._init_structs = tuple(structs)
        self._init_globals = tuple(globals_)
        self._init_extern_decls = tuple(extern_decls)
        self._init_cheaders = tuple(cheaders)
        self._check_ownership = check_ownership

    @property
    def module(self) -> SModule:
        return self._mod

    @property
    def layout(self) -> ta.Any:
        return self._types.layout

    ##
    # Address-space & Mini-Miri heap allocation helpers.

    def _register_region(self, reg: _SimRegion) -> int:
        rid = id(reg)
        existing = self._region_base.get(rid)
        if existing is not None:
            return existing
        base = self._next_addr
        stride = ((max(reg.size, 1) + 63) // 64) * 64 + 64  # guard gap between regions
        self._next_addr += stride
        self._region_base[rid] = base
        self._regions_by_base.append((base, base + max(reg.size, 1), reg))
        return base

    def _ptr_to_int(self, p: SimPtr) -> int:
        if p.is_null or p.region is None:
            return 0
        return self._register_region(p.region) + p.offset

    def _int_to_ptr(self, addr: int, elem_ty: SType) -> SimPtr:
        if addr == 0:
            return SimPtr(None, 0, elem_ty)
        for lo, hi, reg in reversed(self._regions_by_base):
            if lo <= addr <= hi:
                return SimPtr(reg, addr - lo, elem_ty)
        raise SimMemoryError(f'cast of unknown integer address {addr:#x} to pointer')

    def _builtin_malloc(self, size: int) -> SimPtr:
        sz = max(int(size), 1)
        reg = _SimRegion(sz, name=f'heap_malloc({sz})', is_heap=True)
        self._register_region(reg)
        return SimPtr(reg, 0, S_VOID)

    def _builtin_calloc(self, nmemb: int, size: int) -> SimPtr:
        total = max(int(nmemb) * int(size), 1)
        reg = _SimRegion(total, name=f'heap_calloc({total})', is_heap=True)
        self._register_region(reg)
        return SimPtr(reg, 0, S_VOID)

    def _builtin_realloc(self, ptr: SimPtr, new_size: int) -> SimPtr:
        nsz = max(int(new_size), 1)
        new_reg = _SimRegion(nsz, name=f'heap_realloc({nsz})', is_heap=True)
        self._register_region(new_reg)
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
            self._check_access(src, n_int, 'memcpy(src)')
            self._check_access(dst, n_int, 'memcpy(dst)')
            dreg = check.not_none(dst.region)
            sreg = check.not_none(src.region)
            dreg.buf[dst.offset:dst.offset + n_int] = sreg.buf[src.offset:src.offset + n_int]
        return dst

    def _builtin_memset(self, dst: SimPtr, byte_val: int, n: int) -> SimPtr:
        n_int = int(n)
        if n_int > 0:
            self._check_access(dst, n_int, 'memset')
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

    def _init_global_region(self, sg: SGlobal) -> _SimRegion:
        sz = self._types.size_of(sg.ty)
        reg = _SimRegion(sz, name=f'global:{sg.name}')
        self._register_region(reg)
        if sg.init is not None and sg.init != 0:
            self._write_scalar(SimPtr(reg, 0, sg.ty), sg.ty, sg.init)
        return reg

    def _get_tls_region(self, name: str) -> _SimRegion:
        tbl: dict[str, _SimRegion] | None = getattr(self._tls, 'regs', None)
        if tbl is None:
            tbl = {}
            self._tls.regs = tbl
        reg = tbl.get(name)
        if reg is None:
            sg = self._tls_specs[name]
            reg = self._init_global_region(sg)
            tbl[name] = reg
        return reg

    ##
    # Public helpers: `alloc_struct` & `call`.

    def alloc_struct(self, struct_name: str, **fields: ta.Any) -> SimPtr:
        """Allocate a zero-initialized struct in simulator memory and populate named fields."""

        st = self._types.lookup_struct(struct_name)
        if st is None:
            raise Llpy2Error(f'unknown struct {struct_name!r} in Llpy2Simulator')
        sz = self._types.size_of(st)
        reg = _SimRegion(sz, name=f'alloc:{struct_name}', is_heap=True)
        self._register_region(reg)
        base = SimPtr(reg, 0, st)
        for fname, fval in fields.items():
            off, fty = self._types.field_info(st, fname)
            self._write_value(SimPtr(reg, off, fty), fty, fval)
        return base

    def call(
            self,
            fn_or_name: str | ta.Callable[..., ta.Any],
            *args: ta.Any,
            spec: ta.Mapping[str, int | float | bool] | None = None,
    ) -> ta.Any:
        if isinstance(fn_or_name, str):
            sfn = self._fns[fn_or_name]
        else:
            meta = get_fn_meta(fn_or_name)
            fname = (meta.symbol_name or meta.fn.__name__) if meta is not None else fn_or_name.__name__
            if spec:
                # Build an ad-hoc specialized SModule for this call!
                sub_sim = Llpy2Simulator(
                    target=self._target,
                    structs=self._init_structs,
                    globals_=self._init_globals,
                    externs=self._extern_hooks,
                    extern_decls=self._init_extern_decls,
                    functions=(fn_or_name,),
                    cheaders=self._init_cheaders,
                    specs={fname: spec},
                    check_ownership=self._check_ownership,
                )
                return sub_sim.call(fname, *args)
            sfn = self._fns[fname]

        return self._exec_fn(sfn, list(args))

    ##
    # Memory read/write with safety checks.

    def _check_access(self, ptr: SimPtr, size: int, op_name: str) -> _SimRegion:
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

    def _read_scalar(self, ptr: SimPtr, ty: SType) -> ta.Any:
        raw = strip_atomic_st(ty)
        if isinstance(raw, (PtrSType, RefSType)):
            reg = self._check_access(ptr, 8, 'load(ptr)')
            addr = struct.unpack_from('<Q', reg.buf, ptr.offset)[0]
            return self._int_to_ptr(addr, raw.elem)
        fmt, sz, _ = _scalar_fmt(raw, self._types)
        reg = self._check_access(ptr, sz, 'load')
        val = struct.unpack_from(fmt, reg.buf, ptr.offset)[0]
        if is_bool_st(raw):
            return bool(val)
        return val

    def _write_scalar(self, ptr: SimPtr, ty: SType, val: ta.Any) -> None:
        raw = strip_atomic_st(ty)
        if isinstance(raw, (PtrSType, RefSType)):
            reg = self._check_access(ptr, 8, 'store(ptr)')
            addr = self._ptr_to_int(val) if isinstance(val, SimPtr) else int(val)
            struct.pack_into('<Q', reg.buf, ptr.offset, addr & 0xFFFFFFFFFFFFFFFF)
            return
        fmt, sz, _ = _scalar_fmt(raw, self._types)
        reg = self._check_access(ptr, sz, 'store')
        if is_float_st(raw):
            struct.pack_into(fmt, reg.buf, ptr.offset, float(val))
        else:
            struct.pack_into(fmt, reg.buf, ptr.offset, _wrap_int(int(val), raw, self._types))

    def _read_value(self, ptr: SimPtr, ty: SType) -> ta.Any:
        if isinstance(ty, StructSType):
            sz = self._types.size_of(ty)
            reg = self._check_access(ptr, sz, f'load({ty.name})')
            copy_reg = _SimRegion(sz, name=f'val:{ty.name}')
            copy_reg.buf[:sz] = reg.buf[ptr.offset:ptr.offset + sz]
            return SimPtr(copy_reg, 0, ty)

        if isinstance(ty, ArraySType):
            sz = self._types.size_of(ty)
            return SimPtr(ptr.region, ptr.offset, ty.elem, bound_lo=ptr.offset, bound_hi=ptr.offset + sz)

        return self._read_scalar(ptr, ty)

    def _write_value(self, ptr: SimPtr, ty: SType, val: ta.Any) -> None:
        if isinstance(ty, StructSType):
            sz = self._types.size_of(ty)
            dreg = self._check_access(ptr, sz, f'store({ty.name})')
            sp = check.isinstance(val, SimPtr)
            sreg = self._check_access(sp, sz, f'copy({ty.name})')
            dreg.buf[ptr.offset:ptr.offset + sz] = sreg.buf[sp.offset:sp.offset + sz]
            return

        self._write_scalar(ptr, ty, val)

    def _convert(self, val: ta.Any, src_ty: SType, dst_ty: SType) -> ta.Any:
        clean_dst = strip_atomic_st(dst_ty)

        if isinstance(clean_dst, (StructSType, VoidSType)):
            return val

        if is_bool_st(clean_dst):
            return _is_truthy(val)

        if isinstance(clean_dst, (PtrSType, RefSType)):
            if isinstance(val, SimPtr):
                return SimPtr(val.region, val.offset, clean_dst.elem, bound_lo=val.bound_lo, bound_hi=val.bound_hi)

            return self._int_to_ptr(int(val), clean_dst.elem)

        if is_float_st(clean_dst):
            return float(val)

        if isinstance(val, SimPtr):
            return _wrap_int(self._ptr_to_int(val), clean_dst, self._types)

        return _wrap_int(int(val), clean_dst, self._types)

    ##
    # Function & statement execution.

    def _exec_fn(self, fn: SFn, args: list[ta.Any]) -> ta.Any:
        locals_map: dict[str, tuple[SimPtr, SType]] = {}
        frame_regions: list[_SimRegion] = []

        def alloc_local(name: str, ty: SType) -> SimPtr:
            sz = self._types.size_of(ty)
            reg = _SimRegion(sz, name=f'{fn.name}:{name}')
            self._register_region(reg)
            frame_regions.append(reg)
            p = SimPtr(reg, 0, ty)
            locals_map[name] = (p, ty)
            return p

        for p, av in zip(fn.params, args):
            slot = alloc_local(p.name, p.ty)
            self._write_value(slot, p.ty, self._convert(av, p.ty, p.ty))

        try:
            self._exec_stmts(fn.body, locals_map, frame_regions, alloc_local)
            if fn.name == 'main' and not isinstance(fn.ret_ty, VoidSType):
                return 0
            return None
        except _ReturnSignal as sig:
            ret_val = sig.value
            # By-value struct returns copy out of the callee stack frame before frame regions die!
            if isinstance(fn.ret_ty, StructSType) and isinstance(ret_val, SimPtr):
                ret_val = self._read_value(ret_val, fn.ret_ty)
            return ret_val
        finally:
            for reg in frame_regions:
                reg.alive = False

    def _exec_stmts(
            self,
            stmts: tuple[SStmt, ...],
            locals_map: dict[str, tuple[SimPtr, SType]],
            frame_regions: list[_SimRegion],
            alloc_local: ta.Callable[[str, SType], SimPtr],
    ) -> None:
        for stmt in stmts:
            self._exec_stmt(stmt, locals_map, frame_regions, alloc_local)

    def _exec_stmt(
            self,
            stmt: SStmt,
            locals_map: dict[str, tuple[SimPtr, SType]],
            frame_regions: list[_SimRegion],
            alloc_local: ta.Callable[[str, SType], SimPtr],
    ) -> None:
        if isinstance(stmt, SExprStmt):
            self._eval_expr(stmt.expr, locals_map, frame_regions)
            return

        if isinstance(stmt, SVarDecl):
            slot = alloc_local(stmt.name, stmt.ty)
            if stmt.init is not None:
                v = self._eval_expr(stmt.init, locals_map, frame_regions)
                self._write_value(slot, stmt.ty, self._convert(v, stmt.init.ty, stmt.ty))
            return

        if isinstance(stmt, SAssign):
            v = self._eval_expr(stmt.value, locals_map, frame_regions)
            ptr, lty = self._eval_lval(stmt.target, locals_map, frame_regions)
            self._write_value(ptr, lty, self._convert(v, stmt.value.ty, lty))
            return

        if isinstance(stmt, SAugAssign):
            ptr, lty = self._eval_lval(stmt.target, locals_map, frame_regions)
            cur = self._read_value(ptr, lty)
            rhs = self._eval_expr(stmt.value, locals_map, frame_regions)
            res = self._eval_binop(stmt.op, cur, strip_atomic_st(lty), rhs, stmt.value.ty, stmt.common_ty, stmt.ptr_stride, 0)  # noqa: E501
            self._write_value(ptr, lty, self._convert(res, stmt.common_ty, lty))
            return

        if isinstance(stmt, SDrop):
            if stmt.exit_fn is not None and stmt.exit_fn in self._fns:
                slot, vty = locals_map[stmt.var_name]
                arg = self._read_value(slot, vty) if isinstance(vty, RefSType) else slot
                self._exec_fn(self._fns[stmt.exit_fn], [arg])
            return

        if isinstance(stmt, SReturn):
            val = self._eval_expr(stmt.value, locals_map, frame_regions) if stmt.value is not None else None
            raise _ReturnSignal(val)

        if isinstance(stmt, SIf):
            cond = self._eval_expr(stmt.cond, locals_map, frame_regions)
            branch = stmt.body if _is_truthy(cond) else stmt.orelse
            self._exec_stmts(branch, locals_map, frame_regions, alloc_local)
            return

        if isinstance(stmt, SWhile):
            while _is_truthy(self._eval_expr(stmt.cond, locals_map, frame_regions)):
                try:
                    self._exec_stmts(stmt.body, locals_map, frame_regions, alloc_local)
                except _BreakSignal:
                    break
                except _ContinueSignal:
                    continue
            return

        if isinstance(stmt, SForRange):
            start_v = int(self._eval_expr(stmt.start, locals_map, frame_regions))
            stop_v = int(self._eval_expr(stmt.stop, locals_map, frame_regions))
            step_v = int(self._eval_expr(stmt.step, locals_map, frame_regions))
            if stmt.var_name in locals_map:
                islot, ity = locals_map[stmt.var_name]
            else:
                ity = stmt.var_ty
                islot = alloc_local(stmt.var_name, ity)
            self._write_value(islot, ity, start_v)
            while True:
                cur_i = int(self._read_value(islot, ity))
                if (cur_i <= stop_v) if stmt.step_negative else (cur_i >= stop_v):
                    break
                try:
                    self._exec_stmts(stmt.body, locals_map, frame_regions, alloc_local)
                except _BreakSignal:
                    break
                except _ContinueSignal:
                    pass
                nxt = int(self._read_value(islot, ity)) + step_v
                self._write_value(islot, ity, nxt)
            return

        if isinstance(stmt, SMatch):
            subj = int(self._eval_expr(stmt.subject, locals_map, frame_regions))
            matched = False
            for c in stmt.cases:
                if subj in c.values:
                    self._exec_stmts(c.body, locals_map, frame_regions, alloc_local)
                    matched = True
                    break
            if not matched and stmt.default_body is not None:
                self._exec_stmts(stmt.default_body, locals_map, frame_regions, alloc_local)
            return

        if isinstance(stmt, SEnumMatch):
            subj_p = check.isinstance(self._eval_expr(stmt.subject, locals_map, frame_regions), SimPtr)
            tag_val = int(self._read_scalar(subj_p, S_U32))
            matched = False

            for arm in stmt.arms:
                if arm.tag != tag_val:
                    continue

                matched = True
                saved_binding: tuple[SimPtr, SType] | None = None
                try:
                    if arm.binding_name is not None and arm.binding_ty is not None:
                        saved_binding = locals_map.get(arm.binding_name)
                        pptr = SimPtr(
                            subj_p.region,
                            subj_p.offset + arm.payload_offset,
                            arm.binding_ty,
                            bound_lo=subj_p.bound_lo,
                            bound_hi=subj_p.bound_hi,
                        )
                        pval = self._read_value(pptr, arm.binding_ty)
                        bslot = alloc_local(arm.binding_name, arm.binding_ty)
                        self._write_value(bslot, arm.binding_ty, pval)
                        locals_map[arm.binding_name] = (bslot, arm.binding_ty)

                    self._exec_stmts(arm.body, locals_map, frame_regions, alloc_local)
                finally:
                    if arm.binding_name is not None:
                        if saved_binding is None:
                            locals_map.pop(arm.binding_name, None)
                        else:
                            locals_map[arm.binding_name] = saved_binding

                break

            if not matched and stmt.default_body is not None:
                self._exec_stmts(stmt.default_body, locals_map, frame_regions, alloc_local)
            return

        if isinstance(stmt, SWith):
            entered: list[tuple[SimPtr, str | None]] = []
            saved_vars: dict[str, tuple[SimPtr, SType] | None] = {}
            try:
                for it in stmt.items:
                    gv = self._eval_expr(it.guard_expr, locals_map, frame_regions)
                    sz = self._types.size_of(it.guard_ty)
                    greg = _SimRegion(sz, name=f'guard:{it.guard_ty.name}')
                    self._register_region(greg)
                    frame_regions.append(greg)
                    gptr = SimPtr(greg, 0, it.guard_ty)
                    self._write_value(gptr, it.guard_ty, gv)

                    if it.enter_fn is not None and it.enter_fn in self._fns:
                        self._exec_fn(self._fns[it.enter_fn], [gptr])

                    if it.var_name is not None and it.var_ty is not None:
                        saved_vars[it.var_name] = locals_map.get(it.var_name)
                        pslot = alloc_local(f'__with_{it.var_name}', it.var_ty)
                        self._write_value(pslot, it.var_ty, gptr)
                        locals_map[it.var_name] = (pslot, it.var_ty)

                    entered.append((gptr, it.exit_fn))

                self._exec_stmts(stmt.body, locals_map, frame_regions, alloc_local)
            finally:
                for gptr, exit_fn in reversed(entered):
                    if exit_fn is not None and exit_fn in self._fns:
                        self._exec_fn(self._fns[exit_fn], [gptr])
                for vn, prev in saved_vars.items():
                    if prev is None:
                        locals_map.pop(vn, None)
                    else:
                        locals_map[vn] = prev
            return

        if isinstance(stmt, SBreak):
            raise _BreakSignal

        if isinstance(stmt, SContinue):
            raise _ContinueSignal

        raise Llpy2Error(f'unsupported statement in Llpy2Simulator: {type(stmt).__name__}')

    ##
    # Expression & lvalue evaluation.

    def _eval_lval(
            self,
            expr: SExpr,
            locals_map: dict[str, tuple[SimPtr, SType]],
            frame_regions: list[_SimRegion],
    ) -> tuple[SimPtr, SType]:
        if isinstance(expr, SVar):
            return locals_map[expr.name]

        if isinstance(expr, SGlobalRef):
            if expr.thread_local:
                reg = self._get_tls_region(expr.name)
                return SimPtr(reg, 0, expr.ty), expr.ty
            reg, _ = self._global_regs[expr.name]
            return SimPtr(reg, 0, expr.ty), expr.ty

        if isinstance(expr, SField):
            if expr.via_ptr:
                base_p = check.isinstance(self._eval_expr(expr.base, locals_map, frame_regions), SimPtr)
            else:
                base_p, _ = self._eval_lval(expr.base, locals_map, frame_regions)
            if base_p.is_null:
                raise SimMemoryError(f'NULL pointer dereference accessing field {expr.field!r}')
            fld_ptr = SimPtr(base_p.region, base_p.offset + expr.offset, expr.ty, bound_lo=base_p.bound_lo, bound_hi=base_p.bound_hi)  # noqa: E501
            return fld_ptr, expr.ty

        if isinstance(expr, SIndex):
            base_p = check.isinstance(self._eval_expr(expr.base, locals_map, frame_regions), SimPtr)
            idx = int(self._eval_expr(expr.index, locals_map, frame_regions))
            if base_p.is_null:
                raise SimMemoryError('NULL pointer dereference in indexing')
            elem_p = SimPtr(
                base_p.region,
                base_p.offset + idx * expr.stride,
                expr.ty,
                bound_lo=base_p.bound_lo,
                bound_hi=base_p.bound_hi,
            )
            return elem_p, expr.ty

        if isinstance(expr, SDeref):
            p = check.isinstance(self._eval_expr(expr.ptr, locals_map, frame_regions), SimPtr)
            return SimPtr(p.region, p.offset, expr.ty, bound_lo=p.bound_lo, bound_hi=p.bound_hi), expr.ty

        raise Llpy2Error(f'expression not addressable in Llpy2Simulator: {type(expr).__name__}')

    def _eval_expr(
            self,
            expr: SExpr,
            locals_map: dict[str, tuple[SimPtr, SType]],
            frame_regions: list[_SimRegion],
    ) -> ta.Any:
        if isinstance(expr, SConst):
            if isinstance(expr.ty, (PtrSType, RefSType)):
                return self._int_to_ptr(int(expr.value or 0), expr.ty.elem)
            return expr.value

        if isinstance(expr, SCStr):
            existing = self._str_pool.get(expr.text)
            if existing is None:
                raw = expr.text.encode('utf-8') + b'\x00'
                reg = _SimRegion(len(raw), name=f'cstr:{expr.text!r}')
                reg.buf[: len(raw)] = raw
                self._register_region(reg)
                existing = SimPtr(reg, 0, expr.ty.elem if isinstance(expr.ty, PtrSType) else S_VOID)
                self._str_pool[expr.text] = existing
            return existing

        if isinstance(expr, (SVar, SGlobalRef, SField, SIndex, SDeref)):
            ptr, ty = self._eval_lval(expr, locals_map, frame_regions)
            return self._read_value(ptr, ty)

        if isinstance(expr, SAddrOf):
            if isinstance(expr.target, (SVar, SGlobalRef, SField, SIndex, SDeref)):
                ptr, _ = self._eval_lval(expr.target, locals_map, frame_regions)
                return ptr
            return self._eval_expr(expr.target, locals_map, frame_regions)

        if isinstance(expr, SMove):
            return self._eval_expr(expr.target, locals_map, frame_regions)

        if isinstance(expr, SUnary):
            v = self._eval_expr(expr.operand, locals_map, frame_regions)
            if expr.op is SUnaryOp.NOT:
                return not _is_truthy(v)
            if expr.op is SUnaryOp.NEG:
                return -float(v) if is_float_st(expr.ty) else _wrap_int(-int(v), expr.ty, self._types)
            return _wrap_int(~int(v), expr.ty, self._types)

        if isinstance(expr, SBinOp):
            lv = self._eval_expr(expr.lhs, locals_map, frame_regions)
            rv = self._eval_expr(expr.rhs, locals_map, frame_regions)
            return self._eval_binop(
                expr.op,
                lv,
                expr.lhs.ty,
                rv,
                expr.rhs.ty,
                expr.ty,
                expr.ptr_stride,
                expr.ptr_diff_stride,
            )

        if isinstance(expr, SBoolOp):
            for v_expr in expr.values:
                b = _is_truthy(self._eval_expr(v_expr, locals_map, frame_regions))
                if expr.is_and and not b:
                    return False
                if not expr.is_and and b:
                    return True
            return expr.is_and

        if isinstance(expr, SCompare):
            left_v = self._eval_expr(expr.operands[0], locals_map, frame_regions)
            left_ty = expr.operands[0].ty
            for op, r_expr, cty in zip(expr.ops, expr.operands[1:], expr.common_tys):
                right_v = self._eval_expr(r_expr, locals_map, frame_regions)
                lc = self._convert(left_v, left_ty, cty)
                rc = self._convert(right_v, r_expr.ty, cty)
                if isinstance(lc, SimPtr) or isinstance(rc, SimPtr):
                    la = self._ptr_to_int(lc) if isinstance(lc, SimPtr) else int(lc)
                    ra = self._ptr_to_int(rc) if isinstance(rc, SimPtr) else int(rc)
                    ok = self._cmp_vals(op, la, ra)
                else:
                    ok = self._cmp_vals(op, lc, rc)
                if not ok:
                    return False
                left_v = right_v
                left_ty = r_expr.ty
            return True

        if isinstance(expr, SIfExp):
            cond = self._eval_expr(expr.cond, locals_map, frame_regions)
            chosen = expr.if_true if _is_truthy(cond) else expr.if_false
            return self._convert(self._eval_expr(chosen, locals_map, frame_regions), chosen.ty, expr.ty)

        if isinstance(expr, SCall):
            arg_vs = [self._eval_expr(a, locals_map, frame_regions) for a in expr.args]
            if not expr.is_extern and expr.callee_name in self._fns:
                return self._exec_fn(self._fns[expr.callee_name], arg_vs)
            hook = self._extern_hooks.get(expr.callee_name)
            if hook is None:
                raise Llpy2Error(f'extern function {expr.callee_name!r} has no hook in Llpy2Simulator')
            return hook(*arg_vs)

        if isinstance(expr, SIndirectCall):
            callee = self._eval_expr(expr.callee, locals_map, frame_regions)
            arg_vs = [self._eval_expr(a, locals_map, frame_regions) for a in expr.args]
            if callable(callee):
                return callee(*arg_vs)
            raise Llpy2Error(f'indirect call target is not callable in Llpy2Simulator: {callee!r}')

        if isinstance(expr, SStructInit):
            sz = self._types.size_of(expr.ty)
            reg = _SimRegion(sz, name=f'tmp:{expr.struct_name}')
            self._register_region(reg)
            frame_regions.append(reg)
            base = SimPtr(reg, 0, expr.ty)
            for fi in expr.field_inits:
                fv = self._eval_expr(fi.value, locals_map, frame_regions)
                self._write_value(SimPtr(reg, fi.offset, fi.ty), fi.ty, self._convert(fv, fi.value.ty, fi.ty))
            return base

        if isinstance(expr, SCast):
            v = self._eval_expr(expr.value, locals_map, frame_regions)
            return self._convert(v, expr.value.ty, expr.ty)

        if isinstance(expr, SZeroInit):
            sz = self._types.size_of(expr.ty)

            if isinstance(expr.ty, (StructSType, ArraySType)):
                reg = _SimRegion(sz, name='zero_init')
                self._register_region(reg)
                frame_regions.append(reg)
                return SimPtr(reg, 0, expr.ty)

            if isinstance(expr.ty, (PtrSType, RefSType)):
                return SimPtr(None, 0, expr.ty.elem)

            return 0.0 if is_float_st(expr.ty) else 0

        if isinstance(expr, SStackAlloc):
            reg = _SimRegion(expr.size, name='stack_alloc')
            self._register_region(reg)
            frame_regions.append(reg)
            return SimPtr(reg, 0, S_VOID)

        if isinstance(expr, SAtomicOp):
            return self._eval_atomic(expr, locals_map, frame_regions)

        raise Llpy2Error(f'unsupported expression in Llpy2Simulator: {type(expr).__name__}')

    def _eval_binop(
            self,
            op: SBinOpKind,
            lv: ta.Any,
            lty: SType,
            rv: ta.Any,
            rty: SType,
            out_ty: SType,
            ptr_stride: int,
            ptr_diff_stride: int,
    ) -> ta.Any:
        if ptr_stride:
            lp = check.isinstance(lv, SimPtr)
            delta = int(rv) * ptr_stride
            if op is SBinOpKind.SUB:
                delta = -delta
            return SimPtr(lp.region, lp.offset + delta, lp.elem_ty, bound_lo=lp.bound_lo, bound_hi=lp.bound_hi)

        if ptr_diff_stride:
            la = self._ptr_to_int(check.isinstance(lv, SimPtr))
            ra = self._ptr_to_int(check.isinstance(rv, SimPtr))
            return _c_trunc_div(la - ra, ptr_diff_stride)

        if is_float_st(out_ty):
            a, b = float(lv), float(rv)

            if op is SBinOpKind.ADD:
                return a + b

            if op is SBinOpKind.SUB:
                return a - b

            if op is SBinOpKind.MUL:
                return a * b

            if op is SBinOpKind.DIV:
                return a / b

            raise Llpy2Error(f'unsupported float binop: {op}')

        a_i = _wrap_int(int(self._convert(lv, lty, out_ty)), out_ty, self._types)
        b_i = _wrap_int(int(self._convert(rv, rty, out_ty)), out_ty, self._types)

        if op is SBinOpKind.ADD:
            res = a_i + b_i

        elif op is SBinOpKind.SUB:
            res = a_i - b_i

        elif op is SBinOpKind.MUL:
            res = a_i * b_i

        elif op is SBinOpKind.DIV:
            res = _c_trunc_div(a_i, b_i)

        elif op is SBinOpKind.REM:
            res = _c_trunc_rem(a_i, b_i)

        elif op is SBinOpKind.AND:
            res = a_i & b_i

        elif op is SBinOpKind.OR:
            res = a_i | b_i

        elif op is SBinOpKind.XOR:
            res = a_i ^ b_i

        elif op is SBinOpKind.SHL:
            res = a_i << (b_i & 63)

        elif op is SBinOpKind.SHR:
            res = a_i >> (b_i & 63)

        else:
            raise Llpy2Error(f'unsupported int binop: {op}')
        return _wrap_int(res, out_ty, self._types)

    def _cmp_vals(self, op: SCmpOp, a: ta.Any, b: ta.Any) -> bool:
        if op is SCmpOp.EQ:
            return bool(a == b)

        if op is SCmpOp.NE:
            return bool(a != b)

        if op is SCmpOp.LT:
            return bool(a < b)

        if op is SCmpOp.LE:
            return bool(a <= b)

        if op is SCmpOp.GT:
            return bool(a > b)

        if op is SCmpOp.GE:
            return bool(a >= b)

        raise Llpy2Error(f'unsupported compare op: {op}')

    def _eval_atomic(
            self,
            expr: SAtomicOp,
            locals_map: dict[str, tuple[SimPtr, SType]],
            frame_regions: list[_SimRegion],
    ) -> ta.Any:
        if expr.kind is SAtomicKind.FENCE:
            with self._atomic_lock:
                return None

        pe = check.not_none(expr.ptr)
        ptr = check.isinstance(self._eval_expr(pe, locals_map, frame_regions), SimPtr)
        pt = decay_st(pe.ty)
        elem_ty = strip_atomic_st(pt.elem) if isinstance(pt, (PtrSType, RefSType)) else expr.ty

        with self._atomic_lock:
            if expr.kind is SAtomicKind.LOAD:
                return self._read_scalar(ptr, elem_ty)

            if expr.kind is SAtomicKind.STORE:
                ve = check.not_none(expr.value)
                v = self._convert(self._eval_expr(ve, locals_map, frame_regions), ve.ty, elem_ty)
                self._write_scalar(ptr, elem_ty, v)
                return None

            if expr.kind in (SAtomicKind.ADD, SAtomicKind.SUB, SAtomicKind.XCHG):
                ve = check.not_none(expr.value)
                old = self._read_scalar(ptr, elem_ty)
                dv = self._convert(self._eval_expr(ve, locals_map, frame_regions), ve.ty, elem_ty)
                if expr.kind is SAtomicKind.ADD:
                    nxt = _wrap_int(int(old) + int(dv), elem_ty, self._types)
                elif expr.kind is SAtomicKind.SUB:
                    nxt = _wrap_int(int(old) - int(dv), elem_ty, self._types)
                else:
                    nxt = dv
                self._write_scalar(ptr, elem_ty, nxt)
                return old

            if expr.kind is SAtomicKind.CAS:
                exp_p = check.isinstance(
                    self._eval_expr(check.not_none(expr.expected_ptr), locals_map, frame_regions),
                    SimPtr,
                )
                des_e = check.not_none(expr.value)
                des = self._convert(self._eval_expr(des_e, locals_map, frame_regions), des_e.ty, elem_ty)
                cur = self._read_scalar(ptr, elem_ty)
                exp = self._read_scalar(exp_p, elem_ty)
                if cur == exp:
                    self._write_scalar(ptr, elem_ty, des)
                    return True
                self._write_scalar(exp_p, elem_ty, cur)
                return False

        raise Llpy2Error(f'unsupported atomic op in Llpy2Simulator: {expr.kind}')
