"""
Isolated GCC / Clang command-line adapter translating legacy compiler/linker flags into `paal.tools.c`'s structured
configs.

This module is strictly an outer boundary adapter: nothing in the compiler core imports it, and none of GCC/Clang's
flag conventions leak into `configs.py` or downstream compiler/linker passes.
"""
import os
import re
import shlex
import typing as ta

from ...asm.arches import Arch
from ...targets import CPU_CAP_AMD64_AVX2
from ...targets import CPU_CAP_AMD64_POPCNT
from ...targets import host_cpu_caps
from ...utils import dataclasses as dc
from ...utils.enum import Enum
from .configs import CompileConfig
from .configs import CrtMode
from .configs import LinkConfig
from .configs import OptimizeConfig
from .configs import OutputKind
from .configs import PlatformBundle
from .configs import PreprocessConfig
from .configs import SymbolVisibility
from .errors import ConfigError
from .targets import TargetOs
from .targets import TargetSpec
from .targets import host_target
from .targets import parse_target
from .targets import target_darwin_amd64
from .targets import target_darwin_arm64
from .targets import target_linux_amd64
from .targets import target_linux_arm64
from .vfs import HostFs
from .vfs import VirtualFs


##


class DriverAction(Enum):
    """High-level driver pipeline stage requested by a GCC/Clang invocation."""

    PREPROCESS = 'preprocess'
    COMPILE_ASM = 'compile_asm'
    COMPILE_OBJ = 'compile_obj'
    LINK = 'link'
    BUILD = 'build'


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class ParsedCommand:
    """Structured result of parsing a GCC/Clang command line into clean `paal.tools.c` configuration objects."""

    action: DriverAction
    compile_config: CompileConfig
    link_config: LinkConfig
    output_path: str | None = None
    source_files: tuple[str, ...] = ()
    asm_files: tuple[str, ...] = ()
    object_files: tuple[str, ...] = ()
    archive_files: tuple[str, ...] = ()
    shared_lib_files: tuple[str, ...] = ()
    std: str | None = None
    language: str | None = None
    sysroot: str | None = None
    depfile: str | None = None
    program: str | None = None
    ignored_flags: tuple[str, ...] = ()
    unknown_flags: tuple[str, ...] = ()

    @property
    def link_config_with_objects(self) -> LinkConfig:
        """Return `link_config` with positional `.o` and `.a` inputs appended to `extra_objects`."""

        if not self.object_files and not self.archive_files:
            return self.link_config
        return dc.replace(
            self.link_config,
            extra_objects=(*self.link_config.extra_objects, *self.object_files, *self.archive_files),
        )


##
# Target triple & program-name helpers.

_VERSIONED_SO_RE = re.compile(r'\.so(?:\.[0-9]+)+$')

_IGNORED_EXACT_FLAGS: frozenset[str] = frozenset({
    '-w',
    '-ansi',
    '-pedantic',
    '-pedantic-errors',
    '-traditional',
    '-traditional-cpp',
    '-pipe',
    '-v',
    '-Q',
    '-quiet',
    '-save-temps',
    '-M',
    '-MM',
    '-MD',
    '-MMD',
    '-MP',
    '-MG',
    '-P',
    '-C',
    '-CC',
    '-H',
    '-dM',
    '-dD',
    '-dN',
    '-dI',
    '-trigraphs',
    '-undef',
    '-I-',
    '-m64',
    '-mno-omit-leaf-frame-pointer',
    '-momit-leaf-frame-pointer',
    '-moutline-atomics',
    '-mno-outline-atomics',
    '-mfma',
    '-mcrc32',
    '-pie',
    '-no-pie',
    '-nopie',
    '-static-libgcc',
    '-shared-libgcc',
    '-fvisibility-inlines-hidden',
    '-fstrict-aliasing',
    '-fno-strict-aliasing',
    '-fstrict-overflow',
    '-fno-strict-overflow',
    '-fwrapv',
    '-fno-wrapv',
    '-ftrapv',
    '-fcommon',
    '-fno-common',
    '-fexceptions',
    '-fno-exceptions',
    '-fasynchronous-exceptions',
    '-fcolor-diagnostics',
    '-fno-color-diagnostics',
    '-fcaret-diagnostics',
    '-fno-caret-diagnostics',
    '-ffunction-sections',
    '-fdata-sections',
    '-fno-function-sections',
    '-fno-data-sections',
    '-fmerge-constants',
    '-fno-merge-constants',
    '-fmerge-all-constants',
    '-fmath-errno',
    '-fno-math-errno',
    '-ftrapping-math',
    '-fno-trapping-math',
    '-fsigned-zeros',
    '-fno-signed-zeros',
    '-fsemantic-interposition',
    '-fno-semantic-interposition',
    '-fplt',
    '-fno-plt',
    '-fident',
    '-fno-ident',
    '-frecord-gcc-switches',
    '-fno-record-gcc-switches',
    '-fslp-vectorize',
    '-fno-slp-vectorize',
    '-fno-stack-protector',
    '-fstack-protector',
    '-fstack-protector-all',
    '-fstack-protector-strong',
    '-fstack-protector-explicit',
    '-fsyntax-only',
    '-gstrict-dwarf',
    '-fno-delete-null-pointer-checks',
    '-fdelete-null-pointer-checks',
    '-fgnu89-inline',
    '-fno-gnu89-inline',
    '-fexcess-precision=standard',
    '-fexcess-precision=fast',
    '-fstandalone-debug',
    '-fno-standalone-debug',
    '-fdebug-default-version=4',
    '-fdebug-default-version=5',
})

_IGNORED_PREFIX_FLAGS: tuple[str, ...] = (
    '-W',
    '-fdiagnostics-',
    '-ffile-prefix-map=',
    '-fdebug-prefix-map=',
    '-fmacro-prefix-map=',
    '-finput-charset=',
    '-fexec-charset=',
    '-ffp-contract=',
    '-fcf-protection',
    '-fstack-protector',
    '-fprofile-',
    '-fuse-ld=',
    '-falign-',
    '-fmessage-length=',
    '-ferror-limit=',
    '-ftemplate-depth',
    '-march=',
    '-mcpu=',
    '-mtune=',
    '-msse',
    '-mavx',
    '-mbmi',
    '-mbranch-protection=',
    '-mmacosx-version-min=',
    '-mmacos-version-min=',
    '-miphoneos-version-min=',
    '-mcmodel=',
    '-specs=',
    '-gz',
    '-Wa,',
    '-B',
    '--param=',
)

