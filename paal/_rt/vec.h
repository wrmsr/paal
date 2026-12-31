#pragma once

#include "py.h"

#include <stdlib.h>
#include <string.h>


// === === === //


static inline bool
vec_grow_raw(void **data, size_t *cap, size_t elem_size, size_t min_cap)
{
    if (min_cap <= *cap) {
        return true;
    }

    size_t next_cap = (*cap == 0) ? 8 : *cap;
    while (next_cap < min_cap) {
        if (next_cap > SIZE_MAX / 2) {
            next_cap = min_cap;
            break;
        }
        next_cap *= 2;
    }

    if (next_cap > SIZE_MAX / elem_size) {
        return false;
    }

    void *next = realloc(*data, next_cap * elem_size);
    if (next == NULL) {
        return false;
    }

    *data = next;
    *cap = next_cap;
    return true;
}


// Define a typed dynamic array `TypeName` with static-inline operations prefixed by `prefix_`,
// including `prefix_cleanup` for `__attribute__((cleanup(...)))`.
#define VEC_DEFINE(TypeName, ElemType, prefix) \
    typedef struct { \
        ElemType *data; \
        size_t len; \
        size_t cap; \
    } TypeName; \
    \
    __attribute__((unused)) static inline void \
    prefix##_free(TypeName *v) \
    { \
        free(v->data); \
        v->data = NULL; \
        v->len = 0; \
        v->cap = 0; \
    } \
    \
    __attribute__((unused)) static inline void \
    prefix##_cleanup(TypeName *v) \
    { \
        prefix##_free(v); \
    } \
    \
    __attribute__((unused)) static inline void \
    prefix##_clear(TypeName *v) \
    { \
        v->len = 0; \
    } \
    \
    __attribute__((unused)) static inline bool \
    prefix##_reserve(TypeName *v, size_t min_cap) \
    { \
        return vec_grow_raw((void **)&v->data, &v->cap, sizeof(ElemType), min_cap); \
    } \
    \
    __attribute__((unused)) static inline bool \
    prefix##_push(TypeName *v, ElemType item) \
    { \
        if (v->len >= v->cap && !prefix##_reserve(v, v->len + 1)) { \
            return false; \
        } \
        v->data[v->len++] = item; \
        return true; \
    } \
    \
    __attribute__((unused)) static inline bool \
    prefix##_resize(TypeName *v, size_t new_len) \
    { \
        if (new_len > v->cap && !prefix##_reserve(v, new_len)) { \
            return false; \
        } \
        if (new_len > v->len) { \
            memset(v->data + v->len, 0, (new_len - v->len) * sizeof(ElemType)); \
        } \
        v->len = new_len; \
        return true; \
    } \
    \
    __attribute__((unused)) static inline ElemType \
    prefix##_pop(TypeName *v) \
    { \
        return v->data[--v->len]; \
    } \
    \
    __attribute__((unused)) static inline ElemType * \
    prefix##_back(TypeName *v) \
    { \
        return &v->data[v->len - 1]; \
    }

#define AUTO_VEC(TypeName, prefix) __attribute__((cleanup(prefix##_cleanup))) TypeName


// Common shared vector types.
VEC_DEFINE(PtrVec, void *, ptr_vec)
VEC_DEFINE(PyObjVec, PyObject *, pyobj_vec)
VEC_DEFINE(U8Vec, uint8_t, u8_vec)
VEC_DEFINE(U32Vec, uint32_t, u32_vec)
VEC_DEFINE(U64Vec, uint64_t, u64_vec)
VEC_DEFINE(I64Vec, int64_t, i64_vec)
VEC_DEFINE(UptrVec, uintptr_t, uptr_vec)
VEC_DEFINE(SsizeVec, Py_ssize_t, ssize_vec)
VEC_DEFINE(StackRefVec, _PyStackRef, stackref_vec)
