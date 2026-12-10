"""
What the interpreter has made of a code object's bytecode so far: at each instruction of an adaptive family, the
specialized instruction it has been rewritten to, if any.

This is all rote keeps of a function's history, and it does not keep it for long: the snapshot only decides which
specialized instructions get a fast path compiled in. What a fast path guards on - a type's version, a dict's keys
version, an index - is read from the bytecode's inline cache when the code runs, as the interpreter reads it.
"""
import opcode
import types
import typing as ta

from .. import _rt
from . import dsl


##


Snapshot: ta.TypeAlias = ta.Mapping[int, tuple[str, ...]]  # {instruction offset: the specialized forms seen there}


def _copies(code: types.CodeType) -> list[bytes]:
    # every copy of the code's bytecode there is: the one of the code object itself and, on this build, one per thread
    # that has run it - each specialized by its own thread
    tlbc = getattr(_rt, 'get_bytecode_copies', None)
    if tlbc is not None:
        return list(tlbc(code))
    return [code._co_code_adaptive]  # type: ignore[attr-defined]  # noqa: SLF001


def take(code: types.CodeType) -> Snapshot:
    """
    The specialized forms at each offset, over every copy of the bytecode - the most copies have it first. Read while
    the code may be running, and its bytecode changing: a torn or stale read costs a fast path that is not taken (the
    compiled code checks the instruction it finds, not the one this saw).
    """

    forms = dsl.forms()
    names = opcode.opname
    canonical = _rt.get_code_bytes(code)
    seen: dict[int, dict[str, int]] = {}
    for copy in _copies(code):
        if len(copy) != len(canonical):
            continue

        for off in range(0, len(canonical), 2):
            op = copy[off]
            if op == canonical[off]:
                continue
            form = forms.get(names[op])

            # (a specialized instruction only ever replaces its own family's head)
            if form is not None and names[canonical[off]] == form.family:
                at = seen.setdefault(off, {})
                at[form.name] = at.get(form.name, 0) + 1

    return {off: tuple(sorted(at, key=lambda n: (-at[n], n))) for off, at in seen.items()}
