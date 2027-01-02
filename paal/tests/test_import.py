import sys
import time
import types

from .. import CodeInfo
from .. import CompileFailure
from .. import _rt
from .. import disable_code
from .. import enqueue_compile_request
from .. import get_build_info
from .. import get_code_info
from .. import get_code_state
from .. import get_compile_failure
from .. import get_compiled_metadata
from .. import install
from .. import is_compiled
from .. import is_installed
from .. import shutdown
from .. import take_compile_request
from ..asm.arch.arm64.assembler import Arm64Assembler
from ..testing import jit_session
from ..testing import wait_compiled


##


def test_import() -> None:
    info = _rt.get_build_info()

    assert info['python_version'].startswith('3.15')
    assert info['py_gil_disabled'] == (sys._is_gil_enabled() is False)
    assert info['platform'] in {'darwin', 'linux', 'unknown'}
    assert info['machine'] in {'arm64', 'amd64', 'unknown'}
    assert info['internal_api'] == 'cpython-3.15'
    assert isinstance(info['tsan'], bool)
    assert isinstance(info['asan'], bool)
    assert isinstance(info['ubsan'], bool)


def test_install_delegates() -> None:
    def f(a, b):
        return a + b

    assert not is_installed()
    install(threshold=100, call_stats=True)
    try:
        assert is_installed()
        assert f(1, 2) == 3
        assert f('a', 'b') == 'ab'
    finally:
        shutdown()

    assert not is_installed()


def test_code_state_counter() -> None:
    def f(a, b):
        return a + b

    install(threshold=100, call_stats=True)
    try:
        for _ in range(5):
            assert f(1, 2) == 3

        state = get_code_state(f)
        assert state['counter'] >= 5
        assert state['disabled'] is False
        assert state['state'] == 'COUNTING'
    finally:
        shutdown()


def test_code_info() -> None:
    def f(a, b):
        return a + b

    ci = get_code_info(f)

    assert isinstance(ci, CodeInfo)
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
    ci = get_code_info(code)

    assert ci.code is code
    assert isinstance(ci.code, types.CodeType)


def test_code_memory_return_42() -> None:
    info = get_build_info()
    if info['machine'] != 'arm64':
        return

    asm = Arm64Assembler()
    asm.mov_imm(asm.X0, 42)
    asm.ret()
    code = asm.finish().data
    mem = _rt.CodeMemory(len(code))

    assert mem.size == len(code)
    assert mem.addr != 0
    assert mem.executable is False

    mem.write(0, code)
    mem.make_executable()

    assert mem.executable is True
    assert _rt.call_u64_func(mem.addr) == 42  # type: ignore[unreachable]


def test_code_memory_calls_return_42_helper() -> None:
    info = get_build_info()
    if info['machine'] != 'arm64':
        return

    helpers = _rt.get_helper_addrs()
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
    mem = _rt.CodeMemory(len(code))

    mem.write(0, code)
    mem.make_executable()

    assert _rt.call_u64_func(mem.addr) == 42


def test_code_memory_cbz_branch() -> None:
    info = get_build_info()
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
    mem = _rt.CodeMemory(len(code))

    mem.write(0, code)
    mem.make_executable()

    assert _rt.call_u64_func(mem.addr) == 0


def test_attach_code_constant_return() -> None:
    info = get_build_info()
    if info['machine'] != 'arm64':
        return

    def g():
        'native'  # noqa  # FIXME: no lol

        return 13

    helpers = _rt.get_helper_addrs()

    asm = Arm64Assembler()
    asm.stp(asm.X29, asm.X30, asm.pre(asm.SP, -16))
    asm.mov_imm(asm.X2, 0)
    asm.mov_imm(asm.X16, helpers['load_const_newref'])
    asm.blr(asm.X16)
    asm.ldp(asm.X29, asm.X30, asm.post(asm.SP, 16))
    asm.ret()
    code = asm.finish().data
    mem = _rt.CodeMemory(len(code))

    mem.write(0, code)
    mem.make_executable()

    _rt.attach_code(g.__code__, mem, 0)
    assert get_code_state(g)['state'] == 'READY'

    install(threshold=100, call_stats=True)
    try:
        assert g() == 'native'
    finally:
        shutdown()

    assert g() == 13


def test_attach_code_receives_code_state() -> None:
    info = get_build_info()
    if info['machine'] != 'arm64':
        return

    def g():
        return 0

    helpers = _rt.get_helper_addrs()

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
    mem = _rt.CodeMemory(len(code))

    mem.write(0, code)
    mem.make_executable()

    _rt.attach_code(g.__code__, mem, 0)

    install(threshold=100, call_stats=True)
    try:
        assert g() is True
    finally:
        shutdown()


