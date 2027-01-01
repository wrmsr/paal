"""
A site: one instruction of an adaptive family, lowered the way ceval runs it.

ceval dispatches on the opcode it finds - the family's head, or whichever specialized member the specializer has put
in its place - and a specialized member starts with guards that send it back to the head when they fail. Unrolled:

        op = the opcode at this instruction, now            (the running thread's own copy of the bytecode)
        if op == FORM:                                      (for each form compiled in - see paal.rote.snapshot)
            the form's micro-ops, guards first              a guard that fails goes to `miss`
            goto done
        elif op != HEAD: goto generic                       some other member: its fast path is not compiled in
    miss:                                                   (cold) the head, as ceval's adaptive instruction:
        if the counter has run out: EXIT TO CEVAL           ... where ceval would call the specializer. It will.
        else: advance the counter
    generic:
        the instruction, unspecialized                      (the baseline's lowering of it)
    done:

A form's micro-ops are emitters (paal.rote.uops), one per micro-op of the instruction's definition, run in the
definition's order with the cache entries the definition gives each (paal.rote.dsl). What they emit reads the inline
cache where it is, when the code runs: nothing the interpreter learned is baked in but which members to expect.

The exit is how the interpreter stays the one that specializes: the frame is handed to it at this instruction, it runs
its adaptive instruction - the specializer, then the rewritten instruction - and the rest of the call. So an exit costs
the rest of the call its native code, where the interpreter's own visit to its specializer costs it next to nothing;
and ceval comes back to an instruction it can do nothing with every time its counter runs out. Exits are rationed
(paal.rote.stubs, `_ran_out`): the first one a thread's copy of the bytecode asks for at a site is free - the
instruction has never been tried there - and after it a site has EXIT_BUDGET of them. With none left it puts the
thread's counter back at its longest backoff, as a specialization that failed would, and runs unspecialized; one
exit more comes back every PATIENCE times that happens. No site is ever given up on - its operands may change next
week - and none can cost much.

An exit is also when the engine has reason to look at the function again (paal.rote.engine): the interpreter is about
to rewrite an instruction. The code asks for the look itself, there and where it meets a specialized form it could
have had a fast path for and has none: it arms the runtime's recompile counter, LOOK_AFTER native entries from now.
Nothing else arms it - a function that has settled counts nothing as it is entered, which under threads is a store
to memory they all share.

The rationing and the asking are the same at every site, and are not emitted at every site: they are two small
functions compiled once (paal.rote.stubs), which a site calls with the addresses of its counter and its cells.

What an emitter may do, and in what order, is Site's contract - see its methods.
"""
import ctypes as ct
import typing as ta

from .. import _rt
from ..bytecode.decoding import DecodedInstr
from ..mir.nodes import Temp
from ..mir.nodes import Ty
from ..mir.nodes import Value
from ..utils import check
from . import dsl
from .host import Host
from .lowering import Env
from .stubs import ASKS
from .stubs import BACKOFF_BITS
from .stubs import EXIT_BUDGET
from .stubs import PATIENCE
from .stubs import UNREACHABLE_BACKOFF
from .stubs import Stubs


##


MAX_FORMS = 2  # the specialized forms a site gets fast paths for, of those the snapshot saw there

CODEUNIT = 2  # bytes: an instruction's opcode and oparg, or one cache entry


class SiteCounts(ta.NamedTuple):
    exits: int
    patience: int


