import pytest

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


def _shift_fn() -> FunctionBuilder:
    b = FunctionBuilder('f', ret=Ty.L, params=[])
    b.block('start')
    v = b.copy(-(1 << 40))
    b.ret(b.add(b.shr(v, 32), b.sar(v, 32)))  # logical + arithmetic shift of a negative value
    return b


def test_exec_shifts() -> None:
    arch = _native_arch()
    if arch is None:
        return
    # shr: (2**64 - 2**40) >> 32 = 2**32 - 2**8; sar: -(2**40) >> 32 = -2**8
    assert _run(assemble(_shift_fn().fn, arch)) == (1 << 32) - (1 << 8) - (1 << 8)


def test_a_failed_compile_does_not_poison_the_next() -> None:
    # qbe raises where qbe exits: the failed function's blocks must not leak into the next parse
    from ..backend import qbe_to_asm  # noqa: PLC0415

    good = render_function(_shift_fn().fn)
    for arch in ('arm64', 'amd64'):
        expected = qbe_to_asm(good, arch)
        bad = 'function l $g() {\n@start\n\t%a =l copy 1\n@start\n\tret %a\n}\n'  # @start defined twice
        truncated = 'function l $h() {\n@start\n\t%a =l copy 1\n'  # ends mid-function
        for il in (bad, truncated):
            with pytest.raises(Exception):  # noqa: B017, PT011
                qbe_to_asm(il, arch)
        assert qbe_to_asm(good, arch) == expected


def test_concurrent_compiles_are_serialized() -> None:
    # qbe's state is module-global: compiles from several threads at once must each get their own correct output
    import threading  # noqa: PLC0415

    from ..backend import qbe_to_asm  # noqa: PLC0415

    il = render_function(_shift_fn().fn)
    expected = {arch: qbe_to_asm(il, arch) for arch in ('arm64', 'amd64')}
    got: list = []

    def work(arch: str) -> None:
        for _ in range(20):
            got.append(qbe_to_asm(il, arch) == expected[arch])

    threads = [threading.Thread(target=work, args=(a,)) for a in ('arm64', 'amd64') * 3]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(got) == 120 and all(got)


def test_build_qbe_fn_matches_records_exactly() -> None:
    from ..backend import function_to_asm  # noqa: PLC0415
    from ..backend import function_to_code  # noqa: PLC0415
    from ..backend import records_to_asm  # noqa: PLC0415
    from ..backend import records_to_code  # noqa: PLC0415
    from ..nodes import CasB  # noqa: PLC0415
    from ..nodes import Comment  # noqa: PLC0415
    from ..nodes import Const  # noqa: PLC0415
    from ..nodes import Conv  # noqa: PLC0415
    from ..nodes import Load  # noqa: PLC0415
    from ..nodes import Phi  # noqa: PLC0415
    from ..nodes import Store  # noqa: PLC0415
    from ..render import render_records  # noqa: PLC0415

    b = FunctionBuilder('direct_eq', ret=Ty.L, params=[(Ty.L, 'x'), (Ty.W, 'flag')])
    b.fn.meta['symbols'] = {0x12340000: 'my_helper', 0x56780000: 'other_sym'}
    b.block('entry')
    b.emit(Comment('entry /* note */\nsecond line'))
    x = b.param('x')
    flag = b.param('flag')
    slot = b.alloc8(16)
    hi = b.copy(0xFFFF_FFFF_FFFF_FFFE)  # unsigned > INT64_MAX wraps to -2
    fn_addr = b.copy(0x12340000)
    b.emit(Store(Ty.L, x, slot))
    b.emit(Store(Ty.W, flag, slot, op='storeb'))
    ld_u = b.tmp()
    b.emit(Load(ld_u, Ty.L, slot, op='loaduw'))
    b.jnz(flag, 'hot', 'cold_arm')

    b.block('hot')
    b.emit(Comment('hot path'))
    d = b.tmp()
    b.emit(Conv(d, Ty.D, 'sltof', ld_u))
    bits = b.tmp()
    b.emit(Conv(bits, Ty.L, 'cast', d))
    cas_res = b.tmp()
    b.emit(CasB(cas_res, slot, Const((1 << 8) | 0)))
    c_ret = b.call(fn_addr, [(Ty.L, bits), (Ty.W, cas_res)], ty=Ty.L)
    assert c_ret is not None
    b.call(Const(0x56780000), [(Ty.L, c_ret)], ty=None)
    hot_v = b.add(c_ret, hi)
    b.jmp('join')

    b.block('cold_arm', cold=True)
    b.emit(Comment('cold path'))
    cold_v = b.cmp('ceql', x, 0, ty=Ty.L)
    b.jmp('join')

    b.block('join')
    merged = b.tmp()
    b.emit(Phi(merged, Ty.L, (('hot', hot_v), ('cold_arm', cold_v))))
    b.ret(merged)

    fn = b.fn
    recs = render_records(fn)
    for arch in ('amd64', 'arm64'):
        for fast in (False, True):
            assert function_to_code(fn, arch, fast=fast) == records_to_code(recs, arch, fast=fast)
        for comments in (False, True):
            assert function_to_asm(fn, arch, comments=comments) == records_to_asm(recs, arch, comments=comments)
