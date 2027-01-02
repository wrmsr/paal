"""
Generic tagged-union `Result[T, E]` for `x.llpy2`.

Automatically inherits affine ownership when `T` or `E` is affine (e.g. `Result[File, i32]`, `Result[Vec[u64], i32]`),
enforcing at compile time that callers extract and dispose of owned payloads via `match move(res):`.
"""
from ..decls import move
from ..enums import Variant
from ..enums import enum
from ..enums import variant
from ..types import Ref
from ..types import bool_


##


@enum
class Result[T, E]:
    """Tagged union representing either success (`OK(T)`) or error (`ERR(E)`)."""

    @variant('T')
    class OK[V](Variant[V]):
        pass

    @variant('E')
    class ERR[V](Variant[V]):
        pass

    @staticmethod
    def ok(val: T) -> Result[T, E]:
        return Result.OK(move(val))

    @staticmethod
    def err(error: E) -> Result[T, E]:
        return Result.ERR(move(error))

    def is_ok(self: Ref[Result[T, E]]) -> bool_:
        out: bool_ = False
        match self:
            case Result.OK(_):
                out = True

            case Result.ERR(_):
                out = False

        return out

    def is_err(self: Ref[Result[T, E]]) -> bool_:
        out: bool_ = False
        match self:
            case Result.ERR(_):
                out = True

            case Result.OK(_):
                out = False

        return out

    def unwrap_or(self: Ref[Result[T, E]], default: T) -> T:
        out: T = default
        match self:
            case Result.OK(v):
                out = v

            case Result.ERR(_):
                out = default

        return out
