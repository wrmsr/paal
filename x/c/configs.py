"""Decomposed, JSON- and zip-bundlable compiler, linker, and platform configuration dataclasses."""
import json
import os
import typing as ta
import zipfile

from paal.utils import dataclasses as dc
from paal.utils.enum import Enum

from .errors import ConfigError
from .targets import TargetSpec
from .targets import host_target
from .targets import parse_target
from .vfs import DictFs
from .vfs import HostFs
from .vfs import OverlayFs
from .vfs import VirtualFs
from .vfs import ZipFs


##


class OutputKind(Enum):
    EXECUTABLE = 'executable'
    SHARED_LIB = 'shared_lib'
    STATIC_ARCHIVE = 'static_archive'
    OBJECT = 'object'


class CrtMode(Enum):
    BUILTIN_LIBC = 'builtin_libc'
    BUILTIN_SYSCALL = 'builtin_syscall'
    OBJECTS = 'objects'
    NONE = 'none'


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class PreprocessConfig:
    include_dirs: tuple[str, ...] = ()
    quote_include_dirs: tuple[str, ...] = ()
    system_include_dirs: tuple[str, ...] = ()
    defines: tuple[tuple[str, str], ...] = ()
    undefines: tuple[str, ...] = ()
    include_builtin_headers: bool = True
    gnu_compat_shims: bool = False

    def to_json_dict(self) -> dict[str, ta.Any]:
        return {
            'include_dirs': list(self.include_dirs),
            'quote_include_dirs': list(self.quote_include_dirs),
            'system_include_dirs': list(self.system_include_dirs),
            'defines': [[k, v] for k, v in self.defines],
            'undefines': list(self.undefines),
            'include_builtin_headers': self.include_builtin_headers,
            'gnu_compat_shims': self.gnu_compat_shims,
        }

    @classmethod
    def from_json_dict(cls, data: ta.Mapping[str, ta.Any]) -> PreprocessConfig:
        raw_defs = data.get('defines', ())
        defs: list[tuple[str, str]] = []
        if isinstance(raw_defs, ta.Mapping):
            for k, v in raw_defs.items():
                defs.append((str(k), str(v)))
        else:
            for item in raw_defs:
                defs.append((str(item[0]), str(item[1])))
        return cls(
            include_dirs=tuple(str(p) for p in data.get('include_dirs', ())),
            quote_include_dirs=tuple(str(p) for p in data.get('quote_include_dirs', ())),
            system_include_dirs=tuple(str(p) for p in data.get('system_include_dirs', ())),
            defines=tuple(defs),
            undefines=tuple(str(u) for u in data.get('undefines', ())),
            include_builtin_headers=bool(data.get('include_builtin_headers', True)),
            gnu_compat_shims=bool(data.get('gnu_compat_shims', False)),
        )


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class OptimizeConfig:
    level: int = 1
    inline: bool = True
    fold_constants: bool = True
    simplify_cfg: bool = True
    dce: bool = True
    strip_dead_globals: bool = True
    qbe_fast: bool = False

    def to_json_dict(self) -> dict[str, ta.Any]:
        return {
            'level': self.level,
            'inline': self.inline,
            'fold_constants': self.fold_constants,
            'simplify_cfg': self.simplify_cfg,
            'dce': self.dce,
            'strip_dead_globals': self.strip_dead_globals,
            'qbe_fast': self.qbe_fast,
        }

    @classmethod
    def from_json_dict(cls, data: ta.Mapping[str, ta.Any]) -> OptimizeConfig:
        return cls(
            level=int(data.get('level', 1)),
            inline=bool(data.get('inline', True)),
            fold_constants=bool(data.get('fold_constants', True)),
            simplify_cfg=bool(data.get('simplify_cfg', True)),
            dce=bool(data.get('dce', True)),
            strip_dead_globals=bool(data.get('strip_dead_globals', True)),
            qbe_fast=bool(data.get('qbe_fast', False)),
        )


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class CompileConfig:
    target: TargetSpec = dc.field(default_factory=host_target)
    preprocess: PreprocessConfig = dc.field(default_factory=PreprocessConfig)
    optimize: OptimizeConfig = dc.field(default_factory=OptimizeConfig)
    debug_info: bool = False
    frame_pointer: bool = True
    unwind_tables: bool = True
    emit_il_text: bool = False
    emit_asm_text: bool = False


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class LinkConfig:
    target: TargetSpec = dc.field(default_factory=host_target)
    output_kind: OutputKind = OutputKind.EXECUTABLE
    library_dirs: tuple[str, ...] = ()
    libraries: tuple[str, ...] = ('c',)
    entry_symbol: str = '_start'
    main_symbol: str = 'main'
    dynamic_linker: str | None = None
    base_addr: int | None = None
    crt_mode: CrtMode = CrtMode.BUILTIN_LIBC
    extra_objects: tuple[str, ...] = ()
    soname: str | None = None
    allow_undefined: bool = False
    export_dynamic: bool = False

    @property
    def effective_dynamic_linker(self) -> str | None:
        if self.dynamic_linker is not None:
            return self.dynamic_linker
        return self.target.default_dynamic_linker

    @property
    def effective_base_addr(self) -> int:
        if self.base_addr is not None:
            return self.base_addr
        return self.target.default_base_addr

    def to_json_dict(self) -> dict[str, ta.Any]:
        return {
            'output_kind': self.output_kind.value,
            'library_dirs': list(self.library_dirs),
            'libraries': list(self.libraries),
            'entry_symbol': self.entry_symbol,
            'main_symbol': self.main_symbol,
            'dynamic_linker': self.dynamic_linker,
            'base_addr': self.base_addr,
            'crt_mode': self.crt_mode.value,
            'extra_objects': list(self.extra_objects),
            'soname': self.soname,
            'allow_undefined': self.allow_undefined,
            'export_dynamic': self.export_dynamic,
        }

    @classmethod
    def from_json_dict(cls, data: ta.Mapping[str, ta.Any], *, target: TargetSpec) -> LinkConfig:
        return cls(
            target=target,
            output_kind=OutputKind(data.get('output_kind', OutputKind.EXECUTABLE.value)),
            library_dirs=tuple(str(p) for p in data.get('library_dirs', ())),
            libraries=tuple(str(lib) for lib in data.get('libraries', ('c',))),
            entry_symbol=str(data.get('entry_symbol', '_start')),
            main_symbol=str(data.get('main_symbol', 'main')),
            dynamic_linker=data.get('dynamic_linker'),
            base_addr=data.get('base_addr'),
            crt_mode=CrtMode(data.get('crt_mode', CrtMode.BUILTIN_LIBC.value)),
            extra_objects=tuple(str(p) for p in data.get('extra_objects', ())),
            soname=data.get('soname'),
            allow_undefined=bool(data.get('allow_undefined', False)),
            export_dynamic=bool(data.get('export_dynamic', False)),
        )


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class PlatformBundle:
    """
    Portable, self-contained platform description: target ABI, system header search paths, predefined macros, library
    search paths, dynamic linker, and an optional overlaid VirtualFs (e.g. from a zip archive for cross-compilation).
    """

    name: str
    target: TargetSpec
    preprocess: PreprocessConfig = dc.field(default_factory=PreprocessConfig)
    link: LinkConfig | None = None
    overlay_fs: VirtualFs | None = dc.field(default=None, compare=False, repr=False)
    use_host_fs: bool = True

    @property
    def effective_link(self) -> LinkConfig:
        if self.link is not None:
            return self.link
        return LinkConfig(target=self.target)

    def build_vfs(self, *, extra_layers: ta.Sequence[VirtualFs] = ()) -> VirtualFs:
        layers: list[VirtualFs] = list(extra_layers)
        if self.overlay_fs is not None:
            layers.append(self.overlay_fs)
        if self.use_host_fs:
            layers.append(HostFs())
        if len(layers) == 1:
            return layers[0]
        return OverlayFs(layers)

    def to_json_dict(self) -> dict[str, ta.Any]:
        return {
            'schema_version': 1,
            'name': self.name,
            'target': self.target.name,
            'use_host_fs': self.use_host_fs,
            'preprocess': self.preprocess.to_json_dict(),
            'link': self.effective_link.to_json_dict(),
        }

    @classmethod
    def from_json_dict(
            cls,
            data: ta.Mapping[str, ta.Any],
            *,
            overlay_fs: VirtualFs | None = None,
    ) -> PlatformBundle:
        version = int(data.get('schema_version', 1))
        if version != 1:
            raise ConfigError(f'unsupported platform bundle schema_version: {version}')
        target = parse_target(str(data['target']))
        return cls(
            name=str(data.get('name', target.name)),
            target=target,
            preprocess=PreprocessConfig.from_json_dict(data.get('preprocess', {})),
            link=LinkConfig.from_json_dict(data.get('link', {}), target=target),
            overlay_fs=overlay_fs,
            use_host_fs=bool(data.get('use_host_fs', True)),
        )


