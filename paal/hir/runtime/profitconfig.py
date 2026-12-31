"""
Layer-0 profitability configuration and structured verdict records for HIR compilation (`#4`).

Kept free of heavy compiler imports (`hir.ir`, `hir.lowering`, `mir`, `qbe`, `asm`) so `HirEngine` and thin warm
Vault restarts (`lazy_compiler=True`) can hold `ProfitabilityConfig` without loading the compiler stack.
"""
import opcode
import os
import types

from ...bytecode.codeattrs import code_bytes
from ...utils import dataclasses as dc


##


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class ProfitabilityConfig:
    """Localized tuning knobs for two-stage HIR profitability gating."""

    enabled: bool = True
    pre_tier1: bool = True
    post_pass: bool = True
    # Minimum net score required to emit Tier-2 native code (refuse when `score <= min_gain`).
    min_gain: int = 0
    # Entry-overhead weights (in rough ~0.5 ns units relative to CPython 3.15's adaptive interpreter).
    entry_cost_framed: int = -12
    entry_cost_observed: int = -26
    entry_cost_generator: int = -4
    entry_cost_frameless: int = -2
    entry_cost_unboxed: int = 0
    # Per-loop-depth execution weight base (`8 ** min(depth, 3)`).
    loop_weight_base: int = 8
    # Minimum positive typed score for a zero-opaque `[FL]`/`[UB]` callee to pass unconditionally.
    min_frameless_typed_score: int = 0
    # Bytecode size ceiling under which a Tier-2-refused function's `ProfileStore` is retained weakly for splicing.
    retain_profile_max_bytecode: int = 512
    # Minimum decoded instruction count for non-import Stage-1 call-glue refusal (kept > `max_inline_instrs`).
    pre_tier1_min_instrs: int = 96


DEFAULT_PROFITABILITY_CONFIG = ProfitabilityConfig()
DISABLED_PROFITABILITY_CONFIG = ProfitabilityConfig(enabled=False)


def default_profitability_config() -> ProfitabilityConfig:
    raw = os.environ.get('PAAL_HIR_PROFITABILITY')
    if raw is not None and raw.strip() in ('0', 'false', 'False', 'off', 'no'):
        return DISABLED_PROFITABILITY_CONFIG
    return DEFAULT_PROFITABILITY_CONFIG


@dc.dataclass(frozen=True, slots=True)
class ProfitabilityVerdict:
    """Structured profitability outcome (also reusable by `#6` compile verdicts)."""

    profitable: bool
    stage: str
    reason: str
    score: int = 0
    entry_cost: int = 0
    typed_gain: int = 0
    penalty_cost: int = 0
    has_loop: bool = False
    best_loop_score: int = 0
    frameless: bool = False
    unboxed: bool = False
    detail: str = ''


##
# Stage 1: zero-compiler-import pre-Tier-1 bytecode triage


_LOOP_OPCODES: frozenset[int] = frozenset(
    opcode.opmap[nm]
    for nm in (
        'FOR_ITER',
        'JUMP_BACKWARD',
        'JUMP_BACKWARD_NO_INTERRUPT',
        'INSTRUMENTED_FOR_ITER',
        'INSTRUMENTED_JUMP_BACKWARD',
    )
    if nm in opcode.opmap
)

_GLUE_OPCODES: dict[int, str] = {
    opcode.opmap[nm]: nm
    for nm in ('IMPORT_NAME', 'LOAD_BUILD_CLASS')
    if nm in opcode.opmap
}

_INLINE_CACHES: dict[str, int] = getattr(opcode, '_inline_cache_entries')

_OPCODE_STEP: tuple[int, ...] = tuple(
    2 + 2 * _INLINE_CACHES.get(opcode.opname[op], 0)
    for op in range(256)
)


def check_pre_tier1_profitability(
        code: types.CodeType,
        config: ProfitabilityConfig = DEFAULT_PROFITABILITY_CONFIG,
        *,
        allow_instrumented: bool = False,
) -> ProfitabilityVerdict:
    """
    Fast Layer-0 bytecode-only filter run before Tier-1 (`hir_first`) compilation.

    Intentionally conservative: never refuses any function with a loop or any small/medium helper that a caller
    might splice or invoke through `[FL]`/`[UB]`. Uses atomic `code_bytes(code)` so worker threads never lazily
    import heavy compiler modules on scratch heaps.
    """

    _ = allow_instrumented
    if not config.enabled or not config.pre_tier1:
        return ProfitabilityVerdict(profitable=True, stage='skipped', reason='disabled')

    raw = code_bytes(code)
    n = len(raw)
    i = 0
    glue_op = ''
    while i < n:
        op = raw[i]
        if op in _LOOP_OPCODES:
            return ProfitabilityVerdict(profitable=True, stage='pre_tier1', reason='has_loop', has_loop=True)
        if not glue_op and op in _GLUE_OPCODES:
            glue_op = _GLUE_OPCODES[op]
        i += _OPCODE_STEP[op]

    if code.co_name == '<module>':
        return ProfitabilityVerdict(
            profitable=False,
            stage='pre_tier1',
            reason='unprofitable_module',
            detail='loop-free <module> body',
        )

    if glue_op:
        return ProfitabilityVerdict(
            profitable=False,
            stage='pre_tier1',
            reason='unprofitable_glue',
            detail=f'loop-free function contains {glue_op}',
        )

    return ProfitabilityVerdict(profitable=True, stage='pre_tier1', reason='ok')
