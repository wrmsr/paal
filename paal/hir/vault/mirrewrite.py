"""`RelocationLowerHooks`, post-legalize `$__pt` MIR rewriter, fail-closed constant auditor, and QBE/ASM emission."""
import contextlib
import struct
import typing as ta

from ...cpy.builder import FrameFunctionBuilder
from ...mir.asan import asan_addrs
from ...mir.asan import instrument_asan
from ...mir.backend import InsMemoCache
from ...mir.backend import InsMemos
from ...mir.nodes import Add
from ...mir.nodes import Alloc
from ...mir.nodes import Arg
from ...mir.nodes import Bin
from ...mir.nodes import Block as MirBlock
from ...mir.nodes import Call as MirCall
from ...mir.nodes import CasB
from ...mir.nodes import Cmp
from ...mir.nodes import ColdCall
from ...mir.nodes import ColdExit
from ...mir.nodes import Comment
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Conv
from ...mir.nodes import Copy
from ...mir.nodes import Function as MirFunction
from ...mir.nodes import GlobalSym
from ...mir.nodes import Inst
from ...mir.nodes import Jmp
from ...mir.nodes import Jnz
from ...mir.nodes import Load
from ...mir.nodes import Macro
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Ret
from ...mir.nodes import ScalarConst
from ...mir.nodes import Store
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...qbe.lite.bits import wrap64
from ...qbe.lite.types import StackMapLoc
from ...sites.caches import GlobalCacheCells
from ...targets import CPU_CAP_AMD64_AVX2
from ...targets import CPU_CAP_AMD64_POPCNT
from ...targets import CPU_CAP_ARM64_LSE
from ...utils import check
from ...utils import dataclasses as dc
from ...workers.base import check_compile_cancelled
from ..ir.graphs import Graph
from ..ir.ops import CallKnown
from ..ir.ops import Const
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardFunction
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardVersionSet
from ..ir.ops import IntToFloat
from ..ir.ops import Op
from ..ir.ops import ReadGlobal
from ..ir.ops import StoreField
from ..lowering.deoptvm import DEOPT_TABLE_PLACEHOLDER
from ..lowering.deoptvm import DeoptTableBuilder
from ..lowering.deps import DepSet
from ..lowering.inputs import LowerHooks
from .artifact import Arm64RelocSpec
from .artifact import BodyCellSlot
from .artifact import BodyCellSpec
from .artifact import DeoptTableSlot
from .artifact import DeoptTableSpec
from .artifact import DepFuncSpec
from .artifact import DepGlobalSpec
from .artifact import DepSetSlot
from .artifact import DepTypeSpec
from .artifact import FloatBitsSlot
from .artifact import HelperSlot
from .artifact import PatchSlot
from .artifact import RawU64Slot
from .artifact import SiteWordsSlot
from .artifact import SiteWordsSpec
from .artifact import SubtypeTableSlot
from .artifact import SubtypeTableSpec
from .reloccommon import _FLOAT
from .reloccommon import _KNOWN_SAFE_IMMS
from .reloccommon import _PT_SYM
from .reloccommon import _WATCHED_WORD
from .reloccommon import HOIST_LOOP_PT_LIMIT
from .reloccommon import UncacheableError
from .reloccommon import _Analysis
from .reloccommon import _in_mapped_memory
from .reloccommon import _read_proc_maps
lazy from ...asm.arches import Arch
lazy from ...asm.bits import align_up
lazy from ...asm.linking import Amd64Linker
lazy from ...asm.linking import link_module
lazy from ...asm.sections import SectionKind
lazy from ...mir.render import block_name
lazy from ...mir.render import comment_text
lazy from ...mir.render import layout as mir_layout
lazy from ...qbe import driver as _qbe_driver
lazy from ...qbe.emit.asm import AsmOut
lazy from ...qbe.emit.asm import set_ins_memos
lazy from ...qbe.frontend import il as _qbe_il
lazy from ...qbe.ir.emitstate import EmitState
lazy from ...qbe.ir.ops import O
lazy from ...qbe.ir.options import CompileOptions


##
# MIR helper nodes (confined strictly to paal/hir/vault)


@dc.dataclass(frozen=True, slots=True)
class RelocConst(MirConst):
    """
    `MirConst` carrying explicit `PatchSlot` provenance (for 32-bit version tags that might collide numerically
    with unrelated integer literals). Because it subclasses `MirConst`, `legalize()` handles it transparently.
    """

    slot: PatchSlot
    is_u32: bool = False


_PT_SYM_VAL = GlobalSym(_PT_SYM)


##
# RelocationLowerHooks (composes with Lowerer via LowerHooks; zero subclassing or rule duplication)


def _tag_inst_versions(inst: Inst, ver_map: ta.Mapping[int, PatchSlot], op: Op) -> Inst:
    """Replace 32-bit version `MirConst` operands emitted by `op` with `RelocConst(val, slot, is_u32=True)`."""

    if isinstance(inst, Cmp) and inst.op in ('ceqw', 'cnew') and type(inst.rhs) is MirConst:
        slot = ver_map.get(inst.rhs.value)
        if slot is not None:
            return dc.replace(inst, rhs=RelocConst(inst.rhs.value, slot, is_u32=True))

    elif isinstance(inst, MirCall) and isinstance(op, StoreField):
        # `StoreField` passes `(Ty.W, MirConst(op.version))` as arg 2 to `paal_store_attr_*`.
        new_args: list[Arg] | None = None
        for idx, a in enumerate(inst.args):
            if a.ty is Ty.W and type(a.val) is MirConst and a.val.value in ver_map:
                if new_args is None:
                    new_args = list(inst.args)
                new_args[idx] = Arg(Ty.W, RelocConst(a.val.value, ver_map[a.val.value], is_u32=True))

        if new_args is not None:
            return dc.replace(inst, args=tuple(new_args))

    return inst


