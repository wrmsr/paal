"""
Isolated per-thread relocatable QBE+ASM subprocess worker (`python -m paal.hir.vault.worker`).

Mirrors `paal.mir.textstage.WorkerTextStage`, keeping zero edits to `paal/`:
- Offloads relocatable QBE+ASM compilation (`il_text -> (text_bytes, pt_offset, arm64_relocs)`) to a persistent
  per-compile-thread subprocess over a binary pipe so cold-miss training parallelizes across CPU cores cleanly with
  zero free-threaded refcount/allocator contention.
- Optional self-acceleration: when given `preload_cache_dir`, the worker subprocess preloads cached native code for
  `paal.qbe` and `paal.asm` from disk at startup (with `threshold=10**9`, zero background compiles), running QBE+ASM
  at full cached JIT speed inside the isolated worker!
"""
import _signal  # type: ignore[import-not-found]
import contextlib
import io
import os
import pickle
import struct
import subprocess
import sys
import threading
import typing as ta
import weakref

from ...config import CONFIG_ENV_VAR
from ...config import DebugConfig
from ...targets import CPU_CAP_ARM64_LSE
from .artifact import Arm64RelocSpec


if ta.TYPE_CHECKING:
    from ...asm.modules import Module
    from ...qbe import il as _qbe_il
    from ...qbe.lite.types import StackMapLoc


##


_PT_SYM = '__pt'
_HDR = struct.Struct('<I')


def _asm_arch(arch: str) -> ta.Any:
    from ...asm.arches import Arch  # noqa: PLC0415

    if arch == 'arm64':
        return Arch.ARM64
    if arch == 'amd64':
        return Arch.AMD64
    raise ValueError(f'unsupported_arch:{arch}')


def _make_qbe_target(arch: str, *, cpu_caps: int | None = None) -> ta.Any:
    if arch == 'amd64':
        from ...qbe.amd64 import targ as amd64_targ  # noqa: PLC0415

        return amd64_targ.t_amd64_sysv()

    if arch == 'arm64':
        from ...qbe.arm64 import targ as arm64_targ  # noqa: PLC0415

        if cpu_caps is not None:
            return arm64_targ.t_arm64(lse=bool(cpu_caps & CPU_CAP_ARM64_LSE))
        return arm64_targ.t_arm64()

    raise ValueError(f'unsupported_arch:{arch}')


def _write_msg(f: ta.BinaryIO, obj: object) -> None:
    payload = pickle.dumps(obj, protocol=pickle.HIGHEST_PROTOCOL)
    f.write(_HDR.pack(len(payload)))
    f.write(payload)
    f.flush()


def _read_msg(f: ta.BinaryIO) -> object:
    hdr = f.read(_HDR.size)
    if len(hdr) != _HDR.size:
        raise EOFError('reloc worker pipe closed')
    (n,) = _HDR.unpack(hdr)
    payload = f.read(n)
    if len(payload) != n:
        raise EOFError('reloc worker pipe closed mid-message')
    return pickle.loads(payload)  # noqa: S301  (our own subprocess, our own private pipe)


_SmapTuple = tuple[tuple[int, tuple[tuple[int, int, int], ...]], ...]


def _pack_stackmaps(smaps: ta.Mapping[int, tuple[ta.Any, ...]] | None) -> _SmapTuple:
    if not smaps:
        return ()
    return tuple((sid, tuple((loc.kind, loc.val, loc.cls) for loc in locs)) for sid, locs in smaps.items())


