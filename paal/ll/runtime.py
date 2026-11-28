"""
Pure-Python MIR intrinsics for CPython runtime shims: frames, scopes, closures, functions, imports, super,
container spreads, async/generator helpers, exceptions, tracebacks, context managers, and profiling probes.

Replaces 44 C++ helpers in `paal/_rt/helpers.cc` with zero-variadic, cross-arch (`amd64` + `arm64`, Linux + Darwin)
compiled native stubs.
"""
from .compiler import StubRegistry
from .layouts import LL
from .layouts import LONG
from .layouts import OBJ
from .layouts import PyAsyncMethods
from .layouts import PyCode
from .layouts import PyErrStackItem
from .layouts import PyFrame
from .layouts import PyFunction
from .layouts import PyObj
from .layouts import PyThreadState
from .layouts import PyTuple
from .layouts import PyType
from .types import NULL
from .types import atomic_load_ptr_acquire
from .types import bool_
from .types import call_ptr
from .types import cpy
from .types import cstr
from .types import i32
from .types import i64
from .types import load_i64
from .types import load_ptr
from .types import load_sr
from .types import load_u64
from .types import mir_fn
from .types import mir_inline
from .types import ptr
from .types import rt
from .types import sr
from .types import sr_as_obj_borrow
from .types import sr_steal
from .types import stack_alloc
from .types import store_ptr
from .types import store_sr
from .types import store_u64
from .types import u32
from .types import u64
from .types import unlikely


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

# Module-lifetime pinned string fragments for zero-variadic error formatting & __annotate__ qualname.
_DOT_ANNOTATE = '.__annotate__'
_ERR_STORE_LOCALS = 'no locals found when storing '
_ERR_DEL_LOCALS = 'no locals when deleting '
_ERR_LIST_EXTEND = 'Value after * must be an iterable, not '
_ERR_QUOTE = "'"
_ERR_NOT_MAPPING = "' object is not a mapping"
_ERR_AITER = "'async for' requires an object with __aiter__ method, got "
_ERR_ANEXT = "'async for' received an object from __aiter__ that does not implement __anext__: "
_ERR_RAISE_CALL_PRE = 'calling '
_ERR_RAISE_CALL_SUF = ' did not return an instance of BaseException'

DOT_ANNOTATE_ADDR: int = id(_DOT_ANNOTATE)
ERR_STORE_LOCALS_ADDR: int = id(_ERR_STORE_LOCALS)
ERR_DEL_LOCALS_ADDR: int = id(_ERR_DEL_LOCALS)
ERR_LIST_EXTEND_ADDR: int = id(_ERR_LIST_EXTEND)
ERR_QUOTE_ADDR: int = id(_ERR_QUOTE)
ERR_NOT_MAPPING_ADDR: int = id(_ERR_NOT_MAPPING)
ERR_AITER_ADDR: int = id(_ERR_AITER)
ERR_ANEXT_ADDR: int = id(_ERR_ANEXT)
ERR_RAISE_CALL_PRE_ADDR: int = id(_ERR_RAISE_CALL_PRE)
ERR_RAISE_CALL_SUF_ADDR: int = id(_ERR_RAISE_CALL_SUF)

DICT_TYPE_ADDR: int = OBJ.dict_type_addr
FUNCTION_TYPE_ADDR: int = OBJ.function_type_addr
METHOD_TYPE_ADDR: int = OBJ.method_type_addr
CFUNCTION_TYPE_ADDR: int = OBJ.builtin_function_type_addr
TYPE_TYPE_ADDR: int = OBJ.type_type_addr
SUPER_TYPE_ADDR: int = OBJ.super_type_addr
INT_TYPE_ADDR: int = LONG['int_type_addr']
FLOAT_TYPE_ADDR: int = LL['float_type_addr']
BASEOBJECT_TYPE_ADDR: int = LL['baseobject_type_addr']
WRAPPER_DESCR_TYPE_ADDR: int = LL['wrapper_descr_type_addr']
GEN_TYPE_ADDR: int = LL['gen_type_addr']
CORO_TYPE_ADDR: int = LL['coro_type_addr']

