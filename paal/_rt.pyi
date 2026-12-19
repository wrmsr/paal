# ruff: noqa: I001
import types
import typing as ta
import weakref


##
# codememory


class CodeMemory:
    def __init__(self, size: int, pool: str = 'optimized') -> None: ...

    @property
    def addr(self) -> int: ...

    @property
    def size(self) -> int: ...

    @property
    def map_size(self) -> int: ...

    @property
    def pool(self) -> str: ...

    @property
    def executable(self) -> bool: ...

    def write(self, offset: int, data: ta.Any) -> None: ...

    def make_executable(self) -> None: ...


class RawWords:
    def __init__(self, nwords: int) -> None: ...

    @property
    def addr(self) -> int: ...

    @property
    def nwords(self) -> int: ...

    def write_u64(self, index: int, value: int, /) -> None: ...

    def read_u64(self, index: int, /) -> int: ...

    def write_bytes(self, offset: int, data: bytes | bytearray, /) -> None: ...

    def read_bytes(self, offset: int, length: int, /) -> bytes: ...

    def adopt_clean(self) -> RawWords: ...


class ProfileStore:
    def __init__(self) -> None: ...

    @property
    def has_entries(self) -> bool: ...

    def words(self, probe: str, offset: int, count: int, /) -> int: ...

    def read(self, probe: str, offset: int, /) -> tuple[int, ...] | None: ...

    def read_bytes(self, probe: str, offset: int, /) -> bytes | None: ...

    def address_and_count(self, probe: str, offset: int, /) -> tuple[int, int]: ...

    def offsets(self, probe: str, /) -> list[int]: ...

    def merge_miss(self, miss_store: ProfileStore, probe: str, offset: int, /) -> bool: ...

    def pin(self, obj: object, /) -> None: ...

    def __len__(self) -> int: ...


def drain_thread_freelists(disable: bool = False, max_wait_ms: int = 0, /) -> None: ...


def code_arena_stats() -> dict[str, ta.Any]: ...


def set_poison_freed_code(enabled: bool, /) -> bool: ...


def reclaim_code_memory(
        *,
        force_poll: bool = True,
        release_reserve: bool = False,
) -> dict[str, int]: ...


def set_code_budget(
        *,
        max_code_bytes: int = 0,
        high_watermark_bytes: int = 0,
        low_watermark_bytes: int = 0,
        evict_idle_ns: int = 0,
) -> dict[str, ta.Any]: ...


def sweep_code_cache(*, force: bool = False) -> list[types.CodeType]: ...


##
# layouts & introspection


def get_build_info() -> dict[str, ta.Any]: ...


def get_tsan_addrs() -> dict[str, int] | None: ...


def get_asan_addrs() -> dict[str, int] | None: ...


def get_long_layout() -> dict[str, int]: ...


def get_float_layout() -> dict[str, int]: ...


def get_type_layout() -> dict[str, int]: ...


def get_object_layout() -> dict[str, int]: ...


def get_ll_layout() -> dict[str, int]: ...


def get_entry_layout() -> dict[str, int]: ...


def get_rote_layout() -> dict[str, int]: ...


def get_code_bytes(code: types.CodeType, /) -> bytes: ...


def get_bytecode_copies(code: types.CodeType, include_caches: bool = ..., /) -> list[bytes]: ...


def get_deopt_sentinel() -> int: ...


def get_yield_tags() -> tuple[int, int]: ...


def get_code_info(code: types.CodeType) -> dict[str, ta.Any]: ...


def get_frame_stack(frame: types.FrameType, /) -> tuple[int, ...]: ...


##
# session lifecycle, hookless mode & compile queue


def install(
        *,
        threshold: int = 10,
        call_stats: bool = False,
        fresh: bool = False,
        hookless: bool = False,
        monitoring_disable: object = None,
        storm_window_ns: int = ...,
        self_threshold: int = 200,
        self_prefixes: ta.Sequence[str] | None = None,
        self_interleave: int = 0,
        self_max_bytecode: int = 4096,
        max_code_bytes: int = 0,
        high_watermark_bytes: int = 0,
        low_watermark_bytes: int = 0,
        evict_idle_ns: int = 0,
        sync_callback: ta.Callable[[], None] | None = None,
) -> None: ...


def uninstall() -> None: ...


def is_installed() -> bool: ...


def set_thread_disabled(disabled: bool) -> None: ...


def is_thread_disabled() -> bool: ...


def set_thread_self_accel(enabled: bool) -> None: ...


def entry_mode() -> str | None: ...


