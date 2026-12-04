import abc
import builtins
import contextlib
import contextvars
import functools
import inspect
import types
import typing as ta

from . import dataclasses as dc
from .abstract import Abstract
from .check import check
from .injectinspect import injection_inspect
from .maybes import Maybe
from .reflect import get_optional_alias_arg
from .reflect import is_new_type
from .reflect import is_optional_alias


T = ta.TypeVar('T')
U = ta.TypeVar('U')


type KeyCls = type | ta.NewType

type ProviderFn = ta.Callable[[Injector], ta.Any]
type ProviderFnMap = ta.Mapping[Key, ProviderFn]

type BindingOrBindings = Binding | Bindings


###
# types


@dc.dataclass(frozen=True, slots=True)
class Key(ta.Generic[T]):
    # Before PEP-560 typing.Generic was a metaclass with a __new__ that takes a 'cls' arg, so instantiating a dataclass
    # with kwargs (such as through dc.replace) causes `TypeError: __new__() got multiple values for argument 'cls'`.
    # See:
    #  - https://github.com/python/cpython/commit/d911e40e788fb679723d78b6ea11cabf46caed5a
    #  - https://gist.github.com/wrmsr/4468b86efe9f373b6b114bfe85b98fd3
    cls_: KeyCls

    tag: ta.Any = None
    array: bool = False


def is_valid_key_cls(cls: ta.Any) -> bool:
    return isinstance(cls, type) or is_new_type(cls)


def check_valid_key_cls(cls: T) -> T:
    if not is_valid_key_cls(cls):
        raise TypeError(cls)
    return cls


##


class Provider(Abstract):
    __slots__ = ()

    @abc.abstractmethod
    def provider_fn(self) -> ProviderFn:
        raise NotImplementedError


##


@dc.dataclass(frozen=True, slots=True)
class Binding:
    key: Key
    provider: Provider

    def __post_init__(self) -> None:
        check.isinstance(self.key, Key)
        check.isinstance(self.provider, Provider)


class Bindings(Abstract):
    __slots__ = ()

    @abc.abstractmethod
    def bindings(self) -> ta.Iterator[Binding]:
        raise NotImplementedError

##


class Injector(Abstract):
    @abc.abstractmethod
    def try_provide(self, key: ta.Any) -> Maybe[ta.Any]:
        raise NotImplementedError

    @abc.abstractmethod
    def provide(self, key: ta.Any) -> ta.Any:
        raise NotImplementedError

    @abc.abstractmethod
    def provide_kwargs(
            self,
            obj: ta.Any,
            *,
            skip_args: int = 0,
            skip_kwargs: ta.Iterable[ta.Any] | None = None,
    ) -> ta.Mapping[str, ta.Any]:
        raise NotImplementedError

    @abc.abstractmethod
    def inject(
            self,
            obj: ta.Any,
            *,
            args: ta.Sequence[ta.Any] | None = None,
            kwargs: ta.Mapping[str, ta.Any] | None = None,
    ) -> ta.Any:
        raise NotImplementedError

    def __getitem__(
            self,
            target: Key[T] | type[T],
    ) -> T:
        return self.provide(target)


###
# exceptions


class Error(Exception):
    pass


@dc.dataclass(slots=True)
class KeyError(Error):  # noqa
    key: Key

    source: ta.Any = None
    name: str | None = None


class UnboundKeyError(KeyError):
    pass


class DuplicateKeyError(KeyError):
    pass


class CyclicDependencyKeyError(KeyError):
    pass


###
# keys


def as_key(o: ta.Any) -> Key:
    if o is inspect.Parameter.empty:
        raise TypeError(o)
    if isinstance(o, Key):
        return o
    if is_valid_key_cls(o):
        return Key(o)
    raise TypeError(o)


def array(o: ta.Any) -> Key:
    return dc.replace(as_key(o), array=True)


def tag(o: ta.Any, t: ta.Any) -> Key:
    return dc.replace(as_key(o), tag=t)


###
# providers


