"""
Refcount optimization pass:
1. Dominator-aware immortality and pure-destructor propagation (`NO_FINALIZER` types):
   - Deletes `Close`/`Release` on known-immortal values and folds `Dup(immortal) -> immortal`.
   - Demotes non-observed `Release(v)` to non-clobbering `Close(v)` when `v` has no Python finalizer or weakrefs,
     eliminating the cold frame-flush/deopt block and exposing longer non-clobbering spans to `EliminateGuards`,
     `ForwardLoads`, `HoistInvariants`, and watcher `DepSet` planning.
2. Borrowed `Dup` elimination (skipped for `graph.observed`):
   - Eliminates `d = Dup(src)` + matching `Close(d)`/`Release(d)` pairs (both intra-block and across simple
     `Branch(IsNone(d))` / two-arm diamonds) whenever `d` only has pure read-only borrowing uses and `src` stays
     strictly alive across `d`'s entire lifetime. Cold leaving `FrameState` entries holding `d` with `owned=True`
     are rewritten to `StackEntry(src, owned=True, dup=True)` so the refcount is materialized lazily only on cold
     deopt paths, while `d` is dropped from `FrameState.drops`.
"""
from ...ir.graphs import Graph
from ...ir.values import Value
from ...matching import CompiledMatcher
from ..base import Pass
from .dups import borrow_tuple_items
from .dups import eliminate_borrowed_dups
from .dups import fuse_guard_field_is
from .immortal import demote_and_elide_immortal
from .quiet import mark_quiet_releases
from .quietrules import QuietCtx


##


class OptimizeRefcounts(Pass):
    def __init__(
            self,
            *,
            borrow_tuples: bool = False,
            quiet_matcher: CompiledMatcher[QuietCtx, None] | None = None,
    ) -> None:
        super().__init__()
        self._borrow_tuples = borrow_tuples
        self._quiet_matcher = quiet_matcher

    @property
    def name(self) -> str:
        return 'optimize-refcounts'

    def run(self, graph: Graph) -> bool:
        order = graph.reachable()
        changed = False
        if not graph.observed:
            if fuse_guard_field_is(graph, order):
                changed = True

        scalar_no_fin: set[Value] = set()
        if demote_and_elide_immortal(graph, order, scalar_no_fin):
            changed = True

        if not graph.observed:
            if mark_quiet_releases(graph, order, scalar_no_fin, effect_matcher=self._quiet_matcher):
                changed = True
            if eliminate_borrowed_dups(order):
                changed = True
            if self._borrow_tuples and borrow_tuple_items(order):
                changed = True

        return changed
