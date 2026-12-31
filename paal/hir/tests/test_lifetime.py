"""Refcount-only reclamation proofs for non-GC HIR IR nodes (no cyclic GC required)."""
import dataclasses
import gc
import sys
import types
import typing as ta
import weakref

import pytest

from ...utils import dataclasses as dc
from ..ir import graphs
from ..ir import ops
from ..ir import states
from ..ir import values
from ..ir.graphs import Block
from ..ir.graphs import Graph
from ..ir.graphs import Jump
from ..ir.ops import Const
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Phi
from ..ir.values import Value
from ..profiling.profile import EmptyProfile
from ..runtime.compiling import HirUnsupportedError
from ..runtime.compiling import Inputs
from ..runtime.compiling import build_graph
from ..runtime.compiling import compile_code
from ..runtime.tiers import OPTIMIZING
from ..testing import drive
from ..testing import hir_session
from ..testing import record


_HAVE_GC = 1 << 14


def test_all_hir_ir_classes_are_not_gc_tracked():
    ir_modules = (values, states, graphs, ops)
    checked = 0
    for mod in ir_modules:
        for obj in vars(mod).values():
            if not (isinstance(obj, type) and obj.__module__ == mod.__name__ and dataclasses.is_dataclass(obj)):
                continue
            if obj is Graph:
                assert obj.__flags__ & _HAVE_GC
                continue
            assert not (obj.__flags__ & _HAVE_GC), f'{mod.__name__}.{obj.__name__} is GC-tracked'
            checked += 1

    assert checked >= 190
    b = Block(number=0)
    p = Phi(rep=Rep.INT)
    v = Value(rep=Rep.INT, number=1)
    c = Const(obj=42, rep=Rep.REF)
    se = StackEntry(value=v, owned=True)
    assert not any(gc.is_tracked(x) for x in (b, p, v, c, se))


def test_hir_build_and_compile_release_all_blocks_with_gc_disabled(monkeypatch):
    @dc.dataclass(slots=True)
    @dc.class_options(no_gc=True, unboxed='auto')
    class Pt:
        x: int
        y: int

    def complex_fn(n: int, flag: bool) -> int:
        total = 0
        dead_acc = 0
        i = 0
        while i < n:
            j = 0
            while j < 3:
                p = Pt(i, j)
                if flag:
                    total += p.x + p.y
                else:
                    total += p.x - p.y
                dead_acc += 1
                j += 1
            try:
                if i == -1:
                    raise ValueError('never')
            except ValueError:
                total -= 1
            i += 1
        return total

    # Record a real profile first so loops, constructors, and branches specialize cleanly.
    with hir_session(threshold=2):
        prof = record(complex_fn, [(4, True), (4, False)])

    tracked_blks: list[weakref.ref] = []

    @dc.dataclass(eq=False, slots=True, weakref_slot=True, init=False)
    @dc.class_options(no_gc=True)
    class TrackedBlock(Block):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            tracked_blks.append(weakref.ref(self))

    monkeypatch.setattr(graphs, 'Block', TrackedBlock)

    made = Inputs(
        tier=OPTIMIZING,
        profile=prof,
        dicts=(complex_fn.__globals__, complex_fn.__builtins__),  # type: ignore[attr-defined,unused-ignore]
    )

    enabled = gc.isenabled()
    gc.disable()
    try:
        g = build_graph(complex_fn.__code__, made)
        assert tracked_blks
        assert g._all_blocks  # noqa: SLF001
        assert g._all_phis  # noqa: SLF001
        g.dispose()
        del g
        assert all(r() is None for r in tracked_blks)

        tracked_blks.clear()
        compiled = compile_code(complex_fn.__code__, made)
        assert compiled.mem is not None
        assert tracked_blks
        assert all(r() is None for r in tracked_blks)
        del compiled
    finally:
        if enabled:
            gc.enable()


