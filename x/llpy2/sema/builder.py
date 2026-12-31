"""
Unified typed-Python AST -> Typed Semantic IR (`SModule` / `SFn`) frontend for `x.llpy2`.

Replaces the three duplicated raw-AST walkers (`lowering.py`, `mir_fast.py`, `sim.py`) with ONE single-source-of-truth
type checker, generic monomorphizer, constant folder, and RAII scope resolver.
"""
import ast
import inspect
import types as pytypes
import typing as ta

from paal.tools.c.ir import MemoryOrder
from paal.tools.c.targets import TargetSpec
from paal.tools.c.targets import host_target
from paal.tools.c.types import LayoutCalculator
from paal.tools.c.types import RecordRefType
from paal.tools.c.types import RecordRegistry
from paal.utils import check
from paal.utils import dataclasses as dc

from ..cimport import CHeaderModule
from ..decls import ExternFn
from ..decls import FnMeta
from ..decls import GlobalVar
from ..decls import get_borrows_from
from ..decls import get_fn_meta
from ..decls import is_consume_method
from ..enums import EnumSpec
from ..enums import get_enum_spec
from ..errors import SemaError
from ..types import SCALAR_TYPES
from ..types import LlGenericAlias
from ..types import StructSpec
from ..types import get_struct_spec
from .enums import EnumInstantiator
from .enums import EnumMatchValidator
from .enums import InstantiatedEnum
from .generics import TypeArgParamInfo
from .generics import extract_fn_type_params
from .generics import find_type_value_params
from .generics import get_cached_ast
from .generics import span_of
from .generics import unify_stype
from .nodes import SAddrOf
from .nodes import SAssign
from .nodes import SAtomicKind
from .nodes import SAtomicOp
from .nodes import SAugAssign
from .nodes import SBinOp
from .nodes import SBinOpKind
from .nodes import SBoolOp
from .nodes import SBreak
from .nodes import SCall
from .nodes import SCast
from .nodes import SCmpOp
from .nodes import SCompare
from .nodes import SConst
from .nodes import SContinue
from .nodes import SCStr
from .nodes import SDeref
from .nodes import SDrop
from .nodes import SEnumMatch
from .nodes import SEnumMatchArm
from .nodes import SExpr
from .nodes import SExprStmt
from .nodes import SField
from .nodes import SFieldInit
from .nodes import SFn
from .nodes import SForRange
from .nodes import SGlobal
from .nodes import SGlobalRef
from .nodes import SIf
from .nodes import SIfExp
from .nodes import SIndex
from .nodes import SIndirectCall
from .nodes import SIntrinsicCall
from .nodes import SMatch
from .nodes import SMatchCase
from .nodes import SModule
from .nodes import SMove
from .nodes import SourceSpan
from .nodes import SParam
from .nodes import SReturn
from .nodes import SStackAlloc
from .nodes import SStmt
from .nodes import SStruct
from .nodes import SStructField
from .nodes import SStructInit
from .nodes import SUnary
from .nodes import SUnaryOp
from .nodes import SVar
from .nodes import SVarDecl
from .nodes import SWhile
from .nodes import SWith
from .nodes import SWithItem
from .nodes import SZeroInit
from .types import S_BOOL
from .types import S_CSTR
from .types import S_F64
from .types import S_I64
from .types import S_U32
from .types import S_U64
from .types import S_VOID
from .types import S_VOID_PTR
from .types import ArraySType
from .types import AtomicSType
from .types import FnPtrSType
from .types import InstantiatedStruct
from .types import PtrSType
from .types import RefSType
from .types import ScalarSType
from .types import SemaTypeSystem
from .types import SFuncSig
from .types import StructSType
from .types import SType
from .types import TypeParamSType
from .types import VoidSType
from .types import decay_st
from .types import is_borrow_carrying_st
from .types import is_int_st
from .types import is_region_st
from .types import mangle_generic
from .types import pointee_st
from .types import scalar_name_to_stype
from .types import strip_atomic_st


##
# Pluggable intrinsic metadata & pending monomorphization work items.


@dc.dataclass(frozen=True, slots=True)
class SIntrinsicSpec:
    """Declares a backend-handled custom intrinsic (e.g. CPython MIR macros registered by `x.llpy2.cpy`)."""

    name: str
    ret_ty: SType
    num_const_args: int = 0


@dc.dataclass(frozen=True, slots=True)
class _FnWorkItem:
    ir_name: str
    fn_obj: pytypes.FunctionType
    fdef: ast.FunctionDef
    filename: str
    ns: dict[str, ta.Any]
    type_env: dict[str, SType]
    sig: SFuncSig
    meta: FnMeta
    fn_spec: dict[str, int | float | bool]
    skip_param_names: frozenset[str]
    type_param_aliases: ta.Mapping[str, SType]
    is_method: bool
    is_raii_exit: bool
    self_is_mut: bool
    borrows_from: tuple[int, ...]


def _binop_kind(op: ast.operator) -> SBinOpKind:
    if isinstance(op, ast.Add):
        return SBinOpKind.ADD

    if isinstance(op, ast.Sub):
        return SBinOpKind.SUB

    if isinstance(op, ast.Mult):
        return SBinOpKind.MUL

    if isinstance(op, (ast.Div, ast.FloorDiv)):
        return SBinOpKind.DIV

    if isinstance(op, ast.Mod):
        return SBinOpKind.REM

    if isinstance(op, ast.BitAnd):
        return SBinOpKind.AND

    if isinstance(op, ast.BitOr):
        return SBinOpKind.OR

    if isinstance(op, ast.BitXor):
        return SBinOpKind.XOR

    if isinstance(op, ast.LShift):
        return SBinOpKind.SHL

    if isinstance(op, ast.RShift):
        return SBinOpKind.SHR

    raise SemaError(f'unsupported binary operator: {type(op).__name__}')


def _cmp_op(op: ast.cmpop) -> SCmpOp:
    if isinstance(op, ast.Eq):
        return SCmpOp.EQ

    if isinstance(op, ast.NotEq):
        return SCmpOp.NE

    if isinstance(op, ast.Lt):
        return SCmpOp.LT

    if isinstance(op, ast.LtE):
        return SCmpOp.LE

    if isinstance(op, ast.Gt):
        return SCmpOp.GT

    if isinstance(op, ast.GtE):
        return SCmpOp.GE

    raise SemaError(f'unsupported comparison operator: {type(op).__name__}')


def _fold_int_binop(op: SBinOpKind, a: int, b: int) -> int | None:
    if op is SBinOpKind.ADD:
        return a + b

    if op is SBinOpKind.SUB:
        return a - b

    if op is SBinOpKind.MUL:
        return a * b

    if op is SBinOpKind.AND:
        return a & b

    if op is SBinOpKind.OR:
        return a | b

    if op is SBinOpKind.XOR:
        return a ^ b

    if op is SBinOpKind.SHL and 0 <= b < 64:
        return a << b

    if op is SBinOpKind.SHR and 0 <= b < 64:
        return a >> b

    return None


def _fold_cmp(op: SCmpOp, a: float | bool, b: float | bool) -> bool:
    if op is SCmpOp.EQ:
        return a == b

    if op is SCmpOp.NE:
        return a != b

    if op is SCmpOp.LT:
        return a < b

    if op is SCmpOp.LE:
        return a <= b

    if op is SCmpOp.GT:
        return a > b

    if op is SCmpOp.GE:
        return a >= b

    raise SemaError(f'unsupported comparison op: {op!r}')


def _build_fn_ns(fn_obj: pytypes.FunctionType) -> dict[str, ta.Any]:
    ns: dict[str, ta.Any] = dict(SCALAR_TYPES)
    ns.update(fn_obj.__globals__)
    if fn_obj.__closure__ and fn_obj.__code__.co_freevars:
        for k, cell in zip(fn_obj.__code__.co_freevars, fn_obj.__closure__):
            try:
                ns[k] = cell.cell_contents
            except ValueError:
                pass
    return ns


def _struct_module_ns(spec: StructSpec) -> dict[str, ta.Any]:
    mod = inspect.getmodule(spec.cls)
    ns: dict[str, ta.Any] = dict(SCALAR_TYPES)
    if mod is not None:
        ns.update(vars(mod))
    ns[spec.name] = spec.cls
    return ns


def _enum_module_ns(spec: EnumSpec) -> dict[str, ta.Any]:
    mod = inspect.getmodule(spec.cls)
    ns: dict[str, ta.Any] = dict(SCALAR_TYPES)
    if mod is not None:
        ns.update(vars(mod))
    ns[spec.name] = spec.cls
    return ns


##
# Unified Semantic Builder.


