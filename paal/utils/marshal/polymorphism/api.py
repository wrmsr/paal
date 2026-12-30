import threading
import typing as ta

from ... import check
from ... import dataclasses as dc
from ...abstract import Abstract
from ...abstract import is_abstract
from ...objects import Identity
from ...objects import deep_subclasses
from ..api.configs import Config
from ..api.errors import MarshalError
from ..api.metadata import add_class_metadata
from ..api.naming import NamedCasing
from ..api.naming import Naming
from ..api.naming import as_naming
from ..api.naming import translate_name


T = ta.TypeVar('T')


##


class PolymorphismTagError(MarshalError):
    pass


class PolymorphismSuffixError(MarshalError):
    pass


class PolymorphismSubtypeError(MarshalError):
    pass


class PolymorphismTaggingError(MarshalError):
    pass


##


@dc.dataclass(frozen=True, slots=True)
class TypeTagging(Config, Abstract):
    pass


@ta.final
@dc.dataclass(frozen=True, slots=True)
class WrapperTypeTagging(TypeTagging):
    pass


@ta.final
@dc.dataclass(frozen=True, slots=True)
class FieldTypeTagging(TypeTagging):
    field: str


type SimpleTypeTagging = ta.Literal['wrapper']

_SIMPLE_TYPE_TAGGING_MAP: ta.Final[ta.Mapping[SimpleTypeTagging, TypeTagging]] = frozendict({  # noqa
    'wrapper': WrapperTypeTagging(),
})


@ta.overload
def as_type_tagging(type_tagging: TypeTagging | SimpleTypeTagging) -> TypeTagging: ...


@ta.overload
def as_type_tagging(type_tagging: TypeTagging | SimpleTypeTagging | None) -> TypeTagging | None: ...


def as_type_tagging(type_tagging: TypeTagging | SimpleTypeTagging | None) -> TypeTagging | None:
    if type_tagging is None:
        return None
    if isinstance(type_tagging, TypeTagging):
        return type_tagging
    return _SIMPLE_TYPE_TAGGING_MAP[type_tagging]


##


type SuffixStrippingMode = ta.Literal['required', 'if_all', 'if_present']


@ta.final
@dc.dataclass(frozen=True, slots=True)
class SuffixStripping(Config):
    suffix: str | None = None

    _: dc.KW_ONLY

    mode: SuffixStrippingMode = 'if_all'


type SimpleSuffixStripping = SuffixStrippingMode

_SIMPLE_SUFFIX_STRIPPING_MAP: ta.Final[ta.Mapping[SimpleSuffixStripping, SuffixStripping]] = frozendict({  # noqa
    'required': SuffixStripping(mode='required'),
    'if_all': SuffixStripping(mode='if_all'),
    'if_present': SuffixStripping(mode='if_present'),
})


@ta.overload
def as_suffix_stripping(suffix_stripping: SuffixStripping | SimpleSuffixStripping) -> SuffixStripping: ...


@ta.overload
def as_suffix_stripping(suffix_stripping: SuffixStripping | SimpleSuffixStripping | None) -> SuffixStripping | None: ...


def as_suffix_stripping(
        suffix_stripping: SuffixStripping | SimpleSuffixStripping | None,
) -> SuffixStripping | None:
    if suffix_stripping is None:
        return None
    if isinstance(suffix_stripping, SuffixStripping):
        return suffix_stripping
    return _SIMPLE_SUFFIX_STRIPPING_MAP[suffix_stripping]


##


def cls_fqcn(cls: type) -> str | None:
    """Return `'module.qualname'` for a globally reachable class, or `None` for local classes."""

    if '<locals>' in cls.__qualname__:
        return None
    return f'{cls.__module__}.{cls.__qualname__}'


@ta.final
@dc.dataclass(frozen=True, slots=True)
class LazySubtype:
    """
    Not-yet-imported subtype: statically known `fqcn` plus lazy resolver thunk.

    Thread-safe cached resolution is deferred all the way to first use of its wire tag or instance.
    """

    fqcn: str
    resolver: ta.Callable[[], type] = dc.field(compare=False, repr=False)

    _lock: threading.Lock = dc.field(default_factory=threading.Lock, init=False, repr=False, compare=False)
    _resolved: type | None = dc.field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        check.non_empty_str(self.fqcn)

    def resolve(self) -> type:
        if (ty := self._resolved) is not None:
            return ty
        with self._lock:
            if (ty := self._resolved) is not None:
                return ty
            ty = check.isinstance(self.resolver(), type)
            check.state(not is_abstract(ty))
            object.__setattr__(self, '_resolved', ty)
            return ty


