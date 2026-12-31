"""
The parser/Builder split (parse.py -> build.py) and IL records (il.py). Over the whole corpus: records render to text
the parser reads back to equal records; a Builder fed the records builds what parse() builds; and a compile fed records
- or their rendering - emits the same assembly as a compile of the original text. Plus the record-level contract:
comment order, round-tripping comments, the Builder refusing streams IL text could not say, and the records path never
importing the text parser.
"""
import io
import subprocess
import sys
import typing as ta

import pytest

from ..arch.amd64 import targ as amd64_targ
from ..arch.arm64 import targ as arm64_targ
from ..driver import Driver
from ..frontend import build
from ..frontend import il
from ..frontend import parse
from ..ir import dump
from ..ir.check import nn
from ..ir.ops import O
from ..ir.options import CompileOptions
from ..ir.strings import StringTable
from ..ir.types import Typ
from ..lite.check import QbeParseError
from . import harness


_TARGETS: ta.Mapping[str, ta.Callable[[], ta.Any]] = frozendict({
    'arm64': arm64_targ.t_arm64,
    'amd64_sysv': amd64_targ.t_amd64_sysv,
})


def _read(path):
    with open(path) as f:
        return f.read()


def _records(text, path='-'):
    return parse.parse_records(io.StringIO(text), path)


def _dumps(feed):
    # print_fn of every function, after parsing (as test_roundtrip compares against qbe -d P)
    target = harness.make_parse_target()
    strings = StringTable()
    types: list[Typ] = []
    out = io.StringIO()
    feed(target, strings, types, lambda fn: dump.print_fn(fn, out, strings=strings, types=types))
    return out.getvalue()


def _compile(feed, target_name):
    target = _TARGETS[target_name]()
    opts = CompileOptions(comments=True)  # (so comment placement reaches the output too)
    out = io.StringIO()
    drv = Driver(target, out, options=opts)
    feed(drv)
    nn(target.emitfin)(target, drv.emit_state, out)
    return out.getvalue()


##
# The corpus.


def test_records_render_to_text_that_reads_back_the_same(any_ssa_file):
    recs = _records(_read(any_ssa_file), any_ssa_file)
    assert recs
    text = il.render(recs)
    assert _records(text) == recs
    assert il.render(_records(text)) == text


def test_a_builder_fed_records_builds_what_parse_builds(any_ssa_file):
    text = _read(any_ssa_file)

    def by_text(target, strings, types, func):
        parse.parse(target, strings, types, io.StringIO(text), any_ssa_file, lambda s: None, lambda d: None, func)

    def by_records(target, strings, types, func):
        b = build.Builder(target, strings, types, any_ssa_file, dbgfile=lambda s: None, data=lambda d: None, func=func)
        b.feed_all(_records(text, any_ssa_file))

    assert _dumps(by_records) == _dumps(by_text)


@pytest.mark.parametrize('target', sorted(_TARGETS))
def test_records_compile_to_the_same_asm(any_ssa_file, target):
    text = _read(any_ssa_file)
    if harness.target_skipped(text, target):
        pytest.skip(f'skip-marked for {target}')
    recs = _records(text, any_ssa_file)

    want = _compile(lambda drv: drv.parse(io.StringIO(text), any_ssa_file), target)
    assert _compile(lambda drv: drv.build(recs, any_ssa_file), target) == want
    assert _compile(lambda drv: drv.parse(io.StringIO(il.render(recs)), '-'), target) == want


##
# The record contract.


_FN = """\
function l $f(l %a, w %b) {  # header
# before the first block
@start
\t%c =l add %a, 1  # trailing
\t# own line
\tjnz %b, @yes, @no
@yes
\tret %c
@no
\t%d =l loadl %a
\tret %d
}
"""


def test_records_are_in_source_order_with_trailing_comments_after_their_statement():
    recs = _records(_FN)
    a = il.Temp('a')
    assert recs == [
        il.FuncBegin('f', il.Cls.L, (il.Param(il.Cls.L, 'a'), il.Param(il.Cls.W, 'b'))),
        il.Comment('header'),
        il.Comment('before the first block'),
        il.Label('start'),
        il.Ins(O.add, (a, il.Int(1)), il.Def('c', il.Cls.L)),
        il.Comment('trailing'),
        il.Comment('own line'),
        il.Jnz(il.Temp('b'), 'yes', 'no'),
        il.Label('yes'),
        il.Ret(il.Temp('c')),
        il.Label('no'),
        il.Ins(O.load, (a,), il.Def('d', il.Cls.L)),  # loadl: the parser's load
        il.Ret(il.Temp('d')),
        il.FuncEnd(),
    ]
    assert [r.loc for r in recs] == [1, 1, 2, 3, 4, 4, 5, 6, 7, 8, 9, 10, 11, 12]