def test_attach_code_survives_engine_switch_fresh_install() -> None:
    info = get_build_info()
    arch = info['machine']
    if arch not in ('arm64', 'amd64'):
        return

    from ..mir.backend import assemble  # noqa: PLC0415
    from ..mir.builder import FunctionBuilder  # noqa: PLC0415
    from ..mir.nodes import Ty  # noqa: PLC0415

    # Simulate an earlier session with a different engine on the same worker, so the next default install() sets
    # fresh=True (raising state->reuse_from).
    install(threshold=100, engine='rote', hookless=False)
    shutdown()

    def g():
        'native'  # noqa

        return 13

    helpers = _rt.get_helper_addrs()
    b = FunctionBuilder('const0', ret=Ty.L, params=[(Ty.L, 'tstate'), (Ty.L, 'frame'), (Ty.L, 'cs')])
    b.block('start')
    res = b.call(helpers['load_const_newref'], [(Ty.L, b.param('tstate')), (Ty.L, b.param('frame')), (Ty.W, 0)])
    assert res is not None
    b.ret(res)
    code = assemble(b.fn, arch)
    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()

    _rt.attach_code(g.__code__, mem, 0)
    assert get_code_state(g)['state'] == 'READY'

    install(threshold=100, call_stats=True, engine='hir', hookless=False)
    try:
        assert g() == 'native'
    finally:
        shutdown()

    assert g() == 13


def test_disable_code() -> None:
    def f(a, b):
        return a + b

    disable_code(f)

    install(threshold=1, call_stats=True)
    try:
        assert f(1, 2) == 3
        state = get_code_state(f)
        assert state['counter'] == 0
        assert state['disabled'] is True
        assert state['state'] == 'DISABLED'
    finally:
        shutdown()


def test_manual_compile_queue() -> None:
    def f(a, b):
        return a + b

    assert enqueue_compile_request(f)
    assert not enqueue_compile_request(f)
    assert take_compile_request() is f.__code__
    assert take_compile_request() is None


def test_hot_code_reaches_jit_thread() -> None:
    def f(a):
        class C:  # LOAD_BUILD_CLASS: class-body scope, not modelled by the baseline tier  # noqa: PLC0415
            pass
        return C

    with jit_session(threshold=3, call_stats=True):
        for _ in range(10):
            assert f(2) is not None

        deadline = time.monotonic() + 60.0
        state = get_code_state(f)
        while state['state'] != 'FAILED' and time.monotonic() < deadline:
            time.sleep(0.01)
            state = get_code_state(f)

        assert state['counter'] >= 3
        assert state['state'] == 'FAILED'
        assert state['failure_reason'] == 'unsupported_op'

        failure = get_compile_failure(f)
        assert isinstance(failure, CompileFailure)
        assert failure.reason == 'unsupported_op'
        assert 'LOAD_BUILD_CLASS' in failure.detail
        assert any('LOAD_BUILD_CLASS' in instr for instr in failure.instructions)
        assert get_compiled_metadata(f) is None


def test_jit_thread_compiles_add() -> None:
    info = get_build_info()
    if info['machine'] not in ('arm64', 'amd64'):
        return

    def f(a, b):
        return a + b

    # threshold 2, met at once: the one-shot code that runs right after install() (threading internals) stays
    # below it, so f heads the compile queue rather than waiting behind seconds of cold compiles
    install(threshold=2, call_stats=True)
    try:
        assert f(1, 2) == 3
        assert f(1, 2) == 3
        assert wait_compiled(f) == 'READY'
        state = get_code_state(f)
        assert state['entry'] != 0
        assert is_compiled(f)
        meta = get_compiled_metadata(f)
        assert meta is not None
        assert meta['kind'] in ('hir_first', 'hir', 'rote')
        assert meta['qualname'] == f.__qualname__

        before = state['native_calls']
        assert f(1, 2) == 3
        assert f('a', 'b') == 'ab'
        state = get_code_state(f)
        assert state['native_calls'] == before + 2
    finally:
        shutdown()


def test_jit_thread_compiled_add_exception() -> None:
    info = get_build_info()
    if info['machine'] not in ('arm64', 'amd64'):
        return

    class Bad:
        def __add__(self, other):
            raise RuntimeError('boom')

    def f(a, b):
        return a + b

    # threshold 2, met at once: the one-shot code that runs right after install() (threading internals) stays
    # below it, so f heads the compile queue rather than waiting behind seconds of cold compiles
    install(threshold=2, call_stats=True)
    try:
        assert f(1, 2) == 3
        assert f(1, 2) == 3
        assert wait_compiled(f) == 'READY'
        assert is_compiled(f)
        meta = get_compiled_metadata(f)
        assert meta is not None
        assert meta['kind'] in ('hir_first', 'hir', 'rote')
        assert meta['qualname'] == f.__qualname__

        try:
            f(Bad(), Bad())
        except RuntimeError as e:
            assert e.args == ('boom',)  # noqa
        else:
            raise AssertionError('expected RuntimeError')
    finally:
        shutdown()


