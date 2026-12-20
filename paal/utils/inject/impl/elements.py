import threading
import typing as ta

from ... import check
from ... import dataclasses as dc
from ...collections.identity import IdentityKeyDict
from ...collections.misc import multi_map_by
from ..bindings import Binding
from ..eagers import Eager
from ..elements import CollectedElements
from ..elements import Element
from ..elements import Elements
from ..errors import ConflictingKeyError
from ..errors import UnboundKeyError
from ..keychain import KeyChain
from ..keys import Key
from ..multis import MapBinding
from ..multis import MapProvider
from ..multis import SetBinding
from ..multis import SetProvider
from ..overrides import Overrides
from ..privates import Expose
from ..privates import Private
from .multis import make_multi_provider_impl
from .providers import ProviderImpl
from .providers import make_provider_impl
lazy from . import plans as _plans
lazy from . import privates as _privates


ElementT = ta.TypeVar('ElementT', bound=Element)

_MISSING: ta.Final = object()


##


_SIMPLE_KEYED_ELEMENT_TYPES: tuple[type[Element], ...] = (
    Binding,
    Eager,
    Expose,
)

_NON_BINDING_ELEMENT_TYPES: tuple[type[Element], ...] = (
    Eager,
    Expose,
)


@ta.final
@dc.dataclass(frozen=True, eq=False, slots=True)
class BindingImpl:
    key: Key
    provider: ProviderImpl
    singleton: bool
    binding: Binding


