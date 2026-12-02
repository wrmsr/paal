"""
CALL's forms for what is not a Python function: a builtin function, a method of a builtin type, a builtin type - each
called as ceval's specialized instruction calls it, its C function reached from here. (And CALL_KW's one such form.)

The stack is `callable, self_or_null, args[oparg]`, and a form counts its arguments as ceval does: oparg of them, and
self_or_null before them when it is not NULL (`total_args`). oparg is known here; the rest is a test of that one slot.

A C function takes its arguments as objects, in a vector; on the frame they are stackrefs. ceval converts them into an
array on its C stack (STACKREFS_TO_PYOBJECTS); these forms into a scratch on theirs (_scratch) - whose address is
also how the forms ceval guards with _Py_ReachedRecursionLimit tell how deep the C stack is.

After a call that ran what it pleased the frame may no longer be this code's to run, as after the generic CALL; and
the forms that end in _CHECK_PERIODIC look at the eval breaker there, as ceval does (_after_call: one read for both).
"""
import typing as ta
import weakref

from ...bytecode.decoding import DecodedInstr
from ...mir.nodes import Const
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value
from ...utils import check
from ...utils import dataclasses as dc
from ..layout import FALSE
from ..layout import NONE
from ..layout import TRUE
from ..layout import L
from ..site import CODEUNIT
from ..site import Site
from ..site import uop


##


_WORD = 8  # a PyObject *

# the arguments (self among them) a call's vector has room for in the scratch: as many as ceval keeps on its own C
# stack before it allocates (MAX_STACKREF_SCRATCH). A call of more is left to the head.
_MAX_ARGS = 10

_SCRATCH = 'rote_call_scratch'  # (Host.stack_words' key)

# the sites whose call micro-op has looked at the eval breaker, events and all (_after_call): its _CHECK_PERIODIC's
_LOOKED: weakref.WeakSet[Site] = weakref.WeakSet()


##
# what the forms share


def _scratch(s: Site) -> Temp:
    """The calls' scratch: _MAX_ARGS words of this invocation's C stack, one for the whole function."""

    return s.lo.stack_words(_SCRATCH, _MAX_ARGS)


def _reached_recursion_limit(s: Site) -> Temp:
    # _Py_ReachedRecursionLimit: the C stack - it grows down, and the scratch is on it - is at its soft limit
    limit = s.b.load(s.b.add(s.lo.tstate, L.tstate_c_stack_soft_limit_offset), ty=Ty.L)
    return s.b.cmp('culel', _scratch(s), limit, ty=Ty.W)


def _never(s: Site) -> None:
    """
    A shape the form does not come in - its count of the arguments cannot hold, or they are more than the scratch has
    room for: the guard that says so always fails, and the instruction is the head's.
    """

    s.exit_if(Const(1))
    for _ in range(2 + s.oparg):
        s.pop()
    s.push(s.b.sr_null())  # (not reached: the stack's depth, for the scaffold)
    _LOOKED.add(s)


def _exact_args(s: Site, total: int) -> bool | None:
    """
    EXIT_IF(total_args != `total`), oparg known: either they are all arguments and self_or_null must be NULL, or they
    are one short and it must not be. Returns which - whether self_or_null is NULL past the guard - or None when it is
    neither (nothing is emitted: _never).
    """

    if s.oparg == total:
        s.exit_unless(s.b.sr_is_null(s.peek(s.oparg)))
        return True

    if s.oparg == total - 1:
        s.exit_if(s.b.sr_is_null(s.peek(s.oparg)))
        return False

    return None


class _Arguments(ta.NamedTuple):
    """A call's arguments as ceval counts them: self_or_null first, when it is not NULL."""

    null: Temp   # (l) 1 when self_or_null is NULL - the arguments are the ones after it - else 0
    total: Temp  # (l) total_args


def _arguments(s: Site) -> _Arguments:
    # int total_args = oparg; if (!PyStackRef_IsNull(self_or_null)) { arguments--; total_args++; }
    null = s.b.cmp('ceql', s.peek(s.oparg), s.b.sr_null())
    return _Arguments(null, s.b.sub(1 + s.oparg, null))


