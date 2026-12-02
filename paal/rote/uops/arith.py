"""
BINARY_OP's arithmetic forms: both operands exactly int, exactly float, or exactly str (concatenation, and its
in-place form) - and the forms the specializer describes in a table of its own (BINARY_OP_EXTEND).
"""
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value
from ...utils import check
from ..layout import L
from ..site import CODEUNIT
from ..site import Site
from ..site import uop
from .operands import WORD
from .operands import frame_in_order
from .operands import out_word


##


def _binary_leaf(s: Site, sym: str) -> None:
    # (left, right -- res): _PyLong_Add and its like, which take two exact ints - or PyUnicode_Concat, two exact
    # strs; the operands closed, then the error check - an int's deallocation runs nothing, nor does a str's
    right = s.pop()
    left = s.pop()
    res_o = s.lo.call(sym, [(Ty.L, s.obj(left)), (Ty.L, s.obj(right))])
    s.close(right)
    s.close(left)
    s.settle()
    s.error_if_null(res_o)
    s.push(s.b.sr_steal(res_o))


@uop('_BINARY_OP_ADD_INT')
def _binary_op_add_int(s: Site) -> None:
    _binary_leaf(s, '_PyLong_Add')


@uop('_BINARY_OP_SUBTRACT_INT')
def _binary_op_subtract_int(s: Site) -> None:
    _binary_leaf(s, '_PyLong_Subtract')


@uop('_BINARY_OP_MULTIPLY_INT')
def _binary_op_multiply_int(s: Site) -> None:
    _binary_leaf(s, '_PyLong_Multiply')


def _binary_float(s: Site, op: str) -> None:
    # (left, right -- res): the doubles combined, a new float made of the result (_PyFloat_FromDouble_ConsumeInputs,
    # without its reuse of an operand about to die)
    right = s.pop()
    left = s.pop()
    lv = s.b.load(s.b.add(s.obj(left), L.fval_offset), ty=Ty.D)
    rv = s.b.load(s.b.add(s.obj(right), L.fval_offset), ty=Ty.D)
    dres: Value
    if op == 'add':
        dres = s.b.add(lv, rv, ty=Ty.D)

    elif op == 'sub':
        dres = s.b.sub(lv, rv, ty=Ty.D)

    else:
        dres = s.b.mul(lv, rv, ty=Ty.D)

    res_o = s.lo.call('PyFloat_FromDouble', [(Ty.D, dres)])
    s.close(right)
    s.close(left)
    s.settle()
    s.error_if_null(res_o)
    s.push(s.b.sr_steal(res_o))


@uop('_BINARY_OP_ADD_FLOAT')
def _binary_op_add_float(s: Site) -> None:
    _binary_float(s, 'add')


@uop('_BINARY_OP_SUBTRACT_FLOAT')
def _binary_op_subtract_float(s: Site) -> None:
    _binary_float(s, 'sub')


@uop('_BINARY_OP_MULTIPLY_FLOAT')
def _binary_op_multiply_float(s: Site) -> None:
    _binary_float(s, 'mul')


@uop('_BINARY_OP_ADD_UNICODE')
def _binary_op_add_unicode(s: Site) -> None:
    _binary_leaf(s, 'PyUnicode_Concat')


@uop('_BINARY_OP_INPLACE_ADD_UNICODE')
def _binary_op_inplace_add_unicode(s: Site) -> None:
    # `x = x + y` / `x += y`, x a local holding a str: the str appended to where it is, when the local's is the only
    # reference to it. In ceval (left, right -- ), the local written and the STORE_FAST that follows skipped. Here
    # (left, right -- res), and the STORE_FAST runs: the local is emptied for the append - as ceval takes its
    # reference - and gets its value back from the stack.
    b = s.b
    right = s.peek(0)
    left = s.peek(1)

    # next_instr->op.arg: the local of that STORE_FAST (the specializer saw the instruction there; an index of one
    # byte, or another instruction would be first)
    store_fast = s.instr.offset + CODEUNIT * (1 + s.form.cache_units)
    next_oparg = b.load(b.add(s.lo.bytecode, store_fast + 1), ty=Ty.L, op='loadub')
    target = b.add(s.lo.local_slot(0), b.mul(next_oparg, WORD))
    local = b.load(target, ty=Ty.L)
    s.exit_if(b.cmp('cnel', s.obj(local), s.obj(left), ty=Ty.W))
    s.commit()

    # The stack's reference goes before the append, not after it: PyUnicode_Append extends a str it holds the only
    # reference to. Nothing is freed by this - the local still holds the str - so nothing runs, and it need not wait
    # for the frame as `close` does.
    b.sr_close(left)
    temp = b.sr_as_obj_steal(local)
    b.store(b.sr_null(), target, ty=Ty.L)
    right_o = b.sr_as_obj_steal(right)
    s.pop()
    s.pop()
    s.settle()
    word = out_word(s)
    b.store(temp, word, ty=Ty.L)
    s.lo.call_void('PyUnicode_Append', [(Ty.L, word), (Ty.L, right_o)])
    b.decref(right_o)
    res_o = b.load(word, ty=Ty.L)
    s.error_if_null(res_o)  # (the local stays unbound, as ceval leaves it)
    s.push(b.sr_steal(res_o))


@uop('_GUARD_BINARY_OP_EXTEND')
def _guard_binary_op_extend(s: Site, descr: Temp) -> None:
    # (left, right -- left, right): the cache holds the specializer's descriptor for this operator and these operand
    # types (_PyBinaryOpSpecializationDescr); its guard is a C predicate on the two operands
    guard = s.b.load(s.b.add(descr, L.binaryop_descr_guard_offset), ty=Ty.L)
    frame_in_order(s)
    args = [(Ty.L, s.obj(s.peek(1))), (Ty.L, s.obj(s.peek(0)))]
    s.exit_unless(check.not_none(s.lo.call_addr(guard, args, ty=Ty.W)))


@uop('_BINARY_OP_EXTEND')
def _binary_op_extend(s: Site, descr: Temp) -> None:
    # (left, right -- res): the descriptor's action on them
    action = s.b.load(s.b.add(descr, L.binaryop_descr_action_offset), ty=Ty.L)
    right = s.peek(0)
    left = s.peek(1)
    s.sync()
    res_o = check.not_none(s.lo.call_addr(action, [(Ty.L, s.obj(left)), (Ty.L, s.obj(right))]))
    s.pop()
    s.pop()
    s.close(right)
    s.close(left)
    s.settle()
    s.error_if_null(res_o)
    s.push(s.b.sr_steal(res_o))
