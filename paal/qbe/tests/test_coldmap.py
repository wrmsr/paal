"""
Tests for generic QBE `O.coldmap` (`coldexit` / `coldmap`) stackmaps:
- IL text <-> record round-trip.
- Byte-for-byte + relocation parity between `emitfn` (text frontend) and `asmemitfn` (direct asm) across
  `amd64_sysv`, `amd64_apple`, `arm64`, and `arm64_apple`, including PIC `loadl $__pt+off`, floats, spills,
  multi-predecessor cold blocks, `site_id > 65535`, and both terminating (`coldexit`) and resuming (`coldmap`) sites.
"""
import io
import typing as ta

import pytest

from ...asm.arches import Arch
from ...asm.dialects import AsmDialect
from ...asm.linking import Amd64Linker
from ...asm.linking import Arm64Linker
from ...asm.linking import link_module
from ...asm.text.parsing import assemble_text
from ..arch.amd64 import targ as amd64_targ
from ..arch.arm64 import targ as arm64_targ
from ..driver import Driver
from ..emit.asm import AsmOut
from ..frontend import il
from ..frontend import parse
from ..ir.options import CompileOptions
from ..lite.types import LOC_CONST
from ..lite.types import LOC_REG
from ..lite.types import LOC_SLOT
from ..lite.types import LOC_SLOT_ADDR
from ..lite.types import StackMapLoc


##


_TARGETS: ta.Mapping[str, tuple[ta.Callable[[], ta.Any], Arch, AsmDialect]] = frozendict({
    'amd64_sysv': (amd64_targ.t_amd64_sysv, Arch.AMD64, AsmDialect.ELF),
    'amd64_apple': (amd64_targ.t_amd64_apple, Arch.AMD64, AsmDialect.MACHO),
    'arm64': (arm64_targ.t_arm64, Arch.ARM64, AsmDialect.ELF),
    'arm64_apple': (arm64_targ.t_arm64_apple, Arch.ARM64, AsmDialect.MACHO),
})


def _compile_both(src: str, target_name: str, *, textonly: bool = True):
    t_fn, arch, dialect = _TARGETS[target_name]
    opts = CompileOptions(textonly=textonly)

    # 1. Text assembly path (`emitfn` -> `assemble_text`)
    target_txt = t_fn()
    smaps_txt: dict[tuple[str, int], tuple[StackMapLoc, ...]] = {}
    out_txt = io.StringIO()
    drv_txt = Driver(
        target_txt,
        out_txt,
        options=opts,
        stackmap_sink=lambda fn, sid, locs: smaps_txt.__setitem__((fn, sid), locs),
    )
    drv_txt.parse(io.StringIO(src), '<test>')
    if target_txt.emitfin is not None:
        target_txt.emitfin(target_txt, drv_txt.emit_state, out_txt)
    asm_src = out_txt.getvalue()
    mod_txt = assemble_text(asm_src, arch, dialect=dialect)

    # 2. Direct asm emitter path (`asmemitfn`)
    target_asm = t_fn()
    smaps_asm: dict[tuple[str, int], tuple[StackMapLoc, ...]] = {}
    asm_out = AsmOut(arch)
    drv_asm = Driver(
        target_asm,
        None,
        asm=asm_out,
        options=opts,
        stackmap_sink=lambda fn, sid, locs: smaps_asm.__setitem__((fn, sid), locs),
    )
    drv_asm.parse(io.StringIO(src), '<test>')
    mod_asm = asm_out.finish(target_asm, drv_asm.emit_state, options=opts)

    assert smaps_txt == smaps_asm
    for (fn_name, sid), locs in smaps_asm.items():
        assert asm_out.stackmaps[fn_name][sid] == locs

    # Link both modules and assert identical linked image bytes.
    linker = Amd64Linker() if arch is Arch.AMD64 else Arm64Linker()
    img_txt = link_module(linker, mod_txt, base=0x400000)
    img_asm = link_module(linker, mod_asm, base=0x400000)
    assert img_txt.data == img_asm.data
    return smaps_asm, asm_src, img_asm


