# ruff: noqa: S101
import array
import copy
import gc
import pickle
import typing as ta
import weakref

import pytest

from .... import dataclasses as dc


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class _SoaSym:
    type: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    id: int = dc.field(default=0) | dc.field_options(unboxed='i32')


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class _SoaTag:
    label: str
    code: int


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed='auto', soa=True)
class _SoaRow:
    a: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    b: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    big: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    flag: bool = False
    score: float = 0.0
    name: str = ''
    payload: ta.Any = None
    sym: _SoaSym = dc.field(default=_SoaSym(0, 0)) | dc.field_options(inline=True)
    tag: _SoaTag | None = dc.field(default=None) | dc.field_options(inline=True)

    def copy(self) -> _SoaRow:
        return _SoaRow(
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
@dc.class_options(no_gc=True, unboxed='auto', soa=True, cache_hash=True)
class _SoaFrozen:
    x: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    y: str = ''
    sym: _SoaSym = dc.field(default=_SoaSym(0, 0)) | dc.field_options(inline=True)
    opt: _SoaSym | None = dc.field(default=None) | dc.field_options(inline=True)


@dc.dataclass(slots=True)
@dc.class_options(soa=True)
class _SoaGcRow:
    x: int = 0
    ref: ta.Any = None


@dc.dataclass(slots=True)
@dc.class_options(soa=True)
class _SoaEmpty:
    pass


@dc.dataclass(slots=True)
@dc.class_options(soa=True)
class _SoaInitFalse:
    x: int
    derived: int = dc.field(init=False)

    def __post_init__(self) -> None:
        self.derived = self.x * 10


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed='auto', soa=True)
class _SoaBase:
    base_i: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    base_sym: _SoaSym = dc.field(default=_SoaSym(1, 2)) | dc.field_options(inline=True)


@dc.dataclass(slots=True)
class _SoaChildNotOptedIn(_SoaBase):
    extra: int = 0


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed='auto', soa=True)
class _SoaChild(_SoaBase):
    child_u: int = dc.field(default=0) | dc.field_options(unboxed='u32')


class _WeakBox:
    pass


##


def test_soa_validation() -> None:
    with pytest.raises(TypeError, match='soa requires slots=True'):
        @dc.dataclass()
        @dc.class_options(soa=True)
        class _BadNoSlots:
            x: int = 0

    @dc.dataclass(slots=True)
    class _NotSoa:
        x: int = 0

    with pytest.raises(TypeError, match='soa=True'):
        dc.Soa(_NotSoa)

    # Subclass that did not opt into soa=True must not silently reuse base's narrower SoA layout.
    with pytest.raises(TypeError, match='soa=True'):
        dc.Soa(_SoaChildNotOptedIn)


