# ruff: noqa: ANN001, ANN201, ANN202, S101
"""
Globals and builtins read by code this engine compiled (docs/74, docs/83): a global is what the compile found, held
by a guard on a cell of this engine's that the runtime's watcher of the two dicts writes - or, where the LOAD_GLOBAL
stays a bytecode instruction, the interpreter's own lookup - and either way the code sees whatever the program
does to either dict afterwards.
"""
import builtins

import pytest

from ... import get_code_state
from ... import get_compiled_metadata
from ...testing import wait_jit_idle
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_SRC = """
K = 3

def helper(x):
    return x * K

def use(n):
    t = 0
    for i in range(n):
        t += helper(i) + len('ab')
    return t
"""


def test_a_global_rebound_and_a_builtin_shadowed_are_seen() -> None:
    ns: dict = {'__builtins__': builtins}
    exec(compile(_SRC, '<hir-globals>', 'exec'), ns)  # noqa: S102
    use = ns['use']
    want = use(50)
    with hir_session():
        md = drive(use, [(50,)])
        assert md['kind'] == 'hir' and (md['body_cells'] is not None or md['deps'] is not None), md
        for _ in range(100):
            assert use(50) == want
        ns['K'] = 4
        rebound = sum(i * 4 + 2 for i in range(50))
        assert [use(50) for _ in range(20)] == [rebound] * 20
        ns['len'] = lambda x: 10  # (a module global of the builtin's name)
        shadowed = sum(i * 4 + 10 for i in range(50))
        assert [use(50) for _ in range(20)] == [shadowed] * 20
        del ns['len']
        assert [use(50) for _ in range(20)] == [rebound] * 20
        ns['helper'] = lambda x: -x
        other = sum(-i + 2 for i in range(50))
        assert [use(50) for _ in range(20)] == [other] * 20
        del ns['K']
        ns['helper'] = None
        try:
            use(1)
        except TypeError:
            pass
        else:
            raise AssertionError('called None')
        assert (get_compiled_metadata(use) or {}).get('kind') in ('hir', 'hir_first')


_HELPERS = """
class Box:
    def __init__(self, w, h):
        self.w = w
        self.h = h

def area(b):
    return b.w * b.h

def clamp(x, lo, hi):
    if x < lo:
        return lo
    if x > hi:
        return hi
    return x

def total(boxes):
    t = 0
    for b in boxes:
        t = t + clamp(area(b), 2, 50)
    return t

def other(b):
    return -1

def too_few(b):
    return clamp(area(b), 2)

def too_many(b):
    return area(b, b)

def as_method(boxes):
    # (a function read off a class is called with its receiver; read off a module, with what it is given)
    return [area(b) + Box.area2(b) + b.area2() for b in boxes]

Box.area2 = area
"""


def _helpers() -> dict:
    ns: dict = {'__builtins__': builtins}
    exec(compile(_HELPERS, '<hir-helpers>', 'exec'), ns)  # noqa: S102
    return ns


def _graph(fn) -> str:  # noqa: ANN001
    return graph_of(fn)


def test_a_function_called_through_a_global_is_its_body() -> None:
    ns = _helpers()
    total, box = ns['total'], ns['Box']
    boxes = [box(i % 9, i % 4 + 1) for i in range(30)]
    want = total(boxes)
    with hir_session():
        for _ in range(60):
            ns['area'](boxes[1])
            ns['clamp'](5, 2, 50)
            ns['clamp'](1, 2, 50)
            ns['clamp'](99, 2, 50)
        md = drive(total, [(boxes,)])
        assert md['kind'] == 'hir', md
        spliced = {ns['area'].__code__, ns['clamp'].__code__}
        for _ in range(30):
            if spliced <= set((get_compiled_metadata(total) or {}).get('callee_profiles', ())):
                break
            # (compiled before its callees had profiles: it asks to be compiled again, and is)
            for _ in range(80):
                assert total(boxes) == want
            assert wait_jit_idle()
        # both calls are their bodies: guards that the globals are still those functions, and nothing called.
        # (The guard is on the name's watched cell where the code is compiled for its dicts - docs/76 - and on
        # the object the generic read loaded where it is not.)
        text = _graph(total)
        assert text.count('GuardGlobal area') + text.count('GuardGlobal clamp') == 2 or text.count('GuardIs') == 2, text
        assert ' CALL ' not in text, text
        for _ in range(50):
            assert total(boxes) == want
        # ... and a global rebound is the function called from then on
        ns['area'] = ns['other']
        rebound = sum(2 for _ in boxes)
        assert [total(boxes) for _ in range(30)] == [rebound] * 30
        ns['clamp'] = lambda x, lo, hi: x * 10
        assert [total(boxes) for _ in range(30)] == [-10 * len(boxes)] * 30
        del ns['area']
        try:
            total(boxes)
        except NameError:
            pass
        else:
            raise AssertionError('called a name that is gone')


