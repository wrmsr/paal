"""
Lowering's output -> renderable MIR: run the runtime-op passes, then expand every op into plain MIR. The one entry point
codegen (and anything else that lowers by hand) uses before handing a function to the backend.
"""
import typing as ta

from ..mir.nodes import Function
from ..mir.peephole import sink_compares
from .expand import expand
from .framesink import sink_frame_stores
from .passes import expand_frame_stores
from .passes import run_passes


##


def legalize(
        fn: Function,
        syms: ta.Mapping[str, int],
        *,
        inline_refcounts: bool | ta.Literal['loops', 'hot'] = True,
) -> Function:
    """
    `inline_refcounts`: the tier policy - inline Py_INCREF/Py_DECREF fast paths everywhere, nowhere (the baseline:
    calls into C), 'loops': in the blocks of loop bodies only (the optimizing tier, docs/56), or 'hot': in every
    block not marked cold (the rote engine, docs/66).
    """

    run_passes(fn)
    out = expand(fn, syms, inline_refcounts=inline_refcounts, keep_frame_stores=True)
    # (the frame-state stores among the expansions: each made where something can look at the frame, docs/69)
    sink_frame_stores(out)
    expand_frame_stores(out)
    sink_compares(out)  # (each compare next to the branch that consumes it: the backend fuses the pair, docs/55)
    return out
