"""Compiled opcode-name keyed dispatch rules for `Lifter._instr`."""
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ...ir.ops import Const
from ...ir.ops import CopyFreeVars
from ...ir.ops import Null
from ...matching import RuleBuilder
from ...matching import RuleSet
from ...matching import define_matcher
from ..tracking import Entry
from .constants import _COMMON_CONSTANTS
from .constants import _LIST_TO_TUPLE


if ta.TYPE_CHECKING:
    from .core import Lifter


##


_rb: RuleBuilder[Lifter, None] = RuleBuilder(
    name='lifter_instr',
    dispatch_by=('opinfo', 'name'),
    infallible=True,
)


@_rb.on_key('LOAD_FAST_BORROW')
def _r_load_fast_borrow(lf: Lifter, instr: DecodedInstr) -> None:
    lf._load_fast(instr.oparg, borrow=True, instr=instr)  # noqa: SLF001


@_rb.on_key('LOAD_FAST')
def _r_load_fast(lf: Lifter, instr: DecodedInstr) -> None:
    lf._load_fast(instr.oparg, borrow=False, instr=instr)  # noqa: SLF001


@_rb.on_key('LOAD_FAST_CHECK')
def _r_load_fast_check(lf: Lifter, instr: DecodedInstr) -> None:
    lf._load_fast_check(instr.oparg, instr)  # noqa: SLF001


@_rb.on_key('LOAD_FAST_BORROW_LOAD_FAST_BORROW')
def _r_load_fast_borrow_pair(lf: Lifter, instr: DecodedInstr) -> None:
    arg = instr.oparg
    lf._guard_cached_locals(instr, arg >> 4, arg & 15)  # noqa: SLF001
    lf._load_fast(arg >> 4, borrow=True, instr=instr, guard=False)  # noqa: SLF001
    lf._load_fast(arg & 15, borrow=True, instr=instr, guard=False)  # noqa: SLF001


@_rb.on_key('LOAD_FAST_LOAD_FAST')
def _r_load_fast_pair(lf: Lifter, instr: DecodedInstr) -> None:
    arg = instr.oparg
    lf._guard_cached_locals(instr, arg >> 4, arg & 15)  # noqa: SLF001
    lf._load_fast(arg >> 4, borrow=False, instr=instr, guard=False)  # noqa: SLF001
    lf._load_fast(arg & 15, borrow=False, instr=instr, guard=False)  # noqa: SLF001