@ta.final
@dc.dataclass(frozen=True, slots=True)
class SubtypeInfo:
    """One participant in a polymorphism (loaded or lazily declared) bound to its wire tag."""

    ty: type | LazySubtype
    tag: str
    alts: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if isinstance(self.ty, type):
            check.state(not is_abstract(self.ty))
        else:
            check.isinstance(self.ty, LazySubtype)
        check.non_empty_str(self.tag)
        alts: ta.Any = self.alts
        if not isinstance(alts, frozenset):
            object.__setattr__(self, 'alts', frozenset(check.not_isinstance(alts, str)))

    @property
    def cls(self) -> type | None:
        return self.ty if isinstance(self.ty, type) else None

    @property
    def fqcn(self) -> str | None:
        if isinstance(self.ty, LazySubtype):
            return self.ty.fqcn
        return cls_fqcn(self.ty)

    def resolve(self) -> type:
        if isinstance(self.ty, type):
            return self.ty
        return self.ty.resolve()


@ta.final
@dc.dataclass(frozen=True, slots=True)
class SubtypeInfos:
    """Collection of subtype infos with eager validated lookup indexes."""

    lst: tuple[SubtypeInfo, ...]

    _by_ty: ta.Mapping[type, SubtypeInfo] = dc.field(init=False, repr=False, compare=False)
    _lazy_by_fqcn: ta.Mapping[str, SubtypeInfo] = dc.field(init=False, repr=False, compare=False)
    _by_tag: ta.Mapping[str, SubtypeInfo] = dc.field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        lst = tuple(self.lst)
        object.__setattr__(self, 'lst', lst)
        by_ty: dict[type, SubtypeInfo] = {}
        concrete_fqcns: set[str] = set()
        lazy_by_fqcn: dict[str, SubtypeInfo] = {}
        by_tag: dict[str, SubtypeInfo] = {}
        for i in lst:
            check.isinstance(i, SubtypeInfo)
            if (c := i.cls) is not None:
                if c in by_ty:
                    raise PolymorphismSubtypeError(f'Duplicate subtype: {c!r}')
                by_ty[c] = i
                if (f := i.fqcn) is not None:
                    concrete_fqcns.add(f)
            for t in (i.tag, *i.alts):
                if t in by_tag:
                    raise PolymorphismSubtypeError(f'Duplicate subtype tag {t!r}: {by_tag[t].ty!r}, {i.ty!r}')
                by_tag[t] = i
        for i in lst:
            if i.cls is not None:
                continue
            f = check.not_none(i.fqcn)
            if f in lazy_by_fqcn or f in concrete_fqcns:
                raise PolymorphismSubtypeError(f'Duplicate subtype fqcn: {f!r}')
            lazy_by_fqcn[f] = i
        object.__setattr__(self, '_by_ty', by_ty)
        object.__setattr__(self, '_lazy_by_fqcn', lazy_by_fqcn)
        object.__setattr__(self, '_by_tag', by_tag)

    def __iter__(self) -> ta.Iterator[SubtypeInfo]:
        return iter(self.lst)

    def __len__(self) -> int:
        return len(self.lst)

    def __bool__(self) -> bool:
        return bool(self.lst)

    @property
    def by_ty(self) -> ta.Mapping[type, SubtypeInfo]:
        """Concrete entries only; lazy entries are indexed in `lazy_by_fqcn`."""

        return self._by_ty

    @property
    def lazy_by_fqcn(self) -> ta.Mapping[str, SubtypeInfo]:
        """Lazy entries indexed by fqcn."""

        return self._lazy_by_fqcn

    @property
    def by_tag(self) -> ta.Mapping[str, SubtypeInfo]:
        return self._by_tag


@ta.final
@dc.dataclass(frozen=True, slots=True)
class Polymorphism:
    """Resolved root and its tagged subtypes (concrete and/or lazy)."""

    root: ta.Any
    subtypes: SubtypeInfos

    def __post_init__(self) -> None:
        check.isinstance(self.subtypes, SubtypeInfos)
        if isinstance(ty := self.root, type):
            for i in self.subtypes:
                if i.cls is not None:
                    check.issubclass(i.cls, ty)


