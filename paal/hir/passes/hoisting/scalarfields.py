"""Self-store elimination and write-through loop-carried scalar field register caching."""
import typing as ta

from ...ir.graphs import Block
from ...ir.graphs import Branch
from ...ir.graphs import ForIter
from ...ir.graphs import Graph
from ...ir.graphs import Jump
from ...ir.graphs import Send
from ...ir.graphs import dominators
from ...ir.ops import BackEdge
from ...ir.ops import BoxFloat
from ...ir.ops import BoxInt
from ...ir.ops import Close
from ...ir.ops import DeleteField
from ...ir.ops import GuardType
from ...ir.ops import LoadField
from ...ir.ops import Null
from ...ir.ops import ObjectLock
from ...ir.ops import Op
from ...ir.ops import Release
from ...ir.ops import StoreField
from ...ir.ops import UnboxFloat
from ...ir.ops import UnboxInt
from ...ir.reps import Rep
from ...ir.states import FrameState
from ...ir.values import Phi
from ...ir.values import Value
from ...matching import CompiledMatcher
from ..guards import is_non_clobbering
from ..guards import is_shared_heap_for_iter
from ..guards import is_shared_heap_op
from .arraylocks import emit_loop_array_unlocks
from .arraylocks import enclosing_object_locks
from .arraylocks import finalize_object_locked_stores
from .arraylocks import first_free_lock_slot
from .arraylocks import is_object_lock_safe_body
from .common import MAX_ARRAY_LOCK_SLOTS
from .common import dominates
from .common import entry_state
from .common import feeds_loop_exit
from .common import find_fused_unbox
from .common import is_non_clobbering_loop
from .common import natural_loops
from .common import replace_state_unboxed
from .common import strip_drop_from_state
from .common import strip_dup
from .common import with_drop
from .factrules import entry_facts


##
# Self-store elimination


def _sf_old_val_only_released(sf: StoreField, order: list[Block]) -> tuple[bool, list[Op], list[Op]]:
    """
    Check if `StoreField`'s returned old value `sf` is ONLY used in `Release` ops (either as `args[0]` or extra
    `args[1:]`), `Close(sf)`, or `FrameState.drops`. Returns `(ok, kill_releases_or_closes, strip_releases)`.
    """

    kills: list[Op] = []
    strips: list[Op] = []
    for b in order:
        if any(v is sf for phi in b.phis for v in phi.incoming):
            return False, [], []

        for op in b.ops:
            if op is sf:
                continue

            if any(a is sf for a in op.args):
                if isinstance(op, Close) and op.args[0] is sf:
                    kills.append(op)

                elif isinstance(op, Release) and not op.observed:
                    if op.state is not None and any(v is sf for v in op.state.values()):
                        return False, [], []

                    if op.args[0] is sf:
                        kills.append(op)
                    else:
                        strips.append(op)

                else:
                    return False, [], []

            if op.state is not None:
                if any(e.value is sf for e in op.state.stack):
                    return False, [], []
                if any(v is sf for _, v in op.state.pending) or any(v is sf for _, v in op.state.live):
                    return False, [], []
                if op.state.callee is not None and any(v is sf for v in op.state.callee.values()):
                    return False, [], []

        if b.term is not None and any(v is sf for v in b.term.operands()):
            return False, [], []

    return True, kills, strips


def _val_has_other_uses(
        target: Value,
        order: list[Block],
        *,
        ignore_ops: tuple[Op, ...],
        ignore_phi: Phi | None = None,
) -> bool:
    for ob in order:
        for phi in ob.phis:
            if phi is ignore_phi:
                continue
            if any(v is target for v in phi.incoming):
                return True

        for mop in ob.ops:
            if mop in ignore_ops:
                continue
            if any(v is target for v in mop.operands()):
                return True

        if ob.term is not None and any(v is target for v in ob.term.operands()):
            return True

    return False


def _op_safe_for_field_proof(op: Op, *, allow_delete: bool) -> bool:
    if not is_non_clobbering(op):
        return False
    if not allow_delete and isinstance(op, DeleteField):
        return False
    return True


