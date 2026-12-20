"""
Provision-plan compilation: the 'shape / link / execute' layering. Impl-level api.

A ProvisionPlan compiles one root key's local dependency closure - resolved statically against an ElementCollection's
binding impl map - into a tree of plain sync closures, with a per-execution slot frame giving the closed portion
request-memoization semantics (diamond deps share one instance). Locally-unresolvable keys (parent bindings, internal
consts such as the Injector itself, genuinely-unbound keys) and unsupported dynamism (multis, privates, unrecognized
provider impls) compile to holes: calls into the real interpreter, made semantics-preserving by executing the whole
plan inside the real ambient-request guard so every hole joins one request. Singleton nodes peek the injector's
_SingletonStore fast-path dict and route misses back through _SingletonStore.get_or_provide with the compiled subtree
as the compute fn, keeping once-only construction, failure retry, and cross-thread deadlock detection authoritative.

Plans are pure functions of the ElementCollection: the executing injector is a runtime parameter, so one compiled plan
serves every injector over the collection, and plans pin neither the collection nor any injector (no GC cycles).

Mirroring - making compiled values visible to (and readable from) the ambient request, so unscoped values shared across
the compiled/interpreted boundary stay one-instance-per-request - is decided at compile time by plan closedness and at
execution time by request sharedness: a closed plan (no holes) running in its own fresh request skips mirroring
wholesale; an open plan, or any plan running within a pre-existing request (reentrant provisions, per-param provisions
under inject/provide_kwargs), mirrors bidirectionally through the ambient request.
"""
import typing as ta

from ... import check
from ...maybes import just
from ..elements import CollectedElements
from ..errors import CyclicDependencyError
from ..errors import DeadInjectorError
from ..errors import UnboundKeyError
from ..injector import Injector
from ..keychain import KeyChain
from ..keys import Key
from ..keys import as_key
from .elements import BindingImpl
from .elements import ElementCollection
from .providers import ConstProviderImpl
from .providers import CtorProviderImpl
from .providers import FnProviderImpl
from .providers import LinkProviderImpl
lazy from . import injector as _injector


if ta.TYPE_CHECKING:
    type _NodeFn = ta.Callable[
        [_injector.InjectorImpl, list[ta.Any], _injector._Request | None],  # noqa: SLF001
        ta.Any,
    ]
else:
    type _NodeFn = ta.Callable[[ta.Any, list[ta.Any], ta.Any], ta.Any]


##


_MISSING: ta.Final = object()
_EMPTY_FRAME: ta.Final[list[ta.Any]] = []


class _Node(ta.NamedTuple):
    fn: _NodeFn
    has_holes: bool


@ta.final
class ProvisionPlan:
    """A compiled provision plan for one root key over one ElementCollection."""

    __slots__ = (
        '_root_key',
        '_root',
        '_n_slots',
        '_is_closed',
        '_is_degenerate',
    )

    def __init__(
            self,
            root_key: Key,
            root: _NodeFn,
            n_slots: int,
            *,
            is_closed: bool = False,
            is_degenerate: bool = False,
    ) -> None:
        super().__init__()

        self._root_key = root_key
        self._root = root
        self._n_slots = n_slots
        self._is_closed = is_closed
        self._is_degenerate = is_degenerate

    @property
    def root_key(self) -> Key:
        return self._root_key

    @property
    def is_closed(self) -> bool:
        """Whether the plan compiled hole-free (closed plans in fresh requests skip ambient-request mirroring)."""

        return self._is_closed

    @property
    def is_degenerate(self) -> bool:
        """
        Whether the root itself compiled to a hole. Degenerate plans must never be installed as an injector fast path
        because re-entering the interpreter on the root would recurse.
        """

        return self._is_degenerate

    def provide(self, i: Injector) -> ta.Any:
        if isinstance(i, _injector.InjectorImpl):
            ii = i
        else:
            ii = check.isinstance(i[Injector], _injector.InjectorImpl)

        if not ii._is_initialized:  # noqa: SLF001
            ii._init()  # noqa: SLF001

        if (de := ii._dead_error) is not None:  # noqa: SLF001
            raise DeadInjectorError from de

        if self._is_degenerate:
            return ii.provide(self._root_key)

        with (rg := _injector._RequestGuard(ii)) as cr:  # noqa: SLF001
            shared = rg._tok is None  # noqa: SLF001
            if shared:
                try:
                    rv = cr.handle_key(self._root_key)
                except CyclicDependencyError as e:
                    e.chain = KeyChain.prepend(e.chain, self._root_key, injector=ii)
                    raise
                if rv.present:
                    mv = rv.must()
                    if mv.present:
                        return mv.must()
                    raise UnboundKeyError(self._root_key, chain=KeyChain().add(self._root_key, injector=ii))
            elif not self._is_closed:
                cr._seen_keys.add(self._root_key)  # noqa: SLF001

            v = self._run(ii, cr, shared)

            if shared and self._root_key not in cr._provisions:  # noqa: SLF001
                cr.handle_provision(self._root_key, just(v))

            return v

    def _run(
            self,
            ii: ta.Any,
            cr: ta.Any,
            shared: bool,
    ) -> ta.Any:
        """
        Executes the compiled plan. Caller guarantees an initialized, live injector with an ambient request active.
        `shared` indicates whether `cr` predates this execution: a plan running within a larger request always mirrors
        so sibling provisions share unscoped instances, while a closed plan in its own fresh request skips mirroring.
        """

        frame = [_MISSING] * self._n_slots if self._n_slots else _EMPTY_FRAME
        mcr = cr if (shared or not self._is_closed) else None
        return self._root(ii, frame, mcr)


