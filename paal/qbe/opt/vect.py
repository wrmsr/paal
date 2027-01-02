"""
Counted single-block loop auto-vectorizer - adapted from ``x/vect/vect.c``.

Targets innermost rotated (bottom-tested) counted loops made of a single basic block jumping back to itself:

    @L
        %i =l phi @P %i0, @L %i1
        ... straight-line body ...
        %i1 =l add %i, 1
        %c =w csltl %i1, %n
        jnz %c, @L, @E

and rewrites each legal loop into:

    @P -> @G      guard: enough iterations? runtime alias/overlap checks?
    @G -> @VP,@L
    @VP           scalar-to-vector splats, vector trip bound
    @V            widened loop (VF = T.vbytes // elem_bytes lanes per iteration; 64/32/8-bit)
    @M            horizontal reductions, resume values for @L
    @L            original scalar loop (runs 1..VF remainder iterations)

Keeping @L intact and leaving 1..VF iterations for it means every value live out of the loop remains defined by @L
without exit-value rewriting. Memory dependences are guarded dynamically: every (store, other access) pair with
distinct address SSA values is checked in @G for `|s0 - a0| >= T.vbytes`.
"""
import array
import typing as ta

from ...utils import dataclasses as dc
from ..analysis.cfg import if_graph
from ..analysis.cfg import new_blk
from ..ir.bits import wrap32
from ..ir.check import check
from ..ir.check import die
from ..ir.check import nn
from ..ir.dump import IrDumper
from ..ir.ops import J
from ..ir.ops import O
from ..ir.ops import is_load
from ..ir.ops import is_store
from ..ir.types import CBITS
from ..ir.types import CFGE
from ..ir.types import CFGT
from ..ir.types import CFLE
from ..ir.types import CFLT
from ..ir.types import CINE
from ..ir.types import CISGE
from ..ir.types import CISGT
from ..ir.types import CISLE
from ..ir.types import CISLT
from ..ir.types import CIUGE
from ..ir.types import CIUGT
from ..ir.types import CIULE
from ..ir.types import CIULT
from ..ir.types import CON_Z
from ..ir.types import KD
from ..ir.types import KL
from ..ir.types import KS
from ..ir.types import KV
from ..ir.types import KW
from ..ir.types import NCMPI
from ..ir.types import RCON
from ..ir.types import RTMP
from ..ir.types import TMP
from ..ir.types import TMP0
from ..ir.types import UINS
from ..ir.types import UPHI
from ..ir.types import USE_BID_MASK
from ..ir.types import USE_TY_SHIFT
from ..ir.types import Blk
from ..ir.types import Fn
from ..ir.types import Ins
from ..ir.types import Phi
from ..ir.types import R
from ..ir.types import Ref
from ..ir.types import Target
from ..ir.types import ref_type
from ..ir.types import ref_val
from ..ir.types import req
from ..ir.util import cmpop
from ..ir.util import cmpwlneg
from ..ir.util import get_con
from ..ir.util import is_cmp
from ..ir.util import is_con_bits
from ..ir.util import new_tmp
from ..ir.util import phiarg
from ..lite.bits import wrap64
from .fold import foldref


##


_XOUT = 0  # defined outside of the loop
_XPHI = 1  # phi of the loop header
_XINS = 2  # instruction of the loop body
_XSEL = 3  # FP min/max diamond phi of the loop tail

_KSKIP = 1     # nop, dbgloc, exit compare, matched min/max/abs helpers
_KSCAL = 2     # affine in the inductions; stays scalar (addresses)
_KIVN = 3      # induction increment
_KLOAD = 4     # consecutive 64/32/16/8-bit (or widening) load
_KSTORE = 5    # consecutive 64/32/16/8-bit (or narrowing) store
_KVEC = 6      # widened lane arithmetic (binary or unary)
_KVPASS = 7    # pass-through ext/trunc inside a vector loop
_KVSHIFT = 8   # constant-count lane shift
_KVMINMAX = 9  # widened sel1 integer min/max
_KVUNARY = 10  # pattern-matched unary vector op (abs, fp neg, in-reg convert)
_KVEXT = 11    # in-register narrow sign/zero extension inside a wider lane loop

_MAX_PHIS = 16
_MAX_CHECKS = 12
_MAX_SPLATS = 16
_MAX_LOOP_WEIGHT = 10_000_000

# Sub-lane value representation tags for KW/KS values inside a wider (lane_bytes == 8) vector loop.
_REP_NATIVE = 0
_REP_LO32 = 1   # KW in low 32 bits of 64-bit lane; upper 32 bits unspecified
_REP_S32 = 2    # KW sign-extended in 64-bit lane
_REP_U32 = 4    # KW zero-extended in 64-bit lane
_REP_SU32 = 6   # KW non-negative <= 0x7FFFFFFF (both sign- and zero-extended in 64-bit lane)
_REP_F32D = 8   # KS already widened to f64 via vloadsd (only consumed by exts)
_REP_F64S = 16  # KS marker for truncd(KD) (only consumed by stores -> vstoreds)

_VEC_OP_64: ta.Mapping[tuple[int, int], int] = frozendict({
    (O.add, KL): O.vaddl,
    (O.sub, KL): O.vsubl,
    (O.and_, KL): O.vand,
    (O.or_, KL): O.vor,
    (O.xor, KL): O.vxor,
    (O.neg, KL): O.vnegl,
    (O.add, KD): O.vaddd,
    (O.sub, KD): O.vsubd,
    (O.mul, KD): O.vmuld,
    (O.div, KD): O.vdivd,
    (O.neg, KD): O.vnegd,
    (O.sqrtd, KD): O.vsqrtd,
})

_VEC_OP_32: ta.Mapping[tuple[int, int], int] = frozendict({
    (O.add, KW): O.vaddw,
    (O.sub, KW): O.vsubw,
    (O.and_, KW): O.vand,
    (O.or_, KW): O.vor,
    (O.xor, KW): O.vxor,
    (O.neg, KW): O.vnegw,
    (O.add, KS): O.vadds,
    (O.sub, KS): O.vsubs,
    (O.mul, KS): O.vmuls,
    (O.div, KS): O.vdivs,
    (O.neg, KS): O.vnegs,
})

_VEC_OP_16: ta.Mapping[tuple[int, int], int] = frozendict({
    (O.add, KW): O.vaddh,
    (O.sub, KW): O.vsubh,
    (O.mul, KW): O.vmulh,
    (O.and_, KW): O.vand,
    (O.or_, KW): O.vor,
    (O.xor, KW): O.vxor,
    (O.neg, KW): O.vnegh,
})

_VEC_OP_8: ta.Mapping[tuple[int, int], int] = frozendict({
    (O.add, KW): O.vaddb,
    (O.sub, KW): O.vsubb,
    (O.and_, KW): O.vand,
    (O.or_, KW): O.vor,
    (O.xor, KW): O.vxor,
    (O.neg, KW): O.vnegb,
})

_RED_INT64_OP: ta.Mapping[int, int] = frozendict({
    O.add: O.vredaddl,
    O.and_: O.vredandl,
    O.or_: O.vredorl,
    O.xor: O.vredxorl,
})

_RED_INT32_OP: ta.Mapping[int, int] = frozendict({
    O.add: O.vredaddw,
    O.and_: O.vredandw,
    O.or_: O.vredorw,
    O.xor: O.vredxorw,
})

_RED_INT16_OP: ta.Mapping[int, int] = frozendict({
    O.add: O.vredaddh,
    O.and_: O.vredandh,
    O.or_: O.vredorh,
    O.xor: O.vredxorh,
})

_RED_INT8_OP: ta.Mapping[int, int] = frozendict({
    O.add: O.vredaddb,
    O.and_: O.vredandb,
    O.or_: O.vredorb,
    O.xor: O.vredxorb,
})

_STORE_CLS: ta.Mapping[int, int] = frozendict({
    O.storel: KL,
    O.stored: KD,
    O.storew: KW,
    O.stores: KS,
    O.storeh: KW,
    O.storeb: KW,
})

_INT_SIGNED_ORD = frozenset((CISLT, CISLE, CISGT, CISGE))
_INT_UNSIGNED_ORD = frozenset((CIULT, CIULE, CIUGT, CIUGE))
_FP_ORD = frozenset((NCMPI + CFLT, NCMPI + CFLE, NCMPI + CFGT, NCMPI + CFGE))
_VEC_KINDS = frozenset((_KLOAD, _KVEC, _KVPASS, _KVSHIFT, _KVMINMAX, _KVUNARY, _KVEXT))

_KW_MODULAR_OPS = frozenset((O.add, O.sub, O.and_, O.or_, O.xor, O.neg))

_STORE_MEM_BYTES: ta.Mapping[int, int] = frozendict({
    O.storel: 8,
    O.stored: 8,
    O.storew: 4,
    O.stores: 4,
    O.storeh: 2,
    O.storeb: 1,
})


def _load_mem_bytes(op: int, cls: int) -> int:
    if op == O.load:
        if cls in (KL, KD):
            return 8
        if cls in (KW, KS):
            return 4
        return 0
    if op in (O.loadsw, O.loaduw) and cls in (KW, KL):
        return 4
    if op in (O.loadsh, O.loaduh) and cls in (KW, KL):
        return 2
    if op in (O.loadsb, O.loadub) and cls in (KW, KL):
        return 1
    return 0


def _widen_load_info(op: int, cls: int, lane_bytes: int, *, prefer_u32: bool = False) -> tuple[int, int]:
    """Return `(vload_op, rep)` for a scalar load widened into `lane_bytes` lanes, or `(0, 0)`."""

    if lane_bytes == 8:
        if op == O.load and cls in (KL, KD):
            return O.vload, _REP_NATIVE
        if op == O.load and cls == KS:
            return O.vloadsd, _REP_F32D
        if op == O.load and cls == KW:
            return (O.vloadzxdq, _REP_U32) if prefer_u32 else (O.vloadsxdq, _REP_S32)
        if op == O.loadub:
            return O.vloadzxbq, (_REP_NATIVE if cls == KL else _REP_SU32)
        if op == O.loadsb:
            return O.vloadsxbq, (_REP_NATIVE if cls == KL else _REP_S32)
        if op == O.loaduh:
            return O.vloadzxwq, (_REP_NATIVE if cls == KL else _REP_SU32)
        if op == O.loadsh:
            return O.vloadsxwq, (_REP_NATIVE if cls == KL else _REP_S32)
        if op == O.loaduw:
            return O.vloadzxdq, (_REP_NATIVE if cls == KL else _REP_U32)
        if op == O.loadsw:
            return O.vloadsxdq, (_REP_NATIVE if cls == KL else _REP_S32)
        return 0, 0

    if lane_bytes == 4:
        if (op == O.load and cls in (KW, KS)) or (op in (O.loadsw, O.loaduw) and cls == KW):
            return O.vload, _REP_NATIVE
        if op == O.loadub and cls == KW:
            return O.vloadzxbd, _REP_NATIVE
        if op == O.loadsb and cls == KW:
            return O.vloadsxbd, _REP_NATIVE
        if op == O.loaduh and cls == KW:
            return O.vloadzxwd, _REP_NATIVE
        if op == O.loadsh and cls == KW:
            return O.vloadsxwd, _REP_NATIVE
        return 0, 0

    if lane_bytes == 2:
        if op in (O.loaduh, O.loadsh) and cls == KW:
            return O.vload, _REP_NATIVE
        if op == O.loadub and cls == KW:
            return O.vloadzxbw, _REP_NATIVE
        if op == O.loadsb and cls == KW:
            return O.vloadsxbw, _REP_NATIVE
        return 0, 0

    if lane_bytes == 1 and op in (O.loadub, O.loadsb) and cls == KW:
        return O.vload, _REP_NATIVE
    return 0, 0


