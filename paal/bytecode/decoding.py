"""
Decoded bytecode: a code object as a CFG of basic blocks of instructions, each bound to its opcode's recipe
(paal.opinfo) - what every engine starts from. Decodes the CANONICAL bytecode (dis gives the deopt'd, cache-hidden
form, so quickening can't taint us), folds EXTENDED_ARG, and fails closed - it refuses what it does not model rather
than let an engine miscompile it.

Every block has a statically-known operand-stack entry depth on which all its predecessors agree - guaranteed by
valid CPython bytecode and checked here by a forward worklist. An engine that keeps the operand stack in the frame's
own memory (paal.baseline, paal.rote) needs nothing more at a join; one that keeps values in SSA (paal.hir) places
its phis from the same depths.
"""
import bisect
import sys
import types

from ..marks import marks_of
from ..opinfo import OP_INFO_BY_NAME
from ..opinfo import OpInfo
from ..opinfo import eval_size
from ..utils import dataclasses as dc
from .codeattrs import code_bytes
from .codeattrs import code_instructions
from .exceptiontable import parse_exception_table


##


# v1 skips these (no operand-stack effect): RESUME's eval-breaker/instrumentation work is deferred, NOT_TAKEN/NOP are
# markers. EXTENDED_ARG is handled separately (dis has already folded its value into the following instruction's arg).
# CACHE entries are hidden by dis by default. Skipped ops still occupy offset space (leaders/targets are computed over
# the real ops only, and every jump target in valid bytecode lands on a real instruction).
_SKIP: frozenset[str] = frozenset({
    'RESUME',
    'NOT_TAKEN',
    'NOP',
})


