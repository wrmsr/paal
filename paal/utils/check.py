# ruff: noqa: UP006 UP007 UP045
import collections
import inspect
import threading
import typing as ta


T = ta.TypeVar('T')
SizedT = ta.TypeVar('SizedT', bound=ta.Sized)

CheckMessage = ta.Union[str, ta.Callable[..., ta.Optional[str]], ta.Type[Exception], None]  # ta.TypeAlias
CheckLateConfigureFn = ta.Callable[['Checks'], None]  # ta.TypeAlias
CheckOnRaiseFn = ta.Callable[[Exception], None]  # ta.TypeAlias
CheckExceptionFactory = ta.Callable[..., Exception]  # ta.TypeAlias
CheckArgsRenderer = ta.Callable[..., ta.Optional[str]]  # ta.TypeAlias


##


_isinstance = isinstance
_issubclass = issubclass
_callable = callable


class Checks:
    def __init__(self) -> None:
        super().__init__()

        self._config_lock = threading.RLock()
        self._on_raise_fns: ta.Sequence[CheckOnRaiseFn] = []
        self._exception_factory: CheckExceptionFactory = Checks.default_exception_factory
        self._args_renderer: ta.Optional[CheckArgsRenderer] = None
        self._late_configure_fns: ta.Sequence[CheckLateConfigureFn] = []

    #

    def register_on_raise(self, fn: CheckOnRaiseFn) -> None:
        with self._config_lock:
            self._on_raise_fns = [*self._on_raise_fns, fn]

    def unregister_on_raise(self, fn: CheckOnRaiseFn) -> None:
        with self._config_lock:
            self._on_raise_fns = [e for e in self._on_raise_fns if e != fn]

    #

    def register_on_raise_breakpoint_if_env_var_set(self, key: str) -> None:
        import os

        def on_raise(exc: Exception) -> None:  # noqa
            if key in os.environ:
                breakpoint()  # noqa

        self.register_on_raise(on_raise)

    #

    @staticmethod
    def default_exception_factory(exc_cls: ta.Type[Exception], *args, **kwargs) -> Exception:
        return exc_cls(*args, **kwargs)  # noqa

    def set_exception_factory(self, factory: CheckExceptionFactory) -> None:
        self._exception_factory = factory

    def set_args_renderer(self, renderer: ta.Optional[CheckArgsRenderer]) -> None:
        self._args_renderer = renderer

    #

    def register_late_configure(self, fn: CheckLateConfigureFn) -> None:
        with self._config_lock:
            self._late_configure_fns = [*self._late_configure_fns, fn]

    def _late_configure(self) -> None:
        if not self._late_configure_fns:
            return

        with self._config_lock:
            if not (lc := self._late_configure_fns):
                return

            for fn in lc:
                fn(self)

            self._late_configure_fns = []

    #

    class _ArgsKwargs:
        def __init__(self, *args, **kwargs):
            self.args = args
            self.kwargs = kwargs

    def _raise(
            self,
            exception_type: ta.Type[Exception],
            default_message: str,
            message: CheckMessage,
            ak: _ArgsKwargs = _ArgsKwargs(),
            *,
            render_fmt: ta.Optional[str] = None,
    ) -> ta.NoReturn:
        self._late_configure()

        exc_args: tuple = ()

        if _isinstance(message, type):
            exception_type = ta.cast(ta.Any, message)

        else:
            if _callable(message):
                message = ta.cast(ta.Callable, message)(*ak.args, **ak.kwargs)
                if _isinstance(message, tuple):
                    message, *exc_args = message  # type: ignore

            if message is None:
                message = default_message

            if render_fmt is not None and (af := self._args_renderer) is not None:
                rendered_args = af(render_fmt, *ak.args)
                if rendered_args is not None:
                    message = f'{message} : {rendered_args}'

            exc_args = (message, *exc_args)

        exc = self._exception_factory(
            exception_type,
            *exc_args,
            *ak.args,
            **ak.kwargs,
        )

        for fn in self._on_raise_fns:
            fn(exc)

        raise exc

    #

    def _unpack_isinstance_spec(self, spec: ta.Any) -> ta.Any:
        if spec == ta.Any:
            return object
        if spec is None:
            return None.__class__
        if not _isinstance(spec, tuple):
            return spec
        if ta.Any in spec:
            return object
        if None in spec:
            spec = tuple(filter(None, spec)) + (None.__class__,)  # noqa
        return spec

    @ta.overload
    def isinstance(self, v: ta.Any, spec: ta.Type[T], msg: CheckMessage = None, /) -> T: ...

    @ta.overload
    def isinstance(self, v: ta.Any, spec: ta.Any, msg: CheckMessage = None, /) -> ta.Any: ...

    def isinstance(self, v, spec, msg=None):
        if not _isinstance(v, spec if (st := type(spec)) is type or (st is tuple and all(type(x) is type for x in spec)) else self._unpack_isinstance_spec(spec)):  # noqa
            self._raise(
                TypeError,
                'Must be instance',
                msg,
                Checks._ArgsKwargs(v, spec),
                render_fmt='not isinstance(%s, %s)',
            )

        return v

    @ta.overload
    def of_isinstance(self, spec: ta.Type[T], msg: CheckMessage = None, /) -> ta.Callable[[ta.Any], T]: ...

    @ta.overload
    def of_isinstance(self, spec: ta.Any, msg: CheckMessage = None, /) -> ta.Callable[[ta.Any], ta.Any]: ...

    def of_isinstance(self, spec, msg=None, /):
        spec = spec if (st := type(spec)) is type or (st is tuple and all(type(x) is type for x in spec)) else self._unpack_isinstance_spec(spec)  # noqa

        def inner(v):
            return self.isinstance(v, spec, msg)

        return inner

    def cast(self, v: ta.Any, cls: ta.Type[T], msg: CheckMessage = None, /) -> T:
        if not _isinstance(v, cls):
            self._raise(
                TypeError,
                'Must be instance',
                msg,
                Checks._ArgsKwargs(v, cls),
            )

        return v

    def of_cast(self, cls: ta.Type[T], msg: CheckMessage = None, /) -> ta.Callable[[T], T]:
        def inner(v):
            return self.cast(v, cls, msg)

        return inner

    def not_isinstance(self, v: T, spec: ta.Any, msg: CheckMessage = None, /) -> T:  # noqa
        if _isinstance(v, spec if (st := type(spec)) is type or (st is tuple and all(type(x) is type for x in spec)) else self._unpack_isinstance_spec(spec)):  # noqa
            self._raise(
                TypeError,
                'Must not be instance',
                msg,
                Checks._ArgsKwargs(v, spec),
                render_fmt='isinstance(%s, %s)',
            )

        return v

    def of_not_isinstance(self, spec: ta.Any, msg: CheckMessage = None, /) -> ta.Callable[[T], T]:
        spec = spec if (st := type(spec)) is type or (st is tuple and all(type(x) is type for x in spec)) else self._unpack_isinstance_spec(spec)  # noqa

        def inner(v):
            return self.not_isinstance(v, spec, msg)

        return inner

    ##

    def issubclass(self, v: ta.Type[T], spec: ta.Any, msg: CheckMessage = None, /) -> ta.Type[T]:  # noqa
        if not _issubclass(v, spec):
            self._raise(
                TypeError,
                'Must be subclass',
                msg,
                Checks._ArgsKwargs(v, spec),
                render_fmt='not issubclass(%s, %s)',
            )

        return v

    def not_issubclass(self, v: ta.Type[T], spec: ta.Any, msg: CheckMessage = None, /) -> ta.Type[T]:
        if _issubclass(v, spec):
            self._raise(
                TypeError,
                'Must not be subclass',
                msg,
                Checks._ArgsKwargs(v, spec),
                render_fmt='issubclass(%s, %s)',
            )

        return v

    def not_issubclass_except_nameerror(self, v: ta.Type[T], spec: ta.Callable[[], type], msg: CheckMessage = None, /) -> ta.Type[T]:  # noqa
        try:
            c = spec()
        except NameError:
            return v

        if _issubclass(v, c):
            self._raise(
                TypeError,
                'Must not be subclass',
                msg,
                Checks._ArgsKwargs(v, c),
                render_fmt='issubclass(%s, %s)',
            )

        return v

    #

    def in_(self, v: T, c: ta.Container[T], msg: CheckMessage = None, /) -> T:
        if v not in c:
            self._raise(
                ValueError,
                'Must be in',
                msg,
                Checks._ArgsKwargs(v, c),
                render_fmt='%s not in %s',
            )

        return v

    def not_in(self, v: T, c: ta.Container[T], msg: CheckMessage = None, /) -> T:
        if v in c:
            self._raise(
                ValueError,
                'Must not be in',
                msg,
                Checks._ArgsKwargs(v, c),
                render_fmt='%s in %s',
            )

        return v

    def empty(self, v: SizedT, msg: CheckMessage = None, /) -> SizedT:
        if len(v) != 0:
            self._raise(
                ValueError,
                'Must be empty',
                msg,
                Checks._ArgsKwargs(v),
                render_fmt='%s',
            )

        return v

    def iterempty(self, v: ta.Iterable[T], msg: CheckMessage = None, /) -> ta.Iterable[T]:
        it = iter(v)
        try:
            next(it)
        except StopIteration:
            pass
        else:
            self._raise(
                ValueError,
                'Must be empty',
                msg,
                Checks._ArgsKwargs(v),
                render_fmt='%s',
            )

        return v

    def not_empty(self, v: SizedT, msg: CheckMessage = None, /) -> SizedT:
        if len(v) == 0:
            self._raise(
                ValueError,
                'Must not be empty',
                msg,
                Checks._ArgsKwargs(v),
                render_fmt='%s',
            )

        return v

    def unique(self, it: ta.Iterable[T], msg: CheckMessage = None, /) -> ta.Iterable[T]:
        dupes = [e for e, c in collections.Counter(it).items() if c > 1]
        if dupes:
            self._raise(
                ValueError,
                'Must be unique',
                msg,
                Checks._ArgsKwargs(it, dupes),
            )

        return it

    def single(self, obj: ta.Iterable[T], msg: CheckMessage = None, /) -> T:
        try:
            [value] = obj
        except ValueError:
            self._raise(
                ValueError,
                'Must be single',
                msg,
                Checks._ArgsKwargs(obj),
                render_fmt='%s',
            )

        return value

    def opt_single(self, obj: ta.Iterable[T], msg: CheckMessage = None, /) -> ta.Optional[T]:
        it = iter(obj)
        try:
            value = next(it)
        except StopIteration:
            return None

        try:
            next(it)
        except StopIteration:
            return value  # noqa

        self._raise(
            ValueError,
            'Must be empty or single',
            msg,
            Checks._ArgsKwargs(obj),
            render_fmt='%s',
        )

        raise RuntimeError  # noqa

    async def async_single(self, obj: ta.AsyncIterable[T], msg: CheckMessage = None, /) -> T:
        ait = obj.__aiter__()

        try:
            try:
                value = await ait.__anext__()
            except StopAsyncIteration:
                pass

            else:
                try:
                    await ait.__anext__()
                except StopAsyncIteration:
                    return value

        finally:
            if inspect.isasyncgen(ait):
                await ait.aclose()

        self._raise(
            ValueError,
            'Must be single',
            msg,
            Checks._ArgsKwargs(obj),
            render_fmt='%s',
        )

        raise RuntimeError  # noqa

    async def async_opt_single(self, obj: ta.AsyncIterable[T], msg: CheckMessage = None, /) -> ta.Optional[T]:
        ait = obj.__aiter__()

        try:
            try:
                value = await ait.__anext__()
            except StopAsyncIteration:
                return None

            try:
                await ait.__anext__()
            except StopAsyncIteration:
                return value  # noqa

        finally:
            if inspect.isasyncgen(ait):
                await ait.aclose()

        self._raise(
            ValueError,
            'Must be empty or single',
            msg,
            Checks._ArgsKwargs(obj),
            render_fmt='%s',
        )

        raise RuntimeError  # noqa

    #

    def none(self, v: ta.Any, msg: CheckMessage = None, /) -> None:
        if v is not None:
            self._raise(
                ValueError,
                'Must be None',
                msg,
                render_fmt='%s',
            )

    def not_none(self, v: ta.Optional[T], msg: CheckMessage = None, /) -> T:
        if v is None:
            self._raise(
                ValueError,
                'Must not be None',
                msg,
                Checks._ArgsKwargs(v),
                render_fmt='%s',
            )

        return v

    #

    def equal(self, v: T, o: ta.Any, msg: CheckMessage = None, /) -> T:
        if o != v:
            self._raise(
                ValueError,
                'Must be equal',
                msg,
                Checks._ArgsKwargs(v, o),
                render_fmt='%s != %s',
            )

        return v

    def not_equal(self, v: T, o: ta.Any, msg: CheckMessage = None, /) -> T:
        if o == v:
            self._raise(
                ValueError,
                'Must not be equal',
                msg,
                Checks._ArgsKwargs(v, o),
                render_fmt='%s == %s',
            )

        return v

    def is_(self, v: T, o: ta.Any, msg: CheckMessage = None, /) -> T:
        if o is not v:
            self._raise(
                ValueError,
                'Must be the same',
                msg,
                Checks._ArgsKwargs(v, o),
                render_fmt='%s is not %s',
            )

        return v

    def is_not(self, v: T, o: ta.Any, msg: CheckMessage = None, /) -> T:
        if o is v:
            self._raise(
                ValueError,
                'Must not be the same',
                msg,
                Checks._ArgsKwargs(v, o),
                render_fmt='%s is %s',
            )

        return v

    def callable(self, v: T, msg: CheckMessage = None, /) -> T:  # noqa
        if not _callable(v):
            self._raise(
                TypeError,
                'Must be callable',
                msg,
                Checks._ArgsKwargs(v),
                render_fmt='%s',
            )

        return v

    def non_empty_str(self, v: ta.Optional[str], msg: CheckMessage = None, /) -> str:
        if not _isinstance(v, str) or not v:
            self._raise(
                ValueError,
                'Must be non-empty str',
                msg,
                Checks._ArgsKwargs(v),
                render_fmt='%s',
            )

        return v

    def replacing(self, expected: ta.Any, old: ta.Any, new: T, msg: CheckMessage = None, /) -> T:
        if old != expected:
            self._raise(
                ValueError,
                'Must be replacing',
                msg,
                Checks._ArgsKwargs(expected, old, new),
                render_fmt='%s -> %s -> %s',
            )

        return new

    def replacing_none(self, old: ta.Any, new: T, msg: CheckMessage = None, /) -> T:
        if old is not None:
            self._raise(
                ValueError,
                'Must be replacing None',
                msg,
                Checks._ArgsKwargs(old, new),
                render_fmt='%s -> %s',
            )

        return new

    #

    def arg(self, v: bool, msg: CheckMessage = None, /) -> None:
        if not v:
            self._raise(
                RuntimeError,
                'Argument condition not met',
                msg,
                render_fmt='%s',
            )

    def state(self, v: bool, msg: CheckMessage = None, /) -> None:
        if not v:
            self._raise(
                RuntimeError,
                'State condition not met',
                msg,
                render_fmt='%s',
            )

    def inline(self, v: T, c: bool, msg: CheckMessage = None, /) -> T:
        if not c:
            self._raise(
                RuntimeError,
                'State condition not met',
                msg,
                render_fmt='%s',
            )
        return v