def _first_argument(s: Site, a: _Arguments) -> Temp:
    # arguments[0]: what self_or_null's slot holds, or the slot after it
    at = s.b.add(s.slot_addr(s.oparg), s.b.mul(a.null, L.stackref_size))
    return s.b.load(at, ty=Ty.L)


def _vector(s: Site, a: _Arguments) -> Temp:
    """
    STACKREFS_TO_PYOBJECTS(arguments, total_args, args_o): self_or_null and the arguments, each as the object it refers
    to (NULL as NULL), laid out in the scratch - the vector starts at the first of them that counts. The scratch has
    room (_MAX_ARGS), so the conversion cannot fail.
    """

    scratch = _scratch(s)
    for k in range(1 + s.oparg):
        s.b.store(s.obj(s.peek(s.oparg - k)), s.b.add(scratch, _WORD * k), ty=Ty.L)
    return s.b.add(scratch, s.b.mul(a.null, _WORD))


def _guard_type(s: Site, obj: Value, type_addr: int) -> None:
    # EXIT_IF(!Py_IS_TYPE(obj, type))
    s.exit_if(s.b.cmp('cnel', s.type_of(obj), type_addr, ty=Ty.W))


def _guard_flags(s: Site, ml: Value, flags: int) -> None:
    # EXIT_IF(ml->ml_flags != flags): the calling convention of a PyMethodDef's function, exactly
    s.exit_if(s.b.cmp('cnel', s.b.load_u32(s.b.add(ml, L.methoddef_flags_offset)), flags, ty=Ty.W))


def _method_def(s: Site, method: Value) -> Temp:
    # EXIT_IF(!Py_IS_TYPE(method, &PyMethodDescr_Type)); meth = method->d_method
    _guard_type(s, method, L.method_descr_type_addr)
    return s.b.load(s.b.add(method, L.method_descr_method_offset), ty=Ty.L)


def _guard_receiver(s: Site, method: Value, self_o: Value) -> None:
    # EXIT_IF(!Py_IS_TYPE(self, method->d_common.d_type)): an instance of the descriptor's own type, not of a subclass
    d_type = s.b.load(s.b.add(method, L.method_descr_type_offset), ty=Ty.L)
    s.exit_if(s.b.cmp('cnel', s.type_of(self_o), d_type, ty=Ty.W))


def _callable_cache(s: Site, offset: int) -> Temp:
    # tstate->interp->callable_cache: the builtins the specializer knows by sight
    interp = s.b.load(s.b.add(s.lo.tstate, L.tstate_interp_offset), ty=Ty.L)
    return s.b.load(s.b.add(interp, offset), ty=Ty.L)


def _c_call(s: Site, fn: Value, *args: Value | int) -> Temp:
    return check.not_none(s.lo.call_addr(fn, [(Ty.L, a) for a in args]))


def _error_if_negative(s: Site, v: Value, *, ty: Ty) -> None:
    # if (v < 0) ERROR_NO_POP(): Site's check is of a pointer - here, "not negative"
    s.error_if_null(s.b.cmp('csgel' if ty is Ty.L else 'csgew', v, 0))


def _decref_inputs(s: Site, *, null_self: bool = False) -> None:
    """
    DECREF_INPUTS of `callable, self_or_null, args[oparg]`: popped, to be closed once the frame no longer shows them -
    the arguments from the last, then self_or_null (not when a guard found it NULL: `null_self`), then the callable.
    """

    for _ in range(s.oparg):
        s.close(s.pop())
    self_or_null = s.pop()
    callable_ = s.pop()
    if null_self:
        s.close(callable_)
    else:
        # (the callable through xclose as well: Site closes before it xcloses, and the callable is the last to go)
        s.xclose(self_or_null)
        s.xclose(callable_)


def _instrumentation(s: Site) -> Temp:
    # the instrumentation version: the eval breaker's bits above its events
    breaker = s.b.load(s.b.add(s.lo.tstate, L.tstate_eval_breaker_offset), ty=Ty.L)
    return s.b.and_(breaker, ~L.eval_events_mask)


