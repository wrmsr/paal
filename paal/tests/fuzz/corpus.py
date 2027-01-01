"""
Coverage-guided corpus, finding deduplicator, and on-disk artifact / reproducer store.

Tracks JIT-domain coverage (HIR ops, op pairs, tiers, frameless/unboxed entries, deopts, rote specialized forms,
bytecode opcodes), selects interesting seeds for mutation, deduplicates findings by normalized failure fingerprint,
and writes self-contained runnable `repro.py` scripts alongside JSON metadata.
"""
import dataclasses as dc
import datetime
import hashlib
import json
import os
import os.path
import random
import re
import typing as ta

from .models import CoverageSample
from .models import EngineMode
from .models import EngineResult
from .models import Finding
from .models import FuzzCase


##


_LINE_NUM_RE = re.compile(r'line \d+')
_ADDR_RE = re.compile(r'0x[0-9a-fA-F]{6,}')
_CASE_ID_RE = re.compile(r'fuzz:[A-Za-z0-9_.-]+')
_MOD_NAME_RE = re.compile(r'paal_fuzz_mod_[A-Za-z0-9_]+')


def normalize_fingerprint_text(text: str) -> str:
    s = _ADDR_RE.sub('0xADDR', text)
    s = _LINE_NUM_RE.sub('line N', s)
    s = _CASE_ID_RE.sub('fuzz:CASE', s)
    s = _MOD_NAME_RE.sub('paal_fuzz_mod_CASE', s)
    return s


def compute_fingerprint(
        mode: str,
        failure_kind: str,
        detail: str,
        stderr: str = '',
        coverage: CoverageSample | None = None,
) -> str:
    """Derive a stable deduplication key so overnight runs group duplicate crashes/mismatches cleanly."""

    parts = [mode, failure_kind]
    if failure_kind == 'engine_error':
        # Group by exception type + last 3 compiler traceback lines.
        lines = [ln.strip() for ln in detail.splitlines() if ln.strip()]
        sig_lines = [ln for ln in lines if ln.startswith(('File ', 'HirError(', 'VaultError(', 'VerifyError', 'Qbe'))]
        tail = lines[-1] if lines else ''
        parts.append(normalize_fingerprint_text('\n'.join([*sig_lines[-3:], tail])))
    elif failure_kind in ('crash', 'sanitizer'):
        # Group by exit signal / sanitizer error headline + top native/python frames.
        head = detail.splitlines()[0] if detail else ''
        san_tokens = ('ERROR:', 'WARNING:', 'SUMMARY:', 'Fatal Python error:', 'File "', 'Current thread')
        san_lines = [
            ln.strip() for ln in stderr.splitlines()
            if any(tok in ln for tok in san_tokens)
        ][:4]
        parts.append(normalize_fingerprint_text(head + '\n' + '\n'.join(san_lines)))
    elif failure_kind in ('mismatch', 'forcing_mismatch'):
        # Group by phase + failure shape + sorted top HIR ops if known.
        first = detail.splitlines()[0] if detail else ''
        phase_head = first.split(':')[0] if ':' in first else first[:80]
        parts.append(normalize_fingerprint_text(phase_head))
        if coverage is not None and coverage.hir_ops:
            parts.append(','.join(coverage.hir_ops[:12]))
    else:
        first = detail.splitlines()[0] if detail else ''
        parts.append(normalize_fingerprint_text(first[:160]))

    raw = '|'.join(parts).encode('utf-8', errors='replace')
    digest = hashlib.sha256(raw).hexdigest()[:12]
    safe_kind = re.sub(r'[^a-z0-9_]+', '_', failure_kind.lower()).strip('_') or 'err'
    safe_mode = re.sub(r'[^a-z0-9_]+', '_', mode.lower()).strip('_') or 'eng'
    return f'{safe_mode}_{safe_kind}_{digest}'


@dc.dataclass(slots=True)
class CorpusEntry:
    case: FuzzCase
    weight: float = 1.0
    hits_found: int = 0
    mutations_spawned: int = 0
    elapsed_ms: float = 100.0
    size_bytes: int = 1024
    instability_score: float = 0.0
    child_novelty: int = 0
    features: tuple[str, ...] = ()


