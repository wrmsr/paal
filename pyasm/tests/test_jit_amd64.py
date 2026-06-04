"""
The amd64 JIT-proof: assemble functions with the fluent assembler, link them into one flat image with the in-memory
linker, map it executable, and actually call it via ctypes. Native x86-64 only; skips elsewhere.
"""
import ctypes
import platform

import pytest

from ..amd64.assembler import Amd64Assembler
from ..linking import Amd64Linker
from ..linking import link_module
from ..linking import resolve_fragment
from ..modules import Module
from ..relocations import SymbolRef
from ..symbols import SymbolBinding
from .tools.jit import map_executable


pytestmark = pytest.mark.skipif(
    platform.machine() not in ('x86_64', 'AMD64'),
    reason='amd64 JIT execution requires a native x86-64 host',
)


def test_leaf_add():
    a = Amd64Assembler()
    a.emit('movl', a.EDI, a.EAX)
    a.emit('addl', a.ESI, a.EAX)
    a.ret()
    code = a.finish().data

    exe = map_executable(code)
    try:
        fn = exe.cfunc(ctypes.c_int, ctypes.c_int, ctypes.c_int)
        assert fn(3, 4) == 7
        assert fn(-10, 100) == 90
    finally:
        exe.close()


def test_loop_sum_with_branch_relaxation():
    # int sum_to(int n): s=0; for(i=n;i>0;i--) s+=i; return s;  -> exercises label binding + a backward jcc
    a = Amd64Assembler()
    a.emit('xorl', a.EAX, a.EAX)            # s = 0
    a.emit('movl', a.EDI, a.ECX)            # i = n
    top = a.label('top')
    done = a.label('done')
    a.bind(top)
    a.emit('testl', a.ECX, a.ECX)
    a.emit('jle', done)                     # i <= 0 -> done
    a.emit('addl', a.ECX, a.EAX)            # s += i
    a.emit('subl', 1, a.ECX)               # i -= 1
    a.emit('jmp', top)
    a.bind(done)
    a.ret()
    code = a.finish().data

    exe = map_executable(code)
    try:
        fn = exe.cfunc(ctypes.c_int, ctypes.c_int)
        assert fn(0) == 0
        assert fn(1) == 1
        assert fn(5) == 15
        assert fn(100) == 5050
    finally:
        exe.close()


def test_intramodule_call_relocation():
    # two functions in one module; main calls helper via a PC32 relocation resolved by the in-memory linker
    helper = Amd64Assembler()
    helper.emit('movl', 41, helper.EAX)
    helper.ret()

    main = Amd64Assembler()
    main.push(main.RBX)                     # keep the stack 16-aligned across the call
    main.call(SymbolRef('helper'))
    main.emit('addl', 1, main.EAX)         # return helper()+1 = 42
    main.pop(main.RBX)
    main.ret()

    m = Module()
    m.place_fragment('helper', helper.finish())
    m.place_fragment('main', main.finish(), binding=SymbolBinding.GLOBAL)

    total = sum(s.size for s in m.sections)
    exe = map_executable(bytes(total))
    try:
        image = link_module(Amd64Linker(), m, base=exe.address)
        exe.write(image.data)
        fn = ctypes.CFUNCTYPE(ctypes.c_int)(image.address_of('main'))
        assert fn() == 42
    finally:
        exe.close()


def test_resolve_fragment_patches_abs64():
    from ..amd64.relocationkinds import Amd64RelocationKind  # noqa: PLC0415
    from ..fragments import Fragment  # noqa: PLC0415
    from ..relocations import Relocation  # noqa: PLC0415

    frag = Fragment(b'\x00' * 8, (Relocation(0, Amd64RelocationKind.ABS64, 'target', 16),))
    out = resolve_fragment(Amd64Linker(), frag, base=0x1000, symbols={'target': 0xdead0000})
    assert int.from_bytes(out, 'little') == 0xdead0000 + 16
