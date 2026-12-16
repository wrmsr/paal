"""
Typed, composable abstract-interpretation stepping rules for PEA (`_Stepper._step_op`).

Replaces the 50+ `isinstance(op, ...)` dispatch waterfall across `_step_op`, `_try_fold_query_or_guard`,
`_try_fold_read`, `_try_fold_write`, and `_try_fold_tuple2_consumer` with Layer 2C `RuleBuilder` rules grouped into
`allocs`, `lifecycle`, `locals`, `guards`, `reads`, `writes`, and `tuple2`, compiled to a single O(1) lock-free
`frozendict` dispatch table. Completely injector-oblivious: `_Stepper` / `analyze_graph` accepts any custom `RuleSet`
or `CompiledMatcher`.
"""
import enum
import typing as ta

from .....utils import check
from .....utils.cached import locked_cached_nullary
from ....ir.graphs import Block
from ....ir.ops import AllocInstance
from ....ir.ops import BoolOf
from ....ir.ops import BoxBool
from ....ir.ops import BoxFloat
from ....ir.ops import BoxInt
from ....ir.ops import BuildDict
from ....ir.ops import BuildEmptyDict
from ....ir.ops import BuildList
from ....ir.ops import BuildTuple
from ....ir.ops import CallC
from ....ir.ops import CallRecord
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import ConstInt
from ....ir.ops import Contains
from ....ir.ops import DictGet
from ....ir.ops import DictItem
from ....ir.ops import DictPop
from ....ir.ops import Dup
from ....ir.ops import GuardEmptyDict
from ....ir.ops import GuardListOrTuple
from ....ir.ops import GuardNoDict
from ....ir.ops import GuardNonNull
from ....ir.ops import GuardTupleLen
from ....ir.ops import GuardType
from ....ir.ops import GuardUnshadowed
from ....ir.ops import IsInstance
from ....ir.ops import IsInstanceKnown
from ....ir.ops import IsNone
from ....ir.ops import IsSame
from ....ir.ops import Item
from ....ir.ops import Length
from ....ir.ops import ListAppend
from ....ir.ops import ListExtend
from ....ir.ops import ListToTuple
from ....ir.ops import LoadField
from ....ir.ops import LoadLocal
from ....ir.ops import LoadMember
from ....ir.ops import LoadTupleItem
from ....ir.ops import MaterializeLocal
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import Resumed
from ....ir.ops import StoreDictItem
from ....ir.ops import StoreField
from ....ir.ops import StoreListInt
from ....ir.ops import StoreLocal
from ....ir.ops import StoreMember
from ....ir.ops import SwapLocal
from ....ir.ops import Truth
from ....ir.ops import TupleCompare
from ....ir.ops import TupleEqual
from ....ir.ops import TupleItem
from ....ir.ops import TypeOf
from ....ir.ops import UnboxFloat
from ....ir.ops import UnboxInt
from ....ir.ops import UnboxNumber
from ....ir.ops import UnpackList
from ....ir.optraits import VIRTUAL_OP_SET
from ....ir.reps import Rep
from ....ir.values import Value
from ....lifting.tracking import IMMUTABLE_TYPES
from ....lifting.tracking import NO_FINALIZER
from ....matching import CompiledMatcher
from ....matching import RuleBuilder
from ....matching import RuleSet
from ....matching import compile_matcher
from ..common import MEMBER_INT_BOUNDS
from ..common import extract_tuple_index
from .effects import FoldOp
from .model import MAX_VIRTUAL_DICT_ITEMS
from .model import MAX_VIRTUAL_LIST_LEN
from .model import AllocDesc
from .model import DictDesc
from .model import FieldKey
from .model import FieldSlot
from .model import ListDesc
from .model import LocalBinding
from .model import ObjectDesc
from .model import ObjState
from .model import RecordDesc
from .model import TupleDesc
from .model import VId
from .model import VirtualState
from .model import canon_dict_key
from .model import make_desc


if ta.TYPE_CHECKING:
    from .analysis import _Analyzer
    from .stepping import _Stepper


##


MAX_CANDIDATES: int = 128


class PeaStepAction(enum.Enum):
    HANDLED = 'handled'


HANDLED: ta.Literal[PeaStepAction.HANDLED] = PeaStepAction.HANDLED

PeaStepResult: ta.TypeAlias = ta.Literal[PeaStepAction.HANDLED]


@ta.final
class PeaStepCtx:
    """Mutable per-block context updated once per block and passed into compiled PEA stepping rules."""

    __slots__ = ('stepper', 'analyzer', 'blk', 'st')

    def __init__(
            self,
            stepper: _Stepper,
            analyzer: _Analyzer,
            blk: Block,
            st: VirtualState,
    ) -> None:
        super().__init__()

        self.stepper = stepper
        self.analyzer = analyzer
        self.blk = blk
        self.st = st


def is_const_none(v: Value) -> bool:
    return type(v) is Const and v.obj is None


def _const_int_val(v: Value) -> int | None:
    if type(v) is ConstInt:
        return v.value
    if type(v) is Const and isinstance(v.obj, int):
        return int(v.obj)
    return None


def _cls_always_truthy(cls: type) -> bool:
    return (
        '__bool__' not in cls.__dict__ and
        '__len__' not in cls.__dict__ and
        all(
            '__bool__' not in b.__dict__ and
            '__len__' not in b.__dict__
            for b in cls.__mro__
            if b is not object
        )
    )


def _note_post_capture_nofin(ctx: PeaStepCtx, op: Op) -> None:
    """
    Post-capture immutable no-finalizer proof: if `GuardType(v, cls)` (immutable & no-finalizer) or a non-nullable
    scalar unbox runs on a captured field along an unconditional path from `alloc_block` while `cvid` is still
    virtual, any mismatch deopts before `cvid` dies (materializing `cvid` intact), so the captured ref cannot trigger
    an out-of-order `__del__`.
    """

    g_arg = op.args[0]
    while type(g_arg) is Dup:
        g_arg = g_arg.args[0]

    st = ctx.st
    a = ctx.analyzer
    g_orig = st.read_origin.get(g_arg, g_arg)
    if g_orig not in a.dtor_cap_owners:
        return

    for cvid in a.dtor_cap_owners[g_orig]:
        c_ost = st.objects.get(cvid)
        if (
                c_ost is not None and
                c_ost.kind == 'virtual' and
                not a.vid_dtor_rel_blocks.get(cvid) and
                ctx.stepper._is_uncond_from_alloc(a.descs[cvid].alloc_block, ctx.blk)  # noqa: SLF001
        ):
            a.vid_proven_nofin_caps.setdefault(cvid, set()).add(g_orig)


def _finish_alloc(
        ctx: PeaStepCtx,
        op: Op,
        vid: VId,
        desc: ObjectDesc,
        fields: dict[FieldKey, FieldSlot],
) -> PeaStepResult:
    st = ctx.st
    a = ctx.analyzer
    st.objects[vid] = ObjState(
        vid=vid,
        desc=desc,
        kind='virtual',
        fields=fields,
        init_rewind_clean=(isinstance(desc, AllocDesc) and op.state is not None),
        live_refs={op},
    )
    st.aliases[op] = vid
    a.escaped_at_def_only.setdefault(vid, False)
    # Patch `op.state` if any OTHER virtual object is live in `op.state`.
    ctx.stepper._record_state_snapshot(ctx.blk, op, st, exclude_vid=vid)  # noqa: SLF001
    return HANDLED


def _emit_dict_default_fold(
        ctx: PeaStepCtx,
        op: Op,
        vid: VId,
        dflt: Value,
) -> PeaStepResult | None:
    """Fold a definite-miss `DictGet` / `DictPop(..., default)` returning `dflt`."""

    blk = ctx.blk
    st = ctx.st
    a = ctx.analyzer

    if dflt in st.aliases:
        d_vid = st.aliases[dflt]
        d_ost = st.objects.get(d_vid)
        if d_ost is not None and d_ost.kind in ('virtual', 'half_virtual'):
            st.aliases[op] = d_vid
            a.block_folds[blk].append(FoldOp(
                block=blk, op=op, kind='nested_alias', vid=vid, val=dflt, extra=(d_vid, False),
            ))
            a.folded_vids.add(vid)
            return HANDLED

        if d_ost is not None and d_ost.mat_val is not None:
            a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='load_ref', vid=vid, val=d_ost.mat_val))
            a.folded_vids.add(vid)
            return HANDLED

        return None

    if dflt in st.nullables:
        return None

    if dflt in st.unboxed_loads:
        raw_d, d_vid = st.unboxed_loads[dflt]
        if d_vid != vid:
            a.coupled_vids.append((vid, (d_vid,)))
        st.unboxed_loads[op] = (raw_d, vid)
        a.block_folds[blk].append(
            FoldOp(block=blk, op=op, kind='load_scalar_box', vid=vid, val=raw_d, extra=False),
        )
        a.folded_vids.add(vid)
        return HANDLED

    if isinstance(dflt, (BoxInt, BoxFloat, BoxBool)):
        raw_d = dflt.args[0]
        a.unwrapped_boxes.setdefault(vid, []).append((blk, dflt))
        st.unboxed_loads[op] = (raw_d, vid)
        a.block_folds[blk].append(
            FoldOp(block=blk, op=op, kind='load_scalar_box', vid=vid, val=raw_d, extra=False),
        )
        a.folded_vids.add(vid)
        return HANDLED

    st.read_origin[op] = st.read_origin.get(dflt, dflt)
    a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='load_ref', vid=vid, val=dflt))
    a.folded_vids.add(vid)
    return HANDLED