class CoverageTracker:
    """Maintains global JIT-domain coverage sets, feature frequencies, and instability metrics."""

    def __init__(self) -> None:
        super().__init__()

        self.hir_ops: set[str] = set()
        self.hir_op_pairs: set[str] = set()
        self.hir_tiers: set[str] = set()
        self.pass_chains: set[str] = set()
        self.rote_forms: set[str] = set()
        self.bytecodes: set[str] = set()
        self.refused_reasons: set[str] = set()
        self.feature_freq: dict[str, int] = {}
        self.frameless_cases: int = 0
        self.unboxed_cases: int = 0
        self.total_compiled: int = 0
        self.total_deopts: int = 0
        self.vault_hits: int = 0
        self.vault_saves: int = 0
        self.max_instability: float = 0.0
        self.total_retired: int = 0
        self.total_despecialized: int = 0
        self.observed_cases: int = 0
        self.arena_reclaimed: int = 0

    def extract_features(self, sample: CoverageSample) -> tuple[str, ...]:
        feats: list[str] = []
        feats.extend(f'op:{op}' for op in sample.hir_ops)
        feats.extend(f'pair:{p}' for p in sample.hir_op_pairs[:64])
        feats.extend(f'opt:{p}' for p in sample.pass_chains[:64])
        feats.extend(f'rote:{f}' for f in sample.rote_forms)
        feats.extend(f'bc:{bc}' for bc in sample.bytecodes)
        feats.extend(f'ref:{r}' for r in sample.refused_reasons)
        return tuple(feats)

    def rarity_bonus(self, features: ta.Sequence[str]) -> float:
        """Higher score for seeds touching globally rare coverage features."""

        if not features:
            return 0.0
        best = 0.0
        rare_hits = 0
        for feat in features:
            freq = self.feature_freq.get(feat, 1)
            inv = 1.0 / (1.0 + 0.35 * freq)
            if inv > best:
                best = inv
            if freq <= 3:
                rare_hits += 1
        return min(6.0, best * 3.0 + min(3.0, rare_hits * 0.25))

    def observe(self, sample: CoverageSample) -> int:
        """Record `sample` and return the count of newly discovered coverage features."""

        new_features = 0
        for op in sample.hir_ops:
            fk = f'op:{op}'
            self.feature_freq[fk] = self.feature_freq.get(fk, 0) + 1
            if op not in self.hir_ops:
                self.hir_ops.add(op)
                new_features += 3
        for pair in sample.hir_op_pairs:
            fk = f'pair:{pair}'
            self.feature_freq[fk] = self.feature_freq.get(fk, 0) + 1
            if pair not in self.hir_op_pairs:
                self.hir_op_pairs.add(pair)
                new_features += 1
        for tier in sample.hir_tiers:
            if tier not in self.hir_tiers:
                self.hir_tiers.add(tier)
                new_features += 2
        for pc in sample.pass_chains:
            fk = f'opt:{pc}'
            self.feature_freq[fk] = self.feature_freq.get(fk, 0) + 1
            if pc not in self.pass_chains:
                self.pass_chains.add(pc)
                new_features += 3 if pc.startswith('pchain:') else 2
        for form in sample.rote_forms:
            fk = f'rote:{form}'
            self.feature_freq[fk] = self.feature_freq.get(fk, 0) + 1
            if form not in self.rote_forms:
                self.rote_forms.add(form)
                new_features += 3
        for bc in sample.bytecodes:
            fk = f'bc:{bc}'
            self.feature_freq[fk] = self.feature_freq.get(fk, 0) + 1
            if bc not in self.bytecodes:
                self.bytecodes.add(bc)
                new_features += 2
        for reason in sample.refused_reasons:
            fk = f'ref:{reason}'
            self.feature_freq[fk] = self.feature_freq.get(fk, 0) + 1
            if reason not in self.refused_reasons:
                self.refused_reasons.add(reason)
                new_features += 1

        if sample.frameless_count > 0:
            if self.frameless_cases == 0:
                new_features += 2
            self.frameless_cases += 1
        if sample.unboxed_count > 0:
            if self.unboxed_cases == 0:
                new_features += 2
            self.unboxed_cases += 1

        intro = sample.introspection
        if intro.instability_score > self.max_instability:
            if intro.instability_score >= self.max_instability + 1.0:
                new_features += 2
            self.max_instability = intro.instability_score
        if intro.observed_count > 0:
            if self.observed_cases == 0:
                new_features += 2
            self.observed_cases += 1
        self.total_retired += intro.retired_compiles
        self.total_despecialized += intro.despecialized_sites
        self.arena_reclaimed += intro.arena_reclaimed_delta

        self.total_compiled += sample.compiled_count
        self.total_deopts += sample.deopt_total
        self.vault_hits += sample.vault_hits
        self.vault_saves += sample.vault_saves
        return new_features

    def summary_dict(self) -> dict[str, ta.Any]:
        return {
            'hir_ops': len(self.hir_ops),
            'hir_op_pairs': len(self.hir_op_pairs),
            'hir_tiers': sorted(self.hir_tiers),
            'pass_chains': len(self.pass_chains),
            'rote_forms': len(self.rote_forms),
            'bytecodes': len(self.bytecodes),
            'refused_reasons': sorted(self.refused_reasons),
            'frameless_cases': self.frameless_cases,
            'unboxed_cases': self.unboxed_cases,
            'total_compiled': self.total_compiled,
            'total_deopts': self.total_deopts,
            'vault_hits': self.vault_hits,
            'vault_saves': self.vault_saves,
            'max_instability': round(self.max_instability, 2),
            'total_retired': self.total_retired,
            'total_despecialized': self.total_despecialized,
            'observed_cases': self.observed_cases,
            'arena_reclaimed': self.arena_reclaimed,
        }