class RelocationLowerHooks(LowerHooks):
    """Composable `LowerHooks` capturing `site_words`, `subtype_tables`, `deps`, `body_cells`, and op versions."""

    def __init__(self, analysis: _Analysis) -> None:
        super().__init__()

        self._analysis = analysis
        self.site_word_specs: list[SiteWordsSpec] = []
        self.subtype_table_specs: list[SubtypeTableSpec] = []
        self.watched_globals_specs: list[DepGlobalSpec] = []
        self.watched_types_specs: list[DepTypeSpec] = []
        self.watched_funcs_specs: list[DepFuncSpec] = []
        self.body_cell_specs: list[BodyCellSpec] = []

    def on_post_init(
            self,
            *,
            graph: Graph,
            deps: DepSet,
            watched_ops: ta.AbstractSet[Op],
            body_cells: GlobalCacheCells | None,
            body_cell: ta.Mapping[GuardGlobal | ReadGlobal, int],
    ) -> None:
        an = self._analysis

        # Capture DepSet watched globals/types/funcs & register DepSet address.
        if deps.has_deps:
            daddr = deps.addr
            an.addr_map[daddr] = DepSetSlot(0)
            for blk in graph.reachable():
                for op in blk.ops:
                    if op not in watched_ops:
                        continue

                    if isinstance(op, GuardGlobal):
                        gref = an.sym.symbolize(op.globals)
                        bref = an.sym.symbolize(op.builtins)
                        oref = an.sym.symbolize(op.obj)
                        spec = DepGlobalSpec(gref, bref, op.global_name, oref)
                        if spec not in self.watched_globals_specs:
                            self.watched_globals_specs.append(spec)

                    elif isinstance(op, GuardClassVersion):
                        cls_obj = op.args[0].obj if (op.args and isinstance(op.args[0], Const)) else None
                        if cls_obj is None:
                            raise UncacheableError('dep_type_no_cls')
                        cref = an.sym.symbolize(cls_obj)
                        tspec = DepTypeSpec(cref)
                        if tspec not in self.watched_types_specs:
                            self.watched_types_specs.append(tspec)

                    elif isinstance(op, GuardFunction):
                        fref = an.sym.symbolize(op.func)
                        fspec = DepFuncSpec(fref, op.own)
                        if fspec not in self.watched_funcs_specs:
                            self.watched_funcs_specs.append(fspec)

                    elif isinstance(op, CallKnown) and op.args and isinstance(op.args[0], Const):
                        fref = an.sym.symbolize(op.args[0].obj)
                        fspec = DepFuncSpec(fref, own=True)
                        if fspec not in self.watched_funcs_specs:
                            self.watched_funcs_specs.append(fspec)

        # Capture body_cells (`GlobalCacheCells`) in exact allocation order.
        if body_cells is not None:
            for idx, (guard, caddr) in enumerate(body_cell.items()):
                an.addr_map[caddr] = BodyCellSlot(idx, addend=0)
                an.addr_map[caddr + _WATCHED_WORD] = BodyCellSlot(idx, addend=_WATCHED_WORD)
                gref = an.sym.symbolize(guard.globals)
                bref = an.sym.symbolize(guard.builtins)
                if isinstance(guard, GuardGlobal):
                    oref = an.sym.symbolize(guard.obj)
                    self.body_cell_specs.append(BodyCellSpec(gref, bref, guard.global_name, True, oref))
                else:
                    self.body_cell_specs.append(BodyCellSpec(gref, bref, guard.global_name, False, None))

    def on_site_words(self, addr: int, count: int, initial: int) -> None:
        idx = len(self.site_word_specs)
        self.site_word_specs.append(SiteWordsSpec(count, initial))
        for k in range(count):
            self._analysis.addr_map[addr + 8 * k] = SiteWordsSlot(idx, addend=8 * k)

    def on_int_table(self, addr: int, values: tuple[int, ...]) -> None:
        idx = len(self.site_word_specs)
        self.site_word_specs.append(SiteWordsSpec(len(values), 0, values))
        self._analysis.addr_map[addr] = SiteWordsSlot(idx, addend=0)

    def on_subtype_table(self, op: GuardVersionSet, addr: int) -> None:
        an = self._analysis
        base_ref = an.sym.symbolize(op.base)
        method_ref = an.sym.symbolize(op.method_func) if op.method_func is not None else None
        idx = len(self.subtype_table_specs)
        self.subtype_table_specs.append(SubtypeTableSpec(
            base_ref=base_ref,
            attr=op.attr,
            kind=op.kind,
            offset=op.offset,
            member_kind=op.member_kind,
            method_ref=method_ref,
            mask=op.mask,
            extra_checks=op.extra_checks,
        ))
        an.addr_map[addr] = SubtypeTableSlot(idx)

    def before_op(self, op: Op, b: FrameFunctionBuilder, graph: Graph) -> ta.Any:
        pins_before = len(graph.pins)
        blk_before = len(b.fn.blocks) - 1
        inst_before = len(b.fn.blocks[blk_before].insts)
        return (pins_before, blk_before, inst_before)

    def after_op(self, op: Op, b: FrameFunctionBuilder, graph: Graph, token: ta.Any) -> None:
        pins_before, blk_before, inst_before = token

        # Capture newly pinned float from `IntToFloat(ConstInt(v))`.
        if isinstance(op, IntToFloat) and len(graph.pins) > pins_before:
            for new_p in graph.pins[pins_before:]:
                if type(new_p) is float:
                    bits = int.from_bytes(struct.pack('<d', new_p), 'little')
                    self._analysis.addr_map[id(new_p) + _FLOAT['fval_offset']] = FloatBitsSlot(bits)

        # Tag version immediates emitted by this exact op.
        ver_map = self._analysis.op_version_slots.get(id(op))
        if ver_map:
            blocks = b.fn.blocks
            for bi in range(blk_before, len(blocks)):
                blk = blocks[bi]
                start = inst_before if bi == blk_before else 0
                for ii in range(start, len(blk.insts)):
                    blk.insts[ii] = _tag_inst_versions(blk.insts[ii], ver_map, op)