def _finish_reloc_module(
        mod: Module,
        fn_name: str,
        n_slots: int,
        arch: str,
        stackmaps: ta.Mapping[int, tuple[StackMapLoc, ...]] | None = None,
) -> tuple[bytes, int, tuple[tuple[int, int, int], ...], _SmapTuple]:
    from ...asm.bits import align_up  # noqa: PLC0415
    from ...asm.linking import Amd64Linker  # noqa: PLC0415
    from ...asm.linking import link_module  # noqa: PLC0415
    from ...asm.sections import SectionKind  # noqa: PLC0415

    sections = {s.kind: s for s in mod.sections}
    text_sec = sections.get(SectionKind.TEXT)
    if text_sec is None:
        raise ValueError('empty_text_section')
    fn_sym = mod.symbols.get(fn_name)
    if fn_sym is None or fn_sym.defn is None or getattr(fn_sym.defn, 'offset', -1) != 0:
        raise ValueError(f'nonzero_entry_offset:fn={fn_name}')

    smap_t = _pack_stackmaps(stackmaps)

    if n_slots == 0:
        if text_sec.relocations:
            raise ValueError(f'unexpected_relocations:count={len(text_sec.relocations)}')
        return bytes(text_sec.data), len(text_sec.data), (), smap_t

    if arch == 'amd64':
        linked = link_module(Amd64Linker(), mod, base=0)
        pt_off = linked.symbols[_PT_SYM]
        if linked.symbols[fn_name] != 0:
            raise ValueError('amd64_nonzero_entry_offset')
        return linked.data[:pt_off], pt_off, (), smap_t

    if arch == 'arm64':
        pt_off = align_up(len(text_sec.data), 8)
        relocs: list[tuple[int, int, int]] = []
        for r in text_sec.relocations:
            if r.target != _PT_SYM:
                raise ValueError(f'arm64_unexpected_reloc_target:{r.target!r}')
            relocs.append((r.offset, r.kind.value, r.addend))

        pad = bytes(pt_off - len(text_sec.data))
        return bytes(text_sec.data) + pad, pt_off, tuple(relocs), smap_t

    raise ValueError(f'unsupported_arch:{arch}')


def assemble_records_relocatable(
        records: ta.Sequence[_qbe_il.Record],
        fn_name: str,
        n_slots: int,
        arch: str,
        *,
        cpu_caps: int | None = None,
        ins_memos: dict[ta.Hashable, dict[ta.Hashable, bytes]] | None = None,
) -> tuple[bytes, int, tuple[tuple[int, int, int], ...], _SmapTuple]:
    """
    Build QBE IR directly from binary IL records + `.rodata` `$__pt`, compile through QBE+ASM, and return
    `(text_bytes, pt_offset, arm64_reloc_tuples, stackmap_tuples)` without text rendering or reparsing.
    """

    from ...qbe import driver as _qbe_driver  # noqa: PLC0415
    from ...qbe import util as _qbe_util  # noqa: PLC0415
    from ...qbe.asmemit import AsmOut  # noqa: PLC0415
    from ...qbe.asmemit import set_ins_memos  # noqa: PLC0415

    ctx = _qbe_util.Context()
    _qbe_util.set_target(ctx, _make_qbe_target(arch, cpu_caps=cpu_caps))
    ctx.options['ssa_input'] = True
    ctx.options['comments'] = False
    ctx.options['textonly'] = True
    ctx.options['trusted_ir'] = True
    if ins_memos is not None:
        set_ins_memos(ctx, ins_memos)
    out = AsmOut(_asm_arch(arch))
    _qbe_driver.Driver(ctx, None, asm=out).build(records, '<paal-cache>')
    mod = out.finish(ctx)
    return _finish_reloc_module(mod, fn_name, n_slots, arch, out.stackmaps.get(fn_name))


def assemble_il_text_relocatable(
        il_text: str,
        fn_name: str,
        n_slots: int,
        arch: str,
        *,
        cpu_caps: int | None = None,
        ins_memos: dict[ta.Hashable, dict[ta.Hashable, bytes]] | None = None,
) -> tuple[bytes, int, tuple[tuple[int, int, int], ...], _SmapTuple]:
    """
    Parse QBE IL text + `.rodata` `$__pt`, compile through QBE+ASM, and return
    `(text_bytes, pt_offset, arm64_reloc_tuples, stackmap_tuples)`.
    """

    from ...qbe import driver as _qbe_driver  # noqa: PLC0415
    from ...qbe import util as _qbe_util  # noqa: PLC0415
    from ...qbe.asmemit import AsmOut  # noqa: PLC0415
    from ...qbe.asmemit import set_ins_memos  # noqa: PLC0415

    ctx = _qbe_util.Context()
    _qbe_util.set_target(ctx, _make_qbe_target(arch, cpu_caps=cpu_caps))
    ctx.options['ssa_input'] = True
    ctx.options['comments'] = False
    ctx.options['textonly'] = True
    ctx.options['trusted_ir'] = True
    if ins_memos is not None:
        set_ins_memos(ctx, ins_memos)
    out = AsmOut(_asm_arch(arch))
    _qbe_driver.Driver(ctx, None, asm=out).parse(io.StringIO(il_text), '<paal-cache>')
    mod = out.finish(ctx)
    return _finish_reloc_module(mod, fn_name, n_slots, arch, out.stackmaps.get(fn_name))


