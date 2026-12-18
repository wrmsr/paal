"""buckets.py WORKLOAD : a unit of work's instructions by what they are for, under each engine (from the stepped runs)."""
import json
import os
import re
import sys


name = sys.argv[1]
CATS = [
    ('the eval loop', r'^_PyEval_EvalFrameDefault'),
    ('generated code', r'^$'),
    ('frames and calls', r'_PyEval_FrameClearAndPop|initialize_locals|_PyEvalFramePushAndInit|_PyFunction_Vectorcall|_PyEval_Vector|_PyObject_MakeTpCall|PyObject_Vectorcall|method_vectorcall|slot_tp_|PyObject_Call|_PyStack_UnpackDict|_PyObject_Call|paal_rt_call_py|paal_call_py|paal_call_function_direct|paal_rt_eval_pushed_frame|paal_eval_frame|paal_call_known|paal_call_class|paal_rt_clear_and_pop|paal_call_|paal_function_vectorcall|rt::call_|rt::eval_pushed_frame|rt::eval_frame|rt::clear_and_pop_frame|rt::function_vectorcall|rt::resume_in_interpreter|rt::local_monitors|rt::make_gen|rt::gen_resume|rt::hir_|type_call|PyVectorcall|_PyFrame|paal_rt_resume|paal_rt_local_monitors|PyArg_|_PyArg_|wrapperdescr_call|cfunction_|method_descr|_Py_CheckFunctionResult|property_descr_get|paal_rt_make_gen|gen_|_PyGen|PyGen'),
    ('attribute lookup and store', r'_PyType_Lookup|GenericGetAttr|PyObject_GetAttr|TryGetInstanceAttribute|unicodekeys_lookup|_Py_dict_lookup|type_getattro|find_name_in_mro|GenericSetAttr|PyObject_SetAttr|store_instance_attr|GetMethod|func_descr_get|getset_get|_PySuper_Lookup|paal_getattr|paal_store_attr|paal_load_attr|paal_load_method|_PyObject_LookupSpecial|super_|module_getattro|_PyDict_|insertdict|insert_to_emptydict|dict_|PyDict_|paal_global|rt::global_watch|paal_unicode_keys|PyObject_Hash|unicode_hash|member_get|slot_tp_getattr'),
    ('thread-state lookup (TLS)', r'__tls_get_addr'),
    ('allocation, freeing, refcount merges', r'dealloc|_Py_MergeZeroLocalRefcount|PyObject_GC_Del|_PyObject_GC_New|_PyType_AllocNoTrack|PyObject_ClearWeakRefs|^_?mi_|gc_|_Py_Dealloc|Py_DECREF|paal_sr_close|_PyObject_GC|PyType_GenericAlloc|_PyObject_New|merge_queued|_Py_ExplicitMerge|_PyTuple_|PyTuple_New|_Py_brc|free_|_PyObject_Free|_PyObject_Malloc|PyObject_Free|PyObject_Malloc|_PyMem|PyMem|paal_alloc|rt::arena_|rt::struct_|_PyList_|list_|PyList_New|new_dict|subtype_|object_new|type_new|PyObject_Init'),
    ('isinstance and type checks', r'isinstance|IsInstance|IsSubtype|IsSubclass|abc_|_abc|paal_isinstance|recursive_is'),
]
def bucket(lib, fn):
    for cat, pat in CATS:
        if pat != r'^$' and re.search(pat, fn):
            return cat
    return 'everything else in C (str, bytes, int, sockets, ...)'
rows = {}
engines = [e for e in ('ceval', 'rote', 'hir', 'hookless') if os.path.exists(f'out/s_{name}_{e}.json')]
tot = {}
for e in engines:
    d = json.load(open(f'out/s_{name}_{e}.json'))
    u = d['units']; tot[e] = d['instructions'] / u
    acc = {}
    reg = {n: i for n, i, l, p in d['regions']}
    acc['generated code'] = reg.get('generated code', 0) / u
    for lib, fn, i in d['c_functions']:
        c = bucket(lib, fn)
        acc[c] = acc.get(c, 0) + i / u
    rows[e] = acc
cats = [c for c, _ in CATS] + ['everything else in C (str, bytes, int, sockets, ...)']
print(f'{name}: instructions per unit of work, by what they are for')
print(f'{"":42}' + ''.join(f'{e:>20}' for e in engines))
for c in cats:
    print(f'{c:42}' + ''.join(f'{rows[e].get(c, 0):12,.0f} {rows[e].get(c, 0) / tot[e] * 100:5.1f}% ' for e in engines))
print(f'{"total":42}' + ''.join(f'{tot[e]:12,.0f}        ' for e in engines))