FRAME_LOCALSPLUS_OFF: int = OBJ.frame_localsplus_offset
CELL_REF_OFF: int = OBJ.cell_ref_offset
CFUNCTION_ML_OFF: int = OBJ.cfunction_ml_offset
METHOD_FUNC_OFF: int = OBJ.method_func_offset
WRAPPER_DESCR_OWNER_OFF: int = LL['wrapper_descr_owner_offset']
INTERP_COMMON_CONSTS_OFF: int = LL['interp_common_consts_offset']
TYPE_TP_CALL_ADDR: int = LL['type_tp_call_addr']

STACKREF_NULL: int = OBJ.stackref_null
STACKREF_OBJ_MASK: int = OBJ.stackref_obj_mask

TPFLAGS_TYPE_SUBCLASS: int = LL['tpflags_type_subclass']
TPFLAGS_BASE_EXC_SUBCLASS: int = LL['tpflags_base_exc_subclass']
MAKE_FUNCTION_ANNOTATE: int = LL['make_function_annotate']
CO_CORO_MASK: int = LL['co_coro_mask']

INTRINSIC_FUNC1_SIZE: int = LL['intrinsic_func1_info_size']
INTRINSIC_FUNC1_FUNC_OFF: int = LL['intrinsic_func1_func_offset']
CONVERSION_FUNCS_ADDR: int = LL['conversion_funcs_addr']
INTRINSICS_UNARY_ADDR: int = LL['intrinsics_unary_addr']
FUNC_ATTR_OFFSETS_ADDR: int = LL['func_attr_offsets_addr']

PY_VECTORCALL_ARGUMENTS_OFFSET: int = 1 << 63
PAAL_SEEN_NUMBER: int = 3


##
# Inline helpers (frame accessors, zero-variadic error formatting, exception predicates)


@mir_inline
def frame_code(frame: ptr) -> ptr:
    return ptr(PyFrame(frame).f_executable & u64(STACKREF_OBJ_MASK))


@mir_inline
def frame_name(frame: ptr, index: u32) -> ptr:
    return PyTuple(PyCode(frame_code(frame)).co_names).ob_item[i64(index)]


@mir_inline
def is_type_obj(obj: ptr) -> bool_:
    return (PyType(PyObj(obj).ob_type).tp_flags & TPFLAGS_TYPE_SUBCLASS) != 0


@mir_inline
def is_exc_class(obj: ptr) -> bool_:
    return is_type_obj(obj) and (PyType(obj).tp_flags & TPFLAGS_BASE_EXC_SUBCLASS) != 0


@mir_inline
def is_exc_instance(obj: ptr) -> bool_:
    return (PyType(PyObj(obj).ob_type).tp_flags & TPFLAGS_BASE_EXC_SUBCLASS) != 0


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


@mir_inline
def profile_seen_inline(word: ptr, value: u64, a_type: i64) -> None:
    cur: u64 = load_u64(word)
    if cur == u64(0):
        if a_type != 0:
            rt.paal_feedback_note_type(ptr(value))
        store_u64(word, value)
    elif cur != value and cur != u64(1):
        if a_type != 0:
            if (
                    cur in (u64(INT_TYPE_ADDR), u64(FLOAT_TYPE_ADDR), u64(PAAL_SEEN_NUMBER))
                    and value in (u64(INT_TYPE_ADDR), u64(FLOAT_TYPE_ADDR))
            ):
                if cur != u64(PAAL_SEEN_NUMBER):
                    store_u64(word, u64(PAAL_SEEN_NUMBER))
                return
        store_u64(word, u64(1))


##
# Frames, constants, names, globals, scopes & closures


@mir_fn
def paal_frame_const(frame: ptr, index: u32) -> ptr:
    return PyTuple(PyCode(frame_code(frame)).co_consts).ob_item[i64(index)]


@mir_fn
def paal_frame_name(frame: ptr, index: u32) -> ptr:
    return frame_name(frame, index)


@mir_fn
def paal_common_constant(tstate: ptr, oparg: u32) -> ptr:
    interp: ptr = PyThreadState(tstate).interp
    return load_ptr(interp, INTERP_COMMON_CONSTS_OFF + i64(oparg) * 8)


