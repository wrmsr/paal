"""
Variable ownership, move-state, and lexical-region origin records for `x.llpy2.sema.check`.
"""
import typing as ta

from paal.utils import dataclasses as dc
from paal.utils.enum import Enum

from ..nodes import SAddrOf
from ..nodes import SDeref
from ..nodes import SExpr
from ..nodes import SField
from ..nodes import SIndex
from ..nodes import SMove
from ..nodes import SourceSpan
from ..nodes import SVar
from ..types import SType


##


class MoveKind(Enum):
    LIVE = 'live'
    MOVED = 'moved'
    MAYBE_MOVED = 'maybe_moved'


@dc.dataclass(frozen=True, slots=True)
class MoveState:
    kind: MoveKind
    span: SourceSpan | None = None
    reason: str = ''


@dc.dataclass(frozen=True, slots=True)
class Origin:
    var: str
    depth: int
    is_region: bool = False


@dc.dataclass(slots=True)
class VarInfo:
    name: str
    ty: SType
    depth: int
    is_affine: bool
    is_borrow_carrying: bool
    is_region: bool
    managed_with: bool = False
    move: MoveState = dc.field(default_factory=lambda: MoveState(MoveKind.LIVE))
    origins: frozenset[Origin] = frozenset()

    def copy(self) -> VarInfo:
        return VarInfo(
            name=self.name,
            ty=self.ty,
            depth=self.depth,
            is_affine=self.is_affine,
            is_borrow_carrying=self.is_borrow_carrying,
            is_region=self.is_region,
            managed_with=self.managed_with,
            move=self.move,
            origins=self.origins,
        )


def clone_env(env: ta.Mapping[str, VarInfo]) -> dict[str, VarInfo]:
    return {k: v.copy() for k, v in env.items()}


def join_move(a: MoveState, b: MoveState) -> MoveState:
    if a.kind is MoveKind.LIVE and b.kind is MoveKind.LIVE:
        return a

    if a.kind is MoveKind.MOVED and b.kind is MoveKind.MOVED:
        return a

    src = a if a.kind is not MoveKind.LIVE else b
    return MoveState(MoveKind.MAYBE_MOVED, span=src.span, reason=src.reason)


def join_envs(envs: ta.Sequence[dict[str, VarInfo]]) -> dict[str, VarInfo]:
    if not envs:
        return {}

    if len(envs) == 1:
        return clone_env(envs[0])

    out = clone_env(envs[0])
    for other in envs[1:]:
        for k in list(out):
            if k not in other:
                del out[k]
                continue

            ov = other[k]
            cur = out[k]
            cur.move = join_move(cur.move, ov.move)
            cur.origins = cur.origins | ov.origins

    return out


def root_var(expr: SExpr) -> str | None:
    if isinstance(expr, SVar):
        return expr.name

    if isinstance(expr, SField):
        return root_var(expr.base)

    if isinstance(expr, SIndex):
        return root_var(expr.base)

    if isinstance(expr, SDeref):
        return root_var(expr.ptr)

    if isinstance(expr, SAddrOf):
        return root_var(expr.target)

    if isinstance(expr, SMove):
        return root_var(expr.target)

    return None