def _paths_clean_between(
        b_src: Block,
        idx_src: int,
        b_dst: Block,
        idx_dst: int,
        *,
        allow_delete: bool,
) -> bool:
    """
    True iff every CFG path from just after `(b_src, idx_src)` to just before `(b_dst, idx_dst)` (where `b_src`
    dominates `b_dst`) contains only non-clobbering ops (and no `DeleteField` when `not allow_delete`).
    """

    if b_src is b_dst:
        if idx_src >= idx_dst:
            return False
        return all(_op_safe_for_field_proof(m, allow_delete=allow_delete) for m in b_dst.ops[idx_src + 1:idx_dst])

    if not all(_op_safe_for_field_proof(m, allow_delete=allow_delete) for m in b_dst.ops[:idx_dst]):
        return False
    if not all(_op_safe_for_field_proof(m, allow_delete=allow_delete) for m in b_src.ops[idx_src + 1:]):
        return False

    seen: set[Block] = set()
    stk: list[Block] = list(b_dst.preds)
    while stk:
        p = stk.pop()
        if p in seen:
            continue
        seen.add(p)
        if p is b_src:
            continue
        if not all(_op_safe_for_field_proof(m, allow_delete=allow_delete) for m in p.ops):
            return False
        stk.extend(p.preds)
    return True


def _self_store_proven_safe(
        idom: dict[Block, Block | None],
        lf: LoadField,
        sf: StoreField,
        b_lf: Block,
        idx_lf: int,
        b_ver: Block,
        idx_ver: int,
) -> bool:
    """
    A self-store `lf = LoadField(obj, off)` -> `sf = StoreField(obj, off, lf)` is only a semantic no-op when:
    1. `lf` accesses the exact same instance storage kind (`(lf.valid_offset == 0) == sf.slot`) and never falls
       back to a class default (`not lf.has_default`), landing pad, cold attr, or keys-version constant.
    2. `(obj, off)` is already proven present (non-NULL on this instance) by a dominating non-default `LoadField`
       or `StoreField` with no intervening clobber or `DeleteField` on any CFG path to `lf` (so deleting `lf`
       cannot swallow `AttributeError` on missing attrs/slots or skip materializing an inherited class attr).
    3. `sf`'s type-version guard is already guaranteed by a dominating `GuardType` or `StoreField` with matching
       `version` (or `sf.version == 0`) with no intervening clobber on any CFG path to `(b_ver, idx_ver)`.
    """

    if (
            lf.landing is not None or
            lf.cold_attr or
            lf.keys_version or
            lf.has_default or
            lf.offset != sf.offset or
            (lf.valid_offset == 0) != sf.slot
    ):
        return False

    base_obj = strip_dup(sf.args[0])
    if strip_dup(lf.args[0]) is not base_obj:
        return False

    has_present = False
    cur: Block | None = b_lf
    while cur is not None and not has_present:
        limit = idx_lf if cur is b_lf else len(cur.ops)
        for j in range(limit - 1, -1, -1):
            p = cur.ops[j]
            if (
                    isinstance(p, LoadField) and
                    p.landing is None and
                    not p.cold_attr and
                    not p.keys_version and
                    not p.has_default and
                    p.offset == sf.offset and
                    (p.valid_offset == 0) == sf.slot and
                    strip_dup(p.args[0]) is base_obj
            ) or (
                    isinstance(p, StoreField) and
                    p.offset == sf.offset and
                    p.slot == sf.slot and
                    strip_dup(p.args[0]) is base_obj
            ):
                if _paths_clean_between(cur, j, b_lf, idx_lf, allow_delete=False):
                    has_present = True
                    break
        cur = idom.get(cur)

    if not has_present:
        return False

    if sf.version == 0:
        return True

    cur = b_ver
    while cur is not None:
        limit = idx_ver if cur is b_ver else len(cur.ops)
        for j in range(limit - 1, -1, -1):
            g = cur.ops[j]
            if (
                    isinstance(g, (GuardType, StoreField)) and
                    g.version == sf.version and
                    strip_dup(g.args[0]) is base_obj
            ):
                if _paths_clean_between(cur, j, b_ver, idx_ver, allow_delete=True):
                    return True
        cur = idom.get(cur)

    return False


