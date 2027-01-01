"""Quiet-release analysis marking backed or scalar-overwriting `Release` ops as `quiet=True`."""
import typing as ta

from ...ir.graphs import Block
from ...ir.graphs import ForIter
from ...ir.graphs import Graph
from ...ir.graphs import Leave
from ...ir.graphs import Raise
from ...ir.graphs import dominators
from ...ir.ops import BackEdge
from ...ir.ops import BoxBool
from ...ir.ops import CallC
from ...ir.ops import Const
from ...ir.ops import CopyFreeVars
from ...ir.ops import DeleteField
from ...ir.ops import DictGet
from ...ir.ops import DictItem
from ...ir.ops import DictPop
from ...ir.ops import Dup
from ...ir.ops import Generic
from ...ir.ops import GetIter
from ...ir.ops import Item
from ...ir.ops import ListReversePrefix
from ...ir.ops import LoadField
from ...ir.ops import LoadLocal
from ...ir.ops import LoadStack
from ...ir.ops import LoadTupleItem
from ...ir.ops import MaterializeLocal
from ...ir.ops import Null
from ...ir.ops import ReadGlobal
from ...ir.ops import Release
from ...ir.ops import Resumed
from ...ir.ops import StoreDictItem
from ...ir.ops import StoreField
from ...ir.ops import StoreListInt
from ...ir.ops import StoreListSlice
from ...ir.ops import StoreLocal
from ...ir.ops import SwapLocal
from ...ir.ops import TupleItem
from ...ir.ops import VirtualRangeIter
from ...ir.ops import VirtualSeqIter
from ...ir.optraits import VIRTUAL_REF_ITER_OPS
from ...ir.reps import Rep
from ...ir.values import Phi
from ...ir.values import Value
from ...matching import CompiledMatcher
from ..guards import NON_CLOBBERING_TERMS
from ..guards import is_non_clobbering
from .common import strip_dup_cached
from .quietrules import QuietCtx
from .quietrules import default_quiet_effect_matcher


##


_LIST_MUT_OPS = frozenset({
    Generic,
    StoreListInt,
    StoreListSlice,
    ListReversePrefix,
    CallC,
})

_DICT_MUT_OPS = frozenset({
    Generic,
    StoreDictItem,
    DictPop,
    CallC,
})


def _is_clean_for_iter(term: ta.Any) -> bool:
    return (
        isinstance(term, ForIter) and
        term.state.callee is None and
        (
            (term.viter is not None and type(term.viter) in VIRTUAL_REF_ITER_OPS) or
            (
                len(term.state.stack) >= 2 and
                (
                    isinstance(term.state.stack[-2].value, VirtualRangeIter) or
                    type(term.state.stack[-2].value) in VIRTUAL_REF_ITER_OPS or
                    (
                        isinstance(it_l := term.state.stack[-2].value, GetIter) and
                        type(it_l.kind) is type and it_l.kind in (range, list, tuple, str, bytes)
                    )
                )
            )
        )
    )


def _find_for_iter_seq_loads(order: list[Block]) -> dict[Value, tuple[str, Block]]:
    out: dict[Value, tuple[str, Block]] = {}
    for b in order:
        if (
                len(b.preds) == 1 and
                b.ops and
                isinstance(b.ops[0], LoadStack) and
                isinstance(b.preds[0].term, ForIter) and
                b.preds[0].term.body is b and
                b.preds[0].term.state.callee is None and
                len(b.preds[0].term.state.stack) >= 2
        ):
            it_v = b.preds[0].term.state.stack[-2].value
            if isinstance(it_v, VirtualSeqIter) and (it_v.kind is list or it_v.kind is tuple):
                out[b.ops[0]] = ('list' if it_v.kind is list else 'tuple', b.preds[0])
    return out


def _scan_mutation_flags(order: list[Block]) -> tuple[bool, bool, bool, bool, set[int]]:
    has_generic = False
    has_list_mut = False
    has_dict_mut = False
    has_delete_field = False
    mutated_field_offsets: set[int] = set()

    for b in order:
        if isinstance(b.term, (Leave, Raise)):
            continue
        if not isinstance(b.term, NON_CLOBBERING_TERMS) and not _is_clean_for_iter(b.term):
            has_generic = has_list_mut = has_dict_mut = has_delete_field = True

        for op in b.ops:
            if isinstance(op, Generic) or (not is_non_clobbering(op) and not isinstance(op, (Release, BackEdge))):
                has_generic = has_list_mut = has_dict_mut = has_delete_field = True
            if type(op) in _LIST_MUT_OPS:
                has_list_mut = True
            if type(op) in _DICT_MUT_OPS:
                has_dict_mut = True
            if isinstance(op, DeleteField):
                has_delete_field = True
            if isinstance(op, StoreField) and not op.fresh:
                mutated_field_offsets.add(op.offset)

    return (
        has_generic,
        has_list_mut,
        has_dict_mut,
        has_delete_field,
        mutated_field_offsets,
    )


