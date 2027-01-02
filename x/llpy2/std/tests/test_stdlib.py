"""
End-to-end tests for the Pythonic native standard library (`Str`, `StrBuf`, `File`, `OsError`, `SpinMutex`,
`OsThread`, `HashMap.get`) covering pure-Python Mini-Miri simulation, standalone native ELF64 binaries,
zero-cost `raise`/`try`/`except`, automatic RAII cleanup, POSIX file IO, multi-threaded synchronization,
and compile-time ownership/borrow/error checking.
"""
import subprocess
from pathlib import Path

import pytest

from paal.tools.c.probe import HostToolchainProber

from ...backends import Llpy2Simulator
from ...decls import cast
from ...decls import cstr
from ...decls import fn
from ...decls import global_var
from ...driver import Llpy2Compiler
from ...errors import BorrowError
from ...errors import OwnershipError
from ...errors import SemaError
from ...types import ConstPtr
from ...types import Ptr
from ...types import c_char
from ...types import i32
from ...types import i64
from ...types import struct
from ...types import u8
from ...types import u64
from ...types import void
from ..hashmap import HashMap
from ..io import File
from ..io import OsError
from ..str import Str
from ..str import StrBuf
from ..sync import OsThread
from ..sync import SpinMutex


##
# 1. `Str` + `StrBuf` + `HashMap.get` (`T | None` narrowing + automatic RAII cleanup!) differential test.


@fn(export=True, name='str_workload')
def str_workload() -> i32:
    sb = StrBuf.new()  # Automatically freed on every exit path!
    sb.push_cstr(cstr('val='))
    sb.push_i64(-123456)
    sb.push_cstr(cstr(',zero='))
    sb.push_i64(0)
    sb.push_byte(u8(33))

    view = sb.as_str()
    expected = Str.from_cstr(cstr('val=-123456,zero=0!'))
    if not view.eq(expected):
        return 1

    if not view.starts_with(Str.from_cstr(cstr('val=-123'))):
        return 2

    comma_idx = view.find_byte(u8(44))  # type: i64 | None
    if comma_idx is None:
        return 3

    # `comma_idx` is automatically narrowed to `i64` here!
    if comma_idx != 11:
        return 4

    if view.find_byte(u8(63)) is not None:  # '?' not present
        return 5

    tail = view.sub(comma_idx + 1, view.len())
    if not tail.eq(Str.from_cstr(cstr('zero=0!'))):
        return 6

    # `view` and `tail` are dead here (NLL!) -> mutating `sb` is now valid!
    sb.clear()
    sb.push_i64(9876543210)
    if not sb.as_str().eq(Str.from_cstr(cstr('9876543210'))):
        return 7

    # Also verify generic `HashMap[K, V].get(key) -> V | None` with automatic cleanup!
    hm = HashMap[u64, i64].new(16)
    hm.put(u64(42), 1337)
    got = hm.get(u64(42))
    if got is None or got != 1337:
        return 8
    if hm.get(u64(99)) is not None:
        return 9

    return 0


@fn(export=True, name='main')
def str_main() -> i32:
    return str_workload()


