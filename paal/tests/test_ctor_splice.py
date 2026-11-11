"""
A constructor splice (docs/54): `Cls(args)` / `Cls(k=v)` with a plain class whose __init__ only stores into the
fresh instance is allocated at the call and __init__'s body spliced - self owned in the body's local 0, the stores
through the attribute-store cache, the instance the result. Positional and keyword calls (keyword-only parameters
included), a computed field, a property read of an argument, references balanced, a deopt inside the body discarding
the half-built instance, and the class changed under the plan.
"""
import dis
import sys

from .. import get_code_state
from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import wait_jit_idle


_SRC = """
class Ctx:
    def __init__(self, pipe):
        self._pipe = pipe

    @property
    def pipeline(self):
        return self._pipe

class Ref:
    def __init__(self, *, _context):     # the real program's IoPipelineHandlerRef: a keyword-only parameter
        self._context = _context
        self._pipeline = _context.pipeline

class Point:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.s = x + y

def make_ref(ctx):
    return Ref(_context=ctx)

def make_point(x, y):
    return Point(x, y)
"""


def _call_offsets(fn):  # noqa: ANN001, ANN202
    return [i.offset for i in dis.get_instructions(fn) if i.opname in ('CALL', 'CALL_KW')]


def test_constructors_are_spliced() -> None:
    ns: dict = {}
    exec(compile(_SRC, '<ctor>', 'exec'), ns)  # noqa: S102
    make_ref, make_point = ns['make_ref'], ns['make_point']
    ctx_cls, ref_cls, point_cls = ns['Ctx'], ns['Ref'], ns['Point']
    pipe = object()
    ctx = ctx_cls(pipe)
    with jit_session(threshold=1, specialize=True):
        for fn, args in ((make_ref, (ctx,)), (make_point, (3, 4))):
            drive_to_optimized(fn, *args)  # (and the classes' __init__ and the getter compile and record feedback)
            md = dict(get_compiled_metadata(fn) or {})
            for _ in range(8):
                if md.get('ctor_splices'):
                    break
                for _ in range(100):
                    fn(*args)
                wait_jit_idle()
                md = dict(get_compiled_metadata(fn) or {})
            assert md.get('ctor_splices') == tuple(_call_offsets(fn)), (fn.__name__, md)
        r = make_ref(ctx)
        assert type(r) is ref_cls and r._context is ctx and r._pipeline is pipe
        p = make_point(3, 4)
        assert type(p) is point_cls and (p.x, p.y, p.s) == (3, 4, 7)
        # balanced: the arguments gain exactly the references the instances hold, and lose them with the instances
        base = get_code_state(make_ref)['deopts'], get_code_state(make_point)['deopts']
        before = sys.getrefcount(ctx), sys.getrefcount(pipe)
        kept = [make_ref(ctx) for _ in range(100)]
        assert sys.getrefcount(ctx) == before[0] + 100 and sys.getrefcount(pipe) == before[1] + 100
        del kept
        assert (sys.getrefcount(ctx), sys.getrefcount(pipe)) == before
        for i in range(200):
            assert make_point(i, 1).s == i + 1
        assert (get_code_state(make_ref)['deopts'], get_code_state(make_point)['deopts']) == base
        # a deopt inside the body (the int add meets a str): the half-built instance is discarded, the interpreter
        # constructs the real one
        q = make_point('a', 'b')
        assert (q.x, q.y, q.s) == ('a', 'b', 'ab')
        assert get_code_state(make_point)['deopts'] == base[1] + 1
        # the class changed under the plan: its version moves, the general call constructs
        point_cls.__init__ = lambda self, x, y: setattr(self, 'z', x * y)
        z = make_point(6, 7)
        assert z.z == 42 and not hasattr(z, 's')
