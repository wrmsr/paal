"""
References borrowed from locals, with objects that are not immortal (docs/74, "One crash").

A local read onto the stack is a borrow in this engine's code wherever it can be; every way such a borrow ends - it
is stored, returned, captured, handed to a callee whose frame is pushed here, put in a container - has to leave the
object's reference count where the interpreter leaves it, on the compiled code and on every path out of it. One
call's outcome does not show a count that is off by one, and the names and small numbers most tests pass are
immortal, which hides it entirely: so these pass objects made for the purpose, and hold each one's count over ten
calls to the interpreter's (`check()` with `REFS_CALLS`).
"""
import typing as ta

import pytest

from .. import testing
from ..testing import check


##


class Box:
    def __init__(self, v=None):
        self.v = v

    def get(self):
        return self.v

    def put(self, v):
        self.v = v
        return self


def ident(x):
    return x


def second(a, b):
    return b


def gen(v):
    yield v
    yield v


def alias(x):
    y = x
    return y


def alias_two(x):
    y = x
    z = y
    return (y, z)


def swap(a, b):
    a, b = b, a
    return a


def tup(x, y):
    return (x, y, x)


def lst(x, y):
    return [x, y, x][1]


def store_attr(o, x):
    o.v = x
    return o.v


def store_attr_twice(o, x, y):
    o.v = x
    o.v = y
    return o.v


def store_item(d, k, v):
    d[k] = v
    return d[k]


def ret_arg(x):
    return x


def capture(x):
    return (lambda: x)()  # noqa: PLC3002  (the capture is the point)


def through_gen(x):
    return list(gen(x))


def known(x):
    return ident(x)


def known_second(x, y):
    return second(x, y)


def method(o, x):
    return o.put(x).get()


def loop_last(xs):
    last = None
    for x in xs:
        last = x
    return last


def loop_alias(xs, n):
    cur = xs
    i = 0
    while i < n:
        nxt = cur
        cur = nxt
        i += 1
    return cur


def delete(x):
    y = x
    del x
    return y


def rebind_while_held(x, y):
    return second(x, x := y) if False else (x, y)


def cond(x, y, flag):
    z = x if flag else y
    return z


def fmt(x):
    return '%s' % (x,)  # noqa: UP031  (BINARY_OP on a tuple holding the borrow)


def is_none(x, y):
    return x if y is None else y


def new(v=None):
    return Box(v)


def mortal(s):
    return ''.join([s[:1], s[1:]])


CASES = [
    (alias, lambda: (new(),)),
    (alias_two, lambda: (new(),)),
    (swap, lambda: (new(), new())),
    (tup, lambda: (new(), mortal('abc'))),
    (lst, lambda: (new(), mortal('abcd'))),
    (store_attr, lambda: (new(), new())),
    (store_attr_twice, lambda: (new(), new(), mortal('xy'))),
    (store_item, lambda: ({}, mortal('key'), new())),
    (ret_arg, lambda: (new(),)),
    (capture, lambda: (new(),)),
    (through_gen, lambda: (new(),)),
    (known, lambda: (new(),)),
    (known_second, lambda: (new(), mortal('pq'))),
    (method, lambda: (new(), new())),
    (loop_last, lambda: ([new(), new(), mortal('zz')],)),
    (loop_alias, lambda: (new(), 5)),
    (delete, lambda: (new(),)),
    (rebind_while_held, lambda: (new(), new())),
    (cond, lambda: (new(), new(), True)),
    (fmt, lambda: (mortal('hello'),)),
    (is_none, lambda: (new(), None)),
]


@pytest.mark.parametrize(('fn', 'make'), CASES, ids=[fn.__name__ for fn, _ in CASES])
def test_counts_are_the_interpreters(
        fn: ta.Callable[..., ta.Any],
        make: ta.Callable[[], tuple],
        monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 10)
    args = make()  # (the same objects in every call: their counts are what is watched)
    md = check(fn, [args], [])
    assert md['kind'] == 'hir', md