def test_soa_mutable_layout_views_dc_utils_and_inline_fields() -> None:
    from ...names import SOA_VIEW_ATTR  # noqa: PLC0415
    from ...names import inline_present_slot_name  # noqa: PLC0415
    from ...names import inline_slot_name  # noqa: PLC0415

    view_cls = getattr(_SoaRow, SOA_VIEW_ATTR)
    assert getattr(view_cls, '__final__', False) is True
    assert view_cls.__slots__ == ('_soa', '_idx')
    assert getattr(view_cls, '__dictoffset__', 0) == 0

    s: dc.Soa[_SoaRow] = dc.Soa(_SoaRow)
    assert isinstance(s, dc.Soa)
    assert len(s) == 0
    assert not s

    # Verify typed column storage layout (array.array for unboxed, list for boxed, inline flattened!).
    assert isinstance(getattr(s, '_col_a'), array.array) and getattr(s, '_col_a').typecode == 'i'
    assert isinstance(getattr(s, '_col_b'), array.array) and getattr(s, '_col_b').typecode == 'I'
    assert isinstance(getattr(s, '_col_big'), array.array) and getattr(s, '_col_big').typecode == 'q'
    assert isinstance(getattr(s, '_col_flag'), array.array) and getattr(s, '_col_flag').typecode == 'B'
    assert isinstance(getattr(s, '_col_score'), array.array) and getattr(s, '_col_score').typecode == 'd'
    assert isinstance(getattr(s, '_col_name'), list)
    assert isinstance(getattr(s, '_col_payload'), list)
    assert isinstance(getattr(s, f'_col_{inline_slot_name(("sym", "type"))}'), array.array)
    assert isinstance(getattr(s, f'_col_{inline_present_slot_name(("tag",))}'), array.array)
    assert isinstance(getattr(s, f'_col_{inline_slot_name(("tag", "label"))}'), list)

    r0 = _SoaRow(-7, 42, 1 << 40, True, 2.5, 'alpha', [1, 2], _SoaSym(3, 4), _SoaTag('t0', 9))
    r1 = _SoaRow(10, 20, -5, False, -1.25, 'beta', None, _SoaSym(5, 6), None)
    s.append(r0)
    s.append(r1)
    assert len(s) == 2
    assert bool(s) is True

    v0 = s[0]
    v1 = s[-1]
    v0_any: ta.Any = v0
    assert type(v0) is view_cls
    assert not isinstance(v0_any, _SoaRow)
    assert gc.is_tracked(v0) is False  # owns no_gc=True -> view is no_gc too!

    # Non-no_gc dataclass view stays GC-tracked.
    gs = dc.Soa(_SoaGcRow, [_SoaGcRow(1, None)])
    assert gc.is_tracked(gs[0]) is True

    # Dataclass utilities work seamlessly on views.
    assert dc.is_dataclass(v0) is True
    assert dc.fields(v0) == dc.fields(_SoaRow)
    assert getattr(v0, '__dataclass_params__') == getattr(_SoaRow, '__dataclass_params__')
    assert dc.shallow_astuple(v0) == dc.shallow_astuple(r0)
    assert dc.shallow_asdict(v0) == dc.shallow_asdict(r0)
    assert dc.astuple(v0) == dc.astuple(r0)
    assert dc.asdict(v0) == dc.asdict(r0)

    # Equality: view == real, real == view, view == view.
    assert v0 == r0
    assert r0 == v0
    assert v0 == s[0]
    assert v0 != v1
    assert v0 != r1
    assert v1 == r1 and r1 == v1
    assert v0.flag is True and v1.flag is False

    # dc.replace(view) with NO writes produces a new REAL dataclass instance!
    mat0 = dc.replace(v0)
    assert type(mat0) is _SoaRow
    assert mat0 == r0
    # dc.replace / copy.replace with changes produces a new REAL dataclass instance!
    rep0 = dc.replace(v0, a=999, tag=None)
    assert type(rep0) is _SoaRow
    assert rep0.a == 999 and rep0.b == 42 and rep0.tag is None
    assert v0.a == -7 and v0.tag == _SoaTag('t0', 9)
    crep0 = copy.replace(v0, name='gamma', flag=False)
    assert type(crep0) is _SoaRow and crep0.name == 'gamma' and crep0.flag is False

    # copy / deepcopy on view produce detached real instances.
    cp = copy.copy(v0)
    assert type(cp) is _SoaRow and cp == r0 and cp.payload is r0.payload
    dcp = copy.deepcopy(v0)
    assert type(dcp) is _SoaRow and dcp == r0 and dcp.payload is not r0.payload

    # User methods & properties forwarded to view!
    assert v0.ab_sum == 35
    v0.set_ab(100, 200)
    assert s[0].a == 100 and s[0].b == 200 and s[0].ab_sum == 300
    vcopy = v0.copy()
    assert type(vcopy) is _SoaRow and vcopy.a == 100 and vcopy.b == 200

    # Strict bool enforcement on bool column.
    with pytest.raises(TypeError, match='bool'):
        v0.flag = 1  # type: ignore[assignment]
    v0.flag = False
    assert s[0].flag is False

    # Inline + nullable inline mutation & refcount release (zero leaks!).
    box = _WeakBox()
    wref = weakref.ref(box)
    s[0].payload = box
    del box
    gc.collect()
    assert wref() is not None
    s[0].payload = None
    gc.collect()
    assert wref() is None

    s[0].sym = _SoaSym(77, 88)
    assert s[0].sym == _SoaSym(77, 88)
    s[0].tag = None
    assert s[0].tag is None
    assert getattr(s, f'_col_{inline_slot_name(("tag", "label"))}')[0] is None
    s[0].tag = _SoaTag('restored', 123)
    assert s[0].tag == _SoaTag('restored', 123)
    with pytest.raises(TypeError, match='_SoaTag'):
        s[0].tag = 'bad'  # type: ignore[assignment]


