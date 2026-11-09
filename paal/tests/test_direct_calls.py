"""
The optimizing tier's CALL (docs/42): a plain Python function called with exactly its positional parameters gets
CPython's CALL_PY_EXACT_ARGS treatment - its frame pushed and the arguments moved in - and everything else the general
vectorcall. Every callee shape that must take the general path, and every way a call can end, is checked against the
interpreter: results, exceptions with their tracebacks, generators, closures, recursion across data-stack chunks.
"""
import dataclasses
import sys
import traceback

import pytest

from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_compiled


##


def _plain(a, b):  # noqa: ANN001, ANN202
    return a * 10 + b


def _defaults(a, b=5):  # noqa: ANN001, ANN202
    return a - b


def _kwonly(a, *, k=3):  # noqa: ANN001, ANN202
    return a + k


def _star(*args, **kw):  # noqa: ANN002, ANN003, ANN202
    return len(args), sorted(kw)


def _gen(n):  # noqa: ANN001, ANN202
    yield from range(n)


def _raises(x):  # noqa: ANN001, ANN202
    return [][x]


def _closure_maker(k):  # noqa: ANN001, ANN202
    def inner(x):  # noqa: ANN001, ANN202
        return x + k
    return inner


_ADD7 = _closure_maker(7)


class _K:
    def m(self, x):  # noqa: ANN001, ANN201
        return (self.__class__.__name__, x)

    @staticmethod
    def s(x):  # noqa: ANN001, ANN205
        return -x


def _depth(n):  # noqa: ANN001, ANN202
    return 0 if n == 0 else 1 + _depth(n - 1)


def calls(x):  # noqa: ANN001, ANN202
    k = _K()
    return (
        _plain(x, 2),
        _defaults(x),
        _defaults(x, 1),
        _kwonly(x),
        _star(x, x, z=1),
        list(_gen(x)),
        _ADD7(x),
        k.m(x),
        _K.s(x),
        len([x, x]),
        _K().m(x),
    )


def caught(x):  # noqa: ANN001, ANN202
    try:
        return _raises(x)
    except IndexError as e:
        return [(f.name, f.lineno) for f in traceback.extract_tb(e.__traceback__) if f.filename == __file__]


def uncaught(x):  # noqa: ANN001, ANN202
    return _raises(x) + 1


def deep(n):  # noqa: ANN001, ANN202
    return _depth(n)


def _outcome(fn, *args):  # noqa: ANN001, ANN002, ANN202
    try:
        return 'ok', fn(*args)
    except Exception as e:  # noqa: BLE001
        frames = [(f.name, f.lineno) for f in traceback.extract_tb(e.__traceback__) if f.filename == __file__]
        return 'raised', type(e).__name__, frames


class _Shapes:
    def plain(self, x):  # noqa: ANN001, ANN201
        return ('plain', x)

    @staticmethod
    def st(x):  # noqa: ANN001, ANN205
        return ('static', x)

    @classmethod
    def cl(cls, x):  # noqa: ANN001, ANN206
        return ('class', cls.__name__, x)

    @property
    def prop(self):  # noqa: ANN201
        return lambda x: ('property', x)

    def __getattr__(self, name):  # noqa: ANN001, ANN204
        if name == 'dyn':
            return lambda x: ('getattr', x)
        raise AttributeError(name)


def method_forms(x):  # noqa: ANN001, ANN202
    # the uncached method-form LOAD_ATTR (_Py_LoadAttr_StackRefSteal) in every shape, then the call
    o = _Shapes()
    shadowed = _Shapes()
    shadowed.plain = lambda v: ('instance', v)  # type: ignore[method-assign]
    out = [o.plain(x), shadowed.plain(x), o.st(x), o.cl(x), o.prop(x), o.dyn(x)]
    lst: list = []
    lst.append(x)
    out.append(lst)
    out.append(sys.intern('a') * x)
    out.append(traceback.format_list([])[:0])
    try:
        o.missing(x)
    except AttributeError as e:
        out.append(('missing', str(e)))
    return out


class _MyList(list):
    pass


class _FmtStr(str):
    __slots__ = ()

    def __format__(self, spec: str) -> str:
        return 'custom'


def _err(fn, *a):  # noqa: ANN001, ANN002, ANN202
    try:
        return ('ok', fn(*a))
    except Exception as e:  # noqa: BLE001
        return (type(e).__name__, str(e))


