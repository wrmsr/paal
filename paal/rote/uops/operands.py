"""
What the forms over plain data share - comparisons, truth tests, subscripts, containment, unpacking: the guards on the
exact type of the stack's top two items, an int operand as a machine value, a truth value as a stackref.
"""
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value
from ..layout import FALSE
from ..layout import TRUE
from ..layout import L
from ..site import Site
from ..site import uop


##


WORD = 8  # bytes: a pointer, a stackref (Ty.L)


def guard_exact(s: Site, n: int, type_addr: int) -> None:
    """EXIT_IF(!Py_IS_TYPE(o, type)), `o` the nth item from the top."""

    # (a constant the instruction before pushed is of its type every time: no test - Host.constant_operand)
    known = s.lo.constant_operand(s.instr, n) if s.depth == s.instr.stack_depth and n < 2 else None
    if known is not None and id(known) == type_addr:
        return
    tp = s.type_of(s.obj(s.peek(n)))
    s.exit_if(s.b.cmp('cnel', tp, type_addr, ty=Ty.W))


def _exact_guard(name: str, n: int, type_addr: int) -> None:
    @uop(name)
    def guard(s: Site) -> None:
        guard_exact(s, n, type_addr)


# (o -- o) / (o, unused -- o, unused): EXIT_IF(!Py<Type>_CheckExact(o))
for _name, _n, _type_addr in (
    ('_GUARD_TOS_INT', 0, L.int_type_addr),
    ('_GUARD_NOS_INT', 1, L.int_type_addr),
    ('_GUARD_TOS_FLOAT', 0, L.float_type_addr),
    ('_GUARD_NOS_FLOAT', 1, L.float_type_addr),
    ('_GUARD_TOS_UNICODE', 0, L.unicode_type_addr),
    ('_GUARD_NOS_UNICODE', 1, L.unicode_type_addr),
    ('_GUARD_TOS_LIST', 0, L.list_type_addr),
    ('_GUARD_NOS_LIST', 1, L.list_type_addr),
    ('_GUARD_TOS_TUPLE', 0, L.tuple_type_addr),
    ('_GUARD_NOS_TUPLE', 1, L.tuple_type_addr),
    ('_GUARD_TOS_DICT', 0, L.dict_type_addr),
    ('_GUARD_NOS_DICT', 1, L.dict_type_addr),
):
    _exact_guard(_name, _n, _type_addr)


##
# ints


COMPACT_LIMIT = 2 << L.long_non_size_bits  # _PyLong_IsCompact: lv_tag below this - at most one digit


def int_tag(s: Site, int_o: Value) -> Temp:
    """An int's lv_tag: its digit count, over its sign and its immortality bit."""

    return s.b.load(s.b.add(int_o, L.tag_offset), ty=Ty.L)


def compact_value(s: Site, int_o: Value, tag: Value) -> Temp:
    """_PyLong_CompactValue: (1 - (lv_tag & SIGN_MASK)) * ob_digit[0], the digit read as the 32 bits it is."""

    digit = s.b.load_u32(s.b.add(int_o, L.digit_offset))
    sign = s.b.sub(1, s.b.and_(tag, L.sign_mask))
    return s.b.mul(sign, digit)


def index(s: Site, n: int) -> Temp:
    """
    The nth item from the top, an exact int, as an index: DEOPT_IF(!_PyLong_IsNonNegativeCompact(sub)), then
    ob_digit[0] - the int's whole value, it being of one digit at most and not negative.
    """

    sub_o = s.obj(s.peek(n))
    tag = s.b.and_(int_tag(s, sub_o), ~L.long_immortality_bit_mask)
    s.exit_if(s.b.cmp('cugtl', tag, 1 << L.long_non_size_bits, ty=Ty.W))
    return s.b.load_u32(s.b.add(sub_o, L.digit_offset))


##
# results


def truth(s: Site, flag: Value) -> Temp:
    """`flag` (an l: 0 or 1) ? PyStackRef_True : PyStackRef_False - the singleton picked by arithmetic, no branch."""

    addr = s.b.add(FALSE, s.b.mul(flag, TRUE - FALSE))
    return s.b.or_(addr, L.stackref_tag_deferred)


##
# calls


def frame_in_order(s: Site) -> None:
    """
    What `Site.sync` does to the frame, before a call that is still a guard: a helper that looks and acts in one go
    (a store under a lock it may not get), a predicate called through a pointer. The inputs are in their slots, the
    stack pointer above them, the instruction pointer here; and should the call refuse, nothing has happened.
    """

    s.lo.sync_sp(s.depth)
    s.lo.set_instr_ptr(s.instr)


def out_word(s: Site) -> Temp:
    """
    The address of a word of the native frame, for a C function's result parameter (PyDict_GetItemRef's). One for the
    whole function (Host.stack_words); what a call leaves there is taken out before anything else runs.
    """

    return s.lo.stack_words('rote_out_word', 1)