def test_soa_frozen_ordering_hashing_and_seq_ops() -> None:
    f0 = _SoaFrozen(1, 'a', _SoaSym(1, 2), None)
    f1 = _SoaFrozen(1, 'b', _SoaSym(1, 2), _SoaSym(3, 4))
    f2 = _SoaFrozen(2, 'a', _SoaSym(5, 6), None)

    s = dc.Soa(_SoaFrozen, [f0, f1, f2])
    v0, v1, v2 = s[0], s[1], s[2]

    with pytest.raises(dc.FrozenInstanceError):
        v0.x = 99  # type: ignore[misc]
    with pytest.raises(dc.FrozenInstanceError):
        del v0.x

    # Exact hash parity & dict/set interop!
    for v, r in ((v0, f0), (v1, f1), (v2, f2)):
        assert hash(v) == hash(r)
        assert v == r and r == v
    d = {f0: 'zero', f1: 'one'}
    assert d[v0] == 'zero' and d[v1] == 'one'

    # Ordering between views and reals!
    assert v0 < v1 < v2
    assert v0 <= f0
    assert f0 <= v0
    assert v0 < f1
    assert f0 < v1
    assert v2 > f1
    assert f2 >= v2

    # Slicing, concatenation, extend, copy, insert, pop, reverse, delitem, clear, pickle!
    sl = s[1:]
    assert isinstance(sl, dc.Soa) and len(sl) == 2 and sl[0] == f1 and sl[1] == f2

    s2 = s.copy()
    assert s2 == s and s2 is not s
    s2.append(s[0])  # append from view!
    assert len(s2) == 4 and s2[3] == f0

    s3 = s + sl
    assert len(s3) == 5 and s3.to_list() == [f0, f1, f2, f1, f2]

    s2[0] = s[2]  # setitem from view!
    assert s2[0] == f2
    s2[1:3] = sl
    assert len(s2) == 4 and s2[1] == f1 and s2[2] == f2

    s2.insert(0, f0)
    assert s2[0] == f0 and len(s2) == 5

    popped = s2.pop()
    assert type(popped) is _SoaFrozen and popped == f0 and len(s2) == 4

    s2.reverse()
    assert [v.x for v in s2] == [2, 1, 2, 1]
    assert [v.x for v in reversed(s2)] == [1, 2, 1, 2]

    del s2[1:3]
    assert len(s2) == 2

    # Pickle round-trip!
    restored = pickle.loads(pickle.dumps(s))  # noqa: S301
    assert restored == s and restored.to_list() == [f0, f1, f2]

    s2.clear()
    assert len(s2) == 0 and not s2
    with pytest.raises(IndexError):
        s2.pop()
    with pytest.raises(IndexError):
        _ = s2[0]
    with pytest.raises(TypeError):
        s2.append('nope')  # type: ignore[arg-type]


def test_soa_empty_init_false_and_inheritance() -> None:
    # 0-field dataclass
    es = dc.Soa(_SoaEmpty, [_SoaEmpty(), _SoaEmpty()])
    assert len(es) == 2
    assert es[0] == _SoaEmpty()
    assert type(dc.replace(es[0])) is _SoaEmpty
    assert type(es.pop()) is _SoaEmpty and len(es) == 1
    assert pickle.loads(pickle.dumps(es)) == es  # noqa: S301

    # init=False + __post_init__
    ifs = dc.Soa(_SoaInitFalse, [_SoaInitFalse(3), _SoaInitFalse(7)])
    assert ifs[0].derived == 30 and ifs[1].derived == 70
    ifs[0].derived = 999
    # materialize preserves stored derived without re-running __post_init__!
    m = ifs.materialize(0)
    assert type(m) is _SoaInitFalse and m.x == 3 and m.derived == 999
    # dc.replace re-runs __init__/__post_init__ as standard dataclasses.replace does!
    r = dc.replace(ifs[0], x=5)
    assert type(r) is _SoaInitFalse and r.x == 5 and r.derived == 50

    # Inheritance with inline field in base!
    cs = dc.Soa(_SoaChild, [_SoaChild(11, _SoaSym(4, 5), 22)])
    assert cs[0].base_i == 11 and cs[0].base_sym == _SoaSym(4, 5) and cs[0].child_u == 22
    cs[0].base_sym = _SoaSym(8, 9)
    assert cs.materialize(0) == _SoaChild(11, _SoaSym(8, 9), 22)
    assert dc.replace(cs[0], child_u=99) == _SoaChild(11, _SoaSym(8, 9), 99)


