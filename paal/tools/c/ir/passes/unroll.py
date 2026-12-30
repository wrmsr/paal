"""Simple C-IR counted-loop unrolling pass (constant-trip full unroll + 4x partial unroll for tiny loops)."""
import typing as ta

from .....utils import dataclasses as dc
from ..module import IrBlock
from ..module import IrFunction
from ..module import IrModule
from ..ops import Alloca
from ..ops import AtomicCas
from ..ops import AtomicFence
from ..ops import AtomicLoad
from ..ops import AtomicRmw
from ..ops import AtomicStore
from ..ops import BinOp
from ..ops import BinOpKind
from ..ops import Blit
from ..ops import Branch
from ..ops import Call
from ..ops import Cast
from ..ops import CmpOp
from ..ops import CmpPred
from ..ops import Copy
from ..ops import DbgLoc
from ..ops import DynAlloca
from ..ops import IntConst
from ..ops import IrInst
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
from ..types import IR_I32
from ..types import IR_PTR
from ..types import ScalarKind
from ..types import ScalarType
from .base import IrPass


##


_FLIP_PRED: ta.Mapping[CmpPred, CmpPred] = {
    CmpPred.EQ: CmpPred.EQ,
    CmpPred.NE: CmpPred.NE,
    CmpPred.LT: CmpPred.GT,
    CmpPred.LE: CmpPred.GE,
    CmpPred.GT: CmpPred.LT,
    CmpPred.GE: CmpPred.LE,
}


def _unsigned_scalar(ty: ScalarType) -> ScalarType:
    return ScalarType(ScalarKind.U64 if ty.bit_width == 64 else ScalarKind.U32)


def _find_non_escaping_scalar_allocas(fn: IrFunction) -> dict[str, ScalarType]:
    """Return `{slot_reg_name: scalar_ty}` for `Alloca`s used exclusively by matching-type `Load`/`Store`."""

    allocas: set[str] = set()
    for blk in fn.blocks:
        for inst in blk.insts:
            if isinstance(inst, Alloca):
                allocas.add(inst.result.name)
    if not allocas:
        return {}

    escaped: set[str] = set()
    slot_types: dict[str, ScalarType] = {}

    def mark_if_alloca(val: IrValue) -> None:
        if isinstance(val, Reg) and val.name in allocas:
            escaped.add(val.name)

    for blk in fn.blocks:
        for inst in blk.insts:
            if isinstance(inst, Load):
                if isinstance(inst.addr, Reg) and inst.addr.name in allocas:
                    if inst.volatile or not inst.load_ty.is_int or inst.load_ty.bit_width not in (32, 64):
                        escaped.add(inst.addr.name)
                    else:
                        prev = slot_types.get(inst.addr.name)
                        if prev is not None and prev != inst.load_ty:
                            escaped.add(inst.addr.name)
                        else:
                            slot_types[inst.addr.name] = inst.load_ty
                continue
            if isinstance(inst, Store):
                mark_if_alloca(inst.value)
                if isinstance(inst.addr, Reg) and inst.addr.name in allocas:
                    if inst.volatile or not inst.store_ty.is_int or inst.store_ty.bit_width not in (32, 64):
                        escaped.add(inst.addr.name)
                    else:
                        prev = slot_types.get(inst.addr.name)
                        if prev is not None and prev != inst.store_ty:
                            escaped.add(inst.addr.name)
                        else:
                            slot_types[inst.addr.name] = inst.store_ty
                continue
            for op in inst.operands():
                mark_if_alloca(op)
        for op in blk.term.operands():
            mark_if_alloca(op)

    return {nm: ty for nm, ty in slot_types.items() if nm not in escaped}


def _compute_preds(blocks: ta.Sequence[IrBlock]) -> dict[str, list[str]]:
    preds: dict[str, list[str]] = {b.label: [] for b in blocks}
    for b in blocks:
        for succ in b.term.successors():
            if succ in preds:
                preds[succ].append(b.label)
    return preds


