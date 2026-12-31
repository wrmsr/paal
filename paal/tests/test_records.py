"""
The ways a function goes from paal through qbe to asm say the same thing: IL text through qbe's parser or IL
records straight to its Builder (docs/56), and asm text through asm's text frontend or qbe's asm emitters driving
asm's assemblers (docs/57). For real compiles of every bench program, for both arches, with comments and without:
the records are exactly what qbe's parser reads from the text, they render to text the parser reads back to the same
records, the asm (comments and all) is identical either way, and so is the machine code by every route.
"""
import io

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
from ..hir.runtime.compiling import Inputs
from ..hir.runtime.compiling import build_graph
from ..hir.runtime.compiling import made_from
from ..hir.runtime.tiers import ENTRY
from ..mir.backend import assemble
from ..mir.backend import qbe_to_asm
from ..mir.backend import qbe_to_code
from ..mir.backend import records_to_asm
from ..mir.backend import records_to_code
from ..mir.render import render_function
from ..mir.render import render_records
from ..mir.stage import assemble_asm
from ..qbe.frontend import il
from ..qbe.frontend.parse import parse_records
from ..runtime import _RUNTIME
from ..symbols import SymbolTable
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle
from ..tools.bench import bench


##


def _mir(fn, arch, monkeypatch, *, comments, optimized):  # noqa: ANN001, ANN202
    if comments:
        monkeypatch.setenv('PAAL_COMMENTS', '1')
    else:
        monkeypatch.delenv('PAAL_COMMENTS', raising=False)
    code = fn.__code__
    if optimized:
        md = get_compiled_metadata(fn)
        assert md is not None
        made = made_from(md, resolve_code=_RUNTIME.resolve_code)
    else:
        made = Inputs(tier=ENTRY)
    graph = build_graph(code, made)
    helpers = SymbolTable(_rt.get_helper_addrs())
    lowerer = Lowerer(
        LowerTarget(graph=graph, code=code, helpers=helpers, name=sym_name(code, made.tier.kind)),
        LowerOptions(
            notes=bytecode_notes(code) if comments else None,
            header=(
                f'paal {made.tier.kind} {code.co_qualname}  {code.co_filename}:{code.co_firstlineno}  ({arch})'
            ) if comments else None,
            site_plans=made.site_plans,
        ),
    )
    mir = legalize(lowerer.lower(), helpers, inline_refcounts=INLINE_REFCOUNTS if optimized else False)
    if comments:
        mir.meta['symbols'] = {addr: name for name, addr in helpers.items()}
    return mir


def _check_records(mir, label):  # noqa: ANN001, ANN202
    recs = render_records(mir)
    assert parse_records(io.StringIO(render_function(mir))) == recs, label
    assert parse_records(io.StringIO(il.render(recs))) == recs, label
    return recs


def _check_asm(mir, recs, arch, label):  # noqa: ANN001, ANN202
    comments = bool(mir.meta.get('comments'))
    asm = records_to_asm(recs, arch, comments=comments)
    assert asm == qbe_to_asm(render_function(mir), arch, comments=comments), label
    code = assemble_asm(asm, arch, want_asm=False).data
    assert records_to_code(recs, arch) == code, label
    assert qbe_to_code(render_function(mir), arch) == code, label


@pytest.mark.parametrize('name', sorted(bench.SUITES['all']))
def test_records_and_text_compile_the_same(name, monkeypatch):  # noqa: ANN001
    if not native_backend():
        pytest.skip('no native backend for this arch')
    src, arg = bench.SUITES['all'][name]
    fn, a = bench._make(src, arg)  # noqa: SLF001
    with jit_session(threshold=1):
        bench._wait(fn, kind='hir', arg=a)  # noqa: SLF001
        for arch in ('amd64', 'arm64'):
            for optimized in (False, True):
                label = (name, arch, 'hir' if optimized else 'hir_first')
                _check_records(_mir(fn, arch, monkeypatch, comments=False, optimized=optimized), label)
                noted = _mir(fn, arch, monkeypatch, comments=True, optimized=optimized)
                _check_asm(noted, _check_records(noted, label), arch, label)
        assert assemble(noted, 'arm64') == assemble(noted, 'arm64', via_text=True), name


def test_a_dump_of_the_records_is_il_qbe_compiles_the_same():  # noqa: ANN201
    ns: dict = {}
    exec('def f(xs):\n    s = 0\n    for x in xs:\n        s += x * 2\n    return s\n', ns)  # noqa: S102
    code = ns['f'].__code__
    graph = build_graph(code, Inputs(tier=ENTRY))
    helpers = SymbolTable(_rt.get_helper_addrs())
    mir = legalize(
        Lowerer(LowerTarget(graph=graph, code=code, helpers=helpers, name='f')).lower(),
        helpers,
        inline_refcounts=False,
    )
    recs = render_records(mir)
    assert render_function(mir) == il.render(recs)
    for arch in ('amd64', 'arm64'):
        assert qbe_to_asm(il.render(recs), arch) == records_to_asm(recs, arch)


