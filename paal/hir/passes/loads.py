"""
Redundant load elimination and store-to-load forwarding across non-clobbering regions.

Two sound analyses (skipped for `graph.observed` so observed frames stay verbatim):
1. Immutable `Length` CSE (dominator-tree preorder): `len(x)` on exact `tuple`, `str`, `bytes`, `frozenset`, or
   `range` never changes, even across Python calls, and returns an unboxed `Rep.INT` (no refcount).
2. Forward RPO intersection across strictly non-clobbering paths (`is_non_clobbering`):
   - `LoadField` / `StoreField -> LoadField` (invalidating only matching field offsets on `StoreField`),
   - `ReadGlobal`, `LoadTupleItem`, `TupleItem`, `TypeOf`, and mutable `Length` (`list`, `dict`, `set`, `bytearray`).
   Any forwarded owned `Rep.REF` is emitted as `Dup(src)` ONLY while `src` is proven still alive in this thread (never
   closed, released, stolen, or overwritten in its local slot), guaranteeing memory safety under free-threading while
   eliminating `valid_offset` checks, `sr_try_new_compare` CAS/helper calls, leave sites, and cold deopt blocks.
"""
import struct
import typing as ta

from ...utils import dataclasses as dc
from ..ir.graphs import Block
from ..ir.graphs import Graph
from ..ir.graphs import dominators
from ..ir.ops import MEMBER_BYTE_SIZES
from ..ir.ops import AllocInstance
from ..ir.ops import BuildDict
from ..ir.ops import BuildList
from ..ir.ops import BuildTuple
from ..ir.ops import BytesItem
from ..ir.ops import Close
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import Contains
from ..ir.ops import Dup
from ..ir.ops import FloatAbs
from ..ir.ops import FloatBinary
from ..ir.ops import FloatCompare
from ..ir.ops import FloatNeg
from ..ir.ops import FloatSqrt
from ..ir.ops import FloatToInt
from ..ir.ops import FloatTrig
from ..ir.ops import Generic
from ..ir.ops import GuardIs
from ..ir.ops import GuardNoFrameObject
from ..ir.ops import GuardType
from ..ir.ops import GuardUnshadowed
from ..ir.ops import IntAbs
from ..ir.ops import IntBinary
from ..ir.ops import IntCompare
from ..ir.ops import IntMask
from ..ir.ops import IntToFloat
from ..ir.ops import IsNone
from ..ir.ops import IsSame
from ..ir.ops import Length
from ..ir.ops import ListAppend
from ..ir.ops import LoadField
from ..ir.ops import LoadLocal
from ..ir.ops import LoadMember
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import Release
from ..ir.ops import SetFuncAttr
from ..ir.ops import StoreDictItem
from ..ir.ops import StoreField
from ..ir.ops import StoreListInt
from ..ir.ops import StoreLocal
from ..ir.ops import StoreMember
from ..ir.ops import StrOrdItem
from ..ir.ops import SwapLocal
from ..ir.ops import TupleFloatItem
from ..ir.ops import TupleIntItem
from ..ir.ops import TypeOf
from ..ir.ops import VirtualTupleIter
from ..ir.ops import VirtualZipIter
from ..ir.ops import is_raw_int_list_val
from ..ir.ops import viter_owned_ref_args
from ..ir.optraits import FRESH_OWNED_OPS
from ..ir.optraits import VIRTUAL_COMPOSITE_OPS
from ..ir.optraits import is_virtual_ref_iter
from ..ir.reps import Rep
from ..ir.values import Value
from ..lifting.tracking import type_in
from ..matching import CompiledMatcher
from .base import Pass
from .guards import NON_CLOBBERING_TERMS
from .guards import is_non_clobbering
from .guards import is_shared_heap_op
from .loadrules import IMMUTABLE_LEN_KINDS
from .loadrules import MutForwardCtx
from .loadrules import MutLoadState
from .loadrules import default_mut_effect_matcher
from .loadrules import default_mut_read_matcher
from .loadrules import dict_key_sig
from .loadrules import is_always_alive
from .loadrules import strip_dup