def test_hir_mid_pass_abort_releases_all_blocks_with_gc_disabled(monkeypatch):
    def loopy(n: int) -> int:
        s = 0
        i = 0
        while i < n:
            if i & 1:
                s += i
            else:
                s -= i
            i += 1
        return s

    tracked_blks: list[weakref.ref] = []

    @dc.dataclass(eq=False, slots=True, weakref_slot=True, init=False)
    @dc.class_options(no_gc=True)
    class TrackedBlock(Block):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            tracked_blks.append(weakref.ref(self))

    monkeypatch.setattr(graphs, 'Block', TrackedBlock)

    calls = 0

    def abort_midway() -> None:
        nonlocal calls
        calls += 1
        if calls >= 4:
            raise HirUnsupportedError('aborted', 'forced mid-compile abort')

    made = Inputs(
        tier=OPTIMIZING,
        profile=EmptyProfile(),
        dicts=(loopy.__globals__, loopy.__builtins__),  # type: ignore[attr-defined,unused-ignore]
    )

    enabled = gc.isenabled()
    gc.disable()
    try:
        with pytest.raises(HirUnsupportedError, match='aborted'):
            build_graph(loopy.__code__, made, check_abort=abort_midway)
        assert tracked_blks
        assert all(r() is None for r in tracked_blks)
    finally:
        if enabled:
            gc.enable()


def test_graph_del_safety_net_breaks_pruned_and_detached_cycles_with_gc_disabled():
    class Sentinel:
        pass

    class TrackedGraph(Graph):
        pass

    class TrackedBlock(Block):
        pass

    class TrackedPhi(Phi):
        pass

    refs: list[weakref.ref] = []

    def build_and_drop() -> None:
        def dummy() -> int:
            return 0

        from ...bytecode.decoding import decode  # noqa: PLC0415

        decoded = decode(dummy.__code__)
        b0 = TrackedBlock(number=0, note='entry')
        b_live = TrackedBlock(number=1, note='live')
        b_pruned = TrackedBlock(number=2, note='pruned_dead_loop')
        g = TrackedGraph(decoded=decoded, nlocalsplus=0, entry=b0, blocks=[b0, b_live, b_pruned])

        # Live block cycle + CalleeFrame.resumed -> Block cycle
        b0.term = Jump(target=b_live)
        b_live.preds.append(b0)
        b_live.preds.append(b_live)
        b_live.term = Jump(target=b_live)

        # Pruned dead loop removed from g.blocks (simulating an optimization pass pruning unreachable blocks)
        b_pruned.preds.append(b_pruned)
        b_pruned.term = Jump(target=b_pruned)
        g.blocks.remove(b_pruned)

        # Sentinel pinned inside a Const op referenced in a Phi <-> Op cycle, AND a detached dead Phi
        sent_live = Sentinel()
        sent_detached = Sentinel()
        op_live = Const(obj=sent_live, rep=Rep.REF)
        phi_live = TrackedPhi(rep=Rep.REF)
        g.add(op_live)
        g.add(phi_live)
        phi_live.incoming.extend([op_live, phi_live])
        cf = CalleeFrame(
            func=ta.cast(types.FunctionType, dummy),
            instr=decoded.instrs[0],
            locals=(phi_live,),
            stack=(StackEntry(value=phi_live, owned=False),),
            resumed=b_live,
        )
        op_live.state = FrameState(instr=decoded.instrs[0], callee=cf)
        b_live.phis.append(phi_live)
        b_live.ops.append(op_live)

        op_det = Const(obj=sent_detached, rep=Rep.REF)
        phi_det = TrackedPhi(rep=Rep.REF)
        g.add(op_det)
        g.add(phi_det)
        phi_det.incoming.extend([op_det, phi_det])
        op_det.state = FrameState(instr=decoded.instrs[0], drops=(phi_det,))
        # Note: phi_det is intentionally NOT in any block.phis (simulating DCE deleting a dead loop phi).

        refs.extend([
            weakref.ref(g),
            weakref.ref(b0),
            weakref.ref(b_live),
            weakref.ref(b_pruned),
            weakref.ref(phi_live),
            weakref.ref(phi_det),
            weakref.ref(sent_live),
            weakref.ref(sent_detached),
        ])
        # Drop `g` WITHOUT calling `g.dispose()` to prove `Graph.__del__` breaks all cycles.

    enabled = gc.isenabled()
    gc.disable()
    try:
        build_and_drop()
        assert len(refs) == 8
        assert all(r() is None for r in refs)
    finally:
        if enabled:
            gc.enable()


