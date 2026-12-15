# ruff: noqa: SLF001 I001
import dataclasses as dc


##


HAS_DEFAULT_FACTORY = dc._HAS_DEFAULT_FACTORY  # type: ignore[attr-defined]  # noqa

FIELD = dc._FIELD  # type: ignore[attr-defined]  # noqa
FIELD_CLASSVAR = dc._FIELD_CLASSVAR  # type: ignore[attr-defined]  # noqa
FIELD_INITVAR = dc._FIELD_INITVAR  # type: ignore[attr-defined]  # noqa

FIELDS = dc._FIELDS  # type: ignore[attr-defined]  # noqa
PARAMS = dc._PARAMS  # type: ignore[attr-defined]  # noqa
POST_INIT_NAME = dc._POST_INIT_NAME  # type: ignore[attr-defined]  # noqa

ATOMIC_TYPES = dc._ATOMIC_TYPES  # type: ignore[attr-defined]  # noqa

ANY_MARKER = dc._ANY_MARKER  # type: ignore[attr-defined]  # noqa

DataclassParams = dc._DataclassParams  # type: ignore[attr-defined]  # noqa

fields_in_init_order = dc._fields_in_init_order  # type: ignore[attr-defined]  # noqa

make_annotate_function = dc._make_annotate_function  # type: ignore[attr-defined]  # noqa

is_classvar = dc._is_classvar  # type: ignore[attr-defined]  # noqa
is_initvar = dc._is_initvar  # type: ignore[attr-defined]  # noqa
is_kw_only = dc._is_kw_only  # type: ignore[attr-defined]  # noqa

get_type_from_annotation = dc._get_type_from_annotation  # type: ignore[attr-defined]  # noqa
get_field = dc._get_field  # type: ignore[attr-defined]  # noqa

set_new_attribute = dc._set_new_attribute  # type: ignore[attr-defined]  # noqa

hash_set_none = dc._hash_set_none  # type: ignore[attr-defined]  # noqa
hash_add = dc._hash_add  # type: ignore[attr-defined]  # noqa
hash_exception = dc._hash_exception  # type: ignore[attr-defined]  # noqa
hash_action = dc._hash_action  # type: ignore[attr-defined]  # noqa

auto_docstring = dc._auto_docstring  # type: ignore[attr-defined]  # noqa

dataclass_getstate = dc._dataclass_getstate  # type: ignore[attr-defined]  # noqa
dataclass_setstate = dc._dataclass_setstate  # type: ignore[attr-defined]  # noqa

get_slots = dc._get_slots  # type: ignore[attr-defined]  # noqa
update_func_cell_for__class__ = dc._update_func_cell_for__class__  # type: ignore[attr-defined]  # noqa
create_slots = dc._create_slots  # type: ignore[attr-defined]  # noqa

is_dataclass_instance = dc._is_dataclass_instance  # type: ignore[attr-defined]  # noqa
