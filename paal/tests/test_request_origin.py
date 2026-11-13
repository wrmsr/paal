"""
A compile request carries where it came from (docs/63): a weak reference to the function of the frame the eval hook
made it for, and the addresses of that frame's globals and builtins - nothing of the frame's held alive, only the
means to find its dicts again. The compiler names the dicts a code object's functions run in from that - each
LOAD_GLOBAL's form, the pair the optimized code is entered for, the dicts an inlined body from another module reads
its globals in - and never asks the collector for a code object's referrers, which is a walk of the whole heap with
the world stopped.
"""
import gc
import sys
import types
import weakref

import pytest

from .. import _rt
from .. import enqueue_compile_request
from .. import get_code_state
from .. import get_compiled_metadata
from ..baseline.inline import code_dicts
from ..baseline.inline import dicts_by_address
from ..baseline.inline import function_dicts
from ..baseline.inline import note_function_dicts
from ..baseline.inline import note_other_dicts
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import wait_jit_idle


def _namespace(src: str, **extra: object) -> dict:
    ns: dict = {'__builtins__': __builtins__, **extra}
    exec(compile(src, '<request-origin>', 'exec'), ns)  # noqa: S102
    return ns


def _take_request_for(code: types.CodeType) -> tuple | None:
    # (a raw session: no compile thread is taking requests, so whatever the hook queued is still there)
    found = None
    while (taken := _rt.take_compile_request_with_origin()) is not None:
        if taken[0] is code:
            found = taken
    return found


##
# the request


def test_a_request_from_the_hook_says_where_it_came_from() -> None:
    ns = _namespace('def f(a):\n    return a + 1\n')
    f = ns['f']
    _rt.install(threshold=1)
    try:
        assert f(1) == 2
        taken = _take_request_for(f.__code__)
    finally:
        _rt.uninstall()
    assert taken is not None
    code, function_ref, globals_addr, builtins_addr = taken
    assert code is f.__code__
    assert function_ref() is f
    assert (globals_addr, builtins_addr) == (id(ns), id(f.__builtins__))


def test_a_request_from_outside_the_hook_says_nothing() -> None:
    def f(a):
        return a + 1

    assert enqueue_compile_request(f)
    assert _rt.take_compile_request_with_origin() == (f.__code__, None, 0, 0)
    assert _rt.take_compile_request_with_origin() is None


def test_a_request_made_while_an_exception_is_thrown_in() -> None:
    # A generator first seen hot as it is thrown into: the hook is entered with the exception set, and the request
    # it makes must neither lose it nor trip over it - the addresses are taken, and nothing that could fail (and
    # would clear what is set).
    ns = _namespace('def gen():\n    yield 1\n')
    gen = ns['gen']
    _rt.install(threshold=2)
    try:
        g = gen()  # (the call that makes the generator: the code's first entry)
        with pytest.raises(ValueError, match='thrown in'):
            g.throw(ValueError('thrown in'))  # (its second: the request, made with the exception set)
        taken = _take_request_for(gen.__code__)
    finally:
        _rt.uninstall()
    assert taken is not None
    assert taken[1:] == (None, id(ns), id(gen.__builtins__))


def test_a_waiting_request_holds_nothing_of_its_frames() -> None:
    # A request may wait a long time; a namespace dropped meanwhile goes when it is dropped, finalizers and all.
    class Marker:
        pass

    ns = _namespace('def f(a):\n    return a + 1\n', marker=Marker())
    marker = weakref.ref(ns['marker'])
    code = ns['f'].__code__
    _rt.install(threshold=1)
    try:
        assert ns['f'](1) == 2
        del ns
        gc.collect()
        assert marker() is None  # (with the request still in the queue)
        taken = _take_request_for(code)
    finally:
        _rt.uninstall()
    assert taken is not None and taken[1]() is None


##
# what is noted


def test_a_codes_dicts_are_found_through_its_function() -> None:
    ns = _namespace('def f(a):\n    return a + 1\n')
    f = ns['f']
    code = f.__code__
    assert code_dicts(code) is None
    assert not note_function_dicts(code, ns, f.__builtins__, weakref.ref(f))
    noted = code_dicts(code)
    assert noted is not None
    assert noted.globals is ns and noted.builtins is f.__builtins__ and not noted.several
    assert function_dicts(code) == (ns, f.__builtins__)
    # ... and through nothing else: a namespace that is no module's is gone with its function
    del f, noted
    ns.clear()
    del ns
    gc.collect()
    assert code_dicts(code) is None


