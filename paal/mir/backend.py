"""
MIR -> machine code: qbe compiles the function and asm assembles it, in-process, yielding one self-contained .text
with no relocations (the baseline calls everything through compile-time-constant absolute addresses, so there are no
symbol references to resolve).

Between paal and qbe, and between qbe and asm, there is a text way and a direct way, each pair giving the same
code. qbe takes the IL as records straight to its Builder (docs/56) or as text through its parser; it hands asm the
code through its asm emitters, which drive asm's assemblers directly (docs/57), or as asm text through asm's text
frontend. The normal in-process path is `function_to_code` (skipping IL records and Builder), and compile workers pass
binary IL records unconditionally (`records_to_code`); the text frontends are used only when wanted for a dump or
asked for (`via_text`, or the `il_text` / `asm_text` diagnostics). Arch is a parameter (arm64 today, amd64 a flip) -
there is no per-arch code here.
"""
import io
import sys
import threading
import typing as ta

from .. import diag
from ..targets import CPU_CAP_AMD64_AVX2
from ..targets import CPU_CAP_AMD64_POPCNT
from ..targets import CPU_CAP_ARM64_LSE
from ..utils import check
from .asan import asan_addrs
from .asan import instrument_asan
from .nodes import Function
from .stage import Stage
from .stage import StageResult
from .stage import assemble_asm
from .stage import module_code
from .tsan import instrument_tsan
from .tsan import tsan_addrs
lazy from .render import build_qbe_fn
lazy from .render import render_function
lazy from .render import render_records


if ta.TYPE_CHECKING:
    from ..asm.arches import Arch
    from ..asm.modules import Module
    from ..qbe import driver as _qbe_driver
    from ..qbe.frontend import il as _qbe_il
    from ..qbe.ir import emitstate as _qbe_emitstate
    from ..qbe.ir import options as _qbe_options
    from ..qbe.ir import types as _qbe_types

StackMapsOut: ta.TypeAlias = 'dict[int, tuple[_qbe_types.StackMapLoc, ...]]'
InsMemoMap: ta.TypeAlias = dict[ta.Hashable, dict[ta.Hashable, bytes]]
InsMemos: ta.TypeAlias = 'InsMemoCache | InsMemoMap'


##


class InsMemoCache:
    """Caller-owned cross-function QBE assembly instruction memo table."""

    __slots__ = ('_memos',)

    def __init__(self, memos: InsMemoMap | None = None) -> None:
        super().__init__()

        self._memos: InsMemoMap = {} if memos is None else memos

    @property
    def memos(self) -> InsMemoMap:
        return self._memos

    def clear(self) -> None:
        for m in self._memos.values():
            m.clear()
        self._memos.clear()


def _unwrap_ins_memos(ins_memos: InsMemos | None) -> InsMemoMap | None:
    if isinstance(ins_memos, InsMemoCache):
        return ins_memos.memos
    return ins_memos


def _qbe_target(arch: str, *, cpu_caps: int | None = None) -> ta.Any:
    if arch == 'amd64':
        from ..qbe.arch.amd64 import targ as _amd64_targ  # noqa: PLC0415
        if cpu_caps is not None:
            return _amd64_targ.t_amd64_sysv(
                popcnt=bool(cpu_caps & CPU_CAP_AMD64_POPCNT),
                avx2=bool(cpu_caps & CPU_CAP_AMD64_AVX2),
            )
        return _amd64_targ.t_amd64_sysv()
    if arch == 'arm64':
        from ..qbe.arch.arm64 import targ as _arm64_targ  # noqa: PLC0415
        if cpu_caps is not None:
            return _arm64_targ.t_arm64(lse=bool(cpu_caps & CPU_CAP_ARM64_LSE))
        return _arm64_targ.t_arm64()
    raise KeyError(arch)


def _asm_arch(arch: str) -> Arch:
    from ..asm.arches import Arch  # noqa: PLC0415
    if arch == 'arm64':
        return Arch.ARM64
    if arch == 'amd64':
        return Arch.AMD64
    raise KeyError(arch)


