"""
Isolated per-thread relocatable QBE+ASM subprocess worker (`python -m paal.hir.vault.worker`).

Mirrors `paal.mir.stage.WorkerStage`:
- Offloads relocatable QBE+ASM compilation (`records -> (text_bytes, pt_offset, arm64_relocs)`) to a persistent
  per-compile-thread subprocess over a binary pipe so cold-miss training parallelizes across CPU cores cleanly with
  zero free-threaded refcount/allocator contention.
- Optional self-acceleration: when given `preload_cache_dir`, the worker subprocess preloads cached native code for
  `paal.qbe` and `paal.asm` from disk at startup (with `threshold=10**9`, zero background compiles), running QBE+ASM
  at full cached JIT speed inside the isolated worker!
"""
import os
import subprocess
import sys
import typing as ta

from ...config import DebugConfig
from ...targets import CPU_CAP_AMD64_AVX2
from ...targets import CPU_CAP_AMD64_POPCNT
from ...targets import CPU_CAP_ARM64_LSE
from ...workers.base import CompileCancelled
from ...workers.base import WorkerError
from ...workers.base import WorkerPool
from ...workers.base import is_compile_cancelled
from ...workers.subproc import SubprocWorkerClient
from ...workers.subproc import read_framed_message as _read_msg
from ...workers.subproc import run_subproc_worker
from ...workers.subproc import write_framed_message as _write_msg
from .artifact import Arm64RelocSpec
lazy from ...mir.nodes import Function as MirFunction
lazy from ...mir.stage import StageResult
lazy from ...qbe.lite.check import QbeDieError
lazy from ...qbe.lite.types import StackMapLoc


if ta.TYPE_CHECKING:
    from ...asm.modules import Module
    from ...qbe.frontend import il as _qbe_il


##


_PT_SYM = '__pt'


def _asm_arch(arch: str) -> ta.Any:
    from ...asm.arches import Arch  # noqa: PLC0415

    if arch == 'arm64':
        return Arch.ARM64
    if arch == 'amd64':
        return Arch.AMD64
    raise ValueError(f'unsupported_arch:{arch}')


def _make_qbe_target(arch: str, *, cpu_caps: int | None = None) -> ta.Any:
    if arch == 'amd64':
        from ...qbe.arch.amd64 import targ as amd64_targ  # noqa: PLC0415

        if cpu_caps is not None:
            return amd64_targ.t_amd64_sysv(
                popcnt=bool(cpu_caps & CPU_CAP_AMD64_POPCNT),
                avx2=bool(cpu_caps & CPU_CAP_AMD64_AVX2),
            )
        return amd64_targ.t_amd64_sysv()

    if arch == 'arm64':
        from ...qbe.arch.arm64 import targ as arm64_targ  # noqa: PLC0415

        if cpu_caps is not None:
            return arm64_targ.t_arm64(lse=bool(cpu_caps & CPU_CAP_ARM64_LSE))
        return arm64_targ.t_arm64()

    raise ValueError(f'unsupported_arch:{arch}')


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
        vectorize: bool = False,
) -> tuple[bytes, int, tuple[tuple[int, int, int], ...], _SmapTuple]:
    """
    Build QBE IR directly from binary IL records + `.rodata` `$__pt`, compile through QBE+ASM, and return
    `(text_bytes, pt_offset, arm64_reloc_tuples, stackmap_tuples)` without text rendering or reparsing.
    """

    from ...qbe import driver as _qbe_driver  # noqa: PLC0415
    from ...qbe.emit.asm import AsmOut  # noqa: PLC0415
    from ...qbe.emit.asm import set_ins_memos  # noqa: PLC0415
    from ...qbe.ir.emitstate import EmitState  # noqa: PLC0415
    from ...qbe.ir.options import CompileOptions  # noqa: PLC0415
    from ...workers.warming import ensure_asm_cache_warmer  # noqa: PLC0415

    ensure_asm_cache_warmer()

    target = _make_qbe_target(arch, cpu_caps=cpu_caps)
    opts = CompileOptions.for_jit(trusted_ir=True, vectorize=vectorize)
    emit_state = EmitState()
    if ins_memos is not None:
        set_ins_memos(emit_state, ins_memos)
    out = AsmOut(_asm_arch(arch))
    _qbe_driver.Driver(
        target,
        None,
        asm=out,
        options=opts,
        emit_state=emit_state,
    ).build(records, '<paal-cache>')
    mod = out.finish(target, emit_state, options=opts)
    return _finish_reloc_module(mod, fn_name, n_slots, arch, out.stackmaps.get(fn_name))


