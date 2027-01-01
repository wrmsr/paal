"""Compiled `Op`-eligibility predicate rules for `is_frameless_op_allowed`."""
import array

from ... import _rt
from ..ir.graphs import Block
from ..ir.graphs import ForIter
from ..ir.ops import Call
from ..ir.ops import CallBound
from ..ir.ops import CallBuiltin
from ..ir.ops import CallC
from ..ir.ops import CallEx
from ..ir.ops import CallGetter
from ..ir.ops import CallKnown
from ..ir.ops import CallMapCtor
from ..ir.ops import CallRecord
from ..ir.ops import Compare
from ..ir.ops import Const
from ..ir.ops import DeleteField
from ..ir.ops import Generic
from ..ir.ops import GetAttrDefault
from ..ir.ops import IsInstance
from ..ir.ops import IsInstanceKnown
from ..ir.ops import IsSubclass
from ..ir.ops import Leaf
from ..ir.ops import LoadField
from ..ir.ops import LoadStack
from ..ir.ops import MakeContainer
from ..ir.ops import MakeGen1
from ..ir.ops import Null
from ..ir.ops import ObjectGetAttr
from ..ir.ops import Op
from ..ir.ops import StoreField
from ..ir.optraits import VIRTUAL_NON_RANGE_ITER_OPS
from ..ir.reps import Rep
from ..lifting.tracking import type_in
from ..matching import RuleBuilder
from ..matching import RuleSet
from ..matching import define_matcher


##


FRAMELESS_MAX_ARGS: int = 7

_DISALLOWED_FRAMELESS_OPS: tuple[type[Op], ...] = (
    CallEx,
    CallMapCtor,
    DeleteField,
    MakeContainer,
    MakeGen1,
)

_FRAMELESS_BUILTINS: frozenset[str] = frozenset({
    'object_init',
    'weakref_call',
    'list_clear',
})

_FRAMELESS_BOOL_TYPES: tuple[type, ...] = (
    bool,
    int,
    float,
    str,
    bytes,
    bytearray,
    array.array,
    list,
    tuple,
    dict,
    frozendict,
    set,
    frozenset,
    type(None),
)

_FRAMELESS_SEQ_TYPES: tuple[type, ...] = (
    tuple,
    list,
    str,
    bytes,
    bytearray,
    range,
    set,
    frozenset,
    dict,
    frozendict,
    type({}.keys()),
    type({}.values()),
    type({}.items()),
    type(iter(range(0))),
)

_FRAMELESS_SET_TYPES: tuple[type, ...] = (
    set,
    frozenset,
    str,
    bytes,
    bytearray,
    range,
    tuple,
    list,
)


class FramelessAllowCtx:
    __slots__ = (
        'self_code_addr',
        'self_state_addr',
        'block',
        'despecialized',
    )

    def __init__(
            self,
            self_code_addr: int,
            self_state_addr: int,
            block: Block | None,
            despecialized: frozenset[int] = frozenset(),
    ) -> None:
        self.self_code_addr = self_code_addr
        self.self_state_addr = self_state_addr
        self.block = block
        self.despecialized = despecialized


##


def _fa_disallow(ctx: FramelessAllowCtx, op: Op) -> bool:
    return False


def _is_fl_generic_load_attr(op: Op, despecialized: frozenset[int]) -> bool:
    return (
        isinstance(op, Generic) and
        op.frameless_ok and
        op.instr.opinfo.name == 'LOAD_ATTR' and
        (op.instr.oparg & 1) == 0 and
        op.state is not None and
        op.state.callee is None and
        len(op.state.stack) >= 1 and
        op.instr.offset not in despecialized
    )


def _fa_generic(ctx: FramelessAllowCtx, op: Generic) -> bool:
    blk = ctx.block
    st = op.state
    if blk is None or st is None or not _is_fl_generic_load_attr(op, ctx.despecialized):
        return False
    ops = blk.ops
    for i, item in enumerate(ops):
        if item is op:
            if i + 1 >= len(ops):
                return False
            nxt = ops[i + 1]
            return isinstance(nxt, LoadStack) and nxt.depth == len(st.stack) - 1
    return False


