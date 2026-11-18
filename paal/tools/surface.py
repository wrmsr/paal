"""
What the compile threads call in the shared builtins: the part of the compiler the program can still disturb.

    ./python -m paal.tools.surface                        the built-in workload, under each engine
    ./python -m paal.tools.surface --engine hir           ... under one
    ./python -m paal.tools.surface prog.py [args ...]     a program of your own (it installs paal itself)

The package's modules run with builtins of their own (paal.isolation), so a program that swaps `builtins.len` -
CPython's test_dynamic does, for a few microseconds at a time - no longer hands the compiler its `len`. Python code
of the standard library is another matter: a function of `dis` or `typing` or `importlib` resolves `len` in the
shared module wherever it is called from. This says which of those a compile thread calls, by replacing every
builtin *function* in the shared module with one that notes its caller when the caller is on a compile thread:

    calls  builtin  caller                     called from
       12  len      dis.py:938 _unpack_opargs  paal/baseline/frontend.py:136 decode

("called from" is the nearest frame of the package's own: who to go and see.) Nothing listed is the aim, and
paal/tests/test_isolation.py holds it there for the built-in workload. What it cannot see: a builtin *type* called
by name (`range`, `tuple`, `isinstance(x, list)`'s `list`) - a wrapper there is not the type - and a standard
library function the program replaces outright. What it sees that is not the compiler's: a collection that happens
on a compile thread runs the program's finalizers there, and their calls are listed like any.
"""
import _thread
import argparse
import builtins
import os
import runpy
import sys
import sysconfig
import threading
import types
import typing as ta

from ..isolation import BUILTINS


##


# Builtin functions that read their caller's frame (a wrapper would be the caller), or that the interpreter itself
# looks up there: left alone.
UNWRAPPED = frozenset({
    'globals',
    'locals',
    'vars',
    'dir',
    'eval',
    'exec',
    'breakpoint',
    'input',
    '__build_class__',
    '__import__',
})

THREAD_PREFIX = 'paal-jit'


class Caller(ta.NamedTuple):
    builtin: str
    filename: str
    lineno: int
    function: str
    via: str  # the nearest frame of the package's own below it: 'file:line function' ('' with none)


class Surface:
    """The calls noted while it is `on`: builtin functions of the shared module, called on a compile thread."""

    def __init__(self) -> None:
        super().__init__()

        self.calls: dict[Caller, int] = {}

        self._saved: dict[str, ta.Any] = {}
        self._threads: dict[int, bool] = {}

    def _is_compile_thread(self, ident: int) -> bool:
        thread = threading._active.get(ident)  # type: ignore[attr-defined]  # noqa: SLF001
        if thread is None:
            return False  # (not registered yet: asked again next time)
        found = thread.name.startswith(THREAD_PREFIX)
        self._threads[ident] = found
        return found

    def _wrap(self, name: str, real: ta.Any) -> ta.Any:
        threads = self._threads
        calls = self.calls
        get_ident = _thread.get_ident
        getframe = sys._getframe  # noqa: SLF001
        root = len(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))) + 1

        def wrapper(*args: ta.Any, **kwargs: ta.Any) -> ta.Any:
            found = threads.get(get_ident())
            if found is None:
                found = self._is_compile_thread(get_ident())
            if found:
                frame = getframe(1)
                code = frame.f_code
                own: types.FrameType | None = frame.f_back
                while own is not None and own.f_builtins is not BUILTINS:
                    own = own.f_back
                via = ''
                if own is not None:
                    via = f'{own.f_code.co_filename[root:]}:{own.f_lineno} {own.f_code.co_qualname}'
                key = Caller(name, code.co_filename, frame.f_lineno, code.co_qualname, via)
                calls[key] = calls.get(key, 0) + 1
            return real(*args, **kwargs)

        wrapper.__name__ = wrapper.__qualname__ = name
        return wrapper

    def on(self) -> None:
        if self._saved:
            return
        for name, value in list(builtins.__dict__.items()):
            if name in UNWRAPPED or not isinstance(value, types.BuiltinFunctionType):
                continue
            self._saved[name] = value
        for name, value in self._saved.items():
            builtins.__dict__[name] = self._wrap(name, value)

    def off(self) -> None:
        for name, value in self._saved.items():
            builtins.__dict__[name] = value
        self._saved = {}

    def __enter__(self) -> ta.Self:
        self.on()
        return self

    def __exit__(self, *exc: object) -> None:
        self.off()

    def report(self) -> str:
        if not self.calls:
            return 'the compile threads called no builtin function of the shared module'
        stdlib = sysconfig.get_paths()['stdlib'] + os.sep
        rows = []
        for key, n in sorted(self.calls.items(), key=lambda kv: (-kv[1], kv[0])):
            where = key.filename.removeprefix(stdlib)
            rows.append((f'{n:6d}', key.builtin, f'{where}:{key.lineno} {key.function}', key.via))
        width = max(len(r[2]) for r in rows)
        lines = [f' calls  {"builtin":12s}  {"caller":{width}s}  called from']
        lines.extend(f'{n}  {builtin:12s}  {caller:{width}s}  {via}' for n, builtin, caller, via in rows)
        return '\n'.join(lines)


