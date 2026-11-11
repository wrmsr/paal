"""
A deopt storm names its site (docs/53).

A site specialized on compact ints that meets two big ints deopts on every run; cold-path pruning cannot fix a hot-path
guard. The extension counts each deopt at the instruction the interpreter resumed at, and the storm's recompile drops
that instruction's specialization - the deopts stop and the results are the interpreter's.
"""
import dis

from .. import get_code_state
from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import wait_jit_idle


_SRC = """
def diff(x, y):
    return x - y
"""


def test_a_storming_int_site_is_despecialized() -> None:
    ns: dict = {}
    exec(compile(_SRC, '<storm>', 'exec'), ns)  # noqa: S102
    diff = ns['diff']
    off = next(i.offset for i in dis.get_instructions(diff) if i.opname == 'BINARY_OP')
    with jit_session(threshold=1, specialize=True):
        md = drive_to_optimized(diff, 5, 3)  # trained on small ints: the subtraction specialized on compact ints
        assert off in (md.get('specialized') or {}), md
        big = 10 ** 18
        for _ in range(200):  # each a deopt: the storm (64) asks for the recompile
            assert diff(big + 7, big) == 7
        for _ in range(8):
            wait_jit_idle()
            md = dict(get_compiled_metadata(diff) or {})
            if md.get('despecialized'):
                break
            for _ in range(100):
                diff(big + 7, big)
        assert md.get('despecialized') == (off,), md
        assert md.get('storms') == 1 and off not in (md.get('specialized') or {}), md
        assert get_code_state(diff)['deopt_sites'].get(off, 0) >= 64
        base = get_code_state(diff)['deopts']
        for _ in range(300):
            assert diff(big + 7, big) == 7
            assert diff(5, 3) == 2
        assert get_code_state(diff)['deopts'] == base  # generic again: no deopt, and no further recompile
        assert get_code_state(diff)['state'] == 'READY'
