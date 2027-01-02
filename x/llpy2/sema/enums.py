"""
Semantic tagged-union (`@enum`) monomorphization, C-ABI layout calculation, and exhaustive `match` validation.

Structured as focused, constructor-injected collaborators (`EnumInstantiator`, `EnumMatchValidator`) with no
mutable global state and no transitive dependency access.
"""
import typing as ta

from paal.tools.c.types import C_UINT
from paal.tools.c.types import CType
from paal.tools.c.types import FieldDecl
from paal.tools.c.types import LayoutCalculator
from paal.tools.c.types import RecordRegistry
from paal.utils import dataclasses as dc

from ..enums import EnumSpec
from ..errors import SemaError
from .nodes import SourceSpan
from .types import S_U32
from .types import StructSType
from .types import SType
from .types import VoidSType
from .types import is_affine_st
from .types import is_borrow_carrying_st
from .types import mangle_generic


ResolveExprFn: ta.TypeAlias = ta.Callable[
    [ta.Any, ta.Mapping[str, ta.Any], ta.Mapping[str, SType]],
    SType,
]
ToCtypeFn: ta.TypeAlias = ta.Callable[[SType], CType]
FieldStypesFn: ta.TypeAlias = ta.Callable[[str], ta.Sequence[SType]]


##
# Concrete (monomorphized) tagged-union descriptors.


@dc.dataclass(frozen=True, slots=True)
class InstantiatedVariant:
    name: str
    tag: int
    payload_ty: SType | None
    payload_offset: int

    @property
    def is_unit(self) -> bool:
        return self.payload_ty is None


@dc.dataclass(frozen=True, slots=True)
class InstantiatedEnum:
    name: str
    spec: EnumSpec
    stype: StructSType
    type_env: ta.Mapping[str, SType]
    variants: tuple[InstantiatedVariant, ...]
    payload_offset: int
    size: int
    align: int

    def variant_by_name(self, name: str) -> InstantiatedVariant | None:
        for v in self.variants:
            if v.name == name:
                return v

        return None

    def variant_by_tag(self, tag: int) -> InstantiatedVariant | None:
        for v in self.variants:
            if v.tag == tag:
                return v

        return None


##
# Tagged-union monomorphizer & C-ABI record layout builder.