check = Checks()


##


ArgsRenderer: ta.TypeAlias = CheckArgsRenderer
ExceptionFactory: ta.TypeAlias = CheckExceptionFactory
LateConfigureFn: ta.TypeAlias = CheckLateConfigureFn
Message: ta.TypeAlias = CheckMessage
OnRaiseFn: ta.TypeAlias = CheckOnRaiseFn


##
# The following code manually proxies to the lite code, as opposed to simply assigning global names to instance methods
# of `check`, to assist type analysis in tools - pycharm for example has a hard time deducing the return types in such
# cases. The functions are however dynamically overwritten below with direct references to the method to remove one
# layer of call indirection at runtime.


_CHECK_PROXY_FUNCTIONS: dict[str, ta.Any] = {}


def _check_proxy_function(fn: T) -> T:
    name = fn.__name__  # type: ignore[attr-defined]
    if name in _CHECK_PROXY_FUNCTIONS:
        raise NameError(fn)
    _CHECK_PROXY_FUNCTIONS[name] = fn
    return fn


##


@ta.overload
def isinstance(v: ta.Any, spec: type[T], msg: Message = None, /) -> T: ...  # noqa


@ta.overload
def isinstance(v: ta.Any, spec: tuple[type[T], None], msg: Message = None, /) -> T | None: ...  # noqa


