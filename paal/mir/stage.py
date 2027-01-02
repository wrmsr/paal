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

The stage in use is passed explicitly (`stage=` to `mir.backend.assemble`): `None` runs in-process, which every test
runs; a compile worker slot with a subprocess worker passes its `WorkerStage` (or `RelocPoolStage`). A worker that
dies answers with its exception once, is closed, and the next request starts a fresh one; a request the worker cannot
serve falls back to the in-process stage, so a compile never fails for want of a worker.
"""
import io
import subprocess
import typing as ta

from ..utils import dataclasses as dc
from ..workers.base import CompileCancelled
from ..workers.base import WorkerError
from ..workers.base import is_compile_cancelled
from ..workers.subproc import SubprocWorkerClient
from ..workers.subproc import read_framed_message as read_message
from ..workers.subproc import write_framed_message as write_message


if ta.TYPE_CHECKING:
    from ..asm.modules import Module
    from ..qbe.frontend import il as _qbe_il
    from .backend import InsMemos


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
        ins_memos: InsMemos | None = None,
        vectorize: bool = False,
        vectorize_fast_math: bool = False,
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
            records_to_asm(
                records,
                arch,
                comments=comments,
                fast=fast,
                cpu_caps=cpu_caps,
                stackmaps_out=smaps,
                ins_memos=ins_memos,
                vectorize=vectorize,
                vectorize_fast_math=vectorize_fast_math,
            ),
            arch,
            want_asm=True,
        )
        packed = {sid: tuple((l.kind, l.val, l.cls) for l in locs) for sid, locs in smaps.items()} if smaps else None
        return StageResult(res.data, res.asm, packed)

    data = records_to_code(
        records,
        arch,
        fast=fast,
        cpu_caps=cpu_caps,
        stackmaps_out=smaps,
        ins_memos=ins_memos,
        vectorize=vectorize,
        vectorize_fast_math=vectorize_fast_math,
    )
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
        vectorize: bool = False,
        vectorize_fast_math: bool = False,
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
        vectorize: bool = False,
        vectorize_fast_math: bool = False,
    ) -> StageResult:
        return run_stage_in_process(
            records,
            arch,
            comments=comments,
            want_asm=want_asm,
            fast=fast,
            cpu_caps=cpu_caps,
            vectorize=vectorize,
            vectorize_fast_math=vectorize_fast_math,
        )

    def close(self) -> None:
        pass


class _StageSubprocClient(SubprocWorkerClient):
    """`SubprocWorkerClient` subclass delegating process spawn to `WorkerStage._start` for observability hooks."""

    def __init__(self, stage: WorkerStage, *, run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None) -> None:
        worker_mod = f'{__name__.rpartition(".")[0]}.worker'
        super().__init__(
            module=worker_mod,
            run_clean=run_clean,
            stderr=None,
            register=True,
        )
        self._stage = stage

    def _start_proc(self) -> subprocess.Popen[bytes]:
        return self._stage._start()  # noqa: SLF001


class WorkerStage:
    """The backend compile stage in a hardened subprocess of this interpreter, started lazily on first use."""

    def __init__(
            self,
            *,
            run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
    ) -> None:
        self._run_clean = run_clean
        self._client = _StageSubprocClient(self, run_clean=run_clean)
        self.fallbacks = 0       # requests served in-process after a worker failure

    @property
    def starts(self) -> int:
        return self._client.starts

    @property
    def _proc(self) -> subprocess.Popen[bytes] | None:
        return self._client._proc  # noqa: SLF001

    def _start(self) -> subprocess.Popen[bytes]:
        # the same interpreter, with this process's import path, so the worker finds the same paal
        return SubprocWorkerClient._start_proc(self._client)  # noqa: SLF001

    def ensure_started(self) -> None:
        """Start (or replace a dead) worker subprocess on the current (clean) thread before scratch dispatch."""

        self._client.ensure_started()

    def run(
        self,
        records: ta.Sequence[_qbe_il.Record],
        arch: str,
        *,
        comments: bool,
        want_asm: bool,
        fast: bool = False,
        cpu_caps: int | None = None,
        vectorize: bool = False,
        vectorize_fast_math: bool = False,
    ) -> StageResult:
        try:
            reply = self._client.call(
                (records, arch, comments, want_asm, fast, cpu_caps, vectorize, vectorize_fast_math),
            )
        except CompileCancelled:
            raise
        except WorkerError:
            if is_compile_cancelled():
                raise CompileCancelled('stage worker cancelled during compile') from None
            # the worker is gone or the pipe is broken: this compile in-process, a fresh worker for the next
            self.fallbacks += 1
            self._client.reset()
            return run_stage_in_process(
                records,
                arch,
                comments=comments,
                want_asm=want_asm,
                fast=fast,
                cpu_caps=cpu_caps,
                vectorize=vectorize,
                vectorize_fast_math=vectorize_fast_math,
            )
        if not isinstance(reply, tuple) or not reply or reply[0] not in ('ok', 'error'):
            self.fallbacks += 1
            self._client.reset()
            return run_stage_in_process(
                records,
                arch,
                comments=comments,
                want_asm=want_asm,
                fast=fast,
                cpu_caps=cpu_caps,
                vectorize=vectorize,
                vectorize_fast_math=vectorize_fast_math,
            )
        if reply[0] == 'error':
            # the stage itself refused this IL (the same error the in-process stage would raise): raise it here, in the
            # compile thread, as the in-process stage would - the worker lives on
            raise RuntimeError(f'stage (worker): {reply[1]}')
        return StageResult(reply[1], reply[2], reply[3] if len(reply) > 3 else None)

    def abort(self) -> None:
        self._client.abort_if_active()

    def close(self) -> None:
        self._client.close()

    @property
    def restarts(self) -> int:
        """Workers started after the first: one found dead, or one lost mid-request and replaced."""

        return max(0, self.starts - 1)

    @property
    def alive(self) -> bool:
        return self._client.alive


def handle_worker_request(
        req: object,
        *,
        ins_memos: InsMemos | None = None,
) -> tuple[ta.Any, ...]:
    """Process one MIR backend worker request tuple and return the reply tuple."""

    req_t = ta.cast('tuple[ta.Any, ...]', req)
    records = ta.cast('ta.Sequence[_qbe_il.Record]', req_t[0])
    arch = ta.cast(str, req_t[1])
    comments = bool(req_t[2])
    want_asm = bool(req_t[3])
    fast = bool(req_t[4])
    cpu_caps = ta.cast('int | None', req_t[5])
    vectorize = bool(req_t[6]) if len(req_t) >= 7 else False
    vectorize_fast_math = bool(req_t[7]) if len(req_t) >= 8 else False
    try:
        res = run_stage_in_process(
            records,
            arch,
            comments=comments,
            want_asm=want_asm,
            fast=fast,
            cpu_caps=cpu_caps,
            ins_memos=ins_memos,
            vectorize=vectorize,
            vectorize_fast_math=vectorize_fast_math,
        )
        return ('ok', res.data, res.asm, res.stackmaps) if res.stackmaps else ('ok', res.data, res.asm)
    except Exception as e:  # noqa: BLE001
        buf = io.StringIO()
        buf.write(f'{type(e).__name__}: {e}')
        return ('error', buf.getvalue())


def worker_main(inp: ta.BinaryIO, out: ta.BinaryIO) -> None:
    """The worker's loop: binary IL record requests in, machine-code replies out, until the pipe closes."""

    import sys  # noqa: PLC0415

    from .backend import InsMemoCache  # noqa: PLC0415

    sys.setrecursionlimit(max(100_000, sys.getrecursionlimit()))
    worker_memos = InsMemoCache()
    try:
        while True:
            try:
                req = read_message(inp)
            except (EOFError, BrokenPipeError, ConnectionResetError, OSError):
                return
            reply = handle_worker_request(req, ins_memos=worker_memos)
            try:
                write_message(out, reply)
            except (BrokenPipeError, ConnectionResetError, OSError):
                return
    finally:
        worker_memos.clear()