class RelocWorkerClient:
    """Persistent subprocess client for one compile thread (mirroring `WorkerTextStage`)."""

    def __init__(
            self,
            *,
            preload_cache_dir: str | None = None,
            use_bundled: bool = False,
            bundled_dir: str | None = None,
            run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
    ) -> None:
        super().__init__()

        self._preload_cache_dir = preload_cache_dir
        self._use_bundled = bool(use_bundled)
        self._bundled_dir = bundled_dir
        self._run_clean = run_clean
        self._proc: subprocess.Popen[bytes] | None = None
        self.starts = 0
        self.calls = 0
        self.fallbacks = 0
        pickle.dumps(None, protocol=pickle.HIGHEST_PROTOCOL)

    def _start(self) -> subprocess.Popen[bytes]:
        env = dict(os.environ)
        env[CONFIG_ENV_VAR] = 'false'
        env['PYTHONPATH'] = os.pathsep.join(p for p in sys.path if p) + (
            os.pathsep + env['PYTHONPATH'] if env.get('PYTHONPATH') else ''
        )
        worker_mod = f'{(__package__ or __name__.rpartition(".")[0])}.worker'
        cmd = [sys.executable, '-m', worker_mod]
        if self._use_bundled:
            cmd.append('--use-bundled')
        if self._bundled_dir:
            cmd.extend(['--bundled-dir', self._bundled_dir])
        if self._preload_cache_dir:
            cmd.append(self._preload_cache_dir)
        self.starts += 1
        return subprocess.Popen(  # noqa: S603
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=None,
            env=env,
        )

    def ensure_started(self) -> None:
        if self._proc is None or self._proc.poll() is not None:
            self._proc = self._start()

    def _exchange(
            self,
            msg: object,
            *,
            stackmaps_out: dict[int, tuple[StackMapLoc, ...]] | None = None,
    ) -> tuple[bytes, int, tuple[Arm64RelocSpec, ...]] | None:
        try:
            if self._proc is None or self._proc.poll() is not None:
                if self._run_clean is not None:
                    self._run_clean(self.ensure_started)
                else:
                    self.ensure_started()
            proc = self._proc
            if proc is None:
                raise OSError('reloc worker failed to start')
            _write_msg(ta.cast(ta.BinaryIO, proc.stdin), msg)
            reply = _read_msg(ta.cast(ta.BinaryIO, proc.stdout))
        except (OSError, EOFError, pickle.PickleError):
            self.fallbacks += 1
            self.close()
            return None

        if not isinstance(reply, tuple) or not reply or reply[0] not in ('ok', 'error'):
            self.fallbacks += 1
            self.close()
            return None

        if reply[0] == 'error':
            raise RuntimeError(f'reloc worker error: {reply[1]}')
        self.calls += 1
        text_bytes, pt_off, reloc_tuples = reply[1], reply[2], reply[3]
        if stackmaps_out is not None and len(reply) >= 5:
            from ...qbe.lite.types import StackMapLoc  # noqa: PLC0415

            for sid, locs in reply[4]:
                stackmaps_out[sid] = tuple(StackMapLoc(k, v, c) for k, v, c in locs)
        return text_bytes, pt_off, tuple(Arm64RelocSpec(o, k, a) for o, k, a in reloc_tuples)

    def run(
            self,
            il_text: str,
            fn_name: str,
            n_slots: int,
            arch: str,
            *,
            cpu_caps: int | None = None,
            stackmaps_out: dict[int, tuple[StackMapLoc, ...]] | None = None,
    ) -> tuple[bytes, int, tuple[Arm64RelocSpec, ...]] | None:
        """
        Send `(il_text, fn_name, n_slots, arch, cpu_caps)` to the worker subprocess.
        Returns `None` if the worker pipe failed (caller should fall back in-process).
        """

        return self._exchange((il_text, fn_name, n_slots, arch, cpu_caps), stackmaps_out=stackmaps_out)

    def run_records(
            self,
            records: ta.Sequence[_qbe_il.Record],
            fn_name: str,
            n_slots: int,
            arch: str,
            *,
            cpu_caps: int | None = None,
            stackmaps_out: dict[int, tuple[StackMapLoc, ...]] | None = None,
    ) -> tuple[bytes, int, tuple[Arm64RelocSpec, ...]] | None:
        """
        Send binary QBE IL `records` directly to the worker subprocess (skipping text render/reparse).
        Returns `None` if the worker pipe failed (caller should fall back in-process).
        """

        return self._exchange(('records', records, fn_name, n_slots, arch, cpu_caps), stackmaps_out=stackmaps_out)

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


