"""
Structural Pythonic sum types (`T | None`, `A | B`) and zero-cost error-return unions (`ErrReturnSpec`).

Compiles Python PEP 604 union annotations directly to minimal C-ABI layouts:
- `Ptr[T] | None` and `Ref[T] | None` / `MutRef[T] | None` -> 8-byte pointer-niche `NullableSType` (`NULL` = `None`).
- General `T | None` and `A | B | C` -> canonical tagged union `{u32 _tag; union { ... } _payload}` where `A | B` and
  `B | A` share identical layout, `None` is always tag 0, and 0-field `@struct` variants occupy zero payload bytes.
- Functions with `@raises(E1, ...)` -> canonical error-return `{u32 _tag; union { T _ok; E1 _e1; ... }}` (tag 0 = OK).
"""
import typing as ta

from paal.tools.c.types import C_UINT
from paal.tools.c.types import CType
from paal.tools.c.types import FieldDecl
from paal.tools.c.types import LayoutCalculator
from paal.tools.c.types import RecordRegistry
from paal.utils import dataclasses as dc

from .types import S_NONE
from .types import NoneSType
from .types import NullableSType
from .types import PtrSType
from .types import RefSType
from .types import StructSType
from .types import SType
from .types import VoidSType
from .types import is_affine_st
from .types import is_borrow_carrying_st
from .types import mangle_type


ToCtypeFn: ta.TypeAlias = ta.Callable[[SType], CType]
FieldStypesFn: ta.TypeAlias = ta.Callable[[str], ta.Sequence[SType]]
IsEmptyStructFn: ta.TypeAlias = ta.Callable[[str], bool]


##
# Canonical descriptors for structural sum types & error-return records.


@dc.dataclass(frozen=True, slots=True)
class SumVariantSpec:
    tag: int
    ty: SType
    payload_offset: int
    is_unit: bool


@dc.dataclass(frozen=True, slots=True)
class InstantiatedSum:
    name: str
    stype: StructSType
    variants: tuple[SumVariantSpec, ...]
    payload_offset: int
    size: int
    align: int

    def variant_for(self, ty: SType) -> SumVariantSpec | None:
        for v in self.variants:
            if v.ty == ty:
                return v
        return None

    def tag_of(self, ty: SType) -> int | None:
        v = self.variant_for(ty)
        return v.tag if v is not None else None

    @property
    def has_none(self) -> bool:
        return any(isinstance(v.ty, NoneSType) for v in self.variants)

    @property
    def non_none_variants(self) -> tuple[SumVariantSpec, ...]:
        return tuple(v for v in self.variants if not isinstance(v.ty, NoneSType))


@dc.dataclass(frozen=True, slots=True)
class ErrReturnSpec:
    """Zero-cost C-ABI return struct `{u32 _tag; union { T _ok; E_i _err_i; }}` for `@raises(...)` functions."""

    name: str
    stype: StructSType
    ok_ty: SType
    ok_offset: int
    ok_is_unit: bool
    error_variants: tuple[SumVariantSpec, ...]  # tags 1..N
    payload_offset: int
    size: int
    align: int

    def error_for(self, err_ty: SType) -> SumVariantSpec | None:
        for ev in self.error_variants:
            if ev.ty == err_ty:
                return ev
        return None


##
# Constructor-injected registry for canonical sum types and error returns.