##


_ST_D = struct.Struct('<d')

_COMM_INT = frozenset({
    'add',
    'mul',
    'and',
    'or',
    'xor',
    'min',
    'max',
})

_COMM_FLOAT = frozenset({
    'add',
    'mul',
})

_LOCAL_MUT_GENERICS = frozenset({
    'DELETE_FAST',
    'STORE_FAST',
    'STORE_FAST_MAYBE_NULL',
    'STORE_FAST_STORE_FAST',
    'LOAD_FAST_AND_CLEAR',
})

# Safe non-escaping read/guard/local/release ops for an `AllocInstance` alias.
_SAFE_ALLOC_READ_OPS = frozenset({
    LoadField,
    LoadMember,
    GuardType,
    GuardUnshadowed,
    GuardIs,
    IsNone,
    IsSame,
    TypeOf,
    Close,
    Release,
    Dup,
})


@dc.dataclass(slots=True)
class _WriteOnceFacts:
    allocs: list[tuple[Block, int, AllocInstance]] = dc.field() | dc.field_options(repr_fn='short')
    loaded_locals: set[int] = dc.field() | dc.field_options(repr_fn='short')
    swap_locals: dict[int, list[SwapLocal]] = dc.field() | dc.field_options(repr_fn='short')
    arg_uses: dict[Value, list[tuple[Block, int, Op]]] = dc.field() | dc.field_options(repr_fn='short')
    phi_used: set[Value] = dc.field() | dc.field_options(repr_fn='short')
    term_used: set[Value] = dc.field() | dc.field_options(repr_fn='short')
    killed_vals: set[Value] = dc.field() | dc.field_options(repr_fn='short')
    written_locals: set[int] = dc.field() | dc.field_options(repr_fn='short')
    local_write_cnt: dict[int, int] = dc.field() | dc.field_options(repr_fn='short')
    val_store_locals: dict[Value, set[int]] = dc.field() | dc.field_options(repr_fn='short')
    has_local_mut_gen: bool


def _collect_write_once_facts(order: list[Block]) -> _WriteOnceFacts:
    allocs: list[tuple[Block, int, AllocInstance]] = []
    loaded_locals: set[int] = set()
    swap_locals: dict[int, list[SwapLocal]] = {}
    arg_uses: dict[Value, list[tuple[Block, int, Op]]] = {}
    phi_used: set[Value] = set()
    term_used: set[Value] = set()
    killed_vals: set[Value] = set()
    written_locals: set[int] = set()
    local_write_cnt: dict[int, int] = {}
    val_store_locals: dict[Value, set[int]] = {}
    has_local_mut_gen = False

    for b in order:
        for phi in b.phis:
            for iv in phi.incoming:
                phi_used.add(iv)

        for j, op in enumerate(b.ops):
            if isinstance(op, AllocInstance):
                allocs.append((b, j, op))

            elif isinstance(op, LoadLocal):
                loaded_locals.add(op.index)

            elif isinstance(op, SwapLocal):
                swap_locals.setdefault(op.index, []).append(op)
                written_locals.add(op.index)
                local_write_cnt[op.index] = local_write_cnt.get(op.index, 0) + 1
                val_store_locals.setdefault(op.args[0], set()).add(op.index)

            elif isinstance(op, StoreLocal):
                written_locals.add(op.index)
                local_write_cnt[op.index] = local_write_cnt.get(op.index, 0) + 1
                val_store_locals.setdefault(op.args[0], set()).add(op.index)

            elif isinstance(op, MaterializeLocal):
                written_locals.add(op.index)
                local_write_cnt[op.index] = local_write_cnt.get(op.index, 0) + 1

            elif isinstance(op, Generic) and op.instr.opinfo.name in _LOCAL_MUT_GENERICS:
                has_local_mut_gen = True

            # Track every SSA ref whose owned lifetime ends anywhere in the graph so we never emit
            # `Dup(iv)` after `iv` was closed, released, or stolen.
            if isinstance(op, Close) and op.args:
                killed_vals.add(op.args[0])

            elif isinstance(op, Release):
                killed_vals.update(op.args)

            elif isinstance(op, (StoreField, ListAppend, SetFuncAttr)) and op.owned and len(op.args) >= 2:
                killed_vals.add(op.args[1])

            elif isinstance(op, (StoreListInt, StoreDictItem)) and op.owned and len(op.args) >= 3:
                killed_vals.add(op.args[2])

            elif isinstance(op, (BuildTuple, BuildList, BuildDict)):
                for a, is_own in zip(op.args, op.owned):
                    if is_own:
                        killed_vals.add(a)

            elif is_virtual_ref_iter(op) and op.args:
                if not is_raw_int_list_val(op.args[0]):
                    killed_vals.add(op.args[0])

            elif isinstance(op, (VirtualTupleIter, VirtualZipIter)):
                killed_vals.update(viter_owned_ref_args(op))

            for a in op.args:
                arg_uses.setdefault(a, []).append((b, j, op))

        if b.term is not None:
            term_used.update(b.term.operands())

    return _WriteOnceFacts(
        allocs=allocs,
        loaded_locals=loaded_locals,
        swap_locals=swap_locals,
        arg_uses=arg_uses,
        phi_used=phi_used,
        term_used=term_used,
        killed_vals=killed_vals,
        written_locals=written_locals,
        local_write_cnt=local_write_cnt,
        val_store_locals=val_store_locals,
        has_local_mut_gen=has_local_mut_gen,
    )


