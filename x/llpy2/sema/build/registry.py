"""
Module declaration registry, monomorphization worklist, and per-function build scope for `x.llpy2.sema.build`.
"""
import ast
import types as pytypes
import typing as ta

from paal.tools.c.types import RecordRefType
from paal.utils import dataclasses as dc

from ...cimport import CHeaderModule
from ...decls import ExternFn
from ...decls import FnMeta
from ...decls import GlobalVar
from ...decls import get_borrows_from
from ...decls import get_raises
from ...decls import is_consume_method
from ...errors import SemaError
from ..astcache import AstSourceCache
from ..enums import InstantiatedEnum
from ..generics import extract_fn_type_params
from ..generics import find_type_value_params
from ..nodes import SDeref
from ..nodes import SExpr
from ..nodes import SField
from ..nodes import SFn
from ..nodes import SGlobal
from ..nodes import SIndex
from ..nodes import SIntrinsicSpec
from ..nodes import SVar
from ..types import InstantiatedStruct
from ..types import RefSType
from ..types import SemaTypeSystem
from ..types import SFuncSig
from ..types import SType
from ..types import is_borrow_carrying_st
from ..types import is_region_st
from ..unions import InstantiatedSum
from ..unions import SumTypeRegistry
from .typeann import TypeAnnotationResolver
from .typeann import build_fn_ns


##
# Typed worklist, signature, and active-function scope records.


@dc.dataclass(frozen=True, slots=True)
class FnSigEntry:
    ir_name: str
    sig: SFuncSig
    is_extern: bool
    consumes_self: bool = False
    mutates_self: bool = False
    borrows_from: tuple[int, ...] = ()
    cc: str = 'default'


@dc.dataclass(frozen=True, slots=True)
class FnWorkItem:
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


def root_var_name(expr: SExpr) -> str | None:
    if isinstance(expr, SVar):
        return expr.name

    if isinstance(expr, (SField, SIndex)):
        return root_var_name(expr.base)

    if isinstance(expr, SDeref):
        return root_var_name(expr.ptr)

    return None


@dc.dataclass(slots=True)
class FunctionScope:
    """Explicit per-function lowering state passed through statement, expression, and call builders."""

    ns: dict[str, ta.Any]
    type_env: dict[str, SType]
    filename: str
    ret_ty: SType
    is_method: bool
    mutates_self: bool
    locals: dict[str, SType]
    const_locals: dict[str, int | float | bool]
    raises: tuple[SType, ...] = ()
    caught_errors: list[frozenset[SType] | None] = dc.field(default_factory=list)
    active_except_ty: SType | None = None
    narrowed: dict[str, tuple[SType, ...]] = dc.field(default_factory=dict)

    def note_mutation(self, lval: SExpr) -> None:
        if not self.is_method:
            return

        if root_var_name(lval) == 'self':
            self.mutates_self = True

    def can_raise(self, err_ty: SType) -> bool:
        for caught in self.caught_errors:
            if caught is None or err_ty in caught:
                return True
        return err_ty in self.raises


##
# C header extraction helper.


def load_cheader_tables(
        cheaders: ta.Sequence[CHeaderModule],
        types: SemaTypeSystem,
) -> tuple[dict[str, SFuncSig], dict[str, int]]:
    """Register C record tags/typedefs into `types` and extract C function signatures and integer constants."""

    c_funcs: dict[str, SFuncSig] = {}
    c_consts: dict[str, int] = {}

    for ch in cheaders:
        if ch.records is not types.records:
            raise SemaError('multiple CHeaderModules with distinct RecordRegistries are not yet merged')

        for tname, ref in ch.struct_tags.items():
            types.register_c_record(tname, ref)

        for td_name, td_ty in ch.typedefs.items():
            if isinstance(td_ty, RecordRefType):
                types.register_c_record(td_name, td_ty)

        for fname, ftype in ch.functions.items():
            c_funcs[fname] = types.sig_from_func_type(ftype)

        c_consts.update(ch.constants)

    return c_funcs, c_consts


##
# Module symbol & monomorphization worklist registry.


