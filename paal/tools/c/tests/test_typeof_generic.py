"""Comprehensive C11/C23/GNU `typeof`, `typeof_unqual`, and `_Generic` tests (differential vs host `gcc`)."""
import os
import platform
import shutil
import stat
import subprocess
import sys

import pytest

from ..configs import CompileConfig
from ..configs import OptimizeConfig
from ..driver import CompilerDriver
from ..driver import SourceInput
from ..errors import TypeCheckError
from ..probe import HostToolchainProber
from ..targets import target_linux_amd64


_IS_LINUX_AMD64 = getattr(sys, 'platform') == 'linux' and platform.machine() in ('x86_64', 'amd64')
_HAS_GCC = shutil.which('gcc') is not None


def _run_paal_c(tmp_path, name: str, c_source: str) -> str:
    src_path = os.path.join(str(tmp_path), f'{name}.c')
    with open(src_path, 'w', encoding='utf-8') as f:
        f.write(c_source)

    bundle = HostToolchainProber().probe()
    _, linked = CompilerDriver().build_with_bundle(
        [SourceInput(src_path, c_source)],
        bundle=bundle,
        optimize=OptimizeConfig(level=1),
    )
    xc_exe = os.path.join(str(tmp_path), f'{name}_xc')
    with open(xc_exe, 'wb') as f:
        f.write(linked.data)
    os.chmod(xc_exe, os.stat(xc_exe).st_mode | stat.S_IXUSR)
    return subprocess.check_output([xc_exe], text=True, timeout=10)


def _run_gcc(tmp_path, name: str, c_source: str, *, std: str = 'gnu11') -> str:
    src_path = os.path.join(str(tmp_path), f'{name}.c')
    with open(src_path, 'w', encoding='utf-8') as f:
        f.write(c_source)

    gcc_exe = os.path.join(str(tmp_path), f'{name}_gcc')
    proc = subprocess.run(
        ['gcc', f'-std={std}', '-O1', src_path, '-o', gcc_exe],
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f'gcc -std={std} failed (rc={proc.returncode}):\n{proc.stderr}\n{proc.stdout}',
        )
    return subprocess.check_output([gcc_exe], text=True, timeout=10)


def _run_diff(tmp_path, name: str, c_source: str, *, std: str = 'gnu11') -> str:
    gcc_out = _run_gcc(tmp_path, name, c_source, std=std)
    xc_out = _run_paal_c(tmp_path, name, c_source)
    assert xc_out == gcc_out
    return xc_out


