# ruff: noqa: S101
import copy
import gc
import math
import pickle
import typing as ta
import weakref

import pytest

from .... import dataclasses as dc


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class _PackedSym:
    type: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    id: int = dc.field(default=0) | dc.field_options(unboxed='i32')


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class _PackedTag:
    label: str
    code: int


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed='auto', packed=True)
class _PackedPod:
    b0: bool = False
    s8: int = dc.field(default=0) | dc.field_options(unboxed='i8')
    u8: int = dc.field(default=0) | dc.field_options(unboxed='u8')
    s16: int = dc.field(default=0) | dc.field_options(unboxed='i16')
    u16: int = dc.field(default=0) | dc.field_options(unboxed='u16')
    s32: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    u32: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    s64: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    u64: int = dc.field(default=0) | dc.field_options(unboxed='u64')
    f32: float = dc.field(default=0.0) | dc.field_options(unboxed='f32')
    f64: float = 0.0
    sym: _PackedSym = dc.field(default=_PackedSym(0, 0)) | dc.field_options(inline=True)

    @property
    def sum32(self) -> int:
        return self.s32 + self.u32


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed='auto', packed=True)
class _PackedRow:
    a: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    b: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    big: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    flag: bool = False
    score: float = 0.0
    name: str = ''
    payload: ta.Any = None
    sym: _PackedSym = dc.field(default=_PackedSym(0, 0)) | dc.field_options(inline=True)
    tag: _PackedTag | None = dc.field(default=None) | dc.field_options(inline=True)

    def copy(self) -> _PackedRow:
        return _PackedRow(
            self.a,
            self.b,
            self.big,
            self.flag,
            self.score,
            self.name,
            self.payload,
            self.sym,
            self.tag,
        )

    def set_ab(self, a: int, b: int) -> None:
        self.a = a
        self.b = b

    @property
    def ab_sum(self) -> int:
        return self.a + self.b


@dc.dataclass(frozen=True, slots=True, order=True)
@dc.class_options(no_gc=True, unboxed='auto', packed=True, cache_hash=True)
class _PackedFrozen:
    x: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    y: str = ''
    sym: _PackedSym = dc.field(default=_PackedSym(0, 0)) | dc.field_options(inline=True)
    opt: _PackedSym | None = dc.field(default=None) | dc.field_options(inline=True)


@dc.dataclass(slots=True)
@dc.class_options(packed=True)
class _PackedGcRow:
    x: int = 0
    ref: ta.Any = None


@dc.dataclass(slots=True)
@dc.class_options(packed=True)
class _PackedObjOnly:
    name: str = ''
    ref: ta.Any = None


@dc.dataclass(slots=True)
@dc.class_options(packed=True)
class _PackedEmpty:
    pass


@dc.dataclass(slots=True)
@dc.class_options(packed=True)
class _PackedInitFalse:
    x: int
    derived: int = dc.field(init=False)

    def __post_init__(self) -> None:
        self.derived = self.x * 10


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed='auto', packed=True)
class _PackedBase:
    base_i: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    base_sym: _PackedSym = dc.field(default=_PackedSym(1, 2)) | dc.field_options(inline=True)


@dc.dataclass(slots=True)
class _PackedChildNotOptedIn(_PackedBase):
    extra: int = 0


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed='auto', packed=True)
class _PackedChild(_PackedBase):
    child_u: int = dc.field(default=0) | dc.field_options(unboxed='u32')


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed='auto', soa=True, packed=True)
class _DualContainerRow:
    k: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    v: float = 0.0
    label: str = ''


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed='auto', packed=True)
class _PackedWide:
    """26 scalar fields (> 24 fields AND > 64 bytes -> exercises multi-chunk packing)."""

    f00: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    f01: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    f02: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    f03: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    f04: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    f05: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    f06: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    f07: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    f08: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    f09: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    f10: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    f11: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    f12: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    f13: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    f14: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    f15: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    f16: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    f17: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    f18: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    f19: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    f20: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    f21: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    f22: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    f23: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    f24: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    f25: bool = False


class _WeakBox:
    pass


##


def test_packed_validation() -> None:
    with pytest.raises(TypeError, match='packed requires slots=True'):
        @dc.dataclass()
        @dc.class_options(packed=True)
        class _BadNoSlots:
            x: int = 0

    @dc.dataclass(slots=True)
    class _NotPacked:
        x: int = 0

    with pytest.raises(TypeError, match='packed=True'):
        dc.Packed(_NotPacked)

    # Subclass that did not opt into packed=True must not silently reuse base's narrower Packed layout.
    with pytest.raises(TypeError, match='packed=True'):
        dc.Packed(_PackedChildNotOptedIn)


