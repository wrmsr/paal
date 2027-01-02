"""Freestanding compiler-provided C11 headers mounted into the VFS."""
import posixpath

from ....asm.arches import Arch
from ..targets import TargetOs
from ..targets import TargetSpec
from ..vfs import DictFs


##


BUILTIN_INCLUDE_DIR = '/__paal_c__/include'


def _stdarg_header(target: TargetSpec) -> str:
    if target.arch is Arch.AMD64:
        va_decl = (
            'typedef struct {\n'
            '    unsigned int gp_offset;\n'
            '    unsigned int fp_offset;\n'
            '    void *overflow_arg_area;\n'
            '    void *reg_save_area;\n'
            '} __builtin_va_list[1];\n'
        )
    elif target.os is TargetOs.DARWIN:
        va_decl = 'typedef char *__builtin_va_list;\n'
    else:
        va_decl = (
            'typedef struct __va_list {\n'
            '    void *__stack;\n'
            '    void *__gr_top;\n'
            '    void *__vr_top;\n'
            '    int __gr_offs;\n'
            '    int __vr_offs;\n'
            '} __builtin_va_list;\n'
        )
    return (
        '#ifndef _PAAL_C_STDARG_H\n'
        '#define _PAAL_C_STDARG_H\n'
        f'{va_decl}'
        'typedef __builtin_va_list va_list;\n'
        'typedef __builtin_va_list __gnuc_va_list;\n'
        'typedef __builtin_va_list __isoc_va_list;\n'
        '#define __DEFINED_va_list\n'
        '#define __DEFINED___isoc_va_list\n'
        '#define va_start(ap, last) __builtin_va_start(ap, last)\n'
        '#define va_arg(ap, type) __builtin_va_arg(ap, type)\n'
        '#define va_end(ap) ((void)0)\n'
        '#define va_copy(dst, src) __builtin_va_copy(dst, src)\n'
        '#endif\n'
    )


def _stddef_header(target: TargetSpec) -> str:
    wchar_ty = 'unsigned int' if (target.arch is Arch.ARM64 and target.os is TargetOs.LINUX) else 'int'
    return (
        '#ifndef _PAAL_C_STDDEF_H\n'
        '#define _PAAL_C_STDDEF_H\n'
        'typedef unsigned long size_t;\n'
        'typedef long ptrdiff_t;\n'
        f'typedef {wchar_ty} wchar_t;\n'
        'typedef struct { long long __ll; double __d; } max_align_t;\n'
        '#define __DEFINED_size_t\n'
        '#define __DEFINED_ptrdiff_t\n'
        '#define __DEFINED_wchar_t\n'
        '#define __DEFINED_max_align_t\n'
        '#ifndef NULL\n'
        '#define NULL ((void *)0)\n'
        '#endif\n'
        '#define offsetof(type, member) __builtin_offsetof(type, member)\n'
        '#endif\n'
    )


def _stdbool_header() -> str:
    return (
        '#ifndef _PAAL_C_STDBOOL_H\n'
        '#define _PAAL_C_STDBOOL_H\n'
        '#define bool _Bool\n'
        '#define true 1\n'
        '#define false 0\n'
        '#define __bool_true_false_are_defined 1\n'
        '#endif\n'
    )