##
# Post-legalize MIR -> $__pt rewriter + Fail-Closed Constant Auditor


def _lookup_slot(val: MirValue, addr_map: ta.Mapping[int, PatchSlot]) -> tuple[PatchSlot, bool] | None:
    if isinstance(val, RelocConst):
        return (val.slot, val.is_u32)

    # Test provenance before looking up bits. The same value can occur as both a literal and a pointer.
    if isinstance(val, ScalarConst):
        return None

    if isinstance(val, MirConst):
        slot = addr_map.get(val.value)
        if slot is not None:
            return (slot, False)

    return None


class _PatchTableRewriter:
    """Stateful collaborator rewriting `MirFunction` constants into `.rodata` `$__pt` loads."""

    def __init__(self, addr_map: ta.Mapping[int, PatchSlot]) -> None:
        super().__init__()
        self.addr_map = addr_map
        self.slots: list[PatchSlot] = []
        self._slot_to_idx: dict[PatchSlot, int] = {}
        self._tmp_n = 0

    def intern_slot(self, slot: PatchSlot) -> int:
        idx = self._slot_to_idx.get(slot)
        if idx is None:
            idx = len(self.slots)
            self.slots.append(slot)
            self._slot_to_idx[slot] = idx
        return idx

    def new_tmp(self, prefix: str = 'pt') -> Temp:
        self._tmp_n += 1
        return Temp(f'{prefix}{self._tmp_n}')

    def emit_load(self, out_insts: list[Inst], slot: PatchSlot, is_u32: bool, dst: Temp | None = None) -> Temp:
        idx = self.intern_slot(slot)
        off = idx * 8
        addr_val: MirValue
        if off == 0:
            addr_val = _PT_SYM_VAL
        else:
            p = self.new_tmp('pta')
            out_insts.append(Add(p, Ty.L, _PT_SYM_VAL, MirConst(off)))
            addr_val = p

        d = dst if dst is not None else self.new_tmp('ptv')
        if is_u32:
            out_insts.append(Load(d, Ty.W, addr_val, op='loaduw'))
        else:
            out_insts.append(Load(d, Ty.L, addr_val, op=None))
        return d

    def collect_phi_rewrites(
            self,
            fn: MirFunction,
    ) -> tuple[dict[str, list[tuple[PatchSlot, bool, Temp]]], dict[int, tuple[tuple[str, MirValue], ...]]]:
        pred_inserts: dict[str, list[tuple[PatchSlot, bool, Temp]]] = {}
        phi_rewrites: dict[int, tuple[tuple[str, MirValue], ...]] = {}
        for blk in fn.blocks:
            for inst in blk.insts:
                if not isinstance(inst, MirPhi):
                    continue
                changed = False
                new_inc: list[tuple[str, MirValue]] = []
                for plbl, pval in inst.incoming:
                    found = _lookup_slot(pval, self.addr_map)
                    if found is not None:
                        slot, is_u32 = found
                        self.intern_slot(slot)
                        t = self.new_tmp('ptp')
                        pred_inserts.setdefault(plbl, []).append((slot, is_u32, t))
                        new_inc.append((plbl, t))
                        changed = True
                    else:
                        new_inc.append((plbl, pval))
                if changed:
                    phi_rewrites[id(inst)] = tuple(new_inc)
        return pred_inserts, phi_rewrites

    def hoist_loop_pt_loads(self, fn: MirFunction) -> tuple[dict[tuple[int, bool], Temp], list[Inst]]:
        hoisted: dict[tuple[int, bool], Temp] = {}
        hoist_insts: list[Inst] = []
        if HOIST_LOOP_PT_LIMIT <= 0 or not fn.blocks:
            return hoisted, hoist_insts

        loop_uses: dict[tuple[PatchSlot, bool], int] = {}

        def _count_v(v: MirValue) -> None:
            found = _lookup_slot(v, self.addr_map)
            if found is not None:
                loop_uses[found] = loop_uses.get(found, 0) + 1

        for blk in fn.blocks:
            if not blk.loop or blk.cold:
                continue
            for inst in blk.insts:
                if isinstance(inst, (Copy, Conv)):
                    _count_v(inst.src)
                elif isinstance(inst, (Bin, Cmp)):
                    _count_v(inst.lhs)
                    _count_v(inst.rhs)
                elif isinstance(inst, Load):
                    _count_v(inst.addr)
                elif isinstance(inst, Store):
                    _count_v(inst.val)
                    _count_v(inst.addr)
                elif isinstance(inst, MirCall):
                    _count_v(inst.fn)
                    for a in inst.args:
                        _count_v(a.val)

        if loop_uses:
            ranked = sorted(loop_uses.items(), key=lambda kv: -kv[1])[:HOIST_LOOP_PT_LIMIT]
            for (slot, is_u32), _cnt in ranked:
                idx = self.intern_slot(slot)
                t = self.emit_load(hoist_insts, slot, is_u32, dst=self.new_tmp('pth'))
                hoisted[(idx, is_u32)] = t
        return hoisted, hoist_insts

    def _resolve_cold_indices(self, handler: int, ctx_val: int) -> tuple[int, int]:
        h_slot = self.addr_map.get(handler)
        if h_slot is None:
            raise UncacheableError('coldmap_unknown_handler', f'{handler:#x}')
        h_idx = self.intern_slot(h_slot)
        if ctx_val == DEOPT_TABLE_PLACEHOLDER:
            c_slot: PatchSlot = DeoptTableSlot()
        else:
            found_c = self.addr_map.get(ctx_val)
            if found_c is None:
                raise UncacheableError('coldmap_unknown_ctx', f'{ctx_val:#x}')
            c_slot = found_c
        return h_idx, self.intern_slot(c_slot)

    def rewrite_inst(
            self,
            inst: Inst,
            materialize: ta.Callable[[MirValue], MirValue],
            phi_rewrites: ta.Mapping[int, tuple[tuple[str, MirValue], ...]],
    ) -> Inst:
        if isinstance(inst, MirPhi):
            return dc.replace(inst, incoming=phi_rewrites[id(inst)]) if id(inst) in phi_rewrites else inst

        if isinstance(inst, (Copy, Conv)):
            src = materialize(inst.src)
            return dc.replace(inst, src=src) if src is not inst.src else inst

        if isinstance(inst, (Bin, Cmp)):
            lhs = materialize(inst.lhs)
            rhs = materialize(inst.rhs)
            return dc.replace(inst, lhs=lhs, rhs=rhs) if (lhs is not inst.lhs or rhs is not inst.rhs) else inst

        if isinstance(inst, Load):
            addr = materialize(inst.addr)
            return dc.replace(inst, addr=addr) if addr is not inst.addr else inst

        if isinstance(inst, Store):
            val = materialize(inst.val)
            addr = materialize(inst.addr)
            return dc.replace(inst, val=val, addr=addr) if (val is not inst.val or addr is not inst.addr) else inst

        if isinstance(inst, CasB):
            addr = materialize(inst.addr)
            packed = materialize(inst.packed)
            return (
                dc.replace(inst, addr=addr, packed=packed)
                if (addr is not inst.addr or packed is not inst.packed) else inst
            )

        if isinstance(inst, MirCall):
            fn_v = materialize(inst.fn)
            new_args = tuple(Arg(a.ty, materialize(a.val)) for a in inst.args)
            return dc.replace(inst, fn=fn_v, args=new_args)

        if isinstance(inst, ColdCall):
            h_idx, c_idx = self._resolve_cold_indices(inst.handler, inst.ctx)
            new_vals = tuple(materialize(v) for v in inst.vals)
            return dc.replace(
                inst,
                handler=0,
                ctx=0,
                vals=new_vals,
                handler_sym=_PT_SYM,
                handler_off=8 * h_idx,
                handler_indirect=True,
                ctx_sym=_PT_SYM,
                ctx_off=8 * c_idx,
                ctx_indirect=True,
            )

        return inst

    def rewrite_term(
            self,
            term: ta.Any,
            materialize: ta.Callable[[MirValue], MirValue],
    ) -> ta.Any:
        if isinstance(term, Ret) and term.value is not None:
            rv = materialize(term.value)
            return Ret(rv) if rv is not term.value else term

        if isinstance(term, Jnz):
            cv = materialize(term.cond)
            return dc.replace(term, cond=cv) if cv is not term.cond else term

        if isinstance(term, ColdExit):
            h_idx, c_idx = self._resolve_cold_indices(term.handler, term.ctx)
            new_vals = tuple(materialize(v) for v in term.vals)
            return dc.replace(
                term,
                handler=0,
                ctx=0,
                vals=new_vals,
                handler_sym=_PT_SYM,
                handler_off=8 * h_idx,
                handler_indirect=True,
                ctx_sym=_PT_SYM,
                ctx_off=8 * c_idx,
                ctx_indirect=True,
            )

        return term


