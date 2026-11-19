"""callcost.py [VARIANT ...] : what one call costs, by how the callee's frame is reached - instructions, stepped.
callcost.py --where VARIANT ... : where one iteration's instructions are, by function, under each engine.

Each variant is a loop over a list whose body makes one call of a tiny callee, handing it an object that exists
already and dropping what comes back - no arithmetic, nothing allocated but what the call itself needs. It is run
settled under the interpreter, the built-in optimizing tier, hir, and hir with direct entries (docs/80),
single-stepped at two loop lengths, and the difference divided out: instructions an iteration, exact, with
everything that does not scale with the loop cancelled. `empty` is the loop alone; the table prints each variant's
cost over it.

    spliced       a method that returns its argument: pure, so the optimizing tier splices it (no frame)
    method        a method that stores an attribute first: not spliced, called directly
    function      a module-level function that stores into a global list
    poly          the storing method, of four classes in turn: no one callee at the site (its attribute load too)
    kw            the method, called with a keyword argument
    ex            the method, called with *args
    ex_kw         the method, called with *args and an empty **kwargs
    varargs       a function that takes *args and **kwargs, called with one argument
    dunder_call   an instance called: __call__
    class_init    a class called: __init__ storing one attribute (an object made and freed too)
    class_call    a class called, whose __init__ also stores into a global list
    prop          a property whose getter stores first
    gen           one resume of a generator that stores and yields (its own loop step over the list included)

and, inside a coroutine driven by hand (no event loop; `await_empty` is their loop alone):

    await_call    `await` of a coroutine method that stores and returns at once: made, sent to, finished
    async_with    `async with` an object whose __aenter__ and __aexit__ are such coroutines (two of the above)
    async_for     one step of an async generator that stores and yields (its own loop step included)
"""
import os
import sys


sys.path.insert(0, os.getcwd())

SRC = """
class O:
    def __init__(self):
        self.k = self
        self.v = None

    def same(self, x):
        return x

    def store(self, x):
        self.v = x
        return x

    def __call__(self, x):
        self.v = x
        return x

    @property
    def prop(self):
        self.v = None
        return self.k

    def gen(self, items):
        for x in items:
            self.v = x
            yield x

    async def astore(self, x):
        self.v = x
        return x

    async def __aenter__(self):
        self.v = None
        return self

    async def __aexit__(self, *exc):
        self.v = None
        return False

    async def agen(self, items):
        for x in items:
            self.v = x
            yield x


class O1(O):
    def store(self, x):
        self.v = x
        return x


class O2(O):
    def store(self, x):
        self.v = x
        return x


class O3(O):
    def store(self, x):
        self.v = x
        return x


class P:
    def __init__(self, x):
        self.x = x


class Q:
    def __init__(self, x):
        SINK[0] = x
        self.x = x


SINK = [None]


def va(*args, **kwargs):
    SINK[0] = args


def func(x):
    SINK[0] = x
    return x


def empty(n):
    o = O()
    for x in [o] * n:
        pass


def spliced(n):
    o = O()
    for x in [o] * n:
        o.same(x)


def method(n):
    o = O()
    for x in [o] * n:
        o.store(x)


def function(n):
    o = O()
    for x in [o] * n:
        func(x)


def poly(n):
    for x in [O(), O1(), O2(), O3()] * (n // 4):
        x.store(x)


def kw(n):
    o = O()
    for x in [o] * n:
        o.store(x=x)


def ex(n):
    o = O()
    args = (o,)
    for x in [o] * n:
        o.store(*args)


def ex_kw(n):
    o = O()
    args = (o,)
    kwargs = {}
    for x in [o] * n:
        o.store(*args, **kwargs)


def varargs(n):
    o = O()
    for x in [o] * n:
        va(x)


def class_call(n):
    o = O()
    for x in [o] * n:
        Q(x)


def dunder_call(n):
    o = O()
    for x in [o] * n:
        o(x)


def class_init(n):
    o = O()
    for x in [o] * n:
        P(x)


def prop(n):
    o = O()
    for x in [o] * n:
        o.prop


def gen(n):
    o = O()
    for x in o.gen([o] * n):
        pass


def _run(coro):
    try:
        coro.send(None)
    except StopIteration:
        pass


async def _await_empty(n):
    o = O()
    for x in [o] * n:
        pass


async def _await_call(n):
    o = O()
    for x in [o] * n:
        await o.astore(x)


async def _async_with(n):
    o = O()
    for x in [o] * n:
        async with o:
            pass


async def _async_for(n):
    o = O()
    async for x in o.agen([o] * n):
        pass


def await_empty(n):
    _run(_await_empty(n))


def await_call(n):
    _run(_await_call(n))


def async_with(n):
    _run(_async_with(n))


def async_for(n):
    _run(_async_for(n))
"""

