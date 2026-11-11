"""
isinstance against an ABC (docs/54): ABCMeta.__instancecheck__ is a Python method around _abc._abc_instancecheck;
the builtin call plan calls that C function directly while ABCMeta is at the version the plan pinned. The answers are
the ABC's - a registered virtual subclass included - and a metaclass that overrides __instancecheck__ keeps its own.
"""
import abc

from .. import get_code_state
from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session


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
