"""C-IR function inlining pass for small `static inline` and internal helper functions."""
import typing as ta

from paal.utils import dataclasses as dc

from ..module import IrBlock
from ..module import IrFunction
from ..module import IrModule
from ..module import Linkage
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
from ..ops import SymAddr
from ..ops import UnaryOp
from ..ops import VaArg
from ..ops import VaStart
from ..ops import ZeroMem
from ..types import IR_I64
from ..types import AggType
from ..types import ScalarKind
from ..types import ScalarType
from .base import IrPass


##


def _fn_inst_count(fn: IrFunction) -> int:
    return sum(len(b.insts) + 1 for b in fn.blocks)


def _fn_is_inlineable(fn: IrFunction, *, max_insts: int) -> bool:
    if fn.vararg or not fn.blocks:
        return False
    if isinstance(fn.ret_ty, AggType):
        return False
    if any(isinstance(p.ty, AggType) for p in fn.params):
        return False
    if fn.linkage is not Linkage.INTERNAL and not fn.is_inline:
        return False
    limit = max_insts * 2 if fn.is_inline else max_insts
    if _fn_inst_count(fn) > limit:
        return False
    # Reject directly recursive callees and callees with dynamic stack allocations (VLA / alloca).
    for blk in fn.blocks:
        if (
            fn.ret_ty is not None
            and isinstance(blk.term, Return)
            and blk.term.value is None
        ):
            return False
        for inst in blk.insts:
            if isinstance(inst, DynAlloca):
                return False
            if isinstance(inst, Call) and isinstance(inst.callee, SymAddr) and inst.callee.name == fn.name:
                return False
    return True


def _rename_val(v: IrValue, reg_map: ta.Mapping[str, IrValue]) -> IrValue:
    if isinstance(v, Reg):
        return reg_map.get(v.name, v)
    return v


def _rename_inst(
        inst: IrInst,
        reg_map: ta.Mapping[str, IrValue],
        lbl_map: ta.Mapping[str, str],
        prefix: str,
) -> IrInst:
    def rreg(r: Reg) -> Reg:
        mapped = reg_map.get(r.name)
        if isinstance(mapped, Reg):
            return mapped
        return Reg(prefix + r.name, r.ty)

    if isinstance(inst, Alloca):
        return Alloca(rreg(inst.result), inst.size, inst.align)
    if isinstance(inst, DynAlloca):
        return DynAlloca(rreg(inst.result), _rename_val(inst.size, reg_map), inst.align)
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
    if isinstance(inst, Phi):
        inc = tuple((lbl_map.get(lbl, lbl), _rename_val(v, reg_map)) for lbl, v in inst.incoming)
        return Phi(rreg(inst.result), inc)
    if isinstance(inst, VaStart):
        return VaStart(_rename_val(inst.ap, reg_map))
    if isinstance(inst, VaArg):
        return VaArg(rreg(inst.result), _rename_val(inst.ap, reg_map), inst.arg_ty)
    if isinstance(inst, AtomicLoad):
        return AtomicLoad(rreg(inst.result), _rename_val(inst.addr, reg_map), inst.load_ty, inst.order)
    if isinstance(inst, AtomicStore):
        return AtomicStore(_rename_val(inst.addr, reg_map), _rename_val(inst.value, reg_map), inst.store_ty, inst.order)
    if isinstance(inst, AtomicRmw):
        return AtomicRmw(
            rreg(inst.result), inst.op, _rename_val(inst.addr, reg_map),
            _rename_val(inst.value, reg_map), inst.val_ty, inst.order,
        )
    if isinstance(inst, AtomicCas):
        return AtomicCas(
            rreg(inst.result), _rename_val(inst.addr, reg_map), _rename_val(inst.expected_ptr, reg_map),
            _rename_val(inst.desired, reg_map), inst.val_ty, inst.weak, inst.succ_order, inst.fail_order,
        )
    return inst


def _rename_term(
        term: IrTerm,
        reg_map: ta.Mapping[str, IrValue],
        lbl_map: ta.Mapping[str, str],
        ret_target: str,
        ret_entries: list[tuple[str, IrValue]],
        cur_lbl: str,
) -> IrTerm:
    if isinstance(term, Jump):
        return Jump(lbl_map.get(term.target, term.target))
    if isinstance(term, Branch):
        return Branch(
            _rename_val(term.cond, reg_map),
            lbl_map.get(term.if_true, term.if_true),
            lbl_map.get(term.if_false, term.if_false),
        )
    if isinstance(term, Switch):
        cases = tuple((val, lbl_map.get(lbl, lbl)) for val, lbl in term.cases)
        return Switch(_rename_val(term.value, reg_map), cases, lbl_map.get(term.default, term.default))
    if isinstance(term, Return):
        if term.value is not None:
            ret_entries.append((cur_lbl, _rename_val(term.value, reg_map)))
        return Jump(ret_target)
    return term