VARIANTS = (
    'empty', 'spliced', 'method', 'function', 'poly', 'kw', 'ex', 'ex_kw', 'varargs', 'dunder_call', 'class_init',
    'class_call', 'prop', 'gen', 'await_empty', 'await_call', 'async_with', 'async_for',
)
# the variants whose loop is inside a coroutine: their base is that loop, not the plain one
ASYNC = frozenset({'await_call', 'async_with', 'async_for'})
SHORT, LONG = 1000, 3000

# the engines a variant is run under, by column: how each is installed (the interpreter: not at all)
INSTALLS = {
    'builtin': dict(specialize=True),
    'hir': dict(engine='hir'),
    'direct': dict(engine='hir', direct_entries=True),  # hir, compiled functions entered directly (docs/80)
}
ENGINES = ('ceval', 'builtin', 'hir', 'direct')
TITLES = {'ceval': 'the interpreter', 'builtin': 'the optimizing tier', 'hir': 'hir', 'direct': 'hir, direct entries'}


def measure(variant, engine, n, whole=False):
    from paal.tools import footprint

    def prepare():
        ns: dict = {}
        exec(compile(SRC, '<callcost>', 'exec'), ns)  # noqa: S102
        work = ns[variant]
        for _ in range(20):
            work(200)
        if engine != 'ceval':
            import time

            from paal import install
            from paal.runtime import _RUNTIME
            from paal.testing import wait_jit_idle
            install(threshold=2, compile_workers=2, **INSTALLS[engine])
            quiet = 0
            t0 = time.monotonic()
            while quiet < 3 and time.monotonic() - t0 < 120:
                c0 = _RUNTIME.compiles
                w0 = time.monotonic()
                while time.monotonic() - w0 < 0.5:
                    work(200)
                wait_jit_idle()
                quiet = quiet + 1 if _RUNTIME.compiles == c0 else 0
        for _ in range(5):
            work(n)
        return lambda: work(n)

    fp = footprint.measure(prepare, max_instructions=50_000_000)
    return fp if whole else fp.instructions


def where(variant):
    """Where one iteration's instructions are, by function, under each engine: the two loop lengths' difference."""
    for engine in ENGINES:
        short, long = measure(variant, engine, SHORT, whole=True), measure(variant, engine, LONG, whole=True)
        acc: dict = {}
        for fp, sign in ((long, 1), (short, -1)):
            for r in fp.regions:
                if r.name == 'generated code':
                    acc[r.name] = acc.get(r.name, 0) + sign * r.instructions
            for c in fp.c_functions:
                acc[c.name] = acc.get(c.name, 0) + sign * c.instructions
        per = (long.instructions - short.instructions) / (LONG - SHORT)
        print(f'{variant} under {TITLES[engine]}: {per:.1f} instructions an iteration')
        for name, n in sorted(acc.items(), key=lambda kv: -kv[1]):
            if n / (LONG - SHORT) >= 1:
                print(f'{n / (LONG - SHORT):10.1f}  {name}')


def main(argv):
    if argv and argv[0] == '--where':
        for v in argv[1:]:
            where(v)
        return
    variants = argv or list(VARIANTS)
    if 'empty' not in variants:
        variants = ['empty', *variants]
    if ASYNC & set(variants) and 'await_empty' not in variants:
        variants = ['await_empty', *variants]
    rows = {}
    for v in variants:
        rows[v] = {}
        for engine in ENGINES:
            rows[v][engine] = (measure(v, engine, LONG) - measure(v, engine, SHORT)) / (LONG - SHORT)
        print(f'callcost: {v}: ' + ' / '.join(f'{rows[v][e]:.1f}' for e in ENGINES), file=sys.stderr, flush=True)
    print(f'{"instructions an iteration":28}' + ''.join(f'{e:>12}' for e in ENGINES) + '   the call alone')
    for v in variants:
        base = rows['await_empty' if v in ASYNC else 'empty']
        alone = '' if v in ('empty', 'await_empty') else ''.join(f'{rows[v][e] - base[e]:10.0f}' for e in ENGINES)
        print(f'{v:28}' + ''.join(f'{rows[v][e]:12.1f}' for e in ENGINES) + f'   {alone}')


if __name__ == '__main__':
    main(sys.argv[1:])
