"""
Pure-Python MIR intrinsics for CPython runtime shims: stackref helpers, frames, scopes, closures, functions, imports,
super, container spreads, async/generator helpers, exceptions, tracebacks, context managers, vectorcall, record
constructors (`NamedTuple`, `dataclass`), isinstance site caches, and profiling probes.

Replaces 53 C++ helpers in `paal/_rt/helpers.cc` with zero-variadic, cross-arch (`amd64` + `arm64`, Linux + Darwin)
compiled native stubs.
"""
import array as _array
import typing as ta

from ...cpy.layout import array_layout
from ..layouts import ENTRY
from ..layouts import LL
from ..layouts import LONG
from ..layouts import OBJ
from ..layouts import ROTE
from ..layouts import PyAsyncMethods
from ..layouts import PyCode
from ..layouts import PyDict
from ..layouts import PyDictKeys
from ..layouts import PyDictValues
from ..layouts import PyErrStackItem
from ..layouts import PyFrame
from ..layouts import PyFunction
from ..layouts import PyLong
from ..layouts import PyObj
from ..layouts import PyThreadState
from ..layouts import PyTuple
from ..layouts import PyType
from ..layouts import PyUnicode
from ..rtconsts import ERR_AITER_ADDR
from ..rtconsts import ERR_ANEXT_ADDR
from ..rtconsts import ERR_DEL_LOCALS_ADDR
from ..rtconsts import ERR_LIST_EXTEND_ADDR
from ..rtconsts import ERR_NOT_MAPPING_ADDR
from ..rtconsts import ERR_QUOTE_ADDR
from ..rtconsts import ERR_RAISE_CALL_MID_ADDR
from ..rtconsts import ERR_RAISE_CALL_PRE_ADDR
from ..rtconsts import ERR_STORE_LOCALS_ADDR
from ..rtconsts import STR_KEYS_ADDR
from ..rtconsts import STR_TUPLE_NEW_ADDR
from ..rtconsts import STR_TUPLE_NEW_HASH
from ..types import NULL
from ..types import ScalarInt
from ..types import atomic_load_i8_relaxed
from ..types import atomic_load_i16_relaxed
from ..types import atomic_load_i32_relaxed
from ..types import atomic_load_i64_relaxed
from ..types import atomic_load_ptr_acquire
from ..types import atomic_load_ptr_relaxed
from ..types import atomic_load_u8_relaxed
from ..types import atomic_load_u64_acquire
from ..types import atomic_load_u64_relaxed
from ..types import atomic_store_ptr_relaxed
from ..types import atomic_store_ptr_release
from ..types import atomic_store_u64_relaxed
from ..types import atomic_store_u64_release
from ..types import bool_
from ..types import call_ptr
from ..types import cpy
from ..types import cstr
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
from ..types import mutex_trylock
from ..types import mutex_unlock
from ..types import ptr
from ..types import rt
from ..types import sr
from ..types import sr_as_obj_borrow
from ..types import sr_steal
from ..types import sr_try_new_compare_strong
from ..types import sr_xclose
from ..types import stack_alloc
from ..types import store_ptr
from ..types import store_sr
from ..types import store_u8
from ..types import store_u64
from ..types import stub_call
from ..types import u8
from ..types import u32
from ..types import u64
from ..types import unlikely


if ta.TYPE_CHECKING:
    from ..compiler import StubRegistry


##
# Layout, type, exception & pinned-string constants


NONE_ADDR: int = LL['none_addr']
TRUE_ADDR: int = LL['true_addr']
FALSE_ADDR: int = LL['false_addr']
EMPTY_STR_ADDR: int = id('')

TYPE_ERROR_ADDR: int = id(TypeError)
SYSTEM_ERROR_ADDR: int = id(SystemError)
NAME_ERROR_ADDR: int = id(NameError)
ATTR_ERROR_ADDR: int = id(AttributeError)
RUNTIME_ERROR_ADDR: int = id(RuntimeError)
UNBOUND_LOCAL_ERROR_ADDR: int = id(UnboundLocalError)
STOP_ASYNC_ITER_ADDR: int = id(StopAsyncIteration)

DICT_TYPE_ADDR: int = OBJ.dict_type_addr
FROZENDICT_TYPE_ADDR: int = OBJ.frozendict_type_addr
LAZY_IMPORT_TYPE_ADDR: int = OBJ.lazy_import_type_addr
TUPLE_TYPE_ADDR: int = OBJ.tuple_type_addr
FUNCTION_TYPE_ADDR: int = OBJ.function_type_addr
METHOD_TYPE_ADDR: int = OBJ.method_type_addr
CFUNCTION_TYPE_ADDR: int = OBJ.builtin_function_type_addr
TYPE_TYPE_ADDR: int = OBJ.type_type_addr
SUPER_TYPE_ADDR: int = OBJ.super_type_addr
INT_TYPE_ADDR: int = LONG['int_type_addr']
BOOL_TYPE_ADDR: int = OBJ.bool_type_addr
UNICODE_TYPE_ADDR: int = OBJ.unicode_type_addr
BYTES_TYPE_ADDR: int = OBJ.bytes_type_addr
FLOAT_TYPE_ADDR: int = LL['float_type_addr']
BASEOBJECT_TYPE_ADDR: int = LL['baseobject_type_addr']
WRAPPER_DESCR_TYPE_ADDR: int = LL['wrapper_descr_type_addr']
GEN_TYPE_ADDR: int = LL['gen_type_addr']
CORO_TYPE_ADDR: int = LL['coro_type_addr']

TPFLAGS_LONG_SUBCLASS: int = LL['tpflags_long_subclass']
BASEOBJECT_TP_HASH: int = LL['baseobject_tp_hash_addr']
BASEOBJECT_TP_RICHCOMPARE: int = LL['baseobject_tp_richcompare_addr']
TYPE_TP_HASH: int = LL['type_tp_hash_addr']
TYPE_TP_RICHCOMPARE: int = LL['type_tp_richcompare_addr']
LONG_TP_HASH: int = LL['long_tp_hash_addr']
LONG_TP_RICHCOMPARE: int = LL['long_tp_richcompare_addr']

TUPLE_NEW_ADDR: int = id(tuple.__new__)
OBJECT_SETATTR_ADDR: int = id(object.__setattr__)

FRAME_LOCALSPLUS_OFF: int = OBJ.frame_localsplus_offset
CODEUNIT_SIZE: int = ScalarInt(OBJ.codeunit_size)
STACKREF_INT_SCALE: int = ScalarInt(OBJ.stackref_int_scale)
STACKREF_INT_TAG: int = ScalarInt(OBJ.stackref_int_tag)
CELL_REF_OFF: int = OBJ.cell_ref_offset
CFUNCTION_ML_OFF: int = OBJ.cfunction_ml_offset
METHOD_FUNC_OFF: int = OBJ.method_func_offset
WRAPPER_DESCR_OWNER_OFF: int = LL['wrapper_descr_owner_offset']
INTERP_COMMON_CONSTS_OFF: int = LL['interp_common_consts_offset']
TYPE_TP_CALL_ADDR: int = LL['type_tp_call_addr']

TSTATE_TID_OFF: int = ENTRY['tstate_tid_offset']
DICT_VALUES_OFF: int = LL['dict_values_offset']


TSTATE_TLBC_INDEX_OFF: int = LL['tstate_tlbc_index_offset']
TCS_FAST_TABLE_ADDR: int = LL['tcs_fast_table_addr']
TCS_FAST_SLOTS: int = LL['tcs_fast_slots']
TCS_GET_SLOW_ADDR: int = LL['tcs_get_slow_addr']
TCS_GROW_ADDR: int = LL['tcs_grow_addr']
TCS_TSTATE_OFF: int = LL['tcs_tstate_offset']
TCS_SLOTS_OFF: int = LL['tcs_slots_offset']
TCS_DEPTH_OFF: int = LL['tcs_depth_offset']
TCS_CAP_OFF: int = LL['tcs_cap_offset']
TCS_FL_STATE_OFF: int = LL['tcs_fl_state_offset']
TCS_FL_DEPTH_MASK: int = LL['tcs_fl_depth_mask']
TCS_FL_EPOCH_SHIFT: int = LL['tcs_fl_epoch_shift']


# cpy: none (PAAL Design A per-thread active-code state lookup)
@mir_inline
def ll_tcs_get(tstate: ptr) -> ptr:
    idx: i64 = i64(load_i32(tstate, TSTATE_TLBC_INDEX_OFF))
    if likely(u64(idx) < u64(TCS_FAST_SLOTS)):
        tcs: ptr = atomic_load_ptr_acquire(ptr(TCS_FAST_TABLE_ADDR) + idx * 8)
        if likely(tcs != NULL and atomic_load_ptr_relaxed(tcs, TCS_TSTATE_OFF) == tstate):
            return tcs
    return call_ptr(ptr(TCS_GET_SLOW_ADDR), ptr, (ptr, tstate))


# cpy: none (PAAL Design A framed active-code stack push)
@mir_inline
def ll_tcs_push_code(tcs: ptr, entry: ptr) -> u64:
    prev_d: u64 = atomic_load_u64_relaxed(tcs, TCS_DEPTH_OFF)
    slots: ptr = atomic_load_ptr_relaxed(tcs, TCS_SLOTS_OFF)
    cap: u64 = atomic_load_u64_relaxed(tcs, TCS_CAP_OFF)
    if unlikely(prev_d >= cap):
        slots = call_ptr(ptr(TCS_GROW_ADDR), ptr, (ptr, tcs))
    atomic_store_ptr_relaxed(slots + i64(prev_d) * 8, 0, entry)
    atomic_store_u64_release(tcs + TCS_DEPTH_OFF, prev_d + u64(1))
    return prev_d


# cpy: none (PAAL Design A framed active-code stack pop)
@mir_inline
def ll_tcs_pop_code(tcs: ptr, prev_d: u64) -> None:
    atomic_store_u64_release(tcs + TCS_DEPTH_OFF, prev_d)


# cpy: none (PAAL Design A framed->frameless depth enter)
@mir_inline
def ll_tcs_fl_enter(tcs: ptr) -> u64:
    prev_s: u64 = atomic_load_u64_relaxed(tcs, TCS_FL_STATE_OFF)
    atomic_store_u64_release(tcs + TCS_FL_STATE_OFF, prev_s + u64(1))
    return prev_s


# cpy: none (PAAL Design A framed->frameless depth exit & zero-epoch bump)
@mir_inline
def ll_tcs_fl_exit(tcs: ptr, prev_s: u64) -> None:
    next_s: u64 = prev_s
    if (prev_s & u64(TCS_FL_DEPTH_MASK)) == u64(0):
        next_s = prev_s + (u64(1) << u64(TCS_FL_EPOCH_SHIFT))
    atomic_store_u64_release(tcs + TCS_FL_STATE_OFF, next_s)


DEFAULT_FUNC_VC_ADDR: int = ENTRY['function_default_vectorcall_addr']
RT_FUNC_VC_ADDR: int = ENTRY['function_rt_vectorcall_addr']
INTERP_MONITORS_OFF: int = ENTRY['interp_monitors_offset']
OWN_MONITORS_ADDR: int = ENTRY['own_monitors_addr']
CODE_MONITORING_OFF: int = OBJ.code_monitoring_offset
CODE_INSTRUMENTATION_VERSION_OFF: int = OBJ.code_instrumentation_version_offset
MONITORING_LOCAL_TOOLS_OFF: int = OBJ.monitoring_local_tools_offset
TSTATE_EVAL_BREAKER_OFF: int = OBJ.tstate_eval_breaker_offset
EVAL_VERSION_MASK: int = ScalarInt(~OBJ.eval_events_mask)