class InlinePass(IrPass):
    """
    Inlines small `static inline` and internal helper functions directly in C-IR (hoisting callee allocas into caller
    entry so QBE promotes them to registers).
    """

    def __init__(self, *, max_callee_insts: int = 48, max_sites_per_fn: int = 16) -> None:
        super().__init__()

        self._max_callee_insts = max_callee_insts
        self._max_sites_per_fn = max_sites_per_fn

    @property
    def name(self) -> str:
        return 'inline'

    def run(self, mod: IrModule) -> IrModule:
        candidates = {
            f.name: f for f in mod.functions
            if _fn_is_inlineable(f, max_insts=self._max_callee_insts)
        }
        if not candidates:
            return mod
        return dc.replace(
            mod,
            functions=tuple(self._inline_in_fn(f, candidates) for f in mod.functions),
        )

    def _inline_in_fn(self, fn: IrFunction, candidates: ta.Mapping[str, IrFunction]) -> IrFunction:
        blocks = list(fn.blocks)
        hoisted_allocas: list[Alloca] = []
        site_id = 0

        bi = 0
        while bi < len(blocks) and site_id < self._max_sites_per_fn:
            blk = blocks[bi]
            inlined_here = False
            for ii, inst in enumerate(blk.insts):
                if (
                    isinstance(inst, Call) and
                    isinstance(inst.callee, SymAddr) and
                    inst.callee.name != fn.name and
                    inst.callee.name in candidates
                ):
                    callee = candidates[inst.callee.name]
                    if len(inst.args) != len(callee.params):
                        continue
                    prefix = f'inl{site_id}_'
                    site_id += 1
                    before = blk.insts[:ii]
                    after = blk.insts[ii + 1:]
                    cont_lbl = f'{prefix}cont'

                    # Build register and label maps for callee clone.
                    reg_map: dict[str, IrValue] = {
                        p.name: arg.value for p, arg in zip(callee.params, inst.args)
                    }
                    lbl_map: dict[str, str] = {cb.label: f'{prefix}{cb.label}' for cb in callee.blocks}
                    for cb in callee.blocks:
                        for ci in cb.insts:
                            dr = ci.def_reg()
                            if dr is not None:
                                reg_map[dr.name] = Reg(prefix + dr.name, dr.ty)

                    callee_entry_lbl = lbl_map[callee.blocks[0].label]
                    ret_entries: list[tuple[str, IrValue]] = []
                    cloned_blocks: list[IrBlock] = []
                    for cb in callee.blocks:
                        new_lbl = lbl_map[cb.label]
                        new_insts: list[IrInst] = []
                        for ci in cb.insts:
                            ri = _rename_inst(ci, reg_map, lbl_map, prefix)
                            if isinstance(ri, Alloca):
                                hoisted_allocas.append(ri)
                            else:
                                new_insts.append(ri)
                        new_term = _rename_term(cb.term, reg_map, lbl_map, cont_lbl, ret_entries, new_lbl)
                        cloned_blocks.append(IrBlock(new_lbl, tuple(new_insts), new_term))

                    # Continuation block receives call result via Copy/Phi and updates downstream Phi preds.
                    cont_insts: list[IrInst] = []
                    if inst.result is not None:
                        if len(ret_entries) == 1:
                            cont_insts.append(Copy(inst.result, ret_entries[0][1]))
                        elif ret_entries:
                            cont_insts.append(Phi(inst.result, tuple(ret_entries)))
                        else:
                            # Callee has no returning paths (e.g., noreturn/trap); keep SSA valid for dead `cont_blk`.
                            rty = inst.result.ty
                            if isinstance(rty, ScalarType) and rty.kind in (ScalarKind.F32, ScalarKind.F64):
                                zero: IrValue = FloatConst(0.0, rty)
                            else:
                                zero = IntConst(0, rty if isinstance(rty, ScalarType) else IR_I64)
                            cont_insts.append(Copy(inst.result, zero))
                    cont_insts.extend(after)

                    head_blk = IrBlock(blk.label, before, Jump(callee_entry_lbl))
                    cont_blk = IrBlock(cont_lbl, tuple(cont_insts), blk.term)

                    # Any successor block with a Phi referencing `blk.label` now receives control from `cont_lbl`.
                    old_lbl = blk.label
                    blocks = [*blocks[:bi], head_blk, *cloned_blocks, cont_blk, *blocks[bi + 1:]]
                    blocks = self._retarget_phis(blocks, old_lbl, cont_lbl, skip_labels=set(lbl_map.values()))
                    inlined_here = True
                    break
            if not inlined_here:
                bi += 1

        if site_id == 0:
            return fn

        if hoisted_allocas:
            entry = blocks[0]
            blocks[0] = IrBlock(entry.label, (*hoisted_allocas, *entry.insts), entry.term)
        return dc.replace(fn, blocks=tuple(blocks))

    def _retarget_phis(
            self,
            blocks: list[IrBlock],
            old_lbl: str,
            new_lbl: str,
            *,
            skip_labels: ta.AbstractSet[str],
    ) -> list[IrBlock]:
        out: list[IrBlock] = []
        for b in blocks:
            if b.label in skip_labels:
                out.append(b)
                continue
            changed = False
            new_insts: list[IrInst] = []
            for inst in b.insts:
                if isinstance(inst, Phi):
                    inc = tuple((new_lbl if lbl == old_lbl else lbl, v) for lbl, v in inst.incoming)
                    if inc != inst.incoming:
                        changed = True
                        new_insts.append(Phi(inst.result, inc))
                        continue
                new_insts.append(inst)
            out.append(IrBlock(b.label, tuple(new_insts), b.term) if changed else b)
        return out
