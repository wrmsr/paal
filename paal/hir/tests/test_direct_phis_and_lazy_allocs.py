"""Tests for lazy entry-prologue allocations (docs/137 §9.1) and direct MIR `Phi` lowering (docs/137 §9.2)."""
import typing as ta

import pytest

from ... import _rt
from ...cpy.pipeline import legalize
from ...mir import backend as mir_backend
from ...mir.nodes import Alloc
from ...mir.nodes import Phi as MirPhi
from ...mir.peephole import inst_uses
from ...qbe import util as qbe_util
from ..lowering.inputs import LowerOptions
from ..lowering.inputs import LowerTarget
from ..lowering.mirlowering import Lowerer
from ..profiling.reading import RecordedProfile
from ..profiling.store import ProfileStore
from ..runtime.compiling import Inputs
from ..runtime.compiling import build_graph
from ..runtime.compiling import compile_code
from ..runtime.tiers import OPTIMIZING
from ..testing import check
from ..testing import drive
from ..testing import hir_session
from ..vault.reloc import compile_relocatable


##


def _lower_with_opts(fn: ta.Any, *, direct_phis: bool) -> ta.Any:
    from ...symbols import SymbolTable  # noqa: PLC0415

    code = fn.__code__
    prof = RecordedProfile(ProfileStore())
    graph = build_graph(code, Inputs(tier=OPTIMIZING, profile=prof), strict_heap=True)
    helpers = SymbolTable(_rt.get_helper_addrs())
    lo = Lowerer(
        LowerTarget(graph=graph, code=code, helpers=helpers, name=f'test_{code.co_name}'),
        options=LowerOptions(direct_phis=direct_phis),
    )
    return lo.lower(), helpers


def _entry_alloc_names(mir_fn: ta.Any) -> list[str]:
    return [inst.dst.name for inst in mir_fn.blocks[0].insts if isinstance(inst, Alloc)]


def _used_temp_names(mir_fn: ta.Any) -> set[str]:
    used: set[str] = set()
    for blk in mir_fn.blocks:
        for inst in blk.insts:
            for t in inst_uses(inst):
                used.add(t.name)
        term = blk.term
        if term is not None:
            for attr in ('cond', 'value'):
                v = getattr(term, attr, None)
                if v is not None and hasattr(v, 'name'):
                    used.add(v.name)
            vals = getattr(term, 'vals', None)
            if vals:
                for v in vals:
                    if hasattr(v, 'name'):
                        used.add(v.name)
    return used


def test_lazy_entry_allocs_emit_no_unused_slots() -> None:
    def branchy_no_scratch(x: int, d: dict[str, int]) -> int:
        # Triggers `MEETS` / `SCRATCH` conservative upper bounds on ops whose chosen lowering path needs neither.
        acc = 0
        for i in range(x):
            if i & 1:
                acc += d['a']
            else:
                acc += i
        return acc

    mir_fn, _ = _lower_with_opts(branchy_no_scratch, direct_phis=True)
    entry_allocs = _entry_alloc_names(mir_fn)
    used = _used_temp_names(mir_fn)
    unused = [name for name in entry_allocs if name not in used]
    assert unused == [], f'unexpected unused entry allocs: {unused}'


@pytest.mark.parametrize('arch', ['amd64', 'arm64'])
def test_direct_phis_differential_ssacheck_and_via_text_parity(arch: str) -> None:
    def swap_and_join(n: int, flag: bool, s1: str, s2: str):
        p, q = 1, 2
        u, v = 1.5, 2.5
        t1, t2 = s1, s2
        ok = flag and True
        i = 0
        while i < n:
            # Simultaneous loop-backedge swaps across int, float, ref, and bool phis, with guards/branches in pred.
            p, q = q + 1, p + i
            u, v = v + 0.5, u - 0.25
            t1, t2 = t2, t1
            ok = not ok
            i += 1
            if i == 999:
                # Cold deopt path observing loop-carried phis.
                return (p, q, u, v, t1, t2, ok, len(t1))
        return (p, q, u, v, t1, t2, ok)

    mir_direct, helpers = _lower_with_opts(swap_and_join, direct_phis=True)
    mir_homes, _ = _lower_with_opts(swap_and_join, direct_phis=False)

    n_direct_phis = sum(1 for blk in mir_direct.blocks for inst in blk.insts if isinstance(inst, MirPhi))
    n_home_phis = sum(1 for blk in mir_homes.blocks for inst in blk.insts if isinstance(inst, MirPhi))
    assert n_direct_phis >= 8 and n_direct_phis > n_home_phis
    assert len(_entry_alloc_names(mir_direct)) < len(_entry_alloc_names(mir_homes))

    leg_direct = legalize(mir_direct, helpers)
    # Run full QBE `ssacheck` (`trusted_ir=False`) + `verify_analyses=True` + `via_text=True` byte identity!
    orig_ctx = mir_backend._context

    def _checked_ctx(*a: ta.Any, **kw: ta.Any) -> qbe_util.Context:
        c = orig_ctx(*a, **kw)
        c.options['trusted_ir'] = False
        c.options['verify_analyses'] = True
        return c

    mir_backend._context = _checked_ctx
    try:
        sm_d: dict = {}
        sm_t: dict = {}
        c_d = mir_backend.assemble(leg_direct, arch, via_text=False, stackmaps_out=sm_d)
        c_t = mir_backend.assemble(leg_direct, arch, via_text=True, stackmaps_out=sm_t)
        assert c_d == c_t
        assert sm_d == sm_t
    finally:
        mir_backend._context = orig_ctx


