"""
Unit, memory-safety, escape, exception-safety, and multithreaded QSBR stress tests for `paal.utils.arena.Arena`
and the zero-naughty-write 512 MiB `mmap` VA Arena Cage.
"""
import ctypes
import gc
import queue
import sys
import threading
import types
import typing as ta
import weakref

import pytest

from ... import _rt
from ...hir.runtime.compiling import CompileReport
from ...hir.testing import check as hir_check
from ...hir.testing import drive as hir_drive
from ...hir.testing import hir_session
from .. import dataclasses as dc
from ..arena import Arena
from ..arena import arena_cage_stats
from ..arena import arena_clear_list
from ..arena import arena_reclaim
from ..arena import is_arena_struct_type


##


@dc.dataclass(slots=True)
@dc.class_struct_options(no_gc=True, arena=True, unboxed=True)
class PodNode:
    op: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    val: int = dc.field(default=0) | dc.field_struct_options(unboxed='i64')
    flag: bool = dc.field(default=False) | dc.field_struct_options(unboxed='bool')


@dc.dataclass(slots=True)
@dc.class_struct_options(no_gc=True, arena=True, unboxed=True)
class ObjNode:
    tag: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    payload: object = None
    extra: list[int] | None = None


@dc.dataclass(slots=True, weakref_slot=True)
@dc.class_struct_options(no_gc=True, arena=True)
class WeakNode:
    x: int = 0


@dc.dataclass(slots=True)
@dc.class_struct_options(no_gc=True)
class NonArenaNode:
    x: int = 0


@dc.dataclass(slots=True)
class GcNode:
    x: int = 0


class GcSubOfArena(ObjNode):
    pass


def test_arena_cage_invariants_and_zero_naughty_header_writes() -> None:
    # Helper count invariant stays <= 30 (currently 29).
    assert len(_rt.get_helper_addrs()) <= 30

    gc.collect()
    arena_reclaim()
    assert arena_cage_stats()['slabs_in_use'] == 0

    st = arena_cage_stats()
    base = st['cage_base']
    size = st['cage_size']
    assert base != 0 and (base & 0xFFFF) == 0
    assert size == 512 * 1024 * 1024

    assert is_arena_struct_type(PodNode)
    assert is_arena_struct_type(ObjNode)
    assert is_arena_struct_type(WeakNode)
    assert not is_arena_struct_type(NonArenaNode)
    assert not is_arena_struct_type(GcNode)
    assert not is_arena_struct_type(GcSubOfArena)
    assert not is_arena_struct_type(int)

    with Arena() as a:
        p = a.alloc(PodNode, 7, 123456789, True)
        assert isinstance(p, PodNode)
        assert not gc.is_tracked(p)
        addr = id(p)
        assert base <= addr < base + size
        assert (addr & 15) == 0  # 16-byte aligned

        # Verify ZERO naughty writes into CPython 3.15t PyObject header:
        # offset 8: uint16_t ob_flags == 0, offset 10: uint8_t ob_mutex == 0, offset 11: uint8_t ob_gc_bits == 0
        ob_flags = ctypes.c_uint16.from_address(addr + 8).value
        ob_gc_bits = ctypes.c_uint8.from_address(addr + 11).value
        assert ob_flags == 0
        assert ob_gc_bits == 0
        assert p.op == 7 and p.val == 123456789 and p.flag is True
        del p

    assert a.closed
    arena_reclaim()
    assert arena_cage_stats()['slabs_in_use'] == 0


def test_arena_decorator_and_type_validation() -> None:
    with pytest.raises(TypeError, match='arena requires slots=True'):
        @dc.dataclass
        @dc.class_struct_options(arena=True)
        class BadNoSlots:
            x: int = 0

    with pytest.raises(TypeError, match='arena requires no_gc=True'):
        @dc.dataclass(slots=True)
        @dc.class_struct_options(arena=True)
        class BadNoNoGc:
            x: int = 0

    with Arena() as a:
        with pytest.raises(TypeError, match='not an arena-enabled'):
            a.alloc(NonArenaNode, 1)
        with pytest.raises(TypeError, match='not an arena-enabled'):
            a.alloc(GcNode, 1)
        with pytest.raises(TypeError, match='not an arena-enabled'):
            a.alloc(GcSubOfArena, 1)
        with pytest.raises(TypeError, match='not an arena-enabled'):
            a.alloc(int, 1)
        with pytest.raises(TypeError):
            a.alloc(123)  # type: ignore[arg-type]

    with pytest.raises(RuntimeError, match='closed Arena'):
        a.alloc(PodNode, 1)


