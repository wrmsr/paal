"""
Persistent isolated subprocess workers for multi-engine differential fuzzing.

Each worker runs a single `EngineMode` in its own Python process with:
- A duplicated private stdout FD for newline-delimited JSON protocol messages (redirecting fd 1 -> fd 2 so neither
  Python `print()`, C `printf()`, nor `faulthandler` can corrupt the protocol stream).
- A per-worker stderr file (preventing pipe buffer deadlocks and preserving full crash/faulthandler logs).
- Automatic ASan/TSan `log_path` isolation and sanitizer report detection.
- Strict per-case wall-clock timeouts, RSS-capped recycling, and a ring buffer of recent batch cases.
- Clean standalone one-shot confirmation and 2-process cross-ASLR Vault reload testing.
"""
import collections
import glob
import importlib
import json
import os
import os.path
import resource
import select
import subprocess
import sys
import tempfile
import time
import typing as ta

from .models import EngineMode
from .models import EngineResult
from .models import FuzzCase
from .models import PhaseRun
from .oracle import execute_case
from .taps import EngineTap
from .taps import check_malformed_code
from .taps import get_build_capabilities


##


_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))


def _current_rss_mb() -> float:
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if getattr(sys, 'platform') == 'darwin':
        return usage / (1024.0 * 1024.0)
    return usage / 1024.0


def merge_sanitizer_options(
        existing: str,
        overrides: ta.Mapping[str, str],
        defaults: ta.Mapping[str, str] | None = None,
) -> str:
    """
    Merge sanitizer runtime option strings (colon-separated `k=v` tokens) while preserving caller flags such as
    `suppressions=...` or `second_deadlock_stack=1`. Keys in `overrides` replace any existing entry; keys in
    `defaults` are appended only when absent.
    """

    tokens = [tok for tok in existing.split(':') if tok]
    kept: list[str] = []
    present: set[str] = set()
    for tok in tokens:
        key = tok.split('=', 1)[0].strip()
        if key in overrides:
            continue
        kept.append(tok)
        present.add(key)
    if defaults:
        for k, v in defaults.items():
            if k not in present and k not in overrides:
                kept.append(f'{k}={v}')
    for k, v in overrides.items():
        kept.append(f'{k}={v}')
    return ':'.join(kept)


