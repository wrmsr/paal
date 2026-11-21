"""
Exceptions, differentially: every case runs in the interpreter first, then compiled - baseline and optimizing tier -
and must agree on everything observable: the exception's type and args, each traceback frame with its line number,
and the shape of the __cause__ / __context__ chain (docs/41). Includes the traceback entry ceval adds for the frame
that *catches* an exception (paal used to add entries only on frame exit, so a catching jitted frame was missing).
"""
import sys
import traceback

import pytest

from .. import get_compile_failure
from .. import get_compiled_metadata
from .. import install
from .. import shutdown
from ..testing import native_backend
from ..testing import wait_compiled


##


def _sig(e: BaseException | None, depth: int = 0) -> tuple | None:
    # everything observable about an exception, its traceback and its chain (frames in this file only)
    if e is None or depth > 4:
        return None
    frames = tuple(
        (f.name, f.lineno)
        for f in traceback.extract_tb(e.__traceback__)
        if f.filename == __file__
    )
    return (
        type(e).__name__,
        tuple(repr(a) for a in e.args),
        frames,
        _sig(e.__cause__, depth + 1),
        _sig(e.__context__, depth + 1) if not e.__suppress_context__ else 'suppressed',
    )


def _run(fn, *args):  # noqa: ANN001, ANN002, ANN202
    try:
        return ('ok', fn(*args))
    except Exception as e:  # noqa: BLE001
        return ('raised', _sig(e))


# -- the corpus


def _leaf(x):  # noqa: ANN001, ANN202
    return x[3]


def _mid(x):  # noqa: ANN001, ANN202
    return _leaf(x) + 1


def uncaught_through_frames(x):  # noqa: ANN001, ANN202
    return _mid(x) * 2


def caught_here(x):  # noqa: ANN001, ANN202
    try:
        _mid(x)
    except IndexError as e:
        return _sig(e)
    return None


def bare_reraise(x):  # noqa: ANN001, ANN202
    try:
        _mid(x)
    except IndexError:
        raise


def raise_e(x):  # noqa: ANN001, ANN202
    try:
        _mid(x)
    except IndexError as e:
        raise e  # noqa: TRY201 - deliberately not bare: a new traceback entry


def raise_from(x):  # noqa: ANN001, ANN202
    try:
        return {}[x]
    except KeyError as e:
        raise ValueError(f'no {x}') from e


def raise_from_none(x):  # noqa: ANN001, ANN202
    try:
        return 1 // x
    except ZeroDivisionError:
        raise RuntimeError('hidden') from None


def implicit_context(x):  # noqa: ANN001, ANN202
    try:
        return 1 // x
    except ZeroDivisionError:
        return [][x]


def finally_reraise(x):  # noqa: ANN001, ANN202
    log = []
    try:
        try:
            return _mid(x)
        finally:
            log.append('finally')
    except IndexError as e:
        return log, _sig(e)


def nested_handlers(x):  # noqa: ANN001, ANN202
    try:
        try:
            raise TypeError('inner')
        except TypeError:
            raise ValueError('outer') from None
    except ValueError as e:
        try:
            raise KeyError('third')
        except KeyError as k:
            return _sig(e), _sig(k)


def handler_in_loop(xs):  # noqa: ANN001, ANN202
    n = 0
    sigs = []
    for x in xs:
        try:
            n += 100 // x
        except ZeroDivisionError as e:
            sigs.append(_sig(e))
            n -= 1
    return n, sigs


def error_from_arith(x):  # noqa: ANN001, ANN202
    a = x + 1
    return a + 'b'


def error_from_attr(x):  # noqa: ANN001, ANN202
    return x.missing_attribute


def raise_in_except_else(x):  # noqa: ANN001, ANN202
    try:
        y = x + 1
    except TypeError:
        return 'no'
    else:
        raise LookupError(y)


def deep_catch_and_continue(xs):  # noqa: ANN001, ANN202
    out = []
    for x in xs:
        try:
            out.append(uncaught_through_frames(x))
        except IndexError as e:
            out.append(_sig(e))
    return out


class _CM:
    def __init__(self, suppress=False, fail_enter=False, fail_exit=False) -> None:  # noqa: ANN001
        self.suppress, self.fail_enter, self.fail_exit = suppress, fail_enter, fail_exit
        self.log: list = []

    def __enter__(self):  # noqa: ANN204
        self.log.append('enter')
        if self.fail_enter:
            raise OSError('enter')
        return 5

    def __exit__(self, t, v, tb) -> bool:  # noqa: ANN001
        self.log.append(('exit', t.__name__ if t else None))
        if self.fail_exit:
            raise OSError('exit')
        return self.suppress


def with_ok(x):  # noqa: ANN001, ANN202
    cm = _CM()
    with cm as c:
        x = x + c
    return x, cm.log


def with_propagates(x):  # noqa: ANN001, ANN202
    cm = _CM()
    try:
        with cm as c:
            raise ValueError(x + c)
    except ValueError as e:
        return _sig(e), cm.log


def with_suppresses(x):  # noqa: ANN001, ANN202
    cm = _CM(suppress=True)
    with cm:
        raise ValueError(x)
    return 'suppressed', cm.log


def with_nested_and_return(x):  # noqa: ANN001, ANN202
    a, b = _CM(), _CM()
    with a, b as c:
        return x + c, a.log, b.log


