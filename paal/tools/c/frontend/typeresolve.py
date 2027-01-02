"""C11 + GNU C type-specifier and declarator resolver operating on native `paal.tools.c.parsing.ast` nodes."""
import typing as ta

from ....asm.arches import Arch
from ..errors import TypeCheckError
from ..parsing import ArrayDeclarator
from ..parsing import AtomicTypeSpec
from ..parsing import BuiltinTypeSpec
from ..parsing import DeclaratorNode
from ..parsing import DeclSpecs
from ..parsing import EnumSpec
from ..parsing import ExprNode
from ..parsing import FieldDeclNode
from ..parsing import FuncDeclarator
from ..parsing import GnuAttr
from ..parsing import IdentDeclarator
from ..parsing import PtrDeclarator
from ..parsing import RecordSpec
from ..parsing import StaticAssertNode
from ..parsing import TypedefNameSpec
from ..parsing import TypeNameNode
from ..parsing import TypeofSpec
from ..parsing import declarator_name
from ..targets import TargetOs
from ..types import C_BOOL
from ..types import C_DOUBLE
from ..types import C_FLOAT
from ..types import C_I128
from ..types import C_INT
from ..types import C_LDOUBLE
from ..types import C_LLONG
from ..types import C_LONG
from ..types import C_SCHAR
from ..types import C_SHORT
from ..types import C_U128
from ..types import C_UCHAR
from ..types import C_UINT
from ..types import C_ULLONG
from ..types import C_ULONG
from ..types import C_USHORT
from ..types import C_VOID
from ..types import ArrayType
from ..types import CType
from ..types import EnumType
from ..types import FieldDecl
from ..types import FuncParamType
from ..types import FuncType
from ..types import IntType
from ..types import LayoutCalculator
from ..types import PtrType
from ..types import RecordRefType
from ..types import RecordRegistry
from ..types import VoidType
from ..types import decay_type
from ..types import make_atomic
from ..types import make_const
from ..types import make_volatile
from ..types import strip_quals
from .scopes import Scope
from .scopes import ScopeStack
from .scopes import SymbolEntry
from .scopes import SymKind


##


