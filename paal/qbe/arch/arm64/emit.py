"""
arm64 text assembly emission - the translation of qbe's ``arm64/emit.c``.

Composes `Arm64EmitBase` (`arm64/emitbase.py`): the ``_emitf`` interpreter turns the first space of each format into a
tab (qbe's column convention), handles the %W/%L/%S/%D class overrides and the %? scratch register (ip1 / v31), and
prints arm64 immediates with the lsl-12 form.
"""
import typing as ta

from ...emit.text import ColdTramp
from ...emit.text import branch_targets
from ...emit.text import elf_emitfnfin
from ...emit.text import emitdbgloc
from ...emit.text import emitfnlnk
from ...emit.text import plan_coldmaps
from ...ir.bits import MASK32
from ...ir.bits import MASK64
from ...ir.check import check
from ...ir.check import die
from ...ir.check import nn
from ...ir.emitstate import EmitState
from ...ir.ops import JJF
from ...ir.ops import J
from ...ir.ops import O
from ...ir.ops import is_xsel
from ...ir.options import DEFAULT_OPTIONS
from ...ir.options import CompileOptions
from ...ir.options import StackMapSink
from ...ir.strings import StringTable
from ...ir.types import CADDR
from ...ir.types import CBITS
from ...ir.types import KD
from ...ir.types import KL
from ...ir.types import KS
from ...ir.types import KV
from ...ir.types import KW
from ...ir.types import NCMP
from ...ir.types import RCON
from ...ir.types import RMEM
from ...ir.types import RSLOT
from ...ir.types import RTMP
from ...ir.types import SEXT
from ...ir.types import SEXTTHR
from ...ir.types import SGLO
from ...ir.types import SLOT
from ...ir.types import STHR
from ...ir.types import TMP
from ...ir.types import Blk
from ...ir.types import Con
from ...ir.types import Fn
from ...ir.types import Ins
from ...ir.types import R
from ...ir.types import Ref
from ...ir.types import Target
from ...ir.types import is_reg
from ...ir.types import kbase
from ...ir.types import kwide
from ...ir.types import ref_type
from ...ir.types import ref_val
from ...ir.types import req
from ...ir.types import rsval
from ...ir.types import rtype
from .emitbase import CTOA
from .emitbase import FPR_MASK
from .emitbase import JTBIT
from .emitbase import JZERO
from .emitbase import LOGICAL_OPS
from .emitbase import V31
from .emitbase import VEC_BIN_OPS
from .emitbase import VEC_LOAD_WIDEN
from .emitbase import VEC_RED_BIT8_OPS
from .emitbase import VEC_RED_BIT16_OPS
from .emitbase import VEC_RED_BIT32_OPS
from .emitbase import VEC_RED_INT_OPS
from .emitbase import VEC_SHIFT_OPS
from .emitbase import VEC_STORE_NARROW
from .emitbase import VEC_UNARY_OPS
from .emitbase import Arm64EmitBase
from .emitbase import Arm64EmitEnv
from .emitbase import Cas0Key
from .emitbase import Cm0Key
from .emitbase import Id0Key
from .emitbase import Jt0Key
from .emitbase import Lit0Key
from .emitbase import mem_operand
from .emitbase import mem_reg_operand
from .emitbase import movwide_ops
from .emitbase import rname
from .emitbase import vreg_idx
from .isel import arm64_logimm
from .pair import XZR_REG
from .pair import MemPair
from .pair import MulAcc
from .pair import pair_block
from .types import IP0
from .types import IP1
from .types import LR
from .types import R0
from .types import V0
from .types import V30


##


