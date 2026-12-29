"""
Bytecode encoder and flat table builder for the C++ HIR deopt mini-VM (`paal/_rt/deopt_vm.cc`, docs/114).

Every cold HIR exit (framed deopt leave, spliced resuming exit, in-body Release slow path, and frameless resume exit)
emits a single `ColdExit` or `ColdCall` instruction in MIR targeting `hir_deopt_vm(table, fp, reg_save, site_id)`.
All pointer-bearing constants live exclusively in the table's leading `consts[]` word array; `sites[]`, `locs[]`, and
`code[]` contain only indices and immediates so Vault artifacts can serialize them verbatim and rebuild `consts[]` on
load.
"""
import struct
import typing as ta

from ... import _rt
from ...mir.nodes import Const as MirConst
from ...mir.nodes import ScalarConst
from ...mir.nodes import Temp
from ...mir.nodes import Value as MirValue
from ...qbe.types import LOC_CONST
from ...qbe.types import LOC_UNDEF
from ...qbe.types import StackMapLoc
from ...utils import check
from ...utils import dataclasses as dc


##
# Binary format constants (mirrored verbatim in paal/_rt/deopt_vm.cc)


DEOPT_MAGIC: int = 0x5044564D  # "PDVM"
DEOPT_VERSION: int = 2

HEADER_STRUCT = struct.Struct('<10IQ')  # 48 bytes
SITE_STRUCT = struct.Struct('<IIHH')  # 12 bytes
LOC_STRUCT = struct.Struct('<I')  # 4 bytes: bits 0..1=cls, bits 2..4=kind, bits 5..31=signed 27-bit val
U64_STRUCT = struct.Struct('<Q')
U16_STRUCT = struct.Struct('<H')
I16_STRUCT = struct.Struct('<h')
U32_STRUCT = struct.Struct('<I')

LOC_CONST_WIDE: int = 5
_S27_MIN: int = -(1 << 26)
_S27_MAX: int = (1 << 26) - 1

check.state(HEADER_STRUCT.size == 48)
check.state(SITE_STRUCT.size == 12)
check.state(LOC_STRUCT.size == 4)

VREF_NONE: int = 0xFFFF

VREF_LOC: int = 0
VREF_CONST: int = 1
VREF_CONST_BORROW: int = 2
VREF_TEMP: int = 3
VREF_LOCAL: int = 4
VREF_LOCAL_BORROW: int = 5
VREF_SPECIAL: int = 6
VREF_DEREF_LOC: int = 7

SPEC_NULL: int = 0
SPEC_NONE_SR: int = 1
SPEC_TRUE_SR: int = 2
SPEC_FALSE_SR: int = 3
SPEC_NO_RESULT: int = 4
SPEC_DEOPT_SENTINEL: int = 5
SPEC_NONE_OBJ: int = 6
SPEC_TRUE_OBJ: int = 7
SPEC_FALSE_OBJ: int = 8
SPEC_FL_DEOPT: int = 9
SPEC_FL_RESUME: int = 10
SPEC_UB_INT_RESUME: int = 11
SPEC_UB_INT_DEOPT: int = 12
SPEC_TSTATE: int = 13
SPEC_FRAME: int = 14
SPEC_TID: int = 15
SPEC_SR_NULL: int = 16

# Opcodes
OP_SET_CTX: int = 1
OP_MOV: int = 2
OP_JUMP: int = 3
OP_JUMP_IF_ZERO: int = 4
OP_JUMP_IF_NONZERO: int = 5
OP_JUMP_IF_EQ_I64: int = 6
OP_RETURN: int = 7
OP_SET_CTX_012: int = 8
OP_SET_CTX_FL0: int = 9

OP_BOX_INT: int = 10
OP_BOX_FLOAT: int = 11
OP_BOX_BOOL: int = 12
OP_SR_OP: int = 13
OP_STORE_MEM_U64: int = 14
OP_STORE_MEM_I64_IMM: int = 15

OP_FLUSH_LOCAL_INT: int = 20
OP_FLUSH_LOCAL_FLOAT: int = 21
OP_FLUSH_LOCAL_SR: int = 22
OP_STORE_FRAME: int = 23
OP_SET_SP_IP: int = 24

OP_MAT_TUPLE: int = 30
OP_MAT_LIST: int = 31
OP_MAT_DICT: int = 32
OP_MAT_BOUND_METHOD: int = 33
OP_MAT_RECORD_ALLOC: int = 34
OP_MAT_RECORD_CTOR: int = 35
OP_MAT_FUNC: int = 36

OP_XCLOSE: int = 40
OP_XCLOSE_MANY: int = 41
OP_CLOSE_SLOTS: int = 42
OP_UNLOCK_ARRAYS: int = 43
OP_REFILL_GLOBAL: int = 44
OP_CHECK_FRAME_OR_DEPS: int = 45
OP_INC_PY_REC_DEPTH: int = 46
OP_XCLOSE_PTR: int = 47

OP_CALL_HELPER: int = 50

