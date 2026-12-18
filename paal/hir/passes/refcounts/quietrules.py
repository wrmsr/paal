"""Compiled per-`Op` backing-owner tracking rules for `mark_quiet_releases`."""
import typing as ta

from ....utils import dataclasses as dc
from ...ir.graphs import Block
from ...ir.ops import AllocInstance
from ...ir.ops import BuildDict
from ...ir.ops import BuildEmptyDict
from ...ir.ops import BuildEmptySet
from ...ir.ops import BuildList
from ...ir.ops import BuildTuple
from ...ir.ops import CallC
from ...ir.ops import CallRecord
from ...ir.ops import Close
from ...ir.ops import DeleteField
from ...ir.ops import DictGet
from ...ir.ops import DictItem
from ...ir.ops import DictPop
from ...ir.ops import Dup
from ...ir.ops import GuardType
from ...ir.ops import Item
from ...ir.ops import ListAppend
from ...ir.ops import LoadField
from ...ir.ops import LoadLocal
from ...ir.ops import LoadStack
from ...ir.ops import LoadTupleItem
from ...ir.ops import MaterializeLocal
from ...ir.ops import Op
from ...ir.ops import ReadGlobal
from ...ir.ops import SetDiscard
from ...ir.ops import SetFuncAttr
from ...ir.ops import StoreDictItem
from ...ir.ops import StoreField
from ...ir.ops import StoreListInt
from ...ir.ops import StoreListSlice
from ...ir.ops import StoreLocal
from ...ir.ops import SwapLocal
from ...ir.ops import TupleItem
from ...ir.ops import TypeOf
from ...ir.ops import UnboxFloat
from ...ir.ops import UnboxInt
from ...ir.ops import UnboxNumber
from ...ir.ops import VirtualTupleIter
from ...ir.optraits import VIRTUAL_REF_ITER_OPS
from ...ir.reps import Rep
from ...ir.values import Phi
from ...ir.values import Value
from ...lifting.tracking import NO_FINALIZER
from ...matching import RuleBuilder
from ...matching import RuleSet
from ...matching import define_matcher
from .common import is_pod_struct
from .common import strip_dup


##


_DUP_OWNED_BACKED_SRCS = frozenset({
    Phi,
    AllocInstance,
    CallRecord,
    BuildTuple,
    BuildList,
    BuildDict,
    BuildEmptyDict,
    BuildEmptySet,
})


def is_any_mut(tag: ta.Any) -> bool:
    return tag == 'any_mut' or (isinstance(tag, tuple) and tag[0] == 'local_mut')


def kill_owner(backed: dict[Value, tuple[ta.Any, Value | None]], dead: Value) -> None:
    dead_base = strip_dup(dead)
    dead_info = backed.pop(dead, None)
    reparent_own: tuple[bool, Value | None, ta.Any] = (False, None, 'any_mut')
    if dead_info is not None:
        dtag, down = dead_info
        if (
            dtag in (
                'tuple',
                'list',
                'dict',
                'global',
                'any_mut',
            ) or
            (
                isinstance(dtag, tuple) and
                dtag[0] in (
                    'field',
                    'local',
                    'local_mut',
                )
            )
        ):
            rtag: ta.Any = (
                ('local_mut', dtag[1])
                if (isinstance(dtag, tuple) and dtag[0] in ('local', 'local_mut')) else
                'any_mut'
            )
            reparent_own = (True, down, rtag)

    stale = [
        k
        for k, (_, own) in backed.items()
        if own is not None and (own is dead or strip_dup(own) is dead_base)
    ]
    for k in stale:
        if reparent_own[0]:
            backed[k] = (reparent_own[2], reparent_own[1])
        else:
            del backed[k]


def kill_local_owners(backed: dict[Value, tuple[ta.Any, Value | None]], idx: int) -> None:
    stale = [
        k
        for k, (tag, own) in backed.items()
        if (
            tag in (('local', idx), ('local_mut', idx)) or
            (isinstance(own, (LoadLocal, MaterializeLocal)) and own.index == idx)
        )
    ]
    for k in stale:
        del backed[k]


@dc.dataclass(slots=True)
class QuietCtx:
    block: Block
    backed: dict[Value, tuple[ta.Any, Value | None]]
    sfields: set[tuple[Value, int]]
    val_in_local: dict[Value, int]
    scalar_no_fin: set[Value]
    for_iter_seq_loads: dict[Value, tuple[str, Block]]
    backed_locals: set[int]
    loop_backed_locals: dict[Block, set[int]]

    def is_scalar(self, v: Value) -> bool:
        return v in self.scalar_no_fin or strip_dup(v) in self.scalar_no_fin