@ta.overload
def isinstance(v: ta.Any, spec: ta.Any, msg: Message = None, /) -> ta.Any: ...  # noqa


@_check_proxy_function
def isinstance(v, spec, msg=None):  # noqa
    return check.isinstance(v, spec, msg)


@ta.overload
def of_isinstance(spec: type[T], msg: Message = None, /) -> ta.Callable[[ta.Any], T]: ...


@ta.overload
def of_isinstance(spec: ta.Any, msg: Message = None, /) -> ta.Callable[[ta.Any], ta.Any]: ...


@_check_proxy_function
def of_isinstance(spec, msg=None, /):
    return check.of_isinstance(spec, msg)


@_check_proxy_function
def cast(v: ta.Any, cls: type[T], msg: Message = None, /) -> T:
    return check.cast(v, cls, msg)


@_check_proxy_function
def of_cast(cls: type[T], msg: Message = None, /) -> ta.Callable[[T], T]:
    return check.of_cast(cls, msg)


@_check_proxy_function
def not_isinstance(v: T, spec: ta.Any, msg: Message = None, /) -> T:
    return check.not_isinstance(v, spec, msg)


@_check_proxy_function
def of_not_isinstance(spec: ta.Any, msg: Message = None, /) -> ta.Callable[[T], T]:
    return check.of_not_isinstance(spec, msg)


