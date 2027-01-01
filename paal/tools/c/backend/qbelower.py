"""Direct lowering from `paal.tools.c`'s mid-level C-IR (`IrModule`) into `paal.qbe.il.Record` streams."""
import struct
import typing as ta

from ....asm.arches import Arch
from ....qbe.frontend import il
from ....qbe.ir.ops import O
from ....utils import check
from ..configs import SymbolVisibility
from ..errors import CodeGenError
from ..ir import AggType
from ..ir import Alloca
from ..ir import AtomicCas
from ..ir import AtomicFence
from ..ir import AtomicLoad
from ..ir import AtomicRmw
from ..ir import AtomicRmwKind
from ..ir import AtomicStore
from ..ir import BinOp
from ..ir import BinOpKind
from ..ir import Blit
from ..ir import Branch
from ..ir import Call
from ..ir import Cast
from ..ir import CmpOp
from ..ir import CmpPred
from ..ir import Copy
from ..ir import DataBytes
from ..ir import DataFloat
from ..ir import DataInt
from ..ir import DataItem
from ..ir import DataSymRef
from ..ir import DataZero
from ..ir import DbgLoc
from ..ir import DynAlloca
from ..ir import FloatConst
from ..ir import IntConst
from ..ir import IrBlock
from ..ir import IrFunction
from ..ir import IrGlobal
from ..ir import IrInst
from ..ir import IrModule
from ..ir import IrType
from ..ir import IrTypeDef
from ..ir import IrValue
from ..ir import Jump
from ..ir import Linkage
from ..ir import Load
from ..ir import MemoryOrder
from ..ir import Phi
from ..ir import PtrAdd
from ..ir import ReadTp
from ..ir import Reg
from ..ir import Return
from ..ir import ScalarKind
from ..ir import ScalarType
from ..ir import Store
from ..ir import Switch
from ..ir import SymAddr
from ..ir import UnaryOp
from ..ir import UnaryOpKind
from ..ir import Unreachable
from ..ir import VaArg
from ..ir import VaStart
from ..ir import ZeroMem


##


def _qbe_base_cls(ty: IrType) -> il.ClsSpec:
    if isinstance(ty, AggType):
        return il.Agg(ty.name)
    st = check.isinstance(ty, ScalarType)
    k = st.kind
    if k in (ScalarKind.I8, ScalarKind.U8, ScalarKind.I16, ScalarKind.U16, ScalarKind.I32, ScalarKind.U32):
        return il.Cls.W
    if k in (ScalarKind.I64, ScalarKind.U64, ScalarKind.PTR):
        return il.Cls.L
    if k is ScalarKind.F32:
        return il.Cls.S
    if k is ScalarKind.F64:
        return il.Cls.D
    raise CodeGenError(f'no QBE base class for {ty!r}')


def _qbe_abi_cls(ty: IrType) -> il.ClsSpec:
    """QBE parameter/argument/return ABI class (preserving sub-word signed/unsigned classes)."""

    if isinstance(ty, AggType):
        return il.Agg(ty.name)
    st = check.isinstance(ty, ScalarType)
    k = st.kind
    if k is ScalarKind.I8:
        return il.Cls.SB
    if k is ScalarKind.U8:
        return il.Cls.UB
    if k is ScalarKind.I16:
        return il.Cls.SH
    if k is ScalarKind.U16:
        return il.Cls.UH
    return _qbe_base_cls(ty)


def _qbe_field_size(ty: IrType) -> il.Size | il.Agg:
    if isinstance(ty, AggType):
        return il.Agg(ty.name)
    st = check.isinstance(ty, ScalarType)
    k = st.kind
    if k in (ScalarKind.I8, ScalarKind.U8):
        return il.Size.B
    if k in (ScalarKind.I16, ScalarKind.U16):
        return il.Size.H
    if k in (ScalarKind.I32, ScalarKind.U32):
        return il.Size.W
    if k in (ScalarKind.I64, ScalarKind.U64, ScalarKind.PTR):
        return il.Size.L
    if k is ScalarKind.F32:
        return il.Size.S
    if k is ScalarKind.F64:
        return il.Size.D
    raise CodeGenError(f'invalid aggregate field type: {ty!r}')


def _qbe_load_op(ty: ScalarType) -> int:
    k = ty.kind
    if k is ScalarKind.I8:
        return O.loadsb
    if k is ScalarKind.U8:
        return O.loadub
    if k is ScalarKind.I16:
        return O.loadsh
    if k is ScalarKind.U16:
        return O.loaduh
    if k is ScalarKind.I32:
        return O.loadsw
    if k is ScalarKind.U32:
        return O.loaduw
    return O.load


def _qbe_store_op(ty: ScalarType) -> int:
    k = ty.kind
    if k in (ScalarKind.I8, ScalarKind.U8):
        return O.storeb
    if k in (ScalarKind.I16, ScalarKind.U16):
        return O.storeh
    if k in (ScalarKind.I32, ScalarKind.U32):
        return O.storew
    if k in (ScalarKind.I64, ScalarKind.U64, ScalarKind.PTR):
        return O.storel
    if k is ScalarKind.F32:
        return O.stores
    if k is ScalarKind.F64:
        return O.stored
    raise CodeGenError(f'cannot store type {ty!r}')


def _qbe_ext_op(ty: ScalarType) -> int | None:
    k = ty.kind
    if k is ScalarKind.I8:
        return O.extsb
    if k is ScalarKind.U8:
        return O.extub
    if k is ScalarKind.I16:
        return O.extsh
    if k is ScalarKind.U16:
        return O.extuh
    if k is ScalarKind.I32:
        return O.extsw
    if k is ScalarKind.U32:
        return O.extuw
    return None


def _qbe_cmp_op(pred: CmpPred, ty: ScalarType) -> int:
    k = ty.kind
    if k is ScalarKind.F32:
        return {
            CmpPred.EQ: O.ceqs,
            CmpPred.NE: O.cnes,
            CmpPred.LT: O.clts,
            CmpPred.LE: O.cles,
            CmpPred.GT: O.cgts,
            CmpPred.GE: O.cges,
        }[pred]
    if k is ScalarKind.F64:
        return {
            CmpPred.EQ: O.ceqd,
            CmpPred.NE: O.cned,
            CmpPred.LT: O.cltd,
            CmpPred.LE: O.cled,
            CmpPred.GT: O.cgtd,
            CmpPred.GE: O.cged,
        }[pred]
    wide = k in (ScalarKind.I64, ScalarKind.U64, ScalarKind.PTR)
    signed = ty.is_signed
    if pred is CmpPred.EQ:
        return O.ceql if wide else O.ceqw
    if pred is CmpPred.NE:
        return O.cnel if wide else O.cnew
    if wide:
        if signed:
            return {CmpPred.LT: O.csltl, CmpPred.LE: O.cslel, CmpPred.GT: O.csgtl, CmpPred.GE: O.csgel}[pred]
        return {CmpPred.LT: O.cultl, CmpPred.LE: O.culel, CmpPred.GT: O.cugtl, CmpPred.GE: O.cugel}[pred]
    if signed:
        return {CmpPred.LT: O.csltw, CmpPred.LE: O.cslew, CmpPred.GT: O.csgtw, CmpPred.GE: O.csgew}[pred]
    return {CmpPred.LT: O.cultw, CmpPred.LE: O.culew, CmpPred.GT: O.cugtw, CmpPred.GE: O.cugew}[pred]


