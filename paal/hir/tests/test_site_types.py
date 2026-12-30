# ruff: noqa: ANN001, ANN201, ANN202, S101
# @paal-precheck-allow-any-unicode
"""
What the graph has established of an object's type reaches the `paal/llpy` helper inlined for it (docs/104): the
helper is compiled for that type (`emit_inline`'s `exact`), and its own look at `ob_type` is not in the code.

 - a dict's inlined lookup (`d[k]`, `d.get(k)`, `k in d`) is told whether it is a `dict` or a `frozendict` - the
   instruction's contract (`DictItem.frozen`, `Contains.kind`);
 - `ord(c)` is told whether `c` is a `str` or a `bytes` where a guard or the value's making says so (`Ord.kind`,
   written by the guard pass), and looks where nothing does.

What the code does is the interpreter's either way, on the types it was compiled for and on the ones it was not.
"""
import typing as ta

import pytest

from ...llpy.lib.builtins import ord_fast_inline
from ...llpy.lib.mappings import dict_probe0_contains_gen_inline
from ...llpy.lib.mappings import dict_probe0_contains_str_inline
from ...llpy.lib.mappings import dict_probe0_gen_inline
from ...llpy.lib.mappings import dict_probe0_str_inline
from ..lowering import builtins as lowering_builtins
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_DICT_SRC = """
def item(d, k):
    return d[k]

def item_or(d, k):
    try:
        return d[k]
    except KeyError:
        return -1

def get(d, k):
    return d.get(k)

def has(d, k):
    return k in d

def has_not(d, k):
    return k not in d
"""

_PROBES = (
    dict_probe0_str_inline,
    dict_probe0_gen_inline,
    dict_probe0_contains_str_inline,
    dict_probe0_contains_gen_inline,
)


class _SubDict(dict):
    def __getitem__(self, k):
        return ('sub', k)

    def get(self, k, default=None):
        return ('subget', k)

    def __contains__(self, k):
        return True


def _fresh(src: str) -> dict[str, ta.Any]:
    # (code of its own: a code object's profile and compiled code are shared by everything that runs it)
    ns: dict[str, ta.Any] = {}
    exec(compile(src, '<site_types>', 'exec'), ns)  # noqa: S102
    return ns


def _told(monkeypatch: pytest.MonkeyPatch) -> list[tuple[ta.Any, ta.Any]]:
    """Every `emit_inline` of the lowering's from here on, as (helper, `exact`)."""

    seen: list[tuple[ta.Any, ta.Any]] = []
    emit = lowering_builtins.emit_inline

    def recording(fn, *args, **kwargs):
        seen.append((fn, kwargs.get('exact')))
        return emit(fn, *args, **kwargs)

    monkeypatch.setattr(lowering_builtins, 'emit_inline', recording)
    return seen


@pytest.mark.parametrize('cls', [dict, frozendict])
@pytest.mark.parametrize('key', ['str', 'int'])
def test_a_dict_lookup_inlined_is_compiled_for_the_dict_it_is(cls, key, monkeypatch) -> None:
    keys: list[ta.Any] = ['alpha', 'beta', 'gamma'] if key == 'str' else [1, 20, 300]
    absent: ta.Any = 'zeta' if key == 'str' else 77
    plain = {k: [k] for k in keys}
    mine, other = cls(plain), (frozendict if cls is dict else dict)(plain)
    typical = [(mine, k) for k in keys]
    others = [
        (other, keys[0]),  # the other of the two: the guard's to refuse, never the helper's to find out
        (other, absent),
        (mine, absent),
        (_SubDict(plain), keys[0]),
        (cls(), keys[0]),
        (mine, (1, 2)),
        (mine, 2.5),
        ([1, 2, 3], 1),
    ]

    # what the helpers are told, at the lowering
    seen = _told(monkeypatch)
    ns = _fresh(_DICT_SRC)
    with hir_session():
        for name in ('item', 'item_or', 'get', 'has', 'has_not'):
            drive(ns[name], typical)
            ops = [ln for ln in graph_of(ns[name]).splitlines() if 'Dict' in ln or 'Contains' in ln]
            assert len(ops) == 1 and (('frozen' in ops[0]) == (cls is frozendict)), (name, ops)

    probes = [(fn.__name__, exact) for fn, exact in seen if fn in _PROBES]
    assert {exact['dict_obj'] for _, exact in probes if exact} >= {cls}
    assert all(exact is not None and exact['dict_obj'] in (dict, frozendict) for _, exact in probes), probes
    want_fns = {'dict_probe0_str_inline', 'dict_probe0_contains_str_inline'} if key == 'str' else \
        {'dict_probe0_gen_inline', 'dict_probe0_contains_gen_inline'}
    assert {name for name, exact in probes if exact == {'dict_obj': cls}} >= want_fns, probes
    monkeypatch.undo()

    # ... and what the code so made does
    ns = _fresh(_DICT_SRC)
    for name in ('item', 'item_or', 'get', 'has', 'has_not'):
        check(ns[name], typical, others)


_ORD_SRC = """
def of_item(s, i):
    c = s[i]
    return ord(c) + 1

def after_guard(c):
    n = len(c)
    if c == 'a' or c == b'a':
        return -1
    return ord(c) + n

def unknown(c):
    return ord(c) + 1
"""


def test_ord_is_compiled_for_the_type_the_graph_has(monkeypatch) -> None:
    seen = _told(monkeypatch)
    ns = _fresh(_ORD_SRC)
    with hir_session():
        drive(ns['of_item'], [('hello', 1), ('world', 2)])
        drive(ns['after_guard'], [('b',), ('c',)])
        drive(ns['unknown'], [('b',), ('c',)])
        for name, kind in (('of_item', 'Ord str'), ('after_guard', 'Ord str'), ('unknown', 'Ord v')):
            assert [ln for ln in graph_of(ns[name]).splitlines() if kind in ln], (name, graph_of(ns[name]))

    ords = [exact for fn, exact in seen if fn is ord_fast_inline]
    assert ords.count({'obj': str}) >= 2 and None in ords, ords  # (told twice; not told where nothing says)
    monkeypatch.undo()

    ns = _fresh(_ORD_SRC)
    check(ns['of_item'], [('hello', 1), ('world', 2)], [('héllo', 1), ('世界', 0), ('', 0), (b'ab', 0)])
    check(ns['after_guard'], [('b',), ('c',)], [(b'b',), ('',), ('bc',), ('\U0001f600',), (7,), ('a',)])
    check(ns['unknown'], [('b',), ('c',)], [(b'b',), ('',), ('bc',), (b'bc',), (7,)])

    ns = _fresh(_ORD_SRC)
    with hir_session():
        drive(ns['after_guard'], [(b'b',), (b'c',)])
        assert [ln for ln in graph_of(ns['after_guard']).splitlines() if 'Ord bytes' in ln], graph_of(ns['after_guard'])
    ns = _fresh(_ORD_SRC)
    check(ns['after_guard'], [(b'b',), (b'c',)], [('b',), (b'',), (b'bc',), (7,), (b'a',)])
