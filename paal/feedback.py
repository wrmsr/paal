"""
Type feedback: the first thread that lets the baseline tier *observe* the running program instead of merely executing it
- the seed of the optimizing tier. When a code object is compiled with feedback enabled, each instrumented site is given
one machine word *per observed operand* in a per-code feedback buffer, and the generated code writes the observed
operand type into it on every execution. The optimizer-to-be reads these back to specialize (e.g. an int+int BINARY_OP
-> a direct long add) behind a type guard.

The buffer is a plain ``bytearray`` whose data address is baked into the machine code as an immediate - the same "the
generated code touches CPython/paal memory by address" discipline used everywhere else in the tier. It is held alive by
the compiled code's metadata (which co_extra pins for exactly the code object's lifetime), so buffer and native code are
allocated and reaped together; nothing is global.

A *site* is one instrumented instruction (see ``INSTRUMENTED_OPS``); its operands are that op's size-1 input slots, in
stack order - so a BINARY_OP site has two operands (left, right), a UNARY_NEGATIVE site one. Each operand gets one
64-bit slot, a monomorphic-or-polymorphic state machine the generated code advances with two pointer compares and a
store:

    0                     : UNOBSERVED - the operand has not been seen yet
    1  (POLYMORPHIC)      : two or more distinct types seen - not worth specializing on
    else (a type pointer) : MONOMORPHIC - every execution so far saw this one type

A type pointer is never 0 or 1, so the three states never collide. Stored type pointers are *borrowed* (no refcount is
touched on the hot path): valid while an observed object of that type is alive. A readout never dereferences one: the
generated code notes each type with the runtime as it first stores its address (docs/63), the runtime holds what was
noted weakly, and an address is resolved against that - so a since-freed type reads back as ``None``, and so does an
address reused by anything else.

CALL sites (docs/43) record the callee's *code object* the same way - the callable's ``__code__`` when it is a plain
function, the class when it is one, the callable itself when it is a builtin function (docs/50), else POLYMORPHIC. Those
addresses are resolved only against objects the reader can vouch are alive: code objects the runtime compiled, live
types, and the handful of builtins it knows (``isinstance``, ``len``, ...); anything else reads back as ``None``.
"""
import builtins
import ctypes
import dataclasses as dc
import types
import typing as ta


##


POLYMORPHIC = 1  # slot sentinel: >= 2 distinct types observed
_WORD = 8        # bytes per operand slot


# opcodes the feedback pass instruments. Each records the observed type of *every* size-1 input operand (in stack
# order). Only generic-lowering-path ops with fixed value inputs are here; the bespoke ops (CALL/FOR_ITER/COMPARE_OP)
# would each need their own operand-locating logic. Grows as the optimizer learns to use more feedback.
INSTRUMENTED_OPS: frozenset[str] = frozenset({
    'BINARY_OP',
    'COMPARE_OP',
    'UNARY_NEGATIVE',
    'UNARY_INVERT',
    'UNARY_NOT',
    'TO_BOOL',
    'IS_OP',
    'CONTAINS_OP',
    'LOAD_ATTR',   # the receiver operand - profiles receiver types for the (future) method-call inline cache
    'STORE_ATTR',  # (value, owner) - the owner's type plans the attribute-store cache (docs/43)
    'DELETE_ATTR',  # (owner) - the owner's type plans an elided AttributeError (docs/54)
    'LOAD_SUPER_ATTR',  # (global_super, class, self) - self's type plans the super lookup (docs/54)
    'STORE_SUBSCR',  # (value, container, sub) - list[int] stores (docs/45)
    'GET_ITER',  # (iterable) - a loop made over a generator is stepped by resuming it directly (docs/80)
})

# opcodes whose single feedback word records the callee's code object instead of an operand type (docs/43)
CALLEE_OPS: frozenset[str] = frozenset({
    'CALL',
    'CALL_KW',  # (the callable sits first in its window too: a keyword call's class is a constructor splice's, docs/54)
})


