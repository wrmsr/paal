"""
What an inlined `paal/llpy` helper is told about its inline site, and what becomes of what it is not told (docs/102).

    ./python x/llpyfacts.py            # every table, amd64 and arm64
    ./python x/llpyfacts.py --real     # only the part that compiles real functions with the hir engine

A census first (0.): the stubs made from one source by `spec`, and the helpers hir's lowering inlines that read an
`ob_type` - their own parameter's or, through a helper they inline, anything's. Then four questions, a table each:

 1. Does the llpy compiler remove branches on what the site passes as a constant (a MIR `Const` argument, `spec=`)?
 2. A helper that reads `ob_type` out of its argument and dispatches on it, inlined after a guard of that type: does
    the backend (qbe's load forwarding and value numbering) remove the dispatch on its own - with the guard next to
    it, with a call or a store between, with the object pointer derived again from the stack reference as hir's
    lowering does?
 3. What the optimizing tier emits for `d[k]` on an exact `dict` and on a `frozendict`: is the inlined probe's own
    look at `ob_type` in the code? Told the type and not (`paal.hir.lowering.builtins.SITE_TYPES`, while the tree has
    that switch: the code as it is once it has gone).
 4. The helpers the lowering inlines, compiled with `emit_inline`'s `exact` and without, after a guard as hir emits
    it: what being told is worth to each.

Sizes are of the code qbe makes for a function holding only the guard (where one is named) and the helper.
"""
import ast
import importlib
import json
import os
import pathlib
import pkgutil
import re
import sys
import tempfile
import types
import typing as ta

import paal.llpy as llpy_pkg
from paal import _rt
from paal.cpy.pipeline import legalize
from paal.llpy import compiler as llc
from paal.llpy.lib.builtins import ord_fast_inline
from paal.llpy.layouts import PyList
from paal.llpy.layouts import PyObj
from paal.llpy.layouts import PyTuple
from paal.llpy.lib.mappings import dict_probe0_contains_gen_inline
from paal.llpy.lib.mappings import dict_probe0_contains_str_inline
from paal.llpy.lib.mappings import dict_probe0_gen_inline
from paal.llpy.lib.mappings import dict_probe0_str_inline
from paal.llpy.lib.seqs import tuple_item_inline
from paal.llpy.stubs import ensure_loaded
from paal.llpy.types import MTYPES
from paal.llpy.types import NULL
from paal.llpy.types import cpy
from paal.llpy.types import i64
from paal.llpy.types import load_ptr
from paal.llpy.types import mir_inline
from paal.llpy.types import ptr
from paal.llpy.types import u64
from paal.llpy.types import unlikely
from paal.mir.backend import qbe_to_asm
from paal.mir.backend import records_to_asm
from paal.mir.backend import records_to_code
from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import Const
from paal.mir.nodes import Ty
from paal.mir.nodes import Value
from paal.mir.render import render_records
from paal.symbols import SymbolTable


TUPLE_TYPE_ADDR: int = id(tuple)
LIST_TYPE_ADDR: int = id(list)

SYMS = SymbolTable(_rt.get_helper_addrs())
OB_TYPE_OFF = PyObj.field('ob_type').offset
P, I, U, W = MTYPES['ptr'], MTYPES['i64'], MTYPES['u64'], MTYPES['i32']

Build: ta.TypeAlias = ta.Callable[[FunctionBuilder], None]


##
# A helper written the way the idea has it: one function for every type, dispatching on what it reads.


@mir_inline
def generic_item(obj: ptr, idx: i64) -> ptr:
    tp: ptr = PyObj(obj).ob_type
    if tp == TUPLE_TYPE_ADDR:
        t = PyTuple(obj)
        if unlikely(u64(idx) >= u64(t.ob_size)):
            return NULL
        return t.ob_item[idx]

    if tp == LIST_TYPE_ADDR:
        lo = PyList(obj)
        if unlikely(u64(idx) >= u64(lo.ob_size)):
            return NULL
        return load_ptr(lo.ob_item, idx * 8)

    return cpy.PyObject_GetItem(obj, cpy.PyLong_FromSsize_t(idx))


