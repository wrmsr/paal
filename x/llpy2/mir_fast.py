"""
Direct Python AST -> `paal.mir.FunctionBuilder` fast-path for `x.llpy2` (skipping `paal.tools.c.ir` construction +
passes).

Designed for hot JIT compilation & inlining (superseding `paal/llpy` while speaking the exact same `x.llpy2`
language as the `paal.tools.c.ir` AOT pipeline):
- Caches parsed `ast.FunctionDef` per Python function object (zero repeated `inspect.getsource` / `ast.parse`)
- Emits directly into `paal.mir.FunctionBuilder` (either standalone `MirFunction` OR inline into an active caller!)
- Supports `spec=` partial evaluation & compile-time dead-arm pruning
- Supports `@ll.struct`, `Ref[T]`/`Ptr[T]`/`Array`/`Atomic`, C-imported `CHeaderModule` structs (live or snapshot!)
- Supports `with Guard(...)` zero-overhead inline RAII scope guards (`__enter__`/`__exit__` inlined on all exits!)
- Supports `likely()`/`unlikely()` -> `b.mark_cold(...)` hot/cold block layout and `ScalarConst` vs address `Const`
"""
import ast
import inspect
import struct
import textwrap
import types
import typing as ta

from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import Alloc
from paal.mir.nodes import Block
from paal.mir.nodes import Const
from paal.mir.nodes import Conv
from paal.mir.nodes import Function as MirFunction
from paal.mir.nodes import Phi as MirPhi
from paal.mir.nodes import ScalarConst
from paal.mir.nodes import Temp
from paal.mir.nodes import Ty
from paal.mir.nodes import Value
from paal.tools.c.ir import MemoryOrder
from paal.tools.c.targets import TargetSpec
from paal.tools.c.targets import host_target
from paal.tools.c.types import C_BOOL
from paal.tools.c.types import C_DOUBLE
from paal.tools.c.types import C_FLOAT
from paal.tools.c.types import C_LONG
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
from .decls import ExternFn
from .decls import get_fn_meta
from .errors import LowerError
from .types import SCALAR_TYPES
from .types import LlAtomicType
from .types import LlTypeBridge
from .types import StructSpec
from .types import get_struct_spec


##


_PACK_F32 = struct.Struct('<f').pack
_UNPACK_U32 = struct.Struct('<I').unpack
_PACK_F64 = struct.Struct('<d').pack
_UNPACK_U64 = struct.Struct('<Q').unpack

# Module-level AST parse cache so repeated JIT inlining skips `inspect.getsource` + `ast.parse`.
_AST_CACHE: dict[types.FunctionType, ast.FunctionDef] = {}


def _get_cached_ast(fn: types.FunctionType) -> ast.FunctionDef:
    cached = _AST_CACHE.get(fn)
    if cached is not None:
        return cached

    src = textwrap.dedent(inspect.getsource(fn))

    tree = ast.parse(src)

    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            _AST_CACHE[fn] = node
            return node

    raise LowerError(f'could not locate FunctionDef AST for {fn.__qualname__}')


def _ctype_to_mir_ty(ty: CType, layout: LayoutCalculator) -> Ty | None:
    raw = strip_atomic(decay_type(ty))

    if isinstance(raw, VoidType):
        return None

    if isinstance(raw, PtrType):
        return Ty.L

    if isinstance(raw, FloatType):
        return Ty.S if raw.kind is FloatKind.FLOAT else Ty.D

    if is_integer_type(raw):
        return Ty.L if layout.size_of(raw) == 8 else Ty.W

    raise LowerError(f'non-scalar CType in MIR fast-path: {ty!r}')


def _load_op(ty: CType, layout: LayoutCalculator) -> str | None:
    raw = strip_atomic(ty)

    if isinstance(raw, IntType):
        sz = layout.size_of(raw)

        if sz == 1:
            return 'loadsb' if raw.signed else 'loadub'

        if sz == 2:
            return 'loadsh' if raw.signed else 'loaduh'

        if sz == 4:
            return 'loadsw' if raw.signed else 'loaduw'

    return None


def _store_op(ty: CType, layout: LayoutCalculator) -> str | None:
    raw = strip_atomic(ty)

    if isinstance(raw, IntType):
        sz = layout.size_of(raw)

        if sz == 1:
            return 'storeb'

        if sz == 2:
            return 'storeh'

    return None


def _cmp_mnemonic(op: ast.cmpop, ty: CType, layout: LayoutCalculator) -> str:
    raw = strip_atomic(decay_type(ty))

    if isinstance(raw, FloatType):
        suf = 's' if raw.kind is FloatKind.FLOAT else 'd'

        if isinstance(op, ast.Eq):
            return f'ceq{suf}'

        if isinstance(op, ast.NotEq):
            return f'cne{suf}'

        if isinstance(op, ast.Lt):
            return f'clt{suf}'

        if isinstance(op, ast.LtE):
            return f'cle{suf}'

        if isinstance(op, ast.Gt):
            return f'cgt{suf}'

        if isinstance(op, ast.GtE):
            return f'cge{suf}'

    sz = layout.size_of(raw)

    suf = 'l' if sz == 8 else 'w'

    if isinstance(op, ast.Eq):
        return f'ceq{suf}'

    if isinstance(op, ast.NotEq):
        return f'cne{suf}'

    it = as_int_type(raw)
    sign = 's' if (it is not None and it.signed) else 'u'

    if isinstance(op, ast.Lt):
        return f'c{sign}lt{suf}'

    if isinstance(op, ast.LtE):
        return f'c{sign}le{suf}'

    if isinstance(op, ast.Gt):
        return f'c{sign}gt{suf}'

    if isinstance(op, ast.GtE):
        return f'c{sign}ge{suf}'

    raise LowerError(f'unsupported comparison op in MIR fast-path: {type(op).__name__}')


@dc.dataclass(frozen=True, slots=True)
class _MVal:
    val: Value
    ty: CType
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class _MLVal:
    addr: Value
    ty: CType


@dc.dataclass(slots=True)
class _MLocal:
    slot: Temp
    ty: CType


@dc.dataclass(frozen=True, slots=True)
class _MRaiiExit:
    guard_slot: Temp
    guard_ty: RecordRefType
    exit_fn: types.FunctionType
    struct_spec: StructSpec


@dc.dataclass(slots=True)
class _MRaiiScope:
    entries: list[_MRaiiExit] = dc.field(default_factory=list)


@dc.dataclass(slots=True)
class _FnFrame:
    ns: dict[str, ta.Any]
    ret_ty: CType
    locals_: dict[str, _MLocal]
    const_locals: dict[str, int | float | bool]
    break_stack: list[tuple[str, int]]
    continue_stack: list[tuple[str, int]]
    raii_scopes: list[_MRaiiScope]
    inline_exit: str | None
    inline_rets: list[tuple[str, Value]]


