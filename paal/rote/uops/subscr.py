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
from .operands import frame_in_order
from .operands import guard_exact
from .operands import index
from .operands import out_word


##


@uop('_GUARD_TOS_SLICE')
def _guard_tos_slice(s: Site) -> None:
    # (tos -- tos): EXIT_IF(!PySlice_Check(o)) - which is the exact type, slice having no subclasses
    guard_exact(s, 0, L.slice_type_addr)


@uop('_BINARY_OP_SUBSCR_LIST_INT')
def _binary_op_subscr_list_int(s: Site) -> None:
    # (list_st, sub_st -- res): _PyList_GetItemRef as far as it goes without the list's lock (list_get_item_ref). The
    # list is this thread's own, or marked as shared - its item arrays are then freed only once no thread can be
    # reading them; the index is within the size and within the capacity of the array as loaded, each read once; and
    # the item is taken so that it cannot be one another thread has just replaced. Where the function goes on to the
    # lock - a list of another thread's not yet marked, a lost race - this misses: the instruction, run generically,
    # takes it. (A race lost late gives back a reference it had taken - to what may be an object's last: the frame is
    # in order for whatever that runs.)
    b = s.b
    sub = s.peek(0)
    list_st = s.peek(1)
    list_o = s.obj(list_st)
    i = index(s, 0)
    owned = b.cmp('ceql', b.load(b.add(list_o, L.ob_tid_offset), ty=Ty.L), b.tid, ty=Ty.W)
    gc_bits = b.load(b.add(list_o, L.ob_gc_bits_offset), ty=Ty.W, op='loadub')
    s.exit_unless(b.or_(owned, b.and_(gc_bits, L.gc_bits_shared, ty=Ty.W), ty=Ty.W))
    size = b.load(b.add(list_o, L.var_size_offset), ty=Ty.L)
    s.exit_unless(b.cmp('cultl', i, size, ty=Ty.W))
    items = b.load(b.add(list_o, L.list_items_offset), ty=Ty.L)
    s.exit_if_null(items)
    capacity = b.load(b.add(items, L.list_array_allocated_offset), ty=Ty.L)
    s.exit_unless(b.cmp('cultl', i, capacity, ty=Ty.W))
    slot = b.add(items, b.mul(i, WORD))
    item_o = b.load(slot, ty=Ty.L)
    s.exit_if_null(item_o)
    frame_in_order(s)
    res = b.sr_try_new_compare(slot, item_o)
    s.exit_if_null(res)
    s.pop()
    s.pop()
    s.push(res)
    s.close(list_st)
    s.close(sub)


@uop('_BINARY_OP_SUBSCR_TUPLE_INT')
def _binary_op_subscr_tuple_int(s: Site) -> None:
    # (tuple_st, sub_st -- res): DEOPT_IF(index >= PyTuple_GET_SIZE(tuple)); a tuple's items are its own for good
    b = s.b
    sub = s.peek(0)
    tuple_st = s.peek(1)
    tuple_o = s.obj(tuple_st)
    i = index(s, 0)
    size = b.load(b.add(tuple_o, L.var_size_offset), ty=Ty.L)
    s.exit_unless(b.cmp('csltl', i, size, ty=Ty.W))
    item_o = b.load(b.add(b.add(tuple_o, L.tuple_items_offset), b.mul(i, WORD)), ty=Ty.L)
    res = b.sr_new(item_o)
    s.pop()
    s.pop()
    s.push(res)
    s.close(sub)
    s.close(tuple_st)


