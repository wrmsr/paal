import os
import sys
import types
import typing as ta

from . import _rt
from . import diag
from . import hookless as hookless_session
from .codeinfo import CodeInfo
from .compiler import CompileFailure
from .config import Config
from .engines import DEFAULT_ENGINE
from .engines import get_engine
from .runtime import configure_runtime
from .runtime import configure_runtime_reclaim
from .runtime import get_runtime_compile_failure
from .runtime import get_runtime_compiled_metadata
from .runtime import shutdown_runtime
from .runtime import start_runtime


##


def _as_code(obj: ta.Any) -> types.CodeType:
    if isinstance(obj, types.CodeType):
        return obj

    code = getattr(obj, '__code__', None)
    if isinstance(code, types.CodeType):
        return code

    raise TypeError('expected a code object or function-like object with __code__')


##
# Readonly


def get_build_info() -> dict[str, ta.Any]:
    return _rt.get_build_info()


def code_arena_stats() -> dict[str, ta.Any]:
    return _rt.code_arena_stats()


def reclaim_code_memory(*, force_poll: bool = True, release_reserve: bool = False) -> dict[str, int]:
    return _rt.reclaim_code_memory(force_poll=force_poll, release_reserve=release_reserve)


def get_code_state(obj: ta.Any) -> dict[str, ta.Any]:
    return _rt.get_code_state(_as_code(obj))


def get_compile_failure(obj: ta.Any) -> CompileFailure | None:
    return get_runtime_compile_failure(_as_code(obj))


def get_compiled_metadata(obj: ta.Any) -> ta.Mapping[str, ta.Any] | None:
    return get_runtime_compiled_metadata(_as_code(obj))


def is_compiled(obj: ta.Any) -> bool:
    return get_code_state(obj)['state'] == 'READY'


def get_code_info(obj: ta.Any) -> CodeInfo:
    return CodeInfo.from_raw(_rt.get_code_info(_as_code(obj)))


##
# Mutators


# The engine an install() that names none gets, when a test harness set one (the test suite's --engine switch runs
# the suite under another engine): None outside such a run (falling back to DEFAULT_ENGINE).
_default_engine: str | None = None


def set_default_engine(name: str | None) -> None:
    global _default_engine  # noqa: PLW0603
    if name is not None:
        get_engine(name)  # (no such engine: said now)
    _default_engine = name


def get_default_engine() -> str | None:
    return _default_engine


# Whether an install() that does not say - of an engine that can be - is installed with no eval-frame hook
# (paal.hookless). For the tests' harness (conftest.py, --hookless), like the default engine.
_default_hookless: bool = False


def set_default_hookless(hookless: bool) -> None:
    global _default_hookless  # noqa: PLW0603
    _default_hookless = hookless


# ... and whether such installs give compiled functions direct entries (docs/80): None defaults to True for hir.
_default_direct_entries: bool | None = None


def set_default_direct_entries(direct_entries: bool) -> None:
    global _default_direct_entries  # noqa: PLW0603
    _default_direct_entries = direct_entries


# the engine of the session last installed in this process, once there has been one
_session_engine: list[str] = []


DEFAULT_THRESHOLD = 10
DEFAULT_COMPILE_WORKERS = 0
DEFAULT_SELF_THRESHOLD = 1000
DEFAULT_SELF_INTERLEAVE = 0
DEFAULT_SELF_MAX_BYTECODE = 4096
DEFAULT_RECLAIM_CODE = False
DEFAULT_MAX_CODE_BYTES = 0


def _self_accel_prefixes() -> tuple[str, ...]:
    """
    Filename prefixes of the hot backend packages eligible for live self-acceleration on `paal-scratch` threads.
    Covers `qbe`, `asm`, `cpy`, and `mir` (~73% of total HIR compile time / ~92% of Python compile time in ~480
    functions), while excluding `hir` (1,200+ lower-ROI functions that cause cold-start self-compile cascades),
    runtime/coordinator/clean/vault/llpy/rote/viz/test glue, and stdlib.
    """

    root = os.path.dirname(_as_code(install).co_filename)
    sep = os.sep
    return tuple(
        os.path.join(root, sub) + sep
        for sub in ('qbe', 'asm', 'cpy', 'mir')
    )


