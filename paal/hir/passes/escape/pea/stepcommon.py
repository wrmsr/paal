"""Shared context, result types, and pure helpers for PEA stepping rules (`_Stepper._step_op`)."""
import enum
import typing as ta

from ....ir.graphs import Block
from ....ir.ops import BoxBool
from ....ir.ops import BoxFloat
from ....ir.ops import BoxInt
from ....ir.ops import Const
from ....ir.ops import ConstInt
from ....ir.ops import Dup
from ....ir.ops import Op
from ....ir.reps import Rep
from ....ir.values import Value
from .effects import FoldOp
from .model import AllocDesc
from .model import FieldKey
from .model import FieldSlot
from .model import ObjectDesc
from .model import ObjState
from .model import TupleDesc
from .model import VId
from .model import VirtualState
from .vtable import MAX_CANDIDATES  # noqa: F401


if ta.TYPE_CHECKING:
    from .cfgindex import PeaCfgIndex
    from .effectlog import PeaEffectLog
    from .stepping import _Stepper
    from .tracker import PeaEscapeTracker
    from .vtable import VirtualObjectTable


##


class PeaStepAction(enum.Enum):
    HANDLED = 'handled'


HANDLED: ta.Literal[PeaStepAction.HANDLED] = PeaStepAction.HANDLED

PeaStepResult: ta.TypeAlias = ta.Literal[PeaStepAction.HANDLED]


@ta.final
class PeaStepCtx:
    """Mutable per-block context updated once per block and passed into compiled PEA stepping rules."""

    __slots__ = ('stepper', 'cfg', 'vtable', 'tracker', 'effects', 'blk', 'st')

    def __init__(
            self,
            stepper: _Stepper,
            cfg: PeaCfgIndex,
            vtable: VirtualObjectTable,
            tracker: PeaEscapeTracker,
            effects: PeaEffectLog,
            blk: Block,
            st: VirtualState,
    ) -> None:
        super().__init__()

        self.stepper = stepper
        self.cfg = cfg
        self.vtable = vtable
        self.tracker = tracker
        self.effects = effects
        self.blk = blk
        self.st = st


def is_const_none(v: Value) -> bool:
    return type(v) is Const and v.obj is None


def const_int_val(v: Value) -> int | None:
    if type(v) is ConstInt:
        return v.value
    if type(v) is Const and isinstance(v.obj, int):
        return int(v.obj)
    return None


def cls_always_truthy(cls: type) -> bool:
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


def note_post_capture_nofin(ctx: PeaStepCtx, op: Op) -> None:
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
    tr = ctx.tracker
    vt = ctx.vtable
    g_orig = st.read_origin.get(g_arg, g_arg)
    if g_orig not in tr.dtor_cap_owners:
        return

    for cvid in tr.dtor_cap_owners[g_orig]:
        c_ost = st.objects.get(cvid)
        if (
            c_ost is not None and
            c_ost.kind == 'virtual' and
            not tr.vid_dtor_rel_blocks.get(cvid) and
            ctx.stepper._is_uncond_from_alloc(vt.descs[cvid].alloc_block, ctx.blk)  # noqa: SLF001
        ):
            tr.vid_proven_nofin_caps.setdefault(cvid, set()).add(g_orig)


def finish_alloc(
        ctx: PeaStepCtx,
        op: Op,
        vid: VId,
        desc: ObjectDesc,
        fields: dict[FieldKey, FieldSlot],
) -> PeaStepResult:
    st = ctx.st
    rewind_clean = isinstance(desc, AllocDesc) and op.state is not None
    pre_vids = frozenset(st.objects.keys()) if rewind_clean else frozenset()
    st.objects[vid] = ObjState(
        vid=vid,
        desc=desc,
        kind='virtual',
        fields=fields,
        init_rewind_clean=rewind_clean,
        pre_init_vids=pre_vids,
        live_refs={op},
    )
    st.aliases[op] = vid
    ctx.tracker.escaped_at_def_only.setdefault(vid, False)
    # Patch `op.state` if any OTHER virtual object is live in `op.state`.
    ctx.stepper._record_state_snapshot(ctx.blk, op, st, exclude_vid=vid)  # noqa: SLF001
    return HANDLED


