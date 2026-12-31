"""Target ABI, architecture, and platform specifications for `paal.tools.c`."""
import platform
import sys
import typing as ta

from ...asm.arches import Arch
from ...utils import check
from ...utils import dataclasses as dc
from ...utils import marshal as msh
from ...utils.enum import Enum
from .errors import ConfigError


##


class TargetOs(Enum):
    LINUX = 'linux'
    DARWIN = 'darwin'


class ObjFormat(Enum):
    ELF = 'elf'
    MACHO = 'macho'


class ByteOrder(Enum):
    LITTLE = 'little'
    BIG = 'big'


# Compiler-predefined IEEE-754 floating-point and LP64 integer limit macros shared across supported targets.
# Long double arithmetic lowers to IEEE binary64 (exact on arm64-darwin and honest everywhere else).
_COMMON_LIMIT_DEFINES: ta.Mapping[str, str] = frozendict({
    '__FLT_RADIX__': '2',
    '__FLT_EVAL_METHOD__': '0',
    '__FINITE_MATH_ONLY__': '0',
    '__DECIMAL_DIG__': '17',
    '__FLT_MANT_DIG__': '24',
    '__FLT_DIG__': '6',
    '__FLT_DECIMAL_DIG__': '9',
    '__FLT_MIN_EXP__': '(-125)',
    '__FLT_MIN_10_EXP__': '(-37)',
    '__FLT_MAX_EXP__': '128',
    '__FLT_MAX_10_EXP__': '38',
    '__FLT_MIN__': '1.17549435e-38F',
    '__FLT_MAX__': '3.40282347e+38F',
    '__FLT_NORM_MAX__': '3.40282347e+38F',
    '__FLT_EPSILON__': '1.19209290e-7F',
    '__FLT_DENORM_MIN__': '1.40129846e-45F',
    '__FLT_HAS_DENORM__': '1',
    '__FLT_HAS_INFINITY__': '1',
    '__FLT_HAS_QUIET_NAN__': '1',
    '__DBL_MANT_DIG__': '53',
    '__DBL_DIG__': '15',
    '__DBL_DECIMAL_DIG__': '17',
    '__DBL_MIN_EXP__': '(-1021)',
    '__DBL_MIN_10_EXP__': '(-307)',
    '__DBL_MAX_EXP__': '1024',
    '__DBL_MAX_10_EXP__': '308',
    '__DBL_MIN__': '2.2250738585072014e-308',
    '__DBL_MAX__': '1.7976931348623157e+308',
    '__DBL_NORM_MAX__': '1.7976931348623157e+308',
    '__DBL_EPSILON__': '2.2204460492503131e-16',
    '__DBL_DENORM_MIN__': '4.9406564584124654e-324',
    '__DBL_HAS_DENORM__': '1',
    '__DBL_HAS_INFINITY__': '1',
    '__DBL_HAS_QUIET_NAN__': '1',
    '__LDBL_MANT_DIG__': '53',
    '__LDBL_DIG__': '15',
    '__LDBL_DECIMAL_DIG__': '17',
    '__LDBL_MIN_EXP__': '(-1021)',
    '__LDBL_MIN_10_EXP__': '(-307)',
    '__LDBL_MAX_EXP__': '1024',
    '__LDBL_MAX_10_EXP__': '308',
    '__LDBL_MIN__': '2.2250738585072014e-308L',
    '__LDBL_MAX__': '1.7976931348623157e+308L',
    '__LDBL_NORM_MAX__': '1.7976931348623157e+308L',
    '__LDBL_EPSILON__': '2.2204460492503131e-16L',
    '__LDBL_DENORM_MIN__': '4.9406564584124654e-324L',
    '__LDBL_HAS_DENORM__': '1',
    '__LDBL_HAS_INFINITY__': '1',
    '__LDBL_HAS_QUIET_NAN__': '1',
    '__SCHAR_MAX__': '127',
    '__SCHAR_WIDTH__': '8',
    '__SHRT_MAX__': '32767',
    '__SHRT_WIDTH__': '16',
    '__INT_MAX__': '2147483647',
    '__INT_WIDTH__': '32',
    '__LONG_MAX__': '9223372036854775807L',
    '__LONG_WIDTH__': '64',
    '__LONG_LONG_MAX__': '9223372036854775807LL',
    '__LONG_LONG_WIDTH__': '64',
    '__SIZE_MAX__': '18446744073709551615UL',
    '__SIZE_WIDTH__': '64',
    '__PTRDIFF_MAX__': '9223372036854775807L',
    '__PTRDIFF_WIDTH__': '64',
    '__INTPTR_MAX__': '9223372036854775807L',
    '__INTPTR_WIDTH__': '64',
    '__UINTPTR_MAX__': '18446744073709551615UL',
    '__INTMAX_MAX__': '9223372036854775807L',
    '__INTMAX_WIDTH__': '64',
    '__UINTMAX_MAX__': '18446744073709551615UL',
    '__INT8_MAX__': '127',
    '__INT16_MAX__': '32767',
    '__INT32_MAX__': '2147483647',
    '__INT64_MAX__': '9223372036854775807L',
    '__UINT8_MAX__': '255',
    '__UINT16_MAX__': '65535',
    '__UINT32_MAX__': '4294967295U',
    '__UINT64_MAX__': '18446744073709551615UL',
    '__POINTER_WIDTH__': '64',
})