@dc.dataclass(frozen=True)
class TypeFeedback:
    """A readout of one observed operand."""

    state: str                          # 'unobserved' | 'monomorphic' | 'bimorphic' | 'polymorphic'
    type: builtins.type | None = None   # the observed type when monomorphic and still resolvable
    type2: builtins.type | None = None  # the second type when bimorphic (a bimorphic site's `type` is the first)
    code: types.CodeType | None = None  # a CALL site's: the callee's code, when monomorphic and resolvable
    builtin: ta.Any = None              # a CALL site's: one of KNOWN_BUILTINS, when that was the callable
    bound: bool = False                 # a CALL site's: the callable was a bound method of a function running `code`
    addr: int = 0                       # a CALL site's: the recorded address when it resolved to nothing (docs/50)
    receiver: builtins.type | None = None  # a LOAD_ATTR site's: the one class the receiver was, itself (docs/52)
    # a CALL site's: the callable was an instance of `type` (not a function, class or builtin - a weakref, a callable
    # object; docs/53)
    instance: bool = False
    # a CALL site's: the callable was a builtin_function_or_method - a builtin or a bound builtin method - whichever one
    # (docs/54: called directly)
    c_function: bool = False

    @property
    def is_monomorphic(self) -> bool:
        return self.state == 'monomorphic'


@dc.dataclass(frozen=True)
class SiteFeedback:
    """A readout of one instrumented site: its op and one TypeFeedback per operand (stack order)."""

    offset: int                         # the site's bytecode offset
    op: str                             # the instrumented opcode name
    operands: tuple[TypeFeedback, ...]  # one per size-1 input (BINARY_OP: (left, right))

    @property
    def is_monomorphic(self) -> bool:
        # every operand has settled on a single type - the precondition for a guarded specialization
        return bool(self.operands) and all(o.is_monomorphic for o in self.operands)

    @property
    def left(self) -> TypeFeedback:
        return self.operands[0]

    @property
    def right(self) -> TypeFeedback:
        return self.operands[1]


@dc.dataclass(frozen=True)
class SiteSlots:
    """The buffer layout of one site: which words it owns."""

    op: str
    word_base: int  # index of the site's first operand word
    noperands: int  # number of operand words (contiguous from word_base)

    # a single-operand site that records up to TWO types (docs/43): word_base holds the first type seen, the next word
    # the second (or POLYMORPHIC once a third appears) - LOAD_ATTR, so a two-class call site can get a two-way cache
    bimorphic: bool = False


class Readout(ta.Protocol):
    """
    What the site planners (paal.sites) ask of an engine's profile, however it was recorded: each instrumented
    site's readout, by bytecode offset. The built-in tiers' `FeedbackBuffer` is one; an engine with a profile of
    its own gives its answers in these terms (paal.hir.profiling.reading).
    """

    def readout(
            self,
            resolve_code: ta.Callable[[int], types.CodeType | None] | None = None,
    ) -> dict[int, SiteFeedback]:
        ...


