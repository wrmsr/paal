"""
Speculative method-inlining analysis (docs/29).

Recognizes a method-cache'd LOAD_ATTR immediately followed by CALL whose cached callee is an *inlinable leaf* - a
single-block, side-effect-free, read-only-arg method that fits in the caller's frame - and produces an InlinePlan the
lowering uses to splice the callee's body into the caller's trace (guarded on the callable identity; a miss is the
normal call). Fail-closed: anything not positively recognized yields no plan (the call is left as a real call).

The callee must be side-effect-free until any possible deopt, because the inlined body is *speculative*: on any guard
miss or error it throws away the partial work and re-runs the whole call in the interpreter (deopt-to-ceval at the CALL
offset). Re-running is only sound if nothing observable happened yet - so the body is limited to reads (LOAD_*, an
attribute LOAD_ATTR) and pure arithmetic, ending in RETURN_VALUE. No stores, subscripts, calls, or loops.

A body may branch (docs/50): its blocks are *hot* - every op admitted, ending in a return or a forward branch - or
*cold*, an exception path (a block ending in a raise). A cold block lowers to the inline deopt at its entry, so nothing
of it runs speculatively: the interpreter re-runs the call and raises as the body would. Any other block refuses the
body, as before. `check.not_none(x)` - test
`x is None`, raise or return - is the shape; its callable is a bound method, admitted too (the body's `self` bound
to the method's).
"""
import builtins
import dataclasses as dc
import sys
import threading
import types
import typing as ta
import weakref

from .. import _rt
from .caches import AttrCacheEntry
from .caches import BuiltinCall
from .caches import ClassAttrEntry
from .caches import MethodCacheEntry
from .caches import StoreAttrEntry
from .frontend import DecodedCode
from .frontend import DecodedInstr
from .frontend import UnsupportedError
from .frontend import decode


##


# CO_* flags that make a callee ineligible: */** args, generator/coroutine/async-generator bodies.
_CO_VARARGS = 0x04
_CO_VARKEYWORDS = 0x08
_CO_GENERATOR = 0x20
_CO_COROUTINE = 0x80
_CO_ASYNC_GENERATOR = 0x200
_CO_BAD_FLAGS = _CO_VARARGS | _CO_VARKEYWORDS | _CO_GENERATOR | _CO_COROUTINE | _CO_ASYNC_GENERATOR

# The only ops allowed in an inlinable body: reads + pure numeric ops + return. Every one is side-effect-free (so the
# speculative re-run is sound) and either cannot touch the frame's code object or does so only via a baked address
# (LOAD_ATTR's and LOAD_GLOBAL's names). No STORE_* (read-only args, no attribute writes), no jumps. A CALL is admitted
# only as a nested inline (docs/44): `plan_is_pure` refuses a body whose CALL has no pure plan of its own.
_INLINE_OPS: frozenset[str] = frozenset({
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
    'LOAD_FAST_LOAD_FAST',
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
    'LOAD_SMALL_INT',  # oparg is the value
    'LOAD_CONST',      # the CALLEE's co_consts, baked (the lowering swaps them in for the body)
    'IS_OP',
    'NOT_TAKEN',
    'JUMP_FORWARD',
    'POP_JUMP_IF_FALSE',
    'POP_JUMP_IF_TRUE',
    'POP_JUMP_IF_NONE',
    'POP_JUMP_IF_NOT_NONE',
    'LOAD_ATTR',
    'LOAD_GLOBAL',
    'PUSH_NULL',       # a plain-form method read's partner (docs/53): fused away, or a NULL store
    'STORE_FAST',      # a walrus temporary (docs/53): a local beyond the arguments, stored once
    'CALL',
    'BINARY_OP',
    'COMPARE_OP',
    'UNARY_NEGATIVE',
    'UNARY_INVERT',
    'UNARY_NOT',
    'TO_BOOL',
    'COPY',
    'SWAP',
    'POP_TOP',
    'RETURN_VALUE',
})


