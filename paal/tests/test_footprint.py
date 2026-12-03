"""
The footprint tool (paal.tools.footprint, docs/56): a stretch of work single-stepped, its instructions counted by
region and by C function, and its generated code by the bytes that ran. Under the interpreter there is no generated
code and the interpreter's loop is the first function; under the JIT the hot function's code is entered, less of it
runs than there is, and paal's helpers appear by name.
"""
import json
import subprocess
import sys

import pytest

from ..testing import native_backend


##


_DRIVER = r"""
import dataclasses, json, sys
from paal.tools import footprint

SRC = '''
class P:
    def __init__(self, x):
        self.x = x
    def get(self):
        return self.x

def work(n):
    t = 0
    for i in range(n):
        p = P(i)
        t += p.get()
    return t
'''

def prepare(jit):
    def go():
        ns = {}
        exec(SRC, ns)
        fn = lambda: ns['work'](40)  # noqa: E731
        if jit:
            from paal import install
            from paal.testing import drive_to_optimized, wait_jit_idle
            install(threshold=1)
            drive_to_optimized(ns['work'], 30)
            for _ in range(30):
                ns['work'](30)
            fn()
            wait_jit_idle()
        else:
            for _ in range(30):
                ns['work'](30)
        return fn
    return go

out = {}
try:
    for jit in (False, True):
        fp = footprint.measure(prepare(jit))
        assert footprint.render(fp)
        out['jit' if jit else 'interp'] = dataclasses.asdict(fp)
except footprint.Unavailable as e:
    out = {'unavailable': str(e)}
print(json.dumps(out))
"""


def test_a_loop_stepped_under_the_interpreter_and_the_jit() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    res = subprocess.run(  # noqa: S603
        [sys.executable, '-W', 'ignore', '-c', _DRIVER], capture_output=True, text=True, timeout=600, check=False)
    assert res.returncode == 0, (res.returncode, res.stdout[-500:], res.stderr[-2000:])
    out = json.loads(res.stdout.strip().splitlines()[-1])
    if 'unavailable' in out:
        pytest.skip(out['unavailable'])

    def regions(fp: dict) -> dict:
        return {r['name']: r for r in fp['regions']}

    interp, jit = out['interp'], out['jit']
    assert 'generated code' not in regions(interp) and not interp['functions']
    assert interp['instructions'] == sum(r['instructions'] for r in interp['regions']) > 10_000
    assert regions(interp)['python']['instructions'] > 0.8 * interp['instructions']
    # the instructions outside generated code, by C function: all of them, the interpreter's loop first
    assert sum(c['instructions'] for c in interp['c_functions']) == interp['instructions']
    assert interp['c_functions'][0]['name'].partition('.')[0] == \
        '_PyEval_EvalFrameDefault'  # might be '_PyEval_EvalFrameDefault.localalias.lto_priv.0'
    assert interp['c_functions'][0]['library'] == 'python'

    gen = regions(jit)['generated code']
    assert gen['instructions'] > 1000 and 0 < gen['lines'] <= gen['instructions'] and gen['pages'] >= 1
    assert jit['instructions'] < interp['instructions']  # (what the JIT is for)
    work = next(f for f in jit['functions'] if f['qualname'] == 'work')
    assert work['kind'] == 'hir'
    assert 0 < work['executed'] < work['size']             # its cold paths did not run
    assert work['instructions'] > work['executed'] / 15    # a loop: its bytes ran many times over
    for r in jit['regions']:
        assert r['pages'] <= r['lines'] <= r['instructions']
    assert sum(c['instructions'] for c in jit['c_functions']) == jit['instructions'] - gen['instructions']
    assert any(c['library'] == 'paal _rt' and c['name'].startswith('paal_') for c in jit['c_functions'])