def test_arena_object_slots_kwargs_weakrefs_and_init_exception_safety() -> None:
    gc.collect()
    arena_reclaim()
    assert arena_cage_stats()['slabs_in_use'] == 0

    @dc.dataclass(slots=True)
    @dc.class_struct_options(no_gc=True, arena=True)
    class ExplodingNode:
        a: object = None
        b: int = 0

        def __post_init__(self) -> None:
            if self.b < 0:
                raise ValueError('boom')

    sentinel_obj = ['payload']
    rc0 = sys.getrefcount(sentinel_obj)
    tp_rc0 = sys.getrefcount(ObjNode)

    with Arena() as a:
        n1 = a.alloc(ObjNode, 42, payload=sentinel_obj, extra=[1, 2, 3])
        assert n1.tag == 42 and n1.payload is sentinel_obj and n1.extra == [1, 2, 3]
        assert sys.getrefcount(sentinel_obj) == rc0 + 1

        # Weakref clears cleanly on arena object death.
        w = a.alloc(WeakNode, 99)
        wr = weakref.ref(w)
        assert wr() is w
        del w
        assert wr() is None

        # Exception in __init__ / __post_init__ must decref already-bound fields and decrement slab live count.
        with pytest.raises(ValueError, match='boom'):
            a.alloc(ExplodingNode, sentinel_obj, -1)
        assert sys.getrefcount(sentinel_obj) == rc0 + 1

        del n1

    assert sys.getrefcount(sentinel_obj) == rc0
    assert sys.getrefcount(ObjNode) == tp_rc0
    arena_reclaim()
    assert arena_cage_stats()['slabs_in_use'] == 0


def test_arena_escape_past_close_and_slab_reclamation() -> None:
    gc.collect()
    arena_reclaim()
    assert arena_cage_stats()['slabs_in_use'] == 0

    escaped: list[ObjNode] = []
    a = Arena()
    for i in range(2500):  # Spans multiple 64 KiB slabs
        node = a.alloc(ObjNode, i, payload=f's{i}')
        if i % 100 == 0:
            escaped.append(node)
    assert a.stats()['slabs'] >= 2
    a.close()
    assert a.closed

    # Slabs containing escaped objects stay alive and valid after close() + reclaim()!
    arena_reclaim()
    assert arena_cage_stats()['slabs_in_use'] >= 1
    for idx, node in enumerate(escaped):
        assert node.tag == idx * 100
        assert node.payload == f's{idx * 100}'

    del node
    escaped.clear()
    arena_reclaim()
    assert arena_cage_stats()['slabs_in_use'] == 0


def test_arena_streaming_open_slab_cap_and_oversized_fallback() -> None:
    gc.collect()
    arena_reclaim()
    assert arena_cage_stats()['slabs_in_use'] == 0

    # Allocate > 40 slabs worth of transient objects in ONE open arena; streaming cap keeps in-use slabs bounded!
    with Arena() as a:
        for i in range(60_000):
            n = a.alloc(PodNode, i & 0xFFFF, i, (i & 1) != 0)
            assert n.val == i
        del n
        st_mid = arena_cage_stats()
        assert st_mid['slabs_in_use'] <= 36

    arena_reclaim()
    assert arena_cage_stats()['slabs_in_use'] == 0

    # Oversized struct (> 4096 bytes) falls back cleanly outside the VA cage.
    big_members = [(f'f{i}', 'i64') for i in range(520)]  # > 4160 bytes
    big_struct = _rt.make_struct_type(f'{__name__}.BigStruct', (object,), None, big_members, no_gc=True, arena=True)
    assert is_arena_struct_type(big_struct)
    st = arena_cage_stats()
    with Arena() as a:
        big = a.alloc(big_struct)
        addr = id(big)
        assert not (st['cage_base'] <= addr < st['cage_base'] + st['cage_size'])
        del big
    arena_reclaim()
    assert arena_cage_stats()['slabs_in_use'] == 0