def test_spliced_through_globals_matches_the_interpreter() -> None:
    ns = _helpers()
    total, box = ns['total'], ns['Box']
    boxes = [box(i % 9, i % 4 + 1) for i in range(30)]
    with hir_session():
        for _ in range(60):
            ns['area'](boxes[1])
            ns['clamp'](5, 2, 50)
            ns['clamp'](1, 2, 50)
            ns['clamp'](99, 2, 50)
    md = check(total, [(boxes,)], [([],), ([box(2.5, 2)],), ([box('a', 2)],), ([box(2 ** 29, 4)],), ([None],)])
    assert md['kind'] == 'hir', md


def test_a_call_with_the_wrong_number_of_arguments_raises_as_it_does() -> None:
    ns = _helpers()
    box = ns['Box']
    b = box(3, 4)
    with hir_session():
        for _ in range(60):
            ns['area'](b)
            ns['clamp'](5, 2, 50)
    for name in ('too_few', 'too_many'):
        md = check(ns[name], [(b,)], [(box(2.5, 2),), (None,)])
        assert md['kind'] == 'hir', md
    boxes = [box(i % 9, i % 4 + 1) for i in range(12)]
    md = check(ns['as_method'], [(boxes,)], [([],), ([box(2.5, 2)],), ([None],)])
    assert md['kind'] == 'hir', md


_WATCHED = """
SCALE = 3

def scaled(xs):
    t = 0
    for x in xs:
        t += x * SCALE + len(xs)
    return t
"""


def test_globals_are_read_by_the_watched_word_behind_a_check_at_entry() -> None:
    # (docs/76) The planner knows the one pair of dicts the function runs with: the code is compiled for them - a
    # check at entry - and each global read is one load of a word the runtime's dict watcher keeps.
    ns: dict = {'__builtins__': builtins}
    exec(compile(_WATCHED, '<hir-watched>', 'exec'), ns)  # noqa: S102
    scaled = ns['scaled']
    xs = [1, 2, 3, 4]
    want = scaled(xs)
    with hir_session():
        md = drive(scaled, [(xs,)])
        assert md['kind'] == 'hir', md
        assert md['site_plans'].watch_dicts == (id(ns), id(builtins.__dict__)), md['site_plans'].watch_dicts
        for _ in range(50):
            assert scaled(xs) == want
        # a watched global rebound, and a builtin shadowed by a global: seen at once
        ns['SCALE'] = 5
        assert [scaled(xs) for _ in range(20)] == [sum(x * 5 + 4 for x in xs)] * 20
        ns['len'] = lambda x: 100
        assert [scaled(xs) for _ in range(20)] == [sum(x * 5 + 100 for x in xs)] * 20
        del ns['len']
        ns['SCALE'] = 3
        assert [scaled(xs) for _ in range(20)] == [want] * 20


