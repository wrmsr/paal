"""
Hardened subprocess RPC client and worker-side harness.

Used by both MIR backend workers (`paal.mir.worker`) and Vault relocatable workers (`paal.hir.vault.worker`):
- Process-group isolation (`start_new_session=True`) + worker ignores `SIGINT` so terminal Ctrl-C never corrupts or
  kills background workers.
- Cross-platform zero-poll parent-death watchdog (`os.pidfd_open` + `select.poll` on Linux, `select.kqueue`
  `KQ_FILTER_PROC`/`KQ_NOTE_EXIT` on macOS, `os.getppid()` fallback) started BEFORE worker init/preload so workers exit
  immediately (`os._exit(0)`) if the parent vanishes, even mid-compile or after a bare `os.fork()`.
- Non-blocking raw-FD framed binary RPC (`<I` length + pickle) with `select.poll()`, per-request timeout, and a
  self-pipe `abort()` channel so `before_fork` / `shutdown()` unblocks compile threads in microseconds.
- Fork-safe detachment (`after_fork_child`) that closes inherited pipe FDs without signaling or waiting on parent PIDs,
  plus active zombie reaping (`reap_if_dead`) and owner-PID guards on finalizers.
"""
import _signal  # type: ignore[import-not-found]
import _thread
import errno
import os
import pickle
import select
import signal
import struct
import subprocess
import sys
import threading
import time
import typing as ta
import weakref

from .base import CompileCancelled
from .base import WorkerAbortedError
from .base import WorkerClosedError
from .base import WorkerCrashedError
from .base import WorkerTimeoutError
from .base import is_compile_cancelled
lazy from ..config import CONFIG_ENV_VAR


##
# Wire framing & env constants


_HDR = struct.Struct('<I')
WORKER_PPID_ENV_VAR = 'PAAL_WORKER_PPID'
DEFAULT_REQUEST_TIMEOUT_S = 60.0
_POLL_IN_FLAGS = (
    (getattr(select, 'POLLIN', 0) | getattr(select, 'POLLHUP', 0) | getattr(select, 'POLLERR', 0))
    if hasattr(select, 'poll') else 0
)
_POLL_OUT_FLAGS = (
    (getattr(select, 'POLLOUT', 0) | getattr(select, 'POLLHUP', 0) | getattr(select, 'POLLERR', 0))
    if hasattr(select, 'poll') else 0
)


def write_framed_message(f: ta.BinaryIO, obj: object) -> None:
    """Write a length-prefixed pickled message to a blocking binary stream (worker side)."""

    payload = pickle.dumps(obj, protocol=pickle.HIGHEST_PROTOCOL)
    f.write(_HDR.pack(len(payload)))
    f.write(payload)
    f.flush()


def read_framed_message(f: ta.BinaryIO) -> object:
    """Read a length-prefixed pickled message from a blocking binary stream (worker side)."""

    hdr = f.read(_HDR.size)
    if len(hdr) != _HDR.size:
        raise EOFError('worker pipe closed')
    (n,) = _HDR.unpack(hdr)
    payload = f.read(n)
    if len(payload) != n:
        raise EOFError('worker pipe closed mid-message')
    return pickle.loads(payload)  # noqa: S301  (our own subprocess, our own private pipe)


##
# Cross-platform zero-poll parent-death watchdog (worker side)