BUNDLE_MANIFEST_NAME = 'platform.json'
BUNDLE_OVERLAY_PREFIX = 'overlay/'


def save_platform_bundle(
        bundle: PlatformBundle,
        path: str,
        *,
        overlay_files: ta.Mapping[str, bytes | str] | None = None,
) -> None:
    """Save a PlatformBundle either as a standalone JSON file or as a `.zip` containing `platform.json` + overlay."""

    manifest = json.dumps(bundle.to_json_dict(), indent=2, sort_keys=True) + '\n'
    if path.endswith('.zip'):
        with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(BUNDLE_MANIFEST_NAME, manifest)
            if overlay_files:
                for rel, content in sorted(overlay_files.items()):
                    clean = rel.lstrip('/')
                    raw = content.encode('utf-8') if isinstance(content, str) else content
                    zf.writestr(BUNDLE_OVERLAY_PREFIX + clean, raw)
        return

    with open(path, 'w', encoding='utf-8') as f:
        f.write(manifest)


def load_platform_bundle(path: str) -> PlatformBundle:
    """Load a PlatformBundle from a `.json` file or a `.zip` archive (manifest + overlaid VFS)."""

    if not os.path.isfile(path):
        raise ConfigError(f'platform bundle not found: {path!r}')

    if path.endswith('.zip') or zipfile.is_zipfile(path):
        zf = zipfile.ZipFile(path, 'r')
        try:
            raw = zf.read(BUNDLE_MANIFEST_NAME)
        except KeyError:
            zf.close()
            raise ConfigError(f'zip bundle missing {BUNDLE_MANIFEST_NAME!r}: {path!r}') from None
        data = json.loads(raw.decode('utf-8'))
        # Snapshot overlay files into DictFs so the ZipFile handle closes cleanly (no leaked open FDs).
        zip_fs = ZipFs(zf, archive_prefix=BUNDLE_OVERLAY_PREFIX, mount_root='/')
        files: dict[str, bytes] = {}
        for info in zf.infolist():
            if not info.filename.startswith(BUNDLE_OVERLAY_PREFIX) or info.filename.endswith('/'):
                continue
            vpath = '/' + info.filename[len(BUNDLE_OVERLAY_PREFIX):]
            files[vpath] = zip_fs.read_bytes(vpath)
        zf.close()
        return PlatformBundle.from_json_dict(data, overlay_fs=DictFs(files))

    with open(path, encoding='utf-8') as f:
        data = json.loads(f.read())
    return PlatformBundle.from_json_dict(data)