def assemble_mir_relocatable(
        fn: MirFunction,
        n_slots: int,
        arch: str,
        *,
        cpu_caps: int | None = None,
        ins_memos: dict[ta.Hashable, dict[ta.Hashable, bytes]] | None = None,
        vectorize: bool = False,
) -> tuple[bytes, int, tuple[tuple[int, int, int], ...], _SmapTuple]:
    """
    Render rewritten relocatable `MirFunction` to QBE IL records and compile through QBE+ASM inside the worker,
    returning `(text_bytes, pt_offset, arm64_reloc_tuples, stackmap_tuples)`.
    """

    from .mirrewrite import _render_reloc_records  # noqa: PLC0415

    records = _render_reloc_records(fn, n_slots)
    return assemble_records_relocatable(
        records, fn.name, n_slots, arch, cpu_caps=cpu_caps, ins_memos=ins_memos, vectorize=vectorize,
    )


def assemble_mir_plain(
        fn: MirFunction,
        arch: str,
        *,
        comments: bool = False,
        want_asm: bool = False,
        fast: bool = False,
        cpu_caps: int | None = None,
        ins_memos: dict[ta.Hashable, dict[ta.Hashable, bytes]] | None = None,
        vectorize: bool = False,
        vectorize_fast_math: bool = False,
) -> tuple[bytes, str | None, _SmapTuple]:
    """Compile a non-relocatable `MirFunction` directly through QBE+ASM inside the worker."""

    from ...mir.backend import function_to_asm  # noqa: PLC0415
    from ...mir.backend import function_to_code  # noqa: PLC0415
    from ...mir.stage import assemble_asm  # noqa: PLC0415

    smaps: dict[int, tuple[StackMapLoc, ...]] = {}
    if want_asm:
        asm_text = function_to_asm(
            fn,
            arch,
            comments=comments,
            fast=fast,
            cpu_caps=cpu_caps,
            stackmaps_out=smaps,
            ins_memos=ins_memos,
            vectorize=vectorize,
            vectorize_fast_math=vectorize_fast_math,
        )
        res = assemble_asm(asm_text, arch, want_asm=True)
        return res.data, res.asm, _pack_stackmaps(smaps)

    data = function_to_code(
        fn,
        arch,
        fast=fast,
        cpu_caps=cpu_caps,
        stackmaps_out=smaps,
        ins_memos=ins_memos,
        vectorize=vectorize,
        vectorize_fast_math=vectorize_fast_math,
    )
    return data, None, _pack_stackmaps(smaps)


