import os
import sys
import types
import typing as ta

from . import __about__ as _about
from . import _rt
from .engines import DEFAULT_ENGINE
from .runtime import _RUNTIME
from .runtime import configure_runtime
from .runtime import configure_runtime_reclaim
from .runtime import disable_runtime_control_code
from .runtime import get_runtime_compile_failure
from .runtime import get_runtime_compiled_metadata
from .runtime import shutdown_runtime
from .runtime import start_runtime
from .workers.threads import disable_scratch_runner_code
lazy from . import diag
lazy from .codeinfo import CodeInfo
lazy from .compiler import CompileFailure
lazy from .config import DEFAULT_RELEASE_VAULT_CONFIG
lazy from .config import CodeReclaimConfig
lazy from .config import DebugConfig
lazy from .config import InstallConfig
lazy from .config import SelfAccelMode
lazy from .config import VaultConfig
lazy from .config import normalize_self_accel
lazy from .utils import dataclasses as dc


if ta.TYPE_CHECKING:
    from .diag import Diagnostics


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


def set_default_engine(name: str | None) -> None:
    if name is not None:
        _RUNTIME.engines.check_exists(name)  # (no such engine: said now)
    _RUNTIME.default_engine = name


def get_default_engine() -> str | None:
    return _RUNTIME.default_engine


def set_default_hookless(hookless: bool) -> None:
    _RUNTIME.default_hookless = hookless


def get_default_hookless() -> bool:
    return _RUNTIME.default_hookless


def set_default_direct_entries(direct_entries: bool) -> None:
    _RUNTIME.default_direct_entries = direct_entries


def get_default_direct_entries() -> bool | None:
    return _RUNTIME.default_direct_entries


def set_default_memory_model(memory_model: ta.Literal['strict', 'relaxed'] | None) -> None:
    if memory_model is not None and memory_model not in ('strict', 'relaxed'):
        raise ValueError(f'memory_model must be "strict" or "relaxed", got {memory_model!r}')
    _RUNTIME.default_memory_model = memory_model


def get_default_memory_model() -> ta.Literal['strict', 'relaxed'] | None:
    return _RUNTIME.default_memory_model


def force_fresh_next_session() -> None:
    _RUNTIME.force_fresh_next_session()


DEFAULT_THRESHOLD = 10
DEFAULT_COMPILE_WORKERS = 0
DEFAULT_SELF_THRESHOLD = 1000
DEFAULT_SELF_INTERLEAVE = 0
DEFAULT_SELF_MAX_BYTECODE = 4096
DEFAULT_SELF_PACKAGES: tuple[str, ...] = ('qbe', 'asm', 'cpy', 'mir', 'utils.collections.ints')
DEFAULT_RECLAIM_CODE = False
DEFAULT_MAX_CODE_BYTES = 0
DEFAULT_MEMORY_MODEL: ta.Literal['strict', 'relaxed'] = 'strict'

_ROOT_PKG = __name__.partition('.')[0]


def _normalize_self_packages(packages: ta.Sequence[str] | None) -> tuple[str, ...]:
    """
    Validate and normalize relative compiler subpackage names for `self_accel` (e.g. `('qbe', 'asm', 'cpy', 'mir')`
    or `('qbe', 'asm', 'cpy', 'mir', 'hir.vault')`). Accepts optional leading `<root>.` prefixes.
    """

    if packages is None:
        return DEFAULT_SELF_PACKAGES
    if isinstance(packages, (str, bytes)):
        raise TypeError('self_packages must be a sequence of package names, not str/bytes')

    root_prefix = _ROOT_PKG + '.'
    out: list[str] = []
    seen: set[str] = set()
    for raw in packages:
        if type(raw) is not str:
            raise TypeError(f'self_packages entries must be str, got {type(raw).__name__}')
        sub = raw.strip().removeprefix(root_prefix)
        parts = sub.split('.')
        if not sub or not all(p.isidentifier() for p in parts):
            raise ValueError(f'invalid self_packages entry: {raw!r}')
        norm = '.'.join(parts)
        if norm not in seen:
            seen.add(norm)
            out.append(norm)
    return tuple(out)


def _self_accel_prefixes(packages: ta.Sequence[str] | None = None) -> tuple[str, ...]:
    """
    Filename prefixes of the compiler packages eligible for live self-acceleration on `paal-scratch` threads.
    Defaults to `('qbe', 'asm', 'cpy', 'mir', 'utils.collections.ints')` (~73% of total HIR compile time / ~92% of
    Python compile time), and can be widened via `self_packages` (e.g. adding `'hir.vault'` or `'hir'`).
    """

    root = os.path.dirname(_as_code(install).co_filename)
    sep = os.sep
    return tuple(
        os.path.join(root, *sub.split('.')) + sep
        for sub in _normalize_self_packages(packages)
    )