def _collect_local_writes(order: list[Block]) -> tuple[dict[int, list[tuple[Block, Value]]], set[int]]:
    writes_by_local: dict[int, list[tuple[Block, Value]]] = {}
    bad_locals: set[int] = set()
    for b in order:
        for op in b.ops:
            if isinstance(op, (StoreLocal, SwapLocal)):
                writes_by_local.setdefault(op.index, []).append((b, op.args[0]))
            elif isinstance(op, MaterializeLocal):
                bad_locals.add(op.index)
            elif isinstance(op, CopyFreeVars):
                for ci in range(op.base, op.base + op.count):
                    bad_locals.add(ci)
            elif isinstance(op, Generic):
                gname = op.instr.opinfo.name
                if gname in ('DELETE_FAST', 'LOAD_FAST_AND_CLEAR', 'STORE_FAST', 'MAKE_CELL'):
                    bad_locals.add(op.instr.oparg)
                elif gname in ('STORE_FAST_LOAD_FAST', 'STORE_FAST_STORE_FAST'):
                    bad_locals.add(op.instr.oparg >> 4)
                    if gname == 'STORE_FAST_STORE_FAST':
                        bad_locals.add(op.instr.oparg & 15)
    return writes_by_local, bad_locals


def _is_backed_write_val(
        v: Value,
        *,
        argcount: int,
        scalar_no_fin: set[Value],
        writes_by_local: dict[int, list[tuple[Block, Value]]],
        for_iter_seq_loads: dict[Value, tuple[str, Block]],
        list_mut: bool,
        dict_mut: bool,
        del_field: bool,
        mut_fields: set[int],
        generic: bool,
        dup_cache: dict[Value, Value],
) -> bool:
    stack_v: list[Value] = [v]
    seen_v: set[Value] = set()
    while stack_v:
        cur = stack_v.pop()
        if cur in seen_v:
            continue
        seen_v.add(cur)
        cur = strip_dup_cached(cur, dup_cache)

        if cur in scalar_no_fin or isinstance(cur, (Const, Null, BoxBool)):
            continue

        if isinstance(cur, LoadLocal) and cur.index < argcount and cur.index not in writes_by_local:
            continue

        if isinstance(cur, (TupleItem, LoadTupleItem)):
            if cur.args:
                stack_v.append(cur.args[0])
                continue
            return False

        if isinstance(cur, ReadGlobal):
            if not generic:
                continue
            return False

        if (fi_info := for_iter_seq_loads.get(cur)) is not None:
            if fi_info[0] == 'tuple' or not list_mut:
                continue
            return False

        if isinstance(cur, Item):
            if cur.kind is tuple:
                if cur.args:
                    stack_v.append(cur.args[0])
                    continue
                return False
            if not list_mut:
                continue
            return False

        if isinstance(cur, (DictItem, DictGet)):
            if not dict_mut:
                continue
            return False

        if (
                isinstance(cur, LoadField) and
                cur.landing is None and
                not cur.cold_attr and
                not cur.keys_version
        ):
            if not del_field and cur.offset not in mut_fields:
                continue
            return False

        if isinstance(cur, Phi):
            stack_v.extend(cur.incoming)
            continue

        return False
    return True


