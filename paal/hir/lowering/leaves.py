"""
The rule of `Leaf`: a bytecode instruction that is one call, from its recipe (paal.opinfo). The recipe's inputs are
the graph's values; its intrinsics are read one by one - an object borrowed, the helper called, an int made a flag,
a result taken as a reference of the code's own - and what it closes is left to the graph (`Release`).
"""
import types

from ... import _rt
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...opinfo.intrinsics import AsObjectBorrow
from ...opinfo.intrinsics import BoolFromInt
from ...opinfo.intrinsics import Close
from ...opinfo.intrinsics import Frame
from ...opinfo.intrinsics import Identity
from ...opinfo.intrinsics import LeafCall
from ...opinfo.intrinsics import LeafCallInt
from ...opinfo.intrinsics import LeafCallTable
from ...opinfo.intrinsics import New
from ...opinfo.intrinsics import Oparg
from ...opinfo.intrinsics import OpargExpr
from ...opinfo.intrinsics import OpargHi
from ...opinfo.intrinsics import OpargLo
from ...opinfo.intrinsics import Operand
from ...opinfo.intrinsics import Ref
from ...opinfo.intrinsics import Steal
from ...opinfo.intrinsics import Tstate
from ...opinfo.intrinsics import XClose
from ...utils import check
from ..ir.ops import Compare
from ..ir.ops import Leaf
from ..ir.ops import MakeContainer
from ..ir.reps import Rep
from ..ir.states import FrameState
from .rules import Emitter
from .rules import lowers


##


def _oparg(expr: OpargExpr, oparg: int) -> int:
    if isinstance(expr, Oparg):
        return oparg
    if isinstance(expr, OpargHi):
        return oparg >> 4
    if isinstance(expr, OpargLo):
        return oparg & 15
    raise TypeError(expr)


def _leaf_get_awaitable(e: Emitter, op: Leaf, state: FrameState) -> MirValue:
    b = e.b
    instr = op.instr
    arg_sr = e.val(op.args[0])
    arg_obj = e.obj(op.args[0])
    depth = op.gives_up[0][1]
    tp = b.load(b.add(arg_obj, _TYPE['ob_type_offset']), ty=Ty.L)
    is_coro, fast, slow, ok_s, done = e.cont(), e.cont(), e.cont(cold=True), e.cont(cold=True), e.cont()
    b.jnz(b.cmp('ceql', tp, _CORO_TYPE_ADDR, ty=Ty.W), is_coro, slow)
    b.block(is_coro)
    fstate = b.load(b.add(arg_obj, _GEN_FRAME_STATE_OFF), ty=Ty.W, op='loadub', atomic='relaxed')
    b.jnz(b.cmp('ceqw', fstate, _FRAME_CREATED, ty=Ty.W), fast, slow)
    b.block(fast)
    b.store(b.sr_null(), e.stack_slot(depth), ty=Ty.L)
    b.store(arg_sr, e.meet, ty=Ty.L)
    b.jmp(done)
    b.block(slow, cold=True)
    made = e.call_out_aside(instr, state)
    check.state(not made)
    res_o = check.not_none(b.call(
        e.helper('ll_get_awaitable'),
        [(Ty.L, arg_obj), (Ty.W, MirConst(instr.oparg))],
        ty=Ty.L,
    ))
    b.jnz_nonnull(res_o, ok_s, e.raised(instr, state))
    b.block(ok_s, cold=True)
    b.store(b.sr_null(), e.stack_slot(depth), ty=Ty.L)
    b.sr_close(arg_sr)
    b.store(b.sr_steal(res_o), e.meet, ty=Ty.L)
    b.jmp(done)
    b.block(done)
    e.consumed(state, op.pops, popped=True)
    return b.load(e.meet, ty=Ty.L)