def test_jit_thread_compiles_const_return() -> None:
    info = get_build_info()
    if info['machine'] not in ('arm64', 'amd64'):
        return

    def g():
        return 'native'

    # threshold 2, met at once: the one-shot code that runs right after install() (threading internals) stays
    # below it, so g heads the compile queue rather than waiting behind seconds of cold compiles
    install(threshold=2, call_stats=True)
    try:
        assert g() == 'native'
        assert g() == 'native'
        assert wait_compiled(g) == 'READY'
        state = get_code_state(g)
        assert state['entry'] != 0
        assert is_compiled(g)
        md = dict(get_compiled_metadata(g) or {})
        assert md['code_bytes'] > 0  # (the machine code's size: arch-dependent, docs/54)
        assert md['kind'] in ('hir_first', 'hir', 'rote')
        assert md['qualname'] == g.__qualname__

        before = state['native_calls']
        assert g() == 'native'
        state = get_code_state(g)
        assert state['native_calls'] == before + 1
    finally:
        shutdown()


def test_import_and_install_are_lazy() -> None:
    import json  # noqa: PLC0415
    import subprocess  # noqa: PLC0415

    forbidden = (
        'paal.hir',
        'paal.rote',
        'paal.mir',
        'paal.qbe',
        'paal.opinfo',
        'paal.diag',
        'paal.config',
        'paal.utils.dataclasses',
    )
    script = (
        'import json, sys, paal\n'
        'paal.install()\n'
        'paal.shutdown()\n'
        'paal.install(hookless=True)\n'
        'paal.shutdown()\n'
        'paal.install(engine="rote")\n'
        'paal.shutdown()\n'
        'try:\n'
        '    paal.install(engine="rote", hookless=True)\n'
        '    err = None\n'
        'except ValueError as e:\n'
        '    err = str(e)\n'
        'loaded = sorted(m for m in sys.modules if m.startswith("paal"))\n'
        'print(json.dumps({"loaded": loaded, "err": err}))\n'
    )
    res = subprocess.run(  # noqa: S603
        [sys.executable, '-W', 'ignore', '-c', script],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert res.returncode == 0, (res.returncode, res.stdout, res.stderr)
    data = json.loads(res.stdout.strip())
    assert data['err'] is not None and 'hookless' in data['err']
    for bad in forbidden:
        assert not any(m == bad or m.startswith(bad + '.') for m in data['loaded']), (bad, data['loaded'])


def test_lazy_engine_applies_pending_direct_entries() -> None:
    import json  # noqa: PLC0415
    import subprocess  # noqa: PLC0415

    script = (
        'import json, sys, paal\n'
        'from paal.engines import get_engine\n'
        'paal.install(direct_entries=False)\n'
        'before = "paal.hir" in sys.modules\n'
        'eng = get_engine("hir")\n'
        'val = getattr(eng, "direct_entries", None)\n'
        'paal.shutdown()\n'
        'print(json.dumps({"before": before, "direct_entries": val}))\n'
    )
    res = subprocess.run(  # noqa: S603
        [sys.executable, '-W', 'ignore', '-c', script],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert res.returncode == 0, (res.returncode, res.stdout, res.stderr)
    assert json.loads(res.stdout.strip()) == {'before': False, 'direct_entries': False}


def test_lazy_get_engine_after_install_does_not_compile_compiler() -> None:
    import json  # noqa: PLC0415
    import subprocess  # noqa: PLC0415

    for engine_name in ('hir', 'rote'):
        script = (
            'import json, paal\n'
            'from paal import _rt\n'
            'from paal.engines import get_engine\n'
            'from paal.testing import wait_jit_idle\n'
            f'paal.install(threshold=2, engine={engine_name!r})\n'
            f'eng = get_engine({engine_name!r})\n'
            '_rt.set_thread_disabled(True)\n'
            'idle = wait_jit_idle(timeout=60.0)\n'
            'by_tier = dict(getattr(eng, "by_tier", {}))\n'
            'compiled = int(getattr(eng, "compiled", 0))\n'
            'paal.shutdown()\n'
            'print(json.dumps({"idle": idle, "by_tier": by_tier, "compiled": compiled}))\n'
        )
        res = subprocess.run(  # noqa: S603
            [sys.executable, '-W', 'ignore', '-c', script],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        assert res.returncode == 0, (engine_name, res.returncode, res.stdout, res.stderr)
        data = json.loads(res.stdout.strip())
        assert data == {'idle': True, 'by_tier': {}, 'compiled': 0}, (engine_name, data)
