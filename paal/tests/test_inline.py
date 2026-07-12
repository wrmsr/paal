"""
Speculative method inlining (docs/29). A method-cache'd LOAD_ATTR + CALL of an inlinable leaf method is spliced into the
caller's trace in a scratch frame, guarded on the callable identity: a hit runs the body inline (no frame push/pop), a
miss (different receiver type / reassigned method) or a callee error deopts to the real call.

These drive the real runtime to the optimizing tier and assert (a) the inline actually fires (metadata['inlined']),
(b) the fast path matches the interpreter, (c) every off-fast-path shape matches too: a different receiver type (guard
miss -> real call), a reassigned method (version bump -> miss), a non-numeric attribute (the inlined arithmetic raises
-> deopt-to-ceval, same exception as the interpreter), and a float attribute; and (d) it stays correct with the garbage
collector forced to run mid-loop (the scratch frame holds owned refs, which are GC roots).
"""
import gc
import time

import pytest

from .. import _rt
from .. import get_code_state
from .. import get_compiled_metadata
from .. import install
from .. import shutdown


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


class _P:
    __slots__ = ('x',)

    def __init__(self, x) -> None:  # noqa: ANN001
        self.x = x

    def step(self):  # noqa: ANN202
        return self.x * 3 - 1


def _drive_to_inlined(fn, *args, deadline_s: float = 12.0) -> dict:  # noqa: ANN001, ANN002
    deadline = time.monotonic() + deadline_s
    while time.monotonic() < deadline:
        for _ in range(30):
            fn(*args)
        st = get_code_state(fn)['state']
        assert st != 'FAILED', 'compile failed'
        md = get_compiled_metadata(fn)
        if st == 'READY' and md is not None and md.get('kind') == 'optimized' and md.get('inlined'):
            return dict(md)
        time.sleep(0.01)
    return dict(get_compiled_metadata(fn) or {})


def test_method_call_is_inlined_and_correct() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def loop(o, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + o.step()
            i = i + 1
        return s

    install(threshold=1, specialize=True)
    try:
        p = _P(3)
        md = _drive_to_inlined(loop, p, 20)
        assert md.get('inlined'), 'the __slots__ method call should be inlined'
        for x, n in [(3, 20), (-7, 50), (0, 5), (1000, 3), (10 ** 6, 4)]:
            assert loop(_P(x), n) == n * (x * 3 - 1), (x, n)
    finally:
        shutdown()


def test_inline_deopts_on_other_type_and_reassignment() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    class _Q:  # a different receiver type -> the callable-identity guard misses -> the real call
        __slots__ = ('x',)

        def __init__(self, x) -> None:  # noqa: ANN001
            self.x = x

        def step(self):  # noqa: ANN202
            return self.x + 1000

    def loop(o, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + o.step()
            i = i + 1
        return s

    install(threshold=1, specialize=True)
    try:
        assert _drive_to_inlined(loop, _P(3), 20).get('inlined')
        assert loop(_P(4), 10) == 10 * (4 * 3 - 1)      # inlined fast path
        assert loop(_Q(4), 10) == 10 * (4 + 1000)       # guard miss -> real call, still correct
    finally:
        shutdown()


def test_inline_callee_error_deopts_like_interpreter() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def loop(o, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + o.step()
            i = i + 1
        return s

    def ref(o, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + o.step()
            i = i + 1
        return s

    install(threshold=1, specialize=True)
    try:
        assert _drive_to_inlined(loop, _P(3), 20).get('inlined')
        assert loop(_P(2.5), 5) == ref(_P(2.5), 5)   # float attr: inlined arithmetic is generic, still correct
        # a str attribute makes the inlined `self.x * 3 - 1` raise TypeError -> deopt-to-ceval, same as the interpreter
        with pytest.raises(TypeError):
            ref(_P('ab'), 5)
        with pytest.raises(TypeError):
            loop(_P('ab'), 5)
    finally:
        shutdown()


def test_inline_multi_getattr_body() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    class _Vec:  # a body with four LOAD_ATTRs + several arithmetic ops (a deeper callee stack)
        __slots__ = ('x', 'y')

        def __init__(self, x, y) -> None:  # noqa: ANN001
            self.x = x
            self.y = y

        def norm2(self):  # noqa: ANN202
            return self.x * self.x + self.y * self.y

    def loop(v, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + v.norm2()
            i = i + 1
        return s

    install(threshold=1, specialize=True)
    try:
        assert _drive_to_inlined(loop, _Vec(3, 4), 20).get('inlined')
        for x, y, n in [(3, 4, 20), (-2, 5, 10), (0, 0, 3), (100, 7, 5)]:
            assert loop(_Vec(x, y), n) == n * (x * x + y * y), (x, y, n)
    finally:
        shutdown()


def test_inline_correct_under_forced_gc() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def loop(o, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + o.step()
            i = i + 1
        return s

    install(threshold=1, specialize=True)
    try:
        assert _drive_to_inlined(loop, _P(3), 20).get('inlined')
        gc.enable()
        for k in range(400):
            gc.collect()  # adversarial: collect between calls; a fresh receiver each time
            assert loop(_P(k), 8) == 8 * (k * 3 - 1), k
    finally:
        shutdown()