@msh.set_marshal_via(msh.FuncMarshaler(lambda _ctx, o: check.isinstance(o, TargetSpec).name))
@msh.set_unmarshal_via(msh.FuncUnmarshaler(lambda _ctx, v: parse_target(check.isinstance(v, str))))
@dc.dataclass(frozen=True, slots=True)
class TargetSpec:
    """Complete target architecture, OS, and C data-model specification (LP64)."""

    name: str
    arch: Arch
    os: TargetOs
    obj_format: ObjFormat
    qbe_target: str
    byte_order: ByteOrder = ByteOrder.LITTLE
    symbol_prefix: str = ''
    page_size: int = 4096
    default_base_addr: int = 0x400000
    default_dynamic_linker: str | None = None

    # LP64 data model sizes and alignments (in bytes).
    char_signed: bool = True
    ptr_size: int = 8
    ptr_align: int = 8
    short_size: int = 2
    short_align: int = 2
    int_size: int = 4
    int_align: int = 4
    long_size: int = 8
    long_align: int = 8
    long_long_size: int = 8
    long_long_align: int = 8
    float_size: int = 4
    float_align: int = 4
    double_size: int = 8
    double_align: int = 8
    long_double_size: int = 8
    long_double_align: int = 8
    max_align: int = 16

    def mangle_symbol(self, name: str) -> str:
        if self.symbol_prefix and not name.startswith(self.symbol_prefix):
            return self.symbol_prefix + name
        return name

    def builtin_defines(self) -> ta.Mapping[str, str]:
        wchar_unsigned = self.arch is Arch.ARM64 and self.os is TargetOs.LINUX
        wint_signed = self.os is TargetOs.DARWIN
        byte_order = '1234' if self.byte_order is ByteOrder.LITTLE else '4321'

        defs: dict[str, str] = {
            '__STDC__': '1',
            '__STDC_HOSTED__': '1',
            '__STDC_VERSION__': '201112L',
            '__STDC_NO_COMPLEX__': '1',
            '__STDC_NO_VLA__': '1',
            '__PAAL_CC__': '1',
            '__VERSION__': '"paal-c 0.1"',
            '__GNUC__': '4',
            '__GNUC_MINOR__': '2',
            '__GNUC_PATCHLEVEL__': '1',
            '__GNUC_STDC_INLINE__': '1',
            '__LP64__': '1',
            '_LP64': '1',
            '__BYTE_ORDER__': byte_order,
            '__FLOAT_WORD_ORDER__': byte_order,
            '__ORDER_LITTLE_ENDIAN__': '1234',
            '__ORDER_BIG_ENDIAN__': '4321',
            '__ORDER_PDP_ENDIAN__': '3412',
            '__CHAR_BIT__': '8',
            '__SIZEOF_SHORT__': str(self.short_size),
            '__SIZEOF_INT__': str(self.int_size),
            '__SIZEOF_LONG__': str(self.long_size),
            '__SIZEOF_LONG_LONG__': str(self.long_long_size),
            '__SIZEOF_POINTER__': str(self.ptr_size),
            '__SIZEOF_SIZE_T__': str(self.ptr_size),
            '__SIZEOF_PTRDIFF_T__': str(self.ptr_size),
            '__SIZEOF_FLOAT__': str(self.float_size),
            '__SIZEOF_DOUBLE__': str(self.double_size),
            '__SIZEOF_LONG_DOUBLE__': str(self.long_double_size),
            '__SIZE_TYPE__': 'unsigned long',
            '__PTRDIFF_TYPE__': 'long',
            '__WCHAR_TYPE__': 'unsigned int' if wchar_unsigned else 'int',
            '__WCHAR_WIDTH__': '32',
            '__WCHAR_MAX__': '4294967295U' if wchar_unsigned else '2147483647',
            '__WCHAR_MIN__': '0U' if wchar_unsigned else '(-2147483647 - 1)',
            '__WINT_TYPE__': 'int' if wint_signed else 'unsigned int',
            '__WINT_WIDTH__': '32',
            '__WINT_MAX__': '2147483647' if wint_signed else '4294967295U',
            '__WINT_MIN__': '(-2147483647 - 1)' if wint_signed else '0U',
            '__INT8_TYPE__': 'signed char',
            '__INT16_TYPE__': 'short',
            '__INT32_TYPE__': 'int',
            '__INT64_TYPE__': 'long',
            '__UINT8_TYPE__': 'unsigned char',
            '__UINT16_TYPE__': 'unsigned short',
            '__UINT32_TYPE__': 'unsigned int',
            '__UINT64_TYPE__': 'unsigned long',
            '__INTMAX_TYPE__': 'long',
            '__UINTMAX_TYPE__': 'unsigned long',
            '__INTPTR_TYPE__': 'long',
            '__UINTPTR_TYPE__': 'unsigned long',
            '__USER_LABEL_PREFIX__': self.symbol_prefix,
            '__ATOMIC_RELAXED': '0',
            '__ATOMIC_CONSUME': '1',
            '__ATOMIC_ACQUIRE': '2',
            '__ATOMIC_RELEASE': '3',
            '__ATOMIC_ACQ_REL': '4',
            '__ATOMIC_SEQ_CST': '5',
            **_COMMON_LIMIT_DEFINES,
        }

        if self.byte_order is ByteOrder.LITTLE:
            defs['__LITTLE_ENDIAN__'] = '1'
        else:
            defs['__BIG_ENDIAN__'] = '1'

        if not self.char_signed:
            defs['__CHAR_UNSIGNED__'] = '1'

        if wchar_unsigned:
            defs['__WCHAR_UNSIGNED__'] = '1'

        if self.arch is Arch.AMD64:
            defs['__x86_64__'] = '1'
            defs['__x86_64'] = '1'
            defs['__amd64__'] = '1'
            defs['__amd64'] = '1'
        elif self.arch is Arch.ARM64:
            defs['__aarch64__'] = '1'
            defs['__arm64__'] = '1'
            defs['__arm64'] = '1'
            defs['__AARCH64EL__'] = '1'
            defs['__ARM_ARCH'] = '8'
            defs['__ARM_64BIT_STATE'] = '1'
            defs['__ARM_ARCH_ISA_A64'] = '1'

        if self.os is TargetOs.LINUX:
            defs['__linux__'] = '1'
            defs['__linux'] = '1'
            defs['__unix__'] = '1'
            defs['__unix'] = '1'
            defs['__ELF__'] = '1'
        elif self.os is TargetOs.DARWIN:
            defs['__APPLE__'] = '1'
            defs['__MACH__'] = '1'
            defs['__APPLE_CC__'] = '6000'
            defs['__DYNAMIC__'] = '1'
            defs['__ENVIRONMENT_MAC_OS_X_VERSION_MIN_REQUIRED__'] = '120000'
            defs['__ENVIRONMENT_OS_VERSION_MIN_REQUIRED__'] = '120000'

        return defs


