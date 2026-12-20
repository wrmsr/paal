"""
CPython internals, hand-written against paal's IR.

paal targets exactly one CPython (free-threaded 3.15.3, pinned by PAAL_PY_VERSION in _rt/python.hh). That pin is what
makes this package possible: the generated code can implement CPython's own inline functions and macros - a stackref
close, a biased-refcount incref, a frame-field update - directly, against the exact layout of the exact build, instead
of calling an _rt shim that wraps them. Expressed as IR they are visible to paal's passes (which can, e.g., prove a
close is a no-op and drop it) and cost no call when they do run.

- `layout`: the struct offsets and constants, read once from the _rt extension (never hard-coded).
- `ops`: the semantic ops (MIR macros) - _PyStackRef primitives, Py_INCREF/Py_DECREF, frame-state stores.
- `builder`: a FunctionBuilder that emits them.
- `passes`: analyses and rewrites over them (tag knowledge, dead frame-state stores).
- `expand`: each op's implementation in plain MIR - the hand-written equivalents of the C - run last, before render.
- `pipeline`: lowering's output -> renderable MIR.

The slow paths that stay calls go straight to CPython's exported functions (`_Py_DecRefShared`, ...), not to new
shims. See docs/38.
"""
from ..utils import dataclasses as _dc


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)
