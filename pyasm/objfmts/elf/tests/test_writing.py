"""
ELF writer validation: structural (our object parsed back by our reader), and - the real proof - linking pyasm
objects with both gcc and clang and running them on native amd64.
"""
import platform

import pytest

from ....amd64.assembler import Amd64Assembler
from ....amd64.operands import mem
from ....amd64.operands import rip
from ....arches import Arch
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
    m.place_fragment('pyasm_add', a.finish(), binding=SymbolBinding.GLOBAL)
    return m


def test_roundtrip_through_reader():
    m = _add_module()
    blob = ElfWriter(Arch.AMD64).write(m)
    obj = ElfReader().read(blob)
    assert obj.machine_arch is Arch.AMD64
    assert obj.section_bytes('.text') == m.section(SectionKind.TEXT).data
    sym = next(s for s in obj.symbols if s.name == 'pyasm_add')
    assert sym.binding is SymbolBinding.GLOBAL
    assert sym.kind is SymbolKind.FUNCTION
    assert sym.section == '.text'


@pytest.mark.skipif(not NATIVE_AMD64, reason='native amd64 execution')
@pytest.mark.parametrize('compiler', ['gcc', 'clang'])
def test_link_and_run_leaf(compiler):
    blob = ElfWriter(Arch.AMD64).write(_add_module())
    driver = (
        '#include <stdio.h>\n'
        'extern int pyasm_add(int, int);\n'
        'int main(void) { printf("%d\\n", pyasm_add(40, 2)); return 0; }\n'
    )
    res = link_and_run(compiler, blob, driver)
    assert res.returncode == 0
    assert res.stdout.strip() == b'42'


@pytest.mark.skipif(not NATIVE_AMD64, reason='native amd64 execution')
@pytest.mark.parametrize('compiler', ['gcc', 'clang'])
def test_link_and_run_with_data_and_external_call(compiler):
    # int pyasm_fn(void) { return helper() + g; }  with g a global int in .data and helper external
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
    m.place_fragment('pyasm_fn', a.finish(), binding=SymbolBinding.GLOBAL)
    data = m.section(SectionKind.DATA)
    off = data.put((7).to_bytes(4, 'little'))
    m.define_symbol('g', SectionKind.DATA, off, binding=SymbolBinding.GLOBAL, kind=SymbolKind.OBJECT, size=4)

    blob = ElfWriter(Arch.AMD64).write(m)
    driver = (
        '#include <stdio.h>\n'
        'extern int pyasm_fn(void);\n'
        'int helper(void) { return 100; }\n'
        'int main(void) { printf("%d\\n", pyasm_fn()); return 0; }\n'
    )
    res = link_and_run(compiler, blob, driver)
    assert res.returncode == 0
    assert res.stdout.strip() == b'107'