##


def target_linux_amd64() -> TargetSpec:
    return TargetSpec(
        name='amd64-linux',
        arch=Arch.AMD64,
        os=TargetOs.LINUX,
        obj_format=ObjFormat.ELF,
        qbe_target='amd64_sysv',
        symbol_prefix='',
        page_size=4096,
        default_base_addr=0x400000,
        default_dynamic_linker='/lib64/ld-linux-x86-64.so.2',
        char_signed=True,
        long_double_size=16,
        long_double_align=16,
    )


def target_linux_arm64() -> TargetSpec:
    return TargetSpec(
        name='arm64-linux',
        arch=Arch.ARM64,
        os=TargetOs.LINUX,
        obj_format=ObjFormat.ELF,
        qbe_target='arm64',
        symbol_prefix='',
        page_size=4096,
        default_base_addr=0x400000,
        default_dynamic_linker='/lib/ld-linux-aarch64.so.1',
        char_signed=False,
        long_double_size=16,
        long_double_align=16,
    )


def target_darwin_amd64() -> TargetSpec:
    return TargetSpec(
        name='amd64-darwin',
        arch=Arch.AMD64,
        os=TargetOs.DARWIN,
        obj_format=ObjFormat.MACHO,
        qbe_target='amd64_apple',
        symbol_prefix='_',
        page_size=4096,
        default_base_addr=0x100000000,
        default_dynamic_linker='/usr/lib/dyld',
        char_signed=True,
        long_double_size=16,
        long_double_align=16,
    )