def test_normal_hir_jit_compile_never_imports_text_parsers():  # noqa: ANN201
    import subprocess
    import sys

    script = """
import sys
from paal.hir.runtime.compiling import Inputs, compile_code
from paal.hir.runtime.tiers import ENTRY

def f(x):
    return x + 1

cc = compile_code(f.__code__, Inputs(tier=ENTRY))
assert cc.mem.size > 0
assert 'paal.qbe.frontend.parse' not in sys.modules
assert 'paal.asm.text.parsing' not in sys.modules
"""
    p = subprocess.run([sys.executable, '-c', script], capture_output=True, text=True, check=False)
    assert p.returncode == 0, p.stderr


def _big_float(x: float) -> float:
    acc = x
    for _ in range(1):
        acc = acc + 1.0
        acc = acc * 1.01
        acc = acc - 0.5
        acc = acc + 1.0
        acc = acc * 1.01
        acc = acc - 0.5
        acc = acc + 1.0
        acc = acc * 1.01
        acc = acc - 0.5
        acc = acc + 1.0
        acc = acc * 1.01
        acc = acc - 0.5
        acc = acc + 1.0
        acc = acc * 1.01
        acc = acc - 0.5
        acc = acc + 1.0
        acc = acc * 1.01
        acc = acc - 0.5
        acc = acc + 1.0
        acc = acc * 1.01
        acc = acc - 0.5
    return acc


def _big_float_default(x: float, bonus: float = 0.25) -> float:
    acc = x + bonus
    for _ in range(1):
        acc = acc + 1.0
        acc = acc * 1.01
        acc = acc - 0.5
        acc = acc + 1.0
        acc = acc * 1.01
        acc = acc - 0.5
        acc = acc + 1.0
        acc = acc * 1.01
        acc = acc - 0.5
        acc = acc + 1.0
        acc = acc * 1.01
        acc = acc - 0.5
        acc = acc + 1.0
        acc = acc * 1.01
        acc = acc - 0.5
        acc = acc + 1.0
        acc = acc * 1.01
        acc = acc - 0.5
        acc = acc + 1.0
        acc = acc * 1.01
        acc = acc - 0.5
    return acc


def _call_known_float(n: int) -> float:
    s = 0.0
    for i in range(n):
        s += _big_float(float(i))
    return s


def _call_bound_float(n: int) -> float:
    s = 0.0
    for i in range(n):
        s += _big_float_default(float(i))
    return s


def test_records_unboxed_float_direct_entries_false(monkeypatch):  # noqa: ANN001
    """
    Lowering a graph containing `CallKnown` or `CallBound` with `unboxed_sig != 0` and `Rep.FLOAT` under
    `LowerOptions(direct_entries=False)` must allocate `tcs_home` and compile identically via records and text.
    """

    if not native_backend():
        pytest.skip('no native backend for this arch')

    from ..hir.ir.ops import CallBound  # noqa: PLC0415
    from ..hir.ir.ops import CallKnown  # noqa: PLC0415
    from ..hir.ir.reps import Rep  # noqa: PLC0415

    with jit_session(threshold=2):
        for _ in range(30):
            _big_float(1.5)
            _big_float_default(1.5, 0.25)
        wait_jit_idle()
        for _ in range(30):
            _big_float(1.5)
            _big_float_default(1.5, 0.25)
        wait_jit_idle()
        assert _rt.state_unboxed_sig(_rt.code_state_addr(_big_float.__code__)) > 0
        assert _rt.state_unboxed_sig(_rt.code_state_addr(_big_float_default.__code__)) > 0

        for _ in range(30):
            _call_known_float(4)
            _call_bound_float(4)
        wait_jit_idle()
        for _ in range(30):
            _call_known_float(4)
            _call_bound_float(4)
        wait_jit_idle()

        for fn, expected_cls in ((_call_known_float, CallKnown), (_call_bound_float, CallBound)):
            md = get_compiled_metadata(fn)
            assert md is not None
            g = build_graph(fn.__code__, made_from(md, resolve_code=_RUNTIME.resolve_code))
            assert any(
                isinstance(op, expected_cls) and op.unboxed_sig != 0 and op.rep is Rep.FLOAT
                for blk in g.blocks
                for op in blk.ops
            ), (fn.__name__, expected_cls)
            for arch in ('amd64', 'arm64'):
                mir = _mir(fn, arch, monkeypatch, comments=False, optimized=True)
                recs = _check_records(mir, (fn.__name__, arch))
                _check_asm(mir, recs, arch, (fn.__name__, arch))
