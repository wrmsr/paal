# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
# @paal-precheck-allow-any-unicode
"""
`==` and `!=` of two strs as an instruction of the graph (ops.StrEqual, docs/86): a flag where the instruction
left as it was made a bool in the frame - held to the interpreter on every way out, with operands that are not
strs, that only look like them, and that say something else when asked.
"""
import textwrap
import typing as ta

import pytest

from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


class Text(str):
    __slots__ = ()

    def __eq__(self, other):
        return 'asked'

    def __ne__(self, other):
        return 'asked again'

    __hash__ = str.__hash__


def same(a, b):
    return a == b, a != b


def kind(c):
    if c == '"':
        return 'quote'
    if c == '{' or c == '[':
        return 'open'
    if c != ' ' and c != '\n':
        return 'other'
    return 'space'


def scan(text):
    n = 0
    for c in text:
        if c == ',':
            n += 1
        elif c != ' ':
            n += 100
    return n


def chosen(a, b, x):
    return x if a == b else -x


_CASES: list[tuple[ta.Callable[..., ta.Any], list[ta.Any], list[ta.Any]]] = [
    (same, [('ab', 'ab'), ('ab', 'cd'), ('', 'x' * 40), ('é', 'é'), ('中', 'a')], [
        ('ab', 1), (None, 'ab'), (b'ab', 'ab'), (Text('ab'), 'ab'), ('ab', Text('ab')), (1.5, 1.5), ('ab', None)]),
    (kind, [('"',), ('{',), ('[',), (' ',), ('\n',), ('x',)], [(None,), (5,), (Text('"'),), (b'"',), ('',), ('ab',)]),
    (scan, [('a, b, c',), (', ,',), ('',)], [((',', 5, ' '),), ([Text(','), ','],), (b',,',), (None,)]),
    (chosen, [('a', 'a', 3), ('a', 'b', 3)], [('a', None, 3), (Text('a'), 'a', 2.5), (1, 1, 'x')]),
]


@pytest.mark.parametrize(('fn', 'typical', 'others'), _CASES, ids=[c[0].__name__ for c in _CASES])
def test_two_strs_compared_are_the_interpreters_on_every_way_out(fn, typical, others) -> None:
    md = check(fn, typical, others)
    assert md['kind'] == 'hir', md


def _fresh(fn):
    import types  # noqa: PLC0415

    return types.FunctionType(fn.__code__.replace(), fn.__globals__, fn.__name__)


def test_the_compare_is_a_flag_and_the_branch_on_it_a_branch() -> None:
    fresh = _fresh(kind)
    with hir_session():
        drive(fresh, [('"',), ('{',), ('[',), (' ',), ('\n',), ('x',)])
        graph = graph_of(fresh)
    assert 'StrEqual eq' in graph and 'StrEqual ne' in graph, graph
    assert 'Generic COMPARE_OP' not in graph and 'BoxBool' not in graph, graph
    # the constant is known to be a str: one guard, for the operand that is not
    assert graph.count('GuardType str') == 1, graph


def test_operands_that_have_been_other_things_stay_the_instruction() -> None:
    fresh = _fresh(same)
    with hir_session():
        drive(fresh, [('ab', 'ab'), ('ab', 5), (None, 'ab')])
        graph = graph_of(fresh)
    assert 'StrEqual' not in graph and ('Generic COMPARE_OP' in graph or 'PolyEq' in graph), graph


