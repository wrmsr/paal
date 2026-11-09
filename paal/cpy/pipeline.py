"""
Lowering's output -> renderable MIR: run the runtime-op passes, then expand every op into plain MIR. The one entry point
codegen (and anything else that lowers by hand) uses before handing a function to the backend.
"""
import typing as ta

from ..mir.nodes import Function
from .expand import expand
from .passes import run_passes


##


def legalize(fn: Function, syms: ta.Mapping[str, int], *, inline_refcounts: bool = True) -> Function:
    """`inline_refcounts`: the tier policy - inline Py_INCREF/Py_DECREF fast paths (opto) or call into C (baseline)."""

    run_passes(fn)
    return expand(fn, syms, inline_refcounts=inline_refcounts)
