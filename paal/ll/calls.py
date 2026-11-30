"""
Pure-Python MIR intrinsics for direct/known Python calls, frame pushing, attribute site caching, special-method
lookup, generator/coroutine stepping (`FOR_ITER` / `SEND`), and periodic eval-breaker + QSBR checks:
`paal_call`, `paal_call_known`, `paal_call_known_defaults`, `paal_call_bound`, `paal_call_getter`, `paal_make_gen1`,
`paal_for_iter`, `paal_send`, `paal_check_periodic`, `paal_check_pending`, `paal_getattr`, `paal_getattr_site`,
`paal_load_special`.
"""
import sys

from .builtins import paal_for_iter_map_filter
from .compiler import StubRegistry
from .layouts import ENTRY
from .layouts import LL
from .layouts import OBJ
from .layouts import ROTE
from .layouts import PaalCodeState
from .layouts import PyAsyncMethods
from .layouts import PyCode
from .layouts import PyFrame
from .layouts import PyFunction
from .layouts import PyObj
from .layouts import PyTuple
from .layouts import PyType
from .typechecks import STR_CLASS_ADDR
from .typechecks import paal_load_class
from .types import NULL
from .types import atomic_load_ptr_acquire
from .types import atomic_load_u64_acquire
from .types import atomic_store_u64_release
from .types import bool_
from .types import call_ptr
from .types import cpy
from .types import decref
from .types import i32
from .types import i64
from .types import incref
from .types import likely
from .types import load_i32
from .types import load_i64
from .types import load_ptr
from .types import load_sr
from .types import load_u8
from .types import load_u64
from .types import mir_fn
from .types import mir_inline
from .types import ptr
from .types import rt
from .types import sr
from .types import sr_as_obj_borrow
from .types import sr_close
from .types import sr_new
from .types import sr_try_new_compare_strong
from .types import stack_alloc
from .types import store_ptr
from .types import store_sr
from .types import store_u8
from .types import store_u16
from .types import store_u64
from .types import stub_call
from .types import u8
from .types import u16
from .types import u32
from .types import u64
from .types import unlikely


##
# Layout, type, string & runtime callback constants


NONE_ADDR: int = LL['none_addr']
EMPTY_STR_ADDR: int = id('')
TYPE_ERROR_ADDR: int = id(TypeError)
STOP_ITER_ADDR: int = id(StopIteration)

_STR_SEND = sys.intern('send')
_ERR_QUOTE = "'"
_ERR_NOT_ITER = "' object is not an iterator"

STR_SEND_ADDR: int = id(_STR_SEND)
ERR_QUOTE_ADDR: int = id(_ERR_QUOTE)
ERR_NOT_ITER_ADDR: int = id(_ERR_NOT_ITER)

TUPLE_TYPE_ADDR: int = OBJ.tuple_type_addr
GEN_TYPE_ADDR: int = LL['gen_type_addr']
CORO_TYPE_ADDR: int = LL['coro_type_addr']
MAP_TYPE_ADDR: int = id(map)
FILTER_TYPE_ADDR: int = id(filter)

STACKREF_NULL: int = OBJ.stackref_null
STACKREF_OBJ_MASK: int = OBJ.stackref_obj_mask
FRAME_LOCALSPLUS_OFF: int = OBJ.frame_localsplus_offset
TYPE_ITERNEXT_OFF: int = ROTE['type_iternext_offset']

DEFAULT_FUNC_VC_ADDR: int = ENTRY['function_default_vectorcall_addr']
PAAL_FUNC_VC_ADDR: int = ENTRY['function_paal_vectorcall_addr']
TSTATE_TID_OFF: int = ENTRY['tstate_tid_offset']

