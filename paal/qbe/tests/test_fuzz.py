"""Native and cross-compiled programs must agree with the independent IL interpreter in fuzz.py."""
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


@pytest.mark.parametrize('target', ['amd64', 'arm64', 'rv64'])
@pytest.mark.parametrize('seed', [*range(24), 72])
def test_prints_what_the_il_means(seed, target):
    if fuzz.runner(target) is None:
        pytest.skip(f'no toolchain for {target}')
    assert fuzz.check(seed, target) is None


@pytest.mark.parametrize('target', ['amd64', 'arm64'])
@pytest.mark.parametrize('fast', [False, True])
def test_direct_emission(target, fast):
    if fuzz.runner(target) is None:
        pytest.skip(f'no toolchain for {target}')
    # Overflow of an alias offset, reassociation of word constants and overlapping signed loads.
    for seed in (11, 19, 23, 72):
        assert fuzz.check(seed, target, direct=True, fast=fast) is None, seed


@pytest.mark.parametrize('target', ['amd64', 'arm64'])
def test_wrapped_offsets_and_mixed_width_uses(target):
    if fuzz.runner(target) is None:
        pytest.skip(f'no toolchain for {target}')
    # The two offsets straddle the sign bit but point to the first and second bytes of the buffer.
    # Input 2 has a nonzero long in %d whose low word is zero.
    program = fuzz.make_program("""
export function l $overlap(l %p, l %a, l %b, l %c, l %d) {
@start
    %base =l sub %p, 9223372036854775807
    %lo =l add %base, 9223372036854775807
    %hi =l add %base, -9223372036854775808
    storel %a, %lo
    storeb 99, %hi
    %r =l loadl %lo
    ret %r
}
export function l $wrap(l %p, l %a, l %b, l %c, l %d) {
@start
    %lo =l add %a, 9223372036854775807
    %hi =l add 1, %lo
    %x =l add %hi, -1
    ret %x
}
export function l $wide(l %p, l %a, l %b, l %c, l %d) {
@start
    jnz %d, @yes, @no
@yes
    ret 42
@no
    ret %d
}
export function l $literal(l %p, l %a, l %b, l %c, l %d) {
@start
    jnz 4294967296, @yes, @no
@yes
    ret 42
@no
    ret %d
}
""", ['overlap', 'wrap', 'wide', 'literal'])
    assert fuzz.check(program, target, direct=True) is None