def _after(s: Site) -> DecodedInstr:
    """
    Where the interpreter takes the frame up when this instruction is done: at the next one, the stack as it now is.
    (Host.exit_to_ceval is told where by an instruction; of this one it reads the offset and the depth.)
    """

    return dc.replace(
        s.instr,
        offset=s.instr.offset + CODEUNIT * (1 + s.form.cache_units),
        prefix_offset=-1,
        stack_depth=s.depth,
    )


def _after_call(s: Site, before: Value) -> None:
    """
    After a call, its result on the stack: what the instruction still owes, in one read of the eval breaker - against
    the instrumentation version as it was before the call, which has no event bits (the word is that again only if
    the version has not moved and nothing is pending).

    - The version moved while the call ran - a debugger arrived, a tool asked for this code's events: the rest of the
      frame is the interpreter's, which emits them; native code emits none. What the generic CALL does after every
      call (the baseline's _post_call_monitoring_check).
    - Something is pending - a signal, a pending call, a collection, a request to stop the world - and the form ends
      in _CHECK_PERIODIC: that micro-op, here. ceval also reports a quiescent state there every time; this does when
      something is pending (reporting less often only delays the reclaiming of memory other threads freed, and the
      loops' back-edges report too). The work is the runtime's (paal_check_periodic): 0 when it raised, 2 when
      monitoring now wants this frame's events.
    """

    s.settle()
    periodic = any(p.uop == '_CHECK_PERIODIC' for p in s.form.parts)
    now = s.b.load(s.b.add(s.lo.tstate, L.tstate_eval_breaker_offset), ty=Ty.L)
    slow = s.lo.block(cold=True)
    cont = s.lo.block()
    if not periodic:
        s.b.jnz(s.b.cmp('cnel', s.b.and_(now, ~L.eval_events_mask), before, ty=Ty.W), slow, cont)
        s.b.block(slow)
    else:
        _LOOKED.add(s)
        s.b.jnz(s.b.cmp('cnel', now, before, ty=Ty.W), slow, cont)
        s.b.block(slow)
        pending = s.lo.block(cold=True)
        leave = s.lo.block(cold=True)
        s.b.jnz(s.b.cmp('cnel', s.b.and_(now, ~L.eval_events_mask), before, ty=Ty.W), leave, pending)
        s.b.block(pending)
        s.lo.set_instr_ptr(s.instr)
        res = s.lo.call('paal_check_periodic', [(Ty.L, s.lo.tstate), (Ty.L, s.lo.frame)])
        s.error_if_null(res)
        s.b.jnz(s.b.cmp('ceql', res, 2, ty=Ty.W), leave, cont)
        s.b.block(leave)

    s.lo.exit_to_ceval(_after(s))
    s.b.block(cont)


def _result(s: Site, res_o: Value, before: Value) -> None:
    # (the inputs given up:) ERROR_IF(res_o == NULL); res = PyStackRef_FromPyObjectSteal(res_o)
    s.settle()
    s.error_if_null(res_o)
    s.push(s.b.sr_steal(res_o))
    _after_call(s, before)


@uop('_CHECK_PERIODIC')
def _check_periodic(s: Site) -> None:
    # ( -- ): the eval breaker after a call - which the call's own micro-op has looked at, in its read of the
    # instrumentation version (_after_call)
    if s not in _LOOKED:
        raise RuntimeError(f'{s.form.name}: _CHECK_PERIODIC after a micro-op that has not looked at the eval breaker')


##
# a method of a builtin type: `callable` its descriptor, the receiver the first argument


@uop('_CALL_METHOD_DESCRIPTOR_O')
def _call_method_descriptor_o(s: Site) -> None:
    # (callable, self_or_null, args[oparg] -- res): METH_O - cfunc(self, the one argument)
    null_self = _exact_args(s, 2)
    if null_self is None:
        _never(s)
        return

    method = s.obj(s.peek(s.oparg + 1))
    meth = _method_def(s, method)
    _guard_flags(s, meth, L.meth_o)
    s.exit_if(_reached_recursion_limit(s))
    arg_o = s.obj(s.peek(0))
    self_o = s.obj(s.peek(1))  # arguments[0]: self_or_null, or the first of two arguments
    _guard_receiver(s, method, self_o)
    cfunc = s.b.load(s.b.add(meth, L.methoddef_meth_offset), ty=Ty.L)
    before = _instrumentation(s)
    s.sync()
    res_o = _c_call(s, cfunc, self_o, arg_o)
    _decref_inputs(s, null_self=null_self)
    _result(s, res_o, before)


