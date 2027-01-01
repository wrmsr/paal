"""Multi-engine differential, bytecode, and chaos JIT fuzzer for paal (`python -m paal.tests.fuzz`)."""
from .adaptive import (
    AdaptiveMutatorEngine,
    ArmStats,
)

from .asttransforms import (
    AST_TRANSFORM_NAMES,
    apply_ast_transform,
)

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

from .dumpling import (
    DUMPLING_SCENARIOS,
    DumplingProbeSnapshot,
    DumplingRunResult,
    run_dumpling_campaign,
    run_dumpling_scenario,
)

from .emi import (
    EMI_STRATEGY_NAMES,
    EmiCheckResult,
    EmiMutationResult,
    emi_mutate_source,
    run_emi_check,
)

from .introspect import (
    ArenaSnapshot,
    IntrospectionSample,
    collect_introspection,
    compute_instability_score,
)

from .models import (
    BUILTIN_MODES,
    CEVAL_MODE,
    HIR_FULL_COMBO_MODE,
    HIR_GC_MODE,
    HIR_HOOKLESS_MODE,
    HIR_HOOKLESS_SELFACCEL_MODE,
    HIR_HOOKLESS_VAULT_MODE,
    HIR_MODE,
    HIR_NODIRECT_MODE,
    HIR_RECLAIM_MODE,
    HIR_RECLAIM_VAULT_MODE,
    HIR_SELFACCEL_MODE,
    HIR_SELFACCEL_VAULT_MODE,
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

from .session import (
    POLLUTER_NAMES,
    SessionConfig,
    SessionFuzzer,
    SessionStats,
    generate_polluter_case,
)

from .sourcegen import (
    DEFAULT_REGISTRY,
    ProfileRegistry,
    SourceProfile,
    generate_source_case,
)

from .stateful import (
    BUILTIN_STATEFUL_MACHINES,
    ContainerPeaMachine,
    DynamicMutationMachine,
    GcParityMachine,
    StatefulFailure,
    StatefulSummary,
    StateMachine,
    StepOp,
    run_stateful_machine,
    shrink_trace,
)
