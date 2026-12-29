"""
The backend compile stage - QBE IL records in, machine code out - as a pluggable step (docs/54).

qbe is a transliteration of qbe with qbe's module-global state, so one process runs one compile at a time through it;
to run several compiles at once the runtime gives each of its compile threads a *worker*: a subprocess running the
same stage (`paal.mir.worker`), fed binary QBE IL records over a pipe and answering with the machine-code bytes.
Nothing in qbe or asm changes; the records they exchange are exactly what the in-process stage consumes, and
`test_compile_workers` holds the two byte-identical.

Neither IL text nor asm text is needed to compile, and neither the in-process path nor the worker path writes IL text.
Either way qbe assembles the code itself with asm (its asm emitters, docs/57) unless asm text is wanted - for a dump,
or when asked for (`via_text`, the `asm_text` diagnostic) - when the compile goes through the asm text and asm's text
frontend instead. Every route gives the same code.

The stage in use is per thread (`set_stage`): the default is in-process, which every test runs; a compile thread with
a worker sets it for itself. A worker that dies answers with its exception once, is closed, and the next request starts
a fresh one; a request the worker cannot serve falls back to the in-process stage, so a compile never fails for want
of a worker.
"""
import io
import os
import pickle
import struct
import subprocess
import sys
import threading
import typing as ta

from ..config import CONFIG_ENV_VAR
from ..utils import dataclasses as dc


if ta.TYPE_CHECKING:
    from ..asm.modules import Module
    from ..qbe import il as _qbe_il


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(default_repr_fn='short')
class StageResult:
    data: bytes          # the .text bytes, no relocations
    asm: str | None      # the assembly text, when asked for (diagnostics)
    stackmaps: dict[int, tuple[tuple[int, int, int], ...]] | None = None


def module_code(module: Module) -> bytes:
    """A compile's machine code: its module's one .text, which must be self-contained (no relocations)."""

    from ..asm.sections import SectionKind  # noqa: PLC0415

    text = module.section(SectionKind.TEXT)
    if text.relocations:
        raise RuntimeError(f'jitted code unexpectedly has relocations: {list(text.relocations)!r}')
    return text.data


def assemble_asm(asm: str, arch: str, *, want_asm: bool) -> StageResult:
    """qbe's asm text through asm's text frontend: shared with the in-process records path (docs/56)."""

    # (imported here: the worker process imports this module too, backend imports stage, and the normal direct JIT
    # path does not need asm's text parser)
    from ..asm.text.parsing import assemble_text  # noqa: PLC0415
    from .backend import _asm_arch  # noqa: PLC0415

    return StageResult(module_code(assemble_text(asm, _asm_arch(arch))), asm if want_asm else None)


def run_stage_in_process(
        records: ta.Sequence[_qbe_il.Record],
        arch: str,
        *,
        comments: bool,
        want_asm: bool,
        fast: bool = False,
        cpu_caps: int | None = None,
) -> StageResult:
    """
    QBE IL records in, machine code out. With `want_asm` the compile goes through the asm text, which comes back with
    the code; without it, qbe assembles the code itself with asm (its asm emitters, docs/57) and there is no asm text.
    """

    from .backend import records_to_asm  # noqa: PLC0415
    from .backend import records_to_code  # noqa: PLC0415

    smaps: dict[int, ta.Any] = {}
    if want_asm:
        res = assemble_asm(
            records_to_asm(records, arch, comments=comments, fast=fast, cpu_caps=cpu_caps, stackmaps_out=smaps),
            arch,
            want_asm=True,
        )
        packed = {sid: tuple((l.kind, l.val, l.cls) for l in locs) for sid, locs in smaps.items()} if smaps else None
        return StageResult(res.data, res.asm, packed)
    data = records_to_code(records, arch, fast=fast, cpu_caps=cpu_caps, stackmaps_out=smaps)
    packed = {sid: tuple((l.kind, l.val, l.cls) for l in locs) for sid, locs in smaps.items()} if smaps else None
    return StageResult(data, None, packed)


class Stage(ta.Protocol):
    def run(
        self,
        records: ta.Sequence[_qbe_il.Record],
        arch: str,
        *,
        comments: bool,
        want_asm: bool,
        fast: bool = False,
        cpu_caps: int | None = None,
    ) -> StageResult: ...

    def close(self) -> None: ...


class InProcessStage:
    def run(
        self,
        records: ta.Sequence[_qbe_il.Record],
        arch: str,
        *,
        comments: bool,
        want_asm: bool,
        fast: bool = False,
        cpu_caps: int | None = None,
    ) -> StageResult:
        return run_stage_in_process(
            records, arch, comments=comments, want_asm=want_asm, fast=fast, cpu_caps=cpu_caps,
        )

    def close(self) -> None:
        pass


# The wire: a 4-byte length then a pickle, both ways. A request is (records, arch, comments, want_asm, fast, cpu_caps);
# a reply is ('ok', data, asm[, stackmaps]) or ('error', repr).
_HDR = struct.Struct('<I')


def write_message(f: ta.BinaryIO, obj: object) -> None:
    payload = pickle.dumps(obj, protocol=pickle.HIGHEST_PROTOCOL)
    f.write(_HDR.pack(len(payload)))
    f.write(payload)
    f.flush()