@dc.dataclass(frozen=True, slots=True)
class FnProvider(Provider):
    fn: ta.Any

    def __post_init__(self) -> None:
        check.not_isinstance(self.fn, type)

    def provider_fn(self) -> ProviderFn:
        def pfn(i: Injector) -> ta.Any:
            return i.inject(self.fn)

        return pfn


@dc.dataclass(frozen=True, slots=True)
class CtorProvider(Provider):
    cls_: type

    def __post_init__(self) -> None:
        check.isinstance(self.cls_, type)

    def provider_fn(self) -> ProviderFn:
        def pfn(i: Injector) -> ta.Any:
            return i.inject(self.cls_)

        return pfn


@dc.dataclass(frozen=True, slots=True)
class ConstProvider(Provider):
    v: ta.Any

    def provider_fn(self) -> ProviderFn:
        return lambda _: self.v


@dc.dataclass(frozen=True, slots=True)
class SingletonProvider(Provider):
    p: Provider

    def __post_init__(self) -> None:
        check.isinstance(self.p, Provider)

    def provider_fn(self) -> ProviderFn:
        v = not_set = object()

        def pfn(i: Injector) -> ta.Any:
            nonlocal v
            if v is not_set:
                v = ufn(i)
            return v

        ufn = self.p.provider_fn()
        return pfn


@dc.dataclass(frozen=True, slots=True)
class LinkProvider(Provider):
    k: Key

    def __post_init__(self) -> None:
        check.isinstance(self.k, Key)

    def provider_fn(self) -> ProviderFn:
        def pfn(i: Injector) -> ta.Any:
            return i.provide(self.k)

        return pfn


@dc.dataclass(frozen=True, slots=True)
class ArrayProvider(Provider):
    ps: ta.Sequence[Provider]

    def provider_fn(self) -> ProviderFn:
        ps = [p.provider_fn() for p in self.ps]

        def pfn(i: Injector) -> ta.Any:
            rv = []
            for ep in ps:
                o = ep(i)
                rv.append(o)
            return rv

        return pfn


###
# bindings


@dc.dataclass(frozen=True, slots=True)
class _Bindings(Bindings):
    bs: ta.Sequence[Binding] | None = None
    ps: ta.Sequence[Bindings] | None = None

    def bindings(self) -> ta.Iterator[Binding]:
        if self.bs is not None:
            yield from self.bs
        if self.ps is not None:
            for p in self.ps:
                yield from p.bindings()


def as_bindings(*args: BindingOrBindings) -> Bindings:
    bs: list[Binding] = []
    ps: list[Bindings] = []

    for a in args:
        if isinstance(a, Bindings):
            ps.append(a)
        elif isinstance(a, Binding):
            bs.append(a)
        else:
            raise TypeError(a)

    return _Bindings(
        bs or None,
        ps or None,
    )


##


def build_provider_map(bs: Bindings) -> ta.Mapping[Key, Provider]:
    pm: dict[Key, Provider] = {}
    am: dict[Key, list[Provider]] = {}

    for b in bs.bindings():
        if b.key.array:
            al = am.setdefault(b.key, [])
            if isinstance(b.provider, ArrayProvider):
                al.extend(b.provider.ps)
            else:
                al.append(b.provider)
        else:
            if b.key in pm:
                raise builtins.KeyError(b.key)
            pm[b.key] = b.provider

    if am:
        for k, aps in am.items():
            pm[k] = ArrayProvider(aps)

    return pm


###
# overrides


@dc.dataclass(frozen=True, slots=True)
class OverridesBindings(Bindings):
    p: Bindings
    m: ta.Mapping[Key, Binding]

    def bindings(self) -> ta.Iterator[Binding]:
        seen: set[Key] = set()
        for b in self.p.bindings():
            if (o := self.m.get(b.key)) is not None:
                # All of an overridden key's base bindings are replaced by the override exactly once - yielding it once
                # per matching base binding would duplicate array contributions.
                if b.key not in seen:
                    seen.add(b.key)
                    yield o
            else:
                yield b


def override(p: Bindings, *args: BindingOrBindings) -> Bindings:
    m: dict[Key, Binding] = {}

    for b in as_bindings(*args).bindings():
        if b.key in m:
            raise DuplicateKeyError(b.key)
        m[b.key] = b

    return OverridesBindings(p, m)


