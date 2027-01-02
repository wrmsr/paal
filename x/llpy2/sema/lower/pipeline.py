"""
Composable semantic lowering pipeline (`SemaLowerer`) running after `OwnershipChecker` and before backends:
  1. `ExceptionLowerer`: lowers `@raises`, fallible calls, `raise`, and `try/except/else/finally`.
  2. `DestructorSynth`: resolves direct `__del__`/`__exit__` and synthesizes composite/sum/enum destructors.
  3. `DropElaborator`: elaborates automatic RAII drops, drop flags, `defer`, `with`, and `finally` in strict LIFO order.
"""
from paal.utils import dataclasses as dc

from ..enums import EnumInstantiator
from ..nodes import SModule
from ..types import SemaTypeSystem
from ..unions import SumTypeRegistry
from .drops import DestructorSynth
from .drops import DropElaborator
from .raises import ExceptionLowerer


##


class SemaLowerer:
    """Transforms a verified high-level `SModule` into backend-ready `SModule` with zero-cost exceptions & RAII."""

    def __init__(
            self,
            *,
            types: SemaTypeSystem,
            sums: SumTypeRegistry,
            enums: EnumInstantiator | None = None,
    ) -> None:
        super().__init__()

        self._types = types
        self._sums = sums
        self._enums = enums
        self._exc = ExceptionLowerer(types=types, sums=sums)
        self._dtor_synth = DestructorSynth(types=types, sums=sums, enums=enums)

    def lower_module(self, mod: SModule) -> SModule:
        fns_exc, structs_exc = self._exc.lower_module(mod.functions, mod.structs)
        dtors, synth_dtor_fns = self._dtor_synth.resolve_all(structs_exc, fns_exc)

        drop_elab = DropElaborator(dtors=dtors)
        elab_fns = tuple(drop_elab.elaborate_fn(fn) for fn in fns_exc)

        return dc.replace(
            mod,
            structs=structs_exc,
            functions=elab_fns + synth_dtor_fns,
        )