_rb: RuleBuilder[QuietCtx, None] = RuleBuilder(
    name='quiet_release_effects',
    infallible=True,
)


@_rb.on()
def _q_load_stack(ctx: QuietCtx, op: LoadStack) -> None:
    if (fi_info := ctx.for_iter_seq_loads.get(op)) is not None:
        ctx.backed[op] = (fi_info[0], None)


@_rb.on()
def _q_load_field(ctx: QuietCtx, op: LoadField) -> None:
    if op.landing is None and not op.cold_attr and not op.keys_version:
        ctx.backed[op] = (('field', op.offset), op.args[0])
        if ctx.is_scalar(op):
            ctx.sfields.add((strip_dup(op.args[0]), op.offset))


@_rb.on()
def _q_unbox(ctx: QuietCtx, op: UnboxInt | UnboxFloat | UnboxNumber) -> None:
    src_u = strip_dup(op.args[0])
    if (
            isinstance(src_u, LoadField) and
            src_u.landing is None and
            not src_u.cold_attr and
            not src_u.keys_version
    ):
        ctx.sfields.add((strip_dup(src_u.args[0]), src_u.offset))


@_rb.on()
def _q_guard_type(ctx: QuietCtx, op: GuardType) -> None:
    if op.cls not in NO_FINALIZER and not is_pod_struct(op.cls):
        return
    src_g = strip_dup(op.args[0])
    if (
            isinstance(src_g, LoadField) and
            src_g.landing is None and
            not src_g.cold_attr and
            not src_g.keys_version
    ):
        ctx.sfields.add((strip_dup(src_g.args[0]), src_g.offset))


@_rb.on()
def _q_tuple_item(ctx: QuietCtx, op: TupleItem | LoadTupleItem) -> None:
    ctx.backed[op] = ('tuple', op.args[0])


@_rb.on()
def _q_item(ctx: QuietCtx, op: Item) -> None:
    ctx.backed[op] = ('tuple' if op.kind is tuple else 'list', op.args[0])


@_rb.on()
def _q_dict_read(ctx: QuietCtx, op: DictItem | DictGet) -> None:
    ctx.backed[op] = ('dict', op.args[0])


@_rb.on()
def _q_read_global(ctx: QuietCtx, op: ReadGlobal) -> None:
    ctx.backed[op] = ('global', None)


@_rb.on()
def _q_type_of(ctx: QuietCtx, op: TypeOf) -> None:
    ctx.backed[op] = ('any_mut', op.args[0])


@_rb.on()
def _q_dup(ctx: QuietCtx, op: Dup) -> None:
    src = op.args[0]
    if isinstance(src, (LoadLocal, MaterializeLocal)):
        ctx.backed[op] = (('local', src.index), src)
    elif (loc_idx := ctx.val_in_local.get(src)) is not None:
        ctx.backed[op] = (('local', loc_idx), None)
    elif src in ctx.backed:
        ctx.backed[op] = (ctx.backed[src][0], src)
    elif type(src) in _DUP_OWNED_BACKED_SRCS:
        ctx.backed[op] = ('any_mut', src)


@_rb.on()
def _q_close(ctx: QuietCtx, op: Close) -> None:
    kill_owner(ctx.backed, op.args[0])


@_rb.on()
def _q_local_write(ctx: QuietCtx, op: StoreLocal | SwapLocal | MaterializeLocal) -> None:
    kill_local_owners(ctx.backed, op.index)
    stale_vl = [k for k, v_idx in ctx.val_in_local.items() if v_idx == op.index]
    for k in stale_vl:
        del ctx.val_in_local[k]

    if isinstance(op, (StoreLocal, SwapLocal)):
        kill_owner(ctx.backed, op.args[0])
        ctx.val_in_local[op.args[0]] = op.index
        ctx.val_in_local[strip_dup(op.args[0])] = op.index

    if (
            isinstance(op, SwapLocal) and
            (op.index in ctx.backed_locals or op.index in ctx.loop_backed_locals.get(ctx.block, ()))
    ):
        ctx.backed[op] = ('overwritten_backed_local', None)