def test_str_slice() -> None:
    class TextSub(str):
        __slots__ = ()

        def __getitem__(self, item):
            return 'sub:' + super().__getitem__(item)

    def cut(s, a, b):
        return s[a:b]

    def tail(s, a):
        return s[a:]

    def head(s, b):
        return s[:b]

    check(
        cut,
        [('abcdef', 1, 4), ('abcdef', -4, -1), ('abcdef', 4, 2), ('abcdef', -100, 100), ('é中x', 0, 2)],
        [('abcdef', True, 4), ('abcdef', 0, 10**18), (TextSub('abcdef'), 1, 4), ([1, 2, 3, 4], 1, 3)],
    )
    check(tail, [('abcdef', 2), ('abcdef', -2), ('abcdef', 99)], [(TextSub('abcdef'), 1)])
    check(head, [('abcdef', 3), ('abcdef', -2), ('abcdef', 0)], [(TextSub('abcdef'), 2)])

    with hir_session():
        drive(cut, [('abcdef', 1, 4), ('abcdef', -3, -1)])
        assert 'StrSlice' in graph_of(cut)
        assert cut('hello world', 0, 5) == 'hello'
        assert cut('hello', 3, 1) == ''
        assert cut('hello', -10, 10) == 'hello'
        assert cut(TextSub('hello'), 1, 4) == 'sub:ell'

        drive(tail, [('abcdef', 2), ('abcdef', 0)])
        assert 'StrSlice' in graph_of(tail)
        assert tail('abcdef', 2) == 'cdef'

        drive(head, [('abcdef', 3), ('abcdef', 1)])
        assert 'StrSlice' in graph_of(head)
        assert head('abcdef', 3) == 'abc'


def test_str_concat() -> None:
    class TextAdd(str):
        __slots__ = ()

        def __add__(self, other):
            return 'sub:' + super().__add__(other)

    def join2(a, b):
        return a + b

    def accum(xs):
        out = ''
        for x in xs:
            out += x
        return out

    def const_join():
        a = 'foo'
        b = 'bar'
        return a + b

    check(
        join2,
        [('ab', 'cd'), ('', 'x'), ('é', '中')],
        [(TextAdd('a'), 'b'), ('a', TextAdd('b')), (1, 2), ([1], [2]), ('a', 1)],
    )
    check(accum, [(['a', 'b', 'c'],), (['', 'é', '中'],)], [([TextAdd('a'), 'b'],)])

    with hir_session():
        drive(join2, [('ab', 'cd'), ('x', 'y')])
        g = graph_of(join2)
        assert 'StrConcat' in g and 'BINARY_OP' not in g, g
        assert join2('hello ', 'world') == 'hello world'
        assert join2(TextAdd('a'), 'b') == 'sub:ab'

        drive(accum, [(['a', 'b', 'c'],)])
        ga = graph_of(accum)
        assert 'StrConcat' in ga and 'BINARY_OP' not in ga, ga
        assert accum(['x', 'y', 'z']) == 'xyz'

        drive(const_join, [()])
        gc_g = graph_of(const_join)
        assert 'StrConcat' not in gc_g and "'foobar'" in gc_g, gc_g
        assert const_join() == 'foobar'


def test_fstring_int_to_str_and_variadic_str_concat() -> None:
    """
    Wave 5: `IntToStr` (small-int table, 1/2-digit compact, INT64_MIN, big int fallback) + variadic `StrConcat`
    (2/3/N-arg compact ASCII + Unicode/long fallback) + `str(int)` -> pure, zero Generic, frameless.
    """

    from ... import api

    def fmt3(sku, qty):
        return f'{sku}:{qty}'

    def fmt5(a, b, c):
        return f'[{a}]={b + 1}({c})'

    def int_str(x):
        return str(x)

    with hir_session(direct_entries=True):
        drive(fmt3, [('s1', 1), ('s2', 2)])
        g3 = graph_of(fmt3)
        assert 'IntToStr' in g3 and 'StrConcat' in g3 and 'FORMAT_SIMPLE' not in g3 and 'BUILD_STRING' not in g3, g3
        assert (api.get_compiled_metadata(fmt3.__code__) or {}).get('frameless_offset') is not None
        assert fmt3('abc', 10**15) == f'abc:{10**15}'
        assert fmt3('hé', 10**30) == f'hé:{10**30}'

        drive(fmt5, [('k', 10, 'ok'), ('m', 20, 'go')])
        g5 = graph_of(fmt5)
        assert 'IntToStr' in g5 and 'StrConcat' in g5 and 'BUILD_STRING' not in g5, g5
        assert (api.get_compiled_metadata(fmt5.__code__) or {}).get('frameless_offset') is not None
        assert fmt5('a', 999999, 'b') == '[a]=1000000(b)'

        drive(int_str, [(1,), (2,)])
        gi = graph_of(int_str)
        assert 'IntToStr' in gi, gi
        assert int_str(-10**15) == str(-10**15)
        assert int_str(10**30) == str(10**30)

    check(
        fmt3,
        [('s1', 0), ('s2', 5), ('long_prefix_0123456789', -1234567)],
        [
            ('s3', 1024),
            ('s4', -65),
            ('s5', 10**15),
            ('s6', -(10**15)),
            ('s7', -(1 << 63)),
            ('s8', 10**30),
            ('héllo', 42),
            ('', 0),
            ('x', 3.5),
        ],
    )
    check(
        fmt5,
        [('k', 10, 'ok'), ('longer_key_1234567890', -50, 'longer_suffix_1234567890')],
        [('é', 10**14, '中'), ('', -1, ''), ('a', 10**25, 'b')],
    )
    check(int_str, [(0,), (42,), (-64,), (1023,)], [(1024,), (-65,), (10**15,), (-(1 << 63),), (10**30,), ('hi',)])


