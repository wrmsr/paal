"""
Passes over the runtime ops - the start of paal's refcount virtualization: work out, statically, what each stackref's
ownership is, and stop paying at run time for what is already known.

- `tag_states`: for each stackref temp, whether its tag bit is known set (a borrowed / deferred / NULL ref - closing it
  is a no-op), known clear (an owned PyObject* - closing it is a real Py_DECREF), or unknown (loaded from memory, or
  PyStackRef_FromPyObjectNew of an object whose deferred bit is only known at run time).
- `resolve_known_tags`: drop the closes of known-borrowed refs, and dups of them (a borrowed ref dup'd is itself).
  Each dropped close is also one fewer frame-observing op for the next pass.
- `drop_dead_frame_stores`: frame->stackpointer / frame->instr_ptr only matter where something can look at the frame -
  a call (Python code, a GC, a traceback) or a return. Within a block, a store overwritten by a later one with nothing
  observing in between is dead. The eager baseline syncs the stackpointer after every instruction; this leaves only the
  syncs that precede a call or end a block.
- `sink_frame_stores`: the same across blocks, and after the other ops are expanded (docs/69). A store is held back
  until something that can look at the frame is reached, and made there - so a path of guards and inline fast paths,
  each its own block, stores the stackpointer once before its call instead of once at every block's end; a store
  only a cold path needs (a decref's deallocation, a guard's miss) moves onto that path. `expand_frame_stores` then
  makes plain stores of what is left.
"""
import typing as ta

from ..mir.nodes import Add
from ..mir.nodes import Block
from ..mir.nodes import Call
from ..mir.nodes import Const
from ..mir.nodes import Copy
from ..mir.nodes import Function
from ..mir.nodes import Inst
from ..mir.nodes import Jmp
from ..mir.nodes import Jnz
from ..mir.nodes import Load
from ..mir.nodes import Macro
from ..mir.nodes import Or
from ..mir.nodes import Phi
from ..mir.nodes import Ret
from ..mir.nodes import Store
from ..mir.nodes import Temp
from ..mir.nodes import Ty
from ..mir.nodes import Value
from ..utils.enum import Enum
from .layout import object_layout
from .ops import SetInstrPtr
from .ops import SetStackTop
from .ops import SrBorrow
from .ops import SrClose
from .ops import SrDup
from .ops import SrSteal
from .ops import SrTryNewCompareStrong
from .ops import SrXClose


##


class Tag(Enum):
    TAGGED = 'tagged'      # low bit known set: closing is a no-op
    UNTAGGED = 'untagged'  # low bit known clear: an owned object pointer
    UNKNOWN = 'unknown'


def definitions(fn: Function) -> dict[Temp, Inst]:
    out: dict[Temp, Inst] = {}
    for blk in fn.blocks:
        for inst in blk.insts:
            d = inst.dst
            if d is not None:
                out[d] = inst
    return out


def tag_states(fn: Function) -> dict[Temp, Tag]:
    """Every temp whose stackref tag bit is statically known. Temps are single-definition (FunctionBuilder.tmp)."""

    defs = definitions(fn)
    memo: dict[Temp, Tag] = {}

    for d in defs:
        if d in memo:
            continue
        chain: list[Temp] = []
        v: Value = d
        while True:
            if isinstance(v, Const):
                t = Tag.TAGGED if v.value & 1 else Tag.UNTAGGED
                break
            if not isinstance(v, Temp) or len(chain) > 64:
                t = Tag.UNKNOWN
                break
            if v in memo:
                t = memo[v]
                break
            chain.append(v)
            inst = defs.get(v)
            if isinstance(inst, SrBorrow):
                t = Tag.TAGGED
                break
            if isinstance(inst, (SrSteal, SrTryNewCompareStrong)):
                t = Tag.UNTAGGED  # the object pointer itself, never tagged (0 on a strong try's miss - never closed)
                break
            if isinstance(inst, SrDup):
                v = inst.args[0]  # PyStackRef_DUP returns the same bits
            elif isinstance(inst, Copy):
                v = inst.src
            elif isinstance(inst, Or) and isinstance(inst.rhs, Const) and inst.rhs.value & 1:
                t = Tag.TAGGED
                break
            else:
                t = Tag.UNKNOWN
                break
        for node in chain:
            memo[node] = t
    return {t: s for t, s in memo.items() if s is not Tag.UNKNOWN}


