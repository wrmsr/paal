"""A code object to native code through the graph: lift, the passes, lower, the shared back end."""
import dataclasses as dc
import types
import typing as ta

from ... import _rt
from ...baseline.codegen import PlansTaken
from ...baseline.codegen import SitePlans
from ...baseline.codegen import codegen
from ...bytecode.decoding import UnsupportedError
from ...bytecode.decoding import decode
from ...bytecode.naming import bytecode_notes
from ...bytecode.naming import sym_name
from ...codeinfo import CodeInfo
from ...compiler import CompiledCode
from ...cpy.pipeline import legalize
from ...feedback import FeedbackBuffer
from ...mir.backend import assemble
from ...mir.backend import comments_enabled
from ...sites.caches import GlobalCacheCells
from ...symbols import SymbolTable
from ...targets import Target
from ...targets import get_native_target
from ...utils import check
from ..ir.graphs import Graph
from ..ir.ops import Generic
from ..ir.ops import GuardNoFrameObject
from ..ir.ops import Release
from ..ir.printing import format_graph
from ..ir.verifying import verify
from ..lifting.errors import HirUnsupportedError
from ..lifting.lifter import lift
from ..lowering.entries import FOR_ITER_STUB
from ..lowering.entries import direct_entry
from ..lowering.entries import stubs
from ..lowering.mirlowering import Lowerer
from ..passes.base import Pass
from ..passes.pipelines import default_passes
from ..profiles.plans import NO_CALL_PLANS
from ..profiles.plans import CallPlans
from ..profiles.sites import Profile


##


# a direct entry starts on a boundary of this many bytes, after the code it is an entry of
_ENTRY_ALIGN = 16


KIND = 'hir'


@dc.dataclass(frozen=True)
class Generated:
    """A code object's machine code for a target, and what it was made from."""

    machine: bytes
    graph: Graph
    text: str  # the graph as lowered, printed
    typed: int  # its instructions that are not bytecode instructions as they are
    generic: int  # ... and those that are
    leaves: int  # its typed instructions that can leave to the interpreter
    sides: int  # ... and those with a path of their own for what may run Python
    global_cells: GlobalCacheCells | None  # what its LOAD_GLOBALs read through: kept for as long as the code
    body_cells: GlobalCacheCells | None  # ... and the bodies spliced into it, theirs


def plan_sites(
        code: types.CodeType,
        feedback: FeedbackBuffer,
        *,
        callee_feedback: ta.Callable[[types.CodeType], FeedbackBuffer | None] | None = None,
        resolve_code: ta.Callable[[int], types.CodeType | None] | None = None,
        global_forms: ta.Mapping[int, str] | None = None,
        global_dicts: tuple[int, int] | None = None,
        despecialize: ta.AbstractSet[int] = frozenset(),
) -> SitePlans | None:
    """
    The built-in optimizing tier's plans for `code`'s instructions, from its recorded feedback - for those of them
    this engine leaves as they are (docs/74). None where that tier would not compile the code at all. `global_forms`
    and `global_dicts` are what that tier's own compile is told of the code's globals (JitRuntime.globals_of): with
    them its global reads are planned as its own are - one form each, through the watched word (docs/76).
    """

    out: list[SitePlans] = []
    try:
        codegen(
            code,
            registers=True,
            specialize=feedback,
            callee_feedback=callee_feedback,
            resolve_code=resolve_code,
            global_forms_hint=global_forms,
            global_dicts_hint=global_dicts,
            # (the sites this engine's code kept leaving at: that tier drops its plan for each, as for its own)
            despecialize=frozenset(despecialize) or None,
            plans_out=out,
        )
    except PlansTaken:
        pass
    except UnsupportedError:
        return None
    return out[0] if out else None


# another function's profile, for a body spliced in: None where there is none
ProfileSource: ta.TypeAlias = ta.Callable[[types.CodeType], Profile | None]


@dc.dataclass(frozen=True)
class Forcing:
    """For tests (docs/74): make one instruction of the compile take the way out it otherwise seldom takes."""

    leave: int | None = None  # this one, of those that can leave to the interpreter, always does
    side: int | None = None  # this one, of those with a path of their own for what may run Python, always takes it


# the built-in tier's call plans this engine has no instruction of its own for: such a CALL stays as it is
_OTHER_CALL_PLANS = ('inline_plans', 'record_ctors', 'ctor_splices', 'dunder_calls')