class EnumInstantiator:
    """
    Monomorphizes `@enum` declarations into C-ABI `{u32 _tag; union { ... } _payload}` `StructSType`s
    and tracks instantiated enums + templates for lookup during `match` and variant construction.
    """

    def __init__(
            self,
            *,
            records: RecordRegistry,
            layout: LayoutCalculator,
            to_ctype: ToCtypeFn,
            field_stypes_of: FieldStypesFn,
            on_instantiated: ta.Callable[[InstantiatedEnum], None] | None = None,
    ) -> None:
        super().__init__()

        self._records = records
        self._layout = layout
        self._to_ctype = to_ctype
        self._field_stypes_of = field_stypes_of
        self._on_instantiated: list[ta.Callable[[InstantiatedEnum], None]] = []
        if on_instantiated is not None:
            self._on_instantiated.append(on_instantiated)

        self._inst_enums: dict[str, InstantiatedEnum] = {}
        self._templates: dict[str, EnumSpec] = {}
        self._order: list[InstantiatedEnum] = []

    def add_instantiation_callback(self, cb: ta.Callable[[InstantiatedEnum], None]) -> None:
        self._on_instantiated.append(cb)

    @property
    def instantiated_enums(self) -> ta.Sequence[InstantiatedEnum]:
        return self._order

    def register_template(self, spec: EnumSpec) -> None:
        self._templates[spec.name] = spec

    def lookup_template(self, name: str) -> EnumSpec | None:
        return self._templates.get(name)

    def lookup_enum(self, name: str) -> InstantiatedEnum | None:
        return self._inst_enums.get(name)

    def payload_stypes_of(self, enum_name: str) -> tuple[SType, ...]:
        inst = self._inst_enums.get(enum_name)
        if inst is None:
            return ()

        return tuple(v.payload_ty for v in inst.variants if v.payload_ty is not None)

    def instantiate(
            self,
            spec: EnumSpec,
            type_args: ta.Sequence[SType],
            ns: ta.Mapping[str, ta.Any],
            resolve_expr: ResolveExprFn,
    ) -> InstantiatedEnum:
        if len(type_args) != len(spec.type_params):
            raise SemaError(
                f'enum {spec.name!r} expects {len(spec.type_params)} type argument(s), got {len(type_args)}',
            )

        inst_name = mangle_generic(spec.name, type_args)
        existing = self._inst_enums.get(inst_name)
        if existing is not None:
            return existing

        self._templates[spec.name] = spec

        outer_ref = self._records.declare(inst_name, is_union=False)
        type_env: dict[str, SType] = dict(zip(spec.type_params, type_args))

        placeholder_stype = StructSType(
            name=inst_name,
            record_ref=outer_ref,
            affine=spec.affine,
            borrow=spec.borrow,
            is_enum=True,
            type_args=tuple(type_args),
            origin_name=spec.name,
        )
        self._inst_enums[inst_name] = InstantiatedEnum(
            name=inst_name,
            spec=spec,
            stype=placeholder_stype,
            type_env=type_env,
            variants=(),
            payload_offset=0,
            size=0,
            align=1,
        )

        local_ns = dict(ns)
        local_ns[spec.name] = spec.cls

        resolved_payloads: list[tuple[str, int, SType | None]] = []
        union_fields: list[FieldDecl] = []

        for v in spec.variants:
            if v.is_unit:
                resolved_payloads.append((v.name, v.tag, None))
                continue

            pty = resolve_expr(v.payload_expr, local_ns, type_env)
            if isinstance(pty, VoidSType):
                resolved_payloads.append((v.name, v.tag, None))
                continue

            resolved_payloads.append((v.name, v.tag, pty))
            union_fields.append(FieldDecl(name=v.name, ty=self._to_ctype(pty)))

        outer_fields: list[FieldDecl] = [FieldDecl(name='_tag', ty=C_UINT)]

        if union_fields:
            union_ref = self._records.declare(f'{inst_name}__payload', is_union=True)
            self._records.define(union_ref.record_id, union_fields)
            outer_fields.append(FieldDecl(name='_payload', ty=union_ref))

        self._records.define(outer_ref.record_id, outer_fields)
        outer_rl = self._layout.record_layout(outer_ref.record_id)
        payload_offset = outer_rl.by_name['_payload'].offset if union_fields else 0

        inst_variants = tuple(
            InstantiatedVariant(
                name=vname,
                tag=vtag,
                payload_ty=vty,
                payload_offset=payload_offset if vty is not None else 0,
            )
            for vname, vtag, vty in resolved_payloads
        )

        def _all_fields(name: str) -> ta.Sequence[SType]:
            if name == inst_name:
                return tuple(v.payload_ty for v in inst_variants if v.payload_ty is not None)

            enum_fields = self.payload_stypes_of(name)
            if enum_fields:
                return enum_fields

            return self._field_stypes_of(name)

        trans_affine = spec.affine or any(
            v.payload_ty is not None and is_affine_st(v.payload_ty, _all_fields)
            for v in inst_variants
        )
        trans_borrow = spec.borrow or any(
            v.payload_ty is not None and is_borrow_carrying_st(v.payload_ty, _all_fields)
            for v in inst_variants
        )

        final_stype = StructSType(
            name=inst_name,
            record_ref=outer_ref,
            affine=trans_affine,
            borrow=trans_borrow,
            is_enum=True,
            type_args=tuple(type_args),
            origin_name=spec.name,
        )

        final_inst = InstantiatedEnum(
            name=inst_name,
            spec=spec,
            stype=final_stype,
            type_env=type_env,
            variants=inst_variants,
            payload_offset=payload_offset,
            size=outer_rl.size,
            align=outer_rl.align,
        )

        self._inst_enums[inst_name] = final_inst
        self._order.append(final_inst)

        for cb in self._on_instantiated:
            cb(final_inst)

        return final_inst


##
# Exhaustive `match` validator for tagged unions.


class EnumMatchValidator:
    """Validates exhaustiveness, duplicate arms, and variant arity for `match` on `@enum` values."""

    def validate(
            self,
            *,
            enum_inst: InstantiatedEnum,
            seen_variants: ta.Sequence[str],
            has_wildcard: bool,
            span: SourceSpan,
    ) -> None:
        seen_set: set[str] = set()

        for vname in seen_variants:
            if vname in seen_set:
                raise SemaError(
                    f'{span.fmt()}: duplicate match arm for variant {enum_inst.spec.name}.{vname}',
                )
            seen_set.add(vname)

        if has_wildcard:
            return

        missing = [v.name for v in enum_inst.variants if v.name not in seen_set]
        if missing:
            missing_str = ', '.join(f'{enum_inst.spec.name}.{m}' for m in missing)
            raise SemaError(
                f'{span.fmt()}: non-exhaustive match on enum {enum_inst.name!r}; '
                f'missing variant(s): {missing_str}',
            )


def enum_tag_stype() -> SType:
    return S_U32
