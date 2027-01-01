"""
Pure-Python MIR intrinsics for direct/known Python calls, frame pushing, attribute site caching, special-method
lookup, generator/coroutine stepping (`FOR_ITER` / `SEND`), and periodic eval-breaker + QSBR checks:
`ll_call`, `ll_call_known`, `ll_call_known_defaults`, `ll_call_bound`, `ll_call_getter`, `ll_make_gen1`,
`ll_for_iter`, `ll_send`, `ll_check_periodic`, `ll_check_pending`, `ll_getattr`, `ll_getattr_site`,
`ll_load_special`.
"""
import ctypes as ct
import opcode
import types
import typing as ta

from ..layouts import ENTRY
from ..layouts import LL
from ..layouts import LONG
from ..layouts import OBJ
from ..layouts import ROTE
from ..layouts import STOP_ITER_VALUE_OFF
from ..layouts import PyAsyncMethods
from ..layouts import PyCode
from ..layouts import PyDictKeys
from ..layouts import PyFrame
from ..layouts import PyFunction
from ..layouts import PyList
from ..layouts import PyLong
from ..layouts import PyObj
from ..layouts import PyTuple
from ..layouts import PyType
from ..layouts import RtCodeState
from ..rtconsts import ATTR_ERROR_ADDR
from ..rtconsts import ERR_LEN_NEG_ADDR
from ..rtconsts import ERR_NOT_ITER_ADDR
from ..rtconsts import ERR_QUOTE_ADDR
from ..rtconsts import OVERFLOW_ERROR_ADDR
from ..rtconsts import STR_CLASS_ADDR
from ..rtconsts import STR_SEND_ADDR
from ..rtconsts import VALUE_ERROR_ADDR
from ..types import NULL
from ..types import ScalarInt
from ..types import atomic_load_i32_relaxed
from ..types import atomic_load_ptr_acquire
from ..types import atomic_load_ptr_relaxed
from ..types import atomic_load_u8_relaxed
from ..types import atomic_load_u32_relaxed
from ..types import atomic_load_u64_acquire
from ..types import atomic_load_u64_relaxed
from ..types import atomic_store_u8_release
from ..types import atomic_store_u32_relaxed
from ..types import atomic_store_u64_release
from ..types import bool_
from ..types import call_ptr
from ..types import casb
from ..types import cpy
from ..types import decref
from ..types import i32
from ..types import i64
from ..types import incref
from ..types import likely
from ..types import load_i32
from ..types import load_i64
from ..types import load_ptr
from ..types import load_sr
from ..types import load_u8
from ..types import load_u64
from ..types import mir_fn
from ..types import mir_inline
from ..types import ptr
from ..types import rt
from ..types import sr
from ..types import sr_as_obj_borrow
from ..types import sr_as_obj_steal
from ..types import sr_close
from ..types import sr_new
from ..types import sr_steal
from ..types import sr_try_new_compare_strong
from ..types import stack_alloc
from ..types import store_i32
from ..types import store_i64
from ..types import store_ptr
from ..types import store_sr
from ..types import store_u8
from ..types import store_u16
from ..types import store_u64
from ..types import stub_call
from ..types import u8
from ..types import u16
from ..types import u32
from ..types import u64
from ..types import unlikely
from .attrs import ll_load_dict_at_offset
from .attrs import ll_load_managed_dict
from .builtins import ll_for_iter_map_filter
from .runtime import ll_code_local_monitors_active
from .runtime import ll_tcs_get
from .runtime import ll_tcs_pop_code
from .runtime import ll_tcs_push_code
from .typechecks import ll_load_class


if ta.TYPE_CHECKING:
    from ..compiler import StubRegistry


##
# Layout, type, string & runtime callback constants


NONE_ADDR: int = LL['none_addr']
TRUE_ADDR: int = LL['true_addr']
FALSE_ADDR: int = LL['false_addr']
EMPTY_STR_ADDR: int = id('')
TYPE_ERROR_ADDR: int = id(TypeError)
STOP_ITER_ADDR: int = id(StopIteration)
LOAD_SPECIAL_OP: int = opcode.opmap['LOAD_SPECIAL']

TUPLE_TYPE_ADDR: int = OBJ.tuple_type_addr
FUNC_TYPE_ADDR: int = OBJ.function_type_addr
FUNC_DEFAULTS_OFF: int = OBJ.function_defaults_offset
METHOD_TYPE_ADDR: int = OBJ.method_type_addr
METHOD_FUNC_OFF: int = OBJ.method_func_offset
METHOD_SELF_OFF: int = OBJ.method_self_offset
INT_TYPE_ADDR: int = LONG['int_type_addr']
SIGN_MASK: int = LONG['sign_mask']
BOTH_COMPACT_LIMIT: int = LONG['both_compact_limit']
GEN_TYPE_ADDR: int = LL['gen_type_addr']
CORO_TYPE_ADDR: int = LL['coro_type_addr']
MAP_TYPE_ADDR: int = id(map)
FILTER_TYPE_ADDR: int = id(filter)


def _probe_gen_send_meth() -> int:
    ml = ct.c_void_p.from_address(id(types.GeneratorType.send) + OBJ.method_descr_method_offset).value or 0
    if not ml:
        return 0
    flags = ct.c_int.from_address(ml + OBJ.methoddef_flags_offset).value
    if flags != OBJ.meth_o:
        return 0
    meth = ct.c_void_p.from_address(ml + OBJ.methoddef_meth_offset).value or 0
    c_ml = ct.c_void_p.from_address(id(types.CoroutineType.send) + OBJ.method_descr_method_offset).value or 0
    if not c_ml:
        return 0
    c_meth = ct.c_void_p.from_address(c_ml + OBJ.methoddef_meth_offset).value or 0
    if c_meth != meth:
        return 0
    return meth


GEN_SEND_METH: int = _probe_gen_send_meth()

STACKREF_NULL: int = OBJ.stackref_null
STACKREF_ERROR: int = OBJ.stackref_error
STACKREF_OBJ_MASK: int = OBJ.stackref_obj_mask
FRAME_LOCALSPLUS_OFF: int = OBJ.frame_localsplus_offset
TYPE_ITERNEXT_OFF: int = ROTE['type_iternext_offset']

DEFAULT_FUNC_VC_ADDR: int = ENTRY['function_default_vectorcall_addr']
RT_FUNC_VC_ADDR: int = ENTRY['function_rt_vectorcall_addr']
TSTATE_TID_OFF: int = ENTRY['tstate_tid_offset']

TSTATE_CURRENT_FRAME_OFF: int = LL['tstate_current_frame_offset']
TSTATE_INTERP_OFF: int = OBJ.tstate_interp_offset
TSTATE_DATASTACK_TOP_OFF: int = LL['tstate_datastack_top_offset']
TSTATE_DATASTACK_LIMIT_OFF: int = LL['tstate_datastack_limit_offset']
TSTATE_EVAL_BREAKER_OFF: int = LL['tstate_eval_breaker_offset']
TSTATE_QSBR_OFF: int = LL['tstate_qsbr_offset']
TSTATE_TLBC_INDEX_OFF: int = LL['tstate_tlbc_index_offset']
QSBR_SEQ_OFF: int = LL['qsbr_seq_offset']
QSBR_SHARED_OFF: int = LL['qsbr_shared_offset']
QSBR_SHARED_WR_SEQ_OFF: int = LL['qsbr_shared_wr_seq_offset']
EVAL_EVENTS_MASK: int = LL['eval_events_mask']
EVAL_VERSION_MASK: int = ScalarInt(~EVAL_EVENTS_MASK)

FRAME_RETURN_OFF: int = LL['frame_return_offset_offset']
FRAME_OWNER_OFF: int = LL['frame_owner_offset']
FRAME_VISITED_OFF: int = LL['frame_visited_offset']
FRAME_OWNED_BY_THREAD: int = LL['frame_owned_by_thread']

CODE_CODE_ADAPTIVE_OFF: int = LL['code_code_adaptive_offset']
CODE_TLBC_OFF: int = LL['code_tlbc_offset']
CODEARRAY_SIZE_OFF: int = LL['codearray_size_offset']
CODEARRAY_ENTRIES_OFF: int = LL['codearray_entries_offset']
CO_GEN_CORO_MASK: int = LL['co_gen_coro_mask']

CODE_EXTRA_OFF: int = ENTRY['code_extra_offset']
CODE_EXTRA_INDEX_ADDR: int = ENTRY['code_extra_index_addr']
CODE_EXTRA_SIZE_OFF: int = ENTRY['code_extra_size_offset']
CODE_EXTRA_ENTRIES_OFF: int = ENTRY['code_extra_entries_offset']
CODE_BYTECODE_OFF: int = ENTRY['code_bytecode_offset']
CODE_STATE_FAST_GEN_OFF: int = ENTRY['code_state_fast_gen_offset']
CODE_STATE_FAST_FRAMELESS_OFF: int = ENTRY['code_state_fast_frameless_offset']
CODE_STATE_STATUS_OFF: int = ENTRY['code_state_status_offset']
CODE_STATE_TIER_UP_AT_OFF: int = ENTRY['code_state_tier_up_at_offset']
CODE_STATE_ENTRY_OFF: int = ENTRY['code_state_entry_offset']
CODE_STATE_READY: int = ENTRY['code_state_ready']
CODE_STATE_FAILED: int = ENTRY['code_state_failed']
CO_VARARGS_VARKW_MASK: int = 0x0C
CODE_MONITORING_OFF: int = OBJ.code_monitoring_offset
CODE_INSTRUMENTATION_VERSION_OFF: int = OBJ.code_instrumentation_version_offset
MONITORING_LOCAL_TOOLS_OFF: int = OBJ.monitoring_local_tools_offset
CLEAN_IVERS_ADDR: int = ENTRY['clean_ivers_addr']


# cpy: Python/ceval_macros.h:check_periodics, Include/internal/pycore_ceval.h:_PY_EVAL_EVENTS_MASK
@mir_inline
def _breaker_clean(tstate: ptr) -> bool_:
    return (
        atomic_load_u64_relaxed(tstate, TSTATE_EVAL_BREAKER_OFF)
        == atomic_load_u64_relaxed(ptr(CLEAN_IVERS_ADDR), 0)
    )


# cpy: Python/bytecodes.c:_MAYBE_INSTRUMENT, Python/ceval.c:_PyEval_EvalFrameDefault
@mir_inline
def _sync_frame_instrumentation(tstate: ptr, frame: ptr) -> i32:
    """Sync `code->_co_instrumentation_version` before resuming mid-function in `_PyEval_EvalFrameDefault`."""

    code: ptr = sr_as_obj_borrow(load_sr(frame, FRAME_EXECUTABLE_OFF))
    global_ver: u64 = atomic_load_u64_relaxed(tstate, TSTATE_EVAL_BREAKER_OFF) & u64(EVAL_VERSION_MASK)
    code_ver: u64 = atomic_load_u64_acquire(code + CODE_INSTRUMENTATION_VERSION_OFF)
    if unlikely(code_ver != global_ver):
        if unlikely(cpy.Py_Instrument(code, load_ptr(tstate, TSTATE_INTERP_OFF)) < i32(0)):
            return i32(1)
    return i32(0)


TSTATE_C_STACK_SOFT_LIMIT_OFF: int = ENTRY['tstate_c_stack_soft_limit_offset']
TSTATE_PY_RECURSION_REMAINING_OFF: int = ENTRY['tstate_py_recursion_remaining_offset']
TSTATE_EXC_INFO_OFF: int = ENTRY['tstate_exc_info_offset']
GEN_FRAME_STATE_OFF: int = ENTRY['gen_frame_state_offset']
GEN_IFRAME_OFF: int = ENTRY['gen_iframe_offset']
GEN_EXC_STATE_OFF: int = ENTRY['gen_exc_state_offset']
EXC_PREVIOUS_ITEM_OFF: int = ENTRY['exc_previous_item_offset']
FRAME_EXECUTABLE_OFF: int = ENTRY['frame_executable_offset']
FRAME_PREVIOUS_OFF: int = ENTRY['frame_previous_offset']
FRAME_INSTR_PTR_OFF: int = ENTRY['frame_instr_ptr_offset']
FRAME_STACKPOINTER_OFF: int = ENTRY['frame_stackpointer_offset']
FRAME_TLBC_INDEX_OFF: int = ENTRY['frame_tlbc_index_offset']
STACKREF_NONE: int = ENTRY['stackref_none']
YIELD_TAG: int = ENTRY['yield_tag']
YIELD_FROM_TAG: int = ENTRY['yield_from_tag']
YIELD_BOTH_MASK: int = ~(YIELD_TAG | YIELD_FROM_TAG)
FRAME_CREATED: int = ENTRY['frame_created']
FRAME_SUSPENDED: int = ENTRY['frame_suspended']
FRAME_SUSPENDED_YIELD_FROM: int = ENTRY['frame_suspended_yield_from']
FRAME_SUSPENDED_YIELD_FROM_LOCKED: int = ENTRY['frame_suspended_yield_from_locked']
FRAME_EXECUTING: int = ENTRY['frame_executing']
TSTATE_GENERATOR_RETURN_KIND_OFF: int = ENTRY['tstate_generator_return_kind_offset']
GENERATOR_YIELD: int = ENTRY['generator_yield']
TSTATE_LAST_PROFILED_FRAME_OFF: int = ENTRY['tstate_last_profiled_frame_offset']
TSTATE_LAST_PROFILED_FRAME_SEQ_OFF: int = ENTRY['tstate_last_profiled_frame_seq_offset']
DEOPT_SENTINEL: int = ENTRY['deopt_sentinel']
OP_RESUME: int = opcode.opmap['RESUME']
OP_RESUME_CHECK: int = opcode._specialized_opmap['RESUME_CHECK']  # type: ignore[attr-defined]  # noqa: SLF001
OP_JUMP_BACKWARD_NO_INTERRUPT: int = opcode.opmap['JUMP_BACKWARD_NO_INTERRUPT']
OP_END_SEND: int = opcode.opmap['END_SEND']
OP_SEND: int = opcode.opmap['SEND']
OP_SEND_GEN: int = opcode._specialized_opmap['SEND_GEN']  # type: ignore[attr-defined]  # noqa: SLF001
YF_MAX_DEPTH: int = 64
YF_ARRAY_BYTES: int = YF_MAX_DEPTH * 8

PYGEN_NEXT: int = LL['pygen_next']
PYGEN_RETURN: int = LL['pygen_return']
GEN_NOT_TAKEN: int = LL['gen_not_taken']

SPECIAL_METHODS_ADDR: int = LL['special_methods_addr']
SPECIAL_METHOD_SIZE: int = LL['special_method_size']
SPECIAL_METHOD_NAME_OFF: int = LL['special_method_name_offset']
SPECIAL_METHOD_ERR_OFF: int = LL['special_method_error_offset']
SPECIAL_METHOD_SUG_OFF: int = LL['special_method_suggestion_offset']

ATTR_INLINE: int = LL['attr_inline']
ATTR_SLOT: int = LL['attr_slot']
ATTR_DICT: int = LL['attr_dict']
ATTR_CLASS: int = LL['attr_class']
ATTR_ABSENT: int = LL['attr_absent']
ATTR_CLASS_IMMORTAL_BIT: int = ScalarInt(1 << 16)
ATTR_ABSENT_LAZY_DICT_BIT: int = ScalarInt(1 << 16)
PLAN_ATTR_ALLOW_ABSENT: int = LL['plan_attr_allow_absent']
PLAN_ATTR_DIRECT_GENERIC: int = LL['plan_attr_direct_generic']
PLAN_ATTR_REQUIRE_IMMORTAL_NAME: int = LL['plan_attr_require_immortal_name']
UNICODE_TYPE_ADDR: int = OBJ.unicode_type_addr
HEAPTYPE_CACHED_KEYS_OFF: int = OBJ.heaptype_cached_keys_offset
MAX_BOUND_BYTES: int = LL['max_bound'] * 8
MAX_BOUND_P1_BYTES: int = (LL['max_bound'] + 1) * 8

RT_EVAL_PUSHED_FRAME_KNOWN_ADDR: int = LL['rt_eval_pushed_frame_known_addr']
RT_MAKE_GEN_DIRECT_WINDOW_ADDR: int = LL['rt_make_gen_direct_window_addr']
RT_MAKE_GEN_DIRECT_BORROWED_ADDR: int = LL['rt_make_gen_direct_borrowed_addr']
RT_GEN_RESUME_ADDR: int = LL['rt_gen_resume_addr']
RT_FRAME_WANTS_INTERP_ADDR: int = LL['rt_frame_wants_interpreter_addr']
RT_DIAG_ATTR_MISSES_ADDR: int = LL['rt_diag_attr_misses_addr']
RT_COUNT_ATTR_MISS_ADDR: int = LL['rt_count_attr_miss_addr']
RT_PLAN_ATTR_SITE_ADDR: int = LL['rt_plan_attr_site_addr']
RT_PLAN_ATTR_SITE_EX_ADDR: int = LL['rt_plan_attr_site_ex_addr']

PY_VECTORCALL_ARGUMENTS_OFFSET: int = ScalarInt(1 << 63)


##
# Inline helpers (frame push, stack space, bytecode lookup, zero-variadic TypeError)


# cpy: Include/internal/pycore_interpframe.h:_PyFrame_GetCode
@mir_inline
def _frame_code(frame: ptr) -> ptr:
    return ptr(PyFrame(frame).f_executable & u64(STACKREF_OBJ_MASK))


# cpy: Include/internal/pycore_interpframe.h:_PyFrame_GetBytecode
@mir_inline
def _frame_bytecode(frame: ptr, code: ptr) -> ptr:
    tidx: i32 = PyFrame(frame).tlbc_index
    if tidx == 0:
        return code + CODE_CODE_ADAPTIVE_OFF
    arr: ptr = atomic_load_ptr_acquire(code + CODE_TLBC_OFF)
    return load_ptr(arr + CODEARRAY_ENTRIES_OFF, i64(tidx) * 8)


