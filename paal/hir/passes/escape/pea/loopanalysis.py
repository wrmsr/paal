"""Bounded speculative natural-loop fixpoint analysis and loop-header state construction for PEA."""
import typing as ta

from .....utils import check
from .....utils import dataclasses as dc
from ....ir.graphs import Block
from ....ir.ops import Const
from ....ir.ops import Dup
from ....ir.ops import StoreLocal
from ....ir.ops import SwapLocal
from ....ir.reps import Rep
from ....ir.values import Phi
from ....ir.values import Value
from .cfgindex import PeaCfgIndex
from .effectlog import PeaEffectLog
from .effects import SyntheticPhi
from .merging import _StateMerger
from .merging import field_val_rep
from .merging import fields_layout_key
from .merging import merge_field_rep
from .merging import preserves_field_order
from .model import FieldKey
from .model import FieldSlot
from .model import LocalBinding
from .model import ObjectDesc
from .model import ObjState
from .model import TupleDesc
from .model import VId
from .model import VirtualState
from .stepping import _Stepper
from .tracker import PeaEscapeTracker
from .vtable import MAX_LOOP_ITERS
from .vtable import LoopMeta
from .vtable import VirtualObjectTable


##


@dc.dataclass(slots=True)
class _HeaderPhis:
    state: VirtualState = dc.field() | dc.field_options(repr_fn='short')
    field_phis: dict[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot]]] = (
        dc.field() | dc.field_options(repr_fn='short')
    )
    local_phis: dict[int, tuple[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot | None]]]] = (
        dc.field() | dc.field_options(repr_fn='short')
    )
    live_phis: dict[int, SyntheticPhi] = dc.field() | dc.field_options(repr_fn='short')
    phi_phis: dict[Phi, tuple[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot]]]] = (
        dc.field() | dc.field_options(repr_fn='short')
    )
    opt_phis: dict[Phi, VId] = dc.field() | dc.field_options(repr_fn='short')


##


