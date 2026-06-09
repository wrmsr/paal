import sys
import time
import types

import paal
import paal._rt
from pyasm.arm64.assembler import Arm64Assembler


##


def test_import() -> None:
    info = paal._rt.get_build_info()

    assert info['python_version'].startswith('3.14')
    assert info['py_gil_disabled'] == (sys._is_gil_enabled() is False)
    assert info['platform'] in {'darwin', 'linux', 'unknown'}
    assert info['machine'] in {'arm64', 'amd64', 'unknown'}
    assert info['internal_api'] == 'cpython-3.14'


def test_install_delegates() -> None:
    def f(a, b):
        return a + b

    assert not paal.is_installed()
    paal.install(threshold=100)
    try:
        assert paal.is_installed()
        assert f(1, 2) == 3
        assert f('a', 'b') == 'ab'
    finally:
        paal.shutdown()

    assert not paal.is_installed()


def test_code_state_counter() -> None:
    def f(a, b):
        return a + b

    paal.install(threshold=100)
    try:
        for _ in range(5):
            assert f(1, 2) == 3

        state = paal.get_code_state(f)
        assert state['counter'] >= 5
        assert state['disabled'] is False
        assert state['state'] == 'COUNTING'
    finally:
        paal.shutdown()


def test_code_info() -> None:
    def f(a, b):
        return a + b

    ci = paal.get_code_info(f)

    assert isinstance(ci, paal.CodeInfo)
    assert ci.code is f.__code__
    assert ci.argcount == 2
    assert ci.posonlyargcount == 0
    assert ci.kwonlyargcount == 0
    assert ci.nlocals >= 2
    assert ci.nlocalsplus >= ci.nlocals
    assert ci.stacksize >= 2
    assert isinstance(ci.flags, int)
    assert isinstance(ci.bytecode, bytes)
    assert ci.consts == f.__code__.co_consts
    assert ci.names == f.__code__.co_names
    assert ci.varnames[:2] == ('a', 'b')
    assert ci.cellvars == ()
    assert ci.freevars == ()
    assert ci.filename == f.__code__.co_filename
    assert ci.qualname == f.__code__.co_qualname
    assert ci.firstlineno == f.__code__.co_firstlineno
    assert ci.exceptiontable == f.__code__.co_exceptiontable


def test_code_info_accepts_code_object() -> None:
    code = (lambda x: x).__code__
    ci = paal.get_code_info(code)

    assert ci.code is code
    assert isinstance(ci.code, types.CodeType)


def test_code_memory_return_42() -> None:
    info = paal.get_build_info()
    if info['machine'] != 'arm64':
        return

    asm = Arm64Assembler()
    asm.mov_imm(asm.X0, 42)
    asm.ret()
    code = asm.finish().data
    mem = paal._rt.CodeMemory(len(code))

    assert mem.size == len(code)
    assert mem.addr != 0
    assert mem.executable is False

    mem.write(0, code)
    mem.make_executable()

    assert mem.executable is True
    assert paal._rt.call_u64_func(mem.addr) == 42  # type: ignore[unreachable]


def test_code_memory_calls_return_42_helper() -> None:
    info = paal.get_build_info()
    if info['machine'] != 'arm64':
        return

    helpers = paal._rt.get_helper_addrs()
    assert set(helpers) >= {
        'return_42',
        'incref',
        'decref',
        'binary_add',
        'load_fast_newref',
        'load_const_newref',
        'code_state_matches_frame',
    }
    for addr in helpers.values():
        assert addr != 0

    asm = Arm64Assembler()
    asm.stp(asm.X29, asm.X30, asm.pre(asm.SP, -16))
    asm.mov_imm(asm.X16, helpers['return_42'])
    asm.blr(asm.X16)
    asm.ldp(asm.X29, asm.X30, asm.post(asm.SP, 16))
    asm.ret()
    code = asm.finish().data
    mem = paal._rt.CodeMemory(len(code))

    mem.write(0, code)
    mem.make_executable()

    assert paal._rt.call_u64_func(mem.addr) == 42