def _call_plans(site_plans: SitePlans | None) -> CallPlans:
    if site_plans is None:
        return NO_CALL_PLANS
    calls = site_plans.calls
    others: set[int] = set()
    for name in _OTHER_CALL_PLANS:
        others.update(calls.get(name) or ())
    return CallPlans(
        known=site_plans.known_calls if isinstance(site_plans.known_calls, dict) else {},
        c=calls.get('c_calls') or {},
        builtin=calls.get('builtin_calls') or {},
        others=frozenset(others),
    )


def build_graph(
        code: types.CodeType,
        profile: Profile,
        *,
        passes: ta.Sequence[Pass] | None = None,
        profiles: ProfileSource | None = None,
        observed: bool = False,
        dicts: tuple[dict, dict] | None = None,
        site_plans: SitePlans | None = None,
        despecialize: ta.AbstractSet[int] = frozenset(),
) -> Graph:
    """
    The graph of `code` as it is lowered: lifted, then every pass, verified after each. `site_plans`: the built-in
    tier's plans the code will be lowered with - the lifter takes from them which method reads to lift together
    with their PUSH_NULL (the plan for such a read does both instructions' work).
    """

    ci = CodeInfo.from_raw(_rt.get_code_info(code))
    try:
        decoded = decode(code, refuse_instrumented=True)
    except UnsupportedError as e:
        raise HirUnsupportedError(e.reason, e.detail) from None
    graph = lift(
        code, decoded,
        nlocalsplus=ci.nlocalsplus, profile=profile, profiles=profiles, observed=observed, dicts=dicts,
        fused=site_plans.fused_nulls if site_plans is not None else None,
        # (the planner compiled for these very dicts: the lowering then checks them at entry)
        watched=(
            site_plans is not None and dicts is not None and
            site_plans.watch_dicts == (id(dicts[0]), id(dicts[1]))
        ),
        despecialize=despecialize,
        calls=_call_plans(site_plans),
        # (the instructions the built-in tier has a fast path for, by what their site has seen: left with it)
        planned=(
            frozenset(site_plans.specialized) | frozenset(site_plans.store_cache)
            if site_plans is not None else frozenset()
        ))
    verify(graph)
    for p in default_passes() if passes is None else passes:
        if p.run(graph):
            verify(graph)
    return graph


def generate(
        code: types.CodeType,
        profile: Profile,
        *,
        target: Target | None = None,
        passes: ta.Sequence[Pass] | None = None,
        profiles: ProfileSource | None = None,
        observed: bool = False,
        dicts: tuple[dict, dict] | None = None,
        site_plans: SitePlans | None = None,
        force: Forcing | None = None,
        despecialize: ta.AbstractSet[int] = frozenset(),
        direct_entries: bool = False,
) -> Generated:
    """
    The machine code for `code` on `target` (the native one unless said - the code only runs there). Raises
    HirUnsupportedError for a function this engine does not take.
    """

    tgt = target if target is not None else get_native_target()
    comments = comments_enabled()  # (diagnostics only: annotations, never different code - docs/47)
    graph = build_graph(
        code, profile, passes=passes, profiles=profiles, observed=observed, dicts=dicts, site_plans=site_plans,
        despecialize=despecialize)
    helpers = SymbolTable(_rt.get_helper_addrs())
    if direct_entries and target is None:
        # a loop's step over a generator goes through this engine's stub (lowering.entries), which resumes
        # compiled code directly and is the runtime's function for everything else (native code only: the stub is
        # this process's, and runs in it)
        helpers[FOR_ITER_STUB] = stubs(SymbolTable(_rt.get_helper_addrs()), tgt).for_iter
    globals_read = [
        op.instr.offset
        for b in graph.reachable() for op in b.ops
        if isinstance(op, Generic) and op.instr.opinfo.name == 'LOAD_GLOBAL'
    ]
    if site_plans is not None and site_plans.global_cells is not None:
        cells: GlobalCacheCells | None = site_plans.global_cells  # (the planner's: every planned global read's)
    else:
        cells = GlobalCacheCells(globals_read) if globals_read else None
    lowerer = Lowerer(
        graph,
        code,
        helpers=helpers,
        name=sym_name(code, KIND),
        notes=bytecode_notes(code) if comments else None,
        header=(
            f'paal {KIND} {code.co_qualname}  {code.co_filename}:{code.co_firstlineno}  ({tgt.arch})'
        ) if comments else None,
        global_cells=cells,
        site_plans=site_plans,
        force_leave=force.leave if force is not None else None,
        force_side=force.side if force is not None else None,
        direct_entries=direct_entries,
    )
    try:
        ir = lowerer.lower()
    except UnsupportedError as e:
        raise HirUnsupportedError(e.reason, e.detail) from None
    # reference counts inline on the paths that are not cold, calls behind them (docs/66)
    mir = legalize(ir, helpers, inline_refcounts='hot')
    if comments:
        mir.meta['symbols'] = {addr: name for name, addr in helpers.items()}
    ops = [op for b in graph.reachable() for op in b.ops if op.rep is not None or isinstance(op, Generic)]
    generic = sum(1 for op in ops if isinstance(op, Generic))
    return Generated(
        assemble(mir, tgt.arch), graph, format_graph(graph), len(ops) - generic, generic, lowerer.leaves,
        lowerer.sides, cells, lowerer.body_cells)


