"""
Typed pattern AST (Layer 2B), capture variables (`Var[T]`), zero-dict `Match`, and reusable typed extractors.

Patterns are pure immutable dataclasses with no fluent builder chains and no stringly-typed capture names.
Every capture is a typed `Var[T]` token; repeating the same `Var` token in a pattern constrains the matched
values to be identical (`a is b`).
"""
import sys
import threading
import types
import typing as ta

from ...utils import check
from ...utils import dataclasses as dc
from ...utils.abstract import Abstract


if ta.TYPE_CHECKING:
    from ..ir.traits import OpTraits
    from ..ir.values import Value

    STRIP_DUP: Extractor[Value, Value]


T = ta.TypeVar('T')
U = ta.TypeVar('U')
InT = ta.TypeVar('InT')
OutT = ta.TypeVar('OutT')


##


@dc.dataclass(eq=False, frozen=True, slots=True)
class Var(ta.Generic[T]):
    """Typed capture variable token. Identity distinguishes variables; repeating the same `Var` implies `is`."""

    name: str
    typ: type[ta.Any] | tuple[type[ta.Any], ...] | None = None

    def __repr__(self) -> str:
        if self.typ is None:
            return f'Var({self.name!r})'
        if isinstance(self.typ, tuple):
            tname = ' | '.join(t.__name__ for t in self.typ)
        else:
            tname = self.typ.__name__
        return f'Var({self.name!r}, {tname})'


def var(name: str, typ: type[T] | None = None) -> Var[T]:
    return Var(name, typ)


def _match_getitem_slow(keys: tuple[Var[ta.Any], ...], vals: tuple[ta.Any, ...], v: Var[T]) -> T:
    for i in range(4, len(keys)):
        if keys[i] is v:
            return vals[i]
    raise KeyError(v)


@ta.final
@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Match:
    """
    Typed, zero-dict match bindings passed to Layer 2B handlers (`lambda ctx, m: m[x]`).

    Uses a compact `no_gc` slotted pair of parallel tuples with unrolled identity lookup and a cold helper so HIR
    splices `__getitem__` and partial escape analysis eliminates `Match` allocations.
    """

    _keys: tuple[Var[ta.Any], ...]
    _vals: tuple[ta.Any, ...]

    def __getitem__(self, v: Var[T]) -> T:
        keys = self._keys
        vals = self._vals
        n = len(keys)
        if n >= 1 and keys[0] is v:
            return vals[0]
        if n >= 2 and keys[1] is v:
            return vals[1]
        if n >= 3 and keys[2] is v:
            return vals[2]
        if n >= 4 and keys[3] is v:
            return vals[3]
        return _match_getitem_slow(keys, vals, v)

    def get(self, v: Var[T], default: U = None) -> T | U:  # type: ignore[assignment]
        keys = self._keys
        vals = self._vals
        n = len(keys)
        if n >= 1 and keys[0] is v:
            return vals[0]
        if n >= 2 and keys[1] is v:
            return vals[1]
        if n >= 3 and keys[2] is v:
            return vals[2]
        if n >= 4 and keys[3] is v:
            return vals[3]
        for i in range(4, n):
            if keys[i] is v:
                return vals[i]
        return default

    def __contains__(self, v: object) -> bool:
        return any(k is v for k in self._keys)


# Extractors and annotation markers


@dc.dataclass(frozen=True, slots=True)
class Extractor(ta.Generic[InT, OutT]):
    """
    Reusable typed active pattern (ISLE-style extractor).

    Pure extractors are CSE'd across overlapping rules on the same path by the decision-tree compiler. When `fallible`
    is True, returning `None` signals a match failure on that branch. When `identity_unless_type` is set, the extractor
    is guaranteed to be the identity function whenever `type(v) is not identity_unless_type`, allowing codegen to skip
    the call inline on the fast path.
    """

    name: str
    fn: ta.Callable[[InT], OutT]
    fallible: bool = False
    pure: bool = True
    identity_unless_type: type | None = None


_DUP_CLS: type | None = None
_STRIP_DUP_LOCK = threading.Lock()
_STRIP_DUP_CACHE: Extractor[ta.Any, ta.Any] | None = None


def _get_dup_cls() -> type:
    global _DUP_CLS
    cls = _DUP_CLS
    if cls is None:
        from ..ir.ops import Dup
        _DUP_CLS = cls = Dup
    return cls


def _strip_dup_impl(v: Value) -> Value:
    dup = _DUP_CLS
    if dup is None:
        dup = _get_dup_cls()
    while type(v) is dup:
        v = ta.cast(ta.Any, v).args[0]
    return v