# cpy: Objects/funcobject.c:_PyFunction_Vectorcall
@mir_inline
def _func_is_plain(func: ptr) -> bool_:
    vc: ptr = PyFunction(func).vectorcall
    return vc == ptr(DEFAULT_FUNC_VC_ADDR) or vc == ptr(RT_FUNC_VC_ADDR)


# cpy: Include/internal/pycore_interpframe.h:_PyThreadState_HasStackSpace
@mir_inline
def _has_stack_space(tstate: ptr, size: i32) -> bool_:
    top: ptr = load_ptr(tstate, TSTATE_DATASTACK_TOP_OFF)
    if unlikely(top == NULL):
        return False
    lim: ptr = load_ptr(tstate, TSTATE_DATASTACK_LIMIT_OFF)
    return (i64(size) * 8) < i64(lim - top)


# cpy: Include/internal/pycore_interpframe.h:_PyFrame_Initialize
# cpy: Include/internal/pycore_interpframe.h:_PyFrame_InitializeTLBC
@mir_inline
def _ll_frame_push(
        tstate: ptr,
        func_sr: sr,
        code: ptr,
        framesize: i32,
        nlocalsplus: i32,
        null_locals_from: i32,
        previous: ptr,
        tid: u64,
) -> ptr:
    frame: ptr = load_ptr(tstate, TSTATE_DATASTACK_TOP_OFF)
    store_ptr(tstate, TSTATE_DATASTACK_TOP_OFF, frame + i64(framesize) * 8)
    f = PyFrame(frame)
    f.previous = previous
    f.f_funcobj = func_sr
    f.f_executable = sr_new(code, tid)
    func_obj: ptr = sr_as_obj_borrow(func_sr)
    fn = PyFunction(func_obj)
    f.f_builtins = fn.func_builtins
    f.f_globals = fn.func_globals
    f.f_locals = NULL
    locals_base: ptr = frame + FRAME_LOCALSPLUS_OFF
    f.stackpointer = locals_base + i64(nlocalsplus) * 8
    f.frame_obj = NULL
    ts_tlbc: i32 = load_i32(tstate, TSTATE_TLBC_INDEX_OFF)
    if ts_tlbc == 0:
        f.instr_ptr = code + CODE_CODE_ADAPTIVE_OFF
        f.tlbc_index = 0
    else:
        arr: ptr = atomic_load_ptr_acquire(code + CODE_TLBC_OFF)
        tlbc_ptr: ptr = NULL
        if i64(ts_tlbc) < load_i64(arr, CODEARRAY_SIZE_OFF):
            tlbc_ptr = load_ptr(arr + CODEARRAY_ENTRIES_OFF, i64(ts_tlbc) * 8)

        if tlbc_ptr == NULL:
            f.instr_ptr = code + CODE_CODE_ADAPTIVE_OFF
            f.tlbc_index = 0
        else:
            f.instr_ptr = tlbc_ptr
            f.tlbc_index = ts_tlbc

    store_u16(frame, FRAME_RETURN_OFF, u16(0))
    store_u8(frame, FRAME_OWNER_OFF, u8(FRAME_OWNED_BY_THREAD))
    store_u8(frame, FRAME_VISITED_OFF, u8(0))
    i: i64 = i64(null_locals_from)
    n_end: i64 = i64(nlocalsplus)
    while i < n_end:
        store_sr(locals_base, i * 8, u64(STACKREF_NULL))
        i += 1

    return frame


# cpy: Python/errors.c:PyErr_SetObject, Objects/unicodeobject.c:_PyUnicode_JoinArray
@mir_inline
def _set_type_err_wrap_cstr(pre_addr: ptr, c_name: ptr, suf_addr: ptr) -> None:
    s_name: ptr = cpy.PyUnicode_FromString(c_name)
    if unlikely(s_name == NULL):
        return
    parts: ptr = stack_alloc(24)
    store_ptr(parts, 0, pre_addr)
    store_ptr(parts, 8, s_name)
    store_ptr(parts, 16, suf_addr)
    msg: ptr = cpy.PyUnicode_JoinArray(ptr(EMPTY_STR_ADDR), parts, 3)
    cpy.Py_DecRef(s_name)
    if unlikely(msg == NULL):
        return
    cpy.PyErr_SetObject(ptr(TYPE_ERROR_ADDR), msg)
    cpy.Py_DecRef(msg)


##
# Direct & general call stubs


# cpy: Python/bytecodes.c:_CALL_NON_PY_GENERAL, Objects/call.c:PyObject_Vectorcall
@mir_fn
def ll_call(tstate: ptr, slots: ptr, oparg: i32) -> ptr:
    callable_obj: ptr = sr_as_obj_borrow(load_sr(slots, 0))
    arguments: ptr = slots + 16
    total_args: i64 = i64(oparg)
    if load_sr(slots, 8) != u64(STACKREF_NULL):
        arguments = slots + 8
        total_args += 1

    scratch: ptr = stack_alloc(88)  # (PAAL_MAX_STACKREF_SCRATCH + 1) * sizeof(PyObject *)
    args_o: ptr = cpy.PyObjectArray_FromStackRefArray(arguments, total_args, scratch)
    if unlikely(args_o == NULL):
        return NULL
    res: ptr = cpy.PyObject_Vectorcall(
        callable_obj,
        args_o,
        u64(total_args) | u64(PY_VECTORCALL_ARGUMENTS_OFFSET),
        NULL,
    )
    cpy.PyObjectArray_Free(args_o - 8, scratch)
    return res


# cpy: Objects/genobject.c:_Py_MakeCoro, Python/bytecodes.c:RETURN_GENERATOR
@mir_fn
def ll_make_gen1(tstate: ptr, func: ptr, self_obj: ptr, code_state: ptr) -> ptr:
    return call_ptr(
        ptr(RT_MAKE_GEN_DIRECT_BORROWED_ADDR),
        ptr,
        (ptr, tstate),
        (ptr, func),
        (ptr, self_obj),
        (ptr, NULL),
        (i32, 0),
        (ptr, NULL),
        (i32, 0),
        (ptr, code_state),
    )


# cpy: Python/bytecodes.c:_INIT_CALL_PY_EXACT_ARGS, Include/internal/pycore_interpframe.h:_PyFrame_Initialize
@mir_fn
def ll_call_known(tstate: ptr, caller: ptr, window: ptr, oparg: i32, code_state: ptr) -> ptr:
    func_sr: sr = load_sr(window, 0)
    func_obj: ptr = sr_as_obj_borrow(func_sr)
    if unlikely(not _func_is_plain(func_obj)):
        return rt.rt_call_py(tstate, caller, window, oparg)
    has_self: i32 = 1 if load_sr(window, 8) != u64(STACKREF_NULL) else 0
    total_args: i32 = oparg + has_self
    args: ptr = window + i64(2 - has_self) * 8
    cs = RtCodeState(code_state)
    code: ptr = cs.code
    if unlikely((PyCode(code).co_flags & CO_GEN_CORO_MASK) != 0):
        gen: ptr = call_ptr(
            ptr(RT_MAKE_GEN_DIRECT_WINDOW_ADDR),
            ptr,
            (ptr, tstate),
            (ptr, caller),
            (ptr, window),
            (ptr, args),
            (i32, total_args),
            (ptr, NULL),
            (i32, 0),
            (ptr, code_state),
        )
        if gen != NULL:
            return gen

    framesize: i32 = cs.framesize
    if unlikely(not _has_stack_space(tstate, framesize)):
        return rt.rt_call_py(tstate, caller, window, oparg)
    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    callee: ptr = _ll_frame_push(tstate, func_sr, code, framesize, cs.nlocalsplus, total_args, caller, tid)
    dst: ptr = callee + FRAME_LOCALSPLUS_OFF
    i: i64 = 0
    n: i64 = i64(total_args)
    while i < n:
        store_sr(dst, i * 8, load_sr(args, i * 8))
        i += 1

    PyFrame(caller).stackpointer = window
    return call_ptr(ptr(RT_EVAL_PUSHED_FRAME_KNOWN_ADDR), ptr, (ptr, tstate), (ptr, callee), (ptr, code_state))


# cpy: Python/ceval.c:initialize_locals, Include/internal/pycore_interpframe.h:_PyFrame_Initialize
@mir_fn
def ll_call_known_defaults(tstate: ptr, caller: ptr, window: ptr, oparg: i32, code_state: ptr) -> ptr:
    cs = RtCodeState(code_state)
    code: ptr = cs.code
    func_sr: sr = load_sr(window, 0)
    func_obj: ptr = sr_as_obj_borrow(func_sr)
    has_self: i32 = 1 if load_sr(window, 8) != u64(STACKREF_NULL) else 0
    total_args: i32 = oparg + has_self
    co = PyCode(code)
    argcount: i32 = co.co_argcount
    missing: i32 = argcount - total_args
    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    def_slot: ptr = func_obj + FUNC_DEFAULTS_OFF
    def_raw: ptr = atomic_load_ptr_acquire(def_slot)
    defaults: ptr = NULL
    if def_raw != NULL:
        defaults = sr_try_new_compare_strong(def_slot, def_raw, tid)
        if unlikely(defaults == NULL):
            return rt.rt_call_py(tstate, caller, window, oparg)
    ndefaults: i64 = (
        PyTuple(defaults).ob_size
        if (defaults != NULL and PyObj(defaults).ob_type == ptr(TUPLE_TYPE_ADDR))
        else 0
    )
    if unlikely(
            missing < 0 or
            i64(missing) > ndefaults or
            co.co_kwonlyargcount != 0 or
            not _func_is_plain(func_obj),
    ):
        if defaults != NULL:
            decref(defaults, tid)
        return rt.rt_call_py(tstate, caller, window, oparg)

    args: ptr = window + i64(2 - has_self) * 8
    if unlikely((co.co_flags & CO_GEN_CORO_MASK) != 0):
        gen: ptr = call_ptr(
            ptr(RT_MAKE_GEN_DIRECT_WINDOW_ADDR),
            ptr,
            (ptr, tstate),
            (ptr, caller),
            (ptr, window),
            (ptr, args),
            (i32, total_args),
            (ptr, defaults),
            (i32, missing),
            (ptr, code_state),
        )
        if gen != NULL:
            if defaults != NULL:
                decref(defaults, tid)
            return gen

    if unlikely(not _has_stack_space(tstate, co.co_framesize)):
        if defaults != NULL:
            decref(defaults, tid)
        return rt.rt_call_py(tstate, caller, window, oparg)
    callee: ptr = _ll_frame_push(tstate, func_sr, code, cs.framesize, cs.nlocalsplus, argcount, caller, tid)
    dst: ptr = callee + FRAME_LOCALSPLUS_OFF
    i: i64 = 0
    n_args: i64 = i64(total_args)
    while i < n_args:
        store_sr(dst, i * 8, load_sr(args, i * 8))
        i += 1

    def_base: i64 = ndefaults - i64(missing)
    j: i64 = 0
    n_miss: i64 = i64(missing)
    while j < n_miss:
        d_item: ptr = PyTuple(defaults).ob_item[def_base + j]
        store_sr(dst, (n_args + j) * 8, sr_new(d_item, tid))
        j += 1

    if defaults != NULL:
        decref(defaults, tid)
    PyFrame(caller).stackpointer = window
    return call_ptr(ptr(RT_EVAL_PUSHED_FRAME_KNOWN_ADDR), ptr, (ptr, tstate), (ptr, callee), (ptr, code_state))


# cpy: Python/bytecodes.c:_INIT_CALL_PY_EXACT_ARGS, Objects/call.c:PyObject_Vectorcall
@mir_fn
def ll_call_bound(tstate: ptr, caller: ptr, bound_buf: ptr, nparams: i32, code_state: ptr) -> ptr:
    cs = RtCodeState(code_state)
    code: ptr = cs.code
    func_obj: ptr = sr_as_obj_borrow(load_sr(bound_buf, 0))
    n: i64 = i64(nparams)
    if unlikely((PyCode(code).co_flags & CO_GEN_CORO_MASK) != 0 and _func_is_plain(func_obj)):
        items: ptr = stack_alloc(MAX_BOUND_BYTES)
        g_i: i64 = 0
        while g_i < n:
            store_ptr(items, g_i * 8, sr_as_obj_borrow(load_sr(bound_buf, (g_i + 1) * 8)))
            g_i += 1

        gen: ptr = call_ptr(
            ptr(RT_MAKE_GEN_DIRECT_BORROWED_ADDR),
            ptr,
            (ptr, tstate),
            (ptr, func_obj),
            (ptr, NULL),
            (ptr, items),
            (i32, nparams),
            (ptr, NULL),
            (i32, 0),
            (ptr, code_state),
        )
        if gen != NULL:
            return gen

    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    framesize: i32 = cs.framesize
    if likely(_has_stack_space(tstate, framesize) and _func_is_plain(func_obj)):
        func_sr: sr = sr_new(func_obj, tid)
        callee: ptr = _ll_frame_push(tstate, func_sr, code, framesize, cs.nlocalsplus, nparams, caller, tid)
        dst: ptr = callee + FRAME_LOCALSPLUS_OFF
        i: i64 = 0
        while i < n:
            arg_o: ptr = sr_as_obj_borrow(load_sr(bound_buf, (i + 1) * 8))
            store_sr(dst, i * 8, sr_new(arg_o, tid))
            i += 1

        return call_ptr(ptr(RT_EVAL_PUSHED_FRAME_KNOWN_ADDR), ptr, (ptr, tstate), (ptr, callee), (ptr, code_state))

    # Data-stack chunk boundary fallback: invoke via PyObject_Vectorcall with strong temporary refs.
    incref(func_obj, tid)
    args_o_buf: ptr = stack_alloc(MAX_BOUND_P1_BYTES)
    k: i64 = 0
    while k < n:
        a_obj: ptr = sr_as_obj_borrow(load_sr(bound_buf, (k + 1) * 8))
        incref(a_obj, tid)
        store_ptr(args_o_buf, (k + 1) * 8, a_obj)
        k += 1

    co = PyCode(code)
    argcount: i32 = co.co_argcount
    kwonly: i32 = co.co_kwonlyargcount
    kwnames: ptr = NULL
    ok: bool_ = True
    if kwonly > 0:
        kwnames = cpy.PyTuple_New(i64(kwonly))
        if kwnames == NULL:
            ok = False
        else:
            varnames: ptr = co.co_localsplusnames
            kw_i: i64 = 0
            kw_n: i64 = i64(kwonly)
            while kw_i < kw_n:
                kw_nm: ptr = PyTuple(varnames).ob_item[i64(argcount) + kw_i]
                incref(kw_nm, tid)
                PyTuple(kwnames).ob_item[kw_i] = kw_nm
                kw_i += 1

    res: ptr = NULL
    if ok:
        res = cpy.PyObject_Vectorcall(
            func_obj,
            args_o_buf + 8,
            u64(argcount) | u64(PY_VECTORCALL_ARGUMENTS_OFFSET),
            kwnames,
        )

    if kwnames != NULL:
        decref(kwnames, tid)
    m: i64 = n - 1
    while m >= 0:
        decref(load_ptr(args_o_buf, (m + 1) * 8), tid)
        m -= 1

    decref(func_obj, tid)
    return res


# cpy: Python/bytecodes.c:_LOAD_ATTR_PROPERTY_FRAME, Objects/descrobject.c:property_descr_get
@mir_fn
def ll_call_getter(tstate: ptr, caller: ptr, slot: ptr, fget: ptr, code_state: ptr) -> ptr:
    cs = RtCodeState(code_state)
    code: ptr = cs.code
    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    if unlikely(
            PyFunction(fget).func_code != code or
            not _func_is_plain(fget) or
            not _has_stack_space(tstate, PyCode(code).co_framesize),
    ):
        owner: sr = load_sr(slot, 0)
        res: ptr = cpy.PyObject_CallOneArg(fget, sr_as_obj_borrow(owner))
        store_sr(slot, 0, u64(STACKREF_NULL))
        PyFrame(caller).stackpointer = slot
        sr_close(owner, tid)
        return res

    callee: ptr = _ll_frame_push(tstate, sr_new(fget, tid), code, cs.framesize, cs.nlocalsplus, 1, caller, tid)
    store_sr(callee + FRAME_LOCALSPLUS_OFF, 0, load_sr(slot, 0))
    PyFrame(caller).stackpointer = slot
    return call_ptr(ptr(RT_EVAL_PUSHED_FRAME_KNOWN_ADDR), ptr, (ptr, tstate), (ptr, callee), (ptr, code_state))


# cpy: Objects/typeobject.c:slot_tp_getattr_hook
@mir_fn
def ll_getattr_hook_fallback(owner: ptr, name: ptr, ga: ptr, tid: u64) -> ptr:
    if cpy.PyErr_ExceptionMatches(ptr(ATTR_ERROR_ADDR)) == 0:
        return NULL

    saved: ptr = cpy.PyErr_GetRaisedException()
    decref(saved, tid)
    tp: ptr = PyObj(owner).ob_type
    callee: ptr = ga
    incref(callee, tid)
    if PyObj(callee).ob_type == FUNC_TYPE_ADDR:
        vargs: ptr = stack_alloc(16)
        store_ptr(vargs, 0, owner)
        store_ptr(vargs, 8, name)
        res: ptr = cpy.PyObject_Vectorcall(callee, vargs, u64(2), NULL)
        decref(callee, tid)
        return res

    dg: ptr = PyType(PyObj(callee).ob_type).tp_descr_get
    if dg != NULL:
        bound: ptr = call_ptr(dg, ptr, (ptr, callee), (ptr, owner), (ptr, tp))
        decref(callee, tid)
        if bound == NULL:
            return NULL
        callee = bound

    res2: ptr = cpy.PyObject_CallOneArg(callee, name)
    decref(callee, tid)
    return res2