class Llpy2MirFastLowerer:
    """
    Single-pass direct Python AST -> `paal.mir.FunctionBuilder` lowerer (no `paal.tools.c.ir` intermediate allocation).
    """

    def __init__(
            self,
            *,
            target: TargetSpec | None = None,
            structs: ta.Sequence[type] = (),
            cheaders: ta.Sequence[CHeaderModule] = (),
            externs: ta.Sequence[ExternFn] = (),
            syms: ta.Mapping[str, int] = (),  # type: ignore[assignment]
    ) -> None:
        super().__init__()

        self._target = target if target is not None else host_target()
        self._records = cheaders[0].records if cheaders else RecordRegistry()
        self._layout = LayoutCalculator(self._target, self._records)
        self._bridge = LlTypeBridge(self._records)
        self._syms = dict(syms) if syms else {}
        self._c_funcs: dict[str, FuncType] = {}
        self._c_consts: dict[str, int] = {}

        for ch in cheaders:
            if ch.records is not self._records:
                raise LowerError('multiple CHeaderModules with distinct RecordRegistries are not yet merged')
            for tname, ref in ch.struct_tags.items():
                self._bridge.register_c_record(tname, ref)
            for td_name, td_ty in ch.typedefs.items():
                if isinstance(td_ty, RecordRefType):
                    self._bridge.register_c_record(td_name, td_ty)
            self._c_funcs.update(ch.functions)
            self._c_consts.update(ch.constants)

        for scls in structs:
            sp = get_struct_spec(scls)
            if sp is None:
                raise LowerError(f'{scls!r} is not decorated with @ll.struct')
            ns = vars(inspect.getmodule(scls)) if inspect.getmodule(scls) is not None else {}
            self._bridge.resolve_struct(sp, ns)

        for ext in externs:
            ptys = tuple(FuncParamType(None, self._bridge.to_ctype(p, {})) for p in ext.params)
            rty = self._bridge.to_ctype(ext.ret, {})
            self._c_funcs[ext.name] = FuncType(ret=rty, params=ptys, vararg=ext.vararg)

        self._b: FunctionBuilder | None = None
        self._lbl_n = 0
        self._lbl_prefix = 'mf_'
        self._frames: list[_FnFrame] = []

    def compile_function(
            self,
            fn_obj: ta.Callable[..., ta.Any],
            *,
            spec: ta.Mapping[str, int | float | bool] | None = None,
    ) -> MirFunction:
        """Compile a `@ll.fn` directly from AST into a standalone `paal.mir.Function`."""

        if not isinstance(fn_obj, types.FunctionType):
            raise LowerError(f'expected Python function, got {fn_obj!r}')
        meta = get_fn_meta(fn_obj)
        fname = (meta.symbol_name or fn_obj.__name__) if meta is not None else fn_obj.__name__
        fdef = _get_cached_ast(fn_obj)
        ns = self._build_fn_ns(fn_obj)
        fn_spec = dict(spec) if spec else {}
        ftype = self._resolve_func_sig(fdef, ns, set(fn_spec))

        ret_mty = _ctype_to_mir_ty(ftype.ret, self._layout)
        mir_params = [
            (check.not_none(_ctype_to_mir_ty(p.ty, self._layout)), p.name or f'p{i}')
            for i, p in enumerate(ftype.params)
        ]
        b = FunctionBuilder(fname, ret=ret_mty, params=mir_params)
        self._b = b
        self._lbl_n = 0
        self._lbl_prefix = 'mf_'
        self._frames = []
        b.block('entry')
        arg_vals: list[Value] = [b.param(p.name or f'p{i}') for i, p in enumerate(ftype.params)]
        try:
            self._emit_fn_body(
                fdef=fdef,
                ns=ns,
                ftype=ftype,
                arg_vals=arg_vals,
                fn_spec=fn_spec,
                inline_exit=None,
            )
        finally:
            self._frames.clear()
            self._b = None
        return b.fn

    def emit_inline(
            self,
            fn_obj: ta.Callable[..., ta.Any],
            b: FunctionBuilder,
            args: ta.Sequence[Value],
            *,
            spec: ta.Mapping[str, int | float | bool] | None = None,
            label_prefix: str = 'mfi_',
    ) -> Temp | None:
        """Emit a `@ll.fn` directly from AST inline into an active `paal.mir.FunctionBuilder`!"""

        if not isinstance(fn_obj, types.FunctionType):
            raise LowerError(f'expected Python function, got {fn_obj!r}')
        fdef = _get_cached_ast(fn_obj)
        ns = self._build_fn_ns(fn_obj)
        fn_spec = dict(spec) if spec else {}
        ftype = self._resolve_func_sig(fdef, ns, set(fn_spec))
        if len(args) != len(ftype.params):
            raise LowerError(f'inline call to {fn_obj.__name__!r} expected {len(ftype.params)} args, got {len(args)}')

        prev_b = self._b
        prev_pref = self._lbl_prefix
        self._b = b
        self._lbl_prefix = label_prefix
        try:
            return self._emit_inline_call(fdef=fdef, ns=ns, ftype=ftype, arg_vals=list(args), fn_spec=fn_spec)
        finally:
            self._b = prev_b
            self._lbl_prefix = prev_pref

    ##
    # Internal lowering helpers.

    def _cur_b(self) -> FunctionBuilder:
        return check.not_none(self._b)

    def _cur_frame(self) -> _FnFrame:
        return self._frames[-1]

    def _is_terminated(self) -> bool:
        cur = self._cur_b().cur_block
        return cur is not None and cur.term is not None

    def _fresh_lbl(self, tag: str) -> str:
        self._lbl_n += 1
        return f'{self._lbl_prefix}{tag}_{self._lbl_n}'

    def _hoist_alloc(self, size: int) -> Temp:
        b = self._cur_b()
        dst = b.tmp()
        entry: Block = b.fn.blocks[0]
        idx = 0
        while idx < len(entry.insts) and isinstance(entry.insts[idx], MirPhi):
            idx += 1
        entry.insts.insert(idx, Alloc(dst, max(size, 1)))
        return dst

    def _emit_zero_mem(self, base: Value, size: int) -> None:
        b = self._cur_b()
        off = 0
        while off + 8 <= size:
            a = base if off == 0 else b.add(base, ScalarConst(off), ty=Ty.L)
            b.store(ScalarConst(0), a, ty=Ty.L)
            off += 8
        while off < size:
            a = base if off == 0 else b.add(base, ScalarConst(off), ty=Ty.L)
            b.store(ScalarConst(0), a, ty=Ty.W, op='storeb')
            off += 1

    def _emit_blit(self, dst: Value, src: Value, size: int) -> None:
        b = self._cur_b()
        off = 0
        while off + 8 <= size:
            sa = src if off == 0 else b.add(src, ScalarConst(off), ty=Ty.L)
            da = dst if off == 0 else b.add(dst, ScalarConst(off), ty=Ty.L)
            b.store(b.load(sa, ty=Ty.L), da, ty=Ty.L)
            off += 8
        while off < size:
            sa = src if off == 0 else b.add(src, ScalarConst(off), ty=Ty.L)
            da = dst if off == 0 else b.add(dst, ScalarConst(off), ty=Ty.L)
            b.store(b.load(sa, ty=Ty.W, op='loadub'), da, ty=Ty.W, op='storeb')
            off += 1

    def _build_fn_ns(self, fn: types.FunctionType) -> dict[str, ta.Any]:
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

            raise LowerError(f'unknown llpy2 type name in MIR fast-path: {ann.id!r}')

        if isinstance(ann, ast.Subscript) and isinstance(ann.value, (ast.Name, ast.Attribute)):
            head = ann.value.id if isinstance(ann.value, ast.Name) else ann.value.attr

            if head in ('Ptr', 'ConstPtr', 'Ref'):
                return PtrType(self._resolve_ann(ann.slice, ns), is_const=(head == 'ConstPtr'))

            if head == 'Atomic':
                return self._bridge.to_ctype(LlAtomicType(self._resolve_ann(ann.slice, ns)), ns)

            if head == 'Array' and isinstance(ann.slice, ast.Tuple) and len(ann.slice.elts) == 2:
                elem = self._resolve_ann(ann.slice.elts[0], ns)
                return ArrayType(elem, self._eval_const_expr(ann.slice.elts[1], ns))

        try:
            desc = eval(compile(ast.Expression(ann), '<ann>', 'eval'), {}, dict(ns))  # noqa: S307
            return self._bridge.to_ctype(desc, ns)
        except Exception as exc:
            raise LowerError(f'cannot resolve annotation {ast.dump(ann)}: {exc}') from exc

    def _eval_const_expr(self, node: ast.expr, ns: ta.Mapping[str, ta.Any]) -> int:
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return int(node.value)

        if isinstance(node, ast.Subscript):
            head = (
                node.value.id if isinstance(node.value, ast.Name)
                else (node.value.attr if isinstance(node.value, ast.Attribute) else None)
            )
            if head == 'Literal':
                return self._eval_const_expr(node.slice, ns)

        if isinstance(node, ast.Name):
            if self._frames and node.id in self._cur_frame().const_locals:
                return int(self._cur_frame().const_locals[node.id])

            if node.id in self._c_consts:
                return self._c_consts[node.id]

            if node.id in ns and isinstance(ns[node.id], int):
                return int(ns[node.id])

        try:
            val = eval(compile(ast.Expression(node), '<const>', 'eval'), {}, dict(ns))  # noqa: S307
        except (NameError, SyntaxError, TypeError, ValueError, AttributeError) as exc:
            raise LowerError(f'expected compile-time integer constant: {ast.dump(node)}') from exc

        if ta.get_origin(val) is ta.Literal:
            largs = ta.get_args(val)
            if len(largs) == 1 and isinstance(largs[0], int):
                return int(largs[0])

        if isinstance(val, int):
            return int(val)

        raise LowerError(f'expected compile-time integer constant: {ast.dump(node)}')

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

    def _emit_inline_call(
            self,
            *,
            fdef: ast.FunctionDef,
            ns: dict[str, ta.Any],
            ftype: FuncType,
            arg_vals: list[Value],
            fn_spec: dict[str, int | float | bool],
    ) -> Temp | None:
        b = self._cur_b()
        exit_lbl = self._fresh_lbl('in_exit')
        rets = self._emit_fn_body(
            fdef=fdef,
            ns=ns,
            ftype=ftype,
            arg_vals=arg_vals,
            fn_spec=fn_spec,
            inline_exit=exit_lbl,
        )
        b.block(exit_lbl)
        ret_mty = _ctype_to_mir_ty(ftype.ret, self._layout)
        if ret_mty is None or not rets:
            return None
        if len(rets) == 1:
            return b.copy(rets[0][1], ty=ret_mty)
        res = b.tmp()
        b.emit(MirPhi(res, ret_mty, tuple(rets)))
        return res

    def _emit_fn_body(
            self,
            *,
            fdef: ast.FunctionDef,
            ns: dict[str, ta.Any],
            ftype: FuncType,
            arg_vals: list[Value],
            fn_spec: dict[str, int | float | bool],
            inline_exit: str | None,
    ) -> list[tuple[str, Value]]:
        b = self._cur_b()
        frame = _FnFrame(
            ns=ns,
            ret_ty=ftype.ret,
            locals_={},
            const_locals=dict(fn_spec),
            break_stack=[],
            continue_stack=[],
            raii_scopes=[_MRaiiScope()],
            inline_exit=inline_exit,
            inline_rets=[],
        )
        self._frames.append(frame)
        try:
            for p, av in zip(ftype.params, arg_vals):
                slot = self._hoist_alloc(self._layout.size_of(p.ty))
                mty = check.not_none(_ctype_to_mir_ty(p.ty, self._layout))
                b.store(av, slot, ty=mty, op=_store_op(p.ty, self._layout))
                if p.name:
                    frame.locals_[p.name] = _MLocal(slot=slot, ty=p.ty)

            for stmt in fdef.body:
                if self._is_terminated():
                    break
                self._lower_stmt(stmt)

            if not self._is_terminated():
                self._emit_raii_down_to(0)
                if inline_exit is not None:
                    b.jmp(inline_exit)
                elif isinstance(ftype.ret, VoidType):
                    b.ret(None)
                else:
                    b.ret(ScalarConst(0))
            return frame.inline_rets
        finally:
            self._frames.pop()

    ##
    # Statements.

    def _lower_stmt(self, stmt: ast.stmt) -> None:
        b = self._cur_b()
        fr = self._cur_frame()

        if isinstance(stmt, (ast.Pass, ast.Global)):
            return

        if isinstance(stmt, ast.Expr):
            if isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                return

            self._lower_expr(stmt.value)
            return

        if isinstance(stmt, ast.AnnAssign):
            if not isinstance(stmt.target, ast.Name):
                raise LowerError('annotated assignment target must be a variable name')
            ty = self._resolve_ann(stmt.annotation, fr.ns)
            slot = self._hoist_alloc(self._layout.size_of(ty))
            fr.locals_[stmt.target.id] = _MLocal(slot=slot, ty=ty)
            fr.const_locals.pop(stmt.target.id, None)
            if stmt.value is None:
                self._emit_zero_mem(slot, self._layout.size_of(ty))
            else:
                self._store_to_lval(_MLVal(slot, ty), self._lower_expr(stmt.value))
            return

        if isinstance(stmt, ast.Assign):
            if len(stmt.targets) != 1:
                raise LowerError('chained assignment not supported')
            tgt = stmt.targets[0]
            val = self._lower_expr(stmt.value)
            if isinstance(tgt, ast.Name) and tgt.id not in fr.locals_:
                slot = self._hoist_alloc(self._layout.size_of(val.ty))
                fr.locals_[tgt.id] = _MLocal(slot=slot, ty=val.ty)
                fr.const_locals.pop(tgt.id, None)
                self._store_to_lval(_MLVal(slot, val.ty), val)
                return
            self._store_to_lval(self._lower_lval(tgt), val)
            return

        if isinstance(stmt, ast.AugAssign):
            lv = self._lower_lval(stmt.target)
            cur = self._load_from_lval(lv)
            rhs = self._lower_expr(stmt.value)
            self._store_to_lval(lv, self._emit_binop(stmt.op, cur, rhs))
            return

        if isinstance(stmt, ast.Return):
            if stmt.value is None or isinstance(fr.ret_ty, VoidType):
                if stmt.value is not None:
                    self._lower_expr(stmt.value)
                self._emit_raii_down_to(0)
                if fr.inline_exit is not None:
                    b.jmp(fr.inline_exit)
                else:
                    b.ret(None)
                return
            val = self._convert(self._lower_expr(stmt.value), fr.ret_ty)
            self._emit_raii_down_to(0)
            if fr.inline_exit is not None:
                cur_lbl = check.not_none(b.cur_block).label
                fr.inline_rets.append((cur_lbl, val.val))
                b.jmp(fr.inline_exit)
            else:
                b.ret(val.val)
            return

        if isinstance(stmt, ast.If):
            self._lower_if(stmt)
            return

        if isinstance(stmt, ast.While):
            self._lower_while(stmt)
            return

        if isinstance(stmt, ast.For):
            self._lower_for(stmt)
            return

        if isinstance(stmt, ast.Match):
            self._lower_match(stmt)
            return

        if isinstance(stmt, ast.With):
            self._lower_with(stmt)
            return

        if isinstance(stmt, ast.Break):
            lbl, depth = fr.break_stack[-1]
            self._emit_raii_down_to(depth)
            b.jmp(lbl)
            return

        if isinstance(stmt, ast.Continue):
            lbl, depth = fr.continue_stack[-1]
            self._emit_raii_down_to(depth)
            b.jmp(lbl)
            return

        raise LowerError(f'unsupported statement in MIR fast-path: {type(stmt).__name__}')

    def _lower_if(self, stmt: ast.If) -> None:
        b = self._cur_b()
        cold_then = False
        cold_else = False
        test_expr = stmt.test

        if isinstance(test_expr, ast.Call) and isinstance(test_expr.func, ast.Name) and len(test_expr.args) == 1:
            hint_name = test_expr.func.id
            if hint_name == 'unlikely':
                cold_then = True
                test_expr = test_expr.args[0]
            elif hint_name == 'likely':
                cold_else = True
                test_expr = test_expr.args[0]

        cond_v = self._lower_expr(test_expr)
        if cond_v.cval is not None:
            for s in (stmt.body if bool(cond_v.cval) else stmt.orelse):
                if self._is_terminated():
                    break
                self._lower_stmt(s)
            return

        cond = self._to_cond_w(cond_v)
        then_lbl = self._fresh_lbl('if_t')
        end_lbl = self._fresh_lbl('if_e')

        if cold_then:
            b.mark_cold(then_lbl)

        if stmt.orelse:
            else_lbl = self._fresh_lbl('if_f')
            if cold_else:
                b.mark_cold(else_lbl)
            b.jnz(cond, then_lbl, else_lbl)

            b.block(then_lbl)
            for s in stmt.body:
                if self._is_terminated():
                    break
                self._lower_stmt(s)
            if not self._is_terminated():
                b.jmp(end_lbl)

            b.block(else_lbl)
            for s in stmt.orelse:
                if self._is_terminated():
                    break
                self._lower_stmt(s)
            if not self._is_terminated():
                b.jmp(end_lbl)

        else:
            b.jnz(cond, then_lbl, end_lbl)

            b.block(then_lbl)
            for s in stmt.body:
                if self._is_terminated():
                    break
                self._lower_stmt(s)
            if not self._is_terminated():
                b.jmp(end_lbl)

        b.block(end_lbl)

    def _lower_while(self, stmt: ast.While) -> None:
        b = self._cur_b()
        fr = self._cur_frame()
        cond_lbl = self._fresh_lbl('wh_c')
        body_lbl = self._fresh_lbl('wh_b')
        end_lbl = self._fresh_lbl('wh_e')
        b.jmp(cond_lbl)
        b.block(cond_lbl)
        b.jnz(self._to_cond_w(self._lower_expr(stmt.test)), body_lbl, end_lbl)
        depth = len(fr.raii_scopes)
        fr.break_stack.append((end_lbl, depth))
        fr.continue_stack.append((cond_lbl, depth))
        try:
            b.block(body_lbl)
            for s in stmt.body:
                if self._is_terminated():
                    break
                self._lower_stmt(s)
            if not self._is_terminated():
                b.jmp(cond_lbl)
        finally:
            fr.break_stack.pop()
            fr.continue_stack.pop()
        b.block(end_lbl)

    def _lower_for(self, stmt: ast.For) -> None:
        if not (
            isinstance(stmt.target, ast.Name)
            and isinstance(stmt.iter, ast.Call)
            and isinstance(stmt.iter.func, ast.Name)
            and stmt.iter.func.id == 'range'
        ):
            raise LowerError('MIR fast-path `for` supports `for i in range(...)`')

        rargs = stmt.iter.args
        if len(rargs) == 1:
            start_v = _MVal(ScalarConst(0), C_LONG, 0)
            stop_v = self._convert(self._lower_expr(rargs[0]), C_LONG)
            step_v = _MVal(ScalarConst(1), C_LONG, 1)
        elif len(rargs) == 2:
            start_v = self._convert(self._lower_expr(rargs[0]), C_LONG)
            stop_v = self._convert(self._lower_expr(rargs[1]), C_LONG)
            step_v = _MVal(ScalarConst(1), C_LONG, 1)
        elif len(rargs) == 3:
            start_v = self._convert(self._lower_expr(rargs[0]), C_LONG)
            stop_v = self._convert(self._lower_expr(rargs[1]), C_LONG)
            step_v = self._convert(self._lower_expr(rargs[2]), C_LONG)
        else:
            raise LowerError('range() expects 1 to 3 arguments')

        b = self._cur_b()
        fr = self._cur_frame()
        iname = stmt.target.id
        if iname in fr.locals_:
            islot = fr.locals_[iname].slot
            ity = fr.locals_[iname].ty
        else:
            ity = C_LONG
            islot = self._hoist_alloc(8)
            fr.locals_[iname] = _MLocal(slot=islot, ty=ity)
        self._store_to_lval(_MLVal(islot, ity), start_v)

        cond_lbl = self._fresh_lbl('for_c')
        body_lbl = self._fresh_lbl('for_b')
        step_lbl = self._fresh_lbl('for_s')
        end_lbl = self._fresh_lbl('for_e')

        b.jmp(cond_lbl)
        b.block(cond_lbl)
        cur_i = self._convert(self._load_from_lval(_MLVal(islot, ity)), C_LONG)
        cmp_op = 'csgtl' if (isinstance(step_v.cval, int) and step_v.cval < 0) else 'csltl'
        b.jnz(b.cmp(cmp_op, cur_i.val, stop_v.val, ty=Ty.W), body_lbl, end_lbl)

        depth = len(fr.raii_scopes)
        fr.break_stack.append((end_lbl, depth))
        fr.continue_stack.append((step_lbl, depth))
        try:
            b.block(body_lbl)
            for s in stmt.body:
                if self._is_terminated():
                    break
                self._lower_stmt(s)
            if not self._is_terminated():
                b.jmp(step_lbl)
        finally:
            fr.break_stack.pop()
            fr.continue_stack.pop()

        b.block(step_lbl)
        cur_i2 = self._convert(self._load_from_lval(_MLVal(islot, ity)), C_LONG)
        nxt = b.add(cur_i2.val, step_v.val, ty=Ty.L)
        self._store_to_lval(_MLVal(islot, ity), _MVal(nxt, C_LONG))
        b.jmp(cond_lbl)
        b.block(end_lbl)

    def _lower_match(self, stmt: ast.Match) -> None:
        b = self._cur_b()
        fr = self._cur_frame()
        subj = self._convert(self._lower_expr(stmt.subject), C_LONG).val
        end_lbl = self._fresh_lbl('m_end')
        default_lbl = end_lbl
        cases: list[tuple[int, str]] = []
        arms: list[tuple[str, list[ast.stmt]]] = []
        for case in stmt.cases:
            lbl = self._fresh_lbl('m_arm')
            pat = case.pattern
            if isinstance(pat, ast.MatchAs) and pat.pattern is None:
                default_lbl = lbl
            else:
                for iv in self._extract_match_ints(pat, fr.ns):
                    cases.append((iv, lbl))
            arms.append((lbl, case.body))

        for ci, (cv, tgt_lbl) in enumerate(cases):
            nxt_lbl = default_lbl if ci + 1 == len(cases) else self._fresh_lbl(f'm_chk{ci}')
            b.jnz(b.cmp('ceql', subj, ScalarConst(cv), ty=Ty.W), tgt_lbl, nxt_lbl)
            if ci + 1 < len(cases):
                b.block(nxt_lbl)
        if not cases:
            b.jmp(default_lbl)

        for lbl, body in arms:
            b.block(lbl)
            for s in body:
                if self._is_terminated():
                    break
                self._lower_stmt(s)
            if not self._is_terminated():
                b.jmp(end_lbl)
        b.block(end_lbl)

    def _extract_match_ints(self, pat: ast.pattern, ns: ta.Mapping[str, ta.Any]) -> list[int]:
        if isinstance(pat, ast.MatchValue):
            return [self._eval_const_expr(pat.value, ns)]
        if isinstance(pat, ast.MatchOr):
            out: list[int] = []
            for p in pat.patterns:
                out.extend(self._extract_match_ints(p, ns))
            return out
        raise LowerError(f'unsupported match pattern in MIR fast-path: {type(pat).__name__}')

    def _lower_with(self, stmt: ast.With) -> None:
        fr = self._cur_frame()
        fr.raii_scopes.append(_MRaiiScope())
        try:
            for item in stmt.items:
                gv = self._lower_expr(item.context_expr)
                if not isinstance(gv.ty, RecordRefType):
                    raise LowerError('`with` guard must be a @ll.struct')
                gty = gv.ty
                gslot = self._hoist_alloc(self._layout.size_of(gty))
                self._emit_blit(gslot, gv.val, self._layout.size_of(gty))
                spec = check.not_none(self._bridge.struct_specs.get(gty.tag or ''))

                if isinstance((ent := spec.methods.get('__enter__')), types.FunctionType):
                    self._inline_struct_method(spec, ent, gslot, [])

                if item.optional_vars is not None:
                    if not isinstance(item.optional_vars, ast.Name):
                        raise LowerError('`with ... as var` target must be a simple variable name')
                    pslot = self._hoist_alloc(8)
                    self._cur_b().store(gslot, pslot, ty=Ty.L)
                    fr.locals_[item.optional_vars.id] = _MLocal(slot=pslot, ty=PtrType(gty))

                if isinstance((ex := spec.methods.get('__exit__')), types.FunctionType):
                    fr.raii_scopes[-1].entries.append(_MRaiiExit(
                        guard_slot=gslot,
                        guard_ty=gty,
                        exit_fn=ex,
                        struct_spec=spec,
                    ))

            for s in stmt.body:
                if self._is_terminated():
                    break
                self._lower_stmt(s)
            if not self._is_terminated():
                self._emit_raii_down_to(len(fr.raii_scopes) - 1)
        finally:
            fr.raii_scopes.pop()

    def _emit_raii_down_to(self, depth: int) -> None:
        fr = self._cur_frame()
        for sc in reversed(fr.raii_scopes[depth:]):
            for entry in reversed(sc.entries):
                if self._is_terminated():
                    return
                self._inline_struct_method(
                    entry.struct_spec,
                    entry.exit_fn,
                    entry.guard_slot,
                    [],
                    is_raii_exit=True,
                )

    def _inline_struct_method(
            self,
            spec: StructSpec,
            mfn: types.FunctionType,
            self_ptr: Value,
            extra_args: list[_MVal],
            *,
            is_raii_exit: bool = False,
    ) -> _MVal:
        fdef = _get_cached_ast(mfn)
        mns = self._build_fn_ns(mfn)
        mns[spec.name] = spec.cls
        ftype = self._resolve_func_sig(fdef, mns, set(), default_self_struct=spec, is_raii_exit=is_raii_exit)
        conv_args = [self_ptr]
        for idx, av in enumerate(extra_args):
            conv_args.append(self._convert(av, ftype.params[idx + 1].ty).val)
        res = self._emit_inline_call(fdef=fdef, ns=mns, ftype=ftype, arg_vals=conv_args, fn_spec={})
        return _MVal(res if res is not None else ScalarConst(0), ftype.ret)

    ##
    # Expressions & lvalues.

    def _lower_lval(self, node: ast.expr) -> _MLVal:
        b = self._cur_b()
        fr = self._cur_frame()
        if isinstance(node, ast.Name):
            if node.id in fr.locals_:
                lv = fr.locals_[node.id]
                return _MLVal(lv.slot, lv.ty)
            raise LowerError(f'undeclared lvalue variable in MIR fast-path: {node.id!r}')

        if isinstance(node, ast.Attribute):
            if node.attr == 'deref':
                pv = self._lower_expr(node.value)
                pty = decay_type(pv.ty)
                if not isinstance(pty, PtrType):
                    raise LowerError('.deref requires a pointer')
                return _MLVal(pv.val, pty.pointee)
            bv = self._lower_expr(node.value)
            bty = strip_atomic(bv.ty)
            if isinstance(bty, PtrType) and isinstance(bty.pointee, RecordRefType):
                rref = bty.pointee
            elif isinstance(bty, RecordRefType):
                rref = bty
            else:
                raise LowerError(f'cannot access field {node.attr!r} on {bty!r}')
            fl = self._layout.record_layout(rref.record_id).by_name.get(node.attr)
            if fl is None:
                raise LowerError(f'struct {rref.tag!r} has no field {node.attr!r}')
            addr = bv.val if fl.offset == 0 else b.add(bv.val, ScalarConst(fl.offset), ty=Ty.L)
            return _MLVal(addr, fl.ty)

        if isinstance(node, ast.Subscript):
            bv = self._lower_expr(node.value)
            iv = self._convert(self._lower_expr(node.slice), C_LONG)
            bty = decay_type(bv.ty)
            if not isinstance(bty, PtrType):
                raise LowerError(f'cannot index non-pointer {bv.ty!r}')
            stride = self._layout.size_of(bty.pointee)
            off: Value = iv.val if stride == 1 else b.mul(iv.val, ScalarConst(stride), ty=Ty.L)
            return _MLVal(b.add(bv.val, off, ty=Ty.L), bty.pointee)

        raise LowerError(f'expression is not addressable in MIR fast-path: {ast.dump(node)}')

    def _load_from_lval(self, lv: _MLVal) -> _MVal:
        b = self._cur_b()
        if isinstance(lv.ty, (RecordRefType, ArrayType)):
            return _MVal(lv.addr, lv.ty)
        raw = strip_atomic(lv.ty)
        is_atom = raw is not lv.ty
        mty = check.not_none(_ctype_to_mir_ty(raw, self._layout))
        val = b.load(
            lv.addr,
            ty=mty,
            op=_load_op(raw, self._layout),
            atomic=('acquire' if is_atom else None),
        )
        return _MVal(val, raw)

    def _store_to_lval(self, lv: _MLVal, val: _MVal) -> None:
        b = self._cur_b()
        if isinstance(lv.ty, RecordRefType):
            self._emit_blit(lv.addr, val.val, self._layout.size_of(lv.ty))
            return
        raw = strip_atomic(lv.ty)
        is_atom = raw is not lv.ty
        cv = self._convert(val, raw)
        mty = check.not_none(_ctype_to_mir_ty(raw, self._layout))
        b.store(
            cv.val,
            lv.addr,
            ty=mty,
            op=_store_op(raw, self._layout),
            atomic=('release' if is_atom else None),
        )

    def _lower_expr(self, node: ast.expr) -> _MVal:  # noqa: C901, PLR0911, PLR0912
        b = self._cur_b()
        fr = self._cur_frame()

        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                return _MVal(ScalarConst(1 if node.value else 0), C_BOOL, node.value)

            if isinstance(node.value, int):
                return _MVal(ScalarConst(node.value), C_LONG, node.value)

            if isinstance(node.value, float):
                bits = _UNPACK_U64(_PACK_F64(node.value))[0]
                return _MVal(b.from_bits(Const(bits)), C_DOUBLE, node.value)

            if node.value is None:
                return _MVal(ScalarConst(0), C_VOID_PTR, 0)

            raise LowerError(f'unsupported constant in MIR fast-path: {node.value!r}')

        if isinstance(node, ast.Name):
            if node.id in fr.const_locals:
                cv = fr.const_locals[node.id]

                if isinstance(cv, bool):
                    return _MVal(ScalarConst(1 if cv else 0), C_BOOL, cv)

                if isinstance(cv, float):
                    bits = _UNPACK_U64(_PACK_F64(cv))[0]
                    return _MVal(b.from_bits(Const(bits)), C_DOUBLE, cv)

                return _MVal(ScalarConst(int(cv)), C_LONG, int(cv))

            if node.id in fr.locals_:
                return self._load_from_lval(self._lower_lval(node))

            if node.id in self._c_consts:
                iv = self._c_consts[node.id]
                return _MVal(ScalarConst(iv), C_LONG, iv)

            obj = fr.ns.get(node.id)

            if isinstance(obj, bool):
                return _MVal(ScalarConst(1 if obj else 0), C_BOOL, obj)

            if isinstance(obj, int):
                return _MVal(ScalarConst(obj), C_LONG, obj)

            if isinstance(obj, float):
                bits = _UNPACK_U64(_PACK_F64(obj))[0]
                return _MVal(b.from_bits(Const(bits)), C_DOUBLE, obj)

            raise LowerError(f'undeclared identifier in MIR fast-path: {node.id!r}')

        if isinstance(node, (ast.Attribute, ast.Subscript)):
            return self._load_from_lval(self._lower_lval(node))

        if isinstance(node, ast.UnaryOp):
            v = self._lower_expr(node.operand)

            if isinstance(node.op, ast.UAdd):
                return v

            if isinstance(node.op, ast.USub):
                if isinstance(v.cval, int) and not isinstance(v.cval, bool):
                    return _MVal(ScalarConst(-v.cval), v.ty, -v.cval)

                mty = check.not_none(_ctype_to_mir_ty(v.ty, self._layout))
                return _MVal(b.sub(ScalarConst(0), v.val, ty=mty), v.ty)

            if isinstance(node.op, ast.Invert):
                mty = check.not_none(_ctype_to_mir_ty(v.ty, self._layout))
                return _MVal(b.xor(v.val, ScalarConst(-1), ty=mty), v.ty)

            if isinstance(node.op, ast.Not):
                if v.cval is not None:
                    nb = not bool(v.cval)
                    return _MVal(ScalarConst(1 if nb else 0), C_BOOL, nb)

                return _MVal(b.cmp('ceqw', self._to_cond_w(v), ScalarConst(0), ty=Ty.W), C_BOOL)

            raise LowerError(f'unsupported unary op: {type(node.op).__name__}')

        if isinstance(node, ast.BinOp):
            return self._emit_binop(node.op, self._lower_expr(node.left), self._lower_expr(node.right))

        if isinstance(node, ast.BoolOp):
            return self._lower_boolop(node)

        if isinstance(node, ast.Compare):
            return self._lower_compare(node)

        if isinstance(node, ast.IfExp):
            cond_v = self._lower_expr(node.test)
            if cond_v.cval is not None:
                return self._lower_expr(node.body if bool(cond_v.cval) else node.orelse)
            t_lbl = self._fresh_lbl('ix_t')
            f_lbl = self._fresh_lbl('ix_f')
            e_lbl = self._fresh_lbl('ix_e')
            b.jnz(self._to_cond_w(cond_v), t_lbl, f_lbl)
            b.block(t_lbl)
            tv = self._lower_expr(node.body)
            slot = self._hoist_alloc(self._layout.size_of(tv.ty))
            self._store_to_lval(_MLVal(slot, tv.ty), tv)
            b.jmp(e_lbl)
            b.block(f_lbl)
            fv = self._lower_expr(node.orelse)
            self._store_to_lval(_MLVal(slot, tv.ty), fv)
            b.jmp(e_lbl)
            b.block(e_lbl)
            return self._load_from_lval(_MLVal(slot, tv.ty))

        if isinstance(node, ast.Call):
            return self._lower_call(node)

        raise LowerError(f'unsupported expression in MIR fast-path: {type(node).__name__}')

    def _emit_binop(self, op: ast.operator, lhs: _MVal, rhs: _MVal) -> _MVal:  # noqa: PLR0911
        b = self._cur_b()
        lty = decay_type(lhs.ty)
        rty = decay_type(rhs.ty)
        if isinstance(lty, PtrType) and isinstance(op, (ast.Add, ast.Sub)) and is_integer_type(rty):
            idx = self._convert(rhs, C_LONG).val
            stride = self._layout.size_of(lty.pointee) if not isinstance(lty.pointee, VoidType) else 1
            if stride != 1:
                idx = b.mul(idx, ScalarConst(stride), ty=Ty.L)
            if isinstance(op, ast.Sub):
                idx = b.sub(ScalarConst(0), idx, ty=Ty.L)
            return _MVal(b.add(lhs.val, idx, ty=Ty.L), lty)

        cty = self._common_arith_type(lty, rty)
        lc = self._convert(lhs, cty)
        rc = self._convert(rhs, cty)
        mty = check.not_none(_ctype_to_mir_ty(cty, self._layout))
        it = as_int_type(cty)
        is_unsigned = it is not None and not it.signed

        if isinstance(op, ast.Add):
            return _MVal(b.add(lc.val, rc.val, ty=mty), cty)

        if isinstance(op, ast.Sub):
            return _MVal(b.sub(lc.val, rc.val, ty=mty), cty)

        if isinstance(op, ast.Mult):
            return _MVal(b.mul(lc.val, rc.val, ty=mty), cty)

        if isinstance(op, (ast.Div, ast.FloorDiv)):
            return _MVal(b.udiv(lc.val, rc.val, ty=mty) if is_unsigned else b.div(lc.val, rc.val, ty=mty), cty)

        if isinstance(op, ast.Mod):
            return _MVal(b.urem(lc.val, rc.val, ty=mty) if is_unsigned else b.rem(lc.val, rc.val, ty=mty), cty)

        if isinstance(op, ast.BitAnd):
            return _MVal(b.and_(lc.val, rc.val, ty=mty), cty)

        if isinstance(op, ast.BitOr):
            return _MVal(b.or_(lc.val, rc.val, ty=mty), cty)

        if isinstance(op, ast.BitXor):
            return _MVal(b.xor(lc.val, rc.val, ty=mty), cty)

        if isinstance(op, ast.LShift):
            return _MVal(b.shl(lc.val, rc.val, ty=mty), cty)

        if isinstance(op, ast.RShift):
            return _MVal(b.shr(lc.val, rc.val, ty=mty) if is_unsigned else b.sar(lc.val, rc.val, ty=mty), cty)

        raise LowerError(f'unsupported binop in MIR fast-path: {type(op).__name__}')

    def _lower_boolop(self, node: ast.BoolOp) -> _MVal:
        b = self._cur_b()
        is_and = isinstance(node.op, ast.And)
        slot = self._hoist_alloc(4)
        end_lbl = self._fresh_lbl('bo_e')
        for idx, expr in enumerate(node.values):
            c = self._to_cond_w(self._lower_expr(expr))
            b.store(c, slot, ty=Ty.W)
            if idx + 1 < len(node.values):
                nxt = self._fresh_lbl('bo_n')
                if is_and:
                    b.jnz(c, nxt, end_lbl)
                else:
                    b.jnz(c, end_lbl, nxt)
                b.block(nxt)
        b.jmp(end_lbl)
        b.block(end_lbl)
        return _MVal(b.load(slot, ty=Ty.W), C_BOOL)

    def _lower_compare(self, node: ast.Compare) -> _MVal:
        b = self._cur_b()
        left = self._lower_expr(node.left)
        acc: _MVal | None = None
        for op, comp in zip(node.ops, node.comparators):
            right = self._lower_expr(comp)
            lty = decay_type(left.ty)
            rty = decay_type(right.ty)
            cty: CType = (
                (lty if isinstance(lty, PtrType) else rty)
                if (isinstance(lty, PtrType) or isinstance(rty, PtrType)) else
                self._common_arith_type(lty, rty)
            )
            lc = self._convert(left, cty)
            rc = self._convert(right, cty)
            cur = _MVal(b.cmp(_cmp_mnemonic(op, cty, self._layout), lc.val, rc.val, ty=Ty.W), C_BOOL)
            acc = cur if acc is None else _MVal(b.and_(acc.val, cur.val, ty=Ty.W), C_BOOL)
            left = right
        return check.not_none(acc)

    def _lower_call(self, node: ast.Call) -> _MVal:  # noqa: C901, PLR0911, PLR0912
        b = self._cur_b()
        fr = self._cur_frame()

        # Struct method call -> inline directly into MIR!
        if isinstance(node.func, ast.Attribute):
            ov = self._lower_expr(node.func.value)
            oty = strip_atomic(ov.ty)
            if isinstance(oty, PtrType) and isinstance(oty.pointee, RecordRefType):
                rref = oty.pointee
            elif isinstance(oty, RecordRefType):
                rref = oty
            else:
                raise LowerError(f'cannot call method {node.func.attr!r} on {oty!r}')
            spec = check.not_none(self._bridge.struct_specs.get(rref.tag or ''))
            mfn = spec.methods.get(node.func.attr)
            if not isinstance(mfn, types.FunctionType):
                raise LowerError(f'struct {rref.tag!r} has no method {node.func.attr!r}')
            return self._inline_struct_method(spec, mfn, ov.val, [self._lower_expr(a) for a in node.args])

        if isinstance(node.func, ast.Subscript):
            return self._convert(self._lower_expr(node.args[0]), self._resolve_ann(node.func, fr.ns))

        if not isinstance(node.func, ast.Name):
            raise LowerError(f'unsupported call target in MIR fast-path: {ast.dump(node.func)}')

        name = node.func.id
        if name in SCALAR_TYPES:
            return self._convert(self._lower_expr(node.args[0]), SCALAR_TYPES[name].ctype)

        if name == 'addr_of':
            lv = self._lower_lval(node.args[0])
            return _MVal(lv.addr, PtrType(lv.ty))

        if name == 'deref':
            pv = self._lower_expr(node.args[0])
            pty = decay_type(pv.ty)
            if not isinstance(pty, PtrType):
                raise LowerError('deref() requires a pointer')
            return self._load_from_lval(_MLVal(pv.val, pty.pointee))

        if name == 'cast':
            return self._convert(self._lower_expr(node.args[1]), self._resolve_ann(node.args[0], fr.ns))

        if name == 'sizeof':
            sz = self._layout.size_of(self._resolve_ann(node.args[0], fr.ns))
            return _MVal(ScalarConst(sz), C_ULONG, sz)

        if name == 'alignof':
            al = self._layout.align_of(self._resolve_ann(node.args[0], fr.ns))
            return _MVal(ScalarConst(al), C_ULONG, al)

        if name == 'offsetof':
            cty = self._resolve_ann(node.args[0], fr.ns)
            if (
                not isinstance(cty, RecordRefType) or
                not (isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str))
            ):
                raise LowerError('invalid offsetof() args')
            fl = check.not_none(self._layout.record_layout(cty.record_id).by_name.get(node.args[1].value))
            return _MVal(ScalarConst(fl.offset), C_ULONG, fl.offset)

        if name == 'zero_init':
            zty = self._resolve_ann(node.args[0], fr.ns)
            slot = self._hoist_alloc(self._layout.size_of(zty))
            self._emit_zero_mem(slot, self._layout.size_of(zty))
            if isinstance(zty, (RecordRefType, ArrayType)):
                return _MVal(slot, zty)
            return self._load_from_lval(_MLVal(slot, zty))

        if name in ('likely', 'unlikely'):
            v = self._lower_expr(node.args[0])
            return _MVal(self._to_cond_w(v), C_BOOL, bool(v.cval) if v.cval is not None else None)

        if name == 'atomic_load':
            pv = self._lower_expr(node.args[0])
            pty = decay_type(pv.ty)
            if not isinstance(pty, PtrType):
                raise LowerError('atomic_load requires a pointer')
            vty = strip_atomic(pty.pointee)
            mty = check.not_none(_ctype_to_mir_ty(vty, self._layout))
            order = self._eval_mem_order(node.args[1]) if len(node.args) > 1 else MemoryOrder.ACQUIRE
            amode: ta.Literal['relaxed', 'acquire'] = 'relaxed' if order is MemoryOrder.RELAXED else 'acquire'
            return _MVal(b.load(pv.val, ty=mty, op=_load_op(vty, self._layout), atomic=amode), vty)

        if name == 'atomic_store':
            pv = self._lower_expr(node.args[0])
            pty = decay_type(pv.ty)
            if not isinstance(pty, PtrType):
                raise LowerError('atomic_store requires a pointer')
            vty = strip_atomic(pty.pointee)
            vv = self._convert(self._lower_expr(node.args[1]), vty)
            mty = check.not_none(_ctype_to_mir_ty(vty, self._layout))
            order = self._eval_mem_order(node.args[2]) if len(node.args) > 2 else MemoryOrder.RELEASE
            smode: ta.Literal['relaxed', 'release'] = 'relaxed' if order is MemoryOrder.RELAXED else 'release'
            b.store(vv.val, pv.val, ty=mty, op=_store_op(vty, self._layout), atomic=smode)
            return _MVal(ScalarConst(0), C_VOID)

        # Struct constructor call.
        obj = fr.ns.get(name)
        if (sp := get_struct_spec(obj)) is not None:
            rref = self._bridge.resolve_struct(sp, fr.ns)
            rl = self._layout.record_layout(rref.record_id)
            slot = self._hoist_alloc(rl.size)
            self._emit_zero_mem(slot, rl.size)
            for idx, arg in enumerate(node.args):
                fl = rl.by_name[sp.fields[idx].name]
                faddr = slot if fl.offset == 0 else b.add(slot, ScalarConst(fl.offset), ty=Ty.L)
                self._store_to_lval(_MLVal(faddr, fl.ty), self._lower_expr(arg))
            for kw in node.keywords:
                fl = rl.by_name[check.not_none(kw.arg)]
                faddr = slot if fl.offset == 0 else b.add(slot, ScalarConst(fl.offset), ty=Ty.L)
                self._store_to_lval(_MLVal(faddr, fl.ty), self._lower_expr(kw.value))
            return _MVal(slot, rref)

        # Direct call to sibling `@ll.fn` -> inline directly into MIR!
        if isinstance(obj, types.FunctionType) and get_fn_meta(obj) is not None:
            fdef = _get_cached_ast(obj)
            fns = self._build_fn_ns(obj)
            ftype = self._resolve_func_sig(fdef, fns, set())
            cargs = [
                self._convert(self._lower_expr(a), ftype.params[i].ty).val
                for i, a in enumerate(node.args)
            ]
            res = self._emit_inline_call(fdef=fdef, ns=fns, ftype=ftype, arg_vals=cargs, fn_spec={})
            return _MVal(res if res is not None else ScalarConst(0), ftype.ret)

        # External C function call resolved via `syms`.
        if name in self._c_funcs and name in self._syms:
            ftype = self._c_funcs[name]
            call_args = [
                (
                    check.not_none(_ctype_to_mir_ty(ftype.params[i].ty, self._layout)),
                    self._convert(self._lower_expr(a), ftype.params[i].ty).val,
                )
                for i, a in enumerate(node.args)
            ]
            rty = _ctype_to_mir_ty(ftype.ret, self._layout)
            res = b.call(Const(self._syms[name]), call_args, ty=rty)
            return _MVal(res if res is not None else ScalarConst(0), ftype.ret)

        raise LowerError(f'unknown call target in MIR fast-path: {name!r}')

    def _eval_mem_order(self, node: ast.expr) -> MemoryOrder:
        fr = self._cur_frame()
        if isinstance(node, ast.Name) and node.id in fr.ns and isinstance(fr.ns[node.id], MemoryOrder):
            return fr.ns[node.id]
        return MemoryOrder.SEQ_CST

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

    def _to_cond_w(self, v: _MVal) -> Value:
        b = self._cur_b()
        ty = strip_atomic(decay_type(v.ty))
        if isinstance(ty, FloatType):
            return b.cmp('cned' if ty.kind is FloatKind.DOUBLE else 'cnes', v.val, ScalarConst(0), ty=Ty.W)
        return b.cmp('cnel' if self._layout.size_of(ty) == 8 else 'cnew', v.val, ScalarConst(0), ty=Ty.W)

    def _convert(self, tv: _MVal, dst_ty: CType) -> _MVal:
        b = self._cur_b()
        src_ty = strip_atomic(decay_type(tv.ty))
        clean_dst = strip_atomic(dst_ty)
        if isinstance(clean_dst, RecordRefType) or src_ty == clean_dst:
            return _MVal(tv.val, clean_dst, tv.cval)

        sm = check.not_none(_ctype_to_mir_ty(src_ty, self._layout))
        dm = check.not_none(_ctype_to_mir_ty(clean_dst, self._layout))
        dit = as_int_type(clean_dst)

        if dit is not None and dit.is_bool:
            return _MVal(self._to_cond_w(tv), clean_dst)

        if sm is dm:
            return _MVal(tv.val, clean_dst, tv.cval)

        sit = as_int_type(src_ty)
        s_signed = sit is not None and sit.signed
        d_signed = dit is not None and dit.signed

        if sm is Ty.W and dm is Ty.L:
            d = b.tmp()
            b.emit(Conv(d, Ty.L, 'extsw' if s_signed else 'extuw', tv.val))
            return _MVal(d, clean_dst)

        if sm is Ty.L and dm is Ty.W:
            return _MVal(b.copy(tv.val, ty=Ty.W), clean_dst)

        if dm is Ty.D and sm in (Ty.W, Ty.L):
            op = ('sltof' if s_signed else 'ultof') if sm is Ty.L else ('swtof' if s_signed else 'uwtof')
            d = b.tmp()
            b.emit(Conv(d, Ty.D, op, tv.val))
            return _MVal(d, clean_dst)

        if sm is Ty.D and dm in (Ty.W, Ty.L):
            d = b.tmp()
            b.emit(Conv(d, dm, 'dtosi' if d_signed else 'dtoui', tv.val))
            return _MVal(d, clean_dst)

        raise LowerError(f'unsupported MIR fast-path cast {src_ty!r} -> {clean_dst!r}')
