# ruff: noqa: I001 UP006 UP007 UP045
import dataclasses as dc
import functools
import typing as ta

from dataclasses import (  # type: ignore[attr-defined]  # noqa
    FrozenInstanceError,
    _HAS_DEFAULT_FACTORY_CLASS,  # noqa
    _HAS_DEFAULT_FACTORY,  # noqa

    _MISSING_TYPE,
    MISSING,

    _KW_ONLY_TYPE,  # noqa
    KW_ONLY,

    _EMPTY_METADATA,  # noqa

    _FIELD_BASE,  # noqa
    _FIELD,  # noqa
    _FIELD_CLASSVAR,  # noqa
    _FIELD_INITVAR,  # noqa

    _FIELDS,  # noqa
    _PARAMS,  # noqa
    _POST_INIT_NAME,  # noqa

    _ATOMIC_TYPES,  # noqa

    _ANY_MARKER,  # noqa

    InitVar,
    Field,
    _DataclassParams,  # noqa

    fields,
    is_dataclass,
    asdict,
    astuple,

    replace,

    field,
    dataclass,
    make_dataclass,
)


T = ta.TypeVar('T')


##


def _dataclass(
        cls=None,
        /,
        *,
        init=True,
        repr=True,  # noqa
        eq=True,
        order=False,
        unsafe_hash=False,
        frozen=False,
        match_args=True,
        kw_only=False,
        slots=False,
        weakref_slot=False,
):
    return dc.dataclass(
        cls,
        init=init,
        repr=repr,
        eq=eq,
        order=order,
        unsafe_hash=unsafe_hash,
        frozen=frozen,
        match_args=match_args,
        kw_only=kw_only,
        slots=slots,
        weakref_slot=weakref_slot,
    )


def _make_dataclass(
        cls_name,
        fields,
        *,
        bases=(),
        namespace=None,
        init=True,
        repr=True,  # noqa
        eq=True,
        order=False,
        unsafe_hash=False,
        frozen=False,
        match_args=True,
        kw_only=False,
        slots=False,
        weakref_slot=False,
        module=None,
        decorator=dataclass,
):
    return dc.make_dataclass(
        cls_name,
        fields,
        bases=bases,
        namespace=namespace,
        init=init,
        repr=repr,
        eq=eq,
        order=order,
        unsafe_hash=unsafe_hash,
        frozen=frozen,
        match_args=match_args,
        kw_only=kw_only,
        slots=slots,
        weakref_slot=weakref_slot,
        module=module,
        decorator=decorator,
    )


globals()['dataclass'] = _dataclass
globals()['make_dataclass'] = _make_dataclass


##


def shallow_astuple(o: ta.Any) -> ta.Tuple[ta.Any, ...]:
    return tuple(getattr(o, f.name) for f in fields(o))


def shallow_asdict(o: ta.Any) -> ta.Dict[str, ta.Any]:
    return {f.name: getattr(o, f.name) for f in fields(o)}


##


def is_immediate_dataclass(cls: type) -> bool:
    if not isinstance(cls, type):
        raise TypeError(cls)
    return _FIELDS in cls.__dict__


##


def _install_dataclass_fn(cls: type, fn: ta.Any, fn_name: ta.Optional[str] = None) -> None:
    if fn_name is None:
        fn_name = str(fn.__name__)
    setattr(cls, fn_name, fn)
    fn.__qualname__ = f'{cls.__qualname__}.{fn_name}'


##


def install_cache_hash(
        *,
        cached_hash_attr: str = '__dataclass_hash__',
) -> ta.Callable[[ta.Type[T]], ta.Type[T]]:
    def inner(cls: ta.Type[T]) -> ta.Type[T]:
        if not (isinstance(cls, type) and is_dataclass(cls)):
            raise TypeError(cls)

        # dict lookup, not attribute - an eq=True/frozen=False dataclass sets __hash__ to None in the class dict, which
        # is just as unusable here as an absent or inherited one.
        if (
                (real_hash := cls.__dict__.get('__hash__')) is None or
                real_hash is object.__hash__
        ):
            raise TypeError(cls)

        def cached_hash(self) -> int:
            try:
                return object.__getattribute__(self, cached_hash_attr)
            except AttributeError:
                object.__setattr__(self, cached_hash_attr, h := real_hash(self))
            return h

        _install_dataclass_fn(cls, cached_hash, '__hash__')

        return cls

    return inner


