"""Cohesive per-loop geometry, mutation summary, entry-fact, and hoist-accumulator records for `HoistInvariants`."""
import array
import typing as ta

from ....utils import dataclasses as dc
from ...ir.graphs import Block
from ...ir.graphs import Graph
from ...ir.ops import ObjectLock
from ...ir.ops import Op
from ...ir.states import FrameState
from ...ir.values import Value
from .common import strip_dup
from .factrules import EntryFacts


##


@dc.dataclass(frozen=True, kw_only=True, slots=True)
@dc.class_options(default_repr_fn='short')
class LoopGeometry:
    """Read-only CFG shape of one natural loop and its preheader."""

    graph: Graph
    order: list[Block]
    idom: dict[Block, Block | None]
    where: dict[Value, Block]
    body: set[Block]
    pre: Block
    back_edge_blks: list[Block]
    is_for_iter_loop: bool
    exits_ok: bool

    def is_invariant(self, val: Value) -> bool:
        return val in self.where and self.where[val] not in self.body


@dc.dataclass(frozen=True, kw_only=True, slots=True)
@dc.class_options(default_repr_fn='short')
class LoopMutations:
    """Read-only summary of aliasing, mutation, and clobber barriers inside a loop body."""

    nc_ok: bool
    heap_hoist_ok: bool
    frame_safe_ok: bool
    has_delete_field: bool
    stored_offsets: frozenset[int]
    stored_member_ranges: tuple[tuple[int, int], ...]
    has_dict_mut: bool
    has_list_mut: bool
    has_set_mut: bool
    has_array_mut: bool
    has_call_c: bool
    killed_in_loop: frozenset[Value]
    obj_lock_ok: bool = False
    already_locked_owners: ta.Mapping[Value, bool] = dc.field(default_factory=dict)
    exit_feeding_owners: frozenset[Value] = frozenset()

    def len_mut_ok(self, kind: type | None) -> bool:
        return (
            (kind is list and not self.has_list_mut) or
            (kind is dict and not self.has_dict_mut) or
            (kind is set and not self.has_set_mut) or
            (kind is bytearray and not self.has_call_c) or
            (kind is array.array and not self.has_array_mut)
        )


def invariant_base(geom: LoopGeometry, muts: LoopMutations, val: Value) -> Value | None:
    """Return `val` (or its un-`Dup`ped base) when defined outside `geom.body` and unkilled inside it."""

    if geom.is_invariant(val):
        return val
    base = strip_dup(val)
    if base is not val and geom.is_invariant(base) and base not in muts.killed_in_loop:
        return base
    return None


@dc.dataclass(kw_only=True, slots=True)
@dc.class_options(default_repr_fn='short')
class LoopEntryFacts:
    """Facts proven on entry to a loop preheader, updated incrementally as guards/ops hoist."""

    non_null: set[Value]
    imm_types: dict[Value, type]
    tuple_lens: dict[Value, int]
    guarded_types: dict[Value, tuple[type, int]]
    guarded_vsets: set[Value]
    cond_gt_cands: dict[Value, tuple[type, int]]
    pre_field_lens: dict[tuple[Value, int, type | None], Op]

    @classmethod
    def from_entry_facts(
            cls,
            ef: EntryFacts,
            *,
            cond_gt_cands: dict[Value, tuple[type, int]],
            pre_field_lens: dict[tuple[Value, int, type | None], Op],
    ) -> LoopEntryFacts:
        return cls(
            non_null=ef.non_null,
            imm_types=ef.imm_types,
            tuple_lens=ef.tuple_lens,
            guarded_types=ef.guarded_types,
            guarded_vsets=ef.guarded_vsets,
            cond_gt_cands=cond_gt_cands,
            pre_field_lens=pre_field_lens,
        )


@dc.dataclass(kw_only=True, slots=True)
@dc.class_options(default_repr_fn='short')
class HoistAccumulator:
    """Mutable hoisting output state and cursor accumulated across a single loop scan."""

    entry: FrameState
    made: dict[tuple[ta.Any, ...], Op]
    cur_blk: Block
    used_nc_hoist: bool = False
    changed: bool = False
    repl: dict[Value, Value] = dc.field(default_factory=dict)
    skip_ops: set[Op] = dc.field(default_factory=set)
    skipped_guard_types: set[Value] = dc.field(default_factory=set)
    hoisted_ref_fields: list[tuple[Op, dict[Value, Value]]] = dc.field(default_factory=list)
    cond_array_refs: set[Value] = dc.field(default_factory=set)
    next_lock_slot: int = 0
    obj_locks: dict[Value, ObjectLock] = dc.field(default_factory=dict)
    cur_idx: int = 0
    doms_all_be: bool = False
