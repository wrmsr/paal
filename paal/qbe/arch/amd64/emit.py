"""
amd64 text assembly emission - the translation of qbe's ``amd64/emit.c``.

Composes `Amd64EmitBase` (`amd64/emitbase.py`) to render instructions, frame layouts, and prologue/epilogue for SysV
and Win64 variants as AT&T assembly text.
"""
import typing as ta

from ...emit.text import ColdTramp
from ...emit.text import branch_targets
from ...emit.text import elf_emitfnfin
from ...emit.text import emitdbgloc
from ...emit.text import emitfnlnk
from ...emit.text import plan_coldmaps
from ...emit.text import plan_tail_duplication
from ...emit.text import stashbits
from ...ir.bits import bit
from ...ir.check import check
from ...ir.check import die
from ...ir.check import nn
from ...ir.emitstate import EmitKey
from ...ir.emitstate import EmitState
from ...ir.ops import JJF
from ...ir.ops import J
from ...ir.ops import O
from ...ir.ops import is_vabs
from ...ir.ops import is_vload
from ...ir.ops import is_vred
from ...ir.ops import is_vstore
from ...ir.options import DEFAULT_OPTIONS
from ...ir.options import CompileOptions
from ...ir.options import StackMapSink
from ...ir.strings import StringTable
from ...ir.types import CADDR
from ...ir.types import CBITS
from ...ir.types import CUNDEF
from ...ir.types import NCMP
from ...ir.types import NCMPI
from ...ir.types import RCON
from ...ir.types import RMEM
from ...ir.types import RSLOT
from ...ir.types import RTMP
from ...ir.types import SEXT
from ...ir.types import SEXTTHR
from ...ir.types import SGLO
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
from ...ir.types import ref_val
from ...ir.types import req
from ...ir.types import rsval
from ...ir.types import rtype
from ...ir.util import add_con
from .emitbase import _VNONCOMM_OPS
from .emitbase import CTOA
from .emitbase import FPR_MASK
from .emitbase import NEGMASK
from .emitbase import RNAME
from .emitbase import SBYTE
from .emitbase import SLONG
from .emitbase import SSHORT
from .emitbase import SWORD
from .emitbase import SXMM
from .emitbase import SYMM
from .emitbase import Amd64EmitBase
from .emitbase import Amd64EmitEnv
from .emitbase import Cm0Key
from .emitbase import Jt0Key
from .emitbase import SysvId0Key
from .emitbase import nn_id
from .lea import lea_adds
from .sysv import AMD64_SYSV_RCLOB
from .sysv import AMD64_SYSV_RSAVE
from .types import RBP
from .types import RSP
from .types import XMM0
from .types import XMM15


##