TSTATE_CURRENT_FRAME_OFF: int = LL['tstate_current_frame_offset']
TSTATE_DATASTACK_TOP_OFF: int = LL['tstate_datastack_top_offset']
TSTATE_DATASTACK_LIMIT_OFF: int = LL['tstate_datastack_limit_offset']
TSTATE_EVAL_BREAKER_OFF: int = LL['tstate_eval_breaker_offset']
TSTATE_QSBR_OFF: int = LL['tstate_qsbr_offset']
TSTATE_TLBC_INDEX_OFF: int = LL['tstate_tlbc_index_offset']
QSBR_SEQ_OFF: int = LL['qsbr_seq_offset']
QSBR_SHARED_OFF: int = LL['qsbr_shared_offset']
QSBR_SHARED_WR_SEQ_OFF: int = LL['qsbr_shared_wr_seq_offset']
EVAL_EVENTS_MASK: int = LL['eval_events_mask']

FRAME_RETURN_OFF: int = LL['frame_return_offset_offset']
FRAME_OWNER_OFF: int = LL['frame_owner_offset']
FRAME_VISITED_OFF: int = LL['frame_visited_offset']
FRAME_OWNED_BY_THREAD: int = LL['frame_owned_by_thread']

CODE_CODE_ADAPTIVE_OFF: int = LL['code_code_adaptive_offset']
CODE_TLBC_OFF: int = LL['code_tlbc_offset']
CODEARRAY_SIZE_OFF: int = LL['codearray_size_offset']
CODEARRAY_ENTRIES_OFF: int = LL['codearray_entries_offset']
CO_GEN_CORO_MASK: int = LL['co_gen_coro_mask']

PYGEN_NEXT: int = LL['pygen_next']
PYGEN_RETURN: int = LL['pygen_return']
PAAL_GEN_NOT_TAKEN: int = LL['paal_gen_not_taken']

SPECIAL_METHODS_ADDR: int = LL['special_methods_addr']
SPECIAL_METHOD_SIZE: int = LL['special_method_size']
SPECIAL_METHOD_NAME_OFF: int = LL['special_method_name_offset']
SPECIAL_METHOD_ERR_OFF: int = LL['special_method_error_offset']
SPECIAL_METHOD_SUG_OFF: int = LL['special_method_suggestion_offset']

PAAL_ATTR_INLINE: int = LL['paal_attr_inline']
PAAL_ATTR_SLOT: int = LL['paal_attr_slot']
PAAL_MAX_BOUND_BYTES: int = LL['paal_max_bound'] * 8
PAAL_MAX_BOUND_P1_BYTES: int = (LL['paal_max_bound'] + 1) * 8

RT_EVAL_PUSHED_FRAME_KNOWN_ADDR: int = LL['rt_eval_pushed_frame_known_addr']
RT_MAKE_GEN_DIRECT_WINDOW_ADDR: int = LL['rt_make_gen_direct_window_addr']
RT_MAKE_GEN_DIRECT_BORROWED_ADDR: int = LL['rt_make_gen_direct_borrowed_addr']
RT_GEN_RESUME_ADDR: int = LL['rt_gen_resume_addr']
RT_FRAME_WANTS_INTERP_ADDR: int = LL['rt_frame_wants_interpreter_addr']
RT_DIAG_ATTR_MISSES_ADDR: int = LL['rt_diag_attr_misses_addr']
RT_COUNT_ATTR_MISS_ADDR: int = LL['rt_count_attr_miss_addr']
RT_PLAN_ATTR_SITE_ADDR: int = LL['rt_plan_attr_site_addr']

PY_VECTORCALL_ARGUMENTS_OFFSET: int = 1 << 63


##
# Inline helpers (frame push, stack space, bytecode lookup, zero-variadic TypeError)


@mir_inline
def _frame_code(frame: ptr) -> ptr:
    return ptr(PyFrame(frame).f_executable & u64(STACKREF_OBJ_MASK))


@mir_inline
def _frame_bytecode(frame: ptr, code: ptr) -> ptr:
    tidx: i32 = PyFrame(frame).tlbc_index
    if likely(tidx == 0):
        return code + CODE_CODE_ADAPTIVE_OFF
    arr: ptr = atomic_load_ptr_acquire(code + CODE_TLBC_OFF)
    return load_ptr(arr + CODEARRAY_ENTRIES_OFF, i64(tidx) * 8)


@mir_inline
def _func_is_plain(func: ptr) -> bool_:
    vc: ptr = PyFunction(func).vectorcall
    return vc == ptr(DEFAULT_FUNC_VC_ADDR) or vc == ptr(PAAL_FUNC_VC_ADDR)


