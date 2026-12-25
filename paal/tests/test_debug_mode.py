import json
import os
import subprocess
import sys
import typing as ta

import pytest

from .. import CodeReclaimConfig
from .. import Config
from .. import DebugConfig
from .. import InstallConfig
from .. import _rt
from .. import api
from .. import cli
from ..testing import native_backend
from ..utils import dataclasses as dc
from ..utils import debug as debug_utils
from ..utils import marshal as msh


##


_BUILD_INFO = _rt.get_build_info()
_SUBPROC_TIMEOUT = 300 if (_BUILD_INFO['tsan'] or _BUILD_INFO['asan'] or _BUILD_INFO.get('ubsan')) else 60


def _run_py(code: str) -> dict[str, ta.Any]:
    res = subprocess.run(
        [sys.executable, '-c', code],
        capture_output=True,
        text=True,
        check=False,
        timeout=_SUBPROC_TIMEOUT,
    )
    assert res.returncode == 0, f'rc={res.returncode}\nstdout:\n{res.stdout}\nstderr:\n{res.stderr}'
    return json.loads(res.stdout.strip())


def test_debug_and_install_config_marshaling() -> None:
    assert Config is InstallConfig

    dbg = DebugConfig()
    assert dbg.sync is False
    assert dbg.raise_on_error is False
    assert dbg.compile_under_monitoring is False
    assert dbg.run_under_monitoring is False

    with pytest.raises(TypeError):
        DebugConfig(True)  # type: ignore[call-arg]

    with pytest.raises(dc.FrozenInstanceError):
        dbg.sync = True  # type: ignore[misc]

    cfg = InstallConfig(
        engine='hir',
        hookless=False,
        direct_entries=True,
        threshold=2,
        call_stats=True,
        compile_workers=0,
        self_accel=False,
        self_threshold=500,
        self_interleave=2,
        self_max_bytecode=2048,
        reclaim=CodeReclaimConfig(
            enabled=True,
            max_code_bytes=16 * 1024 * 1024,
            high_watermark_bytes=12 * 1024 * 1024,
            low_watermark_bytes=8 * 1024 * 1024,
            evict_idle_s=5.0,
        ),
        debug=DebugConfig(
            sync=True,
            raise_on_error=True,
            compile_under_monitoring=True,
            run_under_monitoring=True,
        ),
    )
    raw = msh.marshal(cfg)
    u_full: InstallConfig = msh.unmarshal(raw, InstallConfig)
    u_partial: InstallConfig = msh.unmarshal({'debug': {'sync': True}}, InstallConfig)
    u_reclaim: InstallConfig = msh.unmarshal({'reclaim': {'enabled': True, 'max_code_bytes': 1024}}, InstallConfig)
    u_empty: InstallConfig = msh.unmarshal({}, InstallConfig)
    assert u_full == cfg
    assert u_partial == InstallConfig(debug=DebugConfig(sync=True))
    assert u_reclaim == InstallConfig(reclaim=CodeReclaimConfig(enabled=True, max_code_bytes=1024))
    assert u_empty == InstallConfig()

    parsed = cli.parse_config_args([
        '--hir',
        '--debug-sync',
        '--debug-raise-on-error',
        '--debug-compile-under-monitoring',
        '--debug-run-under-monitoring',
    ])
    assert parsed == InstallConfig(
        engine='hir',
        debug=DebugConfig(
            sync=True,
            raise_on_error=True,
            compile_under_monitoring=True,
            run_under_monitoring=True,
        ),
    )

    with pytest.raises(SystemExit) as exc:
        cli.parse_config_args(['--self-accel', '--debug-sync'])
    assert exc.value.code == 2

    with pytest.raises(SystemExit) as exc:
        cli.parse_config_args(['--reclaim-code', '--debug-sync'])
    assert exc.value.code == 2

    with pytest.raises(SystemExit) as exc:
        cli.parse_config_args(['--max-code-bytes', '65536', '--debug-sync'])
    assert exc.value.code == 2

    with pytest.raises(ValueError, match=r'debug\.sync'):
        api.install(reclaim=CodeReclaimConfig(enabled=True), debug=DebugConfig(sync=True))

    with pytest.raises(ValueError, match=r'debug\.sync'):
        api.install(reclaim=CodeReclaimConfig(max_code_bytes=65536), debug=DebugConfig(sync=True))