def test_compact_ascii_str_methods_and_unicode_fallbacks() -> None:
    """Wave 5: `paal_str_{strip0,lstrip0,rstrip0,lower,upper,startswith1,endswith1}` ASCII fast paths & fallbacks."""

    from ... import api

    def clean_match(w, pre, suf):
        s = w.strip().lower()
        return s.startswith(pre) and s.endswith(suf)

    def lr_upper(w):
        return w.lstrip().rstrip().upper()

    with hir_session(direct_entries=True):
        drive(clean_match, [('  Alpha123  ', 'alpha', '123'), ('  Beta  ', 'be', 'ta')])
        g = graph_of(clean_match)
        assert 'll_str_strip0' in g and 'll_str_lower' in g, g
        assert 'll_str_startswith1' in g and 'll_str_endswith1' in g, g
        assert (api.get_compiled_metadata(clean_match.__code__) or {}).get('frameless_offset') is not None
        assert clean_match('\u00a0Straße\u3000', 'stra', 'ße') is True
        assert clean_match('  Alpha  ', ('al', 'be'), ('ha', 'zz')) is True

        drive(lr_upper, [('  abc  ',), ('xyz',)])
        gu = graph_of(lr_upper)
        assert 'll_str_lstrip0' in gu and 'll_str_rstrip0' in gu and 'll_str_upper' in gu, gu
        assert lr_upper('\u00a0café\u3000') == 'CAFÉ'

    check(
        clean_match,
        [('  Alpha123  ', 'alpha', '123'), ('plain', 'pl', 'in'), ('   ', '', '')],
        [
            ('\t\n\x0b\x0c\r\x1c\x1d\x1e\x1f  AbC_0123456789_XYZ  \x1f\r\n', 'abc', 'xyz'),
            ('\u00a0\u2003Straße\u3000', 'str', 'sse'),
            ('  ÉCOLE  ', 'éc', 'le'),
            ('  alpha  ', ('al', 'be'), ('ha', 'ta')),
            ('hi', 'longer_than_hi', 'x'),
        ],
    )
    check(
        lr_upper,
        [('  abc  ',), ('ALREADY_UPPER',), ('\t\nhello_world_0123456789\r\n',)],
        [('\u00a0café\u3000',), ('ß',), ('   \x1c\x1d\x1e\x1f  ',)],
    )


