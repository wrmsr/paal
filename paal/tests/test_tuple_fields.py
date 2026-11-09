"""
NamedTuple field reads (docs/45): `v.x` resolving to collections' _tuplegetter, read as the item at its index - the
type's version guarded, the index inside the tuple's size - at a caller's LOAD_ATTR and inside an inlined method's
body. The groundwork for treating a NamedTuple as a record of known fields. Every way out against the interpreter.
"""
import collections
import time
import typing as ta

import pytest

from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend


##


class V(ta.NamedTuple):
    x: float
    y: float

    def norm2(self):  # noqa: ANN201
        return self.x * self.x + self.y * self.y


P = collections.namedtuple('P', 'a b c')  # noqa: PYI024


class Overriding(P):
    @property
    def b(self) -> str:
        return 'property'


def reads(vs):  # noqa: ANN001, ANN201
    s = 0.0
    for v in vs:
        s = s + v.x - v.y
    return s


def norms(vs):  # noqa: ANN001, ANN201
    s = 0.0
    for v in vs:
        s = s + v.norm2()
    return s


def pick(p):  # noqa: ANN001, ANN201
    return p.a, p.b, p.c


def _outcome(fn, *args):  # noqa: ANN001, ANN002, ANN202
    try:
        return 'ok', fn(*args)
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, str(e)


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def test_fields_are_read_by_index() -> None:
    vs = [V(float(i), 1.0) for i in range(30)]
    with jit_session(threshold=1, specialize=True):
        md = drive_to_optimized(reads, vs)
        assert any(e.tuple_index >= 0 for e in (md.get('attr_cache') or {}).values()), md
        assert reads(vs) == sum(i - 1.0 for i in range(30))
        short = tuple.__new__(V, (5.0,))  # shorter than its fields: _tuplegetter's IndexError
        assert _outcome(reads, [*vs[:3], short]) == ('IndexError', 'tuple index out of range')
        assert _outcome(reads, [*vs[:3], (1.0, 2.0)])[0] == 'AttributeError'  # a plain tuple: no field
        assert _outcome(reads, [*vs[:3], ta.cast('ta.Any', P(1.0, 2.0, 3.0))])[0] == 'AttributeError'

        md = drive_to_optimized(pick, P(1, 2, 3))
        assert pick(P(1, 2, 3)) == (1, 2, 3)
        assert pick(Overriding(1, 2, 3)) == (1, 'property', 3)  # another type at the site: its version
        assert _outcome(pick, tuple.__new__(P, (1, 2))) == ('IndexError', 'tuple index out of range')


def test_a_field_replaced_on_the_class_after_compiling() -> None:
    class Q(ta.NamedTuple):
        u: int
        w: int

    def get(q):  # noqa: ANN001, ANN202
        return q.u + q.w

    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(get, Q(1, 2))
        assert get(Q(1, 2)) == 3
        original = Q.u
        Q.u = property(lambda self: 100)  # type: ignore[assignment]  # the type's version moves
        try:
            assert get(Q(1, 2)) == 102
        finally:
            Q.u = original
        assert get(Q(1, 2)) == 3


def test_an_inlined_method_reads_fields() -> None:
    vs = [V(float(i), 2.0) for i in range(30)]
    with jit_session(threshold=1, specialize=True):
        for _ in range(60):
            vs[0].norm2()
        md = dict(drive_to_optimized(norms, vs))
        deadline = time.monotonic() + 60.0
        while (md.get('inline_pending') or not md.get('inlined')) and time.monotonic() < deadline:
            norms(vs)
            md = dict(get_compiled_metadata(norms) or {})
        assert md.get('inlined'), md
        assert norms(vs) == sum(i * i + 4.0 for i in range(30))
        short = tuple.__new__(V, (3.0,))
        assert _outcome(norms, [*vs[:2], short]) == ('IndexError', 'tuple index out of range')
        assert norms([V(10 ** 20, 1)]) == 0.0 + (10 ** 40 + 1)  # the body's float guard misses: the inline deopt
        assert norms(vs) == sum(i * i + 4.0 for i in range(30))
