"""
super().method / super().__init__ resolved (docs/54): CPython's LOAD_SUPER_ATTR_METHOD taken one step further - with
`super` the builtin, the class the plan's and self's type at its version, the lookup's answer is the pinned method,
pushed with self: no super object, no bound method. A changed base, another class or a shadowed `super` is the
generic lookup; results never differ.
"""
import dis
import sys

import pytest

from .. import get_code_state
from .. import get_compiled_metadata
from ..runtime import _RUNTIME
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import settle_jit
from ..testing import wait_jit_idle


_SRC = """
class Base:
    def __init__(self, x):
        self.x = x
    def step(self, n):
        return self.x + n

class Mid(Base):
    def step(self, n):
        return super().step(n) * 2

class Leaf(Mid):
    def __init__(self, x):
        super().__init__(x)
        self.tag = 'leaf'
    def step(self, n):
        return super().step(n) + 1

class Plain:
    def __init__(self):
        super().__init__()       # object.__init__: a slot wrapper
        self.ready = True
"""


def _super_offsets(fn) -> list[int]:  # noqa: ANN001
    return [i.offset for i in dis.get_instructions(fn) if i.opname == 'LOAD_SUPER_ATTR']


def _optimized(fn, *args) -> dict:  # noqa: ANN001
    md = dict(drive_to_optimized(fn, *args))
    for _ in range(8):
        if md.get('super_attrs'):
            break
        for _ in range(60):
            fn(*args)
        wait_jit_idle()
        md = dict(get_compiled_metadata(fn) or {})
    return md


@pytest.fixture
def ns() -> dict:
    out: dict = {}
    exec(compile(_SRC, '<super>', 'exec'), out)  # noqa: S102
    return out


def test_super_methods_resolve_to_the_pinned_method(ns: dict) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    leaf_cls, plain_cls = ns['Leaf'], ns['Plain']
    leaf = leaf_cls(3)
    with jit_session(threshold=1, specialize=True):
        step = ns['Leaf'].step
        md = _optimized(step, leaf, 4)
        assert md.get('super_attrs') == tuple(_super_offsets(step)), md.get('super_attrs')
        mid_step = ns['Mid'].step
        md = _optimized(mid_step, leaf, 4)
        assert md.get('super_attrs') == tuple(_super_offsets(mid_step))
        init = leaf_cls.__init__
        md = _optimized(init, leaf, 5)
        assert md.get('super_attrs') == tuple(_super_offsets(init))
        pinit = plain_cls.__init__
        md = _optimized(pinit, plain_cls())
        assert md.get('super_attrs') == tuple(_super_offsets(pinit))  # object.__init__, a slot wrapper
        base = {f.__name__: get_code_state(f)['deopts'] for f in (step, mid_step, init, pinit)}
        for i in range(300):
            assert leaf_cls(i).step(1) == ((i + 1) * 2) + 1
            p = plain_cls()
            assert p.ready is True
        assert {f.__name__: get_code_state(f)['deopts'] for f in (step, mid_step, init, pinit)} == base


def test_super_misses_take_the_generic_lookup(ns: dict) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    leaf_cls, mid_cls, base_cls = ns['Leaf'], ns['Mid'], ns['Base']
    with jit_session(threshold=1, specialize=True):
        step = leaf_cls.step
        assert _optimized(step, leaf_cls(3), 4).get('super_attrs')
        assert leaf_cls(3).step(4) == 15  # ((3 + 4) * 2) + 1
        # a base's method rebound: self's type version moves, the generic lookup finds the new method
        mid_cls.step = lambda self, n: 1000 + n
        assert leaf_cls(3).step(4) == 1005
        del mid_cls.step  # Mid has no step of its own now: super() from Leaf reaches Base.step
        assert leaf_cls(3).step(4) == 8
        # another receiver type: a subclass's version is not the plan's; the generic lookup, the same answer
        sub = type('Sub', (leaf_cls,), {})
        assert sub(1).step(1) == 3
        # `super` shadowed in the module: the first guard misses and the shadow runs
        seen: list = []

        def shadow(*a):  # noqa: ANN002, ANN202
            seen.append(a)
            return base_cls(0)

        ns['super'] = shadow
        assert leaf_cls(3).step(4) == 5  # Base(0).step(4) + 1
        assert seen
        del ns['super']
        assert leaf_cls(3).step(4) == 8