def _clone_inst(inst: IrInst, reg_map: ta.Mapping[str, IrValue], prefix: str) -> IrInst:
    def rval(v: IrValue) -> IrValue:
        if isinstance(v, Reg):
            return reg_map.get(v.name, v)
        return v

    def rreg(r: Reg) -> Reg:
        mapped = reg_map.get(r.name)
        if isinstance(mapped, Reg):
            return mapped
        return Reg(prefix + r.name, r.ty)

    if isinstance(inst, Load):
        return Load(rreg(inst.result), rval(inst.addr), inst.load_ty, inst.volatile)
    if isinstance(inst, Store):
        return Store(rval(inst.addr), rval(inst.value), inst.store_ty, inst.volatile)
    if isinstance(inst, Blit):
        return Blit(rval(inst.dst), rval(inst.src), inst.size)
    if isinstance(inst, ZeroMem):
        return ZeroMem(rval(inst.dst), inst.size)
    if isinstance(inst, BinOp):
        return BinOp(rreg(inst.result), inst.op, rval(inst.lhs), rval(inst.rhs))
    if isinstance(inst, UnaryOp):
        return UnaryOp(rreg(inst.result), inst.op, rval(inst.operand))
    if isinstance(inst, CmpOp):
        return CmpOp(rreg(inst.result), inst.pred, rval(inst.lhs), rval(inst.rhs))
    if isinstance(inst, Cast):
        return Cast(rreg(inst.result), rval(inst.src), inst.dst_ty, inst.to_bool)
    if isinstance(inst, PtrAdd):
        return PtrAdd(rreg(inst.result), rval(inst.base), rval(inst.offset))
    if isinstance(inst, Copy):
        return Copy(rreg(inst.result), rval(inst.src))
    if isinstance(inst, ReadTp):
        return ReadTp(rreg(inst.result))
    return inst


def _eval_const_trip(
        init: int,
        limit: int,
        step: int,
        pred: CmpPred,
        ty: ScalarType,
        *,
        max_trip: int,
) -> int | None:
    """Compute exact trip count <= `max_trip` with full modular wrap semantics, or `None` if unbounded/larger."""

    bits = ty.bit_width
    mask = (1 << bits) - 1
    sign_bit = 1 << (bits - 1)

    def norm(v: int) -> int:
        v &= mask
        if ty.is_signed and (v & sign_bit):
            return v - (1 << bits)
        return v

    def cmp_ok(a: int, b: int) -> bool:
        if pred is CmpPred.LT:
            return a < b
        if pred is CmpPred.LE:
            return a <= b
        if pred is CmpPred.GT:
            return a > b
        if pred is CmpPred.GE:
            return a >= b
        if pred is CmpPred.NE:
            return a != b
        return False

    cur = norm(init)
    lim = norm(limit)
    trip = 0
    while cmp_ok(cur, lim):
        trip += 1
        if trip > max_trip:
            return None
        cur = norm(cur + step)
    return trip


def _is_forbidden_in_unroll_body(inst: IrInst) -> bool:
    return isinstance(
        inst,
        (
            Alloca,
            DynAlloca,
            Call,
            Phi,
            VaStart,
            VaArg,
            AtomicLoad,
            AtomicStore,
            AtomicRmw,
            AtomicCas,
            AtomicFence,
        ),
    )


def _is_forbidden_in_header(inst: IrInst) -> bool:
    return _is_forbidden_in_unroll_body(inst) or isinstance(inst, (Store, Blit, ZeroMem))


@dc.dataclass(frozen=True, slots=True)
class _CountedLoop:
    preheader: str
    header: str
    body_blocks: tuple[str, ...]  # straight-line chain (body,) or (body, step) ending in Jump(header)
    exit_lbl: str
    iv_slot: str
    iv_ty: ScalarType
    header_iv_reg: str
    pred: CmpPred
    limit: IrValue
    limit_slot: str | None  # non-None when `limit` is loaded from a loop-invariant scalar alloca
    step: int  # signed delta (+k for ADD, -k for SUB)
    step_store_idx: int


