"""Immortality and `NO_FINALIZER` propagation and `Release -> Close` demotion."""
import typing as ta

from ....cpy.layout import object_layout
from ...ir.graphs import Block
from ...ir.graphs import Branch
from ...ir.graphs import Dispatch
from ...ir.graphs import ForIter
from ...ir.graphs import Graph
from ...ir.graphs import Raise
from ...ir.graphs import Return
from ...ir.graphs import dominators
from ...ir.graphs import is_portably_immortal
from ...ir.ops import AllocInstance
from ...ir.ops import BackEdge
from ...ir.ops import BoxBool
from ...ir.ops import BoxFloat
from ...ir.ops import BoxInt
from ...ir.ops import ByteArrayNew
from ...ir.ops import ByteArraySlice
from ...ir.ops import BytesConcat
from ...ir.ops import BytesNew
from ...ir.ops import BytesSlice
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstInt
from ...ir.ops import CopyFreeVars
from ...ir.ops import Dup
from ...ir.ops import Generic
from ...ir.ops import GetIter
from ...ir.ops import GuardIs
from ...ir.ops import GuardType
from ...ir.ops import IntArithObj
from ...ir.ops import IntBitCount
from ...ir.ops import IntBitLength
from ...ir.ops import IntBitop
from ...ir.ops import IntCompareObj
from ...ir.ops import IntMask
from ...ir.ops import IntToStr
from ...ir.ops import IntUnary
from ...ir.ops import IsNone
from ...ir.ops import IsSame
from ...ir.ops import Item
from ...ir.ops import LoadLocal
from ...ir.ops import LoadStack
from ...ir.ops import MaterializeLocal
from ...ir.ops import Null
from ...ir.ops import Op
from ...ir.ops import Release
from ...ir.ops import ResolveMethod
from ...ir.ops import SetDiscard
from ...ir.ops import StoreLocal
from ...ir.ops import StrConcat
from ...ir.ops import StrRepeat
from ...ir.ops import StrSlice
from ...ir.ops import StructPack
from ...ir.ops import SwapLocal
from ...ir.ops import TypeOf
from ...ir.ops import UnboxFloat
from ...ir.ops import UnboxInt
from ...ir.ops import UnboxNumber
from ...ir.ops import op_landing
from ...ir.reps import Rep
from ...ir.values import Phi
from ...ir.values import Value
from ...lifting.tracking import NO_FINALIZER
from ...lifting.tracking import type_in
from ..guards import is_non_clobbering
from .common import IMMORTAL_TYPES
from .common import SCALAR_NO_FIN
from .common import is_immortal
from .common import is_pod_struct
from .common import strip_dup_cached


##


_BASE_SCALAR_OPS = frozenset({
    BoxInt,
    BoxFloat,
    IntToStr,
    StrConcat,
    StrRepeat,
    StrSlice,
    BytesConcat,
    BytesNew,
    BytesSlice,
    StructPack,
    ByteArrayNew,
    ByteArraySlice,
    IntBitop,
    IntArithObj,
    IntUnary,
})

_LOCAL_MUTATING_GENERICS = frozenset({
    'STORE_FAST',
    'STORE_FAST_LOAD_FAST',
    'STORE_FAST_STORE_FAST',
    'DELETE_FAST',
    'LOAD_FAST_AND_CLEAR',
    'MAKE_CELL',
    'COPY_FREE_VARS',
})


def _add_with_stripped(
        v: Value,
        base: set[Value],
        dom: set[Value],
        added: list[Value],
        dup_cache: dict[Value, Value],
) -> None:
    for arg in (v, strip_dup_cached(v, dup_cache)):
        if arg not in base and arg not in dom:
            dom.add(arg)
            added.append(arg)


