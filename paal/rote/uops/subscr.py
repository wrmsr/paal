"""
The subscript forms of BINARY_OP - a list, a tuple or a str indexed by a small int that is not negative, a list by a
slice, a dict by anything - and STORE_SUBSCR's: into a list at such an index, into a dict.

Lists and dicts are other threads' to change while these run. A list is read the way _PyList_GetItemRef reads one
without its lock, and written under the lock in the runtime's paal_store_subscr_list_int; a dict through the calls
ceval makes.
"""
from ...mir.nodes import Ty
from ..layout import L
from ..site import Site
from ..site import uop
from .operands import WORD
from .operands import compact_signed
from .operands import frame_in_order
from .operands import guard_exact
from .operands import index


##


@uop('_GUARD_TOS_SLICE')
def _guard_tos_slice(s: Site) -> None:
    # (tos -- tos): EXIT_IF(!PySlice_Check(o)) - which is the exact type, slice having no subclasses
    guard_exact(s, 0, L.slice_type_addr)


@uop('_BINARY_OP_SUBSCR_LIST_INT')
def _binary_op_subscr_list_int(s: Site) -> None:
    # (list_st, sub_st -- res, ls, ss): _PyList_GetItemRef without lock, supporting negative compact indices
    b = s.b
    sub = s.peek(0)
    list_st = s.peek(1)
    list_o = s.obj(list_st)
    raw_i = compact_signed(s, 0)
    owned = b.cmp('ceql', b.load(b.add(list_o, L.ob_tid_offset), ty=Ty.L, atomic='relaxed'), b.tid, ty=Ty.W)
    gc_bits = b.load(b.add(list_o, L.ob_gc_bits_offset), ty=Ty.W, op='loadub', atomic='relaxed')
    s.exit_unless(b.or_(owned, b.and_(gc_bits, L.gc_bits_shared, ty=Ty.W), ty=Ty.W))
    size = b.load(b.add(list_o, L.var_size_offset), ty=Ty.L, atomic='relaxed')
    # if raw_i < 0: i = raw_i + size (branchless via arithmetic shift)
    neg = b.cmp('csltl', raw_i, 0)
    i = b.add(raw_i, b.mul(neg, size))
    s.exit_unless(b.cmp('cultl', i, size, ty=Ty.W))
    items = b.load(b.add(list_o, L.list_items_offset), ty=Ty.L, op='ldarl')
    s.exit_if_null(items)
    capacity = b.load(b.add(items, L.list_array_allocated_offset), ty=Ty.L)
    s.exit_unless(b.cmp('cultl', i, capacity, ty=Ty.W))
    slot = b.add(items, b.mul(i, WORD))
    item_o = b.load(slot, ty=Ty.L, op='ldarl')
    s.exit_if_null(item_o)
    frame_in_order(s)
    res = b.sr_try_new_compare(slot, item_o)
    s.exit_if_null(res)
    s.pop()
    s.pop()
    s.push(res)
    s.push(list_st)
    s.push(sub)


@uop('_GUARD_BINARY_OP_SUBSCR_TUPLE_INT_BOUNDS')
def _guard_binary_op_subscr_tuple_int_bounds(s: Site) -> None:
    # (tuple_st, sub_st -- tuple_st, sub_st): non-negative compact int < PyTuple_GET_SIZE(tuple)
    b = s.b
    tuple_o = s.obj(s.peek(1))
    i = index(s, 0)
    size = b.load(b.add(tuple_o, L.var_size_offset), ty=Ty.L)
    s.exit_unless(b.cmp('csltl', i, size, ty=Ty.W))


@uop('_BINARY_OP_SUBSCR_TUPLE_INT')
def _binary_op_subscr_tuple_int(s: Site) -> None:
    # (tuple_st, sub_st -- res, ts, ss): index already guarded non-negative compact & in bounds
    b = s.b
    sub = s.pop()
    tuple_st = s.pop()
    tuple_o = s.obj(tuple_st)
    i = b.load_u32(b.add(s.obj(sub), L.digit_offset))
    item_o = b.load(b.add(b.add(tuple_o, L.tuple_items_offset), b.mul(i, WORD)), ty=Ty.L)
    s.push(b.sr_new(item_o))
    s.push(tuple_st)
    s.push(sub)


@uop('_BINARY_OP_SUBSCR_STR_INT')
def _binary_op_subscr_str_int(s: Site) -> None:
    # (str_st, sub_st -- res, s, i): compact ASCII str (guarded by _GUARD_NOS_COMPACT_ASCII), 1-byte direct read
    b = s.b
    sub = s.peek(0)
    str_st = s.peek(1)
    str_o = s.obj(str_st)
    i = index(s, 0)
    length = b.load(b.add(str_o, L.unicode_length_offset), ty=Ty.L)
    s.exit_if(b.cmp('cslel', length, i, ty=Ty.W))
    c = b.load(b.add(b.add(str_o, L.ascii_object_size), i), ty=Ty.L, op='loadub')
    res_o = b.add(L.ascii_strings_addr, b.mul(c, L.ascii_strings_stride))
    s.pop()
    s.pop()
    s.push(b.or_(res_o, L.stackref_tag_refcnt))
    s.push(str_st)
    s.push(sub)