_PATH = '<paal-mir>'

_Feed: ta.TypeAlias = 'ta.Callable[[_qbe_driver.Driver], None]'


def qbe_to_asm(
        il: str,
        arch: str,
        *,
        comments: bool = False,
        fast: bool = False,
        cpu_caps: int | None = None,
        stackmaps_out: StackMapsOut | None = None,
        ins_memos: InsMemos | None = None,
        verify_analyses: bool = False,
        vectorize: bool = False,
        vectorize_fast_math: bool = False,
) -> str:
    """
    Drive qbe (text in, asm text out) in-process. `comments` carries the IL's comments into the asm beside their
    blocks' labels (qbe's opt-in extension; the code is unchanged).
    """

    return _qbe_to_asm(
        arch,
        comments,
        lambda drv: drv.parse(io.StringIO(il), _PATH),
        trusted_ir=False,
        fast=fast,
        cpu_caps=cpu_caps,
        stackmaps_out=stackmaps_out,
        ins_memos=ins_memos,
        verify_analyses=verify_analyses,
        vectorize=vectorize,
        vectorize_fast_math=vectorize_fast_math,
    )


def records_to_asm(
        records: ta.Iterable[_qbe_il.Record],
        arch: str,
        *,
        comments: bool = False,
        fast: bool = False,
        cpu_caps: int | None = None,
        stackmaps_out: StackMapsOut | None = None,
        ins_memos: InsMemos | None = None,
        trusted_ir: bool = True,
        verify_analyses: bool = False,
        vectorize: bool = False,
        vectorize_fast_math: bool = False,
) -> str:
    """`qbe_to_asm` without the IL text: qbe IL records (`render_records`) straight to qbe's Builder (docs/56)."""

    return _qbe_to_asm(
        arch,
        comments,
        lambda drv: drv.build(records, _PATH),
        trusted_ir=trusted_ir,
        fast=fast,
        cpu_caps=cpu_caps,
        stackmaps_out=stackmaps_out,
        ins_memos=ins_memos,
        verify_analyses=verify_analyses,
        vectorize=vectorize,
        vectorize_fast_math=vectorize_fast_math,
    )


def qbe_to_code(
        il: str,
        arch: str,
        *,
        fast: bool = False,
        cpu_caps: int | None = None,
        stackmaps_out: StackMapsOut | None = None,
        ins_memos: InsMemos | None = None,
        verify_analyses: bool = False,
        vectorize: bool = False,
        vectorize_fast_math: bool = False,
) -> bytes:
    """IL text in, machine code out, with no asm text: qbe assembles with asm itself (its asm emitters, docs/57)."""

    return module_code(_qbe_to_module(
        arch,
        lambda drv: drv.parse(io.StringIO(il), _PATH),
        trusted_ir=False,
        fast=fast,
        cpu_caps=cpu_caps,
        stackmaps_out=stackmaps_out,
        ins_memos=ins_memos,
        verify_analyses=verify_analyses,
        vectorize=vectorize,
        vectorize_fast_math=vectorize_fast_math,
    ))


def records_to_code(
        records: ta.Iterable[_qbe_il.Record],
        arch: str,
        *,
        fast: bool = False,
        cpu_caps: int | None = None,
        check_abort: ta.Callable[[], None] | None = None,
        stackmaps_out: StackMapsOut | None = None,
        ins_memos: InsMemos | None = None,
        trusted_ir: bool = True,
        verify_analyses: bool = False,
        vectorize: bool = False,
        vectorize_fast_math: bool = False,
) -> bytes:
    """IL records in, machine code out: no text anywhere (docs/56, docs/57)."""

    return module_code(_qbe_to_module(
        arch,
        lambda drv: drv.build(records, _PATH),
        trusted_ir=trusted_ir,
        fast=fast,
        cpu_caps=cpu_caps,
        check_abort=check_abort,
        stackmaps_out=stackmaps_out,
        ins_memos=ins_memos,
        verify_analyses=verify_analyses,
        vectorize=vectorize,
        vectorize_fast_math=vectorize_fast_math,
    ))


