"""trans.py : what a Python-to-Python call costs across each boundary, in instructions (stepped).
Run from the experiment worktree (needs _rt.set_function_entry / _rt.unhook)."""
import json, os, subprocess, sys
sys.path.insert(0, os.getcwd())

SRC = '''
def f1(x):
    return x
class P:
    def __init__(self):
        self.a = 1
    @property
    def prop(self):
        return self.a
    def m(self, x):
        return x
o = P()
def work_call(n):
    for i in range(n):
        f1(i)
def work_meth(n):
    p = o
    for i in range(n):
        p.m(i)
def work_prop(n):
    p = o
    for i in range(n):
        p.prop
def work_pass(n):
    for i in range(n):
        pass
'''
CALLEES = {'call': 'f1', 'meth': 'P.m', 'prop': 'P.prop', 'pass': None}
# case -> (hook, caller compiled, callee compiled)
CASES = {
    'A ceval -> ceval, no hook': (None, False, False),
    'B ceval -> ceval, under the hook': ('hook', False, False),
    'C native -> native, under the hook': ('hook', True, True),
    'D ceval -> native, under the hook': ('hook', False, True),
    'E native -> ceval, under the hook': ('hook', True, False),
    'F ceval -> native, no hook (vectorcall)': ('nohook', False, True),
    'G native -> ceval, no hook': ('nohook', True, False),
    'H native -> native, no hook': ('nohook', True, True),
}


def prepare_for(kind, case, n):
    hook, caller_c, callee_c = CASES[case]

    def prepare():
        from paal import install, _rt
        from paal.runtime import _RUNTIME
        from paal.testing import wait_jit_idle
        ns = {}
        exec(SRC, ns)
        work = ns['work_' + kind]
        callee = {'f1': ns['f1'], 'P.m': ns['P'].m, 'P.prop': ns['P'].prop.fget, None: None}[CALLEES[kind]]
        for _ in range(400):
            work(40)
        if hook is not None:
            install(threshold=16, engine='rote')
            if not caller_c:
                _rt.disable_code(work.__code__)
            if callee is not None and not callee_c:
                _rt.disable_code(callee.__code__)
            for _ in range(40):
                before = _RUNTIME.compiles
                for _ in range(200):
                    work(40)
                wait_jit_idle()
                if _RUNTIME.compiles == before:
                    break
            if hook == 'nohook':
                for f in ([work] if caller_c else []) + ([callee] if callee is not None and callee_c else []):
                    _rt.set_function_entry(f, True)
                _rt.unhook()
                for _ in range(400):
                    work(40)
        return lambda: work(n)
    return prepare


def one(kind, case):
    from paal.tools import footprint
    small = footprint.measure(prepare_for(kind, case, 100)).instructions
    large = footprint.measure(prepare_for(kind, case, 1100)).instructions
    return (large - small) / 1000


if __name__ == '__main__':
    if sys.argv[1:2] == ['--child']:
        print(json.dumps(one(sys.argv[2], sys.argv[3])))
        sys.exit(0)
    import concurrent.futures as cf
    jobs = [(k, c) for c in CASES for k in CALLEES]
    def run(job):
        k, c = job
        p = subprocess.run([sys.executable, __file__, '--child', k, c], stdout=subprocess.PIPE, text=True, env={**os.environ, 'PYTHONHASHSEED': '0'})
        try:
            return float(p.stdout.strip().splitlines()[-1])
        except Exception:
            return float('nan')
    with cf.ThreadPoolExecutor(8) as pool:
        res = dict(zip(jobs, pool.map(run, jobs)))
    print(f'{"":44} {"f1(i)":>9} {"p.m(i)":>9} {"p.prop":>9}   (instructions per iteration, the loop itself taken off)')
    for c in CASES:
        base = res[('pass', c)]
        print(f'{c:44} {res[("call", c)] - base:9.1f} {res[("meth", c)] - base:9.1f} {res[("prop", c)] - base:9.1f}   (loop {base:.1f})')
