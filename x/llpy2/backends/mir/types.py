"""
MIR type mapping, load/store/compare opcode selection, and conversion helpers (`MirTypeHelper`).
"""
import struct

from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import Const
from paal.mir.nodes import Conv
from paal.mir.nodes import Copy as MirCopy
from paal.mir.nodes import ScalarConst
from paal.mir.nodes import Ty
from paal.mir.nodes import Value
from paal.tools.c.types import FloatKind
from paal.tools.c.types import FloatType
from paal.tools.c.types import IntType
from paal.tools.c.types import PtrType
from paal.tools.c.types import as_int_type
from paal.tools.c.types import is_integer_type
from paal.tools.c.types import strip_atomic
from paal.utils import check

from ...errors import LowerError
from ...sema.nodes import SCmpOp
from ...sema.types import NoneSType
from ...sema.types import NullableSType
from ...sema.types import PtrSType
from ...sema.types import RefSType
from ...sema.types import ScalarSType
from ...sema.types import SemaTypeSystem
from ...sema.types import StructSType
from ...sema.types import SType
from ...sema.types import VoidSType
from ...sema.types import decay_st
from ...sema.types import is_bool_st
from ...sema.types import is_float_st
from ...sema.types import strip_atomic_st


##


_PACK_F32 = struct.Struct('<f').pack
_UNPACK_U32 = struct.Struct('<I').unpack
_PACK_F64 = struct.Struct('<d').pack
_UNPACK_U64 = struct.Struct('<Q').unpack


def pack_f32_bits(value: float) -> int:
    return _UNPACK_U32(_PACK_F32(value))[0]


def pack_f64_bits(value: float) -> int:
    return _UNPACK_U64(_PACK_F64(value))[0]


class MirTypeHelper:
    """Stateless type, opcode, and conversion helper mapping `SType` to `paal.mir` operations."""

    def __init__(self, *, types: SemaTypeSystem) -> None:
        super().__init__()

        self._types = types
        self._layout = types.layout

    def mir_ty(self, ty: SType) -> Ty | None:
        raw = strip_atomic_st(decay_st(ty))

        if isinstance(raw, (VoidSType, NoneSType)):
            return None

        if isinstance(raw, (PtrSType, RefSType, NullableSType)):
            return Ty.L

        if isinstance(raw, ScalarSType):
            cty = strip_atomic(raw.ctype)

            if isinstance(cty, FloatType):
                return Ty.S if cty.kind is FloatKind.FLOAT else Ty.D

            if is_integer_type(cty):
                return Ty.L if self._layout.size_of(cty) == 8 else Ty.W

            if isinstance(cty, PtrType):
                return Ty.L

        if isinstance(raw, StructSType):
            return Ty.L

        raise LowerError(f'unsupported SType in MirEmitter: {ty!r}')

    def load_op(self, ty: SType) -> str | None:
        raw = strip_atomic_st(ty)
        if not isinstance(raw, ScalarSType):
            return None

        cty = strip_atomic(raw.ctype)
        if not isinstance(cty, IntType):
            return None

        sz = self._layout.size_of(cty)
        if sz == 1:
            return 'loadsb' if cty.signed else 'loadub'
        if sz == 2:
            return 'loadsh' if cty.signed else 'loaduh'
        if sz == 4:
            return 'loadsw' if cty.signed else 'loaduw'

        return None

    def store_op(self, ty: SType) -> str | None:
        raw = strip_atomic_st(ty)
        if not isinstance(raw, ScalarSType):
            return None

        cty = strip_atomic(raw.ctype)
        if not isinstance(cty, IntType):
            return None

        sz = self._layout.size_of(cty)
        if sz == 1:
            return 'storeb'
        if sz == 2:
            return 'storeh'

        return None

    def is_signed(self, ty: SType) -> bool:
        raw = strip_atomic_st(ty)
        if isinstance(raw, ScalarSType):
            it = as_int_type(raw.ctype)
            return it.signed if it is not None else False
        return False

    def cmp_op(self, op: SCmpOp, ty: SType) -> str:
        raw = strip_atomic_st(decay_st(ty))

        if is_float_st(raw):
            mty = self.mir_ty(raw)
            suf = 's' if mty is Ty.S else 'd'
            return {
                SCmpOp.EQ: f'ceq{suf}',
                SCmpOp.NE: f'cne{suf}',
                SCmpOp.LT: f'clt{suf}',
                SCmpOp.LE: f'cle{suf}',
                SCmpOp.GT: f'cgt{suf}',
                SCmpOp.GE: f'cge{suf}',
            }[op]

        mty = self.mir_ty(raw)
        suf = 'l' if mty is Ty.L else 'w'
        if op is SCmpOp.EQ:
            return f'ceq{suf}'
        if op is SCmpOp.NE:
            return f'cne{suf}'

        sign = 's' if self.is_signed(raw) else 'u'
        return {
            SCmpOp.LT: f'c{sign}lt{suf}',
            SCmpOp.LE: f'c{sign}le{suf}',
            SCmpOp.GT: f'c{sign}gt{suf}',
            SCmpOp.GE: f'c{sign}ge{suf}',
        }[op]

    def to_cond(self, b: FunctionBuilder, val: Value, ty: SType) -> Value:
        mty = check.not_none(self.mir_ty(decay_st(ty)))

        if mty is Ty.W:
            return b.cmp('cnew', val, ScalarConst(0), ty=Ty.W)

        if mty is Ty.L:
            return b.cmp('cnel', val, ScalarConst(0), ty=Ty.W)

        return b.cmp('cned', val, b.from_bits(Const(0)), ty=Ty.W)

    def convert(self, b: FunctionBuilder, val: Value, src_ty: SType, dst_ty: SType) -> Value:
        clean_src = strip_atomic_st(decay_st(src_ty))
        clean_dst = strip_atomic_st(dst_ty)

        if isinstance(clean_dst, (StructSType, VoidSType, NoneSType)):
            return val

        if is_bool_st(clean_dst):
            return self.to_cond(b, val, clean_src)

        sm = self.mir_ty(clean_src)
        dm = self.mir_ty(clean_dst)
        if sm is dm or sm is None or dm is None:
            return val

        if sm is Ty.W and dm is Ty.L:
            d = b.tmp()
            b.emit(Conv(d, Ty.L, 'extsw' if self.is_signed(clean_src) else 'extuw', val))
            return d

        if sm is Ty.L and dm is Ty.W:
            d = b.tmp()
            b.emit(MirCopy(d, Ty.W, val))
            return d

        if dm is Ty.D and sm in (Ty.W, Ty.L):
            op = (
                ('sltof' if self.is_signed(clean_src) else 'ultof')
                if sm is Ty.L
                else ('swtof' if self.is_signed(clean_src) else 'uwtof')
            )
            d = b.tmp()
            b.emit(Conv(d, Ty.D, op, val))
            return d

        if sm is Ty.D and dm in (Ty.W, Ty.L):
            op = 'dtosi' if self.is_signed(clean_dst) else 'dtoui'
            d = b.tmp()
            b.emit(Conv(d, dm, op, val))
            return d

        raise LowerError(f'unsupported MIR conversion {clean_src!r} -> {clean_dst!r}')
