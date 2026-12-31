"""An edge can permute more phi values than there are registers."""
import io

import pytest

from ...asm.arches import Arch
from ...asm.dialects import AsmDialect
from ...asm.sections import SectionKind
from ...asm.text.parsing import assemble_text
from ..arch.arm64.asmemit import _Arm64AsmEmitfn
from ..arch.arm64.emit import _Arm64Emitfn
from ..arch.arm64.emitbase import Arm64EmitEnv
from ..arch.arm64.targ import t_arm64_apple
from ..emit.asm import AsmOut
from ..ir.emitstate import EmitState
from ..ir.ops import O
from ..ir.strings import StringTable
from ..ir.types import KD
from ..ir.types import KL
from ..ir.types import KS
from ..ir.types import KW
from ..ir.types import SLOT
from ..ir.types import Fn
from ..ir.types import Ins
from . import fuzz


def _loop(name, cls, order):
    # Cycle order matters. A permutation leaves a simple sum unchanged.
    n = len(order)
    integer = 'l' if cls in ('l', 'd') else 'w'
    lines = [f'export function l ${name}(l %p, l %a, l %b, l %c, l %d) {{', '@start']
    for i in range(n):
        lines.append(f'    %u{i} ={integer} add %a, {i + 10}')
        if cls != integer:
            lines.append(f'    %f{i} ={cls} cast %u{i}')
    lines += ['    jmp @loop', '@loop', '    %it =w phi @start 4, @loop %next']
    prefix = 'u' if cls == integer else 'f'
    for i, src in enumerate(order):
        lines.append(f'    %z{i} ={cls} phi @start %{prefix}{i}, @loop %z{src}')
    lines += ['    %next =w sub %it, 1', '    jnz %next, @loop, @out', '@out']
    acc = '%b'
    for i in range(n):
        val = f'%z{i}'
        if cls != integer:
            lines.append(f'    %v{i} ={integer} cast {val}')
            val = f'%v{i}'
        if integer == 'w':
            lines.append(f'    %l{i} =l extuw {val}')
            val = f'%l{i}'
        lines += [f'    %m{i} =l mul {acc}, 17', f'    %r{i} =l xor %m{i}, {val}']
        acc = f'%r{i}'
    lines += [f'    ret {acc}', '}']
    return '\n'.join(lines) + '\n'


def _cycles():
    return fuzz.make_program(
        _loop('pairs', 'l', [i ^ 1 for i in range(40)]) +
        _loop('rotate', 'd', [*range(1, 72), 0]) +
        _loop('fanout', 's', [1, 2, 1, *range(4, 40), 3]) +
        # The arm64 leaf has just enough pressure to use x30 as scratch without spilling.
        _loop('leaf', 'l', [5, 2, 0, 8, 4, 9, 11, 6, 7, 14, 13, 12, 3, 1, 10]),
        ['pairs', 'rotate', 'fanout', 'leaf'],
    )


@pytest.mark.parametrize('target', ['amd64', 'arm64', 'rv64'])
def test_compile_spilled_cycles(target):
    # Also exercise the cross compilers on hosts without a target C compiler or QEMU.
    program = _cycles()
    assert fuzz.compile_text(program.il, target)
    if target != 'rv64':
        assert fuzz.compile_object(program.il, target)


@pytest.mark.parametrize('target', ['amd64', 'arm64', 'rv64'])
def test_run_spilled_cycles(target):
    if fuzz.runner(target) is None:
        pytest.skip(f'no toolchain for {target}')
    program = _cycles()
    assert fuzz.check(program, target) is None
    if target != 'rv64':
        for fast in (False, True):
            assert fuzz.check(program, target, direct=True, fast=fast) is None


@pytest.mark.parametrize(('cls', 'fp', 'gp'), [(KL, 'd', 'x'), (KW, 's', 'w'), (KD, 'd', 'x'), (KS, 's', 'w')])
def test_apple_arm64_stack_copy_needs_both_address_calculations(cls, fp, gp):
    target = t_arm64_apple()
    text = io.StringIO()
    e = Arm64EmitEnv(Fn(slot=16400), text)
    ins = Ins(O.copy, cls, SLOT(16384), SLOT(16386))
    _Arm64Emitfn(target, StringTable(), EmitState())._emitins(ins.copy(), e)
    asm = text.getvalue()
    assert f'ldr\t{gp}17, [x17]' in asm
    assert f'fmov\t{fp}31, {gp}17' in asm
    assert f'str\t{fp}31, [x17]' in asm
    assert 'x18' not in asm
    out = AsmOut(Arch.ARM64)
    _Arm64AsmEmitfn(target, StringTable(), EmitState(), out)._emitins(ins.copy(), e)
    mod = assemble_text('.text\n' + asm, Arch.ARM64, dialect=AsmDialect.ELF)
    assert out.assembler.finish().data == next(s.data for s in mod.sections if s.kind == SectionKind.TEXT)