def test_sentinel_refcount_stable_across_repeated_hir_compiles_with_gc_disabled():
    class BoxSentinel:
        pass

    marker = BoxSentinel()

    def use_sentinel(x: int) -> tuple[int, BoxSentinel]:
        total = 0
        for i in range(x):
            total += i
        return (total, marker)

    with hir_session(threshold=2):
        drive(use_sentinel, [(5,)])
        prof = record(use_sentinel, [(5,)])

    made = Inputs(
        tier=OPTIMIZING,
        profile=prof,
        dicts=(use_sentinel.__globals__, use_sentinel.__builtins__),  # type: ignore[attr-defined,unused-ignore]
    )

    gc.collect()
    enabled = gc.isenabled()
    gc.disable()
    try:
        # Warm once so any one-shot caches settle, then measure exact refcount stability over repeated compiles.
        first = compile_code(use_sentinel.__code__, made)
        del first
        rc_before = sys.getrefcount(marker)
        for _ in range(5):
            c = compile_code(use_sentinel.__code__, made)
            del c
        rc_after = sys.getrefcount(marker)
        assert rc_after == rc_before
    finally:
        if enabled:
            gc.enable()


def test_lowerer_and_collaborators_acyclic_with_gc_disabled():
    from ... import _rt  # noqa: PLC0415
    from ...symbols import SymbolTable  # noqa: PLC0415
    from ..lowering.inputs import LowerTarget  # noqa: PLC0415
    from ..lowering.inputs import LowerVariant  # noqa: PLC0415
    from ..lowering.mirlowering import Lowerer  # noqa: PLC0415
    from ..runtime.compiling import build_graph  # noqa: PLC0415

    def add_loop(n: int) -> int:
        acc = 0
        for i in range(n):
            acc += i
        return acc

    with hir_session(threshold=2):
        drive(add_loop, [(5,)])
        prof = record(add_loop, [(5,)])

    made = Inputs(
        tier=OPTIMIZING,
        profile=prof,
        dicts=(add_loop.__globals__, add_loop.__builtins__),  # type: ignore[attr-defined,unused-ignore]
    )

    refs: list[weakref.ref[ta.Any]] = []

    def lower_and_drop(*, frameless: bool) -> None:
        g = build_graph(add_loop.__code__, made)
        helpers = SymbolTable(_rt.get_helper_addrs())
        lo = Lowerer(
            LowerTarget(
                graph=g,
                code=add_loop.__code__,
                helpers=helpers,
                name='test_acyclic_fl' if frameless else 'test_acyclic',
            ),
            variant=LowerVariant(frameless=frameless),
        )
        ir = lo.lower()
        ctx = lo._ctx  # noqa: SLF001
        refs.append(weakref.ref(lo))
        refs.append(weakref.ref(ctx))
        refs.append(weakref.ref(ctx.mir))
        refs.append(weakref.ref(ctx.assets))
        refs.append(weakref.ref(ctx.addr))
        refs.append(weakref.ref(ctx.deps))
        refs.append(weakref.ref(ctx.locks))
        refs.append(weakref.ref(ctx.mat))
        refs.append(weakref.ref(ctx.frames))
        refs.append(weakref.ref(ctx.exc))
        refs.append(weakref.ref(ctx.guards))
        refs.append(weakref.ref(ctx.resuming))
        refs.append(weakref.ref(ctx.deopt_emit))
        if ctx.frameless is not None:
            refs.append(weakref.ref(ctx.frameless))
        refs.append(weakref.ref(ctx.callouts))
        refs.append(weakref.ref(ctx.dispatch))
        refs.append(weakref.ref(ctx.arith))
        refs.append(weakref.ref(ctx.attributes))
        refs.append(weakref.ref(ctx.fields))
        refs.append(weakref.ref(ctx.releases))
        refs.append(weakref.ref(ctx.loops))
        refs.append(weakref.ref(ctx.generic))
        refs.append(weakref.ref(ctx.leaves))
        refs.append(weakref.ref(ctx.ends))
        refs.append(weakref.ref(ctx.typechecks))
        refs.append(weakref.ref(ctx.calls))
        refs.append(weakref.ref(ctx.callc))
        refs.append(weakref.ref(ctx.builtins))
        refs.append(weakref.ref(ctx.builtins.arrays))
        refs.append(weakref.ref(ctx.builtins.bytes))
        refs.append(weakref.ref(ctx.builtins.contains))
        refs.append(weakref.ref(ctx.builtins.dicts))
        refs.append(weakref.ref(ctx.builtins.guards))
        refs.append(weakref.ref(ctx.builtins.ints))
        refs.append(weakref.ref(ctx.builtins.seqs))
        refs.append(weakref.ref(ctx.builtins.sets))
        refs.append(weakref.ref(ctx.builtins.strings))
        refs.append(weakref.ref(ctx.builtins.structs))
        ir.dispose()
        g.dispose()
        # No `lo.dispose()` exists or is called: every lowering collaborator must free by refcounting alone.

    gc.collect()
    enabled = gc.isenabled()
    gc.disable()
    try:
        lower_and_drop(frameless=False)
        lower_and_drop(frameless=True)
        assert len(refs) == 75
        assert all(r() is None for r in refs)
    finally:
        if enabled:
            gc.enable()


