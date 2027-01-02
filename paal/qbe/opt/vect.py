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
from ..analysis.cfg import new_blk
from ..ir.check import check
from ..ir.check import die
from ..ir.check import nn
from ..ir.dump import IrDumper
from ..ir.ops import J
from ..ir.ops import O
from ..ir.ops import is_load
from ..ir.ops import is_store
from ..ir.types import CBITS
from ..ir.types import CINE
from ..ir.types import CISLT
from ..ir.types import CIULT
from ..ir.types import CON_Z
from ..ir.types import KD
from ..ir.types import KL
from ..ir.types import KS
from ..ir.types import KV
from ..ir.types import KW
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
from ..lite.bits import wrap64
from .fold import foldref


##


_XOUT = 0  # defined outside of the loop
_XPHI = 1  # phi of the loop
_XINS = 2  # instruction of the loop

_KSKIP = 1   # nop, dbgloc, exit compare
_KSCAL = 2   # affine in the inductions; stays scalar (addresses)
_KIVN = 3    # induction increment
_KLOAD = 4   # consecutive 64/32/8-bit load
_KSTORE = 5  # consecutive 64/32/8-bit store
_KVEC = 6    # widened lane arithmetic
_KVPASS = 7  # 8-bit extub/extsb pass-through inside an 8-bit vector loop

_MAX_PHIS = 16
_MAX_CHECKS = 12
_MAX_SPLATS = 16
_MAX_LOOP_WEIGHT = 10_000_000

_VEC_OP_64: ta.Mapping[tuple[int, int], int] = frozendict({
    (O.add, KL): O.vaddl,
    (O.sub, KL): O.vsubl,
    (O.and_, KL): O.vand,
    (O.or_, KL): O.vor,
    (O.xor, KL): O.vxor,
    (O.add, KD): O.vaddd,
    (O.sub, KD): O.vsubd,
    (O.mul, KD): O.vmuld,
    (O.div, KD): O.vdivd,
})

_VEC_OP_32: ta.Mapping[tuple[int, int], int] = frozendict({
    (O.add, KW): O.vaddw,
    (O.sub, KW): O.vsubw,
    (O.and_, KW): O.vand,
    (O.or_, KW): O.vor,
    (O.xor, KW): O.vxor,
    (O.add, KS): O.vadds,
    (O.sub, KS): O.vsubs,
    (O.mul, KS): O.vmuls,
    (O.div, KS): O.vdivs,
})

_VEC_OP_8: ta.Mapping[tuple[int, int], int] = frozendict({
    (O.add, KW): O.vaddb,
    (O.sub, KW): O.vsubb,
    (O.and_, KW): O.vand,
    (O.or_, KW): O.vor,
    (O.xor, KW): O.vxor,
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
    O.storeb: KW,
})


def _vecop(op: int, k: int, elem_bytes: int, has_vmulw: bool) -> int:
    if elem_bytes == 8:
        return _VEC_OP_64.get((op, k), 0)
    if elem_bytes == 4:
        if op == O.mul and k == KW:
            return O.vmulw if has_vmulw else 0
        return _VEC_OP_32.get((op, k), 0)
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
    if elem_bytes == 1 and k == KW:
        return _RED_INT8_OP.get(op, 0)
    return 0


def _splatop(k: int, elem_bytes: int) -> int:
    if elem_bytes == 8:
        return O.vsplatl if k == KL else O.vsplatd
    if elem_bytes == 4:
        return O.vsplatw if k == KW else O.vsplats
    return O.vsplatb


@dc.dataclass(slots=True)
class _Pi:
    p: Phi
    init: Ref = R
    next_: Ref = R
    red_ref: Ref = R
    isiv: bool = False
    step: int = 0
    redop: int = 0
    red_ext: int = 0
    red_u8_pre: bool = False
    vphi: Ref = R
    vnext: Ref = R