def test_is_debugger_attached_dynamic() -> None:
    def _noop_trace(frame: ta.Any, event: str, arg: ta.Any) -> ta.Any:
        return _noop_trace

    old_trace = sys.gettrace()
    try:
        sys.settrace(_noop_trace)
        assert debug_utils.is_debugger_attached() is True
    finally:
        sys.settrace(old_trace)

    mon = sys.monitoring
    if mon.get_tool(mon.DEBUGGER_ID) is None:
        try:
            mon.use_tool_id(mon.DEBUGGER_ID, 'test_debugger_check')
            assert debug_utils.is_debugger_attached() is True
        finally:
            mon.free_tool_id(mon.DEBUGGER_ID)


def test_sync_mode_hir_zero_threads_and_tier_up() -> None:
    out = _run_py("""
import json
import threading
import paal

def helper(x):
    return x * 2 + 1

def hot_loop(n):
    s = 0
    for i in range(n):
        s += helper(i)
    return s

def gen_squares(n):
    for i in range(n):
        yield i * i

def poly_add(a, b):
    return a + b

paal.install_from_config(paal.InstallConfig(
    threshold=1,
    call_stats=True,
    debug=paal.DebugConfig(sync=True),
))
threads_after_install = threading.active_count()

r1 = hot_loop(20)
compiled_after_first = paal.is_compiled(hot_loop)
md_first = paal.get_compiled_metadata(hot_loop)
tier_after_first = md_first['tier'] if md_first else None

r_loop = [hot_loop(20) for _ in range(15)]
md_opt = paal.get_compiled_metadata(hot_loop)
tier_after_opt = md_opt['tier'] if md_opt else None
native_calls = paal.get_code_state(hot_loop)['native_calls']

gen_res = [sum(gen_squares(10)) for _ in range(25)]
gen_compiled = paal.is_compiled(gen_squares)

# Trigger a polymorphic storm recompile synchronously
for _ in range(50):
    assert poly_add(1, 2) == 3
for _ in range(80):
    assert poly_add(1.5, 2.5) == 4.0
poly_compiled = paal.is_compiled(poly_add)

threads_after_run = threading.active_count()
paal.shutdown()

# Also test direct_entries=True (call_stats=False) in sync mode
paal.install(threshold=1, direct_entries=True, debug=paal.DebugConfig(sync=True))
direct_res = [hot_loop(15) for _ in range(20)]
direct_tier = (paal.get_compiled_metadata(hot_loop) or {}).get('tier')
threads_direct = threading.active_count()
paal.shutdown()

print(json.dumps({
    'threads_after_install': threads_after_install,
    'threads_after_run': threads_after_run,
    'threads_direct': threads_direct,
    'compiled_after_first': compiled_after_first,
    'tier_after_first': tier_after_first,
    'tier_after_opt': tier_after_opt,
    'native_calls': native_calls,
    'r1': r1,
    'r_loop_ok': all(x == r1 for x in r_loop),
    'gen_ok': all(x == sum(i * i for i in range(10)) for x in gen_res),
    'gen_compiled': gen_compiled,
    'poly_compiled': poly_compiled,
    'direct_ok': all(x == sum(i * 2 + 1 for i in range(15)) for x in direct_res),
    'direct_tier': direct_tier,
}))
""")
    assert out['threads_after_install'] == 1
    assert out['threads_after_run'] == 1
    assert out['threads_direct'] == 1
    assert out['compiled_after_first'] is True
    assert out['tier_after_first'] == 'first'
    assert out['tier_after_opt'] == 'optimizing'
    assert out['native_calls'] > 0
    assert out['r1'] == sum(i * 2 + 1 for i in range(20))
    assert out['r_loop_ok'] is True
    assert out['gen_ok'] is True
    assert out['gen_compiled'] is True
    assert out['poly_compiled'] is True
    assert out['direct_ok'] is True
    assert out['direct_tier'] == 'optimizing'


