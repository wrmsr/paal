"""
The rule of `Generic`: a bytecode instruction as it is, on the frame - this engine's own (docs/82).

What the lifter has no instruction of the graph for is still this code's to run. The frame is put in order first
(the operand stack in its slots, the locals in theirs), and the instruction then does to the frame what the
interpreter's does, read off its recipe (paal.opinfo): its inputs loaded from their slots, the recipe's steps made
one by one, its outputs stored where the interpreter leaves them. No cache and no plan - the plain form, the same
for every site of an instruction; what a site's history could make of it is the lifter's business, as an
instruction of the graph.

CPython's discipline throughout (docs/42): before a call that can fail, the stack pointer covers the inputs and the
instruction pointer names the instruction; a slot is emptied before what it held is given up; what is raised is
raised at the instruction, with the frame as it then stands.

Until docs/82 this was the built-in tier's lowering, embedded. Its plain forms are what is here, step for step;
its fast paths (a compare of two ints, a tuple unpacked in line, a property's getter spliced with a frame of its
own) are not, and where they mattered they are to come back as instructions of the graph.
"""
import typing as ta

from ...bytecode.decoding import DecodedInstr
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...opinfo import eval_size
from ...opinfo import slot_name
from ...opinfo import slot_size_expr
from ...opinfo.intrinsics import AsObjectBorrow
from ...opinfo.intrinsics import AsObjectSteal
from ...opinfo.intrinsics import BoolFromInt
from ...opinfo.intrinsics import Borrow
from ...opinfo.intrinsics import BuildContainer
from ...opinfo.intrinsics import CallFunctionEx
from ...opinfo.intrinsics import CheckLocalBound
from ...opinfo.intrinsics import Close
from ...opinfo.intrinsics import CompareOp
from ...opinfo.intrinsics import Dup
from ...opinfo.intrinsics import EndAsyncFor
from ...opinfo.intrinsics import EndSend
from ...opinfo.intrinsics import Frame
from ...opinfo.intrinsics import GetIter
from ...opinfo.intrinsics import Identity
from ...opinfo.intrinsics import Intrinsic
from ...opinfo.intrinsics import IsFalse
from ...opinfo.intrinsics import IsNone
from ...opinfo.intrinsics import IsNotNone
from ...opinfo.intrinsics import IsNull
from ...opinfo.intrinsics import IsTrue
from ...opinfo.intrinsics import LeafCall
from ...opinfo.intrinsics import LeafCallInt
from ...opinfo.intrinsics import LeafCallTable
from ...opinfo.intrinsics import LoadLocal
from ...opinfo.intrinsics import LoadSpecial
from ...opinfo.intrinsics import New
from ...opinfo.intrinsics import Null
from ...opinfo.intrinsics import Oparg
from ...opinfo.intrinsics import OpargExpr
from ...opinfo.intrinsics import OpargHi
from ...opinfo.intrinsics import OpargLo
from ...opinfo.intrinsics import Operand
from ...opinfo.intrinsics import PushExcInfo
from ...opinfo.intrinsics import Ref
from ...opinfo.intrinsics import SetFunctionAttribute
from ...opinfo.intrinsics import Steal
from ...opinfo.intrinsics import StoreLocal
from ...opinfo.intrinsics import SwapOp
from ...opinfo.intrinsics import Tstate
from ...opinfo.intrinsics import UnpackSequence
from ...opinfo.intrinsics import WithExceptStart
from ...opinfo.intrinsics import XClose
from ...utils import check
from ...utils import dataclasses as dc
from ..ir.ops import Generic
from ..ir.ops import LoadLocal as HirLoadLocal
from ..ir.optraits import NO_RELEASE_REF_OR_RANGE_OPS
from ..ir.reps import Rep
from ..ir.states import FrameState
from .assets import RuntimeAssets
from .callouts import CallOutCoordinator
from .excpads import ExceptionPads
from .frameaddr import FrameAddressing
from .framelessplan import FRAMELESS_SOFT_DEOPT
from .framesync import FrameSync
from .materializer import ValueMaterializer
from .mirstate import MirEmitter


##


_UNUSED = 'unused'

_OBJ = object_layout()

# the longest sequence unpacked in line where it is an exact tuple (a load and a count an item)
_UNPACK_IN_LINE = 8

# COMPARE_OP's operation (oparg >> 5) for `==` and for `!=`: Py_EQ, Py_NE
_EQUALITY = (2, 3)

