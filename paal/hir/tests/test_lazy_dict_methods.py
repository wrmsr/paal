# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
A method read off an instance of a type whose instances are given a dict only on first use - a C type with a dict
slot: `io.StringIO` (lifting.plans.plan_method_behind_dict, docs/87; CPython's LOAD_ATTR_METHOD_LAZY_DICT). While
the instance has no dict the read finds the type's method: the type's guard, one word of the instance asked, and
the method a constant with the instance beside it - a call that knows its C function. Held to the interpreter with
an instance that has been given an attribute of the name, with another type, with a subclass.
"""
import io

from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


class Shouting(io.StringIO):
    def write(self, s):
        return super().write(s.upper())


def emit(out, parts):
    n = 0
    for p in parts:
        n += out.write(p)
    return n, out.getvalue()


def _own(parts_seen):
    out = io.StringIO()
    out.write = lambda s: parts_seen.append(s) or 0  # type: ignore[method-assign]
    return out


def _with_dict():
    out = io.StringIO()
    out.note = 'has a dict now'  # type: ignore[attr-defined]
    return out


def test_methods_behind_a_dict_are_the_interpreters_on_every_way_out() -> None:
    seen: list = []
    check(emit, [(lambda: (io.StringIO(), ['a', 'bc'])), (lambda: (io.StringIO(), []))], [
        (lambda: (_own(seen), ['a', 'b'])), (lambda: (_with_dict(), ['a'])), (lambda: (Shouting(), ['a', 'b'])),
        (lambda: (io.BytesIO(), [b'a'])), (lambda: (io.StringIO(), [1])), (lambda: ('s', ['a'])),
        (lambda: (None, ['a']))])


def test_the_read_is_the_types_method_and_the_call_knows_it() -> None:
    import types  # noqa: PLC0415

    fresh = types.FunctionType(emit.__code__.replace(), emit.__globals__, emit.__name__)
    with hir_session():
        drive(fresh, [(lambda: (io.StringIO(), ['a', 'bc']))])
        graph = graph_of(fresh)
        assert fresh(io.StringIO(), ['x', 'yz']) == (3, 'xyz')
        seen: list = []
        assert fresh(_own(seen), ['x', 'yz']) == (0, '') and seen == ['x', 'yz']
        assert fresh(_with_dict(), ['q']) == (1, 'q')
    assert 'GuardNoDict' in graph and 'LOAD_ATTR' not in graph, graph
    assert 'method known' in graph, graph