def _probe_gcc_typeof_unqual_std() -> str | None:
    """Return a `-std=` flag accepted by host `gcc` for C23 `typeof_unqual`, or `None` on pre-GCC 13 toolchains."""

    if not _HAS_GCC:
        return None
    probe_src = (
        '#include <stdatomic.h>\n'
        'int _probe(void) {\n'
        '    const int c = 1;\n'
        '    _Atomic int a = 2;\n'
        '    typeof_unqual(c) x = c;\n'
        '    typeof_unqual(a) y = 3;\n'
        '    x = 4;\n'
        '    return _Generic(&y, int *: x, _Atomic int *: 0);\n'
        '}\n'
    )
    for std in ('gnu23', 'gnu2x'):
        proc = subprocess.run(
            ['gcc', f'-std={std}', '-fsyntax-only', '-x', 'c', '-'],
            input=probe_src,
            check=False,
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0:
            return std
    return None


_TYPEOF_AND_GENERIC_SRC = r"""
#include <stdatomic.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

typedef struct {
    int x;
    double y;
} Point;

enum Color { COL_R = 0, COL_G = 1 };
enum SignedE { SE_NEG = -1, SE_POS = 1 };

static int g_val = 100;
static int g_other = 200;
static typeof(g_val) g_copy = 123;

// _Generic in _Static_assert, enum constants, array dimensions, and static initializers!
_Static_assert(_Generic(1L, long: 1, int: 0), "long generic static assert");
_Static_assert(_Generic(1.5, double: 1, float: 0), "double generic static assert");
_Static_assert(_Generic((char)0, char: 1, signed char: 0, unsigned char: 0), "char distinct");
_Static_assert(_Generic((signed char)0, char: 0, signed char: 1, unsigned char: 0), "schar distinct");
_Static_assert(_Generic((unsigned char)0, char: 0, signed char: 0, unsigned char: 1), "uchar distinct");
_Static_assert(sizeof(typeof(int[5])) == 20, "typeof array type");

enum {
    GEN_ENUM_F = _Generic(1.5f, float: 4, double: 8, default: 0),
    GEN_ENUM_D = _Generic(1.5, float: 4, double: 8, default: 0),
};

static int g_arr[_Generic(0ULL, unsigned long long: 5, default: 1)] = { 1, 2, 3, 4, 5 };
static int g_from_gen = _Generic(1U, unsigned int: 77, default: 0);
static double g_dbl_gen = _Generic(1.0, double: 3.25, default: 0.0);
static const char *g_str_gen = _Generic(1.0f, float: "flt_tag", default: "other");
static int *g_ptr_gen = &_Generic(0, int: g_val, default: g_other);
static char g_carr_gen[] = _Generic(0, int: "hello", default: "world");

static int g_side_effects = 0;
static int bump_se(void) {
    g_side_effects++;
    return 999;
}

static int add_named(int left, int right) {
    return left + right;
}

static int scale_i(int x) { return x * 10; }
static double scale_d(double x) { return x * 2.5; }

#define SCALE(x) _Generic((x), int: scale_i, double: scale_d)(x)

#define SWAP(a, b) do { \
    typeof(a) _tmp = (a); \
    (a) = (b); \
    (b) = _tmp; \
} while (0)

static int take_typeof_param(typeof(g_val) a, typeof(1.5) b) {
    return a + (int)(b * 4.0);
}

int main(void) {
    // 1. typeof on expressions, types, arrays, function designators, pointers, structs, nested typeof.
    int x = 7;
    double d = 2.5;
    typeof(x) x2 = x + 3;
    __typeof__(d) d2 = d * 2.0;
    typeof(typeof(x2)) x3 = x2 * 2;
    typeof(int *) p_int = &x3;
    int raw_arr[4] = { 10, 20, 30, 40 };
    typeof(raw_arr) arr_copy = { 1, 2, 3, 4 };
    typeof(add_named) *fp = add_named;
    typeof(int (*)(int, int)) fp2 = add_named;
    Point pt = { 3, 4.5 };
    typeof(pt) pt2 = (typeof(pt)){ 5, 6.5 };
    struct Wrapper { typeof(pt) inner; typeof(((Point *)0)->y) extra; };
    struct Wrapper w = { pt2, 8.25 };

    // typeof MUST NOT evaluate its expression operand!
    typeof(bump_se()) no_eval = 42;
    int swapped_a = 11, swapped_b = 22;
    SWAP(swapped_a, swapped_b);

    printf("typeof: %d %.1f %d %d sz=%zu fp=%d,%d w=(%d,%.1f,%.2f) param=%d g=%d swap=(%d,%d) se=%d\n",
        x2, d2, x3, *p_int, sizeof(arr_copy), fp(3, 4), fp2(5, 6),
        w.inner.x, w.inner.y, w.extra, take_typeof_param(5, 1.25), g_copy,
        swapped_a, swapped_b, g_side_effects + (no_eval - 42));

    // 2. _Generic: char/schar/uchar, pointer & scalar qualifiers, arrays, strings, functions, enums.
    char c = 0;
    signed char sc = 0;
    unsigned char uc = 0;
    const int ci = 5;
    int mi = 6;
    const int *cip = &ci;
    int *mip = &mi;
    int * const micp = &mi;
    const int carr[3] = { 1, 2, 3 };
    int marr[3] = { 4, 5, 6 };
    _Atomic int ai = 9;
    const Point cpt = { 1, 2.0 };
    enum Color col = COL_G;
    enum SignedE se = SE_NEG;

    printf("gen_types: chars=%d,%d,%d ptrs=%d,%d,%d,%d,%d str=%d func=%d fn=%d atom=%d ci=%d cpt_f=%d enum=%d,%d,%d\n",
        _Generic(c, char: 1, signed char: 2, unsigned char: 3),
        _Generic(sc, char: 1, signed char: 2, unsigned char: 3),
        _Generic(uc, char: 1, signed char: 2, unsigned char: 3),
        _Generic(cip, int *: 1, const int *: 2),
        _Generic(mip, int *: 1, const int *: 2),
        _Generic(micp, int *: 1, const int *: 2),
        _Generic(carr, int *: 1, const int *: 2),
        _Generic(marr, int *: 1, const int *: 2),
        _Generic("abc", char *: 1, const char *: 2),
        _Generic(__func__, char *: 1, const char *: 2),
        _Generic(add_named, int (*)(int, int): 1, default: 2),
        _Generic(ai, int: 1, default: 2),
        _Generic(ci, int: 1, default: 2),
        _Generic(&cpt.x, int *: 1, const int *: 2),
        _Generic(col, unsigned int: 1, int: 2, default: 3),
        _Generic(se, unsigned int: 1, int: 2, default: 3),
        _Generic(col, enum Color: 1, default: 2));

    // 3. _Generic as lvalue, address-of, member access, function dispatch, nested _Generic, unevaluated branches.
    int lv_a = 10, lv_b = 20;
    _Generic(x, int: lv_a, double: lv_b) = 55;
    _Generic(d, int: lv_a, double: lv_b) += 5;
    int *lv_p = &_Generic(x, int: lv_a, double: lv_b);
    *lv_p += 1;
    Point p1 = { 1, 1.0 }, p2 = { 2, 2.0 };
    _Generic(d, int: p1, double: p2).x = 88;

    int nested = _Generic(
        _Generic(x, int: 1.5, default: 1),
        double: _Generic(x, typeof(x): 777, default: 0),
        default: -1
    );
    // Controlling expr and unselected branch must NOT execute side effects!
    int no_se_gen = _Generic(bump_se(), int: 123, double: bump_se());

    int sw_hit = 0;
    switch (42) {
        case _Generic(0, int: 42, default: 0):
            sw_hit = 1;
            break;
    }

    printf("gen_expr: lv=(%d,%d) p=(%d,%d) scale=(%d,%.1f) nested=%d nose=%d se=%d sw=%d\n",
        lv_a, lv_b, p1.x, p2.x, SCALE(4), SCALE(4.0), nested, no_se_gen, g_side_effects, sw_hit);

    printf("gen_static: enum=(%d,%d) arr_sz=%zu g=(%d,%.2f,%s,%d,%s)\n",
        GEN_ENUM_F, GEN_ENUM_D, sizeof(g_arr), g_from_gen, g_dbl_gen, g_str_gen, *g_ptr_gen, g_carr_gen);
    return 0;
}
"""


_TYPEOF_UNQUAL_C23_SRC = r"""
#include <stdatomic.h>
#include <stdio.h>

int main(void) {
    const int ci = 5;
    volatile int vi = 6;
    _Atomic int ai = 7;

    typeof_unqual(ci) u1 = ci;
    u1 = 15;
    typeof_unqual(vi) u2 = vi;
    u2 = 16;
    typeof_unqual(ai) u3 = 17;

    // Top-level const on pointer stripped, pointee const preserved!
    const int * const cpc = &ci;
    typeof_unqual(cpc) p = cpc;
    int other = 99;
    p = &other;

    // Preserve qualifiers with typeof vs strip with typeof_unqual!
    typeof(ci) keep_c = 1;
    typeof_unqual(const int) strip_c = 2;
    strip_c = 3;

    printf("unqual: %d %d %d %d ptr_const=%d keep=%d strip=%d plain_u3=%d\n",
        u1, u2, u3, *p,
        _Generic(p, const int *: 1, int *: 2),
        _Generic(&keep_c, const int *: 1, int *: 2),
        _Generic(&strip_c, const int *: 1, int *: 2),
        _Generic(&u3, int *: 1, _Atomic int *: 2));
    return 0;
}
"""


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _HAS_GCC), reason='requires Linux amd64 with gcc')
def test_diff_typeof_and_generic_against_gcc(tmp_path):
    out = _run_diff(tmp_path, 'typeof_generic', _TYPEOF_AND_GENERIC_SRC, std='gnu11')
    assert 'se=0' in out
    assert 'nested=777' in out
    assert 'sw=1' in out