def _self_accel_module_prefixes(packages: ta.Sequence[str] | None = None) -> tuple[str, ...]:
    """Return full dotted module prefixes corresponding to `self_packages` for boot-time vault preloading."""

    return tuple(f'{_ROOT_PKG}.{sub}' for sub in _normalize_self_packages(packages))


def install(
        *,
        threshold: int = DEFAULT_THRESHOLD,
        call_stats: bool = False,
        compile_workers: int = DEFAULT_COMPILE_WORKERS,
        engine: str | None = None,
        hookless: bool | None = None,
        direct_entries: bool | None = None,
        memory_model: ta.Literal['strict', 'relaxed'] | None = None,
        self_accel: SelfAccelMode | bool | None = None,
        self_threshold: int = DEFAULT_SELF_THRESHOLD,
        self_interleave: int = DEFAULT_SELF_INTERLEAVE,
        self_max_bytecode: int = DEFAULT_SELF_MAX_BYTECODE,
        self_packages: ta.Sequence[str] | None = None,
        max_bytecode: int | None = None,
        reclaim: CodeReclaimConfig | None = None,
        debug: DebugConfig | None = None,
        vault: VaultConfig | bool | None = None,
        diagnostics: Diagnostics | None = None,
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
    dbg_sync = debug.sync if debug is not None else False
    max_code_bytes = (
        reclaim.max_code_bytes
        if reclaim is not None and reclaim.max_code_bytes is not None else
        DEFAULT_MAX_CODE_BYTES
    )
    high_watermark_bytes = (
        reclaim.high_watermark_bytes
        if reclaim is not None and reclaim.high_watermark_bytes is not None else
        0
    )
    low_watermark_bytes = (
        reclaim.low_watermark_bytes
        if reclaim is not None and reclaim.low_watermark_bytes is not None else
        0
    )
    evict_idle_s = (
        reclaim.evict_idle_s
        if reclaim is not None and reclaim.evict_idle_s is not None else
        0.0
    )
    rc_enabled = reclaim.enabled if reclaim is not None else None
    engine_name = engine if engine is not None else (_RUNTIME.default_engine or DEFAULT_ENGINE)
    _RUNTIME.engines.check_exists(engine_name)

    eng = _RUNTIME.engines.get_loaded(engine_name)
    caps = _RUNTIME.engines.capabilities(engine_name)
    if eng is None and caps is None:
        eng = _RUNTIME.engines.get(engine_name)
        caps = _RUNTIME.engines.capabilities(engine_name)
    supports_hookless = caps.hookless if caps is not None else bool(getattr(eng, 'hookless', False))
    supports_direct_entries = caps.direct_entries if caps is not None else hasattr(eng, 'direct_entries')

    if hookless is None:
        hookless = _RUNTIME.default_hookless and supports_hookless
    if hookless and not supports_hookless:
        raise ValueError('hookless=True is for an engine whose code can be entered with no hook (engine="hir")')

    raw_sa: object = self_accel
    release_defaults = bool(_about.__revision__) and engine_name == 'hir' and not dbg_sync
    vault_explicit_off = (vault is False) or (
        vault is not None and vault is not True and isinstance(vault, VaultConfig) and not vault.enabled
    )
    if raw_sa is None:
        self_accel_mode: SelfAccelMode = 'prepack' if (release_defaults and not vault_explicit_off) else 'off'
    elif raw_sa is False:
        self_accel_mode = 'off'
    elif raw_sa is True:
        self_accel_mode = 'dynamic'
    elif raw_sa == 'off' or raw_sa == 'prepack' or raw_sa == 'dynamic':
        self_accel_mode = raw_sa
    else:
        self_accel_mode = normalize_self_accel(raw_sa)  # type: ignore[arg-type]
    self_accel_active = self_accel_mode != 'off'
    self_accel_dynamic = self_accel_mode == 'dynamic'

    if self_accel_active and not supports_direct_entries:
        raise ValueError(f'self_accel={self_accel_mode!r} is only supported with the hir engine (engine="hir")')
    if self_packages is not None and not supports_direct_entries:
        raise ValueError('self_packages is only supported with the hir engine (engine="hir")')
    if self_accel_active and dbg_sync:
        raise ValueError(f'self_accel={self_accel_mode!r} is not supported with debug.sync=True')
    if self_max_bytecode < 0:
        raise ValueError('self_max_bytecode must be >= 0')
    norm_self_packages = _normalize_self_packages(self_packages)
    if max_bytecode is not None and max_bytecode < 0:
        raise ValueError('max_bytecode must be >= 0')
    if max_code_bytes < 0 or high_watermark_bytes < 0 or low_watermark_bytes < 0:
        raise ValueError('code cache budget byte parameters must be >= 0')
    if evict_idle_s < 0:
        raise ValueError('evict_idle_s must be >= 0')
    if rc_enabled is False and max_code_bytes > 0:
        raise ValueError('max_code_bytes > 0 requires reclaim.enabled=True')
    effective_reclaim_code = (
        bool(rc_enabled) if rc_enabled is not None else (DEFAULT_RECLAIM_CODE or max_code_bytes > 0)
    )
    if effective_reclaim_code and dbg_sync:
        raise ValueError('code reclamation is not supported with debug.sync=True')
    evict_idle_ns = int(evict_idle_s * 1_000_000_000)

    vault_cfg: VaultConfig | None
    if vault_explicit_off:
        vault_cfg = None
    elif vault is None:
        if self_accel_mode == 'prepack':
            vault_cfg = DEFAULT_RELEASE_VAULT_CONFIG
        elif release_defaults:
            if self_accel_mode == 'dynamic':
                vault_cfg = dc.replace(DEFAULT_RELEASE_VAULT_CONFIG, adaptive_self=True)
            else:
                vault_cfg = dc.replace(
                    DEFAULT_RELEASE_VAULT_CONFIG,
                    preload_self=False,
                    worker_preload_cache=False,
                )
        else:
            vault_cfg = None
    elif vault is True:
        vault_cfg = VaultConfig()
    elif isinstance(vault, VaultConfig):
        vault_cfg = vault
    else:
        raise TypeError(f'vault must be a VaultConfig, bool, or None, got {type(vault).__name__}')

    if self_accel_mode == 'prepack':
        if vault_cfg is None:
            raise ValueError('self_accel="prepack" requires vault to be enabled')
        if vault_cfg.adaptive_self:
            raise ValueError('vault.adaptive_self=True requires self_accel="dynamic"')
        if not vault_cfg.preload_self or (vault_cfg.use_reloc_worker and not vault_cfg.worker_preload_cache):
            vault_cfg = dc.replace(
                vault_cfg,
                preload_self=True,
                worker_preload_cache=True if vault_cfg.use_reloc_worker else vault_cfg.worker_preload_cache,
            )

    if vault_cfg is not None:
        if engine_name != 'hir':
            raise ValueError('vault is only supported with the hir engine (engine="hir")')
        if vault_cfg.flush_entries < 1:
            raise ValueError('vault.flush_entries must be >= 1')
        if vault_cfg.flush_bytes < 1:
            raise ValueError('vault.flush_bytes must be >= 1')
        if vault_cfg.compact_threshold < 2:
            raise ValueError('vault.compact_threshold must be >= 2')
        if vault_cfg.max_package_bytes < 0:
            raise ValueError('vault.max_package_bytes must be >= 0')
        if vault_cfg.max_variants < 1:
            raise ValueError('vault.max_variants must be >= 1')
        if vault_cfg.epoch_mode not in ('fast', 'content'):
            raise ValueError(f'vault.epoch_mode must be "fast" or "content", got {vault_cfg.epoch_mode!r}')
        if vault_cfg.preload_workers < 1:
            raise ValueError('vault.preload_workers must be >= 1')
        for pm in vault_cfg.preload_modules:
            if type(pm) is not str or not pm.strip():
                raise ValueError(f'vault.preload_modules entries must be non-empty str, got {pm!r}')

    # direct_entries=True (docs/80; engine='hir'): a compiled function gets an entry of its own that a compiled
    # caller calls with the call's window - the callee makes its frame, where the runtime made it and asked its eight
    # questions first. Not with call_stats, which counts every call.
    if direct_entries is None:
        direct_entries = (
            (_RUNTIME.default_direct_entries if _RUNTIME.default_direct_entries is not None else True) and
            supports_direct_entries
        )
    if direct_entries and not supports_direct_entries:
        raise ValueError('direct_entries=True is for the hir engine (engine="hir")')

    if memory_model is None:
        eff_memory_model: ta.Literal['strict', 'relaxed'] = (
            _RUNTIME.default_memory_model
            if _RUNTIME.default_memory_model is not None else
            DEFAULT_MEMORY_MODEL
        )
    elif memory_model in ('strict', 'relaxed'):
        eff_memory_model = memory_model
    else:
        raise ValueError(f'memory_model must be "strict" or "relaxed", got {memory_model!r}')
    if eff_memory_model == 'relaxed' and not supports_direct_entries:
        raise ValueError('memory_model="relaxed" is for the hir engine (engine="hir")')

    # Reject toggling memory_model, sync, or self_accel while an active session is installed BEFORE mutating
    # engine or runtime configuration so a rejected call leaves the live session untouched.
    already_installed = _rt.is_installed()
    workers_alive = _RUNTIME.is_running
    if already_installed:
        if (
                _RUNTIME.last_session_memory_model is not None and
                _RUNTIME.last_session_memory_model != eff_memory_model
        ):
            raise RuntimeError(
                'JIT is already installed with a different memory_model: shut it down before switching',
            )
        if _RUNTIME.sync != dbg_sync:
            raise RuntimeError(
                'JIT is already installed with a different sync debug mode: shut it down before switching',
            )
        if workers_alive and (dbg_sync or _RUNTIME.self_accel_mode != self_accel_mode):
            raise RuntimeError(
                'JIT is already installed with a different self_accel mode: shut it down before switching',
            )

    eff_direct_entries = bool(direct_entries) and not call_stats
    session_engine_name = engine_name
    vault_eng: ta.Any = None
    if vault_cfg is not None:
        vault_eng = _RUNTIME.engines.make_vault_engine(vault_cfg)
        if hasattr(vault_eng, 'direct_entries'):
            setattr(vault_eng, 'direct_entries', eff_direct_entries)
        if hasattr(vault_eng, 'memory_model'):
            setattr(vault_eng, 'memory_model', eff_memory_model)
        if self_accel_mode == 'prepack' and hasattr(vault_eng, 'self_enqueue'):
            setattr(vault_eng, 'self_enqueue', False)
        eng = vault_eng
        session_engine_name = 'hir-vault'
    elif supports_direct_entries:
        _RUNTIME.engines.set_direct_entries(engine_name, eff_direct_entries)
        _RUNTIME.engines.set_memory_model(engine_name, eff_memory_model)

    configure_runtime(engine=eng, engine_name=session_engine_name)
    configure_runtime_reclaim(effective_reclaim_code)
    _RUNTIME.configure_max_bytecode(max_bytecode)
    _RUNTIME.configure_diagnostics(diagnostics)
    attr_misses = (
        diagnostics.attr_misses
        if diagnostics is not None else
        (diag.get().attr_misses if os.environ.get('PAAL_DIAG') else False)
    )
    _rt.set_diagnostics(attr_misses=attr_misses)  # (counting in a C fallback: no effect on the code)

    # compile_workers=N runs N compile threads, each with a backend worker subprocess (docs/54): N compiles at
    # once through qbe and asm, so a program reaches its steady state sooner. Default 0: one thread, in-process.
    #
    # What a session compiled, the next reuses as it is - unless the next is another engine's or memory model's:
    # then the code is not what this session would have made, and the runtime counts and compiles each function
    # again (`fresh`).
    fresh = False
    if not already_installed:
        fresh = (
            (_RUNTIME.last_session_engine is not None and _RUNTIME.last_session_engine != session_engine_name) or
            (
                _RUNTIME.last_session_memory_model is not None and
                _RUNTIME.last_session_memory_model != eff_memory_model
            )
        )
        _RUNTIME.last_session_engine = session_engine_name
        _RUNTIME.last_session_memory_model = eff_memory_model
        # After a bare `uninstall()`, recycle idle workers if the new install switches sync or self_accel.
        if workers_alive and (dbg_sync or _RUNTIME.self_accel_mode != self_accel_mode):
            shutdown_runtime()

    # Start compile worker threads BEFORE enabling the eval-frame hook so worker bootstrap frames
    # (`threading.Thread._bootstrap*`, `run`, `JitRuntime._run`) already have `paal_rt_tls_disabled = True` and never
    # enter `paal_eval_frame` or enqueue stdlib `threading` internals for compilation.
    start_runtime(compile_workers, self_accel=self_accel_mode, debug=debug)
    sync_cb = _RUNTIME._drain_sync if dbg_sync else None  # noqa: SLF001
    dbg_mon_override = bool(debug is not None and (debug.compile_under_monitoring or debug.run_under_monitoring))
    # Keep the eval-frame hook disabled on the installing thread while completing install teardown/setup so
    # internal setup helpers (`disable_scratch_runner_code`, `_disable_api_code`) never enqueue themselves.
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
                    self_threshold=self_threshold,
                    self_prefixes=(
                        (_self_accel_prefixes() if self_packages is None else _self_accel_prefixes(norm_self_packages))
                        if self_accel_dynamic else None
                    ),
                    self_interleave=self_interleave if self_accel_dynamic else 0,
                    self_max_bytecode=self_max_bytecode,
                    max_code_bytes=max_code_bytes,
                    high_watermark_bytes=high_watermark_bytes,
                    low_watermark_bytes=low_watermark_bytes,
                    evict_idle_ns=evict_idle_ns,
                    sync_callback=sync_cb,
                    monitoring_override=dbg_mon_override,
                )
                if _rt.entry_mode() != 'vectorcall':
                    raise RuntimeError(
                        'JIT is installed with its eval-frame hook: shut it down before installing without',
                    )
                try:
                    _RUNTIME.hookless_session.begin()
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
                    self_prefixes=(
                        (_self_accel_prefixes() if self_packages is None else _self_accel_prefixes(norm_self_packages))
                        if self_accel_dynamic else None
                    ),
                    self_interleave=self_interleave if self_accel_dynamic else 0,
                    self_max_bytecode=self_max_bytecode,
                    max_code_bytes=max_code_bytes,
                    high_watermark_bytes=high_watermark_bytes,
                    low_watermark_bytes=low_watermark_bytes,
                    evict_idle_ns=evict_idle_ns,
                    sync_callback=sync_cb,
                    monitoring_override=dbg_mon_override,
                )
                if _rt.entry_mode() != 'hook':
                    raise RuntimeError(
                        'JIT is installed with no eval-frame hook: shut it down before installing with one',
                    )
        except BaseException:
            if not _rt.is_installed():
                shutdown_runtime()
            raise
        disable_runtime_control_code()
        disable_scratch_runner_code()
        _disable_api_code()
        if vault_eng is not None and vault_cfg is not None and (vault_cfg.preload_self or vault_cfg.preload_modules):
            vault_eng.preload_on_install(
                runtime=_RUNTIME,
                self_module_prefixes=_self_accel_module_prefixes(norm_self_packages),
                adaptive_self=vault_cfg.adaptive_self,
            )
    finally:
        _rt.set_thread_disabled(False)