###
# scopes


class Scope(Abstract):
    def __init__(
            self,
            *,
            _i: Injector,
    ) -> None:
        super().__init__()

        self._i = _i

        all_seeds: ta.Iterable[_ScopeSeed] = self._i.provide(Key(_ScopeSeed, array=True))
        self._sks = {s.k for s in all_seeds if s.sc is type(self)}

    #

    @dc.dataclass(frozen=True, slots=True)
    class State:
        seeds: dict[Key, ta.Any]
        provisions: dict[Key, ta.Any] = dc.field(default_factory=dict)

    def new_state(self, vs: ta.Mapping[Key, ta.Any]) -> State:
        vs = dict(vs)
        check.equal(set(vs.keys()), self._sks)
        return Scope.State(vs)

    #

    @abc.abstractmethod
    def state(self) -> State:
        raise NotImplementedError

    @abc.abstractmethod
    def enter(self, vs: ta.Mapping[Key, ta.Any]) -> ta.ContextManager[None]:
        raise NotImplementedError


class ExclusiveScope(Scope, Abstract):
    _st: Scope.State | None = None

    def state(self) -> Scope.State:
        return check.not_none(self._st)

    @contextlib.contextmanager
    def enter(self, vs: ta.Mapping[Key, ta.Any]) -> ta.Iterator[None]:
        check.none(self._st)
        self._st = self.new_state(vs)
        try:
            yield
        finally:
            self._st = None


class ContextvarScope(Scope, Abstract):
    _cv: contextvars.ContextVar

    def __init_subclass__(cls, **kwargs: ta.Any) -> None:
        super().__init_subclass__(**kwargs)

        check.not_in(Abstract, cls.__bases__)
        check.not_in(abc.ABC, cls.__bases__)
        check.state(not hasattr(cls, '_cv'))
        cls._cv = contextvars.ContextVar(f'{cls.__name__}_cv')

    def state(self) -> Scope.State:
        return self._cv.get()

    @contextlib.contextmanager
    def enter(self, vs: ta.Mapping[Key, ta.Any]) -> ta.Iterator[None]:
        try:
            self._cv.get()
        except LookupError:
            pass
        else:
            raise RuntimeError(f'Scope already entered: {self}')
        st = self.new_state(vs)
        tok = self._cv.set(st)
        try:
            yield
        finally:
            self._cv.reset(tok)


#


@dc.dataclass(frozen=True, slots=True)
class ScopedProvider(Provider):
    p: Provider
    k: Key
    sc: type[Scope]

    def __post_init__(self) -> None:
        check.isinstance(self.p, Provider)
        check.isinstance(self.k, Key)
        check.issubclass(self.sc, Scope)

    def provider_fn(self) -> ProviderFn:
        def pfn(i: Injector) -> ta.Any:
            st = i[self.sc].state()
            try:
                return st.provisions[self.k]
            except builtins.KeyError:
                pass
            v = ufn(i)
            st.provisions[self.k] = v
            return v

        ufn = self.p.provider_fn()
        return pfn


@dc.dataclass(frozen=True, slots=True)
class _ScopeSeedProvider(Provider):
    k: Key
    sc: type[Scope]

    def __post_init__(self) -> None:
        check.isinstance(self.k, Key)
        check.issubclass(self.sc, Scope)

    def provider_fn(self) -> ProviderFn:
        def pfn(i: Injector) -> ta.Any:
            st = i[self.sc].state()
            return st.seeds[self.k]
        return pfn


def bind_scope(sc: type[Scope]) -> BindingOrBindings:
    return Binder.bind(sc, singleton=True)


#


@dc.dataclass(frozen=True, slots=True)
class _ScopeSeed:
    sc: type[Scope]
    k: Key

    def __post_init__(self) -> None:
        check.issubclass(self.sc, Scope)
        check.isinstance(self.k, Key)