def test_packed_pod_all_scalar_kinds_and_float_eq() -> None:
    from ...names import PACKED_META_ATTR  # noqa: PLC0415
    from ...names import PACKED_STORAGE_ATTR  # noqa: PLC0415
    from ...names import PACKED_VIEW_ATTR  # noqa: PLC0415

    view_cls = getattr(_PackedPod, PACKED_VIEW_ATTR)
    assert getattr(view_cls, '__final__', False) is True
    assert view_cls.__slots__ == ('_vec', '_off')
    assert getattr(view_cls, '__dictoffset__', 0) == 0

    st_cls = getattr(_PackedPod, PACKED_STORAGE_ATTR)
    stride, scalars, objs = getattr(st_cls, PACKED_META_ATTR)
    assert stride > 0 and (stride % 8) == 0
    assert objs == ()
    assert len(scalars) == 13  # 11 top-level scalars + 2 inline _PackedSym scalars

    p0 = _PackedPod(
        True,
        -128,
        255,
        -32768,
        65535,
        -(1 << 31),
        (1 << 32) - 1,
        -(1 << 63),
        (1 << 64) - 1,
        1.5,
        -2.25,
        _PackedSym(3, -9),
    )
    p1 = _PackedPod(False, 127, 0, 32767, 1, 7, 11, 99, 101, -0.5, 0.0, _PackedSym(1, 2))
    v = dc.Packed(_PackedPod, [p0, p1])
    assert isinstance(getattr(v, '_buf'), bytearray)
    assert len(v) == 2
    assert v[0] == p0 and p0 == v[0]
    assert v[1] == p1 and p1 == v[1]
    assert v[0].sum32 == p0.s32 + p0.u32
    assert v.materialize(0) == p0
    assert v.to_list() == [p0, p1]
    assert gc.is_tracked(v[0]) is False

    # Mutate every scalar kind in place via view.
    v[1].b0 = True
    v[1].s8 = -5
    v[1].u8 = 200
    v[1].s16 = -1000
    v[1].u16 = 50000
    v[1].s32 = -100000
    v[1].u32 = 3000000000
    v[1].s64 = -(1 << 50)
    v[1].u64 = (1 << 62) + 7
    v[1].f32 = 3.25
    v[1].f64 = 1234.5
    v[1].sym = _PackedSym(8, 9)
    assert v[1] == _PackedPod(
        True, -5, 200, -1000, 50000, -100000, 3000000000, -(1 << 50), (1 << 62) + 7, 3.25, 1234.5, _PackedSym(8, 9),
    )

    # Float NaN & -0.0 equality semantics match Python dataclass equality (not raw byte equality!).
    na = dc.Packed(_PackedPod, [_PackedPod(f64=float('nan'))])
    nb = dc.Packed(_PackedPod, [_PackedPod(f64=float('nan'))])
    assert na != nb
    assert math.isnan(na[0].f64)

    zpos = dc.Packed(_PackedPod, [_PackedPod(f32=0.0, f64=0.0)])
    zneg = dc.Packed(_PackedPod, [_PackedPod(f32=-0.0, f64=-0.0)])
    assert zpos == zneg


