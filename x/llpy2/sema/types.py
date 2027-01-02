"""
Semantic type system (`SType`) and `CType` / generic monomorphization bridge for `x.llpy2`.

Unlike `paal.tools.c.types.CType`, `SType` preserves high-level semantic distinctions that C ABI layouts erase:
- `RefSType` (non-null, region-checked shared/mutable borrow) vs `PtrSType` (raw C-interop pointer)
- `StructSType` carrying affine ownership, borrow-view, and lexical-region flags + generic type-argument bindings
- `TypeParamSType` for uninstantiated generic templates before monomorphization
"""
import enum as py_enum
import types as py_types
import typing as ta

from paal.tools.c.types import C_BOOL
from paal.tools.c.types import C_DOUBLE
from paal.tools.c.types import C_FLOAT
from paal.tools.c.types import C_INT
from paal.tools.c.types import C_LONG
from paal.tools.c.types import C_SCHAR
from paal.tools.c.types import C_UCHAR
from paal.tools.c.types import C_UINT
from paal.tools.c.types import C_ULONG
from paal.tools.c.types import C_VOID
from paal.tools.c.types import C_VOID_PTR
from paal.tools.c.types import ArrayType
from paal.tools.c.types import CType
from paal.tools.c.types import EnumType
from paal.tools.c.types import FieldDecl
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
from paal.tools.c.types import is_float_type
from paal.tools.c.types import is_integer_type
from paal.tools.c.types import make_atomic
from paal.tools.c.types import strip_atomic
from paal.utils import dataclasses as dc
from paal.utils.abstract import Abstract

from ..errors import SemaError
from ..types import SCALAR_TYPES
from ..types import LlArrayType
from ..types import LlAtomicType
from ..types import LlFnPtrType
from ..types import LlGenericAlias
from ..types import LlPtrType
from ..types import LlScalarType
from ..types import StructSpec
from ..types import get_struct_spec


##
# Semantic type hierarchy.


class SType(Abstract):
    """Base class for `x.llpy2` semantic types."""


@dc.dataclass(frozen=True, slots=True)
class VoidSType(SType):
    pass


@dc.dataclass(frozen=True, slots=True)
class NoneSType(SType):
    """Unit type for Python `None` (used in `T | None` sum types and nullable pointers)."""


@dc.dataclass(frozen=True, slots=True)
class ScalarSType(SType):
    name: str
    ctype: CType
    enum_members: tuple[tuple[str, int], ...] = ()


@dc.dataclass(frozen=True, slots=True)
class PtrSType(SType):
    """Raw C-interop pointer (`Ptr[T]` / `ConstPtr[T]`)."""

    elem: SType
    is_const: bool = False


@dc.dataclass(frozen=True, slots=True)
class RefSType(SType):
    """Region-checked, non-null safe borrow (`Ref[T]` / `MutRef[T]`)."""

    elem: SType
    is_mut: bool = False


@dc.dataclass(frozen=True, slots=True)
class NullableSType(SType):
    """Zero-overhead pointer-niche representation for `Ptr[T] | None` and `Ref[T] | None` (`NULL` = `None`)."""

    elem: PtrSType | RefSType


@dc.dataclass(frozen=True, slots=True)
class ArraySType(SType):
    elem: SType
    length: int


@dc.dataclass(frozen=True, slots=True)
class AtomicSType(SType):
    elem: SType


@dc.dataclass(frozen=True, slots=True)
class SFuncSig:
    """Typed callable signature (used for direct calls, methods, externs, and `FnPtr`)."""

    params: tuple[tuple[str | None, SType], ...]
    ret: SType
    vararg: bool = False
    raises: tuple[SType, ...] = ()


@dc.dataclass(frozen=True, slots=True)
class FnPtrSType(SType):
    sig: SFuncSig


@dc.dataclass(frozen=True, slots=True)
class StructSType(SType):
    """Concrete (monomorphized or non-generic) struct/union/sum type backed by a `RecordRefType`."""

    name: str
    record_ref: RecordRefType
    affine: bool = False
    borrow: bool = False
    region: bool = False
    is_union: bool = False
    is_enum: bool = False
    is_sum: bool = False
    type_args: tuple[SType, ...] = ()
    origin_name: str | None = None


