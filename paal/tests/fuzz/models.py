"""
Serializable data models for the paal JIT fuzzer.

Kept strictly independent of paal's internal compiler/dataclass packages so fuzz artifacts and core orchestration
remain stable as the JIT implementation evolves.
"""
import dataclasses as dc
import typing as ta

from .introspect import IntrospectionSample


##


@dc.dataclass(frozen=True, slots=True)
class EngineMode:
    """Configuration for a single execution lane (reference ceval, HIR variant, rote, or malformed-decode)."""

    name: str
    engine: str | None
    direct_entries: bool = True
    hookless: bool = False
    self_accel: bool = False
    vault: bool = False
    malformed_only: bool = False
    reclaim_code: bool = False
    max_code_bytes: int = 0
    sync_debug: bool = False
    concurrent_gc: bool = False
    use_reloc_worker: bool = False
    memory_model: str = 'strict'
    profitability: bool = True
    threshold: int = 2
    compile_workers: int = 0
    forcing: bool = False
    cross_arch: bool = False
    threads: bool = False
    depth_sweep: bool = False
    pass_oracle: bool = False

    def to_dict(self) -> dict[str, ta.Any]:
        return dc.asdict(self)

    @classmethod
    def from_dict(cls, data: ta.Mapping[str, ta.Any]) -> EngineMode:
        return cls(**dict(data))


CEVAL_MODE = EngineMode(name='ceval', engine=None, direct_entries=False, threshold=0)
HIR_MODE = EngineMode(name='hir', engine='hir', direct_entries=True, threshold=2)
HIR_NODIRECT_MODE = EngineMode(name='hir-nodirect', engine='hir', direct_entries=False, threshold=2)
HIR_HOOKLESS_MODE = EngineMode(name='hir-hookless', engine='hir', direct_entries=True, hookless=True, threshold=2)
HIR_SELFACCEL_MODE = EngineMode(
    name='hir-selfaccel',
    engine='hir',
    direct_entries=True,
    self_accel=True,
    threshold=2,
)
HIR_VAULT_MODE = EngineMode(name='hir-vault', engine='hir', direct_entries=True, vault=True, threshold=2)
HIR_RECLAIM_MODE = EngineMode(
    name='hir-reclaim',
    engine='hir',
    direct_entries=True,
    reclaim_code=True,
    max_code_bytes=512 * 1024,
    threshold=2,
)
HIR_RECLAIM_VAULT_MODE = EngineMode(
    name='hir-reclaim-vault',
    engine='hir',
    direct_entries=True,
    reclaim_code=True,
    max_code_bytes=512 * 1024,
    vault=True,
    threshold=2,
)
HIR_SYNC_MODE = EngineMode(
    name='hir-sync',
    engine='hir',
    direct_entries=True,
    sync_debug=True,
    threshold=2,
)
HIR_GC_MODE = EngineMode(
    name='hir-gc',
    engine='hir',
    direct_entries=True,
    concurrent_gc=True,
    threshold=2,
)
HIR_SELFACCEL_VAULT_MODE = EngineMode(
    name='hir-selfaccel-vault',
    engine='hir',
    direct_entries=True,
    self_accel=True,
    vault=True,
    threshold=2,
)
HIR_HOOKLESS_SELFACCEL_MODE = EngineMode(
    name='hir-hookless-selfaccel',
    engine='hir',
    direct_entries=True,
    hookless=True,
    self_accel=True,
    threshold=2,
)
HIR_HOOKLESS_VAULT_MODE = EngineMode(
    name='hir-hookless-vault',
    engine='hir',
    direct_entries=True,
    hookless=True,
    vault=True,
    threshold=2,
)
HIR_FULL_COMBO_MODE = EngineMode(
    name='hir-full-combo',
    engine='hir',
    direct_entries=True,
    reclaim_code=True,
    max_code_bytes=2 * 1024 * 1024,
    concurrent_gc=True,
    self_accel=True,
    threshold=2,
)
HIR_RELOC_WORKER_MODE = EngineMode(
    name='hir-reloc-worker',
    engine='hir',
    direct_entries=True,
    vault=True,
    use_reloc_worker=True,
    compile_workers=2,
    threshold=2,
)
HIR_RELAXED_MODE = EngineMode(
    name='hir-relaxed',
    engine='hir',
    direct_entries=True,
    memory_model='relaxed',
    threshold=2,
)
HIR_RELOC_RELAXED_MODE = EngineMode(
    name='hir-reloc-relaxed',
    engine='hir',
    direct_entries=True,
    vault=True,
    use_reloc_worker=True,
    compile_workers=2,
    memory_model='relaxed',
    threshold=2,
)
HIR_NOPROFIT_MODE = EngineMode(
    name='hir-noprofit',
    engine='hir',
    direct_entries=True,
    profitability=False,
    threshold=2,
)
# rote relies on CPython's adaptive specialization warming inline caches before compilation; threshold=25 gives each
# fresh code object ~24 interpreted runs before rote compiles it.
ROTE_MODE = EngineMode(name='rote', engine='rote', direct_entries=False, threshold=25)
MALFORMED_MODE = EngineMode(
    name='malformed',
    engine='hir',
    direct_entries=False,
    malformed_only=True,
    threshold=0,
)

