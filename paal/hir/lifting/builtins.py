"""
Instructions on objects of the builtin types, typed: a truth test answered by a size or a sign, a subscript of a
tuple, a list or a str by an int.

The operand's type is what the lifter knows of it - or what the profile has seen, held by a guard that leaves to the
interpreter. What is then read is where the type keeps it: nothing is called that could run Python, so these forms
stand in a body spliced into its caller as well as anywhere else (where an instruction left to the interpreter's own
helper stops the splice).
"""
from ... import _rt
from ...bytecode.decoding import DecodedInstr
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstInt
from ..ir.ops import GuardIs
from ..ir.ops import IntCompare
from ..ir.ops import Item
from ..ir.ops import Null
from ..ir.ops import Truth
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.values import Value
from .rules import Lifting
from .tracking import Entry


##


# the types whose truth is a word of the object's (ops.Truth), and those an int subscripts (ops.Item)
TRUTHS: frozenset[type] = frozenset({list, tuple, str, bytes, dict, int})
ITEMS: frozenset[type] = frozenset({tuple, list, str})

# BINARY_OP's oparg for `x[i]` (NB_SUBSCR)
SUBSCR = 26


class BuiltinRules:
    def __init__(self, lifting: Lifting) -> None:
        super().__init__()

        self._l = lifting

    def _exactly(self, v: Value, cls: type, state: FrameState) -> bool:
        """Hold `v` to being exactly a `cls` - by a guard, where it is not known to be. False: not here."""

        lf = self._l
        if lf.known_type(v) is cls:
            return True
        version = _rt.type_version(cls)
        if not version:
            return False
        lf.guard_type(v, cls, version, state)
        return True

    def truth(self, instr: DecodedInstr) -> bool:
        """TO_BOOL of a number, of None, or of an object whose type keeps its truth in a word."""

        lf = self._l
        st = lf.state
        top = st.stack[-1]
        v = top.value
        if v.rep is Rep.INT:
            st.stack[-1] = Entry(lf.emit(IntCompare(cond='ne', args=[v, lf.emit(ConstInt(value=0))])))
            return True
        if v.rep is not Rep.REF or top.local is not None:
            return False
        seen = lf.profile.operand_types(instr.offset)
        cls = lf.taken_for(top, seen[0] if seen else None)
        state = lf.frame_state(instr)
        flag: Value
        if cls is type(None):
            if not (isinstance(v, Const) and v.obj is None):
                lf.emit(GuardIs(args=[v], obj=None, state=state))
            flag = lf.emit(ConstBool(value=False))
        elif cls in TRUTHS and self._exactly(v, cls, state):
            flag = lf.emit(Truth(kind=cls, args=[v]))
        else:
            return False
        st.stack[-1] = Entry(flag)
        if top.owned:
            lf.release(instr, [v])
        return True

    def subscript(self, instr: DecodedInstr) -> bool:
        """BINARY_OP `[]` of a tuple, a list or a str by an int."""

        lf = self._l
        st = lf.state
        container, index = st.stack[-2], st.stack[-1]
        if container.value.rep is not Rep.REF or container.local is not None:
            return False
        seen = lf.profile.operand_types(instr.offset) or (None, None)
        kind = lf.taken_for(container, seen[0])
        if kind not in ITEMS or lf.taken_for(index, seen[1]) is not int:
            return False
        state = lf.frame_state(instr)
        if not self._exactly(container.value, kind, state):
            return False
        item = lf.emit(Item(
            kind=kind,
            args=[container.value, lf.int_of(index, state)],
            type=str if kind is str else None,
            state=state,
        ))
        del st.stack[-2:]
        st.stack.append(Entry(item, owned=True))
        lf.release(instr, [e.value for e in (container, index) if e.owned and e.value.rep is Rep.REF])
        return True

    def classes_asked_about(self, instr: DecodedInstr) -> bool:
        """
        BUILD_TUPLE of constants that is, at once, `isinstance`'s second argument - `isinstance(x, (str, int))`,
        whose names are globals, so the tuple is made at every call. `isinstance` reads its items and lets it go:
        nothing else ever sees it, so nothing can tell one made now, once, from one made each time - and the
        tuple is a constant, of this code's own. (What the call can then keep of its answers: ops.IsInstance.)
        """

        lf = self._l
        st = lf.state
        n = instr.oparg
        call = lf.next_in_block(instr)
        if not n or call is None or call.opinfo.name != 'CALL' or call.oparg != 2 or len(st.stack) < n + 3:
            return False
        callee, nothing = st.stack[-(n + 3)].value, st.stack[-(n + 2)].value
        if not (isinstance(callee, Const) and callee.obj is isinstance and isinstance(nothing, Null)):
            return False
        items = st.stack[len(st.stack) - n:]
        if not all(isinstance(e.value, Const) for e in items):
            return False
        asked = tuple(e.value.obj for e in items)  # type: ignore[attr-defined]
        lf.pin(asked)
        del st.stack[len(st.stack) - n:]
        st.stack.append(Entry(lf.emit(Const(obj=asked, type=tuple))))
        return True