def _stdint_header() -> str:
    return (
        '#ifndef _PAAL_C_STDINT_H\n'
        '#define _PAAL_C_STDINT_H\n'
        'typedef signed char int8_t;\n'
        'typedef short int16_t;\n'
        'typedef int int32_t;\n'
        'typedef long int64_t;\n'
        'typedef unsigned char uint8_t;\n'
        'typedef unsigned short uint16_t;\n'
        'typedef unsigned int uint32_t;\n'
        'typedef unsigned long uint64_t;\n'
        'typedef int8_t int_least8_t;\n'
        'typedef int16_t int_least16_t;\n'
        'typedef int32_t int_least32_t;\n'
        'typedef int64_t int_least64_t;\n'
        'typedef uint8_t uint_least8_t;\n'
        'typedef uint16_t uint_least16_t;\n'
        'typedef uint32_t uint_least32_t;\n'
        'typedef uint64_t uint_least64_t;\n'
        'typedef int8_t int_fast8_t;\n'
        'typedef long int_fast16_t;\n'
        'typedef long int_fast32_t;\n'
        'typedef long int_fast64_t;\n'
        'typedef uint8_t uint_fast8_t;\n'
        'typedef unsigned long uint_fast16_t;\n'
        'typedef unsigned long uint_fast32_t;\n'
        'typedef unsigned long uint_fast64_t;\n'
        'typedef long intptr_t;\n'
        'typedef unsigned long uintptr_t;\n'
        'typedef long intmax_t;\n'
        'typedef unsigned long uintmax_t;\n'
        '#define INT8_MIN (-128)\n'
        '#define INT8_MAX 127\n'
        '#define UINT8_MAX 255\n'
        '#define INT16_MIN (-32768)\n'
        '#define INT16_MAX 32767\n'
        '#define UINT16_MAX 65535\n'
        '#define INT32_MIN (-2147483647 - 1)\n'
        '#define INT32_MAX 2147483647\n'
        '#define UINT32_MAX 4294967295U\n'
        '#define INT64_MIN (-9223372036854775807L - 1)\n'
        '#define INT64_MAX 9223372036854775807L\n'
        '#define UINT64_MAX 18446744073709551615UL\n'
        '#define INTPTR_MIN INT64_MIN\n'
        '#define INTPTR_MAX INT64_MAX\n'
        '#define UINTPTR_MAX UINT64_MAX\n'
        '#define INTMAX_MIN INT64_MIN\n'
        '#define INTMAX_MAX INT64_MAX\n'
        '#define UINTMAX_MAX UINT64_MAX\n'
        '#define SIZE_MAX UINT64_MAX\n'
        '#define PTRDIFF_MIN INT64_MIN\n'
        '#define PTRDIFF_MAX INT64_MAX\n'
        '#define INT8_C(x) x\n'
        '#define INT16_C(x) x\n'
        '#define INT32_C(x) x\n'
        '#define INT64_C(x) x ## L\n'
        '#define UINT8_C(x) x\n'
        '#define UINT16_C(x) x\n'
        '#define UINT32_C(x) x ## U\n'
        '#define UINT64_C(x) x ## UL\n'
        '#define INTMAX_C(x) x ## L\n'
        '#define UINTMAX_C(x) x ## UL\n'
        '#endif\n'
    )


def _limits_header(target: TargetSpec) -> str:
    char_min = '-128' if target.char_signed else '0'
    char_max = '127' if target.char_signed else '255'
    defs = [
        ('CHAR_BIT', '8'),
        ('SCHAR_MIN', '(-128)'),
        ('SCHAR_MAX', '127'),
        ('UCHAR_MAX', '255'),
        ('CHAR_MIN', f'({char_min})'),
        ('CHAR_MAX', f'({char_max})'),
        ('SHRT_MIN', '(-32768)'),
        ('SHRT_MAX', '32767'),
        ('USHRT_MAX', '65535'),
        ('INT_MIN', '(-2147483647 - 1)'),
        ('INT_MAX', '2147483647'),
        ('UINT_MAX', '4294967295U'),
        ('LONG_MIN', '(-9223372036854775807L - 1)'),
        ('LONG_MAX', '9223372036854775807L'),
        ('ULONG_MAX', '18446744073709551615UL'),
        ('LLONG_MIN', '(-9223372036854775807LL - 1)'),
        ('LLONG_MAX', '9223372036854775807LL'),
        ('ULLONG_MAX', '18446744073709551615ULL'),
        ('SSIZE_MAX', 'LONG_MAX'),
    ]
    lines = [
        '#ifndef _PAAL_C_LIMITS_H',
        '#define _PAAL_C_LIMITS_H',
        '#ifndef _GCC_LIMITS_H_',
        '#define _GCC_LIMITS_H_',
        '#endif',
    ]
    for k, v in defs:
        if k == 'SSIZE_MAX':
            continue
        lines.append(f'#ifndef {k}')
        lines.append(f'#define {k} {v}')
        lines.append('#endif')
    lines.extend([
        '#if __has_include_next(<limits.h>)',
        '#include_next <limits.h>',
        '#endif',
        '#ifndef SSIZE_MAX',
        '#define SSIZE_MAX LONG_MAX',
        '#endif',
        '#endif\n',
    ])
    return '\n'.join(lines)


