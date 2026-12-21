"""LOAD_ATTR's forms: an attribute read where the interpreter found it last time."""

from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value
from ..layout import L
from ..site import Site
from ..site import uop


##
# what the instructions of attributes and names share (this module's, and store_attr, globals, super_attr)


PTR = 8  # sizeof(PyObject *)

_TOP_BIT = 62  # a set bit to shift down from: the IR shifts right only


def form_cache(s: Site, uop_name: str, cache_name: str) -> Temp:
    """A cache entry of another micro-op of the form being lowered, read now - for a helper that makes its check."""

    for part in s.form.parts:
        if part.uop == uop_name:
            for c in part.caches:
                if c.name == cache_name:
                    return s.cache(c)

    raise KeyError(f'{s.form.name}: no cache entry {uop_name}.{cache_name}')


def frame_name(s: Site, index: int) -> Temp:
    """GETITEM(FRAME_CO_NAMES, index): a name of the running code object - borrowed, the frame holds the code."""

    code = s.obj(s.b.load(s.b.add(s.lo.frame, L.frame_executable_offset), ty=Ty.L))
    names = s.b.load(s.b.add(code, L.code_names_offset), ty=Ty.L)
    return s.b.load(s.b.add(names, L.tuple_items_offset + PTR * index), ty=Ty.L)


def guard_shared(s: Site, dict_o: Value) -> None:
    """
    A guard the interpreter does not make, before a dict's keys are read without its lock: the dict is marked shared,
    so keys that a writer replaces meanwhile are freed only once no thread can be reading them (QSBR). The specializer
    marks the dict it takes a keys version from - but a copy of that dict has the same keys version and no mark (the
    baseline's cached globals guard the same: paal.baseline.lowering, _lower_global_cache).
    """

    bits = s.b.load(s.b.add(dict_o, L.ob_gc_bits_offset), ty=Ty.W, op='loadub', atomic='relaxed')
    s.exit_unless(s.b.and_(bits, L.gc_bits_shared, ty=Ty.W))


def keys_at_version(s: Site, dict_o: Value, version: Value) -> Temp:
    """
    The dict's keys, guarded to be at `version`: the keys the specializer looked in, with every entry where it was
    (a keys object's version is its alone, and is dropped when a key is added or removed).
    """

    keys = s.b.load(s.b.add(dict_o, L.dict_keys_offset), ty=Ty.L, op='ldarl')
    dk_ver = s.b.load_u32(s.b.add(keys, L.dictkeys_version_offset), atomic='relaxed')
    s.exit_if(s.b.cmp('cnel', dk_ver, version, ty=Ty.W))
    return keys


def unicode_entry(s: Site, keys: Value, index: Value) -> Temp:
    """DK_UNICODE_ENTRIES(keys) + index: the entries follow the index table, 1 << dk_log2_index_bytes bytes long."""

    log2 = s.b.load(s.b.add(keys, L.dictkeys_log2_index_bytes_offset), ty=Ty.L, op='loadub')
    table = s.b.shr(1 << _TOP_BIT, s.b.sub(_TOP_BIT, log2))
    entries = s.b.add(s.b.add(keys, L.dictkeys_indices_offset), table)
    return s.b.add(entries, s.b.mul(index, L.unicode_entry_size))


def new_ref_from(s: Site, slot: Value) -> Temp:
    """
    A new reference to the value at `slot`, where other threads store - guards: there is a value, and once referenced
    it is still the slot's (_Py_TryIncrefCompareStackRef).
    """

    obj = s.b.load(slot, ty=Ty.L, op='ldarl')
    s.exit_if_null(obj)
    ref = s.b.sr_try_new_compare(slot, obj)
    s.exit_if_null(ref)
    return ref


##


@uop('_GUARD_TYPE_VERSION')
def _guard_type_version(s: Site, type_version: Temp) -> None:
    # (owner -- owner): the owner's type is at the version the specializer saw - which pins the type, and everything
    # the rest of the instruction assumes of it
    tp = s.type_of(s.obj(s.peek()))
    version = s.b.load_u32(s.b.add(tp, L.type_version_offset), atomic='relaxed')
    s.exit_if(s.b.cmp('cnel', version, type_version, ty=Ty.W))