def resolve_known_tags(fn: Function) -> int:
    """Drop closes of known-borrowed refs; turn dups of them into copies. Returns the number of ops removed."""

    tags = tag_states(fn)

    def tagged(v: Value) -> bool:
        if isinstance(v, Const):
            return bool(v.value & 1)
        return isinstance(v, Temp) and tags.get(v) is Tag.TAGGED

    removed = 0
    arena = fn.arena
    for blk in fn.blocks:
        out: list[Inst] = []
        for inst in blk.insts:
            if isinstance(inst, (SrClose, SrXClose)) and tagged(inst.args[0]):
                removed += 1
                continue
            if isinstance(inst, SrDup) and tagged(inst.args[0]) and inst.dst is not None:
                out.append(arena.alloc(Copy, inst.dst, Ty.L, inst.args[0]))
                removed += 1
                continue
            out.append(inst)
        blk.insts = out
    return removed


def observes_frame(inst: Inst) -> bool:
    if isinstance(inst, Call):
        return True
    if isinstance(inst, Macro):
        return inst.observes_frame
    return False


def drop_dead_frame_stores(fn: Function) -> int:
    """Remove stackpointer / instr_ptr stores overwritten later in the block with no observer in between."""

    removed = 0
    for blk in fn.blocks:
        later: set[type] = set()
        kept: list[Inst] = []
        for inst in reversed(blk.insts):
            if isinstance(inst, (SetStackTop, SetInstrPtr)):
                if type(inst) in later:
                    removed += 1
                    continue
                later.add(type(inst))
            elif observes_frame(inst):
                later.clear()
            kept.append(inst)
        kept.reverse()
        blk.insts = kept
    return removed


_FrameField = tuple[type, Value]            # which field of which frame: (SetStackTop | SetInstrPtr, the frame)
_FieldState = tuple[bool, tuple[Value, ...]]  # (held back and still to be stored?, the op's operands)
_FrameState = dict[_FrameField, _FieldState]


