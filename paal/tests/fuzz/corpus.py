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


class CoverageTracker:
    """Maintains global JIT-domain coverage sets across all cases and modes."""

    def __init__(self) -> None:
        super().__init__()

        self.hir_ops: set[str] = set()
        self.hir_op_pairs: set[str] = set()
        self.hir_tiers: set[str] = set()
        self.rote_forms: set[str] = set()
        self.bytecodes: set[str] = set()
        self.refused_reasons: set[str] = set()
        self.frameless_cases: int = 0
        self.unboxed_cases: int = 0
        self.total_compiled: int = 0
        self.total_deopts: int = 0
        self.vault_hits: int = 0
        self.vault_saves: int = 0

    def observe(self, sample: CoverageSample) -> int:
        """Record `sample` and return the count of newly discovered coverage features."""

        new_features = 0
        for op in sample.hir_ops:
            if op not in self.hir_ops:
                self.hir_ops.add(op)
                new_features += 3
        for pair in sample.hir_op_pairs:
            if pair not in self.hir_op_pairs:
                self.hir_op_pairs.add(pair)
                new_features += 1
        for tier in sample.hir_tiers:
            if tier not in self.hir_tiers:
                self.hir_tiers.add(tier)
                new_features += 2
        for form in sample.rote_forms:
            if form not in self.rote_forms:
                self.rote_forms.add(form)
                new_features += 3
        for bc in sample.bytecodes:
            if bc not in self.bytecodes:
                self.bytecodes.add(bc)
                new_features += 2
        for reason in sample.refused_reasons:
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
            'rote_forms': len(self.rote_forms),
            'bytecodes': len(self.bytecodes),
            'refused_reasons': sorted(self.refused_reasons),
            'frameless_cases': self.frameless_cases,
            'unboxed_cases': self.unboxed_cases,
            'total_compiled': self.total_compiled,
            'total_deopts': self.total_deopts,
            'vault_hits': self.vault_hits,
            'vault_saves': self.vault_saves,
        }


class Corpus:
    """Bounded coverage-guided seed corpus with optional on-disk persistence."""

    def __init__(self, *, max_entries: int = 512, corpus_dir: str | None = None) -> None:
        super().__init__()

        self._max_entries = max_entries
        self._corpus_dir = corpus_dir
        self._entries: list[CorpusEntry] = []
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
                    self._entries.append(CorpusEntry(case=case, weight=1.0))
            except Exception:  # noqa: BLE001, S112
                continue
        if len(self._entries) > self._max_entries:
            self._entries = self._entries[-self._max_entries:]

    def __len__(self) -> int:
        return len(self._entries)

    def add(self, case: FuzzCase, *, novelty_score: int) -> bool:
        if novelty_score <= 0 or case.case_id in self._seen_ids:
            return False
        self._seen_ids.add(case.case_id)
        entry = CorpusEntry(case=case, weight=min(10.0, 1.0 + 0.5 * novelty_score), hits_found=novelty_score)
        if len(self._entries) >= self._max_entries:
            # Evict the lowest-energy entry (most mutated / lowest novelty).
            worst_idx = min(
                range(len(self._entries)),
                key=lambda i: self._entries[i].weight / (1.0 + self._entries[i].mutations_spawned),
            )
            evicted = self._entries[worst_idx]
            self._seen_ids.discard(evicted.case.case_id)
            self._entries[worst_idx] = entry
        else:
            self._entries.append(entry)
        if self._corpus_dir is not None:
            path = os.path.join(self._corpus_dir, f'{case.case_id}.json')
            try:
                with open(path, 'w') as f:
                    json.dump(case.to_dict(), f)
            except OSError:
                pass
        return True

    def pick(self, rng: random.Random, *, kinds: ta.AbstractSet[str] | None = None) -> FuzzCase | None:
        pool = [e for e in self._entries if kinds is None or e.case.kind in kinds]
        if not pool:
            return None
        weights = [e.weight / (1.0 + 0.25 * e.mutations_spawned) for e in pool]
        chosen = rng.choices(pool, weights=weights, k=1)[0]
        chosen.mutations_spawned += 1
        return chosen.case


def render_repro_script(
        case: FuzzCase,
        mode_name: str,
        *,
        summary: str = '',
        run_forcing: bool = False,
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
    forcing_kw = ', run_forcing=True' if run_forcing else ''
    body = f"""import json
import sys

from paal.tests.fuzz.models import CEVAL_MODE
from paal.tests.fuzz.models import FuzzCase
from paal.tests.fuzz.models import resolve_mode
from paal.tests.fuzz.oracle import execute_case
from paal.tests.fuzz.taps import EngineTap
from paal.tests.fuzz.taps import check_malformed_code

CASE_DATA = json.loads({case_json!r})
MODE_NAME = {mode_name!r}


def main() -> int:
    case = FuzzCase.from_dict(CASE_DATA)
    mode = resolve_mode(MODE_NAME)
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
    ref = execute_case(case, ceval_tap)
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

    def save_minimized(self, fp: str, minimized: FuzzCase, mode_name: str, summary: str = '') -> str:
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