def test_il_roundtrip_coldexit_and_coldmap() -> None:
    src = """\
data $__pt = align 8 { l 0, l 0, l 0 }

export function l $f(l %a, d %b) {
@start
\t%c =l add %a, 1
\t%r =l coldmap 10, loadl $__pt + 8, loadl $__pt + 16 (%a, %b, %c, 42)
\tcoldmap 11, 4660, 22136 (%r)
\t%cond =w cnel %r, 0
\tjnz %cond, @ok, @bail.cold
@ok
\tret %r
@bail.cold
\tcoldexit 70000, $handler, $ctx_tbl (%a, %b, %c, %r)
}
"""
    recs1 = parse.parse_records(io.StringIO(src), '<test>')
    rendered = il.render(recs1)
    recs2 = parse.parse_records(io.StringIO(rendered), '<test>')
    assert recs1 == recs2


def test_coldmap_subclass_reaches_the_same_reader():
    class CustomColdMap(il.ColdMap):
        pass

    records = [
        il.FuncBegin('observed', il.Cls.L),
        il.Label('start'),
        CustomColdMap(5, il.ColdTarget(il.Int(1)), il.ColdTarget(il.Int(2)), (il.Int(99),)),
        il.FuncEnd(),
    ]
    target = amd64_targ.t_amd64_sysv()
    out = AsmOut(Arch.AMD64)
    Driver(target, None, asm=out, options=CompileOptions(textonly=True)).build(records, '<test>')
    loc, = out.stackmaps['observed'][5]
    assert (loc.kind, loc.val) == (LOC_CONST, 99)


@pytest.mark.parametrize('target_name', list(_TARGETS))
def test_local_renaming_preserves_each_observation(target_name):
    smaps, _, _ = _compile_both("""
export function l $observed() {
@start
    %x =l copy 19
    coldmap 1, 1, 2 (%x, %x)
    %x =l add %x, 7
    %x =l coldmap 2, 1, 2 (%x)
    coldexit 3, 1, 2 (%x)
}
""", target_name)
    assert [(loc.kind, loc.val) for loc in smaps[('observed', 1)]] == [(LOC_CONST, 19)] * 2
    assert [(loc.kind, loc.val) for loc in smaps[('observed', 2)]] == [(LOC_CONST, 26)]
    assert smaps[('observed', 3)][0].kind in (LOC_REG, LOC_SLOT)


@pytest.mark.parametrize('target_name', list(_TARGETS))
def test_word_branch_preserves_observed_long(target_name):
    # The low word is zero on the cold edge. The deoptimizer still needs all 64 bits of %x.
    smaps, _, _ = _compile_both("""
export function l $guard(l %x) {
@start
    jnz %x, @hot, @bail.cold
@hot
    ret 42
@bail.cold
    coldexit 1, 1, 2 (%x)
}
""", target_name)
    assert smaps[('guard', 1)][0].kind in (LOC_REG, LOC_SLOT)


@pytest.mark.parametrize('target_name', list(_TARGETS))
def test_emit_vs_asmemit_terminating_and_resuming(target_name: str) -> None:
    src = """\
function l $my_handler(l %ctx, l %fp, l %regs, w %sid) {
@start
\tret %ctx
}

data $__pt = align 8 { l 0, l 0, l 0, l 0 }

export function l $test_fn(l %a, l %b, d %x) {
@start
\t%c =l add %a, %b
\t%d =d add %x, d_1.5
\t%r =l coldmap 1, $my_handler, 12345 (%a, %b, %c, %d, 99)
\t%cond =w cnel %r, 0
\tjnz %cond, @hot, @exit1.cold
@hot
\t%k =l add %c, %r
\t%cond2 =w ceql %k, 0
\tjnz %cond2, @exit2.cold, @done
@done
\tret %k
@exit1.cold
\tcoldexit 2, loadl $__pt + 8, loadl $__pt + 16 (%a, %b, %c, %d, %r, 0)
@exit2.cold
\tcoldexit 70000, loadl $__pt + 8, loadl $__pt + 16 (%a, %k, %x, 777)
}
"""
    smaps, _, _ = _compile_both(src, target_name)
    assert ('test_fn', 1) in smaps
    assert ('test_fn', 2) in smaps
    assert ('test_fn', 70000) in smaps
    # Constant 99, 0, 777 must stay LOC_CONST
    assert smaps[('test_fn', 1)][4].kind == LOC_CONST
    assert smaps[('test_fn', 1)][4].val == 99
    assert smaps[('test_fn', 2)][5].kind == LOC_CONST
    assert smaps[('test_fn', 2)][5].val == 0
    assert smaps[('test_fn', 70000)][3].kind == LOC_CONST
    assert smaps[('test_fn', 70000)][3].val == 777