@dc.dataclass(frozen=True, slots=True)
class TypeParamSType(SType):
    """Uninstantiated generic type parameter (only exists inside generic templates before monomorphization)."""

    name: str


##
# Canonical singleton scalar semantic types.


S_VOID = VoidSType()
S_NONE = NoneSType()
S_BOOL = ScalarSType('bool_', C_BOOL)
S_I8 = ScalarSType('i8', C_SCHAR)
S_U32 = ScalarSType('u32', C_UINT)
S_I64 = ScalarSType('i64', C_LONG)
S_U64 = ScalarSType('u64', C_ULONG)
S_F32 = ScalarSType('f32', C_FLOAT)
S_F64 = ScalarSType('f64', C_DOUBLE)
S_VOID_PTR = PtrSType(S_VOID)
S_CSTR = PtrSType(S_I8, is_const=True)


##
# Type classification & deterministic name mangling for monomorphization.


def strip_atomic_st(ty: SType) -> SType:
    return ty.elem if isinstance(ty, AtomicSType) else ty


def decay_st(ty: SType) -> SType:
    raw = strip_atomic_st(ty)
    if isinstance(raw, ArraySType):
        return PtrSType(raw.elem)
    return raw


def is_ptr_like_st(ty: SType) -> bool:
    raw = decay_st(ty)
    return isinstance(raw, (PtrSType, RefSType, NullableSType))


def pointee_st(ty: SType) -> SType | None:
    raw = decay_st(ty)
    if isinstance(raw, (PtrSType, RefSType)):
        return raw.elem
    return None


def is_bool_st(ty: SType) -> bool:
    raw = strip_atomic_st(ty)
    if isinstance(raw, ScalarSType):
        it = as_int_type(raw.ctype)
        return it is not None and it.is_bool
    return False


def is_int_st(ty: SType) -> bool:
    raw = strip_atomic_st(ty)
    return isinstance(raw, ScalarSType) and is_integer_type(raw.ctype)


def is_float_st(ty: SType) -> bool:
    raw = strip_atomic_st(ty)
    return isinstance(raw, ScalarSType) and is_float_type(raw.ctype)


def is_borrow_carrying_st(ty: SType, struct_fields_fn: ta.Callable[[str], ta.Sequence[SType]] | None = None) -> bool:
    """Return True if a value of type `ty` carries a checked lexical borrow/region reference."""

    if isinstance(ty, RefSType):
        return True

    if isinstance(ty, NullableSType):
        return isinstance(ty.elem, RefSType)

    if isinstance(ty, ArraySType):
        return is_borrow_carrying_st(ty.elem, struct_fields_fn)

    if isinstance(ty, StructSType):
        if ty.borrow:
            return True
        if struct_fields_fn is not None:
            for fty in struct_fields_fn(ty.name):
                if is_borrow_carrying_st(fty, struct_fields_fn):
                    return True

    return False


def is_affine_st(ty: SType, struct_fields_fn: ta.Callable[[str], ta.Sequence[SType]] | None = None) -> bool:
    """Return True if a value of type `ty` has move-only affine ownership semantics."""

    if isinstance(ty, ArraySType):
        return is_affine_st(ty.elem, struct_fields_fn)

    if isinstance(ty, StructSType):
        if ty.affine or ty.region:
            return True
        if struct_fields_fn is not None:
            for fty in struct_fields_fn(ty.name):
                if is_affine_st(fty, struct_fields_fn):
                    return True

    return False


def is_region_st(ty: SType) -> bool:
    if isinstance(ty, RefSType):
        return is_region_st(ty.elem)
    return isinstance(ty, StructSType) and ty.region


