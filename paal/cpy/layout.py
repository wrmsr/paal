"""
The memory layout of this exact CPython build, as the inlined internals need it: read from the _rt extension, where it
is computed with offsetof/sizeof against the real headers. Nothing here is hard-coded, so a layout change on a pin bump
surfaces as different numbers here rather than as a silent miscompile.
"""
import functools

from .. import _rt
from ..utils import dataclasses as dc


##


@dc.dataclass(frozen=True)
class ObjectLayout:
    # PyObject header, free-threaded: biased refcounting. ob_tid is the owner thread's _Py_ThreadId(); the owner updates
    # ob_ref_local without atomics (UINT32_MAX = immortal), everyone else goes through ob_ref_shared.
    ob_tid_offset: int
    ob_ref_local_offset: int
    ob_ref_shared_offset: int
    ob_gc_bits_offset: int
    ob_type_offset: int
    immortal_refcnt_local: int
    gc_bits_deferred: int

    # _PyStackRef: a tagged PyObject*. Tag bit set = deferred/borrowed (closing it is a no-op); NULL is the bare tag.
    stackref_tag_bits: int
    stackref_tag_deferred: int
    stackref_null: int
    stackref_size: int
    # tagged ints (PyStackRef_TagInt - the exception unwinder's `lasti`): i encodes as int_tag + i * int_scale
    stackref_int_tag: int
    stackref_int_scale: int

    # _PyInterpreterFrame
    frame_localsplus_offset: int
    frame_stackpointer_offset: int
    frame_instr_ptr_offset: int
    frame_funcobj_offset: int
    cell_ref_offset: int  # PyCellObject.ob_ref
    frame_frame_obj_offset: int  # the frame's PyFrameObject, once anything asked for one
    codeunit_size: int

    # PyThreadState.eval_breaker, and the bits that mean pending work (_PY_EVAL_EVENTS_MASK)
    tstate_eval_breaker_offset: int
    eval_events_mask: int

    # heap types' shared instance-dict keys (PyHeapTypeObject.ht_cached_keys) and their version (dk_version)
    heaptype_cached_keys_offset: int
    dictkeys_version_offset: int

    # LOAD_GLOBAL's inline cache (docs/42): the frame's globals / builtins, a dict's keys, PyDict_Type's address, and
    # the GC bit marking a dict shared (it then frees replaced keys through QSBR)
    frame_globals_offset: int
    frame_builtins_offset: int
    dict_keys_offset: int
    dict_type_addr: int
    bytes_type_addr: int
    bytearray_type_addr: int
    dict_used_offset: int  # PyDictObject.ma_used: len(d)
    set_used_offset: int  # PySetObject.used: len(s)
    gc_bits_shared: int

    # PyFunction_Type's address and PyFunctionObject.func_code (CALL-site callee feedback, the inlined-call guard), and
    # its globals / builtins (an inlined body reading globals runs only where they are the frame's, docs/44)
    function_type_addr: int
    weakref_type_addr: int  # weakref.ref exactly: its call is a pure C call (docs/53)
    builtin_function_type_addr: int  # builtin_function_or_method: len, isinstance, ... (docs/50)
    function_defaults_offset: int  # PyFunctionObject.func_defaults: the positional defaults tuple, or NULL (docs/50)
    function_kwdefaults_offset: int  # PyFunctionObject.func_kwdefaults: the keyword-only defaults dict, or NULL
    function_closure_offset: int  # PyFunctionObject.func_closure: the closure cell tuple, or NULL
    method_type_addr: int  # a bound method, and its function and self (docs/50)
    method_func_offset: int
    method_self_offset: int

    # C callables called directly (docs/54): PyCFunctionObject (a builtin function or bound builtin method) and
    # PyMethodDescrObject (an unbound method of a C type), their PyMethodDef's function and flags, the METH_* values,
    # and the thread's C-stack soft limit (the recursion check CPython's METH_O / METH_NOARGS calls make)
    method_descr_type_addr: int
    cmethod_type_addr: int
    cmethod_class_offset: int
    cfunction_ml_offset: int
    cfunction_self_offset: int
    method_descr_method_offset: int
    method_descr_type_offset: int
    methoddef_meth_offset: int
    methoddef_flags_offset: int
    tstate_c_stack_soft_limit_offset: int
    meth_o: int
    meth_noargs: int
    meth_fastcall: int
    meth_keywords: int
    meth_method: int
    function_code_offset: int
    function_globals_offset: int
    function_builtins_offset: int
    function_version_offset: int  # PyFunctionObject.func_version (32 bits): a spliced body's guard (docs/74)
    # PyCodeObject._co_monitoring, and in that data the tools by local event (11 bytes): a spliced body's guard
    code_monitoring_offset: int
    monitoring_local_tools_offset: int
    tstate_interp_offset: int
    interp_monitoring_tool_names_offset: int
    own_monitors_addr: int

    # PyType_Type's address: a CALL site's callee feedback records a class called (docs/45)
    type_type_addr: int
    super_type_addr: int  # the builtin `super` itself: a LOAD_SUPER_ATTR plan's first guard (docs/54)

    # LOAD_ATTR_MODULE (docs/45): the module type and PyModuleObject.md_dict
    module_type_addr: int
    module_dict_offset: int

    # FOR_ITER over list / tuple / range iterators, inline (docs/43): the iterator types, their fields, and the
    # sequences' size and item storage
    listiter_type_addr: int
    tupleiter_type_addr: int
    rangeiter_type_addr: int
    seqiter_index_offset: int
    seqiter_seq_offset: int
    tupleiter_index_offset: int
    tupleiter_seq_offset: int
    rangeiter_start_offset: int
    rangeiter_step_offset: int
    rangeiter_len_offset: int
    var_size_offset: int
    list_items_offset: int
    tuple_items_offset: int
    tuple_type_addr: int

    # TO_BOOL's specializations (docs/43): the types, a str's length, an int's sign bits
    bool_type_addr: int
    none_type_addr: int
    unicode_type_addr: int
    list_type_addr: int
    tp_richcompare_offset: int
    object_richcompare_addr: int
    unicode_length_offset: int
    unicode_state_offset: int
    unicode_compact_ascii_mask: int
    unicode_compact_ascii_value: int
    ascii_object_size: int
    ascii_strings_addr: int
    ascii_strings_stride: int
    long_sign_mask: int
    long_sign_zero: int

    # the statically allocated small ints (LOAD_SMALL_INT): address of 0, and the per-int stride
    small_int_zero_addr: int
    small_int_stride: int
    # the cached range: -small_int_neg_count .. small_int_pos_count - 1
    small_int_neg_count: int
    small_int_pos_count: int

    def tag_int(self, i: int) -> int:
        """PyStackRef_TagInt(i)'s bits."""

        return self.stackref_int_tag + i * self.stackref_int_scale

    @property
    def stackref_int_shift(self) -> int:
        """PyStackRef_UntagInt is an arithmetic right shift by this much."""

        if self.stackref_int_scale & (self.stackref_int_scale - 1):  # pragma: no cover - a layout change on a pin bump
            raise RuntimeError('tagged-int scale is not a power of two')
        return self.stackref_int_scale.bit_length() - 1

    def small_int_addr(self, value: int) -> int:
        return self.small_int_zero_addr + value * self.small_int_stride

    @property
    def stackref_obj_mask(self) -> int:
        """AND mask recovering the PyObject* from a stackref (PyStackRef_AsPyObjectBorrow)."""

        return ~self.stackref_tag_bits


@functools.cache
def object_layout() -> ObjectLayout:
    raw = _rt.get_object_layout()
    return ObjectLayout(**{f.name: raw[f.name] for f in dc.fields(ObjectLayout)})