def test_wave2_bytes_bytearray_str_ord_and_ll_methods() -> None:
    """
    Wave 2: `BytesSlice`, `BytesToInt`/`BytesSliceToInt` (`GuardCFunction`), `ByteArrayExtend` + `STORE_SLICE`
    type guard, `VirtualSeqIter(bytes)` + slice elision, `StrOrdItem` fusion + CSE, compact-ASCII `paal_str_*`/
    `ll_bytes_join`/`ll_int_to_bytes1`, and `ForwardLoads` unboxed scalar field forwarding.
    """

    import types

    def b32_like(s, step):
        from_bytes = int.from_bytes
        ba = bytearray()
        total = 0
        for i in range(0, len(s), step):
            v = from_bytes(s[i:i + step])
            total += v
            ba += v.to_bytes(step)
        if len(ba) >= 2:
            ba[-2:] = b'=='
        return total, bytes(ba)

    def bytes_iter_sum(s, step):
        total = 0
        for i in range(0, len(s), step):
            for c in s[i:i + step]:
                total += c
        return total

    def str_scan(s):
        spaces = 0
        acc = 0
        for i in range(len(s)):
            if s[i] == ' ' or s[i] == '\t':
                spaces += 1
            else:
                acc += ord(s[i])
        return spaces, acc

    def str_bytes_methods(parts, bparts, text, sep):
        j1 = sep.join(parts)
        j2 = b','.join(bparts)
        p1 = text.find(sep)
        p2 = text.find(sep, 2)
        sp = text.split(sep)
        flags = (
            text.isdigit(),
            text.isalpha(),
            text.isalnum(),
            text.isspace(),
        )
        return j1, j2, p1, p2, sp, flags

    class Cursor:
        def __init__(self, n):
            self.cur = 0
            self.end = n

        def advance(self, step):
            self.cur += step
            done = self.cur >= self.end
            return done, self.cur - 1

    check(
        b32_like,
        [(b'hello world 123', 5), (b'abcdef', 3)],
        [(b'', 5), (b'0123456789abcdef', 8), (b'ab', 1)],
    )
    check(
        bytes_iter_sum,
        [(b'hello world 1234', 8), (b'abc', 2)],
        [(b'', 4), (b'x', 8)],
    )
    check(
        str_scan,
        [('a b\tc',), ('hello world',)],
        [('',), ('  \t\t',), ('café 🚀\t!',)],
    )
    check(
        str_bytes_methods,
        [
            (['aa', 'bb', 'cc'], [b'x', b'yy', b'zzz'], 'a:b:cd:e', ':'),
            (('1', '2'), (b'1',), '12345', ','),
        ],
        [
            ([], [], '', ':'),
            (['single'], [b'only'], '   \t\n', ' '),
            (['café', 'naïve'], [b'a', b'b'], 'alpha123', 'a'),
            (['a', 'b'], [b'a'], 'héllo:wörld', ':'),
        ],
    )
    check(
        lambda n, step: Cursor(n).advance(step),
        [(10, 3), (5, 5)],
        [(1, 2)],
    )

    with hir_session(direct_entries=True):
        f_b32 = types.FunctionType(b32_like.__code__.replace(), b32_like.__globals__, 'b32_like')
        drive(f_b32, [(b'hello world 123', 5)])
        g_b32 = graph_of(f_b32)
        assert 'BytesSliceToInt' in g_b32 and 'ByteArrayExtend' in g_b32, g_b32
        assert 'GuardCFunction' in g_b32 and 'll_int_to_bytes1' in g_b32, g_b32

        f_bi = types.FunctionType(bytes_iter_sum.__code__.replace(), bytes_iter_sum.__globals__, 'bytes_iter_sum')
        drive(f_bi, [(b'hello world 1234', 8)])
        g_bi = graph_of(f_bi)
        assert 'VirtualSeqIter slice bytes' in g_bi, g_bi

        f_sc = types.FunctionType(str_scan.__code__.replace(), str_scan.__globals__, 'str_scan')
        drive(f_sc, [('a b\tc',)])
        g_sc = graph_of(f_sc)
        assert g_sc.count('StrOrdItem') == 1 and 'Item str' not in g_sc, g_sc

        f_sm = types.FunctionType(
            str_bytes_methods.__code__.replace(), str_bytes_methods.__globals__, 'str_bytes_methods')
        drive(f_sm, [(['aa', 'bb'], [b'x', b'y'], 'a:b:c', ':')])
        g_sm = graph_of(f_sm)
        for hname in (
                'll_str_join',
                'll_bytes_join',
                'll_str_find1',
                'll_str_find2',
                'll_str_split1',
                'll_str_isdigit',
                'll_str_isalpha',
                'll_str_isalnum',
                'll_str_isspace',
        ):
            assert hname in g_sm, (hname, g_sm)

        c0 = Cursor(10)
        drive(Cursor.advance, [(c0, 2)])
        g_adv = graph_of(Cursor.advance)
        # Only 1 LoadField of `self.cur` (+ 1 of `self.end`), not 3!
        assert g_adv.count('LoadField') == 2, g_adv