@dc.dataclass(frozen=True)
class InlinePlan:
    # guard: the callable at the CALL must be exactly this function object (a method-cache plan; 0 for a function-call
    # plan, which guards `code_addr` instead)
    func_addr: int

    # the callee's decoded (single) block
    callee: DecodedCode
    # for co_names/co_consts + keepalive
    callee_code: types.CodeType
    # caller operand depth below the call window (unused now; kept for diagnostics)
    base_depth: int
    # CALL input window width (2 + oparg): callable, self_or_null, args...
    n_in: int
    # callee co_argcount (self + positional args) = the values bound to LOAD_FAST
    argcount: int
    # callee locals span (== co_argcount here: no cells/frees, no extra locals)
    callee_nlocalsplus: int
    # callee_nlocalsplus + co_stacksize: the scratch frame the callee runs in
    callee_framesize: int
    # {callee LOAD_ATTR offset -> id(co_names[oparg>>1])}, baked for the getattr shim
    name_addrs: dict[int, int]

    # {callee LOAD_ATTR offset -> instance byte offset}: attrs read off the guarded receiver that resolve to plain
    # __slots__ members on its (version-guarded) type - lowered as one baked-offset load instead of a getattr (docs/33).
    # Attrs not here keep the getattr shim.
    slot_attrs: dict[int, int] | None = None

    # {callee LOAD_ATTR offset -> (type version, value byte offset, valid byte offset)}: attrs read off the guarded
    # receiver of an ordinary (managed-dict) class that resolve to its inline values - CPython's
    # LOAD_ATTR_INSTANCE_VALUE inside the spliced body (docs/39). Attrs in neither map keep the getattr shim.
    value_attrs: dict[int, AttrCacheEntry] | None = None

    # a specialization plan for the spliced body, in the CALLEE's offset space, derived from the callee's own recorded
    # feedback (the callee, being called hot, has its own baseline-compiled feedback). None -> the body lowers generic.
    spec: dict[int, str] | None = None

    const_rhs: dict[int, int] | None = None

    # True when the body's hit path provably runs no ordinary Python (every attr slot-lowered, every arithmetic op
    # specialized, every other op mechanically pure) - the condition for carrying loop locals across this call
    # (docs/33). Computed after body specialization.
    pure: bool = False

    # True when the callee had no recorded feedback at compile time - the body could specialize (and the plan turn pure)
    # on a later recompile once the callee has run hot. Drives the runtime's bounded re-tier (docs/33).
    pending: bool = False

    # a function-call plan (docs/43): `f(x)` with f a global, or a module attribute - no receiver. Guarded by the
    # callable being a plain function whose __code__ is this code object, with a NULL self_or_null; the arguments
    # start after it. A pure body reads only its arguments, so which function object carries the code is immaterial.
    code_addr: int = 0
    # The function version a spliced body's guard compares the function's with (docs/74): the one MAKE_FUNCTION gives
    # every function of this code object. Anything done to the function since - `f.__code__ = ...`, its defaults, its
    # closure, PyFunction_SetVectorcall - cleared it, and the body spliced is no longer what a call of it would run.
    func_version: int = 0

    # a two-way method cache's second class (docs/43): its own plan for the same CALL, guarded by its own callable;
    # tried when the first plan's guard misses, before the real call
    alt: InlinePlan | None = None

    # the body's own calls, each inlined in turn (docs/44): {callee CALL offset -> its function-call plan}, planned from
    # the callee's own CALL-site feedback. A nested guard miss is the outermost call's inline deopt - the body cannot
    # make a real call, whose effects the deopt's re-run would repeat.
    nested: dict[int, InlinePlan] | None = None

    # the body's cold blocks (docs/50): each lowers to the inline deopt at its entry
    cold: frozenset[str] = frozenset()
    # ... and whether more may be made so (docs/62): a hot block the plan cannot run purely becomes cold rather than
    # refusing the body - unless the caller's cold paths were refused after a deopt storm
    cold_allowed: bool = True
    # the body's blocks its own runs are known to have reached - one of its recorded sites observed (docs/62); None:
    # no feedback read. What a bet on an impure arm being cold is weighed against.
    seen_blocks: frozenset[str] | None = None

    # a function-call plan whose callable is a bound method of the planned function (docs/50): guarded as such, the
    # body's first local bound to the method's __self__, the CALL's arguments after it
    bound: bool = False

    # how many trailing positional parameters the call leaves to the function's defaults (docs/50): the guard checks
    # the function's __defaults__ has that many, and the body's last locals are bound from it - CPython's
    # CALL_PY_WITH_DEFAULTS
    defaults_needed: int = 0

    # a property read (docs/52): the plan sits at a plain-form LOAD_ATTR, not a CALL; the receiver type's version
    # guards the property's place on it (a data descriptor: no instance shadows it), the getter is `func_addr`, and
    # the owner is the body's one argument
    property_version: int = 0

    # objects the body's planned reads bake by address (docs/52: a shadowed class default, pushed for an empty slot or
    # guarded by its type's version): pinned by the compiled metadata with the plan's code objects
    pins: tuple[object, ...] = ()

    # the body's CALLs of a weakref with no arguments (docs/53): PyWeakref_GetRef in C, which runs no Python - the
    # callable's type guarded, a miss the inline deopt
    weakref_calls: frozenset[int] = frozenset()

    # the body's CALLs of `type` with one argument and of `isinstance` (docs/62), from its own feedback: the first is
    # a field read; the second is answered in the body only where that runs no Python - the exact type, a plain
    # class by the mro, an ABC's remembered answer (docs/60) - and is the inline deopt otherwise, as a guard miss is
    builtin_calls: ta.Mapping[int, BuiltinCall] | None = None

    # the body's own method cache (docs/53): {LOAD_ATTR offset -> entry} for plain-form reads fused with the PUSH_NULL
    # after them (`check.not_none(x)` inside a getter), and those PUSH_NULLs' offsets; the consuming CALL's nested plan
    # is then a method plan
    method_cache: dict[int, MethodCacheEntry] | None = None
    # the body's class-receiver reads (`IoPipeline.State.READY` in a getter; docs/53): planned as the caller's are
    # (docs/52), from the body's own feedback; a miss inside a body is the inline deopt
    class_attrs: dict[int, ClassAttrEntry] | None = None
    # the body's own globals and builtins dicts (docs/54): a getter or method may come from another module than its
    # reader, so its global reads resolve in ITS dicts (pinned) - the cells refill from them and the guard compares
    # the function's dicts with these, not with the running frame's. 0: the frame's (a function-call plan, whose
    # function is not known at planning - the feedback names only the code)
    globals_addr: int = 0
    builtins_addr: int = 0
    # a constructor splice (docs/54): `Cls(args)` / `Cls(k=v)` with Cls one plain class whose __init__ only stores into
    # the fresh instance - allocated at the call, __init__'s body spliced with self owned in its local 0, the instance
    # the result. The class (by identity and version), each parameter's window slot, and the body's stores into self
    # (CPython's STORE_ATTR_INSTANCE_VALUE / _SLOT; pure: a fresh instance's old value is NULL, no __del__ can run).
    ctor_class_addr: int = 0
    ctor_class_version: int = 0
    ctor_arg_slots: tuple[int, ...] = ()
    store_attrs: dict[int, StoreAttrEntry] | None = None
    # a body's own property reads (docs/54): {LOAD_ATTR offset -> the getter's plan}, spliced inside the body as a
    # caller's are (docs/52) - `_context._pipeline` inside a constructor
    nested_props: dict[int, InlinePlan] | None = None
    fused_nulls: frozenset[int] = frozenset()

    @property
    def is_function_call(self) -> bool:
        return self.code_addr != 0

    def rebound_locals(self) -> frozenset[int]:
        """
        The body's locals some spliced instruction rebinds or deletes (docs/53). An argument local the body never
        rebinds holds the caller's value for the whole body - a borrow of the caller's window, which outlives it -
        so it is never closed; one the body may rebind holds an owned value after that, and is closed at the end.
        """

        out: set[int] = set()
        for b in self.callee.blocks:
            for i in b.instrs:
                name = i.opinfo.name
                if name in ('STORE_FAST', 'DELETE_FAST'):
                    out.add(i.oparg)
                elif name == 'STORE_FAST_STORE_FAST':
                    out.update((i.oparg >> 4, i.oparg & 15))
                elif name == 'STORE_FAST_LOAD_FAST':
                    out.add(i.oparg >> 4)
        return frozenset(out)

    def hot_instrs(self) -> ta.Iterator[DecodedInstr]:
        """The instructions that are spliced: every hot block's, in order."""

        for b in self.callee.blocks:
            if b.label not in self.cold:
                yield from b.instrs

    @property
    def reads_globals(self) -> bool:
        # the body's own LOAD_GLOBALs are cached against the running frame's globals: its guard then checks that the
        # callee's globals and builtins are the frame's (docs/44)
        return any(i.opinfo.name == 'LOAD_GLOBAL' for i in self.hot_instrs())

    def tree(self) -> ta.Iterator[InlinePlan]:
        """This plan, its second arm's and every nested plan, depth first."""

        yield self
        if self.alt is not None:
            yield from self.alt.tree()
        for sub in (self.nested or {}).values():
            yield from sub.tree()
        for sub in (self.nested_props or {}).values():
            yield from sub.tree()


# Body ops that are mechanically pure (no ordinary Python on their hit path). LOAD_ATTR is pure only when
# slot-lowered, BINARY_OP/COMPARE_OP only when specialized (their misses deopt, never raise in-JIT) - both checked
# per-instruction in `plan_is_pure`. UNARY_* / TO_BOOL lower as generic leaves (dunders - arbitrary Python), so a
# body containing them is not pure.
_PURE_OPS: frozenset[str] = frozenset({
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
    'LOAD_FAST_LOAD_FAST',
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
    'LOAD_SMALL_INT',
    'LOAD_CONST',
    'COPY',
    'SWAP',
    'POP_TOP',
    'PUSH_NULL',
    'STORE_FAST',  # (once per local: plan_is_pure checks - a second store would close a body value, maybe a __del__)
    'IS_OP',
    'UNARY_NOT',   # (its operand is a bool: the compiler puts a TO_BOOL before it)
    'NOT_TAKEN',
    'JUMP_FORWARD',
    'POP_JUMP_IF_FALSE',
    'POP_JUMP_IF_TRUE',
    'POP_JUMP_IF_NONE',
    'POP_JUMP_IF_NOT_NONE',
    'RETURN_VALUE',
})


class ResolvedCallee(ta.NamedTuple):
    """A CALL site's recorded callee: a function's code, called plainly or as a bound method (docs/50)."""

    code: types.CodeType
    bound: bool


