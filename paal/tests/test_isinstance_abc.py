"""
isinstance against an ABC (docs/54): ABCMeta.__instancecheck__ is a Python method around _abc._abc_instancecheck;
the builtin call plan calls that C function directly while ABCMeta is at the version the plan pinned. The answers are
the ABC's - a registered virtual subclass included - and a metaclass that overrides __instancecheck__ keeps its own.

And its answers remembered (docs/60): by the instance's type and the class, each at its version, under the abc
module's invalidation counter - so a `register` anywhere, or a change to either type, asks the C function again.
"""
import abc
import collections.abc
import importlib
import threading
import time

import pytest

from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend


_SRC = """
import abc
import collections.abc

class Virtual:
    pass

collections.abc.Mapping.register(Virtual)

class Loud(abc.ABCMeta):
    seen = 0
    def __instancecheck__(cls, instance):
        Loud.seen += 1
        return True

class Anything(metaclass=Loud):
    pass

def is_mapping(x):
    return isinstance(x, collections.abc.Mapping)

def is_anything(x):
    return isinstance(x, Anything)
"""


def test_an_abc_isinstance_runs_without_the_python_frame() -> None:
    ns: dict = {}
    exec(compile(_SRC, '<abc>', 'exec'), ns)  # noqa: S102
    is_mapping, is_anything, loud = ns['is_mapping'], ns['is_anything'], ns['Loud']
    with jit_session(threshold=1):
        drive_to_optimized(is_mapping, {})
        assert is_mapping({}) is True and is_mapping(ns['Virtual']()) is True and is_mapping([]) is False
        for _ in range(100):
            assert is_mapping({}) is True
            assert is_mapping(ns['Virtual']()) is True
            assert is_mapping(42) is False
        # a metaclass with its own __instancecheck__ is not ABCMeta: the override runs
        drive_to_optimized(is_anything, 1)
        before = loud.seen
        assert is_anything(object()) is True
        assert loud.seen == before + 1


_MEMORY_SRC = """
import abc
import collections.abc

class Shape(abc.ABC):
    pass

class Square(Shape):
    pass

class Other(abc.ABC):
    pass

class Blob:
    pass

class Late:
    pass

class Odd:
    pass

class Mask:
    looks_like = dict
    @property
    def __class__(self):
        return Mask.looks_like

class Loud(abc.ABCMeta):
    seen = 0
    def __instancecheck__(cls, instance):
        Loud.seen += 1
        return True

class Anything(metaclass=Loud):
    pass

def is_shape(x):
    return isinstance(x, Shape)

def is_sized(x):
    return isinstance(x, collections.abc.Sized)

def is_mapping(x):
    return isinstance(x, collections.abc.Mapping)

def str_or_shape(x):
    return isinstance(x, (str, Shape))

def shape_or_int(x):
    return isinstance(x, (Shape, int))

def shape_or_anything(x):
    return isinstance(x, (Shape, Anything))

def nested(x):
    return isinstance(x, (bytes, (Shape, (float,)), int | str))
"""


def _memory() -> dict:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    ns: dict = {}
    exec(compile(_MEMORY_SRC, '<abc_memory>', 'exec'), ns)  # noqa: S102
    return ns


def test_answers_are_remembered() -> None:
    ns = _memory()
    is_shape, square, blob = ns['is_shape'], ns['Square'], ns['Blob']
    with jit_session(threshold=1):
        drive_to_optimized(is_shape, square())
        assert is_shape(square()) is True and is_shape(blob()) is False and is_shape(7) is False
        for _ in range(200):
            assert is_shape(square()) is True and is_shape(blob()) is False and is_shape(7) is False
        assert is_shape(blob) is False


def test_a_register_asks_again() -> None:
    ns = _memory()
    is_shape, shape, late = ns['is_shape'], ns['Shape'], ns['Late']
    with jit_session(threshold=1):
        drive_to_optimized(is_shape, late())
        for _ in range(50):
            assert is_shape(late()) is False
        token = abc.get_cache_token()
        shape.register(late)
        assert abc.get_cache_token() != token
        for _ in range(50):
            assert is_shape(late()) is True
        ns['Other'].register(ns['Blob'])
        assert is_shape(late()) is True


def test_a_changed_type_asks_again_and_gets_the_interpreters_answer() -> None:
    ns = _memory()
    is_sized, odd = ns['is_sized'], ns['Odd']
    sized = collections.abc.Sized
    with jit_session(threshold=1):
        drive_to_optimized(is_sized, odd())
        assert is_sized(odd()) is False
        odd.__len__ = lambda self: 0
        assert is_sized(odd()) is isinstance(odd(), sized) is False
        sized.register(ns['Late'])
        assert is_sized(odd()) is isinstance(odd(), sized) is True
        del odd.__len__
        assert is_sized(odd()) is isinstance(odd(), sized) is True


