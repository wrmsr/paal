# ruff: noqa: ANN001, ANN201, ANN202, ANN204, B018, B904, BLE001, PLW0706, S101, TRY002, TRY203, TRY301
"""
How a block ends where it does not go on (paal.hir.lowering.ends, docs/83) - an exception raised, or raised again
out of a cleanup; a value yielded; a value sent to what a generator delegates to - and what the lowering does for
itself around them: the landing pad a raise goes through, the faulting instruction a handler is given, float
arithmetic that misses. Each held to the interpreter on every way out: the outcome, the exception's cause and
context, and - what only the pads and the instruction pointer decide - the line of every traceback entry and the
line each finished frame is left at.

Until docs/83 these were the built-in tier's code, called through an object of its lowering.
"""
import typing as ta

import pytest

from ..testing import check


##


def _where(e: BaseException) -> tuple:
    # each traceback entry below the caller's: its own line, and the line its frame - finished by now - reports
    out = []
    t = e.__traceback__.tb_next if e.__traceback__ is not None else None
    while t is not None:
        f = t.tb_frame
        first = f.f_code.co_firstlineno
        out.append((f.f_code.co_name, t.tb_lineno - first, None if f.f_lineno is None else f.f_lineno - first))
        t = t.tb_next
    return tuple(out)


def outcome(f, *args):
    try:
        return 'ok', f(*args)
    except BaseException as e:
        cause, context = e.__cause__, e.__context__
        return (
            type(e).__name__, repr(e.args),
            type(cause).__name__, type(context).__name__, e.__suppress_context__,
            _where(e),
        )


class Noop:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


##
# raised


def raised(x):
    if x < 0:
        raise ValueError(x)
    return x


def a_class(x):
    if x:
        raise IndexError
    return x


def whatever(x):
    if x is not None:
        raise x
    return 0


def chained(x):
    try:
        return 10 // x
    except ZeroDivisionError as e:
        raise KeyError(x) from e


def unchained(x):
    try:
        return 10 // x
    except ZeroDivisionError:
        raise KeyError(x) from None


def any_cause(x, cause):
    if x:
        raise ValueError(x) from cause
    return x


def again(x):
    try:
        return 10 // x
    except ZeroDivisionError:
        raise


def caught(x):
    try:
        if x < 0:
            raise ValueError(x)
        return x
    except ValueError as e:
        return -e.args[0]


def caught_in_with(x):
    with Noop():
        try:
            raise KeyError(x)
        except KeyError as e:
            return e.args[0] + 1


##
# raised again, out of a cleanup: the frame is left at the line that first raised


def after_with(x):
    with Noop():
        return 10 // x


def nested_with(x):
    with Noop():
        with Noop():
            return 10 // x


def in_finally(x):
    try:
        try:
            return 10 // x
        finally:
            pass
    finally:
        pass


def in_named_except(x):
    try:
        return 10 // x
    except Exception as ex:  # noqa: F841
        return 20 // x


def named_except_in_with(x):
    with Noop():
        try:
            return 10 // x
        except ZeroDivisionError as ex:  # noqa: F841
            return x.missing


def handled_further_out(x):
    try:
        with Noop():
            with Noop():
                return 10 // x
    except ZeroDivisionError as e:
        return _where(e)


_FAULTS: list[tuple[ta.Callable[..., ta.Any], list[ta.Any], list[ta.Any]]] = [
    (raised, [(3,), (-3,)], [('x',), (-2.5,), (None,)]),
    (a_class, [(0,), (1,)], [(None,), ('x',)]),
    (whatever, [(None,), (lambda: (ValueError(1),))], [
        (lambda: (KeyError,)), (5,), ('text',), (lambda: (KeyboardInterrupt(),))]),
    (chained, [(5,), (0,)], [('x',), (0.0,)]),
    (unchained, [(5,), (0,)], [('x',), (0.0,)]),
    (any_cause, [(0, None), (lambda: (1, KeyError(2))), (1, None)], [(1, IndexError), (1, 5), (1, 'cause')]),
    (again, [(5,), (0,)], [('x',), (None,)]),
    (caught, [(3,), (-3,)], [('x',), (-2.5,)]),
    (caught_in_with, [(3,), (4,)], [('x',), (None,)]),
    (after_with, [(5,), (0,)], [('x',), (2.5,)]),
    (nested_with, [(5,), (0,)], [('x',), (None,)]),
    (in_finally, [(5,), (0,)], [('x',), (0.0,)]),
    (in_named_except, [(5,), (0,)], [('x',), (0.0,)]),
    (named_except_in_with, [(5,), (0,)], [('x',), (0.0,)]),
    (handled_further_out, [(5,), (0,)], [('x',), (0.0,)]),
]


