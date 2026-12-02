"""
Atomic, crash-safe, concurrent-process-safe local disk cache for HIR artifacts and symbolic profiles.

Directory layout:
    <root>/<epoch>/
        code/<hh>/<code_key_hex>.pcc       # Multi-variant CachedArtifact container (CRC32 + optional zlib)
        prof/<hh>/<code_key_hex>.pprof     # Symbolic ProfileStore blob (CRC32 + optional zlib)

Concurrency & durability guarantees:
- Readers are 100% lock-free: every file is written to a unique temp path `<dest>.tmp.<pid>.<tid>.<seq>`,
  flushed, and published atomically via `os.replace`.
- Corrupt, truncated, or wrong-epoch files are ignored cleanly (returning empty results, never crashing).
- Epoch directories provide instant cache-busting whenever CPython, `_rt.so`, or `paal` sources change.
"""
import os
import threading

from .artifact import ArtifactFormatError
from .artifact import CachedArtifact
from .artifact import decode_variants
from .artifact import encode_variants
from .epoch import current_epoch


##


class DiskCacheStore:
    """Content-addressed local disk cache namespaced by compiler/runtime epoch."""

    def __init__(
            self,
            root: str,
            *,
            epoch: str | None = None,
            compress: bool = True,
            max_variants: int = 4,
            fsync: bool = False,
    ) -> None:
        super().__init__()

        self._root = os.path.abspath(root)
        self._epoch = epoch if epoch is not None else current_epoch()
        self._compress = compress
        self._max_variants = max_variants
        self._fsync = fsync
        self._seq = 0
        self._seq_lock = threading.Lock()
        self._code_dir = os.path.join(self._root, self._epoch, 'code')
        self._prof_dir = os.path.join(self._root, self._epoch, 'prof')

    @property
    def root(self) -> str:
        return self._root

    @property
    def epoch(self) -> str:
        return self._epoch

    @property
    def epoch_dir(self) -> str:
        return os.path.join(self._root, self._epoch)

    def code_path(self, key_hex: str) -> str:
        return os.path.join(self._code_dir, key_hex[:2], f'{key_hex}.pcc')

    def profile_path(self, key_hex: str) -> str:
        return os.path.join(self._prof_dir, key_hex[:2], f'{key_hex}.pprof')

    def _next_seq(self) -> int:
        with self._seq_lock:
            self._seq += 1
            return self._seq

    def _atomic_write(self, dest: str, data: bytes) -> None:
        parent = os.path.dirname(dest)
        os.makedirs(parent, exist_ok=True)
        tmp = f'{dest}.tmp.{os.getpid()}.{threading.get_ident()}.{self._next_seq()}'
        try:
            with open(tmp, 'wb') as f:
                f.write(data)
                f.flush()
                if self._fsync:
                    os.fsync(f.fileno())

            os.replace(tmp, dest)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass

            raise

    def load_variants(self, key_hex: str) -> tuple[CachedArtifact, ...]:
        """Read all cached variants for `key_hex`. Returns `()` on miss or any corruption."""

        path = self.code_path(key_hex)
        try:
            with open(path, 'rb') as f:
                raw = f.read()
        except OSError:
            return ()

        try:
            variants = decode_variants(raw)
        except ArtifactFormatError:
            return ()

        return tuple(v for v in variants if v.epoch == self._epoch)

    def save_artifact(self, artifact: CachedArtifact) -> str:
        """Atomically persist `artifact` under its `code_digest` key, merging multi-variant entries."""

        key_hex = artifact.code_digest.hex()
        existing = list(self.load_variants(key_hex))
        # Replace any prior variant with the same `VariantSpec` and `watch_dicts_refs`, keep distinct ones up to cap.
        merged: list[CachedArtifact] = [artifact]
        for prev in existing:
            if prev.variant == artifact.variant and prev.watch_dicts_refs == artifact.watch_dicts_refs:
                continue
            if len(merged) >= self._max_variants:
                break
            merged.append(prev)

        blob = encode_variants(merged, compress=self._compress)
        dest = self.code_path(key_hex)
        self._atomic_write(dest, blob)
        return dest

    def load_profile_bytes(self, key_hex: str) -> bytes | None:
        """Read raw persisted profile bytes for `key_hex`, or `None` on miss."""

        path = self.profile_path(key_hex)
        try:
            with open(path, 'rb') as f:
                return f.read()
        except OSError:
            return None

    def save_profile_bytes(self, key_hex: str, data: bytes) -> str:
        """Atomically persist serialized profile bytes for `key_hex`."""

        dest = self.profile_path(key_hex)
        self._atomic_write(dest, data)
        return dest

    def list_code_keys(self) -> list[str]:
        """Return all cached `code_key_hex` strings in the current epoch directory."""

        out: list[str] = []
        if not os.path.isdir(self._code_dir):
            return out

        for sub in sorted(os.listdir(self._code_dir)):
            spath = os.path.join(self._code_dir, sub)
            if not os.path.isdir(spath):
                continue

            for fn in sorted(os.listdir(spath)):
                if fn.endswith('.pcc'):
                    out.append(fn[:-4])

        return out

    def disk_usage(self) -> dict[str, int]:
        """Count files and total bytes stored for the current epoch."""

        code_files = code_bytes = prof_files = prof_bytes = 0
        for kind, root in (('code', self._code_dir), ('prof', self._prof_dir)):
            if not os.path.isdir(root):
                continue

            for dp, _, fns in os.walk(root):
                for fn in fns:
                    if fn.endswith(('.pcc', '.pprof')):
                        try:
                            sz = os.path.getsize(os.path.join(dp, fn))
                        except OSError:
                            continue

                        if kind == 'code':
                            code_files += 1
                            code_bytes += sz
                        else:
                            prof_files += 1
                            prof_bytes += sz

        return {
            'code_files': code_files,
            'code_bytes': code_bytes,
            'profile_files': prof_files,
            'profile_bytes': prof_bytes,
            'total_bytes': code_bytes + prof_bytes,
        }

    def clear_epoch(self) -> None:
        """Remove all cached files in the current epoch directory."""

        import shutil  # noqa: PLC0415

        if os.path.isdir(self.epoch_dir):
            shutil.rmtree(self.epoch_dir, ignore_errors=True)

    def prune_stale_epochs(self, *, keep_epochs: tuple[str, ...] = ()) -> dict[str, int]:
        """
        Remove stale epoch subdirectories under `self.root` (anything other than `self.epoch` and `keep_epochs`
        that looks like a codecache epoch dir — 16-hex name or contains `code/`/`prof/`).
        """

        import shutil  # noqa: PLC0415

        keep = {self._epoch, *keep_epochs}
        removed_dirs = 0
        removed_bytes = 0
        if not os.path.isdir(self._root):
            return {'removed_epochs': 0, 'removed_bytes': 0}
        hex_chars = frozenset('0123456789abcdef')
        for entry in os.scandir(self._root):
            if not entry.is_dir(follow_symlinks=False):
                continue
            name = entry.name
            if name in keep:
                continue
            is_epoch_dir = (
                (len(name) == 16 and all(ch in hex_chars for ch in name)) or
                os.path.isdir(os.path.join(entry.path, 'code')) or
                os.path.isdir(os.path.join(entry.path, 'prof'))
            )
            if not is_epoch_dir:
                continue

            for dp, _, fns in os.walk(entry.path):
                for fn in fns:
                    try:
                        removed_bytes += os.path.getsize(os.path.join(dp, fn))
                    except OSError:
                        pass

            shutil.rmtree(entry.path, ignore_errors=True)
            removed_dirs += 1

        return {'removed_epochs': removed_dirs, 'removed_bytes': removed_bytes}

    def enforce_max_bytes(self, max_bytes: int) -> dict[str, int]:
        """
        Evict oldest `.pcc` / `.pprof` files (by `st_mtime`) in the current epoch until total size is `<= max_bytes`.
        Safe under concurrent readers (`os.unlink` on POSIX lets open readers finish cleanly).
        """

        if max_bytes < 0:
            raise ValueError('max_bytes must be >= 0')
        entries: list[tuple[float, int, str]] = []
        total = 0
        for root in (self._code_dir, self._prof_dir):
            if not os.path.isdir(root):
                continue

            for dp, _, fns in os.walk(root):
                for fn in fns:
                    if not fn.endswith(('.pcc', '.pprof')):
                        continue
                    path = os.path.join(dp, fn)
                    try:
                        st = os.stat(path)
                    except OSError:
                        continue

                    entries.append((st.st_mtime, st.st_size, path))
                    total += st.st_size

        if total <= max_bytes:
            return {'removed_files': 0, 'removed_bytes': 0, 'remaining_bytes': total}
        entries.sort(key=lambda t: t[0])
        removed_files = 0
        removed_bytes = 0
        for _mtime, sz, path in entries:
            if total <= max_bytes:
                break

            try:
                os.unlink(path)
            except OSError:
                continue

            total -= sz
            removed_files += 1
            removed_bytes += sz

        return {'removed_files': removed_files, 'removed_bytes': removed_bytes, 'remaining_bytes': total}