def test_arena_multithreaded_cross_thread_escape_and_qsbr_stress() -> None:
    gc.collect()
    arena_reclaim()
    assert arena_cage_stats()['slabs_in_use'] == 0

    q: queue.Queue[list[ObjNode] | None] = queue.Queue()
    errors: list[BaseException] = []

    def producer(tid_idx: int) -> None:
        try:
            for r in range(12):
                a = Arena()
                batch: list[ObjNode] = []
                for i in range(400):
                    n = a.alloc(ObjNode, tid_idx * 10_000 + r * 500 + i, payload=(tid_idx, r, i))
                    if i % 4 == 0:
                        batch.append(n)
                # Alternate closing BEFORE vs AFTER handoff to consumer thread!
                if r % 2 == 0:
                    a.close()
                    q.put(batch)
                else:
                    q.put(batch)
                    a.close()
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            arena_reclaim()

    def consumer() -> None:
        try:
            while True:
                batch = q.get()
                if batch is None:
                    break
                for n in batch:
                    assert isinstance(n, ObjNode)
                    assert isinstance(n.payload, tuple)
                    t_i, r_i, i_i = n.payload
                    assert n.tag == t_i * 10_000 + r_i * 500 + i_i
                batch.clear()
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            arena_reclaim()

    producers = [threading.Thread(target=producer, args=(k,)) for k in range(3)]
    consumers = [threading.Thread(target=consumer) for _ in range(3)]
    for t in consumers + producers:
        t.start()
    for t in producers:
        t.join()
    for _ in consumers:
        q.put(None)
    for t in consumers:
        t.join()

    # Also test foreign-thread GC of an unclosed Arena!
    unclosed_holder: list[Arena | None] = [None]
    escaped_holder: list[ObjNode | None] = [None]

    def creator() -> None:
        a = Arena()
        escaped_holder[0] = a.alloc(ObjNode, 777, payload='foreign')
        unclosed_holder[0] = a

    ct = threading.Thread(target=creator)
    ct.start()
    ct.join()
    # Drop the unclosed Arena on the MAIN thread after creator exited!
    unclosed_holder[0] = None
    assert escaped_holder[0] is not None and escaped_holder[0].tag == 777
    escaped_holder[0] = None

    assert not errors, errors
    gc.collect()
    arena_reclaim()
    assert arena_cage_stats()['slabs_in_use'] == 0


@dc.dataclass(slots=True, init=False)
@dc.class_struct_options(no_gc=True, arena=True, unboxed=True)
class BareArenaNode:
    val: int = dc.field(default=0) | dc.field_struct_options(unboxed='i64')


@dc.dataclass(slots=True)
@dc.class_struct_options(no_gc=True, arena=True, unboxed=True)
class BigInitArenaNode:
    a: int = dc.field(default=0) | dc.field_struct_options(unboxed='i64')
    b: int = dc.field(default=0) | dc.field_struct_options(unboxed='i64')
    tag: object = None

    def __init__(self, a: int = 0, b: int = 0, tag: object = None) -> None:
        # Deliberately include a loop so `__init__` exceeds inline splicing and exercises `CallBound ctor` + arena.
        acc = a
        for i in range(4):
            acc += b + i
        self.a = acc
        self.b = b
        self.tag = tag


