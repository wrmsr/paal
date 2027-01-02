"""
Affine ownership, lexical-region escape, and NLL borrow-exclusivity invariant assertions (`OwnershipRules`).
"""
import typing as ta

from ...errors import BorrowError
from ...errors import OwnershipError
from ...errors import RegionError
from ..nodes import SExpr
from ..nodes import SourceSpan
from ..types import ArraySType
from ..types import PtrSType
from ..types import StructSType
from ..types import SType
from ..types import is_affine_st
from ..types import is_borrow_carrying_st
from .state import MoveKind
from .state import Origin
from .state import VarInfo
from .state import root_var


##


class OwnershipRules:
    """Stateless invariant checks for affine moves, leak detection, lexical regions, and NLL borrows."""

    def __init__(
            self,
            *,
            strict_raw_ptrs: bool = False,
            struct_fields: ta.Mapping[str, tuple[SType, ...]] = (),  # type: ignore[assignment]
            destructible_structs: ta.AbstractSet[str] = frozenset(),
    ) -> None:
        super().__init__()

        self._strict_raw_ptrs = strict_raw_ptrs
        self._struct_fields: dict[str, tuple[SType, ...]] = dict(struct_fields) if struct_fields else {}
        self._destructible_structs: frozenset[str] = frozenset(destructible_structs)

    def fields_of(self, struct_name: str) -> tuple[SType, ...]:
        return self._struct_fields.get(struct_name, ())

    def is_affine(self, ty: SType) -> bool:
        return is_affine_st(ty, self.fields_of)

    def has_destructor(self, ty: SType) -> bool:
        if not self.is_affine(ty):
            return True
        if isinstance(ty, StructSType):
            return ty.name in self._destructible_structs
        if isinstance(ty, ArraySType):
            return self.has_destructor(ty.elem)
        return False

    def is_borrow_carrying(self, ty: SType) -> bool:
        if self._strict_raw_ptrs and isinstance(ty, PtrSType):
            return True
        return is_borrow_carrying_st(ty, self.fields_of)

    def loc(self, fn_name: str, span: SourceSpan) -> str:
        return f'{fn_name} ({span.fmt()})'

    def ensure_live(self, info: VarInfo, span: SourceSpan, fn_name: str, *, action: str) -> None:
        if info.move.kind is MoveKind.MOVED:
            prev = f' (previously {info.move.reason} at {info.move.span.fmt()})' if info.move.span else ''
            raise OwnershipError(
                f'{self.loc(fn_name, span)}: cannot {action} moved/consumed affine value {info.name!r}{prev}',
            )

        if info.move.kind is MoveKind.MAYBE_MOVED:
            prev = f' (possibly {info.move.reason} at {info.move.span.fmt()})' if info.move.span else ''
            raise OwnershipError(
                f'{self.loc(fn_name, span)}: cannot {action} conditionally moved affine value {info.name!r}{prev}',
            )

    def check_no_leaks(
            self,
            env: ta.Mapping[str, VarInfo],
            *,
            min_depth: int,
            span: SourceSpan,
            fn_name: str,
    ) -> None:
        for name, info in env.items():
            if info.depth < min_depth:
                continue

            if not info.is_affine or info.managed_with:
                continue

            if info.move.kind is not MoveKind.MOVED:
                if self.has_destructor(info.ty):
                    continue
                raise OwnershipError(
                    f'{self.loc(fn_name, span)}: linear affine value {name!r} of type {info.ty!r} has no destructor '
                    f'and leaves scope without being moved, returned, or dropped',
                )

    def check_region_fit(
            self,
            origins: frozenset[Origin],
            target_depth: int,
            target_name: str,
            span: SourceSpan,
            fn_name: str,
    ) -> None:
        for o in origins:
            if o.depth > target_depth:
                raise RegionError(
                    f'{self.loc(fn_name, span)}: borrowed value referencing {o.var!r} (scope depth {o.depth}) '
                    f'cannot escape into {target_name!r} (scope depth {target_depth})',
                )

    def lval_owner_depth(self, target: SExpr, env: ta.Mapping[str, VarInfo]) -> int:
        root = root_var(target)
        if root is not None and root in env:
            return env[root].depth
        return 0

    def check_not_borrowed(
            self,
            var_name: str,
            env: ta.Mapping[str, VarInfo],
            live_after: frozenset[str],
            span: SourceSpan,
            fn_name: str,
            *,
            action: str,
            is_destroy: bool = False,
    ) -> None:
        for bname in live_after:
            if bname == var_name:
                continue

            binfo = env.get(bname)
            if binfo is None or not binfo.is_borrow_carrying:
                continue

            for o in binfo.origins:
                if o.var != var_name:
                    continue

                if o.is_region and not is_destroy:
                    continue

                raise BorrowError(
                    f'{self.loc(fn_name, span)}: cannot {action} {var_name!r} while it is still borrowed by {bname!r}',
                )
