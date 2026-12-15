import collections.abc
import typing as ta


K = ta.TypeVar('K')
V = ta.TypeVar('V')


##


@ta.overload
def yield_dict_init(**kwargs: V) -> ta.Iterator[tuple[str, V]]: ...


@ta.overload
def yield_dict_init(dct: ta.Mapping[K, V]) -> ta.Iterator[tuple[K, V]]: ...


@ta.overload
def yield_dict_init(items: ta.Iterable[tuple[K, V]]) -> ta.Iterator[tuple[K, V]]: ...


@ta.overload
def yield_dict_init(*args: ta.Any, **kwargs: ta.Any) -> ta.Iterator[tuple[ta.Any, ta.Any]]: ...


def yield_dict_init(*args, **kwargs):
    if len(args) > 1:
        raise TypeError

    if args:
        [src] = args

        # Prefer .items() as it's potentially faster.
        if isinstance(src, collections.abc.Mapping):
            # Not yield-from, explicitly enforce 2ple-ness
            for k, v in src.items():
                yield (k, v)

        # Support keys() duck-typed dict init behavior:
        #  https://docs.python.org/3/library/stdtypes.html#dict
        #  https://github.com/python/cpython/blob/95d9dea1c4ed1b1de80074b74301cee0b38d5541/Objects/dictobject.c#L2671
        elif hasattr(src, 'keys'):
            # https://github.com/python/cpython/blob/95d9dea1c4ed1b1de80074b74301cee0b38d5541/Objects/dictobject.c#L2927
            for k in src.keys():  # noqa
                yield (k, src[k])

        else:
            for k, v in src:
                yield (k, v)

    yield from kwargs.items()