def _parent_watchdog_loop(expected_ppid: int) -> None:
    if expected_ppid <= 1:
        return
    if os.getppid() != expected_ppid:
        os._exit(0)

    # Linux 5.3+: process-scoped pidfd_open + poll (immune to spawning-thread exit and fork FD inheritance).
    pidfd_open = getattr(os, 'pidfd_open', None)
    if pidfd_open is not None and hasattr(select, 'poll'):
        pfd: int | None = None
        try:
            pfd = pidfd_open(expected_ppid, 0)
        except OSError:
            if os.getppid() != expected_ppid:
                os._exit(0)
            pfd = None
        if pfd is not None:
            if os.getppid() != expected_ppid:
                os._exit(0)
            poller = select.poll()
            poller.register(pfd, select.POLLIN)
            while True:
                try:
                    events = poller.poll()
                except InterruptedError:
                    continue
                except OSError:
                    break
                if events:
                    os._exit(0)

    # macOS / BSD: process-scoped kqueue EVFILT_PROC NOTE_EXIT.
    kqueue_fn = getattr(select, 'kqueue', None)
    kevent_fn = getattr(select, 'kevent', None)
    kq_filter_proc = getattr(select, 'KQ_FILTER_PROC', None)
    kq_note_exit = getattr(select, 'KQ_NOTE_EXIT', None)
    kq_ev_add = getattr(select, 'KQ_EV_ADD', None)
    kq_ev_oneshot = getattr(select, 'KQ_EV_ONESHOT', None)
    if (
        kqueue_fn is not None and
        kevent_fn is not None and
        kq_filter_proc is not None and
        kq_note_exit is not None and
        kq_ev_add is not None and
        kq_ev_oneshot is not None
    ):
        try:
            kq = kqueue_fn()
            ev = kevent_fn(
                expected_ppid,
                filter=kq_filter_proc,
                flags=kq_ev_add | kq_ev_oneshot,
                fflags=kq_note_exit,
            )
            kq.control([ev], 0, 0)
            if os.getppid() != expected_ppid:
                os._exit(0)
            while True:
                try:
                    res = kq.control(None, 1)
                except InterruptedError:
                    continue
                if res:
                    os._exit(0)
        except OSError:
            if os.getppid() != expected_ppid:
                os._exit(0)

    # Fallback (e.g. restricted container seccomp blocking pidfd_open): lightweight ppid check.
    while True:
        if os.getppid() != expected_ppid:
            os._exit(0)
        time.sleep(0.2)


def start_parent_watchdog(expected_ppid: int | None = None) -> None:
    """
    Start a daemon watchdog thread inside a worker subprocess that immediately `os._exit(0)`s if the parent process
    dies, even while the worker is busy preloading or compiling.
    """

    if expected_ppid is None:
        raw = os.environ.get(WORKER_PPID_ENV_VAR, '')
        if raw.isdigit():
            expected_ppid = int(raw)
        else:
            expected_ppid = os.getppid()
    if expected_ppid <= 1:
        return
    if os.getppid() != expected_ppid:
        os._exit(0)
    _thread.start_new_thread(_parent_watchdog_loop, (expected_ppid,))


def run_subproc_worker(
        handler: ta.Callable[[ta.Any], ta.Any],
        *,
        init: ta.Callable[[], ta.Any] | None = None,
        cleanup: ta.Callable[[ta.Any], None] | None = None,
        recursion_limit: int = 100_000,
) -> None:
    """
    Standard entrypoint harness for a PAAL worker subprocess.

    - Unblocks inherited thread signal masks and ignores `SIGINT` (parent Ctrl-C never corrupts/kills the worker).
    - Starts the zero-poll parent-death watchdog BEFORE running `init()` (covering slow preloads).
    - Redirects `sys.stdout` to `sys.stderr` so stray prints never corrupt the binary reply pipe.
    - Exits quietly (zero stderr tracebacks) on `EOFError` or `BrokenPipeError`/`OSError`.
    """

    if recursion_limit > sys.getrecursionlimit():
        sys.setrecursionlimit(recursion_limit)
    if hasattr(_signal, 'pthread_sigmask'):
        _signal.pthread_sigmask(_signal.SIG_SETMASK, ())
    try:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
    except (OSError, ValueError):
        pass

    start_parent_watchdog()

    in_f = sys.stdin.buffer
    out_f = sys.stdout.buffer
    sys.stdout = sys.stderr

    state: ta.Any = None
    if init is not None:
        state = init()

    try:
        while True:
            try:
                req = read_framed_message(in_f)
            except (EOFError, BrokenPipeError, ConnectionResetError, OSError):
                break
            reply = handler(req)
            try:
                write_framed_message(out_f, reply)
            except (BrokenPipeError, ConnectionResetError, OSError):
                break
    finally:
        if cleanup is not None:
            try:
                cleanup(state)
            except Exception:  # noqa: BLE001, S110
                pass


##
# Hardened parent-side subprocess RPC client


def _close_fd_quiet(fd: int | None) -> None:
    if fd is None or fd < 0:
        return
    try:
        os.close(fd)
    except OSError:
        pass


def _detach_popen_in_child(proc: subprocess.Popen[bytes]) -> None:
    for stream in (proc.stdin, proc.stdout, proc.stderr):
        if stream is not None:
            try:
                stream.close()
            except OSError:
                pass
    proc._child_created = False  # type: ignore[attr-defined]  # noqa: SLF001
    proc.returncode = 0