def _add_branch_facts(
        b: Block,
        *,
        immortal: set[Value],
        dom_immortal: set[Value] | None,
        added_imm: list[Value] | None,
        pure_dtor: set[Value],
        dom_pure: set[Value],
        added_pure: list[Value],
        dup_cache: dict[Value, Value],
        imm_check: ta.Callable[[ta.Any], bool],
) -> None:
    if len(b.preds) != 1 or not isinstance(b.preds[0].term, Branch):
        return
    br = b.preds[0].term
    if br.then is not b or br.orelse is b:
        return
    cond = br.cond
    if isinstance(cond, IsNone):
        if dom_immortal is not None and added_imm is not None:
            _add_with_stripped(cond.args[0], immortal, dom_immortal, added_imm, dup_cache)
        _add_with_stripped(cond.args[0], pure_dtor, dom_pure, added_pure, dup_cache)
        return

    if not isinstance(cond, IsSame):
        return
    c_pair: tuple[Value, Const] | None = None
    if isinstance(cond.args[1], Const):
        c_pair = (cond.args[0], cond.args[1])
    elif isinstance(cond.args[0], Const):
        c_pair = (cond.args[1], cond.args[0])
    if c_pair is None:
        return

    s_arg, s_const = c_pair
    if dom_immortal is not None and added_imm is not None and imm_check(s_const.obj):
        _add_with_stripped(s_arg, immortal, dom_immortal, added_imm, dup_cache)
    if type_in(type(s_const.obj), NO_FINALIZER) or imm_check(s_const.obj):
        _add_with_stripped(s_arg, pure_dtor, dom_pure, added_pure, dup_cache)

    s_base = strip_dup_cached(s_arg, dup_cache)
    if isinstance(s_base, TypeOf) and isinstance(s_const.obj, type):
        if dom_immortal is not None and added_imm is not None and type_in(s_const.obj, IMMORTAL_TYPES):
            _add_with_stripped(s_base.args[0], immortal, dom_immortal, added_imm, dup_cache)
        if type_in(s_const.obj, NO_FINALIZER):
            _add_with_stripped(s_base.args[0], pure_dtor, dom_pure, added_pure, dup_cache)


def _record_op_pure_facts(
        op: Op,
        *,
        pure_base: set[Value],
        dom_pure: set[Value],
        added_pure: list[Value],
        dup_cache: dict[Value, Value],
        imm_check: ta.Callable[[ta.Any], bool],
        immortal: set[Value] | None = None,
        dom_immortal: set[Value] | None = None,
        added_imm: list[Value] | None = None,
        scalar_no_fin: set[Value] | None = None,
        strip_guard_arg: bool = True,
) -> bool:
    """Record NO_FINALIZER/immortality facts proved by `op`. Returns True if `op` was a fact-bearing op."""

    if isinstance(op, GuardIs):
        arg = op.args[0]
        if immortal is not None and dom_immortal is not None and added_imm is not None and imm_check(op.obj):
            if arg not in immortal and arg not in dom_immortal:
                dom_immortal.add(arg)
                added_imm.append(arg)
        if type_in(type(op.obj), NO_FINALIZER):
            if strip_guard_arg:
                _add_with_stripped(arg, pure_base, dom_pure, added_pure, dup_cache)
            elif arg not in pure_base and arg not in dom_pure:
                dom_pure.add(arg)
                added_pure.append(arg)
        return True

    if isinstance(op, GuardType):
        arg = op.args[0]
        if scalar_no_fin is not None and (type_in(op.cls, SCALAR_NO_FIN) or is_pod_struct(op.cls)):
            scalar_no_fin.add(arg)
            scalar_no_fin.add(strip_dup_cached(arg, dup_cache))
        if (
            immortal is not None and
            dom_immortal is not None and
            added_imm is not None and
            type_in(op.cls, IMMORTAL_TYPES)
        ):
            if arg not in immortal and arg not in dom_immortal:
                dom_immortal.add(arg)
                added_imm.append(arg)
        if type_in(op.cls, NO_FINALIZER):
            if strip_guard_arg:
                _add_with_stripped(arg, pure_base, dom_pure, added_pure, dup_cache)
            elif arg not in pure_base and arg not in dom_pure:
                dom_pure.add(arg)
                added_pure.append(arg)
        return True

    if isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber)) and not getattr(op, 'maybe_null', False):
        if scalar_no_fin is not None:
            scalar_no_fin.add(op.args[0])
            scalar_no_fin.add(strip_dup_cached(op.args[0], dup_cache))
        _add_with_stripped(op.args[0], pure_base, dom_pure, added_pure, dup_cache)
        return True

    if isinstance(op, (IntBitop, IntArithObj)):
        for raw_a in op.args:
            _add_with_stripped(raw_a, pure_base, dom_pure, added_pure, dup_cache)
        return True

    if isinstance(op, IntCompareObj):
        for raw_a, hint_c in ((op.args[0], op.cls_l), (op.args[1], op.cls_r)):
            if hint_c is int or hint_c is bool:
                _add_with_stripped(raw_a, pure_base, dom_pure, added_pure, dup_cache)
        return True

    if isinstance(op, (IntUnary, IntMask)) or (isinstance(op, (IntBitLength, IntBitCount)) and not op.unboxed):
        _add_with_stripped(op.args[0], pure_base, dom_pure, added_pure, dup_cache)
        return True

    if isinstance(op, ResolveMethod):
        # ResolveMethod verifies PyUnicode_CheckExact(args[1]) before succeeding.
        _add_with_stripped(op.args[1], pure_base, dom_pure, added_pure, dup_cache)
        return True

    return False


