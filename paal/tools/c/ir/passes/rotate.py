"""C-IR loop rotation pass converting top-tested `while`/`for` headers into guarded bottom-tested loops."""
import typing as ta

from .....utils import dataclasses as dc
from ..module import IrBlock
from ..module import IrFunction
from ..module import IrModule
from ..ops import Alloca
from ..ops import AtomicCas
from ..ops import AtomicLoad
from ..ops import AtomicRmw
from ..ops import AtomicStore
from ..ops import BinOp
from ..ops import Blit
from ..ops import Branch
from ..ops import Call
from ..ops import CallArg
from ..ops import Cast
from ..ops import CmpOp
from ..ops import Copy
from ..ops import DbgLoc
from ..ops import DynAlloca
from ..ops import IrInst
from ..ops import IrTerm
from ..ops import IrValue
from ..ops import Jump
from ..ops import Load
from ..ops import Phi
from ..ops import PtrAdd
from ..ops import ReadTp
from ..ops import Reg
from ..ops import Store
from ..ops import Switch
from ..ops import UnaryOp
from ..ops import VaArg
from ..ops import VaStart
from ..ops import ZeroMem
from .base import IrPass


##


def _compute_rpo_and_dom(
        blocks: ta.Sequence[IrBlock],
) -> tuple[list[str], dict[str, int], dict[str, list[str]], list[int]]:
    """Compute reachable RPO order, predecessor lists, and bitmask dominators (`dom[i] & (1 << j)` means `j dom i`)."""

    blk_by_lbl = {b.label: b for b in blocks}
    entry = blocks[0].label

    visited: set[str] = set()
    postorder: list[str] = []
    stk: list[tuple[str, int]] = [(entry, 0)]
    visited.add(entry)
    while stk:
        lbl, idx = stk[-1]
        succs = blk_by_lbl[lbl].term.successors()
        if idx < len(succs):
            stk[-1] = (lbl, idx + 1)
            s = succs[idx]
            if s in blk_by_lbl and s not in visited:
                visited.add(s)
                stk.append((s, 0))
        else:
            stk.pop()
            postorder.append(lbl)

    rpo = list(reversed(postorder))
    rpo_idx = {lbl: i for i, lbl in enumerate(rpo)}
    preds: dict[str, list[str]] = {lbl: [] for lbl in rpo}
    for lbl in rpo:
        for s in blk_by_lbl[lbl].term.successors():
            if s in preds:
                preds[s].append(lbl)

    n = len(rpo)
    all_bits = (1 << n) - 1
    dom = [all_bits] * n
    dom[0] = 1
    pred_indices = [[rpo_idx[p] for p in preds[lbl]] for lbl in rpo]

    changed = True
    while changed:
        changed = False
        for i in range(1, n):
            ps = pred_indices[i]
            if not ps:
                continue
            acc = dom[ps[0]]
            for pi in ps[1:]:
                acc &= dom[pi]
            new_d = acc | (1 << i)
            if new_d != dom[i]:
                dom[i] = new_d
                changed = True

    return rpo, rpo_idx, preds, dom


def _natural_loop_nodes(
        hdr: str,
        backedge_preds: ta.Sequence[str],
        preds: ta.Mapping[str, list[str]],
) -> set[str]:
    nodes: set[str] = {hdr}
    work = list(backedge_preds)
    for b in work:
        nodes.add(b)
    while work:
        cur = work.pop()
        if cur == hdr:
            continue
        for p in preds.get(cur, ()):
            if p not in nodes:
                nodes.add(p)
                work.append(p)
    return nodes


def _can_clone_header_inst(inst: IrInst) -> bool:
    return not isinstance(inst, (Alloca, DynAlloca, Phi, VaStart, VaArg))


def _rename_val(v: IrValue, reg_map: ta.Mapping[str, Reg]) -> IrValue:
    if isinstance(v, Reg):
        return reg_map.get(v.name, v)
    return v


