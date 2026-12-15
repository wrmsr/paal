# ruff: noqa: SLF001 I001
"""Shared processing context and `_AspectProcessor` base class for dataclass aspect processors."""
import annotationlib
import dataclasses as dc
import typing as ta

from dataclasses import (  # type: ignore[attr-defined]  # noqa
    _DataclassParams,  # noqa
    _FIELD,  # noqa
    _FIELDS,  # noqa
    _FIELD_INITVAR,  # noqa
    _fields_in_init_order,  # noqa
    _get_field,  # noqa
    _get_type_from_annotation,  # noqa
    _is_kw_only,  # noqa
)

from ..cached import cached_nullary
from .codegen import _GenClass
from .codegen import _GenFunc
from .extras import ClassExtraOptions
from .extras import get_class_extra_options
from .names import _CACHED_HASH_ATTR


if ta.TYPE_CHECKING:
    from .inline import _InlineFieldPlan
    from .structs import ClassStructOptions
    from .structs import _StructPlan


##


class _ClassProcessingContext:
    def __init__(
            self,
            cls: type,
            params: _DataclassParams,
    ) -> None:
        super().__init__()

        self._cls = cls
        self._params = params

    @property
    def cls(self) -> type:
        return self._cls

    @property
    def params(self) -> _DataclassParams:
        return self._params

    @cached_nullary
    def class_extra_options(self) -> ClassExtraOptions:
        return get_class_extra_options(self._cls)

    @cached_nullary
    def class_struct_options(self) -> ClassStructOptions:
        from .structs import get_class_struct_options

        return get_class_struct_options(self._cls)

    ##
    # Fields

    @cached_nullary
    def fields_by_name(self) -> ta.Mapping[str, dc.Field]:
        # Now that dicts retain insertion order, there's no reason to use an ordered dict. I am leveraging that ordering
        # here, because derived class fields overwrite base class fields, but the order is defined by the base class,
        # which is found first.
        fields: dict[str, dc.Field] = {}
        for b in self._cls.__mro__[-1:0:-1]:
            base_flds = getattr(b, _FIELDS, None)
            if base_flds is not None:
                for f in base_flds.values():
                    fields[f.name] = f

        # Annotations defined specifically in this class (not in base classes).
        #
        # Fields are found from cls_annotations, which is guaranteed to be ordered. Default values are from class
        # attributes, if a field has a default. If the default value is a Field(), then it contains additional info
        # beyond (and possibly including) the actual default value. Pseudo-fields ClassVars and InitVars are included,
        # despite the fact that they're not real fields. That's dealt with later.
        cls = self._cls
        cls_annotations = annotationlib.get_annotations(cls, format=annotationlib.Format.FORWARDREF)

        # Now find fields in our class. While doing so, validate some things, and set the default values (as class
        # attributes) where we can.
        cls_flds: list[dc.Field] = []
        # Get a reference to this module for the _is_kw_only() test.
        kw_only = self._params.kw_only
        kw_only_seen = False
        for name, ty in cls_annotations.items():
            # See if this is a marker to change the value of kw_only.
            if isinstance(ty, str):
                a_type_annotation = _get_type_from_annotation(ty, cls)
            else:
                a_type_annotation = ty
            if _is_kw_only(a_type_annotation, dc):
                # Switch the default to kw_only=True, and ignore this annotation: it's not a real field.
                if kw_only_seen:
                    raise TypeError(f'{name!r} is KW_ONLY, but KW_ONLY has already been specified')
                kw_only_seen = True
                kw_only = True
            else:
                # Otherwise it's a field of some type.
                cls_flds.append(_get_field(cls, name, ty, kw_only))

        for f in cls_flds:
            fields[f.name] = f

            # If the class attribute (which is the default value for this field) exists and is of type 'Field', replace
            # it with the real default. This is so that normal class introspection sees a real default value, not a
            # Field.
            if isinstance(getattr(cls, f.name, None), dc.Field):
                if f.default is dc.MISSING:
                    # If there's no default, delete the class attribute. This happens if we specify field(repr=False),
                    # for example (that is, we specified a field object, but no default value). Also if we're using a
                    # default factory. The class attribute should not be set at all in the post-processed class.
                    delattr(cls, f.name)
                else:
                    setattr(cls, f.name, f.default)

        # Do we have any Field members that don't also have annotations?
        for name, value in cls.__dict__.items():
            if isinstance(value, dc.Field) and name not in cls_annotations:
                raise TypeError(f'{name!r} is a field but has no type annotation')

        return fields

    @cached_nullary
    def all_fields(self) -> ta.Sequence[dc.Field]:
        return list(self.fields_by_name().values())

    @cached_nullary
    def instance_fields(self) -> ta.Sequence[dc.Field]:
        # Get the fields as a list, and include only real fields.
        return [
            f
            for f in self.fields_by_name().values()
            if f._field_type is _FIELD  # type: ignore[attr-defined]
        ]

    @cached_nullary
    def all_init_fields(self) -> ta.Sequence[dc.Field]:
        # Include InitVars and regular fields (so, not ClassVars). This is initialized here, outside of the "if init:"
        # test, because std_init_fields is used with match_args, below.
        return [
            f
            for f in self.all_fields()
            if f._field_type in (_FIELD, _FIELD_INITVAR)  # type: ignore[attr-defined]
        ]

    class FieldsInInitOrder(ta.NamedTuple):
        std_init_fields: ta.Sequence[dc.Field]
        kw_only_init_fields: ta.Sequence[dc.Field]

    @cached_nullary
    def fields_in_init_order(self) -> FieldsInInitOrder:
        (std_init_flds, kw_only_init_flds) = _fields_in_init_order(self.all_init_fields())
        return _ClassProcessingContext.FieldsInInitOrder(
            std_init_flds,
            kw_only_init_flds,
        )

    ##
    # Extension stuff

    @cached_nullary
    def inline_plans(self) -> ta.Mapping[str, _InlineFieldPlan]:
        from .inline import plan_inline_fields

        return plan_inline_fields(self._cls, self._params, self.instance_fields())

    def slot_fields(self) -> list[dc.Field]:
        plans = self.inline_plans()
        out: list[dc.Field] = []
        for f in self.instance_fields():
            if (ip := plans.get(f.name)) is not None:
                if ip.own:
                    out.extend(ip.all_slot_fields())
            else:
                out.append(f)
        return out

    def all_slot_fields(self) -> list[dc.Field]:
        """All physical backing fields for `cls`, including inherited inline backing fields."""

        plans = self.inline_plans()
        out: list[dc.Field] = []
        for f in self.instance_fields():
            if (ip := plans.get(f.name)) is not None:
                out.extend(ip.all_slot_fields())
            else:
                out.append(f)
        return out

    @cached_nullary
    def struct_plan(self) -> _StructPlan | None:
        if not self._params.slots:
            return None

        from .structs import _plan_struct

        cso = self.class_struct_options()
        return _plan_struct(
            self._cls,
            self.slot_fields(),
            no_gc=cso.no_gc or False,
            unboxed=cso.unboxed,
        )

    @cached_nullary
    def use_struct_cache_hash(self) -> bool:
        from .slots import _get_inherited_slots

        return (
            self.struct_plan() is not None and
            _CACHED_HASH_ATTR not in _get_inherited_slots(self._cls)
        )


class _AspectProcessor:
    def __init__(self, ctx: _ClassProcessingContext) -> None:
        super().__init__()

        self._ctx = ctx

    @dc.dataclass(frozen=True, kw_only=True)
    class _ProcessResult:
        funcs: ta.Sequence[_GenFunc] | None = None
        classes: ta.Sequence[_GenClass] | None = None
        extra_slots: ta.Sequence[dc.Field] | None = None
        use_struct_cache_hash: bool = False
        post_rebuild: ta.Callable[[type], None] | None = None

    def process(self) -> _ProcessResult | None:
        raise NotImplementedError