def plan_is_pure(plan: InlinePlan) -> bool:
    stores: dict[int, int] = {}
    for instr in plan.hot_instrs():
        if instr.opinfo.name == 'STORE_FAST':
            # a store closes the slot's old value: NULL for a local's first store (an argument's borrow for its first
            # rebind) - a second store could close a value the body made, and a __del__ is ordinary Python
            stores[instr.oparg] = stores.get(instr.oparg, 0) + 1
            if stores[instr.oparg] > 1:
                return False
        elif not instr_is_pure(plan, instr):
            return False
    return True


def impure_blocks(plan: InlinePlan) -> frozenset[str]:
    """
    The hot blocks, other than the entry, holding an instruction the plan cannot run purely (docs/62): a call nothing
    plans, an attribute read with no cache, an op of unrecorded types. Each can be made cold - the bet any cold block
    is (docs/50): that this call site does not go there.
    """

    return frozenset(
        b.label for b in plan.callee.blocks
        if b.label not in plan.cold and b.label != plan.callee.entry_label and any(
            i.opinfo.name != 'STORE_FAST' and not instr_is_pure(plan, i) for i in b.instrs)
    )


def cold_bet_is_backed(plan: InlinePlan, bad: ta.AbstractSet[str]) -> bool:
    """
    Whether making the impure blocks `bad` cold is a bet the body's own feedback backs (docs/62). It is when the
    body's runs never reached them. When they did, it still is if they also reached a block the splice would keep,
    past the entry: then there are two ways through the body, and this caller may be on the pure one
    (`check.isinstance`, whose other arm only an ABC takes). With nothing seen on the pure side - `if self.off:
    return`, then the work - the only evidence is that the impure arm runs: no bet, and the body stays a call.
    """

    seen = plan.seen_blocks
    if seen is None:
        return False
    if not (set(bad) & seen):
        return True
    pruned = with_cold(plan, bad)
    if pruned is None:
        return False
    return any(
        b.label in seen for b in plan.callee.blocks
        if b.label not in pruned.cold and b.label != plan.callee.entry_label)


def with_cold(plan: InlinePlan, more: ta.AbstractSet[str]) -> InlinePlan | None:
    """`plan` with `more` blocks cold as well - and whatever only they led to - or None if no return stays hot."""

    by_label = {b.label: b for b in plan.callee.blocks}
    cold = set(plan.cold) | set(more)
    reached: set[str] = set()
    todo = [plan.callee.entry_label] if plan.callee.entry_label not in cold else []
    while todo:
        label = todo.pop()
        if label not in reached:
            reached.add(label)
            todo.extend(s for s in by_label[label].successors if s in by_label and s not in cold)
    if not any(by_label[label].instrs[-1].opinfo.name == 'RETURN_VALUE' for label in reached):
        return None
    return dc.replace(plan, cold=frozenset(b.label for b in plan.callee.blocks if b.label not in reached))


def instr_is_pure(plan: InlinePlan, instr: DecodedInstr) -> bool:
    # one instruction of a body, by the plan made for it (a STORE_FAST is the caller's to count: once per local)
    name = instr.opinfo.name
    if name == 'STORE_FAST':
        return True
    if name == 'STORE_ATTR':
        # a constructor body's store into its fresh instance (docs/54): no old value, so no __del__; a miss deopts
        return bool(plan.store_attrs and instr.offset in plan.store_attrs)
    if name == 'LOAD_ATTR':
        # a slot or inline-value read runs no Python on its hit path (a miss is an inline deopt); so does the
        # body's method cache (docs/53)
        return bool(
            (plan.slot_attrs and instr.offset in plan.slot_attrs) or
            (plan.value_attrs and instr.offset in plan.value_attrs) or
            (plan.method_cache and instr.offset in plan.method_cache) or
            (plan.class_attrs and instr.offset in plan.class_attrs) or
            (plan.nested_props and instr.offset in plan.nested_props and plan.nested_props[instr.offset].pure))
    if name in ('BINARY_OP', 'COMPARE_OP', 'TO_BOOL'):
        # (a TO_BOOL specialized on its type - a bool is itself, None is False - runs no __bool__; docs/54)
        return bool(plan.spec and instr.offset in plan.spec)
    if name == 'CALL':
        # only as a nested inline whose own body is pure (its guard miss is the inline deopt), or a weakref's call
        # (docs/53: C, no Python; its guard miss the inline deopt too), or `type(x)` / an `isinstance` that needs
        # no Python to answer (docs/62)
        if instr.offset in plan.weakref_calls or (plan.builtin_calls and instr.offset in plan.builtin_calls):
            return True
        sub = plan.nested.get(instr.offset) if plan.nested else None
        return sub is not None and sub.pure
    if name == 'LOAD_GLOBAL':
        return True  # a cache-cell read; a miss refills the cell (no Python) and is the inline deopt (docs/44)
    return name in _PURE_OPS


def _inlinable_callee(
        code: types.CodeType, *, allow_cold: bool = True, ctor: bool = False,
) -> tuple[DecodedCode, frozenset[str]] | None:
    found = _inlinable_callee_or_why(code, allow_cold=allow_cold, ctor=ctor)
    return None if isinstance(found, str) else found


def why_not_inlinable(code: types.CodeType) -> str | None:
    """
    Why a function's body is never spliced into its callers, whatever the call site - in a few words, for the tools
    (docs/62) - or None when it could be: its site then decides (the callee recorded there, its purity, its guards).
    """

    found = _inlinable_callee_or_why(code)
    return found if isinstance(found, str) else None


