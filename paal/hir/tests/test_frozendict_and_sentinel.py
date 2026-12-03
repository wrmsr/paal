# ruff: noqa: ANN001, ANN201, ANN202, S101
"""
PEP 814 `frozendict` and PEP 661 `sentinel` support and optimizations under HIR:
- Pure C `Length`, `Truth`, `DictItem(frozen=True)` (+ `KeyError` landing elision), `DictGet(frozen=True)`,
  `Contains(kind=frozendict)`, `frozendict.{keys,values,items,copy}`, and lock-free `VirtualDictIter(frozen=True)`
  including mid-loop deopt materialization (`paal_make_dict_iter_steal`) and split-table `frozendict(obj.__dict__)`.
- Subclass soundness (`class SubFD(frozendict)` with overridden dunders/methods).
- Cross-call / cross-mutation CSE (`ForwardLoads`) and LICM (`HoistInvariants`) for immutable `frozendict`.
- Multi-threaded concurrent reads & iteration on combined and split-table `frozendict`s.
- `sentinel` truthiness (`_ALWAYS_TRUE_STATIC`), identity equality fast path (`_IDENTITY_EQ_TYPES` / `IsSame`, plus
  custom `__eq__` soundness), pure-key dict/frozendict/set hashing, writable `__module__` `__del__` soundness, and
  vault singleton symbolization.
"""
import concurrent.futures
import gc
import threading

import pytest

from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session
from ..vault.refs import RefSymbolizer
from ..vault.refs import ResolveContext
from ..vault.refs import SingletonRef
from ..vault.refs import resolve_ref


##


def test_frozendict_basic_ops() -> None:
    ns: dict = {}
    exec(
        """
S_KEY = sentinel('S_KEY')
CONST_FD = frozendict(a=1, b=2)
EMPTY_FD = frozendict()

def fd_len(d):
    return len(d)

def fd_truth(d):
    return 1 if d else 0

def fd_const_truth():
    return (bool(CONST_FD), bool(EMPTY_FD))

def fd_item(d, k):
    return d[k]

def fd_item_landing(d, k):
    try:
        return d[k]
    except KeyError:
        return -1

def fd_get(d, k, default):
    return d.get(k, default)

def fd_get_none(d, k):
    return d.get(k)

def fd_contains(d, k):
    return (k in d, k not in d)

def fd_copy_same(d):
    return d.copy() is d
""",
        ns,
    )
    fd_str = frozendict({'a': 10, 'b': 20, 'c': 30})
    fd_gen = frozendict({1: 'one', 2: 'two', ns['S_KEY']: 'sent', (1, 2): 'tup'})
    fd_empty = frozendict()

    with hir_session():
        drive(ns['fd_len'], [(fd_str,), (fd_empty,)])
        drive(ns['fd_truth'], [(fd_str,), (fd_empty,)])
        drive(ns['fd_const_truth'], [()])
        drive(ns['fd_item'], [(fd_str, 'a'), (fd_str, 'b')])
        drive(ns['fd_item_landing'], [(fd_str, 'a'), (fd_str, 'missing')])
        drive(ns['fd_get'], [(fd_str, 'b', 99), (fd_str, 'missing', 99)])
        drive(ns['fd_get_none'], [(fd_str, 'a'), (fd_str, 'missing')])
        drive(ns['fd_contains'], [(fd_str, 'a'), (fd_str, 'z')])
        drive(ns['fd_copy_same'], [(fd_str,)])

        assert ns['fd_len'](fd_str) == 3
        assert ns['fd_len'](fd_empty) == 0
        assert ns['fd_truth'](fd_str) == 1
        assert ns['fd_truth'](fd_empty) == 0
        assert ns['fd_const_truth']() == (True, False)
        assert ns['fd_item'](fd_str, 'a') == 10
        assert ns['fd_item'](fd_str, 'b') == 20
        assert ns['fd_item_landing'](fd_str, 'a') == 10
        assert ns['fd_item_landing'](fd_str, 'missing') == -1
        assert ns['fd_get'](fd_str, 'b', 99) == 20
        assert ns['fd_get'](fd_str, 'missing', 99) == 99
        assert ns['fd_get_none'](fd_str, 'a') == 10
        assert ns['fd_get_none'](fd_str, 'missing') is None
        assert ns['fd_contains'](fd_str, 'a') == (True, False)
        assert ns['fd_contains'](fd_str, 'z') == (False, True)
        assert ns['fd_copy_same'](fd_str) is True

        # General-key frozendict (int, sentinel, tuple)
        assert ns['fd_item'](fd_gen, 1) == 'one'
        assert ns['fd_item'](fd_gen, ns['S_KEY']) == 'sent'
        assert ns['fd_item'](fd_gen, (1, 2)) == 'tup'
        assert ns['fd_item_landing'](fd_gen, 999) == -1
        assert ns['fd_get'](fd_gen, ns['S_KEY'], None) == 'sent'
        assert ns['fd_get'](fd_gen, 999, 'def') == 'def'
        assert ns['fd_contains'](fd_gen, 2) == (True, False)
        assert ns['fd_contains'](fd_gen, ns['S_KEY']) == (True, False)
        assert ns['fd_contains'](fd_gen, 999) == (False, True)

        assert 'Length frozendict' in graph_of(ns['fd_len'])
        assert 'Truth frozendict' in graph_of(ns['fd_truth'])
        assert 'DictItem frozen' in graph_of(ns['fd_item'])
        assert 'DictItem frozen or land in ' in graph_of(ns['fd_item_landing'])
        assert 'DictGet frozen' in graph_of(ns['fd_get'])
        assert 'Contains frozendict' in graph_of(ns['fd_contains'])
        assert 'Contains not frozendict' in graph_of(ns['fd_contains'])


