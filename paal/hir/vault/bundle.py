"""
Programmatic compiler hot-set discovery and portable wheel-bundle builder (`paal/hir/vault/bundle.py`).

Pipeline:
1. **Programmatic Hot-Set Discovery (`discover_hot_set`)**:
   Profiles real `compile_code(..., tier=OPTIMIZING)` across a deterministic, zero-external-dependency training corpus
   (stdlib modules + `paal`'s own compiler passes) under `cProfile` (`allow_instrumented=True`), ranks compiler
   functions by Python self-time, and selects the Pareto hot set up to `target_share` (default 88%). Spend
   remaining slots on frequent calls up to `target_call_share` (default 95%). Both use the same `max_functions`
   (400) and `max_bytecode` (12288) limits, allowing hot 4-10 KB QBE/MIR pass drivers.
   Optionally profiles read-only preload hits on a temporary pack to discover hot vault bootstrap functions.

2. **Profiled Portable Compilation (`build_bundle`)**:
   Compiles the discovered hot set (plus `ENTRY_STUBS` and `LL_STUB`s) at explicit portable baseline CPU capabilities
   (`baseline_cpu_caps(arch, platform)`: `lse=False` on `linux/arm64`, `lse=True` on `darwin/arm64`, `0` on `amd64`),
   collecting real tier-1/tier-2 profiles during live self-accelerated training and completing any remaining hot-set
   functions directly via `compile_relocatable`. Replay the optimized compiler twice, adding only new exit sites
   to each staged artifact while retaining its original training profile.

3. **Budgeted Single-`L1` Pack Emission & Optional Wheel Injection (`inject_bundle_into_wheel`)**:
   Enforces `max_code_bytes` (default 10 MB uncompressed native `.text`) in discovery order, strips all
   build-machine source paths and timestamps, emits one zstd-compressed `L1` `.pvpack` (`PACK_FLAG_BUNDLED`) +
   `bundle-manifest.json`, and can inject the bundle straight into a built `.whl` while updating `RECORD` atomically.
"""
import base64
import collections
import concurrent.futures as cf
import contextlib
import cProfile
import csv
import hashlib
import importlib
import io
import json
import os
import posixpath
import pstats
import shutil
import tempfile
import threading
import time
import types
import typing as ta
import uuid
import zipfile

from ... import _rt
from ...__about__ import __revision__ as _paal_revision
from ...bytecode.codeattrs import code_bytes
from ...config import VaultConfig
from ...engines import INLINE_COMPILE_WORKER
from ...engines import CompileJob
from ...mir.backend import InsMemoCache
from ...mir.backend import InsMemos
from ...targets import Target
from ...targets import baseline_cpu_caps
from ...targets import caps_compatible
from ...targets import format_cpu_caps
from ...targets import get_native_target
from ...utils import dataclasses as dc
from ..profiling.reading import RecordedProfile
from ..profiling.store import ProfileStore
from ..runtime.compiling import Inputs
from ..runtime.compiling import compile_code
from ..runtime.compiling import plan_sites
from ..runtime.compiling import warm_compiler
from ..runtime.tiers import FIRST as _FIRST_TIER
from ..runtime.tiers import OPTIMIZING as _DEFAULT_OPT_TIER
from .artifact import CachedArtifact
from .artifact import decode_artifact
from .artifact import encode_artifact
from .artifact import variant_subkey
from .engine import CachingHirEngine
from .engine import collect_module_codes
from .epoch import CACHE_FORMAT_VERSION
from .epoch import compute_epoch
from .keys import VariantSpec
from .keys import code_digest
from .loader import materialize_artifact
from .pack import ENTRY_FLAG_HELD_BACK
from .pack import PACK_EXT
from .pack import PACK_FLAG_BUNDLED
from .pack import EntryKind
from .pack import PackFormatError
from .pack import PackReader
from .pack import PackWriteItem
from .pack import parse_pack_filename
from .pack import sort_packs_newest_first
from .pack import write_pack
from .refs import ObjRef
from .reloc import UncacheableError
from .reloc import compile_relocatable
from .routing import BUNDLED_VAULT_DIRNAME
from .routing import bundled_vault_dir
from .stubs_cache import build_relocatable_stubs
from .stubs_cache import encode_stub_bundle
from .stubs_cache import ensure_cached_entry_stubs
from .warmup import warm_vault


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


##
# Corpus collection & hot-set discovery


def _is_excluded_module(mod_name: str) -> bool:
    return any(sub in mod_name for sub in _EXCLUDED_MODULE_SUBSTRS)


def _norm_pkg_prefix(pkg: str) -> str:
    root_dot = f'{_ROOT_PKG}.'
    clean = pkg.strip()
    if clean == _ROOT_PKG or clean.startswith(root_dot):
        return clean
    return root_dot + clean


def _import_modules_quietly(mod_names: ta.Sequence[str]) -> None:
    for name in mod_names:
        try:
            importlib.import_module(name)
        except Exception:  # noqa: BLE001, S110
            pass


def _collect_corpus_codes(
        corpus_modules: ta.Sequence[str],
        *,
        max_functions: int,
        max_bytecode: int,
) -> list[tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]]]]:
    """
    Collect a deterministic, size-stratified corpus of real Python functions across `corpus_modules` so profiling
    exercises small, medium, and large optimizing compiles evenly.
    """

    _import_modules_quietly(corpus_modules)
    raw_pairs = collect_module_codes(corpus_modules, warm_dataclasses=False)
    candidates: list[tuple[int, str, str, int, types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]]]] = []
    seen_digests: set[bytes] = set()
    for code, dicts in raw_pairs:
        if code.co_flags & (0x20 | 0x80 | 0x200):
            # Include generators/coroutines only if small/medium, skip async generators if any unsupported.
            if code.co_flags & 0x200:
                continue
        bc_len = len(code_bytes(code))
        if bc_len < 24 or bc_len > max_bytecode:
            continue
        dig = code_digest(code)
        if dig in seen_digests:
            continue
        seen_digests.add(dig)
        mname = str(dicts[0].get('__name__', '')) if type(dicts[0]) is dict else ''
        candidates.append((bc_len, mname, code.co_qualname, code.co_firstlineno, code, dicts))

    # Deterministic order by module + qualname, then stratify evenly across bytecode sizes.
    candidates.sort(key=lambda t: (t[0], t[1], t[2], t[3]))
    if len(candidates) <= max_functions:
        return [(c, d) for _, _, _, _, c, d in candidates]

    step = len(candidates) / max_functions
    picked: list[tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]]]] = []
    used: set[int] = set()
    for i in range(max_functions):
        idx = min(len(candidates) - 1, int(i * step))
        while idx in used and idx + 1 < len(candidates):
            idx += 1
        used.add(idx)
        picked.append((candidates[idx][4], candidates[idx][5]))
    return picked


def _build_code_lookup(
        prefixes: ta.Sequence[str],
        *,
        exclude_prefixes: ta.Sequence[str] = (),
        exclude_modules: ta.AbstractSet[str] = frozenset(),
) -> tuple[
    dict[tuple[str, int, str], tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]], str]],
    dict[str, tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]], str]],
]:
    """Build `(abs_file, lineno, name) -> (code, dicts, mod_name)` and `digest_hex -> (code, dicts, mod_name)` maps."""

    by_loc: dict[tuple[str, int, str], tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]], str]] = {}
    by_dig: dict[str, tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]], str]] = {}
    for code, dicts in collect_module_codes(prefixes, warm_dataclasses=True):
        mname = str(dicts[0].get('__name__', '')) if type(dicts[0]) is dict else ''
        if not mname or mname in exclude_modules or _is_excluded_module(mname):
            continue
        if exclude_prefixes and any(mname == p or mname.startswith(p + '.') for p in exclude_prefixes):
            continue
        fn = code.co_filename
        if not fn or fn.startswith('<'):
            continue
        rec = (code, dicts, mname)
        dig_hex = code_digest(code).hex()
        by_dig.setdefault(dig_hex, rec)
        abs_fn = os.path.abspath(fn)
        by_loc.setdefault((abs_fn, code.co_firstlineno, code.co_name), rec)
        real_fn = os.path.realpath(fn)
        if real_fn != abs_fn:
            by_loc.setdefault((real_fn, code.co_firstlineno, code.co_name), rec)
    return by_loc, by_dig


def _rank_profile_stats(
        prof: cProfile.Profile,
        by_loc: ta.Mapping[
            tuple[str, int, str],
            tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]], str],
        ],
        *,
        max_bytecode: int,
        role: ta.Literal['compiler', 'vault'],
) -> tuple[list[HotFuncEntry], float]:
    if not prof.getstats():
        return [], 0.0
    st = pstats.Stats(prof)
    raw_stats: dict[tuple[str, int, str], tuple[int, int, float, float, ta.Any]] = getattr(st, 'stats', {})
    merged: dict[str, list[ta.Any]] = {}
    total_self = 0.0

    for (fn, lineno, name), (cc, _nc, tt, ct, _callers) in raw_stats.items():
        if tt <= 0.0 or not fn or fn.startswith('<'):
            continue
        hit = by_loc.get((os.path.abspath(fn), lineno, name))
        if hit is None:
            hit = by_loc.get((os.path.realpath(fn), lineno, name))
        if hit is None:
            continue
        code, _dicts, mname = hit
        bc_len = len(code_bytes(code))
        if bc_len == 0 or bc_len > max_bytecode:
            continue
        total_self += tt
        dhex = code_digest(code).hex()
        prev = merged.get(dhex)
        if prev is None:
            merged[dhex] = [mname, code.co_qualname, dhex, tt, ct, cc, bc_len]
        else:
            prev[3] += tt
            prev[4] += ct
            prev[5] += cc

    rows = [
        HotFuncEntry(
            module=r[0],
            qualname=r[1],
            digest_hex=r[2],
            self_seconds=float(r[3]),
            cum_seconds=float(r[4]),
            calls=int(r[5]),
            bytecode_bytes=int(r[6]),
            role=role,
        )
        for r in merged.values()
    ]
    rows.sort(key=lambda e: (-e.self_seconds, -e.calls, e.module, e.qualname, e.digest_hex))
    return rows, total_self


