"""The kinds of profiling there are: each module here is one probe, whole. Naming it below is what registers it."""
from . import (
    branches,
    callees,
    empty_dicts,
    executions,
    operand_types,
    receivers,
)