def mangle_type(ty: SType) -> str:
    """Produce a valid C-identifier suffix for generic monomorphization (`Vec__u64`, `HashMap__u64__i64`)."""

    if isinstance(ty, VoidSType):
        return 'void'

    if isinstance(ty, NoneSType):
        return 'None'

    if isinstance(ty, ScalarSType):
        return ty.name

    if isinstance(ty, PtrSType):
        pref = 'CPtr_' if ty.is_const else 'Ptr_'
        return f'{pref}{mangle_type(ty.elem)}'

    if isinstance(ty, RefSType):
        pref = 'MutRef_' if ty.is_mut else 'Ref_'
        return f'{pref}{mangle_type(ty.elem)}'

    if isinstance(ty, NullableSType):
        return f'Opt_{mangle_type(ty.elem)}'

    if isinstance(ty, ArraySType):
        return f'Arr{ty.length}_{mangle_type(ty.elem)}'

    if isinstance(ty, AtomicSType):
        return f'Atom_{mangle_type(ty.elem)}'

    if isinstance(ty, StructSType):
        return ty.name

    if isinstance(ty, FnPtrSType):
        ps = '_'.join(mangle_type(pt) for _, pt in ty.sig.params)
        return f'Fn_{ps}_R_{mangle_type(ty.sig.ret)}'

    if isinstance(ty, TypeParamSType):
        return f'TP_{ty.name}'

    raise SemaError(f'cannot mangle semantic type: {ty!r}')


def mangle_generic(base_name: str, type_args: ta.Sequence[SType]) -> str:
    if not type_args:
        return base_name
    suffix = '__'.join(mangle_type(a) for a in type_args)
    return f'{base_name}__{suffix}'


##
# Unified `SType` <-> `CType` registry & struct monomorphizer.


@dc.dataclass(frozen=True, slots=True)
class InstantiatedStruct:
    """Concrete monomorphized struct entry with both `StructSType` and per-field semantic types."""

    name: str
    spec: StructSpec
    stype: StructSType
    type_env: ta.Mapping[str, SType]
    fields: tuple[tuple[str, int, SType], ...]  # (field_name, byte_offset, field_stype)


