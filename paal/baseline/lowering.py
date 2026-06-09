"""
Recipe -> MIR, in eager-localsplus mode (the dumb-but-correct default). The operand stack lives in frame->localsplus:
each instruction loads its inputs from fixed localsplus slots, runs its recipe, and stores its outputs back. The JIT
owns this plumbing (MIR loads/stores) and the control flow; it calls _rt shims for the _PyStackRef primitives and
indirect-calls runtime leaves through compile-time-constant addresses.

GC safety (PEP 703): before each Python-running leaf call (may_error) and at every instruction boundary we set
frame->stackpointer to the live operand depth, so the collector always sees exactly the live stackrefs in localsplus.
On the error exit we leave the inputs live (the failing call's sync set the top), so frame teardown closes them.
"""
import typing as ta

from .._utils import check
from ..mir import Function
from ..mir import FunctionBuilder
from ..mir import Ty
from ..mir.nodes import Const
from ..mir.nodes import Temp
from ..mir.nodes import Value
from ..opinfo.intrinsics import AsObjectBorrow
from ..opinfo.intrinsics import AsObjectSteal
from ..opinfo.intrinsics import Borrow
from ..opinfo.intrinsics import Close
from ..opinfo.intrinsics import Dup
from ..opinfo.intrinsics import Frame
from ..opinfo.intrinsics import Intrinsic
from ..opinfo.intrinsics import IsNull
from ..opinfo.intrinsics import LeafCall
from ..opinfo.intrinsics import LeafCallTable
from ..opinfo.intrinsics import LoadLocal
from ..opinfo.intrinsics import New
from ..opinfo.intrinsics import Oparg
from ..opinfo.intrinsics import OpargExpr
from ..opinfo.intrinsics import OpargHi
from ..opinfo.intrinsics import OpargLo
from ..opinfo.intrinsics import Operand
from ..opinfo.intrinsics import Ref
from ..opinfo.intrinsics import Steal
from ..opinfo.intrinsics import Tstate
from .frontend import DecodedCode
from .frontend import DecodedInstr


Env: ta.TypeAlias = dict[str, Value]


##


# stackref-primitive intrinsic type -> _rt shim key; each takes one 64-bit input and returns one (or void, for Close).
_SHIM_KEY: dict[type[Intrinsic], str] = {
    Borrow: 'paal_sr_borrow',
    Dup: 'paal_sr_dup',
    New: 'paal_sr_new',
    Steal: 'paal_sr_steal',
    AsObjectBorrow: 'paal_sr_as_object_borrow',
    AsObjectSteal: 'paal_sr_as_object_steal',
    IsNull: 'paal_sr_is_null',
    Close: 'paal_sr_close',
}

_ERROR_LABEL = 'error'


