"""CFG state merging, IR `Phi` classification, branch narrowing, and cold `Resumed` join cutting for PEA."""
import typing as ta

from .....utils import check
from ....ir.graphs import Block
from ....ir.graphs import Branch
from ....ir.graphs import Jump
from ....ir.ops import BoolNot
from ....ir.ops import CheckBreaker
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import ConstBool
from ....ir.ops import Dup
from ....ir.ops import GuardNoFrameObject
from ....ir.ops import GuardType
from ....ir.ops import IsNone
from ....ir.ops import LoadLocal
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import Resumed
from ....ir.ops import StoreLocal
from ....ir.ops import SwapLocal
from ....ir.reps import Rep
from ....ir.states import FrameState
from ....ir.values import Phi
from ....ir.values import Value
from .cfgindex import PeaCfgIndex
from .effectlog import PeaEffectLog
from .effects import ResumedCut
from .model import AllocDesc
from .model import DictDesc
from .model import FieldKey
from .model import FieldSlot
from .model import LocalBinding
from .model import NullableEntry
from .model import ObjectDesc
from .model import ObjState
from .model import VId
from .model import VirtualState
from .stepcommon import is_const_none
from .stepping import _Stepper
from .tracker import PeaEscapeTracker
from .vtable import VirtualObjectTable


##
# Field representation & layout-key helpers


def field_val_rep(slot: FieldSlot) -> Rep:
    if slot.vid is not None:
        return Rep.REF
    return slot.val.rep or Rep.REF


def preserves_field_order(desc: ObjectDesc) -> bool:
    """True when materializing `desc` must preserve exact attribute/key insertion order."""

    return isinstance(desc, DictDesc) or (isinstance(desc, AllocDesc) and desc.cls.__dictoffset__ != 0)


def fields_layout_key(
        desc: ObjectDesc,
        fields: ta.Mapping[FieldKey, FieldSlot],
) -> ta.Any:
    """Layout compatibility key: unordered key set, or exact insertion order for `DictDesc`/dict-backed `AllocDesc`."""

    if isinstance(desc, DictDesc):
        return tuple(
            (fk, (type(s.meta.obj), s.meta.obj) if isinstance(s.meta, Const) else id(s.meta))
            for fk, s in fields.items()
        )
    if isinstance(desc, AllocDesc) and desc.cls.__dictoffset__ != 0:
        inline_order = tuple(
            (fk, s.meta)
            for fk, s in fields.items()
            if fk[0] == 'f' and not (isinstance(s.meta, tuple) and s.meta[1])
        )
        other_keys = frozenset(
            (fk, s.meta)
            for fk, s in fields.items()
            if not (fk[0] == 'f' and not (isinstance(s.meta, tuple) and s.meta[1]))
        )
        return (inline_order, other_keys)
    return frozenset(fields.keys())


def can_promote_const_to_rep(v: Value, rep: Rep) -> bool:
    if not isinstance(v, Const):
        return False
    if rep is Rep.INT:
        return type(v.obj) is int and -(1 << 59) <= v.obj < (1 << 59)
    if rep is Rep.FLOAT:
        return type(v.obj) is float
    if rep is Rep.BOOL:
        return type(v.obj) is bool
    return False


def merge_field_rep(reps: list[Rep], vals: list[Value]) -> Rep:
    """Choose a common SSA `Rep` for merging field values across CFG edges."""

    non_ref = {r for r in reps if r is not Rep.REF}
    if not non_ref:
        return Rep.REF
    if len(non_ref) == 1:
        target = next(iter(non_ref))
        if all(r is target or can_promote_const_to_rep(v, target) for r, v in zip(reps, vals)):
            return target
    return Rep.REF


##
# State merging, IR Phi classification, and cold `Resumed` join cutting