BUILTIN_MODES: ta.Mapping[str, EngineMode] = frozendict({
    m.name: m
    for m in (
        CEVAL_MODE,
        HIR_MODE,
        HIR_NODIRECT_MODE,
        HIR_HOOKLESS_MODE,
        HIR_SELFACCEL_MODE,
        HIR_VAULT_MODE,
        HIR_RECLAIM_MODE,
        HIR_RECLAIM_VAULT_MODE,
        HIR_SYNC_MODE,
        HIR_GC_MODE,
        HIR_SELFACCEL_VAULT_MODE,
        HIR_HOOKLESS_SELFACCEL_MODE,
        HIR_HOOKLESS_VAULT_MODE,
        HIR_FULL_COMBO_MODE,
        HIR_RELOC_WORKER_MODE,
        HIR_RELAXED_MODE,
        HIR_RELOC_RELAXED_MODE,
        HIR_NOPROFIT_MODE,
        ROTE_MODE,
        MALFORMED_MODE,
    )
})


def resolve_mode(
        name: str,
        *,
        forcing: bool = False,
        cross_arch: bool = False,
        threads: bool = False,
        depth_sweep: bool = False,
        pass_oracle: bool = False,
) -> EngineMode:
    if name not in BUILTIN_MODES:
        valid = ', '.join(sorted(BUILTIN_MODES))
        raise ValueError(f'unknown engine mode {name!r}; expected one of: {valid}')
    base = BUILTIN_MODES[name]
    if base.engine == 'hir' and not base.malformed_only:
        return dc.replace(
            base,
            forcing=forcing and not base.hookless and not base.vault and not base.sync_debug,
            cross_arch=cross_arch and not base.vault,
            threads=threads and not base.sync_debug,
            depth_sweep=depth_sweep,
            pass_oracle=pass_oracle and not base.hookless and not base.vault and not base.sync_debug,
        )
    if base.engine == 'rote':
        return dc.replace(base, threads=threads, depth_sweep=depth_sweep)
    return base


@dc.dataclass(frozen=True, slots=True)
class BytecodeMutationSpec:
    """Deterministic, serializable bytecode transformation applied to a named function in a module."""

    target_name: str
    kind: str
    seed: int

    def to_dict(self) -> dict[str, ta.Any]:
        return dc.asdict(self)

    @classmethod
    def from_dict(cls, data: ta.Mapping[str, ta.Any]) -> BytecodeMutationSpec:
        return cls(
            target_name=str(data['target_name']),
            kind=str(data['kind']),
            seed=int(data['seed']),
        )


