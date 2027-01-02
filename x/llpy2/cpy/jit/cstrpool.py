"""
Thread-safe, constructor-injected NUL-terminated C-string pin pool (`CStrPinPool`) for `MirEmitter`.

Replaces process-global `_PINNED_CSTRS` caches with an explicit instance owned by `Llpy2JitAdapter`.
"""
import ctypes
import threading


##


class CStrPinPool:
    """Pins NUL-terminated UTF-8 byte buffers in process memory and returns their stable raw addresses."""

    def __init__(self) -> None:
        super().__init__()

        self._lock = threading.Lock()
        self._bufs: dict[str, tuple[ctypes.Array[ctypes.c_char], int]] = {}

    def pin(self, text: str) -> int:
        existing = self._bufs.get(text)
        if existing is not None:
            return existing[1]

        with self._lock:
            existing = self._bufs.get(text)
            if existing is not None:
                return existing[1]

            buf = ctypes.create_string_buffer(text.encode('utf-8'))
            addr = ctypes.addressof(buf)
            self._bufs[text] = (buf, addr)
            return addr

    def __call__(self, text: str) -> int:
        return self.pin(text)

    def clear(self) -> None:
        with self._lock:
            self._bufs.clear()

    def __len__(self) -> int:
        return len(self._bufs)