@mir_fn
def paal_unbound_local(tstate: ptr, frame: ptr, oparg: u32) -> None:
    name: ptr = PyTuple(PyCode(frame_code(frame)).co_localsplusnames).ob_item[i64(oparg)]
    cpy.PyEval_FormatExcCheckArg(
        tstate,
        UNBOUND_LOCAL_ERROR_ADDR,
        cstr("cannot access local variable '%s' where it is not associated with a value"),
        name,
    )


@mir_fn
def paal_unpack_sequence(tstate: ptr, seq: ptr, oparg: i32, sp: ptr) -> i32:
    res: i32 = cpy.PyEval_UnpackIterableStackRef(tstate, seq, oparg, -1, sp)
    cpy.Py_DecRef(seq)
    return res


@mir_fn
def paal_convert_value(oparg: u32, value: ptr) -> ptr:
    fn: ptr = load_ptr(CONVERSION_FUNCS_ADDR, i64(oparg) * 8)
    return call_ptr(fn, ptr, (ptr, value))


@mir_fn
def paal_call_intrinsic_1(tstate: ptr, oparg: u32, value: ptr) -> ptr:
    fn: ptr = load_ptr(INTRINSICS_UNARY_ADDR, i64(oparg) * INTRINSIC_FUNC1_SIZE + INTRINSIC_FUNC1_FUNC_OFF)
    return call_ptr(fn, ptr, (ptr, tstate), (ptr, value))


@mir_fn
def paal_make_cell(frame: ptr, oparg: u32) -> i32:
    slot: ptr = frame + FRAME_LOCALSPLUS_OFF + i64(oparg) * 8
    tmp: sr = load_sr(slot)
    cell: ptr = cpy.PyCell_New(sr_as_obj_borrow(tmp))
    if unlikely(cell == NULL):
        return -1
    store_sr(slot, sr_steal(cell))
    if tmp != STACKREF_NULL:
        rt.paal_sr_close(tmp)
    return 0


@mir_fn
def paal_copy_free_vars(frame: ptr, oparg: u32) -> None:
    co = PyCode(frame_code(frame))
    func: ptr = ptr(PyFrame(frame).f_funcobj & u64(STACKREF_OBJ_MASK))
    closure = PyTuple(PyFunction(func).func_closure)
    lp: ptr = frame + FRAME_LOCALSPLUS_OFF
    n: i64 = i64(oparg)
    off: i64 = i64(co.co_nlocalsplus) - n
    i: i64 = 0
    while i < n:
        store_sr(lp, (off + i) * 8, rt.paal_sr_new(closure.ob_item[i]))
        i += 1


@mir_fn
def paal_load_deref(tstate: ptr, frame: ptr, oparg: u32) -> ptr:
    cell: ptr = sr_as_obj_borrow(load_sr(frame, FRAME_LOCALSPLUS_OFF + i64(oparg) * 8))
    val_slot: ptr = cell + CELL_REF_OFF
    val: ptr = atomic_load_ptr_acquire(val_slot)
    out: ptr = NULL
    if val != NULL:
        out = rt.paal_try_incref_compare_strong(val_slot, val)
    if out == NULL:
        out = cpy.PyCell_Get(cell)
    if out == NULL:
        cpy.PyEval_FormatExcUnbound(tstate, frame_code(frame), i32(oparg))
    return out


@mir_fn
def paal_store_deref(frame: ptr, oparg: u32, v: ptr) -> None:
    cell: ptr = sr_as_obj_borrow(load_sr(frame, FRAME_LOCALSPLUS_OFF + i64(oparg) * 8))
    cpy.PyCell_Set(cell, v)


@mir_fn
def paal_make_function(frame: ptr, codeobj: ptr) -> ptr:
    func: ptr = cpy.PyFunction_New(codeobj, PyFrame(frame).f_globals)
    if func != NULL:
        cpy.PyFunction_SetVersion(func, PyCode(codeobj).co_version)
    return func