def test_super_keeps_refcounts(ns: dict) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    leaf_cls = ns['Leaf']
    leaf = leaf_cls(3)
    with jit_session(threshold=1, specialize=True):
        step = leaf_cls.step
        assert _optimized(step, leaf, 4).get('super_attrs')

        def batch() -> None:
            for _ in range(200):
                step(leaf, 4)

        # (the class itself is left out: a type's count is deferred under free threading and drifts by one as the
        # per-thread counts merge; a leak would be one per call)
        for _ in range(4):
            # past any recompile still to come - a callee's tier-up re-tiers its caller - and then a window none
            # lands in: a compile pins the functions its plan names, and the one it replaces keeps its own (docs/49),
            # which is two more references to Base.step and no leak
            settle_jit(batch, [step, ns['Mid'].step, ns['Base'].step])
            compiles = _RUNTIME.compiles
            before = (sys.getrefcount(leaf), sys.getrefcount(ns['Base'].step))
            for _ in range(500):
                step(leaf, 4)
            after = (sys.getrefcount(leaf), sys.getrefcount(ns['Base'].step))
            wait_jit_idle()
            if _RUNTIME.compiles == compiles:
                break
        assert after == before


_SRC_SHAPES = """
class Base:
    kind = 'base'

    def __init__(self):
        self.seen = ['base']

    def who(self):
        return 'base-' + type(self).__name__

    @property
    def prop(self):
        return ('prop', type(self).__name__)

    @classmethod
    def make(cls):
        return ('made', cls.__name__)

    def __new__(cls, *a):
        return object.__new__(cls)

class Mid(Base):
    def __init__(self):
        super().__init__()
        self.seen.append('mid')

    def who(self):
        return 'mid>' + super().who()

    def attr(self):
        return super().kind

    def read_prop(self):
        return super().prop

    @classmethod
    def make(cls):
        return ('mid',) + super().make()

    def __new__(cls, *a):
        return super().__new__(cls)

    def explicit(self):
        return super(Mid, self).who()

    def missing(self):
        return super().nothing_here

    def wrong(self, other):
        return super(Mid, other).who()

class LeafA(Mid):
    pass

class LeafB(Mid):
    def who(self):
        return 'b>' + super().who()

def drive(obj):
    return (obj.seen, obj.who(), obj.attr(), obj.read_prop(), type(obj).make(), obj.explicit())
"""


def _shape_outcome(fn, *args):  # noqa: ANN001, ANN002, ANN202
    try:
        return 'ok', fn(*args)
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, str(e)


def test_super_with_many_selfs_matches_the_interpreter() -> None:
    # docs/55: a super() lookup no plan took - its self of several types - is CPython's direct lookup
    # (_PySuper_Lookup), not a super object: methods, plain attributes, properties, classmethods, __new__, the
    # explicit form, a missing name and a self that is no instance, each as the interpreter has it
    ns: dict = {}
    exec(compile(_SRC_SHAPES, '<super-shapes>', 'exec'), ns)  # noqa: S102
    ref: dict = {}
    exec(compile(_SRC_SHAPES, '<super-shapes>', 'exec'), ref)  # noqa: S102
    kinds = ('Mid', 'LeafA', 'LeafB')
    with jit_session(threshold=1, specialize=True):
        for _ in range(60):
            for k in kinds:
                assert ns['drive'](ns[k]()) == ref['drive'](ref[k]())
        wait_jit_idle()
        for _ in range(200):
            for k in kinds:
                assert ns['drive'](ns[k]()) == ref['drive'](ref[k]())
        for k in kinds:
            assert _shape_outcome(ns[k]().missing) == _shape_outcome(ref[k]().missing)
            assert _shape_outcome(ns[k]().missing)[0] == 'AttributeError'
            assert _shape_outcome(ns[k]().wrong, object()) == _shape_outcome(ref[k]().wrong, object())
            assert _shape_outcome(ns[k]().wrong, object())[0] == 'TypeError'
        # `super` rebound: whatever it is now is called, as the interpreter calls it

        class Fake:
            def __init__(self, *a) -> None:  # noqa: ANN002
                pass

            def who(self) -> str:
                return 'fake'

            kind = 'fake-kind'

        mid = ns['Mid']()
        ns['super'] = Fake
        assert mid.explicit() == 'fake'
        assert mid.attr() == 'fake-kind'
        del ns['super']
        assert mid.explicit() == 'base-Mid'
        assert mid.attr() == 'base'
