"""
Guard-folding and query-folding stepping rules for PEA (`GuardType`, `Contains`, `IsNone`, `IsSame`, `Length`, etc.).
"""
from .....utils import check
from ....ir.ops import Const
from ....ir.ops import Contains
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
from ....ir.ops import Length
from ....ir.ops import Truth
from ....ir.ops import TypeOf
from ....ir.values import Value
from ....lifting.tracking import IMMUTABLE_TYPES
from ....lifting.tracking import NO_FINALIZER
from ....lifting.tracking import type_in
from ....matching import RuleBuilder
from ....matching import RuleSet
from .effects import FoldOp
from .model import AllocDesc
from .model import DictDesc
from .model import ListDesc
from .model import LocalBinding
from .model import ObjState
from .model import RecordDesc
from .model import TupleDesc
from .model import canon_dict_key
from .stepcommon import HANDLED
from .stepcommon import PeaStepCtx
from .stepcommon import PeaStepResult
from .stepcommon import cls_always_truthy
from .stepcommon import escape_folded_args
from .stepcommon import get_t2
from .stepcommon import is_const_none
from .stepcommon import note_post_capture_nofin


##


# 4. Guards and query folding rules


_guards = RuleBuilder[PeaStepCtx, PeaStepResult](name='pea_guards')


