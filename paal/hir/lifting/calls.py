"""
Calls the engine makes instructions of: a builtin called by its own name, whose answer is a load and a comparison -
`type(x)`, `isinstance(x, C)`. The callable is known to be the builtin: a constant on the stack, which is what a
global read of a definition leaves there behind its guard.
"""
from ...bytecode.decoding import DecodedInstr
from ..ir.ops import Const
from ..ir.ops import IsInstance
from ..ir.ops import Null
from ..ir.ops import TypeOf
from ..ir.reps import Rep
from .rules import Lifting
from .tracking import Entry


##


class CallRules:
    def __init__(self, lifting: Lifting) -> None:
        super().__init__()

        self._l = lifting

    def builtin(self, instr: DecodedInstr) -> bool:
        """CALL of `type` with one argument, of `isinstance` with two."""

        st = self._l.state
        nargs = instr.oparg
        if len(st.stack) < nargs + 2:
            return False
        callee, nothing = st.stack[-(nargs + 2)].value, st.stack[-(nargs + 1)].value
        if not isinstance(callee, Const) or not isinstance(nothing, Null):
            return False
        if any(e.value.rep is not Rep.REF or e.local is not None for e in st.stack[len(st.stack) - nargs:]):
            return False  # (a machine number has no object to ask: the call makes one)
        if callee.obj is type and nargs == 1:
            return self._type_of(instr)
        if callee.obj is isinstance and nargs == 2:
            return self._is_instance(instr)
        return False

    def _type_of(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        x = st.stack[-1]
        found = lf.emit(TypeOf(args=[x.value]))
        del st.stack[-3:]
        st.stack.append(Entry(found, owned=True))
        if x.owned:
            lf.release(instr, [x.value])
        return True

    def _is_instance(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        if lf.inline is not None:
            return False  # (it may run Python: not in a body with no frame)
        if lf.observed:
            # (its answer is a flag of this code's own, and its common way stores nothing: code that reads the
            # stack back from the frame after it would find neither - there it stays the call it is)
            return False
        lf.call_out()
        obj, cls = st.stack[-2], st.stack[-1]
        answer = lf.emit(IsInstance(args=[obj.value, cls.value], instr=instr, state=lf.frame_state(instr)))
        del st.stack[-4:]
        st.stack.append(Entry(answer))
        lf.release(instr, [e.value for e in (obj, cls) if e.owned])
        lf.ran_python(lf.after(instr))
        return True
