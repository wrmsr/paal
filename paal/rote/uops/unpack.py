"""
UNPACK_SEQUENCE's forms: an exact tuple, or an exact list, of exactly as many items as the instruction unpacks (its
oparg) - a new reference to each, the first item on top.
"""
from ...mir.nodes import Ty
from ..layout import L
from ..site import Site
from ..site import uop
from .operands import WORD


##


def _unpack_tuple(s: Site, n: int) -> None:
    # (seq -- values[n]): DEOPT_IF(PyTuple_GET_SIZE(seq_o) != n); the tuple holds its items until it is closed
    seq = s.peek()
    seq_o = s.obj(seq)
    size = s.b.load(s.b.add(seq_o, L.var_size_offset), ty=Ty.L)
    s.exit_if(s.b.cmp('cnel', size, n, ty=Ty.W))
    items = s.b.add(seq_o, L.tuple_items_offset)
    s.pop()
    for i in reversed(range(n)):
        s.push(s.b.sr_new(s.b.load(s.b.add(items, WORD * i), ty=Ty.L)))
    s.close(seq)


@uop('_UNPACK_SEQUENCE_TWO_TUPLE')
def _unpack_sequence_two_tuple(s: Site) -> None:
    # (seq -- val1, val0)
    _unpack_tuple(s, 2)


@uop('_UNPACK_SEQUENCE_TUPLE')
def _unpack_sequence_tuple(s: Site) -> None:
    _unpack_tuple(s, s.oparg)


@uop('_UNPACK_SEQUENCE_LIST')
def _unpack_sequence_list(s: Site) -> None:
    # (seq -- values[oparg]): the runtime's paal_unpack_list reads the list under its lock, taken without waiting, and
    # writes the references where they go - the frame's slots from the list's own up; 0 when it could not have the
    # lock or the list is of another size, and then it has written nothing
    seq = s.peek()
    unpacked = s.lo.call('paal_unpack_list', [(Ty.L, s.obj(seq)), (Ty.L, s.oparg), (Ty.L, s.slot_addr())], ty=Ty.W)
    s.exit_unless(unpacked)
    s.pop()
    for _ in range(s.oparg):
        # (pushed as what the slot already holds: the stack is the site's to keep, and it knows values, not slots)
        s.push(s.b.load(s.lo.stack_slot(s.depth), ty=Ty.L))

    s.close(seq)