def _find_loop_chain(
        hdr: IrBlock,
        blk_by_lbl: ta.Mapping[str, IrBlock],
        preds: ta.Mapping[str, list[str]],
) -> tuple[str, tuple[str, ...], str] | None:
    """Match a 1-block or 2-block straight-line loop body `(preheader, (body[, step]), exit_lbl)`."""

    hdr_preds = preds.get(hdr.label, ())
    if len(hdr_preds) != 2 or not isinstance(hdr.term, Branch):
        return None
    body_lbl, exit_lbl = hdr.term.if_true, hdr.term.if_false
    if body_lbl == hdr.label or exit_lbl == hdr.label:
        return None

    body = blk_by_lbl.get(body_lbl)
    if body is None or preds.get(body_lbl, ()) != [hdr.label] or not isinstance(body.term, Jump):
        return None

    chain: tuple[str, ...]
    if body.term.target == hdr.label:
        chain = (body_lbl,)
        latch_lbl = body_lbl
    else:
        step_lbl = body.term.target
        if step_lbl in (hdr.label, body_lbl, exit_lbl):
            return None
        step = blk_by_lbl.get(step_lbl)
        if (
            step is None
            or preds.get(step_lbl, ()) != [body_lbl]
            or not isinstance(step.term, Jump)
            or step.term.target != hdr.label
        ):
            return None
        chain = (body_lbl, step_lbl)
        latch_lbl = step_lbl

    if latch_lbl not in hdr_preds:
        return None
    pre_lbl = hdr_preds[0] if hdr_preds[1] == latch_lbl else hdr_preds[1]
    if pre_lbl == hdr.label or pre_lbl in chain:
        return None
    return pre_lbl, chain, exit_lbl