def with_enter_fails(x):  # noqa: ANN001, ANN202
    with _CM(fail_enter=True):
        return x


def with_exit_fails(x):  # noqa: ANN001, ANN202
    with _CM(fail_exit=True):
        raise ValueError(x)


def with_not_a_context_manager(x):  # noqa: ANN001, ANN202
    with x:
        return 1


_CASES = [
    (uncaught_through_frames, ([1],)),
    (caught_here, ([1],)),
    (bare_reraise, ([1],)),
    (raise_e, ([1],)),
    (raise_from, ('k',)),
    (raise_from_none, (0,)),
    (implicit_context, (0,)),
    (finally_reraise, ([1],)),
    (nested_handlers, (0,)),
    (handler_in_loop, ([5, 0, 2, 0, 1],)),
    (error_from_arith, (1,)),
    (error_from_attr, (1,)),
    (raise_in_except_else, (1,)),
    (deep_catch_and_continue, ([[1], [1, 2, 3, 4, 5], [1]],)),
    (with_ok, (1,)),
    (with_propagates, (1,)),
    (with_suppresses, (1,)),
    (with_nested_and_return, (1,)),
    (with_enter_fails, (1,)),
    (with_exit_fails, (1,)),
    (with_not_a_context_manager, (3,)),
]


@pytest.mark.parametrize('specialize', [False, True], ids=['baseline', 'optimized'])
def test_exceptions_match_the_interpreter(specialize: bool) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')

    expected = {fn.__name__: _run(fn, *args) for fn, args in _CASES}
    install(threshold=1, specialize=specialize)
    try:
        for fn, args in _CASES:
            for _ in range(3):
                _run(fn, *args)
            assert wait_compiled(fn) == 'READY', fn.__name__
            for _ in range(30 if specialize else 3):  # (a feedback compile tiers up after 8 native calls)
                _run(fn, *args)
            for helper in (_leaf, _mid):
                assert wait_compiled(helper) == 'READY'
        mismatches = []
        for fn, args in _CASES:
            got = _run(fn, *args)
            if got != expected[fn.__name__]:
                kind = (get_compiled_metadata(fn) or {}).get('kind')
                mismatches.append((fn.__name__, kind, expected[fn.__name__], got))
        assert not mismatches, mismatches
    finally:
        shutdown()


def test_sys_exc_info_inside_a_jitted_handler() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')

    def handler(x):  # noqa: ANN001, ANN202
        try:
            raise ValueError(x)
        except ValueError:
            t, v, tb = sys.exc_info()
            assert t is not None and v is not None and tb is not None
            return t.__name__, v.args, tb.tb_frame.f_code.co_name

    expected = handler(3)
    install(threshold=1)
    try:
        handler(3)
        assert wait_compiled(handler) == 'READY'
        for _ in range(5):
            assert handler(3) == expected
        assert sys.exc_info() == (None, None, None)
    finally:
        shutdown()


def _bump_instrumentation() -> None:
    # change the instrumentation version (as a debugger attaching does), with no tool left active afterwards
    mon = sys.monitoring
    mon.use_tool_id(4, 'paal-test-bump')
    mon.set_events(4, mon.events.PY_START)
    mon.set_events(4, 0)
    mon.free_tool_id(4)


# (whether `_BumpOnExit` bumps: not on the call that queues the compile - see the test)
_BUMPING = [True]


class _BumpOnExit:
    def __enter__(self):  # noqa: ANN204
        return self

    def __exit__(self, *exc):  # noqa: ANN002, ANN204
        if _BUMPING[0]:
            _bump_instrumentation()  # a debugger arriving in __exit__
        return False


def deopt_inside_handler(x):  # noqa: ANN001, ANN202
    # paal's landing pad pushes `lasti` for the with-handler; WITH_EXCEPT_START calls __exit__, after which the
    # post-call debugger check deopts the frame - and ceval's RERAISE 2 then restores instr_ptr from that lasti.
    try:
        with _BumpOnExit():
            return 1 // x
    except ZeroDivisionError as e:
        return _sig(e)


def test_deopt_inside_a_handler_reraises_in_the_interpreter() -> None:
    # The landing pad pushes `lasti`; a frame deopting inside the handler hands that stack to ceval, whose RERAISE
    # untags it. It must be CPython's tagged int (a PyLong there gave ceval a garbage instr_ptr; docs/41).
    if not native_backend():
        pytest.skip('no native backend for this arch')

    expected = deopt_inside_handler(0)
    install(threshold=1)
    try:
        # The call that queues the compile does not bump: for the moment a bump has a tool's events set, the code
        # is instrumented, and a compile that looks just then refuses it - for good. (The "open flake" of docs/42,
        # caught at last in docs/87: 'instrumented', twice in about twenty loaded runs of the tree.)
        _BUMPING[0] = False
        try:
            deopt_inside_handler(0)
            state = wait_compiled(deopt_inside_handler)
        finally:
            _BUMPING[0] = True
        failure = get_compile_failure(deopt_inside_handler)
        assert state == 'READY', (state, failure and failure.reason, failure and failure.detail)
        for _ in range(10):
            assert deopt_inside_handler(0) == expected
    finally:
        shutdown()