def test_global_and_phi_ascii_frozenset_contains():
    ns: dict[str, ta.Any] = {}
    exec(
        textwrap.dedent("""
            SINGLE_SET = frozenset('abc\\x00\\x7f')
            ALT_SET = frozenset('xyzA0')

            def in_single(s):
                hits = 0
                for c in s:
                    if c in SINGLE_SET:
                        hits += 1
                return hits

            def in_phi(s, use_alt):
                chars = ALT_SET if use_alt else SINGLE_SET
                hits = 0
                for c in s:
                    if c in chars:
                        hits += 1
                return hits

            def in_phi_any(x, use_alt):
                chars = ALT_SET if use_alt else SINGLE_SET
                return x in chars
        """),
        ns,
    )
    in_single = ns['in_single']
    in_phi = ns['in_phi']
    in_phi_any = ns['in_phi_any']

    with hir_session(direct_entries=True):
        drive(in_single, [('abcde',), ('x\x00y\x7f',)])
        gs = graph_of(in_single)
        assert 'GuardGlobal' in gs and 'Contains frozenset' in gs, gs
        assert in_single('a\x00\x7fé') == 3
        assert in_single('zzz') == 0

        drive(in_phi, [('abxyz', False), ('abxyz', True)])
        gp = graph_of(in_phi)
        assert gp.count('GuardGlobal') >= 2 and 'Contains frozenset' in gp, gp
        assert in_phi('a\x00\x7fxyzA0é', False) == 3
        assert in_phi('a\x00\x7fxyzA0é', True) == 5

        drive(in_phi_any, [('a', False), ('x', True)])
        assert in_phi_any('a', False) is True
        assert in_phi_any('x', False) is False
        assert in_phi_any('ab', False) is False
        assert in_phi_any('', False) is False
        assert in_phi_any('é', False) is False
        assert in_phi_any(123, False) is False
        assert in_phi_any('A', True) is True

        # Rebinding a guarded global frozenset must deopt cleanly.
        ns['ALT_SET'] = frozenset('q')
        assert in_phi('qqx', True) == 2
        assert in_phi_any('q', True) is True
        assert in_phi_any('x', True) is False


def test_str_item_ascii_singleton_eq_and_shared_half_bitmask():
    """
    Verify `StrEqual(Item str, Const 1-char ASCII)` pointer-identity lowering and `Contains(frozenset)`
    with `Item str` needle + shared single-bit half-mask (e.g. `0x7f` in both TOML illegal char sets).
    """

    ns: dict[str, ta.Any] = {}
    exec(
        textwrap.dedent("""
            SET_A = frozenset('\\x00\\n\\x7f')
            SET_B = frozenset('\\x00\\x7f')

            def scan(s, alt):
                bad = SET_B if alt else SET_A
                quotes = 0
                slashes = 0
                illegals = 0
                not_illegals = 0
                i = 0
                n = len(s)
                while i < n:
                    c = s[i]
                    if c == '"':
                        quotes += 1
                    elif c == '\\\\':
                        slashes += 1
                    elif c in bad:
                        illegals += 1
                    if c not in bad:
                        not_illegals += 1
                    i += 1
                return quotes, slashes, illegals, not_illegals
        """),
        ns,
    )
    scan = ns['scan']

    with hir_session(direct_entries=True):
        drive(scan, [('hello"world\\n', False), ('abc\x7f\\def', True)])
        g = graph_of(scan)
        assert 'Contains frozenset' in g, g
        assert scan('a"b\\c\n\x00\x7fé🚀', False) == (1, 1, 3, 7)
        assert scan('a"b\\c\n\x00\x7fé🚀', True) == (1, 1, 2, 8)
        assert scan('"\x7f\x7f\\', False) == (1, 1, 2, 2)