def _compute_exit_pure(
        order: list[Block],
        children: dict[Block, list[Block]],
        dup_cache: dict[Value, Value],
        imm_check: ta.Callable[[ta.Any], bool],
) -> tuple[dict[Block, set[Value]], set[Op], dict[Op, frozenset[int]]]:
    # Compute per-block exit pure_dtor facts (dominator-inherited) so Phis whose incoming edges each prove
    # NO_FINALIZER (e.g. `Null` on one arm and `UnboxInt`-ed `int` on the other) become `pure_dtor`.
    # Also record `store_pure_after[wop] = dep_locals` for stores whose stored value is proven NO_FINALIZER later
    # in the same block before any intervening read/overwrite of that local or arbitrary raising/clobbering op.
    exit_pure: dict[Block, set[Value]] = {}
    store_pure_before: set[Op] = set()
    store_pure_after: dict[Op, frozenset[int]] = {}
    cur_pure: set[Value] = set()
    empty_set: set[Value] = set()
    exit_stack: list[tuple[Block, list[Value] | None]] = [(order[0], None)]
    while exit_stack:
        b, undo_pure = exit_stack.pop()
        if undo_pure is not None:
            for v in undo_pure:
                cur_pure.discard(v)
            continue

        added: list[Value] = []
        _add_branch_facts(
            b,
            immortal=empty_set,
            dom_immortal=None,
            added_imm=None,
            pure_dtor=empty_set,
            dom_pure=cur_pure,
            added_pure=added,
            dup_cache=dup_cache,
            imm_check=imm_check,
        )
        pending_stores: list[tuple[int, Op, Value, set[int]]] = []
        for op in b.ops:
            if pending_stores:
                next_pending: list[tuple[int, Op, Value, set[int]]] = []
                is_local_op = isinstance(op, (LoadLocal, StoreLocal, SwapLocal, MaterializeLocal))
                has_land = op_landing(op) is not None
                nc_ok = is_non_clobbering(op) and not isinstance(op, BackEdge)
                rel_dep: int | None = None
                rel_ok = False
                if not nc_ok and isinstance(op, Release) and not op.observed and len(op.args) == 1:
                    ra = strip_dup_cached(op.args[0], dup_cache)
                    if ra in cur_pure:
                        rel_ok = True
                    elif isinstance(ra, SwapLocal):
                        rel_ok = True
                        rel_dep = ra.index

                if not has_land and not isinstance(op, Generic) and (nc_ok or rel_ok):
                    for s_idx, wop, sv, deps in pending_stores:
                        if is_local_op and op.index == s_idx:  # type: ignore[attr-defined]
                            continue
                        if rel_dep is not None:
                            deps.add(rel_dep)
                        next_pending.append((s_idx, wop, sv, deps))
                pending_stores = next_pending

            if isinstance(op, (StoreLocal, SwapLocal)):
                if op.args[0] in cur_pure:
                    store_pure_before.add(op)
                else:
                    pending_stores.append((op.index, op, op.args[0], set()))

            n_before = len(added)
            _record_op_pure_facts(
                op,
                pure_base=empty_set,
                dom_pure=cur_pure,
                added_pure=added,
                dup_cache=dup_cache,
                imm_check=imm_check,
                strip_guard_arg=True,
            )
            if pending_stores and len(added) > n_before:
                still_pending: list[tuple[int, Op, Value, set[int]]] = []
                for s_idx, wop, sv, deps in pending_stores:
                    if sv in cur_pure or strip_dup_cached(sv, dup_cache) in cur_pure:
                        store_pure_after[wop] = frozenset(deps)
                    else:
                        still_pending.append((s_idx, wop, sv, deps))
                pending_stores = still_pending

        exit_pure[b] = set(cur_pure)
        if added:
            exit_stack.append((b, added))
        for child in reversed(children[b]):
            exit_stack.append((child, None))

    return exit_pure, store_pure_before, store_pure_after