def sink_frame_stores(fn: Function) -> int:
    """
    Hold each frame->stackpointer / frame->instr_ptr store back until something can look at the frame, across blocks
    (docs/69). Returns how many stores it removed, net of those it put back.

    Run on the function with every other runtime op expanded (pipeline.legalize): a stackref's close is then its
    inline refcount arithmetic and, on a cold path of its own, the call that deallocates - and only that call can
    look.

    What can look: a call (Python code, a collection - another thread's too, which stops this one only inside a
    call - a traceback), a return (the runtime tears the frame down, or hands it to the interpreter, by what these
    two fields say), and a plain load of the field. Nothing else can: between two of those the fields are this
    function's private business. So a store need only be *made* immediately before the next observer on each path,
    and a later store to the same field on the way replaces it unmade.

    Forward, per (field, frame), a block's state is: nothing known; "the field holds V" (a second store of V is
    dropped); or "V is to be stored" (held back). A call makes what is held back. If it was handed the frame, or an
    address in it, it may have written the fields itself - the call helpers move the caller's stackpointer - and
    nothing is known after it; any other call leaves them holding what was made (nothing reaches a running frame's
    stackpointer or instr_ptr but through the frame: rt's helpers write them only in a frame they are passed). A
    plain store to the field (RERAISE's instr_ptr) replaces what was held back. Where paths meet, a value every
    predecessor agrees on carries on - held back if any of them holds it back - and a value they do not agree on is
    made on the edges that hold it: at the end of the predecessor when all its successors want that, else in a block
    of its own on that edge (cold, as the edge's target is: a guard's miss is the usual one). Back-edges are met by
    iterating to a fixed point, from the optimistic start.

    Never worse than the eager form on any path: a store is made at most once between two observers, where the eager
    form made one at every block's end.
    """

    lay = object_layout()
    field_of_offset = {lay.frame_stackpointer_offset: SetStackTop, lay.frame_instr_ptr_offset: SetInstrPtr}
    # the address temps of plain accesses to the two fields: t = frame + offset
    raw: dict[Temp, _FrameField] = {}
    frames: set[Value] = set()
    for blk in fn.blocks:
        for inst in blk.insts:
            if isinstance(inst, (SetStackTop, SetInstrPtr)):
                frames.add(inst.args[0])
    if not frames:
        return 0
    # ... and every temp that is a frame or an address in one: frame + k, and copies and phis of those
    within: dict[Value, Value] = {f: f for f in frames}
    grew = True
    while grew:
        grew = False
        for blk in fn.blocks:
            for inst in blk.insts:
                if isinstance(inst, Add):
                    dst = inst.dst
                    if dst not in within and inst.lhs in within and isinstance(inst.rhs, Const):
                        within[dst] = within[inst.lhs]
                        if inst.lhs in frames and inst.rhs.value in field_of_offset:
                            raw[dst] = (field_of_offset[inst.rhs.value], inst.lhs)
                        grew = True
                elif isinstance(inst, Copy):
                    dst = inst.dst
                    if dst not in within and inst.src in within:
                        within[dst] = within[inst.src]
                        grew = True
                elif isinstance(inst, Phi):
                    dst = inst.dst
                    if dst not in within:
                        for _, pv in inst.incoming:
                            if pv in within:
                                within[dst] = within[pv]
                                grew = True
                                break

    def step(inst: Inst, state: _FrameState, out: list[Inst] | None) -> None:
        # one instruction's effect on the state; with `out`, also the rewritten instruction stream
        if isinstance(inst, Macro):
            if isinstance(inst, (SetStackTop, SetInstrPtr)):
                key = (type(inst), inst.args[0])
                if state.get(key) != (False, inst.args):
                    state[key] = (True, inst.args)
                return  # (never emitted here: made at an observer, or dropped)
            if inst.observes_frame:  # (a runtime op not yet expanded: it may do anything a call may)
                if state:
                    if out is not None:
                        for key, (held, args) in state.items():
                            if held:
                                out.append(key[0](None, args))
                    state.clear()
        elif isinstance(inst, Call):
            if state:
                if out is not None:
                    for key, (held, args) in state.items():
                        if held:
                            out.append(key[0](None, args))
                handed: set[Value] = set()
                for a in inst.args:
                    if a.val in within:
                        handed.add(within[a.val])
                if inst.fn in within:
                    handed.add(within[inst.fn])
                for key in list(state):
                    if key[1] in handed:
                        del state[key]
                    else:
                        state[key] = (False, state[key][1])
        elif isinstance(inst, Store):
            if state and isinstance(inst.addr, Temp) and inst.addr in raw:
                state.pop(raw[inst.addr], None)
        elif isinstance(inst, Load):
            if state and isinstance(inst.addr, Temp) and inst.addr in raw:
                key = raw[inst.addr]
                if key in state and state[key][0]:
                    if out is not None:
                        out.append(key[0](None, state[key][1]))
                    state[key] = (False, state[key][1])
        if out is not None:
            out.append(inst)

    def leave(blk: Block, state: _FrameState, out: list[Inst] | None) -> None:
        if isinstance(blk.term, Ret) or blk.term is None:
            if out is not None:
                out.extend(key[0](None, args) for key, (held, args) in state.items() if held)
            state.clear()

    def meet(states: list[_FrameState]) -> _FrameState:
        first, rest = states[0], states[1:]
        met: _FrameState = {}
        for key, (held, args) in first.items():
            if all(key in o and o[key][1] == args for o in rest):
                met[key] = (held or any(o[key][0] for o in rest), args)
        return met

    by_label = {b.label: b for b in fn.blocks}
    preds: dict[str, list[str]] = {b.label: [] for b in fn.blocks}
    for b in fn.blocks:
        for succ in dict.fromkeys(_successors(b)):
            if succ in preds:
                preds[succ].append(b.label)
    entry = fn.blocks[0].label
    # reverse postorder from the entry (what is not reached keeps its eager stores, minus nothing)
    order: list[str] = []
    seen = {entry}
    stack: list[tuple[str, ta.Iterator[str]]] = [(entry, iter(_successors(by_label[entry])))]
    while stack:
        label, rest = stack[-1]
        for succ in rest:
            if succ in by_label and succ not in seen:
                seen.add(succ)
                stack.append((succ, iter(_successors(by_label[succ]))))
                break
        else:
            order.append(label)
            stack.pop()
    order.reverse()

    exits: dict[str, _FrameState] = {}
    enters: dict[str, _FrameState] = {}
    changed = True
    while changed:
        changed = False
        for label in order:
            known = [exits[p] for p in preds[label] if p in exits]
            state: _FrameState = {} if label == entry or not known else meet(known)
            if enters.get(label) != state or label not in exits:
                enters[label] = dict(state)
                blk = by_label[label]
                for inst in blk.insts:
                    step(inst, state, None)
                leave(blk, state, None)
                if exits.get(label) != state:
                    exits[label] = state
                    changed = True

    before = sum(isinstance(i, (SetStackTop, SetInstrPtr)) for b in fn.blocks for i in b.insts)
    edge_blocks: list[tuple[str, Block]] = []  # (after which block, the new block)
    renamed: dict[tuple[str, str], str] = {}   # (pred, succ) -> the block now between them
    n = 0
    for label in order:
        blk = by_label[label]
        state = dict(enters[label])
        out: list[Inst] = []
        for inst in blk.insts:
            step(inst, state, out)
        leave(blk, state, out)
        term = blk.term
        succs = [s for s in dict.fromkeys(_successors(blk)) if s in enters]
        # what each edge must make: held back here, and not held back (as the same value) where the edge goes
        owed = {
            s: [key[0](None, args) for key, (held, args) in state.items()
                if held and enters[s].get(key) != (True, args)]
            for s in succs
        }
        if succs and all(owed[s] for s in succs) and all(owed[s] == owed[succs[0]] for s in succs):
            out.extend(owed[succs[0]])
        else:
            for s in succs:
                if not owed[s]:
                    continue
                if len(succs) == 1:
                    out.extend(owed[s])
                    continue
                n += 1
                ar = fn.arena
                via = ar.alloc(
                    Block, f'{label}.fs{n}', list(owed[s]), ar.alloc(Jmp, s), cold=by_label[s].cold or blk.cold,
                )
                edge_blocks.append((s, via))
                renamed[(label, s)] = via.label
                if not isinstance(term, Jnz):
                    raise TypeError(term)
                term = blk.term = ar.alloc(
                    Jnz,
                    term.cond,
                    via.label if term.if_true == s else term.if_true,
                    via.label if term.if_false == s else term.if_false,
                )
        blk.insts = out
    if edge_blocks:
        ar = fn.arena
        # an edge's block sits just before its target (layout only), and the target's phis name it as their source
        placed: list[Block] = []
        for blk in fn.blocks:
            placed.extend(via for target, via in edge_blocks if target == blk.label)
            placed.append(blk)
        fn.blocks[:] = placed
        for (pred, succ), via_label in renamed.items():
            blk = by_label[succ]
            blk.insts = [
                ar.alloc(Phi, i.dst, i.ty, tuple((via_label if src == pred else src, v) for src, v in i.incoming))
                if isinstance(i, Phi) else i
                for i in blk.insts
            ]
    after = sum(isinstance(i, (SetStackTop, SetInstrPtr)) for b in fn.blocks for i in b.insts)
    return before - after