def _eliminate_direct_self_stores(order: list[Block], idom: dict[Block, Block | None]) -> bool:
    changed = False
    for b in order:
        i = 0
        while i < len(b.ops):
            op = b.ops[i]
            if not (
                    isinstance(op, StoreField) and
                    op.keeps and
                    not op.fresh and
                    op.owned and
                    isinstance(op.args[1], LoadField)
            ):
                i += 1
                continue

            lf = op.args[1]
            try:
                i_lf = b.ops.index(lf)
            except ValueError:
                i_lf = -1

            if not (0 <= i_lf < i):
                i += 1
                continue

            if not _self_store_proven_safe(idom, lf, op, b, i_lf, b, i):
                i += 1
                continue

            # Ensure no intervening clobber or aliasing StoreField/DeleteField and `lf` only used by `op`.
            mid_ok = all(
                is_non_clobbering(m) and
                not (isinstance(m, StoreField) and m.offset == op.offset) and
                not isinstance(m, DeleteField)
                for m in b.ops[i_lf + 1:i]
            )
            if not mid_ok or _val_has_other_uses(lf, order, ignore_ops=(lf, op)):
                i += 1
                continue

            ok_old, kills, strips = _sf_old_val_only_released(op, order)
            if not ok_old:
                i += 1
                continue

            kill_set = set(kills)
            for sop in strips:
                sop.args = [a for a in sop.args if a is not op]

            for ob in order:
                new_ops: list[Op] = []
                for mop in ob.ops:
                    if mop is lf or mop is op or mop in kill_set:
                        continue
                    if mop.state is not None:
                        mop.state = strip_drop_from_state(mop.state, op)
                    new_ops.append(mop)

                ob.ops = new_ops

            i = i_lf
            changed = True

    return changed


def _eliminate_diamond_self_stores(graph: Graph, order: list[Block], idom: dict[Block, Block | None]) -> bool:
    changed = False
    for b_join in order:
        if len(b_join.preds) != 2 or not b_join.ops:
            continue

        sf = b_join.ops[0]
        if not (isinstance(sf, StoreField) and sf.keeps and not sf.fresh and sf.owned and sf.state is not None):
            continue

        p_val = sf.args[1]
        if not isinstance(p_val, Phi) or p_val not in b_join.phis or len(p_val.incoming) != 2:
            continue

        # Ensure `p_val` is ONLY used by `sf` (and `sf.state`).
        if _val_has_other_uses(p_val, order, ignore_ops=(sf,)):
            continue

        # Identify which predecessor supplies the self-load `LoadField(obj, sf.offset)`.
        self_idx = -1
        for k in (0, 1):
            inc = p_val.incoming[k]
            pred = b_join.preds[k]
            if (
                    isinstance(inc, LoadField) and
                    isinstance(pred.term, Jump) and
                    pred.term.target is b_join and
                    pred.ops and
                    pred.ops[-1] is inc and
                    _self_store_proven_safe(idom, inc, sf, pred, len(pred.ops) - 1, pred, len(pred.ops) - 1) and
                    not _val_has_other_uses(inc, order, ignore_ops=(inc,), ignore_phi=p_val)
            ):
                self_idx = k
                break

        if self_idx < 0:
            continue
        other_idx = 1 - self_idx
        b_self = b_join.preds[self_idx]
        b_other = b_join.preds[other_idx]
        v_other = p_val.incoming[other_idx]
        if b_self is b_other or not (isinstance(b_other.term, Jump) and b_other.term.target is b_join):
            continue

        # Ensure `sf.args[0]` (`obj`) and all values in `sf.state` (except `p_val`) are available at `b_other`
        # (specifically not defined by another phi in `b_join`!).
        join_phis = set(b_join.phis)
        if sf.args[0] in join_phis:
            continue
        if any(v in join_phis and v is not p_val for v in sf.state.values()):
            continue

        # Rewrite:
        # - `b_self`: delete trailing `LoadField`, emit `v_null = Null`.
        # - `b_other`: emit `sf_other = StoreField(obj, v_other)` with `sf.state.replaced({p_val: v_other})`.
        # - `b_join`: replace `p_val` with `sf_phi = phi(v_null, sf_other)`, delete `sf`, replace `sf -> sf_phi`.
        b_self.ops.pop()
        v_null = ta.cast(Op, graph.add(Null()))
        b_self.ops.append(v_null)
        sf_other = ta.cast(Op, graph.add(StoreField(
            instr=sf.instr,
            offset=sf.offset,
            version=sf.version,
            attr=sf.attr,
            slot=sf.slot,
            fresh=sf.fresh,
            keeps=sf.keeps,
            owned=sf.owned,
            consumed=sf.consumed,
            rep=sf.rep,
            state=sf.state.replaced({p_val: v_other}),
            args=[sf.args[0], v_other],
        )))
        b_other.ops.append(sf_other)
        inc_pair: list[Value] = [v_null, sf_other] if self_idx == 0 else [sf_other, v_null]
        sf_phi = ta.cast(Phi, graph.add(Phi(incoming=inc_pair, rep=Rep.REF)))
        b_join.phis = [sf_phi if phi is p_val else phi for phi in b_join.phis]
        del b_join.ops[0]
        graph.replace({sf: sf_phi})
        changed = True

    return changed