def test_a_type_with_its_own_class_attribute_is_not_remembered() -> None:
    ns = _memory()
    is_mapping, mask = ns['is_mapping'], ns['Mask']
    with jit_session(threshold=1):
        drive_to_optimized(is_mapping, mask())
        assert is_mapping(mask()) is True
        mask.looks_like = list
        assert is_mapping(mask()) is False
        mask.looks_like = dict
        assert is_mapping(mask()) is True


def test_a_tuple_with_an_abc_in_it() -> None:
    ns = _memory()
    shape, square, blob, loud = ns['Shape'], ns['Square'], ns['Blob'], ns['Loud']
    cases = [square(), blob(), 'text', 7, 2.5, b'raw', None, [], square]  # type: ignore[var-annotated]
    with jit_session(threshold=1):
        for name, classes in (
                ('str_or_shape', (str, shape)),
                ('shape_or_int', (shape, int)),
                ('nested', (bytes, (shape, (float,)), int | str)),
        ):
            fn = ns[name]
            drive_to_optimized(fn, square())
            for _ in range(3):
                for x in cases:
                    assert fn(x) is isinstance(x, classes), (name, x)
        # in order, each item once: a yes from the ABC never reaches the next item's __instancecheck__; a no does
        fn = ns['shape_or_anything']
        drive_to_optimized(fn, square())
        before = loud.seen
        assert fn(square()) is True
        assert loud.seen == before
        assert fn(blob()) is True
        assert loud.seen == before + 1


def test_the_debugging_helpers_until_the_next_register() -> None:
    # CAVEATS.md: `_abc_caches_clear` and `_abc_registry_clear` empty an ABC's sets and move no counter, so what is
    # remembered here stands where the interpreter computes afresh. From the next `register` - anywhere - on, the
    # two agree again.
    ns = _memory()
    is_shape, shape, late = ns['is_shape'], ns['Shape'], ns['Late']
    with jit_session(threshold=1):
        drive_to_optimized(is_shape, late())
        shape.register(late)
        assert is_shape(late()) is True
        shape._abc_caches_clear()  # noqa: SLF001
        assert is_shape(late()) is isinstance(late(), shape) is True  # (computed afresh: registered, still a yes)
        shape._abc_registry_clear()  # noqa: SLF001
        shape._abc_caches_clear()  # noqa: SLF001
        ns['Other'].register(ns['Odd'])
        for _ in range(3):
            assert is_shape(late()) is isinstance(late(), shape) is False


def test_threads_asking_while_classes_are_registered() -> None:
    # stable pairs keep their answers whatever is registered meanwhile, and a class's answer goes from no to yes
    # once, at its own registration - never back (a torn or stale entry would show as either).
    #
    # ... except where the interpreter's own goes back (docs/70). `_abc._abc_subclasscheck` adds a class it found
    # nothing for to the negative cache as its last step, whatever has happened since it looked: a `register` of
    # that very class and another thread's emptying of the cache in between leave a stale no in a cache that is
    # current again, and a registered class - which the positive cache never holds, the registry answering each
    # time - is then no until the next `register` anywhere. With no JIT at all this test's two assertions, as they
    # were, failed 8 runs in 288 on a loaded machine (once in 144 under the JIT, which only repeats what it is
    # told). So a no after a yes is paal's only if the interpreter, asked directly with nothing registered
    # meanwhile, says yes while paal goes on saying no; and at the end a no must be one the interpreter gives too.
    ns = _memory()
    is_shape, shape, square, blob = ns['is_shape'], ns['Shape'], ns['Square'], ns['Blob']
    check = importlib.import_module('_abc')._abc_instancecheck  # noqa: SLF001
    fresh = [type(f'Fresh{i}', (), {}) for i in range(40)]
    wrong: list[str] = []
    stop = threading.Event()

    def ours_alone(cls: type) -> bool:
        for _ in range(8):
            token = abc.get_cache_token()
            theirs = check(shape, cls())
            ours = is_shape(cls())
            if abc.get_cache_token() == token:
                return theirs is True and ours is not True
        return False

    def ask() -> None:
        registered: set[type] = set()
        while not stop.is_set():
            if is_shape(square()) is not True or is_shape(blob()) is not False or is_shape(7) is not False:
                wrong.append('a stable pair changed its answer')
            for cls in fresh:
                answer = is_shape(cls())
                if answer:
                    registered.add(cls)
                elif cls in registered and ours_alone(cls):
                    wrong.append(f'{cls.__name__} went back to no')

    with jit_session(threshold=1):
        drive_to_optimized(is_shape, square())
        threads = [threading.Thread(target=ask) for _ in range(4)]
        for t in threads:
            t.start()
        for cls in fresh:
            time.sleep(0.01)
            shape.register(cls)
        time.sleep(0.05)
        stop.set()
        for t in threads:
            t.join(timeout=30.0)
        assert not wrong, wrong[:5]
        # every one is registered: yes - or the interpreter's own stale no, repeated (never a no of paal's own)
        assert all(is_shape(cls()) is True or check(shape, cls()) is False for cls in fresh)
