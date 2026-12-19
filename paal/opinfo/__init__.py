# flake8: noqa: E402
"""
The opcode-info table. `OP_INFOS` (generated, in _op_infos.py) is the single source of truth; every other view is
derived from it here at import, never generated separately.
"""
from ..utils import dataclasses as _dc


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)


##


from ._op_infos import (
    OP_INFOS,
)

from .opinfo import (
    OpInfo,
    Slot,
    StackSlot,
    eval_size,
    slot_name,
    slot_size_expr,
)


##


OP_INFO_BY_NAME: frozendict[str, OpInfo] = frozendict({oi.name: oi for oi in OP_INFOS})

PURE_OP_INFOS: list[OpInfo] = [oi for oi in OP_INFOS if oi.pure]