class Cells:
    """
    What one compile's code counts in - memory of its own beside the code, alive as long as it: for each site a byte
    of exits left and a byte of patience (paal.rote.stubs), one byte of the looks its sites may still ask for, and
    the sets of opcodes they ask about. The code's threads count in them unsynchronized: a count lost is an exit more
    or fewer. `prev`: the cells of the compile this one replaces - a site's exits and patience are the site's, not a
    compile's (or a site whose operands keep changing would be compiled again every time they did).
    """

    def __init__(self, capacity: int, prev: Cells | None = None) -> None:
        super().__init__()

        n = self._capacity = max(capacity, 1)
        self._buf = (ct.c_ubyte * (2 * n + 1))(*([EXIT_BUDGET] * n + [PATIENCE] * n + [ASKS]))
        self._sites: dict[int, int] = {}  # {a site's bytecode offset: its index}
        self._sets: dict[int, ta.Any] = {}  # {a set of opcodes, as bits: its four words}
        if prev is not None:
            for offset, counts in prev.counts().items():
                k = self._site(offset)
                self._buf[k] = counts.exits
                self._buf[n + k] = counts.patience

    def _site(self, offset: int) -> int:
        n = self._sites.get(offset)
        if n is None:
            if len(self._sites) >= self._capacity:
                raise RuntimeError('more sites than the code has instructions')
            n = self._sites[offset] = len(self._sites)

        return n

    def exits(self, offset: int) -> int:
        """The address of the byte of exits left to the site at `offset`."""

        return ct.addressof(self._buf) + self._site(offset)

    def patience(self, offset: int) -> int:
        """... of its patience."""

        return ct.addressof(self._buf) + self._capacity + self._site(offset)

    @property
    def asks(self) -> int:
        """The address of the byte of looks the sites may still ask for."""

        return ct.addressof(self._buf) + 2 * self._capacity

    def opcode_set(self, opcodes: ta.Iterable[int]) -> int:
        """The address of a set of opcodes: 256 bits, four 64-bit words - bit (op & 63) of word (op >> 6)."""

        bits = 0
        for op in opcodes:
            bits |= 1 << op
        words = self._sets.get(bits)
        if words is None:
            words = self._sets[bits] = (ct.c_uint64 * 4)(*((bits >> (64 * k)) & (2 ** 64 - 1) for k in range(4)))
        return ct.addressof(words)

    def counts(self) -> dict[int, SiteCounts]:
        """{a site's offset: its counts as they are now}."""

        n = self._capacity
        return {off: SiteCounts(self._buf[k], self._buf[n + k]) for off, k in self._sites.items()}

    def exits_left(self) -> dict[int, int]:
        """{a site's offset: the exits it has left} (diagnostics, tests)."""

        return {off: c.exits for off, c in self.counts().items()}


# a micro-op's emitter: (the site, each of the micro-op's cache entries by its name, read live) -> nothing
UopEmitter: ta.TypeAlias = ta.Callable[..., None]