def _get_virtual_for_write(
        ctx: PeaStepCtx,
        op: Op,
) -> tuple[VId, ObjState] | PeaStepResult | None:
    """
    Look up the virtual receiver at `op.args[0]` for a mutating op.

    If the receiver is `half_virtual`, triggers `_escape_at_op` and returns `HANDLED` so the analyzer re-runs with
    pre-merge materialization. Returns `None` if `op.args[0]` is not an active virtual object.
    """

    st = ctx.st
    if not op.args or op.args[0] not in st.aliases:
        return None

    vid = st.aliases[op.args[0]]
    ost = st.objects.get(vid)
    if ost is None or ost.fields is None:
        return None

    if ost.kind == 'half_virtual':
        ctx.stepper._escape_at_op(vid, ctx.blk, op, st)  # noqa: SLF001
        return HANDLED

    if ost.kind != 'virtual':
        return None

    return vid, ost


def _slot_ref(s: FieldSlot) -> Value | None:
    if s.val.rep is Rep.REF:
        return s.val
    if s.boxed_from is not None and s.boxed_from.rep is Rep.REF:
        return s.boxed_from
    return None


def _get_t2(st: VirtualState, v: Value) -> tuple[VId, Value, Value] | None:
    if v not in st.aliases:
        return None

    vid = st.aliases[v]
    ost = st.objects.get(vid)
    if (
            ost is None or
            ost.kind not in ('virtual', 'half_virtual') or
            not isinstance(ost.desc, TupleDesc) or
            ost.desc.size != 2 or
            ost.fields is None
    ):
        return None

    s0 = ost.fields.get(('t', 0))
    s1 = ost.fields.get(('t', 1))
    if s0 is None or s1 is None or s0.vid is not None or s1.vid is not None:
        return None

    r0 = _slot_ref(s0)
    r1 = _slot_ref(s1)
    if r0 is None or r1 is None:
        return None

    return vid, r0, r1


# 1. Allocation-site rules


_allocs = RuleBuilder[PeaStepCtx, PeaStepResult](name='pea_allocs')


@_allocs.on(group='allocs')
def _step_alloc_instance(ctx: PeaStepCtx, op: AllocInstance) -> PeaStepResult | None:
    a = ctx.analyzer
    if op in a.skip_allocs or a.next_vid >= MAX_CANDIDATES:
        return None

    desc = make_desc(ctx.blk, op)
    if desc is None:
        return None

    vid = a.alloc_vid(desc, op)
    if vid in a.never_virtual_vids:
        return None

    return _finish_alloc(ctx, op, vid, desc, {})


@_allocs.on(group='allocs')
def _step_alloc_record(ctx: PeaStepCtx, op: CallRecord) -> PeaStepResult | None:
    a = ctx.analyzer
    if op in a.skip_allocs or a.next_vid >= MAX_CANDIDATES:
        return None

    desc = make_desc(ctx.blk, op)
    if desc is None:
        return None

    vid = a.alloc_vid(desc, op)
    if vid in a.never_virtual_vids:
        return None

    fields: dict[FieldKey, FieldSlot] = {}
    for k, arg in enumerate(op.args[2:]):
        slot = ctx.stepper._capture_ref_slot(vid, ctx.blk, op, arg, ctx.st, stolen=False)  # noqa: SLF001
        if slot is None:
            a.never_virtual_vids.add(vid)
            return None
        fields[('r', k)] = slot

    return _finish_alloc(ctx, op, vid, desc, fields)


@_allocs.on(group='allocs')
def _step_alloc_tuple(ctx: PeaStepCtx, op: BuildTuple) -> PeaStepResult | None:
    a = ctx.analyzer
    if op in a.skip_allocs or a.next_vid >= MAX_CANDIDATES:
        return None

    desc = make_desc(ctx.blk, op)
    if desc is None:
        return None

    vid = a.alloc_vid(desc, op)
    if vid in a.never_virtual_vids:
        return None

    fields: dict[FieldKey, FieldSlot] = {}
    for k, (arg, own) in enumerate(zip(op.args, op.owned)):
        slot = ctx.stepper._capture_ref_slot(vid, ctx.blk, op, arg, ctx.st, stolen=own)  # noqa: SLF001
        if slot is None:
            a.never_virtual_vids.add(vid)
            return None
        fields[('t', k)] = slot

    return _finish_alloc(ctx, op, vid, desc, fields)


@_allocs.on(group='allocs')
def _step_alloc_list(ctx: PeaStepCtx, op: BuildList) -> PeaStepResult | None:
    a = ctx.analyzer
    if op in a.skip_allocs or a.next_vid >= MAX_CANDIDATES:
        return None

    desc = make_desc(ctx.blk, op)
    if desc is None:
        return None

    vid = a.alloc_vid(desc, op)
    if vid in a.never_virtual_vids:
        return None

    fields: dict[FieldKey, FieldSlot] = {}
    for k, (arg, own) in enumerate(zip(op.args, op.owned)):
        slot = ctx.stepper._capture_ref_slot(vid, ctx.blk, op, arg, ctx.st, stolen=own)  # noqa: SLF001
        if slot is None:
            a.never_virtual_vids.add(vid)
            return None
        fields[('l', k)] = slot

    return _finish_alloc(ctx, op, vid, desc, fields)


@_allocs.on(group='allocs')
def _step_alloc_empty_dict(ctx: PeaStepCtx, op: BuildEmptyDict) -> PeaStepResult | None:
    a = ctx.analyzer
    if op in a.skip_allocs or a.next_vid >= MAX_CANDIDATES:
        return None

    desc = make_desc(ctx.blk, op)
    if desc is None:
        return None

    vid = a.alloc_vid(desc, op)
    if vid in a.never_virtual_vids:
        return None

    return _finish_alloc(ctx, op, vid, desc, {})


@_allocs.on(group='allocs')
def _step_alloc_dict(ctx: PeaStepCtx, op: BuildDict) -> PeaStepResult | None:
    a = ctx.analyzer
    if op in a.skip_allocs or a.next_vid >= MAX_CANDIDATES:
        return None

    desc = make_desc(ctx.blk, op)
    if desc is None:
        return None

    vid = a.alloc_vid(desc, op)
    if vid in a.never_virtual_vids:
        return None

    fields: dict[FieldKey, FieldSlot] = {}
    n_pairs = len(op.args) // 2
    for k_i in range(n_pairs):
        k_val = op.args[2 * k_i]
        v_val = op.args[2 * k_i + 1]
        v_own = op.owned[2 * k_i + 1]
        ck = canon_dict_key(k_val)
        if ck is None:
            a.never_virtual_vids.add(vid)
            return None

        fk_d: FieldKey = ('d', ck)
        orig_key_meta = fields[fk_d].meta if fk_d in fields else k_val
        # Duplicate key in a dict literal overwriting a non-nofin value -> bail to preserve `__del__`.
        if (
                fk_d in fields and
                vid in a.vid_dtor_caps and
                fields[fk_d].val in a.vid_dtor_caps[vid]
        ):
            a.never_virtual_vids.add(vid)
            return None

        slot = ctx.stepper._capture_ref_slot(  # noqa: SLF001
            vid, ctx.blk, op, v_val, ctx.st, stolen=v_own, meta=orig_key_meta,
        )
        if slot is None:
            a.never_virtual_vids.add(vid)
            return None
        fields[fk_d] = slot

    return _finish_alloc(ctx, op, vid, desc, fields)


# 2. Lifecycle, scalar unbox, Dup, Close, and Release rules


_lifecycle = RuleBuilder[PeaStepCtx, PeaStepResult](name='pea_lifecycle')


