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
from ...ir.ops import VirtualZipIter
from ...ir.ops import is_raw_int_list_val
from ...ir.ops import viter_owned_ref_args
from ...ir.optraits import VIRTUAL_REF_ITER_OPS
from ...ir.reps import Rep
from ...ir.values import Phi
from ...ir.values import Value
from ...lifting.tracking import NO_FINALIZER
from ...lifting.tracking import type_in
from ...matching import RuleBuilder
from ...matching import RuleSet
from ...matching import define_matcher
from .common import is_pod_struct
from .common import strip_dup_cached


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


@dc.dataclass(slots=True)
@dc.class_options(default_repr_fn='short')
class QuietCtx:
    block: Block
    backed: dict[Value, tuple[ta.Any, Value | None]]
    sfields: set[tuple[Value, int]]
    val_in_local: dict[Value, int]
    scalar_no_fin: set[Value]
    for_iter_seq_loads: dict[Value, tuple[str, Block]]
    backed_locals: set[int]
    loop_backed_locals: dict[Block, set[int]]
    dup_cache: dict[Value, Value] = dc.field(default_factory=dict)

    _by_owner_base: dict[Value, set[Value]] = dc.field(default_factory=dict, init=False)
    _by_tag: dict[ta.Any, set[Value]] = dc.field(default_factory=dict, init=False)
    _by_own_local: dict[int, set[Value]] = dc.field(default_factory=dict, init=False)
    _any_mut_keys: set[Value] = dc.field(default_factory=set, init=False)
    _field_keys: set[Value] = dc.field(default_factory=set, init=False)
    _local_to_vals: dict[int, set[Value]] = dc.field(default_factory=dict, init=False)
    _sfields_by_off: dict[int, set[tuple[Value, int]]] = dc.field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        for k, (tag, own) in self.backed.items():
            self._index_backed(k, tag, own)
        for k, v_idx in self.val_in_local.items():
            self._local_to_vals.setdefault(v_idx, set()).add(k)
        for fkey in self.sfields:
            self._sfields_by_off.setdefault(fkey[1], set()).add(fkey)

    def base(self, v: Value) -> Value:
        return strip_dup_cached(v, self.dup_cache)

    def is_scalar(self, v: Value) -> bool:
        return v in self.scalar_no_fin or self.base(v) in self.scalar_no_fin

    def _index_backed(self, k: Value, tag: ta.Any, own: Value | None) -> None:
        self._by_tag.setdefault(tag, set()).add(k)
        if is_any_mut(tag):
            self._any_mut_keys.add(k)
        if isinstance(tag, tuple) and tag[0] == 'field':
            self._field_keys.add(k)
        if own is not None:
            self._by_owner_base.setdefault(self.base(own), set()).add(k)
            if isinstance(own, (LoadLocal, MaterializeLocal)):
                self._by_own_local.setdefault(own.index, set()).add(k)

    def _unindex_backed(self, k: Value, tag: ta.Any, own: Value | None) -> None:
        if (s := self._by_tag.get(tag)) is not None:
            s.discard(k)
            if not s:
                del self._by_tag[tag]
        if is_any_mut(tag):
            self._any_mut_keys.discard(k)
        if isinstance(tag, tuple) and tag[0] == 'field':
            self._field_keys.discard(k)
        if own is not None:
            ob = self.base(own)
            if (so := self._by_owner_base.get(ob)) is not None:
                so.discard(k)
                if not so:
                    del self._by_owner_base[ob]
            if isinstance(own, (LoadLocal, MaterializeLocal)):
                if (sl := self._by_own_local.get(own.index)) is not None:
                    sl.discard(k)
                    if not sl:
                        del self._by_own_local[own.index]

    def set_backed(self, k: Value, tag: ta.Any, own: Value | None) -> None:
        old = self.backed.get(k)
        if old is not None:
            self._unindex_backed(k, old[0], old[1])
        self.backed[k] = (tag, own)
        self._index_backed(k, tag, own)

    def pop_backed(self, k: Value) -> tuple[ta.Any, Value | None] | None:
        old = self.backed.pop(k, None)
        if old is not None:
            self._unindex_backed(k, old[0], old[1])
        return old

    def clear_all(self) -> None:
        self.backed.clear()
        self.sfields.clear()
        self.val_in_local.clear()
        self._by_owner_base.clear()
        self._by_tag.clear()
        self._by_own_local.clear()
        self._any_mut_keys.clear()
        self._field_keys.clear()
        self._local_to_vals.clear()
        self._sfields_by_off.clear()

    def kill_owner(self, dead: Value) -> None:
        dead_base = self.base(dead)
        dead_info = self.pop_backed(dead)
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

        stale = self._by_owner_base.pop(dead_base, None)
        if not stale:
            return
        for k in stale:
            if k not in self.backed:
                continue
            if reparent_own[0]:
                self.set_backed(k, reparent_own[2], reparent_own[1])
            else:
                self.pop_backed(k)

    def kill_local_owners(self, idx: int) -> None:
        to_kill: set[Value] = set()
        if (s := self._by_tag.get(('local', idx))) is not None:
            to_kill.update(s)
        if (s := self._by_tag.get(('local_mut', idx))) is not None:
            to_kill.update(s)
        if (s := self._by_own_local.get(idx)) is not None:
            to_kill.update(s)
        for k in to_kill:
            self.pop_backed(k)

    def kill_by_tags(self, *tags: ta.Any, any_mut: bool = True, all_fields: bool = False) -> None:
        to_kill: set[Value] = set()
        for t in tags:
            if (s := self._by_tag.get(t)) is not None:
                to_kill.update(s)
        if any_mut and self._any_mut_keys:
            to_kill.update(self._any_mut_keys)
        if all_fields and self._field_keys:
            to_kill.update(self._field_keys)
        for k in to_kill:
            self.pop_backed(k)

    def set_val_in_local(self, v: Value, idx: int) -> None:
        old_idx = self.val_in_local.get(v)
        if old_idx is not None and old_idx != idx:
            if (s := self._local_to_vals.get(old_idx)) is not None:
                s.discard(v)
                if not s:
                    del self._local_to_vals[old_idx]
        self.val_in_local[v] = idx
        self._local_to_vals.setdefault(idx, set()).add(v)

    def kill_val_in_local(self, idx: int) -> None:
        old_vs = self._local_to_vals.pop(idx, None)
        if not old_vs:
            return
        for k in old_vs:
            if self.val_in_local.get(k) == idx:
                del self.val_in_local[k]

    def add_sfield(self, fkey: tuple[Value, int]) -> None:
        self.sfields.add(fkey)
        self._sfields_by_off.setdefault(fkey[1], set()).add(fkey)

    def clear_sfields_off(self, off: int) -> None:
        old_fs = self._sfields_by_off.pop(off, None)
        if old_fs:
            self.sfields.difference_update(old_fs)

    def clear_sfields(self) -> None:
        self.sfields.clear()
        self._sfields_by_off.clear()