##


@ta.final
class ProvisionPlanCompiler:
    """
    Compiles root keys to ProvisionPlans against one ElementCollection. Purely collection-derived: compiled plans are
    shared by every injector over the collection, with locally-unresolvable or dynamic keys left as interpreter holes.
    """

    def __init__(self, ec: CollectedElements) -> None:
        super().__init__()

        self._ec = check.isinstance(ec, ElementCollection)
        self._bim = self._ec.binding_impl_map()
        self._nodes: dict[Key, _Node] = {}
        self._visiting: set[Key] = set()
        self._n_slots = 0
        self._hole_keys: set[Key] = set()

    def compile(self, key: ta.Any) -> ProvisionPlan:
        k = as_key(key)
        node = self._node(k)
        return ProvisionPlan(
            k,
            node.fn,
            self._n_slots,
            is_closed=not node.has_holes,
            is_degenerate=k in self._hole_keys,
        )

    def _alloc_slot(self) -> int:
        idx = self._n_slots
        self._n_slots += 1
        return idx

    def _node(self, key: Key) -> _Node:
        try:
            return self._nodes[key]
        except KeyError:
            pass

        if key in self._visiting:
            raise CyclicDependencyError(key, chain=KeyChain().add(key))

        self._visiting.add(key)
        try:
            node = self._make_node(key)
        except (CyclicDependencyError, UnboundKeyError) as e:
            e.chain = KeyChain.prepend(e.chain, key)
            raise
        finally:
            self._visiting.discard(key)

        self._nodes[key] = node
        return node

    def _make_node(self, key: Key) -> _Node:
        if (bi := self._bim.get(key)) is None:
            # Not locally bound: parent bindings, internal consts (Injector), and genuinely-unbound keys resolve or
            # fail through the interpreter.
            return self._make_hole(key, optional=False)

        pi = bi.provider

        if isinstance(pi, ConstProviderImpl):
            v = pi.p.v

            def const_fn(ii: ta.Any, frame: list[ta.Any], cr: ta.Any, /, _v: ta.Any = v) -> ta.Any:
                return _v

            return _Node(const_fn, False)

        inner: _Node

        if isinstance(pi, LinkProviderImpl):
            inner = self._node(pi.p.k)

        elif isinstance(pi, (FnProviderImpl, CtorProviderImpl)):
            kt = pi._get_kt()  # noqa: SLF001
            entries: list[tuple[str, _NodeFn, bool]] = []
            has_holes = False
            for kw in kt.kwargs:
                optional = kw.has_default and self._bim.get(kw.key) is None
                dn = self._make_hole(kw.key, optional=True) if optional else self._node(kw.key)
                if dn.has_holes:
                    has_holes = True
                entries.append((kw.name, dn.fn, optional))
            inner = self._make_call_node(kt.obj, entries, has_holes=has_holes)

        else:
            # Multis, privates, and custom internal providers delegate to the interpreter.
            return self._make_hole(key, optional=False)

        return self._wrap_singleton(
            bi,
            self._wrap_slot(key, inner, scoped=bi.singleton),
        )

    def _make_call_node(
            self,
            obj: ta.Any,
            entries: list[tuple[str, _NodeFn, bool]],
            *,
            has_holes: bool,
    ) -> _Node:
        if not entries:
            def call0(ii: ta.Any, frame: list[ta.Any], cr: ta.Any, /, _obj: ta.Any = obj) -> ta.Any:
                return _obj()

            return _Node(call0, has_holes)

        if not any(opt for _, _, opt in entries):
            req_ets = tuple((name, fn) for name, fn, _ in entries)

            def call_req(
                    ii: ta.Any,
                    frame: list[ta.Any],
                    cr: ta.Any,
                    /,
                    _obj: ta.Any = obj,
                    _ets: tuple[tuple[str, _NodeFn], ...] = req_ets,
            ) -> ta.Any:
                return _obj(**{name: fn(ii, frame, cr) for name, fn in _ets})

            return _Node(call_req, has_holes)

        opt_ets = tuple(entries)

        def call_opt(
                ii: ta.Any,
                frame: list[ta.Any],
                cr: ta.Any,
                /,
                _obj: ta.Any = obj,
                _ets: tuple[tuple[str, _NodeFn, bool], ...] = opt_ets,
        ) -> ta.Any:
            kws: dict[str, ta.Any] = {}
            for name, fn, optional in _ets:
                v = fn(ii, frame, cr)
                if not optional or v is not _MISSING:
                    kws[name] = v
            return _obj(**kws)

        return _Node(call_opt, has_holes)

    def _make_hole(self, key: Key, *, optional: bool) -> _Node:
        self._hole_keys.add(key)

        def hole(ii: ta.Any, frame: list[ta.Any], cr: ta.Any, /) -> ta.Any:
            mv = ii._try_provide(key)  # noqa: SLF001
            if mv.present:
                return mv.must()
            if optional:
                return _MISSING
            raise UnboundKeyError(key, chain=KeyChain().add(key, injector=ii))

        return _Node(hole, True)

    def _wrap_slot(self, key: Key, inner: _Node, *, scoped: bool) -> _Node:
        idx = self._alloc_slot()
        inner_fn = inner.fn

        def slot(ii: ta.Any, frame: list[ta.Any], cr: ta.Any, /) -> ta.Any:
            if (v := frame[idx]) is not _MISSING:
                return v
            if cr is not None:
                if (mv := cr._provisions.get(key)) is not None and mv.present:  # noqa: SLF001
                    frame[idx] = v = mv.must()
                    return v
                cr._seen_keys.add(key)  # noqa: SLF001
            try:
                v = inner_fn(ii, frame, cr)
            except (CyclicDependencyError, UnboundKeyError) as e:
                if not scoped:
                    e.chain = KeyChain.prepend(e.chain, key, injector=ii)
                raise
            frame[idx] = v
            if cr is not None:
                cr._provisions[key] = just(v)  # noqa: SLF001
            return v

        return _Node(slot, inner.has_holes)

    def _wrap_singleton(self, bi: BindingImpl, inner: _Node) -> _Node:
        if not bi.singleton:
            return inner

        key = bi.key
        inner_fn = inner.fn

        def singleton_node(ii: ta.Any, frame: list[ta.Any], cr: ta.Any, /) -> ta.Any:
            store = ii._singletons  # noqa: SLF001
            if (v := store._values.get(key, _MISSING)) is not _MISSING:  # noqa: SLF001
                return v
            try:
                return store.get_or_provide(key, lambda: inner_fn(ii, frame, cr))
            except (CyclicDependencyError, UnboundKeyError) as e:
                e.chain = KeyChain.prepend(e.chain, key, injector=ii)
                raise

        return _Node(singleton_node, inner.has_holes)


##


def compile_provision_plan(ec: CollectedElements, key: ta.Any) -> ProvisionPlan:
    return ProvisionPlanCompiler(ec).compile(key)
