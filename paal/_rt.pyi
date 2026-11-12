# ruff: noqa: I001
import types
import typing as ta


##
# codememory


class CodeMemory:
    def __init__(self, size: int) -> None: ...

    @property
    def addr(self) -> int: ...

    @property
    def size(self) -> int: ...

    @property
    def executable(self) -> bool: ...

    def write(self, offset: int, data: ta.Any) -> None: ...

    def make_executable(self) -> None: ...


##
# rt


def get_build_info() -> dict[str, ta.Any]: ...


def get_long_layout() -> dict[str, int]: ...


def get_float_layout() -> dict[str, int]: ...


def get_type_layout() -> dict[str, int]: ...


def get_object_layout() -> dict[str, int]: ...


def get_deopt_sentinel() -> int: ...


def get_member_offset(descr: object) -> int: ...


def install(*, threshold: int = 10, call_stats: bool = False) -> None: ...


def uninstall() -> None: ...


def is_installed() -> bool: ...


def get_code_state(code: types.CodeType) -> dict[str, ta.Any]: ...
def code_state_addr(code: types.CodeType, /) -> int: ...


def set_diagnostics(*, attr_misses: bool = False) -> None: ...


def get_attr_misses(reset: bool = False) -> dict[tuple[types.CodeType, int], int]: ...
def get_generic_ops(reset: bool = False) -> dict[tuple[types.CodeType, int], int]: ...
def plan_ctor_alloc(cls: object, /) -> bool: ...


# is this type, at its current version, in isinstance's negative-answer table (docs/55)?
def plain_class_cached(type_: type, /) -> bool: ...


def get_code_info(code: types.CodeType) -> dict[str, ta.Any]: ...


def disable_code(code: types.CodeType) -> None: ...


def enqueue_compile_request(code: types.CodeType) -> bool: ...


def request_tier_up(code: types.CodeType) -> bool: ...


def take_compile_request(timeout: float | None = None) -> types.CodeType | None: ...


def mark_failed(code: types.CodeType, reason: ta.Any = None) -> None: ...


def attach_code(
        code: types.CodeType,
        mem: CodeMemory,
        entry_offset: int,
        metadata: ta.Any = None,
        tier_up_threshold: int = 0,
        run_under_monitoring: bool = False,
) -> None: ...


def set_thread_disabled(disabled: bool) -> None: ...


def call_u64_func(addr: int) -> int: ...


##
# helpers


def get_helper_addrs() -> dict[str, int]: ...


def plan_instance_attr(
    type_: type, name: str, /,
) -> tuple[int, int, int] | tuple[int, int, int, object, int, int] | None: ...


def plan_class_attr(cls: type, name: str, /) -> tuple[int, int, object, int] | None: ...


def plan_instance_method(type_: type, name: str, /) -> tuple[object, int, int, int] | None: ...


def plan_class_value(type_: type, name: str, /) -> tuple[int, int, int, object] | None: ...


def has_generic_getattr(type_: type, /) -> bool: ...


def get_compile_queue_length() -> int: ...


def get_frame_stack(frame: types.FrameType, /) -> tuple[int, ...]: ...


def plan_slot_attr(type_: type, name: str, /) -> tuple[int, int] | None: ...


def plan_tuple_field(type_: type, name: str, /) -> tuple[int, int] | None: ...


def type_version(type_: type, /) -> int: ...


def live_types() -> dict[int, type]: ...


def plan_field_store(type_: type, name: str, via_object_setattr: bool, /) -> tuple[str, int, int] | None: ...


def plan_store_attr(type_: type, name: str, /) -> tuple[str, int, int] | None: ...


# watched global cells (docs/55): a zeroed block of cell words (released: out of the watch registry, then freed), and
# whether this interpreter has a dict watcher id for them
def global_cells_alloc(nbytes: int, /) -> int: ...
def global_cells_release(addr: int, nbytes: int, /) -> None: ...
def global_watch_available() -> bool: ...


# the code arena (docs/56): whether code is installed by forced writes (None before the first allocation), how many
# 2 MB chunks it has and how much of them is allocated
def code_arena_stats() -> dict[str, ta.Any]: ...
