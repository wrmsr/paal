# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Code that keeps leaving for the interpreter at one instruction is made again with that instruction lifted as itself
(paal.hir.runtime.engine): the runtime says where each leave went on from, an instruction that took a quarter of a
storm's is the one whose typed form - or whose plan - keeps failing, and the function stays this engine's with that
one site given up, where before it was handed whole to the built-in tier.
"""
import threading
import types

from ... import get_code_state
from ... import get_compiled_metadata
from ...testing import wait_jit_idle
from ..runtime import engine as engine_module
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


def test_storm_detaches_entry_while_recompile_is_in_flight(monkeypatch) -> None:
    m = _fresh()
    a = m.A(3)

    class _SubDict(dict):
        pass

    combined = m.A(0)
    combined.__dict__ = _SubDict({'v': 0, 'w': 0})

    orig_compile_one = engine_module.HirEngine.compile_one
    gate_armed = threading.Event()
    storm_entered = threading.Event()
    release_storm = threading.Event()

    def gated_compile_one(self, runtime, code, dicts):  # noqa: ANN001, ANN202
        if code is m.read.__code__ and gate_armed.is_set():
            prev = runtime.get_compiled_metadata(code)
            if prev is not None and prev.get('kind') == 'hir':
                st = get_code_state(code)
                if st['deopts'] - prev.get('deopts_at_compile', 0) >= engine_module.STORM // 2:
                    storm_entered.set()
                    release_storm.wait(timeout=10.0)
        return orig_compile_one(self, runtime, code, dicts)

    monkeypatch.setattr(engine_module.HirEngine, 'compile_one', gated_compile_one)
    with hir_session():
        drive(m.read, [(a, 1)])
        before = get_code_state(m.read)['deopts']
        gate_armed.set()
        try:
            for _ in range(1000):
                assert m.read(combined, 1) == 1
            assert storm_entered.wait(timeout=10.0)
            st_mid = get_code_state(m.read)
            # Detached while storm recompile is in flight: entry is 0, status stays READY, and deopts stopped
            # climbing immediately after tripping STORM // 2 instead of spinning all 1,000 calls.
            assert st_mid['state'] == 'READY', st_mid
            assert st_mid['entry'] == 0, st_mid
            assert st_mid['deopts'] - before <= engine_module.STORM, st_mid
        finally:
            release_storm.set()

        assert wait_jit_idle()
        st_after = get_code_state(m.read)
        assert st_after['state'] == 'READY' and st_after['entry'] != 0, st_after
        assert m.read(combined, 1) == 1
        assert m.read(a, 1) == 10


def test_noop_storm_review_restores_detached_entry(monkeypatch) -> None:
    m = _fresh()
    a = m.A(3)

    class _SubDict(dict):
        pass

    combined = m.A(0)
    combined.__dict__ = _SubDict({'v': 0, 'w': 0})

    orig_review = engine_module.HirEngine._review
    swallow_armed = threading.Event()
    swallowed = threading.Event()

    def review_once_noop(self, code, prev, *, runtime=None):  # noqa: ANN001, ANN202
        if code is m.read.__code__ and swallow_armed.is_set() and not swallowed.is_set():
            st = get_code_state(code)
            if st['deopts'] - prev.get('deopts_at_compile', 0) >= engine_module.STORM // 2:
                swallowed.set()
                return None
        return orig_review(self, code, prev, runtime=runtime)

    monkeypatch.setattr(engine_module.HirEngine, '_review', review_once_noop)
    with hir_session():
        drive(m.read, [(a, 1)])
        orig_entry = get_code_state(m.read)['entry']
        assert orig_entry != 0
        swallow_armed.set()
        # Drive exactly enough guard misses to detach at STORM // 2, then let the worker run the noop review.
        for _ in range(engine_module.STORM // 2 + 4):
            assert m.read(combined, 1) == 1
        assert wait_jit_idle()
        assert swallowed.is_set()
        # Because _review returned None (engine_compiled_nothing), finish_compile_request must restore the
        # detached entry rather than stranding the function at entry == 0.
        st_restored = get_code_state(m.read)
        assert st_restored['state'] == 'READY', st_restored
        assert st_restored['entry'] == orig_entry, st_restored
        assert m.read(a, 1) == 10


def test_multi_site_storm_attributes_sites_without_demoting() -> None:
    src = """
class Five:
    def __init__(self, v):
        self.a = v
        self.b = v + 1
        self.c = v + 2
        self.d = v + 3
        self.e = v + 4


def pick(x, k):
    if k == 0:
        return x.a
    if k == 1:
        return x.b
    if k == 2:
        return x.c
    if k == 3:
        return x.d
    return x.e
"""
    ns: dict = {'__name__': 'paal_hir_storms_multi'}
    exec(compile(src, '<hir-storms-multi>', 'exec'), ns)  # noqa: S102
    five_cls, pick = ns['Five'], ns['pick']

    class _SubDict(dict):
        pass

    good = five_cls(10)
    bad = five_cls(0)
    bad.__dict__ = _SubDict({'a': 1, 'b': 2, 'c': 3, 'd': 4, 'e': 5})

    with hir_session():
        drive(pick, [(good, k) for k in range(5)])
        assert 'Generic LOAD_ATTR' not in graph_of(pick)

        # Round-robin across all 5 LOAD_ATTR sites so each accumulates ~13 deopts when the 64-deopt storm
        # detaches (below `STORM // 4 = 16`). Multi-site attribution must despecialize all 5 sites without
        # falsely marking the function `observed` or demoting it to `hir_first`.
        md: dict = {}
        for _ in range(30):
            for i in range(65):
                k = i % 5
                assert pick(bad, k) == k + 1
            assert wait_jit_idle()
            md = dict(get_compiled_metadata(pick) or {})
            if len(md.get('despecialized', ())) >= 5 and not md.get('reprofile_sites'):
                break

        assert md.get('kind') == 'hir', md
        assert not md.get('settled'), md
        assert not md.get('observed'), md
        assert len(md.get('despecialized', ())) == 5, md
        before = get_code_state(pick)['deopts']
        for i in range(100):
            k = i % 5
            assert pick(bad, k) == k + 1
            assert pick(good, k) == 10 + k
        assert get_code_state(pick)['deopts'] == before