def expand_frame_stores(fn: Function) -> None:
    """SetStackTop / SetInstrPtr as the plain stores they are (the expansion `expand` was asked to leave, in place)."""

    lay = object_layout()
    ar = fn.arena
    n = 0
    for blk in fn.blocks:
        if not any(isinstance(i, (SetStackTop, SetInstrPtr)) for i in blk.insts):
            continue
        out: list[Inst] = []
        for inst in blk.insts:
            if isinstance(inst, SetStackTop):
                frame, depth = inst.args
                if not isinstance(depth, Const):
                    raise TypeError('SetStackTop depth must be a constant')
                value: Value = ar.alloc(Const, lay.frame_localsplus_offset + depth.value * lay.stackref_size)
                base, field = frame, lay.frame_stackpointer_offset
            elif isinstance(inst, SetInstrPtr):
                frame, base, value = inst.args
                if not isinstance(value, Const):
                    raise TypeError('SetInstrPtr offset must be a constant')
                field = lay.frame_instr_ptr_offset
            else:
                out.append(inst)
                continue
            n += 2
            top, addr = ar.alloc(Temp, f'fs{n - 1}'), ar.alloc(Temp, f'fs{n}')
            out.append(ar.alloc(Add, top, Ty.L, base, value))
            out.append(ar.alloc(Add, addr, Ty.L, frame, ar.alloc(Const, field)))
            out.append(ar.alloc(Store, Ty.L, top, addr))
        blk.insts = out


