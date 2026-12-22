"""
Multi-process fuzzing campaign supervisor.

Orchestrates N parallel isolated worker slots (each owning an untainted `ceval` worker plus persistent JIT engine
workers), schedules fresh source/bytecode generation and coverage-guided mutations, confirms failures in standalone
subprocesses, deduplicates and persists findings, optionally runs automatic shrinking, and emits live telemetry.
"""
import dataclasses as dc
import importlib
import json
import os
import os.path
import random
import signal
import tempfile
import threading
import time
import typing as ta

from .adaptive import AdaptiveMutatorEngine
from .corpus import Corpus
from .corpus import CoverageTracker
from .corpus import FindingStore
from .corpus import make_finding_from_result
from .models import CEVAL_MODE
from .models import EngineMode
from .models import FuzzCase
from .models import RunConfig
from .models import resolve_mode
from .sourcegen import DEFAULT_REGISTRY
from .sourcegen import ProfileRegistry
from .sourcegen import generate_source_case
from .workers import WorkerHandle
from .workers import run_standalone
from .workers import run_vault_roundtrip


##


@dc.dataclass(slots=True)
class CampaignStats:
    cases_executed: int = 0
    cases_ok: int = 0
    cases_failed: int = 0
    ceval_skipped: int = 0
    unique_findings: int = 0
    total_findings: int = 0
    started_monotonic: float = 0.0
    by_kind: dict[str, int] = dc.field(default_factory=dict)
    by_mode_failures: dict[str, int] = dc.field(default_factory=dict)

    def to_dict(
            self,
            coverage: CoverageTracker,
            corpus_size: int,
            adaptive: AdaptiveMutatorEngine | None = None,
    ) -> dict[str, ta.Any]:
        elapsed = max(0.001, time.monotonic() - self.started_monotonic) if self.started_monotonic else 0.0
        out: dict[str, ta.Any] = {
            'elapsed_s': round(elapsed, 2),
            'cases_executed': self.cases_executed,
            'cases_per_sec': round(self.cases_executed / elapsed, 3) if elapsed > 0 else 0.0,
            'cases_ok': self.cases_ok,
            'cases_failed': self.cases_failed,
            'ceval_skipped': self.ceval_skipped,
            'unique_findings': self.unique_findings,
            'total_findings': self.total_findings,
            'corpus_size': corpus_size,
            'by_kind': dict(self.by_kind),
            'by_mode_failures': dict(self.by_mode_failures),
            'coverage': coverage.summary_dict(),
        }
        if adaptive is not None:
            out['adaptive'] = adaptive.summary_dict()
        return out


def _try_import(mod_name: str) -> ta.Any:
    try:
        return importlib.import_module(mod_name)
    except ImportError:
        return None