class _LoopAnalyzer:
    """Speculative bounded fixpoint collaborator over natural loops for PEA."""

    def __init__(
            self,
            cfg: PeaCfgIndex,
            vtable: VirtualObjectTable,
            tracker: PeaEscapeTracker,
            effects: PeaEffectLog,
            step: _Stepper,
            merger: _StateMerger,
    ) -> None:
        super().__init__()

        self._cfg = cfg
        self._vtable = vtable
        self._tracker = tracker
        self._effects = effects
        self._step = step
        self._merger = merger

    ##
    # Loop-header optimistic state construction

    def _materialize_phi_arm_on_edge(
            self,
            hdr: Block,
            phi: Phi,
            pred: Block,
            inc: Value,
            vid: VId,
            *,
            base: VirtualState | None = None,
    ) -> None:
        eff = self._effects
        pst = eff.edge_out_state(pred, hdr)
        ost = pst.objects.get(vid)
        if ost is not None and ost.kind == 'virtual':
            bound_locs = tuple(sorted(li for li, lb in pst.locals_.items() if lb.vid == vid))
            mv = self._step.materialize_object(
                vid,
                pred,
                None,
                pst,
                state=None,
                into_locals=bound_locs,
                is_edge_mat=True,
                edge_target=hdr,
            )
            for li in bound_locs:
                pst.locals_.pop(li, None)
                pst.slot_has_real.add(li)
                if base is not None:
                    base.locals_.pop(li, None)
                    base.slot_has_real.add(li)
            if base is not None and vid in base.objects:
                base.objects[vid].kind = 'escaped'
                base.objects[vid].mat_val = mv
                base.objects[vid].fields = None
                base.objects[vid].clobbered = True
            eff.block_phi_rewrites[hdr].append(
                (vid, phi, pred, mv, bool(bound_locs) and isinstance(inc, Dup)),
            )
        elif ost is not None and ost.kind == 'escaped' and ost.mat_val is not None:
            eff.block_phi_rewrites[hdr].append((vid, phi, pred, ost.mat_val, isinstance(inc, Dup)))

    def _materialize_forced_header_escapes(
            self,
            lm: LoopMeta,
            hdr: Block,
            live_entries: list[Block],
            base: VirtualState,
            pred_idx_h: dict[Block, int],
    ) -> None:
        cfg = self._cfg
        vt = self._vtable
        tr = self._tracker
        eff = self._effects

        non_dom_vids = [
            vid
            for vid, ost in base.objects.items()
            if ost.kind == 'virtual' and not cfg.doms(vt.vid_def_block[vid], hdr)
        ]
        for vid in list(lm.forced_escape_vids) + non_dom_vids:
            ost = base.objects.get(vid)
            if ost is not None and ost.kind == 'virtual':
                self._step.materialize_on_preds(vid, live_entries, hdr, base)

        for lidx, lb_nd in list(base.locals_.items()):
            if lb_nd.nullable is not None and not cfg.doms(vt.vid_def_block[lb_nd.nullable.vid], hdr):
                tr.never_virtual_vids.add(lb_nd.nullable.vid)
                base.locals_.pop(lidx, None)
                base.slot_has_real.add(lidx)

        for lidx in list(lm.forced_escape_locals):
            lb = base.locals_.get(lidx)
            if lb is not None and lb.vid is not None:
                self._step.materialize_on_preds(lb.vid, live_entries, hdr, base)
            elif lb is not None and lb.nullable is not None:
                tr.never_virtual_vids.add(lb.nullable.vid)
                base.locals_.pop(lidx, None)
                base.slot_has_real.add(lidx)

        base.slot_has_real.update(lm.real_slots)

        for phi in list(lm.forced_escape_phis):
            for ep in live_entries:
                inc_ep = phi.incoming[pred_idx_h[ep]]
                evid_f = eff.edge_out_state_ro(ep, hdr).aliases.get(inc_ep)
                if evid_f is not None:
                    self._materialize_phi_arm_on_edge(hdr, phi, ep, inc_ep, evid_f, base=base)

    def _build_rebound_local_phis(
            self,
            lm: LoopMeta,
            hdr: Block,
            live_entries: list[Block],
            base: VirtualState,
    ) -> tuple[
        dict[int, tuple[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot | None]]]],
        dict[int, SyntheticPhi],
    ]:
        cfg = self._cfg
        eff = self._effects
        hdr_local_phis: dict[int, tuple[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot | None]]]] = {}
        hdr_live_phis: dict[int, SyntheticPhi] = {}

        for lidx, (syn_vid, syn_desc) in lm.rebound_locals.items():
            fkeys_iter = (fk for (tag, li, fk) in lm.refined_reps if tag == 'local' and li == lidx)
            fkeys = list(fkeys_iter) if preserves_field_order(syn_desc) else sorted(fkeys_iter, key=str)
            if not fkeys:
                continue

            entry_lb = base.locals_.get(lidx)
            entry_ost = base.objects.get(entry_lb.vid) if (entry_lb is not None and entry_lb.vid is not None) else None
            new_fields: dict[FieldKey, FieldSlot] = {}
            l_phis: dict[FieldKey, tuple[SyntheticPhi, FieldSlot | None]] = {}

            for fk in fkeys:
                rep = lm.refined_reps[('local', lidx, fk)]
                init_slot = (
                    entry_ost.fields.get(fk)
                    if (entry_ost is not None and entry_ost.fields is not None) else None
                )
                inc: list[tuple[Block, Value]] = []
                for ep in live_entries:
                    if init_slot is not None:
                        ep_st = eff.edge_out_state_ro(ep, hdr)
                        ep_lb = ep_st.locals_.get(lidx)
                        ep_val = (
                            ep_st.objects[ep_lb.vid].fields[fk].val  # type: ignore[index]
                            if (ep_lb is not None and ep_lb.vid is not None) else init_slot.val
                        )
                        inc.append((ep, ep_val))
                    else:
                        inc.append((ep, cfg.dummy_val(rep)))
                sp = eff.add_synth_phi(
                    hdr,
                    rep,
                    init_slot.val.type if init_slot is not None else None,
                    inc,
                    vid=syn_vid,
                    is_loop_phi=True,
                )
                new_fields[fk] = FieldSlot(
                    val=sp.placeholder,
                    owned=(rep is Rep.REF),
                    meta=init_slot.meta if init_slot is not None else None,
                )
                l_phis[fk] = (sp, init_slot)

            live_flag: Value | None = None
            if entry_ost is None:
                lphi = eff.add_synth_phi(
                    hdr,
                    Rep.BOOL,
                    bool,
                    [(ep, cfg.const_bool_val(False)) for ep in live_entries],
                    vid=syn_vid,
                    is_loop_phi=True,
                )
                hdr_live_phis[lidx] = lphi
                live_flag = lphi.placeholder

            base.objects[syn_vid] = ObjState(
                vid=syn_vid,
                desc=syn_desc,
                kind='virtual',
                fields=new_fields,
            )
            base.locals_[lidx] = LocalBinding(vid=syn_vid, live_flag=live_flag)
            hdr_local_phis[lidx] = (syn_vid, l_phis)

        return hdr_local_phis, hdr_live_phis

    def _build_loop_ir_phi_bindings(
            self,
            lm: LoopMeta,
            hdr: Block,
            live_entries: list[Block],
            base: VirtualState,
            pred_idx_h: dict[Block, int],
    ) -> tuple[
        dict[Phi, tuple[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot]]]],
        dict[Phi, VId],
    ]:
        eff = self._effects
        hdr_phi_phis: dict[Phi, tuple[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot]]]] = {}
        hdr_opt_phis: dict[Phi, VId] = {}

        for phi in hdr.phis:
            if phi in lm.forced_escape_phis:
                continue

            if phi in lm.rebound_phis:
                syn_vid_p, syn_desc_p, is_shared = lm.rebound_phis[phi]
                if is_shared and syn_vid_p in base.objects:
                    base.aliases[phi] = syn_vid_p
                    eff.block_dead_phis[hdr].append((syn_vid_p, hdr, phi))
                    continue

                fkeys_p_iter = (fk for (tag, pid, fk) in lm.refined_reps if tag == 'phi' and pid == id(phi))
                fkeys_p = list(fkeys_p_iter) if preserves_field_order(syn_desc_p) else sorted(fkeys_p_iter, key=str)
                e_inc0 = phi.incoming[pred_idx_h[live_entries[0]]]
                evid0 = eff.edge_out_state_ro(live_entries[0], hdr).aliases.get(e_inc0)
                eost0 = base.objects.get(evid0) if evid0 is not None else None
                if fkeys_p and eost0 is not None and eost0.fields is not None:
                    new_fields_p: dict[FieldKey, FieldSlot] = {}
                    p_phis: dict[FieldKey, tuple[SyntheticPhi, FieldSlot]] = {}
                    for fk in fkeys_p:
                        rep_p = lm.refined_reps[('phi', id(phi), fk)]
                        init_slot_p = eost0.fields[fk]
                        inc_p = [
                            (
                                ep,
                                check.not_none(
                                    eff.edge_out_state_ro(ep, hdr).objects[
                                        check.not_none(
                                            eff.edge_out_state_ro(ep, hdr).aliases.get(phi.incoming[pred_idx_h[ep]]),
                                        )
                                    ].fields,
                                )[fk].val,
                            )
                            for ep in live_entries
                        ]
                        sp_p = eff.add_synth_phi(
                            hdr,
                            rep_p,
                            init_slot_p.val.type if rep_p is Rep.REF else None,
                            inc_p,
                            vid=syn_vid_p,
                            is_loop_phi=True,
                        )
                        new_fields_p[fk] = FieldSlot(
                            val=sp_p.placeholder,
                            owned=(rep_p is Rep.REF),
                            meta=init_slot_p.meta,
                        )
                        p_phis[fk] = (sp_p, init_slot_p)

                    base.objects[syn_vid_p] = ObjState(
                        vid=syn_vid_p,
                        desc=syn_desc_p,
                        kind='virtual',
                        fields=new_fields_p,
                        live_refs={phi},
                    )
                    base.aliases[phi] = syn_vid_p
                    eff.block_dead_phis[hdr].append((syn_vid_p, hdr, phi))
                    hdr_phi_phis[phi] = (syn_vid_p, p_phis)
                continue

            entry_vids_phi = [
                eff.edge_out_state_ro(ep, hdr).aliases.get(phi.incoming[pred_idx_h[ep]])
                for ep in live_entries
            ]
            if all(v is not None and v == entry_vids_phi[0] for v in entry_vids_phi):
                evid_o = check.not_none(entry_vids_phi[0])
                eost_o = base.objects.get(evid_o)
                if eost_o is not None and eost_o.kind == 'virtual':
                    base.aliases[phi] = evid_o
                    hdr_opt_phis[phi] = evid_o
                elif eost_o is not None and eost_o.kind == 'escaped' and eost_o.mat_val is not None:
                    for ep in live_entries:
                        ep_ost = eff.edge_out_state_ro(ep, hdr).objects.get(evid_o)
                        if ep_ost is not None and ep_ost.mat_val is not None:
                            inc_o = phi.incoming[pred_idx_h[ep]]
                            eff.block_phi_rewrites[hdr].append(
                                (evid_o, phi, ep, ep_ost.mat_val, isinstance(inc_o, Dup)),
                            )
            elif any(v is not None for v in entry_vids_phi):
                for ep, v in zip(live_entries, entry_vids_phi):
                    if v is not None:
                        inc_e = phi.incoming[pred_idx_h[ep]]
                        self._materialize_phi_arm_on_edge(hdr, phi, ep, inc_e, v, base=base)

        return hdr_phi_phis, hdr_opt_phis

    def _build_carried_object_phis(
            self,
            lm: LoopMeta,
            hdr: Block,
            live_entries: list[Block],
            base: VirtualState,
    ) -> dict[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot]]]:
        eff = self._effects
        rebound_entry_vids = {
            base.locals_[li].vid for li in lm.rebound_locals if li in base.locals_
        } | {
            sv for sv, _, _ in lm.rebound_phis.values()
        }
        hdr_field_phis: dict[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot]]] = {}

        for vid, ost in list(base.objects.items()):
            if (
                ost.kind != 'virtual' or
                ost.fields is None or
                vid in lm.forced_escape_vids or
                vid in rebound_entry_vids
            ):
                continue
            if isinstance(ost.desc, TupleDesc):
                hdr_field_phis[vid] = {}
                continue

            f_phis: dict[FieldKey, tuple[SyntheticPhi, FieldSlot]] = {}
            new_fields_v: dict[FieldKey, FieldSlot] = {}
            for fk, slot in ost.fields.items():
                if slot.vid is not None:
                    new_fields_v[fk] = slot.clone()
                    continue
                rep = lm.refined_reps.get(('vid', vid, fk), field_val_rep(slot))
                inc_v = [(ep, slot.val) for ep in live_entries]
                sp = eff.add_synth_phi(
                    hdr,
                    rep,
                    slot.val.type if rep is Rep.REF else None,
                    inc_v,
                    vid=vid,
                    is_loop_phi=True,
                )
                new_fields_v[fk] = FieldSlot(
                    val=sp.placeholder,
                    owned=(rep is Rep.REF and not isinstance(slot.val, Const)),
                    meta=slot.meta,
                )
                f_phis[fk] = (sp, slot)
            ost.fields = new_fields_v
            hdr_field_phis[vid] = f_phis

        return hdr_field_phis

    def _build_loop_header_state(self, lm: LoopMeta) -> _HeaderPhis | None:
        hdr = lm.header
        live_entries = [ep for ep in lm.entry_preds if ep in self._effects.out_states]
        if not live_entries:
            return None

        base = self._merger.merge_predecessors(hdr, live_entries, skip_ir_phis=True)
        pred_idx_h = {p: i for i, p in enumerate(hdr.preds)}

        self._materialize_forced_header_escapes(lm, hdr, live_entries, base, pred_idx_h)
        hdr_local_phis, hdr_live_phis = self._build_rebound_local_phis(lm, hdr, live_entries, base)
        hdr_phi_phis, hdr_opt_phis = self._build_loop_ir_phi_bindings(lm, hdr, live_entries, base, pred_idx_h)
        hdr_field_phis = self._build_carried_object_phis(lm, hdr, live_entries, base)

        return _HeaderPhis(
            state=base,
            field_phis=hdr_field_phis,
            local_phis=hdr_local_phis,
            live_phis=hdr_live_phis,
            phi_phis=hdr_phi_phis,
            opt_phis=hdr_opt_phis,
        )

    ##
    # Back-edge verification & Phi wiring

    def _verify_carried_virtuals(
            self,
            lm: LoopMeta,
            hdr: Block,
            live_backs: list[Block],
            hdr_field_phis: dict[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot]]],
    ) -> bool:
        eff = self._effects
        need_rerun = False
        for vid, field_phi_map in hdr_field_phis.items():
            if vid in lm.forced_escape_vids:
                continue
            hdr_ost = eff.in_states[hdr].objects.get(vid)
            hdr_lkey = (
                fields_layout_key(hdr_ost.desc, hdr_ost.fields)
                if (hdr_ost is not None and hdr_ost.fields is not None) else None
            )
            ok_all = True
            for be in live_backs:
                bost = eff.out_states[be].objects.get(vid)
                if (
                    bost is None or
                    bost.kind != 'virtual' or
                    bost.fields is None or
                    hdr_lkey is None or
                    fields_layout_key(bost.desc, bost.fields) != hdr_lkey
                ):
                    ok_all = False
                    break
                if hdr_ost is not None and hdr_ost.fields is not None:
                    for fk_nv, hslot_nv in hdr_ost.fields.items():
                        if hslot_nv.vid is not None and bost.fields[fk_nv].vid != hslot_nv.vid:
                            ok_all = False
                            break
                    if not ok_all:
                        break
            if not ok_all:
                lm.forced_escape_vids.add(vid)
                need_rerun = True
                continue

            for fk, (sp, init_slot) in field_phi_map.items():
                be_vals: list[tuple[Block, Value]] = []
                be_reps: list[Rep] = []
                for be in live_backs:
                    bslot = eff.out_states[be].objects[vid].fields[fk]  # type: ignore[index]
                    if bslot.vid is not None:
                        ok_all = False
                        break
                    be_vals.append((be, bslot.val))
                    be_reps.append(field_val_rep(bslot))
                if not ok_all:
                    lm.forced_escape_vids.add(vid)
                    need_rerun = True
                    break
                all_vals = [init_slot.val, *(v for _, v in be_vals)]
                all_reps = [field_val_rep(init_slot), *be_reps]
                want_rep = merge_field_rep(all_reps, all_vals)
                if want_rep is not sp.rep:
                    lm.refined_reps[('vid', vid, fk)] = want_rep
                    need_rerun = True
                else:
                    sp.incoming.extend(be_vals)

        return need_rerun

    def _detect_new_rebound_local(
            self,
            lm: LoopMeta,
            hdr: Block,
            lidx: int,
            live_backs: list[Block],
    ) -> bool:
        eff = self._effects
        if lidx < self._cfg.graph.argcount:
            return False

        be_descs: list[tuple[ObjectDesc, ta.Any, ta.Mapping[FieldKey, FieldSlot]]] = []
        for be in live_backs:
            blb = eff.out_states[be].locals_.get(lidx)
            if blb is None or blb.vid is None:
                return False
            bost = eff.out_states[be].objects.get(blb.vid)
            if bost is None or bost.kind != 'virtual' or not bost.fields:
                return False
            be_descs.append((bost.desc, fields_layout_key(bost.desc, bost.fields), bost.fields))
        if not be_descs:
            return False

        first_mk, first_lkey, first_fields = be_descs[0][0].merge_key(), be_descs[0][1], be_descs[0][2]
        if not all(d.merge_key() == first_mk and lk == first_lkey for d, lk, _ in be_descs[1:]):
            return False

        entry_states = [eff.out_states[ep] for ep in lm.entry_preds if ep in eff.out_states]
        if not entry_states:
            return False

        entry_all_unset = all(
            lidx not in es.locals_ and lidx not in es.slot_has_real
            for es in entry_states
        )
        entry_all_compat = all(
            (elb := es.locals_.get(lidx)) is not None and
            elb.vid is not None and
            (eost := es.objects.get(elb.vid)) is not None and
            eost.kind == 'virtual' and
            eost.fields is not None and
            eost.desc.merge_key() == first_mk and
            fields_layout_key(eost.desc, eost.fields) == first_lkey
            for es in entry_states
        )

        entry_vids_set = {
            es.locals_[lidx].vid
            for es in entry_states
            if lidx in es.locals_ and es.locals_[lidx].vid is not None
        }
        be_vids_set = {eff.out_states[be].locals_[lidx].vid for be in live_backs}
        if len(entry_vids_set) == 1 and be_vids_set == entry_vids_set:
            return False
        if not (entry_all_unset or entry_all_compat):
            return False

        syn_vid = self._vtable.alloc_vid(be_descs[0][0], def_block=hdr)
        lm.rebound_locals[lidx] = (syn_vid, be_descs[0][0])
        for fk in first_fields:
            all_s: list[FieldSlot] = []
            if entry_all_compat:
                for es in entry_states:
                    evid = check.not_none(es.locals_[lidx].vid)
                    all_s.append(check.not_none(es.objects[evid].fields)[fk])
            for be in live_backs:
                bvid_s = check.not_none(eff.out_states[be].locals_[lidx].vid)
                all_s.append(check.not_none(eff.out_states[be].objects[bvid_s].fields)[fk])
            mrep = merge_field_rep([field_val_rep(s) for s in all_s], [s.val for s in all_s])
            lm.refined_reps.setdefault(('local', lidx, fk), mrep)
        return True

    def _verify_rebound_locals(
            self,
            lm: LoopMeta,
            hdr: Block,
            live_backs: list[Block],
            hdr_local_phis: dict[int, tuple[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot | None]]]],
            hdr_live_phis: dict[int, SyntheticPhi],
            need_rerun: bool,
    ) -> bool:
        cfg = self._cfg
        vt = self._vtable
        eff = self._effects
        candidate_locals: set[int] = set(hdr_local_phis.keys())
        for be in live_backs:
            candidate_locals.update(eff.out_states[be].locals_.keys())

        for lidx in sorted(candidate_locals):
            if lidx in lm.forced_escape_locals or cfg.has_local_touch_generic:
                continue

            if lidx not in hdr_local_phis:
                if self._detect_new_rebound_local(lm, hdr, lidx, live_backs):
                    need_rerun = True
                continue

            syn_vid, l_field_phis = hdr_local_phis[lidx]
            syn_desc = vt.descs[syn_vid]
            hdr_ost_l = eff.in_states[hdr].objects.get(syn_vid)
            hdr_lkey_l = (
                fields_layout_key(syn_desc, hdr_ost_l.fields)
                if (hdr_ost_l is not None and hdr_ost_l.fields is not None) else None
            )
            ok_l = True
            for be in live_backs:
                blb = eff.out_states[be].locals_.get(lidx)
                if blb is None or blb.vid is None:
                    ok_l = False
                    break
                bost = eff.out_states[be].objects.get(blb.vid)
                if (
                    bost is None or
                    bost.kind != 'virtual' or
                    bost.fields is None or
                    bost.desc.merge_key() != syn_desc.merge_key() or
                    set(bost.fields.keys()) != set(l_field_phis.keys()) or
                    (hdr_lkey_l is not None and fields_layout_key(bost.desc, bost.fields) != hdr_lkey_l)
                ):
                    ok_l = False
                    break
            if not ok_l:
                lm.forced_escape_locals.add(lidx)
                lm.rebound_locals.pop(lidx, None)
                need_rerun = True
                continue

            for fk, (sp, init_slot_l) in l_field_phis.items():
                be_vals_l: list[tuple[Block, Value]] = []
                be_reps_l: list[Rep] = []
                for be in live_backs:
                    bvid = check.not_none(eff.out_states[be].locals_[lidx].vid)
                    bslot = eff.out_states[be].objects[bvid].fields[fk]  # type: ignore[index]
                    if bslot.vid is not None:
                        ok_l = False
                        break
                    be_vals_l.append((be, bslot.val))
                    be_reps_l.append(field_val_rep(bslot))
                if not ok_l:
                    lm.forced_escape_locals.add(lidx)
                    lm.rebound_locals.pop(lidx, None)
                    need_rerun = True
                    break
                all_vals_l = ([init_slot_l.val] if init_slot_l is not None else []) + [v for _, v in be_vals_l]
                all_reps_l = ([field_val_rep(init_slot_l)] if init_slot_l is not None else []) + be_reps_l
                want_rep_l = merge_field_rep(all_reps_l, all_vals_l)
                if want_rep_l is not sp.rep:
                    lm.refined_reps[('local', lidx, fk)] = want_rep_l
                    need_rerun = True
                else:
                    sp.incoming.extend(be_vals_l)

            if lidx in hdr_live_phis and not need_rerun:
                lphi = hdr_live_phis[lidx]
                for be in live_backs:
                    lphi.incoming.append((be, cfg.const_bool_val(True)))

        return need_rerun

    def _check_header_local_and_real_slot_invariants(
            self,
            lm: LoopMeta,
            hdr: Block,
            live_backs: list[Block],
            hdr_local_phis: dict[int, tuple[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot | None]]]],
    ) -> bool:
        cfg = self._cfg
        tr = self._tracker
        eff = self._effects
        need_rerun = False
        hdr_in_st = eff.in_states[hdr]

        # 2b. Loop-Header Local Soundness Invariant
        for lidx, lb_hdr in hdr_in_st.locals_.items():
            if lidx in hdr_local_phis or lidx in lm.rebound_locals or lidx in lm.forced_escape_locals:
                continue

            if lb_hdr.vid is not None:
                if not all(
                    (blb := eff.out_states[be].locals_.get(lidx)) is not None and
                    blb.vid == lb_hdr.vid
                    for be in live_backs
                ):
                    lm.forced_escape_locals.add(lidx)
                    need_rerun = True

            elif lb_hdr.nullable is not None:
                if not all(
                    (blb := eff.out_states[be].locals_.get(lidx)) is not None and
                    blb.nullable == lb_hdr.nullable
                    for be in live_backs
                ):
                    tr.never_virtual_vids.add(lb_hdr.nullable.vid)
                    lm.forced_escape_locals.add(lidx)
                    need_rerun = True

        # 2c. Back-Edge `slot_has_real` & Unaccounted-Local Soundness Invariant
        new_real_slots: set[int] = {
            lidx
            for be in live_backs
            for lidx in eff.out_states[be].slot_has_real
            if lidx not in hdr_in_st.slot_has_real
        }
        for be in live_backs:
            be_st = eff.out_states[be]
            for lidx, blb in be_st.locals_.items():
                if (
                    lidx in hdr_in_st.slot_has_real or
                    lidx in new_real_slots or
                    lidx in hdr_local_phis or
                    lidx in lm.rebound_locals
                ):
                    continue
                hlb = hdr_in_st.locals_.get(lidx)
                if hlb is not None and (
                    (hlb.vid is not None and blb.vid == hlb.vid) or
                    (hlb.nullable is not None and blb.nullable == hlb.nullable)
                ):
                    continue
                if not cfg.local_dead_at_block(lidx, hdr):
                    new_real_slots.add(lidx)

        if new_real_slots:
            lm.real_slots.update(new_real_slots)
            lm.forced_escape_locals.update(new_real_slots)
            for lidx in new_real_slots:
                lm.rebound_locals.pop(lidx, None)
            need_rerun = True

        return need_rerun

    def _verify_standalone_rebound_phis(
            self,
            lm: LoopMeta,
            hdr: Block,
            live_backs: list[Block],
            hdr_phi_phis: dict[Phi, tuple[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot]]]],
            pred_idx_h: dict[Block, int],
    ) -> bool:
        vt = self._vtable
        eff = self._effects
        need_rerun = False
        for phi, (syn_vid_p, p_field_phis) in hdr_phi_phis.items():
            if phi in lm.forced_escape_phis:
                continue
            syn_desc_p = vt.descs[syn_vid_p]
            hdr_ost_p = eff.in_states[hdr].objects.get(syn_vid_p)
            hdr_lkey_p = (
                fields_layout_key(syn_desc_p, hdr_ost_p.fields)
                if (hdr_ost_p is not None and hdr_ost_p.fields is not None) else None
            )
            ok_p = True
            for be in live_backs:
                inc_be = phi.incoming[pred_idx_h[be]]
                bvid_p = eff.out_states[be].aliases.get(inc_be)
                if bvid_p is None:
                    ok_p = False
                    break
                bost_p = eff.out_states[be].objects.get(bvid_p)
                if (
                    bost_p is None or
                    bost_p.kind != 'virtual' or
                    bost_p.fields is None or
                    bost_p.desc.merge_key() != syn_desc_p.merge_key() or
                    set(bost_p.fields.keys()) != set(p_field_phis.keys()) or
                    (hdr_lkey_p is not None and fields_layout_key(bost_p.desc, bost_p.fields) != hdr_lkey_p)
                ):
                    ok_p = False
                    break
            if not ok_p:
                lm.forced_escape_phis.add(phi)
                lm.rebound_phis.pop(phi, None)
                need_rerun = True
                continue

            for fk, (sp, init_slot_p) in p_field_phis.items():
                be_vals_p: list[tuple[Block, Value]] = []
                be_reps_p: list[Rep] = []
                for be in live_backs:
                    inc_be = phi.incoming[pred_idx_h[be]]
                    bvid_p = check.not_none(eff.out_states[be].aliases.get(inc_be))
                    bslot_p = eff.out_states[be].objects[bvid_p].fields[fk]  # type: ignore[index]
                    if bslot_p.vid is not None:
                        ok_p = False
                        break
                    be_vals_p.append((be, bslot_p.val))
                    be_reps_p.append(field_val_rep(bslot_p))
                if not ok_p:
                    lm.forced_escape_phis.add(phi)
                    lm.rebound_phis.pop(phi, None)
                    need_rerun = True
                    break
                all_vals_p = [init_slot_p.val, *(v for _, v in be_vals_p)]
                all_reps_p = [field_val_rep(init_slot_p), *be_reps_p]
                want_rep_p = merge_field_rep(all_reps_p, all_vals_p)
                if want_rep_p is not sp.rep:
                    lm.refined_reps[('phi', id(phi), fk)] = want_rep_p
                    need_rerun = True
                else:
                    sp.incoming.extend(be_vals_p)
        return need_rerun

    def _verify_optimistic_loop_phis(
            self,
            lm: LoopMeta,
            hdr: Block,
            live_backs: list[Block],
            hdr_opt_phis: dict[Phi, VId],
            pred_idx_h: dict[Block, int],
    ) -> bool:
        vt = self._vtable
        eff = self._effects
        need_rerun = False
        for phi, entry_vid in hdr_opt_phis.items():
            if phi in lm.forced_escape_phis or phi in lm.rebound_phis:
                continue
            be_vids_phi = [eff.out_states[be].aliases.get(phi.incoming[pred_idx_h[be]]) for be in live_backs]
            if all(bv == entry_vid for bv in be_vids_phi):
                eff.block_dead_phis[hdr].append((entry_vid, hdr, phi))
                continue

            entry_ost_p = eff.in_states[hdr].objects.get(entry_vid)
            if (
                entry_ost_p is not None and
                entry_ost_p.fields is not None and
                all(bv is not None for bv in be_vids_phi) and
                all(
                    (bo := eff.out_states[be].objects.get(check.not_none(bv))) is not None and
                    bo.kind == 'virtual' and
                    bo.fields is not None and
                    bo.desc.merge_key() == entry_ost_p.desc.merge_key() and
                    fields_layout_key(bo.desc, bo.fields) == fields_layout_key(entry_ost_p.desc, entry_ost_p.fields)
                    for be, bv in zip(live_backs, be_vids_phi)
                )
            ):
                shared_sv: tuple[VId, ObjectDesc] | None = None
                for li_r, (sv_r, desc_r) in lm.rebound_locals.items():
                    if (
                        desc_r.merge_key() == entry_ost_p.desc.merge_key() and
                        all(
                            (blb_r := eff.out_states[be].locals_.get(li_r)) is not None and
                            blb_r.vid == bv
                            for be, bv in zip(live_backs, be_vids_phi)
                        )
                    ):
                        shared_sv = (sv_r, desc_r)
                        break
                if shared_sv is not None:
                    lm.rebound_phis[phi] = (shared_sv[0], shared_sv[1], True)
                else:
                    syn_vid_new = vt.alloc_vid(entry_ost_p.desc, def_block=hdr)
                    lm.rebound_phis[phi] = (syn_vid_new, entry_ost_p.desc, False)
                    for fk in entry_ost_p.fields:
                        all_sp = [entry_ost_p.fields[fk]] + [
                            check.not_none(eff.out_states[be].objects[check.not_none(bv)].fields)[fk]
                            for be, bv in zip(live_backs, be_vids_phi)
                        ]
                        mrep_p = merge_field_rep([field_val_rep(s) for s in all_sp], [s.val for s in all_sp])
                        lm.refined_reps.setdefault(('phi', id(phi), fk), mrep_p)
                need_rerun = True
            else:
                lm.forced_escape_phis.add(phi)
                need_rerun = True
        return need_rerun

    def _verify_loop_ir_phis(
            self,
            lm: LoopMeta,
            hdr: Block,
            live_backs: list[Block],
            hdr_phi_phis: dict[Phi, tuple[VId, dict[FieldKey, tuple[SyntheticPhi, FieldSlot]]]],
            hdr_opt_phis: dict[Phi, VId],
            pred_idx_h: dict[Block, int],
    ) -> bool:
        eff = self._effects
        need_rerun = self._verify_standalone_rebound_phis(lm, hdr, live_backs, hdr_phi_phis, pred_idx_h)

        # 3b. Shared rebound IR Phis
        for phi, (syn_vid_s, _, is_shared) in list(lm.rebound_phis.items()):
            if not is_shared or phi in lm.forced_escape_phis:
                continue
            owner_lidx = next((li for li, (sv, _) in lm.rebound_locals.items() if sv == syn_vid_s), None)
            if owner_lidx is None or not all(
                (bvid_x := eff.out_states[be].aliases.get(phi.incoming[pred_idx_h[be]])) is not None and
                (blb_x := eff.out_states[be].locals_.get(owner_lidx)) is not None and
                blb_x.vid == bvid_x
                for be in live_backs
            ):
                lm.forced_escape_phis.add(phi)
                lm.rebound_phis.pop(phi, None)
                need_rerun = True

        if self._verify_optimistic_loop_phis(lm, hdr, live_backs, hdr_opt_phis, pred_idx_h):
            need_rerun = True
        return need_rerun

    @staticmethod
    def _force_escape_all_loop_state(
            lm: LoopMeta,
            sorted_body: list[Block],
            hdr_phis: _HeaderPhis,
    ) -> None:
        lm.forced_escape_vids.update(hdr_phis.field_phis.keys())
        lm.forced_escape_locals.update(hdr_phis.local_phis.keys())
        lm.real_slots.update(hdr_phis.local_phis.keys())
        lm.real_slots.update(lm.rebound_locals.keys())
        lm.forced_escape_locals.update(lm.rebound_locals.keys())
        for b_loc in sorted_body:
            for op_loc in b_loc.ops:
                if isinstance(op_loc, (StoreLocal, SwapLocal)):
                    lm.real_slots.add(op_loc.index)
                    lm.forced_escape_locals.add(op_loc.index)
        lm.forced_escape_phis.update(hdr_phis.phi_phis.keys())
        lm.forced_escape_phis.update(hdr_phis.opt_phis.keys())
        lm.forced_escape_phis.update(lm.rebound_phis.keys())
        lm.rebound_locals.clear()
        lm.rebound_phis.clear()

    def analyze_loop(self, lm: LoopMeta) -> None:
        """
        Speculative bounded fixpoint over natural loop `lm`:
        - Assumes virtual objects live into `lm.header` stay virtual around the loop.
        - Re-iterates up to `MAX_LOOP_ITERS` if a loop-entry virtual escapes inside the loop, a local is rebound to
          a compatible virtual allocation on a back-edge, or a field Phi refines its `Rep`.
        """

        cfg = self._cfg
        vt = self._vtable
        tr = self._tracker
        eff = self._effects
        hdr = lm.header
        sorted_body = sorted(lm.body, key=lambda b: cfg.rpo_idx[b])
        inner_headers = {b for b in sorted_body if b is not hdr and b in vt.loop_meta}

        entry_snap = {
            ep: (
                len(eff.block_mats.get(ep, ())),
                len(eff.block_phis.get(ep, ())),
                eff.out_states[ep].clone() if ep in eff.out_states else None,
                eff.edge_out_states[(ep, hdr)].clone() if (ep, hdr) in eff.edge_out_states else None,
            )
            for ep in lm.entry_preds
        }

        max_iters = vt.config.max_loop_iters or MAX_LOOP_ITERS
        for iteration in range(max_iters):
            for ep, (nm, np_, ost_ep, eost_ep) in entry_snap.items():
                if ep in eff.block_mats:
                    del eff.block_mats[ep][nm:]
                if ep in eff.block_phis:
                    del eff.block_phis[ep][np_:]
                if ost_ep is not None:
                    eff.out_states[ep] = ost_ep.clone()
                if eost_ep is not None:
                    eff.edge_out_states[(ep, hdr)] = eost_ep.clone()
                else:
                    eff.edge_out_states.pop((ep, hdr), None)

            for b in sorted_body:
                eff.reset_block(b)
                eff.out_states.pop(b, None)
                eff.in_states.pop(b, None)
                tr.skipped_cold_blocks.discard(b)
                tr.resumed_cuts.pop(b, None)

            hdr_phis = self._build_loop_header_state(lm)
            if hdr_phis is None:
                return

            visited_inner: set[Block] = set()
            for b in sorted_body:
                if b in visited_inner or b in tr.skipped_cold_blocks:
                    continue
                if b is hdr:
                    self._step.analyze_block(hdr, hdr_phis.state)
                elif b in inner_headers:
                    self.analyze_loop(vt.loop_meta[b])
                    visited_inner.update(vt.loop_meta[b].body)
                else:
                    in_st = self._merger.build_block_entry_state(b)
                    if in_st is not None:
                        self._step.analyze_block(b, in_st)

            live_backs = [be for be in lm.back_preds if be in eff.out_states]
            if not live_backs:
                break

            pred_idx_h = {p: i for i, p in enumerate(hdr.preds)}
            need_rerun = self._verify_carried_virtuals(lm, hdr, live_backs, hdr_phis.field_phis)
            need_rerun = self._verify_rebound_locals(
                lm,
                hdr,
                live_backs,
                hdr_phis.local_phis,
                hdr_phis.live_phis,
                need_rerun,
            )
            if self._check_header_local_and_real_slot_invariants(lm, hdr, live_backs, hdr_phis.local_phis):
                need_rerun = True
            if self._verify_loop_ir_phis(lm, hdr, live_backs, hdr_phis.phi_phis, hdr_phis.opt_phis, pred_idx_h):
                need_rerun = True

            if not need_rerun:
                for phi in lm.forced_escape_phis:
                    for be in live_backs:
                        inc_be = phi.incoming[pred_idx_h[be]]
                        bvid_f = eff.out_states[be].aliases.get(inc_be)
                        if bvid_f is not None:
                            self._materialize_phi_arm_on_edge(hdr, phi, be, inc_be, bvid_f)
                break

            if iteration == max_iters - 2:
                self._force_escape_all_loop_state(lm, sorted_body, hdr_phis)