def _float_header() -> str:
    return (
        '#ifndef _PAAL_C_FLOAT_H\n'
        '#define _PAAL_C_FLOAT_H\n'
        '#define FLT_RADIX 2\n'
        '#define FLT_ROUNDS 1\n'
        '#define FLT_EVAL_METHOD 0\n'
        '#define FLT_MANT_DIG 24\n'
        '#define DBL_MANT_DIG 53\n'
        '#define LDBL_MANT_DIG 53\n'
        '#define FLT_DIG 6\n'
        '#define DBL_DIG 15\n'
        '#define LDBL_DIG 15\n'
        '#define DECIMAL_DIG 17\n'
        '#define FLT_DECIMAL_DIG 9\n'
        '#define DBL_DECIMAL_DIG 17\n'
        '#define LDBL_DECIMAL_DIG 17\n'
        '#define FLT_MIN_EXP (-125)\n'
        '#define DBL_MIN_EXP (-1021)\n'
        '#define LDBL_MIN_EXP (-1021)\n'
        '#define FLT_MIN_10_EXP (-37)\n'
        '#define DBL_MIN_10_EXP (-307)\n'
        '#define LDBL_MIN_10_EXP (-307)\n'
        '#define FLT_MAX_EXP 128\n'
        '#define DBL_MAX_EXP 1024\n'
        '#define LDBL_MAX_EXP 1024\n'
        '#define FLT_MAX_10_EXP 38\n'
        '#define DBL_MAX_10_EXP 308\n'
        '#define LDBL_MAX_10_EXP 308\n'
        '#define FLT_EPSILON 1.19209290e-7F\n'
        '#define DBL_EPSILON 2.2204460492503131e-16\n'
        '#define LDBL_EPSILON 2.2204460492503131e-16L\n'
        '#define FLT_MIN 1.17549435e-38F\n'
        '#define DBL_MIN 2.2250738585072014e-308\n'
        '#define LDBL_MIN 2.2250738585072014e-308L\n'
        '#define FLT_MAX 3.40282347e+38F\n'
        '#define DBL_MAX 1.7976931348623157e+308\n'
        '#define LDBL_MAX 1.7976931348623157e+308L\n'
        '#define FLT_TRUE_MIN 1.40129846e-45F\n'
        '#define DBL_TRUE_MIN 4.9406564584124654e-324\n'
        '#define LDBL_TRUE_MIN 4.9406564584124654e-324L\n'
        '#define FLT_HAS_SUBNORM 1\n'
        '#define DBL_HAS_SUBNORM 1\n'
        '#define LDBL_HAS_SUBNORM 1\n'
        '#endif\n'
    )


def _stdalign_header() -> str:
    return (
        '#ifndef _PAAL_C_STDALIGN_H\n'
        '#define _PAAL_C_STDALIGN_H\n'
        '#define alignas _Alignas\n'
        '#define alignof _Alignof\n'
        '#define __alignas_is_defined 1\n'
        '#define __alignof_is_defined 1\n'
        '#endif\n'
    )


def _stdnoreturn_header() -> str:
    return (
        '#ifndef _PAAL_C_STDNORETURN_H\n'
        '#define _PAAL_C_STDNORETURN_H\n'
        '#define noreturn _Noreturn\n'
        '#endif\n'
    )


