import threading
import typing as ta

from .base import Manifest
from .loading import LoadedManifest
from .loading import ManifestLoader


T = ta.TypeVar('T', bound=Manifest)


##


_GLOBAL_LOCK = threading.Lock()
_GLOBAL_LOADER: ManifestLoader | None = None


def global_manifest_loader() -> ManifestLoader:
    global _GLOBAL_LOADER
    if (loader := _GLOBAL_LOADER) is not None:
        return loader
    with _GLOBAL_LOCK:
        if (loader := _GLOBAL_LOADER) is None:
            loader = _GLOBAL_LOADER = ManifestLoader()
        return loader


def or_global_manifest_loader(loader: ManifestLoader | None = None) -> ManifestLoader:
    return loader if loader is not None else global_manifest_loader()


def load_manifests(
        *,
        cls: type[Manifest] | None = None,
        classes: ta.Collection[type[Manifest]] | None = None,
        loader: ManifestLoader | None = None,
) -> tuple[LoadedManifest, ...]:
    return or_global_manifest_loader(loader).load(cls=cls, classes=classes)


@ta.overload
def load_manifest_values(cls: type[T], *, loader: ManifestLoader | None = None) -> tuple[T, ...]: ...


@ta.overload
def load_manifest_values(cls: None = None, *, loader: ManifestLoader | None = None) -> tuple[Manifest, ...]: ...


def load_manifest_values(
        cls: type[T] | None = None,
        *,
        loader: ManifestLoader | None = None,
) -> tuple[ta.Any, ...]:
    return or_global_manifest_loader(loader).load_values(cls)