# a stack reference's own operations, by the builder's name for each
_SR_OPS: ta.Mapping[type[Intrinsic], str] = frozendict({
    Borrow: 'sr_borrow',
    Dup: 'sr_dup',
    New: 'sr_new',
    Steal: 'sr_steal',
    AsObjectBorrow: 'sr_as_obj_borrow',
    AsObjectSteal: 'sr_as_obj_steal',
    IsNull: 'sr_is_null',
    IsFalse: 'sr_is_false',
    IsTrue: 'sr_is_true',
    IsNone: 'sr_is_none',
    IsNotNone: 'sr_is_not_none',
    Close: 'sr_close',
    XClose: 'sr_xclose',
})

# the steps of a recipe the slot-by-slot walk makes itself
_STEPS: tuple[type[Intrinsic], ...] = (
    *_SR_OPS,
    LoadLocal,
    Null,
    StoreLocal,
    CheckLocalBound,
    LeafCall,
    LeafCallTable,
    LeafCallInt,
    Identity,
    BoolFromInt,
)

# ... and the ones that mark an instruction with a shape of its own (a window of operands, a slot moved): each has
# its rule below
_SHAPES: tuple[type[Intrinsic], ...] = (
    BuildContainer,
    CompareOp,
    UnpackSequence,
    CallFunctionEx,
    PushExcInfo,
    SetFunctionAttribute,
    LoadSpecial,
    WithExceptStart,
    EndSend,
    EndAsyncFor,
    GetIter,
    SwapOp,
)


def supported(instr: DecodedInstr) -> bool:
    """Whether the instruction can be run as it is by this rule: every step of its recipe is one it reads."""

    recipe = instr.opinfo.recipe
    if any(isinstance(i, LeafCall) and i.sym == 'll_check_periodic' for i in recipe):
        return False  # (the back edge's check: a path of the graph's own)
    shapes = [i for i in recipe if isinstance(i, _SHAPES)]
    if shapes:
        return len(shapes) == 1
    return all(isinstance(i, _STEPS) for i in recipe)


def runs_a_call(instr: DecodedInstr) -> bool:
    """Whether what it runs is a call of Python's - where a debugger arrives, and the lifter asks after one."""

    return any(isinstance(i, (CallFunctionEx, WithExceptStart)) for i in instr.opinfo.recipe)


def _oparg(expr: OpargExpr, oparg: int) -> int:
    if isinstance(expr, Oparg):
        return oparg
    if isinstance(expr, OpargHi):
        return oparg >> 4
    if isinstance(expr, OpargLo):
        return oparg & 15
    raise TypeError(expr)


@dc.dataclass(frozen=True, slots=True)
class _At:
    """One instruction being run on the frame: where its operands are, and how it fails."""

    mir: MirEmitter = dc.field() | dc.field_options(repr_fn='short')
    assets: RuntimeAssets = dc.field() | dc.field_options(repr_fn='short')
    addr: FrameAddressing = dc.field() | dc.field_options(repr_fn='short')
    exc: ExceptionPads = dc.field() | dc.field_options(repr_fn='short')
    instr: DecodedInstr = dc.field() | dc.field_options(repr_fn='short')
    state: FrameState = dc.field() | dc.field_options(repr_fn='short')
    depth: int  # the operand stack's depth as the instruction finds it

    def slot(self, depth: int) -> MirValue:
        return self.addr.stack_slot(depth)

    def load(self, depth: int) -> MirValue:
        return self.mir.b.load(self.addr.stack_slot(depth), ty=Ty.L)

    def store(self, ref: MirValue, depth: int) -> None:
        self.mir.b.store(ref, self.addr.stack_slot(depth), ty=Ty.L)

    def may_fail(self, depth: int | None = None) -> None:
        """Before a call that can fail, or run anything: the stack `depth` deep is the frame's, at this instruction."""

        self.addr.set_sp(self.depth if depth is None else depth)
        self.mir.b.set_instr_ptr(self.instr.offset)

    def raised(self, depth: int | None = None) -> str:
        """Where to go when it raised with the stack `depth` deep (as the instruction found it, unless said)."""

        return self.exc.raised(self.instr, self.state, taken=0 if depth is None else self.depth - depth)

    def must(self, ok: MirValue, depth: int | None = None) -> None:
        """Go on where `ok` (a pointer, or a word) is not zero; raise otherwise."""

        cont = self.mir.cont()
        self.mir.b.jnz_nonnull(ok, cont, self.raised(depth))
        self.mir.b.block(cont)

    def close(self, depth: int, *, null_ok: bool = False) -> None:
        # the slot emptied, then what it held given up: it is usually still below the stack pointer, and what a
        # finalizer runs - a collection, most of all - looks at every slot there (docs/42)
        b = self.mir.b
        ref = self.load(depth)
        self.store(b.sr_null(), depth)
        if null_ok:
            b.sr_xclose(ref)
        else:
            b.sr_close(ref)


