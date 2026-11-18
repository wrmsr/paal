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

The recognized shape (a `while` loop, or a `for` loop - its header the FOR_ITER, docs/44):

    preheader -> header -> (exit | body) ; body -> header   (the back-edge)

with: exactly one back-edge in the whole function; a single non-loop predecessor of the header (the preheader); no
exception handler covering any region instruction; every region op whitelisted; and every carried local written only by
a forwarding int add/sub (so the stored value is a known compact raw int) and touched only by whitelisted ops.
"""
import dataclasses as dc
import typing as ta

from ..bytecode.decoding import DecodedCode
from ..sites.caches import MethodCacheEntry


if ta.TYPE_CHECKING:
    from .inline import InlinePlan


##


# Ops allowed inside a carried-loop region. Everything else -> refuse the whole loop (fail closed). LOAD_FAST* and the
# fused loads read locals (carried from scratch, others from localsplus); STORE_FAST writes a local; the small-int/const
# loads and the specialized numeric ops are the forwarding body; the two branch/back-edge terminators close the loop.
_REGION_OPS: frozenset[str] = frozenset({
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
    'LOAD_FAST_LOAD_FAST',
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
    'LOAD_SMALL_INT',
    'LOAD_CONST',
    'STORE_FAST',
    'BINARY_OP',
    'COMPARE_OP',
    'POP_JUMP_IF_FALSE',
    'POP_JUMP_IF_TRUE',
    'POP_JUMP_IF_NONE',
    'POP_JUMP_IF_NOT_NONE',
    'JUMP_BACKWARD',
    'JUMP_FORWARD',
    'NOT_TAKEN',
})


_INT_FEED: frozenset[str] = frozenset({
    'int:add',
    'int:sub',
    'int:mul',
})
_FLOAT_FEED: frozenset[str] = frozenset({
    'float:add',
    'float:sub',
    'float:mul',
    'float:div',
    'float:pow',
})


@dc.dataclass(frozen=True)
class LoopCarryPlan:
    # the loop-header block label (the back-edge target)
    header: str
    # the unique non-loop predecessor of the header (where we unbox once)
    preheader: str
    # the loop body block labels (header included)
    region: frozenset[str]
    # localsplus indices kept unboxed-in-register across the region
    carried: frozenset[int]
    # block the header branches to on loop exit (where carried locals reflush boxed)
    exit_label: str
    # the subset of `carried` whose home is a double (rest are compact ints)
    float_locals: frozenset[int]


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
        method_cache: dict[int, MethodCacheEntry] | None = None,
        inline_plans: dict[int, InlinePlan] | None = None,
        poly_method_cache: ta.Container[int] | None = None,
        attr_cache: ta.Container[int] | None = None,
        global_cells: ta.Container[object] | None = None,
        class_values: ta.Container[int] | None = None,
        class_attrs: ta.Container[int] | None = None,
        property_plans: ta.Container[int] | None = None,
) -> LoopCarryPlan | None:
    """Recognize a carried-loop nest (one or more nested `while` loops), or return None. Fail-closed throughout."""

    if not specialize:  # carrying is an opto-tier, feedback-driven optimization; no specialization -> nothing to carry
        return None

    by_label = {b.label: b for b in decoded.blocks}

    # 1. find every back-edge (B -> H with H a leader at an earlier offset) and its natural loop. The carried region is
    #    the *outermost* loop - the natural loop that contains all the others (a proper nest). Sibling or irreducible
    #    loops (no single region is a superset of the rest) are out of scope -> refuse.

    back_edges = [
        (b.label, s)
        for b in decoded.blocks
        for s in b.successors
        if by_label[s].offset <= b.offset
    ]
    if not back_edges:
        return None

    # one loop per header: its natural loop is the union over all its back-edges (a `continue` is a second one, docs/44)
    by_header: dict[str, tuple[frozenset[str], str]] = {}
    for back, head in back_edges:
        r = _natural_loop_region(decoded, head, back)
        if r is None:
            return None
        known = by_header.get(head)
        by_header[head] = (r | known[0], back) if known is not None else (r, back)
    loops = [(r, head, back) for head, (r, back) in by_header.items()]

    region, header, back = max(loops, key=lambda rhb: len(rhb[0]))
    if any(not (r <= region) for r, _, _ in loops):  # every loop must nest inside the outer one
        return None

    # 2. no exception handler may cover any region instruction: an invisible handler edge is an un-flushed loop exit.

    for lbl in region:
        for instr in by_label[lbl].instrs:
            if instr.handler is not None:
                return None

    # 3. every region op must be whitelisted, and every arithmetic op (BINARY_OP / COMPARE_OP) must be *specialized* - a
    #    generic op could raise in-JIT (ZeroDivisionError, TypeError), taking an error edge that does not flush the
    #    carried locals, so a traceback would see their stale localsplus slots. Specialized ops instead deopt-to-ceval
    #    (flushing carried) on a type/value miss, never raising in-JIT.

    for lbl in region:
        for instr in by_label[lbl].instrs:
            name = instr.opinfo.name

            if name == 'LOAD_ATTR':
                # only a cached form - a method cache (one or two classes) for the method form, the instance-attribute
                # cache for the plain one (docs/44): each miss arm becomes flush-carried + deopt-to-ceval, so no generic
                # getattr (arbitrary Python) can run while carried state is live (docs/33).
                if instr.oparg & 1:
                    if instr.offset not in (method_cache or {}) and instr.offset not in (poly_method_cache or ()):
                        return None
                elif instr.offset not in (attr_cache or ()) and instr.offset not in (class_values or ()) and \
                        instr.offset not in (class_attrs or ()) and instr.offset not in (property_plans or ()):
                    return None  # (docs/52: a class value, a class receiver's attribute, a pure getter: same misses)
                continue

            if name == 'LOAD_GLOBAL':
                # a cached global load (docs/44): its miss refills the cell - no Python runs - then flushes and deopts
                if instr.offset not in (global_cells or ()):
                    return None
                continue

            if name == 'TO_BOOL':
                # only specialized (docs/43): its miss flushes and deopts; the generic one calls __bool__ / __len__
                if not (specialize.get(instr.offset) or '').startswith('tobool:'):
                    return None
                continue

            if name == 'FOR_ITER':
                # only as the header's terminator (below): its exits are the carried flush points
                if lbl != header or instr is not by_label[lbl].instrs[-1]:
                    return None
                continue

            if name == 'CALL':
                # only a *pure* inlined call: the hit path runs no ordinary Python (slot attrs + specialized
                # arithmetic), and every miss/deopt edge flushes carried before handing the frame to ceval.
                plan = (inline_plans or {}).get(instr.offset)
                if plan is None or not plan.pure:
                    return None
                continue

            if name not in _REGION_OPS:
                return None

            if name in ('BINARY_OP', 'COMPARE_OP') and instr.offset not in specialize:
                return None

    header_block = by_label[header]

    # the header must end in a two-way branch (POP_JUMP_IF_*) or a FOR_ITER: the lowering routes its loop-exit edge
    # through a carried flush, which assumes a terminator with exactly one exit successor outside the region.
    if header_block.instrs[-1].opinfo.control not in ('branch', 'for_iter'):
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

    # 5. classify each STORE_FAST'd local. A local is *carried* iff every one of its stores is immediately preceded (in
    #    its block) by an int/float add·sub·mul forwarding op (so the stored top is a known unboxed int/double), all
    #    agree on kind (int or float, so its scratch home has one type), and it is bound on loop entry (so the preheader
    #    unbox does not read a NULL slot). Any other stored local (e.g. a nested loop's counter, re-initialised in the
    #    region and so not bound on entry) is left NON-carried - it lives boxed in localsplus and its stores take the
    #    normal path (a half-carried region; deopts still flush the carried set). Carry nothing -> None.

    kinds_seen: dict[int, set[str | None]] = {}

    for lbl in region:
        instrs = by_label[lbl].instrs
        for k, instr in enumerate(instrs):
            if instr.opinfo.name != 'STORE_FAST':
                continue

            prev = instrs[k - 1] if k > 0 else None
            feed = specialize.get(prev.offset) if prev is not None and prev.opinfo.name == 'BINARY_OP' else None
            is_float_feed = feed in _FLOAT_FEED or (feed is not None and feed.startswith('floatmix:'))
            kind = 'int' if feed in _INT_FEED else 'float' if is_float_feed else None
            kinds_seen.setdefault(instr.oparg, set()).add(kind)

    kinds: dict[int, str] = {}
    for local, seen in kinds_seen.items():
        if len(seen) != 1 or local not in bound_on_entry:
            continue

        kind = next(iter(seen))
        if kind is not None:  # a forwarding-fed store of a consistent kind (None means a non-forwarding store)
            kinds[local] = kind

    if not kinds:
        return None

    stored = set(kinds)

    return LoopCarryPlan(
        header=header,
        preheader=preheader,
        region=region,
        carried=frozenset(stored),
        exit_label=exit_label,
        float_locals=frozenset(local for local, kind in kinds.items() if kind == 'float'),
    )
