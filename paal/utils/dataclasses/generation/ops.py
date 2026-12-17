"""Declarative codegen ops (`SetAttrOp`, `AddMethodOp`, `AddPropertyOp`, `AddClassOp`) and `OpRef`."""
import dataclasses as dc
import typing as ta

from ...abstract import Abstract
from ...check import check
from ...pygen import GlobalRef
from ..names import IDENT_PREFIX
from .globals import NO_RETURN_TYPE
from .globals import IfAttrPresent


T = ta.TypeVar('T')
RefT = ta.TypeVar('RefT', bound='Ref')


##


class _OpRef(ta.NamedTuple, ta.Generic[T]):
    name: str


@ta.final
class OpRef(_OpRef[T]):
    def __repr__(self) -> str:
        return f'OpRef(name={self.name!r})'

    def ident(self) -> str:
        return f'{IDENT_PREFIX}{self.name.replace(".", "__")}__'

    @classmethod
    def numbered(cls, limit: int) -> ta.Callable[[str, int], OpRef[T]]:
        z = max(1, len(str(max(0, limit - 1))))

        def inner(s: str, i: int) -> OpRef[T]:
            check.arg(i < limit)
            return OpRef(s.format(i=str(i).zfill(z)))

        return inner


Ref: ta.TypeAlias = OpRef[ta.Any] | GlobalRef


def add_ref(ref: RefT, refs: ta.MutableSet[Ref]) -> RefT:
    refs.add(ref)
    return ref


##


@dc.dataclass(frozen=True)
class Op(Abstract):
    pass


@dc.dataclass(frozen=True)
class SetAttrOp(Op):
    name: str
    value: Ref | ta.Any

    if_present: IfAttrPresent = dc.field(default='replace', kw_only=True)
    overwrite_error_suffix: str | None = dc.field(default=None, kw_only=True)


@dc.dataclass(frozen=True)
class AddMethodOp(Op):
    name: str
    lines: tuple[str, ...]
    refs: frozenset[Ref] = dc.field(default=frozenset())

    if_present: IfAttrPresent = dc.field(default='skip', kw_only=True)
    overwrite_error_suffix: str | None = dc.field(default=None, kw_only=True)
    annotation_fields: tuple[str, ...] | None = dc.field(default=None, kw_only=True)
    return_type: ta.Any = dc.field(default=NO_RETURN_TYPE, kw_only=True)
    preamble_lines: tuple[str, ...] = dc.field(default=(), kw_only=True)


@dc.dataclass(frozen=True)
class AddPropertyOp(Op):
    name: str
    get_lines: tuple[str, ...]
    set_lines: tuple[str, ...] | None = None
    del_lines: tuple[str, ...] | None = None
    refs: frozenset[Ref] = dc.field(default=frozenset())

    if_present: IfAttrPresent = dc.field(default='replace', kw_only=True)


@dc.dataclass(frozen=True)
class AddClassOp(Op):
    """Companion class generated inside the installer scope (typically in `post_slots` stage)."""

    name: str
    lines: tuple[str, ...]
    refs: frozenset[Ref] = dc.field(default=frozenset())

    if_present: IfAttrPresent = dc.field(default='replace', kw_only=True)
    finalize_hook: GlobalRef | None = dc.field(default=None, kw_only=True)
    finalize_extra_args: tuple[str, ...] = dc.field(default=(), kw_only=True)
    reassign_local_from_finalize: bool = dc.field(default=False, kw_only=True)


##


def get_op_refs(op: Op) -> frozenset[Ref]:
    if isinstance(op, SetAttrOp):
        if isinstance(v := op.value, (OpRef, GlobalRef)):
            return frozenset([v])
        return frozenset()

    if isinstance(op, (AddMethodOp, AddPropertyOp)):
        return op.refs

    if isinstance(op, AddClassOp):
        if op.finalize_hook is not None:
            return op.refs | frozenset([op.finalize_hook])
        return op.refs

    raise TypeError(op)