def _terminate_popen(proc: subprocess.Popen[bytes], *, owner_pid: int, wait_timeout: float) -> None:
    if os.getpid() != owner_pid:
        _detach_popen_in_child(proc)
        return
    if proc.stdin is not None:
        try:
            proc.stdin.close()
        except OSError:
            pass
    try:
        if proc.poll() is None:
            try:
                proc.wait(timeout=wait_timeout)
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                except OSError:
                    pass
                try:
                    proc.wait(timeout=max(wait_timeout, 2.0))
                except subprocess.TimeoutExpired:
                    pass
    finally:
        if proc.stdout is not None:
            try:
                proc.stdout.close()
            except OSError:
                pass


def _finalize_subproc_state(state: list[ta.Any]) -> None:
    # state = [proc, owner_pid, abort_r, abort_w]
    proc: subprocess.Popen[bytes] | None = state[0]
    owner_pid: int = state[1]
    abort_r: int | None = state[2]
    abort_w: int | None = state[3]
    state[0] = None
    state[2] = None
    state[3] = None
    _close_fd_quiet(abort_r)
    _close_fd_quiet(abort_w)
    if proc is not None:
        _terminate_popen(proc, owner_pid=owner_pid, wait_timeout=1.0)


def _drain_fd_nonblocking(fd: int | None) -> None:
    if fd is None or fd < 0:
        return
    while True:
        try:
            chunk = os.read(fd, 64)
            if not chunk:
                return
        except BlockingIOError:
            return
        except OSError:
            return


