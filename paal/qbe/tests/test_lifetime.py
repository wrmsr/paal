"""The Driver releases its function graphs without relying on a process-wide cyclic collection."""
import concurrent.futures as cf
import gc
import io
import threading
import weakref

import pytest

from ...mir.backend import qbe_to_code
from ...mir.backend import records_to_code
from ...utils import dataclasses as dc
from .. import cfg
from .. import driver
from .. import il
from .. import parse
from ..amd64.targ import t_amd64_sysv
from ..asmemit import forget_ins_memos
from ..asmemit import ins_memo
from ..check import QbeParseError
from ..types import Addr
from ..types import Alias
from ..types import Blk
from ..types import Con
from ..types import Dat
from ..types import Field
from ..types import Fn
from ..types import Hint
from ..types import Ins
from ..types import Jmp
from ..types import Lnk
from ..types import Num
from ..types import Phi
from ..types import Ref
from ..types import Sym
from ..types import Tmp
from ..types import Typ
from ..types import Use
from ..util import Context
from ..util import set_target


def test_free_fn_unlinks_all_owned_blocks():
    fn = Fn()
    start = cfg.new_blk(fn)
    dead = cfg.new_blk(fn)
    fn.start = start
    fn.rpo = [start]
    start.s1 = start
    start.dom = dead
    dead.s1 = dead
    dead.s2 = start
    dead.link = start
    dead.idom = start
    dead.dlink = dead
    dead.pred = [dead]
    dead.fron = [dead]
    dead.phi = Phi(blk=[dead])
    t = Tmp()
    t.alias.slot = t.alias
    fn.tmp.append(t)

    cfg.free_fn(fn)

    assert not fn.blks
    for b in (start, dead):
        assert b.s1 is b.s2 is b.link is b.idom is b.dom is b.dlink is b.phi is None
        assert not b.pred and not b.fron
    assert [t.alias.slot] == [None]
    cfg.free_fn(fn)  # idempotent


def test_pruned_block_bodies_are_retained_until_the_pass_finishes():
    fn = Fn()
    start = cfg.new_blk(fn)
    dead = cfg.new_blk(fn)
    fn.start = start
    start.link = dead
    dead.s1 = dead
    dead.ins = [Ins() for _ in range(100)]
    cfg.fill_cfg(fn)
    assert fn.rpo == [start]
    assert dead.ins  # GVN may still rescue live instructions from it.
    cfg.free_dead(fn)
    assert dead.id == -1 and not dead.ins
    assert [dead.s1] == [None]
    cfg.free_fn(fn)


def test_driver_releases_ir_before_reading_the_next_record():
    class CaptureDriver(driver.Driver):
        fn: Fn

        def _compile_func(self, fn):
            self.fn = fn
            super()._compile_func(fn)

    ctx = Context()
    set_target(ctx, t_amd64_sysv())
    drv = CaptureDriver(ctx, io.StringIO())
    records = parse.parse_records(io.StringIO('function $f() {\n@start\nret\n}\n'))

    def feed():
        yield from records
        fn = drv.fn
        assert fn.start is None
        assert not fn.tmp and not fn.con and not fn.mem and not fn.rpo
        assert not fn.con_index and not fn.con_bits
        assert not ctx.insb

    drv.build(feed(), '-')


@pytest.mark.parametrize('failure', [None, 'pass', 'parse'])
@pytest.mark.parametrize('records_input', [False, True])
def test_driver_releases_blocks_with_gc_disabled(monkeypatch, failure, records_input):
    blocks = []

    @dc.dataclass(slots=True, weakref_slot=True, init=False)
    @dc.no_gc(True)
    @dc.arena(True)
    class TrackedBlock(Blk):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            blocks.append(weakref.ref(self))

    monkeypatch.setattr(cfg, 'Blk', TrackedBlock)
    if failure == 'pass':
        def broken_pass(self, fn):
            raise RuntimeError('failed pass')

        monkeypatch.setattr(driver.Driver, '_compile_func', broken_pass)

    def compile_function():
        text = 'function $f() {\n@start\nret\n@dead\njmp @dead\n}\n'
        if failure == 'parse':
            text = 'function $f() {\n@start\njmp @dead\n@dead\njmp @dead\n@dead\nret\n}\n'
        try:
            if records_input:
                records_to_code(parse.parse_records(io.StringIO(text)), 'amd64')
            else:
                qbe_to_code(text, 'amd64')
        except RuntimeError:
            if failure != 'pass':
                raise
        except QbeParseError:
            if failure != 'parse':
                raise
        else:
            assert failure is None

    enabled = gc.isenabled()
    gc.disable()
    try:
        compile_function()
        assert blocks
        assert all(b() is None for b in blocks)
    finally:
        if enabled:
            gc.enable()


def test_instruction_memos_are_isolated_between_contexts():
    a, b = Context(), Context()
    ma, mb = ins_memo(a, 'test'), ins_memo(b, 'test')
    ma[('ins',)] = b'a'
    mb[('ins',)] = b'b'
    assert ins_memo(a, 'test')[('ins',)] == b'a'
    assert ins_memo(b, 'test')[('ins',)] == b'b'
    forget_ins_memos(a)
    assert not ma
    assert mb[('ins',)] == b'b'