def test_frozendict_virtual_iters_and_deopt() -> None:
    ns: dict = {}
    exec(
        """
def iter_keys(d):
    out = []
    for k in d:
        out.append(k)
    return out

def iter_keys_view(d):
    out = []
    for k in d.keys():
        out.append(k)
    return out

def iter_values(d):
    total = 0
    for v in d.values():
        total += v
    return total

def iter_items(d):
    out = []
    for k, v in d.items():
        out.append((k, v))
    return out

def iter_values_deopt_mid(d, trigger):
    total = 0
    for v in d.values():
        if v == trigger:
            # Triggers deopt on non-int addition -> materializes dict_valueiterator mid-loop
            total += v
        else:
            total += v
    return total

def iter_items_deopt_mid(d):
    out = []
    for k, v in d.items():
        out.append((k, v + 1))
    return out
""",
        ns,
    )

    class _SplitBox:
        def __init__(self, a: int, b: int, c: int) -> None:
            self.a = a
            self.b = b
            self.c = c

    fd_str = frozendict({'a': 1, 'b': 2, 'c': 3})
    fd_gen = frozendict({10: 1, 20: 2, 30: 3})
    fd_empty = frozendict()
    fd_split = frozendict(_SplitBox(10, 20, 30).__dict__)

    with hir_session():
        drive(ns['iter_keys'], [(fd_str,)])
        drive(ns['iter_keys_view'], [(fd_str,)])
        drive(ns['iter_values'], [(fd_str,)])
        drive(ns['iter_items'], [(fd_str,)])
        drive(ns['iter_values_deopt_mid'], [(fd_str, -1)])
        drive(ns['iter_items_deopt_mid'], [(fd_str,)])

        assert ns['iter_keys'](fd_str) == ['a', 'b', 'c']
        assert ns['iter_keys_view'](fd_str) == ['a', 'b', 'c']
        assert ns['iter_values'](fd_str) == 6
        assert ns['iter_items'](fd_str) == [('a', 1), ('b', 2), ('c', 3)]
        assert ns['iter_values_deopt_mid'](fd_str, -1) == 6
        assert ns['iter_items_deopt_mid'](fd_str) == [('a', 2), ('b', 3), ('c', 4)]

        assert 'VirtualDictIter frozen keys' in graph_of(ns['iter_keys'])
        assert 'VirtualDictIter frozen keys' in graph_of(ns['iter_keys_view'])
        assert 'VirtualDictIter frozen values' in graph_of(ns['iter_values'])
        assert 'VirtualDictIter frozen items' in graph_of(ns['iter_items'])
        assert 'DictIterVal' in graph_of(ns['iter_items'])

        # Empty, general-key, and split-table frozendicts (split-table exercises deopt -> paal_make_dict_iter_steal!)
        for fd_x, exp_k, exp_v, exp_i in (
            (fd_empty, [], 0, []),
            (fd_gen, [10, 20, 30], 6, [(10, 1), (20, 2), (30, 3)]),
            (fd_split, ['a', 'b', 'c'], 60, [('a', 10), ('b', 20), ('c', 30)]),
        ):
            assert ns['iter_keys'](fd_x) == exp_k
            assert ns['iter_keys_view'](fd_x) == exp_k
            assert ns['iter_values'](fd_x) == exp_v
            assert ns['iter_items'](fd_x) == exp_i

        # Mid-loop deopt (float forces IntBinary deopt mid-loop -> materializes dict_valueiterator/dict_itemiterator)
        fd_mid = frozendict({'x': 1, 'y': 2.5, 'z': 3})
        assert ns['iter_values_deopt_mid'](fd_mid, 2.5) == 6.5
        assert ns['iter_items_deopt_mid'](fd_mid) == [('x', 2), ('y', 3.5), ('z', 4)]


