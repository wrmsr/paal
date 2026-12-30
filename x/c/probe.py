"""
Opt-in host toolchain prober.

This is the ONLY module in `x.c` permitted to invoke an external tool (`cc` / `gcc` / `clang`), and it is NEVER called
automatically during normal compilation or linking. Its sole purpose is discovering distro- or SDK-specific include
directories, library directories, and dynamic linker paths so they can be serialized into a portable `PlatformBundle`.
"""
import os
import subprocess

from .configs import CrtMode
from .configs import LinkConfig
from .configs import PlatformBundle
from .configs import PreprocessConfig
from .errors import ConfigError
from .targets import TargetSpec
from .targets import host_target


##


def _parse_include_search_dirs(stderr: str) -> tuple[str, ...]:
    dirs: list[str] = []
    in_list = False
    for line in stderr.splitlines():
        if '#include <...> search starts here:' in line:
            in_list = True
            continue
        if in_list:
            if line.startswith('End of search list.'):
                break
            entry = line.strip()
            if entry.endswith(' (framework directory)'):
                continue
            if entry and os.path.isdir(entry):
                dirs.append(os.path.realpath(entry))
    return tuple(dict.fromkeys(dirs))


def _parse_library_search_dirs(stdout: str) -> tuple[str, ...]:
    dirs: list[str] = []
    for line in stdout.splitlines():
        if line.startswith('libraries: ='):
            raw = line.split('=', 1)[1]
            for part in raw.split(os.pathsep):
                part = part.strip()
                if part and os.path.isdir(part):
                    dirs.append(os.path.realpath(part))
    return tuple(dict.fromkeys(dirs))


class HostToolchainProber:
    """Queries a host C compiler once to capture distro/SDK paths into a PlatformBundle."""

    def __init__(
            self,
            *,
            cc: str = 'cc',
            target: TargetSpec | None = None,
    ) -> None:
        super().__init__()

        self._cc = cc
        self._target = target if target is not None else host_target()

    def probe(self, *, name: str | None = None) -> PlatformBundle:
        inc_proc = subprocess.run(
            [self._cc, '-E', '-Wp,-v', '-x', 'c', os.devnull],
            capture_output=True,
            text=True,
            check=False,
        )
        if inc_proc.returncode != 0:
            raise ConfigError(f'host probe via {self._cc!r} failed: {inc_proc.stderr.strip()}')

        lib_proc = subprocess.run(
            [self._cc, '-print-search-dirs'],
            capture_output=True,
            text=True,
            check=False,
        )
        inc_dirs = _parse_include_search_dirs(inc_proc.stderr)
        lib_dirs = _parse_library_search_dirs(lib_proc.stdout) if lib_proc.returncode == 0 else ()

        # Exclude GCC's private compiler-internal header dir when our own builtin headers are enabled so
        # compiler-specific `#include_next` / `__INT_LEAST*` macros don't conflict with freestanding headers.
        filtered_inc = tuple(
            d for d in inc_dirs
            if '/lib/gcc/' not in d and '/lib/clang/' not in d
        )

        # Fallback standard POSIX library directories if -print-search-dirs omitted multiarch dirs.
        extra_lib_dirs = [
            d for d in (
                '/lib/x86_64-linux-gnu',
                '/usr/lib/x86_64-linux-gnu',
                '/lib/aarch64-linux-gnu',
                '/usr/lib/aarch64-linux-gnu',
                '/lib64',
                '/usr/lib64',
                '/usr/lib',
            )
            if os.path.isdir(d)
        ]
        all_lib_dirs = tuple(dict.fromkeys([*lib_dirs, *extra_lib_dirs]))

        return PlatformBundle(
            name=name or f'host-{self._target.name}',
            target=self._target,
            preprocess=PreprocessConfig(
                system_include_dirs=filtered_inc,
                include_builtin_headers=True,
                gnu_compat_shims=False,
            ),
            link=LinkConfig(
                target=self._target,
                library_dirs=all_lib_dirs,
                libraries=('c',),
                dynamic_linker=self._target.default_dynamic_linker,
                crt_mode=CrtMode.BUILTIN_LIBC,
            ),
            use_host_fs=True,
        )