_rb: RuleBuilder[QuietCtx, None] = RuleBuilder(
    name='quiet_release_effects',
    infallible=True,
)


@_rb.on()
def _q_load_stack(ctx: QuietCtx, op: LoadStack) -> None:
    if (fi_info := ctx.for_iter_seq_loads.get(op)) is not None:
        ctx.set_backed(op, fi_info[0], None)


@_rb.on()
def _q_load_field(ctx: QuietCtx, op: LoadField) -> None:
    if op.landing is None and not op.cold_attr and not op.keys_version:
        ctx.set_backed(op, ('field', op.offset), op.args[0])
        if ctx.is_scalar(op):
            ctx.add_sfield((ctx.base(op.args[0]), op.offset))


@_rb.on()
def _q_unbox(ctx: QuietCtx, op: UnboxInt | UnboxFloat | UnboxNumber) -> None:
    src_u = ctx.base(op.args[0])
    if (
            isinstance(src_u, LoadField) and
            src_u.landing is None and
            not src_u.cold_attr and
            not src_u.keys_version
    ):
        ctx.add_sfield((ctx.base(src_u.args[0]), src_u.offset))


@_rb.on()
def _q_guard_type(ctx: QuietCtx, op: GuardType) -> None:
    if not type_in(op.cls, NO_FINALIZER) and not is_pod_struct(op.cls):
        return
    src_g = ctx.base(op.args[0])
    if (
            isinstance(src_g, LoadField) and
            src_g.landing is None and
            not src_g.cold_attr and
            not src_g.keys_version
    ):
        ctx.add_sfield((ctx.base(src_g.args[0]), src_g.offset))


@_rb.on()
def _q_tuple_item(ctx: QuietCtx, op: TupleItem | LoadTupleItem) -> None:
    ctx.set_backed(op, 'tuple', op.args[0])


@_rb.on()
def _q_item(ctx: QuietCtx, op: Item) -> None:
    ctx.set_backed(op, 'tuple' if op.kind is tuple else 'list', op.args[0])


@_rb.on()
def _q_dict_read(ctx: QuietCtx, op: DictItem | DictGet) -> None:
    ctx.set_backed(op, 'dict', op.args[0])


@_rb.on()
def _q_read_global(ctx: QuietCtx, op: ReadGlobal) -> None:
    ctx.set_backed(op, 'global', None)


@_rb.on()
def _q_type_of(ctx: QuietCtx, op: TypeOf) -> None:
    ctx.set_backed(op, 'any_mut', op.args[0])