def has_vectorcall_entry(func: ta.Callable[..., ta.Any], /) -> bool: ...


def hookless_start(code: types.CodeType, offset: int, /) -> object: ...


def swap_vectorcalls() -> int: ...


def pending_swaps() -> int: ...


def get_code_state(code: types.CodeType) -> dict[str, ta.Any]: ...


def code_state_addr(code: types.CodeType, /) -> int: ...


def disable_code(code: types.CodeType) -> None: ...


def enqueue_compile_request(code: types.CodeType) -> bool: ...


def get_compile_queue_length() -> int: ...


def get_queue_stats() -> dict[str, int]: ...


def request_tier_up(code: types.CodeType) -> bool: ...


def arm_tier_up(code: types.CodeType, threshold: int, /) -> bool: ...


def take_compile_request(timeout: float | None = None) -> types.CodeType | None: ...


def take_compile_request_with_origin() -> tuple[
        types.CodeType,
        weakref.ref[types.FunctionType] | None,
        int,
        int,
] | None: ...


def take_compile_request_for_worker() -> tuple[
        types.CodeType,
        weakref.ref[types.FunctionType] | None,
        int,
        int,
        bool,
] | None: ...


def finish_compile_request(code: types.CodeType, /) -> None: ...


def mark_failed(code: types.CodeType, reason: ta.Any = None) -> None: ...


def attach_code(
        code: types.CodeType,
        mem: CodeMemory,
        entry_offset: int,
        metadata: ta.Any = None,
        tier_up_threshold: int = 0,
        run_under_monitoring: bool = False,
        dep_valid_addr: int = 0,
        deopt_bytes: int = 0,
) -> None: ...


def set_direct_entry(code: types.CodeType, addr: int, /) -> bool: ...


def set_frameless_entry(code: types.CodeType, addr: int, /) -> bool: ...


def state_frameless_status(state_addr: int, /) -> int: ...


def set_unboxed_entry(code: types.CodeType, addr: int, sig: int, /) -> bool: ...


def state_unboxed_sig(state_addr: int, /) -> int: ...


def direct_entry_facts(code: types.CodeType, /) -> dict[str, ta.Any]: ...


##
# diagnostics, ABC setup, global cells & noted types


def set_diagnostics(*, attr_misses: bool = False) -> None: ...


def get_attr_misses(reset: bool = False) -> dict[tuple[types.CodeType, int], int]: ...


def abc_setup(
        meta: type,
        version: int,
        check: object,
        abc_module: object,
        data_type: type,
        token: int,
        /,
) -> bool: ...


def abc_counter_addr() -> int: ...


def sga_setup(sga_type: type, version: int, /) -> bool: ...


def sga_origin_layout() -> tuple[int, int, int] | None: ...


def partial_setup(partial_type: type, /) -> bool: ...


def global_cells_alloc(nbytes: int, /) -> int: ...


def global_cells_release(addr: int, nbytes: int, /) -> None: ...


def global_watch_available() -> bool: ...


def deps_alloc() -> int: ...


def deps_release(addr: int, /) -> None: ...


def deps_watch_global(
        addr: int,
        globals_: dict,
        builtins_: dict,
        name: str,
        expected: object,
        /,
) -> bool: ...


def deps_watch_type(addr: int, cls: type, version: int, /) -> bool: ...


def deps_watch_func(
        addr: int,
        func: types.FunctionType,
        code: types.CodeType,
        defaults: tuple | None,
        kwdefaults: dict | None,
        version: int,
        /,
) -> bool: ...


def deps_is_valid(addr: int, /) -> bool: ...


def noted_type(addr: int) -> type | None: ...


def note_type(tp: type) -> None: ...


def settle_noted_types() -> None: ...


def noted_types_count() -> int: ...


def atomic_read_u64(addr: int, /) -> int: ...


def atomic_write_u64(addr: int, value: int, /) -> None: ...


##
# plans (plans.cc)


def has_generic_getattr(type_: type, /) -> bool: ...


def type_version(type_: type, /) -> int: ...


def type_keys_overflowed(type_: type, /) -> bool: ...


def type_inline_keys(type_: type, /) -> tuple[str, ...] | None: ...


def code_version(code: types.CodeType, /) -> int: ...


def plan_instance_attr(
        type_: type,
        name: str,
        /,
) -> tuple[int, int, int] | tuple[int, int, int, object, int, int] | None: ...


def plan_class_attr(cls: type, name: str, /) -> tuple[int, int, object, int] | None: ...


@ta.overload
def plan_instance_method(type_: type, name: str, /) -> tuple[object, int, int, int] | None: ...


