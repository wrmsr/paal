import collections.abc as cabc
import typing as ta
lazy import contextlib
lazy import re

from .. import dataclasses as dc
from ..cached import locked_cached_nullary
from .symbols import VarianceKind


type _KnownBaseArg = int | str
type _KnownBaseSpec = tuple[str, tuple[_KnownBaseArg, ...]]


##


@dc.dataclass(frozen=True, slots=True)
class _Known:
    type: object
    fullname: str

    _: dc.KW_ONLY

    arity: int | None = None
    variances: tuple[VarianceKind, ...] | None = None

    specs: tuple[_KnownBaseSpec, ...] | None = None

    mro_tail: tuple[str, ...] | None = None


@dc.dataclass(frozen=True, slots=True)
class _KnownRegistry:
    knowns: tuple[_Known, ...] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    by_type: ta.Mapping[object, _Known] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    by_fullname: ta.Mapping[str, _Known] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    fullnames_by_type: ta.Mapping[object, str] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    types_by_fullname: ta.Mapping[str, object] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)


##


def _build_knowns() -> tuple[_Known, ...]:
    return (
        # builtins

        _Known(
            object,
            'builtins.object',
        ),

        _Known(
            type,
            'builtins.type',
            arity=1,
            variances=(VarianceKind.CO,),
            mro_tail=('builtins.object',),
        ),

        _Known(
            type(None),
            'builtins.None',
            mro_tail=('builtins.object',),
        ),

        _Known(
            bool,
            'builtins.bool',
            mro_tail=(
                'builtins.int',
                'builtins.object',
            ),
        ),

        _Known(
            int,
            'builtins.int',
            mro_tail=('builtins.object',),
        ),

        _Known(
            float,
            'builtins.float',
            mro_tail=('builtins.object',),
        ),

        _Known(
            complex,
            'builtins.complex',
            mro_tail=('builtins.object',),
        ),

        _Known(
            str,
            'builtins.str',
            specs=(
                ('collections.abc.Sequence', ('builtins.str',)),
            ),
            mro_tail=(
                'collections.abc.Sequence',
                'collections.abc.Iterable',
                'builtins.object',
            ),
        ),

        _Known(
            bytes,
            'builtins.bytes',
            specs=(
                ('collections.abc.Sequence', ('builtins.int',)),
            ),
            mro_tail=(
                'collections.abc.Sequence',
                'collections.abc.Iterable',
                'builtins.object',
            ),
        ),

        _Known(
            bytearray,
            'builtins.bytearray',
            specs=(
                ('collections.abc.MutableSequence', ('builtins.int',)),
            ),
            mro_tail=(
                'collections.abc.MutableSequence',
                'collections.abc.Sequence',
                'collections.abc.Iterable',
                'builtins.object',
            ),
        ),

        _Known(
            list,
            'builtins.list',
            arity=1,
            specs=(
                ('collections.abc.MutableSequence', (0,)),
            ),
            mro_tail=(
                'collections.abc.MutableSequence',
                'collections.abc.Sequence',
                'collections.abc.Iterable',
                'builtins.object',
            ),
        ),

        _Known(
            dict,
            'builtins.dict',
            arity=2,
            specs=(
                ('collections.abc.MutableMapping', (0, 1)),
            ),
            mro_tail=(
                'collections.abc.MutableMapping',
                'collections.abc.Mapping',
                'collections.abc.Iterable',
                'builtins.object',
            ),
        ),

        _Known(
            tuple,
            'builtins.tuple',
            arity=1,
            variances=(VarianceKind.CO,),
            specs=(
                ('collections.abc.Sequence', (0,)),
            ),
            mro_tail=(
                'collections.abc.Sequence',
                'collections.abc.Iterable',
                'builtins.object',
            ),
        ),

        _Known(
            set,
            'builtins.set',
            arity=1,
            specs=(
                ('collections.abc.MutableSet', (0,)),
            ),
            mro_tail=(
                'collections.abc.MutableSet',
                'collections.abc.Set',
                'collections.abc.Iterable',
                'builtins.object',
            ),
        ),

        _Known(
            frozenset,
            'builtins.frozenset',
            arity=1,
            variances=(VarianceKind.CO,),
            specs=(
                ('collections.abc.Set', (0,)),
            ),
            mro_tail=(
                'collections.abc.Set',
                'collections.abc.Iterable',
                'builtins.object',
            ),
        ),

        _Known(
            frozendict,
            'builtins.frozendict',
            arity=2,
            specs=(
                ('collections.abc.Mapping', (0, 1)),
            ),
            mro_tail=(
                'collections.abc.Mapping',
                'collections.abc.Iterable',
                'builtins.object',
            ),
        ),

        # collections.abc

        _Known(
            cabc.Iterable,
            'collections.abc.Iterable',
            arity=1,
            variances=(VarianceKind.CO,),
            mro_tail=('builtins.object',),
        ),

        _Known(
            cabc.Iterator,
            'collections.abc.Iterator',
            arity=1,
            variances=(VarianceKind.CO,),
            mro_tail=('builtins.object',),
        ),

        _Known(
            cabc.AsyncIterable,
            'collections.abc.AsyncIterable',
            arity=1,
            variances=(VarianceKind.CO,),
            mro_tail=('builtins.object',),
        ),

        _Known(
            cabc.AsyncIterator,
            'collections.abc.AsyncIterator',
            arity=1,
            variances=(VarianceKind.CO,),
            mro_tail=('builtins.object',),
        ),

        _Known(
            cabc.Sequence,
            'collections.abc.Sequence',
            arity=1,
            variances=(VarianceKind.CO,),
            specs=(
                ('collections.abc.Iterable', (0,)),
            ),
            mro_tail=(
                'collections.abc.Iterable',
                'builtins.object',
            ),
        ),

        _Known(
            cabc.MutableSequence,
            'collections.abc.MutableSequence',
            arity=1,
            specs=(
                ('collections.abc.Sequence', (0,)),
            ),
            mro_tail=(
                'collections.abc.Sequence',
                'collections.abc.Iterable',
                'builtins.object',
            ),
        ),

        _Known(
            cabc.Mapping,
            'collections.abc.Mapping',
            arity=2,
            variances=(VarianceKind.CO, VarianceKind.CO),
            specs=(
                ('collections.abc.Iterable', (0,)),
            ),
            mro_tail=(
                'collections.abc.Iterable',
                'builtins.object',
            ),
        ),

        _Known(
            cabc.MutableMapping,
            'collections.abc.MutableMapping',
            arity=2,
            specs=(
                ('collections.abc.Mapping', (0, 1)),
            ),
            mro_tail=(
                'collections.abc.Mapping',
                'collections.abc.Iterable',
                'builtins.object',
            ),
        ),

        _Known(
            cabc.Set,
            'collections.abc.Set',
            arity=1,
            variances=(VarianceKind.CO,),
            specs=(
                ('collections.abc.Iterable', (0,)),
            ),
            mro_tail=(
                'collections.abc.Iterable',
                'builtins.object',
            ),
        ),

        _Known(
            cabc.MutableSet,
            'collections.abc.MutableSet',
            arity=1,
            specs=(
                ('collections.abc.Set', (0,)),
            ),
            mro_tail=(
                'collections.abc.Set',
                'collections.abc.Iterable',
                'builtins.object',
            ),
        ),

        _Known(
            cabc.Callable,
            'collections.abc.Callable',
            arity=1,
            variances=(VarianceKind.CO,),
            mro_tail=('builtins.object',),
        ),

        _Known(
            cabc.Awaitable,
            'collections.abc.Awaitable',
            arity=1,
            variances=(VarianceKind.CO,),
            mro_tail=('builtins.object',),
        ),

        # contextlib

        _Known(
            contextlib.AbstractContextManager,
            'contextlib.AbstractContextManager',
            arity=2,
            variances=(VarianceKind.CO, VarianceKind.CO),
            mro_tail=('builtins.object',),
        ),

        _Known(
            contextlib.AbstractAsyncContextManager,
            'contextlib.AbstractAsyncContextManager',
            arity=2,
            variances=(VarianceKind.CO, VarianceKind.CO),
            mro_tail=('builtins.object',),
        ),

        # re

        _Known(
            re.Match,
            're.Match',
            arity=1,
            mro_tail=('builtins.object',),
        ),

        _Known(
            re.Pattern,
            're.Pattern',
            arity=1,
            mro_tail=('builtins.object',),
        ),

        # typing

        _Known(
            ta.Generic,
            'typing.Generic',
        ),
    )


@locked_cached_nullary
def get_known_registry() -> _KnownRegistry:
    knowns = _build_knowns()
    by_type: dict[object, _Known] = {}
    by_fullname: dict[str, _Known] = {}
    for k in knowns:
        if k.type in by_type:
            raise RuntimeError(f'Type already in use: {k.type!r}')
        if k.fullname in by_fullname:
            raise RuntimeError(f'Fullname already in use: {k.fullname!r}')
        by_type[k.type] = k
        by_fullname[k.fullname] = k
    return _KnownRegistry(
        knowns=knowns,
        by_type=by_type,
        by_fullname=by_fullname,
        fullnames_by_type={k.type: k.fullname for k in knowns},
        types_by_fullname={k.fullname: k.type for k in knowns},
    )