def _method_descriptor_fast(s: Site, *, keywords: bool) -> None:
    # (callable, self_or_null, args[oparg] -- res): METH_FASTCALL - cfunc(self, the arguments after it, how many) -
    # and with METH_KEYWORDS, the names of the keyword arguments: none
    if 1 + s.oparg > _MAX_ARGS:
        _never(s)
        return

    a = _arguments(s)
    if not s.oparg:
        s.exit_if(a.null)  # EXIT_IF(total_args == 0)
    method = s.obj(s.peek(s.oparg + 1))
    meth = _method_def(s, method)
    _guard_flags(s, meth, L.meth_fastcall | (L.meth_keywords if keywords else 0))
    self_o = s.obj(_first_argument(s, a))
    _guard_receiver(s, method, self_o)
    cfunc = s.b.load(s.b.add(meth, L.methoddef_meth_offset), ty=Ty.L)
    args_o = _vector(s, a)
    before = _instrumentation(s)
    s.sync()
    res_o = _c_call(s, cfunc, self_o, s.b.add(args_o, _WORD), s.b.sub(a.total, 1), *([0] if keywords else []))
    _decref_inputs(s)
    _result(s, res_o, before)


@uop('_CALL_METHOD_DESCRIPTOR_FAST')
def _call_method_descriptor_fast(s: Site) -> None:
    _method_descriptor_fast(s, keywords=False)


@uop('_CALL_METHOD_DESCRIPTOR_FAST_WITH_KEYWORDS')
def _call_method_descriptor_fast_with_keywords(s: Site) -> None:
    _method_descriptor_fast(s, keywords=True)


@uop('_CALL_METHOD_DESCRIPTOR_NOARGS')
def _call_method_descriptor_noargs(s: Site) -> None:
    # (callable, self_or_null, args[oparg] -- res): METH_NOARGS - cfunc(self, NULL)
    null_self = _exact_args(s, 1)
    if null_self is None:
        _never(s)
        return

    method = s.obj(s.peek(s.oparg + 1))
    meth = _method_def(s, method)
    self_o = s.obj(s.peek(0))  # args[0]: self_or_null, or the one argument
    _guard_receiver(s, method, self_o)
    _guard_flags(s, meth, L.meth_noargs)
    s.exit_if(_reached_recursion_limit(s))
    cfunc = s.b.load(s.b.add(meth, L.methoddef_meth_offset), ty=Ty.L)
    before = _instrumentation(s)
    s.sync()
    res_o = _c_call(s, cfunc, self_o, 0)
    _decref_inputs(s, null_self=null_self)
    _result(s, res_o, before)


##
# a builtin function: `callable` a PyCFunctionObject, called with its own self (its module, or the object it is a
# method of)


class _Builtin(ta.NamedTuple):
    ml: Temp     # its PyMethodDef
    cself: Temp  # PyCFunction_GET_SELF: m_self - the flags the forms guard on are never METH_STATIC's


def _builtin(s: Site, callable_o: Value) -> _Builtin:
    # EXIT_IF(!PyCFunction_CheckExact(callable_o))
    _guard_type(s, callable_o, L.builtin_function_type_addr)
    return _Builtin(
        s.b.load(s.b.add(callable_o, L.cfunction_ml_offset), ty=Ty.L),
        s.b.load(s.b.add(callable_o, L.cfunction_self_offset), ty=Ty.L),
    )