def _get_strip_dup() -> Extractor[Value, Value]:
    global _STRIP_DUP_CACHE
    ext = _STRIP_DUP_CACHE
    if ext is None:
        with _STRIP_DUP_LOCK:
            ext = _STRIP_DUP_CACHE
            if ext is None:
                dup = _get_dup_cls()
                ext = Extractor(
                    name='strip_dup',
                    fn=_strip_dup_impl,
                    fallible=False,
                    pure=True,
                    identity_unless_type=dup,
                )
                _STRIP_DUP_CACHE = ext
                globals()['STRIP_DUP'] = ext
    return ext


def __getattr__(name: str) -> ta.Any:
    if name == 'STRIP_DUP':
        return _get_strip_dup()
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')


@dc.dataclass(frozen=True, slots=True)
class ValEq:
    """Annotation marker constraining `.value == value` (e.g. `Annotated[ConstInt, ValEq(0)]`)."""

    value: ta.Any


@dc.dataclass(frozen=True, slots=True)
class ValIn:
    """Annotation marker constraining `.value in values`."""

    values: tuple[ta.Any, ...]


@dc.dataclass(frozen=True, slots=True)
class ObjIs:
    """Annotation marker constraining `.obj is value` (e.g. `Annotated[Const, ObjIs(None)]`)."""

    value: ta.Any


@dc.dataclass(frozen=True, slots=True)
class ConstOf:
    """Annotation marker constraining `type(x.obj)` on a `Const` op."""

    types: tuple[type, ...]

    def __post_init__(self) -> None:
        raw: object = self.types
        if isinstance(raw, type):
            object.__setattr__(self, 'types', (raw,))

    @classmethod
    def of(cls, *types_: type) -> ConstOf:
        return cls(tuple(types_))


@dc.dataclass(frozen=True, slots=True)
class RepIs:
    """Annotation marker constraining `.rep is rep`."""

    rep: ta.Any


@dc.dataclass(frozen=True, slots=True)
class AttrEq:
    """Annotation marker constraining `getattr(x, attr) == value`."""

    attr: str
    value: ta.Any


@dc.dataclass(frozen=True, slots=True)
class AttrIs:
    """Annotation marker constraining `getattr(x, attr) is value`."""

    attr: str
    value: ta.Any


@dc.dataclass(frozen=True, slots=True)
class AttrIn:
    """Annotation marker constraining `getattr(x, attr) in values`."""

    attr: str
    values: tuple[ta.Any, ...]


@dc.dataclass(frozen=True, slots=True)
class AttrNotEq:
    """Annotation marker constraining `getattr(x, attr) != value`."""

    attr: str
    value: ta.Any


@dc.dataclass(frozen=True, slots=True)
class AttrIsNot:
    """Annotation marker constraining `getattr(x, attr) is not value`."""

    attr: str
    value: ta.Any


@dc.dataclass(frozen=True, slots=True)
class AttrNotIn:
    """Annotation marker constraining `getattr(x, attr) not in values`."""

    attr: str
    values: tuple[ta.Any, ...]


@dc.dataclass(frozen=True, slots=True)
class HasTrait:
    """Annotation marker constraining an IR `Op` to have all bits of `OpTraits` `trait`."""

    trait: ta.Any


@dc.dataclass(frozen=True, slots=True)
class IsNoneMarker:
    """Annotation marker constraining a value to be `None` (`x is None`)."""


@dc.dataclass(frozen=True, slots=True)
class IsNotNoneMarker:
    """Annotation marker constraining a value to be non-`None` (`x is not None`)."""


IS_NONE = IsNoneMarker()
IS_NOT_NONE = IsNotNoneMarker()


@dc.dataclass(frozen=True, slots=True)
class Pred:
    """Annotation marker applying a boolean predicate `fn(x)`."""

    fn: ta.Callable[[ta.Any], bool]
    name: str = ''


# Pattern AST


class Pat(Abstract):
    """Base class for immutable pattern AST nodes."""

    __slots__ = ()

    def __or__(self, other: Pat) -> OrPat:
        left = self.alts if isinstance(self, OrPat) else (self,)
        right = other.alts if isinstance(other, OrPat) else (other,)
        return OrPat(alts=(*left, *right))

    def __and__(self, other: Pat) -> AndPat:
        left = self.pats if isinstance(self, AndPat) else (self,)
        right = other.pats if isinstance(other, AndPat) else (other,)
        return AndPat(pats=(*left, *right))


