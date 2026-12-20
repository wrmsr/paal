"""
SoA row view class generator (`build_view_class_op`) and post-install finalizer (`finalize_soa_view`).

Delegates all storage-agnostic view emission to `..views` via `_SoaViewAdapter`.
"""
import typing as ta

from ...pygen import GlobalRef
from ..generation.globals import register_fn_global
from ..generation.ops import AddClassOp
from ..generation.ops import OpRef
from ..generation.ops import Ref
from ..generation.values import Val
from ..names import SOA_CLS_ATTR
from ..names import SOA_VIEW_ATTR
from ..processing.base import ProcessingContext
from ..views import build_container_view_class_op
from ..views import finalize_container_view
from .base import SOA_DEEPCOPY_GLOBAL
from .planning import SoaPlan


##


_SOA_VIEW_SLOTS: tuple[str, ...] = ('_soa', '_idx')
_SOA_NOGC_SPECS: tuple[tuple[str, str], ...] = (('_soa', 'obj'), ('_idx', 'i64'))


def finalize_soa_view(
        ret_cls: type,
        view_cls: type,
        ctx: ProcessingContext,
) -> type:
    """Finalize view struct layout, dataclass introspection attrs, and user methods; return final view class."""

    plan = ctx[SoaPlan]
    use_nogc = plan is not None and plan.use_nogc_view
    return finalize_container_view(
        ret_cls,
        view_cls,
        cls_attr=SOA_CLS_ATTR,
        view_attr=SOA_VIEW_ATTR,
        nogc_member_specs=_SOA_NOGC_SPECS if use_nogc else None,
        slot_names=_SOA_VIEW_SLOTS,
    )


FINALIZE_SOA_VIEW_GLOBAL = register_fn_global('finalize_soa_view', finalize_soa_view)


##


class _SoaViewAdapter:
    def __init__(self, plan: SoaPlan) -> None:
        super().__init__()

        self._plan = plan

    @property
    def view_attr(self) -> str:
        return SOA_VIEW_ATTR

    @property
    def slot_names(self) -> tuple[str, ...]:
        return _SOA_VIEW_SLOTS

    @property
    def finalize_hook(self) -> GlobalRef:
        return FINALIZE_SOA_VIEW_GLOBAL

    @property
    def deepcopy_global(self) -> GlobalRef:
        return SOA_DEEPCOPY_GLOBAL

    def is_bool(self, slot_name: str) -> bool:
        return self._plan.col_by_slot[slot_name].is_bool

    def read_expr(self, slot_name: str, refs: set[Ref]) -> str:
        return self._plan.col_by_slot[slot_name].read_expr('self._soa', 'self._idx')

    def write_stmt(self, slot_name: str, val_expr: str, refs: set[Ref]) -> str:
        col = self._plan.col_by_slot[slot_name]
        return f'self._soa.{col.col_attr}[self._idx] = {col.encode_expr(val_expr)}'

    def write_zero_stmt(self, slot_name: str, zero_expr: str, refs: set[Ref]) -> str:
        col = self._plan.col_by_slot[slot_name]
        z = '0' if col.is_bool else zero_expr
        return f'self._soa.{col.col_attr}[self._idx] = {z}'


def build_view_class_op(
        ctx: ProcessingContext,
        plan: SoaPlan,
) -> tuple[AddClassOp, dict[OpRef[ta.Any], Val]]:
    return build_container_view_class_op(ctx, _SoaViewAdapter(plan))