def _rewrite_mir_with_patch_table(
        fn: MirFunction,
        addr_map: ta.Mapping[int, PatchSlot],
        extra_safe_imms: ta.AbstractSet[int],
) -> tuple[MirFunction, tuple[PatchSlot, ...]]:
    """
    Replace every relocated `MirConst` / `RelocConst` in `fn` with a load from `.rodata` symbol `$__pt`,
    then run the fail-closed constant auditor over every remaining `MirConst`.
    """

    if asan_addrs() is not None:
        fn = instrument_asan(fn)

    rw = _PatchTableRewriter(addr_map)
    pred_inserts, phi_rewrites = rw.collect_phi_rewrites(fn)
    hoisted, hoist_insts = rw.hoist_loop_pt_loads(fn)

    new_blocks: list[MirBlock] = []
    for b_idx, blk in enumerate(fn.blocks):
        out_insts: list[Inst] = []
        blk_cache: dict[tuple[int, bool], Temp] = dict(hoisted) if b_idx > 0 else {}
        hoist_inserted = (b_idx != 0) or not hoist_insts

        def materialize(v: MirValue) -> MirValue:
            found = _lookup_slot(v, addr_map)
            if found is None:
                return v
            slot, is_u32 = found
            idx = rw.intern_slot(slot)
            key = (idx, is_u32)
            cached = blk_cache.get(key)
            if cached is not None:
                return cached
            t = rw.emit_load(out_insts, slot, is_u32)
            blk_cache[key] = t
            return t

        for inst in blk.insts:
            if not hoist_inserted and not isinstance(inst, Alloc):
                out_insts.extend(hoist_insts)
                blk_cache.update(hoisted)
                hoist_inserted = True
            out_insts.append(rw.rewrite_inst(inst, materialize, phi_rewrites))

        if not hoist_inserted:
            out_insts.extend(hoist_insts)
            blk_cache.update(hoisted)

        for slot, is_u32, dst_t in pred_inserts.get(blk.label, ()):
            idx = rw.intern_slot(slot)
            key = (idx, is_u32)
            cached = blk_cache.get(key)
            if cached is not None:
                out_insts.append(Copy(dst_t, Ty.W if is_u32 else Ty.L, cached))
            else:
                rw.emit_load(out_insts, slot, is_u32, dst=dst_t)
                blk_cache[key] = dst_t

        term = rw.rewrite_term(blk.term, materialize)
        new_blocks.append(MirBlock(blk.label, insts=out_insts, term=term, cold=blk.cold, loop=blk.loop))

    new_fn = MirFunction(fn.name, fn.ret, list(fn.params), new_blocks, meta=dict(fn.meta))
    slot_tuple = tuple(rw.slots)
    _audit_surviving_constants(new_fn, extra_safe_imms, slot_tuple)
    return new_fn, slot_tuple


