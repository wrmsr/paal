# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
A spliced body that reads a global (docs/76). The body has no frame for LOAD_GLOBAL to run on; the function is
known, so its globals are: the name is looked up when the caller is compiled, a guard asks each time - of a cell's
watched word, kept by the runtime's dict watcher - that it is still that object, and the body goes on with the
object itself. A module's constant read in a small method, a module's function called from one.
"""
import builtins

import pytest

from ... import get_compiled_metadata
from ...engines import get_engine
from ...testing import wait_jit_idle
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_SRC = """
SCALE = 3
OFFSET = 1.5


def twice(x):
    return x * 2


class Meter:
    def __init__(self, v):
        self.v = v

    def scaled(self):
        return self.v * SCALE

    def shifted(self):
        return self.v + OFFSET

    def doubled(self):
        return twice(self.v) + SCALE

    def limited(self):
        if self.v > LIMIT:
            return LIMIT
        return self.v


LIMIT = 100


def use_scaled(m):
    return m.scaled() + 1


def use_shifted(m):
    return m.shifted()


def use_doubled(m):
    return m.doubled()


def use_limited(m):
    return m.limited()


def total(ms):
    t = 0
    for m in ms:
        t += m.scaled()
    return t
"""


def _module(tag: str) -> dict:
    ns: dict = {'__builtins__': builtins, '__name__': f'paal_hir_body_globals_{tag}'}
    exec(compile(_SRC, f'<hir-body-globals-{tag}>', 'exec'), ns)  # noqa: S102
    return ns


def test_bodies_that_read_globals_match_the_interpreter() -> None:
    ns = _module('check')
    m, big, f = ns['Meter'](7), ns['Meter'](1000), ns['Meter'](2.5)
    check(ns['use_scaled'], [(m,)], [(f,), (ns['Meter']('ab'),)])
    check(ns['use_shifted'], [(m,), (f,)], [(big,)])
    check(ns['use_doubled'], [(m,)], [(f,), (ns['Meter']('ab'),)])
    check(ns['use_limited'], [(m,), (big,)], [(f,)])
    check(ns['total'], [([m, big, m],)], [([],), ([f],)])


def test_a_body_that_reads_a_global_is_spliced_and_sees_the_global_change() -> None:
    ns = _module('splice')
    use_scaled, use_doubled = ns['use_scaled'], ns['use_doubled']
    m = ns['Meter'](7)
    with hir_session():
        md = drive(use_scaled, [(m,)])
        assert md['kind'] == 'hir' and (md['body_cells'] is not None or md['deps'] is not None), md
        graph = graph_of(use_scaled)
        assert 'GuardGlobal SCALE' in graph and 'CALL' not in graph, graph
        assert [use_scaled(m) for _ in range(50)] == [22] * 50
        ns['SCALE'] = 5  # the watched word is emptied before the store: the guard misses at once
        assert [use_scaled(m) for _ in range(30)] == [36] * 30
        ns['SCALE'] = 3
        assert [use_scaled(m) for _ in range(30)] == [22] * 30

        # a function of the module called from the body: its body in turn
        md = drive(use_doubled, [(m,)])
        assert md['kind'] == 'hir', md
        graph = graph_of(use_doubled)
        assert 'GuardGlobal twice' in graph and 'CALL' not in graph, graph
        assert [use_doubled(m) for _ in range(50)] == [17] * 50
        ns['twice'] = lambda x: x * 10
        assert [use_doubled(m) for _ in range(30)] == [73] * 30
        del ns['twice']
        try:
            use_doubled(m)
        except NameError:
            pass
        else:
            raise AssertionError('twice is gone')
        ns['twice'] = lambda x: x
        assert wait_jit_idle()
        for _ in range(200):  # (past any storm: whatever compiled it by now)
            assert use_doubled(m) == 10
        assert wait_jit_idle()
        assert use_doubled(m) == 10
        assert (get_compiled_metadata(use_doubled) or {}).get('kind') in ('hir', 'hir_first')


@pytest.mark.parametrize('table', [
    tuple((i, 0, 'fmt') for i in range(65)),
    frozendict({(i, 0): 'fmt' for i in range(65)}),
])
def test_spliced_large_table_follows_the_callees_globals(table) -> None:
    # The caller has a distinct binding for TABLE. A splice must watch the callee's dict.
    callee = _module('table_callee')
    caller = _module('table_caller')
    callee['TABLE'] = table
    caller['TABLE'] = object()
    exec('class Reader:\n    def read(self): return TABLE', callee)  # noqa: S102
    exec('def read(r): return r.read()', caller)  # noqa: S102
    read, r = caller['read'], callee['Reader']()
    with hir_session():
        assert drive(read, [(r,)])['kind'] == 'hir'
        graph = graph_of(read)
        assert 'ReadGlobal TABLE' in graph and 'CALL' not in graph, graph
        assert read(r) is table
        replacement = object()
        callee['TABLE'] = replacement
        assert all(read(r) is replacement for _ in range(30))
        del callee['TABLE']
        with pytest.raises(NameError):
            read(r)


def test_a_builtin_shadowed_by_a_global_after_the_compile_is_seen() -> None:
    src = (
        'class Bag:\n'
        '    def __init__(self, xs):\n'
        '        self.xs = xs\n'
        '    def kind(self):\n'
        '        return tuple\n'
        'def use(b):\n'
        '    return b.kind()\n'
    )
    ns: dict = {'__builtins__': builtins, '__name__': 'paal_hir_body_globals_shadow'}
    exec(compile(src, '<hir-body-globals-shadow>', 'exec'), ns)  # noqa: S102
    use, bag = ns['use'], ns['Bag']([1, 2])
    with hir_session():
        md = drive(use, [(bag,)])
        assert md['kind'] == 'hir', md
        assert 'GuardGlobal tuple' in graph_of(use)
        assert [use(bag) for _ in range(30)] == [tuple] * 30
        ns['tuple'] = list  # (a global of the builtin's name: the builtin form's word is watched in both dicts)
        assert [use(bag) for _ in range(30)] == [list] * 30
        del ns['tuple']
        assert [use(bag) for _ in range(30)] == [tuple] * 30


def test_globals_the_watcher_does_not_take_make_no_guard_that_never_passes() -> None:
    # A module's globals with a key that is not a str (legal, and the dict is then not the kind the watcher keys
    # on): the cell for a name read in a spliced body does not fill. A guard on it would never pass - every call a
    # way out to the interpreter - so the engine makes no such code for the caller: the compile from its profile is
    # refused, and the function keeps its first-tier code (docs/84).
    src = (
        'class Bag:\n'
        '    def __init__(self, v):\n'
        '        self.v = v\n'
        '    def scaled(self):\n'
        '        return self.v * FACTOR\n'
        'def use(b):\n'
        '    return b.scaled() + 1\n'
    )
    ns: dict = {'__builtins__': builtins, '__name__': 'paal_hir_body_globals_unwatched', 'FACTOR': 4}
    ns[42] = 'not a name'
    exec(compile(src, '<hir-body-globals-unwatched>', 'exec'), ns)  # noqa: S102
    use, bag = ns['use'], ns['Bag'](5)
    with hir_session():
        refused: dict[str, int] = get_engine('hir').refused  # type: ignore[attr-defined]
        before = refused.get('global', 0)
        for _ in range(8):
            for _ in range(40):
                assert use(bag) == 21
            assert wait_jit_idle()
        assert refused.get('global', 0) > before, refused
        md = get_compiled_metadata(use) or {}
        assert md.get('kind') == 'hir_first', md
        ns['FACTOR'] = 6
        assert [use(bag) for _ in range(30)] == [31] * 30


_OBJECTS = """
import unittest.mock


