"""Addresses with an addend must still refer to the base symbol's GOT entry."""
import subprocess

import pytest

from ...asm.tests.tools.llvmmc import assemble_object
from . import fuzz
from . import golden


_OFFSETS = (-0x8000000000000000, -0x800001, -4096, -1, 5000, 0xfff000, 0x7fffffff, 0x100000001)
_CASES = [(symbol, off) for symbol in ('extern $data', '$data') for off in _OFFSETS]


def _addresses():
    return ''.join(
        f"""export function l $addr{i}() {{
@start
    %p =l add {sym}, {offset}
    ret %p
}}
"""
        for i, (sym, offset) in enumerate(_CASES)
    )


@pytest.mark.parametrize(('target', 'direct'), [
    ('amd64', False),
    ('amd64', True),
    ('arm64', False),
    ('arm64', True),
    ('rv64', False),
])
def test_symbol_addends(tmp_path, target, direct):
    il = _addresses()
    if direct:
        code = tmp_path / 'func.o'
        code.write_bytes(fuzz.compile_object(il, target))
    else:
        code = tmp_path / 'func.s'
        code.write_text(fuzz.compile_text(il, target))

    pair = fuzz.runner(target)
    if pair is None:
        pytest.skip(f'no toolchain for {target}')
    cc, run = pair
    driver = tmp_path / 'driver.c'
    exe = tmp_path / 'test.exe'
    # Only compare the integer addresses. The large offsets are never dereferenced.
    lines = ['#include <stdint.h>', 'char data;', 'int main(void) {']
    for i, (_, offset) in enumerate(_CASES):
        lines.append(f'    extern uint64_t addr{i}(void);')
        lines.append(f'    if (addr{i}() - (uintptr_t)&data != UINT64_C({offset & fuzz.M64})) return {i + 1};')
    driver.write_text('\n'.join([*lines, '    return 0;', '}', '']))
    subprocess.run([*cc, str(code), str(driver), '-o', str(exe)], check=True)
    subprocess.run([*run, str(exe)], check=True, timeout=60)


@pytest.mark.parametrize(('target', 'triple'), [
    ('amd64_apple', 'x86_64-apple-macosx11.0.0'),
    ('arm64_apple', 'arm64-apple-macosx11.0.0'),
])
def test_apple_symbol_addends(tmp_path, target, triple):
    src = tmp_path / 'address.ssa'
    src.write_text(_addresses().replace('extern $data', 'thread $tls'))
    proc = golden.run_asm(str(src), target)
    assert proc.returncode == 0, proc.stderr
    assert assemble_object(triple, proc.stdout)