@mir_inline
def _has_stack_space(tstate: ptr, size: i32) -> bool_:
    top: ptr = load_ptr(tstate, TSTATE_DATASTACK_TOP_OFF)
    if unlikely(top == NULL):
        return False
    lim: ptr = load_ptr(tstate, TSTATE_DATASTACK_LIMIT_OFF)
    return (i64(size) * 8) < i64(lim - top)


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
    if likely(ts_tlbc == 0):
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


@mir_fn
def paal_call(tstate: ptr, slots: ptr, oparg: i32) -> ptr:
    callable_obj: ptr = sr_as_obj_borrow(load_sr(slots, 0))
    arguments: ptr = slots + 16
    total_args: i64 = i64(oparg)
    if load_sr(slots, 8) != u64(STACKREF_NULL):
        arguments = slots + 8
        total_args += 1
    scratch: ptr = stack_alloc(88)  # (PAAL_MAX_STACKREF_SCRATCH + 1) * sizeof(PyObject *)
    args_o: ptr = cpy.PyObjectArray_FromStackRefArray(arguments, total_args, scratch + 8)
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


@mir_fn
def paal_make_gen1(tstate: ptr, func: ptr, self_obj: ptr, code_state: ptr) -> ptr:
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


@mir_fn
def paal_call_known(tstate: ptr, caller: ptr, window: ptr, oparg: i32, code_state: ptr) -> ptr:
    func_sr: sr = load_sr(window, 0)
    func_obj: ptr = sr_as_obj_borrow(func_sr)
    if unlikely(not _func_is_plain(func_obj)):
        return rt.paal_call_py(tstate, caller, window, oparg)
    has_self: i32 = 1 if load_sr(window, 8) != u64(STACKREF_NULL) else 0
    total_args: i32 = oparg + has_self
    args: ptr = window + i64(2 - has_self) * 8
    cs = PaalCodeState(code_state)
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
        return rt.paal_call_py(tstate, caller, window, oparg)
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


@mir_fn
def paal_call_known_defaults(tstate: ptr, caller: ptr, window: ptr, oparg: i32, code_state: ptr) -> ptr:
    cs = PaalCodeState(code_state)
    code: ptr = cs.code
    func_sr: sr = load_sr(window, 0)
    func_obj: ptr = sr_as_obj_borrow(func_sr)
    has_self: i32 = 1 if load_sr(window, 8) != u64(STACKREF_NULL) else 0
    total_args: i32 = oparg + has_self
    co = PyCode(code)
    argcount: i32 = co.co_argcount
    missing: i32 = argcount - total_args
    defaults: ptr = PyFunction(func_obj).func_defaults
    ndefaults: i64 = (
        PyTuple(defaults).ob_size
        if (defaults != NULL and PyObj(defaults).ob_type == ptr(TUPLE_TYPE_ADDR))
        else 0
    )
    if unlikely(
            missing < 0
            or i64(missing) > ndefaults
            or co.co_kwonlyargcount != 0
            or not _func_is_plain(func_obj),
    ):
        return rt.paal_call_py(tstate, caller, window, oparg)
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
            return gen
    if unlikely(not _has_stack_space(tstate, co.co_framesize)):
        return rt.paal_call_py(tstate, caller, window, oparg)
    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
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
    PyFrame(caller).stackpointer = window
    return call_ptr(ptr(RT_EVAL_PUSHED_FRAME_KNOWN_ADDR), ptr, (ptr, tstate), (ptr, callee), (ptr, code_state))


@mir_fn
def paal_call_bound(tstate: ptr, caller: ptr, bound_buf: ptr, nparams: i32, code_state: ptr) -> ptr:
    cs = PaalCodeState(code_state)
    code: ptr = cs.code
    func_obj: ptr = sr_as_obj_borrow(load_sr(bound_buf, 0))
    n: i64 = i64(nparams)
    if unlikely((PyCode(code).co_flags & CO_GEN_CORO_MASK) != 0 and _func_is_plain(func_obj)):
        items: ptr = stack_alloc(PAAL_MAX_BOUND_BYTES)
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
    if likely(_has_stack_space(tstate, framesize)):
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
    args_o_buf: ptr = stack_alloc(PAAL_MAX_BOUND_P1_BYTES)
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