@_guards.on(group='guards')
def _step_guard_type(ctx: PeaStepCtx, op: GuardType) -> PeaStepResult | None:
    if ctx.tracker.dtor_cap_owners and type_in(op.cls, IMMUTABLE_TYPES) and type_in(op.cls, NO_FINALIZER):
        note_post_capture_nofin(ctx, op)

    st = ctx.st
    blk = ctx.blk
    eff = ctx.effects
    tr = ctx.tracker
    arg0 = op.args[0]

    if arg0 in st.aliases:
        vid = st.aliases[arg0]
        ost = st.objects.get(vid)
        if ost is not None and ost.kind in ('virtual', 'half_virtual'):
            desc = ost.desc
            if desc.cls is op.cls:
                if (
                        not op.version or
                        op.version == desc.version or
                        desc.cls is tuple or desc.cls is list or desc.cls is dict
                ):
                    eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                else:
                    ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
                    eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='guard_cls_ver', vid=vid))
                tr.folded_vids.add(vid)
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
                (
                    not op.version or
                    op.version == ost.desc.version or
                    op.cls is tuple or op.cls is list or op.cls is dict
                )
        ):
            ctx.stepper._record_state_snapshot(blk, op, st, exclude_vid=entry.vid)  # noqa: SLF001
            eff.block_folds[blk].append(FoldOp(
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
            tr.folded_vids.add(entry.vid)
            return HANDLED

    return None


@_guards.on(group='guards')
def _step_guard_non_null(ctx: PeaStepCtx, op: GuardNonNull) -> PeaStepResult | None:
    st = ctx.st
    if op.args[0] in st.aliases:
        vid = st.aliases[op.args[0]]
        ost = st.objects.get(vid)
        if ost is not None and ost.kind in ('virtual', 'half_virtual'):
            ctx.effects.block_folds[ctx.blk].append(FoldOp(block=ctx.blk, op=op, kind='delete', vid=vid))
            ctx.tracker.folded_vids.add(vid)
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
            ctx.effects.block_folds[ctx.blk].append(FoldOp(block=ctx.blk, op=op, kind='delete', vid=vid))
            ctx.tracker.folded_vids.add(vid)
            return HANDLED
    return None


def _alloc_attr_unshadowed(ost: ObjState, attr: str) -> bool:
    """True when virtual `AllocDesc` `ost` has never escaped and no stored field can shadow `attr`."""

    if ost.kind != 'virtual' or ost.fields is None:
        return False
    for fk, slot in ost.fields.items():
        if fk[0] == 'f':
            if not isinstance(slot.meta, tuple):
                return False
            f_attr, is_slot = slot.meta
            if not is_slot and (not f_attr or f_attr == attr):
                return False
        elif fk[0] == 'm':
            if not slot.meta or slot.meta == attr:
                return False
        else:
            return False
    return True


@_guards.on(group='guards')
def _step_guard_unshadowed(ctx: PeaStepCtx, op: GuardUnshadowed) -> PeaStepResult | None:
    st = ctx.st
    if op.args[0] in st.aliases:
        vid = st.aliases[op.args[0]]
        ost = st.objects.get(vid)
        if ost is not None and ost.kind in ('virtual', 'half_virtual') and op.cls is ost.desc.cls and op.attr:
            if (
                    (isinstance(ost.desc, RecordDesc) and op.attr not in ost.desc.ctor.field_names) or
                    (
                        isinstance(ost.desc, AllocDesc) and
                        (ost.desc.cls.__dictoffset__ == 0 or _alloc_attr_unshadowed(ost, op.attr))
                    )
            ):
                ctx.effects.block_folds[ctx.blk].append(FoldOp(block=ctx.blk, op=op, kind='delete', vid=vid))
                ctx.tracker.folded_vids.add(vid)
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
            ctx.effects.block_folds[ctx.blk].append(FoldOp(block=ctx.blk, op=op, kind='delete', vid=vid))
            ctx.tracker.folded_vids.add(vid)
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
            ctx.effects.block_folds[ctx.blk].append(FoldOp(block=ctx.blk, op=op, kind='delete', vid=vid))
            ctx.tracker.folded_vids.add(vid)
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
            ctx.effects.block_folds[ctx.blk].append(FoldOp(block=ctx.blk, op=op, kind='delete', vid=vid))
            ctx.tracker.folded_vids.add(vid)
            return HANDLED
    return None


@_guards.on(group='guards')
def _step_contains(ctx: PeaStepCtx, op: Contains) -> PeaStepResult | None:
    st = ctx.st
    blk = ctx.blk
    eff = ctx.effects
    tr = ctx.tracker

    # 1. Virtual dict membership query (`k in vdict`)
    if len(op.args) == 2 and op.args[1] in st.aliases and (op.kind is None or op.kind is dict):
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
            eff.block_folds[blk].append(
                FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=(present ^ op.negate)),
            )
            tr.folded_vids.add(vid)
            return HANDLED

    # 1b. Virtual tuple membership query (`needle in (e0, ..., e_{n-1})`, len <= 4)
    if (
            len(op.args) == 2 and
            op.args[1] in st.aliases and
            (op.kind is None or op.kind is tuple) and
            op.state is not None
    ):
        vid = st.aliases[op.args[1]]
        ost = st.objects.get(vid)
        if (
                ost is not None and
                ost.kind in ('virtual', 'half_virtual') and
                ost.fields is not None and
                isinstance(ost.desc, TupleDesc) and
                ost.desc.size <= 4
        ):
            if ost.desc.size == 0:
                eff.block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=bool(op.negate)),
                )
                tr.folded_vids.add(vid)
                return HANDLED

            elem_vals: list[Value] = []
            ok_elems = True
            for k in range(ost.desc.size):
                sl = ost.fields.get(('t', k))
                if sl is None or sl.vid is not None:
                    ok_elems = False
                    break
                elem_vals.append(sl.val)

            if ok_elems:
                esc = escape_folded_args(ctx, op, (op.args[0], *elem_vals), (vid,))
                if esc is not None:
                    eneedle, *eelems = esc
                    ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
                    eff.block_folds[blk].append(FoldOp(
                        block=blk,
                        op=op,
                        kind='tuple_contains',
                        vid=vid,
                        extra=(eneedle, tuple(eelems), op.negate),
                    ))
                    tr.folded_vids.add(vid)
                    return HANDLED

    # 2. Virtual 2-tuple key lookup (`(k0, k1) in dict_or_frozendict`)
    if op.kind is dict or op.kind is frozendict:
        t = get_t2(st, op.args[0])
        if t is not None and op.args[1] is not op.args[0]:
            vid, r0, r1 = t
            esc = escape_folded_args(ctx, op, (op.args[1], r0, r1), (vid,))
            if esc is not None:
                edct, er0, er1 = esc
                ctx.stepper._record_state_snapshot(blk, op, st)  # noqa: SLF001
                eff.block_folds[blk].append(FoldOp(
                    block=blk,
                    op=op,
                    kind='tuple2_dict',
                    vid=vid,
                    extra=('contains', edct, er0, er1, None, op.kind is frozendict, op.negate),
                ))
                tr.folded_vids.add(vid)
                return HANDLED

    return None


