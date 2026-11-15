"""census.py WORKLOAD OUT.json : dynamic call census of a real workload under the interpreter (sys.monitoring)."""
import collections, dis, json, sys, types
import os; sys.path.insert(0, os.getcwd())
from paal.tools import bench
from paal.tools.bench_real import REAL_WORKLOADS
from paal.baseline.inline import why_not_inlinable

name, out = sys.argv[1:3]
suite = sys.argv[3] if len(sys.argv) > 3 else 'real'
src, arg = bench.SUITES[suite][name]
fn, a = bench._make(src, arg)
for _ in range(50):
    fn(a)

mon = sys.monitoring
TOOL = 3
mon.use_tool_id(TOOL, 'census')
E = mon.events

sites = collections.defaultdict(collections.Counter)   # (code, offset) -> Counter[key]
starts = collections.Counter()   # code -> PY_START
resumes = collections.Counter()  # code -> PY_RESUME
keep = {}                        # id -> object (callee code / class), kept alive
info = {}


def key_of(c):
    t = type(c)
    if t is types.FunctionType:
        keep[id(c.__code__)] = c.__code__
        return ('py', id(c.__code__), 'func')
    if t is types.MethodType:
        f = c.__func__
        if type(f) is types.FunctionType:
            keep[id(f.__code__)] = f.__code__
            return ('py', id(f.__code__), 'bound')
        return ('c', getattr(f, '__qualname__', repr(type(f))), 'bound-c')
    if isinstance(c, type):
        keep[id(c)] = c
        return ('class', id(c), '')
    if t in (types.BuiltinFunctionType, types.MethodDescriptorType, types.WrapperDescriptorType,
             types.MethodWrapperType, types.ClassMethodDescriptorType):
        return ('c', getattr(c, '__qualname__', '?'), '')
    return ('obj', t.__qualname__, '')


def on_call(code, offset, callable_, arg0):
    sites[(code, offset)][key_of(callable_)] += 1


def on_start(code, offset):
    starts[code] += 1


def on_resume(code, offset):
    resumes[code] += 1


mon.register_callback(TOOL, E.CALL, on_call)
mon.register_callback(TOOL, E.PY_START, on_start)
mon.register_callback(TOOL, E.PY_RESUME, on_resume)
mon.set_events(TOOL, E.CALL | E.PY_START | E.PY_RESUME)
fn(a)
mon.set_events(TOOL, 0)
mon.free_tool_id(TOOL)

GEN = 0x20 | 0x80 | 0x200


def opname_at(code, offset):
    return dis.opname[code.co_code[offset]]


def code_row(code):
    n = len(code.co_code) // 2
    return {
        'name': code.co_qualname, 'file': '/'.join(code.co_filename.rsplit('/', 2)[-2:]),
        'line': code.co_firstlineno, 'units': n, 'gen': bool(code.co_flags & GEN),
        'varargs': bool(code.co_flags & 0x0C), 'kwonly': code.co_kwonlyargcount, 'closure': bool(code.co_freevars or code.co_cellvars),
        'argcount': code.co_argcount, 'why_not': why_not_inlinable(code) if not (code.co_flags & GEN) else 'a generator or coroutine',
    }


def class_row(cls):
    init = cls.__init__ if type(getattr(cls, '__init__', None)) is types.FunctionType else None
    new = cls.__new__ if type(getattr(cls, '__new__', None)) is types.FunctionType else None
    return {
        'name': cls.__qualname__, 'py_init': init is not None, 'py_new': new is not None,
        'init': code_row(init.__code__) if init is not None else None,
        'meta': type(cls).__name__,
    }


rows = []
explicit = collections.Counter()  # code id -> CALL events naming it
for (code, offset), ctr in sites.items():
    callees = []
    for (kind, ident, via), n in ctr.most_common():
        if kind == 'py':
            explicit[ident] += n
            callees.append({'kind': 'py', 'via': via, 'n': n, 'code': code_row(keep[ident])})
        elif kind == 'class':
            cls = keep[ident]
            cr = class_row(cls)
            if cr['py_init']:
                explicit[id(cls.__init__.__code__)] += 0  # (not explicit: entered through the type's call)
            callees.append({'kind': 'class', 'n': n, 'cls': cr})
        else:
            callees.append({'kind': kind, 'n': n, 'name': ident})
    rows.append({
        'caller': code.co_qualname, 'caller_file': code.co_filename.rsplit('/', 1)[-1], 'offset': offset,
        'op': opname_at(code, offset), 'n': sum(ctr.values()), 'callees': callees,
    })

start_rows = []
for code, n in starts.most_common():
    start_rows.append({'code': code_row(code), 'starts': n, 'explicit': explicit.get(id(code), 0), 'resumes': resumes.get(code, 0)})
for code, n in resumes.items():
    if code not in starts:
        start_rows.append({'code': code_row(code), 'starts': 0, 'explicit': 0, 'resumes': n})

json.dump({'name': name, 'units': a, 'sites': rows, 'starts': start_rows}, open(out, 'w'))
print(name, 'units', a, 'CALL events/unit', sum(r['n'] for r in rows) / a, 'PY_START/unit', sum(starts.values()) / a,
      'PY_RESUME/unit', sum(resumes.values()) / a)
