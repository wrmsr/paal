"""Run next to executing.py and asts.py with python -m pytest -q test_executing.py."""
import ast
import concurrent.futures as cf
import gc
import linecache
import sys
import threading
import weakref

import pytest

from .. import executing
from ..executing import ArgsRenderer


##
# Calls and arguments


def _capture(*args, **kwargs):
    return executing.Source.executing(sys._getframe(1))


def _render(*args):
    return ArgsRenderer().render_args(*args)


def test_renderer():
    assert ArgsRenderer.smoketest()

    def foo(x):
        return x + 1

    left, right = _render(foo(3) + 2, 8)
    assert f'{left} != {right}' == '(foo(3) + 2 = 6) != 8'
    assert _render(1 and None)[0].expr == '1 and None'  # noqa: SIM223  # Check a constant-folded expression.
    assert _render(*[1]) is None
    assert ArgsRenderer(back=1000).render_args() is None


def test_original_renderer_interface():
    def capture(*values):
        frame = sys._getframe(1)
        call = executing.Source.executing(frame).node
        source = executing.Source.for_frame(frame)
        tokens = source.asttokens()
        return [(tokens.get_text(arg), arg.first_token.start[1], arg.last_token.string) for arg in call.args]  # type: ignore  # noqa

    result = capture('π', [
        1,  # keep
        2,
    ])
    assert result == [("'π'", 21, "'π'"), ('[\n        1,  # keep\n        2,\n    ]', 26, ']')]


def test_render_multiline():
    args = _render(
        'π',
        dict(
            x=1,  # keep
            y=2,
        ),
    )
    assert args[0].is_literal_expr
    assert args[1].expr == 'dict(\n    x=1,  # keep\n    y=2,\n)'
    assert not args[1].is_literal_expr


def test_adjacent_and_nested_calls():
    a, b = _capture(1), _capture(_capture(2))
    assert a.text() == '_capture(1)'
    assert b.text() == '_capture(_capture(2))'
    assert a.source is b.source
    assert a.node is not b.node
    assert a.statements == b.statements
    stmt, = b.statements
    assert isinstance(stmt, ast.Assign)
    assert b.node.parent is stmt.value
    assert b.code_qualname() == test_adjacent_and_nested_calls.__qualname__
    start, end = b.text_range()
    assert b.source.text[start:end] == b.text()


def test_calls_inside_rewritten_assert():
    assert _capture(1, _capture(2)).text() == '_capture(1, _capture(2))'


def test_multiline_unicode_and_spelling():
    π = 3  # noqa
    ex = _capture(
        π + 0x_FF,  # first
        r'\n' 'β',  # noqa
        k=π,
    )
    assert ex.source.get_text(ex.node.args[0]) == 'π + 0x_FF'
    assert ex.source.get_text(ex.node.args[1]) == r"r'\n' 'β'"
    assert ex.source.get_text(ex.node.keywords[0]) == 'k=π'
    assert ex.text() == ast.get_source_segment(ex.source.text, ex.node)
    assert '# first' in ex.text()


def test_specialization_and_node_identity():
    def site():
        return _capture(*[1, 2], **{'k': 3})  # noqa

    first = site()
    for _ in range(100):
        assert site().node is first.node
    assert first.text() == "_capture(*[1, 2], **{'k': 3})"


def test_comprehensions_lambda_and_f_string():
    a = [_capture(x) for x in (1, 2)]
    b = next(_capture(y) for y in range(1))
    c = (lambda z: _capture(z))(1)  # noqa
    d = f'🦊{_capture(42).text()}'
    assert [ex.text() for ex in a] == ['_capture(x)'] * 2
    assert b.text() == '_capture(y)'
    assert c.text() == '_capture(z)'
    assert d == '🦊_capture(42)'


def test_multiline_method_chain():
    class Receiver:
        π = staticmethod(_capture)  # noqa

    ex = (
        Receiver()
        .π(42, y=1)
    )
    assert isinstance(ex.node, ast.Call)
    assert ex.text() == 'Receiver()\n        .π(42, y=1)'


