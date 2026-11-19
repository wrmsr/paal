"""
What generated code that runs as a CPython frame agrees on - with the runtime, and with other generated code in the
same function - whichever engine made it. One place: an engine that lowers some instructions itself and has another
lower the rest into the same function (paal.hir, with the built-in tier's lowering for what it has not typed) can
only do so if both mean the same by each of these.
"""
from .. import _rt


##


# The frame exit on an exception: `error` records this frame in the traceback first (ceval's `error:` label), then
# falls into `error_raw`, which just returns NULL - the target of a re-raise, which ceval routes past `error:`
# (docs/41).
ERROR_LABEL = 'error'
ERROR_RAW_LABEL = 'error_raw'

# back-edges between full periodic checks (QSBR quiescent-state reports) in a long-running loop (docs/40)
PERIODIC_EVERY = 64

# the sentinel generated code returns to bail to the interpreter (whatever entered it recognizes it, then resumes the
# materialized frame in ceval and owns its lifecycle). Baked in as an immediate.
DEOPT_SENTINEL = _rt.get_deopt_sentinel()

# a direct C call's argument vector: this many words of per-function scratch (docs/54)
C_CALL_MAX_ARGS = 8

# what a generator's code returns when it yields: the value, an object of its own, with a tag in its low bits that
# tells the runtime it is a suspension and not a return - and, with the second, one "in a yield from" (docs/61)
YIELD_TAG, YIELD_FROM_TAG = _rt.get_yield_tags()
