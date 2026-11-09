"""
Direct calls that bind keywords and defaults (docs/43): CALL and CALL_KW to plain functions bound by paal_bind_args -
initialize_locals for the shapes without *args / **kwargs - and every irregular call left to the general path, whose
TypeError must be the interpreter's, word for word.
"""
import pytest

from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_compiled


##


def _dflt(a, b=10, c='c'):  # noqa: ANN001, ANN202
    return (a, b, c)


def _kwonly(a, *, k=3, m):  # noqa: ANN001, ANN202
    return (a, k, m)


def _posonly(a, /, b, c=5):  # noqa: ANN001, ANN202
    return (a, b, c)


def _star(*a, **k):  # noqa: ANN002, ANN003, ANN202
    return (a, sorted(k.items()))


class _M:
    def m(self, x, *, scale=2):  # noqa: ANN001, ANN201
        return x * scale


def _try(thunk):  # noqa: ANN001, ANN202
    try:
        return ('ok', thunk())
    except TypeError as e:
        return ('TypeError', str(e))


def shapes(x):  # noqa: ANN001, ANN202
    obj = _M()
    bound = obj.m
    out = [
        _dflt(x), _dflt(x, 2), _dflt(x, c='z'), _dflt(c='y', a=x), _dflt(x, 2, 3), _dflt(b=x, a=1),
        _kwonly(x, m=1), _kwonly(x, k=4, m=5), _kwonly(m=6, a=x),
        _posonly(x, 2), _posonly(x, b=3), _posonly(x, c=7, b=8),
        _star(x, y=1), obj.m(x), obj.m(x, scale=3), bound(x, scale=4),
    ]
    # each irregular call raises in the general path - the interpreter's message exactly. (A lambda keeps each call a
    # plain CALL / CALL_KW in its own frame.)
    out += [
        _try(lambda: _dflt()),                    # type: ignore[call-arg]  # missing a required argument
        _try(lambda: _dflt(x, 1, 2, 3)),          # type: ignore[call-arg]  # too many positional
        _try(lambda: _dflt(x, a=1)),              # type: ignore[misc]  # multiple values
        _try(lambda: _dflt(x, d=1)),              # type: ignore[call-arg]  # unexpected keyword
        _try(lambda: _dflt(x, bb=1)),             # type: ignore[call-arg]  # unexpected, with a suggestion
        _try(lambda: _kwonly(x)),                 # type: ignore[call-arg]  # missing keyword-only
        _try(lambda: _posonly(a=x, b=1)),         # type: ignore[call-arg]  # positional-only by keyword
        _try(lambda: obj.m(x, nope=1)),           # type: ignore[call-arg]
    ]
    return out


def test_binding_shapes_match_the_interpreter() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    expected = shapes(3)
    with jit_session(threshold=1, specialize=True):
        shapes(3)
        assert wait_compiled(shapes) == 'READY'
        drive_to_optimized(shapes, 3)
        for _ in range(5):
            assert shapes(3) == expected


def test_defaults_changed_after_tier_up_are_seen() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')

    def f(a, b=1, *, k=2):  # noqa: ANN001, ANN202
        return (a, b, k)

    def call(x):  # noqa: ANN001, ANN202
        return f(x), f(x, k=9)

    with jit_session(threshold=1, specialize=True):
        call(0)
        assert wait_compiled(call) == 'READY'
        drive_to_optimized(call, 0)
        assert call(1) == ((1, 1, 2), (1, 1, 9))
        f.__defaults__ = (50,)
        f.__kwdefaults__ = {'k': 60}
        assert call(1) == ((1, 50, 60), (1, 50, 9))
        f.__kwdefaults__ = None
        with pytest.raises(TypeError, match="missing 1 required keyword-only argument: 'k'"):
            call(1)


def test_more_parameters_than_the_binder_plans_for() -> None:
    # 34 parameters (the binder plans up to 32): the general path, same answers
    if not native_backend():
        pytest.skip('no native backend for this arch')
    params = ', '.join(f'p{i}' for i in range(33))
    args = ', '.join(str(i) for i in range(33))
    ns: dict = {}
    exec(  # noqa: S102
        f'def many({params}, p33=33):\n    return p0 + p32 + p33\n'
        f'def call(x):\n    return many({args}), many({args}, p33=x)\n',
        ns,
    )
    call = ns['call']
    expected = call(5)
    with jit_session(threshold=1, specialize=True):
        call(5)
        assert wait_compiled(call) == 'READY'
        drive_to_optimized(call, 5)
        assert call(5) == expected