@dc.dataclass(slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class ExplodingArenaNode:
    payload: object = None
    code: int = 0

    def __post_init__(self) -> None:
        if self.code < 0:
            raise ValueError('arena init boom')


class _ArenaHolder:
    __slots__ = ('_arena',)

    def __init__(self, arena: Arena) -> None:
        self._arena = arena

    def make(self, tag: int, payload: object) -> ObjNode:
        return self._arena.alloc(ObjNode, tag, payload=payload)


class _FakeArena:
    __slots__ = ()

    def alloc(self, cls: type, *args: object, **kwargs: object) -> object:
        return cls(*args, **kwargs)


def test_arena_hir_jit_inline_bump_splicing_and_exceptions() -> None:
    gc.collect()
    arena_reclaim()
    assert arena_cage_stats()['slabs_in_use'] == 0

    reports: dict[types.CodeType, CompileReport] = {}

    def on_compile(code: types.CodeType, report: CompileReport) -> None:
        reports[code] = report

    def make_pods(a: Arena, n: int) -> int:
        tot = 0
        for i in range(n):
            p = a.alloc(PodNode, i, i * 3, (i & 1) != 0)
            tot += p.op + p.val + (1 if p.flag else 0)
        return tot

    def make_objs_kw(a: Arena, n: int, tag_obj: object) -> int:
        xs: list[ObjNode] = []
        for i in range(n):
            xs.append(a.alloc(ObjNode, i, payload=tag_obj))
        tot = 0
        for x in xs:
            tot += x.tag
        xs.clear()
        return tot

    def make_bare(a: Arena, n: int) -> int:
        tot = 0
        for i in range(n):
            b = a.alloc(BareArenaNode)
            b.val = i
            tot += b.val
        return tot

    def make_big_init(a: Arena, n: int, tag_obj: object) -> int:
        tot = 0
        for i in range(n):
            node = a.alloc(BigInitArenaNode, i, 2, tag=tag_obj)
            tot += node.a + node.b
        return tot

    def make_from_holder(h: _ArenaHolder, n: int, tag_obj: object) -> int:
        tot = 0
        for i in range(n):
            node = h.make(i, tag_obj)
            tot += node.tag
        return tot

    def make_non_frameless_closed(a: Arena) -> int:
        try:
            p = a.alloc(PodNode, 1, 2, True)
            return p.op + p.val
        except RuntimeError:
            return -99

    def make_exploding(a: Arena, payload: object, code: int) -> int:
        node = a.alloc(ExplodingArenaNode, payload, code)
        return node.code

    def _req(fn: object) -> CompileReport:
        rep = reports.get(getattr(fn, '__code__'))
        assert rep is not None, f'{fn} was not compiled'
        assert rep.kind == 'hir' and rep.code_bytes > 0, rep
        return rep

    tag_obj = ['jit-payload']
    rc0 = sys.getrefcount(tag_obj)

    with hir_session(on_compile=on_compile):
        # 1. PodNode inline bump + spliced __init__ (frameless, multi-slab, 0 steady-state deopts)
        with Arena() as a:
            hir_drive(make_pods, [(a, 32)])
            rep_pods = _req(make_pods)
            assert 'AllocInstance PodNode arena' in rep_pods.graph_text, rep_pods.graph_text
            assert rep_pods.frameless is True, rep_pods.graph_text
            assert rep_pods.generic == 0 and rep_pods.count('Leaf') == 0, rep_pods.graph_text
            d0 = _rt.get_code_state(make_pods.__code__)['deopts']
            assert make_pods(a, 5000) == sum(i + i * 3 + (i & 1) for i in range(5000))
            assert _rt.get_code_state(make_pods.__code__)['deopts'] == d0

        # 2. ObjNode CALL_KW inline bump + spliced __init__ (0 deopts, refcount safe)
        with Arena() as a:
            hir_drive(make_objs_kw, [(a, 24, tag_obj)])
            rep_objs = _req(make_objs_kw)
            assert 'AllocInstance ObjNode arena' in rep_objs.graph_text, rep_objs.graph_text
            assert rep_objs.generic == 0, rep_objs.graph_text
            d0 = _rt.get_code_state(make_objs_kw.__code__)['deopts']
            assert make_objs_kw(a, 3000, tag_obj) == sum(range(3000))
            assert _rt.get_code_state(make_objs_kw.__code__)['deopts'] == d0

        # 3. 0-arg object.__init__ fast path (`BareArenaNode`)
        with Arena() as a:
            hir_drive(make_bare, [(a, 24)])
            rep_bare = _req(make_bare)
            assert 'AllocInstance BareArenaNode arena' in rep_bare.graph_text, rep_bare.graph_text
            assert rep_bare.frameless is True, rep_bare.graph_text
            assert make_bare(a, 1000) == sum(range(1000))

        # 4. Un-spliced big __init__ (`CallBound ctor` + `AllocInstance ... arena`)
        with Arena() as a:
            hir_drive(make_big_init, [(a, 12, tag_obj)])
            rep_big = _req(make_big_init)
            assert 'AllocInstance BigInitArenaNode arena' in rep_big.graph_text, rep_big.graph_text
            assert 'CallBound' in rep_big.graph_text and 'ctor' in rep_big.graph_text, rep_big.graph_text
            assert make_big_init(a, 50, tag_obj) == sum((i + 2 * 4 + 6) + 2 for i in range(50))

        # 5. Owned arena expression (`self._arena.alloc(...)` inside spliced `Holder.make`)
        with Arena() as a:
            holder = _ArenaHolder(a)
            hir_drive(make_from_holder, [(holder, 24, tag_obj)])
            rep_h = _req(make_from_holder)
            assert 'AllocInstance ObjNode arena' in rep_h.graph_text, rep_h.graph_text
            assert make_from_holder(holder, 200, tag_obj) == sum(range(200))

        def _expect_raises(exc_cls: type[BaseException], substr: str, fn: ta.Callable[[], object]) -> None:
            msg: str | None = None
            try:
                fn()
            except exc_cls as exc:
                msg = str(exc)
            assert msg is not None, f'expected {exc_cls.__name__} matching {substr!r}'
            assert substr in msg, msg

        # 6. Closed-arena RuntimeError from frameless, spliced-callee, and non-frameless HIR functions!
        closed_a = Arena()
        closed_a.close()
        _expect_raises(RuntimeError, 'closed Arena', lambda: make_pods(closed_a, 1))
        _expect_raises(RuntimeError, 'closed Arena', lambda: make_bare(closed_a, 1))
        _expect_raises(RuntimeError, 'closed Arena', lambda: make_from_holder(_ArenaHolder(closed_a), 1, tag_obj))

        with Arena() as a:
            hir_drive(make_non_frameless_closed, [(a,)])
            rep_nf = _req(make_non_frameless_closed)
            assert 'AllocInstance PodNode arena' in rep_nf.graph_text, rep_nf.graph_text
        assert make_non_frameless_closed(closed_a) == -99

        # 7. Polymorphic non-Arena `.alloc` object must cleanly deopt via GuardType Arena without crashing!
        assert make_pods(_FakeArena(), 5) == sum(i + i * 3 + (i & 1) for i in range(5))  # type: ignore[arg-type]

        # 8. Exception inside spliced __init__ / __post_init__ from HIR: 0 refcount leaks, 0 slab leaks!
        with Arena() as a:
            hir_drive(make_exploding, [(a, tag_obj, 5)])
            rep_ex = _req(make_exploding)
            assert 'AllocInstance ExplodingArenaNode arena' in rep_ex.graph_text, rep_ex.graph_text
            _expect_raises(ValueError, 'arena init boom', lambda: make_exploding(a, tag_obj, -1))
            assert make_exploding(a, tag_obj, 7) == 7

    # 9. Forced-leave parity & `--hir-refs` refcount verification on arena allocations!
    def check_arena_parity(n: int, payload: object) -> int:
        with Arena() as a:
            h = _ArenaHolder(a)
            tot = 0
            for i in range(n):
                p = a.alloc(PodNode, i, i * 2, (i & 1) == 0)
                o = h.make(i, payload)
                b = a.alloc(BareArenaNode)
                b.val = i + 1
                tot += p.val + o.tag + b.val
            return tot

    hir_check(check_arena_parity, [(12, tag_obj), (40, tag_obj)])

    assert sys.getrefcount(tag_obj) == rc0
    gc.collect()
    arena_reclaim()
    assert arena_cage_stats()['slabs_in_use'] == 0


def test_arena_clear_list_pod_nogc_and_shared_fallback() -> None:
    """
    Verify `arena_clear_list(lst)` across:
    - 100% POD arena structs (fast sole-ref batched reclaim);
    - `no_gc` arena structs with object slots (clears slots & decrefs payloads cleanly);
    - Mixed lists containing externally-held shared arena structs (`refcount > 1` must survive!),
      ordinary Python objects (`int`, `str`, `dict`, `list`), and `None`;
    - Empty list & non-list `TypeError` guard;
    - Full slab reclamation (`slabs_in_use == 0`).
    """

    gc.collect()
    arena_reclaim()
    assert arena_cage_stats()['slabs_in_use'] == 0

    payload = object()
    rc0 = sys.getrefcount(payload)

    with Arena() as a:
        # 1. Pure POD arena list across multiple slabs
        pods = [a.alloc(PodNode, i, i * 2, (i & 1) != 0) for i in range(4000)]
        arena_clear_list(pods)
        assert pods == []

        # 2. no_gc arena list with object slots -> payload refcount must return to rc0!
        objs = [a.alloc(ObjNode, i, payload=payload) for i in range(500)]
        assert sys.getrefcount(payload) == rc0 + 500
        arena_clear_list(objs)
        assert objs == []
        assert sys.getrefcount(payload) == rc0

        # 3. Mixed list: shared escaped arena structs + sole-ref arena structs + ordinary Python objects
        shared_pod = a.alloc(PodNode, 7, 42, True)
        shared_obj = a.alloc(ObjNode, 9, payload=payload)
        mixed: list[object] = [
            shared_pod,
            shared_obj,
            a.alloc(PodNode, 1, 2, False),
            a.alloc(ObjNode, 3, payload=payload),
            None,
            12345678901234567890,
            'hello',
            {'k': payload},
            [payload],
        ]
        arena_clear_list(mixed)
        assert mixed == []
        # Shared objects must still be completely intact and valid!
        assert (shared_pod.op, shared_pod.val, shared_pod.flag) == (7, 42, True)
        assert shared_obj.tag == 9 and shared_obj.payload is payload
        assert sys.getrefcount(payload) == rc0 + 1

        # 4. Empty list & invalid argument type
        empty: list[object] = []
        arena_clear_list(empty)
        assert empty == []
        with pytest.raises(TypeError):
            arena_clear_list((1, 2, 3))  # type: ignore[arg-type]

        del shared_pod, shared_obj

    assert sys.getrefcount(payload) == rc0
    gc.collect()
    arena_reclaim()
    assert arena_cage_stats()['slabs_in_use'] == 0
