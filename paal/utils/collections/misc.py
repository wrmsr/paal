import typing as ta

from .errors import DuplicateKeyError
from .identity import IdentityKeyDict
from .identity import IdentitySet


T = ta.TypeVar('T')
K = ta.TypeVar('K')
K2 = ta.TypeVar('K2')
V = ta.TypeVar('V')
V2 = ta.TypeVar('V2')


##


def merge_dicts(
        *dcts: ta.Mapping[K, V],
        pair_fn: ta.Callable[[K, V], tuple[K, V] | None] | None = None,
        conflict_fn: ta.Callable[[K, V, V], tuple[K, V] | None] | None = None,
) -> dict[K, V]:
    out: dict[K, V] = {}

    for d in dcts:
        for k_v in d.items():
            if pair_fn is not None and (k_v := pair_fn(*k_v)) is None:  # type: ignore[assignment]
                continue

            k, v = k_v
            if k in out:
                if conflict_fn is None:
                    raise DuplicateKeyError(k)

                if (k_v := conflict_fn(k, out[k], v)) is None:  # type: ignore[assignment]
                    continue
                k, v = k_v

            out[k] = v

    return out


##


class PartitionResult(ta.NamedTuple, ta.Generic[T]):
    t: list[T]
    f: list[T]


def partition(items: ta.Iterable[T], pred: ta.Callable[[T], bool]) -> PartitionResult[T]:
    t: list[T] = []
    f: list[T] = []
    for e in items:
        if pred(e):
            t.append(e)
        else:
            f.append(e)
    return PartitionResult(t, f)


##


def unique(
        it: ta.Iterable[T],
        *,
        key: ta.Callable[[T], ta.Any] | None = None,
        identity: bool = False,
        strict: bool = False,
) -> list[T]:
    if isinstance(it, str):
        raise TypeError(it)
    ret: list[T] = []
    seen: ta.MutableSet = IdentitySet() if identity else set()
    for e in it:
        if key is not None:
            k = key(e)
        else:
            k = e
        if k in seen:
            if strict:
                raise DuplicateKeyError(k, e)
        else:
            seen.add(k)
            ret.append(e)
    return ret


##


@ta.overload
def make_map(
        kvs: ta.Iterable[tuple[K, V]],
        *,
        identity: ta.Literal[False] = False,
        strict: bool = False,
) -> dict[K, V]:
    ...


@ta.overload
def make_map(
        kvs: ta.Iterable[tuple[K, V]],
        *,
        identity: bool = False,
        strict: bool = False,
) -> ta.MutableMapping[K, V]:
    ...


def make_map(
        kvs,
        *,
        identity=False,
        strict=False,
):
    d: ta.MutableMapping = IdentityKeyDict() if identity else {}
    for k, v in kvs:
        if k in d:
            if strict:
                raise DuplicateKeyError(k)
        else:
            d[k] = v
    return d


#


@ta.overload
def make_map_by(
        fn: ta.Callable[[V], K],
        vs: ta.Iterable[V],
        *,
        identity: ta.Literal[False] = False,
        strict: bool = False,
) -> dict[K, V]:
    ...


@ta.overload
def make_map_by(
        fn: ta.Callable[[V], K],
        vs: ta.Iterable[V],
        *,
        identity: bool = False,
        strict: bool = False,
) -> ta.MutableMapping[K, V]:
    ...


def make_map_by(
        fn,
        vs,
        *,
        identity=False,
        strict=False,
):
    return make_map(
        ((fn(v), v) for v in vs),
        identity=identity,
        strict=strict,
    )


##


@ta.overload
def map_keys(
        fn: ta.Callable[[K], K2],
        dct: ta.Mapping[K, V] | ta.Iterable[tuple[K, V]],
        *,
        identity: ta.Literal[False] = False,
        strict: bool = False,
) -> dict[K2, V]:
    return {}


@ta.overload
def map_keys(
        fn: ta.Callable[[K], K2],
        dct: ta.Mapping[K, V] | ta.Iterable[tuple[K, V]],
        *,
        identity: bool = False,
        strict: bool = False,
) -> ta.MutableMapping[K2, V]:
    return {}


def map_keys(
        fn,
        dct,
        *,
        identity=False,
        strict=False,
):
    return make_map(
        ((fn(k), v) for k, v in (dct.items() if isinstance(dct, ta.Mapping) else dct)),
        identity=identity,
        strict=strict,
    )


@ta.overload
def map_values(
        fn: ta.Callable[[V], V2],
        dct: ta.Mapping[K, V] | ta.Iterable[tuple[K, V]],
        *,
        identity: ta.Literal[False] = False,
        strict: bool = False,
) -> dict[K, V2]:
    return {}


@ta.overload
def map_values(
        fn: ta.Callable[[V], V2],
        dct: ta.Mapping[K, V] | ta.Iterable[tuple[K, V]],
        *,
        identity: bool = False,
        strict: bool = False,
) -> ta.MutableMapping[K2, V]:
    return {}


def map_values(
        fn,
        dct,
        *,
        identity=False,
        strict=False,
):
    return make_map(
        ((k, fn(v)) for k, v in (dct.items() if isinstance(dct, ta.Mapping) else dct)),
        identity=identity,
        strict=strict,
    )


##


@ta.overload
def multi_map(
        kvs: ta.Iterable[tuple[K, V]],
        *,
        identity: ta.Literal[False] = False,
) -> dict[K, list[V]]:
    ...


@ta.overload
def multi_map(
        kvs: ta.Iterable[tuple[K, V]],
        *,
        identity: bool = False,
) -> ta.MutableMapping[K, list[V]]:
    ...


def multi_map(
        kvs,
        *,
        identity=False,
):
    d: ta.MutableMapping = IdentityKeyDict() if identity else {}
    for k, v in kvs:
        try:
            l = d[k]
        except KeyError:
            l = d[k] = []
        l.append(v)
    return d


#


@ta.overload
def multi_map_by(
        fn: ta.Callable[[V], K],
        vs: ta.Iterable[V],
        *,
        identity: ta.Literal[False] = False,
) -> dict[K, list[V]]:  # noqa
    ...


@ta.overload
def multi_map_by(
        fn: ta.Callable[[V], K],
        vs: ta.Iterable[V],
        *,
        identity: bool = False,
) -> ta.MutableMapping[K, list[V]]:  # noqa
    ...


def multi_map_by(
        fn,
        vs,
        *,
        identity=False,
):
    return multi_map(((fn(v), v) for v in vs), identity=identity)
