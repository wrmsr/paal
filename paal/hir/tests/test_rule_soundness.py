"""
Zero-dependency boundary-cliff soundness test suite for HIR optimizer rules.

Permanent in-house regression/property counterpart to SMT formal verification covering:
  - `rangerules.py`: negative/wrapping slice stops feeding `int.from_bytes`, shift/mask/divmod cliffs
  - `foldrules.py` & `foldphis.py`: `exact_i64` values flowing into truthiness, float ops, and numeric Phis
  - `pea/merging.py`: aliased virtual Phi merges, `is`-identity, and nullable `None`-branch field mutations
  - Exact numeric cliff parity (s60 / i64 / u64 / bigint / -0.0 / bool-vs-int) against `ceval`
"""
import math
import typing as ta

from ..testing import drive
from ..testing import hir_session


##


def _canon(v: ta.Any) -> ta.Any:
    if isinstance(v, float):
        if math.isnan(v):
            return ('float', 'nan')
        return ('float', v, math.copysign(1.0, v))
    if isinstance(v, tuple):
        return ('tuple', tuple(_canon(x) for x in v))
    if isinstance(v, list):
        return ('list', tuple(_canon(x) for x in v))
    return (type(v).__name__, v)


def test_rangerules_bytes_slice_to_int_boundary_matrix() -> None:
    """Negative, out-of-bounds, and inverted byte slices feeding `int.from_bytes` must match `ceval`."""

    def _make() -> ta.Callable[[bytes, int, int], tuple[int, int, int, int]]:
        def fn(b: bytes, lo: int, hi: int) -> tuple[int, int, int, int]:
            a = int.from_bytes(b[lo:hi], 'big', signed=False)
            c = int.from_bytes(b[lo:hi], 'little', signed=True)
            d = int.from_bytes(b[5:-1], 'big', signed=False)
            e = int.from_bytes(b[lo:-2], 'little', signed=False)
            return (a, c, d, e)

        return fn

    jit_fn, ref_fn = _make(), _make()
    samples = [
        (b'\x01\x02\x03\x04\x05\x06\x07\x08', 0, 4),
        (b'\x01\x02\x03\x04\x05\x06\x07\x08', 5, -1),
        (b'\xff\xfe\xfd\xfc\xfb\xfa\xf9\xf8', 6, 2),
        (b'\x80\x01\x02', -5, -1),
        (b'', 0, 0),
        (b'\x7f', 5, -1),
        (b'\x80\xff\x00\x01\x02\x03\x04\x05\x06', 2, 99),
    ]
    with hir_session(direct_entries=True):
        drive(jit_fn, samples[:2])
        for args in samples:
            assert jit_fn(*args) == ref_fn(*args), args


def test_exact_i64_fold_truth_float_and_phi_soundness() -> None:
    """`exact_i64` values entering `if v:`, float arithmetic, and numeric Phis must verify and match `ceval`."""

    def _make() -> ta.Callable[[int, bool, float], tuple[int, float, int]]:
        def fn(x: int, flag: bool, f: float) -> tuple[int, float, int]:
            w = ((x * 0x517CC1B727220A95) ^ (x >> 13)) & 0xFFFFFFFFFFFFFFFF
            b = 1 if w else 0
            flt = (w + f) if flag else (f + w)
            merged = w if flag else (x & 0xFF)
            return (b, flt, merged + (1 if merged else 2))

        return fn

    jit_fn, ref_fn = _make(), _make()
    cliffs = [
        (0, True, 0.5),
        (0, False, -0.0),
        (1, True, 1.25),
        (-1, False, 2.5),
        ((1 << 59) - 1, True, 0.0),
        ((1 << 62) - 1, False, -1.5),
        ((1 << 63) - 1, True, 3.0),
        (-(1 << 63), False, 0.25),
    ]
    with hir_session(direct_entries=True):
        drive(jit_fn, cliffs[:3])
        for args in cliffs:
            assert _canon(jit_fn(*args)) == _canon(ref_fn(*args)), args


def test_pea_aliased_phi_and_nullable_branch_soundness() -> None:
    """Aliased virtuals across Phi merges and nullable `None`-branch field mutations must match `ceval`."""

    class Node:
        __slots__ = ('a', 'b')

        def __init__(self, a: int, b: int) -> None:
            super().__init__()
            self.a = a
            self.b = b

    def _make() -> ta.Callable[[int, int], tuple[ta.Any, ...]]:
        def fn(mode: int, delta: int) -> tuple[ta.Any, ...]:
            x = Node(10, 20)
            y = Node(30, 40)
            if mode == 0:
                p = x
                q: Node | None = x
            elif mode == 1:
                p = y
                q = None
            else:
                p = Node(50, 60)
                q = y
            p.a += delta
            if q is not None:
                q.b += delta * 2
            return (x.a, x.b, y.a, y.b, p.a, p.b, p is x, p is y, q is x, q is y, q is None)

        return fn

    jit_fn, ref_fn = _make(), _make()
    with hir_session(direct_entries=True):
        drive(jit_fn, [(0, 3), (1, 5), (2, 7)])
        for mode in (0, 1, 2):
            for delta in (-10, 0, 1, 100, 1 << 62):
                assert jit_fn(mode, delta) == ref_fn(mode, delta), (mode, delta)


def test_numeric_boundary_cliffs_signed_zero_and_shift_soundness() -> None:
    """Signed-zero preservation, exact bool-vs-int, divmod/floordiv, and shift cliffs match `ceval`."""

    def _make() -> ta.Callable[[int, int, float], tuple[ta.Any, ...]]:
        def fn(a: int, b: int, f: float) -> tuple[ta.Any, ...]:
            q, r = divmod(a, b) if b != 0 else (0, 0)
            sh = (a << (b & 7)) ^ (a >> (b & 7))
            fz = f * 0.0
            return (q, r, sh, fz, a == b, a < b, bool(a))

        return fn

    jit_fn, ref_fn = _make(), _make()
    cases = [
        (0, 1, -1.0),
        (-1, 2, 1.0),
        ((1 << 59) - 1, -3, -0.0),
        (-(1 << 59), 3, 0.0),
        ((1 << 62) - 1, 7, -2.5),
        (-(1 << 63), -1, 3.5),
        ((1 << 63) - 1, 1, -1e100),
        ((1 << 70) + 5, -9, 1e-100),
    ]
    with hir_session(direct_entries=True):
        drive(jit_fn, cases[:3])
        for args in cases:
            assert _canon(jit_fn(*args)) == _canon(ref_fn(*args)), args
