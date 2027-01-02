"""
Hardening and `os.fork()` stress tests for `paal.workers` (joinable threads, subprocess workers, pools, and runtime
fork quiescing).
"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import typing as ta

import pytest

from ... import _rt
from ...testing import native_backend
from ..base import WorkerAbortedError
from ..base import WorkerPool
from ..base import WorkerTimeoutError
from ..subproc import SubprocWorkerClient
from ..threads import CleanRunner
from ..threads import ThreadRpcWorker


##


_BUILD_INFO = _rt.get_build_info()
_SAN = bool(_BUILD_INFO['asan'] or _BUILD_INFO['tsan'])
_SUBPROC_TIMEOUT = 240 if _SAN else 180


def _pid_alive_non_zombie(pid: int) -> bool:
    """Return True if `pid` exists and is not a Linux `<defunct>` zombie."""

    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    stat_path = f'/proc/{pid}/stat'
    if os.path.exists(stat_path):
        try:
            with open(stat_path, encoding='utf-8') as f:
                data = f.read()
            rparen = data.rfind(')')
            if rparen != -1:
                state = data[rparen + 2:rparen + 3]
                if state == 'Z':
                    return False
        except OSError:
            return False
    return True


def _pid_is_zombie(pid: int) -> bool:
    stat_path = f'/proc/{pid}/stat'
    if not os.path.exists(stat_path):
        return False
    try:
        with open(stat_path, encoding='utf-8') as f:
            data = f.read()
        rparen = data.rfind(')')
        return rparen != -1 and data[rparen + 2:rparen + 3] == 'Z'
    except OSError:
        return False


def _run_py(
        script: str,
        *args: str,
        warn_error_deprecation: bool = False,
        timeout: int = _SUBPROC_TIMEOUT,
) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable]
    if warn_error_deprecation:
        cmd.extend(['-W', 'error::DeprecationWarning'])
    cmd.extend(['-c', script, *args])
    return subprocess.run(  # noqa: S603
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


##
# Shared RpcWorker interface tests (threads)


def test_thread_rpc_worker_call_run_timeout_and_clean_join() -> None:
    def handler(req: ta.Any) -> ta.Any:
        tag = req[0]
        if tag == 'add':
            return req[1] + req[2]
        if tag == 'sleep':
            time.sleep(req[1])
            return 'slept'
        raise ValueError(f'bad req: {req!r}')

    w = ThreadRpcWorker(handler, name='test-rpc-thread')
    try:
        assert w.call(('add', 19, 23)) == 42
        assert w.run(lambda: w.call(('add', 3, 4))) == 7  # re-entrant safe
        with pytest.raises(ValueError, match='bad req'):
            w.call(('nope',))
        # Worker survives handler exceptions.
        assert w.call(('add', 1, 2)) == 3
        with pytest.raises(WorkerTimeoutError):
            w.call(('sleep', 0.4), timeout=0.05)
    finally:
        w.close()
    assert not w.alive


def test_clean_runner_supports_call_and_run_and_reclaims_mimalloc_segment() -> None:
    cr = CleanRunner(name='test-clean-rpc', handler=lambda x: {'v': x * 2})
    try:
        assert cr.call(21) == {'v': 42}
        assert cr.run(lambda: cr.call(5)) == {'v': 10}
    finally:
        assert cr.stop() is True
    assert not cr.alive
    # Restartable after stop().
    try:
        assert cr.call(3) == {'v': 6}
    finally:
        cr.close()


##
# Hardened subprocess worker tests


_ECHO_WORKER_CODE = textwrap.dedent("""
    import os, time
    from paal.workers.subproc import run_subproc_worker

    def handle(req):
        tag = req[0]
        if tag == 'echo':
            return ('ok', req[1], os.getpid())
        if tag == 'sleep':
            time.sleep(req[1])
            return ('slept', os.getpid())
        if tag == 'crash':
            os._exit(99)
        return ('unknown', req)

    run_subproc_worker(handle)
