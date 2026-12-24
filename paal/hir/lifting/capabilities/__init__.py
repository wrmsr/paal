"""
Layer 0-4 HIR lifting capability interfaces, default implementations, and immutable/mutable state records.

This package sits strictly at the bottom of the `paal/hir/lifting` dependency DAG: nothing in `capabilities` imports
from `lifter`, `inlining`, `calls`, `attributes`, `builtins`, or `leaves`.
"""