def test_sync_mode_hookless_and_rote() -> None:
    out = _run_py("""
import json
import threading
import paal
import paal._rt as rt

def work_hl(n):
    s = 0
    for i in range(n):
        s += i
    return s

def work_rote(n):
    s = 0
    for i in range(n):
        s += i * 3
    return s

paal.install(
    engine='hir',
    hookless=True,
    threshold=1,
    call_stats=True,
    debug=paal.DebugConfig(sync=True),
)
hl_mode = rt.entry_mode()
hl_threads_before = threading.active_count()
hl_vals = [work_hl(25) for _ in range(20)]
hl_compiled = paal.is_compiled(work_hl)
hl_native = paal.get_code_state(work_hl)['native_calls']
hl_threads_after = threading.active_count()
paal.shutdown()

paal.install(
    engine='rote',
    threshold=1,
    call_stats=True,
    debug=paal.DebugConfig(sync=True),
)
rote_threads_before = threading.active_count()
rote_vals = [work_rote(25) for _ in range(10)]
rote_compiled = paal.is_compiled(work_rote)
rote_native = paal.get_code_state(work_rote)['native_calls']
rote_threads_after = threading.active_count()
paal.shutdown()

print(json.dumps({
    'hl_mode': hl_mode,
    'hl_threads': [hl_threads_before, hl_threads_after],
    'hl_compiled': hl_compiled,
    'hl_native': hl_native,
    'hl_ok': all(v == sum(range(25)) for v in hl_vals),
    'rote_threads': [rote_threads_before, rote_threads_after],
    'rote_compiled': rote_compiled,
    'rote_native': rote_native,
    'rote_ok': all(v == sum(i * 3 for i in range(25)) for v in rote_vals),
}))
""")
    assert out['hl_mode'] == 'vectorcall'
    assert out['hl_threads'] == [1, 1]
    assert out['hl_compiled'] is True
    assert out['hl_native'] > 0
    assert out['hl_ok'] is True
    assert out['rote_threads'] == [1, 1]
    assert out['rote_compiled'] is True
    assert out['rote_native'] > 0
    assert out['rote_ok'] is True


def test_sync_mode_validation_and_mode_switch() -> None:
    out = _run_py("""
import json
import threading
import paal

bad_self_accel = False
try:
    paal.install(self_accel=True, debug=paal.DebugConfig(sync=True))
except ValueError:
    bad_self_accel = True

paal.install(threshold=2)
async_threads = threading.active_count()
switch_while_installed_err = False
try:
    paal.install(threshold=2, debug=paal.DebugConfig(sync=True))
except RuntimeError:
    switch_while_installed_err = True

# Bare uninstall() followed by switching to sync mode must stop idle workers
paal.uninstall()
paal.install(threshold=2, debug=paal.DebugConfig(sync=True))
sync_threads = threading.active_count()

switch_back_while_installed_err = False
try:
    paal.install(threshold=2)
except RuntimeError:
    switch_back_while_installed_err = True

paal.shutdown()
paal.install(threshold=2)
resumed_async_threads = threading.active_count()
paal.shutdown()

print(json.dumps({
    'bad_self_accel': bad_self_accel,
    'async_threads': async_threads,
    'switch_while_installed_err': switch_while_installed_err,
    'sync_threads': sync_threads,
    'switch_back_while_installed_err': switch_back_while_installed_err,
    'resumed_async_threads': resumed_async_threads,
}))
""")
    assert out['bad_self_accel'] is True
    assert out['async_threads'] >= 2
    assert out['switch_while_installed_err'] is True
    assert out['sync_threads'] == 1
    assert out['switch_back_while_installed_err'] is True
    assert out['resumed_async_threads'] >= 2


