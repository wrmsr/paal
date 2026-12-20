"""Layout and struct-chunk planning for `Packed` AoS dataclasses (`PackedPlan` context item)."""
import dataclasses as dc
import typing as ta

from ..processing.base import ProcessingContext
from ..processing.fields import AllPhysicalSlotFields
from ..processing.registry import register_processing_context_item_factory
from ..specs import get_field_options
from ..unboxed import resolve_unboxed_kind
from .base import PACKED_STRUCT_SPECS


##


# Match HIR's `StructPlan` native limits (`_MAX_STRUCT_SIZE = 64`, `_MAX_STRUCT_FIELDS = 24`) so every whole-row
# pack chunk lowers to native `StructPackInto` even for large structs.
_MAX_CHUNK_BYTES = 64
_MAX_CHUNK_FIELDS = 24


@dc.dataclass(frozen=True, kw_only=True)
class PackedScalarField:
    slot_name: str
    kind: str
    fmt_char: str
    offset: int
    size: int
    align: int

    def cache_key(self) -> tuple[str, str, str, int, int, int]:
        return (self.slot_name, self.kind, self.fmt_char, self.offset, self.size, self.align)


@dc.dataclass(frozen=True, kw_only=True)
class PackedObjCol:
    slot_name: str
    col_attr: str

    def cache_key(self) -> tuple[str, str]:
        return (self.slot_name, self.col_attr)


@dc.dataclass(frozen=True, kw_only=True)
class PackChunk:
    base_offset: int
    fmt: str
    fields: tuple[PackedScalarField, ...]

    def cache_key(self) -> tuple[int, str, tuple[str, ...]]:
        return (self.base_offset, self.fmt, tuple(f.slot_name for f in self.fields))


@dc.dataclass(frozen=True, kw_only=True)
class PackedPlan:
    scalar_fields: tuple[PackedScalarField, ...]
    scalar_by_slot: ta.Mapping[str, PackedScalarField]
    obj_cols: tuple[PackedObjCol, ...]
    obj_by_slot: ta.Mapping[str, PackedObjCol]
    chunks: tuple[PackChunk, ...]
    stride: int
    view_slots: tuple[str, ...]
    use_nogc_view: bool

    @property
    def has_scalars(self) -> bool:
        return self.stride > 0

    @property
    def has_objs(self) -> bool:
        return bool(self.obj_cols)

    @property
    def meta(self) -> tuple[int, tuple[tuple[str, str, int], ...], tuple[tuple[str, str], ...]]:
        return (
            self.stride,
            tuple((f.slot_name, f.kind, f.offset) for f in self.scalar_fields),
            tuple((c.slot_name, c.col_attr) for c in self.obj_cols),
        )

    def cache_key(self) -> tuple[ta.Any, ...]:
        return (
            tuple(f.cache_key() for f in self.scalar_fields),
            tuple(c.cache_key() for c in self.obj_cols),
            tuple(ch.cache_key() for ch in self.chunks),
            self.stride,
            self.view_slots,
            self.use_nogc_view,
        )


def _build_chunks(scalar_fields: tuple[PackedScalarField, ...]) -> tuple[PackChunk, ...]:
    if not scalar_fields:
        return ()

    chunks: list[PackChunk] = []
    cur: list[PackedScalarField] = []
    base = scalar_fields[0].offset

    def _flush() -> None:
        if not cur:
            return
        parts: list[str] = ['<']
        pos = base
        for sf in cur:
            gap = sf.offset - pos
            if gap > 0:
                parts.append(f'{gap}x' if gap > 1 else 'x')
            parts.append(sf.fmt_char)
            pos = sf.offset + sf.size
        chunks.append(PackChunk(base_offset=base, fmt=''.join(parts), fields=tuple(cur)))

    for sf in scalar_fields:
        if cur and (
            (sf.offset + sf.size - base) > _MAX_CHUNK_BYTES or
            len(cur) >= _MAX_CHUNK_FIELDS
        ):
            _flush()
            cur = [sf]
            base = sf.offset
        else:
            cur.append(sf)

    _flush()
    return tuple(chunks)


def plan_packed(ctx: ProcessingContext) -> PackedPlan | None:
    if not ctx.cs.packed:
        return None

    cls = ctx.cls
    class_unboxed = ctx.cs.unboxed

    raw_scalars: list[tuple[str, str, str, int, int]] = []
    obj_cols: list[PackedObjCol] = []

    for sf in ctx[AllPhysicalSlotFields]:
        fo = get_field_options(sf)
        kind = resolve_unboxed_kind(cls, sf, class_unboxed=class_unboxed, field_unboxed=fo.unboxed)
        spec = PACKED_STRUCT_SPECS.get(kind)
        if spec is not None:
            fmt_char, size, align = spec
            raw_scalars.append((sf.name, kind, fmt_char, size, align))
        else:
            obj_cols.append(PackedObjCol(slot_name=sf.name, col_attr=f'_col_{sf.name}'))

    # Stable sort by descending natural alignment (8 -> 4 -> 2 -> 1) to eliminate internal padding waste.
    raw_scalars.sort(key=lambda item: item[4], reverse=True)

    scalar_fields: list[PackedScalarField] = []
    offset = 0
    max_align = 1
    for slot_name, kind, fmt_char, size, align in raw_scalars:
        rem = offset % align
        if rem:
            offset += align - rem
        scalar_fields.append(PackedScalarField(
            slot_name=slot_name,
            kind=kind,
            fmt_char=fmt_char,
            offset=offset,
            size=size,
            align=align,
        ))
        offset += size
        if align > max_align:
            max_align = align

    if scalar_fields:
        rem = offset % max_align
        stride = offset + (max_align - rem) if rem else offset
    else:
        stride = 0

    scalar_t = tuple(scalar_fields)
    obj_t = tuple(obj_cols)
    chunks = _build_chunks(scalar_t)

    if stride > 0:
        view_slots: tuple[str, ...] = ('_vec', '_off')
    else:
        view_slots = ('_vec', '_idx')

    return PackedPlan(
        scalar_fields=scalar_t,
        scalar_by_slot={f.slot_name: f for f in scalar_t},
        obj_cols=obj_t,
        obj_by_slot={c.slot_name: c for c in obj_t},
        chunks=chunks,
        stride=stride,
        view_slots=view_slots,
        use_nogc_view=bool(ctx.cs.no_gc),
    )


@register_processing_context_item_factory(PackedPlan)
def _packed_plan_factory(ctx: ProcessingContext) -> PackedPlan | None:
    return plan_packed(ctx)
