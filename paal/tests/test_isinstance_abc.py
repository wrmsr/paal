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

from .. import _rt
from .. import get_code_state
from .. import get_compiled_metadata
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
    check_code = abc.ABCMeta.__instancecheck__.__code__
    with jit_session(threshold=1, specialize=True, call_stats=True):
        md = drive_to_optimized(is_mapping, {})
        assert md.get('builtin_calls'), md
        assert is_mapping({}) is True and is_mapping(ns['Virtual']()) is True and is_mapping([]) is False
        # the method's frame is not entered for the next 300 answers: the plan calls _abc_instancecheck itself
        frames = get_code_state(check_code)['native_calls'], get_code_state(check_code)['counter']
        for _ in range(100):
            assert is_mapping({}) is True
            assert is_mapping(ns['Virtual']()) is True
            assert is_mapping(42) is False
        assert (get_code_state(check_code)['native_calls'], get_code_state(check_code)['counter']) == frames
        # a metaclass with its own __instancecheck__ is not ABCMeta: the override runs
        drive_to_optimized(is_anything, 1)
        before = loud.seen
        assert is_anything(object()) is True
        assert loud.seen == before + 1
        assert (get_compiled_metadata(is_anything) or {}).get('builtin_calls')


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
    is_shape, shape, square, blob = ns['is_shape'], ns['Shape'], ns['Square'], ns['Blob']
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(is_shape, square())
        assert _rt.abc_remembered(blob, shape) is None  # (never asked)
        assert is_shape(square()) is True and is_shape(blob()) is False and is_shape(7) is False
        assert _rt.abc_remembered(square, shape) is True
        assert _rt.abc_remembered(blob, shape) is False
        assert _rt.abc_remembered(int, shape) is False
        for _ in range(200):
            assert is_shape(square()) is True and is_shape(blob()) is False and is_shape(7) is False
        # ... as the instance's type: a plain class is itself an instance of `type`
        assert is_shape(blob) is False and _rt.abc_remembered(type, shape) is False


def test_a_register_asks_again() -> None:
    ns = _memory()
    is_shape, shape, late = ns['is_shape'], ns['Shape'], ns['Late']
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(is_shape, late())
        for _ in range(50):
            assert is_shape(late()) is False
        assert _rt.abc_remembered(late, shape) is False
        token = abc.get_cache_token()
        shape.register(late)
        assert abc.get_cache_token() != token
        assert _rt.abc_remembered(late, shape) is None  # (the counter moved: nothing is remembered)
        for _ in range(50):
            assert is_shape(late()) is True
        assert _rt.abc_remembered(late, shape) is True
        # a register on another ABC altogether moves the same counter: asked again, the same answer
        ns['Other'].register(ns['Blob'])
        assert _rt.abc_remembered(late, shape) is None
        assert is_shape(late()) is True and _rt.abc_remembered(late, shape) is True


def test_a_changed_type_asks_again_and_gets_the_interpreters_answer() -> None:
    # Sized answers by its __subclasshook__ - is there a __len__ in the mro. The interpreter keeps its "no" for a
    # class that grows one later (its negative cache stands until some `register`); so must this: the type's new
    # version only means the C function is asked, and it still says no.
    ns = _memory()
    is_sized, odd = ns['is_sized'], ns['Odd']
    sized = collections.abc.Sized
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(is_sized, odd())
        assert is_sized(odd()) is False and _rt.abc_remembered(odd, sized) is False
        odd.__len__ = lambda self: 0
        assert _rt.abc_remembered(odd, sized) is None  # (another version of the type: another key)
        assert is_sized(odd()) is isinstance(odd(), sized) is False
        sized.register(ns['Late'])  # (any register: the interpreter's negative cache is void, the hook runs again)
        assert is_sized(odd()) is isinstance(odd(), sized) is True
        del odd.__len__
        assert is_sized(odd()) is isinstance(odd(), sized) is True  # (and its "yes" stands, as the interpreter's)


def test_a_type_with_its_own_class_attribute_is_not_remembered() -> None:
    ns = _memory()
    is_mapping, mask = ns['is_mapping'], ns['Mask']
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(is_mapping, mask())
        assert is_mapping(mask()) is True
        assert _rt.abc_remembered(mask, collections.abc.Mapping) is None
        mask.looks_like = list
        assert is_mapping(mask()) is False
        mask.looks_like = dict
        assert is_mapping(mask()) is True


def test_a_tuple_with_an_abc_in_it() -> None:
    ns = _memory()
    shape, square, blob, loud = ns['Shape'], ns['Square'], ns['Blob'], ns['Loud']
    cases = [square(), blob(), 'text', 7, 2.5, b'raw', None, [], square]
    with jit_session(threshold=1, specialize=True):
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
        for _ in range(5):
            # (a `register` in another thread - the compile thread importing a module that makes one - forgets every
            # answer: asked again then. Seen once, with the machine loaded.)
            if _rt.abc_remembered(blob, shape) is False and _rt.abc_remembered(square, shape) is True:
                break
            assert ns['shape_or_int'](blob()) is False and ns['shape_or_int'](square()) is True
        assert _rt.abc_remembered(blob, shape) is False and _rt.abc_remembered(square, shape) is True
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
    with jit_session(threshold=1, specialize=True):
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

    with jit_session(threshold=1, specialize=True):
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
