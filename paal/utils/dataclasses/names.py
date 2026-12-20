"""
Centralized attribute and generated-identifier naming for dataclasses.

Every stdlib-defined attribute name matches CPython's `dataclasses` module identically. All paal-specific attribute
names and generated code identifiers derive from the single `IDENT_PREFIX` constant below.
"""
import typing as ta


##
# Single centralized prefix for all non-stdlib attributes and generated identifiers.

IDENT_PREFIX = '__dc_gen__'


##
# Stdlib-defined names (must match CPython `dataclasses` identically).

STD_GENERATED_ATTR = '__generated_by_dataclasses__'
STD_SELF_PARAM = '__dataclass_self__'

# Class ident must stay `__class__` for zero-arg `super()` and CPython's `_post_add_slots` closure-cell rebinding.
CLS_IDENT = '__class__'
# Non-shadowed alias for `CLS_IDENT` used inside nested `AddClassOp` bodies (where Python binds its own `__class__`).
OWNER_CLS_IDENT = f'{IDENT_PREFIX}cls__'


##
# Internal protocol & metadata attributes (derived from `IDENT_PREFIX`).

CLASS_OPTIONS_ATTR = f'{IDENT_PREFIX}options__'
CLASS_SPEC_ATTR = f'{IDENT_PREFIX}spec__'
FIELD_NAMES_ATTR = f'{IDENT_PREFIX}field_names__'
INLINE_PLANS_ATTR = f'{IDENT_PREFIX}inline_plans__'

CACHED_HASH_ATTR = f'{IDENT_PREFIX}cached_hash__'

# Companion container attributes (`soa`, `packed`).
SOA_VIEW_ATTR = f'{IDENT_PREFIX}soa_view__'
SOA_STORAGE_ATTR = f'{IDENT_PREFIX}soa_storage__'
SOA_CLS_ATTR = f'{IDENT_PREFIX}soa_cls__'
SOA_SLOT_NAMES_ATTR = f'{IDENT_PREFIX}soa_slot_names__'

PACKED_VIEW_ATTR = f'{IDENT_PREFIX}packed_view__'
PACKED_STORAGE_ATTR = f'{IDENT_PREFIX}packed_storage__'
PACKED_CLS_ATTR = f'{IDENT_PREFIX}packed_cls__'
PACKED_META_ATTR = f'{IDENT_PREFIX}packed_meta__'


##
# Installer parameter identifiers.

SPEC_IDENT = f'{IDENT_PREFIX}spec__'
CTX_IDENT = f'{IDENT_PREFIX}ctx__'
GLOBALS_IDENT = f'{IDENT_PREFIX}globals__'


##
# Structured slot-name builders (leading & trailing `__` prevents class-private name mangling).

def inline_slot_name(parts: ta.Sequence[str]) -> str:
    return f'{IDENT_PREFIX}inline__{"__".join(parts)}__'


def inline_present_slot_name(parts: ta.Sequence[str]) -> str:
    return f'{IDENT_PREFIX}has_inline__{"__".join(parts)}__'