def _find_loop_backed_locals(
        graph: Graph,
        order: list[Block],
        in_graph: set[Block],
        *,
        scalar_no_fin: set[Value],
        writes_by_local: dict[int, list[tuple[Block, Value]]],
        bad_locals: set[int],
        backed_locals: set[int],
        for_iter_seq_loads: dict[Value, tuple[str, Block]],
        has_generic: bool,
        has_list_mut: bool,
        has_dict_mut: bool,
        has_delete_field: bool,
        mutated_field_offsets: set[int],
        dup_cache: dict[Value, Value],
) -> dict[Block, set[int]]:
    loop_backed_locals: dict[Block, set[int]] = {}
    if not any(
            idx >= graph.argcount and idx not in bad_locals and idx not in backed_locals
            for idx in writes_by_local
    ):
        return loop_backed_locals

    idom = dominators(order)

    def doms(a: Block, target: Block) -> bool:
        cur_d: Block | None = target
        while cur_d is not None:
            if cur_d is a:
                return True
            nxt_d = idom.get(cur_d)
            if nxt_d is cur_d:
                break
            cur_d = nxt_d
        return False

    loops: dict[Block, set[Block]] = {}
    for b in order:
        for s in b.successors():
            if s in in_graph and doms(s, b):
                body = loops.setdefault(s, {s})
                if b not in body:
                    work = [b]
                    body.add(b)
                    while work:
                        cur_b = work.pop()
                        for p in cur_b.preds:
                            if p in in_graph and p not in body:
                                body.add(p)
                                work.append(p)

    for hdr, loop_body in loops.items():
        l_generic = False
        l_list_mut = False
        l_dict_mut = False
        l_del_field = False
        l_mut_fields: set[int] = set()

        for eb in loop_body:
            if isinstance(eb.term, (Leave, Raise)):
                continue
            if eb.ops and isinstance(eb.ops[0], Resumed):
                continue
            if not isinstance(eb.term, NON_CLOBBERING_TERMS) and not _is_clean_for_iter(eb.term):
                l_generic = True
                break
            for eop in eb.ops:
                if (
                        isinstance(eop, Generic) or
                        (not is_non_clobbering(eop) and not isinstance(eop, (Release, BackEdge)))
                ):
                    l_generic = True
                    break
                if type(eop) in _LIST_MUT_OPS:
                    l_list_mut = True
                if type(eop) in _DICT_MUT_OPS:
                    l_dict_mut = True
                if isinstance(eop, DeleteField):
                    l_del_field = True
                if isinstance(eop, StoreField) and not eop.fresh:
                    l_mut_fields.add(eop.offset)
            if l_generic:
                break

        if l_generic:
            continue

        can_reach_hdr: set[Block] = set()
        rwork = [p for p in hdr.preds if p in in_graph and p not in loop_body]
        while rwork:
            rb = rwork.pop()
            if rb in can_reach_hdr:
                continue
            can_reach_hdr.add(rb)
            for rp in rb.preds:
                if rp in in_graph and rp not in can_reach_hdr:
                    rwork.append(rp)

        for idx, bvals in writes_by_local.items():
            if idx < graph.argcount or idx in bad_locals or idx in backed_locals:
                continue
            ok_loop = True
            used_in_loop = False
            for wb, v in bvals:
                if wb in loop_body:
                    used_in_loop = True
                    if not _is_backed_write_val(
                            v,
                            argcount=graph.argcount,
                            scalar_no_fin=scalar_no_fin,
                            writes_by_local=writes_by_local,
                            for_iter_seq_loads=for_iter_seq_loads,
                            list_mut=l_list_mut,
                            dict_mut=l_dict_mut,
                            del_field=l_del_field,
                            mut_fields=l_mut_fields,
                            generic=False,
                            dup_cache=dup_cache,
                    ):
                        ok_loop = False
                        break
                elif wb in can_reach_hdr:
                    if not _is_backed_write_val(
                            v,
                            argcount=graph.argcount,
                            scalar_no_fin=scalar_no_fin,
                            writes_by_local=writes_by_local,
                            for_iter_seq_loads=for_iter_seq_loads,
                            list_mut=has_list_mut,
                            dict_mut=has_dict_mut,
                            del_field=has_delete_field,
                            mut_fields=mutated_field_offsets,
                            generic=has_generic,
                            dup_cache=dup_cache,
                    ):
                        ok_loop = False
                        break

            if ok_loop and used_in_loop:
                for lb in loop_body:
                    loop_backed_locals.setdefault(lb, set()).add(idx)

    return loop_backed_locals