def test_concurrent_compiles_share_only_immutable_inputs():
    text = """
export function l $f(l %x, l %y) {
@start
    %c =w csltl %x, %y
    jnz %c, @then, @else
@then
    %a =l add %x, 17
    jmp @join
@else
    %b =l sub %y, 31
    jmp @join
@join
    %v =l phi @then %a, @else %b
    ret %v
}
export function d $g(d %x, d %y) {
@start
    %v =d sub %y, %x
    ret %v
}
"""
    # Exercise the address and spill-slot passes too: two batches of loaded values live across opaque calls, with
    # parameter-relative addresses reused by each load and its call. The shared records themselves stay immutable.
    extra = ['export function l $h(l %base, l %target) {', '@start', '%sum0 =l copy 0']
    for batch in range(2):
        for n in range(6):
            k = batch * 6 + n
            extra.extend((f'%p{k} =l add %base, {k * 8}', f'%v{k} =l load %p{k}'))
        for n in range(6):
            k = batch * 6 + n
            extra.extend((
                f'%r{k} =l call %target(l %v{k}, l %p{k})',
                f'%sum{k + 1} =l add %sum{k}, %r{k}',
            ))
    extra.extend(('ret %sum12', '}'))
    text += '\n'.join(extra) + '\n'
    records = parse.parse_records(io.StringIO(text))
    before = il.render(records)
    want = {arch: records_to_code(records, arch) for arch in ('amd64', 'arm64')}
    barrier = threading.Barrier(4, timeout=30)

    def compile_one(arch):
        return arch, records_to_code(records, arch)

    with cf.ThreadPoolExecutor(max_workers=4, initializer=barrier.wait) as pool:
        for arch, code in pool.map(compile_one, ['amd64', 'arm64'] * 24):
            assert code == want[arch]
    assert il.render(records) == before


def test_qbe_ir_nodes_are_not_gc_tracked():
    for obj in (
        Ref(),
        Sym(),
        Con(),
        Jmp(),
        Num(),
        Hint(),
        Addr(),
        Lnk(),
        Field(),
        Typ(),
        Dat(),
        Ins(),
        Use(),
        Tmp(),
        Alias(),
        Phi(),
        Blk(),
    ):
        assert not gc.is_tracked(obj), type(obj)


@pytest.mark.parametrize('arch', ['amd64', 'arm64'])
def test_complex_loop_phis_and_aliases_release_with_gc_disabled(monkeypatch, arch):
    tracked_blks: list[weakref.ref] = []
    tracked_phis: list[weakref.ref] = []

    @dc.dataclass(slots=True, weakref_slot=True, init=False)
    @dc.no_gc(True)
    @dc.arena(True)
    class TrackedBlk(Blk):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            tracked_blks.append(weakref.ref(self))

    @dc.dataclass(slots=True, weakref_slot=True, init=False)
    @dc.no_gc(True)
    @dc.arena(True)
    class TrackedPhi(Phi):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            tracked_phis.append(weakref.ref(self))

    monkeypatch.setattr(cfg, 'Blk', TrackedBlk)
    monkeypatch.setattr(cfg, 'Phi', TrackedPhi)

    text = """
export function l $loop_alias(l %n, l %x) {
@start
    %slot =l alloc8 16
    storel %x, %slot
    %slot8 =l add %slot, 8
    storel 1, %slot8
    jmp @loop
@loop
    %i =l phi @start 0, @latch %i1
    %acc =l phi @start 0, @latch %acc1
    %c =w csltl %i, %n
    jnz %c, @body, @done
@body
    %v =l loadl %slot
    %d =w ceql %i, 3
    jnz %d, @then, @else
@then
    %t1 =l add %acc, %v
    storel %t1, %slot
    jmp @latch
@else
    %t2 =l sub %acc, 1
    jmp @latch
@latch
    %acc1 =l phi @then %t1, @else %t2
    %i1 =l add %i, 1
    jmp @loop
@dead_loop
    %dp =l phi @dead_loop %dp1
    %dp1 =l add %dp, 1
    jmp @dead_loop
@done
    %fin =l loadl %slot
    %out =l add %acc, %fin
    ret %out
}
"""
    enabled = gc.isenabled()
    gc.disable()
    try:
        code = qbe_to_code(text, arch)
        assert code
        assert tracked_blks and tracked_phis
        assert all(r() is None for r in tracked_blks)
        assert all(r() is None for r in tracked_phis)
    finally:
        if enabled:
            gc.enable()


def test_fn_del_safety_net_breaks_cycles_without_free_fn_and_gc_disabled():
    class TrackedBlk(Blk):
        pass

    class TrackedPhi(Phi):
        pass

    class TrackedAlias(Alias):
        pass

    refs: list[weakref.ref] = []

    def make_and_drop() -> None:
        fn = Fn()
        b0 = TrackedBlk()
        b1 = TrackedBlk()
        fn.blks.extend([b0, b1])
        fn.start = b0
        b0.s1 = b1
        b1.s1 = b0
        b1.pred.append(b0)
        b0.pred.append(b1)
        p = TrackedPhi(blk=[b0, b1])
        p.link = p
        b1.phi = p
        fn.phis.append(p)
        # Detached phi (not reachable from b.phi)
        p_dead = TrackedPhi(blk=[b1])
        fn.phis.append(p_dead)
        a = TrackedAlias()
        a.slot = a
        t = Tmp(alias=a)
        fn.tmp.append(t)
        refs.extend([weakref.ref(b0), weakref.ref(b1), weakref.ref(p), weakref.ref(p_dead), weakref.ref(a)])

    enabled = gc.isenabled()
    gc.disable()
    try:
        make_and_drop()
        assert len(refs) == 5
        assert all(r() is None for r in refs)
    finally:
        if enabled:
            gc.enable()