def _collect_packed_shape_temps(
        fn: MirFunction,
        slots: tuple[PatchSlot, ...],
) -> tuple[set[str], set[str]]:
    push_callee_slots = {
        idx for idx, s in enumerate(slots)
        if isinstance(s, HelperSlot) and s.name == 'hir_push_callee'
    }
    fl_push_slots = {
        idx for idx, s in enumerate(slots)
        if isinstance(s, HelperSlot) and s.name == 'hir_frameless_push_deopt'
    }
    push_callee_temps: set[str] = set()
    fl_push_temps: set[str] = set()
    if not (push_callee_slots or fl_push_slots):
        return push_callee_temps, fl_push_temps

    for blk in fn.blocks:
        addr_slot: dict[str, int] = {}
        for inst in blk.insts:
            if isinstance(inst, Add) and isinstance(inst.lhs, GlobalSym) and type(inst.rhs) is MirConst:
                addr_slot[inst.dst.name] = inst.rhs.value // 8
            elif isinstance(inst, Load):
                sidx = 0 if isinstance(inst.addr, GlobalSym) else (
                    addr_slot.get(inst.addr.name, -1) if isinstance(inst.addr, Temp) else -1
                )
                if sidx in push_callee_slots:
                    push_callee_temps.add(inst.dst.name)
                if sidx in fl_push_slots:
                    fl_push_temps.add(inst.dst.name)
            elif isinstance(inst, Copy) and isinstance(inst.src, Temp):
                if inst.src.name in push_callee_temps:
                    push_callee_temps.add(inst.dst.name)
                if inst.src.name in fl_push_temps:
                    fl_push_temps.add(inst.dst.name)
    return push_callee_temps, fl_push_temps


def _audit_surviving_constants(
        fn: MirFunction,
        extra_safe_imms: ta.AbstractSet[int],
        slots: tuple[PatchSlot, ...],
) -> None:  # noqa: C901
    """
    Fail-closed security & soundness check: verify NO unrelocated Process-1 pointer or unknown large immediate
    survived rewriting into the final MIR.
    """

    maps = _read_proc_maps()
    safe = _KNOWN_SAFE_IMMS | extra_safe_imms
    push_callee_temps, fl_push_temps = _collect_packed_shape_temps(fn, slots)

    def check_val(v: MirValue, where: str, *, allow_packed_shape: bool = False) -> None:
        if isinstance(v, RelocConst):
            raise UncacheableError('unrewritten_reloc_const', f'{v} in {where}')
        if not isinstance(v, MirConst):
            return
        val = v.value
        # Only a proven scalar may overlap a mapping. Membership in the numeric allowlist alone is insufficient.
        if not isinstance(v, ScalarConst) and _in_mapped_memory(val, maps):
            raise UncacheableError('leaked_process_address', f'{val:#x} in {where}')
        if allow_packed_shape:
            return
        if not isinstance(v, ScalarConst) and abs(val) > 0x10000 and val not in safe:
            raise UncacheableError('unaccounted_large_immediate', f'{val:#x} ({val}) in {where}')

    for blk in fn.blocks:
        for inst in blk.insts:
            if isinstance(inst, Copy):
                check_val(inst.src, f'{blk.label}:Copy')
            elif isinstance(inst, (Bin, Cmp)):
                if not isinstance(inst.lhs, GlobalSym):
                    check_val(inst.lhs, f'{blk.label}:{type(inst).__name__}.lhs')
                    check_val(inst.rhs, f'{blk.label}:{type(inst).__name__}.rhs')
            elif isinstance(inst, Load):
                check_val(inst.addr, f'{blk.label}:Load')
            elif isinstance(inst, Store):
                check_val(inst.val, f'{blk.label}:Store.val')
                check_val(inst.addr, f'{blk.label}:Store.addr')
            elif isinstance(inst, CasB):
                check_val(inst.addr, f'{blk.label}:CasB.addr')
                check_val(inst.packed, f'{blk.label}:CasB.packed')
            elif isinstance(inst, Conv):
                check_val(inst.src, f'{blk.label}:Conv')
            elif isinstance(inst, MirCall):
                check_val(inst.fn, f'{blk.label}:Call.fn')
                is_push_callee = isinstance(inst.fn, Temp) and inst.fn.name in push_callee_temps
                is_fl_push = isinstance(inst.fn, Temp) and inst.fn.name in fl_push_temps
                for aidx, a in enumerate(inst.args):
                    check_val(
                        a.val,
                        f'{blk.label}:Call.arg',
                        allow_packed_shape=((is_push_callee and aidx == 4) or (is_fl_push and aidx == 3)),
                    )
            elif isinstance(inst, MirPhi):
                for _, pv in inst.incoming:
                    check_val(pv, f'{blk.label}:Phi')
            elif isinstance(inst, ColdCall):
                if not (inst.handler_sym == _PT_SYM and inst.handler_indirect and inst.handler == 0):
                    check_val(MirConst(inst.handler), f'{blk.label}:ColdCall.handler')
                if not (inst.ctx_sym == _PT_SYM and inst.ctx_indirect and inst.ctx == 0):
                    check_val(MirConst(inst.ctx), f'{blk.label}:ColdCall.ctx')
                for v in inst.vals:
                    check_val(v, f'{blk.label}:ColdCall.val')

        term = blk.term
        if isinstance(term, Ret) and term.value is not None:
            check_val(term.value, f'{blk.label}:Ret')
        elif isinstance(term, Jnz):
            check_val(term.cond, f'{blk.label}:Jnz')
        elif isinstance(term, ColdExit):
            if not (term.handler_sym == _PT_SYM and term.handler_indirect and term.handler == 0):
                check_val(MirConst(term.handler), f'{blk.label}:ColdExit.handler')
            if not (term.ctx_sym == _PT_SYM and term.ctx_indirect and term.ctx == 0):
                check_val(MirConst(term.ctx), f'{blk.label}:ColdExit.ctx')
            for v in term.vals:
                check_val(v, f'{blk.label}:ColdExit.val')