def _close_clients(
        lock: threading.Lock,
        clients: list[RelocWorkerClient],
        idle: list[RelocWorkerClient],
) -> None:
    with lock:
        to_close = list(clients)
        clients.clear()
        idle.clear()
    for cli in to_close:
        cli.close()


class RelocWorkerPool:
    """
    Reusable checkout pool of `RelocWorkerClient`s with guaranteed GC and process-exit cleanup.

    Unlike `threading.local()`, a lease/free-list pool reuses idle worker subprocesses across ephemeral `ScratchRunner`
    threads so at most `N` (peak concurrency) subprocesses are ever spawned instead of leaking one per scratch thread.
    """

    def __init__(
            self,
            *,
            preload_cache_dir: str | None = None,
            use_bundled: bool = False,
            bundled_dir: str | None = None,
    ) -> None:
        super().__init__()

        self._preload_cache_dir = preload_cache_dir
        self._use_bundled = bool(use_bundled)
        self._bundled_dir = bundled_dir
        self._run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None
        self._lock = threading.Lock()
        self._clients: list[RelocWorkerClient] = []
        self._idle: list[RelocWorkerClient] = []
        self._closed = False
        self._finalizer = weakref.finalize(self, _close_clients, self._lock, self._clients, self._idle)

    def set_run_clean(
            self,
            run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None,
    ) -> None:
        self._run_clean = run_clean

    def _make_client(self) -> RelocWorkerClient:
        rc = self._run_clean

        def _alloc() -> RelocWorkerClient:
            return RelocWorkerClient(
                preload_cache_dir=self._preload_cache_dir,
                use_bundled=self._use_bundled,
                bundled_dir=self._bundled_dir,
                run_clean=rc,
            )

        return rc(_alloc) if rc is not None else _alloc()

    @contextlib.contextmanager
    def lease(self) -> ta.Iterator[RelocWorkerClient]:
        cli: RelocWorkerClient | None = None
        with self._lock:
            if self._idle:
                cli = self._idle.pop()
        if cli is None:
            cli = self._make_client()
            with self._lock:
                self._clients.append(cli)
        try:
            yield cli
        finally:
            close_now = False
            with self._lock:
                if self._closed:
                    close_now = True
                else:
                    self._idle.append(cli)
            if close_now:
                cli.close()

    def get(self) -> RelocWorkerClient:
        with self._lock:
            if self._idle:
                return self._idle[-1]
            if self._clients:
                return self._clients[0]
        cli = self._make_client()
        with self._lock:
            self._clients.append(cli)
            self._idle.append(cli)
            return cli

    def close_all(self) -> None:
        with self._lock:
            self._closed = True
        self._finalizer()


def create_worker_pool(
        *,
        preload_cache_dir: str | None = None,
        use_bundled: bool = False,
        bundled_dir: str | None = None,
) -> RelocWorkerPool:
    return RelocWorkerPool(
        preload_cache_dir=preload_cache_dir,
        use_bundled=use_bundled,
        bundled_dir=bundled_dir,
    )


##
# Worker subprocess entrypoint (`python -m paal.hir.vault.worker [--use-bundled] [--bundled-dir DIR] [preload_dir]`)


