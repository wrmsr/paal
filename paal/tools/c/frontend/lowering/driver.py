"""Top-level `AstLowerer` composing decomposed declaration, initializer, statement, and expression lowerers."""
from ...configs import SymbolVisibility
from ...errors import LowerError
from ...ir import IrModule
from ...parsing import DeclGroup
from ...parsing import FuncDefNode
from ...parsing import StaticAssertNode
from ...parsing import TopLevelAsmNode
from ...parsing import TranslationUnit
from ...targets import TargetSpec
from .decls import DeclLowerer
from .exprs import ExprLowerer
from .inits import InitLowerer
from .state import LoweringState
from .stmts import StmtLowerer


##


class AstLowerer:
    """Lowers a native `TranslationUnit` AST into a typed, verifiable `IrModule`."""

    def __init__(
            self,
            *,
            target: TargetSpec,
            debug_info: bool = False,
            default_visibility: SymbolVisibility = SymbolVisibility.DEFAULT,
            expand_libc_builtins: bool = True,
            disabled_builtins: frozenset[str] = frozenset(),
    ) -> None:
        super().__init__()

        self._s = LoweringState(
            target=target,
            debug_info=debug_info,
            default_visibility=default_visibility,
            expand_libc_builtins=expand_libc_builtins,
            disabled_builtins=disabled_builtins,
        )

        # Compose collaborators cleanly via late-bound callbacks (zero god-object inheritance or cycles).
        inits: InitLowerer
        exprs: ExprLowerer
        stmts: StmtLowerer
        decls: DeclLowerer

        inits = InitLowerer(
            self._s,
            lower_expr=lambda e: exprs.lower_expr(e),
            store_lvalue=lambda lv, v: exprs.store_lvalue(lv, v),
            select_generic=lambda g: exprs.select_generic(g),
        )
        exprs = ExprLowerer(
            self._s,
            emit_local_init=lambda a, t, i: inits.emit_local_init(a, t, i),
            infer_array_length=lambda ty, init: inits.infer_array_length(ty, init),
            emit_static_compound_lit=lambda ty, init: inits.emit_static_compound_lit(ty, init),
            lower_stmt=lambda st: stmts.lower_item(st),
        )
        stmts = StmtLowerer(
            self._s,
            lower_expr=exprs.lower_expr,
            lower_lvalue=exprs.lower_lvalue,
            store_lvalue=exprs.store_lvalue,
            lower_local_decl=lambda dg: decls.lower_local_decl_group(dg),
            lower_static_assert=lambda sa: decls.lower_static_assert(sa),
        )
        decls = DeclLowerer(
            self._s,
            inits=inits,
            lower_compound=stmts.lower_compound,
            lower_expr=exprs.lower_expr,
            infer_expr_type=exprs.infer_expr_type,
        )

        self._s.const_eval.set_infer_expr_type(exprs.infer_expr_type)
        self._s.const_eval.set_select_generic(exprs.select_generic)
        self._s.type_resolver.set_infer_expr_type(exprs.infer_expr_type)
        self._decls = decls

    def lower(self, tu: TranslationUnit, *, module_name: str | None = None) -> IrModule:
        self._s.source_filename = module_name or tu.filename
        for decl in tu.decls:
            if isinstance(decl, DeclGroup):
                self._decls.lower_global_decl_group(decl)
            elif isinstance(decl, FuncDefNode):
                self._decls.lower_func_def(decl)
            elif isinstance(decl, StaticAssertNode):
                self._decls.lower_static_assert(decl)
            elif isinstance(decl, TopLevelAsmNode):
                self._decls.lower_top_level_asm(decl)
            else:
                raise LowerError(f'unsupported top-level AST node: {type(decl).__name__}')

        self._decls.finalize_tentative_globals()

        externs = frozenset(self._s.declared_externs - self._s.defined_symbols)
        weak_externs = frozenset(self._s.weak_externs - self._s.defined_symbols)
        return IrModule(
            name=module_name or tu.filename,
            target=self._s.target,
            typedefs=self._s.typeconv.typedefs(),
            globals_=tuple(self._s.globals_list),
            functions=tuple(self._s.functions),
            extern_symbols=externs,
            weak_extern_symbols=weak_externs,
        )
