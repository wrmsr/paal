"""C-IR function inlining pass for small `static inline` and internal helper functions."""
import typing as ta

from paal.utils import check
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
from ..ops import DbgLoc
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
from ..types import IR_PTR
from ..types import AggType
from ..types import IrType
from ..types import ScalarKind
from ..types import ScalarType
from .base import IrPass


##


def _fn_inst_count(fn: IrFunction) -> int:
    return sum(len(b.insts) + 1 for b in fn.blocks)


def _types_compatible(a: IrType, b: IrType) -> bool:
    if isinstance(a, AggType) or isinstance(b, AggType):
        return isinstance(a, AggType) and isinstance(b, AggType) and a.size == b.size
    if isinstance(a, ScalarType) and isinstance(b, ScalarType):
        return a.byte_size == b.byte_size and a.is_float == b.is_float
    return False


def _agg_param_is_readonly(fn: IrFunction, param_name: str) -> bool:
    """True iff an aggregate parameter register is only ever read (never mutated directly in place)."""

    for blk in fn.blocks:
        for inst in blk.insts:
            if isinstance(inst, Blit):
                if isinstance(inst.dst, Reg) and inst.dst.name == param_name:
                    return False
                continue
            if isinstance(inst, Load):
                continue
            for op in inst.operands():
                if isinstance(op, Reg) and op.name == param_name:
                    return False
        for op in blk.term.operands():
            if isinstance(op, Reg) and op.name == param_name:
                return False
    return True


def _fn_is_inlineable(fn: IrFunction, *, max_insts: int, max_inline_insts: int) -> tuple[bool, int]:
    if fn.vararg or not fn.blocks:
        return False, 0
    if fn.linkage is not Linkage.INTERNAL and not fn.is_inline:
        return False, 0
    n_insts = _fn_inst_count(fn)
    limit = max_inline_insts if fn.is_inline else max_insts
    if n_insts > limit:
        return False, 0
    # Reject directly recursive callees and callees with dynamic stack allocations (VLA / alloca) or varargs.
    for blk in fn.blocks:
        if (
            fn.ret_ty is not None
            and fn.ret_ty != ScalarType(ScalarKind.VOID)
            and isinstance(blk.term, Return)
            and blk.term.value is None
        ):
            return False, 0
        for inst in blk.insts:
            if isinstance(inst, (DynAlloca, VaStart, VaArg)):
                return False, 0
            if isinstance(inst, Call) and isinstance(inst.callee, SymAddr) and inst.callee.name == fn.name:
                return False, 0
    return True, n_insts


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


def _zero_for_type(ty: IrType) -> IrValue:
    if isinstance(ty, ScalarType) and ty.kind in (ScalarKind.F32, ScalarKind.F64):
        return FloatConst(0.0, ty)
    return IntConst(0, ty if isinstance(ty, ScalarType) else IR_I64)


def _fresh_round_tag(fn: IrFunction) -> str:
    """Choose a short prefix tag guaranteed not to collide with any existing label or register in `fn`."""

    max_r = -1
    for blk in fn.blocks:
        lbl = blk.label
        if lbl.startswith('inl'):
            tail = lbl[3:]
            if tail.startswith('r'):
                us = tail.find('_')
                if us > 1 and tail[1:us].isdigit():
                    max_r = max(max_r, int(tail[1:us]))
            else:
                max_r = max(max_r, 0)
        for inst in blk.insts:
            dr = inst.def_reg()
            if dr is not None and dr.name.startswith('inl'):
                tail = dr.name[3:]
                if tail.startswith('r'):
                    us = tail.find('_')
                    if us > 1 and tail[1:us].isdigit():
                        max_r = max(max_r, int(tail[1:us]))
                else:
                    max_r = max(max_r, 0)
    return f'inlr{max_r + 1}_'


@dc.dataclass(frozen=True, slots=True)
class _Candidate:
    fn: IrFunction
    n_insts: int
    agg_param_readonly: tuple[bool, ...]
    single_return_block: bool


