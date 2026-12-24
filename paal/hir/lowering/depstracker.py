"""
Layer-3 lowering capability: `DepsTracker` interface and `StandardDepsTracker` implementation.

Manages watcher-driven `DepSet` planning, `GlobalCacheCells` allocation/refill validation, cold-path dependency
checks, and post-init `LowerHooks` notification for vault relocation.
"""
import abc
import ctypes as ct

from ... import _rt
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...sites.caches import GlobalCacheCells
from ...utils import check
from ...utils.abstract import Abstract
from ..ir.graphs import Block
from ..ir.ops import GuardGlobal
from ..ir.ops import Op
from ..ir.ops import ReadGlobal
from ..lifting.errors import HirUnsupportedError
from . import depsplan
from .assets import RuntimeAssets
from .deps import DepSet
from .inputs import NO_LOWER_HOOKS
from .inputs import LowerHooks
from .inputs import LowerOptions
from .inputs import LowerVariant
from .lowerrecords import WATCHED_WORD
from .mirstate import MirEmitter


##


_EMPTY_DEPS: DepSet = DepSet()

# The runtime's refill of a global cell's watched word, as a compile calls it (the thread stays attached).
_WATCH_REFILL = ct.PYFUNCTYPE(None, ct.c_void_p, ct.c_void_p, ct.c_void_p, ct.c_void_p)


