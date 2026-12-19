# ruff: noqa: I001
# flake8: noqa: E402
from .. import dataclasses as _dc


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)


##


lazy from .api._runtime import (
    RecursiveProxyMarshaler,
    RecursiveProxyUnmarshaler,
    RuntimeImpl,
    make_runtime,
)

lazy from .api.configs import (
    Config,
    ConfigRegistry,
    ConfigValues,
    ConfigsGetter,
    LazyInit,
    UniqueConfig,
)

lazy from .api.contexts import (
    BaseContext,
    BaseFactoryContext,
    BaseOpContext,
    MarshalContext,
    MarshalFactoryContext,
    UnmarshalContext,
    UnmarshalFactoryContext,
)

lazy from .api.errors import (
    ConfigRegistrySealedError,
    ForbiddenError,
    ForbiddenTypeError,
    MarshalError,
    UnhandledTypeError,
)

lazy from .api.funcs import (
    FuncMarshaler,
    FuncMarshalerFactory,
    FuncUnmarshaler,
    FuncUnmarshalerFactory,
)

lazy from .api.marshaling import (
    Marshaling,
    RuntimeMarshaling,
    SimpleMarshaling,
)

lazy from .api.naming import (
    CasingNaming,
    NamedCasing,
    Naming,
    as_naming,
    translate_name,
)

lazy from .api.options import (
    DEFAULT_MARSHAL_OPTIONS,
    MarshalOptions,
)

lazy from .api.reflect import (
    ReflectOverride,
)

lazy from .api.runtime import (
    Runtime,
)

lazy from .api.specs import (
    InternalSpec,
    Spec,
)

lazy from .api.types import (
    DuplexFactory,
    DuplexHandler,
    Factory,
    Handler,
    Marshaler,
    MarshalerFactory,
    Unmarshaler,
    UnmarshalerFactory,
)

lazy from .api.values import (
    Value,
)

lazy from .api.vias import (
    MarshalVia,
    UnmarshalVia,
    kw_marshal_unmarshal_via,
    kw_marshal_via,
    kw_unmarshal_via,
    set_marshal_via,
    set_unmarshal_via,
)

lazy from .composite.aliases import (
    TypeAliasMarshalerFactory,
    TypeAliasUnmarshalerFactory,
)

lazy from .composite.iterables import (
    IterableMarshaler,
    IterableMarshalerFactory,
    IterableUnmarshaler,
    IterableUnmarshalerFactory,
)

lazy from .composite.literals import (
    LiteralMarshaler,
    LiteralMarshalerFactory,
    LiteralUnmarshaler,
    LiteralUnmarshalerFactory,
)

lazy from .composite.mappings import (
    MappingMarshaler,
    MappingMarshalerFactory,
    MappingUnmarshaler,
    MappingUnmarshalerFactory,
)

lazy from .composite.maybes import (
    MaybeMarshaler,
    MaybeMarshalerFactory,
    MaybeUnmarshaler,
    MaybeUnmarshalerFactory,
)

lazy from .composite.newtypes import (
    NewtypeMarshalerFactory,
    NewtypeUnmarshalerFactory,
)

lazy from .composite.optionals import (
    OptionalMarshaler,
    OptionalMarshalerFactory,
    OptionalUnmarshaler,
    OptionalUnmarshalerFactory,
)

lazy from .composite.tuples import (
    FixedTupleMarshaler,
    FixedTupleUnmarshaler,
    TupleMarshalerFactory,
    TupleUnmarshalerFactory,
    VariadicTupleMarshaler,
    VariadicTupleUnmarshaler,
)

lazy from .composite.unions.literals import (
    LiteralUnionMarshaler,
    LiteralUnionMarshalerFactory,
    LiteralUnionUnmarshaler,
    LiteralUnionUnmarshalerFactory,
)

lazy from .composite.unions.primitives import (
    PRIMITIVE_UNION_TYPES,
    PrimitiveUnionMarshaler,
    PrimitiveUnionMarshalerFactory,
    PrimitiveUnionUnmarshaler,
    PrimitiveUnionUnmarshalerFactory,
)

lazy from .factories.filtered import (
    FilteredMarshalerFactory,
    FilteredUnmarshalerFactory,
)

lazy from .factories.multi import (
    MultiMarshalerFactory,
    MultiUnmarshalerFactory,
)

lazy from .factories.typemap import (
    TypeMapDuplexFactory,
    TypeMapMarshalerFactory,
    TypeMapUnmarshalerFactory,
)

lazy from .factories.vias import (
    ViaConfigMarshalerFactory,
    ViaConfigUnmarshalerFactory,
    ViaMetadataMarshalerFactory,
    ViaMetadataUnmarshalerFactory,
)

lazy from .globals import (
    global_config_registry,
    global_marshaling,
    global_runtime,
    marshal,
    new_marshaling,
    unmarshal,
)