# cpy: Python/bytecodes.c:_LOAD_ATTR_PROPERTY_FRAME, Objects/typeobject.c:slot_mp_subscript
@mir_fn
def ll_call_dunder(
        tstate: ptr,
        caller: ptr,
        args: ptr,
        nargs: i32,
        fget: ptr,
        code_state: ptr,
        getattr_descr: ptr,
) -> ptr:
    cs = RtCodeState(code_state)
    code: ptr = cs.code
    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    res: ptr = NULL
    if unlikely(
            PyFunction(fget).func_code != code or
            not _func_is_plain(fget) or
            not _has_stack_space(tstate, PyCode(code).co_framesize) or
            PyCode(code).co_argcount != nargs or
            PyCode(code).co_kwonlyargcount != 0,
    ):
        obj_buf: ptr = stack_alloc(24)
        i: i64 = 0
        n: i64 = i64(nargs)
        while i < n:
            store_ptr(obj_buf, i * 8, sr_as_obj_borrow(load_sr(args, i * 8)))
            i += 1

        res = cpy.PyObject_Vectorcall(fget, obj_buf, u64(n), NULL)
    else:
        callee: ptr = _ll_frame_push(
            tstate, sr_new(fget, tid), code, cs.framesize, cs.nlocalsplus, nargs, caller, tid,
        )
        j: i64 = 0
        nj: i64 = i64(nargs)
        while j < nj:
            store_sr(callee + FRAME_LOCALSPLUS_OFF, j * 8, sr_new(sr_as_obj_borrow(load_sr(args, j * 8)), tid))
            j += 1

        res = call_ptr(ptr(RT_EVAL_PUSHED_FRAME_KNOWN_ADDR), ptr, (ptr, tstate), (ptr, callee), (ptr, code_state))

    if unlikely(res == NULL and getattr_descr != NULL):
        owner_obj: ptr = sr_as_obj_borrow(load_sr(args, 0))
        name_obj: ptr = sr_as_obj_borrow(load_sr(args, 8))
        res = stub_call(ll_getattr_hook_fallback, owner_obj, name_obj, getattr_descr, tid)

    return res


# cpy: Objects/typeobject.c:slot_sq_contains
@mir_fn
def ll_result_to_bool(res: ptr, negate: i32, tid: u64) -> i32:
    if likely(res == ptr(TRUE_ADDR)):
        return 0 if negate != 0 else 1
    if likely(res == ptr(FALSE_ADDR)):
        return 1 if negate != 0 else 0

    rc: i32 = cpy.PyObject_IsTrue(res)
    decref(res, tid)
    if unlikely(rc < 0):
        return -1
    return (1 if rc == 0 else 0) if negate != 0 else (1 if rc != 0 else 0)


# cpy: Objects/typeobject.c:slot_sq_length, Objects/abstract.c:PyObject_Size
@mir_fn
def ll_validate_len_ref(res: ptr, tid: u64) -> ptr:
    if likely(PyObj(res).ob_type == INT_TYPE_ADDR):
        tag: u64 = PyLong(res).lv_tag
        if likely((tag & u64(SIGN_MASK)) != u64(2) and tag < u64((BOTH_COMPACT_LIMIT >> 1) * 3)):
            return res

    idx: ptr = cpy.PyNumber_Index(res)
    decref(res, tid)
    if unlikely(idx == NULL):
        return NULL
    n: i64 = cpy.PyNumber_AsSsize_t(idx, ptr(OVERFLOW_ERROR_ADDR))
    decref(idx, tid)
    if unlikely(n == -1 and cpy.PyErr_Occurred() != NULL):
        return NULL
    if unlikely(n < 0):
        cpy.PyErr_SetString(ptr(VALUE_ERROR_ADDR), ptr(ERR_LEN_NEG_ADDR))
        return NULL
    return cpy.PyLong_FromSsize_t(n)


##
# Attribute lookup & special-method lookup stubs


# cpy: Python/bytecodes.c:_LOAD_ATTR, Objects/object.c:PyObject_GetAttr
@mir_fn
def ll_getattr(tstate: ptr, frame: ptr, owner: ptr, oparg: u32) -> ptr:
    code: ptr = _frame_code(frame)
    name: ptr = PyTuple(PyCode(code).co_names).ob_item[i64(oparg >> u32(1))]
    res: ptr = cpy.PyObject_GetAttr(owner, name)
    if unlikely(load_i32(ptr(RT_DIAG_ATTR_MISSES_ADDR), 0) != 0):
        bc: ptr = _frame_bytecode(frame, code)
        off_bytes: i64 = i64(PyFrame(frame).instr_ptr - bc)
        call_ptr(ptr(RT_COUNT_ATTR_MISS_ADDR), None, (ptr, code), (i64, off_bytes))

    return res


# Write-once 8-slot x 3-word per-site polymorphic LOAD_ATTR cache (`SiteWords(25)` = 200 bytes):
#   slot i at `words + i * 24` : w0 (release-published meta), w1 (aux ptr/val), w2 (aux flags/keys_ver)
#   lock byte at `words + 192`, atomic u32 `fills` counter at `words + 196`.
# Slots transition strictly `0 -> final_w0` via release store, so an acquire load seeing `w0 >> 32 == ver`
# guarantees `w1`/`w2` are immutable forever with zero tearing and zero read-side locks.
# cpy: Python/bytecodes.c:_LOAD_ATTR_INSTANCE_VALUE, Python/bytecodes.c:_LOAD_ATTR_SLOT
# cpy: Python/bytecodes.c:_LOAD_ATTR_NONDESCRIPTOR_WITH_VALUES, Objects/object.c:_PyObject_GenericGetAttrWithDict
@mir_inline
def _attr_site_eval(
        owner: ptr,
        tp: ptr,
        name: ptr,
        ver: u32,
        w0: u64,
        w1: u64,
        w2: u64,
        tid: u64,
        is_frameless: bool_,
) -> ptr:
    kind: u32 = u32(w0 & u64(0xf))
    if kind == u32(ATTR_INLINE):
        val_off: i64 = i64((w0 >> u64(16)) & u64(0xffff))
        valid_off: i64 = i64((w0 >> u64(4)) & u64(0xfff))
        if atomic_load_u8_relaxed(owner, valid_off) != u8(0):
            slot_in: ptr = owner + val_off
            v_in: ptr = atomic_load_ptr_acquire(slot_in)
            if v_in != NULL:
                got_in: ptr = sr_try_new_compare_strong(slot_in, v_in, tid)
                if got_in != NULL:
                    return got_in
                return ptr(1) if is_frameless else NULL
            if w1 != u64(0) and atomic_load_u8_relaxed(owner, valid_off) != u8(0):
                if (w2 & u64(1)) != u64(0):
                    return ptr(w1)
                if PyType(tp).tp_version_tag == ver:
                    incref(ptr(w1), tid)
                    return ptr(w1)
            return NULL

        got_md: ptr = stub_call(ll_load_managed_dict, owner, name, NULL, tid)
        if u64(got_md) > u64(1):
            return got_md
        if got_md == ptr(1) and w1 != u64(0):
            if (w2 & u64(1)) != u64(0):
                return ptr(w1)
            if PyType(tp).tp_version_tag == ver:
                incref(ptr(w1), tid)
                return ptr(w1)
        return NULL

    if kind == u32(ATTR_SLOT):
        slot_sl: ptr = owner + i64((w0 >> u64(16)) & u64(0xffff))
        v_sl: ptr = atomic_load_ptr_acquire(slot_sl)
        if v_sl != NULL:
            got_sl: ptr = sr_try_new_compare_strong(slot_sl, v_sl, tid)
            if got_sl != NULL:
                return got_sl
            return ptr(1) if is_frameless else NULL
        return NULL

    if kind == u32(ATTR_CLASS):
        val_c: ptr = ptr(w1)
        valid_off_c: i64 = i64((w0 >> u64(4)) & u64(0xfff))
        ok_c: bool_ = True
        if valid_off_c != 0:
            if atomic_load_u8_relaxed(owner, valid_off_c) != u8(0):
                keys_c: ptr = load_ptr(tp, HEAPTYPE_CACHED_KEYS_OFF)
                if unlikely(
                    keys_c == NULL or
                    PyDictKeys(keys_c).dk_version != u32(w2) or
                    atomic_load_u8_relaxed(owner, valid_off_c) == u8(0),
                ):
                    ok_c = False
            else:
                got_ov: ptr = stub_call(ll_load_managed_dict, owner, name, NULL, tid)
                if u64(got_ov) > u64(1):
                    return got_ov
                if got_ov != ptr(1):
                    ok_c = False
        if ok_c:
            if (w0 & u64(ATTR_CLASS_IMMORTAL_BIT)) != u64(0):
                return val_c
            if PyType(tp).tp_version_tag == ver:
                incref(val_c, tid)
                return val_c
        return NULL

    if kind == u32(ATTR_DICT):
        valid_off_d: i64 = i64((w0 >> u64(4)) & u64(0xfff))
        if atomic_load_u8_relaxed(owner, valid_off_d) == u8(0):
            got_d: ptr = stub_call(ll_load_managed_dict, owner, name, NULL, tid)
            if u64(got_d) > u64(1):
                return got_d
        return NULL

    return NULL


# cpy: none (PAAL write-once per-site attribute cache insertion)
@mir_inline
def _attr_site_insert(words: ptr, nw0: u64, nw1: u64, nw2: u64) -> None:
    if casb(words + 192, 0, 1):
        fills: u32 = atomic_load_u32_relaxed(words, 196)
        if fills < u32(32):
            atomic_store_u32_relaxed(words, 196, fills + u32(1))
        if nw0 != u64(0):
            nver: u32 = u32(nw0 >> u64(32))
            i0: i64 = i64((nver ^ (nver >> u32(5))) & u32(7))
            s0: ptr = words + i0 * 24
            cur0: u64 = atomic_load_u64_relaxed(s0)
            if cur0 == u64(0):
                store_u64(s0, 8, nw1)
                store_u64(s0, 16, nw2)
                atomic_store_u64_release(s0, nw0)
            elif u32(cur0 >> u64(32)) != nver:
                i1: i64 = (i0 + 1) & 7
                s1: ptr = words + i1 * 24
                cur1: u64 = atomic_load_u64_relaxed(s1)
                if cur1 == u64(0):
                    store_u64(s1, 8, nw1)
                    store_u64(s1, 16, nw2)
                    atomic_store_u64_release(s1, nw0)
        atomic_store_u8_release(words + 192, u8(0))


# cpy: Python/bytecodes.c:_LOAD_ATTR_INSTANCE_VALUE, Python/bytecodes.c:_LOAD_ATTR_SLOT
@mir_fn
def ll_getattr_site(tstate: ptr, frame: ptr, owner: ptr, oparg: u32, words: ptr) -> ptr:
    code: ptr = _frame_code(frame)
    if unlikely(load_i32(ptr(RT_DIAG_ATTR_MISSES_ADDR), 0) != 0):
        bc: ptr = _frame_bytecode(frame, code)
        off_bytes: i64 = i64(PyFrame(frame).instr_ptr - bc)
        call_ptr(ptr(RT_COUNT_ATTR_MISS_ADDR), None, (ptr, code), (i64, off_bytes))

    name: ptr = PyTuple(PyCode(code).co_names).ob_item[i64(oparg >> u32(1))]
    if name == ptr(STR_CLASS_ADDR):
        cls: ptr = stub_call(ll_load_class, owner)
        if cls != NULL:
            return cls

    tp: ptr = PyObj(owner).ob_type
    ver: u32 = PyType(tp).tp_version_tag
    same_ver: bool_ = False
    if ver != u32(0):
        idx0: i64 = i64((ver ^ (ver >> u32(5))) & u32(7))
        slot: ptr = words + idx0 * 24
        w0: u64 = atomic_load_u64_acquire(slot)
        if u32(w0 >> u64(32)) != ver and w0 != u64(0):
            slot = words + ((idx0 + 1) & 7) * 24
            w0 = atomic_load_u64_acquire(slot)
        if u32(w0 >> u64(32)) == ver:
            same_ver = True
            tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
            hit: ptr = _attr_site_eval(
                owner,
                tp,
                name,
                ver,
                w0,
                load_u64(slot, 8),
                load_u64(slot, 16),
                tid,
                False,
            )
            if hit != NULL:
                return hit

    res: ptr = cpy.PyObject_GetAttr(owner, name)
    if res != NULL and not same_ver and PyObj(owner).ob_type == tp:
        if atomic_load_u32_relaxed(words, 196) < u32(32):
            aux: ptr = stack_alloc(16)
            nw0: u64 = call_ptr(
                ptr(RT_PLAN_ATTR_SITE_ADDR),
                u64,
                (ptr, tp),
                (ptr, name),
                (ptr, aux),
                (ptr, aux + 8),
            )
            _attr_site_insert(words, nw0, load_u64(aux, 0), load_u64(aux, 8))

    return res


# cpy: Python/bytecodes.c:_LOAD_ATTR_INSTANCE_VALUE, Python/bytecodes.c:_LOAD_ATTR_SLOT
@mir_fn
def ll_getattr_site_frameless(owner: ptr, name: ptr, words: ptr, tid: u64) -> ptr:
    """
    Pure non-Python 8-slot x 3-word write-once attribute site cache for frameless entries: returns owned object,
    `ptr(1)` for a transient race (soft deopt), or `NULL` for an unplannable/missing site (hard deopt).
    """

    if name == ptr(STR_CLASS_ADDR):
        cls: ptr = stub_call(ll_load_class, owner)
        if cls != NULL:
            return cls

    tp: ptr = PyObj(owner).ob_type
    ver: u32 = PyType(tp).tp_version_tag
    if unlikely(ver == u32(0)):
        return NULL

    idx0: i64 = i64((ver ^ (ver >> u32(5))) & u32(7))
    slot: ptr = words + idx0 * 24
    w0: u64 = atomic_load_u64_acquire(slot)
    if u32(w0 >> u64(32)) != ver and w0 != u64(0):
        slot = words + ((idx0 + 1) & 7) * 24
        w0 = atomic_load_u64_acquire(slot)

    w1: u64 = u64(0)
    w2: u64 = u64(0)
    if unlikely(u32(w0 >> u64(32)) != ver):
        if unlikely(atomic_load_u32_relaxed(words, 196) >= u32(32)):
            return NULL
        aux: ptr = stack_alloc(16)
        w0 = call_ptr(
            ptr(RT_PLAN_ATTR_SITE_ADDR),
            u64,
            (ptr, tp),
            (ptr, name),
            (ptr, aux),
            (ptr, aux + 8),
        )
        w1 = load_u64(aux, 0)
        w2 = load_u64(aux, 8)
        _attr_site_insert(words, w0, w1, w2)
        if unlikely(w0 == u64(0)):
            return NULL
        if unlikely(u32(w0 >> u64(32)) != ver):
            return ptr(1)
    else:
        w1 = load_u64(slot, 8)
        w2 = load_u64(slot, 16)

    return _attr_site_eval(owner, tp, name, ver, w0, w1, w2, tid, True)


# cpy: none (PAAL write-once 8-slot x 4-word per-site `(ver, immortal_name)` cache insertion)
@mir_inline
def _obj_getattr_site_insert(words: ptr, name: ptr, nw0: u64, nw1: u64, nw2: u64) -> None:
    if casb(words + 256, 0, 1):
        fills: u32 = atomic_load_u32_relaxed(words, 260)
        if fills < u32(32):
            atomic_store_u32_relaxed(words, 260, fills + u32(1))
        if nw0 != u64(0):
            nver: u32 = u32(nw0 >> u64(32))
            nh: u32 = nver ^ (nver >> u32(5)) ^ u32(u64(name) >> u64(4)) ^ u32(u64(name) >> u64(11))
            i0: i64 = i64(nh & u32(7))
            p: i64 = 0
            while p < 4:
                s: ptr = words + ((i0 + p) & 7) * 32
                cur: u64 = atomic_load_u64_relaxed(s)
                if cur == u64(0):
                    store_ptr(s, 8, name)
                    store_u64(s, 16, nw1)
                    store_u64(s, 24, nw2)
                    atomic_store_u64_release(s, nw0)
                    break
                if u32(cur >> u64(32)) == nver and load_ptr(s, 8) == name:
                    break
                p += 1
        atomic_store_u8_release(words + 256, u8(0))


# cpy: Objects/object.c:PyObject_GenericGetAttr
@mir_fn
def ll_object_getattribute_fast(owner: ptr, name: ptr, words: ptr, tid: u64) -> ptr:
    """
    Lock-free 8-slot x 4-word (`SiteWords(33)`) per-site cache for `object.__getattribute__(owner, name)` keyed by
    `(tp_version_tag, immortal_name)`: returns owned `PyObject *` on hit, or `NULL` on miss (no Python run).
    """

    tp: ptr = PyObj(owner).ob_type
    ver: u32 = PyType(tp).tp_version_tag
    if likely(ver != u32(0)):
        h: u32 = ver ^ (ver >> u32(5)) ^ u32(u64(name) >> u64(4)) ^ u32(u64(name) >> u64(11))
        idx0: i64 = i64(h & u32(7))
        p: i64 = 0
        while p < 4:
            slot: ptr = words + ((idx0 + p) & 7) * 32
            w0: u64 = atomic_load_u64_acquire(slot)
            if w0 == u64(0):
                break
            if u32(w0 >> u64(32)) == ver and load_ptr(slot, 8) == name:
                return _attr_site_eval(
                    owner,
                    tp,
                    name,
                    ver,
                    w0,
                    load_u64(slot, 16),
                    load_u64(slot, 24),
                    tid,
                    False,
                )
            p += 1

    if unlikely(
            atomic_load_u32_relaxed(words, 260) >= u32(32) or
            PyObj(name).ob_type != ptr(UNICODE_TYPE_ADDR),
    ):
        return NULL

    aux: ptr = stack_alloc(16)
    nw0: u64 = call_ptr(
        ptr(RT_PLAN_ATTR_SITE_EX_ADDR),
        u64,
        (ptr, tp),
        (ptr, name),
        (u32, u32(PLAN_ATTR_DIRECT_GENERIC | PLAN_ATTR_REQUIRE_IMMORTAL_NAME)),
        (ptr, aux),
        (ptr, aux + 8),
    )
    if unlikely(nw0 == u64(0)):
        _obj_getattr_site_insert(words, name, u64(0), u64(0), u64(0))
        return NULL

    nw1: u64 = load_u64(aux, 0)
    nw2: u64 = load_u64(aux, 8)
    nver: u32 = u32(nw0 >> u64(32))
    hit: ptr = _attr_site_eval(owner, tp, name, nver, nw0, nw1, nw2, tid, False)
    if hit != NULL:
        _obj_getattr_site_insert(words, name, nw0, nw1, nw2)
        return hit

    return NULL


