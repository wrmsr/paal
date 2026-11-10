"""
The diagnostics switches (docs/50): one record read from PAAL_DIAG (a JSON object or a comma list), the older
PAAL_DUMP / PAAL_COMMENTS folded in; and the attribute-miss counter, which counts the LOAD_ATTR sites that take the
generic path per (code, offset) - an instance whose inline values were detached into a real dict misses its cache on
every read, invisibly otherwise.
"""
import pytest

from .. import diag
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend


##


def test_parsing() -> None:
    assert diag.parse('') == diag.Diagnostics()
    assert diag.parse('comments') == diag.Diagnostics(comments=True)
    assert diag.parse('comments, attr_misses') == diag.Diagnostics(comments=True, attr_misses=True)
    assert diag.parse('dump=asm') == diag.Diagnostics(dump_asm=True)
    assert diag.parse('dump=3') == diag.Diagnostics(dump_il=True, dump_asm=True)
    assert diag.parse('{"dump": "il,asm", "comments": true}') == diag.Diagnostics(
        dump_il=True, dump_asm=True, comments=True)
    assert diag.parse('{"attr_misses": 1, "comments": "off"}') == diag.Diagnostics(attr_misses=True)
    with pytest.raises(ValueError, match='unknown switch'):
        diag.parse('verbose')
    with pytest.raises(ValueError, match='dump takes'):
        diag.parse('dump=everything')


def test_the_older_variables_fold_in() -> None:
    assert diag.read({'PAAL_DUMP': '2'}) == diag.Diagnostics(dump_asm=True)
    assert diag.read({'PAAL_DUMP': '3', 'PAAL_COMMENTS': '1'}) == diag.Diagnostics(
        dump_il=True, dump_asm=True, comments=True)
    assert diag.read({'PAAL_COMMENTS': '0'}) == diag.Diagnostics()
    assert diag.read({'PAAL_DIAG': 'attr_misses', 'PAAL_COMMENTS': '1'}) == diag.Diagnostics(
        comments=True, attr_misses=True)
    assert not diag.read({}).any


# (no carried loop: inside one, a cache miss deopts to the interpreter instead - that shows in the deopt counter)
_SRC = """
class P:
    def __init__(self, x):
        self.x = x

def read_x(ps):
    out = []
    for p in ps:
        out.append(p.x)
    return sum(out)
"""


def test_the_attribute_miss_counter(monkeypatch: pytest.MonkeyPatch) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    ns: dict = {}
    exec(compile(_SRC, '<diag_misses>', 'exec'), ns)  # noqa: S102
    inline = [ns['P'](i) for i in range(20)]
    detached = [ns['P'](i) for i in range(20)]
    for p in detached:
        p.__dict__ = {'x': p.x}  # a dict assigned: the inline values are given up for it (a new key alone would not)
    monkeypatch.setenv('PAAL_DIAG', 'attr_misses')
    with jit_session(threshold=1, specialize=True):
        md = drive_to_optimized(ns['read_x'], inline)
        assert md.get('attr_cache'), md
        diag.attr_misses(reset=True)
        for _ in range(10):
            assert ns['read_x'](inline) == 190
        misses = [m for m in diag.attr_misses() if m.qualname == 'read_x']
        assert misses == [], misses  # the inline-values instances hit
        for _ in range(10):
            assert ns['read_x'](detached) == 190
        misses = [m for m in diag.attr_misses() if m.qualname == 'read_x']
        assert len(misses) == 1, misses
        (m,) = misses
        assert (m.name, m.cached, m.misses) == ('x', True, 200)
        assert m.offset in md['attr_cache']
        assert m.filename == '<diag_misses>' and m.line == 9


def test_counting_is_off_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    monkeypatch.delenv('PAAL_DIAG', raising=False)
    ns: dict = {}
    exec(compile(_SRC, '<diag_off>', 'exec'), ns)  # noqa: S102
    detached = [ns['P'](i) for i in range(20)]
    for p in detached:
        p.__dict__ = {'x': p.x}
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(ns['read_x'], detached)
        diag.attr_misses(reset=True)
        for _ in range(10):
            ns['read_x'](detached)
        assert [m for m in diag.attr_misses() if m.qualname == 'read_x'] == []
