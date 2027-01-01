"""
Post-lowering HIR compile packaging: leave-site extraction, reprofilable-site discovery, executable `CodeMemory`
packing, constant/deferred-tuple pinning, and opt-in `CompileReport` snapshots.
"""
import struct
import types
import typing as ta

from ... import _rt
from ...utils import check
from ...utils import dataclasses as dc
from ...workers.threads import is_scratch_thread
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Leave
from ..ir.ops import BackEdge
from ..ir.ops import CheckBreaker
from ..ir.ops import Const
from ..ir.ops import ConstFloat
from ..ir.ops import Generic
from ..ir.ops import GuardIs
from ..ir.ops import GuardNoFrameObject
from ..ir.ops import GuardType
from ..ir.ops import GuardUnshadowed
from ..ir.ops import IntBinary
from ..ir.ops import IntUnary
from ..ir.ops import LoadField
from ..ir.ops import Release
from ..ir.ops import UnboxInt
from ..ir.printing import format_graph
from ..profiling.kinds.callees import Callees
from ..profiling.kinds.operand_types import OperandTypes
from ..profiling.kinds.receivers import Receivers
from ..profiling.probes import the
from ..profiling.store import ProfileStore
from .tiers import Tier


##


@dc.dataclass(frozen=True, slots=True)
class CompileReport:
    """
    Read-only snapshot of an actual HIR compilation (populated only when an explicit `on_compile` instrumentation
    hook is registered; zero overhead otherwise).
    """

    qualname: str
    tier: str
    kind: str
    code_bytes: int
    frameless: bool
    leaves: int
    generic: int
    op_counts: tuple[tuple[str, int], ...]
    unchecked_int_ops: tuple[tuple[str, int], ...]
    graph_text: str
    changed_passes: tuple[str, ...] = ()

    def count(self, op_name: str) -> int:
        for k, v in self.op_counts:
            if k == op_name:
                return v
        return 0

    def unchecked_count(self, int_op: str | None = None) -> int:
        if int_op is None:
            return sum(v for _, v in self.unchecked_int_ops)
        for k, v in self.unchecked_int_ops:
            if k == int_op:
                return v
        return 0


_BITOP_OPS = frozenset((
    'lshift',
    'rshift',
    'and',
    'or',
    'xor',
))

_ARITH_REPROF_OPS = frozenset({
    0,
    1,
    2,
    3,
    5,
    6,
    7,
    8,
    9,
    10,
    11,
    12,
    13,
    14,
    15,
    16,
    18,
    19,
    20,
    21,
    22,
    23,
    24,
    25,
    26,
})

# Only bytecode opcodes whose lifting actually consults `big_ints` / `use_managed_dict` may be recorded in
# `int_binary_sites` / `inline_attr_sites`. Loop-invariant hoisting (`LICM`) rewrites hoisted `LoadField` and
# `IntBinary`/`UnboxInt` `FrameState`s to the loop header (e.g. `FOR_ITER`): recording a loop header in
# `inline_attr_sites` causes `StormReviewer` to waste an identical `managed_dict` recompile on a site where
# `use_managed_dict` is never consulted, and recording it in `int_binary_sites` falsely triggers `big_int_early`.
_BIG_INT_OPNAMES: frozenset[str] = frozenset((
    'BINARY_OP',
    'UNARY_NEGATIVE',
    'UNARY_INVERT',
    'COMPARE_OP',
    'STORE_SUBSCR',
    'CALL',
))

_INLINE_ATTR_OPNAMES: frozenset[str] = frozenset((
    'LOAD_ATTR',
    'LOAD_SUPER_ATTR',
    'STORE_ATTR',
    'DELETE_ATTR',
    'LOAD_SPECIAL',
))