#


@_check_proxy_function
def issubclass(v: type[T], spec: ta.Any, msg: Message = None, /) -> type[T]:  # noqa
    return check.issubclass(v, spec, msg)


@_check_proxy_function
def not_issubclass(v: type[T], spec: ta.Any, msg: Message = None, /) -> type[T]:
    return check.not_issubclass(v, spec, msg)


@_check_proxy_function
def not_issubclass_except_nameerror(v: type[T], spec: ta.Callable[[], type], msg: Message = None, /) -> type[T]:
    return check.not_issubclass_except_nameerror(v, spec, msg)


#


@_check_proxy_function
def in_(v: T, c: ta.Container[T], msg: Message = None, /) -> T:
    return check.in_(v, c, msg)


@_check_proxy_function
def not_in(v: T, c: ta.Container[T], msg: Message = None, /) -> T:
    return check.not_in(v, c, msg)


@_check_proxy_function
def empty(v: SizedT, msg: Message = None, /) -> SizedT:
    return check.empty(v, msg)


@_check_proxy_function
def iterempty(v: ta.Iterable[T], msg: Message = None, /) -> ta.Iterable[T]:
    return check.iterempty(v, msg)


@_check_proxy_function
def not_empty(v: SizedT, msg: Message = None, /) -> SizedT:
    return check.not_empty(v, msg)