def _inlinable_callee_or_why(
        code: types.CodeType, *, allow_cold: bool = True, ctor: bool = False,
) -> tuple[DecodedCode, frozenset[str]] | str:
    # A side-effect-free, read-only-arg, no-cell/free leaf: its decoded form and its cold block labels (docs/50), or
    # None (refuse). Hot blocks admit only _INLINE_OPS and end in RETURN_VALUE or a forward branch - no loops, so the
    # spliced code is a DAG of the blocks; the entry is hot and some hot block returns. A cold block is any other:
    # the bet is that it is an error path - `check.not_none`'s is a call to a raising helper that falls through, so
    # the shape cannot be told from a raise statically. A wrong bet is a deopt on every call, which the runtime
    # notices (a deopt storm) and recompiles the caller with `allow_cold` off: no cold blocks, the body refused.
    # Decoding may itself refuse (an unsupported op) -> None.
    if code.co_flags & (_CO_VARARGS | _CO_VARKEYWORDS):
        return '*args or **kwargs'
    if code.co_flags & _CO_BAD_FLAGS:
        return 'a generator or coroutine'
    if code.co_kwonlyargcount and not ctor:
        return 'keyword-only parameters'  # (a constructor splice binds them by name at planning - docs/54)
    if code.co_cellvars or code.co_freevars:
        return 'a closure: cells or free variables'
    # (locals beyond the arguments - walrus temporaries - live in the scratch frame, NULL at entry, released at the
    # end and on a deopt; docs/53)
    try:
        decoded = decode(code, refuse_instrumented=False)
    except UnsupportedError as e:
        return f'not compiled: {e.reason}'
    # (An exception handler in the body is no reason to refuse it - docs/62. A handler's blocks are reached only
    # through the exception table, never by a branch: below, what the hot path cannot reach is cold. And nothing in
    # a body raises to a handler: whatever would is the inline deopt - the interpreter runs the call, from its
    # start, in a frame of its own, and the handler with it. `try: return self._cached / except AttributeError:` is
    # then its first three instructions.)
    by_label = {b.label: b for b in decoded.blocks}

    ops = _INLINE_OPS | {'STORE_ATTR'} if ctor else _INLINE_OPS

    def hot(block) -> bool:  # noqa: ANN001
        for instr in block.instrs:
            if instr.opinfo.name not in ops:
                return False
            # (the method form of LOAD_ATTR - `self.ref()` - is admitted since docs/53: an instance value read that way
            # pushes CPython's NULL above it; anything else in that form leaves the body impure, so never spliced)
        last = block.instrs[-1]
        if last.opinfo.name == 'RETURN_VALUE':
            return True
        if last.opinfo.control not in ('branch', 'jump', 'next'):
            return False
        return all(s in by_label and by_label[s].offset > block.offset for s in block.successors)

    cold = frozenset(b.label for b in decoded.blocks if not hot(b))
    # A body that loops is not inlined: a back-edge's block can only be cold - a deopt, so a call run twice - on
    # every iteration (before docs/53 admitted STORE_FAST a loop's counter kept its entry block cold, which refused
    # the body as a whole). A loop the hot path never enters is another matter (docs/62): `check.isinstance`'s
    # `all(type(x) is type for x in spec)`, which the compiler makes a loop in the body, is behind `type(spec) is
    # type or ...` - for a class it is never reached. So: refused when a block of some loop is reachable from the
    # entry through hot blocks alone; a loop reached only through a cold block is that block's bet, like any other.
    loops = [(by_label[s].offset, b.offset) for b in decoded.blocks for s in b.successors
             if s in by_label and by_label[s].offset <= b.offset]
    reached: set[str] = set()
    todo = [decoded.entry_label] if decoded.entry_label not in cold else []
    while todo:
        label = todo.pop()
        if label not in reached:
            reached.add(label)
            todo.extend(s for s in by_label[label].successors if s in by_label and s not in cold)
    if any(lo <= by_label[label].offset <= hi for label in reached for lo, hi in loops):
        return 'a loop on its hot path'
    # (a block the hot path cannot get to - past a cold one - is never run by the splice: cold too, so that nothing
    # asks whether its ops, which no feedback has seen, are pure)
    cold = frozenset(b.label for b in decoded.blocks if b.label in cold or b.label not in reached)
    if decoded.entry_label in cold:
        first = next(i.opinfo.name for i in by_label[decoded.entry_label].instrs if i.opinfo.name not in ops)
        return f'its first block has {first}'
    if cold and not allow_cold:
        return 'a cold path, with cold paths refused'
    if not any(b.label not in cold and b.instrs[-1].opinfo.name == 'RETURN_VALUE' for b in decoded.blocks):
        return 'no return on its hot path'
    return decoded, cold


def _self_attr_offsets(callee: DecodedCode, cold: frozenset[str]) -> list[DecodedInstr]:
    # The body's LOAD_ATTRs whose owner is provably LOAD_FAST 0's value (self): a stack simulation over each hot block
    # (what a block inherits on its operand stack is unknown: not self).
    out: list[DecodedInstr] = []
    for block in callee.blocks:
        if block.label not in cold:
            out += _self_attrs_in(block.instrs)
    return out


def _self_attrs_in(instrs: ta.Sequence[DecodedInstr]) -> list[DecodedInstr]:
    out: list[DecodedInstr] = []
    is_self: list[bool] = [False] * instrs[0].stack_depth  # parallel operand stack: is this entry LOAD_FAST 0's value?

    for instr in instrs:
        name = instr.opinfo.name

        if name in ('LOAD_FAST', 'LOAD_FAST_BORROW'):
            is_self.append(instr.oparg == 0)

        elif name in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
            is_self.append((instr.oparg >> 4) == 0)
            is_self.append((instr.oparg & 0xF) == 0)

        elif name == 'COPY':
            is_self.append(is_self[-instr.oparg])

        elif name == 'SWAP':
            is_self[-1], is_self[-instr.oparg] = is_self[-instr.oparg], is_self[-1]

        elif name == 'LOAD_ATTR':
            owner_is_self = is_self.pop()
            is_self.append(False)
            if instr.oparg & 1:
                is_self.append(False)  # the method form's second value (docs/53)
            if owner_is_self:
                out.append(instr)

        else:  # everything else in _INLINE_OPS produces non-self values; walk its stack effect generically
            oi = instr.opinfo
            del is_self[len(is_self) - oi.pops(instr.oparg):]
            is_self.extend([False] * oi.pushes(instr.oparg))

    return out


def _resolve_value_attrs(
        callee: DecodedCode,
        callee_code: types.CodeType,
        recv_type: type,
        cold: frozenset[str],
        pins: list[object],
) -> dict[int, AttrCacheEntry]:
    # {LOAD_ATTR offset -> (version, value offset, valid offset)} for each body attr read off self that an ordinary
    # class keeps in its instances' inline values (docs/39): _rt plans it exactly as for a caller's own attribute cache.
    # A plan that pins a class default (docs/52) adds the default to `pins`.
    out: dict[int, AttrCacheEntry] = {}
    for instr in _self_attr_offsets(callee, cold):
        # (the method form too, docs/53: an instance value read as `self.ref()` - CPython's LOAD_ATTR_INSTANCE_VALUE
        # with its conditional NULL push)
        name = callee_code.co_names[instr.oparg >> 1]
        planned = _rt.plan_instance_attr(recv_type, name)
        if planned is not None:
            out[instr.offset], pinned = AttrCacheEntry.from_plan(planned)
            if pinned is not None:
                pins.append(pinned)
        elif (field := _rt.plan_tuple_field(recv_type, name)) is not None:  # self is a NamedTuple (docs/45)
            out[instr.offset] = AttrCacheEntry.tuple_field(*field)
    return out


def _resolve_slot_attrs(
        callee: DecodedCode,
        callee_code: types.CodeType,
        recv_type: type,
        cold: frozenset[str],
) -> dict[int, int]:
    # {LOAD_ATTR offset -> instance byte offset} for each body attr that is (a) read off the guarded receiver - a stack
    # simulation over the single block proves the owner is LOAD_FAST 0's value - and (b) a plain writable __slots__
    # member on recv_type's MRO, so the runtime read is one load at a baked offset (docs/33). Soundness: the inline hit
    # path implies the method cache's type-identity + tp_version_tag guards passed, the type is dict-less with the
    # generic __getattribute__ (the cache resolver's conditions), and assigning over the class attr bumps the version -
    # so the MRO resolution here matches every runtime getattr the baked offset replaces. Fail-closed: an unresolvable
    # attr (property, class attr, non-self owner, exotic member) is just not slotted.
    out: dict[int, int] = {}
    for instr in _self_attr_offsets(callee, cold):
        if instr.oparg & 1:
            continue  # (a slot read in the method form: not planned, so the body stays impure - docs/53)
        if True:  # (each a LOAD_ATTR whose owner is self)
            member = None
            for klass in recv_type.__mro__:
                if (attr_name := callee_code.co_names[instr.oparg >> 1]) in klass.__dict__:
                    member = klass.__dict__[attr_name]
                    break

            if not isinstance(member, types.MemberDescriptorType):
                continue

            try:
                out[instr.offset] = _rt.get_member_offset(member)
            except (TypeError, ValueError):  # an exotic member (readonly, non-object) - keep the getattr shim
                continue

    return out


