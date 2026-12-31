"""
Common assembly emission helpers - the translation of qbe's ``emit.c``.

Linkage directives, the streaming data emitter (a small state machine over Dat fragments that turns trailing zero runs
into .bss/.comm/.fill), the float-constant stash flushed by the per-format emitfin variants, and dwarf .file/.loc
directives.
"""
import typing as ta

from ...utils import dataclasses as dc
from ..ir.bits import MASK64
from ..ir.check import check
from ..ir.check import die
from ..ir.check import err
from ..ir.emitstate import EmitKey
from ..ir.emitstate import EmitState
from ..ir.ops import J
from ..ir.ops import O
from ..ir.options import StackMapSink
from ..ir.strings import StringTable
from ..ir.types import CADDR
from ..ir.types import CBITS
from ..ir.types import CUNDEF
from ..ir.types import DB
from ..ir.types import DEND
from ..ir.types import DH
from ..ir.types import DL
from ..ir.types import DSTART
from ..ir.types import DW
from ..ir.types import DZ
from ..ir.types import KL
from ..ir.types import RCON
from ..ir.types import RSLOT
from ..ir.types import RTMP
from ..ir.types import Blk
from ..ir.types import Dat
from ..ir.types import Fn
from ..ir.types import Lnk
from ..ir.types import Ref
from ..ir.types import Target
from ..ir.types import bits_to_f32
from ..ir.types import bits_to_f64
from ..ir.types import is_reg
from ..ir.types import ref_type
from ..ir.types import ref_val
from ..ir.types import rsval
from ..lite.types import LOC_CONST
from ..lite.types import LOC_REG
from ..lite.types import LOC_SLOT
from ..lite.types import LOC_SLOT_ADDR
from ..lite.types import LOC_UNDEF
from ..lite.types import StackMapLoc


##


def _coldness(b: Blk) -> int:
    if b.name.endswith('.cold'):
        return 2
    if b.name.endswith('.unlikely'):
        return 1
    return 0


def branch_targets(b: Blk, *, can_invert: bool = True) -> tuple[int, Blk | None, Blk | None]:
    """
    Return the condition index (0 for true, 1 for false), branch target and other successor.

    Prefer to fall through to the next block. When neither successor is the fallthrough block, prefer the hotter
    successor (higher loop weight, or lower coldness: normal > `.unlikely` > `.cold`) for the conditional branch so
    the hot edge executes a single branch instead of falling through to an unconditional jump. Keep the original edges
    intact so a second emission tests the same condition.
    """

    if b.link is b.s2 or not can_invert:
        return 0, b.s1, b.s2

    if b.link is b.s1:
        return 1, b.s2, b.s1

    if b.s1 is not None and b.s2 is not None:
        if b.s1.loop > b.s2.loop:
            return 0, b.s1, b.s2

        if b.s1.loop == b.s2.loop and _coldness(b.s2) > _coldness(b.s1):
            return 0, b.s1, b.s2

    return 1, b.s2, b.s1


_NO_TAIL_DUP_OPS: frozenset[int] = frozenset((
    O.call,
    O.coldmap,
    O.vastart,
    O.vaarg,
    O.fence,
    O.blit0,
    O.blit1,
    O.alloc4,
    O.alloc8,
    O.alloc16,
    O.ldarl,
    O.stlrl,
    O.stlrb,
    O.casb,
    O.ldarb,
    O.ldarh,
    O.ldarw,
    O.stlrh,
    O.stlrw,
    O.xchgb,
    O.xchgh,
    O.xchgw,
    O.xchgl,
    O.xaddb,
    O.xaddh,
    O.xaddw,
    O.xaddl,
    O.cmpxchgb,
    O.cmpxchgh,
    O.cmpxchgw,
    O.cmpxchgl,
    O.xcasb,
    O.xxchgb,
    O.xxchgh,
    O.xxchgw,
    O.xxchgl,
    O.xxaddb,
    O.xxaddh,
    O.xxaddw,
    O.xxaddl,
    O.xcmpxchgb,
    O.xcmpxchgh,
    O.xcmpxchgw,
    O.xcmpxchgl,
))


def _is_coldmap_ret(b: Blk, fn: Fn) -> bool:
    return bool(b.ins and b.ins[-1].op == O.coldmap and fn.cold_sites[rsval(b.ins[-1].arg0)].is_ret)


