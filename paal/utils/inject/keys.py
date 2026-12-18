import inspect
import typing as ta

from .. import check
from .. import dataclasses as dc
from .. import reflect as rfl
from ..abstract import NotInstantiable
from .types import Tag


T = ta.TypeVar('T')


##


class TAG_NOT_SET(NotInstantiable):  # noqa: N801
    pass


@ta.final
@dc.dataclass(frozen=True, eq=False, slots=True)
@dc.class_options(terse_repr=True)
class Key(ta.Generic[T]):
    rty: rfl.Type

    _: dc.KW_ONLY

    tag: ta.Any = None

    _rtk: rfl.TypeKey = dc.field(init=False, repr=False, compare=False)
    _hash: int = dc.field(init=False, repr=False, compare=False)

    @property
    def rtk(self) -> rfl.TypeKey:
        return self._rtk

    def __post_init__(self) -> None:
        check.isinstance(self.rty, rfl.Type)
        check.arg(not isinstance(self.tag, Tag) and self.tag is not TAG_NOT_SET)
        rtk = self.rty.type_key()
        object.__setattr__(self, '_rtk', rtk)
        object.__setattr__(self, '_hash', hash((rtk, self.tag)))

    def __hash__(self) -> int:
        return self._hash

    def __eq__(self, other: object) -> bool:
        if self is other:
            return True
        if self.__class__ is not other.__class__:
            return NotImplemented
        return (
            self._rtk == other._rtk and  # noqa: SLF001
            self.tag == other.tag
        )


##


@ta.overload
def as_key(o: Key[T], *, tag: type[TAG_NOT_SET] = TAG_NOT_SET) -> Key[T]: ...


@ta.overload
def as_key(o: type[T], *, tag: ta.Any | type[TAG_NOT_SET] = TAG_NOT_SET) -> Key[T]: ...


@ta.overload
def as_key(o: ta.Any, *, tag: ta.Any | type[TAG_NOT_SET] = TAG_NOT_SET) -> Key: ...


def as_key(o: ta.Any, *, tag: ta.Any = TAG_NOT_SET) -> Key:
    if isinstance(o, Key):
        if tag is not TAG_NOT_SET:
            raise TypeError(f'Cannot specify tag {tag!r} for existing Key instance {o!r}')
        return o

    if o is None or o is inspect.Parameter.empty:
        raise TypeError(o)

    return Key(rfl.reflect_type(o), tag=tag if tag is not TAG_NOT_SET else None)