@_guards.on(group='guards')
def _step_is_none(ctx: PeaStepCtx, op: IsNone) -> PeaStepResult | None:
    st = ctx.st
    blk = ctx.blk
    eff = ctx.effects
    tr = ctx.tracker
    arg = op.args[0]

    if arg in st.aliases:
        vid = st.aliases[arg]
        ost = st.objects.get(vid)
        if ost is not None and ost.kind in ('virtual', 'half_virtual'):
            eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=False))
            tr.folded_vids.add(vid)
            return HANDLED

    if arg in st.nullables:
        entry = st.nullables[arg]
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=entry.vid, val=entry.is_none))
        st.folded_vals[op] = (entry.is_none, entry.vid)
        tr.folded_vids.add(entry.vid)
        return HANDLED

    return None


@_guards.on(group='guards')
def _step_is_same(ctx: PeaStepCtx, op: IsSame) -> PeaStepResult | None:
    st = ctx.st
    blk = ctx.blk
    eff = ctx.effects
    tr = ctx.tracker
    lhs, rhs = op.args[0], op.args[1]

    # Nullable `is None`
    if lhs in st.nullables and is_const_none(rhs):
        entry = st.nullables[lhs]
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=entry.vid, val=entry.is_none))
        st.folded_vals[op] = (entry.is_none, entry.vid)
        return HANDLED

    if rhs in st.nullables and is_const_none(lhs):
        entry = st.nullables[rhs]
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=entry.vid, val=entry.is_none))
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
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_bool', vid=va, const_val=(va == vb)))
        tr.folded_vids.add(va)
        tr.folded_vids.add(vb)
        return HANDLED

    if a_virt or b_virt:
        # Fresh unescaped virtual object can never be identical to any pre-existing/escaped object.
        v_hit = check.not_none(va if a_virt else vb)
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_bool', vid=v_hit, const_val=False))
        tr.folded_vids.add(v_hit)
        return HANDLED

    return None


@_guards.on(group='guards')
def _step_type_of(ctx: PeaStepCtx, op: TypeOf) -> PeaStepResult | None:
    st = ctx.st
    if op.args[0] in st.aliases:
        vid = st.aliases[op.args[0]]
        ost = st.objects.get(vid)
        if ost is not None and ost.kind in ('virtual', 'half_virtual'):
            ctx.effects.block_folds[ctx.blk].append(
                FoldOp(block=ctx.blk, op=op, kind='const_ref', vid=vid, const_val=ost.desc.cls),
            )
            ctx.tracker.folded_vids.add(vid)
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
            ctx.effects.block_folds[ctx.blk].append(
                FoldOp(block=ctx.blk, op=op, kind='const_bool', vid=vid, const_val=res),
            )
            ctx.tracker.folded_vids.add(vid)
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
    eff = ctx.effects
    tr = ctx.tracker
    if isinstance(ost.desc, TupleDesc) and (op.kind is None or op.kind is tuple):
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_int', vid=vid, const_val=ost.desc.size))
        tr.folded_vids.add(vid)
        return HANDLED

    if isinstance(ost.desc, ListDesc) and (op.kind is None or op.kind is list):
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_int', vid=vid, const_val=len(ost.fields)))
        tr.folded_vids.add(vid)
        return HANDLED

    if isinstance(ost.desc, DictDesc) and (op.kind is None or op.kind is dict):
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_int', vid=vid, const_val=len(ost.fields)))
        tr.folded_vids.add(vid)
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
    eff = ctx.effects
    tr = ctx.tracker
    if isinstance(ost.desc, TupleDesc):
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=bool(ost.desc.size)))
        tr.folded_vids.add(vid)
        return HANDLED

    if isinstance(ost.desc, (ListDesc, DictDesc)) and ost.fields is not None:
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=bool(ost.fields)))
        tr.folded_vids.add(vid)
        return HANDLED

    if cls_always_truthy(ost.desc.cls):
        eff.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=True))
        tr.folded_vids.add(vid)
        return HANDLED

    return None


GUARD_STEP_RULES: RuleSet[PeaStepCtx, PeaStepResult] = _guards.build()