@pytest.mark.parametrize(('fn', 'typical', 'others'), _FAULTS, ids=[c[0].__name__ for c in _FAULTS])
def test_what_is_raised_is_raised_as_the_interpreter_raises_it(fn, typical, others) -> None:
    def with_fn(args):
        return (lambda: (fn, *args())) if callable(args) else (fn, *args)

    md = check(outcome, [with_fn(a) for a in typical], [with_fn(a) for a in others], subject=fn)
    assert md['kind'] == 'hir', md


##
# yielded, and sent on


def inner(n):
    total = 0
    for i in range(n):
        got = yield i
        if got is not None:
            total = total + got
    return total


def delegating(n):
    got = yield from inner(n)
    yield 'returned', got


def over_iterables(xs):
    yield from xs
    yield from iter(xs)
    return len(xs)


def catching(n):
    try:
        got = yield from inner(n)
    except ValueError as e:
        got = 'caught', e.args
    finally:
        yield 'leaving'
    yield got


def twice(n):
    a = yield from inner(n)
    b = yield from inner(a if isinstance(a, int) and a < 5 else 2)
    return a, b


def conducted(make, args, script):
    gen = make(*args)
    out: list = []
    try:
        out.append(next(gen))
        for step in script:
            if step == 'close':
                gen.close()
                out.append('closed')
            elif isinstance(step, type):
                out.append(gen.throw(step('thrown')))
            else:
                out.append(gen.send(step))
        out.extend(gen)
    except StopIteration as stop:
        out.append(('stopped', stop.value))
    except BaseException as e:  # (a GeneratorExit thrown in comes back out)
        out.append((type(e).__name__, repr(e.args), _where(e)))
    return out


_SENDS: list[tuple[ta.Callable[..., ta.Any], list[ta.Any], list[ta.Any]]] = [
    (delegating, [((6,), [None, 2, None]), ((3,), [])], [
        ((0,), []), ((6,), ['x']), ((6,), [1, ValueError]), ((6,), [1, 'close']), ((6,), [GeneratorExit]),
        ((2,), [None, None, None, None]), (('n',), [])]),
    (over_iterables, [(([1, 2, 3],), [None]), (((4, 5),), [])], [
        (('ab',), [None, None]), (([],), []), (([1, 2],), [7]), (([1, 2],), [KeyError]), ((5,), []),
        (([1, 2, 3],), ['close'])]),
    (catching, [((4,), [None, 1]), ((2,), [])], [
        ((4,), [ValueError]), ((4,), [1, ValueError, None]), ((4,), [KeyError]), ((4,), ['close']),
        ((4,), [1, 'x']), ((0,), [])]),
    (twice, [((3,), [1, 1]), ((2,), [None])], [
        ((3,), [9, 9]), ((3,), ['x', 'y']), ((0,), []), ((3,), [1, IndexError])]),
]


@pytest.mark.parametrize(('fn', 'typical', 'others'), _SENDS, ids=[c[0].__name__ for c in _SENDS])
def test_what_is_yielded_and_sent_is_what_the_interpreter_yields_and_sends(fn, typical, others) -> None:
    md = check(conducted, [(fn, *a) for a in typical], [(fn, *a) for a in others], subject=fn)
    assert md['kind'] == 'hir', md


##
# float arithmetic that the machine instruction is not the whole of


def divided(a, b):
    return a / b


def powered(a, b):
    return a ** b


def told(a, b):
    return a < b, not a, a == b


@pytest.mark.parametrize(('fn', 'typical', 'others'), [
    (divided, [(7.5, 2.0), (-1.0, 4.0)], [
        (1.0, 0.0), (1.0, -0.0), (0.0, 0.0), (float('inf'), 2.0), (float('nan'), 1.0), (1e308, 1e-308), (1.0, 2),
        ('a', 1.0)]),
    (powered, [(2.0, 3.0), (9.0, 0.5)], [
        (-8.0, 0.5), (10.0, 400.0), (0.0, -1.0), (float('nan'), 0.0), (1.0, float('nan')), (-1.0, float('inf')),
        (0.0, 0.0), (2.0, 3), ('a', 2.0)]),
    (told, [(1.5, 2.5), (0.0, 0.0), (3.0, -1.0)], [(float('nan'), 1.0), (1, 2), ('a', 'b'), (None, None)]),
], ids=['divided', 'powered', 'told'])
def test_float_arithmetic_misses_where_floats_own_does_more(fn, typical, others) -> None:
    md = check(outcome, [(fn, *a) for a in typical], [(fn, *a) for a in others], subject=fn)
    assert md['kind'] == 'hir', md