def eliminate_self_stores(graph: Graph) -> bool:
    """
    Eliminate no-op self-stores of the form:
    1. Direct: `v = LoadField(obj, off)` -> `s = StoreField(obj, off, v)` (same `obj`, same `off`, no intervening
       aliasing write/clobber).
    2. 2-arm diamond: `b_self: v_s = LoadField(obj, off); jmp b_join` + `b_other: v_o = ...; jmp b_join` ->
       `b_join: p = phi(v_s, v_o); s = StoreField(obj, off, p)`. Pushes `StoreField` up into `b_other` ONLY,
       putting `Null` on `b_self`'s arm for `s` (`phi(Null, s_other)`), completely avoiding `LoadField` +
       `StoreField` + refcount churn on the no-op arm (e.g. `self.x = self.x if self.x > other.x else other.x`).
    """

    if graph.observed:
        return False
    order = graph.reachable()
    idom = dominators(order)
    changed = _eliminate_direct_self_stores(order, idom)
    if _eliminate_diamond_self_stores(graph, order, idom):
        changed = True
    return changed


##
# Write-through loop-carried scalar field register caching


def _split_critical_preds(graph: Graph, blk: Block, split_orig: dict[Block, Block]) -> None:
    for pi, p in enumerate(list(blk.preds)):
        if len(p.successors()) <= 1:
            continue
        t = p.term
        edge = graph.new_block('edge')
        edge.loop = blk.loop
        edge.preds = [p]
        edge.term = Jump(target=blk)
        if isinstance(t, Branch):
            if t.then is blk:
                t.then = edge
            elif t.orelse is blk:
                t.orelse = edge
            else:
                continue

        elif isinstance(t, ForIter):
            if t.body is blk:
                t.body = edge
            elif t.exhausted is blk:
                t.exhausted = edge
            else:
                continue

        elif isinstance(t, Send):
            if t.finished is blk:
                t.finished = edge
            elif t.yielded is blk:
                t.yielded = edge
            else:
                continue

        else:
            continue

        blk.preds[pi] = edge
        split_orig[edge] = split_orig.get(p, p)


