"""
End-to-end tests for the `x.llpy2.cpy.middle` Cython/mypyc-style hybrid static/dynamic layer:
  1. Unboxed native scalar loops + guarded free-threaded `list` (`PyList_Size` / `PyList_GetItemRef`) and `dict`
     (`PyDict_GetItemRef` / `PyDict_SetItem` / `PyDict_Contains`) fast paths with generic sequence fallbacks.
  2. `@cpy.pyclass` direct native C-struct field fast paths AND `isinstance(obj, Vec2Obj)` type narrowing.
  3. Dynamic Python callbacks via `PyObject_Vectorcall`, list/dict/str literals, `for x in xs:`, and `raise`.
  4. Exact `sys.getrefcount` leak verification on BOTH happy paths AND mid-loop exception unwinding.
  5. 4-thread free-threaded CPython 3.15t concurrent stress test with GIL disabled.
"""
import subprocess
import sys
import sysconfig
import typing as ta
from pathlib import Path

from ....cimport import CHeaderModule
from ....types import Ref
from ....types import f64
from ....types import i64
from ....types import void
from ...types import pyclass
from ...types import pyprop
from ..capi import MIDDLE_CPYTHON_FUNCTIONS
from ..capi import MIDDLE_CPYTHON_MACROS
from ..capi import MIDDLE_CPYTHON_STRUCTS
from ..capi import default_capi_catalog
from ..capi import probe_middle_cpython_header
from ..compiler import MiddleExtensionCompiler
from ..lowering import MiddleAstLowerer
from ..spec import MiddleConfig
from ..spec import get_middle_meta
from ..spec import middle
from ..types import MiddleTypeResolver


##
# `@cpy.pyclass` + `@middle` hybrid functions compiled into a live free-threaded 3.15t `.so`.


@pyclass(doc='Native 2D float vector exposed as a CPython heap type.')
class Vec2Obj:
    x: f64
    y: f64

    def __init__(self: Ref[Vec2Obj], x: f64, y: f64) -> void:
        self.x = x
        self.y = y

    @pyprop(doc='X coordinate.')
    def get_x(self: Ref[Vec2Obj]) -> f64:
        return self.x

    @pyprop(doc='Y coordinate.')
    def get_y(self: Ref[Vec2Obj]) -> f64:
        return self.y


@middle(doc='Hybrid dot product mixing native loops, fast list indexing, and dynamic arithmetic.')
def dot_or_fallback(xs: list[ta.Any], ys: list[ta.Any], scale: i64) -> ta.Any:
    n: i64 = len(xs)
    if len(ys) < n:
        n = len(ys)

    acc: ta.Any = 0
    for i in range(n):
        prod = xs[i] * ys[i]
        acc = acc + prod

    return acc * scale


@middle(doc='Fast dict lookup/contains/set + `for key in items:` + dict literal return.')
def weighted_summary(items: list[ta.Any], weights: dict[ta.Any, ta.Any]) -> dict[ta.Any, ta.Any]:
    counts: dict[ta.Any, ta.Any] = {}
    total: ta.Any = 0
    seen: i64 = 0

    for key in items:
        if key in weights:
            w = weights[key]
            total = total + w
            seen = seen + 1

            if key in counts:
                counts[key] = counts[key] + 1
            else:
                counts[key] = 1

    return {'total': total, 'seen': seen, 'counts': counts}


@middle(doc='Read a dict entry directly via guarded PyDict_GetItemRef (raises KeyError when absent).')
def fast_dict_lookup(d: dict[ta.Any, ta.Any], key: ta.Any) -> ta.Any:
    return d[key]


@middle(doc='Direct C-struct field dot product + in-place scaling on @cpy.pyclass Vec2Obj.')
def vec2_dot_and_scale(a: Vec2Obj, b: Vec2Obj, factor: f64) -> f64:
    dot: f64 = a.x * b.x + a.y * b.y
    a.x = a.x * factor
    a.y = a.y * factor
    return dot


@middle(doc='Type-narrowed isinstance(obj, Vec2Obj) fast path with dynamic PyObject_GetAttrString fallback.')
def poly_norm_sq(obj: ta.Any) -> ta.Any:
    if isinstance(obj, Vec2Obj):
        return obj.x * obj.x + obj.y * obj.y

    return obj.x * obj.x + obj.y * obj.y


@middle(doc='Dynamic callback via PyObject_Vectorcall + list building + mid-loop raise with zero-leak unwind.')
def map_checked(xs: list[ta.Any], fn: ta.Any, limit: i64) -> list[ta.Any]:
    out: list[ta.Any] = []
    for item in xs:
        val = fn(item)
        if val > limit:
            raise ValueError('value exceeded limit')
        out.append(val)

    return out


