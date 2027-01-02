"""
The memory layout of this exact CPython build, as the inlined internals need it: read from the _rt extension, where it
is computed with offsetof/sizeof against the real headers. Nothing here is hard-coded, so a layout change on a pin bump
surfaces as different numbers here rather than as a silent miscompile.
"""
import array
import ctypes as ct
import functools
import gc

from .. import _rt
from ..utils import dataclasses as dc


##


@dc.dataclass(frozen=True, slots=True)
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

    # _PyStackRef: bit 0 set (Py_TAG_REFCNT) = borrowed/deferred/immortal/NULL/tagged-int (closing is a no-op).
    stackref_tag_bits: int
    stackref_tag_refcnt: int
    stackref_null: int
    stackref_error: int
    stackref_size: int
    # tagged ints (PyStackRef_TagInt - virtual iterator indices & exception `lasti`): int_tag + i * int_scale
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
    frozendict_type_addr: int
    lazy_import_type_addr: int
    sentinel_type_addr: int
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
    # PyCodeObject._co_monitoring, its _co_instrumentation_version, and the tools by local event (16 bytes)
    code_monitoring_offset: int
    code_instrumentation_version_offset: int
    monitoring_local_tools_offset: int
    monitoring_local_size: int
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
        """AND mask recovering the PyObject* from a stackref (PyStackRef_AsPyObjectBorrow: ~Py_TAG_REFCNT)."""

        return ~self.stackref_tag_refcnt


@functools.cache
def object_layout() -> ObjectLayout:
    raw = _rt.get_object_layout()
    return ObjectLayout(**{f.name: raw[f.name] for f in dc.fields(ObjectLayout)})


@dc.dataclass(frozen=True, slots=True)
class ArrayLayout:
    """
    Runtime-probed memory layout of CPython's `array.array` object (`arrayobject`) and `struct arraydescr`, for
    direct locked/uncontended element access without per-element `PyObject_GetBuffer`/`PyBuffer_Release`. `valid` is
    False if any invariant does not verify on this interpreter build (callers fall back to the buffer protocol).
    """

    valid: bool
    ob_size_offset: int
    ob_item_offset: int
    allocated_offset: int
    ob_descr_offset: int
    ob_exports_offset: int
    descr_typecode_offset: int
    descr_itemsize_offset: int
    sizeof_c_short: int
    sizeof_c_int: int
    sizeof_c_long: int
    sizeof_c_long_long: int
    sizeof_c_float: int
    arrayiter_index_offset: int
    arrayiter_ao_offset: int