@mir_inline
def generic_item_ne(obj: ptr, idx: i64) -> ptr:
    # the same, the first test spelled `!=`
    tp: ptr = PyObj(obj).ob_type
    if tp != TUPLE_TYPE_ADDR:
        if tp != LIST_TYPE_ADDR:
            return cpy.PyObject_GetItem(obj, cpy.PyLong_FromSsize_t(idx))
        lo = PyList(obj)
        if unlikely(u64(idx) >= u64(lo.ob_size)):
            return NULL
        return load_ptr(lo.ob_item, idx * 8)

    t = PyTuple(obj)
    if unlikely(u64(idx) >= u64(t.ob_size)):
        return NULL
    return t.ob_item[idx]


@mir_inline
def generic_item_tp(obj: ptr, tp: ptr, idx: i64) -> ptr:
    # the same, the type a parameter: a site that knows it passes a constant
    if tp == TUPLE_TYPE_ADDR:
        t = PyTuple(obj)
        if unlikely(u64(idx) >= u64(t.ob_size)):
            return NULL
        return t.ob_item[idx]

    if tp == LIST_TYPE_ADDR:
        lo = PyList(obj)
        if unlikely(u64(idx) >= u64(lo.ob_size)):
            return NULL
        return load_ptr(lo.ob_item, idx * 8)

    return cpy.PyObject_GetItem(obj, cpy.PyLong_FromSsize_t(idx))


##


def _asm_insts(asm: str) -> int:
    return len([ln for ln in asm.splitlines() if ln.startswith('\t') and not ln.strip().startswith('.')])


def measure(title: str, build: Build, archs: ta.Sequence[str]) -> None:
    cells = []
    for arch in archs:
        b = FunctionBuilder(
            'f', ret=Ty.L, params=[(Ty.L, 'obj'), (Ty.L, 'key'), (Ty.L, 'h'), (Ty.W, 'flag'), (Ty.L, 'tid')])
        b.block('entry')
        build(b)
        blocks = len(b.fn.blocks)
        leg = legalize(b.fn, SYMS)
        n = _asm_insts(records_to_asm(render_records(leg), arch))
        size = len(records_to_code(render_records(leg), arch))
        cells.append(f'{arch}: {n:>3} instructions {size:>4} bytes')

    print(f'  {title:<66} MIR {blocks:>2} blocks | ' + ' | '.join(cells))


def guard(b: FunctionBuilder, obj: Value, cls: type, *, op: str = 'ceql') -> None:
    """hir's GuardType of an immutable type (mirlowering.py): load ob_type, compare, leave if it is another."""

    tp = b.load(b.add(obj, OB_TYPE_OFF), ty=Ty.L)
    if op == 'ceql':
        b.jnz(b.cmp('ceql', tp, id(cls), ty=Ty.W), 'ok', 'leave')
    else:
        b.jnz(b.cmp('cnel', tp, id(cls), ty=Ty.W), 'leave', 'ok')
    b.block('leave', cold=True)
    b.ret(0)
    b.block('ok')


def _item(fn: ta.Any, b: FunctionBuilder, obj: Value) -> None:
    b.ret(llc.emit_inline(fn, b, SYMS, [(obj, P), (b.param('h'), I)]))


def _probe_args(b: FunctionBuilder, obj: Value) -> list[tuple[Value, ta.Any]]:
    return [(obj, P), (b.param('key'), P), (b.param('h'), I), (b.param('tid'), U)]


