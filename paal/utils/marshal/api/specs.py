from ... import reflect as rfl
from ...abstract import Abstract


##


class InternalSpec(Abstract):
    """
    Non-type spec carried internally between spec-deriving factories and spec-consuming factories (e.g. ObjectSpec,
    PolymorphismSpec). Subclasses must be immutable, hashable, and value-compared.
    """


type Spec = rfl.Type | InternalSpec
