"""
Combined multi-subsystem torture tests exercising feature intersections not covered by single-feature suites:

- Multi-threaded HIR execution (hooked `direct_entries=True` and `hookless=True`) interleaved with tight
  `CodeReclaimConfig` eviction/reclamation AND concurrent `paal.gc.collect(abandoned='fallback'|'active_only')`.
- `Arena` + `no_gc=True` / `arena=True` / `soa=True` / `inline=True` dataclasses interleaved with code reclamation
  and `paal.gc.collect()`.
- `DebugConfig(sync=True, raise_on_error=True)` combined with PEA virtual containers, `TupleSplice`,
  `DictLookupTuple2`, exception landings, generators, and `paal.gc.collect()`.
- Hookless dynamic class/closure churn (`noted_types` + `pending_swaps` + `DepSet` watchers) combined with code
  reclamation and `paal.gc.collect()`.
"""
import gc
import threading
import time
import typing as ta
import weakref

import pytest

from .. import _rt
from .. import api
from ..arena import Arena
from ..arena import arena_clear_list
from ..arena import arena_reclaim
from ..config import CodeReclaimConfig
from ..config import DebugConfig
from ..gc import collect as paal_gc_collect
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle
from ..utils import dataclasses as dc


##


_TSAN = bool(_rt.get_build_info()['tsan'])
_ASAN = bool(_rt.get_build_info()['asan'])


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class _Leaf:
    x: int = 0
    y: int = 0


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, arena=True, unboxed='auto', soa=True)
class _ArenaRow:
    tag: int = 0
    weight: float = 0.0
    leaf: _Leaf = dc.field(default_factory=_Leaf) | dc.field_options(inline=True)
    note: object = None


class _CycleNode:
    def __init__(self, tag: int) -> None:
        super().__init__()

        self.tag = tag
        self.other: ta.Any = None


class _PolyA:
    __slots__ = ('v',)

    def __init__(self, v: int) -> None:
        super().__init__()

        self.v = v


class _PolyB:
    def __init__(self, v: int) -> None:
        super().__init__()

        self.v = v


def _require_native() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')


def _make_workload_family(count: int) -> list[ta.Callable[[int, ta.Any, ta.Any], tuple[int, int]]]:
    fns: list[ta.Callable[[int, ta.Any, ta.Any], tuple[int, int]]] = []
    for idx in range(count):
        src = (
            f'def work_{idx}(n, box, tbl):\n'
            f'    k = {idx + 1}\n'
            '    acc = 0\n'
            '    vl = [n, k]\n'
            '    vd = {"a": n + k}\n'
            '    for i in range(n):\n'
            '        try:\n'
            '            bv = box.v\n'
            '        except AttributeError:\n'
            '            bv = -3\n'
            '        t = (i, k)\n'
            '        hit = tbl.get(t, k)\n'
            '        sp = (*t, bv, *vl[:1])\n'
            '        acc = (acc + bv + hit + sp[2] + vd["a"]) & 0xFFFFFF\n'
            '        vd["a"] = (vd["a"] + i) & 0xFFFF\n'
            '        vl.append(i)\n'
            '    return (acc, len(vl))\n'
        )
        ns: dict[str, ta.Any] = {}
        exec(compile(src, f'<combined-work-{idx}>', 'exec'), ns)  # noqa: S102
        fns.append(ns[f'work_{idx}'])
    return fns


def _expected_work(idx: int, n: int, box: ta.Any, tbl: dict[tuple[int, int], int]) -> tuple[int, int]:
    k = idx + 1
    acc = 0
    vl = [n, k]
    vda = n + k
    for i in range(n):
        bv = getattr(box, 'v', -3)
        hit = tbl.get((i, k), k)
        acc = (acc + bv + hit + bv + vda) & 0xFFFFFF
        vda = (vda + i) & 0xFFFF
        vl.append(i)
    return (acc, len(vl))