class _Amd64TextEmitBase(Amd64EmitBase):
    def _emitcon(self, con: Con, e: Amd64EmitEnv) -> None:
        f = nn(e.f)
        if con.type == CADDR:
            l = self._strings.str_(con.sym.id)
            p = '' if l.startswith('"') else self._target.assym
            if con.sym.type == STHR:
                check(not self._target.apple)
                f.write(f'%fs:{p}{l}@tpoff')
            else:
                check((con.sym.type & ~SEXT) == SGLO)
                f.write(f'{p}{l}')

            if con.bits:
                f.write(f'{con.bits:+}')

        elif con.type == CBITS:
            f.write(str(con.bits))

        else:
            die('unreachable')

    def _regtoa(self, reg: int, sz: int) -> str:
        check(reg <= XMM15)
        if reg >= XMM0:
            return f'ymm{reg - XMM0}' if sz == SYMM else f'xmm{reg - XMM0}'
        return RNAME[reg][sz]

    def _emitf(self, s: str, i: Ins, e: Amd64EmitEnv) -> None:  # noqa: C901
        f = nn(e.f)
        clstoa = ('l', 'q', 'ss', 'sd')
        if s[0] == '+' and req(i.arg1, i.to):
            i = Ins(i.op, i.cls, i.to, i.arg1, i.arg0)

        if s[0] in ('+', '-'):
            check(
                not req(i.arg1, i.to) or req(i.arg0, i.to),
                'cannot convert to 2-address',
            )
            self._emitcopy(i.to, i.arg0, i.cls, e)
            s = s[1:]

        f.write('\t')
        pc = 0
        while True:
            # copy literal chars up to '%'
            while pc < len(s) and s[pc] != '%':
                f.write(s[pc])
                pc += 1

            if pc >= len(s):
                f.write('\n')
                return

            pc += 1  # skip '%'
            c = s[pc]
            pc += 1
            if c == '%':
                f.write('%')
                continue

            if c == 'k':
                f.write(clstoa[i.cls])
                continue

            if c in ('0', '1', '='):
                sz = SLONG if kwide(i.cls) else SWORD
                pc -= 1

            elif c in ('D', 'S', 'X'):
                sz = SXMM

            elif c == 'Y':
                sz = SYMM

            elif c == 'L':
                sz = SLONG

            elif c == 'W':
                sz = SWORD

            elif c == 'H':
                sz = SSHORT

            elif c == 'B':
                sz = SBYTE

            elif c == 'M':
                c = s[pc]
                pc += 1
                ref = self._getarg(c, i)
                rt = rtype(ref)
                if rt == RMEM:
                    self._emit_mem(ref, e)

                elif rt == RSLOT:
                    f.write(f'{self._slot(ref, e)}(%{self._regtoa(e.fp, SLONG)})')

                elif rt == RCON:
                    off = e.fn.con[ref_val(ref)]
                    self._emitcon(off, e)
                    if off.type == CADDR and off.sym.type != STHR:
                        f.write('(%rip)')

                elif rt == RTMP:
                    check(is_reg(ref))
                    f.write(f'(%{self._regtoa(ref_val(ref), SLONG)})')

                else:
                    die('unreachable')

                continue

            else:
                die(f'invalid format specifier %{c}')

            # Ref:
            c = s[pc]
            pc += 1
            ref = self._getarg(c, i)
            rt = rtype(ref)
            if rt == RTMP:
                check(is_reg(ref))
                f.write(f'%{self._regtoa(ref_val(ref), sz)}')

            elif rt == RSLOT:
                f.write(f'{self._slot(ref, e)}(%{self._regtoa(e.fp, SLONG)})')

            elif rt == RMEM:
                self._emit_mem(ref, e)

            elif rt == RCON:
                f.write('$')
                self._emitcon(e.fn.con[ref_val(ref)], e)

            else:
                die('unreachable')

    def _emit_mem(self, ref: Ref, e: Amd64EmitEnv) -> None:
        f = nn(e.f)
        m = e.fn.mem[ref_val(ref)]
        if rtype(m.base) == RSLOT:
            off = Con(type=CBITS, bits=self._slot(m.base, e))
            add_con(m.offset, off, 1)
            m.base = TMP(e.fp)

        if m.offset.type != CUNDEF:
            self._emitcon(m.offset, e)
        f.write('(')
        if not req(m.base, R):
            f.write(f'%{self._regtoa(ref_val(m.base), SLONG)}')

        elif m.offset.type == CADDR:
            f.write('%rip')

        if not req(m.index, R):
            f.write(f', %{self._regtoa(ref_val(m.index), SLONG)}, {m.scale}')
        f.write(')')

    def _emit_neg_mask(self, i: Ins, e: Amd64EmitEnv) -> None:
        nn(e.f).write(
            f'\txorp{"xxsd"[i.cls]} '
            f'{self._target.asloc}fp{stashbits(self._emit_state, NEGMASK[i.cls], 16)}(%rip), '
            f'%{self._regtoa(ref_val(i.to), SLONG)}\n',
        )

    def _emit_symbol_addr(self, i: Ins, e: Amd64EmitEnv) -> None:
        f = nn(e.f)
        con = e.fn.con[ref_val(i.arg0)]
        check(is_reg(i.to) and con.type == CADDR)
        sym = self._strings.str_(con.sym.id)
        if self._target.apple and (con.sym.type & STHR):
            p = '' if sym.startswith('"') else self._target.assym
            f.write(f'\tmovq {p}{sym}@tlvp(%rip), %{self._regtoa(ref_val(i.to), SLONG)}\n')
            return

        if self._target.windows and con.sym.type != SGLO:
            die('extern/thread unsupported on amd64_win')

        if con.sym.type == STHR:
            # derive the symbol address from the TCB address at offset 0 of %fs
            self._emitf('movq %%fs:0, %L=', i, e)
            p = '' if sym.startswith('"') else self._target.assym
            f.write(f'\tleaq {p}{sym}@tpoff')
            if con.bits:
                f.write(f'{con.bits:+}')
            f.write(f'(%{self._regtoa(ref_val(i.to), SLONG)}), %{self._regtoa(ref_val(i.to), SLONG)}\n')
            return

        if con.sym.type == SEXTTHR:
            # initial-exec TLS: load offset from GOT, add to thread-base register
            check(not con.bits)
            self._emitf('movq %%fs:0, %L=', i, e)
            p = '' if sym.startswith('"') else self._target.assym
            f.write(f'\taddq {p}{sym}@gottpoff(%rip), %{self._regtoa(ref_val(i.to), SLONG)}\n')
            return

        if con.sym.type == SEXT:
            # load address from the GOT
            check(not con.bits)
            p = '' if sym.startswith('"') else self._target.assym
            f.write(f'\tmovq {p}{sym}@gotpcrel(%rip), %{self._regtoa(ref_val(i.to), SLONG)}\n')
            return

        self._emit_table(i, e)

    def _emit_call_con(self, i: Ins, e: Amd64EmitEnv) -> None:
        f = nn(e.f)
        con = e.fn.con[ref_val(i.arg0)]
        f.write('\tcallq ')
        self._emitcon(con, e)
        if con.type == CADDR and (con.sym.type & SEXT) and not self._target.apple:
            f.write('@plt')
        f.write('\n')

    def _emit_dbgloc(self, i: Ins, e: Amd64EmitEnv) -> None:
        emitdbgloc(self._emit_state, ref_val(i.arg0), ref_val(i.arg1), nn(e.f))

    def _emit_retaddr(self, i: Ins, e: Amd64EmitEnv) -> None:
        check(e.fp == RBP and is_reg(i.to))
        nn(e.f).write(f'\tmovq 8(%rbp), %{RNAME[ref_val(i.to)][SLONG]}\n')

    def _emit_readtp(self, i: Ins, e: Amd64EmitEnv) -> None:
        check(is_reg(i.to))
        seg = 'gs' if self._target.apple else 'fs'
        nn(e.f).write(f'\tmovq %{seg}:0, %{RNAME[ref_val(i.to)][SLONG]}\n')

    def _emit_jtaddr(self, i: Ins, e: Amd64EmitEnv) -> None:
        check(is_reg(i.to))
        jlbl = f'{self._target.asloc}jt{e.jt0 + rsval(i.arg0)}'
        nn(e.f).write(f'\tleaq {jlbl}(%rip), %{self._regtoa(ref_val(i.to), SLONG)}\n')


