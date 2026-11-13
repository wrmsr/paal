"""
A function much longer than the program's recursion limit is deep (docs/66): the back end's walks of the control-flow
graph - postorder, loops, the dominator tree - are as deep as the function's longest path is long, and a compile runs
on a thread of the program, with the program's limit. As recursions (qbe's), a few hundred instructions in a row
failed the compile with a RecursionError: the function simply stayed interpreted, under every engine and tier.
"""
import typing as ta

from .. import get_code_state
from ..testing import jit_session
from ..testing import native_backend
from ..testing import recursion_limit
from ..testing import wait_compiled
from ..testing import wait_jit_idle


def _long(lines: int) -> ta.Any:
    ns: dict = {}
    src = (
        'def long_loop(n, box):\n'
        '    i = 0\n'
        '    t = 0\n'
        '    while box[0] and i < n:\n'
        + '        t += box[0].real + i\n' * lines +
        '        i += 1\n'
        '    return t\n'
    )
    exec(compile(src, '<long>', 'exec'), ns)  # noqa: S102
    return ns['long_loop']


def test_a_function_longer_than_the_recursion_limit_is_deep_compiles() -> None:
    if not native_backend():
        return
    # (a hundred lines: some four thousand blocks in a row, as either engine lowers them - and seconds to compile,
    # where a function the size of the limit itself takes a minute)
    lines = 100
    f = _long(lines)
    want = f(7, [1])
    assert want == sum((1 + i) * lines for i in range(7))
    # (the limit CPython starts with, whatever a test before this one left: a compile thread has the program's)
    with recursion_limit(1000), jit_session(threshold=1, specialize=True):
        for _ in range(3):
            assert f(7, [1]) == want
        assert wait_compiled(f, timeout=300) == 'READY', get_code_state(f)
        for _ in range(3):
            for _ in range(20):
                assert f(7, [1]) == want
            assert wait_jit_idle(timeout=300)
        assert get_code_state(f)['state'] == 'READY', get_code_state(f)
        assert f(7, [1]) == want
        assert f(3, [0]) == 0