def test_a_closure_made_per_calls_dicts_are_found_through_its_module() -> None:
    name = 'paal_test_request_origin_module'
    mod = types.ModuleType(name)
    sys.modules[name] = mod
    try:
        exec('def make():\n    def inner(a):\n        return a + 1\n    return inner\n', mod.__dict__)  # noqa: S102
        inner = mod.make()
        code = inner.__code__
        note_function_dicts(code, inner.__globals__, inner.__builtins__, weakref.ref(inner))
        del inner
        gc.collect()
        noted = code_dicts(code)  # (the function is gone; the module its globals are the namespace of is not)
        assert noted is not None
        assert noted.globals is mod.__dict__ and not noted.several
        del noted
    finally:
        del sys.modules[name]
    ref = weakref.ref(mod)
    del mod
    gc.collect()
    assert ref() is None  # (noted, not kept)
    assert code_dicts(code) is None


def test_a_modules_dicts_are_found_by_their_addresses() -> None:
    import builtins  # noqa: PLC0415

    name = 'paal_test_request_origin_by_address'
    mod = types.ModuleType(name)
    g, b = mod.__dict__, builtins.__dict__
    assert dicts_by_address(id(g), id(b)) is None                # (no module of sys.modules has that namespace)
    sys.modules[name] = mod
    try:
        found = dicts_by_address(id(g), id(b))                   # (imported since the last look: looked for again)
        assert found is not None and found[0] is g and found[1] is b
        assert dicts_by_address(id(g), id(g)) is None            # not the ordinary builtins
        assert dicts_by_address(0, id(b)) is None
        assert dicts_by_address(id(found), id(b)) is None        # an address that is no module's namespace
        del found
    finally:
        del sys.modules[name]
    ref = weakref.ref(mod)
    del mod, g
    gc.collect()
    assert ref() is None                                         # (looked up, not kept)
    plain: dict = {'__name__': name}
    assert dicts_by_address(id(plain), id(b)) is None            # a dict that only says it is a module's


def test_dicts_that_cannot_be_found_again_still_tell_two_pairs_apart() -> None:
    ns = _namespace('def f(a):\n    return a + 1\n')
    f = ns['f']
    code = f.__code__
    assert not note_other_dicts(code, 8, 16)  # (nothing noted: nothing to differ from)
    assert not note_function_dicts(code, ns, f.__builtins__, weakref.ref(f))
    assert not note_other_dicts(code, id(ns), id(f.__builtins__))  # (the same pair)
    assert note_other_dicts(code, 8, 16)
    assert note_other_dicts(code, id(ns), id(f.__builtins__))  # (for good)
    noted = code_dicts(code)
    assert noted is not None and noted.several


def test_a_code_seen_in_two_namespaces_is_noted_so() -> None:
    compiled = compile('def f(a):\n    return a + K\n', '<request-origin>', 'exec')
    ns1: dict = {'__builtins__': __builtins__, 'K': 1}
    ns2: dict = {'__builtins__': __builtins__, 'K': 2}
    exec(compiled, ns1)  # noqa: S102
    exec(compiled, ns2)  # noqa: S102
    f1, f2 = ns1['f'], ns2['f']
    assert f1.__code__ is f2.__code__
    code = f1.__code__
    assert not note_function_dicts(code, ns1, f1.__builtins__, weakref.ref(f1))
    assert not note_function_dicts(code, ns1, f1.__builtins__, None)  # (again, and with no function: still the one)
    assert note_function_dicts(code, ns2, f2.__builtins__, weakref.ref(f2))
    assert note_function_dicts(code, ns1, f1.__builtins__, weakref.ref(f1))  # (for good)
    noted = code_dicts(code)
    assert noted is not None and noted.several


##
# compiled from it


_CALLEE = """
LIMIT = 10

def over(n):           # reads its own module's LIMIT
    return n > LIMIT
"""

_CALLER = """
def count(xs):
    t = 0
    for x in xs:
        if over(x):
            t += 1
    return t
"""