class _Amd64SysvEmitfn(_Amd64TextEmitBase):
    def _emit_epilogue(self, e: Amd64EmitEnv) -> None:
        f = nn(e.f)
        fn = e.fn
        if fn.dynalloc:
            f.write(f'\tmovq %rbp, %rsp\n\tsubq ${e.fsz + e.nclob * 8}, %rsp\n')

        for r in reversed(AMD64_SYSV_RCLOB):
            if fn.reg & bit(r):
                itmp = Ins(0, 0, R, TMP(r), R)
                self._emitf('popq %L0', itmp, e)

        if e.fp == RBP:
            f.write('\tleave\n')

        elif e.fsz:
            f.write(f'\taddq ${e.fsz}, %rsp\n')

        if e.uses_avx2:
            f.write('\tvzeroupper\n')

        f.write('\tret\n')

    def _emit_cold_tramp(self, tr: ColdTramp, cm_lbl: str, e: Amd64EmitEnv) -> None:
        f = nn(e.f)
        fn = e.fn
        check(e.fp == RBP)
        save_sz = (272 if tr.uses_fpr else 144) if tr.is_ret else (280 if tr.uses_fpr else 152)
        f.write(f'{cm_lbl}:\n')
        f.write(f'\tsubq ${save_sz}, %rsp\n')
        if e.uses_avx2:
            f.write('\tvzeroupper\n')
        mask = tr.live_regs
        sparse = tr.sparse_regs
        for r in range(1, 16):
            if not sparse or (mask & (1 << r)):
                f.write(f'\tmovq %{RNAME[r][0]}, {8 * r}(%rsp)\n')
        if tr.uses_fpr:
            for x in range(15):
                if not sparse or (mask & (1 << (XMM0 + x))):
                    f.write(f'\tmovsd %xmm{x}, {8 * (XMM0 + x)}(%rsp)\n')

        c_ctx = fn.con[ref_val(tr.ctx)]
        if tr.ctx_indirect:
            check(c_ctx.type == CADDR)
            f.write('\tmovq ')
            self._emitcon(c_ctx, e)
            f.write('(%rip), %rdi\n')
        elif c_ctx.type == CADDR:
            if c_ctx.sym.type == SEXT:
                check(not c_ctx.bits)
                sym = self._strings.str_(c_ctx.sym.id)
                p = '' if sym.startswith('"') else self._target.assym
                f.write(f'\tmovq {p}{sym}@gotpcrel(%rip), %rdi\n')
            else:
                f.write('\tleaq ')
                self._emitcon(c_ctx, e)
                f.write('(%rip), %rdi\n')
        else:
            check(c_ctx.type == CBITS)
            if 0 <= c_ctx.bits <= 0xFFFFFFFF:
                f.write(f'\tmovl ${c_ctx.bits}, %edi\n')
            else:
                f.write(f'\tmovq ${c_ctx.bits}, %rdi\n')

        f.write('\tmovq %rbp, %rsi\n')
        f.write('\tmovq %rsp, %rdx\n')
        f.write(f'\tmovl {save_sz - 8}(%rsp), %ecx\n')

        c_h = fn.con[ref_val(tr.handler)]
        if tr.handler_indirect:
            check(c_h.type == CADDR)
            f.write('\tcallq *')
            self._emitcon(c_h, e)
            f.write('(%rip)\n')
        elif c_h.type == CADDR:
            f.write('\tcallq ')
            self._emitcon(c_h, e)
            if (c_h.sym.type & SEXT) and not self._target.apple:
                f.write('@plt')
            f.write('\n')
        else:
            check(c_h.type == CBITS)
            if 0 <= c_h.bits <= 0xFFFFFFFF:
                f.write(f'\tmovl ${c_h.bits}, %eax\n')
            else:
                f.write(f'\tmovq ${c_h.bits}, %rax\n')
            f.write('\tcallq *%rax\n')

        if tr.is_ret:
            if not fn.dynalloc:
                f.write(f'\taddq ${save_sz}, %rsp\n')
            self._emit_epilogue(e)
        else:
            f.write(f'\taddq ${save_sz}, %rsp\n\tret\n')

    def amd64_sysv_emitfn(self, fn: Fn, f: ta.TextIO) -> None:
        e = Amd64EmitEnv(fn, f)
        e.uses_avx2 = self._fn_uses_avx2(fn)
        emitfnlnk(self._target, fn.name, fn.lnk, f)
        f.write('\tendbr64\n')
        if not fn.leaf or fn.vararg or fn.dynalloc or self._options.no_omit_fp:
            e.fp = RBP
            f.write('\tpushq %rbp\n\tmovq %rsp, %rbp\n')
        else:
            e.fp = RSP

        self._sysv_framesz(e)
        if e.fsz:
            f.write(f'\tsubq ${e.fsz}, %rsp\n')

        if fn.vararg:
            o = -176
            for r in AMD64_SYSV_RSAVE[:6]:
                f.write(f'\tmovq %{RNAME[r][0]}, {o}(%rbp)\n')
                o += 8

            for n in range(8):
                f.write(f'\tmovaps %xmm{n}, {o}(%rbp)\n')
                o += 16

        for r in AMD64_SYSV_RCLOB:
            if fn.reg & bit(r):
                itmp = Ins(0, 0, R, TMP(r), R)
                self._emitf('pushq %L0', itmp, e)
                e.nclob += 1

        tramp_of_site: dict[int, int] = {}
        tramps: list[ColdTramp] = []
        cm0 = self._emit_state[Cm0Key]
        jt0 = self._emit_state[Jt0Key]
        e.jt0 = jt0
        jtables: list[tuple[int, list[Blk]]] = []
        emitted_jts: set[int] = set()
        if fn.cold_sites:
            tramp_of_site, tramps = plan_coldmaps(
                self._target,
                fn,
                lambda ref: self._slot(ref, e),
                FPR_MASK,
                stackmap_sink=self._stackmap_sink,
            )

        dup_ids, dead_ids = plan_tail_duplication(
            fn,
            allow_ret=(not fn.dynalloc and e.nclob <= 2),
            allow_jmptab=True,
        )

        def _emit_jmptab_term(tb: Blk) -> None:
            jid = tb.jmp.bit
            if jid not in emitted_jts:
                emitted_jts.add(jid)
                jtables.append((jid, tb.targets or []))
            ja = tb.jmp.arg
            if is_reg(ja):
                f.write(f'\tjmpq *%{self._regtoa(ref_val(ja), SLONG)}\n')
            elif rtype(ja) == RSLOT:
                f.write(f'\tjmpq *{self._slot(ja, e)}(%{self._regtoa(e.fp, SLONG)})\n')
            else:
                die(f'invalid jmptab target {ja}')

        def _emit_jmp_or_dup(dst: Blk | None) -> None:
            if dst is not None and id(dst) in dup_ids:
                for di in dst.ins:
                    if di.op != O.dbgloc:
                        self._emitins(di, e)
                if dst.jmp.type == J.ret0:
                    self._emit_epilogue(e)
                else:
                    _emit_jmptab_term(dst)
            else:
                f.write(f'\tjmp {self._target.asloc}bb{self._emit_state[SysvId0Key] + nn_id(dst)}\n')

        jt_targets: set[int] = set()
        b_jt = fn.start
        while b_jt is not None:
            if b_jt.targets is not None:
                for tb in b_jt.targets:
                    jt_targets.add(id(tb))
            b_jt = b_jt.link

        lbl = False
        b: Blk | None = fn.start
        while b is not None:
            if id(b) in dead_ids:
                b = b.link
                continue
            if lbl or b.npred > 1 or id(b) in jt_targets:
                if any(pb.id >= b.id for pb in b.pred):
                    f.write('.p2align 4\n')
                f.write(f'{self._target.asloc}bb{self._emit_state[SysvId0Key] + b.id}:\n')

            if b.comments:
                for note in b.comments:
                    f.write(f'\t# {note}\n')
            for i in b.ins:
                if i.op == O.coldmap:
                    sidx = rsval(i.arg0)
                    site = fn.cold_sites[sidx]
                    cm_lbl = f'{self._target.asloc}cm{cm0 + tramp_of_site[sidx]}'
                    if site.is_ret:
                        f.write(f'\tmovl ${site.site_id}, -8(%rsp)\n\tjmp {cm_lbl}\n')
                    else:
                        f.write(f'\tmovl ${site.site_id}, -16(%rsp)\n\tcallq {cm_lbl}\n')
                else:
                    self._emitins(i, e)
            lbl = True
            if b.ins and b.ins[-1].op == O.coldmap and fn.cold_sites[rsval(b.ins[-1].arg0)].is_ret:
                b = b.link
                continue
            jt = b.jmp.type
            if jt == J.hlt:
                f.write('\tud2\n')

            elif jt == J.ret0:
                self._emit_epilogue(e)

            elif jt == J.jmp:
                if b.s1 is not b.link:
                    _emit_jmp_or_dup(b.s1)
                else:
                    lbl = False

            elif jt == J.jmptab:
                _emit_jmptab_term(b)

            else:
                c = jt - JJF
                if 0 <= c <= NCMP:
                    n, target, other = branch_targets(b)
                    bb_id = self._emit_state[SysvId0Key] + nn_id(target)
                    f.write(f'\tj{CTOA[c][n]} {self._target.asloc}bb{bb_id}\n')

                    # Jmp:
                    if other is not b.link:
                        _emit_jmp_or_dup(other)
                    else:
                        lbl = False
                else:
                    die(f'unhandled jump {jt}')

            b = b.link

        if tramps:
            for tr in tramps:
                self._emit_cold_tramp(tr, f'{self._target.asloc}cm{cm0 + tr.tid}', e)
            self._emit_state[Cm0Key] = cm0 + len(tramps)

        if jtables:
            f.write('.p2align 2\n')
            bb0 = self._emit_state[SysvId0Key]
            asloc = self._target.asloc
            for jid, tgts in jtables:
                jlbl = f'{asloc}jt{jt0 + jid}'
                f.write(f'{jlbl}:\n')
                for tb in tgts:
                    f.write(f'\t.long {asloc}bb{bb0 + nn_id(tb)} - {jlbl}\n')
            self._emit_state[Jt0Key] = jt0 + max(jid for jid, _ in jtables) + 1

        self._emit_state[SysvId0Key] += fn.nblk
        if not self._target.apple:
            elf_emitfnfin(fn.name, f)


