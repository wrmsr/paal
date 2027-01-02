"""Shared mutable lowering state and value/lvalue wrappers for `paal.tools.c.frontend.lowering`."""

from .....utils import dataclasses as dc
from ...configs import SymbolVisibility
from ...errors import LowerError
from ...ir import IR_I32
from ...ir import IR_I64
from ...ir import IR_PTR
from ...ir import BinOp
from ...ir import BinOpKind
from ...ir import Call
from ...ir import CallArg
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
from ...ir import SymAddr
from ...targets import TargetSpec
from ...types import C_LONG
from ...types import C_VOID
from ...types import CType
from ...types import FuncType
from ...types import LayoutCalculator
from ...types import PtrType
from ...types import RecordRefType
from ...types import RecordRegistry
from ...types import VoidType
from ...types import as_int_type
from ...types import decay_type
from ...types import strip_quals
from ..builder import FunctionIrBuilder
from ..constexpr import ConstExprEvaluator
from ..scopes import ScopeStack
from ..scopes import SymbolEntry
from ..scopes import SymKind
from ..typeconv import TypeConverter
from ..typeresolve import TypeResolver


##


_LIBC_NORETURN_FUNCS: frozenset[str] = frozenset({
    'abort',
    'exit',
    '_Exit',
    '_exit',
    'quick_exit',
    '__assert_fail',
    '__stack_chk_fail',
})


@dc.dataclass(frozen=True, slots=True)
class TypedVal:
    val: IrValue
    ty: CType
    bit_width: int | None = None


@dc.dataclass(frozen=True, slots=True)
class LValue:
    addr: IrValue
    ty: CType
    bit_offset: int | None = None
    bit_width: int | None = None
    bit_storage_bytes: int | None = None


@dc.dataclass(slots=True)
class SwitchCtx:
    break_label: str
    cases: list[tuple[int, str]]
    default_label: str | None = None
    case_node_labels: dict[int, str] = dc.field(default_factory=dict)


@dc.dataclass(frozen=True, slots=True)
class TentativeGlobal:
    ir_name: str
    ty: CType
    align_override: int | None
    is_static: bool
    is_weak: bool
    is_tls: bool
    section: str | None


@dc.dataclass(frozen=True, slots=True)
class CleanupEntry:
    slot: Reg
    var_ty: CType
    fn_sym: SymbolEntry


@dc.dataclass(slots=True)
class CleanupScope:
    scope_id: int
    entries: list[CleanupEntry] = dc.field(default_factory=list)