@_lifecycle.on(group='lifecycle')
def _step_resumed(ctx: PeaStepCtx, op: Resumed) -> PeaStepResult | None:
    a = ctx.analyzer
    blk = ctx.blk
    a.resumed_blocks.add(blk)
    for vid_r, ost_r in ctx.st.objects.items():
        if ost_r.kind in ('virtual', 'half_virtual'):
            a.vid_at_resumed.add((blk, vid_r))
    return None


@_lifecycle.on(group='lifecycle')
def _step_unbox_scalar(
        ctx: PeaStepCtx,
        op: UnboxInt | UnboxFloat | UnboxNumber | BoolOf,
) -> PeaStepResult | None:
    st = ctx.st
    arg0 = op.args[0]
    if arg0 in st.unboxed_loads:
        raw, u_vid = st.unboxed_loads[arg0]
        if (
                (type(op) is UnboxInt and raw.rep is Rep.INT) or
                (type(op) in (UnboxFloat, UnboxNumber) and raw.rep is Rep.FLOAT) or
                (type(op) is BoolOf and raw.rep is Rep.BOOL)
        ):
            ctx.analyzer.block_folds[ctx.blk].append(
                FoldOp(block=ctx.blk, op=op, kind='replace_val', vid=u_vid, val=raw),
            )
            st.folded_vals[op] = (raw, u_vid)
            return HANDLED

    if ctx.analyzer.dtor_cap_owners and not (isinstance(op, (UnboxInt, UnboxFloat)) and op.maybe_null):
        _note_post_capture_nofin(ctx, op)

    return None


@_lifecycle.on(group='lifecycle')
def _step_dup(ctx: PeaStepCtx, op: Dup) -> PeaStepResult | None:
    st = ctx.st
    blk = ctx.blk
    a = ctx.analyzer
    src = op.args[0]

    if src in st.aliases:
        vid = st.aliases[src]
        ost = st.objects.get(vid)
        if ost is not None and ost.kind in ('virtual', 'half_virtual'):
            st.aliases[op] = vid
            ost.live_refs.add(op)
            a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
            a.folded_vids.add(vid)
            return HANDLED

    elif src in st.nullables:
        st.nullables[op] = st.nullables[src]
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=st.nullables[src].vid))
        return HANDLED

    return None


@_lifecycle.on(group='lifecycle')
def _step_close(ctx: PeaStepCtx, op: Close) -> PeaStepResult | None:
    st = ctx.st
    blk = ctx.blk
    a = ctx.analyzer
    arg = op.args[0]

    if arg in st.null_markers:
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=st.null_markers[arg]))
        return HANDLED

    if arg in st.aliases:
        vid = st.aliases[arg]
        ost = st.objects.get(vid)
        if ost is not None and ost.kind in ('virtual', 'half_virtual'):
            ost.live_refs.discard(arg)
            dtor_caps = a.vid_dtor_caps.get(vid)
            if (
                    dtor_caps and
                    ost.kind == 'virtual' and
                    a.doms(ost.desc.alloc_block, blk) and
                    a.block_loops.get(blk, set()) == a.block_loops.get(ost.desc.alloc_block, set()) and
                    blk not in a.vid_dtor_rel_blocks.get(vid, ())
            ):
                a.vid_dtor_rel_blocks.setdefault(vid, set()).add(blk)
                a.block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='release_dtors', vid=vid, extra=list(dtor_caps)),
                )
            else:
                a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
            a.folded_vids.add(vid)
            return HANDLED

    if arg in st.nullables:
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=st.nullables[arg].vid))
        return HANDLED

    return None


@_lifecycle.on(group='lifecycle')
def _step_release(ctx: PeaStepCtx, op: Release) -> PeaStepResult | None:
    if op.observed:
        return None

    st = ctx.st
    blk = ctx.blk
    a = ctx.analyzer

    strip: set[Value] = set()
    strip_vids: dict[Value, VId] = {}
    for arg in op.args:
        if arg in st.null_markers:
            nm_vid = st.null_markers[arg]
            strip.add(arg)
            strip_vids[arg] = nm_vid

        elif arg in st.aliases:
            vid = st.aliases[arg]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                strip.add(arg)
                strip_vids[arg] = vid
                a.folded_vids.add(vid)

        elif arg in st.nullables:
            nvid = st.nullables[arg].vid
            strip.add(arg)
            strip_vids[arg] = nvid
            a.folded_vids.add(nvid)

    if not strip:
        return None

    # Only `op.args[0]` is released on the hot path (`op.args[1:]` are only closed on a cold leave).
    if op.args and op.args[0] in strip_vids and op.args[0] not in st.null_markers:
        pvid = strip_vids[op.args[0]]
        post = st.objects.get(pvid)
        if post is not None and post.kind in ('virtual', 'half_virtual'):
            post.live_refs.discard(op.args[0])

        dtor_caps = a.vid_dtor_caps.get(pvid)
        still_live_in_state = (
            op.state is not None and
            any(st.aliases.get(sv) == pvid for sv in op.state.values())
        )
        if (
                dtor_caps and
                post is not None and
                post.kind == 'virtual' and
                not still_live_in_state and
                a.doms(post.desc.alloc_block, blk) and
                a.block_loops.get(blk, set()) == a.block_loops.get(post.desc.alloc_block, set()) and
                blk not in a.vid_dtor_rel_blocks.get(pvid, ())
        ):
            a.vid_dtor_rel_blocks.setdefault(pvid, set()).add(blk)
            ctx.stepper._record_state_snapshot(blk, op, st, exclude_vid=pvid)  # noqa: SLF001
            a.block_folds[blk].append(
                FoldOp(
                    block=blk,
                    op=op,
                    kind='release_dtors',
                    vid=pvid,
                    strip_args=strip,
                    strip_arg_vids=strip_vids,
                    extra=list(dtor_caps),
                ),
            )
            return HANDLED

    ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
    a.block_folds[blk].append(
        FoldOp(block=blk, op=op, kind='strip_release', strip_args=strip, strip_arg_vids=strip_vids),
    )
    return HANDLED


# 3. Frame local rules


_locals = RuleBuilder[PeaStepCtx, PeaStepResult](name='pea_locals')


@_locals.on(group='locals')
def _step_load_local(ctx: PeaStepCtx, op: LoadLocal) -> PeaStepResult | None:
    a = ctx.analyzer
    if op.state is not None or a.has_local_touch_generic:
        return None

    st = ctx.st
    blk = ctx.blk
    lb = st.locals_.get(op.index)
    if lb is None:
        return None

    if lb.vid is not None:
        ost = st.objects.get(lb.vid)
        if ost is not None and ost.kind in ('virtual', 'half_virtual'):
            st.aliases[op] = lb.vid
            a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=lb.vid))
            a.folded_vids.add(lb.vid)
            return HANDLED

    elif lb.nullable is not None:
        st.nullables[op] = lb.nullable
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=lb.nullable.vid))
        return HANDLED

    return None


@_locals.on(group='locals')
def _step_store_or_swap_local(ctx: PeaStepCtx, op: StoreLocal | SwapLocal) -> PeaStepResult:
    st = ctx.st
    blk = ctx.blk
    a = ctx.analyzer
    idx = op.index
    val = op.args[0]

    if not a.has_local_touch_generic:
        # Case A: storing a virtual object into a fresh (non-real-holding) local
        if val in st.aliases:
            vid = st.aliases[val]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind == 'virtual' and idx not in st.slot_has_real:
                ost.live_refs.discard(val)
                prev_lb = st.locals_.get(idx)
                if type(op) is SwapLocal and prev_lb is not None and prev_lb.vid is not None:
                    st.aliases[op] = prev_lb.vid
                    prev_ost = st.objects.get(prev_lb.vid)
                    if prev_ost is not None and prev_ost.kind in ('virtual', 'half_virtual'):
                        prev_ost.live_refs.add(op)
                elif type(op) is SwapLocal:
                    # Slot was guaranteed NULL (fresh local) -> `SwapLocal` returned NULL.
                    st.null_markers[op] = vid
                st.locals_[idx] = LocalBinding(vid=vid, store_op=op)
                a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                a.folded_vids.add(vid)
                return HANDLED

        # Case B: storing a `NullableEntry` into a fresh local
        elif val in st.nullables and idx not in st.slot_has_real:
            entry = st.nullables[val]
            st.locals_[idx] = LocalBinding(nullable=entry, store_op=op)
            if type(op) is SwapLocal:
                st.nullables[op] = entry
            a.block_folds[blk].append(
                FoldOp(block=blk, op=op, kind='store_none', vid=entry.vid, val=entry.none_val, extra=idx),
            )
            return HANDLED

    # Non-virtual store (or local already holds a real object) -> clear virtual binding of `idx`.
    if val in st.aliases:
        vid = st.aliases[val]
        ost = st.objects.get(vid)
        if ost is not None and ost.kind in ('virtual', 'half_virtual'):
            ctx.stepper._escape_at_op(vid, blk, op, st)  # noqa: SLF001
            ost = st.objects.get(vid)
        if ost is not None and ost.kind == 'escaped' and ost.mat_val is not None:
            a.block_arg_rewrites[blk].append((vid, op, 0, ost.mat_val))
    elif val in st.nullables:
        a.never_virtual_vids.add(st.nullables[val].vid)

    st.locals_.pop(idx, None)
    st.slot_has_real.add(idx)
    ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
    return HANDLED