def install(
        *,
        threshold: int = DEFAULT_THRESHOLD,
        call_stats: bool = False,
        compile_workers: int = DEFAULT_COMPILE_WORKERS,
        engine: str | None = None,
        hookless: bool | None = None,
        direct_entries: bool | None = None,
        self_accel: bool = False,
        self_threshold: int = DEFAULT_SELF_THRESHOLD,
        self_interleave: int = DEFAULT_SELF_INTERLEAVE,
        self_max_bytecode: int = DEFAULT_SELF_MAX_BYTECODE,
        reclaim_code: bool | None = None,
        max_code_bytes: int = DEFAULT_MAX_CODE_BYTES,
        code_high_watermark_bytes: int = 0,
        code_low_watermark_bytes: int = 0,
        code_evict_idle_s: float = 0.0,
) -> None:
    # call_stats=True counts every native call in get_code_state()['native_calls'] (tests use it to prove code ran
    # native). Off by default: a per-call store to shared state costs scaling under free threading.
    #
    # engine='name' installs an engine (paal.engines) behind the same hook, queue and compile threads. None uses the
    # harness override if set, else DEFAULT_ENGINE ('hir').
    #
    # hookless=True installs no eval-frame hook (paal.hookless, docs/74): compiled code is reached through each
    # function's own vectorcall, and the interpreter's frames are counted by sys.monitoring. Said at install, for the
    # session; for an engine whose code can be entered that way (it says so: `hookless` - paal.hir).
    engine_name = engine if engine is not None else (_default_engine or DEFAULT_ENGINE)
    eng = get_engine(engine_name)
    if hookless is None:
        hookless = _default_hookless and bool(getattr(eng, 'hookless', False))
    if hookless and not getattr(eng, 'hookless', False):
        raise ValueError('hookless=True is for an engine whose code can be entered with no hook (engine="hir")')
    if self_accel and not hasattr(eng, 'direct_entries'):
        raise ValueError('self_accel=True is only supported with the hir engine (engine="hir")')
    if self_accel and hookless:
        raise ValueError('self_accel=True is not supported with hookless=True')
    if self_max_bytecode < 0:
        raise ValueError('self_max_bytecode must be >= 0')
    if max_code_bytes < 0 or code_high_watermark_bytes < 0 or code_low_watermark_bytes < 0:
        raise ValueError('code cache budget byte parameters must be >= 0')
    if code_evict_idle_s < 0:
        raise ValueError('code_evict_idle_s must be >= 0')
    if reclaim_code is False and max_code_bytes > 0:
        raise ValueError('max_code_bytes > 0 requires reclaim_code=True')
    effective_reclaim_code = (
        bool(reclaim_code) if reclaim_code is not None else (DEFAULT_RECLAIM_CODE or max_code_bytes > 0)
    )
    evict_idle_ns = int(code_evict_idle_s * 1_000_000_000)
    # direct_entries=True (docs/80; engine='hir'): a compiled function gets an entry of its own that a compiled
    # caller calls with the call's window - the callee makes its frame, where the runtime made it and asked its eight
    # questions first. Not with call_stats, which counts every call.
    if direct_entries is None:
        direct_entries = (
            (_default_direct_entries if _default_direct_entries is not None else True) and
            hasattr(eng, 'direct_entries')
        )
    if direct_entries and not hasattr(eng, 'direct_entries'):
        raise ValueError('direct_entries=True is for the hir engine (engine="hir")')
    if hasattr(eng, 'direct_entries'):
        setattr(eng, 'direct_entries', bool(direct_entries) and not call_stats)
    configure_runtime(engine=eng)
    configure_runtime_reclaim(effective_reclaim_code)
    _rt.set_diagnostics(attr_misses=diag.get().attr_misses)  # (counting in a C fallback: no effect on the code)
    #
    # compile_workers=N runs N compile threads, each with a text-stage worker subprocess (docs/54): N compiles at
    # once through qbe and asm, so a program reaches its steady state sooner. Default 0: one thread, in-process.
    #
    # What a session compiled, the next reuses as it is - unless the next is another engine's: then the code is not
    # what this engine would have made, and the runtime counts each function, and has it compiled, again (`fresh`).
    fresh = False
    if not _rt.is_installed():
        fresh = bool(_session_engine) and _session_engine[0] != engine_name
        _session_engine[:] = [engine_name]
    # Start compile worker threads BEFORE enabling the eval-frame hook so worker bootstrap frames
    # (`threading.Thread._bootstrap*`, `run`, `JitRuntime._run`) already have `paal_rt_tls_disabled = True` and never
    # enter `paal_eval_frame` or enqueue stdlib `threading` internals for compilation.
    from .clean import disable_scratch_runner_code  # noqa: PLC0415
    from .runtime import _RUNTIME  # noqa: PLC0415

    # Reject toggling self_accel while an active session is installed (matches hookless mode switching); after a bare
    # `uninstall()` from `self_accel=False`, recycle idle workers if the new install switches `self_accel`.
    workers_alive = _RUNTIME._thread is not None and _RUNTIME._thread.is_alive()  # noqa: SLF001
    if workers_alive and _RUNTIME.self_accel != bool(self_accel):
        if _rt.is_installed():
            raise RuntimeError(
                'paal is already installed with a different self_accel mode: shut it down before switching',
            )
        shutdown_runtime()

    start_runtime(compile_workers, self_accel=self_accel)
    # Keep the eval-frame hook disabled on the installing thread while completing install teardown/setup so
    # internal setup helpers (`disable_scratch_runner_code`, `_refresh_st_head_if_idle`) never enqueue themselves.
    _rt.set_thread_disabled(True)
    try:
        try:
            if hookless:
                _rt.install(
                    threshold=threshold,
                    call_stats=call_stats,
                    fresh=fresh,
                    hookless=True,
                    monitoring_disable=sys.monitoring.DISABLE,
                    max_code_bytes=max_code_bytes,
                    high_watermark_bytes=code_high_watermark_bytes,
                    low_watermark_bytes=code_low_watermark_bytes,
                    evict_idle_ns=evict_idle_ns,
                )
                if _rt.entry_mode() != 'vectorcall':
                    raise RuntimeError(
                        'paal is installed with its eval-frame hook: shut it down before installing without',
                    )
                try:
                    hookless_session.begin()
                except BaseException:
                    # (the optimizer's monitoring tool id is somebody else's: nothing is left installed)
                    _rt.uninstall()
                    raise
            else:
                _rt.install(
                    threshold=threshold,
                    call_stats=call_stats,
                    fresh=fresh,
                    self_threshold=self_threshold,
                    self_prefixes=_self_accel_prefixes() if self_accel else None,
                    self_interleave=self_interleave if self_accel else 0,
                    self_max_bytecode=self_max_bytecode,
                    max_code_bytes=max_code_bytes,
                    high_watermark_bytes=code_high_watermark_bytes,
                    low_watermark_bytes=code_low_watermark_bytes,
                    evict_idle_ns=evict_idle_ns,
                )
                if _rt.entry_mode() != 'hook':
                    raise RuntimeError(
                        'paal is installed with no eval-frame hook: shut it down before installing with one',
                    )
        except BaseException:
            if not _rt.is_installed():
                shutdown_runtime()
            raise
        _rt.disable_code(_RUNTIME._run.__code__)  # noqa: SLF001
        disable_scratch_runner_code()
        _RUNTIME._refresh_st_head_if_idle()  # noqa: SLF001
    finally:
        _rt.set_thread_disabled(False)


