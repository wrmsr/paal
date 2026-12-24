"""
Declarative effect records produced by PEA analysis and executed transactionally by `commit.py`.

Keeping analysis side-effect-free on the IR graph lets us:
1. Discard candidates that gain zero benefit (escaping immediately in their own defining block),
2. Run speculative loop-header fixpoint iterations without ever having to roll back partial graph edits, and
3. Audit every graph mutation in one clean commit pass.
"""
import typing as ta

from .....utils import dataclasses as dc
from ....ir.graphs import Block
from ....ir.ops import Op
from ....ir.reps import Rep
from ....ir.states import FrameState
from ....ir.values import Phi
from ....ir.values import Value
from .model import FieldKey
from .model import FieldSlot
from .model import ObjectDesc
from .model import VId


##


@dc.dataclass(slots=True)
class MatRequest:
    """
    Request to materialize virtual object `vid` at a specific program point (before `before_op` or end of `block`).
    """

    vid: VId
    block: Block = dc.field() | dc.field_options(repr_fn='short')
    # None => at end of `block`, before terminator
    before_op: Op | None = dc.field() | dc.field_options(repr_fn='short')
    fields: dict[FieldKey, FieldSlot] = dc.field() | dc.field_options(repr_fn='short')
    state: FrameState | None = dc.field() | dc.field_options(repr_fn='short')
    # Synthetic placeholder Value replaced by the materialized op during commit
    placeholder: Value = dc.field() | dc.field_options(repr_fn='short')
    into_locals: tuple[int, ...] = ()  # If non-empty, store materialized object into these frame locals too
    is_edge_mat: bool = False  # True if inserted on an incoming edge of a CFG merge
    # Target block when `is_edge_mat=True` (for critical-edge splitting!)
    edge_target: Block | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    # Patched snapshot for `state` so no deleted virtual SSA values leak
    mat_snap: SnapshotReq | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    is_nested_mat: bool = False  # True if materialized recursively as a nested field of a parent `MatRequest`


@dc.dataclass(slots=True)
@dc.class_options(default_repr_fn='short')
class SnapshotReq:
    """Request to patch `op.state` (or `block.term.state`) with virtual snapshots (`VirtualRecord`/`VirtualTuple`)."""

    block: Block
    op: Op | None  # None => `block.term`
    # Mapping from virtual SSA value -> (vid, snapshot fields at this point)
    value_snaps: dict[Value, tuple[VId, dict[FieldKey, FieldSlot]]]
    # Pending local snapshots: local_idx -> (vid, snapshot fields, optional live_flag)
    pending_locals: dict[int, tuple[VId, dict[FieldKey, FieldSlot], Value | None]]
    # Nullable SSA value snapshots (`Virtual | Const(None)`): orig_val -> (vid, is_none_bool, snapshot fields)
    nullable_snaps: dict[Value, tuple[VId, Value, dict[FieldKey, FieldSlot]]] = dc.field(default_factory=dict)
    # Nested virtual objects referenced by `value_snaps` / `pending_locals` (vid -> snapshot fields)
    nested_fields: dict[VId, dict[FieldKey, FieldSlot]] = dc.field(default_factory=dict)
    # Escaped/folded SSA value replacements in `op.state` (e.g. deleted alloc op -> materialized placeholder)
    escaped_val_repl: dict[Value, Value] = dc.field(default_factory=dict)
    escaped_val_vids: dict[Value, VId] = dc.field(default_factory=dict)
    # If set, rewind `op.state` to `rewind_state` (for clean pre-init ops inside spliced `__init__`)
    rewind_state: FrameState | None = None
    # Extra owned SSA refs to add to `state.drops` if top-level/same-callee
    extra_drops: list[Value] = dc.field(default_factory=list)
    # Virtual SSA values to strip from `state.drops` (mapped to their owning VId so aborted vids are never stripped!)
    strip_drops: set[Value] = dc.field(default_factory=set)
    strip_drop_vids: dict[Value, VId] = dc.field(default_factory=dict)


