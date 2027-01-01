import array
import ast
import collections
import dataclasses as dc
import enum
import io
import os
import os.path
import reprlib
import sys
import tempfile
import types

import pytest

from .. import BindingTable
from .. import Call
from .. import ImportBinding
from .. import Item
from .. import NameScope
from .. import PyWriter
from .. import UncacheableKeyError
from .. import call_with_cloned_code
from .. import clone_attr_code
from .. import clone_code
from .. import exec_module
from .. import implementation_key
from .. import import_info
from .. import literal_key
from .. import pregen
from .. import relative_import_spec
from .. import render_binding_imports
from .. import render_path
from .. import repr_key
from .. import resolve_path
from .. import schema_stamp
from .. import sha256_key
from .. import string_literal_lines
from .. import textwrap_repr


##


class _Color(enum.Enum):
    RED = 1
    BLUE = 2


@dc.dataclass(frozen=True)
class _SampleKey:
    name: str
    count: int
    color: _Color

    @classmethod
    def make_default(cls) -> _SampleKey:
        return cls('default', 0, _Color.RED)


##


def test_writer_blocks_defs_classes_and_embed():
    w = PyWriter()
    with w.def_('single', ('self',), decorators=('property',)):
        w.line('return self.x')

    w.blank()
    w.blank()  # collapses to single blank

    with w.def_('multi', ('self', 'a', 'b'), ret='None'):
        with w.block('if a:'):
            pass  # auto-emits pass
        w.blank()
        with w.parens('return (', ')'):
            w.line('a,')
            w.line('b,')

    sub = PyWriter()
    with sub.class_('Inner', ('object',)):
        sub.line('__slots__ = ()')
        sub.blank()
        with sub.def_('__len__', ('self',)):
            sub.line('return 0')

    w.blank()
    w.embed(sub)

    src = w.render()
    assert src == '\n'.join([
        '@property',
        'def single(self):',
        '    return self.x',
        '',
        'def multi(',
        '    self,',
        '    a,',
        '    b,',
        ') -> None:',
        '    if a:',
        '        pass',
        '',
        '    return (',
        '        a,',
        '        b,',
        '    )',
        '',
        'class Inner(object):',
        '    __slots__ = ()',
        '',
        '    def __len__(self):',
        '        return 0',
    ])

    ns: dict = {}
    exec(src, ns)
    assert ns['multi'](None, False, 7) == (False, 7)
    assert len(ns['Inner']()) == 0


def test_textwrap_repr_and_string_literal_lines():
    s = "alpha 'beta' \"gamma\" " * 12
    chunks = textwrap_repr(s, 40)
    assert all(len(c) <= 40 for c in chunks)
    assert ast.literal_eval(''.join(chunks)) == s

    wrapped = string_literal_lines(s, indent=8, width=60, suffix=',')
    assert wrapped[0] == '        ('
    assert wrapped[-1] == '        ),'
    assert all(len(ln) <= 60 for ln in wrapped)
    assert ast.literal_eval('\n'.join(wrapped)) == (s,)

    short = string_literal_lines('hi', indent=4, width=60, suffix=',')
    assert short == ["    'hi',"]


def test_name_scope_hygiene_and_determinism():
    s1 = NameScope('__dc_gen__', reserved={'self', 'value', 'x'})
    s2 = NameScope('__dc_gen__', reserved={'self', 'value', 'x'})

    assert s1.param('self') == '__dc_gen__self'
    assert s1.param('other') == 'other'
    assert s1.param('class') == '__dc_gen__class'
    assert s1.temp('v') == '__dc_gen__v0'
    assert s1.temp('v') == '__dc_gen__v1'
    assert s1.tagged('inline', 'sym', 'name') == '__dc_gen__inline__sym__name'
    assert s1.tagged('inline', 'sym', 'name') == '__dc_gen__inline__sym__name_1'

    child = s1.child(reserved={'other'})
    assert child.param('other') == '__dc_gen__other'

    # Determinism
    assert s2.param('self') == '__dc_gen__self'
    assert s2.param('other') == 'other'


def test_binding_table_and_paths():
    bt = BindingTable()
    assert bt.bind_value(None) == 'None'
    assert bt.bind_value(True) == 'True'
    assert bt.bind_value(42) == '42'
    assert bt.bind_value('abc') == "'abc'"
    assert bt.bind_value(1.5) == '1.5'

    c_sym = bt.bind_value(_Color.RED)
    t_sym = bt.bind_type(_SampleKey)
    assert bt.bind_type(_SampleKey) == t_sym  # deduped

    w = PyWriter()
    bt.render_imports(w, context_name='test')
    src = w.render()
    assert f'_T__SampleKey' in src
    assert c_sym in src

    # Non-importable local fails closed
    def local_fn():
        return 1

    bt2 = BindingTable()
    bt2.bind('h', 'local', local_fn)
    with pytest.raises(ValueError, match='not top-level importable'):
        bt2.render_imports(PyWriter(), context_name='bad')

    # Path rendering & resolution
    obj = {'items': [_SampleKey('a', 3, _Color.BLUE)]}
    path = (Item('items'), 0, 'name', Call('upper'))
    assert resolve_path(obj, path) == 'A'
    assert render_path('root', path) == "root['items'][0].name.upper()"