def install_from_config(cfg: Config) -> None:
    install(
        engine=cfg.engine,
        hookless=cfg.hookless,
        direct_entries=cfg.direct_entries,
        threshold=cfg.threshold if cfg.threshold is not None else DEFAULT_THRESHOLD,
        compile_workers=cfg.compile_workers if cfg.compile_workers is not None else DEFAULT_COMPILE_WORKERS,
        self_accel=bool(cfg.self_accel),
        reclaim_code=cfg.reclaim_code,
        max_code_bytes=cfg.max_code_bytes if cfg.max_code_bytes is not None else DEFAULT_MAX_CODE_BYTES,
    )


def uninstall() -> None:
    from .runtime import _RUNTIME  # noqa: PLC0415

    configure_runtime_reclaim(False)
    if _RUNTIME.self_accel:
        # Stop self-accel compile/scratch threads before tearing down the eval-frame hook so no in-flight native
        # compiler frame races with uninstall or persists into a later session with different worker settings.
        shutdown_runtime()
    hookless_session.end()
    _rt.uninstall()


def shutdown() -> None:
    shutdown_runtime()
    uninstall()


def is_installed() -> bool:
    return _rt.is_installed()


def disable_code(obj: ta.Any) -> None:
    _rt.disable_code(_as_code(obj))


def take_compile_request(*, timeout: float | None = None) -> types.CodeType | None:
    return _rt.take_compile_request(timeout=timeout)


def enqueue_compile_request(obj: ta.Any) -> bool:
    return _rt.enqueue_compile_request(_as_code(obj))
