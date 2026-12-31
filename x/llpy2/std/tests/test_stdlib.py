"""
End-to-end tests for the Go-like native standard library (`Str`, `StrBuf`, `File`, `SpinMutex`, `OsThread`)
covering pure-Python Mini-Miri simulation, standalone native ELF64 binaries, POSIX file IO, multi-threaded
synchronization, and compile-time ownership/borrow checking.
"""
import subprocess
from pathlib import Path

import pytest

from paal.tools.c.probe import HostToolchainProber

from ...backends import Llpy2Simulator
from ...decls import cast
from ...decls import cstr
from ...decls import drop
from ...decls import fn
from ...decls import global_var
from ...decls import move
from ...driver import Llpy2Compiler
from ...errors import BorrowError
from ...errors import OwnershipError
from ...types import ConstPtr
from ...types import Ptr
from ...types import c_char
from ...types import i32
from ...types import i64
from ...types import struct
from ...types import u8
from ...types import void
from ..io import File
from ..option import Option
from ..result import Result
from ..str import Str
from ..str import StrBuf
from ..sync import OsThread
from ..sync import SpinMutex


##
# 1. `Str` + `StrBuf` differential test (Mini-Miri Simulator + AOT ELF64).


@fn(export=True, name='str_workload')
def str_workload() -> i32:
    with StrBuf.new() as sb:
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

        pos_opt = view.find_byte(u8(44))  # ','
        comma_idx: i64 = -1
        match pos_opt:
            case Option.SOME(idx):
                comma_idx = idx

            case Option.NONE():
                return 3

        if comma_idx != 11:
            return 4

        tail = view.sub(comma_idx + 1, view.len())
        if not tail.eq(Str.from_cstr(cstr('zero=0!'))):
            return 5

        # `view` and `tail` are dead here (NLL!) -> mutating `sb` is now valid!
        sb.clear()
        sb.push_i64(9876543210)
        if not sb.as_str().eq(Str.from_cstr(cstr('9876543210'))):
            return 6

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
# 2. Standalone Go-like native binary: POSIX `File` + `StrBuf` + `SpinMutex` + 4 `OsThread` workers!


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
    # Every spawned thread handle is unconditionally joined before checking errors (enforced by OwnershipChecker!).
    _g_shared.value = 0
    t0_res = OsThread.spawn(_thread_worker, cast(Ptr[void], 2500))
    t1_res = OsThread.spawn(_thread_worker, cast(Ptr[void], 2500))
    t2_res = OsThread.spawn(_thread_worker, cast(Ptr[void], 2500))
    t3_res = OsThread.spawn(_thread_worker, cast(Ptr[void], 2500))
    thread_err: i32 = 0

    match move(t0_res):
        case Result.OK(th0):
            j0 = th0.join()
            if j0.is_err():
                thread_err = 2

        case Result.ERR(_):
            thread_err = 3

    match move(t1_res):
        case Result.OK(th1):
            j1 = th1.join()
            if j1.is_err():
                thread_err = 4

        case Result.ERR(_):
            thread_err = 5

    match move(t2_res):
        case Result.OK(th2):
            j2 = th2.join()
            if j2.is_err():
                thread_err = 6

        case Result.ERR(_):
            thread_err = 7

    match move(t3_res):
        case Result.OK(th3):
            j3 = th3.join()
            if j3.is_err():
                thread_err = 8

        case Result.ERR(_):
            thread_err = 9

    if thread_err != 0:
        return thread_err

    if _g_shared.value != 10000:
        return 10

    # B. Format the synchronized result into a `StrBuf` and write it via affine `File`.
    with StrBuf.new() as out_buf:
        out_buf.push_cstr(cstr('THREADS_SUM='))
        out_buf.push_i64(_g_shared.value)
        out_buf.push_byte(u8(10))

        create_res = File.create(out_path)
        match move(create_res):
            case Result.OK(f):
                with move(f) as wf:
                    w_res = wf.write_str(out_buf.as_str())
                    if w_res.is_err():
                        return 11

            case Result.ERR(_):
                return 12

    # C. Re-open the file read-only via `File.open_read`, read all bytes into `StrBuf`, and verify!
    with StrBuf.new() as read_buf:
        open_res = File.open_read(out_path)
        match move(open_res):
            case Result.OK(rf_raw):
                with move(rf_raw) as rf:
                    r_res = rf.read_all(read_buf)
                    if r_res.is_err():
                        return 13

            case Result.ERR(_):
                return 14

        if not read_buf.as_str().eq(Str.from_cstr(cstr('THREADS_SUM=10000\n'))):
            return 15

    # D. Verify opening a missing path cleanly returns `Result.ERR`.
    missing_res = File.open_read(cstr('/nonexistent/llpy2/path/should_fail.txt'))
    match move(missing_res):
        case Result.OK(unexpected_f):
            drop(unexpected_f)
            return 16

        case Result.ERR(rc):
            if rc >= 0:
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
# 3. Compile-time ownership & NLL borrow safety on `StrBuf`, `File`, and `OsThread`.


@fn(export=False)
def _bad_strbuf_mutate_while_str_borrowed() -> i64:
    with StrBuf.new() as sb:
        sb.push_cstr(cstr('hello'))
        s = sb.as_str()
        sb.push_cstr(cstr(' world'))
        return s.len()


@fn(export=False)
def _bad_file_result_leak() -> i32:
    res = File.open_read(cstr('/dev/null'))
    return 1 if res.is_ok() else 0


@fn(export=False)
def _bad_thread_double_join() -> i32:
    res = OsThread.spawn(_thread_worker, cast(Ptr[void], 1))
    match move(res):
        case Result.OK(th):
            _ = th.join()
            _ = th.join()

        case Result.ERR(rc):
            return rc

    return 0


def test_stdlib_ownership_and_borrow_checks() -> None:
    compiler = Llpy2Compiler(check_ownership=True)

    with pytest.raises(BorrowError, match='still borrowed'):
        compiler.build_sema(module_name='s1', functions=(_bad_strbuf_mutate_while_str_borrowed,))

    with pytest.raises(OwnershipError, match='leaves scope'):
        compiler.build_sema(module_name='s2', functions=(_bad_file_result_leak,))

    with pytest.raises(OwnershipError, match='consumed'):
        compiler.build_sema(
            module_name='s3',
            structs=(SharedCounter,),
            globals_=(_g_shared,),
            functions=(_thread_worker, _bad_thread_double_join),
        )