class Site:
    """
    One specialized instruction being lowered: its operands, its live inline cache, its ways out.

    The operand stack is symbolic while the micro-ops run: `peek`/`pop`/`push`/`poke` move values (temps) and nothing
    is written to the frame until `settle` - which stores what changed, sets the frame's stack pointer to the new
    depth and only then closes what the micro-ops gave up (`close`), a close being able to run anything. So:

    - guards first: `exit_if` / `exit_unless` are for before anything has happened. On a miss the instruction runs
      generically, from the frame as the instruction found it.
    - `sync()` before a call that can run Python or raise, while the inputs are still as they were in the frame;
    - `settle()` before an error check that comes after inputs were given up; `error_if_null` after it.
    """

    def __init__(self, lo: Host, instr: DecodedInstr, form: dsl.Form, miss: str) -> None:
        super().__init__()

        self.lo = lo
        self.b = lo.b
        self.instr = instr
        self.form = form
        self.oparg = instr.oparg

        self._miss = miss
        self._depth0 = instr.stack_depth
        self.depth = instr.stack_depth
        self._vals: dict[int, Value] = {}
        self._dirty: set[int] = set()
        self._closes: list[Value] = []
        self._xcloses: list[Value] = []
        self._on_settled: list[ta.Callable[[], None]] = []
        self._committed = False
        self.call_before: Temp | None = None

    # the live inline cache

    def cache(self, operand: dsl.CacheOperand) -> Temp:
        """A cache entry of this instruction, read now: 16 or 32 bits zero-extended, or a 64-bit word."""

        addr = self.b.add(self.lo.bytecode, self.instr.offset + CODEUNIT * operand.unit)
        if operand.size == 1:
            return self.b.load(addr, ty=Ty.L, op='loaduh')
        if operand.size == 2:
            return self.b.load(addr, ty=Ty.L, op='loaduw')
        if operand.size == 4:
            return self.b.load(addr, ty=Ty.L)
        raise ValueError(f'cache entry of {operand.size} units: {operand.name}')

    # the operand stack, symbolically

    def _slot(self, pos: int) -> Temp:
        return self.lo.stack_slot(pos)

    def slot_addr(self, n: int = 0) -> Temp:
        """The address of the frame slot of the nth item from the top (0: the top) - for a helper that reads there."""

        return self._slot(self.depth - 1 - n)

    def peek(self, n: int = 0) -> Value:
        """The nth item from the top of the stack (0: the top), a stackref."""

        pos = self.depth - 1 - n
        if pos < 0:
            raise ValueError(f'{self.form.name}: peek below the stack')
        v = self._vals.get(pos)
        if v is None:
            v = self._vals[pos] = self.b.load(self._slot(pos), ty=Ty.L)
        return v

    def pop(self) -> Value:
        v = self.peek(0)
        self.depth -= 1
        self._vals.pop(self.depth, None)
        self._dirty.discard(self.depth)
        return v

    def push(self, v: Value) -> None:
        self._vals[self.depth] = v
        self._dirty.add(self.depth)
        self.depth += 1

    def poke(self, n: int, v: Value) -> None:
        """Replace the nth item from the top."""

        pos = self.depth - 1 - n
        self._vals[pos] = v
        self._dirty.add(pos)

    def obj(self, ref: Value) -> Temp:
        """PyStackRef_AsPyObjectBorrow."""

        return self.b.sr_as_obj_borrow(ref)

    def type_of(self, obj: Value) -> Temp:
        """Py_TYPE."""

        return self.b.load(self.b.add(obj, _OB_TYPE), ty=Ty.L)

    # ways out

    def exit_if(self, cond: Value) -> None:
        """DEOPT_IF / EXIT_IF: on a nonzero `cond` (a w), the instruction is the head's to run."""

        if self._committed:
            raise RuntimeError(f'{self.form.name}: a guard after the instruction had an effect')
        ok = self.lo.block()
        self.b.jnz(cond, self._miss, ok)
        self.b.block(ok)

    def exit_unless(self, cond: Value) -> None:
        if self._committed:
            raise RuntimeError(f'{self.form.name}: a guard after the instruction had an effect')
        ok = self.lo.block()
        self.b.jnz(cond, ok, self._miss)
        self.b.block(ok)

    def exit_if_null(self, ptr: Value) -> None:
        if self._committed:
            raise RuntimeError(f'{self.form.name}: a guard after the instruction had an effect')
        ok = self.lo.block()
        self.b.jnz_nonnull(ptr, ok, self._miss)
        self.b.block(ok)

    def commit(self) -> None:
        """From here the instruction has had an effect: no guard may follow."""

        self._committed = True

    def sync(self) -> None:
        """
        Before a call that can run Python or raise: the frame says where it is - the stack pointer above the inputs,
        which are all still in their slots, and the instruction pointer here. Nothing may have been pushed or popped.
        """

        if self._dirty or self.depth != self._depth0:
            raise RuntimeError(f'{self.form.name}: sync after the stack was changed')
        self.lo.sync_sp(self._depth0)
        self.lo.set_instr_ptr(self.instr)
        self._committed = True

    def close(self, ref: Value) -> None:
        """PyStackRef_CLOSE of an input - done at `settle`, once the frame no longer shows it."""

        self._closes.append(ref)

    def xclose(self, ref: Value) -> None:
        """PyStackRef_XCLOSE: `close` of an input that may be NULL (a call's self_or_null)."""

        self._xcloses.append(ref)

    def settle(self) -> None:
        """Write the stack as it now is to the frame, then close what was given up."""

        self._committed = True
        for pos in sorted(self._dirty):
            if pos < self.depth:
                self.b.store(self._vals[pos], self._slot(pos), ty=Ty.L)

        self._dirty.clear()
        self.lo.sync_sp(self.depth)
        for ref in self._closes:
            self.b.sr_close(ref)
        self._closes.clear()
        for ref in self._xcloses:
            self.b.sr_xclose(ref)
        self._xcloses.clear()

    def after_settle(self, fn: ta.Callable[[], None]) -> None:
        """Run `fn` once the instruction's stack is settled at the end of the form."""

        self._on_settled.append(fn)

    def finish(self) -> None:
        """Settle the stack and run any post-settle hooks (such as post-call monitoring checks)."""

        self.settle()
        hooks = self._on_settled[:]
        self._on_settled.clear()
        for fn in hooks:
            fn()

    def error_if_null(self, ptr: Value) -> None:
        """ERROR_IF(ptr == NULL), the stack settled: the error leaves from the stack as it now is."""

        if self._dirty or self._closes or self._xcloses:
            raise RuntimeError(f'{self.form.name}: an error check on an unsettled stack')
        self.lo.set_instr_ptr(self.instr)
        cont = self.lo.block()
        self.b.jnz_nonnull(ptr, cont, self.lo.error_dest(self.instr, self.depth))
        self.b.block(cont)