@mir_fn
def paal_set_function_attribute(func: ptr, oparg: u32, attr: ptr) -> None:
    off: i64 = load_i64(FUNC_ATTR_OFFSETS_ADDR, i64(oparg) * 8)
    store_ptr(func, off, attr)
    if oparg == u32(MAKE_FUNCTION_ANNOTATE) and PyObj(attr).ob_type == FUNCTION_TYPE_ADDR:
        qn: ptr = PyFunction(func).func_qualname
        if qn != NULL:
            fq: ptr = cpy.PyUnicode_Concat(qn, DOT_ANNOTATE_ADDR)
            if fq != NULL:
                old: ptr = PyFunction(attr).func_qualname
                PyFunction(attr).func_qualname = fq
                if old != NULL:
                    cpy.Py_DecRef(old)
            else:
                cpy.PyErr_Clear()


@mir_fn
def paal_store_global(frame: ptr, oparg: u32, v: ptr) -> i32:
    return cpy.PyDict_SetItem(PyFrame(frame).f_globals, frame_name(frame, oparg), v)


@mir_fn
def paal_load_global(tstate: ptr, frame: ptr, oparg: u32) -> u64:
    f = PyFrame(frame)
    name: ptr = frame_name(frame, oparg >> u32(1))
    ref_buf: ptr = stack_alloc(8)
    store_u64(ref_buf, u64(STACKREF_NULL))
    cpy.PyEval_LoadGlobalStackRef(f.f_globals, f.f_builtins, name, ref_buf)
    bits: u64 = load_u64(ref_buf)
    return u64(0) if bits == u64(STACKREF_NULL) else bits


@mir_fn
def paal_load_name(tstate: ptr, frame: ptr, oparg: u32) -> ptr:
    return cpy.PyEval_LoadName(tstate, frame, frame_name(frame, oparg))


@mir_fn
def paal_store_name(tstate: ptr, frame: ptr, oparg: u32, v: ptr) -> i32:
    name: ptr = frame_name(frame, oparg)
    ns: ptr = PyFrame(frame).f_locals
    if unlikely(ns == NULL):
        set_err_repr_suffix(SYSTEM_ERROR_ADDR, ERR_STORE_LOCALS_ADDR, name)
        return -1
    if PyObj(ns).ob_type == DICT_TYPE_ADDR:
        return cpy.PyDict_SetItem(ns, name, v)
    return cpy.PyObject_SetItem(ns, name, v)


@mir_fn
def paal_delete_name(tstate: ptr, frame: ptr, oparg: u32) -> i32:
    name: ptr = frame_name(frame, oparg)
    ns: ptr = PyFrame(frame).f_locals
    if unlikely(ns == NULL):
        set_err_repr_suffix(SYSTEM_ERROR_ADDR, ERR_DEL_LOCALS_ADDR, name)
        return -1
    if cpy.PyObject_DelItem(ns, name) != 0:
        cpy.PyEval_FormatExcCheckArg(tstate, NAME_ERROR_ADDR, cstr("name '%.200s' is not defined"), name)
        return -1
    return 0


@mir_fn
def paal_load_locals(tstate: ptr, frame: ptr) -> ptr:
    ns: ptr = PyFrame(frame).f_locals
    if unlikely(ns == NULL):
        cpy.PyErr_SetString(SYSTEM_ERROR_ADDR, cstr('no locals found'))
        return NULL
    cpy.Py_IncRef(ns)
    return ns


@mir_fn
def paal_load_from_dict_or_globals(tstate: ptr, frame: ptr, oparg: u32, mapping: ptr) -> ptr:
    name: ptr = frame_name(frame, oparg)
    v_buf: ptr = stack_alloc(8)
    store_ptr(v_buf, NULL)
    if cpy.PyMapping_GetOptionalItem(mapping, name, v_buf) < 0:
        return NULL
    v: ptr = load_ptr(v_buf)
    if v != NULL:
        return v
    f = PyFrame(frame)
    globs: ptr = f.f_globals
    blts: ptr = f.f_builtins
    if PyObj(globs).ob_type == DICT_TYPE_ADDR and PyObj(blts).ob_type == DICT_TYPE_ADDR:
        ref_buf: ptr = stack_alloc(8)
        store_u64(ref_buf, u64(STACKREF_NULL))
        cpy.PyEval_LoadGlobalStackRef(globs, blts, name, ref_buf)
        ref: sr = load_sr(ref_buf)
        if ref == STACKREF_NULL:
            return NULL
        return rt.paal_sr_as_object_steal(ref)
    if cpy.PyMapping_GetOptionalItem(globs, name, v_buf) < 0:
        return NULL
    v = load_ptr(v_buf)
    if v == NULL:
        if cpy.PyMapping_GetOptionalItem(blts, name, v_buf) < 0:
            return NULL
        v = load_ptr(v_buf)
        if v == NULL:
            cpy.PyEval_FormatExcCheckArg(tstate, NAME_ERROR_ADDR, cstr("name '%.200s' is not defined"), name)
            return NULL
    return v


