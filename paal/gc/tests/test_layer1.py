"""Unit and multi-threaded stress tests for Layer 1 concurrent marker (`gc_concurrent_mark`)."""
import ast
import collections
import gc
import subprocess
import sys
import threading
import time
import types
import typing as ta

from .. import probe


##


class _Box:
    def __init__(self, x: ta.Any = None) -> None:
        self.x = x

    def get(self) -> ta.Any:
        return self.x


class _SlotBase:
    __slots__ = ('a',)

    def __init__(self, a: ta.Any) -> None:
        self.a = a


class _SlotChild(_SlotBase):
    __slots__ = ('b',)

    def __init__(self, a: ta.Any, b: ta.Any) -> None:
        super().__init__(a)
        self.b = b


class _SlotTuple(tuple[ta.Any, ...]):
    __slots__ = ('tag',)
    tag: ta.Any

    def __new__(cls, items: ta.Iterable[ta.Any], tag: ta.Any) -> ta.Self:
        self = super().__new__(cls, items)
        self.tag = tag
        return self


class _Pair(ta.NamedTuple):
    left: ta.Any
    right: ta.Any


class _MyDict(dict[ta.Any, ta.Any]):
    def __init__(self, extra: ta.Any) -> None:
        super().__init__()
        self.extra = extra


class _MyList(list[ta.Any]):
    def __init__(self, extra: ta.Any) -> None:
        super().__init__()
        self.extra = extra


class _MySet(set[ta.Any]):
    def __init__(self, extra: ta.Any) -> None:
        super().__init__()
        self.extra = extra


class _HashLeaf:
    __slots__ = ('k',)

    def __init__(self, k: int) -> None:
        self.k = k


class _CustomMeta(type):
    meta_box: ta.Any = None


def _make_chain(n: int) -> _Box:
    head = _Box(0)
    cur = head
    for i in range(1, n):
        nxt = _Box(i)
        cur.x = nxt
        cur = nxt
    return head


def _build_safe_matrix() -> tuple[ta.Any, ...]:
    captured = _make_chain(50)

    def fn(x: ta.Any = _make_chain(50), *, y: ta.Any = _make_chain(50)) -> ta.Any:
        return captured, x, y

    fn.extra_attr = _make_chain(50)  # type: ignore[attr-defined]
    fn.__annotations__ = {'r': _make_chain(50)}

    d_uni = {'a': _make_chain(50)}
    d_gen: dict[ta.Any, ta.Any] = {123: _make_chain(50), _HashLeaf(1): _make_chain(50)}
    b_mat = _Box(_make_chain(50))
    _ = b_mat.__dict__  # materialize managed dict

    sc = _SlotChild(_make_chain(50), _make_chain(50))
    st = _SlotTuple((_make_chain(50),), _make_chain(50))
    nt = _Pair(_make_chain(50), _make_chain(50))

    md = _MyDict(_make_chain(50))
    md['k'] = _make_chain(50)
    ml = _MyList(_make_chain(50))
    ml.append(_make_chain(50))
    ms = _MySet(_make_chain(50))
    ms.add(_HashLeaf(2))

    fd = frozendict({'f': _make_chain(50)})
    fs = frozenset((_HashLeaf(3),))
    bm = _make_chain(50).get
    sl = slice(_make_chain(50), None, None)
    mod = types.ModuleType('test_layer1_mod')
    mod.payload = _make_chain(50)  # type: ignore[attr-defined]
    mp = types.MappingProxyType({'p': _make_chain(50)})

    class _DynCls(metaclass=_CustomMeta):
        cls_leaf = _make_chain(50)

    _DynCls.meta_box = _make_chain(50)

    # C-extension types with standard locked `__dict__` / dict subclass (`ast.AST`, `SimpleNamespace`, `OrderedDict`,
    # `defaultdict`).
    ast_mod = ast.parse('def f(a, b):\n    return [a + b for i in range(10)]\n')
    ast_mod.custom_chain = _make_chain(50)  # type: ignore[attr-defined]
    ns = types.SimpleNamespace(payload=_make_chain(50))
    od = collections.OrderedDict([('k', _make_chain(50))])
    dd: collections.defaultdict[str, ta.Any] = collections.defaultdict(list)
    dd['k'] = _make_chain(50)

    return (
        fn,
        d_uni,
        d_gen,
        b_mat,
        sc,
        st,
        nt,
        md,
        ml,
        ms,
        fd,
        fs,
        bm,
        sl,
        mod,
        mp,
        _DynCls,
        ast_mod,
        ns,
        od,
        dd,
        [_make_chain(50)],
        {_HashLeaf(4)},
    )