@_locals.on(group='locals')
def _step_materialize_local(ctx: PeaStepCtx, op: MaterializeLocal) -> PeaStepResult:
    st = ctx.st
    st.locals_.pop(op.index, None)
    st.slot_has_real.add(op.index)
    ctx.stepper._record_state_snapshot(ctx.blk, op, st)  # noqa: SLF001
    return HANDLED


# 4. Guards and query folding rules


_guards = RuleBuilder[PeaStepCtx, PeaStepResult](name='pea_guards')


@_guards.on(group='guards')
def _step_guard_type(ctx: PeaStepCtx, op: GuardType) -> PeaStepResult | None:
    if ctx.analyzer.dtor_cap_owners and op.cls in IMMUTABLE_TYPES and op.cls in NO_FINALIZER:
        _note_post_capture_nofin(ctx, op)

    st = ctx.st
    blk = ctx.blk
    a = ctx.analyzer
    arg0 = op.args[0]

    if arg0 in st.aliases:
        vid = st.aliases[arg0]
        ost = st.objects.get(vid)
        if ost is not None and ost.kind in ('virtual', 'half_virtual'):
            desc = ost.desc
            if desc.cls is op.cls:
                if not op.version or op.version == desc.version or desc.cls in (tuple, list, dict):
                    a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                else:
                    ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
                    a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='guard_cls_ver', vid=vid))
                a.folded_vids.add(vid)
                return HANDLED
            return None

    if arg0 in st.nullables and op.state is not None:
        entry = st.nullables[arg0]
        ost = st.objects.get(entry.vid)
        if (
                ost is not None and
                ost.kind == 'virtual' and
                ost.desc.cls is op.cls and
                op.cls is not type(None) and
                (not op.version or op.version == ost.desc.version or op.cls in (tuple, list, dict))
        ):
            ctx.stepper._record_state_snapshot(blk, op, st, exclude_vid=entry.vid)  # noqa: SLF001
            a.block_folds[blk].append(FoldOp(
                block=blk,
                op=op,
                kind='guard_not_none',
                vid=entry.vid,
                val=entry.is_none,
                extra=entry.none_val,
            ))
            # Narrow `arg0` to non-null virtual `entry.vid` for the remainder of `blk`.
            del st.nullables[arg0]
            st.aliases[arg0] = entry.vid
            for li_n, lb_n in list(st.locals_.items()):
                if lb_n.nullable is entry:
                    st.locals_[li_n] = LocalBinding(vid=entry.vid, live_flag=None)
            a.folded_vids.add(entry.vid)
            return HANDLED

    return None


@_guards.on(group='guards')
def _step_guard_non_null(ctx: PeaStepCtx, op: GuardNonNull) -> PeaStepResult | None:
    st = ctx.st
    if op.args[0] in st.aliases:
        vid = st.aliases[op.args[0]]
        ost = st.objects.get(vid)
        if ost is not None and ost.kind in ('virtual', 'half_virtual'):
            ctx.analyzer.block_folds[ctx.blk].append(FoldOp(block=ctx.blk, op=op, kind='delete', vid=vid))
            ctx.analyzer.folded_vids.add(vid)
            return HANDLED
    return None


@_guards.on(group='guards')
def _step_guard_no_dict(ctx: PeaStepCtx, op: GuardNoDict) -> PeaStepResult | None:
    st = ctx.st
    if op.args[0] in st.aliases:
        vid = st.aliases[op.args[0]]
        ost = st.objects.get(vid)
        if (
                ost is not None and
                ost.kind in ('virtual', 'half_virtual') and
                (ost.desc.cls.__dictoffset__ == 0 or isinstance(ost.desc, RecordDesc))
        ):
            ctx.analyzer.block_folds[ctx.blk].append(FoldOp(block=ctx.blk, op=op, kind='delete', vid=vid))
            ctx.analyzer.folded_vids.add(vid)
            return HANDLED
    return None


@_guards.on(group='guards')
def _step_guard_unshadowed(ctx: PeaStepCtx, op: GuardUnshadowed) -> PeaStepResult | None:
    st = ctx.st
    if op.args[0] in st.aliases:
        vid = st.aliases[op.args[0]]
        ost = st.objects.get(vid)
        if ost is not None and ost.kind in ('virtual', 'half_virtual') and op.cls is ost.desc.cls and op.attr:
            if (
                    (isinstance(ost.desc, RecordDesc) and op.attr not in ost.desc.ctor.field_names) or
                    (isinstance(ost.desc, AllocDesc) and ost.desc.cls.__dictoffset__ == 0)
            ):
                ctx.analyzer.block_folds[ctx.blk].append(FoldOp(block=ctx.blk, op=op, kind='delete', vid=vid))
                ctx.analyzer.folded_vids.add(vid)
                return HANDLED
    return None


@_guards.on(group='guards')
def _step_guard_tuple_len(ctx: PeaStepCtx, op: GuardTupleLen) -> PeaStepResult | None:
    st = ctx.st
    if op.args[0] in st.aliases:
        vid = st.aliases[op.args[0]]
        ost = st.objects.get(vid)
        if (
                ost is not None and
                ost.kind in ('virtual', 'half_virtual') and
                isinstance(ost.desc, TupleDesc) and
                op.size == ost.desc.size
        ):
            ctx.analyzer.block_folds[ctx.blk].append(FoldOp(block=ctx.blk, op=op, kind='delete', vid=vid))
            ctx.analyzer.folded_vids.add(vid)
            return HANDLED
    return None


@_guards.on(group='guards')
def _step_guard_list_or_tuple(ctx: PeaStepCtx, op: GuardListOrTuple) -> PeaStepResult | None:
    st = ctx.st
    if op.args[0] in st.aliases:
        vid = st.aliases[op.args[0]]
        ost = st.objects.get(vid)
        if (
                ost is not None and
                ost.kind in ('virtual', 'half_virtual') and
                isinstance(ost.desc, (TupleDesc, ListDesc))
        ):
            ctx.analyzer.block_folds[ctx.blk].append(FoldOp(block=ctx.blk, op=op, kind='delete', vid=vid))
            ctx.analyzer.folded_vids.add(vid)
            return HANDLED
    return None


@_guards.on(group='guards')
def _step_guard_empty_dict(ctx: PeaStepCtx, op: GuardEmptyDict) -> PeaStepResult | None:
    st = ctx.st
    if op.args[0] in st.aliases:
        vid = st.aliases[op.args[0]]
        ost = st.objects.get(vid)
        if (
                ost is not None and
                ost.kind in ('virtual', 'half_virtual') and
                ost.fields is not None and
                isinstance(ost.desc, DictDesc) and
                len(ost.fields) == 0
        ):
            ctx.analyzer.block_folds[ctx.blk].append(FoldOp(block=ctx.blk, op=op, kind='delete', vid=vid))
            ctx.analyzer.folded_vids.add(vid)
            return HANDLED
    return None


@_guards.on(group='guards')
def _step_contains(ctx: PeaStepCtx, op: Contains) -> PeaStepResult | None:
    st = ctx.st
    blk = ctx.blk
    a = ctx.analyzer

    # 1. Virtual dict membership query (`k in vdict`)
    if len(op.args) == 2 and op.args[1] in st.aliases and op.kind in (None, dict):
        vid = st.aliases[op.args[1]]
        ost = st.objects.get(vid)
        if (
                ost is not None and
                ost.kind in ('virtual', 'half_virtual') and
                ost.fields is not None and
                isinstance(ost.desc, DictDesc) and
                (ck := canon_dict_key(op.args[0])) is not None
        ):
            present = ('d', ck) in ost.fields
            a.block_folds[blk].append(
                FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=(present ^ op.negate)),
            )
            a.folded_vids.add(vid)
            return HANDLED

    # 2. Virtual 2-tuple key lookup (`(k0, k1) in dict_or_frozendict`)
    if op.kind in (dict, frozendict):
        t = _get_t2(st, op.args[0])
        if t is not None and op.args[1] is not op.args[0]:
            vid, r0, r1 = t
            ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
            a.block_folds[blk].append(FoldOp(
                block=blk,
                op=op,
                kind='tuple2_dict',
                vid=vid,
                extra=('contains', op.args[1], r0, r1, None, op.kind is frozendict, op.negate),
            ))
            a.folded_vids.add(vid)
            return HANDLED

    return None