@pytest.mark.parametrize('target_name', list(_TARGETS))
def test_emit_vs_asmemit_many_spills_and_same_block_defs(target_name: str) -> None:
    # 32 simultaneously live values (> both amd64's 14 and arm64's 28 GPRs) across a loop + coldexit,
    # plus 20 values defined inside a cold block.
    lines = [
        'export function l $spilly(l %base, l %n) {',
        '@start',
    ]
    for i in range(32):
        lines.append(f'\t%v{i} =l loadl %base')
        lines.append(f'\t%base =l add %base, 8')
    lines.append('\tjmp @loop')
    lines.append('@loop')
    lines.append('\t%i =l phi @start 0, @body2 %inext')
    lines.append('\t%cmp =w csltl %i, %n')
    lines.append('\tjnz %cmp, @body, @done')
    lines.append('@body')
    lines.append('\t%inext =l add %i, 1')
    lines.append('\t%chk =w ceql %i, 5')
    lines.append('\tjnz %chk, @bail_direct.cold, @body2')
    lines.append('@body2')
    lines.append('\t%chk2 =w ceql %i, 6')
    lines.append('\tjnz %chk2, @bail_same.cold, @loop')
    lines.append('@done')
    lines.append('\t%acc =l add %v0, %v1')
    for i in range(2, 32):
        lines.append(f'\t%acc =l add %acc, %v{i}')
    lines.append('\tret %acc')
    lines.append('@bail_direct.cold')
    direct_vals = ', '.join([*(f'%v{i}' for i in range(32)), '%i'])
    lines.append(f'\tcoldexit 30, 1048576, 305419896 ({direct_vals})')
    lines.append('@bail_same.cold')
    for j in range(20):
        lines.append(f'\t%c{j} =l add %v{j}, {j + 1}')
    vals = ', '.join([*(f'%v{i}' for i in range(32)), *(f'%c{j}' for j in range(20)), '%i'])
    lines.append(f'\tcoldexit 31, 1048576, 305419896 ({vals})')
    lines.append('}')

    smaps, _, _ = _compile_both('\n'.join(lines) + '\n', target_name)
    locs_direct = smaps[('spilly', 30)]
    assert len(locs_direct) == 33
    assert any(l.kind == LOC_REG for l in locs_direct)
    assert any(l.kind == LOC_SLOT for l in locs_direct)
    locs_same = smaps[('spilly', 31)]
    assert len(locs_same) == 53
    assert any(l.kind == LOC_SLOT for l in locs_same)


@pytest.mark.parametrize('target_name', list(_TARGETS))
def test_emit_vs_asmemit_multi_pred_cold_block_and_direct_imm64(target_name: str) -> None:
    src = """\
export function l $multipred(l %a, l %b, l %c) {
@start
\t%s1 =l add %a, %b
\t%s2 =l sub %b, %c
\t%t1 =w ceql %a, 1
\tjnz %t1, @shared.cold, @mid
@mid
\t%t2 =w ceql %b, 2
\tjnz %t2, @shared.cold, @ok
@ok
\t%res =l add %s1, %s2
\tret %res
@shared.cold
\tcoldexit 4, 1311768467463790320, 1147797409030816545 (%a, %b, %c, %s1, %s2)
}
"""
    smaps, _, _ = _compile_both(src, target_name)
    assert len(smaps[('multipred', 4)]) == 5


