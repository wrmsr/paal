from ... import _rt
from ..backend import assemble
from ..builder import FunctionBuilder
from ..nodes import Ty
from ..render import render_function


##


def _on_arm64() -> bool:
    return _rt.get_build_info()['machine'] == 'arm64'


def _native_arch() -> str | None:
    m = _rt.get_build_info()['machine']
    return m if m in ('arm64', 'amd64') else None


def _run(code: bytes) -> int:
    mem = _rt.CodeMemory(len(code))
    mem.write(0, code)
    mem.make_executable()
    return _rt.call_u64_func(mem.addr)


def test_render_indirect_call() -> None:
    b = FunctionBuilder('f', ret=Ty.L, params=[])
    b.block('start')
    fnp = b.copy(0x1234)
    res = b.call(fnp, [], ty=Ty.L)
    b.ret(res)

    assert render_function(b.fn) == (
        'function l $f() {\n'
        '@start\n'
        '\t%t1 =l copy 4660\n'
        '\t%t2 =l call %t1()\n'
        '\tret %t2\n'
        '}\n'
    )


def test_exec_const_return() -> None:
    if not _on_arm64():
        return

    b = FunctionBuilder('f', ret=Ty.L, params=[])
    b.block('start')
    b.ret(42)

    assert _run(assemble(b.fn, 'arm64')) == 42


def test_exec_indirect_call_helper() -> None:
    if not _on_arm64():
        return

    addr = _rt.get_helper_addrs()['return_42']

    b = FunctionBuilder('f', ret=Ty.L, params=[])
    b.block('start')
    fnp = b.copy(addr)
    res = b.call(fnp, [], ty=Ty.L)
    b.ret(res)

    assert _run(assemble(b.fn, 'arm64')) == 42


def test_render_cmp() -> None:
    b = FunctionBuilder('f', ret=Ty.L, params=[(Ty.L, 'x')])
    b.block('start')
    x = b.param('x')
    b.ret(b.cmp('csltw', x, 0, ty=Ty.L))

    assert render_function(b.fn) == (
        'function l $f(l %x) {\n'
        '@start\n'
        '\t%t1 =l csltw %x, 0\n'
        '\tret %t1\n'
        '}\n'
    )


def test_exec_cmp() -> None:
    arch = _native_arch()
    if arch is None:
        return

    # a no-arg function returning (csltw(k, 0) ^^ ceql(k, k)) for a few constants k, exercising sign + equality compares
    for k, want in [(-5, 1 + 1), (0, 0 + 1), (7, 0 + 1)]:  # csltw(k,0): 1 iff k<0 ; ceql(k,k): always 1
        b = FunctionBuilder('f', ret=Ty.L, params=[])
        b.block('start')
        kk = b.copy(k)
        lt = b.cmp('csltw', kk, 0, ty=Ty.L)
        eq = b.cmp('ceql', kk, kk, ty=Ty.L)
        b.ret(b.add(lt, eq))
        assert _run(assemble(b.fn, arch)) == want, (k, arch)
