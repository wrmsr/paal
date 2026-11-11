"""
A getter or method from another module splices in its reader (docs/54): its global reads resolve in its own
module's dicts, pinned with the plan - not in the reader's frame's - and the guard compares the function's dicts with
the plan's. Rebinding the global is seen (the cell holds the entry, not the value); deleting it is the NameError the
interpreter raises.
"""
import dis

import pytest

from .. import _rt
from .. import diag
from .. import get_code_state
from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import wait_jit_idle


_MODULE_B = """
LIMIT = 10

class Box:
    def __init__(self, n):
        self.n = n

    @property
    def over(self):          # reads this module's LIMIT
        return self.n > LIMIT

    def scaled(self, k):     # a method reading it too
        return self.n * k + LIMIT
"""

_MODULE_A = """
def read(b):
    return b.over

def call(b, k):
    return b.scaled(k)
"""


def _generic_reads(code, offset: int) -> int:  # noqa: ANN001
    return sum(m[5] for m in diag.attr_misses() if m[0] == code.co_qualname and m[3] == offset)


def test_a_getter_from_another_module_splices_in_its_reader() -> None:
    mod_b: dict = {'__builtins__': __builtins__}
    exec(compile(_MODULE_B, '<module-b>', 'exec'), mod_b)  # noqa: S102
    mod_a: dict = {'__builtins__': __builtins__}
    exec(compile(_MODULE_A, '<module-a>', 'exec'), mod_a)  # noqa: S102
    assert mod_a is not mod_b
    read, call, box = mod_a['read'], mod_a['call'], mod_b['Box'](12)
    read_off = next(i.offset for i in dis.get_instructions(read) if i.opname == 'LOAD_ATTR')
    with jit_session(threshold=1, specialize=True):
        md = drive_to_optimized(read, box)
        for _ in range(8):
            if md.get('properties'):
                break
            for _ in range(100):
                read(box)
            wait_jit_idle()
            md = dict(get_compiled_metadata(read) or {})
        assert md.get('properties') == (read_off,), md
        md2 = drive_to_optimized(call, box, 3)
        for _ in range(8):
            if md2.get('inlined'):
                break
            for _ in range(100):
                call(box, 3)
            wait_jit_idle()
            md2 = dict(get_compiled_metadata(call) or {})
        assert md2.get('inlined'), md2
        # the splices hit: no generic read at the site, no deopt, over 200 calls (after one call each, which fills
        # the bodies' cells - an empty cell is a miss, refilled, and that read's inline deopt)
        read(box)
        call(box, 3)
        _rt.set_diagnostics(attr_misses=True)
        _rt.get_attr_misses(True)
        base = get_code_state(read)['deopts'], get_code_state(call)['deopts']
        for _ in range(200):
            assert read(box) is True
            assert call(box, 3) == 46
        assert _generic_reads(read.__code__, read_off) == 0
        _rt.set_diagnostics(attr_misses=False)
        assert (get_code_state(read)['deopts'], get_code_state(call)['deopts']) == base
        # the global rebound in ITS module: seen through the cell (the entry is the same, the value new)
        mod_b['LIMIT'] = 20
        assert read(box) is False and call(box, 3) == 56
        # and deleted: the NameError the interpreter raises, from the getter's frame
        del mod_b['LIMIT']
        with pytest.raises(NameError, match='LIMIT'):
            read(box)
        with pytest.raises(NameError, match='LIMIT'):
            call(box, 3)
        mod_b['LIMIT'] = 10
        assert read(box) is True and call(box, 3) == 46
