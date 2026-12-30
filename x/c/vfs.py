"""Virtual filesystem abstractions for hermetic preprocessing, sysroot overlays, and zip platform bundles."""
import abc
import os
import posixpath
import typing as ta
import zipfile

from paal.utils.abstract import Abstract


##


def normalize_vpath(path: str) -> str:
    """Normalize a POSIX-style path for virtual filesystem lookups."""

    norm = posixpath.normpath(path.replace('\\', '/'))
    return norm


class VirtualFs(Abstract):
    """Read-only filesystem interface used by the preprocessor, bundle loader, and linker."""

    @abc.abstractmethod
    def exists(self, path: str) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def is_file(self, path: str) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def is_dir(self, path: str) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def read_bytes(self, path: str) -> bytes:
        raise NotImplementedError

    def read_text(self, path: str, *, encoding: str = 'utf-8') -> str:
        return self.read_bytes(path).decode(encoding, errors='replace')


class HostFs(VirtualFs):
    """Direct read-only view of the host OS filesystem."""

    def exists(self, path: str) -> bool:
        return os.path.exists(path)

    def is_file(self, path: str) -> bool:
        return os.path.isfile(path)

    def is_dir(self, path: str) -> bool:
        return os.path.isdir(path)

    def read_bytes(self, path: str) -> bytes:
        with open(path, 'rb') as f:
            return f.read()


class DictFs(VirtualFs):
    """In-memory virtual filesystem mapping normalized paths to raw bytes."""

    def __init__(self, files: ta.Mapping[str, bytes | str] | None = None) -> None:
        super().__init__()

        self._files: dict[str, bytes] = {}
        self._dirs: set[str] = {'/'}
        if files:
            for k, v in files.items():
                self.add(k, v)

    def add(self, path: str, content: bytes | str) -> None:
        norm = normalize_vpath(path)
        raw = content.encode('utf-8') if isinstance(content, str) else content
        self._files[norm] = raw
        cur = posixpath.dirname(norm)
        while cur and cur not in self._dirs:
            self._dirs.add(cur)
            nxt = posixpath.dirname(cur)
            if nxt == cur:
                break
            cur = nxt

    def files(self) -> ta.Mapping[str, bytes]:
        return dict(self._files)

    def exists(self, path: str) -> bool:
        norm = normalize_vpath(path)
        return norm in self._files or norm in self._dirs

    def is_file(self, path: str) -> bool:
        return normalize_vpath(path) in self._files

    def is_dir(self, path: str) -> bool:
        return normalize_vpath(path) in self._dirs

    def read_bytes(self, path: str) -> bytes:
        norm = normalize_vpath(path)
        try:
            return self._files[norm]
        except KeyError:
            raise FileNotFoundError(norm) from None


class ZipFs(VirtualFs):
    """Read-only virtual filesystem backed by a zip archive, mounted at `mount_prefix`."""

    def __init__(
            self,
            zf: zipfile.ZipFile,
            *,
            archive_prefix: str = 'overlay/',
            mount_root: str = '/',
    ) -> None:
        super().__init__()

        self._zf = zf
        self._entries: dict[str, str] = {}
        self._dirs: set[str] = {normalize_vpath(mount_root)}

        pref = archive_prefix.lstrip('/')
        if pref and not pref.endswith('/'):
            pref += '/'

        for info in zf.infolist():
            name = info.filename
            if pref and not name.startswith(pref):
                continue
            rel = name[len(pref):] if pref else name
            if not rel or rel.endswith('/'):
                continue
            vpath = normalize_vpath(posixpath.join(mount_root, rel))
            self._entries[vpath] = name
            cur = posixpath.dirname(vpath)
            while cur and cur not in self._dirs:
                self._dirs.add(cur)
                nxt = posixpath.dirname(cur)
                if nxt == cur:
                    break
                cur = nxt

    def exists(self, path: str) -> bool:
        norm = normalize_vpath(path)
        return norm in self._entries or norm in self._dirs

    def is_file(self, path: str) -> bool:
        return normalize_vpath(path) in self._entries

    def is_dir(self, path: str) -> bool:
        return normalize_vpath(path) in self._dirs

    def read_bytes(self, path: str) -> bytes:
        norm = normalize_vpath(path)
        member = self._entries.get(norm)
        if member is None:
            raise FileNotFoundError(norm)
        return self._zf.read(member)


class OverlayFs(VirtualFs):
    """Layered virtual filesystem: earlier layers shadow later layers."""

    def __init__(self, layers: ta.Sequence[VirtualFs]) -> None:
        super().__init__()

        self._layers = tuple(layers)

    @property
    def layers(self) -> ta.Sequence[VirtualFs]:
        return self._layers

    def exists(self, path: str) -> bool:
        return any(layer.exists(path) for layer in self._layers)

    def is_file(self, path: str) -> bool:
        return any(layer.is_file(path) for layer in self._layers)

    def is_dir(self, path: str) -> bool:
        return any(layer.is_dir(path) for layer in self._layers)

    def read_bytes(self, path: str) -> bytes:
        for layer in self._layers:
            if layer.is_file(path):
                return layer.read_bytes(path)
        raise FileNotFoundError(path)