def test_virtual_str_iter_and_enum() -> None:
    """
    `for ch in s:` (and `for i, ch in enumerate(s):` on known `str`) virtualizes to `VirtualSeqIter(str)` /
    `VirtualEnumIter(str)` with frameless `[FL]` compilation, zero deopts across ASCII / latin1 / UCS-2 /
    UCS-4 strings, exact mid-loop deopt/exception materialization via `ll_make_seq_iter_steal`, Vault
    relocation (including `ascii_strings_addr`), and cross-arch `amd64`/`arm64` codegen.
    """

    import builtins  # noqa: PLC0415

    from ... import _rt  # noqa: PLC0415
    from ... import get_compiled_metadata  # noqa: PLC0415
    from ...targets import Target  # noqa: PLC0415
    from ..profiling.reading import RecordedProfile  # noqa: PLC0415
    from ..profiling.store import ProfileStore  # noqa: PLC0415
    from ..runtime.compiling import Inputs  # noqa: PLC0415
    from ..runtime.compiling import generate  # noqa: PLC0415
    from ..runtime.compiling import plan_sites  # noqa: PLC0415
    from ..runtime.tiers import OPTIMIZING as _OPT_TIER  # noqa: PLC0415
    from ..vault.loader import materialize_artifact  # noqa: PLC0415
    from ..vault.reloc import compile_relocatable  # noqa: PLC0415

    class SubStr(str):
        __slots__ = ()

        def __iter__(self):
            return iter(['X', 'Y'])

    def count_bits(s: str) -> int:
        n = 0
        for ch in s:
            if ch == '0':
                n += 1
        return n

    def sum_ords(s: str) -> int:
        tot = 0
        for ch in s:
            tot += ord(ch)
        return tot

    def mid_loop_deopt(s: str, trigger: str, x: object) -> str:
        out: list[str] = []
        for ch in s:
            if ch == trigger:
                # Forces mid-loop deopt on non-int `x` while `VirtualSeqIter(str)` is live!
                out.append(str(x + 1))  # type: ignore[operator]
            else:
                out.append(ch)
        return ''.join(out)

    def enum_str(s: str) -> int:
        if len(s) == 0:
            return 0
        tot = 0
        for i, ch in enumerate(s):
            tot += (i + 1) * ord(ch)
        return tot

    def enum_mid_deopt(s: str, trigger: str, x: object) -> list[tuple[int, str]]:
        if len(s) == 0:
            return []
        out: list[tuple[int, str]] = []
        for i, ch in enumerate(s):
            if ch == trigger:
                out.append((i, str(x + 1)))  # type: ignore[operator]
            else:
                out.append((i, ch))
        return out

    samples = [
        '',
        'a',
        '010010110',
        'caf\u00e90\u00ff',
        '\u03b1\u03b20\u03b3',
        '\U0001f6000\U0001f389a',
    ]

    with hir_session():
        drive(count_bits, [('01010',), ('1100',)])
        g_cb = graph_of(count_bits)
        assert 'VirtualSeqIter' in g_cb and 'GetIter' not in g_cb, g_cb
        md_cb = get_compiled_metadata(count_bits.__code__) or {}
        assert md_cb.get('frameless_offset') is not None, md_cb
        d0 = _rt.get_code_state(count_bits.__code__)['deopts']
        for s in samples:
            assert count_bits(s) == s.count('0'), s
        assert _rt.get_code_state(count_bits.__code__)['deopts'] == d0

        drive(sum_ords, [('hello',), ('world',)])
        g_so = graph_of(sum_ords)
        assert 'VirtualSeqIter' in g_so and 'GetIter' not in g_so, g_so
        md_so = get_compiled_metadata(sum_ords.__code__) or {}
        assert md_so.get('frameless_offset') is not None, md_so
        d1 = _rt.get_code_state(sum_ords.__code__)['deopts']
        for s in samples:
            assert sum_ords(s) == sum(ord(c) for c in s), s
        assert _rt.get_code_state(sum_ords.__code__)['deopts'] == d1

        drive(enum_str, [('abcd',), ('xy',), ('',)])
        g_es = graph_of(enum_str)
        assert 'VirtualEnumIter str' in g_es, g_es
        md_es = get_compiled_metadata(enum_str.__code__) or {}
        assert md_es.get('frameless_offset') is not None, md_es
        d2 = _rt.get_code_state(enum_str.__code__)['deopts']
        for s in samples:
            assert enum_str(s) == sum((i + 1) * ord(c) for i, c in enumerate(s)), s
        assert _rt.get_code_state(enum_str.__code__)['deopts'] == d2

        # Mid-loop deopt and exception must materialize exact remaining str iterator (ASCII + non-ASCII).
        drive(mid_loop_deopt, [('ab!cd', '!', 5), ('xy', '!', 1)])
        assert 'VirtualSeqIter' in graph_of(mid_loop_deopt)
        assert mid_loop_deopt('ab!cd', '!', 2.5) == 'ab3.5cd'
        assert mid_loop_deopt('caf\u00e9!\u03b1\U0001f600', '!', 2.5) == 'caf\u00e93.5\u03b1\U0001f600'
        with pytest.raises(TypeError):
            mid_loop_deopt('ab!cd', '!', 'bad')

        drive(enum_mid_deopt, [('ab!cd', '!', 5), ('', '!', 1)])
        assert 'VirtualEnumIter' in graph_of(enum_mid_deopt)
        assert enum_mid_deopt('ab!cd', '!', 2.5) == [(0, 'a'), (1, 'b'), (2, '3.5'), (3, 'c'), (4, 'd')]
        assert enum_mid_deopt('\u03b1!\U0001f600', '!', 2.5) == [(0, '\u03b1'), (1, '3.5'), (2, '\U0001f600')]

        # Vault round-trip + cross-arch amd64/arm64 (exercises `obj_layout:ascii_strings_addr` relocation).
        for fn_v in (count_bits, sum_ords, enum_str):
            md = get_compiled_metadata(fn_v)
            assert md is not None and md.get('tier') == 'optimizing'
            prof = md.get('profile')
            assert isinstance(prof, ProfileStore)
            made = Inputs(
                tier=_OPT_TIER,
                profile=RecordedProfile(prof),
                dicts=(fn_v.__globals__, builtins.__dict__),
                site_plans=plan_sites(fn_v.__code__, RecordedProfile(prof)),
            )
            art = compile_relocatable(fn_v.__code__, made, direct_entries=True)
            assert art is not None
            loaded = materialize_artifact(
                art,
                fn_v.__code__,
                own_globals=fn_v.__globals__,
                own_builtins=builtins.__dict__,
                direct_entries=True,
                verify_epoch=False,
            )
            assert loaded.mem.size > 0
            for arch in ('amd64', 'arm64'):
                gen = generate(fn_v.__code__, made, target=Target(arch, 'linux'))
                assert len(gen.machine) > 0, arch

    check(
        count_bits,
        [('01010',), ('1100',)],
        [
            ('',),
            ('0',),
            ('caf\u00e90',),
            ('\u03b10\U0001f6000',),
            (SubStr('000'),),
            (['0', '1', '0'],),
        ],
    )
    check(
        mid_loop_deopt,
        [('ab!cd', '!', 5), ('xy', '!', 1)],
        [
            ('ab!cd', '!', 2.5),
            ('!z', '!', 2.5),
            ('ab!', '!', 2.5),
            ('caf\u00e9!\u03b1\U0001f600', '!', 2.5),
            ('ab!cd', '!', 'err'),
            ('', '!', 2.5),
        ],
    )
    check(
        enum_mid_deopt,
        [('ab!cd', '!', 5), ('', '!', 1)],
        [
            ('ab!cd', '!', 2.5),
            ('caf\u00e9!\U0001f600', '!', 2.5),
            ('ab!cd', '!', 'err'),
        ],
    )


def test_bytes_slice_to_int_negative_stop_range_sound():
    """`_range_bytes_to_int` must not assume an empty slice `(0, 0)` when `start >= 0` and `stop < 0`."""

    def const_neg_stop(b: bytes) -> int:
        x = int.from_bytes(b[5:-1])
        return 1 if x == 0 else x

    def dynamic_neg_stop(b: bytes, i: int) -> int:
        if i < 0:
            return -1
        x = int.from_bytes(b[i:i + (-6)])
        return 1 if x == 0 else x

    sample = b'\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a'
    check(
        const_neg_stop,
        [(sample,), (b'\x00' * 8,)],
        [(b'',), (b'\x01\x02\x03\x04\x05\x06',), (b'\xff' * 10,)],
    )
    check(
        dynamic_neg_stop,
        [(sample, 5), (sample, 10)],
        [(sample, 0), (sample, 4), (sample, -1), (b'\x01\x02', 1)],
    )