@uop('_CALL_BUILTIN_O')
def _call_builtin_o(s: Site) -> None:
    # (callable, self_or_null, args[oparg] -- res): METH_O - cfunc(its self, the one argument)
    null_self = _exact_args(s, 1)
    if null_self is None:
        _never(s)
        return

    builtin = _builtin(s, s.obj(s.peek(s.oparg + 1)))
    _guard_flags(s, builtin.ml, L.meth_o)
    s.exit_if(_reached_recursion_limit(s))
    cfunc = s.b.load(s.b.add(builtin.ml, L.methoddef_meth_offset), ty=Ty.L)
    arg_o = s.obj(s.peek(0))  # args[0]: the one argument, or self_or_null when that is it
    before = _instrumentation(s)
    s.sync()
    res_o = _c_call(s, cfunc, builtin.cself, arg_o)
    _decref_inputs(s, null_self=null_self)
    _result(s, res_o, before)


def _builtin_fast(s: Site, *, keywords: bool) -> None:
    # (callable, self_or_null, args[oparg] -- res): METH_FASTCALL - cfunc(its self, the arguments, how many) - and
    # with METH_KEYWORDS, the names of the keyword arguments: none
    if 1 + s.oparg > _MAX_ARGS:
        _never(s)
        return

    a = _arguments(s)
    builtin = _builtin(s, s.obj(s.peek(s.oparg + 1)))
    _guard_flags(s, builtin.ml, L.meth_fastcall | (L.meth_keywords if keywords else 0))
    cfunc = s.b.load(s.b.add(builtin.ml, L.methoddef_meth_offset), ty=Ty.L)
    args_o = _vector(s, a)
    before = _instrumentation(s)
    s.sync()
    res_o = _c_call(s, cfunc, builtin.cself, args_o, a.total, *([0] if keywords else []))
    _decref_inputs(s)
    _result(s, res_o, before)


@uop('_CALL_BUILTIN_FAST')
def _call_builtin_fast(s: Site) -> None:
    _builtin_fast(s, keywords=False)


@uop('_CALL_BUILTIN_FAST_WITH_KEYWORDS')
def _call_builtin_fast_with_keywords(s: Site) -> None:
    _builtin_fast(s, keywords=True)


##
# the builtins the specializer knows by sight


@uop('_CALL_LIST_APPEND')
def _call_list_append(s: Site) -> None:
    # (callable, self, arg -- ): `a_list.append(x)`, its result dropped - the specializer picks the form only before
    # a POP_TOP, which ceval then skips. Here that POP_TOP is lowered after this instruction like any other, and pops
    # the None this pushes for it.
    #
    # ceval appends under the list's lock if it gets it at once, and leaves a contended list to the head. The lock's
    # fast path and the store that publishes the item are not this IR's to write (an atomic exchange, a release
    # store): PyList_Append is the same append - _PyList_AppendTakeRef of a new reference - under the same lock,
    # waited for.
    if s.oparg != 1:
        _never(s)
        return

    callable_, self_, arg = s.peek(2), s.peek(1), s.peek(0)
    s.exit_if(s.b.cmp('cnel', s.obj(callable_), _callable_cache(s, L.interp_callable_list_append_offset), ty=Ty.W))
    s.exit_if(s.b.sr_is_null(self_))
    self_o = s.obj(self_)
    flags = s.b.load(s.b.add(s.type_of(self_o), L.type_flags_offset), ty=Ty.L)
    s.exit_if(s.b.cmp('ceql', s.b.and_(flags, L.tpflags_list_subclass), 0, ty=Ty.W))  # !PyList_Check(self_o)
    s.sync()
    err = s.lo.call('PyList_Append', [(Ty.L, self_o), (Ty.L, s.obj(arg))], ty=Ty.W)
    for _ in range(3):
        s.pop()
    s.close(arg)  # (ceval's append steals it; PyList_Append took a reference of its own)
    s.close(self_)
    s.close(callable_)
    s.settle()
    s.error_if_null(s.b.cmp('ceqw', err, 0))  # ERROR_IF(err)
    s.push(s.b.sr_immortal(NONE))


@uop('_GUARD_NOS_NULL')
def _guard_nos_null(s: Site) -> None:
    # (null, unused -- null, unused): of the one-argument forms - self_or_null
    s.exit_unless(s.b.sr_is_null(s.peek(s.oparg)))