def test_code_memory_cbz_branch() -> None:
    info = paal.get_build_info()
    if info['machine'] != 'arm64':
        return

    asm = Arm64Assembler()
    done = asm.label('done')
    asm.mov_imm(asm.X0, 0)
    asm.cbz(asm.X0, done)
    asm.mov_imm(asm.X0, 13)
    asm.bind(done)
    asm.ret()
    code = asm.finish().data
    mem = paal._rt.CodeMemory(len(code))

    mem.write(0, code)
    mem.make_executable()

    assert paal._rt.call_u64_func(mem.addr) == 0


def test_attach_code_constant_return() -> None:
    info = paal.get_build_info()
    if info['machine'] != 'arm64':
        return

    def g():
        'native'  # noqa  # FIXME: no lol

        return 13

    helpers = paal._rt.get_helper_addrs()

    asm = Arm64Assembler()
    asm.stp(asm.X29, asm.X30, asm.pre(asm.SP, -16))
    asm.mov_imm(asm.X2, 0)
    asm.mov_imm(asm.X16, helpers['load_const_newref'])
    asm.blr(asm.X16)
    asm.ldp(asm.X29, asm.X30, asm.post(asm.SP, 16))
    asm.ret()
    code = asm.finish().data
    mem = paal._rt.CodeMemory(len(code))

    mem.write(0, code)
    mem.make_executable()

    paal._rt.attach_code(g.__code__, mem, 0)
    assert paal.get_code_state(g)['state'] == 'READY'

    paal.install(threshold=100)
    try:
        assert g() == 'native'
    finally:
        paal.shutdown()

    assert g() == 13


def test_attach_code_receives_code_state() -> None:
    info = paal.get_build_info()
    if info['machine'] != 'arm64':
        return

    def g():
        return 0

    helpers = paal._rt.get_helper_addrs()

    asm = Arm64Assembler()
    asm.stp(asm.X29, asm.X30, asm.pre(asm.SP, -16))
    asm.mov(asm.X9, asm.X0)
    asm.mov(asm.X10, asm.X1)
    asm.mov(asm.X11, asm.X2)
    asm.mov(asm.X0, asm.X9)
    asm.mov(asm.X1, asm.X10)
    asm.mov(asm.X2, asm.X11)
    asm.mov_imm(asm.X16, helpers['code_state_matches_frame'])
    asm.blr(asm.X16)
    asm.ldp(asm.X29, asm.X30, asm.post(asm.SP, 16))
    asm.ret()
    code = asm.finish().data
    mem = paal._rt.CodeMemory(len(code))

    mem.write(0, code)
    mem.make_executable()

    paal._rt.attach_code(g.__code__, mem, 0)

    paal.install(threshold=100)
    try:
        assert g() is True
    finally:
        paal.shutdown()


def test_disable_code() -> None:
    def f(a, b):
        return a + b

    paal.disable_code(f)

    paal.install(threshold=1)
    try:
        assert f(1, 2) == 3
        state = paal.get_code_state(f)
        assert state['counter'] == 0
        assert state['disabled'] is True
        assert state['state'] == 'DISABLED'
    finally:
        paal.shutdown()


def test_manual_compile_queue() -> None:
    def f(a, b):
        return a + b

    assert paal.enqueue_compile_request(f)
    assert not paal.enqueue_compile_request(f)
    assert paal.take_compile_request() is f.__code__
    assert paal.take_compile_request() is None