def _case_size_bytes(case: FuzzCase) -> int:
    if case.source:
        return len(case.source)
    if case.bytecode_spec is not None:
        return len(json.dumps(case.bytecode_spec))
    return 256


class Corpus:
    """Bounded intelligent-scheduled seed corpus with multi-factor priority and optional on-disk persistence."""

    def __init__(self, *, max_entries: int = 512, corpus_dir: str | None = None) -> None:
        super().__init__()

        self._max_entries = max_entries
        self._corpus_dir = corpus_dir
        self._entries: list[CorpusEntry] = []
        self._by_id: dict[str, CorpusEntry] = {}
        self._seen_ids: set[str] = set()
        if corpus_dir is not None:
            os.makedirs(corpus_dir, exist_ok=True)
            self._load_existing(corpus_dir)

    def _load_existing(self, corpus_dir: str) -> None:
        for fname in sorted(os.listdir(corpus_dir)):
            if not fname.endswith('.json'):
                continue
            path = os.path.join(corpus_dir, fname)
            try:
                with open(path) as f:
                    data = json.load(f)
                case = FuzzCase.from_dict(data)
                if case.case_id not in self._seen_ids:
                    self._seen_ids.add(case.case_id)
                    entry = CorpusEntry(case=case, weight=1.0, size_bytes=_case_size_bytes(case))
                    self._entries.append(entry)
                    self._by_id[case.case_id] = entry
            except Exception:  # noqa: BLE001, S112
                continue
        if len(self._entries) > self._max_entries:
            self._entries = self._entries[-self._max_entries:]
            self._by_id = {e.case.case_id: e for e in self._entries}

    def __len__(self) -> int:
        return len(self._entries)

    def _entry_priority(
            self,
            entry: CorpusEntry,
            *,
            coverage: CoverageTracker | None = None,
    ) -> float:
        """Multi-factor seed priority: speed, compactness, rarity, JIT instability, fertility, and decay."""

        speed_f = 1.0 / (1.0 + max(0.0, entry.elapsed_ms) / 350.0)
        compact_f = 1.0 / (1.0 + max(0, entry.size_bytes) / 5120.0)
        instab_f = 1.0 + min(4.0, entry.instability_score * 0.35)
        fertile_f = 1.0 + min(3.0, entry.child_novelty * 0.25)
        rarity_f = 1.0 + (coverage.rarity_bonus(entry.features) * 0.35 if coverage is not None else 0.0)
        decay_f = 1.0 / (1.0 + 0.30 * entry.mutations_spawned)
        return max(0.05, entry.weight * speed_f * compact_f * instab_f * fertile_f * rarity_f * decay_f)

    def add(
            self,
            case: FuzzCase,
            *,
            novelty_score: int,
            elapsed_ms: float = 100.0,
            instability_score: float = 0.0,
            features: tuple[str, ...] = (),
            coverage: CoverageTracker | None = None,
    ) -> bool:
        if (novelty_score <= 0 and instability_score < 4.0) or case.case_id in self._seen_ids:
            return False
        self._seen_ids.add(case.case_id)
        base_w = min(10.0, 1.0 + 0.5 * max(0, novelty_score) + 0.25 * instability_score)
        entry = CorpusEntry(
            case=case,
            weight=base_w,
            hits_found=max(0, novelty_score),
            elapsed_ms=max(1.0, elapsed_ms),
            size_bytes=_case_size_bytes(case),
            instability_score=instability_score,
            features=features,
        )
        if len(self._entries) >= self._max_entries:
            worst_idx = min(
                range(len(self._entries)),
                key=lambda i: self._entry_priority(self._entries[i], coverage=coverage),
            )
            evicted = self._entries[worst_idx]
            self._seen_ids.discard(evicted.case.case_id)
            self._by_id.pop(evicted.case.case_id, None)
            self._entries[worst_idx] = entry
        else:
            self._entries.append(entry)
        self._by_id[case.case_id] = entry
        if self._corpus_dir is not None:
            path = os.path.join(self._corpus_dir, f'{case.case_id}.json')
            try:
                with open(path, 'w') as f:
                    json.dump(case.to_dict(), f)
            except OSError:
                pass
        return True

    def record_child_outcome(
            self,
            parent_id: str | None,
            *,
            novelty: int = 0,
            instability_score: float = 0.0,
            found_bug: bool = False,
    ) -> None:
        """Credit a parent seed when its mutated child discovers new coverage, high instability, or a finding."""

        if parent_id is None:
            return
        entry = self._by_id.get(parent_id)
        if entry is None:
            return
        if novelty > 0:
            entry.child_novelty += novelty
        if found_bug:
            entry.child_novelty += 8
        if instability_score > entry.instability_score:
            entry.instability_score = (entry.instability_score * 0.5) + (instability_score * 0.5)

    def pick(
            self,
            rng: random.Random,
            *,
            kinds: ta.AbstractSet[str] | None = None,
            coverage: CoverageTracker | None = None,
    ) -> FuzzCase | None:
        pool = [e for e in self._entries if kinds is None or e.case.kind in kinds]
        if not pool:
            return None
        weights = [self._entry_priority(e, coverage=coverage) for e in pool]
        chosen = rng.choices(pool, weights=weights, k=1)[0]
        chosen.mutations_spawned += 1
        return chosen.case