def _guard_callable(s: Site, callable_o: Value | int) -> None:
    # (callable, unused, unused -- callable, unused, unused): DEOPT_IF(callable_o != that very object)
    s.exit_if(s.b.cmp('cnel', s.obj(s.peek(s.oparg + 1)), callable_o, ty=Ty.W))


@uop('_GUARD_CALLABLE_LEN')
def _guard_callable_len(s: Site) -> None:
    _guard_callable(s, _callable_cache(s, L.interp_callable_len_offset))


@uop('_CALL_LEN')
def _call_len(s: Site) -> None:
    # (callable, null, arg -- res): len(arg) - an error leaves with the inputs on the stack (ERROR_NO_POP)
    if s.oparg != 1:
        _never(s)
        return

    arg = s.peek(0)
    before = _instrumentation(s)
    s.sync()
    len_i = s.lo.call('PyObject_Length', [(Ty.L, s.obj(arg))])
    _error_if_negative(s, len_i, ty=Ty.L)
    res_o = s.lo.call('PyLong_FromSsize_t', [(Ty.L, len_i)])
    s.error_if_null(res_o)
    _decref_inputs(s, null_self=True)
    s.push(s.b.sr_steal(res_o))
    _after_call(s, before)


@uop('_CALL_ISINSTANCE')
def _call_isinstance(s: Site) -> None:
    # (callable, self_or_null, args[oparg] -- res): isinstance(inst, cls) - an error leaves with the inputs on the
    # stack (ERROR_NO_POP)
    null_self = _exact_args(s, 2)
    if null_self is None:
        _never(s)
        return

    _guard_callable(s, _callable_cache(s, L.interp_callable_isinstance_offset))
    cls_o = s.obj(s.peek(0))
    inst_o = s.obj(s.peek(1))  # arguments[0]: self_or_null, or the first of two arguments
    before = _instrumentation(s)
    s.sync()
    retval = s.lo.call('PyObject_IsInstance', [(Ty.L, inst_o), (Ty.L, cls_o)], ty=Ty.W)
    _error_if_negative(s, retval, ty=Ty.W)
    # res = retval ? PyStackRef_True : PyStackRef_False: the singleton's address, tagged (immortal)
    addr = s.b.add(FALSE, s.b.mul(s.b.cmp('cnew', retval, 0), TRUE - FALSE))
    _decref_inputs(s, null_self=null_self)
    s.push(s.b.or_(addr, L.stackref_tag_deferred))
    _after_call(s, before)


@uop('_GUARD_CALLABLE_TYPE_1')
def _guard_callable_type_1(s: Site) -> None:
    _guard_callable(s, L.type_type_addr)


@uop('_CALL_TYPE_1')
def _call_type_1(s: Site) -> None:
    # (callable, null, arg -- res): type(arg) - a new reference to it, on the frame before the argument is closed.
    # The callable is `type`: nothing to close.
    if s.oparg != 1:
        _never(s)
        return

    s.sync()  # (closing the argument can run anything)
    arg = s.pop()
    s.pop()
    s.pop()
    s.push(s.b.sr_new(s.type_of(s.obj(arg))))
    s.close(arg)


@uop('_GUARD_CALLABLE_STR_1')
def _guard_callable_str_1(s: Site) -> None:
    _guard_callable(s, L.unicode_type_addr)


@uop('_GUARD_CALLABLE_TUPLE_1')
def _guard_callable_tuple_1(s: Site) -> None:
    _guard_callable(s, L.tuple_type_addr)


def _call_type_of_1(s: Site, sym: str) -> None:
    # (callable, null, arg -- res): str(arg), tuple(arg) - the type's own conversion of one argument. The callable
    # is that type: nothing to close.
    if s.oparg != 1:
        _never(s)
        return

    arg = s.peek(0)
    before = _instrumentation(s)
    s.sync()
    res_o = s.lo.call(sym, [(Ty.L, s.obj(arg))])
    for _ in range(3):
        s.pop()
    s.close(arg)
    _result(s, res_o, before)


@uop('_CALL_STR_1')
def _call_str_1(s: Site) -> None:
    _call_type_of_1(s, 'PyObject_Str')