def test_layer1_traverses_all_safe_types() -> None:
    gc.collect()
    gc.disable()
    try:
        # Part A: Pure builtin container graph (no globals/types reaching pytest) -> zero foreign skips!
        mod_pure = types.ModuleType('test_layer1_pure_mod')
        mod_pure.payload = {'k': [1, (2, 3), {4, 5}]}  # type: ignore[attr-defined]
        pure_root = (
            {'u': [10, 20]},
            {123: (30, 40)},
            frozendict({'f': [50]}),
            frozenset((1, 2, 3)),
            slice((1,), (2,), (3,)),
            types.MappingProxyType({'p': [60]}),
            mod_pure,
        )
        res_pure = probe.concurrent_mark(root=pure_root, verify_stw=False)
        assert res_pure.stats['skipped_set'] >= 1
        assert res_pure.stats['skipped_foreign'] == 0
        assert res_pure.stats['skipped_frame_gen'] == 0
        assert res_pure.stats['visited'] == res_pure.bitmap['bits_set']
        assert res_pure.stats['lockfree_nodes'] > 0
        assert res_pure.stats['locks_taken'] > 0

        # Part B: Full safe-type matrix - attach a 50-node chain to EVERY safe field across all 18 safe types,
        # and prove every single chain is marked (residue does not grow by 50 for any missed field!).
        base_res = probe.concurrent_mark(verify_stw=True)
        assert base_res.sweep is not None
        base_residue = base_res.sweep['residue']

        root = _build_safe_matrix()
        res = probe.concurrent_mark(verify_stw=True)
        assert res.sweep is not None
        assert res.stats['visited'] == res.bitmap['bits_set']
        assert res.stats['lockfree_nodes'] > 0
        assert res.stats['locks_taken'] > 0
        assert res.stats['type_locks_taken'] > 0
        assert res.bitmap['chunks'] >= 1
        # If any single one of the 25 chains (1,250 _Box nodes) were missed, residue would grow by >= 50.
        assert res.sweep['residue'] <= base_residue + 20
        assert len(root) == 23
    finally:
        gc.enable()


def test_layer1_obeys_stack_only_private_container_rule() -> None:
    gc.collect()
    gc.disable()
    try:
        # Stack-only list holding 600 fresh nodes: STW #1 must skip descending into it.
        chain = _Box(0)
        cur = chain
        for i in range(1, 600):
            nxt = _Box(i)
            cur.x = nxt
            cur = nxt
        stack_only_list = [chain]
        del chain, cur

        res_list = probe.concurrent_mark(verify_stw=True)
        assert res_list.stats['stack_priv_roots_skipped'] >= 1
        assert res_list.sweep is not None
        assert res_list.sweep['residue'] >= 600
        assert len(stack_only_list) == 1
        del stack_only_list

        # Now place a list inside a heap object (a _Box on the stack): heap-edge rule allows traversing it!
        head = _Box(0)
        cur2 = head
        for i in range(1, 600):
            nxt2 = _Box(i)
            cur2.x = nxt2
            cur2 = nxt2
        holder = _Box([head])
        del head, cur2

        res_heap = probe.concurrent_mark(verify_stw=True)
        assert res_heap.sweep is not None
        # Virtually all of those 600 nodes must now be marked (residue drops back to baseline startup residue).
        assert res_heap.sweep['residue'] < res_list.sweep['residue'] - 500
        assert holder.x is not None
        del holder
    finally:
        gc.enable()


def test_layer1_leaves_zero_residual_refcount_state() -> None:
    gc.collect()
    gc.disable()
    try:
        flat = [_Box(i) for i in range(5_000)]
        rs0 = probe.inspect_refstate(flat)
        assert rs0.owned_by_me == 5_000
        assert rs0.shared_zero == 5_000
        assert rs0.uniquely_referenced == 5_000

        box: list[probe.ConcurrentMarkResult] = []

        def _mark_worker() -> None:
            box.append(probe.concurrent_mark(root=flat, verify_stw=False))

        t = threading.Thread(target=_mark_worker)
        t.start()
        t.join()

        res = box[0]
        assert res.stats['visited'] >= 5_001

        rs1 = probe.inspect_refstate(flat)
        assert rs1.owned_by_me == 5_000
        assert rs1.shared_zero == 5_000
        assert rs1.shared_maybe_weakref == 0
        assert rs1.uniquely_referenced == 5_000
    finally:
        gc.enable()


def test_layer1_yields_promptly_to_concurrent_stw() -> None:
    gc.collect()
    gc.disable()
    try:
        # Build a large graph so concurrent marking runs long enough for a concurrent STW to interrupt it.
        nodes = [_Box(i) for i in range(120_000)]
        for i in range(1, len(nodes)):
            nodes[i].x = [nodes[i - 1]]
        root = nodes[-1]

        mark_started = threading.Event()
        mark_done = threading.Event()
        mark_res: list[probe.ConcurrentMarkResult] = []

        def _marker() -> None:
            mark_started.set()
            for _ in range(3):
                mark_res.append(probe.concurrent_mark(root=root, batch_qsbr=64, verify_stw=False))
            mark_done.set()

        t = threading.Thread(target=_marker)
        t.start()
        mark_started.wait()

        stw_max_ms = 0.0
        stw_calls = 0
        while not mark_done.is_set() and stw_calls < 40:
            r = probe.measure_stw(1)
            stw_max_ms = max(stw_max_ms, r.stop_max_us / 1000.0)
            stw_calls += 1
            time.sleep(0.001)
        t.join()

        assert len(mark_res) == 3
        assert all(r.stats['visited'] >= 120_000 for r in mark_res)
        # STW must not block waiting for the entire mark pass (which takes tens of ms).
        assert stw_max_ms < 25.0
    finally:
        gc.enable()