def bind_scope_seed(k: ta.Any, sc: type[Scope]) -> BindingOrBindings:
    kk = as_key(k)
    return as_bindings(
        Binding(kk, _ScopeSeedProvider(kk, sc)),
        Binder.bind(_ScopeSeed(sc, kk), array=True),
    )


###
# inspection


class Kwarg(ta.NamedTuple):
    name: str
    key: Key
    has_default: bool


class KwargsTarget(ta.NamedTuple):
    obj: ta.Any
    kwargs: ta.Sequence[Kwarg]


def build_kwargs_target(
        obj: ta.Any,
        *,
        skip_args: int = 0,
        skip_kwargs: ta.Iterable[str] | None = None,
        raw_optional: bool = False,
) -> KwargsTarget:
    insp = injection_inspect(obj)

    params = list(insp.signature.parameters.values())

    skip_names: set[str] = set()
    if skip_kwargs is not None:
        skip_names.update(check.not_isinstance(skip_kwargs, str))

    seen: set[Key] = set()
    kws: list[Kwarg] = []
    for p in params[insp.args_offset + skip_args:]:
        if p.name in skip_names:
            continue

        if p.annotation is inspect.Signature.empty:
            if p.default is not inspect.Parameter.empty:
                raise builtins.KeyError(f'{obj}, {p.name}')
            continue

        if p.kind not in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY):
            raise TypeError(insp)

        # 3.8 inspect.signature doesn't eval_str but typing.get_type_hints does, so prefer that.
        ann = insp.type_hints.get(p.name, p.annotation)

        if (
                not raw_optional and
                is_optional_alias(ann)
        ):
            ann = get_optional_alias_arg(ann)

        k = as_key(ann)

        if k in seen:
            raise DuplicateKeyError(k)
        seen.add(k)

        kws.append(Kwarg(
            p.name,
            k,
            p.default is not inspect.Parameter.empty,
        ))

    return KwargsTarget(
        obj,
        kws,
    )


###
# injector


_INJECTOR_INJECTOR_KEY: Key[Injector] = Key(Injector)


@dc.dataclass(frozen=True, slots=True)
class _Eager:
    key: Key


_INJECTOR_EAGER_ARRAY_KEY: Key[_Eager] = Key(_Eager, array=True)


