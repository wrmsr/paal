"""Declaration and function-definition lowering for `paal.tools.c.frontend.lowering`."""
import typing as ta

from .....utils import check
from .....utils import dataclasses as dc
from ...configs import SymbolVisibility
from ...errors import LowerError
from ...errors import TypeCheckError
from ...ir import IR_I64
from ...ir import IR_PTR
from ...ir import AggType
from ...ir import BinOp
from ...ir import BinOpKind
from ...ir import Blit
from ...ir import DataItem
from ...ir import DataZero
from ...ir import DynAlloca
from ...ir import IntConst
from ...ir import IrGlobal
from ...ir import IrParam
from ...ir import Linkage
from ...ir import Load
from ...ir import Reg
from ...ir import ScalarType
from ...ir import Store
from ...ir import Switch
from ...ir import Unreachable
from ...parsing import ArrayDeclarator
from ...parsing import BuiltinTypeSpec
from ...parsing import CaseStmt
from ...parsing import CompoundStmt
from ...parsing import DeclGroup
from ...parsing import DeclSpecs
from ...parsing import DefaultStmt
from ...parsing import DoWhileStmt
from ...parsing import ExprNode
from ...parsing import ForStmt
from ...parsing import FuncDeclarator
from ...parsing import FuncDefNode
from ...parsing import GnuAttr
from ...parsing import IdentDeclarator
from ...parsing import IdentExpr
from ...parsing import IfStmt
from ...parsing import InitDeclarator
from ...parsing import LabelStmt
from ...parsing import PtrDeclarator
from ...parsing import StaticAssertNode
from ...parsing import SwitchStmt
from ...parsing import TopLevelAsmNode
from ...parsing import WhileStmt
from ...parsing import declarator_name
from ...types import C_LONG
from ...types import ArrayType
from ...types import CType
from ...types import FuncParamType
from ...types import FuncType
from ...types import PtrType
from ...types import RecordRefType
from ...types import decay_type
from ...types import is_atomic_type
from ...types import is_const_type
from ...types import is_volatile_type
from ...types import make_atomic
from ...types import make_const
from ...types import make_volatile
from ...types import strip_quals
from ..builder import FunctionIrBuilder
from ..scopes import Scope
from ..scopes import SymbolEntry
from ..scopes import SymKind
from .inits import InitLowerer
from .state import LoweringState
from .state import TentativeGlobal
from .state import TypedVal


##


def _is_readonly_object(ty: CType, quals: ta.Sequence[str], *, is_tls: bool) -> bool:
    """True iff the declared object itself (not merely its pointee) is `const` and eligible for `.rodata`."""

    if is_tls or 'volatile' in quals:
        return False
    cur = ty
    while isinstance(cur, ArrayType):
        cur = cur.elem
    if is_atomic_type(cur) or is_volatile_type(cur):
        return False
    if isinstance(cur, PtrType):
        return cur.is_const
    return is_const_type(cur) or 'const' in quals


def _attr_str_arg(attrs: ta.Sequence[GnuAttr], name: str) -> str | None:
    for a in attrs:
        if a.name == name and a.args and isinstance(a.args[0], str):
            raw = a.args[0]
            if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
                return raw[1:-1]
            return raw
    return None


def _resolve_asm_label(asm_label: str, symbol_prefix: str) -> str:
    """
    Convert a C `asm("label")` assembler symbol name into the unprefixed QBE/C-IR symbol name.

    GCC/Clang `asm("...")` specifies the verbatim assembler symbol name (bypassing `__USER_LABEL_PREFIX__`).
    Because QBE unconditionally prepends `target.assym` (`_` on Darwin) to unquoted symbol names, strip one
    leading `symbol_prefix` when present, or quote the raw name so QBE emits it verbatim without prefixing.
    """

    raw = asm_label.removeprefix('\x01')
    if symbol_prefix and raw.startswith(symbol_prefix):
        return raw[len(symbol_prefix):]
    if symbol_prefix:
        return f'"{raw}"'
    return raw


def _extract_visibility(attrs: ta.Sequence[GnuAttr]) -> SymbolVisibility | None:
    raw = _attr_str_arg(attrs, 'visibility') or _attr_str_arg(attrs, '__visibility__')
    if raw is None:
        return None
    if raw in ('default', 'protected'):
        return SymbolVisibility.DEFAULT
    if raw in ('hidden', 'internal'):
        return SymbolVisibility.HIDDEN
    return None


def _collect_declarator_attrs(decl: ta.Any) -> tuple[GnuAttr, ...]:
    """Collect any GNU attributes attached to pointer declarators (e.g. `char * __attribute__((cleanup(f))) p`)."""

    out: list[GnuAttr] = []
    cur = decl
    while cur is not None:
        if isinstance(cur, PtrDeclarator) and cur.attrs:
            out.extend(cur.attrs)
        cur = getattr(cur, 'inner', None)
    return tuple(out)