class Loud:
    calls = 0

    def __init__(self):
        object.__setattr__(self, 'w', 5)

    def __repr__(self):
        Loud.calls += 1
        return 'loud'

    def __getattr__(self, name):
        Loud.calls += 1
        raise AttributeError(name)

    @property
    def __class__(self):
        Loud.calls += 1
        return Loud


class Flat:
    def __init__(self, w):
        self.w = w


class Deep:
    def __init__(self, w):
        self.pad = None
        self.w = w * 100


def real(x):
    return x + 1


LOUD = Loud()
THING = Flat(7)
FAKE = unittest.mock.Mock(spec=real, return_value=41)


class User:
    def __init__(self):
        self.k = 1

    def loud(self):
        return LOUD

    def width(self):
        return THING.w + self.k

    def fake(self):
        return FAKE(self.k)


def use_loud(u):
    return u.loud()


def use_width(u):
    return u.width()


def use_fake(u):
    return u.fake()


def own_fake(n):
    t = 0
    for i in range(n):
        t += FAKE(i)
    return t
"""


def test_the_compile_runs_nothing_of_an_object_it_only_names() -> None:
    # A global whose __repr__, __getattr__ and __class__ all count their calls, read in a spliced body: the graph
    # holds it as a constant, is printed at every compile, and none of the three is ever called by that.
    ns: dict = {'__builtins__': builtins, '__name__': 'paal_hir_body_globals_objects'}
    exec(compile(_OBJECTS, '<hir-body-globals-objects>', 'exec'), ns)  # noqa: S102
    use_loud, user, loud_cls = ns['use_loud'], ns['User'](), ns['Loud']
    with hir_session():
        md = drive(use_loud, [(user,)])
        assert md['kind'] == 'hir', md
        text = graph_of(use_loud)
        assert 'GuardGlobal LOUD is <Loud at ' in text and 'CALL' not in text, text
        assert all(use_loud(user) is ns['LOUD'] for _ in range(50))
        assert wait_jit_idle()
        assert loud_cls.calls == 0, loud_cls.calls


def test_an_object_read_as_a_constant_is_not_taken_to_keep_its_class() -> None:
    # `THING.w` in a spliced body: the object is a constant, its class is not - assigning `__class__` to one with
    # another layout is seen (the read is guarded on the type, as any read is)
    ns: dict = {'__builtins__': builtins, '__name__': 'paal_hir_body_globals_class'}
    exec(compile(_OBJECTS, '<hir-body-globals-class>', 'exec'), ns)  # noqa: S102
    use_width, user = ns['use_width'], ns['User']()
    with hir_session():
        md = drive(use_width, [(user,)])
        assert md['kind'] == 'hir', md
        assert [use_width(user) for _ in range(50)] == [8] * 50
        ns['THING'].__class__ = ns['Deep']  # (same instance, another class: `w` is where Deep's instances keep it)
        assert [use_width(user) for _ in range(50)] == [8] * 50
        ns['THING'].__dict__.clear()
        ns['THING'].__init__(3)
        assert [use_width(user) for _ in range(50)] == [301] * 50
        ns['THING'] = ns['Flat'](1)
        assert [use_width(user) for _ in range(50)] == [2] * 50


def test_a_mock_that_says_it_is_a_function_is_called_as_the_mock_it_is() -> None:
    # Mock(spec=function) answers `__class__` with the function type: `isinstance` believes it. The compiler asks
    # the object's exact type, and calls the mock.
    ns: dict = {'__builtins__': builtins, '__name__': 'paal_hir_body_globals_mock'}
    exec(compile(_OBJECTS, '<hir-body-globals-mock>', 'exec'), ns)  # noqa: S102
    use_fake, own_fake, user, fake = ns['use_fake'], ns['own_fake'], ns['User'](), ns['FAKE']
    assert isinstance(fake, type(ns['real']))  # (the lie)
    with hir_session():
        for _ in range(8):
            for _ in range(40):
                assert use_fake(user) == 41
                assert own_fake(3) == 123
            assert wait_jit_idle()
        fake.return_value = 2
        assert [use_fake(user) for _ in range(30)] == [2] * 30
        assert [own_fake(3) for _ in range(30)] == [6] * 30
