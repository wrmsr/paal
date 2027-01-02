"""
Generic tagged-union `Option[T]` for `x.llpy2`.

Automatically inherits affine ownership when `T` is affine (e.g. `Option[Vec[u64]]`) and borrow/region tracking when
`T` carries a borrow (e.g. `Option[Slice[u64]]`).
"""
from ..decls import move
from ..enums import UnitVariant
from ..enums import Variant
from ..enums import enum
from ..enums import variant
from ..types import Ref
from ..types import bool_


##


@enum
class Option[T]:
    """Tagged union representing either an absent value (`NONE`) or a present value (`SOME(T)`)."""

    class NONE(UnitVariant):
        pass

    @variant('T')
    class SOME[V](Variant[V]):
        pass

    @staticmethod
    def none() -> Option[T]:
        return Option.NONE()

    @staticmethod
    def some(val: T) -> Option[T]:
        return Option.SOME(move(val))

    def is_some(self: Ref[Option[T]]) -> bool_:
        out: bool_ = False
        match self:
            case Option.SOME(_):
                out = True

            case Option.NONE():
                out = False

        return out

    def is_none(self: Ref[Option[T]]) -> bool_:
        out: bool_ = False
        match self:
            case Option.NONE():
                out = True

            case Option.SOME(_):
                out = False

        return out

    def unwrap_or(self: Ref[Option[T]], default: T) -> T:
        out: T = default
        match self:
            case Option.SOME(v):
                out = v

            case Option.NONE():
                out = default

        return out