# cpy: none (PAAL write-once 8-slot x 3-word per-site attribute cache insertion with 4-way probing)
@mir_inline
def _attr_site_insert4(words: ptr, nw0: u64, nw1: u64, nw2: u64) -> None:
    if casb(words + 192, 0, 1):
        fills: u32 = atomic_load_u32_relaxed(words, 196)
        if fills < u32(32):
            atomic_store_u32_relaxed(words, 196, fills + u32(1))
        if nw0 != u64(0):
            nver: u32 = u32(nw0 >> u64(32))
            i0: i64 = i64((nver ^ (nver >> u32(5))) & u32(7))
            p: i64 = 0
            while p < 4:
                s: ptr = words + ((i0 + p) & 7) * 24
                cur: u64 = atomic_load_u64_relaxed(s)
                if cur == u64(0):
                    store_u64(s, 8, nw1)
                    store_u64(s, 16, nw2)
                    atomic_store_u64_release(s, nw0)
                    break
                if u32(cur >> u64(32)) == nver:
                    break
                p += 1
        atomic_store_u8_release(words + 192, u8(0))


# cpy: Python/bltinmodule.c:builtin_getattr, Objects/object.c:PyObject_GetOptionalAttr
@mir_inline
def _getattr3_eval(
        owner: ptr,
        tp: ptr,
        name: ptr,
        default_obj: ptr,
        ver: u32,
        w0: u64,
        w1: u64,
        w2: u64,
        tid: u64,
) -> ptr:
    kind: u32 = u32(w0 & u64(0xf))
    if kind == u32(ATTR_ABSENT):
        if (w0 & u64(ATTR_ABSENT_LAZY_DICT_BIT)) != u64(0):
            dict_off: i64 = i64((w0 >> u64(4)) & u64(0xfff))
            if atomic_load_ptr_acquire(owner + dict_off) == NULL:
                incref(default_obj, tid)
                return default_obj
            return stub_call(ll_load_dict_at_offset, owner, dict_off, name, default_obj, tid)

        valid_off_a: i64 = i64((w0 >> u64(4)) & u64(0xfff))
        if valid_off_a == 0:
            incref(default_obj, tid)
            return default_obj

        if likely(atomic_load_u8_relaxed(owner, valid_off_a) != u8(0)):
            keys_a: ptr = load_ptr(tp, HEAPTYPE_CACHED_KEYS_OFF)
            if likely(
                keys_a != NULL and
                PyDictKeys(keys_a).dk_version == u32(w2) and
                atomic_load_u8_relaxed(owner, valid_off_a) != u8(0),
            ):
                incref(default_obj, tid)
                return default_obj
            return NULL

        return stub_call(ll_load_managed_dict, owner, name, default_obj, tid)

    return _attr_site_eval(owner, tp, name, ver, w0, w1, w2, tid, False)


# cpy: Python/bltinmodule.c:builtin_getattr, Objects/object.c:PyObject_GetOptionalAttr
@mir_fn
def ll_getattr3_fast(owner: ptr, name: ptr, default_obj: ptr, words: ptr, tid: u64) -> ptr:
    """
    Lock-free 8-slot x 3-word (`SiteWords(25)`) per-site cache for 3-arg `getattr(owner, const_name, default)`
    covering both present attributes (`ATTR_INLINE`/`ATTR_SLOT`/`ATTR_CLASS`/`ATTR_DICT`) and proven-absent
    attributes (`ATTR_ABSENT`): returns owned `PyObject *` on hit, or `NULL` on miss (no Python run).
    """

    tp: ptr = PyObj(owner).ob_type
    ver: u32 = PyType(tp).tp_version_tag
    if likely(ver != u32(0)):
        idx0: i64 = i64((ver ^ (ver >> u32(5))) & u32(7))
        p: i64 = 0
        while p < 4:
            slot: ptr = words + ((idx0 + p) & 7) * 24
            w0: u64 = atomic_load_u64_acquire(slot)
            if w0 == u64(0):
                break
            if u32(w0 >> u64(32)) == ver:
                return _getattr3_eval(
                    owner,
                    tp,
                    name,
                    default_obj,
                    ver,
                    w0,
                    load_u64(slot, 8),
                    load_u64(slot, 16),
                    tid,
                )
            p += 1

    if unlikely(atomic_load_u32_relaxed(words, 196) >= u32(32)):
        return NULL

    aux: ptr = stack_alloc(16)
    nw0: u64 = call_ptr(
        ptr(RT_PLAN_ATTR_SITE_EX_ADDR),
        u64,
        (ptr, tp),
        (ptr, name),
        (u32, u32(PLAN_ATTR_ALLOW_ABSENT)),
        (ptr, aux),
        (ptr, aux + 8),
    )
    if unlikely(nw0 == u64(0)):
        _attr_site_insert4(words, u64(0), u64(0), u64(0))
        return NULL

    nw1: u64 = load_u64(aux, 0)
    nw2: u64 = load_u64(aux, 8)
    nver: u32 = u32(nw0 >> u64(32))
    hit: ptr = _getattr3_eval(owner, tp, name, default_obj, nver, nw0, nw1, nw2, tid)
    if hit != NULL or u32(nw0 & u64(0xf)) == u32(ATTR_ABSENT):
        _attr_site_insert4(words, nw0, nw1, nw2)
    return hit


# cpy: Python/bltinmodule.c:builtin_getattr, Objects/object.c:PyObject_GetOptionalAttr
@mir_fn
def ll_getattr3_slow(owner: ptr, name: ptr, default_obj: ptr, tid: u64) -> ptr:
    out: ptr = stack_alloc(8)
    store_ptr(out, 0, NULL)
    rc: i32 = cpy.PyObject_GetOptionalAttr(owner, name, out)
    if likely(rc > i32(0)):
        return load_ptr(out, 0)
    if likely(rc == i32(0)):
        incref(default_obj, tid)
        return default_obj
    return NULL


# cpy: Objects/funcobject.c:_PyFunction_Vectorcall, Objects/codeobject.c:PyUnstable_Code_GetExtra
@mir_fn
def ll_resolve_frameless_call(
        tstate: ptr,
        entry_breaker: u64,
        callee: ptr,
        nargs: i32,
        out_func: ptr,
        out_self: ptr,
) -> ptr:
    """
    Resolve a dynamic positional call (`fn(*args)` or bound method) to its `fast_frameless_entry`:
    - returns `fast_frameless_entry` (> 1) and writes `out_func`/`out_self` on hit,
    - returns `ptr(1)` for a soft deopt (eval_breaker dirty or callee still warming/compiling, skip storm count),
    - returns `NULL` for a hard deopt (C callable, wrong arity, coroutine/gen, or settled non-frameless).
    """

    if unlikely(atomic_load_u64_relaxed(tstate, TSTATE_EVAL_BREAKER_OFF) != entry_breaker):
        return ptr(1)

    tp: ptr = PyObj(callee).ob_type
    func_o: ptr = NULL
    self_o: ptr = NULL
    want_args: i32 = nargs
    if likely(tp == ptr(FUNC_TYPE_ADDR)):
        func_o = callee
    elif tp == ptr(METHOD_TYPE_ADDR) and nargs < i32(7):
        m_func: ptr = load_ptr(callee, METHOD_FUNC_OFF)
        if unlikely(PyObj(m_func).ob_type != ptr(FUNC_TYPE_ADDR)):
            return NULL
        func_o = m_func
        self_o = load_ptr(callee, METHOD_SELF_OFF)
        want_args = nargs + i32(1)
    else:
        return NULL

    if unlikely(not _func_is_plain(func_o)):
        return NULL
    code: ptr = PyFunction(func_o).func_code
    co = PyCode(code)
    if unlikely(
            co.co_argcount != want_args or
            co.co_kwonlyargcount != i32(0) or
            (co.co_flags & i32(CO_GEN_CORO_MASK | CO_VARARGS_VARKW_MASK)) != i32(0),
    ):
        return NULL

    extra: ptr = atomic_load_ptr_acquire(code + CODE_EXTRA_OFF)
    idx: i64 = load_i64(ptr(CODE_EXTRA_INDEX_ADDR), 0)
    if unlikely(extra == NULL or idx < 0 or u64(idx) >= load_u64(extra, CODE_EXTRA_SIZE_OFF)):
        return ptr(1)
    cs: ptr = atomic_load_ptr_acquire(extra + CODE_EXTRA_ENTRIES_OFF + idx * 8)
    if unlikely(cs == NULL):
        return ptr(1)
    fl: ptr = atomic_load_ptr_acquire(cs + CODE_STATE_FAST_FRAMELESS_OFF)
    if likely(fl != NULL):
        store_ptr(out_func, 0, func_o)
        store_ptr(out_self, 0, self_o)
        return fl

    st_code: i32 = atomic_load_i32_relaxed(cs, CODE_STATE_STATUS_OFF)
    if st_code == i32(CODE_STATE_FAILED):
        return NULL
    if (
            st_code == i32(CODE_STATE_READY) and
            atomic_load_u64_relaxed(cs, CODE_STATE_TIER_UP_AT_OFF) == u64(0) and
            atomic_load_ptr_acquire(cs + CODE_STATE_ENTRY_OFF) != NULL
    ):
        return NULL
    return ptr(1)


# cpy: Python/bytecodes.c:_LOAD_SPECIAL, Python/ceval.c:_Py_SpecialMethods
@mir_fn
def ll_load_special(tstate: ptr, method_and_self: ptr, oparg: i32) -> i32:
    entry: ptr = ptr(SPECIAL_METHODS_ADDR) + i64(oparg) * SPECIAL_METHOD_SIZE
    name: ptr = load_ptr(entry, SPECIAL_METHOD_NAME_OFF)
    err: i32 = cpy.PyObject_LookupSpecialMethod(name, method_and_self)
    if err <= 0:
        if err == 0:
            owner: ptr = sr_as_obj_borrow(load_sr(method_and_self, 8))
            can_sug: i32 = cpy.PyEval_SpecialMethodCanSuggest(owner, oparg)
            errfmt: ptr = (
                load_ptr(entry, SPECIAL_METHOD_SUG_OFF)
                if can_sug != 0
                else load_ptr(entry, SPECIAL_METHOD_ERR_OFF)
            )
            if (
                    load_u8(errfmt, 0) == u8(39) and
                    load_u8(errfmt, 1) == u8(37) and
                    load_u8(errfmt, 2) == u8(84)
            ):
                s_suf: ptr = cpy.PyUnicode_FromString(errfmt + 3)
                if s_suf != NULL:
                    fqn: ptr = cpy.PyType_GetFullyQualifiedName(PyObj(owner).ob_type)
                    if fqn != NULL:
                        parts: ptr = stack_alloc(24)
                        store_ptr(parts, 0, ptr(ERR_QUOTE_ADDR))
                        store_ptr(parts, 8, fqn)
                        store_ptr(parts, 16, s_suf)
                        msg: ptr = cpy.PyUnicode_JoinArray(ptr(EMPTY_STR_ADDR), parts, 3)
                        cpy.Py_DecRef(fqn)
                        if msg != NULL:
                            cpy.PyErr_SetObject(ptr(TYPE_ERROR_ADDR), msg)
                            cpy.Py_DecRef(msg)
                    else:
                        cpy.PyErr_Clear()
                        _set_type_err_wrap_cstr(ptr(ERR_QUOTE_ADDR), PyType(PyObj(owner).ob_type).tp_name, s_suf)
                    cpy.Py_DecRef(s_suf)
            else:
                cpy.PyErr_SetString(ptr(TYPE_ERROR_ADDR), errfmt)

        return -1

    return 1


##
# Iterator / generator / coroutine stepping & periodic eval-breaker stubs


# cpy: Python/bytecodes.c:_FOR_ITER, Python/ceval.c:_PyForIter_VirtualIteratorNext
@mir_fn
def ll_for_iter(tstate: ptr, frame: ptr, iter_sr: sr, idx_ptr: ptr) -> ptr:
    if load_u64(idx_ptr, 0) != u64(STACKREF_NULL):
        item_sr: sr = cpy.PyForIter_VirtualIteratorNext(tstate, frame, iter_sr, idx_ptr)
        if u64(item_sr) == u64(STACKREF_NULL) or u64(item_sr) == u64(STACKREF_ERROR):
            return NULL
        return sr_as_obj_steal(item_sr, load_u64(tstate, TSTATE_TID_OFF))

    iter_o: ptr = sr_as_obj_borrow(iter_sr)
    tp: ptr = PyObj(iter_o).ob_type
    if tp == ptr(GEN_TYPE_ADDR):
        out_slot: ptr = stack_alloc(8)
        how: i32 = call_ptr(
            ptr(RT_GEN_RESUME_ADDR),
            i32,
            (ptr, tstate),
            (ptr, iter_o),
            (ptr, NULL),
            (ptr, out_slot),
        )
        if how == 0:
            return load_ptr(out_slot, 0)

        if how != GEN_NOT_TAKEN:
            if how == 1:
                tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
                decref(load_ptr(out_slot, 0), tid)

            return NULL

    elif tp in (MAP_TYPE_ADDR, FILTER_TYPE_ADDR):
        return ll_for_iter_map_filter(tstate, iter_o, load_u64(tstate, TSTATE_TID_OFF))

    func: ptr = load_ptr(tp, TYPE_ITERNEXT_OFF)
    if unlikely(func == NULL):
        _set_type_err_wrap_cstr(ptr(ERR_QUOTE_ADDR), PyType(tp).tp_name, ptr(ERR_NOT_ITER_ADDR))
        return NULL

    next_o: ptr = call_ptr(func, ptr, (ptr, iter_o))
    if next_o == NULL and cpy.PyErr_Occurred() != NULL and cpy.PyErr_ExceptionMatches(ptr(STOP_ITER_ADDR)) != 0:
        cpy.PyErr_Clear()
    return next_o


# cpy: Python/bytecodes.c:_SEND, Objects/abstract.c:PyIter_Send, Objects/genobject.c:PyGen_am_send
@mir_fn
def ll_send(tstate: ptr, frame: ptr, receiver_sr: sr, idx_ptr: ptr, v: ptr, out: ptr) -> i32:
    if load_u64(idx_ptr, 0) != u64(STACKREF_NULL):
        if v == ptr(NONE_ADDR):
            item_sr: sr = cpy.PyForIter_VirtualIteratorNext(tstate, frame, receiver_sr, idx_ptr)
            if u64(item_sr) == u64(STACKREF_NULL):
                store_ptr(out, 0, ptr(NONE_ADDR))
                return 1
            if u64(item_sr) == u64(STACKREF_ERROR):
                return -1
            store_ptr(out, 0, sr_as_obj_steal(item_sr, load_u64(tstate, TSTATE_TID_OFF)))
            return 0

    receiver: ptr = sr_as_obj_borrow(receiver_sr)
    tp: ptr = PyObj(receiver).ob_type
    if tp == ptr(GEN_TYPE_ADDR) or tp == ptr(CORO_TYPE_ADDR):
        direct: i32 = call_ptr(
            ptr(RT_GEN_RESUME_ADDR),
            i32,
            (ptr, tstate),
            (ptr, receiver),
            (ptr, v),
            (ptr, out),
        )
        if direct != GEN_NOT_TAKEN:
            return direct
    am: ptr = PyType(tp).tp_as_async
    if am != NULL:
        am_send_fn: ptr = PyAsyncMethods(am).am_send
        if am_send_fn != NULL:
            how: i32 = call_ptr(am_send_fn, i32, (ptr, receiver), (ptr, v), (ptr, out))
            if how == PYGEN_NEXT:
                return 0
            if how == PYGEN_RETURN:
                return 1
            return -1

    res: ptr = NULL
    if v == ptr(NONE_ADDR) and cpy.PyIter_Check(receiver) != 0:
        iternext: ptr = load_ptr(tp, TYPE_ITERNEXT_OFF)
        res = call_ptr(iternext, ptr, (ptr, receiver))
    else:
        argv: ptr = stack_alloc(16)
        store_ptr(argv, 0, receiver)
        store_ptr(argv, 8, v)
        res = cpy.PyObject_VectorcallMethod(
            ptr(STR_SEND_ADDR),
            argv,
            u64(2) | u64(PY_VECTORCALL_ARGUMENTS_OFFSET),
            NULL,
        )

    if res != NULL:
        store_ptr(out, 0, res)
        return 0

    return 1 if cpy.PyGen_FetchStopIterationValue(out) == 0 else -1


# cpy: Include/internal/pycore_interpframe.h:_PyThreadState_UpdateLastProfiledFrame
@mir_inline
def _update_last_profiled_frame(tstate: ptr, frame: ptr, previous: ptr) -> None:
    if unlikely(load_ptr(tstate, TSTATE_LAST_PROFILED_FRAME_OFF) == frame):
        store_ptr(tstate, TSTATE_LAST_PROFILED_FRAME_OFF, previous)
        store_u64(
            tstate,
            TSTATE_LAST_PROFILED_FRAME_SEQ_OFF,
            load_u64(tstate, TSTATE_LAST_PROFILED_FRAME_SEQ_OFF) + u64(1),
        )