def test_renderer_back_depth():
    def inner(v):
        return ArgsRenderer(back=2).render_args(v)

    def outer(x):
        return inner(x)

    def mismatch():
        return ArgsRenderer(origin=sys._getframe(1)).render_args('extra', 'values')

    assert str(outer(2 * 3)[0]) == '(2 * 3 = 6)'
    assert mismatch() is None
    with pytest.raises(TypeError):
        ArgsRenderer(origin='not a frame')  # type: ignore


##
# Tracebacks, suspended frames and implicit operations


def test_traceback_keeps_original_call_site():
    def fail(value):
        raise ValueError(value)

    try:
        fail(4 + 5)
    except ValueError as exc:
        tb = exc.__traceback__
        ex = executing.Source.executing(tb)  # type: ignore
        args = ArgsRenderer(tb).render_args(9)
        assert ex.lasti == tb.tb_lasti != tb.tb_frame.f_lasti  # type: ignore
        assert ex.text() == 'fail(4 + 5)'
        assert str(args[0]) == '(4 + 5 = 9)'  # type: ignore
        assert isinstance(executing.Source.executing(tb.tb_next).node, ast.Raise)  # type: ignore
    else:
        pytest.fail('expected ValueError')


@pytest.mark.parametrize(('expr', 'kind'), [
    ('1 / 0', ast.BinOp),
    ('+"abc"', ast.UnaryOp),
    ('{}["no"]', ast.Subscript),
    ('None.attr', ast.Attribute),
    ('0 < None', ast.Compare),
    ('unknown', ast.Name),
    ('int("bad")', ast.Call),
])
def test_exception_nodes(expr, kind):
    name = '<fault>'
    with pytest.raises(Exception) as caught:  # noqa
        eval(compile(expr, name, 'eval'), {})  # noqa
    tb = caught.value.__traceback__
    while tb.tb_next:  # type: ignore
        tb = tb.tb_next  # type: ignore
    ex = executing.Source(name, expr).at(tb)  # type: ignore
    assert isinstance(ex.node, kind)
    assert ex.text() == expr


class _Probe:
    def __add__(self, other):
        return executing.Source.executing(sys._getframe(1))

    __getitem__ = __lt__ = __add__

    def __neg__(self):
        return executing.Source.executing(sys._getframe(1))

    attr = property(__neg__)


def test_operator_callbacks():
    obj = _Probe()
    assert (obj + 3).text() == 'obj + 3'
    assert obj[3].text() == 'obj[3]'
    assert (obj < 3).text() == 'obj < 3'
    assert (-obj).text() == '-obj'
    assert obj.attr.text() == 'obj.attr'


def test_decorator_factory_and_application():
    seen = []

    def decorate(fn):
        seen.append(executing.Source.executing(sys._getframe(1)))
        return fn

    def factory():
        seen.append(executing.Source.executing(sys._getframe(1)))
        return decorate

    @decorate
    @factory()
    def target():
        pass

    factory_call, inner, outer = seen
    assert isinstance(factory_call.node, ast.Call)
    assert factory_call.decorator is None
    assert inner.decorator is factory_call.node
    assert isinstance(inner.node, ast.FunctionDef)
    assert outer.node is inner.node
    assert outer.source.get_text(outer.decorator) == 'decorate'


def test_context_manager_calls():
    seen = []

    class Manager:
        def __init__(self, *args):
            seen.append(executing.Source.executing(sys._getframe(1)))

        def __enter__(self):
            seen.append(executing.Source.executing(sys._getframe(1)))

        def __exit__(self, *exc):
            seen.append(executing.Source.executing(sys._getframe(1)))

    with Manager(None, None, None):
        pass

    factory, enter, exit_ = seen
    assert factory.text() == 'Manager(None, None, None)'
    assert isinstance(enter.node, ast.With)
    assert enter.node is exit_.node


