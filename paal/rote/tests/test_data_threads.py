# ruff: noqa: S101
"""
The forms over lists, dicts and sets with other threads in them: several threads run the fast paths on containers
that one more thread is rewriting - replacing items (the readers race the release of what they are reading), growing
and shrinking the lists (their item arrays move), adding and removing keys.
"""
import sys
import threading
import typing as ta

from ... import get_compiled_metadata
from ...testing import native_backend
from ...testing import wait_jit_idle
from ..testing import compiled
from ..testing import forms_compiled
from ..testing import rote_session


_READER = """
def f(xs, ys, d, st, n):
    bad = 0
    for i in range(n):
        t = xs[i & 7]
        a, b = t
        if a != b:
            bad += 1
        v = d['k']
        if v[0] != v[1] or v[1] < 1000:
            bad += 1
        if (i & 15) in d:
            w = d.get(i & 15)
            if w is not None and w[0] != w[1]:
                bad += 1
        if (i & 31) in st and i < 0:
            bad += 1
        xs[i & 7] = t
        d[i & 3] = t
        if not xs:
            bad += 1
        if ys:
            try:
                p, q, r = ys
            except ValueError:
                p = q = r = t
            if p[0] != p[1] or q[0] != q[1] or r[0] != r[1]:
                bad += 1
    return bad
"""

_WRITER = """
def g(xs, ys, d, st, keep, stop):
    j = 0
    while not stop:
        j += 1
        k = 1000 + j % 5000
        t = keep if j % 7 == 0 else (k, k)
        xs[j & 7] = t
        xs.append(t)
        if j % 3 == 0:
            xs.extend([t] * 40)
            del xs[8:]
        else:
            xs.pop()
        ys[j % 3] = t
        if j % 5 == 0:
            ys.append(t)
            ys.pop()
        d['k'] = t
        d[j & 15] = t
        d.pop((j + 5) & 15, None)
        if j % 64 == 0:
            for extra in range(100, 140):
                d[extra] = t
            for extra in range(100, 140):
                del d[extra]
        st.add(j & 31)
        st.discard((j + 9) & 31)
    return j
"""

_FORMS = frozenset({
    'BINARY_OP_SUBSCR_LIST_INT', 'BINARY_OP_SUBSCR_TUPLE_INT', 'BINARY_OP_SUBSCR_DICT', 'STORE_SUBSCR_LIST_INT',
    'STORE_SUBSCR_DICT', 'CONTAINS_OP_DICT', 'CONTAINS_OP_SET', 'UNPACK_SEQUENCE_TWO_TUPLE', 'UNPACK_SEQUENCE_LIST',
    'COMPARE_OP_INT', 'TO_BOOL_LIST',
})


def _fresh(src: str, name: str) -> ta.Any:
    ns: dict = {'__builtins__': __builtins__}
    exec(compile(src, f'<rote-{name}>', 'exec'), ns)  # noqa: S102
    return ns[name]


def test_readers_and_a_writer() -> None:
    if not native_backend():
        return
    f = _fresh(_READER, 'f')
    g = _fresh(_WRITER, 'g')
    keep = (int('4242'), int('4242'))  # one pair the writer puts everywhere, again and again: its count must come back
    first = (int('1000'), int('1000'))
    xs = [first] * 8
    ys = [first] * 3
    d: dict = {'k': first}
    st: set = set()
    stop: list[bool] = []
    count = sys.getrefcount(keep)

    for _ in range(3):
        assert f(xs, ys, d, st, 200) == 0
    bad: list[ta.Any] = []

    def read() -> None:
        try:
            for _ in range(40):
                bad.append(f(xs, ys, d, st, 1500))
        except BaseException as e:  # noqa: BLE001
            bad.append(e)

    def write() -> None:
        try:
            g(xs, ys, d, st, keep, stop)
        except BaseException as e:  # noqa: BLE001
            bad.append(e)

    with rote_session():
        compiled(f, (xs, ys, d, st, 10))
        writer = threading.Thread(target=write)
        readers = [threading.Thread(target=read) for _ in range(6)]
        writer.start()
        for t in readers:
            t.start()
        for t in readers:
            t.join()
        stop.append(True)
        writer.join()
        assert wait_jit_idle()
        assert f(xs, ys, d, st, 500) == 0
        md = get_compiled_metadata(f)
        assert md is not None
        # each thread specialized its own copy of the bytecode, and the code was compiled again with what they found
        assert forms_compiled(md) >= _FORMS, (_FORMS - forms_compiled(md), md['sites'])
    assert [b for b in bad if b != 0] == []
    assert len(bad) == 6 * 40
    xs.clear()
    ys.clear()
    d.clear()
    assert sys.getrefcount(keep) == count
