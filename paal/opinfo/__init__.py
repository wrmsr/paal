"""
The opcode-info table. `OP_INFOS` (generated, in _op_infos.py) is the single source of truth; every other view is
derived from it here at import, never generated separately.
"""
from ._op_infos import OP_INFOS
from .opinfo import OpInfo
from .opinfo import Slot
from .opinfo import StackSlot
from .opinfo import eval_size
from .opinfo import slot_name
from .opinfo import slot_size_expr


##


__all__ = [  # noqa: RUF022
    'OP_INFOS',
    'OP_INFO_BY_NAME',
    'PURE_OP_INFOS',
    'OpInfo',
    'Slot',
    'StackSlot',
    'eval_size',
    'slot_name',
    'slot_size_expr',
]


OP_INFO_BY_NAME: dict[str, OpInfo] = {oi.name: oi for oi in OP_INFOS}

PURE_OP_INFOS: list[OpInfo] = [oi for oi in OP_INFOS if oi.pure]
