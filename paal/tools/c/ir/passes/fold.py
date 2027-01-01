"""Constant folding, algebraic simplification, single-store alloca forwarding, and constant branch/switch resolution."""
import collections
import math
import struct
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
from ..ops import BinOpKind
from ..ops import Blit
from ..ops import Branch
from ..ops import Call
from ..ops import CallArg
from ..ops import Cast
from ..ops import CmpOp
from ..ops import CmpPred
from ..ops import Copy
from ..ops import DynAlloca
from ..ops import FloatConst
from ..ops import IntConst
from ..ops import IrInst
from ..ops import IrTerm
from ..ops import IrValue
from ..ops import Jump
from ..ops import Load
from ..ops import Phi
from ..ops import PtrAdd
from ..ops import Reg
from ..ops import Return
from ..ops import Store
from ..ops import Switch
from ..ops import UnaryOp
from ..ops import UnaryOpKind
from ..ops import VaArg
from ..ops import VaStart
from ..ops import ZeroMem
from ..types import IR_I32
from ..types import ScalarKind
from ..types import ScalarType
from .base import IrPass


##


def _mask_int(val: int, ty: ScalarType) -> int:
    bits = ty.bit_width
    mask = (1 << bits) - 1
    raw = val & mask
    if ty.is_signed and raw >= (1 << (bits - 1)):
        return raw - (1 << bits)
    return raw


def _trunc_f32(val: float) -> float:
    try:
        return struct.unpack('<f', struct.pack('<f', val))[0]
    except OverflowError:
        return math.copysign(math.inf, val)


def _norm_float(v: FloatConst) -> float:
    return _trunc_f32(v.value) if v.ty.kind is ScalarKind.F32 else v.value


def _int_to_f32(val: int) -> float:
    # Avoid binary64 double-rounding when narrowing >53-bit integers to binary32: round-to-odd at 53 bits first.
    shift = abs(val).bit_length() - 53
    if shift > 0:
        mask = (1 << shift) - 1
        if val & mask:
            val = (val & ~mask) | (1 << shift)
    return _trunc_f32(float(val))


