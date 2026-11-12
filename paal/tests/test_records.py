"""
The ways a function goes from paal through pyqbe to pyasm say the same thing: IL text through pyqbe's parser or IL
records straight to its Builder (docs/56), and asm text through pyasm's text frontend or pyqbe's asm emitters driving
pyasm's assemblers (docs/57). For real compiles of every bench program, baseline and optimized, for both arches, with
comments and without: the records are exactly what pyqbe's parser reads from the text, they render to text the parser
reads back to the same records, the asm (comments and all) is identical either way, and so is the machine code by
every route.
"""
import io

import pytest

from .. import get_compiled_metadata
from ..baseline.codegen import codegen
from ..feedback import feedback_of
from ..mir.backend import assemble
from ..mir.backend import qbe_to_asm
from ..mir.backend import qbe_to_code
from ..mir.backend import records_to_asm
from ..mir.backend import records_to_code
from ..mir.render import render_function
from ..mir.render import render_records
from ..mir.textstage import assemble_asm
from ..pyqbe import il
from ..pyqbe.parse import parse_records
from ..runtime import _RUNTIME
from ..targets import Target
from ..testing import jit_session
from ..testing import native_backend
from ..tools import bench


##


def _callee_feedback(code):
    return feedback_of(get_compiled_metadata(code))


def _mir(fn, arch, monkeypatch, *, comments, optimized):
    if comments:
        monkeypatch.setenv('PAAL_COMMENTS', '1')
    else:
        monkeypatch.delenv('PAAL_COMMENTS', raising=False)
    if not optimized:
        return codegen(fn.__code__, target=Target(arch, 'linux'), refuse_instrumented=False).mir
    return codegen(
        fn.__code__, target=Target(arch, 'linux'), registers=True, specialize=feedback_of(get_compiled_metadata(fn)),
        callee_feedback=_callee_feedback, resolve_code=_RUNTIME._resolve_code,  # noqa: SLF001
    ).mir


def _check_records(mir, label):
    recs = render_records(mir)
    assert parse_records(io.StringIO(render_function(mir))) == recs, label
    assert parse_records(io.StringIO(il.render(recs))) == recs, label
    return recs


def _check_asm(mir, recs, arch, label):
    comments = bool(mir.meta.get('comments'))
    asm = records_to_asm(recs, arch, comments=comments)
    assert asm == qbe_to_asm(render_function(mir), arch, comments=comments), label
    # the code: through the asm text and pyasm's text frontend, and through pyqbe's asm emitters from records and text
    code = assemble_asm(asm, arch, want_asm=False).data
    assert records_to_code(recs, arch) == code, label
    assert qbe_to_code(render_function(mir), arch) == code, label


@pytest.mark.parametrize('name', sorted(bench.SUITES['all']))
def test_records_and_text_compile_the_same(name, monkeypatch):
    if not native_backend():
        pytest.skip('no native backend for this arch (the feedback is recorded natively)')
    src, arg = bench.SUITES['all'][name]
    fn, a = bench._make(src, arg)  # noqa: SLF001
    with jit_session(threshold=1, specialize=True):
        bench._wait(fn, kind='optimized', arg=a)  # noqa: SLF001
        for arch in ('amd64', 'arm64'):
            for optimized in (False, True):
                label = (name, arch, 'optimized' if optimized else 'baseline')
                # without comments the records are checked against the text; with them, the asm too - the comments'
                # placement reaches the asm, and the code is the same as without them (test_comments)
                _check_records(_mir(fn, arch, monkeypatch, comments=False, optimized=optimized), label)
                noted = _mir(fn, arch, monkeypatch, comments=True, optimized=optimized)
                _check_asm(noted, _check_records(noted, label), arch, label)
        assert assemble(noted, 'arm64') == assemble(noted, 'arm64', via_text=True), name


def test_a_dump_of_the_records_is_il_pyqbe_compiles_the_same():
    # the IL dump in the records path is il.render(records): fed back as text, the same code
    ns: dict = {}
    exec('def f(xs):\n    s = 0\n    for x in xs:\n        s += x * 2\n    return s\n', ns)  # noqa: S102
    mir = codegen(ns['f'].__code__, target=Target('arm64', 'linux'), refuse_instrumented=False).mir
    recs = render_records(mir)
    for arch in ('amd64', 'arm64'):
        assert qbe_to_asm(il.render(recs), arch) == records_to_asm(recs, arch)