def test_the_same_code_under_other_globals_is_the_interpreters_from_its_first_instruction() -> None:
    # The check at entry failing: a function made from the same code object with globals of its own. Its frames
    # are handed to the interpreter before anything has run, and read *their* globals.
    import types  # noqa: PLC0415

    ns: dict = {'__builtins__': builtins}
    exec(compile(_WATCHED, '<hir-watched-2>', 'exec'), ns)  # noqa: S102
    scaled = ns['scaled']
    xs = [1, 2, 3, 4]
    want = scaled(xs)
    other_ns = {'__builtins__': builtins, 'SCALE': 10, 'len': lambda x: 1}
    other = types.FunctionType(scaled.__code__, other_ns, 'scaled_elsewhere')
    other_want = sum(x * 10 + 1 for x in xs)
    assert other(xs) == other_want
    with hir_session():
        md = drive(scaled, [(xs,)])
        assert md['kind'] == 'hir', md
        if md['site_plans'].watch_dicts is not None:
            # (the runtime may have seen both pairs by now and planned for neither: then there is no check to fail)
            assert md['site_plans'].watch_dicts[0] == id(ns)
        for _ in range(40):
            assert other(xs) == other_want
            assert scaled(xs) == want
        other_ns['SCALE'] = 11
        assert other(xs) == sum(x * 11 + 1 for x in xs)
        assert scaled(xs) == want
        assert wait_jit_idle()
        for _ in range(200):  # (past any storm: whatever the function is compiled by now, both are right)
            assert other(xs) == sum(x * 11 + 1 for x in xs)
            assert scaled(xs) == want
        assert wait_jit_idle()
        assert other(xs) == sum(x * 11 + 1 for x in xs) and scaled(xs) == want


_DEFINITIONS = """
import math


class Shape:
    def __init__(self, w):
        self.w = w


def helper(x):
    return x + 1


def make(n):
    out = []
    for i in range(n):
        out.append(Shape(helper(i)))
    return len(out), isinstance(out[0], Shape), math.floor(out[-1].w / 2)


COUNTER = 0


def bump(n):
    global COUNTER
    for _ in range(n):
        COUNTER += 1
    return COUNTER
"""


def test_a_definition_read_as_a_global_is_a_guard_and_a_constant() -> None:
    # (docs/76) In code compiled for its dicts, the function's own LOAD_GLOBAL of a function, a class, a builtin or
    # a module runs no instruction on the frame: a guard on the name's watched cell, then the object itself.
    ns: dict = {'__builtins__': builtins, '__name__': 'paal_hir_definitions'}
    exec(compile(_DEFINITIONS, '<hir-definitions>', 'exec'), ns)  # noqa: S102
    make = ns['make']
    want = make(20)
    with hir_session():
        md = drive(make, [(20,)])
        assert md['kind'] == 'hir' and (md['body_cells'] is not None or md['deps'] is not None), md
        text = graph_of(make)
        for name in ('range', 'Shape', 'helper', 'len', 'isinstance', 'math'):
            assert f'GuardGlobal {name} ' in text, (name, text)
        assert 'LOAD_GLOBAL' not in text, text
        assert [make(20) for _ in range(30)] == [want] * 30

        # each rebound, shadowed or deleted is seen at once: the watched word is emptied before the change
        ns['helper'] = lambda x: x + 3
        assert [make(20) for _ in range(30)] == [(20, True, 11)] * 30
        ns['len'] = lambda x: -1  # (a global of the builtin's name)
        assert [make(20) for _ in range(30)] == [(-1, True, 11)] * 30
        del ns['len']
        assert [make(20) for _ in range(30)] == [(20, True, 11)] * 30

        class Other:
            def __init__(self, w):
                self.w = w * 2

        ns['Shape'] = Other
        assert [make(20) for _ in range(30)] == [(20, True, 22)] * 30
        del ns['helper']
        try:
            make(3)
        except NameError:
            pass
        else:
            raise AssertionError('helper is gone')
        ns['helper'] = lambda x: x
        assert wait_jit_idle()
        for _ in range(200):  # (past any storm, whatever compiled it by now)
            assert make(20) == (20, True, 19)
        assert wait_jit_idle()
        assert make(20) == (20, True, 19)


def test_a_global_the_program_keeps_assigning_is_not_a_guard() -> None:
    # Not a definition: no wager on which object it is - its value is read through the watched cell. A name rebound
    # on every call empties that cell every time (and the refill is throttled): the read keeps leaving, the storm
    # names it, and it is lifted as itself - after which nothing leaves, and the function is still this engine's.
    ns: dict = {'__builtins__': builtins, '__name__': 'paal_hir_definitions_counter'}
    exec(compile(_DEFINITIONS, '<hir-definitions-counter>', 'exec'), ns)  # noqa: S102
    bump = ns['bump']
    with hir_session():
        md = drive(bump, [(10,)])
        assert md['kind'] == 'hir', md
        text = graph_of(bump)
        assert 'GuardGlobal COUNTER' not in text and 'ReadGlobal COUNTER' in text, text
        before = ns['COUNTER']
        for _ in range(100):
            bump(10)
        assert ns['COUNTER'] == before + 1000
        for _ in range(20):
            for _ in range(40):
                bump(10)
            assert wait_jit_idle()
            if (get_compiled_metadata(bump) or {}).get('despecialized'):
                break
        md = get_compiled_metadata(bump) or {}
        assert md.get('kind') == 'hir' and md.get('despecialized'), md
        deopts = get_code_state(bump)['deopts']
        for _ in range(200):
            bump(10)
        assert get_code_state(bump)['deopts'] == deopts


