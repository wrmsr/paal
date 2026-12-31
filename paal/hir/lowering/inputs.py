"""
Grouped frozen input records and composable extension hooks (`LowerHooks`) for HIR -> MIR lowering.

Replaces the 24-kwarg `Lowerer(...)` / `LowerInputs(...)` parameter bag with four cohesive frozen input records plus
an explicit `LowerHooks` interface so cross-process vault relocation (`paal/hir/vault/mirrewrite.py`) composes with
`Lowerer` instead of subclassing it.
"""
import types
import typing as ta

from ...cpy.builder import FrameFunctionBuilder
from ...sites.caches import GlobalCacheCells
from ...utils import dataclasses as dc
from ...utils.abstract import Abstract
from ..ir.graphs import Block
from ..ir.graphs import Graph
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardVersionSet
from ..ir.ops import Op
from ..ir.ops import ReadGlobal
from ..lifting.plans import SitePlans
from .deps import DepSet


if ta.TYPE_CHECKING:
    from ..profiling.store import ProfileStore


##


@dc.dataclass(frozen=True, slots=True)
class LowerTarget:
    """What is being lowered: the HIR graph, its code object, runtime helper table, and output symbol name."""

    graph: Graph = dc.field() | dc.field_options(repr_fn='short')
    code: types.CodeType
    helpers: dict[str, int] = dc.field() | dc.field_options(repr_fn='short')
    name: str


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class LowerOptions:
    """Compile-mode, diagnostic, target-architecture, and cancellation options for lowering."""

    notes: dict[int, str] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    header: str | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    site_plans: SitePlans | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    direct_entries: bool = False
    direct_phis: bool = True
    use_deps: bool = True
    arch: str | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    fast: bool = False
    relocating: bool = False
    check_abort: ta.Callable[[], None] | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')


DEFAULT_LOWER_OPTIONS = LowerOptions()


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class LowerVariant:
    """Entry-point ABI variant (framed, frameless, coro-sync, unboxed-int) and test forcing knobs."""

    frameless: bool = False
    coro_start: Block | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    unboxed_sig: int = 0
    force_leave: int | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    force_side: int | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')


DEFAULT_LOWER_VARIANT = LowerVariant()


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class LowerFeedback:
    """Optional profiling miss stores and per-compile unboxed-signature caches."""

    miss_store: ProfileStore | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    callee_stores: ta.Mapping[types.CodeType, ProfileStore] | None = (
        dc.field(default=None) | dc.field_options(repr_fn='short')
    )
    unboxed_sig_cache: dict[int, int] | None = dc.field(default=None) | dc.field_options(repr_fn='short')


DEFAULT_LOWER_FEEDBACK = LowerFeedback()


class LowerHooks(Abstract):
    """
    Composable observation/instrumentation hooks invoked during lowering.

    Used by `paal/hir/vault` to capture site words, subtype tables, watched dependencies, body cells, and per-op
    version provenance without subclassing `Lowerer`.
    """

    def on_post_init(
            self,
            *,
            graph: Graph,
            deps: DepSet,
            watched_ops: ta.AbstractSet[Op],
            body_cells: GlobalCacheCells | None,
            body_cell: ta.Mapping[GuardGlobal | ReadGlobal, int],
    ) -> None:
        pass

    def on_site_words(self, addr: int, count: int, initial: int) -> None:
        pass

    def on_int_table(self, addr: int, values: tuple[int, ...]) -> None:
        pass

    def on_subtype_table(self, op: GuardVersionSet, addr: int) -> None:
        pass

    def before_op(self, op: Op, b: FrameFunctionBuilder, graph: Graph) -> ta.Any:
        return None

    def after_op(self, op: Op, b: FrameFunctionBuilder, graph: Graph, token: ta.Any) -> None:
        pass

    def on_emit_inline(
            self,
            fn: ta.Callable[..., ta.Any],
            exact: ta.Mapping[str, type] | None,
    ) -> None:
        pass


class NoOpLowerHooks(LowerHooks):
    """Default no-op `LowerHooks` implementation."""


NO_LOWER_HOOKS: LowerHooks = NoOpLowerHooks()