def _stdckdint_header() -> str:
    return (
        '#ifndef _PAAL_C_STDCKDINT_H\n'
        '#define _PAAL_C_STDCKDINT_H\n'
        '#define __STDC_VERSION_STDCKDINT_H__ 202311L\n'
        '#define ckd_add(r, a, b) __builtin_add_overflow((a), (b), (r))\n'
        '#define ckd_sub(r, a, b) __builtin_sub_overflow((a), (b), (r))\n'
        '#define ckd_mul(r, a, b) __builtin_mul_overflow((a), (b), (r))\n'
        '#endif\n'
    )


def _inttypes_header() -> str:
    lines = [
        '#ifndef _PAAL_C_INTTYPES_H',
        '#define _PAAL_C_INTTYPES_H',
        '#include <stdint.h>',
        'typedef struct { long quot; long rem; } imaxdiv_t;',
        'extern intmax_t imaxabs(intmax_t n);',
        'extern imaxdiv_t imaxdiv(intmax_t numer, intmax_t denom);',
        'extern intmax_t strtoimax(const char *nptr, char **endptr, int base);',
        'extern uintmax_t strtoumax(const char *nptr, char **endptr, int base);',
    ]
    for kind in ('d', 'i', 'o', 'u', 'x', 'X'):
        for w, pfx in (
            ('8', ''), ('16', ''), ('32', ''), ('64', 'l'),
            ('LEAST8', ''), ('LEAST16', ''), ('LEAST32', ''), ('LEAST64', 'l'),
            ('FAST8', ''), ('FAST16', 'l'), ('FAST32', 'l'), ('FAST64', 'l'),
            ('MAX', 'l'), ('PTR', 'l'),
        ):
            lines.append(f'#define PRI{kind}{w} "{pfx}{kind}"')
        if kind != 'X':
            for w, pfx in (
                ('8', 'hh'), ('16', 'h'), ('32', ''), ('64', 'l'),
                ('LEAST8', 'hh'), ('LEAST16', 'h'), ('LEAST32', ''), ('LEAST64', 'l'),
                ('FAST8', 'hh'), ('FAST16', 'l'), ('FAST32', 'l'), ('FAST64', 'l'),
                ('MAX', 'l'), ('PTR', 'l'),
            ):
                lines.append(f'#define SCN{kind}{w} "{pfx}{kind}"')
    lines.append('#endif\n')
    return '\n'.join(lines)