lazy from .objects.api import (
    DEFAULT_FIELD_OPTIONS,
    DEFAULT_OBJECT_OPTIONS,
    FieldOptions,
    ObjectOptions,
    ObjectSpecials,
)

lazy from .objects.dataclasses import (
    DataclassFactory,
    DataclassMarshalerFactory,
    DataclassUnmarshalerFactory,
    get_dataclass_field_infos,
    get_dataclass_object_spec,
    get_dataclass_options,
)

lazy from .objects.helpers import (
    dc_field_options,
    update_field_options,
    update_object_options,
)

lazy from .objects.infos import (
    FieldInfo,
    FieldInfos,
)

lazy from .objects.marshal import (
    ObjectMarshaler,
    ObjectMarshalerFactory,
    SimpleObjectMarshalerFactory,
)

lazy from .objects.namedtuples import (
    NamedtupleFactory,
    NamedtupleMarshalerFactory,
    NamedtupleUnmarshalerFactory,
    get_namedtuple_field_infos,
)

lazy from .objects.specs import (
    ObjectSpec,
)

lazy from .objects.unmarshal import (
    ObjectUnmarshaler,
    ObjectUnmarshalerFactory,
    SimpleObjectUnmarshalerFactory,
)

lazy from .polymorphism.api import (
    ConfigsSubtypeSource,
    DisjointPolymorphism,
    ExplicitSubtypeSource,
    FieldTypeTagging,
    LazySubtype,
    ManifestsSubtypeSource,
    Polymorphism,
    PolymorphismSubtypeError,
    PolymorphismSuffixError,
    PolymorphismTagError,
    PolymorphismTaggingError,
    SubclassesSubtypeSource,
    SubtypeConfig,
    SubtypeInfo,
    SubtypeInfos,
    SubtypeSource,
    SuffixStripping,
    TypeTagging,
    WrapperTypeTagging,
    as_suffix_stripping,
    as_type_tagging,
    polymorphism_from_subclasses,
    polymorphism_from_subtypes,
    set_polymorphic,
)

lazy from .polymorphism.manifests import (
    SubtypeManifest,
)

lazy from .polymorphism.marshal import (
    FieldPolymorphismMarshaler,
    PolymorphismMarshaler,
    PolymorphismMarshalerFactory,
    PolymorphismSpecMarshalerFactory,
    WrapperPolymorphismMarshaler,
    make_polymorphism_marshaler,
)

lazy from .polymorphism.metadata import (
    PolymorphismMetadataFactory,
    PolymorphismMetadataUnionFactory,
)

lazy from .polymorphism.specs import (
    DisjointPolymorphismSpec,
    PolymorphismSpec,
)

lazy from .polymorphism.unmarshal import (
    FieldPolymorphismUnmarshaler,
    PolymorphismUnmarshaler,
    PolymorphismUnmarshalerFactory,
    PolymorphismSpecUnmarshalerFactory,
    WrapperPolymorphismUnmarshaler,
    make_polymorphism_unmarshaler,
)

lazy from .singular.base64 import (
    Base64MarshalerUnmarshaler,
    BytesMarshalerUnmarshaler,
)

lazy from .singular.datetimes import (
    DateMarshalerUnmarshaler,
    DatetimeMarshalerUnmarshaler,
    TimeMarshalerUnmarshaler,
)

lazy from .singular.enums import (
    EnumMarshalerFactory,
    EnumMode,
    EnumNameMarshaler,
    EnumNameUnmarshaler,
    EnumUnmarshalerFactory,
    EnumValueMarshaler,
    EnumValueUnmarshaler,
)

lazy from .singular.numbers import (
    DecimalMarshalerUnmarshaler,
    FractionMarshalerUnmarshaler,
)

lazy from .singular.primitives import (
    PRIMITIVE_TYPES,
    PrimitiveMarshalerUnmarshaler,
)

lazy from .singular.uuids import (
    UuidMarshalerUnmarshaler,
)

lazy from .standard.api import (
    StandardMarshalerFactories,
    StandardUnmarshalerFactories,
)

lazy from .standard.defaults import (
    DEFAULT_STANDARD_FACTORIES,
    DefaultStandardFactories,
)

lazy from .standard.factories import (
    StandardMarshalerFactory,
    StandardUnmarshalerFactory,
    new_standard_marshaler_factory,
    new_standard_unmarshaler_factory,
)

lazy from .trivial.any import (
    ANY_MARSHALER_UNMARSHALER,
    AnyMarshalerUnmarshaler,
)

lazy from .trivial.const import (
    ConstMarshalerUnmarshaler,
)

lazy from .trivial.forbidden import (
    FORBIDDEN_MARSHALER_UNMARSHALER,
    ForbiddenMarshalerUnmarshaler,
)

lazy from .trivial.nop import (
    NOP_MARSHALER_UNMARSHALER,
    NopMarshalerUnmarshaler,
)
