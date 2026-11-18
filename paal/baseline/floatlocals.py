"""
Deferred float locals (docs/48): a float local the optimizing tier keeps as a machine double, written to its frame slot
only when something could look at the frame.

`dx = x1 - x2` boxes a new float into the frame on every iteration, and each later `dx` reads it back out: a type
check and a load. When every store to `dx` comes straight from a specialized float op, the store can instead put the
double in a per-invocation home and set the local's runtime "deferred" flag; the frame slot keeps its old, stale box.
Reads later in the same block take the double directly. The frame is brought up to date - box, store, close the stale
box, clear the flag - wherever it could be observed:

- before any op that can run arbitrary Python (a call, a generic op): its code may inspect this frame;
- on every deopt and on the frame exit with an exception: the interpreter, a traceback, a debugger see it;
- before the back-edge's pending work (a signal handler is handed the frame) and FOR_ITER's generic `__next__`;
- at the end of a block, for a deferred local the rest of the code may read (live-out).

A deferred local that is dead at the end of its block - the next thing that touches it, on every path, is a store - is
left deferred: that is the case worth having, an iteration's temporary that is never boxed at all. Its flag stays set,
so every later flush point still writes it back first; a read can never see the stale slot, because a dead local is
not read before it is stored again.

Fail-closed: a local is a candidate only if every instruction touching it is a plain LOAD_FAST read or a STORE_FAST,
and only in a function with no exception handlers (whose implicit edges the liveness would need) that is not a
generator.

Int locals the same way (docs/58): `pos = pos + n`, `i += 1`, `count = 0` keep a compact int - the machine value
the specialized int ops already pass between themselves, |v| < 2**30 - in the same kind of home, under the same rules.
A local is of one kind for the whole function: a float if any store to it is fed by a float op or constant (as it
always was - `t = 0` followed by `t += x` is a float local with one ordinary store), else an int if fed by an int
op or a small int. What an int saves is its own shape of the same cost: no box per store (an allocation above 256,
a call below it), no type and size check per read.

An int local never changes which object a name is bound to, as far as the program can tell: its feeds are the
specialized int ops, whose result is a new object in the interpreter too (or one of the cached small ints, which is
what boxing its value gives back), and constants within that cache. Not a copy - after `j = i` the interpreter's
`j is i` holds, and two homes boxed apart would be two objects - and not a larger constant, which is one object
every time the code runs. (Float locals do keep both, and can be told apart that way: CAVEATS.md.)
"""
import dataclasses as dc
import typing as ta

from ..bytecode.decoding import DecodedCode
from ..bytecode.decoding import DecodedInstr


##


# reads of one local, or two (the fused forms' nibbles)
_READS: frozenset[str] = frozenset({
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
})
_PAIR_READS: frozenset[str] = frozenset({
    'LOAD_FAST_LOAD_FAST',
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
})

# every other op whose oparg names a localsplus slot: touching a candidate this way disqualifies it
_OTHER_ONE: frozenset[str] = frozenset({
    'LOAD_FAST_CHECK',
    'LOAD_FAST_AND_CLEAR',
    'DELETE_FAST',
    'MAKE_CELL',
    'LOAD_DEREF',
    'STORE_DEREF',
    'DELETE_DEREF',
    'LOAD_FROM_DICT_OR_DEREF',
    'LOAD_CLOSURE',
})
_OTHER_PAIR: frozenset[str] = frozenset({
    'STORE_FAST_LOAD_FAST',
    'STORE_FAST_STORE_FAST',
})

# CO_GENERATOR | CO_COROUTINE | CO_ITERABLE_COROUTINE | CO_ASYNC_GENERATOR: a suspended frame outlives a block
_GENERATOR_FLAGS = 0x20 | 0x80 | 0x100 | 0x200


# the specialized int ops whose result the lowering forwards as a raw compact int (_reg_specialized_binop)
INT_FEEDS: frozenset[str] = frozenset({'int:add', 'int:sub', 'int:mul'})


@dc.dataclass(frozen=True)
class FloatLocalsPlan:
    # the localsplus indices kept deferred: as doubles, or - those in `ints` - as compact ints
    locals: frozenset[int]
    # per block label: the candidates live at its end (read on some path before being stored again)
    live_out: ta.Mapping[str, frozenset[int]]
    # the subset of `locals` whose home holds a compact int (docs/58)
    ints: frozenset[int] = frozenset()

    @property
    def floats(self) -> frozenset[int]:
        return self.locals - self.ints


def small_int_range() -> range:
    """The interpreter's cached small ints (-5 .. 256 in this CPython), from the runtime's layout."""

    from ..cpy.layout import object_layout  # noqa: PLC0415  (the runtime extension: kept out of import time)

    lay = object_layout()
    return range(-lay.small_int_neg_count, lay.small_int_pos_count)


