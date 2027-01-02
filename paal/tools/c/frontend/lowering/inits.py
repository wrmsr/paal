"""
Static and local initializer lowering with full C11 + GNU C coverage:
- Nested multi-level designators (`.a.b[2].c = v`, `[lo ... hi].x = v`)
- Anonymous struct/union promoted member designators
- Static & local bitfield initialization
- C11 §6.7.9 brace elision (`int m[2][2] = {1, 2, 3, 4};`, nested struct elision)
- Static compound literals & address-of-member/element (`&g.field`, `&g[i]`, `(int[]){1, 2}`)
"""
import struct
import typing as ta

from ...errors import LowerError
from ...errors import TypeCheckError
from ...ir import IR_U8
from ...ir import AtomicStore
from ...ir import Blit
from ...ir import DataBytes
from ...ir import DataItem
from ...ir import DataSymRef
from ...ir import DataZero
from ...ir import IntConst
from ...ir import IrGlobal
from ...ir import IrValue
from ...ir import Linkage
from ...ir import MemoryOrder
from ...ir import Store
from ...ir import ZeroMem
from ...parsing import BinaryExpr
from ...parsing import CallExpr
from ...parsing import CastExpr
from ...parsing import CommaExpr
from ...parsing import CompoundLitExpr
from ...parsing import ExprNode
from ...parsing import FieldDesignator
from ...parsing import FloatLitExpr
from ...parsing import GenericExpr
from ...parsing import IdentExpr
from ...parsing import IndexDesignator
from ...parsing import IndexExpr
from ...parsing import InitItem
from ...parsing import InitList
from ...parsing import MemberExpr
from ...parsing import StringLitExpr
from ...parsing import TernaryExpr
from ...parsing import UnaryExpr
from ...types import ArrayType
from ...types import CType
from ...types import FloatKind
from ...types import FloatType
from ...types import FuncType
from ...types import IntRank
from ...types import IntType
from ...types import PtrType
from ...types import RecordRefType
from ...types import is_atomic_type
from ...types import is_volatile_type
from ..literals import parse_float_literal
from ..literals import parse_string_parts_typed
from ..literals import trunc_f32
from ..scopes import SymKind
from .state import LoweringState
from .state import LValue
from .state import TypedVal


##


def _is_char_array(ty: CType) -> bool:
    return (
        isinstance(ty, ArrayType)
        and isinstance(ty.elem, IntType)
        and ty.elem.rank in (IntRank.CHAR, IntRank.SHORT, IntRank.INT)
    )


class _StaticImage:
    """
    Sparse byte + pointer-relocation builder for static initializers.
    Handles arbitrary overwrites, nested designators, bitfields, and huge sparse zero arrays in O(written bytes).
    """

    def __init__(self, size: int, *, ptr_size: int) -> None:
        super().__init__()

        self.size = size
        self.ptr_size = ptr_size
        self._bytes: dict[int, int] = {}
        self._relocs: dict[int, DataSymRef] = {}

    def ensure_size(self, needed: int) -> None:
        if needed > self.size:
            self.size = needed

    def _clear_relocs_in(self, start: int, end: int) -> None:
        if not self._relocs:
            return
        to_del = [off for off in self._relocs if off < end and off + self.ptr_size > start]
        for off in to_del:
            del self._relocs[off]

    def put_bytes(self, offset: int, data: bytes) -> None:
        if offset < 0 or offset >= self.size:
            return
        limit = min(len(data), self.size - offset)
        self._clear_relocs_in(offset, offset + limit)
        for i in range(limit):
            b = data[i]
            if b:
                self._bytes[offset + i] = b
            else:
                self._bytes.pop(offset + i, None)

    def put_int(self, offset: int, size: int, value: int) -> None:
        mask = (1 << (size * 8)) - 1
        self.put_bytes(offset, (value & mask).to_bytes(size, 'little'))

    def put_float(self, offset: int, size: int, value: float) -> None:
        if size == 4:
            try:
                raw = struct.pack('<f', value)
            except OverflowError:
                raw = struct.pack('<f', float('-inf') if value < 0 else float('inf'))
            self.put_bytes(offset, raw)
            return
        self.put_bytes(offset, struct.pack('<d', value))

    def put_bitfield(
            self,
            offset: int,
            storage_size: int,
            bit_offset: int,
            bit_width: int,
            value: int,
    ) -> None:
        cur = 0
        for i in range(storage_size):
            cur |= self._bytes.get(offset + i, 0) << (i * 8)
        field_mask = (1 << bit_width) - 1
        cur &= ~(field_mask << bit_offset)
        cur |= (value & field_mask) << bit_offset
        self.put_int(offset, storage_size, cur)

    def put_reloc(self, offset: int, ref: DataSymRef) -> None:
        if offset < 0 or offset + self.ptr_size > self.size:
            return
        self._clear_relocs_in(offset, offset + self.ptr_size)
        for i in range(self.ptr_size):
            self._bytes.pop(offset + i, None)
        self._relocs[offset] = ref

    def to_data_items(self) -> list[DataItem]:
        if self.size <= 0:
            return []
        events = sorted(set(self._bytes) | set(self._relocs))
        if not events:
            return [DataZero(self.size)]

        out: list[DataItem] = []
        cursor = 0
        idx = 0
        n = len(events)
        while idx < n:
            pos = events[idx]
            if pos < cursor:
                idx += 1
                continue
            if pos > cursor:
                out.append(DataZero(pos - cursor))
                cursor = pos
            if pos in self._relocs:
                out.append(self._relocs[pos])
                cursor = pos + self.ptr_size
                idx += 1
                continue
            # Coalesce contiguous non-zero byte run (stopping before any reloc or gap).
            buf = bytearray()
            while cursor < self.size and cursor not in self._relocs and cursor in self._bytes:
                buf.append(self._bytes[cursor])
                cursor += 1
            out.append(DataBytes(bytes(buf)))
            while idx < n and events[idx] < cursor:
                idx += 1

        if cursor < self.size:
            out.append(DataZero(self.size - cursor))
        return out