@ta.final
class ElementCollection(CollectedElements):
    def __init__(self, es: Elements) -> None:
        super().__init__()

        self._es = check.isinstance(es, Elements)
        self._lock = threading.RLock()
        self._private_infos: ta.MutableMapping[Private, ta.Any] | None = None

        self._element_multimap: ta.Mapping[Key | None, tuple[Element, ...]] | None = None
        self._binding_impl_map: ta.Mapping[Key, BindingImpl] | None = None
        self._sorted_eager_keys: tuple[Key, ...] | None = None
        self._provision_plans: dict[Key, _plans.ProvisionPlan | None] = {}

    @property
    def elements(self) -> Elements:
        return self._es

    def _get_private_info(self, p: Private) -> ta.Any:
        if (pis := self._private_infos) is None:
            self._private_infos = pis = IdentityKeyDict()
        try:
            return pis[p]
        except KeyError:
            pis[p] = pi = _privates.PrivateInfo(p)
            return pi

    def _build_raw_element_multimap(
            self,
            es: ta.Iterable[Element],
            out: dict[Key | None, list[Element]] | None = None,
    ) -> dict[Key | None, list[Element]]:
        if out is None:
            out = {}

        def add(k: Key | None, *elems: Element) -> None:
            out.setdefault(k, []).extend(elems)

        for e in es:
            if isinstance(e, _SIMPLE_KEYED_ELEMENT_TYPES):
                add(e.key, e)  # type: ignore[attr-defined]

            elif isinstance(e, (SetBinding, MapBinding)):
                add(e.multi_key, e)

            elif isinstance(e, Private):
                pi = self._get_private_info(e)
                self._build_raw_element_multimap(pi.owner_elements(), out)

            elif isinstance(e, Overrides):
                src = self._build_raw_element_multimap(e.src)
                ovr = self._build_raw_element_multimap(e.ovr)

                for m in (src, ovr):
                    if (nes := m.get(None)):
                        add(None, *nes)
                for k, bs in src.items():
                    if k is not None:
                        add(k, *ovr.get(k, bs))
                for k, bs in ovr.items():
                    if k is not None and k not in src:
                        add(k, *bs)

            else:
                raise TypeError(e)

        return out

    def element_multimap(self) -> ta.Mapping[Key | None, tuple[Element, ...]]:
        if (cached := self._element_multimap) is not None:
            return cached
        with self._lock:
            if (cached := self._element_multimap) is not None:
                return cached
            raw = self._build_raw_element_multimap(self._es)
            res = {k: tuple(vs) for k, vs in raw.items()}
            self._element_multimap = res
            return res

    def elements_of_type(self, *tys: type[ElementT]) -> tuple[ElementT, ...]:
        return tuple(
            e
            for es in self.element_multimap().values()
            for e in es
            if isinstance(e, tys)
        )

    def _get_single_binding(self, k: Key, bs: ta.Sequence[Binding]) -> Binding:
        if not bs:
            raise UnboundKeyError(k, chain=KeyChain().add(k))

        if len(bs) == 1:
            return check.isinstance(bs[0], Binding)

        # Group pairwise by equality (bindings need not be hashable, e.g. unhashable consts).
        gs: list[list[Binding]] = []
        for b in bs:
            for g in gs:
                if b == g[0]:
                    g.append(b)
                    break
            else:
                gs.append([b])
        if len(gs) > 1:
            raise ConflictingKeyError(k)
        return gs[0][0]

    def binding_impl_map(self) -> ta.Mapping[Key, BindingImpl]:
        if (cached := self._binding_impl_map) is not None:
            return cached
        with self._lock:
            if (cached := self._binding_impl_map) is not None:
                return cached

            em = self.element_multimap()
            bm: dict[Key, BindingImpl] = {}
            for k, es in em.items():
                if k is None:
                    continue

                es_by_ty = multi_map_by(type, es)

                for nb_ty in _NON_BINDING_ELEMENT_TYPES:
                    es_by_ty.pop(nb_ty, None)

                if (bs := es_by_ty.pop(Binding, None)):
                    b = self._get_single_binding(k, bs)  # type: ignore[arg-type]

                    pi: ProviderImpl
                    if isinstance(b.provider, (SetProvider, MapProvider)):
                        pi = make_multi_provider_impl(b.provider, es_by_ty)
                    else:
                        pi = make_provider_impl(b.provider)

                    bm[k] = BindingImpl(b.key, pi, b.singleton, b)

                if es_by_ty:
                    raise TypeError(es_by_ty)

            self._binding_impl_map = bm
            return bm

    def sorted_eager_keys(self) -> tuple[Key, ...]:
        if (cached := self._sorted_eager_keys) is not None:
            return cached
        with self._lock:
            if (cached := self._sorted_eager_keys) is not None:
                return cached

            bim = self.binding_impl_map()
            eagers = list(self.elements_of_type(Eager))
            for eg in eagers:
                if eg.key not in bim:
                    raise UnboundKeyError(eg.key, chain=KeyChain().add(eg.key))

            eagers.sort(key=lambda eg: eg.priority)
            # Preserve priority order while deduplicating repeated eager markers on the same key.
            seen: set[Key] = set()
            ordered: list[Key] = []
            for eg in eagers:
                if eg.key not in seen:
                    seen.add(eg.key)
                    ordered.append(eg.key)

            res = tuple(ordered)
            self._sorted_eager_keys = res
            return res

    def provision_plan(self, key: Key) -> _plans.ProvisionPlan | None:
        """
        Returns the compiled provision plan for a locally-bound key, or None if the key compiles to a degenerate hole
        (multis, privates, custom providers) where direct interpretation is used instead. Raises UnboundKeyError for
        unbound keys without caching failures. Thread-safe and shared across every injector over this collection.
        """

        check.isinstance(key, Key)
        if (cached := self._provision_plans.get(key, _MISSING)) is not _MISSING:
            return ta.cast('_plans.ProvisionPlan | None', cached)

        if key not in self.binding_impl_map():
            raise UnboundKeyError(key, chain=KeyChain().add(key))

        compiled = _plans.ProvisionPlanCompiler(self).compile(key)
        res = None if compiled.is_degenerate else compiled

        with self._lock:
            return self._provision_plans.setdefault(key, res)


##


def collect_elements(es: Elements | CollectedElements) -> ElementCollection:
    if isinstance(es, CollectedElements):
        return check.isinstance(es, ElementCollection)
    return ElementCollection(es)