def builtin_shapes(x):  # noqa: ANN001, ANN202
    # the C-function shapes called without vectorcall (docs/43), and each one's way out to the general path
    errors = []
    try:
        len(x)  # CALL_LEN's error: a direct CALL, not through *args
    except TypeError as e:
        errors.append(str(e))
    try:
        isinstance(x, 5)  # type: ignore[arg-type]  # CALL_ISINSTANCE's error
    except TypeError as e:
        errors.append(str(e))
    lst = [3, 1, 2]
    d = {1: 'one'}
    sub = _MyList([5])
    sub.append(x)              # a subclass receiver: not exactly the descriptor's type -> general path
    lst.append(x)              # METH_O method descriptor
    return (
        len(lst),              # METH_O builtin
        isinstance(x, int),    # METH_FASTCALL builtin
        min(lst),              # METH_FASTCALL | METH_KEYWORDS builtin
        getattr(d, 'get')(1),  # (a bound builtin method: METH_FASTCALL on a PyCFunction with self)
        d.get(x),              # METH_FASTCALL method descriptor
        d.get(1, 'dflt'),
        'abc'.upper(),         # METH_NOARGS method descriptor
        ','.join(['a', 'b']),  # METH_O method descriptor
        sub,
        lst,
        _err(len, x),                   # an error raised inside the C function
        _err(list.append, (), 1),       # self of the wrong type: the general path's TypeError
        _err(str.upper, 1),
        abs(-x),
        divmod(x + 7, 3),
        errors,
        len('abc'), len({1: 2}), isinstance(True, int), isinstance(x, (str, float)),
        f'{"plain"}:{_FmtStr("sub")}:{x}',  # FORMAT_SIMPLE: an exact str passes through, a subclass's __format__ runs
    )


class _Plain:
    def __init__(self, a, b):  # noqa: ANN001
        self.a, self.b = a, b

    def __eq__(self, o):  # noqa: ANN001, ANN204
        return type(o) is type(self) and vars(o) == vars(self)

    __hash__ = None  # type: ignore[assignment]


class _NoInit:
    pass


class _Slotted:
    __slots__ = ('v',)

    def __init__(self, v):  # noqa: ANN001
        self.v = v


class _Dflt:
    def __init__(self, a, b=10):  # noqa: ANN001
        self.t = a + b


class _BadInit:
    def __init__(self):
        return 5  # noqa: PLE0101


class _Raises:
    def __init__(self, x):  # noqa: ANN001
        raise ValueError(x)


class _WithNew:
    def __new__(cls, x):  # noqa: ANN001, ANN204, ARG004
        o = super().__new__(cls)
        o.n = 'new'  # type: ignore[attr-defined]
        return o

    def __init__(self, x):  # noqa: ANN001
        self.x = x


class _Meta(type):
    def __call__(cls, *a):  # noqa: ANN002, ANN204
        return ('meta', a)


class _ViaMeta(metaclass=_Meta):
    def __init__(self, x):  # noqa: ANN001
        self.x = x


class _Abstractish:
    def __init__(self, x):  # noqa: ANN001
        self.x = x


_Abstractish.__abstractmethods__ = frozenset({'m'})  # type: ignore[attr-defined]


@dataclasses.dataclass
class _DC:
    a: int
    b: str


def _bad_kw(x):  # noqa: ANN001, ANN202
    try:
        return _Plain(x, c=1)  # type: ignore[call-arg]
    except TypeError as e:
        return str(e)


def _self_kw(x):  # noqa: ANN001, ANN202
    try:
        return _Plain(x, 2, self=1)  # type: ignore[call-arg]
    except TypeError as e:
        return str(e)


def class_shapes(x):  # noqa: ANN001, ANN202
    # instantiation (docs/43): CALL_ALLOC_AND_ENTER_INIT's shape, and every class that must take the general path.
    # (Direct CALLs only - a call through *args is CALL_FUNCTION_EX, another path.)
    bad: object
    raised: object
    abstract: object
    try:
        bad = _BadInit()
    except TypeError as e:
        bad = str(e)
    try:
        raised = _Raises(x)
    except ValueError as e:
        raised = [(f.name, f.lineno) for f in traceback.extract_tb(e.__traceback__) if f.filename == __file__]
    try:
        abstract = _Abstractish(x)
    except TypeError as e:
        abstract = str(e)
    return (
        vars(_Plain(x, 2)),
        type(_NoInit()).__name__,
        _Slotted(x).v,
        _Dflt(x).t,
        _Dflt(x, 1).t,
        bad,
        raised,
        vars(_WithNew(x)),
        _ViaMeta(x),
        abstract,
        _DC(x, 's'),
        int('5') + x, str(x), list((x, x)), tuple([x]),  # noqa: C409, C410
        # through the binder (docs/43): defaults and keywords
        _Dflt(x, b=2).t, _Dflt(a=x).t, vars(_Plain(a=x, b=2)), vars(_Plain(x, b=[x])), _Slotted(v=x).v,
        _DC(a=x, b='kw'), _bad_kw(x), _self_kw(x),
        _MyList([x]),
    )


