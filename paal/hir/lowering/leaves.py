"""
The rule of `Leaf`: a bytecode instruction that is one call, from its recipe (paal.opinfo). The recipe's inputs are
the graph's values; its intrinsics are read one by one - an object borrowed, the helper called, an int made a flag,
a result taken as a reference of the code's own - and what it closes is left to the graph (`Release`).
"""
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


@lowers(Leaf)
def _leaf(e: Emitter, op: Leaf) -> MirValue | None:
    b = e.b
    instr = op.instr
    state = check.not_none(op.state)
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

    # What the stack owned of what it took is given up, CPython's way (docs/42): the slot emptied, then the
    # reference closed - the frame is in order, and stays so for whatever a finalizer does. Inside a spliced body
    # the callee frame holds its own duped copies of the inputs, which its teardown closes.
    if state.callee is None:
        for at, depth in op.gives_up:
            b.store(b.sr_null(), e.stack_slot(depth), ty=Ty.L)
            b.sr_close(e.val(op.args[at]))
        # what it took is no longer the frame's; what the recipe passes through stays where it is
        e.consumed(state, op.pops, popped=not op.observed)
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


@lowers(Compare)
def _compare(e: Emitter, op: Compare) -> MirValue | None:
    b = e.b
    instr = op.instr
    state = check.not_none(op.state)
    left, right = e.obj(op.args[0]), e.obj(op.args[1])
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
                e.helper('paal_close_slots'),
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