_OBJECT_LAYOUT = _rt.get_object_layout()
_OB_TYPE: int = _OBJECT_LAYOUT['ob_type_offset']


##
# the registry of micro-op emitters


UOPS: dict[str, UopEmitter] = {}


def uop(name: str) -> ta.Callable[[UopEmitter], UopEmitter]:
    """Register the emitter of a micro-op, by the name the instruction definitions give it."""

    def register(fn: UopEmitter) -> UopEmitter:
        if name in UOPS:
            raise ValueError(f'two emitters for {name}')
        dsl.uop(name)  # (KeyError: no such micro-op)
        UOPS[name] = fn
        return fn

    return register


def supported(form: dsl.Form) -> bool:
    """Whether every micro-op of the form has an emitter: only then does it get a fast path."""

    return all(part.uop in UOPS for part in form.parts)


##
# what the specializer is not asked about


def _python_callable(lo: Host, instr: DecodedInstr, generic: str) -> None:
    # CALL / CALL_KW of a Python function, or of a bound method: with an eval-frame hook installed - paal's - the
    # specializer refuses every form that would push the callee's frame inside ceval (CALL_PY_EXACT_ARGS and its
    # like), each time it is asked. The call is the runtime's own direct one either way (rt_call_py).
    b = lo.b
    n_in = instr.opinfo.pops(instr.oparg)
    callable_ = b.load(lo.stack_slot(instr.stack_depth - n_in), ty=Ty.L)
    tp = b.load(b.add(b.sr_as_obj_borrow(callable_), _OB_TYPE), ty=Ty.L)
    for addr in (_OBJECT_LAYOUT['function_type_addr'], _OBJECT_LAYOUT['method_type_addr']):
        other = lo.block(cold=True)
        b.jnz(b.cmp('ceql', tp, addr, ty=Ty.W), generic, other)
        b.block(other)


# per family: emits, at the head, a jump to `generic` for what the specializer could do nothing with under the hook
HOPELESS: ta.Mapping[str, ta.Callable[[Host, DecodedInstr, str], None]] = frozendict({
    'CALL': _python_callable,
    'CALL_KW': _python_callable,
})


##
# the scaffold


class SiteStats(ta.NamedTuple):
    offset: int
    family: str
    forms: tuple[str, ...]  # the fast paths compiled in
    seen: tuple[str, ...]   # the forms the snapshot saw (those without every emitter are not compiled in)


def _expected_depth(instr: DecodedInstr) -> int:
    oi = instr.opinfo
    return instr.stack_depth - oi.pops(instr.oparg) + oi.pushes(instr.oparg)