def test_frozendict_subclasses() -> None:
    class SubFD(frozendict):
        def __len__(self) -> int:
            return 777

        def __bool__(self) -> bool:
            return False

        def __getitem__(self, k):
            return f'sub:{super().__getitem__(k)}'

        def __contains__(self, k) -> bool:
            return k == 'magic'

        def get(self, k, default=None):
            return f'subget:{k}:{default}'

        def __iter__(self):
            return iter(['override_k'])

        def values(self):
            return [999]

        def items(self):
            return [('override', 42)]

    ns: dict = {}
    exec(
        """
def ops(d, k):
    ks = []
    for k2 in d:
        ks.append(k2)
    vs = []
    for v in d.values():
        vs.append(v)
    its = []
    for ik, iv in d.items():
        its.append((ik, iv))
    return (
        len(d),
        bool(d),
        d[k],
        k in d,
        d.get(k, -1),
        ks,
        vs,
        its,
    )
""",
        ns,
    )
    exact = frozendict({'a': 1, 'b': 2})
    sub = SubFD({'a': 1, 'b': 2})

    with hir_session():
        drive(ns['ops'], [(exact, 'a')])
        assert ns['ops'](exact, 'a') == (2, True, 1, True, 1, ['a', 'b'], [1, 2], [('a', 1), ('b', 2)])
        # Subclass must NOT take exact-frozendict fast paths
        assert ns['ops'](sub, 'a') == (
            777, False, 'sub:1', False, 'subget:a:-1', ['override_k'], [999], [('override', 42)],
        )


