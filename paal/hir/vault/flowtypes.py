"""Forward flow-sensitive narrowed type analysis for relocatable HIR graph validation."""
import typing as ta

from ...utils import dataclasses as dc
from ..ir.graphs import Block as HirBlock
from ..ir.graphs import Branch
from ..ir.ops import AllocInstance
from ..ir.ops import CallRecord
from ..ir.ops import Const
from ..ir.ops import Dup
from ..ir.ops import GuardIs
from ..ir.ops import GuardType
from ..ir.ops import GuardUnshadowed
from ..ir.ops import GuardVersionSet
from ..ir.ops import IsInstance
from ..ir.ops import IsInstanceKnown
from ..ir.ops import IsSame
from ..ir.ops import IsTypeVersion
from ..ir.ops import LoadLocal
from ..ir.ops import Op
from ..ir.ops import StoreField
from ..ir.ops import StoreLocal
from ..ir.ops import SwapLocal
from ..ir.ops import VirtualRecord
from ..ir.values import Phi as HirPhi
from ..matching import CompiledMatcher
from ..matching import RuleBuilder
from ..matching import RuleSet
from ..matching import define_matcher


##


@dc.dataclass(slots=True)
class FlowTypeCtx:
    """Mutable per-block narrowed type environment for `step_flow_type`."""

    cur: dict[ta.Any, type] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    pins_by_id: ta.Mapping[int, object] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    type_by_version: ta.Mapping[int, type] | None = dc.field(default=None) | dc.field_options(repr_fn='short')


def strip_dup(v: ta.Any) -> ta.Any:
    while type(v) is Dup and v.args:
        v = v.args[0]
    return v


def record_val_type(cur: dict[ta.Any, type], val: ta.Any, cls: type) -> None:
    cur[id(val)] = cls
    base = strip_dup(val)
    cur[id(base)] = cls
    if type(base) is LoadLocal:
        cur[('local', base.index)] = cls


##
# Per-op flow-type transfer rules


def _ft_guard_type(ctx: FlowTypeCtx, op: GuardType) -> None:
    if op.args:
        record_val_type(ctx.cur, op.args[0], op.cls)


def _ft_guard_version_set(ctx: FlowTypeCtx, op: GuardVersionSet) -> None:
    if op.args:
        record_val_type(ctx.cur, op.args[0], op.base)


def _ft_guard_unshadowed(ctx: FlowTypeCtx, op: GuardUnshadowed) -> None:
    if op.args:
        record_val_type(ctx.cur, op.args[0], op.cls)


def _ft_guard_is(ctx: FlowTypeCtx, op: GuardIs) -> None:
    if op.args:
        arg0 = op.args[0]
        t_obj = type(arg0.obj) if isinstance(arg0, Const) else type(op.obj)
        record_val_type(ctx.cur, arg0, t_obj)


def _ft_store_field(ctx: FlowTypeCtx, op: StoreField) -> None:
    if not op.fresh and op.args and ctx.type_by_version:
        sf_cls = ctx.type_by_version.get(op.version)
        if sf_cls is not None:
            record_val_type(ctx.cur, op.args[0], sf_cls)


def _ft_alloc_instance(ctx: FlowTypeCtx, op: AllocInstance) -> None:
    ctx.cur[id(op)] = op.cls


def _ft_record(ctx: FlowTypeCtx, op: CallRecord | VirtualRecord) -> None:
    if op.ctor is None:
        if op.type is not None:
            ctx.cur[id(op)] = op.type
    else:
        rcls = ctx.pins_by_id.get(op.ctor.type_addr)
        if rcls is not None and issubclass(type(rcls), type):
            ctx.cur[id(op)] = ta.cast(type, rcls)


def _ft_load_local(ctx: FlowTypeCtx, op: LoadLocal) -> None:
    lkey = ('local', op.index)
    if lkey in ctx.cur:
        ctx.cur[id(op)] = ctx.cur[lkey]


def _ft_store_local(ctx: FlowTypeCtx, op: StoreLocal | SwapLocal) -> None:
    cur = ctx.cur
    lkey = ('local', op.index)
    if not op.args:
        cur.pop(lkey, None)
        return
    a0 = op.args[0]
    b0 = strip_dup(a0)
    if id(a0) in cur:
        cur[lkey] = cur[id(a0)]
    elif id(b0) in cur:
        cur[lkey] = cur[id(b0)]
    elif (arg0_t := getattr(b0, 'type', None)) is not None:
        cur[lkey] = arg0_t
    else:
        cur.pop(lkey, None)


def _ft_dup(ctx: FlowTypeCtx, op: Dup) -> None:
    cur = ctx.cur
    if op.type is not None and issubclass(type(op.type), type):
        cur[id(op)] = op.type
        return
    if op.args:
        a0 = op.args[0]
        b0 = strip_dup(a0)
        if id(a0) in cur:
            cur[id(op)] = cur[id(a0)]
        elif id(b0) in cur:
            cur[id(op)] = cur[id(b0)]