class TypeResolver:
    """Resolves native `DeclSpecs`, `DeclaratorNode`, `TypeNameNode`, `RecordSpec`, and `EnumSpec` into `CType`."""

    def __init__(
            self,
            *,
            layout: LayoutCalculator,
            records: RecordRegistry,
            scopes: ScopeStack,
            eval_const: ta.Callable[[ExprNode], int],
            infer_expr_type: ta.Callable[[ExprNode], CType] | None = None,
    ) -> None:
        super().__init__()

        self._layout = layout
        self._records = records
        self._scopes = scopes
        self._eval_const = eval_const
        self._infer_expr_type = infer_expr_type

    def set_infer_expr_type(self, fn: ta.Callable[[ExprNode], CType]) -> None:
        self._infer_expr_type = fn

    def resolve_type_name(self, tname: TypeNameNode) -> CType:
        base = self.resolve_specs(tname.specs)
        return self.apply_declarator(base, tname.declarator)

    def resolve_decl(
            self,
            specs: DeclSpecs,
            declarator: DeclaratorNode | None,
            *,
            out_param_scope: list[Scope] | None = None,
    ) -> CType:
        base = self.resolve_specs(specs)
        return self.apply_declarator(base, declarator, out_param_scope=out_param_scope)

    def resolve_specs(self, specs: DeclSpecs, *, standalone_decl: bool = False) -> CType:
        ty = self._resolve_specs_inner(specs, standalone_decl=standalone_decl)

        if 'const' in specs.quals:
            ty = make_const(ty)

        if '_Atomic' in specs.quals:
            ty = make_atomic(ty)

        if 'volatile' in specs.quals:
            ty = make_volatile(ty)

        return ty

    def _resolve_specs_inner(self, specs: DeclSpecs, *, standalone_decl: bool = False) -> CType:
        if not specs.type_specs:
            return C_INT

        # Single non-builtin specifier (struct/union/enum/typedef/typeof/_Atomic(T)).
        if len(specs.type_specs) == 1:
            ts = specs.type_specs[0]

            if isinstance(ts, TypedefNameSpec):
                return self._lookup_typedef(ts)

            if isinstance(ts, RecordSpec):
                return self._resolve_record(ts, extra_attrs=specs.attrs, standalone_decl=standalone_decl)

            if isinstance(ts, EnumSpec):
                return self._resolve_enum(ts, standalone_decl=standalone_decl)

            if isinstance(ts, AtomicTypeSpec):
                return make_atomic(self.resolve_type_name(ts.type_name))

            if isinstance(ts, TypeofSpec):
                return self._resolve_typeof(ts)

        # Builtin primitive specifier combination.
        counts: dict[str, int] = {}
        for ts in specs.type_specs:
            if isinstance(ts, BuiltinTypeSpec):
                counts[ts.name] = counts.get(ts.name, 0) + 1

            elif isinstance(ts, TypedefNameSpec):
                return self._lookup_typedef(ts)

            elif isinstance(ts, RecordSpec):
                return self._resolve_record(ts, extra_attrs=specs.attrs, standalone_decl=standalone_decl)

            elif isinstance(ts, EnumSpec):
                return self._resolve_enum(ts, standalone_decl=standalone_decl)

            elif isinstance(ts, AtomicTypeSpec):
                return make_atomic(self.resolve_type_name(ts.type_name))

            elif isinstance(ts, TypeofSpec):
                return self._resolve_typeof(ts)

        if 'void' in counts:
            return C_VOID

        if '_Bool' in counts:
            return C_BOOL

        if 'float' in counts or '_Float16' in counts or '_Float32' in counts:
            return C_FLOAT

        if 'double' in counts or '_Float64' in counts or '_Float32x' in counts:
            return C_LDOUBLE if 'long' in counts else C_DOUBLE

        if '_Float128' in counts or '_Float64x' in counts:
            return C_LDOUBLE

        unsigned = 'unsigned' in counts
        signed = 'signed' in counts

        if 'char' in counts:
            if unsigned:
                return C_UCHAR
            if signed:
                return C_SCHAR
            return self._layout.char_type()

        if 'short' in counts:
            return C_USHORT if unsigned else C_SHORT

        longs = counts.get('long', 0)

        if '__int128' in counts:
            return C_U128 if unsigned else C_I128

        if longs >= 2:
            return C_ULLONG if unsigned else C_LLONG

        if longs == 1:
            return C_ULONG if unsigned else C_LONG

        if 'int' in counts or unsigned or signed:
            return C_UINT if unsigned else C_INT

        raise TypeCheckError(f'unrecognized C type specifiers: {specs.type_specs!r}', location=specs.span.to_location())

    def apply_declarator(
            self,
            base_ty: CType,
            decl: DeclaratorNode | None,
            *,
            out_param_scope: list[Scope] | None = None,
    ) -> CType:
        """Apply a root-to-leaf declarator chain to `base_ty`."""

        cur = base_ty
        node = decl

        while node is not None:
            if isinstance(node, IdentDeclarator):
                return cur

            if isinstance(node, PtrDeclarator):
                cur = PtrType(
                    cur,
                    is_const='const' in node.quals,
                    is_atomic='_Atomic' in node.quals,
                    is_volatile='volatile' in node.quals,
                )
                node = node.inner

            elif isinstance(node, ArrayDeclarator):
                length: int | None = None
                if node.size is not None:
                    length = self._eval_const(node.size)
                    if length < 0:
                        raise TypeCheckError(f'array size must be non-negative, got {length}')
                cur = ArrayType(cur, length)
                node = node.inner

            elif isinstance(node, FuncDeclarator):
                cur = self._build_func_type(cur, node, out_param_scope=out_param_scope)
                node = node.inner

            else:
                raise TypeCheckError(f'unsupported declarator node: {type(node).__name__}')

        return cur

    def extract_align_override(self, specs: DeclSpecs, attrs: ta.Sequence[GnuAttr] = ()) -> int | None:
        align_ov: int | None = None

        for al in specs.alignas:
            if isinstance(al.target, TypeNameNode):
                v = self._layout.align_of(self.resolve_type_name(al.target))
            else:
                v = self._eval_const(al.target)
            align_ov = v if align_ov is None else max(align_ov, v)

        for attr in (*specs.attrs, *attrs):
            if attr.name == 'aligned':
                if attr.args and isinstance(attr.args[0], ExprNode):
                    v = self._eval_const(attr.args[0])
                else:
                    v = self._layout.target.max_align
                align_ov = v if align_ov is None else max(align_ov, v)

        return align_ov

    def _lookup_typedef(self, ts: TypedefNameSpec) -> CType:
        td = self._scopes.lookup_typedef(ts.name)

        if td is not None:
            return td

        if ts.name == '__builtin_va_list':
            # Default builtin va_list representation if `<stdarg.h>` wasn't included yet.
            t = self._layout.target
            if t.arch is Arch.ARM64 and t.os is TargetOs.LINUX:
                existing = self._scopes.lookup_tag('__va_list')
                if isinstance(existing, RecordRefType):
                    return existing
                ref = self._records.declare('__va_list', is_union=False)
                self._scopes.define_tag('__va_list', ref)
                self._records.define(ref.record_id, (
                    FieldDecl(name='__stack', ty=PtrType(C_VOID)),
                    FieldDecl(name='__gr_top', ty=PtrType(C_VOID)),
                    FieldDecl(name='__vr_top', ty=PtrType(C_VOID)),
                    FieldDecl(name='__gr_offs', ty=C_INT),
                    FieldDecl(name='__vr_offs', ty=C_INT),
                ))
                return ref
            return PtrType(C_VOID)

        if ts.name == '__int128_t':
            return C_I128

        if ts.name == '__uint128_t':
            return C_U128

        raise TypeCheckError(f'unknown typedef name: {ts.name!r}', location=ts.span.to_location())

    def _resolve_typeof(self, ts: TypeofSpec) -> CType:
        if isinstance(ts.target, TypeNameNode):
            ty = self.resolve_type_name(ts.target)

        elif self._infer_expr_type is not None:
            ty = self._infer_expr_type(ts.target)

        else:
            raise TypeCheckError(
                'cannot resolve typeof(expr) without expression type inference',
                location=ts.span.to_location(),
            )
        return strip_quals(ty) if ts.unqual else ty

    def _build_func_type(
            self,
            ret_ty: CType,
            fdecl: FuncDeclarator,
            *,
            out_param_scope: list[Scope] | None = None,
    ) -> FuncType:
        if fdecl.unprototyped:
            return FuncType(ret=ret_ty, params=(), vararg=False, unprototyped=True)

        if not fdecl.params:
            return FuncType(ret=ret_ty, params=(), vararg=fdecl.vararg, unprototyped=False)

        # C11 §6.2.1 ¶4: parameter lists introduce function prototype scope so tags and enumerators
        # declared inside a prototype do not leak into the enclosing scope.
        param_scope = self._scopes.push()
        try:
            if (
                len(fdecl.params) == 1 and
                declarator_name(fdecl.params[0].declarator) is None and
                isinstance(self.resolve_decl(fdecl.params[0].specs, fdecl.params[0].declarator), VoidType)
            ):
                return FuncType(ret=ret_ty, params=(), vararg=False, unprototyped=False)

            params: list[FuncParamType] = []
            for p in fdecl.params:
                pty = decay_type(self.resolve_decl(p.specs, p.declarator))
                pname = declarator_name(p.declarator)
                params.append(FuncParamType(name=pname, ty=pty))
            return FuncType(ret=ret_ty, params=tuple(params), vararg=fdecl.vararg, unprototyped=False)
        finally:
            self._scopes.pop()
            if out_param_scope is not None:
                out_param_scope[:] = [param_scope]

    def _resolve_record(
            self,
            node: RecordSpec,
            *,
            extra_attrs: ta.Sequence[GnuAttr] = (),
            standalone_decl: bool = False,
    ) -> RecordRefType:
        tag = node.tag
        has_body = node.members is not None

        ref: RecordRefType | None = None
        if tag is not None:
            # C11 §6.7.2.3 ¶7-8: `struct tag { ... };` and standalone `struct tag;` declare a tag
            # in the current scope (shadowing any outer declaration of the same tag).
            existing = (
                self._scopes.lookup_tag_local(tag)
                if (has_body or standalone_decl)
                else self._scopes.lookup_tag(tag)
            )
            if isinstance(existing, RecordRefType):
                if existing.is_union != node.is_union:
                    raise TypeCheckError(
                        f'tag {tag!r} redeclared with different struct/union kind',
                        location=node.span.to_location(),
                    )
                ref = existing
            elif isinstance(existing, EnumType):
                raise TypeCheckError(
                    f'tag {tag!r} redeclared as different kind of tag',
                    location=node.span.to_location(),
                )

        if ref is None:
            ref = self._records.declare(tag, is_union=node.is_union)
            if tag is not None:
                self._scopes.define_tag(tag, ref)

        if has_body and node.members is not None:
            all_attrs = (*node.attrs, *extra_attrs)
            is_packed = any(a.name == 'packed' for a in all_attrs)
            align_ov: int | None = None
            for attr in all_attrs:
                if attr.name == 'aligned':
                    if attr.args and isinstance(attr.args[0], ExprNode):
                        v = self._eval_const(attr.args[0])
                    else:
                        v = self._layout.target.max_align
                    align_ov = v if align_ov is None else max(align_ov, v)

            fields: list[FieldDecl] = []
            for mem in node.members:
                if isinstance(mem, StaticAssertNode):
                    if self._eval_const(mem.cond) == 0:
                        raise TypeCheckError('_Static_assert failed inside record', location=mem.span.to_location())
                    continue

                if isinstance(mem, FieldDeclNode):
                    fty = self.resolve_decl(mem.specs, mem.declarator)
                    fname = declarator_name(mem.declarator)
                    bwidth = self._eval_const(mem.bit_width) if mem.bit_width is not None else None
                    if bwidth is not None and bwidth < 0:
                        raise TypeCheckError(
                            f'bitfield width must be non-negative, got {bwidth}',
                            location=mem.span.to_location(),
                        )
                    f_align_ov = self.extract_align_override(mem.specs, mem.attrs)
                    f_packed = any(a.name == 'packed' for a in (*mem.specs.attrs, *mem.attrs))
                    fields.append(FieldDecl(
                        name=fname,
                        ty=fty,
                        bit_width=bwidth,
                        align_override=f_align_ov,
                        is_packed=f_packed,
                    ))

            self._records.define(
                ref.record_id,
                fields,
                align_override=align_ov,
                is_packed=is_packed,
                pack_align=node.pack_align,
            )

        return ref

    def _resolve_enum(self, node: EnumSpec, *, standalone_decl: bool = False) -> EnumType:
        fixed_underlying: IntType | None = None
        if node.underlying is not None:
            raw_u = strip_quals(self.resolve_type_name(node.underlying))
            if isinstance(raw_u, EnumType):
                fixed_underlying = raw_u.underlying
            elif isinstance(raw_u, IntType):
                fixed_underlying = raw_u
            else:
                raise TypeCheckError(
                    f'enum underlying type must be an integer type, got {raw_u!r}',
                    location=node.span.to_location(),
                )

        if node.enumerators is None and node.tag is not None:
            existing = (
                self._scopes.lookup_tag_local(node.tag)
                if standalone_decl
                else self._scopes.lookup_tag(node.tag)
            )
            if isinstance(existing, EnumType):
                return existing
            ety = EnumType(tag=node.tag, underlying=fixed_underlying if fixed_underlying is not None else C_INT)
            self._scopes.define_tag(node.tag, ety)
            return ety

        entries: list[tuple[str, int]] = []
        if node.enumerators is not None:
            next_val = 0
            for item in node.enumerators:
                if item.value is not None:
                    next_val = self._eval_const(item.value)
                entries.append((item.name, next_val))
                # Register incrementally so subsequent enumerators in the same enum can reference earlier ones.
                if fixed_underlying is not None:
                    tmp_ty = fixed_underlying
                else:
                    tmp_ty = C_INT if -0x80000000 <= next_val <= 0x7FFFFFFF else (
                        C_ULONG if next_val > 0x7FFFFFFF else C_LONG
                    )
                self._scopes.define_symbol(SymbolEntry(
                    name=item.name,
                    ty=tmp_ty,
                    kind=SymKind.ENUM_CONST,
                    enum_value=next_val,
                ))
                next_val += 1

        if fixed_underlying is not None:
            underlying = fixed_underlying
        elif not entries:
            underlying = C_UINT
        else:
            min_v = min(v for _, v in entries)
            max_v = max(v for _, v in entries)
            if min_v >= 0:
                underlying = C_UINT if max_v <= 0xFFFFFFFF else C_ULONG
            elif min_v >= -0x80000000 and max_v <= 0x7FFFFFFF:
                underlying = C_INT
            else:
                underlying = C_LONG

        for name, val in entries:
            if fixed_underlying is not None:
                const_ty = fixed_underlying
            else:
                const_ty = C_INT if -0x80000000 <= val <= 0x7FFFFFFF else underlying
            self._scopes.define_symbol(SymbolEntry(
                name=name,
                ty=const_ty,
                kind=SymKind.ENUM_CONST,
                enum_value=val,
            ))

        ety = EnumType(tag=node.tag, underlying=underlying)
        if node.tag is not None:
            self._scopes.define_tag(node.tag, ety)
        return ety