def test_frozendict_cse_and_hoisting() -> None:
    ns: dict = {}
    exec(
        """
def opaque(x):
    return x + 1

def cse_across_call_and_mut(fd, md, k):
    n1 = len(fd)
    c1 = k in fd
    v1 = fd[k]
    g1 = fd.get(k, 0)
    md[k] = 123
    v2 = fd[k]
    g2 = fd.get(k, 0)
    y = opaque(n1)
    n2 = len(fd)
    c2 = k in fd
    return n1 + n2 + v1 + v2 + g1 + g2 + y + (1 if c1 and c2 else 0)

def hoist_with_dict_mut(fd, md, n):
    total = 0
    for i in range(n):
        md['k'] = i
        total += fd['a'] + fd.get('b', 0) + len(fd)
        if 'a' in fd:
            total += 1
    return total

def hoist_with_call(fd, n):
    total = 0
    for i in range(n):
        x = fd['a'] + len(fd)
        if 'a' in fd:
            total += opaque(x)
    return total
""",
        ns,
    )
    fd = frozendict({'a': 10, 'b': 20})
    md: dict = {}

    with hir_session():
        drive(ns['cse_across_call_and_mut'], [(fd, md, 'a')])
        drive(ns['hoist_with_dict_mut'], [(fd, md, 5)])
        drive(ns['hoist_with_call'], [(fd, 5)])

        assert ns['cse_across_call_and_mut'](fd, md, 'a') == 2 + 2 + 10 + 10 + 10 + 10 + 3 + 1
        assert ns['hoist_with_dict_mut'](fd, md, 5) == 5 * (10 + 20 + 2 + 1)
        assert ns['hoist_with_call'](fd, 5) == 5 * (10 + 2 + 1)

        g_cse = graph_of(ns['cse_across_call_and_mut'])
        assert g_cse.count('Length frozendict') == 1, g_cse
        assert g_cse.count('Contains frozendict') == 1, g_cse
        assert g_cse.count('DictItem frozen') == 1, g_cse
        assert 'DictGet frozen' not in g_cse, g_cse  # forwarded from DictItem across StoreDictItem!

        g_mut = graph_of(ns['hoist_with_dict_mut'])
        # Preheader (before loop header) should contain hoisted Length, Contains, DictItem, DictGet!
        assert g_mut.count('Length frozendict') == 1, g_mut
        assert g_mut.count('Contains frozendict') == 1, g_mut
        assert g_mut.count('DictItem frozen') == 1, g_mut
        assert g_mut.count('DictGet frozen') == 1, g_mut
        header_idx = g_mut.index('for_iter')
        assert g_mut.index('Length frozendict') < header_idx, g_mut
        assert g_mut.index('Contains frozendict') < header_idx, g_mut
        assert g_mut.index('DictItem frozen') < header_idx, g_mut
        assert g_mut.index('DictGet frozen') < header_idx, g_mut

        g_call = graph_of(ns['hoist_with_call'])
        call_header_idx = g_call.index('for_iter')
        assert g_call.index('Length frozendict') < call_header_idx, g_call
        assert g_call.index('Contains frozendict') < call_header_idx, g_call
        assert g_call.index('DictItem frozen') < call_header_idx, g_call


def test_frozendict_multithreaded_concurrent() -> None:
    ns: dict = {}
    exec(
        """
def hammer(fd_u, fd_g, fd_s, n):
    acc = 0
    for _ in range(n):
        acc += fd_u['a'] + fd_u.get('b', 0) + fd_u.get('missing', 1)
        if 'c' in fd_u:
            acc += len(fd_u)
        acc += fd_g[1] + fd_g.get(2, 0)
        acc += fd_s['x'] + fd_s.get('y', 0)
        for k, v in fd_u.items():
            acc += v
        for v in fd_g.values():
            acc += v
        for k, v in fd_s.items():
            acc += v
    return acc
""",
        ns,
    )

    class _Point:
        def __init__(self, x: int, y: int) -> None:
            self.x = x
            self.y = y

    fd_u = frozendict({'a': 1, 'b': 2, 'c': 3})
    fd_g = frozendict({1: 10, 2: 20})
    fd_s = frozendict(_Point(5, 7).__dict__)
    expected = ns['hammer'](fd_u, fd_g, fd_s, 100)

    with hir_session():
        drive(ns['hammer'], [(fd_u, fd_g, fd_s, 2)])

        barrier = threading.Barrier(9)

        def worker() -> int:
            barrier.wait()
            return ns['hammer'](fd_u, fd_g, fd_s, 100)

        def split_mutator() -> int:
            # Concurrently allocate instances of `_Point` and attach dynamic attributes to exercise shared split keys.
            barrier.wait()
            for i in range(200):
                p = _Point(i, i + 1)
                setattr(p, f'extra_{i % 12}', i)
            return 1

        with concurrent.futures.ThreadPoolExecutor(max_workers=9) as pool:
            futs = [pool.submit(worker) for _ in range(8)]
            mut_fut = pool.submit(split_mutator)
            results = [f.result() for f in futs]
            assert mut_fut.result() == 1
        assert results == [expected] * 8