class SemaTypeSystem:
    """
    Central type registry mapping between `x.llpy2` descriptors, `SType`, C-imported headers, and `paal.tools.c.types`.
    Handles on-demand monomorphization of generic `@struct` types.
    """

    def __init__(self, records: RecordRegistry, layout: LayoutCalculator) -> None:
        super().__init__()

        self._records = records
        self._layout = layout
        self._c_records: dict[str, StructSType] = {}
        self._c_record_by_id: dict[int, StructSType] = {}
        self._inst_structs: dict[str, InstantiatedStruct] = {}
        self._generic_templates: dict[str, StructSpec] = {}
        self._inst_order: list[InstantiatedStruct] = []
        self._new_inst_callbacks: list[ta.Callable[[InstantiatedStruct], None]] = []
        self._enum_stypes: dict[str, StructSType] = {}
        self._enum_payload_stypes: dict[str, tuple[SType, ...]] = {}
        self._sum_stypes: dict[str, StructSType] = {}
        self._sum_variant_stypes: dict[str, tuple[SType, ...]] = {}
        self._enum_descriptor_resolver: ta.Callable[
            [ta.Any, ta.Mapping[str, ta.Any], ta.Mapping[str, SType]],
            SType | None,
        ] | None = None
        self._sum_descriptor_resolver: ta.Callable[
            [ta.Sequence[SType]],
            SType,
        ] | None = None

    def set_enum_descriptor_resolver(
            self,
            fn: ta.Callable[[ta.Any, ta.Mapping[str, ta.Any], ta.Mapping[str, SType]], SType | None],
    ) -> None:
        self._enum_descriptor_resolver = fn

    def set_sum_descriptor_resolver(
            self,
            fn: ta.Callable[[ta.Sequence[SType]], SType],
    ) -> None:
        self._sum_descriptor_resolver = fn

    def register_enum_stype(self, stype: StructSType, payload_stypes: ta.Sequence[SType]) -> None:
        self._enum_stypes[stype.name] = stype
        self._enum_payload_stypes[stype.name] = tuple(payload_stypes)

    def register_sum_stype(self, stype: StructSType, variant_stypes: ta.Sequence[SType]) -> None:
        self._sum_stypes[stype.name] = stype
        self._sum_variant_stypes[stype.name] = tuple(variant_stypes)

    @property
    def records(self) -> RecordRegistry:
        return self._records

    @property
    def layout(self) -> LayoutCalculator:
        return self._layout

    @property
    def instantiated_structs(self) -> ta.Sequence[InstantiatedStruct]:
        return self._inst_order

    def add_instantiation_callback(self, cb: ta.Callable[[InstantiatedStruct], None]) -> None:
        self._new_inst_callbacks.append(cb)

    def get_instantiated(self, name: str) -> InstantiatedStruct | None:
        return self._inst_structs.get(name)

    def lookup_struct(self, name: str) -> StructSType | None:
        if (inst := self._inst_structs.get(name)) is not None:
            return inst.stype

        if (est := self._enum_stypes.get(name)) is not None:
            return est

        if (sst := self._sum_stypes.get(name)) is not None:
            return sst

        return self._c_records.get(name)

    def lookup_template(self, name: str) -> StructSpec | None:
        return self._generic_templates.get(name)

    def register_template(self, spec: StructSpec) -> None:
        self._generic_templates[spec.name] = spec

    def register_c_record(self, name: str, ref: RecordRefType) -> StructSType:
        existing = self._c_record_by_id.get(ref.record_id)
        if existing is not None:
            self._c_records[name] = existing
            return existing
        st = StructSType(
            name=ref.tag or name,
            record_ref=ref,
            is_union=ref.is_union,
        )
        self._c_records[name] = st
        self._c_record_by_id[ref.record_id] = st
        return st

    def field_stypes_of(self, struct_name: str) -> tuple[SType, ...]:
        inst = self._inst_structs.get(struct_name)
        if inst is not None:
            return tuple(fty for _, _, fty in inst.fields)

        ep = self._enum_payload_stypes.get(struct_name)
        if ep is not None:
            return ep

        sp = self._sum_variant_stypes.get(struct_name)
        if sp is not None:
            return sp

        return ()

    def field_info(self, st: StructSType, field_name: str) -> tuple[int, SType]:
        inst = self._inst_structs.get(st.name)
        if inst is not None:
            for fname, off, fty in inst.fields:
                if fname == field_name:
                    return off, fty
            raise SemaError(f'struct {st.name!r} has no field {field_name!r}')

        rl = self._layout.record_layout(st.record_ref.record_id)
        fl = rl.by_name.get(field_name)
        if fl is None:
            raise SemaError(f'C struct {st.name!r} has no field {field_name!r}')
        return fl.offset, self.from_ctype(fl.ty)

    def instantiate_struct(
            self,
            spec: StructSpec,
            type_args: ta.Sequence[SType],
            ns: ta.Mapping[str, ta.Any],
            resolve_expr_fn: ta.Callable[[ta.Any, ta.Mapping[str, ta.Any], ta.Mapping[str, SType]], SType],
    ) -> InstantiatedStruct:
        """Resolve a concrete or generic `@struct` specification into a registered `InstantiatedStruct`."""

        if len(type_args) != len(spec.type_params):
            raise SemaError(
                f'struct {spec.name!r} expects {len(spec.type_params)} type argument(s), got {len(type_args)}',
            )

        inst_name = mangle_generic(spec.name, type_args)
        existing = self._inst_structs.get(inst_name)
        if existing is not None:
            return existing

        self._generic_templates[spec.name] = spec

        ref = self._records.declare(inst_name, is_union=spec.is_union)
        stype = StructSType(
            name=inst_name,
            record_ref=ref,
            affine=spec.affine or spec.region,
            borrow=spec.borrow,
            region=spec.region,
            is_union=spec.is_union,
            type_args=tuple(type_args),
            origin_name=spec.name,
        )

        type_env: dict[str, SType] = dict(zip(spec.type_params, type_args))
        # Register placeholder early so self-referential pointer fields (`Ptr[Node[T]]`) resolve cleanly!
        placeholder = InstantiatedStruct(
            name=inst_name,
            spec=spec,
            stype=stype,
            type_env=type_env,
            fields=(),
        )
        self._inst_structs[inst_name] = placeholder

        local_ns = dict(ns)
        local_ns[spec.name] = spec.cls

        field_stypes: list[tuple[str, SType]] = []
        c_fields: list[FieldDecl] = []
        for f in (*spec.prefix_fields, *spec.fields):
            fty = resolve_expr_fn(f.type_expr, local_ns, type_env)
            field_stypes.append((f.name, fty))
            c_fields.append(FieldDecl(name=f.name, ty=self.to_ctype(fty)))

        if not c_fields:
            c_fields.append(FieldDecl(name='_empty', ty=C_UCHAR))

        self._records.define(ref.record_id, c_fields, align_override=spec.align, is_packed=spec.packed)
        rl = self._layout.record_layout(ref.record_id)

        # Propagate transitive affine/borrow flags from fields.
        trans_affine = stype.affine or any(
            is_affine_st(fty, self.field_stypes_of) for _, fty in field_stypes
        )
        trans_borrow = stype.borrow or any(
            is_borrow_carrying_st(fty, self.field_stypes_of) for _, fty in field_stypes
        )
        if trans_affine != stype.affine or trans_borrow != stype.borrow:
            stype = dc.replace(stype, affine=trans_affine, borrow=trans_borrow)

        resolved_fields = tuple(
            (fname, rl.by_name[fname].offset, fty)
            for fname, fty in field_stypes
        )
        final_inst = InstantiatedStruct(
            name=inst_name,
            spec=spec,
            stype=stype,
            type_env=type_env,
            fields=resolved_fields,
        )
        self._inst_structs[inst_name] = final_inst
        self._inst_order.append(final_inst)

        for cb in self._new_inst_callbacks:
            cb(final_inst)

        return final_inst

    def to_ctype(self, ty: SType) -> CType:
        if isinstance(ty, (VoidSType, NoneSType)):
            return C_VOID

        if isinstance(ty, ScalarSType):
            return ty.ctype

        if isinstance(ty, PtrSType):
            return PtrType(self.to_ctype(ty.elem), is_const=ty.is_const)

        if isinstance(ty, RefSType):
            return PtrType(self.to_ctype(ty.elem), is_const=not ty.is_mut)

        if isinstance(ty, NullableSType):
            return self.to_ctype(ty.elem)

        if isinstance(ty, ArraySType):
            return ArrayType(self.to_ctype(ty.elem), ty.length)

        if isinstance(ty, AtomicSType):
            return make_atomic(self.to_ctype(ty.elem))

        if isinstance(ty, StructSType):
            return ty.record_ref

        if isinstance(ty, FnPtrSType):
            return PtrType(self.sig_to_func_type(ty.sig))

        raise SemaError(f'cannot lower uninstantiated or unknown SType to CType: {ty!r}')

    def sig_to_func_type(self, sig: SFuncSig) -> FuncType:
        return FuncType(
            ret=self.to_ctype(sig.ret),
            params=tuple(FuncParamType(name, self.to_ctype(pt)) for name, pt in sig.params),
            vararg=sig.vararg,
        )

    def from_ctype(self, ty: CType) -> SType:
        raw = strip_atomic(ty)
        is_atom = raw is not ty

        inner = self._from_ctype_inner(raw)
        return AtomicSType(inner) if is_atom else inner

    def _from_ctype_inner(self, ty: CType) -> SType:
        if isinstance(ty, VoidType):
            return S_VOID

        if isinstance(ty, IntType):
            if ty.is_bool:
                return S_BOOL
            sz = self._layout.size_of(ty)
            name = f'{"i" if ty.signed else "u"}{sz * 8}'
            return ScalarSType(name, ty)

        if isinstance(ty, EnumType):
            return ScalarSType('i32', ty.underlying)

        if isinstance(ty, FloatType):
            if ty.kind is FloatKind.FLOAT:
                return S_F32
            return S_F64

        if isinstance(ty, PtrType):
            if isinstance(ty.pointee, FuncType):
                return FnPtrSType(self.sig_from_func_type(ty.pointee))
            return PtrSType(self.from_ctype(ty.pointee), is_const=ty.is_const)

        if isinstance(ty, ArrayType):
            return ArraySType(self.from_ctype(ty.elem), ty.length or 0)

        if isinstance(ty, RecordRefType):
            if (existing := self._c_record_by_id.get(ty.record_id)) is not None:
                return existing
            if ty.tag and (inst := self._inst_structs.get(ty.tag)) is not None:
                return inst.stype
            return StructSType(name=ty.tag or f'rec_{ty.record_id}', record_ref=ty, is_union=ty.is_union)

        if isinstance(ty, FuncType):
            return FnPtrSType(self.sig_from_func_type(ty))

        raise SemaError(f'unsupported CType for SType conversion: {ty!r}')

    def sig_from_func_type(self, ft: FuncType) -> SFuncSig:
        return SFuncSig(
            params=tuple((p.name, self.from_ctype(p.ty)) for p in ft.params),
            ret=self.from_ctype(ft.ret),
            vararg=ft.vararg,
        )

    def size_of(self, ty: SType) -> int:
        if isinstance(ty, NoneSType):
            return 0
        return self._layout.size_of(self.to_ctype(ty))

    def align_of(self, ty: SType) -> int:
        if isinstance(ty, NoneSType):
            return 1
        return self._layout.align_of(self.to_ctype(ty))

    def common_arith_type(self, a: SType, b: SType) -> SType:
        a = strip_atomic_st(a)
        b = strip_atomic_st(b)

        if is_float_st(a) or is_float_st(b):
            if isinstance(a, ScalarSType) and a.ctype == C_DOUBLE:
                return S_F64
            if isinstance(b, ScalarSType) and b.ctype == C_DOUBLE:
                return S_F64
            return S_F32

        if a == b:
            return a

        sa = self.size_of(a)
        sb = self.size_of(b)
        if sa != sb:
            return a if sa > sb else b

        if isinstance(a, ScalarSType):
            ia = as_int_type(a.ctype)
            if ia is not None and not ia.signed:
                return a
        return b

    def descriptor_to_stype(
            self,
            desc: ta.Any,
            ns: ta.Mapping[str, ta.Any],
            type_env: ta.Mapping[str, SType],
            resolve_str_fn: ta.Callable[[str, ta.Mapping[str, ta.Any], ta.Mapping[str, SType]], SType],
    ) -> SType:
        """Convert a runtime type descriptor (`LlScalarType`, `LlPtrType`, `LlGenericAlias`, etc.) to `SType`."""

        if desc is None or desc is type(None):
            return S_VOID

        if isinstance(desc, ta.TypeAliasType):
            return self.descriptor_to_stype(desc.__value__, ns, type_env, resolve_str_fn)

        if isinstance(desc, type) and issubclass(desc, py_enum.IntEnum):
            members = tuple((m.name, int(m.value)) for m in desc)
            return ScalarSType(desc.__name__, C_INT, enum_members=members)

        if isinstance(desc, py_types.UnionType) or ta.get_origin(desc) is ta.Union:
            if self._sum_descriptor_resolver is None:
                raise SemaError(f'union type {desc!r} requires SumTypeRegistry')
            variants: list[SType] = []
            for a in ta.get_args(desc):
                if a is None or a is type(None):
                    variants.append(S_NONE)
                else:
                    variants.append(self.descriptor_to_stype(a, ns, type_env, resolve_str_fn))
            return self._sum_descriptor_resolver(variants)

        if isinstance(desc, SType):
            return desc

        if isinstance(desc, ta.TypeVar):
            if desc.__name__ in type_env:
                return type_env[desc.__name__]
            return TypeParamSType(desc.__name__)

        if isinstance(desc, CType):
            return self.from_ctype(desc)

        if isinstance(desc, LlScalarType):
            if desc.ctype == C_VOID:
                return S_VOID
            return ScalarSType(desc.name, desc.ctype)

        if isinstance(desc, LlPtrType):
            elem = self.descriptor_to_stype(desc.elem, ns, type_env, resolve_str_fn)
            if desc.is_ref:
                return RefSType(elem, is_mut=desc.is_mut)
            return PtrSType(elem, is_const=desc.is_const)

        if isinstance(desc, LlArrayType):
            elem = self.descriptor_to_stype(desc.elem, ns, type_env, resolve_str_fn)
            return ArraySType(elem, desc.length)

        if isinstance(desc, LlAtomicType):
            elem = self.descriptor_to_stype(desc.elem, ns, type_env, resolve_str_fn)
            return AtomicSType(elem)

        if isinstance(desc, LlFnPtrType):
            params = tuple((None, self.descriptor_to_stype(p, ns, type_env, resolve_str_fn)) for p in desc.params)
            ret = self.descriptor_to_stype(desc.ret, ns, type_env, resolve_str_fn)
            return FnPtrSType(SFuncSig(params=params, ret=ret, vararg=desc.vararg))

        if isinstance(desc, LlGenericAlias):
            if self._enum_descriptor_resolver is not None:
                if (enum_ty := self._enum_descriptor_resolver(desc, ns, type_env)) is not None:
                    return enum_ty

            sp = get_struct_spec(desc.origin)
            if sp is None:
                raise SemaError(f'generic alias origin {desc.origin!r} is not an @ll.struct or @ll.enum')
            targs = tuple(self.descriptor_to_stype(a, ns, type_env, resolve_str_fn) for a in desc.args)
            return self.instantiate_struct(
                sp,
                targs,
                ns,
                lambda expr, lns, tenv: self.descriptor_to_stype(expr, lns, tenv, resolve_str_fn),
            ).stype

        if self._enum_descriptor_resolver is not None:
            if (enum_ty := self._enum_descriptor_resolver(desc, ns, type_env)) is not None:
                return enum_ty

        if isinstance(desc, StructSpec):
            return self.instantiate_struct(
                desc,
                (),
                ns,
                lambda expr, lns, tenv: self.descriptor_to_stype(expr, lns, tenv, resolve_str_fn),
            ).stype

        if (sp := get_struct_spec(desc)) is not None:
            if sp.type_params:
                raise SemaError(f'generic struct {sp.name!r} used without type arguments')
            return self.instantiate_struct(
                sp,
                (),
                ns,
                lambda expr, lns, tenv: self.descriptor_to_stype(expr, lns, tenv, resolve_str_fn),
            ).stype

        if isinstance(desc, str):
            return resolve_str_fn(desc, ns, type_env)

        # Handle `types.GenericAlias` or `typing._GenericAlias` (e.g. `Vec[T]` inside PEP 695 class annotations).
        origin = ta.get_origin(desc)
        if origin is not None:
            if (sp := get_struct_spec(origin)) is not None:
                targs = tuple(self.descriptor_to_stype(a, ns, type_env, resolve_str_fn) for a in ta.get_args(desc))
                return self.instantiate_struct(
                    sp,
                    targs,
                    ns,
                    lambda expr, lns, tenv: self.descriptor_to_stype(expr, lns, tenv, resolve_str_fn),
                ).stype

        raise SemaError(f'unsupported llpy2 type descriptor: {desc!r}')


def is_c_void_ptr_st(ty: SType) -> bool:
    return isinstance(ty, PtrSType) and isinstance(ty.elem, VoidSType)


def scalar_name_to_stype(name: str) -> SType | None:
    if name in ('void', 'None'):
        return S_VOID
    sc = SCALAR_TYPES.get(name)
    if sc is None:
        return None
    if sc.ctype == C_VOID:
        return S_VOID
    if sc.ctype == C_VOID_PTR:
        return S_VOID_PTR
    return ScalarSType(sc.name, sc.ctype)