##
# Render rewritten MIR to QBE IL records + compile/link with QBE & ASM


_QBE_TABLES: tuple[ta.Mapping[Ty, ta.Any], ta.Mapping[Ty, ta.Any], ta.Mapping[Ty, ta.Any]] | None = None
_ASM_ARCHES_CACHE: ta.Mapping[str, ta.Any] | None = None


def _get_qbe_tables() -> tuple[ta.Mapping[Ty, ta.Any], ta.Mapping[Ty, ta.Any], ta.Mapping[Ty, ta.Any]]:
    global _QBE_TABLES
    t = _QBE_TABLES
    if t is None:
        cls_map = frozendict({
            Ty.W: _qbe_il.Cls.W,
            Ty.L: _qbe_il.Cls.L,
            Ty.S: _qbe_il.Cls.S,
            Ty.D: _qbe_il.Cls.D,
        })
        load_ops = frozendict({ty: _qbe_il.MNEMONICS[f'load{ty.value}'] for ty in Ty})
        store_ops = frozendict({ty: _qbe_il.MNEMONICS[f'store{ty.value}'] for ty in Ty})
        t = (cls_map, load_ops, store_ops)
        _QBE_TABLES = t
    return t


def _get_asm_arches() -> ta.Mapping[str, ta.Any]:
    global _ASM_ARCHES_CACHE
    m = _ASM_ARCHES_CACHE
    if m is None:
        m = frozendict({
            'arm64': Arch.ARM64,
            'amd64': Arch.AMD64,
        })
        _ASM_ARCHES_CACHE = m
    return m


def _warm_inproc_backend(arch: str) -> None:
    """Eagerly resolve lazy backend imports on `paal-clean` before any in-process relocatable compile."""

    _ = (
        Arch,
        align_up,
        Amd64Linker,
        link_module,
        SectionKind,
        block_name,
        comment_text,
        mir_layout,
        _qbe_driver,
        _qbe_il,
        AsmOut,
        set_ins_memos,
        EmitState,
        O,
        CompileOptions,
    )
    _get_qbe_tables()
    _get_asm_arches()
    if arch == 'arm64':
        _make_qbe_target('arm64')
        _make_qbe_target('arm64', cpu_caps=0)
        _make_qbe_target('arm64', cpu_caps=CPU_CAP_ARM64_LSE)
    elif arch == 'amd64':
        _make_qbe_target('amd64')
        for caps in (
            0,
            CPU_CAP_AMD64_POPCNT,
            CPU_CAP_AMD64_AVX2,
            CPU_CAP_AMD64_POPCNT | CPU_CAP_AMD64_AVX2,
        ):
            _make_qbe_target('amd64', cpu_caps=caps)


def _make_qbe_target(arch: str, *, cpu_caps: int | None = None) -> ta.Any:
    if arch == 'amd64':
        from ...qbe.arch.amd64 import targ as amd64_targ  # noqa: PLC0415

        if cpu_caps is not None:
            return amd64_targ.t_amd64_sysv(
                popcnt=bool(cpu_caps & CPU_CAP_AMD64_POPCNT),
                avx2=bool(cpu_caps & CPU_CAP_AMD64_AVX2),
            )
        return amd64_targ.t_amd64_sysv()

    if arch == 'arm64':
        from ...qbe.arch.arm64 import targ as arm64_targ  # noqa: PLC0415

        if cpu_caps is not None:
            return arm64_targ.t_arm64(lse=bool(cpu_caps & CPU_CAP_ARM64_LSE))
        return arm64_targ.t_arm64()

    raise UncacheableError('unsupported_arch', arch)