@ta.overload
def plan_instance_method(
        type_: type,
        name: str,
        allow_classmethod: ta.Literal[True],
        /,
) -> tuple[object, int, int, int, bool] | None: ...


@ta.overload
def plan_class_value(type_: type, name: str, /) -> tuple[int, int, int, object] | None: ...


@ta.overload
def plan_class_value(
        type_: type,
        name: str,
        allow_mutable: ta.Literal[True],
        /,
) -> tuple[int, int, int, object, int] | None: ...


def plan_slot_attr(type_: type, name: str, /) -> tuple[int, int] | None: ...


def plan_member_attr(type_: type, name: str, /) -> tuple[int, int, str] | None: ...


def plan_getset_attr(type_: type, name: str, /) -> tuple[int, int, int] | None: ...


def plan_tuple_field(type_: type, name: str, /) -> tuple[int, int] | None: ...


def plan_own_value(type_: type, name: str, /) -> tuple[int, int, int] | None: ...


def plan_store_attr(type_: type, name: str, /) -> tuple[str, int, int] | None: ...


def plan_field_store(
        type_: type,
        name: str,
        via_object_setattr: bool,
        /,
) -> tuple[str, int, int] | None: ...


def plan_member_store(
        type_: type,
        name: str,
        via_object_setattr: bool,
        /,
) -> tuple[int, int, str] | None: ...


def plan_ctor_alloc(cls: object, /) -> bool: ...


def plan_list_subclass_alloc(cls: object, /) -> bool: ...


def immutable_vectorcall(obj: object, /) -> int: ...


##
# struct type factory & mmap VA arena cage (structs.cc, arena.cc)


_P = ta.ParamSpec('_P')
_T = ta.TypeVar('_T')


class Arena:
    def __init__(self) -> None: ...

    def alloc(self, cls: ta.Callable[_P, _T], /, *args: _P.args, **kwargs: _P.kwargs) -> _T: ...

    def close(self) -> None: ...

    @property
    def closed(self) -> bool: ...

    def stats(self) -> dict[str, int]: ...

    def __enter__(self) -> ta.Self: ...

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> ta.Literal[False]: ...


def make_struct_type(
        name: str,
        bases: tuple[type, ...],
        metaclass: type | None,
        members: ta.Sequence[tuple[str, str]],
        /,
        *,
        no_gc: bool = False,
        weakref: bool = False,
        arena: bool = False,
) -> type: ...


def is_pod_struct_type(cls: object, /) -> bool: ...


def is_arena_struct_type(cls: object, /) -> bool: ...


def arena_cage_stats() -> dict[str, int]: ...


def arena_reclaim() -> int: ...


def arena_clear_list(lst: list[ta.Any], /) -> None: ...


##
# helpers & low-level testing


def get_helper_addrs() -> dict[str, int]: ...


def call_u64_func(addr: int) -> int: ...


def refresh_st_head(worker_count: int, /) -> bool: ...


def set_workers_busy(busy: bool, /) -> None: ...


##
# concurrent gc probes (internal, consumed only by paal.gc)


def gc_measure_stw(iters: int = 20, /) -> dict[str, ta.Any]: ...


def gc_snapshot(
        sample_user_type: type | None = None,
        deque_type: type | None = None,
        include_cycles: bool = True,
        max_foreign: int = 20,
        /,
) -> dict[str, ta.Any]: ...


def gc_bench_pin(
        root: ta.Any,
        mode: str,
        sample_user_type: type | None = None,
        batch_qsbr: int = 64,
        /,
) -> dict[str, int]: ...


def gc_inspect_refstate(objs: list[ta.Any], /) -> dict[str, int]: ...


def gc_bench_mutator_refops(objs: list[ta.Any], rounds: int, /) -> dict[str, int]: ...


def gc_qsbr_stats(stw: bool = False, /) -> dict[str, int]: ...


def gc_qsbr_hold(hold_ms: float, /) -> dict[str, int]: ...


def gc_symbol_recon() -> dict[str, int]: ...


def gc_concurrent_mark(
        root: ta.Any = None,
        sample_user_type: type | None = None,
        deque_type: type | None = None,
        batch_qsbr: int = 64,
        verify_stw: bool = False,
        /,
) -> dict[str, ta.Any]: ...


def gc_collect(
        sample_user_type: type | None = None,
        deque_type: type | None = None,
        batch_qsbr: int = 64,
        force_visit_objects: bool = False,
        /,
) -> dict[str, ta.Any]: ...