@ta.final
@dc.dataclass(frozen=True, slots=True)
class DisjointPolymorphism:
    """Merger of polymorphisms with distinct roots presenting their combined subtype and tag spaces."""

    polymorphisms: tuple[Polymorphism, ...]

    def __post_init__(self) -> None:
        ps = tuple(self.polymorphisms)
        object.__setattr__(self, 'polymorphisms', ps)
        for p in ps:
            check.isinstance(p, Polymorphism)
        check.arg(len(ps) > 1)
        if len({id(p.root) for p in ps}) != len(ps):
            raise PolymorphismSubtypeError(f'Duplicate roots: {[p.root for p in ps]!r}')

    def merge_subtypes(self) -> SubtypeInfos:
        merged: dict[str | Identity[ta.Any], SubtypeInfo] = {}
        for p in self.polymorphisms:
            for i in p.subtypes:
                k: str | Identity[ta.Any] = i.fqcn if i.fqcn is not None else Identity(i.ty)
                if (x := merged.get(k)) is None:
                    merged[k] = i
                elif x.cls is not None and i.cls is not None and x.cls is not i.cls:
                    raise PolymorphismSubtypeError(f'Distinct subtype classes sharing fqcn {k!r}: {x.cls!r}, {i.cls!r}')
                elif (x.tag, x.alts) != (i.tag, i.alts):
                    raise PolymorphismSubtypeError(f'Conflicting subtype merger for {i.ty!r}: {x!r}, {i!r}')
                elif x.cls is None and i.cls is not None:
                    merged[k] = i
        return SubtypeInfos(tuple(merged.values()))


##


def _strip_suffixes(
        suffix_stripping: SuffixStripping,
        parent_name: str,
        child_names: ta.Iterable[str],
) -> dict[str, str]:
    names = set(check.not_isinstance(child_names, str))
    suffix = check.non_empty_str(suffix_stripping.suffix if suffix_stripping.suffix is not None else parent_name)

    if (missing := {cn for cn in names if not cn.endswith(suffix)}):
        if suffix_stripping.mode == 'required':
            raise PolymorphismSuffixError(suffix, missing)
        if suffix_stripping.mode == 'if_all':
            return {cn: cn for cn in names}

    return {cn: cn.removesuffix(suffix) for cn in names}


def make_suffix_stripper(
        suffix_stripping: SuffixStripping | None,
        parent_name: str,
        child_names: ta.Iterable[str],
) -> ta.Callable[[str], str]:
    if suffix_stripping is None:
        return lambda s: s
    return _strip_suffixes(suffix_stripping, parent_name, child_names).__getitem__


def _is_replaced_slots_dataclass(cls: type) -> bool:
    """
    True for an uncollected pre-slotted ghost class left in `Base.__subclasses__()` when `@dataclass(slots=True)`
    recreates the class with `__slots__`.
    """

    dp = cls.__dict__.get('__dataclass_params__')
    return dp is not None and bool(getattr(dp, 'slots', False)) and '__slots__' not in cls.__dict__


def concrete_deep_subclasses(cls: type[ta.Any]) -> list[type]:
    return [c for c in deep_subclasses(cls) if not is_abstract(c) and not _is_replaced_slots_dataclass(c)]


def polymorphism_from_subtypes(
        ty: type,
        subtype_tys: ta.Iterable[type],
        *,
        naming: Naming | NamedCasing | None = None,
        suffix_stripping: SuffixStripping | SimpleSuffixStripping | None = None,
) -> Polymorphism:
    sts = set(subtype_tys)
    naming_ = as_naming(naming)
    ss_ = as_suffix_stripping(suffix_stripping)
    strip_suffix = make_suffix_stripper(ss_, ty.__name__, {c.__name__ for c in sts})

    infos: list[SubtypeInfo] = []
    for cur in sorted(sts, key=lambda c: (c.__module__, c.__qualname__)):
        name = strip_suffix(cur.__name__)
        if naming_ is not None:
            name = translate_name(name, naming_)
        infos.append(SubtypeInfo(cur, name))

    return Polymorphism(ty, SubtypeInfos(tuple(infos)))


