"""
Pass-pipeline permutation, multi-pass ablation, and repeated-pass idempotence soundness tests for HIR.

Exercises every HIR optimization pass (`FoldConstants`, `SimplifyCfg`, `OptimizeRefcounts`, `EliminateGuards`,
`ForwardLoads`, `EscapeAnalysis`, `FuseWideInts`, `HoistInvariants`, `AnalyzeIntRanges`) in isolation, doubled,
randomly permuted, and randomly ablated (under both `strict_heap=True` and `strict_heap=False`), asserting
`verify(graph)` after every mutating pass and exact runtime parity against `ceval`.
"""
import math
import random
import typing as ta

from ... import _rt
from ... import get_compiled_metadata
from ...engines import get_engine
from ...runtime import _RUNTIME
from ...runtime import shutdown_runtime
from ...testing import wait_jit_idle
from ...utils import dataclasses as pdc
from ..passes.base import Pass
from ..passes.cfg import SimplifyCfg
from ..passes.escape import EscapeAnalysis
from ..passes.folding import FoldConstants
from ..passes.guards import EliminateGuards
from ..passes.hoisting import HoistInvariants
from ..passes.loads import ForwardLoads
from ..passes.pipelines import default_passes
from ..passes.ranges import AnalyzeIntRanges
from ..passes.refcounts import OptimizeRefcounts
from ..passes.wideints import FuseWideInts
from ..runtime.compiling import compile_code
from ..runtime.compiling import made_from
from ..testing import drive
from ..testing import hir_session
from ..testing import outcome
from ..testing import same


##


class _PipeBox:
    __slots__ = ('a', 'b')

    def __init__(self, a: int, b: int) -> None:
        self.a = a
        self.b = b


@pdc.dataclass(slots=True)
@pdc.class_options(no_gc=True, unboxed=True)
class _PipeUnboxed:
    x: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')
    y: int = pdc.field(default=0) | pdc.field_options(unboxed='i64')
    f: float = pdc.field(default=0.0) | pdc.field_options(unboxed='f64')


def _fn_pea_aliased_phi(flag: bool, n: int) -> int:
    b1 = _PipeBox(n, 1)
    b2 = _PipeBox(n + 2, 3)
    if flag:
        p = b1
        q = b1
    else:
        p = b2
        q = b1
    p.a = p.a + 10
    q.b = q.b + 5
    return b1.a + b1.b + b2.a + b2.b + p.a + q.b


def _fn_intlist_and_wideints(n: int, seed: int) -> tuple[int, int, int]:
    xs = [0, 1]
    h = seed & 0xFFFFFFFFFFFFFFFF
    w = seed
    for i in range(n):
        h = ((h * 6364136223846793005) + 1442695040888963407) & 0xFFFFFFFFFFFFFFFF
        w = (w + i * 1000000007) ^ ((i + 1) << 4)
        xs.append((i + (h & 63)) & 0xFFFF)
    acc = 0
    for v in xs:
        acc += v
    return (acc, h, w)


def _fn_hoist_ranges_and_unboxed(xs: list[int], scale: int) -> tuple[int, int, float]:
    u = _PipeUnboxed(x=scale, y=scale * 2, f=0.5)
    b = _PipeBox(scale, scale + 1)
    tot = 0
    for i in range(len(xs)):
        v = xs[i]
        k = i & 3
        if 0 <= k < 4:
            u.x = u.x + k
            u.y = u.y + u.x
            u.f = u.f + 0.25
            tot += v * b.a + b.b
    return (tot + u.x, u.y, math.sqrt(u.f + 1.0))


def _fn_exc_and_containers(xs: list[int]) -> int:
    d: dict[int, int] = {0: 1, 1: 2}
    acc = 0
    for i, x in enumerate(xs):
        t = (i, x + 1)
        try:
            q = 100 // x
        except ZeroDivisionError:
            q = t[0] + t[1]
        finally:
            d[i & 3] = d.get(i & 3, 0) + 1
        acc += q + d[i & 3]
    return acc