# cpy: Python/instrumentation.c:update_instrumentation_data, Python/bytecodes.c:_MAYBE_INSTRUMENT
@mir_inline
def _code_has_local_monitors(tstate: ptr, code: ptr) -> bool_:
    mon: ptr = atomic_load_ptr_relaxed(code, CODE_MONITORING_OFF)
    if unlikely(mon != NULL):
        mon_acq: ptr = atomic_load_ptr_acquire(code + CODE_MONITORING_OFF)
        civ: u64 = atomic_load_u64_acquire(code + CODE_INSTRUMENTATION_VERSION_OFF)
        tv: u64 = atomic_load_u64_relaxed(tstate, TSTATE_EVAL_BREAKER_OFF) & u64(EVAL_VERSION_MASK)
        if likely(civ != u64(0) and civ == tv):
            tools: ptr = mon_acq + MONITORING_LOCAL_TOOLS_OFF
            if unlikely((load_u64(tools, 0) | load_u64(tools, 8)) != u64(0)):
                return True
        elif stub_call(ll_code_local_monitors_active, tstate, code) != 0:
            return True
    return False


# cpy: Objects/codeobject.c:PyUnstable_Code_GetExtra, Include/internal/pycore_instruments.h:_PyCoMonitoringData
@mir_inline
def _gen_resolve_native(
        tstate: ptr,
        gen: ptr,
        extra_idx: i64,
        index: i64,
        cs_out: ptr,
        body_out: ptr,
        bc_out: ptr,
) -> bool_:
    frame: ptr = gen + GEN_IFRAME_OFF
    if unlikely(i64(load_i32(frame, FRAME_TLBC_INDEX_OFF)) != index):
        return False
    code: ptr = ptr(load_u64(frame, FRAME_EXECUTABLE_OFF) & u64(STACKREF_OBJ_MASK))
    if unlikely(_code_has_local_monitors(tstate, code)):
        return False

    extra: ptr = atomic_load_ptr_acquire(code + CODE_EXTRA_OFF)
    if unlikely(extra == NULL or load_i64(extra, CODE_EXTRA_SIZE_OFF) <= extra_idx):
        return False
    cs: ptr = atomic_load_ptr_acquire(extra + CODE_EXTRA_ENTRIES_OFF + extra_idx * 8)
    if unlikely(cs == NULL):
        return False
    body: ptr = atomic_load_ptr_acquire(cs + CODE_STATE_FAST_GEN_OFF)
    if unlikely(body == NULL):
        return False
    bc: ptr = code + CODE_BYTECODE_OFF
    if unlikely(index != 0):
        tlbc: ptr = atomic_load_ptr_acquire(code + CODE_TLBC_OFF)
        bc = load_ptr(tlbc, CODEARRAY_ENTRIES_OFF + index * 8)

    store_ptr(cs_out, 0, cs)
    store_ptr(body_out, 0, body)
    store_ptr(bc_out, 0, bc)
    return True


# cpy: Python/bytecodes.c:_YIELD_VALUE, Objects/genobject.c:gen_send_ex2
@mir_inline
def _yf_unwind_yielded(
        tstate: ptr,
        gens: ptr,
        ips: ptr,
        k: i64,
        orig_frame: ptr,
        orig_exc: ptr,
        orig_depth: i32,
) -> None:
    store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, orig_frame)
    store_ptr(tstate, TSTATE_EXC_INFO_OFF, orig_exc)
    store_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF, orig_depth)
    store_i32(tstate, TSTATE_GENERATOR_RETURN_KIND_OFF, i32(GENERATOR_YIELD))
    i: i64 = k - 1
    while i >= 0:
        gi: ptr = load_ptr(gens, i * 8)
        gf: ptr = gi + GEN_IFRAME_OFF
        prev_f: ptr = load_ptr(gf, FRAME_PREVIOUS_OFF)
        _update_last_profiled_frame(tstate, gf, prev_f)
        store_ptr(gf, FRAME_INSTR_PTR_OFF, load_ptr(ips, i * 8))
        store_ptr(gf, FRAME_PREVIOUS_OFF, NULL)
        store_ptr(gi + GEN_EXC_STATE_OFF, EXC_PREVIOUS_ITEM_OFF, NULL)
        atomic_store_u8_release(gi + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED_YIELD_FROM))
        i -= 1


# cpy: Python/bytecodes.c:END_SEND, Objects/genobject.c:gen_send_ex2
@mir_fn
def _paal_yf_depth1_ended(
        tstate: ptr,
        gen0: ptr,
        resume_ip: ptr,
        sub_cs: ptr,
        result: ptr,
        out: ptr,
) -> i32:
    """Cold completion/deopt/exception handler for depth-1 `ll_yf_step`."""

    frame0: ptr = gen0 + GEN_IFRAME_OFF
    sp0: ptr = load_ptr(frame0, FRAME_STACKPOINTER_OFF)
    sub: ptr = sr_as_obj_borrow(load_sr(sp0 - 16, 0))
    orig_frame: ptr = load_ptr(frame0, FRAME_PREVIOUS_OFF)
    orig_exc: ptr = load_ptr(gen0 + GEN_EXC_STATE_OFF, EXC_PREVIOUS_ITEM_OFF)
    how: i32 = rt.hir_send_ended(tstate, sub, sub_cs, result, out)
    if how == 0:
        _update_last_profiled_frame(tstate, frame0, orig_frame)
        store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, orig_frame)
        store_ptr(tstate, TSTATE_EXC_INFO_OFF, orig_exc)
        store_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF, load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF) + 1)
        store_i32(tstate, TSTATE_GENERATOR_RETURN_KIND_OFF, i32(GENERATOR_YIELD))
        store_ptr(frame0, FRAME_INSTR_PTR_OFF, resume_ip)
        store_ptr(frame0, FRAME_PREVIOUS_OFF, NULL)
        store_ptr(gen0 + GEN_EXC_STATE_OFF, EXC_PREVIOUS_ITEM_OFF, NULL)
        atomic_store_u8_release(gen0 + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED_YIELD_FROM))
        return 0

    if how == 1:
        store_ptr(frame0, FRAME_INSTR_PTR_OFF, resume_ip + 6)
        store_sr(sp0, 0, sr_steal(load_ptr(out, 0)))
        store_ptr(frame0, FRAME_STACKPOINTER_OFF, sp0 + 8)
        extra_idx: i64 = load_i64(ptr(CODE_EXTRA_INDEX_ADDR), 0)
        index: i64 = i64(load_i32(tstate, TSTATE_TLBC_INDEX_OFF))
        tmp_cs: ptr = stack_alloc(8)
        tmp_body: ptr = stack_alloc(8)
        tmp_bc: ptr = stack_alloc(8)
        if likely(
                extra_idx >= 0 and
                _breaker_clean(tstate) and
                _gen_resolve_native(tstate, gen0, extra_idx, index, tmp_cs, tmp_body, tmp_bc),
        ):
            cs0: ptr = load_ptr(tmp_cs, 0)
            body0: ptr = load_ptr(tmp_body, 0)
            bc0: ptr = load_ptr(tmp_bc, 0)
            tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
            tcs0: ptr = ll_tcs_get(tstate)
            d0: u64 = ll_tcs_push_code(tcs0, body0)
            res0: ptr = call_ptr(
                body0,
                ptr,
                (ptr, tstate),
                (ptr, frame0),
                (ptr, cs0),
                (u64, tid),
                (ptr, bc0),
            )
            ll_tcs_pop_code(tcs0, d0)
            store_i32(
                tstate,
                TSTATE_PY_RECURSION_REMAINING_OFF,
                load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF) + 1,
            )
            if likely(res0 != ptr(DEOPT_SENTINEL) and (u64(res0) & u64(YIELD_TAG)) != u64(0)):
                _update_last_profiled_frame(tstate, frame0, orig_frame)
                store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, orig_frame)
                store_ptr(tstate, TSTATE_EXC_INFO_OFF, orig_exc)
                store_i32(tstate, TSTATE_GENERATOR_RETURN_KIND_OFF, i32(GENERATOR_YIELD))
                store_ptr(frame0, FRAME_PREVIOUS_OFF, NULL)
                store_ptr(gen0 + GEN_EXC_STATE_OFF, EXC_PREVIOUS_ITEM_OFF, NULL)
                if (u64(res0) & u64(YIELD_FROM_TAG)) != u64(0):
                    atomic_store_u8_release(gen0 + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED_YIELD_FROM))
                else:
                    atomic_store_u8_release(gen0 + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED))
                store_ptr(out, 0, ptr(i64(res0) & i64(YIELD_BOTH_MASK)))
                return 0
            return rt.hir_send_ended(tstate, gen0, cs0, res0, out)

        tf0: i32 = _sync_frame_instrumentation(tstate, frame0)
        store_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF, load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF) + 1)
        store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, orig_frame)
        ev0: ptr = cpy.PyEval_EvalFrameDefault(tstate, frame0, tf0)
        store_ptr(out, 0, ev0)
        if ev0 == NULL:
            return -1
        return 0 if load_i32(tstate, TSTATE_GENERATOR_RETURN_KIND_OFF) == i32(GENERATOR_YIELD) else 1

    store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, orig_frame)
    store_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF, load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF) + 1)
    eres: ptr = cpy.PyEval_EvalFrameDefault(tstate, frame0, 1)
    store_ptr(out, 0, eres)
    if eres == NULL:
        return -1
    return 0 if load_i32(tstate, TSTATE_GENERATOR_RETURN_KIND_OFF) == i32(GENERATOR_YIELD) else 1


# cpy: Python/bytecodes.c:_SEND_GEN_FRAME, Python/bytecodes.c:_YIELD_VALUE, Objects/genobject.c:gen_send_ex2
@mir_fn
def _paal_yf_step_deep(tstate: ptr, gen0: ptr, out: ptr) -> i32:
    """Multi-level (depth >= 2) iterative `yield from` chain-walker for `ll_yf_step`."""

    extra_idx: i64 = load_i64(ptr(CODE_EXTRA_INDEX_ADDR), 0)
    if unlikely(extra_idx < 0):
        return 2
    if unlikely(not _breaker_clean(tstate)):
        return 2
    here: ptr = stack_alloc(8)
    if unlikely(u64(here) < load_u64(tstate, TSTATE_C_STACK_SOFT_LIMIT_OFF)):
        return 2
    orig_depth: i32 = load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF)
    depth: i32 = orig_depth
    if unlikely(depth <= 1):
        return 2
    index: i64 = i64(load_i32(tstate, TSTATE_TLBC_INDEX_OFF))
    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)

    tmp_cs: ptr = stack_alloc(8)
    tmp_body: ptr = stack_alloc(8)
    tmp_bc: ptr = stack_alloc(8)
    if unlikely(not _gen_resolve_native(tstate, gen0, extra_idx, index, tmp_cs, tmp_body, tmp_bc)):
        return 2
    cur: ptr = gen0
    cur_cs: ptr = load_ptr(tmp_cs, 0)
    cur_body: ptr = load_ptr(tmp_body, 0)
    cur_bc: ptr = load_ptr(tmp_bc, 0)
    cur_code: ptr = ptr(load_u64(gen0 + GEN_IFRAME_OFF, FRAME_EXECUTABLE_OFF) & u64(STACKREF_OBJ_MASK))

    gens: ptr = stack_alloc(YF_ARRAY_BYTES)
    ips: ptr = stack_alloc(YF_ARRAY_BYTES)
    states: ptr = stack_alloc(YF_ARRAY_BYTES)
    bodies: ptr = stack_alloc(YF_ARRAY_BYTES)
    bcs: ptr = stack_alloc(YF_ARRAY_BYTES)

    orig_frame: ptr = load_ptr(tstate, TSTATE_CURRENT_FRAME_OFF)
    orig_exc: ptr = load_ptr(tstate, TSTATE_EXC_INFO_OFF)
    cur_frame: ptr = orig_frame
    cur_exc: ptr = orig_exc
    k: i64 = 0

    walking: bool_ = True
    while walking and k < i64(YF_MAX_DEPTH) and depth > 1:
        if atomic_load_u8_relaxed(cur, GEN_FRAME_STATE_OFF) != u8(FRAME_SUSPENDED_YIELD_FROM):
            walking = False
        else:
            frame: ptr = cur + GEN_IFRAME_OFF
            resume_ip: ptr = load_ptr(frame, FRAME_INSTR_PTR_OFF)
            op0: u8 = atomic_load_u8_relaxed(resume_ip, 0)
            op1: u8 = atomic_load_u8_relaxed(resume_ip, 4)
            op2: u8 = atomic_load_u8_relaxed(resume_ip, 6)
            if unlikely(
                    (op0 != u8(OP_RESUME) and op0 != u8(OP_RESUME_CHECK)) or
                    op1 != u8(OP_JUMP_BACKWARD_NO_INTERRUPT) or
                    op2 != u8(OP_END_SEND),
            ):
                walking = False
            else:
                jump_arg: i64 = i64(atomic_load_u8_relaxed(resume_ip, 5))
                send_ip: ptr = resume_ip + 6 - jump_arg * 2
                send_op: u8 = atomic_load_u8_relaxed(send_ip, 0)
                if unlikely(send_op != u8(OP_SEND) and send_op != u8(OP_SEND_GEN)):
                    walking = False
                else:
                    sp: ptr = load_ptr(frame, FRAME_STACKPOINTER_OFF)
                    if unlikely(load_u64(sp - 8, 0) != u64(STACKREF_NULL)):
                        walking = False
                    else:
                        sub: ptr = sr_as_obj_borrow(load_sr(sp - 16, 0))
                        if unlikely(sub == NULL):
                            walking = False
                        else:
                            sub_tp: ptr = PyObj(sub).ob_type
                            if unlikely(
                                (sub_tp != ptr(GEN_TYPE_ADDR) and sub_tp != ptr(CORO_TYPE_ADDR)) or
                                (
                                    atomic_load_u8_relaxed(sub, GEN_FRAME_STATE_OFF) >=
                                    u8(FRAME_SUSPENDED_YIELD_FROM_LOCKED)
                                ),
                            ):
                                walking = False
                            else:
                                sub_frame: ptr = sub + GEN_IFRAME_OFF
                                sub_code: ptr = ptr(load_u64(sub_frame, FRAME_EXECUTABLE_OFF) & u64(STACKREF_OBJ_MASK))
                                same_code: bool_ = (
                                    sub_code == cur_code and
                                    i64(load_i32(sub_frame, FRAME_TLBC_INDEX_OFF)) == index
                                )
                                if likely(same_code):
                                    next_cs: ptr = cur_cs
                                    next_body: ptr = cur_body
                                    next_bc: ptr = cur_bc
                                    resolved: bool_ = True
                                else:
                                    resolved = _gen_resolve_native(
                                        tstate, sub, extra_idx, index, tmp_cs, tmp_body, tmp_bc,
                                    )
                                    next_cs = load_ptr(tmp_cs, 0)
                                    next_body = load_ptr(tmp_body, 0)
                                    next_bc = load_ptr(tmp_bc, 0)

                                if unlikely(
                                        not resolved or
                                        not casb(
                                            cur + GEN_FRAME_STATE_OFF,
                                            FRAME_SUSPENDED_YIELD_FROM,
                                            FRAME_EXECUTING,
                                        ),
                                ):
                                    walking = False
                                else:
                                    store_ptr(gens, k * 8, cur)
                                    store_ptr(ips, k * 8, resume_ip)
                                    store_ptr(states, k * 8, cur_cs)
                                    store_ptr(bodies, k * 8, cur_body)
                                    store_ptr(bcs, k * 8, cur_bc)
                                    store_ptr(frame, FRAME_INSTR_PTR_OFF, send_ip)
                                    store_ptr(frame, FRAME_PREVIOUS_OFF, cur_frame)
                                    cur_frame = frame
                                    exc_st: ptr = cur + GEN_EXC_STATE_OFF
                                    store_ptr(exc_st, EXC_PREVIOUS_ITEM_OFF, cur_exc)
                                    cur_exc = exc_st
                                    depth -= 1
                                    k += 1
                                    cur = sub
                                    cur_code = sub_code
                                    cur_cs = next_cs
                                    cur_body = next_body
                                    cur_bc = next_bc

    if unlikely(k == 0):
        return 2

    # Claim leaf `cur` atomically before touching its stack/links.
    leaf_st: u8 = atomic_load_u8_relaxed(cur, GEN_FRAME_STATE_OFF)
    claimed: bool_ = False
    if leaf_st == u8(FRAME_SUSPENDED):
        claimed = casb(cur + GEN_FRAME_STATE_OFF, FRAME_SUSPENDED, FRAME_EXECUTING)
    elif leaf_st == u8(FRAME_CREATED):
        claimed = casb(cur + GEN_FRAME_STATE_OFF, FRAME_CREATED, FRAME_EXECUTING)
    elif leaf_st == u8(FRAME_SUSPENDED_YIELD_FROM):
        claimed = casb(cur + GEN_FRAME_STATE_OFF, FRAME_SUSPENDED_YIELD_FROM, FRAME_EXECUTING)
    if unlikely(not claimed):
        _yf_unwind_yielded(tstate, gens, ips, k, orig_frame, orig_exc, orig_depth)
        return 2

    # Push None onto leaf `cur` and link it into `tstate`.
    lframe: ptr = cur + GEN_IFRAME_OFF
    lsp: ptr = load_ptr(lframe, FRAME_STACKPOINTER_OFF)
    store_sr(lsp, 0, u64(STACKREF_NONE))
    store_ptr(lframe, FRAME_STACKPOINTER_OFF, lsp + 8)
    store_ptr(lframe, FRAME_PREVIOUS_OFF, cur_frame)
    lexc: ptr = cur + GEN_EXC_STATE_OFF
    store_ptr(lexc, EXC_PREVIOUS_ITEM_OFF, cur_exc)
    store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, lframe)
    store_ptr(tstate, TSTATE_EXC_INFO_OFF, lexc)
    store_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF, depth - 1)
    tcs_yf: ptr = ll_tcs_get(tstate)

    while True:
        # Refresh `fast_gen_entry` & eval breaker before resuming a popped parent (leaf was just validated).
        live_body: ptr = atomic_load_ptr_acquire(cur_cs + CODE_STATE_FAST_GEN_OFF)
        if likely(
                live_body != NULL and
                _breaker_clean(tstate),
        ):
            d_yf: u64 = ll_tcs_push_code(tcs_yf, live_body)
            result: ptr = call_ptr(
                live_body,
                ptr,
                (ptr, tstate),
                (ptr, lframe),
                (ptr, cur_cs),
                (u64, tid),
                (ptr, cur_bc),
            )
            ll_tcs_pop_code(tcs_yf, d_yf)
            d_after: i32 = load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF) + 1
            store_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF, d_after)
            if likely(result != ptr(DEOPT_SENTINEL) and (u64(result) & u64(YIELD_TAG)) != u64(0)):
                _update_last_profiled_frame(tstate, lframe, load_ptr(lframe, FRAME_PREVIOUS_OFF))
                _yf_unwind_yielded(tstate, gens, ips, k, orig_frame, orig_exc, orig_depth)
                store_ptr(lframe, FRAME_PREVIOUS_OFF, NULL)
                store_ptr(cur + GEN_EXC_STATE_OFF, EXC_PREVIOUS_ITEM_OFF, NULL)
                if (u64(result) & u64(YIELD_FROM_TAG)) != u64(0):
                    atomic_store_u8_release(cur + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED_YIELD_FROM))
                else:
                    atomic_store_u8_release(cur + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED))
                store_ptr(out, 0, ptr(i64(result) & i64(YIELD_BOTH_MASK)))
                return 0

            how: i32 = rt.hir_send_ended(tstate, cur, cur_cs, result, out)
        else:
            tf_ev: i32 = _sync_frame_instrumentation(tstate, lframe)
            d_ev: i32 = load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF) + 1
            store_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF, d_ev)
            store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, load_ptr(lframe, FRAME_PREVIOUS_OFF))
            ev_res: ptr = cpy.PyEval_EvalFrameDefault(tstate, lframe, tf_ev)
            store_ptr(out, 0, ev_res)
            if ev_res == NULL:
                how = -1

            elif load_i32(tstate, TSTATE_GENERATOR_RETURN_KIND_OFF) == i32(GENERATOR_YIELD):
                how = 0

            else:
                how = 1

        if how == 0:
            _yf_unwind_yielded(tstate, gens, ips, k, orig_frame, orig_exc, orig_depth)
            return 0

        if how == 1:
            if k == 0:
                return 1
            k -= 1
            cur = load_ptr(gens, k * 8)
            cur_cs = load_ptr(states, k * 8)
            cur_body = load_ptr(bodies, k * 8)
            cur_bc = load_ptr(bcs, k * 8)
            lframe = cur + GEN_IFRAME_OFF
            store_ptr(lframe, FRAME_INSTR_PTR_OFF, load_ptr(ips, k * 8) + 6)
            psp: ptr = load_ptr(lframe, FRAME_STACKPOINTER_OFF)
            store_sr(psp, 0, sr_steal(load_ptr(out, 0)))
            store_ptr(lframe, FRAME_STACKPOINTER_OFF, psp + 8)
        else:
            # Exception propagation up `gens[k-1 .. 0]` via CPython's exact unwinder.
            unwinding: bool_ = True
            while unwinding and k > 0:
                k -= 1
                parent: ptr = load_ptr(gens, k * 8)
                pf: ptr = parent + GEN_IFRAME_OFF
                store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, load_ptr(pf, FRAME_PREVIOUS_OFF))
                d_u: i32 = load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF)
                store_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF, d_u + 1)
                eres: ptr = cpy.PyEval_EvalFrameDefault(tstate, pf, 1)
                if eres != NULL:
                    if load_i32(tstate, TSTATE_GENERATOR_RETURN_KIND_OFF) == i32(GENERATOR_YIELD):
                        _yf_unwind_yielded(tstate, gens, ips, k, orig_frame, orig_exc, orig_depth)
                        store_ptr(out, 0, eres)
                        return 0

                    store_ptr(out, 0, eres)
                    if k == 0:
                        return 1
                    k -= 1
                    cur = load_ptr(gens, k * 8)
                    cur_cs = load_ptr(states, k * 8)
                    cur_body = load_ptr(bodies, k * 8)
                    cur_bc = load_ptr(bcs, k * 8)
                    lframe = cur + GEN_IFRAME_OFF
                    store_ptr(lframe, FRAME_INSTR_PTR_OFF, load_ptr(ips, k * 8) + 6)
                    psp2: ptr = load_ptr(lframe, FRAME_STACKPOINTER_OFF)
                    store_sr(psp2, 0, sr_steal(eres))
                    store_ptr(lframe, FRAME_STACKPOINTER_OFF, psp2 + 8)
                    unwinding = False

            if unwinding:
                store_ptr(out, 0, NULL)
                return -1


