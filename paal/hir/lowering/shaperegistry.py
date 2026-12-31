"""
Per-engine registry mapping compiled code `state_addr`s to published `UnboxedRetShape`s.

Synchronized with `_rt.set_unboxed_entry` by the owning engine (`HirEngine`) and injected into lifting via
`LiftCallbacks` / `CompilePolicy` so no process-global mutable table is needed.
"""
import threading
import types
import typing as ta
import weakref


if ta.TYPE_CHECKING:
    from ..ir.ops import UnboxedRetShape


##


def _discard_unboxed_ret_shape(
        reg_ref: weakref.ref[UnboxedShapeRegistry],
        state_addr: int,
        sig: int,
) -> None:
    reg = reg_ref()
    if reg is not None:
        reg._discard(state_addr, sig)  # noqa: SLF001


class UnboxedShapeRegistry:
    """Thread-safe, weakly-finalized mapping from code `state_addr` to `(unboxed_sig, UnboxedRetShape)`."""

    def __init__(self) -> None:
        super().__init__()

        self._lock = threading.Lock()
        self._shapes: dict[int, tuple[int, weakref.ref[types.CodeType], UnboxedRetShape]] = {}
        self._finalizers: dict[int, weakref.finalize] = {}

    def _discard(self, state_addr: int, sig: int) -> None:
        with self._lock:
            cur = self._shapes.get(state_addr)
            if cur is not None and cur[0] == sig:
                self._shapes.pop(state_addr, None)
                self._finalizers.pop(state_addr, None)

    def register(
            self,
            code: types.CodeType,
            state_addr: int,
            sig: int,
            shape: UnboxedRetShape | None,
    ) -> None:
        """Publish (or clear) the `UnboxedRetShape` for `state_addr` synchronized with `_rt.set_unboxed_entry`."""

        if not state_addr:
            return
        with self._lock:
            if sig <= 0 or shape is None:
                self._shapes.pop(state_addr, None)
                fin = self._finalizers.pop(state_addr, None)
                if fin is not None:
                    fin.detach()
                return

            old_fin = self._finalizers.pop(state_addr, None)
            if old_fin is not None:
                old_fin.detach()
            self._shapes[state_addr] = (sig, weakref.ref(code), shape)
            self._finalizers[state_addr] = weakref.finalize(
                code,
                _discard_unboxed_ret_shape,
                weakref.ref(self),
                state_addr,
                sig,
            )

    def lookup(self, state_addr: int, expected_sig: int) -> UnboxedRetShape | None:
        """Return the published `UnboxedRetShape` for `state_addr` if it still matches `expected_sig`, else `None`."""

        if not state_addr or expected_sig <= 0:
            return None
        with self._lock:
            entry = self._shapes.get(state_addr)
            if entry is None:
                return None
            sig, code_ref, shape = entry
            if sig != expected_sig or code_ref() is None:
                return None
            return shape

    def clear(self) -> None:
        """Detach all finalizers and drop all published shapes."""

        with self._lock:
            for fin in self._finalizers.values():
                fin.detach()
            self._finalizers.clear()
            self._shapes.clear()
