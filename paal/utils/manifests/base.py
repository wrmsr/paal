import dataclasses as dc
import types
import typing as ta
lazy import importlib

from ..abstract import Abstract
from .paths import resolve_manifest_path


NameAliasesManifestT = ta.TypeVar('NameAliasesManifestT', bound='NameAliasesManifest')


##


@dc.dataclass(frozen=True)
class Manifest(Abstract):
    """
    Base class for all manifests. Always carries the originating `module` as a keyword-only field so subclasses remain
    free to define positional fields.
    """

    module: str = dc.field(kw_only=True)

    def import_module(self) -> types.ModuleType:
        return importlib.import_module(self.module)

    def resolve_path(self, path: str) -> str:
        """Resolve a `'$.'` root-relative, `'.'`/`'..'` module-relative, or absolute dotted path."""

        root_package = self.module.split('.', 1)[0]
        package = self.module.rsplit('.', 1)[0] if '.' in self.module else self.module
        return resolve_manifest_path(path, package=package, root_package=root_package)

    def prepare_for_manifest_gen(self, *, package: str, root_package: str) -> ta.Self:
        """Optional hook called during manifest generation with the exact source `package` and `root_package`."""

        return self


@dc.dataclass(frozen=True)
class AttrManifest(Manifest, Abstract):
    """Base class for manifests attached to a top-level attribute (class, function, variable, or type alias)."""

    attr: str = dc.field(kw_only=True)

    @property
    def fqcn(self) -> str:
        return f'{self.module}.{self.attr}'

    def resolve(self) -> ta.Any:
        return getattr(self.import_module(), self.attr)


##


@dc.dataclass(frozen=True)
class NameAliasesManifest(Abstract):
    """Reusable mixin for manifests identified by a primary `name` and optional `aliases`."""

    name: str
    aliases: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        aliases: ta.Any = self.aliases
        if aliases is not None and not isinstance(aliases, tuple):
            if isinstance(aliases, str):
                raise TypeError(f'aliases must not be a str: {aliases!r}')
            object.__setattr__(self, 'aliases', tuple(aliases))

    @classmethod
    def build_name_dict(cls, objs: ta.Iterable[NameAliasesManifestT]) -> dict[str, NameAliasesManifestT]:
        dct: dict[str, NameAliasesManifestT] = {}
        for o in objs:
            for n in (o.name, *(o.aliases or ())):
                if n in dct:
                    raise KeyError(n)
                dct[n] = o
        return dct
