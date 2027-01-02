"""
Pure-constant probe names and word-encoding sentinels shared between `paal/hir/profiling` and `paal/hir/vault`.

Kept free of `hir.ir`, `mir`, `qbe`, and `hir.lowering` imports so Vault profile serialization/hydration and
thin Vault engine startup do not import the compiler backend.
"""


##
# Probe names (must match `Probe.name` on each class in `paal.hir.profiling.kinds`)


PROBE_BRANCHES: str = 'branches'
PROBE_CALLEES: str = 'callees'
PROBE_EXECUTIONS: str = 'executions'
PROBE_OPERAND_TYPES: str = 'operand_types'
PROBE_RECEIVERS: str = 'receivers'


##
# Shared word sentinels (bit 0 set -> never a live pointer address, never 0)


SEVERAL: int = 1
NUMBER: int = 3
BIG_INT: int = 5
ARRAY_INT: int = 7
ARRAY_DBL: int = 9
IMPURE_TUPLE: int = 11
ARRAY_INT_I: int = 13
ARRAY_INT_U32: int = 15
ARRAY_INT_Q: int = 17
ARRAY_INT_B: int = 19
ARRAY_FLT: int = 21
ARRAY_INT_H: int = 23
ARRAY_INT_U16: int = 25
ARRAY_FLOAT: int = 27
ARRAY_INT_SENTINELS: tuple[int, ...] = (
    ARRAY_INT,
    ARRAY_INT_I,
    ARRAY_INT_U32,
    ARRAY_INT_Q,
    ARRAY_INT_B,
    ARRAY_INT_H,
    ARRAY_INT_U16,
)
ARRAY_FLT_SENTINELS: tuple[int, ...] = (
    ARRAY_FLOAT,
    ARRAY_DBL,
    ARRAY_FLT,
)

# `Callees` low-bit tags
CALLEE_KIND: int = 6
CALLEE_BOUND: int = 2
CALLEE_BUILTIN: int = 4
CALLEE_INSTANCE: int = 6

# `Receivers` low-bit tag
RECEIVER_ITSELF: int = 2