class DepsTracker(Abstract):
    """Watcher-driven dependency block and global-cache cell tracking."""

    @property
    @abc.abstractmethod
    def deps(self) -> DepSet:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def has_deps(self) -> bool:
        """Whether the current lowering site needs cold-path dependency re-validation."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def watch_dicts(self) -> tuple[int, int] | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def body_cells(self) -> GlobalCacheCells | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def body_cell(self) -> dict[GuardGlobal | ReadGlobal, int]:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def watched_ops(self) -> set[Op]:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def check_deps_before(self) -> set[Op]:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def cold_deps_ops(self) -> set[Op]:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def cold_deps_for_iter(self) -> set[Block]:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def skip_mon_ops(self) -> set[Op]:
        raise NotImplementedError

    @abc.abstractmethod
    def set_cur_cold_deps(self, active: bool) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def is_watched(self, op: Op) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def deps_ok(self) -> MirValue:
        raise NotImplementedError

    @abc.abstractmethod
    def emit_deps_cold_check(self, hand_over: str) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def release_body_cells(self) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def finalize(self) -> None:
        raise NotImplementedError


class StandardDepsTracker(DepsTracker):
    """Concrete Layer-3 `DepsTracker` depending strictly downward on `MirEmitter` and `RuntimeAssets`."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            options: LowerOptions,
            variant: LowerVariant,
            order: list[Block],
            *,
            hooks: LowerHooks = NO_LOWER_HOOKS,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._watch_dicts = options.site_plans.watch_dicts if options.site_plans is not None else None
        self._body_cell: dict[GuardGlobal | ReadGlobal, int] = {}
        self._body_cells: GlobalCacheCells | None = None
        self._deps: DepSet = _EMPTY_DEPS
        self._watched_ops: set[Op] = set()
        self._check_deps_before: set[Op] = set()
        self._cold_deps_ops: set[Op] = set()
        self._cold_deps_for_iter: set[Block] = set()
        self._skip_mon_ops: set[Op] = set()
        self._cur_cold_deps: bool = False

        self._init_global_cells(
            order,
            assets,
            use_deps=options.use_deps,
            forced=(variant.force_leave is not None or variant.force_side is not None),
        )
        hooks.on_post_init(
            graph=mir.graph,
            deps=self._deps,
            watched_ops=self._watched_ops,
            body_cells=self._body_cells,
            body_cell=self._body_cell,
        )

    def _init_global_cells(
            self,
            order: list[Block],
            assets: RuntimeAssets,
            *,
            use_deps: bool,
            forced: bool,
    ) -> None:
        mir = self._mir
        guards = [op for block in order for op in block.ops if isinstance(op, (GuardGlobal, ReadGlobal))]
        checked = self._watch_dicts
        if any(guard.own and (id(guard.globals), id(guard.builtins)) != checked for guard in guards):
            # (the lifter and this must agree on which dicts the entry checks: never code without that check)
            raise HirUnsupportedError('global', "a guard on the function's own globals, and no check of them at entry")

        if use_deps and not forced:
            plan = depsplan.plan_deps(mir.graph, order, mir.handler_entries)
            if plan is not None:
                self._deps = plan.deps
                self._watched_ops = plan.watched_ops
                self._check_deps_before = plan.check_deps_before
                self._cold_deps_ops = plan.cold_deps_ops
                self._cold_deps_for_iter = plan.cold_deps_for_iter
                self._skip_mon_ops = plan.skip_mon_ops

        cell_guards = [g for g in guards if g not in self._watched_ops]
        if cell_guards:
            self._body_cells = GlobalCacheCells.pooled(
                range(len(cell_guards)),
                alloc=_rt.global_cells_alloc,
                release=_rt.global_cells_release,
            )
            refill = _WATCH_REFILL(assets.address('rt_global_watch_refill_in'))
            for index, guard in enumerate(cell_guards):
                cell = self._body_cell[guard] = self._body_cells.addr(index)
                refill(id(guard.globals), id(guard.builtins), id(guard.global_name), cell)

                # A word that did not fill - dicts the watcher does not take, a name it cannot key on - or that
                # holds something else already (the program rebound the name since the graph was made) would be a
                # guard that never passes: every call a way out to the interpreter. Such code is not made.
                word = _rt.atomic_read_u64(cell + WATCHED_WORD)
                if (word & ~3 != id(guard.obj)) if isinstance(guard, GuardGlobal) else not word:
                    raise HirUnsupportedError(
                        'global',
                        f'{guard.global_name}, read through a watched cell, cannot be watched',
                        # (a read of the function's own, in its own code - a global's value, a module's
                        # attribute: that one instruction can stay itself. A body's is its call's, and refused.)
                        site=(
                            check.not_none(guard.state).instr.offset
                            if isinstance(guard, ReadGlobal) or
                            check.not_none(guard.state).instr.opinfo.name == 'LOAD_ATTR'
                            else None
                        ),
                    )

    @property
    def deps(self) -> DepSet:
        return self._deps

    @property
    def has_deps(self) -> bool:
        return self._cur_cold_deps

    @property
    def watch_dicts(self) -> tuple[int, int] | None:
        return self._watch_dicts

    @property
    def body_cells(self) -> GlobalCacheCells | None:
        return self._body_cells

    @property
    def body_cell(self) -> dict[GuardGlobal | ReadGlobal, int]:
        return self._body_cell

    @property
    def watched_ops(self) -> set[Op]:
        return self._watched_ops

    @property
    def check_deps_before(self) -> set[Op]:
        return self._check_deps_before

    @property
    def cold_deps_ops(self) -> set[Op]:
        return self._cold_deps_ops

    @property
    def cold_deps_for_iter(self) -> set[Block]:
        return self._cold_deps_for_iter

    @property
    def skip_mon_ops(self) -> set[Op]:
        return self._skip_mon_ops

    def set_cur_cold_deps(self, active: bool) -> None:
        self._cur_cold_deps = active

    def is_watched(self, op: Op) -> bool:
        return op in self._watched_ops

    def deps_ok(self) -> MirValue:
        b = self._mir.b
        # `DepBlock::valid` is initialized to 1 before `attach_code` release-publishes the entry and only
        # transitions monotonically 1 -> 0 on invalidation; readers seeing 1 read no newly-published memory.
        return b.cmp('cnel', b.load(b.copy(self._deps.addr), ty=Ty.L, atomic='relaxed'), 0, ty=Ty.W)

    def emit_deps_cold_check(self, hand_over: str) -> None:
        if not self._cur_cold_deps:
            return

        b = self._mir.b
        still_ok = self._mir.cont(cold=True)
        b.jnz(self.deps_ok(), still_ok, hand_over)
        b.block(still_ok, cold=True)

    def release_body_cells(self) -> None:
        self._body_cells = None

    def finalize(self) -> None:
        if self._deps.has_deps:
            self._deps.finalize()