def test_render_spells_the_parsers_ops():
    assert il.Ins(O.load, (il.Temp('p'),), il.Def('x', il.Cls.D)).render() == '%x =d load %p'
    assert il.Ins(O.loadsw, (il.Temp('p'),), il.Def('x', il.Cls.W)).render() == '%x =w loadsw %p'
    assert il.Ins(O.storel, (il.Int(-1), il.Temp('p'))).render() == 'storel -1, %p'
    with pytest.raises(il.RenderError):
        il.Ins(O.copy + 1000, ()).render()


def test_every_mnemonic_reads_as_its_op():
    for name, op in il.MNEMONICS.items():
        recs = _records(f'function $f() {{\n@s\n\t%x =w {name}\n\tret\n}}\n')
        assert recs[2] == il.Ins(op, (), il.Def('x', il.Cls.W)), name


def test_floats_round_trip():
    for v in (1.5, -0.0, 1e300, 5e-324, float('inf'), float('-inf'), 0.1):
        for op in (il.Single(v), il.Double(v)):
            text = f'function d $f() {{\n@s\n\tret {op.render()}\n}}\n'
            assert _records(text)[2] == il.Ret(op)


def test_render_refuses_what_text_cannot_say():
    for bad in (
            il.Temp('1x'),
            il.Label('a b'),
            il.Comment('two\nlines'),
            il.Comment(' padded'),
            il.DbgFile('unquoted'),
            il.Global('no good'),
    ):
        with pytest.raises(il.RenderError):
            bad.render()


def _build(*recs, comments=False):
    target = harness.make_parse_target()
    strings = StringTable()
    types: list[Typ] = []
    fns: list = []
    build.Builder(
        target,
        strings,
        types,
        options=CompileOptions(comments=comments),
        dbgfile=lambda s: None,
        data=lambda d: None,
        func=fns.append,
    ).feed_all(recs)
    return fns


_START = (il.FuncBegin('f', il.Cls.L), il.Label('start'))
_RET = (il.Ret(il.Int(0)), il.FuncEnd())


def test_the_builder_builds_a_function():
    (fn,) = _build(
        *_START,
        il.Ins(O.add, (il.Int(1), il.Int(2)), il.Def('x', il.Cls.L)),
        il.Comment('kept'),
        il.Ret(il.Temp('x')),
        il.FuncEnd(),
        comments=True,
    )
    assert fn.name == 'f'
    assert nn(fn.start).name == 'start'
    assert nn(fn.start).comments == ['kept']


@pytest.mark.parametrize('recs', [
    # statement order the grammar enforced
    (il.FuncBegin('f', il.Cls.L), il.Ins(O.copy, (il.Int(1),), il.Def('x', il.Cls.L)), *_RET),
    (*_START, il.Ins(O.copy, (il.Int(1),), il.Def('x', il.Cls.L)), il.Phi(il.Def('y', il.Cls.L), ()), *_RET),
    (*_START, il.Ret(il.Int(0)), il.Ret(il.Int(0)), il.FuncEnd()),
    (il.Label('start'),),
    (*_START, il.FuncBegin('g'), *_RET),
    (il.DataItem(il.Size.W, il.Int(1)),),
    # what IL text cannot say
    (*_START, il.Ins(O.copy, (il.Int(1 << 63),), il.Def('x', il.Cls.L)), *_RET),
    (*_START, il.Ins(O.copy, (il.Int(1),), il.Def('1x', il.Cls.L)), *_RET),
    (*_START, il.Comment('two\nlines'), *_RET),
    (*_START, il.Ins(O.add, (il.Int(1), il.Int(2))), *_RET),
    (*_START, il.Ins(O.nop, (), il.Def('x', il.Cls.L)), *_RET),
    (il.FuncBegin('f'), il.Label('start'), il.Ret(il.Int(0)), il.FuncEnd()),
    (il.FuncBegin('f', linkage=il.Linkage(thread=True)), il.Label('start'), il.Ret(), il.FuncEnd()),
])
def test_the_builder_refuses_streams_text_could_not_say(recs):
    with pytest.raises(QbeParseError):
        _build(*recs)


