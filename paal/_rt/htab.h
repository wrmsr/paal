#pragma once

#include "py.h"

#include <stdlib.h>
#include <string.h>


// === === === //


// Open-addressed hash sets and maps with an explicit slot-state byte array (`0=empty`, `1=occupied`, `2=tombstone`)
// so every key value — including 0 and -1 — is valid without reserved sentinels.


enum {
    HTAB_EMPTY = 0,
    HTAB_OCCUPIED = 1,
    HTAB_TOMBSTONE = 2,
};


static inline uint64_t
htab_mix64(uint64_t x)
{
    x ^= x >> 30;
    x *= UINT64_C(0xBF58476D1CE4E5B9);
    x ^= x >> 27;
    x *= UINT64_C(0x94D049BB133111EB);
    x ^= x >> 31;
    return x;
}

static inline uint64_t
htab_hash_u64(uint64_t k)
{
    return htab_mix64(k);
}

static inline uint64_t
htab_hash_ptr(const void *p)
{
    return htab_mix64((uintptr_t)p);
}

static inline uint64_t
htab_hash_cstr(const char *s)
{
    uint64_t h = UINT64_C(14695981039346656037);
    for (const unsigned char *p = (const unsigned char *)s; *p != '\0'; p++) {
        h ^= (uint64_t)*p;
        h *= UINT64_C(1099511628211);
    }
    return h;
}

#define HTAB_EQ_DIRECT(a, b) ((a) == (b))
#define HTAB_EQ_CSTR(a, b) (strcmp((a), (b)) == 0)


#define HSET_DEFINE(TypeName, KeyType, prefix, hash_fn, eq_fn) \
    typedef struct { \
        KeyType *keys; \
        uint8_t *states; \
        size_t len; \
        size_t used; \
        size_t cap; \
    } TypeName; \
    \
    __attribute__((unused)) static inline void \
    prefix##_free(TypeName *s) \
    { \
        free(s->keys); \
        free(s->states); \
        s->keys = NULL; \
        s->states = NULL; \
        s->len = 0; \
        s->used = 0; \
        s->cap = 0; \
    } \
    \
    __attribute__((unused)) static inline void \
    prefix##_cleanup(TypeName *s) \
    { \
        prefix##_free(s); \
    } \
    \
    __attribute__((unused)) static inline void \
    prefix##_clear(TypeName *s) \
    { \
        if (s->states != NULL && s->cap > 0) { \
            memset(s->states, 0, s->cap); \
        } \
        s->len = 0; \
        s->used = 0; \
    } \
    \
    __attribute__((unused)) static inline bool \
    prefix##_rehash(TypeName *s, size_t new_cap) \
    { \
        if (new_cap < 8) { \
            new_cap = 8; \
        } \
        KeyType *nk = (KeyType *)malloc(new_cap * sizeof(KeyType)); \
        uint8_t *ns = (uint8_t *)calloc(new_cap, sizeof(uint8_t)); \
        if (nk == NULL || ns == NULL) { \
            free(nk); \
            free(ns); \
            return false; \
        } \
        size_t mask = new_cap - 1; \
        for (size_t i = 0; i < s->cap; i++) { \
            if (s->states[i] == HTAB_OCCUPIED) { \
                size_t idx = (size_t)(hash_fn(s->keys[i])) & mask; \
                while (ns[idx] == HTAB_OCCUPIED) { \
                    idx = (idx + 1) & mask; \
                } \
                nk[idx] = s->keys[i]; \
                ns[idx] = HTAB_OCCUPIED; \
            } \
        } \
        free(s->keys); \
        free(s->states); \
        s->keys = nk; \
        s->states = ns; \
        s->cap = new_cap; \
        s->used = s->len; \
        return true; \
    } \
    \
    __attribute__((unused)) static inline bool \
    prefix##_reserve(TypeName *s, size_t count) \
    { \
        size_t need = 8; \
        while (need * 7 < (count + 1) * 10) { \
            if (need > SIZE_MAX / 2) { \
                return false; \
            } \
            need *= 2; \
        } \
        if (need <= s->cap) { \
            return true; \
        } \
        return prefix##_rehash(s, need); \
    } \
    \
    __attribute__((unused)) static inline bool \
    prefix##_contains(const TypeName *s, KeyType key) \
    { \
        if (s->len == 0 || s->cap == 0) { \
            return false; \
        } \
        size_t mask = s->cap - 1; \
        size_t idx = (size_t)(hash_fn(key)) & mask; \
        for (;;) { \
            uint8_t st = s->states[idx]; \
            if (st == HTAB_EMPTY) { \
                return false; \
            } \
            if (st == HTAB_OCCUPIED && eq_fn(s->keys[idx], key)) { \
                return true; \
            } \
            idx = (idx + 1) & mask; \
        } \
    } \
    \
    __attribute__((unused)) static inline bool \
    prefix##_insert(TypeName *s, KeyType key, bool *inserted_out) \
    { \
        if (s->cap == 0 || (s->used + 1) * 10 >= s->cap * 7) { \
            size_t next_cap = (s->cap == 0) ? 8 : (s->len * 2 >= s->cap ? s->cap * 2 : s->cap); \
            if (!prefix##_rehash(s, next_cap)) { \
                return false; \
            } \
        } \
        size_t mask = s->cap - 1; \
        size_t idx = (size_t)(hash_fn(key)) & mask; \
        size_t first_tomb = SIZE_MAX; \
        for (;;) { \
            uint8_t st = s->states[idx]; \
            if (st == HTAB_EMPTY) { \
                size_t dst = (first_tomb != SIZE_MAX) ? first_tomb : idx; \
                s->keys[dst] = key; \
                s->states[dst] = HTAB_OCCUPIED; \
                s->len++; \
                if (first_tomb == SIZE_MAX) { \
                    s->used++; \
                } \
                if (inserted_out != NULL) { \
                    *inserted_out = true; \
                } \
                return true; \
            } \
            if (st == HTAB_OCCUPIED) { \
                if (eq_fn(s->keys[idx], key)) { \
                    if (inserted_out != NULL) { \
                        *inserted_out = false; \
                    } \
                    return true; \
                } \
            } \
            else if (first_tomb == SIZE_MAX) { \
                first_tomb = idx; \
            } \
            idx = (idx + 1) & mask; \
        } \
    } \
    \
    __attribute__((unused)) static inline bool \
    prefix##_erase(TypeName *s, KeyType key) \
    { \
        if (s->len == 0 || s->cap == 0) { \
            return false; \
        } \
        size_t mask = s->cap - 1; \
        size_t idx = (size_t)(hash_fn(key)) & mask; \
        for (;;) { \
            uint8_t st = s->states[idx]; \
            if (st == HTAB_EMPTY) { \
                return false; \
            } \
            if (st == HTAB_OCCUPIED && eq_fn(s->keys[idx], key)) { \
                s->states[idx] = HTAB_TOMBSTONE; \
                s->len--; \
                return true; \
            } \
            idx = (idx + 1) & mask; \
        } \
    } \
    \
    __attribute__((unused)) static inline void \
    prefix##_erase_at(TypeName *s, size_t idx) \
    { \
        s->states[idx] = HTAB_TOMBSTONE; \
        s->len--; \
    }