def _stdatomic_header() -> str:
    return (
        '#ifndef _PAAL_C_STDATOMIC_H\n'
        '#define _PAAL_C_STDATOMIC_H\n'
        '#include <stddef.h>\n'
        '#include <stdint.h>\n'
        'typedef enum memory_order {\n'
        '    memory_order_relaxed = 0,\n'
        '    memory_order_consume = 1,\n'
        '    memory_order_acquire = 2,\n'
        '    memory_order_release = 3,\n'
        '    memory_order_acq_rel = 4,\n'
        '    memory_order_seq_cst = 5\n'
        '} memory_order;\n'
        'typedef _Atomic(_Bool) atomic_bool;\n'
        'typedef _Atomic(char) atomic_char;\n'
        'typedef _Atomic(signed char) atomic_schar;\n'
        'typedef _Atomic(unsigned char) atomic_uchar;\n'
        'typedef _Atomic(short) atomic_short;\n'
        'typedef _Atomic(unsigned short) atomic_ushort;\n'
        'typedef _Atomic(int) atomic_int;\n'
        'typedef _Atomic(unsigned int) atomic_uint;\n'
        'typedef _Atomic(long) atomic_long;\n'
        'typedef _Atomic(unsigned long) atomic_ulong;\n'
        'typedef _Atomic(long long) atomic_llong;\n'
        'typedef _Atomic(unsigned long long) atomic_ullong;\n'
        'typedef _Atomic(size_t) atomic_size_t;\n'
        'typedef _Atomic(ptrdiff_t) atomic_ptrdiff_t;\n'
        'typedef _Atomic(intptr_t) atomic_intptr_t;\n'
        'typedef _Atomic(uintptr_t) atomic_uintptr_t;\n'
        'typedef _Atomic(intmax_t) atomic_intmax_t;\n'
        'typedef _Atomic(uintmax_t) atomic_uintmax_t;\n'
        'typedef struct atomic_flag { _Atomic(_Bool) _Value; } atomic_flag;\n'
        '#define ATOMIC_FLAG_INIT { 0 }\n'
        '#define ATOMIC_VAR_INIT(value) (value)\n'
        '#define atomic_init(obj, val) (*(obj) = (val))\n'
        '#define atomic_thread_fence(order) __atomic_thread_fence(order)\n'
        '#define atomic_signal_fence(order) __atomic_signal_fence(order)\n'
        '#define atomic_load_explicit(obj, order) __atomic_load_n((obj), (order))\n'
        '#define atomic_load(obj) __atomic_load_n((obj), memory_order_seq_cst)\n'
        '#define atomic_store_explicit(obj, val, order) __atomic_store_n((obj), (val), (order))\n'
        '#define atomic_store(obj, val) __atomic_store_n((obj), (val), memory_order_seq_cst)\n'
        '#define atomic_exchange_explicit(obj, val, order) __atomic_exchange_n((obj), (val), (order))\n'
        '#define atomic_exchange(obj, val) __atomic_exchange_n((obj), (val), memory_order_seq_cst)\n'
        '#define atomic_compare_exchange_strong_explicit(obj, exp, des, succ, fail) '
        '__atomic_compare_exchange_n((obj), (exp), (des), 0, (succ), (fail))\n'
        '#define atomic_compare_exchange_strong(obj, exp, des) '
        '__atomic_compare_exchange_n((obj), (exp), (des), 0, memory_order_seq_cst, memory_order_seq_cst)\n'
        '#define atomic_compare_exchange_weak_explicit(obj, exp, des, succ, fail) '
        '__atomic_compare_exchange_n((obj), (exp), (des), 1, (succ), (fail))\n'
        '#define atomic_compare_exchange_weak(obj, exp, des) '
        '__atomic_compare_exchange_n((obj), (exp), (des), 1, memory_order_seq_cst, memory_order_seq_cst)\n'
        '#define atomic_fetch_add_explicit(obj, arg, order) __atomic_fetch_add((obj), (arg), (order))\n'
        '#define atomic_fetch_add(obj, arg) __atomic_fetch_add((obj), (arg), memory_order_seq_cst)\n'
        '#define atomic_fetch_sub_explicit(obj, arg, order) __atomic_fetch_sub((obj), (arg), (order))\n'
        '#define atomic_fetch_sub(obj, arg) __atomic_fetch_sub((obj), (arg), memory_order_seq_cst)\n'
        '#define atomic_fetch_or_explicit(obj, arg, order) __atomic_fetch_or((obj), (arg), (order))\n'
        '#define atomic_fetch_or(obj, arg) __atomic_fetch_or((obj), (arg), memory_order_seq_cst)\n'
        '#define atomic_fetch_xor_explicit(obj, arg, order) __atomic_fetch_xor((obj), (arg), (order))\n'
        '#define atomic_fetch_xor(obj, arg) __atomic_fetch_xor((obj), (arg), memory_order_seq_cst)\n'
        '#define atomic_fetch_and_explicit(obj, arg, order) __atomic_fetch_and((obj), (arg), (order))\n'
        '#define atomic_fetch_and(obj, arg) __atomic_fetch_and((obj), (arg), memory_order_seq_cst)\n'
        '#define atomic_flag_test_and_set_explicit(obj, order) __atomic_exchange_n(&(obj)->_Value, 1, (order))\n'
        '#define atomic_flag_test_and_set(obj) __atomic_exchange_n(&(obj)->_Value, 1, memory_order_seq_cst)\n'
        '#define atomic_flag_clear_explicit(obj, order) __atomic_store_n(&(obj)->_Value, 0, (order))\n'
        '#define atomic_flag_clear(obj) __atomic_store_n(&(obj)->_Value, 0, memory_order_seq_cst)\n'
        '#endif\n'
    )


