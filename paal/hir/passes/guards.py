"""
Redundant guard and unbox elimination across dominators and side-effect-free regions.

Two sound analyses:
1. Immutable facts (dominator-tree preorder):
   - `GuardIs(v, obj)`: object identity never changes.
   - `UnboxInt(v)` / `UnboxFloat(v)` (non-nullable): an exact int or float never changes type or value.
   Any dominated repeat is eliminated / replaced with the dominating value, even across Python calls and loops.
2. Mutable-world guards (single-pass forward RPO dataflow intersection):
   - `GuardType`, `GuardUnshadowed`, `GuardClassVersion`, `GuardNoDict`, `GuardGlobal`, `GuardFunction`,
     `GuardCell`, `GuardEmptyDict`.
   Valid across blocks only along paths with no clobbering op or terminator (using a strict allowlist of
   non-clobbering pure ops). Eliminates repeated guards exposed by wider inlining and CFG splicing.
"""
import types
import typing as ta

from ..ir.graphs import NON_CLOBBERING_TERM_TYPES
from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import dominators
from ..ir.ops import AllocInstance
from ..ir.ops import BuildDict
from ..ir.ops import BuildEmptyDict
from ..ir.ops import BuildEmptySet
from ..ir.ops import BuildList
from ..ir.ops import CallC
from ..ir.ops import CallLruCache
from ..ir.ops import CallRecord
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstInt
from ..ir.ops import Contains
from ..ir.ops import DictGet
from ..ir.ops import DictItem
from ..ir.ops import Dup
from ..ir.ops import GetIter
from ..ir.ops import GuardCell
from ..ir.ops import GuardCFunction
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardEmptyDict
from ..ir.ops import GuardFieldIs
from ..ir.ops import GuardFunction
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardNoDict
from ..ir.ops import GuardType
from ..ir.ops import GuardUnshadowed
from ..ir.ops import GuardVersionSet
from ..ir.ops import IsTypeVersion
from ..ir.ops import Item
from ..ir.ops import Length
from ..ir.ops import LoadField
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import Release
from ..ir.ops import StoreDictItem
from ..ir.ops import StoreField
from ..ir.ops import StoreMember
from ..ir.ops import Truth
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualSetIter
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualTupleIter
from ..ir.ops import VirtualZipIter
from ..ir.ops import is_raw_int_list_val
from ..ir.optraits import HEAP_FREE_IR_OPS
from ..ir.optraits import NON_CLOBBERING_IR_OPS
from ..ir.optraits import NON_ESCAPING_USE_OPS
from ..ir.reps import Rep
from ..ir.traits import OpTraits
from ..ir.values import Value
from ..lifting.tracking import IMMUTABLE_TYPES
from ..lifting.tracking import type_in
from ..matching import CompiledMatcher
from ..profiling.recording import Record
from .base import Pass
from .guardrules import ImmGuardCtx
from .guardrules import default_imm_guard_matcher
from .guardrules import strip_dup


##


# Strict allowlist of ops guaranteed never to run Python or mutate types, dicts, globals, cells, or functions.
_NON_CLOBBERING: frozenset[type[Op]] = NON_CLOBBERING_IR_OPS | frozenset((Record,))
_NON_CLOBBERING_MASK: int = int(OpTraits.NON_CLOBBERING)

# Fail-closed allowlist of ops guaranteed never to read or write shared mutable heap (strict memory model).
_HEAP_FREE_OPS: frozenset[type[Op]] = HEAP_FREE_IR_OPS | frozenset((Record,))
_HEAP_FREE_MASK: int = int(OpTraits.HEAP_FREE)
_IMMUTABLE_ITEM_KINDS: frozenset[type] = frozenset((tuple, str, bytes))
_IMMUTABLE_LEN_KINDS: frozenset[type] = frozenset((tuple, str, bytes, frozenset, frozendict, range))
_IMMUTABLE_TRUTH_KINDS: frozenset[type] = frozenset((
    tuple, str, bytes, frozenset, frozendict, range, int, float, bool,
))
_IMMUTABLE_ITER_KINDS: frozenset[type] = frozenset((range, tuple, str, bytes))
_STRUCTURAL_GUARD_TYPES: frozenset[type] = frozenset((
    type, types.FunctionType, types.BuiltinFunctionType, types.ModuleType,
))
_MUTABLE_DATA_GUARD_KINDS = frozenset(('global_val', 'cell_val', 'fieldis', 'emptydict'))