def _render_reloc_records(fn: MirFunction, n_slots: int) -> list[_qbe_il.Record]:
    """Render `fn` (containing `GlobalSym`) plus `.rodata` `$__pt` data definition to QBE IL records."""

    cls_map, load_ops, store_ops = _get_qbe_tables()
    cold = {b.label for b in fn.blocks if b.cold}
    out: list[_qbe_il.Record] = []
    temps: dict[str, _qbe_il.Temp] = {}
    ints: dict[int, _qbe_il.Int] = {}
    pt_global = _qbe_il.Global(_PT_SYM)

    def get_int(v: int) -> _qbe_il.Int:
        c = ints.get(v)
        if c is None:
            c = ints[v] = _qbe_il.Int(wrap64(v))
        return c

    def get_val(v: MirValue) -> _qbe_il.Operand:
        if isinstance(v, Temp):
            t = temps.get(v.name)
            if t is None:
                t = temps[v.name] = _qbe_il.Temp(v.name)
            return t
        if isinstance(v, GlobalSym):
            return pt_global if v.name == _PT_SYM else _qbe_il.Global(v.name)
        if isinstance(v, MirConst):
            return get_int(v.value)
        raise TypeError(v)

    def bname(lbl: str) -> str:
        return block_name(lbl, cold)

    def cold_target(addr: int, sym: str | None, off: int, indirect: bool) -> _qbe_il.ColdTarget:
        if sym is not None:
            return _qbe_il.ColdTarget(_qbe_il.SymRef(sym, off), indirect=indirect)
        return _qbe_il.ColdTarget(get_int(addr), indirect=False)

    params = tuple(_qbe_il.Param(cls_map[p.ty], p.temp.name) for p in fn.params)
    out.append(_qbe_il.FuncBegin(fn.name, cls_map[fn.ret] if fn.ret is not None else None, params))
    for blk in mir_layout(fn):
        term = check.not_none(blk.term)
        out.append(_qbe_il.Label(bname(blk.label)))
        for inst in blk.insts:
            if isinstance(inst, Comment):
                out.append(_qbe_il.Comment(comment_text(inst.text).strip()))
            elif isinstance(inst, Macro):
                raise TypeError(f'unexpanded macro {type(inst).__name__}')
            elif isinstance(inst, Copy):
                out.append(_qbe_il.Ins(O.copy, (get_val(inst.src),), _qbe_il.Def(inst.dst.name, cls_map[inst.ty])))
            elif isinstance(inst, MirPhi):
                out.append(_qbe_il.Phi(
                    _qbe_il.Def(inst.dst.name, cls_map[inst.ty]),
                    tuple((bname(lbl), get_val(v)) for lbl, v in inst.incoming),
                ))
            elif isinstance(inst, (Bin, Cmp)):
                out.append(_qbe_il.Ins(
                    _qbe_il.MNEMONICS[inst.op],
                    (get_val(inst.lhs), get_val(inst.rhs)),
                    _qbe_il.Def(inst.dst.name, cls_map[inst.ty]),
                ))
            elif isinstance(inst, Load):
                op = _qbe_il.MNEMONICS[inst.op] if inst.op is not None else load_ops[inst.ty]
                out.append(_qbe_il.Ins(op, (get_val(inst.addr),), _qbe_il.Def(inst.dst.name, cls_map[inst.ty])))
            elif isinstance(inst, Store):
                op = _qbe_il.MNEMONICS[inst.op] if inst.op is not None else store_ops[inst.ty]
                out.append(_qbe_il.Ins(op, (get_val(inst.val), get_val(inst.addr))))
            elif isinstance(inst, CasB):
                out.append(_qbe_il.Ins(
                    O.casb,
                    (get_val(inst.addr), get_val(inst.packed)),
                    _qbe_il.Def(inst.dst.name, _qbe_il.Cls.W),
                ))
            elif isinstance(inst, Alloc):
                out.append(_qbe_il.Ins(O.alloc8, (get_int(inst.size),), _qbe_il.Def(inst.dst.name, _qbe_il.Cls.L)))
            elif isinstance(inst, Conv):
                out.append(_qbe_il.Ins(
                    _qbe_il.MNEMONICS[inst.op],
                    (get_val(inst.src),),
                    _qbe_il.Def(inst.dst.name, cls_map[inst.ty]),
                ))
            elif isinstance(inst, MirCall):
                args = tuple(_qbe_il.Arg(cls_map[a.ty], get_val(a.val)) for a in inst.args)
                dst = _qbe_il.Def(inst.dst.name, cls_map[check.not_none(inst.ty)]) if inst.dst is not None else None
                out.append(_qbe_il.Call(get_val(inst.fn), args, dst, cc=inst.cc))
            elif isinstance(inst, ColdCall):
                h_t = cold_target(inst.handler, inst.handler_sym, inst.handler_off, inst.handler_indirect)
                c_t = cold_target(inst.ctx, inst.ctx_sym, inst.ctx_off, inst.ctx_indirect)
                dst_cm = _qbe_il.Def(inst.dst.name, _qbe_il.Cls.L) if inst.dst is not None else None
                out.append(_qbe_il.ColdMap(
                    inst.site_id,
                    h_t,
                    c_t,
                    tuple(get_val(v) for v in inst.vals),
                    is_ret=False,
                    dst=dst_cm,
                    sparse_regs=inst.sparse_regs,
                ))
            else:
                raise TypeError(inst)

        if isinstance(term, Jmp):
            out.append(_qbe_il.Jmp(bname(term.target)))
        elif isinstance(term, Jnz):
            out.append(_qbe_il.Jnz(get_val(term.cond), bname(term.if_true), bname(term.if_false)))
        elif isinstance(term, Ret):
            out.append(_qbe_il.Ret(None if term.value is None else get_val(term.value)))
        elif isinstance(term, ColdExit):
            h_t = cold_target(term.handler, term.handler_sym, term.handler_off, term.handler_indirect)
            c_t = cold_target(term.ctx, term.ctx_sym, term.ctx_off, term.ctx_indirect)
            out.append(_qbe_il.ColdMap(
                term.site_id,
                h_t,
                c_t,
                tuple(get_val(v) for v in term.vals),
                is_ret=True,
                dst=None,
                sparse_regs=term.sparse_regs,
            ))
        else:
            raise TypeError(term)

    out.append(_qbe_il.FuncEnd())

    if n_slots > 0:
        out.append(_qbe_il.DataBegin(
            name=_PT_SYM,
            align=8,
            linkage=_qbe_il.Linkage(section='".rodata"'),
        ))
        out.append(_qbe_il.DataItem(_qbe_il.Size.Z, _qbe_il.Int(8 * n_slots)))
        out.append(_qbe_il.DataEnd())

    return out