def _darwin_os_log_header() -> str:
    """
    Darwin fallback `<os/log.h>` shim.

    Apple's SDK `<os/log.h>` unconditionally `#error`s without Clang's proprietary `__builtin_os_log_format` binary log
    encoder (even upstream GCC on macOS cannot parse it). Providing this minimal API-compatible shim lets Darwin
    programs like CPython (`Python/pylifecycle.c`) compile cleanly without requiring Apple Clang internals.
    """

    return (
        '#ifndef _PAAL_C_DARWIN_OS_LOG_H\n'
        '#define _PAAL_C_DARWIN_OS_LOG_H\n'
        '#include <stdbool.h>\n'
        '#include <stdint.h>\n'
        'typedef struct os_log_s *os_log_t;\n'
        'typedef uint8_t os_log_type_t;\n'
        'enum {\n'
        '    OS_LOG_TYPE_DEFAULT = 0x00,\n'
        '    OS_LOG_TYPE_INFO = 0x01,\n'
        '    OS_LOG_TYPE_DEBUG = 0x02,\n'
        '    OS_LOG_TYPE_ERROR = 0x10,\n'
        '    OS_LOG_TYPE_FAULT = 0x11\n'
        '};\n'
        '#define OS_LOG_DEFAULT ((os_log_t)0)\n'
        '#define OS_LOG_DISABLED ((os_log_t)0)\n'
        'extern os_log_t os_log_create(const char *subsystem, const char *category);\n'
        'extern bool os_log_type_enabled(os_log_t oslog, os_log_type_t type);\n'
        'static __inline__ void _paal_os_log_noop(os_log_t log, os_log_type_t type, const char *fmt, ...) {\n'
        '    (void)log;\n'
        '    (void)type;\n'
        '    (void)fmt;\n'
        '}\n'
        '#define os_log_with_type(log, type, format, ...) _paal_os_log_noop((log), (type), (format), ##__VA_ARGS__)\n'
        '#define os_log(log, format, ...) os_log_with_type((log), OS_LOG_TYPE_DEFAULT, (format), ##__VA_ARGS__)\n'
        '#define os_log_info(log, format, ...) os_log_with_type((log), OS_LOG_TYPE_INFO, (format), ##__VA_ARGS__)\n'
        '#define os_log_debug(log, format, ...) os_log_with_type((log), OS_LOG_TYPE_DEBUG, (format), ##__VA_ARGS__)\n'
        '#define os_log_error(log, format, ...) os_log_with_type((log), OS_LOG_TYPE_ERROR, (format), ##__VA_ARGS__)\n'
        '#define os_log_fault(log, format, ...) os_log_with_type((log), OS_LOG_TYPE_FAULT, (format), ##__VA_ARGS__)\n'
        '#endif\n'
    )


def build_builtin_headers_fs(target: TargetSpec) -> DictFs:
    """Build an in-memory DictFs containing compiler-owned freestanding C11 headers."""

    headers = {
        'stdarg.h': _stdarg_header(target),
        'stddef.h': _stddef_header(target),
        'stdbool.h': _stdbool_header(),
        'stdint.h': _stdint_header(),
        'limits.h': _limits_header(target),
        'float.h': _float_header(),
        'stdalign.h': _stdalign_header(),
        'stdnoreturn.h': _stdnoreturn_header(),
        'stdckdint.h': _stdckdint_header(),
        'inttypes.h': _inttypes_header(),
        'stdatomic.h': _stdatomic_header(),
    }
    if target.os is TargetOs.DARWIN:
        headers['os/log.h'] = _darwin_os_log_header()
    return DictFs({
        posixpath.join(BUILTIN_INCLUDE_DIR, name): text
        for name, text in headers.items()
    })