def _norm_cse_val(v: Value, repl: dict[Value, Value]) -> ta.Any:
    while v in repl:
        v = repl[v]
    if isinstance(v, ConstInt):
        return (ConstInt, v.value)
    if isinstance(v, ConstFloat):
        return (ConstFloat, _ST_D.pack(v.obj))
    if isinstance(v, ConstBool):
        return (ConstBool, v.value)
    return v


def _norm_cse_pair(a: Value, b: Value, repl: dict[Value, Value]) -> tuple[ta.Any, ta.Any]:
    ka, kb = _norm_cse_val(a, repl), _norm_cse_val(b, repl)
    oa = (0, ka[0].__name__, ka[1]) if isinstance(ka, tuple) else (1, '', id(ka))
    ob = (0, kb[0].__name__, kb[1]) if isinstance(kb, tuple) else (1, '', id(kb))
    return (ka, kb) if oa <= ob else (kb, ka)


def _cse_length(op: Length, repl: dict[Value, Value]) -> tuple[ta.Any, ...] | None:
    return (Length, strip_dup(op.args[0])) if type_in(op.kind, IMMUTABLE_LEN_KINDS) else None


def _cse_contains(op: Contains, repl: dict[Value, Value]) -> tuple[ta.Any, ...] | None:
    if op.kind is not frozendict:
        return None
    ksig = dict_key_sig(op.args[0], op.key_type, strict=True)
    if ksig is None:
        return None
    return (Contains, frozendict, strip_dup(op.args[1]), ksig, op.negate)


def _cse_str_bytes_item(
        op: StrOrdItem | BytesItem | TupleIntItem | TupleFloatItem,
        repl: dict[Value, Value],
) -> tuple[ta.Any, ...] | None:
    if isinstance(op, BytesItem) and op.landing is not None:
        return None
    return (type(op), strip_dup(op.args[0]), _norm_cse_val(op.args[1], repl))


def _cse_int_binary(op: IntBinary, repl: dict[Value, Value]) -> tuple[ta.Any, ...]:
    if op.op in _COMM_INT:
        return (IntBinary, op.op, op.checked, op.wrapping, op.u32_wrap, *_norm_cse_pair(op.args[0], op.args[1], repl))
    return (
        IntBinary,
        op.op,
        op.checked,
        op.wrapping,
        op.u32_wrap,
        _norm_cse_val(op.args[0], repl),
        _norm_cse_val(op.args[1], repl),
    )