def _assemble_relocatable(
        fn: MirFunction,
        n_slots: int,
        arch: str,
        *,
        cpu_caps: int | None = None,
        worker: ta.Any = None,
        stackmaps_out: dict[int, tuple[StackMapLoc, ...]] | None = None,
        ins_memos: InsMemos | None = None,
        vectorize: bool = False,
) -> tuple[bytes, int, tuple[Arm64RelocSpec, ...]]:
    """
    Compile `fn` + `$__pt` through QBE & ASM into `(text_bytes, pt_offset, arm64_relocs)`.
    - On `amd64`: links at `base=0`, returning 100% PIC `text_bytes` (padded up to `pt_offset`), `arm64_relocs=()`.
    - On `arm64`: returns raw `.text` (padded up to `pt_offset`) + `Arm64RelocSpec`s targeting `'__pt'`.
    When `worker` (a `RelocWorkerClient` or `RelocWorkerPool`) is supplied, MIR rendering + QBE + ASM all run in an
    isolated subprocess (falling back in-process on any pipe error).
    """

    check_compile_cancelled()
    if worker is not None:
        cm = worker.lease() if hasattr(worker, 'lease') else contextlib.nullcontext(worker)
        with cm as cli:
            if hasattr(cli, 'run_mir_reloc'):
                wres = cli.run_mir_reloc(
                    fn, n_slots, arch, cpu_caps=cpu_caps, stackmaps_out=stackmaps_out, vectorize=vectorize,
                )
            else:
                records = _render_reloc_records(fn, n_slots)
                wres = cli.run(
                    records,
                    fn.name,
                    n_slots,
                    arch,
                    cpu_caps=cpu_caps,
                    stackmaps_out=stackmaps_out,
                    vectorize=vectorize,
                )
        if wres is not None:
            return wres
        check_compile_cancelled()
        rc = getattr(worker, '_run_clean', None)
        if rc is not None:
            rc(lambda: _warm_inproc_backend(arch))

    check_compile_cancelled()
    from ...workers.warming import ensure_asm_cache_warmer  # noqa: PLC0415

    ensure_asm_cache_warmer()
    records = _render_reloc_records(fn, n_slots)
    target = _make_qbe_target(arch, cpu_caps=cpu_caps)
    opts = CompileOptions.for_jit(trusted_ir=True, vectorize=vectorize)
    emit_state = EmitState()
    memos = ins_memos.memos if isinstance(ins_memos, InsMemoCache) else ins_memos
    if memos is not None:
        set_ins_memos(emit_state, memos)
    out = AsmOut(_get_asm_arches()[arch])
    _qbe_driver.Driver(
        target,
        None,
        asm=out,
        options=opts,
        emit_state=emit_state,
        check_abort=check_compile_cancelled,
    ).build(records, '<paal-cache>')
    mod = out.finish(target, emit_state, options=opts)
    if stackmaps_out is not None:
        stackmaps_out.update(out.stackmaps.get(fn.name, {}))

    sections = {s.kind: s for s in mod.sections}
    text_sec = sections.get(SectionKind.TEXT)
    if text_sec is None:
        raise UncacheableError('empty_text_section')
    fn_sym = mod.symbols.get(fn.name)
    if fn_sym is None or fn_sym.defn is None or getattr(fn_sym.defn, 'offset', -1) != 0:
        raise UncacheableError('nonzero_entry_offset', f'fn={fn.name}')

    if n_slots == 0:
        if text_sec.relocations:
            raise UncacheableError('unexpected_relocations', f'count={len(text_sec.relocations)}')
        return bytes(text_sec.data), len(text_sec.data), ()

    if arch == 'amd64':
        linked = link_module(Amd64Linker(), mod, base=0)
        pt_off = linked.symbols[_PT_SYM]
        if linked.symbols[fn.name] != 0:
            raise UncacheableError('amd64_nonzero_entry_offset')
        # Keep only `.text` + alignment pad up to `pt_off` (the zero-filled `.rodata` `$__pt` is materialized on load).
        return linked.data[:pt_off], pt_off, ()

    if arch == 'arm64':
        pt_off = align_up(len(text_sec.data), 8)
        relocs: list[Arm64RelocSpec] = []
        for r in text_sec.relocations:
            if r.target != _PT_SYM:
                raise UncacheableError('arm64_unexpected_reloc_target', repr(r.target))
            relocs.append(Arm64RelocSpec(r.offset, r.kind.value, r.addend))

        pad = bytes(pt_off - len(text_sec.data))
        return bytes(text_sec.data) + pad, pt_off, tuple(relocs)

    raise UncacheableError('unsupported_arch', arch)


def _build_deopt_table_spec(
        deopt_table: DeoptTableBuilder,
        addr_map: ta.Mapping[int, PatchSlot],
        stackmaps: ta.Mapping[int, tuple[StackMapLoc, ...]],
) -> DeoptTableSpec | None:
    """Serialize `deopt_table` into a relocatable `DeoptTableSpec` (fail-closed on any unaccounted large constant)."""

    if not deopt_table.has_sites:
        return None
    const_slots: list[PatchSlot] = []
    for ce in deopt_table.const_entries:
        if isinstance(ce.mir_const, RelocConst):
            const_slots.append(ce.mir_const.slot)
        elif ce.is_ptr:
            slot = addr_map.get(ce.value)
            if slot is None:
                raise UncacheableError('deopt_table_unknown_ptr', f'{ce.value:#x}')
            const_slots.append(slot)
        elif isinstance(ce.mir_const, ScalarConst):
            const_slots.append(RawU64Slot(ce.value))
        elif (slot := addr_map.get(ce.value)) is not None:
            const_slots.append(slot)
        elif abs(ce.value) > 0x10000:
            raise UncacheableError('deopt_table_leaked_ptr', f'{ce.value:#x}')
        else:
            const_slots.append(RawU64Slot(ce.value))

    return DeoptTableSpec(
        const_slots=tuple(const_slots),
        n_sites=deopt_table.n_sites,
        n_locs=deopt_table.n_locs,
        sites_bytes=deopt_table.pack_sites_bytes(),
        locs_bytes=deopt_table.pack_locs_bytes(stackmaps),
        code_bytes=deopt_table.pack_code_bytes(),
    )
