"""
Zero-cost CPython struct views and offset constants pulled directly from `_rt` (`get_object_layout`,
`get_long_layout`, `get_float_layout`, `get_type_layout`, `get_ll_layout`). Nothing here is hard-coded.
"""
from .. import _rt
from ..cpy.layout import object_layout
from .types import ArrayField
from .types import CStruct
from .types import Field
from .types import ScalarInt
from .types import f64
from .types import i32
from .types import i64
from .types import ptr
from .types import u8
from .types import u32
from .types import u64


##


_NON_SCALAR_LAYOUT_KEYS = frozenset({'stackref_none', 'deopt_sentinel', 'code_extra_index'})


def _wrap_layout_scalars(d: dict[str, int]) -> dict[str, int]:
    return {
        k: (
            ScalarInt(v)
            if type(v) is int and not k.endswith('_addr') and k not in _NON_SCALAR_LAYOUT_KEYS else
            v
        )
        for k, v in d.items()
    }


OBJ = object_layout()
LONG = _wrap_layout_scalars(_rt.get_long_layout())
FLOAT = _wrap_layout_scalars(_rt.get_float_layout())
TYPE = _wrap_layout_scalars(_rt.get_type_layout())
LL = _wrap_layout_scalars(_rt.get_ll_layout())
ENTRY = _wrap_layout_scalars(_rt.get_entry_layout())
ROTE = _wrap_layout_scalars(_rt.get_rote_layout())
_STOP_ITER_SLOT = _rt.plan_slot_attr(StopIteration, 'value')
STOP_ITER_VALUE_OFF: int = ScalarInt(_STOP_ITER_SLOT[1]) if _STOP_ITER_SLOT is not None else ScalarInt(0)


class PyObj(CStruct):
    ob_tid = Field(OBJ.ob_tid_offset, u64, atomic='relaxed')
    ob_gc_bits = Field(OBJ.ob_gc_bits_offset, u8, atomic='relaxed')
    ob_ref_local = Field(OBJ.ob_ref_local_offset, u32, atomic='relaxed')
    ob_ref_shared = Field(OBJ.ob_ref_shared_offset, i64, atomic='relaxed')
    ob_type = Field(OBJ.ob_type_offset, ptr)


class PyVarObj(CStruct):
    ob_tid = Field(OBJ.ob_tid_offset, u64, atomic='relaxed')
    ob_gc_bits = Field(OBJ.ob_gc_bits_offset, u8, atomic='relaxed')
    ob_ref_local = Field(OBJ.ob_ref_local_offset, u32, atomic='relaxed')
    ob_type = Field(OBJ.ob_type_offset, ptr)
    ob_size = Field(OBJ.var_size_offset, i64, atomic='relaxed')


class PyType(CStruct):
    ob_type = Field(OBJ.ob_type_offset, ptr)
    tp_basicsize = Field(LL['type_basicsize_offset'], i64)
    tp_itemsize = Field(LL['type_itemsize_offset'], i64)
    tp_flags = Field(LL['type_flags_offset'], u64)
    tp_as_number = Field(LL['type_as_number_offset'], ptr)
    tp_as_sequence = Field(LL['type_as_sequence_offset'], ptr)
    tp_as_mapping = Field(LL['type_as_mapping_offset'], ptr)
    tp_as_async = Field(LL['type_as_async_offset'], ptr)
    tp_call = Field(LL['type_call_offset'], ptr)
    tp_iter = Field(LL['type_iter_offset'], ptr)
    tp_alloc = Field(LL['type_alloc_offset'], ptr)
    tp_free = Field(LL['type_free_offset'], ptr)
    tp_dealloc = Field(LL['type_dealloc_offset'], ptr)
    tp_finalize = Field(LL['type_finalize_offset'], ptr)
    tp_del = Field(LL['type_del_offset'], ptr)
    tp_weaklistoffset = Field(LL['type_weaklistoffset_offset'], i64)
    tp_base = Field(LL['type_base_offset'], ptr)
    tp_hash = Field(LL['type_hash_offset'], ptr)
    tp_richcompare = Field(LL['type_richcompare_offset'], ptr)
    tp_descr_get = Field(LL['type_descr_get_offset'], ptr)
    tp_getattro = Field(ROTE['type_getattro_offset'], ptr)
    tp_dictoffset = Field(ROTE['type_dictoffset_offset'], i64)
    tp_name = Field(LL['type_name_offset'], ptr)
    tp_version_tag = Field(TYPE['version_offset'], u32, atomic='relaxed')


class PyMemberDef(CStruct):
    type = Field(LL['memberdef_type_offset'], i32)
    offset = Field(LL['memberdef_offset_offset'], i64)
    flags = Field(LL['memberdef_flags_offset'], i32)