def analyze_inline(
        decoded: DecodedCode,
        method_cache: dict[int, MethodCacheEntry] | None,
        func_of_addr: dict[int, types.CodeType],
        type_of_addr: dict[int, type] | None = None,
        call_callees: dict[int, ResolvedCallee] | None = None,
        poly_method_cache: dict[int, tuple[MethodCacheEntry, ...]] | None = None,
        allow_cold: bool = True,
        funcs: ta.Mapping[int, types.FunctionType] | None = None,
        refused: dict[int, str] | None = None,
) -> tuple[dict[int, InlinePlan], list[object]]:
    """
    {CALL offset -> InlinePlan} for each method-cache'd LOAD_ATTR feeding an inlinable CALL, each CALL whose recorded
    callee (`call_callees`, from CALL-site feedback) is an inlinable plain function called without a receiver, and each
    two-way method cache's CALL (a plan for the first class, `alt` for the second; docs/43); plus the objects to keep
    alive (the callee code objects, whose names/consts get baked). Fail-closed.

    `refused`, when given, is told where a callee was known and no plan made (docs/71): {CALL offset -> why, in a few
    words} - or a method read's own offset, where its CALL was not found. For the tools; nothing is decided from it.
    """

    plans: dict[int, InlinePlan] = {}
    keepalive: list[object] = []

    _plan_function_calls(decoded, call_callees or {}, plans, keepalive, allow_cold=allow_cold, refused=refused)

    for block in decoded.blocks:
        instrs = block.instrs

        for k, la in enumerate(instrs):
            if la.opinfo.name != 'LOAD_ATTR':
                continue
            entries: tuple[MethodCacheEntry, ...]
            if method_cache and la.offset in method_cache:
                entries = (method_cache[la.offset],)
            elif poly_method_cache and la.offset in poly_method_cache:
                entries = poly_method_cache[la.offset]
            else:
                continue

            call = consuming_call_across(decoded, block, k)
            if call is None:
                if refused is not None:
                    refused[la.offset] = 'the CALL of this method read was not found'
                continue  # the cache only helps an inline when the method load feeds a CALL it can reach

            built = [
                method_plan(call, e, func_of_addr, type_of_addr, allow_cold=allow_cold, funcs=funcs) for e in entries]
            if built[0] is None:
                # No body for the method read's call. A function-call plan made for the same CALL from its feedback
                # - where the baseline tier, with no cache at the read, saw a bound method - can never be taken
                # behind the cache: its guard wants the bound method, and a hit pushes (function, self).
                plans.pop(call.offset, None)
                if refused is not None:
                    refused[call.offset] = 'a method: ' + _why_no_method_plan(call, entries[0], func_of_addr)
                continue
            plan = built[0]
            if len(built) > 1 and built[1] is not None:
                plan = dc.replace(plan, alt=built[1])
            plans[call.offset] = plan
            if refused is not None:
                refused.pop(call.offset, None)
            keepalive += [p.callee_code for p in built if p is not None]

    return plans, keepalive


def _func_builtins(fn: types.FunctionType) -> dict:
    """A function's builtins dict (the typeshed stub lacks the attribute; CPython 3.10+ has it)."""

    return fn.__builtins__  # type: ignore[attr-defined,unused-ignore]


def method_plan(
        call: DecodedInstr,
        entry: MethodCacheEntry,
        func_of_addr: dict[int, types.CodeType],
        type_of_addr: dict[int, type] | None,
        *,
        allow_cold: bool = True,
        funcs: ta.Mapping[int, types.FunctionType] | None = None,
) -> InlinePlan | None:
    # The inline plan for one method-cache entry's function at its CALL, or None when it is not inlinable.
    type_addr, func_addr = entry.type_addr, entry.func_addr
    if entry.class_receiver == 2:
        return None  # (a staticmethod or plain function off the class: no self to bind - the call stays a call)

    callee_code = func_of_addr.get(func_addr)
    if callee_code is None:
        return None

    # the call passes self + CALL oparg positional args; parameters past those come from the function's defaults
    # (docs/52: `self.f(x)` with `def f(self, x, msg=None)`), guarded and bound at the call as a function-call plan's
    passed = 1 + call.oparg
    if passed > callee_code.co_argcount:
        return None

    inlinable = _inlinable_callee(callee_code, allow_cold=allow_cold)
    if inlinable is None:
        return None
    callee, cold = inlinable

    n_in = 2 + call.oparg  # callable, self_or_null, args

    # the callee's attribute names, baked from ITS co_names (the running frame's co_names is the caller's).
    name_addrs = _name_addrs(callee, callee_code, cold)

    # (a classmethod's first parameter is the class itself: its attributes are class attributes, planned from the
    # body's own feedback as class-receiver reads - not instance values of a type)
    recv_type = (type_of_addr or {}).get(type_addr) if entry.class_receiver == 0 else None

    pins: list[object] = []
    slot_attrs = _resolve_slot_attrs(callee, callee_code, recv_type, cold) if recv_type is not None else {}
    value_attrs = _resolve_value_attrs(callee, callee_code, recv_type, cold, pins) if recv_type is not None else {}

    fn = funcs.get(func_addr) if funcs is not None else None  # the function itself, for its dicts (docs/54)
    if fn is not None:
        pins += [fn.__globals__, _func_builtins(fn)]
    if not _rt.code_version(callee_code):
        return None
    return InlinePlan(
        func_version=_rt.code_version(callee_code),
        func_addr=func_addr,
        callee=callee,
        callee_code=callee_code,
        base_depth=call.stack_depth - n_in,
        n_in=n_in,
        argcount=callee_code.co_argcount,
        callee_nlocalsplus=callee_code.co_nlocals,  # no cells/frees (checked), so nlocalsplus == nlocals
        callee_framesize=callee_code.co_nlocals + callee_code.co_stacksize,
        name_addrs=name_addrs,
        slot_attrs=slot_attrs or None,
        value_attrs=value_attrs or None,
        cold=cold,
        defaults_needed=callee_code.co_argcount - passed,
        pins=tuple(pins),
        globals_addr=id(fn.__globals__) if fn is not None else 0,
        builtins_addr=id(_func_builtins(fn)) if fn is not None else 0,
    )


def _why_no_method_plan(call: DecodedInstr, entry: MethodCacheEntry, func_of_addr: dict[int, types.CodeType]) -> str:
    # method_plan's refusals, in its order, in words (for `refused`)
    if entry.class_receiver == 2:
        return 'read off its class, no self to bind'
    code = func_of_addr.get(entry.func_addr)
    if code is None:
        return 'not a plain function'
    return why_not_inlinable(code) or (
        'more arguments than parameters' if 1 + call.oparg > code.co_argcount else 'refused')


def first_impure(plan: InlinePlan) -> str:
    """What keeps a plan from being pure, in a word or two: the first such instruction of its hot path (the tools')."""

    stores: dict[int, int] = {}
    for instr in plan.hot_instrs():
        if instr.opinfo.name == 'STORE_FAST':
            stores[instr.oparg] = stores.get(instr.oparg, 0) + 1
            if stores[instr.oparg] > 1:
                return 'a local stored twice'
        elif not instr_is_pure(plan, instr):
            if instr.opinfo.name == 'LOAD_ATTR':
                # (the form too: the method form of a read no method cache covers is most of these)
                form = 'method form' if instr.oparg & 1 else 'plain'
                return f'LOAD_ATTR {plan.callee_code.co_names[instr.oparg >> 1]} ({form})'
            return instr.opinfo.name
    return 'nothing'