@uop('_CALL_TUPLE_1')
def _call_tuple_1(s: Site) -> None:
    _call_type_of_1(s, 'PySequence_Tuple')


##
# a builtin type, and whatever else is not Python's to run


@uop('_CALL_BUILTIN_CLASS')
def _call_builtin_class(s: Site) -> None:
    # (callable, self_or_null, args[oparg] -- res): a type with a vectorcall of its own - int(x), range(a, b) -
    # tp_vectorcall(the type, the arguments, how many, no keyword names)
    if 1 + s.oparg > _MAX_ARGS:
        _never(s)
        return

    tp = s.obj(s.peek(s.oparg + 1))
    flags = s.b.load(s.b.add(s.type_of(tp), L.type_flags_offset), ty=Ty.L)
    s.exit_if(s.b.cmp('ceql', s.b.and_(flags, L.tpflags_type_subclass), 0, ty=Ty.W))  # !PyType_Check(callable_o)
    a = _arguments(s)
    vectorcall = s.b.load(s.b.add(tp, L.type_vectorcall_offset), ty=Ty.L)
    s.exit_if_null(vectorcall)
    args_o = _vector(s, a)
    before = _instrumentation(s)
    s.sync()
    res_o = _c_call(s, vectorcall, tp, args_o, a.total, 0)
    _decref_inputs(s)
    _result(s, res_o, before)


def _check_is_not_py_callable(s: Site, callable_: Value) -> None:
    # EXIT_IF(PyFunction_Check(callable_o)); EXIT_IF(Py_TYPE(callable_o) == &PyMethod_Type)
    tp = s.type_of(s.obj(callable_))
    s.exit_if(s.b.cmp('ceql', tp, L.function_type_addr, ty=Ty.W))
    s.exit_if(s.b.cmp('ceql', tp, L.method_type_addr, ty=Ty.W))


@uop('_CHECK_IS_NOT_PY_CALLABLE')
def _check_is_not_py_callable_(s: Site) -> None:
    # (callable, unused, unused[oparg] -- callable, unused, unused[oparg])
    _check_is_not_py_callable(s, s.peek(s.oparg + 1))


def _runtime_call(s: Site, helper: str, n_in: int) -> None:
    """
    The runtime's own call of the window (paal_call_py, paal_call_kw_py) - what the instruction unspecialized is
    lowered to. It gives the inputs up itself, on a result and on an error alike, and leaves the frame's stack below
    them.
    """

    before = _instrumentation(s)
    s.sync()
    window = s.slot_addr(n_in - 1)
    res_o = s.lo.call(helper, [(Ty.L, s.lo.tstate), (Ty.L, s.lo.frame), (Ty.L, window), (Ty.W, s.oparg)])
    for _ in range(n_in):
        s.pop()
    _result(s, res_o, before)


@uop('_CALL_NON_PY_GENERAL')
def _call_non_py_general(s: Site) -> None:
    # (callable, self_or_null, args[oparg] -- res): what the specializer has no better form for, which ceval calls with
    # the general vectorcall. So, in the end, does the runtime's call - after trying what it reaches directly: a C
    # function by its convention, a plain class by allocating it and running its __init__, object.__setattr__ (every
    # field of a frozen dataclass) without the slot wrapper's argument tuple. Transcribed to the letter, this form was
    # the slower way to make those calls than no fast path at all.
    _runtime_call(s, 'paal_call_py', 2 + s.oparg)


@uop('_CHECK_IS_NOT_PY_CALLABLE_KW')
def _check_is_not_py_callable_kw(s: Site) -> None:
    # (callable, unused, unused[oparg], unused -- callable, unused, unused[oparg], unused)
    _check_is_not_py_callable(s, s.peek(s.oparg + 2))


@uop('_CALL_KW_NON_PY')
def _call_kw_non_py(s: Site) -> None:
    # (callable, self_or_null, args[oparg], kwnames -- res): CALL_KW's general vectorcall - the last len(kwnames) of
    # the arguments are the keywords'. As _CALL_NON_PY_GENERAL, the runtime's call.
    _runtime_call(s, 'paal_call_kw_py', 3 + s.oparg)
