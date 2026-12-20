import contextvars
import threading
import types
import typing as ta
import weakref

from ... import check
from ...maybes import Maybe
from ...maybes import just
from ...maybes import nothing
from ..elements import CollectedElements
from ..errors import CyclicDependencyError
from ..errors import DeadInjectorError
from ..errors import UnboundKeyError
from ..injector import Injector
from ..inspect import KwargsTarget
from ..keychain import KeyChain
from ..keys import Key
from ..keys import as_key
from .elements import ElementCollection
from .inspect import build_kwargs_target


##


_MISSING: ta.Final = object()


@ta.final
class _InflightSingleton:
    __slots__ = (
        'owner_tid',
        'cond',
        'done',
        'has_value',
        'value',
    )

    def __init__(self, owner_tid: int, lock: threading.Lock) -> None:
        self.owner_tid = owner_tid
        self.cond = threading.Condition(lock)
        self.done = False
        self.has_value = False
        self.value: ta.Any = None


@ta.final
class _SingletonStore:
    """
    Free-threaded singleton cache with lock-free hits, once-only construction, no lock held across user providers,
    retry on failed construction, and same-thread/cross-thread deadlock cycle detection.
    """

    def __init__(self) -> None:
        super().__init__()

        self._lock = threading.Lock()
        self._values: dict[Key, ta.Any] = {}
        self._inflight: dict[Key, _InflightSingleton] = {}
        self._waiting_on: dict[int, Key] = {}

    def _detect_wait_cycle_locked(self, my_tid: int, target_key: Key) -> KeyChain | None:
        chain_keys: list[Key] = [target_key]
        cur_key: Key | None = target_key
        visited: set[int] = set()
        while cur_key is not None:
            inflight = self._inflight.get(cur_key)
            if inflight is None:
                return None
            owner = inflight.owner_tid
            if owner == my_tid:
                return KeyChain().add(*chain_keys)
            if owner in visited:
                return None
            visited.add(owner)
            cur_key = self._waiting_on.get(owner)
            if cur_key is not None:
                chain_keys.append(cur_key)
        return None

    def get_or_provide(self, key: Key, provide_fn: ta.Callable[[], ta.Any]) -> ta.Any:
        if (val := self._values.get(key, _MISSING)) is not _MISSING:
            return val

        tid = threading.get_ident()
        while True:
            with self._lock:
                if (val := self._values.get(key, _MISSING)) is not _MISSING:
                    return val

                if (existing := self._inflight.get(key)) is not None:
                    if (wait_chain := self._detect_wait_cycle_locked(tid, key)) is not None:
                        raise CyclicDependencyError(key, wait_chain=wait_chain)

                    self._waiting_on[tid] = key
                    try:
                        while not existing.done:
                            existing.cond.wait()
                    finally:
                        self._waiting_on.pop(tid, None)

                    if existing.has_value:
                        return existing.value
                    # First constructor failed; loop around so a waiter can retry.
                    continue

                state = _InflightSingleton(tid, self._lock)
                self._inflight[key] = state
                break

        try:
            value = provide_fn()
        except BaseException:
            with self._lock:
                state.done = True
                self._inflight.pop(key, None)
                state.cond.notify_all()
            raise

        with self._lock:
            self._values[key] = value
            state.value = value
            state.has_value = True
            state.done = True
            self._inflight.pop(key, None)
            state.cond.notify_all()
        return value


##


@ta.final
class _RequestFrame:
    """
    A node in the context-local stack of in-flight requests. Injectors are referenced weakly so contextvar residue
    never pins an injector.
    """

    __slots__ = (
        'injector_ref',
        'request',
        'prev',
    )

    def __init__(
            self,
            injector_ref: weakref.ref[InjectorImpl],
            request: _Request,
            prev: _RequestFrame | None,
    ) -> None:
        self.injector_ref = injector_ref
        self.request = request
        self.prev = prev