def build_flow_type_ruleset() -> RuleSet[FlowTypeCtx, None]:
    rb: RuleBuilder[FlowTypeCtx, None] = RuleBuilder(name='vault_flow_type', infallible=True)
    rb.dispatch(GuardType, _ft_guard_type)
    rb.dispatch(GuardVersionSet, _ft_guard_version_set)
    rb.dispatch(GuardUnshadowed, _ft_guard_unshadowed)
    rb.dispatch(GuardIs, _ft_guard_is)
    rb.dispatch(StoreField, _ft_store_field)
    rb.dispatch(AllocInstance, _ft_alloc_instance)
    rb.dispatch((CallRecord, VirtualRecord), _ft_record)
    rb.dispatch(LoadLocal, _ft_load_local)
    rb.dispatch((StoreLocal, SwapLocal), _ft_store_local)
    rb.dispatch(Dup, _ft_dup)
    return rb.build()


default_flow_type_matcher: ta.Callable[[], CompiledMatcher[FlowTypeCtx, None]] = define_matcher(
    build_flow_type_ruleset,
    module=__name__,
)


def step_flow_type(
        op: Op,
        cur: dict[ta.Any, type],
        pins_by_id: ta.Mapping[int, object],
        type_by_version: ta.Mapping[int, type] | None = None,
        *,
        matcher: CompiledMatcher[FlowTypeCtx, None] | None = None,
) -> None:
    """Update a block-local narrowed type map for one HIR `Op` (including `strip_dup` & local-slot tracking)."""

    m = matcher if matcher is not None else default_flow_type_matcher()
    fn = m.table.get(type(op))
    if fn is not None:
        fn(FlowTypeCtx(cur=cur, pins_by_id=pins_by_id, type_by_version=type_by_version), op)
    elif op.type is not None and issubclass(type(op.type), type):
        cur[id(op)] = op.type


##
# Forward CFG dataflow solver


def _simple_edge_env(pred: HirBlock, succ: HirBlock, env: dict[ta.Any, type]) -> dict[ta.Any, type]:
    if isinstance(pred.term, Branch) and succ is pred.term.then:
        cond = pred.term.cond
        if isinstance(cond, IsTypeVersion) and cond.args:
            res = dict(env)
            record_val_type(res, cond.args[0], cond.cls)
            return res

        if (
                isinstance(cond, (IsInstance, IsInstanceKnown)) and
                len(cond.exact_types) == 1 and
                cond.args
        ):
            res = dict(env)
            record_val_type(res, cond.args[0], cond.exact_types[0])
            return res

    return env


def _correlated_edge_transfer(
        pred: HirBlock,
        succ: HirBlock,
        out_types: ta.Mapping[HirBlock, dict[ta.Any, type]],
        in_phi_cands: ta.Mapping[HirBlock, dict[int, frozenset[int]]],
        phi_def: ta.Mapping[int, tuple[HirBlock, HirPhi]],
) -> tuple[dict[ta.Any, type], dict[int, frozenset[int]]]:
    env = _simple_edge_env(pred, succ, out_types[pred])
    pcands = dict(in_phi_cands.get(pred, {}))
    if (
            not isinstance(pred.term, Branch) or
            not isinstance(pred.term.cond, IsSame) or
            len(pred.term.cond.args) != 2
    ):
        return env, pcands

    a0, a1 = pred.term.cond.args
    phi_arg: HirPhi | None = None
    const_arg: Const | None = None
    if isinstance(a0, HirPhi) and isinstance(a1, Const):
        phi_arg, const_arg = a0, a1
    elif isinstance(a1, HirPhi) and isinstance(a0, Const):
        phi_arg, const_arg = a1, a0

    if phi_arg is None or const_arg is None or id(phi_arg) not in phi_def:
        return env, pcands

    join_b, _ = phi_def[id(phi_arg)]
    target = const_arg.obj
    is_then = succ is pred.term.then
    cur_set = pcands.get(id(phi_arg), frozenset(range(len(phi_arg.incoming))))
    if is_then:
        new_set = frozenset(
            i
            for i in cur_set
            if not (isinstance(inc := phi_arg.incoming[i], Const) and inc.obj is not target)
        )
    else:
        new_set = frozenset(
            i
            for i in cur_set
            if not (isinstance(inc := phi_arg.incoming[i], Const) and inc.obj is target)
        )

    pcands[id(phi_arg)] = new_set
    # Intersect narrowed types across the surviving incoming edges of `phi_arg`.
    surv_envs: list[dict[ta.Any, type]] = []
    for idx in new_set:
        if idx < len(join_b.preds) and join_b.preds[idx] in out_types:
            jp = join_b.preds[idx]
            surv_envs.append(_simple_edge_env(jp, join_b, out_types[jp]))

    if surv_envs:
        if env is out_types[pred]:
            env = dict(env)
        first_s = surv_envs[0]
        for vid, cls in first_s.items():
            if all(se.get(vid) is cls for se in surv_envs[1:]):
                env.setdefault(vid, cls)

    return env, pcands


