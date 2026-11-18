# ruff: noqa: ANN001, ANN201, ANN202, S101
"""
Globals and builtins read by code this engine compiled (docs/74): a LOAD_GLOBAL that stays a bytecode instruction
reads through the baseline's self-filling cell - the versions of the two dicts' keys compared, one load - and sees
whatever the program does to either dict afterwards.
"""
import builtins

from ... import get_compiled_metadata
from ..testing import drive
from ..testing import hir_session


##


_SRC = """
K = 3

def helper(x):
    return x * K

def use(n):
    t = 0
    for i in range(n):
        t += helper(i) + len('ab')
    return t
"""


def test_a_global_rebound_and_a_builtin_shadowed_are_seen() -> None:
    ns: dict = {'__builtins__': builtins}
    exec(compile(_SRC, '<hir-globals>', 'exec'), ns)  # noqa: S102
    use = ns['use']
    want = use(50)
    with hir_session():
        md = drive(use, [(50,)])
        assert md['kind'] == 'hir' and md['global_cells'] is not None, md
        for _ in range(100):
            assert use(50) == want
        ns['K'] = 4
        rebound = sum(i * 4 + 2 for i in range(50))
        assert [use(50) for _ in range(20)] == [rebound] * 20
        ns['len'] = lambda x: 10  # (a module global of the builtin's name)
        shadowed = sum(i * 4 + 10 for i in range(50))
        assert [use(50) for _ in range(20)] == [shadowed] * 20
        del ns['len']
        assert [use(50) for _ in range(20)] == [rebound] * 20
        ns['helper'] = lambda x: -x
        other = sum(-i + 2 for i in range(50))
        assert [use(50) for _ in range(20)] == [other] * 20
        del ns['K']
        ns['helper'] = None
        try:
            use(1)
        except TypeError:
            pass
        else:
            raise AssertionError('called None')
        assert (get_compiled_metadata(use) or {}).get('kind') in ('hir', 'optimized')
