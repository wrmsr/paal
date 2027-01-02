"""Decomposed, JSON- and zip-bundlable compiler, linker, and platform configuration dataclasses."""
import json
import os
import typing as ta
import zipfile

from ...utils import dataclasses as dc
from ...utils import marshal as msh
from ...utils.enum import Enum
from .errors import ConfigError
from .targets import TargetSpec
from .targets import host_target
from .vfs import DictFs
from .vfs import HostFs
from .vfs import OverlayFs
from .vfs import VirtualFs
from .vfs import ZipFs


##


@msh.set_marshal_via(msh.EnumMarshalerFactory(msh.EnumMode.VALUE))
@msh.set_unmarshal_via(msh.EnumUnmarshalerFactory(msh.EnumMode.VALUE))
class OutputKind(Enum):
    EXECUTABLE = 'executable'
    SHARED_LIB = 'shared_lib'
    STATIC_ARCHIVE = 'static_archive'
    OBJECT = 'object'


@msh.set_marshal_via(msh.EnumMarshalerFactory(msh.EnumMode.VALUE))
@msh.set_unmarshal_via(msh.EnumUnmarshalerFactory(msh.EnumMode.VALUE))
class CrtMode(Enum):
    BUILTIN_LIBC = 'builtin_libc'
    BUILTIN_SYSCALL = 'builtin_syscall'
    OBJECTS = 'objects'
    NONE = 'none'


@msh.set_marshal_via(msh.EnumMarshalerFactory(msh.EnumMode.VALUE))
@msh.set_unmarshal_via(msh.EnumUnmarshalerFactory(msh.EnumMode.VALUE))
class SymbolVisibility(Enum):
    DEFAULT = 'default'
    HIDDEN = 'hidden'


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class PreprocessConfig:
    include_dirs: tuple[str, ...] = ()
    quote_include_dirs: tuple[str, ...] = ()
    system_include_dirs: tuple[str, ...] = ()
    prelude_includes: tuple[str, ...] = ()
    defines: tuple[tuple[str, str], ...] = ()
    undefines: tuple[str, ...] = ()
    include_builtin_headers: bool = True
    gnu_compat_shims: bool = False


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class OptimizeConfig:
    level: int = 1
    inline: bool = True
    fold_constants: bool = True
    simplify_cfg: bool = True
    rotate_loops: bool = True
    unroll: bool = False
    dce: bool = True
    strip_dead_globals: bool = True
    expand_libc_builtins: bool = True
    disabled_builtins: frozenset[str] = frozenset()
    qbe_fast: bool = False
    vectorize: bool = False
    vectorize_fast_math: bool = False
    lto: bool = False


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class CompileConfig:
    target: TargetSpec = dc.field(default_factory=host_target)
    preprocess: PreprocessConfig = dc.field(default_factory=PreprocessConfig)
    optimize: OptimizeConfig = dc.field(default_factory=OptimizeConfig)
    default_visibility: SymbolVisibility = SymbolVisibility.DEFAULT
    debug_info: bool = False
    frame_pointer: bool = True
    unwind_tables: bool = True
    pic: bool = False
    freestanding: bool = False
    target_cpu_caps: int = 0
    emit_il_text: bool = False
    emit_asm_text: bool = False


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class LinkConfig:
    target: TargetSpec = dc.field(default_factory=host_target)
    output_kind: OutputKind = OutputKind.EXECUTABLE
    library_dirs: tuple[str, ...] = ()
    runtime_library_dirs: tuple[str, ...] = ()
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
    overlay_fs: VirtualFs | None = (
        dc.field(default=None, compare=False, repr=False)
        | msh.dc_field_options(no_marshal=True, no_unmarshal=True)
    )
    use_host_fs: bool = True
    schema_version: int = 1

    def __post_init__(self) -> None:
        if self.schema_version != 1:
            raise ConfigError(f'unsupported platform bundle schema_version: {self.schema_version}')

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


BUNDLE_MANIFEST_NAME = 'platform.json'
BUNDLE_OVERLAY_PREFIX = 'overlay/'


def save_platform_bundle(
        bundle: PlatformBundle,
        path: str,
        *,
        overlay_files: ta.Mapping[str, bytes | str] | None = None,
) -> None:
    """Save a PlatformBundle either as a standalone JSON file or as a `.zip` containing `platform.json` + overlay."""

    manifest = json.dumps(msh.marshal(bundle, PlatformBundle), indent=2, sort_keys=True) + '\n'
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
        return dc.replace(msh.unmarshal(data, PlatformBundle), overlay_fs=DictFs(files))

    with open(path, encoding='utf-8') as f:
        data = json.loads(f.read())
    return msh.unmarshal(data, PlatformBundle)