def function_to_asm(
        fn: Function,
        arch: str,
        *,
        comments: bool = False,
        fast: bool = False,
        cpu_caps: int | None = None,
        stackmaps_out: StackMapsOut | None = None,
        ins_memos: InsMemos | None = None,
        trusted_ir: bool = True,
        verify_analyses: bool = False,
        vectorize: bool = False,
        vectorize_fast_math: bool = False,
) -> str:
    """MIR Function straight to asm text via `build_qbe_fn`, skipping IL records and Builder."""

    return _qbe_to_asm(
        arch,
        comments,
        lambda drv: drv.compile_fn(build_qbe_fn(fn, drv.target, drv.strings, comments=comments)),
        trusted_ir=trusted_ir,
        fast=fast,
        cpu_caps=cpu_caps,
        stackmaps_out=stackmaps_out,
        ins_memos=ins_memos,
        verify_analyses=verify_analyses,
        vectorize=vectorize,
        vectorize_fast_math=vectorize_fast_math,
    )


def function_to_code(
        fn: Function,
        arch: str,
        *,
        fast: bool = False,
        cpu_caps: int | None = None,
        check_abort: ta.Callable[[], None] | None = None,
        stackmaps_out: StackMapsOut | None = None,
        ins_memos: InsMemos | None = None,
        trusted_ir: bool = True,
        verify_analyses: bool = False,
        vectorize: bool = False,
        vectorize_fast_math: bool = False,
) -> bytes:
    """MIR Function straight to machine code via `build_qbe_fn`, skipping IL records and Builder - the normal path."""

    return module_code(_qbe_to_module(
        arch,
        lambda drv: drv.compile_fn(build_qbe_fn(fn, drv.target, drv.strings)),
        trusted_ir=trusted_ir,
        fast=fast,
        cpu_caps=cpu_caps,
        check_abort=check_abort,
        stackmaps_out=stackmaps_out,
        ins_memos=ins_memos,
        verify_analyses=verify_analyses,
        vectorize=vectorize,
        vectorize_fast_math=vectorize_fast_math,
    ))


_LOADED_BACKEND_ARCHES: set[str] = set()
_BACKEND_LOAD_LOCK = threading.Lock()


def _ensure_backend_loaded(arch: str) -> None:
    if arch in _LOADED_BACKEND_ARCHES:
        return
    with _BACKEND_LOAD_LOCK:
        if arch in _LOADED_BACKEND_ARCHES:
            return
        from ..asm.arches import Arch  # noqa: PLC0415
        from ..qbe import driver as _qbe_driver  # noqa: F401, PLC0415
        from ..qbe.emit.asm import AsmOut  # noqa: PLC0415
        from ..qbe.ir import emitstate as _qbe_emitstate  # noqa: F401, PLC0415
        from ..qbe.ir import options as _qbe_options  # noqa: F401, PLC0415
        from ..workers.warming import ensure_asm_cache_warmer  # noqa: PLC0415

        ensure_asm_cache_warmer()
        # Materialize lazy `mir.render` imports on the clean thread so scratch compiles never allocate module objects.
        _ = (build_qbe_fn, render_function, render_records)
        _qbe_target(arch)
        if arch == 'arm64':
            # Pre-populate both baseline and LSE arm64 Target objects on the clean thread so scratch compiles
            # with explicit `cpu_caps` never allocate persistent Target/cache entries on `paal-scratch`.
            _qbe_target('arm64', cpu_caps=0)
            _qbe_target('arm64', cpu_caps=CPU_CAP_ARM64_LSE)
        if arch == 'amd64':
            from ..qbe.arch.amd64 import targ as _amd64_targ  # noqa: PLC0415
            # Pre-populate all cached amd64 Target variants on the clean thread so scratch compiles with explicit
            # `cpu_caps` never allocate persistent Target/cache entries on `paal-scratch`.
            for caps in (
                0,
                CPU_CAP_AMD64_POPCNT,
                CPU_CAP_AMD64_AVX2,
                CPU_CAP_AMD64_POPCNT | CPU_CAP_AMD64_AVX2,
            ):
                _qbe_target('amd64', cpu_caps=caps)
            _amd64_targ.amd64_op()
        AsmOut(Arch.ARM64 if arch == 'arm64' else Arch.AMD64)
        _LOADED_BACKEND_ARCHES.add(arch)


