"""Compiled per-`Op` immutable guard, unbox, and key-type elimination rules for `EliminateGuards`."""
import sys
import typing as ta

from ...utils import dataclasses as dc
from ..ir.graphs import Graph
from ..ir.ops import CallLruCache
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import Contains
from ..ir.ops import DictGet
from ..ir.ops import DictItem
from ..ir.ops import DictLookupTuple2
from ..ir.ops import DictPop
from ..ir.ops import Dup
from ..ir.ops import GuardIs
from ..ir.ops import GuardNonNull
from ..ir.ops import GuardType
from ..ir.ops import IsTypeVersion
from ..ir.ops import Op
from ..ir.ops import Ord
from ..ir.ops import SetAdd
from ..ir.ops import SetDiscard
from ..ir.ops import StoreDictItem
from ..ir.ops import TypeOf
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import UnboxIntIndex
from ..ir.ops import UnboxNumber
from ..ir.optraits import DEFINITELY_NON_NULL_OPS
from ..ir.reps import Rep
from ..ir.values import Value
from ..lifting.tracking import IMMUTABLE_TYPES
from ..lifting.tracking import type_in
from ..matching import RuleBuilder
from ..matching import RuleSet
from ..matching import define_matcher


##


_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda _o: False)


_TUPLE2_KEY_TYPES: frozenset[type] = frozenset((
    str,
    int,
    bytes,
    bool,
    type(None),
))


def strip_dup(v: Value) -> Value:
    while isinstance(v, Dup):
        v = v.args[0]
    return v


@dc.dataclass(slots=True)
class ImmGuardCtx:
    graph: Graph = dc.field() | dc.field_options(repr_fn='short')
    seen_is: set[tuple[Value, int]] = dc.field() | dc.field_options(repr_fn='short')
    seen_imm_cls: dict[Value, type] = dc.field() | dc.field_options(repr_fn='short')
    seen_unbox: dict[tuple[type, Value], Op] = dc.field() | dc.field_options(repr_fn='short')
    seen_nonnull: set[Value] = dc.field() | dc.field_options(repr_fn='short')
    repl: dict[Value, Value] = dc.field() | dc.field_options(repr_fn='short')
    added_is: list[tuple[Value, int]] = dc.field() | dc.field_options(repr_fn='short')
    added_imm: list[Value] = dc.field() | dc.field_options(repr_fn='short')
    added_unbox: list[tuple[type, Value]] = dc.field() | dc.field_options(repr_fn='short')
    added_nn: list[Value] = dc.field() | dc.field_options(repr_fn='short')
    kept: list[Op] = dc.field() | dc.field_options(repr_fn='short')
    changed: bool = False


_rb: RuleBuilder[ImmGuardCtx, bool] = RuleBuilder(
    name='eliminate_immutable_guards',
    infallible=True,
)


@_rb.on()
def _g_guard_non_null(ctx: ImmGuardCtx, op: GuardNonNull) -> bool:
    arg = strip_dup(op.args[0])
    if arg in ctx.seen_nonnull or type(arg) in DEFINITELY_NON_NULL_OPS:
        ctx.changed = True
        return True
    ctx.seen_nonnull.add(arg)
    ctx.added_nn.append(arg)
    return False


@_rb.on()
def _g_guard_is(ctx: ImmGuardCtx, op: GuardIs) -> bool:
    k = (strip_dup(op.args[0]), id(op.obj))
    if k in ctx.seen_is:
        ctx.changed = True
        return True
    ctx.seen_is.add(k)
    ctx.added_is.append(k)
    return False


@_rb.on()
def _g_guard_type(ctx: ImmGuardCtx, op: GuardType) -> bool:
    if not type_in(op.cls, IMMUTABLE_TYPES):
        return False
    arg = strip_dup(op.args[0])
    if arg.type is op.cls or op.args[0].type is op.cls or ctx.seen_imm_cls.get(arg) is op.cls:
        ctx.changed = True
        return True
    if arg not in ctx.seen_imm_cls:
        ctx.seen_imm_cls[arg] = op.cls
        ctx.added_imm.append(arg)
    return False


@_rb.on()
def _g_is_type_version(ctx: ImmGuardCtx, op: IsTypeVersion) -> bool:
    arg = strip_dup(op.args[0])
    known_cls = arg.type if type_in(arg.type, IMMUTABLE_TYPES) else ctx.seen_imm_cls.get(arg)
    if known_cls is not None:
        folded = ta.cast(Op, ctx.graph.add(ConstBool(value=(known_cls is op.cls))))
        ctx.kept.append(folded)
        ctx.repl[op] = folded
        ctx.changed = True
        return True
    return False


