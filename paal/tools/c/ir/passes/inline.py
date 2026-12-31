"""C-IR function inlining pass for small `static inline` and internal helper functions."""
import typing as ta

from .....utils import check
from .....utils import dataclasses as dc
from ..module import DataSymRef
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
from ..ops import ReadTp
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


def _fn_has_loop(fn: IrFunction) -> bool:
    """True iff `fn`'s CFG contains any backedge in block order."""

    idx_by_lbl = {b.label: i for i, b in enumerate(fn.blocks)}
    for i, blk in enumerate(fn.blocks):
        term = blk.term
        if isinstance(term, Jump):
            if idx_by_lbl.get(term.target, i + 1) <= i:
                return True
        elif isinstance(term, Branch):
            if idx_by_lbl.get(term.if_true, i + 1) <= i or idx_by_lbl.get(term.if_false, i + 1) <= i:
                return True
        elif isinstance(term, Switch):
            if idx_by_lbl.get(term.default, i + 1) <= i:
                return True
            if any(idx_by_lbl.get(lbl, i + 1) <= i for _, lbl in term.cases):
                return True
    return False


def _is_cold_error_callee(fn: IrFunction, *, n_insts: int) -> bool:
    """
    Heuristic identifying non-`inline` error-raising / call-dense helpers (such as CPython's `raise_errmsg` or
    `raise_stop_iteration`) that bloat hot callers when cloned at multiple call sites.
    """

    if fn.is_inline or fn.is_always_inline:
        return False
    if fn.is_cold:
        return True

    call_count = 0
    has_ret = False
    all_error_sentinel_rets = True
    for blk in fn.blocks:
        for inst in blk.insts:
            if isinstance(inst, Call):
                call_count += 1
        if isinstance(blk.term, Return):
            has_ret = True
            rv = blk.term.value
            if rv is not None and not (isinstance(rv, IntConst) and rv.value in (0, -1)):
                all_error_sentinel_rets = False

    if call_count >= 3 and n_insts >= 16:
        return True
    return call_count >= 2 and has_ret and all_error_sentinel_rets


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