def _thread_cached_scalar_field(
        graph: Graph,
        header: Block,
        body_rpo: list[Block],
        pre: Block,
        entry: FrameState,
        back_edges: list[BackEdge],
        where: dict[Value, Block],
        split_orig: dict[Block, Block],
        load_list: list[tuple[Block, LoadField, Op, Op, list[Op]]],
        st_sources: dict[StoreField, tuple[str, Value]],
        unbox_cls: type[UnboxInt | UnboxFloat],
        want_rep: Rep,
) -> None:
    rep_lf = load_list[0][1]
    obj_val = rep_lf.args[0]

    # Emit preheader load + unbox + close!
    lf0 = ta.cast(Op, graph.add(LoadField(
        offset=rep_lf.offset,
        valid_offset=rep_lf.valid_offset,
        managed_dict=rep_lf.managed_dict,
        attr=rep_lf.attr,
        has_default=rep_lf.has_default,
        default=rep_lf.default,
        state=entry,
        args=[obj_val],
    )))
    u0 = ta.cast(Op, graph.add(unbox_cls(args=[lf0], state=with_drop(entry, lf0))))
    cl0 = ta.cast(Op, graph.add(Close(args=[lf0])))
    pre.ops.extend((lf0, u0, cl0))
    where[lf0] = pre
    where[u0] = pre
    where[cl0] = pre

    # Thread SSA value through `body_rpo`!
    out_val: dict[Block, Value] = {}
    _split_critical_preds(graph, header, split_orig)
    hdr_phi = ta.cast(Phi, graph.add(Phi(incoming=[], rep=want_rep)))
    header.phis.append(hdr_phi)
    where[hdr_phi] = header

    load_map: dict[Op, tuple[Op, Op, list[Op]]] = {lf: (u, cl, sops) for _, lf, u, cl, sops in load_list}
    del_ops: set[Op] = set()
    repl: dict[Value, Value] = {}

    for b in body_rpo:
        if b is header:
            cur_v: Value = hdr_phi
        else:
            inc_vs = [out_val[split_orig.get(p, p)] for p in b.preds]
            if all(v is inc_vs[0] for v in inc_vs):
                cur_v = inc_vs[0]
            else:
                _split_critical_preds(graph, b, split_orig)
                inc_vs = [out_val[split_orig.get(p, p)] for p in b.preds]
                m_phi = ta.cast(Phi, graph.add(Phi(incoming=inc_vs, rep=want_rep)))
                b.phis.append(m_phi)
                where[m_phi] = b
                cur_v = m_phi

        new_ops: list[Op] = []
        for op in b.ops:
            if op in del_ops:
                continue

            if op in load_map:
                u_old, cl_old, sops = load_map[op]
                repl[u_old] = cur_v
                for sop in sops:
                    if sop.state is not None:
                        sop.state = replace_state_unboxed(sop.state, {op: cur_v})

                del_ops.add(u_old)
                del_ops.add(cl_old)
                continue

            if isinstance(op, StoreField) and op in st_sources:
                kind_s, src_v = st_sources[op]
                if kind_s == 'direct':
                    cur_v = src_v
                else:
                    u_new = ta.cast(Op, graph.add(unbox_cls(args=[src_v], state=op.state)))
                    new_ops.append(u_new)
                    where[u_new] = b
                    cur_v = u_new

            new_ops.append(op)

        b.ops = new_ops
        out_val[b] = cur_v

    hdr_phi.incoming = [u0 if p is pre else out_val[split_orig.get(p, p)] for p in header.preds]
    for be in back_edges:
        be.deopt_on_pending = True
    graph.replace(repl)