class RelocWorkerClient:
    """Hardened persistent subprocess client for one compile thread (implementing `RpcWorker`)."""

    def __init__(
            self,
            *,
            preload_cache_dir: str | None = None,
            use_bundled: bool = False,
            bundled_dir: str | None = None,
            run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
            register: bool = True,
    ) -> None:
        super().__init__()

        self._preload_cache_dir = preload_cache_dir
        self._use_bundled = bool(use_bundled)
        self._bundled_dir = bundled_dir
        self._run_clean = run_clean

        worker_mod = f'{(__package__ or __name__.rpartition(".")[0])}.worker'
        args: list[str] = []
        if self._use_bundled:
            args.append('--use-bundled')
        if self._bundled_dir:
            args.extend(['--bundled-dir', self._bundled_dir])
        if self._preload_cache_dir:
            args.append(self._preload_cache_dir)

        self._client = SubprocWorkerClient(
            module=worker_mod,
            args=args,
            run_clean=run_clean,
            stderr=None,
            register=register,
        )
        self.calls = 0
        self.fallbacks = 0

    @property
    def starts(self) -> int:
        return self._client.starts

    @property
    def pid(self) -> int | None:
        return self._client.pid

    @property
    def _proc(self) -> subprocess.Popen[bytes] | None:
        return self._client._proc  # noqa: SLF001

    @property
    def alive(self) -> bool:
        return self._client.alive

    def ensure_started(self) -> None:
        self._client.ensure_started()

    def call(self, req: ta.Any, *, timeout: float | None = None) -> ta.Any:
        return self._client.call(req, timeout=timeout)

    def _raw_exchange(self, msg: object) -> tuple[ta.Any, ...] | None:
        try:
            reply = self._client.call(msg)
        except CompileCancelled:
            raise
        except WorkerError:
            if is_compile_cancelled():
                raise CompileCancelled('reloc worker cancelled during compile') from None
            self.fallbacks += 1
            self._client.reset()
            return None

        if not isinstance(reply, tuple) or not reply:
            self.fallbacks += 1
            self._client.reset()
            return None

        tag = reply[0]
        if tag == 'qbe_die':
            raise QbeDieError(reply[1])
        if tag == 'error':
            raise RuntimeError(f'reloc worker error: {reply[1]}')
        return reply

    def _exchange(
            self,
            msg: object,
            *,
            stackmaps_out: dict[int, tuple[StackMapLoc, ...]] | None = None,
    ) -> tuple[bytes, int, tuple[Arm64RelocSpec, ...]] | None:
        reply = self._raw_exchange(msg)
        if reply is None or reply[0] != 'ok':
            if reply is not None:
                self.fallbacks += 1
                self._client.reset()
            return None

        self.calls += 1
        text_bytes, pt_off, reloc_tuples = reply[1], reply[2], reply[3]
        if stackmaps_out is not None and len(reply) >= 5:
            for sid, locs in reply[4]:
                stackmaps_out[sid] = tuple(StackMapLoc(k, v, c) for k, v, c in locs)
        return text_bytes, pt_off, tuple(Arm64RelocSpec(o, k, a) for o, k, a in reloc_tuples)

    def run(
            self,
            records: ta.Sequence[_qbe_il.Record],
            fn_name: str,
            n_slots: int,
            arch: str,
            *,
            cpu_caps: int | None = None,
            stackmaps_out: dict[int, tuple[StackMapLoc, ...]] | None = None,
            vectorize: bool = False,
    ) -> tuple[bytes, int, tuple[Arm64RelocSpec, ...]] | None:
        """
        Send binary QBE IL `records` directly to the worker subprocess.
        Returns `None` if the worker pipe failed (caller should fall back in-process).
        """

        return self._exchange(
            ('records', records, fn_name, n_slots, arch, cpu_caps, vectorize),
            stackmaps_out=stackmaps_out,
        )

    def run_mir_reloc(
            self,
            fn: MirFunction,
            n_slots: int,
            arch: str,
            *,
            cpu_caps: int | None = None,
            stackmaps_out: dict[int, tuple[StackMapLoc, ...]] | None = None,
            vectorize: bool = False,
    ) -> tuple[bytes, int, tuple[Arm64RelocSpec, ...]] | None:
        """
        Send a rewritten relocatable `MirFunction` payload `(name, ret, params, blocks)` directly to the worker
        subprocess so the parent never imports `mir.render`, `qbe`, or `asm`.
        """

        payload = (fn.name, fn.ret, fn.params, fn.blocks)
        return self._exchange(
            ('reloc_mir', payload, n_slots, arch, cpu_caps, vectorize),
            stackmaps_out=stackmaps_out,
        )

    def run_mir_plain(
            self,
            fn: MirFunction,
            arch: str,
            *,
            comments: bool = False,
            want_asm: bool = False,
            fast: bool = False,
            cpu_caps: int | None = None,
            vectorize: bool = False,
            vectorize_fast_math: bool = False,
    ) -> StageResult | None:
        """
        Send a non-relocatable `MirFunction` payload `(name, ret, params, blocks)` directly to the worker subprocess
        for Tier-1 / fallback compilation without importing `mir.render`, `qbe`, or `asm` in the parent.
        """

        syms = dict(fn.meta['symbols']) if comments and fn.meta.get('symbols') else None
        payload = (fn.name, fn.ret, fn.params, fn.blocks, syms)
        reply = self._raw_exchange(
            ('plain_mir', payload, arch, comments, want_asm, fast, cpu_caps, vectorize, vectorize_fast_math),
        )
        if reply is None or reply[0] != 'ok_plain':
            if reply is not None:
                self.fallbacks += 1
                self._client.reset()
            return None

        self.calls += 1
        data: bytes = reply[1]
        asm_text: str | None = reply[2]
        smaps: dict[int, tuple[tuple[int, int, int], ...]] | None = dict(reply[3]) if reply[3] else None
        return StageResult(data, asm_text, smaps)

    def run_records_plain(
            self,
            records: ta.Sequence[_qbe_il.Record],
            arch: str,
            *,
            comments: bool = False,
            want_asm: bool = False,
            fast: bool = False,
            cpu_caps: int | None = None,
            vectorize: bool = False,
            vectorize_fast_math: bool = False,
    ) -> StageResult | None:
        """Send non-relocatable binary QBE IL `records` to the worker subprocess."""

        reply = self._raw_exchange(
            ('plain_records', records, arch, comments, want_asm, fast, cpu_caps, vectorize, vectorize_fast_math),
        )
        if reply is None or reply[0] != 'ok_plain':
            if reply is not None:
                self.fallbacks += 1
                self._client.reset()
            return None

        self.calls += 1
        data: bytes = reply[1]
        asm_text: str | None = reply[2]
        smaps: dict[int, tuple[tuple[int, int, int], ...]] | None = dict(reply[3]) if reply[3] else None
        return StageResult(data, asm_text, smaps)

    def run_preserve(
            self,
            arch: str,
            cc: int,
            n_gargs: int,
            n_fargs: int,
            has_fp_ret: bool,
    ) -> tuple[bytes, int] | None:
        """Assemble a relocatable preserve wrapper in the worker subprocess without importing `paal.asm` in parent."""

        reply = self._raw_exchange(('preserve', arch, cc, n_gargs, n_fargs, has_fp_ret))
        if reply is None or reply[0] != 'ok_preserve':
            if reply is not None:
                self.fallbacks += 1
                self._client.reset()
            return None

        self.calls += 1
        return reply[1], reply[2]

    def abort(self) -> None:
        self._client.abort()

    def close(self) -> None:
        self._client.close()

    def after_fork_child(self) -> None:
        self._client.after_fork_child()


