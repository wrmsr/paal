"""
The rules of calls that are instructions of the graph: a builtin whose answer the code can find itself, and the
calls that are calls - made with the frame in order and the window in its slots, as the runtime's helpers and the
interpreter find them.
"""
from ... import _rt
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import Call
from ..ir.ops import CallBuiltin
from ..ir.ops import CallC
from ..ir.ops import CallKnown
from ..ir.ops import CheckBreaker
from ..ir.ops import IsInstance
from ..ir.ops import IsInstanceKnown
from ..ir.ops import TypeOf
from ..ir.ops import WeakrefGet
from ..ir.states import FrameState
from .entries import NOT_TAKEN
from .entries import layout
from .rules import Emitter
from .rules import lowers


##


_OBJ = object_layout()
_TYPE = _rt.get_type_layout()


@lowers(TypeOf)
def _type_of(e: Emitter, op: TypeOf) -> MirValue | None:
    b = e.b
    return b.sr_new(b.load(b.add(e.obj(op.args[0]), _TYPE['ob_type_offset']), ty=Ty.L))


@lowers(IsInstance)
def _is_instance(e: Emitter, op: IsInstance) -> MirValue | None:
    # PyObject_IsInstance's own first question, in line: the object's type is the class itself. Then what the
    # runtime knows without running anything (paal_isinstance_remembered): a base of the type's; a tuple of classes
    # holding either; a plain class the type is no kind of, where the type's `__class__` is object's own (the one
    # way it could still be yes); an ABC's remembered answer. What is left is the full check (paal_isinstance: the
    # interpreter's, with an ABC asked through the C function under its `__instancecheck__`), which may run Python
    # and may raise: called with the frame in order, on a path of its own.
    b = e.b
    state = check.not_none(op.state)
    obj, cls = e.obj(op.args[0]), e.obj(op.args[1])
    exact, other, known, full, done = e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont()
    tp = b.load(b.add(obj, _TYPE['ob_type_offset']), ty=Ty.L)
    b.jnz(b.cmp('ceql', tp, cls, ty=Ty.W), exact, other)
    b.block(exact)
    b.store(1, e.meet, ty=Ty.W)
    b.jmp(done)
    b.block(other)
    remembered = check.not_none(b.call(
        e.helper('paal_isinstance_remembered'), [(Ty.L, obj), (Ty.L, cls)], ty=Ty.W))
    b.jnz(b.cmp('csltw', remembered, 0, ty=Ty.W), full, known)
    b.block(known)
    b.store(remembered, e.meet, ty=Ty.W)
    b.jmp(done)
    b.block(full, cold=True)
    made = e.call_out_aside(op.instr, state)
    check.state(not made)  # (the lifter made every stack entry an object before this instruction)
    answer = check.not_none(b.call(e.helper('paal_isinstance'), [(Ty.L, obj), (Ty.L, cls)], ty=Ty.W))
    answered = e.cont(cold=True)
    b.jnz(b.cmp('csltw', answer, 0, ty=Ty.W), e.raised(op.instr, state), answered)
    b.block(answered, cold=True)
    b.store(b.cmp('cnew', answer, 0, ty=Ty.W), e.meet, ty=Ty.W)
    b.jmp(done)
    b.block(done)
    e.consumed(state, 4)
    return b.cmp('cnew', b.load(e.meet, ty=Ty.W), 0, ty=Ty.W)


@lowers(IsInstanceKnown)
def _is_instance_known(e: Emitter, op: IsInstanceKnown) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    obj, cls = e.obj(op.args[0]), e.obj(op.args[1])
    exact, other, done = e.cont(), e.cont(), e.cont()
    b.jnz(b.cmp('ceql', _type(e, obj), cls, ty=Ty.W), exact, other)
    b.block(exact)
    b.store(1, e.meet, ty=Ty.W)
    b.jmp(done)
    b.block(other)
    remembered = check.not_none(b.call(
        e.helper('paal_isinstance_remembered'), [(Ty.L, obj), (Ty.L, cls)], ty=Ty.W))
    e.must(b.cmp('csgew', remembered, 0, ty=Ty.W), state)  # (not known: the interpreter's to find out)
    b.store(remembered, e.meet, ty=Ty.W)
    b.jmp(done)
    b.block(done)
    return b.cmp('cnew', b.load(e.meet, ty=Ty.W), 0, ty=Ty.W)


