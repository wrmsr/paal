"""
Runtime dual-mode execution & pure-Python ABI simulator (`Llpy2Simulator`) for `x.llpy2`!

Executes `@ll.fn` / `@ll.struct` code directly in Python WITHOUT compiling to machine code — backed by real
`bytearray` memory regions laid out with the exact target `paal.tools.c.types.LayoutCalculator` ABI:
- Bit-for-bit C ABI struct/union/array layout (`sizeof`, `alignof`, `offsetof`, pointer arithmetic, type-punning casts)
- Exact fixed-width signed/unsigned integer wrapping & C truncation-toward-zero division
- Full `addr_of(...)` on stack locals, struct fields, array elements, `global_var`, and `thread_local`
- Memory-safety checks: catches NULL dereference, out-of-bounds pointer/array access, and use-after-scope dangling
  stack pointers (a lightweight pure-Python Miri for `llpy2`!)
- Thread-safe `Atomic[T]` RMW/CAS and `threading.local()`-backed `thread_local` variables
- Full `with Guard(...)` RAII scope unwinding on fallthrough, early `return`, `break`, and `continue`
- Pluggable Python hooks (`externs={...}`) for external C functions
"""
import ast
import inspect
import struct
import textwrap
import threading
import types
import typing as ta

from paal.tools.c.targets import TargetSpec
from paal.tools.c.targets import host_target
from paal.tools.c.types import C_BOOL
from paal.tools.c.types import C_DOUBLE
from paal.tools.c.types import C_FLOAT
from paal.tools.c.types import C_LONG
from paal.tools.c.types import C_SCHAR
from paal.tools.c.types import C_ULONG
from paal.tools.c.types import C_VOID
from paal.tools.c.types import C_VOID_PTR
from paal.tools.c.types import ArrayType
from paal.tools.c.types import CType
from paal.tools.c.types import FloatKind
from paal.tools.c.types import FloatType
from paal.tools.c.types import FuncParamType
from paal.tools.c.types import FuncType
from paal.tools.c.types import IntType
from paal.tools.c.types import LayoutCalculator
from paal.tools.c.types import PtrType
from paal.tools.c.types import RecordRefType
from paal.tools.c.types import RecordRegistry
from paal.tools.c.types import VoidType
from paal.tools.c.types import as_int_type
from paal.tools.c.types import decay_type
from paal.tools.c.types import is_float_type
from paal.tools.c.types import is_integer_type
from paal.tools.c.types import strip_atomic
from paal.utils import check
from paal.utils import dataclasses as dc

from .cimport import CHeaderModule
from .decls import GlobalVar
from .decls import get_fn_meta
from .errors import Llpy2Error
from .types import SCALAR_TYPES
from .types import LlAtomicType
from .types import LlTypeBridge
from .types import StructSpec
from .types import get_struct_spec


##


class SimMemoryError(Llpy2Error):
    """Raised by `Llpy2Simulator` on NULL dereference, out-of-bounds access, or use-after-scope."""


class _ReturnSignal(BaseException):
    def __init__(self, value: _SimVal | None) -> None:
        super().__init__()
        self.value = value


class _BreakSignal(BaseException):
    pass


class _ContinueSignal(BaseException):
    pass


class _SimRegion:
    __slots__ = ('buf', 'alive', 'name')

    def __init__(self, size: int, name: str = '<mem>') -> None:
        self.buf = bytearray(max(size, 1))
        self.alive = True
        self.name = name


@dc.dataclass(frozen=True, slots=True)
class SimPtr:
    """Provenance-carrying simulated pointer (`region`, `offset`, `elem_ty`)."""

    region: _SimRegion | None
    offset: int
    elem_ty: CType

    @property
    def is_null(self) -> bool:
        return self.region is None


@dc.dataclass(frozen=True, slots=True)
class _SimVal:
    val: int | float | SimPtr
    ty: CType


@dc.dataclass(frozen=True, slots=True)
class _SimLVal:
    ptr: SimPtr
    ty: CType


def _int_fmt(ty: IntType, layout: LayoutCalculator) -> tuple[str, int, bool]:
    sz = layout.size_of(ty)
    if ty.is_bool:
        return ('<B', 1, False)
    if sz == 1:
        return ('<b' if ty.signed else '<B', 1, ty.signed)
    if sz == 2:
        return ('<h' if ty.signed else '<H', 2, ty.signed)
    if sz == 4:
        return ('<i' if ty.signed else '<I', 4, ty.signed)
    return ('<q' if ty.signed else '<Q', 8, ty.signed)


def _wrap_int(val: int, ty: IntType, layout: LayoutCalculator) -> int:
    if ty.is_bool:
        return 1 if val != 0 else 0
    bits = layout.size_of(ty) * 8
    mask = (1 << bits) - 1
    raw = val & mask
    if ty.signed and raw >= (1 << (bits - 1)):
        return raw - (1 << bits)
    return raw


def _c_div(a: int, b: int) -> int:
    if b == 0:
        raise SimMemoryError('integer division by zero in llpy2 simulator')
    q = abs(a) // abs(b)
    return -q if ((a < 0) != (b < 0)) else q


def _c_rem(a: int, b: int) -> int:
    return a - _c_div(a, b) * b


_AST_CACHE: dict[types.FunctionType, ast.FunctionDef] = {}


def _get_ast(fn: types.FunctionType) -> ast.FunctionDef:
    cached = _AST_CACHE.get(fn)
    if cached is not None:
        return cached
    src = textwrap.dedent(inspect.getsource(fn))
    tree = ast.parse(src)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            _AST_CACHE[fn] = node
            return node
    raise Llpy2Error(f'could not parse AST for {fn.__qualname__}')