def _clone_header_inst(inst: IrInst, reg_map: ta.Mapping[str, Reg]) -> IrInst:
    def rreg(r: Reg) -> Reg:
        return reg_map[r.name]

    if isinstance(inst, Load):
        return Load(rreg(inst.result), _rename_val(inst.addr, reg_map), inst.load_ty, inst.volatile)

    if isinstance(inst, Store):
        return Store(_rename_val(inst.addr, reg_map), _rename_val(inst.value, reg_map), inst.store_ty, inst.volatile)

    if isinstance(inst, Blit):
        return Blit(_rename_val(inst.dst, reg_map), _rename_val(inst.src, reg_map), inst.size)

    if isinstance(inst, ZeroMem):
        return ZeroMem(_rename_val(inst.dst, reg_map), inst.size)

    if isinstance(inst, BinOp):
        return BinOp(rreg(inst.result), inst.op, _rename_val(inst.lhs, reg_map), _rename_val(inst.rhs, reg_map))

    if isinstance(inst, UnaryOp):
        return UnaryOp(rreg(inst.result), inst.op, _rename_val(inst.operand, reg_map))

    if isinstance(inst, CmpOp):
        return CmpOp(rreg(inst.result), inst.pred, _rename_val(inst.lhs, reg_map), _rename_val(inst.rhs, reg_map))

    if isinstance(inst, Cast):
        return Cast(rreg(inst.result), _rename_val(inst.src, reg_map), inst.dst_ty, inst.to_bool)

    if isinstance(inst, PtrAdd):
        return PtrAdd(rreg(inst.result), _rename_val(inst.base, reg_map), _rename_val(inst.offset, reg_map))

    if isinstance(inst, Copy):
        return Copy(rreg(inst.result), _rename_val(inst.src, reg_map))

    if isinstance(inst, Call):
        new_res = rreg(inst.result) if inst.result is not None else None
        new_args = tuple(CallArg(_rename_val(a.value, reg_map), a.ty) for a in inst.args)
        return Call(new_res, _rename_val(inst.callee, reg_map), new_args, inst.ret_ty, inst.vararg_start)

    if isinstance(inst, AtomicLoad):
        return AtomicLoad(rreg(inst.result), _rename_val(inst.addr, reg_map), inst.load_ty, inst.order, inst.volatile)

    if isinstance(inst, AtomicStore):
        return AtomicStore(
            _rename_val(inst.addr, reg_map),
            _rename_val(inst.value, reg_map),
            inst.store_ty,
            inst.order,
            inst.volatile,
        )

    if isinstance(inst, AtomicRmw):
        return AtomicRmw(
            rreg(inst.result),
            inst.op,
            _rename_val(inst.addr, reg_map),
            _rename_val(inst.value, reg_map),
            inst.val_ty,
            inst.order,
        )

    if isinstance(inst, AtomicCas):
        return AtomicCas(
            rreg(inst.result),
            _rename_val(inst.addr, reg_map),
            _rename_val(inst.expected_ptr, reg_map),
            _rename_val(inst.desired, reg_map),
            inst.val_ty,
            inst.weak,
            inst.succ_order,
            inst.fail_order,
        )

    if isinstance(inst, ReadTp):
        return ReadTp(rreg(inst.result))

    return inst


def _redirect_term(term: IrTerm, old_target: str, new_target: str) -> IrTerm:
    if isinstance(term, Jump):
        return Jump(new_target) if term.target == old_target else term

    if isinstance(term, Branch):
        t = new_target if term.if_true == old_target else term.if_true
        f = new_target if term.if_false == old_target else term.if_false
        if t == term.if_true and f == term.if_false:
            return term
        return Branch(term.cond, t, f)

    if isinstance(term, Switch):
        new_cases = tuple((v, new_target if lbl == old_target else lbl) for v, lbl in term.cases)
        new_def = new_target if term.default == old_target else term.default
        return Switch(term.value, new_cases, new_def)

    return term


def _strip_hint_suffix(lbl: str) -> str:
    for sfx in ('.cold', '.unlikely'):
        if lbl.endswith(sfx):
            return lbl[:-len(sfx)]
    return lbl


