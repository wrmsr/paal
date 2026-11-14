"""
What one Python construct costs, in machine instructions: the interpreter against the rote engine (docs/69).

    python -m paal.rote.micro                  every construct
    python -m paal.rote.micro attr call        those whose names contain one of these
    --jobs N                                   processes at a time (8 unless said: the counts do not depend on it)
    --engine builtin                           the built-in engine in rote's place

Each construct is the body of a loop, `for i in range(n): <body>`, in a function of its own. The function is
single-stepped (paal.tools.footprint) at two values of n, and what an iteration costs is the difference, divided:
the loop's own instructions - FOR_ITER, the store of `i`, the jump back - are the row `pass`, which the other rows
have taken off. So a row is what the bytecode instructions of that one construct execute, callees and all, exactly:
under the interpreter - warmed, its bytecode as specialized as it gets - and with the engine installed and settled.

This is the question paal.rote.steps cannot answer: its workloads say that the engine is over the interpreter, this
says on which instructions. An interpreter built with PGO runs LOAD_FAST in four machine instructions and a
specialized attribute load in a dozen; a row far over that is a form's emitter, or the register allocator around
it, to look at.
"""
import concurrent.futures as cf
import json
import os
import subprocess
import sys
import typing as ta

from .. import install
from ..runtime import _RUNTIME
from ..testing import wait_jit_idle
from ..tools import footprint
from ..tools.interpreter import interpreter_build


##


THRESHOLD = 16

_PRELUDE = """
class P:
    def __init__(self):
        self.a = 1
        self.b = 2.5
    def m(self):
        return self.a
    def m1(self, x):
        return x
    @property
    def prop(self):
        return self.a
class S:
    __slots__ = ('a',)
    def __init__(self):
        self.a = 1
def f0():
    return 1
def f1(x):
    return x
def f2(x, y):
    return x
def fk(x, *, k=1):
    return x
def gen(n):
    for j in range(n):
        yield j
G = 7
o = P()
s = S()
lst = [1, 2, 3, 4, 5, 6, 7, 8]
tup = (1, 2, 3, 4)
d = {'k': 1, 'j': 2}
st = 'hello world'
"""

# name -> (setup statements run once before the loop, the loop body)
CONSTRUCTS: ta.Mapping[str, tuple[str, str]] = {
    'pass': ('', 'pass'),
    'local_copy': ('x = 1', 'y = x'),
    'int_add': ('x = 0', 'x = x + 1'),
    'int_add_local': ('x = 0', 'x = x + i'),
    'int_sub': ('x = 0', 'x = i - 1'),
    'int_mul': ('x = 0', 'x = i * 3'),
    'float_add': ('x = 0.5', 'x = x + 1.5'),
    'float_mul': ('x = 0.5; y = 1.25', 'z = x * y'),
    'compare_branch': ('x = 0', 'if i < 100000:\n            x = 1'),
    'compare_eq': ('x = 3', 'if x == 3:\n            y = 1'),
    'is_none': ('x = None', 'if x is None:\n            y = 1'),
    'truth': ('x = [1]', 'if x:\n            y = 1'),
    'not': ('x = 1', 'y = not x'),
    'global_load': ('', 'x = G'),
    'builtin_load': ('', 'x = len'),
    'attr_load': ('p = o', 'x = p.a'),
    'attr_load_slot': ('p = s', 'x = p.a'),
    'attr_load_class': ('p = o', 'x = p.m'),
    'attr_store': ('p = o', 'p.a = i'),
    'attr_store_slot': ('p = s', 'p.a = i'),
    'attr_property': ('p = o', 'x = p.prop'),
    'call_py_0': ('', 'f0()'),
    'call_py_1': ('', 'f1(i)'),
    'call_py_2': ('', 'f2(i, i)'),
    'call_py_kw': ('', 'fk(i, k=2)'),
    'call_method': ('p = o', 'p.m()'),
    'call_method_1': ('p = o', 'p.m1(i)'),
    'call_class': ('', 'S()'),
    'call_len': ('x = lst', 'len(x)'),
    'call_isinstance': ('p = o', 'isinstance(p, P)'),
    'call_builtin_o': ('x = -3', 'abs(x)'),
    'call_str_method': ('x = st', "x.startswith('he')"),
    'call_list_append': ('x = []', 'x.append(i)'),
    'call_dict_get': ('x = d', "x.get('k')"),
    'call_type_1': ('p = o', 'type(p)'),
    'list_index': ('x = lst', 'y = x[3]'),
    'list_store': ('x = [0] * 8', 'x[3] = i'),
    'tuple_index': ('x = tup', 'y = x[2]'),
    'dict_index': ('x = d', "y = x['k']"),
    'dict_store': ('x = {}', "x['k'] = i"),
    'str_index': ('x = st', 'y = x[4]'),
    'contains_dict': ('x = d', "y = 'k' in x"),
    'build_tuple': ('x = 1', 't = (i, x)'),
    'build_list': ('x = 1', 't = [i, x]'),
    'unpack_tuple': ('t = (1, 2)', 'a, b = t'),
    'swap': ('a = 1; b = 2', 'a, b = b, a'),
    'fstring': ('x = 1', "t = f'{x}-{i}'"),
    'for_list': ('x = lst', 'for v in x:\n            pass'),
    'for_range_inner': ('', 'for v in range(8):\n            pass'),
    'for_gen': ('', 'for v in gen(8):\n            pass'),
    'try_noraise': ('x = 1', 'try:\n            y = x\n        except ValueError:\n            y = 0'),
    'closure_load': ('c = 5\n    def inner():\n        return c', 'inner()'),
}


