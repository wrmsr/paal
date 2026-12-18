# ruff: noqa: I001
from .. import dataclasses as _dc

lazy from .api._runtime import (
    RecursiveProxyMarshaler as RecursiveProxyMarshaler,
    RecursiveProxyUnmarshaler as RecursiveProxyUnmarshaler,
    RuntimeImpl as RuntimeImpl,
    make_runtime as make_runtime,
)
lazy from .api.configs import (
    Config as Config,
    ConfigRegistry as ConfigRegistry,
    ConfigValues as ConfigValues,
    ConfigsGetter as ConfigsGetter,
    LazyInit as LazyInit,
    UniqueConfig as UniqueConfig,
)
lazy from .api.contexts import (
    BaseContext as BaseContext,
    BaseFactoryContext as BaseFactoryContext,
    BaseOpContext as BaseOpContext,
    MarshalContext as MarshalContext,
    MarshalFactoryContext as MarshalFactoryContext,
    UnmarshalContext as UnmarshalContext,
    UnmarshalFactoryContext as UnmarshalFactoryContext,
)
lazy from .api.errors import (
    ConfigRegistrySealedError as ConfigRegistrySealedError,
    ForbiddenError as ForbiddenError,
    ForbiddenTypeError as ForbiddenTypeError,
    MarshalError as MarshalError,
    UnhandledTypeError as UnhandledTypeError,
)
lazy from .api.funcs import (
    FuncMarshaler as FuncMarshaler,
    FuncMarshalerFactory as FuncMarshalerFactory,
    FuncUnmarshaler as FuncUnmarshaler,
    FuncUnmarshalerFactory as FuncUnmarshalerFactory,
)
lazy from .api.marshaling import (
    Marshaling as Marshaling,
    RuntimeMarshaling as RuntimeMarshaling,
    SimpleMarshaling as SimpleMarshaling,
)
lazy from .api.naming import (
    CasingNaming as CasingNaming,
    NamedCasing as NamedCasing,
    Naming as Naming,
    as_naming as as_naming,
    translate_name as translate_name,
)
lazy from .api.options import (
    DEFAULT_MARSHAL_OPTIONS as DEFAULT_MARSHAL_OPTIONS,
    MarshalOptions as MarshalOptions,
)
lazy from .api.reflect import (
    ReflectOverride as ReflectOverride,
)
lazy from .api.runtime import (
    Runtime as Runtime,
)
lazy from .api.specs import (
    InternalSpec as InternalSpec,
    Spec as Spec,
)
lazy from .api.types import (
    DuplexFactory as DuplexFactory,
    DuplexHandler as DuplexHandler,
    Factory as Factory,
    Handler as Handler,
    Marshaler as Marshaler,
    MarshalerFactory as MarshalerFactory,
    Unmarshaler as Unmarshaler,
    UnmarshalerFactory as UnmarshalerFactory,
)
lazy from .api.values import (
    Value as Value,
)
lazy from .api.vias import (
    MarshalVia as MarshalVia,
    UnmarshalVia as UnmarshalVia,
    kw_marshal_unmarshal_via as kw_marshal_unmarshal_via,
    kw_marshal_via as kw_marshal_via,
    kw_unmarshal_via as kw_unmarshal_via,
    set_marshal_via as set_marshal_via,
    set_unmarshal_via as set_unmarshal_via,
)
lazy from .composite.aliases import (
    TypeAliasMarshalerFactory as TypeAliasMarshalerFactory,
    TypeAliasUnmarshalerFactory as TypeAliasUnmarshalerFactory,
)
lazy from .composite.iterables import (
    IterableMarshaler as IterableMarshaler,
    IterableMarshalerFactory as IterableMarshalerFactory,
    IterableUnmarshaler as IterableUnmarshaler,
    IterableUnmarshalerFactory as IterableUnmarshalerFactory,
)
lazy from .composite.literals import (
    LiteralMarshaler as LiteralMarshaler,
    LiteralMarshalerFactory as LiteralMarshalerFactory,
    LiteralUnmarshaler as LiteralUnmarshaler,
    LiteralUnmarshalerFactory as LiteralUnmarshalerFactory,
)
lazy from .composite.mappings import (
    MappingMarshaler as MappingMarshaler,
    MappingMarshalerFactory as MappingMarshalerFactory,
    MappingUnmarshaler as MappingUnmarshaler,
    MappingUnmarshalerFactory as MappingUnmarshalerFactory,
)
lazy from .composite.maybes import (
    MaybeMarshaler as MaybeMarshaler,
    MaybeMarshalerFactory as MaybeMarshalerFactory,
    MaybeUnmarshaler as MaybeUnmarshaler,
    MaybeUnmarshalerFactory as MaybeUnmarshalerFactory,
)
lazy from .composite.newtypes import (
    NewtypeMarshalerFactory as NewtypeMarshalerFactory,
    NewtypeUnmarshalerFactory as NewtypeUnmarshalerFactory,
)
lazy from .composite.optionals import (
    OptionalMarshaler as OptionalMarshaler,
    OptionalMarshalerFactory as OptionalMarshalerFactory,
    OptionalUnmarshaler as OptionalUnmarshaler,
    OptionalUnmarshalerFactory as OptionalUnmarshalerFactory,
)
lazy from .composite.tuples import (
    FixedTupleMarshaler as FixedTupleMarshaler,
    FixedTupleUnmarshaler as FixedTupleUnmarshaler,
    TupleMarshalerFactory as TupleMarshalerFactory,
    TupleUnmarshalerFactory as TupleUnmarshalerFactory,
    VariadicTupleMarshaler as VariadicTupleMarshaler,
    VariadicTupleUnmarshaler as VariadicTupleUnmarshaler,
)
lazy from .composite.unions.literals import (
    LiteralUnionMarshaler as LiteralUnionMarshaler,
    LiteralUnionMarshalerFactory as LiteralUnionMarshalerFactory,
    LiteralUnionUnmarshaler as LiteralUnionUnmarshaler,
    LiteralUnionUnmarshalerFactory as LiteralUnionUnmarshalerFactory,
)
lazy from .composite.unions.primitives import (
    PRIMITIVE_UNION_TYPES as PRIMITIVE_UNION_TYPES,
    PrimitiveUnionMarshaler as PrimitiveUnionMarshaler,
    PrimitiveUnionMarshalerFactory as PrimitiveUnionMarshalerFactory,
    PrimitiveUnionUnmarshaler as PrimitiveUnionUnmarshaler,
    PrimitiveUnionUnmarshalerFactory as PrimitiveUnionUnmarshalerFactory,
)
lazy from .factories.filtered import (
    FilteredMarshalerFactory as FilteredMarshalerFactory,
    FilteredUnmarshalerFactory as FilteredUnmarshalerFactory,
)
lazy from .factories.multi import (
    MultiMarshalerFactory as MultiMarshalerFactory,
    MultiUnmarshalerFactory as MultiUnmarshalerFactory,
)
lazy from .factories.typemap import (
    TypeMapDuplexFactory as TypeMapDuplexFactory,
    TypeMapMarshalerFactory as TypeMapMarshalerFactory,
    TypeMapUnmarshalerFactory as TypeMapUnmarshalerFactory,
)
lazy from .factories.vias import (
    ViaConfigMarshalerFactory as ViaConfigMarshalerFactory,
    ViaConfigUnmarshalerFactory as ViaConfigUnmarshalerFactory,
    ViaMetadataMarshalerFactory as ViaMetadataMarshalerFactory,
    ViaMetadataUnmarshalerFactory as ViaMetadataUnmarshalerFactory,
)
lazy from .globals import (
    global_config_registry as global_config_registry,
    global_marshaling as global_marshaling,
    global_runtime as global_runtime,
    marshal as marshal,
    new_marshaling as new_marshaling,
    unmarshal as unmarshal,
)
lazy from .objects.api import (
    DEFAULT_FIELD_OPTIONS as DEFAULT_FIELD_OPTIONS,
    DEFAULT_OBJECT_OPTIONS as DEFAULT_OBJECT_OPTIONS,
    FieldOptions as FieldOptions,
    ObjectOptions as ObjectOptions,
    ObjectSpecials as ObjectSpecials,
)
lazy from .objects.dataclasses import (
    DataclassFactory as DataclassFactory,
    DataclassMarshalerFactory as DataclassMarshalerFactory,
    DataclassUnmarshalerFactory as DataclassUnmarshalerFactory,
    get_dataclass_field_infos as get_dataclass_field_infos,
    get_dataclass_object_spec as get_dataclass_object_spec,
    get_dataclass_options as get_dataclass_options,
)
lazy from .objects.helpers import (
    dc_field_options as dc_field_options,
    update_field_options as update_field_options,
    update_object_options as update_object_options,
)
lazy from .objects.infos import (
    FieldInfo as FieldInfo,
    FieldInfos as FieldInfos,
)
lazy from .objects.marshal import (
    ObjectMarshaler as ObjectMarshaler,
    ObjectMarshalerFactory as ObjectMarshalerFactory,
    SimpleObjectMarshalerFactory as SimpleObjectMarshalerFactory,
)
lazy from .objects.namedtuples import (
    NamedtupleFactory as NamedtupleFactory,
    NamedtupleMarshalerFactory as NamedtupleMarshalerFactory,
    NamedtupleUnmarshalerFactory as NamedtupleUnmarshalerFactory,
    get_namedtuple_field_infos as get_namedtuple_field_infos,
)
lazy from .objects.specs import (
    ObjectSpec as ObjectSpec,
)
lazy from .objects.unmarshal import (
    ObjectUnmarshaler as ObjectUnmarshaler,
    ObjectUnmarshalerFactory as ObjectUnmarshalerFactory,
    SimpleObjectUnmarshalerFactory as SimpleObjectUnmarshalerFactory,
)
lazy from .polymorphism.api import (
    ConfigsSubtypeSource as ConfigsSubtypeSource,
    DisjointPolymorphism as DisjointPolymorphism,
    ExplicitSubtypeSource as ExplicitSubtypeSource,
    FieldTypeTagging as FieldTypeTagging,
    Polymorphism as Polymorphism,
    PolymorphismSubtypeError as PolymorphismSubtypeError,
    PolymorphismSuffixError as PolymorphismSuffixError,
    PolymorphismTagError as PolymorphismTagError,
    PolymorphismTaggingError as PolymorphismTaggingError,
    SubclassesSubtypeSource as SubclassesSubtypeSource,
    SubtypeConfig as SubtypeConfig,
    SubtypeInfo as SubtypeInfo,
    SubtypeInfos as SubtypeInfos,
    SubtypeSource as SubtypeSource,
    SuffixStripping as SuffixStripping,
    TypeTagging as TypeTagging,
    WrapperTypeTagging as WrapperTypeTagging,
    as_suffix_stripping as as_suffix_stripping,
    as_type_tagging as as_type_tagging,
    polymorphism_from_subclasses as polymorphism_from_subclasses,
    polymorphism_from_subtypes as polymorphism_from_subtypes,
    set_polymorphic as set_polymorphic,
)
lazy from .polymorphism.marshal import (
    FieldPolymorphismMarshaler as FieldPolymorphismMarshaler,
    PolymorphismMarshaler as PolymorphismMarshaler,
    PolymorphismMarshalerFactory as PolymorphismMarshalerFactory,
    PolymorphismSpecMarshalerFactory as PolymorphismSpecMarshalerFactory,
    WrapperPolymorphismMarshaler as WrapperPolymorphismMarshaler,
    make_polymorphism_marshaler as make_polymorphism_marshaler,
)
lazy from .polymorphism.metadata import (
    PolymorphismMetadataFactory as PolymorphismMetadataFactory,
    PolymorphismMetadataUnionFactory as PolymorphismMetadataUnionFactory,
)
lazy from .polymorphism.specs import (
    DisjointPolymorphismSpec as DisjointPolymorphismSpec,
    PolymorphismSpec as PolymorphismSpec,
)
lazy from .polymorphism.unmarshal import (
    FieldPolymorphismUnmarshaler as FieldPolymorphismUnmarshaler,
    PolymorphismUnmarshaler as PolymorphismUnmarshaler,
    PolymorphismUnmarshalerFactory as PolymorphismUnmarshalerFactory,
    PolymorphismSpecUnmarshalerFactory as PolymorphismSpecUnmarshalerFactory,
    WrapperPolymorphismUnmarshaler as WrapperPolymorphismUnmarshaler,
    make_polymorphism_unmarshaler as make_polymorphism_unmarshaler,
)
lazy from .singular.base64 import (
    Base64MarshalerUnmarshaler as Base64MarshalerUnmarshaler,
    BytesMarshalerUnmarshaler as BytesMarshalerUnmarshaler,
)
lazy from .singular.datetimes import (
    DateMarshalerUnmarshaler as DateMarshalerUnmarshaler,
    DatetimeMarshalerUnmarshaler as DatetimeMarshalerUnmarshaler,
    TimeMarshalerUnmarshaler as TimeMarshalerUnmarshaler,
)
lazy from .singular.enums import (
    EnumMarshalerFactory as EnumMarshalerFactory,
    EnumMode as EnumMode,
    EnumNameMarshaler as EnumNameMarshaler,
    EnumNameUnmarshaler as EnumNameUnmarshaler,
    EnumUnmarshalerFactory as EnumUnmarshalerFactory,
    EnumValueMarshaler as EnumValueMarshaler,
    EnumValueUnmarshaler as EnumValueUnmarshaler,
)
lazy from .singular.numbers import (
    DecimalMarshalerUnmarshaler as DecimalMarshalerUnmarshaler,
    FractionMarshalerUnmarshaler as FractionMarshalerUnmarshaler,
)
lazy from .singular.primitives import (
    PRIMITIVE_TYPES as PRIMITIVE_TYPES,
    PrimitiveMarshalerUnmarshaler as PrimitiveMarshalerUnmarshaler,
)
lazy from .singular.uuids import (
    UuidMarshalerUnmarshaler as UuidMarshalerUnmarshaler,
)
lazy from .standard.api import (
    StandardMarshalerFactories as StandardMarshalerFactories,
    StandardUnmarshalerFactories as StandardUnmarshalerFactories,
)
lazy from .standard.defaults import (
    DEFAULT_STANDARD_FACTORIES as DEFAULT_STANDARD_FACTORIES,
    DefaultStandardFactories as DefaultStandardFactories,
)
lazy from .standard.factories import (
    StandardMarshalerFactory as StandardMarshalerFactory,
    StandardUnmarshalerFactory as StandardUnmarshalerFactory,
    new_standard_marshaler_factory as new_standard_marshaler_factory,
    new_standard_unmarshaler_factory as new_standard_unmarshaler_factory,
)
lazy from .trivial.any import (
    ANY_MARSHALER_UNMARSHALER as ANY_MARSHALER_UNMARSHALER,
    AnyMarshalerUnmarshaler as AnyMarshalerUnmarshaler,
)
lazy from .trivial.const import (
    ConstMarshalerUnmarshaler as ConstMarshalerUnmarshaler,
)
lazy from .trivial.forbidden import (
    FORBIDDEN_MARSHALER_UNMARSHALER as FORBIDDEN_MARSHALER_UNMARSHALER,
    ForbiddenMarshalerUnmarshaler as ForbiddenMarshalerUnmarshaler,
)
lazy from .trivial.nop import (
    NOP_MARSHALER_UNMARSHALER as NOP_MARSHALER_UNMARSHALER,
    NopMarshalerUnmarshaler as NopMarshalerUnmarshaler,
)


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)