class PyAsyncMethods(CStruct):
    am_aiter = Field(LL['async_aiter_offset'], ptr)
    am_anext = Field(LL['async_anext_offset'], ptr)
    am_send = Field(LL['async_send_offset'], ptr)


class PyLong(CStruct):
    ob_type = Field(OBJ.ob_type_offset, ptr)
    lv_tag = Field(LONG['tag_offset'], u64)
    ob_digit = ArrayField(LONG['digit_offset'], u32, 4)


class PyFloat(CStruct):
    ob_type = Field(OBJ.ob_type_offset, ptr)
    ob_fval = Field(FLOAT['fval_offset'], f64)


class PyBytes(CStruct):
    ob_type = Field(OBJ.ob_type_offset, ptr)
    ob_size = Field(OBJ.var_size_offset, i64)
    ob_sval = ArrayField(LL['bytes_sval_offset'], u8, 1)


class PyUnicode(CStruct):
    ob_type = Field(OBJ.ob_type_offset, ptr)
    length = Field(OBJ.unicode_length_offset, i64)
    hash = Field(LL['unicode_hash_offset'], i64, atomic='relaxed')
    state = Field(OBJ.unicode_state_offset, u32)
    data_any = Field(LL['unicode_data_offset'], ptr)


class PyTuple(CStruct):
    ob_type = Field(OBJ.ob_type_offset, ptr)
    ob_size = Field(OBJ.var_size_offset, i64)
    ob_hash = Field(LL['tuple_hash_offset'], i64, atomic='relaxed')
    ob_item = ArrayField(OBJ.tuple_items_offset, ptr, 8)


class PyList(CStruct):
    ob_tid = Field(OBJ.ob_tid_offset, u64, atomic='relaxed')
    ob_gc_bits = Field(OBJ.ob_gc_bits_offset, u8, atomic='relaxed')
    ob_ref_local = Field(OBJ.ob_ref_local_offset, u32, atomic='relaxed')
    ob_ref_shared = Field(OBJ.ob_ref_shared_offset, i64, atomic='relaxed')
    ob_type = Field(OBJ.ob_type_offset, ptr)
    ob_size = Field(OBJ.var_size_offset, i64, atomic='relaxed')
    ob_item = Field(OBJ.list_items_offset, ptr, atomic='relaxed')
    allocated = Field(LL['list_allocated_offset'], i64)


class PyTupleIter(CStruct):
    ob_type = Field(OBJ.ob_type_offset, ptr)
    it_index = Field(OBJ.tupleiter_index_offset, i64, atomic='relaxed')
    it_seq = Field(OBJ.tupleiter_seq_offset, ptr)


class PyListIter(CStruct):
    ob_type = Field(OBJ.ob_type_offset, ptr)
    it_index = Field(OBJ.seqiter_index_offset, i64, atomic='relaxed')
    it_seq = Field(OBJ.seqiter_seq_offset, ptr)


class PyRangeIter(CStruct):
    ob_type = Field(OBJ.ob_type_offset, ptr)
    start = Field(OBJ.rangeiter_start_offset, i64)
    step = Field(OBJ.rangeiter_step_offset, i64)
    len = Field(OBJ.rangeiter_len_offset, i64)


class PyMemoryView(CStruct):
    ob_type = Field(OBJ.ob_type_offset, ptr)
    flags = Field(LL['memoryview_flags_offset'], i32)
    ndim = Field(LL['memoryview_ndim_offset'], i32)
    shape = Field(LL['memoryview_shape_offset'], ptr)


class PyDict(CStruct):
    ob_tid = Field(OBJ.ob_tid_offset, u64, atomic='relaxed')
    ob_gc_bits = Field(OBJ.ob_gc_bits_offset, u8, atomic='relaxed')
    ob_type = Field(OBJ.ob_type_offset, ptr)
    ma_used = Field(OBJ.dict_used_offset, i64, atomic='relaxed')
    ma_watcher_tag = Field(LL['dict_watcher_tag_offset'], u64, atomic='relaxed')
    ma_keys = Field(OBJ.dict_keys_offset, ptr)
    ma_values = Field(LL['dict_values_offset'], ptr)


class PyDictKeys(CStruct):
    dk_refcnt = Field(LL['dictkeys_refcnt_offset'], i64)
    dk_log2_size = Field(LL['dictkeys_log2_size_offset'], u8)
    dk_log2_index_bytes = Field(LL['dictkeys_log2_index_bytes_offset'], u8)
    dk_kind = Field(LL['dictkeys_kind_offset'], u8)
    dk_version = Field(OBJ.dictkeys_version_offset, u32, atomic='relaxed')
    dk_usable = Field(LL['dictkeys_usable_offset'], i64)
    dk_nentries = Field(LL['dictkeys_nentries_offset'], i64, atomic='relaxed')
    dk_indices = ArrayField(LL['dictkeys_indices_offset'], u8, 1)