def polymorphism_from_subclasses(
        ty: type,
        *,
        naming: Naming | NamedCasing | None = None,
        suffix_stripping: SuffixStripping | SimpleSuffixStripping | None = None,
) -> Polymorphism:
    return polymorphism_from_subtypes(
        ty,
        concrete_deep_subclasses(ty),
        naming=naming,
        suffix_stripping=suffix_stripping,
    )


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class SubtypeConfig(Config):
    """Registers a concrete subtype under a polymorphic root's key in a ConfigRegistry."""

    ty: type

    _: dc.KW_ONLY

    tag: str | None = None
    alts: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        check.isinstance(self.ty, type)
        alts: ta.Any = self.alts
        if alts is not None and not isinstance(alts, tuple):
            object.__setattr__(self, 'alts', tuple(check.not_isinstance(alts, str)))


class SubtypeSource(Abstract):
    """Immutable, hashable description of where a polymorphic root's subtypes come from."""


@ta.final
@dc.dataclass(frozen=True, slots=True)
class ExplicitSubtypeSource(SubtypeSource):
    subtypes: SubtypeInfos


@ta.final
@dc.dataclass(frozen=True, slots=True)
class SubclassesSubtypeSource(SubtypeSource):
    pass


@ta.final
@dc.dataclass(frozen=True, slots=True)
class ConfigsSubtypeSource(SubtypeSource):
    pass


@ta.final
@dc.dataclass(frozen=True, slots=True)
class ManifestsSubtypeSource(SubtypeSource):
    """
    Collects `SubtypeManifest` entries whose resolved base path names the root.

    Entries stay lazy (`LazySubtype`) all the way into handler dispatch so subtype modules are never imported until
    their wire tag or instance is actually encountered.
    """

    loader: ta.Any = None


type SimpleSubtypeSource = ta.Literal['subclasses', 'configs', 'manifests']

_SIMPLE_SUBTYPE_SOURCE_MAP: ta.Final[ta.Mapping[SimpleSubtypeSource, SubtypeSource]] = frozendict({  # noqa
    'subclasses': SubclassesSubtypeSource(),
    'configs': ConfigsSubtypeSource(),
    'manifests': ManifestsSubtypeSource(),
})


def as_subtype_sources(
        *,
        source: SubtypeSource | SimpleSubtypeSource | None = None,
        sources: ta.Sequence[SubtypeSource | SimpleSubtypeSource] | None = None,
) -> tuple[SubtypeSource, ...] | None:
    if source is not None and sources is not None:
        raise ValueError('Must not specify both source and sources')
    if source is not None:
        sources = (source,)
    elif sources is None:
        return None
    return tuple(check.not_empty([
        sts if isinstance(sts, SubtypeSource) else _SIMPLE_SUBTYPE_SOURCE_MAP[sts]
        for sts in sources
    ]))


##


DEFAULT_POLYMORPHIC_SOURCE: ta.Final[SubtypeSource] = SubclassesSubtypeSource()
DEFAULT_POLYMORPHIC_TYPE_TAGGING: ta.Final[TypeTagging] = WrapperTypeTagging()


@ta.final
@dc.dataclass(frozen=True, kw_only=True, slots=True)
class PolymorphismMetadata:
    sources: tuple[SubtypeSource, ...]
    type_tagging: TypeTagging = DEFAULT_POLYMORPHIC_TYPE_TAGGING
    naming: Naming | None = None
    suffix_stripping: SuffixStripping | None = None


def set_polymorphic(
        *,
        source: SubtypeSource | SimpleSubtypeSource | None = None,
        sources: ta.Sequence[SubtypeSource | SimpleSubtypeSource] | None = None,
        type_tagging: TypeTagging | SimpleTypeTagging | None = None,
        naming: Naming | NamedCasing | None = None,
        suffix_stripping: SuffixStripping | SimpleSuffixStripping | None = None,
) -> ta.Callable[[type[T]], type[T]]:
    sources_ = as_subtype_sources(source=source, sources=sources) or (DEFAULT_POLYMORPHIC_SOURCE,)
    type_tagging_ = as_type_tagging(type_tagging) or DEFAULT_POLYMORPHIC_TYPE_TAGGING
    naming_ = as_naming(naming)
    suffix_stripping_ = as_suffix_stripping(suffix_stripping)

    md = PolymorphismMetadata(
        sources=sources_,
        type_tagging=type_tagging_,
        naming=naming_,
        suffix_stripping=suffix_stripping_,
    )

    def inner(cls: type[T]) -> type[T]:
        return add_class_metadata(cls, md)

    return inner