class InlinePass(IrPass):
    """
    Inlines small `static inline` and internal helper functions directly in C-IR (including `AggType` parameters and
    return values, hoisting callee allocas into caller entry so QBE promotes them to registers).

    Uses a zero-block-split fast path for single-block callees and a single O(N) sweep with deferred `Phi` retargeting
    for multi-block callees so huge dispatch functions with thousands of call sites inline in milliseconds.
    """

    def __init__(
            self,
            *,
            max_callee_insts: int = 48,
            max_inline_callee_insts: int = 96,
            tiny_inline_insts: int = 32,
            max_sites_per_fn: int = 8192,
            max_medium_sites_per_fn: int = 512,
            max_non_inline_sites_per_fn: int = 64,
            max_caller_insts: int = 250_000,
    ) -> None:
        super().__init__()

        self._max_callee_insts = max_callee_insts
        self._max_inline_callee_insts = max_inline_callee_insts
        self._tiny_inline_insts = tiny_inline_insts
        self._max_sites_per_fn = max_sites_per_fn
        self._max_medium_sites_per_fn = max_medium_sites_per_fn
        self._max_non_inline_sites_per_fn = max_non_inline_sites_per_fn
        self._max_caller_insts = max_caller_insts

    @property
    def name(self) -> str:
        return 'inline'

    def run(self, mod: IrModule) -> IrModule:
        candidates: dict[str, _Candidate] = {}
        for f in mod.functions:
            ok, n_insts = _fn_is_inlineable(
                f,
                max_insts=self._max_callee_insts,
                max_inline_insts=self._max_inline_callee_insts,
            )
            if not ok:
                continue
            ro = tuple(
                _agg_param_is_readonly(f, p.name) if isinstance(p.ty, AggType) else True
                for p in f.params
            )
            single_ret = len(f.blocks) == 1 and isinstance(f.blocks[0].term, Return)
            candidates[f.name] = _Candidate(
                fn=f,
                n_insts=n_insts,
                agg_param_readonly=ro,
                single_return_block=single_ret,
            )
        if not candidates:
            return mod
        return dc.replace(
            mod,
            functions=tuple(self._inline_in_fn(f, candidates) for f in mod.functions),
        )

    def _inline_in_fn(self, fn: IrFunction, candidates: ta.Mapping[str, _Candidate]) -> IrFunction:
        # Fast pre-check: skip scanning/rebuilding if `fn` calls no candidate.
        has_candidate = False
        for blk in fn.blocks:
            for inst in blk.insts:
                if (
                    isinstance(inst, Call)
                    and isinstance(inst.callee, SymAddr)
                    and inst.callee.name != fn.name
                    and inst.callee.name in candidates
                ):
                    has_candidate = True
                    break
            if has_candidate:
                break
        if not has_candidate:
            return fn

        round_tag = _fresh_round_tag(fn)
        caller_insts = _fn_inst_count(fn)
        hoisted_allocas: list[Alloca] = []
        out_blocks: list[IrBlock] = []
        cloned_block_indices: set[int] = set()
        exit_lbl_map: dict[str, str] = {}
        site_id = 0
        medium_sites = 0
        non_inline_sites = 0

        for orig_blk in fn.blocks:
            cur_lbl = orig_blk.label
            cur_insts: list[IrInst] = []

            for inst in orig_blk.insts:
                if (
                    site_id >= self._max_sites_per_fn
                    or not isinstance(inst, Call)
                    or not isinstance(inst.callee, SymAddr)
                    or inst.callee.name == fn.name
                ):
                    cur_insts.append(inst)
                    continue
                cand = candidates.get(inst.callee.name)
                if cand is None or not self._can_inline_site(
                    inst,
                    cand,
                    caller_insts=caller_insts,
                    medium_sites=medium_sites,
                    non_inline_sites=non_inline_sites,
                ):
                    cur_insts.append(inst)
                    continue

                callee = cand.fn
                prefix = f'{round_tag}{site_id}_'
                site_id += 1
                caller_insts += cand.n_insts
                if not callee.is_inline:
                    non_inline_sites += 1
                elif cand.n_insts > self._tiny_inline_insts:
                    medium_sites += 1

                # Build parameter bindings (copying mutable aggregate params into a fresh hoisted slot if needed).
                reg_map: dict[str, IrValue] = {}
                for p, arg, is_ro in zip(callee.params, inst.args, cand.agg_param_readonly):
                    if isinstance(p.ty, AggType) and not is_ro:
                        p_slot = Reg(f'{prefix}pagg_{p.name}', IR_PTR)
                        hoisted_allocas.append(Alloca(p_slot, p.ty.size, p.ty.align))
                        cur_insts.append(Blit(dst=p_slot, src=arg.value, size=p.ty.size))
                        reg_map[p.name] = p_slot
                    else:
                        reg_map[p.name] = arg.value

                for cb in callee.blocks:
                    for ci in cb.insts:
                        dr = ci.def_reg()
                        if dr is not None:
                            reg_map[dr.name] = Reg(prefix + dr.name, dr.ty)

                is_agg_ret = isinstance(callee.ret_ty, AggType)
                ret_slot: Reg | None = None
                if is_agg_ret and inst.result is not None:
                    agg_ret = check.isinstance(callee.ret_ty, AggType)
                    ret_slot = Reg(f'{prefix}ret_agg', IR_PTR)
                    hoisted_allocas.append(Alloca(ret_slot, agg_ret.size, agg_ret.align))

                if cand.single_return_block:
                    # Fast path: splice single-block callee inline with zero CFG splitting or Phi updates.
                    cb = callee.blocks[0]
                    for ci in cb.insts:
                        if isinstance(ci, DbgLoc):
                            continue
                        ri = _rename_inst(ci, reg_map, {}, prefix)
                        if isinstance(ri, Alloca):
                            hoisted_allocas.append(ri)
                        else:
                            cur_insts.append(ri)
                    ret_term = check.isinstance(cb.term, Return)
                    if inst.result is not None and ret_term.value is not None:
                        rv = _rename_val(ret_term.value, reg_map)
                        if is_agg_ret and ret_slot is not None:
                            agg_ret = check.isinstance(callee.ret_ty, AggType)
                            cur_insts.append(Blit(dst=ret_slot, src=rv, size=agg_ret.size))
                            cur_insts.append(Copy(inst.result, ret_slot))
                        else:
                            cur_insts.append(Copy(inst.result, rv))
                    continue

                # Multi-block callee: close current block, clone callee blocks, resume in continuation block.
                lbl_map: dict[str, str] = {cb.label: f'{prefix}{cb.label}' for cb in callee.blocks}
                callee_entry_lbl = lbl_map[callee.blocks[0].label]
                cont_lbl = f'{prefix}cont'

                out_blocks.append(IrBlock(cur_lbl, tuple(cur_insts), Jump(callee_entry_lbl)))

                ret_entries: list[tuple[str, IrValue]] = []
                for cb in callee.blocks:
                    new_lbl = lbl_map[cb.label]
                    new_insts: list[IrInst] = []
                    for ci in cb.insts:
                        if isinstance(ci, DbgLoc):
                            continue
                        ri = _rename_inst(ci, reg_map, lbl_map, prefix)
                        if isinstance(ri, Alloca):
                            hoisted_allocas.append(ri)
                        else:
                            new_insts.append(ri)
                    if is_agg_ret and isinstance(cb.term, Return):
                        if ret_slot is not None and cb.term.value is not None:
                            agg_ret = check.isinstance(callee.ret_ty, AggType)
                            rv = _rename_val(cb.term.value, reg_map)
                            new_insts.append(Blit(dst=ret_slot, src=rv, size=agg_ret.size))
                            ret_entries.append((new_lbl, ret_slot))
                        new_term: IrTerm = Jump(cont_lbl)
                    else:
                        new_term = _rename_term(cb.term, reg_map, lbl_map, cont_lbl, ret_entries, new_lbl)
                    cloned_block_indices.add(len(out_blocks))
                    out_blocks.append(IrBlock(new_lbl, tuple(new_insts), new_term))

                cur_lbl = cont_lbl
                cur_insts = []
                if inst.result is not None:
                    if is_agg_ret and ret_slot is not None:
                        cur_insts.append(Copy(inst.result, ret_slot))
                    elif len(ret_entries) == 1:
                        cur_insts.append(Copy(inst.result, ret_entries[0][1]))
                    elif ret_entries:
                        cur_insts.append(Phi(inst.result, tuple(ret_entries)))
                    else:
                        cur_insts.append(Copy(inst.result, _zero_for_type(inst.result.ty)))

            out_blocks.append(IrBlock(cur_lbl, tuple(cur_insts), orig_blk.term))
            if cur_lbl != orig_blk.label:
                exit_lbl_map[orig_blk.label] = cur_lbl

        if site_id == 0:
            return fn

        # Single O(N) pass to retarget original caller Phis whose predecessor blocks were split.
        if exit_lbl_map:
            for bi, blk in enumerate(out_blocks):
                if bi in cloned_block_indices:
                    continue
                if not blk.insts or not isinstance(blk.insts[0], Phi):
                    continue
                changed = False
                new_insts = []
                for inst in blk.insts:
                    if isinstance(inst, Phi):
                        inc = tuple((exit_lbl_map.get(lbl, lbl), v) for lbl, v in inst.incoming)
                        if inc != inst.incoming:
                            changed = True
                            new_insts.append(Phi(inst.result, inc))
                            continue
                    new_insts.append(inst)
                if changed:
                    out_blocks[bi] = IrBlock(blk.label, tuple(new_insts), blk.term)

        if hoisted_allocas:
            entry = out_blocks[0]
            phi_end = 0
            while phi_end < len(entry.insts) and isinstance(entry.insts[phi_end], Phi):
                phi_end += 1
            out_blocks[0] = IrBlock(
                entry.label,
                (*entry.insts[:phi_end], *hoisted_allocas, *entry.insts[phi_end:]),
                entry.term,
            )

        return dc.replace(fn, blocks=tuple(out_blocks))

    def _can_inline_site(
            self,
            inst: Call,
            cand: _Candidate,
            *,
            caller_insts: int,
            medium_sites: int,
            non_inline_sites: int,
    ) -> bool:
        callee = cand.fn
        if len(inst.args) != len(callee.params):
            return False
        if not all(_types_compatible(a.ty, p.ty) for a, p in zip(inst.args, callee.params)):
            return False
        if not _types_compatible(inst.ret_ty, callee.ret_ty):
            return False
        if caller_insts + cand.n_insts > self._max_caller_insts:
            return False
        if not callee.is_inline:
            if non_inline_sites >= self._max_non_inline_sites_per_fn:
                return False
        elif cand.n_insts > self._tiny_inline_insts:
            if medium_sites >= self._max_medium_sites_per_fn:
                return False
        return True
