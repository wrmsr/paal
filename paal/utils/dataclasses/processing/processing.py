# ruff: noqa: SLF001 I001
import abc
import sys
import typing as ta

from dataclasses import (  # type: ignore[attr-defined]  # noqa
    _DataclassParams,  # noqa
    _FIELDS,  # noqa
    _PARAMS,  # noqa
    _auto_docstring,  # noqa
    _set_new_attribute,  # noqa
)

from ...cached import cached_nullary
from ..fields_ import _build_field_names
from ..inline.inline import _InlineProcessor
from ..misc import replace
from ..names import _FIELD_NAMES_ATTR
from ..names import _INLINE_PLANS_ATTR
from ..soa.soa import _SoaProcessor
from .base import _AspectProcessor
from .codegen import _CodeBuilder
from .codegen import _GenDef
from .context import _ProcessingContext
from .eq import _EqProcessor
from .frozen import _FrozenProcessor
from .hash import _HashProcessor
from .init import _InitProcessor
from .order import _OrderProcessor
from .repr import _ReprProcessor
from .slots import _add_slots
from .structs import _make_struct_class
from .structs import _plan_struct


T = ta.TypeVar('T')


##


class _ClassProcessor:
    def __init__(self, ctx: _ProcessingContext) -> None:
        super().__init__()

        self._ctx = ctx

    ##
    # Check

    def _check_params(self) -> None:
        cls = self._ctx.cls
        params = self._ctx.params

        # If we're generating ordering methods, we must be generating the eq methods.
        if params.order and not params.eq:
            raise ValueError('eq must be true if order is true')

        # It's an error to specify weakref_slot if slots is False.
        if params.weakref_slot and not params.slots:
            raise TypeError('weakref_slot is True but slots is False')

        cso = self._ctx.class_struct_options()
        if cso.no_gc and not params.slots:
            raise TypeError(f'{cls.__name__}: no_gc requires slots=True')
        if cso.unboxed in (True, 'auto') and not params.slots:
            raise TypeError(f'{cls.__name__}: unboxed requires slots=True')
        if cso.arena and not params.slots:
            raise TypeError(f'{cls.__name__}: arena requires slots=True')
        if cso.arena and not cso.no_gc:
            raise TypeError(f'{cls.__name__}: arena requires no_gc=True')

        cea = self._ctx.class_extra_options()
        if cea.soa and not params.slots:
            raise TypeError(f'{cls.__name__}: soa requires slots=True')

        # Validate inline fields up front so errors fail fast even when init=False.
        self._ctx.inline_plans()

    def _check_frozen(self) -> None:
        # Find our base classes in reverse MRO order, and exclude ourselves. In reversed order so that more derived
        # classes override earlier field definitions in base classes. As long as we're iterating over them, see if all
        # or any of them are frozen.
        any_frozen_base = False
        # By default `all_frozen_bases` is `None` to represent a case, where some dataclasses does not have any bases
        # with `_FIELDS`
        all_frozen_bases: bool | None = None
        has_dataclass_bases = False

        for b in self._ctx.cls.__mro__[-1:0:-1]:
            # Only process classes that have been processed by our decorator. That is, they have a _FIELDS attribute.
            base_flds = getattr(b, _FIELDS, None)
            if base_flds is not None:
                has_dataclass_bases = True
                if all_frozen_bases is None:
                    all_frozen_bases = True
                current_frozen = getattr(b, _PARAMS).frozen
                all_frozen_bases = all_frozen_bases and current_frozen
                any_frozen_base = any_frozen_base or current_frozen

        # Check rules that apply if we are derived from any dataclasses.
        if has_dataclass_bases:
            # Raise an exception if any of our bases are frozen, but we're not.
            if any_frozen_base and not self._ctx.params.frozen:
                raise TypeError('cannot inherit non-frozen dataclass from a frozen one')

            # Raise an exception if we're frozen, but none of our bases are.
            if all_frozen_bases is False and self._ctx.params.frozen:
                raise TypeError('cannot inherit frozen dataclass from a non-frozen one')

    ##
    # Slots

    def _rebuild_for_slots(
            self,
            cls: type,
            aprs: ta.Sequence[_AspectProcessor._ProcessResult],
    ) -> type:
        ctx = self._ctx
        params = ctx.params

        cso = ctx.class_struct_options()

        use_struct_cache_hash = any(apr.use_struct_cache_hash for apr in aprs)

        slot_fields = list(ctx.slot_fields())
        for apr in aprs:
            slot_fields.extend(apr.extra_slots or ())

        struct_plan = _plan_struct(
            cls,
            slot_fields,
            no_gc=cso.no_gc or False,
            unboxed=cso.unboxed,
        )

        if struct_plan is not None:
            ret_cls = _make_struct_class(
                cls,
                slot_fields,
                struct_plan,
                is_frozen=params.frozen,
                weakref_slot=params.weakref_slot,
                no_gc=cso.no_gc or False,
                arena=cso.arena or False,
                cache_hash=use_struct_cache_hash,
            )

        else:
            ret_cls = _add_slots(
                cls,
                slot_fields,
                is_frozen=params.frozen,
                weakref_slot=params.weakref_slot,
            )

        return ret_cls

    ##
    # Process

    def _process_class(self) -> type:
        ctx = self._ctx
        cls = ctx.cls
        params = ctx.params

        self._check_params()

        self._check_frozen()

        setattr(cls, _PARAMS, params)

        # Remember all of the fields on our class (including bases). This also marks this class as being a dataclass.
        fields_by_name = self._ctx.fields_by_name()
        setattr(cls, _FIELDS, fields_by_name)

        inline_plans = self._ctx.inline_plans()
        if inline_plans:
            setattr(cls, _INLINE_PLANS_ATTR, inline_plans)

        ##
        # Aspects

        aps: list[_AspectProcessor] = []

        if inline_plans:
            aps.append(_InlineProcessor(ctx))

        if params.init:
            aps.append(_InitProcessor(ctx))

        if params.repr:
            aps.append(_ReprProcessor(ctx))

        if params.eq:
            aps.append(_EqProcessor(ctx))

        if params.order:
            aps.append(_OrderProcessor(ctx))

        if params.frozen:
            aps.append(_FrozenProcessor(ctx))

        aps.append(_HashProcessor(ctx))

        if ctx.class_extra_options().soa:
            aps.append(_SoaProcessor(ctx))

        aprs = [
            apr
            for ap in aps
            if (apr := ap.process()) is not None
        ]

        if cls.__module__ in sys.modules:
            fn_globals = sys.modules[cls.__module__].__dict__
        else:
            # Theoretically this can happen if someone writes a custom string to cls.__module__. In which case such
            # dataclass won't be fully introspectable (w.r.t. typing.get_type_hints) but will still function correctly.
            fn_globals = {}

        # Generate the methods and classes and add them to the class.
        gen_defs: list[_GenDef] = []
        for apr in aprs:
            if apr.funcs:
                gen_defs.extend(apr.funcs)
            if apr.classes:
                gen_defs.extend(apr.classes)

        _CodeBuilder(
            fn_globals,
            gen_defs,
        ).add_items_to_class(cls)

        ##
        # Postprocessing

        _set_new_attribute(cls, '__replace__', replace)

        if not getattr(cls, '__doc__'):
            # Create a class doc-string lazily via descriptor protocol.
            cls.__doc__ = _auto_docstring

        if params.match_args:
            # I could probably compute this once.
            match_args = tuple(f.name for f in ctx.fields_in_init_order().std_init_fields)
            _set_new_attribute(cls, '__match_args__', match_args)

        setattr(cls, _FIELD_NAMES_ATTR, _build_field_names(cls))

        # Rebuild class if necessary.
        ret_cls = cls

        if params.slots:
            ret_cls = self._rebuild_for_slots(cls, aprs)

        for apr in aprs:
            if apr.post_rebuild is not None:
                apr.post_rebuild(ret_cls)

        abc.update_abstractmethods(ret_cls)

        return ret_cls

    @cached_nullary
    def process_class(self) -> type:
        return self._process_class()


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

    def wrap(cls):
        return _ClassProcessor(_ProcessingContext(
            cls,
            _DataclassParams(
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
        )).process_class()

    # See if we're being called as @dataclass or @dataclass().
    if cls is None:
        # We're called with parens.
        return wrap

    # We're called as @dataclass without parens.
    return wrap(cls)