_NON_CLOBBERING_TERMS = NON_CLOBBERING_TERM_TYPES
NON_CLOBBERING_TERMS = _NON_CLOBBERING_TERMS

_GuardKey: ta.TypeAlias = tuple[ta.Any, ...]

_FRESH_HOIST_SKIP_OPS = frozenset({
    BuildList,
    BuildDict,
    BuildEmptyDict,
    BuildEmptySet,
    Const,
    ConstInt,
    ConstBool,
    Dup,
    Null,
})


def _k_guard_type(op: GuardType) -> _GuardKey:
    return ('type', strip_dup(op.args[0]), id(op.cls), op.version)


def _k_guard_vset(op: GuardVersionSet) -> _GuardKey:
    return (
        'vset',
        strip_dup(op.args[0]),
        id(op.base),
        op.versions,
        id(op.method_func) if op.kind == 'method' else 0,
    )


def _k_guard_unshadowed(op: GuardUnshadowed) -> _GuardKey:
    return (
        'unshadowed',
        strip_dup(op.args[0]),
        id(op.cls),
        op.keys_version,
        op.valid_offset,
        op.attr if op.managed_dict else '',
    )


def _k_guard_clsver(op: GuardClassVersion) -> _GuardKey:
    return ('clsver', strip_dup(op.args[0]), op.version)


def _k_guard_nodict(op: GuardNoDict) -> _GuardKey:
    return ('nodict', strip_dup(op.args[0]), op.offset)


def _k_guard_global(op: GuardGlobal) -> _GuardKey:
    tag = 'global' if type_in(type(op.obj), _STRUCTURAL_GUARD_TYPES) else 'global_val'
    return (tag, id(op.globals), id(op.builtins), op.global_name, id(op.obj))


def _k_guard_func(op: GuardFunction) -> _GuardKey:
    return (
        'func',
        id(op.func),
        op.version,
        id(op.code),
        id(op.defaults) if op.defaults is not None else 0,
        id(op.kwdefaults) if op.kwdefaults is not None else 0,
        op.own,
    )


def _k_guard_cell(op: GuardCell) -> _GuardKey:
    tag = 'cell' if type_in(type(op.obj), _STRUCTURAL_GUARD_TYPES) else 'cell_val'
    return (tag, id(op.cell), id(op.obj))


def _k_guard_fieldis(op: GuardFieldIs) -> _GuardKey:
    return ('fieldis', strip_dup(op.args[0]), op.offset, op.valid_offset, id(op.obj))


def _k_guard_cfunc(op: GuardCFunction) -> _GuardKey:
    return ('cfunc', strip_dup(op.args[0]), id(op.func))


def _k_guard_emptydict(op: GuardEmptyDict) -> _GuardKey:
    return ('emptydict', strip_dup(op.args[0]))


_MUTABLE_GUARD_KEYS: ta.Mapping[type[Op], ta.Callable[[ta.Any], _GuardKey]] = frozendict({
    GuardType: _k_guard_type,
    GuardVersionSet: _k_guard_vset,
    GuardUnshadowed: _k_guard_unshadowed,
    GuardClassVersion: _k_guard_clsver,
    GuardNoDict: _k_guard_nodict,
    GuardGlobal: _k_guard_global,
    GuardFunction: _k_guard_func,
    GuardCell: _k_guard_cell,
    GuardFieldIs: _k_guard_fieldis,
    GuardCFunction: _k_guard_cfunc,
    GuardEmptyDict: _k_guard_emptydict,
})


