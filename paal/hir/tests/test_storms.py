# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Code that keeps leaving for the interpreter at one instruction is made again with that instruction lifted as itself
(paal.hir.runtime.engine): the runtime says where each leave went on from, an instruction that took a quarter of a
storm's is the one whose typed form - or whose plan - keeps failing, and the function stays this engine's with that
one site given up, where before it was handed whole to the built-in tier.
"""
import types

from ... import get_code_state
from ... import get_compiled_metadata
from ...testing import wait_jit_idle
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_SRC = """
class A:
    def __init__(self, v):
        self.v = v
        self.w = v * 2


class B:
    def __init__(self, v):
        self.w = -v
        self.v = v


def read(x, k):
    return x.v + x.w + k


def total(xs):
    t = 0
    for x in xs:
        t += x.w
    return t
"""


def _fresh() -> types.SimpleNamespace:
    ns: dict = {'__name__': 'paal_hir_storms'}
    exec(compile(_SRC, '<hir-storms>', 'exec'), ns)  # noqa: S102
    return types.SimpleNamespace(**ns)


def _settle(fn, args, want, *, until) -> dict:
    md: dict = {}
    for _ in range(40):
        for _ in range(40):
            assert fn(*args) == want
        assert wait_jit_idle()
        md = dict(get_compiled_metadata(fn) or {})
        if until(md):
            break
    return md


def test_a_read_whose_guard_keeps_failing_is_lifted_as_itself_and_nothing_else_is_given_up() -> None:
    m = _fresh()
    a = m.A(3)
    # Same class A, with a dict-subclass __dict__ so inline-values + exact-dict LoadField misses even after
    # re-profiling confirms the receiver is still A: both reads permanently despecialize while `+` stays typed.

    class _SubDict(dict):
        pass

    combined = m.A(0)
    combined.__dict__ = _SubDict({'v': 0, 'w': 0})
    with hir_session():
        drive(m.read, [(a, 1)])
        assert 'LOAD_ATTR' not in graph_of(m.read)
        md = _settle(
            m.read, (combined, 1), 1,
            until=lambda md: md.get('despecialized') and not md.get('reprofile_sites'),
        )
        assert md.get('kind') == 'hir' and md.get('despecialized'), md
        assert not md.get('observed'), md  # (no guard on the frame was what left)
        md = _settle(
            m.read, (combined, 1), 1,
            until=lambda md: len(md.get('despecialized', ())) >= 2 and not md.get('reprofile_sites'),
        )
        assert md.get('kind') == 'hir' and len(md['despecialized']) == 2, md
        graph = graph_of(m.read)
        assert graph.count('Generic LOAD_ATTR') == 2, graph
        assert 'IntBinary' in graph, graph  # (the additions are what they were)
        before = get_code_state(m.read)['deopts']
        for _ in range(200):
            assert m.read(combined, 1) == 1
            assert m.read(a, 1) == 10
        assert get_code_state(m.read)['deopts'] == before  # (nothing leaves any more)
        assert (get_compiled_metadata(m.read) or {}).get('kind') == 'hir'


def test_a_loop_that_keeps_leaving_on_the_way_round_stays_this_engines() -> None:
    m = _fresh()
    ints = [m.A(i) for i in range(12)]
    floats = [m.A(i + 0.5) for i in range(12)]
    want = m.total(floats)
    with hir_session():
        drive(m.total, [(ints,)])
        md = _settle(m.total, (floats,), want, until=lambda md: md.get('storms'))
        assert md.get('kind') == 'hir', md
        for _ in range(6):
            md = _settle(m.total, (floats,), want, until=lambda md: False)
        before = get_code_state(m.total)['deopts']
        for _ in range(100):
            assert m.total(floats) == want
        assert get_code_state(m.total)['deopts'] == before
        assert (get_compiled_metadata(m.total) or {}).get('kind') == 'hir'