def _merge_block_transfers(
        transfers: list[tuple[dict[ta.Any, type], dict[int, frozenset[int]]]],
) -> tuple[dict[ta.Any, type], dict[int, frozenset[int]]]:
    if not transfers:
        return {}, {}
    if len(transfers) == 1:
        return dict(transfers[0][0]), dict(transfers[0][1])

    first_env = transfers[0][0]
    env = {
        vid: cls for vid, cls in first_env.items()
        if all(t[0].get(vid) is cls for t in transfers[1:])
    }
    first_pc = transfers[0][1]
    pcands: dict[int, frozenset[int]] = {}
    for pid, cset in first_pc.items():
        if all(pid in t[1] for t in transfers[1:]):
            merged = set(cset)
            for t in transfers[1:]:
                merged |= t[1][pid]
            pcands[pid] = frozenset(merged)
    return env, pcands


def _infer_phi_types(
        b: HirBlock,
        env: dict[ta.Any, type],
        out_types: ta.Mapping[HirBlock, dict[ta.Any, type]],
) -> None:
    for phi in b.phis:
        inc_types: set[type | None] = set()
        for idx, v in enumerate(phi.incoming):
            if v is phi:
                continue
            bv = strip_dup(v)
            vt = getattr(bv, 'type', None)
            if vt is None and isinstance(bv, Const):
                vt = type(bv.obj)

            if vt is None and idx < len(b.preds) and b.preds[idx] in out_types:
                jp = b.preds[idx]
                se = _simple_edge_env(jp, b, out_types[jp])
                vt = se.get(id(v)) or se.get(id(bv))
            elif vt is None and idx < len(b.preds) and b.preds[idx] not in out_types:
                continue

            inc_types.add(vt)

        if len(inc_types) == 1:
            only_t = next(iter(inc_types))
            if only_t is not None and issubclass(type(only_t), type):
                env[id(phi)] = only_t


def compute_flow_types(
        order: list[HirBlock],
        pins_by_id: ta.Mapping[int, object],
        type_by_version: ta.Mapping[int, type] | None = None,
        *,
        matcher: CompiledMatcher[FlowTypeCtx, None] | None = None,
) -> dict[HirBlock, dict[ta.Any, type]]:
    """
    Compute per-block entry narrowed-type maps via forward dataflow over the HIR CFG.
    Handles:
    - `IsTypeVersion(x, cls)` / `IsInstance(x, (cls,))` / `IsInstanceKnown(x, (cls,))` -> `Branch(cond, then, orelse)`
      narrowing `x` (and `strip_dup(x)`) to `cls` ONLY along `then`;
    - Correlated `IsSame(phi, Const(obj))` branches (emitted by polymorphic method dispatch where `passes/guards.py`
      elides the redundant `GuardType` inside the spliced callee body because the phi-selected function proves which
      `IsTypeVersion` arm ran).
    """

    order_set = set(order)
    preds: dict[HirBlock, list[HirBlock]] = {b: [] for b in order}
    phi_def: dict[int, tuple[HirBlock, HirPhi]] = {}
    for b in order:
        for phi in b.phis:
            phi_def[id(phi)] = (b, phi)

        if b.term is not None:
            for s in b.term.successors():
                if s in order_set:
                    preds[s].append(b)

    dispatch = (matcher if matcher is not None else default_flow_type_matcher()).table
    in_types: dict[HirBlock, dict[ta.Any, type]] = {}
    out_types: dict[HirBlock, dict[ta.Any, type]] = {}
    in_phi_cands: dict[HirBlock, dict[int, frozenset[int]]] = {}

    for _pass in range(5):
        changed = False
        for b in order:
            transfers = [
                _correlated_edge_transfer(p, b, out_types, in_phi_cands, phi_def)
                for p in preds[b]
                if p in out_types
            ]
            env, pcands = _merge_block_transfers(transfers)
            _infer_phi_types(b, env, out_types)

            if in_types.get(b) != env or in_phi_cands.get(b) != pcands:
                in_types[b] = env
                in_phi_cands[b] = pcands
                changed = True

            cur = dict(env)
            ft_ctx = FlowTypeCtx(cur=cur, pins_by_id=pins_by_id, type_by_version=type_by_version)
            for op in b.ops:
                fn = dispatch.get(type(op))
                if fn is not None:
                    fn(ft_ctx, op)
                elif op.type is not None and issubclass(type(op.type), type):
                    cur[id(op)] = op.type

            if out_types.get(b) != cur:
                out_types[b] = cur
                changed = True

        if not changed:
            break

    return in_types