@lowers(WeakrefGet)
def _weakref_get(e: Emitter, op: WeakrefGet) -> MirValue | None:
    b = e.b
    return b.sr_steal(check.not_none(b.call(e.helper('paal_weakref_call'), [(Ty.L, e.obj(op.args[0]))], ty=Ty.L)))


# the calls that are calls


def _window(e: Emitter, op: Call) -> tuple[FrameState, int, Temp]:
    """The call's frame state, how many entries its window is, and where in the frame the window starts."""

    state = check.not_none(op.state)
    n_in = op.window
    return state, n_in, e.stack_slot(len(state.stack) - n_in)


def _type(e: Emitter, obj: MirValue) -> MirValue:
    return e.b.load(e.b.add(obj, _TYPE['ob_type_offset']), ty=Ty.L)


def _taking(e: Emitter, op: Call, helper: str, window: Temp, *more: tuple[Ty, MirValue]) -> MirValue:
    """
    One of the runtime's calls that take the window over (paal_call_py's contract): the arguments moved into the
    callee's frame or given up, the frame's stack pointer below them, on an error too.
    """

    return check.not_none(e.b.call(
        e.helper(helper),
        [(Ty.L, e.tstate), (Ty.L, e.frame), (Ty.L, window), (Ty.W, MirConst(op.instr.oparg)), *more],
        ty=Ty.L,
    ))


def _lending(e: Emitter, op: Call, window: Temp) -> MirValue:
    """The callable's vectorcall, the window lent to it (paal_call): the caller's still, whatever comes back."""

    return check.not_none(e.b.call(
        e.helper('paal_call'), [(Ty.L, e.tstate), (Ty.L, window), (Ty.W, MirConst(op.instr.oparg))], ty=Ty.L))


def _result(e: Emitter, op: Call, state: FrameState, n_in: int, ref: MirValue, *, lent: bool) -> MirValue:
    # `lent`: the window is still in the frame's slots - the stack pointer is moved below it here, so that nothing
    # looks at what the caller is about to give up
    e.consumed(state, n_in, popped=lent and not op.observed)
    if op.observed:
        e.left(len(state.stack) - n_in, op, ref)
    return ref


@lowers(Call)
def _call(e: Emitter, op: Call) -> MirValue | None:
    b = e.b
    state, n_in, window = _window(e, op)
    direct = not op.kw and e.direct_entries and layout().code_extra_index < 1 << 63
    callee = e.obj(op.args[0]) if direct else None
    e.call_out(op.instr, state)
    done = e.cont()
    if callee is not None:
        # what is called is not known here - but where it is a function whose code has a direct entry, that
        _direct(e, op, callee, window, state, n_in, done)
    res = _taking(e, op, 'paal_call_kw_py' if op.kw else 'paal_call_py', window)
    ok = e.cont()
    b.jnz_nonnull(res, ok, e.raised(op.instr, state, taken=n_in))
    b.block(ok)
    b.store(res, e.meet, ty=Ty.L)
    b.jmp(done)
    b.block(done)
    return _result(e, op, state, n_in, b.sr_steal(b.load(e.meet, ty=Ty.L)), lent=False)