def _mutable_guard_key(op: Op) -> _GuardKey | None:
    fn = _MUTABLE_GUARD_KEYS.get(type(op))
    return fn(op) if fn is not None else None


def is_non_clobbering(op: Op) -> bool:
    if isinstance(op, Release):
        return op.quiet and not op.observed

    if isinstance(op, LoadField) and op.cold_attr:
        return False

    tp = type(op)
    if tp in _NON_CLOBBERING:
        return True

    if isinstance(op, (CallC, CallRecord)) and op.pure:
        return True

    if isinstance(op, CallLruCache):
        return True

    if isinstance(op, StoreField) and (op.keeps or op.fresh):
        return True

    return (int(tp.TRAITS) & _NON_CLOBBERING_MASK) != 0


_is_non_clobbering = is_non_clobbering


def is_shared_heap_op(op: Op) -> bool:
    """
    Fail-closed predicate for `strict` cross-object memory linearizability: returns True unless `op` is
    proven never to read or write shared mutable heap objects.
    """

    tp = type(op)
    if tp in _HEAP_FREE_OPS or (int(tp.TRAITS) & _HEAP_FREE_MASK) != 0:
        return False

    if isinstance(op, Release):
        return not (op.quiet and not op.observed)

    if isinstance(op, StoreField):
        return not op.fresh

    if isinstance(op, CallRecord):
        return not op.pure

    if isinstance(op, (GuardGlobal, GuardCell)):
        return not type_in(type(op.obj), _STRUCTURAL_GUARD_TYPES)

    if isinstance(op, Item):
        return not type_in(op.kind, _IMMUTABLE_ITEM_KINDS)

    if isinstance(op, (DictItem, DictGet)):
        return not op.frozen

    if isinstance(op, (Contains, Length)):
        return not type_in(op.kind, _IMMUTABLE_LEN_KINDS)

    if isinstance(op, Truth):
        return not type_in(op.kind, _IMMUTABLE_TRUTH_KINDS)

    if isinstance(op, GetIter):
        return not type_in(op.kind, _IMMUTABLE_ITER_KINDS)

    return True


def is_shared_heap_for_iter(term: ForIter) -> bool:
    """True unless `term` iterates a provably immutable sequence/range/frozendict/frozenset."""

    if term.viter is not None:
        it = term.viter
    elif term.state.callee is not None or len(term.state.stack) < 2:
        return True
    else:
        it = term.state.stack[-2].value
    if isinstance(it, (VirtualRangeIter, VirtualTupleIter)):
        return False
    if isinstance(it, (VirtualSeqIter, VirtualEnumIter)):
        if is_raw_int_list_val(it.args[0]):
            return False
        return not type_in(it.kind, _IMMUTABLE_ITEM_KINDS)
    if isinstance(it, VirtualZipIter):
        return any(
            not (
                type_in(k, _IMMUTABLE_ITEM_KINDS) or
                k is range or
                isinstance(a, VirtualTuple) or
                is_raw_int_list_val(a)
            )
            for k, a in zip(it.kinds, it.args)
        )
    if isinstance(it, (VirtualDictIter, VirtualSetIter)):
        return not it.frozen
    if isinstance(it, GetIter):
        return not type_in(it.kind, _IMMUTABLE_ITER_KINDS)
    return True


