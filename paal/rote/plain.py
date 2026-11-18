"""
The instructions outside the adaptive families that rote lowers itself, where the baseline's generic lowering of one
calls into C for what ceval does inline. Everything not here is the baseline's.
"""
import typing as ta

from ..baseline.lowering import Env
from ..bytecode.decoding import DecodedInstr
from ..mir.nodes import Ty
from .host import Host
from .layout import L


##


def _load_small_int(lo: Host, instr: DecodedInstr) -> Env:
    # LOAD_SMALL_INT: (-- value) the cached small int, immortal - PyStackRef_FromPyObjectBorrow of an address known now
    addr = L.small_int_zero_addr + instr.oparg * L.small_int_stride
    lo.b.store(lo.b.sr_immortal(addr), lo.stack_slot(instr.stack_depth), ty=Ty.L)
    lo.sync_sp(instr.stack_depth + 1)
    return {}


PLAIN: ta.Mapping[str, ta.Callable[[Host, DecodedInstr], Env]] = {
    'LOAD_SMALL_INT': _load_small_int,
}