def test_sync_mode_raise_on_error_propagates_cleanly() -> None:
    out = _run_py("""
import json
import paal
from paal.hir.runtime import engine as hir_engine_mod

def boom_swallow(x):
    return x + 10

def boom_raise(x):
    return x + 20

def healthy(x):
    return x * 3

orig_compile = hir_engine_mod.compile_code
target_codes = {boom_swallow.__code__, boom_raise.__code__}

def flaky_compile(code, *args, **kwargs):
    if code in target_codes:
        raise RuntimeError('boom_from_compiler')
    return orig_compile(code, *args, **kwargs)

hir_engine_mod.compile_code = flaky_compile
try:
    paal.install(threshold=1, debug=paal.DebugConfig(sync=True, raise_on_error=False))
    swallow_res = boom_swallow(5)
    swallow_fail = paal.get_compile_failure(boom_swallow)
    swallow_reason = swallow_fail.reason if swallow_fail else None
    paal.shutdown()

    paal.install(threshold=1, debug=paal.DebugConfig(sync=True, raise_on_error=True))
    raised_msg = None
    try:
        boom_raise(5)
    except RuntimeError as e:
        raised_msg = str(e)
    # Runtime must remain healthy after propagating compiler exception
    healthy_res = [healthy(i) for i in range(5)]
    healthy_compiled = paal.is_compiled(healthy)
    paal.shutdown()
finally:
    hir_engine_mod.compile_code = orig_compile

print(json.dumps({
    'swallow_res': swallow_res,
    'swallow_reason': swallow_reason,
    'raised_msg': raised_msg,
    'healthy_res': healthy_res,
    'healthy_compiled': healthy_compiled,
}))
""")
    assert out['swallow_res'] == 15
    assert out['swallow_reason'] == 'internal_error'
    assert out['raised_msg'] == 'boom_from_compiler'
    assert out['healthy_res'] == [0, 3, 6, 9, 12]
    assert out['healthy_compiled'] is True


def test_compile_and_run_under_monitoring() -> None:
    out = _run_py("""
import json
import sys
import paal

def helper_m(x):
    return x + 1

def fn_refused(n):
    s = 0
    for i in range(n):
        s += helper_m(i)
    return s

def fn_compile_only(n):
    s = 0
    for i in range(n):
        s += helper_m(i)
    return s

def fn_run_mon(n):
    s = 0
    for i in range(n):
        s += helper_m(i)
    return s

def fn_sysmon(n):
    s = 0
    for i in range(n):
        s += i
    return s

def _trace(frame, event, arg):
    return _trace

# 1) Default under sys.settrace: refused with 'instrumented'
paal.install(threshold=1, call_stats=True, debug=paal.DebugConfig(sync=True))
sys.settrace(_trace)
try:
    r_ref = [fn_refused(5) for _ in range(5)]
finally:
    sys.settrace(None)
ref_fail = paal.get_compile_failure(fn_refused)
ref_reason = ref_fail.reason if ref_fail else None
ref_compiled = paal.is_compiled(fn_refused)
paal.shutdown()

# 2) compile_under_monitoring=True, run_under_monitoring=False under sys.settrace:
#    compiles (READY), does not execute native while trace is active
paal.install(
    threshold=1,
    call_stats=True,
    debug=paal.DebugConfig(sync=True, compile_under_monitoring=True, run_under_monitoring=False),
)
sys.settrace(_trace)
try:
    r_co = [fn_compile_only(5) for _ in range(5)]
    co_compiled = paal.is_compiled(fn_compile_only)
    co_native_under_trace = paal.get_code_state(fn_compile_only)['native_calls']
finally:
    sys.settrace(None)
paal.shutdown()

# 3) run_under_monitoring=True under sys.settrace: compiles AND runs native
paal.install(
    threshold=1,
    call_stats=True,
    debug=paal.DebugConfig(sync=True, run_under_monitoring=True),
)
sys.settrace(_trace)
try:
    r_rm = [fn_run_mon(5) for _ in range(10)]
    rm_compiled = paal.is_compiled(fn_run_mon)
    rm_native_under_trace = paal.get_code_state(fn_run_mon)['native_calls']
finally:
    sys.settrace(None)
paal.shutdown()

# 4) run_under_monitoring=True under sys.monitoring DEBUGGER_ID
mon = sys.monitoring
mon.use_tool_id(mon.DEBUGGER_ID, 'test_dbg')
mon.register_callback(mon.DEBUGGER_ID, mon.events.PY_START, lambda code, off: None)
mon.set_events(mon.DEBUGGER_ID, mon.events.PY_START)
try:
    paal.install(
        threshold=1,
        call_stats=True,
        debug=paal.DebugConfig(sync=True, run_under_monitoring=True),
    )
    r_sm = [fn_sysmon(10) for _ in range(10)]
    sm_compiled = paal.is_compiled(fn_sysmon)
    sm_native = paal.get_code_state(fn_sysmon)['native_calls']
    paal.shutdown()
finally:
    mon.set_events(mon.DEBUGGER_ID, 0)
    mon.register_callback(mon.DEBUGGER_ID, mon.events.PY_START, None)
    mon.free_tool_id(mon.DEBUGGER_ID)

print(json.dumps({
    'ref_reason': ref_reason,
    'ref_compiled': ref_compiled,
    'co_compiled': co_compiled,
    'co_native_under_trace': co_native_under_trace,
    'rm_compiled': rm_compiled,
    'rm_native_under_trace': rm_native_under_trace,
    'sm_compiled': sm_compiled,
    'sm_native': sm_native,
    'vals_ok': (
        all(v == 15 for v in r_ref) and
        all(v == 15 for v in r_co) and
        all(v == 15 for v in r_rm) and
        all(v == 45 for v in r_sm)
    ),
}))
""")
    assert out['ref_reason'] == 'instrumented'
    assert out['ref_compiled'] is False
    assert out['co_compiled'] is True
    assert out['co_native_under_trace'] == 0
    assert out['rm_compiled'] is True
    assert out['rm_native_under_trace'] > 0
    assert out['sm_compiled'] is True
    assert out['sm_native'] > 0
    assert out['vals_ok'] is True


