"""Runtime compile lifecycle trace events and thread-safe listener dispatch."""
import threading
import types
import typing as ta


class RuntimeTraceEvent(ta.NamedTuple):
    """Compile lifecycle event delivered to `TraceListener` callbacks."""

    kind: str  # 'compiled' | 'failed' | 'evicted'
    code: types.CodeType
    payload: ta.Any
    is_self: bool = False


# Observer callback for compile lifecycle events.
TraceListener: ta.TypeAlias = ta.Callable[[RuntimeTraceEvent], None]


##


class TraceBus:
    """Thread-safe observer bus isolating compile lifecycle listeners from runtime execution."""

    __slots__ = ('_lock', '_listeners')

    def __init__(self) -> None:
        super().__init__()

        self._lock = threading.Lock()
        self._listeners: tuple[TraceListener, ...] = ()

    @property
    def has_listeners(self) -> bool:
        return bool(self._listeners)

    def __len__(self) -> int:
        with self._lock:
            return len(self._listeners)

    def add(self, listener: TraceListener) -> None:
        with self._lock:
            if listener not in self._listeners:
                self._listeners = (*self._listeners, listener)

    def remove(self, listener: TraceListener) -> None:
        with self._lock:
            self._listeners = tuple(fn for fn in self._listeners if fn != listener)

    def notify(self, event: RuntimeTraceEvent) -> None:
        listeners = self._listeners
        if not listeners:
            return
        for fn in listeners:
            try:
                fn(event)
            except Exception:  # noqa: BLE001, S110
                pass

    def reset_lock_after_fork(self) -> None:
        self._lock = threading.Lock()