@dc.dataclass(frozen=True, slots=True)
class FuzzCase:
    """Self-contained, JSON-serializable fuzz test case."""

    case_id: str
    seed: int
    kind: str  # 'source' | 'bytecode' | 'mutated_bytecode' | 'malformed'
    profile: str
    origin: str = 'gen'
    source: str = ''
    bytecode_spec: dict[str, ta.Any] | None = None
    bytecode_mutations: tuple[BytecodeMutationSpec, ...] = ()
    parent_id: str | None = None
    mutation_arm: str = ''

    def to_dict(self) -> dict[str, ta.Any]:
        return {
            'case_id': self.case_id,
            'seed': self.seed,
            'kind': self.kind,
            'profile': self.profile,
            'origin': self.origin,
            'source': self.source,
            'bytecode_spec': self.bytecode_spec,
            'bytecode_mutations': [m.to_dict() for m in self.bytecode_mutations],
            'parent_id': self.parent_id,
            'mutation_arm': self.mutation_arm,
        }

    @classmethod
    def from_dict(cls, data: ta.Mapping[str, ta.Any]) -> FuzzCase:
        raw_muts = data.get('bytecode_mutations') or ()
        return cls(
            case_id=str(data['case_id']),
            seed=int(data['seed']),
            kind=str(data['kind']),
            profile=str(data['profile']),
            origin=str(data.get('origin', 'gen')),
            source=str(data.get('source', '')),
            bytecode_spec=dict(data['bytecode_spec']) if data.get('bytecode_spec') is not None else None,
            bytecode_mutations=tuple(BytecodeMutationSpec.from_dict(m) for m in raw_muts),
            parent_id=str(data['parent_id']) if data.get('parent_id') is not None else None,
            mutation_arm=str(data.get('mutation_arm', '')),
        )


@dc.dataclass(frozen=True, slots=True)
class CanonicalOutcome:
    """Normalized, JSON-serializable result of one call (exact type, NaN/-0.0 aware, address-free)."""

    status: str  # 'ok' | 'raised'
    value: ta.Any = None
    exc_type: str | None = None
    exc_msg: str | None = None

    def to_dict(self) -> dict[str, ta.Any]:
        return {
            'status': self.status,
            'value': self.value,
            'exc_type': self.exc_type,
            'exc_msg': self.exc_msg,
        }

    @classmethod
    def from_dict(cls, data: ta.Mapping[str, ta.Any]) -> CanonicalOutcome:
        return cls(
            status=str(data['status']),
            value=data.get('value'),
            exc_type=str(data['exc_type']) if data.get('exc_type') is not None else None,
            exc_msg=str(data['exc_msg']) if data.get('exc_msg') is not None else None,
        )


@dc.dataclass(frozen=True, slots=True)
class PhaseRun:
    """Captured outcomes across all execution phases of a case."""

    typical: tuple[CanonicalOutcome, ...] = ()
    adversarial: tuple[CanonicalOutcome, ...] = ()
    post_adversarial: tuple[CanonicalOutcome, ...] = ()
    invalidations: tuple[tuple[CanonicalOutcome, ...], ...] = ()
    refcount_deltas: tuple[int, ...] = ()
    weakrefs_alive: int = 0
    module_rc_deltas: tuple[tuple[str, int], ...] = ()
    depth_sweep_diffs: tuple[tuple[int, CanonicalOutcome], ...] = ()

    def to_dict(self) -> dict[str, ta.Any]:
        return {
            'typical': [o.to_dict() for o in self.typical],
            'adversarial': [o.to_dict() for o in self.adversarial],
            'post_adversarial': [o.to_dict() for o in self.post_adversarial],
            'invalidations': [[o.to_dict() for o in phase] for phase in self.invalidations],
            'refcount_deltas': list(self.refcount_deltas),
            'weakrefs_alive': self.weakrefs_alive,
            'module_rc_deltas': [[k, v] for k, v in self.module_rc_deltas],
            'depth_sweep_diffs': [[d, o.to_dict()] for d, o in self.depth_sweep_diffs],
        }

    @classmethod
    def from_dict(cls, data: ta.Mapping[str, ta.Any]) -> PhaseRun:
        return cls(
            typical=tuple(CanonicalOutcome.from_dict(o) for o in data.get('typical', ())),
            adversarial=tuple(CanonicalOutcome.from_dict(o) for o in data.get('adversarial', ())),
            post_adversarial=tuple(CanonicalOutcome.from_dict(o) for o in data.get('post_adversarial', ())),
            invalidations=tuple(
                tuple(CanonicalOutcome.from_dict(o) for o in phase)
                for phase in data.get('invalidations', ())
            ),
            refcount_deltas=tuple(int(x) for x in data.get('refcount_deltas', ())),
            weakrefs_alive=int(data.get('weakrefs_alive', 0)),
            module_rc_deltas=tuple((str(k), int(v)) for k, v in data.get('module_rc_deltas', ())),
            depth_sweep_diffs=tuple(
                (int(d), CanonicalOutcome.from_dict(o))
                for d, o in data.get('depth_sweep_diffs', ())
            ),
        )