def cache_loop_scalar_fields(
        graph: Graph,
        *,
        strict_heap: bool = True,
        fact_matcher: CompiledMatcher | None = None,
) -> bool:
    """
    Write-through loop-carried unboxed field register caching (B2):
    For a single-header, single-preheader, non-clobbering DAG-bodied loop (no nested inner loops), when a
    loop-invariant guarded object `obj` has a scalar field `(obj, off)` that is both read via fused
    `(LoadField -> UnboxInt/UnboxFloat -> Close)` and written via `StoreField(obj, off, val)` inside the loop:
    - Load & unbox `(obj, off)` once in `pre`.
    - Thread the unboxed machine `int`/`float` value in a loop-carried SSA `Phi` (updating on each write-through
      `StoreField(obj, off, val)`).
    - Delete every fused `(LoadField(obj, off) -> Unbox* -> Close)` in the loop body!
    Because every `StoreField` still writes through to the heap object, cold deopts/exceptions always see the
    exact up-to-date field without any frame-state flush overhead.
    """

    if graph.observed:
        return False
    order = graph.reachable()
    idom = dominators(order)
    index = {b: i for i, b in enumerate(order)}
    loops = natural_loops(order, idom)

    where: dict[Value, Block] = {}
    for b in order:
        for phi in b.phis:
            where[phi] = b
        for op in b.ops:
            where[op] = b

    changed = False
    for header, body in sorted(loops.items(), key=lambda kv: -len(kv[1])):
        outside = [p for p in header.preds if p in index and p not in body]
        if len(outside) != 1:
            continue
        pre = outside[0]
        if not isinstance(pre.term, Jump) or not all(dominates(idom, header, b) for b in body):
            continue
        nc_ok, back_edges = is_non_clobbering_loop(body)
        if not nc_ok:
            continue
        # Require `body` to be a DAG except for back-edges to `header` (no inner loops).
        body_rpo = sorted(body, key=lambda b: index[b])
        if body_rpo[0] is not header:
            continue
        seen_rpo: set[Block] = {header}
        dag_ok = True
        for b in body_rpo[1:]:
            if not b.preds or any(p not in seen_rpo for p in b.preds):
                dag_ok = False
                break
            seen_rpo.add(b)

        if not dag_ok or any(isinstance(op, DeleteField) for b in body for op in b.ops):
            continue

        entry = entry_state(graph, header)
        if entry is None or entry.instr.offset in graph.despecialized:
            continue
        way = header.preds.index(pre)
        entry = entry.replaced({phi: phi.incoming[way] for phi in header.phis})
        if any(where.get(v) in body or v not in where for v in entry.values()):
            continue

        guarded_types = entry_facts(graph, idom, pre, matcher=fact_matcher).guarded_types

        loads_by_key: dict[tuple[Value, int], list[tuple[Block, LoadField, Op, Op, list[Op]]]] = {}
        stores_by_off: dict[int, list[tuple[Block, StoreField]]] = {}
        for b in body_rpo:
            for j, op in enumerate(b.ops):
                if isinstance(op, StoreField):
                    stores_by_off.setdefault(op.offset, []).append((b, op))
                elif (
                        isinstance(op, LoadField) and
                        op.landing is None and
                        not op.cold_attr and
                        not op.keys_version
                ):
                    obj = op.args[0]
                    if obj in where and where[obj] not in body and obj in guarded_types:
                        fused = find_fused_unbox(b, j, op, order)
                        if fused is not None and isinstance(fused[0], (UnboxInt, UnboxFloat)):
                            loads_by_key.setdefault((strip_dup(obj), op.offset), []).append(
                                (b, op, fused[0], fused[1], fused[2]),
                            )

        def _find_dom_unbox_for_val(sb: Block, sf: StoreField, val: Value, ucls: type[Op]) -> Value | None:
            # Reuse an existing dominating unbox ONLY when it unboxes this exact `val` SSA op (immune to
            # intervening stores to other fields/same field), precedes `sf` in `sb`, and is still live!
            cur_d: Block | None = sb
            while cur_d is not None and cur_d in body:
                for uop in cur_d.ops:
                    if cur_d is sb and uop is sf:
                        break
                    if (
                            type(uop) is ucls and
                            not getattr(uop, 'maybe_null', False) and
                            uop.args[0] is val
                    ):
                        return uop
                cur_d = idom.get(cur_d)
            return None

        split_orig: dict[Block, Block] = {}
        has_mut_for_iter = (
            strict_heap and
            any(isinstance(b.term, ForIter) and is_shared_heap_for_iter(b.term) for b in body_rpo)
        )
        exits_ok = all(
            b.successors().count(s) == 1 and isinstance(b.term, (Jump, Branch, ForIter, Send))
            for b in body
            for s in b.successors()
            if s not in body
        )
        obj_lock_ok = strict_heap and exits_ok and is_object_lock_safe_body(body)
        enclosing_locks = enclosing_object_locks(pre, body, loops, index) if obj_lock_ok else {}
        exit_feeding: set[Value] = set()
        if obj_lock_ok:
            normal_only = isinstance(header.term, ForIter)
            for b in body_rpo:
                for op in b.ops:
                    if isinstance(op, LoadField):
                        base_f = strip_dup(op.args[0])
                        if base_f not in exit_feeding and feeds_loop_exit(op, body, normal_only=normal_only):
                            exit_feeding.add(base_f)
        next_lock_slot = first_free_lock_slot(body, pre, loops, index) if obj_lock_ok else 0
        new_obj_locks: dict[Value, ObjectLock] = {}
        forbid_lock_owners: set[Value] = set()
        used_existing_lock = False

        for (base_obj, off), load_list in loads_by_key.items():
            st_list = stores_by_off.get(off)
            if not st_list:
                continue
            own_stores = [(sb, sf) for sb, sf in st_list if strip_dup(sf.args[0]) is base_obj]
            other_stores = [(sb, sf) for sb, sf in st_list if strip_dup(sf.args[0]) is not base_obj]
            if not own_stores:
                continue

            no_lock_ok = (
                not other_stores and
                not has_mut_for_iter and
                base_obj not in enclosing_locks and
                not (
                    strict_heap and
                    any(
                        not isinstance(op, BackEdge) and
                        is_shared_heap_op(op) and not (
                            isinstance(op, (LoadField, StoreField)) and
                            op.offset == off and
                            strip_dup(op.args[0]) is base_obj
                        )
                        for b in body_rpo for op in b.ops
                    )
                )
            )

            need_lock = False
            need_no_dict = False
            if not no_lock_ok:
                if not obj_lock_ok or base_obj in exit_feeding or base_obj in forbid_lock_owners:
                    continue
                if any(
                    osf.locked or
                    strip_dup(osf.args[0]) in enclosing_locks or
                    strip_dup(osf.args[0]) in new_obj_locks
                    for _, osf in other_stores
                ):
                    continue
                need_no_dict = (
                    any(bool(lf.valid_offset) for _, lf, _, _, _ in load_list) or
                    any(
                        isinstance(op, StoreField) and
                        not op.fresh and
                        not op.slot and
                        strip_dup(op.args[0]) is base_obj
                        for b in body_rpo for op in b.ops
                    )
                )
                encl_cnd = enclosing_locks.get(base_obj)
                has_encl = encl_cnd is not None and (encl_cnd or not need_no_dict)
                if not has_encl and base_obj not in new_obj_locks and next_lock_slot >= MAX_ARRAY_LOCK_SLOTS:
                    continue
                need_lock = True

            unbox_cls = ta.cast(type[UnboxInt | UnboxFloat], type(load_list[0][2]))
            if any(type(u) is not unbox_cls for _, _, u, _, _ in load_list):
                continue
            want_rep = Rep.FLOAT if unbox_cls is UnboxFloat else Rep.INT
            box_cls = BoxFloat if unbox_cls is UnboxFloat else BoxInt

            st_sources: dict[StoreField, tuple[str, Value]] = {}
            st_ok = True
            for sb, sf in own_stores:
                val = sf.args[1]
                if isinstance(val, box_cls):
                    st_sources[sf] = ('direct', val.args[0])
                    continue

                if isinstance(val, LoadField) and val.landing is None and not val.cold_attr and not val.keys_version:
                    reused = _find_dom_unbox_for_val(sb, sf, val, unbox_cls)
                    if reused is not None:
                        st_sources[sf] = ('direct', reused)
                        continue

                if sf.state is not None:
                    st_sources[sf] = ('unbox_before_sf', val)
                else:
                    st_ok = False
                    break

            if not st_ok:
                continue

            obj_val = load_list[0][1].args[0]
            if obj_val not in where or where[obj_val] in body:
                continue

            if need_lock:
                encl_cnd = enclosing_locks.get(base_obj)
                has_encl = encl_cnd is not None and (encl_cnd or not need_no_dict)
                if has_encl:
                    used_existing_lock = True
                elif (existing_lk := new_obj_locks.get(base_obj)) is not None:
                    if need_no_dict and not existing_lk.check_no_dict:
                        existing_lk.check_no_dict = True
                else:
                    lock_op = ta.cast(
                        ObjectLock,
                        graph.add(ObjectLock(
                            slot=next_lock_slot,
                            check_no_dict=need_no_dict,
                            args=[obj_val],
                            state=entry,
                        )),
                    )
                    next_lock_slot += 1
                    pre.ops.append(lock_op)
                    where[lock_op] = pre
                    new_obj_locks[base_obj] = lock_op

                for _, osf in other_stores:
                    forbid_lock_owners.add(strip_dup(osf.args[0]))

            _thread_cached_scalar_field(
                graph,
                header,
                body_rpo,
                pre,
                entry,
                back_edges,
                where,
                split_orig,
                load_list,
                st_sources,
                unbox_cls,
                want_rep,
            )
            changed = True

        if new_obj_locks:
            finalize_object_locked_stores(body, set(new_obj_locks) | set(enclosing_locks))
            emit_loop_array_unlocks(
                graph,
                body,
                index,
                [(lop.args[0], lop.slot) for lop in new_obj_locks.values()],
            )
            for be in back_edges:
                be.deopt_on_pending = True
        elif used_existing_lock:
            finalize_object_locked_stores(body, set(enclosing_locks))

    return changed