@dc.dataclass(slots=True)
class FoldOp:
    """Replace an op with a folded value, scalar load, box, dup, or tuple2 specialized op."""

    block: Block = dc.field() | dc.field_options(repr_fn='short')
    op: Op = dc.field() | dc.field_options(repr_fn='short')
    kind: ta.Literal[
        'replace_val',      # Replace `op` with `val` (Const, Phi, unboxed scalar, etc.) and delete `op`
        'const_bool',       # Replace `op` with `ConstBool(const_val)`
        'const_int',        # Replace `op` with `ConstInt(const_val)`
        'const_ref',        # Replace `op` with `Const(obj=const_val)`
        'load_ref',         # Replace `op` with `val` (const) or `Dup(val)` (non-const REF)
        'load_scalar_box',  # `LoadField` of scalar `val`: unbox gets `val`, boxed uses get `Box*(val)`
        'nested_alias',     # Read of nested virtual field: `delete` if inner active, else `load_ref`/`replace_val`
        'delete',           # Delete `op` (e.g. folded `GuardType`, `StoreField`, `Close` of virtual)
        'store_none',       # Replace `StoreLocal`/`SwapLocal` of a NullableEntry with `StoreLocal idx Const(None)`
        'strip_release',    # Remove `strip_args` from `Release.args` (delete if empty)
        'release_dtors',    # Replace `Release(vid)` / `Close(vid)` with `Release`/`Close` of non-nofin captured fields
        'guard_cls_ver',    # Replace `GuardType` with `GuardClassVersion` (when version differs from alloc)
        'guard_not_none',   # Replace `GuardType` on a `NullableEntry` with `branch is_none b_leave b_ok`
        'checked_member',   # Replace checked `StoreMember` with explicit range check + Leave
        'tuple2_eq',        # Rewrite `TupleEqual` on virtual 2-tuple -> `Tuple2Eq`
        'tuple2_cmp',       # Rewrite `TupleCompare` on virtual 2-tuple(s) -> `TupleCompare(left_n/right_n)`
        'tuple2_dict',      # Rewrite `DictGet`/`DictItem`/`Contains` on virtual 2-tuple -> `DictLookupTuple2`
        'tuple_contains',   # Rewrite `Contains` on small virtual tuple (len <= 4) -> short-circuit IsSame+PolyEq chain
        'materialize_local',  # Emit `MaterializeLocal` for a pending virtual local
    ]
    vid: VId | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    val: Value | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    const_val: ta.Any = dc.field(default=None) | dc.field_options(repr_fn='short')
    strip_args: set[Value] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    strip_arg_vids: dict[Value, VId] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    extra: ta.Any = dc.field(default=None) | dc.field_options(repr_fn='short')


@dc.dataclass(slots=True)
class SyntheticPhi:
    """
    A `Phi` synthesized during analysis (for diamond field merges, nullable tags, or loop-header fields).
    During analysis it acts as a placeholder `Value`; during commit it becomes a real `Phi` on `block`
    (with critical edges split automatically).
    """

    block: Block = dc.field() | dc.field_options(repr_fn='short')
    rep: Rep
    type: type | None = dc.field() | dc.field_options(repr_fn='or_none')
    # (pred_block, value_from_pred)
    incoming: list[tuple[Block, Value]] = dc.field() | dc.field_options(repr_fn='short')
    placeholder: Value = dc.field() | dc.field_options(repr_fn='short')
    # Owning virtual object (so we skip emitting if `vid` is dropped!)
    vid: VId | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    is_loop_phi: bool = False
    resolved: Phi | None = dc.field(default=None) | dc.field_options(repr_fn='short')