def collect_leave_sites(
        graph: Graph,
) -> tuple[
    set[int],
    set[int],
    set[int],
    set[int],
    set[int],
]:
    """
    Where the code can leave for the interpreter, by the instruction the interpreter then goes on from - which is
    how the runtime counts a leave. Two kinds, told apart because what a storm at each asks for differs: a guard
    that nothing took a frame object while Python ran (the answer is the lifter's `observed`), and everything
    else - a typed instruction's guard, a plan under an instruction left as it is (the answer is that instruction
    lifted as itself: `despecialize`).
    """

    frame_guards: set[int] = set()
    site_leaves: set[int] = set()
    int_binary_sites: set[int] = set()
    bitop_int_sites: set[int] = set()
    inline_attr_sites: set[int] = set()

    for block in graph.reachable():
        for op in block.ops:
            if isinstance(op, Release) and op.quiet and not op.observed and op.state is not None:
                site_leaves.add(op.state.instr.resume_offset)

            elif isinstance(op, Release) and not op.check_frame:
                continue

            elif isinstance(op, (GuardNoFrameObject, Release)):
                # (a non-quiet Release's way out is the same question, asked after a finalizer ran)
                frame_guards.add(check.not_none(op.state).instr.offset)

            elif isinstance(op, (BackEdge, CheckBreaker)):
                # Periodic back-edge and post-call eval-breaker checks are never despecializable speculation guards;
                # only frame-object materialization during a pending-locals signal handler warrants `observed=True`.
                if op.state is not None and op.state.pending:
                    frame_guards.add(op.state.instr.offset)

            elif isinstance(op, Generic):
                site_leaves.add(op.instr.offset)

            elif op.state is not None:
                site_leaves.add(op.state.instr.offset)
                if (
                    isinstance(op, (IntBinary, IntUnary, UnboxInt)) and
                    op.state.callee is None and
                    op.state.instr.opinfo.name in _BIG_INT_OPNAMES
                ):
                    int_binary_sites.add(op.state.instr.offset)
                    if (
                        (isinstance(op, IntUnary) and op.op == 'invert') or
                        (isinstance(op, IntBinary) and op.op in _BITOP_OPS)
                    ):
                        bitop_int_sites.add(op.state.instr.offset)

                elif (
                    isinstance(op, (LoadField, GuardUnshadowed)) and
                    op.valid_offset > 0 and
                    not op.managed_dict and
                    (op.state.callee is not None or op.state.instr.opinfo.name in _INLINE_ATTR_OPNAMES)
                ):
                    inline_attr_sites.add(op.state.instr.offset)

        if isinstance(block.term, Leave) and block.term.state is not None:
            if (
                block.term.state.callee is not None or
                block.term.state.instr.opinfo.name in (
                    'POP_JUMP_IF_FALSE',
                    'POP_JUMP_IF_TRUE',
                    'POP_JUMP_IF_NONE',
                    'POP_JUMP_IF_NOT_NONE',
                )
            ):
                site_leaves.add(block.term.state.instr.offset)
        elif isinstance(block.term, ForIter):
            if block.term.state is not None:
                site_leaves.add(block.term.state.instr.offset)
            frame_guards.add(block.term.body_at.offset)
            frame_guards.add(block.term.exhausted_at.offset)

    return frame_guards, site_leaves, int_binary_sites, bitop_int_sites, inline_attr_sites


def collect_reprofilable_sites(graph: Graph, miss_store: ProfileStore | None) -> tuple[int, ...]:
    recv_probe = the(Receivers)
    op_probe = the(OperandTypes)
    callee_probe = the(Callees)

    dynamic_callee_sites: set[int] = (
        set(miss_store.offsets(Callees.name)) if miss_store is not None else set()
    )
    if miss_store is None:
        for blk in graph.reachable():
            for op in blk.ops:
                if (
                    isinstance(op, (GuardIs, GuardType)) and
                    op.state is not None and
                    op.state.callee is None and
                    op.state.instr.opinfo.name in ('CALL', 'CALL_KW')
                ):
                    dynamic_callee_sites.add(op.state.instr.offset)

    reprof: list[int] = []
    for instr in graph.decoded.instrs:
        if instr.offset in graph.despecialized:
            continue

        if (
            instr.offset in dynamic_callee_sites and
            instr.opinfo.name in ('CALL', 'CALL_KW') and
            callee_probe.watches(instr) is not None
        ):
            reprof.append((instr.offset << 2) | 2)
            continue

        if instr.offset in graph.spliced:
            continue

        if recv_probe.watches(instr) is not None:
            reprof.append(instr.offset << 2)

        elif (
            (
                instr.opinfo.name == 'COMPARE_OP' or
                (instr.opinfo.name == 'BINARY_OP' and instr.oparg in _ARITH_REPROF_OPS) or
                instr.opinfo.name in ('STORE_SUBSCR', 'UNARY_INVERT', 'UNARY_NEGATIVE', 'GET_ITER')
            ) and
            op_probe.watches(instr) is not None
        ):
            reprof.append((instr.offset << 2) | 1)

    reprof.sort()
    return tuple(reprof) if reprof else ()