def test_lifter_and_collaborators_acyclic_with_gc_disabled():
    from ... import _rt  # noqa: PLC0415
    from ...bytecode.decoding import decode  # noqa: PLC0415
    from ...codeinfo import CodeInfo  # noqa: PLC0415
    from ..lifting.lifter import LiftEnvironment  # noqa: PLC0415
    from ..lifting.lifter import Lifter  # noqa: PLC0415
    from ..lifting.lifter import LiftFeedback  # noqa: PLC0415
    from ..lifting.lifter import LiftTarget  # noqa: PLC0415
    from ..profiling.kinds.operand_types import OperandTypes  # noqa: PLC0415
    from ..profiling.profile import EmptyProfile  # noqa: PLC0415
    from ..profiling.recording import Recording  # noqa: PLC0415
    from ..profiling.store import ProfileStore  # noqa: PLC0415

    class _Box:
        def __init__(self, x: int) -> None:
            self.x = x

        def bump(self, k: int) -> int:
            return self.x + k

    def callee(b: _Box, n: int) -> int:
        acc = 0
        for i in range(n):
            acc += b.bump(i)
        return acc

    def caller(n: int) -> int:
        b = _Box(3)
        return callee(b, n) + len((1, 2))

    code = caller.__code__
    decoded = decode(code)
    nlocalsplus = CodeInfo.from_raw(_rt.get_code_info(code)).nlocalsplus
    refs: list[weakref.ref[ta.Any]] = []

    def lift_and_drop(*, with_recording: bool) -> None:
        rec = Recording(probes=(OperandTypes(),), store=ProfileStore()) if with_recording else None
        lf = Lifter(
            LiftTarget(code=code, decoded=decoded, nlocalsplus=nlocalsplus),
            LiftFeedback(profile=EmptyProfile(), recording=rec),
            LiftEnvironment(
                dicts=(caller.__globals__, caller.__builtins__),  # type: ignore[attr-defined,unused-ignore]
                watched=True,
            ),
        )
        g = lf.lift()
        refs.append(weakref.ref(lf))
        refs.append(weakref.ref(lf._dispatch))  # noqa: SLF001
        refs.append(weakref.ref(lf._graph))  # noqa: SLF001
        refs.append(weakref.ref(lf._scopes))  # noqa: SLF001
        refs.append(weakref.ref(lf._policy))  # noqa: SLF001
        refs.append(weakref.ref(lf._frames))  # noqa: SLF001
        refs.append(weakref.ref(lf._coercer))  # noqa: SLF001
        refs.append(weakref.ref(lf._effects))  # noqa: SLF001
        refs.append(weakref.ref(lf._branches))  # noqa: SLF001
        refs.append(weakref.ref(lf._cfg))  # noqa: SLF001
        refs.append(weakref.ref(lf._inlining_state))  # noqa: SLF001
        refs.append(weakref.ref(lf._locals))  # noqa: SLF001
        refs.append(weakref.ref(lf._arrays))  # noqa: SLF001
        refs.append(weakref.ref(lf._leaves))  # noqa: SLF001
        refs.append(weakref.ref(lf._joins))  # noqa: SLF001
        refs.append(weakref.ref(lf._splicer))  # noqa: SLF001
        refs.append(weakref.ref(lf._attributes))  # noqa: SLF001
        refs.append(weakref.ref(lf._attributes._special))  # noqa: SLF001
        refs.append(weakref.ref(lf._attributes._stores))  # noqa: SLF001
        refs.append(weakref.ref(lf._builtins))  # noqa: SLF001
        refs.append(weakref.ref(lf._calls))  # noqa: SLF001
        refs.append(weakref.ref(lf._calls._ops))  # noqa: SLF001
        refs.append(weakref.ref(lf._calls._ops.containers))  # noqa: SLF001
        refs.append(weakref.ref(lf._calls._struct))  # noqa: SLF001
        refs.append(weakref.ref(lf._arith))  # noqa: SLF001
        refs.append(weakref.ref(lf._containers))  # noqa: SLF001
        refs.append(weakref.ref(lf._inliner))  # noqa: SLF001
        refs.append(weakref.ref(lf._control))  # noqa: SLF001
        if lf._recorder is not None:  # noqa: SLF001
            refs.append(weakref.ref(lf._recorder))  # noqa: SLF001
        g.dispose()
        # No `lf.dispose()` exists or is called: every lifting collaborator must free by refcounting alone.

    gc.collect()
    enabled = gc.isenabled()
    gc.disable()
    try:
        lift_and_drop(with_recording=False)
        lift_and_drop(with_recording=True)
        assert len(refs) == 57
        assert all(r() is None for r in refs)
    finally:
        if enabled:
            gc.enable()