class LoweringState:
    """Centralized translation-unit & active-function state shared downward by lowering collaborators."""

    def __init__(
            self,
            *,
            target: TargetSpec,
            debug_info: bool = False,
            source_filename: str = '',
            default_visibility: SymbolVisibility = SymbolVisibility.DEFAULT,
            expand_libc_builtins: bool = True,
            disabled_builtins: frozenset[str] = frozenset(),
    ) -> None:
        super().__init__()

        self.target = target
        self.debug_info = debug_info
        self.source_filename = source_filename
        self.default_visibility = default_visibility
        self.expand_libc_builtins = expand_libc_builtins
        self.disabled_builtins = disabled_builtins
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
        self.tentative_globals: list[TentativeGlobal] = []
        self.functions: list[IrFunction] = []
        self.defined_symbols: set[str] = set()
        self.declared_externs: set[str] = set()
        self.weak_externs: set[str] = set()
        self.func_ctor_prio: dict[str, int | None] = {}
        self.func_dtor_prio: dict[str, int | None] = {}
        self.func_noreturn: set[str] = set()
        self.func_cold: set[str] = set()
        self.symbol_visibility: dict[str, SymbolVisibility] = {}
        self._string_pool: dict[tuple[int, bytes], str] = {}
        self._static_counter = 0

        # Active function state.
        self.fb: FunctionIrBuilder | None = None
        self.cur_fn_ret: CType = C_VOID
        self.cur_fn_name: str = ''
        self.break_stack: list[tuple[str, int]] = []
        self.continue_stack: list[tuple[str, int]] = []
        self.switch_stack: list[SwitchCtx] = []
        self.goto_labels: dict[str, str] = {}
        self.label_addr_ids: dict[str, int] = {}
        self.computed_goto_slot: Reg | None = None
        self.computed_goto_dispatch_lbl: str | None = None
        self.frame_addr_slot: Reg | None = None
        self.cleanup_scopes: list[CleanupScope] = []
        self.label_scope_paths: dict[str, tuple[int, ...]] = {}
        self.visited_label_cleanup_counts: dict[str, tuple[int, int]] = {}

    def push_cleanup_scope(self, scope_id: int) -> None:
        self.cleanup_scopes.append(CleanupScope(scope_id=scope_id))

    def pop_cleanup_scope(self) -> None:
        if self.cleanup_scopes:
            self.cleanup_scopes.pop()

    def register_cleanup(self, slot: Reg, var_ty: CType, fn_sym: SymbolEntry) -> None:
        if not self.cleanup_scopes:
            raise LowerError('internal error: cleanup variable registered outside any block scope')
        self.cleanup_scopes[-1].entries.append(CleanupEntry(slot=slot, var_ty=var_ty, fn_sym=fn_sym))

    def has_active_cleanups(self, from_depth: int = 0) -> bool:
        return any(s.entries for s in self.cleanup_scopes[from_depth:])

    def emit_cleanup_call(self, entry: CleanupEntry) -> None:
        fb = self.cur_fb()
        if fb.is_terminated:
            return
        fty = entry.fn_sym.ty
        if not isinstance(fty, FuncType):
            raise LowerError(f'cleanup target {entry.fn_sym.name!r} is not a function')
        arg_tv = TypedVal(entry.slot, PtrType(entry.var_ty))
        if fty.params:
            param_ty = fty.params[0].ty
            conv = self.convert(arg_tv, param_ty)
            param_ir = self.typeconv.to_ir_type(param_ty)
        else:
            conv = arg_tv
            param_ir = IR_PTR
        ret_ir = self.typeconv.to_ir_type(fty.ret)
        res = None if isinstance(fty.ret, VoidType) else fb.fresh_reg(ret_ir, prefix='cln_')
        fb.emit(Call(
            res,
            SymAddr(entry.fn_sym.ir_name, extern=entry.fn_sym.is_extern),
            (CallArg(conv.val, param_ir),),
            ret_ir,
        ))

    def emit_cleanups_down_to(self, target_depth: int) -> None:
        for scope in reversed(self.cleanup_scopes[target_depth:]):
            for entry in reversed(scope.entries):
                self.emit_cleanup_call(entry)

    def emit_current_scope_cleanups(self) -> None:
        if self.cleanup_scopes:
            self.emit_cleanups_down_to(len(self.cleanup_scopes) - 1)

    def emit_goto_cleanups(self, label_name: str) -> None:
        if not self.has_active_cleanups():
            return
        cur_ids = [s.scope_id for s in self.cleanup_scopes]
        target_path = self.label_scope_paths.get(label_name)
        if target_path is None:
            return
        prefix = 0
        while prefix < len(cur_ids) and prefix < len(target_path) and cur_ids[prefix] == target_path[prefix]:
            prefix += 1
        # Unwind all scopes exited by jumping from `cur_ids` to `target_path`.
        self.emit_cleanups_down_to(prefix)
        # If jumping backward within the same scope past cleanup variables declared after the label, unwind them too.
        if prefix > 0 and label_name in self.visited_label_cleanup_counts:
            lbl_sid, lbl_cnt = self.visited_label_cleanup_counts[label_name]
            anc = self.cleanup_scopes[prefix - 1]
            if anc.scope_id == lbl_sid and len(anc.entries) > lbl_cnt:
                for entry in reversed(anc.entries[lbl_cnt:]):
                    self.emit_cleanup_call(entry)

    def get_label_addr_id(self, label_name: str) -> int:
        existing = self.label_addr_ids.get(label_name)
        if existing is not None:
            return existing
        fb = self.cur_fb()
        self.goto_labels.setdefault(label_name, fb.fresh_label(f'lbl_{label_name}_'))
        lid = len(self.label_addr_ids) + 1
        self.label_addr_ids[label_name] = lid
        return lid

    def allows_libc_builtin(self, name: str) -> bool:
        return self.expand_libc_builtins and name not in self.disabled_builtins

    def is_noreturn_symbol(self, name: str, sym: SymbolEntry | None) -> bool:
        if sym is not None:
            if sym.is_noreturn or sym.ir_name in self.func_noreturn:
                return True
            if sym.kind is not SymKind.FUNC or sym.ir_name != name:
                return False
        return self.allows_libc_builtin(name) and name in _LIBC_NORETURN_FUNCS

    def is_cold_symbol(self, name: str, sym: SymbolEntry | None) -> bool:
        if sym is not None and (sym.is_cold or sym.ir_name in self.func_cold):
            return True
        return self.is_noreturn_symbol(name, sym)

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
        src_ty = strip_quals(decay_type(tv.ty))
        clean_dst = strip_quals(dst_ty)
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