class SemaBuilder:
    """Lowers Python `@fn` / `@struct` / globals / C headers into a monomorphized, typed `SModule`."""

    def __init__(
            self,
            *,
            target: TargetSpec | None = None,
            cheaders: ta.Sequence[CHeaderModule] = (),
            intrinsics: ta.Mapping[str, SIntrinsicSpec] = (),  # type: ignore[assignment]
    ) -> None:
        super().__init__()

        self._target = target if target is not None else host_target()
        if cheaders:
            self._records = cheaders[0].records
        else:
            self._records = RecordRegistry()
        self._layout = LayoutCalculator(self._target, self._records)
        self._types = SemaTypeSystem(self._records, self._layout)
        self._enums = EnumInstantiator(
            records=self._records,
            layout=self._layout,
            to_ctype=self._types.to_ctype,
            field_stypes_of=self._types.field_stypes_of,
            on_instantiated=self._on_enum_instantiated,
        )
        self._match_validator = EnumMatchValidator()
        self._types.set_enum_descriptor_resolver(self._resolve_enum_descriptor)
        self._intrinsics: dict[str, SIntrinsicSpec] = dict(intrinsics) if intrinsics else {}

        self._c_funcs: dict[str, SFuncSig] = {}
        self._c_consts: dict[str, int] = {}
        for ch in cheaders:
            if ch.records is not self._records:
                raise SemaError('multiple CHeaderModules with distinct RecordRegistries are not yet merged')
            for tname, ref in ch.struct_tags.items():
                self._types.register_c_record(tname, ref)
            for td_name, td_ty in ch.typedefs.items():
                if isinstance(td_ty, RecordRefType):
                    self._types.register_c_record(td_name, td_ty)
            for fname, ftype in ch.functions.items():
                self._c_funcs[fname] = self._types.sig_from_func_type(ftype)
            self._c_consts.update(ch.constants)

        # Module tables.
        self._globals: dict[str, SGlobal] = {}
        self._globals_order: list[str] = []
        self._extern_sigs: dict[str, SFuncSig] = {}
        self._extern_syms: set[str] = set()
        self._defined_fns: dict[str, SFn] = {}
        self._defined_order: list[str] = []
        self._fn_sigs: dict[str, tuple[str, SFuncSig, bool, bool, bool, tuple[int, ...]]] = {}
        self._fn_templates: dict[str, pytypes.FunctionType] = {}
        self._enqueued_fns: set[str] = set()
        self._worklist: list[_FnWorkItem] = []

        # Whenever a struct is instantiated, enqueue its non-generic methods (and RAII hooks).
        self._types.add_instantiation_callback(self._on_struct_instantiated)

        # Active function build state.
        self._cur_ns: dict[str, ta.Any] = {}
        self._cur_type_env: dict[str, SType] = {}
        self._cur_filename: str = '<llpy2>'
        self._cur_ret_ty: SType = S_VOID
        self._cur_is_method: bool = False
        self._cur_mutates_self: bool = False
        self._locals: dict[str, SType] = {}
        self._const_locals: dict[str, int | float | bool] = {}

    @property
    def target(self) -> TargetSpec:
        return self._target

    @property
    def types(self) -> SemaTypeSystem:
        return self._types

    @property
    def layout(self) -> LayoutCalculator:
        return self._layout

    def build_module(
            self,
            *,
            module_name: str,
            structs: ta.Sequence[type] = (),
            globals_: ta.Sequence[GlobalVar] = (),
            externs: ta.Sequence[ExternFn] = (),
            functions: ta.Sequence[ta.Callable[..., ta.Any]] = (),
            specs: ta.Mapping[str, ta.Mapping[str, int | float | bool]] | None = None,
    ) -> SModule:
        """Build a complete, monomorphized `SModule` ready for ownership checking and codegen."""

        # 1. Register explicit structs and enums (instantiate non-generic now; register generic templates).
        for scls in structs:
            if (esp := get_enum_spec(scls)) is not None:
                self._enums.register_template(esp)
                if not esp.type_params:
                    self._instantiate_enum(esp, (), _enum_module_ns(esp))
                continue

            sp = get_struct_spec(scls)
            if sp is None:
                raise SemaError(f'{scls!r} is not decorated with @ll.struct or @ll.enum')
            self._types.register_template(sp)
            if not sp.type_params:
                self._instantiate_struct(sp, (), _struct_module_ns(sp))

        # 2. Register explicit extern functions.
        for ext in externs:
            self._register_extern_fn(ext, {})

        # 3. Register module globals & thread-locals.
        for gv in globals_:
            self._register_global(gv, {})

        # 4. Register top-level functions (non-generic enqueued now; generic stored as templates).
        spec_by_fn = specs or {}
        for fn_obj in functions:
            if not isinstance(fn_obj, pytypes.FunctionType):
                raise SemaError(f'expected @ll.fn function, got {fn_obj!r}')
            meta = get_fn_meta(fn_obj) or FnMeta(fn=fn_obj)
            fdef, filename = get_cached_ast(meta.fn)
            ns = _build_fn_ns(meta.fn)
            tparams = extract_fn_type_params(fdef, ns)
            if tparams:
                self._fn_templates[meta.fn.__name__] = meta.fn
                if meta.symbol_name:
                    self._fn_templates[meta.symbol_name] = meta.fn
                continue

            ir_name = meta.symbol_name or meta.fn.__name__
            fn_spec = dict(spec_by_fn.get(ir_name, spec_by_fn.get(meta.fn.__name__, {})))
            self._enqueue_fn(
                ir_name=ir_name,
                fn_obj=meta.fn,
                fdef=fdef,
                filename=filename,
                ns=ns,
                type_env={},
                meta=meta,
                fn_spec=fn_spec,
                is_method=False,
                is_raii_exit=False,
                default_self_ty=None,
            )

        # 5. Drain the monomorphization worklist until fixpoint!
        wi = 0
        while wi < len(self._worklist):
            item = self._worklist[wi]
            wi += 1
            sfn = self._build_function(item)
            self._defined_fns[sfn.name] = sfn
            self._defined_order.append(sfn.name)
            # Update `mutates_self` in signature table if body mutated `self`.
            if sfn.is_method and sfn.mutates_self:
                old = self._fn_sigs.get(sfn.name)
                if old is not None and not old[4]:
                    self._fn_sigs[sfn.name] = (old[0], old[1], old[2], old[3], True, old[5])

        # Propagate inferred `mutates_self` onto any `SCall` emitted before the callee body was built.
        final_fns = tuple(self._patch_mutates_calls(self._defined_fns[name]) for name in self._defined_order)

        s_structs = tuple(
            SStruct(
                name=inst.name,
                stype=inst.stype,
                size=self._types.size_of(inst.stype),
                align=self._types.align_of(inst.stype),
                fields=tuple(SStructField(name=fn_, offset=off, ty=fty) for fn_, off, fty in inst.fields),
            )
            for inst in self._types.instantiated_structs
        ) + tuple(
            SStruct(
                name=einst.name,
                stype=einst.stype,
                size=einst.size,
                align=einst.align,
                fields=(SStructField(name='_tag', offset=0, ty=S_U32),),
            )
            for einst in self._enums.instantiated_enums
        )

        s_globals = tuple(self._globals[k] for k in self._globals_order)
        extern_only = frozenset(self._extern_syms - set(self._defined_fns))

        return SModule(
            name=module_name,
            target=self._target,
            records=self._records,
            layout=self._layout,
            structs=s_structs,
            globals_=s_globals,
            functions=final_fns,
            extern_sigs=dict(self._extern_sigs),
            extern_symbols=extern_only,
        )

    ##
    # Struct & function registration / monomorphization.

    def _instantiate_struct(
            self,
            spec: StructSpec,
            type_args: ta.Sequence[SType],
            ns: ta.Mapping[str, ta.Any],
    ) -> InstantiatedStruct:
        merged_ns = _struct_module_ns(spec)
        merged_ns.update(ns)
        return self._types.instantiate_struct(
            spec,
            type_args,
            merged_ns,
            self._resolve_field_type_expr,
        )

    def _instantiate_enum(
            self,
            spec: EnumSpec,
            type_args: ta.Sequence[SType],
            ns: ta.Mapping[str, ta.Any],
    ) -> InstantiatedEnum:
        merged_ns = _enum_module_ns(spec)
        merged_ns.update(ns)
        return self._enums.instantiate(
            spec,
            type_args,
            merged_ns,
            self._resolve_field_type_expr,
        )

    def _resolve_enum_descriptor(
            self,
            desc: ta.Any,
            ns: ta.Mapping[str, ta.Any],
            type_env: ta.Mapping[str, SType],
    ) -> SType | None:
        if isinstance(desc, LlGenericAlias):
            if (esp := get_enum_spec(desc.origin)) is not None:
                targs = tuple(self._resolve_descriptor(a, ns, type_env) for a in desc.args)
                return self._instantiate_enum(esp, targs, ns).stype
            return None

        if isinstance(desc, EnumSpec):
            return self._instantiate_enum(desc, (), ns).stype

        if (esp := get_enum_spec(desc)) is not None:
            if esp.type_params:
                if all(tp in type_env for tp in esp.type_params):
                    targs = tuple(type_env[tp] for tp in esp.type_params)
                    return self._instantiate_enum(esp, targs, ns).stype
                raise SemaError(f'generic enum {esp.name!r} used without type arguments')
            return self._instantiate_enum(esp, (), ns).stype

        origin = ta.get_origin(desc)
        if origin is not None and (esp := get_enum_spec(origin)) is not None:
            targs = tuple(self._resolve_descriptor(a, ns, type_env) for a in ta.get_args(desc))
            return self._instantiate_enum(esp, targs, ns).stype

        return None

    def _on_enum_instantiated(self, inst: InstantiatedEnum) -> None:
        """Register enum stype and auto-enqueue non-generic methods on a freshly instantiated enum."""

        payload_tys = tuple(v.payload_ty for v in inst.variants if v.payload_ty is not None)
        self._types.register_enum_stype(inst.stype, payload_tys)

        self_ty: SType = RefSType(inst.stype, is_mut=False)
        for mname in ('__enter__', '__exit__'):
            mfn = inst.spec.methods.get(mname)
            if not isinstance(mfn, pytypes.FunctionType):
                continue

            fdef, filename = get_cached_ast(mfn)
            ns = _build_fn_ns(mfn)
            ns[inst.spec.name] = inst.spec.cls

            ir_name = f'{inst.name}__{mname}'
            self._enqueue_fn(
                ir_name=ir_name,
                fn_obj=mfn,
                fdef=fdef,
                filename=filename,
                ns=ns,
                type_env=dict(inst.type_env),
                meta=FnMeta(
                    fn=mfn,
                    export=False,
                    inline=True,
                    borrows_from=get_borrows_from(mfn),
                    consumes_self=is_consume_method(mfn),
                ),
                fn_spec={},
                is_method=True,
                is_raii_exit=(mname == '__exit__'),
                default_self_ty=self_ty,
            )

    def _on_struct_instantiated(self, inst: InstantiatedStruct) -> None:
        """Auto-enqueue non-generic methods on a freshly instantiated concrete struct."""

        self_ty: SType = RefSType(inst.stype, is_mut=False)
        for mname, mfn in inst.spec.methods.items():
            if not isinstance(mfn, pytypes.FunctionType):
                continue
            fdef, filename = get_cached_ast(mfn)
            ns = _build_fn_ns(mfn)
            ns[inst.spec.name] = inst.spec.cls

            # Skip methods that introduce their own extra method-level type parameters (monomorphized on call!).
            extra_tparams = [tp for tp in extract_fn_type_params(fdef, ns) if tp not in inst.type_env]
            if extra_tparams or find_type_value_params(fdef, skip_first=True):
                continue

            ir_name = f'{inst.name}__{mname}'
            self._enqueue_fn(
                ir_name=ir_name,
                fn_obj=mfn,
                fdef=fdef,
                filename=filename,
                ns=ns,
                type_env=dict(inst.type_env),
                meta=FnMeta(
                    fn=mfn,
                    export=False,
                    inline=True,
                    borrows_from=get_borrows_from(mfn),
                    consumes_self=is_consume_method(mfn),
                ),
                fn_spec={},
                is_method=True,
                is_raii_exit=(mname == '__exit__'),
                default_self_ty=self_ty,
            )

    def _register_global(self, gv: GlobalVar, ns: ta.Mapping[str, ta.Any]) -> SGlobal:
        existing = self._globals.get(gv.name)
        if existing is not None:
            return existing

        sty = self._resolve_descriptor(gv.type_expr, ns, {})
        sg = SGlobal(
            name=gv.name,
            ty=sty,
            init=gv.init,
            thread_local=gv.thread_local,
            const=gv.const,
            export=gv.export,
            extern=gv.extern,
            align=gv.align,
        )
        self._globals[gv.name] = sg
        self._globals_order.append(gv.name)
        if gv.extern:
            self._extern_syms.add(gv.name)
        return sg

    def _register_extern_fn(self, ext: ExternFn, ns: ta.Mapping[str, ta.Any]) -> SFuncSig:
        existing = self._fn_sigs.get(ext.name)
        if existing is not None:
            return existing[1]

        params = tuple((None, self._resolve_descriptor(p, ns, {})) for p in ext.params)
        ret = self._resolve_descriptor(ext.ret, ns, {})
        sig = SFuncSig(params=params, ret=ret, vararg=ext.vararg)
        self._extern_sigs[ext.name] = sig
        self._fn_sigs[ext.name] = (ext.name, sig, True, False, False, ())
        return sig

    def _enqueue_fn(
            self,
            *,
            ir_name: str,
            fn_obj: pytypes.FunctionType,
            fdef: ast.FunctionDef,
            filename: str,
            ns: dict[str, ta.Any],
            type_env: dict[str, SType],
            meta: FnMeta,
            fn_spec: dict[str, int | float | bool],
            is_method: bool,
            is_raii_exit: bool,
            default_self_ty: SType | None,
            skip_param_names: frozenset[str] = frozenset(),
            type_param_aliases: ta.Mapping[str, SType] | None = None,
    ) -> SFuncSig:
        if ir_name in self._fn_sigs:
            return self._fn_sigs[ir_name][1]

        spec_names = set(fn_spec) | set(skip_param_names)
        ret_ty = self._resolve_ann(fdef.returns, ns, type_env)
        args_list = fdef.args.args[:1] if is_raii_exit else fdef.args.args

        params: list[tuple[str | None, SType]] = []
        self_is_mut = False
        for idx, arg in enumerate(args_list):
            if arg.arg in spec_names:
                continue
            if arg.annotation is None and idx == 0 and arg.arg == 'self' and default_self_ty is not None:
                pty = default_self_ty
            else:
                pty = self._resolve_ann(arg.annotation, ns, type_env)
            if idx == 0 and is_method and isinstance(pty, RefSType) and pty.is_mut:
                self_is_mut = True
            params.append((arg.arg, pty))

        sig = SFuncSig(params=tuple(params), ret=ret_ty, vararg=False)
        borrows_from = self._compute_borrows_from(
            sig=sig,
            explicit=meta.borrows_from or get_borrows_from(fn_obj),
            is_method=is_method,
        )
        consumes_self = meta.consumes_self or is_consume_method(fn_obj)

        sig_entry = (ir_name, sig, False, consumes_self, self_is_mut, borrows_from)
        self._fn_sigs[ir_name] = sig_entry
        if not is_method and not type_env and fn_obj.__name__ not in self._fn_sigs:
            self._fn_sigs[fn_obj.__name__] = sig_entry

        if ir_name not in self._enqueued_fns:
            self._enqueued_fns.add(ir_name)
            self._worklist.append(_FnWorkItem(
                ir_name=ir_name,
                fn_obj=fn_obj,
                fdef=fdef,
                filename=filename,
                ns=ns,
                type_env=type_env,
                sig=sig,
                meta=meta,
                fn_spec=fn_spec,
                skip_param_names=frozenset(skip_param_names),
                type_param_aliases=dict(type_param_aliases) if type_param_aliases else {},
                is_method=is_method,
                is_raii_exit=is_raii_exit,
                self_is_mut=self_is_mut,
                borrows_from=borrows_from,
            ))

        return sig

    def _compute_borrows_from(
            self,
            *,
            sig: SFuncSig,
            explicit: tuple[str, ...] | None,
            is_method: bool,
    ) -> tuple[int, ...]:
        if not is_borrow_carrying_st(sig.ret, self._types.field_stypes_of):
            return ()

        if explicit is not None:
            out: list[int] = []
            for pname in explicit:
                for idx, (p, _) in enumerate(sig.params):
                    if p == pname:
                        out.append(idx)
                        break
                else:
                    raise SemaError(f'@borrows references unknown parameter {pname!r}')
            return tuple(out)

        if is_method and sig.params:
            return (0,)

        inferred = [
            idx
            for idx, (_, pty) in enumerate(sig.params)
            if is_borrow_carrying_st(pty, self._types.field_stypes_of) or is_region_st(pty)
        ]
        return tuple(inferred)

    ##
    # Type resolution (handles descriptors, strings, AST expressions, generic aliases, and `TypeParamSType`).

    def _resolve_field_type_expr(
            self,
            expr: ta.Any,
            ns: ta.Mapping[str, ta.Any],
            type_env: ta.Mapping[str, SType],
    ) -> SType:
        return self._resolve_descriptor(expr, ns, type_env)

    def _resolve_descriptor(
            self,
            desc: ta.Any,
            ns: ta.Mapping[str, ta.Any],
            type_env: ta.Mapping[str, SType],
    ) -> SType:
        return self._types.descriptor_to_stype(desc, ns, type_env, self._resolve_type_str)

    def _resolve_type_str(
            self,
            text: str,
            ns: ta.Mapping[str, ta.Any],
            type_env: ta.Mapping[str, SType],
    ) -> SType:
        if text in type_env:
            return type_env[text]

        if (sc := scalar_name_to_stype(text)) is not None:
            return sc

        if (st := self._types.lookup_struct(text)) is not None:
            return st

        try:
            node = ast.parse(text, mode='eval').body
        except SyntaxError as exc:
            raise SemaError(f'invalid type annotation string {text!r}: {exc}') from exc

        return self._resolve_ann(node, ns, type_env)

    def _resolve_ann(
            self,
            ann: ast.expr | None,
            ns: ta.Mapping[str, ta.Any],
            type_env: ta.Mapping[str, SType],
            *,
            allow_unresolved_tparams: bool = False,
    ) -> SType:
        if ann is None:
            return S_VOID

        if isinstance(ann, ast.Constant) and ann.value is None:
            return S_VOID

        if isinstance(ann, ast.Constant) and isinstance(ann.value, str):
            return self._resolve_type_str(ann.value, ns, type_env)

        if isinstance(ann, ast.Name):
            if ann.id in type_env:
                return type_env[ann.id]

            if (sc := scalar_name_to_stype(ann.id)) is not None:
                return sc

            if (st := self._types.lookup_struct(ann.id)) is not None:
                return st

            if ann.id in ns:
                obj = ns[ann.id]
                if isinstance(obj, ta.TypeVar):
                    if obj.__name__ in type_env:
                        return type_env[obj.__name__]
                    if allow_unresolved_tparams:
                        return TypeParamSType(obj.__name__)
                    raise SemaError(f'unresolved generic type parameter {obj.__name__!r}')
                if (sp := get_struct_spec(obj)) is not None:
                    if sp.type_params:
                        # Inside a generic struct method (e.g. `self: Ref[Vec]`), auto-bind using `type_env`.
                        if all(tp in type_env for tp in sp.type_params):
                            targs = tuple(type_env[tp] for tp in sp.type_params)
                            return self._instantiate_struct(sp, targs, ns).stype
                        raise SemaError(f'generic struct {sp.name!r} used without type arguments')
                    return self._instantiate_struct(sp, (), ns).stype

                if (esp := get_enum_spec(obj)) is not None:
                    if esp.type_params:
                        if all(tp in type_env for tp in esp.type_params):
                            targs = tuple(type_env[tp] for tp in esp.type_params)
                            return self._instantiate_enum(esp, targs, ns).stype
                        raise SemaError(f'generic enum {esp.name!r} used without type arguments')
                    return self._instantiate_enum(esp, (), ns).stype

                return self._resolve_descriptor(obj, ns, type_env)

            if allow_unresolved_tparams:
                return TypeParamSType(ann.id)

            raise SemaError(f'unknown llpy2 type name: {ann.id!r}')

        if isinstance(ann, ast.Attribute):
            if isinstance(ann.value, ast.Name) and isinstance(ns.get(ann.value.id), pytypes.ModuleType):
                mod_obj = ns[ann.value.id]
                if hasattr(mod_obj, ann.attr):
                    return self._resolve_descriptor(getattr(mod_obj, ann.attr), ns, type_env)

        if isinstance(ann, ast.Subscript):
            head = (
                ann.value.id if isinstance(ann.value, ast.Name)
                else (ann.value.attr if isinstance(ann.value, ast.Attribute) else None)
            )

            if head in ('Ptr', 'ConstPtr'):
                inner = self._resolve_ann(
                    ann.slice,
                    ns,
                    type_env,
                    allow_unresolved_tparams=allow_unresolved_tparams,
                )
                return PtrSType(inner, is_const=(head == 'ConstPtr'))

            if head in ('Ref', 'MutRef'):
                inner = self._resolve_ann(
                    ann.slice,
                    ns,
                    type_env,
                    allow_unresolved_tparams=allow_unresolved_tparams,
                )
                return RefSType(inner, is_mut=(head == 'MutRef'))

            if head == 'Atomic':
                inner = self._resolve_ann(
                    ann.slice,
                    ns,
                    type_env,
                    allow_unresolved_tparams=allow_unresolved_tparams,
                )
                return AtomicSType(inner)

            if head == 'Array' and isinstance(ann.slice, ast.Tuple) and len(ann.slice.elts) == 2:
                elem = self._resolve_ann(
                    ann.slice.elts[0],
                    ns,
                    type_env,
                    allow_unresolved_tparams=allow_unresolved_tparams,
                )
                n_val = self._eval_const_int(ann.slice.elts[1], ns)
                return ArraySType(elem, n_val)

            if head == 'FnPtr' and isinstance(ann.slice, ast.Tuple) and len(ann.slice.elts) == 2:
                pnode, rnode = ann.slice.elts
                pelts = pnode.elts if isinstance(pnode, (ast.List, ast.Tuple)) else [pnode]
                ptys = tuple(
                    (
                        None,
                        self._resolve_ann(
                            pe,
                            ns,
                            type_env,
                            allow_unresolved_tparams=allow_unresolved_tparams,
                        ),
                    )
                    for pe in pelts
                )
                rty = self._resolve_ann(
                    rnode,
                    ns,
                    type_env,
                    allow_unresolved_tparams=allow_unresolved_tparams,
                )
                return FnPtrSType(SFuncSig(params=ptys, ret=rty))

            # Generic `@struct` specialization: `Vec[u64]`, `HashMap[u64, i64]`, `Slice[T]`.
            sp = self._lookup_struct_spec_expr(ann.value, ns)
            if sp is not None:
                slice_elts = ann.slice.elts if isinstance(ann.slice, ast.Tuple) else [ann.slice]
                targs = tuple(
                    self._resolve_ann(
                        el,
                        ns,
                        type_env,
                        allow_unresolved_tparams=allow_unresolved_tparams,
                    )
                    for el in slice_elts
                )
                if allow_unresolved_tparams and any(self._contains_tparam(ta_) for ta_ in targs):
                    dummy_ref = RecordRefType(record_id=-1, tag=sp.name, is_union=sp.is_union)
                    return StructSType(
                        name=sp.name,
                        record_ref=dummy_ref,
                        affine=sp.affine or sp.region,
                        borrow=sp.borrow,
                        region=sp.region,
                        is_union=sp.is_union,
                        type_args=targs,
                        origin_name=sp.name,
                    )
                return self._instantiate_struct(sp, targs, ns).stype

            # Generic `@enum` specialization: `Option[i64]`, `Result[File, i32]`.
            esp = self._lookup_enum_spec_expr(ann.value, ns)
            if esp is not None:
                slice_elts = ann.slice.elts if isinstance(ann.slice, ast.Tuple) else [ann.slice]
                targs = tuple(
                    self._resolve_ann(
                        el,
                        ns,
                        type_env,
                        allow_unresolved_tparams=allow_unresolved_tparams,
                    )
                    for el in slice_elts
                )
                if allow_unresolved_tparams and any(self._contains_tparam(ta_) for ta_ in targs):
                    dummy_ref = RecordRefType(record_id=-1, tag=esp.name, is_union=False)
                    return StructSType(
                        name=esp.name,
                        record_ref=dummy_ref,
                        affine=esp.affine,
                        borrow=esp.borrow,
                        is_enum=True,
                        type_args=targs,
                        origin_name=esp.name,
                    )
                return self._instantiate_enum(esp, targs, ns).stype

        try:
            desc = eval(compile(ast.Expression(ann), '<ann>', 'eval'), {}, dict(ns))  # noqa: S307
            return self._resolve_descriptor(desc, ns, type_env)
        except Exception as exc:
            raise SemaError(f'cannot resolve annotation {ast.dump(ann)}: {exc}') from exc

    def _contains_tparam(self, ty: SType) -> bool:
        if isinstance(ty, TypeParamSType):
            return True
        if isinstance(ty, (PtrSType, RefSType, ArraySType, AtomicSType)):
            return self._contains_tparam(ty.elem)
        if isinstance(ty, StructSType):
            return any(self._contains_tparam(a) for a in ty.type_args)
        return False

    def _lookup_struct_spec_expr(self, node: ast.expr, ns: ta.Mapping[str, ta.Any]) -> StructSpec | None:
        if isinstance(node, ast.Name):
            if (tmpl := self._types.lookup_template(node.id)) is not None:
                return tmpl
            obj = ns.get(node.id)
            return get_struct_spec(obj)

        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            mod = ns.get(node.value.id)
            if isinstance(mod, pytypes.ModuleType) and hasattr(mod, node.attr):
                return get_struct_spec(getattr(mod, node.attr))

        return None

    def _lookup_enum_spec_expr(self, node: ast.expr, ns: ta.Mapping[str, ta.Any]) -> EnumSpec | None:
        if isinstance(node, ast.Name):
            if (tmpl := self._enums.lookup_template(node.id)) is not None:
                return tmpl
            obj = ns.get(node.id)
            return get_enum_spec(obj)

        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            mod = ns.get(node.value.id)
            if isinstance(mod, pytypes.ModuleType) and hasattr(mod, node.attr):
                return get_enum_spec(getattr(mod, node.attr))

        return None

    def _eval_const_int(self, node: ast.expr, ns: ta.Mapping[str, ta.Any]) -> int:
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return int(node.value)

        if isinstance(node, ast.Subscript):
            head = (
                node.value.id if isinstance(node.value, ast.Name)
                else (node.value.attr if isinstance(node.value, ast.Attribute) else None)
            )
            if head == 'Literal':
                return self._eval_const_int(node.slice, ns)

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
            raise SemaError(f'expected compile-time integer constant: {ast.dump(node)}') from exc

        if ta.get_origin(val) is ta.Literal:
            largs = ta.get_args(val)
            if len(largs) == 1 and isinstance(largs[0], int):
                return int(largs[0])

        if isinstance(val, int):
            return int(val)

        raise SemaError(f'expected compile-time integer constant: {ast.dump(node)}')

    ##
    # Function & statement lowering to `SStmt`.

    def _build_function(self, item: _FnWorkItem) -> SFn:
        self._cur_ns = item.ns
        self._cur_type_env = dict(item.type_env)
        self._cur_type_env.update(item.type_param_aliases)
        self._cur_filename = item.filename
        self._cur_ret_ty = item.sig.ret
        self._cur_is_method = item.is_method
        self._cur_mutates_self = item.self_is_mut
        self._locals = {}
        self._const_locals = dict(item.fn_spec)

        params: list[SParam] = []
        for idx, (pname, pty) in enumerate(item.sig.params):
            eff_name = pname or f'p_{idx}'
            params.append(SParam(name=eff_name, ty=pty))
            self._locals[eff_name] = pty

        body = self._build_stmt_list(item.fdef.body)

        return SFn(
            name=item.ir_name,
            params=tuple(params),
            ret_ty=item.sig.ret,
            body=body,
            span=span_of(item.fdef, item.filename),
            export=item.meta.export,
            inline=item.meta.inline,
            constructor=item.meta.constructor,
            constructor_priority=item.meta.constructor_priority,
            destructor=item.meta.destructor,
            destructor_priority=item.meta.destructor_priority,
            is_method=item.is_method,
            consumes_self=item.meta.consumes_self,
            mutates_self=self._cur_mutates_self,
            borrows_from=item.borrows_from,
        )

    def _build_stmt_list(self, stmts: ta.Sequence[ast.stmt]) -> tuple[SStmt, ...]:
        out: list[SStmt] = []
        for stmt in stmts:
            built = self._build_stmt(stmt)
            out.extend(built)
        return tuple(out)

    def _build_stmt(self, stmt: ast.stmt) -> tuple[SStmt, ...]:
        sp = span_of(stmt, self._cur_filename)

        if isinstance(stmt, (ast.Pass, ast.Global, ast.Delete)):
            return ()

        if isinstance(stmt, ast.Expr):
            if isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                return ()
            if (
                isinstance(stmt.value, ast.Call) and
                isinstance(stmt.value.func, ast.Name) and
                stmt.value.func.id == 'drop'
            ):
                return (self._build_drop_stmt(stmt.value, sp),)
            return (SExprStmt(span=sp, expr=self._build_expr(stmt.value)),)

        if isinstance(stmt, ast.AnnAssign):
            return (self._build_ann_assign(stmt, sp),)

        if isinstance(stmt, ast.Assign):
            return (self._build_assign(stmt, sp),)

        if isinstance(stmt, ast.AugAssign):
            return (self._build_aug_assign(stmt, sp),)

        if isinstance(stmt, ast.Return):
            return (self._build_return(stmt, sp),)

        if isinstance(stmt, ast.If):
            return self._build_if(stmt, sp)

        if isinstance(stmt, ast.While):
            cond = self._build_expr(stmt.test)
            body = self._build_stmt_list(stmt.body)
            return (SWhile(span=sp, cond=cond, body=body),)

        if isinstance(stmt, ast.For):
            return (self._build_for(stmt, sp),)

        if isinstance(stmt, ast.Match):
            return (self._build_match(stmt, sp),)

        if isinstance(stmt, ast.With):
            return (self._build_with(stmt, sp),)

        if isinstance(stmt, ast.Break):
            return (SBreak(span=sp),)

        if isinstance(stmt, ast.Continue):
            return (SContinue(span=sp),)

        raise SemaError(f'{sp.fmt()}: unsupported Python statement in llpy2: {type(stmt).__name__}')

    def _build_drop_stmt(self, call: ast.Call, sp: SourceSpan) -> SDrop:
        if len(call.args) != 1 or not isinstance(call.args[0], ast.Name):
            raise SemaError(f'{sp.fmt()}: drop() expects a local variable name')

        vname = call.args[0].id
        if vname not in self._locals:
            raise SemaError(f'{sp.fmt()}: drop() of undeclared variable {vname!r}')

        vty = self._locals[vname]
        exit_fn: str | None = None
        exit_sig: SFuncSig | None = None

        target_st = vty.elem if isinstance(vty, RefSType) else vty
        if isinstance(target_st, StructSType):
            exit_sym = f'{target_st.name}____exit__'
            if exit_sym in self._fn_sigs:
                exit_fn = exit_sym
                exit_sig = self._fn_sigs[exit_sym][1]

        return SDrop(span=sp, var_name=vname, ty=vty, exit_fn=exit_fn, exit_sig=exit_sig)

    def _build_ann_assign(self, stmt: ast.AnnAssign, sp: SourceSpan) -> SVarDecl:
        if not isinstance(stmt.target, ast.Name):
            raise SemaError(f'{sp.fmt()}: annotated assignment target must be a variable name')

        vname = stmt.target.id
        ty = self._resolve_ann(stmt.annotation, self._cur_ns, self._cur_type_env)
        self._locals[vname] = ty
        self._const_locals.pop(vname, None)

        init_expr = self._build_expr(stmt.value) if stmt.value is not None else None
        return SVarDecl(span=sp, name=vname, ty=ty, init=init_expr)

    def _build_assign(self, stmt: ast.Assign, sp: SourceSpan) -> SStmt:
        if len(stmt.targets) != 1:
            raise SemaError(f'{sp.fmt()}: chained assignment is not supported in llpy2')

        tgt = stmt.targets[0]
        val = self._build_expr(stmt.value)

        if isinstance(tgt, ast.Name) and tgt.id not in self._locals and tgt.id not in self._globals:
            obj = self._cur_ns.get(tgt.id)
            if not isinstance(obj, GlobalVar):
                self._locals[tgt.id] = val.ty
                self._const_locals.pop(tgt.id, None)
                return SVarDecl(span=sp, name=tgt.id, ty=val.ty, init=val)

        lval = self._build_lval(tgt)
        self._note_mutation(lval)
        return SAssign(span=sp, target=lval, value=val)

    def _build_aug_assign(self, stmt: ast.AugAssign, sp: SourceSpan) -> SAugAssign:
        lval = self._build_lval(stmt.target)
        self._note_mutation(lval)
        rhs = self._build_expr(stmt.value)
        op = _binop_kind(stmt.op)

        lty = decay_st(lval.ty)
        rty = decay_st(rhs.ty)
        ptr_stride = 0
        if isinstance(lty, PtrSType) and op in (SBinOpKind.ADD, SBinOpKind.SUB) and is_int_st(rty):
            ptr_stride = 1 if isinstance(lty.elem, VoidSType) else self._types.size_of(lty.elem)
            common_ty: SType = lty
        else:
            common_ty = self._types.common_arith_type(lty, rty)

        return SAugAssign(
            span=sp,
            target=lval,
            op=op,
            value=rhs,
            common_ty=common_ty,
            ptr_stride=ptr_stride,
        )

    def _note_mutation(self, lval: SExpr) -> None:
        if not self._cur_is_method:
            return
        root = self._root_var_name(lval)
        if root == 'self':
            self._cur_mutates_self = True

    def _root_var_name(self, expr: SExpr) -> str | None:
        if isinstance(expr, SVar):
            return expr.name

        if isinstance(expr, (SField, SIndex)):
            return self._root_var_name(expr.base)

        if isinstance(expr, SDeref):
            return self._root_var_name(expr.ptr)

        return None

    def _build_return(self, stmt: ast.Return, sp: SourceSpan) -> SReturn:
        if stmt.value is None or isinstance(self._cur_ret_ty, VoidSType):
            if stmt.value is not None:
                # Preserve side effects of returned expression in void functions.
                return SReturn(span=sp, value=self._build_expr(stmt.value))
            return SReturn(span=sp, value=None)

        val = self._build_expr(stmt.value)
        return SReturn(span=sp, value=val)

    def _build_if(self, stmt: ast.If, sp: SourceSpan) -> tuple[SStmt, ...]:
        hint: ta.Literal['likely', 'unlikely'] | None = None
        test_node = stmt.test

        if (
            isinstance(test_node, ast.Call) and
            isinstance(test_node.func, ast.Name) and
            test_node.func.id in ('likely', 'unlikely') and
            len(test_node.args) == 1
        ):
            hint = 'likely' if test_node.func.id == 'likely' else 'unlikely'
            test_node = test_node.args[0]

        cond = self._build_expr(test_node)

        # Compile-time dead-arm pruning when condition folds to a constant (e.g. via `spec=`).
        if cond.cval is not None:
            chosen = stmt.body if bool(cond.cval) else stmt.orelse
            return self._build_stmt_list(chosen)

        body = self._build_stmt_list(stmt.body)
        orelse = self._build_stmt_list(stmt.orelse) if stmt.orelse else ()
        return (SIf(span=sp, cond=cond, body=body, orelse=orelse, hint=hint),)

    def _build_for(self, stmt: ast.For, sp: SourceSpan) -> SForRange:
        if not (
            isinstance(stmt.target, ast.Name) and
            isinstance(stmt.iter, ast.Call) and
            isinstance(stmt.iter.func, ast.Name) and
            stmt.iter.func.id == 'range'
        ):
            raise SemaError(f'{sp.fmt()}: llpy2 `for` supports `for i in range(...)`')

        rargs = stmt.iter.args
        start: SExpr
        stop: SExpr
        step: SExpr
        if len(rargs) == 1:
            start = SConst(ty=S_I64, span=sp, value=0, cval=0)
            stop = self._build_expr(rargs[0])
            step = SConst(ty=S_I64, span=sp, value=1, cval=1)
        elif len(rargs) == 2:
            start = self._build_expr(rargs[0])
            stop = self._build_expr(rargs[1])
            step = SConst(ty=S_I64, span=sp, value=1, cval=1)
        elif len(rargs) == 3:
            start = self._build_expr(rargs[0])
            stop = self._build_expr(rargs[1])
            step = self._build_expr(rargs[2])
        else:
            raise SemaError(f'{sp.fmt()}: range() expects 1 to 3 arguments')

        iname = stmt.target.id
        var_is_new = iname not in self._locals
        var_ty = self._locals[iname] if not var_is_new else S_I64
        if var_is_new:
            self._locals[iname] = var_ty

        step_neg = isinstance(step.cval, int) and step.cval < 0
        body = self._build_stmt_list(stmt.body)
        return SForRange(
            span=sp,
            var_name=iname,
            var_ty=var_ty,
            var_is_new=var_is_new,
            start=start,
            stop=stop,
            step=step,
            step_negative=step_neg,
            body=body,
        )

    def _build_match(self, stmt: ast.Match, sp: SourceSpan) -> SStmt:
        subj = self._build_expr(stmt.subject)
        sty = strip_atomic_st(subj.ty)

        if isinstance(sty, StructSType) and sty.is_enum:
            return self._build_enum_match(stmt, subj, sty, via_ptr=False, sp=sp)

        if isinstance(sty, (RefSType, PtrSType)) and isinstance(sty.elem, StructSType) and sty.elem.is_enum:
            return self._build_enum_match(stmt, subj, sty.elem, via_ptr=True, sp=sp)

        cases: list[SMatchCase] = []
        default_body: tuple[SStmt, ...] | None = None

        for case in stmt.cases:
            pat = case.pattern
            body = self._build_stmt_list(case.body)
            if isinstance(pat, ast.MatchAs) and pat.pattern is None:
                default_body = body
            else:
                vals = tuple(self._extract_match_ints(pat))
                cases.append(SMatchCase(values=vals, body=body))

        return SMatch(span=sp, subject=subj, cases=tuple(cases), default_body=default_body)

    def _build_enum_match(
            self,
            stmt: ast.Match,
            subj: SExpr,
            enum_st: StructSType,
            *,
            via_ptr: bool,
            sp: SourceSpan,
    ) -> SEnumMatch:
        einst = self._enums.lookup_enum(enum_st.name)
        if einst is None:
            raise SemaError(f'{sp.fmt()}: enum metadata not found for {enum_st.name!r}')

        arms: list[SEnumMatchArm] = []
        seen_variants: list[str] = []
        default_body: tuple[SStmt, ...] | None = None

        for case in stmt.cases:
            pat = case.pattern
            case_sp = span_of(pat, self._cur_filename)

            if isinstance(pat, ast.MatchAs) and pat.pattern is None and pat.name is None:
                default_body = self._build_stmt_list(case.body)
                continue

            if isinstance(pat, ast.MatchValue) and isinstance(pat.value, ast.Attribute):
                vname = self._validate_enum_pattern_head(pat.value, einst, case_sp)
                vspec = einst.variant_by_name(vname)
                if vspec is None:
                    raise SemaError(f'{case_sp.fmt()}: enum {einst.spec.name!r} has no variant {vname!r}')
                if not vspec.is_unit:
                    raise SemaError(
                        f'{case_sp.fmt()}: payload variant {einst.spec.name}.{vname} must be matched with '
                        f'`case {einst.spec.name}.{vname}(val):` or `case {einst.spec.name}.{vname}(_):`',
                    )
                seen_variants.append(vname)
                body = self._build_stmt_list(case.body)
                arms.append(SEnumMatchArm(
                    variant_name=vname,
                    tag=vspec.tag,
                    binding_name=None,
                    binding_ty=None,
                    payload_offset=0,
                    body=body,
                ))
                continue

            if isinstance(pat, ast.MatchClass) and isinstance(pat.cls, ast.Attribute):
                vname = self._validate_enum_pattern_head(pat.cls, einst, case_sp)
                vspec = einst.variant_by_name(vname)
                if vspec is None:
                    raise SemaError(f'{case_sp.fmt()}: enum {einst.spec.name!r} has no variant {vname!r}')

                if vspec.is_unit:
                    if pat.patterns or pat.kwd_patterns:
                        raise SemaError(
                            f'{case_sp.fmt()}: unit variant {einst.spec.name}.{vname}() takes no payload patterns',
                        )
                    seen_variants.append(vname)
                    body = self._build_stmt_list(case.body)
                    arms.append(SEnumMatchArm(
                        variant_name=vname,
                        tag=vspec.tag,
                        binding_name=None,
                        binding_ty=None,
                        payload_offset=0,
                        body=body,
                    ))
                    continue

                if len(pat.patterns) != 1 or pat.kwd_patterns:
                    raise SemaError(
                        f'{case_sp.fmt()}: variant {einst.spec.name}.{vname}(val) expects exactly 1 payload pattern',
                    )

                subpat = pat.patterns[0]
                if not (isinstance(subpat, ast.MatchAs) and subpat.pattern is None):
                    raise SemaError(
                        f'{case_sp.fmt()}: enum payload pattern must be a variable name or `_`',
                    )

                bname = subpat.name
                bty = check.not_none(vspec.payload_ty)
                saved_local = self._locals.get(bname) if bname is not None else None
                if bname is not None:
                    self._locals[bname] = bty

                try:
                    body = self._build_stmt_list(case.body)
                finally:
                    if bname is not None:
                        if saved_local is None:
                            self._locals.pop(bname, None)
                        else:
                            self._locals[bname] = saved_local

                seen_variants.append(vname)
                arms.append(SEnumMatchArm(
                    variant_name=vname,
                    tag=vspec.tag,
                    binding_name=bname,
                    binding_ty=bty if bname is not None else None,
                    payload_offset=vspec.payload_offset,
                    body=body,
                ))
                continue

            raise SemaError(
                f'{case_sp.fmt()}: unsupported enum match pattern {type(pat).__name__}; '
                f'expected `{einst.spec.name}.VARIANT(...)` or `_`',
            )

        self._match_validator.validate(
            enum_inst=einst,
            seen_variants=seen_variants,
            has_wildcard=(default_body is not None),
            span=sp,
        )

        return SEnumMatch(
            span=sp,
            subject=subj,
            enum_ty=enum_st,
            via_ptr=via_ptr,
            arms=tuple(arms),
            default_body=default_body,
        )

    def _validate_enum_pattern_head(
            self,
            attr: ast.Attribute,
            einst: InstantiatedEnum,
            sp: SourceSpan,
    ) -> str:
        esp = self._lookup_enum_spec_expr(attr.value, self._cur_ns)
        if esp is not None and esp.name != einst.spec.name:
            raise SemaError(
                f'{sp.fmt()}: match pattern refers to enum {esp.name!r}, expected {einst.spec.name!r}',
            )

        if esp is None and isinstance(attr.value, ast.Name) and attr.value.id != einst.spec.name:
            raise SemaError(
                f'{sp.fmt()}: match pattern refers to {attr.value.id!r}, expected enum {einst.spec.name!r}',
            )

        return attr.attr

    def _extract_match_ints(self, pat: ast.pattern) -> list[int]:
        if isinstance(pat, ast.MatchValue):
            return [self._eval_const_int(pat.value, self._cur_ns)]
        if isinstance(pat, ast.MatchOr):
            out: list[int] = []
            for p in pat.patterns:
                out.extend(self._extract_match_ints(p))
            return out
        raise SemaError(f'unsupported match pattern in llpy2: {type(pat).__name__}')

    def _build_with(self, stmt: ast.With, sp: SourceSpan) -> SWith:
        items: list[SWithItem] = []
        saved_locals = dict(self._locals)

        for item in stmt.items:
            guard_expr = self._build_expr(item.context_expr)
            if not isinstance(guard_expr.ty, StructSType):
                raise SemaError(f'{sp.fmt()}: `with` guard expression must evaluate to a @ll.struct value')

            gty = guard_expr.ty
            enter_sym = f'{gty.name}____enter__'
            exit_sym = f'{gty.name}____exit__'

            enter_fn = enter_sym if enter_sym in self._fn_sigs else None
            enter_sig = self._fn_sigs[enter_sym][1] if enter_fn is not None else None
            exit_fn = exit_sym if exit_sym in self._fn_sigs else None
            exit_sig = self._fn_sigs[exit_sym][1] if exit_fn is not None else None

            var_name: str | None = None
            var_ty: SType | None = None
            if item.optional_vars is not None:
                if not isinstance(item.optional_vars, ast.Name):
                    raise SemaError(f'{sp.fmt()}: `with ... as var` target must be a simple variable name')
                var_name = item.optional_vars.id
                var_ty = RefSType(gty, is_mut=True)
                self._locals[var_name] = var_ty

            items.append(SWithItem(
                guard_expr=guard_expr,
                guard_ty=gty,
                var_name=var_name,
                var_ty=var_ty,
                enter_fn=enter_fn,
                enter_sig=enter_sig,
                exit_fn=exit_fn,
                exit_sig=exit_sig,
            ))

        body = self._build_stmt_list(stmt.body)
        # Keep variables declared inside `with` visible in outer scope only if Python semantics expect it;
        # `with`-bound guard aliases stay scoped to the `with` block so outer code cannot reference a dead guard!
        for it in items:
            if it.var_name is not None:
                if it.var_name in saved_locals:
                    self._locals[it.var_name] = saved_locals[it.var_name]
                else:
                    self._locals.pop(it.var_name, None)

        return SWith(span=sp, items=tuple(items), body=body)

    ##
    # Expressions & lvalues.

    def _build_lval(self, node: ast.expr) -> SExpr:
        sp = span_of(node, self._cur_filename)

        if isinstance(node, ast.Name):
            if node.id in self._locals:
                return SVar(ty=self._locals[node.id], span=sp, name=node.id)

            if node.id in self._globals:
                sg = self._globals[node.id]
                return SGlobalRef(
                    ty=sg.ty,
                    span=sp,
                    name=sg.name,
                    extern=sg.extern,
                    thread_local=sg.thread_local,
                )

            obj = self._cur_ns.get(node.id)
            if isinstance(obj, GlobalVar):
                sg = self._register_global(obj, self._cur_ns)
                return SGlobalRef(
                    ty=sg.ty,
                    span=sp,
                    name=sg.name,
                    extern=sg.extern,
                    thread_local=sg.thread_local,
                )

            raise SemaError(f'{sp.fmt()}: undeclared lvalue variable: {node.id!r}')

        if isinstance(node, ast.Attribute):
            if node.attr == 'deref':
                pv = self._build_expr(node.value)
                pt = pointee_st(pv.ty)
                if pt is None:
                    raise SemaError(f'{sp.fmt()}: .deref requires a pointer or ref, got {pv.ty!r}')
                return SDeref(ty=pt, span=sp, ptr=pv)

            base = self._build_expr(node.value)
            bty = strip_atomic_st(base.ty)
            if isinstance(bty, (PtrSType, RefSType)) and isinstance(bty.elem, StructSType):
                st = bty.elem
                via_ptr = True
            elif isinstance(bty, StructSType):
                st = bty
                via_ptr = False
            else:
                raise SemaError(f'{sp.fmt()}: cannot access field {node.attr!r} on non-struct type {bty!r}')

            off, fty = self._types.field_info(st, node.attr)
            return SField(ty=fty, span=sp, base=base, field=node.attr, offset=off, via_ptr=via_ptr)

        if isinstance(node, ast.Subscript):
            base = self._build_expr(node.value)
            idx = self._build_expr(node.slice)
            pt = pointee_st(base.ty)
            if pt is None:
                raise SemaError(f'{sp.fmt()}: cannot index non-pointer/array type {base.ty!r}')
            stride = self._types.size_of(pt)
            return SIndex(ty=pt, span=sp, base=base, index=idx, stride=stride)

        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'deref':
            pv = self._build_expr(node.args[0])
            pt = pointee_st(pv.ty)
            if pt is None:
                raise SemaError(f'{sp.fmt()}: deref() requires a pointer or ref')
            return SDeref(ty=pt, span=sp, ptr=pv)

        raise SemaError(f'{sp.fmt()}: expression is not assignable / addressable: {ast.dump(node)}')

    def _build_expr(self, node: ast.expr) -> SExpr:
        sp = span_of(node, self._cur_filename)

        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                return SConst(ty=S_BOOL, span=sp, value=node.value, cval=node.value)

            if isinstance(node.value, int):
                return SConst(ty=S_I64, span=sp, value=node.value, cval=node.value)

            if isinstance(node.value, float):
                return SConst(ty=S_F64, span=sp, value=node.value, cval=node.value)

            if node.value is None:
                return SConst(ty=S_VOID_PTR, span=sp, value=0, cval=0)

            if isinstance(node.value, str):
                return SCStr(ty=S_CSTR, span=sp, text=node.value)

            raise SemaError(f'{sp.fmt()}: unsupported constant: {node.value!r}')

        if isinstance(node, ast.Name):
            if node.id in self._const_locals:
                cv = self._const_locals[node.id]
                if isinstance(cv, bool):
                    return SConst(ty=S_BOOL, span=sp, value=cv, cval=cv)
                if isinstance(cv, float):
                    return SConst(ty=S_F64, span=sp, value=cv, cval=cv)
                return SConst(ty=S_I64, span=sp, value=int(cv), cval=int(cv))

            if node.id in self._locals or node.id in self._globals:
                return self._build_lval(node)

            if node.id in self._c_consts:
                v = self._c_consts[node.id]
                return SConst(ty=S_I64, span=sp, value=v, cval=v)

            obj = self._cur_ns.get(node.id)
            if isinstance(obj, GlobalVar):
                return self._build_lval(node)

            if isinstance(obj, bool):
                return SConst(ty=S_BOOL, span=sp, value=obj, cval=obj)

            if isinstance(obj, int):
                return SConst(ty=S_I64, span=sp, value=obj, cval=obj)

            if isinstance(obj, float):
                return SConst(ty=S_F64, span=sp, value=obj, cval=obj)

            if isinstance(obj, pytypes.FunctionType) and (fmeta := get_fn_meta(obj)) is not None:
                ir_name = fmeta.symbol_name or fmeta.fn.__name__
                if ir_name not in self._fn_sigs:
                    fdef, filename = get_cached_ast(fmeta.fn)
                    fns = _build_fn_ns(fmeta.fn)
                    self._enqueue_fn(
                        ir_name=ir_name,
                        fn_obj=fmeta.fn,
                        fdef=fdef,
                        filename=filename,
                        ns=fns,
                        type_env={},
                        meta=fmeta,
                        fn_spec={},
                        is_method=False,
                        is_raii_exit=False,
                        default_self_ty=None,
                    )
                sig = self._fn_sigs[ir_name][1]
                return SGlobalRef(ty=FnPtrSType(sig), span=sp, name=ir_name, extern=False, is_function=True)

            if isinstance(obj, ExternFn):
                sig = self._register_extern_fn(obj, self._cur_ns)
                self._extern_syms.add(obj.name)
                return SGlobalRef(ty=FnPtrSType(sig), span=sp, name=obj.name, extern=True, is_function=True)

            raise SemaError(f'{sp.fmt()}: undeclared identifier in llpy2: {node.id!r}')

        if isinstance(node, ast.Attribute):
            if (
                isinstance(node.value, ast.Name) and
                node.value.id not in self._locals and
                node.value.id not in self._globals
            ):
                mod_obj = self._cur_ns.get(node.value.id)
                if isinstance(mod_obj, pytypes.ModuleType) and hasattr(mod_obj, node.attr):
                    attr_val = getattr(mod_obj, node.attr)
                    if isinstance(attr_val, GlobalVar):
                        sg = self._register_global(attr_val, self._cur_ns)
                        return SGlobalRef(
                            ty=sg.ty,
                            span=sp,
                            name=sg.name,
                            extern=sg.extern,
                            thread_local=sg.thread_local,
                        )
                    if isinstance(attr_val, bool):
                        return SConst(ty=S_BOOL, span=sp, value=attr_val, cval=attr_val)
                    if isinstance(attr_val, int):
                        return SConst(ty=S_I64, span=sp, value=attr_val, cval=attr_val)
                    if isinstance(attr_val, float):
                        return SConst(ty=S_F64, span=sp, value=attr_val, cval=attr_val)

            return self._build_lval(node)

        if isinstance(node, ast.Subscript):
            return self._build_lval(node)

        if isinstance(node, ast.UnaryOp):
            return self._build_unary(node, sp)

        if isinstance(node, ast.BinOp):
            return self._build_binop(node, sp)

        if isinstance(node, ast.BoolOp):
            vals = tuple(self._build_expr(v) for v in node.values)
            return SBoolOp(ty=S_BOOL, span=sp, is_and=isinstance(node.op, ast.And), values=vals)

        if isinstance(node, ast.Compare):
            return self._build_compare(node, sp)

        if isinstance(node, ast.IfExp):
            return self._build_ifexp(node, sp)

        if isinstance(node, ast.Call):
            return self._build_call(node, sp)

        raise SemaError(f'{sp.fmt()}: unsupported Python expression in llpy2: {type(node).__name__}')

    def _build_unary(self, node: ast.UnaryOp, sp: SourceSpan) -> SExpr:
        v = self._build_expr(node.operand)
        vty = strip_atomic_st(v.ty)

        if isinstance(node.op, ast.UAdd):
            return v

        if isinstance(node.op, ast.USub):
            if isinstance(v.cval, (int, float)) and not isinstance(v.cval, bool):
                nc = -v.cval
                return SConst(ty=vty, span=sp, value=nc, cval=nc)
            return SUnary(ty=vty, span=sp, op=SUnaryOp.NEG, operand=v)

        if isinstance(node.op, ast.Invert):
            if isinstance(v.cval, int) and not isinstance(v.cval, bool):
                ic = ~v.cval
                return SConst(ty=vty, span=sp, value=ic, cval=ic)
            return SUnary(ty=vty, span=sp, op=SUnaryOp.BITNOT, operand=v)

        if isinstance(node.op, ast.Not):
            if v.cval is not None:
                b = not bool(v.cval)
                return SConst(ty=S_BOOL, span=sp, value=b, cval=b)
            return SUnary(ty=S_BOOL, span=sp, op=SUnaryOp.NOT, operand=v)

        raise SemaError(f'{sp.fmt()}: unsupported unary op: {type(node.op).__name__}')

    def _build_binop(self, node: ast.BinOp, sp: SourceSpan) -> SExpr:
        lhs = self._build_expr(node.left)
        rhs = self._build_expr(node.right)
        op = _binop_kind(node.op)
        lty = decay_st(lhs.ty)
        rty = decay_st(rhs.ty)

        if isinstance(lty, PtrSType) and op in (SBinOpKind.ADD, SBinOpKind.SUB) and is_int_st(rty):
            stride = 1 if isinstance(lty.elem, VoidSType) else self._types.size_of(lty.elem)
            return SBinOp(ty=lty, span=sp, op=op, lhs=lhs, rhs=rhs, ptr_stride=stride)

        if isinstance(lty, PtrSType) and isinstance(rty, PtrSType) and op is SBinOpKind.SUB:
            stride = 1 if isinstance(lty.elem, VoidSType) else self._types.size_of(lty.elem)
            return SBinOp(ty=S_I64, span=sp, op=op, lhs=lhs, rhs=rhs, ptr_diff_stride=stride)

        common_ty = self._types.common_arith_type(lty, rty)
        if lhs.cval is not None and rhs.cval is not None and is_int_st(common_ty):
            folded = _fold_int_binop(op, int(lhs.cval), int(rhs.cval))
            if folded is not None:
                return SConst(ty=common_ty, span=sp, value=folded, cval=folded)

        return SBinOp(ty=common_ty, span=sp, op=op, lhs=lhs, rhs=rhs)

    def _build_compare(self, node: ast.Compare, sp: SourceSpan) -> SExpr:
        operands: list[SExpr] = [self._build_expr(node.left)]
        ops: list[SCmpOp] = []
        common_tys: list[SType] = []

        all_const = operands[0].cval is not None
        const_ok = True

        for op_node, comp_node in zip(node.ops, node.comparators):
            right = self._build_expr(comp_node)
            cop = _cmp_op(op_node)
            left = operands[-1]
            lty = decay_st(left.ty)
            rty = decay_st(right.ty)
            if isinstance(lty, (PtrSType, RefSType)) or isinstance(rty, (PtrSType, RefSType)):
                cty: SType = lty if isinstance(lty, (PtrSType, RefSType)) else rty
            else:
                cty = self._types.common_arith_type(lty, rty)

            ops.append(cop)
            common_tys.append(cty)
            operands.append(right)

            if all_const and right.cval is not None:
                if not _fold_cmp(cop, check.not_none(left.cval), right.cval):
                    const_ok = False
            else:
                all_const = False

        if all_const:
            return SConst(ty=S_BOOL, span=sp, value=const_ok, cval=const_ok)

        return SCompare(
            ty=S_BOOL,
            span=sp,
            ops=tuple(ops),
            operands=tuple(operands),
            common_tys=tuple(common_tys),
        )

    def _build_ifexp(self, node: ast.IfExp, sp: SourceSpan) -> SExpr:
        cond = self._build_expr(node.test)
        if cond.cval is not None:
            return self._build_expr(node.body if bool(cond.cval) else node.orelse)

        tv = self._build_expr(node.body)
        fv = self._build_expr(node.orelse)
        res_ty = tv.ty
        if tv.ty != fv.ty and not isinstance(tv.ty, StructSType):
            if isinstance(tv.ty, (PtrSType, RefSType)):
                res_ty = tv.ty
            elif isinstance(fv.ty, (PtrSType, RefSType)):
                res_ty = fv.ty
            else:
                res_ty = self._types.common_arith_type(tv.ty, fv.ty)

        return SIfExp(ty=res_ty, span=sp, cond=cond, if_true=tv, if_false=fv)

    ##
    # Calls, methods, static methods, generic instantiation, and intrinsics.

    def _build_call(self, node: ast.Call, sp: SourceSpan) -> SExpr:
        # 1. Attribute call: `mod.fn(...)`, `Struct[T].static_method(...)`, or `obj.method(...)`.
        if isinstance(node.func, ast.Attribute):
            # 1a. Module-qualified call.
            if (
                isinstance(node.func.value, ast.Name) and
                node.func.value.id not in self._locals and
                node.func.value.id not in self._globals and
                isinstance(self._cur_ns.get(node.func.value.id), pytypes.ModuleType)
            ):
                return self._build_named_call(
                    node.func.attr,
                    node.args,
                    node.keywords,
                    sp,
                    mod=self._cur_ns[node.func.value.id],
                )

            # 1b. Static method call (`Arena.new(4096)`, `Vec[u64].with_capacity(16)`).
            static_target = self._try_resolve_static_method_target(node.func.value)
            if static_target is not None:
                return self._build_static_method_call(static_target, node.func.attr, node.args, sp)

            # 1b2. Enum variant constructor or static method (`Shape.CIRCLE(2.5)`, `Option[i64].some(42)`).
            enum_target = self._try_resolve_static_enum_target(node.func.value)
            if enum_target is not None:
                return self._build_enum_attr_call(enum_target, node.func.attr, node.args, sp)

            # 1c. Instance method call (`box.bump(...)`, `v.push(...)`, `a.alloc_slice(u64, 16)`).
            obj_expr = self._build_expr(node.func.value)
            return self._build_instance_method_call(obj_expr, node.func.attr, node.args, sp)

        # 2. Subscript call: `Vec[u64]()`, `swap[i64](a, b)`, or `Ptr[u64](x)`.
        if isinstance(node.func, ast.Subscript):
            # 2a. Explicit generic struct constructor (`Vec[u64]()`, `Slice[T](p, n)`).
            if (sp_spec := self._lookup_struct_spec_expr(node.func.value, self._cur_ns)) is not None:
                slice_elts = node.func.slice.elts if isinstance(node.func.slice, ast.Tuple) else [node.func.slice]
                targs = tuple(self._resolve_ann(el, self._cur_ns, self._cur_type_env) for el in slice_elts)
                inst = self._instantiate_struct(sp_spec, targs, self._cur_ns)
                return self._build_struct_init(inst, node.args, node.keywords, sp)

            # 2b. Explicit generic function call (`swap[i64](a, b)`).
            if (gfn := self._lookup_generic_fn_expr(node.func.value)) is not None:
                slice_elts = node.func.slice.elts if isinstance(node.func.slice, ast.Tuple) else [node.func.slice]
                targs = tuple(self._resolve_ann(el, self._cur_ns, self._cur_type_env) for el in slice_elts)
                return self._build_generic_fn_call(gfn, targs, node.args, sp)

            # 2c. Subscripted cast (`Ptr[u64](addr)`).
            dst_ty = self._resolve_ann(node.func, self._cur_ns, self._cur_type_env)
            val = self._build_expr(node.args[0])
            return self._make_cast(val, dst_ty, sp)

        if not isinstance(node.func, ast.Name):
            raise SemaError(f'{sp.fmt()}: unsupported call target in llpy2: {ast.dump(node.func)}')

        return self._build_named_call(node.func.id, node.args, node.keywords, sp, callee_node=node.func)

    def _try_resolve_static_method_target(self, node: ast.expr) -> InstantiatedStruct | None:
        if isinstance(node, ast.Name):
            if node.id in self._locals or node.id in self._globals:
                return None
            if (spec := self._lookup_struct_spec_expr(node, self._cur_ns)) is not None:
                if spec.type_params:
                    if all(tp in self._cur_type_env for tp in spec.type_params):
                        targs = tuple(self._cur_type_env[tp] for tp in spec.type_params)
                        return self._instantiate_struct(spec, targs, self._cur_ns)
                    raise SemaError(f'generic struct {spec.name!r} static method call needs explicit type arguments')
                return self._instantiate_struct(spec, (), self._cur_ns)
            return None

        if isinstance(node, ast.Subscript):
            if (spec := self._lookup_struct_spec_expr(node.value, self._cur_ns)) is not None:
                slice_elts = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
                targs = tuple(self._resolve_ann(el, self._cur_ns, self._cur_type_env) for el in slice_elts)
                return self._instantiate_struct(spec, targs, self._cur_ns)

        return None

    def _try_resolve_static_enum_target(self, node: ast.expr) -> InstantiatedEnum | None:
        if isinstance(node, ast.Name):
            if node.id in self._locals or node.id in self._globals:
                return None

            if (esp := self._lookup_enum_spec_expr(node, self._cur_ns)) is not None:
                if esp.type_params:
                    if all(tp in self._cur_type_env for tp in esp.type_params):
                        targs = tuple(self._cur_type_env[tp] for tp in esp.type_params)
                        return self._instantiate_enum(esp, targs, self._cur_ns)
                    raise SemaError(f'generic enum {esp.name!r} constructor/method needs explicit type arguments')
                return self._instantiate_enum(esp, (), self._cur_ns)

            return None

        if isinstance(node, ast.Subscript):
            if (esp := self._lookup_enum_spec_expr(node.value, self._cur_ns)) is not None:
                slice_elts = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
                targs = tuple(self._resolve_ann(el, self._cur_ns, self._cur_type_env) for el in slice_elts)
                return self._instantiate_enum(esp, targs, self._cur_ns)

        return None

    def _build_enum_attr_call(
            self,
            einst: InstantiatedEnum,
            attr_name: str,
            raw_args: list[ast.expr],
            sp: SourceSpan,
    ) -> SExpr:
        if (vspec := einst.variant_by_name(attr_name)) is not None:
            field_inits: list[SFieldInit] = [
                SFieldInit(
                    name='_tag',
                    offset=0,
                    ty=S_U32,
                    value=SConst(ty=S_U32, span=sp, value=vspec.tag, cval=vspec.tag),
                ),
            ]

            if vspec.is_unit:
                if raw_args:
                    raise SemaError(f'{sp.fmt()}: unit variant {einst.name}.{attr_name}() takes no arguments')
            else:
                if len(raw_args) != 1:
                    raise SemaError(
                        f'{sp.fmt()}: variant {einst.name}.{attr_name}() expects 1 payload argument, '
                        f'got {len(raw_args)}',
                    )
                pty = check.not_none(vspec.payload_ty)
                pval = self._build_expr(raw_args[0])
                field_inits.append(SFieldInit(
                    name=attr_name,
                    offset=vspec.payload_offset,
                    ty=pty,
                    value=pval,
                ))

            return SStructInit(
                ty=einst.stype,
                span=sp,
                struct_name=einst.name,
                field_inits=tuple(field_inits),
            )

        mfn = einst.spec.static_methods.get(attr_name)
        if not isinstance(mfn, pytypes.FunctionType):
            raise SemaError(f'{sp.fmt()}: enum {einst.name!r} has no variant or static method {attr_name!r}')

        fdef, filename = get_cached_ast(mfn)
        ns = _build_fn_ns(mfn)
        ns[einst.spec.name] = einst.spec.cls

        base_env = dict(einst.type_env)
        extra_tparams = tuple(tp for tp in extract_fn_type_params(fdef, ns) if tp not in base_env)
        tv_params = find_type_value_params(fdef, skip_first=False)

        call_env, rt_args, skip_names, tv_aliases = self._bind_call_generics(
            fdef=fdef,
            ns=ns,
            base_env=base_env,
            extra_tparams=extra_tparams,
            explicit_targs=(),
            tv_params=tv_params,
            raw_args=raw_args,
            param_offset=0,
            sp=sp,
        )

        extra_vals = tuple(call_env[tp] for tp in extra_tparams)
        ir_name = mangle_generic(f'{einst.name}__{attr_name}', extra_vals)
        sig = self._enqueue_fn(
            ir_name=ir_name,
            fn_obj=mfn,
            fdef=fdef,
            filename=filename,
            ns=ns,
            type_env=call_env,
            meta=FnMeta(
                fn=mfn,
                export=False,
                inline=True,
                borrows_from=get_borrows_from(mfn),
            ),
            fn_spec={},
            is_method=False,
            is_raii_exit=False,
            default_self_ty=None,
            skip_param_names=skip_names,
            type_param_aliases=tv_aliases,
        )
        entry = self._fn_sigs[ir_name]
        return SCall(
            ty=sig.ret,
            span=sp,
            callee_name=ir_name,
            args=tuple(rt_args),
            callee_sig=sig,
            is_extern=False,
            is_method=False,
            borrows_from=entry[5],
        )

    def _build_static_method_call(
            self,
            inst: InstantiatedStruct,
            method_name: str,
            raw_args: list[ast.expr],
            sp: SourceSpan,
    ) -> SCall:
        mfn = inst.spec.static_methods.get(method_name)
        if not isinstance(mfn, pytypes.FunctionType):
            raise SemaError(f'{sp.fmt()}: struct {inst.name!r} has no static method {method_name!r}')

        fdef, filename = get_cached_ast(mfn)
        ns = _build_fn_ns(mfn)
        ns[inst.spec.name] = inst.spec.cls

        base_env = dict(inst.type_env)
        extra_tparams = tuple(tp for tp in extract_fn_type_params(fdef, ns) if tp not in base_env)
        tv_params = find_type_value_params(fdef, skip_first=False)

        call_env, rt_args, skip_names, tv_aliases = self._bind_call_generics(
            fdef=fdef,
            ns=ns,
            base_env=base_env,
            extra_tparams=extra_tparams,
            explicit_targs=(),
            tv_params=tv_params,
            raw_args=raw_args,
            param_offset=0,
            sp=sp,
        )

        extra_vals = tuple(call_env[tp] for tp in extra_tparams)
        ir_name = mangle_generic(f'{inst.name}__{method_name}', extra_vals)
        sig = self._enqueue_fn(
            ir_name=ir_name,
            fn_obj=mfn,
            fdef=fdef,
            filename=filename,
            ns=ns,
            type_env=call_env,
            meta=FnMeta(
                fn=mfn,
                export=False,
                inline=True,
                borrows_from=get_borrows_from(mfn),
            ),
            fn_spec={},
            is_method=False,
            is_raii_exit=False,
            default_self_ty=None,
            skip_param_names=skip_names,
            type_param_aliases=tv_aliases,
        )
        entry = self._fn_sigs[ir_name]
        return SCall(
            ty=sig.ret,
            span=sp,
            callee_name=ir_name,
            args=tuple(rt_args),
            callee_sig=sig,
            is_extern=False,
            is_method=False,
            borrows_from=entry[5],
        )

    def _build_instance_method_call(
            self,
            obj_expr: SExpr,
            method_name: str,
            raw_args: list[ast.expr],
            sp: SourceSpan,
    ) -> SCall:
        oty = strip_atomic_st(obj_expr.ty)
        if isinstance(oty, (PtrSType, RefSType)) and isinstance(oty.elem, StructSType):
            st = oty.elem
            self_arg = obj_expr
        elif isinstance(oty, StructSType):
            st = oty
            self_arg = SAddrOf(ty=RefSType(st, is_mut=True), span=sp, target=obj_expr)
        else:
            raise SemaError(f'{sp.fmt()}: cannot call method {method_name!r} on non-struct type {oty!r}')

        inst = self._types.get_instantiated(st.name)
        if inst is not None:
            methods_map = inst.spec.methods
            spec_name = inst.spec.name
            spec_cls = inst.spec.cls
            inst_type_env = inst.type_env
        elif (einst := self._enums.lookup_enum(st.name)) is not None:
            methods_map = einst.spec.methods
            spec_name = einst.spec.name
            spec_cls = einst.spec.cls
            inst_type_env = einst.type_env
        else:
            raise SemaError(f'{sp.fmt()}: type {st.name!r} has no @ll.struct or @ll.enum definition')

        mfn = methods_map.get(method_name)
        if not isinstance(mfn, pytypes.FunctionType):
            raise SemaError(f'{sp.fmt()}: type {st.name!r} has no method {method_name!r}')

        fdef, filename = get_cached_ast(mfn)
        ns = _build_fn_ns(mfn)
        ns[spec_name] = spec_cls

        base_env = dict(inst_type_env)
        extra_tparams = tuple(tp for tp in extract_fn_type_params(fdef, ns) if tp not in base_env)
        tv_params = find_type_value_params(fdef, skip_first=True)

        if extra_tparams or tv_params:
            call_env, rt_args, skip_names, tv_aliases = self._bind_call_generics(
                fdef=fdef,
                ns=ns,
                base_env=base_env,
                extra_tparams=extra_tparams,
                explicit_targs=(),
                tv_params=tv_params,
                raw_args=raw_args,
                param_offset=1,
                sp=sp,
            )
            extra_vals = tuple(call_env[tp] for tp in extra_tparams)
            ir_name = mangle_generic(f'{st.name}__{method_name}', extra_vals)
            self._enqueue_fn(
                ir_name=ir_name,
                fn_obj=mfn,
                fdef=fdef,
                filename=filename,
                ns=ns,
                type_env=call_env,
                meta=FnMeta(
                    fn=mfn,
                    export=False,
                    inline=True,
                    borrows_from=get_borrows_from(mfn),
                    consumes_self=is_consume_method(mfn),
                ),
                fn_spec={},
                is_method=True,
                is_raii_exit=False,
                default_self_ty=RefSType(st, is_mut=False),
                skip_param_names=skip_names,
                type_param_aliases=tv_aliases,
            )
            all_args = (self_arg, *rt_args)
        else:
            ir_name = f'{st.name}__{method_name}'
            if ir_name not in self._fn_sigs:
                self._enqueue_fn(
                    ir_name=ir_name,
                    fn_obj=mfn,
                    fdef=fdef,
                    filename=filename,
                    ns=ns,
                    type_env=base_env,
                    meta=FnMeta(
                        fn=mfn,
                        export=False,
                        inline=True,
                        borrows_from=get_borrows_from(mfn),
                        consumes_self=is_consume_method(mfn),
                    ),
                    fn_spec={},
                    is_method=True,
                    is_raii_exit=(method_name == '__exit__'),
                    default_self_ty=RefSType(st, is_mut=False),
                )
            all_args = (self_arg, *(self._build_expr(a) for a in raw_args))

        ir_sym, sig, is_ext, consumes_self, mutates_self, borrows_from = self._fn_sigs[ir_name]
        if mutates_self and self._cur_is_method and self._root_var_name(obj_expr) == 'self':
            self._cur_mutates_self = True

        return SCall(
            ty=sig.ret,
            span=sp,
            callee_name=ir_sym,
            args=all_args,
            callee_sig=sig,
            is_extern=is_ext,
            is_method=True,
            consumes_self=consumes_self,
            mutates_self=mutates_self,
            borrows_from=borrows_from,
        )

    def _lookup_generic_fn_expr(self, node: ast.expr) -> pytypes.FunctionType | None:
        if isinstance(node, ast.Name):
            if node.id in self._fn_templates:
                return self._fn_templates[node.id]
            obj = self._cur_ns.get(node.id)
            if isinstance(obj, pytypes.FunctionType) and get_fn_meta(obj) is not None:
                return obj
        return None

    def _build_generic_fn_call(
            self,
            fn_obj: pytypes.FunctionType,
            explicit_targs: tuple[SType, ...],
            raw_args: list[ast.expr],
            sp: SourceSpan,
    ) -> SCall:
        meta = get_fn_meta(fn_obj) or FnMeta(fn=fn_obj)
        fdef, filename = get_cached_ast(fn_obj)
        ns = _build_fn_ns(fn_obj)
        tparams = extract_fn_type_params(fdef, ns)
        tv_params = find_type_value_params(fdef, skip_first=False)

        call_env, rt_args, skip_names, tv_aliases = self._bind_call_generics(
            fdef=fdef,
            ns=ns,
            base_env={},
            extra_tparams=tparams,
            explicit_targs=explicit_targs,
            tv_params=tv_params,
            raw_args=raw_args,
            param_offset=0,
            sp=sp,
        )
        tvals = tuple(call_env[tp] for tp in tparams)
        base_name = meta.symbol_name or fn_obj.__name__
        ir_name = mangle_generic(base_name, tvals)

        sig = self._enqueue_fn(
            ir_name=ir_name,
            fn_obj=fn_obj,
            fdef=fdef,
            filename=filename,
            ns=ns,
            type_env=call_env,
            meta=dc.replace(meta, export=False, inline=True),
            fn_spec={},
            is_method=False,
            is_raii_exit=False,
            default_self_ty=None,
            skip_param_names=skip_names,
            type_param_aliases=tv_aliases,
        )
        entry = self._fn_sigs[ir_name]
        return SCall(
            ty=sig.ret,
            span=sp,
            callee_name=ir_name,
            args=tuple(rt_args),
            callee_sig=sig,
            is_extern=False,
            borrows_from=entry[5],
        )

    def _bind_call_generics(
            self,
            *,
            fdef: ast.FunctionDef,
            ns: ta.Mapping[str, ta.Any],
            base_env: dict[str, SType],
            extra_tparams: tuple[str, ...],
            explicit_targs: tuple[SType, ...],
            tv_params: tuple[TypeArgParamInfo, ...],
            raw_args: list[ast.expr],
            param_offset: int,
            sp: SourceSpan,
    ) -> tuple[dict[str, SType], list[SExpr], frozenset[str], dict[str, SType]]:
        bindings = dict(base_env)

        if explicit_targs:
            if len(explicit_targs) != len(extra_tparams):
                raise SemaError(
                    f'{sp.fmt()}: {fdef.name!r} expects {len(extra_tparams)} type arg(s), got {len(explicit_targs)}',
                )
            bindings.update(zip(extra_tparams, explicit_targs))

        tv_by_call_idx = {tv.param_index - param_offset: tv for tv in tv_params}
        skip_names = frozenset(tv.param_name for tv in tv_params)
        tv_aliases: dict[str, SType] = {}

        rt_args: list[SExpr] = []
        rt_param_indices: list[int] = []
        for call_idx, arg_node in enumerate(raw_args):
            if call_idx in tv_by_call_idx:
                tv = tv_by_call_idx[call_idx]
                resolved = self._resolve_ann(arg_node, self._cur_ns, self._cur_type_env)
                bindings[tv.type_var_name] = resolved
                tv_aliases[tv.param_name] = resolved
            else:
                rt_args.append(self._build_expr(arg_node))
                rt_param_indices.append(call_idx + param_offset)

        # Infer any remaining unbound type parameters by unifying parameter patterns with runtime argument types.
        missing = [tp for tp in extra_tparams if tp not in bindings]
        if missing:
            for p_idx, arg_expr in zip(rt_param_indices, rt_args):
                if p_idx < len(fdef.args.args):
                    ann = fdef.args.args[p_idx].annotation
                    pat_ty = self._resolve_ann(ann, ns, bindings, allow_unresolved_tparams=True)
                    unify_stype(pat_ty, arg_expr.ty, bindings)

        still_missing = [tp for tp in extra_tparams if tp not in bindings]
        if still_missing:
            raise SemaError(f'{sp.fmt()}: could not infer type parameter(s) {still_missing} for {fdef.name!r}')

        return bindings, rt_args, skip_names, tv_aliases

    def _build_named_call(
            self,
            name: str,
            args: list[ast.expr],
            keywords: list[ast.keyword],
            sp: SourceSpan,
            *,
            mod: pytypes.ModuleType | None = None,
            callee_node: ast.expr | None = None,
    ) -> SExpr:
        # 1. Built-in scalar type casts (`i64(x)`, `u32(x)`, ...).
        if (sc := scalar_name_to_stype(name)) is not None and not isinstance(sc, VoidSType):
            return self._make_cast(self._build_expr(args[0]), sc, sp)

        # 2. Pluggable backend intrinsics (e.g. `x.llpy2.cpy` MIR macros).
        if name in self._intrinsics:
            ispec = self._intrinsics[name]
            n_const = ispec.num_const_args
            split = len(args) - n_const
            rt_args = tuple(self._build_expr(a) for a in (args[:split] if n_const else args))
            c_args = tuple(self._eval_const_int(a, self._cur_ns) for a in args[split:]) if n_const else ()
            return SIntrinsicCall(ty=ispec.ret_ty, span=sp, name=ispec.name, args=rt_args, const_args=c_args)

        # 3. Core built-in intrinsics (`addr_of`, `cast`, `sizeof`, `move`, `atomic_*`, ...).
        intr = self._try_build_intrinsic(name, args, sp)
        if intr is not None:
            return intr

        # 4. `@ll.struct` constructor call (both concrete `Point(1, 2)` and type-inferred `Slice(p, n)`!).
        obj = getattr(mod, name, None) if mod is not None else self._cur_ns.get(name)
        if (st_spec := get_struct_spec(obj)) is not None:
            if st_spec.type_params:
                inst = self._infer_generic_struct_ctor(st_spec, args, keywords, sp)
            else:
                inst = self._instantiate_struct(st_spec, (), self._cur_ns)
            return self._build_struct_init(inst, args, keywords, sp)

        # 5. Generic `@fn` call with type inference (`swap(a, b)`).
        if name in self._fn_templates:
            return self._build_generic_fn_call(self._fn_templates[name], (), args, sp)

        # 6. Registered `@fn` or explicit `ExternFn` call.
        if name in self._fn_sigs:
            ir_name, sig, is_ext, consumes_self, mutates_self, borrows_from = self._fn_sigs[name]
            if is_ext:
                self._extern_syms.add(ir_name)
            return SCall(
                ty=sig.ret,
                span=sp,
                callee_name=ir_name,
                args=tuple(self._build_expr(a) for a in args),
                callee_sig=sig,
                is_extern=is_ext,
                consumes_self=consumes_self,
                mutates_self=mutates_self,
                borrows_from=borrows_from,
            )

        # 7. Auto-discovered `@ll.fn` from globals/closure namespace!
        if isinstance(obj, pytypes.FunctionType) and get_fn_meta(obj) is not None:
            meta = check.not_none(get_fn_meta(obj))
            fdef, filename = get_cached_ast(obj)
            ns = _build_fn_ns(obj)
            if extract_fn_type_params(fdef, ns) or find_type_value_params(fdef):
                self._fn_templates[obj.__name__] = obj
                return self._build_generic_fn_call(obj, (), args, sp)
            ir_name = meta.symbol_name or obj.__name__
            self._enqueue_fn(
                ir_name=ir_name,
                fn_obj=obj,
                fdef=fdef,
                filename=filename,
                ns=ns,
                type_env={},
                meta=meta,
                fn_spec={},
                is_method=False,
                is_raii_exit=False,
                default_self_ty=None,
            )
            ir_sym, sig, is_ext, consumes_self, mutates_self, borrows_from = self._fn_sigs[ir_name]
            return SCall(
                ty=sig.ret,
                span=sp,
                callee_name=ir_sym,
                args=tuple(self._build_expr(a) for a in args),
                callee_sig=sig,
                is_extern=is_ext,
                consumes_self=consumes_self,
                mutates_self=mutates_self,
                borrows_from=borrows_from,
            )

        # 8. Auto-discovered `ExternFn`.
        if isinstance(obj, ExternFn):
            sig = self._register_extern_fn(obj, self._cur_ns)
            self._extern_syms.add(obj.name)
            return SCall(
                ty=sig.ret,
                span=sp,
                callee_name=obj.name,
                args=tuple(self._build_expr(a) for a in args),
                callee_sig=sig,
                is_extern=True,
            )

        # 9. C-header imported function.
        if name in self._c_funcs:
            sig = self._c_funcs[name]
            self._extern_syms.add(name)
            self._extern_sigs[name] = sig
            return SCall(
                ty=sig.ret,
                span=sp,
                callee_name=name,
                args=tuple(self._build_expr(a) for a in args),
                callee_sig=sig,
                is_extern=True,
            )

        # 10. Indirect call through a local/global `FnPtr`.
        if callee_node is not None and (name in self._locals or name in self._globals):
            fn_val = self._build_lval(callee_node)
            fty = strip_atomic_st(fn_val.ty)
            if isinstance(fty, FnPtrSType):
                return SIndirectCall(
                    ty=fty.sig.ret,
                    span=sp,
                    callee=fn_val,
                    args=tuple(self._build_expr(a) for a in args),
                    callee_sig=fty.sig,
                )

        raise SemaError(f'{sp.fmt()}: unknown call target in llpy2: {name!r}')

    def _infer_generic_struct_ctor(
            self,
            spec: StructSpec,
            args: list[ast.expr],
            keywords: list[ast.keyword],
            sp: SourceSpan,
    ) -> InstantiatedStruct:
        bindings: dict[str, SType] = {}
        ns = _struct_module_ns(spec)
        ns.update(self._cur_ns)

        # Pre-resolve provided arg expressions for unification.
        pos_exprs = [self._build_expr(a) for a in args]
        kw_exprs = {kw.arg: self._build_expr(kw.value) for kw in keywords if kw.arg is not None}

        for idx, arg_expr in enumerate(pos_exprs):
            if idx < len(spec.fields):
                pat = self._resolve_field_pattern(spec.fields[idx].type_expr, ns)
                unify_stype(pat, arg_expr.ty, bindings)

        fields_by_name = {f.name: f for f in spec.fields}
        for kname, arg_expr in kw_exprs.items():
            if kname in fields_by_name:
                pat = self._resolve_field_pattern(fields_by_name[kname].type_expr, ns)
                unify_stype(pat, arg_expr.ty, bindings)

        missing = [tp for tp in spec.type_params if tp not in bindings]
        if missing:
            raise SemaError(f'{sp.fmt()}: could not infer type parameter(s) {missing} for struct {spec.name!r}')

        targs = tuple(bindings[tp] for tp in spec.type_params)
        return self._instantiate_struct(spec, targs, self._cur_ns)

    def _resolve_field_pattern(self, type_expr: ta.Any, ns: ta.Mapping[str, ta.Any]) -> SType:
        if isinstance(type_expr, str):
            node = ast.parse(type_expr, mode='eval').body
            return self._resolve_ann(node, ns, {}, allow_unresolved_tparams=True)
        return self._resolve_descriptor(type_expr, ns, {})

    def _build_struct_init(
            self,
            inst: InstantiatedStruct,
            args: list[ast.expr],
            keywords: list[ast.keyword],
            sp: SourceSpan,
    ) -> SStructInit:
        fields_by_name = {fname: (off, fty) for fname, off, fty in inst.fields}
        inits: list[SFieldInit] = []

        for idx, arg in enumerate(args):
            if idx >= len(inst.spec.fields):
                raise SemaError(f'{sp.fmt()}: too many positional args to {inst.name}()')
            fname = inst.spec.fields[idx].name
            off, fty = fields_by_name[fname]
            inits.append(SFieldInit(name=fname, offset=off, ty=fty, value=self._build_expr(arg)))

        for kw in keywords:
            if kw.arg is None or kw.arg not in fields_by_name:
                raise SemaError(f'{sp.fmt()}: unknown field {kw.arg!r} in {inst.name}()')
            off, fty = fields_by_name[kw.arg]
            inits.append(SFieldInit(name=kw.arg, offset=off, ty=fty, value=self._build_expr(kw.value)))

        return SStructInit(
            ty=inst.stype,
            span=sp,
            struct_name=inst.name,
            field_inits=tuple(inits),
        )

    def _try_build_intrinsic(self, name: str, args: list[ast.expr], sp: SourceSpan) -> SExpr | None:
        if name == 'move':
            if len(args) != 1:
                raise SemaError(f'{sp.fmt()}: move() expects 1 argument')
            val = self._build_expr(args[0])
            return SMove(ty=val.ty, span=sp, target=val)

        if name == 'addr_of':
            lv = self._build_lval(args[0])
            return SAddrOf(ty=PtrSType(lv.ty), span=sp, target=lv)

        if name == 'deref':
            pv = self._build_expr(args[0])
            pt = pointee_st(pv.ty)
            if pt is None:
                raise SemaError(f'{sp.fmt()}: deref() requires a pointer or ref')
            return SDeref(ty=pt, span=sp, ptr=pv)

        if name == 'cast':
            dst_ty = self._resolve_ann(args[0], self._cur_ns, self._cur_type_env)
            val = self._build_expr(args[1])
            return self._make_cast(val, dst_ty, sp)

        if name == 'sizeof':
            sty = self._resolve_ann(args[0], self._cur_ns, self._cur_type_env)
            sz = self._types.size_of(sty)
            return SConst(ty=S_U64, span=sp, value=sz, cval=sz)

        if name == 'alignof':
            sty = self._resolve_ann(args[0], self._cur_ns, self._cur_type_env)
            al = self._types.align_of(sty)
            return SConst(ty=S_U64, span=sp, value=al, cval=al)

        if name == 'offsetof':
            sty = self._resolve_ann(args[0], self._cur_ns, self._cur_type_env)
            if not isinstance(sty, StructSType):
                raise SemaError(f'{sp.fmt()}: offsetof first arg must be a struct/union type')
            if not (isinstance(args[1], ast.Constant) and isinstance(args[1].value, str)):
                raise SemaError(f'{sp.fmt()}: offsetof second arg must be a field name string literal')
            off, _ = self._types.field_info(sty, args[1].value)
            return SConst(ty=S_U64, span=sp, value=off, cval=off)

        if name == 'cstr':
            if not (isinstance(args[0], ast.Constant) and isinstance(args[0].value, str)):
                raise SemaError(f'{sp.fmt()}: cstr() expects a string literal')
            return SCStr(ty=S_CSTR, span=sp, text=args[0].value)

        if name == 'stack_alloc':
            sz = self._eval_const_int(args[0], self._cur_ns)
            al = self._eval_const_int(args[1], self._cur_ns) if len(args) > 1 else 16
            return SStackAlloc(ty=S_VOID_PTR, span=sp, size=sz, align=al)

        if name == 'zero_init':
            zty = self._resolve_ann(args[0], self._cur_ns, self._cur_type_env)
            return SZeroInit(ty=zty, span=sp)

        if name in ('likely', 'unlikely'):
            v = self._build_expr(args[0])
            return self._make_cast(v, S_BOOL, sp)

        if name == 'atomic_fence':
            order = self._eval_mem_order(args[0]) if args else MemoryOrder.SEQ_CST
            return SAtomicOp(
                ty=S_VOID,
                span=sp,
                kind=SAtomicKind.FENCE,
                ptr=None,
                value=None,
                expected_ptr=None,
                order=order,
            )

        if name == 'atomic_load':
            pv = self._build_expr(args[0])
            pt = pointee_st(pv.ty)
            if pt is None:
                raise SemaError(f'{sp.fmt()}: atomic_load requires a pointer')
            vty = strip_atomic_st(pt)
            order = self._eval_mem_order(args[1]) if len(args) > 1 else MemoryOrder.SEQ_CST
            return SAtomicOp(
                ty=vty,
                span=sp,
                kind=SAtomicKind.LOAD,
                ptr=pv,
                value=None,
                expected_ptr=None,
                order=order,
            )

        if name == 'atomic_store':
            pv = self._build_expr(args[0])
            pt = pointee_st(pv.ty)
            if pt is None:
                raise SemaError(f'{sp.fmt()}: atomic_store requires a pointer')
            vv = self._build_expr(args[1])
            order = self._eval_mem_order(args[2]) if len(args) > 2 else MemoryOrder.SEQ_CST
            return SAtomicOp(
                ty=S_VOID,
                span=sp,
                kind=SAtomicKind.STORE,
                ptr=pv,
                value=vv,
                expected_ptr=None,
                order=order,
            )

        if name in ('atomic_fetch_add', 'atomic_fetch_sub', 'atomic_exchange'):
            kind = {
                'atomic_fetch_add': SAtomicKind.ADD,
                'atomic_fetch_sub': SAtomicKind.SUB,
                'atomic_exchange': SAtomicKind.XCHG,
            }[name]
            pv = self._build_expr(args[0])
            pt = pointee_st(pv.ty)
            if pt is None:
                raise SemaError(f'{sp.fmt()}: {name} requires a pointer')
            vty = strip_atomic_st(pt)
            vv = self._build_expr(args[1])
            order = self._eval_mem_order(args[2]) if len(args) > 2 else MemoryOrder.SEQ_CST
            return SAtomicOp(
                ty=vty,
                span=sp,
                kind=kind,
                ptr=pv,
                value=vv,
                expected_ptr=None,
                order=order,
            )

        if name == 'atomic_cas':
            pv = self._build_expr(args[0])
            expv = self._build_expr(args[1])
            pt = pointee_st(pv.ty)
            if pt is None:
                raise SemaError(f'{sp.fmt()}: atomic_cas requires a pointer')
            desv = self._build_expr(args[2])
            succ = self._eval_mem_order(args[3]) if len(args) > 3 else MemoryOrder.SEQ_CST
            fail = self._eval_mem_order(args[4]) if len(args) > 4 else MemoryOrder.SEQ_CST
            return SAtomicOp(
                ty=S_BOOL,
                span=sp,
                kind=SAtomicKind.CAS,
                ptr=pv,
                value=desv,
                expected_ptr=expv,
                order=succ,
                fail_order=fail,
            )

        return None

    def _eval_mem_order(self, node: ast.expr) -> MemoryOrder:
        if isinstance(node, ast.Name) and node.id in self._cur_ns:
            obj = self._cur_ns[node.id]
            if isinstance(obj, MemoryOrder):
                return obj

        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            mod_obj = self._cur_ns.get(node.value.id)
            if isinstance(mod_obj, pytypes.ModuleType):
                attr = getattr(mod_obj, node.attr, None)
                if isinstance(attr, MemoryOrder):
                    return attr

        return MemoryOrder.SEQ_CST

    def _make_cast(self, val: SExpr, dst_ty: SType, sp: SourceSpan) -> SExpr:
        to_bool = isinstance(dst_ty, ScalarSType) and dst_ty == S_BOOL
        cval = val.cval

        if cval is not None:
            if to_bool:
                return SConst(ty=S_BOOL, span=sp, value=bool(cval), cval=bool(cval))

            if isinstance(dst_ty, ScalarSType) and is_int_st(dst_ty):
                return SConst(ty=dst_ty, span=sp, value=int(cval), cval=int(cval))

            if isinstance(dst_ty, ScalarSType) and not is_int_st(dst_ty):
                return SConst(ty=dst_ty, span=sp, value=float(cval), cval=float(cval))

            if isinstance(dst_ty, PtrSType):
                return SConst(ty=dst_ty, span=sp, value=int(cval), is_addr=(int(cval) != 0), cval=int(cval))

        return SCast(ty=dst_ty, span=sp, value=val, to_bool=to_bool)

    ##
    # Post-pass: propagate inferred `mutates_self` onto calls to methods lowered later in the worklist.

    def _patch_mutates_calls(self, fn: SFn) -> SFn:
        return dc.replace(fn, body=self._patch_stmts(fn.body))

    def _patch_stmts(self, stmts: tuple[SStmt, ...]) -> tuple[SStmt, ...]:
        return tuple(self._patch_stmt(s) for s in stmts)

    def _patch_stmt(self, s: SStmt) -> SStmt:
        if isinstance(s, SExprStmt):
            return dc.replace(s, expr=self._patch_expr(s.expr))

        if isinstance(s, SVarDecl):
            return dc.replace(s, init=self._patch_expr(s.init) if s.init is not None else None)

        if isinstance(s, SAssign):
            return dc.replace(s, target=self._patch_expr(s.target), value=self._patch_expr(s.value))

        if isinstance(s, SAugAssign):
            return dc.replace(s, target=self._patch_expr(s.target), value=self._patch_expr(s.value))

        if isinstance(s, SReturn):
            return dc.replace(s, value=self._patch_expr(s.value) if s.value is not None else None)

        if isinstance(s, SIf):
            return dc.replace(
                s,
                cond=self._patch_expr(s.cond),
                body=self._patch_stmts(s.body),
                orelse=self._patch_stmts(s.orelse),
            )

        if isinstance(s, SWhile):
            return dc.replace(s, cond=self._patch_expr(s.cond), body=self._patch_stmts(s.body))

        if isinstance(s, SForRange):
            return dc.replace(
                s,
                start=self._patch_expr(s.start),
                stop=self._patch_expr(s.stop),
                step=self._patch_expr(s.step),
                body=self._patch_stmts(s.body),
            )

        if isinstance(s, SMatch):
            return dc.replace(
                s,
                subject=self._patch_expr(s.subject),
                cases=tuple(dc.replace(c, body=self._patch_stmts(c.body)) for c in s.cases),
                default_body=self._patch_stmts(s.default_body) if s.default_body is not None else None,
            )

        if isinstance(s, SEnumMatch):
            return dc.replace(
                s,
                subject=self._patch_expr(s.subject),
                arms=tuple(dc.replace(a, body=self._patch_stmts(a.body)) for a in s.arms),
                default_body=self._patch_stmts(s.default_body) if s.default_body is not None else None,
            )

        if isinstance(s, SWith):
            return dc.replace(
                s,
                items=tuple(dc.replace(it, guard_expr=self._patch_expr(it.guard_expr)) for it in s.items),
                body=self._patch_stmts(s.body),
            )

        return s

    def _patch_expr(self, e: SExpr) -> SExpr:
        if isinstance(e, SCall):
            patched_args = tuple(self._patch_expr(a) for a in e.args)
            mut = e.mutates_self
            if e.is_method and not mut and e.callee_name in self._defined_fns:
                mut = self._defined_fns[e.callee_name].mutates_self
            return dc.replace(e, args=patched_args, mutates_self=mut)

        if isinstance(e, SIndirectCall):
            return dc.replace(e, callee=self._patch_expr(e.callee), args=tuple(self._patch_expr(a) for a in e.args))

        if isinstance(e, SField):
            return dc.replace(e, base=self._patch_expr(e.base))

        if isinstance(e, SIndex):
            return dc.replace(e, base=self._patch_expr(e.base), index=self._patch_expr(e.index))

        if isinstance(e, SDeref):
            return dc.replace(e, ptr=self._patch_expr(e.ptr))

        if isinstance(e, SAddrOf):
            return dc.replace(e, target=self._patch_expr(e.target))

        if isinstance(e, SUnary):
            return dc.replace(e, operand=self._patch_expr(e.operand))

        if isinstance(e, SBinOp):
            return dc.replace(e, lhs=self._patch_expr(e.lhs), rhs=self._patch_expr(e.rhs))

        if isinstance(e, SBoolOp):
            return dc.replace(e, values=tuple(self._patch_expr(v) for v in e.values))

        if isinstance(e, SCompare):
            return dc.replace(e, operands=tuple(self._patch_expr(v) for v in e.operands))

        if isinstance(e, SIfExp):
            return dc.replace(
                e,
                cond=self._patch_expr(e.cond),
                if_true=self._patch_expr(e.if_true),
                if_false=self._patch_expr(e.if_false),
            )

        if isinstance(e, SStructInit):
            return dc.replace(
                e,
                field_inits=tuple(dc.replace(fi, value=self._patch_expr(fi.value)) for fi in e.field_inits),
            )

        if isinstance(e, SCast):
            return dc.replace(e, value=self._patch_expr(e.value))

        if isinstance(e, SAtomicOp):
            return dc.replace(
                e,
                ptr=self._patch_expr(e.ptr) if e.ptr is not None else None,
                value=self._patch_expr(e.value) if e.value is not None else None,
                expected_ptr=self._patch_expr(e.expected_ptr) if e.expected_ptr is not None else None,
            )

        if isinstance(e, SMove):
            return dc.replace(e, target=self._patch_expr(e.target))

        if isinstance(e, SIntrinsicCall):
            return dc.replace(e, args=tuple(self._patch_expr(a) for a in e.args))

        return e