def test_packed_mutable_layout_views_dc_utils_and_inline_fields() -> None:
    from ...names import PACKED_VIEW_ATTR  # noqa: PLC0415
    from ...names import inline_slot_name  # noqa: PLC0415

    view_cls = getattr(_PackedRow, PACKED_VIEW_ATTR)
    assert getattr(view_cls, '__final__', False) is True
    assert view_cls.__slots__ == ('_vec', '_off')
    assert getattr(view_cls, '__dictoffset__', 0) == 0

    s: dc.Packed[_PackedRow] = dc.Packed(_PackedRow)
    assert isinstance(s, dc.Packed)
    assert len(s) == 0
    assert not s

    assert isinstance(getattr(s, '_buf'), bytearray)
    assert isinstance(getattr(s, '_col_name'), list)
    assert isinstance(getattr(s, '_col_payload'), list)
    assert isinstance(getattr(s, f'_col_{inline_slot_name(("tag", "label"))}'), list)

    r0 = _PackedRow(-7, 42, 1 << 40, True, 2.5, 'alpha', [1, 2], _PackedSym(3, 4), _PackedTag('t0', 9))
    r1 = _PackedRow(10, 20, -5, False, -1.25, 'beta', None, _PackedSym(5, 6), None)
    s.append(r0)
    s.append(r1)
    assert len(s) == 2
    assert bool(s) is True

    v0 = s[0]
    v1 = s[-1]
    v0_any: ta.Any = v0
    assert type(v0) is view_cls
    assert not isinstance(v0_any, _PackedRow)
    assert gc.is_tracked(v0) is False

    # Non-no_gc dataclass view stays GC-tracked.
    gs = dc.Packed(_PackedGcRow, [_PackedGcRow(1, None)])
    assert gc.is_tracked(gs[0]) is True

    # Dataclass utilities work seamlessly on views.
    assert dc.is_dataclass(v0) is True
    assert dc.fields(v0) == dc.fields(_PackedRow)
    assert getattr(v0, '__dataclass_params__') == getattr(_PackedRow, '__dataclass_params__')
    assert dc.shallow_astuple(v0) == dc.shallow_astuple(r0)
    assert dc.shallow_asdict(v0) == dc.shallow_asdict(r0)
    assert dc.astuple(v0) == dc.astuple(r0)
    assert dc.asdict(v0) == dc.asdict(r0)

    # Equality: view == real, real == view, view == view.
    assert v0 == r0 and r0 == v0
    assert v0 == s[0]
    assert v0 != v1 and v0 != r1
    assert v1 == r1 and r1 == v1
    assert v0.flag is True and v1.flag is False

    # dc.replace / copy.replace produce real instances.
    mat0 = dc.replace(v0)
    assert type(mat0) is _PackedRow and mat0 == r0
    rep0 = dc.replace(v0, a=999, tag=None)
    assert type(rep0) is _PackedRow and rep0.a == 999 and rep0.b == 42 and rep0.tag is None
    assert v0.a == -7 and v0.tag == _PackedTag('t0', 9)
    crep0 = copy.replace(v0, name='gamma', flag=False)
    assert type(crep0) is _PackedRow and crep0.name == 'gamma' and crep0.flag is False

    # copy / deepcopy on view produce detached real instances.
    cp = copy.copy(v0)
    assert type(cp) is _PackedRow and cp == r0 and cp.payload is r0.payload
    dcp = copy.deepcopy(v0)
    assert type(dcp) is _PackedRow and dcp == r0 and dcp.payload is not r0.payload

    # User methods & properties forwarded to view.
    assert v0.ab_sum == 35
    v0.set_ab(100, 200)
    assert s[0].a == 100 and s[0].b == 200 and s[0].ab_sum == 300
    vcopy = v0.copy()
    assert type(vcopy) is _PackedRow and vcopy.a == 100 and vcopy.b == 200

    # Strict bool enforcement on bool field.
    with pytest.raises(TypeError, match='bool'):
        v0.flag = 1  # type: ignore[assignment]
    v0.flag = False
    assert s[0].flag is False

    # Inline + nullable inline mutation & refcount release.
    box = _WeakBox()
    wref = weakref.ref(box)
    s[0].payload = box
    del box
    gc.collect()
    assert wref() is not None
    s[0].payload = None
    gc.collect()
    assert wref() is None

    s[0].sym = _PackedSym(77, 88)
    assert s[0].sym == _PackedSym(77, 88)
    s[0].tag = None
    assert s[0].tag is None
    assert getattr(s, f'_col_{inline_slot_name(("tag", "label"))}')[0] is None
    s[0].tag = _PackedTag('restored', 123)
    assert s[0].tag == _PackedTag('restored', 123)
    with pytest.raises(TypeError, match='_PackedTag'):
        s[0].tag = 'bad'  # type: ignore[assignment]