def test_sync_mode_exits_cleanly_without_explicit_shutdown() -> None:
    """Process exit under DebugConfig(sync=True) without explicit paal.shutdown() must not trigger _drain_sync."""

    if not native_backend():
        pytest.skip('no native backend for this arch')

    env = dict(os.environ)
    env.pop('PAAL_CONFIG', None)
    code = """
import paal
paal.install(threshold=1, debug=paal.DebugConfig(sync=True))
G = 5
def f(x):
    return x + G
for i in range(6):
    assert f(i) == i + 5
# Intentionally exit without calling paal.shutdown()
"""
    proc = subprocess.run(
        [sys.executable, '-c', code],
        capture_output=True,
        text=True,
        timeout=_SUBPROC_TIMEOUT,
        env=env,
        check=False,
    )
    assert proc.returncode == 0, f'rc={proc.returncode}\nstderr:\n{proc.stderr}'
    assert 'Exception ignored' not in proc.stderr, proc.stderr
    assert 'Traceback' not in proc.stderr, proc.stderr


def test_sync_mode_defers_compile_when_signal_pending() -> None:
    """
    DebugConfig(sync=True) must not invoke the inline compiler on a frame entry that already has a pending
    signal/async exception on tstate->eval_breaker, or the inline compiler consumes SIGINT before the target frame
    runs (caught by test_generators.SignalAndYieldFromTest.test_raise_and_yield_from).
    """

    if not native_backend():
        pytest.skip('no native backend for this arch')

    out = _run_py("""
import json
import paal

try:
    import _testcapi
except ImportError:
    _testcapi = None

if _testcapi is None or not hasattr(_testcapi, 'raise_SIGINT_then_send_None'):
    print(json.dumps({'skipped': True}))
else:
    def gen1():
        return (yield from gen2())

    def gen2():
        try:
            yield
        except KeyboardInterrupt:
            return 'PASSED'
        else:
            return 'FAILED'

    paal.install(threshold=2, debug=paal.DebugConfig(sync=True))
    results = []
    try:
        for _ in range(5):
            g = gen1()
            g.send(None)
            try:
                _testcapi.raise_SIGINT_then_send_None(g)
            except StopIteration as exc:
                results.append(exc.value)
            except BaseException as exc:
                results.append(f'UNEXPECTED:{type(exc).__name__}')
    finally:
        compiled = (paal.is_compiled(gen1), paal.is_compiled(gen2))
        paal.shutdown()

    print(json.dumps({'skipped': False, 'results': results, 'compiled': list(compiled)}))
""")
    if out['skipped']:
        pytest.skip('_testcapi.raise_SIGINT_then_send_None unavailable')
    assert out['results'] == ['PASSED'] * 5
    assert any(out['compiled'])


