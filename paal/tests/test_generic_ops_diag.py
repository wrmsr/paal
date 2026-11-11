"""
The generic-op census (docs/54): under PAAL_DIAG=generic_ops every generic lowering of optimized code counts its
site, read back per (function, offset, opcode) - the instrument for the diffuse remainder. Off, nothing is counted.
"""
import dis

import pytest

from .. import diag
from ..testing import drive_to_optimized
from ..testing import jit_session


_SRC = """
def has(d, k):
    return k in d          # CONTAINS_OP: no specialization - the generic lowering

def mod(a, b):
    return a % b
"""


def test_generic_sites_are_counted_under_the_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    ns: dict = {}
    exec(compile(_SRC, '<generic-ops>', 'exec'), ns)  # noqa: S102
    has, mod = ns['has'], ns['mod']
    contains_off = next(i.offset for i in dis.get_instructions(has) if i.opname == 'CONTAINS_OP')
    monkeypatch.setenv('PAAL_DIAG', 'generic_ops')
    assert diag.get().generic_ops
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(has, {'a': 1}, 'a')
        drive_to_optimized(mod, 'x%sy', 7)
        diag.generic_ops(reset=True)
        for _ in range(50):
            assert has({'a': 1}, 'a') is True
            assert mod('n=%d', 3) == 'n=3'
        rows = diag.generic_ops()
    by_site = {(g.qualname, g.offset): g for g in rows}
    contains = by_site[('has', contains_off)]
    assert contains.opname == 'CONTAINS_OP' and contains.runs == 50
    assert any(g.qualname == 'mod' and g.opname == 'BINARY_OP' and g.runs == 50 for g in rows)
    # and off: code compiled without the switch counts nothing
    monkeypatch.delenv('PAAL_DIAG')
    assert not diag.get().generic_ops
    ns2: dict = {}
    exec(compile(_SRC, '<generic-ops-off>', 'exec'), ns2)  # noqa: S102
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(ns2['has'], {'a': 1}, 'a')
        diag.generic_ops(reset=True)
        for _ in range(20):
            ns2['has']({'a': 1}, 'a')
        assert not [g for g in diag.generic_ops() if g.filename == '<generic-ops-off>']
