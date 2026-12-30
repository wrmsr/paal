"""Tests for `paal.tools.c.parsing` (native pure-Python C11 + GNU C lexer & recursive-descent parser)."""
import sysconfig

from ..configs import PreprocessConfig
from ..frontend.literals import parse_float_literal
from ..parsing import AsmStmt
from ..parsing import BuiltinOffsetofExpr
from ..parsing import CaseStmt
from ..parsing import CompoundStmt
from ..parsing import ComputedGotoStmt
from ..parsing import DeclGroup
from ..parsing import FuncDefNode
from ..parsing import GenericExpr
from ..parsing import NativeCParser
from ..parsing import StmtExpr
from ..parsing import SwitchStmt
from ..preprocess import NativePreprocessor
from ..probe import HostToolchainProber
from ..targets import target_darwin_arm64
from ..types import C_DOUBLE
from ..types import C_FLOAT
from ..types import C_LDOUBLE
from ..vfs import DictFs
from ..vfs import HostFs


def test_parse_c11_and_gnu_extensions():
    src = """
    #line 100 "virtual_test.c"
    typedef int my_t;
    struct __attribute__((packed, aligned(8))) Packed {
        char tag;
        int val;
        unsigned bits : 5;
        int my_t;
    };
    _Static_assert(sizeof(int) == 4, "int32");
    _Atomic(int) g_atomic;
    _Thread_local int g_tls = 3;
    void (*my_signal(int sig, void (*cb)(int)))(int);
    extern int renamed(int x) __asm__("__real_renamed") __attribute__((__nothrow__, __leaf__));

    int demo(int x) {
        __typeof__(x) y = ({ int t = x + 1; t * 2; });
        int g = _Generic(x, int: 1, double: 2, default: 3);
        int elvis = x ?: y;
        unsigned long off = __builtin_offsetof(struct Packed, val);
        int arr[4] = { [0 ... 1] = 7, [3] = 9 };
        __asm__ volatile("" ::: "memory");
        void *target = &&done;
        switch (x) {
            case 1 ... 3: goto *target;
            default: break;
        }
    done:
        return elvis + g + (int)off + arr[0];
    }
    """
    tu = NativeCParser().parse(src, filename='raw.c')
    assert len(tu.decls) == 8
    # Verify #line tracking updated spans accurately.
    assert isinstance(tu.decls[0], DeclGroup)
    assert tu.decls[0].span.filename == 'virtual_test.c'
    assert tu.decls[0].span.line == 100

    fn = tu.decls[-1]
    assert isinstance(fn, FuncDefNode)
    # Verify AST captured GNU statement expression, _Generic, __builtin_offsetof, asm, and computed goto.
    items = fn.body.items
    assert isinstance(items[0], DeclGroup) and isinstance(items[0].declarators[0].init, StmtExpr)
    assert isinstance(items[1], DeclGroup) and isinstance(items[1].declarators[0].init, GenericExpr)
    assert isinstance(items[3], DeclGroup) and isinstance(items[3].declarators[0].init, BuiltinOffsetofExpr)
    assert isinstance(items[5], AsmStmt)
    sw = items[7]
    assert isinstance(sw, SwitchStmt) and isinstance(sw.body, CompoundStmt)
    first_case = sw.body.items[0]
    assert isinstance(first_case, CaseStmt) and isinstance(first_case.stmt, ComputedGotoStmt)


def test_parse_darwin_sdk_extensions():
    """
    Verify macOS 15+ SDK idioms (`_Float16`, availability versions, interleaved `__asm__`, nullability, `_Pragma`).
    """

    raw_src = r"""
    _Pragma("clang diagnostic push")
    _Pragma("clang diagnostic ignored \"-Wdeprecated-declarations\"")
    extern _Float16 __fabsf16(_Float16) __attribute__((availability(macos, introduced=15.0, deprecated=15.2.1)));
    extern __fp16 half_add(__fp16 a, __bf16 b);
    extern __float128 quad_mul(__float128 a, _Float128x b);
    extern int darwin_printf(const char * _Nonnull __restrict fmt, ...)
        __attribute__((__format__(__printf__, 1, 2)))
        __asm("_" "darwin_printf" "$UNIX2003")
        __attribute__((__cold__));
    extern void * _Nullable_result darwin_alloc(unsigned long n)
        __asm("_" "darwin_alloc")
        __attribute__((__malloc__));
    extern int takes_arr(int buf[_Nonnull 4], char * _Nullable out, void * _Null_unspecified ctx);
    struct BitAttrs {
        unsigned flags __attribute__((__deprecated__)) : 3;
    };
    enum Tagged {
        TAG_A = 1 __attribute__((__deprecated__)),
        TAG_B __attribute__((__deprecated__)) = 2,
    };
    static inline _Float16 use_f16(_Float16 x) {
        return __fabsf16(x);
    }
    _Pragma("clang diagnostic pop")
    """
    pp = NativePreprocessor().preprocess(
        raw_src,
        filename='darwin_sdk_smoke.c',
        target=target_darwin_arm64(),
        config=PreprocessConfig(include_builtin_headers=False),
        vfs=DictFs({}),
    )
    assert '_Pragma' not in pp.source
    tu = NativeCParser().parse(pp.source, filename='darwin_sdk_smoke.c')
    assert len(tu.decls) == 9
    assert isinstance(tu.decls[0], DeclGroup)
    assert tu.decls[0].declarators[0].attrs[0].name == 'availability'
    assert isinstance(tu.decls[3], DeclGroup)
    assert tu.decls[3].declarators[0].asm_label == '_darwin_printf$UNIX2003'
    assert len(tu.decls[3].declarators[0].attrs) == 2
    assert isinstance(tu.decls[-1], FuncDefNode)

    assert parse_float_literal('1.5f16') == (1.5, C_FLOAT)
    assert parse_float_literal('2.25F32') == (2.25, C_FLOAT)
    assert parse_float_literal('3.5f64') == (3.5, C_DOUBLE)
    assert parse_float_literal('4.5f128') == (4.5, C_LDOUBLE)
    assert parse_float_literal('0x1.8p+1f16') == (3.0, C_FLOAT)


def test_parse_real_cpython_header():
    """Smoke-test `NativeCParser` + `NativePreprocessor` on the real installed CPython 3.15t `<Python.h>`."""

    bundle = HostToolchainProber().probe()
    py_inc = sysconfig.get_path('include')
    pp_cfg = PreprocessConfig(
        include_dirs=(py_inc,),
        system_include_dirs=bundle.preprocess.system_include_dirs,
        include_builtin_headers=True,
        gnu_compat_shims=False,
    )
    res = NativePreprocessor().preprocess(
        '#include <Python.h>\nint check_py(PyObject *o) { return o != NULL; }\n',
        filename='py_smoke.c',
        target=bundle.target,
        config=pp_cfg,
        vfs=HostFs(),
    )
    tu = NativeCParser().parse(res.source, filename='py_smoke.c')
    assert len(tu.decls) > 1000
    assert isinstance(tu.decls[-1], FuncDefNode)