class _StateMerger:
    """CFG entry-state builder, predecessor merger, IR Phi classifier, and cold `Resumed` join cutter for PEA."""

    def __init__(
            self,
            cfg: PeaCfgIndex,
            vtable: VirtualObjectTable,
            tracker: PeaEscapeTracker,
            effects: PeaEffectLog,
            step: _Stepper,
    ) -> None:
        super().__init__()

        self._cfg = cfg
        self._vtable = vtable
        self._tracker = tracker
        self._effects = effects
        self._step = step

    def apply_branch_narrowing(self, pred: Block, succ: Block, st: VirtualState) -> None:
        """If `pred` ends in `Branch(cond, then, orelse)` testing `NullableEntry.is_none`, narrow `st` along `succ`."""

        term = pred.term
        if not isinstance(term, Branch):
            return
        cond_ent = st.folded_vals.get(term.cond)
        cond = cond_ent[0] if cond_ent is not None else term.cond
        inverted = False
        if isinstance(cond, BoolNot):
            sub_ent = st.folded_vals.get(cond.args[0])
            cond = sub_ent[0] if sub_ent is not None else cond.args[0]
            inverted = True
        is_then = (succ is term.then)
        if succ is term.then and succ is term.orelse:
            return
        cond_is_true = (not is_then) if inverted else is_then

        for val, entry in list(st.nullables.items()):
            if entry.is_none is cond:
                del st.nullables[val]
                if cond_is_true:
                    st.folded_vals[val] = (entry.none_val, entry.vid)
                else:
                    st.aliases[val] = entry.vid
                    self._tracker.folded_vids.add(entry.vid)

        for lidx, lb in list(st.locals_.items()):
            if lb.nullable is not None and lb.nullable.is_none is cond:
                entry = lb.nullable
                if cond_is_true:
                    del st.locals_[lidx]
                else:
                    st.locals_[lidx] = LocalBinding(vid=entry.vid, live_flag=None)

    def build_block_entry_state(self, blk: Block) -> VirtualState | None:
        cfg = self._cfg
        vt = self._vtable
        tr = self._tracker
        eff = self._effects

        if blk is cfg.graph.entry:
            st = VirtualState()
            st.slot_has_real.update(range(cfg.graph.argcount))
            return st

        live_preds = [p for p in blk.preds if p in eff.out_states and p not in tr.skipped_cold_blocks]
        if not live_preds:
            return None

        # Irreducible loop entry: materialize all incoming virtuals on `live_preds` and mark all slots real.
        blk_rpo = cfg.rpo_idx[blk]
        has_irred_back = any(
            p in cfg.rpo_idx and cfg.rpo_idx[p] >= blk_rpo and p not in tr.skipped_cold_blocks
            for p in blk.preds
        )
        if has_irred_back:
            st = self.merge_predecessors(blk, live_preds, skip_ir_phis=True)
            # Drop already-released dead virtuals before materializing loop-live virtuals on `live_preds`,
            # avoiding dead leaked materializations or post-release double-closes at loop preheaders.
            live_vids: set[VId] = set()
            for vid_l, ost_l in st.objects.items():
                if ost_l.kind == 'virtual' and ost_l.live_refs:
                    live_vids.add(vid_l)
            for lb_l in st.locals_.values():
                if lb_l.vid is not None:
                    live_vids.add(lb_l.vid)
                elif lb_l.nullable is not None:
                    live_vids.add(lb_l.nullable.vid)
            for ne_l in st.nullables.values():
                live_vids.add(ne_l.vid)

            dead_cands = {
                vid_d for vid_d, ost_d in st.objects.items()
                if ost_d.kind == 'virtual' and vid_d not in live_vids
            }
            if dead_cands:
                def _propagate_live(seeds: set[VId]) -> None:
                    work_lv = list(seeds)
                    while work_lv:
                        cur_lv = work_lv.pop()
                        ost_lv = st.objects.get(cur_lv)
                        if ost_lv is not None and ost_lv.fields is not None:
                            for sl_lv in ost_lv.fields.values():
                                if sl_lv.vid is not None and sl_lv.vid not in live_vids:
                                    live_vids.add(sl_lv.vid)
                                    work_lv.append(sl_lv.vid)

                _propagate_live(live_vids)
                dead_cands -= live_vids
                if dead_cands:
                    # Defensively keep any virtual whose alias is still referenced in blocks reachable from `blk`.
                    dead_alias_vals = {v_a: vid_a for v_a, vid_a in st.aliases.items() if vid_a in dead_cands}
                    if dead_alias_vals:
                        seen_rb: set[Block] = {blk}
                        work_rb: list[Block] = [blk]
                        revived: set[VId] = set()
                        while work_rb and dead_alias_vals:
                            cur_rb = work_rb.pop()
                            for phi_rb in cur_rb.phis:
                                for inc_rb in phi_rb.incoming:
                                    if (rvid := dead_alias_vals.get(inc_rb)) is not None:
                                        revived.add(rvid)
                            for op_rb in cur_rb.ops:
                                for arg_rb in op_rb.args:
                                    if (rvid := dead_alias_vals.get(arg_rb)) is not None:
                                        revived.add(rvid)
                                if op_rb.state is not None:
                                    for sv_rb in op_rb.state.values():
                                        if (rvid := dead_alias_vals.get(sv_rb)) is not None:
                                            revived.add(rvid)
                            term_rb = cur_rb.term
                            if term_rb is not None:
                                for arg_rb in term_rb.operands():
                                    if (rvid := dead_alias_vals.get(arg_rb)) is not None:
                                        revived.add(rvid)
                                tstate_rb = getattr(term_rb, 'state', None)
                                if tstate_rb is not None:
                                    for sv_rb in tstate_rb.values():
                                        if (rvid := dead_alias_vals.get(sv_rb)) is not None:
                                            revived.add(rvid)
                                for s_rb in term_rb.successors():
                                    if s_rb not in seen_rb:
                                        seen_rb.add(s_rb)
                                        work_rb.append(s_rb)
                        if revived:
                            live_vids.update(revived)
                            _propagate_live(revived)
                            dead_cands -= live_vids
                    for dvid in dead_cands:
                        st.objects.pop(dvid, None)
                    if dead_cands:
                        for val_k in [v_a for v_a, vid_a in st.aliases.items() if vid_a in dead_cands]:
                            st.aliases.pop(val_k, None)

            for vid, ost in list(st.objects.items()):
                if ost.kind == 'virtual':
                    self._step.materialize_on_preds(vid, live_preds, blk, st)
                elif ost.kind == 'half_virtual':
                    if ost.merge_block is not None:
                        vt.rejected_half_virtual.add((ost.desc.alloc_op, ost.merge_block))
                    tr.never_virtual_vids.add(vid)
            for lidx, lb_ir in list(st.locals_.items()):
                if lb_ir.nullable is not None:
                    tr.never_virtual_vids.add(lb_ir.nullable.vid)
                st.locals_.pop(lidx, None)
                st.slot_has_real.add(lidx)
            st.nullables.clear()
            st.slot_has_real.update(range(cfg.graph.nlocalsplus))
            return st

        if len(live_preds) == 1:
            pred = live_preds[0]
            st = eff.out_states[pred].clone()
            self.apply_branch_narrowing(pred, blk, st)
            if blk.phis and len(blk.preds) > 1:
                p_idx = blk.preds.index(pred)
                for phi in blk.phis:
                    inc = phi.incoming[p_idx]
                    if inc in st.aliases:
                        st.aliases[phi] = st.aliases[inc]
                    elif inc in st.nullables:
                        st.nullables[phi] = st.nullables[inc]
            return st

        if len(live_preds) >= 2:
            cut_pred = self.try_resumed_join_cut(blk, live_preds)
            if cut_pred is not None:
                rem_preds = [p for p in live_preds if p is not cut_pred]
                if len(rem_preds) == 1:
                    hot_pred = rem_preds[0]
                    st = eff.out_states[hot_pred].clone()
                    self.apply_branch_narrowing(hot_pred, blk, st)
                    h_idx = blk.preds.index(hot_pred)
                    for phi in blk.phis:
                        inc = phi.incoming[h_idx]
                        if inc in st.aliases:
                            st.aliases[phi] = st.aliases[inc]
                        elif inc in st.nullables:
                            st.nullables[phi] = st.nullables[inc]
                        elif inc in st.folded_vals:
                            st.folded_vals[phi] = st.folded_vals[inc]
                    return st
                return self.merge_predecessors(blk, rem_preds)

        return self.merge_predecessors(blk, live_preds)

    ##
    # Predecessor state merging

    def merge_virtual_fields(
            self,
            blk: Block,
            vid: VId,
            live_preds: list[Block],
            osts: list[ObjState],
    ) -> dict[FieldKey, FieldSlot] | None:
        """
        Merge fields across `osts` (same `vid` or compatible objects), emitting `SyntheticPhi`s where values differ.
        """

        first_fields = osts[0].fields
        if first_fields is None:
            return None
        layout_key = fields_layout_key(osts[0].desc, first_fields)
        if not all(o.fields is not None and fields_layout_key(o.desc, o.fields) == layout_key for o in osts[1:]):
            return None

        out: dict[FieldKey, FieldSlot] = {}
        iter_keys = (
            list(first_fields.keys())
            if preserves_field_order(osts[0].desc) else
            sorted(first_fields.keys(), key=str)
        )
        for fk in iter_keys:
            slots = [o.fields[fk] for o in osts]  # type: ignore[index]
            if all(s.vid is not None and s.vid == slots[0].vid for s in slots):
                out[fk] = slots[0].clone()
                continue
            if any(s.vid is not None for s in slots):
                return None
            if all(s.val is slots[0].val for s in slots):
                out[fk] = slots[0].clone()
                continue
            vals = [s.val for s in slots]
            reps = [field_val_rep(s) for s in slots]
            mrep = merge_field_rep(reps, vals)
            sp = self._effects.add_synth_phi(
                blk,
                mrep,
                slots[0].val.type if mrep is Rep.REF and all(s.val.type is slots[0].val.type for s in slots) else None,
                list(zip(live_preds, vals)),
                vid=vid,
            )
            out[fk] = FieldSlot(
                val=sp.placeholder,
                owned=(mrep is Rep.REF),
                meta=slots[0].meta,
            )
        return out

    def _merge_common_objects(
            self,
            blk: Block,
            live_preds: list[Block],
            pred_states: list[VirtualState],
            merged: VirtualState,
    ) -> None:
        vt = self._vtable
        tr = self._tracker
        eff = self._effects
        common_vids = set(pred_states[0].objects.keys())
        for ps in pred_states[1:]:
            common_vids &= set(ps.objects.keys())

        for vid in sorted(common_vids):
            osts = [ps.objects[vid] for ps in pred_states]
            desc = osts[0].desc
            kinds = [o.kind for o in osts]

            if all(k == 'virtual' for k in kinds):
                mfields = self.merge_virtual_fields(blk, vid, live_preds, osts)
                if mfields is not None:
                    merged.objects[vid] = ObjState(
                        vid=vid,
                        desc=desc,
                        kind='virtual',
                        fields=mfields,
                        live_refs=set().union(*(o.live_refs for o in osts)),
                    )
                else:
                    self._step.materialize_on_preds(vid, live_preds, blk, merged)

            elif all(k == 'escaped' for k in kinds):
                mvals = [o.mat_val for o in osts]
                if all(mv is not None and mv is mvals[0] for mv in mvals):
                    mval = mvals[0]
                elif all(mv is not None for mv in mvals):
                    sp = eff.add_synth_phi(
                        blk,
                        Rep.REF,
                        desc.cls,
                        [(p, mv) for p, mv in zip(live_preds, mvals) if mv is not None],
                        vid=vid,
                    )
                    mval = sp.placeholder
                else:
                    mval = None
                all_clean = all(not o.clobbered and o.fields is not None for o in osts)
                mfields = self.merge_virtual_fields(blk, vid, live_preds, osts) if all_clean else None
                merged.objects[vid] = ObjState(
                    vid=vid,
                    desc=desc,
                    kind='escaped',
                    fields=mfields,
                    mat_val=mval,
                    clobbered=(mfields is None),
                )

            elif all(k == 'half_virtual' for k in kinds):
                mblk_hv = osts[0].merge_block
                all_have_fields = all(not o.clobbered and o.fields is not None for o in osts)
                mfields = (
                    self.merge_virtual_fields(blk, vid, live_preds, osts)
                    if (
                        mblk_hv is not None and
                        all(o.merge_block is mblk_hv for o in osts) and
                        (desc.alloc_op, mblk_hv) not in vt.no_half_virtual and
                        all_have_fields
                    )
                    else None
                )
                if mfields is not None:
                    merged.objects[vid] = ObjState(
                        vid=vid,
                        desc=desc,
                        kind='half_virtual',
                        fields=mfields,
                        merge_block=mblk_hv,
                        edge_states=osts[0].edge_states,
                        live_refs=set().union(*(o.live_refs for o in osts)),
                    )
                    tr.folded_vids.add(vid)
                else:
                    for o in osts:
                        if o.merge_block is not None:
                            vt.rejected_half_virtual.add((desc.alloc_op, o.merge_block))
                    tr.never_virtual_vids.add(vid)

            elif any(k == 'half_virtual' for k in kinds):
                for o in osts:
                    if o.kind == 'half_virtual' and o.merge_block is not None:
                        vt.rejected_half_virtual.add((desc.alloc_op, o.merge_block))
                tr.never_virtual_vids.add(vid)

            else:
                allow_hv = (desc.alloc_op, blk) not in vt.no_half_virtual
                all_have_fields = allow_hv and all(not o.clobbered and o.fields is not None for o in osts)
                mfields = self.merge_virtual_fields(blk, vid, live_preds, osts) if all_have_fields else None
                if mfields is not None:
                    edge_st: dict[
                        Block,
                        tuple[
                            ta.Literal['virtual', 'escaped'],
                            Value | None,
                            dict[FieldKey, FieldSlot] | None,
                        ],
                    ] = {}
                    for p, o in zip(live_preds, osts):
                        ek: ta.Literal['virtual', 'escaped'] = 'virtual' if o.kind == 'virtual' else 'escaped'
                        edge_st[p] = (ek, o.mat_val, o.fields)
                    merged.objects[vid] = ObjState(
                        vid=vid,
                        desc=desc,
                        kind='half_virtual',
                        fields=mfields,
                        merge_block=blk,
                        edge_states=edge_st,
                        live_refs=set().union(*(o.live_refs for o in osts if o.kind == 'virtual')),
                    )
                    tr.folded_vids.add(vid)
                else:
                    self._step.materialize_on_preds(vid, live_preds, blk, merged)

    def _materialize_virtual_local_edges(
            self,
            blk: Block,
            lidx: int,
            live_preds: list[Block],
            pred_states: list[VirtualState],
            lbs: list[LocalBinding | None],
            merged: VirtualState,
    ) -> None:
        vt = self._vtable
        tr = self._tracker
        for p, ps, lb in zip(live_preds, pred_states, lbs):
            if lb is None or lb.vid is None:
                continue
            post = ps.objects.get(lb.vid)
            if post is not None and post.kind == 'virtual':
                p_entries = [(li, lb_i) for li, lb_i in ps.locals_.items() if lb_i.vid == lb.vid]
                if any(lb_i.live_flag is not None for _, lb_i in p_entries):
                    tr.never_virtual_vids.add(lb.vid)
                    continue
                p_locs = tuple(sorted(li for li, _ in p_entries))
                self._step.materialize_object(
                    lb.vid,
                    p,
                    None,
                    ps,
                    state=None,
                    into_locals=p_locs,
                    is_edge_mat=True,
                    edge_target=blk,
                )
                for li in p_locs:
                    ps.locals_.pop(li, None)
                    ps.slot_has_real.add(li)
                    merged.slot_has_real.add(li)
            elif post is not None and post.kind == 'half_virtual':
                if post.merge_block is not None:
                    vt.rejected_half_virtual.add((post.desc.alloc_op, post.merge_block))
                tr.never_virtual_vids.add(lb.vid)

    def _merge_locals(
            self,
            blk: Block,
            live_preds: list[Block],
            pred_states: list[VirtualState],
            merged: VirtualState,
            merged_vid_map: dict[tuple[VId, ...], VId],
    ) -> None:
        cfg = self._cfg
        vt = self._vtable
        tr = self._tracker
        eff = self._effects
        all_locals: set[int] = set()
        for ps in pred_states:
            all_locals.update(ps.locals_.keys())

        def _merge_live_flags(target_vid: VId, cur_lbs: list[LocalBinding | None]) -> Value | None:
            flags = [lb.live_flag for lb in cur_lbs if lb is not None]
            if all(f is None for f in flags):
                return None
            if all(f is flags[0] for f in flags):
                return flags[0]
            flag_inc = [
                (p, f if f is not None else cfg.const_bool_val(True))
                for p, f in zip(live_preds, flags)
            ]
            return eff.add_synth_phi(blk, Rep.BOOL, bool, flag_inc, vid=target_vid).placeholder

        for lidx in sorted(all_locals):
            lbs = [ps.locals_.get(lidx) for ps in pred_states]
            if all(lb is not None and lb.vid is not None for lb in lbs):
                vids_seq = tuple(check.not_none(lb.vid) for lb in lbs if lb is not None)
                vids_l = set(vids_seq)

                if len(vids_l) == 1:
                    vid = next(iter(vids_l))
                    ost = merged.objects.get(vid)
                    if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                        merged.locals_[lidx] = LocalBinding(vid=vid, live_flag=_merge_live_flags(vid, lbs))
                        continue

                elif vids_seq in merged_vid_map:
                    mv_vid = merged_vid_map[vids_seq]
                    mv_ost = merged.objects.get(mv_vid)
                    if mv_ost is not None and mv_ost.kind in ('virtual', 'half_virtual'):
                        merged.locals_[lidx] = LocalBinding(vid=mv_vid, live_flag=_merge_live_flags(mv_vid, lbs))
                        continue

                else:
                    v_osts_l = [ps.objects.get(v) for ps, v in zip(pred_states, vids_seq)]
                    if (
                        all(o is not None and o.kind == 'virtual' and o.fields is not None for o in v_osts_l) and
                        all(
                            o.desc.merge_key() == v_osts_l[0].desc.merge_key()  # type: ignore[union-attr]
                            for o in v_osts_l[1:]
                        ) and
                        self._vids_exclusively_owned_for_merge(blk, live_preds, pred_states, merged, vids_seq)
                    ):
                        mv_vid = vt.alloc_vid(v_osts_l[0].desc, def_block=blk)  # type: ignore[union-attr]
                        mfields_l = self.merge_virtual_fields(
                            blk,
                            mv_vid,
                            live_preds,
                            ta.cast(list[ObjState], v_osts_l),
                        )
                        if mfields_l is not None:
                            merged.objects[mv_vid] = ObjState(
                                vid=mv_vid,
                                desc=v_osts_l[0].desc,  # type: ignore[union-attr]
                                kind='virtual',
                                fields=mfields_l,
                            )
                            merged_vid_map[vids_seq] = mv_vid
                            src_t = tuple(dict.fromkeys(vids_seq))
                            tr.coupled_vids.append((mv_vid, src_t))
                            eff.block_merge_couplings[blk].append((mv_vid, src_t))
                            tr.folded_vids.add(mv_vid)
                            for sv in vids_l:
                                tr.folded_vids.add(sv)
                            merged.locals_[lidx] = LocalBinding(vid=mv_vid, live_flag=_merge_live_flags(mv_vid, lbs))
                            continue

                if cfg.local_dead_at_block(lidx, blk):
                    continue
                self._materialize_virtual_local_edges(blk, lidx, live_preds, pred_states, lbs, merged)

            elif any(lb is not None and lb.vid is not None for lb in lbs):
                virt_vids = {lb.vid for lb in lbs if lb is not None and lb.vid is not None}
                if len(virt_vids) == 1:
                    vid = check.not_none(next(iter(virt_vids)))
                    ost = merged.objects.get(vid)
                    if ost is not None and ost.kind == 'half_virtual':
                        flag_inc = [
                            (
                                p,
                                (lb.live_flag if lb.live_flag is not None else cfg.const_bool_val(True))
                                if (lb is not None and lb.vid == vid) else cfg.const_bool_val(False),
                            )
                            for p, lb in zip(live_preds, lbs)
                        ]
                        lphi = eff.add_synth_phi(blk, Rep.BOOL, bool, flag_inc, vid=vid)
                        merged.locals_[lidx] = LocalBinding(vid=vid, live_flag=lphi.placeholder)
                        continue

                if cfg.local_dead_at_block(lidx, blk):
                    continue
                self._materialize_virtual_local_edges(blk, lidx, live_preds, pred_states, lbs, merged)

            elif all(lb is not None and lb.nullable is not None for lb in lbs):
                entries = {lb.nullable for lb in lbs if lb is not None}
                if len(entries) == 1:
                    merged.locals_[lidx] = LocalBinding(nullable=next(iter(entries)))
                else:
                    for lb in lbs:
                        if lb is not None and lb.nullable is not None:
                            tr.never_virtual_vids.add(lb.nullable.vid)

            elif any(lb is not None and lb.nullable is not None for lb in lbs):
                for lb in lbs:
                    if lb is not None and lb.nullable is not None:
                        tr.never_virtual_vids.add(lb.nullable.vid)

    def _rollback_merge_effects(
            self,
            blk: Block,
            n_phis: int,
            n_phi_rw: int,
            n_dead_phis: int,
            n_couplings: int,
            n_tr_coupled: int,
    ) -> None:
        eff = self._effects
        vtable = self._vtable
        tracker = self._tracker

        for sp in eff.block_phis[blk][n_phis:]:
            eff.placeholders.pop(sp.placeholder, None)
        del eff.block_phis[blk][n_phis:]
        del eff.block_phi_rewrites[blk][n_phi_rw:]
        del eff.block_dead_phis[blk][n_dead_phis:]

        stale_couplings = eff.block_merge_couplings[blk][n_couplings:]
        if stale_couplings:
            for mvid, _ in stale_couplings:
                vtable.descs.pop(mvid, None)
                vtable.vid_def_block.pop(mvid, None)
                tracker.folded_vids.discard(mvid)
                tracker.never_virtual_vids.discard(mvid)
            del eff.block_merge_couplings[blk][n_couplings:]
        del tracker.coupled_vids[n_tr_coupled:]

    def merge_predecessors(
            self,
            blk: Block,
            live_preds: list[Block],
            *,
            skip_ir_phis: bool = False,
    ) -> VirtualState:
        """Merge abstract states from `live_preds` into a unified `VirtualState` at `blk`."""

        eff = self._effects
        tr = self._tracker
        n_phis = len(eff.block_phis[blk])
        n_phi_rw = len(eff.block_phi_rewrites[blk])
        n_dead_phis = len(eff.block_dead_phis[blk])
        n_couplings = len(eff.block_merge_couplings[blk])
        n_tr_coupled = len(tr.coupled_vids)
        edge_mat_no_local: set[tuple[Block, VId]] = set()

        while True:
            merged = VirtualState()
            pred_states = [eff.edge_out_state(p, blk) for p in live_preds]

            for ps in pred_states:
                merged.slot_has_real.update(ps.slot_has_real)

            self._merge_common_objects(blk, live_preds, pred_states, merged)
            pre_kinds = {
                vid: tuple(ps.objects[vid].kind if vid in ps.objects else None for ps in pred_states)
                for vid in merged.objects
            }

            common_aliases = set(pred_states[0].aliases.keys())
            for ps in pred_states[1:]:
                common_aliases &= set(ps.aliases.keys())
            for val in common_aliases:
                vids = {ps.aliases[val] for ps in pred_states}
                if len(vids) == 1:
                    vid = next(iter(vids))
                    if vid in merged.objects:
                        merged.aliases[val] = vid

            merged_vid_map: dict[tuple[VId, ...], VId] = {}
            if not skip_ir_phis:
                for phi in blk.phis:
                    self._merge_ir_phi(
                        blk,
                        phi,
                        live_preds,
                        pred_states,
                        merged,
                        merged_vid_map,
                        edge_mat_no_local,
                    )

            self._merge_locals(blk, live_preds, pred_states, merged, merged_vid_map)

            # If `_merge_ir_phi` or `_merge_locals` edge-materialized a `vid` (or nested virtual) that was already
            # merged as virtual/half_virtual in `merged.objects`, re-run the merge on the updated predecessor states so
            # `merged.objects`, earlier Phis, and locals see the true post-materialization state. Transitions are
            # monotone (`virtual -> escaped`), so this converges in <= len(pre_kinds) + 1 iterations.
            changed = any(
                tuple(ps.objects[vid].kind if vid in ps.objects else None for ps in pred_states) != pk
                for vid, pk in pre_kinds.items()
            )
            if not changed:
                return merged

            self._rollback_merge_effects(blk, n_phis, n_phi_rw, n_dead_phis, n_couplings, n_tr_coupled)

    ##
    # IR Phi classification

    def _vids_exclusively_owned_for_merge(
            self,
            blk: Block,
            live_preds: list[Block],
            pred_states: list[VirtualState],
            merged: VirtualState,
            vids_seq: tuple[VId | None, ...],
            *,
            for_nullable: bool = False,
    ) -> bool:
        """
        True iff merging source virtual `VId`s `vids_seq` into a fresh unified virtual at `blk` preserves exact
        aliasing, mutation visibility, and object identity (`is`).

        Allocating a fresh merged `VId` (or nullable wrapper `ObjState`) is sound only when no source `sv` already
        survives independently in `merged.objects`, no source `sv` is referenced through another virtual object's
        field slot or nullable entry on its predecessor edge, and every other IR `Phi` or live frame local at `blk`
        touching any source `sv` shares the exact same `vids_seq`.
        """

        cfg = self._cfg
        src_vids = {v for v in vids_seq if v is not None}
        if not src_vids:
            return False

        if any(sv in merged.objects for sv in src_vids):
            return False

        for ps, sv in zip(pred_states, vids_seq):
            if sv is None:
                continue
            for o in ps.objects.values():
                if o.fields is not None:
                    for sl in o.fields.values():
                        if sl.vid == sv:
                            return False
            for ne in ps.nullables.values():
                if ne.vid == sv:
                    return False

        pred_idx = {p: i for i, p in enumerate(blk.preds)}
        for other_phi in blk.phis:
            other_seq = tuple(
                ps.aliases.get(other_phi.incoming[pred_idx[p]])
                for p, ps in zip(live_preds, pred_states)
            )
            if any(ov in src_vids for ov in other_seq):
                if other_seq != vids_seq:
                    return False

        all_locals: set[int] = set()
        for ps in pred_states:
            all_locals.update(ps.locals_.keys())
        for lidx in all_locals:
            if cfg.local_dead_at_block(lidx, blk):
                continue
            l_seq = tuple(
                (lb.vid if lb.vid is not None else (lb.nullable.vid if lb.nullable is not None else None))
                if (lb := ps.locals_.get(lidx)) is not None else None
                for ps in pred_states
            )
            if any(lv in src_vids for lv in l_seq):
                if for_nullable or l_seq != vids_seq:
                    return False

        return True

    def _try_merge_compatible_virtual_phi(
            self,
            blk: Block,
            phi: Phi,
            live_preds: list[Block],
            pred_states: list[VirtualState],
            incs: list[Value],
            vids_seq: tuple[VId, ...],
            merged: VirtualState,
            merged_vid_map: dict[tuple[VId, ...], VId],
    ) -> bool:
        vt = self._vtable
        tr = self._tracker
        eff = self._effects

        if vids_seq in merged_vid_map:
            mv_vid = merged_vid_map[vids_seq]
            merged.aliases[phi] = mv_vid
            if any(
                (po := ps.objects.get(sv)) is not None and inc_i in po.live_refs
                for ps, sv, inc_i in zip(pred_states, vids_seq, incs)
            ):
                merged.objects[mv_vid].live_refs.add(phi)
            eff.block_dead_phis[blk].append((mv_vid, blk, phi))
            tr.folded_vids.add(mv_vid)
            return True

        if not self._vids_exclusively_owned_for_merge(blk, live_preds, pred_states, merged, vids_seq):
            return False

        v_osts_c = [ps.objects.get(v) for ps, v in zip(pred_states, vids_seq)]
        if not (
            all(o is not None and o.kind == 'virtual' and o.fields is not None for o in v_osts_c) and
            all(
                o.desc.merge_key() == v_osts_c[0].desc.merge_key()  # type: ignore[union-attr]
                for o in v_osts_c[1:]
            )
        ):
            return False

        mv_vid = vt.alloc_vid(v_osts_c[0].desc, def_block=blk)  # type: ignore[union-attr]
        mfields_c = self.merge_virtual_fields(blk, mv_vid, live_preds, ta.cast(list[ObjState], v_osts_c))
        if mfields_c is None:
            return False

        merged.objects[mv_vid] = ObjState(
            vid=mv_vid,
            desc=v_osts_c[0].desc,  # type: ignore[union-attr]
            kind='virtual',
            fields=mfields_c,
            live_refs={phi},
        )
        merged.aliases[phi] = mv_vid
        merged_vid_map[vids_seq] = mv_vid
        src_t_p = tuple(dict.fromkeys(vids_seq))
        tr.coupled_vids.append((mv_vid, src_t_p))
        eff.block_merge_couplings[blk].append((mv_vid, src_t_p))
        eff.block_dead_phis[blk].append((mv_vid, blk, phi))
        tr.folded_vids.add(mv_vid)
        for sv in set(vids_seq):
            tr.folded_vids.add(sv)
        return True

    def _try_merge_nullable_phi(
            self,
            blk: Block,
            phi: Phi,
            live_preds: list[Block],
            pred_states: list[VirtualState],
            incs: list[Value],
            vids: list[VId | None],
            merged: VirtualState,
    ) -> bool:
        cfg = self._cfg
        vt = self._vtable
        tr = self._tracker
        eff = self._effects

        virt_indices = [i for i, v in enumerate(vids) if v is not None]
        none_indices = [i for i, v in enumerate(vids) if v is None and is_const_none(incs[i])]
        if len(virt_indices) + len(none_indices) != len(live_preds) or not none_indices:
            return False

        if not self._vids_exclusively_owned_for_merge(
            blk, live_preds, pred_states, merged, tuple(vids), for_nullable=True,
        ):
            return False

        v_osts = [pred_states[i].objects[vids[i]] for i in virt_indices]  # type: ignore[index]
        if not (
            all(o.kind == 'virtual' and o.fields is not None for o in v_osts) and
            all(o.desc.merge_key() == v_osts[0].desc.merge_key() for o in v_osts[1:]) and
            all(
                o.fields is not None and
                v_osts[0].fields is not None and
                fields_layout_key(o.desc, o.fields) == fields_layout_key(v_osts[0].desc, v_osts[0].fields)
                for o in v_osts[1:]
            )
        ):
            return False

        if len({o.vid for o in v_osts}) == 1:
            nv_vid = v_osts[0].vid
            nv_desc = v_osts[0].desc
        else:
            nv_vid = vt.alloc_vid(v_osts[0].desc, def_block=blk)
            nv_desc = v_osts[0].desc

        fkeys = (
            list(v_osts[0].fields.keys())  # type: ignore[union-attr]
            if preserves_field_order(nv_desc) else
            sorted(v_osts[0].fields.keys(), key=str)  # type: ignore[union-attr]
        )
        nv_fields: dict[FieldKey, FieldSlot] = {}
        for fk in fkeys:
            v_slots = [o.fields[fk] for o in v_osts]  # type: ignore[index]
            if any(s.vid is not None for s in v_slots):
                return False
            if (
                all(s.val is v_slots[0].val for s in v_slots) and
                cfg.val_dominates(v_slots[0].val, blk)
            ):
                nv_fields[fk] = v_slots[0].clone()
            else:
                v_reps = [field_val_rep(s) for s in v_slots]
                v_vals = [s.val for s in v_slots]
                mrep = merge_field_rep(v_reps, v_vals)
                dummy = cfg.dummy_val(mrep)
                vi_map = dict(zip(virt_indices, v_slots))
                inc_pairs = [
                    (p, vi_map[pi].val if pi in vi_map else dummy)
                    for pi, p in enumerate(live_preds)
                ]
                sp = eff.add_synth_phi(
                    blk,
                    mrep,
                    v_slots[0].val.type if mrep is Rep.REF else None,
                    inc_pairs,
                    vid=nv_vid,
                )
                nv_fields[fk] = FieldSlot(
                    val=sp.placeholder,
                    owned=(mrep is Rep.REF),
                    meta=v_slots[0].meta,
                )

        is_none_inc = [
            (p, cfg.const_bool_val(pi in none_indices))
            for pi, p in enumerate(live_preds)
        ]
        is_none_phi = eff.add_synth_phi(blk, Rep.BOOL, bool, is_none_inc, vid=nv_vid)
        merged.objects[nv_vid] = ObjState(
            vid=nv_vid,
            desc=nv_desc,
            kind='virtual',
            fields=nv_fields,
        )
        merged.nullables[phi] = NullableEntry(
            is_none=is_none_phi.placeholder,
            vid=nv_vid,
            none_val=Const(obj=None, rep=Rep.REF, type=type(None)),
            merge_block=blk,
        )
        src_t_n = tuple(dict.fromkeys(o.vid for o in v_osts))
        tr.coupled_vids.append((nv_vid, src_t_n))
        eff.block_merge_couplings[blk].append((nv_vid, src_t_n))
        eff.block_dead_phis[blk].append((nv_vid, blk, phi))
        tr.folded_vids.add(nv_vid)
        for o in v_osts:
            tr.folded_vids.add(o.vid)
        return True

    def _merge_ir_phi(
            self,
            blk: Block,
            phi: Phi,
            live_preds: list[Block],
            pred_states: list[VirtualState],
            merged: VirtualState,
            merged_vid_map: dict[tuple[VId, ...], VId],
            edge_mat_no_local: set[tuple[Block, VId]],
    ) -> None:
        tr = self._tracker
        eff = self._effects
        pred_idx = {p: i for i, p in enumerate(blk.preds)}
        incs = [phi.incoming[pred_idx[p]] for p in live_preds]
        vids = [ps.aliases.get(inc) for ps, inc in zip(pred_states, incs)]

        if all(v is not None and v == vids[0] for v in vids):
            vid = check.not_none(vids[0])
            if vid in merged.objects:
                merged.aliases[phi] = vid
                if merged.objects[vid].kind in ('virtual', 'half_virtual'):
                    m_ost = merged.objects[vid]
                    if any(
                        (po := ps.objects.get(vid)) is not None and inc_i in po.live_refs
                        for ps, inc_i in zip(pred_states, incs)
                    ):
                        for inc_i in incs:
                            m_ost.live_refs.discard(inc_i)
                        m_ost.live_refs.add(phi)
                    eff.block_dead_phis[blk].append((vid, blk, phi))
                elif merged.objects[vid].mat_val is not None:
                    for p, ps, inc_i in zip(live_preds, pred_states, incs):
                        post = ps.objects.get(vid)
                        if post is not None and post.mat_val is not None:
                            need_dup = (p, vid) not in edge_mat_no_local and isinstance(inc_i, Dup)
                            eff.block_phi_rewrites[blk].append((vid, phi, p, post.mat_val, need_dup))
            return

        if phi.rep is Rep.REF and all(v is not None for v in vids):
            vids_seq = tuple(check.not_none(v) for v in vids)
            if self._try_merge_compatible_virtual_phi(blk, phi, live_preds, pred_states, incs, vids_seq, merged, merged_vid_map):  # noqa: E501
                return

        if phi.rep is Rep.REF and any(v is not None for v in vids):
            if self._try_merge_nullable_phi(blk, phi, live_preds, pred_states, incs, vids, merged):
                return

        for p, ps, inc, vid_m in zip(live_preds, pred_states, incs, vids):
            if vid_m is not None:
                ost = ps.objects.get(vid_m)
                if ost is not None and ost.kind == 'virtual':
                    p_locs = tuple(sorted(li for li, lb in ps.locals_.items() if lb.vid == vid_m))
                    if not p_locs:
                        edge_mat_no_local.add((p, vid_m))
                    mval = self._step.materialize_object(
                        vid_m,
                        p,
                        None,
                        ps,
                        state=None,
                        into_locals=p_locs,
                        is_edge_mat=True,
                        edge_target=blk,
                    )
                    for li in p_locs:
                        ps.locals_.pop(li, None)
                        ps.slot_has_real.add(li)
                        merged.slot_has_real.add(li)
                    eff.block_phi_rewrites[blk].append(
                        (vid_m, phi, p, mval, bool(p_locs) and isinstance(inc, Dup)),
                    )
                elif ost is not None and ost.kind == 'escaped' and ost.mat_val is not None:
                    eff.block_phi_rewrites[blk].append(
                        (vid_m, phi, p, ost.mat_val, (p, vid_m) not in edge_mat_no_local and isinstance(inc, Dup)),
                    )
            elif inc in ps.nullables:
                tr.never_virtual_vids.add(ps.nullables[inc].vid)

    ##
    # Cold `Resumed` spliced-call/ctor join cutting

    def try_resumed_join_cut(self, b_join: Block, live_preds: list[Block]) -> Block | None:
        """
        Detect a spliced-call/ctor merge (2 or more preds, e.g. `phi(virtual_val, Resumed)` or
        `phi(Const(None), virtual_val, Resumed)`) whose cold `p_cold` `Resumed` block can be redirected straight
        to `Leave`. Returns `p_cold` if cut, else `None`.
        """

        cfg = self._cfg
        tr = self._tracker
        eff = self._effects

        if len(b_join.preds) < 2 or len(live_preds) != len(b_join.preds):
            return None
        if not all(isinstance(p.term, Jump) and p.term.target is b_join for p in live_preds):
            return None

        for phi in b_join.phis:
            cold_cand: list[tuple[int, Block, Value]] = []
            virt_arms: list[tuple[int, Block, Value, VId]] = []
            other_non_none = False
            for idx, p in enumerate(b_join.preds):
                inc = phi.incoming[idx]
                pst = eff.out_states[p]
                if isinstance(inc, Resumed) and p.ops and p.ops[0] is inc:
                    cold_cand.append((idx, p, inc))
                elif inc in pst.aliases:
                    vid_i = pst.aliases[inc]
                    ost_i = pst.objects.get(vid_i)
                    if ost_i is not None and ost_i.kind == 'virtual':
                        virt_arms.append((idx, p, inc, vid_i))
                    else:
                        other_non_none = True
                elif is_const_none(inc):
                    pass
                else:
                    other_non_none = True

            if len(cold_cand) != 1 or not virt_arms or other_non_none:
                continue

            cold_idx, cold_p, cold_v = cold_cand[0]
            hot_idx, _, hot_v, hot_vid = virt_arms[0]
            hot_vals_set = {hv for _, _, hv, _ in virt_arms}
            if any(q.incoming[cold_idx] in hot_vals_set for q in b_join.phis):
                continue

            cut = self._plan_resumed_cut(hot_vid, b_join, hot_idx, cold_p, phi, hot_v, cold_v)
            if cut is not None:
                cut.vids = tuple(dict.fromkeys(v_i for _, _, _, v_i in virt_arms))
                tr.resumed_cuts[cold_p] = cut
                tr.skipped_cold_blocks.add(cold_p)
                for _, _, _, v_i in virt_arms:
                    tr.folded_vids.add(v_i)
                return cold_p

        # 2+ pred cold `Resumed` merge (phi-less void/setter OR non-virtual return phi from a spliced method,
        # including multi-return spliced callees with >= 2 hot arms) where a live virtual object on a hot arm
        # was mutated or exposed inside the spliced call.
        if len(b_join.preds) >= 2:
            for cold_idx, cold_p in enumerate(b_join.preds):
                if not (cold_p.ops and isinstance(cold_p.ops[0], Resumed)):
                    continue
                if len(cold_p.preds) != 1:
                    continue
                cpred = cold_p.preds[0]
                if not (
                    isinstance(cpred.term, Branch) and
                    cpred.term.orelse is cold_p and
                    isinstance(cpred.term.cond, ConstBool) and
                    cpred.term.cond.value
                ):
                    continue
                hot_arms = [(idx, p) for idx, p in enumerate(b_join.preds) if idx != cold_idx]
                pst_cold = eff.out_states[cold_p]
                exposed_cold = eff.exposed_at_resumed(cold_p)
                mut_vids: list[VId] = []
                hot_idx = hot_arms[0][0]
                for h_idx, hot_p in hot_arms:
                    pst_hot = eff.out_states[hot_p]
                    for vid_h, ost_h in pst_hot.objects.items():
                        if ost_h.kind != 'virtual' or vid_h in tr.never_virtual_vids:
                            continue
                        ost_c = pst_cold.objects.get(vid_h)
                        mut_blks = tr.vid_mutated_blocks.get(vid_h)
                        needs_cut = (
                            ost_c is None or
                            ost_c.kind != 'virtual' or
                            bool(mut_blks and any(not cfg.doms(mb, cold_p) for mb in mut_blks)) or
                            vid_h in exposed_cold
                        )
                        if needs_cut:
                            if not mut_vids:
                                hot_idx = h_idx
                            if vid_h not in mut_vids:
                                mut_vids.append(vid_h)
                if not mut_vids:
                    continue
                cut = self._plan_resumed_cut(mut_vids[0], b_join, hot_idx, cold_p, None, None, cold_p.ops[0])
                if cut is not None:
                    cut.vids = tuple(mut_vids)
                    tr.resumed_cuts[cold_p] = cut
                    tr.skipped_cold_blocks.add(cold_p)
                    tr.folded_vids.update(mut_vids)
                    return cold_p

        return None

    def _plan_resumed_cut(
            self,
            vid: VId,
            b_join: Block,
            hot_idx: int,
            p_cold: Block,
            join_phi: Phi | None,
            hot_v: Value | None,
            cold_v: Value,
    ) -> ResumedCut | None:
        pst_cold = self._effects.out_states.get(p_cold)

        def _has_virt_ref(st_chk: FrameState, *, forbid_phi: bool = False) -> bool:
            for v in st_chk.values():
                if (hot_v is not None and v is hot_v) or (forbid_phi and join_phi is not None and v is join_phi):
                    return True
                if pst_cold is not None and v in pst_cold.aliases:
                    v_id = pst_cold.aliases[v]
                    v_ost = pst_cold.objects.get(v_id)
                    if v_ost is not None and v_ost.kind in ('virtual', 'half_virtual'):
                        return True
                if pst_cold is not None and v in pst_cold.nullables:
                    return True
            return False

        # Mode 1 ('cut'): cut inside `p_cold` at `CheckBreaker`, `GuardNoFrameObject`, or `GuardType(cold_v)`.
        for k_c in range(1, len(p_cold.ops)):
            cop = p_cold.ops[k_c]
            if (
                isinstance(cop, (CheckBreaker, GuardNoFrameObject)) or
                (isinstance(cop, GuardType) and cop.args[0] is cold_v)
            ):
                if (
                    cop.state is not None and
                    not _has_virt_ref(cop.state) and
                    all(
                        isinstance(tail_op, (CheckBreaker, GuardNoFrameObject)) or
                        (isinstance(tail_op, GuardType) and tail_op.args[0] is cold_v)
                        for tail_op in p_cold.ops[k_c:]
                    )
                ):
                    return ResumedCut(
                        vid=vid,
                        mode='cut',
                        b_join=b_join,
                        hot_idx=hot_idx,
                        p_cold=p_cold,
                        join_phi=join_phi,
                        cut_idx=k_c,
                    )
                break
            if not (isinstance(cop, Close) or (isinstance(cop, Release) and not cop.observed)):
                break

        if join_phi is None:
            return None

        if not all(
            isinstance(cop, Close) or (isinstance(cop, Release) and not cop.observed)
            for cop in p_cold.ops[1:]
        ):
            return None

        # Mode 2a ('join_leave'): pure prefix + leaving op in `b_join`.
        prefix: list[Op] = []
        gt: Op | None = None
        for op in b_join.ops:
            if (isinstance(op, LoadLocal) and op.state is None) or isinstance(op, (Const, Null)):
                prefix.append(op)
                continue
            if op.state is not None:
                gt = op
            break
        if (
            gt is not None and
            gt.state is not None and
            gt.state.callee is None and
            not gt.state.pending and
            not _has_virt_ref(gt.state)
        ):
            join_defs: set[Value] = set(b_join.ops)
            prefix_set: set[Value] = set(prefix)
            if all(v not in join_defs or v in prefix_set for v in gt.state.values()):
                return ResumedCut(
                    vid=vid,
                    mode='join_leave',
                    b_join=b_join,
                    hot_idx=hot_idx,
                    p_cold=p_cold,
                    join_phi=join_phi,
                    cut_idx=len(p_cold.ops),
                    leave_op=gt,
                    prefix_ops=tuple(prefix),
                )

        # Mode 2b ('join_leave_after_release'): `SwapLocal`/`StoreLocal` prefix + non-observed `Release` -> Leave.
        p_st: list[Op] = []
        rel_op: Release | None = None
        for op in b_join.ops:
            if (
                (isinstance(op, LoadLocal) and op.state is None) or
                isinstance(op, (Const, Null, SwapLocal, StoreLocal, Close))
            ):
                p_st.append(op)
                continue
            if isinstance(op, Release) and not op.observed:
                rel_op = op
            break
        if (
            rel_op is not None and
            rel_op.state is not None and
            rel_op.state.callee is None and
            not _has_virt_ref(rel_op.state, forbid_phi=True)
        ):
            join_defs2: set[Value] = set(b_join.ops)
            p_st_set: set[Value] = set(p_st)
            if (
                all(v not in join_defs2 or v in p_st_set for op_s in p_st for v in op_s.operands()) and
                all(v not in join_defs2 or v in p_st_set for v in (*rel_op.args, *rel_op.state.values()))
            ):
                return ResumedCut(
                    vid=vid,
                    mode='join_leave_after_release',
                    b_join=b_join,
                    hot_idx=hot_idx,
                    p_cold=p_cold,
                    join_phi=join_phi,
                    cut_idx=len(p_cold.ops),
                    leave_op=rel_op,
                    prefix_ops=(*p_st, rel_op),
                )

        # Mode 2c ('is_none_branch'): `[IsNone(join_phi)] + Branch(is_none, b_none, b_nn)`.
        if (
            len(b_join.ops) == 1 and
            isinstance(b_join.ops[0], IsNone) and
            b_join.ops[0].args[0] is join_phi and
            isinstance(b_join.term, Branch) and
            b_join.term.cond is b_join.ops[0] and
            not b_join.term.then.phis and
            b_join.term.orelse.ops and
            isinstance(rel_nn := b_join.term.orelse.ops[0], Release) and
            not rel_nn.observed and
            rel_nn.args == [join_phi] and
            rel_nn.state is not None and
            rel_nn.state.callee is None and
            not _has_virt_ref(rel_nn.state, forbid_phi=True)
        ):
            return ResumedCut(
                vid=vid,
                mode='is_none_branch',
                b_join=b_join,
                hot_idx=hot_idx,
                p_cold=p_cold,
                join_phi=join_phi,
                cut_idx=len(p_cold.ops),
                leave_op=rel_nn,
                extra=(b_join.term.then, cold_v),
            )

        return None