@pytest.mark.parametrize(('text', 'want'), [
    ('function $f() {\n@start\n\tjmp @a\n@a\n\tjmp @a\n@a\n\tret\n}\n', 'qbe:p.ssa:6: multiple definitions of'),
    ('function $f() {\n@start\n\t%x =l copy 1\n\t%x =d copy d_2.0\n\tret\n}\n', 'qbe:p.ssa:6: temporary %x is'),
])
def test_builder_errors_carry_the_line_of_their_statement(text, want):
    with pytest.raises(QbeParseError) as ei:
        parse.parse(
            harness.make_parse_target(),
            StringTable(),
            [],
            io.StringIO(text),
            'p.ssa',
            lambda s: None,
            lambda d: None,
            lambda fn: None,
        )
    assert str(ei.value).startswith(want)


def test_comments_roundtrip_and_compile_identically():
    recs: list[il.Record] = [
        il.Comment('top-level note'),
        il.FuncBegin('f', il.Cls.L, (il.Param(il.Cls.L, 'x'),)),
        il.Comment('header'),
        il.Comment(''),
        il.Label('start'),
        il.Comment('before add'),
        il.Ins(O.add, (il.Temp('x'), il.Int(7)), il.Def('y', il.Cls.L)),
        il.Comment('after add'),
        il.Ret(il.Temp('y')),
        il.FuncEnd(),
    ]
    text = il.render(recs)
    assert _records(text) == recs
    for target in sorted(_TARGETS):
        want = _compile(lambda drv: drv.build(recs, '-'), target)
        assert _compile(lambda drv: drv.parse(io.StringIO(text), '-'), target) == want
        assert 'header' in want and 'before add' in want and 'after add' in want


def test_direct_record_build_never_imports_parser():
    code = """
import sys
from paal.asm.arches import Arch
from paal.qbe.arch.amd64.targ import t_amd64_sysv
from paal.qbe.driver import Driver
from paal.qbe.emit.asm import AsmOut
from paal.qbe.frontend import il
from paal.qbe.ir.ops import O

target = t_amd64_sysv()
out = AsmOut(Arch.AMD64)
drv = Driver(target, None, asm=out)
drv.build([
    il.FuncBegin('f', il.Cls.L, (il.Param(il.Cls.L, 'x'),)),
    il.Label('start'),
    il.Ins(O.add, (il.Temp('x'), il.Int(1)), il.Def('y', il.Cls.L)),
    il.Ret(il.Temp('y')),
    il.FuncEnd(),
], '-')
mod = out.finish(target, drv.emit_state)
assert mod.sections[0].data
assert 'paal.qbe.frontend.parse' not in sys.modules, sorted(m for m in sys.modules if 'parse' in m)
assert 'paal.asm.text.parsing' not in sys.modules, sorted(m for m in sys.modules if 'parse' in m)
"""
    p = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, check=False)
    assert p.returncode == 0, p.stderr


def test_il_def_fields_are_inlined():
    import pickle  # noqa: PLC0415

    from ... import _rt  # noqa: PLC0415
    from ...utils.dataclasses.names import inline_present_slot_name  # noqa: PLC0415
    from ...utils.dataclasses.names import inline_slot_name  # noqa: PLC0415

    for cls in (il.Phi, il.Ins, il.Call):
        assert isinstance(cls.__dict__['dst'], property)
        assert _rt.plan_slot_attr(cls, 'dst') is None
        assert _rt.plan_slot_attr(cls, inline_slot_name(('dst', 'name'))) is not None
        assert _rt.plan_slot_attr(cls, inline_slot_name(('dst', 'cls'))) is not None
    for cls in (il.Ins, il.Call):
        pm = _rt.plan_member_attr(cls, inline_present_slot_name(('dst',)))
        assert pm is not None and pm[2] == 'bool'

    d = il.Def('x', il.Cls.L)
    ins_s = il.Ins(O.add, (il.Int(1), il.Int(2)), d)
    ins_n = il.Ins(O.storel, (il.Int(1), il.Temp('p')))
    call_s = il.Call(il.Global('f'), (), d)
    call_n = il.Call(il.Global('f'), ())
    phi = il.Phi(d, (('start', il.Int(1)),))
    assert ins_s.dst == d and ins_n.dst is None
    assert call_s.dst == d and call_n.dst is None
    assert phi.dst == d
    assert hash(ins_s) == hash((O.add, (il.Int(1), il.Int(2)), d))
    assert hash(ins_n) == hash((O.storel, (il.Int(1), il.Temp('p')), None))
    assert hash(call_s) == hash((il.Global('f'), (), d, 0))
    assert hash(call_n) == hash((il.Global('f'), (), None, 0))
    assert hash(phi) == hash((d, (('start', il.Int(1)),)))
    for rec in (ins_s, ins_n, call_s, call_n, phi):
        assert pickle.loads(pickle.dumps(rec)) == rec  # noqa: S301