def _run_layer1_multithreaded_mutation_stress() -> None:
    """7 mutator/STW threads churning live containers while 1 collector thread marks concurrently (8 threads total)."""

    gc.collect()
    gc.disable()
    try:
        stop_ev = threading.Event()
        ready = threading.Barrier(8)
        errors: list[BaseException] = []

        shared_dicts: list[dict[ta.Any, ta.Any]] = [{} for _ in range(4)]
        shared_lists: list[list[ta.Any]] = [[] for _ in range(4)]
        shared_sets: list[set[ta.Any]] = [set() for _ in range(4)]
        shared_boxes: list[_Box] = [_Box(i) for i in range(64)]

        def _target_fn(a: int = 1, *, b: int = 2) -> int:
            return a + b

        def _mutator_containers(idx: int) -> None:
            d = shared_dicts[idx]
            lst = shared_lists[idx]
            st = shared_sets[idx]
            ready.wait()
            k = 0
            try:
                while not stop_ev.is_set():
                    # Churn dict (resizes + deletions), list (append/pop/comprehensions), set (add/discard/comps),
                    # and user instances with inline values + materialized dicts + slots.
                    for j in range(32):
                        b = _Box(k + j)
                        d[j] = b
                        d[f'k{j}'] = _SlotChild(b, (j, k))
                        lst.append(b)
                        st.add(_HashLeaf(k + j))
                    # Exercise unlocked private comprehension writers (`LIST_APPEND`, `SET_ADD`) on thread stacks!
                    priv_list = [_Box(i) for i in range(32)]
                    priv_set = {_HashLeaf(i) for i in range(32)}
                    shared_boxes[(k + idx) & 63].x = priv_list
                    if len(lst) > 128:
                        del lst[:96]
                    if len(st) > 128:
                        st.clear()
                    if (k & 3) == 0:
                        d.clear()
                    k += 1
                    _ = len(priv_set)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        def _mutator_meta_and_funcs() -> None:
            ready.wait()
            k = 0
            try:
                while not stop_ev.is_set():
                    _target_fn.__doc__ = f'doc-{k}'
                    _target_fn.__annotations__ = {'x': _Box(k)}
                    if (k & 7) == 0:
                        _target_fn.__defaults__ = (k,)  # exercises STW in func_set_defaults!
                    # Dynamically create & drop heap types (exercises interp->types.mutex / tp_subclasses!).
                    cls = type(f'_Dyn{k & 15}', (_SlotBase,), {'val': _Box(k)})
                    inst = cls(_Box(k + 1))
                    shared_boxes[k & 63].x = inst
                    k += 1
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        def _mutator_cycles() -> None:
            ready.wait()
            k = 0
            try:
                while not stop_ev.is_set():
                    a = _Box()
                    b = _Box(a)
                    a.x = b
                    shared_boxes[(k + 17) & 63].x = (a, b)
                    k += 1
                    if (k & 63) == 0:
                        time.sleep(0.0002)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        workers = [
            *(threading.Thread(target=_mutator_containers, args=(i,), daemon=True) for i in range(4)),
            threading.Thread(target=_mutator_meta_and_funcs, daemon=True),
            threading.Thread(target=_mutator_cycles, daemon=True),
            threading.Thread(target=_mutator_cycles, daemon=True),
        ]
        for w in workers:
            w.start()
        ready.wait()

        # Run 8 full concurrent mark + STW #2 sweep passes while all 7 mutator threads hammer the heap!
        mark_results: list[probe.ConcurrentMarkResult] = []
        for _ in range(8):
            mark_results.append(probe.concurrent_mark(batch_qsbr=64, verify_stw=True))

        stop_ev.set()
        for w in workers:
            w.join()

        assert not errors, errors
        assert len(mark_results) == 8
        for r in mark_results:
            assert r.stats['visited'] > 10_000
            assert r.sweep is not None
            assert r.sweep['marked'] > 10_000
    finally:
        gc.enable()
        gc.collect()


def test_layer1_multithreaded_mutation_stress() -> None:
    """Run the 8-thread mutation stress test in a fresh subprocess to avoid bloating the pytest worker."""

    proc = subprocess.run(
        [
            sys.executable,
            '-c',
            f'import importlib; importlib.import_module({__name__!r})._run_layer1_multithreaded_mutation_stress()',
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
