"""
Loop analysis for the trace optimizer's loop-carried unboxing (docs/26).

The optimizing tier wants to keep an always-int loop local (a counter, an accumulator) UNBOXED in a machine register
across the loop back-edge, so its per-iteration rebox->store->reload->unbox round-trip through localsplus disappears.
That is only sound if the local is materialized (reboxed to its localsplus slot) on *every* edge that leaves the loop,
so the frame is always seen boxed and GC-valid off the fast path. Missing one exit edge is a silent miscompile - the one
thing the baseline must never do - so this analysis is aggressively **fail-closed**: it recognizes only the single,
canonical natural-loop shape in which the exit edges are exactly (a) the header's loop-exit branch and (b) an in-loop
guard's deopt-to-ceval, and returns None for anything else (nested loops, exception handlers in the region, an
un-whitelisted op, a store we cannot prove feeds an unboxed compact int, ...). A None plan means "carry nothing", i.e.
the existing per-iteration behavior, unchanged.

The recognized shape (a `while` loop):

    preheader -> header -> (exit | body) ; body -> header   (the back-edge)

with: exactly one back-edge in the whole function; a single non-loop predecessor of the header (the preheader); no
exception handler covering any region instruction; every region op whitelisted; and every carried local written only by
a forwarding int add/sub (so the stored value is a known compact raw int) and touched only by whitelisted ops.
"""
import dataclasses as dc

from .frontend import DecodedCode


##


# Ops allowed inside a carried-loop region. Everything else -> refuse the whole loop (fail closed). LOAD_FAST* and the
# fused loads read locals (carried from scratch, others from localsplus); STORE_FAST writes a local; the small-int/const
# loads and the specialized numeric ops are the forwarding body; the two branch/back-edge terminators close the loop.
_REGION_OPS: frozenset[str] = frozenset({
    'LOAD_FAST', 'LOAD_FAST_BORROW',
    'LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
    'LOAD_SMALL_INT', 'LOAD_CONST',
    'STORE_FAST',
    'BINARY_OP', 'COMPARE_OP',
    'POP_JUMP_IF_FALSE', 'POP_JUMP_IF_TRUE', 'JUMP_BACKWARD', 'JUMP_FORWARD', 'NOT_TAKEN',
})


_INT_FEED: frozenset[str] = frozenset({'int:add', 'int:sub', 'int:mul'})
_FLOAT_FEED: frozenset[str] = frozenset({'float:add', 'float:sub', 'float:mul'})


@dc.dataclass(frozen=True)
class LoopCarryPlan:
    header: str                         # the loop-header block label (the back-edge target)
    preheader: str                      # the unique non-loop predecessor of the header (where we unbox once)
    region: frozenset[str]              # the loop body block labels (header included)
    carried: frozenset[int]             # localsplus indices kept unboxed-in-register across the region
    exit_label: str                     # block the header branches to on loop exit (where carried locals reflush boxed)
    float_locals: frozenset[int]        # the subset of `carried` whose home is a double (rest are compact ints)


def _fused_slots(oparg: int) -> tuple[int, int]:
    # LOAD_FAST_(BORROW_)LOAD_FAST_BORROW packs two local indices: high nibble first-pushed, low nibble second.
    return (oparg >> 4, oparg & 0xF)


def _local_reads(instr_name: str, oparg: int) -> tuple[int, ...]:
    if instr_name in ('LOAD_FAST', 'LOAD_FAST_BORROW'):
        return (oparg,)
    if instr_name in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
        return _fused_slots(oparg)
    return ()


def _predecessors(decoded: DecodedCode) -> dict[str, list[str]]:
    preds: dict[str, list[str]] = {b.label: [] for b in decoded.blocks}
    for b in decoded.blocks:
        for s in b.successors:
            preds.setdefault(s, []).append(b.label)
    return preds


def _natural_loop_region(decoded: DecodedCode, header: str, back: str) -> frozenset[str] | None:
    # The natural loop of back-edge back->header: {header} plus every node that reaches `back` without going through
    # `header`. Standard backward flood from `back`, stopping at `header`.
    by_label = {b.label: b for b in decoded.blocks}
    preds = _predecessors(decoded)
    region = {header, back}
    stack = [back]
    while stack:
        n = stack.pop()
        for p in preds.get(n, ()):
            if p not in region:
                region.add(p)
                stack.append(p)
    # every region node must be a real, known block (a malformed CFG -> refuse)
    if any(lbl not in by_label for lbl in region):
        return None
    return frozenset(region)