def test_pea_analyzer_and_stepper_acyclic_with_gc_disabled():
    """
    `pea._Analyzer`, `PeaCfgIndex`, `VirtualObjectTable`, `PeaEscapeTracker`, `PeaEffectLog`, `_Stepper`,
    `_StateMerger`, `_LoopAnalyzer`, and `LoopMeta` form a strict downward DAG with zero reference cycles
    and zero manual cycle-breaking. With cyclic GC disabled, dropping `_Analyzer` and its graph must immediately
    reclaim every PEA collaborator by refcounting alone.
    """

    from ..passes.escape.pea.analysis import _Analyzer  # noqa: PLC0415

    class _Point:
        __slots__ = ('x', 'y')

        def __init__(self, x: int, y: int) -> None:
            self.x = x
            self.y = y

    def sum_points(n: int) -> int:
        acc = 0
        for i in range(n):
            p = _Point(i, i + 1)
            acc += p.x + p.y
        return acc

    with hir_session(threshold=2):
        drive(sum_points, [(5,)])
        prof = record(sum_points, [(5,)])

    made = Inputs(
        tier=OPTIMIZING,
        profile=prof,
        dicts=(sum_points.__globals__, sum_points.__builtins__),  # type: ignore[attr-defined,unused-ignore]
    )

    refs: list[weakref.ref[ta.Any]] = []

    def analyze_and_drop() -> None:
        g = build_graph(sum_points.__code__, made)
        ana = _Analyzer(g)
        plan = ana.run()
        refs.append(weakref.ref(ana))
        refs.append(weakref.ref(ana.cfg))
        refs.append(weakref.ref(ana.vtable))
        refs.append(weakref.ref(ana.tracker))
        refs.append(weakref.ref(ana.effects))
        refs.append(weakref.ref(ana.step))
        refs.append(weakref.ref(ana.merger))
        refs.append(weakref.ref(ana.loop_analyzer))
        del plan
        g.dispose()

    gc.collect()
    enabled = gc.isenabled()
    gc.disable()
    try:
        analyze_and_drop()
        assert len(refs) == 8
        assert all(r() is None for r in refs)
    finally:
        if enabled:
            gc.enable()