def test_hot_code_reaches_jit_thread() -> None:
    def f(a):
        return -a  # UNARY_NEGATIVE: not modelled by the baseline tier yet

    paal.install(threshold=3)
    try:
        for _ in range(10):
            assert f(2) == -2

        deadline = time.monotonic() + 2.0
        state = paal.get_code_state(f)
        while state['state'] != 'FAILED' and time.monotonic() < deadline:
            time.sleep(0.01)
            state = paal.get_code_state(f)

        assert state['counter'] >= 3
        assert state['state'] == 'FAILED'
        assert state['failure_reason'] == 'unsupported_op'

        failure = paal.get_compile_failure(f)
        assert isinstance(failure, paal.CompileFailure)
        assert failure.reason == 'unsupported_op'
        assert 'UNARY_NEGATIVE' in failure.detail
        assert any('UNARY_NEGATIVE' in instr for instr in failure.instructions)
        assert paal.get_compiled_metadata(f) is None
    finally:
        paal.shutdown()


def test_jit_thread_compiles_add() -> None:
    info = paal.get_build_info()
    if info['machine'] not in ('arm64', 'amd64'):
        return

    def f(a, b):
        return a + b

    paal.install(threshold=1)
    try:
        assert f(1, 2) == 3

        deadline = time.monotonic() + 2.0
        state = paal.get_code_state(f)
        while state['state'] != 'READY' and time.monotonic() < deadline:
            time.sleep(0.01)
            state = paal.get_code_state(f)

        assert state['state'] == 'READY'
        assert state['entry'] != 0
        assert paal.is_compiled(f)
        meta = paal.get_compiled_metadata(f)
        assert meta is not None
        assert meta['kind'] == 'baseline'
        assert meta['qualname'] == f.__qualname__
        assert meta['opcodes'][-2:] == ('BINARY_OP', 'RETURN_VALUE')

        before = state['native_calls']
        assert f(1, 2) == 3
        assert f('a', 'b') == 'ab'
        state = paal.get_code_state(f)
        assert state['native_calls'] == before + 2
    finally:
        paal.shutdown()


def test_jit_thread_compiled_add_exception() -> None:
    info = paal.get_build_info()
    if info['machine'] not in ('arm64', 'amd64'):
        return

    class Bad:
        def __add__(self, other):
            raise RuntimeError('boom')

    def f(a, b):
        return a + b

    paal.install(threshold=1)
    try:
        assert f(1, 2) == 3

        deadline = time.monotonic() + 2.0
        state = paal.get_code_state(f)
        while state['state'] != 'READY' and time.monotonic() < deadline:
            time.sleep(0.01)
            state = paal.get_code_state(f)

        assert state['state'] == 'READY'
        assert paal.is_compiled(f)
        meta = paal.get_compiled_metadata(f)
        assert meta is not None
        assert meta['kind'] == 'baseline'
        assert meta['qualname'] == f.__qualname__
        assert meta['opcodes'][-2:] == ('BINARY_OP', 'RETURN_VALUE')

        try:
            f(Bad(), Bad())
        except RuntimeError as e:
            assert e.args == ('boom',)  # noqa
        else:
            raise AssertionError('expected RuntimeError')
    finally:
        paal.shutdown()


def test_jit_thread_compiles_const_return() -> None:
    info = paal.get_build_info()
    if info['machine'] not in ('arm64', 'amd64'):
        return

    def g():
        return 'native'

    paal.install(threshold=1)
    try:
        assert g() == 'native'

        deadline = time.monotonic() + 2.0
        state = paal.get_code_state(g)
        while state['state'] != 'READY' and time.monotonic() < deadline:
            time.sleep(0.01)
            state = paal.get_code_state(g)

        assert state['state'] == 'READY'
        assert state['entry'] != 0
        assert paal.is_compiled(g)
        assert paal.get_compiled_metadata(g) == {
            'kind': 'baseline',
            'qualname': g.__qualname__,
            'opcodes': ('LOAD_CONST', 'RETURN_VALUE'),
        }

        before = state['native_calls']
        assert g() == 'native'
        state = paal.get_code_state(g)
        assert state['native_calls'] == before + 1
    finally:
        paal.shutdown()
