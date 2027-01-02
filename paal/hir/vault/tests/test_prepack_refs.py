"""Generated property accessors and opcode tables reached by self-acceleration."""
import types
import typing as ta

import pytest

from ....qbe.analysis.alias import fill_alias
from ....qbe.ir.types import Con
from ....qbe.ir.types import Tmp
from ....qbe.ir.util import ISCMP
from ....qbe.opt.gcm import PIN
from ...ir.ops import LoadField
from ...runtime.compiling import Inputs
from ...runtime.compiling import build_graph
from ...runtime.compiling import plan_sites
from ...testing import hir_session
from ...testing import record
from ..analyzeseed import _seed_class_and_global_hints
from ..analyzeseed import analyze_graph
from ..refs import FuncCodeRef
from ..refs import OwnGlobalAttrRef
from ..refs import RefSymbolizer
from ..refs import ResolveContext
from ..refs import ResolveError
from ..refs import SingletonRef
from ..refs import TypeAttrRef
from ..refs import resolve_ref
from ..reloccommon import UncacheableError
from ..reloccommon import _encode_const_value
from ..validation import FieldPlanCheck
from ..validation import ValidationError
from ..validation import ValidationRecord
from ..validation import ValueEqualCheck
from ..validation import validate_record


##


def test_spliced_generator_cell() -> None:
    def sample(n: int, k: int) -> int:
        return sum(i + k for i in range(n))

    code = sample.__code__
    dicts = (sample.__globals__, sample.__builtins__)  # type: ignore[attr-defined,unused-ignore]
    with hir_session(threshold=10**9, direct_entries=True, self_accel=False, compile_workers=0):
        profile = record(sample, [(5, 2)])
        sites = plan_sites(code, profile, global_dicts=(id(dicts[0]), id(dicts[1])))
        assert sites is not None
        made = Inputs(profile=profile, dicts=dicts, site_plans=sites)
        graph = build_graph(code, made, direct_entries=False, strict_heap=False)

        def analyze() -> ta.Sequence[ValidationRecord]:
            return analyze_graph(
                code,
                graph,
                helpers={},
                own_globals=dicts[0],
                own_builtins=dicts[1],
                watch_dicts=sites.watch_dicts,
                site_keep=sites.keepalive,
            ).validations

        try:
            cell, = (op for op in graph.values() if isinstance(op, LoadField) and op.cls is types.CellType)
            assert cell.state is not None and cell.state.instr.opinfo.name == 'CALL'
            assert FieldPlanCheck(SingletonRef('CellType'), 'cell_contents', 'cell_field', cell.offset, 0) in analyze()

            offset = cell.offset
            for cls, off in ((None, offset), (int, offset), (types.CellType, offset + 8)):
                cell.cls, cell.offset = cls, off
                with pytest.raises(UncacheableError, match='load_field_no_owner'):
                    analyze()
        finally:
            graph.dispose()


def test_reverse_list_iterator_type() -> None:
    code = fill_alias.__code__
    sym = RefSymbolizer(code)
    ctx = ResolveContext(code)
    ref = sym.symbolize(type(reversed([1])))
    assert ref == SingletonRef('list_reverseiter')
    assert resolve_ref(ref, ctx) is type(reversed([]))
    assert sym.symbolize(type(iter([]))) == SingletonRef('list_iter')


def test_generated_property_accessors() -> None:
    code = fill_alias.__code__
    sym = RefSymbolizer(code)
    _seed_class_and_global_hints([Con, Tmp], None, (), sym)
    ctx = ResolveContext(code)
    for cls, name in ((Con, 'sym'), (Tmp, 'alias_sym')):
        prop = vars(cls)[name]
        for unwrap, fn in (('fget', prop.fget), ('fset', prop.fset)):
            assert isinstance(fn, types.FunctionType)
            ref = sym.symbolize(fn)
            assert ref == TypeAttrRef(sym.symbolize(cls), name, unwrap=unwrap)
            assert resolve_ref(ref, ctx) is fn
            code_ref = sym.symbolize(fn.__code__)
            assert isinstance(code_ref, FuncCodeRef)
            assert resolve_ref(code_ref, ctx) is fn.__code__


def test_changed_property_accessor_rejected() -> None:
    class Owner:
        @property
        def value(self) -> int:
            return 1

    code = fill_alias.__code__
    g = {'Owner': Owner}
    sym = RefSymbolizer(code, own_globals=g)
    _seed_class_and_global_hints([Owner], None, (), sym)
    ref = sym.symbolize(vars(Owner)['value'].fget.__code__)

    class Other:
        @property
        def value(self) -> int:
            return 2

    with pytest.raises(ResolveError, match='digest mismatch'):
        resolve_ref(ref, ResolveContext(code, own_globals={'Owner': Other}))


@pytest.mark.parametrize('table', [PIN, ISCMP])
def test_large_opcode_table(table: tuple[object, ...]) -> None:
    code = fill_alias.__code__
    expected = _encode_const_value(table, RefSymbolizer(code))
    assert expected is not None
    rec = ValueEqualCheck(OwnGlobalAttrRef('table'), expected)
    validate_record(rec, ResolveContext(code, own_globals={'table': (*table,)}))

    # Distinguish equal-valued ints and bools, including inside the final row.
    last = table[-1]
    replacement: object
    if type(last) is tuple:
        replacement = (int(last[0]), *last[1:])
    else:
        replacement = bool(last)
    assert replacement == last
    with pytest.raises(ValidationError):
        validate_record(rec, ResolveContext(code, own_globals={'table': (*table[:-1], replacement)}))


def test_large_table_bounds() -> None:
    sym = RefSymbolizer(fill_alias.__code__)
    for value in ((0,) * 513, ((0,) * 5,) * 65, ('x',) * 65, ((0,) * 65,)):
        assert _encode_const_value(value, sym) is None
