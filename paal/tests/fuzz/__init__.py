"""Multi-engine differential, bytecode, and chaos JIT fuzzer for paal (`python -m paal.tests.fuzz`)."""
from .coordinator import (
    CampaignStats,
    FuzzCoordinator,
)
from .corpus import (
    Corpus,
    CoverageTracker,
    FindingStore,
    compute_fingerprint,
    render_repro_script,
)
from .models import (
    BUILTIN_MODES,
    CEVAL_MODE,
    HIR_GC_MODE,
    HIR_HOOKLESS_MODE,
    HIR_MODE,
    HIR_NODIRECT_MODE,
    HIR_RECLAIM_MODE,
    HIR_RECLAIM_VAULT_MODE,
    HIR_SELFACCEL_MODE,
    HIR_SYNC_MODE,
    HIR_VAULT_MODE,
    MALFORMED_MODE,
    ROTE_MODE,
    BytecodeMutationSpec,
    CanonicalOutcome,
    CoverageSample,
    EngineMode,
    EngineResult,
    Finding,
    FuzzCase,
    PhaseRun,
    RunConfig,
    resolve_mode,
)
from .oracle import (
    canonicalize,
    compare_phases,
    execute_case,
)
from .sourcegen import (
    DEFAULT_REGISTRY,
    ProfileRegistry,
    SourceProfile,
    generate_source_case,
)
