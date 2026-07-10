"""
Type feedback: the first thread that lets the baseline tier *observe* the running program instead of merely executing
it - the seed of the optimizing tier. When a code object is compiled with feedback enabled, each instrumented site (v1:
every BINARY_OP) is given one machine word in a per-code feedback buffer, and the generated code writes the observed
operand type into it on every execution. The optimizer-to-be reads these back to specialize (e.g. int+int -> a direct
long add) with a guard.

The buffer is a plain ``bytearray`` whose data address is baked into the machine code as an immediate - the same "the
generated code touches CPython/paal memory by address" discipline used everywhere else in the tier. It is held alive by
the compiled code's metadata (which co_extra pins for exactly the code object's lifetime), so buffer and native code are
allocated and reaped together; nothing is global.

Slot encoding (one 64-bit word per site), a monomorphic-or-polymorphic state machine the generated code advances with
two pointer compares and a store:

    0                     : UNOBSERVED - the site has not run yet
    1  (POLYMORPHIC)      : two or more distinct types seen - not worth specializing on
    else (a type pointer) : MONOMORPHIC - every execution so far saw this one type

A type pointer is never 0 or 1, so the three states never collide. Stored type pointers are *borrowed* (no refcount is
touched on the hot path): valid while an observed object of that type is alive. Builtin types are immortal, so the
common case (int/float/str/...) is always resolvable; a since-freed user type reads back as ``<unknown 0x...>`` rather
than resurrecting a dangling pointer.
"""
import ctypes
import dataclasses as dc
import typing as ta


##


POLYMORPHIC = 1  # slot sentinel: >= 2 distinct types observed
_WORD = 8        # bytes per site slot


@dc.dataclass(frozen=True)
class TypeFeedback:
    """A readout of one instrumented site."""

    offset: int                          # the site's bytecode offset (BINARY_OP's position in the code)
    state: str                           # 'unobserved' | 'monomorphic' | 'polymorphic'
    type: type | None = None             # the observed type when monomorphic and still resolvable

    @property
    def is_monomorphic(self) -> bool:
        return self.state == 'monomorphic'


class FeedbackBuffer:
    """
    A per-code feedback buffer: one machine word per instrumented site, addressed by the generated code via `addr`.

    Kept alive by the compiled code's metadata (co_extra), so its lifetime matches the native code that writes to it.
    Never resized after construction - the baked-in `addr` must stay valid - so its data pointer is stable.
    """

    def __init__(self, sites: ta.Mapping[int, int]) -> None:
        super().__init__()

        # sites: bytecode offset -> slot index. The buffer is one word per distinct slot.
        self._sites = dict(sites)
        n = len(self._sites)
        self._buf = bytearray(n * _WORD)
        # A ctypes view over the bytearray: it both yields the stable data address and (while alive) pins the bytearray
        # against resize, so the address we bake in can never be invalidated. Held for the buffer's whole life.
        self._view = (ctypes.c_char * len(self._buf)).from_buffer(self._buf)
        self._addr = ctypes.addressof(self._view)

    @property
    def addr(self) -> int:
        return self._addr

    @property
    def sites(self) -> ta.Mapping[int, int]:
        return self._sites

    def _slot(self, index: int) -> int:
        base = index * _WORD
        return int.from_bytes(self._buf[base:base + _WORD], 'little')

    def readout(self) -> dict[int, TypeFeedback]:
        out: dict[int, TypeFeedback] = {}
        for offset, index in self._sites.items():
            word = self._slot(index)
            if word == 0:
                out[offset] = TypeFeedback(offset, 'unobserved')
            elif word == POLYMORPHIC:
                out[offset] = TypeFeedback(offset, 'polymorphic')
            else:
                out[offset] = TypeFeedback(offset, 'monomorphic', _resolve_type(word))
        return out


def _resolve_type(addr: int) -> type | None:
    # Resolve a borrowed type pointer back to the type object. Safe for the immortal builtin types that dominate real
    # feedback; a since-freed user type is reported as None (the readout still shows 'monomorphic' with no type).
    try:
        obj = ctypes.cast(addr, ctypes.py_object).value
    except (ValueError, SystemError):
        return None
    return obj if isinstance(obj, type) else None


def build_sites(offsets: ta.Iterable[int]) -> dict[int, int]:
    """Assign each instrumented bytecode offset a dense slot index (compile-time, deterministic order)."""
    return {off: i for i, off in enumerate(offsets)}


# opcodes the v1 feedback pass instruments (records the left operand's type). Kept small and explicit; grows as the
# optimizer learns to use more feedback.
INSTRUMENTED_OPS: frozenset[str] = frozenset({'BINARY_OP'})


def instrumented_offsets(opcodes_by_offset: ta.Iterable[tuple[int, str]]) -> list[int]:
    return [off for off, name in opcodes_by_offset if name in INSTRUMENTED_OPS]


def feedback_of(metadata: ta.Mapping[str, ta.Any] | None) -> FeedbackBuffer | None:
    if metadata is None:
        return None
    fb = metadata.get('feedback')
    return fb if isinstance(fb, FeedbackBuffer) else None