def _fmt_duration(seconds: float) -> str:
    s = int(max(0.0, seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f'{h:02d}:{m:02d}:{sec:02d}'


class FuzzCoordinator:
    """Runs bounded or indefinite multi-engine differential fuzzing campaigns."""

    def __init__(
            self,
            config: RunConfig,
            *,
            registry: ProfileRegistry = DEFAULT_REGISTRY,
            quiet: bool = False,
    ) -> None:
        super().__init__()

        self._cfg = config
        self._registry = registry
        self._quiet = quiet

        os.makedirs(config.out_dir, exist_ok=True)
        self._store = FindingStore(config.out_dir)
        self._corpus = Corpus(corpus_dir=os.path.join(config.out_dir, 'corpus'))
        self._coverage = CoverageTracker()
        self._stats = CampaignStats()

        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._rng = random.Random(config.seed)
        self._next_seq = 0
        self._last_status_ts = 0.0

        self._modes = self._build_modes()
        self._bc_mod = _try_import('paal.tests.fuzz.bytecodegen')
        self._mut_mod = _try_import('paal.tests.fuzz.mutators')
        self._shrink_mod = _try_import('paal.tests.fuzz.shrinker')
        self._adaptive: AdaptiveMutatorEngine | None = None
        if config.adaptive and self._mut_mod is not None:
            arms = getattr(self._mut_mod, 'ALL_MUTATION_ARMS', ())
            if arms:
                self._adaptive = AdaptiveMutatorEngine(arms)

    @property
    def store(self) -> FindingStore:
        return self._store

    @property
    def adaptive(self) -> AdaptiveMutatorEngine | None:
        return self._adaptive

    @property
    def coverage(self) -> CoverageTracker:
        return self._coverage

    @property
    def stats(self) -> CampaignStats:
        return self._stats

    def _build_modes(self) -> tuple[EngineMode, ...]:
        modes: list[EngineMode] = []
        seen: set[str] = set()
        for name in self._cfg.modes:
            if name == 'ceval' or name in seen:
                continue
            seen.add(name)
            modes.append(resolve_mode(
                name,
                forcing=self._cfg.forcing,
                cross_arch=self._cfg.cross_arch,
                threads=self._cfg.threads,
                depth_sweep=self._cfg.depth_sweep,
                pass_oracle=self._cfg.pass_oracle,
            ))
        if self._cfg.vault and 'hir-vault' not in seen:
            seen.add('hir-vault')
            modes.append(resolve_mode('hir-vault'))
        if self._cfg.malformed and 'malformed' not in seen:
            seen.add('malformed')
            modes.append(resolve_mode('malformed'))
        return tuple(modes)

    def _should_stop(self) -> bool:
        if self._stop.is_set():
            return True
        if self._cfg.max_seconds is not None:
            if (time.monotonic() - self._stats.started_monotonic) >= self._cfg.max_seconds:
                return True
        return False

    def _next_case(self) -> FuzzCase | None:
        with self._lock:
            if self._should_stop():
                return None
            if self._cfg.max_cases is not None and self._next_seq >= self._cfg.max_cases:
                return None
            seq = self._next_seq
            self._next_seq += 1
            case_seed = self._cfg.seed * 1_000_003 + seq * 7_919 + self._rng.randrange(1 << 20)
            roll_mut = self._rng.random()
            roll_bc = self._rng.random()
            roll_mal = self._rng.random()
            parent = (
                self._corpus.pick(self._rng, coverage=self._coverage)
                if (len(self._corpus) > 0 and roll_mut < self._cfg.mutation_rate and self._mut_mod is not None)
                else None
            )
            chosen_arm: str | None = None
            if parent is not None and self._adaptive is not None:
                allowed = (
                    getattr(self._mut_mod, 'BYTECODE_ONLY_ARMS', None)
                    if parent.kind == 'bytecode' else
                    getattr(self._mut_mod, 'SOURCE_MUTATION_ARMS', None)
                )
                chosen_arm = self._adaptive.select(self._rng, allowed=allowed)

        # Malformed decode-only lane (when enabled, ~10% of cases or 100% if only malformed mode requested).
        only_malformed = len(self._modes) == 1 and self._modes[0].malformed_only
        if self._bc_mod is not None and (only_malformed or (self._cfg.malformed and roll_mal < 0.10)):
            return self._bc_mod.generate_malformed_case(case_seed)

        # Mutate an interesting corpus seed when available (driven by adaptive learner if enabled).
        if parent is not None and self._mut_mod is not None:
            mutated = self._mut_mod.mutate_case(
                parent,
                case_seed,
                strategy=chosen_arm,
                ast_transform_rate=self._cfg.ast_transform_rate,
            )
            if mutated is not None:
                return mutated
            if chosen_arm is not None and self._adaptive is not None:
                with self._lock:
                    self._adaptive.record_outcome(chosen_arm, applicable=False)
                # Fall back once to a random mutator so the mutation slot is still productive.
                fallback = self._mut_mod.mutate_case(
                    parent,
                    case_seed + 17,
                    ast_transform_rate=self._cfg.ast_transform_rate,
                )
                if fallback is not None:
                    return fallback

        # Bizarre bytecode / bytecode-mutated source lane (when Slice 2 is present).
        explicit_bc = bool(self._cfg.profiles) and all(p.startswith('bc_') for p in self._cfg.profiles)
        explicit_src = bool(self._cfg.profiles) and not any(p.startswith('bc_') for p in self._cfg.profiles)
        if self._bc_mod is not None and (explicit_bc or (not explicit_src and roll_bc < self._cfg.bytecode_rate)):
            bc_profiles = [p for p in self._cfg.profiles if p.startswith('bc_')]
            if not explicit_bc and self._mut_mod is not None and (case_seed % 3 == 0):
                # Hybrid lane: generate a high-level source case and apply validity-preserving bytecode mutations!
                src_profiles = [p for p in self._cfg.profiles if not p.startswith('bc_')]
                base = generate_source_case(
                    case_seed,
                    registry=self._registry,
                    allowed_profiles=src_profiles,
                )
                mut_bc = self._mut_mod.mutate_source_bytecode(base, case_seed)
                if mut_bc is not None:
                    return mut_bc
            return self._bc_mod.generate_bytecode_case(case_seed, allowed_profiles=bc_profiles)

        src_profiles = [p for p in self._cfg.profiles if not p.startswith('bc_')]
        return generate_source_case(case_seed, registry=self._registry, allowed_profiles=src_profiles)

    def _emit_status(self, *, force: bool = False) -> None:
        now = time.monotonic()
        with self._lock:
            if not force and (now - self._last_status_ts) < self._cfg.status_interval_s:
                return
            self._last_status_ts = now
            snap = self._stats.to_dict(self._coverage, len(self._corpus), self._adaptive)

        try:
            tmp_path = os.path.join(self._cfg.out_dir, 'stats.json.tmp')
            final_path = os.path.join(self._cfg.out_dir, 'stats.json')
            with open(tmp_path, 'w') as f:
                json.dump(snap, f, indent=2)
            os.replace(tmp_path, final_path)
        except OSError:
            pass

        if self._quiet:
            return
        cov = snap['coverage']
        print(
            f'[{_fmt_duration(snap["elapsed_s"])}] '
            f'cases={snap["cases_executed"]} ({snap["cases_per_sec"]:.2f}/s) '
            f'ok={snap["cases_ok"]} fail={snap["cases_failed"]} '
            f'findings={snap["unique_findings"]}u/{snap["total_findings"]}t | '
            f'cov: hir_ops={cov["hir_ops"]} pairs={cov["hir_op_pairs"]} '
            f'rote={cov["rote_forms"]} bc={cov["bytecodes"]} '
            f'fl={cov["frameless_cases"]} ub={cov["unboxed_cases"]} '
            f'deopts={cov["total_deopts"]} instab={cov["max_instability"]:.1f} | '
            f'corpus={snap["corpus_size"]}',
            flush=True,
        )

    def _handle_failure(
            self,
            case: FuzzCase,
            mode: EngineMode,
            result: ta.Any,
            *,
            ceval_phases: ta.Any,
            stderr: str,
            batch_history: ta.Sequence[FuzzCase],
    ) -> None:
        # Confirm standalone reproducibility in a clean single-use process.
        confirmed = False
        conf_stderr = stderr
        if case.kind == 'malformed':
            c_res, c_err = run_standalone(case, mode, timeout_s=self._cfg.case_timeout_s)
            confirmed = not c_res.ok
            if c_err:
                conf_stderr = c_err
        elif mode.vault and ceval_phases is not None:
            c_res, c_err = run_vault_roundtrip(
                case,
                mode,
                expected=ceval_phases,
                timeout_s=self._cfg.case_timeout_s,
                refcount_calls=self._cfg.refcount_calls,
            )
            confirmed = not c_res.ok
            if c_err:
                conf_stderr = c_err
        else:
            c_res, c_err = run_standalone(
                case,
                mode,
                expected=ceval_phases,
                timeout_s=self._cfg.case_timeout_s,
                refcount_calls=self._cfg.refcount_calls,
                forcing_max_sites=self._cfg.forcing_max_sites,
            )
            confirmed = not c_res.ok
            if c_err:
                conf_stderr = c_err

        finding = make_finding_from_result(
            case,
            result,
            ceval_phases=ceval_phases,
            stderr=conf_stderr,
            confirmed_standalone=confirmed,
        )
        with self._lock:
            is_new, fdir = self._store.record(finding, batch_history=batch_history, mode=mode)
            self._stats.unique_findings = self._store.unique_count
            self._stats.total_findings = self._store.total_count
            self._stats.by_mode_failures[mode.name] = self._stats.by_mode_failures.get(mode.name, 0) + 1

        if is_new and not self._quiet:
            tag = 'STANDALONE' if confirmed else 'BATCH-DEP'
            print(
                f'*** NEW FINDING [{finding.fingerprint}] ({mode.name}, {finding.failure_kind}, {tag}): '
                f'{finding.summary}\n    saved: {fdir}',
                flush=True,
            )

        if is_new and confirmed and self._cfg.auto_shrink and self._shrink_mod is not None:
            try:
                minimized = self._shrink_mod.shrink_case(
                    case,
                    mode,
                    target_failure_kind=finding.failure_kind,
                    timeout_s=self._cfg.shrink_timeout_s,
                    case_timeout_s=self._cfg.case_timeout_s,
                    refcount_calls=self._cfg.refcount_calls,
                )
                if minimized is not None and minimized != case:
                    with self._lock:
                        mpath = self._store.save_minimized(
                            finding.fingerprint,
                            minimized,
                            mode.name,
                            summary=finding.summary,
                            mode=mode,
                        )
                    if not self._quiet:
                        print(f'    shrunk reproducer: {mpath}', flush=True)
            except Exception:  # noqa: BLE001, S110
                pass

    def _slot_loop(self, slot_idx: int, tmp_root: str) -> None:
        slot_dir = os.path.join(tmp_root, f'slot_{slot_idx}')
        os.makedirs(slot_dir, exist_ok=True)
        ceval_w = WorkerHandle(
            CEVAL_MODE,
            work_dir=slot_dir,
            worker_id=f's{slot_idx}_ceval',
            recycle_cases=self._cfg.worker_recycle_cases * 4,
            max_rss_mb=self._cfg.worker_max_rss_mb,
        )
        mode_workers: dict[str, WorkerHandle] = {}
        for mode in self._modes:
            if mode.vault:
                continue  # vault always runs 2-process roundtrip
            mode_workers[mode.name] = WorkerHandle(
                mode,
                work_dir=slot_dir,
                worker_id=f's{slot_idx}_{mode.name}',
                recycle_cases=self._cfg.worker_recycle_cases,
                max_rss_mb=self._cfg.worker_max_rss_mb,
            )

        slot_rng = random.Random(self._cfg.seed + slot_idx * 9973)
        try:
            while not self._should_stop():
                case = self._next_case()
                if case is None:
                    break

                # Malformed decode-only case.
                if case.kind == 'malformed':
                    mw = mode_workers.get('malformed')
                    if mw is None:
                        continue
                    mres, merr = mw.run_case(case, timeout_s=self._cfg.case_timeout_s)
                    with self._lock:
                        self._stats.cases_executed += 1
                        self._stats.by_kind[case.kind] = self._stats.by_kind.get(case.kind, 0) + 1
                        if mres.ok:
                            self._stats.cases_ok += 1
                        else:
                            self._stats.cases_failed += 1
                    if not mres.ok:
                        self._handle_failure(
                            case,
                            mw.mode,
                            mres,
                            ceval_phases=None,
                            stderr=merr,
                            batch_history=mw.recent_cases,
                        )
                    self._emit_status()
                    continue

                # Step 1: Untainted ceval reference execution.
                ref_res, _ref_err = ceval_w.run_case(
                    case,
                    timeout_s=self._cfg.case_timeout_s,
                    refcount_calls=self._cfg.refcount_calls,
                    depth_sweep=self._cfg.depth_sweep,
                )
                if not ref_res.ok or ref_res.phases is None:
                    with self._lock:
                        self._stats.ceval_skipped += 1
                    continue

                expected = ref_res.phases
                any_failed = False
                novelty = 0
                best_instab = 0.0
                total_elapsed_ms = 0.0
                all_feats: list[str] = []

                # Step 2: Execute on every configured JIT engine mode.
                for mode in self._modes:
                    if mode.malformed_only:
                        continue
                    if self._should_stop():
                        break

                    # Sample forcing on HIR according to forcing_rate unless explicitly forced on all cases.
                    use_forcing = mode.forcing or (
                        mode.engine == 'hir' and
                        not mode.hookless and
                        not mode.vault and
                        self._cfg.forcing_rate > 0 and
                        slot_rng.random() < self._cfg.forcing_rate
                    )

                    if mode.vault:
                        res, stderr = run_vault_roundtrip(
                            case,
                            mode,
                            expected=expected,
                            timeout_s=self._cfg.case_timeout_s,
                            refcount_calls=self._cfg.refcount_calls,
                        )
                        history: tuple[FuzzCase, ...] = (case,)
                    else:
                        w = mode_workers[mode.name]
                        res, stderr = w.run_case(
                            case,
                            expected=expected,
                            timeout_s=self._cfg.case_timeout_s,
                            refcount_calls=self._cfg.refcount_calls,
                            run_forcing=use_forcing,
                            forcing_max_sites=self._cfg.forcing_max_sites,
                        )
                        history = w.recent_cases
                        if not res.ok and res.failure_kind == 'forcing_mismatch' and not mode.forcing:
                            mode = dc.replace(mode, forcing=True)

                    total_elapsed_ms += res.elapsed_ms
                    instab = res.coverage.introspection.instability_score
                    if instab > best_instab:
                        best_instab = instab

                    with self._lock:
                        novelty += self._coverage.observe(res.coverage)
                        all_feats.extend(self._coverage.extract_features(res.coverage))

                    if not res.ok:
                        any_failed = True
                        self._handle_failure(
                            case,
                            mode,
                            res,
                            ceval_phases=expected,
                            stderr=stderr,
                            batch_history=history,
                        )

                with self._lock:
                    self._stats.cases_executed += 1
                    self._stats.by_kind[case.kind] = self._stats.by_kind.get(case.kind, 0) + 1
                    if any_failed:
                        self._stats.cases_failed += 1
                    else:
                        self._stats.cases_ok += 1
                    if case.mutation_arm and self._adaptive is not None:
                        self._adaptive.record_outcome(
                            case.mutation_arm,
                            novelty=novelty,
                            instability_score=best_instab,
                            found_bug=any_failed,
                        )
                    if case.parent_id is not None:
                        self._corpus.record_child_outcome(
                            case.parent_id,
                            novelty=novelty,
                            instability_score=best_instab,
                            found_bug=any_failed,
                        )
                    if not any_failed and (novelty > 0 or best_instab >= 4.0):
                        self._corpus.add(
                            case,
                            novelty_score=novelty,
                            elapsed_ms=total_elapsed_ms,
                            instability_score=best_instab,
                            features=tuple(dict.fromkeys(all_feats)),
                            coverage=self._coverage,
                        )

                self._emit_status()
        finally:
            ceval_w.close()
            for w in mode_workers.values():
                w.close()

    def run(self) -> CampaignStats:
        self._stats.started_monotonic = time.monotonic()
        self._last_status_ts = self._stats.started_monotonic

        # Handle SIGINT cleanly when running in main thread so overnight Ctrl-C flushes stats & closes workers.
        prev_sigint: ta.Any = None
        installed_sig = False
        if threading.current_thread() is threading.main_thread():
            prev_sigint = signal.getsignal(signal.SIGINT)

            def _on_sigint(_signum: int, _frame: ta.Any) -> None:
                self._stop.set()

            signal.signal(signal.SIGINT, _on_sigint)
            installed_sig = True

        n_slots = max(1, self._cfg.jobs)
        if not self._quiet:
            mode_names = ', '.join(m.name for m in self._modes)
            lim = []
            if self._cfg.max_cases is not None:
                lim.append(f'max_cases={self._cfg.max_cases}')
            if self._cfg.max_seconds is not None:
                lim.append(f'max_seconds={self._cfg.max_seconds:.0f}s')
            lim_str = ', '.join(lim) if lim else 'indefinite (Ctrl-C to stop)'
            print(
                f'paal fuzz: out={self._cfg.out_dir} modes=[{mode_names}] slots={n_slots} '
                f'seed={self._cfg.seed} ({lim_str})',
                flush=True,
            )

        try:
            with tempfile.TemporaryDirectory(prefix='paal-fuzz-work-') as tmp_root:
                threads = [
                    threading.Thread(
                        target=self._slot_loop,
                        args=(i, tmp_root),
                        name=f'fuzz-slot-{i}',
                        daemon=True,
                    )
                    for i in range(n_slots)
                ]
                for t in threads:
                    t.start()
                while any(t.is_alive() for t in threads):
                    for t in threads:
                        t.join(timeout=0.5)
                    if self._should_stop():
                        self._stop.set()
        finally:
            if installed_sig:
                signal.signal(signal.SIGINT, prev_sigint)
            self._emit_status(force=True)

        return self._stats
