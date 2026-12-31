"""
How one kind of graph instruction becomes machine IR: a rule, registered for the instruction's class by the module
that owns the family (attributes, calls, ...). The lowering looks an instruction's rule up by its class; each rule
delegates to a narrow capability-injected lowering collaborator on `Lowerer`.
"""
import enum
import typing as ta

from ...mir.nodes import Value as MirValue
from ..ir.ops import Op


if ta.TYPE_CHECKING:
    from .context import LowerRuleCtx


OpT = ta.TypeVar('OpT', bound=Op)


##


class LowerAction(enum.Enum):
    SKIP_OUT = 'skip_out'


SKIP_OUT: ta.Literal[LowerAction.SKIP_OUT] = LowerAction.SKIP_OUT

LowerResult: ta.TypeAlias = MirValue | ta.Literal[LowerAction.SKIP_OUT]

Rule: ta.TypeAlias = ta.Callable[['LowerRuleCtx', ta.Any], MirValue | None]

RULES: dict[type[Op], Rule] = {}
_RULES_VERSION: int = 0


def rules_version() -> int:
    return _RULES_VERSION


def lowers(cls: type[OpT]) -> ta.Callable[[ta.Callable[[LowerRuleCtx, OpT], MirValue | None]], Rule]:
    """Register the rule for instructions of exactly `cls`. Its result is the instruction's value, if it has one."""

    def register(rule: ta.Callable[[LowerRuleCtx, OpT], MirValue | None]) -> Rule:
        global _RULES_VERSION
        if cls in RULES:
            raise KeyError(cls)
        RULES[cls] = rule
        _RULES_VERSION += 1
        return rule

    return register
