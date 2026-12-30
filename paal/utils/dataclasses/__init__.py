# ruff: noqa: SLF001 I001
# @paal-recommended-import-alias "dc"
from dataclasses import (  # type: ignore[attr-defined]  # noqa
    FrozenInstanceError,

    _HAS_DEFAULT_FACTORY_CLASS,  # noqa
    _HAS_DEFAULT_FACTORY,  # noqa

    MISSING,

    KW_ONLY,

    _EMPTY_METADATA,  # noqa

    _FIELD_BASE,  # noqa
    _FIELD,  # noqa
    _FIELD_CLASSVAR,  # noqa
    _FIELD_INITVAR,  # noqa

    _FIELDS,  # noqa
    _PARAMS,  # noqa
    _POST_INIT_NAME,  # noqa

    _ATOMIC_TYPES,  # noqa

    _ANY_MARKER,  # noqa

    InitVar,
    _DataclassParams as Params,  # noqa

    Field,
    field,

    _is_classvar,  # noqa
    _is_initvar,  # noqa
    _is_kw_only,  # noqa

    _dataclass_getstate,  # noqa
    _dataclass_setstate,  # noqa

    fields,
    _is_dataclass_instance,  # noqa
    is_dataclass,
    asdict,
    astuple,

    make_dataclass,

    # Overwritten
    replace,
    dataclass,
)


##


lazy from .configs import (
    CodegenMode,
    PackageConfig,
    NamedPackageConfig,

    init_package,
)

lazy from .fields_ import (
    fields_by_name,

    field_names,

    field_modifier,

    make_field,
)

lazy from .misc import (  # noqa
    replace as _replace,
    replace_,

    shallow_astuple,
    shallow_asdict,

    is_immediate_dataclass,

    maybe_post_init,

    dataclass_descriptor_method,
)

lazy from .processing.api import (  # noqa
    dataclass as _dataclass,
)

lazy from .processing.driving import (  # noqa
    processing_options_context,
)

lazy from .packed import (  # noqa
    Packed,
)

lazy from .soa import (  # noqa
    Soa,
)

lazy from .specs import (  # noqa
    REPR_FN_KINDS,
    ReprFn,
    ReprFnKind,
    ReprFnSpec,
    FieldType,

    ClassOptions,
    FieldOptions,
    FieldOptionsModifier,
    ClassSpec,
    FieldSpec,

    class_options,
    field_options,

    get_class_options,
    get_field_options,
)

lazy from .unboxed import (  # noqa
    UnboxedType,
    UNBOXED_TYPES,
)


##


import sys as _sys  # noqa


def _self_patching_global_proxy(l, r, ak_fn=None):
    def inner(*args, **kwargs):
        fn = getattr(_sys.modules[__name__], r)
        globals()[l] = fn
        if ak_fn:
            args, kwargs = ak_fn(*args, **kwargs)
        return fn(*args, **kwargs)
    return inner


globals()['dataclass'] = _self_patching_global_proxy('dataclass', '_dataclass')
globals()['replace'] = _self_patching_global_proxy('replace', '_replace')