def test_packed_frozen_ordering_hashing_and_seq_ops() -> None:
    f0 = _PackedFrozen(1, 'a', _PackedSym(1, 2), None)
    f1 = _PackedFrozen(1, 'b', _PackedSym(1, 2), _PackedSym(3, 4))
    f2 = _PackedFrozen(2, 'a', _PackedSym(5, 6), None)

    s = dc.Packed(_PackedFrozen, [f0, f1, f2])
    v0, v1, v2 = s[0], s[1], s[2]

    with pytest.raises(dc.FrozenInstanceError):
        v0.x = 99  # type: ignore[misc]
    with pytest.raises(dc.FrozenInstanceError):
        del v0.x

    # Exact hash parity & dict/set interop.
    for v, r in ((v0, f0), (v1, f1), (v2, f2)):
        assert hash(v) == hash(r)
        assert v == r and r == v
    d = {f0: 'zero', f1: 'one'}
    assert d[v0] == 'zero' and d[v1] == 'one'

    # Ordering between views and reals.
    assert v0 < v1 < v2
    assert v0 <= f0
    assert f0 <= v0
    assert v0 < f1 and f0 < v1
    assert v2 > f1 and f2 >= v2

    # Slicing (including step slices), concatenation, extend (same & self), copy, insert, pop, reverse, delitem.
    sl = s[1:]
    assert isinstance(sl, dc.Packed) and len(sl) == 2 and sl[0] == f1 and sl[1] == f2
    sl_rev = s[::-1]
    assert sl_rev.to_list() == [f2, f1, f0]
    sl_step = s[::2]
    assert sl_step.to_list() == [f0, f2]

    s2 = s.copy()
    assert s2 == s and s2 is not s
    s2.append(s[0])  # append from view
    assert len(s2) == 4 and s2[3] == f0

    s3 = s + sl
    assert len(s3) == 5 and s3.to_list() == [f0, f1, f2, f1, f2]

    # Self-extend
    s_self = s.copy()
    s_self.extend(s_self)
    assert s_self.to_list() == [f0, f1, f2, f0, f1, f2]

    # += with iterable
    s_iadd = s.copy()
    s_iadd += [f2, f0]
    assert s_iadd.to_list() == [f0, f1, f2, f2, f0]

    s2[0] = s[2]  # setitem from view
    assert s2[0] == f2

    s2[1:3] = sl
    assert len(s2) == 4 and s2[1] == f1 and s2[2] == f2

    # Extended slice setitem & delitem
    s_ext = dc.Packed(_PackedFrozen, [f0, f1, f2, f0])
    s_ext[::2] = [f2, f1]
    assert s_ext.to_list() == [f2, f1, f1, f0]
    with pytest.raises(ValueError, match='extended slice'):
        s_ext[::2] = [f0]
    del s_ext[::2]
    assert s_ext.to_list() == [f1, f0]

    s2.insert(0, f0)
    assert s2[0] == f0 and len(s2) == 5
    s2.insert(-100, f2)
    assert s2[0] == f2 and len(s2) == 6
    s2.insert(100, s[1])  # insert from view past end
    assert s2[-1] == f1 and len(s2) == 7

    popped_mid = s2.pop(1)
    assert type(popped_mid) is _PackedFrozen and popped_mid == f0 and len(s2) == 6
    popped = s2.pop()
    assert type(popped) is _PackedFrozen and popped == f1 and len(s2) == 5

    s2.reverse()
    assert [v.x for v in reversed(s2)] == [v.x for v in reversed(s2.to_list())]

    del s2[1:3]
    assert len(s2) == 3

    # Pickle round-trip!
    restored = pickle.loads(pickle.dumps(s))  # noqa: S301
    assert restored == s and restored.to_list() == [f0, f1, f2]

    # Clear retains capacity & releases refs.
    s2.clear()
    assert len(s2) == 0 and not s2
    with pytest.raises(IndexError):
        s2.pop()
    with pytest.raises(IndexError):
        _ = s2[0]
    with pytest.raises(TypeError):
        s2.append('nope')  # type: ignore[arg-type]