def test_direct_phis_semantic_swaps_deopts_handlers_and_generators() -> None:
    def swap_loop(n: int, a: int, b: int, x: float, y: float, s1: str, s2: str, flag: bool):
        p, q = a, b
        u, v = x, y
        t1, t2 = s1, s2
        ok = flag
        for i in range(n):
            p, q = q + 1, p + i
            u, v = v + 0.5, u - 0.25
            t1, t2 = t2, t1
            ok = not ok
        return (p, q, u, v, t1, t2, ok)

    def phi_used_in_cold_deopt(xs: list[ta.Any]) -> tuple[int, ta.Any]:
        a = 10
        b = 20
        last: ta.Any = 'init'
        for v in xs:
            a, b = b, a + 1
            if isinstance(v, int):
                last = v
            else:
                # Unseen type triggers cold deopt observing loop-carried phis `(a, b, last)`.
                return (a * 100 + b, last)
        return (a * 100 + b, last)

    def phi_with_try_except(xs: list[int]) -> int:
        acc = 0
        prev = 1
        for x in xs:
            try:
                acc = acc + (100 // x)
            except ZeroDivisionError:
                acc = acc + prev
            prev = x + 1
        return acc + prev

    def phi_generator(n: int, a: int, b: int):
        x, y = a, b
        for i in range(n):
            yield (x, y)
            x, y = y + i, x + 1
        yield (x, y)

    def run_gen(n: int, a: int, b: int) -> list[tuple[int, int]]:
        return list(phi_generator(n, a, b))

    def diamond_const_ref_phi(flag: bool) -> str:
        # Constant string address flowing directly into a MIR `Phi` (exercises vault `collect_phi_rewrites`).
        if flag:
            s = 'alpha-phi-const'
        else:
            s = 'beta-phi-const'
        return s + '!'

    check(
        swap_loop,
        [(5, 1, 2, 1.0, 2.0, 'aa', 'bb', True), (6, 3, 4, 0.5, 1.5, 'xx', 'yy', False)],
        [(0, 7, 8, 2.0, 3.0, 'p', 'q', True), (11, -3, 9, -1.25, 4.75, 'hello', 'world', False)],
    )
    check(
        phi_used_in_cold_deopt,
        [([1, 2, 3, 4],), ([5, 6],)],
        [([1, 2, 'trigger', 4],), (['immediate'],)],
    )
    check(
        phi_with_try_except,
        [([2, 5, 10],), ([1, 4],)],
        [([2, 0, 5, 0, 10],), ([0, 0],)],
    )
    check(
        diamond_const_ref_phi,
        [(True,), (False,)],
        [(True,), (False,)],
    )
    with hir_session():
        drive(phi_generator, [(4, 1, 2), (5, 3, 4)])
        assert run_gen(0, 5, 6) == [(5, 6)]
        assert run_gen(5, 1, 2) == [(1, 2), (2, 2), (3, 3), (5, 4), (7, 6), (10, 8)]

    # Verify vault MIR rewriter (`collect_phi_rewrites`) handles relocated constants on direct `MirPhi` cleanly.
    art = compile_relocatable(
        diamond_const_ref_phi.__code__,
        Inputs(tier=OPTIMIZING, profile=RecordedProfile(ProfileStore()), dicts=None),
    )
    assert art is not None
    obj = compile_code(
        diamond_const_ref_phi.__code__,
        Inputs(tier=OPTIMIZING, profile=RecordedProfile(ProfileStore()), dicts=None),
        direct_entries=False,
        strict_heap=True,
    )
    assert obj.metadata['code_bytes'] > 0
