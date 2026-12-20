"""
Packed AoS row view class generator (`build_view_class_op`) and post-install finalizer (`finalize_packed_view`).

Delegates all storage-agnostic view emission to `..views` via `_PackedViewAdapter`. Views hold `_buf` directly
(`('_buf', '_off')` for POD rows, `('_vec', '_buf', '_off')` for mixed rows) so HIR's loop hoisting always hoists
`ArrayBuf('ba')` + `ArrayLen` cleanly.
"""
import typing as ta

from ...pygen import GlobalRef
from ..generation.globals import register_fn_global
from ..generation.ops import AddClassOp
from ..generation.ops import OpRef
from ..generation.ops import Ref
from ..generation.ops import add_ref
from ..generation.values import Val
from ..names import PACKED_CLS_ATTR
from ..names import PACKED_VIEW_ATTR
from ..processing.base import ProcessingContext
from ..views import build_container_view_class_op
from ..views import finalize_container_view
from .base import PACKED_DEEPCOPY_GLOBAL
from .base import PACKED_PACK_GLOBALS
from .base import PACKED_UNPACK_GLOBALS
from .planning import PackedPlan


##


def _nogc_specs_for(plan: PackedPlan) -> tuple[tuple[str, str], ...]:
    if plan.has_scalars:
        return (('_vec', 'obj'), ('_off', 'i64'))
    return (('_vec', 'obj'), ('_idx', 'i64'))


def finalize_packed_view(
        ret_cls: type,
        view_cls: type,
        ctx: ProcessingContext,
) -> type:
    """Finalize view struct layout, dataclass introspection attrs, and user methods; return final view class."""

    plan = ctx[PackedPlan]
    use_nogc = plan is not None and plan.use_nogc_view
    return finalize_container_view(
        ret_cls,
        view_cls,
        cls_attr=PACKED_CLS_ATTR,
        view_attr=PACKED_VIEW_ATTR,
        nogc_member_specs=_nogc_specs_for(plan) if (plan is not None and use_nogc) else None,
        slot_names=plan.view_slots if plan is not None else (),
    )


FINALIZE_PACKED_VIEW_GLOBAL = register_fn_global('finalize_packed_view', finalize_packed_view)


##


class _PackedViewAdapter:
    def __init__(self, plan: PackedPlan) -> None:
        super().__init__()

        self._plan = plan

    @property
    def view_attr(self) -> str:
        return PACKED_VIEW_ATTR

    @property
    def slot_names(self) -> tuple[str, ...]:
        return self._plan.view_slots

    @property
    def finalize_hook(self) -> GlobalRef:
        return FINALIZE_PACKED_VIEW_GLOBAL

    @property
    def deepcopy_global(self) -> GlobalRef:
        return PACKED_DEEPCOPY_GLOBAL

    def is_bool(self, slot_name: str) -> bool:
        sf = self._plan.scalar_by_slot.get(slot_name)
        return sf is not None and sf.kind == 'bool'

    def _off_expr(self, field_offset: int) -> str:
        return f'self._off + {field_offset}' if field_offset else 'self._off'

    def _obj_idx_expr(self) -> str:
        return f'self._off // {self._plan.stride}' if self._plan.stride > 0 else 'self._idx'

    def read_expr(self, slot_name: str, refs: set[Ref]) -> str:
        if (sf := self._plan.scalar_by_slot.get(slot_name)) is not None:
            unpack_id = add_ref(PACKED_UNPACK_GLOBALS[sf.kind], refs).ident
            return f'{unpack_id}(self._vec._buf, {self._off_expr(sf.offset)})[0]'
        oc = self._plan.obj_by_slot[slot_name]
        return f'self._vec.{oc.col_attr}[{self._obj_idx_expr()}]'

    def write_stmt(self, slot_name: str, val_expr: str, refs: set[Ref]) -> str:
        if (sf := self._plan.scalar_by_slot.get(slot_name)) is not None:
            pack_id = add_ref(PACKED_PACK_GLOBALS[sf.kind], refs).ident
            return f'{pack_id}(self._vec._buf, {self._off_expr(sf.offset)}, {val_expr})'
        oc = self._plan.obj_by_slot[slot_name]
        return f'self._vec.{oc.col_attr}[{self._obj_idx_expr()}] = {val_expr}'

    def write_zero_stmt(self, slot_name: str, zero_expr: str, refs: set[Ref]) -> str:
        if (sf := self._plan.scalar_by_slot.get(slot_name)) is not None:
            pack_id = add_ref(PACKED_PACK_GLOBALS[sf.kind], refs).ident
            z = 'False' if sf.kind == 'bool' else zero_expr
            return f'{pack_id}(self._vec._buf, {self._off_expr(sf.offset)}, {z})'
        oc = self._plan.obj_by_slot[slot_name]
        return f'self._vec.{oc.col_attr}[{self._obj_idx_expr()}] = {zero_expr}'


def build_view_class_op(
        ctx: ProcessingContext,
        plan: PackedPlan,
) -> tuple[AddClassOp, dict[OpRef[ta.Any], Val]]:
    return build_container_view_class_op(ctx, _PackedViewAdapter(plan))