_IGNORED_LINKER_EXACT: frozenset[str] = frozenset({
    '--as-needed',
    '--no-as-needed',
    '--gc-sections',
    '--no-gc-sections',
    '--start-group',
    '--end-group',
    '-(',
    '-)',
    '--whole-archive',
    '--no-whole-archive',
    '--eh-frame-hdr',
    '--enable-new-dtags',
    '--disable-new-dtags',
    '--build-id',
    '-s',
    '--strip-all',
    '--strip-debug',
    '-S',
    '-Bsymbolic',
    '-Bsymbolic-functions',
    '-Bdynamic',
    '-Bstatic',
    '--push-state',
    '--pop-state',
    '-dead_strip',
    '-headerpad_max_install_names',
    '-search_paths_first',
    '-no_compact_unwind',
    '-no_fixup_chains',
    '-fixup_chains',
    '-pie',
    '-no_pie',
    '-demangle',
    '--icf=none',
    '--icf=safe',
    '--icf=all',
    '--warn-common',
    '--no-warn-rwx-segments',
})

_IGNORED_LINKER_PREFIXES: tuple[str, ...] = (
    '--build-id=',
    '--hash-style=',
    '--version-script=',
    '--dynamic-list=',
    '--exclude-libs=',
    '-O',
    '-Map=',
    '--Map=',
    '--soname-alias=',
    '--compress-debug-sections=',
    '-z',
)

_IGNORED_LINKER_TAKES_ONE: frozenset[str] = frozenset({
    '--version-script',
    '--dynamic-list',
    '--exclude-libs',
    '-Map',
    '--Map',
    '-compatibility_version',
    '-current_version',
    '-syslibroot',
    '-exported_symbols_list',
    '-unexported_symbols_list',
    '-exported_symbol',
    '-unexported_symbol',
    '-u',
    '--undefined',
    '-y',
    '--trace-symbol',
    '-T',
    '--script',
    '-m',
    '--oformat',
    '-arch',
    '-macosx_version_min',
    '-macos_version_min',
    '-headerpad',
})

_MAX_RESPONSE_DEPTH = 16


def _parse_triple(triple: str) -> TargetSpec:
    raw = triple.strip().lower()
    try:
        return parse_target(raw)
    except ConfigError:
        pass

    parts = raw.split('-')
    arch_tok = parts[0] if parts else ''
    is_arm64 = arch_tok in ('aarch64', 'arm64', 'arm64e')
    is_amd64 = arch_tok in ('x86_64', 'amd64', 'x86_64h')
    rest = '-'.join(parts[1:])

    is_darwin = any(k in rest for k in ('darwin', 'macos', 'macosx', 'apple'))
    is_linux = 'linux' in rest

    if is_arm64 and is_linux:
        return target_linux_arm64()
    if is_amd64 and is_linux:
        return target_linux_amd64()
    if is_arm64 and is_darwin:
        return target_darwin_arm64()
    if is_amd64 and is_darwin:
        return target_darwin_amd64()

    raise ConfigError(f'unsupported target triple: {triple!r}')


def _switch_target_arch(current: TargetSpec, arch_name: str) -> TargetSpec:
    key = arch_name.strip().lower()
    if key in ('arm64', 'aarch64', 'arm64e'):
        return target_darwin_arm64() if current.os is TargetOs.DARWIN else target_linux_arm64()
    if key in ('x86_64', 'amd64', 'x86_64h'):
        return target_darwin_amd64() if current.os is TargetOs.DARWIN else target_linux_amd64()
    raise ConfigError(f'unsupported architecture: {arch_name!r}')


def _infer_target_from_program(program: str) -> TargetSpec | None:
    base = os.path.basename(program).lower()
    # Strip trailing compiler binary name like `-gcc`, `-gcc-13`, `-clang`, `-cc`.
    m = re.match(r'^([a-z0-9_]+(?:-[a-z0-9_]+)+)-(?:gcc|clang|cc)(?:-[0-9.]+)?$', base)
    if not m:
        return None
    try:
        return _parse_triple(m.group(1))
    except ConfigError:
        return None


def _is_shared_lib_path(path: str) -> bool:
    base = os.path.basename(path)
    if base.endswith(('.so', '.dylib', '.tbd')):
        return True
    return _VERSIONED_SO_RE.search(base) is not None


def _parse_define_spec(spec: str) -> tuple[str, str]:
    if '=' in spec:
        k, v = spec.split('=', 1)
        return k, v
    return spec, '1'


def _opt_config_for_flag(flag: str) -> OptimizeConfig | None:
    if flag == '-O0':
        return OptimizeConfig(
            level=0,
            inline=False,
            fold_constants=False,
            simplify_cfg=False,
            rotate_loops=False,
            dce=False,
            strip_dead_globals=False,
            qbe_fast=True,
        )

    if flag == '-Og':
        return OptimizeConfig(
            level=1,
            inline=False,
            fold_constants=True,
            simplify_cfg=True,
            rotate_loops=False,
            dce=True,
            strip_dead_globals=True,
            qbe_fast=False,
        )

    if flag in ('-O', '-O1'):
        return OptimizeConfig(
            level=1,
            inline=True,
            fold_constants=True,
            simplify_cfg=True,
            dce=True,
            strip_dead_globals=True,
            qbe_fast=False,
        )

    if flag in ('-Os', '-Oz'):
        return OptimizeConfig(
            level=2,
            inline=True,
            fold_constants=True,
            simplify_cfg=True,
            unroll=False,
            dce=True,
            strip_dead_globals=True,
            qbe_fast=False,
        )

    if flag == '-O2':
        return OptimizeConfig(
            level=2,
            inline=True,
            fold_constants=True,
            simplify_cfg=True,
            unroll=True,
            dce=True,
            strip_dead_globals=True,
            qbe_fast=False,
        )

    if flag in ('-O3', '-Ofast'):
        return OptimizeConfig(
            level=3,
            inline=True,
            fold_constants=True,
            simplify_cfg=True,
            unroll=True,
            dce=True,
            strip_dead_globals=True,
            qbe_fast=False,
        )

    return None