def _infer_phi_immutable_types(b: Block, seen_imm_cls: dict[Value, type], added_imm: list[Value]) -> bool:
    # Infer immutable exact types on REF phis whose incoming values all agree via `.type`, `Const`, or
    # dominating `seen_imm_cls` (e.g. `phicls` returning `Phi(param_t, BoxInt)` where `param_t` was
    # `UnboxInt`-ed in a dominator).
    changed = False
    for phi in b.phis:
        if phi.rep is not Rep.REF or phi.type is not None or not phi.incoming:
            continue
        inferred_p: type | None = None
        ok_p = True
        for inc in phi.incoming:
            if inc is phi:
                continue
            sv_p = strip_dup(inc)
            if sv_p.type is not None:
                vt_p: type | None = sv_p.type
            elif isinstance(sv_p, Const):
                vt_p = type(sv_p.obj)
            else:
                vt_p = seen_imm_cls.get(sv_p)
            if not type_in(vt_p, IMMUTABLE_TYPES):
                ok_p = False
                break
            if inferred_p is None:
                inferred_p = vt_p
            elif inferred_p is not vt_p:
                ok_p = False
                break
        if ok_p and inferred_p is not None:
            phi.type = inferred_p
            if phi not in seen_imm_cls:
                seen_imm_cls[phi] = inferred_p
                added_imm.append(phi)
            changed = True
    return changed


