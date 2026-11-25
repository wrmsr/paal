"""
Recorded types are noted, not searched for (docs/63). A feedback word holds a borrowed type pointer, which a readout
must not dereference; it used to resolve one by looking it up among every live type - object's subclass graph, walked
inside a stop-the-world pause, once per readout. Now the generated code notes a type with the runtime as it first
stores the type's address into a word, the runtime holds what was noted weakly, and an address resolves to the type
noted at it while that type lives.
"""
import gc
import threading
import time
import weakref

from .. import _rt
from ..testing import jit_session
from ..testing import wait_jit_idle


def _dies(ref: weakref.ref, *, settle: bool = True, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while ref() is not None and time.monotonic() < deadline:
        if settle:
            _rt.settle_noted_types()
        gc.collect()
    return ref() is None


##
# the registry


def test_a_noted_type_resolves_at_its_address_and_nothing_else_does() -> None:
    class Noted:
        pass

    class NotNoted:
        pass

    _rt.note_type(Noted)
    assert _rt.noted_type(id(Noted)) is Noted
    assert _rt.noted_type(id(NotNoted)) is None
    assert _rt.noted_type(id(Noted()) & ~7) is None  # (an address that is no type's)
    assert _rt.noted_type(8) is None
    _rt.settle_noted_types()
    assert _rt.noted_type(id(Noted)) is Noted  # (held weakly now: the same answer)
    _rt.note_type(Noted)
    assert _rt.noted_type(id(Noted)) is Noted


def test_a_static_type_is_only_marked() -> None:
    for tp in (int, str, dict, type(None), weakref.ref):
        _rt.note_type(tp)
        assert _rt.noted_type(id(tp)) is tp
    _rt.settle_noted_types()
    assert _rt.noted_type(id(int)) is int


def test_noting_a_type_does_not_keep_it() -> None:
    class Gone:
        pass

    addr = id(Gone)
    ref = weakref.ref(Gone)
    _rt.note_type(Gone)
    del Gone
    assert _dies(ref)
    assert _rt.noted_type(addr) is None


def test_a_noted_type_is_held_only_until_it_is_settled() -> None:
    # Noting is done by running code, mid-instruction, where nothing may be allocated: the registry takes a strong
    # reference there and a compile thread trades it for a weak one. Until then - a poll of that thread - the type
    # is kept; no longer.
    class Held:
        pass

    addr = id(Held)
    ref = weakref.ref(Held)
    _rt.note_type(Held)
    del Held
    for _ in range(3):
        gc.collect()
    held = ref()
    if held is None:
        return  # (a compile thread of an earlier session settled it meanwhile: nothing to see)
    assert _rt.noted_type(addr) is held
    del held
    assert _dies(ref)
    assert _rt.noted_type(addr) is None


def test_the_entries_of_dead_types_are_dropped() -> None:
    before = _rt.noted_types_count()
    for _ in range(4):
        made = [type('Made', (), {}) for _ in range(1000)]
        for tp in made:
            _rt.note_type(tp)
        _rt.settle_noted_types()
        del made, tp
        for _ in range(3):
            gc.collect()
    _rt.settle_noted_types()
    _rt.settle_noted_types()
    assert _rt.noted_types_count() < before + 2100, (before, _rt.noted_types_count())


def test_an_address_noted_again_is_the_new_types() -> None:
    # A type dies and another lands on its address: the entry is the new type's from the moment it is noted.
    for _ in range(200):
        first = type('First', (), {})
        addr = id(first)
        _rt.note_type(first)
        _rt.settle_noted_types()
        ref = weakref.ref(first)
        del first
        if not _dies(ref):
            continue
        assert _rt.noted_type(addr) is None
        later = [type('Later', (), {}) for _ in range(64)]
        again = next((tp for tp in later if id(tp) == addr), None)
        if again is None:
            continue
        assert _rt.noted_type(addr) is None  # (not noted yet: whatever is there now is not vouched for)
        _rt.note_type(again)
        assert _rt.noted_type(addr) is again
        _rt.settle_noted_types()
        assert _rt.noted_type(addr) is again
        return
    # (the allocator never handed the address out again: nothing to check)


def test_noting_from_many_threads() -> None:
    errors: list[BaseException] = []
    stop = threading.Event()

    def note() -> None:
        try:
            for _ in range(300):
                made = [type('Made', (), {}) for _ in range(8)]
                for tp in made:
                    _rt.note_type(tp)
                for tp in made:
                    got = _rt.noted_type(id(tp))
                    assert got is tp, (got, tp)
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    def settle() -> None:
        while not stop.is_set():
            _rt.settle_noted_types()

    settler = threading.Thread(target=settle)
    settler.start()
    threads = [threading.Thread(target=note) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    stop.set()
    settler.join()
    assert not errors, errors[:3]


##
# the generated code


_SRC = """
def read(o):
    return o.x + 1

def make(cls):
    return cls()

def call(o):
    return o()
"""


def test_classes_made_and_recorded_on_many_threads() -> None:
    ns: dict = {'__builtins__': __builtins__}
    exec(compile(_SRC, '<noted-types>', 'exec'), ns)  # noqa: S102
    read = ns['read']
    errors: list[BaseException] = []
    refs: list[weakref.ref] = []
    lock = threading.Lock()

    def work() -> None:
        try:
            for i in range(15):
                # (a fresh function per class: its sites see the class first, and note it - from this thread, while
                # the others do the same and the compile thread settles)
                local: dict = {'__builtins__': __builtins__}
                exec(compile(_SRC, '<noted-types>', 'exec'), local)  # noqa: S102
                cls = type('Made', (), {'x': i})
                with lock:
                    refs.append(weakref.ref(cls))
                o = cls()
                for _ in range(30):
                    assert local['read'](o) == i + 1
                    assert read(o) == i + 1
                    assert type(local['make'](cls)) is cls
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    with jit_session(threshold=1):
        threads = [threading.Thread(target=work) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not errors, errors[:3]
        assert wait_jit_idle(timeout=300.0)
        deadline = time.monotonic() + 30.0
        while any(r() is not None for r in refs) and time.monotonic() < deadline:
            gc.collect()
            time.sleep(0.05)
        alive = sum(r() is not None for r in refs)
    # (a class may be pinned by an optimized compile that planned on it - docs/43 - but not by having been recorded)
    assert alive < len(refs) // 2, (alive, len(refs))
