import dis
import threading
import types
import typing as ta

from . import _rt
from .arch.arm64asm import Arm64Assembler
from .codeinfo import CodeInfo


CompiledCode: ta.TypeAlias = tuple[_rt.CodeMemory, ta.Mapping[str, ta.Any]]


##


def _const_return_index(code: types.CodeType) -> int | None:
    instrs = [
        instr
        for instr in dis.get_instructions(code)
        if instr.opname != 'RESUME'
    ]
    if len(instrs) != 2:
        return None
    if instrs[0].opname != 'LOAD_CONST':
        return None
    if instrs[1].opname != 'RETURN_VALUE':
        return None
    if not isinstance(instrs[0].arg, int):
        return None

    return instrs[0].arg


def _compile_const_return(ci: CodeInfo, const_index: int) -> CompiledCode | None:
    info = _rt.get_build_info()
    if info['machine'] != 'arm64':
        return None

    helpers = _rt.get_helper_addrs()

    asm = Arm64Assembler()
    asm.stp_pre(asm.X29, asm.X30, 31, -16)
    asm.mov_imm(asm.X2, const_index)
    asm.mov_imm(asm.X16, helpers['load_const_newref'])
    asm.blr(asm.X16)
    asm.ldp_post(asm.X29, asm.X30, 31, 16)
    asm.ret()
    code = asm.finish()

    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()

    metadata = {
        'kind': 'const_return',
        'const_index': const_index,
        'const': ci.consts[const_index],
    }
    return mem, metadata


def _compile_code(code: types.CodeType) -> CompiledCode | None:
    ci = CodeInfo.from_raw(_rt.get_code_info(code))

    const_index = _const_return_index(code)
    if const_index is not None:
        return _compile_const_return(ci, const_index)

    return None


##


class JitRuntime:
    def __init__(self) -> None:
        super().__init__()

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def _run(self) -> None:
        _rt.set_thread_disabled(True)
        try:
            while not self._stop_event.is_set():
                code = _rt.take_compile_request()
                if code is None:
                    self._stop_event.wait(0.01)
                    continue

                self._compile_one(code)
        finally:
            _rt.set_thread_disabled(False)

    def _compile_one(self, code: types.CodeType) -> None:
        compiled = _compile_code(code)
        if compiled is None:
            _rt.mark_failed(code, 'unsupported')
            return

        mem, metadata = compiled
        _rt.attach_code(code, mem, 0, metadata)

    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return

            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run,
                name='paal-jit',
                daemon=True,
            )
            self._thread.start()

    def shutdown(self) -> None:
        with self._lock:
            thread = self._thread
            self._thread = None

            self._stop_event.set()

        if thread is not None:
            thread.join(timeout=5.0)
            if thread.is_alive():
                raise RuntimeError('paal JIT thread did not stop')


_RUNTIME: JitRuntime = JitRuntime()


##


def start_runtime() -> None:
    _RUNTIME.start()


def shutdown_runtime() -> None:
    _RUNTIME.shutdown()
