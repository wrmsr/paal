"""
Typed, composable abstract-interpretation stepping rules for PEA (`_Stepper._step_op`).

Combines the focused rule families from `.steprules_alloc`, `.steprules_guards`, and `.steprules_access` into a single
immutable `RuleSet` compiled to an O(1) lock-free `frozendict` dispatch table. Completely injector-oblivious:
`_Stepper` / `analyze_graph` accepts any custom `RuleSet` or `CompiledMatcher`.
"""
import typing as ta

from ....matching import CompiledMatcher
from ....matching import RuleSet
from ....matching import define_matcher
from .context import MAX_CANDIDATES  # noqa: F401
from .stepcommon import HANDLED  # noqa: F401
from .stepcommon import PeaStepAction  # noqa: F401
from .stepcommon import PeaStepCtx
from .stepcommon import PeaStepResult
from .stepcommon import is_const_none  # noqa: F401
from .steprules_access import READ_STEP_RULES
from .steprules_access import TUPLE2_STEP_RULES
from .steprules_access import WRITE_STEP_RULES
from .steprules_alloc import ALLOC_STEP_RULES
from .steprules_alloc import LIFECYCLE_STEP_RULES
from .steprules_alloc import LOCAL_STEP_RULES
from .steprules_guards import GUARD_STEP_RULES


##


def default_pea_step_rules() -> RuleSet[PeaStepCtx, PeaStepResult]:
    """Return the immutable `RuleSet` covering all 52 HIR ops handled by PEA's `_Stepper`."""

    return RuleSet.of(
        *ALLOC_STEP_RULES.rules,
        *LIFECYCLE_STEP_RULES.rules,
        *LOCAL_STEP_RULES.rules,
        *GUARD_STEP_RULES.rules,
        *READ_STEP_RULES.rules,
        *WRITE_STEP_RULES.rules,
        *TUPLE2_STEP_RULES.rules,
        name='pea_stepping',
    )


default_pea_step_matcher: ta.Callable[[], CompiledMatcher[PeaStepCtx, PeaStepResult]] = define_matcher(
    default_pea_step_rules,
    module=__name__,
)
