"""
Two strs compared for equality (docs/54): a COMPARE_OP site whose feedback saw str on both sides runs
_PyUnicode_Equal behind two exact-type guards - C only, so check.equal(a, b)'s body splices. Anything else at the
site - an int, a str subclass - takes the generic compare and answers as the interpreter does.
"""
import dis

from .. import get_code_state
from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import wait_jit_idle


_SRC = """
from paal.utils.check import check

def same(a, b):
    return a == b

def differ(a, b):
    return a != b

def guarded(a, b):
    check.equal(a, b)
    return a

class S(str):
    def __eq__(self, other):
        return True
"""


def test_str_equality_is_specialized_and_splices_check_equal() -> None:
    ns: dict = {}
    exec(compile(_SRC, '<str-compare>', 'exec'), ns)  # noqa: S102
    same, differ, guarded, sub = ns['same'], ns['differ'], ns['guarded'], ns['S']
    with jit_session(threshold=1, specialize=True):
        md = drive_to_optimized(same, 'ab', 'ab')
        off = next(i.offset for i in dis.get_instructions(same) if i.opname == 'COMPARE_OP')
        assert (md.get('specialized') or {}).get(off) == 'scmp:eq', md
        assert same('ab', 'ab') is True and same('ab', 'ac') is False and same('', '') is True
        md = drive_to_optimized(differ, 'ab', 'ac')
        off = next(i.offset for i in dis.get_instructions(differ) if i.opname == 'COMPARE_OP')
        assert (md.get('specialized') or {}).get(off) == 'scmp:ne', md
        assert differ('ab', 'ac') is True and differ('ab', 'ab') is False
        # the guard misses: an int pair, a mixed pair, a str subclass with its own __eq__ - the generic compare
        assert same(1, 1) is True and same('1', 1) is False and same(sub('x'), 'y') is True
        assert differ(2, 3) is True
        # check.equal's body splices: no deopt over 200 calls, the raise still the interpreter's
        md = drive_to_optimized(guarded, 'k', 'k')
        for _ in range(8):
            if md.get('inlined'):
                break
            for _ in range(100):
                guarded('k', 'k')
            wait_jit_idle()
            md = dict(get_compiled_metadata(guarded) or {})
        assert md.get('inlined'), md
        base = get_code_state(guarded)['deopts']
        for _ in range(200):
            assert guarded('k', 'k') == 'k'
        assert get_code_state(guarded)['deopts'] == base
        try:
            guarded('k', 'j')
        except ValueError:
            pass
        else:
            raise AssertionError('check.equal did not raise')