def _cse_float_binary(op: FloatBinary, repl: dict[Value, Value]) -> tuple[ta.Any, ...]:
    if op.op in _COMM_FLOAT:
        return (FloatBinary, op.op, *_norm_cse_pair(op.args[0], op.args[1], repl))
    return (FloatBinary, op.op, _norm_cse_val(op.args[0], repl), _norm_cse_val(op.args[1], repl))


def _cse_compare(op: IntCompare | FloatCompare, repl: dict[Value, Value]) -> tuple[ta.Any, ...]:
    return (type(op), op.cond, _norm_cse_val(op.args[0], repl), _norm_cse_val(op.args[1], repl))


def _cse_int_to_float(op: IntToFloat, repl: dict[Value, Value]) -> tuple[ta.Any, ...]:
    return (IntToFloat, op.exact, _norm_cse_val(op.args[0], repl))


def _cse_unary_scalar(op: Op, repl: dict[Value, Value]) -> tuple[ta.Any, ...]:
    return (type(op), _norm_cse_val(op.args[0], repl))


def _cse_int_mask(op: IntMask, repl: dict[Value, Value]) -> tuple[ta.Any, ...]:
    return (IntMask, op.mask, strip_dup(op.args[0]))


def _cse_float_trig(op: FloatTrig, repl: dict[Value, Value]) -> tuple[ta.Any, ...]:
    return (FloatTrig, op.op, _norm_cse_val(op.args[0], repl))


_CSE_KEY_FNS: ta.Mapping[type[Op], ta.Callable[[ta.Any, dict[Value, Value]], tuple[ta.Any, ...] | None]] = frozendict({
    Length: _cse_length,
    Contains: _cse_contains,
    StrOrdItem: _cse_str_bytes_item,
    TupleIntItem: _cse_str_bytes_item,
    TupleFloatItem: _cse_str_bytes_item,
    BytesItem: _cse_str_bytes_item,
    IntBinary: _cse_int_binary,
    FloatBinary: _cse_float_binary,
    IntCompare: _cse_compare,
    FloatCompare: _cse_compare,
    IntToFloat: _cse_int_to_float,
    FloatToInt: _cse_unary_scalar,
    FloatNeg: _cse_unary_scalar,
    FloatAbs: _cse_unary_scalar,
    IntAbs: _cse_unary_scalar,
    IntMask: _cse_int_mask,
    FloatSqrt: _cse_unary_scalar,
    FloatTrig: _cse_float_trig,
})