def _compile_env(
        arch: str,
        comments: bool,
        *,
        trusted_ir: bool = False,
        fast: bool = False,
        cpu_caps: int | None = None,
        ins_memos: InsMemos | None = None,
        verify_analyses: bool = False,
        vectorize: bool = False,
        vectorize_fast_math: bool = False,
) -> tuple[_qbe_types.Target, _qbe_options.CompileOptions, _qbe_emitstate.EmitState]:
    _ensure_backend_loaded(arch)
    from ..qbe.emit.asm import set_ins_memos  # noqa: PLC0415
    from ..qbe.ir.emitstate import EmitState  # noqa: PLC0415
    from ..qbe.ir.options import CompileOptions  # noqa: PLC0415

    target = _qbe_target(arch, cpu_caps=cpu_caps)
    opts = CompileOptions.for_jit(
        comments=comments,
        trusted_ir=trusted_ir,
        fast=fast,
        verify_analyses=verify_analyses,
        vectorize=vectorize,
        vectorize_fast_math=vectorize_fast_math,
    )
    emit_state = EmitState()
    memos = _unwrap_ins_memos(ins_memos)
    if memos is not None:
        set_ins_memos(emit_state, memos)
    return target, opts, emit_state


def _qbe_to_asm(
        arch: str,
        comments: bool,
        feed: _Feed,
        *,
        trusted_ir: bool = False,
        fast: bool = False,
        cpu_caps: int | None = None,
        stackmaps_out: StackMapsOut | None = None,
        ins_memos: InsMemos | None = None,
        verify_analyses: bool = False,
        vectorize: bool = False,
        vectorize_fast_math: bool = False,
) -> str:
    from ..qbe import driver as _qbe_driver  # noqa: PLC0415

    target, opts, emit_state = _compile_env(
        arch,
        comments,
        trusted_ir=trusted_ir,
        fast=fast,
        cpu_caps=cpu_caps,
        ins_memos=ins_memos,
        verify_analyses=verify_analyses,
        vectorize=vectorize,
        vectorize_fast_math=vectorize_fast_math,
    )
    sink = (lambda _fn, sid, locs: stackmaps_out.__setitem__(sid, locs)) if stackmaps_out is not None else None
    out = io.StringIO()
    drv = _qbe_driver.Driver(
        target,
        out,
        options=opts,
        emit_state=emit_state,
        stackmap_sink=sink,
    )
    feed(drv)
    check.not_none(target.emitfin)(target, emit_state, out)
    return out.getvalue()


def _qbe_to_module(
        arch: str,
        feed: _Feed,
        *,
        trusted_ir: bool = False,
        fast: bool = False,
        cpu_caps: int | None = None,
        check_abort: ta.Callable[[], None] | None = None,
        stackmaps_out: StackMapsOut | None = None,
        ins_memos: InsMemos | None = None,
        verify_analyses: bool = False,
        vectorize: bool = False,
        vectorize_fast_math: bool = False,
) -> Module:
    from ..qbe import driver as _qbe_driver  # noqa: PLC0415
    from ..qbe.emit.asm import AsmOut  # noqa: PLC0415

    target, opts, emit_state = _compile_env(
        arch,
        False,
        trusted_ir=trusted_ir,
        fast=fast,
        cpu_caps=cpu_caps,
        ins_memos=ins_memos,
        verify_analyses=verify_analyses,
        vectorize=vectorize,
        vectorize_fast_math=vectorize_fast_math,
    )  # (comments are text only)
    sink = (lambda _fn, sid, locs: stackmaps_out.__setitem__(sid, locs)) if stackmaps_out is not None else None
    out = AsmOut(_asm_arch(arch))
    drv = _qbe_driver.Driver(
        target,
        None,
        asm=out,
        options=opts,
        emit_state=emit_state,
        stackmap_sink=sink,
        check_abort=check_abort,
    )
    feed(drv)
    if check_abort is not None:
        check_abort()
    return out.finish(target, emit_state, options=opts)


