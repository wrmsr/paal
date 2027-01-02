"""
Pure-Python MIR intrinsics for container builders, virtual-iterator materializers, local numeric materialization,
stack-slot cleanup, slicing, weakrefs, float pow, and small leaf helpers.

Replaces 24 C++ helpers in `paal/_rt/helpers.cc`.
"""
import array
import collections
import ctypes as ct
import gc
import itertools
import re
import typing as ta

from ...cpy.layout import array_layout
from ...utils import check
from ..layouts import FLOAT
from ..layouts import LL
from ..layouts import LONG
from ..layouts import OBJ
from ..layouts import ROTE
from ..layouts import PyBytes
from ..layouts import PyDict
from ..layouts import PyDictKeys
from ..layouts import PyDictValues
from ..layouts import PyFloat
from ..layouts import PyList
from ..layouts import PyListIter
from ..layouts import PyLong
from ..layouts import PyMemberDef
from ..layouts import PyObj
from ..layouts import PyRangeIter
from ..layouts import PySet
from ..layouts import PyTuple
from ..layouts import PyTupleIter
from ..layouts import PyType
from ..layouts import PyUnicode
from ..layouts import PyVarObj
from ..rtconsts import INIT_ERR_PREFIX_ADDR
from ..rtconsts import NOT_A_SET_SUFFIX_ADDR
from ..rtconsts import QUOTE_STR_ADDR
from ..rtconsts import SETSTATE_NAME_ADDR
from ..rtconsts import SMALL_INT_STR_COUNT
from ..rtconsts import SMALL_INT_STR_MIN
from ..rtconsts import SMALL_INT_STRS_ITEMS_ADDR
from ..types import NULL
from ..types import ScalarInt
from ..types import atomic_load_u8_relaxed
from ..types import atomic_load_u64_acquire
from ..types import atomic_store_i64_relaxed
from ..types import atomic_store_ptr_relaxed
from ..types import atomic_store_u8_relaxed
from ..types import atomic_store_u64_relaxed
from ..types import bool_
from ..types import cpy
from ..types import cstr
from ..types import f64
from ..types import f64_bits
from ..types import i32
from ..types import i64
from ..types import likely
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
from ..types import sr_steal
from ..types import stack_alloc
from ..types import store_f64
from ..types import store_i64
from ..types import store_ptr
from ..types import store_sr
from ..types import store_u8
from ..types import store_u32
from ..types import store_u64
from ..types import stub_call
from ..types import u8
from ..types import u32
from ..types import u64
from ..types import unlikely
from .runtime import ll_sr_as_object_steal
from .runtime import ll_sr_close


if ta.TYPE_CHECKING:
    from ..compiler import StubRegistry


##
# Layout, type & immortal-singleton constants


NONE_ADDR: int = LL['none_addr']
TRUE_ADDR: int = LL['true_addr']
FALSE_ADDR: int = LL['false_addr']
TYPE_ERROR_ADDR: int = id(TypeError)
EMPTY_STR_ADDR: int = id('')

INT_TYPE_ADDR: int = LONG['int_type_addr']
FLOAT_TYPE_ADDR: int = id(float)
UNICODE_TYPE_ADDR: int = OBJ.unicode_type_addr
BYTES_TYPE_ADDR: int = OBJ.bytes_type_addr
BYTES_SVAL_OFF: int = LL['bytes_sval_offset']
BYTEARRAY_TYPE_ADDR: int = OBJ.bytearray_type_addr
BOOL_TYPE_ADDR: int = OBJ.bool_type_addr
NONE_TYPE_ADDR: int = OBJ.none_type_addr
COMPLEX_TYPE_ADDR: int = LL['complex_type_addr']
RANGE_TYPE_ADDR: int = LL['range_type_addr']
RANGEITER_TYPE_ADDR: int = OBJ.rangeiter_type_addr
TUPLEITER_TYPE_ADDR: int = OBJ.tupleiter_type_addr
LISTITER_TYPE_ADDR: int = OBJ.listiter_type_addr
_ARR_LAY = array_layout()
ARR_ITER_VALID: int = 1 if _ARR_LAY.valid else 0
ARR_ITER_INDEX_OFF: int = _ARR_LAY.arrayiter_index_offset
ARRAYITER_TYPE_ADDR: int = id(type(iter(array.array('i'))))
PY_SSIZE_T_MAX: int = ScalarInt((1 << 63) - 1)
COMPACT_INT_LIMIT: int = ScalarInt(1 << 59)
ENUM_TYPE_ADDR: int = LL['enum_type_addr']
ZIP_TYPE_ADDR: int = id(zip)
_STRICT_KWNAMES: tuple[str, ...] = ('strict',)
STRICT_KWNAMES_ADDR: int = id(_STRICT_KWNAMES)
REVERSED_TYPE_ADDR: int = LL['reversed_type_addr']
LISTREVITER_TYPE_ADDR: int = LL['list_reviter_type_addr']
CALLITER_TYPE_ADDR: int = LL['calliter_type_addr']
LIST_TYPE_ADDR: int = OBJ.list_type_addr
TUPLE_TYPE_ADDR: int = OBJ.tuple_type_addr
DICT_TYPE_ADDR: int = OBJ.dict_type_addr
SET_TYPE_ADDR: int = LL['set_type_addr']
FROZENSET_TYPE_ADDR: int = LL['frozenset_type_addr']
METHOD_TYPE_ADDR: int = OBJ.method_type_addr
CFUNCTION_TYPE_ADDR: int = OBJ.builtin_function_type_addr
WEAKREF_TYPE_ADDR: int = OBJ.weakref_type_addr
SLICE_TYPE_ADDR: int = ROTE['slice_type_addr']
GEN_TYPE_ADDR: int = LL['gen_type_addr']
CORO_TYPE_ADDR: int = LL['coro_type_addr']
FUNC_TYPE_ADDR: int = OBJ.function_type_addr
CELL_TYPE_ADDR: int = LL['cell_type_addr']
CONTEXT_TOKEN_TYPE_ADDR: int = LL['context_token_type_addr']
BASEOBJECT_TYPE_ADDR: int = LL['baseobject_type_addr']
DICT_KEYS_TYPE_ADDR: int = LL['dict_keys_type_addr']
DICT_ITEMS_TYPE_ADDR: int = LL['dict_items_type_addr']
DICT_VALUES_TYPE_ADDR: int = LL['dict_values_type_addr']
DICT_KEYITER_TYPE_ADDR: int = LL['dict_keyiter_type_addr']
DICT_VALUEITER_TYPE_ADDR: int = LL['dict_valueiter_type_addr']
DICT_ITEMITER_TYPE_ADDR: int = LL['dict_itemiter_type_addr']
UNICODEITER_TYPE_ADDR: int = LL['unicodeiter_type_addr']
UNICODE_ASCII_ITER_TYPE_ADDR: int = LL['unicode_ascii_iter_type_addr']
SENTINEL_TYPE_ADDR: int = OBJ.sentinel_type_addr
STRUCT_DEALLOC_POD_ADDR: int = LL['struct_dealloc_pod_addr']
SUBTYPE_DEALLOC_ADDR: int = LL['subtype_dealloc_addr']
BASEOBJECT_TP_FREE_ADDR: int = LL['baseobject_tp_free_addr']
TUPLE_TP_FREE_ADDR: int = LL['tuple_tp_free_addr']

OBJECT_SIZE: int = LL['object_size']
TUPLE_BASICSIZE: int = LL['tuple_basicsize']
UNICODE_BASICSIZE: int = LL['unicode_basicsize']
BYTES_BASICSIZE: int = LL['bytes_basicsize']
INT_BASICSIZE: int = LL['int_basicsize']
TPFLAGS_HAVE_GC: int = LL['tpflags_have_gc']
TPFLAGS_ITEMS_AT_END: int = LL['tpflags_items_at_end']
MEMBERDEF_SIZE: int = LL['memberdef_size']
PY_T_OBJECT_EX: int = LL['py_t_object_ex']
PY_READONLY: int = LL['py_readonly']
PY_RELATIVE_OFFSET: int = LL['py_relative_offset']
PY_AFTER_ITEMS: int = LL['py_after_items']
TPFLAGS_HEAPTYPE: int = ROTE['tpflags_heaptype']
TPFLAGS_MANAGED_DICT: int = ROTE['tpflags_managed_dict']
TPFLAGS_INLINE_VALUES: int = ROTE['tpflags_inline_values']
GC_BITS_DEFERRED: int = OBJ.gc_bits_deferred
MANAGED_DICT_OFF: int = LL['managed_dict_offset']
DICTVALUES_VALUES_OFF: int = LL['dictvalues_values_offset']
DICT_WATCHER_MASK: int = LL['dict_watcher_mask']
DICT_KEYS_GENERAL: int = LL['dict_keys_general']
DICTKEYS_INDICES_OFF: int = LL['dictkeys_indices_offset']
DICT_KEY_ENTRY_SIZE: int = LL['dict_key_entry_size']
DICT_KEY_ENTRY_KEY_OFF: int = LL['dict_key_entry_key_offset']
DICT_KEY_ENTRY_VAL_OFF: int = LL['dict_key_entry_value_offset']
DICT_UNICODE_ENTRY_SIZE: int = LL['dict_unicode_entry_size']
DICT_UNICODE_ENTRY_VAL_OFF: int = LL['dict_unicode_entry_value_offset']
DICTVIEW_DICT_OFF: int = LL['dictview_dict_offset']
SETENTRY_SIZE: int = LL['setentry_size']
SETENTRY_KEY_OFF: int = LL['setentry_key_offset']
SET_DUMMY_ADDR: int = LL['set_dummy_addr']
METHOD_FUNC_OFF: int = OBJ.method_func_offset
METHOD_SELF_OFF: int = OBJ.method_self_offset
METHOD_WEAKREFLIST_OFF: int = LL['method_weakreflist_offset']
CFUNCTION_SELF_OFF: int = OBJ.cfunction_self_offset
CFUNCTION_MODULE_OFF: int = LL['cfunction_module_offset']
CFUNCTION_WEAKREFLIST_OFF: int = LL['cfunction_weakreflist_offset']
WEAKREF_CALLBACK_OFF: int = LL['weakref_callback_offset']
WEAKREF_LOCK_OFF: int = LL['weakref_lock_offset']
SLICE_START_OFF: int = LL['slice_start_offset']
SLICE_STOP_OFF: int = LL['slice_stop_offset']
SLICE_STEP_OFF: int = LL['slice_step_offset']
GEN_WEAKREFLIST_OFF: int = LL['gen_weakreflist_offset']
GEN_NAME_OFF: int = LL['gen_name_offset']
GEN_QUALNAME_OFF: int = LL['gen_qualname_offset']
GEN_ORIGIN_OFF: int = LL['gen_origin_offset']
GEN_FRAME_STATE_OFF: int = LL['gen_frame_state_offset']
GEN_IFRAME_OFF: int = LL['gen_iframe_offset']
GEN_EXC_VALUE_OFF: int = LL['gen_exc_state_offset'] + LL['exc_item_value_offset']
CELL_REF_OFF: int = OBJ.cell_ref_offset
TOKEN_CTX_OFF: int = LL['token_ctx_offset']
TOKEN_VAR_OFF: int = LL['token_var_offset']
TOKEN_OLDVAL_OFF: int = LL['token_oldval_offset']
FUNC_CODE_OFF: int = OBJ.function_code_offset
FUNC_GLOBALS_OFF: int = OBJ.function_globals_offset
FUNC_BUILTINS_OFF: int = OBJ.function_builtins_offset
FUNC_DEFAULTS_OFF: int = OBJ.function_defaults_offset
FUNC_KWDEFAULTS_OFF: int = OBJ.function_kwdefaults_offset
FUNC_CLOSURE_OFF: int = OBJ.function_closure_offset
FUNC_NAME_OFF: int = LL['function_name_offset']
FUNC_QUALNAME_OFF: int = LL['function_qualname_offset']
FUNC_DOC_OFF: int = LL['function_doc_offset']
FUNC_DICT_OFF: int = LL['function_dict_offset']
FUNC_WEAKREFLIST_OFF: int = LL['function_weakreflist_offset']
FUNC_MODULE_OFF: int = LL['function_module_offset']
FUNC_ANNOTATIONS_OFF: int = LL['function_annotations_offset']
FUNC_ANNOTATE_OFF: int = LL['function_annotate_offset']
FUNC_TYPEPARAMS_OFF: int = LL['function_typeparams_offset']
TSTATE_INTERP_OFF: int = LL['tstate_interp_offset']
INTERP_ACTIVE_FUNC_WATCHERS_OFF: int = LL['interp_active_func_watchers_offset']
PAAL_FUNC_WATCHER_MASK_ADDR: int = LL['paal_func_watcher_mask_addr']
FRAME_EXEC_OFF: int = LL['frame_executable_offset']
FRAME_CLEARED: int = LL['frame_cleared']
TSTATE_REFCOUNTS_SIZE_OFF: int = LL['tstate_refcounts_size_offset']
HEAPTYPE_UNIQUE_ID_OFF: int = LL['heaptype_unique_id_offset']
IMMORTAL_LOCAL: int = ScalarInt(OBJ.immortal_refcnt_local)
STACKREF_NULL: int = OBJ.stackref_null
STACKREF_TAG_REFCNT: int = OBJ.stackref_tag_refcnt

check.state(OBJ.ob_tid_offset == 0)
check.state(OBJ.ob_ref_local_offset == 12)
check.state(OBJ.ob_ref_shared_offset == 16)
check.state(OBJ.ob_type_offset == 24)

