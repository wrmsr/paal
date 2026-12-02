#pragma once

// Direct native call dispatch, callable-instance `__call__` probe, fused `ctor(map(fn, seq))`, direct generator
// creation, and direct generator resume.

#include "python.hh"

#pragma GCC visibility push(hidden)

// Capture CPython's default `_PyFunction_Vectorcall` and heap-instance `slot_tp_call` probe once at module init.
int
paal_rt_find_default_function_vectorcall();

#pragma GCC visibility pop