@mir_fn
def paal_call_getter(tstate: ptr, caller: ptr, slot: ptr, fget: ptr, code_state: ptr) -> ptr:
    cs = PaalCodeState(code_state)
    code: ptr = cs.code
    tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
    if unlikely(
            PyFunction(fget).func_code != code
            or not _func_is_plain(fget)
            or not _has_stack_space(tstate, PyCode(code).co_framesize),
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


##
# Attribute lookup & special-method lookup stubs


@mir_fn
def paal_getattr(tstate: ptr, frame: ptr, owner: ptr, oparg: u32) -> ptr:
    code: ptr = _frame_code(frame)
    name: ptr = PyTuple(PyCode(code).co_names).ob_item[i64(oparg >> u32(1))]
    res: ptr = cpy.PyObject_GetAttr(owner, name)
    if unlikely(load_i32(ptr(RT_DIAG_ATTR_MISSES_ADDR), 0) != 0):
        bc: ptr = _frame_bytecode(frame, code)
        off_bytes: i64 = i64(PyFrame(frame).instr_ptr - bc)
        call_ptr(ptr(RT_COUNT_ATTR_MISS_ADDR), None, (ptr, code), (i64, off_bytes))
    return res


@mir_fn
def paal_getattr_site(tstate: ptr, frame: ptr, owner: ptr, oparg: u32, words: ptr) -> ptr:
    code: ptr = _frame_code(frame)
    if unlikely(load_i32(ptr(RT_DIAG_ATTR_MISSES_ADDR), 0) != 0):
        bc: ptr = _frame_bytecode(frame, code)
        off_bytes: i64 = i64(PyFrame(frame).instr_ptr - bc)
        call_ptr(ptr(RT_COUNT_ATTR_MISS_ADDR), None, (ptr, code), (i64, off_bytes))
    name: ptr = PyTuple(PyCode(code).co_names).ob_item[i64(oparg >> u32(1))]
    if name == ptr(STR_CLASS_ADDR):
        cls: ptr = stub_call(paal_load_class, owner)
        if cls != NULL:
            return cls
    tp: ptr = PyObj(owner).ob_type
    ver: u32 = PyType(tp).tp_version_tag
    same_ver: bool_ = False
    if ver != u32(0):
        idx: i64 = i64((ver ^ (ver >> u32(5))) & u32(7))
        w0: u64 = load_u64(words, idx * 8)
        if u32(w0 >> u64(32)) == ver:
            same_ver = True
            kind: u32 = u32(w0 & u64(0xf))
            val_off: i64 = i64((w0 >> u64(16)) & u64(0xffff))
            tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
            if kind == u32(PAAL_ATTR_INLINE):
                valid_off: i64 = i64((w0 >> u64(4)) & u64(0xfff))
                if load_u8(owner, valid_off) != u8(0):
                    slot_in: ptr = owner + val_off
                    v_in: ptr = atomic_load_ptr_acquire(slot_in)
                    if v_in != NULL:
                        got_in: ptr = sr_try_new_compare_strong(slot_in, v_in, tid)
                        if got_in != NULL:
                            return got_in
            elif kind == u32(PAAL_ATTR_SLOT):
                slot_sl: ptr = owner + val_off
                v_sl: ptr = atomic_load_ptr_acquire(slot_sl)
                if v_sl != NULL:
                    got_sl: ptr = sr_try_new_compare_strong(slot_sl, v_sl, tid)
                    if got_sl != NULL:
                        return got_sl
    res: ptr = cpy.PyObject_GetAttr(owner, name)
    if res != NULL and not same_ver and PyObj(owner).ob_type == tp:
        fills: u64 = load_u64(words, 64)
        if fills < u64(32):
            store_u64(words, 64, fills + u64(1))
            nw0: u64 = call_ptr(ptr(RT_PLAN_ATTR_SITE_ADDR), u64, (ptr, tp), (ptr, name))
            if nw0 != u64(0):
                nver: u32 = u32(nw0 >> u64(32))
                nidx: i64 = i64((nver ^ (nver >> u32(5))) & u32(7))
                store_u64(words, nidx * 8, nw0)
    return res


@mir_fn
def paal_load_special(tstate: ptr, method_and_self: ptr, oparg: i32) -> i32:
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
                    load_u8(errfmt, 0) == u8(39)
                    and load_u8(errfmt, 1) == u8(37)
                    and load_u8(errfmt, 2) == u8(84)
            ):
                s_suf: ptr = cpy.PyUnicode_FromString(errfmt + 3)
                if s_suf != NULL:
                    _set_type_err_wrap_cstr(ptr(ERR_QUOTE_ADDR), PyType(PyObj(owner).ob_type).tp_name, s_suf)
                    cpy.Py_DecRef(s_suf)
            else:
                cpy.PyErr_SetString(ptr(TYPE_ERROR_ADDR), errfmt)
        return -1
    return 1