def _source(name: str) -> str:
    setup, body = CONSTRUCTS[name]
    return (
        f'{_PRELUDE}\n'
        f'def work(n):\n'
        f'    {setup or "pass"}\n'
        f'    for i in range(n):\n'
        f'        {body}\n'
    )


def _prepare(name: str, n: int, engine: str | None) -> ta.Callable[[], ta.Callable[[], ta.Any]]:
    def prepare() -> ta.Callable[[], ta.Any]:
        ns: dict[str, ta.Any] = {}
        exec(_source(name), ns)  # noqa: S102
        work = ns['work']
        for _ in range(400):  # (the interpreter's own warm-up: every site specialized)
            work(40)
        if engine is not None:
            if engine == 'builtin':
                install(threshold=THRESHOLD, specialize=True)
            else:
                install(threshold=THRESHOLD, engine=engine)
            for _ in range(40):
                before = _RUNTIME.compiles
                for _ in range(200):
                    work(40)
                wait_jit_idle()
                if _RUNTIME.compiles == before:
                    break
        return lambda: work(n)

    return prepare


SMALL, LARGE = 100, 1100


def _one(name: str, engine: str) -> dict[str, ta.Any]:
    out: dict[str, ta.Any] = {'name': name}
    for key, eng in (('ceval', None), ('engine', engine)):
        small = footprint.measure(_prepare(name, SMALL, eng)).instructions
        large = footprint.measure(_prepare(name, LARGE, eng)).instructions
        out[key] = (large - small) / (LARGE - SMALL)
    return out


def _child(name: str, engine: str) -> dict[str, ta.Any]:
    proc = subprocess.run(
        [sys.executable, '-m', __spec__.name, '--child', name, engine],
        stdout=subprocess.PIPE,
        check=False,
        text=True,
        env={**os.environ, 'PYTHONHASHSEED': '0'},
    )
    if proc.returncode != 0:
        return {'name': name, 'error': f'exit status {proc.returncode}'}
    return ta.cast('dict[str, ta.Any]', json.loads(proc.stdout.strip().splitlines()[-1]))


def main(argv: ta.Sequence[str]) -> None:
    args = list(argv)
    if args[:1] == ['--child']:
        print(json.dumps(_one(args[1], args[2])), flush=True)
        return
    jobs, engine = 8, 'rote'
    for flag in ('--jobs', '--engine'):
        if flag in args:
            at = args.index(flag)
            if flag == '--jobs':
                jobs = int(args[at + 1])
            else:
                engine = args[at + 1]
            del args[at:at + 2]
    if engine not in ('rote', 'builtin') or any(a.startswith('-') for a in args):
        raise SystemExit(__doc__)
    names = [n for n in CONSTRUCTS if not args or n == 'pass' or any(a in n for a in args)]
    print(interpreter_build())
    print(f'{"construct":18} {"ceval":>9} {engine:>9} {"over":>8} {engine + "/ceval":>13}'
          f'    (instructions an iteration; the loop itself, `pass`, taken off the rest)')
    print('-' * 62)
    with cf.ThreadPoolExecutor(max_workers=jobs) as pool:
        rows = list(pool.map(lambda n: _child(n, engine), names))
    base = next((r for r in rows if r['name'] == 'pass' and 'error' not in r), None)
    total_c = total_e = 0.0
    for r in rows:
        if 'error' in r:
            print(f'{r["name"]:18} {r["error"]}')
            continue
        c, e = r['ceval'], r['engine']
        if base is not None and r is not base:
            c, e = c - base['ceval'], e - base['engine']
            total_c += c
            total_e += e
        ratio = f'{e / c:12.2f}x' if c > 0 else f'{"-":>13}'
        print(f'{r["name"]:18} {c:9.1f} {e:9.1f} {e - c:+8.1f} {ratio}')
    if total_c:
        print('-' * 62)
        print(f'{"all but `pass`":18} {total_c:9.1f} {total_e:9.1f} {total_e - total_c:+8.1f} '
              f'{total_e / total_c:12.2f}x')


if __name__ == '__main__':
    main(sys.argv[1:])