def test_packed_empty_obj_only_wide_dual_and_inheritance() -> None:
    # 0-field dataclass
    es = dc.Packed(_PackedEmpty, [_PackedEmpty(), _PackedEmpty()])
    assert len(es) == 2
    assert es[0] == _PackedEmpty()
    assert type(dc.replace(es[0])) is _PackedEmpty
    assert type(es.pop()) is _PackedEmpty and len(es) == 1
    assert pickle.loads(pickle.dumps(es)) == es  # noqa: S301

    # All-obj dataclass (zero bytearray, `('_vec', '_idx')` view slots!)
    from ...names import PACKED_VIEW_ATTR  # noqa: PLC0415
    assert getattr(_PackedObjOnly, PACKED_VIEW_ATTR).__slots__ == ('_vec', '_idx')
    os_ = dc.Packed(_PackedObjOnly, [_PackedObjOnly('a', 1), _PackedObjOnly('b', 2)])
    assert not hasattr(os_, '_buf')
    assert len(os_) == 2 and os_[0].name == 'a' and os_[1].ref == 2
    os_[0].ref = 99
    assert os_.materialize(0) == _PackedObjOnly('a', 99)
    os_.reverse()
    assert [r.name for r in os_] == ['b', 'a']
    assert pickle.loads(pickle.dumps(os_)) == os_  # noqa: S301

    # Multi-chunk wide struct (> 64B and > 24 scalar fields)
    w0 = _PackedWide(**{f'f{i:02d}': i + 1 for i in range(25)}, f25=True)
    w1 = _PackedWide(**{f'f{i:02d}': -(i + 1) for i in range(25)}, f25=False)
    wv = dc.Packed(_PackedWide, [w0, w1])
    assert len(wv) == 2 and wv[0] == w0 and wv[1] == w1
    wv[0].f24 = 777
    wv[0].f25 = False
    assert wv[0].f24 == 777 and wv[0].f25 is False and wv[0].f00 == 1
    assert wv.materialize(1) == w1

    # Coexisting soa=True and packed=True on the same dataclass!
    rows = [_DualContainerRow(1, 1.5, 'x'), _DualContainerRow(2, 2.5, 'y')]
    d_soa = dc.Soa(_DualContainerRow, rows)
    d_pk = dc.Packed(_DualContainerRow, rows)
    assert d_soa.to_list() == rows and d_pk.to_list() == rows
    assert d_soa[0] == d_pk[0] and d_pk[1] == d_soa[1]
    assert d_pk != d_soa  # different container classes

    # init=False + __post_init__
    ifs = dc.Packed(_PackedInitFalse, [_PackedInitFalse(3), _PackedInitFalse(7)])
    assert ifs[0].derived == 30 and ifs[1].derived == 70
    ifs[0].derived = 999
    m = ifs.materialize(0)
    assert type(m) is _PackedInitFalse and m.x == 3 and m.derived == 999
    r = dc.replace(ifs[0], x=5)
    assert type(r) is _PackedInitFalse and r.x == 5 and r.derived == 50

    # Inheritance with inline field in base
    cs = dc.Packed(_PackedChild, [_PackedChild(11, _PackedSym(4, 5), 22)])
    assert cs[0].base_i == 11 and cs[0].base_sym == _PackedSym(4, 5) and cs[0].child_u == 22
    cs[0].base_sym = _PackedSym(8, 9)
    assert cs.materialize(0) == _PackedChild(11, _PackedSym(8, 9), 22)
    assert dc.replace(cs[0], child_u=99) == _PackedChild(11, _PackedSym(8, 9), 99)