def demote_and_elide_immortal(graph: Graph, order: list[Block], scalar_no_fin: set[Value]) -> bool:
    """
    Propagate exact immortality and `NO_FINALIZER` facts across definitions, Phis, and dominator trees:
    - `Dup(immortal)` -> `immortal`
    - `Close(immortal)` / non-observed `Release(immortal)` -> deleted
    - non-observed `Release(pure_dtor)` -> `Close(pure_dtor)`
    """

    imm_check: ta.Callable[[ta.Any], bool] = is_portably_immortal if graph.relocating else is_immortal
    immortal: set[Value] = set()
    pure_dtor: set[Value] = set()
    small_int_lo = -object_layout().small_int_neg_count
    small_int_hi = object_layout().small_int_pos_count

    def is_base_immortal(v: Value) -> bool:
        if isinstance(v, (Null, BoxBool)):
            return True
        if isinstance(v, Const) and imm_check(v.obj):
            return True
        if (
                isinstance(v, BoxInt) and
                isinstance(v.args[0], ConstInt) and
                small_int_lo <= v.args[0].value < small_int_hi
        ):
            return True
        return type_in(v.type, IMMORTAL_TYPES)

    def is_base_scalar(v: Value) -> bool:
        if isinstance(v, BoxBool) or type_in(v.type, SCALAR_NO_FIN) or type(v) in _BASE_SCALAR_OPS:
            return True
        if isinstance(v, Const) and type_in(type(v.obj), SCALAR_NO_FIN):
            return True
        return isinstance(v, Item) and (v.kind is str or v.kind is bytes)

    def is_base_pod(v: Value) -> bool:
        if isinstance(v, AllocInstance) and is_pod_struct(v.cls):
            return True
        if is_pod_struct(v.type):
            return True
        return isinstance(v, Const) and is_pod_struct(type(v.obj))

    def is_base_pure(v: Value) -> bool:
        if is_base_immortal(v) or is_base_scalar(v) or type_in(v.type, NO_FINALIZER):
            return True
        if isinstance(v, Const) and type_in(type(v.obj), NO_FINALIZER):
            return True
        return isinstance(v, SetDiscard) and (v.key_type is str or v.key_type is int)

    idom = dominators(order)
    children: dict[Block, list[Block]] = {b: [] for b in order}
    for b in order[1:]:
        parent = idom.get(b)
        if parent is not None:
            children[parent].append(b)

    all_phis: list[tuple[Block, Phi]] = []
    all_dups: list[Dup] = []
    local_writes: dict[int, list[tuple[Op, Value]]] = {}
    local_reads_swaps: dict[int, list[Value]] = {}
    unsafe_locals: set[int] = set()
    can_infer_locals = (
        not graph.observed and
        not (isinstance(graph.entry.term, Dispatch) and bool(graph.entry.term.resumes))
    )

    for b in order:
        if (
                len(b.preds) == 1 and
                b.ops and
                isinstance(b.ops[0], LoadStack) and
                isinstance(b.preds[0].term, ForIter) and
                b.preds[0].term.body is b
        ):
            fi = b.preds[0].term
            if len(fi.state.stack) >= 2 and b.ops[0].depth == len(fi.state.stack):
                it_v = fi.state.stack[-2].value
                if (
                        (
                            isinstance(it_v, GetIter) and
                            (it_v.kind is range or it_v.kind is str or it_v.kind is bytes)
                        ) or
                        (it_v.type is type(iter(range(0))))
                ):
                    pure_dtor.add(b.ops[0])

        for phi in b.phis:
            if phi.rep is Rep.REF:
                all_phis.append((b, phi))
                if type_in(phi.type, SCALAR_NO_FIN) or is_pod_struct(phi.type):
                    scalar_no_fin.add(phi)
                if type_in(phi.type, IMMORTAL_TYPES):
                    immortal.add(phi)
                    pure_dtor.add(phi)
                elif type_in(phi.type, NO_FINALIZER):
                    pure_dtor.add(phi)

        is_exit_blk = can_infer_locals and isinstance(b.term, (Raise, Return))
        last_generic = -1
        last_local_read: dict[int, int] = {}
        if is_exit_blk:
            for k, op2 in enumerate(b.ops):
                if isinstance(op2, Generic):
                    last_generic = k
                elif isinstance(op2, (LoadLocal, SwapLocal, MaterializeLocal)):
                    last_local_read[op2.index] = k

        for j, op in enumerate(b.ops):
            if can_infer_locals:
                if isinstance(op, (StoreLocal, SwapLocal)):
                    idx = op.index
                    if idx >= graph.argcount:
                        dead_exit_store = (
                            is_exit_blk and
                            last_generic <= j and
                            last_local_read.get(idx, -1) <= j
                        )
                        if not dead_exit_store:
                            local_writes.setdefault(idx, []).append((op, op.args[0]))
                        if isinstance(op, SwapLocal):
                            local_reads_swaps.setdefault(idx, []).append(op)
                elif isinstance(op, LoadLocal) and op.index >= graph.argcount:
                    local_reads_swaps.setdefault(op.index, []).append(op)
                elif isinstance(op, CopyFreeVars):
                    for ci in range(op.base, op.base + op.count):
                        unsafe_locals.add(ci)
                elif isinstance(op, Generic) and op.instr.opinfo.name in _LOCAL_MUTATING_GENERICS:
                    gname = op.instr.opinfo.name
                    if gname == 'DELETE_FAST':
                        pass
                    elif gname == 'LOAD_FAST_AND_CLEAR':
                        idx = op.instr.oparg
                        nxt_op = b.ops[j + 1] if j + 1 < len(b.ops) else None
                        if (
                                idx >= graph.argcount and
                                isinstance(nxt_op, LoadStack) and
                                op.state is not None and
                                nxt_op.depth == len(op.state.stack)
                        ):
                            local_reads_swaps.setdefault(idx, []).append(nxt_op)
                    elif gname in ('STORE_FAST', 'MAKE_CELL'):
                        unsafe_locals.add(op.instr.oparg)
                    elif gname == 'STORE_FAST_LOAD_FAST':
                        unsafe_locals.add(op.instr.oparg >> 4)
                    elif gname == 'STORE_FAST_STORE_FAST':
                        unsafe_locals.add(op.instr.oparg >> 4)
                        unsafe_locals.add(op.instr.oparg & 15)
                    else:
                        can_infer_locals = False

            if op.rep is not Rep.REF:
                continue
            if isinstance(op, Dup):
                all_dups.append(op)
            if is_base_scalar(op) or is_base_pod(op):
                scalar_no_fin.add(op)
            if is_base_immortal(op):
                immortal.add(op)
                pure_dtor.add(op)
            elif is_base_pure(op):
                pure_dtor.add(op)

    dup_cache: dict[Value, Value] = {}
    exit_pure, store_pure_before, store_pure_after = _compute_exit_pure(order, children, dup_cache, imm_check)
    _propagate_fixed_point(
        all_dups=all_dups,
        all_phis=all_phis,
        immortal=immortal,
        pure_dtor=pure_dtor,
        scalar_no_fin=scalar_no_fin,
        exit_pure=exit_pure,
        store_pure_before=store_pure_before,
        store_pure_after=store_pure_after,
        can_infer_locals=can_infer_locals,
        local_writes=local_writes,
        local_reads_swaps=local_reads_swaps,
        unsafe_locals=unsafe_locals,
        dup_cache=dup_cache,
    )

    return _walk_dom_elide(graph, order, children, immortal, pure_dtor, scalar_no_fin, dup_cache, imm_check)


