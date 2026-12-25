"""
Per-code compilation marks.

The JIT keys on code objects - the eval-frame hook, the compile queue, and `decode` all deal in `types.CodeType`, not in
functions. So a per-function directive has to be readable from the *code* the compiler is handed. Code objects reject
arbitrary attributes, and a `WeakKeyDict[code -> options]` is exactly the hidden global registry we refuse to have.

Instead a decorator stashes a frozen options object in the target's `co_consts`. That is maximally local - the mark
travels with the exact code object that gets compiled, with no side table and no ambiguity when several functions share
one code object. The append is inert: nothing in the bytecode references the new entry (LOAD_CONST opargs index the
existing, unshifted entries), so the function behaves identically; the compiler simply notices the mark and the jitted
code never loads it.

This is a debugging/authoring convenience (single-stepping the JIT under a tracer), not a runtime fast path - so
mutating the code object once at decoration time is fine. Note a marked function's code is no longer marshallable (its
consts hold a non-trivial object), which is irrelevant for the live functions this is meant for.
"""
import types
import typing as ta

from . import _rt
from .utils import dataclasses as dc


F = ta.TypeVar('F', bound=ta.Callable[..., ta.Any])


##


@dc.dataclass(frozen=True, slots=True)
class CompileMarks:
    """Compilation directives a code object carries in its co_consts (see module docstring)."""

    # Compile even when tracing/profiling/monitoring is active. Normally such code is refused (jitted native code emits
    # no line events, so it would blind a debugger); a marked function opts out so its compile can be single-stepped.
    compile_under_instrumentation: bool = False


_NO_MARKS = CompileMarks()


def marks_of(code: types.CodeType) -> CompileMarks:
    """The marks carried by `code`, or the all-default marks when it is unmarked."""

    for c in code.co_consts:
        if isinstance(c, CompileMarks):
            return c
    return _NO_MARKS


def _remark(fn: F, **updates: ta.Any) -> F:
    code = fn.__code__
    merged = dc.replace_(marks_of(code), **updates)
    # Drop any prior marks (only ever appended, so the survivors keep their original indices) and append the merged one.
    consts = tuple(c for c in code.co_consts if not isinstance(c, CompileMarks))
    fn.__code__ = code.replace(co_consts=(*consts, merged))
    if merged.compile_under_instrumentation:
        _rt.note_monitoring_mark()
    return fn


def compile_under_instrumentation(fn: F) -> F:
    """
    Mark `fn` to be JIT-compiled even while tracing/profiling/monitoring is active.

    Handy for single-stepping the compiler itself in a debugger: under a trace function the baseline normally refuses
    (fails closed), so the target function never reaches the codegen you want to watch. This opts that one function out.
    """

    return _remark(fn, compile_under_instrumentation=True)
