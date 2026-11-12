"""
The emitted code's names and comments (docs/47). A compiled function's symbol names its tier, qualname, file and line;
PAAL_COMMENTS=1 annotates the IL - a header, each bytecode instruction's offset, name and source line, an inlined body's
instructions marked, the names of the addresses called - and pyqbe carries those comments into the asm beside their
blocks' labels. A diagnostics switch only: the machine code must be byte-identical with comments on or off, which is
checked here on every composition program, for both arches.
"""
import re

import pytest

from .. import get_compiled_metadata
from ..baseline.codegen import codegen
from ..baseline.codegen import sym_name
from ..feedback import FeedbackBuffer
from ..feedback import feedback_of
from ..mir.backend import assemble
from ..mir.backend import qbe_to_asm
from ..mir.nodes import Block
from ..mir.nodes import Comment
from ..mir.nodes import Function
from ..mir.render import render_function
from ..runtime import _RUNTIME
from ..targets import Target
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle
from ..tools import bench


##


def _callee_feedback(code) -> FeedbackBuffer | None:  # noqa: ANN001
    return feedback_of(get_compiled_metadata(code))


def _compile(fn, arch: str, monkeypatch: pytest.MonkeyPatch, *, comments: bool):  # noqa: ANN001, ANN202
    if comments:
        monkeypatch.setenv('PAAL_COMMENTS', '1')
    else:
        monkeypatch.delenv('PAAL_COMMENTS', raising=False)
    return codegen(
        fn.__code__, target=Target(arch, 'linux'), registers=True, specialize=feedback_of(get_compiled_metadata(fn)),
        callee_feedback=_callee_feedback, resolve_code=_RUNTIME._resolve_code,  # noqa: SLF001
    )


def _uncommented(fn: Function) -> Function:
    # the same function with its comments taken out (and nothing to name addresses with)
    meta = {k: v for k, v in fn.meta.items() if k not in ('comments', 'symbols')}
    out = Function(fn.name, fn.ret, list(fn.params), meta=meta)
    out.blocks = [
        Block(b.label, [i for i in b.insts if not isinstance(i, Comment)], b.term, cold=b.cold) for b in fn.blocks]
    return out


def _normalized(il: str) -> str:
    # comments out, and every large number (an address: each compile allocates its own cells) one token
    return re.sub(r'-?\d{6,}', 'N', re.sub(r'\s*#[^\n]*', '', il))


@pytest.mark.parametrize('name', sorted(bench.SUITES['game']))
def test_comments_never_change_the_code(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    # Two compiles never match byte for byte - each bakes its own cache cells' addresses - so in two parts: the MIR
    # passes give the same IL (addresses aside) with comments or without, and the same MIR assembles to the same bytes
    # with its comments or without (pyqbe and pyasm never see them as code).
    if not native_backend():
        pytest.skip('no native backend for this arch (the feedback is recorded natively)')
    src, arg = bench.SUITES['game'][name]
    fn, a = bench._make(src, arg)  # noqa: SLF001
    with jit_session(threshold=1, specialize=True):
        bench._wait(fn, kind='optimized', arg=a)  # noqa: SLF001
        # (the two compiles must read the same world: a callee the compile thread lands between them - its state
        # pinned by a known call in one and not the other - is a different plan, comments or no comments. Seen only
        # with the machine loaded, when the queue is still draining here.)
        assert wait_jit_idle(timeout=120.0)
        for arch in ('amd64', 'arm64'):
            plain = _compile(fn, arch, monkeypatch, comments=False)
            noted = _compile(fn, arch, monkeypatch, comments=True)
            assert '#' not in render_function(plain.mir)
            assert _normalized(render_function(plain.mir)) == _normalized(render_function(noted.mir)), (name, arch)
            assert assemble(noted.mir, arch) == assemble(_uncommented(noted.mir), arch), (name, arch)


def test_the_il_and_asm_are_annotated(monkeypatch: pytest.MonkeyPatch) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch (the feedback is recorded natively)')
    ns: dict = {}
    exec(compile('def leaf(x):\n    return x + 1\n'  # noqa: S102
                 'def work(xs):\n    s = 0\n    for x in xs:\n        s += leaf(x)\n    return s\n',
                 '/somewhere/notes_demo.py', 'exec'), ns)
    work = ns['work']
    with jit_session(threshold=1, specialize=True):
        for _ in range(60):
            ns['leaf'](1)
        bench._wait(work, kind='optimized', arg=[1, 2, 3])  # noqa: SLF001
        assert sym_name(work.__code__, 'opt') == 'paal_opt_work__notes_demo_L3'
        for arch, marker in (('amd64', '#'), ('arm64', '//')):
            cg = _compile(work, arch, monkeypatch, comments=True)
            il = render_function(cg.mir)
            assert il.startswith('function l $paal_opt_work__notes_demo_L3(')
            assert f'# paal opt work  /somewhere/notes_demo.py:3  ({arch})' in il
            assert '# 10 FOR_ITER to L2  (line 5)' in il
            if (get_compiled_metadata(work) or {}).get('inlined'):
                assert '# [inline leaf] 6 BINARY_OP +  (line 2)' in il
            assert '  # paal_' in il  # a helper's address, named
            asm = qbe_to_asm(il, arch, comments=True)
            assert f'\t{marker} 10 FOR_ITER to L2  (line 5)' in asm
            assert f'\t{marker} paal opt work' in asm
            assert '10 FOR_ITER' not in qbe_to_asm(il, arch)  # (off: the IL's comments are dropped, as qbe does)