@functools.cache
def array_layout() -> ArrayLayout:
    obj_lay = object_layout()
    size_off = obj_lay.var_size_offset
    invalid = ArrayLayout(
        valid=False,
        ob_size_offset=size_off,
        ob_item_offset=0,
        allocated_offset=0,
        ob_descr_offset=0,
        ob_exports_offset=0,
        descr_typecode_offset=0,
        descr_itemsize_offset=0,
        sizeof_c_short=array.array('h').itemsize,
        sizeof_c_int=array.array('i').itemsize,
        sizeof_c_long=array.array('l').itemsize,
        sizeof_c_long_long=array.array('q').itemsize,
        sizeof_c_float=array.array('f').itemsize,
        arrayiter_index_offset=0,
        arrayiter_ao_offset=0,
    )

    try:
        arr_size = array.array.__basicsize__
        scan_end = min(size_off + 64, arr_size)
        a_d = array.array('d', [1.25, 2.5, 3.75])
        a_i = array.array('i', [10, 20, 30, 40])
        a_l = array.array('l', [1, 2, 3, 4, 5])
        a_q = array.array('q', [1, 2])

        if (
                ct.c_ssize_t.from_address(id(a_d) + size_off).value != 3 or
                ct.c_ssize_t.from_address(id(a_i) + size_off).value != 4
        ):
            return invalid

        buf_d = ct.addressof(ct.c_char.from_buffer(a_d))
        buf_i = ct.addressof(ct.c_char.from_buffer(a_i))
        item_off = -1
        for off in range(size_off + 8, scan_end, 8):
            vd = ct.c_uint64.from_address(id(a_d) + off).value
            vi = ct.c_uint64.from_address(id(a_i) + off).value
            if vd == buf_d and vi == buf_i:
                item_off = off
                break

        if item_off < 0:
            return invalid

        # Force buffer reallocation and verify `ob_item_offset` tracks the new buffer and `ob_size_offset` tracks len.
        a_d.extend([0.0] * 64)
        a_i.extend([0] * 64)
        if (
                ct.c_uint64.from_address(id(a_d) + item_off).value !=
                ct.addressof(ct.c_char.from_buffer(a_d)) or
                ct.c_uint64.from_address(id(a_i) + item_off).value !=
                ct.addressof(ct.c_char.from_buffer(a_i)) or
                ct.c_ssize_t.from_address(id(a_d) + size_off).value != len(a_d) or
                ct.c_ssize_t.from_address(id(a_i) + size_off).value != len(a_i)
        ):
            return invalid

        # Locate `ob_descr` (static `const struct arraydescr *`): first byte is ASCII typecode, itemsize follows.
        samples = (
            (a_d, ord('d'), a_d.itemsize),
            (a_i, ord('i'), a_i.itemsize),
            (a_l, ord('l'), a_l.itemsize),
            (a_q, ord('q'), a_q.itemsize),
        )
        descr_off = -1
        isz_off = -1
        for off in range(size_off + 8, scan_end, 8):
            if off == item_off:
                continue

            ptrs = [ct.c_uint64.from_address(id(a) + off).value for a, _, _ in samples]
            if any(p < 0x10000 for p in ptrs) or len(set(ptrs)) != len(samples):
                continue

            if not all(ct.c_ubyte.from_address(p).value == tc for p, (_, tc, _) in zip(ptrs, samples)):
                continue

            for cand_isz in (4, 8):
                if all(
                        ct.c_int32.from_address(p + cand_isz).value == isz
                        for p, (_, _, isz) in zip(ptrs, samples)
                ):
                    descr_off = off
                    isz_off = cand_isz
                    break

            if descr_off >= 0:
                break

        if descr_off < 0:
            return invalid

        # Locate `ob_exports` by toggling a live memoryview.
        exp_offs = [off for off in range(size_off + 8, scan_end, 8) if off not in (item_off, descr_off)]
        exp_before = {off: ct.c_ssize_t.from_address(id(a_i) + off).value for off in exp_offs}
        mv = memoryview(a_i)
        try:
            exp_during = {off: ct.c_ssize_t.from_address(id(a_i) + off).value for off in exp_offs}
        finally:
            mv.release()
        exp_after = {off: ct.c_ssize_t.from_address(id(a_i) + off).value for off in exp_offs}
        exp_cands = [off for off in exp_offs if exp_before[off] == 0 and exp_during[off] == 1 and exp_after[off] == 0]
        if len(exp_cands) != 1:
            return invalid
        exports_off = exp_cands[0]

        # Locate `allocated`: equals initial len (4), increases past 5 on append, increases past 105 on extend.
        a_grow = array.array('i', [1, 2, 3, 4])
        alloc_offs = [off for off in exp_offs if off != exports_off]
        al_0 = {off: ct.c_ssize_t.from_address(id(a_grow) + off).value for off in alloc_offs}
        a_grow.append(5)
        al_1 = {off: ct.c_ssize_t.from_address(id(a_grow) + off).value for off in alloc_offs}
        a_grow.extend([0] * 100)
        al_2 = {off: ct.c_ssize_t.from_address(id(a_grow) + off).value for off in alloc_offs}
        alloc_cands = [
            off
            for off in alloc_offs
            if al_0[off] == 4
            and al_1[off] >= 5
            and al_1[off] > al_0[off]
            and al_2[off] >= 105
            and al_2[off] > al_1[off]
        ]
        if len(alloc_cands) != 1:
            return invalid
        alloc_off = alloc_cands[0]

        # Locate `arrayiterobject.{index, ao}` for cold-deopt VirtualSeqIter materialization.
        a_it = array.array('i', [10, 20, 30])
        it = iter(a_it)
        it_size = type(it).__basicsize__
        it_offs = list(range(size_off, min(size_off + 64, it_size), 8))
        it_s0 = {off: ct.c_ssize_t.from_address(id(it) + off).value for off in it_offs}
        it_p0 = {off: ct.c_uint64.from_address(id(it) + off).value for off in it_offs}
        next(it)
        it_s1 = {off: ct.c_ssize_t.from_address(id(it) + off).value for off in it_offs}
        it_p1 = {off: ct.c_uint64.from_address(id(it) + off).value for off in it_offs}
        next(it)
        it_s2 = {off: ct.c_ssize_t.from_address(id(it) + off).value for off in it_offs}
        list(it)
        it_p3 = {off: ct.c_uint64.from_address(id(it) + off).value for off in it_offs}
        idx_cands = [off for off in it_offs if it_s0[off] == 0 and it_s1[off] == 1 and it_s2[off] == 2]
        ao_cands = [off for off in it_offs if it_p0[off] == id(a_it) and it_p1[off] == id(a_it) and it_p3[off] == 0]
        if len(idx_cands) != 1 or len(ao_cands) != 1:
            return invalid

        return ArrayLayout(
            valid=True,
            ob_size_offset=size_off,
            ob_item_offset=item_off,
            allocated_offset=alloc_off,
            ob_descr_offset=descr_off,
            ob_exports_offset=exports_off,
            descr_typecode_offset=0,
            descr_itemsize_offset=isz_off,
            sizeof_c_short=array.array('h').itemsize,
            sizeof_c_int=a_i.itemsize,
            sizeof_c_long=a_l.itemsize,
            sizeof_c_long_long=a_q.itemsize,
            sizeof_c_float=array.array('f').itemsize,
            arrayiter_index_offset=idx_cands[0],
            arrayiter_ao_offset=ao_cands[0],
        )

    except Exception:  # noqa: BLE001
        return invalid