@dc.dataclass(frozen=True, slots=True)
class AnyPat(Pat):
    """Matches any value, optionally binding it to `bind`."""

    bind: Var[ta.Any] | None = None


@dc.dataclass(frozen=True, slots=True)
class TypePat(Pat):
    """Matches values whose runtime type is in `types` (exact `type(x) is T` when `exact=True`)."""

    types: tuple[type, ...]
    exact: bool = True
    bind: Var[ta.Any] | None = None

    def __post_init__(self) -> None:
        check.arg(len(self.types) > 0)


@dc.dataclass(frozen=True, slots=True)
class ConstPat(Pat):
    """Matches a scalar/constant value by `==` or `is`."""

    value: ta.Any
    by_identity: bool = False
    bind: Var[ta.Any] | None = None


@dc.dataclass(frozen=True, slots=True)
class InPat(Pat):
    """Matches a value present in `values`."""

    values: tuple[ta.Any, ...]
    bind: Var[ta.Any] | None = None


@dc.dataclass(frozen=True, slots=True)
class OpPat(Pat):
    """
    Matches an IR node (or arbitrary slotted object) of class in `types` (if non-empty), with optional attribute
    sub-patterns, positional `.args` sub-patterns, commutativity, predicate, and root capture.
    """

    types: tuple[type, ...] = ()
    args: tuple[Pat, ...] | None = None
    attrs: tuple[tuple[str, Pat], ...] = ()
    exact_args: bool = True
    commutative: bool = False
    exact_type: bool = True
    bind: Var[ta.Any] | None = None
    pred: ta.Callable[[ta.Any], bool] | None = None

    def __post_init__(self) -> None:
        if self.commutative:
            check.arg(self.args is not None and len(self.args) == 2, 'commutative OpPat requires exactly 2 args')


@dc.dataclass(frozen=True, slots=True)
class AttrPat(Pat):
    """Matches an arbitrary object whose attribute `attr` matches `inner`."""

    attr: str
    inner: Pat
    bind: Var[ta.Any] | None = None


@dc.dataclass(frozen=True, slots=True)
class AndPat(Pat):
    """Conjunction of patterns that must all match the same subject."""

    pats: tuple[Pat, ...]
    bind: Var[ta.Any] | None = None

    def __post_init__(self) -> None:
        check.arg(len(self.pats) > 0)


@dc.dataclass(frozen=True, slots=True)
class NotPat(Pat):
    """Negation of a single-test atomic pattern (e.g. `!=`, `is not`, `not in`, `type(x) is not T`)."""

    inner: Pat
    bind: Var[ta.Any] | None = None


@dc.dataclass(frozen=True, slots=True)
class NotNonePat(Pat):
    """Matches any non-`None` value (`x is not None`)."""

    bind: Var[ta.Any] | None = None


@dc.dataclass(frozen=True, slots=True)
class TraitPat(Pat):
    """Matches an IR `Op` whose `OpTraits` bitmask contains all bits of `trait`."""

    trait: ta.Any
    bind: Var[ta.Any] | None = None


@dc.dataclass(frozen=True, slots=True)
class ExtractPat(Pat):
    """Applies `extractor` to the current value and matches `inner` against the extracted value."""

    extractor: Extractor[ta.Any, ta.Any]
    inner: Pat
    bind_raw: Var[ta.Any] | None = None


@dc.dataclass(frozen=True, slots=True)
class OrPat(Pat):
    """Disjunction of alternative patterns tried in order."""

    alts: tuple[Pat, ...]
    bind: Var[ta.Any] | None = None

    def __post_init__(self) -> None:
        check.arg(len(self.alts) > 0)


@dc.dataclass(frozen=True, slots=True)
class PredPat(Pat):
    """Matches `inner` and additionally checks `fn(value)`."""

    fn: ta.Callable[[ta.Any], bool]
    inner: Pat
    name: str = ''
    bind: Var[ta.Any] | None = None


# Constructors & coercion


_IR_PKG = (__package__ or 'paal.hir.matching').rpartition('.')[0] + '.ir'


def _is_wildcard_base(cls: type) -> bool:
    if cls is object:
        return True
    if (ops_mod := sys.modules.get(f'{_IR_PKG}.ops')) is not None and cls is ops_mod.Op:
        return True
    if (vals_mod := sys.modules.get(f'{_IR_PKG}.values')) is not None and cls is vals_mod.Value:
        return True
    return False


def _is_leaf_type(cls: type) -> bool:
    if _is_wildcard_base(cls):
        return False
    return not cls.__subclasses__()