def test_frozendict_and_sentinel_forced_deopt_check() -> None:
    ns: dict = {}
    exec(
        """
MARK = sentinel('MARK')
OTHER = sentinel('OTHER')

def combined(fd, k, val):
    total = len(fd)
    if fd:
        total += 10
    if k in fd:
        total += fd[k]
    total += fd.get(k, 7)
    try:
        total += fd['nope']
    except KeyError:
        total += 3
    for ik, iv in fd.items():
        if iv > 0:
            total += iv
    if val == MARK:
        total += 100
    if val != OTHER:
        total += 5
    if MARK:
        total += 1
    return total
""",
        ns,
    )
    fd1 = frozendict({'a': 2, 'b': 4})
    fd2 = frozendict()
    check(
        ns['combined'],
        [
            (fd1, 'a', ns['MARK']),
            (fd1, 'z', ns['OTHER']),
            (fd2, 'a', 'plain'),
        ],
    )


def test_sentinel_ops_and_soundness() -> None:
    ns: dict = {}
    exec(
        """
S1 = sentinel('S1')
S2 = sentinel('S2')
S_MAP = frozendict({S1: 11, S2: 22})
S_DICT = {S1: 101, S2: 202}

def sent_truth(s):
    return 1 if s else 0

def sent_eq_const(x):
    return (x == S1, x != S1)

def sent_eq_pair(a, b):
    return (a == b, a != b)

def sent_lookup(k):
    return (S_MAP[k], S_DICT[k], k in S_MAP, S_MAP.get(k, -1))

def sent_local_overwrite(s):
    x = s
    x = 0
    return x
""",
        ns,
    )

    class AlwaysEq:
        __hash__ = None  # type: ignore[assignment]

        def __eq__(self, other: object) -> bool:
            return True

        def __ne__(self, other: object) -> bool:
            return False

    class BoomEq:
        __hash__ = None  # type: ignore[assignment]

        def __eq__(self, other: object) -> bool:
            raise ValueError('boom_eq')

    with hir_session():
        s1, s2 = ns['S1'], ns['S2']
        drive(ns['sent_truth'], [(s1,)])
        drive(ns['sent_eq_const'], [(s1,), (s2,), (123,)])
        drive(ns['sent_eq_pair'], [(s1, s1), (s1, s2)])
        drive(ns['sent_lookup'], [(s1,), (s2,)])
        drive(ns['sent_local_overwrite'], [(s1,)])

        assert ns['sent_truth'](s1) == 1
        assert ns['sent_eq_const'](s1) == (True, False)
        assert ns['sent_eq_const'](s2) == (False, True)
        assert ns['sent_eq_const'](123) == (False, True)
        assert ns['sent_eq_pair'](s1, s1) == (True, False)
        assert ns['sent_eq_pair'](s1, s2) == (False, True)
        assert ns['sent_lookup'](s1) == (11, 101, True, 11)
        assert ns['sent_lookup'](s2) == (22, 202, True, 22)
        assert ns['sent_local_overwrite'](s1) == 0

        # Custom __eq__ MUST still be invoked when lhs/rhs is not identical to sentinel!
        assert ns['sent_eq_const'](AlwaysEq()) == (True, False)
        with pytest.raises(ValueError, match='boom_eq'):
            ns['sent_eq_const'](BoomEq())

        # Soundness check: sentinel.__module__ is writable and can hold an object with __del__,
        # so sentinel MUST NOT be in NO_FINALIZER: overwriting the last ref must run __del__!
        finalized: list[str] = []

        class FinalizerBox:
            def __del__(self) -> None:
                finalized.append('freed')

        def make_and_drop() -> None:
            tmp_s = sentinel('EPHEMERAL')
            tmp_s.__module__ = FinalizerBox()  # type: ignore[assignment]
            ns['sent_local_overwrite'](tmp_s)

        make_and_drop()
        gc.collect()
        assert finalized == ['freed']

        # IR assertions
        g_pair = graph_of(ns['sent_eq_pair'])
        assert 'IsSame' in g_pair, g_pair
        g_lookup = graph_of(ns['sent_lookup'])
        assert 'DictItem frozen' in g_lookup, g_lookup

    # Vault symbolization for frozendict & sentinel types
    sym = RefSymbolizer(ns['sent_truth'].__code__)
    ctx = ResolveContext(ns['sent_truth'].__code__)
    for tp, name in ((frozendict, 'frozendict'), (sentinel, 'sentinel')):
        ref = sym.symbolize(tp)
        assert isinstance(ref, SingletonRef) and ref.name == name
        assert resolve_ref(ref, ctx) is tp