class SubprocWorkerClient:
    """
    Hardened persistent subprocess RPC client implementing `RpcWorker`.

    - Spawns worker in its own session (`start_new_session=True`) with `PAAL_CONFIG=false` and `PAAL_WORKER_PPID`.
    - Uses raw non-blocking FDs (`bufsize=0`) + `select.poll()` with an internal self-pipe so `abort()` unblocks an
      in-flight RPC in microseconds (used by `before_fork` and `shutdown()`).
    - Guarantees child processes after `os.fork()` only close inherited FDs and NEVER signal/wait on parent PIDs.
    """

    def __init__(
            self,
            *,
            module: str | None = None,
            args: ta.Sequence[str] = (),
            cmd: ta.Sequence[str] | None = None,
            env_overrides: ta.Mapping[str, str] | None = None,
            timeout: float | None = DEFAULT_REQUEST_TIMEOUT_S,
            run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
            stderr: ta.Any = None,
            register: bool = True,
    ) -> None:
        super().__init__()

        if (module is None) == (cmd is None):
            raise ValueError('specify exactly one of `module` or `cmd`')
        self._module = module
        self._args = tuple(args)
        self._cmd = tuple(cmd) if cmd is not None else None
        self._env_overrides = dict(env_overrides) if env_overrides else None
        self._timeout = timeout
        self._run_clean = run_clean
        self._stderr = stderr

        self._lock = threading.Lock()
        self._closed = False
        self._in_flight = False
        self._aborted = False
        # Shared mutable box for `weakref.finalize` without retaining `self`.
        self._state: list[ta.Any] = [None, os.getpid(), None, None]
        self._finalizer = weakref.finalize(self, _finalize_subproc_state, self._state)

        self.starts = 0
        # Warm CPython `_pickle`'s one-shot static kwarg tuple on this clean thread so `paal-scratch` never initializes
        # it inside an ephemeral scratch segment on first `call()`.
        pickle.dumps(None, protocol=pickle.HIGHEST_PROTOCOL)

        if register:
            from .fork import register_subproc_client  # noqa: PLC0415

            register_subproc_client(self)

    @property
    def pid(self) -> int | None:
        proc: subprocess.Popen[bytes] | None = self._state[0]
        return proc.pid if proc is not None else None

    @property
    def _proc(self) -> subprocess.Popen[bytes] | None:
        return self._state[0]

    @property
    def in_flight(self) -> bool:
        return self._in_flight

    @property
    def alive(self) -> bool:
        proc: subprocess.Popen[bytes] | None = self._state[0]
        if proc is None:
            return False
        if proc.poll() is not None:
            self.reap_if_dead()
            return False
        return True

    def _ensure_abort_pipe_locked(self) -> tuple[int, int]:
        r_fd: int | None = self._state[2]
        w_fd: int | None = self._state[3]
        if r_fd is not None and w_fd is not None:
            return r_fd, w_fd
        r_fd, w_fd = os.pipe()
        os.set_blocking(r_fd, False)
        os.set_blocking(w_fd, False)
        self._state[2] = r_fd
        self._state[3] = w_fd
        return r_fd, w_fd

    def _build_env(self) -> dict[str, str]:
        env = dict(os.environ)
        env[CONFIG_ENV_VAR] = 'false'
        env[WORKER_PPID_ENV_VAR] = str(os.getpid())
        pypath = os.pathsep.join(p for p in sys.path if p)
        if env.get('PYTHONPATH'):
            pypath = f'{pypath}{os.pathsep}{env["PYTHONPATH"]}' if pypath else env['PYTHONPATH']
        if pypath:
            env['PYTHONPATH'] = pypath
        if self._env_overrides:
            env.update(self._env_overrides)
        return env

    def _build_cmd(self) -> list[str]:
        if self._cmd is not None:
            return list(self._cmd)
        if self._module is None:
            raise ValueError('worker module not configured')
        return [sys.executable, '-m', self._module, *self._args]

    def _start_proc(self) -> subprocess.Popen[bytes]:
        self.starts += 1
        proc = subprocess.Popen(  # noqa: S603
            self._build_cmd(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self._stderr,
            bufsize=0,
            env=self._build_env(),
            start_new_session=True,
        )
        if proc.stdin is None or proc.stdout is None:
            raise WorkerCrashedError('subprocess worker missing stdin/stdout pipes')
        os.set_blocking(proc.stdin.fileno(), False)
        os.set_blocking(proc.stdout.fileno(), False)
        return proc

    def _is_closed(self) -> bool:
        return self._closed

    def ensure_started(self) -> None:
        """Start (or replace a dead) worker subprocess on the current (clean) thread before scratch dispatch."""

        with self._lock:
            if self._is_closed():
                raise WorkerClosedError('subprocess worker client is closed')
            proc: subprocess.Popen[bytes] | None = self._state[0]
            if proc is not None and proc.poll() is None:
                return
            dead = proc
            self._state[0] = None
            owner_pid: int = self._state[1]
            self._ensure_abort_pipe_locked()

        if dead is not None:
            _terminate_popen(dead, owner_pid=owner_pid, wait_timeout=0.2)

        new_proc = self._start_proc()
        with self._lock:
            if self._is_closed():
                self._state[0] = None
            else:
                self._state[0] = new_proc
                self._state[1] = os.getpid()
                return

        _terminate_popen(new_proc, owner_pid=os.getpid(), wait_timeout=0.2)
        raise WorkerClosedError('subprocess worker client is closed')

    def _wait_io(
            self,
            fd: int,
            *,
            for_write: bool,
            abort_r: int,
            deadline: float | None,
    ) -> None:
        while True:
            if self._aborted:
                raise WorkerAbortedError('subprocess worker RPC aborted')
            if is_compile_cancelled():
                raise CompileCancelled('compile cancelled while waiting on subprocess worker')

            timeout_s: float | None = None
            if deadline is not None:
                timeout_s = deadline - time.monotonic()
                if timeout_s <= 0.0:
                    raise WorkerTimeoutError('subprocess worker RPC timed out')

            if hasattr(select, 'poll'):
                poller = select.poll()
                poller.register(fd, _POLL_OUT_FLAGS if for_write else _POLL_IN_FLAGS)
                poller.register(abort_r, _POLL_IN_FLAGS)
                timeout_ms = -1 if timeout_s is None else max(1, int(timeout_s * 1000.0))
                try:
                    events = poller.poll(timeout_ms)
                except InterruptedError:
                    continue
                if not events:
                    if deadline is not None and time.monotonic() >= deadline:
                        raise WorkerTimeoutError('subprocess worker RPC timed out')
                    continue
                for ev_fd, _ev_mask in events:
                    if ev_fd == abort_r:
                        if is_compile_cancelled():
                            raise CompileCancelled('compile cancelled while waiting on subprocess worker')
                        raise WorkerAbortedError('subprocess worker RPC aborted')
                return

            rlist = [abort_r] if for_write else [fd, abort_r]
            wlist = [fd] if for_write else []
            try:
                r_ready, w_ready, _ = select.select(rlist, wlist, [], timeout_s)
            except InterruptedError:
                continue
            if abort_r in r_ready:
                if is_compile_cancelled():
                    raise CompileCancelled('compile cancelled while waiting on subprocess worker')
                raise WorkerAbortedError('subprocess worker RPC aborted')
            if (for_write and fd in w_ready) or (not for_write and fd in r_ready):
                return
            if deadline is not None and time.monotonic() >= deadline:
                raise WorkerTimeoutError('subprocess worker RPC timed out')

    def _write_all(self, fd: int, data: bytes, abort_r: int, deadline: float | None) -> None:
        view = memoryview(data)
        total = len(view)
        sent = 0
        while sent < total:
            if self._aborted:
                raise WorkerAbortedError('subprocess worker RPC aborted')
            try:
                n = os.write(fd, view[sent:])
            except BlockingIOError:
                self._wait_io(fd, for_write=True, abort_r=abort_r, deadline=deadline)
                continue
            except InterruptedError:
                continue
            except OSError as e:
                if e.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                    self._wait_io(fd, for_write=True, abort_r=abort_r, deadline=deadline)
                    continue
                raise WorkerCrashedError(f'worker write failed: {e}') from e
            if n <= 0:
                raise WorkerCrashedError('worker stdin closed during write')
            sent += n

    def _read_exact(self, fd: int, nbytes: int, abort_r: int, deadline: float | None) -> bytes:
        if nbytes == 0:
            return b''
        buf = bytearray(nbytes)
        view = memoryview(buf)
        got = 0
        while got < nbytes:
            if self._aborted:
                raise WorkerAbortedError('subprocess worker RPC aborted')
            try:
                chunk = os.read(fd, nbytes - got)
            except BlockingIOError:
                self._wait_io(fd, for_write=False, abort_r=abort_r, deadline=deadline)
                continue
            except InterruptedError:
                continue
            except OSError as e:
                if e.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                    self._wait_io(fd, for_write=False, abort_r=abort_r, deadline=deadline)
                    continue
                raise WorkerCrashedError(f'worker read failed: {e}') from e
            if not chunk:
                raise WorkerCrashedError('worker pipe closed')
            clen = len(chunk)
            view[got:got + clen] = chunk
            got += clen
        return bytes(buf)

    def _drop_proc(self, *, wait_timeout: float) -> None:
        with self._lock:
            proc: subprocess.Popen[bytes] | None = self._state[0]
            self._state[0] = None
            owner_pid: int = self._state[1]
        if proc is not None:
            _terminate_popen(proc, owner_pid=owner_pid, wait_timeout=wait_timeout)

    def call(self, req: ta.Any, *, timeout: float | None = None) -> ta.Any:
        """Send `req` to the worker subprocess and return the pickled response."""

        if is_compile_cancelled():
            raise CompileCancelled('compile cancelled before subprocess worker RPC')

        eff_timeout = self._timeout if timeout is None else timeout
        deadline = (time.monotonic() + eff_timeout) if eff_timeout is not None else None

        proc: subprocess.Popen[bytes] | None = self._state[0]
        if proc is None or proc.poll() is not None:
            if self._run_clean is not None:
                self._run_clean(self.ensure_started)
            else:
                self.ensure_started()

        if is_compile_cancelled():
            raise CompileCancelled('compile cancelled after starting subprocess worker')

        with self._lock:
            if self._is_closed():
                raise WorkerClosedError('subprocess worker client is closed')
            proc = self._state[0]
            if proc is None or proc.stdin is None or proc.stdout is None:
                raise WorkerCrashedError('subprocess worker failed to start')
            abort_r, _ = self._ensure_abort_pipe_locked()
            _drain_fd_nonblocking(abort_r)
            self._aborted = False
            self._in_flight = True
            stdin_fd = proc.stdin.fileno()
            stdout_fd = proc.stdout.fileno()

        try:
            payload = pickle.dumps(req, protocol=pickle.HIGHEST_PROTOCOL)
            self._write_all(stdin_fd, _HDR.pack(len(payload)) + payload, abort_r, deadline)
            hdr = self._read_exact(stdout_fd, _HDR.size, abort_r, deadline)
            (n,) = _HDR.unpack(hdr)
            raw = self._read_exact(stdout_fd, n, abort_r, deadline)
            return pickle.loads(raw)  # noqa: S301  (our own subprocess, our own private pipe)
        except CompileCancelled:
            self._drop_proc(wait_timeout=0.1)
            raise
        except WorkerAbortedError:
            self._drop_proc(wait_timeout=0.1)
            if is_compile_cancelled():
                raise CompileCancelled('compile cancelled during subprocess worker RPC') from None
            raise
        except WorkerTimeoutError:
            self._drop_proc(wait_timeout=0.2)
            raise
        except (WorkerCrashedError, EOFError, OSError, pickle.PickleError) as e:
            self._drop_proc(wait_timeout=0.5)
            if is_compile_cancelled():
                raise CompileCancelled('compile cancelled on broken subprocess worker pipe') from None
            if isinstance(e, WorkerCrashedError):
                raise
            raise WorkerCrashedError(str(e)) from e
        finally:
            close_abort: tuple[int | None, int | None] = (None, None)
            close_proc: subprocess.Popen[bytes] | None = None
            close_owner_pid = 0
            with self._lock:
                self._in_flight = False
                self._aborted = False
                if self._is_closed():
                    close_proc = self._state[0]
                    close_owner_pid = self._state[1]
                    close_abort = (self._state[2], self._state[3])
                    self._state[0] = None
                    self._state[2] = None
                    self._state[3] = None
                else:
                    _drain_fd_nonblocking(self._state[2])
            _close_fd_quiet(close_abort[0])
            _close_fd_quiet(close_abort[1])
            if close_proc is not None:
                _terminate_popen(close_proc, owner_pid=close_owner_pid, wait_timeout=0.5)

    def abort(self) -> None:
        """Immediately wake any thread blocked in `call()` so it kills the wedged RPC and unblocks."""

        with self._lock:
            self._aborted = True
            w_fd: int | None = self._state[3]
        if w_fd is not None:
            try:
                os.write(w_fd, b'\x01')
            except OSError:
                pass

    def abort_if_active(self) -> None:
        """Abort ONLY if an RPC is currently in flight (leaves idle warm workers untouched)."""

        with self._lock:
            if not self._in_flight:
                return
            self._aborted = True
            w_fd: int | None = self._state[3]
        if w_fd is not None:
            try:
                os.write(w_fd, b'\x01')
            except OSError:
                pass

    def reap_if_dead(self) -> bool:
        """Reap and clean up a dead subprocess immediately so no zombie lingers."""

        with self._lock:
            proc: subprocess.Popen[bytes] | None = self._state[0]
            if proc is None or proc.poll() is None:
                return False
            self._state[0] = None
            owner_pid: int = self._state[1]
        _terminate_popen(proc, owner_pid=owner_pid, wait_timeout=0.1)
        return True

    def reset(self, *, wait_timeout: float = 1.0) -> None:
        """Stop the current worker subprocess while leaving this client reusable for subsequent calls."""

        self._drop_proc(wait_timeout=wait_timeout)

    def close(self, *, wait_timeout: float = 2.0) -> None:
        with self._lock:
            self._closed = True
            self._aborted = True
            in_flight = self._in_flight
            proc: subprocess.Popen[bytes] | None = None
            owner_pid: int = self._state[1]
            abort_r: int | None = None
            abort_w: int | None = self._state[3]
            if not in_flight:
                proc = self._state[0]
                self._state[0] = None
                abort_r = self._state[2]
                self._state[2] = None
                self._state[3] = None
        if abort_w is not None:
            try:
                os.write(abort_w, b'\x01')
            except OSError:
                pass
        if not in_flight:
            _close_fd_quiet(abort_r)
            _close_fd_quiet(abort_w)
            if proc is not None:
                _terminate_popen(proc, owner_pid=owner_pid, wait_timeout=wait_timeout)

    def after_fork_child(self) -> None:
        """
        Detach from parent's subprocess worker in a forked child: close inherited pipe FDs without sending signals or
        calling `waitpid()` on parent's worker PID, and reset internal lock/state cleanly.
        """

        self._lock = threading.Lock()
        proc: subprocess.Popen[bytes] | None = self._state[0]
        abort_r: int | None = self._state[2]
        abort_w: int | None = self._state[3]
        self._state[0] = None
        self._state[1] = os.getpid()
        self._state[2] = None
        self._state[3] = None
        self._in_flight = False
        self._aborted = False
        _close_fd_quiet(abort_r)
        _close_fd_quiet(abort_w)
        if proc is not None:
            _detach_popen_in_child(proc)