@ta.final
class _Request:
    __slots__ = (
        '_owner',
        '_provisions',
        '_seen_keys',
    )

    def __init__(self, owner: int) -> None:
        self._owner = owner
        self._provisions: dict[Key, Maybe[ta.Any]] = {}
        self._seen_keys: set[Key] = set()

    @property
    def owner(self) -> int:
        return self._owner

    def handle_key(self, key: Key) -> Maybe[Maybe[ta.Any]]:
        try:
            return just(self._provisions[key])
        except KeyError:
            pass
        if key in self._seen_keys:
            raise CyclicDependencyError(key)
        self._seen_keys.add(key)
        return nothing()

    def handle_provision(self, key: Key, mv: Maybe[ta.Any]) -> Maybe[ta.Any]:
        check.in_(key, self._seen_keys)
        check.not_in(key, self._provisions)
        self._provisions[key] = mv
        return mv


_CURRENT_REQUEST_STACK: contextvars.ContextVar[_RequestFrame | None] = contextvars.ContextVar(
    f'{__name__}._CURRENT_REQUEST_STACK',
    default=None,
)


@ta.final
class _RequestGuard:
    __slots__ = (
        '_injector',
        '_tok',
    )

    def __init__(self, injector: InjectorImpl) -> None:
        self._injector = injector
        self._tok: contextvars.Token[_RequestFrame | None] | None = None

    def __enter__(self) -> _Request:
        i = self._injector
        head = _CURRENT_REQUEST_STACK.get()
        owner = threading.get_ident()

        cur = head
        while cur is not None:
            if cur.injector_ref() is i and cur.request.owner == owner:
                self._tok = None
                return cur.request
            cur = cur.prev

        cr = _Request(owner)
        self._tok = _CURRENT_REQUEST_STACK.set(_RequestFrame(weakref.ref(i), cr, head))
        return cr

    def __exit__(
            self,
            exc_type: type[BaseException] | None,
            exc_val: BaseException | None,
            exc_tb: types.TracebackType | None,
    ) -> None:
        if (tok := self._tok) is not None:
            _CURRENT_REQUEST_STACK.reset(tok)


##