##


WORKLOAD = """
import dataclasses


class Point:
    def __init__(self, x, y):
        self.x = x
        self.y = y

    def norm1(self):
        return abs(self.x) + abs(self.y)

    @property
    def twice(self):
        return self.x * 2


@dataclasses.dataclass
class Rec:
    a: int
    b: float = 1.5


def arith(xs, n):
    t = 0
    f = 0.5
    for i in range(n):
        if i % 3 == 0:
            t += len(xs) + i
        else:
            t -= xs[i % len(xs)]
        f = f * 1.0001 + i
    return t, f


def objects(n):
    t = 0
    for i in range(n):
        p = Point(i, -i)
        t += p.norm1() + p.twice
        r = Rec(i)
        t += r.a + int(r.b)
    return t


def containers(n):
    d = {}
    out = []
    for i in range(n):
        d[i % 7] = d.get(i % 7, 0) + i
        out.append((i, str(i)))
    s = {k for k in d}
    return sum(d.values()) + len(out) + len(s) + len(','.join(x for _, x in out))


def closure(n):
    k = n * 2

    def inner(x):
        return x + k

    return sum(map(inner, range(n)))


def gen(n):
    for i in range(n):
        yield i * i


def raises(n):
    t = 0
    for i in range(n):
        try:
            if i % 5 == 0:
                raise ValueError(i)
            t += i
        except ValueError as e:
            t -= e.args[0]
        finally:
            t += 1
    return t


async def coro(n):
    return n + 1


def unpack(*args, **kwargs):
    a, b, *rest = args
    return a + b + len(rest) + len(kwargs)


def drive(n):
    arith([1, 2, 3, 4], n)
    objects(n)
    containers(n)
    closure(n)
    sum(gen(n))
    raises(n)
    unpack(1, 2, 3, x=4)
    try:
        coro(n).send(None)
    except StopIteration:
        pass
"""


def run_workload(engine: str | None, *, hookless: bool = False, rounds: int = 6) -> None:
    """Compiles of a little of everything, through every tier of `engine` (None: the built-in one)."""

    import paal  # noqa: PLC0415
    from paal.testing import wait_jit_idle  # noqa: PLC0415

    ns: dict[str, ta.Any] = {'__name__': 'paal_surface_workload'}
    exec(compile(WORKLOAD, '<paal surface workload>', 'exec'), ns)  # noqa: S102
    kwargs: dict[str, ta.Any] = dict(threshold=1)
    if engine is None:
        kwargs['specialize'] = True
    else:
        kwargs['engine'] = engine
        if hookless:
            kwargs['hookless'] = True
    paal.install(**kwargs)
    try:
        for _ in range(rounds):
            for _ in range(40):
                ns['drive'](30)
            wait_jit_idle(timeout=120)
    finally:
        paal.shutdown()
        paal.uninstall()


##


def _main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', help="'builtin', 'hir', 'rote' (default: each in turn)")
    parser.add_argument('--hookless', action='store_true')
    parser.add_argument('program', nargs='?')
    parser.add_argument('args', nargs=argparse.REMAINDER)
    args = parser.parse_args()

    surface = Surface()
    if args.program is not None:
        sys.argv = [args.program, *args.args]
        with surface:
            runpy.run_path(args.program, run_name='__main__')
        print(surface.report())
        return
    engines = [args.engine] if args.engine else ['builtin', 'hir', 'rote']
    for engine in engines:
        with surface:
            run_workload(None if engine == 'builtin' else engine, hookless=args.hookless)
        print(f'== {engine}{" (hookless)" if args.hookless else ""}')
        print(surface.report())
        surface.calls.clear()


if __name__ == '__main__':
    _main()
