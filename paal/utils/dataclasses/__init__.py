# ruff: noqa: SLF001 I001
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

from .extras import (
    ClassExtraOptions,
    FieldExtraOptions,

    class_extra_options,
    field_extra_options,
)

from .fields_ import (
    fields_by_name,

    field_names,

    field_modifier,

    make_field,
)

from .misc import (  # noqa
    replace as _replace,
    replace_,

    shallow_astuple,
    shallow_asdict,

    is_immediate_dataclass,

    install_cache_hash,

    maybe_post_init,

    dataclass_repr,
    dataclass_repr_omit_none,
    dataclass_repr_omit_falsey,
    install_repr,

    dataclass_descriptor_method,
)

from .processing import (  # noqa
    dataclass as _dataclass,
)

from .soa import (  # noqa
    Soa,
)

from .structs import (  # noqa
    ClassStructOptions,
    FieldStructOptions,

    class_struct_options,
    field_struct_options,
)

from .unboxed import (  # noqa
    UnboxedType,
    UNBOXED_TYPES,
)


globals()['dataclass'] = _dataclass
globals()['replace'] = _replace