@ta.final
class InjectorImpl(Injector):
    def __init__(
            self,
            ec: CollectedElements,
            p: InjectorImpl | None = None,
            *,
            weak_parent: bool = False,
            no_plans: bool | None = None,
    ) -> None:
        super().__init__()

        self._ec = check.isinstance(ec, ElementCollection)
        p = check.isinstance(p, (InjectorImpl, None))
        self._no_plans: bool = p._no_plans if (no_plans is None and p is not None) else bool(no_plans)  # noqa: SLF001

        self._p: InjectorImpl | None
        self._p_ref: weakref.ref[InjectorImpl] | None
        if p is not None and weak_parent:
            self._p = None
            self._p_ref = weakref.ref(p)
        else:
            self._p = p
            self._p_ref = None

        # Held weakly so the injector never forms a self-referential GC cycle.
        self._internal_consts: dict[Key, weakref.ref[ta.Any]] = {
            as_key(Injector): weakref.ref(self),
        }

        self._bim = self._ec.binding_impl_map()
        self._eager_keys = self._ec.sorted_eager_keys()
        self._singletons = _SingletonStore()

        self._init_lock = threading.Lock()
        self._init_cond = threading.Condition(self._init_lock)
        self._is_initialized = False
        self._init_owner: int | None = None
        self._dead_error: BaseException | None = None

    def _init(self) -> bool:
        tid = threading.get_ident()
        with self._init_lock:
            if self._is_initialized:
                return False
            if self._init_owner is None:
                self._init_owner = tid
                mine = True
            elif self._init_owner == tid:
                return False
            else:
                mine = False
                while not self._is_initialized:
                    self._init_cond.wait()

        if not mine:
            return False

        try:
            for k in self._eager_keys:
                self.provide(k)
        except BaseException as e:
            self._dead_error = e
            with self._init_lock:
                self._is_initialized = True
                self._init_owner = None
                self._init_cond.notify_all()
            raise

        with self._init_lock:
            self._is_initialized = True
            self._init_owner = None
            self._init_cond.notify_all()
        return True

    def _parent(self) -> InjectorImpl | None:
        if (pr := self._p_ref) is not None:
            if (p := pr()) is None:
                raise DeadInjectorError
            return p
        return self._p

    @property
    def root(self) -> InjectorImpl:
        i = self
        while (p := i._parent()) is not None:
            i = p
        return i

    def _try_provide(self, key: ta.Any) -> Maybe[ta.Any]:
        if not self._is_initialized:
            self._init()

        if (de := self._dead_error) is not None:
            raise DeadInjectorError from de

        key = as_key(key)

        head = _CURRENT_REQUEST_STACK.get()
        owner = threading.get_ident()

        cr: _Request | None = None
        cur = head
        while cur is not None:
            if cur.injector_ref() is self and cur.request.owner == owner:
                cr = cur.request
                break
            cur = cur.prev

        tok = None
        if cr is None:
            cr = _Request(owner)
            tok = _CURRENT_REQUEST_STACK.set(_RequestFrame(weakref.ref(self), cr, head))

        trace_key = True
        try:
            if (rv := cr.handle_key(key)).present:
                return rv.must()

            if (icr := self._internal_consts.get(key)) is not None and (ic := icr()) is not None:
                return cr.handle_provision(key, just(ic))

            bi = self._bim.get(key)
            if bi is not None:
                if not self._no_plans:
                    # Compiled plans and compile-time failures record their own keys on error, including this root.
                    trace_key = False
                    if (plan := self._ec.provision_plan(key)) is not None:
                        v = plan._run(self, cr, tok is None)  # noqa: SLF001
                        if (mv := cr._provisions.get(key)) is not None:  # noqa: SLF001
                            return mv
                        return cr.handle_provision(key, just(v))
                    trace_key = True

                if bi.singleton:
                    v = self._singletons.get_or_provide(key, lambda: bi.provider.provide(self))
                else:
                    v = bi.provider.provide(self)
                return cr.handle_provision(key, just(v))

            if (pp := self._parent()) is not None:
                pv = pp._try_provide(key)  # noqa: SLF001
                if pv.present:
                    return cr.handle_provision(key, pv)

            return cr.handle_provision(key, nothing())

        except (CyclicDependencyError, UnboundKeyError) as e:
            if trace_key:
                e.chain = KeyChain.prepend(e.chain, key, injector=self)
            raise

        finally:
            if tok is not None:
                _CURRENT_REQUEST_STACK.reset(tok)

    def try_provide(self, key: ta.Any) -> Maybe[ta.Any]:
        return self._try_provide(key)

    def provide(self, key: ta.Any) -> ta.Any:
        v = self._try_provide(key)
        if v.present:
            return v.must()
        k = as_key(key)
        raise UnboundKeyError(k, chain=KeyChain().add(k, injector=self))

    def provide_kwargs(self, kt: KwargsTarget) -> ta.Mapping[str, ta.Any]:
        if not self._is_initialized:
            self._init()

        if (de := self._dead_error) is not None:
            raise DeadInjectorError from de

        ret: dict[str, ta.Any] = {}
        with _RequestGuard(self):
            for kw in kt.kwargs:
                if kw.has_default:
                    if not (mv := self._try_provide(kw.key)).present:
                        continue
                    ret[kw.name] = mv.must()
                else:
                    ret[kw.name] = self.provide(kw.key)
        return ret

    def inject(self, obj: ta.Any) -> ta.Any:
        if isinstance(obj, KwargsTarget):
            obj, kt = obj.obj, obj
        else:
            kt = build_kwargs_target(obj)

        if not self._is_initialized:
            self._init()

        if (de := self._dead_error) is not None:
            raise DeadInjectorError from de

        with _RequestGuard(self):
            kws = self.provide_kwargs(kt)
            return obj(**kws)


def create_injector_impl(
        ce: CollectedElements,
        p: Injector | None = None,
        *,
        weak_parent: bool = False,
        no_plans: bool | None = None,
) -> Injector:
    i = InjectorImpl(
        ce,
        check.isinstance(p, (InjectorImpl, None)),
        weak_parent=weak_parent,
        no_plans=no_plans,
    )
    i._init()  # noqa: SLF001
    return i