def analyze_loop_carry(
        decoded: DecodedCode,
        specialize: dict[int, str] | None,
        *,
        arg_count: int = 0,
) -> LoopCarryPlan | None:
    """Recognize the one canonical carried-loop shape, or return None (carry nothing). Fail-closed throughout."""

    if not specialize:  # carrying is an opto-tier, feedback-driven optimization; no specialization -> nothing to carry
        return None

    by_label = {b.label: b for b in decoded.blocks}

    # 1. exactly one back-edge in the whole function (B -> H with H a leader at an earlier offset). More than one, or a
    #    header that is itself a back-edge target of two bodies, is out of scope -> refuse.
    back_edges = [
        (b.label, s)
        for b in decoded.blocks
        for s in b.successors
        if by_label[s].offset <= b.offset
    ]
    if len(back_edges) != 1:
        return None
    back, header = back_edges[0]

    region = _natural_loop_region(decoded, header, back)
    if region is None:
        return None

    # 2. no exception handler may cover any region instruction: an invisible handler edge is an un-flushed loop exit.
    for lbl in region:
        for instr in by_label[lbl].instrs:
            if instr.handler is not None:
                return None

    # 3. every region op must be whitelisted, and the header must have exactly one loop-exit successor outside the
    #    region (where we flush the carried locals back to boxed localsplus on the way out).
    for lbl in region:
        for instr in by_label[lbl].instrs:
            if instr.opinfo.name not in _REGION_OPS:
                return None
    header_block = by_label[header]
    # the header must end in a two-way branch (POP_JUMP_IF_*): the lowering routes its loop-exit edge through a carried
    # flush, which assumes a branch terminator with exactly one exit successor outside the region.
    if header_block.instrs[-1].opinfo.control != 'branch':
        return None
    exits = [s for s in header_block.successors if s not in region]
    if len(exits) != 1:
        return None
    exit_label = exits[0]

    # every edge leaving the region must originate from the header (the sole carried-flush point). A non-header region
    # block with an out-of-region successor - a `break`, or a mid-loop guard that exits - would be an un-flushed exit
    # leaving the carried locals unboxed in scratch while the exit reads their stale localsplus slots. Refuse.
    for lbl in region:
        if lbl != header and any(s not in region for s in by_label[lbl].successors):
            return None

    # 4. the header must have exactly one predecessor outside the region: the preheader, where we unbox each carried
    #    local once (guarded) on the way in. (The other predecessor is the back-edge block.)
    preds = _predecessors(decoded)
    entry_preds = [p for p in preds.get(header, ()) if p not in region]
    if len(entry_preds) != 1:
        return None
    preheader = entry_preds[0]

    # a local is bound (a live int) on loop entry - so the preheader unbox may safely read + guard it - if it is a
    # function parameter (always bound) or is assigned in the preheader. Reading a not-yet-bound local's NULL slot would
    # crash, so a stored local that is not bound-on-entry disqualifies the whole loop below.
    bound_on_entry = set(range(arg_count))
    for instr in by_label[preheader].instrs:
        if instr.opinfo.name == 'STORE_FAST':
            bound_on_entry.add(instr.oparg)

    # 5. eligible carried locals: every local STORE_FAST'd in the region, provided (a) each store is immediately
    #    preceded (same block) by an int/float add·sub·mul forwarding op - so the stored top is a known unboxed int or
    #    double; (b) it is touched only by whitelisted ops (guaranteed by step 3, which vetted the whole region); (c) it
    #    is bound on loop entry (so the preheader unbox does not read a NULL slot); and (d) all its stores agree on kind
    #    (all int, or all float) so its scratch home has one type. If ANY store target fails, we carry NOTHING: a
    #    half-carried region (some stores to scratch, some to localsplus) is not modelled. Fail-closed -> a None plan.
    stored: set[int] = set()
    kinds: dict[int, str] = {}  # local -> 'int' | 'float' (must be consistent across its stores)
    ok = True
    for lbl in region:
        instrs = by_label[lbl].instrs
        for k, instr in enumerate(instrs):
            if instr.opinfo.name != 'STORE_FAST':
                continue
            stored.add(instr.oparg)
            prev = instrs[k - 1] if k > 0 else None
            feed = specialize.get(prev.offset) if prev is not None and prev.opinfo.name == 'BINARY_OP' else None
            is_float_feed = feed in _FLOAT_FEED or (feed is not None and feed.startswith('floatmix:'))
            kind = 'int' if feed in _INT_FEED else 'float' if is_float_feed else None
            if kind is None or instr.oparg not in bound_on_entry or kinds.setdefault(instr.oparg, kind) != kind:
                ok = False
    if not ok or not stored:
        return None

    return LoopCarryPlan(
        header=header,
        preheader=preheader,
        region=region,
        carried=frozenset(stored),
        exit_label=exit_label,
        float_locals=frozenset(local for local, kind in kinds.items() if kind == 'float'),
    )