class RelocWorkerPool(WorkerPool[RelocWorkerClient]):
    """
    Reusable checkout pool of `RelocWorkerClient`s with active/idle tracking, fork safety, and guaranteed cleanup.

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
        self._preload_cache_dir = preload_cache_dir
        self._use_bundled = bool(use_bundled)
        self._bundled_dir = bundled_dir
        self._run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None
        super().__init__(self._make_client, register=True)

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
                register=False,
            )

        return rc(_alloc) if rc is not None else _alloc()


class RelocPoolStage:
    """
    `mir.backend.assemble` stage adapter backed by `RelocWorkerPool`.

    Routes non-relocatable compiles (Tier-1 `ENTRY`, recording, reprofiling, uncacheable fallbacks) through the same
    already-running reloc worker subprocess by sending `MirFunction` directly (or binary QBE IL records when dumping
    IL), keeping `mir.render`, `qbe`, and `asm` completely unloaded in the parent process. On pipe failure, invokes
    `on_fallback` (to warm in-process backend cleanly) and falls back in-process.
    """

    def __init__(
            self,
            pool: RelocWorkerPool,
            *,
            on_fallback: ta.Callable[[], None] | None = None,
    ) -> None:
        super().__init__()

        self._pool = pool
        self._on_fallback = on_fallback

    def run_mir(
            self,
            fn: MirFunction,
            arch: str,
            *,
            comments: bool = False,
            want_asm: bool = False,
            fast: bool = False,
            cpu_caps: int | None = None,
            vectorize: bool = False,
            vectorize_fast_math: bool = False,
    ) -> StageResult | None:
        with self._pool.lease() as cli:
            res = cli.run_mir_plain(
                fn,
                arch,
                comments=comments,
                want_asm=want_asm,
                fast=fast,
                cpu_caps=cpu_caps,
                vectorize=vectorize,
                vectorize_fast_math=vectorize_fast_math,
            )
        if res is not None:
            return res
        if self._on_fallback is not None:
            self._on_fallback()
        return None

    def run(
            self,
            records: ta.Sequence[_qbe_il.Record],
            arch: str,
            *,
            comments: bool = False,
            want_asm: bool = False,
            fast: bool = False,
            cpu_caps: int | None = None,
            vectorize: bool = False,
            vectorize_fast_math: bool = False,
    ) -> StageResult:
        with self._pool.lease() as cli:
            res = cli.run_records_plain(
                records,
                arch,
                comments=comments,
                want_asm=want_asm,
                fast=fast,
                cpu_caps=cpu_caps,
                vectorize=vectorize,
                vectorize_fast_math=vectorize_fast_math,
            )
        if res is not None:
            return res
        if self._on_fallback is not None:
            self._on_fallback()
        from ...mir.stage import run_stage_in_process  # noqa: PLC0415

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


def _init_reloc_worker(
        *,
        preload_cache_dir: str | None = None,
        use_bundled: bool = False,
        bundled_dir: str | None = None,
) -> bool:
    installed_jit = False
    has_cache_dir = bool(preload_cache_dir and os.path.isdir(preload_cache_dir))
    if has_cache_dir or use_bundled:
        try:
            from ... import install  # noqa: PLC0415
            from ..runtime.warmup import warm_compiler  # noqa: PLC0415
            from .config import CacheConfig  # noqa: PLC0415
            from .engine import register_engine  # noqa: PLC0415
            from .preloading import preload_modules  # noqa: PLC0415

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
                    self_accel='off',
                    vault=False,
                    debug=DebugConfig(sync=True),
                )
                installed_jit = True
                root_pkg = (__package__ or __name__).partition('.')[0]
                preload_modules(
                    eng,
                    (
                        f'{root_pkg}.mir',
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
    return installed_jit


def _cleanup_reloc_worker(installed_jit: bool) -> None:
    if installed_jit:
        from ...api import shutdown  # noqa: PLC0415

        shutdown()


def _handle_reloc_request(
        req: object,
        worker_memos: dict[ta.Hashable, dict[ta.Hashable, bytes]],
) -> tuple[ta.Any, ...]:
    try:
        if isinstance(req, tuple) and req and req[0] == 'reloc_mir':
            name, ret, params, blocks = req[1]
            n_slots = ta.cast(int, req[2])
            arch = ta.cast(str, req[3])
            cpu_caps = ta.cast('int | None', req[4]) if len(req) >= 5 else None
            vectorize = bool(req[5]) if len(req) >= 6 else False
            mir_fn = MirFunction(name, ret, params, blocks)
            try:
                text_bytes, pt_off, relocs, smaps = assemble_mir_relocatable(
                    mir_fn, n_slots, arch, cpu_caps=cpu_caps, ins_memos=worker_memos, vectorize=vectorize,
                )
            finally:
                mir_fn.dispose()
            return ('ok', text_bytes, pt_off, relocs, smaps)
        if isinstance(req, tuple) and req and req[0] == 'plain_mir':
            name, ret, params, blocks, syms = req[1]
            arch = ta.cast(str, req[2])
            comments = bool(req[3])
            want_asm = bool(req[4])
            fast = bool(req[5])
            cpu_caps = ta.cast('int | None', req[6]) if len(req) >= 7 else None
            vectorize = bool(req[7]) if len(req) >= 8 else False
            vectorize_fast_math = bool(req[8]) if len(req) >= 9 else False
            meta: dict[str, ta.Any] = {}
            if comments:
                meta['comments'] = True
                if syms is not None:
                    meta['symbols'] = syms
            mir_fn = MirFunction(name, ret, params, blocks, meta=meta)
            try:
                data, asm_text, smaps = assemble_mir_plain(
                    mir_fn,
                    arch,
                    comments=comments,
                    want_asm=want_asm,
                    fast=fast,
                    cpu_caps=cpu_caps,
                    ins_memos=worker_memos,
                    vectorize=vectorize,
                    vectorize_fast_math=vectorize_fast_math,
                )
            finally:
                mir_fn.dispose()
            return ('ok_plain', data, asm_text, smaps)
        if isinstance(req, tuple) and req and req[0] == 'plain_records':
            from ...mir.stage import run_stage_in_process  # noqa: PLC0415

            records = ta.cast('ta.Sequence[_qbe_il.Record]', req[1])
            arch = ta.cast(str, req[2])
            comments = bool(req[3])
            want_asm = bool(req[4])
            fast = bool(req[5])
            cpu_caps = ta.cast('int | None', req[6]) if len(req) >= 7 else None
            vectorize = bool(req[7]) if len(req) >= 8 else False
            vectorize_fast_math = bool(req[8]) if len(req) >= 9 else False
            res = run_stage_in_process(
                records,
                arch,
                comments=comments,
                want_asm=want_asm,
                fast=fast,
                cpu_caps=cpu_caps,
                ins_memos=worker_memos,
                vectorize=vectorize,
                vectorize_fast_math=vectorize_fast_math,
            )
            smaps_t: _SmapTuple = tuple(res.stackmaps.items()) if res.stackmaps else ()
            return ('ok_plain', res.data, res.asm, smaps_t)
        if isinstance(req, tuple) and req and req[0] == 'preserve':
            from ...llpy.preserve import assemble_preserve_wrapper_relocatable  # noqa: PLC0415

            arch = ta.cast(str, req[1])
            cc = ta.cast(int, req[2])
            n_gargs = ta.cast(int, req[3])
            n_fargs = ta.cast(int, req[4])
            has_fp_ret = bool(req[5])
            text_bytes, pt_off = assemble_preserve_wrapper_relocatable(
                arch=arch,
                cc=cc,
                n_gargs=n_gargs,
                n_fargs=n_fargs,
                has_fp_ret=has_fp_ret,
            )
            return ('ok_preserve', text_bytes, pt_off)
        if isinstance(req, tuple) and len(req) in (5, 6, 7) and req[0] == 'records':
            records = ta.cast('ta.Sequence[_qbe_il.Record]', req[1])
            fn_name = ta.cast(str, req[2])
            n_slots = ta.cast(int, req[3])
            arch = ta.cast(str, req[4])
            cpu_caps = ta.cast('int | None', req[5]) if len(req) >= 6 else None
            vectorize = bool(req[6]) if len(req) >= 7 else False
            text_bytes, pt_off, relocs, smaps = assemble_records_relocatable(
                records, fn_name, n_slots, arch, cpu_caps=cpu_caps, ins_memos=worker_memos, vectorize=vectorize,
            )
            return ('ok', text_bytes, pt_off, relocs, smaps)
        raise ValueError(f'unknown reloc worker request: {req!r}')
    except QbeDieError as e:
        return ('qbe_die', str(e))
    except Exception as e:  # noqa: BLE001
        return ('error', f'{type(e).__name__}: {e}')


def worker_main(
        stdin: ta.BinaryIO,
        stdout: ta.BinaryIO,
        *,
        preload_cache_dir: str | None = None,
        use_bundled: bool = False,
        bundled_dir: str | None = None,
) -> None:
    installed_jit = _init_reloc_worker(
        preload_cache_dir=preload_cache_dir,
        use_bundled=use_bundled,
        bundled_dir=bundled_dir,
    )
    worker_memos: dict[ta.Hashable, dict[ta.Hashable, bytes]] = {}
    try:
        while True:
            try:
                req = _read_msg(stdin)
            except (EOFError, BrokenPipeError, ConnectionResetError, OSError):
                break
            reply = _handle_reloc_request(req, worker_memos)
            try:
                _write_msg(stdout, reply)
            except (BrokenPipeError, ConnectionResetError, OSError):
                break
    finally:
        _cleanup_reloc_worker(installed_jit)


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
    _preload, _use_bundled, _bundled_dir = _parse_worker_argv(sys.argv[1:])
    _worker_memos: dict[ta.Hashable, dict[ta.Hashable, bytes]] = {}
    run_subproc_worker(
        lambda req: _handle_reloc_request(req, _worker_memos),
        init=lambda: _init_reloc_worker(
            preload_cache_dir=_preload,
            use_bundled=_use_bundled,
            bundled_dir=_bundled_dir,
        ),
        cleanup=_cleanup_reloc_worker,
        recursion_limit=100_000,
    )