def consuming_call(instrs: ta.Sequence[DecodedInstr], k: int) -> DecodedInstr | None:
    """
    The CALL in this block whose window starts at the (func, self) pair the LOAD_ATTR at instrs[k] pushes - the
    method's call, after its arguments are computed (docs/43). None if anything in between reaches down into the pair
    (it is not then a plain argument computation), or no such CALL follows: a CALL_FUNCTION_EX consuming the pair, say,
    whose second slot is no self slot (docs/52) - the pair must not be made for it.
    """

    base = instrs[k].stack_depth - 1  # the owner's depth: func lands there, self above it
    start = k + 1
    if not (instrs[k].oparg & 1) and start < len(instrs) and instrs[start].opinfo.name == 'PUSH_NULL':
        start += 1  # a plain-form read fused with its PUSH_NULL (docs/52): the pair is complete after it
    for instr in instrs[start:]:
        if instr.opinfo.name == 'CALL' and instr.stack_depth - 2 - instr.oparg == base:
            return instr
        if instr.stack_depth - instr.opinfo.pops(instr.oparg) < base + 2:
            return None
    return None


def consuming_call_across(decoded: DecodedCode, block: ta.Any, k: int) -> DecodedInstr | None:
    """
    `consuming_call`, following the argument computation across blocks (docs/53): `check.state(a and b)` branches
    before its CALL, and both arms meet there with the pair still below them. Every path from the read must reach the
    same CALL with nothing in between reaching down into the pair; a path that leaves the function, raises, or loops
    back refuses. Same-block consumers are found as before.

    An instruction on the way may be under an exception handler - in a generator every one is, and in any `try` or
    `with` - as long as the handler unwinds the pair away: its depth no deeper than the pair's. The pair is two
    ordinary references to the unwinder whichever form it has. Only a handler that would run with the pair still
    below it - `f(await x)`, a comprehension in the arguments - is an edge not followed, and refuses.
    """

    instrs = block.instrs
    base = instrs[k].stack_depth - 1
    start = k + 1
    if not (instrs[k].oparg & 1) and start < len(instrs) and instrs[start].opinfo.name == 'PUSH_NULL':
        start += 1
    by_label = {b.label: b for b in decoded.blocks}
    found: list[DecodedInstr] = []
    seen: set[str] = set()

    def walk(label: str, from_index: int) -> bool:
        blk = by_label[label]
        for instr in blk.instrs[from_index:]:
            if instr.handler is not None and instr.handler.level > base:
                return False  # an exception edge we would not follow: its handler keeps the pair
            if instr.opinfo.name == 'CALL' and instr.stack_depth - 2 - instr.oparg == base:
                found.append(instr)
                return True
            if instr.stack_depth - instr.opinfo.pops(instr.oparg) < base + 2:
                return False
        if blk.instrs and blk.instrs[-1].opinfo.control in ('return', 'raise', 'reraise', 'for_iter'):
            return False
        succs = blk.successors
        if not succs:
            return False
        for s in succs:
            if by_label[s].offset <= blk.offset:
                return False  # a back-edge: the pair would be live across a loop
            if s in seen:
                continue
            seen.add(s)
            if not walk(s, 0):
                return False
        return True

    seen.add(block.label)
    if not walk(block.label, start):
        return None
    if not found or any(f is not found[0] for f in found):
        return None
    return found[0]


def _name_addrs(callee: DecodedCode, callee_code: types.CodeType, cold: frozenset[str]) -> dict[int, int]:
    # {body LOAD_ATTR / LOAD_GLOBAL offset -> its name's address}, from the CALLEE's co_names
    return {
        ci.offset: id(callee_code.co_names[ci.oparg >> 1])
        for b in callee.blocks
        if b.label not in cold
        for ci in b.instrs
        if ci.opinfo.name in ('LOAD_ATTR', 'LOAD_GLOBAL')
    }


def _self_stores(callee: DecodedCode, cold: frozenset[str]) -> dict[int, bool] | None:
    # {STORE_ATTR offset -> its owner is LOAD_FAST 0's value} over the hot blocks, by the stack simulation of
    # _self_attrs_in; None when a hot block's stack is inherited (unknown owners). A store's value may be anything.
    out: dict[int, bool] = {}
    for block in callee.blocks:
        if block.label in cold:
            continue
        instrs = block.instrs
        is_self: list[bool] = [False] * instrs[0].stack_depth
        for instr in instrs:
            name = instr.opinfo.name
            if name in ('LOAD_FAST', 'LOAD_FAST_BORROW'):
                is_self.append(instr.oparg == 0)
            elif name in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
                is_self.append((instr.oparg >> 4) == 0)
                is_self.append((instr.oparg & 0xF) == 0)
            elif name == 'COPY':
                is_self.append(is_self[-instr.oparg])
            elif name == 'SWAP':
                is_self[-1], is_self[-instr.oparg] = is_self[-instr.oparg], is_self[-1]
            elif name == 'LOAD_ATTR':
                is_self.pop()
                is_self.append(False)
                if instr.oparg & 1:
                    is_self.append(False)
            elif name == 'STORE_ATTR':  # (value, owner --): the owner on top
                owner_is_self = is_self.pop()
                is_self.pop()
                out[instr.offset] = owner_is_self
            else:
                oi = instr.opinfo
                del is_self[len(is_self) - oi.pops(instr.oparg):]
                is_self.extend([False] * oi.pushes(instr.oparg))
    return out


def ctor_plan(
        instr: DecodedInstr,
        cls: type,
        kwnames: tuple[str, ...] | None,
        *,
        allow_cold: bool = True,
) -> InlinePlan | None:
    """
    The plan for splicing `cls`'s construction at CALL / CALL_KW `instr` (docs/54), or None. The class: metaclass
    exactly type, object's __new__, the generic allocator, not abstract, no finalizer (the runtime checks), and an
    __init__ of its own that is a plain function. The call: every parameter after self bound exactly once from the
    positional arguments and `kwnames` (no defaults). The body: inlinable, every store an attribute of self planned
    as CPython would cache it, every hot return `None`, and self never rebound.
    """

    from .. import _rt  # noqa: PLC0415

    if type(cls) is not type or not _rt.plan_ctor_alloc(cls):
        return None
    init = next((k.__dict__['__init__'] for k in cls.__mro__ if '__init__' in k.__dict__), None)
    if not isinstance(init, types.FunctionType) or init.__defaults__ or init.__kwdefaults__:
        return None
    code = init.__code__
    inlinable = _inlinable_callee(code, allow_cold=allow_cold, ctor=True)
    if inlinable is None:
        return None
    callee, cold = inlinable
    nparams = code.co_argcount + code.co_kwonlyargcount
    params = code.co_varnames[:nparams]
    if nparams < 1 or code.co_argcount < 1:
        return None
    kw = tuple(kwnames or ())
    npos = instr.oparg - len(kw)
    if npos < 0 or npos > code.co_argcount - 1 or len(set(kw)) != len(kw):
        return None
    slots: list[int] = []
    for j, name in enumerate(params[1:]):
        if j < npos:
            if name in kw:
                return None  # (bound twice: the general call's TypeError)
            slots.append(j)
        elif name in kw:
            slots.append(npos + kw.index(name))
        else:
            return None  # (a missing argument: the general call's TypeError)
    if any(name not in params[1:] for name in kw):
        return None
    # every hot return returns None; self never rebound
    for block in callee.blocks:
        if block.label in cold:
            continue
        last = block.instrs[-1]
        if last.opinfo.name == 'RETURN_VALUE':
            prev = block.instrs[-2] if len(block.instrs) > 1 else None
            if prev is None or prev.opinfo.name != 'LOAD_CONST' or code.co_consts[prev.oparg] is not None:
                return None
    stores = _self_stores(callee, cold)
    if stores is None or not all(stores.values()):
        return None
    store_attrs: dict[int, StoreAttrEntry] = {}
    for off in stores:
        name = code.co_names[next(i for b in callee.blocks for i in b.instrs if i.offset == off).oparg]
        planned = _rt.plan_store_attr(cls, name)
        if planned is None:
            return None
        store_attrs[off] = StoreAttrEntry(*planned)
    version = _rt.type_version(cls)
    if version == 0:
        return None
    n_in = 2 + instr.oparg + (1 if kwnames is not None else 0)
    if not _rt.code_version(code):
        return None
    plan = InlinePlan(
        func_version=_rt.code_version(code),
        func_addr=id(init),
        callee=callee,
        callee_code=code,
        base_depth=instr.stack_depth - n_in,
        n_in=n_in,
        argcount=nparams,
        callee_nlocalsplus=code.co_nlocals,
        callee_framesize=code.co_nlocals + code.co_stacksize,
        name_addrs=_name_addrs(callee, code, cold),
        code_addr=id(code),
        cold=cold,
        pins=(cls, init, init.__globals__, _func_builtins(init)),
        globals_addr=id(init.__globals__),
        builtins_addr=id(_func_builtins(init)),
        ctor_class_addr=id(cls),
        ctor_class_version=version,
        ctor_arg_slots=tuple(slots),
        store_attrs=store_attrs,
    )
    if 0 in plan.rebound_locals():
        return None
    return plan


