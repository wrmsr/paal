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


def _compact_int_guard(name: str, n: int) -> None:
    @uop(name)
    def guard(s: Site) -> None:
        known = s.lo.constant_operand(s.instr, n) if s.depth == s.instr.stack_depth and n < 2 else None
        if known is int:
            return
        o = s.obj(s.peek(n))
        s.exit_if(s.b.cmp('cnel', s.type_of(o), L.int_type_addr, ty=Ty.W))
        s.exit_if(s.b.cmp('cugel', int_tag(s, o), COMPACT_LIMIT, ty=Ty.W))


_compact_int_guard('_GUARD_TOS_INT', 0)
_compact_int_guard('_GUARD_NOS_INT', 1)

# (o -- o) / (o, unused -- o, unused): EXIT_IF(!Py<Type>_CheckExact(o))
for _name, _n, _type_addr in (
    ('_GUARD_TOS_FLOAT', 0, L.float_type_addr),
    ('_GUARD_NOS_FLOAT', 1, L.float_type_addr),
    ('_GUARD_TOS_UNICODE', 0, L.unicode_type_addr),
    ('_GUARD_NOS_UNICODE', 1, L.unicode_type_addr),
    ('_GUARD_TOS_LIST', 0, L.list_type_addr),
    ('_GUARD_NOS_LIST', 1, L.list_type_addr),
    ('_GUARD_TOS_TUPLE', 0, L.tuple_type_addr),
    ('_GUARD_NOS_TUPLE', 1, L.tuple_type_addr),
):
    _exact_guard(_name, _n, _type_addr)


@uop('_GUARD_NOS_COMPACT_ASCII')
def _guard_nos_compact_ascii(s: Site) -> None:
    # (nos, unused -- nos, unused): EXIT_IF(!PyUnicode_CheckExact(o) || !PyUnicode_IS_COMPACT_ASCII(o))
    o = s.obj(s.peek(1))
    s.exit_if(s.b.cmp('cnel', s.type_of(o), L.unicode_type_addr, ty=Ty.W))
    state = s.b.load_u32(s.b.add(o, L.unicode_state_offset))
    masked = s.b.and_(state, L.unicode_compact_ascii_mask)
    s.exit_if(s.b.cmp('cnel', masked, L.unicode_compact_ascii_value, ty=Ty.W))


@uop('_GUARD_NOS_DICT_SUBSCRIPT')
def _guard_nos_dict_subscript(s: Site) -> None:
    # (nos, unused -- nos, unused): DEOPT_IF(!tp_as_mapping || tp_as_mapping->mp_subscript != _PyDict_Subscript)
    tp = s.type_of(s.obj(s.peek(1)))
    mp = s.b.load(s.b.add(tp, L.type_as_mapping_offset), ty=Ty.L)
    s.exit_if_null(mp)
    sub = s.b.load(s.b.add(mp, L.mapping_subscript_offset), ty=Ty.L)
    s.exit_if(s.b.cmp('cnel', sub, s.lo.sym_addr('_PyDict_Subscript'), ty=Ty.W))


@uop('_GUARD_NOS_DICT_STORE_SUBSCRIPT')
def _guard_nos_dict_store_subscript(s: Site) -> None:
    # (unused, nos, unused -- unused, nos, unused): mp_ass_subscript == _PyDict_StoreSubscript
    tp = s.type_of(s.obj(s.peek(1)))
    mp = s.b.load(s.b.add(tp, L.type_as_mapping_offset), ty=Ty.L)
    s.exit_if_null(mp)
    ass = s.b.load(s.b.add(mp, L.mapping_ass_subscript_offset), ty=Ty.L)
    s.exit_if(s.b.cmp('cnel', ass, s.lo.sym_addr('_PyDict_StoreSubscript'), ty=Ty.W))


@uop('_GUARD_TOS_ANY_DICT')
def _guard_tos_any_dict(s: Site) -> None:
    # (tos -- tos): EXIT_IF(!PyAnyDict_CheckExact(o))
    tp = s.type_of(s.obj(s.peek(0)))
    is_dict = s.b.cmp('ceql', tp, L.dict_type_addr, ty=Ty.W)
    is_fdict = s.b.cmp('ceql', tp, L.frozendict_type_addr, ty=Ty.W)
    s.exit_unless(s.b.or_(is_dict, is_fdict, ty=Ty.W))


@uop('_GUARD_NOS_NOT_NULL')
def _guard_nos_not_null(s: Site) -> None:
    # (nos, unused -- nos, unused): EXIT_IF(PyStackRef_IsNull(nos))
    s.exit_if(s.b.sr_is_null(s.peek(1)))


@uop('_GUARD_THIRD_NULL')
def _guard_third_null(s: Site) -> None:
    # (null, unused, unused -- null, unused, unused): EXIT_IF(!PyStackRef_IsNull(null))
    s.exit_unless(s.b.sr_is_null(s.peek(2)))


# Trailing pop/close micro-ops (3.15 macro factoring)

@uop('_POP_TOP')
def _pop_top(s: Site) -> None:
    s.xclose(s.pop())


@uop('_POP_TOP_INT')
def _pop_top_int(s: Site) -> None:
    s.close(s.pop())


@uop('_POP_TOP_FLOAT')
def _pop_top_float(s: Site) -> None:
    s.close(s.pop())


@uop('_POP_TOP_UNICODE')
def _pop_top_unicode(s: Site) -> None:
    s.close(s.pop())


@uop('_POP_TOP_OPARG')
def _pop_top_oparg(s: Site) -> None:
    for _ in range(s.oparg):
        s.close(s.pop())


# Tier-2 trace-recording micro-ops (no-ops in tier 1 / rote)

for _rec_name in (
    '_RECORD_TOS',
    '_RECORD_TOS_TYPE',
    '_RECORD_NOS',
    '_RECORD_NOS_TYPE',
    '_RECORD_CALLABLE',
):
    @uop(_rec_name)
    def _record_noop(s: Site) -> None:
        pass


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


def compact_signed(s: Site, n: int) -> Temp:
    """The nth item from the top, already guarded exact & compact int, as a signed machine integer."""

    sub_o = s.obj(s.peek(n))
    return compact_value(s, sub_o, int_tag(s, sub_o))


##
# results


def truth(s: Site, flag: Value) -> Temp:
    """`flag` (an l: 0 or 1) ? PyStackRef_True : PyStackRef_False - the singleton picked by arithmetic, no branch."""

    addr = s.b.add(FALSE, s.b.mul(flag, TRUE - FALSE))
    return s.b.or_(addr, L.stackref_tag_refcnt)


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
