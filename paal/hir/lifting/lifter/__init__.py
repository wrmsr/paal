"""Bytecode-to-HIR lifter package."""
from ..inlining import DEFAULT_INLINING_CONFIG
from ..inlining import InliningConfig
from .constants import _MAX_NUMBER_LOCALS
from .context import LiftContext
from .context import LiftInputs
from .controlrules import default_control_matcher
from .core import Lifter
from .core import lift
from .instrrules import default_instr_matcher


##


# Profitability limits for splicing bodies that still contain frame-pushing un-inlined call-outs (tunable for hirvary):
# - MAX_UNCONDITIONAL_CALLOUTS: max call-outs allowed when EVERY returning path executes at least one call-out.
# - MAX_MONO_CALLOUTS: max call-outs allowed when caller type/const info monomorphized a polymorphic site in the body.
# - MAX_CONDITIONAL_CALLOUTS: max call-outs allowed on a slow branch when at least one returning path has 0 call-outs.
# - MAX_LOOP_CALLOUTS: max frame-pushing call-outs allowed inside a loop of a spliced body.
# - MAX_VARARGS_WRAPPER_OPS: max lifted ops for splicing a `*args`/`**kwargs` wrapper with 1 unconditional call-out.
MAX_UNCONDITIONAL_CALLOUTS: int = DEFAULT_INLINING_CONFIG.max_unconditional_callouts
MAX_MONO_CALLOUTS: int = DEFAULT_INLINING_CONFIG.max_mono_callouts
MAX_CONDITIONAL_CALLOUTS: int = DEFAULT_INLINING_CONFIG.max_conditional_callouts
MAX_LOOP_CALLOUTS: int = DEFAULT_INLINING_CONFIG.max_loop_callouts
MAX_VARARGS_WRAPPER_OPS: int = DEFAULT_INLINING_CONFIG.max_varargs_wrapper_ops