def test_descriptor_and_frozenset_bindings():
    assert import_info(list.append) == ('builtins', 'list.append')
    assert import_info(object.__init__) == ('builtins', 'object.__init__')
    assert import_info(object.__new__) == ('builtins', 'object.__new__')
    assert import_info(int.from_bytes) == ('builtins', 'int.from_bytes')
    assert import_info(dict.fromkeys) == ('builtins', 'dict.fromkeys')
    assert import_info(io.BytesIO.read) == ('_io', 'BytesIO.read')
    assert import_info(array.array.append) == ('array', 'array.append')
    assert import_info(collections.deque.popleft) == ('collections', 'deque.popleft')
    assert import_info(_SampleKey.make_default) == (__name__, '_SampleKey.make_default')
    assert import_info(types.BuiltinFunctionType) == ('types', 'BuiltinFunctionType')
    assert import_info(types.FunctionType) == ('types', 'FunctionType')

    bt = BindingTable()
    s_app = bt.bind('C', 'list_append', list.append)
    s_new = bt.bind('C', 'object_new', object.__new__)
    s_fb1 = bt.bind('C', 'int_from_bytes', int.from_bytes)
    s_fb2 = bt.bind('C', 'int_from_bytes', int.from_bytes)
    s_bio = bt.bind('C', 'bytesio_read', io.BytesIO.read)
    s_cm = bt.bind('C', 'make_default', _SampleKey.make_default)
    assert s_fb1 == s_fb2  # deduplicated even though `int.from_bytes is not int.from_bytes`

    # bind_in: tuple for <= 4, inline set literal for > 4 literals, hoisted frozenset for > 4 symbols.
    assert bt.bind_in(('a', 'b', 'c', 'd')) == "('a', 'b', 'c', 'd')"
    assert bt.bind_in(('a', 'b', 'c', 'd', 'e')) == "{'a', 'b', 'c', 'd', 'e'}"
    sym_set = bt.bind_in((int, str, bytes, float, list))
    assert sym_set.startswith('_S_')
    assert bt.bind_in((int, str, bytes, float, list)) == sym_set

    w = PyWriter()
    bt.render_imports(w, context_name='descriptors')
    src = w.render()
    ns: dict = {}
    exec(src, ns)
    assert ns[s_app] is list.append
    assert ns[s_new] is object.__new__
    assert ns[s_fb1] == int.from_bytes
    assert ns[s_bio] is io.BytesIO.read
    assert ns[s_cm] == _SampleKey.make_default
    assert ns[sym_set] == frozenset((int, str, bytes, float, list))


def test_relative_import_spec_and_grouped_rendering():
    assert relative_import_spec('paal.hir.passes._matchers_foldrules', 'paal.hir.passes.foldrules') == '.foldrules'
    assert relative_import_spec('paal.hir.passes._matchers_foldrules', 'paal.hir.ir.ops') == '..ir.ops'
    assert relative_import_spec('paal.hir.passes.escape.pea._matchers_steprules', 'paal.hir.ir.ops') == '....ir.ops'
    assert relative_import_spec('paal.hir.passes._matchers_foo', 'paal.hir.passes') == '.'
    assert relative_import_spec('paal.hir.passes._matchers_foo', 'paal.hir') == '..'
    assert relative_import_spec('paal.hir.passes._matchers_foo', 'builtins') is None
    assert relative_import_spec('extpkg._matchers_foo', 'paal.hir.ir.ops') is None
    assert relative_import_spec('top_level_mod', 'paal.hir.ir.ops') is None

    # Internal generation: stdlib + relative internal separated by blank line, dotted qualname via _Q_ alias.
    bindings = [
        ImportBinding(sym='_T_int', value=int, import_module='builtins', import_qualname='int'),
        ImportBinding(sym='_T_Op', value=object, import_module='paal.hir.ir.ops', import_qualname='Op'),
        ImportBinding(sym='_h_r', value=object, import_module='paal.hir.passes.foldrules', import_qualname='_r'),
        ImportBinding(sym='_E_Rep_INT', value=object, import_module='paal.hir.ir.reps', import_qualname='Rep.INT'),
    ]
    w_int = PyWriter()
    render_binding_imports(
        w_int,
        bindings,
        target_module='paal.hir.passes._matchers_foldrules',
        extra_stdlib_imports=('import typing as ta',),
    )
    assert w_int.render() == '\n'.join([
        'import typing as ta',
        'from builtins import int as _T_int',
        '',
        'from ..ir.ops import Op as _T_Op',
        'from ..ir.reps import Rep as _Q_Rep',
        'from .foldrules import _r as _h_r',
        '',
        '_E_Rep_INT = _Q_Rep.INT',
    ])

    # External generation: stdlib, external `paal.*` absolute, and external package's own relative imports!
    ext_bindings = [
        ImportBinding(sym='_T_Op', value=object, import_module='paal.hir.ir.ops', import_qualname='Op'),
        ImportBinding(sym='_h_ext', value=object, import_module='myext.rules', import_qualname='_ext'),
    ]
    w_ext = PyWriter()
    render_binding_imports(
        w_ext,
        ext_bindings,
        target_module='myext._matchers_rules',
        extra_stdlib_imports=('import typing as ta',),
    )
    assert w_ext.render() == '\n'.join([
        'import typing as ta',
        '',
        'from paal.hir.ir.ops import Op as _T_Op',
        '',
        'from .rules import _ext as _h_ext',
    ])


