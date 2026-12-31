"""Profiled portable-bundle training, Wave A/B compilation, and two-pass deopt pre-settling."""
import collections
import concurrent.futures as cf
import contextlib
import os
import threading
import time
import types
import typing as ta

from .... import _rt
from ....config import VaultConfig
from ....engines import INLINE_COMPILE_WORKER
from ....engines import CompileJob
from ....mir.backend import InsMemoCache
from ....mir.backend import InsMemos
from ....targets import Target
from ....targets import caps_compatible
from ....targets import get_native_target
from ....utils import dataclasses as dc
from ...profiling.reading import RecordedProfile
from ...profiling.store import ProfileStore
from ...runtime.compiling import Inputs
from ...runtime.compiling import compile_code
from ...runtime.compiling import plan_sites
from ...runtime.tiers import FIRST as _FIRST_TIER
from ...runtime.tiers import OPTIMIZING as _DEFAULT_OPT_TIER
from ..artifact import CachedArtifact
from ..engine import CachingHirEngine
from ..loader import materialize_artifact
from ..reloc import compile_relocatable
from ..reloccommon import UncacheableError
from ..stubs_cache import build_relocatable_stubs
from ..stubs_cache import encode_stub_bundle
from ..stubs_cache import ensure_cached_entry_stubs
from .config import BundleConfig
from .config import DiscoveryResult
from .config import HotFuncEntry
from .config import _drain_futures
from .config import _Progress
from .showcase import _build_feature_showcase


##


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
    from .... import api  # noqa: PLC0415
    from .... import runtime as prt  # noqa: PLC0415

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
            from ....symbols import SymbolTable  # noqa: PLC0415
            from ...lowering import entries as _entries  # noqa: PLC0415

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
