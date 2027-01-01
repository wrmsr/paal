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


def _binary_compact_int(s: Site, sym: str) -> None:
    # (left, right -- res, l, r): _PyCompactLong_{Add,Subtract,Multiply}, returning _PyStackRef (NULL on overflow ->
    # EXIT_IF before modifying stack; trailing _POP_TOP_INTs close r and l)
    right = s.peek(0)
    left = s.peek(1)
    res = s.lo.call(sym, [(Ty.L, s.obj(left)), (Ty.L, s.obj(right))])
    s.exit_if(s.b.cmp('ceql', res, L.stackref_null, ty=Ty.W))
    s.pop()
    s.pop()
    s.push(res)
    s.push(left)
    s.push(right)


@uop('_BINARY_OP_ADD_INT')
def _binary_op_add_int(s: Site) -> None:
    _binary_compact_int(s, '_PyCompactLong_Add')


@uop('_BINARY_OP_SUBTRACT_INT')
def _binary_op_subtract_int(s: Site) -> None:
    _binary_compact_int(s, '_PyCompactLong_Subtract')


@uop('_BINARY_OP_MULTIPLY_INT')
def _binary_op_multiply_int(s: Site) -> None:
    _binary_compact_int(s, '_PyCompactLong_Multiply')


def _binary_float(s: Site, op: str) -> None:
    # (left, right -- res, l, r): the doubles combined, a new float made of the result (ERROR_NO_POP on OOM;
    # trailing _POP_TOP_FLOATs close r and l)
    right = s.peek(0)
    left = s.peek(1)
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
    s.error_if_null(res_o)
    s.pop()
    s.pop()
    s.push(s.b.sr_steal(res_o))
    s.push(left)
    s.push(right)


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
    # (left, right -- res, l, r): PyUnicode_Concat, ERROR_NO_POP on OOM; trailing _POP_TOP_UNICODEs close r and l
    right = s.peek(0)
    left = s.peek(1)
    res_o = s.lo.call('PyUnicode_Concat', [(Ty.L, s.obj(left)), (Ty.L, s.obj(right))])
    s.error_if_null(res_o)
    s.pop()
    s.pop()
    s.push(s.b.sr_steal(res_o))
    s.push(left)
    s.push(right)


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
    next_oparg = b.load(b.add(s.lo.bytecode, store_fast + 1), ty=Ty.L, op='loadub', atomic='relaxed')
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
    # (left, right -- left, right): the cache holds the specializer's descriptor (_PyBinaryOpSpecializationDescr);
    # guard != NULL calls guard(left_o, right_o), otherwise checks exact lhs_type & rhs_type
    b = s.b
    left_o = s.obj(s.peek(1))
    right_o = s.obj(s.peek(0))
    guard = b.load(b.add(descr, L.binaryop_descr_guard_offset), ty=Ty.L)
    has_guard = s.lo.block()
    type_check = s.lo.block()
    ok = s.lo.block()
    b.jnz_nonnull(guard, has_guard, type_check)
    b.block(has_guard)
    frame_in_order(s)
    s.exit_unless(check.not_none(s.lo.call_addr(guard, [(Ty.L, left_o), (Ty.L, right_o)], ty=Ty.W)))
    b.jmp(ok)
    b.block(type_check)
    lhs_tp = b.load(b.add(descr, L.binaryop_descr_lhs_type_offset), ty=Ty.L)
    rhs_tp = b.load(b.add(descr, L.binaryop_descr_rhs_type_offset), ty=Ty.L)
    s.exit_if(b.cmp('cnel', s.type_of(left_o), lhs_tp, ty=Ty.W))
    s.exit_if(b.cmp('cnel', s.type_of(right_o), rhs_tp, ty=Ty.W))
    b.jmp(ok)
    b.block(ok)


@uop('_BINARY_OP_EXTEND')
def _binary_op_extend(s: Site, descr: Temp) -> None:
    # (left, right -- res, l, r): the descriptor's action on them (ERROR_NO_POP on failure; trailing _POP_TOPs close)
    action = s.b.load(s.b.add(descr, L.binaryop_descr_action_offset), ty=Ty.L)
    right = s.peek(0)
    left = s.peek(1)
    s.sync()
    res_o = check.not_none(s.lo.call_addr(action, [(Ty.L, s.obj(left)), (Ty.L, s.obj(right))]))
    s.error_if_null(res_o)
    s.pop()
    s.pop()
    s.push(s.b.sr_steal(res_o))
    s.push(left)
    s.push(right)