##


def maybe_post_init(sup: ta.Any) -> bool:
    if not isinstance(sup, super):
        raise TypeError(sup)
    try:
        fn = sup.__post_init__  # type: ignore
    except AttributeError:
        return False
    fn()
    return True


##


def dataclass_repr(
        obj: ta.Any,
        *,
        terse: bool = False,
        filter: ta.Union[  # noqa
            ta.Callable[[ta.Any, Field, ta.Any], bool],
            ta.Literal['omit_none', 'omit_falsey'],
            None,
        ] = None,
) -> str:
    if filter == 'omit_none':
        filter = lambda o, f, v: v is not None  # noqa
    elif filter == 'omit_falsey':
        filter = lambda o, f, v: bool(v)  # noqa

    lst: ta.List[str] = [
        f'{obj.__class__.__qualname__}(',
    ]

    i = 0
    for f in fields(obj):
        if not f.repr:
            continue

        v = getattr(obj, f.name)

        if filter is not None and not filter(obj, f, v):
            continue

        if i:
            lst.append(', ')
        i += 1

        if not terse:
            lst.append(f.name)
            lst.append('=')

        lst.append(repr(v))

    lst.append(')')

    return ''.join(lst)


def dataclass_repr_omit_none(obj: ta.Any) -> str:
    return dataclass_repr(obj, filter='omit_none')


def dataclass_repr_omit_falsey(obj: ta.Any) -> str:
    return dataclass_repr(obj, filter='omit_falsey')


def install_repr(
        *,
        terse: bool = False,
        filter: ta.Union[  # noqa
            ta.Callable[[ta.Any, Field, ta.Any], bool],
            ta.Literal['omit_none', 'omit_falsey'],
            None,
        ] = None,
) -> ta.Callable[[ta.Type[T]], ta.Type[T]]:
    def inner(cls: ta.Type[T]) -> ta.Type[T]:
        if not (isinstance(cls, type) and is_dataclass(cls)):
            raise TypeError(cls)

        def repr_impl(self) -> str:
            return dataclass_repr(
                self,
                terse=terse,
                filter=filter,
            )

        _install_dataclass_fn(cls, repr_impl, '__repr__')

        return cls

    return inner


##


def dataclass_descriptor_method(*bind_attrs: str, bind_owner: bool = False) -> ta.Callable:
    if not bind_attrs:
        def __get__(self, instance, owner=None):  # noqa
            return self

    elif bind_owner:
        def __get__(self, instance, owner=None):  # noqa
            # Guaranteed to return a new instance even with no attrs
            return replace(self, **{
                a: v.__get__(instance, owner) if (v := getattr(self, a)) is not None else None
                for a in bind_attrs
            })

    else:
        def __get__(self, instance, owner=None):  # noqa
            if instance is None:
                return self

            # Guaranteed to return a new instance even with no attrs
            return replace(self, **{
                a: v.__get__(instance, owner) if (v := getattr(self, a)) is not None else None
                for a in bind_attrs
            })

    return __get__


##


