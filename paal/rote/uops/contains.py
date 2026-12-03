"""CONTAINS_OP's forms: `in` and `not in` (the oparg) of an exact dict, of an exact set or frozenset."""
from ...mir.nodes import Ty
from ..layout import L
from ..site import Site
from ..site import uop
from .operands import truth


##


@uop('_GUARD_TOS_ANY_SET')
def _guard_tos_any_set(s: Site) -> None:
    # (tos -- tos): DEOPT_IF(!PyAnySet_CheckExact(o))
    tp = s.type_of(s.obj(s.peek()))
    is_set = s.b.cmp('ceql', tp, L.set_type_addr, ty=Ty.W)
    is_frozenset = s.b.cmp('ceql', tp, L.frozenset_type_addr, ty=Ty.W)
    s.exit_unless(s.b.or_(is_set, is_frozenset, ty=Ty.W))


def _contains(s: Site, sym: str) -> None:
    # (left, right -- b, l, r): `sym`(right_o, left_o) - 1, 0, or negative with an error set (ERROR_NO_POP);
    # trailing _POP_TOPs close r and l
    right = s.peek(0)
    left = s.peek(1)
    s.sync()
    res = s.lo.call(sym, [(Ty.L, s.obj(right)), (Ty.L, s.obj(left))], ty=Ty.W)
    s.error_if_null(s.b.cmp('csgew', res, 0, ty=Ty.L))
    s.pop()
    s.pop()
    s.push(truth(s, s.b.cmp('cnew', res, s.oparg, ty=Ty.L)))
    s.push(left)
    s.push(right)


@uop('_CONTAINS_OP_DICT')
def _contains_op_dict(s: Site) -> None:
    _contains(s, 'PyDict_Contains')


@uop('_CONTAINS_OP_SET')
def _contains_op_set(s: Site) -> None:
    # (set and frozenset have the one sq_contains)
    _contains(s, '_PySet_Contains')