##
# Iterator / generator / coroutine stepping & periodic eval-breaker stubs


@mir_fn
def paal_for_iter(tstate: ptr, iter_sr: sr) -> ptr:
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
        if how != PAAL_GEN_NOT_TAKEN:
            if how == 1:
                tid: u64 = load_u64(tstate, TSTATE_TID_OFF)
                decref(load_ptr(out_slot, 0), tid)
            return NULL
    elif tp in (MAP_TYPE_ADDR, FILTER_TYPE_ADDR):
        return paal_for_iter_map_filter(tstate, iter_o, load_u64(tstate, TSTATE_TID_OFF))
    func: ptr = load_ptr(tp, TYPE_ITERNEXT_OFF)
    if unlikely(func == NULL):
        _set_type_err_wrap_cstr(ptr(ERR_QUOTE_ADDR), PyType(tp).tp_name, ptr(ERR_NOT_ITER_ADDR))
        return NULL
    next_o: ptr = call_ptr(func, ptr, (ptr, iter_o))
    if next_o == NULL and cpy.PyErr_Occurred() != NULL and cpy.PyErr_ExceptionMatches(ptr(STOP_ITER_ADDR)) != 0:
        cpy.PyErr_Clear()
    return next_o


@mir_fn
def paal_send(tstate: ptr, receiver: ptr, v: ptr, out: ptr) -> i32:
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
        if direct != PAAL_GEN_NOT_TAKEN:
            return direct
        am: ptr = PyType(tp).tp_as_async
        how: i32 = call_ptr(PyAsyncMethods(am).am_send, i32, (ptr, receiver), (ptr, v), (ptr, out))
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


@mir_fn
def paal_check_periodic(tstate: ptr, frame: ptr) -> i64:
    qsbr: ptr = load_ptr(tstate, TSTATE_QSBR_OFF)
    shared: ptr = load_ptr(qsbr, QSBR_SHARED_OFF)
    seq: u64 = atomic_load_u64_acquire(shared + QSBR_SHARED_WR_SEQ_OFF)
    atomic_store_u64_release(qsbr + QSBR_SEQ_OFF, seq)
    if (load_u64(tstate, TSTATE_EVAL_BREAKER_OFF) & u64(EVAL_EVENTS_MASK)) != u64(0):
        if cpy.Py_HandlePending(tstate) != 0:
            return 0
    wants: i32 = call_ptr(ptr(RT_FRAME_WANTS_INTERP_ADDR), i32, (ptr, tstate), (ptr, frame))
    return 2 if wants != 0 else 1


@mir_fn
def paal_check_pending(tstate: ptr) -> i64:
    frame: ptr = load_ptr(tstate, TSTATE_CURRENT_FRAME_OFF)
    return stub_call(paal_check_periodic, tstate, frame)


##
# Registration


def register(reg: StubRegistry) -> None:
    for fn in (
            paal_call,
            paal_make_gen1,
            paal_call_known,
            paal_call_known_defaults,
            paal_call_bound,
            paal_call_getter,
            paal_getattr,
            paal_getattr_site,
            paal_load_special,
            paal_for_iter,
            paal_send,
            paal_check_periodic,
            paal_check_pending,
    ):
        reg.register(fn.__name__, fn)