def _profile_vault_loads(
        corpus: ta.Sequence[tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]]]],
        config: BundleConfig,
        *,
        rep: _Progress | None = None,
) -> cProfile.Profile:
    """Profile the per-hit work after the vault has bootstrapped, excluding all pack creation and writes."""

    from .store import DiskCacheStore  # noqa: PLC0415
    from .store import PackStoreConfig  # noqa: PLC0415

    # The sample takes only milliseconds. Keep off-CPU scheduling delays out of this ranking.
    prof = cProfile.Profile(time.thread_time_ns, 1e-9)
    with tempfile.TemporaryDirectory(prefix='paal-vdisc-') as vtmp:
        # The corpus is sorted by size. Sample across it so we see nontrivial patch tables and references.
        count = min(12, len(corpus))
        if rep is not None:
            rep.log(f'discover: profiling vault load path ({count} samples)...')
        t_vs = time.perf_counter()
        samples = []
        ins_memos = InsMemoCache()
        try:
            with contextlib.closing(DiskCacheStore(vtmp, PackStoreConfig(compress=config.compress))) as store:
                for i in range(count):
                    code, dicts = corpus[i * len(corpus) // count]
                    try:
                        art = compile_relocatable(
                            code,
                            Inputs(
                                tier=_DEFAULT_OPT_TIER,
                                profile=RecordedProfile(ProfileStore()),
                                dicts=dicts,
                                allow_instrumented=True,
                            ),
                            direct_entries=False,
                            memory_model=config.memory_model,
                            use_deps=False,
                            ins_memos=ins_memos,
                        )
                    except Exception:  # noqa: BLE001, S112
                        continue
                    store.save_artifact(art)
                    # Never attach discovery artifacts to the live corpus. A different source line also keeps the
                    # weak-key digest cache cold without changing the content key.
                    samples.append((code.replace(co_firstlineno=code.co_firstlineno + 1), dicts))
                    if rep is not None and rep.due() and (i + 1) < count:
                        rep.log(
                            f'discover: vault sample {i + 1}/{count} '
                            f'({len(samples)} ok, {time.perf_counter() - t_vs:.1f}s)',
                        )
                store.flush(compact=False)
        finally:
            ins_memos.clear()

        if samples:
            # Route through the same empty local layer + read-only bundle as a fresh install. Discovery runs
            # before installation, so direct-entry stubs are unavailable. Warm the index and helpers just once.
            engine = CachingHirEngine(VaultConfig(
                cache_dir=os.path.join(vtmp, 'local'),
                bundled_dir=vtmp,
                read_only=True,
            ))
            engine.direct_entries = False
            engine.memory_model = config.memory_model
            with contextlib.closing(engine.router):
                engine.try_load_code(samples[0][0].replace(), samples[0][1], is_preload=True)
                with prof:
                    for code, dicts in samples:
                        engine.try_load_code(code, dicts, is_preload=True)
    return prof


def _select_compiler_entries(
        ranked: ta.Sequence[HotFuncEntry],
        total_self: float,
        config: BundleConfig,
) -> list[HotFuncEntry]:
    # Keep the original self-time prefix first, including for the final text budget. A small
    # helper can be cheap in ceval but still force a native caller through the evaluator often.
    selected: list[HotFuncEntry] = []
    captured = 0.
    for entry in ranked:
        if len(selected) >= config.max_functions:
            break
        selected.append(entry)
        captured += entry.self_seconds
        if total_self > 0. and captured / total_self >= config.target_share:
            break

    if config.target_call_share > 0. and len(selected) < min(len(ranked), config.max_functions):
        goal = config.target_call_share * sum(e.calls for e in ranked)
        calls = sum(e.calls for e in selected)
        # Stable ties retain the deterministic self-time order. Never displace a primary entry.
        for entry in sorted(ranked[len(selected):], key=lambda e: -e.calls):
            if calls >= goal or len(selected) >= config.max_functions:
                break
            selected.append(entry)
            calls += entry.calls
    return selected


def discover_hot_set(
        config: BundleConfig = BundleConfig(),
        *,
        progress: ProgressCallback | None = None,
) -> DiscoveryResult:
    """
    Programmatically discover the Pareto hot set of compiler (and optionally vault) functions by profiling real
    optimizing compilations over `config.corpus_modules`.
    """

    rep = _Progress(progress)
    t0 = time.perf_counter()
    rep.log('discover: warming compiler & vault...')
    warm_compiler(direct_entries=False)
    warm_vault()

    corpus = _collect_corpus_codes(
        config.corpus_modules,
        max_functions=config.corpus_max_functions,
        max_bytecode=config.corpus_max_bytecode,
    )

    comp_prefixes = tuple(_norm_pkg_prefix(p) for p in config.compiler_packages)
    vault_prefix = f'{_ROOT_PKG}.hir.vault'
    strict_heap = config.memory_model == 'strict'

    rep.log(f'discover: profiling {len(corpus)} corpus functions (warmed in {time.perf_counter() - t0:.1f}s)...')
    t_prof = time.perf_counter()
    prof = cProfile.Profile()
    compiled_ok = 0
    ins_memos = InsMemoCache()
    prof.enable()
    try:
        for idx, (code, dicts) in enumerate(corpus, 1):
            try:
                made = Inputs(
                    tier=_DEFAULT_OPT_TIER,
                    profile=RecordedProfile(ProfileStore()),
                    dicts=dicts,
                    allow_instrumented=True,
                )
                compile_code(
                    code,
                    made,
                    direct_entries=False,
                    strict_heap=strict_heap,
                    ins_memos=ins_memos,
                )
                compiled_ok += 1
            except Exception:  # noqa: BLE001, S112
                continue
            if rep.due() and idx < len(corpus):
                prof.disable()
                try:
                    rep.log(
                        f'discover: profiled {idx}/{len(corpus)} corpus functions '
                        f'({compiled_ok} ok, {time.perf_counter() - t_prof:.1f}s)',
                    )
                finally:
                    prof.enable()
    finally:
        prof.disable()
        ins_memos.clear()

    comp_by_loc, _ = _build_code_lookup(comp_prefixes, exclude_prefixes=(vault_prefix,))
    ranked_comp, total_comp_self = _rank_profile_stats(
        prof,
        comp_by_loc,
        max_bytecode=config.max_bytecode,
        role='compiler',
    )

    selected_comp = _select_compiler_entries(ranked_comp, total_comp_self, config)
    captured_self = sum(e.self_seconds for e in selected_comp)
    captured_share = (captured_self / total_comp_self) if total_comp_self > 0.0 else 0.0
    rep.log(
        f'discover: selected {len(selected_comp)}/{len(ranked_comp)} compiler functions '
        f'({captured_share:.1%} self-time, {compiled_ok}/{len(corpus)} corpus ok '
        f'in {time.perf_counter() - t_prof:.1f}s)',
    )

    selected_vault: list[HotFuncEntry] = []
    if config.include_vault and config.max_vault_functions > 0 and corpus:
        t_v = time.perf_counter()
        vprof = _profile_vault_loads(corpus, config, rep=rep)
        vault_by_loc, _ = _build_code_lookup((vault_prefix,), exclude_modules=_EXCLUDED_VAULT_MODULES)
        ranked_vault, total_vault_self = _rank_profile_stats(
            vprof,
            vault_by_loc,
            max_bytecode=config.max_bytecode,
            role='vault',
        )
        v_cap = 0.0
        for ventry in ranked_vault:
            if len(selected_vault) >= config.max_vault_functions:
                break
            selected_vault.append(ventry)
            v_cap += ventry.self_seconds
            if total_vault_self > 0.0 and (v_cap / total_vault_self) >= 0.90:
                break
        v_share = (v_cap / total_vault_self) if total_vault_self > 0.0 else 0.0
        rep.log(
            f'discover: selected {len(selected_vault)}/{len(ranked_vault)} vault functions '
            f'({v_share:.1%} self-time in {time.perf_counter() - t_v:.1f}s)',
        )

    profile_seconds = time.perf_counter() - t0
    rep.log(
        f'discover: done ({len(selected_comp)} compiler + {len(selected_vault)} vault functions, '
        f'{captured_share:.1%} compiler self-time in {profile_seconds:.1f}s)',
    )
    return DiscoveryResult(
        compiler_entries=tuple(selected_comp),
        vault_entries=tuple(selected_vault),
        total_compiler_self_seconds=total_comp_self,
        captured_compiler_self_seconds=captured_self,
        captured_share=captured_share,
        corpus_compiled=compiled_ok,
        profile_seconds=profile_seconds,
    )


##
# Portable baseline bundle compilation & single-L1 pack emission


def _artifact_text_bytes(art: CachedArtifact) -> int:
    total = len(art.text_bytes)
    if art.frameless is not None:
        total += len(art.frameless.text_bytes)
    if art.unboxed is not None:
        total += len(art.unboxed.text_bytes)
    return total


def _effective_build_workers(workers: int) -> int:
    if workers > 0:
        return workers
    return max(1, min(16, os.cpu_count() or 1))


def _build_failure_bucket(exc: BaseException) -> str:
    if isinstance(exc, UncacheableError):
        return f'UncacheableError:{exc.reason}'
    msg = str(exc)
    head = msg.split(':', 1)[0].strip() if msg else ''
    return f'{type(exc).__name__}:{head}' if head else type(exc).__name__


def _compile_one_hot_entry(
        entry: HotFuncEntry,
        code: types.CodeType,
        dicts: tuple[dict[str, ta.Any], dict[str, ta.Any]],
        *,
        engine: CachingHirEngine,
        runtime: ta.Any,
        target: Target,
        epoch: str,
        entry_mode: str,
        direct_entries: bool,
        memory_model: str,
        use_self_accel: bool,
        verify_materialize: bool,
        despecialize: frozenset[int] = frozenset(),
        training_profile: ProfileStore | None = None,
        ins_memos: InsMemos | None = None,
) -> tuple[CachedArtifact | None, str | None, str | None]:
    md = runtime.get_compiled_metadata(code) if runtime is not None else None
    live_prof = training_profile
    if live_prof is None and isinstance(md, dict):
        live_prof = md.get('profile')
    pstore = live_prof if isinstance(live_prof, ProfileStore) else ProfileStore()
    rprof = RecordedProfile(pstore, resolve_code=runtime.resolve_code if runtime is not None else None)

    prev_disabled = _rt.is_thread_disabled()
    if use_self_accel:
        _rt.set_thread_self_accel(True, enqueue=False)
        _rt.set_thread_disabled(False)
    else:
        _rt.set_thread_disabled(True)
    try:
        site_plans = plan_sites(
            code,
            rprof,
            global_dicts=(id(dicts[0]), id(dicts[1])),
            despecialize=despecialize,
        )
        made = Inputs(
            tier=_DEFAULT_OPT_TIER,
            profile=rprof,
            dicts=dicts,
            site_plans=site_plans,
            despecialize=despecialize,
            use_deps=True,
        )
        art = compile_relocatable(
            code,
            made,
            target=target,
            direct_entries=direct_entries,
            memory_model=memory_model,
            settled=True,
            use_deps=True,
            entry_mode=entry_mode,
            cache_store=engine.router,
            read_only=False,
            ins_memos=ins_memos,
        )
        if art.epoch != epoch:
            art = dc.replace(art, epoch=epoch)

        if verify_materialize:
            materialize_artifact(
                art,
                code,
                own_globals=dicts[0],
                own_builtins=dicts[1],
                direct_entries=direct_entries,
                memory_model=memory_model,
                target=target,
                verify_epoch=False,
                cache_store=engine.router,
                read_only=False,
                helpers_cache=engine.helpers_cache,
            )
        return art, None, None
    except Exception as exc:  # noqa: BLE001
        return None, _build_failure_bucket(exc), f'{type(exc).__name__}: {exc}'
    finally:
        if use_self_accel:
            _rt.set_thread_disabled(True)
            _rt.set_thread_self_accel(False)
        if not prev_disabled:
            _rt.set_thread_disabled(False)


_SHOWCASE_SOURCE = """\
import dataclasses
import math
import struct

class BaseItem:
    def score(self, k):
        return k

class SlottedItem(BaseItem):
    __slots__ = ('a', 'b', 'label')
    def __init__(self, a, b, label):
        self.a = a
        self.b = b
        self.label = label
    def score(self, k):
        return self.a * k + self.b

class DictItem(BaseItem):
    def __init__(self, a, b, tag):
        self.a = a
        self.b = b
        self.tag = tag
    def score(self, k):
        return (self.a ^ k) + self.b

@dataclasses.dataclass
class VecRecord:
    x: float
    y: float
    n: int

def showcase_poly_and_records(n):
    items = [SlottedItem(i, i + 1, 's') if (i & 1) else DictItem(i, i + 2, 'd') for i in range(n)]
    acc = 0
    for i, it in enumerate(items):
        acc += it.score(i)
        if isinstance(it, SlottedItem):
            it.a += 1
        else:
            it.b += 1
    recs = [VecRecord(float(i), float(i) * 0.5, i) for i in range(n)]
    fsum = 0.0
    for r in recs:
        fsum += math.sqrt(r.x * r.x + r.y * r.y + 1.0)
    return acc + int(fsum)

def showcase_wide_ints_and_struct(n):
    mask = 0x123456789ABCDEF0
    big = (1 << 70) + 12345
    acc = 0
    for i in range(n):
        v = ((i * 0x9E3779B97F4A7C15) ^ mask) & 0xFFFFFFFFFFFFFFFF
        packed = struct.pack('<Qd', v, float(i) * 1.25)
        u, f = struct.unpack('<Qd', packed)
        acc += (u & 0xFFFF) + int(f) + ((big + i) >> 68)
    return acc

def showcase_containers_and_strings(n):
    d = {f'k{i}': i * 3 for i in range(n)}
    s = {i % 7 for i in range(n)}
    vals = [d.get(f'k{i}', 0) for i in range(n) if (i % 7) in s]
    parts = [f'{v:04x}' for v in vals[:12]]
    joined = ':'.join(parts)
    b = joined.encode('utf-8')
    return sum(vals) + len(b) + (1 if all(x >= 0 for x in vals) else 0) + (1 if any(x > 5 for x in vals) else 0)

def _gen_inner(n):
    for i in range(n):
        yield i * 2 + 1

def showcase_gen_closure_exc(n):
    total = 0
    def bump(x):
        nonlocal total
        total += x
        return total
    def outer(m):
        yield from _gen_inner(m)
    for v in outer(n):
        try:
            if v == 7:
                raise ValueError('seven')
            bump(v)
        except ValueError:
            bump(1)
        finally:
            total += 0
    return total
"""


def _build_feature_showcase() -> list[tuple[types.FunctionType, tuple[ta.Any, ...]]]:
    """
    Build a small zero-dependency showcase covering diverse HIR/MIR/QBE features (Tier-1 fast, profiled Tier-2,
    ColdCall/deopt tables, records/dataclasses, floats, wide 64-bit constants, generators, closures, exceptions)
    so Wave A profiles every hot compiler branch and avoids post-preload deopt storms on real workloads.
    """

    ns: dict[str, ta.Any] = {'__name__': f'{_ROOT_PKG}._bundle_showcase'}
    exec(compile(_SHOWCASE_SOURCE, '<paal-bundle-showcase>', 'exec'), ns)  # noqa: S102
    return [
        (ns['showcase_poly_and_records'], (12,)),
        (ns['showcase_wide_ints_and_struct'], (12,)),
        (ns['showcase_containers_and_strings'], (16,)),
        (ns['showcase_gen_closure_exc'], (12,)),
    ]


def _replay_vault_loads(
        engine: CachingHirEngine,
        samples: ta.Sequence[tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]]]],
        *,
        target: Target,
        config: BundleConfig,
) -> None:
    # The writer sees a populated DiskCacheStore. A new process sees a missing local directory and a
    # read-only PackStore. Train both receivers in Wave A, then decode and materialize real compiler
    # artifacts during settling (including structural comparisons of separately decoded references).
    store = engine.router.fixed_store
    if not samples or store is None:
        return
    store.flush(compact=False)
    probe = CachingHirEngine(VaultConfig(
        cache_dir=os.path.join(store.pack_dir, 'local'),
        bundled_dir=store.pack_dir,
        read_only=True,
        use_profiles=False,
        target_cpu_caps=target.effective_cpu_caps,
        epoch=store.epoch,
    ))
    probe.direct_entries = config.direct_entries
    probe.memory_model = config.memory_model
    with contextlib.closing(probe):
        for code, dicts in samples:
            # As in discovery, keep the digest but attach only to a disposable copy. Passing no runtime
            # also keeps these loads out of the live compiler's metadata and tier-up bookkeeping.
            probe.try_load_code(code.replace(co_firstlineno=code.co_firstlineno + 1), dicts, is_preload=True)