@dc.dataclass(slots=True)
class _Ii:
    kind: int = 0
    aff: int = 0  # 0: unknown, 1: affine, 2: not affine
    step: int = 0
    v: Ref = R
    v0: Ref = R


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
        self._guard: Blk = self._loop
        self._vpre: Blk = self._loop
        self._pi: list[_Pi] = []
        self._ii: list[_Ii] = []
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
            if not q.isiv:
                return False, 0
            return True, q.step
        if w != _XINS:
            return False, 0

        iidx = self._idx[ref_val(r)]
        x = self._ii[iidx]
        if x.aff:
            return x.aff == 1, x.step
        x.aff = 2  # mark visiting / non-affine to break cycles
        ins = self._loop.ins[iidx]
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

        else:
            return False, 0

        x.aff = 1
        x.step = st
        return True, st

    def _vecarg(self, r: Ref, k: int, i: Ins) -> bool:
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
            return not q.isiv and q.p.cls == k and req(q.red_ref, i.to)
        if w == _XINS:
            iidx = self._idx[ref_val(r)]
            x = self._ii[iidx]
            if x.kind not in (_KLOAD, _KVEC, _KVPASS):
                return False
            return self._loop.ins[iidx].cls == k
        return False

    def _infer_elem_bytes(self) -> int:
        """Infer a uniform element width in bytes (`8`, `4`, or `1`) across all loads/stores in `@L`, or `0`."""

        eb = 0
        for i in self._loop.ins:
            op = i.op
            cur = 0
            if is_load(op):
                if op == O.load and i.cls in (KL, KD):
                    cur = 8
                elif (op == O.load and i.cls in (KW, KS)) or (op in (O.loadsw, O.loaduw) and i.cls == KW):
                    cur = 4
                elif op in (O.loadub, O.loadsb) and i.cls == KW:
                    cur = 1
                else:
                    self._why = 'load is not a consecutive 64/32/8-bit load'
                    return 0
            elif is_store(op):
                if op in (O.storel, O.stored):
                    cur = 8
                elif op in (O.storew, O.stores):
                    cur = 4
                elif op == O.storeb:
                    cur = 1
                else:
                    self._why = 'store is not a consecutive 64/32/8-bit store'
                    return 0
            if cur:
                if eb == 0:
                    eb = cur
                elif eb != cur:
                    self._why = 'mixed element widths in loop'
                    return 0
        if eb == 0:
            self._why = 'no memory access to widen'
        return eb

    def _is_u8(self, r: Ref) -> bool:
        """Whether `r` is provably an unsigned byte value (upper 24 bits zero)."""

        rt = ref_type(r)
        if rt == RCON:
            c = self._fn.con[ref_val(r)]
            return c.type == CBITS and 0 <= c.bits <= 0xFF
        w = self._whr(r)
        if w == _XINS:
            ins = self._loop.ins[self._idx[ref_val(r)]]
            if ins.op in (O.loadub, O.extub):
                return True
            if ins.op in (O.and_, O.or_, O.xor):
                return self._is_u8(ins.arg0) and self._is_u8(ins.arg1)
        return False

    def _classify_phis(self, elem_bytes: int) -> bool:
        fn = self._fn
        blk_l = self._loop
        lid = blk_l.id
        use_tag = fn.use_tag
        use_obj = fn.use_obj
        tmp = fn.tmp
        pi: list[_Pi] = []

        p = blk_l.phi
        while p is not None:
            if len(pi) == _MAX_PHIS or p.narg != 2:
                return False
            a = 0 if p.blk[0] is blk_l else 1
            if p.blk[a] is not blk_l or p.blk[1 - a] is blk_l:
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
            ins = blk_l.ins[self._idx[ref_val(q.next_)]]
            if p.cls == KL and ins.cls == KL and ins.op == O.add:
                if req(ins.arg0, p.to) and (c := is_con_bits(fn, ins.arg1)) is not None:
                    q.isiv = True
                    q.step = c
                    continue
                if req(ins.arg1, p.to) and (c := is_con_bits(fn, ins.arg0)) is not None:
                    q.isiv = True
                    q.step = c
                    continue

            # Reduction: accumulator feeds only its own update in @L, and the update feeds only `p` in @L
            # (uses outside @L remain valid because @L always runs 1..VF remainder iterations).
            # For 8-bit loops (`elem_bytes == 1`), require either `extub`/`extsb` truncation on the recurrence
            # (for `add` or bitwise ops), or a GVN-unwrapped `and`/`or`/`xor` with a provably `u8` operand
            # (since bitwise ops carry no bits out of 0..7 and GVN eliminates the redundant `extub`).
            red_ext = 0
            red_u8_pre = False
            red_ins = ins
            if elem_bytes == 1:
                if p.cls != KW or ins.cls != KW:
                    return False
                if ins.op in (O.extub, O.extsb):
                    if self._whr(ins.arg0) != _XINS:
                        return False
                    red_ext = ins.op
                    red_ins = blk_l.ins[self._idx[ref_val(ins.arg0)]]
                    tr = tmp[ref_val(red_ins.to)]
                    for uidx in range(tr.use_off, tr.use_off + tr.nuse):
                        tag = use_tag[uidx]
                        if (tag & USE_BID_MASK) == lid:
                            if (tag >> USE_TY_SHIFT) != UINS or use_obj[uidx] is not ins:
                                return False
                elif ins.op in (O.and_, O.or_, O.xor):
                    if req(ins.arg0, p.to) == req(ins.arg1, p.to):
                        return False
                    other = ins.arg1 if req(ins.arg0, p.to) else ins.arg0
                    if not self._is_u8(other):
                        return False
                    red_u8_pre = True
                else:
                    return False

            if red_ins.cls != p.cls or not _redvop(red_ins.op, p.cls, elem_bytes, self._fast_math):
                return False
            if req(red_ins.arg0, p.to) == req(red_ins.arg1, p.to):
                return False
            tp = tmp[ref_val(p.to)]
            in_loop_uses = 0
            for uidx in range(tp.use_off, tp.use_off + tp.nuse):
                if (use_tag[uidx] & USE_BID_MASK) == lid:
                    in_loop_uses += 1
            if in_loop_uses != 1:
                return False
            tn = tmp[ref_val(q.next_)]
            for uidx in range(tn.use_off, tn.use_off + tn.nuse):
                tag = use_tag[uidx]
                if (tag & USE_BID_MASK) == lid:
                    if (tag >> USE_TY_SHIFT) != UPHI or use_obj[uidx] is not p:
                        return False
            q.redop = red_ins.op
            q.red_ref = red_ins.to
            q.red_ext = red_ext
            q.red_u8_pre = red_u8_pre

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
            ins = self._loop.ins[iidx]
            a0 = self._first(ins.arg0)
            if ins.op == O.copy:
                x.v0 = a0
            else:
                a1 = self._first(ins.arg1)
                x.v0 = self._emit_ins(self._guard, ins.op, ins.cls, a0, a1)
        return x.v0

    def _smap(self, r: Ref) -> Ref:
        w = self._whr(r)
        if w == _XPHI:
            return self._pi[self._idx[ref_val(r)]].vphi
        if w == _XINS:
            v = self._ii[self._idx[ref_val(r)]].v
            check(not req(v, R))
            return v
        return r

    def _vmap(self, r: Ref, k: int) -> Ref:
        if req(r, R):
            return R
        w = self._whr(r)
        if w in (_XPHI, _XINS):
            return self._smap(r)
        sop = _splatop(k, self._elem_bytes)
        for sr, sk, sv in self._splats:
            if req(sr, r) and sk == sop:
                return sv
        v = self._emit_ins(self._vpre, sop, KV, r, R)
        self._splats.append((r, sop, v))
        return v

    def _mkblk(self, sfx: str) -> Blk:
        b = new_blk(self._fn)
        b.name = f'{self._loop.name}.{sfx}'
        b.loop = self._loop.loop
        return b

    def _try_loop(self) -> bool:  # noqa: C901
        fn = self._fn
        blk_l = self._loop
        vbytes = self._target.vbytes

        # 1. Shape of the loop: single-block rotated loop with one preheader and one self back-edge.
        self._why = 'not a single-block counted loop'
        if blk_l is fn.start or blk_l.npred != 2:
            return False
        if blk_l.jmp.type != J.jnz or (blk_l.s1 is blk_l) == (blk_l.s2 is blk_l):
            return False
        pred = blk_l.pred[1] if blk_l.pred[0] is blk_l else blk_l.pred[0]
        if pred is blk_l:
            return False

        # 1b. Determine uniform element width (8, 4, or 1 bytes) across all memory ops in `@L`.
        elem_bytes = self._infer_elem_bytes()
        if not elem_bytes:
            return False
        self._elem_bytes = elem_bytes
        vf = vbytes // elem_bytes

        # 2. Classify phis (inductions and reductions).
        self._why = 'phi is neither an induction nor a reduction'
        for n, i in enumerate(blk_l.ins):
            if ref_type(i.to) == RTMP and ref_val(i.to) >= TMP0:
                tv = ref_val(i.to)
                self._where[tv] = _XINS
                self._idx[tv] = n
        if not self._classify_phis(elem_bytes):
            return False

        # 3. Exit test: continue while (iv + 1) <, <u, or != invariant bound.
        self._why = 'exit test is not iv+1 <, <u or != invariant'
        jarg = blk_l.jmp.arg
        if self._whr(jarg) != _XINS:
            return False
        if fn.tmp[ref_val(jarg)].nuse != 1:
            return False
        ci = blk_l.ins[self._idx[ref_val(jarg)]]
        ok_cmp, ck, cc = is_cmp(ci.op)
        if not ok_cmp or ck != KL:
            return False
        if blk_l.s2 is blk_l:
            _, _, cc = is_cmp(cmpwlneg(ci.op))
        ctrl: _Pi | None = None
        bound: Ref = R
        for q in self._pi:
            if not q.isiv:
                continue
            if req(q.next_, ci.arg0):
                ctrl = q
                bound = ci.arg1
            elif req(q.next_, ci.arg1):
                ctrl = q
                bound = ci.arg0
                cc = cmpop(cc)
        if ctrl is None or ctrl.step != 1 or self._whr(bound) != _XOUT:
            return False
        if cc not in (CISLT, CIULT, CINE):
            return False

        # 4. Classify every instruction in the loop body.
        nmem = 0
        has_vmulw = self._target.has_vmulw
        splat_keys: set[tuple[Ref, int]] = set()
        for n, i in enumerate(blk_l.ins):
            x = self._ii[n]
            op = i.op
            if op in (O.nop, O.dbgloc) or i is ci:
                x.kind = _KSKIP
                continue
            if is_store(op):
                self._why = 'store is not a consecutive 64/32/8-bit store'
                k = _STORE_CLS[op]
                ok_aff, st = self._affine(i.arg1)
                if not ok_aff or st != elem_bytes:
                    return False
                if not self._vecarg(i.arg0, k, i):
                    return False
                if self._whr(i.arg0) == _XOUT:
                    splat_keys.add((i.arg0, _splatop(k, elem_bytes)))
                x.kind = _KSTORE
                nmem += 1
                continue
            if is_load(op):
                self._why = 'load is not a consecutive 64/32/8-bit load'
                ok_aff, st = self._affine(i.arg0)
                if not ok_aff or st != elem_bytes:
                    return False
                x.kind = _KLOAD
                nmem += 1
                continue
            self._why = 'instruction has no result'
            if self._whr(i.to) != _XINS:
                return False
            ok_aff, _ = self._affine(i.to)
            if ok_aff:
                x.kind = _KSCAL
                for q in self._pi:
                    if req(q.next_, i.to):
                        x.kind = _KIVN
                        break
                continue
            self._why = 'operation or operand cannot be widened'
            if elem_bytes == 1 and op in (O.extub, O.extsb) and i.cls == KW:
                if not self._vecarg(i.arg0, KW, i):
                    return False
                if self._whr(i.arg0) == _XOUT:
                    splat_keys.add((i.arg0, O.vsplatb))
                x.kind = _KVPASS
                continue
            if not _vecop(op, i.cls, elem_bytes, has_vmulw):
                return False
            if not self._vecarg(i.arg0, i.cls, i) or not self._vecarg(i.arg1, i.cls, i):
                return False
            if self._whr(i.arg0) == _XOUT:
                splat_keys.add((i.arg0, _splatop(i.cls, elem_bytes)))
            if self._whr(i.arg1) == _XOUT:
                splat_keys.add((i.arg1, _splatop(i.cls, elem_bytes)))
            x.kind = _KVEC

        self._why = 'no memory access to widen'
        if nmem == 0:
            return False
        self._why = 'too many invariants'
        if len(splat_keys) > _MAX_SPLATS:
            return False

        # 5. Collect runtime memory overlap checks for every (store, other access) pair with distinct addresses.
        self._why = 'too many runtime checks'
        chk: list[tuple[Ref, Ref]] = []
        chk_seen: set[tuple[Ref, Ref]] = set()
        nins = len(blk_l.ins)
        for n in range(nins):
            if self._ii[n].kind != _KSTORE:
                continue
            d_ref = blk_l.ins[n].arg1
            for m in range(nins):
                if m == n:
                    continue
                km = self._ii[m].kind
                if km == _KSTORE:
                    if m < n:
                        continue
                    t_ref = blk_l.ins[m].arg1
                elif km == _KLOAD:
                    t_ref = blk_l.ins[m].arg0
                else:
                    continue
                if req(d_ref, t_ref):
                    continue
                pair = (d_ref, t_ref)
                if pair in chk_seen:
                    continue
                if len(chk) == _MAX_CHECKS:
                    return False
                chk_seen.add(pair)
                chk.append(pair)

        # Loop is legal: build guard (@G), vector preheader (@VP), vector loop (@V), and middle block (@M).
        blk_g = self._mkblk('vguard')
        blk_vp = self._mkblk('vpre')
        blk_v = self._mkblk('vloop')
        blk_m = self._mkblk('vmid')
        blk_v.loop = min(max(blk_l.loop, 1) * 10, _MAX_LOOP_WEIGHT)
        self._guard = blk_g
        self._vpre = blk_vp
        self._splats = []

        # Guard block: verify enough iterations (rem > VF) and no runtime overlap (|s0 - a0| >= vbytes).
        rem = self._emit_ins(blk_g, O.sub, KL, bound, ctrl.init)
        g = self._emit_ins(blk_g, O.csgtl, KW, rem, get_con(vf, fn))
        if cc == CIULT:
            t_ord = self._emit_ins(blk_g, O.cultl, KW, ctrl.init, bound)
            g = self._emit_ins(blk_g, O.and_, KW, g, t_ord)
        elif cc == CISLT:
            t_ord = self._emit_ins(blk_g, O.csltl, KW, ctrl.init, bound)
            g = self._emit_ins(blk_g, O.and_, KW, g, t_ord)
        for s_ref, a_ref in chk:
            diff = self._emit_ins(blk_g, O.sub, KL, self._first(s_ref), self._first(a_ref))
            diff = self._emit_ins(blk_g, O.add, KL, diff, get_con(vbytes - 1, fn))
            t_ok = self._emit_ins(blk_g, O.cugel, KW, diff, get_con(2 * vbytes - 1, fn))
            g = self._emit_ins(blk_g, O.and_, KW, g, t_ok)
        blk_g.jmp.type = J.jnz
        blk_g.jmp.arg = g
        blk_g.s1 = blk_vp
        blk_g.s2 = blk_l

        # Vector preheader: compute vector trip limit leaving 1..VF remainder iterations for @L.
        t_cnt = self._emit_ins(blk_vp, O.sub, KL, rem, get_con(1, fn))
        t_cnt = self._emit_ins(blk_vp, O.and_, KL, t_cnt, get_con(-vf, fn))
        nvec = self._emit_ins(blk_vp, O.add, KL, ctrl.init, t_cnt)
        blk_vp.jmp.type = J.jmp
        blk_vp.s1 = blk_v

        # Vector loop body.
        for q in self._pi:
            q.vphi = new_tmp('vec', KL if q.isiv else KV, fn)

        for n, i in enumerate(blk_l.ins):
            x = self._ii[n]
            kind = x.kind
            if kind == _KSKIP:
                continue
            if kind == _KSCAL:
                x.v = self._emit_ins(blk_v, i.op, i.cls, self._smap(i.arg0), self._smap(i.arg1))
            elif kind == _KIVN:
                q_iv = next(q for q in self._pi if req(q.next_, i.to))
                x.v = self._emit_ins(blk_v, O.add, KL, q_iv.vphi, get_con(wrap64(q_iv.step * vf), fn))
            elif kind == _KLOAD:
                x.v = self._emit_ins(blk_v, O.vload, KV, self._smap(i.arg0), R)
            elif kind == _KSTORE:
                sk = _STORE_CLS[i.op]
                blk_v.ins.append(Ins(O.vstore, KW, R, self._vmap(i.arg0, sk), self._smap(i.arg1)))
            elif kind == _KVPASS:
                x.v = self._vmap(i.arg0, i.cls)
            elif kind == _KVEC:
                x.v = self._emit_ins(
                    blk_v,
                    _vecop(i.op, i.cls, elem_bytes, has_vmulw),
                    KV,
                    self._vmap(i.arg0, i.cls),
                    self._vmap(i.arg1, i.cls),
                )
            else:
                die('unreachable')

        vc = self._emit_ins(blk_v, O.cnel, KW, self._smap(ctrl.next_), nvec)
        blk_v.jmp.type = J.jnz
        blk_v.jmp.arg = vc
        blk_v.s1 = blk_v
        blk_v.s2 = blk_m

        for q in reversed(self._pi):
            q.vnext = self._smap(q.next_)
            if q.isiv:
                vinit = q.init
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

        # Middle block: reduce vector accumulators and rewrite @L's phis to merge (@G, @M, @L).
        blk_m.jmp.type = J.jmp
        blk_m.s1 = blk_l
        for q in self._pi:
            p = q.p
            cur = q.vnext
            if not q.isiv:
                rk = p.cls
                t_red = self._emit_ins(blk_m, _redvop(q.redop, rk, elem_bytes, self._fast_math), rk, cur, R)
                if q.red_u8_pre:
                    t_red = self._emit_ins(blk_m, O.extub, rk, t_red, R)
                cur = self._emit_ins(blk_m, q.redop, rk, q.init, t_red)
                if q.red_ext:
                    cur = self._emit_ins(blk_m, q.red_ext, rk, cur, R)
            p.blk = [blk_g, blk_m, blk_l]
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
            if b.s1 is not b and b.s2 is not b:
                if dbg_v and any(pb.id >= b.id for pb in b.pred):
                    self._dbg(f'@{b.name} not vectorized: loop has several blocks (control flow in the body)')
                b = b.link
                continue

            self._loop = b
            self._ii = [_Ii() for _ in range(len(b.ins))]
            self._why = ''
            if self._try_loop():
                changed = True
            elif dbg_v:
                self._dbg(f'@{b.name} not vectorized: {self._why}')

            # Reset loop-local temp maps before scanning the next block.
            p = b.phi
            while p is not None:
                pv = ref_val(p.to)
                if pv < self._ntmp0:
                    self._where[pv] = _XOUT
                p = p.link
            for i in b.ins:
                if ref_type(i.to) == RTMP:
                    tv = ref_val(i.to)
                    if tv < self._ntmp0:
                        self._where[tv] = _XOUT

            b = b.link

        if dbg_v:
            nn(self._dumper).print_fn(fn, '\n> After vectorization:\n')
        return changed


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
