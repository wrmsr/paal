"""
LOAD_GLOBAL's self-filling inline cache (docs/42): CPython's LOAD_GLOBAL_MODULE / LOAD_GLOBAL_BUILTIN guards, compiled
by the optimizing tier against a per-site cell the slow path fills. Every way the cache must miss is checked against
the interpreter: a rebound value (no miss: the value is read live), a builtin shadowed by a new global and unshadowed,
a deleted global (NameError), the same code under other globals - a copy, a dict subclass, custom builtins, non-str
keys - and writers racing readers on other threads.
"""
import sys
import threading
import time
import types
import typing as ta

import pytest

from .. import get_compiled_metadata
from ..baseline.caches import GlobalCacheCells
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_compiled


##


def _src(body: str) -> str:
    return 'def f(x):\n' + ''.join(f'    {line}\n' for line in body.splitlines())


def _make(body: str, g: dict | None = None) -> tuple[types.FunctionType, dict]:
    ns: dict = {} if g is None else g
    ns.setdefault('__builtins__', __builtins__)
    exec(compile(_src(body), f'<global_cache {body[:20]!r}>', 'exec'), ns)  # noqa: S102
    return ns['f'], ns


def _optimize(fn: ta.Callable, *args: object) -> GlobalCacheCells:
    # drive fn to the optimizing tier; return its cache cells
    for _ in range(3):
        fn(*args)
    assert wait_compiled(fn) == 'READY'
    deadline = time.monotonic() + 60.0
    while (get_compiled_metadata(fn) or {}).get('kind') != 'optimized':
        assert time.monotonic() < deadline, 'never tiered up'
        for _ in range(20):
            fn(*args)
        time.sleep(0.01)
    cells = (get_compiled_metadata(fn) or {}).get('global_cache')
    assert isinstance(cells, GlobalCacheCells)
    return cells


def _outcome(fn: ta.Callable, *args: object) -> tuple:
    try:
        return 'ok', fn(*args)
    except Exception as e:  # noqa: BLE001
        return 'raised', type(e).__name__, str(e)


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def _opto():  # noqa: ANN202
    # installed in each test body, not a fixture (see testing.jit_session)
    return jit_session(threshold=1, specialize=True)


def _site(cells: GlobalCacheCells, k: int = 0) -> int:
    return sorted(o for o in cells.offsets if isinstance(o, int))[k]  # (the code's own sites, not inlined bodies')


def test_module_and_builtin_forms_hit() -> None:
    with _opto():
        f, g = _make('return x + G + len((1, 2))', {'G': 5})
        cells = _optimize(f, 1)
        assert f(1) == 8
        mod, bi = cells.read(_site(cells, 0)), cells.read(_site(cells, 1))
        assert mod.filled and not mod.is_builtin
        assert bi.filled and bi.is_builtin
        before = (mod.throttle, bi.throttle)
        for _ in range(200):
            assert f(1) == 8
        # the throttle only moves on a miss: 200 more calls all hit
        assert (cells.read(_site(cells, 0)).throttle, cells.read(_site(cells, 1)).throttle) == before


def test_rebinding_a_global_reads_the_new_value() -> None:
    with _opto():
        f, g = _make('return G * x', {'G': 2})
        _optimize(f, 3)
        for v in (5, 'ab', None, 7):
            g['G'] = v
            assert _outcome(f, 3) == _outcome(lambda x: v * x, 3)


def test_shadowing_and_unshadowing_a_builtin() -> None:
    with _opto():
        f, g = _make('return len(x)')
        _optimize(f, 'abc')
        for _ in range(3):
            assert f('abc') == 3
            g['len'] = lambda s: 99
            for _ in range(5):
                assert f('abc') == 99
            del g['len']
            for _ in range(5):
                assert f('abc') == 3


def test_deleted_global_raises_name_error() -> None:
    with _opto():
        f, g = _make('return G + x', {'G': 1})
        _optimize(f, 1)
        del g['G']
        got = _outcome(f, 1)
        assert got[:2] == ('raised', 'NameError')
        assert "'G'" in got[2]
        g['G'] = 10
        assert f(1) == 11


def test_call_form_pushes_the_null() -> None:
    with _opto():
        f, g = _make('return helper(x) + helper(x + 1)', {'helper': lambda v: v * 10})
        _optimize(f, 1)
        assert f(1) == 30
        g['helper'] = lambda v: -v
        assert f(1) == -3