class _Injector(Injector):
    _DEFAULT_BINDINGS: ta.ClassVar[list[Binding]] = [
        # Scopes with no bound seeds must still be constructible - Scope.__init__ unconditionally provides the
        # seed array key. Array bindings merge, so bound seeds simply extend this empty default.
        Binding(Key(_ScopeSeed, array=True), ArrayProvider([])),
    ]

    def __init__(self, bs: Bindings, p: Injector | None = None) -> None:
        super().__init__()

        self._bs = check.isinstance(bs, Bindings)
        self._p: Injector | None = check.isinstance(p, (Injector, type(None)))

        self._pfm = {
            k: v.provider_fn()
            for k, v in build_provider_map(as_bindings(
                *self._DEFAULT_BINDINGS,
                bs,
            )).items()
        }

        if _INJECTOR_INJECTOR_KEY in self._pfm:
            raise DuplicateKeyError(_INJECTOR_INJECTOR_KEY)

        self.__cur_req: _Injector._Request | None = None

        if _INJECTOR_EAGER_ARRAY_KEY in self._pfm:
            for e in self.provide(_INJECTOR_EAGER_ARRAY_KEY):
                self.provide(e.key)

    class _Request:
        def __init__(self, injector: _Injector) -> None:
            super().__init__()

            self._injector = injector
            self._provisions: dict[Key, Maybe] = {}
            self._seen_keys: set[Key] = set()

        def handle_key(self, key: Key) -> Maybe[Maybe]:
            try:
                return Maybe.just(self._provisions[key])
            except builtins.KeyError:
                pass
            if key in self._seen_keys:
                raise CyclicDependencyKeyError(key)
            self._seen_keys.add(key)
            return Maybe.nothing()

        def handle_provision(self, key: Key, mv: Maybe) -> Maybe:
            check.in_(key, self._seen_keys)
            check.not_in(key, self._provisions)
            self._provisions[key] = mv
            return mv

    @contextlib.contextmanager
    def _current_request(self) -> ta.Generator[_Request]:
        if (cr := self.__cur_req) is not None:
            yield cr
            return

        cr = self._Request(self)
        try:
            self.__cur_req = cr
            yield cr
        finally:
            self.__cur_req = None

    def try_provide(self, key: ta.Any) -> Maybe[ta.Any]:
        key = as_key(key)

        cr: _Injector._Request
        with self._current_request() as cr:
            if (rv := cr.handle_key(key)).present:
                return rv.must()

            if key == _INJECTOR_INJECTOR_KEY:
                return cr.handle_provision(key, Maybe.just(self))

            fn = self._pfm.get(key)
            if fn is not None:
                return cr.handle_provision(key, Maybe.just(fn(self)))

            if self._p is not None:
                pv = self._p.try_provide(key)
                if pv.present:
                    return cr.handle_provision(key, pv)

            return cr.handle_provision(key, Maybe.nothing())

    def provide(self, key: ta.Any) -> ta.Any:
        v = self.try_provide(key)
        if v.present:
            return v.must()
        raise UnboundKeyError(key)

    def provide_kwargs(
            self,
            obj: ta.Any,
            *,
            skip_args: int = 0,
            skip_kwargs: ta.Iterable[ta.Any] | None = None,
    ) -> ta.Mapping[str, ta.Any]:
        kt = build_kwargs_target(
            obj,
            skip_args=skip_args,
            skip_kwargs=skip_kwargs,
        )

        ret: dict[str, ta.Any] = {}
        for kw in kt.kwargs:
            if kw.has_default:
                if not (mv := self.try_provide(kw.key)).present:
                    continue
                v = mv.must()
            else:
                v = self.provide(kw.key)
            ret[kw.name] = v
        return ret

    def inject(
            self,
            obj: ta.Any,
            *,
            args: ta.Sequence[ta.Any] | None = None,
            kwargs: ta.Mapping[str, ta.Any] | None = None,
    ) -> ta.Any:
        provided = self.provide_kwargs(
            obj,
            skip_args=len(args) if args is not None else 0,
            skip_kwargs=kwargs if kwargs is not None else None,
        )

        return obj(
            *(args if args is not None else ()),
            **(kwargs if kwargs is not None else {}),
            **provided,
        )


###
# binder


