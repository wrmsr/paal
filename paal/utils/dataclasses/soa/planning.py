"""Column and layout planning for SoA dataclasses (`SoaCol`, `SoaPlan` context item)."""
import dataclasses as dc
import typing as ta

from ..processing.base import ProcessingContext
from ..processing.fields import AllPhysicalSlotFields
from ..processing.registry import register_processing_context_item_factory
from ..specs import get_field_options
from ..unboxed import infer_auto_unboxed
from .base import ARRAY_TYPECODES


##


@dc.dataclass(frozen=True, kw_only=True)
class SoaCol:
    slot_name: str
    col_attr: str
    kind: str
    typecode: str | None
    is_bool: bool

    def read_expr(self, soa_expr: str, idx_expr: str) -> str:
        raw = f'{soa_expr}.{self.col_attr}[{idx_expr}]'
        return f'({raw} != 0)' if self.is_bool else raw

    def encode_expr(self, val_expr: str) -> str:
        return f'(1 if {val_expr} else 0)' if self.is_bool else val_expr

    def cache_key(self) -> tuple[str, str, str, str | None, bool]:
        return (self.slot_name, self.col_attr, self.kind, self.typecode, self.is_bool)


@dc.dataclass(frozen=True, kw_only=True)
class SoaPlan:
    cols: tuple[SoaCol, ...]
    col_by_slot: ta.Mapping[str, SoaCol]
    slot_meta: tuple[tuple[str, str, bool], ...]
    use_nogc_view: bool

    def cache_key(self) -> tuple[ta.Any, ...]:
        return (
            tuple(c.cache_key() for c in self.cols),
            self.use_nogc_view,
        )


def plan_soa(ctx: ProcessingContext) -> SoaPlan | None:
    if not ctx.cs.soa:
        return None

    cls = ctx.cls
    class_unboxed = ctx.cs.unboxed
    cols: list[SoaCol] = []
    for sf in ctx[AllPhysicalSlotFields]:
        fo = get_field_options(sf)
        if class_unboxed is False or fo.unboxed is False:
            kind = 'obj'
        elif isinstance(fo.unboxed, str):
            kind = fo.unboxed
        elif class_unboxed == 'auto':
            kind = infer_auto_unboxed(cls, sf)
        else:
            kind = 'obj'

        tc = ARRAY_TYPECODES.get(kind)
        cols.append(SoaCol(
            slot_name=sf.name,
            col_attr=f'_col_{sf.name}',
            kind=kind,
            typecode=tc,
            is_bool=kind == 'bool',
        ))

    cols_t = tuple(cols)
    return SoaPlan(
        cols=cols_t,
        col_by_slot={c.slot_name: c for c in cols_t},
        slot_meta=tuple((c.slot_name, c.col_attr, c.is_bool) for c in cols_t),
        use_nogc_view=bool(ctx.cs.no_gc),
    )


@register_processing_context_item_factory(SoaPlan)
def _soa_plan_factory(ctx: ProcessingContext) -> SoaPlan | None:
    return plan_soa(ctx)
