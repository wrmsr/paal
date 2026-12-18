# ruff: noqa: I001
from .. import dataclasses as _dc

lazy from .annotations import (
    TypeAliasAnnotationPolicy as TypeAliasAnnotationPolicy,
    TypeVarResolver as TypeVarResolver,
    to_runtime_annotation as to_runtime_annotation,
)
lazy from .errors import (
    FrozenMirrorReflectionError as FrozenMirrorReflectionError,
    RecursiveTypeReflectionError as RecursiveTypeReflectionError,
    ReflectionError as ReflectionError,
    ReflectionRuntimeError as ReflectionRuntimeError,
    ReflectionTypeError as ReflectionTypeError,
    ReflectionValueError as ReflectionValueError,
    UnreflectableTypeError as UnreflectableTypeError,
    UnsupportedTypeOperationError as UnsupportedTypeOperationError,
)
lazy from .globals import (
    can_reflect_type as can_reflect_type,
    get_type_info as get_type_info,
    global_mirror as global_mirror,
    or_global_mirror as or_global_mirror,
    reflect_type as reflect_type,
)
lazy from .internals import (
    get_orig_bases as get_orig_bases,
    get_orig_class as get_orig_class,
    is_simple_generic_alias_type as is_simple_generic_alias_type,
)
lazy from .keys import (
    TypeKey as TypeKey,
    is_same_type as is_same_type,
    type_key as type_key,
    type_key_or_none as type_key_or_none,
)
lazy from .mirror import (
    DEFAULT_UNRESOLVED_FORWARD_REF_POLICY as DEFAULT_UNRESOLVED_FORWARD_REF_POLICY,
    ForwardRefResolution as ForwardRefResolution,
    ForwardRefResolver as ForwardRefResolver,
    Mirror as Mirror,
    MirrorImpl as MirrorImpl,
    TypeReflectSubstitutor as TypeReflectSubstitutor,
    UnresolvedForwardRefPolicy as UnresolvedForwardRefPolicy,
)
lazy from .mro import (
    Mro as Mro,
    MroEntry as MroEntry,
    TypeVarEnvFilter as TypeVarEnvFilter,
    get_base_args as get_base_args,
    get_base_args_or_none as get_base_args_or_none,
    get_base_instance as get_base_instance,
    get_base_instance_or_none as get_base_instance_or_none,
    get_mro as get_mro,
    get_mro_entries as get_mro_entries,
    get_mro_entries_or_none as get_mro_entries_or_none,
    get_mro_instances as get_mro_instances,
    get_mro_instances_or_none as get_mro_instances_or_none,
)
lazy from .ops import (
    get_runtime_object as get_runtime_object,
    get_runtime_object_or_none as get_runtime_object_or_none,
    get_runtime_type as get_runtime_type,
    get_runtime_type_or_none as get_runtime_type_or_none,
    is_optional as is_optional,
    strip_optional as strip_optional,
    typeof as typeof,
)
lazy from .strconv import (
    TypeStrVisitor as TypeStrVisitor,
    type_info_str as type_info_str,
    type_str as type_str,
)
lazy from .substitute import (
    ExpandTypeVisitor as ExpandTypeVisitor,
    SubstitutionInputMap as SubstitutionInputMap,
    SubstitutionKey as SubstitutionKey,
    SubstitutionMap as SubstitutionMap,
    substitute_type as substitute_type,
    substitute_types as substitute_types,
)
lazy from .symbols import (
    ArgKind as ArgKind,
    Symbol as Symbol,
    TypeAlias as TypeAlias,
    TypeInfo as TypeInfo,
    VarianceKind as VarianceKind,
)
lazy from .typeops import (
    HasTypeVars as HasTypeVars,
    collect_aliases as collect_aliases,
    flatten_nested_unions as flatten_nested_unions,
    get_literal_values as get_literal_values,
    get_literal_values_or_none as get_literal_values_or_none,
    get_proper_type as get_proper_type,
    get_proper_types as get_proper_types,
    get_type_alias_target as get_type_alias_target,
    has_type_vars as has_type_vars,
    is_recursive_alias as is_recursive_alias,
    make_union as make_union,
)
lazy from .types import (
    AnnotatedType as AnnotatedType,
    AnyType as AnyType,
    CallableType as CallableType,
    Instance as Instance,
    LiteralType as LiteralType,
    LiteralValue as LiteralValue,
    NoneType as NoneType,
    ParamSpecType as ParamSpecType,
    ProperType as ProperType,
    TupleType as TupleType,
    Type as Type,
    TypeAliasType as TypeAliasType,
    TypeType as TypeType,
    TypeVarId as TypeVarId,
    TypeVarLikeType as TypeVarLikeType,
    TypeVarTupleType as TypeVarTupleType,
    TypeVarType as TypeVarType,
    UnboundType as UnboundType,
    UninhabitedType as UninhabitedType,
    UnionType as UnionType,
    UnpackType as UnpackType,
    any_type as any_type,
    is_literal_value as is_literal_value,
    none_type as none_type,
    uninhabited_type as uninhabited_type,
)
lazy from .visitors import (
    BoolTypeQuery as BoolTypeQuery,
    BoolTypeQueryMode as BoolTypeQueryMode,
    DefaultTypeVisitor as DefaultTypeVisitor,
    TypeQuery as TypeQuery,
    TypeTranslator as TypeTranslator,
    TypeVisitor as TypeVisitor,
)


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)