def _inlined_closure(fn: ta.Any, seen: dict[str, int] | None = None) -> dict[str, int]:
    """`fn` and the `@mir_inline` helpers it inlines, each with the reads of an `ob_type` in its own source."""

    seen = {} if seen is None else seen
    if fn.__name__ in seen:
        return seen
    fdef = llc._parse_inline_fn(fn)  # noqa: SLF001
    seen[fn.__name__] = sum(isinstance(n, ast.Attribute) and n.attr == 'ob_type' for n in ast.walk(fdef))
    for node in ast.walk(fdef):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            callee = fn.__globals__.get(node.func.id)
            if isinstance(callee, types.FunctionType) and callee.__dict__.get('_ll_kind') == 'inline':
                _inlined_closure(callee, seen)
    return seen


def table_census() -> None:
    print('0. Census:')
    reg = ensure_loaded()
    names = reg.names()
    cloned = [n for n in names if reg.get_def(n)[1]]
    sources = {reg.get_def(n)[0].__name__ for n in cloned}
    print(f'  {len(names)} registered stubs, {len(cloned)} of them one of {len(sources)} functions compiled for a '
          f'`spec` (keys: {", ".join(sorted({k for n in cloned for k in reg.get_def(n)[1] or ()}))})')

    inline: dict[str, ta.Any] = {}
    for pkg_name, pkg_path in (('paal.llpy', llpy_pkg.__path__), ('paal.llpy.lib', [str(pathlib.Path(llpy_pkg.__path__[0]) / 'lib')])):
      for m in pkgutil.iter_modules(pkg_path):
        if m.name not in ('tests', 'lib'):
            mod = importlib.import_module(f'{pkg_name}.{m.name}')
            for v in vars(mod).values():
                if isinstance(v, types.FunctionType) and v.__dict__.get('_ll_kind') == 'inline' and \
                        v.__module__ == mod.__name__:
                    inline[v.__name__] = v
    hir_src = '\n'.join(
        f.read_text() for f in (pathlib.Path(llpy_pkg.__path__[0]).parent / 'hir').rglob('*.py')
        if 'tests' not in f.parts
    )
    used = sorted(n for n in inline if re.search(rf'\b{re.escape(n)}\b', hir_src))
    print(f'  {len(inline)} `@mir_inline` functions, {len(used)} of them named in paal/hir (inlined by its lowering); '
          f'those whose inlined code reads an `ob_type`:')
    for n in used:
        reads = {k: v for k, v in _inlined_closure(inline[n]).items() if v}
        if reads:
            print(f'    {n}: ' + ', '.join(f'{v} in {k}' for k, v in sorted(reads.items())))


def table_constants(archs: ta.Sequence[str]) -> None:
    print('1. What the site passes as a constant (the compiler folds it while it lowers the AST):')

    def tup(idx: ta.Callable[[FunctionBuilder], Value]) -> Build:
        return lambda b: b.ret(llc.emit_inline(tuple_item_inline, b, SYMS, [(b.param('obj'), P), (idx(b), I)]))

    measure('tuple_item_inline(idx = a runtime value)', tup(lambda b: b.param('h')), archs)
    measure('tuple_item_inline(idx = Const(0))', tup(lambda b: Const(0)), archs)
    measure('tuple_item_inline(idx = Const(-1))', tup(lambda b: Const(-1)), archs)

    def gen(flag: ta.Callable[[FunctionBuilder], Value]) -> Build:
        return lambda b: b.ret(llc.emit_inline(dict_probe0_gen_inline, b, SYMS, [
            (b.param('obj'), P), (b.param('key'), P), (b.param('h'), I), (flag(b), W), (b.param('tid'), U)]))

    measure('dict_probe0_gen_inline(is_int = a runtime value)', gen(lambda b: b.param('flag')), archs)
    measure('dict_probe0_gen_inline(is_int = Const(1))  [as lowering passes it]', gen(lambda b: Const(1)), archs)
    measure('dict_probe0_gen_inline(is_int = Const(0))  [as lowering passes it]', gen(lambda b: Const(0)), archs)
    measure('generic_item_tp(tp = a loaded runtime value)', lambda b: b.ret(llc.emit_inline(generic_item_tp, b, SYMS, [
        (b.param('obj'), P), (b.load(b.add(b.param('obj'), OB_TYPE_OFF), ty=Ty.L), P), (b.param('h'), I)])), archs)
    measure('generic_item_tp(tp = Const(tuple))', lambda b: b.ret(llc.emit_inline(generic_item_tp, b, SYMS, [
        (b.param('obj'), P), (Const(TUPLE_TYPE_ADDR), P), (b.param('h'), I)])), archs)