def _debug_flag_value(flag: str) -> bool | None:
    if flag in ('-g0', '-ggdb0', '-gdwarf-0'):
        return False

    if flag in (
        '-g',
        '-g1',
        '-g2',
        '-g3',
        '-ggdb',
        '-ggdb1',
        '-ggdb2',
        '-ggdb3',
        '-gdwarf',
        '-gdwarf-2',
        '-gdwarf-3',
        '-gdwarf-4',
        '-gdwarf-5',
        '-gline-tables-only',
    ):
        return True

    return None


def _dedupe(items: ta.Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(items))


def _is_special_rpath_token(path: str) -> bool:
    return path.startswith((
        '$ORIGIN',
        '${ORIGIN}',
        '@loader_path',
        '@executable_path',
        '@rpath',
    ))


##
# Mutable internal parse accumulator.


@dc.dataclass(slots=True)
class _ParseState:
    target: TargetSpec
    base_preprocess: PreprocessConfig
    base_link: LinkConfig
    cwd: str | None

    # Preprocessor accumulators
    include_dirs: list[str] = dc.field(default_factory=list)
    quote_include_dirs: list[str] = dc.field(default_factory=list)
    isystem_dirs: list[str] = dc.field(default_factory=list)
    idirafter_dirs: list[str] = dc.field(default_factory=list)
    prelude_includes: list[str] = dc.field(default_factory=list)
    defines: list[tuple[str, str]] = dc.field(default_factory=list)
    undefines: list[str] = dc.field(default_factory=list)
    nostdinc: bool = False

    # Compile / optimization accumulators
    optimize: OptimizeConfig = dc.field(default_factory=OptimizeConfig)
    inline_override: bool | None = None
    unroll_override: bool | None = None
    vectorize_override: bool | None = None
    fast_math_override: bool | None = None
    lto_override: bool | None = None
    expand_libc_builtins_override: bool | None = None
    disabled_builtins: set[str] = dc.field(default_factory=set)
    default_visibility: SymbolVisibility = SymbolVisibility.DEFAULT
    debug_info: bool = False
    frame_pointer: bool = True
    unwind_tables: bool = True
    pic: bool | None = None
    freestanding: bool = False
    popcnt_override: bool | None = None
    avx2_override: bool | None = None
    march_native: bool = False

    # Action / output
    stop_action: DriverAction | None = None
    output_path: str | None = None
    shared: bool = False

    # Linker accumulators
    library_dirs: list[str] = dc.field(default_factory=list)
    runtime_library_dirs: list[str] = dc.field(default_factory=list)
    cli_libraries: list[str] = dc.field(default_factory=list)
    linker_stream: list[str] = dc.field(default_factory=list)
    entry_symbol: str | None = None
    dynamic_linker: str | None = None
    soname: str | None = None
    allow_undefined: bool | None = None
    export_dynamic: bool | None = None
    nostdlib: bool = False
    nostartfiles: bool = False
    nodefaultlibs: bool = False
    pthread: bool = False

    # Inputs & metadata
    source_files: list[str] = dc.field(default_factory=list)
    asm_files: list[str] = dc.field(default_factory=list)
    object_files: list[str] = dc.field(default_factory=list)
    archive_files: list[str] = dc.field(default_factory=list)
    shared_lib_files: list[str] = dc.field(default_factory=list)
    std: str | None = None
    language: str | None = None
    active_language: str | None = None
    sysroot: str | None = None
    depfile: str | None = None
    program: str | None = None
    ignored_flags: list[str] = dc.field(default_factory=list)
    unknown_flags: list[str] = dc.field(default_factory=list)

    def norm_path(self, path: str) -> str:
        if self.cwd is None or not path or path == '-' or os.path.isabs(path):
            return path
        return os.path.normpath(os.path.join(self.cwd, path))

    def norm_rpath(self, path: str) -> str:
        if _is_special_rpath_token(path):
            return path
        return self.norm_path(path)

    def add_define(self, name: str, value: str) -> None:
        # Preserve left-to-right CLI precedence between -D and -U.
        self.undefines = [u for u in self.undefines if u != name]
        self.defines = [(k, v) for k, v in self.defines if k != name]
        self.defines.append((name, value))

    def add_undefine(self, name: str) -> None:
        self.defines = [(k, v) for k, v in self.defines if k != name]
        if name not in self.undefines:
            self.undefines.append(name)


##


