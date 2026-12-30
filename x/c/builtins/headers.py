"""Freestanding compiler-provided C11 headers mounted into the VFS."""
import posixpath

from paal.asm.arches import Arch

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
            'typedef struct {\n'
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
        '#define va_start(ap, last) __builtin_va_start(ap, last)\n'
        '#define va_arg(ap, type) __builtin_va_arg(ap, type)\n'
        '#define va_end(ap) ((void)0)\n'
        '#define va_copy(dst, src) __builtin_va_copy(dst, src)\n'
        '#endif\n'
    )


def _stddef_header() -> str:
    return (
        '#ifndef _PAAL_C_STDDEF_H\n'
        '#define _PAAL_C_STDDEF_H\n'
        'typedef unsigned long size_t;\n'
        'typedef long ptrdiff_t;\n'
        'typedef int wchar_t;\n'
        'typedef struct { long long __ll; double __d; } max_align_t;\n'
        '#ifndef NULL\n'
        '#define NULL ((void *)0)\n'
        '#endif\n'
        '#define offsetof(type, member) ((size_t)&(((type *)0)->member))\n'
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
        '#define UINT64_MAX 1844674407374473709551615UL\n'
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
    return (
        '#ifndef _PAAL_C_LIMITS_H\n'
        '#define _PAAL_C_LIMITS_H\n'
        '#define CHAR_BIT 8\n'
        '#define SCHAR_MIN (-128)\n'
        '#define SCHAR_MAX 127\n'
        '#define UCHAR_MAX 255\n'
        f'#define CHAR_MIN ({char_min})\n'
        f'#define CHAR_MAX ({char_max})\n'
        '#define SHRT_MIN (-32768)\n'
        '#define SHRT_MAX 32767\n'
        '#define USHRT_MAX 65535\n'
        '#define INT_MIN (-2147483647 - 1)\n'
        '#define INT_MAX 2147483647\n'
        '#define UINT_MAX 4294967295U\n'
        '#define LONG_MIN (-9223372036854775807L - 1)\n'
        '#define LONG_MAX 9223372036854775807L\n'
        '#define ULONG_MAX 1844674407374473709551615UL\n'
        '#define LLONG_MIN (-9223372036854775807LL - 1)\n'
        '#define LLONG_MAX 9223372036854775807LL\n'
        '#define ULLONG_MAX 1844674407374473709551615ULL\n'
        '#endif\n'
    )


def _float_header() -> str:
    return (
        '#ifndef _PAAL_C_FLOAT_H\n'
        '#define _PAAL_C_FLOAT_H\n'
        '#define FLT_RADIX 2\n'
        '#define FLT_MANT_DIG 24\n'
        '#define DBL_MANT_DIG 53\n'
        '#define FLT_DIG 6\n'
        '#define DBL_DIG 15\n'
        '#define FLT_MIN_EXP (-125)\n'
        '#define DBL_MIN_EXP (-1021)\n'
        '#define FLT_MAX_EXP 128\n'
        '#define DBL_MAX_EXP 1024\n'
        '#define FLT_EPSILON 1.19209290e-7F\n'
        '#define DBL_EPSILON 2.2204460492503131e-16\n'
        '#define FLT_MIN 1.17549435e-38F\n'
        '#define DBL_MIN 2.2250738585072014e-308\n'
        '#define FLT_MAX 3.40282347e+38F\n'
        '#define DBL_MAX 1.7976931348623157e+308\n'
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


def _inttypes_header() -> str:
    return (
        '#ifndef _PAAL_C_INTTYPES_H\n'
        '#define _PAAL_C_INTTYPES_H\n'
        '#include <stdint.h>\n'
        '#define PRId8 "d"\n'
        '#define PRId16 "d"\n'
        '#define PRId32 "d"\n'
        '#define PRId64 "ld"\n'
        '#define PRIu8 "u"\n'
        '#define PRIu16 "u"\n'
        '#define PRIu32 "u"\n'
        '#define PRIu64 "lu"\n'
        '#define PRIx8 "x"\n'
        '#define PRIx16 "x"\n'
        '#define PRIx32 "x"\n'
        '#define PRIx64 "lx"\n'
        '#define PRIX64 "lX"\n'
        '#endif\n'
    )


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


def build_builtin_headers_fs(target: TargetSpec) -> DictFs:
    """Build an in-memory DictFs containing compiler-owned freestanding C11 headers."""

    headers = {
        'stdarg.h': _stdarg_header(target),
        'stddef.h': _stddef_header(),
        'stdbool.h': _stdbool_header(),
        'stdint.h': _stdint_header(),
        'limits.h': _limits_header(target),
        'float.h': _float_header(),
        'stdalign.h': _stdalign_header(),
        'inttypes.h': _inttypes_header(),
        'stdatomic.h': _stdatomic_header(),
    }
    return DictFs({
        posixpath.join(BUILTIN_INCLUDE_DIR, name): text
        for name, text in headers.items()
    })