def test_packed_replace_reversed() -> None:
    def _mk_rows(n: int, offset: int = 0) -> list[_PackedRow]:
        return [
            _PackedRow(
                k + offset,
                (k + offset) * 2,
                (1 << 34) + k + offset,
                (k & 1) == 0,
                float(k + offset) + 0.5,
                f's{k + offset}',
                _WeakBox(),
                _PackedSym(k & 3, k + offset),
                _PackedTag(f't{k + offset}', k) if (k & 1) == 0 else None,
            )
            for k in range(n)
        ]

    # Grow (dst len 3 -> n=12)
    src_rows = _mk_rows(20)
    src = dc.Packed(_PackedRow, src_rows)
    dst = dc.Packed(_PackedRow, _mk_rows(3, offset=100))
    dst.replace_reversed(src, 12)
    assert dst.to_list() == list(reversed(src_rows[:12]))

    # Exact overwrite (dst len 12 -> n=12)
    src2_rows = _mk_rows(15, offset=200)
    src2 = dc.Packed(_PackedRow, src2_rows)
    dst.replace_reversed(src2, 12)
    assert dst.to_list() == list(reversed(src2_rows[:12]))

    # Shrink <= 64 and verify truncated tail refs are released!
    tail_ref = weakref.ref(dst[11].payload)
    src2_rows.clear()
    src2.clear()
    gc.collect()
    assert tail_ref() is not None
    dst.replace_reversed(src, 5)
    assert dst.to_list() == list(reversed(src_rows[:5]))
    gc.collect()
    assert tail_ref() is None

    # Shrink > 64 and verify tail ref release!
    big_dst = dc.Packed(_PackedRow, _mk_rows(100, offset=500))
    big_tail_ref = weakref.ref(big_dst[99].payload)
    gc.collect()
    assert big_tail_ref() is not None
    big_dst.replace_reversed(src, 20)
    assert big_dst.to_list() == list(reversed(src_rows[:20]))
    gc.collect()
    assert big_tail_ref() is None

    # n == 0 clears destination and releases all boxed references!
    clear_ref = weakref.ref(big_dst[0].payload)
    src_rows.clear()
    src.clear()
    big_dst.replace_reversed(src, 0)
    assert len(big_dst) == 0
    gc.collect()
    assert clear_ref() is None

    # Self-aliasing: `s.replace_reversed(s, n)` for n == len(s) and n < len(s).
    self_rows = _mk_rows(80, offset=300)
    s_self = dc.Packed(_PackedRow, self_rows)
    s_self.replace_reversed(s_self, 80)
    assert s_self.to_list() == list(reversed(self_rows))
    s_self.replace_reversed(s_self, 10)
    assert s_self.to_list() == list(reversed(list(reversed(self_rows))[:10]))
    s_self.replace_reversed(s_self, 4)
    assert len(s_self) == 4
    s_self.replace_reversed(s_self, 0)
    assert len(s_self) == 0

    # POD replace_reversed (grow, shrink, self-alias)
    pod_rows = [_PackedPod(s32=k, u32=k * 3, f64=float(k)) for k in range(10)]
    p_src = dc.Packed(_PackedPod, pod_rows)
    p_dst = dc.Packed(_PackedPod)
    p_dst.replace_reversed(p_src, 7)
    assert p_dst.to_list() == list(reversed(pod_rows[:7]))
    p_dst.replace_reversed(p_dst, 5)
    assert p_dst.to_list() == list(reversed(list(reversed(pod_rows[:7]))[:5]))

    # Zero-field Packed (`_PackedEmpty`)
    e_src = dc.Packed(_PackedEmpty, [_PackedEmpty() for _ in range(5)])
    e_dst = dc.Packed(_PackedEmpty, [_PackedEmpty()])
    e_dst.replace_reversed(e_src, 4)
    assert len(e_dst) == 4
    e_dst.replace_reversed(e_dst, 2)
    assert len(e_dst) == 2
    with pytest.raises(IndexError):
        e_dst.replace_reversed(e_src, 6)
    with pytest.raises(TypeError):
        e_dst.replace_reversed(dst, 0)  # type: ignore[arg-type]

    # Error checks
    other_pk = dc.Packed(_PackedFrozen, [_PackedFrozen(1, 'a', _PackedSym(0, 0), None)])
    with pytest.raises(TypeError):
        dst.replace_reversed(other_pk, 0)  # type: ignore[arg-type]
    with pytest.raises(IndexError):
        dst.replace_reversed(dst, -1)
    with pytest.raises(IndexError):
        dst.replace_reversed(dst, len(dst) + 1)


def test_packed_insert_self_view_and_delitem_int_subclass() -> None:
    """Regression test for BUG-59: self-view insert must snapshot before shift; __delitem__ accepts int subclasses."""

    class _Idx(int):
        pass

    rows = [
        _PackedRow(a=10 + k, b=20 + k, big=100 + k, flag=bool(k & 1), score=float(k), name=f'r{k}')
        for k in range(4)
    ]
    pk = dc.Packed(_PackedRow, rows)
    # Inserting a view pointing at or past `idx` must preserve both scalar and object fields of the viewed row.
    pk.insert(0, pk[2])
    expected = [rows[2], *rows]
    assert pk.to_list() == expected

    # POD self-view insert at idx == j and idx < j.
    pod_rows = [_PackedPod(s32=k, u32=k * 5, f64=float(k) + 0.5) for k in range(4)]
    pod = dc.Packed(_PackedPod, pod_rows)
    pod.insert(1, pod[1])
    pod.insert(0, pod[3])
    assert pod.to_list() == [pod_rows[2], pod_rows[0], pod_rows[1], pod_rows[1], pod_rows[2], pod_rows[3]]

    # __delitem__ must accept int subclasses (bool, IntEnum, custom int), matching __getitem__/__setitem__.
    del pk[_Idx(1)]
    del expected[1]
    assert pk.to_list() == expected
    del pk[True]
    del expected[1]
    assert pk.to_list() == expected

    empty = dc.Packed(_PackedEmpty, [_PackedEmpty() for _ in range(3)])
    del empty[_Idx(1)]
    assert len(empty) == 2
