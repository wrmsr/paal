# ruff: noqa: SLF001
"""
Dataclass processing driver (`drive_cls_processing`, `dataclass`, `processing_options_context`).

Runs all registered `Processor`s in deterministic `ProcessorPhase` order:
`BOOTSTRAP -> PRE_GENERATION -> GENERATION -> POST_GENERATION -> PRE_SLOTS -> SLOTS -> POST_SLOTS`.
"""
import abc
import annotationlib
import contextlib
import contextvars
import dataclasses as dc
import threading
import typing as ta

from ...check import check
from .. import internals as dci
from ..configs import DEFAULT_NAMED_PACKAGE_CONFIG
from ..configs import PACKAGE_CONFIG_CACHE
from ..fields_ import build_field_names
from ..names import CLASS_SPEC_ATTR
from ..names import FIELD_NAMES_ATTR
from ..names import IDENT_PREFIX
from ..specs import ClassOptions
from ..specs import ClassSpec
from ..specs import FieldSpec
from ..specs import FieldType
from ..specs import get_class_options
from ..specs import get_field_options
from .base import ProcessingContext
from .base import ProcessingOption
from .base import Processor
from .fields import FieldsByName
from .fields import InitFields
from .frozen import check_frozen_bases
from .phases import ProcessorPhase
from .registry import all_processing_context_item_factories
from .registry import ordered_processor_types
from .registry import register_processor_type


T = ta.TypeVar('T')


##


_PROCESSING_OPTIONS: contextvars.ContextVar[tuple[ProcessingOption, ...]] = contextvars.ContextVar(
    'paal_dataclass_processing_options',
    default=(),
)


@contextlib.contextmanager
def processing_options_context(*opts: ProcessingOption) -> ta.Iterator[None]:
    """Thread/context-local processing option override (used by AOT codegen and tests)."""

    cur = _PROCESSING_OPTIONS.get()
    tok = _PROCESSING_OPTIONS.set((*cur, *opts))
    try:
        yield
    finally:
        _PROCESSING_OPTIONS.reset(tok)


##


@register_processor_type(phase=ProcessorPhase.BOOTSTRAP)
class BootstrapProcessor(Processor):
    def check(self) -> None:
        for f in self._ctx.cs.fields:
            check.arg(not f.name.startswith(IDENT_PREFIX))

    def process(self, cls: type) -> type:
        setattr(cls, dci.PARAMS, self._ctx.params)
        setattr(cls, dci.FIELDS, dict(self._ctx[FieldsByName]))
        setattr(cls, CLASS_SPEC_ATTR, self._ctx.cs)
        return cls


@register_processor_type(phase=ProcessorPhase.POST_GENERATION)
class PostGenerationProcessor(Processor):
    def process(self, cls: type) -> type:
        if not getattr(cls, '__doc__'):
            # Create a class doc-string lazily via descriptor protocol.
            cls.__doc__ = dci.auto_docstring

        if self._ctx.params.match_args:
            match_args = tuple(f.name for f in self._ctx[InitFields].std)
            dci.set_new_attribute(cls, '__match_args__', match_args)

        setattr(cls, FIELD_NAMES_ATTR, build_field_names(cls))
        return cls


##


def _check_params(
        cls: type,
        params: dci.DataclassParams,
        co: ClassOptions,
) -> None:
    # If we're generating ordering methods, we must be generating the eq methods.
    if params.order and not params.eq:
        raise ValueError('eq must be true if order is true')

    # It's an error to specify weakref_slot if slots is False.
    if params.weakref_slot and not params.slots:
        raise TypeError('weakref_slot is True but slots is False')

    if co.no_gc and not params.slots:
        raise TypeError(f'{cls.__name__}: no_gc requires slots=True')
    if co.unboxed in (True, 'auto') and not params.slots:
        raise TypeError(f'{cls.__name__}: unboxed requires slots=True')
    if co.arena and not params.slots:
        raise TypeError(f'{cls.__name__}: arena requires slots=True')
    if co.arena and not co.no_gc:
        raise TypeError(f'{cls.__name__}: arena requires no_gc=True')
    if co.soa and not params.slots:
        raise TypeError(f'{cls.__name__}: soa requires slots=True')