def _to_s64(val: int) -> int:
    raw = val & 0xFFFFFFFFFFFFFFFF
    return raw - 0x10000000000000000 if raw >= 0x8000000000000000 else raw


def _qbe_data_size(nbytes: int) -> il.Size:
    if nbytes == 1:
        return il.Size.B
    if nbytes == 2:
        return il.Size.H
    if nbytes == 4:
        return il.Size.W
    if nbytes == 8:
        return il.Size.L
    raise CodeGenError(f'unsupported data item byte size: {nbytes}')


def _escape_qbe_ascii(chunk: bytes) -> str:
    out = ['"']
    for b in chunk:
        if b == 92:
            out.append('\\\\')
        elif b == 34:
            out.append('\\"')
        elif 32 <= b <= 126:
            out.append(chr(b))
        else:
            out.append(f'\\x{b:02x}')
    out.append('"')
    return ''.join(out)


class IrToQbeLowerer:
    """Translates an `IrModule` directly into a stream of `paal.qbe.il.Record`s (zero text round-trip)."""

    def __init__(self) -> None:
        super().__init__()

        self._tmp_idx = 0
        self._lbl_idx = 0
        self._arch: Arch = Arch.AMD64
        self._pic = False
        self._interposable: frozenset[str] = frozenset()
        self._allow_memset_call = True
        self._allow_memcpy_call = True
        self._cur_fn_name = ''
        self._cas_pair_tmp: str | None = None
        self._cur_lbl: str = ''
        self._exit_labels: dict[str, str] = {}
        self._orig_phi_indices: set[int] = set()
        self._unreachable_labels: set[str] = set()

    def lower(
            self,
            mod: IrModule,
            *,
            pic: bool = False,
            allow_memset_call: bool = True,
            allow_memcpy_call: bool = True,
    ) -> tuple[il.Record, ...]:
        self._arch = mod.target.arch
        self._pic = pic
        self._allow_memset_call = allow_memset_call
        self._allow_memcpy_call = allow_memcpy_call
        is_darwin = mod.target.symbol_prefix == '_'
        if pic and not is_darwin:
            # In ELF shared objects (`-fPIC`), defined symbols with default visibility and external/weak/common
            # linkage are interposable at runtime and must be addressed through the GOT (never PC32).
            interposable: set[str] = set()
            for g in mod.globals_:
                if (
                        g.linkage in (Linkage.EXTERNAL, Linkage.WEAK, Linkage.COMMON)
                        and g.visibility is not SymbolVisibility.HIDDEN
                ):
                    interposable.add(g.name)
            for fn in mod.functions:
                if fn.linkage in (Linkage.EXTERNAL, Linkage.WEAK) and fn.visibility is not SymbolVisibility.HIDDEN:
                    interposable.add(fn.name)
            self._interposable = frozenset(interposable)
        else:
            self._interposable = frozenset()
        recs: list[il.Record] = []
        has_dbg = any(
            isinstance(inst, DbgLoc)
            for fn in mod.functions
            for blk in fn.blocks
            for inst in blk.insts
        )
        if has_dbg:
            esc_name = mod.name.replace('\\', '\\\\').replace('"', '\\"')
            recs.append(il.DbgFile(f'"{esc_name}"'))
        for td in mod.typedefs:
            recs.append(self._lower_typedef(td))
        for g in mod.globals_:
            recs.extend(self._lower_global(g, mod))
        for fn in mod.functions:
            recs.extend(self._lower_function(fn))

        ctors = sorted(
            (fn for fn in mod.functions if fn.is_constructor),
            key=lambda fn: (fn.constructor_priority is None, fn.constructor_priority or 0),
        )
        for fn in ctors:
            if is_darwin:
                sec = '"__DATA,__mod_init_func"'
            elif fn.constructor_priority is not None:
                sec = f'".init_array.{fn.constructor_priority:05d}"'
            else:
                sec = '".init_array"'
            recs.append(il.DataBegin(
                name=f'__paal_ctor_{fn.name}',
                align=8,
                linkage=il.Linkage(export=False, section=sec),
            ))
            recs.append(il.DataItem(il.Size.L, il.SymRef(fn.name, 0)))
            recs.append(il.DataEnd())

        dtors = sorted(
            (fn for fn in mod.functions if fn.is_destructor),
            key=lambda fn: (fn.destructor_priority is None, fn.destructor_priority or 0),
        )
        for fn in dtors:
            if is_darwin:
                sec = '"__DATA,__mod_term_func"'
            elif fn.destructor_priority is not None:
                sec = f'".fini_array.{fn.destructor_priority:05d}"'
            else:
                sec = '".fini_array"'
            recs.append(il.DataBegin(
                name=f'__paal_dtor_{fn.name}',
                align=8,
                linkage=il.Linkage(export=False, section=sec),
            ))
            recs.append(il.DataItem(il.Size.L, il.SymRef(fn.name, 0)))
            recs.append(il.DataEnd())
        return tuple(recs)

    def _fresh_tmp(self) -> str:
        idx = self._tmp_idx
        self._tmp_idx += 1
        return f'_q{idx}'

    def _fresh_lbl(self, prefix: str = 'ql') -> str:
        idx = self._lbl_idx
        self._lbl_idx += 1
        return f'{prefix}{idx}'

    def _lower_typedef(self, td: IrTypeDef) -> il.TypeDef:
        qbe_align = min(td.align, 16)
        if td.is_union:
            if td.variants:
                qvariants = tuple(
                    tuple(il.TypeField(_qbe_field_size(f.ty), f.count) for f in v)
                    for v in td.variants
                )
                if self._arch is Arch.AMD64 and 8 < td.size <= 16 and len(td.variants) == 1:
                    raw_sz = sum(f.ty.byte_size * f.count for f in td.variants[0] if isinstance(f.ty, ScalarType))
                    if raw_sz <= 8:
                        qbe_align = 16
                return il.TypeDef(name=td.name, variants=qvariants, align=qbe_align, union=True)
            return il.TypeDef(name=td.name, align=qbe_align, dark_size=max(1, td.size))
        if not td.fields:
            return il.TypeDef(name=td.name, align=qbe_align, dark_size=max(1, td.size))
        fields = tuple(il.TypeField(_qbe_field_size(f.ty), f.count) for f in td.fields)
        if self._arch is Arch.AMD64 and 8 < td.size <= 16:
            raw_sz = sum(f.ty.byte_size * f.count for f in td.fields if isinstance(f.ty, ScalarType))
            if raw_sz <= 8:
                qbe_align = 16
        return il.TypeDef(name=td.name, variants=(fields,), align=qbe_align, union=False)

    def _lower_global(self, g: IrGlobal, mod: IrModule) -> list[il.Record]:
        sec: str | None = None
        if g.section is not None:
            sec = f'"{g.section}"'
        elif g.readonly:
            # In PIC objects, read-only tables containing pointer relocations (`DataSymRef`) must land in writable
            # `.data` rather than read-only `.rodata` / `__TEXT,__const` so dynamic linkers need no text/rodata relocs.
            if not (self._pic and any(isinstance(it, DataSymRef) for it in g.items)):
                sec = '"__TEXT,__const"' if mod.target.symbol_prefix == '_' else '".rodata"'
        lnk = il.Linkage(
            export=g.linkage in (Linkage.EXTERNAL, Linkage.WEAK),
            thread=g.thread_local,
            common=g.linkage is Linkage.COMMON,
            section=sec,
        )
        out: list[il.Record] = [il.DataBegin(name=g.name, align=g.align, linkage=lnk)]
        for item in g.items:
            out.extend(self._lower_data_item(item))
        out.append(il.DataEnd())
        return out

    def _lower_data_item(self, item: DataItem) -> list[il.Record]:
        if isinstance(item, DataZero):
            if item.size <= 0:
                return []
            return [il.DataItem(il.Size.Z, il.Int(item.size))]
        if isinstance(item, DataBytes):
            # Split printable ASCII runs from non-ASCII/NUL bytes to stay 100% lossless across QBE's string parser.
            out: list[il.Record] = []
            buf = bytearray()
            for b in item.data:
                if 32 <= b <= 126:
                    buf.append(b)
                else:
                    if buf:
                        out.append(il.DataItem(il.Size.B, il.Str(_escape_qbe_ascii(bytes(buf)))))
                        buf.clear()
                    out.append(il.DataItem(il.Size.B, il.Int(b)))
            if buf:
                out.append(il.DataItem(il.Size.B, il.Str(_escape_qbe_ascii(bytes(buf)))))
            return out
        if isinstance(item, DataInt):
            return [il.DataItem(_qbe_data_size(item.size), il.Int(_to_s64(item.value)))]
        if isinstance(item, DataFloat):
            if item.size == 4:
                try:
                    bits = struct.unpack('<I', struct.pack('<f', item.value))[0]
                except OverflowError:
                    bits = 0xFF800000 if item.value < 0 else 0x7F800000
                return [il.DataItem(il.Size.W, il.Int(_to_s64(bits)))]
            bits = struct.unpack('<Q', struct.pack('<d', item.value))[0]
            return [il.DataItem(il.Size.L, il.Int(_to_s64(bits)))]
        if isinstance(item, DataSymRef):
            return [il.DataItem(il.Size.L, il.SymRef(item.symbol, item.offset))]
        raise CodeGenError(f'unsupported data item: {item!r}')

    def _lower_function(self, fn: IrFunction) -> list[il.Record]:
        self._tmp_idx = 0
        self._lbl_idx = 0
        self._cur_fn_name = fn.name
        self._exit_labels = {}
        self._orig_phi_indices = set()
        # Identify labels that unconditionally reach `Unreachable()` with zero side effects (including jump chains).
        blk_map = {b.label: b for b in fn.blocks}
        unreach: set[str] = {
            b.label for b in fn.blocks
            if not b.insts and isinstance(b.term, Unreachable)
        }
        if unreach:
            changed = True
            while changed:
                changed = False
                for lbl, b in blk_map.items():
                    if lbl not in unreach and not b.insts and isinstance(b.term, Jump) and b.term.target in unreach:
                        unreach.add(lbl)
                        changed = True
        self._unreachable_labels = unreach
        needs_cas_pair = any(
            isinstance(inst, AtomicCas)
            or (isinstance(inst, AtomicRmw) and inst.op in (AtomicRmwKind.AND, AtomicRmwKind.OR, AtomicRmwKind.XOR))
            for blk in fn.blocks
            for inst in blk.insts
        )
        self._cas_pair_tmp = '_q_caspair' if needs_cas_pair else None

        ret_cls = None if fn.ret_ty == ScalarType(ScalarKind.VOID) else _qbe_abi_cls(fn.ret_ty)
        params = tuple(il.Param(_qbe_abi_cls(p.ty), p.name) for p in fn.params)
        lnk = il.Linkage(export=fn.linkage in (Linkage.EXTERNAL, Linkage.WEAK))

        body: list[il.Record] = []
        for idx, blk in enumerate(fn.blocks):
            self._lower_block_into(blk, body, is_entry=(idx == 0))

        # Rewrite original C-IR Phis if a predecessor block was split by multi-block lowerings.
        if self._orig_phi_indices and any(k != v for k, v in self._exit_labels.items()):
            for pidx in self._orig_phi_indices:
                rec = body[pidx]
                if isinstance(rec, il.Phi):
                    body[pidx] = il.Phi(
                        rec.dst,
                        tuple((self._exit_labels.get(lbl, lbl), v) for lbl, v in rec.incoming),
                    )

        return [
            il.FuncBegin(name=fn.name, ret=ret_cls, params=params, vararg=fn.vararg, linkage=lnk),
            *body,
            il.FuncEnd(),
        ]

    def _lower_block_into(self, blk: IrBlock, out: list[il.Record], *, is_entry: bool = False) -> None:
        self._cur_lbl = blk.label
        out.append(il.Label(blk.label))
        if is_entry and self._cas_pair_tmp is not None:
            out.append(il.Ins(O.alloc8, (il.Int(16),), il.Def(self._cas_pair_tmp, il.Cls.L)))
        for inst in blk.insts:
            self._lower_inst(inst, out)
        self._lower_term(blk.term, out)
        self._exit_labels[blk.label] = self._cur_lbl

    def _val_operand(self, v: IrValue) -> il.Operand:
        if isinstance(v, Reg):
            return il.Temp(v.name)
        if isinstance(v, IntConst):
            return il.Int(_to_s64(v.value))
        if isinstance(v, FloatConst):
            if v.ty.kind is ScalarKind.F32:
                return il.Single(v.value)
            return il.Double(v.value)
        if isinstance(v, SymAddr):
            return il.Global(
                v.name,
                extern=(v.extern or (v.thread_local and self._pic) or (v.name in self._interposable)),
                thread=v.thread_local,
            )
        raise CodeGenError(f'unsupported IR value: {v!r}')

    def _lower_inst(self, inst: IrInst, out: list[il.Record]) -> None:
        if isinstance(inst, Alloca):
            if inst.align > 16:
                # QBE stack allocators guarantee at most 16-byte alignment (`alloc16`). Over-allocate by
                # `align - 1` bytes and round the base pointer up to an `align`-byte boundary.
                align = inst.align
                raw_nm = self._fresh_tmp()
                add_nm = self._fresh_tmp()
                out.append(il.Ins(O.alloc16, (il.Int(inst.size + align - 1),), il.Def(raw_nm, il.Cls.L)))
                out.append(il.Ins(O.add, (il.Temp(raw_nm), il.Int(align - 1)), il.Def(add_nm, il.Cls.L)))
                out.append(il.Ins(O.and_, (il.Temp(add_nm), il.Int(-align)), il.Def(inst.result.name, il.Cls.L)))
                return
            if inst.align >= 16:
                op = O.alloc16
            elif inst.align >= 8:
                op = O.alloc8
            else:
                op = O.alloc4
            out.append(il.Ins(op, (il.Int(inst.size),), il.Def(inst.result.name, il.Cls.L)))
            return

        if isinstance(inst, DynAlloca):
            if inst.align > 16:
                align = inst.align
                sz_nm = self._fresh_tmp()
                raw_nm = self._fresh_tmp()
                add_nm = self._fresh_tmp()
                out.append(il.Ins(O.add, (self._val_operand(inst.size), il.Int(align - 1)), il.Def(sz_nm, il.Cls.L)))
                out.append(il.Ins(O.alloc16, (il.Temp(sz_nm),), il.Def(raw_nm, il.Cls.L)))
                out.append(il.Ins(O.add, (il.Temp(raw_nm), il.Int(align - 1)), il.Def(add_nm, il.Cls.L)))
                out.append(il.Ins(O.and_, (il.Temp(add_nm), il.Int(-align)), il.Def(inst.result.name, il.Cls.L)))
                return
            op = O.alloc16 if inst.align >= 16 else O.alloc8
            out.append(il.Ins(op, (self._val_operand(inst.size),), il.Def(inst.result.name, il.Cls.L)))
            return

        if isinstance(inst, Load):
            if inst.volatile:
                self._lower_atomic_load(
                    AtomicLoad(inst.result, inst.addr, inst.load_ty, MemoryOrder.ACQUIRE, volatile=True),
                    out,
                )
                return

            out.append(il.Ins(
                _qbe_load_op(inst.load_ty),
                (self._val_operand(inst.addr),),
                il.Def(inst.result.name, _qbe_base_cls(inst.load_ty)),
            ))
            return

        if isinstance(inst, Store):
            if inst.volatile:
                self._lower_atomic_store(
                    AtomicStore(inst.addr, inst.value, inst.store_ty, MemoryOrder.RELEASE, volatile=True),
                    out,
                )
                return
            out.append(il.Ins(
                _qbe_store_op(inst.store_ty),
                (self._val_operand(inst.value), self._val_operand(inst.addr)),
            ))
            return

        if isinstance(inst, Blit):
            if inst.size in (1, 2, 4, 8):
                # Lower 1/2/4/8-byte copies to scalar load+store so QBE's `mem.promote` promotes small aggregates
                # (such as 8-byte tagged-pointer unions like CPython's `_PyStackRef`) into SSA registers.
                if inst.size == 1:
                    load_op, store_op, cls = O.loadub, O.storeb, il.Cls.W
                elif inst.size == 2:
                    load_op, store_op, cls = O.loaduh, O.storeh, il.Cls.W
                elif inst.size == 4:
                    load_op, store_op, cls = O.loaduw, O.storew, il.Cls.W
                else:
                    load_op, store_op, cls = O.load, O.storel, il.Cls.L
                tmp = self._fresh_tmp()
                out.append(il.Ins(load_op, (self._val_operand(inst.src),), il.Def(tmp, cls)))
                out.append(il.Ins(store_op, (il.Temp(tmp), self._val_operand(inst.dst))))
            elif inst.size > 128 and self._allow_memcpy_call and self._cur_fn_name != 'memcpy':
                out.append(il.Call(
                    fn=il.Global('memcpy'),
                    args=(
                        il.Arg(il.Cls.L, self._val_operand(inst.dst)),
                        il.Arg(il.Cls.L, self._val_operand(inst.src)),
                        il.Arg(il.Cls.L, il.Int(inst.size)),
                    ),
                    dst=None,
                ))
            elif inst.size > 0:
                out.append(il.Blit(
                    src=self._val_operand(inst.src),
                    dst=self._val_operand(inst.dst),
                    size=il.Int(inst.size),
                ))
            return

        if isinstance(inst, ZeroMem):
            self._lower_zeromem(inst, out)
            return

        if isinstance(inst, BinOp):
            self._lower_binop(inst, out)
            return

        if isinstance(inst, UnaryOp):
            self._lower_unary(inst, out)
            return

        if isinstance(inst, CmpOp):
            self._lower_cmp(inst, out)
            return

        if isinstance(inst, Cast):
            self._lower_cast(inst, out)
            return

        if isinstance(inst, PtrAdd):
            out.append(il.Ins(
                O.add,
                (self._val_operand(inst.base), self._val_operand(inst.offset)),
                il.Def(inst.result.name, il.Cls.L),
            ))
            return

        if isinstance(inst, Copy):
            dst_cls = il.Cls.L if isinstance(inst.result.ty, AggType) else _qbe_base_cls(inst.result.ty)
            out.append(il.Ins(
                O.copy,
                (self._val_operand(inst.src),),
                il.Def(inst.result.name, dst_cls),
            ))
            return

        if isinstance(inst, Call):
            qargs: list[il.CallArg] = []
            for idx, a in enumerate(inst.args):
                if inst.vararg_start is not None and idx == inst.vararg_start:
                    qargs.append(il.VarArgs())
                qargs.append(il.Arg(_qbe_abi_cls(a.ty), self._val_operand(a.value)))
            if inst.vararg_start is not None and inst.vararg_start >= len(inst.args):
                qargs.append(il.VarArgs())
            dst = None if inst.result is None else il.Def(inst.result.name, _qbe_abi_cls(inst.ret_ty))
            out.append(il.Call(fn=self._val_operand(inst.callee), args=tuple(qargs), dst=dst))
            return

        if isinstance(inst, Phi):
            inc = tuple((lbl, self._val_operand(v)) for lbl, v in inst.incoming)
            self._orig_phi_indices.add(len(out))
            dst_cls = il.Cls.L if isinstance(inst.result.ty, AggType) else _qbe_base_cls(inst.result.ty)
            out.append(il.Phi(il.Def(inst.result.name, dst_cls), inc))
            return

        if isinstance(inst, VaStart):
            out.append(il.Ins(O.vastart, (self._val_operand(inst.ap),)))
            return

        if isinstance(inst, VaArg):
            out.append(il.Ins(
                O.vaarg,
                (self._val_operand(inst.ap),),
                il.Def(inst.result.name, _qbe_base_cls(inst.arg_ty)),
            ))
            return

        if isinstance(inst, AtomicFence):
            if inst.order is not MemoryOrder.RELAXED:
                out.append(il.Ins(O.fence, ()))
            return

        if isinstance(inst, ReadTp):
            out.append(il.Ins(O.readtp, (), il.Def(inst.result.name, il.Cls.L)))
            return

        if isinstance(inst, DbgLoc):
            out.append(il.DbgLoc(inst.line, inst.col))
            return

        if isinstance(inst, AtomicLoad):
            self._lower_atomic_load(inst, out)
            return

        if isinstance(inst, AtomicStore):
            self._lower_atomic_store(inst, out)
            return

        if isinstance(inst, AtomicRmw):
            self._lower_atomic_rmw(inst, out)
            return

        if isinstance(inst, AtomicCas):
            self._lower_atomic_cas(inst, out)
            return

        raise CodeGenError(f'unsupported IR instruction: {inst!r}')

    @staticmethod
    def _atomic_width_info(ty: ScalarType) -> tuple[int, il.Cls, int, int, int, int, int, int, int]:
        """Returns (nbytes, cls, ldar_op, stlr_op, xchg_op, xadd_op, cmpxchg_op, load_u_op, store_op)."""

        nbytes = ty.byte_size
        if nbytes == 1:
            return (1, il.Cls.W, O.ldarb, O.stlrb, O.xchgb, O.xaddb, O.cmpxchgb, O.loadub, O.storeb)
        if nbytes == 2:
            return (2, il.Cls.W, O.ldarh, O.stlrh, O.xchgh, O.xaddh, O.cmpxchgh, O.loaduh, O.storeh)
        if nbytes == 4:
            return (4, il.Cls.W, O.ldarw, O.stlrw, O.xchgw, O.xaddw, O.cmpxchgw, O.loaduw, O.storew)
        if nbytes == 8:
            return (8, il.Cls.L, O.ldarl, O.stlrl, O.xchgl, O.xaddl, O.cmpxchgl, O.load, O.storel)
        raise CodeGenError(f'unsupported atomic scalar size: {ty!r}')

    def _lower_atomic_load(self, inst: AtomicLoad, out: list[il.Record]) -> None:
        ty = inst.load_ty
        if self._arch is Arch.ARM64 and inst.order is MemoryOrder.RELAXED and not inst.volatile:
            out.append(il.Ins(
                _qbe_load_op(ty),
                (self._val_operand(inst.addr),),
                il.Def(inst.result.name, _qbe_base_cls(ty)),
            ))
            return
        _, icls, ldar_op, _, _, _, _, _, _ = self._atomic_width_info(ty)
        addr = self._val_operand(inst.addr)
        if ty.is_float:
            raw = self._fresh_tmp()
            out.append(il.Ins(ldar_op, (addr,), il.Def(raw, icls)))
            out.append(il.Ins(O.cast, (il.Temp(raw),), il.Def(inst.result.name, _qbe_base_cls(ty))))
            return
        if ty.kind in (ScalarKind.I8, ScalarKind.I16):
            raw = self._fresh_tmp()
            out.append(il.Ins(ldar_op, (addr,), il.Def(raw, il.Cls.W)))
            ext_op = O.extsb if ty.kind is ScalarKind.I8 else O.extsh
            out.append(il.Ins(ext_op, (il.Temp(raw),), il.Def(inst.result.name, il.Cls.W)))
            return
        out.append(il.Ins(ldar_op, (addr,), il.Def(inst.result.name, icls)))

    def _lower_atomic_store(self, inst: AtomicStore, out: list[il.Record]) -> None:
        ty = inst.store_ty
        if self._arch is Arch.ARM64 and inst.order is MemoryOrder.RELAXED and not inst.volatile:
            out.append(il.Ins(
                _qbe_store_op(ty),
                (self._val_operand(inst.value), self._val_operand(inst.addr)),
            ))
            return
        _, icls, _, stlr_op, _, _, _, _, _ = self._atomic_width_info(ty)
        val = self._val_operand(inst.value)
        if ty.is_float:
            bits = self._fresh_tmp()
            out.append(il.Ins(O.cast, (val,), il.Def(bits, icls)))
            val = il.Temp(bits)
        out.append(il.Ins(stlr_op, (val, self._val_operand(inst.addr))))
        if inst.order is MemoryOrder.SEQ_CST and self._arch is Arch.AMD64:
            out.append(il.Ins(O.fence, ()))

    def _lower_atomic_rmw(self, inst: AtomicRmw, out: list[il.Record]) -> None:
        ty = inst.val_ty
        nbytes, icls, ldar_op, _, xchg_op, xadd_op, cmpxchg_op, _, store_op = self._atomic_width_info(ty)
        addr = self._val_operand(inst.addr)
        val = self._val_operand(inst.value)
        needs_sext = ty.kind in (ScalarKind.I8, ScalarKind.I16)
        res_name = self._fresh_tmp() if needs_sext else inst.result.name

        if inst.op is AtomicRmwKind.XCHG:
            out.append(il.Ins(xchg_op, (val, addr), il.Def(res_name, icls)))
        elif inst.op is AtomicRmwKind.ADD:
            out.append(il.Ins(xadd_op, (val, addr), il.Def(res_name, icls)))
        elif inst.op is AtomicRmwKind.SUB:
            neg = self._fresh_tmp()
            out.append(il.Ins(O.neg, (val,), il.Def(neg, icls)))
            out.append(il.Ins(xadd_op, (il.Temp(neg), addr), il.Def(res_name, icls)))
        else:
            # Bitwise AND/OR/XOR lowered to a lock-free CAS retry loop.
            pair = il.Temp(check.not_none(self._cas_pair_tmp))
            pair1 = self._emit_add_l(pair, nbytes, out)
            q_binop = {
                AtomicRmwKind.AND: O.and_,
                AtomicRmwKind.OR: O.or_,
                AtomicRmwKind.XOR: O.xor,
            }[inst.op]
            cmp_op = O.ceql if icls is il.Cls.L else O.ceqw
            pre_lbl = self._cur_lbl
            loop_lbl = self._fresh_lbl('armw_lp_')
            done_lbl = self._fresh_lbl('armw_dn_')
            init_old = self._fresh_tmp()
            cur_old = self._fresh_tmp()
            desired = self._fresh_tmp()
            actual = self._fresh_tmp()
            ok = self._fresh_tmp()

            out.append(il.Ins(ldar_op, (addr,), il.Def(init_old, icls)))
            out.append(il.Jmp(loop_lbl))
            out.append(il.Label(loop_lbl))
            self._cur_lbl = loop_lbl
            out.append(il.Phi(il.Def(cur_old, icls), ((pre_lbl, il.Temp(init_old)), (loop_lbl, il.Temp(actual)))))
            out.append(il.Ins(q_binop, (il.Temp(cur_old), val), il.Def(desired, icls)))
            out.append(il.Ins(store_op, (il.Temp(cur_old), pair)))
            out.append(il.Ins(store_op, (il.Temp(desired), pair1)))
            out.append(il.Ins(cmpxchg_op, (addr, pair), il.Def(actual, icls)))
            out.append(il.Ins(cmp_op, (il.Temp(actual), il.Temp(cur_old)), il.Def(ok, il.Cls.W)))
            out.append(il.Jnz(il.Temp(ok), done_lbl, loop_lbl))
            out.append(il.Label(done_lbl))
            self._cur_lbl = done_lbl
            out.append(il.Ins(O.copy, (il.Temp(actual),), il.Def(res_name, icls)))

        if needs_sext:
            ext_op = O.extsb if ty.kind is ScalarKind.I8 else O.extsh
            out.append(il.Ins(ext_op, (il.Temp(res_name),), il.Def(inst.result.name, il.Cls.W)))

    def _lower_atomic_cas(self, inst: AtomicCas, out: list[il.Record]) -> None:
        ty = inst.val_ty
        nbytes, icls, _, _, _, _, cmpxchg_op, load_u_op, store_op = self._atomic_width_info(ty)
        addr = self._val_operand(inst.addr)
        exp_ptr = self._val_operand(inst.expected_ptr)
        des = self._val_operand(inst.desired)
        if ty.is_float:
            bits = self._fresh_tmp()
            out.append(il.Ins(O.cast, (des,), il.Def(bits, icls)))
            des = il.Temp(bits)
        pair = il.Temp(check.not_none(self._cas_pair_tmp))
        pair1 = self._emit_add_l(pair, nbytes, out)
        exp_val = self._fresh_tmp()
        actual = self._fresh_tmp()
        fail_lbl = self._fresh_lbl('acas_fl_')
        done_lbl = self._fresh_lbl('acas_dn_')
        cmp_op = O.ceql if icls is il.Cls.L else O.ceqw

        out.append(il.Ins(load_u_op, (exp_ptr,), il.Def(exp_val, icls)))
        out.append(il.Ins(store_op, (il.Temp(exp_val), pair)))
        out.append(il.Ins(store_op, (des, pair1)))
        out.append(il.Ins(cmpxchg_op, (addr, pair), il.Def(actual, icls)))
        out.append(il.Ins(cmp_op, (il.Temp(actual), il.Temp(exp_val)), il.Def(inst.result.name, il.Cls.W)))
        out.append(il.Jnz(il.Temp(inst.result.name), done_lbl, fail_lbl))
        out.append(il.Label(fail_lbl))
        self._cur_lbl = fail_lbl
        out.append(il.Ins(store_op, (il.Temp(actual), exp_ptr)))
        out.append(il.Jmp(done_lbl))
        out.append(il.Label(done_lbl))
        self._cur_lbl = done_lbl

    def _lower_zeromem(self, inst: ZeroMem, out: list[il.Record]) -> None:
        size = inst.size
        if size <= 0:
            return
        base = self._val_operand(inst.dst)
        if size <= 64:
            off = 0
            while off + 8 <= size:
                addr = base if off == 0 else self._emit_add_l(base, off, out)
                out.append(il.Ins(O.storel, (il.Int(0), addr)))
                off += 8
            while off + 4 <= size:
                addr = base if off == 0 else self._emit_add_l(base, off, out)
                out.append(il.Ins(O.storew, (il.Int(0), addr)))
                off += 4
            while off + 2 <= size:
                addr = base if off == 0 else self._emit_add_l(base, off, out)
                out.append(il.Ins(O.storeh, (il.Int(0), addr)))
                off += 2
            while off < size:
                addr = base if off == 0 else self._emit_add_l(base, off, out)
                out.append(il.Ins(O.storeb, (il.Int(0), addr)))
                off += 1
            return

        if self._allow_memset_call and self._cur_fn_name != 'memset':
            out.append(il.Call(
                fn=il.Global('memset'),
                args=(
                    il.Arg(il.Cls.L, base),
                    il.Arg(il.Cls.W, il.Int(0)),
                    il.Arg(il.Cls.L, il.Int(size)),
                ),
                dst=None,
            ))
            return

        # Freestanding-safe 8-byte word zeroing loop + 4/2/1 tail (zero external memset dependency).
        nwords = size // 8
        rem = size % 8
        pre_lbl = self._fresh_lbl('zm_pre_')
        loop_lbl = self._fresh_lbl('zm_lp_')
        done_lbl = self._fresh_lbl('zm_dn_')
        cur_p = self._fresh_tmp()
        cnt = self._fresh_tmp()
        nxt_p = self._fresh_tmp()
        nxt_cnt = self._fresh_tmp()

        out.append(il.Jmp(pre_lbl))
        out.append(il.Label(pre_lbl))
        out.append(il.Jmp(loop_lbl))
        out.append(il.Label(loop_lbl))
        out.append(il.Phi(il.Def(cur_p, il.Cls.L), ((pre_lbl, base), (loop_lbl, il.Temp(nxt_p)))))
        out.append(il.Phi(il.Def(cnt, il.Cls.L), ((pre_lbl, il.Int(nwords)), (loop_lbl, il.Temp(nxt_cnt)))))
        out.append(il.Ins(O.storel, (il.Int(0), il.Temp(cur_p))))
        out.append(il.Ins(O.add, (il.Temp(cur_p), il.Int(8)), il.Def(nxt_p, il.Cls.L)))
        out.append(il.Ins(O.sub, (il.Temp(cnt), il.Int(1)), il.Def(nxt_cnt, il.Cls.L)))
        out.append(il.Jnz(il.Temp(nxt_cnt), loop_lbl, done_lbl))
        out.append(il.Label(done_lbl))
        self._cur_lbl = done_lbl

        tail_base: il.Operand = il.Temp(nxt_p)
        off = 0
        if rem >= 4:
            addr = tail_base if off == 0 else self._emit_add_l(tail_base, off, out)
            out.append(il.Ins(O.storew, (il.Int(0), addr)))
            off += 4
            rem -= 4
        if rem >= 2:
            addr = tail_base if off == 0 else self._emit_add_l(tail_base, off, out)
            out.append(il.Ins(O.storeh, (il.Int(0), addr)))
            off += 2
            rem -= 2
        if rem >= 1:
            addr = tail_base if off == 0 else self._emit_add_l(tail_base, off, out)
            out.append(il.Ins(O.storeb, (il.Int(0), addr)))

    def _emit_add_l(self, base: il.Operand, off: int, out: list[il.Record]) -> il.Temp:
        t = self._fresh_tmp()
        out.append(il.Ins(O.add, (base, il.Int(off)), il.Def(t, il.Cls.L)))
        return il.Temp(t)

    def _lower_binop(self, inst: BinOp, out: list[il.Record]) -> None:
        ty = check.isinstance(inst.result.ty, ScalarType)
        cls = _qbe_base_cls(ty)
        op = inst.op
        if op is BinOpKind.ADD:
            qop = O.add
        elif op is BinOpKind.SUB:
            qop = O.sub
        elif op is BinOpKind.MUL:
            qop = O.mul
        elif op is BinOpKind.DIV:
            qop = O.div if (ty.is_float or ty.is_signed) else O.udiv
        elif op is BinOpKind.REM:
            qop = O.rem if ty.is_signed else O.urem
        elif op is BinOpKind.AND:
            qop = O.and_
        elif op is BinOpKind.OR:
            qop = O.or_
        elif op is BinOpKind.XOR:
            qop = O.xor
        elif op is BinOpKind.SHL:
            qop = O.shl
        elif op is BinOpKind.SHR:
            qop = O.sar if ty.is_signed else O.shr
        else:
            raise CodeGenError(f'unsupported binop: {op!r}')

        lhs = self._val_operand(inst.lhs)
        rhs = self._val_operand(inst.rhs)
        if op in (BinOpKind.SHL, BinOpKind.SHR) and cls is il.Cls.L:
            # QBE shifts take a `w` shift amount even for `l` operands; copy/use as-is if constant.
            if not isinstance(rhs, il.Int):
                sh_w = self._fresh_tmp()
                out.append(il.Ins(O.copy, (rhs,), il.Def(sh_w, il.Cls.W)))
                rhs = il.Temp(sh_w)
        out.append(il.Ins(qop, (lhs, rhs), il.Def(inst.result.name, cls)))

    def _lower_unary(self, inst: UnaryOp, out: list[il.Record]) -> None:
        ty = check.isinstance(inst.result.ty, ScalarType)
        cls = _qbe_base_cls(ty)
        operand = self._val_operand(inst.operand)
        if inst.op is UnaryOpKind.NEG:
            out.append(il.Ins(O.neg, (operand,), il.Def(inst.result.name, cls)))
        elif inst.op is UnaryOpKind.BITNOT:
            out.append(il.Ins(O.xor, (operand, il.Int(-1)), il.Def(inst.result.name, cls)))
        elif inst.op is UnaryOpKind.CTZ:
            out.append(il.Ins(O.ctz, (operand,), il.Def(inst.result.name, cls)))
        elif inst.op is UnaryOpKind.CLZ:
            out.append(il.Ins(O.clz, (operand,), il.Def(inst.result.name, cls)))
        elif inst.op is UnaryOpKind.BSWAP:
            out.append(il.Ins(O.bswap, (operand,), il.Def(inst.result.name, cls)))
        elif inst.op is UnaryOpKind.POPCNT:
            out.append(il.Ins(O.popcnt, (operand,), il.Def(inst.result.name, cls)))
        else:
            raise CodeGenError(f'unsupported unary op: {inst.op!r}')

    def _lower_cmp(self, inst: CmpOp, out: list[il.Record]) -> None:
        op_ty = check.isinstance(inst.lhs.ir_type(), ScalarType)
        lhs = self._val_operand(inst.lhs)
        rhs = self._val_operand(inst.rhs)
        # Ensure sub-word integers are properly extended in W before comparison.
        if op_ty.kind in (ScalarKind.I8, ScalarKind.U8, ScalarKind.I16, ScalarKind.U16):
            ext_op = check.not_none(_qbe_ext_op(op_ty))
            lt = self._fresh_tmp()
            rt = self._fresh_tmp()
            out.append(il.Ins(ext_op, (lhs,), il.Def(lt, il.Cls.W)))
            out.append(il.Ins(ext_op, (rhs,), il.Def(rt, il.Cls.W)))
            lhs, rhs = il.Temp(lt), il.Temp(rt)
        qop = _qbe_cmp_op(inst.pred, op_ty)
        out.append(il.Ins(qop, (lhs, rhs), il.Def(inst.result.name, il.Cls.W)))

    def _lower_cast(self, inst: Cast, out: list[il.Record]) -> None:
        src_ty = check.isinstance(inst.src.ir_type(), ScalarType)
        dst_ty = inst.dst_ty
        src = self._val_operand(inst.src)
        dst = il.Def(inst.result.name, _qbe_base_cls(dst_ty))

        if inst.to_bool:
            if src_ty.is_float:
                zero: il.Operand = il.Single(0.0) if src_ty.kind is ScalarKind.F32 else il.Double(0.0)
                qop = O.cnes if src_ty.kind is ScalarKind.F32 else O.cned
            elif src_ty.byte_size == 8:
                zero = il.Int(0)
                qop = O.cnel
            else:
                zero = il.Int(0)
                qop = O.cnew
            out.append(il.Ins(qop, (src, zero), dst))
            return

        # Float <-> Float
        if src_ty.is_float and dst_ty.is_float:
            if src_ty.kind is ScalarKind.F32 and dst_ty.kind is ScalarKind.F64:
                out.append(il.Ins(O.exts, (src,), dst))
            elif src_ty.kind is ScalarKind.F64 and dst_ty.kind is ScalarKind.F32:
                out.append(il.Ins(O.truncd, (src,), dst))
            else:
                out.append(il.Ins(O.copy, (src,), dst))
            return

        # Float -> Int
        if src_ty.is_float and (dst_ty.is_int or dst_ty.is_ptr):
            if src_ty.kind is ScalarKind.F32:
                qop = O.stosi if dst_ty.is_signed else O.stoui
            else:
                qop = O.dtosi if dst_ty.is_signed else O.dtoui
            out.append(il.Ins(qop, (src,), dst))
            return

        # Int -> Float
        if (src_ty.is_int or src_ty.is_ptr) and dst_ty.is_float:
            if src_ty.byte_size < 4:
                ext_op = check.not_none(_qbe_ext_op(src_ty))
                t = self._fresh_tmp()
                out.append(il.Ins(ext_op, (src,), il.Def(t, il.Cls.W)))
                src = il.Temp(t)
            if src_ty.byte_size == 8:
                qop = O.sltof if src_ty.is_signed else O.ultof
            else:
                qop = O.swtof if src_ty.is_signed else O.uwtof
            out.append(il.Ins(qop, (src,), dst))
            return

        # Int/Ptr -> Int/Ptr
        if src_ty.byte_size < dst_ty.byte_size:
            widen_op = _qbe_ext_op(src_ty)
            if widen_op is not None:
                out.append(il.Ins(widen_op, (src,), dst))
                return
        if dst_ty.byte_size < 4:
            # Narrowing to 8/16-bit: mask/extend in W so subsequent uses see clean sub-word bits.
            ext_op = check.not_none(_qbe_ext_op(dst_ty))
            if src_ty.byte_size == 8:
                t = self._fresh_tmp()
                out.append(il.Ins(O.copy, (src,), il.Def(t, il.Cls.W)))
                src = il.Temp(t)
            out.append(il.Ins(ext_op, (src,), dst))
            return
        out.append(il.Ins(O.copy, (src,), dst))

    def _lower_term(self, term: ta.Any, out: list[il.Record]) -> None:
        if isinstance(term, Jump):
            out.append(il.Jmp(term.target))
            return

        if isinstance(term, Branch):
            out.append(il.Jnz(self._val_operand(term.cond), term.if_true, term.if_false))
            return

        if isinstance(term, Switch):
            self._lower_switch(term, out)
            return

        if isinstance(term, Return):
            out.append(il.Ret(None if term.value is None else self._val_operand(term.value)))
            return

        if isinstance(term, Unreachable):
            out.append(il.Hlt())
            return

        raise CodeGenError(f'unsupported IR terminator: {term!r}')

    def _lower_switch(self, term: Switch, out: list[il.Record]) -> None:
        if not term.cases:
            out.append(il.Jmp(term.default))
            return
        val_op = self._val_operand(term.value)
        vty = check.isinstance(term.value.ir_type(), ScalarType)
        if vty.byte_size < 4:
            ext_op = check.not_none(_qbe_ext_op(vty))
            ext_t = self._fresh_tmp()
            out.append(il.Ins(ext_op, (val_op,), il.Def(ext_t, il.Cls.W)))
            val_op = il.Temp(ext_t)
        wide = vty.byte_size == 8
        eq_op = O.ceql if wide else O.ceqw
        min_jt_cases = 4 if term.default in self._unreachable_labels else 6
        if len(term.cases) < min_jt_cases:
            self._lower_switch_linear(val_op, eq_op, term.cases, term.default, out)
            return

        bits = 64 if wide else 32
        mask = (1 << bits) - 1
        sign_bit = 1 << (bits - 1)

        def norm_key(v: int) -> int:
            raw = v & mask
            if vty.is_signed and raw >= sign_bit:
                return raw - (1 << bits)
            return raw

        dedup: dict[int, str] = {}
        for cv, clbl in term.cases:
            dedup.setdefault(norm_key(cv), clbl)
        sorted_cases = sorted(dedup.items(), key=lambda p: p[0])

        if self._try_lower_switch_jmptab(val_op, wide, sorted_cases, term.default, out):
            return

        if len(sorted_cases) < 8:
            self._lower_switch_linear(val_op, eq_op, sorted_cases, term.default, out)
            return

        # Large sparse switch: emit an O(log N) balanced binary decision tree (with jump tables for dense sub-ranges).
        if wide:
            lt_op = O.csltl if vty.is_signed else O.cultl
        else:
            lt_op = O.csltw if vty.is_signed else O.cultw
        self._lower_switch_tree(val_op, wide, eq_op, lt_op, sorted_cases, term.default, out)

    def _try_lower_switch_jmptab(
            self,
            val_op: il.Operand,
            wide: bool,
            sorted_cases: ta.Sequence[tuple[int, str]],
            default: str,
            out: list[il.Record],
    ) -> bool:
        """Emit an O(1) `jmptab` when `sorted_cases` is sufficiently dense (eliding bounds check if default is UB)."""

        default_unreachable = default in self._unreachable_labels
        n_cases = len(sorted_cases)
        lo = sorted_cases[0][0]
        hi = sorted_cases[-1][0]
        span = hi - lo + 1
        if span <= 0 or span > 2048:
            return False
        if default_unreachable and n_cases == span:
            if n_cases < 4:
                return False
        elif n_cases < 6 or n_cases * 4 < span:
            return False

        # Compute `diff = val - lo` in the scrutinee width; unsigned `diff < span` holds iff `lo <= val <= hi`.
        cmp_cls = il.Cls.L if wide else il.Cls.W
        if lo == 0:
            diff_op = val_op
        else:
            diff_tmp = self._fresh_tmp()
            out.append(il.Ins(O.sub, (val_op, il.Int(_to_s64(lo))), il.Def(diff_tmp, cmp_cls)))
            diff_op = il.Temp(diff_tmp)

        if not default_unreachable:
            ok_tmp = self._fresh_tmp()
            ult_op = O.cultl if wide else O.cultw
            jt_lbl = self._fresh_lbl('sw_jt_')
            out.append(il.Ins(ult_op, (diff_op, il.Int(span)), il.Def(ok_tmp, il.Cls.W)))
            out.append(il.Jnz(il.Temp(ok_tmp), jt_lbl, default))

            out.append(il.Label(jt_lbl))
            self._cur_lbl = jt_lbl

        if wide:
            idx_tmp = self._fresh_tmp()
            out.append(il.Ins(O.copy, (diff_op,), il.Def(idx_tmp, il.Cls.W)))
            idx_op: il.Operand = il.Temp(idx_tmp)
        else:
            idx_op = diff_op

        table = [default] * span
        for cv, clbl in sorted_cases:
            table[cv - lo] = clbl
        out.append(il.JmpTab(idx_op, tuple(table)))
        return True

    def _lower_switch_linear(
            self,
            val_op: il.Operand,
            eq_op: O,
            cases: ta.Sequence[tuple[int, str]],
            default: str,
            out: list[il.Record],
    ) -> None:
        for idx, (case_val, case_lbl) in enumerate(cases):
            c_tmp = self._fresh_tmp()
            out.append(il.Ins(eq_op, (val_op, il.Int(_to_s64(case_val))), il.Def(c_tmp, il.Cls.W)))
            if idx == len(cases) - 1:
                out.append(il.Jnz(il.Temp(c_tmp), case_lbl, default))
            else:
                nxt_lbl = self._fresh_lbl('sw_chk_')
                out.append(il.Jnz(il.Temp(c_tmp), case_lbl, nxt_lbl))
                out.append(il.Label(nxt_lbl))
                self._cur_lbl = nxt_lbl

    def _lower_switch_tree(
            self,
            val_op: il.Operand,
            wide: bool,
            eq_op: O,
            lt_op: O,
            cases: ta.Sequence[tuple[int, str]],
            default: str,
            out: list[il.Record],
    ) -> None:
        if self._try_lower_switch_jmptab(val_op, wide, cases, default, out):
            return
        if len(cases) <= 3:
            self._lower_switch_linear(val_op, eq_op, cases, default, out)
            return
        mid = len(cases) // 2
        mid_val, mid_lbl = cases[mid]
        left = cases[:mid]
        right = cases[mid + 1:]

        eq_tmp = self._fresh_tmp()
        split_lbl = self._fresh_lbl('sw_sp_')
        out.append(il.Ins(eq_op, (val_op, il.Int(_to_s64(mid_val))), il.Def(eq_tmp, il.Cls.W)))
        out.append(il.Jnz(il.Temp(eq_tmp), mid_lbl, split_lbl))

        out.append(il.Label(split_lbl))
        self._cur_lbl = split_lbl
        lt_tmp = self._fresh_tmp()
        left_lbl = self._fresh_lbl('sw_lt_') if left else default
        right_lbl = self._fresh_lbl('sw_gt_') if right else default
        out.append(il.Ins(lt_op, (val_op, il.Int(_to_s64(mid_val))), il.Def(lt_tmp, il.Cls.W)))
        out.append(il.Jnz(il.Temp(lt_tmp), left_lbl, right_lbl))

        if left:
            out.append(il.Label(left_lbl))
            self._cur_lbl = left_lbl
            self._lower_switch_tree(val_op, wide, eq_op, lt_op, left, default, out)
        if right:
            out.append(il.Label(right_lbl))
            self._cur_lbl = right_lbl
            self._lower_switch_tree(val_op, wide, eq_op, lt_op, right, default, out)