def _propagate_fixed_point(
        *,
        all_dups: list[Dup],
        all_phis: list[tuple[Block, Phi]],
        immortal: set[Value],
        pure_dtor: set[Value],
        scalar_no_fin: set[Value],
        exit_pure: dict[Block, set[Value]],
        store_pure_before: set[Op],
        store_pure_after: dict[Op, frozenset[int]],
        can_infer_locals: bool,
        local_writes: dict[int, list[tuple[Op, Value]]],
        local_reads_swaps: dict[int, list[Value]],
        unsafe_locals: set[int],
        dup_cache: dict[Value, Value],
) -> None:
    pure_locals: set[int] = set()
    reads_by_local: dict[int, set[Value]] = (
        {idx: set(vs) for idx, vs in local_reads_swaps.items()}
        if can_infer_locals else
        {}
    )
    while True:
        grew = False
        for dup in all_dups:
            src = dup.args[0]
            if src in scalar_no_fin and dup not in scalar_no_fin:
                scalar_no_fin.add(dup)
                grew = True
            if src in immortal and dup not in immortal:
                immortal.add(dup)
                pure_dtor.add(dup)
                grew = True
            elif src in pure_dtor and dup not in pure_dtor:
                pure_dtor.add(dup)
                grew = True

        for pb, phi in all_phis:
            inc = [v for v in phi.incoming if v is not phi]
            if not inc:
                continue
            if phi not in scalar_no_fin and all(v in scalar_no_fin for v in inc):
                scalar_no_fin.add(phi)
                grew = True
            if phi not in immortal and all(v in immortal for v in inc):
                immortal.add(phi)
                pure_dtor.add(phi)
                grew = True
            elif phi not in pure_dtor and (
                    all(v in pure_dtor for v in inc) or
                    (
                        len(pb.preds) == len(phi.incoming) and
                        all(
                            v is phi or v in pure_dtor or v in exit_pure.get(pred, ())
                            for pred, v in zip(pb.preds, phi.incoming)
                        )
                    )
            ):
                pure_dtor.add(phi)
                grew = True

        if can_infer_locals:
            for idx, writes in local_writes.items():
                if idx in pure_locals or idx in unsafe_locals:
                    continue
                reads_of_idx = reads_by_local.get(idx, ())
                if all(
                        v in pure_dtor or wop in store_pure_before or strip_dup_cached(v, dup_cache) in reads_of_idx
                        for wop, v in writes
                ):
                    pure_locals.add(idx)
                    for lv in local_reads_swaps.get(idx, ()):
                        if lv not in pure_dtor:
                            pure_dtor.add(lv)
                            grew = True

            # Greatest fixed point for post-store-proven locals (e.g. `SwapLocal k v; Release old; UnboxInt v`):
            # valid by induction because every non-arg local starts as `Null` (NO_FINALIZER).
            if store_pure_after:
                cand: set[int] = set()
                for idx, writes in local_writes.items():
                    if idx in pure_locals or idx in unsafe_locals:
                        continue
                    reads_of_idx = reads_by_local.get(idx, ())
                    if all(
                            v in pure_dtor or
                            wop in store_pure_before or
                            wop in store_pure_after or
                            strip_dup_cached(v, dup_cache) in reads_of_idx
                            for wop, v in writes
                    ):
                        cand.add(idx)

                while cand:
                    allowed = pure_locals | cand
                    drop = {
                        idx
                        for idx in cand
                        if any(
                            not (store_pure_after[wop] <= allowed)
                            for wop, v in local_writes[idx]
                            if (
                                wop in store_pure_after and
                                v not in pure_dtor and
                                wop not in store_pure_before and
                                strip_dup_cached(v, dup_cache) not in reads_by_local.get(idx, ())
                            )
                        )
                    }
                    if not drop:
                        break
                    cand -= drop

                for idx in cand:
                    pure_locals.add(idx)
                    for lv in local_reads_swaps.get(idx, ()):
                        if lv not in pure_dtor:
                            pure_dtor.add(lv)
                            grew = True

        if not grew:
            break