def _guard_inline_values(s: Site) -> None:
    # (owner -- owner): the instance still keeps its attributes inline (_PyObject_InlineValues(owner)->valid): they
    # sit after the object, at its type's tp_basicsize
    owner_o = s.obj(s.peek())
    basicsize = s.b.load(s.b.add(s.type_of(owner_o), L.type_basicsize_offset), ty=Ty.L)
    valid = s.b.load(
        s.b.add(s.b.add(owner_o, basicsize), L.dictvalues_valid_offset),
        ty=Ty.W,
        op='loadub',
        atomic='relaxed',
    )
    s.exit_unless(valid)


@uop('_CHECK_MANAGED_OBJECT_HAS_VALUES')
def _check_managed_object_has_values(s: Site) -> None:
    _guard_inline_values(s)


def _replace_owner(s: Site, attr: Value) -> None:
    # (owner -- attr): the owner given up for what was read off it
    owner = s.pop()
    s.push(attr)
    s.close(owner)


def _push_below_owner(s: Site, attr: Value) -> None:
    # (owner -- attr, o): result below owner; trailing _POP_TOP closes owner
    owner = s.pop()
    s.push(attr)
    s.push(owner)


@uop('_LOAD_ATTR_INSTANCE_VALUE')
def _load_attr_instance_value(s: Site, offset: Temp) -> None:
    # (owner -- attr, o): the inline value at owner + offset
    _push_below_owner(s, new_ref_from(s, s.b.add(s.obj(s.peek()), offset)))


@uop('_LOAD_ATTR_SLOT')
def _load_attr_slot(s: Site, index: Temp) -> None:
    # (owner -- attr, o): the __slots__ member at owner + index
    _push_below_owner(s, new_ref_from(s, s.b.add(s.obj(s.peek()), index)))


@uop('_PUSH_NULL_CONDITIONAL')
def _push_null_conditional(s: Site) -> None:
    # (-- null[oparg & 1])
    if s.oparg & 1:
        s.push(s.b.sr_null())


##
# a module's attribute; an attribute in an instance's own dict


@uop('_LOAD_ATTR_MODULE')
def _load_attr_module(s: Site, dict_version: Temp, index: Temp) -> None:
    # (owner -- attr): the owner reads attributes as a module does - so it is one, and has a module's dict - and that
    # dict's keys are the ones the specializer found the name in, at entry `index`
    owner_o = s.obj(s.peek())
    getattro = s.b.load(s.b.add(s.type_of(owner_o), L.type_getattro_offset), ty=Ty.L)
    module_getattro = s.b.load(L.module_type_addr + L.type_getattro_offset, ty=Ty.L)
    s.exit_if(s.b.cmp('cnel', getattro, module_getattro, ty=Ty.W))
    dict_o = s.b.load(s.b.add(owner_o, L.module_dict_offset), ty=Ty.L)
    guard_shared(s, dict_o)
    keys = keys_at_version(s, dict_o, dict_version)
    entry = unicode_entry(s, keys, index)
    _push_below_owner(s, new_ref_from(s, s.b.add(entry, L.unicode_entry_value_offset)))


@uop('_LOAD_ATTR_WITH_HINT')
def _load_attr_with_hint(s: Site, hint: Temp) -> None:
    # (owner -- attr, o): the instance has a dict of its own, and entry `hint` of it is still the name's. The dict is
    # read without its lock: only one that is this thread's own, or marked shared (its replaced keys then outlive
    # their readers).
    dict_o = s.b.load(s.b.add(s.obj(s.peek()), L.managed_dict_offset), ty=Ty.L, op='ldarl')
    s.exit_if_null(dict_o)
    keys = s.b.load(s.b.add(dict_o, L.dict_keys_offset), ty=Ty.L, op='ldarl')
    mine = s.b.cmp('ceql', s.b.load(s.b.add(dict_o, L.ob_tid_offset), ty=Ty.L, atomic='relaxed'), s.b.tid, ty=Ty.W)
    bits = s.b.load(s.b.add(dict_o, L.ob_gc_bits_offset), ty=Ty.W, op='loadub', atomic='relaxed')
    s.exit_unless(s.b.or_(mine, s.b.and_(bits, L.gc_bits_shared, ty=Ty.W), ty=Ty.W))
    nentries = s.b.load(s.b.add(keys, L.dictkeys_nentries_offset), ty=Ty.L, atomic='relaxed')
    s.exit_if(s.b.cmp('cugel', hint, nentries, ty=Ty.W))
    name = frame_name(s, s.oparg >> 1)
    kind = s.b.load(s.b.add(keys, L.dictkeys_kind_offset), ty=Ty.W, op='loadub')
    s.exit_if(s.b.cmp('cnew', kind, L.dictkeys_kind_unicode, ty=Ty.W))
    entry = unicode_entry(s, keys, hint)
    key = s.b.load(s.b.add(entry, L.unicode_entry_key_offset), ty=Ty.L, op='ldarl')
    s.exit_if(s.b.cmp('cnel', key, name, ty=Ty.W))
    _push_below_owner(s, new_ref_from(s, s.b.add(entry, L.unicode_entry_value_offset)))