class ForwardLoads(Pass):
    def __init__(
            self,
            *,
            strict_heap: bool = True,
            mut_read_matcher: CompiledMatcher[MutForwardCtx, bool] | None = None,
            mut_effect_matcher: CompiledMatcher[MutForwardCtx, None] | None = None,
    ) -> None:
        super().__init__()
        self._strict_heap = strict_heap
        self._mut_read_matcher = mut_read_matcher
        self._mut_effect_matcher = mut_effect_matcher

    @property
    def name(self) -> str:
        return 'forward-loads'

    def run(self, graph: Graph) -> bool:
        if graph.observed:
            return False
        order = graph.reachable()
        changed = self._forward_nonescaping_write_once(graph, order)
        if self._cse_immutable_lengths(graph, order):
            changed = True
        if self._forward_mutable(graph, order):
            changed = True
        return changed

    @staticmethod
    def _forward_nonescaping_write_once(graph: Graph, order: list[Block]) -> bool:
        """
        Dominator-aware write-once field & member forwarding for fresh `AllocInstance` objects before they escape:
        when an `AllocInstance` has a single `StoreField(inst, +off, val)` or `StoreMember(inst, +off, val)` with no
        other writes/deletes to that field/member on `inst`, and along every path from allocation to a dominated
        `LoadField`/`LoadMember` `inst` has neither escaped to external code nor been exposed through `f_locals`
        without an intervening `GuardNoFrameObject`, forward `LoadField -> Dup(val)` (sound since `inst` itself holds
        a live strong reference to `val` at the load) and `LoadMember -> val`.
        """

        facts = _collect_write_once_facts(order)
        if not facts.allocs:
            return False

        idom = dominators(order)
        index = {b: i for i, b in enumerate(order)}

        def _dom(a: Block, b: Block) -> bool:
            cur: Block | None = b
            while cur is not None:
                if cur is a:
                    return True
                cur = idom.get(cur)
            return False

        field_fwd: dict[LoadField, Value] = {}
        member_fwd: dict[LoadMember, Value] = {}

        for b_alloc, j_alloc, inst in facts.allocs:
            _analyze_alloc_write_once(
                order,
                facts,
                index,
                _dom,
                b_alloc,
                j_alloc,
                inst,
                field_fwd,
                member_fwd,
            )

        if not field_fwd and not member_fwd:
            return False

        return _apply_write_once_forwards(graph, order, field_fwd, member_fwd)

    @staticmethod
    def _cse_immutable_lengths(graph: Graph, order: list[Block]) -> bool:
        idom = dominators(order)
        children: dict[Block, list[Block]] = {b: [] for b in order}
        for b in order[1:]:
            parent = idom.get(b)
            if parent is not None:
                children[parent].append(b)

        seen: dict[tuple[ta.Any, ...], Value] = {}
        repl: dict[Value, Value] = {}
        changed = False
        cse_fns = _CSE_KEY_FNS

        stack: list[tuple[Block, list[tuple[ta.Any, ...]] | None]] = [(order[0], None)]
        while stack:
            b, undo = stack.pop()
            if undo is not None:
                for ck in undo:
                    seen.pop(ck, None)
                continue

            added: list[tuple[ta.Any, ...]] = []
            kept: list[Op] = []
            for op in b.ops:
                fn = cse_fns.get(type(op))
                ckey = fn(op, repl) if fn is not None else None
                if ckey is not None:
                    prev = seen.get(ckey)
                    if prev is not None:
                        repl[op] = prev
                        changed = True
                        continue

                    seen[ckey] = op
                    added.append(ckey)

                kept.append(op)

            b.ops = kept
            if added:
                stack.append((b, added))
            for child in reversed(children[b]):
                stack.append((child, None))

        if repl:
            graph.replace(repl)
        return changed

    def _forward_mutable(self, graph: Graph, order: list[Block]) -> bool:
        in_graph = set(order)
        # Map each non-LoadLocal REF value stored into a single local slot to that slot index (or -2 if multiple).
        val_local: dict[Value, int] = {}
        for ob in order:
            for oop in ob.ops:
                if isinstance(oop, (StoreLocal, SwapLocal)):
                    sv = oop.args[0]
                    prev_li = val_local.get(sv)
                    if prev_li is None:
                        val_local[sv] = oop.index
                    elif prev_li != oop.index:
                        val_local[sv] = -2

        read_dispatch = (
            self._mut_read_matcher if self._mut_read_matcher is not None else default_mut_read_matcher()
        ).table
        eff_dispatch = (
            self._mut_effect_matcher if self._mut_effect_matcher is not None else default_mut_effect_matcher()
        ).table

        out_state: dict[Block, MutLoadState] = {}
        repl: dict[Value, Value] = {}
        changed = False

        for b in order:
            preds = [p for p in b.preds if p in in_graph]
            if not preds or any(p not in out_state for p in preds):
                st = MutLoadState()
            else:
                st = MutLoadState.from_preds([out_state[p] for p in preds])

            kept: list[Op] = []
            skip_ops: set[Op] = set()
            ctx = MutForwardCtx(
                graph=graph,
                order=order,
                block=b,
                idx=0,
                state=st,
                val_local=val_local,
                repl=repl,
                kept=kept,
                skip_ops=skip_ops,
            )
            for j, op in enumerate(b.ops):
                if op in skip_ops:
                    continue
                ctx.idx = j
                op_tp = type(op)

                # 1. Try forwarding reads
                rfn = read_dispatch.get(op_tp)
                if rfn is not None and rfn(ctx, op):
                    continue

                # 2. Update liveness and mutable maps for all other ops
                kept.append(op)
                if not is_non_clobbering(op) and not (isinstance(op, Release) and op.quiet and not op.observed):
                    st.clear()
                    continue

                if self._strict_heap and is_shared_heap_op(op):
                    st.clear_mutable()

                efn = eff_dispatch.get(op_tp)
                if efn is not None:
                    efn(ctx, op)
                elif op_tp in FRESH_OWNED_OPS and op.rep is Rep.REF:
                    st.alive[op] = -1

            if ctx.changed:
                changed = True
            b.ops = kept
            out_state[b] = st if isinstance(b.term, NON_CLOBBERING_TERMS) else MutLoadState()

        if repl:
            graph.replace(repl)
        return changed


