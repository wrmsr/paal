import platform
import subprocess
import sys

from . import _rt
from .utils import dataclasses as dc


##


# Architecture-scoped 64-bit CPU capability bitmasks.
# `CPU_CAP_BASELINE` (0) is the lowest-supported portable baseline for `arch` on Linux (and x86-64-v1 on amd64).
# An artifact requiring `required_caps` is loadable on a host advertising `host_caps` iff
# `(required_caps & host_caps) == required_caps`.
CPU_CAP_BASELINE: int = 0
CPU_CAP_ARM64_LSE: int = 1 << 0
CPU_CAP_AMD64_POPCNT: int = 1 << 0
CPU_CAP_AMD64_AVX2: int = 1 << 1

_ARCH_CPU_CAP_NAMES: dict[str, tuple[tuple[int, str], ...]] = {
    'arm64': (
        (CPU_CAP_ARM64_LSE, 'lse'),
    ),
    'amd64': (
        (CPU_CAP_AMD64_POPCNT, 'popcnt'),
        (CPU_CAP_AMD64_AVX2, 'avx2'),
    ),
}


_LINUX_ARM64_LSE: bool | None = None
_AMD64_POPCNT: bool | None = None
_AMD64_AVX2: bool | None = None


def _probe_linux_arm64_lse() -> bool:
    global _LINUX_ARM64_LSE  # noqa: PLW0603
    cached = _LINUX_ARM64_LSE
    if cached is not None:
        return cached
    found = False
    if platform.machine() in ('aarch64', 'arm64'):
        try:
            with open('/proc/cpuinfo', encoding='ascii', errors='ignore') as f:
                for line in f:
                    if line.startswith('Features'):
                        found = 'atomics' in line.split()
                        break
        except OSError:
            pass
    _LINUX_ARM64_LSE = found
    return found


def _probe_amd64_popcnt(plat: str) -> bool:
    global _AMD64_POPCNT  # noqa: PLW0603
    cached = _AMD64_POPCNT
    if cached is not None:
        return cached
    found = False
    if platform.machine() in ('x86_64', 'AMD64'):
        if plat == 'darwin':
            try:
                out = subprocess.check_output(
                    ['sysctl', '-n', 'hw.optional.popcnt'],
                    text=True,
                    stderr=subprocess.DEVNULL,
                ).strip()
                found = out == '1'
            except (OSError, subprocess.SubprocessError):
                pass
        else:
            try:
                with open('/proc/cpuinfo', encoding='ascii', errors='ignore') as f:
                    for line in f:
                        if line.startswith('flags'):
                            found = 'popcnt' in line.split()
                            break
            except OSError:
                pass
    _AMD64_POPCNT = found
    return found


def _probe_amd64_avx2(plat: str) -> bool:
    global _AMD64_AVX2  # noqa: PLW0603
    cached = _AMD64_AVX2
    if cached is not None:
        return cached
    found = False
    if platform.machine() in ('x86_64', 'AMD64'):
        if plat == 'darwin':
            try:
                out = subprocess.check_output(
                    ['sysctl', '-n', 'hw.optional.avx2_0'],
                    text=True,
                    stderr=subprocess.DEVNULL,
                ).strip()
                found = out == '1'
            except (OSError, subprocess.SubprocessError):
                pass
        else:
            try:
                with open('/proc/cpuinfo', encoding='ascii', errors='ignore') as f:
                    for line in f:
                        if line.startswith('flags'):
                            found = 'avx2' in line.split()
                            break
            except OSError:
                pass
    _AMD64_AVX2 = found
    return found


def baseline_cpu_caps(arch: str, platform_name: str) -> int:
    """
    Lowest-supported portable CPU capability bitmask for distributed wheels on `(arch, platform_name)`.
    - `linux/arm64`: `0` (ARMv8.0-A, `lse=False`, supports older chips such as RPi 3/4 and Graviton1).
    - `darwin/arm64`: `CPU_CAP_ARM64_LSE` (all Apple Silicon M-series support ARMv8.4+ LSE).
    - `amd64`: `0` (x86-64-v1 baseline).
    """

    if arch == 'arm64' and platform_name == 'darwin':
        return CPU_CAP_ARM64_LSE
    return CPU_CAP_BASELINE


def host_cpu_caps(arch: str, platform_name: str | None = None) -> int:
    """CPU capability bitmask supported by the current host for `arch`."""

    plat = getattr(sys, 'platform') if platform_name is None else platform_name
    if arch == 'arm64':
        if plat == 'darwin':
            return CPU_CAP_ARM64_LSE
        if _probe_linux_arm64_lse():
            return CPU_CAP_ARM64_LSE
        return CPU_CAP_BASELINE
    if arch == 'amd64':
        caps = CPU_CAP_BASELINE
        if _probe_amd64_popcnt(plat):
            caps |= CPU_CAP_AMD64_POPCNT
        if _probe_amd64_avx2(plat):
            caps |= CPU_CAP_AMD64_AVX2
        return caps
    return CPU_CAP_BASELINE


def caps_compatible(required_caps: int, available_caps: int) -> bool:
    """Return True iff every capability bit required by `required_caps` is present in `available_caps`."""

    return (required_caps & available_caps) == required_caps


def format_cpu_caps(arch: str, caps: int) -> str:
    """Human-readable representation of a `cpu_caps` bitmask for `arch`."""

    if caps == 0:
        return 'baseline'
    names: list[str] = []
    rem = caps
    for bit, name in _ARCH_CPU_CAP_NAMES.get(arch, ()):
        if rem & bit:
            names.append(name)
            rem &= ~bit
    if rem:
        names.append(f'0x{rem:x}')
    return '+'.join(names)


def parse_cpu_caps(arch: str, spec: str, *, platform_name: str | None = None) -> int:
    """Parse a human-readable `cpu_caps` spec (`'baseline'`, `'host'`, `'lse'`, `'lse+...'`, hex, or int)."""

    raw = spec.strip().lower()
    if not raw or raw in ('baseline', '0', 'none'):
        if raw == 'baseline':
            plat = getattr(sys, 'platform') if platform_name is None else platform_name
            return baseline_cpu_caps(arch, plat)
        return 0
    if raw == 'host':
        return host_cpu_caps(arch, platform_name)
    if raw.startswith('0x'):
        return int(raw, 16)
    if raw.isdigit():
        return int(raw)

    by_name = {name: bit for bit, name in _ARCH_CPU_CAP_NAMES.get(arch, ())}
    out = 0
    for tok in raw.split('+'):
        t = tok.strip()
        if not t or t == 'baseline':
            continue
        if t.startswith('0x'):
            out |= int(t, 16)
        elif t in by_name:
            out |= by_name[t]
        else:
            raise ValueError(f'unknown cpu capability {t!r} for arch {arch!r}')
    return out


@dc.dataclass(frozen=True, slots=True)
class Target:
    arch: str
    platform: str
    cpu_caps: int | None = None

    @property
    def effective_cpu_caps(self) -> int:
        if self.cpu_caps is not None:
            return self.cpu_caps
        return host_cpu_caps(self.arch, self.platform)


def get_native_target() -> Target:
    info = _rt.get_build_info()
    arch = info['machine']
    plat = info['platform']
    return Target(
        arch=arch,
        platform=plat,
        cpu_caps=host_cpu_caps(arch, plat),
    )