def test_keys_strategies_and_implementation_key():
    k = _SampleKey('x', 5, _Color.RED)
    rk = repr_key(k)
    sk = sha256_key(k)
    assert rk == repr(literal_key(k))
    assert len(sk) == 64
    assert sk == sha256_key(_SampleKey('x', 5, _Color.RED))
    assert sk != sha256_key(_SampleKey('x', 6, _Color.RED))

    with pytest.raises(UncacheableKeyError):
        literal_key(object())

    with pytest.raises(UncacheableKeyError):
        literal_key(float('nan'))

    st = schema_stamp(_SampleKey)
    assert st[0].endswith('_SampleKey')
    ik1 = implementation_key(1, st)
    ik2 = implementation_key(2, st)
    assert ik1 != ik2


def test_runtime_exec_module_and_code_cloning():
    mod_name = 'paal.utils.pygen._test_ephemeral_mod'
    ephem = exec_module(mod_name, 'X = 123', ephemeral=True)
    assert ephem.X == 123
    assert mod_name not in sys.modules

    reg_name = 'paal.utils.pygen._test_gen.sample_mod'
    try:
        mod = exec_module(
            reg_name,
            'def f(a):\n    return [a + i for i in range(2)]\n',
            package='paal.utils.pygen._test_gen',
        )
        assert sys.modules[reg_name] is mod
        c1 = mod.f.__code__
        c2 = clone_code(c1)
        assert c1 is not c2
        assert mod.f(5) == [5, 6]
    finally:
        sys.modules.pop(reg_name, None)
        sys.modules.pop('paal.utils.pygen._test_gen', None)

    # Test clone_attr_code with recursive_repr wrapper & companion class
    def make_pair():
        @reprlib.recursive_repr()
        def r(self):
            return 'ok'

        class Helper:
            @property
            def x(self):
                return 1

        return r, Helper

    r1, h1 = make_pair()
    r2, h2 = make_pair()
    assert r1.__wrapped__.__code__ is r2.__wrapped__.__code__
    assert h1.x.fget.__code__ is h2.x.fget.__code__

    clone_attr_code(r1)
    clone_attr_code(h1)
    assert r1.__wrapped__.__code__ is not r2.__wrapped__.__code__
    assert h1.x.fget.__code__ is not h2.x.fget.__code__
    assert r1(None) == 'ok'
    assert h1().x == 1

    # Test call_with_cloned_code clones nested code objects before MAKE_FUNCTION runs
    r3, h3 = call_with_cloned_code(make_pair)
    r4, h4 = call_with_cloned_code(make_pair)
    assert r3.__wrapped__.__code__ is not r4.__wrapped__.__code__
    assert h3.x.fget.__code__ is not h4.x.fget.__code__
    assert r3(None) == 'ok' and r4(None) == 'ok'
    assert h3().x == 1 and h4().x == 1


def test_pregen_courteous_file_io():
    with tempfile.TemporaryDirectory() as td:
        fp = os.path.join(td, '_gen.py')
        content = '\n'.join([*pregen.PREGEN_HEADER_LINES, '', 'X = 1', ''])

        assert pregen.write_generated_file(fp, content) == 'created'
        assert pregen.is_generated_py_file(fp)

        # Preserve mtime when unchanged
        os.utime(fp, (1_000_000, 1_000_000))
        assert pregen.write_generated_file(fp, content) == 'unchanged'
        assert int(os.path.getmtime(fp)) == 1_000_000

        # Update when changed
        assert pregen.write_generated_file(fp, content + 'Y = 2\n') == 'updated'
        assert pregen.remove_generated_file(fp) == 'deleted'
        assert not os.path.exists(fp)
        assert pregen.remove_generated_file(fp) == 'absent'

        # Refuse to overwrite or remove non-generated file
        manual = os.path.join(td, 'handwritten.py')
        with open(manual, 'w', encoding='utf-8') as f:
            f.write('X = 1\n')
        assert not pregen.is_generated_py_file(manual)
        with pytest.raises(RuntimeError, match='Refusing to overwrite'):
            pregen.write_generated_file(manual, content)
        with pytest.raises(RuntimeError, match='Refusing to remove'):
            pregen.remove_generated_file(manual)