class EliminateGuards(Pass):
    def __init__(
            self,
            *,
            strict_heap: bool = True,
            imm_matcher: CompiledMatcher[ImmGuardCtx, bool] | None = None,
    ) -> None:
        super().__init__()
        self._strict_heap = strict_heap
        self._imm_matcher = imm_matcher

    @property
    def name(self) -> str:
        return 'eliminate-guards'

    def run(self, graph: Graph) -> bool:
        order = graph.reachable()
        changed = self._eliminate_immutable(graph, order)
        if self._eliminate_mutable(graph, order):
            changed = True
        if self._mark_fresh_stores(graph, order):
            changed = True
        return changed

    def _eliminate_immutable(self, graph: Graph, order: list[Block]) -> bool:
        idom = dominators(order)
        children: dict[Block, list[Block]] = {b: [] for b in order}
        for b in order[1:]:
            parent = idom.get(b)
            if parent is not None:
                children[parent].append(b)

        seen_is: set[tuple[Value, int]] = set()
        seen_imm_cls: dict[Value, type] = {}
        seen_unbox: dict[tuple[type, Value], Op] = {}
        seen_nonnull: set[Value] = set()
        repl: dict[Value, Value] = {}
        changed = False
        dispatch = (
            self._imm_matcher if self._imm_matcher is not None else default_imm_guard_matcher()
        ).table

        stack: list[
            tuple[
                Block,
                tuple[
                    list[tuple[Value, int]],
                    list[Value],
                    list[tuple[type, Value]],
                    list[Value],
                ] | None,
            ]
        ] = [(order[0], None)]

        while stack:
            b, undo = stack.pop()
            if undo is not None:
                u_is, u_imm, u_unbox, u_nn = undo
                for k in u_is:
                    seen_is.discard(k)
                for arg in u_imm:
                    seen_imm_cls.pop(arg, None)
                for uk in u_unbox:
                    seen_unbox.pop(uk, None)
                for nn_v in u_nn:
                    seen_nonnull.discard(nn_v)
                continue

            added_is: list[tuple[Value, int]] = []
            added_imm: list[Value] = []
            added_unbox: list[tuple[type, Value]] = []
            added_nn: list[Value] = []

            if _infer_phi_immutable_types(b, seen_imm_cls, added_imm):
                changed = True

            kept: list[Op] = []
            ctx = ImmGuardCtx(
                graph=graph,
                seen_is=seen_is,
                seen_imm_cls=seen_imm_cls,
                seen_unbox=seen_unbox,
                seen_nonnull=seen_nonnull,
                repl=repl,
                added_is=added_is,
                added_imm=added_imm,
                added_unbox=added_unbox,
                added_nn=added_nn,
                kept=kept,
            )
            for op in b.ops:
                fn = dispatch.get(type(op))
                if fn is None or not fn(ctx, op):
                    kept.append(op)
            if ctx.changed:
                changed = True

            b.ops = kept
            if added_is or added_imm or added_unbox or added_nn:
                stack.append((b, (added_is, added_imm, added_unbox, added_nn)))
            for child in reversed(children[b]):
                stack.append((child, None))

        if repl:
            graph.replace(repl)
        return changed

    def _eliminate_mutable(self, graph: Graph, order: list[Block]) -> bool:
        in_graph = set(order)
        out_facts: dict[Block, set[_GuardKey]] = {}
        out_vsets: dict[Block, dict[_GuardKey, set[GuardVersionSet]]] = {}
        out_itv_vals: dict[Block, dict[tuple[Value, int, int], Value]] = {}
        out_itv_bools: dict[Block, dict[tuple[Value, int, int], bool]] = {}
        repl: dict[Value, Value] = {}
        changed = False

        def _edge_state(
                pred: Block,
                succ: Block,
        ) -> tuple[
            set[_GuardKey],
            dict[tuple[Value, int, int], Value],
            dict[tuple[Value, int, int], bool],
        ]:
            pf = out_facts[pred]
            piv = out_itv_vals[pred]
            pib = out_itv_bools[pred]
            term = pred.term
            if (
                    isinstance(term, Branch) and
                    term.then is not term.orelse and
                    isinstance(term.cond, IsTypeVersion)
            ):
                itv = term.cond
                ik = (strip_dup(itv.args[0]), id(itv.cls), itv.version)
                if piv.get(ik) is itv:
                    if succ is term.then:
                        pf = pf | {('type', ik[0], ik[1], ik[2])}
                        pib = {**pib, ik: True}
                    elif succ is term.orelse:
                        pib = {**pib, ik: False}

            return pf, piv, pib

        for b in order:
            preds = [p for p in b.preds if p in in_graph]
            if not preds or any(p not in out_facts for p in preds):
                facts: set[_GuardKey] = set()
                cur_vsets: dict[_GuardKey, set[GuardVersionSet]] = {}
                itv_vals: dict[tuple[Value, int, int], Value] = {}
                itv_bools: dict[tuple[Value, int, int], bool] = {}
            else:
                pf0, piv0, pib0 = _edge_state(preds[0], b)
                facts = set(pf0)
                cur_vsets = {k: set(v) for k, v in out_vsets[preds[0]].items() if k in facts}
                itv_vals = dict(piv0)
                itv_bools = dict(pib0)
                for p in preds[1:]:
                    pf, piv, pib = _edge_state(p, b)
                    facts.intersection_update(pf)
                    if cur_vsets:
                        pv = out_vsets[p]
                        cur_vsets = {k: (v | pv[k]) for k, v in cur_vsets.items() if k in facts and k in pv}
                    if itv_vals:
                        itv_vals = {k: v for k, v in itv_vals.items() if piv.get(k) is v}
                    if itv_bools:
                        itv_bools = {k: bv for k, bv in itv_bools.items() if pib.get(k) is bv}

            known_types: dict[Value, tuple[int, int]] = {}
            fresh_unshadowed: dict[Value, tuple[int, frozenset[str]]] = {}
            for fk in facts:
                if fk[0] == 'type':
                    known_types[fk[1]] = (fk[2], fk[3])
                elif fk[0] == 'fresh_unshadowed':
                    fresh_unshadowed[fk[1]] = (fk[2], fk[3])

            kept: list[Op] = []
            for op in b.ops:
                if isinstance(op, GuardUnshadowed):
                    fu = fresh_unshadowed.get(strip_dup(op.args[0]))
                    if fu is not None and fu[0] == id(op.cls) and op.attr and op.attr not in fu[1]:
                        changed = True
                        continue

                elif isinstance(op, GuardNoDict):
                    if strip_dup(op.args[0]) in fresh_unshadowed:
                        changed = True
                        continue

                key = _mutable_guard_key(op)
                if key is not None:
                    if key in facts:
                        if isinstance(op, GuardVersionSet):
                            _merge_version_set_checks(op, cur_vsets.get(key, ()))
                        changed = True
                        continue

                    if self._strict_heap and key[0] in _MUTABLE_DATA_GUARD_KINDS:
                        facts.difference_update([fk for fk in facts if fk[0] in _MUTABLE_DATA_GUARD_KINDS])

                    facts.add(key)
                    if isinstance(op, GuardVersionSet):
                        cur_vsets[key] = {op}
                    if key[0] == 'type':
                        known_types[key[1]] = (key[2], key[3])
                    kept.append(op)

                elif isinstance(op, IsTypeVersion):
                    arg = strip_dup(op.args[0])
                    kt = known_types.get(arg)
                    if kt is not None and (kt[0] != id(op.cls) or kt[1] == op.version):
                        folded = ta.cast(Op, graph.add(ConstBool(value=(kt[0] == id(op.cls)))))
                        kept.append(folded)
                        repl[op] = folded
                        changed = True
                        continue

                    ik = (arg, id(op.cls), op.version)
                    if (kb := itv_bools.get(ik)) is not None:
                        folded = ta.cast(Op, graph.add(ConstBool(value=kb)))
                        kept.append(folded)
                        repl[op] = folded
                        changed = True
                        continue

                    if (prev_itv := itv_vals.get(ik)) is not None:
                        repl[op] = prev_itv
                        changed = True
                        continue

                    itv_vals[ik] = op
                    kept.append(op)

                else:
                    if not is_non_clobbering(op):
                        facts.clear()
                        cur_vsets.clear()
                        known_types.clear()
                        fresh_unshadowed.clear()
                        itv_vals.clear()
                        itv_bools.clear()
                    else:
                        if self._strict_heap and is_shared_heap_op(op):
                            facts.difference_update([fk for fk in facts if fk[0] in _MUTABLE_DATA_GUARD_KINDS])
                        if isinstance(op, StoreField):
                            _invalidate_store_field(op, facts, fresh_unshadowed)
                        elif isinstance(op, StoreDictItem):
                            # Any dict store may alias and populate a `GuardEmptyDict`-checked dict (`HIR-B3`).
                            facts.difference_update([fk for fk in facts if fk[0] == 'emptydict'])

                    if isinstance(op, AllocInstance) and op.version:
                        _record_alloc_facts(op, facts, known_types, fresh_unshadowed)
                    elif isinstance(op, CallRecord) and op.pure and not op.unchecked and op.ctor.version:
                        _record_call_record_facts(op, facts, known_types, fresh_unshadowed)

                    kept.append(op)

            b.ops = kept
            if isinstance(b.term, _NON_CLOBBERING_TERMS):
                out_facts[b] = facts
                out_vsets[b] = cur_vsets
                out_itv_vals[b] = itv_vals
                out_itv_bools[b] = itv_bools
            else:
                out_facts[b] = set()
                out_vsets[b] = {}
                out_itv_vals[b] = {}
                out_itv_bools[b] = {}

        if repl:
            graph.replace(repl)
        return changed

    @staticmethod
    def _mark_fresh_stores(graph: Graph, order: list[Block]) -> bool:
        """
        Promote inline-values `StoreField(keeps=True)` on a freshly allocated, unescaped `AllocInstance` whose slot
        has not been written yet to `fresh=True` (lock-free store, no old value, dead `Release(Null)` pruned).
        """

        fresh_ops = _collect_fresh_stores(order)
        if not fresh_ops:
            return False

        by_block = _rewrite_fresh_stores(graph, order, fresh_ops)
        _hoist_fresh_guard_cells(by_block)
        return True


