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
from ..ir.ops import DeleteField
from ..ir.ops import Generic
from ..ir.ops import IsInstance
from ..ir.ops import IsInstanceKnown
from ..ir.ops import IsSubclass
from ..ir.ops import Leaf
from ..ir.ops import LoadField
from ..ir.ops import LoadStack
from ..ir.ops import MakeContainer
from ..ir.ops import MakeGen1
from ..ir.ops import Op
from ..ir.ops import StoreField
from ..ir.optraits import VIRTUAL_NON_RANGE_ITER_OPS
from ..ir.reps import Rep
from ..matching import RuleBuilder
from ..matching import RuleSet
from ..matching import define_matcher


##


FRAMELESS_MAX_ARGS: int = 7

_DISALLOWED_FRAMELESS_OPS: tuple[type[Op], ...] = (
    Call,
    Generic,
    CallEx,
    CallGetter,
    CallMapCtor,
    DeleteField,
    Leaf,
    MakeContainer,
    MakeGen1,
    IsSubclass,
)

_FRAMELESS_BUILTINS: frozenset[str] = frozenset({
    'object_init',
    'weakref_call',
    'len',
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


class FramelessAllowCtx:
    __slots__ = (
        'self_code_addr',
        'self_state_addr',
        'block',
    )

    def __init__(self, self_code_addr: int, self_state_addr: int, block: Block | None) -> None:
        self.self_code_addr = self_code_addr
        self.self_state_addr = self_state_addr
        self.block = block


##


def _fa_disallow(ctx: FramelessAllowCtx, op: Op) -> bool:
    return False


def _fa_load_stack(ctx: FramelessAllowCtx, op: LoadStack) -> bool:
    blk = ctx.block
    if blk is None or len(blk.preds) != 1:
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
    if op.kind in ('any', 'all') and len(op.args) >= 3 and op.args[2].type in (bytes, bytearray):
        return True
    if op.kind == 'bool1' and len(op.args) >= 3 and op.args[2].type in _FRAMELESS_BOOL_TYPES:
        return True
    return op.kind in ('tuple1', 'list1') and len(op.args) >= 3 and op.args[2].type in (tuple, list)


def _fa_isinstance(ctx: FramelessAllowCtx, op: IsInstance | IsInstanceKnown) -> bool:
    # Frameless cannot invoke `paal_isinstance` to populate paal's process-wide `ABC_YES`/`ABC_NO` cache, so a
    # cold ABC cache (vault reload, fresh type, or `ABC.register()`) would otherwise deopt 100% of calls forever.
    return not op.abc_cached


def _fa_call_c(ctx: FramelessAllowCtx, op: CallC) -> bool:
    return op.pure


def _fa_call_record(ctx: FramelessAllowCtx, op: CallRecord) -> bool:
    return op.pure and len(op.args) - 2 <= op.SCRATCH


def _fa_store_field(ctx: FramelessAllowCtx, op: StoreField) -> bool:
    return op.fresh or op.keeps


def _fa_load_field(ctx: FramelessAllowCtx, op: LoadField) -> bool:
    return not op.cold_attr


def _fa_call_known(ctx: FramelessAllowCtx, op: CallKnown) -> bool:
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
    nparams = len(op.args) - 1
    if op.ctor or not (0 <= nparams <= FRAMELESS_MAX_ARGS):
        return False
    return not (
        ctx.self_state_addr and
        op.state_addr != ctx.self_state_addr and
        _rt.state_frameless_status(op.state_addr) != 1
    )


def _frameless_allow_rules() -> RuleSet[FramelessAllowCtx, bool]:
    rb: RuleBuilder[FramelessAllowCtx, bool] = RuleBuilder(name='frameless_op_allowed')
    rb.dispatch(_DISALLOWED_FRAMELESS_OPS, _fa_disallow)
    rb.dispatch(LoadStack, _fa_load_stack)
    rb.dispatch(Compare, _fa_compare)
    rb.dispatch(CallBuiltin, _fa_call_builtin)
    rb.dispatch((IsInstance, IsInstanceKnown), _fa_isinstance)
    rb.dispatch(CallC, _fa_call_c)
    rb.dispatch(CallRecord, _fa_call_record)
    rb.dispatch(StoreField, _fa_store_field)
    rb.dispatch(LoadField, _fa_load_field)
    rb.dispatch(CallKnown, _fa_call_known)
    rb.dispatch(CallBound, _fa_call_bound)
    return rb.build()


default_frameless_allow_matcher = define_matcher(_frameless_allow_rules, module=__name__)
