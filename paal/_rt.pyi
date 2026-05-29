import types
import typing as ta


##


class CodeMemory:
    def __init__(self, size: int) -> None: ...

    @property
    def addr(self) -> int: ...

    @property
    def size(self) -> int: ...

    @property
    def executable(self) -> bool: ...

    def write(self, offset: int, data: ta.Buffer) -> None: ...

    def make_executable(self) -> None: ...


##


def get_build_info() -> dict[str, object]: ...


def install(*, threshold: int = 10) -> None: ...


def uninstall() -> None: ...


def is_installed() -> bool: ...


def get_code_state(code: types.CodeType) -> dict[str, object]: ...


def get_code_info(code: types.CodeType) -> dict[str, object]: ...


def disable_code(code: types.CodeType) -> None: ...


def enqueue_compile_request(code: types.CodeType) -> bool: ...


def take_compile_request(timeout: float | None = None) -> types.CodeType | None: ...


def mark_failed(code: types.CodeType, reason: object = None) -> None: ...


def set_thread_disabled(disabled: bool) -> None: ...


def call_u64_func(addr: int) -> int: ...