# cpy: Python/bytecodes.c:_SEND_GEN_FRAME, Python/bytecodes.c:_YIELD_VALUE, Objects/genobject.c:gen_send_ex2
@mir_fn
def ll_yf_step(tstate: ptr, gen0: ptr, out: ptr) -> i32:
    """
    Fast depth-1 `yield from` stepper for `FOR_ITER_STUB` / `SEND_STUB` (`v is None`) when `gen0` is in
    `FRAME_SUSPENDED_YIELD_FROM`: avoids stack arrays and parent code resolution on the common yield path, uses
    `stlrb` on release, and delegates depth >= 2 chains to `_paal_yf_step_deep` and non-yield exits to
    `_paal_yf_depth1_ended`. Returns 0 on yield, 1 on return, -1 on raise, or 2 if preconditions miss.
    """

    extra_idx: i64 = load_i64(ptr(CODE_EXTRA_INDEX_ADDR), 0)
    if unlikely(extra_idx < 0):
        return 2
    if unlikely(not _breaker_clean(tstate)):
        return 2
    here: ptr = stack_alloc(8)
    if unlikely(u64(here) < load_u64(tstate, TSTATE_C_STACK_SOFT_LIMIT_OFF)):
        return 2
    orig_depth: i32 = load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF)
    if unlikely(orig_depth <= 1):
        return 2
    if unlikely(atomic_load_u8_relaxed(gen0, GEN_FRAME_STATE_OFF) != u8(FRAME_SUSPENDED_YIELD_FROM)):
        return 2

    frame0: ptr = gen0 + GEN_IFRAME_OFF
    index: i64 = i64(load_i32(tstate, TSTATE_TLBC_INDEX_OFF))
    if unlikely(i64(load_i32(frame0, FRAME_TLBC_INDEX_OFF)) != index):
        return 2
    code0: ptr = ptr(load_u64(frame0, FRAME_EXECUTABLE_OFF) & u64(STACKREF_OBJ_MASK))
    if unlikely(_code_has_local_monitors(tstate, code0)):
        return 2
    resume_ip: ptr = load_ptr(frame0, FRAME_INSTR_PTR_OFF)
    op0: u8 = atomic_load_u8_relaxed(resume_ip, 0)
    op1: u8 = atomic_load_u8_relaxed(resume_ip, 4)
    op2: u8 = atomic_load_u8_relaxed(resume_ip, 6)
    if unlikely(
            (op0 != u8(OP_RESUME) and op0 != u8(OP_RESUME_CHECK)) or
            op1 != u8(OP_JUMP_BACKWARD_NO_INTERRUPT) or
            op2 != u8(OP_END_SEND),
    ):
        return 2
    jump_arg: i64 = i64(atomic_load_u8_relaxed(resume_ip, 5))
    send_ip: ptr = resume_ip + 6 - jump_arg * 2
    send_op: u8 = atomic_load_u8_relaxed(send_ip, 0)
    if unlikely(send_op != u8(OP_SEND) and send_op != u8(OP_SEND_GEN)):
        return 2
    sp0: ptr = load_ptr(frame0, FRAME_STACKPOINTER_OFF)
    if unlikely(load_u64(sp0 - 8, 0) != u64(STACKREF_NULL)):
        return 2
    sub: ptr = sr_as_obj_borrow(load_sr(sp0 - 16, 0))
    if unlikely(sub == NULL):
        return 2
    sub_tp: ptr = PyObj(sub).ob_type
    if unlikely(sub_tp != ptr(GEN_TYPE_ADDR) and sub_tp != ptr(CORO_TYPE_ADDR)):
        return 2
    sub_st: u8 = atomic_load_u8_relaxed(sub, GEN_FRAME_STATE_OFF)
    if unlikely(sub_st >= u8(FRAME_SUSPENDED_YIELD_FROM_LOCKED)):
        return 2
    if unlikely(sub_st == u8(FRAME_SUSPENDED_YIELD_FROM)):
        return _paal_yf_step_deep(tstate, gen0, out)

    tmp_cs: ptr = stack_alloc(8)
    tmp_body: ptr = stack_alloc(8)
    tmp_bc: ptr = stack_alloc(8)
    if unlikely(not _gen_resolve_native(tstate, sub, extra_idx, index, tmp_cs, tmp_body, tmp_bc)):
        return 2
    if unlikely(not casb(gen0 + GEN_FRAME_STATE_OFF, FRAME_SUSPENDED_YIELD_FROM, FRAME_EXECUTING)):
        return 2

    claimed: bool_ = False
    if likely(sub_st == u8(FRAME_SUSPENDED)):
        claimed = casb(sub + GEN_FRAME_STATE_OFF, FRAME_SUSPENDED, FRAME_EXECUTING)
    else:
        claimed = casb(sub + GEN_FRAME_STATE_OFF, FRAME_CREATED, FRAME_EXECUTING)
    if unlikely(not claimed):
        atomic_store_u8_release(gen0 + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED_YIELD_FROM))
        return 2

    orig_frame: ptr = load_ptr(tstate, TSTATE_CURRENT_FRAME_OFF)
    orig_exc: ptr = load_ptr(tstate, TSTATE_EXC_INFO_OFF)
    exc0: ptr = gen0 + GEN_EXC_STATE_OFF
    store_ptr(frame0, FRAME_INSTR_PTR_OFF, send_ip)
    store_ptr(frame0, FRAME_PREVIOUS_OFF, orig_frame)
    store_ptr(exc0, EXC_PREVIOUS_ITEM_OFF, orig_exc)

    lframe: ptr = sub + GEN_IFRAME_OFF
    lsp: ptr = load_ptr(lframe, FRAME_STACKPOINTER_OFF)
    store_sr(lsp, 0, u64(STACKREF_NONE))
    store_ptr(lframe, FRAME_STACKPOINTER_OFF, lsp + 8)
    store_ptr(lframe, FRAME_PREVIOUS_OFF, frame0)
    lexc: ptr = sub + GEN_EXC_STATE_OFF
    store_ptr(lexc, EXC_PREVIOUS_ITEM_OFF, exc0)
    store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, lframe)
    store_ptr(tstate, TSTATE_EXC_INFO_OFF, lexc)
    store_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF, orig_depth - 2)

    sub_cs: ptr = load_ptr(tmp_cs, 0)
    sub_body: ptr = load_ptr(tmp_body, 0)
    sub_bc: ptr = load_ptr(tmp_bc, 0)
    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    tcs1: ptr = ll_tcs_get(tstate)
    d1: u64 = ll_tcs_push_code(tcs1, sub_body)
    result: ptr = call_ptr(
        sub_body,
        ptr,
        (ptr, tstate),
        (ptr, lframe),
        (ptr, sub_cs),
        (u64, tid),
        (ptr, sub_bc),
    )
    ll_tcs_pop_code(tcs1, d1)
    if likely(result != ptr(DEOPT_SENTINEL) and (u64(result) & u64(YIELD_TAG)) != u64(0)):
        _update_last_profiled_frame(tstate, lframe, frame0)
        _update_last_profiled_frame(tstate, frame0, orig_frame)
        store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, orig_frame)
        store_ptr(tstate, TSTATE_EXC_INFO_OFF, orig_exc)
        store_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF, orig_depth)
        store_i32(tstate, TSTATE_GENERATOR_RETURN_KIND_OFF, i32(GENERATOR_YIELD))
        store_ptr(lframe, FRAME_PREVIOUS_OFF, NULL)
        store_ptr(lexc, EXC_PREVIOUS_ITEM_OFF, NULL)
        if unlikely((u64(result) & u64(YIELD_FROM_TAG)) != u64(0)):
            atomic_store_u8_release(sub + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED_YIELD_FROM))
        else:
            atomic_store_u8_release(sub + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED))
        store_ptr(frame0, FRAME_INSTR_PTR_OFF, resume_ip)
        store_ptr(frame0, FRAME_PREVIOUS_OFF, NULL)
        store_ptr(exc0, EXC_PREVIOUS_ITEM_OFF, NULL)
        atomic_store_u8_release(gen0 + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED_YIELD_FROM))
        store_ptr(out, 0, ptr(i64(result) & i64(YIELD_BOTH_MASK)))
        return 0

    store_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF, load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF) + 1)
    return _paal_yf_depth1_ended(tstate, gen0, resume_ip, sub_cs, result, out)


# cpy: Objects/genobject.c:gen_iternext, Objects/genobject.c:gen_send_ex2, Python/bytecodes.c:_YIELD_VALUE
@mir_fn
def ll_gen_next_fast(tstate: ptr, gen: ptr, tid: u64) -> ptr:
    """Fast native generator step for builtin iterators (`sum`/`list`/`min`/`max`/`any`/`all`/`map`/`filter`)."""

    fstate: u8 = atomic_load_u8_relaxed(gen, GEN_FRAME_STATE_OFF)
    if likely(fstate < u8(FRAME_SUSPENDED_YIELD_FROM_LOCKED)):
        if fstate == u8(FRAME_SUSPENDED_YIELD_FROM):
            yf_out: ptr = stack_alloc(8)
            rc: i32 = ll_yf_step(tstate, gen, yf_out)
            if likely(rc == 0):
                return load_ptr(yf_out, 0)
            if rc == 1:
                decref(load_ptr(yf_out, 0), tid)
                return NULL
            if rc == -1:
                return NULL
        else:
            extra_idx: i64 = load_i64(ptr(CODE_EXTRA_INDEX_ADDR), 0)
            here: ptr = stack_alloc(8)
            orig_depth: i32 = load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF)
            if likely(
                    extra_idx >= 0 and
                    _breaker_clean(tstate) and
                    u64(here) >= load_u64(tstate, TSTATE_C_STACK_SOFT_LIMIT_OFF) and
                    orig_depth > 0,
            ):
                index: i64 = i64(load_i32(tstate, TSTATE_TLBC_INDEX_OFF))
                tmp_cs: ptr = stack_alloc(8)
                tmp_body: ptr = stack_alloc(8)
                tmp_bc: ptr = stack_alloc(8)
                if likely(_gen_resolve_native(tstate, gen, extra_idx, index, tmp_cs, tmp_body, tmp_bc)):
                    claimed: bool_ = False
                    if likely(fstate == u8(FRAME_SUSPENDED)):
                        claimed = casb(gen + GEN_FRAME_STATE_OFF, FRAME_SUSPENDED, FRAME_EXECUTING)
                    else:
                        claimed = casb(gen + GEN_FRAME_STATE_OFF, FRAME_CREATED, FRAME_EXECUTING)
                    if likely(claimed):
                        gframe: ptr = gen + GEN_IFRAME_OFF
                        gsp: ptr = load_ptr(gframe, FRAME_STACKPOINTER_OFF)
                        store_sr(gsp, 0, u64(STACKREF_NONE))
                        store_ptr(gframe, FRAME_STACKPOINTER_OFF, gsp + 8)
                        orig_frame: ptr = load_ptr(tstate, TSTATE_CURRENT_FRAME_OFF)
                        orig_exc: ptr = load_ptr(tstate, TSTATE_EXC_INFO_OFF)
                        gexc: ptr = gen + GEN_EXC_STATE_OFF
                        store_ptr(gframe, FRAME_PREVIOUS_OFF, orig_frame)
                        store_ptr(gexc, EXC_PREVIOUS_ITEM_OFF, orig_exc)
                        store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, gframe)
                        store_ptr(tstate, TSTATE_EXC_INFO_OFF, gexc)
                        store_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF, orig_depth - 1)
                        gcs: ptr = load_ptr(tmp_cs, 0)
                        gbody: ptr = load_ptr(tmp_body, 0)
                        gbc: ptr = load_ptr(tmp_bc, 0)
                        tcs_gn: ptr = ll_tcs_get(tstate)
                        d_gn: u64 = ll_tcs_push_code(tcs_gn, gbody)
                        result: ptr = call_ptr(
                            gbody,
                            ptr,
                            (ptr, tstate),
                            (ptr, gframe),
                            (ptr, gcs),
                            (u64, tid),
                            (ptr, gbc),
                        )
                        ll_tcs_pop_code(tcs_gn, d_gn)
                        store_i32(
                            tstate,
                            TSTATE_PY_RECURSION_REMAINING_OFF,
                            load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF) + 1,
                        )
                        if likely(result != ptr(DEOPT_SENTINEL) and (u64(result) & u64(YIELD_TAG)) != u64(0)):
                            _update_last_profiled_frame(tstate, gframe, orig_frame)
                            store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, orig_frame)
                            store_ptr(tstate, TSTATE_EXC_INFO_OFF, orig_exc)
                            store_ptr(gframe, FRAME_PREVIOUS_OFF, NULL)
                            store_ptr(gexc, EXC_PREVIOUS_ITEM_OFF, NULL)
                            store_i32(tstate, TSTATE_GENERATOR_RETURN_KIND_OFF, i32(GENERATOR_YIELD))
                            if unlikely((u64(result) & u64(YIELD_FROM_TAG)) != u64(0)):
                                atomic_store_u8_release(gen + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED_YIELD_FROM))
                            else:
                                atomic_store_u8_release(gen + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED))
                            return ptr(i64(result) & i64(YIELD_BOTH_MASK))
                        return rt.hir_gen_ended(tstate, gen, gcs, result)

    out_slot: ptr = stack_alloc(8)
    how: i32 = call_ptr(
        ptr(RT_GEN_RESUME_ADDR),
        i32,
        (ptr, tstate),
        (ptr, gen),
        (ptr, NULL),
        (ptr, out_slot),
    )
    if how == i32(0):
        return load_ptr(out_slot, 0)
    if how != i32(GEN_NOT_TAKEN):
        if how == i32(1):
            decref(load_ptr(out_slot, 0), tid)
        return NULL
    tp: ptr = PyObj(gen).ob_type
    iternext: ptr = load_ptr(tp, TYPE_ITERNEXT_OFF)
    nxt: ptr = call_ptr(iternext, ptr, (ptr, gen))
    if nxt == NULL and cpy.PyErr_Occurred() != NULL and cpy.PyErr_ExceptionMatches(ptr(STOP_ITER_ADDR)) != 0:
        cpy.PyErr_Clear()
    return nxt