@_check_proxy_function
def unique(it: ta.Iterable[T], msg: Message = None, /) -> ta.Iterable[T]:
    return check.unique(it, msg)


@_check_proxy_function
def single(obj: ta.Iterable[T], msg: Message = None, /) -> T:
    return check.single(obj, msg)


@_check_proxy_function
def opt_single(obj: ta.Iterable[T], msg: Message = None, /) -> T | None:
    return check.opt_single(obj, msg)


@_check_proxy_function
def async_single(obj: ta.AsyncIterable[T], msg: Message = None, /) -> ta.Awaitable[T]:
    return check.async_single(obj, msg)


@_check_proxy_function
def async_opt_single(obj: ta.AsyncIterable[T], msg: Message = None, /) -> ta.Awaitable[T | None]:
    return check.async_opt_single(obj, msg)


#


@_check_proxy_function
def none(v: ta.Any, msg: Message = None, /) -> None:
    return check.none(v, msg)


@_check_proxy_function
def not_none(v: T | None, msg: Message = None, /) -> T:
    return check.not_none(v, msg)


#


@_check_proxy_function
def equal(v: T, o: ta.Any, msg: Message = None, /) -> T:
    return check.equal(v, o, msg)


@_check_proxy_function
def not_equal(v: T, o: ta.Any, msg: Message = None, /) -> T:
    return check.not_equal(v, o, msg)


@_check_proxy_function
def is_(v: T, o: ta.Any, msg: Message = None, /) -> T:
    return check.is_(v, o, msg)


@_check_proxy_function
def is_not(v: T, o: ta.Any, msg: Message = None, /) -> T:
    return check.is_not(v, o, msg)


@_check_proxy_function
def callable(v: T, msg: Message = None, /) -> T:  # noqa
    return check.callable(v, msg)


@_check_proxy_function
def non_empty_str(v: str | None, msg: Message = None, /) -> str:
    return check.non_empty_str(v, msg)


@_check_proxy_function
def replacing(expected: ta.Any, old: ta.Any, new: T, msg: Message = None, /) -> T:
    return check.replacing(expected, old, new, msg)


@_check_proxy_function
def replacing_none(old: ta.Any, new: T, msg: Message = None, /) -> T:
    return check.replacing_none(old, new, msg)


#


@_check_proxy_function
def arg(v: bool, msg: Message = None, /) -> None:
    return check.arg(v, msg)


@_check_proxy_function
def state(v: bool, msg: Message = None, /) -> None:
    return check.state(v, msg)


@_check_proxy_function
def inline(v: T, c: bool, msg: Message = None, /) -> T:
    return check.inline(v, c, msg)


##


globals().update({n: getattr(check, n) for n in _CHECK_PROXY_FUNCTIONS})