def target_darwin_arm64() -> TargetSpec:
    return TargetSpec(
        name='arm64-darwin',
        arch=Arch.ARM64,
        os=TargetOs.DARWIN,
        obj_format=ObjFormat.MACHO,
        qbe_target='arm64_apple',
        symbol_prefix='_',
        page_size=16384,
        default_base_addr=0x100000000,
        default_dynamic_linker='/usr/lib/dyld',
        char_signed=True,
        long_double_size=8,
        long_double_align=8,
    )


_TARGETS: ta.Mapping[str, ta.Callable[[], TargetSpec]] = {
    'amd64-linux': target_linux_amd64,
    'x86_64-linux': target_linux_amd64,
    'amd64_sysv': target_linux_amd64,
    'arm64-linux': target_linux_arm64,
    'aarch64-linux': target_linux_arm64,
    'arm64': target_linux_arm64,
    'amd64-darwin': target_darwin_amd64,
    'x86_64-darwin': target_darwin_amd64,
    'amd64_apple': target_darwin_amd64,
    'arm64-darwin': target_darwin_arm64,
    'aarch64-darwin': target_darwin_arm64,
    'arm64_apple': target_darwin_arm64,
}


def parse_target(name: str) -> TargetSpec:
    key = name.strip().lower()
    factory = _TARGETS.get(key)
    if factory is None:
        known = ', '.join(sorted({'amd64-linux', 'arm64-linux', 'amd64-darwin', 'arm64-darwin'}))
        raise ConfigError(f'unknown target {name!r} (expected one of: {known})')
    return factory()


def host_target() -> TargetSpec:
    mach = platform.machine().lower()
    plat = getattr(sys, 'platform')
    if plat == 'darwin':
        if mach in ('arm64', 'aarch64'):
            return target_darwin_arm64()
        return target_darwin_amd64()
    if mach in ('arm64', 'aarch64'):
        return target_linux_arm64()
    return target_linux_amd64()