def _fa_load_stack(ctx: FramelessAllowCtx, op: LoadStack) -> bool:
    blk = ctx.block
    if blk is None:
        return False
    ops = blk.ops
    for i, item in enumerate(ops):
        if item is op:
            if i > 0 and _is_fl_generic_load_attr(ops[i - 1], ctx.despecialized):
                prev_st = ops[i - 1].state
                if prev_st is not None and op.depth == len(prev_st.stack) - 1:
                    return True
            break

    if len(blk.preds) != 1:
        return False
    term = blk.preds[0].term
    return (
        isinstance(term, ForIter) and
        term.body is blk and
        term.state.callee is None and
        len(term.state.stack) >= 2 and
        type(term.state.stack[-2].value) in VIRTUAL_NON_RANGE_ITER_OPS and
        op.depth == term.instr.stack_depth
    )


def _fa_leaf(ctx: FramelessAllowCtx, op: Leaf) -> bool:
    return (
        op.instr.opinfo.name == 'TO_BOOL' and
        not op.observed and
        op.state is not None and
        len(op.args) == 1 and
        op.instr.offset not in ctx.despecialized
    )


def _fa_call(ctx: FramelessAllowCtx, op: Call) -> bool:
    return (
        type(op) is Call and
        op.python_call and
        not op.kw and
        not op.vectorcall and
        not op.observed and
        op.state is not None and
        op.state.callee is None and
        len(op.args) >= 2 and
        isinstance(op.args[1], Null) and
        0 <= op.instr.oparg <= FRAMELESS_MAX_ARGS and
        op.instr.offset not in ctx.despecialized
    )


def _fa_compare(ctx: FramelessAllowCtx, op: Compare) -> bool:
    return (
        op.identity_side in (0, 1) and
        op.as_bool and
        op.op in (2, 3) and
        op.rep is Rep.BOOL and
        not op.observed and
        op.state is not None and
        op.state.callee is None
    )


def _fa_call_builtin(ctx: FramelessAllowCtx, op: CallBuiltin) -> bool:
    if not (op.sure and not op.observed):
        return False
    if op.kind in _FRAMELESS_BUILTINS:
        return True
    if op.kind == 'len':
        return op.instr.offset not in ctx.despecialized
    if op.kind in ('any', 'all') and len(op.args) >= 3 and (op.args[2].type is bytes or op.args[2].type is bytearray):
        return True
    if op.kind == 'bool1' and len(op.args) >= 3:
        if type_in(op.args[2].type, _FRAMELESS_BOOL_TYPES):
            return True
        return op.instr.offset not in ctx.despecialized
    if op.kind in ('tuple1', 'list1') and len(op.args) >= 3:
        arg_t = op.args[2].type
        if type_in(arg_t, _FRAMELESS_SEQ_TYPES):
            return True
        return arg_t is None and op.instr.offset not in ctx.despecialized
    if op.kind == 'set1' and len(op.args) >= 3:
        arg_t = op.args[2].type
        if type_in(arg_t, _FRAMELESS_SET_TYPES):
            return op.instr.offset not in ctx.despecialized
        return arg_t is None and op.instr.offset not in ctx.despecialized
    return False


def _fa_isinstance(ctx: FramelessAllowCtx, op: IsInstance | IsInstanceKnown) -> bool:
    # Frameless cannot invoke `ll_isinstance` to populate paal's process-wide `ABC_YES`/`ABC_NO` cache, so a
    # cold ABC cache (vault reload, fresh type, or `ABC.register()`) would otherwise deopt 100% of calls forever.
    return not op.abc_cached


def _fa_issubclass(ctx: FramelessAllowCtx, op: IsSubclass) -> bool:
    if len(op.args) != 2 or not isinstance(op.args[1], Const):
        return False
    cls = op.args[1].obj
    return isinstance(cls, type) and not hasattr(cls, '_abc_impl')


def _fa_call_c(ctx: FramelessAllowCtx, op: CallC) -> bool:
    return op.pure


def _fa_call_record(ctx: FramelessAllowCtx, op: CallRecord) -> bool:
    return op.pure and len(op.args) - 2 <= op.SCRATCH