def _literal_by_identity(v: ta.Any) -> bool:
    if v is None or isinstance(v, (
        bool,
        type,
        types.MethodDescriptorType,
        types.ClassMethodDescriptorType,
        types.WrapperDescriptorType,
        types.FunctionType,
    )):
        return True
    if isinstance(v, types.BuiltinFunctionType):
        # Module-level C builtins (`len`, `math.sqrt`, ...) are singletons, while bound C classmethods like
        # `int.from_bytes` allocate a fresh wrapper per attribute access and must match by type + `==`.
        self_obj = getattr(v, '__self__', None)
        return self_obj is None or isinstance(self_obj, types.ModuleType)
    if (reps_mod := sys.modules.get(f'{_IR_PKG}.reps')) is not None and isinstance(v, reps_mod.Rep):
        return True
    return False


def _coerce_attr_pat(val: ta.Any) -> Pat:
    if isinstance(val, Pat):
        return val
    if isinstance(val, Var):
        return to_pat(val)
    if isinstance(val, ConstOf):
        return TypePat(types=val.types, exact=True)
    if isinstance(val, ValIn):
        return InPat(values=val.values)
    return ConstPat(value=val, by_identity=_literal_by_identity(val))


def to_pat(obj: ta.Any) -> Pat:
    """Coerce a `Pat`, typed `Var`, class, or literal into a `Pat`."""

    if isinstance(obj, Pat):
        return obj

    if isinstance(obj, Var):
        if obj.typ is None:
            return AnyPat(bind=obj)
        types = obj.typ if isinstance(obj.typ, tuple) else (obj.typ,)
        if any(_is_wildcard_base(t) for t in types):
            return AnyPat(bind=obj)
        exact = all(_is_leaf_type(t) for t in types)
        return TypePat(types=types, exact=exact, bind=obj)

    if isinstance(obj, type):
        if _is_wildcard_base(obj):
            return AnyPat()
        return TypePat(types=(obj,), exact=_is_leaf_type(obj))

    return ConstPat(value=obj, by_identity=_literal_by_identity(obj))


def any_pat(bind: Var[ta.Any] | None = None) -> AnyPat:
    return AnyPat(bind=bind)


def eq_pat(value: ta.Any, *, bind: Var[ta.Any] | None = None) -> ConstPat:
    return ConstPat(value=value, by_identity=False, bind=bind)


def is_pat(value: ta.Any, *, bind: Var[ta.Any] | None = None) -> ConstPat:
    return ConstPat(value=value, by_identity=True, bind=bind)


def in_pat(*values: ta.Any, bind: Var[ta.Any] | None = None) -> InPat:
    return InPat(values=tuple(values), bind=bind)


def or_pat(*alts: ta.Any, bind: Var[ta.Any] | None = None) -> OrPat:
    return OrPat(alts=tuple(to_pat(a) for a in alts), bind=bind)


def and_pat(*pats: ta.Any, bind: Var[ta.Any] | None = None) -> AndPat:
    return AndPat(pats=tuple(to_pat(p) for p in pats), bind=bind)


def attr_pat(attr: str, inner: ta.Any, *, bind: Var[ta.Any] | None = None) -> AttrPat:
    return AttrPat(attr=attr, inner=to_pat(inner), bind=bind)


def not_pat(inner: ta.Any, *, bind: Var[ta.Any] | None = None) -> NotPat:
    return NotPat(inner=to_pat(inner), bind=bind)


def not_none_pat(*, bind: Var[ta.Any] | None = None) -> NotNonePat:
    return NotNonePat(bind=bind)


def is_none_pat(*, bind: Var[ta.Any] | None = None) -> ConstPat:
    return ConstPat(value=None, by_identity=True, bind=bind)


def has_trait_pat(trait: OpTraits, *, bind: Var[ta.Any] | None = None) -> TraitPat:
    return TraitPat(trait=trait, bind=bind)


def pred_pat(
        fn: ta.Callable[[ta.Any], bool],
        inner: ta.Any = None,
        *,
        name: str = '',
        bind: Var[ta.Any] | None = None,
) -> PredPat:
    inner_pat = AnyPat() if inner is None else to_pat(inner)
    return PredPat(fn=fn, inner=inner_pat, name=name or getattr(fn, '__name__', 'pred'), bind=bind)


def extract_pat(
        extractor: Extractor[ta.Any, ta.Any],
        inner: ta.Any,
        *,
        bind_raw: Var[ta.Any] | None = None,
) -> ExtractPat:
    return ExtractPat(extractor=extractor, inner=to_pat(inner), bind_raw=bind_raw)