def _fold_binop(op: BinOpKind, lhs: IrValue, rhs: IrValue, res_ty: ScalarType) -> IrValue | None:
    if isinstance(lhs, IntConst) and isinstance(rhs, IntConst) and res_ty.is_int:
        a, b = lhs.value, rhs.value

        if op is BinOpKind.ADD:
            return IntConst(_mask_int(a + b, res_ty), res_ty)

        if op is BinOpKind.SUB:
            return IntConst(_mask_int(a - b, res_ty), res_ty)

        if op is BinOpKind.MUL:
            return IntConst(_mask_int(a * b, res_ty), res_ty)

        if op is BinOpKind.DIV:
            if b == 0:
                return None

            if res_ty.is_signed:
                if a == -(1 << (res_ty.bit_width - 1)) and b == -1:
                    return None

                q = abs(a) // abs(b)
                if (a < 0) != (b < 0):
                    q = -q
                return IntConst(_mask_int(q, res_ty), res_ty)

            return IntConst(_mask_int(a // b, res_ty), res_ty)

        if op is BinOpKind.REM:
            if b == 0:
                return None

            if res_ty.is_signed:
                if a == -(1 << (res_ty.bit_width - 1)) and b == -1:
                    return None

                q = abs(a) // abs(b)
                if (a < 0) != (b < 0):
                    q = -q
                return IntConst(_mask_int(a - q * b, res_ty), res_ty)

            return IntConst(_mask_int(a % b, res_ty), res_ty)

        if op is BinOpKind.AND:
            return IntConst(_mask_int(a & b, res_ty), res_ty)

        if op is BinOpKind.OR:
            return IntConst(_mask_int(a | b, res_ty), res_ty)

        if op is BinOpKind.XOR:
            return IntConst(_mask_int(a ^ b, res_ty), res_ty)

        if op is BinOpKind.SHL:
            sh = b & (res_ty.bit_width - 1)
            return IntConst(_mask_int(a << sh, res_ty), res_ty)

        if op is BinOpKind.SHR:
            sh = b & (res_ty.bit_width - 1)
            if res_ty.is_signed:
                return IntConst(_mask_int(a >> sh, res_ty), res_ty)
            ua = a & ((1 << res_ty.bit_width) - 1)
            return IntConst(_mask_int(ua >> sh, res_ty), res_ty)

    if isinstance(lhs, FloatConst) and isinstance(rhs, FloatConst) and res_ty.is_float:
        fa, fb = _norm_float(lhs), _norm_float(rhs)

        if op is BinOpKind.ADD:
            r = fa + fb

        elif op is BinOpKind.SUB:
            r = fa - fb

        elif op is BinOpKind.MUL:
            r = fa * fb

        elif op is BinOpKind.DIV:
            if fb == 0.0:
                return None
            r = fa / fb

        else:
            return None

        if res_ty.kind is ScalarKind.F32:
            r = _trunc_f32(r)

        return FloatConst(r, res_ty)

    # Simple algebraic identities when one side is constant.
    if res_ty.is_int and isinstance(rhs, IntConst):
        if (
            op in (BinOpKind.ADD, BinOpKind.SUB, BinOpKind.OR, BinOpKind.XOR, BinOpKind.SHL, BinOpKind.SHR) and
            rhs.value == 0
        ):
            return lhs

        if op is BinOpKind.MUL and rhs.value == 1:
            return lhs

        if op in (BinOpKind.MUL, BinOpKind.AND) and rhs.value == 0:
            return IntConst(0, res_ty)

    if res_ty.is_int and isinstance(lhs, IntConst):
        if op in (BinOpKind.ADD, BinOpKind.OR, BinOpKind.XOR) and lhs.value == 0:
            return rhs

        if op is BinOpKind.MUL and lhs.value == 1:
            return rhs

        if op in (BinOpKind.MUL, BinOpKind.AND) and lhs.value == 0:
            return IntConst(0, res_ty)

    # Same-operand algebraic identities (`x - x -> 0`, `x ^ x -> 0`, `x & x -> x`, `x | x -> x`).
    if res_ty.is_int and isinstance(lhs, Reg) and lhs == rhs:
        if op in (BinOpKind.SUB, BinOpKind.XOR):
            return IntConst(0, res_ty)

        if op in (BinOpKind.AND, BinOpKind.OR):
            return lhs

    return None


def _strength_reduce_binop(inst: BinOp, res_ty: ScalarType) -> BinOp | None:
    """Strength-reduce power-of-2 integer multiplies and unsigned divides/remainders."""

    if not res_ty.is_int or not isinstance(inst.rhs, IntConst):
        return None

    v = inst.rhs.value
    if v <= 1 or (v & (v - 1)) != 0:
        return None

    shift = v.bit_length() - 1
    if shift >= res_ty.bit_width:
        return None

    if inst.op is BinOpKind.MUL:
        return BinOp(inst.result, BinOpKind.SHL, inst.lhs, IntConst(shift, res_ty))

    if not res_ty.is_signed:
        if inst.op is BinOpKind.DIV:
            return BinOp(inst.result, BinOpKind.SHR, inst.lhs, IntConst(shift, res_ty))

        if inst.op is BinOpKind.REM:
            return BinOp(inst.result, BinOpKind.AND, inst.lhs, IntConst(v - 1, res_ty))

    return None


def _fold_unary(op: UnaryOpKind, operand: IrValue, res_ty: ScalarType) -> IrValue | None:
    if isinstance(operand, IntConst) and res_ty.is_int:
        if op is UnaryOpKind.NEG:
            return IntConst(_mask_int(-operand.value, res_ty), res_ty)

        if op is UnaryOpKind.BITNOT:
            return IntConst(_mask_int(~operand.value, res_ty), res_ty)

        if op is UnaryOpKind.CTZ:
            bits = res_ty.bit_width
            v = operand.value & ((1 << bits) - 1)
            r = bits if v == 0 else (v & -v).bit_length() - 1
            return IntConst(r, res_ty)

        if op is UnaryOpKind.CLZ:
            bits = res_ty.bit_width
            v = operand.value & ((1 << bits) - 1)
            return IntConst(bits - v.bit_length(), res_ty)

        if op is UnaryOpKind.BSWAP:
            nbytes = res_ty.byte_size
            v = operand.value & ((1 << (nbytes * 8)) - 1)
            swapped = int.from_bytes(v.to_bytes(nbytes, 'little'), 'big')
            return IntConst(_mask_int(swapped, res_ty), res_ty)

        if op is UnaryOpKind.POPCNT:
            bits = res_ty.bit_width
            v = operand.value & ((1 << bits) - 1)
            return IntConst(v.bit_count(), res_ty)

    if isinstance(operand, FloatConst) and res_ty.is_float and op is UnaryOpKind.NEG:
        fr = -_norm_float(operand)
        return FloatConst(_trunc_f32(fr) if res_ty.kind is ScalarKind.F32 else fr, res_ty)

    return None


def _fold_cmp(pred: CmpPred, lhs: IrValue, rhs: IrValue) -> IrValue | None:
    if isinstance(lhs, IntConst) and isinstance(rhs, IntConst):
        a, b = lhs.value, rhs.value

    elif isinstance(lhs, FloatConst) and isinstance(rhs, FloatConst):
        fa, fb = _norm_float(lhs), _norm_float(rhs)
        if math.isnan(fa) or math.isnan(fb):
            return IntConst(1 if pred is CmpPred.NE else 0, IR_I32)
        a, b = fa, fb  # type: ignore[assignment]

    else:
        return None

    if pred is CmpPred.EQ:
        res = a == b

    elif pred is CmpPred.NE:
        res = a != b

    elif pred is CmpPred.LT:
        res = a < b

    elif pred is CmpPred.LE:
        res = a <= b

    elif pred is CmpPred.GT:
        res = a > b

    else:
        res = a >= b

    return IntConst(1 if res else 0, IR_I32)


def _fold_cast(src: IrValue, dst_ty: ScalarType, to_bool: bool) -> IrValue | None:
    if to_bool:
        if isinstance(src, IntConst):
            return IntConst(1 if src.value != 0 else 0, dst_ty)

        if isinstance(src, FloatConst):
            return IntConst(1 if _norm_float(src) != 0.0 else 0, dst_ty)

        return None

    if isinstance(src, IntConst):
        if dst_ty.is_int or dst_ty.is_ptr:
            return IntConst(_mask_int(src.value, dst_ty), dst_ty)

        if dst_ty.is_float:
            return FloatConst(_int_to_f32(src.value) if dst_ty.kind is ScalarKind.F32 else float(src.value), dst_ty)

    if isinstance(src, FloatConst):
        fv = _norm_float(src)
        if dst_ty.is_float:
            return FloatConst(_trunc_f32(fv) if dst_ty.kind is ScalarKind.F32 else float(fv), dst_ty)

        if dst_ty.is_int and math.isfinite(fv):
            return IntConst(_mask_int(int(fv), dst_ty), dst_ty)

    return None


def _sub(v: IrValue, repl: ta.Mapping[str, IrValue]) -> IrValue:
    steps = 0
    while isinstance(v, Reg) and v.name in repl and steps < 64:
        nxt = repl[v.name]
        if nxt == v:
            break
        v = nxt
        steps += 1
    return v


def _rewrite_inst(inst: IrInst, repl: ta.Mapping[str, IrValue]) -> IrInst:
    if isinstance(inst, DynAlloca):
        return dc.replace(inst, size=_sub(inst.size, repl))

    if isinstance(inst, Load):
        return dc.replace(inst, addr=_sub(inst.addr, repl))

    if isinstance(inst, Store):
        return dc.replace(inst, addr=_sub(inst.addr, repl), value=_sub(inst.value, repl))

    if isinstance(inst, Blit):
        return dc.replace(inst, dst=_sub(inst.dst, repl), src=_sub(inst.src, repl))

    if isinstance(inst, ZeroMem):
        return dc.replace(inst, dst=_sub(inst.dst, repl))

    if isinstance(inst, BinOp):
        return dc.replace(inst, lhs=_sub(inst.lhs, repl), rhs=_sub(inst.rhs, repl))

    if isinstance(inst, UnaryOp):
        return dc.replace(inst, operand=_sub(inst.operand, repl))

    if isinstance(inst, CmpOp):
        return dc.replace(inst, lhs=_sub(inst.lhs, repl), rhs=_sub(inst.rhs, repl))

    if isinstance(inst, Cast):
        return dc.replace(inst, src=_sub(inst.src, repl))

    if isinstance(inst, PtrAdd):
        return dc.replace(inst, base=_sub(inst.base, repl), offset=_sub(inst.offset, repl))

    if isinstance(inst, Copy):
        return dc.replace(inst, src=_sub(inst.src, repl))

    if isinstance(inst, Call):
        return dc.replace(
            inst,
            callee=_sub(inst.callee, repl),
            args=tuple(CallArg(_sub(a.value, repl), a.ty) for a in inst.args),
        )

    if isinstance(inst, Phi):
        return dc.replace(inst, incoming=tuple((lbl, _sub(v, repl)) for lbl, v in inst.incoming))

    if isinstance(inst, VaStart):
        return dc.replace(inst, ap=_sub(inst.ap, repl))

    if isinstance(inst, VaArg):
        return dc.replace(inst, ap=_sub(inst.ap, repl))

    if isinstance(inst, AtomicLoad):
        return dc.replace(inst, addr=_sub(inst.addr, repl))

    if isinstance(inst, AtomicStore):
        return dc.replace(inst, addr=_sub(inst.addr, repl), value=_sub(inst.value, repl))

    if isinstance(inst, AtomicRmw):
        return dc.replace(inst, addr=_sub(inst.addr, repl), value=_sub(inst.value, repl))

    if isinstance(inst, AtomicCas):
        return dc.replace(
            inst,
            addr=_sub(inst.addr, repl),
            expected_ptr=_sub(inst.expected_ptr, repl),
            desired=_sub(inst.desired, repl),
        )

    return inst


def _rewrite_term(term: IrTerm, repl: ta.Mapping[str, IrValue]) -> IrTerm:
    if isinstance(term, Branch):
        cond = _sub(term.cond, repl)
        if isinstance(cond, IntConst):
            return Jump(term.if_true if cond.value != 0 else term.if_false)
        return Branch(cond, term.if_true, term.if_false)

    if isinstance(term, Switch):
        val = _sub(term.value, repl)
        if isinstance(val, IntConst):
            for case_val, lbl in term.cases:
                if case_val == val.value:
                    return Jump(lbl)
            return Jump(term.default)
        return Switch(val, term.cases, term.default)

    if isinstance(term, Return):
        if term.value is not None:
            return Return(_sub(term.value, repl))
        return term

    return term


def _find_single_store_allocas(fn: IrFunction) -> dict[str, IrValue]:
    """
    Identify non-escaping scalar `Alloca` slots written exactly once (non-volatile `Store`) at a point that strictly
    dominates every `Load` of the slot with matching type. Returns `{slot_name: stored_value}`.

    Forwarding these slots in C-IR exposes constant arguments and function-pointer parameters passed to inlined
    helpers (e.g., `do_lookup(..., compare_unicode_unicode)` or `mi_heap_malloc_small_zero(..., false)`) to constant
    folding, branch pruning, and subsequent inlining rounds.
    """

    blocks = fn.blocks
    nblk = len(blocks)
    if nblk == 0:
        return {}

    allocas: set[str] = set()
    for blk in blocks:
        for inst in blk.insts:
            if isinstance(inst, Alloca):
                allocas.add(inst.result.name)
    if not allocas:
        return {}

    disqualified: set[str] = set()
    stores: dict[str, list[tuple[int, int, IrValue, ScalarType]]] = {}
    loads: dict[str, list[tuple[int, int, ScalarType]]] = {}

    for bi, blk in enumerate(blocks):
        for ii, inst in enumerate(blk.insts):
            if isinstance(inst, Alloca):
                continue

            if isinstance(inst, Store):
                if isinstance(inst.value, Reg) and inst.value.name in allocas:
                    disqualified.add(inst.value.name)

                if isinstance(inst.addr, Reg) and inst.addr.name in allocas:
                    if inst.volatile:
                        disqualified.add(inst.addr.name)
                    else:
                        stores.setdefault(inst.addr.name, []).append((bi, ii, inst.value, inst.store_ty))

                continue

            if isinstance(inst, Load):
                if isinstance(inst.addr, Reg) and inst.addr.name in allocas:
                    if inst.volatile:
                        disqualified.add(inst.addr.name)
                    else:
                        loads.setdefault(inst.addr.name, []).append((bi, ii, inst.load_ty))

                continue

            for op in inst.operands():
                if isinstance(op, Reg) and op.name in allocas:
                    disqualified.add(op.name)

        for op in blk.term.operands():
            if isinstance(op, Reg) and op.name in allocas:
                disqualified.add(op.name)

    # Filter to slots with exactly one store and at least one type-matching load.
    raw_cands: list[tuple[str, int, int, IrValue, list[tuple[int, int, ScalarType]]]] = []
    for name in allocas:
        if name in disqualified:
            continue
        st_list = stores.get(name)
        if st_list is None or len(st_list) != 1:
            continue
        ld_list = loads.get(name)
        if not ld_list:
            continue
        sbi, sii, sval, sty = st_list[0]
        if any(lty != sty for _, _, lty in ld_list):
            continue
        raw_cands.append((name, sbi, sii, sval, ld_list))

    if not raw_cands:
        return {}

    # Check dominance lazily only when a candidate store is outside block 0 and has cross-block loads.
    succs: list[tuple[int, ...]] | None = None
    reachable_from_0: set[int] | None = None
    reach_without_cache: dict[int, set[int]] = {}

    def _ensure_cfg() -> tuple[list[tuple[int, ...]], set[int]]:
        nonlocal succs, reachable_from_0
        if succs is not None and reachable_from_0 is not None:
            return succs, reachable_from_0
        lbl_to_idx = {b.label: i for i, b in enumerate(blocks)}
        succs = [
            tuple(lbl_to_idx[s] for s in b.term.successors() if s in lbl_to_idx)
            for b in blocks
        ]
        vis: set[int] = {0}
        q: collections.deque[int] = collections.deque([0])
        while q:
            u = q.popleft()
            for v in succs[u]:
                if v not in vis:
                    vis.add(v)
                    q.append(v)
        reachable_from_0 = vis
        return succs, reachable_from_0

    def _dominates(sbi: int, lbi: int) -> bool:
        if sbi == 0:
            return True
        g_succs, r0 = _ensure_cfg()
        if sbi not in r0 or lbi not in r0:
            return False
        rw = reach_without_cache.get(sbi)
        if rw is None:
            rw = {0}
            q: collections.deque[int] = collections.deque([0])
            while q:
                u = q.popleft()
                for v in g_succs[u]:
                    if v != sbi and v not in rw:
                        rw.add(v)
                        q.append(v)
            reach_without_cache[sbi] = rw
        return lbi not in rw

    promoted: dict[str, IrValue] = {}
    for name, sbi, sii, sval, ld_list in raw_cands:
        ok = True
        for lbi, lii, _ in ld_list:
            if lbi == sbi:
                if lii <= sii:
                    ok = False
                    break
            elif not _dominates(sbi, lbi):
                ok = False
                break
        if ok:
            promoted[name] = sval
    return promoted


class ConstantFoldingPass(IrPass):
    """Folds constants, forwards single-store allocas, propagates trivial copies, and resolves constant branches."""

    @property
    def name(self) -> str:
        return 'constant-fold'

    def run(self, mod: IrModule) -> IrModule:
        return dc.replace(
            mod,
            functions=tuple(self._run_fn(fn) for fn in mod.functions),
        )

    def _run_fn(self, fn: IrFunction) -> IrFunction:
        promoted_slots = _find_single_store_allocas(fn)
        repl: dict[str, IrValue] = {}
        new_blocks: list[IrBlock] = []

        for blk in fn.blocks:
            out_insts: list[IrInst] = []

            for raw_inst in blk.insts:
                if promoted_slots:
                    if isinstance(raw_inst, Alloca) and raw_inst.result.name in promoted_slots:
                        continue

                    if (
                        isinstance(raw_inst, Store) and
                        isinstance(raw_inst.addr, Reg) and
                        raw_inst.addr.name in promoted_slots
                    ):
                        continue

                    if (
                        isinstance(raw_inst, Load) and
                        isinstance(raw_inst.addr, Reg) and
                        raw_inst.addr.name in promoted_slots
                    ):
                        repl[raw_inst.result.name] = _sub(promoted_slots[raw_inst.addr.name], repl)
                        continue

                inst = _rewrite_inst(raw_inst, repl)
                folded: IrValue | None = None

                if isinstance(inst, Copy):
                    folded = inst.src

                elif isinstance(inst, BinOp) and isinstance(inst.result.ty, ScalarType):
                    folded = _fold_binop(inst.op, inst.lhs, inst.rhs, inst.result.ty)
                    if folded is None:
                        reduced = _strength_reduce_binop(inst, inst.result.ty)
                        if reduced is not None:
                            inst = reduced

                elif isinstance(inst, UnaryOp) and isinstance(inst.result.ty, ScalarType):
                    folded = _fold_unary(inst.op, inst.operand, inst.result.ty)

                elif isinstance(inst, CmpOp):
                    folded = _fold_cmp(inst.pred, inst.lhs, inst.rhs)

                elif isinstance(inst, Cast):
                    folded = _fold_cast(inst.src, inst.dst_ty, inst.to_bool)

                elif isinstance(inst, PtrAdd) and isinstance(inst.offset, IntConst) and inst.offset.value == 0:
                    folded = inst.base

                res_reg = inst.def_reg()
                if folded is not None and res_reg is not None:
                    repl[res_reg.name] = folded
                else:
                    out_insts.append(inst)

            new_blocks.append(IrBlock(blk.label, tuple(out_insts), _rewrite_term(blk.term, repl)))

        # Second rewrite pass resolves cross-block / backward-edge references to folded or promoted registers.
        if repl:
            final_blocks: list[IrBlock] = []
            for blk in new_blocks:
                final_blocks.append(IrBlock(
                    blk.label,
                    tuple(_rewrite_inst(i, repl) for i in blk.insts),
                    _rewrite_term(blk.term, repl),
                ))
            out_blocks = final_blocks
        else:
            out_blocks = new_blocks

        # If constant branch/switch folding dropped any CFG edges, prune unreachable blocks and stale phi predecessors
        # so the resulting IR stays valid even when `SimplifyCfgPass` is disabled.
        if out_blocks and any(
            nb.term.successors() != ob.term.successors()
            for nb, ob in zip(out_blocks, fn.blocks)
        ):
            by_label = {b.label: b for b in out_blocks}
            reachable: set[str] = {out_blocks[0].label}
            q: collections.deque[str] = collections.deque([out_blocks[0].label])
            while q:
                cur = q.popleft()
                for succ in by_label[cur].term.successors():
                    if succ in by_label and succ not in reachable:
                        reachable.add(succ)
                        q.append(succ)
            kept = [b for b in out_blocks if b.label in reachable]
            preds: dict[str, set[str]] = {b.label: set() for b in kept}
            for b in kept:
                for succ in b.term.successors():
                    if succ in preds:
                        preds[succ].add(b.label)
            out_blocks = [
                IrBlock(
                    b.label,
                    tuple(
                        dc.replace(inst, incoming=tuple((p, v) for p, v in inst.incoming if p in preds[b.label]))
                        if isinstance(inst, Phi)
                        else inst
                        for inst in b.insts
                    ),
                    b.term,
                )
                for b in kept
            ]

        return dc.replace(fn, blocks=tuple(out_blocks))