@pytest.mark.parametrize('hookless', [False, True])
def test_mt_jit_reclaim_and_paal_gc_concurrent(hookless: bool) -> None:
    _require_native()
    n_fns = 6 if (_TSAN or _ASAN) else 10
    n_threads = 3 if _TSAN else 4
    n_iters = 16 if _TSAN else 40
    fns = _make_workload_family(n_fns)
    tbl = {(i, j): i * 7 + j for i in range(6) for j in range(1, n_fns + 1)}
    boxes: tuple[ta.Any, ...] = (_PolyA(5), _PolyB(11), object())
    expected = {
        (idx, bi): _expected_work(idx, 5, box, tbl)
        for idx in range(n_fns)
        for bi, box in enumerate(boxes)
    }

    reclaim_cfg = CodeReclaimConfig(
        enabled=True,
        max_code_bytes=256 * 1024,
        high_watermark_bytes=192 * 1024,
        low_watermark_bytes=128 * 1024,
        evict_idle_s=0.05,
    )
    errors: list[BaseException] = []
    stop = threading.Event()

    def worker(tid: int) -> None:
        try:
            for step in range(n_iters):
                idx = (tid + step) % n_fns
                bi = (tid + (step // 3)) % len(boxes)
                got = fns[idx](5, boxes[bi], tbl)
                want = expected[(idx, bi)]
                if got != want:
                    raise AssertionError(f'hookless={hookless} idx={idx} bi={bi}: got {got!r} != {want!r}')
                if (step & 3) == 0:
                    # Allocate a short-lived cycle on every worker so paal.gc sees live mutator garbage.
                    a = _CycleNode(tid * 100 + step)
                    b = _CycleNode(step)
                    a.other = b
                    b.other = a
                    del a, b
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    def janitor() -> None:
        try:
            turn = 0
            while not stop.is_set():
                paal_gc_collect(abandoned='active_only' if (turn & 1) else 'fallback')
                _rt.sweep_code_cache(force=True)
                api.reclaim_code_memory(force_poll=True)
                if hookless:
                    _rt.swap_vectorcalls()
                turn += 1
                time.sleep(0.01)
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    with jit_session(threshold=2, engine='hir', hookless=hookless, reclaim=reclaim_cfg):
        jt = threading.Thread(target=janitor)
        jt.start()
        threads = [threading.Thread(target=worker, args=(t,)) for t in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        stop.set()
        jt.join()
        wait_jit_idle()
        res = paal_gc_collect(abandoned='fallback')
        assert res.collected >= 0
        api.reclaim_code_memory(force_poll=True)

    assert not errors, errors[:3]


def test_arena_soa_reclaim_and_paal_gc_interleaved() -> None:
    _require_native()
    ns: dict[str, ta.Any] = {
        '_ArenaRow': _ArenaRow,
        '_Leaf': _Leaf,
        '_CycleNode': _CycleNode,
        'Arena': Arena,
        'Soa': dc.Soa,
        'arena_clear_list': arena_clear_list,
    }
    src = (
        'def build_and_sum(n, bias):\n'
        '    soa = Soa(_ArenaRow)\n'
        '    with Arena():\n'
        '        rows = []\n'
        '        for i in range(n):\n'
        '            leaf = _Leaf(i + bias, i * 2)\n'
        '            row = _ArenaRow(i, float(i) * 0.5, leaf, None)\n'
        '            rows.append(row)\n'
        '            soa.append(row)\n'
        '        total_i = 0\n'
        '        total_f = 0.0\n'
        '        for r in rows:\n'
        '            total_i += r.tag + r.leaf.x + r.leaf.y\n'
        '            total_f += r.weight\n'
        '        # Also create an escaped cyclic object referencing a leaf, then drop it.\n'
        '        c1 = _CycleNode(rows[0].leaf.x)\n'
        '        c2 = _CycleNode(rows[-1].tag)\n'
        '        c1.other = c2\n'
        '        c2.other = c1\n'
        '        arena_clear_list(rows)\n'
        '    return (total_i, round(total_f, 3), len(soa))\n'
    )
    exec(compile(src, '<combined-arena-soa>', 'exec'), ns)  # noqa: S102
    fn = ns['build_and_sum']
    want = fn(12, 3)

    reclaim_cfg = CodeReclaimConfig(
        enabled=True,
        max_code_bytes=256 * 1024,
        high_watermark_bytes=192 * 1024,
        low_watermark_bytes=128 * 1024,
        evict_idle_s=0.05,
    )
    errors: list[BaseException] = []
    n_threads = 2 if _TSAN else 4
    n_iters = 10 if _TSAN else 25

    def runner(tid: int) -> None:
        try:
            for step in range(n_iters):
                got = fn(12, 3)
                if got != want:
                    raise AssertionError(f'tid={tid} step={step}: {got!r} != {want!r}')
                if (step & 3) == 0:
                    arena_reclaim()
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    with jit_session(threshold=2, engine='hir', reclaim=reclaim_cfg):
        md = drive_to_optimized(fn, 12, 3)
        assert md.get('kind') in ('hir', 'hir_first')
        threads = [threading.Thread(target=runner, args=(i,)) for i in range(n_threads)]
        for t in threads:
            t.start()
        for k in range(6):
            paal_gc_collect(abandoned='active_only' if (k & 1) else 'fallback')
            _rt.sweep_code_cache(force=True)
            api.reclaim_code_memory(force_poll=True)
            time.sleep(0.01)
        for t in threads:
            t.join()
        arena_reclaim()
        paal_gc_collect(abandoned='fallback', force_fallback=True)
        api.reclaim_code_memory(force_poll=True)

    assert not errors, errors[:3]


def test_sync_mode_pea_exceptions_generators_and_paal_gc() -> None:
    _require_native()
    ns: dict[str, ta.Any] = {'_CycleNode': _CycleNode}
    src = (
        'def gen_pairs(n):\n'
        '    for i in range(n):\n'
        '        yield (i, i + 1)\n'
        '\n'
        'def sync_combo(n, d, obj, escape_flag):\n'
        '    vl = [n, n + 1]\n'
        '    vd = {"k": n}\n'
        '    acc = 0\n'
        '    for a, b in gen_pairs(n):\n'
        '        try:\n'
        '            ov = obj.v\n'
        '        except AttributeError:\n'
        '            ov = -1\n'
        '        dv = d.get((a, b), _CycleNode(a))\n'
        '        sp = (*(a, b), ov, *vl[:1])\n'
        '        acc += (dv if isinstance(dv, int) else dv.tag) + sp[2] + vd["k"]\n'
        '        vl.append(a)\n'
        '    if escape_flag:\n'
        '        return (acc, tuple(vl), vd["k"])\n'
        '    return (acc, len(vl), vd["k"])\n'
    )
    exec(compile(src, '<combined-sync>', 'exec'), ns)  # noqa: S102
    fn = ns['sync_combo']
    d = {(0, 1): 10, (2, 3): 20}
    want_a = fn(5, d, _PolyA(7), False)
    want_b = fn(5, d, object(), True)

    with jit_session(
        threshold=2,
        engine='hir',
        hookless=False,
        debug=DebugConfig(sync=True, raise_on_error=True),
    ):
        for step in range(12):
            assert fn(5, d, _PolyA(7), False) == want_a
            assert fn(5, d, object(), True) == want_b
            if (step & 3) == 3:
                paal_gc_collect(abandoned='active_only' if (step & 4) else 'fallback')


def test_dynamic_churn_reclaim_and_paal_gc_hookless() -> None:
    _require_native()
    reclaim_cfg = CodeReclaimConfig(
        enabled=True,
        max_code_bytes=256 * 1024,
        high_watermark_bytes=192 * 1024,
        low_watermark_bytes=128 * 1024,
        evict_idle_s=0.05,
    )
    wrs: list[weakref.ReferenceType[ta.Any]] = []
    n_rounds = 6 if _TSAN else 12

    with jit_session(threshold=2, engine='hir', hookless=True, reclaim=reclaim_cfg):
        for r in range(n_rounds):
            ns: dict[str, ta.Any] = {}
            src = (
                f'G = {r + 1}\n'
                'class Dyn:\n'
                '    def __init__(self, v):\n'
                '        self.v = v\n'
                '        self.loop = self\n'
                'def calc(x):\n'
                '    o = Dyn(x + G)\n'
                '    return o.v * 3 + G\n'
            )
            exec(compile(src, f'<dyn-churn-{r}>', 'exec'), ns)  # noqa: S102
            calc = ns['calc']
            dyn_cls = ns['Dyn']
            wrs.append(weakref.ref(dyn_cls))
            for i in range(6):
                assert calc(i) == (i + r + 1) * 3 + (r + 1)
            # Invalidate global watcher mid-flight and re-check.
            ns['G'] = r + 100
            assert calc(2) == (2 + r + 100) * 3 + (r + 100)
            del calc, dyn_cls, ns
            _rt.swap_vectorcalls()
            _rt.settle_noted_types()
            _rt.sweep_code_cache(force=True)
            api.reclaim_code_memory(force_poll=True)
            paal_gc_collect(abandoned='active_only' if (r & 1) else 'fallback')

        wait_jit_idle()
        _rt.swap_vectorcalls()
        _rt.settle_noted_types()
        api.reclaim_code_memory(force_poll=True)
        paal_gc_collect(abandoned='fallback', force_fallback=True)
        gc.collect()

    # After shutdown + settle + reclaim + GC, all transient dynamic classes must be collectable.
    api.reclaim_code_memory(force_poll=True)
    gc.collect()
    alive = sum(1 for wr in wrs if wr() is not None)
    assert alive == 0, f'{alive}/{len(wrs)} transient dynamic classes leaked!'