def table_backend(archs: ta.Sequence[str]) -> None:
    print('2. A type the helper reads for itself, after a guard of it (what the backend removes on its own):')

    def plain(b: FunctionBuilder) -> None:
        _item(generic_item, b, b.param('obj'))

    def adjacent(b: FunctionBuilder) -> None:
        guard(b, b.param('obj'), tuple)
        _item(generic_item, b, b.param('obj'))

    def guard_ne(b: FunctionBuilder) -> None:
        guard(b, b.param('obj'), tuple, op='cnel')
        _item(generic_item, b, b.param('obj'))

    def body_ne(b: FunctionBuilder) -> None:
        guard(b, b.param('obj'), tuple)
        _item(generic_item_ne, b, b.param('obj'))

    def call_between(b: FunctionBuilder) -> None:
        guard(b, b.param('obj'), tuple)
        b.call(Const(SYMS['Py_IncRef']), [(Ty.L, b.param('key'))], ty=None)
        _item(generic_item, b, b.param('obj'))

    def store_between(b: FunctionBuilder) -> None:
        guard(b, b.param('obj'), tuple)
        b.store(b.param('h'), b.add(b.param('key'), 16), ty=Ty.L)
        _item(generic_item, b, b.param('obj'))

    def rederived(b: FunctionBuilder) -> None:
        guard(b, b.and_(b.param('obj'), -2), tuple)
        _item(generic_item, b, b.and_(b.param('obj'), -2))  # (`e.obj(v)`: untagged again at every op that uses v)

    measure('generic_item, no guard', plain, archs)
    measure('guard tuple; generic_item (same object temp, nothing between)', adjacent, archs)
    measure('... the guard spelled `cnel`', guard_ne, archs)
    measure('... the helper\'s test spelled `!=`', body_ne, archs)
    measure('... a C call between', call_between, archs)
    measure('... a store through another pointer between', store_between, archs)
    measure('... the object untagged again for the helper (hir\'s shape)', rederived, archs)


def table_told(archs: ta.Sequence[str]) -> None:
    print('4. Told the type (`exact`) and not, after the guard hir emits (the object untagged again for the helper):')

    def helper(fn: ta.Any, args: ta.Callable[[FunctionBuilder, Value], list], cls: type, exact: dict | None) -> Build:
        def build(b: FunctionBuilder) -> None:
            guard(b, b.and_(b.param('obj'), -2), cls)
            b.ret(llc.emit_inline(fn, b, SYMS, args(b, b.and_(b.param('obj'), -2)), exact=exact))

        return build

    def gen_args(b: FunctionBuilder, obj: Value) -> list:
        return [(obj, P), (b.param('key'), P), (b.param('h'), I), (Const(1), W), (b.param('tid'), U)]

    for fn, args in (
            (dict_probe0_str_inline, _probe_args),
            (dict_probe0_gen_inline, gen_args),
            (dict_probe0_contains_str_inline, _probe_args),
            (dict_probe0_contains_gen_inline, gen_args),
    ):
        for cls in (dict, frozendict):
            measure(f'{fn.__name__}, a {cls.__name__}: not told', helper(fn, args, cls, None), archs)
            measure(f'{fn.__name__}, a {cls.__name__}: told', helper(fn, args, cls, {'dict_obj': cls}), archs)

    def ord_args(b: FunctionBuilder, obj: Value) -> list:
        return [(obj, P)]

    for cls in (str, bytes):
        measure(f'ord_fast_inline, a {cls.__name__}: not told', helper(ord_fast_inline, ord_args, cls, None), archs)
        measure(f'ord_fast_inline, a {cls.__name__}: told', helper(ord_fast_inline, ord_args, cls, {'obj': cls}), archs)

    def item_told(b: FunctionBuilder) -> None:
        b.ret(llc.emit_inline(generic_item, b, SYMS, [(b.param('obj'), P), (b.param('h'), I)], exact={'obj': tuple}))

    measure('generic_item: told a tuple (no guard here at all)', item_told, archs)