class Llpy2Simulator:
    """
    Pure-Python dual-mode runtime executor for `x.llpy2` functions & structs with exact C-ABI memory layout and
    memory-safety checking.
    """

    def __init__(
            self,
            *,
            target: TargetSpec | None = None,
            structs: ta.Sequence[type] = (),
            globals_: ta.Sequence[GlobalVar] = (),
            functions: ta.Sequence[ta.Callable[..., ta.Any]] = (),
            cheaders: ta.Sequence[CHeaderModule] = (),
            externs: ta.Mapping[str, ta.Callable[..., ta.Any]] = (),  # type: ignore[assignment]
            specs: ta.Mapping[str, ta.Mapping[str, int | float | bool]] | None = None,
    ) -> None:
        super().__init__()

        self._target = target if target is not None else host_target()
        self._records = cheaders[0].records if cheaders else RecordRegistry()
        self._layout = LayoutCalculator(self._target, self._records)
        self._bridge = LlTypeBridge(self._records)
        self._externs = dict(externs) if externs else {}
        self._specs = {k: dict(v) for k, v in (specs or {}).items()}
        self._c_consts: dict[str, int] = {}
        self._atomic_lock = threading.Lock()
        self._tls = threading.local()

        # Pointer provenance table (integer address <-> (region, offset)) for storing pointers in bytearrays!
        self._ptr_lock = threading.Lock()
        self._next_ptr_id = 0x10000
        self._id_to_region: dict[int, tuple[_SimRegion, int]] = {}
        self._region_base: dict[int, int] = {}  # id(region) -> synthetic base address

        for ch in cheaders:
            if ch.records is not self._records:
                raise Llpy2Error('multiple CHeaderModules with distinct RecordRegistries are not yet merged')
            for tname, ref in ch.struct_tags.items():
                self._bridge.register_c_record(tname, ref)
            for td_name, td_ty in ch.typedefs.items():
                if isinstance(td_ty, RecordRefType):
                    self._bridge.register_c_record(td_name, td_ty)
            self._c_consts.update(ch.constants)

        for scls in structs:
            sp = get_struct_spec(scls)
            if sp is None:
                raise Llpy2Error(f'{scls!r} is not decorated with @ll.struct')
            ns = vars(inspect.getmodule(scls)) if inspect.getmodule(scls) is not None else {}
            self._bridge.resolve_struct(sp, ns)

        self._globals: dict[str, tuple[GlobalVar, CType, _SimRegion | None]] = {}
        for gv in globals_:
            self._register_global(gv, {})

        self._fns: dict[str, types.FunctionType] = {}
        for f in functions:
            if isinstance(f, types.FunctionType):
                meta = get_fn_meta(f)
                self._fns[f.__name__] = f
                if meta is not None and meta.symbol_name:
                    self._fns[meta.symbol_name] = f

    @property
    def layout(self) -> LayoutCalculator:
        return self._layout

    def alloc_struct(self, cls_or_name: type | str, **fields: ta.Any) -> SimPtr:
        """Allocate a zero-initialized struct region in the simulator and return a typed `SimPtr` to it."""

        if isinstance(cls_or_name, str):
            rref = check.not_none(self._bridge.lookup_c_record(cls_or_name))
        else:
            sp = check.not_none(get_struct_spec(cls_or_name))
            ns = vars(inspect.getmodule(cls_or_name)) if inspect.getmodule(cls_or_name) is not None else {}
            rref = self._bridge.resolve_struct(sp, ns)
        rl = self._layout.record_layout(rref.record_id)
        reg = self._new_region(rl.size, name=f'heap:{rref.tag}')
        ptr = SimPtr(reg, 0, rref)
        for fname, fval in fields.items():
            fl = rl.by_name[fname]
            self._write_mem(SimPtr(reg, fl.offset, fl.ty), fl.ty, self._box_py_arg(fval, fl.ty))
        return ptr

    def read_field(self, ptr: SimPtr, field_name: str) -> ta.Any:
        rref = check.isinstance(ptr.elem_ty, RecordRefType)
        fl = self._layout.record_layout(rref.record_id).by_name[field_name]
        sv = self._read_mem(SimPtr(ptr.region, ptr.offset + fl.offset, fl.ty), fl.ty)
        return self._unbox_to_py(sv)

    def call(
            self,
            fn_or_name: str | ta.Callable[..., ta.Any],
            *args: ta.Any,
            spec: ta.Mapping[str, int | float | bool] | None = None,
    ) -> ta.Any:
        """Execute a `@ll.fn` directly in the pure-Python ABI simulator and return its Python result."""

        if isinstance(fn_or_name, str):
            fn_obj = self._fns[fn_or_name]
        elif isinstance(fn_or_name, types.FunctionType):
            fn_obj = fn_or_name
        else:
            raise Llpy2Error(f'expected function or name, got {fn_or_name!r}')

        meta = get_fn_meta(fn_obj)
        fname = (meta.symbol_name or fn_obj.__name__) if meta is not None else fn_obj.__name__
        eff_spec = (
            dict(spec)
            if spec is not None
            else dict(self._specs.get(fname, self._specs.get(fn_obj.__name__, {})))
        )
        fdef = _get_ast(fn_obj)
        ns = self._build_ns(fn_obj)
        ftype = self._resolve_func_sig(fdef, ns, set(eff_spec))
        sim_args = [self._box_py_arg(a, p.ty) for a, p in zip(args, ftype.params)]
        res = self._exec_function(fdef, ns, ftype, sim_args, eff_spec)
        return None if res is None else self._unbox_to_py(res)

    ##
    # Memory & pointer representation.

    def _new_region(self, size: int, *, name: str) -> _SimRegion:
        reg = _SimRegion(size, name=name)
        with self._ptr_lock:
            base = self._next_ptr_id
            # Reserve address range rounded up to 64 bytes so pointer arithmetic stays disjoint!
            stride = max(64, (size + 63) & ~63)
            self._next_ptr_id += stride
            self._region_base[id(reg)] = base
            self._id_to_region[base] = (reg, 0)
        return reg

    def _ptr_to_addr(self, p: SimPtr) -> int:
        if p.region is None:
            return 0
        with self._ptr_lock:
            base = self._region_base.get(id(p.region))
            if base is None:
                base = self._next_ptr_id
                self._next_ptr_id += max(64, (len(p.region.buf) + 63) & ~63)
                self._region_base[id(p.region)] = base
                self._id_to_region[base] = (p.region, 0)
            addr = base + p.offset
            self._id_to_region[addr] = (p.region, p.offset)
            return addr

    def _addr_to_ptr(self, addr: int, elem_ty: CType) -> SimPtr:
        if addr == 0:
            return SimPtr(None, 0, elem_ty)
        with self._ptr_lock:
            hit = self._id_to_region.get(addr)
            if hit is not None:
                return SimPtr(hit[0], hit[1], elem_ty)
            # Search region base ranges for interior pointer computed via integer arithmetic.
            for base, (reg, off0) in self._id_to_region.items():
                if off0 == 0 and base <= addr < base + len(reg.buf):
                    return SimPtr(reg, addr - base, elem_ty)
        raise SimMemoryError(f'invalid pointer address {hex(addr)} in llpy2 simulator')

    def _check_access(self, ptr: SimPtr, size: int) -> tuple[_SimRegion, int]:
        if ptr.region is None:
            raise SimMemoryError('NULL pointer dereference in llpy2 simulator')
        if not ptr.region.alive:
            raise SimMemoryError(f'use-after-scope / dangling pointer access to {ptr.region.name!r}')
        if ptr.offset < 0 or ptr.offset + size > len(ptr.region.buf):
            raise SimMemoryError(
                f'out-of-bounds memory access in {ptr.region.name!r}: '
                f'offset={ptr.offset}, size={size}, region_len={len(ptr.region.buf)}',
            )
        return ptr.region, ptr.offset

    def _read_mem(self, ptr: SimPtr, ty: CType) -> _SimVal:
        if isinstance(ty, (RecordRefType, ArrayType)):
            return _SimVal(SimPtr(ptr.region, ptr.offset, ty), ty)
        raw = strip_atomic(ty)
        if isinstance(raw, PtrType):
            reg, off = self._check_access(ptr, 8)
            addr = struct.unpack_from('<Q', reg.buf, off)[0]
            return _SimVal(self._addr_to_ptr(addr, raw.pointee), raw)
        if isinstance(raw, FloatType):
            fmt, sz = ('<f', 4) if raw.kind is FloatKind.FLOAT else ('<d', 8)
            reg, off = self._check_access(ptr, sz)
            return _SimVal(float(struct.unpack_from(fmt, reg.buf, off)[0]), raw)
        it = as_int_type(raw)
        if it is not None:
            fmt, sz, _ = _int_fmt(it, self._layout)
            reg, off = self._check_access(ptr, sz)
            return _SimVal(int(struct.unpack_from(fmt, reg.buf, off)[0]), raw)
        raise Llpy2Error(f'cannot read type {ty!r} in simulator')

    def _write_mem(self, ptr: SimPtr, ty: CType, val: _SimVal) -> None:
        if isinstance(ty, RecordRefType):
            sz = self._layout.size_of(ty)
            dreg, doff = self._check_access(ptr, sz)
            sptr = check.isinstance(val.val, SimPtr)
            sreg, soff = self._check_access(sptr, sz)
            dreg.buf[doff:doff + sz] = sreg.buf[soff:soff + sz]
            return
        raw = strip_atomic(ty)
        cv = self._convert(val, raw)
        if isinstance(raw, PtrType):
            reg, off = self._check_access(ptr, 8)
            addr = self._ptr_to_addr(check.isinstance(cv.val, SimPtr))
            struct.pack_into('<Q', reg.buf, off, addr)
            return
        if isinstance(raw, FloatType):
            fmt, sz = ('<f', 4) if raw.kind is FloatKind.FLOAT else ('<d', 8)
            reg, off = self._check_access(ptr, sz)
            struct.pack_into(fmt, reg.buf, off, float(check.isinstance(cv.val, (int, float))))
            return
        it = as_int_type(raw)
        if it is not None:
            fmt, sz, _ = _int_fmt(it, self._layout)
            reg, off = self._check_access(ptr, sz)
            iv = _wrap_int(int(check.isinstance(cv.val, (int, float))), it, self._layout)
            struct.pack_into(fmt, reg.buf, off, iv)
            return
        raise Llpy2Error(f'cannot write type {ty!r} in simulator')

    ##
    # Globals & TLS.

    def _register_global(self, gv: GlobalVar, ns: ta.Mapping[str, ta.Any]) -> None:
        if gv.name in self._globals:
            return
        cty = self._bridge.to_ctype(gv.type_expr, ns)
        if gv.thread_local:
            self._globals[gv.name] = (gv, cty, None)
        else:
            reg = self._init_global_region(gv, cty)
            self._globals[gv.name] = (gv, cty, reg)

    def _init_global_region(self, gv: GlobalVar, cty: CType) -> _SimRegion:
        sz = self._layout.size_of(cty)
        reg = self._new_region(sz, name=f'global:{gv.name}')
        if gv.init is not None and gv.init != 0:
            self._write_mem(SimPtr(reg, 0, cty), cty, self._box_py_arg(gv.init, cty))
        return reg

    def _get_global_ptr(self, name: str) -> tuple[SimPtr, CType]:
        gv, cty, reg = self._globals[name]
        if reg is not None:
            return SimPtr(reg, 0, cty), cty
        # Per-thread TLS region backed by `threading.local()`!
        tls_map: dict[str, _SimRegion] | None = getattr(self._tls, 'regs', None)
        if tls_map is None:
            tls_map = {}
            self._tls.regs = tls_map
        treg = tls_map.get(name)
        if treg is None:
            treg = self._init_global_region(gv, cty)
            tls_map[name] = treg
        return SimPtr(treg, 0, cty), cty

    ##
    # Boxing / unboxing & type helpers.

    def _box_py_arg(self, val: ta.Any, ty: CType) -> _SimVal:
        raw = strip_atomic(ty)
        if isinstance(raw, PtrType):
            if isinstance(val, SimPtr):
                return _SimVal(SimPtr(val.region, val.offset, raw.pointee), raw)
            if val is None or val == 0:
                return _SimVal(SimPtr(None, 0, raw.pointee), raw)
            if isinstance(val, int):
                return _SimVal(self._addr_to_ptr(val, raw.pointee), raw)
            raise Llpy2Error(f'cannot pass {val!r} as pointer {raw!r}')
        if isinstance(raw, FloatType):
            return _SimVal(float(val), raw)
        it = as_int_type(raw)
        if it is not None:
            return _SimVal(_wrap_int(int(val), it, self._layout), raw)
        if isinstance(raw, RecordRefType) and isinstance(val, SimPtr):
            return _SimVal(val, raw)
        raise Llpy2Error(f'cannot box arg {val!r} for {ty!r}')

    def _unbox_to_py(self, sv: _SimVal) -> ta.Any:
        raw = strip_atomic(sv.ty)
        if isinstance(raw, VoidType):
            return None
        it = as_int_type(raw)
        if it is not None and it.is_bool:
            return bool(sv.val)
        return sv.val

    def _build_ns(self, fn: types.FunctionType) -> dict[str, ta.Any]:
        ns: dict[str, ta.Any] = dict(SCALAR_TYPES)
        ns.update(fn.__globals__)
        if fn.__closure__ and fn.__code__.co_freevars:
            for k, cell in zip(fn.__code__.co_freevars, fn.__closure__):
                try:
                    ns[k] = cell.cell_contents
                except ValueError:
                    pass
        return ns

    def _resolve_ann(self, ann: ast.expr | None, ns: ta.Mapping[str, ta.Any]) -> CType:
        if ann is None or (isinstance(ann, ast.Constant) and ann.value is None):
            return C_VOID
        if isinstance(ann, ast.Constant) and isinstance(ann.value, str):
            return self._bridge.to_ctype(ann.value, ns)
        if isinstance(ann, ast.Name):
            if ann.id in SCALAR_TYPES:
                return SCALAR_TYPES[ann.id].ctype
            if (cref := self._bridge.lookup_c_record(ann.id)) is not None:
                return cref
            if ann.id in ns:
                return self._bridge.to_ctype(ns[ann.id], ns)
            raise Llpy2Error(f'unknown llpy2 type name in simulator: {ann.id!r}')
        if isinstance(ann, ast.Subscript) and isinstance(ann.value, (ast.Name, ast.Attribute)):
            head = ann.value.id if isinstance(ann.value, ast.Name) else ann.value.attr
            if head in ('Ptr', 'ConstPtr', 'Ref'):
                return PtrType(self._resolve_ann(ann.slice, ns), is_const=(head == 'ConstPtr'))
            if head == 'Atomic':
                return self._bridge.to_ctype(LlAtomicType(self._resolve_ann(ann.slice, ns)), ns)
            if head == 'Array' and isinstance(ann.slice, ast.Tuple) and len(ann.slice.elts) == 2:
                elem = self._resolve_ann(ann.slice.elts[0], ns)
                return ArrayType(elem, self._eval_const_int(ann.slice.elts[1], ns, {}))
        desc = eval(compile(ast.Expression(ann), '<ann>', 'eval'), {}, dict(ns))  # noqa: S307
        return self._bridge.to_ctype(desc, ns)

    def _eval_const_int(
            self,
            node: ast.expr,
            ns: ta.Mapping[str, ta.Any],
            consts: ta.Mapping[str, int | float | bool],
    ) -> int:
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return int(node.value)
        if isinstance(node, ast.Subscript):
            head = (
                node.value.id if isinstance(node.value, ast.Name)
                else (node.value.attr if isinstance(node.value, ast.Attribute) else None)
            )
            if head == 'Literal':
                return self._eval_const_int(node.slice, ns, consts)
        if isinstance(node, ast.Name):
            if node.id in consts:
                return int(consts[node.id])
            if node.id in self._c_consts:
                return self._c_consts[node.id]
            if node.id in ns and isinstance(ns[node.id], int):
                return int(ns[node.id])
        val = eval(compile(ast.Expression(node), '<const>', 'eval'), {}, dict(ns))  # noqa: S307
        if ta.get_origin(val) is ta.Literal:
            return int(ta.get_args(val)[0])
        return int(val)

    def _resolve_func_sig(
            self,
            fdef: ast.FunctionDef,
            ns: ta.Mapping[str, ta.Any],
            spec_names: set[str],
            *,
            default_self_struct: StructSpec | None = None,
            is_raii_exit: bool = False,
    ) -> FuncType:
        ret_ty = self._resolve_ann(fdef.returns, ns)
        params: list[FuncParamType] = []
        args_list = fdef.args.args[:1] if is_raii_exit else fdef.args.args
        for idx, arg in enumerate(args_list):
            if arg.arg in spec_names:
                continue
            if arg.annotation is None and idx == 0 and arg.arg == 'self' and default_self_struct is not None:
                pty: CType = PtrType(self._bridge.resolve_struct(default_self_struct, ns))
            else:
                pty = self._resolve_ann(arg.annotation, ns)
            params.append(FuncParamType(name=arg.arg, ty=pty))
        return FuncType(ret=ret_ty, params=tuple(params), vararg=False)

    def _convert(self, sv: _SimVal, dst_ty: CType) -> _SimVal:
        src = strip_atomic(decay_type(sv.ty))
        dst = strip_atomic(dst_ty)
        if src == dst or isinstance(dst, RecordRefType):
            return _SimVal(sv.val, dst)
        if isinstance(dst, PtrType):
            if isinstance(sv.val, SimPtr):
                return _SimVal(SimPtr(sv.val.region, sv.val.offset, dst.pointee), dst)
            return _SimVal(self._addr_to_ptr(int(sv.val), dst.pointee), dst)
        if isinstance(dst, FloatType):
            return _SimVal(float(check.isinstance(sv.val, (int, float))), dst)
        it = as_int_type(dst)
        if it is not None:
            if isinstance(sv.val, SimPtr):
                raw_i = self._ptr_to_addr(sv.val)
            else:
                raw_i = int(sv.val)
            return _SimVal(_wrap_int(raw_i, it, self._layout), dst)
        return _SimVal(sv.val, dst)

    def _common_arith_type(self, a: CType, b: CType) -> CType:
        a = strip_atomic(a)
        b = strip_atomic(b)
        if is_float_type(a) or is_float_type(b):
            return C_DOUBLE if (a == C_DOUBLE or b == C_DOUBLE) else C_FLOAT
        if a == b:
            return a
        sa, sb = self._layout.size_of(a), self._layout.size_of(b)
        if sa != sb:
            return a if sa > sb else b
        ia = as_int_type(a)
        return a if (ia is not None and not ia.signed) else b

    ##
    # Function & statement execution.

    def _exec_function(
            self,
            fdef: ast.FunctionDef,
            ns: dict[str, ta.Any],
            ftype: FuncType,
            args: list[_SimVal],
            fn_spec: dict[str, int | float | bool],
    ) -> _SimVal | None:
        locals_: dict[str, tuple[_SimRegion, CType]] = {}
        owned_regions: list[_SimRegion] = []

        def alloc_local(name: str, ty: CType) -> _SimRegion:
            reg = self._new_region(self._layout.size_of(ty), name=f'local:{fdef.name}.{name}')
            owned_regions.append(reg)
            locals_[name] = (reg, ty)
            return reg

        try:
            for p, av in zip(ftype.params, args):
                if p.name:
                    reg = alloc_local(p.name, p.ty)
                    self._write_mem(SimPtr(reg, 0, p.ty), p.ty, av)

            try:
                for stmt in fdef.body:
                    self._exec_stmt(stmt, ns, ftype.ret, locals_, fn_spec, owned_regions)
            except _ReturnSignal as sig:
                return sig.value
            return None
        finally:
            # Mark every stack allocation dead on return (catches use-after-scope / dangling stack pointers!).
            for r in owned_regions:
                r.alive = False

    def _exec_stmt(  # noqa: C901, PLR0912
            self,
            stmt: ast.stmt,
            ns: dict[str, ta.Any],
            ret_ty: CType,
            locals_: dict[str, tuple[_SimRegion, CType]],
            consts: dict[str, int | float | bool],
            owned: list[_SimRegion],
    ) -> None:
        if isinstance(stmt, (ast.Pass, ast.Global)):
            return

        if isinstance(stmt, ast.Expr):
            if isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                return
            self._eval_expr(stmt.value, ns, locals_, consts, owned)
            return

        if isinstance(stmt, ast.AnnAssign):
            name = check.isinstance(stmt.target, ast.Name).id
            ty = self._resolve_ann(stmt.annotation, ns)
            reg = self._new_region(self._layout.size_of(ty), name=f'local:{name}')
            owned.append(reg)
            locals_[name] = (reg, ty)
            consts.pop(name, None)
            if stmt.value is not None:
                val = self._eval_expr(stmt.value, ns, locals_, consts, owned)
                self._write_mem(SimPtr(reg, 0, ty), ty, val)
            return

        if isinstance(stmt, ast.Assign):
            tgt = stmt.targets[0]
            val = self._eval_expr(stmt.value, ns, locals_, consts, owned)
            if isinstance(tgt, ast.Name) and tgt.id not in locals_ and tgt.id not in self._globals:
                reg = self._new_region(self._layout.size_of(val.ty), name=f'local:{tgt.id}')
                owned.append(reg)
                locals_[tgt.id] = (reg, val.ty)
                consts.pop(tgt.id, None)
                self._write_mem(SimPtr(reg, 0, val.ty), val.ty, val)
                return
            lv = self._eval_lval(tgt, ns, locals_, consts, owned)
            self._write_mem(lv.ptr, lv.ty, val)
            return

        if isinstance(stmt, ast.AugAssign):
            lv = self._eval_lval(stmt.target, ns, locals_, consts, owned)
            cur = self._read_mem(lv.ptr, lv.ty)
            rhs = self._eval_expr(stmt.value, ns, locals_, consts, owned)
            self._write_mem(lv.ptr, lv.ty, self._eval_binop(stmt.op, cur, rhs))
            return

        if isinstance(stmt, ast.Return):
            if stmt.value is None or isinstance(ret_ty, VoidType):
                if stmt.value is not None:
                    self._eval_expr(stmt.value, ns, locals_, consts, owned)
                raise _ReturnSignal(None)
            val = self._convert(self._eval_expr(stmt.value, ns, locals_, consts, owned), ret_ty)
            raise _ReturnSignal(val)

        if isinstance(stmt, ast.If):
            cond = self._is_truthy(self._eval_expr(stmt.test, ns, locals_, consts, owned))
            for s in (stmt.body if cond else stmt.orelse):
                self._exec_stmt(s, ns, ret_ty, locals_, consts, owned)
            return

        if isinstance(stmt, ast.While):
            while self._is_truthy(self._eval_expr(stmt.test, ns, locals_, consts, owned)):
                try:
                    for s in stmt.body:
                        self._exec_stmt(s, ns, ret_ty, locals_, consts, owned)
                except _ContinueSignal:
                    continue
                except _BreakSignal:
                    break
            return

        if isinstance(stmt, ast.For):
            if not (
                isinstance(stmt.target, ast.Name) and
                isinstance(stmt.iter, ast.Call) and
                isinstance(stmt.iter.func, ast.Name) and
                stmt.iter.func.id == 'range'
            ):
                raise Llpy2Error('simulator `for` supports `for i in range(...)`')
            rvals = [int(check.isinstance(self._eval_expr(a, ns, locals_, consts, owned).val, (int, float))) for a in stmt.iter.args]  # noqa: E501
            iname = stmt.target.id
            if iname not in locals_:
                reg = self._new_region(8, name=f'local:{iname}')
                owned.append(reg)
                locals_[iname] = (reg, C_LONG)
            ireg, ity = locals_[iname]
            for iv in range(*rvals):
                self._write_mem(SimPtr(ireg, 0, ity), ity, _SimVal(iv, C_LONG))
                try:
                    for s in stmt.body:
                        self._exec_stmt(s, ns, ret_ty, locals_, consts, owned)
                except _ContinueSignal:
                    continue
                except _BreakSignal:
                    break
            return

        if isinstance(stmt, ast.Match):
            subj = int(check.isinstance(self._eval_expr(stmt.subject, ns, locals_, consts, owned).val, (int, float)))
            for case in stmt.cases:
                if self._match_pat(case.pattern, subj, ns, consts):
                    for s in case.body:
                        self._exec_stmt(s, ns, ret_ty, locals_, consts, owned)
                    break
            return

        if isinstance(stmt, ast.With):
            exits: list[tuple[StructSpec, types.FunctionType, SimPtr]] = []
            try:
                for item in stmt.items:
                    gv = self._eval_expr(item.context_expr, ns, locals_, consts, owned)
                    gty = check.isinstance(gv.ty, RecordRefType)
                    greg = self._new_region(self._layout.size_of(gty), name=f'guard:{gty.tag}')
                    owned.append(greg)
                    gptr = SimPtr(greg, 0, gty)
                    self._write_mem(gptr, gty, gv)
                    sp = check.not_none(self._bridge.struct_specs.get(gty.tag or ''))
                    if isinstance((ent := sp.methods.get('__enter__')), types.FunctionType):
                        self._call_struct_method(sp, ent, gptr, [])
                    if item.optional_vars is not None:
                        vname = check.isinstance(item.optional_vars, ast.Name).id
                        preg = self._new_region(8, name=f'local:{vname}')
                        owned.append(preg)
                        pty = PtrType(gty)
                        locals_[vname] = (preg, pty)
                        self._write_mem(SimPtr(preg, 0, pty), pty, _SimVal(gptr, pty))
                    if isinstance((ex := sp.methods.get('__exit__')), types.FunctionType):
                        exits.append((sp, ex, gptr))
                for s in stmt.body:
                    self._exec_stmt(s, ns, ret_ty, locals_, consts, owned)
            finally:
                # Runs on fallthrough, early `return`, `break`, `continue`, AND exceptions!
                for sp, ex, gptr in reversed(exits):
                    self._call_struct_method(sp, ex, gptr, [], is_raii_exit=True)
            return

        if isinstance(stmt, ast.Break):
            raise _BreakSignal

        if isinstance(stmt, ast.Continue):
            raise _ContinueSignal

        raise Llpy2Error(f'unsupported statement in simulator: {type(stmt).__name__}')

    def _match_pat(
            self,
            pat: ast.pattern,
            subj: int,
            ns: ta.Mapping[str, ta.Any],
            consts: ta.Mapping[str, int | float | bool],
    ) -> bool:
        if isinstance(pat, ast.MatchAs) and pat.pattern is None:
            return True

        if isinstance(pat, ast.MatchValue):
            return subj == self._eval_const_int(pat.value, ns, consts)

        if isinstance(pat, ast.MatchOr):
            return any(self._match_pat(p, subj, ns, consts) for p in pat.patterns)

        return False

    ##
    # Expressions & lvalues.

    def _is_truthy(self, sv: _SimVal) -> bool:
        if isinstance(sv.val, SimPtr):
            return not sv.val.is_null

        return bool(sv.val)

    def _eval_lval(
            self,
            node: ast.expr,
            ns: dict[str, ta.Any],
            locals_: dict[str, tuple[_SimRegion, CType]],
            consts: dict[str, int | float | bool],
            owned: list[_SimRegion],
    ) -> _SimLVal:
        if isinstance(node, ast.Name):
            if node.id in locals_:
                reg, ty = locals_[node.id]
                return _SimLVal(SimPtr(reg, 0, ty), ty)
            if node.id in self._globals:
                ptr, ty = self._get_global_ptr(node.id)
                return _SimLVal(ptr, ty)
            obj = ns.get(node.id)
            if isinstance(obj, GlobalVar):
                self._register_global(obj, ns)
                ptr, ty = self._get_global_ptr(obj.name)
                return _SimLVal(ptr, ty)
            raise Llpy2Error(f'undeclared lvalue in simulator: {node.id!r}')

        if isinstance(node, ast.Attribute):
            if node.attr == 'deref':
                pv = self._eval_expr(node.value, ns, locals_, consts, owned)
                pty = decay_type(pv.ty)
                if not isinstance(pty, PtrType):
                    raise Llpy2Error('.deref requires a pointer')
                p = check.isinstance(pv.val, SimPtr)
                return _SimLVal(SimPtr(p.region, p.offset, pty.pointee), pty.pointee)
            bv = self._eval_expr(node.value, ns, locals_, consts, owned)
            bty = strip_atomic(bv.ty)
            if isinstance(bty, PtrType) and isinstance(bty.pointee, RecordRefType):
                rref = bty.pointee
            elif isinstance(bty, RecordRefType):
                rref = bty
            else:
                raise Llpy2Error(f'cannot access field {node.attr!r} on {bty!r}')
            fl = self._layout.record_layout(rref.record_id).by_name[node.attr]
            bp = check.isinstance(bv.val, SimPtr)
            return _SimLVal(SimPtr(bp.region, bp.offset + fl.offset, fl.ty), fl.ty)

        if isinstance(node, ast.Subscript):
            bv = self._eval_expr(node.value, ns, locals_, consts, owned)
            idx = int(check.isinstance(self._eval_expr(node.slice, ns, locals_, consts, owned).val, (int, float)))
            if isinstance(bv.ty, ArrayType) and bv.ty.length is not None:
                if idx < 0 or idx >= bv.ty.length:
                    raise SimMemoryError(
                        f'out-of-bounds array index {idx} for Array[len={bv.ty.length}]',
                    )
            bty = decay_type(bv.ty)
            if not isinstance(bty, PtrType):
                raise Llpy2Error(f'cannot index non-pointer {bv.ty!r}')
            bp = check.isinstance(bv.val, SimPtr)
            stride = self._layout.size_of(bty.pointee)
            return _SimLVal(SimPtr(bp.region, bp.offset + idx * stride, bty.pointee), bty.pointee)

        raise Llpy2Error(f'expression is not addressable in simulator: {ast.dump(node)}')

    def _eval_expr(  # noqa: C901, PLR0911, PLR0912
            self,
            node: ast.expr,
            ns: dict[str, ta.Any],
            locals_: dict[str, tuple[_SimRegion, CType]],
            consts: dict[str, int | float | bool],
            owned: list[_SimRegion],
    ) -> _SimVal:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                return _SimVal(1 if node.value else 0, C_BOOL)

            if isinstance(node.value, int):
                return _SimVal(node.value, C_LONG)

            if isinstance(node.value, float):
                return _SimVal(node.value, C_DOUBLE)

            if node.value is None:
                return _SimVal(SimPtr(None, 0, C_VOID), C_VOID_PTR)

            if isinstance(node.value, str):
                raw = node.value.encode('utf-8') + b'\x00'
                reg = self._new_region(len(raw), name='cstr')
                reg.buf[:] = raw
                return _SimVal(SimPtr(reg, 0, C_SCHAR), PtrType(C_SCHAR, is_const=True))

            raise Llpy2Error(f'unsupported constant: {node.value!r}')

        if isinstance(node, ast.Name):
            if node.id in consts:
                cv = consts[node.id]

                if isinstance(cv, bool):
                    return _SimVal(1 if cv else 0, C_BOOL)

                if isinstance(cv, float):
                    return _SimVal(cv, C_DOUBLE)

                return _SimVal(int(cv), C_LONG)

            if node.id in locals_ or node.id in self._globals:
                lv = self._eval_lval(node, ns, locals_, consts, owned)
                return self._read_mem(lv.ptr, lv.ty)

            if node.id in self._c_consts:
                return _SimVal(self._c_consts[node.id], C_LONG)

            obj = ns.get(node.id)

            if isinstance(obj, GlobalVar):
                self._register_global(obj, ns)
                lv = self._eval_lval(node, ns, locals_, consts, owned)
                return self._read_mem(lv.ptr, lv.ty)

            if isinstance(obj, bool):
                return _SimVal(1 if obj else 0, C_BOOL)

            if isinstance(obj, int):
                return _SimVal(obj, C_LONG)

            if isinstance(obj, float):
                return _SimVal(obj, C_DOUBLE)

            raise Llpy2Error(f'undeclared identifier in simulator: {node.id!r}')

        if isinstance(node, (ast.Attribute, ast.Subscript)):
            lv = self._eval_lval(node, ns, locals_, consts, owned)
            return self._read_mem(lv.ptr, lv.ty)

        if isinstance(node, ast.UnaryOp):
            v = self._eval_expr(node.operand, ns, locals_, consts, owned)

            if isinstance(node.op, ast.UAdd):
                return v

            if isinstance(node.op, ast.USub):
                return _SimVal(-check.isinstance(v.val, (int, float)), v.ty)

            if isinstance(node.op, ast.Invert):
                return _SimVal(~int(check.isinstance(v.val, (int, float))), v.ty)

            if isinstance(node.op, ast.Not):
                return _SimVal(0 if self._is_truthy(v) else 1, C_BOOL)

            raise Llpy2Error(f'unsupported unary op: {type(node.op).__name__}')

        if isinstance(node, ast.BinOp):
            lhs = self._eval_expr(node.left, ns, locals_, consts, owned)
            rhs = self._eval_expr(node.right, ns, locals_, consts, owned)
            return self._eval_binop(node.op, lhs, rhs)

        if isinstance(node, ast.BoolOp):
            is_and = isinstance(node.op, ast.And)
            res = is_and
            for expr in node.values:
                b = self._is_truthy(self._eval_expr(expr, ns, locals_, consts, owned))
                if is_and and not b:
                    return _SimVal(0, C_BOOL)
                if not is_and and b:
                    return _SimVal(1, C_BOOL)
                res = b
            return _SimVal(1 if res else 0, C_BOOL)

        if isinstance(node, ast.Compare):
            left = self._eval_expr(node.left, ns, locals_, consts, owned)
            for op, comp in zip(node.ops, node.comparators):
                right = self._eval_expr(comp, ns, locals_, consts, owned)
                if not self._eval_cmp(op, left, right):
                    return _SimVal(0, C_BOOL)
                left = right
            return _SimVal(1, C_BOOL)

        if isinstance(node, ast.IfExp):
            cond = self._is_truthy(self._eval_expr(node.test, ns, locals_, consts, owned))
            return self._eval_expr(node.body if cond else node.orelse, ns, locals_, consts, owned)

        if isinstance(node, ast.Call):
            return self._eval_call(node, ns, locals_, consts, owned)

        raise Llpy2Error(f'unsupported expression in simulator: {type(node).__name__}')

    def _eval_binop(self, op: ast.operator, lhs: _SimVal, rhs: _SimVal) -> _SimVal:  # noqa: PLR0911
        lty = decay_type(lhs.ty)
        rty = decay_type(rhs.ty)
        if isinstance(lty, PtrType) and isinstance(op, (ast.Add, ast.Sub)) and is_integer_type(rty):
            p = check.isinstance(lhs.val, SimPtr)
            idx = int(check.isinstance(rhs.val, (int, float)))
            stride = self._layout.size_of(lty.pointee) if not isinstance(lty.pointee, VoidType) else 1
            delta = idx * stride if isinstance(op, ast.Add) else -idx * stride
            return _SimVal(SimPtr(p.region, p.offset + delta, lty.pointee), lty)

        cty = self._common_arith_type(lty, rty)
        lc = self._convert(lhs, cty)
        rc = self._convert(rhs, cty)

        if is_float_type(cty):
            lf = float(check.isinstance(lc.val, (int, float)))
            rf = float(check.isinstance(rc.val, (int, float)))

            if isinstance(op, ast.Add):
                return _SimVal(lf + rf, cty)

            if isinstance(op, ast.Sub):
                return _SimVal(lf - rf, cty)

            if isinstance(op, ast.Mult):
                return _SimVal(lf * rf, cty)

            if isinstance(op, (ast.Div, ast.FloorDiv)):
                return _SimVal(lf / rf, cty)

            raise Llpy2Error(f'unsupported float binop: {type(op).__name__}')

        it = check.not_none(as_int_type(cty))
        li = int(check.isinstance(lc.val, (int, float)))
        ri = int(check.isinstance(rc.val, (int, float)))

        if isinstance(op, ast.Add):
            raw = li + ri

        elif isinstance(op, ast.Sub):
            raw = li - ri

        elif isinstance(op, ast.Mult):
            raw = li * ri

        elif isinstance(op, (ast.Div, ast.FloorDiv)):
            raw = _c_div(li, ri)

        elif isinstance(op, ast.Mod):
            raw = _c_rem(li, ri)

        elif isinstance(op, ast.BitAnd):
            raw = li & ri

        elif isinstance(op, ast.BitOr):
            raw = li | ri

        elif isinstance(op, ast.BitXor):
            raw = li ^ ri

        elif isinstance(op, ast.LShift):
            raw = li << ri

        elif isinstance(op, ast.RShift):
            if not it.signed:
                bits = self._layout.size_of(it) * 8
                raw = (li & ((1 << bits) - 1)) >> ri
            else:
                raw = li >> ri

        else:
            raise Llpy2Error(f'unsupported int binop: {type(op).__name__}')

        return _SimVal(_wrap_int(raw, it, self._layout), cty)

    def _eval_cmp(self, op: ast.cmpop, lhs: _SimVal, rhs: _SimVal) -> bool:
        lv: int | float = self._ptr_to_addr(lhs.val) if isinstance(lhs.val, SimPtr) else lhs.val
        rv: int | float = self._ptr_to_addr(rhs.val) if isinstance(rhs.val, SimPtr) else rhs.val

        if isinstance(op, ast.Eq):
            return lv == rv

        if isinstance(op, ast.NotEq):
            return lv != rv

        if isinstance(op, ast.Lt):
            return lv < rv

        if isinstance(op, ast.LtE):
            return lv <= rv

        if isinstance(op, ast.Gt):
            return lv > rv

        if isinstance(op, ast.GtE):
            return lv >= rv

        raise Llpy2Error(f'unsupported compare op: {type(op).__name__}')

    def _eval_call(  # noqa: C901, PLR0911, PLR0912
            self,
            node: ast.Call,
            ns: dict[str, ta.Any],
            locals_: dict[str, tuple[_SimRegion, CType]],
            consts: dict[str, int | float | bool],
            owned: list[_SimRegion],
    ) -> _SimVal:
        # Struct method call.
        if isinstance(node.func, ast.Attribute):
            ov = self._eval_expr(node.func.value, ns, locals_, consts, owned)
            oty = strip_atomic(ov.ty)
            if isinstance(oty, PtrType) and isinstance(oty.pointee, RecordRefType):
                rref = oty.pointee
            elif isinstance(oty, RecordRefType):
                rref = oty
            else:
                raise Llpy2Error(f'cannot call method {node.func.attr!r} on {oty!r}')
            sp = check.not_none(self._bridge.struct_specs.get(rref.tag or ''))
            mfn = sp.methods.get(node.func.attr)
            if not isinstance(mfn, types.FunctionType):
                raise Llpy2Error(f'struct {rref.tag!r} has no method {node.func.attr!r}')
            args = [self._eval_expr(a, ns, locals_, consts, owned) for a in node.args]
            res = self._call_struct_method(sp, mfn, check.isinstance(ov.val, SimPtr), args)
            return res if res is not None else _SimVal(0, C_VOID)

        if isinstance(node.func, ast.Subscript):
            return self._convert(
                self._eval_expr(node.args[0], ns, locals_, consts, owned),
                self._resolve_ann(node.func, ns),
            )

        if not isinstance(node.func, ast.Name):
            raise Llpy2Error(f'unsupported call target in simulator: {ast.dump(node.func)}')

        name = node.func.id

        if name in SCALAR_TYPES:
            return self._convert(
                self._eval_expr(node.args[0], ns, locals_, consts, owned),
                SCALAR_TYPES[name].ctype,
            )

        if name == 'addr_of':
            lv = self._eval_lval(node.args[0], ns, locals_, consts, owned)
            return _SimVal(lv.ptr, PtrType(lv.ty))

        if name == 'deref':
            pv = self._eval_expr(node.args[0], ns, locals_, consts, owned)
            pty = check.isinstance(decay_type(pv.ty), PtrType)
            p = check.isinstance(pv.val, SimPtr)
            return self._read_mem(SimPtr(p.region, p.offset, pty.pointee), pty.pointee)

        if name == 'cast':
            return self._convert(
                self._eval_expr(node.args[1], ns, locals_, consts, owned),
                self._resolve_ann(node.args[0], ns),
            )

        if name == 'sizeof':
            return _SimVal(self._layout.size_of(self._resolve_ann(node.args[0], ns)), C_ULONG)

        if name == 'alignof':
            return _SimVal(self._layout.align_of(self._resolve_ann(node.args[0], ns)), C_ULONG)

        if name == 'offsetof':
            cty = check.isinstance(self._resolve_ann(node.args[0], ns), RecordRefType)
            fname = check.isinstance(check.isinstance(node.args[1], ast.Constant).value, str)
            return _SimVal(self._layout.record_layout(cty.record_id).by_name[fname].offset, C_ULONG)

        if name == 'zero_init':
            zty = self._resolve_ann(node.args[0], ns)
            reg = self._new_region(self._layout.size_of(zty), name='zero_init')
            owned.append(reg)
            return self._read_mem(SimPtr(reg, 0, zty), zty)

        if name == 'stack_alloc':
            sz = self._eval_const_int(node.args[0], ns, consts)
            reg = self._new_region(sz, name='stack_alloc')
            owned.append(reg)
            return _SimVal(SimPtr(reg, 0, C_VOID), C_VOID_PTR)

        if name in ('likely', 'unlikely'):
            v = self._eval_expr(node.args[0], ns, locals_, consts, owned)
            return _SimVal(1 if self._is_truthy(v) else 0, C_BOOL)

        if name == 'atomic_fence':
            return _SimVal(0, C_VOID)

        if name == 'atomic_load':
            pv = self._eval_expr(node.args[0], ns, locals_, consts, owned)
            pty = check.isinstance(decay_type(pv.ty), PtrType)
            vty = strip_atomic(pty.pointee)
            with self._atomic_lock:
                return self._read_mem(check.isinstance(pv.val, SimPtr), vty)

        if name == 'atomic_store':
            pv = self._eval_expr(node.args[0], ns, locals_, consts, owned)
            pty = check.isinstance(decay_type(pv.ty), PtrType)
            vty = strip_atomic(pty.pointee)
            vv = self._eval_expr(node.args[1], ns, locals_, consts, owned)
            with self._atomic_lock:
                self._write_mem(check.isinstance(pv.val, SimPtr), vty, vv)
            return _SimVal(0, C_VOID)

        if name in ('atomic_fetch_add', 'atomic_fetch_sub', 'atomic_exchange'):
            pv = self._eval_expr(node.args[0], ns, locals_, consts, owned)
            pty = check.isinstance(decay_type(pv.ty), PtrType)
            vty = strip_atomic(pty.pointee)
            vv = self._eval_expr(node.args[1], ns, locals_, consts, owned)
            ptr = check.isinstance(pv.val, SimPtr)
            with self._atomic_lock:
                old = self._read_mem(ptr, vty)
                if name == 'atomic_exchange':
                    nxt = self._convert(vv, vty)
                elif name == 'atomic_fetch_add':
                    nxt = self._eval_binop(ast.Add(), old, vv)
                else:
                    nxt = self._eval_binop(ast.Sub(), old, vv)
                self._write_mem(ptr, vty, nxt)
                return old

        if name == 'atomic_cas':
            pv = self._eval_expr(node.args[0], ns, locals_, consts, owned)
            epv = self._eval_expr(node.args[1], ns, locals_, consts, owned)
            dv = self._eval_expr(node.args[2], ns, locals_, consts, owned)
            pty = check.isinstance(decay_type(pv.ty), PtrType)
            vty = strip_atomic(pty.pointee)
            ptr = check.isinstance(pv.val, SimPtr)
            eptr = check.isinstance(epv.val, SimPtr)
            with self._atomic_lock:
                cur = self._read_mem(ptr, vty)
                exp = self._read_mem(eptr, vty)
                if cur.val == exp.val:
                    self._write_mem(ptr, vty, dv)
                    return _SimVal(1, C_BOOL)
                self._write_mem(eptr, vty, cur)
                return _SimVal(0, C_BOOL)

        # Struct constructor.
        obj = ns.get(name)
        if (ctor_sp := get_struct_spec(obj)) is not None:
            rref = self._bridge.resolve_struct(ctor_sp, ns)
            rl = self._layout.record_layout(rref.record_id)
            reg = self._new_region(rl.size, name=f'struct:{ctor_sp.name}')
            owned.append(reg)
            for idx, arg in enumerate(node.args):
                fl = rl.by_name[ctor_sp.fields[idx].name]
                self._write_mem(SimPtr(reg, fl.offset, fl.ty), fl.ty, self._eval_expr(arg, ns, locals_, consts, owned))
            for kw in node.keywords:
                fl = rl.by_name[check.not_none(kw.arg)]
                self._write_mem(
                    SimPtr(reg, fl.offset, fl.ty),
                    fl.ty,
                    self._eval_expr(kw.value, ns, locals_, consts, owned),
                )
            return _SimVal(SimPtr(reg, 0, rref), rref)

        # Direct call to compiled `@ll.fn`.
        fn_target = self._fns.get(name) or (obj if isinstance(obj, types.FunctionType) else None)
        if fn_target is not None:
            meta = get_fn_meta(fn_target)
            key = (meta.symbol_name or fn_target.__name__) if meta is not None else fn_target.__name__
            fn_spec = dict(self._specs.get(key, self._specs.get(fn_target.__name__, {})))
            fdef = _get_ast(fn_target)
            fns = self._build_ns(fn_target)
            ftype = self._resolve_func_sig(fdef, fns, set(fn_spec))
            cargs = [self._eval_expr(a, ns, locals_, consts, owned) for a in node.args]
            res = self._exec_function(fdef, fns, ftype, cargs, fn_spec)
            return res if res is not None else _SimVal(0, ftype.ret)

        # Pluggable Python extern hook.
        if name in self._externs:
            py_args = [self._unbox_to_py(self._eval_expr(a, ns, locals_, consts, owned)) for a in node.args]
            ret = self._externs[name](*py_args)
            if isinstance(ret, SimPtr):
                return _SimVal(ret, PtrType(ret.elem_ty))
            if isinstance(ret, float):
                return _SimVal(ret, C_DOUBLE)
            if isinstance(ret, int):
                return _SimVal(ret, C_LONG)
            return _SimVal(0, C_VOID)

        raise Llpy2Error(f'unknown call target in simulator: {name!r}')

    def _call_struct_method(
            self,
            sp: StructSpec,
            mfn: types.FunctionType,
            self_ptr: SimPtr,
            args: list[_SimVal],
            *,
            is_raii_exit: bool = False,
    ) -> _SimVal | None:
        fdef = _get_ast(mfn)
        mns = self._build_ns(mfn)
        mns[sp.name] = sp.cls
        rref = self._bridge.resolve_struct(sp, mns)
        ftype = self._resolve_func_sig(fdef, mns, set(), default_self_struct=sp, is_raii_exit=is_raii_exit)
        return self._exec_function(fdef, mns, ftype, [_SimVal(self_ptr, PtrType(rref)), *args], {})