def _merge_version_set_checks(op: GuardVersionSet, prev_vsets: ta.Iterable[GuardVersionSet]) -> None:
    add_c = ((op.attr, op.kind, op.offset, op.member_kind), *op.extra_checks)
    for prev_vs in prev_vsets:
        base_c = (prev_vs.attr, prev_vs.kind, prev_vs.offset, prev_vs.member_kind)
        merged = list(prev_vs.extra_checks)
        for ck in add_c:
            if ck != base_c and ck not in merged:
                merged.append(ck)
        prev_vs.extra_checks = tuple(merged)


def _invalidate_store_field(
        op: StoreField,
        facts: set[_GuardKey],
        fresh_unshadowed: dict[Value, tuple[int, frozenset[str]]],
) -> None:
    # A field store at `op.offset` may overwrite a guarded field value (or cell) at that offset.
    off = op.offset
    stale = [
        fk for fk in facts
        if (fk[0] == 'fieldis' and fk[2] == off) or (op.slot and not op.fresh and fk[0] == 'cell')
    ]
    for fk in stale:
        facts.discard(fk)
    if not op.slot:
        owner_v = strip_dup(op.args[0])
        if owner_v in fresh_unshadowed:
            old_fu = fresh_unshadowed.pop(owner_v)
            facts.discard(('fresh_unshadowed', owner_v, old_fu[0], old_fu[1]))
            if op.attr:
                new_fields = old_fu[1] | {op.attr}
                fresh_unshadowed[owner_v] = (old_fu[0], new_fields)
                facts.add(('fresh_unshadowed', owner_v, old_fu[0], new_fields))


