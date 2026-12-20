"""
A session with no eval-frame hook (docs/74).

With the hook, CPython hands every frame it is about to run to the runtime - and, because a hook is installed at all,
stops pushing frames in line: every call of every function, compiled or not, goes through C. Without it, the
interpreter runs as it does with no JIT, and a function's compiled code is reached through the function: its
`vectorcall` is the JIT entry (`paal_vectorcall_entry`, `_rt`), which pushes the frame and runs the code.

Two things the hook did then need another way:

- Counting. `sys.monitoring`'s PY_START, for the tool id the interpreter reserves for an optimizer, calls
  `_rt.hookless_start` whenever the interpreter starts a frame. It counts the frame's code toward a compile as the
  hook did - and, where the code is compiled already, puts the frame's function down to be given the entry.
- Giving a function the entry. Storing to `vectorcall` while other threads may be calling the function is not a
  race to wave through (CPython's own PyFunction_SetVectorcall stops the world: gh-154821). So the functions put
  down wait, and the compile thread - no thread of its own - gives them all the entry inside one stop-the-world, at
  most every `SWAP_EVERY_S`, and only when some are waiting (`_rt.swap_vectorcalls`).

What stays the interpreter's: a generator's or a coroutine's body. Its frames are resumed by `gen_send_ex2`, which
knows nothing of a function's entry - only the hook sees those. A program that lives in coroutines wants the hook.
"""
import sys

from . import _rt
from .bytecode import monitoring


##


TOOL = sys.monitoring.OPTIMIZER_ID
_NAME = __name__.partition('.')[0]

# functions waiting to be given the entry are given it at most this often, all at once
SWAP_EVERY_S = 0.05


class HooklessSession:
    """Instance-owned lifecycle controller for hookless `sys.monitoring` frame counting."""

    def __init__(self) -> None:
        super().__init__()

        self._active: bool = False

    def is_active(self) -> bool:
        return self._active

    def begin(self) -> None:
        """Start counting the interpreter's frames (the session is installed with no hook)."""

        if self._active:
            return

        mon = sys.monitoring
        if mon.get_tool(TOOL) != _NAME:  # (ours already: a begin() that did not get to its end - exception/signal)
            mon.use_tool_id(TOOL, _NAME)
        try:
            mon.register_callback(TOOL, mon.events.PY_START, _rt.hookless_start)
            # (the compiler is not to take our own counting for somebody wanting the code's events)
            monitoring.OWN_MONITORING[TOOL] = mon.events.PY_START
            mon.set_events(TOOL, mon.events.PY_START)
        except BaseException:
            self._release()
            raise
        self._active = True

    def end(self) -> None:
        if not self._active and sys.monitoring.get_tool(TOOL) != _NAME:
            return
        self._release()

    def _release(self) -> None:
        mon = sys.monitoring
        try:
            if mon.get_tool(TOOL) == _NAME:
                mon.set_events(TOOL, 0)
                mon.register_callback(TOOL, mon.events.PY_START, None)
                mon.free_tool_id(TOOL)
        finally:
            monitoring.OWN_MONITORING.pop(TOOL, None)
            self._active = False

    def swap_due(self, last: float, now: float) -> bool:
        """Whether the compile thread should give the waiting functions the entry now."""

        return self._active and now - last >= SWAP_EVERY_S and _rt.pending_swaps() > 0


##
# Default-runtime convenience wrappers


def _default_session() -> HooklessSession:
    from .runtime import _RUNTIME  # noqa: PLC0415

    return _RUNTIME.hookless_session


def is_active() -> bool:
    return _default_session().is_active()


def begin() -> None:
    _default_session().begin()


def end() -> None:
    _default_session().end()


def swap_due(last: float, now: float) -> bool:
    return _default_session().swap_due(last, now)
