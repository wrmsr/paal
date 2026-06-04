import dataclasses as dc
import enum
import typing as ta


##


class ValueType(enum.Enum):
    PYOBJECT = 'pyobject'
    PYOBJECT_OR_UNBOUND = 'pyobject_or_unbound'
    BOOL = 'bool'
    NULL = 'null'
    UNBOUND = 'unbound'


class ParamKind(enum.Enum):
    STACK = 'stack'
    LOCAL = 'local'


@dc.dataclass(frozen=True)
class Value:
    id: int
    typ: ValueType
    hint: str


@dc.dataclass(frozen=True)
class ParamSlot:
    kind: ParamKind
    index: int


@dc.dataclass(frozen=True)
class HirOp:
    offset: int
    name: str
    result: Value | None = None
    args: tuple[Value, ...] = ()
    attrs: tuple[tuple[str, object], ...] = ()
    may_raise: bool = False

    def attr(self, name: str) -> object:
        for key, value in self.attrs:
            if key == name:
                return value
        msg = f'op {self.name} has no attr {name}'
        raise KeyError(msg)


@dc.dataclass(frozen=True)
class JumpTerm:
    target: int
    args: tuple[Value, ...]


@dc.dataclass(frozen=True)
class BranchTerm:
    cond: Value
    true_target: int
    true_args: tuple[Value, ...]
    false_target: int
    false_args: tuple[Value, ...]


@dc.dataclass(frozen=True)
class ReturnTerm:
    value: Value


@dc.dataclass(frozen=True)
class UnsupportedTerm:
    reason: str


HirTerm: ta.TypeAlias = JumpTerm | BranchTerm | ReturnTerm | UnsupportedTerm


@dc.dataclass(frozen=True)
class HirBlock:
    id: int
    name: str
    source_offset: int
    params: tuple[Value, ...]
    param_slots: tuple[ParamSlot, ...]
    ops: tuple[HirOp, ...]
    term: HirTerm


@dc.dataclass(frozen=True)
class HirFunction:
    name: str
    qualname: str
    arg_count: int
    local_names: tuple[str, ...]
    args: tuple[Value, ...]
    blocks: tuple[HirBlock, ...]
    start_block: int

    @property
    def block_by_offset(self) -> ta.Mapping[int, HirBlock]:
        return {block.source_offset: block for block in self.blocks}