@lowers(CallKnown)
def _call_known(e: Emitter, op: CallKnown) -> MirValue | None:
    # As the built-in tier's known call (docs/54, docs/55), less what the graph knows: the callable a function, its
    # code the plan's, the self slot as the plan expects - then the frame pushed through the pinned code state
    # (paal_call_known); the code right but arguments short of the parameters, or the self slot the other way - the
    # runtime binds (paal_call_known_defaults); anything else is the general call. All three take the window.
    b = e.b
    state, n_in, window = _window(e, op)
    callee = e.obj(op.args[0])
    e.call_out(op.instr, state)
    general = e.cont(cold=True)
    done = e.cont()
    if not op.is_function:
        is_function = e.cont()
        b.jnz(b.cmp('ceql', _type(e, callee), _OBJ.function_type_addr, ty=Ty.W), is_function, general)
        b.block(is_function)
    code = b.load(b.add(callee, _OBJ.function_code_offset), ty=Ty.L)
    right_code = b.cmp('ceql', code, op.code_addr, ty=Ty.W)
    # (label, cold, helper, with the code state)
    arms: list[tuple[str, bool, str, bool]] = []
    if op.exact:
        known = e.cont()
        if op.self_known:
            b.jnz(right_code, known, general)
        else:
            is_code = e.cont()
            binds = e.cont(cold=True)
            b.jnz(right_code, is_code, general)
            b.block(is_code)
            # (a NULL stack reference is the null bits, not zero: docs/54)
            no_self = b.cmp('ceql', e.val(op.args[1]), b.sr_null(), ty=Ty.W)
            b.jnz(b.cmp('ceqw', no_self, 0 if op.has_self else 1, ty=Ty.W), known, binds)
            arms.append((binds, True, 'paal_call_known_defaults', True))
        arms.insert(0, (known, False, 'paal_call_known', True))
    else:
        binds = e.cont()
        b.jnz(right_code, binds, general)
        arms.append((binds, False, 'paal_call_known_defaults', True))
    arms.append((general, True, 'paal_call_py', False))
    for label, cold, helper, pinned in arms:
        b.block(label, cold=cold)
        if helper == 'paal_call_known' and e.direct_entries:
            _direct(e, op, callee, window, state, n_in, done)
        more = [(Ty.L, b.copy(op.state_addr))] if pinned else []
        res = _taking(e, op, helper, window, *more)
        ok = e.cont(cold=cold)
        b.jnz_nonnull(res, ok, e.raised(op.instr, state, taken=n_in))
        b.block(ok, cold=cold)
        b.store(res, e.meet, ty=Ty.L)
        b.jmp(done)
    b.block(done)
    return _result(e, op, state, n_in, b.sr_steal(b.load(e.meet, ty=Ty.L)), lent=False)