@dc.dataclass(frozen=True, slots=True)
class CoverageSample:
    """Domain-specific JIT coverage signals extracted from one case execution."""

    hir_ops: tuple[str, ...] = ()
    hir_op_pairs: tuple[str, ...] = ()
    hir_tiers: tuple[str, ...] = ()
    frameless_count: int = 0
    unboxed_count: int = 0
    compiled_count: int = 0
    refused_reasons: tuple[str, ...] = ()
    deopt_total: int = 0
    rote_forms: tuple[str, ...] = ()
    bytecodes: tuple[str, ...] = ()
    vault_hits: int = 0
    vault_saves: int = 0
    pass_chains: tuple[str, ...] = ()
    introspection: IntrospectionSample = dc.field(default_factory=IntrospectionSample)

    def to_dict(self) -> dict[str, ta.Any]:
        return {
            'hir_ops': list(self.hir_ops),
            'hir_op_pairs': list(self.hir_op_pairs),
            'hir_tiers': list(self.hir_tiers),
            'frameless_count': self.frameless_count,
            'unboxed_count': self.unboxed_count,
            'compiled_count': self.compiled_count,
            'refused_reasons': list(self.refused_reasons),
            'deopt_total': self.deopt_total,
            'rote_forms': list(self.rote_forms),
            'bytecodes': list(self.bytecodes),
            'vault_hits': self.vault_hits,
            'vault_saves': self.vault_saves,
            'pass_chains': list(self.pass_chains),
            'introspection': self.introspection.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: ta.Mapping[str, ta.Any]) -> CoverageSample:
        raw_intro = data.get('introspection')
        return cls(
            hir_ops=tuple(str(x) for x in data.get('hir_ops', ())),
            hir_op_pairs=tuple(str(x) for x in data.get('hir_op_pairs', ())),
            hir_tiers=tuple(str(x) for x in data.get('hir_tiers', ())),
            frameless_count=int(data.get('frameless_count', 0)),
            unboxed_count=int(data.get('unboxed_count', 0)),
            compiled_count=int(data.get('compiled_count', 0)),
            refused_reasons=tuple(str(x) for x in data.get('refused_reasons', ())),
            deopt_total=int(data.get('deopt_total', 0)),
            rote_forms=tuple(str(x) for x in data.get('rote_forms', ())),
            bytecodes=tuple(str(x) for x in data.get('bytecodes', ())),
            vault_hits=int(data.get('vault_hits', 0)),
            vault_saves=int(data.get('vault_saves', 0)),
            pass_chains=tuple(str(x) for x in data.get('pass_chains', ())),
            introspection=(
                IntrospectionSample.from_dict(raw_intro)
                if isinstance(raw_intro, ta.Mapping) else
                IntrospectionSample()
            ),
        )


