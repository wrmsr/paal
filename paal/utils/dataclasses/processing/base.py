"""
Deconstructed dataclass `ProcessingContext` and `Processor` base class.

`ProcessingContext` holds strictly dataclass-universal state (`cls`, `params`, `cs`, `pkg_cfg`, `options`) plus a lazy
memoized `ctx[ItemType]` lookup backed by registered context item factories. Extension concerns (`inline`, `structs`,
`soa`, `hash`, etc.) register their own item factories rather than polluting `ProcessingContext`.
"""
import dataclasses as dc
import typing as ta

from ...abstract import Abstract
from ...check import check
from .. import internals as dci
from ..configs import DEFAULT_NAMED_PACKAGE_CONFIG
from ..configs import NamedPackageConfig
from ..specs import ClassSpec


T = ta.TypeVar('T')
ProcessingOptionT = ta.TypeVar('ProcessingOptionT', bound='ProcessingOption')


##


ProcessingContextItemFactory: ta.TypeAlias = ta.Callable[['ProcessingContext'], ta.Any]


_MISSING = object()


class ProcessingOption(Abstract):
    pass


class ProcessingContext:
    def __init__(
            self,
            cls: type,
            params: dci.DataclassParams,
            cs: ClassSpec,
            fields_by_name: ta.Mapping[str, dc.Field],
            item_factories: ta.Mapping[ta.Any, ProcessingContextItemFactory],
            *,
            pkg_cfg: NamedPackageConfig = DEFAULT_NAMED_PACKAGE_CONFIG,
            options: ta.Sequence[ProcessingOption] | None = None,
    ) -> None:
        super().__init__()

        self._cls = cls
        self._params = params
        self._cs = cs
        self._fields_by_name = fields_by_name
        self._item_factories = item_factories
        self._pkg_cfg = pkg_cfg

        options_dct: dict[type[ProcessingOption], ProcessingOption] = {}
        for o in options or ():
            check.not_in(type(o), options_dct)
            options_dct[type(o)] = o
        self._options_dct = options_dct

        self._items: dict[ta.Any, ta.Any] = {}

    @property
    def cls(self) -> type:
        return self._cls

    @property
    def params(self) -> dci.DataclassParams:
        return self._params

    @property
    def cs(self) -> ClassSpec:
        return self._cs

    @property
    def pkg_cfg(self) -> NamedPackageConfig:
        return self._pkg_cfg

    @ta.overload
    def __getitem__(self, ty: type[T]) -> T: ...

    @ta.overload
    def __getitem__(self, ty: str) -> ta.Any: ...

    def __getitem__(self, ty: ta.Any) -> ta.Any:
        ret = self._items.get(ty, _MISSING)
        if ret is not _MISSING:
            return ret

        fac = self._item_factories[ty]
        ret = fac(self)
        self._items[ty] = ret
        return ret

    def option(self, ty: type[ProcessingOptionT]) -> ProcessingOptionT | None:
        return ta.cast('ProcessingOptionT | None', self._options_dct.get(ty))


##


class Processor(Abstract):
    def __init__(self, ctx: ProcessingContext) -> None:
        super().__init__()

        self._ctx = ctx

    def check(self) -> None:
        pass

    def process(self, cls: type) -> type:
        return cls
