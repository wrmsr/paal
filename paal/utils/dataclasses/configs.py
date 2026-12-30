"""Per-package dataclass pregen configuration registry (`init_package`, cascading prefix trie)."""
import dataclasses as dc
import threading
import typing as ta

from ..check import check


##


CodegenMode: ta.TypeAlias = ta.Literal['checked', 'trusted']


@dc.dataclass(frozen=True, kw_only=True)
class PackageConfig:
    codegen: bool = False
    codegen_mode: CodegenMode = 'checked'
    codegen_inproc: bool = False

    def __post_init__(self) -> None:
        if self.codegen_mode not in ('checked', 'trusted'):
            raise ValueError(self.codegen_mode)
        check.isinstance(self.codegen, bool)
        check.isinstance(self.codegen_inproc, bool)

    def __init_subclass__(cls, **kwargs: ta.Any) -> None:
        raise TypeError


DEFAULT_PACKAGE_CONFIG = PackageConfig()


##


@dc.dataclass(frozen=True)
class NamedPackageConfig:
    pkg: str | None
    cfg: PackageConfig


DEFAULT_NAMED_PACKAGE_CONFIG = NamedPackageConfig(None, DEFAULT_PACKAGE_CONFIG)


##


@ta.final
class PackageConfigCache:
    """Thread-safe cascading package-prefix trie for dataclass pregen configs."""

    def __init__(self) -> None:
        super().__init__()

        self._lock = threading.Lock()
        self._root = PackageConfigCache._Node('', None)
        self._nodes: dict[str, PackageConfigCache._Node] = {}

    @ta.final
    class _Node:
        def __init__(self, pkg: str, n_cfg: NamedPackageConfig | None) -> None:
            self.pkg = pkg
            self.n_cfg = n_cfg
            self.children: dict[str, PackageConfigCache._Node] = {}

        def __repr__(self) -> str:
            return f'{self.__class__.__name__}(pkg={self.pkg!r}, n_cfg={self.n_cfg!r})'

    def _navigate(self, *parts: str) -> _Node:
        node = self._root
        for i, p in enumerate(parts):
            if (child := node.children.get(p)) is None:
                child_pkg = '.'.join(parts[:i + 1])
                check.not_in(child_pkg, self._nodes)
                child = node.children[p] = self._nodes[child_pkg] = PackageConfigCache._Node(child_pkg, node.n_cfg)
            node = child
        return node

    def put(self, pkg: str, cfg: PackageConfig) -> None:
        n_cfg = NamedPackageConfig(pkg, cfg)
        check.non_empty_str(pkg)
        with self._lock:
            if pkg in self._nodes:
                raise RuntimeError(
                    f'Package config already registered: {pkg!r}. This is usually caused by a failed previous attempt '
                    f'to import the package.',
                )
            parts = pkg.split('.')
            parent = self._navigate(*parts[:-1])
            check.not_in(parts[-1], parent.children)
            parent.children[parts[-1]] = self._nodes[pkg] = PackageConfigCache._Node(pkg, n_cfg)

    def get(self, pkg: str) -> NamedPackageConfig | None:
        if not pkg:
            return None

        try:
            node = self._nodes[pkg]
        except KeyError:
            pass
        else:
            return node.n_cfg

        # Do not cache unconfigured root packages so anonymous/ephemeral modules never pollute the trie.
        parts = pkg.split('.')
        if parts[0] not in self._root.children:
            return None

        with self._lock:
            try:
                node = self._nodes[pkg]
            except KeyError:
                pass
            else:
                return node.n_cfg

            node = self._navigate(*parts)
            return node.n_cfg


PACKAGE_CONFIG_CACHE = PackageConfigCache()


##


def init_package(
        init_globals: ta.MutableMapping[str, ta.Any],
        *,
        codegen: bool = False,
        codegen_mode: CodegenMode = 'checked',
        codegen_inproc: bool = False,
) -> None:
    """Register dataclass processing/pregen configuration for the calling package (cascades to subpackages)."""

    pkg = check.non_empty_str(init_globals['__package__'])
    if init_globals['__name__'] not in (pkg, '__main__'):
        raise NameError('Must call dataclasses.init_package from __init__')

    pkg_cfg = PackageConfig(
        codegen=codegen,
        codegen_mode=codegen_mode,
        codegen_inproc=codegen_inproc,
    )

    PACKAGE_CONFIG_CACHE.put(pkg, pkg_cfg)