# cpy: Objects/genobject.c:gen_set_stop_iteration, Objects/genobject.c:_PyGen_SetStopIterationValue
@mir_inline
def _set_gen_stop_iteration(val: ptr, tid: u64) -> ptr:
    if val == ptr(NONE_ADDR):
        cpy.PyErr_SetNone(ptr(STOP_ITER_ADDR))
    else:
        cpy.PyGen_SetStopIterationValue(val)
    decref(val, tid)
    return NULL


# cpy: Objects/genobject.c:gen_set_stop_iteration, Objects/genobject.c:_PyGen_SetStopIterationValue
@mir_fn
def ll_set_stop_iteration(tstate: ptr, val: ptr) -> None:
    """Set `StopIteration(val)` on `tstate` and consume owned reference `val`."""

    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    _set_gen_stop_iteration(val, tid)


# cpy: Objects/genobject.c:gen_send, Objects/genobject.c:gen_send_ex2, Python/bytecodes.c:_YIELD_VALUE
@mir_inline
def _ll_gen_send_native(tstate: ptr, gen: ptr, arg: ptr, out_slot: ptr) -> i32:
    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    fstate: u8 = atomic_load_u8_relaxed(gen, GEN_FRAME_STATE_OFF)
    if likely(fstate < u8(FRAME_SUSPENDED_YIELD_FROM_LOCKED)):
        if fstate == u8(FRAME_SUSPENDED_YIELD_FROM):
            if likely(arg == ptr(NONE_ADDR)):
                rc: i32 = ll_yf_step(tstate, gen, out_slot)
                if likely(rc == i32(0) or rc == i32(1) or rc == i32(-1)):
                    return rc
        elif likely(fstate != u8(FRAME_CREATED) or arg == ptr(NONE_ADDR)):
            extra_idx: i64 = load_i64(ptr(CODE_EXTRA_INDEX_ADDR), 0)
            here: ptr = stack_alloc(8)
            orig_depth: i32 = load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF)
            if likely(
                    extra_idx >= 0 and
                    _breaker_clean(tstate) and
                    u64(here) >= load_u64(tstate, TSTATE_C_STACK_SOFT_LIMIT_OFF) and
                    orig_depth > 0,
            ):
                index: i64 = i64(load_i32(tstate, TSTATE_TLBC_INDEX_OFF))
                tmp_cs: ptr = stack_alloc(8)
                tmp_body: ptr = stack_alloc(8)
                tmp_bc: ptr = stack_alloc(8)
                if likely(_gen_resolve_native(tstate, gen, extra_idx, index, tmp_cs, tmp_body, tmp_bc)):
                    claimed: bool_ = False
                    if fstate == u8(FRAME_SUSPENDED):
                        claimed = casb(gen + GEN_FRAME_STATE_OFF, FRAME_SUSPENDED, FRAME_EXECUTING)
                    else:
                        claimed = casb(gen + GEN_FRAME_STATE_OFF, FRAME_CREATED, FRAME_EXECUTING)
                    if likely(claimed):
                        gframe: ptr = gen + GEN_IFRAME_OFF
                        gsp: ptr = load_ptr(gframe, FRAME_STACKPOINTER_OFF)
                        if likely(arg == ptr(NONE_ADDR)):
                            store_sr(gsp, 0, u64(STACKREF_NONE))
                        else:
                            store_sr(gsp, 0, sr_new(arg, tid))
                        store_ptr(gframe, FRAME_STACKPOINTER_OFF, gsp + 8)
                        orig_frame: ptr = load_ptr(tstate, TSTATE_CURRENT_FRAME_OFF)
                        orig_exc: ptr = load_ptr(tstate, TSTATE_EXC_INFO_OFF)
                        gexc: ptr = gen + GEN_EXC_STATE_OFF
                        store_ptr(gframe, FRAME_PREVIOUS_OFF, orig_frame)
                        store_ptr(gexc, EXC_PREVIOUS_ITEM_OFF, orig_exc)
                        store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, gframe)
                        store_ptr(tstate, TSTATE_EXC_INFO_OFF, gexc)
                        store_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF, orig_depth - 1)
                        gcs: ptr = load_ptr(tmp_cs, 0)
                        gbody: ptr = load_ptr(tmp_body, 0)
                        gbc: ptr = load_ptr(tmp_bc, 0)
                        tcs_gs: ptr = ll_tcs_get(tstate)
                        d_gs: u64 = ll_tcs_push_code(tcs_gs, gbody)
                        result: ptr = call_ptr(
                            gbody,
                            ptr,
                            (ptr, tstate),
                            (ptr, gframe),
                            (ptr, gcs),
                            (u64, tid),
                            (ptr, gbc),
                        )
                        ll_tcs_pop_code(tcs_gs, d_gs)
                        store_i32(
                            tstate,
                            TSTATE_PY_RECURSION_REMAINING_OFF,
                            load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF) + 1,
                        )
                        if result != ptr(DEOPT_SENTINEL) and (u64(result) & u64(YIELD_TAG)) != u64(0):
                            _update_last_profiled_frame(tstate, gframe, orig_frame)
                            store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, orig_frame)
                            store_ptr(tstate, TSTATE_EXC_INFO_OFF, orig_exc)
                            store_ptr(gframe, FRAME_PREVIOUS_OFF, NULL)
                            store_ptr(gexc, EXC_PREVIOUS_ITEM_OFF, NULL)
                            store_i32(tstate, TSTATE_GENERATOR_RETURN_KIND_OFF, i32(GENERATOR_YIELD))
                            if unlikely((u64(result) & u64(YIELD_FROM_TAG)) != u64(0)):
                                atomic_store_u8_release(gen + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED_YIELD_FROM))
                            else:
                                atomic_store_u8_release(gen + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED))
                            store_ptr(out_slot, 0, ptr(i64(result) & i64(YIELD_BOTH_MASK)))
                            return i32(0)
                        how_e: i32 = rt.hir_send_ended(tstate, gen, gcs, result, out_slot)
                        if how_e == i32(0) or how_e == i32(1):
                            return how_e
                        return i32(-1)

    how: i32 = call_ptr(
        ptr(RT_GEN_RESUME_ADDR),
        i32,
        (ptr, tstate),
        (ptr, gen),
        (ptr, arg),
        (ptr, out_slot),
    )
    if how == i32(0) or how == i32(1):
        return how
    if how != i32(GEN_NOT_TAKEN):
        return i32(-1)
    return i32(2)


# cpy: Objects/genobject.c:gen_send, Objects/genobject.c:gen_send_ex2
@mir_fn
def ll_gen_send(tstate: ptr, gen: ptr, arg: ptr) -> ptr:
    """Fast native `gen.send(arg)` / `coro.send(arg)` / `next(gen)` bypassing `ceval` in hooked & hookless modes."""

    out_slot: ptr = stack_alloc(8)
    rc: i32 = _ll_gen_send_native(tstate, gen, arg, out_slot)
    if likely(rc == i32(0)):
        return load_ptr(out_slot, 0)
    if rc == i32(1):
        tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
        return _set_gen_stop_iteration(load_ptr(out_slot, 0), tid)
    if rc == i32(-1):
        return NULL
    if likely(GEN_SEND_METH != 0):
        return call_ptr(ptr(GEN_SEND_METH), ptr, (ptr, gen), (ptr, arg))
    argv: ptr = stack_alloc(16)
    store_ptr(argv, 0, gen)
    store_ptr(argv, 8, arg)
    return cpy.PyObject_VectorcallMethod(
        ptr(STR_SEND_ADDR),
        argv,
        u64(2) | u64(PY_VECTORCALL_ARGUMENTS_OFFSET),
        NULL,
    )


# cpy: Objects/genobject.c:gen_send, Objects/genobject.c:gen_send_ex2, Include/cpython/pyerrors.h:PyStopIterationObject
@mir_fn
def ll_gen_send_val(tstate: ptr, gen: ptr, arg: ptr, out_slot: ptr) -> i32:
    """
    Zero-allocation `StopIteration` variant of `ll_gen_send`: returns 0 on yield (`*out_slot`), 1 on `StopIteration`
    (`*out_slot` = owned `.value`, no `StopIteration` or traceback allocated), or -1 on error (`PyErr` set).
    """

    rc: i32 = _ll_gen_send_native(tstate, gen, arg, out_slot)
    if likely(rc != i32(2)):
        return rc

    res: ptr = NULL
    if likely(GEN_SEND_METH != 0):
        res = call_ptr(ptr(GEN_SEND_METH), ptr, (ptr, gen), (ptr, arg))
    else:
        argv: ptr = stack_alloc(16)
        store_ptr(argv, 0, gen)
        store_ptr(argv, 8, arg)
        res = cpy.PyObject_VectorcallMethod(
            ptr(STR_SEND_ADDR),
            argv,
            u64(2) | u64(PY_VECTORCALL_ARGUMENTS_OFFSET),
            NULL,
        )
    if res != NULL:
        store_ptr(out_slot, 0, res)
        return i32(0)

    if STOP_ITER_VALUE_OFF != 0 and cpy.PyErr_ExceptionMatches(ptr(STOP_ITER_ADDR)) != 0:
        exc: ptr = cpy.PyErr_GetRaisedException()
        if likely(PyObj(exc).ob_type == ptr(STOP_ITER_ADDR)):
            tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
            val: ptr = load_ptr(exc, STOP_ITER_VALUE_OFF)
            if val == NULL:
                val = ptr(NONE_ADDR)
            incref(val, tid)
            decref(exc, tid)
            store_ptr(out_slot, 0, val)
            return i32(1)
        cpy.PyErr_SetRaisedException(exc)
    return i32(-1)


# cpy: Objects/genobject.c:gen_send_ex2, Objects/abstract.c:PySequence_Tuple
@mir_fn
def ll_gen_drain_buf(
        tstate: ptr,
        gen: ptr,
        buf: ptr,
        cap: i64,
        tid: u64,
        status_out: ptr,
) -> i64:
    """
    Drain up to `cap` owned items from generator `gen` into `buf` with hoisted native resolution and `ll_yf_step`.
    Sets `*status_out`: 0 = exhausted cleanly, 1 = buffer full (`n == cap`), -1 = exception raised (caller decrefs
    `buf[0..n-1]`). Falls back seamlessly to `ll_gen_next_fast` on any precondition miss without losing items.
    """

    n: i64 = 0
    extra_idx: i64 = load_i64(ptr(CODE_EXTRA_INDEX_ADDR), 0)
    here: ptr = stack_alloc(8)
    index: i64 = i64(load_i32(tstate, TSTATE_TLBC_INDEX_OFF))
    tmp_cs: ptr = stack_alloc(8)
    tmp_body: ptr = stack_alloc(8)
    tmp_bc: ptr = stack_alloc(8)
    has_native: bool_ = (
        extra_idx >= 0 and
        u64(here) >= load_u64(tstate, TSTATE_C_STACK_SOFT_LIMIT_OFF) and
        _gen_resolve_native(tstate, gen, extra_idx, index, tmp_cs, tmp_body, tmp_bc)
    )
    gcs: ptr = load_ptr(tmp_cs, 0) if has_native else NULL
    gbody: ptr = load_ptr(tmp_body, 0) if has_native else NULL
    gbc: ptr = load_ptr(tmp_bc, 0) if has_native else NULL
    gframe: ptr = gen + GEN_IFRAME_OFF
    gcode: ptr = ptr(load_u64(gframe, FRAME_EXECUTABLE_OFF) & u64(STACKREF_OBJ_MASK))
    gexc: ptr = gen + GEN_EXC_STATE_OFF
    yf_out: ptr = stack_alloc(8)
    tcs_d: ptr = ll_tcs_get(tstate)

    while n < cap:
        item: ptr = NULL
        fstate: u8 = atomic_load_u8_relaxed(gen, GEN_FRAME_STATE_OFF)
        if likely(fstate == u8(FRAME_SUSPENDED) or fstate == u8(FRAME_CREATED)):
            orig_depth: i32 = load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF)
            if unlikely(
                    not has_native or
                    i64(load_i32(gframe, FRAME_TLBC_INDEX_OFF)) != index or
                    _code_has_local_monitors(tstate, gcode) or
                    atomic_load_ptr_acquire(gcs + CODE_STATE_FAST_GEN_OFF) != gbody or
                    not _breaker_clean(tstate) or
                    orig_depth <= 0,
            ):
                break
            claimed: bool_ = False
            if likely(fstate == u8(FRAME_SUSPENDED)):
                claimed = casb(gen + GEN_FRAME_STATE_OFF, FRAME_SUSPENDED, FRAME_EXECUTING)
            else:
                claimed = casb(gen + GEN_FRAME_STATE_OFF, FRAME_CREATED, FRAME_EXECUTING)
            if unlikely(not claimed):
                break

            gsp: ptr = load_ptr(gframe, FRAME_STACKPOINTER_OFF)
            store_sr(gsp, 0, u64(STACKREF_NONE))
            store_ptr(gframe, FRAME_STACKPOINTER_OFF, gsp + 8)
            orig_frame: ptr = load_ptr(tstate, TSTATE_CURRENT_FRAME_OFF)
            orig_exc: ptr = load_ptr(tstate, TSTATE_EXC_INFO_OFF)
            store_ptr(gframe, FRAME_PREVIOUS_OFF, orig_frame)
            store_ptr(gexc, EXC_PREVIOUS_ITEM_OFF, orig_exc)
            store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, gframe)
            store_ptr(tstate, TSTATE_EXC_INFO_OFF, gexc)
            store_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF, orig_depth - 1)
            d_b: u64 = ll_tcs_push_code(tcs_d, gbody)
            result: ptr = call_ptr(
                gbody,
                ptr,
                (ptr, tstate),
                (ptr, gframe),
                (ptr, gcs),
                (u64, tid),
                (ptr, gbc),
            )
            ll_tcs_pop_code(tcs_d, d_b)
            store_i32(
                tstate,
                TSTATE_PY_RECURSION_REMAINING_OFF,
                load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF) + 1,
            )
            if likely(result != ptr(DEOPT_SENTINEL) and (u64(result) & u64(YIELD_TAG)) != u64(0)):
                _update_last_profiled_frame(tstate, gframe, orig_frame)
                store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, orig_frame)
                store_ptr(tstate, TSTATE_EXC_INFO_OFF, orig_exc)
                store_ptr(gframe, FRAME_PREVIOUS_OFF, NULL)
                store_ptr(gexc, EXC_PREVIOUS_ITEM_OFF, NULL)
                store_i32(tstate, TSTATE_GENERATOR_RETURN_KIND_OFF, i32(GENERATOR_YIELD))
                if unlikely((u64(result) & u64(YIELD_FROM_TAG)) != u64(0)):
                    atomic_store_u8_release(gen + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED_YIELD_FROM))
                else:
                    atomic_store_u8_release(gen + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED))
                item = ptr(i64(result) & i64(YIELD_BOTH_MASK))
            else:
                item = rt.hir_gen_ended(tstate, gen, gcs, result)
                if item == NULL:
                    store_i32(status_out, 0, i32(-1) if cpy.PyErr_Occurred() != NULL else i32(0))
                    return n
        elif fstate == u8(FRAME_SUSPENDED_YIELD_FROM):
            rc: i32 = ll_yf_step(tstate, gen, yf_out)
            if likely(rc == 0):
                item = load_ptr(yf_out, 0)
            elif rc == 1:
                decref(load_ptr(yf_out, 0), tid)
                store_i32(status_out, 0, i32(0))
                return n
            elif rc == -1:
                store_i32(status_out, 0, i32(-1))
                return n
            else:
                break
        else:
            break

        store_ptr(buf, n * 8, item)
        n += 1

    while n < cap:
        item2: ptr = ll_gen_next_fast(tstate, gen, tid)
        if item2 == NULL:
            store_i32(status_out, 0, i32(-1) if cpy.PyErr_Occurred() != NULL else i32(0))
            return n
        store_ptr(buf, n * 8, item2)
        n += 1

    store_i32(status_out, 0, i32(1))
    return n