class SumTypeRegistry:
    """Canonicalizes structural Python unions (`A | B`, `T | None`) and `@raises(...)` return unions."""

    def __init__(
            self,
            *,
            records: RecordRegistry,
            layout: LayoutCalculator,
            to_ctype: ToCtypeFn,
            field_stypes_of: FieldStypesFn,
            is_empty_struct: IsEmptyStructFn,
    ) -> None:
        super().__init__()

        self._records = records
        self._layout = layout
        self._to_ctype = to_ctype
        self._field_stypes_of = field_stypes_of
        self._is_empty_struct = is_empty_struct

        self._sums: dict[str, InstantiatedSum] = {}
        self._sum_order: list[InstantiatedSum] = []
        self._err_rets: dict[str, ErrReturnSpec] = {}
        self._err_ret_order: list[ErrReturnSpec] = []
        self._on_instantiated: list[ta.Callable[[InstantiatedSum], None]] = []

    def add_instantiation_callback(self, cb: ta.Callable[[InstantiatedSum], None]) -> None:
        self._on_instantiated.append(cb)

    @property
    def instantiated_sums(self) -> ta.Sequence[InstantiatedSum]:
        return self._sum_order

    @property
    def instantiated_err_returns(self) -> ta.Sequence[ErrReturnSpec]:
        return self._err_ret_order

    def lookup_sum(self, name: str) -> InstantiatedSum | None:
        return self._sums.get(name)

    def variant_stypes_of(self, sum_name: str) -> tuple[SType, ...]:
        inst = self._sums.get(sum_name)
        if inst is None:
            return ()
        return tuple(v.ty for v in inst.variants if not isinstance(v.ty, NoneSType))

    def is_unit_variant(self, ty: SType) -> bool:
        if isinstance(ty, (NoneSType, VoidSType)):
            return True
        if isinstance(ty, StructSType) and not ty.is_enum and not ty.is_sum:
            return self._is_empty_struct(ty.name)
        return False

    def flatten_variants(self, raw: ta.Sequence[SType]) -> tuple[SType, ...]:
        flat: list[SType] = []
        for ty in raw:
            if isinstance(ty, VoidSType):
                flat.append(S_NONE)
            elif isinstance(ty, NullableSType):
                flat.append(S_NONE)
                flat.append(ty.elem)
            elif isinstance(ty, StructSType) and ty.is_sum:
                inst = self._sums.get(ty.name)
                if inst is not None:
                    for v in inst.variants:
                        flat.append(v.ty)
                else:
                    flat.append(ty)
            else:
                flat.append(ty)

        # Deduplicate and canonicalize order (`None` always first at tag 0, then sorted by mangled name).
        seen: dict[SType, None] = {}
        for ft in flat:
            seen[ft] = None

        unique = list(seen.keys())
        unique.sort(key=lambda t: (0 if isinstance(t, NoneSType) else 1, mangle_type(t)))
        return tuple(unique)

    def make_union(self, raw_variants: ta.Sequence[SType]) -> SType:
        variants = self.flatten_variants(raw_variants)
        if len(variants) == 1:
            return variants[0]

        # Pointer-niche optimization: `Ptr[T] | None` and `Ref[T] | None` fit in a single 8-byte pointer!
        if len(variants) == 2 and isinstance(variants[0], NoneSType) and isinstance(variants[1], (PtrSType, RefSType)):
            return NullableSType(variants[1])

        name = 'Union__' + '__'.join(mangle_type(v) for v in variants)
        existing = self._sums.get(name)
        if existing is not None:
            return existing.stype

        outer_ref = self._records.declare(name, is_union=False)
        union_fields: list[FieldDecl] = []
        for idx, vty in enumerate(variants):
            if self.is_unit_variant(vty):
                continue
            union_fields.append(FieldDecl(name=f'_v{idx}', ty=self._to_ctype(vty)))

        outer_fields: list[FieldDecl] = [FieldDecl(name='_tag', ty=C_UINT)]
        if union_fields:
            union_ref = self._records.declare(f'{name}__payload', is_union=True)
            self._records.define(union_ref.record_id, union_fields)
            outer_fields.append(FieldDecl(name='_payload', ty=union_ref))

        self._records.define(outer_ref.record_id, outer_fields)
        outer_rl = self._layout.record_layout(outer_ref.record_id)
        payload_offset = outer_rl.by_name['_payload'].offset if union_fields else 0

        vspecs = tuple(
            SumVariantSpec(
                tag=idx,
                ty=vty,
                payload_offset=0 if self.is_unit_variant(vty) else payload_offset,
                is_unit=self.is_unit_variant(vty),
            )
            for idx, vty in enumerate(variants)
        )

        def _all_fields(sname: str) -> ta.Sequence[SType]:
            if sname == name:
                return tuple(v.ty for v in vspecs if not isinstance(v.ty, NoneSType))
            sv = self.variant_stypes_of(sname)
            if sv:
                return sv
            return self._field_stypes_of(sname)

        trans_affine = any(
            not isinstance(v.ty, NoneSType) and is_affine_st(v.ty, _all_fields)
            for v in vspecs
        )
        trans_borrow = any(
            not isinstance(v.ty, NoneSType) and is_borrow_carrying_st(v.ty, _all_fields)
            for v in vspecs
        )

        stype = StructSType(
            name=name,
            record_ref=outer_ref,
            affine=trans_affine,
            borrow=trans_borrow,
            is_sum=True,
        )
        inst = InstantiatedSum(
            name=name,
            stype=stype,
            variants=vspecs,
            payload_offset=payload_offset,
            size=outer_rl.size,
            align=outer_rl.align,
        )
        self._sums[name] = inst
        self._sum_order.append(inst)

        for cb in self._on_instantiated:
            cb(inst)

        return stype

    def canonicalize_error_types(self, raw_errors: ta.Sequence[SType]) -> tuple[SType, ...]:
        seen: dict[SType, None] = {}
        for e in raw_errors:
            if isinstance(e, StructSType) and e.is_sum:
                inst = self._sums.get(e.name)
                if inst is not None:
                    for v in inst.variants:
                        if not isinstance(v.ty, NoneSType):
                            seen[v.ty] = None
                    continue
            seen[e] = None
        out = list(seen.keys())
        out.sort(key=mangle_type)
        return tuple(out)

    def make_err_return(self, ok_ty: SType, raw_errors: ta.Sequence[SType]) -> ErrReturnSpec:
        errors = self.canonicalize_error_types(raw_errors)
        name = '__ErrRet__' + mangle_type(ok_ty) + '__E__' + '__'.join(mangle_type(e) for e in errors)
        existing = self._err_rets.get(name)
        if existing is not None:
            return existing

        outer_ref = self._records.declare(name, is_union=False)
        ok_is_unit = self.is_unit_variant(ok_ty)
        union_fields: list[FieldDecl] = []
        if not ok_is_unit:
            union_fields.append(FieldDecl(name='_ok', ty=self._to_ctype(ok_ty)))

        for idx, ety in enumerate(errors, start=1):
            if not self.is_unit_variant(ety):
                union_fields.append(FieldDecl(name=f'_e{idx}', ty=self._to_ctype(ety)))

        outer_fields: list[FieldDecl] = [FieldDecl(name='_tag', ty=C_UINT)]
        if union_fields:
            union_ref = self._records.declare(f'{name}__payload', is_union=True)
            self._records.define(union_ref.record_id, union_fields)
            outer_fields.append(FieldDecl(name='_payload', ty=union_ref))

        self._records.define(outer_ref.record_id, outer_fields)
        outer_rl = self._layout.record_layout(outer_ref.record_id)
        payload_offset = outer_rl.by_name['_payload'].offset if union_fields else 0

        err_variants = tuple(
            SumVariantSpec(
                tag=idx,
                ty=ety,
                payload_offset=0 if self.is_unit_variant(ety) else payload_offset,
                is_unit=self.is_unit_variant(ety),
            )
            for idx, ety in enumerate(errors, start=1)
        )

        stype = StructSType(
            name=name,
            record_ref=outer_ref,
            affine=False,
            borrow=is_borrow_carrying_st(ok_ty, self._field_stypes_of),
        )
        spec = ErrReturnSpec(
            name=name,
            stype=stype,
            ok_ty=ok_ty,
            ok_offset=0 if ok_is_unit else payload_offset,
            ok_is_unit=ok_is_unit,
            error_variants=err_variants,
            payload_offset=payload_offset,
            size=outer_rl.size,
            align=outer_rl.align,
        )
        self._err_rets[name] = spec
        self._err_ret_order.append(spec)
        return spec
