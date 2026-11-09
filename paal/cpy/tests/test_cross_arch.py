"""
The runtime ops expand to plain QBE IL, so every target backend must accept what they expand to. Only the native arch
can run the code here, but both arm64 (linux and darwin, which share pyqbe's arm64 backend) and amd64 must compile and
assemble it: this pushes a corpus of real functions through lowering, the cpy passes and expansion (both refcount
levels), pyqbe and pyasm for each arch.
"""
import collections
import threading

import pytest

from ...baseline.codegen import codegen
from ...baseline.frontend import UnsupportedError
from ...targets import Target


def _glue(xs, d, k):  # noqa: ANN001, ANN202
    out = []
    t = 0
    for o in xs:
        if o is not None and o.qty > 0:
            out.append(o.sku)
            t += o.qty * o.price
    v = d.get(k)
    return out, t, v, not out, -t


def _branches(a, b):  # noqa: ANN001, ANN202
    if a < b:
        return a - b
    elif a == b:
        return None
    try:
        return a // b
    except ZeroDivisionError:
        return 0


_CORPUS = [
    _glue,
    _branches,
    threading.Condition.wait,
    threading.Thread.__init__,
    collections.Counter.most_common,
]


@pytest.mark.parametrize('arch', ['arm64', 'amd64'])
@pytest.mark.parametrize('inline_refcounts', [False, True])
def test_corpus_compiles_for_every_arch(arch: str, inline_refcounts: bool) -> None:
    compiled = 0
    for fn in _CORPUS:
        try:
            cg = codegen(fn.__code__, target=Target(arch, 'linux'), inline_refcounts=inline_refcounts)
        except UnsupportedError:
            continue
        assert len(cg.code) > 0
        compiled += 1
    assert compiled >= 4