def emit_dict_default_fold(
        ctx: PeaStepCtx,
        op: Op,
        vid: VId,
        dflt: Value,
) -> PeaStepResult | None:
    """Fold a definite-miss `DictGet` / `DictPop(..., default)` returning `dflt`."""

    blk = ctx.blk
    st = ctx.st
    tr = ctx.tracker
    eff = ctx.effects

    if dflt in st.aliases:
        d_vid = st.aliases[dflt]
        d_ost = st.objects.get(d_vid)
        if d_ost is not None and d_ost.kind in ('virtual', 'half_virtual'):
            st.aliases[op] = d_vid
            eff.block_folds[blk].append(FoldOp(
                block=blk,
                op=op,
                kind='nested_alias',
                vid=vid,
                val=dflt,
                extra=(d_vid, False),
            ))
            tr.folded_vids.add(vid)
            return HANDLED

        if d_ost is not None and d_ost.mat_val is not None:
            eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='load_ref', vid=vid, val=d_ost.mat_val))
            tr.folded_vids.add(vid)
            return HANDLED

        return None

    if dflt in st.nullables:
        return None

    if dflt in st.unboxed_loads:
        raw_d, d_vid = st.unboxed_loads[dflt]
        if d_vid != vid:
            tr.coupled_vids.append((vid, (d_vid,)))
        st.unboxed_loads[op] = (raw_d, vid)
        eff.block_folds[blk].append(
            FoldOp(block=blk, op=op, kind='load_scalar_box', vid=vid, val=raw_d, extra=False),
        )
        tr.folded_vids.add(vid)
        return HANDLED

    if isinstance(dflt, (BoxInt, BoxFloat, BoxBool)):
        raw_d = dflt.args[0]
        tr.unwrapped_boxes.setdefault(vid, []).append((blk, dflt))
        st.unboxed_loads[op] = (raw_d, vid)
        eff.block_folds[blk].append(
            FoldOp(block=blk, op=op, kind='load_scalar_box', vid=vid, val=raw_d, extra=False),
        )
        tr.folded_vids.add(vid)
        return HANDLED

    st.read_origin[op] = st.read_origin.get(dflt, dflt)
    eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='load_ref', vid=vid, val=dflt))
    tr.folded_vids.add(vid)
    return HANDLED


def get_virtual_for_write(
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
        for other_ost in st.objects.values():
            if other_ost.init_rewind_clean and vid in other_ost.pre_init_vids:
                other_ost.init_rewind_clean = False
        ctx.stepper._escape_at_op(vid, ctx.blk, op, st)  # noqa: SLF001
        return HANDLED

    if ost.kind != 'virtual':
        return None

    # Mutating a virtual object that existed before an active `AllocDesc` makes rewinding past this write unsound.
    for other_ost in st.objects.values():
        if other_ost.init_rewind_clean and vid in other_ost.pre_init_vids:
            other_ost.init_rewind_clean = False

    return vid, ost


def slot_ref(s: FieldSlot) -> Value | None:
    if s.val.rep is Rep.REF:
        return s.val
    if s.boxed_from is not None and s.boxed_from.rep is Rep.REF:
        return s.boxed_from
    return None


def get_t2(st: VirtualState, v: Value) -> tuple[VId, Value, Value] | None:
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

    r0 = slot_ref(s0)
    r1 = slot_ref(s1)
    if r0 is None or r1 is None:
        return None

    return vid, r0, r1


def escape_folded_args(
        ctx: PeaStepCtx,
        op: Op,
        vals: ta.Sequence[Value],
        kept_vids: tuple[VId, ...],
) -> list[Value] | None:
    """
    Escape every surviving operand passed into a rewritten op (e.g. `DictLookupTuple2`, `TupleEqual`, `TupleCompare`)
    while ensuring all `kept_vids` remain virtual. Returns resolved operand values (substituting materialized
    placeholders for escaped virtual objects) or `None` if folding must bail.
    """

    st = ctx.st
    blk = ctx.blk
    tr = ctx.tracker
    out: list[Value] = []
    for v in vals:
        if v in st.aliases:
            av = st.aliases[v]
            if av in kept_vids:
                return None
            ctx.stepper._escape_at_op(av, blk, op, st)  # noqa: SLF001
            ost = st.objects.get(av)
            if ost is None or ost.kind != 'escaped' or ost.mat_val is None:
                tr.never_virtual_vids.add(av)
                return None
            out.append(ost.mat_val)
        elif v in st.nullables:
            tr.never_virtual_vids.add(st.nullables[v].vid)
            return None
        else:
            out.append(v)

    for kvid in kept_vids:
        kost = st.objects.get(kvid)
        if kost is None or kost.kind not in ('virtual', 'half_virtual'):
            return None
    return out