def install_from_config(cfg: InstallConfig) -> None:
    install(
        engine=cfg.engine,
        hookless=cfg.hookless,
        direct_entries=cfg.direct_entries,
        memory_model=cfg.memory_model,
        threshold=cfg.threshold if cfg.threshold is not None else DEFAULT_THRESHOLD,
        call_stats=bool(cfg.call_stats),
        compile_workers=cfg.compile_workers if cfg.compile_workers is not None else DEFAULT_COMPILE_WORKERS,
        self_accel=cfg.self_accel,
        self_threshold=cfg.self_threshold if cfg.self_threshold is not None else DEFAULT_SELF_THRESHOLD,
        self_interleave=cfg.self_interleave if cfg.self_interleave is not None else DEFAULT_SELF_INTERLEAVE,
        self_max_bytecode=cfg.self_max_bytecode if cfg.self_max_bytecode is not None else DEFAULT_SELF_MAX_BYTECODE,
        self_packages=cfg.self_packages,
        max_bytecode=cfg.max_bytecode,
        reclaim=cfg.reclaim,
        debug=cfg.debug,
        vault=cfg.vault,
    )


def uninstall() -> None:
    _RUNTIME.flush_engine()
    configure_runtime_reclaim(False)
    if _RUNTIME.self_accel:
        # Stop self-accel compile/scratch threads before tearing down the eval-frame hook so no in-flight native
        # compiler frame races with uninstall or persists into a later session with different worker settings.
        shutdown_runtime()
    _RUNTIME.hookless_session.end()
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


_API_CONTROL_FUNCS: tuple[ta.Any, ...] = (
    _as_code,
    get_build_info,
    code_arena_stats,
    reclaim_code_memory,
    get_code_state,
    get_compile_failure,
    get_compiled_metadata,
    is_compiled,
    get_code_info,
    disable_code,
    take_compile_request,
    enqueue_compile_request,
    is_installed,
    uninstall,
    shutdown,
)


def _disable_api_code() -> None:
    """
    Disable JIT compilation of public introspection/reclamation/control wrappers so calling `reclaim_code_memory()`,
    `code_arena_stats()`, or `get_code_state()` never self-pins a retiring wrapper frame or perturbs arena stats.
    """

    for fn in _API_CONTROL_FUNCS:
        _rt.disable_code(fn.__code__)