##
# What the optimizing tier emits.


_REAL_SRC = '''
def f_dict_NAME(d, k):
    return d[k]

def f_frozendict_NAME(d, k):
    return d[k]
'''


def table_real() -> None:
    print('3. `d[k]` as the optimizing tier compiles it (frameless entry, amd64 or this machine\'s):')
    from paal.hir.lowering import builtins as lowering_builtins  # noqa: PLC0415
    from paal.hir.testing import drive  # noqa: PLC0415
    from paal.hir.testing import graph_of  # noqa: PLC0415
    from paal.hir.testing import hir_session  # noqa: PLC0415

    # (the switch of one measurement, docs/102: where the tree no longer has it, the code is the told kind)
    settings = {'not told': False, 'told': True} if hasattr(lowering_builtins, 'SITE_TYPES') else {'told': True}
    with tempfile.NamedTemporaryFile('r', suffix='.il') as log:
        os.environ['PAAL_DIAG'] = json.dumps({'dump': 'il', 'dump_file': log.name})  # (a diagnostic: the IL, to a file)
        d = {'alpha': 1, 'beta': 2, 'gamma': 3}
        graphs = {}
        with hir_session():
            for n, (label, told) in enumerate(settings.items()):
                if len(settings) > 1:
                    lowering_builtins.SITE_TYPES = told
                ns: dict[str, ta.Any] = {}
                exec(compile(_REAL_SRC.replace('NAME', f'v{n}'), '<llpyfacts>', 'exec'), ns)  # noqa: S102
                for name, arg in ((f'f_dict_v{n}', d), (f'f_frozendict_v{n}', frozendict(d))):
                    drive(ns[name], [(arg, 'alpha'), (arg, 'beta')])
                    graphs[name] = (label, graph_of(ns[name]))

        os.environ.pop('PAAL_DIAG')
        lines = log.read().splitlines()

    arch = 'arm64' if os.uname().machine in ('arm64', 'aarch64') else 'amd64'
    for name, (label, graph) in graphs.items():
        start = max(
            i for i, ln in enumerate(lines)
            if ln.startswith('function') and f'_hir_{name}__' in ln and '_fl(' in ln
        )
        body = lines[start:next(i for i in range(start, len(lines)) if lines[i] == '}') + 1]
        type_pat = re.compile(rf'ceql %\w+, ({id(dict)}|{id(frozendict)})$')
        tests = ['dict' if str(id(dict)) in ln else 'frozendict' for ln in body if type_pat.search(ln)]
        ops = [ln.strip().split('  @')[0] for ln in graph.splitlines() if 'GuardType' in ln or 'Dict' in ln]
        il = sum(1 for ln in body if ln.startswith('\t') and not ln.strip().startswith('#'))
        asm = _asm_insts(qbe_to_asm('\n'.join(body) + '\n', arch))
        print(f'  {name[:-3]:13} {label:9} {il:4d} IL instructions, {asm:4d} {arch} instructions; '
              f'tests of the dict\'s type against: {", ".join(tests)}   [{" / ".join(ops)}]')


def _main() -> None:
    archs = ('amd64', 'arm64')
    if '--real' not in sys.argv:
        table_census()
        table_constants(archs)
        table_backend(archs)
    table_real()
    if '--real' not in sys.argv:
        table_told(archs)


if __name__ == '__main__':
    _main()
