import dataclasses as dc
import json
import threading
import typing as ta
lazy import importlib.resources as _importlib_resources

from .base import Manifest
from .errors import ManifestClassKeyError
from .errors import ManifestLoadError
from .paths import MANIFESTS_FILE_NAME
from .paths import from_root_relative
from .paths import import_class_from_path
from .paths import root_package_name
from .paths import to_root_relative
from .serde import instantiate_manifest_value
from .types import RawManifest


T = ta.TypeVar('T', bound=Manifest)

type ManifestValueInstantiator = ta.Callable[[type[ta.Any], ta.Mapping[str, ta.Any]], ta.Any]


##


_UNSET: ta.Final = object()


@ta.final
class LoadedManifest:
    """
    Lazy handle to a single manifest entry loaded from `.manifests.json`.

    Constructing `LoadedManifest` imports nothing; calling `.value()` lazily imports the manifest class (once) and
    instantiates + caches the manifest dataclass value without importing the originating module.
    """

    __slots__ = (
        '_loader',
        '_raw',
        '_module',
        '_cls_key',
        '_value',
    )

    def __init__(
            self,
            loader: ManifestLoader,
            raw: RawManifest,
            *,
            module: str,
            cls_key: str,
    ) -> None:
        super().__init__()

        self._loader = loader
        self._raw = raw
        self._module = module
        self._cls_key = cls_key
        self._value: ta.Any = _UNSET

    def __repr__(self) -> str:
        return (
            f'{self.__class__.__name__}('
            f'module={self._module!r}, '
            f'line={self._raw.line!r}, '
            f'cls_key={self._cls_key!r}'
            f')'
        )

    @property
    def loader(self) -> ManifestLoader:
        return self._loader

    @property
    def raw(self) -> RawManifest:
        return self._raw

    @property
    def module(self) -> str:
        return self._module

    @property
    def line(self) -> int:
        return self._raw.line

    @property
    def cls_key(self) -> str:
        return self._cls_key

    def value(self) -> Manifest:
        if (val := self._value) is not _UNSET:
            return val
        return self._loader._instantiate_loaded(self)  # noqa: SLF001


##