PAAL_DUMP_IL = (1 << 0)
PAAL_DUMP_ASM = (1 << 1)


def comments_enabled(diagnostics: diag.Diagnostics | None = None) -> bool:
    """
    The comments diagnostic (docs/47, `paal.diag`): annotate the emitted IL and asm - a function header, each bytecode
    instruction's offset, name and source line, the names of the addresses called. A diagnostics switch only: comments
    never change the code (they never enter qbe's IR; test_comments checks the machine code is byte-identical either
    way).
    """

    return (diagnostics if diagnostics is not None else diag.get()).comments


def assemble(
        fn: Function,
        arch: str = 'arm64',
        *,
        dump_level: int | None = None,
        via_text: bool = False,
        fast: bool = False,
        cpu_caps: int | None = None,
        check_abort: ta.Callable[[], None] | None = None,
        tsan: bool | None = None,
        asan: bool | None = None,
        stackmaps_out: StackMapsOut | None = None,
        stage: Stage | None = None,
        ins_memos: InsMemos | None = None,
        diagnostics: diag.Diagnostics | None = None,
        trusted_ir: bool = True,
        verify_analyses: bool = False,
        vectorize: bool = False,
        vectorize_fast_math: bool = False,
) -> bytes:
    """
    A MIR Function to self-contained machine code bytes (one .text, no relocations) for `arch`. In-process, qbe is
    handed the function directly (`function_to_code`); a worker subprocess is sent binary IL records (`render_records`
    -> `records_to_code`). `via_text` sends it through both text frontends instead - the IL text and qbe's parser, the
    asm text and asm's text frontend - as the `il_text` and `asm_text` diagnostics do one each, and a dump of the asm
    goes through the asm text. The code is the same every way (docs/56, docs/57).
    """

    if asan is None:
        asan = asan_addrs() is not None
    if asan:
        fn = instrument_asan(fn)

    if tsan is None:
        tsan = tsan_addrs() is not None
    if tsan:
        fn = instrument_tsan(fn)

    d = diagnostics if diagnostics is not None else diag.get()
    if dump_level is None:
        dump_level = (PAAL_DUMP_IL if d.dump_il else 0) | (PAAL_DUMP_ASM if d.dump_asm else 0)

    def dump(s: str) -> None:
        if (df := d.dump_file) is not None:
            with open(df, 'a') as f:
                print(s, file=f)
        else:
            print(s, file=sys.stderr)

    want_asm = bool(dump_level & PAAL_DUMP_ASM)
    asm_text = want_asm or via_text or d.asm_text
    comments = bool(fn.meta.get('comments'))
    eff_stage = stage
    if (
        eff_stage is not None and
        hasattr(eff_stage, 'run_mir') and
        not (via_text or d.il_text or (dump_level & PAAL_DUMP_IL))
    ):
        res_mir = eff_stage.run_mir(
            fn,
            arch,
            comments=comments,
            want_asm=asm_text,
            fast=fast,
            cpu_caps=cpu_caps,
            vectorize=vectorize,
            vectorize_fast_math=vectorize_fast_math,
        )
        if res_mir is not None:
            if stackmaps_out is not None and res_mir.stackmaps:
                from ..qbe.lite.types import StackMapLoc  # noqa: PLC0415
                for sid, locs_t in res_mir.stackmaps.items():
                    stackmaps_out[sid] = tuple(StackMapLoc(k, v, c) for k, v, c in locs_t)
            if want_asm and (res_asm := res_mir.asm) is not None:
                dump(res_asm)
            return res_mir.data
        eff_stage = None

    if via_text or d.il_text:
        il = render_function(fn)
        if dump_level & PAAL_DUMP_IL:
            dump(il)
        if asm_text:
            res = assemble_asm(
                qbe_to_asm(
                    il,
                    arch,
                    comments=comments,
                    fast=fast,
                    cpu_caps=cpu_caps,
                    stackmaps_out=stackmaps_out,
                    ins_memos=ins_memos,
                    verify_analyses=verify_analyses,
                    vectorize=vectorize,
                    vectorize_fast_math=vectorize_fast_math,
                ),
                arch,
                want_asm=True,
            )
        else:
            res = StageResult(
                qbe_to_code(
                    il,
                    arch,
                    fast=fast,
                    cpu_caps=cpu_caps,
                    stackmaps_out=stackmaps_out,
                    ins_memos=ins_memos,
                    verify_analyses=verify_analyses,
                    vectorize=vectorize,
                    vectorize_fast_math=vectorize_fast_math,
                ),
                None,
            )

    elif eff_stage is not None:
        records = render_records(fn)
        if dump_level & PAAL_DUMP_IL:
            from ..qbe.frontend import il as _qbe_il  # noqa: PLC0415
            dump(_qbe_il.render(records))
        res = eff_stage.run(
            records,
            arch,
            comments=comments,
            want_asm=asm_text,
            fast=fast,
            cpu_caps=cpu_caps,
            vectorize=vectorize,
            vectorize_fast_math=vectorize_fast_math,
        )
        if stackmaps_out is not None and res.stackmaps:
            from ..qbe.lite.types import StackMapLoc  # noqa: PLC0415
            for sid, locs_t in res.stackmaps.items():
                stackmaps_out[sid] = tuple(StackMapLoc(k, v, c) for k, v, c in locs_t)

    elif dump_level & PAAL_DUMP_IL:
        records = render_records(fn)
        from ..qbe.frontend import il as _qbe_il  # noqa: PLC0415
        # (what qbe was given: the parser reads this text back to the same records)
        dump(_qbe_il.render(records))
        if asm_text:
            res = assemble_asm(
                records_to_asm(
                    records,
                    arch,
                    comments=comments,
                    fast=fast,
                    cpu_caps=cpu_caps,
                    stackmaps_out=stackmaps_out,
                    ins_memos=ins_memos,
                    trusted_ir=trusted_ir,
                    verify_analyses=verify_analyses,
                    vectorize=vectorize,
                    vectorize_fast_math=vectorize_fast_math,
                ),
                arch,
                want_asm=True,
            )
        else:
            res = StageResult(
                records_to_code(
                    records,
                    arch,
                    fast=fast,
                    cpu_caps=cpu_caps,
                    check_abort=check_abort,
                    stackmaps_out=stackmaps_out,
                    ins_memos=ins_memos,
                    trusted_ir=trusted_ir,
                    verify_analyses=verify_analyses,
                    vectorize=vectorize,
                    vectorize_fast_math=vectorize_fast_math,
                ),
                None,
            )

    elif asm_text:
        res = assemble_asm(
            function_to_asm(
                fn,
                arch,
                comments=comments,
                fast=fast,
                cpu_caps=cpu_caps,
                stackmaps_out=stackmaps_out,
                ins_memos=ins_memos,
                trusted_ir=trusted_ir,
                verify_analyses=verify_analyses,
                vectorize=vectorize,
                vectorize_fast_math=vectorize_fast_math,
            ),
            arch,
            want_asm=True,
        )

    else:
        res = StageResult(
            function_to_code(
                fn,
                arch,
                fast=fast,
                cpu_caps=cpu_caps,
                check_abort=check_abort,
                stackmaps_out=stackmaps_out,
                ins_memos=ins_memos,
                trusted_ir=trusted_ir,
                verify_analyses=verify_analyses,
                vectorize=vectorize,
                vectorize_fast_math=vectorize_fast_math,
            ),
            None,
        )

    if want_asm and (res_asm := res.asm) is not None:
        dump(res_asm)
    return res.data