def mark_quiet_releases(
        graph: Graph,
        order: list[Block],
        scalar_no_fin: set[Value],
        *,
        effect_matcher: CompiledMatcher[QuietCtx, None] | None = None,
) -> bool:
    """
    Mark non-observed top-level `Release(v)` ops as `quiet=True` (non-clobbering on the hot path; hands over to
    the interpreter if a non-scalar actually deallocates on the cold path) whenever `v` is proven backed by a
    still-live container/field/global/source along every path from its read to its release (or is an overwritten
    `list[int]` slot from `StoreListInt`, whose old element is an `int` closed with zero deopts by
    `paal_close_sr_check_nofin`).
    """

    in_graph = set(order)
    out_backed: dict[Block, dict[Value, tuple[ta.Any, Value | None]]] = {}
    out_sfields: dict[Block, set[tuple[Value, int]]] = {}
    out_val_in_local: dict[Block, dict[Value, int]] = {}
    changed = False

    for_iter_seq_loads = _find_for_iter_seq_loads(order)
    has_generic, has_list_mut, has_dict_mut, has_delete_field, mutated_field_offsets = _scan_mutation_flags(order)
    writes_by_local, bad_locals = _collect_local_writes(order)

    entry_const_locals: dict[Value, int] = {}
    for idx, bvals in writes_by_local.items():
        if idx not in bad_locals and len(bvals) == 1 and bvals[0][0] is order[0]:
            entry_const_locals[bvals[0][1]] = idx

    dup_cache: dict[Value, Value] = {}
    backed_locals: set[int] = set()
    for idx, bvals in writes_by_local.items():
        if idx in bad_locals:
            continue
        if all(
                _is_backed_write_val(
                    v,
                    argcount=graph.argcount,
                    scalar_no_fin=scalar_no_fin,
                    writes_by_local=writes_by_local,
                    for_iter_seq_loads=for_iter_seq_loads,
                    list_mut=has_list_mut,
                    dict_mut=has_dict_mut,
                    del_field=has_delete_field,
                    mut_fields=mutated_field_offsets,
                    generic=has_generic,
                    dup_cache=dup_cache,
                )
                for _, v in bvals
        ):
            backed_locals.add(idx)

    loop_backed_locals = _find_loop_backed_locals(
        graph,
        order,
        in_graph,
        scalar_no_fin=scalar_no_fin,
        writes_by_local=writes_by_local,
        bad_locals=bad_locals,
        backed_locals=backed_locals,
        for_iter_seq_loads=for_iter_seq_loads,
        has_generic=has_generic,
        has_list_mut=has_list_mut,
        has_dict_mut=has_dict_mut,
        has_delete_field=has_delete_field,
        mutated_field_offsets=mutated_field_offsets,
        dup_cache=dup_cache,
    )

    dispatch = (
        effect_matcher if effect_matcher is not None else default_quiet_effect_matcher()
    ).table
    despec = graph.despecialized

    for b in order:
        preds = [p for p in b.preds if p in in_graph]
        if not preds or any(p not in out_backed for p in preds):
            backed: dict[Value, tuple[ta.Any, Value | None]] = {}
            sfields: set[tuple[Value, int]] = set()
            val_in_local: dict[Value, int] = {}
        elif len(preds) == 1:
            backed = dict(out_backed[preds[0]])
            sfields = set(out_sfields[preds[0]])
            val_in_local = dict(out_val_in_local[preds[0]])
        else:
            first = out_backed[preds[0]]
            rest = [out_backed[p] for p in preds[1:]]
            backed = {k: v for k, v in first.items() if all(m.get(k) == v for m in rest)}
            sfields = set.intersection(*(out_sfields[p] for p in preds))
            first_vl = out_val_in_local[preds[0]]
            rest_vl = [out_val_in_local[p] for p in preds[1:]]
            val_in_local = {k: v for k, v in first_vl.items() if all(m.get(k) == v for m in rest_vl)}

        ctx = QuietCtx(
            block=b,
            backed=backed,
            sfields=sfields,
            val_in_local=val_in_local,
            scalar_no_fin=scalar_no_fin,
            for_iter_seq_loads=for_iter_seq_loads,
            backed_locals=backed_locals,
            loop_backed_locals=loop_backed_locals,
            dup_cache=dup_cache,
        )

        if preds and all(p in out_backed for p in preds):
            for phi in b.phis:
                if phi.rep is not Rep.REF or len(phi.incoming) != len(b.preds):
                    continue
                inc_ok = True
                has_live = False
                for pred, v in zip(b.preds, phi.incoming):
                    if pred not in in_graph or v is phi:
                        continue
                    if isinstance(v, (Const, Null, BoxBool)) or ctx.is_scalar(v):
                        continue
                    if v in out_backed[pred]:
                        has_live = True
                    else:
                        inc_ok = False
                        break
                if inc_ok and has_live:
                    ctx.set_backed(phi, 'any_mut', None)

        for op in b.ops:
            if isinstance(op, Release):
                dup_arg_backed = (
                    op.state is not None and
                    op.state.callee is None and
                    isinstance(op.args[0], Dup) and
                    (
                        (
                            isinstance(dsrc := op.args[0].args[0], LoadLocal) and
                            dsrc.index < graph.argcount and
                            dsrc.index not in bad_locals and
                            dsrc.index not in writes_by_local
                        ) or
                        (
                            b is not order[0] and
                            op.args[0].args[0] in entry_const_locals
                        )
                    )
                )
                if (
                        not op.observed and
                        not op.quiet and
                        op.state is not None and
                        op.at.offset not in despec and
                        op.state.instr.offset not in despec and
                        op.state.instr.resume_offset not in despec and
                        (ctx.is_scalar(op.args[0]) or dup_arg_backed or op.args[0] in ctx.backed)
                ):
                    op.quiet = True
                    changed = True

                if op.quiet and not op.observed:
                    ctx.kill_owner(op.args[0])
                else:
                    ctx.clear_all()
                continue

            if not is_non_clobbering(op):
                ctx.clear_all()
                continue

            fn = dispatch.get(type(op))
            if fn is not None:
                fn(ctx, op)

        out_backed[b] = ctx.backed if isinstance(b.term, NON_CLOBBERING_TERMS) else {}
        out_sfields[b] = ctx.sfields if isinstance(b.term, NON_CLOBBERING_TERMS) else set()
        out_val_in_local[b] = ctx.val_in_local if isinstance(b.term, NON_CLOBBERING_TERMS) else {}

    return changed