@pytest.mark.skipif(not (_IS_LINUX_AMD64 and _HAS_GCC), reason='requires Linux amd64 with gcc')
def test_diff_c23_typeof_unqual_against_gcc(tmp_path):
    gcc_std = _probe_gcc_typeof_unqual_std()
    if gcc_std is not None:
        out = _run_diff(tmp_path, 'typeof_unqual', _TYPEOF_UNQUAL_C23_SRC, std=gcc_std)
    else:
        # Host GCC is older than GCC 13 and does not implement C23 `typeof_unqual`; still verify paal.tools.c E2E.
        out = _run_paal_c(tmp_path, 'typeof_unqual', _TYPEOF_UNQUAL_C23_SRC)
    assert out.strip() == 'unqual: 15 16 17 99 ptr_const=1 keep=1 strip=2 plain_u3=1'

    # Also verify GNU spelling `__typeof_unqual__` compiles cleanly in paal.tools.c.
    res = CompilerDriver().compile_unit(
        SourceInput(
            'gnu_tuq.c',
            'int f(void) { const int x = 4; __typeof_unqual__(x) y = x; y += 1; return y; }',
        ),
        config=CompileConfig(target=target_linux_amd64()),
    )
    assert res.object_bytes


def test_generic_constraint_diagnostics():
    drv = CompilerDriver()
    cfg = CompileConfig(target=target_linux_amd64())

    # No matching association without default.
    with pytest.raises(TypeCheckError, match='no matching _Generic'):
        drv.compile_unit(
            SourceInput('no_match.c', 'int f(double x) { return _Generic(x, int: 1, long: 2); }'),
            config=cfg,
        )

    # Duplicate default association.
    with pytest.raises(TypeCheckError, match='duplicate default'):
        drv.compile_unit(
            SourceInput('dup_dfl.c', 'int f(int x) { return _Generic(x, default: 1, default: 2); }'),
            config=cfg,
        )

    # Duplicate compatible types (same function signature with different parameter names).
    with pytest.raises(TypeCheckError, match='duplicate compatible type'):
        drv.compile_unit(
            SourceInput(
                'dup_ty.c',
                'int g(int a); int f(void) { return _Generic(g, int (*)(int x): 1, int (*)(int y): 2); }',
            ),
            config=cfg,
        )