def test_sys_monitoring_fast_bypass_skips_unmarked_hot_code() -> None:
    """
    L4 Part 1: when `sys.monitoring` is active without a monitoring override or mark, `eval_frame` must bypass
    `hot_code_state` immediately so unmarked functions stay at `counter == 0` (`COUNTING`) without compile churn,
    while `@compile_under_instrumentation` and `DebugConfig(compile_under_monitoring=True)` still compile.
    """

    if not native_backend():
        pytest.skip('no native backend for this arch')

    out = _run_py("""
import json
import sys
import paal
from paal.testing import wait_jit_idle

def unmarked(n):
    s = 0
    for i in range(n):
        s += i
    return s

tool_id = 3
events_seen = [0]
sys.monitoring.use_tool_id(tool_id, 'paal_l4_test')
def _on_start(code, off):
    events_seen[0] += 1

sys.monitoring.register_callback(tool_id, sys.monitoring.events.PY_START, _on_start)

# 1. Global monitoring active, NO override, NO mark yet -> unmarked stays at counter=0 / COUNTING
paal.install(threshold=2, direct_entries=True)
sys.monitoring.set_events(tool_id, sys.monitoring.events.PY_START)
try:
    vals_unmarked = [unmarked(10) for _ in range(100)]
    st_unmarked_mon = paal.get_code_state(unmarked)
    comp_unmarked_mon = paal.is_compiled(unmarked)
finally:
    sys.monitoring.set_events(tool_id, 0)

# Once monitoring is disabled, unmarked compiles normally
for _ in range(30):
    unmarked(10)
wait_jit_idle()
comp_unmarked_after = paal.is_compiled(unmarked)

# 2. Local monitoring event on unmarked_local -> also bypassed cleanly
def unmarked_local(n):
    return n + 1

sys.monitoring.set_local_events(tool_id, unmarked_local.__code__, sys.monitoring.events.PY_START)
try:
    for _ in range(100):
        assert unmarked_local(5) == 6
    st_local_mon = paal.get_code_state(unmarked_local)
finally:
    sys.monitoring.set_local_events(tool_id, unmarked_local.__code__, 0)

# 3. Marked function with @compile_under_instrumentation STILL compiles under global monitoring
@paal.compile_under_instrumentation
def marked(n):
    s = 0
    for i in range(n):
        s += i * 2
    return s

sys.monitoring.set_events(tool_id, sys.monitoring.events.PY_START)
try:
    vals_marked = [marked(10) for _ in range(50)]
    wait_jit_idle()
    comp_marked = paal.is_compiled(marked)
finally:
    sys.monitoring.set_events(tool_id, 0)

paal.shutdown()

# 4. DebugConfig(compile_under_monitoring=True) compiles unmarked functions under monitoring
def unmarked_override(n):
    return n * 3

paal.install(threshold=2, debug=paal.DebugConfig(sync=True, compile_under_monitoring=True))
sys.monitoring.set_events(tool_id, sys.monitoring.events.PY_START)
try:
    for _ in range(10):
        assert unmarked_override(4) == 12
    comp_override = paal.is_compiled(unmarked_override)
finally:
    sys.monitoring.set_events(tool_id, 0)
    sys.monitoring.free_tool_id(tool_id)
    paal.shutdown()

print(json.dumps({
    'vals_ok': all(v == 45 for v in vals_unmarked) and all(v == 90 for v in vals_marked),
    'events_seen': events_seen[0],
    'unmarked_counter': st_unmarked_mon['counter'],
    'unmarked_state': st_unmarked_mon['state'],
    'comp_unmarked_mon': comp_unmarked_mon,
    'comp_unmarked_after': comp_unmarked_after,
    'local_counter': st_local_mon['counter'],
    'local_state': st_local_mon['state'],
    'comp_marked': comp_marked,
    'comp_override': comp_override,
}))
""")
    assert out['vals_ok'] is True
    assert out['events_seen'] > 0
    assert out['unmarked_counter'] == 0
    assert out['unmarked_state'] == 'COUNTING'
    assert out['comp_unmarked_mon'] is False
    assert out['comp_unmarked_after'] is True
    assert out['local_counter'] == 0
    assert out['local_state'] == 'COUNTING'
    assert out['comp_marked'] is True
    assert out['comp_override'] is True