@_guards.on(group='guards')
def _step_is_none(ctx: PeaStepCtx, op: IsNone) -> PeaStepResult | None:
    st = ctx.st
    blk = ctx.blk
    a = ctx.analyzer
    arg = op.args[0]

    if arg in st.aliases:
        vid = st.aliases[arg]
        ost = st.objects.get(vid)
        if ost is not None and ost.kind in ('virtual', 'half_virtual'):
            a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=False))
            a.folded_vids.add(vid)
            return HANDLED

    if arg in st.nullables:
        entry = st.nullables[arg]
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=entry.vid, val=entry.is_none))
        st.folded_vals[op] = (entry.is_none, entry.vid)
        a.folded_vids.add(entry.vid)
        return HANDLED

    return None


@_guards.on(group='guards')
def _step_is_same(ctx: PeaStepCtx, op: IsSame) -> PeaStepResult | None:
    st = ctx.st
    blk = ctx.blk
    a = ctx.analyzer
    lhs, rhs = op.args[0], op.args[1]

    # Nullable `is None`
    if lhs in st.nullables and is_const_none(rhs):
        entry = st.nullables[lhs]
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=entry.vid, val=entry.is_none))
        st.folded_vals[op] = (entry.is_none, entry.vid)
        return HANDLED

    if rhs in st.nullables and is_const_none(lhs):
        entry = st.nullables[rhs]
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=entry.vid, val=entry.is_none))
        st.folded_vals[op] = (entry.is_none, entry.vid)
        return HANDLED

    va = st.aliases.get(lhs)
    vb = st.aliases.get(rhs)
    oa = st.objects.get(va) if va is not None else None
    ob = st.objects.get(vb) if vb is not None else None
    a_virt = oa is not None and oa.kind == 'virtual'
    b_virt = ob is not None and ob.kind == 'virtual'

    if a_virt and b_virt:
        va = check.not_none(va)
        vb = check.not_none(vb)
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_bool', vid=va, const_val=(va == vb)))
        a.folded_vids.add(va)
        a.folded_vids.add(vb)
        return HANDLED

    if a_virt or b_virt:
        # Fresh unescaped virtual object can never be identical to any pre-existing/escaped object.
        v_hit = check.not_none(va if a_virt else vb)
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_bool', vid=v_hit, const_val=False))
        a.folded_vids.add(v_hit)
        return HANDLED

    return None


@_guards.on(group='guards')
def _step_type_of(ctx: PeaStepCtx, op: TypeOf) -> PeaStepResult | None:
    st = ctx.st
    if op.args[0] in st.aliases:
        vid = st.aliases[op.args[0]]
        ost = st.objects.get(vid)
        if ost is not None and ost.kind in ('virtual', 'half_virtual'):
            ctx.analyzer.block_folds[ctx.blk].append(
                FoldOp(block=ctx.blk, op=op, kind='const_ref', vid=vid, const_val=ost.desc.cls),
            )
            ctx.analyzer.folded_vids.add(vid)
            return HANDLED
    return None


@_guards.on(group='guards')
def _step_isinstance(ctx: PeaStepCtx, op: IsInstance | IsInstanceKnown) -> PeaStepResult | None:
    st = ctx.st
    if op.args[0] in st.aliases:
        vid = st.aliases[op.args[0]]
        ost = st.objects.get(vid)
        if (
                ost is not None and
                ost.kind in ('virtual', 'half_virtual') and
                type(op.args[1]) is Const and
                isinstance(op.args[1].obj, type) and
                not op.abc_cached
        ):
            res = issubclass(ost.desc.cls, op.args[1].obj)
            ctx.analyzer.block_folds[ctx.blk].append(
                FoldOp(block=ctx.blk, op=op, kind='const_bool', vid=vid, const_val=res),
            )
            ctx.analyzer.folded_vids.add(vid)
            return HANDLED
    return None


@_guards.on(group='guards')
def _step_length(ctx: PeaStepCtx, op: Length) -> PeaStepResult | None:
    st = ctx.st
    if op.args[0] not in st.aliases:
        return None

    vid = st.aliases[op.args[0]]
    ost = st.objects.get(vid)
    if ost is None or ost.kind not in ('virtual', 'half_virtual') or ost.fields is None:
        return None

    blk = ctx.blk
    a = ctx.analyzer
    if isinstance(ost.desc, TupleDesc) and op.kind in (None, tuple):
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_int', vid=vid, const_val=ost.desc.size))
        a.folded_vids.add(vid)
        return HANDLED

    if isinstance(ost.desc, ListDesc) and op.kind in (None, list):
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_int', vid=vid, const_val=len(ost.fields)))
        a.folded_vids.add(vid)
        return HANDLED

    if isinstance(ost.desc, DictDesc) and op.kind in (None, dict):
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_int', vid=vid, const_val=len(ost.fields)))
        a.folded_vids.add(vid)
        return HANDLED

    return None


@_guards.on(group='guards')
def _step_truth(ctx: PeaStepCtx, op: Truth) -> PeaStepResult | None:
    st = ctx.st
    if op.args[0] not in st.aliases:
        return None

    vid = st.aliases[op.args[0]]
    ost = st.objects.get(vid)
    if ost is None or ost.kind not in ('virtual', 'half_virtual'):
        return None

    blk = ctx.blk
    a = ctx.analyzer
    if isinstance(ost.desc, TupleDesc):
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=bool(ost.desc.size)))
        a.folded_vids.add(vid)
        return HANDLED

    if isinstance(ost.desc, (ListDesc, DictDesc)) and ost.fields is not None:
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=bool(ost.fields)))
        a.folded_vids.add(vid)
        return HANDLED

    if _cls_always_truthy(ost.desc.cls):
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=True))
        a.folded_vids.add(vid)
        return HANDLED

    return None


# 5. Field and container read rules


_reads = RuleBuilder[PeaStepCtx, PeaStepResult](name='pea_reads')


@_reads.on(group='reads')
def _step_load_field(ctx: PeaStepCtx, op: LoadField) -> PeaStepResult | None:
    if op.landing is not None or op.keys_version or op.cold_attr:
        return None

    st = ctx.st
    recv = op.args[0]
    if recv not in st.aliases:
        return None

    vid = st.aliases[recv]
    ost = st.objects.get(vid)
    if ost is None or ost.kind not in ('virtual', 'half_virtual') or ost.fields is None:
        return None

    desc = ost.desc
    fk: FieldKey | None = None
    if isinstance(desc, AllocDesc):
        fk = ('f', op.offset)
    elif isinstance(desc, RecordDesc) and op.offset in desc.offset_to_idx:
        fk = ('r', desc.offset_to_idx[op.offset])

    if fk is None or fk not in ost.fields:
        return None

    if ctx.stepper._emit_slot_read_fold(ctx.blk, op, vid, ost.fields[fk], st, is_borrowed_read=False):  # noqa: SLF001
        return HANDLED
    return None


@_reads.on(group='reads')
def _step_load_member(ctx: PeaStepCtx, op: LoadMember) -> PeaStepResult | None:
    st = ctx.st
    recv = op.args[0]
    if recv not in st.aliases:
        return None

    vid = st.aliases[recv]
    ost = st.objects.get(vid)
    if (
            ost is None or
            ost.kind not in ('virtual', 'half_virtual') or
            ost.fields is None or
            not isinstance(ost.desc, AllocDesc)
    ):
        return None

    fk: FieldKey = ('m', op.offset, op.kind)
    if fk not in ost.fields:
        return None

    if ctx.stepper._emit_slot_read_fold(ctx.blk, op, vid, ost.fields[fk], st, is_borrowed_read=False):  # noqa: SLF001
        return HANDLED
    return None


@_reads.on(group='reads')
def _step_tuple_item(ctx: PeaStepCtx, op: TupleItem | LoadTupleItem) -> PeaStepResult | None:
    st = ctx.st
    recv = op.args[0]
    if recv not in st.aliases:
        return None

    vid = st.aliases[recv]
    ost = st.objects.get(vid)
    if (
            ost is None or
            ost.kind not in ('virtual', 'half_virtual') or
            ost.fields is None or
            not isinstance(ost.desc, TupleDesc)
    ):
        return None

    idx = op.index
    if not (0 <= idx < ost.desc.size):
        return None

    fk: FieldKey = ('t', idx)
    if fk not in ost.fields:
        return None

    if ctx.stepper._emit_slot_read_fold(  # noqa: SLF001
            ctx.blk, op, vid, ost.fields[fk], st, is_borrowed_read=op.borrowed,
    ):
        return HANDLED
    return None