def test_suspended_generator():
    def generate():
        yield 42

    gen = generate()
    try:
        assert next(gen) == 42
        assert executing.Source.executing(gen.gi_frame).text() == 'yield 42'
    finally:
        gen.close()


def test_await():
    class Pause:
        def __await__(self):
            yield 1

    async def run():
        await Pause()

    coro = run()
    try:
        assert coro.send(None) == 1
        ex = executing.Source.executing(coro.cr_frame)  # type: ignore
        assert isinstance(ex.node, ast.Await)
        assert ex.text() == 'await Pause()'
    finally:
        coro.close()


##
# Source discovery and lifetime


def test_missing_and_registered_source():
    name = '<test_executing_dynamic>'
    src = 'x = _capture("α")\n'
    code = compile(src, name, 'exec')
    env = {'_capture': _capture}
    exec(code, env)
    assert env['x'].node is None  # type: ignore
    assert env['x'].text() == ''  # type: ignore
    assert env['x'].text_range() == (0, 0)  # type: ignore

    try:
        linecache.cache[name] = (len(src), None, [src], name)
        exec(code, env)
        assert env['x'].text() == '_capture("α")'  # type: ignore
    finally:
        linecache.cache.pop(name, None)


# def test_missing_debug_ranges():
#     result = subprocess.run(
#         [
#             sys.executable, '-S', '-X', 'no_debug_ranges', '-c',
#             'import asts; print(asts.ArgsRenderer.smoketest())',
#         ],
#         cwd=os.path.dirname(__file__),
#         capture_output=True,
#         timeout=15,
#         check=True,
#     )
#     assert result.stdout.strip() == b'False'


def test_loader_cache_and_subclass(tmp_path):
    class Local(executing.Source):
        pass

    path = tmp_path / 'demo.py'
    path.write_text('first()\n')
    a = Local.for_filename(path)
    assert type(a) is Local
    assert a is Local.for_filename(path)
    assert a is not executing.Source.for_filename(path)
    path.write_text('different()\n')
    assert Local.for_filename(path).text == 'different()\n'
    assert a.text == 'first()\n'
    executing.clear_cache()
    assert a is not Local.for_filename(path)


def test_malformed_source():
    src = executing.Source('<invalid>', 'x = (')
    assert src.tree is None
    assert src.asttokens().tokens == []
    with pytest.raises(TypeError):
        executing.Source.executing(None)  # type: ignore


def test_statements_and_padding():
    src = executing.Source('<sample>', 'def f():\r\n    x=1; y=2\r\n    return (\r\n        x + y\r\n    )')
    a, b, ret = src.tree.body[0].body  # type: ignore
    assert src.statements_at_line(2) == {a, b}
    assert src.statements_at_line(4) == {ret}
    assert src.get_text(ret, padded=True) == '    return (\r\n        x + y\r\n    )'
    assert src.get_text(ret.value) == 'x + y'
    assert src.get_text(src.tree) == ''


def test_cache_does_not_retain_frame_locals():
    class Data:
        pass

    def run():
        data = Data()
        ex = _capture(data)
        return weakref.ref(data), ex.node

    ref, node = run()
    gc.collect()
    assert isinstance(node, ast.Call)
    assert ref() is None


def test_concurrent_lookup():
    def run(x):
        return _capture(x).node

    executing.clear_cache()
    with cf.ThreadPoolExecutor(8) as pool:
        results = list(pool.map(run, range(64)))
    assert isinstance(results[0], ast.Call)
    assert all(n is results[0] for n in results)


def test_concurrent_cold_read(tmp_path):
    path = tmp_path / 'fresh.py'
    path.write_text('result = f(42)\n')
    start = threading.Barrier(8, timeout=10)

    def load(_):
        start.wait()
        return executing.Source.for_filename(path).tree.body[0].value  # type: ignore

    with cf.ThreadPoolExecutor(8) as pool:
        nodes = list(pool.map(load, range(8)))
    assert isinstance(nodes[0], ast.Call)
    assert all(n is nodes[0] for n in nodes)