@_rb.on()
def _q_dup(ctx: QuietCtx, op: Dup) -> None:
    src = op.args[0]
    if isinstance(src, (LoadLocal, MaterializeLocal)):
        ctx.set_backed(op, ('local', src.index), src)
    elif (loc_idx := ctx.val_in_local.get(src)) is not None:
        ctx.set_backed(op, ('local', loc_idx), None)
    elif src in ctx.backed:
        ctx.set_backed(op, ctx.backed[src][0], src)
    elif type(src) in _DUP_OWNED_BACKED_SRCS:
        ctx.set_backed(op, 'any_mut', src)


@_rb.on()
def _q_close(ctx: QuietCtx, op: Close) -> None:
    ctx.kill_owner(op.args[0])


@_rb.on()
def _q_local_write(ctx: QuietCtx, op: StoreLocal | SwapLocal | MaterializeLocal) -> None:
    ctx.kill_local_owners(op.index)
    ctx.kill_val_in_local(op.index)

    if isinstance(op, (StoreLocal, SwapLocal)):
        ctx.kill_owner(op.args[0])
        ctx.set_val_in_local(op.args[0], op.index)
        ctx.set_val_in_local(ctx.base(op.args[0]), op.index)

    if (
            isinstance(op, SwapLocal) and
            (op.index in ctx.backed_locals or op.index in ctx.loop_backed_locals.get(ctx.block, ()))
    ):
        ctx.set_backed(op, 'overwritten_backed_local', None)


@_rb.on()
def _q_store_field(ctx: QuietCtx, op: StoreField) -> None:
    if not op.fresh:
        ctx.kill_by_tags(('field', op.offset))
    if op.owned:
        ctx.kill_owner(op.args[1])
    if not op.fresh:
        off = op.offset
        fkey = (ctx.base(op.args[0]), off)
        if op.keeps and op.rep is Rep.REF and (ctx.is_scalar(op.args[1]) or fkey in ctx.sfields):
            ctx.set_backed(op, 'overwritten_scalar', None)
        ctx.clear_sfields_off(off)
        if ctx.is_scalar(op.args[1]):
            ctx.add_sfield(fkey)


@_rb.on()
def _q_delete_field(ctx: QuietCtx, op: DeleteField) -> None:
    ctx.kill_by_tags(all_fields=True)
    ctx.clear_sfields()


@_rb.on()
def _q_store_list_int(ctx: QuietCtx, op: StoreListInt) -> None:
    ctx.kill_by_tags('list')
    if op.owned:
        ctx.kill_owner(op.args[2])
    if ctx.is_scalar(op.args[2]):
        ctx.set_backed(op, 'overwritten_scalar', None)


@_rb.on()
def _q_store_list_slice(ctx: QuietCtx, op: StoreListSlice) -> None:
    ctx.kill_by_tags('list')


@_rb.on()
def _q_store_dict_item(ctx: QuietCtx, op: StoreDictItem) -> None:
    ctx.kill_by_tags('dict')
    if op.owned:
        ctx.kill_owner(op.args[2])
    if ctx.is_scalar(op.args[2]):
        ctx.set_backed(op, 'overwritten_scalar', None)


@_rb.on()
def _q_set_discard(ctx: QuietCtx, op: SetDiscard) -> None:
    if ctx.is_scalar(op.args[1]):
        ctx.set_backed(op, 'overwritten_scalar', None)


@_rb.on()
def _q_dict_pop(ctx: QuietCtx, op: DictPop) -> None:
    ctx.kill_by_tags('dict')


@_rb.on()
def _q_call_c(ctx: QuietCtx, op: CallC) -> None:
    ctx.kill_by_tags('list', 'dict')


@_rb.on()
def _q_build_composite(ctx: QuietCtx, op: BuildTuple | BuildList | BuildDict) -> None:
    for a, own in zip(op.args, op.owned):
        if own:
            ctx.kill_owner(a)


@_rb.on()
def _q_steal_arg1(ctx: QuietCtx, op: ListAppend | SetFuncAttr) -> None:
    if op.owned:
        ctx.kill_owner(op.args[1])


def _q_virtual_ref_iter(ctx: QuietCtx, op: Op) -> None:
    if not is_raw_int_list_val(op.args[0]):
        ctx.kill_owner(op.args[0])


_rb.dispatch(tuple(sorted(VIRTUAL_REF_ITER_OPS, key=lambda c: c.__name__)), _q_virtual_ref_iter)


@_rb.on()
def _q_virtual_tuple_iter(ctx: QuietCtx, op: VirtualTupleIter | VirtualZipIter) -> None:
    for a in viter_owned_ref_args(op):
        ctx.kill_owner(a)


_DEFAULT_QUIET_EFFECT_RULES: RuleSet[QuietCtx, None] = _rb.build()


def default_quiet_effect_rules() -> RuleSet[QuietCtx, None]:
    return _DEFAULT_QUIET_EFFECT_RULES


default_quiet_effect_matcher = define_matcher(default_quiet_effect_rules, module=__name__)