@_reads.on(group='reads')
def _step_item(ctx: PeaStepCtx, op: Item) -> PeaStepResult | None:
    st = ctx.st
    recv = op.args[0]
    if recv not in st.aliases:
        return None

    vid = st.aliases[recv]
    ost = st.objects.get(vid)
    if ost is None or ost.kind not in ('virtual', 'half_virtual') or ost.fields is None:
        return None

    desc = ost.desc
    fk: FieldKey | None = None
    if isinstance(desc, TupleDesc):
        idx = extract_tuple_index(op, recv, desc.size)
        if idx is not None and 0 <= idx < desc.size:
            fk = ('t', idx)

    elif isinstance(desc, ListDesc) and op.kind in (list, None) and len(op.args) == 2:
        n_lst = len(ost.fields)
        idx_l = _const_int_val(op.args[1])
        if idx_l is not None:
            if idx_l < 0:
                idx_l += n_lst
            if 0 <= idx_l < n_lst:
                fk = ('l', idx_l)

    if fk is None or fk not in ost.fields:
        return None

    if ctx.stepper._emit_slot_read_fold(  # noqa: SLF001
            ctx.blk, op, vid, ost.fields[fk], st, is_borrowed_read=op.borrowed,
    ):
        return HANDLED
    return None


@_reads.on(group='reads')
def _step_unpack_list(ctx: PeaStepCtx, op: UnpackList) -> PeaStepResult | None:
    st = ctx.st
    recv = op.args[0]
    if recv not in st.aliases:
        return None

    vid = st.aliases[recv]
    ost = st.objects.get(vid)
    if (
            ost is None or
            ost.kind not in ('virtual', 'half_virtual') or
            ost.fields is None or
            not isinstance(ost.desc, ListDesc)
    ):
        return None

    n_lst = len(ost.fields)
    if op.size != n_lst:
        return None

    # Reverse scratch order: `UnpackItem [0]` is `elem[size - 1]`, `UnpackItem [size - 1]` is `elem[0]`.
    st.pending_unpack = (vid, [ost.fields[('l', n_lst - 1 - k)].clone() for k in range(n_lst)])
    ctx.analyzer.block_folds[ctx.blk].append(FoldOp(block=ctx.blk, op=op, kind='delete', vid=vid))
    ctx.analyzer.folded_vids.add(vid)
    return HANDLED


@_reads.on(group='reads')
def _step_list_to_tuple(ctx: PeaStepCtx, op: ListToTuple) -> PeaStepResult | None:
    st = ctx.st
    recv = op.args[0]
    if recv not in st.aliases:
        return None

    vid = st.aliases[recv]
    ost = st.objects.get(vid)
    a = ctx.analyzer
    if (
            ost is None or
            ost.kind not in ('virtual', 'half_virtual') or
            ost.fields is None or
            not isinstance(ost.desc, ListDesc)
    ):
        return None

    n_lst = len(ost.fields)
    if n_lst > 16 or a.next_vid >= MAX_CANDIDATES:
        return None

    blk = ctx.blk
    t_desc = TupleDesc(cls=tuple, alloc_op=op, alloc_block=blk, size=n_lst)
    t_vid = a.alloc_vid(t_desc, op)
    if t_vid in a.never_virtual_vids:
        return None

    t_fields: dict[FieldKey, FieldSlot] = {}
    for k in range(n_lst):
        src_sl = ost.fields[('l', k)]
        if src_sl.vid is not None:
            t_fields[('t', k)] = FieldSlot(val=src_sl.val, vid=src_sl.vid, owned=False)
        else:
            t_sl = ctx.stepper._capture_ref_slot(t_vid, blk, op, src_sl.val, st, stolen=False)  # noqa: SLF001
            if t_sl is None:
                a.never_virtual_vids.add(t_vid)
                return None
            t_fields[('t', k)] = t_sl

    st.objects[t_vid] = ObjState(
        vid=t_vid,
        desc=t_desc,
        kind='virtual',
        fields=t_fields,
        live_refs={op},
    )
    st.aliases[op] = t_vid
    a.escaped_at_def_only.setdefault(t_vid, False)
    a.folded_vids.add(vid)
    a.folded_vids.add(t_vid)
    return HANDLED


@_reads.on(group='reads')
def _step_dict_item(ctx: PeaStepCtx, op: DictItem) -> PeaStepResult | None:
    st = ctx.st
    blk = ctx.blk
    a = ctx.analyzer

    # 1. Read from virtual `DictDesc`
    recv = op.args[0]
    if not op.frozen and len(op.args) == 2 and recv in st.aliases:
        vid = st.aliases[recv]
        ost = st.objects.get(vid)
        if (
                ost is not None and
                ost.kind in ('virtual', 'half_virtual') and
                ost.fields is not None and
                isinstance(ost.desc, DictDesc)
        ):
            ck = canon_dict_key(op.args[1])
            if ck is not None and ('d', ck) in ost.fields:
                if ctx.stepper._emit_slot_read_fold(  # noqa: SLF001
                        blk, op, vid, ost.fields[('d', ck)], st, is_borrowed_read=False,
                ):
                    return HANDLED

    # 2. Virtual 2-tuple key lookup (`d[(k0, k1)]`)
    if op.landing is None:
        t = _get_t2(st, op.args[1])
        if t is not None and op.args[0] is not op.args[1]:
            vid, r0, r1 = t
            ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
            a.block_folds[blk].append(FoldOp(
                block=blk,
                op=op,
                kind='tuple2_dict',
                vid=vid,
                extra=('item', op.args[0], r0, r1, None, op.frozen, False),
            ))
            a.folded_vids.add(vid)
            return HANDLED

    return None


@_reads.on(group='reads')
def _step_dict_get(ctx: PeaStepCtx, op: DictGet) -> PeaStepResult | None:
    st = ctx.st
    blk = ctx.blk
    a = ctx.analyzer

    # 1. Read / definite-miss from virtual `DictDesc`
    recv = op.args[0]
    if not op.frozen and len(op.args) == 3 and recv in st.aliases:
        vid = st.aliases[recv]
        ost = st.objects.get(vid)
        if (
                ost is not None and
                ost.kind in ('virtual', 'half_virtual') and
                ost.fields is not None and
                isinstance(ost.desc, DictDesc)
        ):
            ck = canon_dict_key(op.args[1])
            if ck is not None:
                fk: FieldKey = ('d', ck)
                if fk in ost.fields:
                    if ctx.stepper._emit_slot_read_fold(  # noqa: SLF001
                            blk, op, vid, ost.fields[fk], st, is_borrowed_read=False,
                    ):
                        return HANDLED
                else:
                    res = _emit_dict_default_fold(ctx, op, vid, op.args[2])
                    if res is not None:
                        return res

    # 2. Virtual 2-tuple key lookup (`d.get((k0, k1), default)`)
    t = _get_t2(st, op.args[1])
    if t is not None and op.args[0] is not op.args[1] and op.args[2] is not op.args[1]:
        vid, r0, r1 = t
        ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
        a.block_folds[blk].append(FoldOp(
            block=blk,
            op=op,
            kind='tuple2_dict',
            vid=vid,
            extra=('get', op.args[0], r0, r1, op.args[2], op.frozen, False),
        ))
        a.folded_vids.add(vid)
        return HANDLED

    return None


# 6. Field and container write rules


_writes = RuleBuilder[PeaStepCtx, PeaStepResult](name='pea_writes')


