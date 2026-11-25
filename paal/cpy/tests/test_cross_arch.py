"""
The runtime ops expand to plain QBE IL, so every target backend must accept what they expand to. Only the native arch
can run the code here, but both arm64 (linux and darwin, which share qbe's arm64 backend) and amd64 must compile and
assemble it: this pushes a corpus of real functions through lowering, the cpy passes and expansion (both refcount
levels), qbe and asm for each arch.
"""
import collections
import threading
import types
import typing as ta

import pytest

from ... import _rt
from ...bytecode.decoding import UnsupportedError
from ...bytecode.decoding import decode
from ...codeinfo import CodeInfo
from ...mir.backend import assemble
from ...rote.lowering import lower
from ...symbols import SymbolTable
from ...targets import Target
from ..pipeline import legalize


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


def _test_corpora() -> list:
    # the exception / with / debugger / introspection corpora: landing pads, tagged lasti (sar), LOAD_SPECIAL,
    # WITH_EXCEPT_START, RERAISE 1/2, the post-call and back-edge debugger checks
    from ...tests import test_debugging  # noqa: PLC0415
    from ...tests import test_exceptions  # noqa: PLC0415
    from ...tests import test_introspection  # noqa: PLC0415

    return [
        v
        for m in (test_exceptions, test_debugging, test_introspection)
        for v in vars(m).values()
        if isinstance(v, types.FunctionType) and v.__module__ == m.__name__ and not v.__name__.startswith('test_')
    ]


def _compile(fn: ta.Any, arch: str, inline_refcounts: bool) -> bytes:
    code = fn.__code__
    ci = CodeInfo.from_raw(_rt.get_code_info(code))
    helpers = SymbolTable(_rt.get_helper_addrs())
    decoded = decode(code, refuse_instrumented=False)
    ir = lower(decoded, nlocalsplus=ci.nlocalsplus, helpers=helpers, consts=code.co_consts, names=code.co_names)
    mir = legalize(ir, helpers, inline_refcounts=inline_refcounts)
    return assemble(mir, Target(arch, 'linux').arch)


@pytest.mark.parametrize('arch', ['arm64', 'amd64'])
@pytest.mark.parametrize('inline_refcounts', [False, True])
def test_exception_and_debugger_corpora_compile_for_every_arch(arch: str, inline_refcounts: bool) -> None:
    fns = _test_corpora()
    for fn in fns:
        assert len(_compile(fn, arch, inline_refcounts)) > 0, fn.__name__
    assert len(fns) >= 30


@pytest.mark.parametrize('arch', ['arm64', 'amd64'])
@pytest.mark.parametrize('inline_refcounts', [False, True])
def test_corpus_compiles_for_every_arch(arch: str, inline_refcounts: bool) -> None:
    compiled = 0
    for fn in _CORPUS:
        try:
            code = _compile(fn, arch, inline_refcounts)
        except UnsupportedError:
            continue
        assert len(code) > 0
        compiled += 1
    assert compiled >= 4