def strip_dup(inner: ta.Any, *, bind_raw: Var[ta.Any] | None = None) -> ExtractPat:
    """Wrap `inner` so `Dup` chains are stripped before matching."""

    return ExtractPat(extractor=_get_strip_dup(), inner=to_pat(inner), bind_raw=bind_raw)


def op_pat(
        cls: type | tuple[type, ...],
        *args: ta.Any,
        attrs: ta.Mapping[str, ta.Any] | None = None,
        bind: Var[ta.Any] | None = None,
        commutative: bool = False,
        exact_args: bool = True,
        exact_type: bool | None = None,
        pred: ta.Callable[[ta.Any], bool] | None = None,
) -> OpPat:
    types = cls if isinstance(cls, tuple) else (cls,)
    check.arg(len(types) > 0, 'op_pat requires at least one type')
    pat_args = tuple(to_pat(a) for a in args) if args else None
    pat_attrs = (
        tuple((k, _coerce_attr_pat(v)) for k, v in sorted(attrs.items()))
        if attrs else ()
    )
    eff_exact = all(_is_leaf_type(t) for t in types) if exact_type is None else exact_type
    return OpPat(
        types=types,
        args=pat_args,
        attrs=pat_attrs,
        exact_args=exact_args,
        commutative=commutative,
        exact_type=eff_exact,
        bind=bind,
        pred=pred,
    )


def collect_pat_vars(pat: Pat) -> set[Var[ta.Any]]:
    """Collect all `Var` tokens bound on every alternative of `pat` (intersection across `OrPat`)."""

    if isinstance(pat, (AnyPat, TypePat, ConstPat, InPat, NotNonePat, TraitPat)):
        return {pat.bind} if pat.bind is not None else set()
    if isinstance(pat, OpPat):
        out: set[Var[ta.Any]] = {pat.bind} if pat.bind is not None else set()
        for _, ap in pat.attrs:
            out |= collect_pat_vars(ap)
        if pat.args is not None:
            for ap in pat.args:
                out |= collect_pat_vars(ap)
        return out
    if isinstance(pat, AttrPat):
        out = collect_pat_vars(pat.inner)
        if pat.bind is not None:
            out.add(pat.bind)
        return out
    if isinstance(pat, AndPat):
        out = {pat.bind} if pat.bind is not None else set()
        for sub in pat.pats:
            out |= collect_pat_vars(sub)
        return out
    if isinstance(pat, NotPat):
        return {pat.bind} if pat.bind is not None else set()
    if isinstance(pat, ExtractPat):
        out = collect_pat_vars(pat.inner)
        if pat.bind_raw is not None:
            out.add(pat.bind_raw)
        return out
    if isinstance(pat, PredPat):
        out = collect_pat_vars(pat.inner)
        if pat.bind is not None:
            out.add(pat.bind)
        return out
    if isinstance(pat, OrPat):
        alt_sets = [collect_pat_vars(a) for a in pat.alts]
        common = set.intersection(*alt_sets) if alt_sets else set()
        if pat.bind is not None:
            common.add(pat.bind)
        return common
    raise TypeError(pat)


def collect_all_pat_vars(pat: Pat) -> list[Var[ta.Any]]:
    """Collect all `Var` tokens appearing anywhere in `pat` (in deterministic traversal order, deduplicated)."""

    seen: set[Var[ta.Any]] = set()
    out: list[Var[ta.Any]] = []

    def _add(v: Var[ta.Any] | None) -> None:
        if v is not None and v not in seen:
            seen.add(v)
            out.append(v)

    def _walk(p: Pat) -> None:
        if isinstance(p, (AnyPat, TypePat, ConstPat, InPat, NotNonePat, TraitPat)):
            _add(p.bind)
        elif isinstance(p, OpPat):
            _add(p.bind)
            for _, ap in p.attrs:
                _walk(ap)
            if p.args is not None:
                for ap in p.args:
                    _walk(ap)
        elif isinstance(p, AttrPat):
            _add(p.bind)
            _walk(p.inner)
        elif isinstance(p, AndPat):
            _add(p.bind)
            for sub in p.pats:
                _walk(sub)
        elif isinstance(p, NotPat):
            _add(p.bind)
            _walk(p.inner)
        elif isinstance(p, ExtractPat):
            _add(p.bind_raw)
            _walk(p.inner)
        elif isinstance(p, PredPat):
            _add(p.bind)
            _walk(p.inner)
        elif isinstance(p, OrPat):
            _add(p.bind)
            for a in p.alts:
                _walk(a)
        else:
            raise TypeError(p)

    _walk(pat)
    return out