@dc.dataclass(frozen=True, slots=True)
class ByteArrayLayout:
    """
    Runtime-probed memory layout of CPython's `bytearray` object (`PyByteArrayObject`), for fast in-place
    uncontended / lock-held appends when capacity permits (`ob_exports == 0` and room before `ob_alloc`).
    """

    valid: bool
    ob_size_offset: int
    ob_alloc_offset: int
    ob_bytes_offset: int
    ob_start_offset: int
    ob_exports_offset: int


@functools.cache
def bytearray_layout() -> ByteArrayLayout:
    obj_lay = object_layout()
    size_off = obj_lay.var_size_offset
    invalid = ByteArrayLayout(
        valid=False,
        ob_size_offset=size_off,
        ob_alloc_offset=0,
        ob_bytes_offset=0,
        ob_start_offset=0,
        ob_exports_offset=0,
    )

    try:
        ba = bytearray(b'a' * 64)
        if ct.c_ssize_t.from_address(id(ba) + size_off).value != 64:
            return invalid

        # Find `ob_exports` by toggling a live memoryview.
        snap_before = [ct.c_int64.from_address(id(ba) + off).value for off in range(size_off + 8, size_off + 64, 8)]
        mv = memoryview(ba)
        try:
            snap_during = [
                ct.c_int64.from_address(id(ba) + off).value
                for off in range(size_off + 8, size_off + 64, 8)
            ]
        finally:
            mv.release()

        exports_off = -1
        for k, (v0, v1) in enumerate(zip(snap_before, snap_during)):
            if v0 == 0 and v1 == 1:
                exports_off = size_off + 8 + 8 * k
                break

        if exports_off < 0:
            return invalid

        # Find `ob_bytes` and `ob_start`: both initially point to the buffer, then `del ba[:3]` shifts `ob_start`
        # forward by 3 while `ob_bytes` stays at the base allocation.
        buf0 = ct.addressof(ct.c_char.from_buffer(ba))
        ptr_offs = [
            off
            for off in range(size_off + 8, size_off + 64, 8)
            if off != exports_off and ct.c_uint64.from_address(id(ba) + off).value == buf0
        ]
        if len(ptr_offs) != 2:
            return invalid

        del ba[:3]
        buf1 = ct.addressof(ct.c_char.from_buffer(ba))
        p0 = ct.c_uint64.from_address(id(ba) + ptr_offs[0]).value
        p1 = ct.c_uint64.from_address(id(ba) + ptr_offs[1]).value
        if p0 == buf0 and p1 == buf1 and buf1 == buf0 + 3:
            bytes_off, start_off = ptr_offs[0], ptr_offs[1]

        elif p1 == buf0 and p0 == buf1 and buf1 == buf0 + 3:
            bytes_off, start_off = ptr_offs[1], ptr_offs[0]

        else:
            return invalid

        # Find `ob_alloc`: >= 64 before growth (in 3.15 backed by PyBytesObject of size ob_alloc), increases on extend.
        alloc_off = -1
        alloc_before = {
            off: ct.c_ssize_t.from_address(id(ba) + off).value
            for off in range(size_off + 8, size_off + 64, 8)
            if off not in (exports_off, bytes_off, start_off)
        }
        ba.extend(b'b' * 256)
        for off, v0 in alloc_before.items():
            v1 = ct.c_ssize_t.from_address(id(ba) + off).value
            if 64 <= v0 <= 128 and v1 >= len(ba) and v1 > v0:
                alloc_off = off
                break

        if alloc_off < 0:
            return invalid

        # Final sanity check: `ob_start` tracks `from_buffer(ba)` after resize too.
        if (
                ct.c_uint64.from_address(id(ba) + start_off).value !=
                ct.addressof(ct.c_char.from_buffer(ba)) or
                ct.c_ssize_t.from_address(id(ba) + size_off).value != len(ba)
        ):
            return invalid

        return ByteArrayLayout(
            valid=True,
            ob_size_offset=size_off,
            ob_alloc_offset=alloc_off,
            ob_bytes_offset=bytes_off,
            ob_start_offset=start_off,
            ob_exports_offset=exports_off,
        )

    except Exception:  # noqa: BLE001
        return invalid