@mir_fn
def paal_load_from_dict_or_deref(tstate: ptr, frame: ptr, oparg: u32, class_dict: ptr) -> ptr:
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
    return v


@mir_fn
def paal_load_super_attr(tstate: ptr, frame: ptr, oparg: u32, global_super: ptr, cls: ptr, self_obj: ptr) -> ptr:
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


@mir_fn
def paal_import_name(tstate: ptr, frame: ptr, oparg: u32, fromlist: ptr, level: ptr) -> ptr:
    return cpy.PyEval_ImportName(tstate, frame, frame_name(frame, oparg), fromlist, level)


@mir_fn
def paal_import_from(tstate: ptr, frame: ptr, oparg: u32, from_mod: ptr) -> ptr:
    return cpy.PyEval_ImportFrom(tstate, from_mod, frame_name(frame, oparg))


##
# Container spreads (`LIST_EXTEND`, `DICT_UPDATE`, `DICT_MERGE`)


@mir_fn
def paal_list_extend(tstate: ptr, lst: ptr, iterable: ptr) -> i32:
    none_val: ptr = cpy.PyList_ExtendInternal(lst, iterable)
    if unlikely(none_val == NULL):
        if (
                cpy.PyErr_ExceptionMatches(TYPE_ERROR_ADDR) != 0
                and PyType(PyObj(iterable).ob_type).tp_iter == NULL
                and cpy.PySequence_Check(iterable) == 0
        ):
            cpy.PyErr_Clear()
            set_err_cstr_suffix(TYPE_ERROR_ADDR, ERR_LIST_EXTEND_ADDR, PyType(PyObj(iterable).ob_type).tp_name)
        return -1
    cpy.Py_DecRef(none_val)
    return 0


@mir_fn
def paal_dict_update(tstate: ptr, dict_obj: ptr, update: ptr) -> i32:
    err: i32 = cpy.PyDict_Update(dict_obj, update)
    if unlikely(err < 0):
        if cpy.PyErr_ExceptionMatches(ATTR_ERROR_ADDR) != 0:
            cpy.PyErr_Clear()
            set_err_cstr_wrap(
                TYPE_ERROR_ADDR, ERR_QUOTE_ADDR, PyType(PyObj(update).ob_type).tp_name, ERR_NOT_MAPPING_ADDR,
            )
        return -1
    return 0


@mir_fn
def paal_dict_merge(tstate: ptr, callable_obj: ptr, dict_obj: ptr, update: ptr) -> i32:
    err: i32 = cpy.PyDict_MergeEx(dict_obj, update, 2)
    if unlikely(err < 0):
        cpy.PyEval_FormatKwargsError(tstate, callable_obj, update)
        return -1
    return 0


##
# Async, generator, exception, traceback & context-manager shims


@mir_fn
def paal_get_yield_from_iter(frame: ptr, iterable: ptr) -> ptr:
    tp: ptr = PyObj(iterable).ob_type
    if tp == CORO_TYPE_ADDR:
        if (PyCode(frame_code(frame)).co_flags & CO_CORO_MASK) == 0:
            cpy.PyErr_SetString(
                TYPE_ERROR_ADDR, cstr("cannot 'yield from' a coroutine object in a non-coroutine generator"),
            )
            return NULL
        cpy.Py_IncRef(iterable)
        return iterable
    if tp == GEN_TYPE_ADDR:
        cpy.Py_IncRef(iterable)
        return iterable
    return cpy.PyObject_GetIter(iterable)


@mir_fn
def paal_get_awaitable(iterable: ptr, oparg: i32) -> ptr:
    return cpy.PyEval_GetAwaitable(iterable, oparg)