def _fa_store_field(ctx: FramelessAllowCtx, op: StoreField) -> bool:
    return op.fresh or op.keeps


def _fa_load_field(ctx: FramelessAllowCtx, op: LoadField) -> bool:
    return not op.cold_attr


def _fa_site_getattr(ctx: FramelessAllowCtx, op: ObjectGetAttr | GetAttrDefault) -> bool:
    return (
        not op.observed and
        op.state is not None and
        op.state.callee is None and
        op.instr.offset not in ctx.despecialized
    )


def is_despecialized_call(op: CallKnown, despecialized: frozenset[int]) -> bool:
    # Offsets in a splice belong to a different code object.
    return op.instr.offset in despecialized and op.state is not None and op.state.callee is None


def _fa_call_known(ctx: FramelessAllowCtx, op: CallKnown) -> bool:
    # A constant function can still be CallKnown after a storm. Its current frameless entry can disappear
    # (e.g. both ends of the call are being recompiled together). Only a framed caller can fall back to
    # hir_call_known without exiting at the very same CALL.
    if is_despecialized_call(op, ctx.despecialized):
        return False

    total = op.instr.oparg + (1 if op.has_self else 0)
    if op.await_coro:
        if not (op.exact and op.self_known and 0 <= total <= FRAMELESS_MAX_ARGS):
            return False
        return not (
            ctx.self_code_addr and
            op.code_addr != ctx.self_code_addr and
            _rt.state_frameless_status(op.state_addr) != 1
        )

    if not (op.exact and not op.is_generator and op.self_known and 0 <= total <= FRAMELESS_MAX_ARGS):
        return False
    return not (
        ctx.self_code_addr and
        op.code_addr != ctx.self_code_addr and
        _rt.state_frameless_status(op.state_addr) != 1
    )


def _fa_call_bound(ctx: FramelessAllowCtx, op: CallBound) -> bool:
    if op.is_generator:
        return False
    nparams = len(op.args) - 1
    if not (0 <= nparams <= FRAMELESS_MAX_ARGS):
        return False
    return not (
        ctx.self_state_addr and
        op.state_addr != ctx.self_state_addr and
        _rt.state_frameless_status(op.state_addr) != 1
    )


def _fa_call_getter(ctx: FramelessAllowCtx, op: CallGetter) -> bool:
    if op.observed or op.code_addr == 0 or (op.state is not None and op.state.callee is not None):
        return False
    if op.instr.offset in ctx.despecialized:
        return False
    if not (1 <= len(op.args) <= FRAMELESS_MAX_ARGS):
        return False
    return not (
        ctx.self_state_addr and
        op.state_addr != ctx.self_state_addr and
        _rt.state_frameless_status(op.state_addr) != 1
    )


def _frameless_allow_rules() -> RuleSet[FramelessAllowCtx, bool]:
    rb: RuleBuilder[FramelessAllowCtx, bool] = RuleBuilder(name='frameless_op_allowed')
    rb.dispatch(_DISALLOWED_FRAMELESS_OPS, _fa_disallow)
    rb.dispatch(Generic, _fa_generic)
    rb.dispatch(LoadStack, _fa_load_stack)
    rb.dispatch(Leaf, _fa_leaf)
    rb.dispatch(Call, _fa_call)
    rb.dispatch(Compare, _fa_compare)
    rb.dispatch(CallBuiltin, _fa_call_builtin)
    rb.dispatch((IsInstance, IsInstanceKnown), _fa_isinstance)
    rb.dispatch(IsSubclass, _fa_issubclass)
    rb.dispatch(CallC, _fa_call_c)
    rb.dispatch(CallRecord, _fa_call_record)
    rb.dispatch(StoreField, _fa_store_field)
    rb.dispatch(LoadField, _fa_load_field)
    rb.dispatch((ObjectGetAttr, GetAttrDefault), _fa_site_getattr)
    rb.dispatch(CallKnown, _fa_call_known)
    rb.dispatch(CallBound, _fa_call_bound)
    rb.dispatch(CallGetter, _fa_call_getter)
    return rb.build()


default_frameless_allow_matcher = define_matcher(_frameless_allow_rules, module=__name__)