@_rb.on()
def _q_store_field(ctx: QuietCtx, op: StoreField) -> None:
    if not op.fresh:
        off = op.offset
        stale = [k for k, (tag, _) in ctx.backed.items() if tag == ('field', off) or is_any_mut(tag)]
        for k in stale:
            del ctx.backed[k]
    if op.owned:
        kill_owner(ctx.backed, op.args[1])
    if not op.fresh:
        off = op.offset
        fkey = (strip_dup(op.args[0]), off)
        if op.keeps and op.rep is Rep.REF and (ctx.is_scalar(op.args[1]) or fkey in ctx.sfields):
            ctx.backed[op] = ('overwritten_scalar', None)
        ctx.sfields = {k for k in ctx.sfields if k[1] != off}
        if ctx.is_scalar(op.args[1]):
            ctx.sfields.add(fkey)


@_rb.on()
def _q_delete_field(ctx: QuietCtx, op: DeleteField) -> None:
    stale = [
        k for k, (tag, _) in ctx.backed.items()
        if is_any_mut(tag) or (isinstance(tag, tuple) and tag[0] == 'field')
    ]
    for k in stale:
        del ctx.backed[k]
    ctx.sfields.clear()


@_rb.on()
def _q_store_list_int(ctx: QuietCtx, op: StoreListInt) -> None:
    stale = [k for k, (tag, _) in ctx.backed.items() if tag == 'list' or is_any_mut(tag)]
    for k in stale:
        del ctx.backed[k]
    if op.owned:
        kill_owner(ctx.backed, op.args[2])
    if ctx.is_scalar(op.args[2]):
        ctx.backed[op] = ('overwritten_scalar', None)


@_rb.on()
def _q_store_list_slice(ctx: QuietCtx, op: StoreListSlice) -> None:
    stale = [k for k, (tag, _) in ctx.backed.items() if tag == 'list' or is_any_mut(tag)]
    for k in stale:
        del ctx.backed[k]


@_rb.on()
def _q_store_dict_item(ctx: QuietCtx, op: StoreDictItem) -> None:
    stale = [k for k, (tag, _) in ctx.backed.items() if tag == 'dict' or is_any_mut(tag)]
    for k in stale:
        del ctx.backed[k]
    if op.owned:
        kill_owner(ctx.backed, op.args[2])
    if ctx.is_scalar(op.args[2]):
        ctx.backed[op] = ('overwritten_scalar', None)


@_rb.on()
def _q_set_discard(ctx: QuietCtx, op: SetDiscard) -> None:
    if ctx.is_scalar(op.args[1]):
        ctx.backed[op] = ('overwritten_scalar', None)


@_rb.on()
def _q_dict_pop(ctx: QuietCtx, op: DictPop) -> None:
    stale = [k for k, (tag, _) in ctx.backed.items() if tag == 'dict' or is_any_mut(tag)]
    for k in stale:
        del ctx.backed[k]


@_rb.on()
def _q_call_c(ctx: QuietCtx, op: CallC) -> None:
    stale = [k for k, (tag, _) in ctx.backed.items() if tag in ('list', 'dict') or is_any_mut(tag)]
    for k in stale:
        del ctx.backed[k]


@_rb.on()
def _q_build_composite(ctx: QuietCtx, op: BuildTuple | BuildList | BuildDict) -> None:
    for a, own in zip(op.args, op.owned):
        if own:
            kill_owner(ctx.backed, a)


@_rb.on()
def _q_steal_arg1(ctx: QuietCtx, op: ListAppend | SetFuncAttr) -> None:
    if op.owned:
        kill_owner(ctx.backed, op.args[1])


def _q_virtual_ref_iter(ctx: QuietCtx, op: Op) -> None:
    kill_owner(ctx.backed, op.args[0])


_rb.dispatch(tuple(sorted(VIRTUAL_REF_ITER_OPS, key=lambda c: c.__name__)), _q_virtual_ref_iter)


@_rb.on()
def _q_virtual_tuple_iter(ctx: QuietCtx, op: VirtualTupleIter) -> None:
    for a in op.args:
        kill_owner(ctx.backed, a)


_DEFAULT_QUIET_EFFECT_RULES: RuleSet[QuietCtx, None] = _rb.build()


def default_quiet_effect_rules() -> RuleSet[QuietCtx, None]:
    return _DEFAULT_QUIET_EFFECT_RULES


default_quiet_effect_matcher = define_matcher(default_quiet_effect_rules, module=__name__)
