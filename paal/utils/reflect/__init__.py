# ruff: noqa: I001
# flake8: noqa: E402
# @paal-recommended-import-alias "rfl"
from .. import dataclasses as _dc


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)


##


lazy from .annotations import (
    TypeAliasAnnotationPolicy,
    TypeVarResolver,
    to_runtime_annotation,
)

lazy from .errors import (
    FrozenMirrorReflectionError,
    RecursiveTypeReflectionError,
    ReflectionError,
    ReflectionRuntimeError,
    ReflectionTypeError,
    ReflectionValueError,
    UnreflectableTypeError,
    UnsupportedTypeOperationError,
)

lazy from .globals import (
    can_reflect_type,
    get_type_info,
    global_mirror,
    or_global_mirror,
    reflect_type,
)

lazy from .internals import (
    get_orig_bases,
    get_orig_class,
    is_simple_generic_alias_type,
)

lazy from .keys import (
    ALPHA_STRUCTURAL_TYPE_KEY,
    ALPHA_TYPE_KEY,
    STRUCTURAL_TYPE_KEY,
    TYPE_KEY,
    StandardTypeKeyPolicy,
    TypeKey,
    TypeKeyPolicy,
    get_type_key_policy,
    is_same_type,
    make_type_key_not_implemented_exception,
    type_key,
    type_key_or_none,
    type_key_policy_display,
)

lazy from .mirror import (
    DEFAULT_UNRESOLVED_FORWARD_REF_POLICY,
    ForwardRefResolution,
    ForwardRefResolver,
    Mirror,
    MirrorImpl,
    TypeReflectSubstitutor,
    UnresolvedForwardRefPolicy,
)

lazy from .mro import (
    Mro,
    MroEntry,
    TypeVarEnvFilter,
    get_base_args,
    get_base_args_or_none,
    get_base_instance,
    get_base_instance_or_none,
    get_mro,
    get_mro_entries,
    get_mro_entries_or_none,
    get_mro_instances,
    get_mro_instances_or_none,
)

lazy from .ops import (
    get_runtime_object,
    get_runtime_object_or_none,
    get_runtime_type,
    get_runtime_type_or_none,
    is_optional,
    strip_optional,
    typeof,
)

lazy from .strconv import (
    TypeStrVisitor,
    type_info_str,
    type_str,
)

lazy from .substitute import (
    ExpandTypeVisitor,
    SubstitutionInputMap,
    SubstitutionKey,
    SubstitutionMap,
    substitute_type,
    substitute_types,
)

lazy from .symbols import (
    ArgKind,
    Symbol,
    TypeAlias,
    TypeInfo,
    VarianceKind,
)

lazy from .typeops import (
    HasTypeVars,
    collect_aliases,
    flatten_nested_unions,
    get_literal_values,
    get_literal_values_or_none,
    get_proper_type,
    get_proper_types,
    get_type_alias_target,
    has_type_vars,
    is_recursive_alias,
    make_union,
)

lazy from .types import (
    AnnotatedType,
    AnyType,
    CallableType,
    Instance,
    LiteralType,
    LiteralValue,
    NoneType,
    ParamSpecType,
    ProperType,
    TupleType,
    Type,
    TypeAliasType,
    TypeType,
    TypeVarId,
    TypeVarLikeType,
    TypeVarTupleType,
    TypeVarType,
    UnboundType,
    UninhabitedType,
    UnionType,
    UnpackType,
    any_type,
    is_literal_value,
    none_type,
    uninhabited_type,
)

lazy from .visitors import (
    BoolTypeQuery,
    BoolTypeQueryMode,
    DefaultTypeVisitor,
    TypeQuery,
    TypeTranslator,
    TypeVisitor,
)