def test_str_and_strbuf_differential(tmp_path: Path) -> None:
    sim = Llpy2Simulator(functions=(str_workload,))
    assert sim.call(str_workload) == 0

    bundle = HostToolchainProber().probe()
    compiler = Llpy2Compiler()
    _, linked = compiler.build_executable(
        module_name='llpy2_str_test',
        bundle=bundle,
        functions=(str_workload, str_main),
    )

    exe = tmp_path / 'llpy2_str_test'
    exe.write_bytes(linked.data)
    exe.chmod(0o700)
    proc = subprocess.run([str(exe)], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f'str binary failed ({proc.returncode}): {proc.stderr}'


##
# 2. Standalone native binary: POSIX `File` + `OsError` + `StrBuf` + `SpinMutex` + 4 `OsThread` workers!


@struct
class SharedCounter:
    lock: SpinMutex
    value: i64


_g_shared = global_var('_g_shared', SharedCounter)


@fn(export=False)
def _thread_worker(arg: Ptr[void]) -> Ptr[void]:
    iters: i64 = i64(cast(i64, arg))
    for _ in range(iters):
        with _g_shared.lock.lock():
            _g_shared.value += 1

    return cast(Ptr[void], 0)


@fn(export=True, name='main')
def file_and_threads_main(argc: i32, argv: Ptr[ConstPtr[c_char]]) -> i32:
    if argc < 2:
        return 1

    out_path = argv[1]

    # A. Spawn 4 real OS threads sharing `_g_shared` guarded by `SpinMutex` + affine `SpinGuard`.
    # If any spawn raises `OsError`, previously spawned threads are automatically joined during unwind!
    _g_shared.value = 0
    try:
        t0 = OsThread.spawn(_thread_worker, cast(Ptr[void], 2500))
        t1 = OsThread.spawn(_thread_worker, cast(Ptr[void], 2500))
        t2 = OsThread.spawn(_thread_worker, cast(Ptr[void], 2500))
        t3 = OsThread.spawn(_thread_worker, cast(Ptr[void], 2500))
        _ = t0.join()
        _ = t1.join()
        _ = t2.join()
        _ = t3.join()
    except OsError:
        return 2

    if _g_shared.value != 10000:
        return 10

    # B. Format the synchronized result into a `StrBuf` (auto-freed!) and write it via affine `File`.
    out_buf = StrBuf.new()
    out_buf.push_cstr(cstr('THREADS_SUM='))
    out_buf.push_i64(_g_shared.value)
    out_buf.push_byte(u8(10))

    try:
        with File.create(out_path) as wf:
            _ = wf.write_str(out_buf.as_str())
    except OsError:
        return 12

    # C. Re-open read-only via `File.open_read`, read all bytes into `StrBuf`, and verify!
    read_buf = StrBuf.new()
    try:
        rf = File.open_read(out_path)  # Automatically closed on `try` block exit!
        _ = rf.read_all(read_buf)
    except OsError:
        return 14

    if not read_buf.as_str().eq(Str.from_cstr(cstr('THREADS_SUM=10000\n'))):
        return 15

    # D. Verify opening a missing path raises `OsError` with negative status code.
    try:
        _ = File.open_read(cstr('/nonexistent/llpy2/path/should_fail.txt'))
        return 16
    except OsError as e:
        if e.code >= 0:
            return 17

    return 0


def test_file_and_multithreaded_spinmutex_native_binary(tmp_path: Path) -> None:
    bundle = HostToolchainProber().probe()
    compiler = Llpy2Compiler()
    _, linked = compiler.build_executable(
        module_name='llpy2_file_threads_app',
        bundle=bundle,
        structs=(SharedCounter,),
        globals_=(_g_shared,),
        functions=(_thread_worker, file_and_threads_main),
        libraries=('c', 'pthread'),
    )

    exe = tmp_path / 'llpy2_file_threads_app'
    exe.write_bytes(linked.data)
    exe.chmod(0o700)

    out_file = tmp_path / 'result.txt'
    proc = subprocess.run([str(exe), str(out_file)], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f'file/threads binary failed ({proc.returncode}): {proc.stderr}'
    assert out_file.read_text(encoding='utf-8') == 'THREADS_SUM=10000\n'


##
# 3. Compile-time ownership, error checking, and NLL borrow safety on `StrBuf`, `File`, and `OsThread`.


@fn(export=False)
def _bad_strbuf_mutate_while_str_borrowed() -> i64:
    sb = StrBuf.new()
    sb.push_cstr(cstr('hello'))
    s = sb.as_str()
    sb.push_cstr(cstr(' world'))
    return s.len()


@fn(export=False)
def _bad_unhandled_file_error() -> i32:
    f = File.open_read(cstr('/dev/null'))
    return f.fd()


@fn(export=False)
def _bad_thread_double_join() -> i32:
    try:
        th = OsThread.spawn(_thread_worker, cast(Ptr[void], 1))
        _ = th.join()
        _ = th.join()
    except OsError as e:
        return e.code

    return 0


def test_stdlib_ownership_and_borrow_checks() -> None:
    compiler = Llpy2Compiler(check_ownership=True)

    with pytest.raises(BorrowError, match='still borrowed'):
        compiler.build_sema(module_name='s1', functions=(_bad_strbuf_mutate_while_str_borrowed,))

    with pytest.raises(SemaError, match='unhandled error'):
        compiler.build_sema(module_name='s2', functions=(_bad_unhandled_file_error,))

    with pytest.raises(OwnershipError, match='consumed'):
        compiler.build_sema(
            module_name='s3',
            structs=(SharedCounter,),
            globals_=(_g_shared,),
            functions=(_thread_worker, _bad_thread_double_join),
        )