@_rb.on()
def _g_type_of(ctx: ImmGuardCtx, op: TypeOf) -> bool:
    arg = strip_dup(op.args[0])
    known_cls = arg.type if type_in(arg.type, IMMUTABLE_TYPES) else ctx.seen_imm_cls.get(arg)
    if known_cls is not None and _is_immortal(known_cls):
        ctx.graph.pins.append(known_cls)
        folded = ta.cast(Op, ctx.graph.add(Const(obj=known_cls, type=type)))
        ctx.kept.append(folded)
        ctx.repl[op] = folded
        ctx.changed = True
        return True
    return False


@_rb.on()
def _g_unbox_int_index(ctx: ImmGuardCtx, op: UnboxIntIndex) -> bool:
    arg = strip_dup(op.args[0])
    if (op.cls is None or op.cls is int) and (prev := ctx.seen_unbox.get((UnboxInt, arg))) is not None:
        ctx.repl[op] = prev
        ctx.changed = True
        return True
    if op.cls is int and arg not in ctx.seen_imm_cls:
        ctx.seen_imm_cls[arg] = int
        ctx.added_imm.append(arg)
    return False


@_rb.on()
def _g_unbox_scalar(ctx: ImmGuardCtx, op: UnboxInt | UnboxFloat | UnboxNumber) -> bool:
    arg = strip_dup(op.args[0])
    if isinstance(op, UnboxInt) and arg not in ctx.seen_imm_cls:
        ctx.seen_imm_cls[arg] = int
        ctx.added_imm.append(arg)
    if not getattr(op, 'maybe_null', False):
        uk = (type(op), arg)
        prev = ctx.seen_unbox.get(uk)
        if prev is not None:
            ctx.repl[op] = prev
            ctx.changed = True
            return True
        ctx.seen_unbox[uk] = op
        ctx.added_unbox.append(uk)
    return False


@_rb.on()
def _g_keyed_container_op(
        ctx: ImmGuardCtx,
        op: DictItem | DictGet | DictPop | StoreDictItem | SetAdd | SetDiscard,
) -> bool:
    if op.key_type is None and op.args[1].rep is Rep.REF:
        karg = strip_dup(op.args[1])
        kt = karg.type if (karg.type is str or karg.type is int) else ctx.seen_imm_cls.get(karg)
        if kt is str or kt is int:
            op.key_type = kt
    return False


@_rb.on()
def _g_contains(ctx: ImmGuardCtx, op: Contains) -> bool:
    if type_in(op.kind, (dict, frozendict, set, frozenset)) and op.key_type is None:
        karg = strip_dup(op.args[0])
        kt = karg.type if (karg.type is str or karg.type is int) else ctx.seen_imm_cls.get(karg)
        if kt is str or kt is int:
            op.key_type = kt
    return False


@_rb.on()
def _g_ord(ctx: ImmGuardCtx, op: Ord) -> bool:
    if op.kind is None:
        oarg = strip_dup(op.args[0])
        ot = oarg.type if (oarg.type is str or oarg.type is bytes) else ctx.seen_imm_cls.get(oarg)
        if ot is str or ot is bytes:
            op.kind = ot
    return False


@_rb.on()
def _g_dict_lookup_tuple2(ctx: ImmGuardCtx, op: DictLookupTuple2) -> bool:
    if op.k0_cls is None:
        a0 = strip_dup(op.args[1])
        t0 = a0.type if type_in(a0.type, _TUPLE2_KEY_TYPES) else ctx.seen_imm_cls.get(a0)
        if type_in(t0, _TUPLE2_KEY_TYPES):
            op.k0_cls = t0
    if op.k1_cls is None:
        a1 = strip_dup(op.args[2])
        t1 = a1.type if type_in(a1.type, _TUPLE2_KEY_TYPES) else ctx.seen_imm_cls.get(a1)
        if type_in(t1, _TUPLE2_KEY_TYPES):
            op.k1_cls = t1
    return False


@_rb.on()
def _g_call_lru_cache(ctx: ImmGuardCtx, op: CallLruCache) -> bool:
    if op.key_cls is None:
        karg = strip_dup(op.args[2])
        kt = karg.type if (karg.type is str or karg.type is int) else ctx.seen_imm_cls.get(karg)
        if kt is str or kt is int:
            op.key_cls = kt
    return False


_DEFAULT_IMM_GUARD_RULES: RuleSet[ImmGuardCtx, bool] = _rb.build()


def default_imm_guard_rules() -> RuleSet[ImmGuardCtx, bool]:
    return _DEFAULT_IMM_GUARD_RULES


default_imm_guard_matcher = define_matcher(default_imm_guard_rules, module=__name__)