def render_repro_script(
        case: FuzzCase,
        mode_name: str,
        *,
        summary: str = '',
        run_forcing: bool = False,
        mode: EngineMode | None = None,
) -> str:
    """Render a self-contained, directly runnable Python reproducer script for a finding."""

    case_json = json.dumps(case.to_dict(), indent=2)
    header = (
        f'"""\n'
        f'Auto-generated paal fuzz reproducer.\n'
        f'Case: {case.case_id} (seed={case.seed}, kind={case.kind}, profile={case.profile})\n'
        f'Mode: {mode_name}\n'
    )
    if summary:
        header += f'Summary: {summary}\n'
    header += (
        f'Run with: ./python <this_file>\n'
        f'"""\n'
    )
    forcing_kw = ', run_forcing=True' if (run_forcing or (mode is not None and mode.forcing)) else ''
    if mode is not None:
        mode_json = json.dumps(mode.to_dict(), indent=2)
        mode_import = 'from paal.tests.fuzz.models import EngineMode'
        mode_const = f'MODE_DATA = json.loads({mode_json!r})'
        mode_init = 'mode = EngineMode.from_dict(MODE_DATA)'
    else:
        mode_import = 'from paal.tests.fuzz.models import resolve_mode'
        mode_const = f'MODE_NAME = {mode_name!r}'
        mode_init = 'mode = resolve_mode(MODE_NAME)'
    body = f"""import json
import sys

from paal.tests.fuzz.models import CEVAL_MODE
{mode_import}
from paal.tests.fuzz.models import FuzzCase
from paal.tests.fuzz.oracle import execute_case
from paal.tests.fuzz.taps import EngineTap
from paal.tests.fuzz.taps import check_malformed_code

CASE_DATA = json.loads({case_json!r})
{mode_const}


def main() -> int:
    case = FuzzCase.from_dict(CASE_DATA)
    {mode_init}
    if case.kind == 'malformed':
        from paal.tests.fuzz.bytecodegen import build_malformed_code

        assert case.bytecode_spec is not None
        code = build_malformed_code(case.bytecode_spec)
        err = check_malformed_code(code)
        if err is not None:
            print('REPRODUCED:', err)
            return 1
        print('DID NOT REPRODUCE (clean fail-closed refusal)')
        return 0

    ceval_tap = EngineTap(CEVAL_MODE)
    ref = execute_case(case, ceval_tap, depth_sweep=mode.depth_sweep)
    if not ref.ok or ref.phases is None:
        print('CEVAL ERROR:', ref.failure_kind, ref.failure_detail)
        return 2

    if mode.vault:
        from paal.tests.fuzz.workers import run_vault_roundtrip

        got, _err = run_vault_roundtrip(case, mode, expected=ref.phases)
    else:
        tap = EngineTap(mode)
        tap.install()
        try:
            got = execute_case(case, tap, expected=ref.phases{forcing_kw})
        finally:
            tap.shutdown()

    if not got.ok:
        print(f'REPRODUCED [{{got.failure_kind}}]:')
        print(got.failure_detail)
        return 1
    print('DID NOT REPRODUCE (matched ceval)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
"""
    return header + body


