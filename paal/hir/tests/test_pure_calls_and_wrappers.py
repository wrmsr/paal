# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Milestone 3 tests: pure list.append -> ListAppend, pure non-callback CallC(pure=True) with cold-path callee-frame
error unwinds & tracebacks, pure spliced CallRecord, (*args, **kwargs) & kwonly & CALL_KW splicing, virtual
*args/**kwargs elision, kwdefaults in-place & replacement invalidation, and fast CALL_FUNCTION_EX.
"""
import io
import sys
import typing as ta

from .. import testing
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_SRC = """
import abc
import io
import json
import re
import sys
import typing as ta


class Key(ta.NamedTuple):
    name: str


class Writer:
    def __init__(self, buf):
        self._buf = buf
        self._count = 0

    def _write(self, s):
        self._buf.write(s)
        self._count += 1

    def write_pair(self, a, b):
        self._write(a)
        self._write(b)
        return self._count

    def write_caught(self, s):
        try:
            self._buf.write(s)
            return 'ok'
        except TypeError:
            return 'bad-type'


class MiniParser:
    def __init__(self):
        self._stack = []
        self._state = 'INIT'
        self._key = None

    def _on_after_key(self, kind):
        if kind != 'COLON':
            raise ValueError('expected colon')
        k = self._key
        self._key = None
        self._stack.append('KEY')
        self._state = 'VALUE'
        return (Key(k),)

    def _end_array(self):
        if not self._stack or self._stack.pop() != 'ARRAY':
            raise ValueError('bad array')
        return self._state

    def step_key(self, k, kind):
        self._key = k
        return self._on_after_key(kind)

    def step_end(self):
        return self._end_array()


_WS = re.compile(r'[ \\t]*').match


def match_ws_len(s):
    if not s.startswith('x'):
        m = _WS(s, 0)
        return m.end()
    return 0


def check_token_and_str(s, box):
    t1 = box.tag
    tok = abc.get_cache_token()
    ok = s.startswith(t1)
    t2 = box.tag
    return ok, t2, tok >= 0


class TagBox:
    def __init__(self, tag):
        self.tag = tag


def append_items(xs, a, b):
    xs.append(a)
    xs.append(b + 1)
    return len(xs)


def _target_add(a, b):
    return a * 10 + b


def _varargs_forward(*args, **kwargs):
    if not args:
        raise TypeError('need args')
    return _target_add(*args, **kwargs)


def caller_varargs_forward(x, y):
    return _varargs_forward(x, y)


def _varargs_ops(*args, **kwargs):
    a, b = args
    return len(args), bool(args), bool(kwargs), args[0] + b + a


def caller_varargs_ops(x, y):
    return _varargs_ops(x, y)


def _varargs_escape(*args, **kwargs):
    return (args, kwargs, len(args))


def caller_varargs_escape(x, y):
    return _varargs_escape(x, y)


def _inspect_caller_locals():
    for _ in range(1):
        pass
    f = sys._getframe(1)
    return (f.f_code.co_name, f.f_locals['args'], f.f_locals['kwargs'])


def _varargs_inspect(*args, **kwargs):
    if not args:
        return None
    if args[0] == 0:
        return _inspect_caller_locals()
    return args[0] + 1


def caller_varargs_inspect(x):
    return _varargs_inspect(x)


def _kw_scale(x, *, scale=2, bias=1):
    return x * scale + bias


def caller_kw_default(x):
    return _kw_scale(x)


def caller_kw_named(x, s):
    return _kw_scale(x, scale=s)


def caller_kw_both(x, s, b):
    return _kw_scale(x, bias=b, scale=s)


def format_str_dumps(o, ensure_ascii):
    return json.dumps(o, ensure_ascii=ensure_ascii)


def _big_varargs_target(a, *args, **kwargs):
    # Has a cellvar so it stays un-spliced, exercising paal_call_function_direct's varargs fast path.
    _ = lambda: a  # noqa: E731
    return (a, args, kwargs)


def caller_unspliced_varargs(x, y):
    return _big_varargs_target(x, y, y + 1)


def _plain_ex_target(a, b):
    return a + b


def caller_plain_ex(fn, tup):
    return fn(*tup)
"""


def _ns() -> dict:
    ns: dict = {'__name__': 'paal_hir_pure_calls_and_wrappers'}
    exec(compile(_SRC, '<paal_hir_pure_calls_and_wrappers>', 'exec'), ns)  # noqa: S102
    return ns


def test_graph_shapes() -> None:
    ns = _ns()
    with hir_session():
        # 1. Pure list.append -> ListAppend (no CallC).
        drive(ns['append_items'], [lambda: ([], 'x', 3)])
        g_app = graph_of(ns['append_items'])
        assert 'ListAppend' in g_app and 'CallC' not in g_app, g_app

        # 2. Pure CallC(pure=True): StringIO.write allows splicing Writer._write cleanly with 0 callouts!
        drive(ns['Writer'].write_pair, [lambda: (ns['Writer'](io.StringIO()), 'a', 'b')])
        g_wr = graph_of(ns['Writer'].write_pair)
        assert 'GuardFunction Writer._write' in g_wr and 'CallC 1 ' in g_wr and ' pure' in g_wr, g_wr
        assert 'CallKnown' not in g_wr, g_wr

        # 3. Pure list.append + pure CallRecord(Key) + pure list.pop unlock MiniParser splicing!
        def mk_parser():
            p = ns['MiniParser']()
            p._stack.append('ARRAY')
            return p

        drive(ns['MiniParser'].step_key, [lambda: (ns['MiniParser'](), 'k', 'COLON')])
        g_pk = graph_of(ns['MiniParser'].step_key)
        assert 'GuardFunction MiniParser._on_after_key' in g_pk and 'ListAppend' in g_pk, g_pk
        assert 'CallRecord' in g_pk and ' pure' in g_pk and 'CallKnown' not in g_pk, g_pk

        drive(ns['MiniParser'].step_end, [lambda: (mk_parser(),)])
        g_pe = graph_of(ns['MiniParser'].step_end)
        assert 'GuardFunction MiniParser._end_array' in g_pe and 'CallC 0 ' in g_pe and ' pure' in g_pe, g_pe
        assert 'CallKnown' not in g_pe, g_pe

        # 4. Non-immutable GuardType on TagBox survives across pure CallC (get_cache_token + str.startswith)!
        drive(ns['check_token_and_str'], [('hello', ns['TagBox']('he'))])
        g_tok = graph_of(ns['check_token_and_str'])
        assert g_tok.count('GuardType TagBox') == 1 and ' pure' in g_tok, g_tok

        # 5. re.Pattern.match (non-pure CallC because _sre polls PyErr_CheckSignals) + re.Match.end (pure CallC).
        drive(ns['match_ws_len'], [('   abc',)])
        g_ws = graph_of(ns['match_ws_len'])
        assert g_ws.count('CallC') >= 2 and g_ws.count(' pure') >= 1, g_ws

        # 6. (*args, **kwargs) wrapper forwarding via CALL_FUNCTION_EX: BOTH wrapper & target spliced,
        # ZERO BuildTuple, ZERO BuildEmptyDict, ZERO Call, ZERO Generic CALL_FUNCTION_EX!
        drive(ns['caller_varargs_forward'], [(3, 4)])
        g_vf = graph_of(ns['caller_varargs_forward'])
        assert 'GuardFunction _varargs_forward' in g_vf and 'GuardFunction _target_add' in g_vf, g_vf
        assert 'BuildTuple' not in g_vf and 'BuildEmptyDict' not in g_vf, g_vf
        assert 'Call' not in g_vf and 'CALL_FUNCTION_EX' not in g_vf, g_vf

        # 7. Virtual tuple Truth/Length/Item/Unpack fold completely -> zero BuildTuple / BuildEmptyDict.
        drive(ns['caller_varargs_ops'], [(3, 4)])
        g_vo = graph_of(ns['caller_varargs_ops'])
        assert 'GuardFunction _varargs_ops' in g_vo and 'BuildEmptyDict' not in g_vo, g_vo
        assert 'Call' not in g_vo, g_vo

        # 8. CALL_KW splicing (default, named, reordered) + json.dumps -> JSONEncoder.encode -> pure C!
        drive(ns['caller_kw_default'], [(5,)])
        g_kd = graph_of(ns['caller_kw_default'])
        assert 'GuardFunction _kw_scale' in g_kd and 'Call' not in g_kd, g_kd

        drive(ns['caller_kw_named'], [(5, 3)])
        g_kn = graph_of(ns['caller_kw_named'])
        assert 'GuardFunction _kw_scale' in g_kn and 'Call' not in g_kn, g_kn

        drive(ns['format_str_dumps'], [('hello', True)])
        g_jd = graph_of(ns['format_str_dumps'])
        assert 'GuardFunction dumps' in g_jd and 'GuardFunction JSONEncoder.encode' in g_jd, g_jd
        assert 'CallC 1 ' in g_jd and ' pure' in g_jd, g_jd


def test_matches_interpreter_and_refcounts(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 8)
    ns = _ns()
    writer_cls = ns['Writer']
    parser_cls = ns['MiniParser']
    tag_box = ns['TagBox']

    def mk_parser(arr=True):
        p = parser_cls()
        if arr:
            p._stack.append('ARRAY')
        return p

    cases: list[tuple[ta.Callable[..., ta.Any], list, list]] = [
        (ns['append_items'], [lambda: ([], 'x', 3)], [lambda: ([1, 2], None, -5)]),
        (
            writer_cls.write_pair,
            [lambda: (writer_cls(io.StringIO()), 'a', 'b')],
            [lambda: (writer_cls(io.StringIO()), 'hi', 123)],
        ),
        (
            writer_cls.write_caught,
            [lambda: (writer_cls(io.StringIO()), 'a')],
            [lambda: (writer_cls(io.StringIO()), 123)],
        ),
        (
            parser_cls.step_key,
            [lambda: (parser_cls(), 'k', 'COLON')],
            [lambda: (parser_cls(), 'k', 'COMMA')],
        ),
        (
            parser_cls.step_end,
            [lambda: (mk_parser(True),)],
            [lambda: (mk_parser(False),)],
        ),
        (ns['match_ws_len'], [('   abc',)], [('abc',), ('\t\t',), (123,)]),
        (ns['check_token_and_str'], [('hello', tag_box('he'))], [('world', tag_box('he'))]),
        (ns['caller_varargs_forward'], [(3, 4)], [(0, -2), (1.5, 2.5), ('a', 2)]),
        (ns['caller_varargs_ops'], [(3, 4)], [(0, 1), (-2, 5)]),
        (ns['caller_varargs_escape'], [(3, 4)], [('a', 'b')]),
        (ns['caller_varargs_inspect'], [(5,)], [(0,), (-1,)]),
        (ns['caller_kw_default'], [(5,)], [(0,), (-3,)]),
        (ns['caller_kw_named'], [(5, 3)], [(2, -1)]),
        (ns['caller_kw_both'], [(5, 3, 7)], [(2, 0, -4)]),
        (ns['format_str_dumps'], [('hello', True)], [('a"b', True), ('café', False), (123, True), (3.5, True)]),
        (ns['caller_unspliced_varargs'], [(1, 2)], [('a', 'b')]),
        (ns['caller_plain_ex'], [(ns['_plain_ex_target'], (3, 4))], [(ns['_plain_ex_target'], ('a', 'b'))]),
    ]
    for fn, typical, others in cases:
        check(fn, typical, others)


def test_pure_c_exception_tracebacks_and_in_body_handlers() -> None:
    ns = _ns()
    writer_cls = ns['Writer']
    parser_cls = ns['MiniParser']

    def tb_names(fn, *args):
        try:
            fn(*args)
        except (TypeError, IndexError) as exc:
            tb = sys.exc_info()[2]
            out = []
            while tb is not None:
                out.append(tb.tb_frame.f_code.co_name)
                tb = tb.tb_next
            return type(exc).__name__, out[1:]
        raise AssertionError('did not raise')

    want_wr = tb_names(writer_cls.write_pair, writer_cls(io.StringIO()), 'ok', 999)

    def call_pop_empty(xs):
        return _do_pop(xs)

    def _do_pop(xs):
        return xs.pop()

    want_pop = tb_names(call_pop_empty, [])

    with hir_session():
        drive(writer_cls.write_pair, [lambda: (writer_cls(io.StringIO()), 'a', 'b')])
        assert tb_names(writer_cls.write_pair, writer_cls(io.StringIO()), 'ok', 999) == want_wr
        assert want_wr == ('TypeError', ['write_pair', '_write'])

        drive(call_pop_empty, [lambda: ([1, 2],)])
        assert tb_names(call_pop_empty, []) == want_pop
        assert want_pop == ('IndexError', ['call_pop_empty', '_do_pop'])

        # In-body try/except around a pure C call catches TypeError cleanly!
        def outer_caught(w, s):
            return w.write_caught(s)

        drive(outer_caught, [lambda: (writer_cls(io.StringIO()), 'ok')])
        assert outer_caught(writer_cls(io.StringIO()), 123) == 'bad-type'

        # Virtual *args / **kwargs materialized faithfully in f_locals when inspected!
        drive(ns['caller_varargs_inspect'], [(5,)])
        assert ns['caller_varargs_inspect'](0) == ('_varargs_inspect', (0,), {})
        assert parser_cls is not None


def test_kwdefaults_in_place_and_replacement_invalidation() -> None:
    ns = _ns()
    kw_scale = ns['_kw_scale']
    caller_kw_default = ns['caller_kw_default']

    with hir_session():
        drive(caller_kw_default, [(5,)])
        assert caller_kw_default(5) == 11  # 5 * 2 + 1

        # 1. Mutate __kwdefaults__ IN PLACE -> GuardGlobal dict watcher must invalidate immediately!
        kw_scale.__kwdefaults__['scale'] = 10
        assert caller_kw_default(5) == 51  # 5 * 10 + 1
        assert caller_kw_default(5) == 51

        # 2. Replace __kwdefaults__ dict entirely -> GuardFunction must invalidate immediately!
        kw_scale.__kwdefaults__ = {'scale': 3, 'bias': 7}
        assert caller_kw_default(5) == 22  # 5 * 3 + 7
        assert caller_kw_default(5) == 22
