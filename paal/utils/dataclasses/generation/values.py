"""Declarative value-extraction bindings (`SpecVal`, `ContextVal`) built on `paal.utils.pygen`."""
import dataclasses as dc
import typing as ta

from ...pygen import Val
from ...pygen import ValPath
from ...pygen import render_path
from ...pygen import resolve_path
from ..names import CTX_IDENT
from ..names import SPEC_IDENT
from ..processing.base import ProcessingContext
from ..processing.registry import processing_context_item_name
from .ops import OpRef


##


@dc.dataclass(frozen=True)
class SpecVal(Val):
    """Extract a runtime value from `ClassSpec` via a deterministic attribute/index path."""

    path: ValPath

    def resolve(self, ctx: ProcessingContext) -> ta.Any:
        return resolve_path(ctx.cs, self.path)

    def src(self) -> str:
        return render_path(SPEC_IDENT, self.path)


@dc.dataclass(frozen=True)
class ContextVal(Val):
    """Extract a runtime value from a registered `ProcessingContext` item via a deterministic path."""

    item: str
    path: ValPath = ()

    @classmethod
    def of(cls, item_ty: ta.Any, path: ValPath = ()) -> ContextVal:
        return cls(processing_context_item_name(item_ty), path)

    def resolve(self, ctx: ProcessingContext) -> ta.Any:
        return resolve_path(ctx[self.item], self.path)

    def src(self) -> str:
        return render_path(f'{CTX_IDENT}[{self.item!r}]', self.path)


Bindings: ta.TypeAlias = ta.Mapping[OpRef[ta.Any], Val]