@ta.final
class ManifestLoader:
    """
    Thread-safe, fine-grained lazy manifest loader for a single root package's `.manifests.json`.

    Laziness guarantees:
     - Constructing `ManifestLoader` does not read `.manifests.json` or import anything.
     - First query reads & indexes `.manifests.json` by canonical class key without importing any manifest classes or
       originating modules.
     - Querying for a specific manifest class only resolves entries with that class key and never imports unrelated
       manifest classes or any annotated target modules.
    """

    def __init__(
            self,
            *,
            root_package: str | None = None,
            raw_manifests: ta.Sequence[RawManifest] | None = None,
            json_text: str | None = None,
            file_path: str | None = None,
            value_instantiator: ManifestValueInstantiator | None = None,
    ) -> None:
        super().__init__()

        provided = sum(x is not None for x in (raw_manifests, json_text, file_path))
        if provided > 1:
            raise ValueError('Specify at most one of raw_manifests, json_text, or file_path')

        self._root_package = root_package if root_package is not None else root_package_name()
        self._raw_manifests_arg = tuple(raw_manifests) if raw_manifests is not None else None
        self._json_text_arg = json_text
        self._file_path_arg = file_path
        self._value_instantiator = value_instantiator or instantiate_manifest_value

        self._lock = threading.RLock()
        self._loaded: tuple[LoadedManifest, ...] | None = None
        self._by_cls_key: dict[str, tuple[LoadedManifest, ...]] = {}
        self._loaded_classes: dict[str, type[Manifest]] = {}

    @classmethod
    def from_raw_manifests(
            cls,
            raw_manifests: ta.Sequence[RawManifest],
            *,
            root_package: str | None = None,
            value_instantiator: ManifestValueInstantiator | None = None,
    ) -> ManifestLoader:
        return cls(
            root_package=root_package,
            raw_manifests=raw_manifests,
            value_instantiator=value_instantiator,
        )

    @classmethod
    def from_json_text(
            cls,
            json_text: str,
            *,
            root_package: str | None = None,
            value_instantiator: ManifestValueInstantiator | None = None,
    ) -> ManifestLoader:
        return cls(
            root_package=root_package,
            json_text=json_text,
            value_instantiator=value_instantiator,
        )

    @classmethod
    def from_file(
            cls,
            file_path: str,
            *,
            root_package: str | None = None,
            value_instantiator: ManifestValueInstantiator | None = None,
    ) -> ManifestLoader:
        return cls(
            root_package=root_package,
            file_path=file_path,
            value_instantiator=value_instantiator,
        )

    @property
    def root_package(self) -> str:
        return self._root_package

    #

    def get_class_key(self, cls: type) -> str:
        if not (isinstance(cls, type) and dc.is_dataclass(cls) and issubclass(cls, Manifest)):
            raise TypeError(f'Manifest class must be a dataclass subclass of Manifest: {cls!r}')
        full = f'{cls.__module__}.{cls.__qualname__}'
        return to_root_relative(full, root_package=self._root_package)

    def _canonical_cls_key(self, stored_cls: str) -> str:
        full = from_root_relative(stored_cls, root_package=self._root_package)
        return to_root_relative(full, root_package=self._root_package)

    def _read_raw_manifests(self) -> tuple[RawManifest, ...]:
        if self._raw_manifests_arg is not None:
            return self._raw_manifests_arg

        text: str | None
        if self._json_text_arg is not None:
            text = self._json_text_arg
        elif self._file_path_arg is not None:
            with open(self._file_path_arg, encoding='utf-8') as f:
                text = f.read()
        else:
            res = _importlib_resources.files(self._root_package).joinpath(MANIFESTS_FILE_NAME)
            if not res.is_file():
                return ()
            text = res.read_text('utf-8')

        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise ManifestLoadError(f'Invalid JSON in {MANIFESTS_FILE_NAME}: {e}') from e

        if not isinstance(data, list):
            raise ManifestLoadError(f'Expected JSON array in {MANIFESTS_FILE_NAME}, got {type(data).__name__}')

        out: list[RawManifest] = []
        for entry in data:
            if not isinstance(entry, dict):
                raise ManifestLoadError(f'Expected JSON object entry in {MANIFESTS_FILE_NAME}, got {entry!r}')
            out.append(RawManifest(
                module=entry['module'],
                line=entry['line'],
                cls=entry['cls'],
                value=entry['value'],
            ))
        return tuple(out)

    def _ensure_loaded(self) -> tuple[LoadedManifest, ...]:
        if (loaded := self._loaded) is not None:
            return loaded

        with self._lock:
            if (loaded := self._loaded) is not None:
                return loaded

            raws = self._read_raw_manifests()
            entries: list[LoadedManifest] = []
            by_key: dict[str, list[LoadedManifest]] = {}
            for raw in raws:
                full_mod = from_root_relative(raw.module, root_package=self._root_package)
                cls_key = self._canonical_cls_key(raw.cls)
                lm = LoadedManifest(self, raw, module=full_mod, cls_key=cls_key)
                entries.append(lm)
                by_key.setdefault(cls_key, []).append(lm)

            frozen_by_key = {k: tuple(v) for k, v in by_key.items()}
            frozen_entries = tuple(entries)
            # Populate index before publishing `_loaded` so lock-free readers never observe an incomplete index.
            self._by_cls_key = frozen_by_key
            self._loaded = frozen_entries
            return frozen_entries

    def _load_class(self, cls_key: str) -> type[Manifest]:
        if (cls := self._loaded_classes.get(cls_key)) is not None:
            return cls

        with self._lock:
            if (cls := self._loaded_classes.get(cls_key)) is not None:
                return cls

            full = from_root_relative(cls_key, root_package=self._root_package)
            loaded = import_class_from_path(full)
            if not (dc.is_dataclass(loaded) and issubclass(loaded, Manifest)):
                raise ManifestClassKeyError(f'Resolved class {loaded!r} is not a Manifest dataclass')
            self._loaded_classes[cls_key] = loaded
            return loaded

    def _instantiate_loaded(self, lm: LoadedManifest) -> Manifest:
        if (val := lm._value) is not _UNSET:  # noqa: SLF001
            return val

        with self._lock:
            if (val := lm._value) is not _UNSET:  # noqa: SLF001
                return val

            cls = self._load_class(lm.cls_key)
            payload = dict(lm.raw.value)
            payload['module'] = lm.module
            val = self._value_instantiator(cls, payload)
            if not isinstance(val, cls):
                raise ManifestLoadError(f'Expected instance of {cls!r}, got {val!r}')
            lm._value = val  # noqa: SLF001
            return val

    #

    def load(
            self,
            *,
            cls: type[Manifest] | None = None,
            classes: ta.Collection[type[Manifest]] | None = None,
    ) -> tuple[LoadedManifest, ...]:
        """Return matching `LoadedManifest` handles without instantiating values or importing unrelated classes."""

        if cls is not None and classes is not None:
            raise ValueError('Must not specify both cls and classes')

        loaded = self._ensure_loaded()

        if cls is not None:
            ck = self.get_class_key(cls)
            # Pre-seed `_loaded_classes` with the caller-supplied class object so `_load_class` doesn't re-resolve it.
            if ck not in self._loaded_classes:
                with self._lock:
                    self._loaded_classes.setdefault(ck, cls)
            return self._by_cls_key.get(ck, ())

        if classes is not None:
            if isinstance(classes, type):
                raise TypeError('classes must be a collection of manifest classes, not a single class')
            out: list[LoadedManifest] = []
            seen: set[str] = set()
            for c in classes:
                ck = self.get_class_key(c)
                if ck in seen:
                    continue
                seen.add(ck)
                if ck not in self._loaded_classes:
                    with self._lock:
                        self._loaded_classes.setdefault(ck, c)
                out.extend(self._by_cls_key.get(ck, ()))
            return tuple(out)

        return loaded

    @ta.overload
    def load_values(self, cls: type[T]) -> tuple[T, ...]: ...

    @ta.overload
    def load_values(self, cls: None = None) -> tuple[Manifest, ...]: ...

    def load_values(self, cls: type[T] | None = None) -> tuple[ta.Any, ...]:
        """Return instantiated manifest values, optionally filtered to a single manifest class `cls`."""

        if cls is not None:
            return tuple(lm.value() for lm in self.load(cls=cls))
        return tuple(lm.value() for lm in self.load())
