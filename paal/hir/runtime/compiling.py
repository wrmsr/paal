"""A code object to native code through the graph: lift, the passes, lower, the shared back end."""
import ctypes
import dataclasses as dc
import sys
import types
import typing as ta

from ... import _rt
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
from ...sites.attributes import plan_super_attrs
from ...sites.caches import GlobalCacheCells
from ...sites.calls import plan_builtin_calls
from ...sites.calls import plan_c_calls
from ...sites.calls import plan_call_callees
from ...sites.calls import plan_dunder_calls
from ...sites.calls import plan_known_calls
from ...sites.calls import plan_object_inits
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
from ..lifting.calls import BUILTIN_KINDS
from ..lifting.errors import HirUnsupportedError
from ..lifting.lifter import lift
from ..lifting.tracking import NO_SPLICED_SITES
from ..lifting.tracking import SplicedSites
from ..lowering import generic
from ..lowering.entries import CALL_FOUND
from ..lowering.entries import CALL_KNOWN
from ..lowering.entries import FOR_ITER_STUB
from ..lowering.entries import stubs
from ..lowering.mirlowering import Lowerer
from ..passes.base import Pass
from ..passes.pipelines import default_passes
from ..profiles.plans import PLAIN_CALLS
from ..profiles.plans import CallPlans
from ..profiles.plans import SitePlans
from ..profiles.sites import Profile


##


# Where a reference count is taken or dropped in line (cpy.pipeline.legalize): in every block not marked cold
# ('hot'), in loops only ('loops'), everywhere (True), nowhere (False: a call each). A name of the module's so that
# x/hirvary.py can time the others (docs/81).
INLINE_REFCOUNTS: ta.Any = 'hot'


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
        resolve_code: ta.Callable[[int], types.CodeType | None] | None = None,
        global_forms: ta.Mapping[int, str] | None = None,
        global_dicts: tuple[int, int] | None = None,
        despecialize: ta.AbstractSet[int] = frozenset(),
) -> SitePlans | None:
    """
    What is planned of `code`'s instructions before it is lifted, from its recorded feedback - this engine's own
    planning (docs/82): the planners every engine shares (paal.sites) asked directly, for what the lifter has
    instructions for. Its calls - the site's one known function, a builtin whose work is one step, an instance
    called through its type's `__call__`, a C callable - and the cells its global reads go through, with the form
    each read was found in and the pair of dicts the code is compiled for (`global_forms`, `global_dicts`: what
    the runtime found of the code's globals, JitRuntime.globals_of). None where the code cannot be decoded.

    Until docs/82 this was the built-in tier's code generator, run on every function up to where its plans are
    made - the plans of its own inliner and its own fast paths among them, for the instructions its lowering,
    embedded, then ran.
    """

    try:
        decoded = decode(code, refuse_instrumented=True)
    except UnsupportedError:
        return None
    keep: list[object] = []
    known, kept = plan_known_calls(decoded, plan_call_callees(feedback, resolve_code), set())
    keep += kept
    # (a builtin of a kind the graph has no instruction for is not planned as one: it is then a C callable's call)
    builtins, kept = plan_builtin_calls(decoded, feedback)
    keep += kept
    super_attrs, kept = plan_super_attrs(decoded, feedback, code)
    keep += kept
    builtins.update(plan_object_inits(decoded, super_attrs, set(known) | set(builtins)))
    builtin = {offset: plan for offset, plan in builtins.items() if plan.kind in BUILTIN_KINDS}
    taken = set(known) | set(builtin)
    dunder: dict[int, tuple[type, int, types.FunctionType]] = {}
    entries, kept = plan_dunder_calls(decoded, feedback, taken)
    by_address = {id(o): o for o in kept}
    for offset, entry in entries.items():
        cls, func = by_address.get(entry.type_addr), by_address.get(entry.func_addr)
        if isinstance(cls, type) and type(func) is types.FunctionType:
            dunder[offset] = (cls, entry.version, func)
            keep += [cls, func]
    c = plan_c_calls(decoded, feedback, taken | set(dunder))

    # every LOAD_GLOBAL has a cell (docs/42) - the runtime's own memory where it can watch globals (docs/55: its
    # watcher writes the cells)
    reads = [i.offset for i in decoded.instrs if i.opinfo.name == 'LOAD_GLOBAL']
    cells: GlobalCacheCells | None = None
    if reads:
        watchable = _rt.global_watch_available()
        cells = GlobalCacheCells(
            reads,
            alloc=_rt.global_cells_alloc if watchable else None,
            release=_rt.global_cells_release if watchable else None,
        )
    # the dicts the code runs with, where the runtime found exactly one pair: not once the entry's check of them
    # has itself kept failing (its offset is then among `despecialize`)
    watch_dicts = global_dicts if (
        global_dicts is not None and cells is not None and cells.watchable and
        decoded.instrs and decoded.instrs[0].offset not in despecialize
    ) else None
    forms = {
        offset: form for offset, form in (global_forms or {}).items() if cells is not None and offset in cells.offsets}
    return SitePlans(
        calls=CallPlans(known=known, c=c, builtin=builtin, others=frozenset(), plain=True, dunder=dunder),
        global_cells=cells,
        global_forms=forms,
        watch_dicts=watch_dicts,
        keepalive=tuple(keep),
    )


# another function's profile, for a body spliced in: None where there is none
ProfileSource: ta.TypeAlias = ta.Callable[[types.CodeType], Profile | None]