def worker_main(
        stdin: ta.BinaryIO,
        stdout: ta.BinaryIO,
        *,
        preload_cache_dir: str | None = None,
        use_bundled: bool = False,
        bundled_dir: str | None = None,
) -> None:
    installed_jit = False
    has_cache_dir = bool(preload_cache_dir and os.path.isdir(preload_cache_dir))
    if has_cache_dir or use_bundled:
        try:
            from ... import install  # noqa: PLC0415
            from ..runtime.compiling import warm_compiler  # noqa: PLC0415
            from .engine import CacheConfig  # noqa: PLC0415
            from .engine import preload_modules  # noqa: PLC0415
            from .engine import register_engine  # noqa: PLC0415

            cfg = CacheConfig(
                cache_dir=preload_cache_dir if has_cache_dir else None,
                use_bundled=use_bundled,
                bundled_dir=bundled_dir,
                read_only=True,
            )
            eng = register_engine(cfg, name='hir-reloc-worker')
            if eng.router.list_code_keys():
                warm_compiler(direct_entries=False)
                install(
                    engine='hir-reloc-worker',
                    threshold=10**9,
                    compile_workers=0,
                    debug=DebugConfig(sync=True),
                )
                installed_jit = True
                root_pkg = (__package__ or __name__).partition('.')[0]
                preload_modules(
                    eng,
                    (
                        f'{root_pkg}.qbe',
                        f'{root_pkg}.asm',
                        f'{root_pkg}.utils.collections.ints',
                        f'{root_pkg}.utils.dataclasses',
                    ),
                    workers=1,
                    warm_dataclasses=True,
                    bootstrap_vault=True,
                )
        except Exception:  # noqa: BLE001
            installed_jit = False

    worker_memos: dict[ta.Hashable, dict[ta.Hashable, bytes]] = {}
    try:
        while True:
            try:
                req = _read_msg(stdin)
            except EOFError:
                break

            try:
                if isinstance(req, tuple) and len(req) in (5, 6) and req[0] == 'records':
                    records = ta.cast('ta.Sequence[_qbe_il.Record]', req[1])
                    fn_name = ta.cast(str, req[2])
                    n_slots = ta.cast(int, req[3])
                    arch = ta.cast(str, req[4])
                    cpu_caps = ta.cast('int | None', req[5]) if len(req) == 6 else None
                    text_bytes, pt_off, relocs, smaps = assemble_records_relocatable(
                        records, fn_name, n_slots, arch, cpu_caps=cpu_caps, ins_memos=worker_memos,
                    )
                else:
                    req_t = ta.cast('tuple[ta.Any, ...]', req)
                    il_text = ta.cast(str, req_t[0])
                    fn_name = ta.cast(str, req_t[1])
                    n_slots = ta.cast(int, req_t[2])
                    arch = ta.cast(str, req_t[3])
                    cpu_caps = ta.cast('int | None', req_t[4]) if len(req_t) >= 5 else None
                    text_bytes, pt_off, relocs, smaps = assemble_il_text_relocatable(
                        il_text, fn_name, n_slots, arch, cpu_caps=cpu_caps, ins_memos=worker_memos,
                    )
                _write_msg(stdout, ('ok', text_bytes, pt_off, relocs, smaps))
            except Exception as e:  # noqa: BLE001
                _write_msg(stdout, ('error', f'{type(e).__name__}: {e}'))
    finally:
        if installed_jit:
            from ...api import shutdown  # noqa: PLC0415

            shutdown()


def _parse_worker_argv(argv: ta.Sequence[str]) -> tuple[str | None, bool, str | None]:
    preload_dir: str | None = None
    use_bundled = False
    bundled_dir: str | None = None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == '--use-bundled':
            use_bundled = True
            i += 1
        elif arg == '--bundled-dir' and i + 1 < len(argv):
            bundled_dir = argv[i + 1]
            i += 2
        else:
            preload_dir = arg
            i += 1
    return preload_dir, use_bundled, bundled_dir


if __name__ == '__main__':
    sys.setrecursionlimit(100000)
    if hasattr(_signal, 'pthread_sigmask'):
        _signal.pthread_sigmask(_signal.SIG_SETMASK, ())
    _out = sys.stdout.buffer
    sys.stdout = sys.stderr
    _preload, _use_bundled, _bundled_dir = _parse_worker_argv(sys.argv[1:])
    worker_main(
        sys.stdin.buffer,
        _out,
        preload_cache_dir=_preload,
        use_bundled=_use_bundled,
        bundled_dir=_bundled_dir,
    )
