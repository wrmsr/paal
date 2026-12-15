# ruff: noqa: SLF001 I001
"""
Options involving memory layout / allocation, *possibly* later intended for use outside of this codebase.

Because this may evolve to be used outside this codebase it's stored on class and fields as an untyped dict.
"""
import dataclasses as dc
import typing as ta

from ..structs import get_field_struct_options
from ..unboxed import _UNBOXED_MEMBER_ALIGNS
from ..unboxed import _infer_auto_unboxed
from .slots import _get_inherited_slots
from .slots import _post_add_slots
from .slots import _pre_add_slots


T = ta.TypeVar('T')


##


@dc.dataclass(frozen=True, kw_only=True)
class _StructPlan:
    own_names: ta.Sequence[str]
    packed_specs: ta.Sequence[tuple[str, str]]


def _plan_struct(
        cls: type,
        defined_fields: ta.Sequence[dc.Field],
        *,
        no_gc: bool,
        unboxed: bool | ta.Literal['auto'] | None,
) -> _StructPlan | None:
    fields_dict = {f.name: f for f in defined_fields}
    field_names = tuple(fields_dict)

    inherited_slots = _get_inherited_slots(cls)

    own_names = tuple(n for n in field_names if n not in inherited_slots)

    own_specs: list[tuple[str, str]] = []
    has_unboxed = False
    for name in own_names:
        f = fields_dict[name]
        f_opt = get_field_struct_options(cls, f)
        if unboxed is False or f_opt.unboxed is False:
            kind = 'obj'
        elif isinstance(f_opt.unboxed, str):
            kind = f_opt.unboxed
        elif unboxed == 'auto':
            kind = _infer_auto_unboxed(cls, f)
        else:
            kind = 'obj'
        if kind != 'obj':
            has_unboxed = True
        own_specs.append((name, kind))

    if not no_gc and not has_unboxed:
        return None

    # Pack fields stably by descending natural alignment (8 -> 4 -> 2 -> 1) to eliminate padding waste while keeping
    # layout 100% deterministic across processes for Vault reload.
    packed_specs = tuple(sorted(
        own_specs,
        key=lambda kv: _UNBOXED_MEMBER_ALIGNS[kv[1]],
        reverse=True,
    ))

    return _StructPlan(
        own_names=own_names,
        packed_specs=packed_specs,
    )


def _make_struct_class(
        cls: type,
        slot_fields: ta.Sequence[dc.Field],
        plan: _StructPlan,
        *,
        is_frozen: bool,
        weakref_slot: bool,
        no_gc: bool = False,  # noqa
        arena: bool = False,  # noqa
        cache_hash: bool = False,
) -> type:
    (
        cls_dict,
        inherited_slots,
    ) = _pre_add_slots(
        cls,
        slot_fields,
    )

    if cache_hash:
        cls_dict.pop('__hash__', None)

    #

    from .... import _rt  # noqa: PLC0415

    add_weakref = weakref_slot and '__weakref__' not in inherited_slots

    module = cls_dict.pop('__module__', None)
    spec_name = f'{module}.{cls.__name__}' if isinstance(module, str) and module else cls.__name__

    newcls = _rt.make_struct_type(
        spec_name,
        cls.__bases__,
        type(cls),
        plan.packed_specs,
        no_gc=no_gc,
        weakref=add_weakref,
        arena=arena,
        cache_hash=cache_hash,
    )

    if module is not None:
        newcls.__module__ = module  # noqa

    setattr(newcls, '__slots__', (*plan.own_names, *(('__weakref__',) if add_weakref else ())))

    for k, v in cls_dict.items():
        setattr(newcls, k, v)
        if k != '__doc__' and (set_name := getattr(type(v), '__set_name__', None)) is not None:
            set_name(v, newcls, k)  # noqa

    #

    _post_add_slots(
        cls,
        cls_dict,
        newcls,
        is_frozen=is_frozen,
    )

    return newcls