@_rb.on_key('LOAD_FAST_AND_CLEAR')
def _r_load_fast_and_clear(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._load_fast_and_clear(instr.oparg, instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('DELETE_FAST')
def _r_delete_fast(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._delete_fast_in_body(instr.oparg, instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('DICT_MERGE', attrs={'oparg': 1})
def _r_dict_merge(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._containers.dict_merge(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('STORE_FAST')
def _r_store_fast(lf: Lifter, instr: DecodedInstr) -> None:
    lf._release(instr, [lf._store_fast(instr.oparg, instr=instr)])  # noqa: SLF001


@_rb.on_key('STORE_FAST_STORE_FAST')
def _r_store_fast_store_fast(lf: Lifter, instr: DecodedInstr) -> None:
    lf._store_fast_store_fast(instr)  # noqa: SLF001


@_rb.on_key('STORE_FAST_LOAD_FAST')
def _r_store_fast_load_fast(lf: Lifter, instr: DecodedInstr) -> None:
    lf._store_fast_load_fast(instr)  # noqa: SLF001


@_rb.on_key('LOAD_CONST')
def _r_load_const(lf: Lifter, instr: DecodedInstr) -> None:
    obj = lf._code.co_consts[instr.oparg]  # noqa: SLF001
    lf._state.stack.append(Entry(lf._emit(lf._arena.alloc(Const, obj=obj, type=type(obj)))))  # noqa: SLF001


@_rb.on_key('LOAD_SMALL_INT')
def _r_load_small_int(lf: Lifter, instr: DecodedInstr) -> None:
    lf._state.stack.append(Entry(lf._emit(lf._arena.alloc(Const, obj=instr.oparg, type=int))))  # noqa: SLF001


@_rb.on_key('LOAD_COMMON_CONSTANT')
def _r_load_common_constant(lf: Lifter, instr: DecodedInstr) -> None:
    obj = _COMMON_CONSTANTS[instr.oparg]
    lf._state.stack.append(Entry(lf._emit(lf._arena.alloc(Const, obj=obj, type=type(obj)))))  # noqa: SLF001


@_rb.on_key('PUSH_NULL')
def _r_push_null(lf: Lifter, instr: DecodedInstr) -> None:
    lf._state.stack.append(Entry(lf._emit(lf._arena.alloc(Null))))  # noqa: SLF001


@_rb.on_key('COPY_FREE_VARS')
def _r_copy_free_vars(lf: Lifter, instr: DecodedInstr) -> None:
    if lf._inline is None and instr.oparg > 0:  # noqa: SLF001
        lf._emit(lf._arena.alloc(CopyFreeVars, count=instr.oparg, base=lf._nlocalsplus - instr.oparg))  # noqa: SLF001


@_rb.on_key('BUILD_TUPLE')
def _r_build_tuple(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._containers.build_tuple(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('BUILD_LIST')
def _r_build_list(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._containers.build_list(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('BUILD_MAP')
def _r_build_map(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._containers.build_map(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('BUILD_SET')
def _r_build_set(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._containers.build_set(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('BUILD_STRING')
def _r_build_string(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._containers.build_string(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('BUILD_SLICE')
def _r_build_slice(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._containers.build_slice(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('UNPACK_SEQUENCE')
def _r_unpack_sequence(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._builtins.unpack_sequence(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('LIST_APPEND')
def _r_list_append(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._builtins.list_append(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('LIST_EXTEND')
def _r_list_extend(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._builtins.list_extend(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('POP_TOP', 'END_FOR')
def _r_pop_top(lf: Lifter, instr: DecodedInstr) -> None:
    lf._pop_top(instr)  # noqa: SLF001


@_rb.on_key('POP_ITER')
def _r_pop_iter(lf: Lifter, instr: DecodedInstr) -> None:
    # 3.15 POP_ITER (iter, index_or_null -- ): index_or_null is a tagged int or NULL (no refcount).
    lf._state.stack.pop()  # noqa: SLF001
    lf._pop_top(instr)  # noqa: SLF001


@_rb.on_key('COPY')
def _r_copy(lf: Lifter, instr: DecodedInstr) -> None:
    lf._containers.copy_slot(instr)  # noqa: SLF001


@_rb.on_key('SWAP')
def _r_swap(lf: Lifter, instr: DecodedInstr) -> None:
    st = lf._state  # noqa: SLF001
    arg = instr.oparg
    st.stack[-1], st.stack[-arg] = st.stack[-arg], st.stack[-1]


@_rb.on_key('LOAD_SUPER_ATTR')
def _r_load_super_attr(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._attributes.load_super(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('LOAD_SPECIAL')
def _r_load_special(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._attributes.load_special(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('LOAD_ATTR')
def _r_load_attr(lf: Lifter, instr: DecodedInstr) -> None:
    if not (lf._attributes.own_value(instr) or lf._attributes.load(instr)):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('STORE_ATTR')
def _r_store_attr(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._attributes.store(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('DELETE_ATTR')
def _r_delete_attr(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._attributes.delete(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('STORE_SUBSCR')
def _r_store_subscr(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._builtins.store_subscript(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('LOAD_DEREF')
def _r_load_deref(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._load_deref(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('STORE_DEREF')
def _r_store_deref(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._store_deref(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('LOAD_GLOBAL')
def _r_load_global(lf: Lifter, instr: DecodedInstr) -> None:
    if not (lf._load_global(instr) or lf._body_global(instr)):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('CALL')
def _r_call(lf: Lifter, instr: DecodedInstr) -> None:
    if not (
            lf._calls.builtin(instr) or  # noqa: SLF001
            lf._call(instr) or  # noqa: SLF001
            lf._call_polymorphic(instr) or  # noqa: SLF001
            lf._calls.call(instr)  # noqa: SLF001
    ):
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('CALL_KW')
def _r_call_kw(lf: Lifter, instr: DecodedInstr) -> None:
    if not (
            lf._call_kw(instr) or  # noqa: SLF001
            lf._call_polymorphic(instr, kw=True) or  # noqa: SLF001
            lf._calls.call_kw(instr)  # noqa: SLF001
    ):
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('CALL_FUNCTION_EX')
def _r_call_function_ex(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._call_ex(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('BINARY_OP')
def _r_binary_op(lf: Lifter, instr: DecodedInstr) -> None:
    lf._arith.binary_op(instr)  # noqa: SLF001


@_rb.on_key('BINARY_SLICE')
def _r_binary_slice(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._arith.binary_slice(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('STORE_SLICE')
def _r_store_slice(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._arith.store_slice(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('COMPARE_OP')
def _r_compare_op(lf: Lifter, instr: DecodedInstr) -> None:
    lf._arith.compare_op(instr)  # noqa: SLF001


@_rb.on_key('CONTAINS_OP')
def _r_contains_op(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._builtins.contains(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('GET_ITER')
def _r_get_iter(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._builtins.get_iter(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('END_SEND')
def _r_end_send(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._containers.end_send(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('SET_FUNCTION_ATTRIBUTE')
def _r_set_func_attr(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._containers.set_func_attr(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('MAKE_FUNCTION')
def _r_make_function(lf: Lifter, instr: DecodedInstr) -> None:
    lf._containers.make_function(instr)  # noqa: SLF001


@_rb.on_key('TO_BOOL')
def _r_to_bool(lf: Lifter, instr: DecodedInstr) -> None:
    if not (lf._containers.to_bool(instr) or lf._builtins.truth(instr)):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('IS_OP')
def _r_is_op(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._containers.is_op(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('UNARY_NOT')
def _r_unary_not(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._containers.unary_not(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('UNARY_NEGATIVE')
def _r_unary_negative(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._containers.unary_negative(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('UNARY_INVERT')
def _r_unary_invert(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._containers.unary_invert(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('FORMAT_SIMPLE')
def _r_format_simple(lf: Lifter, instr: DecodedInstr) -> None:
    if not (lf._containers.format_str_noop(instr) or lf._containers.format_int(instr)):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('CONVERT_VALUE', attrs={'oparg': 1})
def _r_convert_value_str(lf: Lifter, instr: DecodedInstr) -> None:
    if not (lf._containers.format_str_noop(instr) or lf._containers.format_int(instr)):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_key('CALL_INTRINSIC_1', attrs={'oparg': _LIST_TO_TUPLE})
def _r_call_intrinsic_list_to_tuple(lf: Lifter, instr: DecodedInstr) -> None:
    if not lf._containers.list_to_tuple(instr):  # noqa: SLF001
        lf._as_itself(instr)  # noqa: SLF001


@_rb.on_default()
def _r_default_instr(lf: Lifter, instr: DecodedInstr) -> None:
    lf._as_itself(instr)  # noqa: SLF001


_DEFAULT_INSTR_RULES: RuleSet[Lifter, None] = _rb.build()


def default_instr_rules() -> RuleSet[Lifter, None]:
    return _DEFAULT_INSTR_RULES


default_instr_matcher = define_matcher(default_instr_rules, module=__name__)