class FeedbackBuffer:
    """
    A per-code feedback buffer: one machine word per observed operand, addressed by the generated code via `addr`.

    Kept alive by the compiled code's metadata (co_extra), so its lifetime matches the native code that writes to it.
    Never resized after construction - the baked-in `addr` must stay valid - so its data pointer is stable.
    """

    def __init__(self, sites: ta.Mapping[int, SiteSlots], nwords: int) -> None:
        super().__init__()

        self._sites = dict(sites)
        self._buf = bytearray(nwords * _WORD)
        # A ctypes view over the bytearray: it both yields the stable data address and (while alive) pins the bytearray
        # against resize, so the address we bake in can never be invalidated. Held for the buffer's whole life.
        self._view = (ctypes.c_char * len(self._buf)).from_buffer(self._buf)
        self._addr = ctypes.addressof(self._view)

    @property
    def addr(self) -> int:
        return self._addr

    @property
    def sites(self) -> ta.Mapping[int, SiteSlots]:
        return self._sites

    def word_addr(self, word_index: int) -> int:
        """The address of a given operand word - baked into the generated code as an immediate."""

        return self._addr + word_index * _WORD

    def _word(self, index: int) -> int:
        base = index * _WORD
        return int.from_bytes(self._buf[base:base + _WORD], 'little')

    def readout(
            self,
            resolve_code: ta.Callable[[int], types.CodeType | None] | None = None,
    ) -> dict[int, SiteFeedback]:
        # resolve_code: address -> a code object the caller vouches is alive (CALL sites); None resolves none
        live = _NotedTypes()
        out: dict[int, SiteFeedback] = {}
        for offset, slots in self._sites.items():
            words = [self._word(slots.word_base + k) for k in range(slots.noperands)]
            if slots.op in CALLEE_OPS:
                operands = tuple(_read_callee(w, resolve_code, live) for w in words)
            elif slots.bimorphic:
                operands = (_read_bimorphic(words[0], self._word(slots.word_base + 1), live),)
            else:
                operands = tuple(_read_operand(w, live) for w in words)
            out[offset] = SiteFeedback(offset, slots.op, operands)
        return out


class TypeLookup(ta.Protocol):
    """address -> the live type there, or None (what a readout resolves recorded type pointers with)."""

    def get(self, addr: int, /) -> type | None: ...


def _read_operand(word: int, live: TypeLookup) -> TypeFeedback:
    if word == 0:
        return TypeFeedback('unobserved')
    if word == POLYMORPHIC:
        return TypeFeedback('polymorphic')
    return TypeFeedback('monomorphic', live.get(word))


def _read_bimorphic(first: int, second: int, live: TypeLookup) -> TypeFeedback:
    if first == 0:
        return TypeFeedback('unobserved')
    if second == 0:
        if first & CLASS_RECEIVER_BIT:  # the receiver was one class, recorded itself (docs/52)
            cls = live.get(first & ~CLASS_RECEIVER_BIT)
            return TypeFeedback('monomorphic', builtins.type(cls) if cls is not None else None, receiver=cls)
        return TypeFeedback('monomorphic', live.get(first))
    if second == POLYMORPHIC or first == POLYMORPHIC or (first | second) & CLASS_RECEIVER_BIT:
        return TypeFeedback('polymorphic')  # (two classes, or a class and an instance: nothing to plan on)
    return TypeFeedback('bimorphic', live.get(first), type2=live.get(second))


# The marks below are kept in bits 1 and 2 of a recorded address, and nowhere else: 8-byte alignment is all an address
# recorded here is sure of (bit 0 is POLYMORPHIC's). Objects from the allocator are 16-byte aligned, but a static type
# or method definition is a global of the interpreter, laid out by its linker: 32-byte aligned as gcc builds libpython
# for amd64 linux, 8-byte as clang builds it for macOS - where weakref.ref sits at 8 mod 16, and the bit 3 that once
# marked "an instance of" was part of its address. (A class called read as an instance of nothing, an instance called as
# one of the type eight bytes before: no weakref call was ever planned there.)

# A LOAD_ATTR site's word for a receiver that is itself a class (docs/52): the class's own address with this bit set, so
# a class receiver is told from an instance of its metaclass, and two classes count as two receivers.
CLASS_RECEIVER_BIT = 2


# A CALL site's word says what kind of callable it recorded in those two bits - a code, 0 to 3, not flags:
CALLEE_KIND_MASK = 6

# ... 0: a plain function (its code's address) or a class called (the class's own);

# ... a bound method (docs/50): its function's code address, marked. The plan then guards the method's __func__ and
# binds its __self__ as the body's first local.
BOUND_METHOD_BIT = 2

# ... a builtin function or a bound builtin method (docs/50, 54): the address of its PyMethodDef, marked - not the
# object's, which for a bound method (`d.get`) is a fresh allocation at each read. The reader resolves it against
# KNOWN_BUILTINS or settles for "a builtin, not one we plan" - never a function awaiting its compile.
BUILTIN_BIT = 4