def _leaf_get_iter(e: Emitter, op: Leaf, state: FrameState) -> MirValue:
    b = e.b
    instr = op.instr
    e.call_out(instr, state)
    error = e.raised(instr, state)
    res_o = check.not_none(b.call(e.helper('PyObject_GetIter'), [(Ty.L, e.obj(op.args[0]))], ty=Ty.L))
    ok = e.cont()
    b.jnz_nonnull(res_o, ok, error)
    b.block(ok)
    ref = b.sr_steal(res_o)
    if state.callee is None:
        for at, depth in op.gives_up:
            b.store(b.sr_null(), e.stack_slot(depth), ty=Ty.L)
            b.sr_close(e.val(op.args[at]))
        e.consumed(state, op.pops, popped=not op.observed)
        if e.frameless is None and state.pending:
            fo_ok, fo_leave = e.cont(), e.cont(cold=True)
            frame_obj = b.load(b.add(e.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
            b.jnz_nonnull(frame_obj, fo_leave, fo_ok)
            b.block(fo_leave, cold=True)
            e.emit_leave_after_op(instr, state, op.pops, (ref, b.sr_null()), taken=True)
            b.block(fo_ok)
        if op.observed:
            base = len(state.stack) - op.pops
            e.left(base, op, ref)
            b.store(b.sr_null(), e.stack_slot(base + 1), ty=Ty.L)
            e.set_sp(base + 2)
        return ref

    e.consumed(state, op.pops, popped=True)
    return ref


def _leaf_exec_recipe(e: Emitter, op: Leaf, state: FrameState) -> MirValue | None:
    b = e.b
    instr = op.instr
    env: dict[str, MirValue] = {name: e.val(arg) for name, arg in zip(op.names, op.args, strict=True)}
    objects: dict[str, MirValue] = {name: e.obj(arg) for name, arg in zip(op.names, op.args, strict=True)}
    e.call_out(instr, state)
    error = e.raised(instr, state)

    def operand(o: Operand) -> tuple[Ty, MirValue]:
        if isinstance(o, Ref):
            return (Ty.L, env[o.name])
        if isinstance(o, Frame):
            return (Ty.L, e.frame)
        if isinstance(o, Tstate):
            return (Ty.L, e.tstate)
        if isinstance(o, OpargExpr):
            return (Ty.W, MirConst(_oparg(o, instr.oparg)))
        raise TypeError(o)

    def called(res: MirValue | None, out: str | None, may_error: bool) -> None:
        if out is not None and res is not None:
            env[out] = res
        if may_error:
            ok = e.cont()
            b.jnz_nonnull(check.not_none(res), ok, error)
            b.block(ok)

    result: MirValue | None = None
    for intr in instr.opinfo.recipe:
        if isinstance(intr, AsObjectBorrow):
            env[intr.out] = objects[intr.ref]

        elif isinstance(intr, LeafCall):
            res = b.call(e.helper(intr.sym), [operand(a) for a in intr.args], ty=Ty.L if intr.out else None)
            called(res, intr.out, intr.may_error)

        elif isinstance(intr, LeafCallTable):
            fn = b.load(e.fn(e.address(intr.table) + _oparg(intr.index, instr.oparg) * 8), ty=Ty.L)
            res = b.call(fn, [operand(a) for a in intr.args], ty=Ty.L if intr.out else None)
            called(res, intr.out, intr.may_error)

        elif isinstance(intr, LeafCallInt):
            # (a C int: negative is the error; 0 or 1 goes on to a BoolFromInt)
            code = check.not_none(b.call(e.helper(intr.sym), [operand(a) for a in intr.args], ty=Ty.W))
            env[intr.out] = code
            if intr.may_error:
                ok = e.cont()
                b.jnz(b.cmp('csltw', code, 0, ty=Ty.W), error, ok)
                b.block(ok)

        elif isinstance(intr, Identity):
            env[intr.out] = b.cmp('ceql', env[intr.left], env[intr.right], ty=Ty.W)

        elif isinstance(intr, BoolFromInt):
            flag = b.cmp('cnew', env[intr.flag], 0, ty=Ty.W)
            if intr.invert is not None and _oparg(intr.invert, instr.oparg) & 1:
                flag = b.cmp('ceqw', flag, 0, ty=Ty.W)
            result = env[intr.out] = flag if op.rep is Rep.BOOL else e.bool_ref(flag)

        elif isinstance(intr, Steal):
            result = env[intr.out] = b.sr_steal(env[intr.obj])

        elif isinstance(intr, New):
            result = env[intr.out] = b.sr_new(env[intr.obj])

        elif isinstance(intr, (Close, XClose)):
            pass  # (the graph's: what the recipe closes is given up after the instruction)

        else:
            raise TypeError(intr)

    return result


@lowers(Leaf)
def _leaf(e: Emitter, op: Leaf) -> MirValue | None:
    b = e.b
    instr = op.instr
    state = check.not_none(op.state)

    if e.frameless is not None and instr.opinfo.name == 'TO_BOOL':
        truth = check.not_none(b.call(e.helper('ll_to_bool_frameless'), [(Ty.L, e.obj(op.args[0]))], ty=Ty.W))
        ok_tb = e.cont()
        b.jnz(b.cmp('csltw', truth, 0, ty=Ty.W), e.leave(state), ok_tb)
        b.block(ok_tb)
        if state.callee is None and op.gives_up:
            for at, _ in op.gives_up:
                need = check.not_none(b.call(
                    e.helper('ll_close_sr_if_nofin'),
                    [(Ty.L, e.val(op.args[at])), (Ty.L, e.tstate), (Ty.L, e.tid)],
                    ty=Ty.W,
                ))
                closed_tb = e.cont()
                b.jnz(need, e.leave(state), closed_tb)
                b.block(closed_tb)
        flag = b.cmp('cnew', truth, 0, ty=Ty.W)
        return flag if op.rep is Rep.BOOL else e.bool_ref(flag)

    # Fast inline path for `GET_AWAITABLE` on a freshly created coroutine (`PyCoro_CheckExact` && `gi_frame_state ==
    # FRAME_CREATED`): ownership transfers directly with zero call, zero refcount traffic, and zero frame sync.
    if (
        instr.opinfo.name == 'GET_AWAITABLE' and
        state.callee is None and
        not state.pending and
        not op.observed and
        len(op.args) == 1 and
        len(op.gives_up) == 1 and
        op.gives_up[0][0] == 0 and
        all(se.value.rep is Rep.REF for se in state.stack)
    ):
        return _leaf_get_awaitable(e, op, state)

    # 3.15 GET_ITER 0 (`_GET_ITER_TRAD` semantics): call PyObject_GetIter -> real iterator; 2nd slot is Null.
    if instr.opinfo.name == 'GET_ITER':
        return _leaf_get_iter(e, op, state)

    result = _leaf_exec_recipe(e, op, state)

    # What the stack owned of what it took is given up, CPython's way (docs/42): the slot emptied, then the
    # reference closed - the frame is in order, and stays so for whatever a finalizer does. Inside a spliced body
    # the callee frame holds its own duped copies of the inputs, which its teardown closes.
    if state.callee is None:
        for at, depth in op.gives_up:
            b.store(b.sr_null(), e.stack_slot(depth), ty=Ty.L)
            b.sr_close(e.val(op.args[at]))

        # what it took is no longer the frame's; what the recipe passes through stays where it is
        e.consumed(state, op.pops, popped=not op.observed)
        if e.frameless is None and state.pending:
            fo_ok, fo_leave = e.cont(), e.cont(cold=True)
            frame_obj = b.load(b.add(e.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
            b.jnz_nonnull(frame_obj, fo_leave, fo_ok)
            b.block(fo_leave, cold=True)
            if op.rep is None:
                res_forms: tuple[MirValue, ...] = ()
            elif op.rep is Rep.BOOL:
                res_forms = (e.bool_ref(check.not_none(result)),)
            else:
                res_forms = (check.not_none(result),)
            e.emit_leave_after_op(instr, state, op.pops, res_forms, taken=True)
            b.block(fo_ok)
        if op.rep is None:
            if op.observed:
                e.set_sp(len(state.stack) - op.pops)
            return None

        result = check.not_none(result)
        if op.observed:
            e.left(len(state.stack) - op.pops, op, result)
        return result

    e.consumed(state, op.pops, popped=True)
    if op.rep is None:
        return None
    return check.not_none(result)


_OBJ = object_layout()
_TYPE = _rt.get_type_layout()
_ENTRY = _rt.get_entry_layout()
_CORO_TYPE_ADDR: int = id(types.CoroutineType)
_GEN_FRAME_STATE_OFF: int = _ENTRY['gen_frame_state_offset']
_FRAME_CREATED: int = _ENTRY['frame_created']


def _compare_identity_const(
        e: Emitter,
        op: Compare,
        state: FrameState,
        left: MirValue,
        right: MirValue,
) -> MirValue:
    b = e.b
    instr = op.instr
    const_obj = right if op.identity_side == 1 else left
    other = left if op.identity_side == 1 else right
    eq_val = 1 if op.op == 2 else 0
    ne_val = 1 - eq_val
    is_fl = e.frameless is not None
    same_lbl, check_tp, diff_lbl, done = e.cont(), e.cont(), e.cont(), e.cont()
    slow = e.leave(state) if is_fl else e.cont(cold=True)
    b.jnz(b.cmp('ceql', other, const_obj, ty=Ty.W), same_lbl, check_tp)
    b.block(same_lbl)
    b.store(MirConst(eq_val), e.meet_w, ty=Ty.W)
    b.jmp(done)
    b.block(check_tp)
    tp = b.load(b.add(other, _TYPE['ob_type_offset']), ty=Ty.L)
    rc = b.load(b.add(tp, _OBJ.tp_richcompare_offset), ty=Ty.L)
    not_obj_rc = e.cont()
    b.jnz(b.cmp('ceql', rc, _OBJ.object_richcompare_addr, ty=Ty.W), diff_lbl, not_obj_rc)
    b.block(not_obj_rc)
    for prim_addr in (id(str), id(int), id(float), id(bool)):
        nxt = e.cont() if prim_addr != id(bool) else slow
        b.jnz(b.cmp('ceql', tp, prim_addr, ty=Ty.W), diff_lbl, nxt)
        if nxt is not slow:
            b.block(nxt)

    b.block(diff_lbl)
    b.store(MirConst(ne_val), e.meet_w, ty=Ty.W)
    b.jmp(done)
    if not is_fl:
        b.block(slow, cold=True)
        made = e.call_out_aside(instr, state)
        check.state(not made)
        res_o = check.not_none(b.call(
            e.helper('PyObject_RichCompare'),
            [(Ty.L, left), (Ty.L, right), (Ty.W, MirConst(op.op))],
            ty=Ty.L,
        ))
        ok_s = e.cont(cold=True)
        b.jnz_nonnull(res_o, ok_s, e.raised(instr, state))
        b.block(ok_s, cold=True)
        truth = check.not_none(b.call(e.helper('PyObject_IsTrue'), [(Ty.L, res_o)], ty=Ty.W))
        b.call(e.helper('Py_DecRef'), [(Ty.L, res_o)], ty=None)
        good_s = e.cont(cold=True)
        b.jnz(b.cmp('csltw', truth, 0, ty=Ty.W), e.raised(instr, state), good_s)
        b.block(good_s, cold=True)
        b.store(b.cmp('cnew', truth, 0, ty=Ty.W), e.meet_w, ty=Ty.W)
        b.jmp(done)

    b.block(done)
    if not is_fl:
        e.consumed(state, 2)
    return b.cmp('cnew', b.load(e.meet_w, ty=Ty.W), 0, ty=Ty.W)


@lowers(Compare)
def _compare(e: Emitter, op: Compare) -> MirValue | None:
    b = e.b
    instr = op.instr
    state = check.not_none(op.state)
    left, right = e.obj(op.args[0]), e.obj(op.args[1])
    if (
        op.identity_side in (0, 1) and
        op.as_bool and
        op.op in (2, 3) and
        op.rep is Rep.BOOL and
        not op.observed and
        state.callee is None
    ):
        return _compare_identity_const(e, op, state, left, right)

    e.call_out(instr, state)
    base = state.active_depth() - 2
    res_o = check.not_none(b.call(
        e.helper('PyObject_RichCompare'),
        [(Ty.L, left), (Ty.L, right), (Ty.W, MirConst(op.op))],
        ty=Ty.L,
    ))
    ok = e.cont()
    b.jnz_nonnull(res_o, ok, e.raised(instr, state))
    b.block(ok)
    if op.as_bool:
        if state.callee is None:
            for k in (0, 1):
                if op.gives_up[k]:
                    b.store(b.sr_null(), e.stack_slot(base + k), ty=Ty.L)
                    b.sr_close(e.val(op.args[k]))
            e.set_sp(base)
        else:
            b.call(
                e.helper('ll_close_slots'),
                [(Ty.L, e.stack_slot(base)), (Ty.L, MirConst(2))],
                ty=None,
            )
            e.set_sp(base)

        truth = check.not_none(b.call(e.helper('PyObject_IsTrue'), [(Ty.L, res_o)], ty=Ty.W))
        b.call(e.helper('Py_DecRef'), [(Ty.L, res_o)], ty=None)
        good = e.cont()
        b.jnz(b.cmp('csltw', truth, 0, ty=Ty.W), e.raised(instr, state, taken=2), good)
        b.block(good)
        flag = b.cmp('cnew', truth, 0, ty=Ty.W)
        out = flag if op.rep is Rep.BOOL else e.bool_ref(flag)
        e.consumed(state, 2, popped=False)
        if state.callee is None and op.observed:
            e.left(base, op, out)
        return out

    ref = b.sr_steal(res_o)
    if state.callee is None:
        for k in (0, 1):
            if op.gives_up[k]:
                b.store(b.sr_null(), e.stack_slot(base + k), ty=Ty.L)
                b.sr_close(e.val(op.args[k]))

        e.consumed(state, 2, popped=not op.observed)
        if op.observed:
            e.left(base, op, ref)
    else:
        e.consumed(state, 2, popped=True)

    return ref


@lowers(MakeContainer)
def _make_container(e: Emitter, op: MakeContainer) -> MirValue | None:
    b = e.b
    instr = op.instr
    state = check.not_none(op.state)
    n_in = len(op.args)
    e.call_out(instr, state)
    base = state.active_depth() - n_in
    made = check.not_none(b.call(
        e.helper(op.shim),
        [(Ty.L, e.stack_slot(base)), (Ty.W, MirConst(instr.oparg))],
        ty=Ty.L,
    ))
    ok = e.cont()
    b.jnz_nonnull(made, ok, e.raised(instr, state))
    b.block(ok)
    ref = b.sr_steal(made)
    if state.callee is None:
        for k, owned in enumerate(op.gives_up):
            if owned:
                b.store(b.sr_null(), e.stack_slot(base + k), ty=Ty.L)
                b.sr_close(e.val(op.args[k]))

        e.consumed(state, n_in, popped=not op.observed)
        if op.observed:
            e.left(base, op, ref)
    else:
        e.consumed(state, n_in, popped=True)

    return ref