def read_message(f: ta.BinaryIO) -> object:
    hdr = f.read(_HDR.size)
    if len(hdr) != _HDR.size:
        raise EOFError('stage pipe closed')
    (n,) = _HDR.unpack(hdr)
    payload = f.read(n)
    if len(payload) != n:
        raise EOFError('stage pipe closed mid-message')
    return pickle.loads(payload)  # noqa: S301  (our own subprocess, our own pipe)


class WorkerStage:
    """The backend compile stage in a subprocess of this interpreter, started lazily on first use."""

    def __init__(
            self,
            *,
            run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
    ) -> None:
        self._proc: subprocess.Popen | None = None
        self._run_clean = run_clean
        self.starts = 0          # worker processes started (observability, tests)
        self.fallbacks = 0       # requests served in-process after a worker failure
        # Warm CPython `_pickle`'s one-shot static kwarg tuple on this clean thread so `paal-scratch` never initializes
        # it inside an ephemeral scratch segment on first `write_message()`.
        pickle.dumps(None, protocol=pickle.HIGHEST_PROTOCOL)

    def _start(self) -> subprocess.Popen:
        # the same interpreter, with this process's import path, so the worker finds the same paal
        env = dict(os.environ)
        env[CONFIG_ENV_VAR] = 'false'
        env['PYTHONPATH'] = os.pathsep.join(p for p in sys.path if p) + (
            os.pathsep + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
        self.starts += 1
        worker_mod = f'{__name__.rpartition(".")[0]}.worker'
        return subprocess.Popen(  # noqa: S603
            [sys.executable, '-m', worker_mod],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=None,  # the worker's stderr is ours: qbe's own diagnostics, if any, land where they always did
            env=env,
        )

    def ensure_started(self) -> None:
        """Start (or replace a dead) worker subprocess on the current (clean) thread before scratch dispatch."""

        if self._proc is None or self._proc.poll() is not None:
            self._proc = self._start()

    def run(
        self,
        records: ta.Sequence[_qbe_il.Record],
        arch: str,
        *,
        comments: bool,
        want_asm: bool,
        fast: bool = False,
        cpu_caps: int | None = None,
    ) -> StageResult:
        try:
            if self._proc is None or self._proc.poll() is not None:
                if self._run_clean is not None:
                    self._run_clean(self.ensure_started)
                else:
                    self.ensure_started()
            proc = self._proc
            if proc is None:
                raise OSError('stage worker failed to start')
            write_message(ta.cast(ta.BinaryIO, proc.stdin), (records, arch, comments, want_asm, fast, cpu_caps))
            reply = read_message(ta.cast(ta.BinaryIO, proc.stdout))
        except (OSError, EOFError, pickle.PickleError):
            # the worker is gone or the pipe is broken: this compile in-process, a fresh worker for the next
            self.fallbacks += 1
            self.close()
            return run_stage_in_process(
                records, arch, comments=comments, want_asm=want_asm, fast=fast, cpu_caps=cpu_caps,
            )
        if not isinstance(reply, tuple) or not reply or reply[0] not in ('ok', 'error'):
            self.fallbacks += 1
            self.close()
            return run_stage_in_process(
                records, arch, comments=comments, want_asm=want_asm, fast=fast, cpu_caps=cpu_caps,
            )
        if reply[0] == 'error':
            # the stage itself refused this IL (the same error the in-process stage would raise): raise it here, in the
            # compile thread, as the in-process stage would - the worker lives on
            raise RuntimeError(f'stage (worker): {reply[1]}')
        return StageResult(reply[1], reply[2], reply[3] if len(reply) > 3 else None)

    def close(self) -> None:
        proc, self._proc = self._proc, None
        if proc is None:
            return
        try:
            if proc.stdin is not None:
                proc.stdin.close()
            proc.wait(timeout=5)
        except Exception:  # noqa: BLE001
            proc.kill()
            proc.wait(timeout=5)

    @property
    def restarts(self) -> int:
        """Workers started after the first: one found dead, or one lost mid-request and replaced."""

        return max(0, self.starts - 1)

    @property
    def alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None


_tls = threading.local()


def set_stage(stage: Stage | None) -> None:
    """The backend stage this thread's compiles use (None: in-process)."""

    _tls.stage = stage


def current_stage() -> Stage | None:
    return getattr(_tls, 'stage', None)


def worker_main(inp: ta.BinaryIO, out: ta.BinaryIO) -> None:
    """The worker's loop: binary IL record requests in, machine-code replies out, until the pipe closes."""

    sys.setrecursionlimit(max(100_000, sys.getrecursionlimit()))
    while True:
        try:
            req = read_message(inp)
        except EOFError:
            return
        records, arch, comments, want_asm, fast, cpu_caps = ta.cast(
            'tuple[ta.Sequence[_qbe_il.Record], str, bool, bool, bool, int | None]',
            req,
        )
        try:
            res = run_stage_in_process(
                records, arch, comments=comments, want_asm=want_asm, fast=fast, cpu_caps=cpu_caps,
            )
            reply: tuple = ('ok', res.data, res.asm, res.stackmaps) if res.stackmaps else ('ok', res.data, res.asm)
        except Exception as e:  # noqa: BLE001
            buf = io.StringIO()
            buf.write(f'{type(e).__name__}: {e}')
            reply = ('error', buf.getvalue())
        write_message(out, reply)