@_writes.on(group='writes')
def _step_call_c(ctx: PeaStepCtx, op: CallC) -> PeaStepResult | None:
    # `list.pop([idx])` via pure `CallC`: receiver is `op.args[1]`.
    st = ctx.st
    if not (
            op.method and
            len(op.args) in (2, 3) and
            type(op.args[0]) is Const and
            op.args[0].obj is list.pop and
            op.args[1] in st.aliases
    ):
        return None

    vid_p = st.aliases[op.args[1]]
    ost_p = st.objects.get(vid_p)
    if ost_p is None or ost_p.fields is None or not isinstance(ost_p.desc, ListDesc):
        return None

    blk = ctx.blk
    if ost_p.kind == 'half_virtual':
        ctx.stepper._escape_at_op(vid_p, blk, op, st)  # noqa: SLF001
        return HANDLED

    if ost_p.kind != 'virtual':
        return None

    n_p = len(ost_p.fields)
    if n_p <= 0:
        return None

    idx_p = n_p - 1 if len(op.args) == 2 else _const_int_val(op.args[2])
    if idx_p is None:
        return None

    if idx_p < 0:
        idx_p += n_p
    if not (0 <= idx_p < n_p):
        return None

    a = ctx.analyzer
    popped = ost_p.fields[('l', idx_p)]
    for j in range(idx_p, n_p - 1):
        ost_p.fields[('l', j)] = ost_p.fields[('l', j + 1)]
    del ost_p.fields[('l', n_p - 1)]
    a.vid_mutated_blocks.setdefault(vid_p, set()).add(blk)

    if vid_p in a.vid_dtor_caps and popped.val in a.vid_dtor_caps[vid_p]:
        a.vid_dtor_caps[vid_p].remove(popped.val)
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=vid_p, val=popped.val))
        a.folded_vids.add(vid_p)
        return HANDLED

    if ctx.stepper._emit_slot_read_fold(blk, op, vid_p, popped, st, is_borrowed_read=False):  # noqa: SLF001
        return HANDLED
    return None


@_writes.on(group='writes')
def _step_list_append(ctx: PeaStepCtx, op: ListAppend) -> PeaStepResult | None:
    res = _get_virtual_for_write(ctx, op)
    if res is None or res is HANDLED:
        return res

    vid, ost = res
    if not isinstance(ost.desc, ListDesc) or ost.fields is None:
        return None

    n_cur = len(ost.fields)
    if n_cur >= MAX_VIRTUAL_LIST_LEN:
        return None

    st = ctx.st
    val_la = op.args[1]
    if type(val_la) is Null or (type(val_la) in VIRTUAL_OP_SET and val_la not in st.aliases):
        return None

    blk = ctx.blk
    new_slot_la = ctx.stepper._capture_ref_slot(vid, blk, op, val_la, st, stolen=op.owned)  # noqa: SLF001
    if new_slot_la is None:
        return None

    a = ctx.analyzer
    ost.fields[('l', n_cur)] = new_slot_la
    a.folded_vids.add(vid)
    a.vid_mutated_blocks.setdefault(vid, set()).add(blk)
    a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
    return HANDLED


@_writes.on(group='writes')
def _step_list_extend(ctx: PeaStepCtx, op: ListExtend) -> PeaStepResult | None:
    res = _get_virtual_for_write(ctx, op)
    if res is None or res is HANDLED:
        return res

    vid, ost = res
    if not isinstance(ost.desc, ListDesc) or ost.fields is None:
        return None

    st = ctx.st
    blk = ctx.blk
    a = ctx.analyzer
    other_v = op.args[1]
    n_cur = len(ost.fields)

    if other_v in st.aliases:
        ovid = st.aliases[other_v]
        if ovid == vid:
            return None

        oost = st.objects.get(ovid)
        if (
                oost is not None and
                oost.kind in ('virtual', 'half_virtual') and
                oost.fields is not None and
                isinstance(oost.desc, (TupleDesc, ListDesc))
        ):
            n_add = oost.desc.size if isinstance(oost.desc, TupleDesc) else len(oost.fields)
            if n_cur + n_add > MAX_VIRTUAL_LIST_LEN:
                return None

            prefix = 't' if isinstance(oost.desc, TupleDesc) else 'l'
            added_slots: list[FieldSlot] = []
            for k in range(n_add):
                src_s = oost.fields[(prefix, k)]
                if src_s.vid is not None:
                    added_slots.append(FieldSlot(val=src_s.val, vid=src_s.vid, owned=False))
                else:
                    cap_s = ctx.stepper._capture_ref_slot(vid, blk, op, src_s.val, st, stolen=False)  # noqa: SLF001
                    if cap_s is None:
                        return None
                    added_slots.append(cap_s)

            for k, sl in enumerate(added_slots):
                ost.fields[('l', n_cur + k)] = sl
            a.folded_vids.add(vid)
            a.folded_vids.add(ovid)
            a.vid_mutated_blocks.setdefault(vid, set()).add(blk)
            a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
            return HANDLED

    elif type(other_v) is Const and type(other_v.obj) is tuple:
        tup_obj = other_v.obj
        if n_cur + len(tup_obj) <= MAX_VIRTUAL_LIST_LEN:
            for k, elem_obj in enumerate(tup_obj):
                c_el = Const(obj=elem_obj, type=type(elem_obj))
                ost.fields[('l', n_cur + k)] = FieldSlot(val=c_el, owned=False)
            a.folded_vids.add(vid)
            a.vid_mutated_blocks.setdefault(vid, set()).add(blk)
            a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
            return HANDLED

    return None


@_writes.on(group='writes')
def _step_store_list_int(ctx: PeaStepCtx, op: StoreListInt) -> PeaStepResult | None:
    res = _get_virtual_for_write(ctx, op)
    if res is None or res is HANDLED:
        return res

    vid, ost = res
    if not isinstance(ost.desc, ListDesc) or ost.fields is None:
        return None

    idx_s = _const_int_val(op.args[1])
    n_cur = len(ost.fields)
    if idx_s is None:
        return None
    if idx_s < 0:
        idx_s += n_cur
    if not (0 <= idx_s < n_cur):
        return None

    st = ctx.st
    val_s = op.args[2]
    if type(val_s) is Null or (type(val_s) in VIRTUAL_OP_SET and val_s not in st.aliases):
        return None

    blk = ctx.blk
    new_slot_s = ctx.stepper._capture_ref_slot(vid, blk, op, val_s, st, stolen=op.owned)  # noqa: SLF001
    if new_slot_s is None:
        return None

    a = ctx.analyzer
    fk_l: FieldKey = ('l', idx_s)
    prev_slot_l = ost.fields[fk_l]
    prev_is_dtor_l = (
        vid in a.vid_dtor_caps and
        prev_slot_l.val in a.vid_dtor_caps[vid]
    )
    ost.fields[fk_l] = new_slot_s
    a.folded_vids.add(vid)
    a.vid_mutated_blocks.setdefault(vid, set()).add(blk)

    if prev_is_dtor_l:
        a.vid_dtor_caps[vid].remove(prev_slot_l.val)
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=vid, val=prev_slot_l.val))
    else:
        st.null_markers[op] = vid
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
    return HANDLED


@_writes.on(group='writes')
def _step_store_dict_item(ctx: PeaStepCtx, op: StoreDictItem) -> PeaStepResult | None:
    res = _get_virtual_for_write(ctx, op)
    if res is None or res is HANDLED:
        return res

    vid, ost = res
    if not isinstance(ost.desc, DictDesc) or ost.fields is None:
        return None

    k_val = op.args[1]
    ck = canon_dict_key(k_val)
    if ck is None:
        return None

    fk_d: FieldKey = ('d', ck)
    if fk_d not in ost.fields and len(ost.fields) >= MAX_VIRTUAL_DICT_ITEMS:
        return None

    st = ctx.st
    val_d = op.args[2]
    if type(val_d) is Null or (type(val_d) in VIRTUAL_OP_SET and val_d not in st.aliases):
        return None

    blk = ctx.blk
    orig_k_meta = ost.fields[fk_d].meta if fk_d in ost.fields else k_val
    new_slot_d = ctx.stepper._capture_ref_slot(  # noqa: SLF001
        vid, blk, op, val_d, st, stolen=op.owned, meta=orig_k_meta,
    )
    if new_slot_d is None:
        return None

    a = ctx.analyzer
    prev_slot_d = ost.fields.get(fk_d)
    prev_is_dtor_d = (
        prev_slot_d is not None and
        vid in a.vid_dtor_caps and
        prev_slot_d.val in a.vid_dtor_caps[vid]
    )
    ost.fields[fk_d] = new_slot_d
    a.folded_vids.add(vid)
    a.vid_mutated_blocks.setdefault(vid, set()).add(blk)

    if prev_is_dtor_d and prev_slot_d is not None:
        a.vid_dtor_caps[vid].remove(prev_slot_d.val)
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=vid, val=prev_slot_d.val))
    else:
        st.null_markers[op] = vid
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
    return HANDLED