def _run_wave_a_training(
        *,
        corpus: ta.Sequence[tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]]]],
        showcase: ta.Sequence[tuple[types.FunctionType, tuple[ta.Any, ...]]],
        engine: CachingHirEngine,
        runtime: ta.Any,
        target: Target,
        config: BundleConfig,
        entry_mode: str,
        use_self_accel: bool,
        include_vault_pass: bool,
        vault_samples: ta.Sequence[tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]]]],
        rep: _Progress | None = None,
        label: str = '',
) -> None:
    """
    Exercise the hot compiler (and vault) across BOTH `FIRST` (`fast=True`) and real profiled `OPTIMIZING` compiles
    (including the feature showcase) so bundled compiler functions see realistic IR/MIR variety before Wave B.
    """

    import builtins  # noqa: PLC0415

    strict_heap = config.memory_model == 'strict'
    bdict = builtins.__dict__
    train_slice = corpus[:min(len(corpus), max(16, min(40, config.corpus_max_functions)))]
    t_start = time.perf_counter()
    if rep is not None and label:
        rep.log(f'{label}: {len(showcase)} showcase + {len(train_slice)} corpus functions...')

    # 1. Profile showcase functions via real Tier-1 execution -> real profiled Tier-2 compilation.
    showcase_profiles: list[tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]], ProfileStore]] = []
    for idx, (fn, args) in enumerate(showcase, 1):
        code = fn.__code__
        dicts = (fn.__globals__, bdict)
        _rt.set_thread_disabled(True)
        try:
            # Compile showcase function to Tier-1 (probes) using our Tier-1/Tier-2 compiler!
            if use_self_accel:
                _rt.set_thread_self_accel(True, enqueue=False)
                _rt.set_thread_disabled(False)
            try:
                engine.compile_one(runtime, INLINE_COMPILE_WORKER, CompileJob(code, dicts))
            except Exception:  # noqa: BLE001, S110
                pass
            finally:
                _rt.set_thread_disabled(True)
                _rt.set_thread_self_accel(False)
        finally:
            _rt.set_thread_disabled(False)

        # Execute showcase function to populate its real Tier-1 ProfileStore.
        try:
            for _ in range(6):
                fn(*args)
        except Exception:  # noqa: BLE001, S110
            pass
        md = runtime.get_compiled_metadata(code)
        pstore = (
            md['profile']
            if isinstance(md, dict) and isinstance(md.get('profile'), ProfileStore) else
            ProfileStore()
        )
        showcase_profiles.append((code, dicts, pstore))
        if rep is not None and label and rep.due() and idx < len(showcase):
            rep.log(f'{label}: showcase {idx}/{len(showcase)} ({time.perf_counter() - t_start:.1f}s)')

    if use_self_accel:
        _rt.set_thread_self_accel(True, enqueue=False)
        _rt.set_thread_disabled(False)
    else:
        _rt.set_thread_disabled(True)
    ins_memos = InsMemoCache()
    try:
        # 2. Compile profiled showcase functions at BOTH `FIRST` (`fast=True`) and `OPTIMIZING`!
        for code, dicts, pstore in showcase_profiles:
            rprof = RecordedProfile(pstore, resolve_code=runtime.resolve_code)
            try:
                compile_code(
                    code,
                    Inputs(tier=_FIRST_TIER, profile=rprof, dicts=dicts),
                    direct_entries=config.direct_entries,
                    strict_heap=strict_heap,
                    ins_memos=ins_memos,
                )
            except Exception:  # noqa: BLE001, S110
                pass
            try:
                sp = plan_sites(code, rprof, global_dicts=(id(dicts[0]), id(dicts[1])))
                compile_code(
                    code,
                    Inputs(tier=_DEFAULT_OPT_TIER, profile=rprof, dicts=dicts, site_plans=sp),
                    direct_entries=config.direct_entries,
                    strict_heap=strict_heap,
                    ins_memos=ins_memos,
                )
            except Exception:  # noqa: BLE001, S110
                pass

        # 3. Compile a diverse corpus slice at BOTH `FIRST` (`fast=True`) and `OPTIMIZING`!
        for idx, (code, dicts) in enumerate(train_slice):
            if idx < 12:
                try:
                    compile_code(
                        code,
                        Inputs(tier=_FIRST_TIER, profile=RecordedProfile(ProfileStore()), dicts=dicts),
                        direct_entries=config.direct_entries,
                        strict_heap=strict_heap,
                        ins_memos=ins_memos,
                    )
                except Exception:  # noqa: BLE001, S110
                    pass
            try:
                compile_code(
                    code,
                    Inputs(tier=_DEFAULT_OPT_TIER, profile=RecordedProfile(ProfileStore()), dicts=dicts),
                    direct_entries=config.direct_entries,
                    strict_heap=strict_heap,
                    ins_memos=ins_memos,
                )
            except Exception:  # noqa: BLE001, S110
                pass
            if rep is not None and label and rep.due() and (idx + 1) < len(train_slice):
                rep.log(f'{label}: corpus {idx + 1}/{len(train_slice)} ({time.perf_counter() - t_start:.1f}s)')

        # 4. Exercise relocatable compile + materialize on showcase so vault hot functions get Wave A profiles too.
        if include_vault_pass:
            if rep is not None and label and rep.due():
                rep.log(f'{label}: vault replay ({len(vault_samples)} samples)...')
            _replay_vault_loads(engine, vault_samples, target=target, config=config)
            for code, dicts, pstore in showcase_profiles:
                try:
                    rprof = RecordedProfile(pstore, resolve_code=runtime.resolve_code)
                    sp = plan_sites(code, rprof, global_dicts=(id(dicts[0]), id(dicts[1])))
                    art = compile_relocatable(
                        code,
                        Inputs(tier=_DEFAULT_OPT_TIER, profile=rprof, dicts=dicts, site_plans=sp),
                        target=target,
                        direct_entries=config.direct_entries,
                        memory_model=config.memory_model,
                        entry_mode=entry_mode,
                        cache_store=engine.router,
                        read_only=False,
                        ins_memos=ins_memos,
                    )
                    if caps_compatible(art.variant.cpu_caps, get_native_target().effective_cpu_caps):
                        materialize_artifact(
                            art,
                            code,
                            own_globals=dicts[0],
                            own_builtins=dicts[1],
                            direct_entries=config.direct_entries,
                            memory_model=config.memory_model,
                            target=target,
                            verify_epoch=False,
                            cache_store=engine.router,
                            read_only=False,
                            helpers_cache=engine.helpers_cache,
                        )
                except Exception:  # noqa: BLE001, S110
                    pass
    finally:
        ins_memos.clear()
        if use_self_accel:
            _rt.set_thread_disabled(True)
            _rt.set_thread_self_accel(False)
        else:
            _rt.set_thread_disabled(False)
    if rep is not None and label:
        rep.log(f'{label}: done ({time.perf_counter() - t_start:.1f}s)')