def int_const(value: object, small_ints: range) -> bool:
    """
    A constant an int local can be fed: exactly an int (no bool) among the cached small ints - boxing its value
    gives the constant's own object back.
    """

    return type(value) is int and value in small_ints


def pair_slots(oparg: int) -> tuple[int, int]:
    return (oparg >> 4, oparg & 0xF)


def touched(instr: DecodedInstr) -> tuple[int, ...]:
    """The localsplus slots an instruction reads or writes by its oparg."""

    name = instr.opinfo.name
    if name in _READS or name == 'STORE_FAST' or name in _OTHER_ONE:
        return (instr.oparg,)
    if name in _PAIR_READS or name in _OTHER_PAIR:
        return pair_slots(instr.oparg)
    return ()


def analyze_float_locals(
        decoded: DecodedCode,
        specialize: ta.Mapping[int, str] | None,
        *,
        co_flags: int,
        nlocals: int,
        cell_slots: ta.Container[int],
        consts: tuple[object, ...] | None = None,
        exclude: ta.Container[int] = (),
        small_ints: range | None = None,
) -> FloatLocalsPlan | None:
    # `small_ints`: the interpreter's cached small ints (the constants an int local can be fed) - None keeps int
    # locals out, floats only
    if not specialize or co_flags & _GENERATOR_FLAGS:
        return None
    if any(instr.handler is not None for instr in decoded.instrs):
        return None

    # a candidate has a store fed by a float op or a float constant - or by a read of another candidate (`zr = tr`) -
    # and is touched only by plain reads and STORE_FAST. Which of its stores keep it as a double is decided per point
    # by the lowering (its homes analysis): any other store is an ordinary one, and the frame holds the value again.
    fed: set[int] = set()
    int_fed: set[int] = set()
    copies: list[tuple[int, int]] = []  # (stored local, local read) for `a = b`
    bad: set[int] = set()
    for block in decoded.blocks:
        for k, instr in enumerate(block.instrs):
            name = instr.opinfo.name
            if name == 'STORE_FAST':
                prev = block.instrs[k - 1] if k > 0 else None
                pname = prev.opinfo.name if prev is not None else ''
                spec = (specialize.get(prev.offset) or '') if prev is not None and pname == 'BINARY_OP' else ''
                if prev is None:
                    continue
                if spec.startswith(('float:', 'floatmix:')) or (
                        pname == 'LOAD_CONST' and consts is not None and type(consts[prev.oparg]) is float):
                    fed.add(instr.oparg)
                elif small_ints is not None and (
                        spec in INT_FEEDS or pname == 'LOAD_SMALL_INT' or (
                            pname == 'LOAD_CONST' and consts is not None and
                            int_const(consts[prev.oparg], small_ints))):
                    int_fed.add(instr.oparg)
                elif pname in _READS:
                    copies.append((instr.oparg, prev.oparg))
            elif name in _OTHER_ONE or name in _OTHER_PAIR:
                bad.update(touched(instr))
    # one kind per local: a float where any store is fed as one - a copy of a float local is such a feed, where the
    # copy has no kind of its own (an int local is never fed by a copy: see the module docstring)
    int_fed -= fed
    grew = True
    while grew:
        grew = False
        for dst, src in copies:
            if src in fed and dst not in fed and dst not in int_fed:
                fed.add(dst)
                grew = True

    cands = frozenset(
        local for local in (fed | int_fed) - bad
        if local < min(nlocals, 64) and local not in cell_slots and local not in exclude  # (one bit each in a word)
    )
    if not cands:
        return None

    # backward liveness over the bytecode CFG, for the candidates only
    use: dict[str, set[int]] = {}
    defs: dict[str, set[int]] = {}
    for block in decoded.blocks:
        u: set[int] = set()
        d: set[int] = set()
        for instr in block.instrs:
            name = instr.opinfo.name
            if name in _READS or name in _PAIR_READS:
                u.update(s for s in touched(instr) if s in cands and s not in d)
            elif name == 'STORE_FAST' and instr.oparg in cands:
                d.add(instr.oparg)
        use[block.label] = u
        defs[block.label] = d

    live_in: dict[str, frozenset[int]] = {b.label: frozenset() for b in decoded.blocks}
    live_out: dict[str, frozenset[int]] = {b.label: frozenset() for b in decoded.blocks}
    changed = True
    while changed:
        changed = False
        for block in reversed(decoded.blocks):
            out = frozenset().union(*(live_in.get(s, frozenset()) for s in block.successors))
            inn = frozenset(use[block.label] | (out - defs[block.label]))
            if out != live_out[block.label] or inn != live_in[block.label]:
                live_out[block.label] = out
                live_in[block.label] = inn
                changed = True

    return FloatLocalsPlan(locals=cands, live_out=live_out, ints=cands & int_fed)