OP_NOTE_RESUME: int = 60
OP_RERUN_CALL: int = 61
OP_PUSH_CALLEE_FRAME: int = 62
OP_FINISH_PUSHED: int = 63
OP_LEAVE_CALLEE: int = 64
OP_FL_PUSH_DEOPT: int = 65

# Sub-opcodes & mode flags
SR_SUB_BORROW: int = 0
SR_SUB_DUP: int = 1
SR_SUB_NEW_NULLABLE: int = 2
SR_SUB_STEAL_OBJ: int = 3
SR_SUB_AS_OBJ_BORROW: int = 4
SR_SUB_AS_OBJ_STEAL: int = 5

STORE_MODE_RAW: int = 0
STORE_MODE_BORROW: int = 1
STORE_MODE_DUP: int = 2
STORE_MODE_STEAL_OBJ: int = 3
STORE_MODE_NEW_NULLABLE: int = 4

REC_FIELD_OBJ: int = 0
REC_FIELD_U8: int = 1
REC_FIELD_U16: int = 2
REC_FIELD_U32: int = 3
REC_FIELD_U64: int = 4
REC_FIELD_F32: int = 5
REC_FIELD_INLINE_OBJ: int = 6

RERUN_CALL: int = 0
RERUN_CALL_KW: int = 1
RERUN_CALL_EX: int = 2
RERUN_STORE_ATTR: int = 3
RERUN_STORE_SUBSCR: int = 4
RERUN_BINOP_ADD: int = 5
RERUN_BINOP_MUL: int = 6
RERUN_BINOP_SUB: int = 7
RERUN_BINOP_TRUEDIV: int = 8
RERUN_BINOP_GETITEM: int = 9
RERUN_COMPARE_OP: int = 10
RERUN_LOAD_ATTR_GETTER: int = 11
RERUN_LOAD_ATTR_GENERIC: int = 12
RERUN_CONTAINS_OP: int = 13

CALL_FLAG_OOM_FATAL: int = 0x10
CALL_FLAG_WRAP_SR_STEAL: int = 0x20

DEOPT_TABLE_PLACEHOLDER: int = -0x5044564D  # sentinel replaced with allocated RawWords.addr before QBE


##
# ValRef helpers


def vref(tag: int, idx: int) -> int:
    check.state(0 <= tag <= 7 and 0 <= idx < 0x2000, f'vref out of range: ({tag}, {idx})')
    return (tag << 13) | idx


def vref_loc(idx: int) -> int:
    return vref(VREF_LOC, idx)


def vref_const(idx: int) -> int:
    return vref(VREF_CONST, idx)


def vref_const_borrow(idx: int) -> int:
    return vref(VREF_CONST_BORROW, idx)


def vref_temp(idx: int) -> int:
    return vref(VREF_TEMP, idx)


def vref_local(idx: int) -> int:
    return vref(VREF_LOCAL, idx)


def vref_local_borrow(idx: int) -> int:
    return vref(VREF_LOCAL_BORROW, idx)


def vref_special(spec: int) -> int:
    return vref(VREF_SPECIAL, spec)


def vref_deref_loc(idx: int) -> int:
    return vref(VREF_DEREF_LOC, idx)


V_NULL: int = vref_special(SPEC_NULL)
V_NONE_SR: int = vref_special(SPEC_NONE_SR)
V_TRUE_SR: int = vref_special(SPEC_TRUE_SR)
V_FALSE_SR: int = vref_special(SPEC_FALSE_SR)
V_NO_RESULT: int = vref_special(SPEC_NO_RESULT)
V_DEOPT_SENTINEL: int = vref_special(SPEC_DEOPT_SENTINEL)
V_NONE_OBJ: int = vref_special(SPEC_NONE_OBJ)
V_TRUE_OBJ: int = vref_special(SPEC_TRUE_OBJ)
V_FALSE_OBJ: int = vref_special(SPEC_FALSE_OBJ)
V_FL_DEOPT: int = vref_special(SPEC_FL_DEOPT)
V_FL_RESUME: int = vref_special(SPEC_FL_RESUME)
V_UB_INT_RESUME: int = vref_special(SPEC_UB_INT_RESUME)
V_UB_INT_DEOPT: int = vref_special(SPEC_UB_INT_DEOPT)
V_TSTATE: int = vref_special(SPEC_TSTATE)
V_FRAME: int = vref_special(SPEC_FRAME)
V_TID: int = vref_special(SPEC_TID)
V_SR_NULL: int = vref_special(SPEC_SR_NULL)


##
# Const entries, site programs & flat table builder


@dc.dataclass(frozen=True, slots=True)
class ConstEntry:
    """One 64-bit slot in `PaalDeoptTable.consts[]`, retaining provenance for Vault relocation."""

    value: int
    is_ptr: bool  # True for addresses/stackrefs/helpers/cells; False for raw process-independent u64 immediates
    mir_const: MirConst | None = None  # original MirConst (preserves Vault `RelocConst` if present)


@dc.dataclass(slots=True)
class _SiteMeta:
    site_id: int
    loc_start: int
    n_locs: int
    n_temps: int
    code_off: int
    code_len: int


