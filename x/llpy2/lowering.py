"""
Direct typed-Python AST -> `paal.tools.c.ir.IrModule` lowerer for `x.llpy2` (zero C text generation!).

Reuses `paal.tools.c.types` (`RecordRegistry`, `LayoutCalculator`), `paal.tools.c.frontend` (`TypeConverter`,
`FunctionIrBuilder`), and `paal.tools.c.ir` directly, supporting:
- `@ll.fn` / `@ll.pyfunc` functions with optional compile-time `spec={...}` partial evaluation & dead-arm pruning
- `@ll.struct` value structs, nested structs, arrays, `Ptr[T]` / `Ref[T]` auto-deref & indexing, and `@ll.method`s
- `with Guard(...) as g:` zero-overhead RAII scope guards (`__enter__`/`__exit__` on fallthrough, return, break,
  continue)
- `global_var` & `thread_local` (`_Thread_local` -> `PT_TLS` / Darwin TLV)
- C11 atomics (`atomic_load`, `atomic_store`, `atomic_fetch_add`, `atomic_fetch_sub`, `atomic_exchange`, `atomic_cas`,
  `atomic_fence`)
- C-header interop via `CHeaderModule` (structs, `offsetof`/`sizeof`, integer constants, and `extern` C calls)
- Control flow: `if`/`elif`/`else`, `while`, `for i in range(...)`, `match` -> `Switch`, `break`, `continue`, `return`,
  ternary, short-circuit `and`/`or`, chained comparisons
"""
import ast
import inspect
import textwrap
import types
import typing as ta

from paal.tools.c.frontend.builder import FunctionIrBuilder
from paal.tools.c.frontend.typeconv import TypeConverter
from paal.tools.c.ir import IR_F64
from paal.tools.c.ir import IR_I32
from paal.tools.c.ir import IR_I64
from paal.tools.c.ir import IR_PTR
from paal.tools.c.ir import AggType
from paal.tools.c.ir import AtomicCas
from paal.tools.c.ir import AtomicFence
from paal.tools.c.ir import AtomicLoad
from paal.tools.c.ir import AtomicRmw
from paal.tools.c.ir import AtomicRmwKind
from paal.tools.c.ir import AtomicStore
from paal.tools.c.ir import BinOp
from paal.tools.c.ir import BinOpKind
from paal.tools.c.ir import Blit
from paal.tools.c.ir import Branch
from paal.tools.c.ir import Call
from paal.tools.c.ir import CallArg
from paal.tools.c.ir import Cast
from paal.tools.c.ir import CmpOp
from paal.tools.c.ir import CmpPred
from paal.tools.c.ir import DataBytes
from paal.tools.c.ir import DataFloat
from paal.tools.c.ir import DataInt
from paal.tools.c.ir import DataItem
from paal.tools.c.ir import DataZero
from paal.tools.c.ir import FloatConst
from paal.tools.c.ir import IntConst
from paal.tools.c.ir import IrFunction
from paal.tools.c.ir import IrGlobal
from paal.tools.c.ir import IrModule
from paal.tools.c.ir import IrParam
from paal.tools.c.ir import IrValue
from paal.tools.c.ir import Jump
from paal.tools.c.ir import Linkage
from paal.tools.c.ir import Load
from paal.tools.c.ir import MemoryOrder
from paal.tools.c.ir import PtrAdd
from paal.tools.c.ir import Reg
from paal.tools.c.ir import Return
from paal.tools.c.ir import ScalarType
from paal.tools.c.ir import Store
from paal.tools.c.ir import Switch
from paal.tools.c.ir import SymAddr
from paal.tools.c.ir import UnaryOp
from paal.tools.c.ir import UnaryOpKind
from paal.tools.c.ir import ZeroMem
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
from paal.tools.c.types import FloatType
from paal.tools.c.types import FuncParamType
from paal.tools.c.types import FuncType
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
from .decls import FnMeta
from .decls import GlobalVar
from .decls import get_fn_meta
from .errors import LowerError
from .types import SCALAR_TYPES
from .types import LlAtomicType
from .types import LlTypeBridge
from .types import StructSpec
from .types import get_struct_spec


##


@dc.dataclass(frozen=True, slots=True)
class _Val:
    val: IrValue
    ty: CType
    cval: int | float | bool | None = None


@dc.dataclass(frozen=True, slots=True)
class _LVal:
    addr: IrValue
    ty: CType


@dc.dataclass(frozen=True, slots=True)
class _LocalVar:
    slot: Reg
    ty: CType


@dc.dataclass(frozen=True, slots=True)
class _RaiiExit:
    guard_slot: Reg
    guard_ty: RecordRefType
    exit_fn_name: str
    exit_fn_ty: FuncType


@dc.dataclass(slots=True)
class _RaiiScope:
    entries: list[_RaiiExit] = dc.field(default_factory=list)


def _parse_func_ast(fn: types.FunctionType) -> ast.FunctionDef:
    src = textwrap.dedent(inspect.getsource(fn))
    tree = ast.parse(src)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            return node
    raise LowerError(f'could not locate FunctionDef AST for {fn.__qualname__}')


def _binop_kind(op: ast.operator, ty: CType) -> BinOpKind:
    del ty

    if isinstance(op, ast.Add):
        return BinOpKind.ADD

    if isinstance(op, ast.Sub):
        return BinOpKind.SUB

    if isinstance(op, ast.Mult):
        return BinOpKind.MUL

    if isinstance(op, (ast.Div, ast.FloorDiv)):
        return BinOpKind.DIV

    if isinstance(op, ast.Mod):
        return BinOpKind.REM

    if isinstance(op, ast.BitAnd):
        return BinOpKind.AND

    if isinstance(op, ast.BitOr):
        return BinOpKind.OR

    if isinstance(op, ast.BitXor):
        return BinOpKind.XOR

    if isinstance(op, ast.LShift):
        return BinOpKind.SHL

    if isinstance(op, ast.RShift):
        return BinOpKind.SHR

    raise LowerError(f'unsupported binary operator: {type(op).__name__}')


def _cmp_pred(op: ast.cmpop) -> CmpPred:
    if isinstance(op, ast.Eq):
        return CmpPred.EQ

    if isinstance(op, ast.NotEq):
        return CmpPred.NE

    if isinstance(op, ast.Lt):
        return CmpPred.LT

    if isinstance(op, ast.LtE):
        return CmpPred.LE

    if isinstance(op, ast.Gt):
        return CmpPred.GT

    if isinstance(op, ast.GtE):
        return CmpPred.GE

    raise LowerError(f'unsupported comparison operator: {type(op).__name__}')