def _direct(
        e: Emitter,
        op: Call,
        callee: MirValue,
        window: Temp,
        state: FrameState,
        n_in: int,
        done: str,
) -> None:
    """
    The callee's direct entry, tried first (lowering.entries, docs/80): the arguments are exactly the parameters
    here, and the callee - if it has such an entry - makes its own frame from the window. What is asked at the
    call: that the code has an entry (one load of its state); that the eval breaker is what it was when this frame
    was entered - nothing pending, and the instrumentation version not moved, which is what lets a frame entered
    natively enter its callee natively; that the function is called by pushing its frame (its vectorcall is the one
    every function is made with, or the one this runtime gives it: PyFunction_SetVectorcall is honoured). Any "no",
    or the entry answering that it did not make the call, and the block goes on to the runtime's call.

    At a site that has settled on one function (CallKnown) the code's state is a constant, and the callable has
    been found to be a function running that code. At any other (Call) the callable is asked whether it is a
    function at all, its code's state is found through the code (as the runtime finds it: paal_rt_find_code_state,
    the loads plain - lowering.entries on why), and the arguments are counted against the parameters - with the
    self slot, filled or not as it is found.
    """

    b = e.b
    lay = layout()
    today = e.cont()

    def must(flag: MirValue) -> None:
        on = e.cont()
        b.jnz(flag, on, today)
        b.block(on)

    if isinstance(op, CallKnown):
        entry = b.load(b.copy(op.state_addr + lay.code_state_direct_offset), ty=Ty.L)
        must(b.cmp('cnel', entry, 0, ty=Ty.W))
        # (the arguments: after the callable and the self slot, or from the self slot where it holds a self)
        arguments = b.add(window, 8 if op.has_self else 16)
    else:
        must(b.cmp('ceql', _type(e, callee), _OBJ.function_type_addr, ty=Ty.W))
        extra = b.load(b.add(b.load(b.add(callee, _OBJ.function_code_offset), ty=Ty.L), lay.code_extra_offset))
        must(b.cmp('cnel', extra, 0, ty=Ty.W))  # (a word of its own: a branch on the pointer tests its lower half)
        must(b.cmp('csgtl', b.load(b.add(extra, lay.code_extra_size_offset)), lay.code_extra_index, ty=Ty.W))
        code_state = b.load(b.add(extra, lay.code_extra_entries_offset + lay.code_extra_index * 8))
        must(b.cmp('cnel', code_state, 0, ty=Ty.W))
        entry = b.load(b.add(code_state, lay.code_state_direct_offset), ty=Ty.L)
        must(b.cmp('cnel', entry, 0, ty=Ty.W))
        has_self = b.cmp('cnel', b.load(b.add(window, 8), ty=Ty.L), b.sr_null(), ty=Ty.L)
        exact = b.load(b.add(code_state, lay.code_state_exact_args_offset), ty=Ty.L, op='loadsw')
        must(b.cmp('ceql', exact, b.add(has_self, op.instr.oparg), ty=Ty.W))
        arguments = b.sub(b.add(window, 16), b.mul(has_self, 8))
    breaker = b.load(b.add(e.tstate, lay.tstate_eval_breaker_offset), ty=Ty.L)
    must(b.cmp('ceql', breaker, e.entry_breaker, ty=Ty.W))
    vectorcall = b.load(b.add(callee, lay.function_vectorcall_offset), ty=Ty.L)
    call, given = e.cont(), e.cont()
    b.jnz(b.cmp('ceql', vectorcall, lay.function_default_vectorcall_addr, ty=Ty.W), call, given)
    b.block(given)
    b.jnz(b.cmp('ceql', vectorcall, lay.function_paal_vectorcall_addr, ty=Ty.W), call, today)
    b.block(call)
    res = check.not_none(b.call(
        entry,
        [(Ty.L, e.tstate), (Ty.L, e.frame), (Ty.L, window), (Ty.L, arguments), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    must(b.cmp('cnel', res, NOT_TAKEN, ty=Ty.W))
    made = e.cont()
    b.jnz_nonnull(res, made, e.raised(op.instr, state, taken=n_in))
    b.block(made)
    b.store(res, e.meet, ty=Ty.L)
    b.jmp(done)
    b.block(today)


def _c_stack_ok(e: Emitter, otherwise: str) -> None:
    # _Py_ReachedRecursionLimit, as CPython's CALL_BUILTIN_O and its like ask before a C function that takes its
    # arguments in registers: the scratch is on this frame's C stack, which grows down - at or below the soft limit
    # the call goes the way that raises the RecursionError
    b = e.b
    limit = b.load(b.add(e.tstate, _OBJ.tstate_c_stack_soft_limit_offset), ty=Ty.L)
    ok = e.cont()
    b.jnz(b.cmp('culel', e.scratch, limit, ty=Ty.W), otherwise, ok)
    b.block(ok)


def _c_convention(
        e: Emitter,
        flags: int,
        meth: MirValue,
        cself: MirValue,
        args: list[MirValue],
        otherwise: str,
) -> MirValue:
    """The call of a C function whose PyMethodDef has exactly `flags`, one of the four conventions."""

    b = e.b
    if flags in (_OBJ.meth_fastcall, _OBJ.meth_fastcall | _OBJ.meth_keywords):
        for k, a in enumerate(args):
            b.store(a, b.add(e.scratch, 8 * k), ty=Ty.L)
        cargs: list[tuple[Ty, MirValue]] = [(Ty.L, cself), (Ty.L, e.scratch), (Ty.L, MirConst(len(args)))]
        if flags != _OBJ.meth_fastcall:
            cargs.append((Ty.L, MirConst(0)))  # no keyword names
        return check.not_none(b.call(meth, cargs, ty=Ty.L))
    _c_stack_ok(e, otherwise)
    if flags == _OBJ.meth_o:
        return check.not_none(b.call(meth, [(Ty.L, cself), (Ty.L, args[0])], ty=Ty.L))
    check.state(flags == _OBJ.meth_noargs)
    return check.not_none(b.call(meth, [(Ty.L, cself), (Ty.L, MirConst(0))], ty=Ty.L))


@lowers(CallC)
def _call_c(e: Emitter, op: CallC) -> MirValue | None:
    # CPython's CALL_BUILTIN_O / _FAST / _FAST_WITH_KEYWORDS and CALL_METHOD_DESCRIPTOR_O / _NOARGS / _FAST /
    # _FAST_WITH_KEYWORDS (docs/54). With a `target` the function, its convention and its self are the graph's and
    # there is one call. Without, they are read at the call, guard for guard: the callable's type - a method
    # descriptor with a receiver below it of exactly the descriptor's type, or a builtin function with nothing
    # below it - then its PyMethodDef's flags, which pick the convention. What the guards refuse is the callable's
    # vectorcall. The arguments are lent either way, and the result or NULL meets in one place.
    b = e.b
    state, n_in, window = _window(e, op)
    nargs = op.instr.oparg
    e.call_out(op.instr, state)
    args = [e.obj(a) for a in op.args[2:]]
    vectorcall = e.cont(cold=True)
    done = e.cont()
    target = op.target
    if target is not None:
        cself = e.obj(op.args[1]) if target.self_addr is None else MirConst(target.self_addr)
        res = _c_convention(e, target.flags, e.fn(target.meth), cself, args, vectorcall)
        b.store(res, e.meet, ty=Ty.L)
        b.jmp(done)
    else:
        callee = e.obj(op.args[0])
        tp = _type(e, callee)
        below = e.val(op.args[1])
        ml_home, self_home = b.add(e.scratch, 64), b.add(e.scratch, 72)
        dispatch = e.cont()
        if op.method:
            is_descr, not_descr, has_self, right_type = e.cont(), e.cont(), e.cont(), e.cont()
            b.jnz(b.cmp('ceql', tp, _OBJ.method_descr_type_addr, ty=Ty.W), is_descr, not_descr)
            b.block(is_descr)
            b.jnz(b.cmp('ceql', below, b.sr_null(), ty=Ty.W), vectorcall, has_self)
            b.block(has_self)
            receiver = e.obj(op.args[1])
            wanted = b.load(b.add(callee, _OBJ.method_descr_type_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', _type(e, receiver), wanted, ty=Ty.W), right_type, vectorcall)
            b.block(right_type)
            b.store(b.load(b.add(callee, _OBJ.method_descr_method_offset), ty=Ty.L), ml_home, ty=Ty.L)
            b.store(receiver, self_home, ty=Ty.L)
            b.jmp(dispatch)
            b.block(not_descr)
        # a builtin function, or a bound builtin method, with nothing below it: its own self
        is_builtin = e.cont()
        b.jnz(b.cmp('ceql', tp, _OBJ.builtin_function_type_addr, ty=Ty.W), is_builtin, vectorcall)
        b.block(is_builtin)
        nothing_below = e.cont()
        b.jnz(b.cmp('ceql', below, b.sr_null(), ty=Ty.W), nothing_below, vectorcall)
        b.block(nothing_below)
        b.store(b.load(b.add(callee, _OBJ.cfunction_ml_offset), ty=Ty.L), ml_home, ty=Ty.L)
        b.store(b.load(b.add(callee, _OBJ.cfunction_self_offset), ty=Ty.L), self_home, ty=Ty.L)
        b.jmp(dispatch)

        b.block(dispatch)
        ml = b.load(ml_home, ty=Ty.L)
        cself = b.load(self_home, ty=Ty.L)
        flags = b.load_u32(b.add(ml, _OBJ.methoddef_flags_offset))
        meth = b.load(b.add(ml, _OBJ.methoddef_meth_offset), ty=Ty.L)
        conventions = [_OBJ.meth_fastcall, _OBJ.meth_fastcall | _OBJ.meth_keywords]
        if nargs == 1:
            conventions.append(_OBJ.meth_o)
        elif nargs == 0:
            conventions.append(_OBJ.meth_noargs)
        for at, convention in enumerate(conventions):
            this = e.cont()
            other = e.cont() if at + 1 < len(conventions) else vectorcall
            b.jnz(b.cmp('ceql', flags, convention, ty=Ty.W), this, other)
            b.block(this)
            res = _c_convention(e, convention, meth, cself, args, vectorcall)
            b.store(res, e.meet, ty=Ty.L)
            b.jmp(done)
            if other is not vectorcall:
                b.block(other)

    b.block(vectorcall, cold=True)
    b.store(_lending(e, op, window), e.meet, ty=Ty.L)
    b.jmp(done)

    b.block(done)
    res = b.load(e.meet, ty=Ty.L)
    ok = e.cont()
    b.jnz_nonnull(res, ok, e.raised(op.instr, state))
    b.block(ok)
    return _result(e, op, state, n_in, b.sr_steal(res), lent=True)


# len(x) of exactly one of these: its length is a field of it, as the type's own sq_length / mp_length reads it
_SIZED = (
    (_OBJ.list_type_addr, _OBJ.var_size_offset),
    (_OBJ.tuple_type_addr, _OBJ.var_size_offset),
    (_OBJ.unicode_type_addr, _OBJ.unicode_length_offset),
    (_OBJ.dict_type_addr, _OBJ.dict_used_offset),
    (_OBJ.bytes_type_addr, _OBJ.var_size_offset),
    (_OBJ.bytearray_type_addr, _OBJ.var_size_offset),
)


@lowers(CallBuiltin)
def _call_builtin(e: Emitter, op: CallBuiltin) -> MirValue | None:
    # CPython's CALL_LEN, and the builtin classes and objects whose call is one step in C (docs/50, docs/55): the
    # callable the very builtin the plan names and nothing below it (object.__init__: its self below it), then the
    # step. The window is lent throughout; an error leaves it the frame's. The results - stack references - meet in
    # one place, the vectorcall's too, which is what a miss is.
    b = e.b
    state, n_in, window = _window(e, op)
    e.call_out(op.instr, state)
    callee = e.obj(op.args[0])
    miss = e.cont(cold=True)
    done = e.cont()
    error = e.raised(op.instr, state)
    if not op.sure:
        same, as_planned = e.cont(), e.cont()
        # (a weakref called: an instance of exactly weakref.ref - a subclass could define __call__)
        is_it = _type(e, callee) if op.kind == 'weakref_call' else callee
        b.jnz(b.cmp('ceql', is_it, op.func_addr, ty=Ty.W), same, miss)
        b.block(same)
        nothing_below = b.cmp('ceql', e.val(op.args[1]), b.sr_null(), ty=Ty.W)
        if op.kind == 'object_init':
            b.jnz(nothing_below, miss, as_planned)
        else:
            b.jnz(nothing_below, as_planned, miss)
        b.block(as_planned)

    ref: MirValue
    if op.kind == 'len':
        arg = e.obj(op.args[2])
        tp = _type(e, arg)
        counted = e.cont()
        for type_addr, offset in _SIZED:
            hit, other = e.cont(), e.cont()
            b.jnz(b.cmp('ceql', tp, type_addr, ty=Ty.W), hit, other)
            b.block(hit)
            b.store(b.load(b.add(arg, offset), ty=Ty.L), e.scratch, ty=Ty.L)
            b.jmp(counted)
            b.block(other)
        # anything else: its own length, which may run a __len__
        size = check.not_none(b.call(e.helper('PyObject_Size'), [(Ty.L, arg)], ty=Ty.L))
        sized = e.cont()
        b.jnz(b.cmp('csltl', size, 0, ty=Ty.W), error, sized)
        b.block(sized)
        b.store(size, e.scratch, ty=Ty.L)
        b.jmp(counted)
        b.block(counted)
        boxed = check.not_none(b.call(
            e.helper('PyLong_FromSsize_t'), [(Ty.L, b.load(e.scratch, ty=Ty.L))], ty=Ty.L))
        made = e.cont()
        b.jnz_nonnull(boxed, made, error)
        b.block(made)
        ref = b.sr_steal(boxed)
    elif op.kind == 'bool1':
        # bool(x): PyObject_IsTrue, as bool's own constructor decides it (it may run a __bool__ or a __len__)
        truth = check.not_none(b.call(e.helper('PyObject_IsTrue'), [(Ty.L, e.obj(op.args[2]))], ty=Ty.W))
        decided = e.cont()
        b.jnz(b.cmp('csltw', truth, 0, ty=Ty.W), error, decided)
        b.block(decided)
        ref = e.bool_ref(truth)
    elif op.kind == 'weakref_new':
        # weakref.ref(x): what the class's __new__ does with one argument, its TypeError for an object that cannot
        # be referenced included
        made_ref = check.not_none(b.call(
            e.helper('PyWeakref_NewRef'), [(Ty.L, e.obj(op.args[2])), (Ty.L, MirConst(0))], ty=Ty.L))
        got = e.cont()
        b.jnz_nonnull(made_ref, got, error)
        b.block(got)
        ref = b.sr_steal(made_ref)
    elif op.kind == 'weakref_call':
        # r(): the referent or None (PyWeakref_GetRef: C, nothing runs)
        ref = b.sr_steal(check.not_none(b.call(e.helper('paal_weakref_call'), [(Ty.L, callee)], ty=Ty.L)))
    else:
        # object.__init__(self) with no arguments: it accepts and does nothing
        check.state(op.kind == 'object_init')
        ref = e.const(None)
    b.store(ref, e.meet, ty=Ty.L)
    b.jmp(done)

    if not op.sure:
        b.block(miss, cold=True)
        res = _lending(e, op, window)
        called = e.cont(cold=True)
        b.jnz_nonnull(res, called, error)
        b.block(called, cold=True)
        b.store(b.sr_steal(res), e.meet, ty=Ty.L)
        b.jmp(done)

    b.block(done)
    return _result(e, op, state, n_in, b.load(e.meet, ty=Ty.L), lent=True)


@lowers(CheckBreaker)
def _check_breaker(e: Emitter, op: CheckBreaker) -> MirValue | None:
    # What ends the interpreter's CALL (_CHECK_PERIODIC), and where a debugger arrives in a running frame (docs/41,
    # docs/72): one compare of the whole breaker word with the version this code was entered at. Where they differ
    # and it is the version that moved, the frame's code is instrumented now and the interpreter goes on, at the
    # next instruction. Otherwise something is pending - a signal's handler, the collector, a stop-the-world: it
    # runs here, with the frame in order as it stands after the call, and what it raises is raised at the CALL.
    b = e.b
    state = check.not_none(op.state)
    breaker = b.load(b.add(e.tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L)
    moved, pending, checked = e.cont(cold=True), e.cont(cold=True), e.cont(cold=True)
    cont = e.cont()
    leave = e.leave(state)
    b.jnz(b.cmp('cnel', breaker, e.entry_breaker, ty=Ty.W), moved, cont)
    b.block(moved, cold=True)
    version = b.and_(breaker, ~_OBJ.eval_events_mask)
    b.jnz(b.cmp('cnel', version, e.entry_breaker, ty=Ty.W), leave, pending)
    b.block(pending, cold=True)
    made = e.call_out_aside(op.instr, state)
    # 0: the pending work raised; 2: monitoring now wants this frame's events; 1: go on
    went = check.not_none(b.call(e.helper('paal_check_pending'), [(Ty.L, e.tstate)], ty=Ty.L))
    b.jnz_nonnull(went, checked, e.raised(op.instr, state))
    b.block(checked, cold=True)
    for form in made:
        b.sr_close(form)
    b.jnz(b.cmp('ceql', went, 2, ty=Ty.W), leave, cont)
    b.block(cont)
    return None
