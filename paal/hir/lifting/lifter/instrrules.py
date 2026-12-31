"""Compiled opcode-name keyed dispatch rules for `Lifter.lift_instr`."""
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ...ir.ops import Const
from ...ir.ops import CopyFreeVars
from ...ir.ops import Null
from ...matching import RuleBuilder
from ...matching import RuleSet
from ...matching import define_matcher
from ..capabilities.constants import _COMMON_CONSTANTS
from ..capabilities.constants import _LIST_TO_TUPLE
from ..tracking import Entry


if ta.TYPE_CHECKING:
    from .dispatch import InstrRuleCtx


##


_rb: RuleBuilder[InstrRuleCtx, None] = RuleBuilder(
    name='lifter_instr',
    dispatch_by=('opinfo', 'name'),
    infallible=True,
)


@_rb.on_key('LOAD_FAST_BORROW')
def _r_load_fast_borrow(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    lf.locals.load_fast(instr.oparg, borrow=True, instr=instr)


@_rb.on_key('LOAD_FAST')
def _r_load_fast(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    lf.locals.load_fast(instr.oparg, borrow=False, instr=instr)


@_rb.on_key('LOAD_FAST_CHECK')
def _r_load_fast_check(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    lf.locals.load_fast_check(instr.oparg, instr)


@_rb.on_key('LOAD_FAST_BORROW_LOAD_FAST_BORROW')
def _r_load_fast_borrow_pair(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    arg = instr.oparg
    lf.effects.guard_cached_locals(instr, arg >> 4, arg & 15)
    lf.locals.load_fast(arg >> 4, borrow=True, instr=instr, guard=False)
    lf.locals.load_fast(arg & 15, borrow=True, instr=instr, guard=False)


@_rb.on_key('LOAD_FAST_LOAD_FAST')
def _r_load_fast_pair(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    arg = instr.oparg
    lf.effects.guard_cached_locals(instr, arg >> 4, arg & 15)
    lf.locals.load_fast(arg >> 4, borrow=False, instr=instr, guard=False)
    lf.locals.load_fast(arg & 15, borrow=False, instr=instr, guard=False)


@_rb.on_key('LOAD_FAST_AND_CLEAR')
def _r_load_fast_and_clear(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.locals.load_fast_and_clear(instr.oparg, instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('DELETE_FAST')
def _r_delete_fast(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.locals.delete_fast_in_body(instr.oparg, instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('POP_EXCEPT')
def _r_pop_except(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.locals.pop_except(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('DICT_MERGE', attrs={'oparg': 1})
def _r_dict_merge(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.containers.dict_merge(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('STORE_FAST')
def _r_store_fast(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    lf.effects.release(instr, [lf.locals.store_fast(instr.oparg, instr=instr)])


@_rb.on_key('STORE_FAST_STORE_FAST')
def _r_store_fast_store_fast(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    lf.locals.store_fast_store_fast(instr)


@_rb.on_key('STORE_FAST_LOAD_FAST')
def _r_store_fast_load_fast(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    lf.locals.store_fast_load_fast(instr)


@_rb.on_key('LOAD_CONST')
def _r_load_const(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    obj = lf.scopes.code.co_consts[instr.oparg]
    lf.frames.state.stack.append(Entry(lf.graph.emit(Const(obj=obj, type=type(obj)))))


@_rb.on_key('LOAD_SMALL_INT')
def _r_load_small_int(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    lf.frames.state.stack.append(Entry(lf.graph.emit(Const(obj=instr.oparg, type=int))))


@_rb.on_key('LOAD_COMMON_CONSTANT')
def _r_load_common_constant(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    obj = _COMMON_CONSTANTS[instr.oparg]
    lf.frames.state.stack.append(Entry(lf.graph.emit(Const(obj=obj, type=type(obj)))))


@_rb.on_key('PUSH_NULL')
def _r_push_null(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    lf.frames.state.stack.append(Entry(lf.graph.emit(Null())))


@_rb.on_key('COPY_FREE_VARS')
def _r_copy_free_vars(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if lf.scopes.inline is None and instr.oparg > 0:
        lf.graph.emit(CopyFreeVars(count=instr.oparg, base=lf.policy.nlocalsplus - instr.oparg))


@_rb.on_key('BUILD_TUPLE')
def _r_build_tuple(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.containers.build_tuple(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('BUILD_LIST')
def _r_build_list(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.containers.build_list(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('BUILD_MAP')
def _r_build_map(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.containers.build_map(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('BUILD_SET')
def _r_build_set(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.containers.build_set(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('BUILD_STRING')
def _r_build_string(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.containers.build_string(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('BUILD_SLICE')
def _r_build_slice(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.containers.build_slice(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('UNPACK_SEQUENCE')
def _r_unpack_sequence(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.builtins.unpack_sequence(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('LIST_APPEND')
def _r_list_append(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.builtins.list_append(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('LIST_EXTEND')
def _r_list_extend(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.builtins.list_extend(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('POP_TOP', 'END_FOR')
def _r_pop_top(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    lf.effects.pop_top(instr)


@_rb.on_key('POP_ITER')
def _r_pop_iter(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    # 3.15 POP_ITER (iter, index_or_null -- ): index_or_null is a tagged int or NULL (no refcount).
    lf.frames.state.stack.pop()
    lf.effects.pop_top(instr)


@_rb.on_key('COPY')
def _r_copy(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    lf.containers.copy_slot(instr)


@_rb.on_key('SWAP')
def _r_swap(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    st = lf.frames.state
    arg = instr.oparg
    st.stack[-1], st.stack[-arg] = st.stack[-arg], st.stack[-1]


@_rb.on_key('LOAD_SUPER_ATTR')
def _r_load_super_attr(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.attributes.load_super(instr, lf.lift_instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('LOAD_SPECIAL')
def _r_load_special(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.attributes.load_special(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('LOAD_ATTR')
def _r_load_attr(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not (lf.attributes.own_value(instr) or lf.attributes.load(instr, lf.lift_instr)):
        lf.leaves.as_itself(instr)


@_rb.on_key('STORE_ATTR')
def _r_store_attr(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.attributes.store(instr, lf.lift_instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('DELETE_ATTR')
def _r_delete_attr(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.attributes.delete(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('STORE_SUBSCR')
def _r_store_subscr(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.builtins.store_subscript(instr, lf.lift_instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('LOAD_DEREF')
def _r_load_deref(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.locals.load_deref(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('STORE_DEREF')
def _r_store_deref(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.locals.store_deref(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('LOAD_GLOBAL')
def _r_load_global(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not (lf.containers.load_global(instr) or lf.locals.body_global(instr)):
        lf.leaves.as_itself(instr)


@_rb.on_key('CALL')
def _r_call(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not (
            lf.calls.builtin(instr, lf.lift_instr) or
            lf.inliner.call(instr, lf.lift_instr) or
            lf.inliner.call_polymorphic(instr, lf.lift_instr) or
            lf.calls.call(instr, lf.lift_instr)
    ):
        lf.leaves.as_itself(instr)


@_rb.on_key('CALL_KW')
def _r_call_kw(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not (
            lf.inliner.call_kw(instr, lf.lift_instr) or
            lf.inliner.call_polymorphic(instr, lf.lift_instr, kw=True) or
            lf.calls.call_kw(instr)
    ):
        lf.leaves.as_itself(instr)


@_rb.on_key('CALL_FUNCTION_EX')
def _r_call_function_ex(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.inliner.call_ex(instr, lf.lift_instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('BINARY_OP')
def _r_binary_op(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    lf.arith.binary_op(instr, lf.lift_instr)


@_rb.on_key('BINARY_SLICE')
def _r_binary_slice(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.arith.binary_slice(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('STORE_SLICE')
def _r_store_slice(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.arith.store_slice(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('COMPARE_OP')
def _r_compare_op(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    lf.arith.compare_op(instr, lf.lift_instr)


@_rb.on_key('CONTAINS_OP')
def _r_contains_op(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.builtins.contains(instr, lf.lift_instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('GET_ITER')
def _r_get_iter(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.builtins.get_iter(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('END_SEND')
def _r_end_send(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.containers.end_send(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('SET_FUNCTION_ATTRIBUTE')
def _r_set_func_attr(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.containers.set_func_attr(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('MAKE_FUNCTION')
def _r_make_function(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    lf.containers.make_function(instr)


@_rb.on_key('TO_BOOL')
def _r_to_bool(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not (lf.containers.to_bool(instr) or lf.builtins.truth(instr)):
        lf.leaves.as_itself(instr)


@_rb.on_key('IS_OP')
def _r_is_op(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.containers.is_op(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('UNARY_NOT')
def _r_unary_not(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.containers.unary_not(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('UNARY_NEGATIVE')
def _r_unary_negative(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.containers.unary_negative(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('UNARY_INVERT')
def _r_unary_invert(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.containers.unary_invert(instr):
        lf.leaves.as_itself(instr)


@_rb.on_key('FORMAT_SIMPLE')
def _r_format_simple(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not (lf.containers.format_str_noop(instr) or lf.containers.format_int(instr)):
        lf.leaves.as_itself(instr)


@_rb.on_key('CONVERT_VALUE', attrs={'oparg': 1})
def _r_convert_value_str(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not (lf.containers.format_str_noop(instr) or lf.containers.format_int(instr)):
        lf.leaves.as_itself(instr)


@_rb.on_key('CALL_INTRINSIC_1', attrs={'oparg': _LIST_TO_TUPLE})
def _r_call_intrinsic_list_to_tuple(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    if not lf.containers.list_to_tuple(instr):
        lf.leaves.as_itself(instr)


@_rb.on_default()
def _r_default_instr(lf: InstrRuleCtx, instr: DecodedInstr) -> None:
    lf.leaves.as_itself(instr)


_DEFAULT_INSTR_RULES: RuleSet[InstrRuleCtx, None] = _rb.build()


def default_instr_rules() -> RuleSet[InstrRuleCtx, None]:
    return _DEFAULT_INSTR_RULES


default_instr_matcher = define_matcher(default_instr_rules, module=__name__)