def install_kw_only_init() -> ta.Callable[[ta.Type[T]], ta.Type[T]]:
    def inner(cls: ta.Type[T]) -> ta.Type[T]:
        if not (isinstance(cls, type) and is_dataclass(cls)):
            raise TypeError(cls)

        real_init = cls.__init__

        # The real __init__'s params are the init=True fields plus InitVar pseudo-fields (which dc.fields omits), in
        # field order - init=False fields must be excluded or the generated call will not match its signature.
        flds = [
            f
            for f in getattr(cls, _FIELDS).values()
            if f._field_type is _FIELD_INITVAR or (f._field_type is _FIELD and f.init)  # noqa
        ]

        if any(f.name == 'self' for f in flds):
            self_name = '__dataclass_self__'
        else:
            self_name = 'self'

        # default_factory fields cannot have their default baked into the signature - a MISSING sentinel default is
        # filtered out of the forwarded kwargs so the real init invokes the factory per-call.
        src = '\n'.join([
            'def __init__(',
            f'    {self_name},',
            '    *,',
            *[
                ''.join([
                    f'    {f.name}: __dataclass_type_{f.name}__',
                    (
                        f' = __dataclass_default_{f.name}__' if f.default is not MISSING else
                        ' = __dataclass_MISSING__' if f.default_factory is not MISSING else  # noqa
                        ''
                    ),
                    ',',
                ])
                for f in flds
            ],
            ') -> __dataclass_None__:',
            '    __dataclass_real_init__(',
            f'        {self_name},',
            *[
                f'        {f.name}={f.name},'
                for f in flds
                if f.default_factory is MISSING  # noqa
            ],
            '        **{',
            '            k: v',
            '            for k, v in [',
            *[
                f'                ({f.name!r}, {f.name}),'
                for f in flds
                if f.default_factory is not MISSING  # noqa
            ],
            '            ]',
            '            if v is not __dataclass_MISSING__',
            '        },',
            '    )',
        ])

        ns: dict = {
            '__dataclass_None__': None,
            '__dataclass_MISSING__': MISSING,
            '__dataclass_real_init__': real_init,
            **{
                f'__dataclass_type_{f.name}__': f.type
                for f in flds
            },
            **{
                f'__dataclass_default_{f.name}__': f.default
                for f in flds
                if f.default is not MISSING
            },
        }

        exec(src, ns)

        kw_only_init = ns['__init__']

        functools.update_wrapper(kw_only_init, real_init)

        _install_dataclass_fn(cls, kw_only_init, '__init__')

        return cls

    return inner


##


@dataclass()
class DataclassFieldRequiredError(Exception):
    name: str


def dataclass_field_required(name: str) -> ta.Callable[[], ta.Any]:
    def inner() -> ta.NoReturn:
        raise DataclassFieldRequiredError(name)
    return inner


##
# `dataclasses.fields` and `dataclasses.replace` without their per-call work (each walks and checks every Field
# object, in Python): the field names of a class are worked out once.


class _FieldNames(ta.NamedTuple):
    init: tuple[str, ...]  # the fields `__init__` takes
    no_init: frozenset[str]  # the fields it does not (init=False)
    all: tuple[str, ...]  # both, in order


_FIELD_NAMES: dict[type, _FieldNames] = {}


def _fields_of(cls: type) -> _FieldNames:
    try:
        return _FIELD_NAMES[cls]
    except KeyError:
        pass
    init: list[str] = []
    no_init: list[str] = []
    names: list[str] = []
    for f in cls.__dataclass_fields__.values():  # type: ignore[attr-defined]
        kind = f._field_type  # noqa: SLF001
        if kind is _FIELD_CLASSVAR:
            continue
        if kind is _FIELD_INITVAR:
            raise TypeError(f'{cls.__qualname__} has an InitVar: not a record `replace` can copy')
        names.append(f.name)
        (init if f.init else no_init).append(f.name)
    out = _FIELD_NAMES[cls] = _FieldNames(tuple(init), frozenset(no_init), tuple(names))
    return out


def field_names(cls: type) -> tuple[str, ...]:
    """The names of a dataclass's fields, in order (`dataclasses.fields`, less the Field objects)."""

    return _fields_of(cls).all


def _replace(obj: T, /, **changes: ta.Any) -> T:
    """`dataclasses.replace`: a new object of the same class, the named fields changed."""

    cls = type(obj)
    fields = _fields_of(cls)
    if fields.no_init:
        for name in changes:
            if name in fields.no_init:
                raise TypeError(f'field {name} is declared with init=False, it cannot be specified with replace()')
    for name in fields.init:
        if name not in changes:
            changes[name] = getattr(obj, name)
    return cls(**changes)


def replace_(obj: T, /, **changes: ta.Any) -> T:
    """Just `replace` but bypassing static checks for `obj` being a dataclass."""

    return _replace(obj, **changes)


globals()['replace'] = _replace