def _record_alloc_facts(
        op: AllocInstance,
        facts: set[_GuardKey],
        known_types: dict[Value, tuple[int, int]],
        fresh_unshadowed: dict[Value, tuple[int, frozenset[str]]],
) -> None:
    facts.add(('type', op, id(op.cls), op.version))
    known_types[op] = (id(op.cls), op.version)
    facts.add(('fresh_unshadowed', op, id(op.cls), frozenset()))
    fresh_unshadowed[op] = (id(op.cls), frozenset())


def _record_call_record_facts(
        op: CallRecord,
        facts: set[_GuardKey],
        known_types: dict[Value, tuple[int, int]],
        fresh_unshadowed: dict[Value, tuple[int, frozenset[str]]],
) -> None:
    facts.add(('type', op, op.ctor.type_addr, op.ctor.version))
    known_types[op] = (op.ctor.type_addr, op.ctor.version)
    if op.ctor.kind == 'dataclass':
        fset = frozenset(op.ctor.field_names)
        facts.add(('fresh_unshadowed', op, op.ctor.type_addr, fset))
        fresh_unshadowed[op] = (op.ctor.type_addr, fset)


def _collect_fresh_stores(order: list[Block]) -> list[tuple[Block, StoreField]]:
    in_graph = set(order)
    out_fresh: dict[Block, dict[AllocInstance, set[int]]] = {}
    fresh_ops: list[tuple[Block, StoreField]] = []

    for b in order:
        preds = [p for p in b.preds if p in in_graph]
        if not preds or any(p not in out_fresh for p in preds):
            cur: dict[AllocInstance, set[int]] = {}
        else:
            first = out_fresh[preds[0]]
            cur = {}
            for inst, offs in first.items():
                if all(inst in out_fresh[p] for p in preds[1:]):
                    merged = set(offs)
                    for p in preds[1:]:
                        merged.update(out_fresh[p][inst])
                    cur[inst] = merged

        for op in b.ops:
            if isinstance(op, AllocInstance) and op.version:
                cur[op] = set()

            elif isinstance(op, StoreField) and op.keeps and not op.fresh:
                owner, val = op.args[0], op.args[1]
                if isinstance(val, AllocInstance) and val in cur:
                    cur.pop(val, None)

                if (
                        isinstance(owner, AllocInstance) and
                        owner in cur and
                        op.version == owner.version and
                        op.offset not in cur[owner]
                ):
                    cur[owner].add(op.offset)
                    fresh_ops.append((b, op))

            else:
                if not _is_non_clobbering(op):
                    cur.clear()
                elif cur:
                    for a in op.args:
                        if isinstance(a, AllocInstance) and a in cur and type(op) not in NON_ESCAPING_USE_OPS:
                            cur.pop(a, None)

        out_fresh[b] = cur if isinstance(b.term, _NON_CLOBBERING_TERMS) else {}

    return fresh_ops