@_writes.on(group='writes')
def _step_dict_pop(ctx: PeaStepCtx, op: DictPop) -> PeaStepResult | None:
    res = _get_virtual_for_write(ctx, op)
    if res is None or res is HANDLED:
        return res

    vid, ost = res
    if not isinstance(ost.desc, DictDesc) or ost.fields is None:
        return None

    ck = canon_dict_key(op.args[1])
    if ck is None:
        return None

    blk = ctx.blk
    a = ctx.analyzer
    fk_p: FieldKey = ('d', ck)
    if fk_p in ost.fields:
        popped_d = ost.fields.pop(fk_p)
        a.vid_mutated_blocks.setdefault(vid, set()).add(blk)
        if vid in a.vid_dtor_caps and popped_d.val in a.vid_dtor_caps[vid]:
            a.vid_dtor_caps[vid].remove(popped_d.val)
            a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=vid, val=popped_d.val))
            a.folded_vids.add(vid)
            return HANDLED

        if ctx.stepper._emit_slot_read_fold(blk, op, vid, popped_d, ctx.st, is_borrowed_read=False):  # noqa: SLF001
            return HANDLED
        return None

    if op.has_default and len(op.args) == 3:
        return _emit_dict_default_fold(ctx, op, vid, op.args[2])

    return None


@_writes.on(group='writes')
def _step_store_field(ctx: PeaStepCtx, op: StoreField) -> PeaStepResult | None:
    res = _get_virtual_for_write(ctx, op)
    if res is None or res is HANDLED:
        return res

    vid, ost = res
    if ost.fields is None:
        return None

    desc = ost.desc
    if isinstance(desc, AllocDesc):
        if desc.version and op.version and op.version != desc.version:
            return None
        # Forbid overlapping member offset.
        if any(fk[0] == 'm' and fk[1] == op.offset for fk in ost.fields):
            return None
        fk: FieldKey = ('f', op.offset)
        meta: ta.Any = (op.attr, op.slot)
    elif isinstance(desc, RecordDesc) and op.offset in desc.offset_to_idx:
        fk = ('r', desc.offset_to_idx[op.offset])
        meta = None
    else:
        return None

    st = ctx.st
    val = op.args[1]
    if type(val) is Null or (type(val) in VIRTUAL_OP_SET and val not in st.aliases):
        return None

    blk = ctx.blk
    new_slot = ctx.stepper._capture_ref_slot(vid, blk, op, val, st, stolen=op.owned, meta=meta)  # noqa: SLF001
    if new_slot is None:
        return None

    a = ctx.analyzer
    prev_slot = ost.fields.get(fk)
    # If overwriting a non-nofin captured field, preserve exact `__del__` ordering.
    prev_is_dtor = (
        prev_slot is not None and
        vid in a.vid_dtor_caps and
        prev_slot.val in a.vid_dtor_caps[vid]
    )
    if prev_is_dtor and not op.keeps:
        a.never_virtual_vids.add(vid)
        return None

    ost.fields[fk] = new_slot
    a.folded_vids.add(vid)
    a.vid_mutated_blocks.setdefault(vid, set()).add(blk)

    if op.keeps:
        if prev_is_dtor and prev_slot is not None:
            a.vid_dtor_caps[vid].remove(prev_slot.val)
            a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=vid, val=prev_slot.val))
        else:
            st.null_markers[op] = vid
            a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
    else:
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
    return HANDLED


@_writes.on(group='writes')
def _step_store_member(ctx: PeaStepCtx, op: StoreMember) -> PeaStepResult | None:
    res = _get_virtual_for_write(ctx, op)
    if res is None or res is HANDLED:
        return res

    vid, ost = res
    if not isinstance(ost.desc, AllocDesc) or ost.fields is None:
        return None

    if ('f', op.offset) in ost.fields:
        return None

    mv = op.args[1]
    if type(mv) in VIRTUAL_OP_SET:
        return None

    m_infallible = (not op.checked) or op.kind in ('i64', 'f64', 'bool')
    if not m_infallible and (bounds := MEMBER_INT_BOUNDS.get(op.kind)) is not None:
        m_infallible = (
            (type(mv) is ConstInt and bounds[0] <= mv.value <= bounds[1]) or
            (type(mv) is LoadMember and mv.kind == op.kind)
        )

    blk = ctx.blk
    a = ctx.analyzer
    if not m_infallible:
        if op.kind not in MEMBER_INT_BOUNDS or op.state is None:
            return None
        ctx.stepper._record_state_snapshot(blk, op, ctx.st)  # noqa: SLF001
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='checked_member', vid=vid, val=mv, extra=op.kind))
    else:
        a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))

    ost.fields[('m', op.offset, op.kind)] = FieldSlot(val=mv, owned=False, meta=op.attr)
    a.folded_vids.add(vid)
    a.vid_mutated_blocks.setdefault(vid, set()).add(blk)
    return HANDLED


# 7. Virtual 2-tuple comparison consumer rules


_tuple2 = RuleBuilder[PeaStepCtx, PeaStepResult](name='pea_tuple2')


@_tuple2.on(group='tuple2')
def _step_tuple_equal(ctx: PeaStepCtx, op: TupleEqual) -> PeaStepResult | None:
    st = ctx.st
    t0 = _get_t2(st, op.args[0])
    t1 = _get_t2(st, op.args[1])
    if (t0 is not None) != (t1 is not None):
        vid, r0, r1 = t0 if t0 is not None else check.not_none(t1)
        other = op.args[1] if t0 is not None else op.args[0]
        ctx.stepper._record_state_snapshot(ctx.blk, op, st)  # noqa: SLF001
        ctx.analyzer.block_folds[ctx.blk].append(
            FoldOp(block=ctx.blk, op=op, kind='tuple2_eq', vid=vid, extra=(r0, r1, other)),
        )
        ctx.analyzer.folded_vids.add(vid)
        return HANDLED
    return None


@_tuple2.on(group='tuple2')
def _step_tuple_compare(ctx: PeaStepCtx, op: TupleCompare) -> PeaStepResult | None:
    if op.left_n != 0 or op.right_n != 0:
        return None

    st = ctx.st
    blk = ctx.blk
    a = ctx.analyzer
    t0 = _get_t2(st, op.args[0])
    t1 = _get_t2(st, op.args[1])

    if t0 is not None and t1 is not None and op.args[0] is not op.args[1]:
        v0, a0, a1 = t0
        v1, b0, b1 = t1
        ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
        a.block_folds[blk].append(FoldOp(
            block=blk,
            op=op,
            kind='tuple2_cmp',
            vid=v0,
            extra=(2, 2, [a0, a1, b0, b1]),
        ))
        a.folded_vids.add(v0)
        a.folded_vids.add(v1)
        return HANDLED

    if (t0 is not None) != (t1 is not None):
        if t0 is not None:
            vid, r0, r1 = t0
            ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
            a.block_folds[blk].append(FoldOp(
                block=blk, op=op, kind='tuple2_cmp', vid=vid, extra=(2, 0, [r0, r1, op.args[1]]),
            ))
        else:
            vid, r0, r1 = check.not_none(t1)
            ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
            a.block_folds[blk].append(FoldOp(
                block=blk, op=op, kind='tuple2_cmp', vid=vid, extra=(0, 2, [op.args[0], r0, r1]),
            ))
        a.folded_vids.add(vid)
        return HANDLED

    return None


# Public composable RuleSets & cached compiled matcher


ALLOC_STEP_RULES: RuleSet[PeaStepCtx, PeaStepResult] = _allocs.build()
LIFECYCLE_STEP_RULES: RuleSet[PeaStepCtx, PeaStepResult] = _lifecycle.build()
LOCAL_STEP_RULES: RuleSet[PeaStepCtx, PeaStepResult] = _locals.build()
GUARD_STEP_RULES: RuleSet[PeaStepCtx, PeaStepResult] = _guards.build()
READ_STEP_RULES: RuleSet[PeaStepCtx, PeaStepResult] = _reads.build()
WRITE_STEP_RULES: RuleSet[PeaStepCtx, PeaStepResult] = _writes.build()
TUPLE2_STEP_RULES: RuleSet[PeaStepCtx, PeaStepResult] = _tuple2.build()


def default_pea_step_rules() -> RuleSet[PeaStepCtx, PeaStepResult]:
    """Return the immutable `RuleSet` covering all 52 HIR ops handled by PEA's `_Stepper`."""

    return RuleSet.of(
        *ALLOC_STEP_RULES.rules,
        *LIFECYCLE_STEP_RULES.rules,
        *LOCAL_STEP_RULES.rules,
        *GUARD_STEP_RULES.rules,
        *READ_STEP_RULES.rules,
        *WRITE_STEP_RULES.rules,
        *TUPLE2_STEP_RULES.rules,
        name='pea_stepping',
    )


@locked_cached_nullary
def default_pea_step_matcher() -> CompiledMatcher[PeaStepCtx, PeaStepResult]:
    return compile_matcher(default_pea_step_rules())