def _walk_dom_elide(
        graph: Graph,
        order: list[Block],
        children: dict[Block, list[Block]],
        immortal: set[Value],
        pure_dtor: set[Value],
        scalar_no_fin: set[Value],
        dup_cache: dict[Value, Value],
        imm_check: ta.Callable[[ta.Any], bool],
) -> bool:
    dom_immortal: set[Value] = set()
    dom_pure: set[Value] = set()
    repl: dict[Value, Value] = {}
    changed = False

    walk_stack: list[tuple[Block, tuple[list[Value], list[Value]] | None]] = [(order[0], None)]
    while walk_stack:
        b, undo = walk_stack.pop()
        if undo is not None:
            u_imm, u_pure = undo
            for v in u_imm:
                dom_immortal.discard(v)
            for v in u_pure:
                dom_pure.discard(v)
            continue

        added_imm: list[Value] = []
        added_pure: list[Value] = []
        _add_branch_facts(
            b,
            immortal=immortal,
            dom_immortal=dom_immortal,
            added_imm=added_imm,
            pure_dtor=pure_dtor,
            dom_pure=dom_pure,
            added_pure=added_pure,
            dup_cache=dup_cache,
            imm_check=imm_check,
        )

        kept: list[Op] = []
        for op in b.ops:
            if _record_op_pure_facts(
                    op,
                    pure_base=pure_dtor,
                    dom_pure=dom_pure,
                    added_pure=added_pure,
                    dup_cache=dup_cache,
                    imm_check=imm_check,
                    immortal=immortal,
                    dom_immortal=dom_immortal,
                    added_imm=added_imm,
                    scalar_no_fin=scalar_no_fin,
                    strip_guard_arg=False,
            ):
                kept.append(op)
                continue

            if isinstance(op, Dup):
                src = op.args[0]
                if src in immortal or src in dom_immortal:
                    repl[op] = src
                    changed = True
                    continue
                kept.append(op)
                continue

            if isinstance(op, Close):
                arg = op.args[0]
                if arg in immortal or arg in dom_immortal:
                    changed = True
                    continue
                kept.append(op)
                continue

            if isinstance(op, Release) and not op.observed:
                arg0 = op.args[0]
                if arg0 in immortal or arg0 in dom_immortal:
                    changed = True
                    continue
                if arg0 in pure_dtor or arg0 in dom_pure:
                    close_op = ta.cast(Op, graph.add(Close(args=[arg0])))
                    kept.append(close_op)
                    changed = True
                    continue
                if len(op.args) > 1 and any(a in immortal or a in dom_immortal for a in op.args[1:]):
                    op.args = [arg0, *(a for a in op.args[1:] if a not in immortal and a not in dom_immortal)]
                    changed = True
                kept.append(op)
                continue

            kept.append(op)

        b.ops = kept
        if added_imm or added_pure:
            walk_stack.append((b, (added_imm, added_pure)))
        for child in reversed(children[b]):
            walk_stack.append((child, None))

    if repl:
        graph.replace(repl)
    return changed