def test_nothing_asks_the_collector_for_referrers(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []
    real = gc.get_referrers

    def get_referrers(*objs: object) -> list:
        asked.append(sys._getframe(1).f_code.co_qualname)  # noqa: SLF001
        return real(*objs)

    monkeypatch.setattr(gc, 'get_referrers', get_referrers)
    callee = _namespace(_CALLEE)
    caller = _namespace(_CALLER, over=callee['over'])
    count = caller['count']
    xs = list(range(20))
    assert count(xs) == 9
    with jit_session(threshold=1, specialize=True):
        md = drive_to_optimized(count, xs)
        for _ in range(8):
            if md.get('inlined'):
                break
            for _ in range(100):
                assert count(xs) == 9
            wait_jit_idle()
            md = dict(get_compiled_metadata(count) or {})
        # the body from the other namespace is spliced, reading LIMIT in its own function's globals - which the
        # callee's own compile request named
        assert md.get('inlined'), md
        assert md.get('global_forms'), md
        for _ in range(5):  # (the spliced body's global cell fills on its first run: an inline deopt, once)
            assert count(xs) == 9
        before = get_code_state(count)['deopts']
        for _ in range(200):
            assert count(xs) == 9
        assert get_code_state(count)['deopts'] == before
        callee['LIMIT'] = 15
        assert count(xs) == 4
    assert asked == []


_PER_CALL = """
SCALE = 3

def outer(n):
    def inner(a):          # a function object made per call of outer, gone when it returns
        return a * SCALE + len('ab')
    return inner(n)
"""


def test_a_function_made_per_call_is_compiled_for_its_modules_dicts() -> None:
    # No function over `inner`'s code lives from one call of outer to the next - nor, likely, when its compile comes
    # round. The request made in the hook, while one ran, said which module's namespace its globals were.
    name = 'paal_test_request_origin_per_call'
    mod = types.ModuleType(name)
    sys.modules[name] = mod
    try:
        exec(compile(_PER_CALL, '<request-origin-per-call>', 'exec'), mod.__dict__)  # noqa: S102
        outer = mod.outer
        inner_code = next(c for c in outer.__code__.co_consts if isinstance(c, types.CodeType))
        with jit_session(threshold=1, specialize=True):
            md: dict = {}
            for _ in range(200):
                for i in range(50):
                    assert outer(i) == i * 3 + 2
                wait_jit_idle()
                md = dict(get_compiled_metadata(inner_code) or {})
                if md.get('kind') == 'optimized':
                    break
            assert md.get('kind') == 'optimized', md
            assert set((md.get('global_forms') or {}).values()) == {'module', 'builtin'}, md
            if _rt.global_watch_available():
                assert md.get('global_watch'), md
            mod.__dict__['SCALE'] = 5
            assert outer(2) == 12
    finally:
        del sys.modules[name]


_FINALIZED = """
def gen():
    try:
        yield
    except BaseException:
        finalized.append(1)
        raise

g = gen()
next(g)
"""


def test_a_dropped_namespace_is_finalized_when_it_is_dropped() -> None:
    # (CPython's test_generators.test_generator_resurrect, in short.) The module-level code and `gen` have each just
    # asked for a compile; the namespace they ran in is garbage the moment exec returns, and the collection right
    # after must find it so: the generator is closed then, not when the compile thread gets round to its request.
    with jit_session(threshold=1, specialize=True):
        for _ in range(20):
            finalized: list[int] = []
            exec(compile(_FINALIZED, '<request-origin-finalized>', 'exec'), {'finalized': finalized})  # noqa: S102
            gc.collect()
            assert finalized == [1]


_SHARED = """
def f(a):
    return a + K + len('ab')
"""


@pytest.mark.parametrize('late', [False, True])
def test_a_code_run_in_two_namespaces(late: bool) -> None:
    # One code object, two functions, two globals dicts with a different K each: compiled for neither pair - the
    # entry check of code compiled for one would send every frame of the other to the interpreter. `late`: the
    # second namespace's function first runs after the code was optimized for the first's.
    compiled = compile(_SHARED, '<request-origin-shared>', 'exec')
    ns1: dict = {'__builtins__': __builtins__, 'K': 100}
    ns2: dict = {'__builtins__': __builtins__, 'K': 200}
    exec(compiled, ns1)  # noqa: S102
    exec(compiled, ns2)  # noqa: S102
    f1, f2 = ns1['f'], ns2['f']
    assert f1.__code__ is f2.__code__
    with jit_session(threshold=1, specialize=True):
        if late:
            drive_to_optimized(f1, 1)
            wait_jit_idle()
        for _ in range(40):
            for i in range(50):
                assert f1(i) == i + 102
                assert f2(i) == i + 202
            if wait_jit_idle() and (get_compiled_metadata(f1) or {}).get('kind') == 'optimized':
                before = get_code_state(f1)['deopts']
                for i in range(200):
                    assert f1(i) == i + 102
                    assert f2(i) == i + 202
                if wait_jit_idle() and get_code_state(f1)['deopts'] == before:
                    break
        else:
            pytest.fail(f'never settled: {get_code_state(f1)} {get_compiled_metadata(f1)}')
        md = dict(get_compiled_metadata(f1) or {})
        assert md.get('kind') == 'optimized', md
        assert not md.get('global_watch'), md  # (entered for no one pair)
        ns1['K'], ns2['K'] = 1, 2
        assert (f1(0), f2(0)) == (3, 4)


def test_a_namespace_is_not_kept_by_having_been_compiled() -> None:
    class Marker:
        pass

    ns = _namespace('def f(a):\n    return a + K\n', K=1, marker=Marker())
    marker = weakref.ref(ns['marker'])
    f = ns['f']
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(f, 1)
        assert wait_jit_idle()
        assert f(2) == 3
        del f, ns
        for _ in range(3):
            gc.collect()
        assert marker() is None