def _rewrite_fresh_stores(
        graph: Graph,
        order: list[Block],
        fresh_ops: list[tuple[Block, StoreField]],
) -> dict[Block, set[StoreField]]:
    repl: dict[Value, Value] = {}
    by_block: dict[Block, set[StoreField]] = {}
    for b, sf in fresh_ops:
        sf.fresh = True
        sf.rep = None
        by_block.setdefault(b, set()).add(sf)

    for b, sfs in by_block.items():
        new_ops: list[Op] = []
        for op in b.ops:
            new_ops.append(op)
            if isinstance(op, StoreField) and op in sfs:
                null_v = ta.cast(Op, graph.add(Null()))
                new_ops.append(null_v)
                repl[op] = null_v
        b.ops = new_ops

    graph.replace(repl)

    for b in order:
        pruned: list[Op] = []
        for op in b.ops:
            if isinstance(op, Release):
                if isinstance(op.args[0], Null):
                    continue
                if any(isinstance(a, Null) for a in op.args[1:]):
                    op.args = [op.args[0], *(a for a in op.args[1:] if not isinstance(a, Null))]
            elif isinstance(op, Close) and isinstance(op.args[0], Null):
                continue
            pruned.append(op)
        b.ops = pruned

    return by_block


def _hoist_fresh_guard_cells(by_block: dict[Block, set[StoreField]]) -> None:
    # Hoist `GuardCell` (e.g. dataclass `__dataclass_HAS_DEFAULT_FACTORY__` / `__dataclass_dflt_*__` checks)
    # past pure `StoreField(fresh=True)` / container-alloc prefix ops in the same spliced constructor block so
    # `state.callee.done` is still `False` on exit, keeping constructor callers frameless.
    for b in by_block:
        first_i = -1
        entry_state = None
        hoist_indices: list[int] = []
        seen_cells: set[tuple[int, int]] = set()
        drop_indices: set[int] = set()
        for idx, op in enumerate(b.ops):
            if first_i < 0:
                if (
                        isinstance(op, StoreField) and
                        op.fresh and
                        op.state is not None and
                        op.state.callee is not None and
                        not op.state.callee.done
                ):
                    first_i = idx
                    entry_state = op.state
                elif isinstance(op, GuardCell):
                    seen_cells.add((id(op.cell), id(op.obj)))
                continue

            if isinstance(op, GuardCell):
                ckey = (id(op.cell), id(op.obj))
                if ckey in seen_cells:
                    drop_indices.add(idx)
                    continue
                seen_cells.add(ckey)
                if (
                        op.state is not None and
                        op.state.callee is not None and
                        entry_state is not None and
                        entry_state.callee is not None and
                        op.state.callee.func is entry_state.callee.func and
                        op.state.callee.parent is entry_state.callee.parent
                ):
                    hoist_indices.append(idx)
                continue

            if (
                    (isinstance(op, StoreField) and op.fresh) or
                    (isinstance(op, StoreMember) and op.state is None) or
                    type(op) in _FRESH_HOIST_SKIP_OPS
            ):
                continue
            break

        if entry_state is not None and (hoist_indices or drop_indices):
            moved = set(hoist_indices) | drop_indices
            hoisted_ops: list[Op] = []
            for idx in hoist_indices:
                gc_op = b.ops[idx]
                gc_op.state = entry_state
                hoisted_ops.append(gc_op)
            b.ops = [
                *b.ops[:first_i],
                *hoisted_ops,
                *(op for idx, op in enumerate(b.ops[first_i:], first_i) if idx not in moved),
            ]