class UnsupportedError(Exception):
    """Raised when a code object cannot be compiled; carries a machine-readable reason."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(f'{reason}: {detail}')

        self.reason = reason
        self.detail = detail


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class HandlerInfo:
    """
    The exception handler protecting an instruction (from co_exceptiontable). On an error the lowerer unwinds the
    operand stack to `level`, pushes the faulting offset if `lasti`, pushes the exception, and jumps to `target`.
    """

    target: int  # handler entry bytecode offset (a block leader)
    level: int   # operand-stack depth the handler expects (before the exception is pushed)
    lasti: bool  # whether the handler wants the faulting instruction offset pushed below the exception


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class DecodedInstr:
    offset: int         # bytecode offset (identifies jump targets)
    opinfo: OpInfo = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    oparg: int
    stack_depth: int    # number of live operand-stack slots BEFORE this instruction
    # jump/branch target offset (absolute), else None
    target: int | None = dc.field(metadata=dc.field_options(repr_fn='or_none').metadata)
    # the exception handler protecting this instruction, if any
    handler: HandlerInfo | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')

    # where the interpreter must resume to execute this instruction (docs/43): the first EXTENDED_ARG of its prefix,
    # if it has one (-1: none, resume at `offset`). The decoder folds the prefix into `oparg`; ceval resuming at the
    # instruction itself would read only the low byte of its oparg - a JUMP_BACKWARD then lands mid-instruction.
    prefix_offset: int = -1

    @property
    def resume_offset(self) -> int:
        return self.prefix_offset if self.prefix_offset >= 0 else self.offset


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Block:
    label: str        # 'bb{leader_offset}'
    offset: int       # leader (first) bytecode offset
    entry_depth: int  # operand-stack depth on entry (all predecessors agree)
    instrs: tuple[DecodedInstr, ...] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    successors: tuple[str, ...]  # resolved block labels; see _control_successors for the per-control ordering


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class DecodedCode:
    # reachable blocks, entry first, in a deterministic order
    blocks: tuple[Block, ...] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    entry_label: str
    stacksize: int  # co_stacksize

    # NB: the operand stack lives at localsplus[nlocalsplus + depth]; the lowerer supplies nlocalsplus from CodeInfo (it
    # is C-internal, not a Python-level code attribute), so the front-end stays pure decode.

    @property
    def instrs(self) -> tuple[DecodedInstr, ...]:
        """All instructions in block order (a convenience view for dumps/metadata, not the compilation shape)."""

        return tuple(instr for block in self.blocks for instr in block.instrs)


# monitoring events that are paal's own, by tool id (paal.hookless): no reason to refuse a code object
OWN_MONITORING: dict[int, int] = {}


def is_instrumented(code: types.CodeType) -> bool:
    if sys.gettrace() is not None or sys.getprofile() is not None:
        return True
    mon = sys.monitoring
    try:
        for tool in range(6):  # the six reserved monitoring tool ids
            if (mon.get_events(tool) & ~OWN_MONITORING.get(tool, 0)) or mon.get_local_events(tool, code):
                return True
    except (ValueError, TypeError):  # be conservative if the API surprises us
        return True
    return False


_is_instrumented = is_instrumented


@dc.dataclass(frozen=True, slots=True)
class _Raw:
    offset: int
    opinfo: OpInfo = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    oparg: int
    target: int | None
    prefix_offset: int = -1  # the instruction's first EXTENDED_ARG, if any


def _decode_raw(code: types.CodeType) -> list[_Raw]:
    """Decode to a flat list of supported real instructions (skips markers), resolving jump/branch targets."""

    raw: list[_Raw] = []
    prefix = -1  # the offset of a pending EXTENDED_ARG run's first instruction
    it = iter(code_instructions(code))
    while True:
        try:
            ins = next(it)
        except StopIteration:
            break
        except (IndexError, KeyError, ValueError) as e:
            raise UnsupportedError('bad_bytecode', f'malformed instruction stream: {e}') from e
        op = ins.opname
        if op == 'EXTENDED_ARG':
            if prefix < 0:
                prefix = ins.offset
            continue
        if op in _SKIP:
            prefix = -1
            continue

        opinfo = OP_INFO_BY_NAME.get(op)
        if opinfo is None:
            raise UnsupportedError('unsupported_op', f'unsupported opcode {op}')

        oparg = ins.arg or 0
        # An op whose recipe omits a conditional slot only supports oparg values where that slot is absent (e.g. the
        # method-load form of LOAD_ATTR); refuse the ones that would need it.
        for size_expr in opinfo.refuse_when_present:
            if eval_size(size_expr, oparg) > 0:
                raise UnsupportedError('unsupported_op', f'{op} form (oparg={oparg}) is not modelled by the baseline')

        # For jump/branch ops dis resolves the absolute target offset into argval; the raw oparg (ins.arg) is the
        # encoded delta, which the (empty/flag-only) recipes never read.
        target = ins.argval if opinfo.control in ('jump', 'branch', 'for_iter', 'send') else None
        raw.append(_Raw(ins.offset, opinfo, oparg, target, prefix))
        prefix = -1

    # A jump/branch may target a skipped op (a NOP is a valid landing pad; control flows through it), so its offset is
    # not among the decoded ones. Re-point such targets to the next real instruction (which is where NOP would flow).
    real = sorted(r.offset for r in raw)
    real_set = set(real)
    for i, r in enumerate(raw):
        if r.target is not None and r.target not in real_set:
            k = bisect.bisect_left(real, r.target)
            if k >= len(real):
                raise UnsupportedError('bad_jump_target', f'jump target {r.target} is past the last instruction')
            raw[i] = dc.replace(r, target=real[k])

    # FOR_ITER's exhausted jump is JUMPBY(oparg + 1): dis reports the target as the END_FOR landing pad, but the runtime
    # skips it (END_FOR is dead code in a plain loop) and lands on the following instruction (POP_ITER). Re-point it.
    index_of = {r.offset: i for i, r in enumerate(raw)}
    for i, r in enumerate(raw):
        if r.opinfo.name == 'FOR_ITER':
            j = index_of.get(r.target if r.target is not None else -1)
            if j is None or j + 1 >= len(raw):
                raise UnsupportedError('bad_jump_target', f'FOR_ITER at {r.offset} has no instruction past its target')
            raw[i] = dc.replace(r, target=raw[j + 1].offset)

    return raw


def _leaders(raw: list[_Raw]) -> set[int]:
    """Block-leader offsets: the entry, every jump/branch target, and the instruction after any block-ender."""

    offs = {r.offset for r in raw}
    leaders: set[int] = {raw[0].offset}
    for i, r in enumerate(raw):
        if r.target is not None:
            if r.target not in offs:
                raise UnsupportedError('bad_jump_target', f'jump target {r.target} is not a decoded instruction offset')
            leaders.add(r.target)
        if r.opinfo.terminator and i + 1 < len(raw):  # fallthrough / dead code after a jump/branch/return
            leaders.add(raw[i + 1].offset)
    return leaders


def _control_successors(last: DecodedInstr, fallthrough: str | None) -> tuple[str, ...]:
    """Resolve a block's successor labels from its final instruction's control shape."""

    control = last.opinfo.control
    if control in ('return', 'reraise', 'raise'):  # these leave the block via return / the exception path, no CFG succ
        return ()
    if control == 'jump':
        return (f'bb{last.target}',)
    if control in ('branch', 'for_iter', 'send'):
        # label[0] is the taken target, label[1] the fallthrough. For a branch it is jnz on branch_flag; for FOR_ITER
        # the taken edge is the (one-shallower) loop exit and the fallthrough is the loop body with `next` pushed;
        # for SEND the taken edge is the finished receiver's (its return value where the yielded one would be).
        if fallthrough is None:
            raise UnsupportedError('bad_cfg', f'{control} at offset {last.offset} has no fallthrough block')
        return (f'bb{last.target}', fallthrough)
    # 'next': the block ends only because the next instruction is a leader; it flows into it.
    if fallthrough is None:
        raise UnsupportedError('bad_cfg', f'block ending at offset {last.offset} falls off the end')
    return (fallthrough,)


# co_flags of the code whose frames are suspended and resumed (docs/61; inspect.CO_*): a generator, a coroutine, an
# async generator (a types.coroutine-wrapped generator is a generator with a flag more)
_CO_SUSPENDING = 0x20 | 0x80 | 0x200  # CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR


# The most bytecode a code object may have and be compiled (docs/69). A compile's time is linear in the code - some
# milliseconds an instruction, through every pass - and it has a compile thread to itself for all of it: nothing
# stops a compile in flight, every other function waits behind it, and shutdown() waits thirty seconds for it and
# then raises. CPython's test_fstring evaluates an f-string of 65,280 expressions, 650 KB of bytecode, run once: its
# compile was twenty minutes. (Until qbe's walks over the CFG stopped recursing - docs/66 - such a function failed
# in its first minute, of the recursion limit.) The largest function met in real code is re's _parse, 8 KB.
MAX_CODE_BYTES = 32 * 1024


def decode(code: types.CodeType, *, refuse_instrumented: bool = True) -> DecodedCode:
    # refuse_instrumented=False lets the codegen run under a debugger's trace function (for stepping through the
    # compiler); the production path keeps it True and fails closed - unless the code itself is marked to compile under
    # instrumentation (a @compile_under_instrumentation on the function, carried in its co_consts).
    if refuse_instrumented and _is_instrumented(code) and not marks_of(code).compile_under_instrumentation:
        raise UnsupportedError('instrumented', 'tracing/profiling/monitoring is active; refusing (fail closed)')
    raw_bytes = code_bytes(code)
    if len(raw_bytes) > MAX_CODE_BYTES:
        raise UnsupportedError(
            'too_large', f'{len(raw_bytes)} bytes of bytecode: more than {MAX_CODE_BYTES} is not compiled')

    # Exception table (zero-cost, table-driven since 3.11): a protected bytecode range has an invisible edge to its
    # handler. We turn each entry into a per-instruction HandlerInfo (the lowerer routes that instruction's error exit
    # to the handler, unwinding the operand stack to the table depth) and make handler targets block leaders. Ranges are
    # non-overlapping, so the first entry containing an offset is its handler.
    entries = parse_exception_table(code) if code.co_exceptiontable else ()

    def handler_of(offset: int) -> HandlerInfo | None:
        for e in entries:
            if e.start <= offset < e.end:
                return HandlerInfo(target=e.target, level=e.depth, lasti=e.lasti)
        return None

    raw = _decode_raw(code)
    if any(r.opinfo.control == 'yield' for r in raw):
        # a frame that is suspended and resumed (docs/61) - a generator's, a coroutine's, an async generator's -
        # with the RETURN_GENERATOR where the function's own call ends, once
        if not code.co_flags & _CO_SUSPENDING:
            raise UnsupportedError('bad_generator', 'a yield in code that is not a generator or a coroutine')
        if sum(r.opinfo.name == 'RETURN_GENERATOR' for r in raw) != 1:
            raise UnsupportedError('bad_generator', 'not exactly one RETURN_GENERATOR')
        for r in raw:
            if r.opinfo.name == 'YIELD_VALUE' and r.oparg not in (0, 1):
                raise UnsupportedError('unsupported_op', f'YIELD_VALUE {r.oparg} at {r.offset}')
    if not raw:
        raise UnsupportedError('empty', 'no supported instructions decoded')

    # Partition the real instructions into basic blocks at leader boundaries. label = bb{leader offset}. Handler entry
    # offsets are leaders too (they are reached only via the exceptional edges, never fall-through).
    offs = {r.offset for r in raw}
    real = sorted(offs)
    remapped = []
    for e in entries:
        target = e.target if e.target in offs else (
            real[bisect.bisect_left(real, e.target)] if bisect.bisect_left(real, e.target) < len(real) else None
        )
        if target is None:
            raise UnsupportedError('bad_handler_target', f'exception handler target {e.target} is past the last op')
        remapped.append(dc.replace(e, target=target))

    entries = tuple(remapped)  # handler_of (a closure over `entries`) picks up the remapped targets
    leaders = _leaders(raw) | {e.target for e in entries}
    partitions: list[list[_Raw]] = []
    for r in raw:
        if r.offset in leaders or not partitions:
            partitions.append([])
        partitions[-1].append(r)

    label_of = {part[0].offset: f'bb{part[0].offset}' for part in partitions}
    fallthrough_of: dict[str, str | None] = {}
    for i, part in enumerate(partitions):
        nxt = partitions[i + 1][0].offset if i + 1 < len(partitions) else None
        fallthrough_of[label_of[part[0].offset]] = label_of[nxt] if nxt is not None else None

    # Forward worklist: assign each reachable block its operand-stack entry depth and each instruction the depth before
    # it, failing closed on stack underflow or a predecessor disagreement. Unreachable blocks are pruned.
    raw_by_leader = {part[0].offset: part for part in partitions}
    entry_label = label_of[raw[0].offset]
    entry_depth: dict[str, int] = {entry_label: 0}
    blocks: dict[str, Block] = {}
    work = [entry_label]

    # Seed each handler block as a worklist root: it is reached only via exceptional edges, with the operand stack the
    # table-specified depth plus the pushed exception (and the faulting offset when `lasti`). Different ranges sharing a
    # target agree on that depth (CPython guarantees it); the consistency check below would catch any surprise.
    for e in entries:
        seeded = e.depth + (1 if e.lasti else 0) + 1
        label = label_of[e.target]
        if entry_depth.setdefault(label, seeded) != seeded:
            raise UnsupportedError('handler_depth_mismatch', f'handler {label}: {seeded} vs {entry_depth[label]}')
        work.append(label)

    while work:
        label = work.pop()
        if label in blocks:
            continue

        part = raw_by_leader[int(label[2:])]
        depth = entry_depth[label]
        instrs: list[DecodedInstr] = []
        for r in part:
            n_in = r.opinfo.pops(r.oparg)      # oparg-aware (CALL pops 2 + oparg, etc.)
            if n_in > depth:
                raise UnsupportedError('stack_underflow', f'{r.opinfo.name} needs {n_in} inputs at depth {depth}')

            instrs.append(DecodedInstr(
                r.offset,
                r.opinfo,
                r.oparg,
                depth,
                r.target,
                handler_of(r.offset),
                r.prefix_offset,
            ))

            depth = depth - n_in + r.opinfo.pushes(r.oparg)

        last = instrs[-1]
        if not last.opinfo.terminator and fallthrough_of[label] is None:
            raise UnsupportedError('no_terminator', f'block {label} runs off the end without a terminator')
        succs = _control_successors(last, fallthrough_of[label])

        blocks[label] = Block(
            label,
            part[0].offset,
            entry_depth[label],
            tuple(instrs),
            succs,
        )

        # `depth` is the fall-through exit depth. FOR_ITER's taken edge (the exhausted loop exit) is one operand
        # shallower, since `next` is pushed only on fall-through.
        succ_depths = dict.fromkeys(succs, depth)
        if instrs[-1].opinfo.control == 'for_iter':
            succ_depths[succs[0]] = depth - 1

        for s, sdepth in succ_depths.items():
            if s in entry_depth:
                if entry_depth[s] != sdepth:
                    raise UnsupportedError(
                        'stack_mismatch',
                        f'block {s} reached with operand depth {sdepth} and {entry_depth[s]}',
                    )
            else:
                entry_depth[s] = sdepth
                work.append(s)

    ordered = tuple(
        blocks[label_of[part[0].offset]]
        for part in partitions
        if label_of[part[0].offset] in blocks
    )
    return DecodedCode(ordered, entry_label, code.co_stacksize)