class _Lowering:
    def __init__(self, decoded: DecodedCode, *, nlocalsplus: int, helpers: dict[str, int], name: str) -> None:
        super().__init__()

        self._decoded = decoded
        self._nlp = nlocalsplus
        self._h = helpers
        self._b = FunctionBuilder(name, ret=Ty.L, params=[(Ty.L, 'tstate'), (Ty.L, 'frame'), (Ty.L, 'cs')])
        self._k = 0
        self._frame = self._b.param('frame')
        self._tstate = self._b.param('tstate')
        self._lp: Temp = Temp('lp')  # set in run()

    # helpers

    def _fnptr(self, addr: int) -> Temp:
        return self._b.copy(addr)

    def _slot_addr(self, index: int) -> Temp:
        return self._b.add(self._lp, index * 8)

    def _sync_sp(self, depth: int) -> None:
        self._b.call(self._h['paal_set_stacktop'], [(Ty.L, self._frame), (Ty.L, self._nlp + depth)], ty=None)

    def _new_cont(self) -> str:
        self._k += 1
        return f'k{self._k}'

    @staticmethod
    def _oparg(expr: OpargExpr, instr: DecodedInstr) -> int:
        if isinstance(expr, Oparg):
            return instr.oparg
        if isinstance(expr, OpargHi):
            return instr.oparg >> 4
        if isinstance(expr, OpargLo):
            return instr.oparg & 15
        raise TypeError(expr)

    def _operand(self, op: Operand, env: Env, instr: DecodedInstr) -> tuple[Ty, Value]:
        if isinstance(op, Ref):
            return (Ty.L, env[op.name])
        if isinstance(op, Frame):
            return (Ty.L, self._frame)
        if isinstance(op, Tstate):
            return (Ty.L, self._tstate)
        if isinstance(op, OpargExpr):
            return (Ty.W, Const(self._oparg(op, instr)))
        raise TypeError(op)

    # the work

    def run(self) -> Function:
        self._b.block('start')
        self._lp = self._b.call(self._h['paal_localsplus'], [(Ty.L, self._frame)], ty=Ty.L)  # type: ignore[assignment]

        for instr in self._decoded.instrs:
            self._instr(instr)

        self._b.block(_ERROR_LABEL)
        self._b.ret(0)
        return self._b.fn

    def _instr(self, instr: DecodedInstr) -> None:
        oi = instr.opinfo
        n_in = len(oi.inputs)
        base = self._nlp + instr.stack_depth - n_in  # localsplus index of the first input/output slot

        env: Env = {}
        for k, name in enumerate(oi.inputs):
            env[name] = self._b.load(self._slot_addr(base + k), ty=Ty.L)

        for intr in oi.recipe:
            self._intrinsic(intr, env, instr)

        if oi.terminator:
            self._sync_sp(instr.stack_depth - n_in)
            self._b.ret(env[oi.outputs[0]])
        else:
            for k, name in enumerate(oi.outputs):
                self._b.store(env[name], self._slot_addr(base + k), ty=Ty.L)
            self._sync_sp(instr.stack_depth - n_in + len(oi.outputs))

    def _intrinsic(self, intr: Intrinsic, env: Env, instr: DecodedInstr) -> None:
        if isinstance(intr, LoadLocal):
            env[intr.out] = self._b.load(self._slot_addr(self._oparg(intr.index, instr)), ty=Ty.L)
            return

        if type(intr) in _SHIM_KEY:
            inp: str = check.not_none(getattr(intr, 'ref', None) or getattr(intr, 'obj', None))
            rty = Ty.W if isinstance(intr, IsNull) else (None if isinstance(intr, Close) else Ty.L)
            res = self._b.call(self._fnptr(self._h[_SHIM_KEY[type(intr)]]), [(Ty.L, env[inp])], ty=rty)
            if res is not None:
                env[getattr(intr, 'out')] = res  # noqa: B009
            return

        if isinstance(intr, LeafCall):
            args = [self._operand(a, env, instr) for a in intr.args]
            if intr.may_error:
                self._sync_sp(instr.stack_depth)
            res = self._b.call(self._fnptr(self._h[intr.sym]), args, ty=Ty.L if intr.out else None)
            self._finish_leaf(intr.out, intr.may_error, res, env)
            return

        if isinstance(intr, LeafCallTable):
            slot = self._h[intr.table] + self._oparg(intr.index, instr) * 8
            fn = self._b.load(self._fnptr(slot), ty=Ty.L)
            args = [self._operand(a, env, instr) for a in intr.args]
            if intr.may_error:
                self._sync_sp(instr.stack_depth)
            res = self._b.call(fn, args, ty=Ty.L if intr.out else None)
            self._finish_leaf(intr.out, intr.may_error, res, env)
            return

        raise TypeError(intr)

    def _finish_leaf(self, out: str | None, may_error: bool, res: Temp | None, env: Env) -> None:
        if out is not None and res is not None:
            env[out] = res
        if may_error:
            cont = self._new_cont()
            self._b.jnz(check.not_none(res), cont, _ERROR_LABEL)
            self._b.block(cont)


def lower(decoded: DecodedCode, *, nlocalsplus: int, helpers: dict[str, int], name: str = 'jit') -> Function:
    return _Lowering(decoded, nlocalsplus=nlocalsplus, helpers=helpers, name=name).run()