def test_the_same_code_under_other_globals_reads_its_own_definitions() -> None:
    # the entry check: a function of the same code object with globals of its own is the interpreter's
    import types  # noqa: PLC0415

    ns: dict = {'__builtins__': builtins, '__name__': 'paal_hir_definitions_twin'}
    exec(compile(_DEFINITIONS, '<hir-definitions-twin>', 'exec'), ns)  # noqa: S102
    make = ns['make']
    want = make(10)

    class Wide:
        def __init__(self, w):
            self.w = w * 100

    other_ns = {
        '__builtins__': builtins, 'Shape': Wide, 'helper': lambda x: x, 'math': ns['math'], 'len': lambda x: 7}
    twin = types.FunctionType(make.__code__, other_ns, 'make_twin')
    twin_want = (7, True, 450)
    assert twin(10) == twin_want
    with hir_session():
        md = drive(make, [(10,)])
        assert md['kind'] == 'hir', md
        for _ in range(60):
            assert twin(10) == twin_want
            assert make(10) == want
        assert wait_jit_idle()
        for _ in range(200):
            assert twin(10) == twin_want
            assert make(10) == want


##
# a global that is whatever the program last made it: read through its watched cell, by the engine's own code


_VALUES = """
LIMIT = 10
SCALE = 2.5
REGISTRY = {'a': 1}
counter = 0


def limited(x):
    return x if x < LIMIT else LIMIT


def scaled(x):
    return x * SCALE


def lookup(k):
    return REGISTRY.get(k, counter)


def bump():
    global counter
    counter = counter + 1
    return counter


def late():
    return NOT_YET
"""


def _values() -> dict:
    ns: dict = {'__name__': 'paal_hir_global_values'}
    exec(compile(_VALUES, '<hir-global-values>', 'exec'), ns)  # noqa: S102
    return ns


def test_a_globals_value_is_read_through_its_cell_and_seen_when_it_changes() -> None:
    ns = _values()
    limited, scaled, lookup, bump = ns['limited'], ns['scaled'], ns['lookup'], ns['bump']
    with hir_session():
        for fn, args in ((limited, (3,)), (scaled, (4,)), (lookup, ('a',)), (bump, ())):
            drive(fn, [args])
        graph = graph_of(limited)
        assert 'ReadGlobal LIMIT' in graph and 'LOAD_GLOBAL' not in graph, graph
        assert [limited(3), limited(30)] == [3, 10]
        ns['LIMIT'] = 20
        assert [limited(3), limited(30), limited(15)] == [3, 20, 15]
        ns['LIMIT'] = 2.5  # (another type: what follows the read is the interpreter's until a recompile)
        assert limited(3) == 2.5
        assert scaled(4) == 10.0
        ns['SCALE'] = 3
        assert scaled(4) == 12
        before = bump()
        assert [bump() for _ in range(50)] == list(range(before + 1, before + 51))
        assert lookup('zz') == ns['counter']
        ns['REGISTRY'] = {'zz': 'new'}
        assert lookup('zz') == 'new'
        del ns['LIMIT']
        with pytest.raises(NameError):
            limited(1)
        ns['LIMIT'] = 5
        assert [limited(9) for _ in range(20)] == [5] * 20


def test_reads_of_global_values_match_the_interpreter_on_every_way_out() -> None:
    ns = _values()
    check(ns['limited'], [(3,), (30,)], [(2.5,), ('a',)])
    check(ns['scaled'], [(4,)], [(1.5,), ('a',)])
    check(ns['lookup'], [('a',)], [('b',), (None,)])
    ns = _values()
    check(ns['late'], [()], [])