class _DictsNote(ta.NamedTuple):
    code: weakref.ref[types.CodeType]
    function: weakref.ref[types.FunctionType] | None  # a function seen running the code
    module: weakref.ref[types.ModuleType] | None      # the module its globals were the namespace of, if they were
    several: bool                                     # its functions have been seen running in other dicts too


class CodeDicts(ta.NamedTuple):
    """The globals and builtins a code object's functions run in, as last noted (docs/63)."""

    globals: dict
    builtins: dict
    several: bool  # functions of the code have been seen running in more than this one pair


# {id(code): where its functions keep their globals}, weak throughout: what the runtime noted from the frames compile
# requests were made for (docs/63). A re-entrant lock: an entry is dropped by its code's weakref callback, which a
# collection can run on a thread that is inside one of the locked regions below.
_CODE_DICTS: dict[int, _DictsNote] = {}
_CODE_DICTS_LOCK = threading.RLock()

# (the slots themselves: reading `__dict__` off a lazy module as an attribute would import it)
_MODULE_DICT: ta.Any = vars(types.ModuleType)['__dict__']
_BUILTINS_DICT: dict = _MODULE_DICT.__get__(builtins)


def _module_of(globals_: dict, builtins_: dict) -> types.ModuleType | None:
    # the module `globals_` is the namespace of, when the builtins are the ordinary ones: something the dicts can be
    # found again through that - unlike a dict - can be held weakly, and that outlives any one function (a closure
    # made per call is gone long before its code is next compiled)
    if builtins_ is not _BUILTINS_DICT:
        return None
    name = globals_.get('__name__')
    mod = sys.modules.get(name) if type(name) is str else None
    if mod is None or not issubclass(type(mod), types.ModuleType) or _MODULE_DICT.__get__(mod) is not globals_:
        return None
    return mod


# {id(a module's namespace): the module}, weakly - sys.modules as last looked through, and how many it held then
_MODULES_BY_DICT: dict[int, weakref.ref[types.ModuleType]] = {}
_MODULES_INDEXED = [-1]


def _module_at(globals_addr: int) -> types.ModuleType | None:
    # the module whose namespace is the dict at this address, if one is. Looked up in what the last pass over
    # sys.modules found; a miss with modules imported since makes another pass - on a compile thread, a few
    # thousand entries, nothing stopped for it.
    with _CODE_DICTS_LOCK:
        for again in (False, True):
            ref = _MODULES_BY_DICT.get(globals_addr)
            mod = ref() if ref is not None else None
            if mod is not None and id(_MODULE_DICT.__get__(mod)) == globals_addr:
                return mod
            if again or len(sys.modules) == _MODULES_INDEXED[0]:
                return None
            mods = list(sys.modules.values())
            _MODULES_INDEXED[0] = len(mods)
            _MODULES_BY_DICT.clear()
            for m in mods:
                if issubclass(type(m), types.ModuleType):
                    _MODULES_BY_DICT[id(_MODULE_DICT.__get__(m))] = weakref.ref(m)
    return None


def dicts_by_address(globals_addr: int, builtins_addr: int) -> tuple[dict, dict] | None:
    """
    The dicts at those two addresses, if they are a module's namespace and the ordinary builtins (docs/63) - how a
    compile request finds its frame's dicts again when the function that ran is gone, without having held them.
    """

    if not globals_addr or builtins_addr != id(_BUILTINS_DICT):
        return None
    mod = _module_at(globals_addr)
    if mod is None:
        return None
    globals_ = _MODULE_DICT.__get__(mod)
    if type(globals_) is not dict:
        return None
    return globals_, _BUILTINS_DICT


def _noted_dicts(code: types.CodeType, note: _DictsNote) -> tuple[dict, dict] | None:
    fn = note.function() if note.function is not None else None
    if fn is not None and fn.__code__ is code:
        g, b = fn.__globals__, _func_builtins(fn)
    elif note.module is not None and (mod := note.module()) is not None:
        g, b = _MODULE_DICT.__get__(mod), _BUILTINS_DICT
    else:
        return None
    if type(g) is not dict or type(b) is not dict:
        return None
    return g, b


def note_function_dicts(
        code: types.CodeType,
        globals_: dict,
        builtins_: dict,
        function_ref: weakref.ref[types.FunctionType] | None,
) -> bool:
    """
    Note where a function of `code` runs (docs/63): the globals and builtins of a frame the eval hook made a compile
    request for, and a weak reference to that frame's function. Nothing is kept alive by it - the function, or the
    module the globals are the namespace of, is what the dicts are found again through (`code_dicts`). Returns
    whether the code's functions have been seen in more than one pair of dicts: the pair last noted is still there,
    and is another.
    """

    key = id(code)
    module = _module_of(globals_, builtins_)

    def gone(ref: weakref.ref) -> None:
        with _CODE_DICTS_LOCK:
            note = _CODE_DICTS.get(key)
            if note is not None and note.code is ref:
                del _CODE_DICTS[key]

    with _CODE_DICTS_LOCK:
        old = _CODE_DICTS.get(key)
        if old is not None and old.code() is not code:
            old = None
        several = False
        if old is not None:
            was = _noted_dicts(code, old)
            several = old.several or (was is not None and (was[0] is not globals_ or was[1] is not builtins_))
        if function_ref is None and old is not None and not several:
            function_ref = old.function
        _CODE_DICTS[key] = _DictsNote(
            old.code if old is not None else weakref.ref(code, gone),
            function_ref,
            weakref.ref(module) if module is not None else None,
            several,
        )
    return several