def _analyze_alloc_write_once(
        order: list[Block],
        facts: _WriteOnceFacts,
        index: dict[Block, int],
        dom: ta.Callable[[Block, Block], bool],
        b_alloc: Block,
        j_alloc: int,
        inst: AllocInstance,
        field_fwd: dict[LoadField, Value],
        member_fwd: dict[LoadMember, Value],
) -> None:
    # Collect transitive `Dup(inst)` aliases.
    aliases: set[Value] = {inst}
    work: list[Value] = [inst]
    while work:
        cur_v = work.pop()
        for _, _, uop in facts.arg_uses.get(cur_v, ()):
            if isinstance(uop, Dup) and uop not in aliases:
                aliases.add(uop)
                work.append(uop)

    if any(a in facts.phi_used for a in aliases):
        return

    field_writes: dict[tuple[int, bool], list[tuple[Block, int, StoreField]]] = {}
    member_writes: dict[tuple[int, str], list[tuple[Block, int, StoreMember]]] = {}
    field_reads: list[tuple[Block, int, LoadField]] = []
    member_reads: list[tuple[Block, int, LoadMember]] = []
    escape_ops: set[Op] = set()
    local_store_ops: set[Op] = set()
    stored_locals: set[int] = set()
    cant_local = False

    for a in aliases:
        for ub, uj, uop in facts.arg_uses.get(a, ()):
            if isinstance(uop, StoreField) and uop.args[0] in aliases and uop.args[1] not in aliases:
                field_writes.setdefault((uop.offset, uop.slot), []).append((ub, uj, uop))
            elif isinstance(uop, StoreMember) and uop.args[0] in aliases and uop.args[1] not in aliases:
                member_writes.setdefault((uop.offset, uop.kind), []).append((ub, uj, uop))
            elif isinstance(uop, LoadField) and uop.args[0] in aliases:
                if (
                        uop.valid_offset == 0 and
                        uop.landing is None and
                        not uop.cold_attr and
                        not uop.keys_version and
                        not uop.has_default
                ):
                    field_reads.append((ub, uj, uop))
            elif isinstance(uop, LoadMember) and uop.args[0] in aliases:
                member_reads.append((ub, uj, uop))
            elif isinstance(uop, (StoreLocal, SwapLocal)) and uop.args[0] in aliases:
                local_store_ops.add(uop)
                stored_locals.add(uop.index)
                if uop.index in facts.loaded_locals:
                    cant_local = True
            elif type(uop) in _SAFE_ALLOC_READ_OPS:
                pass
            else:
                escape_ops.add(uop)

    if not field_reads and not member_reads:
        return

    # If any SwapLocal on a local holding `inst` exposes the old value to non-Close/Release ops, mark escaped.
    if stored_locals and not cant_local:
        for li in stored_locals:
            for sw in facts.swap_locals.get(li, ()):
                if sw in facts.phi_used or sw in facts.term_used:
                    cant_local = True
                    break
                if any(not isinstance(suop, (Close, Release)) for _, _, suop in facts.arg_uses.get(sw, ())):
                    cant_local = True
                    break
            if cant_local:
                break
    if cant_local:
        escape_ops.update(local_store_ops)
        local_store_ops.clear()

    single_fields = _find_single_field_writes(field_writes, facts)
    single_members = _find_single_member_writes(member_writes)
    if not single_fields and not single_members:
        return

    dom_freads = [
        (rb, rj, lf, single_fields[(lf.offset, True)][2])
        for rb, rj, lf in field_reads
        if (lf.offset, True) in single_fields and
        (
            (single_fields[(lf.offset, True)][0] is rb and single_fields[(lf.offset, True)][1] < rj) or
            (single_fields[(lf.offset, True)][0] is not rb and dom(single_fields[(lf.offset, True)][0], rb))
        )
    ]
    dom_mreads = [
        (rb, rj, lm, single_members[(lm.offset, lm.kind)][2])
        for rb, rj, lm in member_reads
        if (lm.offset, lm.kind) in single_members and
        (
            (single_members[(lm.offset, lm.kind)][0] is rb and single_members[(lm.offset, lm.kind)][1] < rj) or
            (single_members[(lm.offset, lm.kind)][0] is not rb and dom(single_members[(lm.offset, lm.kind)][0], rb))
        )
    ]
    if not dom_freads and not dom_mreads:
        return

    in_bits = _run_alloc_escape_df(order, dom, b_alloc, j_alloc, inst, escape_ops, local_store_ops)

    f_by_blk: dict[Block, dict[int, tuple[LoadField, Value]]] = {}
    for rb, rj, lf, iv in dom_freads:
        f_by_blk.setdefault(rb, {})[rj] = (lf, iv)
    m_by_blk: dict[Block, dict[int, tuple[LoadMember, Value]]] = {}
    for rb, rj, lm, mv in dom_mreads:
        m_by_blk.setdefault(rb, {})[rj] = (lm, mv)

    for rb in sorted(set(f_by_blk) | set(m_by_blk), key=lambda blk: index[blk]):
        cur = 0 if rb is b_alloc else in_bits[rb]
        start_j = j_alloc + 1 if rb is b_alloc else 0
        fb = f_by_blk.get(rb)
        mb = m_by_blk.get(rb)
        for j in range(start_j, len(rb.ops)):
            if (cur & 5) == 0:
                if fb is not None and j in fb:
                    lf_r, iv_r = fb[j]
                    field_fwd.setdefault(lf_r, iv_r)
                if mb is not None and j in mb:
                    lm_r, mv_r = mb[j]
                    member_fwd.setdefault(lm_r, mv_r)
            cur = _step_escape_bits(cur, rb.ops[j], inst, escape_ops, local_store_ops)