def test_middle_language_extension_fast_paths_refcounts_and_threads(tmp_path: Path) -> None:
    # 1. Confirm strict layering: core `x.llpy2` knows nothing about `middle` or `cpy`.
    import x.llpy2 as core  # noqa: PLC0415

    assert not hasattr(core, 'middle')
    assert not hasattr(core, 'MiddleExtensionCompiler')

    # 2. Build via compact JSON ABI snapshot (zero C preprocessing during build!).
    live_hdr = probe_middle_cpython_header()
    snap_hdr = CHeaderModule.from_json(live_hdr.to_json(
        structs=MIDDLE_CPYTHON_STRUCTS,
        functions=MIDDLE_CPYTHON_FUNCTIONS,
        constants=MIDDLE_CPYTHON_MACROS,
    ))

    compiler = MiddleExtensionCompiler()
    _, linked = compiler.build_extension(
        py_module_name='llpy2_middle_ext',
        py_header=snap_hdr,
        py_classes=(Vec2Obj,),
        middle_funcs=(
            dot_or_fallback,
            weighted_summary,
            fast_dict_lookup,
            vec2_dot_and_scale,
            poly_norm_sq,
            map_checked,
        ),
        module_doc='Live CPython 3.15t middle-language hybrid extension.',
    )

    ext_suffix = sysconfig.get_config_var('EXT_SUFFIX') or '.so'
    so_path = tmp_path / f'llpy2_middle_ext{ext_suffix}'
    so_path.write_bytes(linked.data)

    probe_script = f"""
import sys, threading, types
sys.path.insert(0, {str(tmp_path)!r})

gil_before = sys._is_gil_enabled() if hasattr(sys, '_is_gil_enabled') else True
import llpy2_middle_ext as m
gil_after = sys._is_gil_enabled() if hasattr(sys, '_is_gil_enabled') else True
assert gil_before == gil_after

# --- 1. Hybrid native + dynamic list fast path + tuple fallback ---
assert m.dot_or_fallback([1, 2, 3, 4], [10, 20, 30, 40], 2) == 600
assert m.dot_or_fallback((2, 3), (5, 7), 10) == 310  # tuple hits slow fallback cleanly!

# Custom Python numeric object verifying full dynamic PyNumber_* dispatch!
class BoxNum:
    def __init__(self, v):
        self.v = v
    def __mul__(self, other):
        return BoxNum(self.v * (other.v if isinstance(other, BoxNum) else other))
    def __add__(self, other):
        return BoxNum(self.v + (other.v if isinstance(other, BoxNum) else other))
    def __radd__(self, other):
        return BoxNum(other + self.v)

b1, b2 = BoxNum(3), BoxNum(4)
rc_b1, rc_b2 = sys.getrefcount(b1), sys.getrefcount(b2)
res_box = m.dot_or_fallback([b1, b2], [10, 20], 5)
assert isinstance(res_box, BoxNum) and res_box.v == 550
assert sys.getrefcount(b1) == rc_b1
assert sys.getrefcount(b2) == rc_b2

# Mid-loop TypeError refcount leak check!
sentinel_a = object()
sentinel_b = BoxNum(7)
bad_xs = [sentinel_b, sentinel_b, sentinel_a, sentinel_b]
good_ys = [2, 3, 4, 5]
rc_sa = sys.getrefcount(sentinel_a)
rc_sb = sys.getrefcount(sentinel_b)
rc_xs = sys.getrefcount(bad_xs)
rc_ys = sys.getrefcount(good_ys)
for _ in range(5):
    try:
        m.dot_or_fallback(bad_xs, good_ys, 1)
        raise AssertionError('expected TypeError')
    except TypeError:
        pass
assert sys.getrefcount(sentinel_a) == rc_sa
assert sys.getrefcount(sentinel_b) == rc_sb
assert sys.getrefcount(bad_xs) == rc_xs
assert sys.getrefcount(good_ys) == rc_ys

# --- 2. Dict fast paths (PyDict_GetItemRef, PyDict_SetItem, PyDict_Contains) + KeyError ---
k_alpha = 'alpha_key_' + str(99)
k_beta = 'beta_key_' + str(88)
weights = {{k_alpha: 10, k_beta: 25}}
items = [k_alpha, 'missing', k_beta, k_alpha]
rc_ka, rc_kb = sys.getrefcount(k_alpha), sys.getrefcount(k_beta)
summary = m.weighted_summary(items, weights)
assert summary == {{'total': 45, 'seen': 3, 'counts': {{k_alpha: 2, k_beta: 1}}}}
del summary
assert sys.getrefcount(k_alpha) == rc_ka
assert sys.getrefcount(k_beta) == rc_kb

assert m.fast_dict_lookup(weights, k_alpha) == 10
try:
    m.fast_dict_lookup(weights, 'absent')
    raise AssertionError('expected KeyError')
except KeyError:
    pass
assert sys.getrefcount(k_alpha) == rc_ka

# --- 3. @cpy.pyclass direct native struct field access + TypeError guard + isinstance narrowing ---
v1 = m.Vec2Obj(3.0, 4.0)
v2 = m.Vec2Obj(5.0, 6.0)
assert m.vec2_dot_and_scale(v1, v2, 2.0) == 39.0
assert v1.get_x == 6.0 and v1.get_y == 8.0

try:
    m.vec2_dot_and_scale('not_a_vec', v2, 1.0)
    raise AssertionError('expected TypeError for bad pyclass arg')
except TypeError:
    pass

# `poly_norm_sq` takes fast direct-struct path for Vec2Obj, dynamic PyObject_GetAttrString for SimpleNamespace!
assert m.poly_norm_sq(v1) == 100.0
dyn_pt = types.SimpleNamespace(x=7, y=24)
rc_dyn = sys.getrefcount(dyn_pt)
assert m.poly_norm_sq(dyn_pt) == 625
assert sys.getrefcount(dyn_pt) == rc_dyn

# --- 4. Dynamic callback (PyObject_Vectorcall) + mid-loop `raise ValueError` zero-leak check ---
def double_it(x):
    return x * 2

in_ok = [1, 2, 3, 4]
assert m.map_checked(in_ok, double_it, 10) == [2, 4, 6, 8]

in_boom = [1, 2, 9, 4]
rc_boom = sys.getrefcount(in_boom)
rc_cb = sys.getrefcount(double_it)
for _ in range(5):
    try:
        m.map_checked(in_boom, double_it, 10)
        raise AssertionError('expected ValueError')
    except ValueError as exc:
        assert 'value exceeded limit' in str(exc)
assert sys.getrefcount(in_boom) == rc_boom
assert sys.getrefcount(double_it) == rc_cb

# --- 5. Free-threaded 3.15t 4-thread concurrent stress test! ---
errors = []
shared_xs = [1, 2, 3, 4, 5, 6, 7, 8]
shared_ys = [8, 7, 6, 5, 4, 3, 2, 1]
shared_w = {{'a': 3, 'b': 5}}

def worker(tid):
    try:
        local_v = m.Vec2Obj(float(tid + 1), 2.0)
        other_v = m.Vec2Obj(3.0, 4.0)
        for _ in range(200):
            assert m.dot_or_fallback(shared_xs, shared_ys, 1) == 120
            assert m.poly_norm_sq(other_v) == 25.0
            s = m.weighted_summary(['a', 'b', 'a'], shared_w)
            assert s['total'] == 11
            assert m.map_checked([1, 2, 3], double_it, 10) == [2, 4, 6]
        assert m.vec2_dot_and_scale(local_v, other_v, 1.0) == (tid + 1) * 3.0 + 8.0
    except BaseException as exc:
        errors.append(exc)

threads = [threading.Thread(target=worker, args=(tid,)) for tid in range(4)]
for t in threads:
    t.start()
for t in threads:
    t.join()

assert not errors, f'concurrent middle worker errors: {{errors}}'
print('MIDDLE_EXT_OK')
"""
    proc = subprocess.run([sys.executable, '-c', probe_script], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f'middle extension subprocess failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}'
    assert 'MIDDLE_EXT_OK' in proc.stdout


def test_middle_fast_path_eliminates_capi_attr_lookups() -> None:
    """Verify via ctor-injected `MiddleAstLowerer` that fast-path @pyclass skips `PyObject_{Get,Set}AttrString`."""

    capi = default_capi_catalog()
    resolver = MiddleTypeResolver(py_classes=(Vec2Obj,))
    meta = get_middle_meta(vec2_dot_and_scale)
    assert meta is not None

    fast_lowerer = MiddleAstLowerer(type_resolver=resolver, capi=capi, config=MiddleConfig())
    fast_res = fast_lowerer.lower_function(meta, cls_type_globals={})
    fast_externs = {ef.name for ef in fast_res.used_extern_fns}
    assert 'PyObject_GetAttrString' not in fast_externs
    assert 'PyObject_SetAttrString' not in fast_externs

    slow_lowerer = MiddleAstLowerer(
        type_resolver=resolver,
        capi=capi,
        config=MiddleConfig(no_fast_pyclass=True),
    )
    slow_res = slow_lowerer.lower_function(meta, cls_type_globals={})
    slow_externs = {ef.name for ef in slow_res.used_extern_fns}
    assert 'PyObject_GetAttrString' in slow_externs
    assert 'PyObject_SetAttrString' in slow_externs