def amd64_sysv_emitfn(
        fn: Fn,
        target: Target,
        strings: StringTable,
        emit_state: EmitState,
        f: ta.TextIO,
        options: CompileOptions = DEFAULT_OPTIONS,
        stackmap_sink: StackMapSink | None = None,
) -> None:
    lea_adds(fn)
    _Amd64SysvEmitfn(
        target,
        strings,
        emit_state,
        options=options,
        stackmap_sink=stackmap_sink,
    ).amd64_sysv_emitfn(fn, f)


class _Amd64WinabiEmitfn(_Amd64TextEmitBase):
    class _winabi_id0(EmitKey[int]):  # noqa
        _default = 0

    def _winabi_framesz(self, e: Amd64EmitEnv) -> None:
        from .winabi import AMD64_WINABI_RCLOB

        # specific to NAlign == 3
        o = 0
        if not e.fn.leaf:
            for rc in AMD64_WINABI_RCLOB:
                o ^= e.fn.reg >> rc
            o &= 1

        f = e.fn.slot
        f = (f + 3) & -4
        if f > 0 and e.fp == RSP and e.fn.salign == 4:
            f += 2
        e.fsz = 4 * f + 8 * o

    def _winabi_uses_xmm15(self, fn: Fn, textonly: bool) -> bool:
        avx2 = self._target.avx2
        b: Blk | None = fn.start
        while b is not None:
            for i in b.ins:
                op = i.op
                if op == O.div and req(i.to, i.arg1):
                    return True
                if not avx2 and op in _VNONCOMM_OPS and req(i.to, i.arg1) and not req(i.arg0, i.to):
                    return True
                if (
                        is_vred(op) or
                        (O.vnegl <= op <= O.vnegs) or
                        is_vabs(op) or
                        (is_vload(op) and op != O.vload) or
                        (is_vstore(op) and op != O.vstore) or
                        op in (O.vswtofd, O.vdtosiw)
                ):
                    return True
                if op == O.sub and textonly and kbase(i.cls) == 1 and req(i.to, i.arg1) and not req(i.arg0, i.to):
                    return True
                if op == O.neg and textonly and kbase(i.cls) == 1:
                    return True
                if op == O.copy and rtype(i.to) == RSLOT and rtype(i.arg0) in (RSLOT, RMEM):
                    return True
                if op == O.swap and kbase(i.cls) == 1:
                    return True
            b = b.link
        return False

    def amd64_winabi_emitfn(self, fn: Fn, f: ta.TextIO) -> None:
        from .winabi import AMD64_WINABI_FCLOB
        from .winabi import AMD64_WINABI_RCLOB

        e = Amd64EmitEnv(fn, f)
        e.uses_avx2 = self._fn_uses_avx2(fn)
        emitfnlnk(self._target, fn.name, fn.lnk, f)
        f.write('\tendbr64\n')
        if fn.vararg:
            f.write('\tmovq %rcx, 0x8(%rsp)\n')
            f.write('\tmovq %rdx, 0x10(%rsp)\n')
            f.write('\tmovq %r8, 0x18(%rsp)\n')
            f.write('\tmovq %r9, 0x20(%rsp)\n')

        if not fn.leaf or fn.vararg or fn.dynalloc or self._options.no_omit_fp:
            e.fp = RBP
            f.write('\tpushq %rbp\n\tmovq %rsp, %rbp\n')
        else:
            e.fp = RSP

        self._winabi_framesz(e)
        if e.fsz:
            f.write(f'\tsubq ${e.fsz}, %rsp\n')

        for r in AMD64_WINABI_RCLOB:
            if fn.reg & bit(r):
                itmp = Ins(0, 0, R, TMP(r), R)
                self._emitf('pushq %L0', itmp, e)
                e.nclob += 1

        saved_xmms = [r for r in AMD64_WINABI_FCLOB if fn.reg & bit(r)]
        if self._winabi_uses_xmm15(fn, self._options.textonly):
            saved_xmms.append(XMM15)
        if saved_xmms:
            xbytes = len(saved_xmms) * 16
            f.write(f'\tsubq ${xbytes}, %rsp\n')
            for j, xr in enumerate(saved_xmms):
                off = f'{j * 16}' if j else ''
                f.write(f'\tmovups %xmm{xr - XMM0}, {off}(%rsp)\n')
            e.nclob += len(saved_xmms) * 2

        jt_targets: set[int] = set()
        b_jt = fn.start
        while b_jt is not None:
            if b_jt.targets is not None:
                for tb in b_jt.targets:
                    jt_targets.add(id(tb))
            b_jt = b_jt.link

        lbl = False
        b: Blk | None = fn.start
        while b is not None:
            if lbl or b.npred > 1 or id(b) in jt_targets:
                f.write(f'{self._target.asloc}bb{self._emit_state[self._winabi_id0] + b.id}:\n')
            if b.comments:
                for note in b.comments:
                    f.write(f'\t# {note}\n')
            for i in b.ins:
                self._emitins(i, e)
            lbl = True
            jt = b.jmp.type
            if jt == J.hlt:
                f.write('\tud2\n')

            elif jt == J.ret0:
                if fn.dynalloc:
                    f.write(f'\tmovq %rbp, %rsp\n\tsubq ${e.fsz + e.nclob * 8}, %rsp\n')

                if e.uses_avx2:
                    f.write('\tvzeroupper\n')

                if saved_xmms:
                    xbytes = len(saved_xmms) * 16
                    for j, xr in enumerate(saved_xmms):
                        off = f'{j * 16}' if j else ''
                        f.write(f'\tmovups {off}(%rsp), %xmm{xr - XMM0}\n')
                    f.write(f'\taddq ${xbytes}, %rsp\n')

                for r in reversed(AMD64_WINABI_RCLOB):
                    if fn.reg & bit(r):
                        itmp = Ins(0, 0, R, TMP(r), R)
                        self._emitf('popq %L0', itmp, e)

                if e.fp == RBP:
                    f.write('\tleave\n')

                elif e.fsz:
                    f.write(f'\taddq ${e.fsz}, %rsp\n')

                f.write('\tret\n')

            elif jt == J.jmp:
                if b.s1 is not b.link:
                    f.write(f'\tjmp {self._target.asloc}bb{self._emit_state[self._winabi_id0] + nn_id(b.s1)}\n')
                else:
                    lbl = False

            else:
                c = jt - JJF
                if 0 <= c <= NCMP:
                    n, target, other = branch_targets(b, can_invert=c < NCMPI)
                    bb_id = self._emit_state[self._winabi_id0] + nn_id(target)
                    f.write(f'\tj{CTOA[c][n]} {self._target.asloc}bb{bb_id}\n')
                    if other is not b.link:
                        f.write(f'\tjmp {self._target.asloc}bb{self._emit_state[self._winabi_id0] + nn_id(other)}\n')
                    else:
                        lbl = False
                else:
                    die(f'unhandled jump {jt}')

            b = b.link

        self._emit_state[self._winabi_id0] += fn.nblk


def amd64_winabi_emitfn(
        fn: Fn,
        target: Target,
        strings: StringTable,
        emit_state: EmitState,
        f: ta.TextIO,
        options: CompileOptions = DEFAULT_OPTIONS,
        stackmap_sink: StackMapSink | None = None,
) -> None:
    lea_adds(fn)
    _Amd64WinabiEmitfn(
        target,
        strings,
        emit_state,
        options=options,
        stackmap_sink=stackmap_sink,
    ).amd64_winabi_emitfn(fn, f)