@dc.dataclass(slots=True)
class ResumedCut:
    """
    Redirect a cold spliced-call/ctor `Resumed` block `p_cold` at a 2-pred merge `b_join` so `p_cold` leaves
    directly instead of forcing hot-path materialization of `vid`.
    """

    vid: VId
    mode: ta.Literal['cut', 'join_leave', 'join_leave_after_release', 'is_none_branch', 'sink_tuple_unpack']
    b_join: Block = dc.field() | dc.field_options(repr_fn='short')
    hot_idx: int
    p_cold: Block = dc.field() | dc.field_options(repr_fn='short')
    join_phi: Phi | None = dc.field() | dc.field_options(repr_fn='short')
    cut_idx: int
    leave_op: Op | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    prefix_ops: tuple[Op, ...] = dc.field(default=()) | dc.field_options(repr_fn='short')
    extra: ta.Any = dc.field(default=None) | dc.field_options(repr_fn='short')
    # All virtuals relying on this cut (active iff any vid in `vids` remains active; falls back to `(vid,)`).
    vids: tuple[VId, ...] = ()


@dc.dataclass(slots=True)
class LocalExitMat:
    """Materialize virtual object `vid` into frame local `local_idx` before exiting block `block`."""

    vid: VId
    block: Block = dc.field() | dc.field_options(repr_fn='short')
    local_idx: int
    fields: dict[FieldKey, FieldSlot] = dc.field() | dc.field_options(repr_fn='short')
    live_flag: Value | None = dc.field(default=None) | dc.field_options(repr_fn='short')


@dc.dataclass(slots=True)
@dc.class_options(default_repr_fn='short')
class PeaPlan:
    """Complete analysis output passed to `commit.py`."""

    descs: dict[VId, ObjectDesc] = dc.field(default_factory=dict)
    # VIds that are profitable to commit (either eliminated on >=1 path or folded meaningful ops)
    active_vids: set[VId] = dc.field(default_factory=set)
    # VIds that were completely dropped (escaped immediately with zero win)
    aborted_vids: set[VId] = dc.field(default_factory=set)
    # VIds rejected on their own merits before cascaded abort propagation
    root_aborted_vids: set[VId] = dc.field(default_factory=set)
    # Synthetic Phis created by analysis
    synth_phis: list[SyntheticPhi] = dc.field(default_factory=list)
    # Materialization sites
    mat_requests: list[MatRequest] = dc.field(default_factory=list)
    # Op-level folds / deletes / rewrites
    folds: list[FoldOp] = dc.field(default_factory=list)
    # Cold FrameState snapshot patches
    snapshots: list[SnapshotReq] = dc.field(default_factory=list)
    # Resumed-block cuts
    resumed_cuts: list[ResumedCut] = dc.field(default_factory=list)
    # Live-local exit materializations
    local_exit_mats: list[LocalExitMat] = dc.field(default_factory=list)
    # Per-VId owned REF fields that need Dup at capture + Close/Release on virtual death or overwrite
    field_captures: list[tuple[VId, Block, Op, Value, Value]] = dc.field(default_factory=list)
    # Explicit virtual-death releases: (vid, block, before_op_or_None, owned_val, quiet_hint)
    field_releases: list[tuple[VId, Block, Op | None, Value, bool]] = dc.field(default_factory=list)
    # Unwrapped BoxInt/BoxFloat/BoxBool ops whose boxing may become dead
    unwrapped_boxes: dict[VId, list[tuple[Block, Op]]] = dc.field(default_factory=dict)
    # `load_scalar_box` ops whose ref was stolen by an active virtual object (must close if Box* survives)
    stolen_scalar_box_loads: set[Op] = dc.field(default_factory=set)
    # Operand rewrites when an op/term/phi consumes an escaped/folded virtual value
    op_arg_rewrites: list[tuple[VId | None, Op, int, Value]] = dc.field(default_factory=list)
    term_val_rewrites: list[tuple[VId | None, Block, Value, bool | None]] = dc.field(default_factory=list)
    phi_inc_rewrites: list[tuple[VId, Phi, Block, Value, bool]] = dc.field(default_factory=list)
    # Original IR Phis completely replaced by virtual aliases or NullableEntry
    dead_ir_phis: list[tuple[VId, Block, Phi]] = dc.field(default_factory=list)
    # Map synthetic placeholder Value -> origin (SyntheticPhi or MatRequest)
    placeholders: dict[Value, SyntheticPhi | MatRequest] = dc.field(default_factory=dict)