def _match_counted_loop(
        hdr: IrBlock,
        pre_lbl: str,
        chain: tuple[str, ...],
        exit_lbl: str,
        blk_by_lbl: ta.Mapping[str, IrBlock],
        scalar_allocas: ta.Mapping[str, ScalarType],
        outside_uses: ta.AbstractSet[str],
        *,
        max_body_insts: int,
) -> _CountedLoop | None:
    body_insts: list[IrInst] = []
    for lbl in chain:
        body_insts.extend(blk_by_lbl[lbl].insts)
    if len(body_insts) > max_body_insts or len(hdr.insts) > 8:
        return None

    # Validate header instructions and find the induction compare (unwrapping `cmp.ne(inner_cmp, 0)`).
    hdr_defs: dict[str, IrInst] = {}
    for inst in hdr.insts:
        if _is_forbidden_in_header(inst):
            return None
        dr = inst.def_reg()
        if dr is not None:
            if dr.name in outside_uses:
                return None
            hdr_defs[dr.name] = inst

    if not isinstance(hdr.term, Branch) or not isinstance(hdr.term.cond, Reg):
        return None
    cmp_inst = hdr_defs.get(hdr.term.cond.name)
    if (
        isinstance(cmp_inst, CmpOp)
        and cmp_inst.pred is CmpPred.NE
        and isinstance(cmp_inst.rhs, IntConst)
        and cmp_inst.rhs.value == 0
        and isinstance(cmp_inst.lhs, Reg)
        and isinstance(hdr_defs.get(cmp_inst.lhs.name), CmpOp)
    ):
        cmp_inst = hdr_defs[cmp_inst.lhs.name]
    if not isinstance(cmp_inst, CmpOp) or cmp_inst.pred is CmpPred.EQ:
        return None

    # Locate iv_load in header: either lhs or rhs is `Load(iv_slot)` where `iv_slot` is a non-escaping scalar alloca.
    iv_load: Load | None = None
    limit: IrValue | None = None
    pred: CmpPred = cmp_inst.pred
    if isinstance(cmp_inst.lhs, Reg) and isinstance(hdr_defs.get(cmp_inst.lhs.name), Load):
        cand_ld = hdr_defs[cmp_inst.lhs.name]
        if isinstance(cand_ld, Load) and isinstance(cand_ld.addr, Reg) and cand_ld.addr.name in scalar_allocas:
            iv_load = cand_ld
            limit = cmp_inst.rhs
    elif isinstance(cmp_inst.rhs, Reg) and isinstance(hdr_defs.get(cmp_inst.rhs.name), Load):
        cand_ld = hdr_defs[cmp_inst.rhs.name]
        if isinstance(cand_ld, Load) and isinstance(cand_ld.addr, Reg) and cand_ld.addr.name in scalar_allocas:
            iv_load = cand_ld
            limit = cmp_inst.lhs
            pred = _FLIP_PRED[cmp_inst.pred]

    if iv_load is None or limit is None or not isinstance(iv_load.addr, Reg):
        return None
    iv_slot = iv_load.addr.name
    iv_ty = scalar_allocas[iv_slot]

    # Limit must be loop-invariant: IntConst, reg defined outside loop, or Load of a read-only scalar alloca.
    limit_slot: str | None = None
    if isinstance(limit, Reg) and limit.name in hdr_defs:
        lim_def = hdr_defs[limit.name]
        if (
            isinstance(lim_def, Load)
            and isinstance(lim_def.addr, Reg)
            and lim_def.addr.name in scalar_allocas
            and lim_def.addr.name != iv_slot
            and lim_def.load_ty == iv_ty
        ):
            limit_slot = lim_def.addr.name
        else:
            return None

    # Validate body instructions and locate the single constant-step IV update `store(iv_slot, iv +/- step)`.
    body_defs: dict[str, IrInst] = {}
    iv_store_indices: list[int] = []
    for idx, inst in enumerate(body_insts):
        if _is_forbidden_in_unroll_body(inst):
            return None
        dr = inst.def_reg()
        if dr is not None:
            if dr.name in outside_uses:
                return None
            body_defs[dr.name] = inst
        if isinstance(inst, Store) and isinstance(inst.addr, Reg):
            if inst.addr.name == iv_slot:
                iv_store_indices.append(idx)
            elif limit_slot is not None and inst.addr.name == limit_slot:
                return None

    if isinstance(limit, Reg) and limit.name in body_defs:
        return None
    if len(iv_store_indices) != 1:
        return None

    st_idx = iv_store_indices[0]
    for inst in body_insts[st_idx + 1:]:
        if isinstance(inst, Load) and isinstance(inst.addr, Reg) and inst.addr.name == iv_slot:
            return None

    st = body_insts[st_idx]
    if not isinstance(st, Store) or not isinstance(st.value, Reg):
        return None
    upd = body_defs.get(st.value.name)
    if not isinstance(upd, BinOp) or upd.op not in (BinOpKind.ADD, BinOpKind.SUB):
        return None

    iv_src: IrValue | None = None
    step: int | None = None
    if isinstance(upd.rhs, IntConst):
        iv_src = upd.lhs
        step = upd.rhs.value if upd.op is BinOpKind.ADD else -upd.rhs.value
    elif upd.op is BinOpKind.ADD and isinstance(upd.lhs, IntConst):
        iv_src = upd.rhs
        step = upd.lhs.value
    if iv_src is None or step is None or step == 0 or not isinstance(iv_src, Reg):
        return None

    if iv_src.name != iv_load.result.name:
        src_def = body_defs.get(iv_src.name)
        if not (
            isinstance(src_def, Load)
            and isinstance(src_def.addr, Reg)
            and src_def.addr.name == iv_slot
        ):
            return None

    return _CountedLoop(
        preheader=pre_lbl,
        header=hdr.label,
        body_blocks=chain,
        exit_lbl=exit_lbl,
        iv_slot=iv_slot,
        iv_ty=iv_ty,
        header_iv_reg=iv_load.result.name,
        pred=pred,
        limit=limit,
        limit_slot=limit_slot,
        step=step,
        step_store_idx=st_idx,
    )