##
# what the type has for the name, when nothing of the instance's own can be in its way: a method, pushed with the
# instance as its self; or any other object that is no descriptor


@uop('_GUARD_DORV_VALUES_INST_ATTR_FROM_DICT')
def _guard_dorv_values_inst_attr_from_dict(s: Site) -> None:
    _guard_inline_values(s)


@uop('_GUARD_KEYS_VERSION')
def _guard_keys_version(s: Site, keys_version: Temp) -> None:
    # (owner -- owner): the keys the type's instances share are the ones the specializer saw, the name not among
    # them: no instance with valid inline values has an attribute of that name
    tp = s.type_of(s.obj(s.peek()))
    keys = s.b.load(s.b.add(tp, L.heaptype_cached_keys_offset), ty=Ty.L, op='ldarl')
    version = s.b.load_u32(s.b.add(keys, L.dictkeys_version_offset), atomic='relaxed')
    s.exit_if(s.b.cmp('cnel', version, keys_version, ty=Ty.W))


@uop('_CHECK_ATTR_METHOD_LAZY_DICT')
def _check_attr_method_lazy_dict(s: Site, dictoffset: Temp) -> None:
    # (owner -- owner): the instance's dict, kept at an offset the cache has relative to a managed dict's, has not
    # been made
    ptr = s.b.add(s.b.add(s.obj(s.peek()), L.managed_dict_offset), dictoffset)
    s.exit_if(s.b.cmp('cnel', s.b.load(ptr, ty=Ty.L, op='ldarl'), 0, ty=Ty.W))


def _load_method(s: Site, descr: Temp) -> None:
    # (owner -- attr, self): a new reference to the method the cache holds - the type, at its guarded version, holds
    # it too - and the owner, not given up, as its self
    owner = s.pop()
    s.push(s.b.sr_new(descr))
    s.push(owner)


@uop('_LOAD_ATTR_METHOD_WITH_VALUES')
def _load_attr_method_with_values(s: Site, descr: Temp) -> None:
    _load_method(s, descr)


@uop('_LOAD_ATTR_METHOD_NO_DICT')
def _load_attr_method_no_dict(s: Site, descr: Temp) -> None:
    _load_method(s, descr)


@uop('_LOAD_ATTR_METHOD_LAZY_DICT')
def _load_attr_method_lazy_dict(s: Site, descr: Temp) -> None:
    _load_method(s, descr)


def _load_cached(s: Site, descr: Temp) -> None:
    # (owner -- attr): a new reference to the object the cache holds, as the guarded type does. (The reference is
    # taken before the owner is closed, not after as _LOAD_ATTR_NONDESCRIPTOR_* have it: closes wait for `settle`.)
    _replace_owner(s, s.b.sr_new(descr))


@uop('_LOAD_ATTR_NONDESCRIPTOR_WITH_VALUES')
def _load_attr_nondescriptor_with_values(s: Site, descr: Temp) -> None:
    _load_cached(s, descr)


@uop('_LOAD_ATTR_NONDESCRIPTOR_NO_DICT')
def _load_attr_nondescriptor_no_dict(s: Site, descr: Temp) -> None:
    _load_cached(s, descr)


##
# an attribute of a class, read off the class


@uop('_CHECK_ATTR_CLASS')
def _check_attr_class(s: Site, type_version: Temp) -> None:
    # (owner -- owner): the owner is a class (PyType_Check), itself at the version the specializer saw
    owner_o = s.obj(s.peek())
    flags = s.b.load(s.b.add(s.type_of(owner_o), L.type_flags_offset), ty=Ty.L)
    s.exit_if(s.b.cmp('ceql', s.b.and_(flags, L.tpflags_type_subclass), 0, ty=Ty.W))
    version = s.b.load_u32(s.b.add(owner_o, L.type_version_offset), atomic='relaxed')
    s.exit_if(s.b.cmp('cnel', version, type_version, ty=Ty.W))


@uop('_LOAD_ATTR_CLASS')
def _load_attr_class(s: Site, descr: Temp) -> None:
    _load_cached(s, descr)
