"""
LOAD_SUPER_ATTR: super().attr and super().method(). The zero-arg super() form is the interesting one - super()
introspects tstate->current_frame to find self (localsplus[0]) and the __class__ freevar cell. Under the JIT that
current frame IS our eager-localsplus frame, so the introspection resolves exactly as the interpreter's would. The
LOAD_METHOD (oparg&1) form pushes a NULL marker beside the already-bound method, mirroring LOAD_GLOBAL's conditional
null.
"""
import time

import pytest

from .. import _rt
from .. import get_code_state
from .. import install
from .. import shutdown


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _await_ready(fn) -> str:  # noqa: ANN001
    deadline = time.monotonic() + 10.0
    while get_code_state(fn)['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.02)
    return get_code_state(fn)['state']


class _Base:
    def greet(self):  # noqa: ANN202
        return 'base'

    val = 100


class _Derived(_Base):
    def call_method(self):  # noqa: ANN202
        return super().greet()          # zero-arg super, method form (oparg & 1)

    def get_attr(self):  # noqa: ANN202
        return super().val              # zero-arg super, attr form

    def explicit(self):  # noqa: ANN202
        return super(_Derived, self).greet()  # explicit two-arg super  # noqa: UP008

    def with_args(self, a, b):  # noqa: ANN001, ANN202
        return super().greet() + f'-{a}-{b}'

    def greet(self):  # noqa: ANN202, F811
        return 'derived'


def test_zero_arg_super_method_and_attr() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    d = _Derived()
    install(threshold=1)
    try:
        for fn in (_Derived.call_method, _Derived.get_attr):
            for _ in range(3):
                d.call_method()
                d.get_attr()
            assert _await_ready(fn) == 'READY'
        assert d.call_method() == 'base'   # super().greet() reaches _Base, not _Derived's override
        assert d.get_attr() == 100
    finally:
        shutdown()


def test_explicit_super() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    d = _Derived()
    install(threshold=1)
    try:
        for _ in range(3):
            d.explicit()
        assert _await_ready(_Derived.explicit) == 'READY'
        assert d.explicit() == 'base'
    finally:
        shutdown()


def test_super_method_with_args() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    d = _Derived()
    install(threshold=1)
    try:
        for _ in range(3):
            d.with_args(1, 2)
        assert _await_ready(_Derived.with_args) == 'READY'
        assert d.with_args('x', 'y') == 'base-x-y'
    finally:
        shutdown()
