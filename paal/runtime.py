import threading
import types
import typing as ta

from . import _rt
from .baseline.tier import BaselineCompiler
from .compiler import CompileFailure


##


class JitRuntime:
    def __init__(
            self,
            *,
            compiler: BaselineCompiler | None = None,
    ) -> None:
        super().__init__()

        self._compiler = compiler if compiler is not None else BaselineCompiler()
        self._lock = threading.RLock()
        self._failures: dict[types.CodeType, CompileFailure] = {}
        self._compiled_metadata: dict[types.CodeType, ta.Mapping[str, ta.Any]] = {}
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def _run(self) -> None:
        _rt.set_thread_disabled(True)
        try:
            while not self._stop_event.is_set():
                code = _rt.take_compile_request()
                if code is None:
                    self._stop_event.wait(0.01)
                    continue

                self._compile_one(code)
        finally:
            _rt.set_thread_disabled(False)

    def _compile_one(self, code: types.CodeType) -> None:
        compiled = self._compiler.compile(code)
        if isinstance(compiled, CompileFailure):
            with self._lock:
                self._failures[code] = compiled
                self._compiled_metadata.pop(code, None)
            _rt.mark_failed(code, compiled.reason)
            return

        with self._lock:
            self._failures.pop(code, None)
            self._compiled_metadata[code] = compiled.metadata
        _rt.attach_code(code, compiled.mem, 0, compiled.metadata)

    def get_compile_failure(self, code: types.CodeType) -> CompileFailure | None:
        with self._lock:
            return self._failures.get(code)

    def get_compiled_metadata(self, code: types.CodeType) -> ta.Mapping[str, ta.Any] | None:
        with self._lock:
            return self._compiled_metadata.get(code)

    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return

            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run,
                name='paal-jit',
                daemon=True,
            )
            self._thread.start()

    def shutdown(self) -> None:
        with self._lock:
            thread = self._thread
            self._thread = None

            self._stop_event.set()

        if thread is not None:
            thread.join(timeout=5.0)
            if thread.is_alive():
                raise RuntimeError('paal JIT thread did not stop')


_RUNTIME: JitRuntime = JitRuntime()


##


def start_runtime() -> None:
    _RUNTIME.start()


def shutdown_runtime() -> None:
    _RUNTIME.shutdown()


def get_runtime_compile_failure(code: types.CodeType) -> CompileFailure | None:
    return _RUNTIME.get_compile_failure(code)


def get_runtime_compiled_metadata(code: types.CodeType) -> ta.Mapping[str, ta.Any] | None:
    return _RUNTIME.get_compiled_metadata(code)