@uop('_BINARY_OP_SUBSCR_USTR_INT')
def _binary_op_subscr_ustr_int(s: Site) -> None:
    # (str_st, sub_st -- res, s, i): general unicode str whose indexed character is ASCII
    b = s.b
    sub = s.peek(0)
    str_st = s.peek(1)
    str_o = s.obj(str_st)
    i = index(s, 0)
    length = b.load(b.add(str_o, L.unicode_length_offset), ty=Ty.L)
    s.exit_if(b.cmp('cslel', length, i, ty=Ty.W))
    c = b.and_(s.lo.call('PyUnicode_ReadChar', [(Ty.L, str_o), (Ty.L, i)]), 0xFFFF_FFFF)
    s.exit_if(b.cmp('cugel', c, L.ascii_strings_count, ty=Ty.W))
    res_o = b.add(L.ascii_strings_addr, b.mul(c, L.ascii_strings_stride))
    s.pop()
    s.pop()
    s.push(b.or_(res_o, L.stackref_tag_refcnt))
    s.push(str_st)
    s.push(sub)


@uop('_BINARY_OP_SUBSCR_LIST_SLICE')
def _binary_op_subscr_list_slice(s: Site) -> None:
    # (list_st, sub_st -- res, ls, ss): _PyList_SliceSubscript (ERROR_NO_POP on failure)
    sub = s.peek(0)
    list_st = s.peek(1)
    s.sync()
    res_o = s.lo.call('_PyList_SliceSubscript', [(Ty.L, s.obj(list_st)), (Ty.L, s.obj(sub))])
    s.error_if_null(res_o)
    s.pop()
    s.pop()
    s.push(s.b.sr_steal(res_o))
    s.push(list_st)
    s.push(sub)


@uop('_BINARY_OP_SUBSCR_DICT')
def _binary_op_subscr_dict(s: Site) -> None:
    # (dict_st, sub_st -- res, ds, ss): _PyDict_Subscript (handles dict, frozendict, and __missing__ subclasses)
    sub = s.peek(0)
    dict_st = s.peek(1)
    s.sync()
    res_o = s.lo.call('_PyDict_Subscript', [(Ty.L, s.obj(dict_st)), (Ty.L, s.obj(sub))])
    s.error_if_null(res_o)
    s.pop()
    s.pop()
    s.push(s.b.sr_steal(res_o))
    s.push(dict_st)
    s.push(sub)


@uop('_STORE_SUBSCR_LIST_INT')
def _store_subscr_list_int(s: Site) -> None:
    # (value, list_st, sub_st -- ls, ss): paal_store_subscr_list_int (handles negative indices; trailing pops close)
    sub = s.peek(0)
    list_st = s.peek(1)
    value = s.peek(2)
    i = compact_signed(s, 0)
    frame_in_order(s)
    stored = s.lo.call(
        'paal_store_subscr_list_int', [(Ty.L, s.obj(list_st)), (Ty.L, i), (Ty.L, s.obj(value))], ty=Ty.W)
    s.exit_unless(stored)
    s.pop()
    s.pop()
    s.pop()
    s.push(list_st)
    s.push(sub)
    s.close(value)


@uop('_STORE_SUBSCR_DICT')
def _store_subscr_dict(s: Site) -> None:
    # (value, dict_st, sub -- st): _PyDict_SetItem_Take2 steals sub and value; on error closes dict_st and raises;
    # on success leaves dict_st for trailing _POP_TOP
    b = s.b
    sub = s.peek(0)
    dict_st = s.peek(1)
    value = s.peek(2)
    s.sync()
    err = s.lo.call(
        '_PyDict_SetItem_Take2',
        [(Ty.L, s.obj(dict_st)), (Ty.L, b.sr_as_obj_steal(sub)), (Ty.L, b.sr_as_obj_steal(value))],
        ty=Ty.W,
    )
    ok = s.lo.block()
    fail = s.lo.block(cold=True)
    b.jnz(err, fail, ok)
    b.block(fail)
    s.lo.sync_sp(s.depth - 3)
    b.sr_close(dict_st)
    s.lo.set_instr_ptr(s.instr)
    b.jmp(s.lo.error_dest(s.instr, s.depth - 3))
    b.block(ok)
    s.pop()
    s.pop()
    s.pop()
    s.push(dict_st)
