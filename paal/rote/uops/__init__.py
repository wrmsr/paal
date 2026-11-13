"""
The micro-op emitters: for each micro-op of CPython's instruction definitions that rote lowers itself, what it does,
written against paal's IR (paal.rote.site.Site). An emitter is a transcription of the micro-op's body in
paal/pyops/csrc/bytecodes.c - the Py_GIL_DISABLED branch of it - and is to be read beside it: same guards, same order,
same cache entries. `python -m paal.rote.dsl NAME` prints a body, or a form's micro-ops.

An instruction of an adaptive family gets a fast path for a specialized form when every micro-op of the form has an
emitter here (site.supported). The modules are by family; every module of this package is imported, and registers
its emitters as it is.
"""
import importlib
import pkgutil


for _m in pkgutil.iter_modules(__path__):
    importlib.import_module(f'{__name__}.{_m.name}')