""")


def _make_echo_client(*, timeout: float = 10.0) -> SubprocWorkerClient:
    return SubprocWorkerClient(
        cmd=[sys.executable, '-c', _ECHO_WORKER_CODE],
        timeout=timeout,
        stderr=subprocess.PIPE,
        register=False,
    )


def test_subproc_worker_large_payload_timeout_abort_and_zombie_reaping() -> None:
    cli = _make_echo_client(timeout=5.0)
    try:
        # Large (>256 KiB) payload exercises multi-chunk non-blocking poll write & read.
        big = b'x' * (300 * 1024)
        tag, got, pid1 = cli.call(('echo', big))
        assert tag == 'ok' and got == big and pid1 == cli.pid

        # Per-request timeout kills & reaps wedged worker and recovers cleanly on next call.
        t0 = time.monotonic()
        with pytest.raises(WorkerTimeoutError):
            cli.call(('sleep', 10.0), timeout=0.15)
        assert (time.monotonic() - t0) < 2.0
        assert not cli.alive
        assert not _pid_is_zombie(pid1)

        tag, _, pid2 = cli.call(('echo', b'after-timeout'))
        assert tag == 'ok' and pid2 != pid1

        # Instant abort() from another thread unblocks in-flight RPC in milliseconds.
        err_box: list[BaseException] = []

        def _do_slow() -> None:
            try:
                cli.call(('sleep', 10.0), timeout=10.0)
            except BaseException as e:  # noqa: BLE001
                err_box.append(e)

        th = threading.Thread(target=_do_slow)
        th.start()
        deadline = time.monotonic() + 2.0
        while not cli.in_flight and time.monotonic() < deadline:
            time.sleep(0.005)
        t_abort = time.monotonic()
        cli.abort()
        th.join(timeout=3.0)
        assert not th.is_alive()
        assert (time.monotonic() - t_abort) < 1.5
        assert len(err_box) == 1 and isinstance(err_box[0], WorkerAbortedError)
        assert not cli.alive
        assert not _pid_is_zombie(pid2)
    finally:
        cli.close()


def test_worker_pool_reaps_dead_idle_workers() -> None:
    pool: WorkerPool[SubprocWorkerClient] = WorkerPool(
        lambda: _make_echo_client(timeout=5.0),
        register=False,
    )
    try:
        with pool.lease() as cli:
            _, _, pid1 = cli.call(('echo', b'hi'))
            assert pid1 is not None
        assert pool.idle_count == 1
        os.kill(pid1, signal.SIGKILL)
        # Wait briefly for kernel to mark process dead/zombie.
        deadline = time.monotonic() + 2.0
        while _pid_alive_non_zombie(pid1) and time.monotonic() < deadline:
            time.sleep(0.01)
        reaped = pool.reap_idle()
        assert reaped == 1
        assert pool.idle_count == 0
        assert not _pid_is_zombie(pid1)
    finally:
        pool.close_all()


def test_subproc_worker_sigint_process_group_isolation_and_clean_stderr() -> None:
    script = textwrap.dedent("""
        import json, os, signal, subprocess, sys
        from paal.workers.subproc import SubprocWorkerClient

        os.setsid()
        worker_code = (
            'import os\\n'
            'from paal.workers.subproc import run_subproc_worker\\n'
            'run_subproc_worker(lambda r: (r, os.getpid(), os.getpgrp()))\\n'
        )
        cli = SubprocWorkerClient(
            cmd=[sys.executable, '-c', worker_code],
            timeout=10.0,
            stderr=subprocess.PIPE,
            register=False,
        )
        try:
            r1, wpid1, wpgrp = cli.call('ping1')
            got_sigint = False
            try:
                os.killpg(os.getpgrp(), signal.SIGINT)
            except KeyboardInterrupt:
                got_sigint = True
            r2, wpid2, _ = cli.call('ping2')
            proc = cli._proc
            err_stream = proc.stderr if proc is not None else None
            cli.close()
            worker_stderr = err_stream.read().decode('utf-8', 'replace') if err_stream is not None else ''
            print(json.dumps({
                'got_sigint': got_sigint,
                'parent_pgrp': os.getpgrp(),
                'worker_pgrp': wpgrp,
                'same_pid': wpid1 == wpid2,
                'r1': r1,
                'r2': r2,
                'worker_stderr': worker_stderr,
            }))
        finally:
            cli.close()
    """)
    res = _run_py(script)
    assert res.returncode == 0, (res.stdout, res.stderr)
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out['got_sigint'] is True
    assert out['worker_pgrp'] != out['parent_pgrp']
    assert out['same_pid'] is True
    assert out['r1'] == 'ping1' and out['r2'] == 'ping2'
    assert out['worker_stderr'] == ''


def test_subproc_worker_parent_sigkill_watchdog_mid_busy_and_inherited_fd() -> None:
    """
    Verify that when the parent process is `SIGKILL`ed:
    1. A worker busy sleeping (not reading stdin!) exits immediately via the zero-poll parent watchdog.
    2. Even when a live grandchild still holds an inherited copy of the worker's stdin pipe FD (so stdin never EOFs!),
       the worker STILL exits immediately via the process-scoped `pidfd_open`/`kqueue` watchdog.
    """

    parent_script = textwrap.dedent("""
        import os, sys, time
        from paal.workers.subproc import SubprocWorkerClient

        worker_code = (
            'import os, time\\n'
            'from paal.workers.subproc import run_subproc_worker\\n'
            'def h(r):\\n'
            '    if r == "pid": return os.getpid()\\n'
            '    time.sleep(30.0)\\n'
            '    return "done"\\n'
            'run_subproc_worker(h)\\n'
        )
        cli = SubprocWorkerClient(
            cmd=[sys.executable, '-c', worker_code],
            timeout=60.0,
            register=False,
        )
        wpid = cli.call('pid')
        # Keep an unhooked child process holding an inherited dup of worker's stdin FD so stdin cannot EOF.
        raw_stdin_fd = os.dup(cli._proc.stdin.fileno())
        holder_pid = os.fork()
        if holder_pid == 0:
            time.sleep(15.0)
            os._exit(0)
        os.close(raw_stdin_fd)
        print(f'{wpid} {holder_pid}', flush=True)
        # Put worker into a 30s busy sleep so it is NOT reading stdin either.
        cli.call('sleep')
    """)
    p = subprocess.Popen(  # noqa: S603
        [sys.executable, '-c', parent_script],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    wpid = -1
    holder_pid = -1
    try:
        assert p.stdout is not None
        line = p.stdout.readline().strip()
        assert line, p.stderr.read() if p.stderr is not None else ''
        wpid_s, holder_s = line.split()
        wpid = int(wpid_s)
        holder_pid = int(holder_s)
        # Give parent a brief moment to send the 'sleep' RPC so worker is actively busy.
        time.sleep(0.15)
        assert _pid_alive_non_zombie(wpid)
        assert _pid_alive_non_zombie(holder_pid)

        # Hard-kill parent with SIGKILL while grandchild still holds stdin FD and worker is mid-sleep!
        p.kill()
        p.wait(timeout=5)

        deadline = time.monotonic() + 3.0
        while _pid_alive_non_zombie(wpid) and time.monotonic() < deadline:
            time.sleep(0.02)
        assert not _pid_alive_non_zombie(wpid), f'worker {wpid} survived parent SIGKILL as an orphan!'
    finally:
        if p.poll() is None:
            p.kill()
            p.wait(timeout=5)
        for pid in (wpid, holder_pid):
            if pid > 1:
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass


##
# End-to-end `os.fork()` runtime tests


@pytest.mark.parametrize('compile_workers', [0, 2])
def test_fork_while_installed_idle_no_warning_and_child_rearms(compile_workers: int) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')

    script = textwrap.dedent("""
        import json, os, sys
        import paal
        from paal import _rt
        from paal.testing import wait_jit_idle

        def fn_before(n):
            s = 0
            for i in range(n):
                s += i * 3 + 1
            return s

        def fn_child_only(n):
            s = 0
            for i in range(n):
                s += i * 5 - 2
            return s

        def fn_parent_after(n):
            s = 0
            for i in range(n):
                s += i * 7 + 4
            return s

        want_before = sum(i * 3 + 1 for i in range(20))
        cw = int(sys.argv[1])
        paal.install(threshold=2, compile_workers=cw)
        try:
            for _ in range(10):
                assert fn_before(20) == want_before
            assert wait_jit_idle(timeout=90.0)
            assert _rt.get_code_state(fn_before.__code__)['state'] == 'READY'

            r_fd, w_fd = os.pipe()
            pid = os.fork()
            if pid == 0:
                os.close(r_fd)
                try:
                    st_before = _rt.get_code_state(fn_before.__code__)['state']
                    res_before = fn_before(20)
                    for _ in range(10):
                        res_child = fn_child_only(20)
                    idle_ok = wait_jit_idle(timeout=90.0)
                    st_child = _rt.get_code_state(fn_child_only.__code__)['state']
                    payload = json.dumps({
                        'st_before': st_before,
                        'res_before': res_before,
                        'res_child': res_child,
                        'idle_ok': idle_ok,
                        'st_child': st_child,
                    }).encode()
                    os.write(w_fd, payload)
                finally:
                    os.close(w_fd)
                    paal.shutdown()
                    os._exit(0)

            os.close(w_fd)
            chunks = []
            while True:
                b = os.read(r_fd, 4096)
                if not b:
                    break
                chunks.append(b)
            os.close(r_fd)
            _, status = os.waitpid(pid, 0)
            assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, status

            for _ in range(10):
                res_after = fn_parent_after(20)
            assert wait_jit_idle(timeout=90.0)
            st_after = _rt.get_code_state(fn_parent_after.__code__)['state']
            child_out = json.loads(b''.join(chunks).decode())
            print(json.dumps({
                'child': child_out,
                'parent_st_after': st_after,
                'parent_res_after': res_after,
            }))
        finally:
            paal.shutdown()
    """)
    res = _run_py(script, str(compile_workers), warn_error_deprecation=True)
    assert res.returncode == 0, (res.stdout, res.stderr)
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out['child']['st_before'] == 'READY'
    assert out['child']['res_before'] == sum(i * 3 + 1 for i in range(20))
    assert out['child']['res_child'] == sum(i * 5 - 2 for i in range(20))
    assert out['child']['idle_ok'] is True
    assert out['child']['st_child'] == 'READY'
    assert out['parent_st_after'] == 'READY'
    assert out['parent_res_after'] == sum(i * 7 + 4 for i in range(20))


def test_fork_keeps_idle_parent_reloc_worker_warm_and_child_spawns_own() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')

    script = textwrap.dedent("""
        import json, os, sys
        import paal
        from paal import _rt
        from paal.testing import wait_jit_idle
        from paal import runtime as prt

        def fn_a(n):
            s = 0
            for i in range(n):
                s += i * 2 + 1
            return s

        def fn_b(n):
            s = 0
            for i in range(n):
                s += i * 3 + 5
            return s

        def fn_c(n):
            s = 0
            for i in range(n):
                s += i * 4 + 9
            return s

        want_a = sum(i * 2 + 1 for i in range(25))
        want_b = sum(i * 3 + 5 for i in range(25))
        want_c = sum(i * 4 + 9 for i in range(25))
        cache_dir = sys.argv[1]
        paal.install(
            threshold=2,
            compile_workers=1,
            vault=paal.VaultConfig(
                cache_dir=cache_dir,
                use_bundled=False,
                read_only=True,
                use_reloc_worker=True,
                worker_preload_cache=False,
                lazy_compiler=False,
            ),
        )
        try:
            for _ in range(10):
                assert fn_a(25) == want_a
            assert wait_jit_idle(timeout=90.0)
            assert _rt.get_code_state(fn_a.__code__)['state'] == 'READY'

            eng = prt._RUNTIME._serving()
            pool = eng._worker_pool
            assert pool is not None
            parent_client_ids = [id(c) for c in pool.clients]
            pids_before = [c.pid for c in pool.clients if c.pid is not None]
            assert len(pids_before) >= 1

            r_fd, w_fd = os.pipe()
            pid = os.fork()
            if pid == 0:
                os.close(r_fd)
                try:
                    # Child pool must have detached every parent client (zero parent client identities or PIDs).
                    # Note: the child's restarted `jit-worker` may already have spawned a brand-new child worker if
                    # CPython's own `threading._after_fork()` triggered a compile at low threshold.
                    imm_clients = pool.clients
                    child_client_ids_immediately = [id(c) for c in imm_clients]
                    child_pids_immediately = [c.pid for c in imm_clients if c.pid is not None]
                    for _ in range(10):
                        assert fn_b(25) == want_b
                    idle_ok = wait_jit_idle(timeout=90.0)
                    child_pids = [c.pid for c in pool.clients if c.pid is not None]
                    os.write(w_fd, json.dumps({
                        'client_ids_immediately': child_client_ids_immediately,
                        'pids_immediately': child_pids_immediately,
                        'idle_ok': idle_ok,
                        'st_a': _rt.get_code_state(fn_a.__code__)['state'],
                        'st_b': _rt.get_code_state(fn_b.__code__)['state'],
                        'child_pids': child_pids,
                    }).encode())
                finally:
                    os.close(w_fd)
                    paal.shutdown()
                    os._exit(0)

            os.close(w_fd)
            chunks = []
            while True:
                b = os.read(r_fd, 4096)
                if not b:
                    break
                chunks.append(b)
            os.close(r_fd)
            _, status = os.waitpid(pid, 0)
            assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, status

            # Parent's idle reloc worker must still be the exact same warm PID!
            pids_after_fork = [c.pid for c in pool.clients if c.pid is not None]
            for _ in range(10):
                assert fn_c(25) == want_c
            assert wait_jit_idle(timeout=90.0)
            pids_after_parent_compile = [c.pid for c in pool.clients if c.pid is not None]

            child_out = json.loads(b''.join(chunks).decode())
            print(json.dumps({
                'parent_client_ids': parent_client_ids,
                'pids_before': pids_before,
                'pids_after_fork': pids_after_fork,
                'pids_after_parent_compile': pids_after_parent_compile,
                'st_c': _rt.get_code_state(fn_c.__code__)['state'],
                'child': child_out,
            }))
        finally:
            paal.shutdown()
    """)
    with tempfile.TemporaryDirectory() as td:
        res = _run_py(script, td, warn_error_deprecation=True)
    assert res.returncode == 0, (res.stdout, res.stderr)
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out['pids_before'] == out['pids_after_fork']
    assert out['pids_before'] == out['pids_after_parent_compile']
    assert out['st_c'] == 'READY'
    assert set(out['child']['client_ids_immediately']).isdisjoint(set(out['parent_client_ids']))
    assert set(out['child']['pids_immediately']).isdisjoint(set(out['pids_before']))
    assert out['child']['idle_ok'] is True
    assert out['child']['st_a'] == 'READY'
    assert out['child']['st_b'] == 'READY'
    assert out['child']['child_pids']
    assert set(out['child']['child_pids']).isdisjoint(set(out['pids_before']))


@pytest.mark.parametrize('use_reloc', [False, True])
def test_fork_mid_compile_burst_cancels_responsively_and_requeues(use_reloc: bool) -> None:
    """
    Trigger a burst of 24 cold compiles and immediately call `os.fork()` WITHOUT waiting for idle.
    Verifies:
    - `os.fork()` quiesces responsively (even mid-compile / mid-RPC) with ZERO `DeprecationWarning`.
    - Cancelled in-flight compiles are re-enqueued (never marked FAILED or left stuck in QUEUED).
    - Both parent and child finish compiling the entire burst cleanly after fork with exact results.
    """

    if not native_backend():
        pytest.skip('no native backend for this arch')

    script = textwrap.dedent("""
        import json, os, sys, time
        import paal
        from paal import _rt
        from paal.testing import wait_jit_idle

        use_reloc = sys.argv[1] == '1'
        cache_dir = sys.argv[2]

        src = '\\n'.join(
            f'def f{i}(x):\\n'
            f'    t = {i}\\n'
            f'    for k in range(x):\\n'
            f'        t += (k * {i + 1}) ^ (k + {i})\\n'
            f'    return t\\n'
            for i in range(24)
        )
        ns = {}
        exec(compile(src, '<fork-burst>', 'exec'), ns)
        fns = [ns[f'f{i}'] for i in range(24)]
        expected = [fn(15) for fn in fns]

        vault = (
            paal.VaultConfig(
                cache_dir=cache_dir,
                use_bundled=False,
                read_only=True,
                use_reloc_worker=True,
                worker_preload_cache=False,
                lazy_compiler=False,
            )
            if use_reloc else False
        )
        paal.install(threshold=1, compile_workers=2, vault=vault)
        try:
            # Fire all 24 cold compiles into the queue at once, then IMMEDIATELY fork mid-burst!
            for fn in fns:
                fn(15)

            t0 = time.monotonic()
            r_fd, w_fd = os.pipe()
            pid = os.fork()
            fork_s = time.monotonic() - t0
            if pid == 0:
                os.close(r_fd)
                try:
                    idle_ok = wait_jit_idle(timeout=120.0)
                    got = [fn(15) for fn in fns]
                    idle_ok2 = wait_jit_idle(timeout=120.0)
                    states = [_rt.get_code_state(fn.__code__)['state'] for fn in fns]
                    fails = [
                        (i, paal.get_compile_failure(fn.__code__))
                        for i, fn in enumerate(fns)
                        if paal.get_compile_failure(fn.__code__) is not None
                    ]
                    os.write(w_fd, json.dumps({
                        'idle_ok': idle_ok and idle_ok2,
                        'exact': got == expected,
                        'ready': sum(1 for s in states if s == 'READY'),
                        'failed': len(fails),
                        'states': states,
                    }).encode())
                finally:
                    os.close(w_fd)
                    paal.shutdown()
                    os._exit(0)

            os.close(w_fd)
            chunks = []
            while True:
                b = os.read(r_fd, 4096)
                if not b:
                    break
                chunks.append(b)
            os.close(r_fd)
            _, status = os.waitpid(pid, 0)
            assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, status

            p_idle = wait_jit_idle(timeout=120.0)
            p_got = [fn(15) for fn in fns]
            p_idle2 = wait_jit_idle(timeout=120.0)
            p_states = [_rt.get_code_state(fn.__code__)['state'] for fn in fns]
            p_fails = [
                i for i, fn in enumerate(fns)
                if paal.get_compile_failure(fn.__code__) is not None
            ]
            child_out = json.loads(b''.join(chunks).decode())
            print(json.dumps({
                'fork_s': fork_s,
                'parent_idle': p_idle and p_idle2,
                'parent_exact': p_got == expected,
                'parent_ready': sum(1 for s in p_states if s == 'READY'),
                'parent_failed': len(p_fails),
                'child': child_out,
            }))
        finally:
            paal.shutdown()
    """)
    with tempfile.TemporaryDirectory() as td:
        res = _run_py(script, '1' if use_reloc else '0', td, warn_error_deprecation=True)
    assert res.returncode == 0, (res.stdout, res.stderr)
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out['fork_s'] < (15.0 if _SAN else 5.0), out
    assert out['parent_idle'] is True
    assert out['parent_exact'] is True
    assert out['parent_ready'] == 24, out
    assert out['parent_failed'] == 0, out
    assert out['child']['idle_ok'] is True
    assert out['child']['exact'] is True
    assert out['child']['ready'] == 24, out
    assert out['child']['failed'] == 0, out


def test_fork_repeated_loop_and_worker_stage_warm_parent_preservation() -> None:
    """
    Verify:
    1. Repeated sequential `os.fork()` calls (5x in a row) under `-W error::DeprecationWarning` keep parent's idle
       `WorkerStage` subprocesses alive with the exact same PIDs and zero leaked/zombie workers.
    2. Each forked child runs parent's already-compiled code and can compile fresh code cleanly.
    """

    if not native_backend():
        pytest.skip('no native backend for this arch')

    script = textwrap.dedent("""
        import json, os, sys
        import paal
        from paal import _rt
        from paal.testing import wait_jit_idle
        from paal import runtime as prt

        def base_fn(n):
            s = 0
            for i in range(n):
                s += i * 2 + 3
            return s

        want_base = sum(i * 2 + 3 for i in range(30))
        paal.install(threshold=2, compile_workers=2, self_accel='off', vault=False)
        try:
            for _ in range(10):
                assert base_fn(30) == want_base
            assert wait_jit_idle(timeout=90.0)
            assert _rt.get_code_state(base_fn.__code__)['state'] == 'READY'

            stage_pids_before = sorted(
                st._proc.pid for st in prt._RUNTIME._stages
                if st is not None and st._proc is not None
            )
            assert len(stage_pids_before) >= 1

            child_results = []
            for round_i in range(5):
                r_fd, w_fd = os.pipe()
                pid = os.fork()
                if pid == 0:
                    os.close(r_fd)
                    try:
                        v = base_fn(30)
                        ns = {}
                        exec(
                            f'def child_fn_{round_i}(n):\\n'
                            f'    t = {round_i}\\n'
                            f'    for i in range(n): t += i\\n'
                            f'    return t\\n',
                            ns,
                        )
                        cfn = ns[f'child_fn_{round_i}']
                        for _ in range(6):
                            cv = cfn(20)
                        ok = wait_jit_idle(timeout=90.0)
                        st_c = _rt.get_code_state(cfn.__code__)['state']
                        os.write(w_fd, json.dumps({'v': v, 'cv': cv, 'ok': ok, 'st': st_c}).encode())
                    finally:
                        os.close(w_fd)
                        paal.shutdown()
                        os._exit(0)
                os.close(w_fd)
                buf = []
                while True:
                    b = os.read(r_fd, 4096)
                    if not b:
                        break
                    buf.append(b)
                os.close(r_fd)
                _, status = os.waitpid(pid, 0)
                assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, status
                child_results.append(json.loads(b''.join(buf).decode()))

            stage_pids_after = sorted(
                st._proc.pid for st in prt._RUNTIME._stages
                if st is not None and st._proc is not None
            )
            print(json.dumps({
                'stage_pids_before': stage_pids_before,
                'stage_pids_after': stage_pids_after,
                'child_results': child_results,
            }))
        finally:
            paal.shutdown()
    """)
    res = _run_py(script, warn_error_deprecation=True)
    assert res.returncode == 0, (res.stdout, res.stderr)
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out['stage_pids_before'] == out['stage_pids_after']
    expected_base = sum(i * 2 + 3 for i in range(30))
    for i, cr in enumerate(out['child_results']):
        assert cr['v'] == expected_base
        assert cr['cv'] == i + sum(range(20))
        assert cr['ok'] is True
        assert cr['st'] == 'READY'


def test_subproc_worker_concurrent_close_while_in_flight() -> None:
    """
    Regression (docs/145): calling `SubprocWorkerClient.close()` while another thread is mid-RPC must defer
    closing `proc.stdin`/`proc.stdout` until `call()` finishes waking on the abort pipe, preventing EBADF /
    FD-reuse races and leaving zero zombie processes.
    """

    from ..base import WorkerClosedError  # noqa: PLC0415

    for _ in range(5):
        cli = _make_echo_client(timeout=10.0)
        tag, _, wpid = cli.call(('echo', b'warm'))
        assert tag == 'ok' and wpid is not None
        err_box: list[BaseException] = []

        def _do_call(c: SubprocWorkerClient = cli, box: list[BaseException] = err_box) -> None:
            try:
                c.call(('sleep', 10.0), timeout=10.0)
            except BaseException as e:  # noqa: BLE001
                box.append(e)

        th = threading.Thread(target=_do_call)
        th.start()
        deadline = time.monotonic() + 2.0
        while not cli.in_flight and time.monotonic() < deadline:
            time.sleep(0.002)
        cli.close()
        th.join(timeout=5.0)
        assert not th.is_alive()
        assert len(err_box) == 1
        assert isinstance(err_box[0], (WorkerAbortedError, WorkerClosedError)), err_box
        assert not cli.alive
        assert not _pid_is_zombie(wpid)


def test_thread_stop_and_retire_reap_before_fork() -> None:
    """
    Regression (docs/145 BUG-8): `CleanRunner.stop()` and `ScratchRunner.retire()` wait for Linux kernel task
    reaping after `pthread_join()` and honor `raise_on_timeout=True`, preventing `os.fork()` from seeing a stale
    `/proc/self/stat` thread count under `-W error::DeprecationWarning`.
    """

    script = textwrap.dedent("""
        import os
        from paal.workers.threads import CleanRunner, ScratchRunner

        for _ in range(15):
            cr = CleanRunner(name='test-clean')
            assert cr.run(lambda: 41 + 1) == 42
            sr = ScratchRunner(name='test-scratch')
            assert sr.run(lambda: 99) == 99
            assert sr.retire(timeout=10.0, raise_on_timeout=True) is True
            assert cr.stop(timeout=10.0, raise_on_timeout=True) is True
            pid = os.fork()
            if pid == 0:
                os._exit(0)
            _, st = os.waitpid(pid, 0)
            assert os.WIFEXITED(st) and os.WEXITSTATUS(st) == 0, st
        print('OK')
    """)
    res = _run_py(script, warn_error_deprecation=True)
    assert res.returncode == 0, (res.stdout, res.stderr)
    assert 'OK' in res.stdout