LONG_BOTH_COMPACT_LIMIT: int = LONG['both_compact_limit']
LONG_THREE_DIGIT_LIMIT: int = 3 * (LONG_BOTH_COMPACT_LIMIT // 2)
LONG_SIGN_MASK: int = LONG['sign_mask']
LONG_TAG_OFF: int = LONG['tag_offset']
LONG_DIGIT_OFF: int = LONG['digit_offset']
FLOAT_FVAL_OFF: int = FLOAT['fval_offset']
OB_GC_BITS_OFF: int = OBJ.ob_gc_bits_offset
OB_REF_SHARED_OFF: int = OBJ.ob_ref_shared_offset
GC_BITS_TRACKED: int = LL['gc_bits_tracked']
EMPTY_TUPLE_ADDR: int = id(())

TSTATE_FREELISTS_FLOATS_OFF: int = LL['tstate_freelists_floats_offset']
TSTATE_FREELISTS_INTS_OFF: int = LL['tstate_freelists_ints_offset']
TSTATE_FREELISTS_TUPLES_OFF: int = LL['tstate_freelists_tuples_offset']
TSTATE_FREELISTS_LISTS_OFF: int = LL['tstate_freelists_lists_offset']
TSTATE_FREELISTS_DICTS_OFF: int = LL['tstate_freelists_dicts_offset']
FREELIST_SIZE_OFF: int = LL['freelist_size_offset']
FREELIST_STRUCT_SIZE: int = LL['freelist_struct_size']
FLOATS_MAXFREELIST: int = LL['floats_maxfreelist']
INTS_MAXFREELIST: int = LL['ints_maxfreelist']
TUPLE_MAXSAVESIZE: int = LL['tuple_maxsavesize']
LISTS_MAXFREELIST: int = LL['lists_maxfreelist']
DICT_EMPTY_KEYS_ADDR: int = LL['dict_empty_keys_addr']
FREELIST_FAST_OK: int = LL['freelist_fast_ok']
REF_TRACER_FUNC_ADDR: int = LL['ref_tracer_func_addr']

SMALL_INT_ZERO_ADDR: int = OBJ.small_int_zero_addr
SMALL_INT_STRIDE: int = OBJ.small_int_stride
SMALL_INT_NEG: int = OBJ.small_int_neg_count

ASCII_OBJECT_SIZE: int = OBJ.ascii_object_size
UNICODE_COMPACT_ASCII_MASK: int = OBJ.unicode_compact_ascii_mask
UNICODE_COMPACT_ASCII_VALUE: int = OBJ.unicode_compact_ascii_value

DICT_VALUES_ADDR: int = id(dict.values)
DICT_ITEMS_ADDR: int = id(dict.items)
FROZENDICT_VALUES_ADDR: int = id(frozendict.values)
FROZENDICT_ITEMS_ADDR: int = id(frozendict.items)


def _probe_dictiter_offsets() -> tuple[int, int, int, int, int]:
    d = {1: 10, 2: 20, 3: 30}
    it = iter(d.items())
    sz = it.__sizeof__()
    before = {off: ct.c_int64.from_address(id(it) + off).value for off in range(24, sz, 8)}
    next(it)
    after = {off: ct.c_int64.from_address(id(it) + off).value for off in range(24, sz, 8)}
    dict_off = used_off = pos_off = len_off = res_off = -1
    for off, bv in before.items():
        av = after[off]
        if bv == id(d) and av == id(d):
            dict_off = off

        elif bv == 0 and av == 1:
            pos_off = off

        elif bv == 3 and av == 3:
            used_off = off

        elif bv == 3 and av == 2:
            len_off = off

        elif bv > 0x10000 and av == bv:
            if ct.c_uint64.from_address(bv + OBJ.ob_type_offset).value == TUPLE_TYPE_ADDR:
                res_off = off

    if min(dict_off, used_off, pos_off, len_off, res_off) < 0:
        raise RuntimeError(f'failed to probe dictiter offsets: {(dict_off, used_off, pos_off, len_off, res_off)}')
    return dict_off, used_off, pos_off, len_off, res_off


DICTITER_DICT_OFF, DICTITER_USED_OFF, DICTITER_POS_OFF, DICTITER_LEN_OFF, DICTITER_RESULT_OFF = (
    _probe_dictiter_offsets()
)


def _probe_unicodeiter_seq_offset() -> int:
    s = ''.join(('a', 'b', 'c'))
    it = iter(s)
    sz = it.__sizeof__()
    for off in range(OBJECT_SIZE, sz, 8):
        if ct.c_uint64.from_address(id(it) + off).value == id(s):
            return off
    raise RuntimeError('failed to probe unicodeiter it_seq offset')


UNICODEITER_SEQ_OFF: int = _probe_unicodeiter_seq_offset()


def _probe_sre_match_layout() -> tuple[int, int, int, int]:
    pat = re.compile('a')
    s = ''.join(('a', 'b'))
    m = pat.match(s)
    if m is None:
        raise RuntimeError('failed to create probe re.Match')
    tp_addr = id(type(m))
    sz = m.__sizeof__()
    str_off = pat_off = -1
    for off in range(OBJECT_SIZE, sz, 8):
        val = ct.c_uint64.from_address(id(m) + off).value
        if val == id(s):
            str_off = off
        elif val == id(pat):
            pat_off = off
    if str_off < 0 or pat_off != str_off + 16:
        raise RuntimeError(f'unexpected re.Match layout: {(str_off, pat_off)}')
    regs_off = str_off + 8
    check.state(ct.c_uint64.from_address(id(m) + regs_off).value == 0)
    return tp_addr, str_off, regs_off, pat_off


SRE_MATCH_TYPE_ADDR, SRE_MATCH_STRING_OFF, SRE_MATCH_REGS_OFF, SRE_MATCH_PATTERN_OFF = _probe_sre_match_layout()


def _probe_calliter_offsets() -> tuple[int, int]:
    def fn() -> int:
        return 1

    sent = object()
    it = iter(fn, sent)
    sz = it.__sizeof__()
    fn_off = sent_off = -1
    for off in range(OBJECT_SIZE, sz, 8):
        val = ct.c_uint64.from_address(id(it) + off).value
        if val == id(fn):
            fn_off = off
        elif val == id(sent):
            sent_off = off
    if fn_off < 0 or sent_off < 0:
        raise RuntimeError(f'failed to probe calliter offsets: {(fn_off, sent_off)}')
    return fn_off, sent_off


CALLITER_CALLABLE_OFF, CALLITER_SENTINEL_OFF = _probe_calliter_offsets()


def _probe_enum_offsets() -> tuple[int, int, int]:
    it = iter([1, 2])
    big = 1 << 100
    en = enumerate(it, big)
    refs = {id(r): r for r in gc.get_referents(en)}
    sz = en.__sizeof__()
    sit_off = res_off = long_off = -1
    for off in range(OBJECT_SIZE, sz, 8):
        val = ct.c_uint64.from_address(id(en) + off).value
        if val == id(it):
            sit_off = off
        elif val == id(big):
            long_off = off
        elif val in refs and type(refs[val]) is tuple:
            res_off = off
    if min(sit_off, res_off, long_off) < 0:
        raise RuntimeError(f'failed to probe enum offsets: {(sit_off, res_off, long_off)}')
    return sit_off, res_off, long_off


ENUM_SIT_OFF, ENUM_RESULT_OFF, ENUM_LONGINDEX_OFF = _probe_enum_offsets()


def _probe_reviter_seq_offsets() -> tuple[int, int]:
    tup = (10, 20)
    rt = reversed(tup)
    lst = [10, 20]
    rl = reversed(lst)
    rt_off = rl_off = -1
    for off in range(OBJECT_SIZE, rt.__sizeof__(), 8):
        if ct.c_uint64.from_address(id(rt) + off).value == id(tup):
            rt_off = off
    for off in range(OBJECT_SIZE, rl.__sizeof__(), 8):
        if ct.c_uint64.from_address(id(rl) + off).value == id(lst):
            rl_off = off
    if rt_off < 0 or rl_off < 0:
        raise RuntimeError(f'failed to probe reviter offsets: {(rt_off, rl_off)}')
    return rt_off, rl_off


REVERSED_SEQ_OFF, LISTREVITER_SEQ_OFF = _probe_reviter_seq_offsets()


def _probe_method_wrapper_layout() -> tuple[int, int, int]:
    probe_obj = object()
    mw = probe_obj.__repr__
    descr = object.__repr__
    sz = mw.__sizeof__()
    descr_off = self_off = -1
    for off in range(OBJECT_SIZE, sz, 8):
        val = ct.c_uint64.from_address(id(mw) + off).value
        if val == id(descr):
            descr_off = off
        elif val == id(probe_obj):
            self_off = off
    if descr_off < 0 or self_off < 0 or sz != OBJECT_SIZE + 16:
        raise RuntimeError(f'failed to probe method-wrapper offsets: {(descr_off, self_off, sz)}')
    return id(type(mw)), descr_off, self_off


METHOD_WRAPPER_TYPE_ADDR, MW_DESCR_OFF, MW_SELF_OFF = _probe_method_wrapper_layout()


def _probe_zip_layout() -> tuple[int, int, int]:
    z = zip([1, 2], [3, 4])
    refs = {id(r): r for r in gc.get_referents(z)}
    sz = z.__sizeof__()
    ittuple_off = result_off = -1
    for off in range(OBJECT_SIZE, sz, 8):
        val = ct.c_uint64.from_address(id(z) + off).value
        ref = refs.get(val)
        if type(ref) is tuple and len(ref) == 2:
            if ref[0] is None and ref[1] is None:
                result_off = off
            else:
                ittuple_off = off
    if ittuple_off < 0 or result_off < 0:
        raise RuntimeError(f'failed to probe zip offsets: {(ittuple_off, result_off)}')
    return id(zip), ittuple_off, result_off


ZIP_TYPE_ADDR, ZIP_ITTUPLE_OFF, ZIP_RESULT_OFF = _probe_zip_layout()


def _probe_accumulate_layout() -> tuple[int, int, int, int, int]:
    def binop(a: object, b: object) -> object:
        return a

    it = iter([1, 2])
    init = object()
    acc = itertools.accumulate(it, binop, initial=init)
    sz = acc.__sizeof__()
    it_off = binop_off = init_off = -1
    for off in range(OBJECT_SIZE, sz, 8):
        val = ct.c_uint64.from_address(id(acc) + off).value
        if val == id(it):
            it_off = off
        elif val == id(binop):
            binop_off = off
        elif val == id(init):
            init_off = off
    next(acc)
    total_off = -1
    for off in range(OBJECT_SIZE, sz, 8):
        if off not in (it_off, binop_off, init_off) and ct.c_uint64.from_address(id(acc) + off).value == id(init):
            total_off = off
    if min(total_off, it_off, binop_off, init_off) < 0:
        raise RuntimeError(f'failed to probe accumulate offsets: {(total_off, it_off, binop_off, init_off)}')
    return id(itertools.accumulate), total_off, it_off, binop_off, init_off


(
    ACCUMULATE_TYPE_ADDR,
    ACCUMULATE_TOTAL_OFF,
    ACCUMULATE_IT_OFF,
    ACCUMULATE_BINOP_OFF,
    ACCUMULATE_INITIAL_OFF,
) = _probe_accumulate_layout()


def _probe_chain_layout() -> tuple[int, int, int]:
    it1 = iter([1])
    it2 = iter([2])
    ch = itertools.chain(it1, it2)
    next(ch)
    refs = {id(r): r for r in gc.get_referents(ch)}
    sz = ch.__sizeof__()
    src_off = act_off = -1
    for off in range(OBJECT_SIZE, sz, 8):
        val = ct.c_uint64.from_address(id(ch) + off).value
        if val == id(it1):
            act_off = off
        elif val in refs and id(type(refs[val])) == TUPLEITER_TYPE_ADDR:
            src_off = off
    if src_off < 0 or act_off < 0:
        raise RuntimeError(f'failed to probe chain offsets: {(src_off, act_off)}')
    return id(itertools.chain), src_off, act_off


CHAIN_TYPE_ADDR, CHAIN_SOURCE_OFF, CHAIN_ACTIVE_OFF = _probe_chain_layout()


def _probe_dequeiter_layout() -> tuple[int, int]:
    dq = collections.deque([1, 2])
    di = iter(dq)
    sz = di.__sizeof__()
    dq_off = -1
    for off in range(OBJECT_SIZE, sz, 8):
        if ct.c_uint64.from_address(id(di) + off).value == id(dq):
            dq_off = off
    if dq_off < 0:
        raise RuntimeError('failed to probe _deque_iterator deque offset')
    return id(type(di)), dq_off


DEQUE_ITER_TYPE_ADDR, DEQUE_ITER_DEQUE_OFF = _probe_dequeiter_layout()


def _probe_setiter_offsets() -> tuple[int, int, int, int]:
    s = {10, 20, 30}
    it = iter(s)
    sz = it.__sizeof__()
    before = {off: ct.c_int64.from_address(id(it) + off).value for off in range(24, sz, 8)}
    next(it)
    after = {off: ct.c_int64.from_address(id(it) + off).value for off in range(24, sz, 8)}
    set_off = used_off = pos_off = len_off = -1
    for off, bv in before.items():
        av = after[off]
        if bv == id(s) and av == id(s):
            set_off = off
        elif bv == 0 and av > 0:
            pos_off = off
        elif bv == 3 and av == 3:
            used_off = off
        elif bv == 3 and av == 2:
            len_off = off

    if min(set_off, used_off, pos_off, len_off) < 0:
        raise RuntimeError(f'failed to probe setiter offsets: {(set_off, used_off, pos_off, len_off)}')
    return set_off, used_off, pos_off, len_off


SETITER_SET_OFF, SETITER_USED_OFF, SETITER_POS_OFF, SETITER_LEN_OFF = _probe_setiter_offsets()
SMALL_INT_SPAN: int = SMALL_INT_NEG + OBJ.small_int_pos_count
SMALL_INT_0_ADDR: int = OBJ.small_int_addr(0)

NAN_F64: float = float('nan')


##
# Tuple & list builders (stealing stackrefs for HIR + borrowing for generic opinfo)


# cpy: Include/internal/pycore_gc.h:_PyObject_GC_MAY_BE_TRACKED
@mir_inline
def _obj_may_be_tracked(item: ptr) -> bool_:
    tp: ptr = PyObj(item).ob_type
    if (PyType(tp).tp_flags & TPFLAGS_HAVE_GC) == 0:
        return False
    if tp == TUPLE_TYPE_ADDR:
        return (atomic_load_u8_relaxed(item, OB_GC_BITS_OFF) & u8(GC_BITS_TRACKED)) != u8(0)
    return True


# cpy: Include/internal/pycore_gc.h:_PyObject_GC_UNTRACK, Python/gc_free_threading.c:PyObject_GC_UnTrack
@mir_inline
def _gc_untrack_fresh(op: ptr) -> None:
    bits: u8 = atomic_load_u8_relaxed(op, OB_GC_BITS_OFF)
    atomic_store_u8_relaxed(op, OB_GC_BITS_OFF, bits & u8(~GC_BITS_TRACKED))


# cpy: Objects/tupleobject.c:tuple_alloc, Include/internal/pycore_freelist.h:_PyFreeList_Pop
# cpy: Objects/object.c:_Py_NewReference
@mir_inline
def _alloc_tuple_fast(tstate: ptr, n: i64, tid: u64) -> ptr:
    if n == 0:
        return EMPTY_TUPLE_ADDR
    if (
            FREELIST_FAST_OK != 0 and
            u64(n - 1) < u64(TUPLE_MAXSAVESIZE) and
            likely(load_ptr(REF_TRACER_FUNC_ADDR) == NULL)
    ):
        fl: ptr = tstate + TSTATE_FREELISTS_TUPLES_OFF + (n - 1) * FREELIST_STRUCT_SIZE
        op: ptr = load_ptr(fl)
        if likely(op != NULL):
            store_ptr(fl, load_ptr(op))
            store_i64(fl, FREELIST_SIZE_OFF, load_i64(fl, FREELIST_SIZE_OFF) - 1)
            atomic_store_u64_relaxed(op, 0, tid)
            atomic_store_u64_relaxed(op, 8, u64(1) << 32)
            atomic_store_i64_relaxed(op, 16, 0)
            PyTuple(op).ob_hash = -1
            return op
    return cpy.PyTuple_New(n)


# cpy: Objects/tupleobject.c:PyTuple_New, Include/cpython/tupleobject.h:PyTupleObject
# cpy: Include/internal/pycore_gc.h:_PyObject_GC_MAY_BE_TRACKED
@mir_fn
def ll_make_tuple_steal(values: ptr, n: i64, tstate: ptr, tid: u64) -> ptr:
    if unlikely(n == 0):
        return EMPTY_TUPLE_ADDR
    tup: ptr = _alloc_tuple_fast(tstate, n, tid)
    if unlikely(tup == NULL):
        return NULL
    t = PyTuple(tup)
    track: bool_ = False
    i: i64 = 0
    while i < n:
        item: ptr = sr_as_obj_steal(load_sr(values, i * 8), tid)
        if _obj_may_be_tracked(item):
            track = True
        t.ob_item[i] = item
        i += 1

    atomic_store_u8_relaxed(tup, OB_GC_BITS_OFF, u8(GC_BITS_TRACKED) if track else u8(0))
    return tup


# cpy: Objects/tupleobject.c:PyTuple_New, Include/cpython/tupleobject.h:PyTupleObject
# cpy: Include/internal/pycore_gc.h:_PyObject_GC_MAY_BE_TRACKED
@mir_fn
def ll_make_tuple1_steal(a0: sr, tstate: ptr, tid: u64) -> ptr:
    tup: ptr = _alloc_tuple_fast(tstate, 1, tid)
    if unlikely(tup == NULL):
        return NULL
    i0: ptr = sr_as_obj_steal(a0, tid)
    PyTuple(tup).ob_item[0] = i0
    atomic_store_u8_relaxed(tup, OB_GC_BITS_OFF, u8(GC_BITS_TRACKED) if _obj_may_be_tracked(i0) else u8(0))
    return tup


# cpy: Objects/tupleobject.c:PyTuple_New, Include/cpython/tupleobject.h:PyTupleObject
# cpy: Include/internal/pycore_gc.h:_PyObject_GC_MAY_BE_TRACKED
@mir_fn
def ll_make_tuple2_steal(a0: sr, a1: sr, tstate: ptr, tid: u64) -> ptr:
    tup: ptr = _alloc_tuple_fast(tstate, 2, tid)
    if unlikely(tup == NULL):
        return NULL
    t = PyTuple(tup)
    i0: ptr = sr_as_obj_steal(a0, tid)
    i1: ptr = sr_as_obj_steal(a1, tid)
    t.ob_item[0] = i0
    t.ob_item[1] = i1
    track: bool_ = _obj_may_be_tracked(i0) or _obj_may_be_tracked(i1)
    atomic_store_u8_relaxed(tup, OB_GC_BITS_OFF, u8(GC_BITS_TRACKED) if track else u8(0))
    return tup


# cpy: Objects/tupleobject.c:PyTuple_New, Include/cpython/tupleobject.h:PyTupleObject
# cpy: Include/internal/pycore_gc.h:_PyObject_GC_MAY_BE_TRACKED
@mir_fn
def ll_make_tuple3_steal(a0: sr, a1: sr, a2: sr, tstate: ptr, tid: u64) -> ptr:
    tup: ptr = _alloc_tuple_fast(tstate, 3, tid)
    if unlikely(tup == NULL):
        return NULL
    t = PyTuple(tup)
    i0: ptr = sr_as_obj_steal(a0, tid)
    i1: ptr = sr_as_obj_steal(a1, tid)
    i2: ptr = sr_as_obj_steal(a2, tid)
    t.ob_item[0] = i0
    t.ob_item[1] = i1
    t.ob_item[2] = i2
    track: bool_ = _obj_may_be_tracked(i0) or _obj_may_be_tracked(i1) or _obj_may_be_tracked(i2)
    atomic_store_u8_relaxed(tup, OB_GC_BITS_OFF, u8(GC_BITS_TRACKED) if track else u8(0))
    return tup


# cpy: Objects/listobject.c:PyList_New, Include/internal/pycore_freelist.h:_PyFreeList_Pop
# cpy: Objects/object.c:_Py_NewReference
@mir_fn
def ll_new_empty_list(tstate: ptr, tid: u64) -> ptr:
    if FREELIST_FAST_OK != 0 and likely(load_ptr(REF_TRACER_FUNC_ADDR) == NULL):
        fl: ptr = tstate + TSTATE_FREELISTS_LISTS_OFF
        op: ptr = load_ptr(fl)
        if likely(op != NULL):
            store_ptr(fl, load_ptr(op))
            store_i64(fl, FREELIST_SIZE_OFF, load_i64(fl, FREELIST_SIZE_OFF) - 1)
            atomic_store_u64_relaxed(op, 0, tid)
            atomic_store_u64_relaxed(op, 8, u64(1) << 32)
            atomic_store_u8_relaxed(op, OB_GC_BITS_OFF, u8(GC_BITS_TRACKED))
            atomic_store_i64_relaxed(op, 16, 0)
            l_obj = PyList(op)
            l_obj.ob_size = 0
            l_obj.ob_item = NULL
            l_obj.allocated = 0
            return op
    return cpy.PyList_New(0)


# cpy: Objects/dictobject.c:PyDict_New, Objects/dictobject.c:new_dict_impl
# cpy: Include/internal/pycore_freelist.h:_PyFreeList_Pop, Objects/object.c:_Py_NewReference
@mir_fn
def ll_new_empty_dict(tstate: ptr, tid: u64) -> ptr:
    if FREELIST_FAST_OK != 0 and likely(load_ptr(REF_TRACER_FUNC_ADDR) == NULL):
        fl: ptr = tstate + TSTATE_FREELISTS_DICTS_OFF
        mp: ptr = load_ptr(fl)
        if likely(mp != NULL):
            store_ptr(fl, load_ptr(mp))
            store_i64(fl, FREELIST_SIZE_OFF, load_i64(fl, FREELIST_SIZE_OFF) - 1)
            atomic_store_u64_relaxed(mp, 0, tid)
            atomic_store_u64_relaxed(mp, 8, u64(1) << 32)
            atomic_store_u8_relaxed(mp, OB_GC_BITS_OFF, u8(GC_BITS_TRACKED))
            atomic_store_i64_relaxed(mp, 16, 0)
            d = PyDict(mp)
            d.ma_keys = ptr(DICT_EMPTY_KEYS_ADDR)
            d.ma_values = NULL
            d.ma_used = 0
            d.ma_watcher_tag = u64(0)
            return mp
    return cpy.PyDict_New()


# cpy: Objects/listobject.c:PyList_New, Include/cpython/listobject.h:PyListObject
@mir_fn
def ll_make_list_steal(values: ptr, n: i64, tid: u64) -> ptr:
    lst: ptr = cpy.PyList_New(n)
    if unlikely(lst == NULL):
        return NULL
    items: ptr = PyList(lst).ob_item
    i: i64 = 0
    while i < n:
        store_ptr(items, i * 8, sr_as_obj_steal(load_sr(values, i * 8), tid))
        i += 1

    return lst


# cpy: Python/bytecodes.c:BUILD_LIST, Objects/listobject.c:PyList_New
@mir_fn
def ll_build_list(values: ptr, oparg: i32) -> ptr:
    n: i64 = i64(oparg)
    lst: ptr = cpy.PyList_New(n)
    if unlikely(lst == NULL):
        return NULL
    items: ptr = PyList(lst).ob_item
    i: i64 = 0
    while i < n:
        elem: ptr = sr_as_obj_borrow(load_sr(values, i * 8))
        cpy.Py_IncRef(elem)
        store_ptr(items, i * 8, elem)
        i += 1

    return lst


# cpy: Python/bytecodes.c:BUILD_TUPLE, Objects/tupleobject.c:PyTuple_New
# cpy: Include/internal/pycore_gc.h:_PyObject_GC_MAY_BE_TRACKED
@mir_fn
def ll_build_tuple(values: ptr, oparg: i32) -> ptr:
    n: i64 = i64(oparg)
    tup: ptr = cpy.PyTuple_New(n)
    if unlikely(tup == NULL):
        return NULL
    t = PyTuple(tup)
    track: bool_ = False
    i: i64 = 0
    while i < n:
        elem: ptr = sr_as_obj_borrow(load_sr(values, i * 8))
        if _obj_may_be_tracked(elem):
            track = True
        cpy.Py_IncRef(elem)
        t.ob_item[i] = elem
        i += 1

    if not track and n != 0:
        _gc_untrack_fresh(tup)
    return tup


# cpy: Python/bytecodes.c:BUILD_SET, Objects/setobject.c:PySet_New, Objects/setobject.c:PySet_Add
@mir_fn
def ll_build_set(values: ptr, oparg: i32) -> ptr:
    n: i64 = i64(oparg)
    s: ptr = cpy.PySet_New(NULL)
    if unlikely(s == NULL):
        return NULL
    i: i64 = 0
    while i < n:
        elem: ptr = sr_as_obj_borrow(load_sr(values, i * 8))
        if unlikely(cpy.PySet_Add(s, elem) < 0):
            cpy.Py_DecRef(s)
            return NULL

        i += 1

    return s


# cpy: Python/bytecodes.c:BUILD_MAP, Objects/dictobject.c:_PyDict_NewPresized
# cpy: Objects/dictobject.c:PyDict_SetItem
@mir_fn
def ll_build_map(values: ptr, oparg: i32) -> ptr:
    n: i64 = i64(oparg)
    m: ptr = cpy.PyDict_New()
    if unlikely(m == NULL):
        return NULL
    i: i64 = 0
    while i < n:
        k: ptr = sr_as_obj_borrow(load_sr(values, i * 16))
        v: ptr = sr_as_obj_borrow(load_sr(values, i * 16 + 8))
        if unlikely(cpy.PyDict_SetItem(m, k, v) < 0):
            cpy.Py_DecRef(m)
            return NULL

        i += 1

    return m


# cpy: Python/bytecodes.c:BUILD_SLICE, Objects/sliceobject.c:PySlice_New
@mir_fn
def ll_build_slice_obj(args: ptr, oparg: i32) -> ptr:
    start: ptr = sr_as_obj_borrow(load_sr(args, 0))
    stop: ptr = sr_as_obj_borrow(load_sr(args, 8))
    step: ptr = sr_as_obj_borrow(load_sr(args, 16)) if oparg == 3 else NULL
    return cpy.PySlice_New(start, stop, step)


# cpy: Include/cpython/unicodeobject.h:PyASCIIObject
@mir_inline
def _copy_ascii(dst: ptr, src: ptr, n: i64) -> None:
    if likely(n <= 16):
        j: i64 = 0
        while j < n:
            store_u8(dst, j, load_u8(src, j))
            j += 1
    else:
        cpy.memcpy(dst, src, u64(n))


# cpy: Objects/longobject.c:long_to_decimal_string, Objects/unicodeobject.c:PyUnicode_New
# cpy: Include/cpython/unicodeobject.h:PyASCIIObject
@mir_fn
def ll_i64_to_str(v: i64) -> ptr:
    off: i64 = v - SMALL_INT_STR_MIN
    if likely(u64(off) < u64(SMALL_INT_STR_COUNT)):
        s: ptr = load_ptr(ptr(SMALL_INT_STRS_ITEMS_ADDR), off * 8)
        cpy.Py_IncRef(s)
        return s

    buf: ptr = stack_alloc(24)
    neg: bool_ = v < 0
    uv: u64 = u64(0) - u64(v) if neg else u64(v)
    pos: i64 = 24
    while uv != u64(0):
        pos -= 1
        q: u64 = uv // u64(10)
        rem: u64 = uv - q * u64(10)
        store_u8(buf, pos, u8(rem + u64(48)))
        uv = q

    if neg:
        pos -= 1
        store_u8(buf, pos, u8(45))

    ndigits: i64 = 24 - pos
    out: ptr = cpy.PyUnicode_New(ndigits, i32(127))
    if unlikely(out == NULL):
        return NULL
    _copy_ascii(out + ASCII_OBJECT_SIZE, buf + pos, ndigits)
    return out


# cpy: Objects/longobject.c:long_to_decimal_string, Include/cpython/longintrepr.h:_PyLongValue
@mir_inline
def _int_to_str_inline(value: ptr) -> ptr:
    tag: u64 = PyLong(value).lv_tag
    if likely(tag < u64(LONG_BOTH_COMPACT_LIMIT)):
        sign: u64 = tag & u64(LONG_SIGN_MASK)
        d0: i64 = i64(PyLong(value).ob_digit[0])
        v: i64 = 0 if sign == u64(1) else (-d0 if sign == u64(2) else d0)
        off: i64 = v - SMALL_INT_STR_MIN
        if likely(u64(off) < u64(SMALL_INT_STR_COUNT)):
            s: ptr = load_ptr(ptr(SMALL_INT_STRS_ITEMS_ADDR), off * 8)
            cpy.Py_IncRef(s)
            return s

        return stub_call(ll_i64_to_str, v)

    if tag < u64(LONG_THREE_DIGIT_LIMIT):
        sign2: u64 = tag & u64(LONG_SIGN_MASK)
        mag: i64 = i64(PyLong(value).ob_digit[0]) | (i64(PyLong(value).ob_digit[1]) << 30)
        v2: i64 = -mag if sign2 == u64(2) else mag
        return stub_call(ll_i64_to_str, v2)

    return cpy.PyObject_Str(value)


# cpy: Objects/longobject.c:long_to_decimal_string, Objects/object.c:PyObject_Str
@mir_fn
def ll_int_to_str(value: ptr) -> ptr:
    return _int_to_str_inline(value)


# cpy: Objects/unicodeobject.c:PyUnicode_Concat, Objects/unicodeobject.c:PyUnicode_New
# cpy: Include/cpython/unicodeobject.h:PyASCIIObject
@mir_fn
def ll_str_concat2(a: ptr, b: ptr) -> ptr:
    ua = PyUnicode(a)
    ub = PyUnicode(b)
    if likely(
            (ua.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE) and
            (ub.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE),
    ):
        la: i64 = ua.length
        lb: i64 = ub.length
        if la == 0:
            cpy.Py_IncRef(b)
            return b

        if lb == 0:
            cpy.Py_IncRef(a)
            return a

        tot: i64 = la + lb
        if likely(tot >= 0):
            out: ptr = cpy.PyUnicode_New(tot, i32(127))
            if unlikely(out == NULL):
                return NULL
            dst: ptr = out + ASCII_OBJECT_SIZE
            _copy_ascii(dst, a + ASCII_OBJECT_SIZE, la)
            _copy_ascii(dst + la, b + ASCII_OBJECT_SIZE, lb)
            return out

    return cpy.PyUnicode_Concat(a, b)


# cpy: Objects/unicodeobject.c:PyUnicode_Concat, Objects/unicodeobject.c:PyUnicode_New
# cpy: Include/cpython/unicodeobject.h:PyASCIIObject
@mir_fn
def ll_str_concat3(a: ptr, b: ptr, c: ptr) -> ptr:
    ua = PyUnicode(a)
    ub = PyUnicode(b)
    uc = PyUnicode(c)
    if likely(
            (ua.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE) and
            (ub.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE) and
            (uc.state & u32(UNICODE_COMPACT_ASCII_MASK)) == u32(UNICODE_COMPACT_ASCII_VALUE),
    ):
        la: i64 = ua.length
        lb: i64 = ub.length
        lc: i64 = uc.length
        tot: i64 = la + lb + lc
        if tot == 0:
            cpy.Py_IncRef(EMPTY_STR_ADDR)
            return EMPTY_STR_ADDR

        if likely(tot > 0 and tot >= la and tot >= lb and tot >= lc):
            out: ptr = cpy.PyUnicode_New(tot, i32(127))
            if unlikely(out == NULL):
                return NULL
            dst: ptr = out + ASCII_OBJECT_SIZE
            _copy_ascii(dst, a + ASCII_OBJECT_SIZE, la)
            _copy_ascii(dst + la, b + ASCII_OBJECT_SIZE, lb)
            _copy_ascii(dst + la + lb, c + ASCII_OBJECT_SIZE, lc)
            return out

    items: ptr = stack_alloc(24)
    store_ptr(items, 0, a)
    store_ptr(items, 8, b)
    store_ptr(items, 16, c)
    return cpy.PyUnicode_JoinArray(EMPTY_STR_ADDR, items, 3)


# cpy: Objects/unicodeobject.c:_PyUnicode_JoinArray, Objects/unicodeobject.c:PyUnicode_New
# cpy: Include/cpython/unicodeobject.h:PyASCIIObject
@mir_fn
def ll_str_join_arr(items: ptr, n: i64) -> ptr:
    tot: i64 = 0
    i: i64 = 0
    all_ascii: bool_ = True
    while i < n:
        s: ptr = load_ptr(items, i * 8)
        us = PyUnicode(s)
        if unlikely((us.state & u32(UNICODE_COMPACT_ASCII_MASK)) != u32(UNICODE_COMPACT_ASCII_VALUE)):
            all_ascii = False
            break

        slen: i64 = us.length
        nxt: i64 = tot + slen
        if unlikely(nxt < tot):
            all_ascii = False
            break

        tot = nxt
        i += 1

    if likely(all_ascii):
        if tot == 0:
            cpy.Py_IncRef(EMPTY_STR_ADDR)
            return EMPTY_STR_ADDR

        out: ptr = cpy.PyUnicode_New(tot, i32(127))
        if unlikely(out == NULL):
            return NULL
        dst: ptr = out + ASCII_OBJECT_SIZE
        k: i64 = 0
        while k < n:
            s2: ptr = load_ptr(items, k * 8)
            slen2: i64 = PyUnicode(s2).length
            _copy_ascii(dst, s2 + ASCII_OBJECT_SIZE, slen2)
            dst = dst + slen2
            k += 1

        return out

    return cpy.PyUnicode_JoinArray(EMPTY_STR_ADDR, items, n)


# cpy: Python/bytecodes.c:BUILD_STRING, Objects/unicodeobject.c:_PyUnicode_JoinArray
# cpy: Include/cpython/unicodeobject.h:PyASCIIObject
@mir_fn
def ll_build_string(pieces: ptr, oparg: i32) -> ptr:
    n: i64 = i64(oparg)
    tot: i64 = 0
    i: i64 = 0
    all_ascii: bool_ = True
    while i < n:
        s: ptr = sr_as_obj_borrow(load_sr(pieces, i * 8))
        if unlikely(PyObj(s).ob_type != UNICODE_TYPE_ADDR):
            all_ascii = False
            break

        us = PyUnicode(s)
        if unlikely((us.state & u32(UNICODE_COMPACT_ASCII_MASK)) != u32(UNICODE_COMPACT_ASCII_VALUE)):
            all_ascii = False
            break

        slen: i64 = us.length
        nxt: i64 = tot + slen
        if unlikely(nxt < tot):
            all_ascii = False
            break

        tot = nxt
        i += 1

    if likely(all_ascii):
        if tot == 0:
            cpy.Py_IncRef(EMPTY_STR_ADDR)
            return EMPTY_STR_ADDR

        out: ptr = cpy.PyUnicode_New(tot, i32(127))
        if unlikely(out == NULL):
            return NULL
        dst: ptr = out + ASCII_OBJECT_SIZE
        k: i64 = 0
        while k < n:
            s2: ptr = sr_as_obj_borrow(load_sr(pieces, k * 8))
            slen2: i64 = PyUnicode(s2).length
            _copy_ascii(dst, s2 + ASCII_OBJECT_SIZE, slen2)
            dst = dst + slen2
            k += 1

        return out

    stackbuf: ptr = stack_alloc(64)
    items: ptr = stackbuf
    if unlikely(n > 8):
        items = cpy.PyMem_Malloc(u64(n) * 8)
        if unlikely(items == NULL):
            return cpy.PyErr_NoMemory()

    j: i64 = 0
    while j < n:
        store_ptr(items, j * 8, sr_as_obj_borrow(load_sr(pieces, j * 8)))
        j += 1

    res: ptr = cpy.PyUnicode_JoinArray(EMPTY_STR_ADDR, items, n)
    if unlikely(items != stackbuf):
        cpy.PyMem_Free(items)
    return res


##
# Cold deopt materialization of virtual iterators (100% non-variadic C-API calls)


# cpy: Objects/abstract.c:PyObject_GetIter, Objects/listobject.c:list_iter, Objects/tupleobject.c:tuple_iter
# cpy: Objects/bytesobject.c:PyBytes_FromStringAndSize, Objects/unicodeobject.c:PyUnicode_Substring
# cpy: Modules/arraymodule.c:arrayiterobject
@mir_fn
def ll_make_seq_iter_steal(seq_ref: sr, idx: i64) -> ptr:
    seq: ptr = stub_call(ll_sr_as_object_steal, seq_ref)
    if PyObj(seq).ob_type == BYTES_TYPE_ADDR:
        sz_b: i64 = PyBytes(seq).ob_size
        rem: ptr = (
            cpy.PyBytes_FromStringAndSize(seq + BYTES_SVAL_OFF + idx, sz_b - idx)
            if (idx >= 0 and idx < sz_b) else cpy.PyBytes_FromStringAndSize(NULL, 0)
        )
        cpy.Py_DecRef(seq)
        if unlikely(rem == NULL):
            return NULL
        it_b: ptr = cpy.PyObject_GetIter(rem)
        cpy.Py_DecRef(rem)
        return it_b

    if PyObj(seq).ob_type == UNICODE_TYPE_ADDR:
        sz_u: i64 = PyUnicode(seq).length
        rem_u: ptr = (
            cpy.PyUnicode_Substring(seq, idx, sz_u)
            if (idx >= 0 and idx < sz_u) else cpy.PyUnicode_Substring(seq, 0, 0)
        )
        cpy.Py_DecRef(seq)
        if unlikely(rem_u == NULL):
            return NULL
        it_u: ptr = cpy.PyObject_GetIter(rem_u)
        cpy.Py_DecRef(rem_u)
        return it_u

    it: ptr = cpy.PyObject_GetIter(seq)
    cpy.Py_DecRef(seq)
    if unlikely(it == NULL):
        return NULL
    tp: ptr = PyObj(it).ob_type
    if tp == TUPLEITER_TYPE_ADDR:
        tit = PyTupleIter(it)
        sz: i64 = PyTuple(tit.it_seq).ob_size
        tit.it_index = sz if (idx < 0 or idx > sz) else idx

    elif tp == LISTITER_TYPE_ADDR:
        lit = PyListIter(it)
        lit.it_index = -1 if idx < 0 else idx

    elif tp == RANGEITER_TYPE_ADDR:
        rit = PyRangeIter(it)
        rlen: i64 = rit.len
        if idx < 0 or idx >= rlen:
            rit.len = 0
        else:
            rit.start = rit.start + idx * rit.step
            rit.len = rlen - idx

    elif ARR_ITER_VALID == 1 and tp == ARRAYITER_TYPE_ADDR:
        if idx < 0:
            store_i64(it, ARR_ITER_INDEX_OFF, PY_SSIZE_T_MAX)
            exhaust: ptr = cpy.PyIter_Next(it)
            if unlikely(exhaust != NULL):
                cpy.Py_DecRef(exhaust)
        else:
            store_i64(it, ARR_ITER_INDEX_OFF, idx)

    return it


# cpy: Objects/unicodeobject.c:PyUnicode_Substring
@mir_fn
def ll_str_iter_next_char(seq: ptr, idx: i64) -> ptr:
    return cpy.PyUnicode_Substring(seq, idx, idx + 1)


# cpy: Objects/listobject.c:PyList_GetSlice, Objects/listobject.c:list_iter
# cpy: Include/internal/pycore_list.h:_PyListIterObject
@mir_fn
def ll_make_list_slice_iter_steal(seq_ref: sr, idx: i64, end: i64) -> ptr:
    seq: ptr = stub_call(ll_sr_as_object_steal, seq_ref)
    sliced: ptr = cpy.PyList_GetSlice(seq, idx, end) if (idx >= 0 and idx < end) else cpy.PyList_New(0)
    cpy.Py_DecRef(seq)
    if unlikely(sliced == NULL):
        return NULL
    it: ptr = cpy.PyObject_GetIter(sliced)
    cpy.Py_DecRef(sliced)
    return it


# cpy: Objects/bytesobject.c:PyBytes_FromStringAndSize, Objects/bytesobject.c:bytes_iter
# cpy: Objects/bytesobject.c:striterobject
@mir_fn
def ll_make_bytes_slice_iter_steal(seq_ref: sr, idx: i64, end: i64) -> ptr:
    seq: ptr = stub_call(ll_sr_as_object_steal, seq_ref)
    sz: i64 = PyBytes(seq).ob_size
    c_end: i64 = sz if end > sz else end
    c_idx: i64 = 0 if idx < 0 else idx
    sliced: ptr = (
        cpy.PyBytes_FromStringAndSize(seq + BYTES_SVAL_OFF + c_idx, c_end - c_idx)
        if c_idx < c_end else cpy.PyBytes_FromStringAndSize(NULL, 0)
    )
    cpy.Py_DecRef(seq)
    if unlikely(sliced == NULL):
        return NULL
    it: ptr = cpy.PyObject_GetIter(sliced)
    cpy.Py_DecRef(sliced)
    return it


# cpy: Objects/tupleobject.c:PyTuple_GetSlice, Objects/tupleobject.c:tuple_iter
# cpy: Include/internal/pycore_tuple.h:_PyTupleIterObject
@mir_fn
def ll_make_tuple_slice_iter_steal(seq_ref: sr, idx: i64, end: i64) -> ptr:
    seq: ptr = stub_call(ll_sr_as_object_steal, seq_ref)
    sliced: ptr = cpy.PyTuple_GetSlice(seq, idx, end) if (idx >= 0 and idx < end) else cpy.PyTuple_New(0)
    cpy.Py_DecRef(seq)
    if unlikely(sliced == NULL):
        return NULL
    it: ptr = cpy.PyObject_GetIter(sliced)
    cpy.Py_DecRef(sliced)
    return it


# cpy: Objects/enumobject.c:enum_new_impl, Objects/enumobject.c:enumobject
@mir_fn
def ll_make_enum_iter_steal(seq_ref: sr, idx: i64) -> ptr:
    seq_iter: ptr = ll_make_seq_iter_steal(seq_ref, idx)
    if unlikely(seq_iter == NULL):
        return NULL
    start: ptr = cpy.PyLong_FromSsize_t(0 if idx < 0 else idx)
    if unlikely(start == NULL):
        cpy.Py_DecRef(seq_iter)
        return NULL

    args: ptr = stack_alloc(16)
    store_ptr(args, 0, seq_iter)
    store_ptr(args, 8, start)
    en: ptr = cpy.PyObject_Vectorcall(ENUM_TYPE_ADDR, args, 2, NULL)
    cpy.Py_DecRef(start)
    cpy.Py_DecRef(seq_iter)
    return en


# cpy: Python/bltinmodule.c:zip_new, Python/bltinmodule.c:zipobject
@mir_fn
def ll_make_zip_iter_steal(
        seq0_ref: sr,
        seq1_ref: sr,
        seq2_ref: sr,
        seq3_ref: sr,
        idx: i64,
        flags: i64,
) -> ptr:
    n: i64 = flags & 7
    strict: bool_ = (flags & 8) != 0

    it0: ptr = ll_make_seq_iter_steal(seq0_ref, idx)
    if unlikely(it0 == NULL):
        stub_call(ll_sr_close, seq1_ref)
        if n >= 3:
            stub_call(ll_sr_close, seq2_ref)
        if n >= 4:
            stub_call(ll_sr_close, seq3_ref)
        return NULL

    it1: ptr = ll_make_seq_iter_steal(seq1_ref, idx)
    if unlikely(it1 == NULL):
        cpy.Py_DecRef(it0)
        if n >= 3:
            stub_call(ll_sr_close, seq2_ref)
        if n >= 4:
            stub_call(ll_sr_close, seq3_ref)
        return NULL

    it2: ptr = NULL
    if n >= 3:
        it2 = ll_make_seq_iter_steal(seq2_ref, idx)
        if unlikely(it2 == NULL):
            cpy.Py_DecRef(it0)
            cpy.Py_DecRef(it1)
            if n >= 4:
                stub_call(ll_sr_close, seq3_ref)
            return NULL

    it3: ptr = NULL
    if n >= 4:
        it3 = ll_make_seq_iter_steal(seq3_ref, idx)
        if unlikely(it3 == NULL):
            cpy.Py_DecRef(it0)
            cpy.Py_DecRef(it1)
            cpy.Py_DecRef(it2)
            return NULL

    args: ptr = stack_alloc(40)
    store_ptr(args, 0, it0)
    store_ptr(args, 8, it1)
    if n >= 3:
        store_ptr(args, 16, it2)
    if n >= 4:
        store_ptr(args, 24, it3)

    z: ptr = NULL
    if strict:
        store_ptr(args, n * 8, TRUE_ADDR)
        z = cpy.PyObject_Vectorcall(ZIP_TYPE_ADDR, args, u64(n), STRICT_KWNAMES_ADDR)
    else:
        z = cpy.PyObject_Vectorcall(ZIP_TYPE_ADDR, args, u64(n), NULL)

    cpy.Py_DecRef(it0)
    cpy.Py_DecRef(it1)
    if it2 != NULL:
        cpy.Py_DecRef(it2)
    if it3 != NULL:
        cpy.Py_DecRef(it3)
    return z


# cpy: Objects/dictobject.c:dictiter_new, Objects/dictobject.c:dictiterobject
# cpy: Include/cpython/pylock.h:PyMutex_Lock
@mir_fn
def ll_make_dict_iter_steal(dict_ref: sr, mode: i32, pos: i64, start_used: i64, remaining: i64) -> ptr:
    d: ptr = stub_call(ll_sr_as_object_steal, dict_ref)
    it: ptr = NULL
    is_frozen: bool_ = (mode & i32(4)) != i32(0)
    real_mode: i32 = mode & i32(3)
    if real_mode == i32(0):
        it = cpy.PyObject_GetIter(d)
    else:
        if is_frozen:
            view_fn: ptr = ptr(FROZENDICT_VALUES_ADDR) if real_mode == i32(1) else ptr(FROZENDICT_ITEMS_ADDR)
        else:
            view_fn = ptr(DICT_VALUES_ADDR) if real_mode == i32(1) else ptr(DICT_ITEMS_ADDR)
        view: ptr = cpy.PyObject_CallOneArg(view_fn, d)
        if likely(view != NULL):
            it = cpy.PyObject_GetIter(view)
            cpy.Py_DecRef(view)

    cpy.Py_DecRef(d)
    if unlikely(it == NULL):
        return NULL

    if pos < 0:
        old_d: ptr = load_ptr(it, DICTITER_DICT_OFF)
        store_ptr(it, DICTITER_DICT_OFF, NULL)
        if old_d != NULL:
            cpy.Py_DecRef(old_d)
        store_i64(it, DICTITER_POS_OFF, -1)
        store_i64(it, DICTITER_LEN_OFF, 0)
    else:
        store_i64(it, DICTITER_USED_OFF, start_used)
        store_i64(it, DICTITER_POS_OFF, pos)
        store_i64(it, DICTITER_LEN_OFF, 0 if remaining < 0 else remaining)

    return it


# cpy: Objects/setobject.c:set_iter, Objects/setobject.c:setiterobject
# cpy: Include/cpython/pylock.h:PyMutex_Lock
@mir_fn
def ll_make_set_iter_steal(set_ref: sr, pos: i64, start_used: i64, remaining: i64) -> ptr:
    s: ptr = stub_call(ll_sr_as_object_steal, set_ref)
    it: ptr = cpy.PyObject_GetIter(s)
    cpy.Py_DecRef(s)
    if unlikely(it == NULL):
        return NULL

    if pos < 0:
        old_s: ptr = load_ptr(it, SETITER_SET_OFF)
        store_ptr(it, SETITER_SET_OFF, NULL)
        if old_s != NULL:
            cpy.Py_DecRef(old_s)
        store_i64(it, SETITER_POS_OFF, -1)
        store_i64(it, SETITER_LEN_OFF, 0)
    else:
        store_i64(it, SETITER_USED_OFF, start_used)
        store_i64(it, SETITER_POS_OFF, pos)
        store_i64(it, SETITER_LEN_OFF, 0 if remaining < 0 else remaining)

    return it


# cpy: Objects/rangeobject.c:range_iter, Include/internal/pycore_range.h:_PyRangeIterObject
@mir_fn
def ll_range_unpack(r: ptr, out: ptr) -> i32:
    it: ptr = cpy.PyObject_GetIter(r)
    if unlikely(it == NULL):
        cpy.PyErr_Clear()
        return i32(0)
    if unlikely(PyObj(it).ob_type != RANGEITER_TYPE_ADDR):
        cpy.Py_DecRef(it)
        return i32(0)
    rit = PyRangeIter(it)
    start: i64 = rit.start
    step: i64 = rit.step
    rlen: i64 = rit.len
    cpy.Py_DecRef(it)
    if rlen > 0:
        if unlikely(start <= -COMPACT_INT_LIMIT or start >= COMPACT_INT_LIMIT):
            return i32(0)
        last: i64 = start + (rlen - 1) * step
        if unlikely(last <= -COMPACT_INT_LIMIT or last >= COMPACT_INT_LIMIT):
            return i32(0)
    store_i64(out, 0, start)
    store_i64(out, 8, step)
    store_i64(out, 16, rlen)
    return i32(1)


# cpy: Objects/rangeobject.c:range_iter, Include/internal/pycore_range.h:_PyRangeIterObject
@mir_fn
def ll_make_range_iter(cur: i64, rem: i64, step: i64) -> ptr:
    r: ptr = cpy.PyObject_CallOneArg(RANGE_TYPE_ADDR, SMALL_INT_0_ADDR)
    if unlikely(r == NULL):
        return NULL
    it: ptr = cpy.PyObject_GetIter(r)
    cpy.Py_DecRef(r)
    if unlikely(it == NULL):
        return NULL

    if PyObj(it).ob_type == RANGEITER_TYPE_ADDR:
        rit = PyRangeIter(it)
        rit.start = cur
        rit.step = step
        rit.len = 0 if rem < 0 else rem

    return it


# cpy: Objects/listobject.c:list___reversed___impl, Objects/listobject.c:listreviterobject
# cpy: Objects/enumobject.c:reversed_new_impl
@mir_fn
def ll_make_rev_iter_steal(seq_ref: sr, idx: i64) -> ptr:
    seq: ptr = stub_call(ll_sr_as_object_steal, seq_ref)
    stp: ptr = PyObj(seq).ob_type
    sz: i64 = PyVarObj(seq).ob_size if stp in (LIST_TYPE_ADDR, TUPLE_TYPE_ADDR) else -1
    it: ptr = cpy.PyObject_CallOneArg(REVERSED_TYPE_ADDR, seq)
    cpy.Py_DecRef(seq)
    if unlikely(it == NULL):
        return NULL
    pos: i64 = -1 if (idx < 0 or (sz >= 0 and idx >= sz)) else idx
    pos_obj: ptr = cpy.PyLong_FromSsize_t(pos)
    if unlikely(pos_obj == NULL):
        cpy.Py_DecRef(it)
        return NULL

    args: ptr = stack_alloc(16)
    store_ptr(args, 0, it)
    store_ptr(args, 8, pos_obj)
    res: ptr = cpy.PyObject_VectorcallMethod(SETSTATE_NAME_ADDR, args, 2, NULL)
    cpy.Py_DecRef(pos_obj)
    if unlikely(res == NULL):
        cpy.Py_DecRef(it)
        return NULL

    cpy.Py_DecRef(res)
    return it


##
# Local numeric materialization, stack-slot cleanup, float pow & leaf shims


# cpy: Objects/longobject.c:PyLong_FromLongLong, Include/internal/pycore_freelist.h:_Py_FREELIST_POP
# cpy: Include/internal/pycore_long.h:_PyLong_SMALL_INTS
@mir_fn
def ll_local_int(slot: ptr, value: i64, tstate: ptr, tid: u64) -> None:
    cur: sr = load_sr(slot)
    if likely(u64(value + SMALL_INT_NEG) < u64(SMALL_INT_SPAN)):
        small_sr: sr = sr(u64(SMALL_INT_ZERO_ADDR + value * SMALL_INT_STRIDE) | u64(STACKREF_TAG_REFCNT))
        if cur == small_sr:
            return
        store_sr(slot, small_sr)
        if cur != STACKREF_NULL and (u64(cur) & STACKREF_TAG_REFCNT) == 0:
            stub_call(ll_decref_fast, tstate, sr_as_obj_borrow(cur), tid)
        return

    if cur != STACKREF_NULL:
        obj: ptr = sr_as_obj_borrow(cur)
        if PyObj(obj).ob_type == INT_TYPE_ADDR:
            v = PyLong(obj)
            tag: u64 = v.lv_tag
            if tag < LONG_BOTH_COMPACT_LIMIT:
                digit: i64 = i64(v.ob_digit[0])
                sign: i64 = 1 - i64(tag & LONG_SIGN_MASK)
                if sign * digit == value:
                    return

            elif tag < LONG_THREE_DIGIT_LIMIT:
                mag: i64 = (i64(v.ob_digit[1]) << 30) | i64(v.ob_digit[0])
                sign2: i64 = 1 - i64(tag & LONG_SIGN_MASK)
                if sign2 * mag == value:
                    return

    boxed: ptr = box_int_freelist_inline(value, tstate, tid)
    if unlikely(boxed == NULL):
        boxed = cpy.PyLong_FromSsize_t(value)
        if unlikely(boxed == NULL):
            cpy.Py_FatalError(cstr('paal: out of memory in compiled code'))

    store_sr(slot, sr_steal(boxed))
    if cur != STACKREF_NULL and (u64(cur) & STACKREF_TAG_REFCNT) == 0:
        stub_call(ll_decref_fast, tstate, sr_as_obj_borrow(cur), tid)


# cpy: Objects/longobject.c:PyLong_FromSsize_t, Include/internal/pycore_freelist.h:_Py_FREELIST_POP
@mir_fn
def ll_box_int_nonsmall(value: i64, tstate: ptr, tid: u64) -> sr:
    boxed: ptr = box_int_freelist_inline(value, tstate, tid)
    if unlikely(boxed == NULL):
        boxed = cpy.PyLong_FromSsize_t(value)
        if unlikely(boxed == NULL):
            cpy.Py_FatalError(cstr('paal: out of memory in compiled code'))
    return sr_steal(boxed)


# cpy: Objects/floatobject.c:PyFloat_FromDouble, Include/internal/pycore_freelist.h:_Py_FREELIST_POP
@mir_fn
def ll_box_float(value: f64, tstate: ptr, tid: u64) -> ptr:
    boxed: ptr = box_float_freelist_inline(value, tstate, tid)
    if unlikely(boxed == NULL):
        boxed = cpy.PyFloat_FromDouble(value)
        if unlikely(boxed == NULL):
            cpy.Py_FatalError(cstr('paal: out of memory in compiled code'))
    return boxed


# cpy: Objects/floatobject.c:PyFloat_FromDouble, Include/internal/pycore_freelist.h:_Py_FREELIST_POP
@mir_fn
def ll_local_float(slot: ptr, value: f64, tstate: ptr, tid: u64) -> None:
    cur: sr = load_sr(slot)
    if cur != STACKREF_NULL:
        obj: ptr = sr_as_obj_borrow(cur)
        if PyObj(obj).ob_type == FLOAT_TYPE_ADDR:
            if f64_bits(PyFloat(obj).ob_fval) == f64_bits(value):
                return

    boxed: ptr = box_float_freelist_inline(value, tstate, tid)
    if unlikely(boxed == NULL):
        boxed = cpy.PyFloat_FromDouble(value)
        if unlikely(boxed == NULL):
            cpy.Py_FatalError(cstr('paal: out of memory in compiled code'))

    store_sr(slot, sr_steal(boxed))
    if cur != STACKREF_NULL and (u64(cur) & STACKREF_TAG_REFCNT) == 0:
        stub_call(ll_decref_fast, tstate, sr_as_obj_borrow(cur), tid)


# cpy: Include/internal/pycore_stackref.h:PyStackRef_CLOSE, Include/refcount.h:Py_DECREF
@mir_fn
def ll_close_slots(slots: ptr, n: i64) -> None:
    i: i64 = 0
    while i < n:
        ref: sr = load_sr(slots, i * 8)
        store_sr(slots, i * 8, STACKREF_NULL)
        if ref != STACKREF_NULL and (u64(ref) & STACKREF_TAG_REFCNT) == 0:
            stub_call(ll_sr_close, ref)
        i += 1


# cpy: Objects/floatobject.c:PyFloat_FromDouble, Include/internal/pycore_freelist.h:_PyFreeList_Pop
# cpy: Include/object.h:_object
@mir_inline
def box_float_freelist_inline(val: f64, tstate: ptr, tid: u64) -> ptr:
    if FREELIST_FAST_OK == 0:
        return NULL
    fl: ptr = tstate + TSTATE_FREELISTS_FLOATS_OFF
    obj: ptr = load_ptr(fl)
    if unlikely(obj == NULL or load_ptr(REF_TRACER_FUNC_ADDR) != NULL):
        return NULL
    nxt: ptr = load_ptr(obj)
    store_ptr(fl, nxt)
    store_i64(fl, FREELIST_SIZE_OFF, load_i64(fl, FREELIST_SIZE_OFF) - 1)
    atomic_store_u64_relaxed(obj, 0, tid)
    atomic_store_u64_relaxed(obj, 8, u64(1) << 32)
    atomic_store_i64_relaxed(obj, 16, 0)
    store_f64(obj, FLOAT_FVAL_OFF, val)
    return obj


# cpy: Objects/longobject.c:long_alloc, Include/internal/pycore_freelist.h:_PyFreeList_Pop
# cpy: Include/cpython/longintrepr.h:_PyLongValue
@mir_inline
def box_int_freelist_inline(val: i64, tstate: ptr, tid: u64) -> ptr:
    # Fast-path 1-digit ints |val| < 2**30 (val == 0 returns immortal small int 0).
    if unlikely(val == 0):
        return ptr(SMALL_INT_ZERO_ADDR)
    if FREELIST_FAST_OK == 0:
        return NULL
    if unlikely(u64(val + 0x3FFFFFFF) > u64(0x7FFFFFFE)):
        return NULL
    fl: ptr = tstate + TSTATE_FREELISTS_INTS_OFF
    obj: ptr = load_ptr(fl)
    if unlikely(obj == NULL or load_ptr(REF_TRACER_FUNC_ADDR) != NULL):
        return NULL
    nxt: ptr = load_ptr(obj)
    store_ptr(fl, nxt)
    store_i64(fl, FREELIST_SIZE_OFF, load_i64(fl, FREELIST_SIZE_OFF) - 1)
    atomic_store_u64_relaxed(obj, 0, tid)
    atomic_store_u64_relaxed(obj, 8, u64(1) << 32)
    atomic_store_i64_relaxed(obj, 16, 0)
    if val < 0:
        store_u64(obj, LONG_TAG_OFF, u64(10))
        store_u32(obj, LONG_DIGIT_OFF, u32(-val))
    else:
        store_u64(obj, LONG_TAG_OFF, u64(8))
        store_u32(obj, LONG_DIGIT_OFF, u32(val))

    return obj


# cpy: Include/internal/pycore_freelist.h:_PyFreeList_Push, Objects/floatobject.c:float_dealloc
# cpy: Objects/longobject.c:long_dealloc, Objects/listobject.c:list_dealloc
@mir_inline
def _try_push_freelist_zero_shared0(obj: ptr, tp: ptr, tstate: ptr) -> bool_:
    if FREELIST_FAST_OK == 0 or unlikely(load_ptr(REF_TRACER_FUNC_ADDR) != NULL):
        return False

    if tp == FLOAT_TYPE_ADDR:
        fl: ptr = tstate + TSTATE_FREELISTS_FLOATS_OFF
        sz: i64 = load_i64(fl, FREELIST_SIZE_OFF)
        if likely(u64(sz) < u64(FLOATS_MAXFREELIST)):
            PyObj(obj).ob_ref_local = u32(0)
            atomic_store_ptr_relaxed(obj, 0, load_ptr(fl))
            store_ptr(fl, obj)
            store_i64(fl, FREELIST_SIZE_OFF, sz + 1)
            return True

    elif tp == INT_TYPE_ADDR:
        tag: u64 = load_u64(obj, LONG_TAG_OFF)
        if (tag & u64(4)) == u64(0) and tag <= u64(15):
            fl_i: ptr = tstate + TSTATE_FREELISTS_INTS_OFF
            sz_i: i64 = load_i64(fl_i, FREELIST_SIZE_OFF)
            if likely(u64(sz_i) < u64(INTS_MAXFREELIST)):
                PyObj(obj).ob_ref_local = u32(0)
                atomic_store_ptr_relaxed(obj, 0, load_ptr(fl_i))
                store_ptr(fl_i, obj)
                store_i64(fl_i, FREELIST_SIZE_OFF, sz_i + 1)
                return True

    elif tp == LIST_TYPE_ADDR and PyList(obj).ob_item == NULL:
        fl_l: ptr = tstate + TSTATE_FREELISTS_LISTS_OFF
        sz_l: i64 = load_i64(fl_l, FREELIST_SIZE_OFF)
        if likely(u64(sz_l) < u64(LISTS_MAXFREELIST)):
            atomic_store_u8_relaxed(obj, OB_GC_BITS_OFF, u8(0))
            PyObj(obj).ob_ref_local = u32(0)
            atomic_store_ptr_relaxed(obj, 0, load_ptr(fl_l))
            store_ptr(fl_l, obj)
            store_i64(fl_l, FREELIST_SIZE_OFF, sz_l + 1)
            return True

    return False


# cpy: Include/refcount.h:Py_DECREF, Objects/floatobject.c:float_dealloc
# cpy: Include/internal/pycore_freelist.h:_PyFreeList_Push
@mir_inline
def try_close_float_freelist_inline(ref: sr, tstate: ptr, tid: u64) -> bool_:
    """
    Inline free-threaded-safe `PyFloatObject` recycle onto `tstate->freelists.floats` after `sr_close_fast`
    has already ruled out NULL, tagged/borrowed stackrefs, immortals, and `ob_tid == tid && ob_ref_local > 1`.
    """

    if FREELIST_FAST_OK == 0:
        return False
    obj: ptr = sr_as_obj_borrow(ref)
    o = PyObj(obj)
    if likely(o.ob_type == FLOAT_TYPE_ADDR and o.ob_tid == tid and o.ob_ref_local == u32(1)):
        if likely(
                atomic_load_u64_acquire(obj + OB_REF_SHARED_OFF) == u64(0) and
                load_ptr(REF_TRACER_FUNC_ADDR) == NULL,
        ):
            fl: ptr = tstate + TSTATE_FREELISTS_FLOATS_OFF
            sz: i64 = load_i64(fl, FREELIST_SIZE_OFF)
            if likely(u64(sz) < u64(FLOATS_MAXFREELIST)):
                o.ob_ref_local = u32(0)
                atomic_store_ptr_relaxed(obj, 0, load_ptr(fl))
                store_ptr(fl, obj)
                store_i64(fl, FREELIST_SIZE_OFF, sz + 1)
                return True

    return False


# cpy: Include/refcount.h:Py_DECREF, Objects/object.c:_Py_MergeZeroLocalRefcount
# cpy: Objects/object.c:_Py_Dealloc
@mir_inline
def _dealloc_unique(obj: ptr) -> None:
    if FREELIST_FAST_OK != 0:
        PyObj(obj).ob_ref_local = u32(0)
        cpy._Py_Dealloc(obj)  # noqa: SLF001
    else:
        cpy.Py_DecRef(obj)


# cpy: Include/refcount.h:Py_DECREF, Objects/object.c:_Py_MergeZeroLocalRefcount
# cpy: Objects/object.c:_Py_Dealloc, Include/internal/pycore_freelist.h:_PyFreeList_Push
@mir_fn
def ll_decref_fast(tstate: ptr, obj: ptr, tid: u64) -> None:
    o = PyObj(obj)
    local: u32 = o.ob_ref_local
    if unlikely(local == u32(IMMORTAL_LOCAL)):
        return

    if likely(o.ob_tid == tid):
        new_local: u32 = local - u32(1)
        if likely(new_local == u32(0)):
            if likely(atomic_load_u64_acquire(obj + OB_REF_SHARED_OFF) == u64(0)):
                if _try_push_freelist_zero_shared0(obj, o.ob_type, tstate):
                    return
                _dealloc_unique(obj)
                return
            o.ob_ref_local = u32(0)
            cpy._Py_MergeZeroLocalRefcount(obj)  # noqa: SLF001
            return

        o.ob_ref_local = new_local
        return

    if likely(rt.rt_close_shared_quiet(obj) == 0):
        return
    cpy.Py_DecRef(obj)


# cpy: Include/refcount.h:Py_DECREF, Include/internal/pycore_object.h:_Py_DECREF_TYPE
@mir_inline
def _is_leaf_nofin_type(tp: ptr) -> bool_:
    return tp in (
        INT_TYPE_ADDR,
        FLOAT_TYPE_ADDR,
        UNICODE_TYPE_ADDR,
        BYTES_TYPE_ADDR,
        BYTEARRAY_TYPE_ADDR,
        BOOL_TYPE_ADDR,
        NONE_TYPE_ADDR,
        COMPLEX_TYPE_ADDR,
        RANGE_TYPE_ADDR,
        RANGEITER_TYPE_ADDR,
    )


# cpy: Objects/weakrefobject.c:weakref_dealloc, Include/cpython/weakrefobject.h:PyWeakReference
@mir_inline
def _is_weakref_nocb(obj: ptr) -> bool_:
    lk: ptr = load_ptr(obj, WEAKREF_LOCK_OFF)
    if unlikely(lk == NULL):
        return False
    cpy.PyMutex_Lock(lk)
    cb: ptr = load_ptr(obj, WEAKREF_CALLBACK_OFF)
    cpy.PyMutex_Unlock(lk)
    return cb == NULL


# cpy: Include/internal/pycore_object.h:_Py_DECREF_TYPE
@mir_inline
def _type_decref_safe(tp: ptr, tstate: ptr, tid: u64) -> bool_:
    t = PyType(tp)
    tp_o = PyObj(tp)
    tp_loc: u32 = tp_o.ob_ref_local
    rc_idx: u64 = (
        u64(load_i64(tp, HEAPTYPE_UNIQUE_ID_OFF) - 1)
        if (t.tp_flags & u64(TPFLAGS_HEAPTYPE)) != u64(0)
        else u64(0xFFFFFFFFFFFFFFFF)
    )
    rc_has_slot: bool_ = rc_idx < u64(load_i64(tstate, TSTATE_REFCOUNTS_SIZE_OFF))
    return rc_has_slot or tp_loc == u32(IMMORTAL_LOCAL) or (tp_o.ob_tid == tid and tp_loc > u32(1))


# cpy: Include/refcount.h:Py_DECREF
@mir_inline
def _is_unique_obj(obj: ptr, tid: u64) -> bool_:
    o = PyObj(obj)
    return (
        o.ob_tid == tid and
        o.ob_ref_local == u32(1) and
        atomic_load_u64_acquire(obj + OB_REF_SHARED_OFF) == u64(0)
    )


# cpy: Include/refcount.h:Py_DECREF, Include/internal/pycore_object.h:_Py_IsImmortal
# cpy: Include/internal/pycore_object_deferred.h:_PyObject_HasDeferredRefcount
@mir_inline
def _elem_fast_safe(el: ptr, tid: u64, min_local: u32) -> bool_:
    if el == NULL:
        return True
    eo = PyObj(el)
    eloc: u32 = eo.ob_ref_local
    if eloc == u32(IMMORTAL_LOCAL):
        return True
    if eo.ob_tid == tid and eloc > min_local:
        return True
    if (eo.ob_gc_bits & u8(GC_BITS_DEFERRED)) != u8(0):
        return True
    etp: ptr = eo.ob_type
    if _is_leaf_nofin_type(etp):
        return True
    return etp == WEAKREF_TYPE_ADDR and _is_weakref_nocb(el)


# cpy: Include/refcount.h:Py_DECREF
@mir_inline
def _nl_init(nl: ptr) -> None:
    store_i64(nl, 0, 0)
    store_u64(nl, 8, u64(0xFFFFFFFF))
    store_ptr(nl, 48, NULL)


# cpy: Include/refcount.h:Py_DECREF, Include/internal/pycore_object.h:_Py_IsImmortal
# cpy: Include/internal/pycore_object_deferred.h:_PyObject_HasDeferredRefcount
@mir_inline
def _nl_push(nl: ptr, el: ptr, tid: u64, fast_min: u32) -> bool_:
    if el == NULL:
        return True
    eo = PyObj(el)
    eloc: u32 = eo.ob_ref_local
    if eloc == u32(IMMORTAL_LOCAL):
        return True
    if eo.ob_tid == tid and eloc > fast_min:
        return True
    etp: ptr = eo.ob_type
    if _is_leaf_nofin_type(etp):
        return True
    if (eo.ob_gc_bits & u8(GC_BITS_DEFERRED)) != u8(0):
        return True
    if etp == WEAKREF_TYPE_ADDR and _is_weakref_nocb(el):
        return True
    if eo.ob_tid != tid or eloc <= u32(1):
        return False
    cnt: i64 = load_i64(nl, 0)
    new_cnt: i64 = cnt + 1
    new_min: u64 = load_u64(nl, 8)
    eloc64: u64 = u64(eloc)
    if eloc64 < new_min:
        new_min = eloc64
        store_u64(nl, 8, new_min)
    if new_cnt > 4 and new_min <= u64(new_cnt):
        return False
    if cnt < 4:
        store_ptr(nl, 16 + cnt * 8, el)
    store_i64(nl, 0, new_cnt)
    return True


# cpy: Include/refcount.h:Py_DECREF
@mir_inline
def _nl_push_slot(nl: ptr, slot: ptr, el: ptr, fill: ptr, tid: u64, fast_min: u32) -> bool_:
    """Read-only slot check: defers at most one foreign-owner quiet close to `_nl_finish` so bailouts never mutate."""

    if _nl_push(nl, el, tid, fast_min):
        return True
    if el != NULL and PyObj(el).ob_tid != tid and load_ptr(nl, 48) == NULL:
        store_ptr(nl, 48, slot)
        store_ptr(nl, 56, el)
        store_ptr(nl, 64, fill)
        return True
    return False


# cpy: Include/refcount.h:Py_DECREF
@mir_inline
def _nl_finish(nl: ptr) -> bool_:
    cnt: i64 = load_i64(nl, 0)
    if cnt != 0 and load_u64(nl, 8) <= u64(cnt):
        if cnt > 4:
            return False
        i: i64 = 0
        while i < cnt:
            p: ptr = load_ptr(nl, 16 + i * 8)
            mult: u32 = u32(1)
            j: i64 = i + 1
            while j < cnt:
                if load_ptr(nl, 16 + j * 8) == p:
                    mult = mult + u32(1)
                j += 1
            if PyObj(p).ob_ref_local <= mult:
                return False
            i += 1
    f_slot: ptr = load_ptr(nl, 48)
    if unlikely(f_slot != NULL):
        if rt.rt_close_shared_quiet(load_ptr(nl, 56)) != 0:
            return False
        store_ptr(f_slot, 0, load_ptr(nl, 64))
    return True


# cpy: Objects/tupleobject.c:tuple_dealloc
@mir_inline
def _is_pure_leaf_tuple(tup: ptr) -> bool_:
    n: i64 = PyTuple(tup).ob_size
    if n > 8:
        return False
    i: i64 = 0
    while i < n:
        el: ptr = PyTuple(tup).ob_item[i]
        if el != NULL:
            eo = PyObj(el)
            if eo.ob_ref_local != u32(IMMORTAL_LOCAL):
                if (eo.ob_gc_bits & u8(GC_BITS_DEFERRED)) == u8(0) and not _is_leaf_nofin_type(eo.ob_type):
                    return False
        i += 1
    return True


# cpy: Objects/tupleobject.c:tuple_dealloc
@mir_inline
def _nl_scan_tuple(nl: ptr, tup: ptr, tid: u64, fast_min: u32) -> bool_:
    n: i64 = PyTuple(tup).ob_size
    if n == 0:
        return True
    if n > 32:
        return False
    fm: u32 = fast_min if fast_min != u32(0) else u32(n)
    i: i64 = 0
    while i < n:
        if not _nl_push(nl, PyTuple(tup).ob_item[i], tid, fm):
            return False
        i += 1
    return True


# cpy: Objects/listobject.c:list_dealloc
@mir_inline
def _nl_scan_list(nl: ptr, lst: ptr, tid: u64, fast_min: u32) -> bool_:
    items: ptr = PyList(lst).ob_item
    n: i64 = PyList(lst).ob_size
    if items == NULL or n == 0:
        return True
    if n > 32:
        return False
    fm: u32 = fast_min if fast_min != u32(0) else u32(n)
    i: i64 = 0
    while i < n:
        if not _nl_push(nl, load_ptr(items, i * 8), tid, fm):
            return False
        i += 1
    return True


# cpy: Objects/dictobject.c:dict_dealloc, Objects/dictobject.c:clear_inline_values
@mir_inline
def _nl_scan_dict_values(nl: ptr, vals: ptr, tid: u64, fast_min: u32) -> bool_:
    dv = PyDictValues(vals)
    cap: i64 = i64(dv.capacity)
    if cap > 32:
        return False
    fm: u32 = fast_min if fast_min != u32(0) else u32(cap)
    vi: i64 = 0
    while vi < cap:
        val_v: ptr = dv.values[vi]
        if not _nl_push_slot(nl, vals + DICTVALUES_VALUES_OFF + vi * 8, val_v, NONE_ADDR, tid, fm):
            return False
        vi += 1
    return True


# cpy: Objects/dictobject.c:dict_dealloc, Objects/dictobject.c:dictkeys_decref
@mir_inline
def _nl_scan_dict_keys(nl: ptr, keys: ptr, tid: u64, fast_min: u32) -> bool_:
    if keys == NULL:
        return True
    dk = PyDictKeys(keys)
    refcnt: i64 = dk.dk_refcnt
    if refcnt < 0:
        return True
    n: i64 = dk.dk_nentries
    if n == 0:
        return True
    if n > 32:
        return False
    entries: ptr = keys + DICTKEYS_INDICES_OFF + (i64(1) << i64(dk.dk_log2_index_bytes))
    sole_keys: bool_ = refcnt == 1
    if dk.dk_kind != u8(DICT_KEYS_GENERAL):
        fm_u: u32 = fast_min if fast_min != u32(0) else u32(n)
        ui: i64 = 0
        while ui < n:
            off_u: i64 = ui * DICT_UNICODE_ENTRY_SIZE + DICT_UNICODE_ENTRY_VAL_OFF
            val_u: ptr = load_ptr(entries, off_u)
            if sole_keys:
                if not _nl_push_slot(nl, entries + off_u, val_u, NONE_ADDR, tid, fm_u):
                    return False
            elif not _nl_push(nl, val_u, tid, fm_u):
                return False
            ui += 1
        return True

    fm_g: u32 = fast_min if fast_min != u32(0) else u32(n * 2)
    gi: i64 = 0
    while gi < n:
        base_g: i64 = gi * DICT_KEY_ENTRY_SIZE
        if not _nl_push(nl, load_ptr(entries, base_g + DICT_KEY_ENTRY_KEY_OFF), tid, fm_g):
            return False
        off_gv: i64 = base_g + DICT_KEY_ENTRY_VAL_OFF
        val_g: ptr = load_ptr(entries, off_gv)
        if sole_keys:
            if not _nl_push_slot(nl, entries + off_gv, val_g, NONE_ADDR, tid, fm_g):
                return False
        elif not _nl_push(nl, val_g, tid, fm_g):
            return False
        gi += 1
    return True


# cpy: Objects/typeobject.c:subtype_dealloc, Objects/unicodeobject.c:unicode_dealloc
@mir_inline
def _is_simple_str_sub(el: ptr, tstate: ptr, tid: u64) -> bool_:
    etp: ptr = PyObj(el).ob_type
    et = PyType(etp)
    etfree: ptr = et.tp_free
    return (
        et.tp_dealloc == SUBTYPE_DEALLOC_ADDR and
        et.tp_finalize == NULL and
        et.tp_del == NULL and
        (etfree == ptr(BASEOBJECT_TP_FREE_ADDR) or etfree == ptr(TUPLE_TP_FREE_ADDR)) and
        et.tp_weaklistoffset == 0 and
        et.tp_base == ptr(UNICODE_TYPE_ADDR) and
        et.tp_basicsize == UNICODE_BASICSIZE and
        PyVarObj(etp).ob_size == 0 and
        (et.tp_flags & u64(TPFLAGS_MANAGED_DICT | TPFLAGS_INLINE_VALUES)) == u64(0) and
        et.tp_dictoffset == 0 and
        _type_decref_safe(etp, tstate, tid)
    )


# cpy: Objects/dictobject.c:dict_dealloc, Objects/dictobject.c:dictkeys_decref
@mir_inline
def _nl_scan_dict(nl: ptr, d: ptr, tid: u64, fast_min: u32) -> bool_:
    dm = PyDict(d)
    if (dm.ma_watcher_tag & u64(DICT_WATCHER_MASK)) != u64(0):
        return False
    vals: ptr = dm.ma_values
    if vals != NULL:
        if PyDictValues(vals).embedded != u8(0):
            return True
        return _nl_scan_dict_values(nl, vals, tid, fast_min)
    return _nl_scan_dict_keys(nl, dm.ma_keys, tid, fast_min)


# cpy: Objects/listobject.c:listiter_dealloc, Objects/tupleobject.c:tupleiter_dealloc
# cpy: Objects/enumobject.c:reversed_dealloc, Objects/listobject.c:listreviter_dealloc
# cpy: Objects/unicodeobject.c:unicodeiter_dealloc
@mir_inline
def _nl_scan_seq_iter_child(nl: ptr, it: ptr, tid: u64, fast_min: u32) -> bool_:
    if it == NULL:
        return True
    if _is_unique_obj(it, tid):
        itp: ptr = PyObj(it).ob_type
        if itp == TUPLEITER_TYPE_ADDR:
            tseq: ptr = PyTupleIter(it).it_seq
            if tseq != NULL and _is_unique_obj(tseq, tid) and PyObj(tseq).ob_type == TUPLE_TYPE_ADDR:
                return _nl_scan_tuple(nl, tseq, tid, fast_min)
            return _nl_push(nl, tseq, tid, fast_min)

        if itp == LISTITER_TYPE_ADDR:
            lseq: ptr = PyListIter(it).it_seq
            if lseq != NULL and _is_unique_obj(lseq, tid) and PyObj(lseq).ob_type == LIST_TYPE_ADDR:
                return _nl_scan_list(nl, lseq, tid, fast_min)
            return _nl_push(nl, lseq, tid, fast_min)

        if itp in (REVERSED_TYPE_ADDR, LISTREVITER_TYPE_ADDR):
            rseq: ptr = load_ptr(it, REVERSED_SEQ_OFF if itp == REVERSED_TYPE_ADDR else LISTREVITER_SEQ_OFF)
            if rseq != NULL and _is_unique_obj(rseq, tid):
                rtp: ptr = PyObj(rseq).ob_type
                if rtp == TUPLE_TYPE_ADDR:
                    return _nl_scan_tuple(nl, rseq, tid, fast_min)
                if rtp == LIST_TYPE_ADDR:
                    return _nl_scan_list(nl, rseq, tid, fast_min)
            return _nl_push(nl, rseq, tid, fast_min)

        if itp in (UNICODE_ASCII_ITER_TYPE_ADDR, UNICODEITER_TYPE_ADDR):
            return _nl_push(nl, load_ptr(it, UNICODEITER_SEQ_OFF), tid, fast_min)

    return _nl_push(nl, it, tid, fast_min)


# cpy: Objects/typeobject.c:subtype_dealloc, Objects/typeobject.c:clear_slots
# cpy: Objects/dictobject.c:PyObject_ClearManagedDict
# cpy: Objects/tupleobject.c:tuple_dealloc, Objects/listobject.c:list_dealloc
@mir_fn
def ll_close_subtype_if_nofin(obj: ptr, tp: ptr, tstate: ptr, tid: u64) -> i32:
    t = PyType(tp)
    if t.tp_finalize != NULL or t.tp_del != NULL:
        return 1
    tfree: ptr = t.tp_free
    if tfree != ptr(BASEOBJECT_TP_FREE_ADDR) and tfree != ptr(TUPLE_TP_FREE_ADDR):
        return 1
    woff: i64 = t.tp_weaklistoffset
    if woff != 0 and load_ptr(obj, woff) != NULL:
        return 1
    if not _type_decref_safe(tp, tstate, tid):
        return 1
    base: ptr = tp
    steps: i64 = 0
    while base != NULL and PyType(base).tp_dealloc == SUBTYPE_DEALLOC_ADDR and steps < 8:
        base = PyType(base).tp_base
        steps += 1
    if base not in (
            ptr(BASEOBJECT_TYPE_ADDR),
            ptr(TUPLE_TYPE_ADDR),
            ptr(LIST_TYPE_ADDR),
            ptr(DICT_TYPE_ADDR),
            ptr(UNICODE_TYPE_ADDR),
            ptr(BYTES_TYPE_ADDR),
            ptr(INT_TYPE_ADDR),
            ptr(FLOAT_TYPE_ADDR),
    ):
        return 1

    bsz: i64 = t.tp_basicsize
    flags: u64 = t.tp_flags
    is_gc: bool_ = (flags & u64(TPFLAGS_HAVE_GC)) != u64(0)
    has_mdict: bool_ = (flags & u64(TPFLAGS_MANAGED_DICT)) != u64(0)
    has_iv: bool_ = (flags & u64(TPFLAGS_INLINE_VALUES)) != u64(0)
    if not is_gc:
        if has_mdict or has_iv or t.tp_dictoffset != 0:
            return 1
        if base in (
                ptr(BASEOBJECT_TYPE_ADDR),
                ptr(UNICODE_TYPE_ADDR),
                ptr(BYTES_TYPE_ADDR),
                ptr(INT_TYPE_ADDR),
                ptr(FLOAT_TYPE_ADDR),
        ):
            _dealloc_unique(obj)
            return 0
    else:
        if not has_mdict and t.tp_dictoffset != 0:
            return 1
        if has_iv and t.tp_itemsize != 0:
            return 1

    nl: ptr = stack_alloc(72)
    _nl_init(nl)

    # Conservative upper bound across slots (<=16) + list/tuple/dict items (<=64) + mdict entries (<=64) = 144.
    sub_fm: u32 = u32(144)
    n_obj_slots: i64 = 0
    if is_gc:
        # Mirror CPython `subtype_dealloc` -> `clear_slots`: only `Py_T_OBJECT_EX` non-readonly members in
        # `_PyHeapType_GET_MEMBERS(cur)` are decref'd. Raw C fields in heap types (e.g. `select.kevent`,
        # `_testcapi.ManagedDictType`, `_random.Random`) are never object slots.
        cur: ptr = tp
        n_members_total: i64 = 0
        while cur != NULL and PyType(cur).tp_dealloc == SUBTYPE_DEALLOC_ADDR:
            nm: i64 = PyVarObj(cur).ob_size
            if nm != 0:
                if nm < 0 or n_members_total + nm > 64:
                    return 1
                meta: ptr = PyObj(cur).ob_type
                if (PyType(meta).tp_flags & u64(TPFLAGS_ITEMS_AT_END)) == u64(0):
                    return 1
                mp_base: ptr = cur + PyType(meta).tp_basicsize
                mi: i64 = 0
                while mi < nm:
                    mp_ptr: ptr = mp_base + mi * MEMBERDEF_SIZE
                    mp = PyMemberDef(mp_ptr)
                    if mp.type == i32(PY_T_OBJECT_EX) and (mp.flags & i32(PY_READONLY)) == i32(0):
                        if (mp.flags & i32(PY_RELATIVE_OFFSET | PY_AFTER_ITEMS)) != i32(0):
                            return 1
                        moff: i64 = mp.offset
                        if moff < OBJECT_SIZE or moff + 8 > bsz:
                            return 1
                        n_obj_slots += 1
                        if n_obj_slots > 16:
                            return 1
                        if not _nl_push_slot(nl, obj + moff, load_ptr(obj, moff), NULL, tid, sub_fm):
                            return 1
                    mi += 1
                n_members_total += nm
            cur = PyType(cur).tp_base

    if base == ptr(TUPLE_TYPE_ADDR):
        if bsz != TUPLE_BASICSIZE or has_iv:
            return 1
        if not _nl_scan_tuple(nl, obj, tid, u32(0) if (not has_mdict and n_obj_slots == 0) else sub_fm):
            return 1
    elif base == ptr(UNICODE_TYPE_ADDR):
        if bsz != UNICODE_BASICSIZE or has_iv:
            return 1
    elif base == ptr(BYTES_TYPE_ADDR):
        if bsz != BYTES_BASICSIZE or has_iv:
            return 1
    elif base == ptr(INT_TYPE_ADDR):
        if bsz != INT_BASICSIZE or has_iv:
            return 1
    elif base == ptr(LIST_TYPE_ADDR):
        if not _nl_scan_list(nl, obj, tid, sub_fm):
            return 1
    elif base == ptr(DICT_TYPE_ADDR):
        if not _nl_scan_dict(nl, obj, tid, sub_fm):
            return 1

    if has_mdict:
        mdict: ptr = load_ptr(obj, MANAGED_DICT_OFF)
        if mdict == NULL:
            if has_iv:
                vals_m: ptr = obj + bsz
                if PyDictValues(vals_m).valid == u8(0) or not _nl_scan_dict_values(nl, vals_m, tid, sub_fm):
                    return 1
        else:
            if not _is_unique_obj(mdict, tid) or PyObj(mdict).ob_type != DICT_TYPE_ADDR:
                return 1
            if (PyDict(mdict).ma_watcher_tag & u64(DICT_WATCHER_MASK)) != u64(0):
                return 1
            if has_iv and PyDictValues(obj + bsz).valid != u8(0):
                vals_s: ptr = obj + bsz
                if PyDict(mdict).ma_values != vals_s or not _nl_scan_dict_values(nl, vals_s, tid, sub_fm):
                    return 1
            else:
                if PyDict(mdict).ma_values != NULL or not _nl_scan_dict_keys(nl, PyDict(mdict).ma_keys, tid, sub_fm):
                    return 1

    if _nl_finish(nl):
        _dealloc_unique(obj)
        return 0
    return 1


# cpy: Objects/enumobject.c:enum_dealloc, Objects/enumobject.c:reversed_dealloc
# cpy: Objects/listobject.c:listreviter_dealloc, Objects/methodobject.c:meth_dealloc
# cpy: Modules/itertoolsmodule.c:accumulate_dealloc, Modules/itertoolsmodule.c:chain_dealloc
# cpy: Modules/_collectionsmodule.c:dequeiter_dealloc
@mir_fn
def ll_close_extra_if_nofin(obj: ptr, tp: ptr, tstate: ptr, tid: u64) -> i32:
    nl: ptr = stack_alloc(72)
    if tp == ACCUMULATE_TYPE_ADDR:
        if not _type_decref_safe(tp, tstate, tid):
            return 1
        _nl_init(nl)
        if (
                _nl_push(nl, load_ptr(obj, ACCUMULATE_TOTAL_OFF), tid, u32(36)) and
                _nl_scan_seq_iter_child(nl, load_ptr(obj, ACCUMULATE_IT_OFF), tid, u32(36)) and
                _nl_push(nl, load_ptr(obj, ACCUMULATE_BINOP_OFF), tid, u32(36)) and
                _nl_push(nl, load_ptr(obj, ACCUMULATE_INITIAL_OFF), tid, u32(36)) and
                _nl_finish(nl)
        ):
            _dealloc_unique(obj)
            return 0
        return 1

    if tp == ENUM_TYPE_ADDR:
        _nl_init(nl)
        if not _nl_scan_seq_iter_child(nl, load_ptr(obj, ENUM_SIT_OFF), tid, u32(36)):
            return 1
        eres: ptr = load_ptr(obj, ENUM_RESULT_OFF)
        if eres != NULL and _is_unique_obj(eres, tid) and PyObj(eres).ob_type == TUPLE_TYPE_ADDR:
            if not _nl_scan_tuple(nl, eres, tid, u32(36)):
                return 1
        elif not _nl_push(nl, eres, tid, u32(36)):
            return 1
        if _nl_push(nl, load_ptr(obj, ENUM_LONGINDEX_OFF), tid, u32(36)) and _nl_finish(nl):
            _dealloc_unique(obj)
            return 0
        return 1

    if tp in (REVERSED_TYPE_ADDR, LISTREVITER_TYPE_ADDR):
        rseq: ptr = load_ptr(obj, REVERSED_SEQ_OFF if tp == REVERSED_TYPE_ADDR else LISTREVITER_SEQ_OFF)
        if _elem_fast_safe(rseq, tid, u32(1)):
            _dealloc_unique(obj)
            return 0
        if rseq != NULL and _is_unique_obj(rseq, tid):
            rtp: ptr = PyObj(rseq).ob_type
            _nl_init(nl)
            if rtp == TUPLE_TYPE_ADDR:
                if _nl_scan_tuple(nl, rseq, tid, u32(0)) and _nl_finish(nl):
                    _dealloc_unique(obj)
                    return 0
                return 1
            if rtp == LIST_TYPE_ADDR:
                if _nl_scan_list(nl, rseq, tid, u32(0)) and _nl_finish(nl):
                    _dealloc_unique(obj)
                    return 0
                return 1
        return 1

    if tp == CHAIN_TYPE_ADDR:
        if not _type_decref_safe(tp, tstate, tid):
            return 1
        _nl_init(nl)
        if (
                _nl_scan_seq_iter_child(nl, load_ptr(obj, CHAIN_SOURCE_OFF), tid, u32(64)) and
                _nl_scan_seq_iter_child(nl, load_ptr(obj, CHAIN_ACTIVE_OFF), tid, u32(64)) and
                _nl_finish(nl)
        ):
            _dealloc_unique(obj)
            return 0
        return 1

    if tp == DEQUE_ITER_TYPE_ADDR:
        if _type_decref_safe(tp, tstate, tid) and _elem_fast_safe(load_ptr(obj, DEQUE_ITER_DEQUE_OFF), tid, u32(1)):
            _dealloc_unique(obj)
            return 0
        return 1

    if tp == CFUNCTION_TYPE_ADDR:
        if load_ptr(obj, CFUNCTION_WEAKREFLIST_OFF) == NULL:
            cs: ptr = load_ptr(obj, CFUNCTION_SELF_OFF)
            cm: ptr = load_ptr(obj, CFUNCTION_MODULE_OFF)
            cmin: u32 = u32(2) if cs == cm else u32(1)
            if _elem_fast_safe(cs, tid, cmin) and _elem_fast_safe(cm, tid, cmin):
                _dealloc_unique(obj)
                return 0
            _nl_init(nl)
            if (
                    _nl_push_slot(nl, obj + CFUNCTION_SELF_OFF, cs, NULL, tid, u32(2)) and
                    _nl_push_slot(nl, obj + CFUNCTION_MODULE_OFF, cm, NULL, tid, u32(2)) and
                    _nl_finish(nl)
            ):
                _dealloc_unique(obj)
                return 0
        return 1

    if tp == CONTEXT_TOKEN_TYPE_ADDR:
        _nl_init(nl)
        if (
                _nl_push_slot(nl, obj + TOKEN_CTX_OFF, load_ptr(obj, TOKEN_CTX_OFF), NULL, tid, u32(3)) and
                _nl_push_slot(nl, obj + TOKEN_VAR_OFF, load_ptr(obj, TOKEN_VAR_OFF), NULL, tid, u32(3)) and
                _nl_push_slot(nl, obj + TOKEN_OLDVAL_OFF, load_ptr(obj, TOKEN_OLDVAL_OFF), NULL, tid, u32(3)) and
                _nl_finish(nl)
        ):
            _dealloc_unique(obj)
            return 0
        return 1

    if tp == ZIP_TYPE_ADDR:
        # Up to 8 iterators x 32-element unique list/tuple + 32-element result tuple = 288 max child refs.
        _nl_init(nl)
        zit: ptr = load_ptr(obj, ZIP_ITTUPLE_OFF)
        if zit != NULL and _is_unique_obj(zit, tid) and PyObj(zit).ob_type == TUPLE_TYPE_ADDR:
            zn: i64 = PyTuple(zit).ob_size
            if zn > 8:
                return 1
            zi: i64 = 0
            while zi < zn:
                if not _nl_scan_seq_iter_child(nl, PyTuple(zit).ob_item[zi], tid, u32(288)):
                    return 1
                zi += 1
        elif not _nl_push(nl, zit, tid, u32(288)):
            return 1
        zres: ptr = load_ptr(obj, ZIP_RESULT_OFF)
        if zres != NULL and _is_unique_obj(zres, tid) and PyObj(zres).ob_type == TUPLE_TYPE_ADDR:
            if not _nl_scan_tuple(nl, zres, tid, u32(288)):
                return 1
        elif not _nl_push(nl, zres, tid, u32(288)):
            return 1
        if _nl_finish(nl):
            _dealloc_unique(obj)
            return 0
        return 1

    return 1


# cpy: Objects/funcobject.c:func_dealloc, Objects/cellobject.c:cell_dealloc
@mir_fn
def ll_close_func_if_nofin(obj: ptr, tstate: ptr, tid: u64) -> i32:
    interp: ptr = load_ptr(tstate, TSTATE_INTERP_OFF)
    active_w: u8 = atomic_load_u8_relaxed(interp, INTERP_ACTIVE_FUNC_WATCHERS_OFF)
    paal_w: u8 = atomic_load_u8_relaxed(ptr(PAAL_FUNC_WATCHER_MASK_ADDR), 0)
    if (active_w & (paal_w ^ u8(0xFF))) != u8(0):
        return 1
    if (
            load_ptr(obj, FUNC_WEAKREFLIST_OFF) != NULL or
            load_ptr(obj, FUNC_DICT_OFF) != NULL or
            load_ptr(obj, FUNC_ANNOTATIONS_OFF) != NULL or
            load_ptr(obj, FUNC_ANNOTATE_OFF) != NULL or
            load_ptr(obj, FUNC_TYPEPARAMS_OFF) != NULL
    ):
        return 1

    nl: ptr = stack_alloc(72)
    _nl_init(nl)
    # 7 fixed fields + <=32 defaults + <=64 kwdefaults (k+v) + <=16 closure cells = 119 max child refs.
    fm_f: u32 = u32(120)
    if not (
            _nl_push(nl, load_ptr(obj, FUNC_CODE_OFF), tid, fm_f) and
            _nl_push(nl, load_ptr(obj, FUNC_GLOBALS_OFF), tid, fm_f) and
            _nl_push(nl, load_ptr(obj, FUNC_BUILTINS_OFF), tid, fm_f) and
            _nl_push(nl, load_ptr(obj, FUNC_NAME_OFF), tid, fm_f) and
            _nl_push(nl, load_ptr(obj, FUNC_QUALNAME_OFF), tid, fm_f) and
            _nl_push(nl, load_ptr(obj, FUNC_DOC_OFF), tid, fm_f) and
            _nl_push(nl, load_ptr(obj, FUNC_MODULE_OFF), tid, fm_f)
    ):
        return 1

    fdef: ptr = load_ptr(obj, FUNC_DEFAULTS_OFF)
    if fdef != NULL:
        if _is_unique_obj(fdef, tid) and PyObj(fdef).ob_type == TUPLE_TYPE_ADDR:
            if not _nl_scan_tuple(nl, fdef, tid, fm_f):
                return 1
        elif not _nl_push(nl, fdef, tid, fm_f):
            return 1

    fkw: ptr = load_ptr(obj, FUNC_KWDEFAULTS_OFF)
    if fkw != NULL:
        if _is_unique_obj(fkw, tid) and PyObj(fkw).ob_type == DICT_TYPE_ADDR:
            if not _nl_scan_dict(nl, fkw, tid, fm_f):
                return 1
        elif not _nl_push(nl, fkw, tid, fm_f):
            return 1

    fcl: ptr = load_ptr(obj, FUNC_CLOSURE_OFF)
    if fcl != NULL:
        if _is_unique_obj(fcl, tid) and PyObj(fcl).ob_type == TUPLE_TYPE_ADDR:
            cn: i64 = PyTuple(fcl).ob_size
            if cn > 16:
                return 1
            ci: i64 = 0
            while ci < cn:
                cel: ptr = PyTuple(fcl).ob_item[ci]
                if not _nl_push(nl, cel, tid, fm_f):
                    if cel != NULL and _is_unique_obj(cel, tid) and PyObj(cel).ob_type == CELL_TYPE_ADDR:
                        cval: ptr = load_ptr(cel, CELL_REF_OFF)
                        if not _nl_push_slot(nl, cel + CELL_REF_OFF, cval, NULL, tid, fm_f):
                            return 1
                    else:
                        return 1
                ci += 1
        elif not _nl_push(nl, fcl, tid, fm_f):
            return 1

    if _nl_finish(nl):
        _dealloc_unique(obj)
        return 0
    return 1


# cpy: Objects/tupleobject.c:tuple_dealloc, Objects/listobject.c:list_dealloc, Objects/dictobject.c:dict_dealloc
# cpy: Objects/setobject.c:set_dealloc, Objects/genobject.c:gen_dealloc, Objects/typeobject.c:subtype_dealloc
# cpy: Objects/classobject.c:method_dealloc, Objects/sliceobject.c:slice_dealloc, Modules/_sre/sre.c:match_dealloc
# cpy: Objects/iterobject.c:calliter_dealloc
@mir_fn
def ll_close_unique_if_nofin(obj: ptr, tp: ptr, tstate: ptr, tid: u64) -> i32:
    nl: ptr = stack_alloc(72)

    if tp == TUPLE_TYPE_ADDR:
        tn: i64 = PyTuple(obj).ob_size
        if tn == 0:
            cpy.Py_DecRef(obj)
            return 0
        if tn <= 32:
            _nl_init(nl)
            nested_used: i64 = 0
            ti: i64 = 0
            while ti < tn:
                tel: ptr = PyTuple(obj).ob_item[ti]
                if not _nl_push(nl, tel, tid, u32(96)):
                    if tel != NULL and _is_unique_obj(tel, tid):
                        if _is_simple_str_sub(tel, tstate, tid):
                            ti += 1
                            continue
                        if nested_used == 0:
                            tetp: ptr = PyObj(tel).ob_type
                            if tetp == LIST_TYPE_ADDR and _nl_scan_list(nl, tel, tid, u32(96)):
                                nested_used = 1
                                ti += 1
                                continue
                            if tetp == TUPLE_TYPE_ADDR and _nl_scan_tuple(nl, tel, tid, u32(96)):
                                nested_used = 1
                                ti += 1
                                continue
                            if tetp == DICT_TYPE_ADDR and _nl_scan_dict(nl, tel, tid, u32(96)):
                                nested_used = 1
                                ti += 1
                                continue
                    return 1
                ti += 1
            if _nl_finish(nl):
                _dealloc_unique(obj)
                return 0
        return 1

    if tp == LIST_TYPE_ADDR:
        lst = PyList(obj)
        ln: i64 = lst.ob_size
        if ln == 0:
            _dealloc_unique(obj)
            return 0
        items_l: ptr = lst.ob_item
        if items_l != NULL and ln <= 256:
            _nl_init(nl)
            # Outer elements (<=ln) + up to 4 nested unique containers (<=64 refs each) = ln + 256 max child refs.
            fm_l: u32 = u32(ln + 256)
            nested_l: i64 = 0
            li: i64 = 0
            while li < ln:
                el_l: ptr = load_ptr(items_l, li * 8)
                if not _nl_push_slot(nl, items_l + li * 8, el_l, NONE_ADDR, tid, fm_l):
                    if el_l != NULL and _is_unique_obj(el_l, tid):
                        if _is_simple_str_sub(el_l, tstate, tid):
                            li += 1
                            continue
                        eltp: ptr = PyObj(el_l).ob_type
                        if eltp == TUPLE_TYPE_ADDR and _is_pure_leaf_tuple(el_l):
                            li += 1
                            continue
                        if eltp == LIST_TYPE_ADDR and PyList(el_l).ob_size == 0:
                            li += 1
                            continue
                        if nested_l < 4:
                            if eltp == TUPLE_TYPE_ADDR and _nl_scan_tuple(nl, el_l, tid, fm_l):
                                nested_l += 1
                                li += 1
                                continue
                            if eltp == LIST_TYPE_ADDR and _nl_scan_list(nl, el_l, tid, fm_l):
                                nested_l += 1
                                li += 1
                                continue
                            if eltp == DICT_TYPE_ADDR and _nl_scan_dict(nl, el_l, tid, fm_l):
                                nested_l += 1
                                li += 1
                                continue
                    return 1
                li += 1
            if _nl_finish(nl):
                _dealloc_unique(obj)
                return 0
        return 1

    if tp == TUPLEITER_TYPE_ADDR:
        tseq: ptr = PyTupleIter(obj).it_seq
        if _elem_fast_safe(tseq, tid, u32(1)):
            _dealloc_unique(obj)
            return 0
        if tseq != NULL and _is_unique_obj(tseq, tid) and PyObj(tseq).ob_type == TUPLE_TYPE_ADDR:
            _nl_init(nl)
            if _nl_scan_tuple(nl, tseq, tid, u32(0)) and _nl_finish(nl):
                _dealloc_unique(obj)
                return 0
        return 1

    if tp == LISTITER_TYPE_ADDR:
        lseq: ptr = PyListIter(obj).it_seq
        if _elem_fast_safe(lseq, tid, u32(1)):
            _dealloc_unique(obj)
            return 0
        if lseq != NULL and _is_unique_obj(lseq, tid) and PyObj(lseq).ob_type == LIST_TYPE_ADDR:
            _nl_init(nl)
            if _nl_scan_list(nl, lseq, tid, u32(0)) and _nl_finish(nl):
                _dealloc_unique(obj)
                return 0
        return 1

    if tp == DICT_TYPE_ADDR:
        _nl_init(nl)
        if _nl_scan_dict(nl, obj, tid, u32(0)) and _nl_finish(nl):
            _dealloc_unique(obj)
            return 0
        return 1

    if tp == CALLITER_TYPE_ADDR:
        fn: ptr = load_ptr(obj, CALLITER_CALLABLE_OFF)
        sent: ptr = load_ptr(obj, CALLITER_SENTINEL_OFF)
        if likely(fn == NULL and sent == NULL):
            _dealloc_unique(obj)
            return 0
        _nl_init(nl)
        if fn != NULL and _is_unique_obj(fn, tid):
            ftp: ptr = PyObj(fn).ob_type
            if ftp == METHOD_TYPE_ADDR:
                if (
                        load_ptr(fn, METHOD_WEAKREFLIST_OFF) != NULL or
                        not _nl_push(nl, load_ptr(fn, METHOD_FUNC_OFF), tid, u32(3)) or
                        not _nl_push(nl, load_ptr(fn, METHOD_SELF_OFF), tid, u32(3))
                ):
                    return 1
            elif ftp == CFUNCTION_TYPE_ADDR:
                if (
                        load_ptr(fn, CFUNCTION_WEAKREFLIST_OFF) != NULL or
                        not _nl_push(nl, load_ptr(fn, CFUNCTION_SELF_OFF), tid, u32(3)) or
                        not _nl_push(nl, load_ptr(fn, CFUNCTION_MODULE_OFF), tid, u32(3))
                ):
                    return 1
            elif not _nl_push(nl, fn, tid, u32(3)):
                return 1
        elif not _nl_push(nl, fn, tid, u32(3)):
            return 1
        if _nl_push(nl, sent, tid, u32(3)) and _nl_finish(nl):
            _dealloc_unique(obj)
            return 0
        return 1

    if tp == METHOD_TYPE_ADDR:
        if load_ptr(obj, METHOD_WEAKREFLIST_OFF) == NULL:
            mf: ptr = load_ptr(obj, METHOD_FUNC_OFF)
            ms: ptr = load_ptr(obj, METHOD_SELF_OFF)
            mmin: u32 = u32(2) if mf == ms else u32(1)
            if _elem_fast_safe(mf, tid, mmin) and _elem_fast_safe(ms, tid, mmin):
                _dealloc_unique(obj)
                return 0
            _nl_init(nl)
            if (
                    _nl_push_slot(nl, obj + METHOD_FUNC_OFF, mf, NONE_ADDR, tid, u32(2)) and
                    _nl_push_slot(nl, obj + METHOD_SELF_OFF, ms, NULL, tid, u32(2)) and
                    _nl_finish(nl)
            ):
                _dealloc_unique(obj)
                return 0
        return 1

    if tp == METHOD_WRAPPER_TYPE_ADDR:
        wd: ptr = load_ptr(obj, MW_DESCR_OFF)
        ws: ptr = load_ptr(obj, MW_SELF_OFF)
        wmin: u32 = u32(2) if wd == ws else u32(1)
        if _elem_fast_safe(wd, tid, wmin) and _elem_fast_safe(ws, tid, wmin):
            _dealloc_unique(obj)
            return 0
        _nl_init(nl)
        if (
                _nl_push_slot(nl, obj + MW_DESCR_OFF, wd, NULL, tid, u32(2)) and
                _nl_push_slot(nl, obj + MW_SELF_OFF, ws, NULL, tid, u32(2)) and
                _nl_finish(nl)
        ):
            _dealloc_unique(obj)
            return 0
        return 1

    if tp == GEN_TYPE_ADDR or tp == CORO_TYPE_ADDR:  # noqa: SIM109
        if (
                load_ptr(obj, GEN_WEAKREFLIST_OFF) == NULL and
                load_u8(obj, GEN_FRAME_STATE_OFF) == u8(FRAME_CLEARED) and
                load_ptr(obj, GEN_EXC_VALUE_OFF) == NULL and
                load_ptr(obj, GEN_ORIGIN_OFF) == NULL
        ):
            _nl_init(nl)
            f_exec: sr = load_sr(obj, GEN_IFRAME_OFF + FRAME_EXEC_OFF)
            exec_ok: bool_ = (
                f_exec == STACKREF_NULL or
                (u64(f_exec) & STACKREF_TAG_REFCNT) != u64(0) or
                _nl_push(nl, sr_as_obj_borrow(f_exec), tid, u32(3))
            )
            if (
                    exec_ok and
                    _nl_push(nl, load_ptr(obj, GEN_NAME_OFF), tid, u32(3)) and
                    _nl_push(nl, load_ptr(obj, GEN_QUALNAME_OFF), tid, u32(3)) and
                    _nl_finish(nl)
            ):
                _dealloc_unique(obj)
                return 0
        return 1

    if tp == FUNC_TYPE_ADDR:
        return stub_call(ll_close_func_if_nofin, obj, tstate, tid)

    if tp == CELL_TYPE_ADDR:
        _nl_init(nl)
        if _nl_push_slot(nl, obj + CELL_REF_OFF, load_ptr(obj, CELL_REF_OFF), NULL, tid, u32(1)) and _nl_finish(nl):
            _dealloc_unique(obj)
            return 0
        return 1

    if tp == SRE_MATCH_TYPE_ADDR:
        if _type_decref_safe(tp, tstate, tid) and load_ptr(obj, SRE_MATCH_REGS_OFF) == NULL:
            ms_s: ptr = load_ptr(obj, SRE_MATCH_STRING_OFF)
            ms_p: ptr = load_ptr(obj, SRE_MATCH_PATTERN_OFF)
            smin: u32 = u32(2) if ms_s == ms_p else u32(1)
            if _elem_fast_safe(ms_s, tid, smin) and _elem_fast_safe(ms_p, tid, smin):
                _dealloc_unique(obj)
                return 0
        return 1

    if tp in (DICT_KEYS_TYPE_ADDR, DICT_ITEMS_TYPE_ADDR, DICT_VALUES_TYPE_ADDR):
        vd: ptr = load_ptr(obj, DICTVIEW_DICT_OFF)
        if _elem_fast_safe(vd, tid, u32(1)):
            _dealloc_unique(obj)
            return 0
        if vd != NULL and _is_unique_obj(vd, tid) and PyObj(vd).ob_type == DICT_TYPE_ADDR:
            _nl_init(nl)
            if _nl_scan_dict(nl, vd, tid, u32(0)) and _nl_finish(nl):
                _dealloc_unique(obj)
                return 0
        return 1

    if tp in (DICT_KEYITER_TYPE_ADDR, DICT_VALUEITER_TYPE_ADDR, DICT_ITEMITER_TYPE_ADDR):
        _nl_init(nl)
        did: ptr = load_ptr(obj, DICTITER_DICT_OFF)
        if did != NULL and _is_unique_obj(did, tid) and PyObj(did).ob_type == DICT_TYPE_ADDR:
            if not _nl_scan_dict(nl, did, tid, u32(96)):
                return 1
        elif not _nl_push(nl, did, tid, u32(96)):
            return 1
        dres: ptr = load_ptr(obj, DICTITER_RESULT_OFF)
        if dres != NULL and _is_unique_obj(dres, tid) and PyObj(dres).ob_type == TUPLE_TYPE_ADDR:
            if not _nl_scan_tuple(nl, dres, tid, u32(96)):
                return 1
        elif not _nl_push(nl, dres, tid, u32(96)):
            return 1
        if _nl_finish(nl):
            _dealloc_unique(obj)
            return 0
        return 1

    if tp in (UNICODE_ASCII_ITER_TYPE_ADDR, UNICODEITER_TYPE_ADDR):
        if _elem_fast_safe(load_ptr(obj, UNICODEITER_SEQ_OFF), tid, u32(1)):
            _dealloc_unique(obj)
            return 0
        return 1

    if tp in (SET_TYPE_ADDR, FROZENSET_TYPE_ADDR):
        so = PySet(obj)
        if so.weakreflist != NULL:
            return 1
        used: i64 = so.used
        if used == 0:
            _dealloc_unique(obj)
            return 0
        mask: i64 = so.mask
        if used <= 128 and mask < 256:
            _nl_init(nl)
            tbl: ptr = so.table
            fm_s: u32 = u32(used)
            si: i64 = 0
            while si <= mask:
                sk: ptr = load_ptr(tbl, si * SETENTRY_SIZE + SETENTRY_KEY_OFF)
                if sk != NULL and sk != ptr(SET_DUMMY_ADDR) and not _nl_push(nl, sk, tid, fm_s):
                    return 1
                si += 1
            if _nl_finish(nl):
                _dealloc_unique(obj)
                return 0
        return 1

    if tp == SLICE_TYPE_ADDR:
        _nl_init(nl)
        if (
                _nl_push(nl, load_ptr(obj, SLICE_START_OFF), tid, u32(3)) and
                _nl_push(nl, load_ptr(obj, SLICE_STOP_OFF), tid, u32(3)) and
                _nl_push(nl, load_ptr(obj, SLICE_STEP_OFF), tid, u32(3)) and
                _nl_finish(nl)
        ):
            _dealloc_unique(obj)
            return 0
        return 1

    if PyType(tp).tp_dealloc == SUBTYPE_DEALLOC_ADDR:
        return stub_call(ll_close_subtype_if_nofin, obj, tp, tstate, tid)

    return stub_call(ll_close_extra_if_nofin, obj, tp, tstate, tid)


# cpy: Include/internal/pycore_stackref.h:PyStackRef_CLOSE, Include/refcount.h:Py_DECREF
# cpy: Include/internal/pycore_freelist.h:_PyFreeList_Push, Include/internal/pycore_object.h:_Py_DECREF_TYPE
# cpy: Include/internal/pycore_object_deferred.h:_PyObject_HasDeferredRefcount
# cpy: Objects/weakrefobject.c:weakref_dealloc
@mir_fn
def ll_close_sr_if_nofin(ref: sr, tstate: ptr, tid: u64) -> i32:
    if ref == STACKREF_NULL or (u64(ref) & STACKREF_TAG_REFCNT) != 0:
        return 0
    obj: ptr = sr_as_obj_borrow(ref)
    o = PyObj(obj)
    local: u32 = o.ob_ref_local
    if unlikely(local == u32(IMMORTAL_LOCAL)):
        return 0

    otid: u64 = o.ob_tid
    if likely(otid == tid):
        if likely(local > u32(1)):
            o.ob_ref_local = local - u32(1)
            return 0
    elif likely(rt.rt_close_shared_quiet(obj) == 0):
        return 0

    tp: ptr = o.ob_type
    if tp == INT_TYPE_ADDR or tp == FLOAT_TYPE_ADDR:  # noqa: SIM109
        if likely(otid == tid and local == u32(1)):
            if likely(atomic_load_u64_acquire(obj + OB_REF_SHARED_OFF) == u64(0)):
                if _try_push_freelist_zero_shared0(obj, tp, tstate):
                    return 0
                _dealloc_unique(obj)
                return 0
            o.ob_ref_local = u32(0)
            cpy._Py_MergeZeroLocalRefcount(obj)  # noqa: SLF001
            return 0

        cpy.Py_DecRef(obj)
        return 0

    if tp in (
            UNICODE_TYPE_ADDR,
            BYTES_TYPE_ADDR,
            BYTEARRAY_TYPE_ADDR,
            BOOL_TYPE_ADDR,
            NONE_TYPE_ADDR,
            COMPLEX_TYPE_ADDR,
            RANGE_TYPE_ADDR,
            RANGEITER_TYPE_ADDR,
    ):
        if likely(otid == tid and local == u32(1)):
            if likely(atomic_load_u64_acquire(obj + OB_REF_SHARED_OFF) == u64(0)):
                _dealloc_unique(obj)
                return 0
            o.ob_ref_local = u32(0)
            cpy._Py_MergeZeroLocalRefcount(obj)  # noqa: SLF001
            return 0
        cpy.Py_DecRef(obj)
        return 0

    if (o.ob_gc_bits & u8(GC_BITS_DEFERRED)) != u8(0):
        cpy.Py_DecRef(obj)
        return 0

    if tp == WEAKREF_TYPE_ADDR and _is_weakref_nocb(obj):
        cpy.Py_DecRef(obj)
        return 0

    t = PyType(tp)
    if t.tp_dealloc == STRUCT_DEALLOC_POD_ADDR and t.tp_finalize == NULL:
        if _type_decref_safe(tp, tstate, tid):
            cpy.Py_DecRef(obj)
            return 0

    if likely(otid == tid and local == u32(1) and atomic_load_u64_acquire(obj + OB_REF_SHARED_OFF) == u64(0)):
        if tp == LIST_TYPE_ADDR and PyList(obj).ob_item == NULL:
            if _try_push_freelist_zero_shared0(obj, tp, tstate):
                return 0
        return stub_call(ll_close_unique_if_nofin, obj, tp, tstate, tid)

    return 1


# cpy: Objects/floatobject.c:float_pow, Include/internal/pycore_pymath.h:_Py_ADJUST_ERANGE1
@mir_fn
def ll_float_pow(iv: f64, iw: f64) -> f64:
    if unlikely(not (iv > 0.0) or iv == 1.0 or iw == 0.0):
        return NAN_F64
    if unlikely(((f64_bits(iv) >> 52) & 0x7FF) == 0x7FF or ((f64_bits(iw) >> 52) & 0x7FF) == 0x7FF):
        return NAN_F64
    ix: f64 = cpy.pow(iv, iw)
    if unlikely(((f64_bits(ix) >> 52) & 0x7FF) == 0x7FF):
        return NAN_F64
    return ix


# cpy: Python/bytecodes.c:BINARY_SLICE, Objects/sliceobject.c:PySlice_New
# cpy: Objects/abstract.c:PyObject_GetItem
@mir_fn
def ll_binary_slice(container: ptr, start: ptr, stop: ptr) -> ptr:
    sl: ptr = cpy.PySlice_New(start, stop, NULL)
    if unlikely(sl == NULL):
        return NULL
    res: ptr = cpy.PyObject_GetItem(container, sl)
    cpy.Py_DecRef(sl)
    return res


# cpy: Python/bytecodes.c:STORE_SLICE, Objects/sliceobject.c:PySlice_New
# cpy: Objects/abstract.c:PyObject_SetItem
@mir_fn
def ll_store_slice(container: ptr, start: ptr, stop: ptr, v: ptr) -> i32:
    sl: ptr = cpy.PySlice_New(start, stop, NULL)
    if unlikely(sl == NULL):
        return -1
    err: i32 = cpy.PyObject_SetItem(container, sl, v)
    cpy.Py_DecRef(sl)
    return err


# cpy: Python/bytecodes.c:FORMAT_SIMPLE, Objects/abstract.c:PyObject_Format
@mir_fn
def ll_format_simple(value: ptr) -> ptr:
    tp: ptr = PyObj(value).ob_type
    if tp == UNICODE_TYPE_ADDR:
        cpy.Py_IncRef(value)
        return value

    if tp == INT_TYPE_ADDR:
        return _int_to_str_inline(value)
    return cpy.PyObject_Format(value, NULL)


# cpy: Objects/weakrefobject.c:weakref_vectorcall, Objects/weakrefobject.c:PyWeakref_GetRef
@mir_fn
def ll_weakref_call(wr: ptr) -> ptr:
    out: ptr = stack_alloc(8)
    store_ptr(out, NULL)
    rc: i32 = cpy.PyWeakref_GetRef(wr, out)
    obj: ptr = load_ptr(out)
    if rc < 0 or obj == NULL:
        cpy.PyErr_Clear()
        return NONE_ADDR

    return obj


# cpy: Python/bytecodes.c:UNARY_NOT, Objects/object.c:PyObject_IsTrue
@mir_fn
def ll_unary_not(value: ptr) -> ptr:
    return TRUE_ADDR if value == FALSE_ADDR else FALSE_ADDR


# cpy: Include/internal/pycore_long.h:_PyLong_SMALL_INTS, Objects/longobject.c:PyLong_FromLongLong
@mir_fn
def ll_small_int(oparg: u32) -> sr:
    addr: u64 = u64(SMALL_INT_ZERO_ADDR) + u64(oparg) * u64(SMALL_INT_STRIDE)
    return sr(addr | u64(STACKREF_TAG_REFCNT))


# cpy: Objects/abstract.c:PyObject_SetItem
@mir_fn
def ll_setitem(container: ptr, sub: ptr, v: ptr) -> ptr:
    return ptr(1) if cpy.PyObject_SetItem(container, sub, v) == 0 else NULL


# cpy: Python/bytecodes.c:SET_ADD, Objects/setobject.c:PySet_Add
@mir_fn
def ll_set_add(s: ptr, v: ptr) -> i32:
    tp: ptr = PyObj(s).ob_type
    if unlikely(tp != SET_TYPE_ADDR):
        name: ptr = cpy.PyUnicode_FromString(PyType(tp).tp_name)
        if name != NULL:
            parts: ptr = stack_alloc(24)
            store_ptr(parts, 0, QUOTE_STR_ADDR)
            store_ptr(parts, 8, name)
            store_ptr(parts, 16, NOT_A_SET_SUFFIX_ADDR)
            msg: ptr = cpy.PyUnicode_JoinArray(EMPTY_STR_ADDR, parts, 3)
            cpy.Py_DecRef(name)
            if msg != NULL:
                cpy.PyErr_SetObject(TYPE_ERROR_ADDR, msg)
                cpy.Py_DecRef(msg)

        return -1

    return cpy.PySet_Add(s, v)


# cpy: Objects/typeobject.c:slot_tp_init
@mir_fn
def ll_init_non_none_error(res: ptr) -> None:
    tp: ptr = PyObj(res).ob_type
    raw_name: ptr = cpy.PyUnicode_FromString(PyType(tp).tp_name)
    if raw_name != NULL:
        short_name: ptr = cpy.PyUnicode_Substring(raw_name, 0, 200)
        cpy.Py_DecRef(raw_name)
        if short_name != NULL:
            parts: ptr = stack_alloc(24)
            store_ptr(parts, 0, INIT_ERR_PREFIX_ADDR)
            store_ptr(parts, 8, short_name)
            store_ptr(parts, 16, QUOTE_STR_ADDR)
            msg: ptr = cpy.PyUnicode_JoinArray(EMPTY_STR_ADDR, parts, 3)
            cpy.Py_DecRef(short_name)
            if msg != NULL:
                cpy.PyErr_SetObject(TYPE_ERROR_ADDR, msg)
                cpy.Py_DecRef(msg)

    cpy.Py_DecRef(res)


##
# Registration


def register(reg: StubRegistry) -> None:
    reg.register('ll_make_tuple_steal', ll_make_tuple_steal)
    reg.register('ll_make_tuple1_steal', ll_make_tuple1_steal)
    reg.register('ll_make_tuple2_steal', ll_make_tuple2_steal)
    reg.register('ll_make_tuple3_steal', ll_make_tuple3_steal)
    reg.register('ll_new_empty_list', ll_new_empty_list)
    reg.register('ll_new_empty_dict', ll_new_empty_dict)
    reg.register('ll_make_list_steal', ll_make_list_steal)
    reg.register('ll_build_list', ll_build_list)
    reg.register('ll_build_tuple', ll_build_tuple)
    reg.register('ll_build_set', ll_build_set)
    reg.register('ll_build_map', ll_build_map)
    reg.register('ll_build_slice_obj', ll_build_slice_obj)
    reg.register('ll_i64_to_str', ll_i64_to_str)
    reg.register('ll_int_to_str', ll_int_to_str)
    reg.register('ll_str_concat2', ll_str_concat2)
    reg.register('ll_str_concat3', ll_str_concat3)
    reg.register('ll_str_join_arr', ll_str_join_arr)
    reg.register('ll_build_string', ll_build_string)
    reg.register('ll_make_seq_iter_steal', ll_make_seq_iter_steal)
    reg.register('ll_str_iter_next_char', ll_str_iter_next_char)
    reg.register('ll_make_list_slice_iter_steal', ll_make_list_slice_iter_steal)
    reg.register('ll_make_bytes_slice_iter_steal', ll_make_bytes_slice_iter_steal)
    reg.register('ll_make_tuple_slice_iter_steal', ll_make_tuple_slice_iter_steal)
    reg.register('ll_make_enum_iter_steal', ll_make_enum_iter_steal)
    reg.register('ll_make_zip_iter_steal', ll_make_zip_iter_steal)
    reg.register('ll_make_dict_iter_steal', ll_make_dict_iter_steal)
    reg.register('ll_make_set_iter_steal', ll_make_set_iter_steal)
    reg.register('ll_range_unpack', ll_range_unpack)
    reg.register('ll_make_range_iter', ll_make_range_iter)
    reg.register('ll_make_rev_iter_steal', ll_make_rev_iter_steal)
    reg.register('ll_local_int', ll_local_int)
    reg.register('ll_local_float', ll_local_float)
    reg.register('ll_box_int_nonsmall', ll_box_int_nonsmall)
    reg.register('ll_box_float', ll_box_float)
    reg.register('ll_close_slots', ll_close_slots)
    reg.register('ll_decref_fast', ll_decref_fast)
    reg.register('ll_close_subtype_if_nofin', ll_close_subtype_if_nofin)
    reg.register('ll_close_extra_if_nofin', ll_close_extra_if_nofin)
    reg.register('ll_close_func_if_nofin', ll_close_func_if_nofin)
    reg.register('ll_close_unique_if_nofin', ll_close_unique_if_nofin)
    reg.register('ll_close_sr_if_nofin', ll_close_sr_if_nofin)
    reg.register('ll_float_pow', ll_float_pow)
    reg.register('ll_binary_slice', ll_binary_slice)
    reg.register('ll_store_slice', ll_store_slice)
    reg.register('ll_format_simple', ll_format_simple)
    reg.register('ll_weakref_call', ll_weakref_call)
    reg.register('ll_unary_not', ll_unary_not)
    reg.register('ll_small_int', ll_small_int)
    reg.register('ll_setitem', ll_setitem)
    reg.register('ll_set_add', ll_set_add)
    reg.register('ll_init_non_none_error', ll_init_non_none_error)