def forward_frame_slots(fn: Function) -> int:
    """
    Forward a value stored to a frame slot to later loads of that slot in the same block, so what is known about the
    value (its stackref tag, above all) survives the eager lowering's store-then-reload between instructions. A load
    becomes a Copy of the stored value. QBE forwards these too, for the machine code; this is for the passes.

    Slots are addressed as base + constant: the frame's localsplus (fn.meta['localsplus']) or a private scratch frame
    (fn.meta['private_bases'], an inline body's - nothing outside this function can reach it). What can change a slot
    between the store and the load, and so ends a fact:
      - a store to the same slot (the new value replaces the fact);
      - for a *local* (index < nlocalsplus): any op that may run arbitrary code - Python can write a caller's locals
        through frame.f_locals (PEP 667) - i.e. a call or a frame-observing runtime op;
      - for any frame slot: a call handed the frame, localsplus, or a slot address (a helper may write the window -
        unpack, the call helpers). Operand-stack slots are otherwise written only by this function's own code. A call
        the lowering declares a writer of locals only (fn.meta['writes_locals_only'], by its `fn` temp: the deferred
        locals' write-back, docs/58) ends the facts of locals alone, handed localsplus or not.

    A fact reaches a block from its only predecessor, when that one is already processed (the eager lowering splits a
    continuation block after every may-error call, which would otherwise end every fact at each of them). And at the
    joins the lowering names (fn.meta['forward_joins'], by label), from all of them, where they agree: a write-back
    that is only sometimes needed is a diamond between an operand's store and the op that reloads it (docs/58).
    Temps are single-definition, and a fact is only ever about a temp defined on the way, so one that every
    predecessor holds is true however the block was reached - never around a back-edge, whose source is not yet
    processed. (Not at every join: a forwarded value is one more kept in a register across whatever the arms call,
    and over all of them that cost more than the reloads it saved - fannkuch ran 4% more generated instructions.)
    """

    lp = fn.meta.get('localsplus')
    nlocals = fn.meta.get('nlocalsplus')
    if not isinstance(lp, Temp) or not isinstance(nlocals, int):
        return 0
    private = {b for b in fn.meta.get('private_bases', ()) if isinstance(b, Temp)}
    frame = next((p.temp for p in fn.params if p.temp.name == 'frame'), None)

    # address temps: t = base + k (base a tracked base), across the whole function (temps are single-definition)
    addr: dict[Temp, tuple[Temp, int]] = {}
    for blk in fn.blocks:
        for inst in blk.insts:
            if isinstance(inst, Add) and isinstance(inst.lhs, Temp) and isinstance(inst.rhs, Const):
                if inst.lhs == lp or inst.lhs in private:
                    addr[inst.dst] = (inst.lhs, inst.rhs.value)

    def frame_handed_over(args: ta.Iterable[Value]) -> bool:
        return any(
            isinstance(a, Temp) and (a in (lp, frame) or (a in addr and addr[a][0] == lp))
            for a in args
        )

    locals_only = fn.meta.get('writes_locals_only', ())
    joins = fn.meta.get('forward_joins', ())

    preds: dict[str, list[str]] = {b.label: [] for b in fn.blocks}
    for b in fn.blocks:
        for succ in _successors(b):
            preds.setdefault(succ, []).append(b.label)
    exit_facts: dict[str, dict[tuple[Temp, int], Value]] = {}

    forwarded = 0
    for blk in fn.blocks:
        ps = preds.get(blk.label, [])
        known: dict[tuple[Temp, int], Value] = {}
        if ps and (len(ps) == 1 or blk.label in joins) and all(p in exit_facts for p in ps):
            known = dict(exit_facts[ps[0]])
            for p in ps[1:]:
                if not known:
                    break
                other = exit_facts[p]
                known = {k: v for k, v in known.items() if other.get(k) == v}
        out: list[Inst] = []
        for inst in blk.insts:
            if isinstance(inst, Store) and isinstance(inst.addr, Temp) and inst.addr in addr and inst.ty is Ty.L:
                known[addr[inst.addr]] = inst.val
            elif isinstance(inst, Store) and isinstance(inst.addr, Temp) and inst.addr in addr:
                known.pop(addr[inst.addr], None)
            elif (
                    isinstance(inst, Load) and inst.op is None and inst.ty is Ty.L and
                    isinstance(inst.addr, Temp) and addr.get(inst.addr) in known
            ):
                out.append(fn.arena.alloc(Copy, inst.dst, Ty.L, known[addr[inst.addr]]))
                forwarded += 1
                continue
            elif isinstance(inst, Call) or (isinstance(inst, Macro) and inst.observes_frame):
                args = [a.val for a in inst.args] if isinstance(inst, Call) else list(inst.args)
                if isinstance(inst, Call) and inst.fn not in locals_only and frame_handed_over([*args, inst.fn]):
                    known = {k: v for k, v in known.items() if k[0] != lp}
                else:
                    # arbitrary code can rebind a local through f_locals; operand-stack and private slots are safe
                    known = {k: v for k, v in known.items() if k[0] != lp or k[1] // 8 >= nlocals}
            out.append(inst)
        blk.insts = out
        exit_facts[blk.label] = known
    return forwarded


def _successors(blk: ta.Any) -> tuple[str, ...]:
    t = blk.term
    if isinstance(t, Jmp):
        return (t.target,)
    if isinstance(t, Jnz):
        return (t.if_true, t.if_false)
    return ()


def run_passes(fn: Function) -> dict[str, int]:
    """The runtime-op passes, in order. Returns per-pass change counts (observability / tests)."""

    stats: dict[str, int] = {}
    stats['forward_frame_slots'] = forward_frame_slots(fn)
    stats['resolve_known_tags'] = resolve_known_tags(fn)
    stats['drop_dead_frame_stores'] = drop_dead_frame_stores(fn)
    return stats
