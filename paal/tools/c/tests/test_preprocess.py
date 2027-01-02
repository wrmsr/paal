"""Unit tests for the in-house pure-Python C11+GNU `NativePreprocessor`."""
import pytest

from ..configs import PreprocessConfig
from ..errors import PreprocessError
from ..preprocess import NativePreprocessor
from ..targets import target_linux_amd64
from ..vfs import DictFs


def _pp(src: str, *, files: dict[str, bytes] | None = None, include_dirs: tuple[str, ...] = ('/inc',)) -> str:
    vfs = DictFs(files or {})
    cfg = PreprocessConfig(include_dirs=include_dirs, include_builtin_headers=False)
    res = NativePreprocessor().preprocess(src, filename='/src/main.c', target=target_linux_amd64(), config=cfg, vfs=vfs)
    return res.source


def test_native_pp_blue_painting_paste_stringify_and_gnu_varargs():
    src = """
    #define SELF SELF + 1
    #define A B
    #define B A
    #define STR(x) #x
    #define CAT2(a, b) a ## b
    #define CAT(a, b) CAT2(a, b)
    #define LOG(fmt, ...) printf(fmt, ## __VA_ARGS__)
    #define NAMED(fmt, args...) fprintf(stderr, fmt, ## args)

    int v1 = SELF;
    int v2 = A;
    const char *s = STR(hello   world);
    int CAT(foo_, 42) = 99;
    void f(void) {
        LOG("hi");
        LOG("x=%d", 10);
        NAMED("empty");
        NAMED("k=%d,%d", 1, 2);
    }
    """
    out = _pp(src)
    assert 'int v1 = SELF + 1;' in out
    assert 'int v2 = A;' in out
    assert 'const char *s = "hello world";' in out
    assert 'int foo_42 = 99;' in out
    assert 'printf("hi");' in out
    assert 'printf("x=%d", 10);' in out
    assert 'fprintf(stderr, "empty");' in out
    assert 'fprintf(stderr, "k=%d,%d", 1, 2);' in out


def test_native_pp_if_expressions_and_builtins():
    src = """
    #define TEN 10
    #if (-1 < 0U)
    int bad_signed_cmp = 1;
    #else
    int good_unsigned_cmp = 1;
    #endif

    #if defined(TEN) && (TEN * 2 + 5 == 25) && ('A' == 65) && (0x10 == 16)
    int expr_ok = 1;
    #endif

    #if __has_builtin(__builtin_clz) && __has_attribute(weak) && !__has_builtin(__no_such_builtin_xyz)
    int has_ok = 1;
    #endif

    #if __has_include(<found.h>) && !__has_include(<missing.h>)
    int has_inc_ok = 1;
    #endif

    int c0 = __COUNTER__;
    int c1 = __COUNTER__;
    """
    out = _pp(src, files={'/inc/found.h': b'int ok;\n'})
    assert 'bad_signed_cmp' not in out
    assert 'good_unsigned_cmp = 1;' in out
    assert 'expr_ok = 1;' in out
    assert 'has_ok = 1;' in out
    assert 'has_inc_ok = 1;' in out
    assert 'int c0 = 0;' in out
    assert 'int c1 = 1;' in out


def test_native_pp_include_next_pragma_once_and_guards():
    files = {
        '/inc1/hdr.h': b'#include_next <hdr.h>\nint from_inc1 = 1;\n',
        '/inc2/hdr.h': b'int from_inc2 = 2;\n',
        '/inc1/once.h': b'#pragma once\nint only_once = 1;\n',
        '/inc1/guarded.h': b'#ifndef G_H\n#define G_H\nint guarded_x = 1;\n#endif\n',
    }
    src = """
    #define HDR_NAME "once.h"
    #include <hdr.h>
    #include HDR_NAME
    #include "once.h"
    #include <guarded.h>
    #include <guarded.h>
    """
    out = _pp(src, files=files, include_dirs=('/inc1', '/inc2'))
    assert out.count('from_inc2') == 1
    assert out.count('from_inc1') == 1
    assert out.index('from_inc2') < out.index('from_inc1')
    assert out.count('only_once') == 1
    assert out.count('guarded_x') == 1


def test_native_pp_error_directive_and_nested_macros():
    with pytest.raises(PreprocessError, match='boom'):
        _pp('#error boom\n')

    src = """
    #define ADD(a, b) ((a) + (b))
    #define MUL2(x) ADD(x, x)
    int r = MUL2(21);
    """
    vfs = DictFs({})
    cfg = PreprocessConfig(include_builtin_headers=False)
    t = target_linux_amd64()
    n_out = NativePreprocessor().preprocess(src, filename='t.c', target=t, config=cfg, vfs=vfs).source
    assert '((21) + (21))' in n_out