def _new_despecializations(
        previous: frozenset[int],
        sites: ta.Mapping[int, int],
) -> frozenset[int] | None:
    # CodeState counts span all attachments. Live tier-ups can replace the current metadata independently
    # of the pack. Only offsets already included in the staged version have actually been addressed.
    added = frozenset(off for off, count in sites.items() if count > 0) - previous
    return previous | added if added else None


def _presettle_deopted_entries(
        entries: ta.Sequence[HotFuncEntry],
        code_by_dig: ta.Mapping[str, tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]], str]],
        *,
        engine: CachingHirEngine,
        runtime: ta.Any,
        target: Target,
        epoch: str,
        entry_mode: str,
        direct_entries: bool,
        memory_model: str,
        workers: int,
        training_profiles: ta.Mapping[str, ProfileStore],
        staged_sites: dict[str, frozenset[int]],
        rep: _Progress | None = None,
        label: str = '',
) -> int:
    """
    Recompile any bundled hot-set function that recorded deopts during the post-Wave-B settle exercise,
    despecializing the exact bytecode offsets that deopted so the bundled wheel pack ships pre-settled.
    """

    store = engine.router.fixed_store
    if store is None:
        return 0
    native_caps = get_native_target().effective_cpu_caps
    if not caps_compatible(target.effective_cpu_caps, native_caps):
        return 0

    to_fix: list[tuple[HotFuncEntry, frozenset[int]]] = []
    for entry in entries:
        rec = code_by_dig.get(entry.digest_hex)
        if rec is None:
            continue
        code, _dicts, _mname = rec
        if (previous := staged_sites.get(entry.digest_hex)) is None:
            continue
        sites = _rt.get_code_state(code).get('deopt_sites') or {}
        if (despec := _new_despecializations(previous, sites)) is not None:
            to_fix.append((entry, despec))

    if not to_fix:
        if rep is not None and label:
            rep.log(f'{label}: 0 deopted functions (settled)')
        return 0

    t_fix = time.perf_counter()
    if rep is not None and label:
        rep.log(f'{label}: recompiling {len(to_fix)} deopted functions...')

    def _fix_one(
            idx: int,
            item: tuple[HotFuncEntry, frozenset[int]],
    ) -> tuple[int, HotFuncEntry, CachedArtifact | None]:
        _rt.set_thread_disabled(True)
        entry, despec = item
        code, dicts, _mname = code_by_dig[entry.digest_hex]
        art, _bucket, _detail = _compile_one_hot_entry(
            entry,
            code,
            dicts,
            engine=engine,
            runtime=runtime,
            target=target,
            epoch=epoch,
            entry_mode=entry_mode,
            direct_entries=direct_entries,
            memory_model=memory_model,
            use_self_accel=True,
            verify_materialize=False,
            despecialize=despec,
            training_profile=training_profiles.get(entry.digest_hex),
        )
        return idx, entry, art

    # Separate generations even if fewer than flush_entries were emitted. On reload a new artifact must
    # precede any equivalent old variant with a different serialized subkey.
    store.flush(compact=False)
    fixed = 0
    n_workers = max(1, min(workers, len(to_fix)))
    results_by_idx: dict[int, tuple[HotFuncEntry, CachedArtifact | None]] = {}
    if n_workers <= 1:
        for idx, it in enumerate(to_fix):
            _, entry, art = _fix_one(idx, it)
            results_by_idx[idx] = (entry, art)
            if rep is not None and label and rep.due() and (idx + 1) < len(to_fix):
                rep.log(f'{label}: recompiled {idx + 1}/{len(to_fix)} ({time.perf_counter() - t_fix:.1f}s)')
    else:
        prog = rep if rep is not None else _Progress(None)
        done_n = 0

        def _on_fix_done(fut: cf.Future[tuple[int, HotFuncEntry, CachedArtifact | None]]) -> None:
            nonlocal done_n
            idx, entry, art = fut.result()
            results_by_idx[idx] = (entry, art)
            done_n += 1
            if label and prog.due() and done_n < len(to_fix):
                prog.log(f'{label}: recompiled {done_n}/{len(to_fix)} ({time.perf_counter() - t_fix:.1f}s)')

        def _on_fix_wait(remaining: int) -> None:
            if label:
                active = min(n_workers, remaining)
                prog.log(
                    f'{label}: recompiled {done_n}/{len(to_fix)} '
                    f'({active} active, {time.perf_counter() - t_fix:.1f}s)',
                )

        with cf.ThreadPoolExecutor(max_workers=n_workers) as pool:
            futs = [pool.submit(_fix_one, idx, it) for idx, it in enumerate(to_fix)]
            _drain_futures(futs, prog, on_done=_on_fix_done, on_wait=_on_fix_wait)

    for idx in range(len(to_fix)):
        entry, art = results_by_idx[idx]
        if art is None:
            continue
        code, dicts, _mname = code_by_dig[entry.digest_hex]
        store.save_artifact(art)
        if engine.try_load_code(code, dicts, runtime=runtime, is_preload=True):
            staged_sites[entry.digest_hex] = frozenset(art.hir_meta.despecialized)
            fixed += 1
    if entry_mode == 'vectorcall' and _rt.pending_swaps() > 0:
        runtime.flush_swaps()
    if rep is not None and label:
        rep.log(f'{label}: recompiled {fixed}/{len(to_fix)} deopted functions ({time.perf_counter() - t_fix:.1f}s)')
    return fixed