def _prescan_labels(node: ta.Any, path: tuple[int, ...], out: dict[str, tuple[int, ...]]) -> None:
    """Pre-scan a function body's statement tree to map each `label:` name to its enclosing scope-id path."""

    if node is None:
        return

    if isinstance(node, CompoundStmt):
        sub_path = (*path, id(node))
        for item in node.items:
            _prescan_labels(item, sub_path, out)
        return

    if isinstance(node, ForStmt):
        sub_path = (*path, id(node))
        _prescan_labels(node.body, sub_path, out)
        return

    if isinstance(node, LabelStmt):
        out[node.name] = path
        _prescan_labels(node.stmt, path, out)
        return

    if isinstance(node, IfStmt):
        _prescan_labels(node.then_body, path, out)
        _prescan_labels(node.else_body, path, out)
        return

    if isinstance(node, (WhileStmt, DoWhileStmt, SwitchStmt)):
        _prescan_labels(node.body, path, out)
        return

    if isinstance(node, (CaseStmt, DefaultStmt)):
        _prescan_labels(node.stmt, path, out)
        return


class DeclLowerer:
    """Lowers top-level declarations, function definitions (incl. K&R), static asserts, and local variables."""

    def __init__(
            self,
            state: LoweringState,
            *,
            inits: InitLowerer,
            lower_compound: ta.Callable[[CompoundStmt, bool], None],
            lower_expr: ta.Callable[[ExprNode], TypedVal],
            infer_expr_type: ta.Callable[[ExprNode], CType],
    ) -> None:
        super().__init__()

        self._s = state
        self._inits = inits
        self._lower_compound = lower_compound
        self._lower_expr = lower_expr
        self._infer_expr_type = infer_expr_type

    def _is_auto_type_specs(self, specs: DeclSpecs) -> bool:
        return (
            len(specs.type_specs) == 1 and
            isinstance(specs.type_specs[0], BuiltinTypeSpec) and
            specs.type_specs[0].name == '__auto_type'
        )

    def _resolve_auto_base_type(self, specs: DeclSpecs, item: InitDeclarator) -> CType:
        if item.init is None or not isinstance(item.init, ExprNode):
            raise TypeCheckError('__auto_type requires an expression initializer', location=item.span.to_location())
        ty = strip_quals(decay_type(self._infer_expr_type(item.init)))
        if 'const' in specs.quals:
            ty = make_const(ty)
        if 'volatile' in specs.quals:
            ty = make_volatile(ty)
        if '_Atomic' in specs.quals:
            ty = make_atomic(ty)
        return ty

    def lower_static_assert(self, node: StaticAssertNode) -> None:
        if self._s.const_eval.eval_int(node.cond) == 0:
            msg = node.message or 'static assertion failed'
            raise TypeCheckError(f'_Static_assert failed: {msg}', location=node.span.to_location())

    def lower_top_level_asm(self, node: TopLevelAsmNode) -> None:
        # Top-level empty/comment asm directives are ignored cleanly; non-empty ones fail closed only when needed.
        if node.template.strip('" \t\n'):
            raise LowerError(f'unsupported top-level inline asm: {node.template!r}', location=node.span.to_location())

    def lower_global_decl_group(self, group: DeclGroup) -> None:
        specs = group.specs
        is_auto_type = self._is_auto_type_specs(specs)
        base_ty: CType | None = (
            None
            if is_auto_type
            else self._s.type_resolver.resolve_specs(specs, standalone_decl=not group.declarators)
        )
        if not group.declarators:
            return

        storage = set(specs.storage)
        is_typedef = 'typedef' in storage
        is_extern = 'extern' in storage
        is_static = 'static' in storage
        is_tls = '_Thread_local' in storage
        is_inline = 'inline' in specs.func_specs

        for item in group.declarators:
            eff_base = self._resolve_auto_base_type(specs, item) if is_auto_type else check.not_none(base_ty)
            ty = self._s.type_resolver.apply_declarator(eff_base, item.declarator)
            c_name = declarator_name(item.declarator)
            if not c_name:
                continue

            if is_typedef:
                self._s.scopes.define_typedef(c_name, ty)
                continue

            all_attrs = (*specs.attrs, *item.attrs, *_collect_declarator_attrs(item.declarator))
            is_weak = any(a.name == 'weak' for a in all_attrs)
            section = _attr_str_arg(all_attrs, 'section')
            explicit_vis = _extract_visibility(all_attrs)
            ir_name = (
                _resolve_asm_label(item.asm_label, self._s.target.symbol_prefix)
                if item.asm_label
                else c_name
            )

            if isinstance(ty, FuncType):
                existing_fn = self._s.scopes.lookup_symbol(c_name)
                eff_static = is_static or (existing_fn is not None and existing_fn.is_static)
                if not item.asm_label and existing_fn is not None and existing_fn.ir_name:
                    ir_name = existing_fn.ir_name
                if explicit_vis is not None:
                    self._record_visibility(ir_name, explicit_vis)
                is_ctor, ctor_prio, is_dtor, dtor_prio = self._extract_ctor_dtor(all_attrs)
                if is_ctor:
                    self._record_ctor_dtor(self._s.func_ctor_prio, ir_name, ctor_prio, is_ctor=True)
                if is_dtor:
                    self._record_ctor_dtor(self._s.func_dtor_prio, ir_name, dtor_prio, is_ctor=False)
                is_noreturn = (
                    '_Noreturn' in specs.func_specs or
                    any(a.name in ('noreturn', '__noreturn__') for a in all_attrs)
                )
                is_cold = any(a.name in ('cold', '__cold__') for a in all_attrs)
                if is_noreturn:
                    self._record_func_flag(self._s.func_noreturn, ir_name, is_noreturn=True)
                if is_cold:
                    self._record_func_flag(self._s.func_cold, ir_name, is_cold=True)
                if (
                    existing_fn is None or
                    item.asm_label or
                    (is_noreturn and not existing_fn.is_noreturn) or
                    (is_cold and not existing_fn.is_cold) or
                    (isinstance(existing_fn.ty, FuncType) and existing_fn.ty.unprototyped and not ty.unprototyped)
                ):
                    eff_nr = is_noreturn or (existing_fn is not None and existing_fn.is_noreturn)
                    eff_cold = is_cold or (existing_fn is not None and existing_fn.is_cold)
                    self._s.scopes.define_symbol(SymbolEntry(
                        name=c_name,
                        ty=ty,
                        kind=SymKind.FUNC,
                        ir_name=ir_name,
                        is_extern=not eff_static,
                        is_static=eff_static,
                        is_inline=is_inline,
                        is_noreturn=eff_nr,
                        is_cold=eff_cold,
                    ))
                if not eff_static:
                    self._s.declared_externs.add(ir_name)
                    if is_weak:
                        self._s.weak_externs.add(ir_name)
                continue

            if isinstance(ty, ArrayType) and ty.length is None and item.init is not None:
                ty = self._inits.infer_array_length(ty, item.init)

            existing = self._s.scopes.lookup_symbol(c_name)
            eff_static = is_static or (existing is not None and existing.is_static)
            if not item.asm_label and existing is not None and existing.ir_name:
                ir_name = existing.ir_name
            if (
                existing is not None
                and isinstance(ty, ArrayType)
                and ty.length is None
                and isinstance(existing.ty, ArrayType)
                and existing.ty.length is not None
            ):
                ty = existing.ty
            self._s.scopes.define_symbol(SymbolEntry(
                name=c_name,
                ty=ty,
                kind=SymKind.GLOBAL,
                ir_name=ir_name,
                is_extern=(is_extern and item.init is None and not eff_static),
                is_static=eff_static,
                is_thread_local=is_tls or (existing is not None and existing.is_thread_local),
            ))

            if is_extern and item.init is None:
                if explicit_vis is not None:
                    self._record_visibility(ir_name, explicit_vis)
                if not eff_static:
                    self._s.declared_externs.add(ir_name)
                    if is_weak:
                        self._s.weak_externs.add(ir_name)
                continue

            if ir_name in self._s.defined_symbols and item.init is None:
                if explicit_vis is not None:
                    self._record_visibility(ir_name, explicit_vis)
                continue

            if explicit_vis is not None:
                self._s.symbol_visibility[ir_name] = explicit_vis

            if item.init is not None and ir_name in self._s.defined_symbols:
                self._s.globals_list = [g for g in self._s.globals_list if g.name != ir_name]

            align_ov = self._s.type_resolver.extract_align_override(specs, item.attrs)

            if item.init is None and self._has_incomplete_record(ty):
                # C11 §6.9.2 ¶2-3: defer tentative definitions of incomplete struct/union types until
                # end of translation unit, by which point the record type may be completed.
                if not any(tg.ir_name == ir_name for tg in self._s.tentative_globals):
                    self._s.tentative_globals.append(TentativeGlobal(
                        ir_name=ir_name,
                        ty=ty,
                        align_override=align_ov,
                        is_static=eff_static,
                        is_weak=is_weak,
                        is_tls=is_tls,
                        section=section,
                    ))
                continue

            align = self._s.layout.object_align_of(ty)
            if align_ov is not None:
                align = max(align, align_ov)
            is_const = _is_readonly_object(ty, specs.quals, is_tls=is_tls)

            if item.init is None:
                if isinstance(ty, ArrayType) and ty.length is None:
                    # C11 §6.9.2 tentative incomplete array definition (1-element placeholder until completed).
                    size = self._s.layout.size_of(ty.elem)
                else:
                    size = self._s.layout.size_of(ty)
                if eff_static:
                    linkage = Linkage.INTERNAL
                elif is_weak:
                    linkage = Linkage.WEAK
                elif is_tls:
                    linkage = Linkage.EXTERNAL
                else:
                    linkage = Linkage.COMMON
                vis = self._resolve_visibility(ir_name, linkage)
                self._s.globals_list.append(IrGlobal(
                    name=ir_name,
                    align=align,
                    linkage=linkage,
                    visibility=vis,
                    readonly=False,
                    thread_local=is_tls,
                    section=section,
                    items=(DataZero(size),),
                ))
            else:
                data_items = self._inits.build_static_init(ty, item.init)
                if eff_static:
                    linkage = Linkage.INTERNAL
                elif is_weak:
                    linkage = Linkage.WEAK
                else:
                    linkage = Linkage.EXTERNAL
                vis = self._resolve_visibility(ir_name, linkage)
                self._s.globals_list.append(IrGlobal(
                    name=ir_name,
                    align=align,
                    linkage=linkage,
                    visibility=vis,
                    readonly=is_const,
                    thread_local=is_tls,
                    section=section,
                    items=tuple(data_items),
                ))

            self._s.defined_symbols.add(ir_name)
            if existing is not None and existing.is_extern:
                self._s.declared_externs.discard(ir_name)

    def _has_incomplete_record(self, ty: CType) -> bool:
        cur: CType = ty
        while isinstance(cur, ArrayType):
            cur = cur.elem
        return isinstance(cur, RecordRefType) and not self._s.records.get(cur.record_id).is_complete

    def finalize_tentative_globals(self) -> None:
        """Emit deferred C11 §6.9.2 tentative definitions whose record types were completed later in the TU."""

        for tg in self._s.tentative_globals:
            if tg.ir_name in self._s.defined_symbols:
                continue
            align = self._s.layout.object_align_of(tg.ty)
            if tg.align_override is not None:
                align = max(align, tg.align_override)
            if isinstance(tg.ty, ArrayType) and tg.ty.length is None:
                size = self._s.layout.size_of(tg.ty.elem)
            else:
                size = self._s.layout.size_of(tg.ty)
            if tg.is_static:
                linkage = Linkage.INTERNAL
            elif tg.is_weak:
                linkage = Linkage.WEAK
            elif tg.is_tls:
                linkage = Linkage.EXTERNAL
            else:
                linkage = Linkage.COMMON
            vis = self._resolve_visibility(tg.ir_name, linkage)
            self._s.globals_list.append(IrGlobal(
                name=tg.ir_name,
                align=align,
                linkage=linkage,
                visibility=vis,
                readonly=False,
                thread_local=tg.is_tls,
                section=tg.section,
                items=(DataZero(size),),
            ))
            self._s.defined_symbols.add(tg.ir_name)
            self._s.declared_externs.discard(tg.ir_name)

    def _extract_ctor_dtor(
            self,
            all_attrs: ta.Sequence[GnuAttr],
    ) -> tuple[bool, int | None, bool, int | None]:
        is_ctor = False
        ctor_prio: int | None = None
        is_dtor = False
        dtor_prio: int | None = None
        for a in all_attrs:
            if a.name == 'constructor':
                is_ctor = True
                if a.args:
                    ctor_prio = self._eval_prio_arg(a)
            elif a.name == 'destructor':
                is_dtor = True
                if a.args:
                    dtor_prio = self._eval_prio_arg(a)
        return is_ctor, ctor_prio, is_dtor, dtor_prio

    def _eval_prio_arg(self, attr: GnuAttr) -> int:
        arg = attr.args[0]
        if isinstance(arg, ExprNode):
            val = self._s.const_eval.eval_int(arg)
        elif isinstance(arg, str) and arg.isdigit():
            val = int(arg)
        else:
            raise TypeCheckError(
                f'{attr.name} priority must be an integer constant expression',
                location=attr.span.to_location(),
            )
        if val < 0 or val > 65535:
            raise TypeCheckError(
                f'{attr.name} priority out of range (0..65535): {val}',
                location=attr.span.to_location(),
            )
        return val

    def _record_visibility(self, ir_name: str, vis: SymbolVisibility) -> None:
        self._s.symbol_visibility[ir_name] = vis
        if ir_name in self._s.defined_symbols:
            for idx, fn in enumerate(self._s.functions):
                if fn.name == ir_name:
                    self._s.functions[idx] = dc.replace(fn, visibility=vis)
                    return
            for idx, g in enumerate(self._s.globals_list):
                if g.name == ir_name:
                    self._s.globals_list[idx] = dc.replace(g, visibility=vis)
                    return

    def _resolve_visibility(self, ir_name: str, linkage: Linkage) -> SymbolVisibility:
        if linkage is Linkage.INTERNAL:
            return SymbolVisibility.HIDDEN
        explicit = self._s.symbol_visibility.get(ir_name)
        if explicit is not None:
            return explicit
        return self._s.default_visibility

    def _record_func_flag(
            self,
            table: set[str],
            ir_name: str,
            *,
            is_noreturn: bool = False,
            is_cold: bool = False,
    ) -> None:
        table.add(ir_name)
        if ir_name in self._s.defined_symbols:
            for idx, fn in enumerate(self._s.functions):
                if fn.name == ir_name:
                    if is_noreturn and not fn.is_noreturn:
                        self._s.functions[idx] = dc.replace(fn, is_noreturn=True)
                    elif is_cold and not fn.is_cold:
                        self._s.functions[idx] = dc.replace(fn, is_cold=True)
                    break

    def _record_ctor_dtor(
            self,
            table: dict[str, int | None],
            ir_name: str,
            prio: int | None,
            *,
            is_ctor: bool,
    ) -> None:
        if ir_name not in table or prio is not None:
            table[ir_name] = prio
        # If a redeclaration adds constructor/destructor after the definition, update it retroactively.
        if ir_name in self._s.defined_symbols:
            for idx, fn in enumerate(self._s.functions):
                if fn.name == ir_name:
                    eff_prio = table[ir_name]
                    if is_ctor:
                        self._s.functions[idx] = dc.replace(fn, is_constructor=True, constructor_priority=eff_prio)
                    else:
                        self._s.functions[idx] = dc.replace(fn, is_destructor=True, destructor_priority=eff_prio)
                    break

    def lower_func_def(self, node: FuncDefNode) -> None:
        specs = node.specs
        storage = set(specs.storage)
        is_static = 'static' in storage
        is_inline = 'inline' in specs.func_specs
        all_attrs = (*specs.attrs, *node.attrs, *_collect_declarator_attrs(node.declarator))
        is_always_inline = any(a.name in ('always_inline', '__always_inline__') for a in all_attrs)
        is_noinline = any(a.name in ('noinline', '__noinline__') for a in all_attrs)
        is_gnu_inline = any(a.name in ('gnu_inline', '__gnu_inline__') for a in all_attrs)
        is_noreturn = (
            '_Noreturn' in specs.func_specs or
            any(a.name in ('noreturn', '__noreturn__') for a in all_attrs)
        )
        is_cold = any(a.name in ('cold', '__cold__') for a in all_attrs)
        is_weak = any(a.name == 'weak' for a in all_attrs)
        is_ctor, ctor_prio, is_dtor, dtor_prio = self._extract_ctor_dtor(all_attrs)
        section = _attr_str_arg(all_attrs, 'section')
        explicit_vis = _extract_visibility(all_attrs)

        c_name = declarator_name(node.declarator)
        if not c_name:
            raise TypeCheckError('function definition missing name', location=node.span.to_location())

        param_scopes: list[Scope] = []
        ftype = self._s.type_resolver.resolve_decl(specs, node.declarator, out_param_scope=param_scopes)
        if not isinstance(ftype, FuncType):
            raise TypeCheckError(f'expected function type for {c_name!r}', location=node.span.to_location())

        # Resolve K&R parameter declarations if present.
        if node.kr_decls:
            kr_map: dict[str, CType] = {}
            for grp in node.kr_decls:
                kr_base = self._s.type_resolver.resolve_specs(grp.specs)
                for d in grp.declarators:
                    pn = declarator_name(d.declarator)
                    if pn:
                        kr_map[pn] = decay_type(self._s.type_resolver.apply_declarator(kr_base, d.declarator))
            fdecl = self._find_func_decl(node.declarator)
            if fdecl is not None and fdecl.kr_names:
                from ...types import C_INT  # noqa: PLC0415
                params = tuple(FuncParamType(name=kn, ty=kr_map.get(kn, C_INT)) for kn in fdecl.kr_names)
                ftype = FuncType(ret=ftype.ret, params=params, vararg=False, unprototyped=False)

        # Preserve any `asm("...")` symbol rename and constructor/destructor attrs from earlier prototypes.
        prev = self._s.scopes.lookup_symbol(c_name)
        ir_name = prev.ir_name if (prev is not None and prev.ir_name) else c_name
        if ir_name in self._s.func_ctor_prio:
            is_ctor = True
            if ctor_prio is None:
                ctor_prio = self._s.func_ctor_prio[ir_name]
        elif is_ctor:
            self._s.func_ctor_prio[ir_name] = ctor_prio
        if ir_name in self._s.func_dtor_prio:
            is_dtor = True
            if dtor_prio is None:
                dtor_prio = self._s.func_dtor_prio[ir_name]
        elif is_dtor:
            self._s.func_dtor_prio[ir_name] = dtor_prio
        if ir_name in self._s.func_noreturn:
            is_noreturn = True
        elif is_noreturn:
            self._s.func_noreturn.add(ir_name)
        if ir_name in self._s.func_cold:
            is_cold = True
        elif is_cold:
            self._s.func_cold.add(ir_name)

        # Inline and inherited linkage rules (C11 §6.2.2 ¶4-5, §6.7.4 + GNU `__attribute__((gnu_inline))`):
        # - `static [inline]` or prior visible file-scope `static` declaration -> INTERNAL
        # - `extern inline __attribute__((gnu_inline))` -> INTERNAL (GNU inline-only, used by Apple/glibc headers)
        # - bare `inline __attribute__((gnu_inline))` -> EXTERNAL/WEAK (GNU out-of-line definition)
        # - C11 bare `inline` (without `extern` or `gnu_inline`) -> INTERNAL (inline-only)
        # - C11 `extern inline` (without `gnu_inline`) -> EXTERNAL/WEAK
        eff_static = is_static or (prev is not None and prev.is_static)
        if eff_static:
            linkage = Linkage.INTERNAL
        elif is_inline and is_gnu_inline:
            if 'extern' in storage:
                linkage = Linkage.INTERNAL
            elif is_weak:
                linkage = Linkage.WEAK
            else:
                linkage = Linkage.EXTERNAL
        elif is_inline and 'extern' not in storage:
            linkage = Linkage.INTERNAL
        elif is_weak:
            linkage = Linkage.WEAK
        else:
            linkage = Linkage.EXTERNAL

        if explicit_vis is not None:
            self._s.symbol_visibility[ir_name] = explicit_vis
        visibility = self._resolve_visibility(ir_name, linkage)

        self._s.scopes.define_symbol(SymbolEntry(
            name=c_name,
            ty=ftype,
            kind=SymKind.FUNC,
            ir_name=ir_name,
            is_extern=(linkage is not Linkage.INTERNAL),
            is_static=(linkage is Linkage.INTERNAL),
            is_inline=is_inline,
            is_noreturn=is_noreturn,
            is_cold=is_cold,
        ))
        self._s.defined_symbols.add(ir_name)
        self._s.declared_externs.discard(ir_name)

        ret_ir = self._s.typeconv.to_ir_type(ftype.ret)
        ir_params: list[IrParam] = []
        param_meta: list[tuple[str | None, CType, str]] = []
        for idx, p in enumerate(ftype.params):
            pname = f'p_{p.name}_{idx}' if p.name else f'p_{idx}'
            pty_ir = self._s.typeconv.to_ir_type(p.ty)
            ir_params.append(IrParam(pname, pty_ir))
            param_meta.append((p.name, p.ty, pname))

        fb = FunctionIrBuilder(
            name=ir_name,
            ret_ty=ret_ir,
            params=ir_params,
            linkage=linkage,
            visibility=visibility,
            vararg=ftype.vararg,
            is_inline=is_inline,
            is_always_inline=is_always_inline,
            is_noinline=is_noinline,
            is_noreturn=is_noreturn,
            is_cold=is_cold,
            is_constructor=is_ctor,
            constructor_priority=ctor_prio,
            is_destructor=is_dtor,
            destructor_priority=dtor_prio,
            section=section,
        )
        self._s.fb = fb
        self._s.cur_fn_ret = ftype.ret
        self._s.cur_fn_name = ir_name
        self._s.break_stack.clear()
        self._s.continue_stack.clear()
        self._s.switch_stack.clear()
        self._s.goto_labels.clear()
        self._s.label_addr_ids.clear()
        self._s.computed_goto_slot = None
        self._s.computed_goto_dispatch_lbl = None
        self._s.frame_addr_slot = None
        self._s.cleanup_scopes.clear()
        self._s.label_scope_paths.clear()
        self._s.visited_label_cleanup_counts.clear()
        _prescan_labels(node.body, (), self._s.label_scope_paths)
        self._s.last_dbg_line = 0

        if param_scopes:
            self._s.scopes.push_existing(param_scopes[0])
        else:
            self._s.scopes.push()
        try:
            for idx, (pn, pty, ir_pname) in enumerate(param_meta):
                ir_p = ir_params[idx]
                slot = fb.alloca(
                    self._s.layout.size_of(pty),
                    self._s.layout.align_of(pty),
                    prefix=f'arg_{pn or idx}_',
                )
                if isinstance(ir_p.ty, AggType):
                    fb.emit(Blit(dst=slot, src=Reg(ir_pname, ir_p.ty), size=ir_p.ty.size))
                else:
                    sty = check.isinstance(ir_p.ty, ScalarType)
                    fb.emit(Store(addr=slot, value=Reg(ir_pname, sty), store_ty=sty))
                if pn:
                    self._s.scopes.define_symbol(SymbolEntry(
                        name=pn,
                        ty=pty,
                        kind=SymKind.LOCAL,
                        ir_name=pn,
                        addr_reg=slot,
                    ))

            self._lower_compound(node.body, False)
            self._emit_computed_goto_dispatch(fb)
        finally:
            self._s.scopes.pop()
            self._s.fb = None

        self._s.functions.append(fb.finish(implicit_zero_return=(c_name == 'main')))

    def _emit_computed_goto_dispatch(self, fb: FunctionIrBuilder) -> None:
        disp_lbl = self._s.computed_goto_dispatch_lbl
        slot = self._s.computed_goto_slot
        if disp_lbl is None or slot is None:
            return
        default_lbl = fb.fresh_label('cg_undef_')
        fb.switch_to(disp_lbl)
        lid = fb.fresh_reg(IR_I64, prefix='cg_id_')
        fb.emit(Load(lid, slot, IR_I64))
        cases = tuple(
            (idx, self._s.goto_labels[name])
            for name, idx in self._s.label_addr_ids.items()
            if name in self._s.goto_labels
        )
        fb.terminate(Switch(lid, cases, default_lbl))
        fb.switch_to(default_lbl)
        fb.terminate(Unreachable())

    def lower_local_decl_group(self, group: DeclGroup) -> None:
        specs = group.specs
        is_auto_type = self._is_auto_type_specs(specs)
        base_ty: CType | None = (
            None
            if is_auto_type
            else self._s.type_resolver.resolve_specs(specs, standalone_decl=not group.declarators)
        )
        if not group.declarators:
            return

        storage = set(specs.storage)
        is_typedef = 'typedef' in storage
        is_extern = 'extern' in storage
        is_static = 'static' in storage
        is_tls = '_Thread_local' in storage

        for item in group.declarators:
            c_name = declarator_name(item.declarator)
            if not c_name:
                continue

            eff_base = self._resolve_auto_base_type(specs, item) if is_auto_type else check.not_none(base_ty)
            item_all_attrs = (*specs.attrs, *item.attrs, *_collect_declarator_attrs(item.declarator))
            is_auto = not (is_typedef or is_extern or is_static or is_tls)
            cleanup_fn = self._resolve_cleanup_attr(item_all_attrs, is_auto=is_auto)

            # Detect C99/C11 local VLA (`T a[n]` or `T a[n][K]`) before constant evaluation fails.
            if not (is_typedef or is_extern or is_static or is_tls):
                vla_info = self._try_extract_vla(eff_base, item.declarator)
                if vla_info is not None:
                    elem_ty, count_expr = vla_info
                    fb = self._s.cur_fb()
                    cnt_tv = self._s.convert(self._lower_expr(count_expr), C_LONG)
                    elem_sz = self._s.layout.size_of(elem_ty)
                    byte_sz = fb.fresh_reg(IR_I64, prefix=f'vla_sz_{c_name}_')
                    if elem_sz == 1:
                        fb.emit(BinOp(byte_sz, BinOpKind.ADD, cnt_tv.val, IntConst(0, IR_I64)))
                    else:
                        fb.emit(BinOp(byte_sz, BinOpKind.MUL, cnt_tv.val, IntConst(elem_sz, IR_I64)))
                    vla_ty = ArrayType(elem_ty, None)
                    align = max(8, self._s.layout.object_align_of(vla_ty))
                    align_ov = self._s.type_resolver.extract_align_override(specs, item.attrs)
                    if align_ov is not None:
                        align = max(align, align_ov)
                    slot = fb.fresh_reg(IR_PTR, prefix=f'vla_{c_name}_')
                    fb.emit(DynAlloca(slot, byte_sz, align))
                    self._s.scopes.define_symbol(SymbolEntry(
                        name=c_name,
                        ty=vla_ty,
                        kind=SymKind.LOCAL,
                        ir_name=c_name,
                        addr_reg=slot,
                        vla_size_reg=byte_sz,
                    ))
                    if cleanup_fn is not None:
                        self._s.register_cleanup(slot, vla_ty, cleanup_fn)
                    continue

            ty = self._s.type_resolver.apply_declarator(eff_base, item.declarator)

            if is_typedef:
                self._s.scopes.define_typedef(c_name, ty)
                continue

            if isinstance(ty, ArrayType) and ty.length is None and item.init is not None:
                ty = self._inits.infer_array_length(ty, item.init)

            if is_extern or isinstance(ty, FuncType):
                is_fn = isinstance(ty, FuncType)
                visible = self._s.scopes.lookup_symbol(c_name)
                local_existing = self._s.scopes.lookup_symbol_local(c_name)
                global_sym = self._s.scopes.global_scope.lookup_symbol_local(c_name)

                # C11 §6.2.2 ¶4-5: inherit linkage from a prior visible declaration only if that
                # declaration itself has linkage; locals and static locals have no linkage.
                visible_has_linkage = visible is not None and visible.kind in (SymKind.FUNC, SymKind.GLOBAL)
                inherited_static = (
                    visible is not None and
                    visible.kind in (SymKind.FUNC, SymKind.GLOBAL) and
                    visible.is_static
                )

                if visible_has_linkage:
                    prior = visible
                elif (
                    global_sym is not None and
                    global_sym.kind in (SymKind.FUNC, SymKind.GLOBAL) and
                    not global_sym.is_static
                ):
                    prior = global_sym
                else:
                    prior = None

                if item.asm_label:
                    ir_name = _resolve_asm_label(item.asm_label, self._s.target.symbol_prefix)
                elif prior is not None and prior.ir_name:
                    ir_name = prior.ir_name
                else:
                    ir_name = c_name

                eff_ty = ty
                if (
                    prior is not None and
                    isinstance(eff_ty, ArrayType) and
                    eff_ty.length is None and
                    isinstance(prior.ty, ArrayType) and
                    prior.ty.length is not None
                ):
                    eff_ty = prior.ty

                is_nr = is_fn and (
                    '_Noreturn' in specs.func_specs or
                    any(a.name in ('noreturn', '__noreturn__') for a in item_all_attrs)
                )
                is_cd = is_fn and any(a.name in ('cold', '__cold__') for a in item_all_attrs)
                if is_nr:
                    self._record_func_flag(self._s.func_noreturn, ir_name, is_noreturn=True)
                if is_cd:
                    self._record_func_flag(self._s.func_cold, ir_name, is_cold=True)

                eff_nr = is_nr or (prior is not None and prior.is_noreturn) or (
                    local_existing is not None and local_existing.is_noreturn
                )
                eff_cd = is_cd or (prior is not None and prior.is_cold) or (
                    local_existing is not None and local_existing.is_cold
                )
                eff_tls = is_tls or (prior is not None and prior.is_thread_local)

                if (
                    local_existing is None or
                    item.asm_label or
                    (eff_nr and not local_existing.is_noreturn) or
                    (eff_cd and not local_existing.is_cold)
                ):
                    self._s.scopes.define_symbol(SymbolEntry(
                        name=c_name,
                        ty=eff_ty,
                        kind=SymKind.FUNC if is_fn else SymKind.GLOBAL,
                        ir_name=ir_name,
                        is_extern=not inherited_static,
                        is_static=inherited_static,
                        is_thread_local=eff_tls,
                        is_noreturn=eff_nr,
                        is_cold=eff_cd,
                    ))

                if not inherited_static:
                    self._s.declared_externs.add(ir_name)
                continue

            align = self._s.layout.object_align_of(ty)
            align_ov = self._s.type_resolver.extract_align_override(specs, item.attrs)
            if align_ov is not None:
                align = max(align, align_ov)

            if is_static or is_tls:
                idx = self._s.next_static_id()
                ir_name = f'.Lstatic_{self._s.cur_fn_name}_{c_name}_{idx}'
                if item.init is None:
                    data_items: list[DataItem] = [DataZero(self._s.layout.size_of(ty))]
                else:
                    data_items = self._inits.build_static_init(ty, item.init)
                self._s.globals_list.append(IrGlobal(
                    name=ir_name,
                    align=align,
                    linkage=Linkage.INTERNAL,
                    readonly=_is_readonly_object(ty, specs.quals, is_tls=is_tls),
                    thread_local=is_tls,
                    items=tuple(data_items),
                ))
                self._s.defined_symbols.add(ir_name)
                self._s.scopes.define_symbol(SymbolEntry(
                    name=c_name,
                    ty=ty,
                    kind=SymKind.STATIC_LOCAL,
                    ir_name=ir_name,
                    is_static=True,
                    is_thread_local=is_tls,
                ))
                continue

            fb = self._s.cur_fb()
            slot = fb.alloca(self._s.layout.size_of(ty), align, prefix=f'v_{c_name}_')
            self._s.scopes.define_symbol(SymbolEntry(
                name=c_name,
                ty=ty,
                kind=SymKind.LOCAL,
                ir_name=c_name,
                addr_reg=slot,
            ))
            if item.init is not None:
                self._inits.emit_local_init(slot, ty, item.init)
            # Register cleanup AFTER init finishes so an early exit in the init does not clean up `slot`.
            if cleanup_fn is not None:
                self._s.register_cleanup(slot, ty, cleanup_fn)

    def _resolve_cleanup_attr(self, attrs: ta.Sequence[GnuAttr], *, is_auto: bool) -> SymbolEntry | None:
        attr = next((a for a in attrs if a.name == 'cleanup'), None)
        if attr is None:
            return None
        if not is_auto:
            raise TypeCheckError(
                'cleanup attribute applies only to automatic local variables',
                location=attr.span.to_location(),
            )
        if len(attr.args) != 1:
            raise TypeCheckError(
                'cleanup attribute requires exactly one function argument',
                location=attr.span.to_location(),
            )
        arg = attr.args[0]
        if isinstance(arg, str):
            fn_name = arg
        elif isinstance(arg, IdentExpr):
            fn_name = arg.name
        else:
            raise TypeCheckError(
                'cleanup attribute argument must be a function identifier',
                location=attr.span.to_location(),
            )
        fn_sym = self._s.scopes.lookup_symbol(fn_name)
        if fn_sym is None or not isinstance(fn_sym.ty, FuncType):
            raise TypeCheckError(
                f'cleanup function {fn_name!r} is not a declared function',
                location=attr.span.to_location(),
            )
        return fn_sym

    def _try_extract_vla(self, base_ty: CType, decl: ta.Any) -> tuple[CType, ExprNode] | None:
        """If `decl` is a runtime-sized array (`T a[n]` or `T a[n][K]`), return `(elem_ty, count_expr)`."""

        # Walk declarator chain looking for an ArrayDeclarator wrapping IdentDeclarator whose size isn't constant.
        chain: list[ta.Any] = []
        cur = decl
        while cur is not None:
            chain.append(cur)
            if isinstance(cur, IdentDeclarator):
                break
            cur = getattr(cur, 'inner', None)
        if len(chain) < 2 or not isinstance(chain[-1], IdentDeclarator):
            return None
        vla_node = chain[-2]
        if not isinstance(vla_node, ArrayDeclarator) or vla_node.size is None:
            return None
        try:
            self._s.const_eval.eval_int(vla_node.size)
            return None  # Constant size - handle as a regular fixed-size stack array.
        except (TypeCheckError, LowerError):
            pass
        # Build the element type from everything outside `vla_node`.
        elem_ty = base_ty
        for node in chain[:-2]:
            elem_ty = self._s.type_resolver.apply_declarator(elem_ty, dc.replace(node, inner=IdentDeclarator(None)))
        return elem_ty, vla_node.size

    def _find_func_decl(self, decl: ta.Any) -> FuncDeclarator | None:
        cur = decl
        found: FuncDeclarator | None = None
        while cur is not None:
            if isinstance(cur, FuncDeclarator):
                found = cur
                cur = cur.inner
            elif hasattr(cur, 'inner'):
                cur = cur.inner
            else:
                break
        return found
