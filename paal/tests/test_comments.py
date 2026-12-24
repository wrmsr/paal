"""
The emitted code's names and comments (docs/47). A compiled function's symbol names its tier, qualname, file and line;
PAAL_COMMENTS=1 annotates the IL - a header, each bytecode instruction's offset, name and source line, the names of
the addresses called - and qbe carries those comments into the asm beside their blocks' labels. A diagnostics switch
only: the machine code must be byte-identical with comments on or off, which is checked here on every composition
program, for both arches.
"""
import re

import pytest

from .. import _rt
from .. import get_compiled_metadata
from ..bytecode.naming import bytecode_notes
from ..bytecode.naming import sym_name
from ..cpy.pipeline import legalize
from ..hir.lowering.inputs import LowerOptions
from ..hir.lowering.inputs import LowerTarget
from ..hir.lowering.mirlowering import Lowerer
from ..hir.runtime.compiling import INLINE_REFCOUNTS
from ..hir.runtime.compiling import build_graph
from ..hir.runtime.compiling import made_from
from ..mir.backend import assemble
from ..mir.backend import qbe_to_asm
from ..mir.nodes import Block
from ..mir.nodes import Comment
from ..mir.nodes import Function
from ..mir.render import render_function
from ..runtime import _RUNTIME
from ..symbols import SymbolTable
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle
from ..tools.bench import bench


##


def _compile_mir(fn, arch: str, monkeypatch: pytest.MonkeyPatch, *, comments: bool) -> Function:  # noqa: ANN001
    if comments:
        monkeypatch.setenv('PAAL_COMMENTS', '1')
    else:
        monkeypatch.delenv('PAAL_COMMENTS', raising=False)
    md = get_compiled_metadata(fn)
    assert md is not None
    code = fn.__code__
    made = made_from(md, resolve_code=_RUNTIME.resolve_code)
    graph = build_graph(code, made)
    helpers = SymbolTable(_rt.get_helper_addrs())
    lowerer = Lowerer(
        LowerTarget(graph=graph, code=code, helpers=helpers, name=sym_name(code, made.tier.kind)),
        LowerOptions(
            notes=bytecode_notes(code) if comments else None,
            header=(
                f'jit {made.tier.kind} {code.co_qualname}  {code.co_filename}:{code.co_firstlineno}  ({arch})'
            ) if comments else None,
            site_plans=made.site_plans,
        ),
    )
    mir = legalize(lowerer.lower(), helpers, inline_refcounts=INLINE_REFCOUNTS)
    if comments:
        mir.meta['symbols'] = {addr: name for name, addr in helpers.items()}
    return mir


def _uncommented(fn: Function) -> Function:
    meta = {k: v for k, v in fn.meta.items() if k not in ('comments', 'symbols')}
    out = Function(fn.name, fn.ret, list(fn.params), meta=meta)
    out.blocks = [
        Block(b.label, [i for i in b.insts if not isinstance(i, Comment)], b.term, cold=b.cold) for b in fn.blocks]
    return out


def _normalized(il: str) -> str:
    return re.sub(r'-?\d{6,}', 'N', re.sub(r'\s*#[^\n]*', '', il))


@pytest.mark.parametrize('name', sorted(bench.SUITES['game']))
def test_comments_never_change_the_code(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    src, arg = bench.SUITES['game'][name]
    fn, a = bench._make(src, arg)  # noqa: SLF001
    with jit_session(threshold=1):
        bench._wait(fn, kind='hir', arg=a)  # noqa: SLF001
        assert wait_jit_idle(timeout=120.0)
        for arch in ('amd64', 'arm64'):
            plain = _compile_mir(fn, arch, monkeypatch, comments=False)
            noted = _compile_mir(fn, arch, monkeypatch, comments=True)
            assert '#' not in render_function(plain)
            assert _normalized(render_function(plain)) == _normalized(render_function(noted)), (name, arch)
            assert assemble(noted, arch) == assemble(_uncommented(noted), arch), (name, arch)


def test_the_il_and_asm_are_annotated(monkeypatch: pytest.MonkeyPatch) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    ns: dict = {}
    exec(compile('def leaf(x):\n    return x + 1\n'  # noqa: S102
                 'def work(xs):\n    s = 0\n    for x in xs:\n        s += leaf(x)\n    return s\n',
                 '/somewhere/notes_demo.py', 'exec'), ns)
    work = ns['work']
    with jit_session(threshold=1):
        for _ in range(60):
            ns['leaf'](1)
        bench._wait(work, kind='hir', arg=[1, 2, 3])  # noqa: SLF001
        assert sym_name(work.__code__, 'hir') == 'jit_hir_work__notes_demo_L3'
        for arch, marker in (('amd64', '#'), ('arm64', '//')):
            mir = _compile_mir(work, arch, monkeypatch, comments=True)
            il = render_function(mir)
            assert il.startswith('function l $jit_hir_work__notes_demo_L3(')
            assert f'# jit hir work  /somewhere/notes_demo.py:3  ({arch})' in il
            assert 'FOR_ITER' in il
            assert ('\t# ll_' in il) or ('\t# rt_' in il) or ('\t# hir_' in il)
            asm = qbe_to_asm(il, arch, comments=True)
            assert f'\t{marker} jit hir work' in asm
            assert 'jit hir work' not in qbe_to_asm(il, arch)