def generic_preserved_limit(instr: DecodedInstr, depth: int) -> int:
    """Number of bottom stack slots untouched (never closed or overwritten) by `lower_generic`."""

    oi = instr.opinfo
    base = depth - oi.pops(instr.oparg)
    shape = next((i for i in oi.recipe if isinstance(i, _SHAPES)), None)
    if shape is not None:
        return depth if isinstance(shape, WithExceptStart) else base
    if oi.name == 'LOAD_ATTR':
        return base

    closed_or_moved = {
        step.ref
        for step in oi.recipe
        if isinstance(step, (Close, XClose, StoreLocal))
    }
    preserved = 0
    for in_slot, out_slot in zip(oi.inputs, oi.outputs):
        if in_slot != out_slot:
            break
        in_name = slot_name(in_slot)
        if in_name != _UNUSED and in_name in closed_or_moved:
            break
        preserved += eval_size(slot_size_expr(in_slot), instr.oparg)

    return base + preserved


class GenericLowering:
    """Capability-injected lowering collaborator for `Generic` bytecode instructions."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            addr: FrameAddressing,
            mat: ValueMaterializer,
            frames: FrameSync,
            exc: ExceptionPads,
            callouts: CallOutCoordinator,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._addr = addr
        self._mat = mat
        self._frames = frames
        self._exc = exc
        self._callouts = callouts

    def _lower_generic(self, op: Generic) -> MirValue | None:
        instr = op.instr
        oi = instr.opinfo
        state = check.not_none(op.state)
        at = _At(self._mir, self._assets, self._addr, self._exc, instr, state, len(state.stack))
        shape = next((i for i in oi.recipe if isinstance(i, _SHAPES)), None)
        if shape is not None:
            _SHAPE_RULES[type(shape)](at, shape)
            return None

        if oi.name == 'LOAD_ATTR':
            if instr.oparg & 1:
                _load_method(at)
            else:
                _load_attr(at)

            return None

        env = _walk(at)
        if oi.control == 'branch':
            return env[oi.branch_flag]
        return None

    def emit_generic(self, op: Generic) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        addr = self._addr
        mat = self._mat
        frames = self._frames
        fl = self._callouts.frameless
        instr = op.instr
        oi = instr.opinfo
        state = check.not_none(op.state)
        if (
                fl is not None and
                oi.name == 'LOAD_ATTR' and
                (instr.oparg & 1) == 0 and
                state.callee is None
        ):
            b = mir.b
            base = len(state.stack) - 1
            owner_entry = state.stack[base]
            owner_val = owner_entry.value
            words = assets.site_words(25)
            name = mir.names[instr.oparg >> 1]
            res = check.not_none(b.call(
                assets.helper('ll_getattr_site_frameless'),
                [
                    (Ty.L, mir.obj(owner_val)),
                    (Ty.L, b.copy(id(name))),
                    (Ty.L, b.copy(words)),
                    (Ty.L, b.tid),
                ],
                ty=Ty.L,
            ))
            ok_ga, miss_ga, soft_ga, hard_ga = (
                mir.cont(),
                mir.cont(cold=True),
                mir.cont(cold=True),
                mir.cont(cold=True),
            )
            b.jnz(b.cmp('cugtl', res, 1, ty=Ty.W), ok_ga, miss_ga)
            b.block(miss_ga, cold=True)
            b.jnz_nonnull(res, soft_ga, hard_ga)
            b.block(soft_ga, cold=True)
            fl.emit_resume_exit(state, offset=instr.offset, next_offset=FRAMELESS_SOFT_DEOPT, is_leaf=True)
            b.block(hard_ga, cold=True)
            fl.emit_resume_exit(state, offset=instr.offset, is_leaf=True)
            b.block(ok_ga)
            res_sr = b.sr_steal(res)
            needs_close = (
                owner_entry.owned and
                not owner_entry.dup and
                owner_entry.local is None and
                owner_val.rep is Rep.REF and
                not (isinstance(owner_val, HirLoadLocal) and owner_val.index in fl.unboxed_arg_set) and
                type(owner_val) not in NO_RELEASE_REF_OR_RANGE_OPS
            )
            if needs_close:
                need_fin = check.not_none(b.call(
                    assets.helper('ll_close_sr_if_nofin'),
                    [(Ty.L, mir.val(owner_val)), (Ty.L, mir.tstate), (Ty.L, b.tid)],
                    ty=Ty.W,
                ))
                closed_ga, fin_ga = mir.cont(), mir.cont(cold=True)
                b.jnz(need_fin, fin_ga, closed_ga)
                b.block(fin_ga, cold=True)
                fl.emit_resume_exit(state, pending_drop=res_sr)
                b.block(closed_ga)
            b.store(res_sr, addr.stack_slot(base), ty=Ty.L)
            return None

        if state.callee is None:
            close_limit = generic_preserved_limit(instr, len(state.stack))
            mat.begin_virt_cache()
            try:
                objects = frames.flush(state) if state.pending else None
                frames.sync(state, objects, made_out=frames.call_out_made, close_limit=close_limit)
            finally:
                mat.end_virt_cache()
        else:
            frames.sync(state)

        mir.note(instr)
        flag = self._lower_generic(op)
        frames.forget_from(len(state.stack) - oi.pops(instr.oparg))

        if oi.control == 'next' and fl is None and state.callee is None and state.pending:
            b = mir.b
            fo_ok, fo_leave = mir.cont(), mir.cont(cold=True)
            frame_obj = b.load(b.add(mir.caller_frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
            b.jnz_nonnull(frame_obj, fo_leave, fo_ok)
            b.block(fo_leave, cold=True)
            frames.emit_leave_after_op(instr, state, oi.pops(instr.oparg), (), taken=True, generic_done=True)
            b.block(fo_ok)

        return flag


# the walk: inputs from their slots, the recipe's steps, outputs to theirs


def _walk(at: _At) -> dict[str, MirValue]:
    mir, addr, instr = at.mir, at.addr, at.instr
    b = mir.b
    oi = instr.opinfo
    n_in = oi.pops(instr.oparg)
    base = at.depth - n_in

    # A slot the recipe names `unused` is one the instruction neither reads nor writes: stepped over, like a window
    # (DICT_MERGE has two, and binding them by name once stored one over the other: docs/62).
    env: dict[str, MirValue] = {}
    input_slots: dict[str, int] = {}
    off = 0
    for slot in oi.inputs:
        size = eval_size(slot_size_expr(slot), instr.oparg)
        if size == 1 and slot_name(slot) != _UNUSED:
            name = slot_name(slot)
            if name in env:
                raise TypeError(f'{oi.name}: two inputs named {name!r}')
            env[name] = at.load(base + off)
            input_slots[name] = base + off

        off += size

    output_slots: dict[str, int] = {}
    off = 0
    for slot in oi.outputs:
        size = eval_size(slot_size_expr(slot), instr.oparg)
        if size == 1 and slot_name(slot) != _UNUSED:
            output_slots[slot_name(slot)] = base + off
        off += size

    for step in oi.recipe:
        if isinstance(step, (Close, XClose)) and (index := input_slots.get(step.ref)) is not None:
            # before an input is given up its slot takes the output that will live there, if that is made already -
            # as the interpreter stores its result first - or nothing
            made = next((env[o] for o, i in output_slots.items() if i == index and o in env), None)
            at.store(made if made is not None else b.sr_null(), index)

        _step(at, step, env)

    if oi.terminator:
        addr.set_sp(at.depth - n_in)
    else:
        for name, index in output_slots.items():
            at.store(env[name], index)
        addr.set_sp(at.depth - n_in + oi.pushes(instr.oparg))

    return env


def _step(at: _At, step: Intrinsic, env: dict[str, MirValue]) -> None:
    mir, assets, addr, instr = at.mir, at.assets, at.addr, at.instr
    b = mir.b

    def operand(o: Operand) -> tuple[Ty, MirValue]:
        if isinstance(o, Ref):
            return (Ty.L, env[o.name])
        if isinstance(o, Frame):
            return (Ty.L, mir.frame)
        if isinstance(o, Tstate):
            return (Ty.L, mir.tstate)
        if isinstance(o, OpargExpr):
            return (Ty.W, MirConst(_oparg(o, instr.oparg)))
        raise TypeError(o)

    if isinstance(step, LoadLocal):
        env[step.out] = b.load(addr.local_slot(_oparg(step.index, instr.oparg)), ty=Ty.L)

    elif isinstance(step, Null):
        env[step.out] = b.sr_null()

    elif isinstance(step, StoreLocal):
        b.store(env[step.ref], addr.local_slot(_oparg(step.index, instr.oparg)), ty=Ty.L)

    elif isinstance(step, CheckLocalBound):
        index = _oparg(step.index, instr.oparg)
        unbound, bound = mir.cont(cold=True), mir.cont()
        b.jnz(b.sr_is_null(b.load(addr.local_slot(index), ty=Ty.L)), unbound, bound)
        b.block(unbound, cold=True)
        at.may_fail()
        b.call(
            assets.helper('ll_unbound_local'),
            [(Ty.L, mir.tstate), (Ty.L, mir.frame), (Ty.W, MirConst(index))],
            ty=None,
        )
        b.jmp(at.raised())
        b.block(bound)

    elif type(step) in _SR_OPS:
        ref = env[check.not_none(getattr(step, 'ref', None) or getattr(step, 'obj', None))]
        res = getattr(b, _SR_OPS[type(step)])(ref)
        if res is not None:
            env[getattr(step, 'out')] = res  # noqa: B009

    elif isinstance(step, (LeafCall, LeafCallTable)):
        if isinstance(step, LeafCall):
            fn: MirValue = assets.helper(step.sym)
        else:
            fn = b.load(assets.fn(assets.address(step.table) + _oparg(step.index, instr.oparg) * 8), ty=Ty.L)

        args = [operand(a) for a in step.args]
        if step.may_error:
            at.may_fail()
        res = b.call(fn, args, ty=Ty.L if step.out else None)
        if step.out is not None and res is not None:
            env[step.out] = res
        if step.may_error:
            at.must(check.not_none(res))

    elif isinstance(step, LeafCallInt):
        # (a C int: negative is the error; 0 or 1 goes on to a BoolFromInt. What it took is given up by a later
        # step, where it did not fail)
        args = [operand(a) for a in step.args]
        if step.may_error:
            at.may_fail()
        code = check.not_none(b.call(assets.helper(step.sym), args, ty=Ty.W))
        env[step.out] = code
        if step.may_error:
            ok = mir.cont()
            b.jnz(b.cmp('csltw', code, 0, ty=Ty.W), at.raised(), ok)
            b.block(ok)

    elif isinstance(step, Identity):
        env[step.out] = b.cmp('ceql', env[step.left], env[step.right], ty=Ty.W)

    elif isinstance(step, BoolFromInt):
        flag = b.cmp('cnew', env[step.flag], 0, ty=Ty.W)
        if step.invert is not None and _oparg(step.invert, instr.oparg) & 1:
            flag = b.cmp('ceqw', flag, 0, ty=Ty.W)
        env[step.out] = mir.bool_ref(flag)

    else:
        raise TypeError(step)


# the instructions with shapes of their own


def _load_attr(at: _At) -> None:
    # Plain LOAD_ATTR with an 8-way single-word lock-free per-site cache (inline values & __slots__) plus a refill cap.
    mir, assets, addr, instr = at.mir, at.assets, at.addr, at.instr
    b = mir.b
    base = at.depth - 1
    owner = at.load(base)
    owner_obj = b.sr_as_obj_borrow(owner)
    at.may_fail()
    words = assets.site_words(25)
    res = check.not_none(b.call(
        assets.helper('ll_getattr_site'),
        [
            (Ty.L, mir.tstate),
            (Ty.L, mir.frame),
            (Ty.L, owner_obj),
            (Ty.W, MirConst(instr.oparg)),
            (Ty.L, b.copy(words)),
        ],
        ty=Ty.L,
    ))
    at.must(res)
    at.store(b.sr_steal(res), base)
    b.sr_close(owner)
    addr.set_sp(at.depth)


def _load_method(at: _At) -> None:
    # The method form of LOAD_ATTR (owner -- attr, self_or_null) via `ll_load_method_cached` (seqlock-cached
    # lookup over `ABSENT_KEY_CACHE` for inline-values & dict-less types, falling back to CPython's
    # `_Py_LoadAttr_StackRefSteal`). A plain method found on the type leaves (function, owner) - no bound method
    # made - and anything else (attr, NULL). It takes the owner, and writes self_or_null to the slot above it;
    # the stack pointer drops below the owner's slot first (the helper's own reference keeps it reachable meanwhile).
    mir, assets, addr, instr = at.mir, at.assets, at.addr, at.instr
    b = mir.b
    base = at.depth - 1
    owner = at.load(base)
    at.may_fail(base)
    name = mir.names[instr.oparg >> 1]
    attr = check.not_none(b.call(
        assets.helper('ll_load_method_cached'),
        [(Ty.L, mir.tstate), (Ty.L, owner), (Ty.L, MirConst(id(name))), (Ty.L, at.slot(base + 1))], ty=Ty.L))
    ok = mir.cont()
    b.jnz(b.cmp('cnel', attr, b.sr_null(), ty=Ty.W), ok, at.raised(base))
    b.block(ok)
    at.store(attr, base)
    addr.set_sp(at.depth + 1)


def _build(at: _At, shape: BuildContainer) -> None:
    # BUILD_LIST / TUPLE / SET / MAP / STRING / SLICE: the values are a window of the stack. The helper lends them to
    # the new container; then each is given up - which runs nothing, the container having its own reference to each
    # - and the container goes where the window began. Where it fails the values stay, for the frame's teardown.
    mir, assets, addr, instr = at.mir, at.assets, at.addr, at.instr
    b = mir.b
    n_in = instr.opinfo.pops(instr.oparg)
    base = at.depth - n_in
    at.may_fail()
    made = check.not_none(b.call(
        assets.helper(shape.shim), [(Ty.L, at.slot(base)), (Ty.W, MirConst(instr.oparg))], ty=Ty.L))
    at.must(made)
    res = b.sr_steal(made)
    for k in range(n_in):
        at.close(base + k)
    at.store(res, base)
    addr.set_sp(base + 1)


def _compare(at: _At, shape: CompareOp) -> None:
    # COMPARE_OP (left, right -- res): PyObject_RichCompare, and where the instruction says so (oparg & 16) its
    # result made a bool - the two calls CPython makes, in its order.
    mir, assets, addr, instr = at.mir, at.assets, at.addr, at.instr
    b = mir.b
    oparg = instr.oparg
    base = at.depth - 2
    left = b.sr_as_obj_borrow(at.load(base))
    right = b.sr_as_obj_borrow(at.load(base + 1))
    done = None
    if (oparg >> 5) in _EQUALITY:
        # CPython's own shortcut, as every tier of it has it (COMPARE_OP_STR): `==` or `!=` of two exact strs is
        # _PyUnicode_Equal - C, nothing run, nothing made (the bools are immortal), nothing that can fail - and
        # giving a str up runs nothing either. Anything else is the object protocol's, below.
        done = mir.cont()
        general = mir.cont(cold=True)
        one, both = mir.cont(), mir.cont()
        b.jnz(b.cmp('ceql', b.load(b.add(left, _OBJ.ob_type_offset), ty=Ty.L), _OBJ.unicode_type_addr, ty=Ty.W),
              one, general)
        b.block(one)
        b.jnz(b.cmp('ceql', b.load(b.add(right, _OBJ.ob_type_offset), ty=Ty.L), _OBJ.unicode_type_addr, ty=Ty.W),
              both, general)
        b.block(both)
        equal = check.not_none(b.call(assets.helper('_PyUnicode_Equal'), [(Ty.L, left), (Ty.L, right)], ty=Ty.W))
        at.close(base)
        at.close(base + 1)
        flag = b.cmp('cnew' if (oparg >> 5) == _EQUALITY[0] else 'ceqw', equal, 0, ty=Ty.W)
        at.store(mir.bool_ref(flag), base)
        addr.set_sp(base + 1)
        b.jmp(done)
        b.block(general, cold=True)

    at.may_fail()
    res_o = check.not_none(b.call(
        assets.helper('PyObject_RichCompare'), [(Ty.L, left), (Ty.L, right), (Ty.W, MirConst(oparg >> 5))], ty=Ty.L))
    at.must(res_o)
    at.close(base)
    at.close(base + 1)
    if oparg & 16:
        # (the operands are given up: nothing of the instruction's is on the stack while the truth is asked, and
        # the result object is given up before the answer is looked at)
        at.may_fail(base)
        truth = check.not_none(b.call(assets.helper('PyObject_IsTrue'), [(Ty.L, res_o)], ty=Ty.W))
        b.call(assets.helper('Py_DecRef'), [(Ty.L, res_o)], ty=None)
        ok = mir.cont()
        b.jnz(b.cmp('csltw', truth, 0, ty=Ty.W), at.raised(base), ok)
        b.block(ok)
        res = mir.bool_ref(b.cmp('cnew', truth, 0, ty=Ty.W))
    else:
        res = b.sr_steal(res_o)

    at.store(res, base)
    addr.set_sp(base + 1)
    if done is not None:
        b.jmp(done)
        b.block(done)


def _unpack(at: _At, shape: UnpackSequence) -> None:
    # UNPACK_SEQUENCE (seq -- v[oparg]): the sequence taken, and its items written by the helper into the window
    # that begins where it was - through a pointer one past the window's end, the first item on top.
    mir, assets, addr, instr = at.mir, at.assets, at.addr, at.instr
    b = mir.b
    oparg = instr.oparg
    base = at.depth - 1
    seq_ref = at.load(base)
    done = None
    if oparg <= _UNPACK_IN_LINE:
        # CPython's own two shortcuts, as every tier of it has them (UNPACK_SEQUENCE_TUPLE, _LIST): an exact tuple
        # of exactly oparg items - it cannot change, so a new reference to each, the first on top, and the tuple
        # given up (which runs nothing: each item has this reference) - and an exact list of as many, read under
        # its lock by the runtime. Anything else is the helper's.
        done = mir.cont()
        generic = mir.cont(cold=True)
        is_tuple, not_tuple, sized, is_list, listed = (mir.cont() for _ in range(5))
        seq = b.sr_as_obj_borrow(seq_ref)
        tp = b.load(b.add(seq, _OBJ.ob_type_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', tp, _OBJ.tuple_type_addr, ty=Ty.W), is_tuple, not_tuple)
        b.block(not_tuple)
        b.jnz(b.cmp('ceql', tp, _OBJ.list_type_addr, ty=Ty.W), is_list, generic)
        b.block(is_list)
        unpacked = check.not_none(b.call(
            assets.helper('ll_unpack_list_locked'),
            [(Ty.L, seq), (Ty.L, MirConst(oparg)), (Ty.L, at.slot(base))],
            ty=Ty.W,
        ))
        b.jnz(unpacked, listed, generic)
        b.block(listed)
        b.sr_close(seq_ref)
        addr.set_sp(base + oparg)
        b.jmp(done)
        b.block(is_tuple)
        size = b.load(b.add(seq, _OBJ.var_size_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', size, oparg, ty=Ty.W), sized, generic)
        b.block(sized)
        items = [
            b.sr_new(b.load(b.add(seq, _OBJ.tuple_items_offset + 8 * i), ty=Ty.L)) for i in range(oparg)]
        for i, ref in enumerate(items):
            at.store(ref, base + oparg - 1 - i)
        b.sr_close(seq_ref)
        addr.set_sp(base + oparg)
        b.jmp(done)
        b.block(generic, cold=True)

    seq_o = b.sr_as_obj_steal(seq_ref)
    at.may_fail(base)  # (taken: the window is not the frame's yet)
    res = check.not_none(b.call(
        assets.helper('ll_unpack_sequence'),
        [(Ty.L, mir.tstate), (Ty.L, seq_o), (Ty.W, MirConst(oparg)), (Ty.L, at.slot(base + oparg))], ty=Ty.W))
    ok = mir.cont(cold=done is not None)
    b.jnz(b.cmp('ceqw', res, 0, ty=Ty.W), at.raised(base), ok)
    b.block(ok, cold=done is not None)
    addr.set_sp(base + oparg)
    if done is not None:
        b.jmp(done)
        b.block(done)


def _call_function_ex(at: _At, shape: CallFunctionEx) -> None:
    # CALL_FUNCTION_EX: f(*args, **kwargs) over the four slots [func, null, callargs, kwargs] - kwargs a NULL where
    # the call has no `**`. The helper reads them in place and leaves them; then they are given up and the result
    # goes where func was. (The lifter asks after a debugger, as after any call.)
    mir, assets, addr = at.mir, at.assets, at.addr
    b = mir.b
    base = at.depth - 4
    at.may_fail()
    res_o = check.not_none(b.call(
        assets.helper('rt_call_function_ex'), [(Ty.L, mir.tstate), (Ty.L, mir.frame), (Ty.L, at.slot(base))], ty=Ty.L))
    at.must(res_o)
    res = b.sr_steal(res_o)
    at.close(base)
    at.close(base + 1, null_ok=True)
    at.close(base + 2)
    at.close(base + 3, null_ok=True)
    at.store(res, base)
    addr.set_sp(base + 1)


def _push_exc_info(at: _At, shape: PushExcInfo) -> None:
    # PUSH_EXC_INFO (exc -- prev_exc, new_exc): `exc` becomes the exception being handled; the one that was is
    # handed back and goes below it. Nothing fails.
    mir, assets, addr = at.mir, at.assets, at.addr
    b = mir.b
    base = at.depth - 1
    exc = at.load(base)
    prev = check.not_none(b.call(
        assets.helper('ll_push_exc_info'), [(Ty.L, mir.tstate), (Ty.L, b.sr_as_obj_borrow(exc))], ty=Ty.L))
    at.store(exc, base + 1)
    at.store(b.sr_steal(prev), base)
    addr.set_sp(at.depth + 1)


def _set_function_attribute(at: _At, shape: SetFunctionAttribute) -> None:
    # SET_FUNCTION_ATTRIBUTE (attr, func -- func): the attribute taken into the function, which moves down a slot
    mir, assets, addr, instr = at.mir, at.assets, at.addr, at.instr
    b = mir.b
    base = at.depth - 2
    attr = at.load(base)
    func = at.load(base + 1)
    b.call(
        assets.helper('ll_set_function_attribute'),
        [(Ty.L, b.sr_as_obj_borrow(func)), (Ty.W, MirConst(instr.oparg)), (Ty.L, b.sr_as_obj_steal(attr))], ty=None)
    at.store(func, base)
    addr.set_sp(at.depth - 1)


def _load_special(at: _At, shape: LoadSpecial) -> None:
    # LOAD_SPECIAL (self -- method, self_or_null): `with`'s __enter__ and __exit__. Self moves up a slot, a NULL
    # goes below it, and the helper finds the method in place.
    mir, assets, instr = at.mir, at.assets, at.instr
    b = mir.b
    base = at.depth - 1
    at.store(at.load(base), base + 1)
    at.store(b.sr_null(), base)
    at.may_fail(at.depth + 1)
    ok = check.not_none(b.call(
        assets.helper('ll_load_special'), [(Ty.L, mir.tstate), (Ty.L, at.slot(base)), (Ty.W, MirConst(instr.oparg))],
        ty=Ty.W))
    cont = mir.cont()
    b.jnz(b.cmp('csgtw', ok, 0, ty=Ty.W), cont, at.raised(at.depth + 1))
    b.block(cont)


def _with_except_start(at: _At, shape: WithExceptStart) -> None:
    # WITH_EXCEPT_START (exit_func, exit_self, lasti, prev, val -- ..., res): __exit__ called for the exception
    # being handled; the five stay, its result goes on top. (The lifter asks after a debugger: __exit__ is Python.)
    mir, assets, addr = at.mir, at.assets, at.addr
    b = mir.b
    at.may_fail()
    res_o = check.not_none(b.call(assets.helper('ll_with_except_start'), [(Ty.L, at.slot(at.depth - 5))], ty=Ty.L))
    at.must(res_o)
    at.store(b.sr_steal(res_o), at.depth)
    addr.set_sp(at.depth + 1)


def _end_send(at: _At, shape: EndSend) -> None:
    # END_SEND (receiver, index_or_null, value -- val): the value moves down over the receiver, which is given up
    receiver = at.load(at.depth - 3)
    at.store(at.load(at.depth - 1), at.depth - 3)
    at.addr.set_sp(at.depth - 2)
    at.mir.b.sr_close(receiver)


def _get_iter(at: _At, shape: GetIter) -> None:
    # GET_ITER(oparg) (iterable -- iter, index_or_null): 3.15 2-slot iterator (virtual tagged-int or heap iter + NULL)
    mir, assets, addr, instr = at.mir, at.assets, at.addr, at.instr
    b = mir.b
    base = at.depth - 1
    iterable = at.load(base)
    idx_slot = at.slot(base + 1)
    at.store(b.sr_null(), base)
    at.store(b.sr_null(), base + 1)
    at.may_fail(base)
    # Canonical bytecode emits GET_ITER_YIELD_FROM (1); CPython's quickener fixes it to 2 (NO_CHECK) or 3 (CORO_CHECK).
    yield_from = 0 if instr.oparg == 0 else (2 if (mir.code.co_flags & 0x180) else 3)
    res = check.not_none(b.call(
        assets.helper('ll_get_iter'),
        [(Ty.L, iterable), (Ty.L, idx_slot), (Ty.W, MirConst(yield_from))],
        ty=Ty.L,
    ))
    ok = mir.cont()
    b.jnz(b.cmp('cnel', res, _OBJ.stackref_error, ty=Ty.W), ok, at.raised(base))
    b.block(ok)
    at.store(res, base)
    addr.set_sp(base + 2)


def _end_async_for(at: _At, shape: EndAsyncFor) -> None:
    # END_ASYNC_FOR (awaitable, exc --): a StopAsyncIteration ends the loop, and both are given up; anything else is
    # raised again from here as it came (the helper sets it) - both still on the stack, and this frame not entered
    # in its traceback again, as the interpreter's unwinding from an instruction that did not itself raise.
    mir, assets, addr = at.mir, at.assets, at.addr
    b = mir.b
    exc = b.sr_as_obj_borrow(at.load(at.depth - 1))
    at.may_fail()
    ended = check.not_none(b.call(assets.helper('ll_end_async_for'), [(Ty.L, mir.tstate), (Ty.L, exc)], ty=Ty.W))
    done = mir.cont()
    b.jnz(ended, done, at.exc.raised(at.instr, at.state, traceback=False))
    b.block(done)
    at.close(at.depth - 1)
    at.close(at.depth - 2)
    addr.set_sp(at.depth - 2)


def _swap(at: _At, shape: SwapOp) -> None:
    # SWAP(oparg): the top slot and the one oparg deep change places; nothing else moves, nothing is counted
    oparg = at.instr.oparg
    top, low = at.depth - 1, at.depth - oparg
    a, b_ = at.load(low), at.load(top)
    at.store(b_, low)
    at.store(a, top)
    at.addr.set_sp(at.depth)


_SHAPE_RULES: ta.Mapping[type[Intrinsic], ta.Callable[[_At, ta.Any], None]] = frozendict({
    BuildContainer: _build,
    CompareOp: _compare,
    UnpackSequence: _unpack,
    CallFunctionEx: _call_function_ex,
    PushExcInfo: _push_exc_info,
    SetFunctionAttribute: _set_function_attribute,
    LoadSpecial: _load_special,
    WithExceptStart: _with_except_start,
    EndSend: _end_send,
    EndAsyncFor: _end_async_for,
    GetIter: _get_iter,
    SwapOp: _swap,
})
