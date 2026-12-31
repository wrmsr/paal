# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Wave 5 regression tests:
- Sound `FOR_ITER_LIST`/`TUPLE` `InterpreterHints` (never emit deopting `GuardType list` on `GET_ITER` in `hir_first`).
- Zero-deopt `Optional[T]` truthiness (`TO_BOOL` handles `None` alongside `T` in a single pointer compare).
- Zero-hot-path cold-deopt `miss_store` recording with instant zero-probe PIC upgrades (`instant_reprofiles`).
- Managed-dict class-default `LoadField(keys_version=...)` + direct `managed_dict` promotion when `GuardType` has 0
  misses.
"""
import re

from ... import get_code_state
from ... import get_compiled_metadata
from ...engines import INLINE_COMPILE_WORKER
from ...engines import CompileJob
from ...engines import get_engine
from ...runtime import _RUNTIME
from ...testing import wait_jit_idle
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


def test_for_iter_list_hint_does_not_deopt_custom_iterable() -> None:
    class Bag:
        def __init__(self, items: list[int]) -> None:
            self.items = items

        def __iter__(self):
            return iter(self.items)

    def total(bag: Bag) -> int:
        s = 0
        for x in bag:
            s += x
        return s

    b = Bag([1, 2, 3, 4])
    # Warm in CPython so CPython specializes the loop to FOR_ITER_LIST.
    for _ in range(50):
        assert total(b) == 10

    with hir_session(threshold=10**9):
        eng = get_engine('hir')
        eng.compile_one(_RUNTIME, INLINE_COMPILE_WORKER, CompileJob(total.__code__, None))
        md = get_compiled_metadata(total)
        assert md is not None and md['kind'] == 'hir_first'
        de_before = get_code_state(total)['deopts']
        for _ in range(30):
            assert total(b) == 10
        assert get_code_state(total)['deopts'] == de_before


def test_optional_truth_zero_deopt_for_match_and_containers() -> None:
    pat = re.compile(r'[a-z]+')

    def check_match(s: str) -> int:
        m = pat.match(s)
        return 1 if m else 0

    def check_opt_list(xs: list[int] | None) -> int:
        return len(xs) if xs else -1

    check(check_match, [('abc',), ('xyz',)], [('123',), ('',)])
    check(check_opt_list, [([1, 2],), ([],)], [(None,), ((1,),)])

    def fresh_match(s: str) -> int:
        m = pat.match(s)
        return 1 if m else 0

    with hir_session():
        # Profile ONLY matching strings (monomorphic re.Match), then pass non-matching (None) -> 0 deopts!
        drive(fresh_match, [('abc',), ('hello',)])
        g = graph_of(fresh_match)
        assert 'IsNone' in g, g
        de_before = get_code_state(fresh_match)['deopts']
        for s in ('123', '---', 'abc', '', '999', 'ok'):
            assert fresh_match(s) == (1 if pat.match(s) else 0)
        assert get_code_state(fresh_match)['deopts'] == de_before


def test_cold_miss_instant_pic_upgrade_without_probe_round() -> None:
    class A:
        def __init__(self, x: int) -> None:
            self.x = x

    class B:
        def __init__(self, x: int) -> None:
            self.x = x

    class C:
        def __init__(self, x: int) -> None:
            self.x = x

    def read_x(o: object) -> int:
        return o.x  # type: ignore[attr-defined]

    with hir_session(threshold=4, direct_entries=True):
        drive(read_x, [(A(1),), (A(2),)])
        md1 = get_compiled_metadata(read_x)
        assert md1 is not None and md1['kind'] == 'hir'
        # One-off cold call must NOT mutate `md['profile']`.
        snap_before = md1['profile'].read('receivers', 4)
        assert read_x(B(9)) == 9
        assert md1['profile'].read('receivers', 4) == snap_before

        # Hammer with B -> instant zero-probe upgrade to 2-way PIC (`instant_reprofiles == 1`, `reprofiles == 0`).
        for i in range(80):
            assert read_x(B(i)) == i
        assert wait_jit_idle()
        md2 = get_compiled_metadata(read_x)
        assert md2 is not None and md2['kind'] == 'hir'
        assert not md2['despecialized'], md2
        assert md2.get('instant_reprofiles', 0) >= 1 and md2.get('reprofiles', 0) == 0, md2

        # Hammer with C -> instant zero-probe upgrade to 3-way PIC (`reprofiles == 0`, `despecialized == ()`).
        for i in range(80):
            assert read_x(C(i)) == i
        assert wait_jit_idle()
        md3 = get_compiled_metadata(read_x)
        assert md3 is not None and md3['kind'] == 'hir'
        assert not md3['despecialized'], md3
        assert md3.get('instant_reprofiles', 0) >= 2 and md3.get('reprofiles', 0) == 0, md3

        # Steady state over A, B, C: ZERO additional deopts!
        de0 = get_code_state(read_x)['deopts']
        for i in range(50):
            assert read_x(A(i)) == i
            assert read_x(B(i)) == i
            assert read_x(C(i)) == i
        assert get_code_state(read_x)['deopts'] == de0


def test_class_default_managed_dict_loadfield_zero_steady_deopts() -> None:
    class Node:
        prev: object = None

        def __init__(self, val: int) -> None:
            self.val = val

    def get_prev(n: Node) -> object:
        return n.prev

    def make_materialized(val: int, prev: object) -> Node:
        n = Node(val)
        n.__dict__ = {'val': val, 'prev': prev}
        return n

    def make_materialized_default(val: int) -> Node:
        n = Node(val)
        n.__dict__ = {'val': val}
        return n

    check(
        get_prev,
        [(Node(1),), (Node(2),)],
        [(make_materialized(3, 'p3'),), (make_materialized_default(4),)],
    )

    def fresh_get_prev(n: Node) -> object:
        return n.prev

    with hir_session(threshold=4, direct_entries=True):
        drive(fresh_get_prev, [(Node(1),), (Node(2),)])
        assert 'GuardUnshadowed' in graph_of(fresh_get_prev)

        # Hammer with materialized-`__dict__` instances that shadow class default `prev = None`:
        # promotes directly to `managed_dict_sites` (`reprofiles == 0`, `despecialized == ()`) with LoadField!
        for _ in range(2):
            for i in range(80):
                assert fresh_get_prev(make_materialized(i, i + 100)) == i + 100
                assert fresh_get_prev(make_materialized_default(i)) is None
                assert fresh_get_prev(Node(i)) is None
            assert wait_jit_idle()

        md = get_compiled_metadata(fresh_get_prev)
        assert md is not None and md['kind'] == 'hir'
        assert not md['despecialized'], md
        assert md.get('managed_dict_sites'), md
        assert md.get('reprofiles', 0) == 0, md
        g = graph_of(fresh_get_prev)
        assert 'LoadField keys@' in g and 'managed' in g, g

        de0 = get_code_state(fresh_get_prev)['deopts']
        for i in range(50):
            assert fresh_get_prev(make_materialized(i, i * 2)) == i * 2
            assert fresh_get_prev(make_materialized_default(i)) is None
            assert fresh_get_prev(Node(i)) is None
        assert get_code_state(fresh_get_prev)['deopts'] == de0