class _Arm64Emitfn(Arm64EmitBase):
    def _emitf(self, s: str, i: Ins, e: Arm64EmitEnv) -> None:
        f = nn(e.f)
        f.write('\t')

        sp = False
        pc = 0
        while True:
            k = i.cls
            while pc < len(s) and s[pc] != '%':
                c = s[pc]
                if c == ' ' and not sp:
                    f.write('\t')
                    sp = True
                else:
                    f.write(c)

                pc += 1

            if pc >= len(s):
                f.write('\n')
                return

            pc += 1  # skip '%'
            while True:
                c = s[pc]
                pc += 1
                if c == 'W':
                    k = KW
                    continue

                if c == 'L':
                    k = KL
                    continue

                if c == 'S':
                    k = KS
                    continue

                if c == 'D':
                    k = KD
                    continue

                if c == 'Q':
                    k = KV
                    continue

                break

            if c == '?':
                if kbase(k) == 0:
                    f.write(rname(IP1, k))
                else:
                    f.write(rname(V31, k))

            elif c in ('=', '0'):
                r = i.to if c == '=' else i.arg0
                if (
                        c == '0' and ref_type(r) == RCON
                        and e.fn.con[ref_val(r)].type == CBITS and e.fn.con[ref_val(r)].bits == 0
                ):
                    f.write('xzr' if k == KL else 'wzr')
                else:
                    check(is_reg(r) or req(r, TMP(V31)))
                    f.write(rname(ref_val(r), k))

            elif c == '1':
                r = i.arg1
                rt = rtype(r)
                if rt == RTMP:
                    check(is_reg(r))
                    f.write(rname(ref_val(r), k))

                elif rt == RCON:
                    pc2 = e.fn.con[ref_val(r)]
                    n = pc2.bits
                    check(pc2.type == CBITS)
                    if is_xsel(i.op):
                        check(n == 0)
                        f.write('xzr' if k == KL else 'wzr')

                    elif i.op in LOGICAL_OPS:
                        # (not in qbe) a bitmask immediate, as wide as the instruction
                        n &= MASK64 if k == KL else MASK32
                        check(arm64_logimm(n, k))
                        f.write(f'#{n}')

                    elif (n & ((1 << 64) - 1)) >> 24:
                        check(arm64_logimm(n, k))
                        f.write(f'#{n & ((1 << 64) - 1)}')

                    elif n & 0xFFF000:
                        check(not (n & ~0xFFF000))
                        f.write(f'#{n >> 12}, lsl #12')

                    else:
                        check(not (n & ~0xFFF))
                        f.write(f'#{n}')

                else:
                    die('invalid second argument')

            elif c == 'M':
                c = s[pc]
                pc += 1
                check(c in ('0', '1', '='))
                r = i.to if c == '=' else (i.arg0 if c == '0' else i.arg1)
                rt = rtype(r)
                if rt == RTMP:
                    check(is_reg(r))
                    f.write(f'[{rname(ref_val(r), KL)}]')

                elif rt == RSLOT:
                    f.write(f'[x29, {self._slot(r, e)}]')

                elif rt == RMEM:
                    m = e.fn.mem[ref_val(r)]
                    if (ro := mem_reg_operand(m)) is not None:
                        base_r, idx_r, sh = ro
                        if sh:
                            f.write(f'[{rname(base_r, KL)}, {rname(idx_r, KL)}, lsl #{sh}]')
                        else:
                            f.write(f'[{rname(base_r, KL)}, {rname(idx_r, KL)}]')
                    else:
                        base, off = mem_operand(m)
                        f.write(f'[{rname(base, KL)}, #{off}]')

                else:
                    die('todo (arm emit): unhandled ref')

            else:
                die('invalid escape')

    def _loadaddr(self, c: Con, rn: str, e: Arm64EmitEnv) -> None:
        f = nn(e.f)
        if c.sym.type == SGLO:
            if self._target.apple:
                s = '\tadrp\tR, S@pageO\n\tadd\tR, R, S@pageoffO\n'
            else:
                s = '\tadrp\tR, SO\n\tadd\tR, R, #:lo12:SO\n'

        elif c.sym.type in (SEXTTHR, STHR):
            if self._target.apple:
                s = '\tadrp\tR, S@tlvppage\n\tldr\tR, [R, S@tlvppageoff]\n'
            elif c.sym.type == SEXTTHR:
                check(c.bits == 0)
                # Use globally reserved IP1 (x17), or R18 (x18) when _emitcopy loads directly into IP1.
                scr = 'x18' if rn == 'x17' else 'x17'
                s = (
                    '\tmrs\tR, tpidr_el0\n'
                    f'\tadrp\t{scr}, :gottprel:S\n'
                    f'\tldr\t{scr}, [{scr}, #:gottprel_lo12:S]\n'
                    f'\tadd\tR, R, {scr}\n'
                )
            else:
                s = '\tmrs\tR, tpidr_el0\n\tadd\tR, R, #:tprel_hi12:SO, lsl #12\n\tadd\tR, R, #:tprel_lo12_nc:SO\n'

        elif c.sym.type == SEXT:
            # qbe 80d745c: an extern's offset is added after the GOT load (isel splits it off), never folded in here
            check(c.bits == 0)
            if self._target.apple:
                s = '\tadrp\tR, S@gotpage\n\tldr\tR, [R, S@gotpageoff]\n'
            else:
                s = '\tadrp\tR, :got:S\n\tldr\tR, [R, #:got_lo12:S]\n'

        else:
            s = die('unreachable')

        l = self._strings.str_(c.sym.id)
        p = '' if l.startswith('"') else self._target.assym
        for ch in s:
            if ch == 'R':
                f.write(rn)

            elif ch == 'S':
                f.write(p)
                f.write(l)

            elif ch == 'O':
                if c.bits:
                    # TODO, handle large offsets
                    f.write(f'+{c.bits}')

            else:
                f.write(ch)

    def _loadcon(self, c: Con, r: int, k: int, e: Arm64EmitEnv) -> None:
        f = nn(e.f)
        w = kwide(k)
        rn = rname(r, k)
        n = c.bits
        if c.type == CADDR:
            rn = rname(r, KL)
            self._loadaddr(c, rn, e)
            return

        check(c.type == CBITS)
        if not w:
            n = ((n & 0xFFFFFFFF) ^ 0x80000000) - 0x80000000

        if (n | 0xFFFF) == -1 or arm64_logimm(n, k):
            f.write(f'\tmov\t{rn}, #{n}\n')
        else:
            ops = movwide_ops(n, w)
            if w and e.use_pool and len(ops) >= 3:
                pid = e.pool_entry(n & MASK64)
                f.write(f'\tldr\t{rn}, {self._target.asloc}lit{self._emit_state[Lit0Key] + pid}\n')
                return

            for mnem, imm16, sh in ops:
                if sh:
                    f.write(f'\t{mnem}\t{rn}, #{hex(imm16)}, lsl #{sh}\n')
                else:
                    f.write(f'\t{mnem}\t{rn}, #{imm16}\n')

    def _emit_addr(self, i: Ins, e: Arm64EmitEnv) -> None:
        f = nn(e.f)
        check(rtype(i.arg0) == RSLOT)
        rn = rname(ref_val(i.to), KL)
        s = self._slot(i.arg0, e)
        if s <= 4095:
            f.write(f'\tadd\t{rn}, x29, #{s}\n')

        elif s <= 65535:
            f.write(f'\tmov\t{rn}, #{s}\n\tadd\t{rn}, x29, {rn}\n')

        else:
            f.write(f'\tmov\t{rn}, #{s & 0xFFFF}\n\tmovk\t{rn}, #{s >> 16}, lsl #16\n\tadd\t{rn}, x29, {rn}\n')

    def _emit_call_con(self, i: Ins, e: Arm64EmitEnv) -> None:
        c = e.fn.con[ref_val(i.arg0)]
        if c.type != CADDR or (c.sym.type & STHR) or c.bits:
            die('invalid call argument')
        l = self._strings.str_(c.sym.id)
        p = '' if l.startswith('"') else self._target.assym
        nn(e.f).write(f'\tbl\t{p}{l}\n')

    def _emit_dbgloc(self, i: Ins, e: Arm64EmitEnv) -> None:
        emitdbgloc(self._emit_state, ref_val(i.arg0), ref_val(i.arg1), nn(e.f))

    def _emit_retaddr(self, i: Ins, e: Arm64EmitEnv) -> None:
        check(is_reg(i.to))
        nn(e.f).write(f'\tldr\t{rname(ref_val(i.to), KL)}, [x29, #8]\n')

    def _emit_readtp(self, i: Ins, e: Arm64EmitEnv) -> None:
        check(is_reg(i.to))
        sysreg = 'tpidrro_el0' if self._target.apple else 'tpidr_el0'
        nn(e.f).write(f'\tmrs\t{rname(ref_val(i.to), KL)}, {sysreg}\n')

    def _emit_casb(self, i: Ins, e: Arm64EmitEnv) -> None:
        f = nn(e.f)
        check((req(i.to, R) or is_reg(i.to)) and is_reg(i.arg0))
        addr = rname(ref_val(i.arg0), KL)
        cset = f'\tcset\t{rname(ref_val(i.to), KW)}, eq\n' if not req(i.to, R) else ''
        if self._target.lse:
            if i.op == O.casb:
                exp = e.fn.con[ref_val(i.arg1)].bits
                f.write(
                    f'\tmov\tw17, #{exp}\n'
                    f'\tcasalb\tw17, wzr, [{addr}]\n'
                    f'\tcmp\tw17, #{exp}\n'
                    f'{cset}',
                )
            else:
                check(is_reg(i.arg1))
                des_s = rname(ref_val(i.arg1), KW)
                f.write(
                    f'\tlsr\tw17, {des_s}, #8\n'
                    f'\tcasalb\tw17, {des_s}, [{addr}]\n'
                    f'\tcmp\tw17, {des_s}, lsr #8\n'
                    f'{cset}',
                )
            return

        cid = self._emit_state[Cas0Key]
        self._emit_state[Cas0Key] = cid + 1
        loc = self._target.asloc
        la = f'{loc}cas{cid}a'
        lb = f'{loc}cas{cid}b'
        if i.op == O.casb:
            des_s = 'wzr'
            expected = f'#{e.fn.con[ref_val(i.arg1)].bits}'
        else:
            check(is_reg(i.arg1))
            des_s = rname(ref_val(i.arg1), KW)
            expected = f'{des_s}, lsr #8'
        f.write(
            f'{la}:\n'
            f'\tldaxrb\tw17, [{addr}]\n'
            f'\tcmp\tw17, {expected}\n'
            f'\tb.ne\t{lb}\n'
            f'\tstlxrb\tw17, {des_s}, [{addr}]\n'
            f'\tcbnz\tw17, {la}\n'
            f'{lb}:\n'
            f'{cset}',
        )

    def _emit_atomic_rmw(self, i: Ins, e: Arm64EmitEnv) -> None:
        f = nn(e.f)
        check((req(i.to, R) or is_reg(i.to)) and is_reg(i.arg0) and is_reg(i.arg1))
        op = i.op
        is_add = op >= O.xaddb
        idx = (op - O.xaddb) if is_add else (op - O.xchgb)
        sfx = ('b', 'h', '', '')[idx]
        k = KL if idx == 3 else KW
        val_s = rname(ref_val(i.arg0), k)
        addr_s = rname(ref_val(i.arg1), KL)
        if req(i.to, R):
            # ARMv8.1 LSE disables acquire ordering when Rt is wzr/xzr; use reserved scratch IP1 (w17/x17).
            dst_s = 'x17' if k == KL else 'w17'
        else:
            dst_s = rname(ref_val(i.to), k)
        if self._target.lse:
            mn = ('ldaddal' if is_add else 'swpal') + sfx
            f.write(f'\t{mn}\t{val_s}, {dst_s}, [{addr_s}]\n')
            return
        cid = self._emit_state[Cas0Key]
        self._emit_state[Cas0Key] = cid + 1
        la = f'{self._target.asloc}cas{cid}a'
        r17 = 'x17' if k == KL else 'w17'
        if not is_add:
            if req(i.to, R):
                # Dead xchg result: ldaxr still needed for acquire ordering; IP1 holds both old & status.
                f.write(
                    f'{la}:\n'
                    f'\tldaxr{sfx}\t{r17}, [{addr_s}]\n'
                    f'\tstlxr{sfx}\tw17, {val_s}, [{addr_s}]\n'
                    f'\tcbnz\tw17, {la}\n',
                )
            else:
                check(ref_val(i.to) != ref_val(i.arg0) and ref_val(i.to) != ref_val(i.arg1))
                f.write(
                    f'{la}:\n'
                    f'\tldaxr{sfx}\t{dst_s}, [{addr_s}]\n'
                    f'\tstlxr{sfx}\tw17, {val_s}, [{addr_s}]\n'
                    f'\tcbnz\tw17, {la}\n',
                )
        else:
            check(not req(i.to, R) and ref_val(i.to) != ref_val(i.arg0) and ref_val(i.to) != ref_val(i.arg1))
            f.write(
                f'{la}:\n'
                f'\tldaxr{sfx}\t{r17}, [{addr_s}]\n'
                f'\tadd\t{dst_s}, {r17}, {val_s}\n'
                f'\tstlxr{sfx}\tw17, {dst_s}, [{addr_s}]\n'
                f'\tcbnz\tw17, {la}\n'
                f'\tsub\t{dst_s}, {dst_s}, {val_s}\n',
            )

    def _emit_xcmpxchg(self, i: Ins, e: Arm64EmitEnv) -> None:
        f = nn(e.f)
        check(is_reg(i.arg0) and is_reg(i.arg1))
        idx = i.op - O.xcmpxchgb
        sfx = ('b', 'h', '', '')[idx]
        k = KL if idx == 3 else KW
        addr_s = rname(ref_val(i.arg0), KL)
        des_s = rname(ref_val(i.arg1), k)
        r0 = 'x0' if k == KL else 'w0'
        if self._target.lse:
            f.write(f'\tcasal{sfx}\t{r0}, {des_s}, [{addr_s}]\n')
            return
        cid = self._emit_state[Cas0Key]
        self._emit_state[Cas0Key] = cid + 1
        loc = self._target.asloc
        la = f'{loc}cas{cid}a'
        lb = f'{loc}cas{cid}b'
        lc = f'{loc}cas{cid}c'
        r17 = 'x17' if k == KL else 'w17'
        f.write(
            f'{la}:\n'
            f'\tldaxr{sfx}\t{r17}, [{addr_s}]\n'
            f'\tcmp\t{r17}, {r0}\n'
            f'\tb.ne\t{lb}\n'
            f'\tstlxr{sfx}\tw17, {des_s}, [{addr_s}]\n'
            f'\tcbnz\tw17, {la}\n'
            f'\tb\t{lc}\n'
            f'{lb}:\n'
            f'\tmov\t{r0}, {r17}\n'
            f'{lc}:\n',
        )

    def _emit_jtaddr(self, i: Ins, e: Arm64EmitEnv) -> None:
        check(is_reg(i.to))
        nn(e.f).write(f'\tadr\t{rname(ref_val(i.to), KL)}, {self._target.asloc}jt{e.jt0 + rsval(i.arg0)}\n')

    def _emit_vec(self, i: Ins, e: Arm64EmitEnv) -> None:
        f = nn(e.f)
        op = i.op
        if op == O.vsplatl:
            check(is_reg(i.arg0))
            f.write(f'\tdup\tv{vreg_idx(i.to)}.2d, {rname(ref_val(i.arg0), KL)}\n')
            return

        if op == O.vsplatd:
            f.write(f'\tdup\tv{vreg_idx(i.to)}.2d, v{vreg_idx(i.arg0)}.d[0]\n')
            return

        if op == O.vsplatw:
            check(is_reg(i.arg0))
            f.write(f'\tdup\tv{vreg_idx(i.to)}.4s, {rname(ref_val(i.arg0), KW)}\n')
            return

        if op == O.vsplats:
            f.write(f'\tdup\tv{vreg_idx(i.to)}.4s, v{vreg_idx(i.arg0)}.s[0]\n')
            return

        if op == O.vsplath:
            check(is_reg(i.arg0))
            f.write(f'\tdup\tv{vreg_idx(i.to)}.8h, {rname(ref_val(i.arg0), KW)}\n')
            return

        if op == O.vsplatb:
            check(is_reg(i.arg0))
            f.write(f'\tdup\tv{vreg_idx(i.to)}.16b, {rname(ref_val(i.arg0), KW)}\n')
            return

        if op == O.vredaddd:
            f.write(f'\tfaddp\td{vreg_idx(i.to)}, v{vreg_idx(i.arg0)}.2d\n')
            return

        if op == O.vredadds:
            s = vreg_idx(i.arg0)
            f.write(
                f'\tfaddp\tv31.4s, v{s}.4s, v{s}.4s\n'
                f'\tfaddp\ts{vreg_idx(i.to)}, v31.2s\n',
            )
            return

        if op == O.vredaddw:
            check(is_reg(i.to))
            f.write(
                f'\taddv\ts31, v{vreg_idx(i.arg0)}.4s\n'
                f'\tmov\t{rname(ref_val(i.to), KW)}, v31.s[0]\n',
            )
            return

        if op == O.vredaddh:
            check(is_reg(i.to))
            f.write(
                f'\taddv\th31, v{vreg_idx(i.arg0)}.8h\n'
                f'\tumov\t{rname(ref_val(i.to), KW)}, v31.h[0]\n',
            )
            return

        if op == O.vredaddb:
            check(is_reg(i.to))
            f.write(
                f'\taddv\tb31, v{vreg_idx(i.arg0)}.16b\n'
                f'\tumov\t{rname(ref_val(i.to), KW)}, v31.b[0]\n',
            )
            return

        if (red_mn := VEC_RED_INT_OPS.get(op)) is not None:
            check(is_reg(i.to))
            to = rname(ref_val(i.to), KL)
            s = vreg_idx(i.arg0)
            f.write(
                f'\tmov\t{to}, v{s}.d[0]\n'
                f'\tmov\tx17, v{s}.d[1]\n'
                f'\t{red_mn}\t{to}, {to}, x17\n',
            )
            return

        if (red_mn := VEC_RED_BIT32_OPS.get(op)) is not None:
            check(is_reg(i.to))
            to_w = rname(ref_val(i.to), KW)
            s = vreg_idx(i.arg0)
            f.write(
                f'\text\tv31.16b, v{s}.16b, v{s}.16b, #8\n'
                f'\t{red_mn}\tv31.16b, v{s}.16b, v31.16b\n'
                f'\tmov\t{to_w}, v31.s[0]\n'
                f'\tmov\tw17, v31.s[1]\n'
                f'\t{red_mn}\t{to_w}, {to_w}, w17\n',
            )
            return

        if (red_mn := VEC_RED_BIT16_OPS.get(op)) is not None:
            check(is_reg(i.to))
            to_x = rname(ref_val(i.to), KL)
            to_w = rname(ref_val(i.to), KW)
            s = vreg_idx(i.arg0)
            f.write(
                f'\text\tv31.16b, v{s}.16b, v{s}.16b, #8\n'
                f'\t{red_mn}\tv31.16b, v{s}.16b, v31.16b\n'
                f'\tmov\t{to_x}, v31.d[0]\n'
                f'\tlsr\tx17, {to_x}, #32\n'
                f'\t{red_mn}\t{to_w}, {to_w}, w17\n'
                f'\tlsr\tw17, {to_w}, #16\n'
                f'\t{red_mn}\t{to_w}, {to_w}, w17\n',
            )
            return

        if (red_mn := VEC_RED_BIT8_OPS.get(op)) is not None:
            check(is_reg(i.to))
            to_x = rname(ref_val(i.to), KL)
            to_w = rname(ref_val(i.to), KW)
            s = vreg_idx(i.arg0)
            f.write(
                f'\text\tv31.16b, v{s}.16b, v{s}.16b, #8\n'
                f'\t{red_mn}\tv31.16b, v{s}.16b, v31.16b\n'
                f'\tmov\t{to_x}, v31.d[0]\n'
                f'\tlsr\tx17, {to_x}, #32\n'
                f'\t{red_mn}\t{to_w}, {to_w}, w17\n'
                f'\tlsr\tw17, {to_w}, #16\n'
                f'\t{red_mn}\t{to_w}, {to_w}, w17\n'
                f'\tlsr\tw17, {to_w}, #8\n'
                f'\t{red_mn}\t{to_w}, {to_w}, w17\n',
            )
            return

        if (un := VEC_UNARY_OPS.get(op)) is not None:
            mnem, arr = un
            f.write(f'\t{mnem}\tv{vreg_idx(i.to)}.{arr}, v{vreg_idx(i.arg0)}.{arr}\n')
            return

        if (wld := VEC_LOAD_WIDEN.get(op)) is not None:
            check(is_reg(i.arg0))
            sz, steps = wld
            d = vreg_idx(i.to)
            addr = rname(ref_val(i.arg0), KL)
            if sz == 8:
                f.write(f'\tldr\td{d}, [{addr}]\n')
            elif sz == 4:
                f.write(f'\tldr\ts{d}, [{addr}]\n')
            else:
                f.write(f'\tldrh\tw17, [{addr}]\n\tfmov\ts{d}, w17\n')
            for mnem, dst_arr, src_arr in steps:
                f.write(f'\t{mnem}\tv{d}.{dst_arr}, v{d}.{src_arr}\n')
            return

        if (nst := VEC_STORE_NARROW.get(op)) is not None:
            check(is_reg(i.arg1))
            sz, steps = nst
            src_idx = vreg_idx(i.arg0)
            addr = rname(ref_val(i.arg1), KL)
            for mnem, dst_arr, src_arr in steps:
                f.write(f'\t{mnem}\tv31.{dst_arr}, v{src_idx}.{src_arr}\n')
                src_idx = 31
            f.write(f'\tstr\t{"d" if sz == 8 else "s"}31, [{addr}]\n')
            return

        if op == O.vswtofd:
            d = vreg_idx(i.to)
            s = vreg_idx(i.arg0)
            f.write(
                f'\txtn\tv31.2s, v{s}.2d\n'
                f'\tsxtl\tv31.2d, v31.2s\n'
                f'\tscvtf\tv{d}.2d, v31.2d\n',
            )
            return

        if op == O.vdtosiw:
            d = vreg_idx(i.to)
            s = vreg_idx(i.arg0)
            f.write(
                f'\tfcvtzs\tv31.2d, v{s}.2d\n'
                f'\txtn\tv31.2s, v31.2d\n'
                f'\tsxtl\tv{d}.2d, v31.2s\n',
            )
            return

        if (sh := VEC_SHIFT_OPS.get(op)) is not None:
            mnem, arr = sh
            check(rtype(i.arg1) == RCON)
            c = e.fn.con[ref_val(i.arg1)]
            check(c.type == CBITS)
            f.write(f'\t{mnem}\tv{vreg_idx(i.to)}.{arr}, v{vreg_idx(i.arg0)}.{arr}, #{c.bits}\n')
            return

        if op == O.copy:
            f.write(f'\tmov\tv{vreg_idx(i.to)}.16b, v{vreg_idx(i.arg0)}.16b\n')
            return

        if op == O.swap:
            a, b = vreg_idx(i.arg0), vreg_idx(i.arg1)
            f.write(
                f'\tmov\tv31.16b, v{a}.16b\n'
                f'\tmov\tv{a}.16b, v{b}.16b\n'
                f'\tmov\tv{b}.16b, v31.16b\n',
            )
            return

        mnem, arr = VEC_BIN_OPS[op]
        f.write(f'\t{mnem}\tv{vreg_idx(i.to)}.{arr}, v{vreg_idx(i.arg0)}.{arr}, v{vreg_idx(i.arg1)}.{arr}\n')

    def _emit_epilogue(self, e: Arm64EmitEnv, omit_fp: bool, rclob_plan: list[tuple[str, int, int, int]]) -> None:
        f = nn(e.f)
        if not omit_fp:
            for kind, a, b_arg, off in rclob_plan:
                if kind == 'pair':
                    rk = KD if a >= V0 else KL
                    f.write(f'\tldp\t{rname(a, rk)}, {rname(b_arg, rk)}, [x29, #{off}]\n')
                else:
                    i = Ins(O.load, KD if a >= V0 else KL, TMP(a), SLOT(b_arg), R)
                    self._emitins(i, e)

            if e.fn.dynalloc:
                f.write('\tmov sp, x29\n')
            o = e.frame + 16
            if e.fn.vararg and not self._target.apple:
                o += 192

            if o <= 504:
                f.write(f'\tldp\tx29, x30, [sp], {o}\n')

            elif o - 16 <= 4095:
                f.write(f'\tldp\tx29, x30, [sp], 16\n\tadd\tsp, sp, #{o - 16}\n')

            elif o - 16 <= 65535:
                f.write(f'\tldp\tx29, x30, [sp], 16\n\tmov\tx16, #{o - 16}\n\tadd\tsp, sp, x16\n')

            else:
                f.write(
                    f'\tldp\tx29, x30, [sp], 16\n'
                    f'\tmov\tx16, #{(o - 16) & 0xFFFF}\n'
                    f'\tmovk\tx16, #{(o - 16) >> 16}, lsl #16\n'
                    f'\tadd\tsp, sp, x16\n',
                )

        f.write('\tret\n')

    def _emit_cold_tramp(
            self,
            tr: ColdTramp,
            cm_lbl: str,
            e: Arm64EmitEnv,
            omit_fp: bool,
            rclob_plan: list[tuple[str, int, int, int]],
    ) -> None:
        f = nn(e.f)
        fn = e.fn
        check(not omit_fp)
        save_sz = 512 if tr.uses_fpr else 256
        f.write(f'{cm_lbl}:\n')
        f.write(f'\tsub\tsp, sp, #{save_sz}\n')
        mask = tr.live_regs
        sparse = tr.sparse_regs
        for k in range(15):
            r_lo = R0 + 2 * k
            r_hi = r_lo + 1
            want_lo = not sparse or bool(mask & (1 << r_lo))
            want_hi = not sparse or bool(mask & (1 << r_hi))
            if want_lo and want_hi:
                f.write(f'\tstp\tx{2 * k}, x{2 * k + 1}, [sp, #{8 * r_lo}]\n')
            elif want_lo:
                f.write(f'\tstr\tx{2 * k}, [sp, #{8 * r_lo}]\n')
            elif want_hi:
                f.write(f'\tstr\tx{2 * k + 1}, [sp, #{8 * r_hi}]\n')
        if not tr.is_ret or not sparse or (mask & (1 << LR)):
            f.write('\tstr\tx30, [sp, #248]\n')
        if tr.uses_fpr:
            for k in range(15):
                r_lo = V0 + 2 * k
                r_hi = r_lo + 1
                want_lo = not sparse or bool(mask & (1 << r_lo))
                want_hi = not sparse or bool(mask & (1 << r_hi))
                if want_lo and want_hi:
                    f.write(f'\tstp\td{2 * k}, d{2 * k + 1}, [sp, #{8 * r_lo}]\n')
                elif want_lo:
                    f.write(f'\tstr\td{2 * k}, [sp, #{8 * r_lo}]\n')
                elif want_hi:
                    f.write(f'\tstr\td{2 * k + 1}, [sp, #{8 * r_hi}]\n')
            if not sparse or (mask & (1 << V30)):
                f.write('\tstr\td30, [sp, #504]\n')

        f.write('\tmov\tx1, x29\n')
        f.write('\tadd\tx2, sp, #0\n')
        f.write('\tmov\tw3, w17\n')

        c_ctx = fn.con[ref_val(tr.ctx)]
        if tr.ctx_indirect:
            check(c_ctx.type == CADDR)
            self._loadaddr(c_ctx, 'x0', e)
            f.write('\tldr\tx0, [x0]\n')
        else:
            self._loadcon(c_ctx, R0, KL, e)

        c_h = fn.con[ref_val(tr.handler)]
        if tr.handler_indirect:
            check(c_h.type == CADDR)
            self._loadaddr(c_h, 'x16', e)
            f.write('\tldr\tx16, [x16]\n\tblr\tx16\n')
        elif c_h.type == CADDR:
            if (c_h.sym.type & STHR) or c_h.bits:
                die('invalid coldmap handler')
            l = self._strings.str_(c_h.sym.id)
            p = '' if l.startswith('"') else self._target.assym
            f.write(f'\tbl\t{p}{l}\n')
        else:
            check(c_h.type == CBITS)
            self._loadcon(c_h, IP0, KL, e)
            f.write('\tblr\tx16\n')

        if tr.is_ret:
            if not fn.dynalloc:
                f.write(f'\tadd\tsp, sp, #{save_sz}\n')
            self._emit_epilogue(e, omit_fp, rclob_plan)
        else:
            f.write(f'\tldr\tx30, [sp, #248]\n\tadd\tsp, sp, #{save_sz}\n\tret\n')

    def arm64_emitfn(self, fn: Fn, out: ta.TextIO) -> None:  # noqa: C901
        e = Arm64EmitEnv(fn, out)
        f = out
        e.use_pool = self._can_use_pool(fn)
        if self._target.apple:
            e.fn.lnk.align = 4
        emitfnlnk(self._target, e.fn.name, e.fn.lnk, f)
        f.write('\thint\t#34\n')
        self._framelayout(e)
        omit_fp = self._omit_fp(e)
        rclob_plan = [] if omit_fp else self._rclob_plan(e)
        inline_jt, dup_ids, dead_ids = self._plan_arm64_tail_dup(e, rclob_plan)
        tb_off = self._block_max_offsets(e, dup_ids)

        if e.fn.vararg and not self._target.apple:
            for n in range(7, -1, -1):
                f.write(f'\tstr\tq{n}, [sp, -16]!\n')
            for n in range(7, -1, -2):
                f.write(f'\tstp\tx{n - 1}, x{n}, [sp, -16]!\n')

        if not omit_fp:
            if e.frame + 16 <= 512:
                f.write(f'\tstp\tx29, x30, [sp, -{e.frame + 16}]!\n')

            elif e.frame <= 4095:
                f.write(f'\tsub\tsp, sp, #{e.frame}\n\tstp\tx29, x30, [sp, -16]!\n')

            elif e.frame <= 65535:
                f.write(f'\tmov\tx16, #{e.frame}\n\tsub\tsp, sp, x16\n\tstp\tx29, x30, [sp, -16]!\n')

            else:
                f.write(
                    f'\tmov\tx16, #{e.frame & 0xFFFF}\n'
                    f'\tmovk\tx16, #{e.frame >> 16}, lsl #16\n'
                    f'\tsub\tsp, sp, x16\n'
                    f'\tstp\tx29, x30, [sp, -16]!\n',
                )

            f.write('\tmov\tx29, sp\n')
            for kind, a, b_arg, off in rclob_plan:
                if kind == 'pair':
                    rk = KD if a >= V0 else KL
                    f.write(f'\tstp\t{rname(a, rk)}, {rname(b_arg, rk)}, [x29, #{off}]\n')
                else:
                    i = Ins(O.stored if a >= V0 else O.storel, 0, R, TMP(a), SLOT(b_arg))
                    self._emitins(i, e)

        def slot_offset(ref: Ref) -> int:
            return self._slot(ref, e)

        tramp_of_site: dict[int, int] = {}
        tramps: list[ColdTramp] = []
        cm0 = self._emit_state[Cm0Key]
        if fn.cold_sites:
            tramp_of_site, tramps = plan_coldmaps(
                self._target,
                fn,
                slot_offset,
                FPR_MASK,
                stackmap_sink=self._stackmap_sink,
            )

        jt0 = self._emit_state[Jt0Key]
        e.jt0 = jt0
        max_jid = -1
        jtables: list[tuple[str, list[Blk]]] = []
        emitted_jts: set[int] = set()
        asloc = self._target.asloc
        bb0 = self._emit_state[Id0Key]

        def _emit_blk_body(blk: Blk, *, skip_dbgloc: bool) -> None:
            paired = pair_block(blk.ins, e.fn, slot_offset, blk)
            for item in (blk.ins if paired is None else paired):
                if isinstance(item, MemPair):
                    mnem = 'stp' if item.is_store else ('ldpsw' if item.signed_word else 'ldp')
                    zname = 'wzr' if item.cls == KW else 'xzr'
                    rn1 = zname if item.r1 == XZR_REG else rname(item.r1, item.cls)
                    rn2 = zname if item.r2 == XZR_REG else rname(item.r2, item.cls)
                    bname = rname(item.base, KL)
                    mem = f'[{bname}]' if item.off == 0 else f'[{bname}, #{item.off}]'
                    f.write(f'\t{mnem}\t{rn1}, {rn2}, {mem}\n')
                elif isinstance(item, MulAcc):
                    mnem = 'msub' if item.is_sub else 'madd'
                    f.write(
                        f'\t{mnem}\t{rname(item.rd, item.cls)}, {rname(item.rn, item.cls)}, '
                        f'{rname(item.rm, item.cls)}, {rname(item.ra, item.cls)}\n',
                    )
                elif item.op == O.coldmap:
                    sidx = rsval(item.arg0)
                    site = fn.cold_sites[sidx]
                    sid = site.site_id & 0xFFFFFFFF
                    if sid <= 0xFFFF:
                        f.write(f'\tmov\tw17, #{sid}\n')
                    else:
                        f.write(f'\tmovz\tw17, #{sid & 0xFFFF}\n\tmovk\tw17, #{hex(sid >> 16)}, lsl #16\n')
                    cm_lbl = f'{self._target.asloc}cm{cm0 + tramp_of_site[sidx]}'
                    f.write(f'\t{"b" if site.is_ret else "bl"}\t{cm_lbl}\n')
                elif skip_dbgloc and item.op == O.dbgloc:
                    continue
                else:
                    self._emitins(item, e)

        def _emit_jmptab(tb: Blk) -> None:
            nonlocal max_jid
            rn = rname(self._jzreg(tb, KL, e), KL)
            f.write(f'\tbr\t{rn}\n')
            jid = tb.jmp.bit
            if jid > max_jid:
                max_jid = jid
            tgts = tb.targets or []
            jlbl = f'{asloc}jt{jt0 + jid}'
            if inline_jt:
                f.write(f'{jlbl}:\n')
                for t in tgts:
                    f.write(f'\t.word {asloc}{bb0 + self._bid(t)} - {jlbl}\n')
                return
            if jid not in emitted_jts:
                emitted_jts.add(jid)
                jtables.append((jlbl, tgts))

        def _emit_b_or_dup(dst: Blk | None) -> None:
            if dst is not None and id(dst) in dup_ids:
                _emit_blk_body(dst, skip_dbgloc=True)
                if dst.jmp.type == J.ret0:
                    self._emit_epilogue(e, omit_fp, rclob_plan)
                else:
                    _emit_jmptab(dst)
            else:
                f.write(f'\tb\t{self._target.asloc}{self._emit_state[Id0Key] + self._bid(dst)}\n')

        jt_targets: set[int] = set()
        b_jt = e.fn.start
        while b_jt is not None:
            if b_jt.targets is not None:
                for tb in b_jt.targets:
                    jt_targets.add(id(tb))
            b_jt = b_jt.link

        lbl = False
        b: Blk | None = e.fn.start
        while b is not None:
            if id(b) in dead_ids:
                b = b.link
                continue
            if lbl or b.npred > 1 or id(b) in jt_targets:
                f.write(f'{self._target.asloc}{self._emit_state[Id0Key] + b.id}:\n')
            if b.comments:
                for note in b.comments:
                    f.write(f'\t// {note}\n')
            _emit_blk_body(b, skip_dbgloc=False)

            lbl = True
            if b.ins and b.ins[-1].op == O.coldmap and fn.cold_sites[rsval(b.ins[-1].arg0)].is_ret:
                b = b.link
                continue
            jt = b.jmp.type
            if jt == J.hlt:
                f.write('\tbrk\t#1000\n')

            elif jt == J.ret0:
                self._emit_epilogue(e, omit_fp, rclob_plan)

            elif jt == J.jmp:
                if b.s1 is not b.link:
                    _emit_b_or_dup(b.s1)
                else:
                    lbl = False

            elif jt == J.jmptab:
                _emit_jmptab(b)

            else:
                n, target, other = branch_targets(b)
                dest = f'{self._target.asloc}{self._emit_state[Id0Key] + self._bid(target)}'
                if jt in JZERO:
                    mns, jk = JZERO[jt]
                    rn = rname(self._jzreg(b, jk, e), jk)
                    f.write(f'\t{mns[n]}\t{rn}, {dest}\n')

                elif jt in JTBIT:
                    mns, bccs = JTBIT[jt]
                    bit_idx = b.jmp.bit
                    jk = KW if bit_idx < 32 else KL
                    rn = rname(self._jzreg(b, jk, e), jk)
                    if self._tbz_in_range(tb_off, b, target):
                        f.write(f'\t{mns[n]}\t{rn}, #{bit_idx}, {dest}\n')
                    else:
                        f.write(f'\ttst\t{rn}, #{1 << bit_idx}\n\tb{bccs[n]}\t{dest}\n')

                else:
                    c = jt - JJF
                    if c < 0 or c > NCMP:
                        die(f'unhandled jump {jt}')
                    f.write(f'\tb{CTOA[c][n]}\t{dest}\n')

                if other is not b.link:
                    _emit_b_or_dup(other)
                else:
                    lbl = False

            b = b.link

        if tramps:
            for tr in tramps:
                self._emit_cold_tramp(tr, f'{self._target.asloc}cm{cm0 + tr.tid}', e, omit_fp, rclob_plan)
            self._emit_state[Cm0Key] = cm0 + len(tramps)

        self._emit_state[Id0Key] += e.fn.nblk
        if e.pool_order:
            lit0 = self._emit_state[Lit0Key]
            f.write('\t.balign 8\n')
            for pid, val in enumerate(e.pool_order):
                f.write(f'{asloc}lit{lit0 + pid}:\n\t.quad {val}\n')
            self._emit_state[Lit0Key] = lit0 + len(e.pool_order)

        if jtables:
            f.write('\t.balign 4\n')
            for jlbl, tgts in jtables:
                f.write(f'{jlbl}:\n')
                for tb in tgts:
                    f.write(f'\t.word {asloc}{bb0 + self._bid(tb)} - {jlbl}\n')
        if max_jid >= 0:
            self._emit_state[Jt0Key] = jt0 + max_jid + 1

        if not self._target.apple:
            elf_emitfnfin(fn.name, out)


def arm64_emitfn(
        fn: Fn,
        target: Target,
        strings: StringTable,
        emit_state: EmitState,
        out: ta.TextIO,
        options: CompileOptions = DEFAULT_OPTIONS,
        stackmap_sink: StackMapSink | None = None,
) -> None:
    _Arm64Emitfn(
        target,
        strings,
        emit_state,
        options=options,
        stackmap_sink=stackmap_sink,
    ).arm64_emitfn(fn, out)