def plan_tail_duplication(
        fn: Fn,
        *,
        allow_ret: bool,
        allow_jmptab: bool,
        max_ret_ins: int = 3,
        max_jmptab_ins: int = 12,
) -> tuple[set[int], set[int]]:
    """
    Plan emit-time tail duplication of tiny `ret0` and `jmptab` blocks at unconditional `jmp` sites.

    Returns `(dup_ids, dead_ids)` of `id(Blk)`:
    - Any unconditional non-fallthrough jump (`J.jmp` or a conditional branch's `other` edge) targeting `t` with
      `id(t) in dup_ids` emits `t`'s body and terminator inline instead of branching to `t`.
    - Any block in `dead_ids` has zero remaining live non-inlined entries and can be omitted completely.
    """

    dup_ids: set[int] = set()
    jt_targets: set[int] = set()

    b = fn.start
    while b is not None:
        if b.targets is not None:
            for tb in b.targets:
                jt_targets.add(id(tb))

        if not _is_coldmap_ret(b, fn):
            jt = b.jmp.type
            if (jt == J.ret0 and allow_ret) or (jt == J.jmptab and allow_jmptab):
                limit = max_ret_ins if jt == J.ret0 else max_jmptab_ins
                ok = True
                nins = 0
                for i in b.ins:
                    op = i.op
                    if op in (O.nop, O.dbgloc):
                        continue
                    if op in _NO_TAIL_DUP_OPS:
                        ok = False
                        break
                    nins += 1
                    if nins > limit:
                        ok = False
                        break
                if ok:
                    dup_ids.add(id(b))
        b = b.link

    if not dup_ids:
        return dup_ids, set()

    live_refs: set[int] = set(jt_targets)
    if fn.start is not None:
        live_refs.add(id(fn.start))

    b = fn.start
    while b is not None:
        if _is_coldmap_ret(b, fn):
            b = b.link
            continue
        jt = b.jmp.type
        if jt == J.jmp:
            s1 = b.s1
            if s1 is not None and (s1 is b.link or id(s1) not in dup_ids):
                live_refs.add(id(s1))
        elif jt not in (J.ret0, J.hlt, J.jmptab):
            _, target, other = branch_targets(b)
            if target is not None:
                live_refs.add(id(target))
            if other is not None and (other is b.link or id(other) not in dup_ids):
                live_refs.add(id(other))
        b = b.link

    dead_ids = dup_ids - live_refs
    return dup_ids, dead_ids


_SEC_TEXT = 0
_SEC_DATA = 1
_SEC_BSS = 2

_SECS: ta.Sequence[ta.Sequence[str]] = (
    ('.text', '.data', '.bss'),
    ('.abort "unreachable"', '.section .tdata,"awT"', '.section .tbss,"awT"'),
)


def emitlnk(target: Target, n: str, l: Lnk, s: int, f: ta.TextIO) -> None:
    pfx = '' if n.startswith('"') else target.assym
    sfx = ''
    if target.apple and l.thread:
        l.sec = '__DATA'
        l.secf = '__thread_data,thread_local_regular'
        sfx = '$tlv$init'
        f.write('.section __DATA,__thread_vars,thread_local_variables\n')
        f.write(f'{pfx}{n}:\n')
        f.write(f'\t.quad __tlv_bootstrap\n\t.quad 0\n\t.quad {pfx}{n}{sfx}\n\n')

    if l.sec is not None:
        f.write(f'.section {l.sec}')
        if l.secf is not None:
            f.write(f',{l.secf}')
    else:
        f.write(_SECS[1 if l.thread else 0][s])

    f.write('\n')
    if l.align:
        f.write(f'.balign {l.align}\n')
    if l.export:
        f.write(f'.globl {pfx}{n}\n')
    f.write(f'{pfx}{n}{sfx}:\n')


def emitfnlnk(target: Target, n: str, l: Lnk, f: ta.TextIO) -> None:
    emitlnk(target, n, l, _SEC_TEXT, f)


# (decl, mask) per Dat type
_DAT_DI: ta.Mapping[int, tuple[str, int]] = frozendict({
    DB: ('\t.byte', 0xFF),
    DH: ('\t.short', 0xFFFF),
    DW: ('\t.int', 0xFFFFFFFF),
    DL: ('\t.quad', MASK64),
})


class _dat_zero(EmitKey[int]):  # noqa
    _default = 0


