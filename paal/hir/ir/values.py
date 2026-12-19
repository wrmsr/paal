import typing as ta

from ...utils import dataclasses as dc
from .reps import Rep


##


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class Value:
    """
    An SSA value: defined once, by an instruction or a phi. Compared by identity. `type` is the Python type the value
    is known to have exactly, when it is known; `number` on a graph is assigned when the value is added to it.
    """

    rep: Rep | None = None  # None: an instruction that defines nothing (a store, a close)
    type: type | None = None
    number: int = dc.field(default=-1) | dc.field_options(unboxed='i32')

    @property
    def name(self) -> str:
        return f'v{self.number}'

    def operands(self) -> ta.Sequence[Value]:
        return ()

    def replace_operands(self, repl: ta.Mapping[Value, Value]) -> None:
        pass


@dc.dataclass(eq=False, kw_only=True, slots=True)
@dc.class_options(no_gc=True)
class Phi(Value):
    """A value chosen by the edge a block was entered through: `incoming[i]` for the block's i-th predecessor."""

    incoming: list[Value] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')

    def operands(self) -> ta.Sequence[Value]:
        return self.incoming

    def replace_operands(self, repl: ta.Mapping[Value, Value]) -> None:
        self.incoming = [repl.get(v, v) for v in self.incoming]