@uop('_BINARY_OP_SUBSCR_STR_INT')
def _binary_op_subscr_str_int(s: Site) -> None:
    # (str_st, sub_st -- res): a character of the ASCII range, as the one str there is of it. PyUnicode_READ_CHAR is
    # PyUnicode_ReadChar here - the str's kind and where its data is are that function's to know; the index is in
    # range, so it raises nothing.
    b = s.b
    sub = s.peek(0)
    str_st = s.peek(1)
    str_o = s.obj(str_st)
    i = index(s, 0)
    length = b.load(b.add(str_o, L.unicode_length_offset), ty=Ty.L)
    s.exit_if(b.cmp('cslel', length, i, ty=Ty.W))
    # (a Py_UCS4: the low 32 bits of the result register, whatever is above them)
    c = b.and_(s.lo.call('PyUnicode_ReadChar', [(Ty.L, str_o), (Ty.L, i)]), 0xFFFF_FFFF)
    s.exit_if(b.cmp('cugel', c, L.ascii_strings_count, ty=Ty.W))
    res_o = b.add(L.ascii_strings_addr, b.mul(c, L.ascii_strings_stride))
    s.pop()
    s.pop()
    s.push(b.or_(res_o, L.stackref_tag_deferred))  # PyStackRef_FromPyObjectImmortal
    s.close(sub)
    s.close(str_st)


@uop('_BINARY_OP_SUBSCR_LIST_SLICE')
def _binary_op_subscr_list_slice(s: Site) -> None:
    # (list_st, sub_st -- res): _PyList_SliceSubscript - which asks the slice's members for their __index__
    sub = s.peek(0)
    list_st = s.peek(1)
    s.sync()
    res_o = s.lo.call('_PyList_SliceSubscript', [(Ty.L, s.obj(list_st)), (Ty.L, s.obj(sub))])
    s.pop()
    s.pop()
    s.close(sub)
    s.close(list_st)
    s.settle()
    s.error_if_null(res_o)
    s.push(s.b.sr_steal(res_o))


@uop('_BINARY_OP_SUBSCR_DICT')
def _binary_op_subscr_dict(s: Site) -> None:
    # (dict_st, sub_st -- res): PyDict_GetItemRef - the key's __hash__ and __eq__ - and a KeyError of the key when
    # it is not there
    b = s.b
    sub = s.peek(0)
    dict_st = s.peek(1)
    res_at = out_word(s)
    s.sync()
    rc = s.lo.call('PyDict_GetItemRef', [(Ty.L, s.obj(dict_st)), (Ty.L, s.obj(sub)), (Ty.L, res_at)], ty=Ty.W)
    missing = s.lo.block(cold=True)
    closing = s.lo.block()
    b.jnz(rc, closing, missing)
    b.block(missing)
    s.lo.call_void('_PyErr_SetKeyError', [(Ty.L, s.obj(sub))])
    b.jmp(closing)
    b.block(closing)
    res_o = b.load(res_at, ty=Ty.L)  # (NULL when rc <= 0)
    s.pop()
    s.pop()
    s.close(sub)
    s.close(dict_st)
    s.settle()
    s.error_if_null(b.cmp('csgtw', rc, 0, ty=Ty.L))
    s.push(b.sr_steal(res_o))


@uop('_STORE_SUBSCR_LIST_INT')
def _store_subscr_list_int(s: Site) -> None:
    # (value, list_st, sub_st -- ): the store is paal_store_subscr_list_int's - under the list's lock, taken without
    # waiting; 0 when it could not have it or the index is past the end, and then nothing has happened. The list takes
    # a reference of its own to the value, and the helper releases the item it replaces - which can run anything -
    # with the three inputs still in the frame.
    sub = s.peek(0)
    list_st = s.peek(1)
    value = s.peek(2)
    i = index(s, 0)
    frame_in_order(s)
    stored = s.lo.call(
        'paal_store_subscr_list_int', [(Ty.L, s.obj(list_st)), (Ty.L, i), (Ty.L, s.obj(value))], ty=Ty.W)
    s.exit_unless(stored)
    s.pop()
    s.pop()
    s.pop()
    s.close(sub)
    s.close(list_st)
    s.close(value)


@uop('_STORE_SUBSCR_DICT')
def _store_subscr_dict(s: Site) -> None:
    # (value, dict_st, sub -- ): _PyDict_SetItem_Take2, which takes over the key's reference and the value's whether
    # it succeeds or not - the frame shows them until it returns, as ceval's does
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
    s.pop()
    s.pop()
    s.pop()
    s.close(dict_st)
    s.settle()
    s.error_if_null(b.cmp('ceqw', err, 0, ty=Ty.L))