class PyDictValues(CStruct):
    capacity = Field(LL['dictvalues_capacity_offset'], u8)
    size = Field(LL['dictvalues_size_offset'], u8)
    embedded = Field(LL['dictvalues_embedded_offset'], u8)
    valid = Field(LL['dictvalues_valid_offset'], u8, atomic='relaxed')
    values = ArrayField(LL['dictvalues_values_offset'], ptr, 8)


class PySet(CStruct):
    ob_tid = Field(OBJ.ob_tid_offset, u64, atomic='relaxed')
    ob_gc_bits = Field(OBJ.ob_gc_bits_offset, u8, atomic='relaxed')
    ob_type = Field(OBJ.ob_type_offset, ptr)
    fill = Field(LL['set_fill_offset'], i64)
    used = Field(OBJ.set_used_offset, i64, atomic='relaxed')
    mask = Field(LL['set_mask_offset'], i64)
    table = Field(LL['set_table_offset'], ptr)
    weakreflist = Field(LL['set_weakreflist_offset'], ptr)


class PyBuffer(CStruct):
    buf = Field(LL['pybuffer_buf_offset'], ptr)
    len = Field(LL['pybuffer_len_offset'], i64)
    itemsize = Field(LL['pybuffer_itemsize_offset'], i64)
    readonly = Field(LL['pybuffer_readonly_offset'], i32)
    ndim = Field(LL['pybuffer_ndim_offset'], i32)
    format = Field(LL['pybuffer_format_offset'], ptr)


class PyFrame(CStruct):
    f_executable = Field(LL['frame_executable_offset'], u64)
    previous = Field(LL['frame_previous_offset'], ptr)
    f_funcobj = Field(OBJ.frame_funcobj_offset, u64)
    f_globals = Field(OBJ.frame_globals_offset, ptr)
    f_builtins = Field(OBJ.frame_builtins_offset, ptr)
    f_locals = Field(LL['frame_locals_offset'], ptr)
    frame_obj = Field(LL['frame_frame_obj_offset'], ptr)
    instr_ptr = Field(LL['frame_instr_ptr_offset'], ptr)
    stackpointer = Field(OBJ.frame_stackpointer_offset, ptr)
    tlbc_index = Field(LL['frame_tlbc_index_offset'], i32)


class PyCode(CStruct):
    co_consts = Field(LL['code_consts_offset'], ptr)
    co_names = Field(LL['code_names_offset'], ptr)
    co_localsplusnames = Field(LL['code_localsplusnames_offset'], ptr)
    co_argcount = Field(LL['code_argcount_offset'], i32)
    co_kwonlyargcount = Field(LL['code_kwonlyargcount_offset'], i32)
    co_framesize = Field(LL['code_framesize_offset'], i32)
    co_nlocalsplus = Field(LL['code_nlocalsplus_offset'], i32)
    co_flags = Field(LL['code_flags_offset'], i32)
    co_version = Field(LL['code_version_offset'], u32)


class PyFunction(CStruct):
    func_code = Field(OBJ.function_code_offset, ptr, atomic='relaxed')
    func_globals = Field(OBJ.function_globals_offset, ptr)
    func_defaults = Field(OBJ.function_defaults_offset, ptr, atomic='relaxed')
    func_closure = Field(OBJ.function_closure_offset, ptr, atomic='relaxed')
    func_builtins = Field(OBJ.function_builtins_offset, ptr)
    func_qualname = Field(LL['function_qualname_offset'], ptr, atomic='relaxed')
    func_version = Field(OBJ.function_version_offset, u32, atomic='relaxed')
    vectorcall = Field(ENTRY['function_vectorcall_offset'], ptr, atomic='relaxed')


class RtCodeState(CStruct):
    code = Field(LL['codestate_code_offset'], ptr)
    framesize = Field(LL['codestate_framesize_offset'], i32)
    nlocalsplus = Field(LL['codestate_nlocalsplus_offset'], i32)


class PyThreadState(CStruct):
    interp = Field(OBJ.tstate_interp_offset, ptr)
    exc_info = Field(LL['tstate_exc_info_offset'], ptr)


class PyErrStackItem(CStruct):
    exc_value = Field(LL['exc_item_value_offset'], ptr)
    previous_item = Field(LL['exc_item_prev_offset'], ptr)