def _next_rot_id(fn: IrFunction) -> int:
    max_id = -1
    for blk in fn.blocks:
        if blk.label.startswith('_rot'):
            us = blk.label.find('_', 4)
            if us > 4 and blk.label[4:us].isdigit():
                max_id = max(max_id, int(blk.label[4:us]))
        for inst in blk.insts:
            dr = inst.def_reg()
            if dr is not None and dr.name.startswith('_rot'):
                us = dr.name.find('_', 4)
                if us > 4 and dr.name[4:us].isdigit():
                    max_id = max(max_id, int(dr.name[4:us]))
    return max_id + 1


class LoopRotatePass(IrPass):
    """
    Rotates top-tested single-block loop headers (`while`/`for`) into guarded bottom-tested loops:

        entry -> H(guard) -> Branch(cond, body, exit)
        body ... -> backedges -> H_rot(latch) -> Branch(cond', body, exit)

    When followed by `SimplifyCfgPass`, `entry` absorbs `H` and single-backedge loop bodies absorb `H_rot`,
    reducing loop control flow from 2 branches (conditional + back-jump) to 1 backward conditional branch per
    iteration.
    """

    def __init__(self, *, max_header_insts: int = 16, max_rounds: int = 4) -> None:
        super().__init__()

        self._max_header_insts = max_header_insts
        self._max_rounds = max_rounds

    @property
    def name(self) -> str:
        return 'loop-rotate'

    def run(self, mod: IrModule) -> IrModule:
        if not mod.functions:
            return mod
        new_fns = [self._run_fn(fn) for fn in mod.functions]
        if all(a is b for a, b in zip(new_fns, mod.functions)):
            return mod
        return dc.replace(mod, functions=tuple(new_fns))

    def _run_fn(self, fn: IrFunction) -> IrFunction:
        if len(fn.blocks) < 2:
            return fn

        cur_fn = fn
        rot_id = _next_rot_id(cur_fn)
        for _ in range(self._max_rounds):
            nxt_fn, rot_id, rotated_any, skipped_conflict = self._rotate_round(cur_fn, rot_id)
            cur_fn = nxt_fn
            if not rotated_any or not skipped_conflict:
                break
        return cur_fn

    def _rotate_round(self, fn: IrFunction, rot_id: int) -> tuple[IrFunction, int, bool, bool]:
        blocks = list(fn.blocks)
        blk_by_lbl = {b.label: b for b in blocks}
        rpo, rpo_idx, preds, dom = _compute_rpo_and_dom(blocks)
        if len(rpo) < 2:
            return fn, rot_id, False, False

        # Track registers used outside their defining block so we never duplicate a live-out header def.
        def_blk: dict[str, str] = {}
        for b in blocks:
            for inst in b.insts:
                dr = inst.def_reg()
                if dr is not None:
                    def_blk[dr.name] = b.label
        live_out_regs: set[str] = set()
        for b in blocks:
            for inst in b.insts:
                for op in inst.operands():
                    if isinstance(op, Reg) and def_blk.get(op.name) != b.label:
                        live_out_regs.add(op.name)
            for op in b.term.operands():
                if isinstance(op, Reg) and def_blk.get(op.name) != b.label:
                    live_out_regs.add(op.name)

        used_labels = {b.label for b in blocks}
        touched: set[str] = set()
        skipped_conflict = False
        # Plan: list of (hdr_lbl, in_lbl, out_lbl, backedge_preds, latch_blk)
        plans: list[tuple[str, str, str, tuple[str, ...], IrBlock]] = []

        for h_lbl in rpo[1:]:
            h_blk = blk_by_lbl[h_lbl]
            if not isinstance(h_blk.term, Branch):
                continue
            t_lbl, f_lbl = h_blk.term.if_true, h_blk.term.if_false
            if t_lbl in (h_lbl, f_lbl) or f_lbl == h_lbl:
                continue
            if t_lbl not in rpo_idx or f_lbl not in rpo_idx:
                continue

            h_bit = 1 << rpo_idx[h_lbl]
            h_preds = preds[h_lbl]
            if len(h_preds) < 2:
                continue

            back_preds = [p for p in h_preds if dom[rpo_idx[p]] & h_bit]
            entry_preds = [p for p in h_preds if not (dom[rpo_idx[p]] & h_bit)]
            if not back_preds or not entry_preds:
                continue

            real_insts = [i for i in h_blk.insts if not isinstance(i, DbgLoc)]
            if len(real_insts) > self._max_header_insts:
                continue
            if any(not _can_clone_header_inst(i) for i in real_insts):
                continue
            if any((dr := i.def_reg()) is not None and dr.name in live_out_regs for i in real_insts):
                continue

            loop_nodes = _natural_loop_nodes(h_lbl, back_preds, preds)
            t_in = t_lbl in loop_nodes
            f_in = f_lbl in loop_nodes
            if t_in == f_in:
                continue

            in_lbl = t_lbl if t_in else f_lbl
            out_lbl = f_lbl if t_in else t_lbl
            # `H` must dominate `in_lbl` so `H` is the sole loop entry (reducible loop).
            if not (dom[rpo_idx[in_lbl]] & h_bit):
                continue

            involved = {h_lbl, in_lbl, out_lbl, *back_preds}
            if involved & touched:
                skipped_conflict = True
                continue
            touched.update(involved)

            prefix = f'_rot{rot_id}_'
            base_lbl = _strip_hint_suffix(h_lbl)
            latch_lbl = f'_rot{rot_id}_{base_lbl}'
            while latch_lbl in used_labels:
                rot_id += 1
                prefix = f'_rot{rot_id}_'
                latch_lbl = f'_rot{rot_id}_{base_lbl}'
            used_labels.add(latch_lbl)
            rot_id += 1

            reg_map: dict[str, Reg] = {}
            for inst in real_insts:
                dr = inst.def_reg()
                if dr is not None:
                    reg_map[dr.name] = Reg(prefix + dr.name, dr.ty)
            cloned_insts = tuple(_clone_header_inst(i, reg_map) for i in real_insts)
            cloned_cond = _rename_val(h_blk.term.cond, reg_map)
            latch_blk = IrBlock(latch_lbl, cloned_insts, Branch(cloned_cond, t_lbl, f_lbl))
            plans.append((h_lbl, in_lbl, out_lbl, tuple(back_preds), latch_blk))

        if not plans:
            return fn, rot_id, False, skipped_conflict

        # Apply all disjoint rotation plans in one pass.
        redirect_map: dict[str, list[tuple[str, str]]] = {}
        phi_add_map: dict[str, list[tuple[str, str]]] = {}
        insert_after: dict[str, list[IrBlock]] = {}
        pos_by_lbl = {b.label: i for i, b in enumerate(blocks)}

        for h_lbl, in_lbl, out_lbl, plan_backs, latch_blk in plans:
            for bp in plan_backs:
                redirect_map.setdefault(bp, []).append((h_lbl, latch_blk.label))
            phi_add_map.setdefault(in_lbl, []).append((h_lbl, latch_blk.label))
            phi_add_map.setdefault(out_lbl, []).append((h_lbl, latch_blk.label))
            last_bp = max(plan_backs, key=lambda lbl: pos_by_lbl[lbl])
            insert_after.setdefault(last_bp, []).append(latch_blk)

        new_blocks: list[IrBlock] = []
        for blk in blocks:
            insts = blk.insts
            term = blk.term

            if blk.label in phi_add_map and insts and isinstance(insts[0], Phi):
                adds = phi_add_map[blk.label]
                upd_insts: list[IrInst] = []
                for inst in insts:
                    if isinstance(inst, Phi):
                        inc = list(inst.incoming)
                        for old_pred, new_pred in adds:
                            for plbl, pval in inst.incoming:
                                if plbl == old_pred:
                                    inc.append((new_pred, pval))
                                    break
                        upd_insts.append(Phi(inst.result, tuple(inc)))
                    else:
                        upd_insts.append(inst)
                insts = tuple(upd_insts)

            if blk.label in redirect_map:
                for old_t, new_t in redirect_map[blk.label]:
                    term = _redirect_term(term, old_t, new_t)

            new_blocks.append(IrBlock(blk.label, insts, term))
            if blk.label in insert_after:
                new_blocks.extend(insert_after[blk.label])

        return dc.replace(fn, blocks=tuple(new_blocks)), rot_id, True, skipped_conflict