class ModuleRegistry:
    """Owns module globals, externs, function signatures, generic templates, and the monomorphization worklist."""

    def __init__(
            self,
            *,
            types: SemaTypeSystem,
            sums: SumTypeRegistry,
            type_ann: TypeAnnotationResolver,
            ast_cache: AstSourceCache,
            c_funcs: ta.Mapping[str, SFuncSig] = (),  # type: ignore[assignment]
            c_consts: ta.Mapping[str, int] = (),  # type: ignore[assignment]
            intrinsics: ta.Mapping[str, SIntrinsicSpec] = (),  # type: ignore[assignment]
    ) -> None:
        super().__init__()

        self._types = types
        self._sums = sums
        self._type_ann = type_ann
        self._ast_cache = ast_cache
        self._c_funcs: dict[str, SFuncSig] = dict(c_funcs) if c_funcs else {}
        self._c_consts: dict[str, int] = dict(c_consts) if c_consts else {}
        self._intrinsics: dict[str, SIntrinsicSpec] = dict(intrinsics) if intrinsics else {}

        self._globals: dict[str, SGlobal] = {}
        self._globals_order: list[str] = []
        self._extern_sigs: dict[str, SFuncSig] = {}
        self._extern_syms: set[str] = set()
        self._defined_fns: dict[str, SFn] = {}
        self._defined_order: list[str] = []
        self._fn_sigs: dict[str, FnSigEntry] = {}
        self._fn_templates: dict[str, pytypes.FunctionType] = {}
        self._enqueued_fns: set[str] = set()
        self._worklist: list[FnWorkItem] = []

    @property
    def c_funcs(self) -> ta.Mapping[str, SFuncSig]:
        return self._c_funcs

    @property
    def c_consts(self) -> ta.Mapping[str, int]:
        return self._c_consts

    @property
    def intrinsics(self) -> ta.Mapping[str, SIntrinsicSpec]:
        return self._intrinsics

    @property
    def globals_map(self) -> ta.Mapping[str, SGlobal]:
        return self._globals

    @property
    def fn_sigs(self) -> ta.Mapping[str, FnSigEntry]:
        return self._fn_sigs

    @property
    def fn_templates(self) -> ta.Mapping[str, pytypes.FunctionType]:
        return self._fn_templates

    @property
    def defined_fns(self) -> ta.Mapping[str, SFn]:
        return self._defined_fns

    @property
    def defined_order(self) -> ta.Sequence[str]:
        return self._defined_order

    @property
    def worklist(self) -> ta.Sequence[FnWorkItem]:
        return self._worklist

    @property
    def extern_sigs(self) -> ta.Mapping[str, SFuncSig]:
        return self._extern_sigs

    def ordered_globals(self) -> tuple[SGlobal, ...]:
        return tuple(self._globals[k] for k in self._globals_order)

    def extern_only_symbols(self) -> frozenset[str]:
        return frozenset(self._extern_syms - set(self._defined_fns))

    def mark_extern_symbol(self, name: str, sig: SFuncSig | None = None) -> None:
        self._extern_syms.add(name)
        if sig is not None:
            self._extern_sigs[name] = sig

    def register_fn_template(self, name: str, fn_obj: pytypes.FunctionType) -> None:
        self._fn_templates[name] = fn_obj

    def record_defined_fn(self, sfn: SFn) -> None:
        self._defined_fns[sfn.name] = sfn
        self._defined_order.append(sfn.name)

        if sfn.is_method and sfn.mutates_self:
            old = self._fn_sigs.get(sfn.name)
            if old is not None and not old.mutates_self:
                self._fn_sigs[sfn.name] = dc.replace(old, mutates_self=True)

    def register_global(self, gv: GlobalVar, ns: ta.Mapping[str, ta.Any]) -> SGlobal:
        existing = self._globals.get(gv.name)
        if existing is not None:
            return existing

        sty = self._type_ann.resolve_descriptor(gv.type_expr, ns, {})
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

    def register_extern_fn(self, ext: ExternFn, ns: ta.Mapping[str, ta.Any]) -> SFuncSig:
        existing = self._fn_sigs.get(ext.name)
        if existing is not None:
            return existing.sig

        params = tuple((None, self._type_ann.resolve_descriptor(p, ns, {})) for p in ext.params)
        ret = self._type_ann.resolve_descriptor(ext.ret, ns, {})
        sig = SFuncSig(params=params, ret=ret, vararg=ext.vararg)
        self._extern_sigs[ext.name] = sig
        self._fn_sigs[ext.name] = FnSigEntry(ir_name=ext.name, sig=sig, is_extern=True, cc=ext.cc)
        return sig

    def enqueue_fn(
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
            return self._fn_sigs[ir_name].sig

        spec_names = set(fn_spec) | set(skip_param_names)
        ret_ty = self._type_ann.resolve_ann(fdef.returns, ns, type_env, const_locals=fn_spec)
        args_list = fdef.args.args[:1] if is_raii_exit else fdef.args.args

        params: list[tuple[str | None, SType]] = []
        self_is_mut = False

        for idx, arg in enumerate(args_list):
            if arg.arg in spec_names:
                continue

            if arg.annotation is None and idx == 0 and arg.arg == 'self' and default_self_ty is not None:
                pty = default_self_ty
            else:
                pty = self._type_ann.resolve_ann(arg.annotation, ns, type_env, const_locals=fn_spec)

            if idx == 0 and is_method and isinstance(pty, RefSType) and pty.is_mut:
                self_is_mut = True

            params.append((arg.arg, pty))

        raw_raises = meta.raises or get_raises(fn_obj)
        resolved_raises: tuple[SType, ...] = ()
        if raw_raises:
            r_tys = [self._type_ann.resolve_descriptor(r, ns, type_env) for r in raw_raises]
            resolved_raises = self._sums.canonicalize_error_types(r_tys)
            if ir_name == 'main':
                raise SemaError('main() cannot declare `raises`; catch errors with `try/except` inside main()')

        sig = SFuncSig(params=tuple(params), ret=ret_ty, vararg=False, raises=resolved_raises)
        borrows_from = self.compute_borrows_from(
            sig=sig,
            explicit=meta.borrows_from or get_borrows_from(fn_obj),
            is_method=is_method,
        )
        consumes_self = meta.consumes_self or is_consume_method(fn_obj)

        sig_entry = FnSigEntry(
            ir_name=ir_name,
            sig=sig,
            is_extern=False,
            consumes_self=consumes_self,
            mutates_self=self_is_mut,
            borrows_from=borrows_from,
        )
        self._fn_sigs[ir_name] = sig_entry
        if not is_method and not type_env and fn_obj.__name__ not in self._fn_sigs:
            self._fn_sigs[fn_obj.__name__] = sig_entry

        if ir_name not in self._enqueued_fns:
            self._enqueued_fns.add(ir_name)
            self._worklist.append(FnWorkItem(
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

    def compute_borrows_from(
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

    def on_sum_instantiated(self, inst: InstantiatedSum) -> None:
        """Register structural sum type in `SemaTypeSystem` so fields & ownership queries recognize it."""

        variant_tys = tuple(v.ty for v in inst.variants)
        self._types.register_sum_stype(inst.stype, variant_tys)

    def on_enum_instantiated(self, inst: InstantiatedEnum) -> None:
        """Register enum stype and auto-enqueue RAII hooks on a freshly instantiated enum."""

        payload_tys = tuple(v.payload_ty for v in inst.variants if v.payload_ty is not None)
        self._types.register_enum_stype(inst.stype, payload_tys)

        self_ty: SType = RefSType(inst.stype, is_mut=False)
        for mname in ('__enter__', '__exit__'):
            mfn = inst.spec.methods.get(mname)
            if not isinstance(mfn, pytypes.FunctionType):
                continue

            fdef, filename = self._ast_cache.get(mfn)
            ns = build_fn_ns(mfn)
            ns[inst.spec.name] = inst.spec.cls

            self.enqueue_fn(
                ir_name=f'{inst.name}__{mname}',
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
                    raises=get_raises(mfn),
                ),
                fn_spec={},
                is_method=True,
                is_raii_exit=(mname == '__exit__'),
                default_self_ty=self_ty,
            )

    def on_struct_instantiated(self, inst: InstantiatedStruct) -> None:
        """Auto-enqueue non-generic methods on a freshly instantiated concrete struct."""

        self_ty: SType = RefSType(inst.stype, is_mut=False)
        for mname, mfn in inst.spec.methods.items():
            if not isinstance(mfn, pytypes.FunctionType):
                continue

            fdef, filename = self._ast_cache.get(mfn)
            ns = build_fn_ns(mfn)
            ns[inst.spec.name] = inst.spec.cls

            extra_tparams = [tp for tp in extract_fn_type_params(fdef, ns) if tp not in inst.type_env]
            if extra_tparams or find_type_value_params(fdef, skip_first=True):
                continue

            self.enqueue_fn(
                ir_name=f'{inst.name}__{mname}',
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
                    raises=get_raises(mfn),
                ),
                fn_spec={},
                is_method=True,
                is_raii_exit=(mname == '__exit__'),
                default_self_ty=self_ty,
            )
