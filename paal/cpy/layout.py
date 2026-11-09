"""
The memory layout of this exact CPython build, as the inlined internals need it: read from the _rt extension, where it
is computed with offsetof/sizeof against the real headers. Nothing here is hard-coded, so a layout change on a pin bump
surfaces as different numbers here rather than as a silent miscompile.
"""
import dataclasses as dc
import functools

from .. import _rt


##


@dc.dataclass(frozen=True)
class ObjectLayout:
    # PyObject header, free-threaded: biased refcounting. ob_tid is the owner thread's _Py_ThreadId(); the owner
    # updates ob_ref_local without atomics (UINT32_MAX = immortal), everyone else goes through ob_ref_shared.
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

    # _PyInterpreterFrame
    frame_localsplus_offset: int
    frame_stackpointer_offset: int
    frame_instr_ptr_offset: int
    codeunit_size: int

    # PyThreadState.eval_breaker, and the bits that mean pending work (_PY_EVAL_EVENTS_MASK)
    tstate_eval_breaker_offset: int
    eval_events_mask: int

    # heap types' shared instance-dict keys (PyHeapTypeObject.ht_cached_keys) and their version (dk_version)
    heaptype_cached_keys_offset: int
    dictkeys_version_offset: int

    # the statically allocated small ints (LOAD_SMALL_INT): address of 0, and the per-int stride
    small_int_zero_addr: int
    small_int_stride: int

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