class FindingStore:
    """Deduplicated on-disk store for fuzz findings (`<out_dir>/findings/<fingerprint>/`)."""

    def __init__(self, out_dir: str) -> None:
        super().__init__()

        self._out_dir = out_dir
        self._findings_dir = os.path.join(out_dir, 'findings')
        os.makedirs(self._findings_dir, exist_ok=True)
        self._counts: dict[str, int] = {}
        self._load_existing()

    @property
    def findings_dir(self) -> str:
        return self._findings_dir

    def _load_existing(self) -> None:
        for name in os.listdir(self._findings_dir):
            meta_path = os.path.join(self._findings_dir, name, 'meta.json')
            if os.path.isfile(meta_path):
                try:
                    with open(meta_path) as f:
                        meta = json.load(f)
                    self._counts[name] = int(meta.get('occurrences', 1))
                except Exception:  # noqa: BLE001
                    self._counts[name] = 1

    @property
    def unique_count(self) -> int:
        return len(self._counts)

    @property
    def total_count(self) -> int:
        return sum(self._counts.values())

    def has_fingerprint(self, fp: str) -> bool:
        return fp in self._counts

    def record(
            self,
            finding: Finding,
            *,
            batch_history: ta.Sequence[FuzzCase] = (),
            mode: EngineMode | None = None,
    ) -> tuple[bool, str]:
        """
        Persist `finding` if its fingerprint is new (otherwise increment its occurrence count).
        Returns `(is_new, finding_dir)`.
        """

        fp = finding.fingerprint
        fdir = os.path.join(self._findings_dir, fp)
        now = datetime.datetime.now(datetime.UTC).isoformat()

        if fp in self._counts:
            self._counts[fp] += 1
            meta_path = os.path.join(fdir, 'meta.json')
            try:
                with open(meta_path) as f:
                    meta = json.load(f)
                meta['occurrences'] = self._counts[fp]
                meta['last_seen_utc'] = now
                with open(meta_path, 'w') as f:
                    json.dump(meta, f, indent=2)
            except OSError:
                pass
            return False, fdir

        self._counts[fp] = 1
        os.makedirs(fdir, exist_ok=True)
        meta = {
            'fingerprint': fp,
            'case_id': finding.case.case_id,
            'seed': finding.case.seed,
            'kind': finding.case.kind,
            'profile': finding.case.profile,
            'mode': finding.mode,
            'failure_kind': finding.failure_kind,
            'summary': finding.summary,
            'confirmed_standalone': finding.confirmed_standalone,
            'occurrences': 1,
            'first_seen_utc': finding.created_utc or now,
            'last_seen_utc': now,
        }
        with open(os.path.join(fdir, 'meta.json'), 'w') as f:
            json.dump(meta, f, indent=2)
        with open(os.path.join(fdir, 'case.json'), 'w') as f:
            json.dump(finding.case.to_dict(), f, indent=2)
        with open(os.path.join(fdir, 'finding.json'), 'w') as f:
            json.dump(finding.to_dict(), f, indent=2)
        with open(os.path.join(fdir, 'repro.py'), 'w') as f:
            f.write(render_repro_script(
                finding.case,
                finding.mode,
                summary=finding.summary,
                run_forcing=(finding.failure_kind == 'forcing_mismatch'),
                mode=mode,
            ))
        if finding.case.source:
            with open(os.path.join(fdir, 'source.py'), 'w') as f:
                f.write(finding.case.source)
        if finding.stderr:
            with open(os.path.join(fdir, 'stderr.txt'), 'w') as f:
                f.write(finding.stderr)
        if finding.graph_dump:
            with open(os.path.join(fdir, 'graph.txt'), 'w') as f:
                f.write(finding.graph_dump)
        if batch_history and not finding.confirmed_standalone:
            with open(os.path.join(fdir, 'batch_history.json'), 'w') as f:
                json.dump([c.to_dict() for c in batch_history], f, indent=2)
        return True, fdir

    def save_minimized(
            self,
            fp: str,
            minimized: FuzzCase,
            mode_name: str,
            summary: str = '',
            *,
            mode: EngineMode | None = None,
    ) -> str:
        fdir = os.path.join(self._findings_dir, fp)
        os.makedirs(fdir, exist_ok=True)
        with open(os.path.join(fdir, 'minimized_case.json'), 'w') as f:
            json.dump(minimized.to_dict(), f, indent=2)
        repro_path = os.path.join(fdir, 'minimized.py')
        with open(repro_path, 'w') as f:
            f.write(render_repro_script(
                minimized,
                mode_name,
                summary=summary,
                run_forcing=summary.startswith('forced '),
                mode=mode,
            ))
        if minimized.source:
            with open(os.path.join(fdir, 'minimized_source.py'), 'w') as f:
                f.write(minimized.source)
        return repro_path


def make_finding_from_result(
        case: FuzzCase,
        result: EngineResult,
        *,
        ceval_phases: ta.Any = None,
        stderr: str = '',
        confirmed_standalone: bool = False,
) -> Finding:
    fkind = result.failure_kind or 'unknown'
    summary = (result.failure_detail.splitlines()[0] if result.failure_detail else fkind)[:200]
    fp = compute_fingerprint(result.mode, fkind, result.failure_detail, stderr=stderr, coverage=result.coverage)
    return Finding(
        fingerprint=fp,
        case=case,
        mode=result.mode,
        failure_kind=fkind,
        summary=summary,
        detail=result.failure_detail,
        ceval_phases=ceval_phases,
        engine_phases=result.phases,
        stderr=stderr,
        graph_dump=result.graph_dump,
        confirmed_standalone=confirmed_standalone,
        created_utc=datetime.datetime.now(datetime.UTC).isoformat(),
    )