@pytest.mark.parametrize('target_name', list(_TARGETS))
def test_emit_vs_asmemit_alloc8_slot_addr(target_name: str) -> None:
    src = """\
export function l $with_alloc(l %a, l %b) {
@start
\t%buf =l alloc8 16
\tstorel %a, %buf
\t%p1 =l add %buf, 8
\tstorel %b, %p1
\t%cond =w ceql %a, 0
\tjnz %cond, @bail.cold, @ok
@ok
\t%v0 =l loadl %buf
\t%v1 =l loadl %p1
\t%res =l add %v0, %v1
\tret %res
@bail.cold
\tcoldexit 8, 1048576, 305419896 (%buf, %b)
}
"""
    smaps, _, _ = _compile_both(src, target_name)
    locs = smaps[('with_alloc', 8)]
    assert len(locs) == 2
    assert locs[0].kind == LOC_SLOT_ADDR


def test_il_roundtrip_sparse_coldexit_and_coldmap() -> None:
    src = """\
data $__pt = align 8 { l 0, l 0, l 0 }

export function l $f(l %a, d %b) {
@start
\t%r =l coldmap sparse 10, loadl $__pt + 8, loadl $__pt + 16 (%a, %b)
\tcoldexit sparse 11, 4660, 22136 (%r, %a)
}
"""
    recs1 = parse.parse_records(io.StringIO(src), '<test>')
    rendered = il.render(recs1)
    assert 'coldmap sparse 10,' in rendered
    assert 'coldexit sparse 11,' in rendered
    recs2 = parse.parse_records(io.StringIO(rendered), '<test>')
    assert recs1 == recs2


@pytest.mark.parametrize('target_name', list(_TARGETS))
def test_sparse_trampoline_emit_vs_asmemit_and_size_reduction(target_name: str) -> None:
    # Two terminating sites sharing one trampoline (with distinct observed GP+FP subsets), plus a resuming site
    # with indirect vault symbols, verifying `emitfn == asmemitfn` byte parity and strictly smaller sparse image.
    def _make_src(sparse: bool) -> str:
        sp = 'sparse ' if sparse else ''
        return f"""\
data $__pt = align 8 {{ l 0, l 0, l 0, l 0 }}

export function l $sparse_fn(l %a, l %b, d %x) {{
@start
\t%s =l add %a, %b
\t%y =d add %x, d_2.5
\t%r =l coldmap {sp}1, loadl $__pt + 8, loadl $__pt + 16 (%a, %s)
\t%t1 =w ceql %r, 1
\tjnz %t1, @bail1.cold, @mid
@mid
\t%t2 =w ceql %r, 2
\tjnz %t2, @bail2.cold, @ok
@ok
\t%out =l add %r, %s
\tret %out
@bail1.cold
\tcoldexit {sp}2, loadl $__pt + 8, loadl $__pt + 16 (%a, %y)
@bail2.cold
\tcoldexit {sp}3, loadl $__pt + 8, loadl $__pt + 16 (%b, %s)
}}
"""

    sm_full, asm_full, img_full = _compile_both(_make_src(False), target_name)
    sm_sparse, asm_sparse, img_sparse = _compile_both(_make_src(True), target_name)
    assert sm_full == sm_sparse
    assert len(img_sparse.data) < len(img_full.data), (
        f'{target_name}: sparse ({len(img_sparse.data)} B) was not smaller than full ({len(img_full.data)} B)'
    )
    # On arm64, the resuming trampoline must still preserve x30 even when sparse.
    if target_name.startswith('arm64'):
        assert 'ldr\tx30, [sp, #248]' in asm_sparse
        assert 'str\tx30, [sp, #248]' in asm_sparse