def _extract_fields(
        cls: type,
        params: dci.DataclassParams,
) -> dict[str, dc.Field]:
    # Now that dicts retain insertion order, derived class fields overwrite base class fields while preserving the order
    # defined by the base class.
    fields: dict[str, dc.Field] = {}
    for b in cls.__mro__[-1:0:-1]:
        base_flds = getattr(b, dci.FIELDS, None)
        if base_flds is not None:
            for f in base_flds.values():
                fields[f.name] = f

    cls_annotations = annotationlib.get_annotations(cls, format=annotationlib.Format.FORWARDREF)

    cls_flds: list[dc.Field] = []
    kw_only = params.kw_only
    kw_only_seen = False
    for name, ty in cls_annotations.items():
        if isinstance(ty, str):
            a_type_annotation = dci.get_type_from_annotation(ty, cls)
        else:
            a_type_annotation = ty
        if dci.is_kw_only(a_type_annotation, dc):
            if kw_only_seen:
                raise TypeError(f'{name!r} is KW_ONLY, but KW_ONLY has already been specified')
            kw_only_seen = True
            kw_only = True
        else:
            cls_flds.append(dci.get_field(cls, name, ty, kw_only))

    for f in cls_flds:
        fields[f.name] = f

        if isinstance(getattr(cls, f.name, None), dc.Field):
            if f.default is dc.MISSING:
                delattr(cls, f.name)
            else:
                setattr(cls, f.name, f.default)

    for name, value in cls.__dict__.items():
        if isinstance(value, dc.Field) and name not in cls_annotations:
            raise TypeError(f'{name!r} is a field but has no type annotation')

    return fields


def _field_type_of(f: dc.Field) -> FieldType:
    ft = f._field_type  # type: ignore[attr-defined]
    if ft is dci.FIELD:
        return FieldType.INSTANCE
    if ft is dci.FIELD_CLASSVAR:
        return FieldType.CLASS_VAR
    if ft is dci.FIELD_INITVAR:
        return FieldType.INIT_VAR
    raise TypeError(f'Unknown dataclass field type: {ft!r}')


def _build_class_spec(
        cls: type,
        params: dci.DataclassParams,
        co: ClassOptions,
        fields_dct: ta.Mapping[str, dc.Field],
) -> ClassSpec:
    # Reuse immutable FieldSpecs from base classes when the exact dc.Field object is inherited unchanged.
    reusable: dict[int, FieldSpec] = {}
    for b in cls.__mro__[1:-1]:
        base_cs = b.__dict__.get(CLASS_SPEC_ATTR)
        if base_cs is not None:
            base_flds = b.__dict__.get(dci.FIELDS)
            if base_flds is not None:
                base_by_name = base_cs.fields_by_name
                for name, bf in base_flds.items():
                    bid = id(bf)
                    if bid not in reusable and (bfs := base_by_name.get(name)) is not None:
                        reusable[bid] = bfs

    field_specs: list[FieldSpec] = []
    for f in fields_dct.values():
        if (bfs := reusable.get(id(f))) is not None and bfs.annotation is f.type:
            field_specs.append(bfs)
            continue
        fo = get_field_options(f)
        field_specs.append(FieldSpec(
            name=f.name,
            annotation=f.type,
            default=f.default,
            default_factory=f.default_factory,
            init=bool(f.init),
            repr=bool(f.repr),
            hash=f.hash,
            compare=bool(f.compare),
            metadata=f.metadata,
            kw_only=False if f.kw_only is dc.MISSING else bool(f.kw_only),
            doc=getattr(f, 'doc', None),
            unboxed=fo.unboxed,
            inline=bool(fo.inline),
            repr_fn=fo.repr_fn,
            repr_priority=fo.repr_priority,
            field_type=_field_type_of(f),
        ))

    return ClassSpec(
        fields=tuple(field_specs),
        init=bool(params.init),
        repr=bool(params.repr),
        eq=bool(params.eq),
        order=bool(params.order),
        unsafe_hash=bool(params.unsafe_hash),
        frozen=bool(params.frozen),
        match_args=bool(params.match_args),
        kw_only=bool(params.kw_only),
        slots=bool(params.slots),
        weakref_slot=bool(params.weakref_slot),
        no_gc=bool(co.no_gc),
        arena=bool(co.arena),
        unboxed=co.unboxed,
        cache_hash=bool(co.cache_hash),
        soa=bool(co.soa),
        gen_replace=bool(co.gen_replace),
        repr_id=bool(co.repr_id),
        terse_repr=bool(co.terse_repr),
        default_repr_fn=co.default_repr_fn,
    )