class GccArgParser:
    """
    DI-ready parser translating GCC/Clang CLI arguments into `paal.tools.c`'s clean config dataclasses.

    Parameters:
    - `base_bundle`: Optional `PlatformBundle` supplying default target, system include paths, library paths, and
      linker settings that CLI flags layer onto.
    - `target`: Explicit default `TargetSpec` when `base_bundle` is not supplied (defaults to `host_target()`).
    - `vfs`: `VirtualFs` used to expand `@response_file` arguments (defaults to `HostFs()`).
    - `cwd`: Optional working directory used to resolve relative paths; when `None`, paths are kept verbatim.
    - `strict`: When `True`, any unrecognized flag raises `ConfigError` instead of being recorded in `unknown_flags`.
    """

    def __init__(
            self,
            *,
            base_bundle: PlatformBundle | None = None,
            target: TargetSpec | None = None,
            vfs: VirtualFs | None = None,
            cwd: str | None = None,
            strict: bool = False,
    ) -> None:
        super().__init__()

        self._base_bundle = base_bundle
        self._explicit_target = target
        self._vfs = vfs if vfs is not None else HostFs()
        self._cwd = cwd
        self._strict = strict

    def parse_args(
            self,
            argv: ta.Sequence[str],
            *,
            program: str | None = None,
    ) -> ParsedCommand:
        """Parse an argument vector (without leading compiler executable) into a `ParsedCommand`."""

        st = self._make_initial_state(program=program)
        tokens = self._expand_response_files(argv, st=st, depth=0)

        idx = 0
        after_double_dash = False
        while idx < len(tokens):
            tok = tokens[idx]
            if after_double_dash:
                self._classify_input(tok, st)
                idx += 1
                continue
            if tok == '--':
                after_double_dash = True
                idx += 1
                continue
            if not tok.startswith('-') or tok == '-':
                self._classify_input(tok, st)
                idx += 1
                continue
            idx = self._consume_flag(tokens, idx, st)

        if st.linker_stream:
            self._consume_linker_stream(st.linker_stream, st)

        if self._strict and st.unknown_flags:
            joined = ', '.join(repr(f) for f in st.unknown_flags)
            raise ConfigError(f'unrecognized compiler/linker flags: {joined}')

        return self._finalize(st)

    def parse_command(
            self,
            cmdline: str,
            *,
            strip_program: bool = True,
    ) -> ParsedCommand:
        """Split a shell-quoted GCC/Clang command string and parse it into a `ParsedCommand`."""

        try:
            tokens = shlex.split(cmdline)
        except ValueError as exc:
            raise ConfigError(f'malformed compiler command line: {exc}') from exc
        if not tokens:
            raise ConfigError('empty compiler command line')
        program: str | None = None
        if strip_program and not tokens[0].startswith('-'):
            program = tokens[0]
            tokens = tokens[1:]
        return self.parse_args(tokens, program=program)

    def _make_initial_state(self, *, program: str | None) -> _ParseState:
        if self._base_bundle is not None:
            eff_target = self._explicit_target if self._explicit_target is not None else self._base_bundle.target
            base_pp = self._base_bundle.preprocess
            base_link = self._base_bundle.effective_link
        else:
            inferred = _infer_target_from_program(program) if (program and self._explicit_target is None) else None
            eff_target = self._explicit_target or inferred or host_target()
            base_pp = PreprocessConfig()
            base_link = LinkConfig(target=eff_target)

        st = _ParseState(
            target=eff_target,
            base_preprocess=base_pp,
            base_link=base_link,
            cwd=self._cwd,
            program=program,
        )
        for k, v in base_pp.defines:
            st.defines.append((k, v))
        for u in base_pp.undefines:
            st.undefines.append(u)
        return st

    def _expand_response_files(
            self,
            argv: ta.Sequence[str],
            *,
            st: _ParseState,
            depth: int,
    ) -> list[str]:
        if depth > _MAX_RESPONSE_DEPTH:
            raise ConfigError('response file recursion limit exceeded')
        out: list[str] = []
        after_dd = False
        for tok in argv:
            if after_dd:
                out.append(tok)
                continue
            if tok == '--':
                after_dd = True
                out.append(tok)
                continue
            if tok.startswith('@') and len(tok) > 1 and not _is_special_rpath_token(tok):
                rsp_path = st.norm_path(tok[1:])
                if not self._vfs.is_file(rsp_path):
                    raise ConfigError(f'response file not found: {rsp_path!r}')
                try:
                    nested = shlex.split(self._vfs.read_text(rsp_path))
                except (ValueError, UnicodeDecodeError) as exc:
                    raise ConfigError(f'malformed response file {rsp_path!r}: {exc}') from exc
                out.extend(self._expand_response_files(nested, st=st, depth=depth + 1))
                continue
            out.append(tok)
        return out

    def _need_arg(self, tokens: ta.Sequence[str], idx: int, flag: str) -> str:
        if idx + 1 >= len(tokens):
            raise ConfigError(f'missing argument after {flag!r}')
        return tokens[idx + 1]

    def _consume_flag(self, tokens: ta.Sequence[str], idx: int, st: _ParseState) -> int:
        tok = tokens[idx]

        # 1. Action / output / language / target flags
        nxt = self._consume_driver_or_target_flag(tokens, idx, st)
        if nxt is not None:
            return nxt

        # 2. Preprocessor flags (including -Wp, and -Xpreprocessor)
        nxt = self._consume_preprocessor_flag(tokens, idx, st)
        if nxt is not None:
            return nxt

        # 3. Optimization / debug / codegen flags
        nxt = self._consume_codegen_flag(tok, st)
        if nxt:
            return idx + 1

        # 4. Linker flags (direct, -Wl,, -Xlinker)
        nxt = self._consume_direct_linker_flag(tokens, idx, st)
        if nxt is not None:
            return nxt

        # 5. Known harmless flags (warnings, dialect, depfile, tuning)
        nxt = self._consume_ignored_flag(tokens, idx, st)
        if nxt is not None:
            return nxt

        # 6. Two-token unsupported flags: consume their operand so it is never misclassified as an input file.
        if tok in ('-framework', '-weak_framework', '-F', '-imacros', '-seg1addr'):
            val = self._need_arg(tokens, idx, tok)
            st.unknown_flags.extend((tok, val))
            return idx + 2

        st.unknown_flags.append(tok)
        return idx + 1

    def _consume_driver_or_target_flag(self, tokens: ta.Sequence[str], idx: int, st: _ParseState) -> int | None:
        tok = tokens[idx]

        if tok == '-E':
            st.stop_action = DriverAction.PREPROCESS
            return idx + 1
        if tok == '-S':
            st.stop_action = DriverAction.COMPILE_ASM
            return idx + 1
        if tok == '-c':
            st.stop_action = DriverAction.COMPILE_OBJ
            return idx + 1
        if tok == '-o':
            st.output_path = st.norm_path(self._need_arg(tokens, idx, tok))
            return idx + 2
        if tok.startswith('-o') and len(tok) > 2:
            st.output_path = st.norm_path(tok[2:])
            return idx + 1

        if tok in ('-shared', '-dynamiclib'):
            st.shared = True
            return idx + 1

        if tok in ('-target', '--target'):
            st.target = _parse_triple(self._need_arg(tokens, idx, tok))
            return idx + 2
        if tok.startswith('--target='):
            st.target = _parse_triple(tok[len('--target='):])
            return idx + 1
        if tok == '-arch':
            st.target = _switch_target_arch(st.target, self._need_arg(tokens, idx, tok))
            return idx + 2
        if tok == '-m32':
            raise ConfigError('32-bit target (-m32) is not supported')

        if tok == '-x':
            self._apply_language(self._need_arg(tokens, idx, tok), st)
            return idx + 2
        if tok.startswith('-x') and len(tok) > 2:
            self._apply_language(tok[2:], st)
            return idx + 1

        if tok.startswith('-std='):
            st.std = tok[len('-std='):]
            st.ignored_flags.append(tok)
            return idx + 1

        if tok in ('-isysroot', '--sysroot'):
            st.sysroot = st.norm_path(self._need_arg(tokens, idx, tok))
            return idx + 2
        if tok.startswith('--sysroot='):
            st.sysroot = st.norm_path(tok[len('--sysroot='):])
            return idx + 1

        return None

    def _apply_language(self, lang: str, st: _ParseState) -> None:
        if lang == 'none':
            st.active_language = None
            return
        if lang in ('c', 'cpp-output', 'c-header', 'assembler', 'assembler-with-cpp'):
            st.active_language = lang
            st.language = lang
            return
        raise ConfigError(f'unsupported language for -x: {lang!r}')

    def _consume_preprocessor_flag(self, tokens: ta.Sequence[str], idx: int, st: _ParseState) -> int | None:
        tok = tokens[idx]

        if tok == '-I':
            st.include_dirs.append(st.norm_path(self._need_arg(tokens, idx, tok)))
            return idx + 2
        if tok.startswith('-I') and tok != '-I-':
            st.include_dirs.append(st.norm_path(tok[2:]))
            return idx + 1

        if tok == '-iquote':
            st.quote_include_dirs.append(st.norm_path(self._need_arg(tokens, idx, tok)))
            return idx + 2
        if tok.startswith('-iquote') and len(tok) > len('-iquote'):
            st.quote_include_dirs.append(st.norm_path(tok[len('-iquote'):]))
            return idx + 1

        if tok == '-isystem':
            st.isystem_dirs.append(st.norm_path(self._need_arg(tokens, idx, tok)))
            return idx + 2
        if tok.startswith('-isystem') and len(tok) > len('-isystem'):
            st.isystem_dirs.append(st.norm_path(tok[len('-isystem'):]))
            return idx + 1

        if tok == '-idirafter':
            st.idirafter_dirs.append(st.norm_path(self._need_arg(tokens, idx, tok)))
            return idx + 2
        if tok.startswith('-idirafter') and len(tok) > len('-idirafter'):
            st.idirafter_dirs.append(st.norm_path(tok[len('-idirafter'):]))
            return idx + 1

        if tok == '-D':
            k, v = _parse_define_spec(self._need_arg(tokens, idx, tok))
            st.add_define(k, v)
            return idx + 2
        if tok.startswith('-D') and len(tok) > 2:
            k, v = _parse_define_spec(tok[2:])
            st.add_define(k, v)
            return idx + 1

        if tok == '-U':
            st.add_undefine(self._need_arg(tokens, idx, tok))
            return idx + 2
        if tok.startswith('-U') and len(tok) > 2:
            st.add_undefine(tok[2:])
            return idx + 1

        if tok == '-include':
            st.prelude_includes.append(self._norm_prelude_include(self._need_arg(tokens, idx, tok), st))
            return idx + 2
        if tok.startswith('-include') and len(tok) > len('-include'):
            st.prelude_includes.append(self._norm_prelude_include(tok[len('-include'):], st))
            return idx + 1

        if tok == '-nostdinc':
            st.nostdinc = True
            return idx + 1

        if tok.startswith('-Wp,'):
            sub_toks = [p for p in tok[4:].split(',') if p]
            self._consume_sub_preprocessor_tokens(sub_toks, st)
            return idx + 1
        if tok == '-Xpreprocessor':
            sub = self._need_arg(tokens, idx, tok)
            self._consume_sub_preprocessor_tokens([sub], st)
            return idx + 2

        return None

    def _norm_prelude_include(self, header: str, st: _ParseState) -> str:
        # GCC resolves `-include file` relative to cwd first if present, otherwise along include search dirs.
        if st.cwd is not None and not os.path.isabs(header):
            cand = st.norm_path(header)
            if self._vfs.is_file(cand):
                return cand
        return header

    def _consume_sub_preprocessor_tokens(self, sub_toks: ta.Sequence[str], st: _ParseState) -> None:
        i = 0
        while i < len(sub_toks):
            tok = sub_toks[i]
            # Direct cpp `-Wp,-MD,file.d` / `-Wp,-MMD,file.d` passes the depfile as the immediate next token.
            if tok in ('-MD', '-MMD') and i + 1 < len(sub_toks) and not sub_toks[i + 1].startswith('-'):
                dep = st.norm_path(sub_toks[i + 1])
                st.depfile = dep
                st.ignored_flags.append(f'-Wp,{tok},{dep}')
                i += 2
                continue
            nxt = self._consume_preprocessor_flag(sub_toks, i, st)
            if nxt is not None:
                i = nxt
                continue
            nxt = self._consume_ignored_flag(sub_toks, i, st)
            if nxt is not None:
                i = nxt
                continue
            st.unknown_flags.append(tok)
            i += 1

    def _consume_codegen_flag(self, tok: str, st: _ParseState) -> bool:
        opt = _opt_config_for_flag(tok)
        if opt is not None:
            st.optimize = opt
            return True

        if tok in ('-fno-inline', '-fno-inline-functions'):
            st.inline_override = False
            return True
        if tok in ('-finline', '-finline-functions'):
            st.inline_override = True
            return True

        if tok == '-funroll-loops':
            st.unroll_override = True
            return True
        if tok == '-fno-unroll-loops':
            st.unroll_override = False
            return True

        if tok in ('-ftree-vectorize', '-fvectorize'):
            st.vectorize_override = True
            return True
        if tok in ('-fno-tree-vectorize', '-fno-vectorize'):
            st.vectorize_override = False
            return True

        if tok == '-ffast-math':
            st.fast_math_override = True
            return True
        if tok == '-fno-fast-math':
            st.fast_math_override = False
            return True

        if tok == '-flto' or tok.startswith('-flto='):
            st.lto_override = True
            return True
        if tok == '-fno-lto':
            st.lto_override = False
            return True

        if tok.startswith('-fvisibility='):
            vis = tok[len('-fvisibility='):]
            if vis in ('default', 'protected'):
                st.default_visibility = SymbolVisibility.DEFAULT
            elif vis in ('hidden', 'internal'):
                st.default_visibility = SymbolVisibility.HIDDEN
            else:
                raise ConfigError(f'unsupported symbol visibility: {vis!r}')
            return True

        dbg = _debug_flag_value(tok)
        if dbg is not None:
            st.debug_info = dbg
            return True

        if tok in ('-fPIC', '-fpic', '-fPIE', '-fpie'):
            st.pic = True
            return True
        if tok in ('-fno-PIC', '-fno-pic', '-fno-PIE', '-fno-pie'):
            st.pic = False
            return True

        if tok == '-fomit-frame-pointer':
            st.frame_pointer = False
            return True
        if tok == '-fno-omit-frame-pointer':
            st.frame_pointer = True
            return True

        if tok in ('-funwind-tables', '-fasynchronous-unwind-tables'):
            st.unwind_tables = True
            return True
        if tok in ('-fno-unwind-tables', '-fno-asynchronous-unwind-tables'):
            st.unwind_tables = False
            return True

        if tok == '-ffreestanding':
            st.freestanding = True
            st.expand_libc_builtins_override = False
            return True
        if tok == '-fhosted':
            st.freestanding = False
            st.expand_libc_builtins_override = True
            return True

        if tok == '-fno-builtin':
            st.expand_libc_builtins_override = False
            return True
        if tok == '-fbuiltin':
            st.expand_libc_builtins_override = True
            return True
        if tok.startswith('-fno-builtin-') and len(tok) > len('-fno-builtin-'):
            st.disabled_builtins.add(tok[len('-fno-builtin-'):])
            return True
        if tok.startswith('-fbuiltin-') and len(tok) > len('-fbuiltin-'):
            st.disabled_builtins.discard(tok[len('-fbuiltin-'):])
            return True

        if tok == '-mpopcnt':
            st.popcnt_override = True
            return True
        if tok == '-mno-popcnt':
            st.popcnt_override = False
            return True
        if tok == '-mavx2':
            st.avx2_override = True
            return True
        if tok == '-mno-avx2':
            st.avx2_override = False
            return True
        if tok == '-march=native':
            st.march_native = True
            return True

        return False

    def _consume_direct_linker_flag(self, tokens: ta.Sequence[str], idx: int, st: _ParseState) -> int | None:
        tok = tokens[idx]

        if tok == '-L':
            st.library_dirs.append(st.norm_path(self._need_arg(tokens, idx, tok)))
            return idx + 2
        if tok.startswith('-L') and len(tok) > 2:
            st.library_dirs.append(st.norm_path(tok[2:]))
            return idx + 1

        if tok == '-l':
            lib = self._need_arg(tokens, idx, tok)
            if lib.startswith(':'):
                st.unknown_flags.extend((tok, lib))
            else:
                st.cli_libraries.append(lib)
            return idx + 2
        if tok.startswith('-l') and len(tok) > 2:
            lib = tok[2:]
            if lib.startswith(':'):
                st.unknown_flags.append(tok)
            else:
                st.cli_libraries.append(lib)
            return idx + 1

        if tok == '-pthread':
            st.pthread = True
            st.add_define('_REENTRANT', '1')
            return idx + 1

        if tok == '-rdynamic':
            st.export_dynamic = True
            return idx + 1

        if tok == '-e':
            st.entry_symbol = self._need_arg(tokens, idx, tok)
            return idx + 2
        if tok.startswith('--entry='):
            st.entry_symbol = tok[len('--entry='):]
            return idx + 1

        if tok == '-nostdlib':
            st.nostdlib = True
            return idx + 1
        if tok == '-nostartfiles':
            st.nostartfiles = True
            return idx + 1
        if tok == '-nodefaultlibs':
            st.nodefaultlibs = True
            return idx + 1

        if tok == '-install_name':
            st.soname = self._need_arg(tokens, idx, tok)
            return idx + 2
        if tok == '-rpath':
            st.runtime_library_dirs.append(st.norm_rpath(self._need_arg(tokens, idx, tok)))
            return idx + 2
        if tok == '-undefined':
            mode = self._need_arg(tokens, idx, tok)
            if mode in ('dynamic_lookup', 'suppress'):
                st.allow_undefined = True
            elif mode == 'error':
                st.allow_undefined = False
            else:
                st.unknown_flags.extend((tok, mode))
            return idx + 2

        if tok.startswith('-Wl,'):
            parts = tok[4:].split(',')
            st.linker_stream.extend(p for p in parts if p != '')
            return idx + 1
        if tok == '-Xlinker':
            st.linker_stream.append(self._need_arg(tokens, idx, tok))
            return idx + 2

        return None

    def _consume_linker_stream(self, args: ta.Sequence[str], st: _ParseState) -> None:
        i = 0
        while i < len(args):
            tok = args[i]
            nxt = self._consume_one_linker_arg(args, i, st)
            if nxt is not None:
                i = nxt
                continue
            st.unknown_flags.append(f'-Wl,{tok}')
            i += 1

    def _consume_one_linker_arg(self, args: ta.Sequence[str], i: int, st: _ParseState) -> int | None:
        tok = args[i]

        # Check exact harmless linker flags before single-letter attached prefixes (e.g. `-headerpad*` vs `-h<soname>`).
        if tok in _IGNORED_LINKER_EXACT:
            st.ignored_flags.append(f'-Wl,{tok}')
            return i + 1
        if tok in _IGNORED_LINKER_TAKES_ONE:
            val = self._need_arg(args, i, tok)
            st.ignored_flags.append(f'-Wl,{tok},{val}')
            return i + 2

        # Soname / Darwin install_name
        if tok in ('-soname', '--soname', '-h', '-install_name', '-dylib_install_name'):
            st.soname = self._need_arg(args, i, tok)
            return i + 2
        for pfx in ('-soname=', '--soname='):
            if tok.startswith(pfx):
                st.soname = tok[len(pfx):]
                return i + 1
        if st.target.os is not TargetOs.DARWIN and tok.startswith('-h') and len(tok) > 2:
            st.soname = tok[2:]
            return i + 1

        # Runtime library search paths (-rpath / -R)
        if tok in ('-rpath', '--rpath', '-R'):
            val = self._need_arg(args, i, tok)
            for p in val.split(':'):
                if p:
                    st.runtime_library_dirs.append(st.norm_rpath(p))
            return i + 2
        for pfx in ('-rpath=', '--rpath=', '-R'):
            if tok.startswith(pfx) and len(tok) > len(pfx):
                for p in tok[len(pfx):].split(':'):
                    if p:
                        st.runtime_library_dirs.append(st.norm_rpath(p))
                return i + 1

        # Dynamic symbol export
        if tok in ('-export-dynamic', '--export-dynamic', '-E'):
            st.export_dynamic = True
            return i + 1

        # Dynamic linker
        if tok in ('-dynamic-linker', '--dynamic-linker', '-I'):
            st.dynamic_linker = self._need_arg(args, i, tok)
            return i + 2
        for pfx in ('-dynamic-linker=', '--dynamic-linker='):
            if tok.startswith(pfx):
                st.dynamic_linker = tok[len(pfx):]
                return i + 1

        # Entry point
        if tok in ('-e', '--entry'):
            st.entry_symbol = self._need_arg(args, i, tok)
            return i + 2
        if tok.startswith('--entry='):
            st.entry_symbol = tok[len('--entry='):]
            return i + 1

        # Undefined symbol policy
        if tok in (
            '--allow-shlib-undefined',
            '--unresolved-symbols=ignore-all',
            '--unresolved-symbols=ignore-in-shared-libs',
        ):
            st.allow_undefined = True
            return i + 1
        if tok in ('--no-allow-shlib-undefined', '--no-undefined', '--unresolved-symbols=report-all'):
            st.allow_undefined = False
            return i + 1
        if tok == '-undefined':
            mode = self._need_arg(args, i, tok)
            if mode in ('dynamic_lookup', 'suppress'):
                st.allow_undefined = True
            elif mode == 'error':
                st.allow_undefined = False
            else:
                st.unknown_flags.append(f'-Wl,{tok},{mode}')
            return i + 2
        if tok == '-z':
            kw = self._need_arg(args, i, tok)
            if kw == 'defs':
                st.allow_undefined = False
            else:
                st.ignored_flags.append(f'-Wl,-z,{kw}')
            return i + 2

        # Library paths and names inside -Wl,
        if tok == '-L':
            st.library_dirs.append(st.norm_path(self._need_arg(args, i, tok)))
            return i + 2
        if tok.startswith('-L') and len(tok) > 2:
            st.library_dirs.append(st.norm_path(tok[2:]))
            return i + 1
        if tok == '-l':
            st.cli_libraries.append(self._need_arg(args, i, tok))
            return i + 2
        if tok.startswith('-l') and len(tok) > 2:
            st.cli_libraries.append(tok[2:])
            return i + 1

        # Darwin -platform_version takes 3 arguments (platform, min_version, sdk_version).
        if tok == '-platform_version':
            if i + 3 >= len(args):
                raise ConfigError('missing arguments after -platform_version')
            st.ignored_flags.append(f'-Wl,-platform_version,{args[i + 1]},{args[i + 2]},{args[i + 3]}')
            return i + 4

        # Harmless linker prefix flags
        if tok.startswith(_IGNORED_LINKER_PREFIXES):
            if tok == '-zdefs':
                st.allow_undefined = False
                return i + 1
            st.ignored_flags.append(f'-Wl,{tok}')
            return i + 1

        return None

    def _consume_ignored_flag(self, tokens: ta.Sequence[str], idx: int, st: _ParseState) -> int | None:
        tok = tokens[idx]

        # Dependency generation targets / output file
        if tok in ('-MF', '-dependency-file'):
            val = st.norm_path(self._need_arg(tokens, idx, tok))
            st.depfile = val
            st.ignored_flags.extend((tok, val))
            return idx + 2
        if tok.startswith('-MF') and len(tok) > 3:
            val = st.norm_path(tok[3:])
            st.depfile = val
            st.ignored_flags.append(tok)
            return idx + 1
        if tok in ('-MT', '-MQ'):
            val = self._need_arg(tokens, idx, tok)
            st.ignored_flags.extend((tok, val))
            return idx + 2
        if tok.startswith(('-MT', '-MQ')) and len(tok) > 3:
            st.ignored_flags.append(tok)
            return idx + 1

        # Other two-token harmless flags
        if tok in (
            '-Xassembler',
            '-B',
            '-param',
            '--param',
            '-serialize-diagnostics',
            '-compatibility_version',
            '-current_version',
        ):
            val = self._need_arg(tokens, idx, tok)
            st.ignored_flags.extend((tok, val))
            return idx + 2

        if tok in _IGNORED_EXACT_FLAGS or tok.startswith(_IGNORED_PREFIX_FLAGS):
            st.ignored_flags.append(tok)
            return idx + 1

        return None

    def _classify_input(self, raw_path: str, st: _ParseState) -> None:
        path = st.norm_path(raw_path)

        if st.active_language in ('c', 'cpp-output', 'c-header'):
            st.source_files.append(path)
            return
        if st.active_language in ('assembler', 'assembler-with-cpp'):
            st.asm_files.append(path)
            return

        if path == '-':
            st.source_files.append(path)
            return

        _, ext = os.path.splitext(path)
        if ext in ('.c', '.i'):
            st.source_files.append(path)
        elif ext in ('.s', '.S', '.sx'):
            st.asm_files.append(path)
        elif ext in ('.o', '.obj', '.lo'):
            st.object_files.append(path)
        elif ext == '.a':
            st.archive_files.append(path)
        elif _is_shared_lib_path(path):
            st.shared_lib_files.append(path)
            lib_entry = path if '/' in path else f'./{path}'
            st.cli_libraries.append(lib_entry)
        else:
            st.object_files.append(path)

    def _finalize(self, st: _ParseState) -> ParsedCommand:
        base_pp = st.base_preprocess
        base_link = st.base_link

        # Preprocessor search path ordering:
        # 1. quote_include_dirs: CLI -iquote then base quote_include_dirs
        # 2. include_dirs: CLI -I then base include_dirs
        # 3. system_include_dirs: CLI -isystem, then base system_include_dirs (unless -nostdinc), then CLI -idirafter
        base_sys_dirs = () if st.nostdinc else base_pp.system_include_dirs
        pp_cfg = PreprocessConfig(
            include_dirs=_dedupe((*st.include_dirs, *base_pp.include_dirs)),
            quote_include_dirs=_dedupe((*st.quote_include_dirs, *base_pp.quote_include_dirs)),
            system_include_dirs=_dedupe((*st.isystem_dirs, *base_sys_dirs, *st.idirafter_dirs)),
            prelude_includes=_dedupe((*base_pp.prelude_includes, *st.prelude_includes)),
            defines=tuple(st.defines),
            undefines=tuple(st.undefines),
            include_builtin_headers=False if st.nostdinc else base_pp.include_builtin_headers,
            gnu_compat_shims=base_pp.gnu_compat_shims,
        )

        eff_opt = st.optimize
        if st.inline_override is not None:
            eff_opt = dc.replace(eff_opt, inline=st.inline_override)
        if st.unroll_override is not None:
            eff_opt = dc.replace(eff_opt, unroll=st.unroll_override)
        if st.vectorize_override is not None:
            eff_opt = dc.replace(eff_opt, vectorize=st.vectorize_override)
        if st.fast_math_override is not None:
            eff_opt = dc.replace(eff_opt, vectorize_fast_math=st.fast_math_override)
        if st.lto_override is not None:
            eff_opt = dc.replace(eff_opt, lto=st.lto_override)
        if st.expand_libc_builtins_override is not None:
            eff_opt = dc.replace(eff_opt, expand_libc_builtins=st.expand_libc_builtins_override)
        if st.disabled_builtins:
            eff_opt = dc.replace(eff_opt, disabled_builtins=frozenset(st.disabled_builtins))

        cpu_caps = 0
        if st.march_native and st.target.arch is host_target().arch:
            cpu_caps = host_cpu_caps(st.target.arch.value)
        if st.target.arch is Arch.AMD64:
            if st.popcnt_override is True:
                cpu_caps |= CPU_CAP_AMD64_POPCNT
            elif st.popcnt_override is False:
                cpu_caps &= ~CPU_CAP_AMD64_POPCNT
            if st.avx2_override is True:
                cpu_caps |= CPU_CAP_AMD64_AVX2
            elif st.avx2_override is False:
                cpu_caps &= ~CPU_CAP_AMD64_AVX2

        eff_pic = st.pic if st.pic is not None else st.shared
        compile_cfg = CompileConfig(
            target=st.target,
            preprocess=pp_cfg,
            optimize=eff_opt,
            default_visibility=st.default_visibility,
            debug_info=st.debug_info,
            frame_pointer=st.frame_pointer,
            unwind_tables=st.unwind_tables,
            pic=eff_pic,
            freestanding=st.freestanding,
            target_cpu_caps=cpu_caps,
            emit_asm_text=st.stop_action is DriverAction.COMPILE_ASM,
        )

        # Resolve action and output kind
        if st.stop_action is not None:
            action = st.stop_action
            out_kind = OutputKind.OBJECT if action is DriverAction.COMPILE_OBJ else base_link.output_kind
        else:
            out_kind = OutputKind.SHARED_LIB if st.shared else OutputKind.EXECUTABLE
            has_sources = bool(st.source_files)
            has_link_inputs = bool(st.object_files or st.archive_files or st.shared_lib_files)
            action = DriverAction.LINK if (not has_sources and has_link_inputs) else DriverAction.BUILD

        if st.shared or st.nostdlib or st.nostartfiles:
            crt_mode = CrtMode.NONE
        else:
            crt_mode = base_link.crt_mode

        cli_libs = list(st.cli_libraries)
        if st.pthread and st.target.os is TargetOs.LINUX:
            cli_libs.append('pthread')

        if st.nostdlib or st.nodefaultlibs:
            eff_libs = _dedupe(cli_libs)
        else:
            eff_libs = _dedupe((*base_link.libraries, *cli_libs))

        eff_dyn_linker = (
            st.dynamic_linker
            if st.dynamic_linker is not None
            else (base_link.dynamic_linker if st.target == base_link.target else None)
        )
        eff_base_addr = base_link.base_addr if st.target == base_link.target else None

        if st.allow_undefined is not None:
            eff_allow_undefined = st.allow_undefined
        elif st.shared and st.target.os is TargetOs.LINUX:
            eff_allow_undefined = True
        else:
            eff_allow_undefined = base_link.allow_undefined

        link_cfg = LinkConfig(
            target=st.target,
            output_kind=out_kind,
            library_dirs=_dedupe((*st.library_dirs, *base_link.library_dirs)),
            runtime_library_dirs=_dedupe((*base_link.runtime_library_dirs, *st.runtime_library_dirs)),
            libraries=eff_libs,
            entry_symbol=st.entry_symbol if st.entry_symbol is not None else base_link.entry_symbol,
            main_symbol=base_link.main_symbol,
            dynamic_linker=eff_dyn_linker,
            base_addr=eff_base_addr,
            crt_mode=crt_mode,
            extra_objects=base_link.extra_objects,
            soname=st.soname if st.soname is not None else base_link.soname,
            allow_undefined=eff_allow_undefined,
            export_dynamic=(
                st.export_dynamic if st.export_dynamic is not None else base_link.export_dynamic
            ),
        )

        return ParsedCommand(
            action=action,
            compile_config=compile_cfg,
            link_config=link_cfg,
            output_path=st.output_path,
            source_files=tuple(st.source_files),
            asm_files=tuple(st.asm_files),
            object_files=tuple(st.object_files),
            archive_files=tuple(st.archive_files),
            shared_lib_files=tuple(st.shared_lib_files),
            std=st.std,
            language=st.language,
            sysroot=st.sysroot,
            depfile=st.depfile,
            program=st.program,
            ignored_flags=tuple(st.ignored_flags),
            unknown_flags=tuple(st.unknown_flags),
        )


##


def parse_gcc_args(
        argv: ta.Sequence[str],
        *,
        base_bundle: PlatformBundle | None = None,
        target: TargetSpec | None = None,
        vfs: VirtualFs | None = None,
        cwd: str | None = None,
        strict: bool = False,
) -> ParsedCommand:
    """Parse a GCC/Clang argument list (excluding argv[0]) into clean `paal.tools.c` configs."""

    return GccArgParser(
        base_bundle=base_bundle,
        target=target,
        vfs=vfs,
        cwd=cwd,
        strict=strict,
    ).parse_args(argv)


def parse_gcc_command(
        cmdline: str,
        *,
        base_bundle: PlatformBundle | None = None,
        target: TargetSpec | None = None,
        vfs: VirtualFs | None = None,
        cwd: str | None = None,
        strict: bool = False,
        strip_program: bool = True,
) -> ParsedCommand:
    """Parse a shell-quoted GCC/Clang command line string into clean `paal.tools.c` configs."""

    return GccArgParser(
        base_bundle=base_bundle,
        target=target,
        vfs=vfs,
        cwd=cwd,
        strict=strict,
    ).parse_command(cmdline, strip_program=strip_program)