def test_soa_replace_reversed() -> None:
    def _mk_rows(n: int, offset: int = 0) -> list[_SoaRow]:
        return [
            _SoaRow(
                k + offset,
                (k + offset) * 2,
                (1 << 34) + k + offset,
                (k & 1) == 0,
                float(k + offset) + 0.5,
                f's{k + offset}',
                _WeakBox(),
                _SoaSym(k & 3, k + offset),
                _SoaTag(f't{k + offset}', k) if (k & 1) == 0 else None,
            )
            for k in range(n)
        ]

    # Grow (dst len 3 -> n=12)
    src_rows = _mk_rows(20)
    src = dc.Soa(_SoaRow, src_rows)
    dst = dc.Soa(_SoaRow, _mk_rows(3, offset=100))
    dst.replace_reversed(src, 12)
    assert dst.to_list() == list(reversed(src_rows[:12]))

    # Exact overwrite (dst len 12 -> n=12)
    src2_rows = _mk_rows(15, offset=200)
    src2 = dc.Soa(_SoaRow, src2_rows)
    dst.replace_reversed(src2, 12)
    assert dst.to_list() == list(reversed(src2_rows[:12]))

    # Shrink <= 64 (dst len 12 -> n=5) and verify truncated tail refs are released!
    tail_ref = weakref.ref(dst[11].payload)
    src2_rows.clear()
    src2.clear()
    gc.collect()
    assert tail_ref() is not None
    dst.replace_reversed(src, 5)
    assert dst.to_list() == list(reversed(src_rows[:5]))
    gc.collect()
    assert tail_ref() is None

    # Shrink > 64 (dst len 100 -> n=20; hits `_shrink_tail`) and verify tail ref release!
    big_dst = dc.Soa(_SoaRow, _mk_rows(100, offset=500))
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

    # Self-aliasing: `s.replace_reversed(s, n)` for both n == len(s) and n < len(s) (small & large shrink).
    self_rows = _mk_rows(80, offset=300)
    s_self = dc.Soa(_SoaRow, self_rows)
    s_self.replace_reversed(s_self, 80)
    assert s_self.to_list() == list(reversed(self_rows))
    s_self.replace_reversed(s_self, 10)
    assert s_self.to_list() == list(reversed(list(reversed(self_rows))[:10]))
    s_self.replace_reversed(s_self, 4)
    assert len(s_self) == 4
    s_self.replace_reversed(s_self, 0)
    assert len(s_self) == 0

    # Zero-column SoA (`_SoaEmpty`)
    e_src = dc.Soa(_SoaEmpty, [_SoaEmpty() for _ in range(5)])
    e_dst = dc.Soa(_SoaEmpty, [_SoaEmpty()])
    e_dst.replace_reversed(e_src, 4)
    assert len(e_dst) == 4
    e_dst.replace_reversed(e_dst, 2)
    assert len(e_dst) == 2
    with pytest.raises(IndexError):
        e_dst.replace_reversed(e_src, 6)
    with pytest.raises(TypeError):
        e_dst.replace_reversed(dst, 0)  # type: ignore[arg-type]

    # Error checks on multi-column SoA
    other_soa = dc.Soa(_SoaFrozen, [_SoaFrozen(1, 'a', _SoaSym(0, 0), None)])
    with pytest.raises(TypeError):
        dst.replace_reversed(other_soa, 0)  # type: ignore[arg-type]
    with pytest.raises(IndexError):
        dst.replace_reversed(dst, -1)
    with pytest.raises(IndexError):
        dst.replace_reversed(dst, len(dst) + 1)


def test_soa_empty_delitem_int_subclass() -> None:
    """Regression test for BUG-59: zero-column Soa.__delitem__ accepts int subclasses like __getitem__/__setitem__."""

    class _Idx(int):
        pass

    empty = dc.Soa(_SoaEmpty, [_SoaEmpty() for _ in range(3)])
    del empty[_Idx(1)]
    assert len(empty) == 2
    del empty[True]
    assert len(empty) == 1