@mir_fn
def paal_get_anext(obj: ptr) -> ptr:
    return cpy.PyEval_GetANext(obj)


@mir_fn
def paal_get_aiter(obj: ptr) -> ptr:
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


@mir_fn
def paal_end_async_for(tstate: ptr, exc: ptr) -> i32:
    if cpy.PyErr_GivenExceptionMatches(exc, STOP_ASYNC_ITER_ADDR) != 0:
        return 1
    cpy.Py_IncRef(exc)
    cpy.PyErr_SetRaisedExceptionInternal(tstate, exc)
    return 0


@mir_fn
def paal_err_occurred(tstate: ptr) -> ptr:
    return cpy.PyErr_Occurred()


@mir_fn
def paal_push_exc_info(tstate: ptr, exc: ptr) -> ptr:
    ei = PyErrStackItem(PyThreadState(tstate).exc_info)
    prev: ptr = ei.exc_value
    cpy.Py_IncRef(exc)
    ei.exc_value = exc
    return prev if prev != NULL else NONE_ADDR


@mir_fn
def paal_exc_info_value(tstate: ptr) -> ptr:
    prev: ptr = PyErrStackItem(PyThreadState(tstate).exc_info).exc_value
    if prev != NULL:
        cpy.Py_IncRef(prev)
        return prev
    return NONE_ADDR


@mir_fn
def paal_check_exc_match(tstate: ptr, left: ptr, right: ptr) -> ptr:
    if unlikely(cpy.PyEval_CheckExceptTypeValid(tstate, right) < 0):
        return NULL
    return TRUE_ADDR if cpy.PyErr_GivenExceptionMatches(left, right) != 0 else FALSE_ADDR


@mir_fn
def paal_pop_except(tstate: ptr, exc_value: ptr) -> None:
    ei = PyErrStackItem(PyThreadState(tstate).exc_info)
    old: ptr = ei.exc_value
    ei.exc_value = NULL if exc_value == NONE_ADDR else exc_value
    if old != NULL:
        cpy.Py_DecRef(old)


@mir_fn
def paal_with_except_start(window: ptr) -> ptr:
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


@mir_fn
def paal_traceback_here(tstate: ptr, frame: ptr) -> None:
    if unlikely(cpy.PyErr_Occurred() == NULL):
        cpy.PyErr_SetString(SYSTEM_ERROR_ADDR, cstr('error return without exception set'))
    frame_obj: ptr = cpy.PyThreadState_GetFrame(tstate)
    if frame_obj != NULL:
        cpy.PyTraceBack_Here(frame_obj)
        cpy.Py_DecRef(frame_obj)
    if unlikely(cpy.PyErr_Occurred() == NULL):
        cpy.PyErr_NoMemory()


@mir_fn
def paal_raise(tstate: ptr, exc: ptr, cause: ptr) -> i32:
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
            cpy.PyErr_SetString(RUNTIME_ERROR_ADDR, cstr('No active exception to re-raise'))
            return 0
        cpy.Py_IncRef(val0)
        cpy.PyErr_SetRaisedException(val0)
        return 1

    value: ptr = NULL
    if is_exc_class(exc):
        value = cpy.PyObject_CallNoArgs(exc)
        cpy.Py_DecRef(exc)
        if unlikely(value == NULL):
            if cause != NULL:
                cpy.Py_DecRef(cause)
            return 0
        if unlikely(not is_exc_instance(value)):
            set_err_repr_wrap(TYPE_ERROR_ADDR, ERR_RAISE_CALL_PRE_ADDR, PyObj(value).ob_type, ERR_RAISE_CALL_SUF_ADDR)
            cpy.Py_DecRef(value)
            if cause != NULL:
                cpy.Py_DecRef(cause)
            return 0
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
            cpy.Py_DecRef(cause)
            if unlikely(fixed_cause == NULL):
                cpy.Py_DecRef(value)
                return 0
        elif is_exc_instance(cause):
            fixed_cause = cause
        elif cause == NONE_ADDR:
            cpy.Py_DecRef(cause)
            fixed_cause = NULL
        else:
            cpy.Py_DecRef(cause)
            cpy.Py_DecRef(value)
            cpy.PyErr_SetString(TYPE_ERROR_ADDR, cstr('exception causes must derive from BaseException'))
            return 0
        cpy.PyException_SetCause(value, fixed_cause)

    cpy.PyErr_SetObject(PyObj(value).ob_type, value)
    cpy.Py_DecRef(value)
    return 0