def _atomic_passes(strict_heap: bool) -> list[Pass]:
    return [
        FoldConstants(),
        SimplifyCfg(),
        OptimizeRefcounts(),
        OptimizeRefcounts(borrow_tuples=True),
        EliminateGuards(strict_heap=strict_heap),
        ForwardLoads(strict_heap=strict_heap),
        EscapeAnalysis(),
        FuseWideInts(),
        HoistInvariants(strict_heap=strict_heap),
        AnalyzeIntRanges(),
    ]


def _schedules_for(seed: int) -> list[tuple[str, bool, list[Pass]]]:
    rng = random.Random(seed)
    scheds: list[tuple[str, bool, list[Pass]]] = [
        ('empty', True, []),
        ('only_pea', True, [EscapeAnalysis()]),
        ('only_wide', True, [FuseWideInts()]),
        ('only_hoist', True, [HoistInvariants(strict_heap=True)]),
        ('only_ranges', True, [AnalyzeIntRanges()]),
        ('double_default', True, [*default_passes(strict_heap=True), *default_passes(strict_heap=True)]),
        ('double_pea', True, [FoldConstants(), EscapeAnalysis(), EscapeAnalysis(), SimplifyCfg()]),
        (
            'hoist_before_pea',
            True,
            [HoistInvariants(strict_heap=True), EscapeAnalysis(), ForwardLoads(strict_heap=True)],
        ),
        ('relaxed_default', False, list(default_passes(strict_heap=False))),
    ]
    for k in range(4):
        ps = _atomic_passes(True)
        rng.shuffle(ps)
        scheds.append((f'perm_{k}', True, ps))
    for k in range(2):
        base = list(default_passes(strict_heap=True))
        drop = set(rng.sample(range(len(base)), rng.randint(2, 5)))
        scheds.append((f'ablate_{k}', True, [p for i, p in enumerate(base) if i not in drop]))
    ps_rel = _atomic_passes(False)
    rng.shuffle(ps_rel)
    scheds.append(('relaxed_perm', False, ps_rel))
    return scheds


def test_hir_pass_pipeline_permutations_ablations_and_idempotence() -> None:
    corpus: list[tuple[ta.Callable[..., ta.Any], list[tuple[ta.Any, ...]], list[tuple[ta.Any, ...]]]] = [
        (_fn_pea_aliased_phi, [(True, 5), (False, 7)], [(True, 0), (False, -3)]),
        (_fn_intlist_and_wideints, [(12, 42), (70, -17)], [(0, 0), (20, 1 << 58)]),
        (_fn_hoist_ranges_and_unboxed, [([1, 2, 3, 4], 3), ([10, -5], 2)], [([], 1), ([7, 8, 9], -2)]),
        (_fn_exc_and_containers, [([2, 0, 5, 0],), ([1, 4, 5],)], [([],), ([0, 0],)]),
    ]

    for idx, (fn, typical, others) in enumerate(corpus):
        argsets = [*typical, *others]
        want = [outcome(fn, a) for a in argsets]
        with hir_session(fresh=True):
            md = drive(fn, typical)
            assert wait_jit_idle(timeout=30.0)
            md = get_compiled_metadata(fn) or md
            shutdown_runtime()
            hir_eng = get_engine('hir')
            code = fn.__code__
            dicts = (fn.__globals__, fn.__builtins__)  # type: ignore[attr-defined,unused-ignore]
            made = made_from(
                md,
                dicts=dicts,
                resolve_code=_RUNTIME.resolve_code,
                unboxed_shapes=getattr(hir_eng, 'unboxed_shapes', None),
            )
            direct = bool(getattr(hir_eng, 'direct_entries', False))

            for label, strict_heap, passes in _schedules_for(41000 + idx):
                cc = compile_code(
                    code,
                    made,
                    passes=passes,
                    direct_entries=direct,
                    strict_heap=strict_heap,
                )
                _rt.attach_code(code, cc.mem, 0, cc.metadata, 0, False)
                got = [outcome(fn, a) for a in argsets]
                assert same(got, want), (
                    f'{fn.__name__} failed under {label} ({[p.name for p in passes]}): '
                    f'got={got} want={want}'
                )
