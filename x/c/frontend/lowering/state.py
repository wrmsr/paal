"""Shared mutable lowering state and value/lvalue wrappers for `x.c.frontend.lowering`."""

from paal.utils import dataclasses as dc

from ...errors import LowerError
from ...ir import IR_I32
from ...ir import IR_I64
from ...ir import IR_PTR
from ...ir import BinOp
from ...ir import BinOpKind
from ...ir import Cast
from ...ir import CmpOp
from ...ir import CmpPred
from ...ir import DataBytes
from ...ir import FloatConst
from ...ir import IntConst
from ...ir import IrFunction
from ...ir import IrGlobal
from ...ir import IrValue
from ...ir import Linkage
from ...ir import PtrAdd
from ...ir import Reg
from ...targets import TargetSpec
from ...types import C_LONG
from ...types import C_VOID
from ...types import CType
from ...types import LayoutCalculator
from ...types import PtrType
from ...types import RecordRefType
from ...types import RecordRegistry
from ...types import as_int_type
from ...types import decay_type
from ...types import strip_atomic
from ..builder import FunctionIrBuilder
from ..constexpr import ConstExprEvaluator
from ..scopes import ScopeStack
from ..typeconv import TypeConverter
from ..typeresolve import TypeResolver


##


@dc.dataclass(frozen=True, slots=True)
class TypedVal:
    val: IrValue
    ty: CType


@dc.dataclass(frozen=True, slots=True)
class LValue:
    addr: IrValue
    ty: CType
    bit_offset: int | None = None
    bit_width: int | None = None


@dc.dataclass(slots=True)
class SwitchCtx:
    break_label: str
    cases: list[tuple[int, str]]
    default_label: str | None = None
    case_node_labels: dict[int, str] = dc.field(default_factory=dict)


class LoweringState:
    """Centralized translation-unit & active-function state shared downward by lowering collaborators."""

    def __init__(self, *, target: TargetSpec, debug_info: bool = False, source_filename: str = '') -> None:
        super().__init__()

        self.target = target
        self.debug_info = debug_info
        self.source_filename = source_filename
        self.last_dbg_line = 0
        self.records = RecordRegistry()
        self.layout = LayoutCalculator(target, self.records)
        self.scopes = ScopeStack()
        self.typeconv = TypeConverter(layout=self.layout, records=self.records)

        # ConstEval and TypeResolver mutually reference each other via bound methods.
        self.type_resolver: TypeResolver
        self.const_eval = ConstExprEvaluator(
            layout=self.layout,
            scopes=self.scopes,
            resolve_type_name=lambda tn: self.type_resolver.resolve_type_name(tn),
            resolve_label_addr=self.get_label_addr_id,
        )
        self.type_resolver = TypeResolver(
            layout=self.layout,
            records=self.records,
            scopes=self.scopes,
            eval_const=self.const_eval.eval_int,
        )

        self.globals_list: list[IrGlobal] = []
        self.functions: list[IrFunction] = []
        self.defined_symbols: set[str] = set()
        self.declared_externs: set[str] = set()
        self.weak_externs: set[str] = set()
        self._string_pool: dict[tuple[int, bytes], str] = {}
        self._static_counter = 0

        # Active function state.
        self.fb: FunctionIrBuilder | None = None
        self.cur_fn_ret: CType = C_VOID
        self.cur_fn_name: str = ''
        self.break_stack: list[str] = []
        self.continue_stack: list[str] = []
        self.switch_stack: list[SwitchCtx] = []
        self.goto_labels: dict[str, str] = {}
        self.label_addr_ids: dict[str, int] = {}
        self.computed_goto_slot: Reg | None = None
        self.computed_goto_dispatch_lbl: str | None = None

    def get_label_addr_id(self, label_name: str) -> int:
        existing = self.label_addr_ids.get(label_name)
        if existing is not None:
            return existing
        fb = self.cur_fb()
        self.goto_labels.setdefault(label_name, fb.fresh_label(f'lbl_{label_name}_'))
        lid = len(self.label_addr_ids) + 1
        self.label_addr_ids[label_name] = lid
        return lid

    def cur_fb(self) -> FunctionIrBuilder:
        if self.fb is None:
            raise LowerError('internal error: lowering outside a function')
        return self.fb

    def next_static_id(self) -> int:
        idx = self._static_counter
        self._static_counter += 1
        return idx

    def intern_string(self, raw_bytes: bytes, *, elem_size: int = 1) -> str:
        with_nul = raw_bytes + (b'\x00' * elem_size)
        key = (elem_size, with_nul)
        existing = self._string_pool.get(key)
        if existing is not None:
            return existing
        name = f'.Lstr_{len(self._string_pool)}'
        self._string_pool[key] = name
        self.globals_list.append(IrGlobal(
            name=name,
            align=elem_size,
            linkage=Linkage.INTERNAL,
            readonly=True,
            items=(DataBytes(with_nul),),
        ))
        self.defined_symbols.add(name)
        return name

    def ptr_add_const(self, base: IrValue, offset: int) -> IrValue:
        if offset == 0:
            return base
        fb = self.cur_fb()
        res = fb.fresh_reg(IR_PTR)
        fb.emit(PtrAdd(res, base, IntConst(offset, IR_I64)))
        return res

    def emit_ptr_index(self, base: IrValue, ptr_ty: PtrType, idx: TypedVal) -> IrValue:
        fb = self.cur_fb()
        idx64 = self.convert(idx, C_LONG).val
        stride = self.layout.size_of(ptr_ty.pointee)
        if stride != 1:
            scaled = fb.fresh_reg(IR_I64)
            fb.emit(BinOp(scaled, BinOpKind.MUL, idx64, IntConst(stride, IR_I64)))
            idx64 = scaled
        res = fb.fresh_reg(IR_PTR)
        fb.emit(PtrAdd(res, base, idx64))
        return res

    def to_cond_i32(self, tv: TypedVal) -> IrValue:
        ir_ty = self.typeconv.to_ir_scalar(decay_type(tv.ty))
        zero: IrValue = FloatConst(0.0, ir_ty) if ir_ty.is_float else IntConst(0, ir_ty)
        fb = self.cur_fb()
        res = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(res, CmpPred.NE, tv.val, zero))
        return res

    def convert(self, tv: TypedVal, dst_ty: CType) -> TypedVal:
        src_ty = strip_atomic(decay_type(tv.ty))
        clean_dst = strip_atomic(dst_ty)
        if isinstance(clean_dst, RecordRefType):
            return TypedVal(tv.val, clean_dst)
        if src_ty == clean_dst:
            return TypedVal(tv.val, clean_dst)

        src_ir = self.typeconv.to_ir_scalar(src_ty)
        dst_ir = self.typeconv.to_ir_scalar(clean_dst)
        dst_int = as_int_type(clean_dst)
        fb = self.cur_fb()

        if dst_int is not None and dst_int.is_bool:
            res = fb.fresh_reg(dst_ir)
            fb.emit(Cast(res, tv.val, dst_ir, to_bool=True))
            return TypedVal(res, clean_dst)

        if src_ir == dst_ir:
            return TypedVal(tv.val, clean_dst)

        res = fb.fresh_reg(dst_ir)
        fb.emit(Cast(res, tv.val, dst_ir, to_bool=False))
        return TypedVal(res, clean_dst)