##
# Feedback profiling probes


@mir_fn
def paal_profile_seen(word: ptr, value: u64, a_type: i64) -> None:
    profile_seen_inline(word, value, a_type)


@mir_fn
def paal_profile_seen_six(words: ptr, value: u64) -> None:
    i: i64 = 0
    while i < 6:
        cur: u64 = load_u64(words, i * 8)
        if cur == value:
            return
        if cur == u64(0):
            rt.paal_feedback_note_type(ptr(value))
            store_u64(words, i * 8, value)
            return
        if cur == u64(1):
            return
        i += 1
    store_u64(words, 40, u64(1))


@mir_fn
def paal_profile_callee(words: ptr, callable_obj: ptr) -> None:
    value: u64 = u64(0)
    func_val: u64 = u64(0)
    a_type: i64 = 0
    tp: ptr = PyObj(callable_obj).ob_type
    if tp == FUNCTION_TYPE_ADDR:
        value = u64(PyFunction(callable_obj).func_code)
        func_val = u64(callable_obj)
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
    else:
        value = u64(tp) | u64(6)
        a_type = 1
        if tp == WRAPPER_DESCR_TYPE_ADDR and load_ptr(callable_obj, WRAPPER_DESCR_OWNER_OFF) == BASEOBJECT_TYPE_ADDR:
            func_val = u64(callable_obj)

    cur: u64 = load_u64(words, 0)
    if cur != value and cur != u64(1):
        profile_seen_inline(words, value, a_type)
    if func_val != u64(0):
        cur_fn: u64 = load_u64(words, 8)
        if cur_fn != func_val and cur_fn != u64(1):
            profile_seen_inline(words + 8, func_val, 0 if tp == WRAPPER_DESCR_TYPE_ADDR else 1)


@mir_fn
def paal_profile_owner(words: ptr, owner: ptr) -> None:
    tp: ptr = PyObj(owner).ob_type
    seen: u64 = (
        (u64(owner) | u64(2))
        if (PyType(tp).tp_flags & TPFLAGS_TYPE_SUBCLASS) != 0
        else u64(tp)
    )
    i: i64 = 0
    while i < 6:
        cur: u64 = load_u64(words, i * 8)
        if cur == seen:
            return
        if cur == u64(0):
            rt.paal_feedback_note_type(ptr(seen))
            store_u64(words, i * 8, seen)
            return
        if cur == u64(1):
            return
        i += 1
    store_u64(words, 40, u64(1))


##
# Registration


def register(reg: StubRegistry) -> None:
    for fn in (
            paal_frame_const,
            paal_frame_name,
            paal_common_constant,
            paal_unbound_local,
            paal_unpack_sequence,
            paal_convert_value,
            paal_call_intrinsic_1,
            paal_make_cell,
            paal_copy_free_vars,
            paal_load_deref,
            paal_store_deref,
            paal_make_function,
            paal_set_function_attribute,
            paal_store_global,
            paal_load_global,
            paal_load_name,
            paal_store_name,
            paal_delete_name,
            paal_load_locals,
            paal_load_from_dict_or_globals,
            paal_load_from_dict_or_deref,
            paal_load_super_attr,
            paal_import_name,
            paal_import_from,
            paal_list_extend,
            paal_dict_update,
            paal_dict_merge,
            paal_get_yield_from_iter,
            paal_get_awaitable,
            paal_get_anext,
            paal_get_aiter,
            paal_end_async_for,
            paal_err_occurred,
            paal_push_exc_info,
            paal_exc_info_value,
            paal_check_exc_match,
            paal_pop_except,
            paal_with_except_start,
            paal_traceback_here,
            paal_raise,
            paal_profile_seen,
            paal_profile_seen_six,
            paal_profile_callee,
            paal_profile_owner,
    ):
        reg.register(fn.__name__, fn)