# ... a callable that is none of the above - an instance of some class, a weakref (docs/53): its TYPE's address, marked
# with both, the same monomorphic-or-polymorphic machine.
INSTANCE_BITS = BOUND_METHOD_BIT | BUILTIN_BIT


def _cfunction_def(fn: ta.Any) -> int:
    # the PyMethodDef address of a builtin_function_or_method (PyCFunctionObject.m_ml), read where the layout says
    import ctypes  # noqa: PLC0415

    from .cpy.layout import object_layout  # noqa: PLC0415  (the runtime extension; imported lazily like _rt below)

    return ctypes.c_void_p.from_address(id(fn) + object_layout().cfunction_ml_offset).value or 0


# The builtin functions a CALL site's feedback resolves (docs/50): a recorded method-definition address is compared with
# these - never dereferenced. Each is static for the life of the process.
KNOWN_BUILTINS: ta.Mapping[int, ta.Any] = {
    _cfunction_def(builtins.isinstance): builtins.isinstance,
    _cfunction_def(builtins.len): builtins.len,
}


def _read_callee(
        word: int,
        resolve_code: ta.Callable[[int], types.CodeType | None] | None,
        live: TypeLookup,
) -> TypeFeedback:
    # a function's code, or - a class called (docs/45) - the class itself, or a known builtin (docs/50), when still
    # alive
    if word == 0:
        return TypeFeedback('unobserved')
    if word == POLYMORPHIC:
        return TypeFeedback('polymorphic')
    kind = word & CALLEE_KIND_MASK
    addr = word & ~CALLEE_KIND_MASK
    if kind == BOUND_METHOD_BIT:
        code = resolve_code(addr) if resolve_code is not None else None
        return TypeFeedback('monomorphic', None, code=code, bound=True) if code is not None else (
            TypeFeedback('monomorphic', None, addr=addr))
    if kind == BUILTIN_BIT:
        fn = KNOWN_BUILTINS.get(addr)
        return TypeFeedback('monomorphic', None, builtin=fn, c_function=True)  # (builtin None: not one of those)
    if kind == INSTANCE_BITS:
        return TypeFeedback('monomorphic', live.get(addr), instance=True)
    code = resolve_code(word) if resolve_code is not None else None
    if code is not None:
        return TypeFeedback('monomorphic', None, code=code)
    tp = live.get(word)
    return TypeFeedback('monomorphic', tp, addr=0 if tp is not None else word)


class _NotedTypes:
    """
    address -> the live type recorded there, by `get` - without dereferencing any recorded address: a borrowed type
    pointer in a feedback word may outlive its type, and its memory may since hold anything. The generated code notes
    each type with the runtime as it first stores its address into a word (docs/63), and the runtime holds what was
    noted weakly: an address resolves to the type noted at it while that type lives, and to nothing after. (It used
    to be looked up among every live type - object's subclass graph, walked inside a stop-the-world pause per readout,
    docs/45.) One answer per address per readout.
    """

    def __init__(self) -> None:
        super().__init__()

        from . import _rt  # noqa: PLC0415  (the runtime extension; feedback stays importable without it)

        # (a readout is a point of rest: the types noted since the last one are held weakly from here on - the
        # runtime's strong reference to a type just noted lasts no longer than to the next readout or poll)
        _rt.settle_noted_types()
        self._noted_type = _rt.noted_type
        self._seen: dict[int, type | None] = {}

    def get(self, addr: int) -> type | None:
        try:
            return self._seen[addr]
        except KeyError:
            tp = self._seen[addr] = self._noted_type(addr)
            return tp


def feedback_of(metadata: ta.Mapping[str, ta.Any] | None) -> FeedbackBuffer | None:
    if metadata is None:
        return None
    fb = metadata.get('feedback')
    return fb if isinstance(fb, FeedbackBuffer) else None