def _narrow_store_op(op: int, lane_bytes: int) -> int:
    """Return vector store opcode for scalar store `op` from `lane_bytes` lanes, or `0`."""

    if lane_bytes == 8:
        if op in (O.storel, O.stored):
            return O.vstore
        if op == O.storew:
            return O.vstoreqw
        if op == O.storeh:
            return O.vstoreqh
        if op == O.stores:
            return O.vstoreds
        return 0
    if lane_bytes == 4:
        if op in (O.storew, O.stores):
            return O.vstore
        if op == O.storeh:
            return O.vstoredh
        if op == O.storeb:
            return O.vstoredb
        return 0
    if lane_bytes == 2:
        if op == O.storeh:
            return O.vstore
        if op == O.storeb:
            return O.vstorehb
        return 0
    if lane_bytes == 1 and op == O.storeb:
        return O.vstore
    return 0


def _vecop(op: int, k: int, elem_bytes: int, has_vmulw: bool) -> int:
    if elem_bytes == 8:
        return _VEC_OP_64.get((op, k), 0)
    if elem_bytes == 4:
        if op == O.mul and k == KW:
            return O.vmulw if has_vmulw else 0
        return _VEC_OP_32.get((op, k), 0)
    if elem_bytes == 2:
        return _VEC_OP_16.get((op, k), 0)
    if elem_bytes == 1:
        return _VEC_OP_8.get((op, k), 0)
    return 0


def _redvop(op: int, k: int, elem_bytes: int, fast_math: bool) -> int:
    if elem_bytes == 8:
        if k == KL:
            return _RED_INT64_OP.get(op, 0)
        if k == KD and op == O.add and fast_math:
            return O.vredaddd
        return 0
    if elem_bytes == 4:
        if k == KW:
            return _RED_INT32_OP.get(op, 0)
        if k == KS and op == O.add and fast_math:
            return O.vredadds
        return 0
    if elem_bytes == 2 and k == KW:
        return _RED_INT16_OP.get(op, 0)
    if elem_bytes == 1 and k == KW:
        return _RED_INT8_OP.get(op, 0)
    return 0


def _splatop(k: int, elem_bytes: int) -> int:
    if elem_bytes == 8:
        return O.vsplatl if k == KL else O.vsplatd
    if elem_bytes == 4:
        return O.vsplatw if k == KW else O.vsplats
    if elem_bytes == 2:
        return O.vsplath
    return O.vsplatb


@dc.dataclass(slots=True)
class _Pi:
    p: Phi
    init: Ref = R
    next_: Ref = R
    red_ref: Ref = R
    red_in_ref: Ref = R
    isiv: bool = False
    step: int = 0
    redop: int = 0
    red_ext: int = 0
    red_pre_ext: int = 0
    vphi: Ref = R
    vnext: Ref = R


@dc.dataclass(slots=True)
class _Ii:
    kind: int = 0
    aff: int = 0  # 0: unknown, 1: affine, 2: not affine
    step: int = 0
    v: Ref = R
    v0: Ref = R
    vop: int = 0
    shift_n: int = 0
    va0: Ref = R
    va1: Ref = R
    mem_bytes: int = 0
    rep: int = 0
    off_c: int = 0


@dc.dataclass(slots=True)
class _FpSel:
    p: Phi
    vop: int
    a0: Ref
    a1: Ref
    v: Ref = R