class Binder:
    def __new__(cls, *args, **kwargs):  # noqa
        raise TypeError

    _FN_TYPES: ta.ClassVar[tuple[type, ...]] = (
        types.FunctionType,
        types.MethodType,

        classmethod,
        staticmethod,

        functools.partial,
        functools.partialmethod,
    )

    @classmethod
    def _is_fn(cls, obj: ta.Any) -> bool:
        return isinstance(obj, cls._FN_TYPES)

    @classmethod
    def bind_as_fn(cls, icls: type[T]) -> type[T]:
        check.isinstance(icls, type)
        if icls not in cls._FN_TYPES:
            cls._FN_TYPES = (*cls._FN_TYPES, icls)
        return icls

    _BANNED_BIND_TYPES: ta.ClassVar[tuple[type, ...]] = (
        Provider,
    )

    @classmethod
    def bind(
            cls,
            obj: ta.Any,
            *,
            key: ta.Any = None,
            tag: ta.Any = None,
            array: bool | None = None,  # noqa

            to_fn: ta.Any = None,
            to_ctor: ta.Any = None,
            to_const: ta.Any = None,
            to_key: ta.Any = None,

            in_: type[Scope] | None = None,
            singleton: bool = False,

            eager: bool = False,
    ) -> BindingOrBindings:
        if obj is None or obj is inspect.Parameter.empty:
            raise TypeError(obj)
        if isinstance(obj, cls._BANNED_BIND_TYPES):
            raise TypeError(obj)

        #

        if key is not None:
            key = as_key(key)

        #

        has_to = (
            to_fn is not None or
            to_ctor is not None or
            to_const is not None or
            to_key is not None
        )
        if isinstance(obj, Key):
            if key is None:
                key = obj
        elif isinstance(obj, type):
            if not has_to:
                to_ctor = obj
            if key is None:
                key = Key(obj)
        elif cls._is_fn(obj) and not has_to:
            to_fn = obj
            if key is None:
                insp = injection_inspect(obj)
                key_cls: ta.Any = check_valid_key_cls(check.not_none(insp.type_hints.get('return')))
                key = Key(key_cls)
        else:
            if to_const is not None:
                raise TypeError('Cannot bind instance with to_const')
            to_const = obj
            if key is None:
                key = Key(type(obj))
        del has_to

        #

        if tag is not None:
            if key.tag is not None:
                raise TypeError('Tag already set')
            key = dc.replace(key, tag=tag)

        if array is not None:
            key = dc.replace(key, array=array)

        #

        providers: list[Provider] = []
        if to_fn is not None:
            providers.append(FnProvider(to_fn))
        if to_ctor is not None:
            providers.append(CtorProvider(to_ctor))
        if to_const is not None:
            providers.append(ConstProvider(to_const))
        if to_key is not None:
            providers.append(LinkProvider(as_key(to_key)))
        if not providers:
            raise TypeError('Must specify provider')
        if len(providers) > 1:
            raise TypeError('May not specify multiple providers')
        provider = check.single(providers)

        #

        pws: list[ta.Any] = []
        if in_ is not None:
            check.issubclass(in_, Scope)
            check.not_in(Abstract, in_.__bases__)
            pws.append(functools.partial(ScopedProvider, k=key, sc=in_))
        if singleton:
            pws.append(SingletonProvider)
        if len(pws) > 1:
            raise TypeError('May not specify multiple provider wrappers')
        elif pws:
            provider = check.single(pws)(provider)

        #

        binding = Binding(key, provider)

        #

        extras: list[Binding] = []

        if eager:
            extras.append(bind_eager_key(key))

        #

        if extras:
            return as_bindings(binding, *extras)
        else:
            return binding


bind = Binder.bind


###
# injection helpers


def make_factory(
        fn: ta.Callable[..., T],
        cls: U,
        ann: ta.Any = None,
) -> ta.Callable[..., U]:
    if ann is None:
        ann = cls

    def outer(injector: Injector) -> ann:  # noqa
        def inner(*args, **kwargs):
            return injector.inject(fn, args=args, kwargs=kwargs)
        return cls(inner)  # type: ignore

    return outer


def bind_factory(
        fn: ta.Callable[..., T],
        cls_: U,
        ann: ta.Any = None,
) -> BindingOrBindings:
    return bind(make_factory(fn, cls_, ann))


##


def bind_array(
        obj: ta.Any = None,
        *,
        tag: ta.Any = None,
) -> BindingOrBindings:
    key = as_key(obj)
    if tag is not None:
        if key.tag is not None:
            raise ValueError('Must not specify multiple tags')
        key = dc.replace(key, tag=tag)

    if key.array:
        raise ValueError('Key must not be array')

    return Binding(
        dc.replace(key, array=True),
        ArrayProvider([]),
    )


def make_array_type(
        ele: Key | KeyCls,
        cls: U,
        ann: ta.Any = None,
) -> ta.Callable[..., U]:
    if isinstance(ele, Key):
        if not ele.array:
            raise Error('Provided key must be array', ele)
        key = ele
    else:
        key = dc.replace(as_key(ele), array=True)

    if ann is None:
        ann = cls

    def inner(injector: Injector) -> ann:  # noqa
        return cls(injector.provide(key))  # type: ignore[operator]

    return inner


def bind_array_type(
        ele: Key | KeyCls,
        cls_: U,
        ann: ta.Any = None,
) -> BindingOrBindings:
    return bind(make_array_type(ele, cls_, ann))


##


def bind_eager_key(key: ta.Any) -> Binding:
    return Binding(_INJECTOR_EAGER_ARRAY_KEY, ConstProvider(_Eager(as_key(key))))


###
# api


def create_injector(*args: BindingOrBindings, parent: Injector | None = None) -> Injector:
    return _Injector(as_bindings(*args), parent)