STACKREF_NULL: int = OBJ.stackref_null
STACKREF_ERROR: int = OBJ.stackref_error
STACKREF_OBJ_MASK: int = OBJ.stackref_obj_mask
STACKREF_TAG_REFCNT: int = OBJ.stackref_tag_refcnt
GC_BITS_DEFERRED: int = OBJ.gc_bits_deferred
GC_BITS_SHARED: int = OBJ.gc_bits_shared
IMMORTAL_LOCAL: int = ScalarInt(OBJ.immortal_refcnt_local)

TPFLAGS_TYPE_SUBCLASS: int = LL['tpflags_type_subclass']
TPFLAGS_BASE_EXC_SUBCLASS: int = LL['tpflags_base_exc_subclass']
TPFLAGS_INLINE_VALUES: int = ROTE['tpflags_inline_values']
MAKE_FUNCTION_ANNOTATE: int = LL['make_function_annotate']
GEN_FRAME_STATE_OFF: int = ENTRY['gen_frame_state_offset']
FRAME_CREATED: int = ENTRY['frame_created']

DICT_KEYS_OFF: int = OBJ.dict_keys_offset
DICTKEYS_INDICES_OFF: int = LL['dictkeys_indices_offset']
DICT_KEYS_UNICODE: int = LL['dict_keys_unicode']
DKIX_EMPTY: int = LL['dkix_empty']
DICT_UNICODE_ENTRY_SIZE: int = LL['dict_unicode_entry_size']
DICT_UNICODE_ENTRY_KEY_OFF: int = LL['dict_unicode_entry_key_offset']
DICT_UNICODE_ENTRY_VAL_OFF: int = LL['dict_unicode_entry_value_offset']
DICTVALUES_VALUES_OFF: int = LL['dictvalues_values_offset']
CS_SIZE: int = LL['critical_section_size']

INTRINSIC_FUNC1_SIZE: int = LL['intrinsic_func1_info_size']
INTRINSIC_FUNC1_FUNC_OFF: int = LL['intrinsic_func1_func_offset']
CONVERSION_FUNCS_ADDR: int = LL['conversion_funcs_addr']
INTRINSICS_UNARY_ADDR: int = LL['intrinsics_unary_addr']
FUNC_ATTR_OFFSETS_ADDR: int = LL['func_attr_offsets_addr']