def _compile_missing_hot_entries(
        entries: ta.Sequence[HotFuncEntry],
        code_by_dig: ta.Mapping[str, tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]], str]],
        *,
        engine: CachingHirEngine,
        runtime: ta.Any,
        target: Target,
        epoch: str,
        entry_mode: str,
        direct_entries: bool,
        memory_model: str,
        existing_keys: set[str],
        use_self_accel: bool,
        attach_loaded: bool = False,
        workers: int = 1,
        failures: dict[str, tuple[str, str]] | None = None,
        rep: _Progress | None = None,
) -> int:
    """
    Explicitly compile discovered hot-set functions at `target`, reusing live tier-1 `ProfileStore`s when available.
    Compiles smaller inner functions first (Batch 1), attaches them so they self-accelerate, then compiles larger
    pass drivers (Batch 2) across `workers` free-threaded threads.
    """

    compiled = 0
    store = engine.router.fixed_store
    if store is None:
        return 0
    native_caps = get_native_target().effective_cpu_caps
    can_attach = attach_loaded and caps_compatible(target.effective_cpu_caps, native_caps)
    n_workers = max(1, workers)
    prog = rep if rep is not None else _Progress(None)

    todo = [e for e in entries if e.digest_hex not in existing_keys and e.digest_hex in code_by_dig]
    batch_small = sorted((e for e in todo if e.bytecode_bytes <= 2048), key=lambda e: -e.self_seconds)
    batch_large = sorted((e for e in todo if e.bytecode_bytes > 2048), key=lambda e: -e.self_seconds)

    def _run_batch(batch: list[HotFuncEntry], *, do_attach: bool, batch_label: str) -> None:
        if not batch:
            return
        verify_mat = (not do_attach) and caps_compatible(target.effective_cpu_caps, native_caps)
        t_batch = time.perf_counter()
        done_n = 0
        ok_n = 0
        fail_n = 0
        prog.log(f'mode={entry_mode}: wave B {batch_label}: compiling {len(batch)} functions...')

        def _commit(
                entry: HotFuncEntry,
                art: CachedArtifact | None,
                bucket: str | None,
                detail: str | None,
        ) -> None:
            nonlocal compiled
            nonlocal done_n
            nonlocal ok_n
            nonlocal fail_n
            done_n += 1
            if art is None:
                fail_n += 1
                if failures is not None:
                    failures[entry.digest_hex] = (
                        bucket or 'CompileError',
                        detail or 'compile_relocatable failed',
                    )
            else:
                code, dicts, _mname = code_by_dig[entry.digest_hex]
                store.save_artifact(art)
                attached = True
                if do_attach:
                    before_lfr = dict(engine.stats.load_failure_reasons)
                    if not engine.try_load_code(code, dicts, runtime=runtime, is_preload=True):
                        attached = False
                        fail_n += 1
                        if failures is not None:
                            added = [
                                r for r, cnt in engine.stats.load_failure_reasons.items()
                                if cnt > before_lfr.get(r, 0)
                            ]
                            reason = added[0] if added else 'preload_attach_failed'
                            failures[entry.digest_hex] = (f'AttachError:{reason}', f'try_load_code failed: {reason}')
                    elif entry_mode == 'vectorcall' and runtime is not None and _rt.pending_swaps() > 0:
                        runtime.flush_swaps()
                if attached:
                    if failures is not None:
                        failures.pop(entry.digest_hex, None)
                    existing_keys.add(entry.digest_hex)
                    compiled += 1
                    ok_n += 1
            if prog.due() and done_n < len(batch):
                prog.log(
                    f'mode={entry_mode}: wave B {batch_label}: {done_n}/{len(batch)} '
                    f'({ok_n} ok, {fail_n} failed, {time.perf_counter() - t_batch:.1f}s)',
                )

        if n_workers <= 1 or len(batch) <= 1:
            batch_memos = InsMemoCache()
            try:
                for entry in batch:
                    code, dicts, _mname = code_by_dig[entry.digest_hex]
                    art, bucket, detail = _compile_one_hot_entry(
                        entry,
                        code,
                        dicts,
                        engine=engine,
                        runtime=runtime,
                        target=target,
                        epoch=epoch,
                        entry_mode=entry_mode,
                        direct_entries=direct_entries,
                        memory_model=memory_model,
                        use_self_accel=use_self_accel,
                        verify_materialize=verify_mat,
                        ins_memos=batch_memos,
                    )
                    _commit(entry, art, bucket, detail)
            finally:
                batch_memos.clear()
            prog.log(
                f'mode={entry_mode}: wave B {batch_label} done: '
                f'{ok_n}/{len(batch)} ok, {fail_n} failed ({time.perf_counter() - t_batch:.1f}s)',
            )
            return

        pool_workers = min(n_workers, len(batch))
        memo_pool: collections.deque[InsMemoCache] = collections.deque(InsMemoCache() for _ in range(pool_workers))
        memo_pool_lock = threading.Lock()

        def _worker_task(entry: HotFuncEntry) -> tuple[HotFuncEntry, CachedArtifact | None, str | None, str | None]:
            _rt.set_thread_disabled(True)
            with memo_pool_lock:
                tmemos = memo_pool.pop() if memo_pool else InsMemoCache()
            try:
                code, dicts, _mname = code_by_dig[entry.digest_hex]
                art, bucket, detail = _compile_one_hot_entry(
                    entry,
                    code,
                    dicts,
                    engine=engine,
                    runtime=runtime,
                    target=target,
                    epoch=epoch,
                    entry_mode=entry_mode,
                    direct_entries=direct_entries,
                    memory_model=memory_model,
                    use_self_accel=use_self_accel,
                    verify_materialize=verify_mat,
                    ins_memos=tmemos,
                )
            finally:
                with memo_pool_lock:
                    memo_pool.append(tmemos)
            return entry, art, bucket, detail

        def _on_done(fut: cf.Future[tuple[HotFuncEntry, CachedArtifact | None, str | None, str | None]]) -> None:
            entry, art, bucket, detail = fut.result()
            _commit(entry, art, bucket, detail)

        def _on_wait(remaining: int) -> None:
            active = min(pool_workers, remaining)
            prog.log(
                f'mode={entry_mode}: wave B {batch_label}: {done_n}/{len(batch)} '
                f'({ok_n} ok, {fail_n} failed, {active} active, {time.perf_counter() - t_batch:.1f}s)',
            )

        try:
            with cf.ThreadPoolExecutor(max_workers=pool_workers) as pool:
                futs = [pool.submit(_worker_task, entry) for entry in batch]
                _drain_futures(futs, prog, on_done=_on_done, on_wait=_on_wait)
        finally:
            while memo_pool:
                memo_pool.pop().clear()

        prog.log(
            f'mode={entry_mode}: wave B {batch_label} done: '
            f'{ok_n}/{len(batch)} ok, {fail_n} failed ({time.perf_counter() - t_batch:.1f}s)',
        )

    batches = [
        (b, desc)
        for b, desc in ((batch_small, 'small <=2KB'), (batch_large, 'large >2KB'))
        if b
    ]
    for b_idx, (batch, desc) in enumerate(batches, 1):
        # Batch 1: smaller inner loops first -> attach so Batch 2 compiles at self-accelerated native speed!
        _run_batch(batch, do_attach=can_attach, batch_label=f'batch {b_idx}/{len(batches)} ({desc})')
    return compiled


