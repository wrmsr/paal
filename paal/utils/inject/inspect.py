import typing as ta

from .. import check
from .. import dataclasses as dc
from ..collections.misc import make_map
from ..collections.misc import multi_map
from .keys import Key
from .keys import as_key
lazy from .impl import inspect as _inspect


T = ta.TypeVar('T')
P = ta.ParamSpec('P')
R = ta.TypeVar('R')


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
@dc.class_options(cache_hash=True, terse_repr=True)
class Kwarg:
    name: str
    key: Key

    _: dc.KW_ONLY

    has_default: bool = False

    def __post_init__(self) -> None:
        check.isinstance(self.key, Key)
        check.non_empty_str(self.name)


@ta.final
@dc.dataclass(frozen=True, slots=True)
@dc.class_options(cache_hash=True, terse_repr=True)
class Kwargs(ta.Sequence[Kwarg]):
    seq: tuple[Kwarg, ...] = ()

    _by_name: ta.Mapping[str, Kwarg] = dc.field(init=False, repr=False, compare=False)
    _by_key: ta.Mapping[Key, tuple[Kwarg, ...]] = dc.field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        seq = tuple(self.seq)
        object.__setattr__(self, 'seq', seq)
        if bad := [kw for kw in seq if not isinstance(kw, Kwarg)]:
            raise TypeError(bad)
        object.__setattr__(self, '_by_name', make_map(((kw.name, kw) for kw in seq), strict=True))
        by_key_raw = multi_map((kw.key, kw) for kw in seq)
        object.__setattr__(self, '_by_key', {k: tuple(vs) for k, vs in by_key_raw.items()})

    @classmethod
    def of(
            cls,
            *kws: Kwarg,
            **kwargs: tuple[Key | ta.Any, bool] | Key | ta.Any,
    ) -> Kwargs:
        lst: list[Kwarg] = list(kws)
        for n, v in kwargs.items():
            if isinstance(v, tuple):
                kw_k, kw_hd = v
                lst.append(Kwarg(n, as_key(kw_k), has_default=kw_hd))
            else:
                lst.append(Kwarg(n, as_key(v)))
        return Kwargs(tuple(lst))

    @property
    def by_name(self) -> ta.Mapping[str, Kwarg]:
        return self._by_name

    @property
    def by_key(self) -> ta.Mapping[Key, tuple[Kwarg, ...]]:
        return self._by_key

    @property
    def keys(self) -> frozenset[Key]:
        return frozenset(self._by_key)

    @property
    def optional_keys(self) -> frozenset[Key]:
        return frozenset(kw.key for kw in self.seq if kw.has_default)

    @ta.overload
    def __getitem__(self, index: str | int, /) -> Kwarg: ...

    @ta.overload
    def __getitem__(self, index: Key | slice, /) -> ta.Sequence[Kwarg]: ...

    def __getitem__(self, index: str | int | Key | slice, /) -> Kwarg | ta.Sequence[Kwarg]:
        if isinstance(index, str):
            return self._by_name[index]
        if isinstance(index, Key):
            return self._by_key[index]
        return self.seq[index]

    def __bool__(self) -> bool:
        return bool(self.seq)

    def __len__(self) -> int:
        return len(self.seq)

    def __iter__(self) -> ta.Iterator[Kwarg]:
        return iter(self.seq)

    def __contains__(self, value: object, /) -> bool:
        if isinstance(value, str):
            return value in self._by_name
        if isinstance(value, Key):
            return value in self._by_key
        if isinstance(value, Kwarg):
            return value in self.seq
        raise TypeError(value)

    def override(
            self,
            *kws: Kwarg,
            **kwargs: tuple[Key | ta.Any, bool] | Key | ta.Any,
    ) -> Kwargs:
        if not kws and not kwargs:
            return self

        new_kws: dict[str, Kwarg] = {kw.name: kw for kw in self.seq}
        for kw in Kwargs.of(*kws, **kwargs):
            new_kws[kw.name] = kw
        return Kwargs(tuple(new_kws.values()))

    def drop(self, *what: str | Key, strict: bool = False) -> Kwargs:
        if not what:
            return self

        if strict:
            if missing := [cur for cur in what if cur not in self]:
                raise KeyError(missing)

        names: set[str] = set()
        keys: set[Key] = set()
        for cw in what:
            if isinstance(cw, str):
                names.add(cw)
            elif isinstance(cw, Key):
                keys.add(cw)
            else:
                raise TypeError(cw)

        return Kwargs(tuple(
            cur
            for cur in self.seq
            if cur.name not in names and cur.key not in keys
        ))


@ta.final
@dc.dataclass(frozen=True, slots=True)
@dc.class_options(cache_hash=True, terse_repr=True)
class KwargsTarget:
    obj: ta.Any
    kwargs: Kwargs

    @classmethod
    def of(
            cls,
            obj: ta.Any,
            *kws: Kwarg,
            **kwargs: tuple[Key | ta.Any, bool] | Key | ta.Any,
    ) -> KwargsTarget:
        return cls(obj, Kwargs.of(*kws, **kwargs))

    def override(
            self,
            *kws: Kwarg,
            **kwargs: tuple[Key | ta.Any, bool] | Key | ta.Any,
    ) -> KwargsTarget:
        if not kws and not kwargs:
            return self
        return dc.replace(self, kwargs=self.kwargs.override(*kws, **kwargs))

    def drop(self, *what: str | Key, strict: bool = False) -> KwargsTarget:
        if not what:
            return self
        return dc.replace(self, kwargs=self.kwargs.drop(*what, strict=strict))


##


def tag(obj: T, **kwargs: ta.Any) -> T:
    return _inspect.tag(obj, **kwargs)


def tags(**kwargs: ta.Any) -> ta.Callable[[ta.Callable[P, R]], ta.Callable[P, R]]:
    return _inspect.tags(**kwargs)


def build_kwargs_target(
        obj: ta.Any,
        *,
        skip_args: int = 0,
        skip_kwargs: ta.Iterable[str] | None = None,
        raw_optional: bool = False,
        non_strict: bool = False,
) -> KwargsTarget:
    return _inspect.build_kwargs_target(
        obj,
        skip_args=skip_args,
        skip_kwargs=skip_kwargs,
        raw_optional=raw_optional,
        non_strict=non_strict,
    )


def target(**kwargs: ta.Any) -> ta.Callable[[ta.Any], KwargsTarget]:
    def inner(obj: ta.Any) -> KwargsTarget:
        return KwargsTarget.of(obj, **kwargs)
    return inner