def compile_code(
        code: types.CodeType,
        profile: Profile,
        *,
        metadata: ta.Mapping[str, ta.Any] | None = None,
        profiles: ProfileSource | None = None,
        observed: bool = False,
        dicts: tuple[dict, dict] | None = None,
        site_plans: SitePlans | None = None,
        force: Forcing | None = None,
        despecialize: ta.AbstractSet[int] = frozenset(),
        direct_entries: bool = False,
) -> CompiledCode:
    """`generate` for the native target, as executable memory and the metadata the runtime keeps with it."""

    gen = generate(
        code, profile, profiles=profiles, observed=observed, dicts=dicts, site_plans=site_plans, force=force,
        despecialize=despecialize, direct_entries=direct_entries)
    # Where the code can leave for the interpreter, by the instruction the interpreter then goes on from - which is
    # how the runtime counts a leave. Two kinds, told apart because what a storm at each asks for differs: a guard
    # that nothing took a frame object while Python ran (the answer is the lifter's `observed`), and everything
    # else - a typed instruction's guard, a plan under an instruction left as it is (the answer is that instruction
    # lifted as itself: `despecialize`).
    frame_guards: set[int] = set()
    site_leaves: set[int] = set()
    for block in gen.graph.reachable():
        for op in block.ops:
            if isinstance(op, (GuardNoFrameObject, Release)):
                # (a Release's way out is the same question, asked after a finalizer ran)
                frame_guards.add(check.not_none(op.state).instr.offset)
            elif isinstance(op, Generic):
                site_leaves.add(op.instr.offset)
            elif op.state is not None:
                site_leaves.add(op.state.instr.offset)
    # The code's direct entry (lowering.entries), where it gets one: in the same allocation, after the code.
    entry = direct_entry(
        code, SymbolTable(_rt.get_helper_addrs()), get_native_target(), name=sym_name(code, 'direct'),
    ) if direct_entries else None
    entry_at = -(-len(gen.machine) // _ENTRY_ALIGN) * _ENTRY_ALIGN
    mem = _rt.CodeMemory(entry_at + len(entry) if entry is not None else len(gen.machine))
    mem.write(0, gen.machine)
    if entry is not None:
        mem.write(entry_at, entry)
    mem.make_executable()
    return CompiledCode(mem, {
        'kind': KIND,
        'qualname': code.co_qualname,
        'code_bytes': len(gen.machine),
        # (where in the allocation the direct entry is, if the code got one)
        'direct_at': entry_at if entry is not None else None,
        'direct_bytes': len(entry) if entry is not None else 0,
        'typed': gen.typed,
        'generic': gen.generic,
        'leaves': gen.leaves,
        'sides': gen.sides,
        'held_back': gen.graph.held_back,
        'observed': gen.graph.observed,
        'despecialized': tuple(sorted(gen.graph.despecialized)),
        'frame_guards': tuple(sorted(frame_guards)),
        'site_leaves': tuple(sorted(site_leaves)),
        'global_cells': gen.global_cells,
        'body_cells': gen.body_cells,
        # (kept with the code: the plans, for a compile of the same made again; and what they bake by address)
        'site_plans': site_plans,
        'pins': tuple(gen.graph.pins),
        **(metadata or {}),
    })