class Llpy2Lowerer:
    """Lowers `x.llpy2` structs, globals, externs, and functions directly into `paal.tools.c.ir.IrModule`."""

    def __init__(
            self,
            *,
            target: TargetSpec | None = None,
            cheaders: ta.Sequence[CHeaderModule] = (),
    ) -> None:
        super().__init__()

        self._target = target if target is not None else host_target()
        # Reuse the first CHeaderModule's RecordRegistry if provided so imported C records keep identical IDs!
        if cheaders:
            self._records = cheaders[0].records
        else:
            self._records = RecordRegistry()
        self._layout = LayoutCalculator(self._target, self._records)
        self._typeconv = TypeConverter(layout=self._layout, records=self._records)
        self._bridge = LlTypeBridge(self._records)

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

        self._globals_map: dict[str, tuple[str, CType, GlobalVar]] = {}
        self._globals_list: list[IrGlobal] = []
        self._functions: list[IrFunction] = []
        self._fn_sigs: dict[str, tuple[str, FuncType, bool]] = {}  # key -> (ir_name, FuncType, is_extern)
        self._defined_fns: set[str] = set()
        self._extern_syms: set[str] = set()
        self._string_pool: dict[bytes, str] = {}
        self._pending_methods: list[tuple[StructSpec, str, types.FunctionType]] = []

        # Active function lowering state.
        self._fb: FunctionIrBuilder | None = None
        self._cur_ns: dict[str, ta.Any] = {}
        self._cur_ret_ty: CType = C_VOID
        self._locals: dict[str, _LocalVar] = {}
        self._const_locals: dict[str, int | float | bool] = {}
        self._break_stack: list[tuple[str, int]] = []
        self._continue_stack: list[tuple[str, int]] = []
        self._raii_scopes: list[_RaiiScope] = []

    @property
    def target(self) -> TargetSpec:
        return self._target

    @property
    def layout(self) -> LayoutCalculator:
        return self._layout

    @property
    def typeconv(self) -> TypeConverter:
        return self._typeconv

    @property
    def bridge(self) -> LlTypeBridge:
        return self._bridge

    def lower_module(
            self,
            *,
            module_name: str,
            structs: ta.Sequence[type] = (),
            globals_: ta.Sequence[GlobalVar] = (),
            externs: ta.Sequence[ExternFn] = (),
            functions: ta.Sequence[ta.Callable[..., ta.Any]] = (),
            specs: ta.Mapping[str, ta.Mapping[str, int | float | bool]] | None = None,
    ) -> IrModule:
        """Lower structs, globals, externs, and `@ll.fn` / `@ll.pyfunc` functions into a single `IrModule`."""

        # 1. Register structs and collect their methods.
        for scls in structs:
            sp = get_struct_spec(scls)
            if sp is None:
                raise LowerError(f'{scls!r} is not decorated with @ll.struct')
            ns = vars(inspect.getmodule(scls)) if inspect.getmodule(scls) is not None else {}
            self._bridge.resolve_struct(sp, ns)
            for mname, mfn in sp.methods.items():
                if isinstance(mfn, types.FunctionType):
                    self._pending_methods.append((sp, mname, mfn))

        # 2. Register explicit extern C functions.
        for ext in externs:
            ns = {}
            ptys = tuple(FuncParamType(None, self._bridge.to_ctype(p, ns)) for p in ext.params)
            rty = self._bridge.to_ctype(ext.ret, ns)
            self._fn_sigs[ext.name] = (ext.name, FuncType(ret=rty, params=ptys, vararg=ext.vararg), True)

        # 3. Register module globals & thread-locals.
        for gv in globals_:
            self._register_global(gv, {})

        # 4. Pre-register all function and struct-method signatures so mutual recursion works cleanly.
        fn_entries: list[
            tuple[
                FnMeta,
                ast.FunctionDef,
                dict[str, ta.Any],
                FuncType,
                dict[str, int | float | bool],
            ]
        ] = []
        spec_by_fn = specs or {}

        for fn_obj in functions:
            meta = get_fn_meta(fn_obj)
            if meta is None:
                if not isinstance(fn_obj, types.FunctionType):
                    raise LowerError(f'expected @ll.fn function, got {fn_obj!r}')
                meta = FnMeta(fn=fn_obj)
            fdef = _parse_func_ast(meta.fn)
            ns = self._build_fn_ns(meta.fn)
            fn_spec = dict(spec_by_fn.get(meta.symbol_name or meta.fn.__name__, {}))
            ir_name = meta.symbol_name or meta.fn.__name__
            ftype = self._resolve_func_sig(fdef, ns, set(fn_spec))
            self._fn_sigs[meta.fn.__name__] = (ir_name, ftype, False)
            self._fn_sigs[ir_name] = (ir_name, ftype, False)
            fn_entries.append((meta, fdef, ns, ftype, fn_spec))

        method_entries: list[tuple[str, types.FunctionType, ast.FunctionDef, dict[str, ta.Any], FuncType]] = []
        for sp, mname, mfn in self._pending_methods:
            fdef = _parse_func_ast(mfn)
            ns = self._build_fn_ns(mfn)
            ns[sp.name] = sp.cls
            ir_name = f'{sp.name}__{mname}'
            ftype = self._resolve_func_sig(
                fdef,
                ns,
                set(),
                default_self_struct=sp,
                is_raii_exit=(mname == '__exit__'),
            )
            self._fn_sigs[ir_name] = (ir_name, ftype, False)
            method_entries.append((ir_name, mfn, fdef, ns, ftype))

        # 5. Lower method bodies and function bodies.
        for ir_name, mfn, fdef, ns, ftype in method_entries:
            self._lower_function(
                ir_name=ir_name,
                fdef=fdef,
                ns=ns,
                ftype=ftype,
                meta=FnMeta(fn=mfn, export=False, inline=True),
                fn_spec={},
            )

        for meta, fdef, ns, ftype, fn_spec in fn_entries:
            ir_name = meta.symbol_name or meta.fn.__name__
            self._lower_function(
                ir_name=ir_name,
                fdef=fdef,
                ns=ns,
                ftype=ftype,
                meta=meta,
                fn_spec=fn_spec,
            )

        return IrModule(
            name=module_name,
            target=self._target,
            typedefs=self._typeconv.typedefs(),
            globals_=tuple(self._globals_list),
            functions=tuple(self._functions),
            extern_symbols=frozenset(self._extern_syms - self._defined_fns),
        )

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

    def _register_global(self, gv: GlobalVar, ns: ta.Mapping[str, ta.Any]) -> None:
        if gv.name in self._globals_map:
            return

        cty = self._bridge.to_ctype(gv.type_expr, ns)

        if gv.extern:
            self._extern_syms.add(gv.name)
            self._globals_map[gv.name] = (gv.name, cty, gv)
            return

        al = max(self._layout.align_of(cty), gv.align or 1)
        sz = self._layout.size_of(cty)
        items: tuple[DataItem, ...]

        if gv.init is None or gv.init == 0:
            items = (DataZero(sz),)
        elif is_float_type(strip_atomic(cty)):
            items = (DataFloat(sz, float(gv.init)),)
        else:
            items = (DataInt(sz, int(gv.init)),)

        self._globals_list.append(IrGlobal(
            name=gv.name,
            align=al,
            linkage=Linkage.EXTERNAL if gv.export else Linkage.INTERNAL,
            readonly=gv.const and not gv.thread_local,
            thread_local=gv.thread_local,
            items=items,
        ))
        self._globals_map[gv.name] = (gv.name, cty, gv)

    def _resolve_ann(self, ann: ast.expr | None, ns: ta.Mapping[str, ta.Any]) -> CType:
        if ann is None:
            return C_VOID

        if isinstance(ann, ast.Constant) and ann.value is None:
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

            raise LowerError(f'unknown llpy2 type name: {ann.id!r}')

        if isinstance(ann, ast.Subscript) and isinstance(ann.value, (ast.Name, ast.Attribute)):
            head = ann.value.id if isinstance(ann.value, ast.Name) else ann.value.attr

            if head in ('Ptr', 'ConstPtr', 'Ref'):
                inner = self._resolve_ann(ann.slice, ns)
                return PtrType(inner, is_const=(head == 'ConstPtr'))

            if head == 'Atomic':
                inner = self._resolve_ann(ann.slice, ns)
                return self._bridge.to_ctype(LlAtomicType(inner), ns)

            if head == 'Array' and isinstance(ann.slice, ast.Tuple) and len(ann.slice.elts) == 2:
                elem = self._resolve_ann(ann.slice.elts[0], ns)
                n_val = self._eval_const_expr(ann.slice.elts[1], ns)
                return ArrayType(elem, int(n_val))

        # Fall back to evaluating descriptor expressions like `Ptr[u64]` in `ns`.
        try:
            desc = eval(compile(ast.Expression(ann), '<ann>', 'eval'), {}, dict(ns))  # noqa: S307
            return self._bridge.to_ctype(desc, ns)
        except Exception as exc:
            raise LowerError(f'cannot resolve annotation {ast.dump(ann)}: {exc}') from exc

    def _eval_const_expr(self, node: ast.expr, ns: ta.Mapping[str, ta.Any]) -> int:
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return int(node.value)

        # Support `ta.Literal[N]` / `Literal[N]` in mypy-clean `Array[T, Literal[N]]` annotations!
        if isinstance(node, ast.Subscript):
            head = (
                node.value.id if isinstance(node.value, ast.Name)
                else (node.value.attr if isinstance(node.value, ast.Attribute) else None)
            )
            if head == 'Literal':
                return self._eval_const_expr(node.slice, ns)

        if isinstance(node, ast.Name):
            if node.id in self._const_locals:
                return int(self._const_locals[node.id])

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

    def _lower_function(
            self,
            *,
            ir_name: str,
            fdef: ast.FunctionDef,
            ns: dict[str, ta.Any],
            ftype: FuncType,
            meta: FnMeta,
            fn_spec: dict[str, int | float | bool],
    ) -> None:
        ret_ir = self._typeconv.to_ir_type(ftype.ret)
        ir_params: list[IrParam] = []
        for idx, p in enumerate(ftype.params):
            pname = f'p_{p.name}_{idx}' if p.name else f'p_{idx}'
            ir_params.append(IrParam(pname, self._typeconv.to_ir_type(p.ty)))

        linkage = Linkage.EXTERNAL if meta.export else Linkage.INTERNAL
        fb = FunctionIrBuilder(
            name=ir_name,
            ret_ty=ret_ir,
            params=ir_params,
            linkage=linkage,
            vararg=False,
            is_inline=meta.inline,
            is_constructor=meta.constructor,
            constructor_priority=meta.constructor_priority,
            is_destructor=meta.destructor,
            destructor_priority=meta.destructor_priority,
        )

        self._fb = fb
        self._cur_ns = ns
        self._cur_ret_ty = ftype.ret
        self._locals = {}
        self._const_locals = dict(fn_spec)
        self._break_stack = []
        self._continue_stack = []
        self._raii_scopes = [_RaiiScope()]

        try:
            for idx, p in enumerate(ftype.params):
                ir_p = ir_params[idx]
                slot = fb.alloca(self._layout.size_of(p.ty), self._layout.align_of(p.ty), prefix=f'a_{p.name}_')
                if isinstance(ir_p.ty, AggType):
                    fb.emit(Blit(dst=slot, src=Reg(ir_p.name, ir_p.ty), size=ir_p.ty.size))
                else:
                    sty = check.isinstance(ir_p.ty, ScalarType)
                    fb.emit(Store(addr=slot, value=Reg(ir_p.name, sty), store_ty=sty))
                if p.name:
                    self._locals[p.name] = _LocalVar(slot=slot, ty=p.ty)

            for stmt in fdef.body:
                if fb.is_terminated:
                    break
                self._lower_stmt(stmt)

            if not fb.is_terminated:
                self._emit_raii_down_to(0)

        finally:
            self._raii_scopes.clear()
            self._fb = None

        self._defined_fns.add(ir_name)
        self._functions.append(fb.finish(implicit_zero_return=(ir_name == 'main')))

    def _cur_fb(self) -> FunctionIrBuilder:
        return check.not_none(self._fb)

    ##
    # RAII `with` scope unwinding.

    def _emit_raii_entry(self, entry: _RaiiExit) -> None:
        fb = self._cur_fb()
        if fb.is_terminated:
            return
        ret_ir = self._typeconv.to_ir_type(entry.exit_fn_ty.ret)
        res = None if isinstance(entry.exit_fn_ty.ret, VoidType) else fb.fresh_reg(ret_ir, prefix='raii_')
        fb.emit(Call(
            res,
            SymAddr(entry.exit_fn_name, extern=False),
            (CallArg(entry.guard_slot, IR_PTR),),
            ret_ir,
        ))

    def _emit_raii_down_to(self, depth: int) -> None:
        for sc in reversed(self._raii_scopes[depth:]):
            for entry in reversed(sc.entries):
                self._emit_raii_entry(entry)

    def _has_active_raii(self, from_depth: int = 0) -> bool:
        return any(sc.entries for sc in self._raii_scopes[from_depth:])

    ##
    # Statements.

    def _lower_stmt(self, stmt: ast.stmt) -> None:
        fb = self._cur_fb()

        if isinstance(stmt, (ast.Pass, ast.Global)):
            return

        if isinstance(stmt, ast.Expr):
            # Ignore docstrings.
            if isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                return
            self._lower_expr(stmt.value)
            return

        if isinstance(stmt, ast.AnnAssign):
            self._lower_ann_assign(stmt)
            return

        if isinstance(stmt, ast.Assign):
            self._lower_assign(stmt)
            return

        if isinstance(stmt, ast.AugAssign):
            self._lower_aug_assign(stmt)
            return

        if isinstance(stmt, ast.Return):
            self._lower_return(stmt)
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
            if not self._break_stack:
                raise LowerError('break outside loop')
            lbl, depth = self._break_stack[-1]
            self._emit_raii_down_to(depth)
            fb.terminate(Jump(lbl))
            return

        if isinstance(stmt, ast.Continue):
            if not self._continue_stack:
                raise LowerError('continue outside loop')
            lbl, depth = self._continue_stack[-1]
            self._emit_raii_down_to(depth)
            fb.terminate(Jump(lbl))
            return
        raise LowerError(f'unsupported Python statement in llpy2: {type(stmt).__name__}')

    def _lower_ann_assign(self, stmt: ast.AnnAssign) -> None:
        if not isinstance(stmt.target, ast.Name):
            raise LowerError('annotated assignment target must be a variable name')

        vname = stmt.target.id
        ty = self._resolve_ann(stmt.annotation, self._cur_ns)
        fb = self._cur_fb()
        slot = fb.alloca(self._layout.size_of(ty), self._layout.align_of(ty), prefix=f'v_{vname}_')
        self._locals[vname] = _LocalVar(slot=slot, ty=ty)
        self._const_locals.pop(vname, None)
        if stmt.value is None:
            fb.emit(ZeroMem(slot, self._layout.size_of(ty)))
        else:
            val = self._lower_expr(stmt.value)
            self._store_to_lval(_LVal(slot, ty), val)

    def _lower_assign(self, stmt: ast.Assign) -> None:
        if len(stmt.targets) != 1:
            raise LowerError('chained assignment is not supported in llpy2')

        tgt = stmt.targets[0]
        val = self._lower_expr(stmt.value)
        if isinstance(tgt, ast.Name) and tgt.id not in self._locals and tgt.id not in self._globals_map:
            # Allow type-inferred local variable binding (`x = expr`).
            fb = self._cur_fb()
            ty = val.ty
            slot = fb.alloca(self._layout.size_of(ty), self._layout.align_of(ty), prefix=f'v_{tgt.id}_')
            self._locals[tgt.id] = _LocalVar(slot=slot, ty=ty)
            self._const_locals.pop(tgt.id, None)
            self._store_to_lval(_LVal(slot, ty), val)
            return
        lv = self._lower_lval(tgt)
        self._store_to_lval(lv, val)

    def _lower_aug_assign(self, stmt: ast.AugAssign) -> None:
        lv = self._lower_lval(stmt.target)
        cur = self._load_from_lval(lv)
        rhs = self._lower_expr(stmt.value)
        res = self._emit_binop(stmt.op, cur, rhs)
        self._store_to_lval(lv, res)

    def _lower_return(self, stmt: ast.Return) -> None:
        fb = self._cur_fb()

        if stmt.value is None or isinstance(self._cur_ret_ty, VoidType):
            if stmt.value is not None:
                self._lower_expr(stmt.value)
            self._emit_raii_down_to(0)
            fb.terminate(Return(None))
            return

        val = self._lower_expr(stmt.value)

        if isinstance(self._cur_ret_ty, RecordRefType):
            ret_val = val.val
            if self._has_active_raii():
                sz = self._layout.size_of(self._cur_ret_ty)
                al = self._layout.align_of(self._cur_ret_ty)
                tmp = fb.alloca(sz, al, prefix='ret_tmp_')
                fb.emit(Blit(dst=tmp, src=ret_val, size=sz))
                ret_val = tmp
            self._emit_raii_down_to(0)
            fb.terminate(Return(ret_val))
            return

        conv = self._convert(val, self._cur_ret_ty)
        self._emit_raii_down_to(0)
        fb.terminate(Return(conv.val))

    def _lower_if(self, stmt: ast.If) -> None:
        fb = self._cur_fb()
        cond_val = self._lower_expr(stmt.test)

        # Compile-time dead-arm pruning when condition folds to a constant (e.g. via `spec=`)!
        if cond_val.cval is not None:
            branch_body = stmt.body if bool(cond_val.cval) else stmt.orelse
            for s in branch_body:
                if fb.is_terminated:
                    break
                self._lower_stmt(s)
            return

        cond = self._to_cond_i32(cond_val)
        then_lbl = fb.fresh_label('if_t_')
        end_lbl = fb.fresh_label('if_e_')

        if stmt.orelse:
            else_lbl = fb.fresh_label('if_f_')
            fb.terminate(Branch(cond, then_lbl, else_lbl))

            fb.switch_to(then_lbl)
            for s in stmt.body:
                if fb.is_terminated:
                    break
                self._lower_stmt(s)
            if not fb.is_terminated:
                fb.terminate(Jump(end_lbl))

            fb.switch_to(else_lbl)
            for s in stmt.orelse:
                if fb.is_terminated:
                    break
                self._lower_stmt(s)
            if not fb.is_terminated:
                fb.terminate(Jump(end_lbl))

        else:
            fb.terminate(Branch(cond, then_lbl, end_lbl))

            fb.switch_to(then_lbl)
            for s in stmt.body:
                if fb.is_terminated:
                    break
                self._lower_stmt(s)
            if not fb.is_terminated:
                fb.terminate(Jump(end_lbl))

        fb.switch_to(end_lbl)

    def _lower_while(self, stmt: ast.While) -> None:
        fb = self._cur_fb()
        cond_lbl = fb.fresh_label('wh_c_')
        body_lbl = fb.fresh_label('wh_b_')
        end_lbl = fb.fresh_label('wh_e_')
        fb.terminate(Jump(cond_lbl))
        fb.switch_to(cond_lbl)
        cond = self._to_cond_i32(self._lower_expr(stmt.test))
        fb.terminate(Branch(cond, body_lbl, end_lbl))
        depth = len(self._raii_scopes)
        self._break_stack.append((end_lbl, depth))
        self._continue_stack.append((cond_lbl, depth))
        try:
            fb.switch_to(body_lbl)
            for s in stmt.body:
                if fb.is_terminated:
                    break
                self._lower_stmt(s)
            if not fb.is_terminated:
                fb.terminate(Jump(cond_lbl))
        finally:
            self._break_stack.pop()
            self._continue_stack.pop()
        fb.switch_to(end_lbl)

    def _lower_for(self, stmt: ast.For) -> None:
        if not (
            isinstance(stmt.target, ast.Name) and
            isinstance(stmt.iter, ast.Call) and
            isinstance(stmt.iter.func, ast.Name) and
            stmt.iter.func.id == 'range'
        ):
            raise LowerError('llpy2 `for` currently supports `for i in range(...)`')

        rargs = stmt.iter.args
        if len(rargs) == 1:
            start_v = _Val(IntConst(0, IR_I64), C_LONG, 0)
            stop_v = self._convert(self._lower_expr(rargs[0]), C_LONG)
            step_v = _Val(IntConst(1, IR_I64), C_LONG, 1)
        elif len(rargs) == 2:
            start_v = self._convert(self._lower_expr(rargs[0]), C_LONG)
            stop_v = self._convert(self._lower_expr(rargs[1]), C_LONG)
            step_v = _Val(IntConst(1, IR_I64), C_LONG, 1)
        elif len(rargs) == 3:
            start_v = self._convert(self._lower_expr(rargs[0]), C_LONG)
            stop_v = self._convert(self._lower_expr(rargs[1]), C_LONG)
            step_v = self._convert(self._lower_expr(rargs[2]), C_LONG)
        else:
            raise LowerError('range() expects 1 to 3 arguments')

        fb = self._cur_fb()
        iname = stmt.target.id
        if iname in self._locals:
            islot = self._locals[iname].slot
            ity = self._locals[iname].ty
        else:
            ity = C_LONG
            islot = fb.alloca(8, 8, prefix=f'v_{iname}_')
            self._locals[iname] = _LocalVar(slot=islot, ty=ity)
        self._store_to_lval(_LVal(islot, ity), start_v)

        cond_lbl = fb.fresh_label('for_c_')
        body_lbl = fb.fresh_label('for_b_')
        step_lbl = fb.fresh_label('for_s_')
        end_lbl = fb.fresh_label('for_e_')

        fb.terminate(Jump(cond_lbl))
        fb.switch_to(cond_lbl)
        cur_i = self._convert(self._load_from_lval(_LVal(islot, ity)), C_LONG)
        pred = CmpPred.GT if (isinstance(step_v.cval, int) and step_v.cval < 0) else CmpPred.LT
        cmp_r = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(cmp_r, pred, cur_i.val, stop_v.val))
        fb.terminate(Branch(cmp_r, body_lbl, end_lbl))

        depth = len(self._raii_scopes)
        self._break_stack.append((end_lbl, depth))
        self._continue_stack.append((step_lbl, depth))
        try:
            fb.switch_to(body_lbl)
            for s in stmt.body:
                if fb.is_terminated:
                    break
                self._lower_stmt(s)
            if not fb.is_terminated:
                fb.terminate(Jump(step_lbl))
        finally:
            self._break_stack.pop()
            self._continue_stack.pop()

        fb.switch_to(step_lbl)
        cur_i2 = self._convert(self._load_from_lval(_LVal(islot, ity)), C_LONG)
        nxt = fb.fresh_reg(IR_I64)
        fb.emit(BinOp(nxt, BinOpKind.ADD, cur_i2.val, step_v.val))
        self._store_to_lval(_LVal(islot, ity), _Val(nxt, C_LONG))
        fb.terminate(Jump(cond_lbl))
        fb.switch_to(end_lbl)

    def _lower_match(self, stmt: ast.Match) -> None:
        """Lower integer `match x: case 1 | 2: ... case _: ...` directly into `paal.tools.c.ir.Switch`."""

        fb = self._cur_fb()
        subj = self._convert(self._lower_expr(stmt.subject), C_LONG)
        end_lbl = fb.fresh_label('m_end_')
        default_lbl = end_lbl
        cases: list[tuple[int, str]] = []
        arm_labels: list[tuple[str, list[ast.stmt]]] = []

        for case in stmt.cases:
            lbl = fb.fresh_label('m_case_')
            pat = case.pattern
            if isinstance(pat, ast.MatchAs) and pat.pattern is None:
                default_lbl = lbl
            else:
                vals = self._extract_match_ints(pat)
                for v in vals:
                    cases.append((v, lbl))
            arm_labels.append((lbl, case.body))

        fb.terminate(Switch(subj.val, tuple(cases), default_lbl))
        for lbl, body in arm_labels:
            fb.switch_to(lbl)
            for s in body:
                if fb.is_terminated:
                    break
                self._lower_stmt(s)
            if not fb.is_terminated:
                fb.terminate(Jump(end_lbl))
        fb.switch_to(end_lbl)

    def _extract_match_ints(self, pat: ast.pattern) -> list[int]:
        if isinstance(pat, ast.MatchValue):
            return [self._eval_const_expr(pat.value, self._cur_ns)]
        if isinstance(pat, ast.MatchOr):
            out: list[int] = []
            for p in pat.patterns:
                out.extend(self._extract_match_ints(p))
            return out
        raise LowerError(f'unsupported match pattern in llpy2: {type(pat).__name__}')

    def _lower_with(self, stmt: ast.With) -> None:
        """
        Lower `with Guard(args...) [as g]:` directly to zero-overhead stack RAII!
        Constructs `Guard` on stack, calls `Guard.__enter__(&g)` if defined, and automatically emits
        `Guard.__exit__(&g)` on every exit (fallthrough, return, break, continue).
        """

        fb = self._cur_fb()
        self._raii_scopes.append(_RaiiScope())
        try:
            for item in stmt.items:
                guard_val = self._lower_expr(item.context_expr)
                if not isinstance(guard_val.ty, RecordRefType):
                    raise LowerError('`with` guard expression in llpy2 must evaluate to a @ll.struct value')
                gty = guard_val.ty
                gslot = fb.alloca(self._layout.size_of(gty), self._layout.align_of(gty), prefix='guard_')
                fb.emit(Blit(dst=gslot, src=guard_val.val, size=self._layout.size_of(gty)))

                spec = self._bridge.struct_specs.get(gty.tag or '')
                if spec is None:
                    raise LowerError(f'struct {gty.tag!r} has no @ll.struct metadata for `with`')

                # Call `__enter__(&g)` if defined on the guard struct.
                enter_sym = f'{spec.name}____enter__'
                if enter_sym in self._fn_sigs:
                    _, enter_fty, _ = self._fn_sigs[enter_sym]
                    er_ir = self._typeconv.to_ir_type(enter_fty.ret)
                    eres = None if isinstance(enter_fty.ret, VoidType) else fb.fresh_reg(er_ir, prefix='ent_')
                    fb.emit(Call(eres, SymAddr(enter_sym, extern=False), (CallArg(gslot, IR_PTR),), er_ir))

                if item.optional_vars is not None:
                    if not isinstance(item.optional_vars, ast.Name):
                        raise LowerError('`with ... as var` target must be a simple variable name')
                    vname = item.optional_vars.id
                    ptr_slot = fb.alloca(8, 8, prefix=f'v_{vname}_')
                    fb.emit(Store(ptr_slot, gslot, IR_PTR))
                    self._locals[vname] = _LocalVar(slot=ptr_slot, ty=PtrType(gty))

                exit_sym = f'{spec.name}____exit__'
                if exit_sym in self._fn_sigs:
                    _, exit_fty, _ = self._fn_sigs[exit_sym]
                    self._raii_scopes[-1].entries.append(_RaiiExit(
                        guard_slot=gslot,
                        guard_ty=gty,
                        exit_fn_name=exit_sym,
                        exit_fn_ty=exit_fty,
                    ))

            for s in stmt.body:
                if fb.is_terminated:
                    break
                self._lower_stmt(s)
            if not fb.is_terminated:
                self._emit_raii_down_to(len(self._raii_scopes) - 1)
        finally:
            self._raii_scopes.pop()

    ##
    # Expressions & lvalues.

    def _lower_lval(self, node: ast.expr) -> _LVal:
        fb = self._cur_fb()

        if isinstance(node, ast.Name):
            if node.id in self._locals:
                lv = self._locals[node.id]
                return _LVal(lv.slot, lv.ty)

            if node.id in self._globals_map:
                gname, gty, gv = self._globals_map[node.id]
                return _LVal(SymAddr(gname, extern=gv.extern, thread_local=gv.thread_local), gty)

            obj = self._cur_ns.get(node.id)

            if isinstance(obj, GlobalVar):
                self._register_global(obj, self._cur_ns)
                gname, gty, gv = self._globals_map[obj.name]
                return _LVal(SymAddr(gname, extern=gv.extern, thread_local=gv.thread_local), gty)

            raise LowerError(f'undeclared lvalue variable: {node.id!r}')

        if isinstance(node, ast.Attribute):
            if node.attr == 'deref':
                pv = self._lower_expr(node.value)
                pty = decay_type(pv.ty)
                if not isinstance(pty, PtrType):
                    raise LowerError('.deref requires a pointer')
                return _LVal(pv.val, pty.pointee)

            # Struct field access on either a value struct (`s.x`) or pointer/ref (`p.x`).
            base_val = self._lower_expr(node.value)
            bty = strip_atomic(base_val.ty)
            if isinstance(bty, PtrType) and isinstance(bty.pointee, RecordRefType):
                rref = bty.pointee
                base_addr = base_val.val
            elif isinstance(bty, RecordRefType):
                rref = bty
                base_addr = base_val.val
            else:
                raise LowerError(f'cannot access field {node.attr!r} on non-struct type {bty!r}')

            rl = self._layout.record_layout(rref.record_id)
            fl = rl.by_name.get(node.attr)
            if fl is None:
                raise LowerError(f'struct {rref.tag!r} has no field {node.attr!r}')
            if fl.offset == 0:
                return _LVal(base_addr, fl.ty)
            faddr = fb.fresh_reg(IR_PTR)
            fb.emit(PtrAdd(faddr, base_addr, IntConst(fl.offset, IR_I64)))
            return _LVal(faddr, fl.ty)

        if isinstance(node, ast.Subscript):
            base_val = self._lower_expr(node.value)
            idx_val = self._convert(self._lower_expr(node.slice), C_LONG)
            bty = decay_type(base_val.ty)
            if not isinstance(bty, PtrType):
                raise LowerError(f'cannot index non-pointer/array type {base_val.ty!r}')

            stride = self._layout.size_of(bty.pointee)
            off: IrValue = idx_val.val
            if stride != 1:
                scaled = fb.fresh_reg(IR_I64)
                fb.emit(BinOp(scaled, BinOpKind.MUL, idx_val.val, IntConst(stride, IR_I64)))
                off = scaled

            eaddr = fb.fresh_reg(IR_PTR)
            fb.emit(PtrAdd(eaddr, base_val.val, off))
            return _LVal(eaddr, bty.pointee)

        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'deref':
            pv = self._lower_expr(node.args[0])
            pty = decay_type(pv.ty)
            if not isinstance(pty, PtrType):
                raise LowerError('deref() requires a pointer')
            return _LVal(pv.val, pty.pointee)

        raise LowerError(f'expression is not assignable / addressable: {ast.dump(node)}')

    def _load_from_lval(self, lv: _LVal) -> _Val:
        fb = self._cur_fb()
        ty = lv.ty
        if isinstance(ty, (RecordRefType, ArrayType)):
            return _Val(lv.addr, ty)
        raw_ty = strip_atomic(ty)
        is_atom = raw_ty is not ty
        ir_ty = self._typeconv.to_ir_scalar(raw_ty)
        res = fb.fresh_reg(ir_ty)
        if is_atom:
            fb.emit(AtomicLoad(res, lv.addr, ir_ty, MemoryOrder.SEQ_CST))
        else:
            fb.emit(Load(res, lv.addr, ir_ty))
        return _Val(res, raw_ty)

    def _store_to_lval(self, lv: _LVal, val: _Val) -> None:
        fb = self._cur_fb()
        ty = lv.ty
        if isinstance(ty, RecordRefType):
            fb.emit(Blit(dst=lv.addr, src=val.val, size=self._layout.size_of(ty)))
            return
        raw_ty = strip_atomic(ty)
        is_atom = raw_ty is not ty
        conv = self._convert(val, raw_ty)
        ir_ty = self._typeconv.to_ir_scalar(raw_ty)
        if is_atom:
            fb.emit(AtomicStore(lv.addr, conv.val, ir_ty, MemoryOrder.SEQ_CST))
        else:
            fb.emit(Store(lv.addr, conv.val, ir_ty))

    def _lower_expr(self, node: ast.expr) -> _Val:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                v = 1 if node.value else 0
                return _Val(IntConst(v, self._typeconv.to_ir_scalar(C_BOOL)), C_BOOL, node.value)

            if isinstance(node.value, int):
                return _Val(IntConst(node.value, IR_I64), C_LONG, node.value)

            if isinstance(node.value, float):
                return _Val(FloatConst(node.value, IR_F64), C_DOUBLE, node.value)

            if node.value is None:
                return _Val(IntConst(0, IR_PTR), C_VOID_PTR, 0)

            if isinstance(node.value, str):
                return self._intern_cstr(node.value)

            raise LowerError(f'unsupported constant: {node.value!r}')

        if isinstance(node, ast.Name):
            if node.id in self._const_locals:
                cv = self._const_locals[node.id]

                if isinstance(cv, bool):
                    return _Val(IntConst(1 if cv else 0, self._typeconv.to_ir_scalar(C_BOOL)), C_BOOL, cv)

                if isinstance(cv, float):
                    return _Val(FloatConst(cv, IR_F64), C_DOUBLE, cv)

                return _Val(IntConst(int(cv), IR_I64), C_LONG, int(cv))

            if node.id in self._locals or node.id in self._globals_map:
                return self._load_from_lval(self._lower_lval(node))

            if node.id in self._c_consts:
                v = self._c_consts[node.id]
                return _Val(IntConst(v, IR_I64), C_LONG, v)

            obj = self._cur_ns.get(node.id)

            if isinstance(obj, GlobalVar):
                self._register_global(obj, self._cur_ns)
                return self._load_from_lval(self._lower_lval(node))

            if isinstance(obj, bool):
                return _Val(IntConst(1 if obj else 0, self._typeconv.to_ir_scalar(C_BOOL)), C_BOOL, obj)

            if isinstance(obj, int):
                return _Val(IntConst(obj, IR_I64), C_LONG, obj)

            if isinstance(obj, float):
                return _Val(FloatConst(obj, IR_F64), C_DOUBLE, obj)

            raise LowerError(f'undeclared identifier in llpy2: {node.id!r}')

        if isinstance(node, ast.Attribute):
            # Handle module-qualified constants/globals (e.g. `ll.NULL`, `mod.MY_CONST`).
            if isinstance(node.value, ast.Name) and node.value.id not in self._locals and node.value.id not in self._globals_map:  # noqa: E501
                mod_obj = self._cur_ns.get(node.value.id)
                if isinstance(mod_obj, types.ModuleType) and hasattr(mod_obj, node.attr):
                    attr_val = getattr(mod_obj, node.attr)
                    if isinstance(attr_val, GlobalVar):
                        self._register_global(attr_val, self._cur_ns)
                        gname, gty, gv = self._globals_map[attr_val.name]
                        return self._load_from_lval(_LVal(SymAddr(gname, extern=False, thread_local=gv.thread_local), gty))  # noqa: E501

                    if isinstance(attr_val, bool):
                        return _Val(IntConst(1 if attr_val else 0, self._typeconv.to_ir_scalar(C_BOOL)), C_BOOL, attr_val)  # noqa: E501

                    if isinstance(attr_val, int):
                        return _Val(IntConst(attr_val, IR_I64), C_LONG, attr_val)

                    if isinstance(attr_val, float):
                        return _Val(FloatConst(attr_val, IR_F64), C_DOUBLE, attr_val)

            return self._load_from_lval(self._lower_lval(node))

        if isinstance(node, ast.Subscript):
            return self._load_from_lval(self._lower_lval(node))

        if isinstance(node, ast.UnaryOp):
            return self._lower_unary(node)

        if isinstance(node, ast.BinOp):
            lhs = self._lower_expr(node.left)
            rhs = self._lower_expr(node.right)
            return self._emit_binop(node.op, lhs, rhs)

        if isinstance(node, ast.BoolOp):
            return self._lower_boolop(node)

        if isinstance(node, ast.Compare):
            return self._lower_compare(node)

        if isinstance(node, ast.IfExp):
            return self._lower_ifexp(node)

        if isinstance(node, ast.Call):
            return self._lower_call(node)

        raise LowerError(f'unsupported Python expression in llpy2: {type(node).__name__}')

    def _intern_cstr(self, text: str) -> _Val:
        raw = text.encode('utf-8') + b'\x00'
        sym = self._string_pool.get(raw)
        if sym is None:
            sym = f'.Lllstr_{len(self._string_pool)}'
            self._string_pool[raw] = sym
            self._globals_list.append(IrGlobal(
                name=sym,
                align=1,
                linkage=Linkage.INTERNAL,
                readonly=True,
                items=(DataBytes(raw),),
            ))
        return _Val(SymAddr(sym, extern=False), PtrType(C_SCHAR, is_const=True))

    def _lower_unary(self, node: ast.UnaryOp) -> _Val:
        v = self._lower_expr(node.operand)
        fb = self._cur_fb()

        if isinstance(node.op, ast.UAdd):
            return v

        if isinstance(node.op, ast.USub):
            if isinstance(v.cval, (int, float)) and not isinstance(v.cval, bool):
                neg_c = -v.cval
                ir_ty = self._typeconv.to_ir_scalar(v.ty)
                c = FloatConst(float(neg_c), ir_ty) if is_float_type(v.ty) else IntConst(int(neg_c), ir_ty)
                return _Val(c, v.ty, neg_c)

            ir_ty = self._typeconv.to_ir_scalar(v.ty)
            res = fb.fresh_reg(ir_ty)
            fb.emit(UnaryOp(res, UnaryOpKind.NEG, v.val))
            return _Val(res, v.ty)

        if isinstance(node.op, ast.Invert):
            ir_ty = self._typeconv.to_ir_scalar(v.ty)
            res = fb.fresh_reg(ir_ty)
            fb.emit(UnaryOp(res, UnaryOpKind.BITNOT, v.val))
            return _Val(res, v.ty)

        if isinstance(node.op, ast.Not):
            if v.cval is not None:
                b = not bool(v.cval)
                return _Val(IntConst(1 if b else 0, IR_I32), C_BOOL, b)
            c32 = self._to_cond_i32(v)
            res = fb.fresh_reg(IR_I32)
            fb.emit(CmpOp(res, CmpPred.EQ, c32, IntConst(0, IR_I32)))
            return _Val(res, C_BOOL)

        raise LowerError(f'unsupported unary op: {type(node.op).__name__}')

    def _emit_binop(self, op: ast.operator, lhs: _Val, rhs: _Val) -> _Val:
        fb = self._cur_fb()
        lty = decay_type(lhs.ty)
        rty = decay_type(rhs.ty)

        # Pointer arithmetic (`p + n`, `p - n`, `p1 - p2`).
        if isinstance(lty, PtrType) and isinstance(op, (ast.Add, ast.Sub)) and is_integer_type(rty):
            idx = self._convert(rhs, C_LONG).val

            stride = self._layout.size_of(lty.pointee) if not isinstance(lty.pointee, VoidType) else 1
            if stride != 1:
                sc = fb.fresh_reg(IR_I64)
                fb.emit(BinOp(sc, BinOpKind.MUL, idx, IntConst(stride, IR_I64)))
                idx = sc

            if isinstance(op, ast.Sub):
                neg = fb.fresh_reg(IR_I64)
                fb.emit(UnaryOp(neg, UnaryOpKind.NEG, idx))
                idx = neg

            res = fb.fresh_reg(IR_PTR)
            fb.emit(PtrAdd(res, lhs.val, idx))
            return _Val(res, lty)

        common_ty = self._common_arith_type(lty, rty)
        lc = self._convert(lhs, common_ty)
        rc = self._convert(rhs, common_ty)
        if lc.cval is not None and rc.cval is not None and is_integer_type(common_ty):
            folded = _fold_int_binop(op, int(lc.cval), int(rc.cval))
            if folded is not None:
                ir_ty = self._typeconv.to_ir_scalar(common_ty)
                return _Val(IntConst(folded, ir_ty), common_ty, folded)
        ir_ty = self._typeconv.to_ir_scalar(common_ty)
        res = fb.fresh_reg(ir_ty)
        fb.emit(BinOp(res, _binop_kind(op, common_ty), lc.val, rc.val))
        return _Val(res, common_ty)

    def _lower_boolop(self, node: ast.BoolOp) -> _Val:
        fb = self._cur_fb()
        is_and = isinstance(node.op, ast.And)
        slot = fb.alloca(4, 4, prefix='bo_')
        end_lbl = fb.fresh_label('bo_end_')
        for idx, expr in enumerate(node.values):
            c = self._to_cond_i32(self._lower_expr(expr))
            fb.emit(Store(slot, c, IR_I32))
            if idx + 1 < len(node.values):
                nxt_lbl = fb.fresh_label('bo_nxt_')
                if is_and:
                    fb.terminate(Branch(c, nxt_lbl, end_lbl))
                else:
                    fb.terminate(Branch(c, end_lbl, nxt_lbl))
                fb.switch_to(nxt_lbl)
        fb.terminate(Jump(end_lbl))
        fb.switch_to(end_lbl)
        res = fb.fresh_reg(IR_I32)
        fb.emit(Load(res, slot, IR_I32))
        return _Val(res, C_BOOL)

    def _lower_compare(self, node: ast.Compare) -> _Val:
        fb = self._cur_fb()
        left = self._lower_expr(node.left)
        acc: _Val | None = None
        for op, comp in zip(node.ops, node.comparators):
            right = self._lower_expr(comp)
            lty = decay_type(left.ty)
            rty = decay_type(right.ty)
            if isinstance(lty, PtrType) or isinstance(rty, PtrType):
                cty: CType = lty if isinstance(lty, PtrType) else rty
            else:
                cty = self._common_arith_type(lty, rty)
            lc = self._convert(left, cty)
            rc = self._convert(right, cty)
            if lc.cval is not None and rc.cval is not None:
                bres = _fold_cmp(op, lc.cval, rc.cval)
                cur = _Val(IntConst(1 if bres else 0, IR_I32), C_BOOL, bres)
            else:
                r = fb.fresh_reg(IR_I32)
                fb.emit(CmpOp(r, _cmp_pred(op), lc.val, rc.val))
                cur = _Val(r, C_BOOL)
            if acc is None:
                acc = cur
            else:
                r2 = fb.fresh_reg(IR_I32)
                fb.emit(BinOp(r2, BinOpKind.AND, acc.val, cur.val))
                acc = _Val(r2, C_BOOL)
            left = right
        return check.not_none(acc)

    def _lower_ifexp(self, node: ast.IfExp) -> _Val:
        cond_v = self._lower_expr(node.test)
        if cond_v.cval is not None:
            return self._lower_expr(node.body if bool(cond_v.cval) else node.orelse)
        fb = self._cur_fb()
        cond = self._to_cond_i32(cond_v)
        t_lbl = fb.fresh_label('ix_t_')
        f_lbl = fb.fresh_label('ix_f_')
        e_lbl = fb.fresh_label('ix_e_')
        fb.terminate(Branch(cond, t_lbl, f_lbl))
        fb.switch_to(t_lbl)
        tv = self._lower_expr(node.body)
        res_ty = tv.ty
        slot = fb.alloca(self._layout.size_of(res_ty), self._layout.align_of(res_ty), prefix='ix_')
        self._store_to_lval(_LVal(slot, res_ty), tv)
        fb.terminate(Jump(e_lbl))
        fb.switch_to(f_lbl)
        fv = self._lower_expr(node.orelse)
        self._store_to_lval(_LVal(slot, res_ty), fv)
        fb.terminate(Jump(e_lbl))
        fb.switch_to(e_lbl)
        return self._load_from_lval(_LVal(slot, res_ty))

    def _lower_call(self, node: ast.Call) -> _Val:
        # 1. Module-qualified calls (`ll.sizeof(...)`, `ll.atomic_fetch_add(...)`, `ll.i64(...)`) or struct methods.
        if isinstance(node.func, ast.Attribute):
            if (
                isinstance(node.func.value, ast.Name) and
                node.func.value.id not in self._locals and
                node.func.value.id not in self._globals_map and
                isinstance(self._cur_ns.get(node.func.value.id), types.ModuleType)
            ):
                return self._lower_named_call(node.func.attr, node.args, node.keywords, mod=self._cur_ns[node.func.value.id])  # noqa: E501

            obj_val = self._lower_expr(node.func.value)

            oty = strip_atomic(obj_val.ty)
            if isinstance(oty, PtrType) and isinstance(oty.pointee, RecordRefType):
                rref = oty.pointee
                self_ptr = obj_val.val
            elif isinstance(oty, RecordRefType):
                rref = oty
                self_ptr = obj_val.val
            else:
                raise LowerError(f'cannot call method {node.func.attr!r} on {oty!r}')

            m_sym = f'{rref.tag}__{node.func.attr}'
            if m_sym not in self._fn_sigs:
                raise LowerError(f'struct {rref.tag!r} has no method {node.func.attr!r}')

            ir_name, ftype, is_ext = self._fn_sigs[m_sym]
            arg_vals = [_Val(self_ptr, PtrType(rref)), *(self._lower_expr(a) for a in node.args)]
            return self._emit_direct_call(ir_name, ftype, is_ext, arg_vals)

        # 2. Subscripted cast like `Ptr[u64](addr)` or `ll.Ptr[u64](addr)`.
        if isinstance(node.func, ast.Subscript):
            dst_ty = self._resolve_ann(node.func, self._cur_ns)
            return self._convert(self._lower_expr(node.args[0]), dst_ty)

        if not isinstance(node.func, ast.Name):
            raise LowerError(f'unsupported call target in llpy2: {ast.dump(node.func)}')

        return self._lower_named_call(node.func.id, node.args, node.keywords, callee_node=node.func)

    def _lower_named_call(
            self,
            name: str,
            args: list[ast.expr],
            keywords: list[ast.keyword],
            *,
            mod: types.ModuleType | None = None,
            callee_node: ast.expr | None = None,
    ) -> _Val:
        # 3. Built-in scalar type casts (`i64(x)`, `u32(x)`, `f64(x)`, ...).
        if name in SCALAR_TYPES:
            return self._convert(self._lower_expr(args[0]), SCALAR_TYPES[name].ctype)

        # 4. Intrinsics.
        intr = self._try_lower_intrinsic(name, args)
        if intr is not None:
            return intr

        # 5. `@ll.struct` constructor call (`MyStruct(a=1, b=2)` or `MyStruct(1, 2)`).
        obj = getattr(mod, name, None) if mod is not None else self._cur_ns.get(name)
        if (sp := get_struct_spec(obj)) is not None:
            return self._lower_struct_ctor(sp, args, keywords)

        # 6. Direct call to compiled `@ll.fn`, explicit `ExternFn`, or C-imported function!
        if name in self._fn_sigs:
            ir_name, ftype, is_ext = self._fn_sigs[name]
            return self._emit_direct_call(ir_name, ftype, is_ext, [self._lower_expr(a) for a in args])

        if isinstance(obj, ExternFn):
            ptys = tuple(FuncParamType(None, self._bridge.to_ctype(p, self._cur_ns)) for p in obj.params)
            rty = self._bridge.to_ctype(obj.ret, self._cur_ns)
            ftype = FuncType(ret=rty, params=ptys, vararg=obj.vararg)
            self._fn_sigs[obj.name] = (obj.name, ftype, True)
            return self._emit_direct_call(obj.name, ftype, True, [self._lower_expr(a) for a in args])

        if name in self._c_funcs:
            ftype = self._c_funcs[name]
            return self._emit_direct_call(name, ftype, True, [self._lower_expr(a) for a in args])

        # 7. Indirect call through a local/global `FnPtr`.
        if callee_node is not None and (name in self._locals or name in self._globals_map):
            fn_val = self._load_from_lval(self._lower_lval(callee_node))
            if isinstance(fn_val.ty, PtrType) and isinstance(fn_val.ty.pointee, FuncType):
                return self._emit_indirect_call(fn_val.val, fn_val.ty.pointee, [self._lower_expr(a) for a in args])

        raise LowerError(f'unknown call target in llpy2: {name!r}')

    def _lower_struct_ctor(
            self,
            sp: StructSpec,
            args: list[ast.expr],
            keywords: list[ast.keyword],
    ) -> _Val:
        fb = self._cur_fb()
        rref = self._bridge.resolve_struct(sp, self._cur_ns)
        rl = self._layout.record_layout(rref.record_id)
        slot = fb.alloca(rl.size, rl.align, prefix=f'st_{sp.name}_')
        fb.emit(ZeroMem(slot, rl.size))

        for idx, arg in enumerate(args):
            if idx >= len(sp.fields):
                raise LowerError(f'too many positional args to {sp.name}()')
            fl = rl.by_name[sp.fields[idx].name]
            faddr: IrValue = slot if fl.offset == 0 else self._ptr_add_const(slot, fl.offset)
            self._store_to_lval(_LVal(faddr, fl.ty), self._lower_expr(arg))

        for kw in keywords:
            if kw.arg is None or kw.arg not in rl.by_name:
                raise LowerError(f'unknown field {kw.arg!r} in {sp.name}()')
            fl = rl.by_name[kw.arg]
            faddr = slot if fl.offset == 0 else self._ptr_add_const(slot, fl.offset)
            self._store_to_lval(_LVal(faddr, fl.ty), self._lower_expr(kw.value))

        return _Val(slot, rref)

    def _try_lower_intrinsic(self, name: str, args: list[ast.expr]) -> _Val | None:
        fb = self._cur_fb()

        if name == 'addr_of':
            lv = self._lower_lval(args[0])
            return _Val(lv.addr, PtrType(lv.ty))

        if name == 'deref':
            pv = self._lower_expr(args[0])
            pty = decay_type(pv.ty)
            if not isinstance(pty, PtrType):
                raise LowerError('deref() requires a pointer')
            return self._load_from_lval(_LVal(pv.val, pty.pointee))

        if name == 'cast':
            dst_ty = self._resolve_ann(args[0], self._cur_ns)
            return self._convert(self._lower_expr(args[1]), dst_ty)

        if name == 'sizeof':
            cty = self._resolve_ann(args[0], self._cur_ns)
            sz = self._layout.size_of(cty)
            return _Val(IntConst(sz, IR_I64), C_ULONG, sz)

        if name == 'alignof':
            cty = self._resolve_ann(args[0], self._cur_ns)
            al = self._layout.align_of(cty)
            return _Val(IntConst(al, IR_I64), C_ULONG, al)

        if name == 'offsetof':
            cty = self._resolve_ann(args[0], self._cur_ns)
            if not isinstance(cty, RecordRefType):
                raise LowerError('offsetof first arg must be a struct/union type')
            if not (isinstance(args[1], ast.Constant) and isinstance(args[1].value, str)):
                raise LowerError('offsetof second arg must be a field name string literal')

            fl = self._layout.record_layout(cty.record_id).by_name.get(args[1].value)
            if fl is None:
                raise LowerError(f'struct {cty.tag!r} has no field {args[1].value!r}')

            return _Val(IntConst(fl.offset, IR_I64), C_ULONG, fl.offset)

        if name == 'cstr':
            if not (isinstance(args[0], ast.Constant) and isinstance(args[0].value, str)):
                raise LowerError('cstr() expects a string literal')
            return self._intern_cstr(args[0].value)

        if name == 'stack_alloc':
            sz = self._eval_const_expr(args[0], self._cur_ns)
            al = self._eval_const_expr(args[1], self._cur_ns) if len(args) > 1 else 16
            return _Val(fb.alloca(sz, al, prefix='sa_'), C_VOID_PTR)

        if name == 'zero_init':
            zty = self._resolve_ann(args[0], self._cur_ns)
            sz = self._layout.size_of(zty)
            al = self._layout.align_of(zty)
            slot = fb.alloca(sz, al, prefix='z_')
            fb.emit(ZeroMem(slot, sz))
            if isinstance(zty, (RecordRefType, ArrayType)):
                return _Val(slot, zty)
            return self._load_from_lval(_LVal(slot, zty))

        if name in ('likely', 'unlikely'):
            v = self._lower_expr(args[0])
            return _Val(self._to_cond_i32(v), C_BOOL, bool(v.cval) if v.cval is not None else None)

        if name == 'atomic_fence':
            order = self._eval_mem_order(args[0]) if args else MemoryOrder.SEQ_CST
            fb.emit(AtomicFence(order))
            return _Val(IntConst(0, IR_I32), C_VOID)

        if name == 'atomic_load':
            pv = self._lower_expr(args[0])
            pty = decay_type(pv.ty)
            if not isinstance(pty, PtrType):
                raise LowerError('atomic_load requires a pointer')
            vty = strip_atomic(pty.pointee)
            vir = self._typeconv.to_ir_scalar(vty)
            order = self._eval_mem_order(args[1]) if len(args) > 1 else MemoryOrder.SEQ_CST
            res = fb.fresh_reg(vir)
            fb.emit(AtomicLoad(res, pv.val, vir, order))
            return _Val(res, vty)

        if name == 'atomic_store':
            pv = self._lower_expr(args[0])
            pty = decay_type(pv.ty)
            if not isinstance(pty, PtrType):
                raise LowerError('atomic_store requires a pointer')
            vty = strip_atomic(pty.pointee)
            vv = self._convert(self._lower_expr(args[1]), vty)
            vir = self._typeconv.to_ir_scalar(vty)
            order = self._eval_mem_order(args[2]) if len(args) > 2 else MemoryOrder.SEQ_CST
            fb.emit(AtomicStore(pv.val, vv.val, vir, order))
            return _Val(IntConst(0, IR_I32), C_VOID)

        if name in ('atomic_fetch_add', 'atomic_fetch_sub', 'atomic_exchange'):
            kind = {
                'atomic_fetch_add': AtomicRmwKind.ADD,
                'atomic_fetch_sub': AtomicRmwKind.SUB,
                'atomic_exchange': AtomicRmwKind.XCHG,
            }[name]
            pv = self._lower_expr(args[0])
            pty = decay_type(pv.ty)
            if not isinstance(pty, PtrType):
                raise LowerError(f'{name} requires a pointer')
            vty = strip_atomic(pty.pointee)
            vv = self._convert(self._lower_expr(args[1]), vty)
            vir = self._typeconv.to_ir_scalar(vty)
            order = self._eval_mem_order(args[2]) if len(args) > 2 else MemoryOrder.SEQ_CST
            res = fb.fresh_reg(vir)
            fb.emit(AtomicRmw(res, kind, pv.val, vv.val, vir, order))
            return _Val(res, vty)

        if name == 'atomic_cas':
            pv = self._lower_expr(args[0])
            expv = self._lower_expr(args[1])
            pty = decay_type(pv.ty)
            if not isinstance(pty, PtrType):
                raise LowerError('atomic_cas requires a pointer')
            vty = strip_atomic(pty.pointee)
            desv = self._convert(self._lower_expr(args[2]), vty)
            vir = self._typeconv.to_ir_scalar(vty)
            succ = self._eval_mem_order(args[3]) if len(args) > 3 else MemoryOrder.SEQ_CST
            fail = self._eval_mem_order(args[4]) if len(args) > 4 else MemoryOrder.SEQ_CST
            res = fb.fresh_reg(IR_I32)
            fb.emit(AtomicCas(res, pv.val, expv.val, desv.val, vir, False, succ, fail))
            return _Val(res, C_BOOL)

        return None

    def _eval_mem_order(self, node: ast.expr) -> MemoryOrder:
        if isinstance(node, ast.Name) and node.id in self._cur_ns:
            obj = self._cur_ns[node.id]
            if isinstance(obj, MemoryOrder):
                return obj

        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            mod_obj = self._cur_ns.get(node.value.id)
            if isinstance(mod_obj, types.ModuleType):
                attr = getattr(mod_obj, node.attr, None)
                if isinstance(attr, MemoryOrder):
                    return attr

        return MemoryOrder.SEQ_CST

    def _emit_direct_call(
            self,
            ir_name: str,
            ftype: FuncType,
            is_extern: bool,
            arg_vals: list[_Val],
    ) -> _Val:
        if is_extern:
            self._extern_syms.add(ir_name)
        return self._emit_indirect_call(SymAddr(ir_name, extern=is_extern), ftype, arg_vals)

    def _emit_indirect_call(self, callee: IrValue, ftype: FuncType, arg_vals: list[_Val]) -> _Val:
        fb = self._cur_fb()
        cargs: list[CallArg] = []
        for idx, av in enumerate(arg_vals):
            if idx < len(ftype.params):
                pty = ftype.params[idx].ty
                cv = self._convert(av, pty)
                cargs.append(CallArg(cv.val, self._typeconv.to_ir_type(pty)))
            else:
                dty = decay_type(av.ty)
                cargs.append(CallArg(av.val, self._typeconv.to_ir_type(dty)))
        ret_ir = self._typeconv.to_ir_type(ftype.ret)
        res = None if isinstance(ftype.ret, VoidType) else fb.fresh_reg(ret_ir, prefix='call_')
        vararg_start = len(ftype.params) if ftype.vararg else None
        fb.emit(Call(res, callee, tuple(cargs), ret_ir, vararg_start=vararg_start))
        return _Val(res if res is not None else IntConst(0, IR_I32), ftype.ret)

    ##
    # Type conversions & helpers.

    def _ptr_add_const(self, base: IrValue, offset: int) -> IrValue:
        fb = self._cur_fb()
        r = fb.fresh_reg(IR_PTR)
        fb.emit(PtrAdd(r, base, IntConst(offset, IR_I64)))
        return r

    def _common_arith_type(self, a: CType, b: CType) -> CType:
        a = strip_atomic(a)
        b = strip_atomic(b)
        if is_float_type(a) or is_float_type(b):
            return C_DOUBLE if (a == C_DOUBLE or b == C_DOUBLE) else C_FLOAT
        if a == b:
            return a
        sa = self._layout.size_of(a)
        sb = self._layout.size_of(b)
        if sa != sb:
            return a if sa > sb else b
        ia = as_int_type(a)
        if ia is not None and not ia.signed:
            return a
        return b

    def _to_cond_i32(self, v: _Val) -> IrValue:
        fb = self._cur_fb()
        ty = decay_type(v.ty)
        ir_ty = self._typeconv.to_ir_scalar(ty)
        zero: IrValue = FloatConst(0.0, ir_ty) if ir_ty.is_float else IntConst(0, ir_ty)
        res = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(res, CmpPred.NE, v.val, zero))
        return res

    def _convert(self, tv: _Val, dst_ty: CType) -> _Val:
        src_ty = strip_atomic(decay_type(tv.ty))
        clean_dst = strip_atomic(dst_ty)
        if isinstance(clean_dst, RecordRefType):
            return _Val(tv.val, clean_dst)
        dst_ir = self._typeconv.to_ir_scalar(clean_dst)
        cur_ir = tv.val.ty if isinstance(tv.val, (Reg, IntConst, FloatConst)) else IR_PTR
        if src_ty == clean_dst and cur_ir == dst_ir:
            return _Val(tv.val, clean_dst, tv.cval)

        if tv.cval is not None:
            if isinstance(clean_dst, FloatType):
                fv = float(tv.cval)
                return _Val(FloatConst(fv, dst_ir), clean_dst, fv)
            if is_integer_type(clean_dst) or isinstance(clean_dst, PtrType):
                iv = 1 if (as_int_type(clean_dst) is not None and check.not_none(as_int_type(clean_dst)).is_bool and bool(tv.cval)) else int(tv.cval)  # noqa: E501
                return _Val(IntConst(iv, dst_ir), clean_dst, iv)

        src_ir = self._typeconv.to_ir_scalar(src_ty)
        dst_int = as_int_type(clean_dst)
        fb = self._cur_fb()
        if dst_int is not None and dst_int.is_bool:
            res = fb.fresh_reg(dst_ir)
            fb.emit(Cast(res, tv.val, dst_ir, to_bool=True))
            return _Val(res, clean_dst)
        if src_ir == dst_ir:
            return _Val(tv.val, clean_dst)
        res = fb.fresh_reg(dst_ir)
        fb.emit(Cast(res, tv.val, dst_ir, to_bool=False))
        return _Val(res, clean_dst)


def _fold_int_binop(op: ast.operator, a: int, b: int) -> int | None:
    if isinstance(op, ast.Add):
        return a + b

    if isinstance(op, ast.Sub):
        return a - b

    if isinstance(op, ast.Mult):
        return a * b

    if isinstance(op, ast.BitAnd):
        return a & b

    if isinstance(op, ast.BitOr):
        return a | b

    if isinstance(op, ast.BitXor):
        return a ^ b

    if isinstance(op, ast.LShift) and 0 <= b < 64:
        return a << b

    if isinstance(op, ast.RShift) and 0 <= b < 64:
        return a >> b

    return None


def _fold_cmp(op: ast.cmpop, a: float | bool, b: float | bool) -> bool:
    if isinstance(op, ast.Eq):
        return a == b

    if isinstance(op, ast.NotEq):
        return a != b

    if isinstance(op, ast.Lt):
        return a < b

    if isinstance(op, ast.LtE):
        return a <= b

    if isinstance(op, ast.Gt):
        return a > b

    if isinstance(op, ast.GtE):
        return a >= b

    raise LowerError(f'unsupported compare op: {type(op).__name__}')