_CASES = [
    (calls, (3,)), (caught, (2,)), (uncaught, (1,)), (deep, (40,)), (method_forms, (2,)), (builtin_shapes, (4,)),
    (class_shapes, (6,)),
]


@pytest.mark.parametrize(('fn', 'args'), _CASES, ids=[c[0].__name__ for c in _CASES])
def test_direct_calls_match_the_interpreter(fn, args) -> None:  # noqa: ANN001
    if not native_backend():
        pytest.skip('no native backend for this arch')
    expected = _outcome(fn, *args)
    with jit_session(threshold=1, specialize=True):
        for _ in range(3):
            _outcome(fn, *args)
        assert wait_compiled(fn) == 'READY'
        drive_to_optimized(fn, *args)
        for _ in range(5):
            assert _outcome(fn, *args) == expected


def test_recursion_across_data_stack_chunks_and_the_limit() -> None:
    # deep enough to fill several data-stack chunks (the direct path falls back to vectorcall at a chunk's end), then
    # past the recursion limit: RecursionError, as in the interpreter, and the stack fully unwound afterwards
    if not native_backend():
        pytest.skip('no native backend for this arch')
    with jit_session(threshold=1, specialize=True):
        for _ in range(3):
            _depth(50)
        assert wait_compiled(_depth) == 'READY'
        drive_to_optimized(_depth, 50)
        prev = sys.getrecursionlimit()
        sys.setrecursionlimit(5000)
        try:
            assert _depth(3000) == 3000
            with pytest.raises(RecursionError):
                _depth(20000)
            assert _depth(3000) == 3000
        finally:
            sys.setrecursionlimit(prev)


def test_moved_arguments_keep_refcounts_balanced() -> None:
    # the direct path moves each argument's reference into the callee frame: nothing leaks, nothing is freed early
    if not native_backend():
        pytest.skip('no native backend for this arch')
    payload = object()

    def take(a, b):  # noqa: ANN001, ANN202
        return a is b

    def run(n):  # noqa: ANN001, ANN202
        t = 0
        for _ in range(n):
            t += take(payload, payload)
        return t

    with jit_session(threshold=1, specialize=True):
        for _ in range(3):
            run(5)
        assert wait_compiled(run) == 'READY'
        drive_to_optimized(run, 5)
        before = sys.getrefcount(payload)
        assert run(10_000) == 10_000
        assert sys.getrefcount(payload) == before


def test_bound_method_objects_are_unwrapped() -> None:
    # a bound method object as the callable (CPython's CALL_BOUND_METHOD_EXACT_ARGS): its function is called with its
    # self prepended - including when the function then needs the general path (a default left unfilled)
    if not native_backend():
        pytest.skip('no native backend for this arch')

    class C:
        def __init__(self, v):  # noqa: ANN001
            self.v = v

        def plain(self, x):  # noqa: ANN001, ANN202
            return self.v + x

        def dflt(self, x, y=100):  # noqa: ANN001, ANN202
            return self.v + x + y

    bound = [C(1).plain, C(2).dflt, C(3).plain]

    def run(n):  # noqa: ANN001, ANN202
        return [m(n) for m in bound]

    expected = run(5)
    with jit_session(threshold=1, specialize=True):
        for _ in range(3):
            run(5)
        assert wait_compiled(run) == 'READY'
        drive_to_optimized(run, 5)
        for _ in range(5):
            assert run(5) == expected


def _kw_ctors(x):  # noqa: ANN001, ANN202
    return _Dflt(x, b=2).t, _Dflt(a=x).t, vars(_Plain(a=x, b=2)), _Slotted(v=x).v, _DC(a=x, b='kw')


@pytest.mark.parametrize('fn', [_kw_ctors, _bad_kw, _self_kw], ids=lambda f: f.__name__)
def test_instantiation_binds_keywords_and_defaults(fn) -> None:  # noqa: ANN001
    # each driven to the optimizing tier itself (docs/43): __init__ bound through paal_bind_args, with a `self=`
    # keyword a duplicate (the placeholder) and an unknown keyword left to the general path's TypeError
    if not native_backend():
        pytest.skip('no native backend for this arch')
    expected = fn(4)
    with jit_session(threshold=1, specialize=True):
        fn(4)
        assert wait_compiled(fn) == 'READY'
        drive_to_optimized(fn, 4)
        for _ in range(5):
            got = fn(4)
            assert (got if isinstance(got, (str, tuple)) else vars(got)) == (
                expected if isinstance(expected, (str, tuple)) else vars(expected))