@dc.dataclass(frozen=True, slots=True)
class EngineResult:
    """Result returned by a worker for one (FuzzCase, EngineMode) execution."""

    case_id: str
    mode: str
    ok: bool
    failure_kind: str | None = None
    failure_detail: str = ''
    phases: PhaseRun | None = None
    coverage: CoverageSample = dc.field(default_factory=CoverageSample)
    engine_errors: tuple[str, ...] = ()
    graph_dump: str = ''
    elapsed_ms: float = 0.0

    def to_dict(self) -> dict[str, ta.Any]:
        return {
            'case_id': self.case_id,
            'mode': self.mode,
            'ok': self.ok,
            'failure_kind': self.failure_kind,
            'failure_detail': self.failure_detail,
            'phases': self.phases.to_dict() if self.phases is not None else None,
            'coverage': self.coverage.to_dict(),
            'engine_errors': list(self.engine_errors),
            'graph_dump': self.graph_dump,
            'elapsed_ms': self.elapsed_ms,
        }

    @classmethod
    def from_dict(cls, data: ta.Mapping[str, ta.Any]) -> EngineResult:
        raw_phases = data.get('phases')
        raw_cov = data.get('coverage')
        return cls(
            case_id=str(data['case_id']),
            mode=str(data['mode']),
            ok=bool(data['ok']),
            failure_kind=str(data['failure_kind']) if data.get('failure_kind') is not None else None,
            failure_detail=str(data.get('failure_detail', '')),
            phases=PhaseRun.from_dict(raw_phases) if raw_phases is not None else None,
            coverage=CoverageSample.from_dict(raw_cov) if raw_cov is not None else CoverageSample(),
            engine_errors=tuple(str(x) for x in data.get('engine_errors', ())),
            graph_dump=str(data.get('graph_dump', '')),
            elapsed_ms=float(data.get('elapsed_ms', 0.0)),
        )


@dc.dataclass(frozen=True, slots=True)
class Finding:
    """Deduplicated bug report persisted to disk."""

    fingerprint: str
    case: FuzzCase
    mode: str
    failure_kind: str
    summary: str
    detail: str
    ceval_phases: PhaseRun | None = None
    engine_phases: PhaseRun | None = None
    stderr: str = ''
    graph_dump: str = ''
    confirmed_standalone: bool = False
    created_utc: str = ''

    def to_dict(self) -> dict[str, ta.Any]:
        return {
            'fingerprint': self.fingerprint,
            'case': self.case.to_dict(),
            'mode': self.mode,
            'failure_kind': self.failure_kind,
            'summary': self.summary,
            'detail': self.detail,
            'ceval_phases': self.ceval_phases.to_dict() if self.ceval_phases is not None else None,
            'engine_phases': self.engine_phases.to_dict() if self.engine_phases is not None else None,
            'stderr': self.stderr,
            'graph_dump': self.graph_dump,
            'confirmed_standalone': self.confirmed_standalone,
            'created_utc': self.created_utc,
        }

    @classmethod
    def from_dict(cls, data: ta.Mapping[str, ta.Any]) -> Finding:
        cp = data.get('ceval_phases')
        ep = data.get('engine_phases')
        return cls(
            fingerprint=str(data['fingerprint']),
            case=FuzzCase.from_dict(data['case']),
            mode=str(data['mode']),
            failure_kind=str(data['failure_kind']),
            summary=str(data['summary']),
            detail=str(data['detail']),
            ceval_phases=PhaseRun.from_dict(cp) if cp is not None else None,
            engine_phases=PhaseRun.from_dict(ep) if ep is not None else None,
            stderr=str(data.get('stderr', '')),
            graph_dump=str(data.get('graph_dump', '')),
            confirmed_standalone=bool(data.get('confirmed_standalone', False)),
            created_utc=str(data.get('created_utc', '')),
        )


@dc.dataclass(frozen=True, slots=True)
class RunConfig:
    """Top-level fuzzing campaign configuration."""

    out_dir: str
    modes: tuple[str, ...] = ('hir', 'rote')
    profiles: tuple[str, ...] = ()
    jobs: int = 4
    max_cases: int | None = None
    max_seconds: float | None = None
    seed: int = 0
    case_timeout_s: float = 45.0
    worker_recycle_cases: int = 150
    worker_max_rss_mb: int = 1536
    refcount_calls: int = 8
    mutation_rate: float = 0.35
    bytecode_rate: float = 0.25
    forcing_rate: float = 0.15
    forcing_max_sites: int = 4
    auto_shrink: bool = True
    shrink_timeout_s: float = 90.0
    status_interval_s: float = 5.0
    forcing: bool = False
    cross_arch: bool = False
    threads: bool = False
    depth_sweep: bool = False
    pass_oracle: bool = False
    malformed: bool = False
    vault: bool = False
    adaptive: bool = True
    ast_transform_rate: float = 0.50