class _Vectorizer:
    def __init__(
            self,
            fn: Fn,
            target: Target,
            *,
            fast_math: bool = False,
            dumper: IrDumper | None = None,
            check_abort: ta.Callable[[], None] | None = None,
    ) -> None:
        super().__init__()

        self._fn = fn
        self._target = target
        self._fast_math = fast_math
        self._dumper = dumper
        self._check_abort = check_abort
        self._elem_bytes = 8
        self._ntmp0 = fn.ntmp
        self._where = array.array('b', bytes(self._ntmp0))  # 0 == _XOUT
        self._idx = array.array('i', bytes(self._ntmp0 * 4))

        self._loop: Blk = nn(fn.start)
        self._tail: Blk = self._loop
        self._thenb: Blk | None = None
        self._elseb: Blk | None = None
        self._fp_cmp: Ins | None = None
        self._body_ins: list[Ins] = []
        self._head_nins: int = 0
        self._guard: Blk = self._loop
        self._vpre: Blk = self._loop
        self._vloop: Blk = self._loop
        self._pi: list[_Pi] = []
        self._ii: list[_Ii] = []
        self._fp_sels: list[_FpSel] = []
        self._ctrl: _Pi | None = None
        self._ctrl_cc: int = 0
        self._ctrl_ext: int = 0
        self._ctrl_off_min: int = 0
        self._ctrl_off_max: int = 0
        self._ctrl_init_l: Ref = R
        self._splats: list[tuple[Ref, int, Ref]] = []
        self._why: str = ''
        self._dbg_hdr: bool = False

    def _dbg(self, msg: str) -> None:
        if self._dumper is not None and self._dumper.flags.vect:
            if not self._dbg_hdr:
                self._dumper.write('\n')
                self._dbg_hdr = True
            self._dumper.write(f'vect: {msg}\n')

    def _whr(self, r: Ref) -> int:
        rt = ref_type(r)
        if rt == RCON:
            return _XOUT
        if rt == RTMP:
            rv = ref_val(r)
            if rv < TMP0:
                return -1
            if rv >= self._ntmp0:
                return _XOUT
            return self._where[rv]
        return -1

    def _affine(self, r: Ref) -> tuple[bool, int]:
        """Return `(True, step)` if `r` is an `i64` affine function of the loop inductions."""

        w = self._whr(r)
        if w == _XOUT:
            return True, 0
        if w == _XPHI:
            q = self._pi[self._idx[ref_val(r)]]
            if not q.isiv or q.p.cls != KL:
                return False, 0
            return True, q.step
        if w != _XINS:
            return False, 0

        iidx = self._idx[ref_val(r)]
        x = self._ii[iidx]
        if x.aff:
            return x.aff == 1, x.step
        x.aff = 2  # mark visiting / non-affine to break cycles
        ins = self._body_ins[iidx]
        if ins.cls != KL:
            return False, 0

        op = ins.op
        if op in (O.add, O.sub):
            ok0, s0 = self._affine(ins.arg0)
            if not ok0:
                return False, 0
            ok1, s1 = self._affine(ins.arg1)
            if not ok1:
                return False, 0
            st = wrap64(s0 + s1 if op == O.add else s0 - s1)

        elif op == O.mul:
            ok0, s0 = self._affine(ins.arg0)
            if not ok0:
                return False, 0
            ok1, s1 = self._affine(ins.arg1)
            if not ok1:
                return False, 0
            if (c := is_con_bits(self._fn, ins.arg1)) is not None:
                st = wrap64(s0 * c)
            elif (c := is_con_bits(self._fn, ins.arg0)) is not None:
                st = wrap64(s1 * c)
            elif s0 or s1:
                return False, 0
            else:
                st = 0

        elif op == O.shl:
            ok0, s0 = self._affine(ins.arg0)
            if not ok0:
                return False, 0
            c = is_con_bits(self._fn, ins.arg1)
            if c is None or c < 0 or c > 62:
                return False, 0
            st = wrap64(s0 * (1 << c))

        elif op == O.copy:
            ok0, s0 = self._affine(ins.arg0)
            if not ok0:
                return False, 0
            st = s0

        elif op in (O.extsw, O.extuw):
            ctrl = self._ctrl
            if ctrl is None or ctrl.p.cls != KW:
                return False, 0
            off_c = 0
            if not req(ins.arg0, ctrl.p.to):
                if self._whr(ins.arg0) != _XINS:
                    return False, 0
                oi = self._body_ins[self._idx[ref_val(ins.arg0)]]
                if oi.cls != KW or oi.op not in (O.add, O.sub):
                    return False, 0
                if req(oi.arg0, ctrl.p.to) and (cb := is_con_bits(self._fn, oi.arg1)) is not None:
                    off_c = -wrap32(cb) if oi.op == O.sub else wrap32(cb)
                elif oi.op == O.add and req(oi.arg1, ctrl.p.to) and (cb := is_con_bits(self._fn, oi.arg0)) is not None:
                    off_c = wrap32(cb)
                else:
                    return False, 0
                if not -64 <= off_c <= 64:
                    return False, 0
            if op == O.extsw:
                if self._ctrl_cc not in (CISLT, CINE) or self._ctrl_ext not in (0, O.extsw):
                    return False, 0
                if off_c != 0 and self._ctrl_cc != CISLT:
                    return False, 0
                self._ctrl_ext = O.extsw
            else:
                if self._ctrl_cc not in (CIULT, CINE) or self._ctrl_ext not in (0, O.extuw):
                    return False, 0
                if off_c != 0 and self._ctrl_cc != CIULT:
                    return False, 0
                self._ctrl_ext = O.extuw
            x.off_c = off_c
            if off_c < self._ctrl_off_min:
                self._ctrl_off_min = off_c
            if off_c > self._ctrl_off_max:
                self._ctrl_off_max = off_c
            st = ctrl.step

        else:
            return False, 0

        x.aff = 1
        x.step = st
        return True, st

    def _in_loop_bids(self) -> tuple[int, ...]:
        blk_l = self._loop
        tail = self._tail
        return (blk_l.id,) if tail is blk_l else (blk_l.id, tail.id)

    def _all_in_loop_uses_are(self, r: Ref, pred: ta.Callable[[Ins], bool]) -> bool:
        if ref_type(r) != RTMP or ref_val(r) < TMP0:
            return False
        t = self._fn.tmp[ref_val(r)]
        if t.nuse == 0:
            return False
        bids = self._in_loop_bids()
        use_tag = self._fn.use_tag
        use_obj = self._fn.use_obj
        found = 0
        for uidx in range(t.use_off, t.use_off + t.nuse):
            tag = use_tag[uidx]
            if (tag & USE_BID_MASK) not in bids:
                continue
            if (tag >> USE_TY_SHIFT) != UINS:
                return False
            ui = use_obj[uidx]
            if ui is None or not pred(ta.cast(Ins, ui)):
                return False
            found += 1
        return found > 0

    def _ref_rep(self, r: Ref, k: int) -> int:
        w = self._whr(r)
        if w == _XINS:
            return self._ii[self._idx[ref_val(r)]].rep
        if w == _XOUT and self._elem_bytes == 8 and k == KW:
            return _REP_S32
        return _REP_NATIVE

    def _vecarg(self, r: Ref, k: int, i: Ins | None, *, allow_rep: int = _REP_NATIVE) -> bool:
        """Whether `r` is a legal operand of element class `k` for widened instruction `i`."""

        if req(r, R):
            return True
        w = self._whr(r)
        if w == _XOUT:
            if ref_type(r) == RCON:
                return self._fn.con[ref_val(r)].type == CBITS
            return True
        if w == _XPHI:
            q = self._pi[self._idx[ref_val(r)]]
            if i is None or q.isiv or q.p.cls != k:
                return False
            if not req(q.red_in_ref, R):
                return req(q.red_in_ref, i.to)
            return req(q.red_ref, i.to)
        if w == _XSEL:
            return self._fp_sels[self._idx[ref_val(r)]].p.cls == k
        if w == _XINS:
            iidx = self._idx[ref_val(r)]
            x = self._ii[iidx]
            if x.kind not in _VEC_KINDS:
                return False
            if self._body_ins[iidx].cls != k:
                return False
            if x.rep == _REP_NATIVE:
                return True
            if allow_rep == -1:
                return x.rep not in (_REP_F32D, _REP_F64S)
            return bool(x.rep & allow_rep)
        return False

    def _candidate_lane_widths(self) -> list[int]:
        """Collect candidate vector lane widths (narrowest valid width first) for the current loop."""

        max_mem = 0
        min_lane = 1
        has_64 = False
        for i in self._body_ins:
            op = i.op
            if is_load(op):
                mb = _load_mem_bytes(op, i.cls)
                if not mb:
                    self._why = 'load is not a consecutive 64/32/16/8-bit load'
                    return []
                if mb > max_mem:
                    max_mem = mb
                if i.cls in (KL, KD):
                    min_lane = max(min_lane, 8)
                    has_64 = True
            elif is_store(op):
                mb = _STORE_MEM_BYTES.get(op, 0)
                if not mb:
                    self._why = 'store is not a consecutive 64/32/16/8-bit store'
                    return []
                if mb > max_mem:
                    max_mem = mb
                if mb == 8:
                    has_64 = True
            elif op in (O.exts, O.truncd, O.dtosi, O.sqrtd):
                min_lane = max(min_lane, 8)
                has_64 = True
            elif op == O.swtof:
                if i.cls == KD:
                    min_lane = max(min_lane, 8)
                    has_64 = True
                elif i.cls == KS:
                    min_lane = max(min_lane, 4)
            elif op == O.stosi:
                min_lane = max(min_lane, 4)
            elif op in (O.extsw, O.extuw):
                has_64 = True

        if max_mem == 0:
            self._why = 'no memory access to widen'
            return []

        # Inspect header phis for non-IV reduction widths (e.g. i32/i64/f64 sum over narrow elements).
        tail = self._tail
        p = self._loop.phi
        while p is not None:
            if p.narg == 2:
                a = 0 if p.blk[0] is tail else 1
                if p.blk[a] is tail:
                    nxt = p.arg[a]
                    if ref_type(nxt) == RTMP and ref_val(nxt) >= TMP0:
                        ni = self._fn.tmp[ref_val(nxt)].def_
                        is_iv = (
                            ni is not None and
                            p.cls in (KL, KW) and
                            ni.cls == p.cls and
                            ni.op == O.add and
                            (
                                (req(ni.arg0, p.to) and is_con_bits(self._fn, ni.arg1) is not None) or
                                (req(ni.arg1, p.to) and is_con_bits(self._fn, ni.arg0) is not None)
                            )
                        )
                        if not is_iv:
                            if p.cls in (KL, KD):
                                min_lane = max(min_lane, 8)
                                has_64 = True
                            elif p.cls == KS:
                                min_lane = max(min_lane, 4)
                            elif p.cls == KW and ni is not None and ni.op == O.add:
                                # Unwrapped KW add reduction requires 32-bit lanes.
                                min_lane = max(min_lane, 4)
            p = p.link

        lo = max(max_mem, min_lane)
        cands = [w for w in (1, 2, 4) if w >= lo]
        if lo <= 8 and (lo == 8 or has_64):
            cands.append(8)
        return cands

    def _is_u8(self, r: Ref) -> bool:
        """Whether `r` is provably an unsigned 8-bit value (`0..255`, upper 24 bits zero)."""

        rt = ref_type(r)
        if rt == RCON:
            c = self._fn.con[ref_val(r)]
            return c.type == CBITS and 0 <= wrap32(c.bits) <= 0xFF
        w = self._whr(r)
        if w == _XINS:
            iidx = self._idx[ref_val(r)]
            ins = self._body_ins[iidx]
            if ins.op in (O.loadub, O.extub):
                return True
            if ins.op == O.and_:
                if (cb := is_con_bits(self._fn, ins.arg1)) is not None and 0 <= (cb & 0xFFFFFFFF) <= 0xFF:
                    return True
                if (cb := is_con_bits(self._fn, ins.arg0)) is not None and 0 <= (cb & 0xFFFFFFFF) <= 0xFF:
                    return True
                return self._is_u8(ins.arg0) and self._is_u8(ins.arg1)
            if ins.op in (O.or_, O.xor):
                return self._is_u8(ins.arg0) and self._is_u8(ins.arg1)
            if self._ii[iidx].vop in (O.vminub, O.vmaxub):
                return True
        return False

    def _is_s8(self, r: Ref) -> bool:
        """Whether `r` is provably a sign-extended 8-bit value (`-128..127`)."""

        rt = ref_type(r)
        if rt == RCON:
            c = self._fn.con[ref_val(r)]
            return c.type == CBITS and -128 <= wrap32(c.bits) <= 127
        w = self._whr(r)
        if w == _XINS:
            iidx = self._idx[ref_val(r)]
            ins = self._body_ins[iidx]
            if ins.op in (O.loadsb, O.extsb):
                return True
            if self._ii[iidx].vop in (O.vminsb, O.vmaxsb):
                return True
        return False

    def _is_u16(self, r: Ref) -> bool:
        """Whether `r` is provably an unsigned 16-bit value (`0..65535`, upper 16 bits zero)."""

        rt = ref_type(r)
        if rt == RCON:
            c = self._fn.con[ref_val(r)]
            return c.type == CBITS and 0 <= wrap32(c.bits) <= 0xFFFF
        w = self._whr(r)
        if w == _XINS:
            iidx = self._idx[ref_val(r)]
            ins = self._body_ins[iidx]
            if ins.op in (O.loadub, O.extub, O.loaduh, O.extuh):
                return True
            if ins.op in (O.add, O.mul) and self._is_u8(ins.arg0) and self._is_u8(ins.arg1):
                return True
            if ins.op == O.and_:
                if (cb := is_con_bits(self._fn, ins.arg1)) is not None and 0 <= (cb & 0xFFFFFFFF) <= 0xFFFF:
                    return True
                if (cb := is_con_bits(self._fn, ins.arg0)) is not None and 0 <= (cb & 0xFFFFFFFF) <= 0xFFFF:
                    return True
                return self._is_u16(ins.arg0) and self._is_u16(ins.arg1)
            if ins.op in (O.or_, O.xor):
                return self._is_u16(ins.arg0) and self._is_u16(ins.arg1)
            if ins.op == O.shr:
                cb = is_con_bits(self._fn, ins.arg1)
                if cb is not None and 1 <= (cb & 31) < 16:
                    return self._is_u16(ins.arg0)
            if ins.op == O.sar:
                cb = is_con_bits(self._fn, ins.arg1)
                if cb is not None and 1 <= (cb & 31) < 16:
                    return self._is_u16(ins.arg0)
            if self._ii[iidx].vop in (O.vminuh, O.vmaxuh, O.vminub, O.vmaxub):
                return True
        return False

    def _is_s16(self, r: Ref) -> bool:
        """Whether `r` is provably a sign-extended 16-bit value (`-32768..32767`)."""

        rt = ref_type(r)
        if rt == RCON:
            c = self._fn.con[ref_val(r)]
            return c.type == CBITS and -32768 <= wrap32(c.bits) <= 32767
        w = self._whr(r)
        if w == _XINS:
            iidx = self._idx[ref_val(r)]
            ins = self._body_ins[iidx]
            if ins.op in (O.loadub, O.extub, O.loadsb, O.extsb, O.loadsh, O.extsh):
                return True
            if ins.op in (O.add, O.sub):
                if (self._is_u8(ins.arg0) or self._is_s8(ins.arg0)) and (
                        self._is_u8(ins.arg1) or self._is_s8(ins.arg1)
                ):
                    return True
            if ins.op == O.mul and self._is_s8(ins.arg0) and self._is_s8(ins.arg1):
                return True
            if ins.op == O.sar:
                cb = is_con_bits(self._fn, ins.arg1)
                if cb is not None and 1 <= (cb & 31) < 16:
                    return self._is_s16(ins.arg0)
            if self._ii[iidx].vop in (O.vminsh, O.vmaxsh, O.vminsb, O.vmaxsb, O.vminub, O.vmaxub):
                return True
        return False

    def _same_kw(self, r1: Ref, r2: Ref) -> bool:
        if req(r1, r2):
            return True
        if ref_type(r1) == RCON and ref_type(r2) == RCON:
            c1 = self._fn.con[ref_val(r1)]
            c2 = self._fn.con[ref_val(r2)]
            return c1.type == CBITS and c2.type == CBITS and wrap32(c1.bits) == wrap32(c2.bits)
        return False

    def _unwrap_narrow_ext(self, r: Ref, elem_bytes: int) -> Ref:
        if self._whr(r) != _XINS:
            return r
        ins = self._body_ins[self._idx[ref_val(r)]]
        if elem_bytes == 2:
            if (ins.op == O.extsh and self._is_s16(ins.arg0)) or (ins.op == O.extuh and self._is_u16(ins.arg0)):
                return ins.arg0
        elif elem_bytes == 1:
            if (ins.op == O.extsb and self._is_s8(ins.arg0)) or (ins.op == O.extub and self._is_u8(ins.arg0)):
                return ins.arg0
        return r

    def _match_int_minmax_vop(
            self,
            cc: int,
            a: Ref,
            b: Ref,
            tval: Ref,
            fval: Ref,
            elem_bytes: int,
            has_vmulw: bool,
    ) -> tuple[int, Ref, Ref]:
        ua = self._unwrap_narrow_ext(a, elem_bytes)
        ub = self._unwrap_narrow_ext(b, elem_bytes)
        ut = self._unwrap_narrow_ext(tval, elem_bytes)
        uf = self._unwrap_narrow_ext(fval, elem_bytes)
        if self._same_kw(ut, ua) and self._same_kw(uf, ub):
            is_min = cc in (CISLT, CISLE, CIULT, CIULE)
        elif self._same_kw(ut, ub) and self._same_kw(uf, ua):
            is_min = cc in (CISGT, CISGE, CIUGT, CIUGE)
        else:
            return 0, R, R

        if elem_bytes == 4:
            if not has_vmulw:
                return 0, R, R
            if cc in _INT_SIGNED_ORD:
                return (O.vminsw if is_min else O.vmaxsw), ua, ub
            if cc in _INT_UNSIGNED_ORD:
                return (O.vminuw if is_min else O.vmaxuw), ua, ub
            return 0, R, R

        if elem_bytes == 2:
            if self._is_u16(ua) and self._is_u16(ub):
                if not has_vmulw:
                    return 0, R, R
                return (O.vminuh if is_min else O.vmaxuh), ua, ub
            if cc in _INT_SIGNED_ORD and self._is_s16(ua) and self._is_s16(ub):
                return (O.vminsh if is_min else O.vmaxsh), ua, ub
            return 0, R, R

        if elem_bytes == 1:
            if self._is_u8(ua) and self._is_u8(ub):
                return (O.vminub if is_min else O.vmaxub), ua, ub
            if cc in _INT_SIGNED_ORD and self._is_s8(ua) and self._is_s8(ub):
                if not has_vmulw:
                    return 0, R, R
                return (O.vminsb if is_min else O.vmaxsb), ua, ub
            return 0, R, R

        return 0, R, R

    def _match_shift(self, i: Ins, elem_bytes: int) -> tuple[int, int]:
        """If `i` is a constant-count shift widenable at `elem_bytes`, return `(vop, count)`, else `(0, 0)`."""

        c = is_con_bits(self._fn, i.arg1)
        if c is None:
            return 0, 0
        n = c & (63 if i.cls == KL else 31)
        if not (1 <= n < elem_bytes * 8):
            return 0, 0
        op = i.op
        if elem_bytes == 8 and i.cls == KL:
            if op == O.shl:
                return O.vshll, n
            if op == O.shr:
                return O.vshrl, n
            return 0, 0
        if elem_bytes == 4 and i.cls == KW:
            if op == O.shl:
                return O.vshlw, n
            if op == O.shr:
                return O.vshrw, n
            if op == O.sar:
                return O.vsarw, n
            return 0, 0
        if elem_bytes == 2 and i.cls == KW:
            if op == O.shl:
                return O.vshlh, n
            if op == O.shr and self._is_u16(i.arg0):
                return O.vshrh, n
            if op == O.sar:
                if self._is_u16(i.arg0):
                    return O.vshrh, n
                if self._is_s16(i.arg0):
                    return O.vsarh, n
            return 0, 0
        return 0, 0

    def _is_neg_of(self, r: Ref, x: Ref, k: int) -> int:
        """If `r` is `-x` (a `neg x` or `sub 0, x` loop ins of class `k`), return its body index, else `-1`."""

        if self._whr(r) != _XINS:
            return -1
        idx = self._idx[ref_val(r)]
        ni = self._body_ins[idx]
        if ni.cls != k:
            return -1
        if ni.op == O.neg and req(ni.arg0, x):
            return idx
        if ni.op == O.sub and req(ni.arg1, x) and (cb := is_con_bits(self._fn, ni.arg0)) is not None and cb == 0:
            return idx
        return -1

    def _match_sel_int_abs(
            self,
            ck: int,
            cc: int,
            a: Ref,
            b: Ref,
            tval: Ref,
            fval: Ref,
            elem_bytes: int,
    ) -> tuple[int, Ref, int]:
        """Match `cmp(x, 0); sel0; sel1(-x, x)` as integer vector abs; returns `(vop, x_ref, neg_idx)`."""

        if cc not in _INT_SIGNED_ORD:
            return 0, R, -1
        ca = is_con_bits(self._fn, a)
        cb = is_con_bits(self._fn, b)
        if cb is not None and (wrap32(cb) if ck == KW else cb) == 0:
            x = a
        elif ca is not None and (wrap32(ca) if ck == KW else ca) == 0:
            x = b
            cc = cmpop(cc)
        else:
            return 0, R, -1

        ux = self._unwrap_narrow_ext(x, elem_bytes) if ck == KW else x
        if cc in (CISLT, CISLE):
            neg_idx = self._is_neg_of(tval, x, ck)
            if neg_idx < 0 and not req(ux, x):
                neg_idx = self._is_neg_of(tval, ux, ck)
            if neg_idx < 0 or not (req(fval, x) or req(self._unwrap_narrow_ext(fval, elem_bytes), ux)):
                return 0, R, -1
        else:
            neg_idx = self._is_neg_of(fval, x, ck)
            if neg_idx < 0 and not req(ux, x):
                neg_idx = self._is_neg_of(fval, ux, ck)
            if neg_idx < 0 or not (req(tval, x) or req(self._unwrap_narrow_ext(tval, elem_bytes), ux)):
                return 0, R, -1

        if ck == KL and elem_bytes == 8:
            return O.vabsl, x, neg_idx
        if ck == KW and elem_bytes == 4:
            return O.vabsw, x, neg_idx
        if ck == KW and elem_bytes == 2 and self._is_s16(ux):
            return O.vabsh, ux, neg_idx
        if ck == KW and elem_bytes == 1 and self._is_s8(ux):
            return O.vabsb, ux, neg_idx
        return 0, R, -1

    def _prescan_patterns(self, ci: Ins, elem_bytes: int, has_vmulw: bool) -> None:  # noqa: C901
        """Recognize `sel` integer min/max/abs, bit-hack integer abs, and bit-cast FP abs/neg before main scan."""

        body = self._body_ins
        nins = len(body)
        fn = self._fn
        fp_cmp = self._fp_cmp

        # 1. `cmp; sel0; sel1...` -> integer min/max or integer abs
        n = 0
        while n < nins:
            i = body[n]
            if i.op != O.sel0:
                n += 1
                continue
            blk_end = self._head_nins if n < self._head_nins else nins
            m = n + 1
            while m < blk_end and body[m].op == O.sel1:
                m += 1
            if m == n + 1:
                n = m
                continue
            cond = i.arg0
            if self._whr(cond) != _XINS or fn.tmp[ref_val(cond)].nuse != 1:
                n = m
                continue
            cidx = self._idx[ref_val(cond)]
            cmp_i = body[cidx]
            if cmp_i is ci or cmp_i is fp_cmp or self._ii[cidx].kind != 0:
                n = m
                continue
            ok_c, ck_c, cc_c = is_cmp(cmp_i.op)
            if not ok_c or ck_c not in (KW, KL) or (cc_c not in _INT_SIGNED_ORD and cc_c not in _INT_UNSIGNED_ORD):
                n = m
                continue
            matched_mm: list[tuple[int, int, int, Ref, Ref, int]] = []
            for sidx in range(n + 1, m):
                si = body[sidx]
                if si.cls != ck_c or self._whr(si.to) != _XINS:
                    matched_mm.clear()
                    break
                abs_vop, abs_x, neg_idx = self._match_sel_int_abs(
                    ck_c, cc_c, cmp_i.arg0, cmp_i.arg1, si.arg0, si.arg1, elem_bytes,
                )
                if abs_vop:
                    matched_mm.append((sidx, _KVUNARY, abs_vop, abs_x, R, neg_idx))
                    continue
                if ck_c == KW and elem_bytes in (1, 2, 4):
                    vop, va0, va1 = self._match_int_minmax_vop(
                        cc_c, cmp_i.arg0, cmp_i.arg1, si.arg0, si.arg1, elem_bytes, has_vmulw,
                    )
                    if vop:
                        matched_mm.append((sidx, _KVMINMAX, vop, va0, va1, -1))
                        continue
                matched_mm.clear()
                break
            if matched_mm:
                self._ii[cidx].kind = _KSKIP
                self._ii[n].kind = _KSKIP
                for sidx, kind, vop, va0, va1, neg_idx in matched_mm:
                    xs = self._ii[sidx]
                    xs.kind = kind
                    xs.vop = vop
                    xs.va0 = va0
                    xs.va1 = va1
                    if neg_idx >= 0 and fn.tmp[ref_val(body[neg_idx].to)].nuse == 1:
                        self._ii[neg_idx].kind = _KSKIP
            n = m

        # 2. Branchless bit-hack integer abs: `m = sar x, W-1; t = xor x, m; r = sub t, m`
        for n in range(nins):
            i = body[n]
            if self._ii[n].kind != 0 or i.op != O.sub or i.cls not in (KW, KL):
                continue
            if self._whr(i.arg0) != _XINS or self._whr(i.arg1) != _XINS:
                continue
            tidx = self._idx[ref_val(i.arg0)]
            midx = self._idx[ref_val(i.arg1)]
            ti = body[tidx]
            mi = body[midx]
            if ti.op != O.xor or ti.cls != i.cls or mi.op != O.sar or mi.cls != i.cls:
                continue
            if self._ii[tidx].kind != 0 or self._ii[midx].kind != 0:
                continue
            if req(ti.arg0, mi.to):
                x_ref = ti.arg1
            elif req(ti.arg1, mi.to):
                x_ref = ti.arg0
            else:
                continue
            if not req(mi.arg0, x_ref):
                continue
            sh = is_con_bits(fn, mi.arg1)
            if sh is None:
                continue
            if fn.tmp[ref_val(ti.to)].nuse != 1 or fn.tmp[ref_val(mi.to)].nuse != 2:
                continue
            if i.cls == KL and elem_bytes == 8 and (sh & 63) == 63:
                vop = O.vabsl
                vx = x_ref
            elif i.cls == KW and elem_bytes == 4 and (sh & 31) == 31:
                vop = O.vabsw
                vx = x_ref
            elif i.cls == KW and elem_bytes == 2 and (sh & 31) in (15, 31) and self._is_s16(x_ref):
                vop = O.vabsh
                vx = x_ref
            elif i.cls == KW and elem_bytes == 1 and (sh & 31) in (7, 31) and self._is_s8(x_ref):
                vop = O.vabsb
                vx = x_ref
            else:
                continue
            self._ii[midx].kind = _KSKIP
            self._ii[tidx].kind = _KSKIP
            xn = self._ii[n]
            xn.kind = _KVUNARY
            xn.vop = vop
            xn.va0 = vx

        # 3. Bit-cast FP abs / neg: `b = cast x; m = and/xor b, mask; r = cast m`
        for n in range(nins):
            i = body[n]
            if self._ii[n].kind != 0 or i.op != O.cast or i.cls not in (KD, KS):
                continue
            if (i.cls == KD and elem_bytes != 8) or (i.cls == KS and elem_bytes != 4):
                continue
            if self._whr(i.arg0) != _XINS:
                continue
            midx = self._idx[ref_val(i.arg0)]
            mi = body[midx]
            icls = KL if i.cls == KD else KW
            if mi.cls != icls or mi.op not in (O.and_, O.xor) or self._ii[midx].kind != 0:
                continue
            if fn.tmp[ref_val(mi.to)].nuse != 1:
                continue
            b_ref, c_ref = mi.arg0, mi.arg1
            if ref_type(b_ref) == RCON:
                b_ref, c_ref = c_ref, b_ref
            cb = is_con_bits(fn, c_ref)
            if cb is None or self._whr(b_ref) != _XINS:
                continue
            bidx = self._idx[ref_val(b_ref)]
            bi = body[bidx]
            if bi.op != O.cast or bi.cls != icls or self._ii[bidx].kind != 0:
                continue
            if fn.tmp[ref_val(bi.to)].nuse != 1:
                continue
            if i.cls == KD:
                u = cb & 0xFFFFFFFFFFFFFFFF
                if mi.op == O.and_ and u == 0x7FFFFFFFFFFFFFFF:
                    vop = O.vabsd
                elif mi.op == O.xor and u == 0x8000000000000000:
                    vop = O.vnegd
                else:
                    continue
            else:
                u = cb & 0xFFFFFFFF
                if mi.op == O.and_ and u == 0x7FFFFFFF:
                    vop = O.vabss
                elif mi.op == O.xor and u == 0x80000000:
                    vop = O.vnegs
                else:
                    continue
            self._ii[bidx].kind = _KSKIP
            self._ii[midx].kind = _KSKIP
            xn = self._ii[n]
            xn.kind = _KVUNARY
            xn.vop = vop
            xn.va0 = bi.arg0

    def _classify_phis(self, elem_bytes: int) -> bool:
        fn = self._fn
        blk_l = self._loop
        tail = self._tail
        in_loop_bids = (blk_l.id,) if tail is blk_l else (blk_l.id, tail.id)
        use_tag = fn.use_tag
        use_obj = fn.use_obj
        tmp = fn.tmp
        pi: list[_Pi] = []

        p = blk_l.phi
        while p is not None:
            if len(pi) == _MAX_PHIS or p.narg != 2:
                return False
            a = 0 if p.blk[0] is tail else 1
            if p.blk[a] is not tail or p.blk[1 - a] is tail or p.blk[1 - a] is blk_l:
                return False
            q = _Pi(p=p, init=p.arg[1 - a], next_=p.arg[a])
            tv = ref_val(p.to)
            self._where[tv] = _XPHI
            self._idx[tv] = len(pi)
            pi.append(q)
            p = p.link

        self._pi = pi
        for q in pi:
            p = q.p
            if self._whr(q.init) != _XOUT or self._whr(q.next_) != _XINS:
                return False
            ins = self._body_ins[self._idx[ref_val(q.next_)]]
            if p.cls in (KL, KW) and ins.cls == p.cls and ins.op == O.add:
                if req(ins.arg0, p.to) and (c := is_con_bits(fn, ins.arg1)) is not None:
                    q.isiv = True
                    q.step = wrap32(c) if p.cls == KW else c
                    continue
                if req(ins.arg1, p.to) and (c := is_con_bits(fn, ins.arg0)) is not None:
                    q.isiv = True
                    q.step = wrap32(c) if p.cls == KW else c
                    continue

            # Reduction: accumulator feeds only its own update in @L, and the update feeds only `p` in @L
            # (uses outside @L remain valid because @L always runs 1..VF remainder iterations).
            # For narrow (16/8-bit) loops, require either `extu*/exts*` truncation on the recurrence
            # (for `add` or bitwise ops), or a GVN-unwrapped `and`/`or`/`xor` with a provably `u16`/`u8` operand.
            red_ext = 0
            red_pre_ext = 0
            red_ins = ins
            if elem_bytes in (1, 2):
                if p.cls != KW or ins.cls != KW:
                    return False
                exts = (O.extub, O.extsb) if elem_bytes == 1 else (O.extuh, O.extsh)
                if ins.op in exts:
                    if self._whr(ins.arg0) != _XINS:
                        return False
                    red_ext = ins.op
                    red_ins = self._body_ins[self._idx[ref_val(ins.arg0)]]
                    tr = tmp[ref_val(red_ins.to)]
                    for uidx in range(tr.use_off, tr.use_off + tr.nuse):
                        tag = use_tag[uidx]
                        if (tag & USE_BID_MASK) in in_loop_bids:
                            if (tag >> USE_TY_SHIFT) != UINS or use_obj[uidx] is not ins:
                                return False
                elif ins.op in (O.and_, O.or_, O.xor):
                    if req(ins.arg0, p.to) == req(ins.arg1, p.to):
                        return False
                    other = ins.arg1 if req(ins.arg0, p.to) else ins.arg0
                    ok_narrow = self._is_u8(other) if elem_bytes == 1 else self._is_u16(other)
                    if not ok_narrow:
                        return False
                    red_pre_ext = O.extub if elem_bytes == 1 else O.extuh
                else:
                    return False

            if red_ins.cls != p.cls or not _redvop(red_ins.op, p.cls, elem_bytes, self._fast_math):
                return False
            red_in_ref = R
            a0_acc = req(red_ins.arg0, p.to)
            a1_acc = req(red_ins.arg1, p.to)
            if not a0_acc and not a1_acc and red_ext:
                exts = (O.extub, O.extsb) if elem_bytes == 1 else (O.extuh, O.extsh)
                for cand_r in (red_ins.arg0, red_ins.arg1):
                    if self._whr(cand_r) != _XINS:
                        continue
                    ext_in = self._body_ins[self._idx[ref_val(cand_r)]]
                    if ext_in.op not in exts or not req(ext_in.arg0, p.to):
                        continue
                    te = tmp[ref_val(ext_in.to)]
                    ok_ext = True
                    for uidx in range(te.use_off, te.use_off + te.nuse):
                        tag = use_tag[uidx]
                        if (tag & USE_BID_MASK) in in_loop_bids:
                            if (tag >> USE_TY_SHIFT) != UINS or use_obj[uidx] is not red_ins:
                                ok_ext = False
                                break
                    if ok_ext:
                        if not req(red_in_ref, R):
                            return False
                        red_in_ref = ext_in.to
                if req(red_in_ref, R):
                    return False
            elif a0_acc == a1_acc:
                return False
            tp = tmp[ref_val(p.to)]
            in_loop_uses = 0
            for uidx in range(tp.use_off, tp.use_off + tp.nuse):
                if (use_tag[uidx] & USE_BID_MASK) in in_loop_bids:
                    in_loop_uses += 1
            if in_loop_uses != 1:
                return False
            tn = tmp[ref_val(q.next_)]
            for uidx in range(tn.use_off, tn.use_off + tn.nuse):
                tag = use_tag[uidx]
                if (tag & USE_BID_MASK) in in_loop_bids:
                    if (tag >> USE_TY_SHIFT) != UPHI or use_obj[uidx] is not p:
                        return False
            q.redop = red_ins.op
            q.red_ref = red_ins.to
            q.red_in_ref = red_in_ref
            q.red_ext = red_ext
            q.red_pre_ext = red_pre_ext

        return True

    def _emit_ins(self, b: Blk, op: int, k: int, a0: Ref, a1: Ref) -> Ref:
        fn = self._fn
        if k in (KW, KL):
            if op == O.add and req(a0, CON_Z):
                return a1
            if op in (O.add, O.sub) and req(a1, CON_Z):
                return a0
        folded = foldref(fn, Ins(op, k, TMP(TMP0), a0, a1))
        if not req(folded, R):
            return folded
        t = new_tmp('vec', k, fn)
        b.ins.append(Ins(op, k, t, a0, a1))
        return t

    def _first(self, r: Ref) -> Ref:
        """Materialize in `@G` the value an affine expression takes during the first iteration."""

        w = self._whr(r)
        if w == _XPHI:
            return self._pi[self._idx[ref_val(r)]].init
        if w != _XINS:
            return r
        iidx = self._idx[ref_val(r)]
        x = self._ii[iidx]
        if req(x.v0, R):
            ins = self._body_ins[iidx]
            if ins.op in (O.extsw, O.extuw) and self._ctrl is not None and self._ctrl.p.cls == KW:
                if x.off_c != 0:
                    x.v0 = self._emit_ins(self._guard, O.add, KL, self._ctrl_init_l, get_con(x.off_c, self._fn))
                elif req(ins.arg0, self._ctrl.p.to):
                    x.v0 = self._ctrl_init_l
                else:
                    a0 = self._first(ins.arg0)
                    x.v0 = self._emit_ins(self._guard, ins.op, ins.cls, a0, R)
            else:
                a0 = self._first(ins.arg0)
                if ins.op == O.copy:
                    x.v0 = a0
                else:
                    a1 = R if req(ins.arg1, R) else self._first(ins.arg1)
                    x.v0 = self._emit_ins(self._guard, ins.op, ins.cls, a0, a1)
        return x.v0

    def _smap(self, r: Ref) -> Ref:
        w = self._whr(r)
        if w == _XPHI:
            return self._pi[self._idx[ref_val(r)]].vphi
        if w == _XSEL:
            v = self._fp_sels[self._idx[ref_val(r)]].v
            check(not req(v, R))
            return v
        if w == _XINS:
            x = self._ii[self._idx[ref_val(r)]]
            if x.kind == _KIVN and req(x.v, R):
                # An address expression CSE'd with an IV increment (`i + 1` / `p + stride`) still means
                # one scalar step ahead of the current vector base, not `vf` steps ahead.
                q_iv = next(q for q in self._pi if req(q.next_, r))
                x.v = self._emit_ins(self._vloop, O.add, KL, q_iv.vphi, get_con(wrap64(q_iv.step), self._fn))
            check(not req(x.v, R))
            return x.v
        return r

    def _splat_key_op(self, k: int) -> int:
        if self._elem_bytes == 8:
            if k == KW:
                return O.vsplatl
            if k == KS:
                return O.vsplatd
        return _splatop(k, self._elem_bytes)

    def _vmap(self, r: Ref, k: int) -> Ref:
        if req(r, R):
            return R
        w = self._whr(r)
        if w in (_XPHI, _XINS, _XSEL):
            return self._smap(r)
        src = r
        sop: int
        if self._elem_bytes == 8 and k == KW:
            src = self._emit_ins(self._vpre, O.extsw, KL, r, R)
            sop = O.vsplatl
        elif self._elem_bytes == 8 and k == KS:
            src = self._emit_ins(self._vpre, O.exts, KD, r, R)
            sop = O.vsplatd
        else:
            sop = _splatop(k, self._elem_bytes)
        for sr, sk, sv in self._splats:
            if req(sr, src) and sk == sop:
                return sv
        v = self._emit_ins(self._vpre, sop, KV, src, R)
        self._splats.append((src, sop, v))
        return v

    def _mkblk(self, sfx: str) -> Blk:
        b = new_blk(self._fn)
        b.name = f'{self._loop.name}.{sfx}'
        b.loop = self._loop.loop
        return b

    def _match_fp_diamond(self, b: Blk) -> tuple[Blk, Blk, Blk, Ins] | None:
        """Under `fast_math`, match an empty-branch FP-compare diamond loop `b -> (thenb, elseb) -> tail -> b`."""

        if not self._fast_math or b.jmp.type != J.jnz or b.npred != 2:
            return None
        r = if_graph(b)
        if r is None:
            return None
        thenb, elseb, tail = r
        if tail is b or tail.npred != 2 or tail.phi is None or tail.jmp.type != J.jnz:
            return None
        if (tail.s1 is b) == (tail.s2 is b):
            return None
        if thenb is not b and (
                thenb.npred != 1 or thenb.phi is not None or thenb.jmp.type != J.jmp or thenb.s1 is not tail
                or any(i.op not in (O.nop, O.dbgloc) for i in thenb.ins)
        ):
            return None
        if elseb is not b and (
                elseb.npred != 1 or elseb.phi is not None or elseb.jmp.type != J.jmp or elseb.s1 is not tail
                or any(i.op not in (O.nop, O.dbgloc) for i in elseb.ins)
        ):
            return None
        jarg = b.jmp.arg
        if ref_type(jarg) != RTMP or ref_val(jarg) < TMP0:
            return None
        t = self._fn.tmp[ref_val(jarg)]
        if t.nuse != 1 or t.bid != b.id or t.def_ is None:
            return None
        fp_cmp = t.def_
        ok_c, ck_c, cc_c = is_cmp(fp_cmp.op)
        if not ok_c or ck_c not in (KS, KD) or cc_c not in _FP_ORD:
            return None
        return thenb, elseb, tail, fp_cmp

    def _classify_fp_sels(self, elem_bytes: int, splat_keys: set[tuple[Ref, int]]) -> bool:
        fp_cmp = self._fp_cmp
        if fp_cmp is None:
            return True
        if elem_bytes not in (4, 8):
            return False
        want_k = KD if elem_bytes == 8 else KS
        _, ck_c, cc_c = is_cmp(fp_cmp.op)
        if ck_c != want_k:
            return False
        thenb = nn(self._thenb)
        elseb = nn(self._elseb)
        a, b = fp_cmp.arg0, fp_cmp.arg1
        if not self._vecarg(a, want_k, None) or not self._vecarg(b, want_k, None):
            return False
        sels: list[_FpSel] = []
        p = self._tail.phi
        while p is not None:
            if p.cls != want_k or p.narg != 2 or ref_type(p.to) != RTMP or ref_val(p.to) < TMP0:
                return False
            tval = phiarg(p, thenb)
            fval = phiarg(p, elseb)
            if req(tval, a) and req(fval, b):
                is_min = cc_c in (NCMPI + CFLT, NCMPI + CFLE)
                va0, va1 = a, b
            elif req(tval, b) and req(fval, a):
                is_min = cc_c in (NCMPI + CFGT, NCMPI + CFGE)
                va0, va1 = b, a
            else:
                return False
            if want_k == KD:
                vop = O.vmind if is_min else O.vmaxd
            else:
                vop = O.vmins if is_min else O.vmaxs
            if self._whr(va0) == _XOUT:
                splat_keys.add((va0, _splatop(want_k, elem_bytes)))
            if self._whr(va1) == _XOUT:
                splat_keys.add((va1, _splatop(want_k, elem_bytes)))
            tv = ref_val(p.to)
            self._where[tv] = _XSEL
            self._idx[tv] = len(sels)
            sels.append(_FpSel(p=p, vop=vop, a0=va0, a1=va1))
            p = p.link
        if not sels:
            return False
        self._fp_sels = sels
        return True

    def _clear_loop_state(self) -> None:
        b = self._loop
        p = b.phi
        while p is not None:
            pv = ref_val(p.to)
            if pv < self._ntmp0:
                self._where[pv] = _XOUT
            p = p.link
        if self._tail is not b:
            p = self._tail.phi
            while p is not None:
                pv = ref_val(p.to)
                if pv < self._ntmp0:
                    self._where[pv] = _XOUT
                p = p.link
        for i in self._body_ins:
            if ref_type(i.to) == RTMP:
                tv = ref_val(i.to)
                if tv < self._ntmp0:
                    self._where[tv] = _XOUT

    def _try_loop(self, elem_bytes: int) -> bool:  # noqa: C901
        fn = self._fn
        blk_l = self._loop
        tail = self._tail
        vbytes = self._target.vbytes
        self._elem_bytes = elem_bytes
        self._ii = [_Ii() for _ in range(len(self._body_ins))]
        self._ctrl = None
        self._ctrl_cc = 0
        self._ctrl_ext = 0
        self._ctrl_off_min = 0
        self._ctrl_off_max = 0
        self._ctrl_init_l = R
        self._fp_sels = []

        # 1. Shape of the loop: rotated loop with one preheader and one back-edge from `tail` to `blk_l`.
        self._why = 'not a single-block counted loop'
        if blk_l is fn.start or blk_l.npred != 2:
            return False
        if tail.jmp.type != J.jnz or (tail.s1 is blk_l) == (tail.s2 is blk_l):
            return False
        pred = blk_l.pred[1] if blk_l.pred[0] is tail else blk_l.pred[0]
        if pred is blk_l or pred is tail:
            return False

        vf = vbytes // elem_bytes

        # 2. Classify phis (inductions and reductions).
        self._why = 'phi is neither an induction nor a reduction'
        for n, i in enumerate(self._body_ins):
            if ref_type(i.to) == RTMP and ref_val(i.to) >= TMP0:
                tv = ref_val(i.to)
                self._where[tv] = _XINS
                self._idx[tv] = n
        if not self._classify_phis(elem_bytes):
            return False

        # 3. Exit test: continue while (iv + step) <, <u, or != invariant bound.
        self._why = 'exit test is not iv+step <, <u or != invariant'
        jarg = tail.jmp.arg
        if self._whr(jarg) != _XINS:
            return False
        if fn.tmp[ref_val(jarg)].nuse != 1:
            return False
        ci = self._body_ins[self._idx[ref_val(jarg)]]
        ok_cmp, ck, cc = is_cmp(ci.op)
        if not ok_cmp or ck not in (KL, KW):
            return False
        if tail.s2 is blk_l:
            _, _, cc = is_cmp(cmpwlneg(ci.op))
        ctrl: _Pi | None = None
        bound: Ref = R
        for q in self._pi:
            if not q.isiv or q.p.cls != ck:
                continue
            if req(q.next_, ci.arg0):
                ctrl = q
                bound = ci.arg1
            elif req(q.next_, ci.arg1):
                ctrl = q
                bound = ci.arg0
                cc = cmpop(cc)
        if ctrl is None or self._whr(bound) != _XOUT:
            return False
        if ck == KW:
            if ctrl.step != 1:
                return False
        elif ctrl.step not in (1, 2, 4, 8):
            return False
        if cc not in (CISLT, CIULT, CINE):
            return False
        if any(q.isiv and q.p.cls == KW and q is not ctrl for q in self._pi):
            return False
        self._ctrl = ctrl
        self._ctrl_cc = cc

        # 4. Classify every instruction in the loop body (and FP min/max diamond phis, if present).
        nmem = 0
        has_vmulw = self._target.has_vmulw
        splat_keys: set[tuple[Ref, int]] = set()
        self._prescan_patterns(ci, elem_bytes, has_vmulw)
        nins = len(self._body_ins)
        for n, i in enumerate(self._body_ins):
            if n == self._head_nins and self._fp_cmp is not None:
                self._why = 'diamond is not a vectorizable FP min/max'
                if not self._classify_fp_sels(elem_bytes, splat_keys):
                    return False
            x = self._ii[n]
            op = i.op
            if x.kind == _KSKIP or op in (O.nop, O.dbgloc) or i is ci or i is self._fp_cmp:
                x.kind = _KSKIP
                continue
            if x.kind == _KVMINMAX:
                self._why = 'operation or operand cannot be widened'
                if not self._vecarg(x.va0, KW, i) or not self._vecarg(x.va1, KW, i):
                    return False
                if self._whr(x.va0) == _XOUT:
                    splat_keys.add((x.va0, self._splat_key_op(KW)))
                if self._whr(x.va1) == _XOUT:
                    splat_keys.add((x.va1, self._splat_key_op(KW)))
                continue
            if x.kind == _KVUNARY:
                self._why = 'operation or operand cannot be widened'
                if not self._vecarg(x.va0, i.cls, i):
                    return False
                if self._whr(x.va0) == _XOUT:
                    splat_keys.add((x.va0, self._splat_key_op(i.cls)))
                continue
            if is_store(op):
                self._why = 'store is not a consecutive 64/32/16/8-bit store'
                mb = _STORE_MEM_BYTES.get(op, 0)
                st_vop = _narrow_store_op(op, elem_bytes)
                if not mb or not st_vop:
                    return False
                k = _STORE_CLS[op]
                ok_aff, st = self._affine(i.arg1)
                if not ok_aff or st != mb:
                    return False
                if elem_bytes == 8 and op == O.stores:
                    if not self._vecarg(i.arg0, KS, i, allow_rep=_REP_F64S):
                        return False
                elif elem_bytes == 8 and k == KW:
                    if not self._vecarg(i.arg0, KW, i, allow_rep=-1):
                        return False
                else:
                    if not self._vecarg(i.arg0, k, i):
                        return False
                if self._whr(i.arg0) == _XOUT:
                    splat_keys.add((i.arg0, self._splat_key_op(k)))
                x.kind = _KSTORE
                x.vop = st_vop
                x.mem_bytes = mb
                nmem += 1
                continue
            if is_load(op):
                self._why = 'load is not a consecutive 64/32/16/8-bit load'
                mb = _load_mem_bytes(op, i.cls)
                if not mb:
                    return False
                ok_aff, st = self._affine(i.arg0)
                if not ok_aff or st != mb:
                    return False
                prefer_u32 = (
                    elem_bytes == 8 and
                    op == O.load and
                    i.cls == KW and
                    self._all_in_loop_uses_are(i.to, lambda u: u.op == O.extuw)
                )
                ld_vop, rep = _widen_load_info(op, i.cls, elem_bytes, prefer_u32=prefer_u32)
                if not ld_vop:
                    return False
                if rep == _REP_F32D and not self._all_in_loop_uses_are(i.to, lambda u: u.op == O.exts):
                    return False
                x.kind = _KLOAD
                x.vop = ld_vop
                x.mem_bytes = mb
                x.rep = rep
                nmem += 1
                continue
            self._why = 'instruction has no result'
            if self._whr(i.to) != _XINS:
                return False
            if any(q.isiv and req(q.next_, i.to) for q in self._pi):
                x.kind = _KIVN
                continue
            ok_aff, _ = self._affine(i.to)
            if ok_aff:
                x.kind = _KSCAL
                continue
            # A KW `ctrl.p.to +/- c` used solely by affine `extsw`/`extuw` stencil addressing stays skipped.
            if (
                    ctrl.p.cls == KW and
                    i.cls == KW and
                    op in (O.add, O.sub) and
                    self._all_in_loop_uses_are(i.to, lambda u: u.op in (O.extsw, O.extuw))
            ):
                oc = None
                if req(i.arg0, ctrl.p.to) and (cb := is_con_bits(fn, i.arg1)) is not None:
                    oc = -wrap32(cb) if op == O.sub else wrap32(cb)
                elif op == O.add and req(i.arg1, ctrl.p.to) and (cb := is_con_bits(fn, i.arg0)) is not None:
                    oc = wrap32(cb)
                if oc is not None and -64 <= oc <= 64:
                    x.kind = _KSKIP
                    continue
            self._why = 'operation or operand cannot be widened'

            # Widening/narrowing conversions & sub-word extensions.
            if elem_bytes == 8:
                if op == O.exts and i.cls == KD:
                    if not self._vecarg(i.arg0, KS, i, allow_rep=_REP_F32D):
                        return False
                    x.kind = _KVPASS
                    continue
                if op == O.truncd and i.cls == KS:
                    if not self._vecarg(i.arg0, KD, i):
                        return False
                    if not self._all_in_loop_uses_are(i.to, lambda u: u.op == O.stores and req(u.arg0, i.to)):
                        return False
                    if self._whr(i.arg0) == _XOUT:
                        splat_keys.add((i.arg0, self._splat_key_op(KD)))
                    x.kind = _KVPASS
                    x.rep = _REP_F64S
                    continue
                if op == O.extsw and i.cls == KL:
                    if not self._vecarg(i.arg0, KW, i, allow_rep=_REP_S32):
                        return False
                    if self._whr(i.arg0) == _XOUT:
                        splat_keys.add((i.arg0, self._splat_key_op(KW)))
                    x.kind = _KVPASS
                    continue
                if op == O.extuw and i.cls == KL:
                    if not self._vecarg(i.arg0, KW, i, allow_rep=_REP_U32):
                        return False
                    if self._whr(i.arg0) == _XOUT:
                        splat_keys.add((i.arg0, self._splat_key_op(KW)))
                    x.kind = _KVPASS
                    continue
                if op == O.swtof and i.cls == KD:
                    if not self._vecarg(i.arg0, KW, i, allow_rep=-1):
                        return False
                    if self._whr(i.arg0) == _XOUT:
                        splat_keys.add((i.arg0, self._splat_key_op(KW)))
                    x.kind = _KVUNARY
                    x.vop = O.vswtofd
                    x.va0 = i.arg0
                    continue
                if op == O.dtosi and i.cls == KW:
                    if not self._vecarg(i.arg0, KD, i):
                        return False
                    if self._whr(i.arg0) == _XOUT:
                        splat_keys.add((i.arg0, self._splat_key_op(KD)))
                    x.kind = _KVUNARY
                    x.vop = O.vdtosiw
                    x.va0 = i.arg0
                    x.rep = _REP_S32
                    continue
                if op in (O.extub, O.extuh) and i.cls in (KW, KL):
                    ok_ext = self._is_u8(i.arg0) if op == O.extub else self._is_u16(i.arg0)
                    if ok_ext and self._vecarg(i.arg0, KW, i, allow_rep=_REP_U32):
                        x.kind = _KVPASS
                        x.rep = _REP_NATIVE if i.cls == KL else _REP_SU32
                        continue
                # Low-32-bit modular KW arithmetic inside a 64-bit lane loop (feeds vswtofd / vstoreqw / vstoreqh).
                if i.cls == KW and op in _KW_MODULAR_OPS:
                    if (
                            not self._vecarg(i.arg0, KW, i, allow_rep=-1) or
                            not self._vecarg(i.arg1, KW, i, allow_rep=-1)
                    ):
                        return False
                    if self._whr(i.arg0) == _XOUT:
                        splat_keys.add((i.arg0, self._splat_key_op(KW)))
                    if not req(i.arg1, R) and self._whr(i.arg1) == _XOUT:
                        splat_keys.add((i.arg1, self._splat_key_op(KW)))
                    x.kind = _KVEC
                    x.vop = _VEC_OP_64[(op, KL)]
                    x.rep = _REP_LO32
                    continue

            if elem_bytes == 4:
                if op == O.swtof and i.cls == KS:
                    if not self._vecarg(i.arg0, KW, i):
                        return False
                    if self._whr(i.arg0) == _XOUT:
                        splat_keys.add((i.arg0, self._splat_key_op(KW)))
                    x.kind = _KVUNARY
                    x.vop = O.vswtofs
                    x.va0 = i.arg0
                    continue
                if op == O.stosi and i.cls == KW:
                    if not self._vecarg(i.arg0, KS, i):
                        return False
                    if self._whr(i.arg0) == _XOUT:
                        splat_keys.add((i.arg0, self._splat_key_op(KS)))
                    x.kind = _KVUNARY
                    x.vop = O.vstosiw
                    x.va0 = i.arg0
                    continue
                if op in (O.extub, O.extsb, O.extuh, O.extsh) and i.cls == KW:
                    if not self._vecarg(i.arg0, KW, i):
                        return False
                    if self._whr(i.arg0) == _XOUT:
                        splat_keys.add((i.arg0, self._splat_key_op(KW)))
                    noop = (
                        (op == O.extub and self._is_u8(i.arg0)) or
                        (op == O.extsb and self._is_s8(i.arg0)) or
                        (op == O.extuh and self._is_u16(i.arg0)) or
                        (op == O.extsh and self._is_s16(i.arg0))
                    )
                    if noop:
                        x.kind = _KVPASS
                    else:
                        x.kind = _KVEXT
                        x.vop = op
                        if op in (O.extub, O.extuh):
                            mask_c = get_con(0xFF if op == O.extub else 0xFFFF, fn)
                            splat_keys.add((mask_c, self._splat_key_op(KW)))
                    continue

            if elem_bytes == 2 and op in (O.extub, O.extsb, O.extuh, O.extsh) and i.cls == KW:
                if not self._vecarg(i.arg0, KW, i):
                    return False
                if self._whr(i.arg0) == _XOUT:
                    splat_keys.add((i.arg0, self._splat_key_op(KW)))
                if op in (O.extuh, O.extsh) or (op == O.extub and self._is_u8(i.arg0)) or (
                        op == O.extsb and self._is_s8(i.arg0)
                ):
                    x.kind = _KVPASS
                else:
                    x.kind = _KVEXT
                    x.vop = op
                    if op == O.extub:
                        splat_keys.add((get_con(0xFF, fn), self._splat_key_op(KW)))
                continue

            if elem_bytes == 1 and op in (O.extub, O.extsb) and i.cls == KW:
                if not self._vecarg(i.arg0, KW, i):
                    return False
                if self._whr(i.arg0) == _XOUT:
                    splat_keys.add((i.arg0, self._splat_key_op(KW)))
                x.kind = _KVPASS
                continue

            if op in (O.shl, O.shr, O.sar):
                sh_vop, sh_n = self._match_shift(i, elem_bytes)
                if not sh_vop or not self._vecarg(i.arg0, i.cls, i):
                    return False
                if self._whr(i.arg0) == _XOUT:
                    splat_keys.add((i.arg0, self._splat_key_op(i.cls)))
                x.kind = _KVSHIFT
                x.vop = sh_vop
                x.shift_n = sh_n
                continue
            vop = _vecop(op, i.cls, elem_bytes, has_vmulw)
            if not vop:
                return False
            if not self._vecarg(i.arg0, i.cls, i) or not self._vecarg(i.arg1, i.cls, i):
                return False
            if self._whr(i.arg0) == _XOUT:
                splat_keys.add((i.arg0, self._splat_key_op(i.cls)))
            if not req(i.arg1, R) and self._whr(i.arg1) == _XOUT:
                splat_keys.add((i.arg1, self._splat_key_op(i.cls)))
            x.kind = _KVEC
            x.vop = vop

        self._why = 'no memory access to widen'
        if nmem == 0:
            return False
        self._why = 'too many invariants'
        if len(splat_keys) > _MAX_SPLATS:
            return False

        # 5. Collect runtime memory overlap checks for every (store, other access) pair.
        # Same-stride pairs use a sliding-window check `|s0 - a0| >= s_mb * VF` (skipping identical SSA addrs);
        # mixed-stride pairs (`s_mb != a_mb`) require full-range disjointness across the entire vector trip count.
        self._why = 'too many runtime checks'
        chk: list[tuple[Ref, int, Ref, int]] = []
        chk_seen: set[tuple[Ref, int, Ref, int]] = set()
        has_mixed_chk = False
        for n in range(nins):
            if self._ii[n].kind != _KSTORE:
                continue
            d_ref = self._body_ins[n].arg1
            s_mb = self._ii[n].mem_bytes
            for m in range(nins):
                if m == n:
                    continue
                km = self._ii[m].kind
                if km == _KSTORE:
                    if m < n:
                        continue
                    t_ref = self._body_ins[m].arg1
                elif km == _KLOAD:
                    t_ref = self._body_ins[m].arg0
                else:
                    continue
                a_mb = self._ii[m].mem_bytes
                if s_mb == a_mb and req(d_ref, t_ref):
                    continue
                pair = (d_ref, s_mb, t_ref, a_mb)
                if pair in chk_seen:
                    continue
                if len(chk) == _MAX_CHECKS:
                    return False
                chk_seen.add(pair)
                chk.append(pair)
                if s_mb != a_mb:
                    has_mixed_chk = True

        # Loop is legal: build guard (@G), vector preheader (@VP), vector loop (@V), and middle block (@M).
        saved_nblks = len(fn.blks)
        saved_ntmp = fn.ntmp
        blk_g = self._mkblk('vguard')
        blk_vp = self._mkblk('vpre')
        blk_v = self._mkblk('vloop')
        blk_m = self._mkblk('vmid')
        blk_v.loop = min(max(blk_l.loop, 1) * 10, _MAX_LOOP_WEIGHT)
        self._guard = blk_g
        self._vpre = blk_vp
        self._vloop = blk_v
        self._splats = []

        # Guard block: verify enough iterations (rem > cstep * VF) and no runtime overlap.
        cstep = ctrl.step
        vstep = cstep * vf
        if ctrl.p.cls == KW:
            ext_op = O.extuw if (cc == CIULT or self._ctrl_ext == O.extuw) else O.extsw
            ctrl_init_l = self._emit_ins(blk_g, ext_op, KL, ctrl.init, R)
            bound_l = self._emit_ins(blk_g, ext_op, KL, bound, R)
            rem = self._emit_ins(blk_g, O.sub, KL, bound_l, ctrl_init_l)
            g = self._emit_ins(blk_g, O.csgtl, KW, rem, get_con(vstep, fn))
            if self._ctrl_off_min < 0:
                lo_lim = (-self._ctrl_off_min) if ext_op == O.extuw else (-0x80000000 - self._ctrl_off_min)
                t_lo = self._emit_ins(blk_g, O.csgel, KW, ctrl_init_l, get_con(lo_lim, fn))
                g = self._emit_ins(blk_g, O.and_, KW, g, t_lo)
            if self._ctrl_off_max > 0:
                hi_lim = (0x100000000 - self._ctrl_off_max) if ext_op == O.extuw else (0x80000000 - self._ctrl_off_max)
                t_hi = self._emit_ins(blk_g, O.cslel, KW, bound_l, get_con(hi_lim, fn))
                g = self._emit_ins(blk_g, O.and_, KW, g, t_hi)
        else:
            ctrl_init_l = ctrl.init
            rem = self._emit_ins(blk_g, O.sub, KL, bound, ctrl_init_l)
            g = self._emit_ins(blk_g, O.csgtl, KW, rem, get_con(vstep, fn))
            if cc == CIULT:
                t_ord = self._emit_ins(blk_g, O.cultl, KW, ctrl_init_l, bound)
                g = self._emit_ins(blk_g, O.and_, KW, g, t_ord)
            elif cc == CISLT:
                t_ord = self._emit_ins(blk_g, O.csltl, KW, ctrl_init_l, bound)
                g = self._emit_ins(blk_g, O.and_, KW, g, t_ord)
            elif cc == CINE and cstep > 1:
                t_rem_mask = self._emit_ins(blk_g, O.and_, KL, rem, get_con(cstep - 1, fn))
                t_align = self._emit_ins(blk_g, O.ceql, KW, t_rem_mask, CON_Z)
                g = self._emit_ins(blk_g, O.and_, KW, g, t_align)
        self._ctrl_init_l = ctrl_init_l

        v_iters: Ref = R
        t_cnt: Ref = R
        if has_mixed_chk:
            t_cnt = self._emit_ins(blk_g, O.sub, KL, rem, get_con(1, fn))
            t_cnt = self._emit_ins(blk_g, O.and_, KL, t_cnt, get_con(-vstep, fn))
            cstep_sh = cstep.bit_length() - 1
            v_iters = self._emit_ins(blk_g, O.shr, KL, t_cnt, get_con(cstep_sh, fn)) if cstep_sh else t_cnt
            # Prevent 64-bit byte-length overflow in `v_iters * mem_bytes` on adversarial bounds.
            t_cap = self._emit_ins(blk_g, O.cultl, KW, v_iters, get_con(1 << 56, fn))
            g = self._emit_ins(blk_g, O.and_, KW, g, t_cap)

        for s_ref, s_mb, a_ref, a_mb in chk:
            s0 = self._first(s_ref)
            a0 = self._first(a_ref)
            if s_mb == a_mb:
                win = s_mb * vf
                diff = self._emit_ins(blk_g, O.sub, KL, s0, a0)
                diff = self._emit_ins(blk_g, O.add, KL, diff, get_con(win - 1, fn))
                t_ok = self._emit_ins(blk_g, O.cugel, KW, diff, get_con(2 * win - 1, fn))
            else:
                s_sh = s_mb.bit_length() - 1
                a_sh = a_mb.bit_length() - 1
                s_len = self._emit_ins(blk_g, O.shl, KL, v_iters, get_con(s_sh, fn)) if s_sh else v_iters
                a_len = self._emit_ins(blk_g, O.shl, KL, v_iters, get_con(a_sh, fn)) if a_sh else v_iters
                s_lt_a = self._emit_ins(blk_g, O.cultl, KW, s0, a0)
                d_sa = self._emit_ins(blk_g, O.sub, KL, a0, s0)
                ok1 = self._emit_ins(blk_g, O.cugel, KW, d_sa, s_len)
                ok1a = self._emit_ins(blk_g, O.and_, KW, s_lt_a, ok1)
                a_le_s = self._emit_ins(blk_g, O.culel, KW, a0, s0)
                d_as = self._emit_ins(blk_g, O.sub, KL, s0, a0)
                ok2 = self._emit_ins(blk_g, O.cugel, KW, d_as, a_len)
                ok2a = self._emit_ins(blk_g, O.and_, KW, a_le_s, ok2)
                t_ok = self._emit_ins(blk_g, O.or_, KW, ok1a, ok2a)
            g = self._emit_ins(blk_g, O.and_, KW, g, t_ok)

        guard_always_true = False
        if ref_type(g) == RCON:
            gcon = fn.con[ref_val(g)]
            check(gcon.type == CBITS)
            if (gcon.bits & 0xFFFFFFFF) == 0:
                del fn.blks[saved_nblks:]
                del fn.tmp[saved_ntmp:]
                self._why = 'constant trip count or alias guard is always false'
                return False
            guard_always_true = True

        if guard_always_true:
            blk_g.jmp.type = J.jmp
            blk_g.jmp.arg = R
            blk_g.s1 = blk_vp
            blk_g.s2 = None
        else:
            blk_g.jmp.type = J.jnz
            blk_g.jmp.arg = g
            blk_g.s1 = blk_vp
            blk_g.s2 = blk_l

        # Vector preheader: compute vector trip limit leaving 1..VF remainder iterations for @L.
        if req(t_cnt, R):
            t_cnt = self._emit_ins(blk_vp, O.sub, KL, rem, get_con(1, fn))
            t_cnt = self._emit_ins(blk_vp, O.and_, KL, t_cnt, get_con(-vstep, fn))
        nvec = self._emit_ins(blk_vp, O.add, KL, ctrl_init_l, t_cnt)
        blk_vp.jmp.type = J.jmp
        blk_vp.s1 = blk_v

        # Vector loop body.
        for q in self._pi:
            q.vphi = new_tmp('vec', KL if q.isiv else KV, fn)

        for n, i in enumerate(self._body_ins):
            if n == self._head_nins and self._fp_sels:
                for sel in self._fp_sels:
                    sel.v = self._emit_ins(
                        blk_v,
                        sel.vop,
                        KV,
                        self._vmap(sel.a0, sel.p.cls),
                        self._vmap(sel.a1, sel.p.cls),
                    )
            x = self._ii[n]
            kind = x.kind
            if kind == _KSKIP:
                continue
            if kind == _KSCAL:
                if i.op in (O.extsw, O.extuw) and ctrl.p.cls == KW:
                    if x.off_c != 0:
                        x.v = self._emit_ins(blk_v, O.add, KL, ctrl.vphi, get_con(x.off_c, fn))
                    elif req(i.arg0, ctrl.p.to):
                        x.v = ctrl.vphi
                    else:
                        x.v = self._emit_ins(blk_v, i.op, i.cls, self._smap(i.arg0), R)
                else:
                    x.v = self._emit_ins(blk_v, i.op, i.cls, self._smap(i.arg0), self._smap(i.arg1))
            elif kind == _KIVN:
                q_iv = next(q for q in self._pi if req(q.next_, i.to))
                q_iv.vnext = self._emit_ins(blk_v, O.add, KL, q_iv.vphi, get_con(wrap64(q_iv.step * vf), fn))
            elif kind == _KLOAD:
                x.v = self._emit_ins(blk_v, x.vop, KV, self._smap(i.arg0), R)
            elif kind == _KSTORE:
                sk = _STORE_CLS[i.op]
                blk_v.ins.append(Ins(x.vop, KW, R, self._vmap(i.arg0, sk), self._smap(i.arg1)))
            elif kind == _KVPASS:
                ak = KD if i.op == O.truncd else (KW if i.op in (O.extsw, O.extuw) else i.cls)
                x.v = self._vmap(i.arg0, ak)
            elif kind == _KVSHIFT:
                x.v = self._emit_ins(blk_v, x.vop, KV, self._vmap(i.arg0, i.cls), get_con(x.shift_n, fn))
            elif kind == _KVMINMAX:
                x.v = self._emit_ins(blk_v, x.vop, KV, self._vmap(x.va0, KW), self._vmap(x.va1, KW))
            elif kind == _KVUNARY:
                ak = (
                    KW if x.vop in (O.vswtofs, O.vswtofd) else
                    KS if x.vop == O.vstosiw else
                    KD if x.vop == O.vdtosiw else
                    i.cls
                )
                x.v = self._emit_ins(blk_v, x.vop, KV, self._vmap(x.va0, ak), R)
            elif kind == _KVEXT:
                src_v = self._vmap(i.arg0, KW)
                if x.vop == O.extub:
                    x.v = self._emit_ins(blk_v, O.vand, KV, src_v, self._vmap(get_con(0xFF, fn), KW))
                elif x.vop == O.extuh:
                    x.v = self._emit_ins(blk_v, O.vand, KV, src_v, self._vmap(get_con(0xFFFF, fn), KW))
                elif x.vop == O.extsb:
                    sh_n = 24 if elem_bytes == 4 else 8
                    sh_l = O.vshlw if elem_bytes == 4 else O.vshlh
                    sh_r = O.vsarw if elem_bytes == 4 else O.vsarh
                    tmp_s = self._emit_ins(blk_v, sh_l, KV, src_v, get_con(sh_n, fn))
                    x.v = self._emit_ins(blk_v, sh_r, KV, tmp_s, get_con(sh_n, fn))
                else:
                    # O.extsh at elem_bytes == 4
                    tmp_s = self._emit_ins(blk_v, O.vshlw, KV, src_v, get_con(16, fn))
                    x.v = self._emit_ins(blk_v, O.vsarw, KV, tmp_s, get_con(16, fn))
            elif kind == _KVEC:
                x.v = self._emit_ins(
                    blk_v,
                    x.vop,
                    KV,
                    self._vmap(i.arg0, i.cls),
                    self._vmap(i.arg1, i.cls),
                )
            else:
                die('unreachable')

        vc = self._emit_ins(blk_v, O.cnel, KW, ctrl.vnext, nvec)
        blk_v.jmp.type = J.jnz
        blk_v.jmp.arg = vc
        blk_v.s1 = blk_v
        blk_v.s2 = blk_m

        for q in reversed(self._pi):
            if not q.isiv:
                q.vnext = self._smap(q.next_)
            if q.isiv:
                vinit = ctrl_init_l if q is ctrl else q.init
            else:
                # Start from the reduction identity; fold q.init back in after the loop in @M.
                ident = -1 if q.redop == O.and_ else 0
                vinit = self._vmap(get_con(ident, fn), q.p.cls)
            vp = Phi(
                to=q.vphi,
                cls=KL if q.isiv else KV,
                arg=[vinit, q.vnext],
                blk=[blk_vp, blk_v],
                link=blk_v.phi,
            )
            blk_v.phi = vp

        # Middle block: reduce vector accumulators and rewrite @L's phis to merge (@G, @M, tail).
        blk_m.jmp.type = J.jmp
        blk_m.s1 = blk_l
        for q in self._pi:
            p = q.p
            cur = q.vnext
            if q.isiv:
                if p.cls == KW:
                    t_kw = new_tmp('vec', KW, fn)
                    blk_m.ins.append(Ins(O.copy, KW, t_kw, cur, R))
                    cur = t_kw
            else:
                rk = p.cls
                t_red = self._emit_ins(blk_m, _redvop(q.redop, rk, elem_bytes, self._fast_math), rk, cur, R)
                if q.red_pre_ext:
                    t_red = self._emit_ins(blk_m, q.red_pre_ext, rk, t_red, R)
                cur = self._emit_ins(blk_m, q.redop, rk, q.init, t_red)
                if q.red_ext:
                    cur = self._emit_ins(blk_m, q.red_ext, rk, cur, R)
            if guard_always_true:
                p.blk = [blk_m, tail]
                p.arg = [cur, q.next_]
            else:
                p.blk = [blk_g, blk_m, tail]
                p.arg = [q.init, cur, q.next_]

        # Stitch CFG: redirect preheader edges @P -> @G and splice @G -> @VP -> @V -> @M -> @L.
        if pred.s1 is blk_l:
            pred.s1 = blk_g
        if pred.s2 is blk_l:
            pred.s2 = blk_g
        if pred.targets is not None:
            pred.targets = [blk_g if tb is blk_l else tb for tb in pred.targets]

        prev_b: Blk | None = None
        cur_b = fn.start
        while cur_b is not None and cur_b is not blk_l:
            prev_b = cur_b
            cur_b = cur_b.link
        check(cur_b is blk_l and prev_b is not None)
        nn(prev_b).link = blk_g
        blk_g.link = blk_vp
        blk_vp.link = blk_v
        blk_v.link = blk_m
        blk_m.link = blk_l
        fn.nblk += 4

        self._dbg(
            f'@{blk_l.name} vectorized, VF={vf}, '
            f'{len(chk)} runtime check(s), {len(self._splats)} splat(s)',
        )
        return True

    def run(self) -> bool:
        fn = self._fn
        dbg_v = self._dumper is not None and self._dumper.flags.vect
        abort = self._check_abort
        changed = False
        b = fn.start
        blk_i = 0
        while b is not None:
            if abort is not None and (blk_i & 127) == 0:
                abort()
            blk_i += 1
            if b.s1 is b or b.s2 is b:
                self._loop = b
                self._tail = b
                self._thenb = None
                self._elseb = None
                self._fp_cmp = None
                self._body_ins = list(b.ins)
                self._head_nins = len(b.ins)
            elif (dm := self._match_fp_diamond(b)) is not None:
                thenb, elseb, tail, fp_cmp = dm
                self._loop = b
                self._tail = tail
                self._thenb = thenb
                self._elseb = elseb
                self._fp_cmp = fp_cmp
                self._body_ins = list(b.ins) + list(tail.ins)
                self._head_nins = len(b.ins)
            else:
                if dbg_v and any(pb.id >= b.id for pb in b.pred):
                    self._dbg(f'@{b.name} not vectorized: loop has several blocks (control flow in the body)')
                b = b.link
                continue

            self._why = ''
            cands = self._candidate_lane_widths()
            vec_ok = False
            for lane_b in cands:
                self._clear_loop_state()
                if self._try_loop(lane_b):
                    changed = True
                    vec_ok = True
                    break
            if not vec_ok and dbg_v:
                self._dbg(f'@{b.name} not vectorized: {self._why}')

            # Reset loop-local temp maps before scanning the next block.
            self._clear_loop_state()

            b = b.link

        if dbg_v:
            nn(self._dumper).print_fn(fn, '\n> After vectorization:\n')
        return changed


def has_candidate_loop(fn: Fn, *, fast_math: bool = False) -> bool:
    """Fast O(B) pre-check before computing use lists: true iff `fn` has a self-loop or fast-math diamond loop."""

    b = fn.start
    while b is not None:
        if b.phi is not None:
            if b.s1 is b or b.s2 is b:
                return True
            if fast_math and b.npred == 2 and b.jmp.type == J.jnz:
                r = if_graph(b)
                if r is not None:
                    _, _, tail = r
                    if tail is not b and (tail.s1 is b or tail.s2 is b):
                        return True
        b = b.link
    return False


def vectorize(
        fn: Fn,
        target: Target,
        *,
        fast_math: bool = False,
        dumper: IrDumper | None = None,
        check_abort: ta.Callable[[], None] | None = None,
) -> bool:
    """Auto-vectorize legal single-block counted loops in `fn`. Requires `rpo`, `preds`, and `use`."""

    if not target.vbytes or fn.start is None:
        return False
    return _Vectorizer(
        fn,
        target,
        fast_math=fast_math,
        dumper=dumper,
        check_abort=check_abort,
    ).run()