@dc.dataclass(frozen=True)
class Forcing:
    """For tests (docs/74): make one instruction of the compile take the way out it otherwise seldom takes."""

    leave: int | None = None  # this one, of those that can leave to the interpreter, always does
    side: int | None = None  # this one, of those with a path of their own for what may run Python, always takes it


class SiteCounts:
    """
    The executions of the sites a compile counts (docs/81): a word a site, which the code adds to (ops.CountSite)
    and the engine reads when it next looks at the function. Kept with the code's metadata: the code holds the
    words' address.
    """

    def __init__(self, sites: ta.Sequence[int]) -> None:
        super().__init__()

        self.sites = tuple(sites)
        self._buf = bytearray(8 * len(self.sites))
        self._view = (ctypes.c_char * len(self._buf)).from_buffer(self._buf)  # (pins the bytearray)
        self.addr = ctypes.addressof(self._view)

    def read(self) -> dict[int, int]:
        """Site (the offset of the instruction spliced) -> how many times it has run."""

        return {
            site: int.from_bytes(self._buf[8 * at:8 * at + 8], sys.byteorder)
            for at, site in enumerate(self.sites)
        }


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
        spliced: SplicedSites = NO_SPLICED_SITES,
) -> Graph:
    """
    The graph of `code` as it is lowered: lifted, then every pass, verified after each. `site_plans`: what
    `plan_sites` made of its calls and its globals.
    """

    ci = CodeInfo.from_raw(_rt.get_code_info(code))
    try:
        decoded = decode(code, refuse_instrumented=True)
    except UnsupportedError as e:
        raise HirUnsupportedError(e.reason, e.detail) from None
    graph = lift(
        code, decoded,
        nlocalsplus=ci.nlocalsplus, profile=profile, profiles=profiles, observed=observed, dicts=dicts,
        # (the planner compiled for these very dicts: the lowering then checks them at entry)
        watched=(
            site_plans is not None and dicts is not None and
            site_plans.watch_dicts == (id(dicts[0]), id(dicts[1]))
        ),
        despecialize=despecialize,
        spliced=spliced,
        calls=site_plans.calls if site_plans is not None else PLAIN_CALLS,
        # (what the rule for an instruction left as it is can run - lowering.generic - and after which of them a
        # debugger is asked after)
        runnable=generic.supported,
        calls_python=generic.runs_a_call)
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
        spliced: SplicedSites = NO_SPLICED_SITES,
        site_counts: int | None = None,
) -> Generated:
    """
    The machine code for `code` on `target` (the native one unless said - the code only runs there). Raises
    HirUnsupportedError for a function this engine does not take.
    """

    tgt = target if target is not None else get_native_target()
    comments = comments_enabled()  # (diagnostics only: annotations, never different code - docs/47)
    graph = build_graph(
        code, profile, passes=passes, profiles=profiles, observed=observed, dicts=dicts, site_plans=site_plans,
        despecialize=despecialize, spliced=spliced)
    helpers = SymbolTable(_rt.get_helper_addrs())
    if direct_entries and target is None:
        # a loop's step over a generator goes through this engine's stub (lowering.entries), which resumes
        # compiled code directly and is the runtime's function for everything else (native code only: the stub is
        # this process's, and runs in it)
        made = stubs(SymbolTable(_rt.get_helper_addrs()), tgt)
        helpers[CALL_KNOWN] = made.known
        helpers[CALL_FOUND] = made.found
        helpers[FOR_ITER_STUB] = made.for_iter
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
        site_counts=site_counts,
    )
    try:
        ir = lowerer.lower()
    except UnsupportedError as e:
        raise HirUnsupportedError(e.reason, e.detail) from None
    # reference counts inline on the paths that are not cold, calls behind them (docs/66)
    mir = legalize(ir, helpers, inline_refcounts=INLINE_REFCOUNTS)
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
        spliced: SplicedSites = NO_SPLICED_SITES,
) -> CompiledCode:
    """`generate` for the native target, as executable memory and the metadata the runtime keeps with it."""

    # (code made to count its spliced sites' executions - docs/81 - adds to words kept with it)
    counts = SiteCounts(spliced.counted) if spliced.counted else None
    gen = generate(
        code, profile, profiles=profiles, observed=observed, dicts=dicts, site_plans=site_plans, force=force,
        despecialize=despecialize, direct_entries=direct_entries, spliced=spliced,
        site_counts=counts.addr if counts is not None else None)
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
    mem = _rt.CodeMemory(len(gen.machine))
    mem.write(0, gen.machine)
    mem.make_executable()
    return CompiledCode(mem, {
        'kind': KIND,
        'qualname': code.co_qualname,
        'code_bytes': len(gen.machine),
        'typed': gen.typed,
        'generic': gen.generic,
        'leaves': gen.leaves,
        'sides': gen.sides,
        'held_back': gen.graph.held_back,
        'observed': gen.graph.observed,
        'despecialized': tuple(sorted(gen.graph.despecialized)),
        # the sites spliced with ways out of their own; those whose ways out are no longer counted; and, in code
        # made to count, the counts (docs/81)
        'spliced_sites': tuple(sorted(gen.graph.spliced)),
        'quiet_sites': tuple(sorted(spliced.quiet)),
        'site_counts': counts,
        'frame_guards': tuple(sorted(frame_guards)),
        'site_leaves': tuple(sorted(site_leaves)),
        'global_cells': gen.global_cells,
        'body_cells': gen.body_cells,
        # (kept with the code: the plans, for a compile of the same made again; and what they bake by address)
        'site_plans': site_plans,
        'pins': tuple(gen.graph.pins),
        **(metadata or {}),
    })
