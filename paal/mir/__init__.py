# flake8: noqa: E402
from ..utils import dataclasses as _dc


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)


##


from .backend import (
    assemble,
    qbe_to_asm,
    qbe_to_code,
    records_to_asm,
    records_to_code,
)

from .builder import (
    FunctionBuilder,
)

from .nodes import (
    Function,
    Ty,
)

from .render import (
    render_function,
    render_records,
)