##


class InitLowerer:
    """Lowers static/global and local stack initializers (arrays, structs, unions, nested designators, scalars)."""

    def __init__(
            self,
            state: LoweringState,
            *,
            lower_expr: ta.Callable[[ExprNode], TypedVal],
            store_lvalue: ta.Callable[[LValue, TypedVal], TypedVal],
            select_generic: ta.Callable[[GenericExpr], ExprNode],
    ) -> None:
        super().__init__()

        self._s = state
        self._lower_expr = lower_expr
        self._store_lvalue = store_lvalue
        self._select_generic = select_generic

    def _unwrap_generic(self, node: ExprNode) -> ExprNode:
        while isinstance(node, GenericExpr):
            node = self._select_generic(node)
        return node

    def infer_array_length(self, ty: ArrayType, init: InitList | ExprNode) -> ArrayType:
        if isinstance(init, GenericExpr):
            init = self._unwrap_generic(init)

        if isinstance(init, StringLitExpr):
            bs, esz = parse_string_parts_typed(init.parts)
            return ArrayType(ty.elem, len(bs) // esz + 1)

        if isinstance(init, InitList):
            if _is_char_array(ty) and len(init.items) == 1 and isinstance(init.items[0].value, StringLitExpr):
                bs, esz = parse_string_parts_typed(init.items[0].value.parts)
                return ArrayType(ty.elem, len(bs) // esz + 1)
            max_idx = 0
            cur = 0
            pos = 0
            items = init.items
            while pos < len(items):
                item = items[pos]
                if item.designators and isinstance(item.designators[0], IndexDesignator):
                    des = item.designators[0]
                    cur = self._s.const_eval.eval_int(des.end_index if des.end_index is not None else des.index)
                    pos += 1
                elif self._needs_brace_elision(ty.elem, item):
                    pos = self._skip_brace_elided(ty.elem, items, pos)
                else:
                    pos += 1
                cur += 1
                max_idx = max(max_idx, cur)
            return ArrayType(ty.elem, max_idx)

        raise LowerError('cannot infer array length from initializer')

    def _needs_brace_elision(self, target_ty: CType, item: InitItem) -> bool:
        if item.designators:
            return False

        if not isinstance(target_ty, (ArrayType, RecordRefType)):
            return False

        if isinstance(item.value, InitList):
            return False

        val = self._unwrap_generic(item.value) if isinstance(item.value, GenericExpr) else item.value

        if _is_char_array(target_ty) and isinstance(val, StringLitExpr):
            return False

        if isinstance(target_ty, RecordRefType):
            if isinstance(val, CompoundLitExpr):
                return False

            vty = self._infer_static_expr_type(val)
            if isinstance(vty, RecordRefType) and vty.record_id == target_ty.record_id:
                return False

        return True

    def _skip_brace_elided(self, ty: CType, items: ta.Sequence[InitItem], pos: int) -> int:
        """Advance `pos` across `items` by the number of flat initializer elements consumed by `ty`."""

        if pos >= len(items) or items[pos].designators:
            return pos

        if isinstance(ty, ArrayType):
            if _is_char_array(ty) and isinstance(items[pos].value, StringLitExpr):
                return pos + 1

            count = ty.length if ty.length is not None else 0
            for _ in range(count):
                if pos >= len(items) or items[pos].designators:
                    break
                if self._needs_brace_elision(ty.elem, items[pos]):
                    pos = self._skip_brace_elided(ty.elem, items, pos)
                else:
                    pos += 1
            return pos

        if isinstance(ty, RecordRefType):
            rl = self._s.layout.record_layout(ty.record_id)

            if self._s.records.get(ty.record_id).is_union:
                if rl.fields:
                    fl = rl.fields[0]
                    if self._needs_brace_elision(fl.ty, items[pos]):
                        return self._skip_brace_elided(fl.ty, items, pos)
                    return pos + 1
                return pos

            for fl in rl.fields:
                if pos >= len(items) or items[pos].designators:
                    break
                if fl.name is None and fl.bit_width is not None:
                    continue
                if self._needs_brace_elision(fl.ty, items[pos]):
                    pos = self._skip_brace_elided(fl.ty, items, pos)
                else:
                    pos += 1

            return pos

        return pos + 1

    ##
    # Static / global initializers -> `list[DataItem]`.

    def build_static_init(self, ty: CType, init: InitList | ExprNode) -> list[DataItem]:
        size = self._s.layout.size_of(ty)
        img = _StaticImage(size, ptr_size=self._s.target.ptr_size)
        self._fill_static(img, 0, ty, init)
        return img.to_data_items()

    def _fill_static(
            self,
            img: _StaticImage,
            base_off: int,
            ty: CType,
            init: InitList | ExprNode,
    ) -> None:
        if isinstance(init, GenericExpr):
            init = self._unwrap_generic(init)

        if isinstance(init, CompoundLitExpr) and isinstance(ty, (RecordRefType, ArrayType)):
            self._fill_static(img, base_off, ty, init.init)
            return

        if isinstance(ty, ArrayType):
            self._fill_static_array(img, base_off, ty, init)
            return

        if isinstance(ty, RecordRefType):
            self._fill_static_record(img, base_off, ty, init)
            return

        # Scalar initializer (allow single-element `{val}` or `{}` brace wrapping per C11).
        if isinstance(init, InitList):
            if not init.items:
                return
            self._fill_static(img, base_off, ty, init.items[0].value)
            return

        if isinstance(ty, FloatType):
            if ty.kind is FloatKind.LONG_DOUBLE and self._s.target.long_double_size != 8:
                raise LowerError(
                    f'long double ({self._s.target.long_double_size}-byte ABI) is not supported '
                    f'on target {self._s.target.name!r}',
                )

            fval = self._eval_static_float(init)
            img.put_float(base_off, 4 if ty.kind is FloatKind.FLOAT else 8, fval)
            return

        if isinstance(ty, PtrType):
            sym_ref = self._try_eval_static_addr(init)
            if sym_ref is not None:
                img.put_reloc(base_off, sym_ref)
                return
            ival = self._s.const_eval.eval_int(init)
            img.put_int(base_off, self._s.target.ptr_size, ival)
            return

        sz = self._s.layout.size_of(ty)
        if sz > 8:
            raise LowerError(f'{sz * 8}-bit scalar static initializer is not supported')

        if sz == self._s.target.ptr_size:
            sym_ref = self._try_eval_static_addr(init)
            if sym_ref is not None:
                img.put_reloc(base_off, sym_ref)
                return

        ival = self._eval_static_int(init, is_bool=isinstance(ty, IntType) and ty.is_bool)
        img.put_int(base_off, sz, ival)

    def _eval_static_int(self, node: ExprNode, *, is_bool: bool = False) -> int:
        inferred = self._infer_static_expr_type(node)
        if isinstance(inferred, FloatType):
            fval = self._eval_static_float(node)
            return (1 if fval != 0.0 else 0) if is_bool else int(fval)

        ival = self._s.const_eval.eval_int(node)
        return (1 if ival != 0 else 0) if is_bool else ival

    def _fill_static_array(
            self,
            img: _StaticImage,
            base_off: int,
            ty: ArrayType,
            init: InitList | ExprNode,
    ) -> None:
        if isinstance(init, StringLitExpr):
            bs, esz = parse_string_parts_typed(init.parts)
            elem_sz = self._s.layout.size_of(ty.elem)
            length = ty.length if ty.length is not None else len(bs) // esz + 1
            byte_len = length * elem_sz
            if ty.length is None:
                img.ensure_size(base_off + byte_len)
            img.put_bytes(base_off, bs[:byte_len])
            return

        if not isinstance(init, InitList):
            raise LowerError('unsupported static array initializer')

        if _is_char_array(ty) and len(init.items) == 1 and not init.items[0].designators:
            if isinstance(init.items[0].value, StringLitExpr):
                bs, esz = parse_string_parts_typed(init.items[0].value.parts)
                elem_sz = self._s.layout.size_of(ty.elem)
                length = ty.length if ty.length is not None else len(bs) // esz + 1
                byte_len = length * elem_sz
                if ty.length is None:
                    img.ensure_size(base_off + byte_len)
                img.put_bytes(base_off, bs[:byte_len])
                return

        elem_sz = self._s.layout.size_of(ty.elem)
        arr_len = ty.length
        items = init.items
        idx = 0
        pos = 0
        while pos < len(items):
            item = items[pos]
            if item.designators and isinstance(item.designators[0], IndexDesignator):
                des = item.designators[0]
                lo = self._s.const_eval.eval_int(des.index)
                hi = self._s.const_eval.eval_int(des.end_index) if des.end_index is not None else lo
                for k in range(lo, hi + 1):
                    if arr_len is None or k < arr_len:
                        if arr_len is None:
                            img.ensure_size(base_off + (k + 1) * elem_sz)
                        self._fill_static_designated(
                            img,
                            base_off + k * elem_sz,
                            ty.elem,
                            item.designators[1:],
                            item.value,
                        )
                idx = hi + 1
                pos += 1
                continue

            if arr_len is not None and idx >= arr_len:
                break
            sub_off = base_off + idx * elem_sz
            if arr_len is None:
                img.ensure_size(sub_off + elem_sz)
            if self._needs_brace_elision(ty.elem, item):
                pos = self._fill_static_brace_elided(img, sub_off, ty.elem, items, pos)
            else:
                self._fill_static(img, sub_off, ty.elem, item.value)
                pos += 1
            idx += 1

    def _find_field_step(self, rl: ta.Any, fname: str) -> tuple[int, ta.Any, bool] | None:
        """
        Resolve `fname` against `rl.fields`.

        Returns `(field_index, field_layout, is_direct)`. When `is_direct` is False, `field_layout` is the
        enclosing anonymous sub-record containing promoted member `fname`.
        """

        for k, cand in enumerate(rl.fields):
            if cand.name == fname:
                return k, cand, True

        for k, cand in enumerate(rl.fields):
            if cand.name is None and isinstance(cand.ty, RecordRefType):
                sub_rl = self._s.layout.record_layout(cand.ty.record_id)
                if fname in sub_rl.by_name:
                    return k, cand, False

        return None

    def _fill_static_record(
            self,
            img: _StaticImage,
            base_off: int,
            ty: RecordRefType,
            init: InitList | ExprNode,
    ) -> None:
        if not isinstance(init, InitList):
            raise LowerError('record static initializer must be brace-enclosed')
        rl = self._s.layout.record_layout(ty.record_id)
        if not init.items:
            return

        is_union = self._s.records.get(ty.record_id).is_union
        items = init.items
        fidx = 0
        pos = 0
        while pos < len(items):
            item = items[pos]
            if item.designators and isinstance(item.designators[0], FieldDesignator):
                pos = self._fill_static_record_desig(img, base_off, ty, item.designators, items, pos)
                fidx = len(rl.fields)
                continue

            if is_union:
                if rl.fields:
                    fl = rl.fields[0]
                    if self._needs_brace_elision(fl.ty, item):
                        pos = self._fill_static_brace_elided(img, base_off + fl.offset, fl.ty, items, pos)
                    else:
                        self._fill_static_field(img, base_off, fl, (), item.value)
                        pos += 1
                else:
                    pos += 1
                continue

            while fidx < len(rl.fields) and rl.fields[fidx].name is None and rl.fields[fidx].bit_width is not None:
                fidx += 1
            if fidx >= len(rl.fields):
                break
            fl = rl.fields[fidx]
            if self._needs_brace_elision(fl.ty, item):
                pos = self._fill_static_brace_elided(img, base_off + fl.offset, fl.ty, items, pos)
            else:
                self._fill_static_field(img, base_off, fl, (), item.value)
                pos += 1
            fidx += 1

    def _fill_static_record_desig(
            self,
            img: _StaticImage,
            base_off: int,
            ty: RecordRefType,
            desigs: ta.Sequence[ta.Any],
            items: ta.Sequence[InitItem],
            pos: int,
    ) -> int:
        rl = self._s.layout.record_layout(ty.record_id)
        is_union = self._s.records.get(ty.record_id).is_union
        head = desigs[0]
        if not isinstance(head, FieldDesignator):
            raise LowerError(f'expected field designator for record {ty!r}, got {head!r}')

        step = self._find_field_step(rl, head.name)
        if step is None:
            raise LowerError(f'unknown designated field {head.name!r} in record {ty!r}')
        k, fl, is_direct = step

        if not is_direct:
            pos = self._fill_static_record_desig(img, base_off + fl.offset, fl.ty, desigs, items, pos)
        elif len(desigs) > 1:
            if isinstance(fl.ty, RecordRefType) and isinstance(desigs[1], FieldDesignator):
                pos = self._fill_static_record_desig(img, base_off + fl.offset, fl.ty, desigs[1:], items, pos)
            else:
                self._fill_static_field(img, base_off, fl, desigs[1:], items[pos].value)
                pos += 1
        else:
            self._fill_static_field(img, base_off, fl, (), items[pos].value)
            pos += 1

        # C11 §6.7.9 ¶17: subsequent undesignated items continue sequentially inside this struct.
        if not is_union:
            fidx = k + 1
            while pos < len(items) and not items[pos].designators:
                while fidx < len(rl.fields) and rl.fields[fidx].name is None and rl.fields[fidx].bit_width is not None:
                    fidx += 1
                if fidx >= len(rl.fields):
                    break
                nfl = rl.fields[fidx]
                if self._needs_brace_elision(nfl.ty, items[pos]):
                    pos = self._fill_static_brace_elided(img, base_off + nfl.offset, nfl.ty, items, pos)
                else:
                    self._fill_static_field(img, base_off, nfl, (), items[pos].value)
                    pos += 1
                fidx += 1

        return pos

    def _fill_static_field(
            self,
            img: _StaticImage,
            rec_base: int,
            fl: ta.Any,
            rest_des: ta.Sequence[ta.Any],
            val: InitList | ExprNode,
    ) -> None:
        if rest_des:
            self._fill_static_designated(img, rec_base + fl.offset, fl.ty, rest_des, val)
            return

        if fl.bit_width is not None:
            raw_val = val
            if isinstance(raw_val, InitList):
                if not raw_val.items:
                    return
                raw_val = raw_val.items[0].value
            if not isinstance(raw_val, ExprNode):
                raise LowerError('bitfield static initializer must be an integer constant expression')
            ival = self._eval_static_int(raw_val, is_bool=isinstance(fl.ty, IntType) and fl.ty.is_bool)
            img.put_bitfield(
                rec_base + fl.offset,
                fl.bit_storage_bytes or self._s.layout.size_of(fl.ty),
                fl.bit_offset or 0,
                fl.bit_width,
                ival,
            )
            return

        self._fill_static(img, rec_base + fl.offset, fl.ty, val)

    def _fill_static_designated(
            self,
            img: _StaticImage,
            base_off: int,
            ty: CType,
            rest: ta.Sequence[ta.Any],
            val: InitList | ExprNode,
    ) -> None:
        if not rest:
            self._fill_static(img, base_off, ty, val)
            return

        head = rest[0]

        if isinstance(head, FieldDesignator) and isinstance(ty, RecordRefType):
            fl = self._s.layout.record_layout(ty.record_id).by_name[head.name]
            self._fill_static_field(img, base_off, fl, rest[1:], val)
            return

        if isinstance(head, IndexDesignator) and isinstance(ty, ArrayType):
            lo = self._s.const_eval.eval_int(head.index)
            hi = self._s.const_eval.eval_int(head.end_index) if head.end_index is not None else lo
            elem_sz = self._s.layout.size_of(ty.elem)
            for k in range(lo, hi + 1):
                self._fill_static_designated(img, base_off + k * elem_sz, ty.elem, rest[1:], val)
            return

        raise LowerError(f'invalid nested static designator {head!r} for type {ty!r}')

    def _fill_static_brace_elided(
            self,
            img: _StaticImage,
            base_off: int,
            ty: CType,
            items: ta.Sequence[InitItem],
            pos: int,
    ) -> int:
        if pos >= len(items) or items[pos].designators:
            return pos

        if isinstance(ty, ArrayType):
            if _is_char_array(ty) and isinstance(items[pos].value, StringLitExpr):
                self._fill_static(img, base_off, ty, items[pos].value)
                return pos + 1
            count = ty.length if ty.length is not None else len(items) - pos
            elem_sz = self._s.layout.size_of(ty.elem)
            for idx in range(count):
                if pos >= len(items) or items[pos].designators:
                    break
                sub_off = base_off + idx * elem_sz
                if ty.length is None:
                    img.ensure_size(sub_off + elem_sz)
                if self._needs_brace_elision(ty.elem, items[pos]):
                    pos = self._fill_static_brace_elided(img, sub_off, ty.elem, items, pos)
                else:
                    self._fill_static(img, sub_off, ty.elem, items[pos].value)
                    pos += 1
            return pos

        if isinstance(ty, RecordRefType):
            rl = self._s.layout.record_layout(ty.record_id)
            if self._s.records.get(ty.record_id).is_union:
                if rl.fields:
                    fl = rl.fields[0]
                    if self._needs_brace_elision(fl.ty, items[pos]):
                        return self._fill_static_brace_elided(img, base_off + fl.offset, fl.ty, items, pos)
                    self._fill_static_field(img, base_off, fl, (), items[pos].value)
                    return pos + 1
                return pos
            for fl in rl.fields:
                if pos >= len(items) or items[pos].designators:
                    break
                if fl.name is None and fl.bit_width is not None:
                    continue
                if self._needs_brace_elision(fl.ty, items[pos]):
                    pos = self._fill_static_brace_elided(img, base_off + fl.offset, fl.ty, items, pos)
                else:
                    self._fill_static_field(img, base_off, fl, (), items[pos].value)
                    pos += 1
            return pos

        self._fill_static(img, base_off, ty, items[pos].value)
        return pos + 1

    def _eval_static_float(self, node: ExprNode) -> float:
        if isinstance(node, GenericExpr):
            return self._eval_static_float(self._unwrap_generic(node))

        if isinstance(node, FloatLitExpr):
            val, fty = parse_float_literal(node.raw)
            return trunc_f32(val) if (isinstance(fty, FloatType) and fty.kind is FloatKind.FLOAT) else val

        if isinstance(node, CallExpr) and isinstance(node.callee, IdentExpr):
            nm = node.callee.name
            if nm in (
                '__builtin_inf', '__builtin_inff', '__builtin_infl',
                '__builtin_huge_val', '__builtin_huge_valf', '__builtin_huge_vall',
            ):
                return float('inf')
            if nm in ('__builtin_nan', '__builtin_nanf', '__builtin_nanl'):
                return float('nan')

        if isinstance(node, UnaryExpr) and node.op == '-':
            return -self._eval_static_float(node.operand)

        if isinstance(node, UnaryExpr) and node.op == '+':
            return self._eval_static_float(node.operand)

        if isinstance(node, CastExpr):
            return self._eval_static_float(node.expr)

        if isinstance(node, CommaExpr):
            return self._eval_static_float(node.exprs[-1])

        if isinstance(node, TernaryExpr):
            cond = self._s.const_eval.eval_int(node.cond)
            if cond != 0:
                return float(cond) if node.if_true is None else self._eval_static_float(node.if_true)
            return self._eval_static_float(node.if_false)

        if isinstance(node, BinaryExpr) and node.op in ('+', '-', '*', '/'):
            lhs = self._eval_static_float(node.left)
            rhs = self._eval_static_float(node.right)
            if node.op == '+':
                return lhs + rhs
            if node.op == '-':
                return lhs - rhs
            if node.op == '*':
                return lhs * rhs
            if rhs == 0.0:
                return float('inf') if lhs > 0.0 else (float('-inf') if lhs < 0.0 else float('nan'))
            return lhs / rhs

        return float(self._s.const_eval.eval_int(node))

    def emit_static_compound_lit(self, ty: CType, init: InitList) -> str:
        if isinstance(ty, ArrayType) and ty.length is None:
            ty = self.infer_array_length(ty, init)
        idx = self._s.next_static_id()
        ir_name = f'.Lclit_{idx}'
        data_items = self.build_static_init(ty, init)
        self._s.globals_list.append(IrGlobal(
            name=ir_name,
            align=self._s.layout.align_of(ty),
            linkage=Linkage.INTERNAL,
            readonly=False,
            items=tuple(data_items),
        ))
        self._s.defined_symbols.add(ir_name)
        return ir_name

    def _try_eval_static_addr(self, node: ExprNode) -> DataSymRef | None:
        if isinstance(node, GenericExpr):
            return self._try_eval_static_addr(self._unwrap_generic(node))

        if isinstance(node, CastExpr):
            return self._try_eval_static_addr(node.expr)

        if isinstance(node, CommaExpr):
            return self._try_eval_static_addr(node.exprs[-1])

        if isinstance(node, TernaryExpr):
            try:
                cond = self._s.const_eval.eval_int(node.cond)
            except (TypeCheckError, LowerError):
                return None
            branch = node.if_true if cond != 0 else node.if_false
            return self._try_eval_static_addr(branch) if branch is not None else None

        if isinstance(node, StringLitExpr):
            raw, esz = parse_string_parts_typed(node.parts)
            return DataSymRef(self._s.intern_string(raw, elem_size=esz), 0)

        if isinstance(node, CompoundLitExpr):
            ty = self._s.type_resolver.resolve_type_name(node.type_name)
            return DataSymRef(self.emit_static_compound_lit(ty, node.init), 0)

        if isinstance(node, IdentExpr):
            sym = self._s.scopes.lookup_symbol(node.name)
            if sym is not None and sym.kind in (SymKind.GLOBAL, SymKind.FUNC, SymKind.STATIC_LOCAL):
                if isinstance(sym.ty, (ArrayType, FuncType)):
                    return DataSymRef(sym.ir_name, 0)

        if isinstance(node, UnaryExpr) and node.op == '&':
            return self._try_eval_static_lvalue_addr(node.operand)

        if isinstance(node, UnaryExpr) and node.op == '*':
            inner = self._try_eval_static_addr(node.operand)
            if inner is not None:
                ity = self._infer_static_expr_type(node.operand)
                if isinstance(ity, FuncType) or (isinstance(ity, PtrType) and isinstance(ity.pointee, FuncType)):
                    return inner

        if isinstance(node, (MemberExpr, IndexExpr)):
            lv_ty = self._static_lvalue_type(node)
            if isinstance(lv_ty, ArrayType):
                return self._try_eval_static_lvalue_addr(node)

        if isinstance(node, BinaryExpr) and node.op in ('+', '-'):
            base = self._try_eval_static_addr(node.left)
            if base is not None:
                off = self._s.const_eval.eval_int(node.right)
                # Scale offset if pointer arithmetic on typed static address.
                stride = self._static_ptr_stride(node.left)
                if node.op == '-':
                    off = -off
                return DataSymRef(base.symbol, base.offset + off * stride)

            if node.op == '+':
                base = self._try_eval_static_addr(node.right)
                if base is not None:
                    off = self._s.const_eval.eval_int(node.left)
                    stride = self._static_ptr_stride(node.right)
                    return DataSymRef(base.symbol, base.offset + off * stride)

        return None

    def _static_ptr_stride(self, node: ExprNode) -> int:
        try:
            infer = self._s.const_eval._infer_expr_type  # noqa: SLF001
            ty = infer(node) if infer is not None else None
        except (TypeCheckError, LowerError):
            return 1

        if isinstance(ty, ArrayType):
            return self._s.layout.size_of(ty.elem)

        if isinstance(ty, PtrType):
            return self._s.layout.size_of(ty.pointee)

        return 1

    def _try_eval_static_lvalue_addr(self, node: ExprNode) -> DataSymRef | None:
        if isinstance(node, GenericExpr):
            return self._try_eval_static_lvalue_addr(self._unwrap_generic(node))

        if isinstance(node, IdentExpr):
            sym = self._s.scopes.lookup_symbol(node.name)
            if sym is not None and sym.kind in (SymKind.GLOBAL, SymKind.FUNC, SymKind.STATIC_LOCAL):
                return DataSymRef(sym.ir_name, 0)
            return None

        if isinstance(node, StringLitExpr):
            return self._try_eval_static_addr(node)

        if isinstance(node, CompoundLitExpr):
            return self._try_eval_static_addr(node)

        if isinstance(node, UnaryExpr) and node.op == '*':
            return self._try_eval_static_addr(node.operand)

        if isinstance(node, MemberExpr):
            if node.via_ptr:
                base = self._try_eval_static_addr(node.base)
                if base is None:
                    return None

                ptr_ty = self._infer_static_expr_type(node.base)

                if isinstance(ptr_ty, PtrType) and isinstance(ptr_ty.pointee, RecordRefType):
                    fl = self._s.layout.record_layout(ptr_ty.pointee.record_id).by_name.get(node.member)
                    if fl is not None:
                        return DataSymRef(base.symbol, base.offset + fl.offset)

                return None

            base = self._try_eval_static_lvalue_addr(node.base)
            if base is None:
                return None

            base_ty = self._static_lvalue_type(node.base)

            if isinstance(base_ty, RecordRefType):
                fl = self._s.layout.record_layout(base_ty.record_id).by_name.get(node.member)
                if fl is not None:
                    return DataSymRef(base.symbol, base.offset + fl.offset)

            return None

        if isinstance(node, IndexExpr):
            base = self._try_eval_static_lvalue_addr(node.base)
            if base is None:
                base = self._try_eval_static_addr(node.base)
            if base is None:
                return None

            base_ty = self._static_lvalue_type(node.base)
            if base_ty is None:
                base_ty = self._infer_static_expr_type(node.base)

            if isinstance(base_ty, ArrayType):
                idx = self._s.const_eval.eval_int(node.index)
                return DataSymRef(base.symbol, base.offset + idx * self._s.layout.size_of(base_ty.elem))

            if isinstance(base_ty, PtrType):
                idx = self._s.const_eval.eval_int(node.index)
                return DataSymRef(base.symbol, base.offset + idx * self._s.layout.size_of(base_ty.pointee))

            return None

        return None

    def _infer_static_expr_type(self, node: ExprNode) -> CType | None:
        try:
            infer = self._s.const_eval._infer_expr_type  # noqa: SLF001
            return infer(node) if infer is not None else None
        except (TypeCheckError, LowerError):
            return None

    def _static_lvalue_type(self, node: ExprNode) -> CType | None:
        if isinstance(node, GenericExpr):
            return self._static_lvalue_type(self._unwrap_generic(node))

        if isinstance(node, IdentExpr):
            sym = self._s.scopes.lookup_symbol(node.name)
            return sym.ty if sym is not None else None

        if isinstance(node, UnaryExpr) and node.op == '*':
            pt = self._infer_static_expr_type(node.operand)
            if isinstance(pt, PtrType):
                return pt.pointee
            return None

        if isinstance(node, MemberExpr):
            if node.via_ptr:
                pt = self._infer_static_expr_type(node.base)
                bt = pt.pointee if isinstance(pt, PtrType) else None
            else:
                bt = self._static_lvalue_type(node.base)
            if isinstance(bt, RecordRefType):
                fl = self._s.layout.record_layout(bt.record_id).by_name.get(node.member)
                return fl.ty if fl is not None else None

        if isinstance(node, IndexExpr):
            bt = self._static_lvalue_type(node.base) or self._infer_static_expr_type(node.base)
            if isinstance(bt, ArrayType):
                return bt.elem
            if isinstance(bt, PtrType):
                return bt.pointee

        return None

    ##
    # Local stack initializers (supports nested `.a.b[i].c`, `[lo ... hi]`, and brace elision).

    def emit_local_init(self, addr: IrValue, ty: CType, init: InitList | ExprNode) -> None:
        if isinstance(init, GenericExpr):
            init = self._unwrap_generic(init)

        fb = self._s.cur_fb()

        if isinstance(ty, ArrayType):
            fb.emit(ZeroMem(addr, self._s.layout.size_of(ty)))

            if isinstance(init, StringLitExpr):
                bs, esz = parse_string_parts_typed(init.parts)
                elem_sz = self._s.layout.size_of(ty.elem)
                limit = (ty.length if ty.length is not None else len(bs) // esz + 1) * elem_sz
                for i, b in enumerate(bs[:limit]):
                    fb.emit(Store(self._s.ptr_add_const(addr, i), IntConst(b, IR_U8), IR_U8))
                return

            if isinstance(init, InitList):
                if _is_char_array(ty) and len(init.items) == 1 and not init.items[0].designators:
                    if isinstance(init.items[0].value, StringLitExpr):
                        self.emit_local_init(addr, ty, init.items[0].value)
                        return
                elem_sz = self._s.layout.size_of(ty.elem)
                items = init.items
                idx = 0
                pos = 0
                while pos < len(items):
                    item = items[pos]
                    if item.designators and isinstance(item.designators[0], IndexDesignator):
                        des = item.designators[0]
                        lo = self._s.const_eval.eval_int(des.index)
                        hi = self._s.const_eval.eval_int(des.end_index) if des.end_index is not None else lo
                        for k in range(lo, hi + 1):
                            sub_addr = self._s.ptr_add_const(addr, k * elem_sz)
                            self._emit_designated_tail(sub_addr, ty.elem, item.designators[1:], item.value)
                        idx = hi + 1
                        pos += 1
                        continue
                    sub_addr = self._s.ptr_add_const(addr, idx * elem_sz)
                    if self._needs_brace_elision(ty.elem, item):
                        pos = self._emit_local_brace_elided(sub_addr, ty.elem, items, pos)
                    else:
                        self.emit_local_init(sub_addr, ty.elem, item.value)
                        pos += 1
                    idx += 1
                return

            raise LowerError('unsupported local array initializer')

        if isinstance(ty, RecordRefType):
            if isinstance(init, InitList):
                rl = self._s.layout.record_layout(ty.record_id)
                is_union = self._s.records.get(ty.record_id).is_union
                fb.emit(ZeroMem(addr, rl.size))
                items = init.items
                fidx = 0
                pos = 0
                while pos < len(items):
                    item = items[pos]
                    if item.designators and isinstance(item.designators[0], FieldDesignator):
                        pos = self._emit_local_record_desig(addr, ty, item.designators, items, pos)
                        fidx = len(rl.fields)
                        continue
                    if is_union:
                        if rl.fields:
                            fl = rl.fields[0]
                            sub_addr = self._s.ptr_add_const(addr, fl.offset)
                            if fl.bit_width is not None and isinstance(item.value, ExprNode):
                                self._store_lvalue(
                                    LValue(sub_addr, fl.ty, fl.bit_offset, fl.bit_width, fl.bit_storage_bytes),
                                    self._lower_expr(item.value),
                                )
                                pos += 1
                            elif self._needs_brace_elision(fl.ty, item):
                                pos = self._emit_local_brace_elided(sub_addr, fl.ty, items, pos)
                            else:
                                self.emit_local_init(sub_addr, fl.ty, item.value)
                                pos += 1
                        else:
                            pos += 1
                        continue
                    while (
                        fidx < len(rl.fields)
                        and rl.fields[fidx].name is None
                        and rl.fields[fidx].bit_width is not None
                    ):
                        fidx += 1
                    if fidx >= len(rl.fields):
                        break
                    fl = rl.fields[fidx]
                    sub_addr = self._s.ptr_add_const(addr, fl.offset)
                    if fl.bit_width is not None and isinstance(item.value, ExprNode):
                        rhs = self._lower_expr(item.value)
                        self._store_lvalue(
                            LValue(sub_addr, fl.ty, fl.bit_offset, fl.bit_width, fl.bit_storage_bytes),
                            rhs,
                        )
                        pos += 1
                    elif self._needs_brace_elision(fl.ty, item):
                        pos = self._emit_local_brace_elided(sub_addr, fl.ty, items, pos)
                    else:
                        self.emit_local_init(sub_addr, fl.ty, item.value)
                        pos += 1
                    fidx += 1
                return
            rhs = self._lower_expr(init)
            fb.emit(Blit(dst=addr, src=rhs.val, size=self._s.layout.size_of(ty)))
            return

        if isinstance(init, InitList):
            if not init.items:
                fb.emit(ZeroMem(addr, self._s.layout.size_of(ty)))
                return
            self.emit_local_init(addr, ty, init.items[0].value)
            return

        rhs = self._lower_expr(init)
        conv = self._s.convert(rhs, ty)
        sc_ty = self._s.typeconv.to_ir_scalar(ty)
        if is_atomic_type(ty):
            fb.emit(AtomicStore(addr, conv.val, sc_ty, MemoryOrder.SEQ_CST))
        else:
            fb.emit(Store(addr, conv.val, sc_ty, volatile=is_volatile_type(ty)))

    def _emit_local_brace_elided(
            self,
            addr: IrValue,
            ty: CType,
            items: ta.Sequence[InitItem],
            pos: int,
    ) -> int:
        if pos >= len(items) or items[pos].designators:
            return pos

        if isinstance(ty, ArrayType):
            if _is_char_array(ty) and isinstance(items[pos].value, StringLitExpr):
                self.emit_local_init(addr, ty, items[pos].value)
                return pos + 1
            count = ty.length if ty.length is not None else 0
            elem_sz = self._s.layout.size_of(ty.elem)
            for idx in range(count):
                if pos >= len(items) or items[pos].designators:
                    break
                sub_addr = self._s.ptr_add_const(addr, idx * elem_sz)
                if self._needs_brace_elision(ty.elem, items[pos]):
                    pos = self._emit_local_brace_elided(sub_addr, ty.elem, items, pos)
                else:
                    self.emit_local_init(sub_addr, ty.elem, items[pos].value)
                    pos += 1
            return pos

        if isinstance(ty, RecordRefType):
            rl = self._s.layout.record_layout(ty.record_id)
            if self._s.records.get(ty.record_id).is_union:
                if rl.fields:
                    fl = rl.fields[0]
                    sub_addr = self._s.ptr_add_const(addr, fl.offset)
                    if self._needs_brace_elision(fl.ty, items[pos]):
                        return self._emit_local_brace_elided(sub_addr, fl.ty, items, pos)
                    self.emit_local_init(sub_addr, fl.ty, items[pos].value)
                    return pos + 1
                return pos
            for fl in rl.fields:
                if pos >= len(items) or items[pos].designators:
                    break
                if fl.name is None and fl.bit_width is not None:
                    continue
                sub_addr = self._s.ptr_add_const(addr, fl.offset)
                val_node = items[pos].value
                if fl.bit_width is not None and isinstance(val_node, ExprNode):
                    self._store_lvalue(
                        LValue(sub_addr, fl.ty, fl.bit_offset, fl.bit_width, fl.bit_storage_bytes),
                        self._lower_expr(val_node),
                    )
                    pos += 1
                elif self._needs_brace_elision(fl.ty, items[pos]):
                    pos = self._emit_local_brace_elided(sub_addr, fl.ty, items, pos)
                else:
                    self.emit_local_init(sub_addr, fl.ty, items[pos].value)
                    pos += 1
            return pos

        self.emit_local_init(addr, ty, items[pos].value)
        return pos + 1

    def _emit_local_record_desig(
            self,
            addr: IrValue,
            ty: RecordRefType,
            desigs: ta.Sequence[ta.Any],
            items: ta.Sequence[InitItem],
            pos: int,
    ) -> int:
        rl = self._s.layout.record_layout(ty.record_id)
        is_union = self._s.records.get(ty.record_id).is_union
        head = desigs[0]
        if not isinstance(head, FieldDesignator):
            raise LowerError(f'expected field designator for record {ty!r}, got {head!r}')

        step = self._find_field_step(rl, head.name)
        if step is None:
            raise LowerError(f'unknown designated field {head.name!r} in record {ty!r}')
        k, fl, is_direct = step
        sub_addr = self._s.ptr_add_const(addr, fl.offset)

        if not is_direct:
            pos = self._emit_local_record_desig(sub_addr, fl.ty, desigs, items, pos)
        elif len(desigs) > 1:
            if isinstance(fl.ty, RecordRefType) and isinstance(desigs[1], FieldDesignator):
                pos = self._emit_local_record_desig(sub_addr, fl.ty, desigs[1:], items, pos)
            else:
                self._emit_designated_tail(sub_addr, fl.ty, desigs[1:], items[pos].value)
                pos += 1
        else:
            val_node = items[pos].value
            if fl.bit_width is not None:
                raw_val = val_node if isinstance(val_node, ExprNode) else val_node.items[0].value
                if not isinstance(raw_val, ExprNode):
                    raise LowerError('nested init list not supported for bitfield')
                self._store_lvalue(
                    LValue(sub_addr, fl.ty, fl.bit_offset, fl.bit_width, fl.bit_storage_bytes),
                    self._lower_expr(raw_val),
                )
            else:
                self.emit_local_init(sub_addr, fl.ty, val_node)
            pos += 1

        if not is_union:
            fidx = k + 1
            while pos < len(items) and not items[pos].designators:
                while fidx < len(rl.fields) and rl.fields[fidx].name is None and rl.fields[fidx].bit_width is not None:
                    fidx += 1
                if fidx >= len(rl.fields):
                    break
                nfl = rl.fields[fidx]
                nsub = self._s.ptr_add_const(addr, nfl.offset)
                val_node = items[pos].value
                if nfl.bit_width is not None and isinstance(val_node, ExprNode):
                    self._store_lvalue(
                        LValue(nsub, nfl.ty, nfl.bit_offset, nfl.bit_width, nfl.bit_storage_bytes),
                        self._lower_expr(val_node),
                    )
                    pos += 1
                elif self._needs_brace_elision(nfl.ty, items[pos]):
                    pos = self._emit_local_brace_elided(nsub, nfl.ty, items, pos)
                else:
                    self.emit_local_init(nsub, nfl.ty, val_node)
                    pos += 1
                fidx += 1

        return pos

    def _emit_designated_tail(
            self,
            addr: IrValue,
            ty: CType,
            rest: ta.Sequence[ta.Any],
            val: InitList | ExprNode,
    ) -> None:
        if not rest:
            self.emit_local_init(addr, ty, val)
            return

        head = rest[0]

        if isinstance(head, FieldDesignator) and isinstance(ty, RecordRefType):
            fl = self._s.layout.record_layout(ty.record_id).by_name[head.name]
            sub_addr = self._s.ptr_add_const(addr, fl.offset)
            if not rest[1:] and fl.bit_width is not None and isinstance(val, ExprNode):
                self._store_lvalue(
                    LValue(sub_addr, fl.ty, fl.bit_offset, fl.bit_width, fl.bit_storage_bytes),
                    self._lower_expr(val),
                )
                return
            self._emit_designated_tail(sub_addr, fl.ty, rest[1:], val)
            return

        if isinstance(head, IndexDesignator) and isinstance(ty, ArrayType):
            lo = self._s.const_eval.eval_int(head.index)
            hi = self._s.const_eval.eval_int(head.end_index) if head.end_index is not None else lo
            elem_sz = self._s.layout.size_of(ty.elem)
            for k in range(lo, hi + 1):
                sub_addr = self._s.ptr_add_const(addr, k * elem_sz)
                self._emit_designated_tail(sub_addr, ty.elem, rest[1:], val)
            return

        raise LowerError(f'invalid nested designator {head!r} for type {ty!r}')