def emitdat(target: Target, emit_state: EmitState, d: Dat, f: ta.TextIO) -> None:
    if d.type == DSTART:
        emit_state[_dat_zero] = 0

    elif d.type == DEND:
        lnk = d.lnk
        check(lnk is not None)
        lnk = ta.cast('Lnk', lnk)
        if lnk.common:
            if emit_state[_dat_zero] == -1:
                die('invalid common data definition')
            p = '' if d.name.startswith('"') else target.assym
            f.write(f'.comm {p}{d.name},{emit_state[_dat_zero]}')
            if lnk.align:
                f.write(f',{lnk.align}')
            f.write('\n')

        elif emit_state[_dat_zero] != -1:
            emitlnk(target, d.name, lnk, _SEC_BSS, f)
            f.write(f'\t.fill {emit_state[_dat_zero]},1,0\n')

    elif d.type == DZ:
        if emit_state[_dat_zero] != -1:
            emit_state[_dat_zero] += d.num
        else:
            f.write(f'\t.fill {d.num},1,0\n')

    else:
        if emit_state[_dat_zero] != -1:
            emitlnk(target, d.name, ta.cast('Lnk', d.lnk), _SEC_DATA, f)
            if emit_state[_dat_zero] > 0:
                f.write(f'\t.fill {emit_state[_dat_zero]},1,0\n')
            emit_state[_dat_zero] = -1

        if d.isstr:
            if d.type != DB:
                err("strings only supported for 'b' currently")
            f.write(f'\t.ascii {d.str_}\n')

        elif d.isref:
            p = '' if d.ref_name.startswith('"') else target.assym
            f.write(f'{_DAT_DI[d.type][0]} {p}{d.ref_name}{d.ref_off:+}\n')

        else:
            decl, mask = _DAT_DI[d.type]
            v = d.num & mask
            if d.type == DL:
                # C prints the int64 value
                v = d.num if d.num < 0 else v

            f.write(f'{decl} {v}\n')


##
# Float-constant stash (qbe's stashbits/emitfin).


@dc.dataclass(slots=True)
class Asmbits:
    n: int
    size: int


class STASH_KEY(EmitKey[list[Asmbits]]):  # noqa: N801
    _default = EmitKey.Factory(lambda _: [])


def stashbits(emit_state: EmitState, n: int, size: int) -> int:
    check(size in (4, 8, 16))
    n &= MASK64
    stash = emit_state[STASH_KEY]
    for i, b in enumerate(stash):
        if size <= b.size and b.n == n:
            return i

    stash.append(Asmbits(n, size))
    return len(stash) - 1


def _emitfin(target: Target, emit_state: EmitState, f: ta.TextIO, sec: ta.Sequence[str]) -> None:
    stash = emit_state[STASH_KEY]
    if not stash:
        return
    f.write('/* floating point constants */\n')
    for lg in (4, 3, 2):
        for i, b in enumerate(stash):
            if b.size == (1 << lg):
                f.write(f'.section {sec[lg - 2]}\n.p2align {lg}\n{target.asloc}fp{i}:')
                if lg == 4:
                    f.write(f'\n\t.quad {_i64(b.n)}\n\t.quad 0\n\n')

                elif lg == 3:
                    f.write(f'\n\t.quad {_i64(b.n)} /* {bits_to_f64(b.n):f} */\n\n')

                elif lg == 2:
                    f.write(f'\n\t.int {_i32(b.n)} /* {bits_to_f32(b.n):f} */\n\n')

    stash.clear()


def _i64(n: int) -> int:
    n &= MASK64
    return n - (1 << 64) if n >> 63 else n


def _i32(n: int) -> int:
    n &= 0xFFFFFFFF
    return n - (1 << 32) if n >> 31 else n


def elf_emitfin(target: Target, emit_state: EmitState, f: ta.TextIO) -> None:
    _emitfin(target, emit_state, f, ('.rodata', '.rodata', '.rodata'))
    f.write('.section .note.GNU-stack,"",@progbits\n')


def elf_emitfnfin(fn: str, f: ta.TextIO) -> None:
    f.write(f'.type {fn}, @function\n')
    f.write(f'.size {fn}, .-{fn}\n')


def macho_emitfin(target: Target, emit_state: EmitState, f: ta.TextIO) -> None:
    _emitfin(target, emit_state, f, (
        '__TEXT,__literal4,4byte_literals',
        '__TEXT,__literal8,8byte_literals',
        '__TEXT,__literal16,16byte_literals',
    ))


def pe_emitfin(target: Target, emit_state: EmitState, f: ta.TextIO) -> None:
    _emitfin(target, emit_state, f, ('.rodata', '.rodata', '.rodata'))


##
# Debug file/loc directives.


class _files(EmitKey[list[int]]):  # noqa
    _default = EmitKey.Factory(lambda _: [])


class _curfile(EmitKey[int]):  # noqa
    _default = 0


def emitdbgfile(strings: StringTable, emit_state: EmitState, fn: str, f: ta.TextIO) -> None:
    id_ = strings.intern(fn)
    files = emit_state[_files]
    for n, fid in enumerate(files):
        if fid == id_:
            # gas requires positive file numbers
            emit_state[_curfile] = n + 1
            return

    files.append(id_)
    emit_state[_curfile] = len(files)
    f.write(f'.file {emit_state[_curfile]} {fn}\n')


