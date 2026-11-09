"""
Calls of every arity through jitted CALL / CALL_KW (docs/39). paal_call converts the argument window with
_PyObjectArray_FromStackRefArray, which writes up to MAX_STACKREF_SCRATCH (10) entries into the caller's scratch and
mallocs past that; a too-small scratch overran the C stack at 6-10 arguments, and freeing the malloc'd array at the
wrong address corrupted the heap at 11+. Each case runs native many times, comparing with the interpreter.
"""
import pytest

from .. import install
from .. import shutdown
from ..testing import native_backend
from ..testing import wait_compiled


def _target(*args, **kw):  # noqa: ANN002, ANN003, ANN202
    return len(args), sum(args), tuple(sorted(kw.items()))


class _Obj:
    def meth(self, *args, **kw):  # noqa: ANN002, ANN003, ANN201
        return _target(*args, **kw)


def _calls(o):  # noqa: ANN001, ANN202
    return (
        _target(),
        _target(1, 2, 3, 4, 5),
        _target(1, 2, 3, 4, 5, 6),
        _target(1, 2, 3, 4, 5, 6, 7, 8, 9, 10),
        _target(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11),
        _target(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15),
        _target(1, 2, 3, 4, 5, 6, 7, a=1, b=2, c=3),
        _target(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, a=1),
        o.meth(1, 2, 3, 4, 5, 6, 7, 8, 9),
        o.meth(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12),
        o.meth(1, 2, 3, 4, 5, 6, 7, 8, 9, k=0),
    )


def test_calls_of_every_arity_run_native() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')

    o = _Obj()
    expected = _calls(o)
    install(threshold=1, specialize=True)
    try:
        _calls(o)
        assert wait_compiled(_calls) == 'READY'
        for _ in range(2000):
            assert _calls(o) == expected
    finally:
        shutdown()
