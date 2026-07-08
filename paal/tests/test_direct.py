import gc
import threading
import time
import weakref

import paal
import paal._rt

from ..compiler import CodeCompiler
from ..compiler import CompileFailure


##


def _native_supported() -> bool:
    return paal.get_build_info()['machine'] in ('arm64', 'amd64')


def _compile_attach(fn) -> None:
    compiled = CodeCompiler().compile(fn.__code__)
    assert not isinstance(compiled, CompileFailure), (fn.__name__, compiled.reason, compiled.detail)
    assert compiled.metadata['kind'] == 'direct'
    paal._rt.attach_code(fn.__code__, compiled.mem, 0, compiled.metadata)


##


def test_direct_branch() -> None:
    if not _native_supported():
        return

    def choose(x):
        if x:
            y = 1
        else:
            y = 2
        return y

    _compile_attach(choose)

    paal.install(threshold=1000000)
    try:
        assert choose(1) == 1
        assert choose(0) == 2
        assert choose([]) == 2
        assert choose('x') == 1
        assert choose(None) == 2
        assert paal.get_code_state(choose)['native_calls'] == 5
    finally:
        paal.shutdown()


def test_direct_while_loop() -> None:
    if not _native_supported():
        return

    def sum_to(n):
        i = 0
        acc = 0
        while i < n:
            acc = acc + i
            i = i + 1
        return acc

    _compile_attach(sum_to)

    paal.install(threshold=1000000)
    try:
        assert sum_to(0) == 0
        assert sum_to(1) == 0
        assert sum_to(100) == 4950
        assert paal.get_code_state(sum_to)['native_calls'] == 3
    finally:
        paal.shutdown()


def test_direct_while_true_loop() -> None:
    if not _native_supported():
        return

    def count_down(n):
        while True:
            n = n - 1
            if n < 0:
                return n

    _compile_attach(count_down)

    paal.install(threshold=1000000)
    try:
        assert count_down(10) == -1
    finally:
        paal.shutdown()


def test_direct_binary_and_compare_ops() -> None:
    if not _native_supported():
        return

    def ops(a, b):
        c = a - b
        d = a * c
        e = d % 7
        return e <= a

    _compile_attach(ops)

    paal.install(threshold=1000000)
    try:
        assert ops(10, 4) is (((10 * (10 - 4)) % 7) <= 10)
        assert ops(1, 9) is (((1 * (1 - 9)) % 7) <= 1)
    finally:
        paal.shutdown()


def test_direct_string_semantics() -> None:
    if not _native_supported():
        return

    def join3(a, b, n):
        i = 0
        r = a
        while i < n:
            r = r + b
            i = i + 1
        return r

    _compile_attach(join3)

    paal.install(threshold=1000000)
    try:
        assert join3('x', 'y', 3) == 'xyyy'
        assert join3(0, 5, 4) == 20
    finally:
        paal.shutdown()


def test_direct_none_jumps() -> None:
    if not _native_supported():
        return

    def none_pick(x):
        if x is None:
            return 'none'
        return 'some'

    def not_none_pick(x):
        if x is not None:
            return x
        return 'fallback'

    _compile_attach(none_pick)
    _compile_attach(not_none_pick)

    paal.install(threshold=1000000)
    try:
        assert none_pick(None) == 'none'
        assert none_pick(5) == 'some'
        assert not_none_pick(7) == 7
        assert not_none_pick(None) == 'fallback'
    finally:
        paal.shutdown()


def test_direct_exception_propagation() -> None:
    if not _native_supported():
        return

    class Bad:
        def __add__(self, other):
            raise RuntimeError('boom')

    class BadBool:
        def __bool__(self):
            raise ValueError('nope')

    def add_loop(a, b, n):
        i = 0
        r = a
        while i < n:
            r = r + b
            i = i + 1
        return r

    def truthy(x):
        if x:
            return 1
        return 2

    _compile_attach(add_loop)
    _compile_attach(truthy)

    paal.install(threshold=1000000)
    try:
        try:
            add_loop(Bad(), Bad(), 5)
        except RuntimeError as e:
            assert e.args == ('boom',)  # noqa
        else:
            raise AssertionError('expected RuntimeError')

        try:
            truthy(BadBool())
        except ValueError as e:
            assert e.args == ('nope',)  # noqa
        else:
            raise AssertionError('expected ValueError')
    finally:
        paal.shutdown()


def test_direct_reference_balance() -> None:
    if not _native_supported():
        return

    class Obj:
        pass

    def hold(o):
        t = o
        u = t
        if u is None:
            return 0
        return 1

    _compile_attach(hold)

    paal.install(threshold=1000000)
    try:
        o = Obj()
        ref = weakref.ref(o)
        for _ in range(100):
            assert hold(o) == 1
        del o
        gc.collect()
        assert ref() is None, 'compiled code leaked a reference to its argument'
    finally:
        paal.shutdown()


def test_direct_threaded_calls() -> None:
    if not _native_supported():
        return

    def add_loop(a, b, n):
        i = 0
        r = a
        while i < n:
            r = r + b
            i = i + 1
        return r

    _compile_attach(add_loop)

    errors: list[Exception] = []

    def worker() -> None:
        try:
            for _ in range(500):
                assert add_loop(0, 1, 50) == 50
        except Exception as e:  # noqa
            errors.append(e)

    paal.install(threshold=1000000)
    try:
        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not errors, errors
    finally:
        paal.shutdown()


def test_jit_thread_compiles_direct_loop() -> None:
    if not _native_supported():
        return

    def spin(n):
        acc = 0
        while 0 < n:
            acc = acc + n
            n = n - 1
        return acc

    paal.install(threshold=1)
    try:
        assert spin(3) == 6

        deadline = time.monotonic() + 2.0
        state = paal.get_code_state(spin)
        while state['state'] != 'READY' and time.monotonic() < deadline:
            time.sleep(0.01)
            state = paal.get_code_state(spin)

        assert state['state'] == 'READY'
        assert state['entry'] != 0
        assert paal.is_compiled(spin)

        metadata = paal.get_compiled_metadata(spin)
        assert metadata is not None
        assert metadata['kind'] == 'direct'

        before = state['native_calls']
        assert spin(100) == 5050
        state = paal.get_code_state(spin)
        assert state['native_calls'] == before + 1
    finally:
        paal.shutdown()