def note_other_dicts(code: types.CodeType, globals_addr: int, builtins_addr: int) -> bool:
    """
    A frame of `code` ran in the dicts at these addresses, which could not be found again (docs/63). Returns - and
    notes - whether that makes two pairs: the dicts last noted for the code are still there, and are others.
    """

    with _CODE_DICTS_LOCK:
        note = _CODE_DICTS.get(id(code))
        if note is None or note.code() is not code:
            return False
        if not note.several:
            was = _noted_dicts(code, note)
            if was is None or (id(was[0]), id(was[1])) == (globals_addr, builtins_addr):
                return False
            _CODE_DICTS[id(code)] = note._replace(several=True)
        return True


def code_dicts(code: types.CodeType) -> CodeDicts | None:
    """
    The globals and builtins of the functions running `code`, as last noted (docs/63), or None: nothing noted, or
    nothing left to find them through. A prediction - a function is one of any number over a code object - which
    whatever is compiled from it guards.
    """

    with _CODE_DICTS_LOCK:
        note = _CODE_DICTS.get(id(code))
    if note is None or note.code() is not code:
        return None
    dicts = _noted_dicts(code, note)
    if dicts is None:
        return None
    return CodeDicts(dicts[0], dicts[1], note.several)


def function_dicts(code: types.CodeType) -> tuple[dict, dict] | None:
    """
    The globals and builtins of a function running `code` (docs/62), or None. A CALL site's feedback names its callee
    by code object - a function is one of any number over the same code - so the dicts a function-call plan's body
    reads its globals in are a prediction: those the callee's own compile requests came from (docs/63: the eval hook
    notes them; nothing is searched for). The plan's guard compares them with those of the function actually called,
    as a method plan's does (docs/54); a function over the same code in other dicts is simply called.
    """

    noted = code_dicts(code)
    return (noted.globals, noted.builtins) if noted is not None else None


def function_call_plan(
        instr: DecodedInstr,
        callee_code: types.CodeType,
        *,
        bound: bool = False,
        allow_cold: bool = True,
) -> InlinePlan | None:
    """
    The plan for inlining plain function `callee_code` at CALL `instr` (docs/43), or None: called with exactly its
    positional parameters and no receiver - or, `bound`, as a bound method of it with exactly the rest (docs/50). Its
    attribute reads are planned later, from the callee's own feedback. A body that reads globals reads them in its
    own function's dicts (docs/62) - `check.isinstance(v, cls)`, the bound method a module re-exports, is called from
    every other module - where one can be found; else in the running frame's, which the guard then requires them
    to be.
    """

    passed = instr.oparg + (1 if bound else 0)
    if not passed <= callee_code.co_argcount:
        return None
    inlinable = _inlinable_callee(callee_code, allow_cold=allow_cold)
    if inlinable is None:
        return None
    callee, cold = inlinable
    n_in = 2 + instr.oparg
    dicts = function_dicts(callee_code) if any(
        i.opinfo.name == 'LOAD_GLOBAL' for b in callee.blocks if b.label not in cold for i in b.instrs) else None
    if not _rt.code_version(callee_code):
        return None
    return InlinePlan(
        func_version=_rt.code_version(callee_code),
        func_addr=0,
        callee=callee,
        callee_code=callee_code,
        base_depth=instr.stack_depth - n_in,
        n_in=n_in,
        argcount=callee_code.co_argcount,
        callee_nlocalsplus=callee_code.co_nlocals,
        callee_framesize=callee_code.co_nlocals + callee_code.co_stacksize,
        name_addrs=_name_addrs(callee, callee_code, cold),
        code_addr=id(callee_code),
        cold=cold,
        bound=bound,
        defaults_needed=callee_code.co_argcount - passed,
        pins=dicts or (),
        globals_addr=id(dicts[0]) if dicts is not None else 0,
        builtins_addr=id(dicts[1]) if dicts is not None else 0,
    )


def property_plan(
        instr: DecodedInstr,
        recv_type: type,
        name: str,
        *,
        allow_cold: bool = True,
) -> tuple[InlinePlan, object] | None:
    """
    The plan for splicing a property's getter at the plain-form LOAD_ATTR `instr` that reads `name` off `recv_type`
    (docs/52) - CPython's LOAD_ATTR_PROPERTY, inlined - plus the property object to pin; or None: the name must be a
    plain `property` with a plain-function getter of one parameter on a type that resolves attributes as `object` does.
    """

    prop = next((k.__dict__[name] for k in recv_type.__mro__ if name in k.__dict__), None)
    if type(prop) is not property or not isinstance(prop.fget, types.FunctionType):
        return None
    hooks = ('__getattribute__', '__getattr__')
    if any(h in k.__dict__ for k in recv_type.__mro__ if k is not object for h in hooks):
        return None  # the type resolves attributes its own way: the generic path keeps that
    fget = prop.fget
    code = fget.__code__
    if code.co_argcount != 1:
        return None
    inlinable = _inlinable_callee(code, allow_cold=allow_cold)
    if inlinable is None:
        return None
    callee, cold = inlinable
    version = _rt.type_version(recv_type)
    if not version:
        return None
    pins: list[object] = []
    value_attrs = _resolve_value_attrs(callee, code, recv_type, cold, pins)
    if not _rt.code_version(code):
        return None
    return InlinePlan(
        func_version=_rt.code_version(code),
        func_addr=id(fget),
        callee=callee,
        callee_code=code,
        base_depth=instr.stack_depth - 1,
        n_in=1,
        argcount=1,
        callee_nlocalsplus=code.co_nlocals,
        callee_framesize=code.co_nlocals + code.co_stacksize,
        name_addrs=_name_addrs(callee, code, cold),
        slot_attrs=_resolve_slot_attrs(callee, code, recv_type, cold) or None,
        value_attrs=value_attrs or None,
        cold=cold,
        property_version=version,
        pins=(*pins, fget.__globals__, _func_builtins(fget)),
        globals_addr=id(fget.__globals__),
        builtins_addr=id(_func_builtins(fget)),
    ), prop


def _plan_function_calls(
        decoded: DecodedCode,
        call_callees: dict[int, ResolvedCallee],
        plans: dict[int, InlinePlan],
        keepalive: list[object],
        *,
        allow_cold: bool,
        refused: dict[int, str] | None = None,
) -> None:
    # Function-call plans (docs/43): a CALL whose callee stayed one code object, called with exactly its positional
    # parameters and no receiver - or as a bound method of it (docs/50).
    for instr in decoded.instrs:
        if instr.opinfo.name != 'CALL' or (rc := call_callees.get(instr.offset)) is None:
            continue
        if (plan := function_call_plan(instr, rc.code, bound=rc.bound, allow_cold=allow_cold)) is not None:
            plans[instr.offset] = plan
            keepalive.append(rc.code)
        elif refused is not None:
            passed = instr.oparg + (1 if rc.bound else 0)
            refused[instr.offset] = 'a function: ' + (
                why_not_inlinable(rc.code) or
                ('more arguments than parameters' if passed > rc.code.co_argcount else 'refused'))


def inline_global_key(plan: InlinePlan, instr: DecodedInstr) -> tuple[int, int]:
    """The global-cache cell key for a LOAD_GLOBAL in an inlined body (docs/44): (callee code id, its offset)."""

    return (id(plan.callee_code), instr.offset)


def _instr_at(decoded: DecodedCode, offset: int) -> DecodedInstr | None:  # small helper for tests/diagnostics
    return next((
        i
        for b in decoded.blocks
        for i in b.instrs
        if i.offset == offset
    ), None)