def _fn_is_inlineable(
        fn: IrFunction,
        *,
        max_insts: int,
        max_inline_insts: int,
        max_always_inline_insts: int,
        max_spec_insts: int,
        max_single_site_insts: int,
        is_single_site: bool = False,
) -> tuple[bool, int]:
    if fn.vararg or fn.is_noinline or not fn.blocks:
        return False, 0

    if fn.is_cold and not fn.is_always_inline:
        return False, 0

    if fn.linkage is not Linkage.INTERNAL and not fn.is_inline and not fn.is_always_inline:
        return False, 0

    n_insts = _fn_inst_count(fn)

    if fn.is_always_inline:
        limit = max_always_inline_insts
    elif fn.is_inline:
        limit = max(max_inline_insts, max_spec_insts)
    else:
        limit = max(max_insts, max_spec_insts)

    if is_single_site:
        limit = max(limit, max_single_site_insts)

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
    has_loop: bool
    is_cold_error: bool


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
            max_inline_callee_insts: int = 128,
            max_always_inline_insts: int = 512,
            max_spec_callee_insts: int = 256,
            max_single_site_callee_insts: int = 512,
            max_single_site_dispatch_insts: int = 768,
            tiny_inline_insts: int = 36,
            max_sites_per_fn: int = 8192,
            max_medium_sites_per_fn: int = 512,
            max_non_inline_sites_per_fn: int = 64,
            max_caller_insts: int = 280_000,
            max_caller_blocks: int = 1536,
            max_always_inline_caller_blocks: int = 16_384,
    ) -> None:
        super().__init__()

        self._max_callee_insts = max_callee_insts
        self._max_inline_callee_insts = max_inline_callee_insts
        self._max_always_inline_insts = max_always_inline_insts
        self._max_spec_callee_insts = max_spec_callee_insts
        self._max_single_site_callee_insts = max_single_site_callee_insts
        self._max_single_site_dispatch_insts = max_single_site_dispatch_insts
        self._tiny_inline_insts = tiny_inline_insts
        self._max_sites_per_fn = max_sites_per_fn
        self._max_medium_sites_per_fn = max_medium_sites_per_fn
        self._max_non_inline_sites_per_fn = max_non_inline_sites_per_fn
        self._max_caller_insts = max_caller_insts
        self._max_caller_blocks = max_caller_blocks
        self._max_always_inline_caller_blocks = max_always_inline_caller_blocks

    @property
    def name(self) -> str:
        return 'inline'

    def _make_candidate(self, f: IrFunction, *, is_single_site: bool = False) -> _Candidate | None:
        ok, n_insts = _fn_is_inlineable(
            f,
            max_insts=self._max_callee_insts,
            max_inline_insts=self._max_inline_callee_insts,
            max_always_inline_insts=self._max_always_inline_insts,
            max_spec_insts=self._max_spec_callee_insts,
            max_single_site_insts=max(self._max_single_site_callee_insts, self._max_single_site_dispatch_insts),
            is_single_site=is_single_site,
        )
        if not ok:
            return None
        ro = tuple(
            _agg_param_is_readonly(f, p.name) if isinstance(p.ty, AggType) else True
            for p in f.params
        )
        single_ret = len(f.blocks) == 1 and isinstance(f.blocks[0].term, Return)
        return _Candidate(
            fn=f,
            n_insts=n_insts,
            agg_param_readonly=ro,
            single_return_block=single_ret,
            has_loop=_fn_has_loop(f),
            is_cold_error=_is_cold_error_callee(f, n_insts=n_insts),
        )

    def run(self, mod: IrModule) -> IrModule:
        if not mod.functions:
            return mod
        fn_by_name = {f.name: f for f in mod.functions}

        # Compute bottom-up post-order over the intra-module call graph and identify address-taken functions.
        callees_of: dict[str, list[str]] = {}
        call_site_counts: dict[str, int] = {}
        addr_taken: set[str] = set()
        for g in mod.globals_:
            for item in g.items:
                if isinstance(item, DataSymRef):
                    addr_taken.add(item.symbol)

        for f in mod.functions:
            seen_c: set[str] = set()
            cs: list[str] = []
            for blk in f.blocks:
                for inst in blk.insts:
                    if isinstance(inst, Call):
                        if isinstance(inst.callee, SymAddr):
                            cn = inst.callee.name
                            if cn != f.name and cn in fn_by_name:
                                call_site_counts[cn] = call_site_counts.get(cn, 0) + 1
                                if cn not in seen_c:
                                    seen_c.add(cn)
                                    cs.append(cn)
                        for a in inst.args:
                            if isinstance(a.value, SymAddr):
                                addr_taken.add(a.value.name)
                    else:
                        for op in inst.operands():
                            if isinstance(op, SymAddr):
                                addr_taken.add(op.name)
                for op in blk.term.operands():
                    if isinstance(op, SymAddr):
                        addr_taken.add(op.name)
            callees_of[f.name] = cs

        single_site_fns: frozenset[str] = frozenset(
            f.name
            for f in mod.functions
            if (
                f.linkage is Linkage.INTERNAL and
                not f.is_cold and
                call_site_counts.get(f.name, 0) == 1 and
                f.name not in addr_taken
            )
        )

        state: dict[str, int] = {}  # 0/absent=unvisited, 1=visiting, 2=done
        order: list[str] = []
        for f in mod.functions:
            if state.get(f.name, 0) != 0:
                continue
            stk: list[tuple[str, int]] = [(f.name, 0)]
            state[f.name] = 1
            while stk:
                cur, idx = stk[-1]
                cs = callees_of[cur]
                if idx < len(cs):
                    stk[-1] = (cur, idx + 1)
                    nxt = cs[idx]
                    if state.get(nxt, 0) == 0:
                        state[nxt] = 1
                        stk.append((nxt, 0))
                else:
                    stk.pop()
                    state[cur] = 2
                    order.append(cur)

        # Seed candidates from initial definitions (so mutual-recursion edges still see a candidate if eligible),
        # then update each function's candidate entry immediately after its own callees have been inlined into it.
        candidates: dict[str, _Candidate] = {}
        for f in mod.functions:
            c = self._make_candidate(f, is_single_site=(f.name in single_site_fns))
            if c is not None:
                candidates[f.name] = c
        if not candidates:
            return mod

        processed: dict[str, IrFunction] = {}
        for fname in order:
            orig_f = fn_by_name[fname]
            hot_always_inline = orig_f.is_always_inline and call_site_counts.get(fname, 0) >= 8
            updated_f = self._inline_in_fn(
                orig_f,
                candidates,
                single_site_fns=single_site_fns,
                hot_always_inline=hot_always_inline,
            )
            processed[fname] = updated_f
            if updated_f is not orig_f:
                new_c = self._make_candidate(updated_f, is_single_site=(fname in single_site_fns))
                if new_c is not None:
                    candidates[fname] = new_c
                else:
                    candidates.pop(fname, None)

        return dc.replace(
            mod,
            functions=tuple(processed[f.name] for f in mod.functions),
        )

    def _inline_in_fn(
            self,
            fn: IrFunction,
            candidates: ta.Mapping[str, _Candidate],
            *,
            single_site_fns: ta.AbstractSet[str] = frozenset(),
            hot_always_inline: bool = False,
    ) -> IrFunction:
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
        caller_blocks = len(fn.blocks)
        caller_has_loop = _fn_has_loop(fn)
        hoisted_allocas: list[Alloca] = []
        out_blocks: list[IrBlock] = []
        cloned_block_indices: set[int] = set()
        exit_lbl_map: dict[str, str] = {}
        site_id = 0
        medium_sites = 0
        non_inline_sites = 0

        for orig_blk in fn.blocks:
            cur_lbl = orig_blk.label
            site_is_cold = orig_blk.label.endswith('.unlikely')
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
                    is_single_site=(inst.callee.name in single_site_fns),
                    site_is_cold=site_is_cold,
                    caller_has_loop=caller_has_loop,
                    caller_insts=caller_insts,
                    caller_blocks=caller_blocks,
                    caller_hot_always_inline=hot_always_inline,
                    medium_sites=medium_sites,
                    non_inline_sites=non_inline_sites,
                ):
                    cur_insts.append(inst)
                    continue

                callee = cand.fn
                prefix = f'{round_tag}{site_id}_'
                site_id += 1
                caller_insts += cand.n_insts
                if not cand.single_return_block:
                    caller_blocks += len(callee.blocks)
                if not callee.is_inline and callee.name not in single_site_fns:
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
                n_returns = sum(1 for cb in callee.blocks if isinstance(cb.term, Return))
                # QBE's IL parser caps explicit `phi` arity at `NPRED` (63); spill multi-return scalar results through
                # a hoisted `Alloca` when a large `always_inline` callee has many returns so QBE `ssa` promotes it.
                use_scalar_ret_slot = (
                    not is_agg_ret
                    and isinstance(callee.ret_ty, ScalarType)
                    and callee.ret_ty.kind is not ScalarKind.VOID
                    and inst.result is not None
                    and n_returns > 32
                )
                ret_slot: Reg | None = None
                if is_agg_ret and inst.result is not None:
                    agg_ret = check.isinstance(callee.ret_ty, AggType)
                    ret_slot = Reg(f'{prefix}ret_agg', IR_PTR)
                    hoisted_allocas.append(Alloca(ret_slot, agg_ret.size, agg_ret.align))
                elif use_scalar_ret_slot:
                    sc_ret = check.isinstance(callee.ret_ty, ScalarType)
                    ret_slot = Reg(f'{prefix}ret_sc', IR_PTR)
                    hoisted_allocas.append(Alloca(ret_slot, max(4, sc_ret.byte_size), max(4, sc_ret.byte_size)))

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
                    elif use_scalar_ret_slot and isinstance(cb.term, Return):
                        if ret_slot is not None and cb.term.value is not None:
                            sc_ret = check.isinstance(callee.ret_ty, ScalarType)
                            rv = _rename_val(cb.term.value, reg_map)
                            new_insts.append(Store(ret_slot, rv, sc_ret))
                            ret_entries.append((new_lbl, ret_slot))
                        new_term = Jump(cont_lbl)
                    else:
                        new_term = _rename_term(cb.term, reg_map, lbl_map, cont_lbl, ret_entries, new_lbl)
                    cloned_block_indices.add(len(out_blocks))
                    out_blocks.append(IrBlock(new_lbl, tuple(new_insts), new_term))

                cur_lbl = cont_lbl
                cur_insts = []
                if inst.result is not None:
                    if is_agg_ret and ret_slot is not None:
                        cur_insts.append(Copy(inst.result, ret_slot))
                    elif use_scalar_ret_slot and ret_slot is not None:
                        sc_ret = check.isinstance(callee.ret_ty, ScalarType)
                        cur_insts.append(Load(inst.result, ret_slot, sc_ret))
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
            is_single_site: bool = False,
            site_is_cold: bool = False,
            caller_has_loop: bool = False,
            caller_insts: int,
            caller_blocks: int,
            caller_hot_always_inline: bool,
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

        if callee.is_cold and not callee.is_always_inline:
            return False

        # Avoid bloating a hot `always_inline` function (called many times) with large heuristic multi-block helpers
        # before it gets cloned into all of its call sites.
        if caller_hot_always_inline and not callee.is_always_inline and len(callee.blocks) > 4:
            return False

        if callee.is_always_inline:
            if len(callee.blocks) > 8 and caller_blocks + len(callee.blocks) > self._max_always_inline_caller_blocks:
                return False
            return cand.n_insts <= self._max_always_inline_insts

        # Do not inline multi-block helpers at explicitly cold (`.unlikely`) call sites.
        if site_is_cold and not cand.single_return_block:
            return False

        # Keep call-dense / error-raising non-inline helpers out-of-line unless they have a single non-cold call site.
        if cand.is_cold_error and (not is_single_site or site_is_cold):
            return False

        # Prevent large heuristic multi-block helpers from blowing up caller CFG block count while still letting small
        # helpers (<= 8 blocks) inline freely into large dispatch functions.
        if len(callee.blocks) > 8 and caller_blocks + len(callee.blocks) > self._max_caller_blocks:
            return False

        if is_single_site:
            # Avoid merging two non-trivial loop nests into one function, which spikes register spilling under QBE.
            if caller_has_loop and cand.has_loop and caller_blocks >= 32 and len(callee.blocks) > 4:
                return False
            lim = self._max_single_site_callee_insts if caller_has_loop else self._max_single_site_dispatch_insts
            return cand.n_insts <= lim

        has_sym_arg = any(isinstance(a.value, SymAddr) for a in inst.args)

        if not callee.is_inline:
            lim = self._max_spec_callee_insts if has_sym_arg else self._max_callee_insts
            if cand.n_insts > lim or non_inline_sites >= self._max_non_inline_sites_per_fn:
                return False

        else:
            lim = self._max_spec_callee_insts if has_sym_arg else self._max_inline_callee_insts
            if cand.n_insts > lim:
                return False
            if cand.n_insts > self._tiny_inline_insts and medium_sites >= self._max_medium_sites_per_fn:
                return False

        return True
