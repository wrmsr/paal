import typing as ta

from .. import internals as dci
lazy from .driving import drive_cls_processing


T = ta.TypeVar('T')


##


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