def test_native_pp_if_short_circuit_skips_div_and_mod_by_zero():
    src = """
    #if (0 && (1 / 0)) || (1 || (1 / 0))
    int ok_lor_land = 1;
    #endif
    #if (0 ? (1 / 0) : 7) == 7 && (1 ? 9 : (1 % 0)) == 9
    int ok_ternary = 1;
    #endif
    #if (0 ? (1U / 0) : -1) > 0
    int ok_ternary_unsigned_promo = 1;
    #endif
    """
    out = _pp(src)
    assert 'ok_lor_land = 1;' in out
    assert 'ok_ternary = 1;' in out
    assert 'ok_ternary_unsigned_promo = 1;' in out

    with pytest.raises(PreprocessError, match='division by zero'):
        _pp('#if (1 && (1 / 0))\nint x;\n#endif\n')
    with pytest.raises(PreprocessError, match='modulo by zero'):
        _pp('#if (0 ? 1 : (1 % 0))\nint x;\n#endif\n')


def test_native_pp_cyclic_include_and_invalid_line_directive():
    with pytest.raises(PreprocessError, match='nested too deeply'):
        _pp(
            '#include "a.h"\n',
            files={'/inc/a.h': b'#include "b.h"\n', '/inc/b.h': b'#include "a.h"\n'},
            include_dirs=('/inc',),
        )
    with pytest.raises(PreprocessError, match='invalid #line'):
        _pp('#line 1x\nint x;\n')


def test_native_pp_empty_placemarker_pasting_and_stringify_c11():
    # BUG-65: empty LHS / chained placemarker pasting must not drop placemarker before `##` or paste prior token.
    src = r"""
    #define CAT_RAW(a, b) a ## b
    #define CAT(a, b) CAT_RAW(a, b)
    #define CAT3_RAW(a, b, c) a ## b ## c
    #define CAT3(a, b, c) CAT3_RAW(a, b, c)
    #define PREF_CAT(a, b) int a ## b = 1
    #define EMPTY
    #define STR(x) #x
    int x1 = CAT(EMPTY, baz);
    int x2 = CAT(qux, EMPTY);
    int x3 = CAT3(EMPTY, EMPTY, ok3);
    PREF_CAT(, good_name);
    PREF_CAT(EMPTY, raw_name);
    const char *s1 = STR(hello "world" \n 'a' '\\' 123);
    """
    out = _pp(src)
    assert '##' not in out
    assert 'int x1 = baz;' in out
    assert 'int x2 = qux;' in out
    assert 'int x3 = ok3;' in out
    assert 'int good_name = 1;' in out
    assert 'int EMPTYraw_name = 1;' in out
    # BUG-66: C11 6.10.3.2/2 only escapes `\` and `"` inside string/char literals, not bare `\n` tokens.
    assert r'"hello \"world\" \n ' + r"'a' '\\\\' 123" + '"' in out


def test_native_pp_line_directive_and_stdnoreturn():
    src = (
        'int a = __LINE__;\n'
        '#line __LINE__\n'
        'int b = __LINE__;\n'
        '#line 100 "fake_file.c"\n'
        'int c = __LINE__;\n'
        '#if __LINE__ != 101\n'
        '#error "expected logical line 101"\n'
        '#endif\n'
        'const char *f1 = __FILE__;\n'
        '#line 200\n'
        'int d = __LINE__;\n'
        'const char *f2 = __FILE__;\n'
    )
    out = _pp(src)
    assert 'int a = 1;' in out
    assert 'int b = 2;' in out
    assert 'int c = 100;' in out
    assert 'const char *f1 = "fake_file.c";' in out
    assert 'int d = 200;' in out
    assert 'const char *f2 = "fake_file.c";' in out

    # Builtin `<stdnoreturn.h>` defines `noreturn` to `_Noreturn`.
    cfg = PreprocessConfig(include_builtin_headers=True)
    res = NativePreprocessor().preprocess(
        '#include <stdnoreturn.h>\nnoreturn void die(void);\n',
        filename='/src/nr.c',
        target=target_linux_amd64(),
        config=cfg,
        vfs=DictFs({}),
    )
    assert '_Noreturn void die(void);' in res.source


def test_native_pp_pasted_hash_hash_not_repasted():
    """C11 6.10.3.3: `##` tokens arriving via macro arguments or prior pasting are not paste operators on rescan."""

    src = (
        '#define MAKE_STR(x) #x\n'
        '#define EVAL_STR(x) MAKE_STR(x)\n'
        '#define HASH_OP # ## #\n'
        '#define EMPTY\n'
        '#define HASH_OP_SPACED EMPTY # ## # EMPTY\n'
        '#define CAT(a, b) a ## b\n'
        'const char *s1 = EVAL_STR(left HASH_OP right);\n'
        'const char *s2 = EVAL_STR(foo HASH_OP_SPACED bar);\n'
        'const char *s3 = EVAL_STR(CAT(x ## y, z));\n'
    )
    out = _pp(src)
    assert 'const char *s1 = "left ## right";' in out
    assert 'const char *s2 = "foo ## bar";' in out
    assert 'const char *s3 = "x ## yz";' in out
