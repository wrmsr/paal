"""
Explicit, `ParamSpec`-typed bump-allocation `Arena` backed by the zero-naughty-write `mmap` VA Arena Cage.

Classes explicitly opt in with `@dc.arena(True)` (which requires `@dc.no_gc(True)` and `slots=True`):

    @dc.dataclass(slots=True)
    @dc.class_struct_options(no_gc=True, arena=True, unboxed=True)
    class Node:
        op: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
        arg: object | None = None

    with Arena() as a:
        n = a.alloc(Node, 7, arg='hello')
"""
from .._rt import Arena
from .._rt import arena_cage_stats
from .._rt import arena_clear_list
from .._rt import arena_reclaim
from .._rt import is_arena_struct_type


__all__ = (
    'Arena',
    'arena_cage_stats',
    'arena_clear_list',
    'arena_reclaim',
    'is_arena_struct_type',
)