def lower_site(
        lo: Host,
        instr: DecodedInstr,
        seen: ta.Sequence[str],
        cells: Cells,
        stubs: Stubs,
        *,
        max_forms: int = MAX_FORMS,
) -> tuple[Env, SiteStats]:
    """
    Lower one instruction of an adaptive family (control 'next'): the compiled-in forms behind a test of the live
    opcode, then the head. `seen`: the forms to compile in, likeliest first (those of them that have emitters, to
    `max_forms`). `stubs`: where the two shared cold paths are (paal.rote.stubs).

    The head is ceval's adaptive instruction, counter for counter - its own counter, in the running thread's copy of
    the bytecode - but for where the counter has run out, and ceval would call its specializer: there `stubs.ran_out`
    says whether this is one of the times the site exits to the interpreter for it.
    """

    b = lo.b
    family = dsl.families()[instr.opinfo.name]
    all_forms = dsl.forms()
    forms = [all_forms[n] for n in seen if supported(all_forms[n])][:max_forms]

    miss = lo.block(cold=True)
    other = lo.block(cold=True)
    generic = lo.block(cold=True)
    done = lo.block()

    at = b.add(lo.bytecode, instr.offset)
    op = b.load(at, ty=Ty.W, op='loadub', atomic='relaxed')
    for form in forms:
        this = lo.block()
        rest = lo.block(cold=True)
        b.jnz(b.cmp('ceqw', op, form.opcode, ty=Ty.W), this, rest)
        b.block(this)
        site = Site(lo, instr, form, miss)
        for part in form.parts:
            UOPS[part.uop](site, **{c.name: site.cache(c) for c in part.caches if c.name != 'unused'})
        site.finish()
        if site.depth != _expected_depth(instr):
            raise RuntimeError(f'{form.name}: leaves the stack at {site.depth}, not {_expected_depth(instr)}')
        b.jmp(done)
        b.block(rest)

    # not a form compiled in: the head (the adaptive protocol) or another member (run generically)
    b.jnz(b.cmp('ceqw', op, family.opcode, ty=Ty.W), miss, other)

    # another member of the family. If it is one this site could have a fast path for, has room for, and was compiled
    # without (`lacking`, a set of opcodes: 256 bits), ask for a look - then the instruction unspecialized, either way
    b.block(other)
    lacking = [
        all_forms[n].opcode
        for n in family.members
        if supported(all_forms[n]) and all_forms[n] not in forms
    ] if len(forms) < max_forms else []
    if lacking:
        op_l = b.load(at, ty=Ty.L, op='loadub', atomic='relaxed')
        word = b.load(b.add(b.copy(cells.opcode_set(lacking)), b.mul(b.shr(op_l, 6), 8)), ty=Ty.L)
        wanted = lo.block(cold=True)
        b.jnz(b.cmp('cnel', b.and_(b.shr(word, b.and_(op_l, 63)), 1), 0, ty=Ty.W), wanted, generic)
        b.block(wanted)
        lo.call_addr(b.copy(stubs.ask), [(Ty.L, cells.asks), (Ty.L, lo.code_state)], ty=None)

    b.jmp(generic)

    # the head, as ceval's adaptive instruction
    b.block(miss)
    if (hopeless := HOPELESS.get(family.name)) is not None:
        # ... unless the specializer has nothing to offer for what is here (it is not asked, and the counter not run
        # down for it)
        hopeless(lo, instr, generic)

    counter_addr = b.add(lo.bytecode, instr.offset + CODEUNIT)
    counter = b.load(counter_addr, ty=Ty.W, op='loaduh', atomic='relaxed')
    ran_out = lo.block(cold=True)
    advance = lo.block(cold=True)
    b.jnz(b.cmp('cultw', counter, UNREACHABLE_BACKOFF, ty=Ty.W), ran_out, advance)

    b.block(advance)
    stuck = lo.block(cold=True)
    b.jnz(b.cmp('ceqw', counter, UNREACHABLE_BACKOFF, ty=Ty.W), generic, stuck)
    b.block(stuck)
    b.store(b.sub(counter, 1 << BACKOFF_BITS, ty=Ty.W), counter_addr, ty=Ty.W, op='storeh', atomic='relaxed')
    b.jmp(generic)

    # where ceval would call the specializer
    b.block(ran_out)
    leave = lo.block(cold=True)
    exits = check.not_none(lo.call_addr(
        b.copy(stubs.ran_out),
        [
            (Ty.L, counter_addr),
            (Ty.L, cells.exits(instr.offset)),
            (Ty.L, cells.patience(instr.offset)),
            (Ty.L, lo.code_state),
        ],
        ty=Ty.W,
    ))
    b.jnz(exits, leave, generic)
    b.block(leave)
    lo.exit_to_ceval(instr)

    b.block(generic)
    env = lo.lower_default(instr)
    b.jmp(done)

    b.block(done)
    return (
        env,
        SiteStats(
            instr.offset,
            family.name,
            tuple(f.name for f in forms),
            tuple(seen),
        ),
    )