PY_VECTORCALL_ARGUMENTS_OFFSET: int = ScalarInt(1 << 63)
SEEN_NUMBER: int = 3
SEEN_BIG_INT: int = 5
SEEN_ARRAY_INT: int = 7
SEEN_ARRAY_DBL: int = 9
SEEN_IMPURE_TUPLE: int = 11
SEEN_ARRAY_INT_I: int = 13
SEEN_ARRAY_INT_U32: int = 15
SEEN_ARRAY_INT_Q: int = 17
SEEN_ARRAY_INT_B: int = 19
SEEN_ARRAY_FLT: int = 21
SEEN_ARRAY_INT_H: int = 23
SEEN_ARRAY_INT_U16: int = 25
SEEN_ARRAY_FLOAT: int = 27
LONG_THREE_DIGIT_LIMIT: int = 3 * (LONG['both_compact_limit'] // 2)

_ARR = array_layout()
ARR_VALID: int = 1 if _ARR is not None else 0
ARRAY_TYPE_ADDR: int = id(_array.array)
ARR_DESCR_OFF: int = _ARR.ob_descr_offset if _ARR is not None else 0
ARR_DESCR_TC_OFF: int = _ARR.descr_typecode_offset if _ARR is not None else 0
ARR_SIZEOF_C_LONG: int = _ARR.sizeof_c_long if _ARR is not None else 0
CH_d: int = ord('d')
CH_f: int = ord('f')
CH_i: int = ord('i')
CH_q: int = ord('q')
CH_l: int = ord('l')
CH_I: int = ord('I')
CH_B: int = ord('B')
CH_h: int = ord('h')
CH_H: int = ord('H')


##
# Inline helpers (frame accessors, zero-variadic error formatting, exception predicates)


# cpy: Include/internal/pycore_interpframe.h:_PyFrame_GetCode
@mir_inline
def frame_code(frame: ptr) -> ptr:
    return ptr(PyFrame(frame).f_executable & u64(STACKREF_OBJ_MASK))


# cpy: Python/ceval_macros.h:FRAME_CO_NAMES
@mir_inline
def frame_name(frame: ptr, index: u32) -> ptr:
    return PyTuple(PyCode(frame_code(frame)).co_names).ob_item[i64(index)]


# cpy: Include/object.h:PyType_Check
@mir_inline
def is_type_obj(obj: ptr) -> bool_:
    return (PyType(PyObj(obj).ob_type).tp_flags & TPFLAGS_TYPE_SUBCLASS) != 0


# cpy: Include/pyerrors.h:PyExceptionClass_Check
@mir_inline
def is_exc_class(obj: ptr) -> bool_:
    return is_type_obj(obj) and (PyType(obj).tp_flags & TPFLAGS_BASE_EXC_SUBCLASS) != 0


# cpy: Include/pyerrors.h:PyExceptionInstance_Check
@mir_inline
def is_exc_instance(obj: ptr) -> bool_:
    return (PyType(PyObj(obj).ob_type).tp_flags & TPFLAGS_BASE_EXC_SUBCLASS) != 0


# cpy: Python/errors.c:PyErr_SetObject, Objects/unicodeobject.c:PyUnicode_Concat
@mir_inline
def set_err_cstr_suffix(exc_type: ptr, prefix_addr: ptr, c_name: ptr) -> None:
    s_name: ptr = cpy.PyUnicode_FromString(c_name)
    if unlikely(s_name == NULL):
        return
    msg: ptr = cpy.PyUnicode_Concat(prefix_addr, s_name)
    cpy.Py_DecRef(s_name)
    if unlikely(msg == NULL):
        return
    cpy.PyErr_SetObject(exc_type, msg)
    cpy.Py_DecRef(msg)


# cpy: Python/errors.c:PyErr_SetObject, Objects/unicodeobject.c:_PyUnicode_JoinArray
@mir_inline
def set_err_cstr_wrap(exc_type: ptr, pre_addr: ptr, c_name: ptr, suf_addr: ptr) -> None:
    s_name: ptr = cpy.PyUnicode_FromString(c_name)
    if unlikely(s_name == NULL):
        return
    parts: ptr = stack_alloc(24)
    store_ptr(parts, 0, pre_addr)
    store_ptr(parts, 8, s_name)
    store_ptr(parts, 16, suf_addr)
    msg: ptr = cpy.PyUnicode_JoinArray(EMPTY_STR_ADDR, parts, 3)
    cpy.Py_DecRef(s_name)
    if unlikely(msg == NULL):
        return
    cpy.PyErr_SetObject(exc_type, msg)
    cpy.Py_DecRef(msg)


# cpy: Python/errors.c:PyErr_SetObject, Objects/object.c:PyObject_Repr
@mir_inline
def set_err_repr_suffix(exc_type: ptr, prefix_addr: ptr, obj: ptr) -> None:
    s_repr: ptr = cpy.PyObject_Repr(obj)
    if unlikely(s_repr == NULL):
        return
    msg: ptr = cpy.PyUnicode_Concat(prefix_addr, s_repr)
    cpy.Py_DecRef(s_repr)
    if unlikely(msg == NULL):
        return
    cpy.PyErr_SetObject(exc_type, msg)
    cpy.Py_DecRef(msg)


# cpy: Python/errors.c:PyErr_SetObject, Objects/object.c:PyObject_Repr
@mir_inline
def set_err_repr_wrap(exc_type: ptr, pre_addr: ptr, obj: ptr, suf_addr: ptr) -> None:
    s_repr: ptr = cpy.PyObject_Repr(obj)
    if unlikely(s_repr == NULL):
        return
    parts: ptr = stack_alloc(24)
    store_ptr(parts, 0, pre_addr)
    store_ptr(parts, 8, s_repr)
    store_ptr(parts, 16, suf_addr)
    msg: ptr = cpy.PyUnicode_JoinArray(EMPTY_STR_ADDR, parts, 3)
    cpy.Py_DecRef(s_repr)
    if unlikely(msg == NULL):
        return
    cpy.PyErr_SetObject(exc_type, msg)
    cpy.Py_DecRef(msg)


# cpy: Objects/typeobject.c:object_richcompare, Python/pyhash.c:PyObject_GenericHash
@mir_inline
def is_identity_key(obj: ptr) -> bool_:
    tp: ptr = PyObj(obj).ob_type
    if tp == TYPE_TYPE_ADDR:
        return True
    t = PyType(tp)
    if (
            (t.tp_flags & TPFLAGS_TYPE_SUBCLASS) != 0 and
            t.tp_hash == TYPE_TP_HASH and
            t.tp_richcompare == TYPE_TP_RICHCOMPARE
    ):
        return True

    return t.tp_hash == BASEOBJECT_TP_HASH and t.tp_richcompare == BASEOBJECT_TP_RICHCOMPARE


# cpy: Objects/longobject.c:long_hash, Objects/longobject.c:long_richcompare
@mir_inline
def is_plain_int_key(obj: ptr) -> bool_:
    tp: ptr = PyObj(obj).ob_type
    if tp in (INT_TYPE_ADDR, BOOL_TYPE_ADDR):
        return True
    t = PyType(tp)
    return (
        (t.tp_flags & TPFLAGS_LONG_SUBCLASS) != 0 and
        t.tp_hash == LONG_TP_HASH and
        t.tp_richcompare == LONG_TP_RICHCOMPARE
    )


# cpy: none (PAAL pure-key leaf type predicate)
@mir_inline
def is_pure_key_leaf(key: ptr) -> bool_:
    tp: ptr = PyObj(key).ob_type
    if tp in (INT_TYPE_ADDR, UNICODE_TYPE_ADDR, BYTES_TYPE_ADDR, BOOL_TYPE_ADDR) or key == NONE_ADDR:
        return True
    return is_plain_int_key(key) or is_identity_key(key)


# cpy: none (PAAL depth-2 pure-key tuple validator)
@mir_fn
def ll_is_pure_key_tuple_d2(key: ptr) -> i32:
    # Tuple at depth 2: elements must all be pure leaves (depth 3 refuses nested tuples).
    t = PyTuple(key)
    n: i64 = t.ob_size
    if n > 8:
        return 0
    i: i64 = 0
    while i < n:
        if not is_pure_key_leaf(t.ob_item[i]):
            return 0
        i += 1

    return 1


# cpy: none (PAAL depth-1 pure-key tuple validator)
@mir_fn
def ll_is_pure_key_tuple_d1(key: ptr) -> i32:
    t = PyTuple(key)
    n: i64 = t.ob_size
    if n > 8:
        return 0
    i: i64 = 0
    while i < n:
        el: ptr = t.ob_item[i]
        if not is_pure_key_leaf(el):
            if PyObj(el).ob_type != TUPLE_TYPE_ADDR or stub_call(ll_is_pure_key_tuple_d2, el) == 0:
                return 0

        i += 1

    return 1


# cpy: none (PAAL depth-0 pure-key tuple validator)
@mir_fn
def ll_is_pure_key_tuple(key: ptr) -> i32:
    t = PyTuple(key)
    n: i64 = t.ob_size
    if n > 8:
        return 0
    i: i64 = 0
    while i < n:
        el: ptr = t.ob_item[i]
        if not is_pure_key_leaf(el):
            if PyObj(el).ob_type != TUPLE_TYPE_ADDR or stub_call(ll_is_pure_key_tuple_d1, el) == 0:
                return 0

        i += 1

    return 1


# cpy: none (PAAL Tier-1 type/operand feedback probe)
@mir_inline
def profile_seen_inline(word: ptr, value: u64, a_type: i64) -> None:
    cur: u64 = atomic_load_u64_relaxed(word)
    if cur == u64(0):
        if a_type != 0:
            note_val: u64 = value
            if value == u64(SEEN_BIG_INT):
                note_val = u64(INT_TYPE_ADDR)
            elif value in (
                    u64(SEEN_ARRAY_INT),
                    u64(SEEN_ARRAY_INT_I),
                    u64(SEEN_ARRAY_INT_U32),
                    u64(SEEN_ARRAY_INT_Q),
                    u64(SEEN_ARRAY_INT_B),
                    u64(SEEN_ARRAY_INT_H),
                    u64(SEEN_ARRAY_INT_U16),
                    u64(SEEN_ARRAY_DBL),
                    u64(SEEN_ARRAY_FLT),
                    u64(SEEN_ARRAY_FLOAT),
            ):
                note_val = u64(ARRAY_TYPE_ADDR)
            elif value == u64(SEEN_IMPURE_TUPLE):
                note_val = u64(TUPLE_TYPE_ADDR)
            rt.rt_feedback_note_type(ptr(note_val))

        atomic_store_u64_relaxed(word, value)

    elif cur != value and cur != u64(1):
        if a_type != 0:
            if cur == u64(INT_TYPE_ADDR) and value == u64(SEEN_BIG_INT):
                atomic_store_u64_relaxed(word, u64(SEEN_BIG_INT))
                return

            if cur == u64(SEEN_BIG_INT) and value == u64(INT_TYPE_ADDR):
                return

            if cur == u64(TUPLE_TYPE_ADDR) and value == u64(SEEN_IMPURE_TUPLE):
                atomic_store_u64_relaxed(word, u64(SEEN_IMPURE_TUPLE))
                return

            if cur == u64(SEEN_IMPURE_TUPLE) and value == u64(TUPLE_TYPE_ADDR):
                return

            if (
                    cur in (u64(INT_TYPE_ADDR), u64(FLOAT_TYPE_ADDR), u64(SEEN_NUMBER), u64(SEEN_BIG_INT)) and
                    value in (u64(INT_TYPE_ADDR), u64(FLOAT_TYPE_ADDR), u64(SEEN_BIG_INT))
            ):
                if cur != u64(SEEN_NUMBER):
                    atomic_store_u64_relaxed(word, u64(SEEN_NUMBER))
                return

            if (
                    ARR_VALID == 1 and
                    cur in (
                        u64(SEEN_ARRAY_INT),
                        u64(SEEN_ARRAY_INT_I),
                        u64(SEEN_ARRAY_INT_U32),
                        u64(SEEN_ARRAY_INT_Q),
                        u64(SEEN_ARRAY_INT_B),
                        u64(SEEN_ARRAY_INT_H),
                        u64(SEEN_ARRAY_INT_U16),
                    ) and
                    value in (
                        u64(SEEN_ARRAY_INT),
                        u64(SEEN_ARRAY_INT_I),
                        u64(SEEN_ARRAY_INT_U32),
                        u64(SEEN_ARRAY_INT_Q),
                        u64(SEEN_ARRAY_INT_B),
                        u64(SEEN_ARRAY_INT_H),
                        u64(SEEN_ARRAY_INT_U16),
                    )
            ):
                if cur != u64(SEEN_ARRAY_INT):
                    atomic_store_u64_relaxed(word, u64(SEEN_ARRAY_INT))
                return

            if (
                    ARR_VALID == 1 and
                    cur in (u64(SEEN_ARRAY_DBL), u64(SEEN_ARRAY_FLT), u64(SEEN_ARRAY_FLOAT)) and
                    value in (u64(SEEN_ARRAY_DBL), u64(SEEN_ARRAY_FLT), u64(SEEN_ARRAY_FLOAT))
            ):
                if cur != u64(SEEN_ARRAY_FLOAT):
                    atomic_store_u64_relaxed(word, u64(SEEN_ARRAY_FLOAT))
                return

            if (
                    ARR_VALID == 1 and
                    cur in (
                        u64(ARRAY_TYPE_ADDR),
                        u64(SEEN_ARRAY_INT),
                        u64(SEEN_ARRAY_INT_I),
                        u64(SEEN_ARRAY_INT_U32),
                        u64(SEEN_ARRAY_INT_Q),
                        u64(SEEN_ARRAY_INT_B),
                        u64(SEEN_ARRAY_INT_H),
                        u64(SEEN_ARRAY_INT_U16),
                        u64(SEEN_ARRAY_DBL),
                        u64(SEEN_ARRAY_FLT),
                        u64(SEEN_ARRAY_FLOAT),
                    ) and
                    value in (
                        u64(ARRAY_TYPE_ADDR),
                        u64(SEEN_ARRAY_INT),
                        u64(SEEN_ARRAY_INT_I),
                        u64(SEEN_ARRAY_INT_U32),
                        u64(SEEN_ARRAY_INT_Q),
                        u64(SEEN_ARRAY_INT_B),
                        u64(SEEN_ARRAY_INT_H),
                        u64(SEEN_ARRAY_INT_U16),
                        u64(SEEN_ARRAY_DBL),
                        u64(SEEN_ARRAY_FLT),
                        u64(SEEN_ARRAY_FLOAT),
                    )
            ):
                if cur != u64(ARRAY_TYPE_ADDR):
                    atomic_store_u64_relaxed(word, u64(ARRAY_TYPE_ADDR))
                return

        atomic_store_u64_relaxed(word, u64(1))


##
# Stackref primitives (`paal_sr_*`)


# cpy: Include/internal/pycore_stackref.h:PyStackRef_DUP
@mir_fn
def ll_sr_dup(ref: sr) -> sr:
    if (u64(ref) & u64(STACKREF_TAG_REFCNT)) == u64(0):
        if PyObj(ptr(ref)).ob_ref_local != u32(IMMORTAL_LOCAL):
            cpy.Py_IncRef(ptr(ref))

    return ref


# cpy: Include/internal/pycore_stackref.h:_PyStackRef_FromPyObjectNew
@mir_fn
def ll_sr_new(obj: ptr) -> sr:
    o = PyObj(obj)
    if (o.ob_gc_bits & u8(GC_BITS_DEFERRED)) != u8(0) or o.ob_ref_local == u32(IMMORTAL_LOCAL):
        return sr(u64(obj) | u64(STACKREF_TAG_REFCNT))
    cpy.Py_IncRef(obj)
    return sr(obj)


# cpy: Include/internal/pycore_stackref.h:_PyStackRef_FromPyObjectNew
@mir_fn
def ll_sr_new_nullable(obj: ptr) -> sr:
    if obj == NULL:
        return STACKREF_NULL
    o = PyObj(obj)
    if (o.ob_gc_bits & u8(GC_BITS_DEFERRED)) != u8(0) or o.ob_ref_local == u32(IMMORTAL_LOCAL):
        return sr(u64(obj) | u64(STACKREF_TAG_REFCNT))
    cpy.Py_IncRef(obj)
    return sr(obj)


# cpy: Include/internal/pycore_stackref.h:PyStackRef_CLOSE
@mir_fn
def ll_sr_close(ref: sr) -> None:
    if (u64(ref) & u64(STACKREF_TAG_REFCNT)) == u64(0):
        if PyObj(ptr(ref)).ob_ref_local != u32(IMMORTAL_LOCAL):
            cpy.Py_DecRef(ptr(ref))


# cpy: Include/internal/pycore_stackref.h:PyStackRef_AsPyObjectSteal
@mir_fn
def ll_sr_as_object_steal(ref: sr) -> ptr:
    obj: ptr = ptr(u64(ref) & u64(STACKREF_OBJ_MASK))
    if (u64(ref) & u64(STACKREF_TAG_REFCNT)) != u64(0):
        if PyObj(obj).ob_ref_local != u32(IMMORTAL_LOCAL):
            cpy.Py_IncRef(obj)

    return obj


##
# Frames, constants, names, globals, scopes & closures


# cpy: Python/bytecodes.c:LOAD_CONST, Python/ceval_macros.h:FRAME_CO_CONSTS
@mir_fn
def ll_frame_const(frame: ptr, index: u32) -> ptr:
    return PyTuple(PyCode(frame_code(frame)).co_consts).ob_item[i64(index)]


# cpy: Python/ceval_macros.h:FRAME_CO_NAMES
@mir_fn
def ll_frame_name(frame: ptr, index: u32) -> ptr:
    return frame_name(frame, index)


# cpy: Python/bytecodes.c:LOAD_COMMON_CONSTANT
@mir_fn
def ll_common_constant(tstate: ptr, oparg: u32) -> ptr:
    interp: ptr = PyThreadState(tstate).interp
    return load_ptr(interp, INTERP_COMMON_CONSTS_OFF + i64(oparg) * 8)


# cpy: Python/bytecodes.c:LOAD_FAST_CHECK, Python/ceval.c:_PyEval_FormatExcCheckArg
@mir_fn
def ll_unbound_local(tstate: ptr, frame: ptr, oparg: u32) -> None:
    name: ptr = PyTuple(PyCode(frame_code(frame)).co_localsplusnames).ob_item[i64(oparg)]
    cpy.PyEval_FormatExcCheckArg(
        tstate,
        UNBOUND_LOCAL_ERROR_ADDR,
        cstr("cannot access local variable '%s' where it is not associated with a value"),
        name,
    )


# cpy: Python/bytecodes.c:_UNPACK_SEQUENCE, Python/ceval.c:_PyEval_UnpackIterableStackRef
@mir_fn
def ll_unpack_sequence(tstate: ptr, seq: ptr, oparg: i32, sp: ptr) -> i32:
    res: i32 = cpy.PyEval_UnpackIterableStackRef(tstate, seq, oparg, -1, sp)
    cpy.Py_DecRef(seq)
    return res


# cpy: Python/bytecodes.c:CONVERT_VALUE, Python/ceval.c:_PyEval_ConversionFuncs
@mir_fn
def ll_convert_value(oparg: u32, value: ptr) -> ptr:
    fn: ptr = load_ptr(CONVERSION_FUNCS_ADDR, i64(oparg) * 8)
    return call_ptr(fn, ptr, (ptr, value))


# cpy: Python/bytecodes.c:_CALL_INTRINSIC_1, Python/intrinsics.c:_PyIntrinsics_UnaryFunctions
@mir_fn
def ll_call_intrinsic_1(tstate: ptr, oparg: u32, value: ptr) -> ptr:
    fn: ptr = load_ptr(INTRINSICS_UNARY_ADDR, i64(oparg) * INTRINSIC_FUNC1_SIZE + INTRINSIC_FUNC1_FUNC_OFF)
    return call_ptr(fn, ptr, (ptr, tstate), (ptr, value))


# cpy: Python/bytecodes.c:MAKE_CELL, Objects/cellobject.c:PyCell_New
@mir_fn
def ll_make_cell(frame: ptr, oparg: u32) -> i32:
    slot: ptr = frame + FRAME_LOCALSPLUS_OFF + i64(oparg) * 8
    tmp: sr = load_sr(slot)
    cell: ptr = cpy.PyCell_New(sr_as_obj_borrow(tmp))
    if unlikely(cell == NULL):
        return -1
    store_sr(slot, sr_steal(cell))
    if tmp != STACKREF_NULL:
        stub_call(ll_sr_close, tmp)
    return 0


# cpy: Python/bytecodes.c:COPY_FREE_VARS
@mir_fn
def ll_copy_free_vars(frame: ptr, oparg: u32) -> None:
    co = PyCode(frame_code(frame))
    func: ptr = ptr(PyFrame(frame).f_funcobj & u64(STACKREF_OBJ_MASK))
    closure = PyTuple(PyFunction(func).func_closure)
    lp: ptr = frame + FRAME_LOCALSPLUS_OFF
    n: i64 = i64(oparg)
    off: i64 = i64(co.co_nlocalsplus) - n
    i: i64 = 0
    while i < n:
        store_sr(lp, (off + i) * 8, stub_call(ll_sr_new, closure.ob_item[i]))
        i += 1


# cpy: Python/bytecodes.c:LOAD_DEREF, Include/internal/pycore_cell.h:_PyCell_GetStackRef
@mir_fn
def ll_load_deref(tstate: ptr, frame: ptr, oparg: u32) -> ptr:
    cell: ptr = sr_as_obj_borrow(load_sr(frame, FRAME_LOCALSPLUS_OFF + i64(oparg) * 8))
    val_slot: ptr = cell + CELL_REF_OFF
    val: ptr = atomic_load_ptr_acquire(val_slot)
    out: ptr = NULL
    if val != NULL:
        out = rt.rt_try_incref_compare_strong(val_slot, val, NULL)
    if out == NULL:
        out = cpy.PyCell_Get(cell)
    if out == NULL:
        cpy.PyEval_FormatExcUnbound(tstate, frame_code(frame), i32(oparg))
    return out


# cpy: Python/bytecodes.c:STORE_DEREF, Objects/cellobject.c:PyCell_Set
@mir_fn
def ll_store_deref(frame: ptr, oparg: u32, v: ptr) -> None:
    cell: ptr = sr_as_obj_borrow(load_sr(frame, FRAME_LOCALSPLUS_OFF + i64(oparg) * 8))
    cpy.PyCell_Set(cell, v)


# cpy: Python/bytecodes.c:_MAKE_FUNCTION, Objects/funcobject.c:_PyFunction_SetVersion
@mir_fn
def ll_make_function(frame: ptr, codeobj: ptr) -> ptr:
    func: ptr = cpy.PyFunction_New(codeobj, PyFrame(frame).f_globals)
    if func != NULL:
        # On Py_GIL_DISABLED, _PyFunction_SetVersion is a single non-atomic store to func_version (no version cache).
        PyFunction(func).func_version = PyCode(codeobj).co_version
    return func


# cpy: Python/bytecodes.c:SET_FUNCTION_ATTRIBUTE, Python/ceval.c:_Py_FunctionAttributeOffsets
@mir_fn
def ll_set_function_attribute(func: ptr, oparg: u32, attr: ptr) -> None:
    off: i64 = load_i64(FUNC_ATTR_OFFSETS_ADDR, i64(oparg) * 8)
    store_ptr(func, off, attr)


# cpy: Python/bytecodes.c:STORE_GLOBAL
@mir_fn
def ll_store_global(frame: ptr, oparg: u32, v: ptr) -> i32:
    return cpy.PyDict_SetItem(PyFrame(frame).f_globals, frame_name(frame, oparg), v)


# cpy: Python/bytecodes.c:_LOAD_GLOBAL, Python/ceval.c:_PyEval_LoadGlobalStackRef
# cpy: Objects/dictobject.c:_PyDict_LoadGlobalStackRef
@mir_fn
def ll_load_global(tstate: ptr, frame: ptr, oparg: u32) -> u64:
    f = PyFrame(frame)
    name: ptr = frame_name(frame, oparg >> u32(1))
    globs: ptr = f.f_globals
    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    if (
            (PyObj(globs).ob_type == DICT_TYPE_ADDR or PyObj(globs).ob_type == FROZENDICT_TYPE_ADDR) and
            (PyDict(globs).ob_tid == tid or (PyDict(globs).ob_gc_bits & u8(GC_BITS_SHARED)) != u8(0))
    ):
        if atomic_load_ptr_relaxed(globs, DICT_VALUES_OFF) == NULL:
            keys: ptr = atomic_load_ptr_acquire(globs + DICT_KEYS_OFF)
            k = PyDictKeys(keys)
            if k.dk_kind == u8(DICT_KEYS_UNICODE):
                h: i64 = PyUnicode(name).hash
                if h != -1:
                    mask: u64 = (u64(1) << u64(k.dk_log2_size)) - u64(1)
                    perturb: u64 = u64(h)
                    i: u64 = perturb & mask
                    entries: ptr = _rt_dictkeys_entries(keys)
                    while True:
                        ix: i64 = _rt_dictkeys_get_index(keys, i)
                        if ix == DKIX_EMPTY:
                            break

                        if ix >= 0:
                            ent: ptr = entries + ix * DICT_UNICODE_ENTRY_SIZE
                            if atomic_load_ptr_acquire(ent + DICT_UNICODE_ENTRY_KEY_OFF) == name:
                                val_slot: ptr = ent + DICT_UNICODE_ENTRY_VAL_OFF
                                val: ptr = atomic_load_ptr_acquire(val_slot)
                                if val != NULL:
                                    got: ptr = sr_try_new_compare_strong(val_slot, val, tid)
                                    if got != NULL:
                                        if PyObj(got).ob_type != LAZY_IMPORT_TYPE_ADDR:
                                            return u64(got)
                                        decref(got, tid)

                                break

                        perturb >>= u64(5)
                        i = (i * u64(5) + perturb + u64(1)) & mask

    ref_buf: ptr = stack_alloc(8)
    store_u64(ref_buf, u64(STACKREF_NULL))
    cpy.PyEval_LoadGlobalStackRef(globs, f.f_builtins, name, ref_buf)
    bits: u64 = load_u64(ref_buf)
    return u64(0) if bits == u64(STACKREF_NULL) else bits


# cpy: Python/bytecodes.c:LOAD_NAME, Python/ceval.c:_PyEval_LoadName
@mir_fn
def ll_load_name(tstate: ptr, frame: ptr, oparg: u32) -> ptr:
    return cpy.PyEval_LoadName(tstate, frame, frame_name(frame, oparg))


# cpy: Python/bytecodes.c:STORE_NAME
@mir_fn
def ll_store_name(tstate: ptr, frame: ptr, oparg: u32, v: ptr) -> i32:
    name: ptr = frame_name(frame, oparg)
    ns: ptr = PyFrame(frame).f_locals
    if unlikely(ns == NULL):
        set_err_repr_suffix(SYSTEM_ERROR_ADDR, ERR_STORE_LOCALS_ADDR, name)
        return -1

    if PyObj(ns).ob_type == DICT_TYPE_ADDR:
        return cpy.PyDict_SetItem(ns, name, v)
    return cpy.PyObject_SetItem(ns, name, v)


# cpy: Python/bytecodes.c:DELETE_NAME
@mir_fn
def ll_delete_name(tstate: ptr, frame: ptr, oparg: u32) -> i32:
    name: ptr = frame_name(frame, oparg)
    ns: ptr = PyFrame(frame).f_locals
    if unlikely(ns == NULL):
        set_err_repr_suffix(SYSTEM_ERROR_ADDR, ERR_DEL_LOCALS_ADDR, name)
        return -1

    if cpy.PyObject_DelItem(ns, name) != 0:
        cpy.PyEval_FormatExcCheckArg(tstate, NAME_ERROR_ADDR, cstr("name '%.200s' is not defined"), name)
        return -1

    return 0


# cpy: Python/bytecodes.c:LOAD_LOCALS
@mir_fn
def ll_load_locals(tstate: ptr, frame: ptr) -> ptr:
    ns: ptr = PyFrame(frame).f_locals
    if unlikely(ns == NULL):
        cpy.PyErr_SetString(SYSTEM_ERROR_ADDR, cstr('no locals found'))
        return NULL

    cpy.Py_IncRef(ns)
    return ns


# cpy: Python/bytecodes.c:LOAD_FROM_DICT_OR_GLOBALS, Objects/lazyimportobject.c:_PyLazyImport_Reify
@mir_fn
def ll_load_from_dict_or_globals(tstate: ptr, frame: ptr, oparg: u32, mapping: ptr) -> ptr:
    name: ptr = frame_name(frame, oparg)
    v_buf: ptr = stack_alloc(8)
    store_ptr(v_buf, NULL)
    if cpy.PyMapping_GetOptionalItem(mapping, name, v_buf) < 0:
        return NULL
    v: ptr = load_ptr(v_buf)
    if v != NULL:
        if unlikely(PyObj(v).ob_type == LAZY_IMPORT_TYPE_ADDR):
            reified: ptr = cpy.PyLazyImport_Reify(tstate, v, name, mapping)
            cpy.Py_DecRef(v)
            return reified
        return v
    f = PyFrame(frame)
    ref_buf: ptr = stack_alloc(8)
    store_u64(ref_buf, u64(STACKREF_NULL))
    cpy.PyEval_LoadGlobalStackRef(f.f_globals, f.f_builtins, name, ref_buf)
    ref: sr = load_sr(ref_buf)
    if ref == STACKREF_NULL:
        return NULL
    return stub_call(ll_sr_as_object_steal, ref)


# cpy: Python/bytecodes.c:LOAD_FROM_DICT_OR_DEREF, Objects/lazyimportobject.c:_PyLazyImport_Reify
@mir_fn
def ll_load_from_dict_or_deref(tstate: ptr, frame: ptr, oparg: u32, class_dict: ptr) -> ptr:
    co: ptr = frame_code(frame)
    name: ptr = PyTuple(PyCode(co).co_localsplusnames).ob_item[i64(oparg)]
    v_buf: ptr = stack_alloc(8)
    store_ptr(v_buf, NULL)
    if cpy.PyMapping_GetOptionalItem(class_dict, name, v_buf) < 0:
        return NULL
    v: ptr = load_ptr(v_buf)
    if v == NULL:
        cell: ptr = sr_as_obj_borrow(load_sr(frame, FRAME_LOCALSPLUS_OFF + i64(oparg) * 8))
        v = cpy.PyCell_Get(cell)
        if v == NULL:
            cpy.PyEval_FormatExcUnbound(tstate, co, i32(oparg))
            return NULL
    elif unlikely(PyObj(v).ob_type == LAZY_IMPORT_TYPE_ADDR):
        reified: ptr = cpy.PyLazyImport_Reify(tstate, v, name, class_dict)
        cpy.Py_DecRef(v)
        return reified

    return v


# cpy: Python/bytecodes.c:_LOAD_SUPER_ATTR, Python/bytecodes.c:LOAD_SUPER_ATTR_ATTR
# cpy: Objects/typeobject.c:_PySuper_Lookup
@mir_fn
def ll_load_super_attr(tstate: ptr, frame: ptr, oparg: u32, global_super: ptr, cls: ptr, self_obj: ptr) -> ptr:
    name: ptr = frame_name(frame, oparg >> u32(2))
    if global_super == SUPER_TYPE_ADDR and is_type_obj(cls):
        return cpy.PySuper_Lookup(cls, self_obj, name, NULL)
    args: ptr = stack_alloc(16)
    store_ptr(args, 0, cls)
    store_ptr(args, 8, self_obj)
    sup: ptr = cpy.PyObject_Vectorcall(global_super, args, u64(oparg & u32(2)), NULL)
    if unlikely(sup == NULL):
        return NULL
    attr: ptr = cpy.PyObject_GetAttr(sup, name)
    cpy.Py_DecRef(sup)
    return attr


# cpy: Python/bytecodes.c:IMPORT_NAME, Python/ceval.c:_PyEval_LazyImportName
# cpy: Python/ceval.c:_PyEval_ImportName
@mir_fn
def ll_import_name(tstate: ptr, frame: ptr, oparg: u32, fromlist: ptr, level: ptr) -> ptr:
    name: ptr = frame_name(frame, oparg >> u32(2))
    f = PyFrame(frame)
    if (oparg & u32(2)) == u32(0):
        return cpy.PyEval_LazyImportName(
            tstate, f.f_builtins, f.f_globals, f.f_locals, name, fromlist, level, i32(oparg & u32(1)),
        )
    return cpy.PyEval_ImportName(tstate, f.f_builtins, f.f_globals, f.f_locals, name, fromlist, level)


# cpy: Python/bytecodes.c:IMPORT_FROM, Objects/lazyimportobject.c:_PyEval_LazyImportFrom
# cpy: Python/ceval.c:_PyEval_ImportFrom
@mir_fn
def ll_import_from(tstate: ptr, frame: ptr, oparg: u32, from_mod: ptr) -> ptr:
    name: ptr = frame_name(frame, oparg)
    if unlikely(PyObj(from_mod).ob_type == LAZY_IMPORT_TYPE_ADDR):
        return cpy.PyEval_LazyImportFrom(tstate, frame, from_mod, name)
    return cpy.PyEval_ImportFrom(tstate, from_mod, name)


##
# Container spreads (`LIST_EXTEND`, `DICT_UPDATE`, `DICT_MERGE`)


# cpy: Python/bytecodes.c:_LIST_EXTEND, Objects/listobject.c:_PyList_Extend
@mir_fn
def ll_list_extend(tstate: ptr, lst: ptr, iterable: ptr) -> i32:
    none_val: ptr = cpy.PyList_ExtendInternal(lst, iterable)
    if unlikely(none_val == NULL):
        if (
                cpy.PyErr_ExceptionMatches(TYPE_ERROR_ADDR) != 0 and
                PyType(PyObj(iterable).ob_type).tp_iter == NULL and
                cpy.PySequence_Check(iterable) == 0
        ):
            cpy.PyErr_Clear()
            set_err_cstr_suffix(TYPE_ERROR_ADDR, ERR_LIST_EXTEND_ADDR, PyType(PyObj(iterable).ob_type).tp_name)

        return -1

    cpy.Py_DecRef(none_val)
    return 0


# cpy: Python/bytecodes.c:_DICT_UPDATE
@mir_fn
def ll_dict_update(tstate: ptr, dict_obj: ptr, update: ptr) -> i32:
    err: i32 = cpy.PyDict_Update(dict_obj, update)
    if unlikely(err < 0):
        if cpy.PyErr_ExceptionMatches(ATTR_ERROR_ADDR) != 0:
            exc: ptr = cpy.PyErr_GetRaisedException()
            has_keys: i32 = cpy.PyObject_HasAttrWithError(update, ptr(STR_KEYS_ADDR))
            if has_keys == 0:
                if exc != NULL:
                    cpy.Py_DecRef(exc)
                fqn: ptr = cpy.PyType_GetFullyQualifiedName(PyObj(update).ob_type)
                if fqn != NULL:
                    parts: ptr = stack_alloc(24)
                    store_ptr(parts, 0, ptr(ERR_QUOTE_ADDR))
                    store_ptr(parts, 8, fqn)
                    store_ptr(parts, 16, ptr(ERR_NOT_MAPPING_ADDR))
                    msg: ptr = cpy.PyUnicode_JoinArray(ptr(EMPTY_STR_ADDR), parts, 3)
                    cpy.Py_DecRef(fqn)
                    if msg != NULL:
                        cpy.PyErr_SetObject(ptr(TYPE_ERROR_ADDR), msg)
                        cpy.Py_DecRef(msg)
                else:
                    cpy.PyErr_Clear()
                    set_err_cstr_wrap(
                        TYPE_ERROR_ADDR, ERR_QUOTE_ADDR, PyType(PyObj(update).ob_type).tp_name, ERR_NOT_MAPPING_ADDR,
                    )
            elif has_keys > 0:
                cpy.PyErr_SetRaisedException(exc)
            elif exc != NULL:
                cpy._PyErr_ChainExceptions1(exc)  # noqa: SLF001

        return -1

    return 0


# cpy: Python/bytecodes.c:_DICT_MERGE, Objects/dictobject.c:_PyDict_MergeUniq
@mir_fn
def ll_dict_merge(tstate: ptr, callable_obj: ptr, dict_obj: ptr, update: ptr) -> i32:
    dupkey_buf: ptr = stack_alloc(8)
    store_ptr(dupkey_buf, NULL)
    err: i32 = cpy.PyDict_MergeUniq(dict_obj, update, dupkey_buf)
    if unlikely(err < 0):
        dupkey: ptr = load_ptr(dupkey_buf)
        cpy.PyEval_FormatKwargsError(tstate, callable_obj, update, dupkey)
        if dupkey != NULL:
            cpy.Py_DecRef(dupkey)
        return -1

    return 0


##
# Async, generator, exception, traceback & context-manager shims


# cpy: Python/bytecodes.c:_GET_ITER, Python/ceval.c:_PyEval_GetIter
@mir_fn
def ll_get_iter(iterable_sr: sr, idx_out: ptr, oparg: i32) -> sr:
    return cpy.PyEval_GetIter(iterable_sr, idx_out, oparg)


# cpy: Python/bytecodes.c:GET_AWAITABLE, Python/ceval.c:_PyEval_GetAwaitable
@mir_fn
def ll_get_awaitable(iterable: ptr, oparg: i32) -> ptr:
    if PyObj(iterable).ob_type == ptr(CORO_TYPE_ADDR):
        # A freshly created coroutine (`FRAME_CREATED`) cannot already be awaited (`_PyGen_yf == NULL`).
        if atomic_load_u8_relaxed(iterable, GEN_FRAME_STATE_OFF) == u8(FRAME_CREATED):
            cpy.Py_IncRef(iterable)
            return iterable

    return cpy.PyEval_GetAwaitable(iterable, oparg)


# cpy: Python/bytecodes.c:GET_ANEXT, Python/ceval.c:_PyEval_GetANext
@mir_fn
def ll_get_anext(obj: ptr) -> ptr:
    return cpy.PyEval_GetANext(obj)


# cpy: Python/bytecodes.c:GET_AITER
@mir_fn
def ll_get_aiter(obj: ptr) -> ptr:
    tp = PyType(PyObj(obj).ob_type)
    am: ptr = tp.tp_as_async
    getter: ptr = PyAsyncMethods(am).am_aiter if am != NULL else NULL
    if unlikely(getter == NULL):
        set_err_cstr_suffix(TYPE_ERROR_ADDR, ERR_AITER_ADDR, tp.tp_name)
        return NULL

    it: ptr = call_ptr(getter, ptr, (ptr, obj))
    if unlikely(it == NULL):
        return NULL
    it_tp = PyType(PyObj(it).ob_type)
    it_am: ptr = it_tp.tp_as_async
    if unlikely(it_am == NULL or PyAsyncMethods(it_am).am_anext == NULL):
        set_err_cstr_suffix(TYPE_ERROR_ADDR, ERR_ANEXT_ADDR, it_tp.tp_name)
        cpy.Py_DecRef(it)
        return NULL

    return it


# cpy: Python/bytecodes.c:_END_ASYNC_FOR
@mir_fn
def ll_end_async_for(tstate: ptr, exc: ptr) -> i32:
    if cpy.PyErr_GivenExceptionMatches(exc, STOP_ASYNC_ITER_ADDR) != 0:
        return 1
    cpy.Py_IncRef(exc)
    cpy.PyErr_SetRaisedExceptionInternal(tstate, exc)
    return 0


# cpy: Python/errors.c:PyErr_Occurred
@mir_fn
def ll_err_occurred(tstate: ptr) -> ptr:
    return cpy.PyErr_Occurred()


# cpy: Python/bytecodes.c:PUSH_EXC_INFO
@mir_fn
def ll_push_exc_info(tstate: ptr, exc: ptr) -> ptr:
    ei = PyErrStackItem(PyThreadState(tstate).exc_info)
    prev: ptr = ei.exc_value
    cpy.Py_IncRef(exc)
    ei.exc_value = exc
    return prev if prev != NULL else NONE_ADDR


# cpy: Include/cpython/pystate.h:_PyErr_StackItem
@mir_fn
def ll_exc_info_value(tstate: ptr) -> ptr:
    prev: ptr = PyErrStackItem(PyThreadState(tstate).exc_info).exc_value
    if prev != NULL:
        cpy.Py_IncRef(prev)
        return prev

    return NONE_ADDR


# cpy: Python/bytecodes.c:CHECK_EXC_MATCH, Python/ceval.c:_PyEval_CheckExceptTypeValid
@mir_fn
def ll_check_exc_match(tstate: ptr, left: ptr, right: ptr) -> ptr:
    if unlikely(cpy.PyEval_CheckExceptTypeValid(tstate, right) < 0):
        return NULL
    return TRUE_ADDR if cpy.PyErr_GivenExceptionMatches(left, right) != 0 else FALSE_ADDR


# cpy: Python/bytecodes.c:POP_EXCEPT
@mir_fn
def ll_pop_except(tstate: ptr, exc_value: ptr) -> None:
    ei = PyErrStackItem(PyThreadState(tstate).exc_info)
    old: ptr = ei.exc_value
    ei.exc_value = NULL if exc_value == NONE_ADDR else exc_value
    if old != NULL:
        cpy.Py_DecRef(old)


# cpy: Python/bytecodes.c:WITH_EXCEPT_START
@mir_fn
def ll_with_except_start(window: ptr) -> ptr:
    val_o: ptr = sr_as_obj_borrow(load_sr(window, 32))
    exit_func_o: ptr = sr_as_obj_borrow(load_sr(window, 0))
    self_sr: sr = load_sr(window, 8)
    exc_cls: ptr = PyObj(val_o).ob_type
    orig_tb: ptr = cpy.PyException_GetTraceback(val_o)
    tb: ptr = orig_tb if orig_tb != NULL else NONE_ADDR
    stack: ptr = stack_alloc(40)
    store_ptr(stack, 0, NULL)
    store_ptr(stack, 8, sr_as_obj_borrow(self_sr))
    store_ptr(stack, 16, exc_cls)
    store_ptr(stack, 24, val_o)
    store_ptr(stack, 32, tb)
    has_self: i64 = 0 if self_sr == STACKREF_NULL else 1
    args_ptr: ptr = stack + (2 - has_self) * 8
    nargsf: u64 = u64(3 + has_self) | u64(PY_VECTORCALL_ARGUMENTS_OFFSET)
    res_o: ptr = cpy.PyObject_Vectorcall(exit_func_o, args_ptr, nargsf, NULL)
    if orig_tb != NULL:
        cpy.Py_DecRef(orig_tb)
    return res_o


# cpy: Python/bytecodes.c:error, Python/pystate.c:PyThreadState_GetFrame
# cpy: Python/traceback.c:PyTraceBack_Here
@mir_fn
def ll_traceback_here(tstate: ptr, frame: ptr) -> None:
    if unlikely(cpy.PyErr_Occurred() == NULL):
        cpy.PyErr_SetString(SYSTEM_ERROR_ADDR, cstr('error return without exception set'))
    frame_obj: ptr = cpy.PyThreadState_GetFrame(tstate)
    if frame_obj != NULL:
        cpy.PyTraceBack_Here(frame_obj)
        cpy.Py_DecRef(frame_obj)

    if unlikely(cpy.PyErr_Occurred() == NULL):
        cpy.PyErr_NoMemory()


# cpy: Python/bytecodes.c:exception_unwind
@mir_fn
def ll_enter_exception_handler(tstate: ptr, frame: ptr, bytecode: ptr, packed: u64) -> None:
    """
    Shared framed exception landing-pad teardown (docs/137 §5.4): optional traceback recording, taking the raised
    exception, closing stack slots above handler level, optional tagged `lasti` push, exception steal, and SP update.

    `packed` bit layout:
      - bits 0..15:  `base_slot` (`nlp + handler.level`)
      - bits 16..31: `above` (`max(0, depth - handler.level)`)
      - bit 32:      `traceback`
      - bit 33:      `lasti`
      - bit 34:      `restored` (compute `lasti` from `frame->instr_ptr - bytecode`)
      - bits 35..63: `lasti_unit` (`offset // codeunit_size` when `lasti` and not `restored`)
    """

    if (packed & (u64(1) << 32)) != u64(0):
        stub_call(ll_traceback_here, tstate, frame)

    exc: ptr = cpy.PyErr_GetRaisedException()
    base_slot: i64 = i64(packed & u64(0xFFFF))
    above: i64 = i64((packed >> 16) & u64(0xFFFF))
    slots: ptr = frame + FRAME_LOCALSPLUS_OFF + base_slot * 8
    if above > 0:
        i: i64 = 0
        while i < above:
            ref: sr = load_sr(slots, i * 8)
            store_sr(slots, i * 8, STACKREF_NULL)
            if ref != STACKREF_NULL and (u64(ref) & u64(STACKREF_TAG_REFCNT)) == u64(0):
                stub_call(ll_sr_close, ref)
            i += 1

    dst: ptr = slots
    if (packed & (u64(1) << 33)) != u64(0):
        if (packed & (u64(1) << 34)) != u64(0):
            ip: ptr = PyFrame(frame).instr_ptr
            idx: i64 = (i64(ip) - i64(bytecode)) // i64(CODEUNIT_SIZE)
        else:
            idx = i64(packed >> 35)
        store_sr(dst, 0, sr(idx * i64(STACKREF_INT_SCALE) + i64(STACKREF_INT_TAG)))
        dst = dst + 8

    store_sr(dst, 0, sr_steal(exc))
    PyFrame(frame).stackpointer = dst + 8


# cpy: Python/ceval.h:do_raise, Python/bytecodes.c:RAISE_VARARGS
@mir_fn
def ll_raise(tstate: ptr, exc: ptr, cause: ptr) -> i32:
    if exc == NULL:
        ei_p: ptr = PyThreadState(tstate).exc_info
        while True:
            cur_v: ptr = PyErrStackItem(ei_p).exc_value
            prev_p: ptr = PyErrStackItem(ei_p).previous_item
            if (cur_v == NULL or cur_v == NONE_ADDR) and prev_p != NULL:  # noqa: SIM109
                ei_p = prev_p
            else:
                break

        val0: ptr = PyErrStackItem(ei_p).exc_value
        if val0 == NULL or val0 == NONE_ADDR:  # noqa: SIM109
            cpy.PyErr_SetString(RUNTIME_ERROR_ADDR, cstr('No active exception to reraise'))
            return 0

        cpy.Py_IncRef(val0)
        cpy.PyErr_SetRaisedException(val0)
        return 1

    exc_type: ptr = NULL
    value: ptr = NULL
    if is_exc_class(exc):
        value = cpy.PyObject_CallNoArgs(exc)
        if unlikely(value == NULL):
            cpy.Py_DecRef(exc)
            if cause != NULL:
                cpy.Py_DecRef(cause)
            return 0

        if unlikely(not is_exc_instance(value)):
            r_exc: ptr = cpy.PyObject_Repr(exc)
            r_vtp: ptr = cpy.PyObject_Repr(PyObj(value).ob_type) if r_exc != NULL else NULL
            if r_exc != NULL and r_vtp != NULL:
                parts: ptr = stack_alloc(32)
                store_ptr(parts, 0, ptr(ERR_RAISE_CALL_PRE_ADDR))
                store_ptr(parts, 8, r_exc)
                store_ptr(parts, 16, ptr(ERR_RAISE_CALL_MID_ADDR))
                store_ptr(parts, 24, r_vtp)
                msg: ptr = cpy.PyUnicode_JoinArray(ptr(EMPTY_STR_ADDR), parts, 4)
                if msg != NULL:
                    cpy.PyErr_SetObject(ptr(TYPE_ERROR_ADDR), msg)
                    cpy.Py_DecRef(msg)
            if r_exc != NULL:
                cpy.Py_DecRef(r_exc)
            if r_vtp != NULL:
                cpy.Py_DecRef(r_vtp)
            cpy.Py_DecRef(exc)
            cpy.Py_DecRef(value)
            if cause != NULL:
                cpy.Py_DecRef(cause)
            return 0
        exc_type = exc

    elif is_exc_instance(exc):
        value = exc

    else:
        cpy.Py_DecRef(exc)
        if cause != NULL:
            cpy.Py_DecRef(cause)
        cpy.PyErr_SetString(TYPE_ERROR_ADDR, cstr('exceptions must derive from BaseException'))
        return 0

    if cause != NULL:
        fixed_cause: ptr = NULL
        if is_exc_class(cause):
            fixed_cause = cpy.PyObject_CallNoArgs(cause)
            if unlikely(fixed_cause == NULL):
                cpy.Py_DecRef(cause)
                if exc_type != NULL:
                    cpy.Py_DecRef(exc_type)
                cpy.Py_DecRef(value)
                return 0
            if unlikely(not is_exc_instance(fixed_cause)):
                r_c: ptr = cpy.PyObject_Repr(cause)
                r_ctp: ptr = cpy.PyObject_Repr(PyObj(fixed_cause).ob_type) if r_c != NULL else NULL
                if r_c != NULL and r_ctp != NULL:
                    cparts: ptr = stack_alloc(32)
                    store_ptr(cparts, 0, ptr(ERR_RAISE_CALL_PRE_ADDR))
                    store_ptr(cparts, 8, r_c)
                    store_ptr(cparts, 16, ptr(ERR_RAISE_CALL_MID_ADDR))
                    store_ptr(cparts, 24, r_ctp)
                    cmsg: ptr = cpy.PyUnicode_JoinArray(ptr(EMPTY_STR_ADDR), cparts, 4)
                    if cmsg != NULL:
                        cpy.PyErr_SetObject(ptr(TYPE_ERROR_ADDR), cmsg)
                        cpy.Py_DecRef(cmsg)
                if r_c != NULL:
                    cpy.Py_DecRef(r_c)
                if r_ctp != NULL:
                    cpy.Py_DecRef(r_ctp)
                cpy.Py_DecRef(cause)
                cpy.Py_DecRef(fixed_cause)
                if exc_type != NULL:
                    cpy.Py_DecRef(exc_type)
                cpy.Py_DecRef(value)
                return 0
            cpy.Py_DecRef(cause)

        elif is_exc_instance(cause):
            fixed_cause = cause

        elif cause == NONE_ADDR:
            cpy.Py_DecRef(cause)
            fixed_cause = NULL

        else:
            cpy.Py_DecRef(cause)
            if exc_type != NULL:
                cpy.Py_DecRef(exc_type)
            cpy.Py_DecRef(value)
            cpy.PyErr_SetString(TYPE_ERROR_ADDR, cstr('exception causes must derive from BaseException'))
            return 0

        cpy.PyException_SetCause(value, fixed_cause)

    if exc_type != NULL:
        cpy.PyErr_SetObject(exc_type, value)
        cpy.Py_DecRef(exc_type)
    else:
        cpy.PyErr_SetObject(PyObj(value).ob_type, value)
    cpy.Py_DecRef(value)
    return 0


##
# Feedback profiling probes


# cpy: none (PAAL Tier-1 type/operand feedback probe wrapper)
@mir_fn
def ll_profile_seen(word: ptr, value: u64, a_type: i64) -> None:
    profile_seen_inline(word, value, a_type)


# cpy: Include/cpython/longintrepr.h:_PyLongValue, Modules/arraymodule.c:arrayobject
@mir_fn
def ll_profile_seen_operand(word: ptr, obj: ptr) -> None:
    cur: u64 = atomic_load_u64_relaxed(word)
    if cur == u64(1):
        return
    tp: u64 = u64(PyObj(obj).ob_type)
    if tp == u64(INT_TYPE_ADDR) and PyLong(obj).lv_tag >= u64(LONG_THREE_DIGIT_LIMIT):
        tp = u64(SEEN_BIG_INT)
    elif ARR_VALID == 1 and tp == u64(ARRAY_TYPE_ADDR):
        tc: i32 = i32(load_u8(load_ptr(obj, ARR_DESCR_OFF), ARR_DESCR_TC_OFF))
        if tc == CH_d:
            tp = u64(SEEN_ARRAY_DBL)
        elif tc == CH_f:
            tp = u64(SEEN_ARRAY_FLT)
        elif tc == CH_i:
            tp = u64(SEEN_ARRAY_INT_I)
        elif tc == CH_I:
            tp = u64(SEEN_ARRAY_INT_U32)
        elif tc == CH_q or (ARR_SIZEOF_C_LONG == 8 and tc == CH_l):
            tp = u64(SEEN_ARRAY_INT_Q)
        elif tc == CH_B:
            tp = u64(SEEN_ARRAY_INT_B)
        elif tc == CH_h:
            tp = u64(SEEN_ARRAY_INT_H)
        elif tc == CH_H:
            tp = u64(SEEN_ARRAY_INT_U16)
        elif tc == CH_l:
            tp = u64(SEEN_ARRAY_INT)
    elif tp == u64(TUPLE_TYPE_ADDR):
        if cur == u64(SEEN_IMPURE_TUPLE):
            return
        if stub_call(ll_is_pure_key_tuple, obj) == 0:
            tp = u64(SEEN_IMPURE_TUPLE)
    if cur == tp:
        return
    profile_seen_inline(word, tp, 1)


# cpy: none (PAAL Tier-1 6-way type feedback probe)
@mir_fn
def ll_profile_seen_six(words: ptr, value: u64) -> None:
    i: i64 = 0
    while i < 6:
        cur: u64 = atomic_load_u64_relaxed(words, i * 8)
        if cur == value:
            return

        if cur == u64(0):
            rt.rt_feedback_note_type(ptr(value))
            atomic_store_u64_relaxed(words, i * 8, value)
            return

        if cur == u64(1):
            return
        i += 1

    atomic_store_u64_relaxed(words, 40, u64(1))


# cpy: none (PAAL Tier-1 polymorphic callee feedback helper)
@mir_inline
def _profile_callee_poly_record(words: ptr, entry: u64, note: bool_) -> None:
    if atomic_load_u64_relaxed(words, 48) == u64(1):
        return

    if entry <= u64(1):
        atomic_store_u64_relaxed(words, 48, u64(1))
        return

    i: i64 = 0
    while i < 4:
        cur_p: u64 = atomic_load_u64_relaxed(words, 24 + i * 8)
        if cur_p == entry:
            return

        if cur_p == u64(0):
            if note:
                rt.rt_feedback_note_type(ptr(entry & ~u64(2)))
            atomic_store_u64_relaxed(words, 24 + i * 8, entry)
            return

        if cur_p == u64(1):
            return
        i += 1

    atomic_store_u64_relaxed(words, 48, u64(1))


# cpy: Include/cpython/funcobject.h:PyFunctionObject, Include/methodobject.h:PyCFunctionObject
# cpy: Include/cpython/classobject.h:PyMethodObject, Include/cpython/descrobject.h:PyWrapperDescrObject
@mir_inline
def _profile_callee_inline(words: ptr, callable_obj: ptr, caller_code: ptr) -> None:
    value: u64 = u64(0)
    func_val: u64 = u64(0)
    poly_entry: u64 = u64(1)
    a_type: i64 = 0
    tp: ptr = PyObj(callable_obj).ob_type
    if tp == FUNCTION_TYPE_ADDR:
        fn_code: ptr = PyFunction(callable_obj).func_code
        value = u64(fn_code)
        func_val = u64(callable_obj)
        is_local: i64 = 0
        if caller_code != NULL:
            consts: ptr = PyCode(caller_code).co_consts
            nc: i64 = PyTuple(consts).ob_size
            ci: i64 = 0
            while ci < nc:
                if PyTuple(consts).ob_item[ci] == fn_code:
                    is_local = 1
                    if atomic_load_u64_relaxed(words, 8) == u64(0):
                        atomic_store_u64_relaxed(words, 8, u64(1))
                    break

                ci += 1

        if is_local == 0:
            poly_entry = func_val

    elif tp == TYPE_TYPE_ADDR or (
            (PyType(tp).tp_flags & TPFLAGS_TYPE_SUBCLASS) != 0 and PyType(tp).tp_call == TYPE_TP_CALL_ADDR
    ):
        value = u64(callable_obj)
        a_type = 1

    elif tp == CFUNCTION_TYPE_ADDR:
        value = u64(load_ptr(callable_obj, CFUNCTION_ML_OFF)) | u64(4)

    elif tp == METHOD_TYPE_ADDR and PyObj(load_ptr(callable_obj, METHOD_FUNC_OFF)).ob_type == FUNCTION_TYPE_ADDR:
        fn_o: ptr = load_ptr(callable_obj, METHOD_FUNC_OFF)
        value = u64(PyFunction(fn_o).func_code) | u64(2)
        func_val = u64(fn_o)
        poly_entry = func_val | u64(2)

    else:
        value = u64(tp) | u64(6)
        a_type = 1
        if tp == WRAPPER_DESCR_TYPE_ADDR and load_ptr(callable_obj, WRAPPER_DESCR_OWNER_OFF) == BASEOBJECT_TYPE_ADDR:
            func_val = u64(callable_obj)

    cur: u64 = atomic_load_u64_relaxed(words, 0)
    if cur == value:
        if func_val != u64(0):
            cur_fn: u64 = atomic_load_u64_relaxed(words, 8)
            if cur_fn != func_val and cur_fn != u64(1):
                profile_seen_inline(words + 8, func_val, 0 if tp == WRAPPER_DESCR_TYPE_ADDR else 1)

        return

    if cur == u64(1):
        _profile_callee_poly_record(words, poly_entry, True)
        return

    if cur != u64(0):
        prev_fn: u64 = atomic_load_u64_relaxed(words, 8)
        prev_kind: u64 = cur & u64(6)
        if prev_fn > u64(1) and (prev_kind == u64(0) or prev_kind == u64(2)):
            # `prev_fn` was already passed to `rt_feedback_note_type` when stored in `words[8]` and may since have
            # been freed; never dereference or re-register it here.
            _profile_callee_poly_record(words, prev_fn | prev_kind, False)
        else:
            atomic_store_u64_relaxed(words, 48, u64(1))

        profile_seen_inline(words, value, a_type)
        _profile_callee_poly_record(words, poly_entry, True)
        return

    profile_seen_inline(words, value, a_type)
    if func_val != u64(0):
        cur_fn2: u64 = atomic_load_u64_relaxed(words, 8)
        if cur_fn2 != func_val and cur_fn2 != u64(1):
            profile_seen_inline(words + 8, func_val, 0 if tp == WRAPPER_DESCR_TYPE_ADDR else 1)


# cpy: none (PAAL Tier-1 callee feedback probe wrapper)
@mir_fn
def ll_profile_callee(words: ptr, callable_obj: ptr) -> None:
    _profile_callee_inline(words, callable_obj, NULL)


# cpy: none (PAAL Tier-1 callee feedback probe wrapper)
@mir_fn
def ll_profile_callee_ex(words: ptr, callable_obj: ptr, caller_code: ptr) -> None:
    _profile_callee_inline(words, callable_obj, caller_code)


# cpy: Include/object.h:PyObject
@mir_fn
def ll_profile_callee_arg0(words: ptr, callable_obj: ptr, arg0: ptr, caller_code: ptr) -> None:
    _profile_callee_inline(words, callable_obj, caller_code)
    cur0: u64 = atomic_load_u64_relaxed(words, 16)
    if cur0 == u64(1):
        return
    tp0: u64 = u64(PyObj(arg0).ob_type)
    if tp0 == u64(TUPLE_TYPE_ADDR):
        if cur0 == u64(SEEN_IMPURE_TUPLE):
            return
        if stub_call(ll_is_pure_key_tuple, arg0) == 0:
            tp0 = u64(SEEN_IMPURE_TUPLE)
    if cur0 != tp0:
        profile_seen_inline(words + 16, tp0, 1)


# cpy: Include/cpython/object.h:PyTypeObject, Include/object.h:Py_TPFLAGS_TYPE_SUBCLASS
@mir_fn
def ll_profile_owner(words: ptr, owner: ptr) -> None:
    tp: ptr = PyObj(owner).ob_type
    seen: u64 = (
        (u64(owner) | u64(2))
        if (PyType(tp).tp_flags & TPFLAGS_TYPE_SUBCLASS) != 0
        else u64(tp)
    )
    i: i64 = 0
    while i < 6:
        cur: u64 = atomic_load_u64_relaxed(words, i * 8)
        if cur == seen:
            return

        if cur == u64(0):
            rt.rt_feedback_note_type(ptr(seen))
            atomic_store_u64_relaxed(words, i * 8, seen)
            return

        if cur == u64(1):
            return
        i += 1

    atomic_store_u64_relaxed(words, 40, u64(1))


# cpy: none (PAAL Tier-1 branch truthiness feedback probe)
@mir_fn
def ll_profile_branch(words: ptr, val: ptr) -> None:
    if val == NONE_ADDR:
        atomic_store_u64_relaxed(words, 0, atomic_load_u64_relaxed(words, 0) + u64(1))

    elif val == FALSE_ADDR:
        atomic_store_u64_relaxed(words, 8, atomic_load_u64_relaxed(words, 8) + u64(1))

    elif val == TRUE_ADDR:
        atomic_store_u64_relaxed(words, 16, atomic_load_u64_relaxed(words, 16) + u64(1))

    else:
        atomic_store_u64_relaxed(words, 24, atomic_load_u64_relaxed(words, 24) + u64(1))


##
# Direct vectorcall, isinstance site caches & record constructors


# cpy: Objects/dictobject.c:dictkeys_get_index
@mir_inline
def _rt_dictkeys_get_index(keys: ptr, i: u64) -> i64:
    log2size: u8 = PyDictKeys(keys).dk_log2_size
    base: ptr = keys + DICTKEYS_INDICES_OFF
    if log2size < 8:
        return i64(atomic_load_i8_relaxed(base, i64(i)))
    if log2size < 16:
        return i64(atomic_load_i16_relaxed(base, i64(i) * 2))
    if log2size < 32:
        return i64(atomic_load_i32_relaxed(base, i64(i) * 4))
    return atomic_load_i64_relaxed(base, i64(i) * 8)


# cpy: Include/internal/pycore_dict.h:_DK_ENTRIES
@mir_inline
def _rt_dictkeys_entries(keys: ptr) -> ptr:
    return (keys + DICTKEYS_INDICES_OFF) + i64(u64(1) << u64(PyDictKeys(keys).dk_log2_index_bytes))


# cpy: Objects/funcobject.c:_PyFunction_Vectorcall
@mir_inline
def _is_plain_function(func: ptr) -> bool_:
    vc: ptr = PyFunction(func).vectorcall
    return vc in (DEFAULT_FUNC_VC_ADDR, RT_FUNC_VC_ADDR)


# cpy: Python/instrumentation.c:update_instrumentation_data, Python/bytecodes.c:_MAYBE_INSTRUMENT
@mir_fn
def ll_code_local_monitors_active(tstate: ptr, code: ptr) -> i32:
    # Lock-free fast path: when `code->_co_instrumentation_version` matches this thread's live `eval_breaker`
    # instrumentation version (and is non-zero), CPython's `force_instrument_lock_held` already release-published
    # `_co_monitoring` for this version and no concurrent thread can enter `update_instrumentation_data` until a
    # stop-the-world version advance.
    civ: u64 = atomic_load_u64_acquire(code + CODE_INSTRUMENTATION_VERSION_OFF)
    if likely(civ != u64(0)):
        tv: u64 = atomic_load_u64_relaxed(tstate, TSTATE_EVAL_BREAKER_OFF) & u64(EVAL_VERSION_MASK)
        if likely(civ == tv):
            mon_fast: ptr = atomic_load_ptr_acquire(code + CODE_MONITORING_OFF)
            if mon_fast == NULL:
                return 0
            tools_fast: ptr = mon_fast + MONITORING_LOCAL_TOOLS_OFF
            return 1 if (load_u64(tools_fast, 0) | load_u64(tools_fast, 8)) != u64(0) else 0

    # Cold transition fallback: non-blocking acquire on `code->ob_mutex` synchronizes with CPython's
    # `LOCK_CODE(code)` in `update_instrumentation_data` without detaching or risking STW GC / critical-section
    # nesting; on contention, conservatively report active (1) so callers fall back to the runtime/interpreter path.
    if unlikely(not mutex_trylock(code)):
        return 1
    mon: ptr = atomic_load_ptr_acquire(code + CODE_MONITORING_OFF)
    active: i32 = 0
    if mon != NULL:
        tools: ptr = mon + MONITORING_LOCAL_TOOLS_OFF
        if (load_u64(tools, 0) | load_u64(tools, 8)) != u64(0):
            active = 1
    mutex_unlock(code)
    return active


# cpy: Include/internal/pycore_instruments.h:_PyCoMonitoringData
# cpy: Include/internal/pycore_interp_structs.h:PyInterpreterState
@mir_inline
def _code_monitored(tstate: ptr, code: ptr) -> bool_:
    interp: ptr = PyThreadState(tstate).interp
    g0: u64 = load_u64(interp, INTERP_MONITORS_OFF) & ~atomic_load_u64_relaxed(OWN_MONITORS_ADDR)
    g1: u64 = load_u64(interp, INTERP_MONITORS_OFF + 8)
    if unlikely((g0 | g1) != u64(0)):
        return True
    mon: ptr = atomic_load_ptr_acquire(code + CODE_MONITORING_OFF)
    if unlikely(mon != NULL):
        civ: u64 = atomic_load_u64_acquire(code + CODE_INSTRUMENTATION_VERSION_OFF)
        tv: u64 = atomic_load_u64_relaxed(tstate, TSTATE_EVAL_BREAKER_OFF) & u64(EVAL_VERSION_MASK)
        if likely(civ != u64(0) and civ == tv):
            tools: ptr = mon + MONITORING_LOCAL_TOOLS_OFF
            if unlikely((load_u64(tools, 0) | load_u64(tools, 8)) != u64(0)):
                return True
        elif stub_call(ll_code_local_monitors_active, tstate, code) != 0:
            return True

    return False


# cpy: Python/bytecodes.c:_CALL_NON_PY_GENERAL, Python/ceval.c:_PyObjectArray_FromStackRefArray
# cpy: Objects/call.c:_Py_CheckFunctionResult
@mir_fn
def ll_call_vectorcall(tstate: ptr, caller: ptr, window: ptr, oparg: i32, vc: ptr) -> ptr:
    callable_obj: ptr = sr_as_obj_borrow(load_sr(window, 0))
    n: i64 = i64(oparg)
    temp: ptr = stack_alloc(88)
    args_o: ptr = NULL
    if n <= 10:
        args_o = temp + 8
        j: i64 = 0
        while j < n:
            store_ptr(args_o, j * 8, sr_as_obj_borrow(load_sr(window, (2 + j) * 8)))
            j += 1
    else:
        args_o = cpy.PyObjectArray_FromStackRefArray(window + 16, n, temp)

    res: ptr = NULL
    if args_o != NULL:
        res = call_ptr(
            vc,
            ptr,
            (ptr, callable_obj),
            (ptr, args_o),
            (u64, u64(n) | u64(PY_VECTORCALL_ARGUMENTS_OFFSET)),
            (ptr, NULL),
        )
        res = cpy.Py_CheckFunctionResult(tstate, callable_obj, res, NULL)
        if unlikely(n > 10):
            cpy.PyObjectArray_Free(args_o - 8, temp)

    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    i: i64 = n + 1
    while i >= 0:
        tmp: sr = load_sr(window, i * 8)
        store_sr(window, i * 8, STACKREF_NULL)
        sr_xclose(tmp, tid)
        i -= 1

    PyFrame(caller).stackpointer = window
    return res


# cpy: Objects/tupleobject.c:tuple_subtype_new, Objects/dictobject.c:_PyDict_GetItemRef_KnownHash_LockHeld
@mir_fn
def ll_new_tuple_record(
        tstate: ptr,
        tp: ptr,
        args: ptr,
        n: i64,
        new_fn: ptr,
        new_code: ptr,
        cell: ptr,
) -> ptr:
    fn = PyFunction(new_fn)
    ns: ptr = fn.func_globals
    if unlikely(
            fn.func_code != new_code or
            PyObj(ns).ob_type != DICT_TYPE_ADDR or
            not _is_plain_function(new_fn) or
            _code_monitored(tstate, new_code),
    ):
        return ptr(1)

    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    d = PyDict(ns)
    ok_ns: bool_ = False
    fast_hit: bool_ = False
    can_qsbr: bool_ = d.ob_tid == tid or (d.ob_gc_bits & u8(GC_BITS_SHARED)) != u8(0)
    if can_qsbr and atomic_load_ptr_relaxed(ns, DICT_VALUES_OFF) == NULL:
        keys_s: ptr = atomic_load_ptr_acquire(ns + DICT_KEYS_OFF)
        ver: u64 = u64(PyDictKeys(keys_s).dk_version)
        guard: u64 = atomic_load_u64_acquire(cell)
        entry: u64 = atomic_load_u64_relaxed(cell, 8)
        if (
                guard != u64(0) and
                (guard >> u64(32)) == ver and
                (entry >> u64(32)) == ver and
                (guard & u64(0xFFFFFFFF)) == u64(0)
        ):
            ok_ns = atomic_load_ptr_acquire(keys_s + i64(entry & u64(0xFFFFFFFF))) == TUPLE_NEW_ADDR
            fast_hit = True
    if not fast_hit:
        cs: ptr = stack_alloc(CS_SIZE)
        vbuf: ptr = stack_alloc(8)
        store_ptr(vbuf, NULL)
        cpy.PyCriticalSection_Begin(cs, ns)
        rc: i32 = 0
        keys_l: ptr = d.ma_keys
        if PyDictKeys(keys_l).dk_kind == u8(DICT_KEYS_UNICODE):
            rc = cpy.PyDict_GetItemRef_KnownHash_LockHeld(ns, STR_TUPLE_NEW_ADDR, STR_TUPLE_NEW_HASH, vbuf)
            ver_l: u64 = u64(PyDictKeys(keys_l).dk_version)
            if (
                    rc == 1 and
                    ver_l != u64(0) and
                    (d.ob_tid == tid or (d.ob_gc_bits & u8(GC_BITS_SHARED)) != u8(0))
            ):
                nents: i64 = PyDictKeys(keys_l).dk_nentries
                ents_l: ptr = _rt_dictkeys_entries(keys_l)
                k: i64 = 0
                while k < nents:
                    ep_l: ptr = ents_l + k * DICT_UNICODE_ENTRY_SIZE
                    ek_l: ptr = load_ptr(ep_l, DICT_UNICODE_ENTRY_KEY_OFF)
                    if ek_l == STR_TUPLE_NEW_ADDR or (
                            ek_l != NULL and cpy.PyUnicode_Equal(ek_l, STR_TUPLE_NEW_ADDR) != 0
                    ):
                        voff: u64 = u64((ep_l + DICT_UNICODE_ENTRY_VAL_OFF) - keys_l)
                        atomic_store_u64_relaxed(cell, 8, (ver_l << u64(32)) | voff)
                        atomic_store_u64_release(cell, ver_l << u64(32))
                        break

                    k += 1

        cpy.PyCriticalSection_End(cs)
        if rc < 0:
            cpy.PyErr_Clear()

        elif rc == 1:
            got_v: ptr = load_ptr(vbuf)
            ok_ns = got_v == TUPLE_NEW_ADDR
            decref(got_v, tid)

    if unlikely(not ok_ns):
        return ptr(1)
    obj: ptr = call_ptr(PyType(tp).tp_alloc, ptr, (ptr, tp), (i64, n))
    if unlikely(obj == NULL):
        return NULL
    tup = PyTuple(obj)
    i: i64 = 0
    while i < n:
        item: ptr = sr_as_obj_borrow(load_sr(args, i * 8))
        incref(item, tid)
        tup.ob_item[i] = item
        i += 1

    tup.ob_hash = -1
    if cpy.PyObject_GC_IsTracked(obj) == 0:
        cpy.PyObject_GC_Track(obj)
    return obj


# cpy: Objects/dictobject.c:_PyObject_InitInlineValues
# cpy: Include/internal/pycore_dict.h:_PyDictValues_AddToInsertionOrder
@mir_fn
def ll_new_dataclass(
        tstate: ptr,
        tp: ptr,
        args: ptr,
        n: i64,
        stores: ptr,
        init_fn: ptr,
        init_code: ptr,
        cell: ptr,
) -> ptr:
    cell_bits: u64 = u64(cell)
    cell_obj: ptr = ptr(cell_bits & ~u64(1))
    want_cell: ptr = ptr(OBJECT_SETATTR_ADDR) if (cell_bits & u64(1)) != u64(0) else ptr(BASEOBJECT_TYPE_ADDR)
    if unlikely(
            PyFunction(init_fn).func_code != init_code or
            not _is_plain_function(init_fn) or
            _code_monitored(tstate, init_code) or
            (cell_obj != NULL and atomic_load_ptr_acquire(cell_obj + CELL_REF_OFF) != want_cell),
    ):
        return ptr(1)

    t = PyType(tp)
    obj: ptr = call_ptr(t.tp_alloc, ptr, (ptr, tp), (i64, 0))
    if unlikely(obj == NULL):
        return NULL
    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    values: ptr = (obj + t.tp_basicsize) if (t.tp_flags & u64(TPFLAGS_INLINE_VALUES)) != u64(0) else NULL
    i: i64 = 0
    while i < n:
        e: i64 = load_i64(stores, i * 16)
        source: i64 = load_i64(stores, i * 16 + 8)
        slot: ptr = obj + (e >> 2)
        val: ptr = ptr(source) if (e & 2) != 0 else sr_as_obj_borrow(load_sr(args, source * 8))
        incref(val, tid)
        atomic_store_ptr_release(slot, val)
        if (e & 1) == 0:
            dv = PyDictValues(values)
            cap: i64 = i64(dv.capacity)
            sz: i64 = i64(dv.size)
            ix: i64 = (slot - (values + DICTVALUES_VALUES_OFF)) >> 3
            store_u8(values + DICTVALUES_VALUES_OFF + cap * 8 + sz, u8(ix))
            dv.size = u8(sz + 1)

        i += 1

    return obj


# cpy: Objects/dictobject.c:_PyObject_InitInlineValues
# cpy: Include/internal/pycore_dict.h:_PyDictValues_AddToInsertionOrder
@mir_fn
def ll_alloc_dataclass_unchecked(
        tstate: ptr,
        tp: ptr,
        args: ptr,
        n: i64,
        stores: ptr,
) -> ptr:
    t = PyType(tp)
    obj: ptr = call_ptr(t.tp_alloc, ptr, (ptr, tp), (i64, 0))
    if unlikely(obj == NULL):
        return NULL
    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    values: ptr = (obj + t.tp_basicsize) if (t.tp_flags & u64(TPFLAGS_INLINE_VALUES)) != u64(0) else NULL
    i: i64 = 0
    while i < n:
        e: i64 = load_i64(stores, i * 16)
        source: i64 = load_i64(stores, i * 16 + 8)
        slot: ptr = obj + (e >> 2)
        val: ptr = ptr(source) if (e & 2) != 0 else sr_as_obj_borrow(load_sr(args, source * 8))
        incref(val, tid)
        atomic_store_ptr_release(slot, val)
        if (e & 1) == 0:
            dv = PyDictValues(values)
            cap: i64 = i64(dv.capacity)
            sz: i64 = i64(dv.size)
            ix: i64 = (slot - (values + DICTVALUES_VALUES_OFF)) >> 3
            store_u8(values + DICTVALUES_VALUES_OFF + cap * 8 + sz, u8(ix))
            dv.size = u8(sz + 1)

        i += 1

    return obj


# cpy: Include/internal/pycore_object.h:_Py_TryIncrefCompare, Include/internal/pycore_gc.h:_PyGC_BITS_DEFERRED
@mir_fn
def ll_read_global_cell(word_addr: ptr, word: u64, tid: u64) -> ptr:
    """Cold non-immortal watched-global read (deferred incref or counted try-incref-compare)."""

    if unlikely(word == u64(0)):
        return NULL
    kind: u64 = word & u64(3)
    if kind == u64(3):
        obj: ptr = ptr(word - u64(3))
        if (PyObj(obj).ob_gc_bits & u8(GC_BITS_DEFERRED)) == u8(0):
            return NULL
        incref(obj, tid)
        return obj
    if kind == u64(1):
        return ptr(word - u64(1))
    return sr_try_new_compare_strong(word_addr, ptr(word), tid)


##
# Registration


def register(reg: StubRegistry) -> None:
    for fn in (
            ll_is_pure_key_tuple_d2,
            ll_is_pure_key_tuple_d1,
            ll_is_pure_key_tuple,
            ll_sr_dup,
            ll_sr_new,
            ll_sr_new_nullable,
            ll_sr_close,
            ll_sr_as_object_steal,
            ll_frame_const,
            ll_frame_name,
            ll_common_constant,
            ll_make_cell,
            ll_copy_free_vars,
            ll_load_deref,
            ll_store_deref,
            ll_store_global,
            ll_load_global,
            ll_get_iter,
            ll_list_extend,
            ll_err_occurred,
            ll_profile_seen,
            ll_profile_seen_operand,
            ll_profile_seen_six,
            ll_profile_callee,
            ll_profile_callee_ex,
            ll_profile_callee_arg0,
            ll_profile_owner,
            ll_profile_branch,
            ll_call_vectorcall,
            ll_new_tuple_record,
            ll_new_dataclass,
            ll_alloc_dataclass_unchecked,
            ll_code_local_monitors_active,
            ll_read_global_cell,
    ):
        reg.register(fn.__name__, fn)

    for cold_fn in (
            ll_unbound_local,
            ll_unpack_sequence,
            ll_convert_value,
            ll_call_intrinsic_1,
            ll_make_function,
            ll_set_function_attribute,
            ll_load_name,
            ll_store_name,
            ll_delete_name,
            ll_load_locals,
            ll_load_from_dict_or_globals,
            ll_load_from_dict_or_deref,
            ll_load_super_attr,
            ll_import_name,
            ll_import_from,
            ll_dict_update,
            ll_dict_merge,
            ll_get_awaitable,
            ll_get_anext,
            ll_get_aiter,
            ll_end_async_for,
            ll_push_exc_info,
            ll_exc_info_value,
            ll_check_exc_match,
            ll_pop_except,
            ll_with_except_start,
            ll_traceback_here,
            ll_enter_exception_handler,
            ll_raise,
    ):
        reg.register(cold_fn.__name__, cold_fn, fast=True)