def _find_single_field_writes(
        field_writes: dict[tuple[int, bool], list[tuple[Block, int, StoreField]]],
        facts: _WriteOnceFacts,
) -> dict[tuple[int, bool], tuple[Block, int, Value]]:
    out: dict[tuple[int, bool], tuple[Block, int, Value]] = {}
    for fkey, wlist in field_writes.items():
        if len(wlist) != 1:
            continue
        wb, wj, sf = wlist[0]
        iv = strip_dup(sf.args[1])
        if isinstance(iv, Null) or type(iv) in VIRTUAL_COMPOSITE_OPS or iv.rep is not Rep.REF:
            continue
        if not is_always_alive(iv):
            if iv in facts.killed_vals:
                continue
            if isinstance(iv, LoadLocal):
                if facts.has_local_mut_gen or iv.index in facts.written_locals:
                    continue
            else:
                slocs = facts.val_store_locals.get(iv)
                if not slocs or facts.has_local_mut_gen or any(facts.local_write_cnt.get(li, 0) > 1 for li in slocs):
                    continue
        out[fkey] = (wb, wj, iv)
    return out


def _find_single_member_writes(
        member_writes: dict[tuple[int, str], list[tuple[Block, int, StoreMember]]],
) -> dict[tuple[int, str], tuple[Block, int, Value]]:
    out: dict[tuple[int, str], tuple[Block, int, Value]] = {}
    for mkey, mwlist in member_writes.items():
        if len(mwlist) != 1 or mkey[1] == 'f32':
            continue
        wb, wj, sm = mwlist[0]
        lo_b = mkey[0]
        hi_b = lo_b + MEMBER_BYTE_SIZES[mkey[1]]
        if any(
                ok != mkey and ok[0] < hi_b and lo_b < ok[0] + MEMBER_BYTE_SIZES[ok[1]]
                for ok in member_writes
        ):
            continue
        out[mkey] = (wb, wj, sm.args[1])
    return out