def pack_code_memory(
        machine: bytes,
        frameless_machine: bytes | None,
        unboxed_machine: bytes | None,
        *,
        pool: str = 'optimized',
) -> tuple[_rt.CodeMemory, int | None, int | None, int]:
    fl_off: int | None = None
    ub_off: int | None = None
    total_sz = len(machine)
    if frameless_machine is not None:
        fl_off = -(-total_sz // 16) * 16
        total_sz = fl_off + len(frameless_machine)
    if unboxed_machine is not None:
        ub_off = -(-total_sz // 16) * 16
        total_sz = ub_off + len(unboxed_machine)
    mem = _rt.CodeMemory(total_sz, pool=pool)
    mem.write(0, machine)
    if fl_off is not None and frameless_machine is not None:
        mem.write(fl_off, frameless_machine)
    if ub_off is not None and unboxed_machine is not None:
        mem.write(ub_off, unboxed_machine)
    mem.make_executable()
    return mem, fl_off, ub_off, total_sz


def collect_pins(
        graph: Graph,
        deferred_tuples: tuple[tuple[ta.Any, tuple[ta.Any, ...]], ...],
) -> tuple[tuple[ta.Any, ...], tuple[tuple[ta.Any, tuple[ta.Any, ...]], ...]]:
    # Pin every `Const`/`ConstFloat` object embedded by raw address into native code: CPython's `code.replace()` can
    # re-intern `co_consts` in place and drop an earlier float/const object that the code object used to hold.
    # Skip compile-synthesized tuples (`synth_tuples`), which are materialized on the clean heap via `deferred_tuples`.
    synth_tuples = graph.synth_tuples
    seen_pins = {id(p) for p in graph.pins}
    for blk in graph.blocks:
        for op in blk.ops:
            if (
                isinstance(op, (Const, ConstFloat)) and
                id(op.obj) not in seen_pins and
                id(op.obj) not in synth_tuples
            ):
                seen_pins.add(id(op.obj))
                graph.pins.append(op.obj)

    pins: tuple[ta.Any, ...] = tuple(graph.pins) if graph.pins else ()
    if deferred_tuples and not is_scratch_thread():
        pins_list = list(pins)
        for cell, items in deferred_tuples:
            clean_t = tuple(x for x in items)
            if type(cell) is _rt.RawWords:
                cell.write_u64(0, id(clean_t))
            else:
                struct.pack_into('<Q', cell, 0, id(clean_t))
            pins_list.append(cell)
            pins_list.append(clean_t)
        pins = tuple(pins_list)
        deferred_tuples = ()
    return pins, deferred_tuples


def build_compile_report(
        code: types.CodeType,
        graph: Graph,
        tier: Tier,
        *,
        code_bytes: int,
        frameless: bool,
        leaves: int,
        generic: int,
        changed_passes: tuple[str, ...] = (),
) -> CompileReport:
    op_counts_d: dict[str, int] = {}
    unchk_d: dict[str, int] = {}
    for blk in graph.reachable():
        for op in blk.ops:
            nm = type(op).__name__
            op_counts_d[nm] = op_counts_d.get(nm, 0) + 1
            if isinstance(op, IntBinary) and not op.checked:
                unchk_d[op.op] = unchk_d.get(op.op, 0) + 1
    return CompileReport(
        qualname=code.co_qualname,
        tier=tier.name,
        kind=tier.kind,
        code_bytes=code_bytes,
        frameless=frameless,
        leaves=leaves,
        generic=generic,
        op_counts=tuple(sorted(op_counts_d.items())),
        unchecked_int_ops=tuple(sorted(unchk_d.items())),
        graph_text=format_graph(graph),
        changed_passes=changed_passes,
    )