def test_same_code_under_other_globals() -> None:
    with _opto():
        f, g = _make('return G + len(x)', {'G': 100})
        _optimize(f, 'ab')
        others = [
            {'G': 1, '__builtins__': __builtins__},
            dict(g),                                     # a copy: inherits the keys version, not the shared bit
            {'G': 2, 'len': lambda s: 0, '__builtins__': __builtins__},
        ]
        for _ in range(3):
            for og in [g, *others]:
                fo = types.FunctionType(f.__code__, og)
                expected = og['G'] + (0 if 'len' in og else 2)
                for _ in range(5):
                    assert fo('ab') == expected


def test_dict_subclass_globals_are_never_bypassed() -> None:
    with _opto():
        class Logging(dict):
            seen: list = []  # noqa: RUF012

            def __getitem__(self, k):  # noqa: ANN001, ANN204
                Logging.seen.append(k)
                return super().__getitem__(k)

        f, g = _make('return G + x', {'G': 1})
        _optimize(f, 1)
        lg = Logging(g)
        fo = types.FunctionType(f.__code__, lg)
        for _ in range(5):
            assert fo(1) == 2
        # LOAD_GLOBAL on non-dict-exact globals goes through the mapping protocol: the override must run every time
        assert Logging.seen.count('G') == 5


def test_custom_builtins() -> None:
    with _opto():
        f, g = _make('return len(x)')
        _optimize(f, 'abc')
        mine = {'len': lambda s: 42}
        fo = types.FunctionType(f.__code__, {'__builtins__': mine})
        for _ in range(5):
            assert fo('abc') == 42
            assert f('abc') == 3
        mine['len'] = lambda s: 7
        assert fo('abc') == 7
        del mine['len']
        assert _outcome(fo, 'abc')[:2] == ('raised', 'NameError')


def test_non_str_keys_in_globals() -> None:
    with _opto():
        f, g = _make('return G + x', {'G': 1})
        _optimize(f, 1)
        g[1] = 'not a str key'  # the table becomes general-keyed: never planned, always the ordinary lookup
        for _ in range(5):
            assert f(1) == 2
        g['G'] = 5
        assert f(1) == 6


def test_concurrent_writers_and_readers() -> None:
    with _opto():
        # Readers call through the cache while writers rebind the value, add and delete other globals (resizing the
        # keys and resetting versions), and shadow / unshadow a builtin. Every result must be one a sequential run
        # could give.
        f, g = _make('return (G, len(x))', {'G': 0})
        _optimize(f, 'ab')
        stop = threading.Event()
        errors: list = []

        def reader() -> None:
            try:
                while not stop.is_set():
                    gv, n = f('ab')
                    if not (isinstance(gv, int) and 0 <= gv < 1_000_000 and n in (2, -1)):
                        errors.append((gv, n))
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        def writer() -> None:
            i = 0
            while not stop.is_set():
                i += 1
                g['G'] = i % 1_000_000
                g[f'junk{i % 64}'] = i
                if i % 3 == 0:
                    g.pop(f'junk{(i + 7) % 64}', None)
                if i % 50 == 0:
                    g['len'] = lambda s: -1
                elif i % 50 == 25:
                    g.pop('len', None)

        threads = [threading.Thread(target=reader) for _ in range(3)] + [threading.Thread(target=writer)]
        for t in threads:
            t.start()
        time.sleep(1.5)
        stop.set()
        for t in threads:
            t.join(30)
        assert not errors, errors[:5]


def test_baseline_tier_has_no_cells() -> None:
    f, g = _make('return G', {'G': 1})
    with jit_session(threshold=1):
        f(0)
        assert wait_compiled(f) == 'READY'
        assert 'global_cache' not in (get_compiled_metadata(f) or {})


def test_sys_modules_function_uses_its_module_globals() -> None:
    with _opto():
        # a function defined in a real module (this one): its cache fills from the module's dict
        cells = _optimize(_module_level_user, 2)
        assert _module_level_user(2) == 2 * _MODULE_CONST
        assert all(cells.read(off).filled for off in cells.offsets)
        assert sys.modules[__name__].__dict__ is _module_level_user.__globals__


_MODULE_CONST = 21


def _module_level_user(x):  # noqa: ANN001, ANN202
    return x * _MODULE_CONST