def _step_escape_bits(
        bits: int,
        op: Op,
        inst: AllocInstance,
        escape_ops: set[Op],
        local_store_ops: set[Op],
) -> int:
    if op is inst:
        return 0
    if op in escape_ops:
        bits |= 1
    if op in local_store_ops:
        bits |= 2
    if isinstance(op, GuardNoFrameObject):
        bits &= ~4
    elif (
            (bits & 2) and
            not is_non_clobbering(op) and
            not (isinstance(op, Release) and op.quiet and not op.observed)
    ):
        bits |= 4
    return bits


def _run_alloc_escape_df(
        order: list[Block],
        dom: ta.Callable[[Block, Block], bool],
        b_alloc: Block,
        j_alloc: int,
        inst: AllocInstance,
        escape_ops: set[Op],
        local_store_ops: set[Op],
) -> dict[Block, int]:
    # Forward 3-bit dataflow over blocks dominated by `b_alloc`:
    #   bit 0: `escaped` (an escaping op executed since `b_alloc[j_alloc]`)
    #   bit 1: `in_local` (`inst` has been stored into a frame local)
    #   bit 2: `frame_dirty` (clobber ran while `in_local` without an intervening `GuardNoFrameObject`)
    dom_blocks = [b for b in order if dom(b_alloc, b)]
    dom_set = set(dom_blocks)
    out_bits: dict[Block, int] = {b: 0 for b in dom_blocks}
    in_bits: dict[Block, int] = {b: 0 for b in dom_blocks}
    landing_bits: dict[Block, int] = {}

    fp_changed = True
    while fp_changed:
        fp_changed = False
        for b in dom_blocks:
            if b is b_alloc:
                ib = 0
            else:
                ib = landing_bits.get(b, 0)
                for p in b.preds:
                    if p in dom_set:
                        ib |= out_bits[p]
            in_bits[b] = ib
            cur = ib
            start_j = j_alloc + 1 if b is b_alloc else 0
            for j in range(start_j, len(b.ops)):
                op_j = b.ops[j]
                cur = _step_escape_bits(cur, op_j, inst, escape_ops, local_store_ops)
                land = getattr(op_j, 'landing', None)
                if land is not None and land.entry in dom_set:
                    le = land.entry
                    prev_lb = landing_bits.get(le, 0)
                    if (prev_lb | cur) != prev_lb:
                        landing_bits[le] = prev_lb | cur
                        fp_changed = True
            if not isinstance(b.term, NON_CLOBBERING_TERMS) and (cur & 2):
                cur |= 4
            if cur != out_bits[b]:
                out_bits[b] = cur
                fp_changed = True

    return in_bits


def _apply_write_once_forwards(
        graph: Graph,
        order: list[Block],
        field_fwd: dict[LoadField, Value],
        member_fwd: dict[LoadMember, Value],
) -> bool:
    repl: dict[Value, Value] = {}
    for b in order:
        if not any(op in field_fwd or op in member_fwd for op in b.ops):
            continue
        kept: list[Op] = []
        for op in b.ops:
            if isinstance(op, LoadField) and (src := field_fwd.get(op)) is not None:
                while src in repl:
                    src = repl[src]
                dup = ta.cast(Op, graph.add(Dup(args=[src], type=op.type or src.type)))
                kept.append(dup)
                repl[op] = dup
            elif isinstance(op, LoadMember) and (msrc := member_fwd.get(op)) is not None:
                while msrc in repl:
                    msrc = repl[msrc]
                repl[op] = msrc
            else:
                kept.append(op)
        b.ops = kept

    if repl:
        graph.replace(repl)
        return True
    return False