def _train_one_mode(
        entry_mode: str,
        *,
        config: BundleConfig,
        discovery: DiscoveryResult,
        corpus: ta.Sequence[tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]]]],
        code_by_dig: ta.Mapping[str, tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]], str]],
        target: Target,
        epoch: str,
        stage_dir: str,
        rep: _Progress | None = None,
) -> dict[str, tuple[str, str]]:
    from ... import api  # noqa: PLC0415
    from ... import runtime as prt  # noqa: PLC0415

    prog = rep if rep is not None else _Progress(None)
    t_mode = time.perf_counter()
    hookless = entry_mode == 'vectorcall'
    train_pkgs = list(config.compiler_packages)
    if config.include_vault and 'hir.vault' not in train_pkgs:
        train_pkgs.append('hir.vault')

    build_workers = _effective_build_workers(config.workers)
    prog.log(f'mode={entry_mode}: installing session & building entry stubs (workers={build_workers})...')

    # Keep thresholds at 10**9 so ONLY our exact discovered hot set is compiled (zero wasted cold compiles).
    api.install(
        engine='hir',
        hookless=hookless,
        direct_entries=config.direct_entries,
        memory_model=config.memory_model,
        threshold=10**9,
        compile_workers=config.compile_workers,
        self_accel=True,
        self_threshold=10**9,
        self_interleave=0,
        self_max_bytecode=config.max_bytecode,
        max_bytecode=max(config.max_bytecode, 12288),
        self_packages=tuple(train_pkgs),
        vault=VaultConfig(
            enabled=True,
            cache_dir=stage_dir,
            use_bundled=False,
            target_cpu_caps=target.effective_cpu_caps,
            epoch=epoch,
            single_pass=True,
            use_profiles=False,
            auto_compact=False,
            flush_entries=64,
        ),
    )
    try:
        eng = prt._RUNTIME._engine  # noqa: SLF001
        if not isinstance(eng, CachingHirEngine):
            raise TypeError(f'expected CachingHirEngine, got {type(eng)}')

        # Nested showcase compiles should not enqueue independent live compiler replacements mid-replay.
        eng.self_enqueue = False

        # Ensure entry stubs are compiled & persisted at portable baseline `target.effective_cpu_caps`.
        if config.direct_entries:
            ensure_cached_entry_stubs(eng.router, target=target, read_only=False, disable_hook=True)

        all_hot = (*discovery.vault_entries, *discovery.compiler_entries)

        # Wave A: compile ONLY the discovered hot set to fast tier-1 profiling code, then run a slice of the
        # training corpus so every hot function collects real production receiver/operand/callee profiles.
        _rt.set_thread_disabled(True)
        try:
            wave_a_pairs = [code_by_dig[e.digest_hex] for e in all_hot if e.digest_hex in code_by_dig]
            t_t1 = time.perf_counter()
            prog.log(f'mode={entry_mode}: wave A tier-1 compiling {len(wave_a_pairs)} hot functions...')
            if build_workers <= 1 or len(wave_a_pairs) <= 1:
                for idx, (code, dicts, _mname) in enumerate(wave_a_pairs, 1):
                    try:
                        eng.compile_one(prt._RUNTIME, INLINE_COMPILE_WORKER, CompileJob(code, dicts))  # noqa: SLF001
                    except Exception:  # noqa: BLE001, S110
                        pass
                    if prog.due() and idx < len(wave_a_pairs):
                        prog.log(
                            f'mode={entry_mode}: wave A tier-1 {idx}/{len(wave_a_pairs)} '
                            f'({time.perf_counter() - t_t1:.1f}s)',
                        )
            else:
                t1_done = 0

                def _tier1_task(
                        pair: tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]], str],
                ) -> None:
                    _rt.set_thread_disabled(True)
                    code, dicts, _mname = pair
                    try:
                        eng.compile_one(prt._RUNTIME, INLINE_COMPILE_WORKER, CompileJob(code, dicts))  # noqa: SLF001
                    except Exception:  # noqa: BLE001, S110
                        pass

                def _on_t1_done(fut: cf.Future[None]) -> None:
                    nonlocal t1_done
                    fut.result()
                    t1_done += 1
                    if prog.due() and t1_done < len(wave_a_pairs):
                        prog.log(
                            f'mode={entry_mode}: wave A tier-1 {t1_done}/{len(wave_a_pairs)} '
                            f'({time.perf_counter() - t_t1:.1f}s)',
                        )

                pool_workers = min(build_workers, len(wave_a_pairs))

                def _on_t1_wait(remaining: int) -> None:
                    active = min(pool_workers, remaining)
                    prog.log(
                        f'mode={entry_mode}: wave A tier-1 {t1_done}/{len(wave_a_pairs)} '
                        f'({active} active, {time.perf_counter() - t_t1:.1f}s)',
                    )

                with cf.ThreadPoolExecutor(max_workers=pool_workers) as pool:
                    futs = [pool.submit(_tier1_task, pair) for pair in wave_a_pairs]
                    _drain_futures(futs, prog, on_done=_on_t1_done, on_wait=_on_t1_wait)

            prog.log(
                f'mode={entry_mode}: wave A tier-1 done '
                f'({len(wave_a_pairs)}/{len(wave_a_pairs)} in {time.perf_counter() - t_t1:.1f}s)',
            )

            if hookless and _rt.pending_swaps() > 0:
                prt._RUNTIME.flush_swaps()  # noqa: SLF001
        finally:
            _rt.set_thread_disabled(False)

        showcase = _build_feature_showcase()
        vault_samples = [
            code_by_dig[e.digest_hex][:2] for e in discovery.compiler_entries[:12]
            if discovery.vault_entries and e.digest_hex in code_by_dig
        ]
        _run_wave_a_training(
            corpus=corpus,
            showcase=showcase,
            engine=eng,
            runtime=prt._RUNTIME,  # noqa: SLF001
            target=target,
            config=config,
            entry_mode=entry_mode,
            use_self_accel=True,
            include_vault_pass=config.include_vault,
            vault_samples=vault_samples,
            rep=prog,
            label=f'mode={entry_mode}: wave A training',
        )

        # Wave B: compile the hot set to relocatable tier-2 optimizing artifacts at portable baseline `cpu_caps`
        # using the real Wave A profiles, attaching each as it finishes so self-accel speeds up larger functions!
        # Loading a relocatable artifact installs an empty profile store. Keep Wave A's stores for both
        # replays so fixing one guard doesn't discard feedback about every other site in that function.
        training_profiles: dict[str, ProfileStore] = {}
        for entry in all_hot:
            if (record := code_by_dig.get(entry.digest_hex)) is not None:
                meta = prt._RUNTIME.get_compiled_metadata(record[0])  # noqa: SLF001
                if meta and isinstance(profile := meta.get('profile'), ProfileStore):
                    training_profiles[entry.digest_hex] = profile

        existing_keys: set[str] = set()
        mode_failures: dict[str, tuple[str, str]] = {}
        _compile_missing_hot_entries(
            all_hot,
            code_by_dig,
            engine=eng,
            runtime=prt._RUNTIME,  # noqa: SLF001
            target=target,
            epoch=epoch,
            entry_mode=entry_mode,
            direct_entries=config.direct_entries,
            memory_model=config.memory_model,
            existing_keys=existing_keys,
            use_self_accel=True,
            attach_loaded=True,
            workers=build_workers,
            failures=mode_failures,
            rep=prog,
        )

        # An early guard can hide a later exit. Re-exercise the replacements once. Take up to twelve
        # inputs across the size-sorted corpus to include the larger control-flow graphs on both passes.
        staged_sites: dict[str, frozenset[int]] = {k: frozenset() for k in existing_keys}
        count = min(len(corpus), 12)
        sample = [corpus[(i + 1) * len(corpus) // count - 1] for i in range(count)]
        for pass_idx in range(1, 3):
            _run_wave_a_training(
                corpus=sample,
                showcase=showcase,
                engine=eng,
                runtime=prt._RUNTIME,  # noqa: SLF001
                target=target,
                config=config,
                entry_mode=entry_mode,
                use_self_accel=True,
                include_vault_pass=config.include_vault,
                vault_samples=vault_samples,
                rep=prog,
                label=f'mode={entry_mode}: pre-settle {pass_idx}/2 replay',
            )
            _presettle_deopted_entries(
                all_hot,
                code_by_dig,
                engine=eng,
                runtime=prt._RUNTIME,  # noqa: SLF001
                target=target,
                epoch=epoch,
                entry_mode=entry_mode,
                direct_entries=config.direct_entries,
                memory_model=config.memory_model,
                workers=build_workers,
                training_profiles=training_profiles,
                staged_sites=staged_sites,
                rep=prog,
                label=f'mode={entry_mode}: pre-settle {pass_idx}/2',
            )

        # Also ensure entry stubs were saved at `target.effective_cpu_caps` (even if `_STUBS` was pre-populated).
        if config.direct_entries:
            from ...symbols import SymbolTable  # noqa: PLC0415
            from ..lowering import entries as _entries  # noqa: PLC0415

            lay = _entries.layout()
            if lay.code_extra_index < (1 << 63) and eng.router.load_entry_stubs(
                lay.code_extra_index, cpu_caps=target.effective_cpu_caps,
            ) is None:
                ll_helpers = SymbolTable(_rt.get_helper_addrs())
                raw_st = encode_stub_bundle(build_relocatable_stubs(ll_helpers, target, epoch=epoch))
                eng.router.save_entry_stubs(lay.code_extra_index, raw_st, cpu_caps=target.effective_cpu_caps)

        eng.flush(compact=False)
        prog.log(
            f'mode={entry_mode}: done ({len(existing_keys)} compiled, {len(mode_failures)} failed '
            f'in {time.perf_counter() - t_mode:.1f}s)',
        )
        return mode_failures
    finally:
        api.shutdown()


def _emit_bundled_l1_pack(
        stage_dirs: ta.Sequence[str],
        out_dir: str,
        *,
        discovery: DiscoveryResult,
        config: BundleConfig,
        target: Target,
        epoch: str,
) -> tuple[str, int, int, int, int, frozenset[str]]:
    """
    Filter staged packs strictly to the discovered hot set + stubs, enforce `config.max_code_bytes` in discovery
    order, strip build-machine source metadata, and emit one compacted `L1` bundled `.pvpack`.
    Returns `(pack_path, n_artifacts, n_entry_stubs, n_ll_stubs, total_text_bytes, bundled_digests)`.
    """

    eff_caps = target.effective_cpu_caps
    arch = target.arch

    # Preserve deterministic priority: vault bootstrap entries first (small, speeds up preload), then compiler hot set
    # in discovery order (self-time leaders before the supplementary call-count selection).
    priority_digests: list[bytes] = []
    seen_prio: set[bytes] = set()
    for ent in (*discovery.vault_entries, *discovery.compiler_entries):
        d = bytes.fromhex(ent.digest_hex)
        if d not in seen_prio:
            seen_prio.add(d)
            priority_digests.append(d)

    # Read all staged packs newest-first across every staged mode directory.
    stub_items: dict[tuple[int, bytes, bytes], PackWriteItem] = {}
    artifacts_by_digest: dict[bytes, dict[tuple[VariantSpec, tuple[ObjRef, ObjRef] | None], CachedArtifact]] = {}

    for sroot in stage_dirs:
        pdir = os.path.join(sroot, str(CACHE_FORMAT_VERSION))
        if not os.path.isdir(pdir):
            continue
        parsed_list = []
        for entry in os.scandir(pdir):
            if not entry.name.endswith(PACK_EXT) or entry.name.startswith('.tmp.'):
                continue
            p = parse_pack_filename(entry.name)
            if p is not None and p.arch == arch and p.epoch == epoch:
                parsed_list.append(p)

        for p in sort_packs_newest_first(parsed_list):
            ppath = os.path.join(pdir, p.filename)
            try:
                rdr = PackReader(ppath, parsed=p)
            except (OSError, PackFormatError):
                continue
            try:
                for meta in rdr.entries:
                    if not caps_compatible(meta.cpu_caps, eff_caps):
                        continue
                    if meta.kind in (EntryKind.ENTRY_STUBS, EntryKind.LL_STUB):
                        ck = (meta.kind, meta.key, meta.subkey)
                        if ck in stub_items:
                            continue
                        try:
                            raw = rdr.read_payload(meta)
                        except (OSError, PackFormatError):
                            continue
                        stub_items[ck] = PackWriteItem(
                            kind=meta.kind,
                            key=meta.key,
                            subkey=meta.subkey,
                            raw_bytes=raw,
                            flags=0,
                            source_relpath='',
                            source_mtime_ns=0,
                            source_size=0,
                            qualname=meta.qualname,
                            cpu_caps=meta.cpu_caps,
                        )
                    elif meta.kind == EntryKind.ARTIFACT:
                        if meta.key not in seen_prio:
                            continue
                        try:
                            art = decode_artifact(rdr.read_payload(meta))
                        except Exception:  # noqa: BLE001, S112
                            continue
                        if art.epoch != epoch or art.variant.arch != arch:
                            continue
                        if not caps_compatible(art.variant.cpu_caps, eff_caps):
                            continue
                        if art.variant.entry_mode not in config.entry_modes:
                            continue
                        # As in VaultRouter, compare semantic keys. Marshal can encode identical strings
                        # differently depending on interning. Keeping both can resurrect a pre-settle version.
                        sub = (art.variant, art.watch_dicts_refs)
                        grp = artifacts_by_digest.setdefault(meta.key, {})
                        prev = grp.get(sub)
                        if prev is None or (prev.hir_meta.held_back and not art.hir_meta.held_back):
                            grp[sub] = art
            finally:
                rdr.close()

    write_items: list[PackWriteItem] = list(stub_items.values())
    n_entry_stubs = sum(1 for it in write_items if it.kind == EntryKind.ENTRY_STUBS)
    n_ll_stubs = sum(1 for it in write_items if it.kind == EntryKind.LL_STUB)

    total_text_bytes = 0
    n_artifacts = 0
    budget = config.max_code_bytes

    for dig in priority_digests:
        grp_opt = artifacts_by_digest.get(dig)
        if not grp_opt:
            continue
        arts = sorted(
            grp_opt.values(),
            key=lambda a: (a.hir_meta.held_back, a.variant.entry_mode, a.variant.observed),
        )
        group_bytes = sum(_artifact_text_bytes(a) for a in arts)
        if budget > 0 and n_artifacts > 0 and (total_text_bytes + group_bytes) > budget:
            continue
        for art in arts:
            raw = encode_artifact(art, compress=False)
            write_items.append(PackWriteItem(
                kind=int(EntryKind.ARTIFACT),
                key=art.code_digest,
                subkey=variant_subkey(art),
                raw_bytes=raw,
                flags=ENTRY_FLAG_HELD_BACK if art.hir_meta.held_back else 0,
                source_relpath='',
                source_mtime_ns=0,
                source_size=0,
                qualname=art.hir_meta.qualname,
                cpu_caps=art.variant.cpu_caps,
            ))
            total_text_bytes += _artifact_text_bytes(art)
            n_artifacts += 1

    os.makedirs(out_dir, exist_ok=True)
    # Remove any older bundled packfiles for this arch so only one clean L1 bundled pack ships per arch.
    for entry in list(os.scandir(out_dir)):
        if entry.name.endswith(PACK_EXT):
            parsed = parse_pack_filename(entry.name)
            if parsed is not None and parsed.arch == arch:
                try:
                    os.unlink(entry.path)
                except OSError:
                    pass

    pack_path = write_pack(
        out_dir,
        arch=arch,
        epoch=epoch,
        level=1,
        items=write_items,
        compress=config.compress,
        pack_id=config.pack_id or uuid.uuid7().hex,
        pack_flags=PACK_FLAG_BUNDLED,
    )
    bundled_digests = frozenset(it.key.hex() for it in write_items if it.kind == EntryKind.ARTIFACT)
    return pack_path, n_artifacts, n_entry_stubs, n_ll_stubs, total_text_bytes, bundled_digests


def build_bundle(
        out_dir: str | None = None,
        *,
        config: BundleConfig = BundleConfig(),
        discovery: DiscoveryResult | None = None,
        progress: ProgressCallback | None = None,
) -> BundleResult:
    """
    Discover the Pareto compiler hot set (unless `discovery` is passed), compile it at portable baseline CPU
    capabilities, and emit one compacted `L1` `.pvpack` (+ optional JSON manifest) into `out_dir` (defaulting to
    `paal/hir/vault/bundled/<CACHE_FORMAT_VERSION>/`).
    """

    if _rt.is_installed():
        raise RuntimeError('build_bundle() must be called while paal is uninstalled')

    rep = _Progress(progress)
    t0 = time.perf_counter()
    native = get_native_target()
    target_caps = (
        int(config.cpu_caps)
        if config.cpu_caps is not None
        else baseline_cpu_caps(native.arch, native.platform)
    )
    if not caps_compatible(target_caps, native.effective_cpu_caps):
        raise ValueError(
            f'requested cpu_caps ({format_cpu_caps(native.arch, target_caps)}) is not supported on this host '
            f'({format_cpu_caps(native.arch, native.effective_cpu_caps)})',
        )

    target = Target(arch=native.arch, platform=native.platform, cpu_caps=target_caps)
    eff_revision = config.revision if config.revision is not None else _paal_revision
    epoch = config.epoch if config.epoch is not None else compute_epoch(mode='fast', revision=eff_revision)
    dest_dir = os.path.abspath(out_dir) if out_dir is not None else bundled_vault_dir()
    caps_name = format_cpu_caps(target.arch, target_caps)
    workers = _effective_build_workers(config.workers)
    rep.log(
        f'bundle: target={target.platform}/{target.arch} caps={caps_name} epoch={epoch} '
        f'modes={",".join(config.entry_modes)} workers={workers}',
    )

    disc = discovery if discovery is not None else discover_hot_set(config, progress=progress)
    rep.log(
        f'bundle: resolving hot-set code objects '
        f'({len(disc.compiler_entries)} compiler + {len(disc.vault_entries)} vault)...',
    )
    corpus = _collect_corpus_codes(
        config.corpus_modules,
        max_functions=config.corpus_max_functions,
        max_bytecode=config.corpus_max_bytecode,
    )

    comp_prefixes = tuple(_norm_pkg_prefix(p) for p in config.compiler_packages)
    vault_prefix = f'{_ROOT_PKG}.hir.vault'
    _, comp_by_dig = _build_code_lookup(comp_prefixes, exclude_prefixes=(vault_prefix,))
    _, vault_by_dig = _build_code_lookup((vault_prefix,), exclude_modules=_EXCLUDED_VAULT_MODULES)
    code_by_dig = {**comp_by_dig, **vault_by_dig}

    stage_dirs: list[str] = []
    build_failures: dict[str, tuple[str, str]] = {}
    with tempfile.TemporaryDirectory(prefix='paal-bundle-stage-') as tmp_root:
        for mode in config.entry_modes:
            if mode not in ('hook', 'vectorcall'):
                raise ValueError(f'unsupported bundle entry_mode: {mode!r} (expected "hook" or "vectorcall")')
            sdir = os.path.join(tmp_root, mode)
            os.makedirs(sdir, exist_ok=True)
            stage_dirs.append(sdir)
            mode_failures = _train_one_mode(
                mode,
                config=config,
                discovery=disc,
                corpus=corpus,
                code_by_dig=code_by_dig,
                target=target,
                epoch=epoch,
                stage_dir=sdir,
                rep=rep,
            )
            for dig_hex, pair in mode_failures.items():
                build_failures.setdefault(dig_hex, pair)

        t_pack = time.perf_counter()
        rep.log(f'bundle: filtering & writing L1 pack to {dest_dir}...')
        pack_path, n_arts, n_estubs, n_llstubs, total_text_bytes, bundled = _emit_bundled_l1_pack(
            stage_dirs,
            dest_dir,
            discovery=disc,
            config=config,
            target=target,
            epoch=epoch,
        )

    # Discovery coverage is an upper bound. Count each function once, after relocation, filtering and budgeting.
    bundled_seconds = sum(e.self_seconds for e in disc.compiler_entries if e.digest_hex in bundled)
    total_seconds = disc.total_compiler_self_seconds
    bundled_share = bundled_seconds / total_seconds if total_seconds else 0.0
    pack_bytes = os.path.getsize(pack_path)
    elapsed = time.perf_counter() - t0
    rep.log(
        f'bundle: wrote L1 pack ({n_arts} artifacts + {n_estubs} entry_stubs + {n_llstubs} ll_stubs, '
        f'{pack_bytes / (1024 * 1024):.2f} MiB zstd in {time.perf_counter() - t_pack:.1f}s)',
    )

    manifest_path: str | None = None
    if config.write_manifest:
        failure_reasons: dict[str, int] = {}
        missing_details: dict[str, str] = {}
        seen_missing: set[str] = set()
        for e in (*disc.vault_entries, *disc.compiler_entries):
            if e.digest_hex in bundled or e.digest_hex in seen_missing:
                continue
            seen_missing.add(e.digest_hex)
            label = f'{e.module}:{e.qualname}'
            if e.digest_hex in build_failures:
                bucket, detail = build_failures[e.digest_hex]
            elif e.digest_hex not in code_by_dig:
                bucket, detail = 'LookupError:code_not_found', 'discovered code object missing from lookup'
            else:
                bucket, detail = 'BudgetExceeded', 'excluded by max_code_bytes budget'
            failure_reasons[bucket] = failure_reasons.get(bucket, 0) + 1
            missing_details[label] = detail

        manifest_path = os.path.join(dest_dir, BUNDLE_MANIFEST_FILENAME)
        manifest = {
            'format_version': CACHE_FORMAT_VERSION,
            'arch': target.arch,
            'platform': target.platform,
            'cpu_caps': target_caps,
            'cpu_caps_name': caps_name,
            'epoch': epoch,
            'revision': eff_revision,
            'entry_modes': list(config.entry_modes),
            'memory_model': config.memory_model,
            'direct_entries': config.direct_entries,
            'discovered_compiler': len(disc.compiler_entries),
            'discovered_vault': len(disc.vault_entries),
            'bundled_artifacts': n_arts,
            'bundled_entry_stubs': n_estubs,
            'bundled_ll_stubs': n_llstubs,
            'captured_share': round(disc.captured_share, 4),
            'bundled_share': round(bundled_share, 4),
            'missing_compiler': [
                f'{e.module}:{e.qualname}' for e in disc.compiler_entries if e.digest_hex not in bundled
            ],
            'build_failure_reasons': dict(sorted(failure_reasons.items())),
            'missing_details': missing_details,
            'vault_functions': [
                {
                    'module': e.module,
                    'qualname': e.qualname,
                    'self_seconds': round(e.self_seconds, 4),
                    'bundled': e.digest_hex in bundled,
                }
                for e in disc.vault_entries
            ],
            'total_text_bytes': total_text_bytes,
            'pack_bytes': pack_bytes,
            'pack_filename': os.path.basename(pack_path),
            'build_seconds': round(elapsed, 3),
            'top_functions': [
                {
                    'module': e.module,
                    'qualname': e.qualname,
                    'self_seconds': round(e.self_seconds, 4),
                    'bytecode_bytes': e.bytecode_bytes,
                    'bundled': e.digest_hex in bundled,
                }
                for e in disc.compiler_entries[:25]
            ],
        }
        tmp_m = manifest_path + f'.tmp.{os.getpid()}'
        with open(tmp_m, 'w', encoding='utf-8') as f:
            json.dump(manifest, f, indent=2)
            f.write('\n')
        os.replace(tmp_m, manifest_path)

    return BundleResult(
        pack_path=pack_path,
        manifest_path=manifest_path,
        arch=target.arch,
        platform=target.platform,
        cpu_caps=target_caps,
        cpu_caps_name=caps_name,
        epoch=epoch,
        revision=eff_revision,
        entry_modes=config.entry_modes,
        discovered_compiler=len(disc.compiler_entries),
        discovered_vault=len(disc.vault_entries),
        bundled_artifacts=n_arts,
        bundled_entry_stubs=n_estubs,
        bundled_ll_stubs=n_llstubs,
        captured_share=disc.captured_share,
        bundled_share=bundled_share,
        total_text_bytes=total_text_bytes,
        pack_bytes=pack_bytes,
        build_seconds=elapsed,
    )


##
# Wheel injection helper (atomic `.whl` update with exact `RECORD` hashes)


def _record_hash(data: bytes) -> str:
    digest = hashlib.sha256(data).digest()
    return 'sha256=' + base64.urlsafe_b64encode(digest).rstrip(b'=').decode('ascii')


def inject_bundle_into_wheel(
        wheel_path: str,
        bundle_dir: str,
        *,
        version: int = CACHE_FORMAT_VERSION,
        progress: ProgressCallback | None = None,
) -> dict[str, ta.Any]:
    """
    Insert bundled `.pvpack` (and `bundle-manifest.json`) files from `bundle_dir` into an existing `.whl` under
    `<pkg>/hir/vault/bundled/<version>/`, updating `<dist>.dist-info/RECORD` atomically without touching `_rt.so`
    or any other existing archive member.
    """

    rep = _Progress(progress)
    abs_whl = os.path.abspath(wheel_path)
    abs_bdir = os.path.abspath(bundle_dir)
    if not os.path.isfile(abs_whl):
        raise FileNotFoundError(f'wheel not found: {abs_whl}')
    if not os.path.isdir(abs_bdir):
        raise FileNotFoundError(f'bundle dir not found: {abs_bdir}')

    # Accept either `<dir>/<ver>` or `<dir>` directly.
    ver_sub = os.path.join(abs_bdir, str(version))
    src_dir = ver_sub if os.path.isdir(ver_sub) else abs_bdir

    prefix_in_whl = posixpath.join(_ROOT_PKG, 'hir', 'vault', BUNDLED_VAULT_DIRNAME, str(version))
    to_add: dict[str, bytes] = {}
    for entry in sorted(os.scandir(src_dir), key=lambda e: e.name):
        if not entry.is_file(follow_symlinks=True):
            continue
        if not (entry.name.endswith(PACK_EXT) or entry.name == BUNDLE_MANIFEST_FILENAME):
            continue
        with open(entry.path, 'rb') as f:
            to_add[posixpath.join(prefix_in_whl, entry.name)] = f.read()

    if not to_add:
        raise ValueError(f'no bundled {PACK_EXT} files found in {src_dir}')

    total_add_bytes = sum(len(v) for v in to_add.values())
    rep.log(
        f'wheel: injecting {len(to_add)} files ({total_add_bytes / (1024 * 1024):.2f} MiB) into {abs_whl}...',
    )

    fd, tmp_whl = tempfile.mkstemp(prefix='.tmp-bundle-', suffix='.whl', dir=os.path.dirname(abs_whl))
    os.close(fd)
    try:
        with zipfile.ZipFile(abs_whl, 'r') as zin:
            record_name: str | None = None
            for info in zin.infolist():
                if info.filename.endswith('.dist-info/RECORD'):
                    record_name = info.filename
                    break
            if record_name is None:
                raise ValueError(f'wheel has no .dist-info/RECORD: {abs_whl}')

            old_record_text = zin.read(record_name).decode('utf-8')
            old_rows = list(csv.reader(io.StringIO(old_record_text)))
            old_prefix = prefix_in_whl + '/'

            with zipfile.ZipFile(tmp_whl, 'w', compression=zipfile.ZIP_DEFLATED) as zout:
                for info in zin.infolist():
                    if info.filename == record_name or info.filename.startswith(old_prefix):
                        continue
                    # Preserve member bytes & metadata verbatim.
                    zout.writestr(info, zin.read(info.filename))

                for arcname, payload in sorted(to_add.items()):
                    # `.pvpack` is already zstd-compressed, so store uncompressed (`ZIP_STORED`) for zero double-deflate
                    # overhead and instant wheel extraction!
                    comp = zipfile.ZIP_STORED if arcname.endswith(PACK_EXT) else zipfile.ZIP_DEFLATED
                    zinfo = zipfile.ZipInfo(arcname, date_time=(2026, 1, 1, 0, 0, 0))
                    zinfo.compress_type = comp
                    zinfo.external_attr = 0o644 << 16
                    zout.writestr(zinfo, payload)

                # Rebuild RECORD keeping untouched rows + fresh SHA-256 rows for added bundle files.
                new_rows: list[list[str]] = []
                record_row: list[str] | None = None
                for row in old_rows:
                    if not row:
                        continue
                    if row[0] == record_name:
                        record_row = row
                        continue
                    if row[0].startswith(old_prefix):
                        continue
                    new_rows.append(row)

                for arcname, payload in sorted(to_add.items()):
                    new_rows.append([arcname, _record_hash(payload), str(len(payload))])
                new_rows.append(record_row if record_row is not None else [record_name, '', ''])

                rec_buf = io.StringIO()
                writer = csv.writer(rec_buf, lineterminator='\n')
                writer.writerows(new_rows)
                rec_info = zipfile.ZipInfo(record_name, date_time=(2026, 1, 1, 0, 0, 0))
                rec_info.compress_type = zipfile.ZIP_DEFLATED
                rec_info.external_attr = 0o644 << 16
                zout.writestr(rec_info, rec_buf.getvalue().encode('utf-8'))

        shutil.copymode(abs_whl, tmp_whl)
        os.replace(tmp_whl, abs_whl)
    except BaseException:
        try:
            os.unlink(tmp_whl)
        except OSError:
            pass
        raise

    return {
        'wheel': abs_whl,
        'added_files': sorted(to_add),
        'added_bytes': sum(len(v) for v in to_add.values()),
    }