def _worker_main(argv: ta.Sequence[str]) -> int:
    # Reserve private FD for JSON protocol; redirect fd 1 -> fd 2 so user/runtime output cannot corrupt protocol.
    proto_fd = os.dup(1)
    os.dup2(2, 1)
    proto_out = os.fdopen(proto_fd, 'w', buffering=1, encoding='utf-8')

    mode_json = argv[0]
    vault_dir = argv[1] if len(argv) > 1 and argv[1] else None
    mode = EngineMode.from_dict(json.loads(mode_json))
    caps = get_build_capabilities()

    tap = EngineTap(mode, vault_dir=vault_dir)
    if mode.name == 'ceval':
        # Verify ceval worker stays 100% untainted (no paal hook installed).
        from ... import is_installed

        if is_installed():
            proto_out.write(json.dumps({'ready': False, 'error': 'paal unexpectedly installed in ceval worker'}) + '\n')
            proto_out.flush()
            return 2
    else:
        tap.install()
        # Keep worker JSON dispatch loop interpreted; oracle.execute_case toggles JIT on strictly for target calls.
        tap.set_thread_disabled(True)

    proto_out.write(json.dumps({
        'ready': True,
        'pid': os.getpid(),
        'asan': caps.asan,
        'tsan': caps.tsan,
        'ubsan': caps.ubsan,
    }) + '\n')
    proto_out.flush()

    try:
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            req = json.loads(line)
            cmd = req.get('cmd')
            if cmd == 'quit':
                break
            if cmd != 'run':
                proto_out.write(json.dumps({'error': f'unknown cmd {cmd!r}'}) + '\n')
                proto_out.flush()
                continue

            case = FuzzCase.from_dict(req['case'])
            expected_raw = req.get('expected')
            expected = PhaseRun.from_dict(expected_raw) if expected_raw is not None else None
            rc_calls = int(req.get('refcount_calls', 8))
            run_forcing_raw = req.get('run_forcing')
            run_forcing = bool(run_forcing_raw) if run_forcing_raw is not None else None
            forcing_max = int(req.get('forcing_max_sites', 12))
            depth_sweep_raw = req.get('depth_sweep')
            depth_sweep = bool(depth_sweep_raw) if depth_sweep_raw is not None else None
            pass_oracle_raw = req.get('run_pass_oracle')
            run_pass_oracle = bool(pass_oracle_raw) if pass_oracle_raw is not None else None
            det_mod = bool(req.get('deterministic_mod_name', False))

            if mode.malformed_only or case.kind == 'malformed':
                t0 = time.monotonic()
                try:
                    bc_mod = importlib.import_module('paal.tests.fuzz.bytecodegen')
                    if case.bytecode_spec is None:
                        raise ValueError('malformed case missing bytecode_spec')
                    code_obj = bc_mod.build_malformed_code(case.bytecode_spec)
                    err = check_malformed_code(code_obj)
                    if err is None:
                        res = EngineResult(
                            case_id=case.case_id,
                            mode=mode.name,
                            ok=True,
                            elapsed_ms=(time.monotonic() - t0) * 1000.0,
                        )
                    else:
                        res = EngineResult(
                            case_id=case.case_id,
                            mode=mode.name,
                            ok=False,
                            failure_kind='malformed_crash',
                            failure_detail=err,
                            elapsed_ms=(time.monotonic() - t0) * 1000.0,
                        )
                except Exception as e:  # noqa: BLE001
                    res = EngineResult(
                        case_id=case.case_id,
                        mode=mode.name,
                        ok=False,
                        failure_kind='malformed_crash',
                        failure_detail=f'{type(e).__name__}: {e}',
                        elapsed_ms=(time.monotonic() - t0) * 1000.0,
                    )
            else:
                res = execute_case(
                    case,
                    tap,
                    expected=expected,
                    refcount_calls=rc_calls,
                    run_forcing=run_forcing,
                    forcing_max_sites=forcing_max,
                    depth_sweep=depth_sweep,
                    run_pass_oracle=run_pass_oracle,
                    deterministic_mod_name=det_mod,
                )
                tap.set_thread_disabled(True)

            proto_out.write(json.dumps({
                'result': res.to_dict(),
                'rss_mb': round(_current_rss_mb(), 1),
            }) + '\n')
            proto_out.flush()
    finally:
        tap.shutdown()
        proto_out.close()

    return 0


