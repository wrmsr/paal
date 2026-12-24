"""
Layer-3 lifting capability: `ValueCoercer` interface and `StandardValueCoercer` implementation.

Unboxes and widens numeric operands (`int_of`, `int_to_float`, `float_of`, `number_val`) and closes consumed
numeric objects (`release_number`).
"""
import abc

from ....utils.abstract import Abstract
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstFloat
from ...ir.ops import ConstInt
from ...ir.ops import IntToFloat
from ...ir.ops import UnboxFloat
from ...ir.ops import UnboxInt
from ...ir.ops import UnboxNumber
from ...ir.reps import Rep
from ...ir.states import FrameState
from ...ir.values import Value
from ..tracking import Entry
from .constants import _COMPACT_LIMIT
from .constants import _EXACT_FLOAT_INT
from .framemodel import FrameStateModel
from .graphemit import GraphEmitter


##


class ValueCoercer(Abstract):
    """Numeric unboxing, int->float widening, and number-object release helpers."""

    @abc.abstractmethod
    def int_of(self, entry: Entry, state: FrameState) -> Value:
        raise NotImplementedError

    @abc.abstractmethod
    def int_to_float(self, v: Value, *, exact: bool = False, state: FrameState | None = None) -> Value:
        raise NotImplementedError

    @abc.abstractmethod
    def float_of(
            self,
            entry: Entry,
            taken_for: type | None,
            state: FrameState,
            *,
            exact: bool = False,
    ) -> Value:
        raise NotImplementedError

    @abc.abstractmethod
    def number_val(
            self,
            entry: Entry,
            known: type | None,
            state: FrameState,
            *,
            exact: bool = False,
    ) -> Value:
        raise NotImplementedError

    @abc.abstractmethod
    def release_number(self, entry: Entry) -> None:
        raise NotImplementedError


class StandardValueCoercer(ValueCoercer):
    """Concrete Layer-3 `ValueCoercer` depending strictly downward on `GraphEmitter` and `FrameStateModel`."""

    def __init__(self, graph: GraphEmitter, frames: FrameStateModel) -> None:
        super().__init__()

        self._graph = graph
        self._frames = frames

    def int_of(self, entry: Entry, state: FrameState) -> Value:
        v = entry.value
        if v.rep is Rep.INT:
            return v
        st = self._frames.state
        twin = st.ints.get(v)
        if twin is not None:
            return twin

        if isinstance(v, Const) and type(v.obj) is int and -_COMPACT_LIMIT < v.obj < _COMPACT_LIMIT:
            twin = self._graph.emit_at(ConstInt(value=v.obj))
        else:
            twin = self._graph.emit_at(UnboxInt(args=[v], state=state))

        st.ints[v] = twin
        return twin

    def int_to_float(self, v: Value, *, exact: bool = False, state: FrameState | None = None) -> Value:
        if isinstance(v, ConstInt):
            if exact and abs(v.value) > _EXACT_FLOAT_INT:
                return self._graph.emit_at(IntToFloat(args=[v], exact=True, state=state))
            obj = float(v.value)
            self._graph.pin(obj)
            return self._graph.emit_at(ConstFloat(obj=obj))

        return self._graph.emit_at(IntToFloat(args=[v], exact=exact, state=state if exact else None))

    def float_of(
            self,
            entry: Entry,
            taken_for: type | None,
            state: FrameState,
            *,
            exact: bool = False,
    ) -> Value:
        v = entry.value
        if v.rep is Rep.FLOAT:
            return v
        if v.rep is Rep.INT:
            return self.int_to_float(v, exact=exact, state=state)

        st = self._frames.state
        twin = st.floats.get(v)
        if twin is not None:
            return twin

        if taken_for is int:
            if isinstance(v, Const) and type(v.obj) is int and (not exact or abs(v.obj) <= _EXACT_FLOAT_INT):
                try:
                    fobj = float(v.obj)
                except OverflowError:
                    pass
                else:
                    self._graph.pin(fobj)
                    return self._graph.emit_at(ConstFloat(obj=fobj))

            return self.int_to_float(self.int_of(entry, state), exact=exact, state=state)

        if isinstance(v, Const) and type(v.obj) is float:
            twin = self._graph.emit_at(ConstFloat(obj=v.obj))
        else:
            twin = self._graph.emit_at(UnboxFloat(args=[v], state=state))

        st.floats[v] = twin
        return twin

    def number_val(
            self,
            entry: Entry,
            known: type | None,
            state: FrameState,
            *,
            exact: bool = False,
    ) -> Value:
        v = entry.value
        if v.rep is Rep.FLOAT:
            return v
        if v.rep is Rep.INT:
            return self.int_to_float(v, exact=exact, state=state)

        st = self._frames.state
        if v in st.floats:
            return st.floats[v]
        if v in st.ints:
            return self.int_to_float(st.ints[v], exact=exact, state=state)
        if known is int:
            return self.float_of(entry, int, state, exact=exact)
        if known is float:
            return self.float_of(entry, float, state, exact=exact)

        if isinstance(v, Const):
            if type(v.obj) is float:
                twin: Value = self._graph.emit_at(ConstFloat(obj=v.obj))
                st.floats[v] = twin
                return twin

            if type(v.obj) is int and (not exact or abs(v.obj) <= _EXACT_FLOAT_INT):
                try:
                    fobj = float(v.obj)
                except OverflowError:
                    pass
                else:
                    self._graph.pin(fobj)
                    return self._graph.emit_at(ConstFloat(obj=fobj))

        return self._graph.emit_at(UnboxNumber(args=[v], state=state))

    def release_number(self, entry: Entry) -> None:
        if entry.owned and entry.value.rep is Rep.REF:
            self._graph.emit_at(Close(args=[entry.value]))
