"""
A few seeds of fuzz.py for arm64: random programs, cross compiled and run under qemu, must print what their IL means
(fuzz.py's oracle). Skipped where there is no cross compiler or no qemu.

Not amd64 yet: see fuzz.py for what it finds there.
"""
import pytest

from . import fuzz


def test_the_oracle_on_a_program_by_hand() -> None:
    # the interpreter itself: a store, an overlapping load, a compare-and-branch, a loop
    il = (
        'export function l $f(l %p, l %a, l %b, l %c, l %d) {\n'
        '@start\n'
        '\tstorel %a, %p\n'
        '\t%q =l add %p, 2\n'
        '\t%v =l loadsh %q\n'
        '\t%z =w ceql %b, 0\n'
        '\tjnz %z, @zero, @loop\n'
        '@zero\n'
        '\tret %v\n'
        '@loop\n'
        '\t%i =l phi @start 3, @loop %j\n'
        '\t%s =l phi @start %v, @loop %t\n'
        '\t%t =l add %s, %i\n'
        '\t%j =l sub %i, 1\n'
        '\tjnz %j, @loop, @done\n'
        '@done\n'
        '\tret %t\n'
        '}\n'
    )
    lines = fuzz.expected(il).split('\n')
    # a = 0 and b = 0: bytes 2..3 of the stored zero
    assert lines[0].split()[2] == f'{0:016x}'
    # a = 0x123456789abcdef0, b nonzero: 0x9abc sign-extended, plus 3 + 2 + 1
    assert lines[3].split()[2] == f'{(0xFFFFFFFFFFFF9ABC + 6) & fuzz.M64:016x}'


@pytest.mark.parametrize('seed', range(24))
def test_arm64_prints_what_the_il_means(seed: int) -> None:
    if fuzz.runner('arm64') is None:
        pytest.skip('no cross toolchain for arm64')
    assert fuzz.check(seed, 'arm64') is None
