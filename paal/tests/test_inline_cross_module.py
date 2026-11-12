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


_FUNCS_B = """
LIMIT = 10

def over(n):                 # a plain function reading this module's LIMIT
    return n > LIMIT

class Checks:
    def at_most(self, n, k=3):
        return n <= LIMIT * k

at_most = Checks().at_most   # a bound method, re-exported as a module global (the check module's idiom)
"""

_FUNCS_A = """
import funcs_b

def is_over(n):
    return funcs_b.over(n)

def fits(n):
    return funcs_b.at_most(n)

def through(fn, n):
    return fn(n)
"""


def test_a_function_from_another_module_splices_in_its_caller() -> None:
    # (docs/62) a CALL site's feedback names its callee by code, so the body's dicts are those of some function over
    # that code - guarded against the function called. Before this the guard required the callee's globals to be
    # the caller's frame's: across modules it never held, and every such call was a call.
    import sys  # noqa: PLC0415
    import types  # noqa: PLC0415

    mod_b = types.ModuleType('funcs_b')
    exec(compile(_FUNCS_B, '<funcs-b>', 'exec'), mod_b.__dict__)  # noqa: S102
    sys.modules['funcs_b'] = mod_b
    try:
        mod_a: dict = {'__builtins__': __builtins__}
        exec(compile(_FUNCS_A, '<funcs-a>', 'exec'), mod_a)  # noqa: S102
        is_over, fits, through = mod_a['is_over'], mod_a['fits'], mod_a['through']
        over_code, at_most_code = mod_b.over.__code__, mod_b.Checks.at_most.__code__
        with jit_session(threshold=1, specialize=True, call_stats=True):
            for fn in (is_over, fits):
                md = drive_to_optimized(fn, 12)
                for _ in range(8):
                    if md.get('inlined'):
                        break
                    for _ in range(100):
                        fn(12)
                    wait_jit_idle()
                    md = dict(get_compiled_metadata(fn) or {})
                assert md.get('inlined'), md
            is_over(12)
            fits(12)  # (one call each fills the bodies' cells)
            entries = get_code_state(over_code)['native_calls'], get_code_state(at_most_code)['native_calls']
            deopts = get_code_state(is_over)['deopts'], get_code_state(fits)['deopts']
            for _ in range(200):
                assert is_over(12) is True and is_over(3) is False
                assert fits(30) is True and fits(31) is False
            assert (get_code_state(over_code)['native_calls'], get_code_state(at_most_code)['native_calls']) == entries
            assert (get_code_state(is_over)['deopts'], get_code_state(fits)['deopts']) == deopts
            # the global rebound in ITS module is seen; deleted, it is the interpreter's NameError
            mod_b.__dict__['LIMIT'] = 20
            assert is_over(12) is False and fits(60) is True
            del mod_b.__dict__['LIMIT']
            with pytest.raises(NameError, match='LIMIT'):
                is_over(12)
            with pytest.raises(NameError, match='LIMIT'):
                fits(12)
            mod_b.__dict__['LIMIT'] = 10
            assert is_over(12) is True and fits(31) is False

            # a function over the same code in OTHER dicts, at a site that spliced the first: the guard compares
            # dicts, so this one is called - and reads its own LIMIT
            md = drive_to_optimized(through, mod_b.over, 12)
            for _ in range(8):
                if md.get('inlined'):
                    break
                for _ in range(100):
                    through(mod_b.over, 12)
                wait_jit_idle()
                md = dict(get_compiled_metadata(through) or {})
            assert md.get('inlined'), md
            other = types.FunctionType(over_code, {'__builtins__': __builtins__, 'LIMIT': 100})
            for _ in range(50):
                assert through(mod_b.over, 12) is True
                assert through(other, 12) is False
                assert through(other, 101) is True
    finally:
        del sys.modules['funcs_b']