class WorkerHandle:
    """Supervisor-side controller for one persistent isolated worker subprocess."""

    def __init__(
            self,
            mode: EngineMode,
            *,
            work_dir: str,
            worker_id: str,
            vault_dir: str | None = None,
            recycle_cases: int = 150,
            max_rss_mb: int = 1536,
            startup_timeout_s: float = 60.0,
    ) -> None:
        super().__init__()

        self._mode = mode
        self._work_dir = work_dir
        self._worker_id = worker_id
        self._vault_dir = vault_dir
        self._recycle_cases = recycle_cases
        self._max_rss_mb = max_rss_mb
        self._startup_timeout_s = startup_timeout_s
        self._caps = get_build_capabilities()

        self._proc: subprocess.Popen[bytes] | None = None
        self._stderr_path = os.path.join(work_dir, f'worker_{worker_id}.stderr')
        self._stderr_fh: ta.IO[bytes] | None = None
        self._san_prefix = os.path.join(work_dir, f'san_{worker_id}')
        self._buf = bytearray()
        self._cases_handled = 0
        self._last_rss_mb = 0.0
        self._recent: collections.deque[FuzzCase] = collections.deque(maxlen=8)
        self._gen = 0

    @property
    def mode(self) -> EngineMode:
        return self._mode

    @property
    def recent_cases(self) -> tuple[FuzzCase, ...]:
        return tuple(self._recent)

    def _clear_san_files(self) -> None:
        for path in glob.glob(self._san_prefix + '*'):
            try:
                os.unlink(path)
            except OSError:
                pass

    def _read_san_reports(self) -> str:
        parts: list[str] = []
        for path in sorted(glob.glob(self._san_prefix + '*')):
            try:
                with open(path, errors='replace') as f:
                    txt = f.read()
                if txt.strip():
                    parts.append(f'--- {os.path.basename(path)} ---\n{txt[:24000]}')
            except OSError:
                pass
        return '\n'.join(parts)

    def _read_stderr_since(self, pos: int) -> str:
        try:
            with open(self._stderr_path, 'rb') as f:
                f.seek(pos)
                data = f.read(32768)
            return data.decode('utf-8', errors='replace')
        except OSError:
            return ''

    def _read_line(self, timeout_s: float) -> tuple[bytes | None, bool]:
        """Read one newline-terminated line from worker stdout. Returns `(line_or_None_on_eof, timed_out)`."""

        if self._proc is None or self._proc.stdout is None:
            return None, False
        fd = self._proc.stdout.fileno()
        deadline = time.monotonic() + timeout_s
        while True:
            nl = self._buf.find(b'\n')
            if nl >= 0:
                line = bytes(self._buf[:nl])
                del self._buf[:nl + 1]
                return line, False
            rem = deadline - time.monotonic()
            if rem <= 0:
                return None, True
            ready, _, _ = select.select([fd], [], [], min(rem, 0.25))
            if not ready:
                if self._proc.poll() is not None:
                    # Drain any remaining buffered bytes after exit.
                    try:
                        chunk = os.read(fd, 65536)
                        if chunk:
                            self._buf.extend(chunk)
                            continue
                    except OSError:
                        pass
                    return None, False
                continue
            try:
                chunk = os.read(fd, 65536)
            except OSError:
                return None, False
            if not chunk:
                return None, False
            self._buf.extend(chunk)

    def start(self) -> None:
        self.close()
        self._gen += 1
        self._buf.clear()
        self._cases_handled = 0
        self._last_rss_mb = 0.0
        self._recent.clear()
        self._clear_san_files()

        os.makedirs(self._work_dir, exist_ok=True)
        self._stderr_fh = open(self._stderr_path, 'wb')  # noqa: SIM115

        env = dict(os.environ)
        env['PYTHONPATH'] = _REPO_ROOT + (os.pathsep + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
        if self._caps.asan:
            env['ASAN_OPTIONS'] = merge_sanitizer_options(
                env.get('ASAN_OPTIONS', ''),
                overrides={'log_path': self._san_prefix},
                defaults={'detect_leaks': '0'},
            )
        if self._caps.tsan:
            env['TSAN_OPTIONS'] = merge_sanitizer_options(
                env.get('TSAN_OPTIONS', ''),
                overrides={'log_path': self._san_prefix},
            )
        if self._caps.ubsan:
            env['UBSAN_OPTIONS'] = merge_sanitizer_options(
                env.get('UBSAN_OPTIONS', ''),
                overrides={'log_path': self._san_prefix},
                defaults={'print_stacktrace': '1', 'halt_on_error': '1'},
            )

        cmd = [
            sys.executable,
            '-X', 'faulthandler',
            '-m', 'paal.tests.fuzz.workers',
            json.dumps(self._mode.to_dict()),
            self._vault_dir or '',
        ]
        self._proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self._stderr_fh,
            cwd=self._work_dir,
            env=env,
        )

        scale = 4.0 if (self._caps.asan or self._caps.tsan or self._caps.ubsan) else 1.0
        line, timed_out = self._read_line(self._startup_timeout_s * scale)
        if timed_out or line is None:
            err = self._read_stderr_since(0)
            rc = self._proc.poll()
            self.close()
            raise RuntimeError(f'worker {self._worker_id} ({self._mode.name}) failed to start (rc={rc}): {err[-2000:]}')
        msg = json.loads(line.decode('utf-8'))
        if not msg.get('ready'):
            self.close()
            raise RuntimeError(f'worker {self._worker_id} not ready: {msg}')

    def close(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                if proc.poll() is None and proc.stdin is not None:
                    proc.stdin.write(b'{"cmd":"quit"}\n')
                    proc.stdin.flush()
                    proc.stdin.close()
                    proc.wait(timeout=5.0)
            except Exception:  # noqa: BLE001
                try:
                    proc.kill()
                    proc.wait(timeout=5.0)
                except Exception:  # noqa: BLE001, S110
                    pass
            for stream in (proc.stdin, proc.stdout):
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:  # noqa: BLE001, S110
                        pass
        if self._stderr_fh is not None:
            try:
                self._stderr_fh.close()
            except Exception:  # noqa: BLE001, S110
                pass
            self._stderr_fh = None

    def _ensure_alive(self) -> None:
        need_restart = (
            self._proc is None or
            self._proc.poll() is not None or
            self._cases_handled >= self._recycle_cases or
            self._last_rss_mb >= self._max_rss_mb
        )
        if need_restart:
            self.start()

    def run_case(
            self,
            case: FuzzCase,
            *,
            expected: PhaseRun | None = None,
            timeout_s: float = 45.0,
            refcount_calls: int = 8,
            run_forcing: bool | None = None,
            forcing_max_sites: int = 12,
            depth_sweep: bool | None = None,
            run_pass_oracle: bool | None = None,
            deterministic_mod_name: bool = False,
    ) -> tuple[EngineResult, str]:
        """Run one `FuzzCase` in this worker, returning `(EngineResult, stderr_delta)`."""

        self._ensure_alive()
        if self._proc is None or self._proc.stdin is None:
            raise RuntimeError('worker process not running')

        self._clear_san_files()
        stderr_pos = os.path.getsize(self._stderr_path) if os.path.exists(self._stderr_path) else 0
        self._recent.append(case)
        started = time.monotonic()

        payload = json.dumps({
            'cmd': 'run',
            'case': case.to_dict(),
            'expected': expected.to_dict() if expected is not None else None,
            'refcount_calls': refcount_calls,
            'run_forcing': run_forcing,
            'forcing_max_sites': forcing_max_sites,
            'depth_sweep': depth_sweep,
            'run_pass_oracle': run_pass_oracle,
            'deterministic_mod_name': deterministic_mod_name,
        }).encode('utf-8') + b'\n'

        try:
            self._proc.stdin.write(payload)
            self._proc.stdin.flush()
        except OSError as e:
            stderr = self._read_stderr_since(stderr_pos)
            self.close()
            return (
                EngineResult(
                    case_id=case.case_id,
                    mode=self._mode.name,
                    ok=False,
                    failure_kind='crash',
                    failure_detail=f'worker stdin broken before case: {e}',
                    elapsed_ms=(time.monotonic() - started) * 1000.0,
                ),
                stderr,
            )

        scale = 4.0 if (self._caps.asan or self._caps.tsan or self._caps.ubsan) else 1.0
        line, timed_out = self._read_line(timeout_s * scale)
        elapsed_ms = (time.monotonic() - started) * 1000.0

        if timed_out:
            try:
                self._proc.kill()
                self._proc.wait(timeout=5.0)
            except Exception:  # noqa: BLE001, S110
                pass
            stderr = self._read_stderr_since(stderr_pos)
            san = self._read_san_reports()
            if san:
                stderr = stderr + '\n' + san
            self.close()
            return (
                EngineResult(
                    case_id=case.case_id,
                    mode=self._mode.name,
                    ok=False,
                    failure_kind='timeout',
                    failure_detail=f'case exceeded {timeout_s * scale:.1f}s timeout',
                    elapsed_ms=elapsed_ms,
                ),
                stderr,
            )

        if line is None:
            rc: int | None
            try:
                rc = self._proc.wait(timeout=5.0)
            except Exception:  # noqa: BLE001
                rc = self._proc.poll()
            stderr = self._read_stderr_since(stderr_pos)
            san = self._read_san_reports()
            self.close()
            if san or rc == 66 or ': runtime error: ' in stderr:
                full_err = (san + '\n' + stderr).strip()
                return (
                    EngineResult(
                        case_id=case.case_id,
                        mode=self._mode.name,
                        ok=False,
                        failure_kind='sanitizer',
                        failure_detail=f'sanitizer abort (exit={rc})',
                        elapsed_ms=elapsed_ms,
                    ),
                    full_err,
                )
            return (
                EngineResult(
                    case_id=case.case_id,
                    mode=self._mode.name,
                    ok=False,
                    failure_kind='crash',
                    failure_detail=f'worker died unexpectedly (exit={rc})',
                    elapsed_ms=elapsed_ms,
                ),
                stderr,
            )

        msg = json.loads(line.decode('utf-8'))
        res = EngineResult.from_dict(msg['result'])
        self._cases_handled += 1
        self._last_rss_mb = float(msg.get('rss_mb', 0.0))

        stderr = self._read_stderr_since(stderr_pos)
        san = self._read_san_reports()
        if san or ': runtime error: ' in stderr:
            self.close()
            return (
                EngineResult(
                    case_id=case.case_id,
                    mode=self._mode.name,
                    ok=False,
                    failure_kind='sanitizer',
                    failure_detail='sanitizer warning reported during case execution',
                    phases=res.phases,
                    coverage=res.coverage,
                    graph_dump=res.graph_dump,
                    elapsed_ms=elapsed_ms,
                ),
                (san + '\n' + stderr).strip(),
            )
        return res, stderr


def run_standalone(
        case: FuzzCase,
        mode: EngineMode,
        *,
        expected: PhaseRun | None = None,
        timeout_s: float = 45.0,
        refcount_calls: int = 8,
        forcing_max_sites: int = 12,
        depth_sweep: bool | None = None,
        run_pass_oracle: bool | None = None,
        vault_dir: str | None = None,
        deterministic_mod_name: bool = False,
) -> tuple[EngineResult, str]:
    """Execute one case in a fresh single-use subprocess (used for crash confirmation, replay, and shrinking)."""

    with tempfile.TemporaryDirectory(prefix='paal-fuzz-one-') as td:
        w = WorkerHandle(
            mode,
            work_dir=td,
            worker_id='one',
            vault_dir=vault_dir,
            recycle_cases=1,
        )
        try:
            return w.run_case(
                case,
                expected=expected,
                timeout_s=timeout_s,
                refcount_calls=refcount_calls,
                forcing_max_sites=forcing_max_sites,
                depth_sweep=depth_sweep,
                run_pass_oracle=run_pass_oracle,
                deterministic_mod_name=deterministic_mod_name,
            )
        finally:
            w.close()


def run_vault_roundtrip(
        case: FuzzCase,
        mode: EngineMode,
        *,
        expected: PhaseRun,
        timeout_s: float = 60.0,
        refcount_calls: int = 8,
) -> tuple[EngineResult, str]:
    """
    Two-process cross-ASLR Vault test:
      Process 1 trains and persists relocatable artifacts into a fresh temp vault directory.
      Process 2 reloads the same case from that vault directory and verifies parity + zero load failures.
    """

    with tempfile.TemporaryDirectory(prefix='paal-fuzz-vault-') as vdir:
        res1, err1 = run_standalone(
            case,
            mode,
            expected=expected,
            timeout_s=timeout_s,
            refcount_calls=refcount_calls,
            vault_dir=vdir,
            deterministic_mod_name=True,
        )
        if not res1.ok:
            return (
                EngineResult(
                    case_id=case.case_id,
                    mode=mode.name,
                    ok=False,
                    failure_kind=res1.failure_kind or 'vault_error',
                    failure_detail=f'[vault train pass] {res1.failure_detail}',
                    phases=res1.phases,
                    coverage=res1.coverage,
                    engine_errors=res1.engine_errors,
                    graph_dump=res1.graph_dump,
                    elapsed_ms=res1.elapsed_ms,
                ),
                err1,
            )

        res2, err2 = run_standalone(
            case,
            mode,
            expected=expected,
            timeout_s=timeout_s,
            refcount_calls=refcount_calls,
            vault_dir=vdir,
            deterministic_mod_name=True,
        )
        if not res2.ok:
            return (
                EngineResult(
                    case_id=case.case_id,
                    mode=mode.name,
                    ok=False,
                    failure_kind=res2.failure_kind or 'vault_error',
                    failure_detail=f'[vault reload pass] {res2.failure_detail}',
                    phases=res2.phases,
                    coverage=res2.coverage,
                    engine_errors=res2.engine_errors,
                    graph_dump=res2.graph_dump,
                    elapsed_ms=res1.elapsed_ms + res2.elapsed_ms,
                ),
                (err1 + '\n' + err2).strip(),
            )

        return res2, (err1 + '\n' + err2).strip()


if __name__ == '__main__':
    raise SystemExit(_worker_main(sys.argv[1:]))