def emitdbgloc(emit_state: EmitState, line: int, col: int, f: ta.TextIO) -> None:
    if col != 0:
        f.write(f'\t.loc {emit_state[_curfile]} {line} {col}\n')
    else:
        f.write(f'\t.loc {emit_state[_curfile]} {line}\n')


##
# Generic `O.coldmap` stackmap finalization & trampoline grouping (not in C).


@dc.dataclass(slots=True)
class ColdTramp:
    tid: int
    is_ret: bool
    handler: Ref
    handler_indirect: bool
    ctx: Ref
    ctx_indirect: bool
    sparse_regs: bool = False
    uses_fpr: bool = False
    live_regs: int = 0


def _cold_con_key(fn: Fn, ref: Ref) -> tuple[int, int, int, int]:
    c = fn.con[ref_val(ref)]
    if c.type == CADDR:
        return (c.type, c.sym.id, c.sym.type, c.bits)
    return (c.type, 0, 0, c.bits)


def plan_coldmaps(
        target: Target,
        fn: Fn,
        slot_fn: ta.Callable[[Ref], int],
        fpr_mask: int,
        *,
        stackmap_sink: StackMapSink | None = None,
) -> tuple[dict[int, int], list[ColdTramp]]:
    """
    Finalize physical `StackMapLoc`s for every reachable `O.coldmap` in `fn`, report them to any `stackmap_sink`,
    and group sites into shared per-target trampolines.
    """

    sink = stackmap_sink
    tramp_of_site: dict[int, int] = {}
    key_to_tid: dict[tuple[ta.Any, ...], int] = {}
    tramps: list[ColdTramp] = []

    b = fn.start
    while b is not None:
        for i in b.ins:
            if i.op != O.coldmap:
                continue
            sidx = rsval(i.arg0)
            site = fn.cold_sites[sidx]
            if sidx not in tramp_of_site:
                nvals = len(site.vals)
                vcls = site.val_cls if len(site.val_cls) == nvals else [KL] * nvals
                locs: list[StackMapLoc] = []
                obs_mask = 0
                for vi in range(nvals):
                    vr = site.vals[vi]
                    cls = vcls[vi]
                    rt = ref_type(vr)
                    if rt == RTMP:
                        rv = ref_val(vr)
                        if rv == 0:
                            locs.append(StackMapLoc(LOC_UNDEF, 0, cls))
                        else:
                            check(is_reg(vr))
                            check(site.is_ret or not ((target.coldcall_clobber >> rv) & 1))
                            obs_mask |= 1 << rv
                            locs.append(StackMapLoc(LOC_REG, rv, cls))
                    elif rt == RSLOT:
                        kind = (
                            LOC_SLOT_ADDR
                            if (vi < len(site.val_is_addr) and site.val_is_addr[vi])
                            else LOC_SLOT
                        )
                        locs.append(StackMapLoc(kind, slot_fn(vr), cls))
                    elif rt == RCON:
                        c = fn.con[ref_val(vr)]
                        if c.type == CBITS:
                            locs.append(StackMapLoc(LOC_CONST, c.bits & MASK64, cls))
                        elif c.type == CUNDEF:
                            locs.append(StackMapLoc(LOC_UNDEF, 0, cls))
                        else:
                            err('coldmap observed value cannot be a symbol address')
                    else:
                        die('unexpected coldmap value ref')
                check(obs_mask == site.live_regs)
                site.locs = locs
                if sink is not None:
                    sink(fn.name, site.site_id, tuple(locs))

                tkey = (
                    site.is_ret,
                    _cold_con_key(fn, site.handler),
                    site.handler_indirect,
                    _cold_con_key(fn, site.ctx),
                    site.ctx_indirect,
                    site.sparse_regs,
                )
                tid = key_to_tid.get(tkey)
                if tid is None:
                    tid = len(tramps)
                    key_to_tid[tkey] = tid
                    tramps.append(ColdTramp(
                        tid=tid,
                        is_ret=site.is_ret,
                        handler=site.handler,
                        handler_indirect=site.handler_indirect,
                        ctx=site.ctx,
                        ctx_indirect=site.ctx_indirect,
                        sparse_regs=site.sparse_regs,
                    ))
                tr = tramps[tid]
                tr.live_regs |= obs_mask
                if obs_mask & fpr_mask:
                    tr.uses_fpr = True
                tramp_of_site[sidx] = tid
        b = b.link

    return tramp_of_site, tramps
