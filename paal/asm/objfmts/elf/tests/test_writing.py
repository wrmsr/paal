"""
ELF writer validation: structural (our object parsed back by our reader), and - the real proof - linking asm
objects with both gcc and clang and running them on native amd64.
"""
import platform
import random

import pytest

from ....arch.amd64.assembler import Amd64Assembler
from ....arch.amd64.operands import mem
from ....arch.amd64.operands import rip
from ....arches import Arch
from ....errors import ObjectFormatError
from ....modules import Module
from ....relocations import SymbolRef
from ....relocations import SymbolRefModifier
from ....sections import SectionKind
from ....symbols import SymbolBinding
from ....symbols import SymbolKind
from ....tests.tools.cc import link_and_run
from ..reading import ElfReader
from ..writing import ElfWriter


NATIVE_AMD64 = platform.machine() in ('x86_64', 'AMD64')


def _add_module():
    a = Amd64Assembler()
    a.emit('movl', a.EDI, a.EAX)
    a.emit('addl', a.ESI, a.EAX)
    a.ret()
    m = Module()
    m.place_fragment('asm_add', a.finish(), binding=SymbolBinding.GLOBAL)
    return m


def test_roundtrip_through_reader():
    m = _add_module()
    blob = ElfWriter(Arch.AMD64).write(m)
    obj = ElfReader().read(blob)
    assert obj.machine_arch is Arch.AMD64
    assert obj.section_bytes('.text') == m.section(SectionKind.TEXT).data
    sym = next(s for s in obj.symbols if s.name == 'asm_add')
    assert sym.binding is SymbolBinding.GLOBAL
    assert sym.kind is SymbolKind.FUNCTION
    assert sym.section == '.text'


@pytest.mark.skipif(not NATIVE_AMD64, reason='native amd64 execution')
@pytest.mark.parametrize('compiler', ['gcc', 'clang'])
def test_link_and_run_leaf(compiler):
    blob = ElfWriter(Arch.AMD64).write(_add_module())
    driver = (
        '#include <stdio.h>\n'
        'extern int asm_add(int, int);\n'
        'int main(void) { printf("%d\\n", asm_add(40, 2)); return 0; }\n'
    )
    res = link_and_run(compiler, blob, driver)
    assert res.returncode == 0
    assert res.stdout.strip() == b'42'


@pytest.mark.skipif(not NATIVE_AMD64, reason='native amd64 execution')
@pytest.mark.parametrize('compiler', ['gcc', 'clang'])
def test_link_and_run_with_data_and_external_call(compiler):
    # int asm_fn(void) { return helper() + g; }  with g a global int in .data and helper external
    a = Amd64Assembler()
    a.push(a.RBX)
    a.call(SymbolRef('helper', modifier=SymbolRefModifier.PLT))
    a.emit('movl', a.EAX, a.EBX)                    # ebx = helper() = 100
    a.emit('leaq', rip(SymbolRef('g')), a.RAX)      # rax = &g
    a.emit('addl', mem(base=a.RAX), a.EBX)          # ebx += g
    a.emit('movl', a.EBX, a.EAX)
    a.pop(a.RBX)
    a.ret()

    m = Module()
    m.place_fragment('asm_fn', a.finish(), binding=SymbolBinding.GLOBAL)
    data = m.section(SectionKind.DATA)
    off = data.put((7).to_bytes(4, 'little'))
    m.define_symbol('g', SectionKind.DATA, off, binding=SymbolBinding.GLOBAL, kind=SymbolKind.OBJECT, size=4)

    blob = ElfWriter(Arch.AMD64).write(m)
    driver = (
        '#include <stdio.h>\n'
        'extern int asm_fn(void);\n'
        'int helper(void) { return 100; }\n'
        'int main(void) { printf("%d\\n", asm_fn()); return 0; }\n'
    )
    res = link_and_run(compiler, blob, driver)
    assert res.returncode == 0
    assert res.stdout.strip() == b'107'


def test_corrupted_elf_raises_object_format_error():
    blob = ElfWriter(Arch.AMD64).write(_add_module())
    reader = ElfReader()

    for bad in (b'', b'\x7fELF', blob[:40], b'\x00' * 128):
        with pytest.raises(ObjectFormatError):
            reader.read(bad)

    rng = random.Random(4801)
    for _ in range(150):
        buf = bytearray(blob)
        for _ in range(rng.randint(1, 4)):
            idx = rng.randrange(len(buf))
            buf[idx] ^= 1 << rng.randrange(8)
        try:
            reader.read(bytes(buf))
        except ObjectFormatError:
            pass