def _find_const_init_in_preheader(pre: IrBlock, iv_slot: str) -> int | None:
    """If `pre` jumps straight to header and ends with a constant store to non-escaping `iv_slot`, return it."""

    for inst in reversed(pre.insts):
        if isinstance(inst, Store) and isinstance(inst.addr, Reg) and inst.addr.name == iv_slot:
            if isinstance(inst.value, IntConst):
                return inst.value.value
            return None
    return None


def _retarget_term(term: Jump | Branch | Switch, old_lbl: str, new_lbl: str) -> Jump | Branch | Switch:
    if isinstance(term, Jump):
        return Jump(new_lbl if term.target == old_lbl else term.target)
    if isinstance(term, Branch):
        return Branch(
            term.cond,
            new_lbl if term.if_true == old_lbl else term.if_true,
            new_lbl if term.if_false == old_lbl else term.if_false,
        )
    return Switch(
        term.value,
        tuple((v, new_lbl if lbl == old_lbl else lbl) for v, lbl in term.cases),
        new_lbl if term.default == old_lbl else term.default,
    )


class LoopUnrollPass(IrPass):
    """
    Simple counted-loop unrolling pass over C-IR:
    1. Fully unrolls small constant-trip counted loops (`trip <= max_full_trip`).
    2. Partially unrolls (4x) tiny runtime-bounded unit-step counted loops with an overflow-safe unsigned distance
       guard, falling through to the original scalar loop as the 0..3 epilogue.
    """

    def __init__(
            self,
            *,
            max_full_trip: int = 8,
            max_full_insts: int = 160,
            max_body_insts: int = 24,
            partial_factor: int = 4,
            max_partial_body_insts: int = 18,
    ) -> None:
        super().__init__()

        self._max_full_trip = max_full_trip
        self._max_full_insts = max_full_insts
        self._max_body_insts = max_body_insts
        self._partial_factor = partial_factor
        self._max_partial_body_insts = max_partial_body_insts

    @property
    def name(self) -> str:
        return 'unroll'

    def run(self, mod: IrModule) -> IrModule:
        return dc.replace(mod, functions=tuple(self._run_fn(f) for f in mod.functions))

    def _run_fn(self, fn: IrFunction) -> IrFunction:
        if len(fn.blocks) < 3:
            return fn

        scalar_allocas = _find_non_escaping_scalar_allocas(fn)
        if not scalar_allocas:
            return fn

        blk_by_lbl = {b.label: b for b in fn.blocks}
        preds = _compute_preds(fn.blocks)

        # Compute registers used in a block different from where they are defined (so we never break cross-block SSA).
        def_blk: dict[str, str] = {}
        for b in fn.blocks:
            for inst in b.insts:
                dr = inst.def_reg()
                if dr is not None:
                    def_blk[dr.name] = b.label

        # Find candidate counted loops (skipping any whose header/body overlap another matched loop).
        claimed: set[str] = set()
        matched: list[_CountedLoop] = []
        for blk in fn.blocks:
            if blk.label in claimed:
                continue
            found_chain = _find_loop_chain(blk, blk_by_lbl, preds)
            if found_chain is None:
                continue
            pre_lbl, chain, exit_lbl = found_chain
            loop_blks = {blk.label, *chain}
            if loop_blks & claimed:
                continue
            outside_uses: set[str] = set()
            for ob in fn.blocks:
                if ob.label in loop_blks:
                    continue
                for inst in ob.insts:
                    for op in inst.operands():
                        if isinstance(op, Reg) and def_blk.get(op.name) in loop_blks:
                            outside_uses.add(op.name)
                for op in ob.term.operands():
                    if isinstance(op, Reg) and def_blk.get(op.name) in loop_blks:
                        outside_uses.add(op.name)
            cl = _match_counted_loop(
                blk,
                pre_lbl,
                chain,
                exit_lbl,
                blk_by_lbl,
                scalar_allocas,
                outside_uses,
                max_body_insts=self._max_body_insts,
            )
            if cl is not None:
                claimed.update(loop_blks)
                matched.append(cl)

        if not matched:
            return fn

        blocks = list(fn.blocks)
        used_labels = {b.label for b in blocks}
        uid = 0
        changed = False
        for cl in matched:
            idx_map = {b.label: i for i, b in enumerate(blocks)}
            if (
                cl.header not in idx_map
                or cl.preheader not in idx_map
                or any(lbl not in idx_map for lbl in cl.body_blocks)
            ):
                continue
            pre_blk = blocks[idx_map[cl.preheader]]
            hdr_blk = blocks[idx_map[cl.header]]
            body_insts = tuple(inst for lbl in cl.body_blocks for inst in blocks[idx_map[lbl]].insts)

            # 1. Try constant-trip full unroll.
            if (
                isinstance(cl.limit, IntConst)
                and cl.limit_slot is None
                and isinstance(pre_blk.term, Jump)
                and pre_blk.term.target == cl.header
            ):
                init_val = _find_const_init_in_preheader(pre_blk, cl.iv_slot)
                if init_val is not None:
                    trip = _eval_const_trip(
                        init_val,
                        cl.limit.value,
                        cl.step,
                        cl.pred,
                        cl.iv_ty,
                        max_trip=self._max_full_trip,
                    )
                    if trip is not None and trip * len(body_insts) <= self._max_full_insts:
                        uid += 1
                        unr_insts = self._build_full_unroll(hdr_blk, body_insts, cl, trip, uid)
                        blocks[idx_map[cl.header]] = IrBlock(cl.header, tuple(unr_insts), Jump(cl.exit_lbl))
                        dead_set = set(cl.body_blocks)
                        blocks = [b for b in blocks if b.label not in dead_set]
                        changed = True
                        continue

            # 2. Try 4x partial unroll for tiny unit-step runtime-bounded loops (`<` with +1 or `>` with -1).
            if (
                self._partial_factor >= 2
                and len(body_insts) <= self._max_partial_body_insts
                and isinstance(pre_blk.term, (Jump, Branch, Switch))
                and (
                    (cl.pred is CmpPred.LT and cl.step == 1)
                    or (cl.pred is CmpPred.GT and cl.step == -1)
                )
            ):
                uid += 1
                while f'unrp{uid}_hdr' in used_labels or f'unrp{uid}_body' in used_labels:
                    uid += 1
                used_labels.add(f'unrp{uid}_hdr')
                used_labels.add(f'unrp{uid}_body')
                unr_hdr, unr_body = self._build_partial_unroll(hdr_blk, body_insts, cl, uid)
                pre_idx = idx_map[cl.preheader]
                blocks[pre_idx] = IrBlock(
                    pre_blk.label,
                    pre_blk.insts,
                    _retarget_term(pre_blk.term, cl.header, unr_hdr.label),
                )
                hdr_idx = idx_map[cl.header]
                blocks[hdr_idx:hdr_idx] = [unr_hdr, unr_body]
                changed = True

        if not changed:
            return fn
        return dc.replace(fn, blocks=tuple(blocks))

    def _build_full_unroll(
            self,
            hdr_blk: IrBlock,
            body_insts: ta.Sequence[IrInst],
            cl: _CountedLoop,
            trip: int,
            uid: int,
    ) -> list[IrInst]:
        out: list[IrInst] = []
        for k in range(trip):
            pfx = f'unrf{uid}_{k}_'
            reg_map: dict[str, IrValue] = {}
            for inst in hdr_blk.insts:
                if isinstance(inst, (DbgLoc, CmpOp)):
                    continue
                dr = inst.def_reg()
                if dr is not None:
                    reg_map[dr.name] = Reg(pfx + dr.name, dr.ty)
                out.append(_clone_inst(inst, reg_map, pfx))
            for inst in body_insts:
                if isinstance(inst, DbgLoc):
                    continue
                dr = inst.def_reg()
                if dr is not None:
                    reg_map[dr.name] = Reg(pfx + dr.name, dr.ty)
                out.append(_clone_inst(inst, reg_map, pfx))
        return out

    def _build_partial_unroll(
            self,
            hdr_blk: IrBlock,
            body_insts: ta.Sequence[IrInst],
            cl: _CountedLoop,
            uid: int,
    ) -> tuple[IrBlock, IrBlock]:
        factor = self._partial_factor
        uh_lbl = f'unrp{uid}_hdr'
        ub_lbl = f'unrp{uid}_body'
        u_ty = _unsigned_scalar(cl.iv_ty)

        # Unrolled loop header: check `iv < limit` (or `iv > limit`) AND unsigned distance >= factor.
        uh_insts: list[IrInst] = []
        iv_r = Reg(f'unrp{uid}_iv', cl.iv_ty)
        uh_insts.append(Load(iv_r, Reg(cl.iv_slot, IR_PTR), cl.iv_ty))
        if cl.limit_slot is not None:
            lim_r = Reg(f'unrp{uid}_lim', cl.iv_ty)
            uh_insts.append(Load(lim_r, Reg(cl.limit_slot, IR_PTR), cl.iv_ty))
            lim_val: IrValue = lim_r
        else:
            lim_val = cl.limit
        cmp_ok = Reg(f'unrp{uid}_ok', IR_I32)
        uh_insts.append(CmpOp(cmp_ok, cl.pred, iv_r, lim_val))

        # Overflow-safe unsigned distance `limit - iv` (for step +1) or `iv - limit` (for step -1).
        if cl.iv_ty == u_ty:
            iv_u_val: IrValue = iv_r
        else:
            iv_u = Reg(f'unrp{uid}_ivu', u_ty)
            uh_insts.append(Cast(iv_u, iv_r, u_ty))
            iv_u_val = iv_u

        if lim_val.ir_type() == u_ty:
            lim_u_val: IrValue = lim_val
        elif isinstance(lim_val, IntConst):
            lim_u_val = IntConst(lim_val.value & ((1 << u_ty.bit_width) - 1), u_ty)
        else:
            lim_u = Reg(f'unrp{uid}_limu', u_ty)
            uh_insts.append(Cast(lim_u, lim_val, u_ty))
            lim_u_val = lim_u

        rem_u = Reg(f'unrp{uid}_remu', u_ty)
        has_k = Reg(f'unrp{uid}_hask', IR_I32)
        go_unr = Reg(f'unrp{uid}_go', IR_I32)
        if cl.step > 0:
            uh_insts.append(BinOp(rem_u, BinOpKind.SUB, lim_u_val, iv_u_val))
        else:
            uh_insts.append(BinOp(rem_u, BinOpKind.SUB, iv_u_val, lim_u_val))
        uh_insts.append(CmpOp(has_k, CmpPred.GE, rem_u, IntConst(factor, u_ty)))
        uh_insts.append(BinOp(go_unr, BinOpKind.AND, cmp_ok, has_k))
        unr_hdr = IrBlock(uh_lbl, tuple(uh_insts), Branch(go_unr, ub_lbl, cl.header))

        # Unrolled body: `factor` copies of body (header IV reg bound to each iteration's IV load).
        ub_insts: list[IrInst] = []
        for k in range(factor):
            pfx = f'unrp{uid}_{k}_'
            reg_map: dict[str, IrValue] = {}
            for inst in hdr_blk.insts:
                if isinstance(inst, (DbgLoc, CmpOp)):
                    continue
                dr = inst.def_reg()
                if dr is not None:
                    reg_map[dr.name] = Reg(pfx + dr.name, dr.ty)
                ub_insts.append(_clone_inst(inst, reg_map, pfx))
            for inst in body_insts:
                if isinstance(inst, DbgLoc):
                    continue
                dr = inst.def_reg()
                if dr is not None:
                    reg_map[dr.name] = Reg(pfx + dr.name, dr.ty)
                ub_insts.append(_clone_inst(inst, reg_map, pfx))
        unr_body = IrBlock(ub_lbl, tuple(ub_insts), Jump(uh_lbl))

        return unr_hdr, unr_body