#define HMAP_DEFINE(TypeName, KeyType, ValType, prefix, hash_fn, eq_fn) \
    typedef struct { \
        KeyType *keys; \
        ValType *vals; \
        uint8_t *states; \
        size_t len; \
        size_t used; \
        size_t cap; \
    } TypeName; \
    \
    __attribute__((unused)) static inline void \
    prefix##_free(TypeName *m) \
    { \
        free(m->keys); \
        free(m->vals); \
        free(m->states); \
        m->keys = NULL; \
        m->vals = NULL; \
        m->states = NULL; \
        m->len = 0; \
        m->used = 0; \
        m->cap = 0; \
    } \
    \
    __attribute__((unused)) static inline void \
    prefix##_cleanup(TypeName *m) \
    { \
        prefix##_free(m); \
    } \
    \
    __attribute__((unused)) static inline void \
    prefix##_clear(TypeName *m) \
    { \
        if (m->states != NULL && m->cap > 0) { \
            memset(m->states, 0, m->cap); \
        } \
        m->len = 0; \
        m->used = 0; \
    } \
    \
    __attribute__((unused)) static inline bool \
    prefix##_rehash(TypeName *m, size_t new_cap) \
    { \
        if (new_cap < 8) { \
            new_cap = 8; \
        } \
        KeyType *nk = (KeyType *)malloc(new_cap * sizeof(KeyType)); \
        ValType *nv = (ValType *)malloc(new_cap * sizeof(ValType)); \
        uint8_t *ns = (uint8_t *)calloc(new_cap, sizeof(uint8_t)); \
        if (nk == NULL || nv == NULL || ns == NULL) { \
            free(nk); \
            free(nv); \
            free(ns); \
            return false; \
        } \
        size_t mask = new_cap - 1; \
        for (size_t i = 0; i < m->cap; i++) { \
            if (m->states[i] == HTAB_OCCUPIED) { \
                size_t idx = (size_t)(hash_fn(m->keys[i])) & mask; \
                while (ns[idx] == HTAB_OCCUPIED) { \
                    idx = (idx + 1) & mask; \
                } \
                nk[idx] = m->keys[i]; \
                nv[idx] = m->vals[i]; \
                ns[idx] = HTAB_OCCUPIED; \
            } \
        } \
        free(m->keys); \
        free(m->vals); \
        free(m->states); \
        m->keys = nk; \
        m->vals = nv; \
        m->states = ns; \
        m->cap = new_cap; \
        m->used = m->len; \
        return true; \
    } \
    \
    __attribute__((unused)) static inline bool \
    prefix##_reserve(TypeName *m, size_t count) \
    { \
        size_t need = 8; \
        while (need * 7 < (count + 1) * 10) { \
            if (need > SIZE_MAX / 2) { \
                return false; \
            } \
            need *= 2; \
        } \
        if (need <= m->cap) { \
            return true; \
        } \
        return prefix##_rehash(m, need); \
    } \
    \
    __attribute__((unused)) static inline ValType * \
    prefix##_find(const TypeName *m, KeyType key) \
    { \
        if (m->len == 0 || m->cap == 0) { \
            return NULL; \
        } \
        size_t mask = m->cap - 1; \
        size_t idx = (size_t)(hash_fn(key)) & mask; \
        for (;;) { \
            uint8_t st = m->states[idx]; \
            if (st == HTAB_EMPTY) { \
                return NULL; \
            } \
            if (st == HTAB_OCCUPIED && eq_fn(m->keys[idx], key)) { \
                return &m->vals[idx]; \
            } \
            idx = (idx + 1) & mask; \
        } \
    } \
    \
    __attribute__((unused)) static inline ValType * \
    prefix##_get_or_insert(TypeName *m, KeyType key, bool *inserted_out) \
    { \
        if (m->cap == 0 || (m->used + 1) * 10 >= m->cap * 7) { \
            size_t next_cap = (m->cap == 0) ? 8 : (m->len * 2 >= m->cap ? m->cap * 2 : m->cap); \
            if (!prefix##_rehash(m, next_cap)) { \
                return NULL; \
            } \
        } \
        size_t mask = m->cap - 1; \
        size_t idx = (size_t)(hash_fn(key)) & mask; \
        size_t first_tomb = SIZE_MAX; \
        for (;;) { \
            uint8_t st = m->states[idx]; \
            if (st == HTAB_EMPTY) { \
                size_t dst = (first_tomb != SIZE_MAX) ? first_tomb : idx; \
                m->keys[dst] = key; \
                memset(&m->vals[dst], 0, sizeof(ValType)); \
                m->states[dst] = HTAB_OCCUPIED; \
                m->len++; \
                if (first_tomb == SIZE_MAX) { \
                    m->used++; \
                } \
                if (inserted_out != NULL) { \
                    *inserted_out = true; \
                } \
                return &m->vals[dst]; \
            } \
            if (st == HTAB_OCCUPIED) { \
                if (eq_fn(m->keys[idx], key)) { \
                    if (inserted_out != NULL) { \
                        *inserted_out = false; \
                    } \
                    return &m->vals[idx]; \
                } \
            } \
            else if (first_tomb == SIZE_MAX) { \
                first_tomb = idx; \
            } \
            idx = (idx + 1) & mask; \
        } \
    } \
    \
    __attribute__((unused)) static inline bool \
    prefix##_erase(TypeName *m, KeyType key) \
    { \
        if (m->len == 0 || m->cap == 0) { \
            return false; \
        } \
        size_t mask = m->cap - 1; \
        size_t idx = (size_t)(hash_fn(key)) & mask; \
        for (;;) { \
            uint8_t st = m->states[idx]; \
            if (st == HTAB_EMPTY) { \
                return false; \
            } \
            if (st == HTAB_OCCUPIED && eq_fn(m->keys[idx], key)) { \
                m->states[idx] = HTAB_TOMBSTONE; \
                m->len--; \
                return true; \
            } \
            idx = (idx + 1) & mask; \
        } \
    } \
    \
    __attribute__((unused)) static inline void \
    prefix##_erase_at(TypeName *m, size_t idx) \
    { \
        m->states[idx] = HTAB_TOMBSTONE; \
        m->len--; \
    }

#define AUTO_HSET(TypeName, prefix) __attribute__((cleanup(prefix##_cleanup))) TypeName
#define AUTO_HMAP(TypeName, prefix) __attribute__((cleanup(prefix##_cleanup))) TypeName