@dc.dataclass(frozen=True, slots=True)
class LruCacheLayout:
    """
    Runtime-probed memory layout of CPython's `functools._lru_cache_wrapper` (`lru_cache_object`) for inline
    fast-path cache-hit lookups on unbounded (`maxsize=None`, `typed=False`) `@functools.cache` callables.
    """

    valid: bool
    wrapper_type: type | None
    cache_offset: int
    hits_offset: int


@functools.cache
def lru_cache_layout() -> LruCacheLayout:
    invalid = LruCacheLayout(valid=False, wrapper_type=None, cache_offset=0, hits_offset=0)
    try:
        @functools.cache
        def _probe(x: int) -> int:
            return x + 1

        try:
            _probe(10)
            _probe(10)
            _probe(10)  # hits == 2, misses == 1
            refs = [o for o in gc.get_referents(_probe) if type(o) is dict and 10 in o]
            if len(refs) != 1:
                return invalid
            cache_id = id(refs[0])
            base = id(_probe)
            cache_offs = [
                off for off in range(0, 256, 8)
                if ct.c_void_p.from_address(base + off).value == cache_id
            ]
            hits_before = [
                off for off in range(0, 256, 8)
                if ct.c_ssize_t.from_address(base + off).value == 2
            ]
            _probe(10)  # hits == 3
            hits_offs = [
                off for off in hits_before
                if ct.c_ssize_t.from_address(base + off).value == 3
            ]
            if len(cache_offs) != 1 or len(hits_offs) != 1:
                return invalid
            return LruCacheLayout(
                valid=True,
                wrapper_type=type(_probe),
                cache_offset=cache_offs[0],
                hits_offset=hits_offs[0],
            )
        finally:
            _probe.cache_clear()

    except Exception:  # noqa: BLE001
        return invalid