class SiteProgram:
    """Bytecode builder for one `O.coldmap` site targeting `hir_deopt_vm`."""

    def __init__(self, builder: DeoptTableBuilder, site_id: int) -> None:
        super().__init__()

        self._builder = builder
        self.site_id = site_id
        self.vals: list[MirValue] = []
        self._val_to_loc: dict[MirValue, int] = {}
        self.n_temps: int = 0
        self.buf = bytearray()

    def alloc_tmp(self) -> int:
        idx = self.n_temps
        self.n_temps += 1
        return idx

    def const_u64(self, value: int) -> int:
        if value == 0:
            return V_NULL
        return self._builder.const_u64(value)

    def const_scalar(self, value: int) -> int:
        if value == 0:
            return V_NULL
        return self._builder.const_mir(ScalarConst(value), is_ptr=False)

    def const_addr(self, addr: int, *, borrow_sr: bool = False) -> int:
        if addr == 0 and not borrow_sr:
            return V_NULL
        return self._builder.const_addr(addr, borrow_sr=borrow_sr)

    def val(self, mv: MirValue, *, is_ptr: bool = False) -> int:
        """Encode a MIR value as a `ValRef` (deduplicating Temps in `site.vals`, placing Consts in `consts[]`)."""

        if isinstance(mv, MirConst):
            if mv.value == 0 and type(mv) in (MirConst, ScalarConst) and not is_ptr:
                return V_NULL
            return self._builder.const_mir(mv, is_ptr=is_ptr)
        check.state(isinstance(mv, Temp), f'expected Temp, got {mv!r}')
        idx = self._val_to_loc.get(mv)
        if idx is None:
            idx = len(self.vals)
            self.vals.append(mv)
            self._val_to_loc[mv] = idx
        return vref_loc(idx)

    def deref_loc(self, mv: Temp) -> int:
        """Encode `*(uint64_t*)mv` where `mv` is a `Temp` (e.g. a fast-local `alloc8` slot address)."""

        idx = self._val_to_loc.get(mv)
        if idx is None:
            idx = len(self.vals)
            self.vals.append(mv)
            self._val_to_loc[mv] = idx
        return vref_deref_loc(idx)

    # Low-level packers

    def _u8(self, x: int) -> None:
        self.buf.append(x & 0xFF)

    def _u16(self, x: int) -> None:
        self.buf.extend(U16_STRUCT.pack(x))

    def _i16(self, x: int) -> None:
        self.buf.extend(I16_STRUCT.pack(x))

    def _u32(self, x: int) -> None:
        self.buf.extend(U32_STRUCT.pack(x))

    # Control & context

    def set_ctx(self, v_tstate: int, v_frame: int, v_bytecode: int, nlp: int) -> None:
        if v_tstate == vref_loc(0) and v_frame == vref_loc(1) and v_bytecode == vref_loc(2):
            self._u8(OP_SET_CTX_012)
            self._u16(nlp)
            return
        if v_tstate == vref_loc(0) and v_frame == V_NULL and v_bytecode == V_NULL:
            self._u8(OP_SET_CTX_FL0)
            self._u16(nlp)
            return
        self._u8(OP_SET_CTX)
        self._u16(v_tstate)
        self._u16(v_frame)
        self._u16(v_bytecode)
        self._u16(nlp)

    def mov(self, dst_tmp: int, v_src: int) -> None:
        self._u8(OP_MOV)
        self._u16(dst_tmp)
        self._u16(v_src)

    def jump_placeholder(self) -> int:
        self._u8(OP_JUMP)
        pos = len(self.buf)
        self._i16(0)
        return pos

    def jump_if_zero_placeholder(self, v_cond: int) -> int:
        self._u8(OP_JUMP_IF_ZERO)
        self._u16(v_cond)
        pos = len(self.buf)
        self._i16(0)
        return pos

    def jump_if_nonzero_placeholder(self, v_cond: int) -> int:
        self._u8(OP_JUMP_IF_NONZERO)
        self._u16(v_cond)
        pos = len(self.buf)
        self._i16(0)
        return pos

    def jump_if_eq_i64_placeholder(self, v_a: int, imm16: int) -> int:
        self._u8(OP_JUMP_IF_EQ_I64)
        self._u16(v_a)
        self._i16(imm16)
        pos = len(self.buf)
        self._i16(0)
        return pos

    def patch_jump(self, pos: int, target: int | None = None) -> None:
        dst = len(self.buf) if target is None else target
        rel = dst - (pos + 2)
        check.state(-32768 <= rel <= 32767, f'jump offset out of range: {rel}')
        I16_STRUCT.pack_into(self.buf, pos, rel)

    def ret(self, v_ret: int) -> None:
        self._u8(OP_RETURN)
        self._u16(v_ret)

    # Boxing, stackrefs & memory

    def box_int(self, v_i64: int, *, as_sr: bool = True, dst_tmp: int | None = None) -> int:
        dst = self.alloc_tmp() if dst_tmp is None else dst_tmp
        self._u8(OP_BOX_INT)
        self._u16(dst)
        self._u16(v_i64)
        self._u8(1 if as_sr else 0)
        return vref_temp(dst)

    def box_float(self, v_f64: int, *, as_sr: bool = True, dst_tmp: int | None = None) -> int:
        dst = self.alloc_tmp() if dst_tmp is None else dst_tmp
        self._u8(OP_BOX_FLOAT)
        self._u16(dst)
        self._u16(v_f64)
        self._u8(1 if as_sr else 0)
        return vref_temp(dst)

    def box_bool(self, v_flag: int, *, as_sr: bool = True, dst_tmp: int | None = None) -> int:
        dst = self.alloc_tmp() if dst_tmp is None else dst_tmp
        self._u8(OP_BOX_BOOL)
        self._u16(dst)
        self._u16(v_flag)
        self._u8(1 if as_sr else 0)
        return vref_temp(dst)

    def sr_op(self, v_src: int, subop: int, *, dst_tmp: int | None = None) -> int:
        dst = self.alloc_tmp() if dst_tmp is None else dst_tmp
        self._u8(OP_SR_OP)
        self._u16(dst)
        self._u16(v_src)
        self._u8(subop)
        return vref_temp(dst)

    def store_mem_u64(self, v_addr: int, v_val: int) -> None:
        self._u8(OP_STORE_MEM_U64)
        self._u16(v_addr)
        self._u16(v_val)

    def store_mem_i64_imm(self, v_addr: int, imm16: int) -> None:
        self._u8(OP_STORE_MEM_I64_IMM)
        self._u16(v_addr)
        self._i16(imm16)

    # Framed locals & operand stack

    def flush_local_int(self, local_idx: int, v_i64: int, v_live: int = VREF_NONE) -> None:
        self._u8(OP_FLUSH_LOCAL_INT)
        self._u16(local_idx)
        self._u16(v_i64)
        self._u16(v_live)

    def flush_local_float(self, local_idx: int, v_f64: int, v_live: int = VREF_NONE) -> None:
        self._u8(OP_FLUSH_LOCAL_FLOAT)
        self._u16(local_idx)
        self._u16(v_f64)
        self._u16(v_live)

    def flush_local_sr(self, local_idx: int, v_sr: int) -> None:
        self._u8(OP_FLUSH_LOCAL_SR)
        self._u16(local_idx)
        self._u16(v_sr)

    def store_frame(self, slot_idx: int, v_val: int, mode: int = STORE_MODE_RAW) -> None:
        self._u8(OP_STORE_FRAME)
        self._u16(slot_idx)
        self._u16(v_val)
        self._u8(mode)

    def set_sp_ip(self, *, depth: int | None = None, ip_off: int | None = None) -> None:
        flags = (1 if depth is not None else 0) | (2 if ip_off is not None else 0)
        if not flags:
            return
        self._u8(OP_SET_SP_IP)
        self._u16(0 if depth is None else depth)
        self._u32(0 if ip_off is None else ip_off)
        self._u8(flags)

    # Virtual object materialization

    def mat_tuple(self, args: ta.Sequence[int], *, dst_tmp: int | None = None) -> int:
        dst = self.alloc_tmp() if dst_tmp is None else dst_tmp
        self._u8(OP_MAT_TUPLE)
        self._u16(dst)
        self._u16(len(args))
        for a in args:
            self._u16(a)
        return vref_temp(dst)

    def mat_list(self, args: ta.Sequence[int], *, dst_tmp: int | None = None) -> int:
        dst = self.alloc_tmp() if dst_tmp is None else dst_tmp
        self._u8(OP_MAT_LIST)
        self._u16(dst)
        self._u16(len(args))
        for a in args:
            self._u16(a)
        return vref_temp(dst)

    def mat_dict(self, kv_args: ta.Sequence[int], *, dst_tmp: int | None = None) -> int:
        check.state(len(kv_args) % 2 == 0)
        dst = self.alloc_tmp() if dst_tmp is None else dst_tmp
        self._u8(OP_MAT_DICT)
        self._u16(dst)
        self._u16(len(kv_args) // 2)
        for a in kv_args:
            self._u16(a)
        return vref_temp(dst)

    def mat_bound_method(self, v_func: int, v_self: int, *, dst_tmp: int | None = None) -> int:
        dst = self.alloc_tmp() if dst_tmp is None else dst_tmp
        self._u8(OP_MAT_BOUND_METHOD)
        self._u16(dst)
        self._u16(v_func)
        self._u16(v_self)
        return vref_temp(dst)

    def mat_func(
            self,
            v_code: int,
            v_fobj: int,
            cells: ta.Sequence[int],
            *,
            dst_tmp: int | None = None,
    ) -> int:
        dst = self.alloc_tmp() if dst_tmp is None else dst_tmp
        self._u8(OP_MAT_FUNC)
        self._u16(dst)
        self._u16(v_code)
        self._u16(v_fobj)
        self._u16(len(cells))
        for vc in cells:
            self._u16(vc)
        return vref_temp(dst)

    def mat_record_alloc(
            self,
            v_cls: int,
            fields: ta.Sequence[tuple[int, int, int]],
            *,
            dst_tmp: int | None = None,
    ) -> int:
        dst = self.alloc_tmp() if dst_tmp is None else dst_tmp
        self._u8(OP_MAT_RECORD_ALLOC)
        self._u16(dst)
        self._u16(v_cls)
        self._u16(len(fields))
        for off, kind, va in fields:
            self._u16(off)
            self._u8(kind)
            self._u16(va)
        return vref_temp(dst)

    def mat_record_ctor(
            self,
            v_helper: int,
            v_callee: int,
            v_stores_addr: int,
            field_args: ta.Sequence[int],
            *,
            dst_tmp: int | None = None,
    ) -> int:
        dst = self.alloc_tmp() if dst_tmp is None else dst_tmp
        self._u8(OP_MAT_RECORD_CTOR)
        self._u16(dst)
        self._u16(v_helper)
        self._u16(v_callee)
        self._u16(v_stores_addr)
        self._u16(len(field_args))
        for a in field_args:
            self._u16(a)
        return vref_temp(dst)

    # Closing, locks, refills, checks

    def xclose(self, v_sr: int) -> None:
        self._u8(OP_XCLOSE)
        self._u16(v_sr)

    def xclose_many(self, v_srs: ta.Sequence[int]) -> None:
        if not v_srs:
            return
        if len(v_srs) == 1:
            self.xclose(v_srs[0])
            return
        self._u8(OP_XCLOSE_MANY)
        self._u16(len(v_srs))
        for v in v_srs:
            self._u16(v)

    def close_slots(self, start_slot: int, count: int) -> None:
        if count <= 0:
            return
        self._u8(OP_CLOSE_SLOTS)
        self._u16(start_slot)
        self._u16(count)

    def unlock_arrays(
            self,
            v_lock_buf: int,
            n_locks: int,
            v_cache_buf: int,
            n_caches: int,
            v_clear_fn: int,
    ) -> None:
        if n_locks <= 0 and n_caches <= 0:
            return
        self._u8(OP_UNLOCK_ARRAYS)
        self._u16(v_lock_buf)
        self._u16(n_locks)
        self._u16(v_cache_buf)
        self._u16(n_caches)
        self._u16(v_clear_fn)

    def refill_global(self, v_globals: int, v_builtins: int, v_name: int, v_cell: int) -> None:
        self._u8(OP_REFILL_GLOBAL)
        self._u16(v_globals)
        self._u16(v_builtins)
        self._u16(v_name)
        self._u16(v_cell)

    def check_frame_or_deps(
            self,
            *,
            check_frame_obj: bool,
            v_dep_valid: int = VREF_NONE,
            dst_tmp: int | None = None,
    ) -> int:
        dst = self.alloc_tmp() if dst_tmp is None else dst_tmp
        flags = (1 if check_frame_obj else 0) | (2 if v_dep_valid != VREF_NONE else 0)
        self._u8(OP_CHECK_FRAME_OR_DEPS)
        self._u16(dst)
        self._u16(v_dep_valid)
        self._u8(flags)
        return vref_temp(dst)

    def inc_py_rec_depth(self) -> None:
        self._u8(OP_INC_PY_REC_DEPTH)

    def xclose_ptr(self, v_ptr: int) -> None:
        self._u8(OP_XCLOSE_PTR)
        self._u16(v_ptr)

    # Generic helper call

    def call_helper(
            self,
            v_fn: int,
            args: ta.Sequence[int],
            *,
            want_result: bool = False,
            oom_fatal: bool = False,
            wrap_sr_steal: bool = False,
            dst_tmp: int | None = None,
    ) -> int:
        nargs = len(args)
        check.state(0 <= nargs <= 6, f'unsupported nargs: {nargs}')
        if want_result or dst_tmp is not None:
            dst = self.alloc_tmp() if dst_tmp is None else dst_tmp
            out = vref_temp(dst)
        else:
            dst = VREF_NONE
            out = VREF_NONE
        flags_nargs = nargs | (CALL_FLAG_OOM_FATAL if oom_fatal else 0) | (
            CALL_FLAG_WRAP_SR_STEAL if wrap_sr_steal else 0
        )
        self._u8(OP_CALL_HELPER)
        self._u16(dst)
        self._u16(v_fn)
        self._u8(flags_nargs)
        for a in args:
            self._u16(a)
        return out

    # Spliced callees & frameless

    def note_resume(self, v_callee_cs: int, callee_off: int) -> None:
        self._u8(OP_NOTE_RESUME)
        self._u16(v_callee_cs)
        self._u32(callee_off)

    def rerun_call(
            self,
            kind: int,
            base_depth: int,
            window: int,
            oparg: int = 0,
            *,
            v_e0: int = V_NULL,
            v_e1: int = V_NULL,
            v_e2: int = V_NULL,
            dst_tmp: int | None = None,
    ) -> int:
        dst = self.alloc_tmp() if dst_tmp is None else dst_tmp
        self._u8(OP_RERUN_CALL)
        self._u16(dst)
        self._u8(kind)
        self._u16(base_depth)
        self._u16(window)
        self._u32(oparg)
        self._u16(v_e0)
        self._u16(v_e1)
        self._u16(v_e2)
        return vref_temp(dst)

    def push_callee_frame(
            self,
            v_prev_frame: int,
            v_func: int,
            v_shape: int,
            vals: ta.Sequence[int],
            *,
            dst_tmp: int | None = None,
    ) -> int:
        dst = self.alloc_tmp() if dst_tmp is None else dst_tmp
        self._u8(OP_PUSH_CALLEE_FRAME)
        self._u16(dst)
        self._u16(v_prev_frame)
        self._u16(v_func)
        self._u16(v_shape)
        self._u16(len(vals))
        for v in vals:
            self._u16(v)
        return vref_temp(dst)

    def finish_pushed(
            self,
            v_ck_frame: int,
            v_result: int,
            *,
            pops: int = 0,
            flags: int = 0,
            levels: ta.Sequence[tuple[int, int]],
            drops: ta.Sequence[int] = (),
            dst_tmp: int | None = None,
    ) -> int:
        dst = self.alloc_tmp() if dst_tmp is None else dst_tmp
        self._u8(OP_FINISH_PUSHED)
        self._u16(dst)
        self._u16(v_ck_frame)
        self._u16(v_result)
        self._u16(pops)
        self._u8(flags)
        self._u8(len(levels))
        for v_off, v_ci in levels:
            self._u16(v_off)
            self._u16(v_ci)
        self._u16(len(drops))
        for d in drops:
            self._u16(d)
        return vref_temp(dst)

    def leave_callee(
            self,
            v_ck_frame: int,
            v_entry_breaker: int,
            flags: int,
            *,
            dst_tmp: int | None = None,
    ) -> int:
        dst = self.alloc_tmp() if dst_tmp is None else dst_tmp
        self._u8(OP_LEAVE_CALLEE)
        self._u16(dst)
        self._u16(v_ck_frame)
        self._u16(v_entry_breaker)
        self._u8(flags)
        return vref_temp(dst)

    def fl_push_deopt(
            self,
            v_func: int,
            v_shape: int,
            v_next_off: int,
            v_pending_drop: int,
            vals: ta.Sequence[int],
    ) -> None:
        self._u8(OP_FL_PUSH_DEOPT)
        self._u16(v_func)
        self._u16(v_shape)
        self._u16(v_next_off)
        self._u16(v_pending_drop)
        self._u16(len(vals))
        for v in vals:
            self._u16(v)


class DeoptTableBuilder:
    """Builds a single flat `PaalDeoptTable` covering all cold sites in one compiled function."""

    def __init__(self) -> None:
        super().__init__()

        self._consts: list[ConstEntry] = []
        self._const_idx: dict[tuple[ta.Any, ...], int] = {}
        self._sites: list[_SiteMeta] = []
        self._code = bytearray()
        self._code_dedup: dict[bytes, int] = {}
        self._total_locs: int = 0
        self._rw: _rt.RawWords | None = None
        self._wide_rw: _rt.RawWords | None = None
        self._locs_off: int = 0
        self._total_bytes: int = 0

    @property
    def has_sites(self) -> bool:
        return bool(self._sites)

    @property
    def n_sites(self) -> int:
        return len(self._sites)

    @property
    def n_locs(self) -> int:
        return self._total_locs

    @property
    def const_entries(self) -> list[ConstEntry]:
        return self._consts

    @property
    def raw_words(self) -> _rt.RawWords | None:
        return self._rw

    @property
    def wide_raw_words(self) -> _rt.RawWords | None:
        return self._wide_rw

    @property
    def keepalive(self) -> _rt.RawWords | tuple[_rt.RawWords, _rt.RawWords] | None:
        if self._rw is None:
            return None
        if self._wide_rw is not None:
            return (self._rw, self._wide_rw)
        return self._rw

    @property
    def table_bytes(self) -> int:
        return self._total_bytes + (self._wide_rw.nwords * 8 if self._wide_rw is not None else 0)

    def _add_const(self, value: int, *, is_ptr: bool, mir_const: MirConst | None = None) -> int:
        uval = value & 0xFFFFFFFFFFFFFFFF
        slot = getattr(mir_const, 'slot', None) if mir_const is not None else None
        # An unclassified constant must still be audited even when its bits match a proven scalar.
        key = (uval, is_ptr, slot, isinstance(mir_const, ScalarConst))
        idx = self._const_idx.get(key)
        if idx is None:
            idx = len(self._consts)
            check.state(idx < 0x2000, f'too many deopt table constants: {idx}')
            self._consts.append(ConstEntry(uval, is_ptr, mir_const))
            self._const_idx[key] = idx
        return idx

    def const_u64(self, value: int) -> int:
        return vref_const(self._add_const(value, is_ptr=False))

    def const_addr(self, addr: int, *, borrow_sr: bool = False) -> int:
        idx = self._add_const(addr, is_ptr=True)
        return vref_const_borrow(idx) if borrow_sr else vref_const(idx)

    def const_mir(self, mc: MirConst, *, is_ptr: bool = False) -> int:
        has_slot = getattr(mc, 'slot', None) is not None
        idx = self._add_const(mc.value, is_ptr=(is_ptr or has_slot), mir_const=mc)
        return vref_const(idx)

    def new_site(self) -> SiteProgram:
        return SiteProgram(self, len(self._sites))

    def finish_site(self, prog: SiteProgram) -> tuple[int, tuple[MirValue, ...]]:
        check.state(prog.site_id == len(self._sites), 'sites must finish in allocation order')
        loc_start = self._total_locs
        n_locs = len(prog.vals)
        self._total_locs += n_locs
        code_bytes = bytes(prog.buf)
        code_len = len(code_bytes)
        code_off = self._code_dedup.get(code_bytes)
        if code_off is None:
            code_off = len(self._code)
            self._code.extend(code_bytes)
            self._code_dedup[code_bytes] = code_off
        self._sites.append(_SiteMeta(
            site_id=prog.site_id,
            loc_start=loc_start,
            n_locs=n_locs,
            n_temps=prog.n_temps,
            code_off=code_off,
            code_len=code_len,
        ))
        return prog.site_id, tuple(prog.vals)

    def _layout_offsets(self) -> tuple[int, int, int, int]:
        n_consts = len(self._consts)
        n_sites = len(self._sites)
        n_locs = self._total_locs
        sites_off = HEADER_STRUCT.size + n_consts * 8
        locs_off = sites_off + n_sites * SITE_STRUCT.size
        code_off = locs_off + n_locs * LOC_STRUCT.size
        total_bytes = ((code_off + len(self._code) + 7) // 8) * 8
        return sites_off, locs_off, code_off, total_bytes

    def pack_sites_bytes(self) -> bytes:
        buf = bytearray(len(self._sites) * SITE_STRUCT.size)
        for i, sm in enumerate(self._sites):
            SITE_STRUCT.pack_into(
                buf,
                i * SITE_STRUCT.size,
                sm.loc_start,
                sm.code_off,
                sm.n_locs,
                sm.n_temps,
            )
        return bytes(buf)

    def pack_code_bytes(self) -> bytes:
        return bytes(self._code)

    def allocate_raw_words(self) -> _rt.RawWords:
        """
        Allocate the final fixed-address `_rt.RawWords` BEFORE QBE assembly and populate header, `consts[]`,
        `sites[]`, and `code[]`. `locs[]` is patched in place right after QBE via `patch_locs(stackmaps)`.
        """

        check.state(self._rw is None, 'allocate_raw_words already called')
        sites_off, locs_off, code_off, total_bytes = self._layout_offsets()
        self._locs_off = locs_off
        self._total_bytes = total_bytes
        rw = _rt.RawWords(total_bytes // 8)

        hdr = HEADER_STRUCT.pack(
            DEOPT_MAGIC,
            DEOPT_VERSION,
            len(self._consts),
            len(self._sites),
            self._total_locs,
            len(self._code),
            sites_off,
            locs_off,
            code_off,
            0,
            0,
        )
        rw.write_bytes(0, hdr)
        if self._consts:
            cbuf = bytearray(len(self._consts) * 8)
            for i, ce in enumerate(self._consts):
                U64_STRUCT.pack_into(cbuf, i * 8, ce.value)
            rw.write_bytes(HEADER_STRUCT.size, cbuf)
        if self._sites:
            rw.write_bytes(sites_off, self.pack_sites_bytes())
        if self._code:
            rw.write_bytes(code_off, self._code)

        self._rw = rw
        return rw

    @staticmethod
    def _pack_loc_word(kind: int, cls: int, sval: int) -> int:
        check.state(_S27_MIN <= sval <= _S27_MAX, f'deopt loc value out of s27 range: {sval}')
        return ((sval & 0x7FFFFFF) << 5) | ((kind & 7) << 2) | (cls & 3)

    def _pack_locs_and_wide(self, stackmaps: ta.Mapping[int, ta.Sequence[StackMapLoc]]) -> tuple[bytes, list[int]]:
        """Pack compact 4-byte `PaalDeoptLoc`s and collect any wide (>s27) QBE-folded constants."""

        buf = bytearray(self._total_locs * LOC_STRUCT.size)
        wide: list[int] = []
        wide_idx: dict[int, int] = {}
        undef_word = self._pack_loc_word(LOC_UNDEF, 1, 0)

        for sm in self._sites:
            locs = stackmaps.get(sm.site_id)
            if locs is None:
                for j in range(sm.n_locs):
                    LOC_STRUCT.pack_into(buf, (sm.loc_start + j) * LOC_STRUCT.size, undef_word)
                continue
            check.state(len(locs) == sm.n_locs, f'site {sm.site_id}: {len(locs)} != {sm.n_locs}')
            for j, loc in enumerate(locs):
                if loc.kind == LOC_CONST:
                    u64 = loc.val & 0xFFFFFFFFFFFFFFFF
                    s64 = u64 - (1 << 64) if u64 >= (1 << 63) else u64
                    if _S27_MIN <= s64 <= _S27_MAX:
                        word = self._pack_loc_word(LOC_CONST, loc.cls, s64)
                    else:
                        wi = wide_idx.get(u64)
                        if wi is None:
                            wi = len(wide)
                            wide.append(u64)
                            wide_idx[u64] = wi
                        word = self._pack_loc_word(LOC_CONST_WIDE, loc.cls, wi)
                else:
                    word = self._pack_loc_word(loc.kind, loc.cls, loc.val)
                LOC_STRUCT.pack_into(buf, (sm.loc_start + j) * LOC_STRUCT.size, word)
        return bytes(buf), wide

    def pack_locs_bytes(self, stackmaps: ta.Mapping[int, ta.Sequence[StackMapLoc]]) -> bytes:
        """
        Pack resolved QBE `StackMapLoc`s (4 bytes each) for Vault serialization.
        If any QBE-folded constant exceeds signed 27 bits, append an 8-byte-aligned trailing `wide_consts[]`
        array directly to `locs_bytes` so `DeoptTableSpec` carries everything in one self-contained blob.
        """

        loc_data, wide = self._pack_locs_and_wide(stackmaps)
        if not wide:
            return loc_data
        pad_len = (-len(loc_data)) & 7
        out = bytearray(len(loc_data) + pad_len + len(wide) * 8)
        out[:len(loc_data)] = loc_data
        base = len(loc_data) + pad_len
        for i, v in enumerate(wide):
            U64_STRUCT.pack_into(out, base + i * 8, v)
        return bytes(out)

    def patch_locs(self, stackmaps: ta.Mapping[int, ta.Sequence[StackMapLoc]]) -> bytes:
        """Patch resolved QBE stackmap locations into the allocated `_rt.RawWords` and return full `locs_bytes`."""

        loc_data, wide = self._pack_locs_and_wide(stackmaps)
        if self._rw is not None:
            if loc_data:
                self._rw.write_bytes(self._locs_off, loc_data)
            if wide:
                wrw = _rt.RawWords(len(wide))
                for i, v in enumerate(wide):
                    wrw.write_u64(i, v)
                self._wide_rw = wrw
                self._rw.write_u64(5, wrw.addr)  # offset 40 == PaalDeoptHeader.wide_ptr
        if not wide:
            return loc_data
        pad_len = (-len(loc_data)) & 7
        out = bytearray(len(loc_data) + pad_len + len(wide) * 8)
        out[:len(loc_data)] = loc_data
        base = len(loc_data) + pad_len
        for i, v in enumerate(wide):
            U64_STRUCT.pack_into(out, base + i * 8, v)
        return bytes(out)

    @staticmethod
    def materialize_raw_words(
            const_values: ta.Sequence[int],
            n_sites: int,
            n_locs: int,
            sites_bytes: bytes,
            locs_bytes: bytes,
            code_bytes: bytes,
    ) -> _rt.RawWords:
        """Materialize a Vault `DeoptTableSpec` with freshly resolved `consts[]` into a live `_rt.RawWords`."""

        n_consts = len(const_values)
        sites_off = HEADER_STRUCT.size + n_consts * 8
        locs_off = sites_off + n_sites * SITE_STRUCT.size
        # Align `locs_off` to 8 bytes if `locs_bytes` carries trailing 8-byte-aligned `wide_consts[]`.
        raw_locs_len = n_locs * LOC_STRUCT.size
        has_wide = len(locs_bytes) > raw_locs_len
        if has_wide:
            locs_off = ((locs_off + 7) // 8) * 8
            wide_off = locs_off + ((raw_locs_len + 7) // 8) * 8
        else:
            wide_off = 0
        code_off = locs_off + len(locs_bytes)
        total_bytes = ((code_off + len(code_bytes) + 7) // 8) * 8

        rw = _rt.RawWords(total_bytes // 8)
        hdr = HEADER_STRUCT.pack(
            DEOPT_MAGIC,
            DEOPT_VERSION,
            n_consts,
            n_sites,
            n_locs,
            len(code_bytes),
            sites_off,
            locs_off,
            code_off,
            wide_off,
            0,
        )
        rw.write_bytes(0, hdr)
        if n_consts:
            cbuf = bytearray(n_consts * 8)
            for i, v in enumerate(const_values):
                U64_STRUCT.pack_into(cbuf, i * 8, v & 0xFFFFFFFFFFFFFFFF)
            rw.write_bytes(HEADER_STRUCT.size, cbuf)
        if sites_bytes:
            rw.write_bytes(sites_off, sites_bytes)
        if locs_bytes:
            rw.write_bytes(locs_off, locs_bytes)
        if code_bytes:
            rw.write_bytes(code_off, code_bytes)
        return rw
