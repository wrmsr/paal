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
touched on the hot path): valid while an observed object of that type is alive. Builtin types are immortal, so the
common case (int/float/str/...) is always resolvable; a since-freed user type reads back as ``None`` rather than
resurrecting a dangling pointer.
"""
import builtins
import ctypes
import dataclasses as dc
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
})


@dc.dataclass(frozen=True)
class TypeFeedback:
    """A readout of one observed operand."""

    state: str                         # 'unobserved' | 'monomorphic' | 'polymorphic'
    type: builtins.type | None = None  # the observed type when monomorphic and still resolvable

    @property
    def is_monomorphic(self) -> bool:
        return self.state == 'monomorphic'


@dc.dataclass(frozen=True)
class SiteFeedback:
    """A readout of one instrumented site: its op and one TypeFeedback per operand (stack order)."""

    offset: int                          # the site's bytecode offset
    op: str                              # the instrumented opcode name
    operands: tuple[TypeFeedback, ...]   # one per size-1 input (BINARY_OP: (left, right))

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
    word_base: int   # index of the site's first operand word
    noperands: int   # number of operand words (contiguous from word_base)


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

    def readout(self) -> dict[int, SiteFeedback]:
        out: dict[int, SiteFeedback] = {}
        for offset, slots in self._sites.items():
            operands = tuple(
                _read_operand(self._word(slots.word_base + k))
                for k in range(slots.noperands)
            )
            out[offset] = SiteFeedback(offset, slots.op, operands)
        return out


def _read_operand(word: int) -> TypeFeedback:
    if word == 0:
        return TypeFeedback('unobserved')
    if word == POLYMORPHIC:
        return TypeFeedback('polymorphic')
    return TypeFeedback('monomorphic', _resolve_type(word))


def _resolve_type(addr: int) -> type | None:
    # Resolve a borrowed type pointer back to the type object. Safe for the immortal builtin types that dominate real
    # feedback; a since-freed user type is reported as None (the readout still shows 'monomorphic' with no type).
    try:
        obj = ctypes.cast(addr, ctypes.py_object).value
    except (ValueError, SystemError):
        return None
    return obj if isinstance(obj, type) else None


def feedback_of(metadata: ta.Mapping[str, ta.Any] | None) -> FeedbackBuffer | None:
    if metadata is None:
        return None
    fb = metadata.get('feedback')
    return fb if isinstance(fb, FeedbackBuffer) else None
