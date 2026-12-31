"""Programmatic corpus collection and Pareto hot-set discovery (`discover_hot_set`) for portable Vault bundles."""
import contextlib
import cProfile
import importlib
import os
import pstats
import tempfile
import time
import types
import typing as ta

from ....bytecode.codeattrs import code_bytes
from ....config import VaultConfig
from ....mir.backend import InsMemoCache
from ...profiling.reading import RecordedProfile
from ...profiling.store import ProfileStore
from ...runtime.compiling import Inputs
from ...runtime.compiling import compile_code
from ...runtime.tiers import OPTIMIZING as _DEFAULT_OPT_TIER
from ...runtime.warmup import warm_compiler
from ..engine import CachingHirEngine
from ..keys import code_digest
from ..preloading import collect_module_codes
from ..reloc import compile_relocatable
from ..warmup import warm_vault
from .config import _EXCLUDED_MODULE_SUBSTRS
from .config import _EXCLUDED_VAULT_MODULES
from .config import _ROOT_PKG
from .config import BundleConfig
from .config import DiscoveryResult
from .config import HotFuncEntry
from .config import ProgressCallback
from .config import _Progress


##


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
        if (
            not mname or
            _is_excluded_module(mname) or
            any(mname == ex or mname.startswith(ex + '.') for ex in exclude_modules)
        ):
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

    from ..store import DiskCacheStore  # noqa: PLC0415
    from ..store import PackStoreConfig  # noqa: PLC0415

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