##


_CONCERNS_LOCK = threading.Lock()
_CONCERNS_LOADED = False


def _load_concerns_locked() -> None:
    global _CONCERNS_LOADED
    with _CONCERNS_LOCK:
        if _CONCERNS_LOADED:
            return
        from ..generation import processor as _gen_proc  # noqa: F401, PLC0415
        from ..inline import generator as _inline_gen  # noqa: F401, PLC0415
        from ..inline import planning as _inline_plan  # noqa: F401, PLC0415
        from ..soa import generator as _soa_gen  # noqa: F401, PLC0415
        from ..soa import planning as _soa_plan  # noqa: F401, PLC0415
        from . import eq as _eq  # noqa: F401, PLC0415
        from . import fields as _fields  # noqa: F401, PLC0415
        from . import frozen as _frozen  # noqa: F401, PLC0415
        from . import hash as _hash  # noqa: F401, PLC0415
        from . import init as _init  # noqa: F401, PLC0415
        from . import order as _order  # noqa: F401, PLC0415
        from . import replace as _replace  # noqa: F401, PLC0415
        from . import repr as _repr  # noqa: F401, PLC0415
        from . import slots as _slots  # noqa: F401, PLC0415
        from . import structs as _structs  # noqa: F401, PLC0415
        _CONCERNS_LOADED = True


def ensure_concerns_loaded() -> None:
    """Import all built-in processor/generator/context-item modules before sealing registries."""

    if not _CONCERNS_LOADED:
        _load_concerns_locked()


def drive_cls_processing(
        cls: type,
        params: dci.DataclassParams,
        *,
        options: ta.Sequence[ProcessingOption] | None = None,
) -> type:
    ensure_concerns_loaded()

    co = get_class_options(cls)
    _check_params(cls, params, co)
    check_frozen_bases(cls, frozen=bool(params.frozen))

    fields_dct = _extract_fields(cls, params)
    cs = _build_class_spec(cls, params, co, fields_dct)

    pkg_cfg = PACKAGE_CONFIG_CACHE.get(cls.__module__) or DEFAULT_NAMED_PACKAGE_CONFIG
    ctx_opts = (*_PROCESSING_OPTIONS.get(), *(options or ()))

    ctx = ProcessingContext(
        cls,
        params,
        cs,
        fields_dct,
        all_processing_context_item_factories(),
        pkg_cfg=pkg_cfg,
        options=ctx_opts,
    )

    procs = [pt(ctx) for pt in ordered_processor_types()]
    for p in procs:
        p.check()

    ret_cls = cls
    for p in procs:
        ret_cls = p.process(ret_cls)

    abc.update_abstractmethods(ret_cls)
    return ret_cls


def dataclass(
        cls: T | None = None,
        /,
        *,
        init: bool = True,
        repr: bool = True,  # noqa
        eq: bool = True,
        order: bool = False,
        unsafe_hash: bool = False,
        frozen: bool = False,
        match_args: bool = True,
        kw_only: bool = False,
        slots: bool = False,
        weakref_slot: bool = False,
) -> T | ta.Callable[[T], T]:
    """
    Add dunder methods based on the fields defined in the class.

    Examines PEP 526 __annotations__ to determine fields.

    If init is true, an __init__() method is added to the class. If repr is true, a __repr__() method is added. If order
    is true, rich comparison dunder methods are added. If unsafe_hash is true, a __hash__() method is added. If frozen
    is true, fields may not be assigned to after instance creation. If match_args is true, the __match_args__ tuple is
    added. If kw_only is true, then by default all fields are keyword-only. If slots is true, a new class with a
    __slots__ attribute is returned.
    """

    def wrap(c):
        return drive_cls_processing(
            c,
            dci.DataclassParams(
                init,
                repr,
                eq,
                order,
                unsafe_hash,
                frozen,
                match_args,
                kw_only,
                slots,
                weakref_slot,
            ),
        )

    if cls is None:
        return wrap

    return wrap(cls)