# cpy: Objects/genobject.c:gen_send_ex2, Objects/listobject.c:_PyList_AppendTakeRefListResize
@mir_fn
def ll_gen_drain_list(tstate: ptr, gen: ptr, lst: ptr, tid: u64) -> i32:
    """
    Drain generator `gen` directly into freshly-allocated unshared `list` `lst` with hoisted native resolution and
    inline unshared append. Returns 0 on success, -1 on exception / OOM.
    """

    extra_idx: i64 = load_i64(ptr(CODE_EXTRA_INDEX_ADDR), 0)
    here: ptr = stack_alloc(8)
    index: i64 = i64(load_i32(tstate, TSTATE_TLBC_INDEX_OFF))
    tmp_cs: ptr = stack_alloc(8)
    tmp_body: ptr = stack_alloc(8)
    tmp_bc: ptr = stack_alloc(8)
    has_native: bool_ = (
        extra_idx >= 0 and
        u64(here) >= load_u64(tstate, TSTATE_C_STACK_SOFT_LIMIT_OFF) and
        _gen_resolve_native(tstate, gen, extra_idx, index, tmp_cs, tmp_body, tmp_bc)
    )
    gcs: ptr = load_ptr(tmp_cs, 0) if has_native else NULL
    gbody: ptr = load_ptr(tmp_body, 0) if has_native else NULL
    gbc: ptr = load_ptr(tmp_bc, 0) if has_native else NULL
    gframe: ptr = gen + GEN_IFRAME_OFF
    gcode: ptr = ptr(load_u64(gframe, FRAME_EXECUTABLE_OFF) & u64(STACKREF_OBJ_MASK))
    gexc: ptr = gen + GEN_EXC_STATE_OFF
    yf_out: ptr = stack_alloc(8)
    tcs_l: ptr = ll_tcs_get(tstate)
    l_obj = PyList(lst)

    while True:
        item: ptr = NULL
        fstate: u8 = atomic_load_u8_relaxed(gen, GEN_FRAME_STATE_OFF)
        if likely(fstate == u8(FRAME_SUSPENDED) or fstate == u8(FRAME_CREATED)):
            orig_depth: i32 = load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF)
            if unlikely(
                    not has_native or
                    i64(load_i32(gframe, FRAME_TLBC_INDEX_OFF)) != index or
                    _code_has_local_monitors(tstate, gcode) or
                    atomic_load_ptr_acquire(gcs + CODE_STATE_FAST_GEN_OFF) != gbody or
                    not _breaker_clean(tstate) or
                    orig_depth <= 0,
            ):
                break
            claimed: bool_ = False
            if likely(fstate == u8(FRAME_SUSPENDED)):
                claimed = casb(gen + GEN_FRAME_STATE_OFF, FRAME_SUSPENDED, FRAME_EXECUTING)
            else:
                claimed = casb(gen + GEN_FRAME_STATE_OFF, FRAME_CREATED, FRAME_EXECUTING)
            if unlikely(not claimed):
                break

            gsp: ptr = load_ptr(gframe, FRAME_STACKPOINTER_OFF)
            store_sr(gsp, 0, u64(STACKREF_NONE))
            store_ptr(gframe, FRAME_STACKPOINTER_OFF, gsp + 8)
            orig_frame: ptr = load_ptr(tstate, TSTATE_CURRENT_FRAME_OFF)
            orig_exc: ptr = load_ptr(tstate, TSTATE_EXC_INFO_OFF)
            store_ptr(gframe, FRAME_PREVIOUS_OFF, orig_frame)
            store_ptr(gexc, EXC_PREVIOUS_ITEM_OFF, orig_exc)
            store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, gframe)
            store_ptr(tstate, TSTATE_EXC_INFO_OFF, gexc)
            store_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF, orig_depth - 1)
            d_l: u64 = ll_tcs_push_code(tcs_l, gbody)
            result: ptr = call_ptr(
                gbody,
                ptr,
                (ptr, tstate),
                (ptr, gframe),
                (ptr, gcs),
                (u64, tid),
                (ptr, gbc),
            )
            ll_tcs_pop_code(tcs_l, d_l)
            store_i32(
                tstate,
                TSTATE_PY_RECURSION_REMAINING_OFF,
                load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF) + 1,
            )
            if likely(result != ptr(DEOPT_SENTINEL) and (u64(result) & u64(YIELD_TAG)) != u64(0)):
                _update_last_profiled_frame(tstate, gframe, orig_frame)
                store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, orig_frame)
                store_ptr(tstate, TSTATE_EXC_INFO_OFF, orig_exc)
                store_ptr(gframe, FRAME_PREVIOUS_OFF, NULL)
                store_ptr(gexc, EXC_PREVIOUS_ITEM_OFF, NULL)
                store_i32(tstate, TSTATE_GENERATOR_RETURN_KIND_OFF, i32(GENERATOR_YIELD))
                if unlikely((u64(result) & u64(YIELD_FROM_TAG)) != u64(0)):
                    atomic_store_u8_release(gen + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED_YIELD_FROM))
                else:
                    atomic_store_u8_release(gen + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED))
                item = ptr(i64(result) & i64(YIELD_BOTH_MASK))
            else:
                item = rt.hir_gen_ended(tstate, gen, gcs, result)
                if item == NULL:
                    return i32(-1) if cpy.PyErr_Occurred() != NULL else i32(0)
        elif fstate == u8(FRAME_SUSPENDED_YIELD_FROM):
            rc: i32 = ll_yf_step(tstate, gen, yf_out)
            if likely(rc == 0):
                item = load_ptr(yf_out, 0)
            elif rc == 1:
                decref(load_ptr(yf_out, 0), tid)
                return i32(0)
            elif rc == -1:
                return i32(-1)
            else:
                break
        else:
            break

        sz: i64 = l_obj.ob_size
        if likely(sz < l_obj.allocated):
            store_ptr(l_obj.ob_item, sz * 8, item)
            l_obj.ob_size = sz + 1
        elif unlikely(cpy.PyList_AppendTakeRefListResize(lst, item) < i32(0)):
            return i32(-1)

    while True:
        item2: ptr = ll_gen_next_fast(tstate, gen, tid)
        if item2 == NULL:
            return i32(-1) if cpy.PyErr_Occurred() != NULL else i32(0)
        sz2: i64 = l_obj.ob_size
        if likely(sz2 < l_obj.allocated):
            store_ptr(l_obj.ob_item, sz2 * 8, item2)
            l_obj.ob_size = sz2 + 1
        elif unlikely(cpy.PyList_AppendTakeRefListResize(lst, item2) < i32(0)):
            return i32(-1)


# cpy: Objects/genobject.c:gen_send_ex2, Python/bltinmodule.c:builtin_sum_impl
@mir_fn
def ll_gen_sum_int(
        tstate: ptr,
        gen: ptr,
        acc_in: i64,
        tid: u64,
        acc_out: ptr,
        status_out: ptr,
) -> ptr:
    """
    Tight unboxed s59 int `sum(gen)` loop with hoisted native generator resolution and `stlrb` yield release.
    Sets `*acc_out` and `*status_out`: 0 = exhausted/raised (returns NULL), 1 = non-int/overflow (returns owned item),
    2 = precondition miss (returns NULL, caller falls back to generic loop).
    """

    acc: i64 = acc_in
    extra_idx: i64 = load_i64(ptr(CODE_EXTRA_INDEX_ADDR), 0)
    here: ptr = stack_alloc(8)
    if unlikely(extra_idx < 0 or u64(here) < load_u64(tstate, TSTATE_C_STACK_SOFT_LIMIT_OFF)):
        store_i64(acc_out, 0, acc)
        store_i32(status_out, 0, 2)
        return NULL

    index: i64 = i64(load_i32(tstate, TSTATE_TLBC_INDEX_OFF))
    tmp_cs: ptr = stack_alloc(8)
    tmp_body: ptr = stack_alloc(8)
    tmp_bc: ptr = stack_alloc(8)
    has_native: bool_ = _gen_resolve_native(tstate, gen, extra_idx, index, tmp_cs, tmp_body, tmp_bc)
    gcs: ptr = load_ptr(tmp_cs, 0) if has_native else NULL
    gbody: ptr = load_ptr(tmp_body, 0) if has_native else NULL
    gbc: ptr = load_ptr(tmp_bc, 0) if has_native else NULL
    gframe: ptr = gen + GEN_IFRAME_OFF
    gcode: ptr = ptr(load_u64(gframe, FRAME_EXECUTABLE_OFF) & u64(STACKREF_OBJ_MASK))
    gexc: ptr = gen + GEN_EXC_STATE_OFF
    yf_out: ptr = stack_alloc(8)
    tcs_sum: ptr = ll_tcs_get(tstate)

    while True:
        item: ptr = NULL
        fstate: u8 = atomic_load_u8_relaxed(gen, GEN_FRAME_STATE_OFF)
        if likely(fstate == u8(FRAME_SUSPENDED) or fstate == u8(FRAME_CREATED)):
            orig_depth: i32 = load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF)
            if unlikely(
                    not has_native or
                    i64(load_i32(gframe, FRAME_TLBC_INDEX_OFF)) != index or
                    _code_has_local_monitors(tstate, gcode) or
                    atomic_load_ptr_acquire(gcs + CODE_STATE_FAST_GEN_OFF) != gbody or
                    not _breaker_clean(tstate) or
                    orig_depth <= 0,
            ):
                store_i64(acc_out, 0, acc)
                store_i32(status_out, 0, 2)
                return NULL

            claimed: bool_ = False
            if likely(fstate == u8(FRAME_SUSPENDED)):
                claimed = casb(gen + GEN_FRAME_STATE_OFF, FRAME_SUSPENDED, FRAME_EXECUTING)
            else:
                claimed = casb(gen + GEN_FRAME_STATE_OFF, FRAME_CREATED, FRAME_EXECUTING)
            if unlikely(not claimed):
                store_i64(acc_out, 0, acc)
                store_i32(status_out, 0, 2)
                return NULL

            gsp: ptr = load_ptr(gframe, FRAME_STACKPOINTER_OFF)
            store_sr(gsp, 0, u64(STACKREF_NONE))
            store_ptr(gframe, FRAME_STACKPOINTER_OFF, gsp + 8)
            orig_frame: ptr = load_ptr(tstate, TSTATE_CURRENT_FRAME_OFF)
            orig_exc: ptr = load_ptr(tstate, TSTATE_EXC_INFO_OFF)
            store_ptr(gframe, FRAME_PREVIOUS_OFF, orig_frame)
            store_ptr(gexc, EXC_PREVIOUS_ITEM_OFF, orig_exc)
            store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, gframe)
            store_ptr(tstate, TSTATE_EXC_INFO_OFF, gexc)
            store_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF, orig_depth - 1)
            d_sum: u64 = ll_tcs_push_code(tcs_sum, gbody)
            result: ptr = call_ptr(
                gbody,
                ptr,
                (ptr, tstate),
                (ptr, gframe),
                (ptr, gcs),
                (u64, tid),
                (ptr, gbc),
            )
            ll_tcs_pop_code(tcs_sum, d_sum)
            store_i32(
                tstate,
                TSTATE_PY_RECURSION_REMAINING_OFF,
                load_i32(tstate, TSTATE_PY_RECURSION_REMAINING_OFF) + 1,
            )
            if likely(result != ptr(DEOPT_SENTINEL) and (u64(result) & u64(YIELD_TAG)) != u64(0)):
                _update_last_profiled_frame(tstate, gframe, orig_frame)
                store_ptr(tstate, TSTATE_CURRENT_FRAME_OFF, orig_frame)
                store_ptr(tstate, TSTATE_EXC_INFO_OFF, orig_exc)
                store_ptr(gframe, FRAME_PREVIOUS_OFF, NULL)
                store_ptr(gexc, EXC_PREVIOUS_ITEM_OFF, NULL)
                store_i32(tstate, TSTATE_GENERATOR_RETURN_KIND_OFF, i32(GENERATOR_YIELD))
                if unlikely((u64(result) & u64(YIELD_FROM_TAG)) != u64(0)):
                    atomic_store_u8_release(gen + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED_YIELD_FROM))
                else:
                    atomic_store_u8_release(gen + GEN_FRAME_STATE_OFF, u8(FRAME_SUSPENDED))
                item = ptr(i64(result) & i64(YIELD_BOTH_MASK))
            else:
                item = rt.hir_gen_ended(tstate, gen, gcs, result)
                if item == NULL:
                    store_i64(acc_out, 0, acc)
                    store_i32(status_out, 0, 0)
                    return NULL
        elif fstate == u8(FRAME_SUSPENDED_YIELD_FROM):
            rc: i32 = ll_yf_step(tstate, gen, yf_out)
            if likely(rc == 0):
                item = load_ptr(yf_out, 0)
            elif rc == 1:
                decref(load_ptr(yf_out, 0), tid)
                store_i64(acc_out, 0, acc)
                store_i32(status_out, 0, 0)
                return NULL
            elif rc == -1:
                store_i64(acc_out, 0, acc)
                store_i32(status_out, 0, 0)
                return NULL
            else:
                store_i64(acc_out, 0, acc)
                store_i32(status_out, 0, 2)
                return NULL
        else:
            store_i64(acc_out, 0, acc)
            store_i32(status_out, 0, 2)
            return NULL

        if likely(PyObj(item).ob_type == ptr(INT_TYPE_ADDR)):
            tag: u64 = PyLong(item).lv_tag
            if likely(tag < u64(BOTH_COMPACT_LIMIT)):
                iv: i64 = (1 - i64(tag & u64(SIGN_MASK))) * i64(PyLong(item).ob_digit[0])
                inxt: i64 = acc + iv
                if likely(((inxt << 4) >> 4) == inxt):
                    acc = inxt
                    decref(item, tid)
                    continue

        store_i64(acc_out, 0, acc)
        store_i32(status_out, 0, 1)
        return item


# cpy: Python/ceval_macros.h:check_periodics, Python/ceval_gil.c:_Py_HandlePending
@mir_fn
def ll_check_periodic(tstate: ptr, frame: ptr) -> i64:
    qsbr: ptr = load_ptr(tstate, TSTATE_QSBR_OFF)
    shared: ptr = load_ptr(qsbr, QSBR_SHARED_OFF)
    seq: u64 = atomic_load_u64_acquire(shared + QSBR_SHARED_WR_SEQ_OFF)
    atomic_store_u64_release(qsbr + QSBR_SEQ_OFF, seq)
    if (atomic_load_u64_relaxed(tstate, TSTATE_EVAL_BREAKER_OFF) & u64(EVAL_EVENTS_MASK)) != u64(0):
        if cpy.Py_HandlePending(tstate) != 0:
            return 0

    wants: i32 = call_ptr(ptr(RT_FRAME_WANTS_INTERP_ADDR), i32, (ptr, tstate), (ptr, frame))
    return 2 if wants != 0 else 1


# cpy: Python/ceval_macros.h:check_periodics, Python/ceval_gil.c:_Py_HandlePending
@mir_fn
def ll_check_periodic_no_python(tstate: ptr, frame: ptr) -> i64:
    """Advance QSBR and hand over (`2`) if any pending event or local monitoring is set, never running Python."""

    qsbr: ptr = load_ptr(tstate, TSTATE_QSBR_OFF)
    shared: ptr = load_ptr(qsbr, QSBR_SHARED_OFF)
    seq: u64 = atomic_load_u64_acquire(shared + QSBR_SHARED_WR_SEQ_OFF)
    atomic_store_u64_release(qsbr + QSBR_SEQ_OFF, seq)
    if (atomic_load_u64_relaxed(tstate, TSTATE_EVAL_BREAKER_OFF) & u64(EVAL_EVENTS_MASK)) != u64(0):
        return 2
    wants: i32 = call_ptr(ptr(RT_FRAME_WANTS_INTERP_ADDR), i32, (ptr, tstate), (ptr, frame))
    return 2 if wants != 0 else 1


# cpy: Python/ceval_macros.h:check_periodics, Python/ceval_gil.c:_Py_HandlePending
@mir_fn
def ll_check_pending(tstate: ptr) -> i64:
    """CPython 3.15 `check_periodics_at_end` + monitoring handoff for post-call `CheckBreaker`."""

    frame: ptr = load_ptr(tstate, TSTATE_CURRENT_FRAME_OFF)
    qsbr: ptr = load_ptr(tstate, TSTATE_QSBR_OFF)
    shared: ptr = load_ptr(qsbr, QSBR_SHARED_OFF)
    seq: u64 = atomic_load_u64_acquire(shared + QSBR_SHARED_WR_SEQ_OFF)
    atomic_store_u64_release(qsbr + QSBR_SEQ_OFF, seq)
    if (atomic_load_u64_relaxed(tstate, TSTATE_EVAL_BREAKER_OFF) & u64(EVAL_EVENTS_MASK)) != u64(0):
        # Defer pending interrupts immediately after `LOAD_SPECIAL` + `CALL` (e.g. `with cm:` `__enter__`
        # interrupted by SIGINT must enter the try-range so `__exit__` runs).
        ip: ptr = load_ptr(frame, FRAME_INSTR_PTR_OFF)
        if atomic_load_u8_relaxed(ip - 2, 0) != u8(LOAD_SPECIAL_OP):
            if cpy.Py_HandlePending(tstate) != 0:
                return 0

    wants: i32 = call_ptr(ptr(RT_FRAME_WANTS_INTERP_ADDR), i32, (ptr, tstate), (ptr, frame))
    return 2 if wants != 0 else 1


# cpy: Python/ceval_macros.h:check_periodics, Include/internal/pycore_ceval.h:_PY_EVAL_EVENTS_MASK
@mir_fn
def ll_check_pending_breaker(tstate: ptr, entry_breaker: u64) -> i64:
    """Version check + `ll_check_pending` for cold post-call `CheckBreaker` sites (docs/137 §5.4)."""

    if (atomic_load_u64_relaxed(tstate, TSTATE_EVAL_BREAKER_OFF) & u64(EVAL_VERSION_MASK)) != entry_breaker:
        return 2
    return stub_call(ll_check_pending, tstate)


##
# Registration


def register(reg: StubRegistry) -> None:
    for fn in (
            ll_call,
            ll_make_gen1,
            ll_call_known,
            ll_call_known_defaults,
            ll_call_bound,
            ll_call_getter,
            ll_getattr_hook_fallback,
            ll_call_dunder,
            ll_result_to_bool,
            ll_validate_len_ref,
            ll_getattr,
            ll_getattr_site,
            ll_getattr_site_frameless,
            ll_object_getattribute_fast,
            ll_getattr3_fast,
            ll_getattr3_slow,
            ll_resolve_frameless_call,
            ll_load_special,
            ll_for_iter,
            ll_send,
            _paal_yf_depth1_ended,
            _paal_yf_step_deep,
            ll_yf_step,
            ll_gen_next_fast,
            ll_set_stop_iteration,
            ll_gen_send,
            ll_gen_send_val,
            ll_gen_drain_buf,
            ll_gen_drain_list,
            ll_gen_sum_int,
            ll_check_periodic,
            ll_check_periodic_no_python,
            ll_check_pending,
            ll_check_pending_breaker,
    ):
        reg.register(fn.__name__, fn)
