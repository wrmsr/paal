"""Configuration records, constants, and progress/future helpers for portable Vault bundle discovery and creation."""
import concurrent.futures as cf
import time
import typing as ta

from ....utils import dataclasses as dc


T = ta.TypeVar('T')
ProgressCallback: ta.TypeAlias = ta.Callable[[str], None]


##


_ROOT_PKG = __name__.partition('.')[0]

BUNDLE_MANIFEST_FILENAME = 'bundle-manifest.json'

DEFAULT_BUNDLE_PACKAGES: tuple[str, ...] = (
    'qbe',
    'asm',
    'cpy',
    'mir',
    'hir',
    'llpy',
    'bytecode',
    'opinfo',
    'sites',
    'utils.collections.ints',
    'utils.dataclasses',
)

# Zero-external-dependency deterministic training corpus covering loops, integer/bitwise IR, attribute-heavy
# dataclasses, string/dict/regex parsers, generators, try/except, and medium-to-large CFGs.
DEFAULT_CORPUS_MODULES: tuple[str, ...] = (
    'json.decoder',
    'json.encoder',
    'difflib',
    'argparse',
    'ipaddress',
    'csv',
    're._parser',
    'tomllib._parser',
    'urllib.parse',
    'textwrap',
    f'{_ROOT_PKG}.qbe.gvn',
    f'{_ROOT_PKG}.qbe.live',
    f'{_ROOT_PKG}.hir.passes.folding',
    f'{_ROOT_PKG}.mir.peephole',
)

_EXCLUDED_MODULE_SUBSTRS: tuple[str, ...] = (
    '.tests',
    '.bench',
    '.cli',
    '.viz',
)

# Exclude CLI/builder/worker entrypoints and `stubs_cache`: `stubs_cache` references `paal.llpy.compiler.StubRegistry`
# and `paal.llpy.preserve.PreserveSpec`, which stay intentionally unloaded under `lazy_compiler=True` and
# `use_reloc_worker=True` (bundling `stubs_cache` into Vault bootstrap would cause spurious load failures at boot).
_EXCLUDED_VAULT_MODULES: frozenset[str] = frozenset({
    f'{_ROOT_PKG}.hir.vault.bundle',
    f'{_ROOT_PKG}.hir.vault.cli',
    f'{_ROOT_PKG}.hir.vault.stubs_cache',
    f'{_ROOT_PKG}.hir.vault.worker',
})


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class BundleConfig:
    """Configuration for programmatic hot-set discovery and portable wheel-bundle creation."""

    target_share: float = 0.88
    target_call_share: float = 0.95
    max_functions: int = 400
    max_code_bytes: int = 10 * 1024 * 1024
    max_bytecode: int = 12288
    entry_modes: tuple[str, ...] = ('hook',)
    memory_model: ta.Literal['strict', 'relaxed'] = 'strict'
    direct_entries: bool = True
    include_vault: bool = True
    max_vault_functions: int = 80
    cpu_caps: int | None = None
    revision: str | None = None
    epoch: str | None = None
    corpus_modules: tuple[str, ...] = DEFAULT_CORPUS_MODULES
    corpus_max_functions: int = 100
    corpus_max_bytecode: int = 6144
    compiler_packages: tuple[str, ...] = DEFAULT_BUNDLE_PACKAGES
    compile_workers: int = 0
    workers: int = 0
    compress: bool = True
    write_manifest: bool = True
    pack_id: str | None = None


@dc.dataclass(frozen=True, slots=True)
class HotFuncEntry:
    """One programmatically discovered hot compiler or vault function."""

    module: str
    qualname: str
    digest_hex: str
    self_seconds: float
    cum_seconds: float
    calls: int
    bytecode_bytes: int
    role: ta.Literal['compiler', 'vault'] = 'compiler'


@dc.dataclass(frozen=True, slots=True)
class DiscoveryResult:
    """Output of `discover_hot_set`: ranked compiler and vault hot sets plus profiling summary."""

    compiler_entries: tuple[HotFuncEntry, ...]
    vault_entries: tuple[HotFuncEntry, ...]
    total_compiler_self_seconds: float
    captured_compiler_self_seconds: float
    captured_share: float
    corpus_compiled: int
    profile_seconds: float


@dc.dataclass(frozen=True, slots=True)
class BundleResult:
    """Summary of a completed `build_bundle` invocation."""

    pack_path: str
    manifest_path: str | None
    arch: str
    platform: str
    cpu_caps: int
    cpu_caps_name: str
    epoch: str
    revision: str | None
    entry_modes: tuple[str, ...]
    discovered_compiler: int
    discovered_vault: int
    bundled_artifacts: int
    bundled_entry_stubs: int
    bundled_ll_stubs: int
    captured_share: float
    total_text_bytes: int
    pack_bytes: int
    build_seconds: float
    bundled_share: float = 0.0  # Compiler self-time with an emitted artifact in at least one entry mode.


class _Progress:
    """Throttled progress emitter for long-running bundle builds."""

    def __init__(
            self,
            emit: ProgressCallback | None = None,
            *,
            interval_s: float = 2.0,
    ) -> None:
        super().__init__()

        self._emit = emit
        self._interval_s = interval_s
        self._last = 0.0

    @property
    def enabled(self) -> bool:
        return self._emit is not None

    @property
    def interval_s(self) -> float:
        return self._interval_s

    def due(self) -> bool:
        return self._emit is not None and (time.monotonic() - self._last) >= self._interval_s

    def log(self, msg: str) -> None:
        if self._emit is None:
            return
        self._last = time.monotonic()
        self._emit(msg)


def _drain_futures(
        futs: ta.Iterable[cf.Future[T]],
        rep: _Progress,
        *,
        on_done: ta.Callable[[cf.Future[T]], None],
        on_wait: ta.Callable[[int], None],
) -> None:
    if not rep.enabled:
        for fut in cf.as_completed(futs):
            on_done(fut)
        return

    pending: set[cf.Future[T]] = set(futs)
    while pending:
        done, pending = cf.wait(pending, timeout=rep.interval_s, return_when=cf.FIRST_COMPLETED)
        if not done:
            on_wait(len(pending))
            continue
        for fut in done:
            on_done(fut)
