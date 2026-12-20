#pragma once

#include "python.hh"

#include <cstdint>


namespace rt {


// Type-checked PyCFunction cast overloads for PyMethodDef tables (avoids manual double reinterpret_cast).
inline PyCFunction
py_cfunc(PyCFunction fn) noexcept
{
    return fn;
}

inline PyCFunction
py_cfunc(PyCFunctionWithKeywords fn) noexcept
{
    return _PyCFunction_CAST(fn);
}

inline PyCFunction
py_cfunc(PyCFunctionFast fn) noexcept
{
    return _PyCFunction_CAST(fn);
}

inline PyCFunction
py_cfunc(PyCFunctionFastWithKeywords fn) noexcept
{
    return _PyCFunction_CAST(fn);
}


// Intrusive static-init registration node for module-level Python methods on `paal._rt`.
// Constructors run at dlopen() time and touch only plain pointers - never CPython APIs.
struct MethodReg {
    PyMethodDef def;
    int expected_kind;  // 0: NOARGS/O/VARARGS, 1: VARARGS|KEYWORDS, 2: FASTCALL, 3: FASTCALL|KEYWORDS
    const MethodReg *next;

    MethodReg(const char *name, PyCFunction fn, int flags, const char *doc) noexcept
        : def{name, fn, flags, doc}, expected_kind(0), next(head())
    {
        head() = this;
    }

    MethodReg(const char *name, PyCFunctionWithKeywords fn, int flags, const char *doc) noexcept
        : def{name, py_cfunc(fn), flags, doc}, expected_kind(1), next(head())
    {
        head() = this;
    }

    MethodReg(const char *name, PyCFunctionFast fn, int flags, const char *doc) noexcept
        : def{name, py_cfunc(fn), flags, doc}, expected_kind(2), next(head())
    {
        head() = this;
    }

    MethodReg(const char *name, PyCFunctionFastWithKeywords fn, int flags, const char *doc) noexcept
        : def{name, py_cfunc(fn), flags, doc}, expected_kind(3), next(head())
    {
        head() = this;
    }

    static const MethodReg *&head() noexcept
    {
        static const MethodReg *h = nullptr;
        return h;
    }
};


// Intrusive static-init registration node for native runtime helper addresses exposed by `get_helper_addrs()`.
struct HelperReg {
    const char *name;
    uintptr_t addr;
    const HelperReg *next;

    HelperReg(const char *name_in, uintptr_t addr_in) noexcept
        : name(name_in), addr(addr_in), next(head())
    {
        head() = this;
    }

    static const HelperReg *&head() noexcept
    {
        static const HelperReg *h = nullptr;
        return h;
    }
};


// Materialize the sorted, null-terminated PyMethodDef array once (returns nullptr with exception set on error).
PyMethodDef *
collect_module_methods();


}  // namespace rt


// Footer registration macros: place directly below a static/internal function definition in its owning `.cc` file.
#define RT_METHOD(py_name, c_fn, flags, doc) \
    static ::rt::MethodReg rt_method_reg_##py_name{#py_name, (c_fn), (flags), (doc)}

#define RT_HELPER(name_str, sym) \
    static ::rt::HelperReg rt_helper_reg_##sym{(name_str), reinterpret_cast<uintptr_t>(sym)}
