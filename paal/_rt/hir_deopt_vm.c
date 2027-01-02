// Compact bytecode mini-VM for cold HIR deopt, resuming, release, and frameless exits (docs/114).
//
// Invoked from QBE's generic `O.coldmap` (`coldexit` / `coldmap`) shared trampolines as:
//     uint64_t hir_deopt_vm(const void *table_ptr, const uint8_t *fp, const uint64_t *reg_save, uint32_t site_id)
//
// All pointer-bearing constants live exclusively in `consts[]` at the front of the flat table buffer; `sites[]`,
// `locs[]`, and `code[]` contain only indices and immediates so Vault artifacts can serialize them verbatim and
// materialize fresh `consts[]` on load.

#include "py.h"

#include <limits.h>
#include <stdint.h>
#include <string.h>

#include "eval.h"
#include "helpers.h"
#include "registry.h"
#include "rt.h"
#include "vec.h"
#include "watches.h"

#include "internal/pycore_dict.h"      // _PyDict_NewPresized
#include "internal/pycore_lock.h"      // PyMutex_Unlock
#include "internal/pycore_stackref.h"  // _PyStackRef and ops


// === === === //


// === Table binary format (mirrored in paal/hir/lowering/deoptvm.py) ===


enum {
    DEOPT_MAGIC = 0x5044564DU,  // "PDVM"
    DEOPT_VERSION = 2U,
};

typedef struct {
    uint32_t magic;
    uint32_t version;
    uint32_t n_consts;
    uint32_t n_sites;
    uint32_t n_locs;
    uint32_t code_bytes;
    uint32_t sites_off;
    uint32_t locs_off;
    uint32_t code_off;
    uint32_t wide_off;
    uint64_t wide_ptr;
} DeoptHeader;
_Static_assert(sizeof(DeoptHeader) == 48, "PaalDeoptHeader layout mismatch");

typedef struct {
    uint32_t loc_start;
    uint32_t code_off;
    uint16_t n_locs;
    uint16_t n_temps;
} DeoptSite;
_Static_assert(sizeof(DeoptSite) == 12, "PaalDeoptSite layout mismatch");

enum {
    LOC_REG = 0,
    LOC_SLOT = 1,
    LOC_CONST = 2,
    LOC_UNDEF = 3,
    LOC_SLOT_ADDR = 4,
    LOC_CONST_WIDE = 5,

    CLS_W = 0,  // 32-bit int (PAAL_CLS_L = 1 is 64-bit int)
    CLS_S = 2,  // 32-bit float (PAAL_CLS_D = 3 is 64-bit float)
};

// Packed 4-byte stackmap location: bits 0..1 = cls, bits 2..4 = kind, bits 5..31 = signed 27-bit value.
typedef struct {
    uint32_t word;
} DeoptLoc;
_Static_assert(sizeof(DeoptLoc) == 4, "PaalDeoptLoc layout mismatch");


// === ValRef encoding (16-bit: top 3 bits tag, low 13 bits index) ===


enum {
    VREF_NONE = 0xFFFFU,

    VREF_LOC = 0,
    VREF_CONST = 1,
    VREF_CONST_BORROW = 2,
    VREF_TEMP = 3,
    VREF_LOCAL = 4,
    VREF_LOCAL_BORROW = 5,
    VREF_SPECIAL = 6,
    VREF_DEREF_LOC = 7,

    SPEC_NULL = 0,
    SPEC_NONE_SR = 1,
    SPEC_TRUE_SR = 2,
    SPEC_FALSE_SR = 3,
    SPEC_NO_RESULT = 4,
    SPEC_DEOPT_SENTINEL = 5,
    SPEC_NONE_OBJ = 6,
    SPEC_TRUE_OBJ = 7,
    SPEC_FALSE_OBJ = 8,
    SPEC_FL_DEOPT = 9,
    SPEC_FL_RESUME = 10,
    SPEC_UB_INT_RESUME = 11,
    SPEC_UB_INT_DEOPT = 12,
    SPEC_TSTATE = 13,
    SPEC_FRAME = 14,
    SPEC_TID = 15,
    SPEC_SR_NULL = 16,
};


// === Bytecode opcodes ===


enum {
    OP_SET_CTX = 1,
    OP_MOV = 2,
    OP_JUMP = 3,
    OP_JUMP_IF_ZERO = 4,
    OP_JUMP_IF_NONZERO = 5,
    OP_JUMP_IF_EQ_I64 = 6,
    OP_RETURN = 7,
    OP_SET_CTX_012 = 8,
    OP_SET_CTX_FL0 = 9,

    OP_BOX_INT = 10,
    OP_BOX_FLOAT = 11,
    OP_BOX_BOOL = 12,
    OP_SR_OP = 13,
    OP_STORE_MEM_U64 = 14,
    OP_STORE_MEM_I64_IMM = 15,

    OP_FLUSH_LOCAL_INT = 20,
    OP_FLUSH_LOCAL_FLOAT = 21,
    OP_FLUSH_LOCAL_SR = 22,
    OP_STORE_FRAME = 23,
    OP_SET_SP_IP = 24,

    OP_MAT_TUPLE = 30,
    OP_MAT_LIST = 31,
    OP_MAT_DICT = 32,
    OP_MAT_BOUND_METHOD = 33,
    OP_MAT_RECORD_ALLOC = 34,
    OP_MAT_RECORD_CTOR = 35,
    OP_MAT_FUNC = 36,
    OP_MAT_INT_LIST = 37,
    OP_FREE_INT_LISTS = 38,
    OP_MAT_FLOAT_LIST = 39,

    OP_XCLOSE = 40,
    OP_XCLOSE_MANY = 41,
    OP_CLOSE_SLOTS = 42,
    OP_UNLOCK_ARRAYS = 43,
    OP_REFILL_GLOBAL = 44,
    OP_CHECK_FRAME_OR_DEPS = 45,
    OP_INC_PY_REC_DEPTH = 46,
    OP_XCLOSE_PTR = 47,

    OP_CALL_HELPER = 50,

    OP_NOTE_RESUME = 60,
    OP_RERUN_CALL = 61,
    OP_PUSH_CALLEE_FRAME = 62,
    OP_FINISH_PUSHED = 63,
    OP_LEAVE_CALLEE = 64,
    OP_FL_PUSH_DEOPT = 65,

    SR_SUB_BORROW = 0,
    SR_SUB_DUP = 1,
    SR_SUB_NEW_NULLABLE = 2,
    SR_SUB_STEAL_OBJ = 3,
    SR_SUB_AS_OBJ_BORROW = 4,
    SR_SUB_AS_OBJ_STEAL = 5,

    STORE_MODE_RAW = 0,
    STORE_MODE_BORROW = 1,
    STORE_MODE_DUP = 2,
    STORE_MODE_STEAL_OBJ = 3,
    STORE_MODE_NEW_NULLABLE = 4,

    REC_FIELD_OBJ = 0,
    REC_FIELD_U8 = 1,
    REC_FIELD_U16 = 2,
    REC_FIELD_U32 = 3,
    REC_FIELD_U64 = 4,
    REC_FIELD_F32 = 5,
    REC_FIELD_INLINE_OBJ = 6,

    RERUN_CALL = 0,
    RERUN_CALL_KW = 1,
    RERUN_CALL_EX = 2,
    RERUN_STORE_ATTR = 3,
    RERUN_STORE_SUBSCR = 4,
    RERUN_BINOP_ADD = 5,
    RERUN_BINOP_MUL = 6,
    RERUN_BINOP_SUB = 7,
    RERUN_BINOP_TRUEDIV = 8,
    RERUN_BINOP_GETITEM = 9,
    RERUN_COMPARE_OP = 10,
    RERUN_LOAD_ATTR_GETTER = 11,
    RERUN_LOAD_ATTR_GENERIC = 12,
    RERUN_CONTAINS_OP = 13,

    CALL_FLAG_OOM_FATAL = 0x10,
    CALL_FLAG_WRAP_SR_STEAL = 0x20,
};


// === Bytecode decoding & stackref helpers ===


_Noreturn static inline void
deopt_oom(void)
{
    Py_FatalError("paal: out of memory in compiled code");
}


static inline uint8_t
rd_u8(const uint8_t **p)
{
    return *(*p)++;
}


static inline uint16_t
rd_u16(const uint8_t **p)
{
    uint16_t v = 0;
    memcpy(&v, *p, sizeof(v));
    *p += sizeof(v);
    return v;
}


static inline int16_t
rd_i16(const uint8_t **p)
{
    int16_t v = 0;
    memcpy(&v, *p, sizeof(v));
    *p += sizeof(v);
    return v;
}


static inline uint32_t
rd_u32(const uint8_t **p)
{
    uint32_t v = 0;
    memcpy(&v, *p, sizeof(v));
    *p += sizeof(v);
    return v;
}


static inline _PyStackRef
sr_borrow_safe(_PyStackRef ref)
{
    if (PyStackRef_IsNullOrInt(ref)) {
        return ref;
    }
    return PyStackRef_FromPyObjectBorrow(PyStackRef_AsPyObjectBorrow(ref));
}


static inline _PyStackRef
sr_dup_safe(_PyStackRef ref)
{
    if (PyStackRef_IsNullOrInt(ref)) {
        return ref;
    }
    return PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(ref));
}


static inline PyObject *
sr_as_obj_borrow_safe(_PyStackRef ref)
{
    if (ref.bits == 0ULL || PyStackRef_IsNull(ref)) {
        return NULL;
    }
    return PyStackRef_AsPyObjectBorrow(ref);
}


static inline PyObject *
sr_as_obj_steal_safe(_PyStackRef ref)
{
    if (ref.bits == 0ULL || PyStackRef_IsNull(ref)) {
        return NULL;
    }
    return PyStackRef_AsPyObjectSteal(ref);
}


static inline _PyStackRef
sr_from_obj_new_nullable(PyObject *obj)
{
    if (obj == NULL) {
        return PyStackRef_NULL;
    }
    return PyStackRef_FromPyObjectNew(obj);
}


static inline void
close_frame_slots(_PyStackRef *slots, Py_ssize_t count)
{
    for (Py_ssize_t i = 0; i < count; i++) {
        _PyStackRef tmp = slots[i];
        slots[i] = PyStackRef_NULL;
        PyStackRef_XCLOSE(tmp);
    }
}


static inline uint64_t
read_loc(DeoptLoc loc, const uint8_t *fp, const uint64_t *reg_save, const uint64_t *wide_consts)
{
    uint8_t cls = (uint8_t)(loc.word & 3U);
    uint8_t kind = (uint8_t)((loc.word >> 2) & 7U);
    int64_t sval = (int64_t)((int32_t)(loc.word) >> 5);

    switch (kind) {
        case LOC_REG: {
            uint64_t v = reg_save[sval];
            if (cls == CLS_W || cls == CLS_S) {
                return v & 0xFFFFFFFFULL;
            }
            return v;
        }

        case LOC_SLOT: {
            const uint8_t *addr = fp + sval;
            if (cls == CLS_W || cls == CLS_S) {
                uint32_t w = 0;
                memcpy(&w, addr, sizeof(w));
                return (uint64_t)w;
            }

            uint64_t q = 0;
            memcpy(&q, addr, sizeof(q));
            return q;
        }

        case LOC_CONST:
            return (uint64_t)sval;

        case LOC_UNDEF:
            return 0ULL;

        case LOC_SLOT_ADDR:
            return (uintptr_t)(fp + sval);

        case LOC_CONST_WIDE:
            return wide_consts[sval];

        default:
            Py_FatalError("paal: invalid deopt stackmap location kind");
    }
}


static inline void
flush_slot_int(_PyStackRef *slot, int64_t val)
{
    _PyStackRef cur = *slot;
    if (!PyStackRef_IsNullOrInt(cur)) {
        PyObject *obj = PyStackRef_AsPyObjectBorrow(cur);
        if (PyLong_CheckExact(obj)) {
            int overflow = 0;
            long long cur_val = PyLong_AsLongLongAndOverflow(obj, &overflow);
            if (overflow == 0 && cur_val == (long long)val) {
                return;
            }
        }
    }

    PyObject *boxed = PyLong_FromSsize_t((Py_ssize_t)val);
    if (boxed == NULL) {
        deopt_oom();
    }

    *slot = PyStackRef_FromPyObjectSteal(boxed);
    PyStackRef_XCLOSE(cur);
}


static inline void
flush_slot_float(_PyStackRef *slot, uint64_t f64_bits)
{
    _PyStackRef cur = *slot;
    if (!PyStackRef_IsNullOrInt(cur)) {
        PyObject *obj = PyStackRef_AsPyObjectBorrow(cur);
        if (PyFloat_CheckExact(obj)) {
            double cur_d = PyFloat_AS_DOUBLE(obj);
            uint64_t cur_bits = 0;
            memcpy(&cur_bits, &cur_d, sizeof(cur_bits));
            if (cur_bits == f64_bits) {
                return;
            }
        }
    }

    double d = 0.0;
    memcpy(&d, &f64_bits, sizeof(d));
    PyObject *boxed = PyFloat_FromDouble(d);
    if (boxed == NULL) {
        deopt_oom();
    }

    *slot = PyStackRef_FromPyObjectSteal(boxed);
    PyStackRef_XCLOSE(cur);
}


// _Py_NO_SANITIZE_FUNCTION: invokes JIT llpy stubs (no Clang signature prologue) and type-erased C helpers.
static inline uint64_t _Py_NO_SANITIZE_FUNCTION
call_helper_raw(uintptr_t fn_addr, uint8_t nargs, const uint64_t *a)
{
    switch (nargs) {
        case 0: {
            uint64_t (*fn)(void) = (uint64_t (*)(void))fn_addr;
            return fn();
        }

        case 1: {
            uint64_t (*fn)(uint64_t) = (uint64_t (*)(uint64_t))fn_addr;
            return fn(a[0]);
        }

        case 2: {
            uint64_t (*fn)(uint64_t, uint64_t) = (uint64_t (*)(uint64_t, uint64_t))fn_addr;
            return fn(a[0], a[1]);
        }

        case 3: {
            uint64_t (*fn)(uint64_t, uint64_t, uint64_t) = (uint64_t (*)(uint64_t, uint64_t, uint64_t))fn_addr;
            return fn(a[0], a[1], a[2]);
        }

        case 4: {
            uint64_t (*fn)(uint64_t, uint64_t, uint64_t, uint64_t) =
                (uint64_t (*)(uint64_t, uint64_t, uint64_t, uint64_t))fn_addr;
            return fn(a[0], a[1], a[2], a[3]);
        }

        case 5: {
            uint64_t (*fn)(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t) =
                (uint64_t (*)(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t))fn_addr;
            return fn(a[0], a[1], a[2], a[3], a[4]);
        }

        case 6: {
            uint64_t (*fn)(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t) =
                (uint64_t (*)(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t))fn_addr;
            return fn(a[0], a[1], a[2], a[3], a[4], a[5]);
        }

        default:
            Py_FatalError("paal: deopt VM OP_CALL_HELPER nargs > 6");
    }
}


static inline PyObject * _Py_NO_SANITIZE_FUNCTION
call_mat_record_ctor(
    uintptr_t fn_addr,
    PyThreadState *tstate,
    PyObject *callee,
    _PyStackRef *fbuf,
    int64_t n_fields,
    uintptr_t stores_addr
) {
    PyObject *(*fn)(
        PyThreadState *, PyObject *, _PyStackRef *, int64_t, uintptr_t
    ) = (PyObject *(*)(
        PyThreadState *, PyObject *, _PyStackRef *, int64_t, uintptr_t
    ))fn_addr;

    return fn(tstate, callee, fbuf, n_fields, stores_addr);
}


static inline void _Py_NO_SANITIZE_FUNCTION
call_array_cache_clear(uintptr_t fn_addr, void *cbuf, int64_t start, int64_t count, uint64_t tid)
{
    void (*clear_fn)(void *, int64_t, int64_t, uint64_t) = (void (*)(void *, int64_t, int64_t, uint64_t))fn_addr;
    clear_fn(cbuf, start, count, tid);
}


static inline PyObject * _Py_NO_SANITIZE_FUNCTION
call_rerun_attr_getter(
    uintptr_t fn_addr,
    PyThreadState *tstate,
    _PyInterpreterFrame *frame,
    _PyStackRef *win,
    PyObject *e1,
    void *e2
) {
    PyObject *(*fn)(
        PyThreadState *, _PyInterpreterFrame *, _PyStackRef *, PyObject *, void *
    ) = (PyObject *(*)(
        PyThreadState *, _PyInterpreterFrame *, _PyStackRef *, PyObject *, void *
    ))fn_addr;

    return fn(tstate, frame, win, e1, e2);
}


static inline PyObject * _Py_NO_SANITIZE_FUNCTION
call_rerun_attr_generic(
    uintptr_t fn_addr,
    PyThreadState *tstate,
    _PyInterpreterFrame *frame,
    PyObject *owner,
    uint32_t oparg
) {
    PyObject *(*fn)(
        PyThreadState *, _PyInterpreterFrame *, PyObject *, uint32_t
    ) = (PyObject *(*)(
        PyThreadState *, _PyInterpreterFrame *, PyObject *, uint32_t
    ))fn_addr;

    return fn(tstate, frame, owner, oparg);
}


typedef struct {
    const DeoptLoc *site_locs;
    const uint8_t *fp;
    const uint64_t *reg_save;
    const uint64_t *wide_consts;
    const uint64_t *consts;
    uint64_t *temps;
    PyThreadState *tstate;
    _PyInterpreterFrame *frame;
} DeoptEvalCtx;


__attribute__((always_inline)) static inline uint64_t
deopt_eval_val(const DeoptEvalCtx *ctx, uint16_t vr)
{
    uint16_t tag = vr >> 13;
    uint16_t idx = vr & 0x1FFFU;

    switch (tag) {
        case VREF_LOC:
            return read_loc(ctx->site_locs[idx], ctx->fp, ctx->reg_save, ctx->wide_consts);

        case VREF_CONST:
            return ctx->consts[idx];

        case VREF_CONST_BORROW:
            return PyStackRef_FromPyObjectBorrow((PyObject *)(ctx->consts[idx])).bits;

        case VREF_TEMP:
            return ctx->temps[idx];

        case VREF_LOCAL:
            return ctx->frame->localsplus[idx].bits;

        case VREF_LOCAL_BORROW:
            return sr_borrow_safe(ctx->frame->localsplus[idx]).bits;

        case VREF_SPECIAL:
            switch (idx) {
                case SPEC_NULL:
                    return 0ULL;

                case SPEC_NONE_SR:
                    return PyStackRef_None.bits;

                case SPEC_TRUE_SR:
                    return PyStackRef_True.bits;

                case SPEC_FALSE_SR:
                    return PyStackRef_False.bits;

                case SPEC_NO_RESULT:
                    return 1ULL;

                case SPEC_DEOPT_SENTINEL:
                    return (uintptr_t)(deopt_sentinel());

                case SPEC_NONE_OBJ:
                    return (uintptr_t)Py_None;

                case SPEC_TRUE_OBJ:
                    return (uintptr_t)Py_True;

                case SPEC_FALSE_OBJ:
                    return (uintptr_t)Py_False;

                case SPEC_FL_DEOPT:
                    return 2ULL;

                case SPEC_FL_RESUME:
                    return 4ULL;

                case SPEC_UB_INT_RESUME:
                    return (uint64_t)(INT64_MIN + 4);

                case SPEC_UB_INT_DEOPT:
                    return (uint64_t)(INT64_MIN + 2);

                case SPEC_TSTATE:
                    return (uintptr_t)ctx->tstate;

                case SPEC_FRAME:
                    return (uintptr_t)ctx->frame;

                case SPEC_TID:
                    return (uint64_t)(_Py_ThreadId());

                case SPEC_SR_NULL:
                    return PyStackRef_NULL.bits;

                default:
                    Py_FatalError("paal: invalid deopt VM special ValRef");
            }

        case VREF_DEREF_LOC: {
            uintptr_t addr = (uintptr_t)(read_loc(ctx->site_locs[idx], ctx->fp, ctx->reg_save, ctx->wide_consts));
            uint64_t q = 0;
            memcpy(&q, (const void *)addr, sizeof(q));
            return q;
        }

        default:
            Py_FatalError("paal: invalid deopt VM ValRef tag");
    }
}


static inline _PyStackRef *
deopt_get_sr_buf(_PyStackRef *sr_small, StackRefVec *sr_heap, size_t n)
{
    if (n <= 64) {
        return sr_small;
    }

    if (!stackref_vec_resize(sr_heap, n)) {
        deopt_oom();
    }

    return sr_heap->data;
}


static uint64_t
hir_deopt_vm(
    const void *table_ptr,
    const uint8_t *fp,
    const uint64_t *reg_save,
    uint32_t site_id
) {
    const uint8_t *base = (const uint8_t *)table_ptr;
    const DeoptHeader *hdr = (const DeoptHeader *)base;
    if (hdr->magic != DEOPT_MAGIC || hdr->version != DEOPT_VERSION || site_id >= hdr->n_sites) {
        Py_FatalError("paal: invalid deopt table header or site_id");
    }

    const uint64_t *consts = (const uint64_t *)(base + sizeof(DeoptHeader));
    const DeoptSite *sites = (const DeoptSite *)(base + hdr->sites_off);
    const DeoptLoc *all_locs = (const DeoptLoc *)(base + hdr->locs_off);
    const uint8_t *all_code = base + hdr->code_off;
    const uint64_t *wide_consts = hdr->wide_ptr != 0ULL
        ? (const uint64_t *)((uintptr_t)(hdr->wide_ptr))
        : (hdr->wide_off != 0U ? (const uint64_t *)(base + hdr->wide_off) : NULL);

    DeoptSite site = sites[site_id];
    const DeoptLoc *site_locs = all_locs + site.loc_start;

    uint64_t temps_small[64];
    AUTO_VEC(U64Vec, u64_vec) temps_heap = {0};
    uint64_t *temps = temps_small;
    if (site.n_temps > 64) {
        if (!u64_vec_resize(&temps_heap, site.n_temps)) {
            deopt_oom();
        }
        temps = temps_heap.data;
    }

    _PyStackRef sr_small[64];
    AUTO_VEC(StackRefVec, stackref_vec) sr_heap = {0};

    DeoptEvalCtx vm = {
        .site_locs = site_locs,
        .fp = fp,
        .reg_save = reg_save,
        .wide_consts = wide_consts,
        .consts = consts,
        .temps = temps,
        .tstate = NULL,
        .frame = NULL,
    };

    _Py_CODEUNIT *bytecode = NULL;
    int32_t nlp = 0;

#define tstate (vm.tstate)
#define frame (vm.frame)
#define eval_val(vr) deopt_eval_val(&vm, (vr))
#define get_sr_buf(n) deopt_get_sr_buf(sr_small, &sr_heap, (n))

    const uint8_t *pc = all_code + site.code_off;
    const uint8_t *end = all_code + hdr->code_bytes;

    while (pc < end) {
        uint8_t op = rd_u8(&pc);

        switch (op) {
            case OP_SET_CTX: {
                uint16_t v_ts = rd_u16(&pc);
                uint16_t v_fr = rd_u16(&pc);
                uint16_t v_bc = rd_u16(&pc);
                uint16_t n_lp = rd_u16(&pc);

                tstate = (PyThreadState *)((uintptr_t)(eval_val(v_ts)));
                frame = (_PyInterpreterFrame *)((uintptr_t)(eval_val(v_fr)));
                bytecode = (_Py_CODEUNIT *)((uintptr_t)(eval_val(v_bc)));
                nlp = (int32_t)n_lp;
                break;
            }

            case OP_SET_CTX_012: {
                uint16_t n_lp = rd_u16(&pc);
                tstate = (PyThreadState *)((uintptr_t)(read_loc(site_locs[0], fp, reg_save, wide_consts)));
                frame = (_PyInterpreterFrame *)((uintptr_t)(read_loc(site_locs[1], fp, reg_save, wide_consts)));
                bytecode = (_Py_CODEUNIT *)((uintptr_t)(read_loc(site_locs[2], fp, reg_save, wide_consts)));
                nlp = (int32_t)n_lp;
                break;
            }

            case OP_SET_CTX_FL0: {
                uint16_t n_lp = rd_u16(&pc);
                tstate = (PyThreadState *)((uintptr_t)(read_loc(site_locs[0], fp, reg_save, wide_consts)));
                frame = NULL;
                bytecode = NULL;
                nlp = (int32_t)n_lp;
                break;
            }

            case OP_MOV: {
                uint16_t dst = rd_u16(&pc);
                uint16_t src = rd_u16(&pc);
                temps[dst] = eval_val(src);
                break;
            }

            case OP_JUMP: {
                int16_t rel = rd_i16(&pc);
                pc += rel;
                break;
            }

            case OP_JUMP_IF_ZERO: {
                uint16_t v_c = rd_u16(&pc);
                int16_t rel = rd_i16(&pc);
                if (eval_val(v_c) == 0ULL) {
                    pc += rel;
                }
                break;
            }

            case OP_JUMP_IF_NONZERO: {
                uint16_t v_c = rd_u16(&pc);
                int16_t rel = rd_i16(&pc);
                if (eval_val(v_c) != 0ULL) {
                    pc += rel;
                }
                break;
            }

            case OP_JUMP_IF_EQ_I64: {
                uint16_t v_a = rd_u16(&pc);
                int16_t imm = rd_i16(&pc);
                int16_t rel = rd_i16(&pc);
                if ((int64_t)(eval_val(v_a)) == (int64_t)imm) {
                    pc += rel;
                }
                break;
            }

            case OP_RETURN: {
                uint16_t v_ret = rd_u16(&pc);
                return eval_val(v_ret);
            }

            case OP_BOX_INT: {
                uint16_t dst = rd_u16(&pc);
                uint16_t v_raw = rd_u16(&pc);
                uint8_t flags = rd_u8(&pc);

                int64_t raw = (int64_t)(eval_val(v_raw));
                PyObject *obj = PyLong_FromSsize_t((Py_ssize_t)raw);
                if (obj == NULL) {
                    deopt_oom();
                }

                temps[dst] = (flags & 1U)
                    ? PyStackRef_FromPyObjectSteal(obj).bits
                    : (uintptr_t)obj;
                break;
            }

            case OP_BOX_FLOAT: {
                uint16_t dst = rd_u16(&pc);
                uint16_t v_raw = rd_u16(&pc);
                uint8_t flags = rd_u8(&pc);

                uint64_t bits = eval_val(v_raw);
                double d = 0.0;
                memcpy(&d, &bits, sizeof(d));
                PyObject *obj = PyFloat_FromDouble(d);
                if (obj == NULL) {
                    deopt_oom();
                }

                temps[dst] = (flags & 1U)
                    ? PyStackRef_FromPyObjectSteal(obj).bits
                    : (uintptr_t)obj;
                break;
            }

            case OP_BOX_BOOL: {
                uint16_t dst = rd_u16(&pc);
                uint16_t v_flag = rd_u16(&pc);
                uint8_t flags = rd_u8(&pc);

                bool truth = eval_val(v_flag) != 0ULL;
                if (flags & 1U) {
                    temps[dst] = truth ? PyStackRef_True.bits : PyStackRef_False.bits;
                }
                else {
                    temps[dst] = (uintptr_t)(truth ? Py_True : Py_False);
                }
                break;
            }

            case OP_SR_OP: {
                uint16_t dst = rd_u16(&pc);
                uint16_t v_src = rd_u16(&pc);
                uint8_t sub = rd_u8(&pc);
                uint64_t raw = eval_val(v_src);
                _PyStackRef sr = {(uintptr_t)raw};

                switch (sub) {
                    case SR_SUB_BORROW:
                        temps[dst] = sr_borrow_safe(sr).bits;
                        break;

                    case SR_SUB_DUP:
                        temps[dst] = sr_dup_safe(sr).bits;
                        break;

                    case SR_SUB_NEW_NULLABLE:
                        temps[dst] = sr_from_obj_new_nullable(sr_as_obj_borrow_safe(sr)).bits;
                        break;

                    case SR_SUB_STEAL_OBJ:
                        temps[dst] = raw == 0ULL
                            ? PyStackRef_NULL.bits
                            : PyStackRef_FromPyObjectSteal((PyObject *)((uintptr_t)raw))
                                  .bits;
                        break;

                    case SR_SUB_AS_OBJ_BORROW:
                        temps[dst] = (uintptr_t)(sr_as_obj_borrow_safe(sr));
                        break;

                    case SR_SUB_AS_OBJ_STEAL:
                        temps[dst] = (uintptr_t)(sr_as_obj_steal_safe(sr));
                        break;

                    default:
                        Py_FatalError("paal: invalid deopt VM OP_SR_OP subop");
                }

                break;
            }

            case OP_STORE_MEM_U64: {
                uint16_t v_addr = rd_u16(&pc);
                uint16_t v_val = rd_u16(&pc);
                uintptr_t addr = (uintptr_t)(eval_val(v_addr));
                uint64_t q = eval_val(v_val);
                memcpy((void *)addr, &q, sizeof(q));
                break;
            }

            case OP_STORE_MEM_I64_IMM: {
                uint16_t v_addr = rd_u16(&pc);
                int16_t imm = rd_i16(&pc);
                uintptr_t addr = (uintptr_t)(eval_val(v_addr));
                int64_t q = (int64_t)imm;
                memcpy((void *)addr, &q, sizeof(q));
                break;
            }

            case OP_FLUSH_LOCAL_INT: {
                uint16_t lidx = rd_u16(&pc);
                uint16_t v_raw = rd_u16(&pc);
                uint16_t v_live = rd_u16(&pc);

                if (v_live == VREF_NONE || eval_val(v_live) != 0ULL) {
                    flush_slot_int(&frame->localsplus[lidx], (int64_t)(eval_val(v_raw)));
                }
                break;
            }

            case OP_FLUSH_LOCAL_FLOAT: {
                uint16_t lidx = rd_u16(&pc);
                uint16_t v_raw = rd_u16(&pc);
                uint16_t v_live = rd_u16(&pc);

                if (v_live == VREF_NONE || eval_val(v_live) != 0ULL) {
                    flush_slot_float(&frame->localsplus[lidx], eval_val(v_raw));
                }
                break;
            }

            case OP_FLUSH_LOCAL_SR: {
                uint16_t lidx = rd_u16(&pc);
                uint16_t v_sr = rd_u16(&pc);
                _PyStackRef old = frame->localsplus[lidx];
                frame->localsplus[lidx] = (_PyStackRef){(uintptr_t)(eval_val(v_sr))};
                PyStackRef_XCLOSE(old);
                break;
            }

            case OP_STORE_FRAME: {
                uint16_t slot_idx = rd_u16(&pc);
                uint16_t v_val = rd_u16(&pc);
                uint8_t mode = rd_u8(&pc);
                uint64_t raw = eval_val(v_val);
                _PyStackRef sr = {(uintptr_t)raw};

                switch (mode) {
                    case STORE_MODE_RAW:
                        frame->localsplus[slot_idx] = sr;
                        break;

                    case STORE_MODE_BORROW:
                        frame->localsplus[slot_idx] = sr_borrow_safe(sr);
                        break;

                    case STORE_MODE_DUP:
                        frame->localsplus[slot_idx] = sr_dup_safe(sr);
                        break;

                    case STORE_MODE_STEAL_OBJ:
                        frame->localsplus[slot_idx] = raw == 0ULL
                            ? PyStackRef_NULL
                            : PyStackRef_FromPyObjectSteal(
                                (PyObject *)((uintptr_t)raw)
                            );
                        break;

                    case STORE_MODE_NEW_NULLABLE:
                        frame->localsplus[slot_idx] = sr_from_obj_new_nullable(sr_as_obj_borrow_safe(sr));
                        break;

                    default:
                        Py_FatalError("paal: invalid deopt VM OP_STORE_FRAME mode");
                }

                break;
            }

            case OP_SET_SP_IP: {
                uint16_t depth = rd_u16(&pc);
                uint32_t ip_off = rd_u32(&pc);
                uint8_t flags = rd_u8(&pc);

                if (flags & 1U) {
                    frame->stackpointer = frame->localsplus + nlp + depth;
                }

                if (flags & 2U) {
                    frame->instr_ptr = bytecode + (ip_off / (uint32_t)(sizeof(_Py_CODEUNIT)));
                }
                break;
            }

            case OP_MAT_TUPLE: {
                uint16_t dst = rd_u16(&pc);
                uint16_t n = rd_u16(&pc);

                PyObject *tup = PyTuple_New((Py_ssize_t)n);
                if (tup == NULL) {
                    deopt_oom();
                }

                bool track = false;
                for (uint16_t i = 0; i < n; i++) {
                    uint16_t va = rd_u16(&pc);
                    _PyStackRef sr = {(uintptr_t)(eval_val(va))};
                    PyObject *item = Py_NewRef(PyStackRef_AsPyObjectBorrow(sr));
                    if ((Py_TYPE(item)->tp_flags & Py_TPFLAGS_HAVE_GC) != 0) {
                        track = true;
                    }
                    PyTuple_SET_ITEM(tup, (Py_ssize_t)i, item);
                }

                if (!track && n != 0) {
                    PyObject_GC_UnTrack(tup);
                }

                temps[dst] = PyStackRef_FromPyObjectSteal(tup).bits;
                break;
            }

            case OP_MAT_LIST: {
                uint16_t dst = rd_u16(&pc);
                uint16_t n = rd_u16(&pc);

                PyObject *lst = PyList_New((Py_ssize_t)n);
                if (lst == NULL) {
                    deopt_oom();
                }

                for (uint16_t i = 0; i < n; i++) {
                    uint16_t va = rd_u16(&pc);
                    _PyStackRef sr = {(uintptr_t)(eval_val(va))};
                    PyObject *item = Py_NewRef(PyStackRef_AsPyObjectBorrow(sr));
                    PyList_SET_ITEM(lst, (Py_ssize_t)i, item);
                }

                temps[dst] = PyStackRef_FromPyObjectSteal(lst).bits;
                break;
            }

            case OP_MAT_DICT: {
                uint16_t dst = rd_u16(&pc);
                uint16_t n_pairs = rd_u16(&pc);

                PyObject *d = n_pairs == 0 ? PyDict_New() : _PyDict_NewPresized((Py_ssize_t)n_pairs);
                if (d == NULL) {
                    deopt_oom();
                }

                for (uint16_t i = 0; i < n_pairs; i++) {
                    uint16_t vk = rd_u16(&pc);
                    uint16_t vv = rd_u16(&pc);
                    PyObject *k = PyStackRef_AsPyObjectBorrow((_PyStackRef){(uintptr_t)(eval_val(vk))});
                    PyObject *v = PyStackRef_AsPyObjectBorrow((_PyStackRef){(uintptr_t)(eval_val(vv))});
                    if (PyDict_SetItem(d, k, v) < 0) {
                        deopt_oom();
                    }
                }

                temps[dst] = PyStackRef_FromPyObjectSteal(d).bits;
                break;
            }

            case OP_MAT_BOUND_METHOD: {
                uint16_t dst = rd_u16(&pc);
                uint16_t v_fn = rd_u16(&pc);
                uint16_t v_self = rd_u16(&pc);

                PyObject *fn = PyStackRef_AsPyObjectBorrow((_PyStackRef){(uintptr_t)(eval_val(v_fn))});
                PyObject *self = PyStackRef_AsPyObjectBorrow((_PyStackRef){(uintptr_t)(eval_val(v_self))});
                PyObject *m = PyMethod_New(fn, self);
                if (m == NULL) {
                    deopt_oom();
                }

                temps[dst] = PyStackRef_FromPyObjectSteal(m).bits;
                break;
            }

            case OP_MAT_FUNC: {
                uint16_t dst = rd_u16(&pc);
                uint16_t v_code = rd_u16(&pc);
                uint16_t v_fobj = rd_u16(&pc);
                uint16_t n_cells = rd_u16(&pc);

                PyObject *code_obj = PyStackRef_AsPyObjectBorrow(
                    (_PyStackRef){(uintptr_t)(eval_val(v_code))}
                );
                PyObject *globals = NULL;

                if (v_fobj != VREF_NONE) {
                    PyObject *fobj = (PyObject *)((uintptr_t)(eval_val(v_fobj)));
                    globals = PyFunction_GET_GLOBALS(fobj);
                }
                else if (frame != NULL && frame->f_globals != NULL) {
                    globals = frame->f_globals;
                }
                else {
                    globals = PyFunction_GET_GLOBALS(PyStackRef_AsPyObjectBorrow(frame->f_funcobj));
                }

                PyObject *fn = PyFunction_New(code_obj, globals);
                if (fn == NULL) {
                    deopt_oom();
                }

                if (n_cells > 0) {
                    PyObject *closure = PyTuple_New((Py_ssize_t)n_cells);
                    if (closure == NULL) {
                        deopt_oom();
                    }

                    for (uint16_t i = 0; i < n_cells; i++) {
                        uint16_t vc = rd_u16(&pc);
                        PyObject *cell = Py_NewRef(
                            PyStackRef_AsPyObjectBorrow((_PyStackRef){(uintptr_t)(eval_val(vc))})
                        );
                        PyTuple_SET_ITEM(closure, (Py_ssize_t)i, cell);
                    }

                    if (PyFunction_SetClosure(fn, closure) < 0) {
                        deopt_oom();
                    }

                    Py_DECREF(closure);
                }

                temps[dst] = PyStackRef_FromPyObjectSteal(fn).bits;
                break;
            }

            case OP_MAT_RECORD_ALLOC: {
                uint16_t dst = rd_u16(&pc);
                uint16_t v_cls = rd_u16(&pc);
                uint16_t n_fields = rd_u16(&pc);

                PyTypeObject *cls = (PyTypeObject *)((uintptr_t)(eval_val(v_cls)));
                PyObject *made = cls->tp_alloc(cls, 0);
                if (made == NULL) {
                    deopt_oom();
                }

                uint8_t *obj_bytes = (uint8_t *)made;
                for (uint16_t i = 0; i < n_fields; i++) {
                    uint16_t off = rd_u16(&pc);
                    uint8_t kind = rd_u8(&pc);
                    uint16_t va = rd_u16(&pc);
                    uint64_t raw = eval_val(va);

                    switch (kind) {
                        case REC_FIELD_OBJ: {
                            PyObject *fobj = Py_NewRef(
                                PyStackRef_AsPyObjectBorrow((_PyStackRef){(uintptr_t)raw})
                            );
                            memcpy(obj_bytes + off, &fobj, sizeof(fobj));
                            break;
                        }

                        case REC_FIELD_INLINE_OBJ: {
                            PyObject *fobj = Py_NewRef(
                                PyStackRef_AsPyObjectBorrow((_PyStackRef){(uintptr_t)raw})
                            );
                            PyObject **slot = (PyObject **)(obj_bytes + off);
                            _Py_atomic_store_ptr_release(slot, fobj);
                            PyDictValues *values = _PyObject_InlineValues(made);
                            Py_ssize_t ix = slot - values->values;
                            _PyDictValues_AddToInsertionOrder(values, ix);
                            break;
                        }

                        case REC_FIELD_U8: {
                            uint8_t b = (uint8_t)raw;
                            memcpy(obj_bytes + off, &b, sizeof(b));
                            break;
                        }

                        case REC_FIELD_U16: {
                            uint16_t h = (uint16_t)raw;
                            memcpy(obj_bytes + off, &h, sizeof(h));
                            break;
                        }

                        case REC_FIELD_U32: {
                            uint32_t w = (uint32_t)raw;
                            memcpy(obj_bytes + off, &w, sizeof(w));
                            break;
                        }

                        case REC_FIELD_U64: {
                            memcpy(obj_bytes + off, &raw, sizeof(raw));
                            break;
                        }

                        case REC_FIELD_F32: {
                            double d = 0.0;
                            memcpy(&d, &raw, sizeof(d));
                            float f = (float)d;
                            memcpy(obj_bytes + off, &f, sizeof(f));
                            break;
                        }

                        default:
                            Py_FatalError("paal: invalid deopt VM record field kind");
                    }
                }

                temps[dst] = PyStackRef_FromPyObjectSteal(made).bits;
                break;
            }

            case OP_MAT_RECORD_CTOR: {
                uint16_t dst = rd_u16(&pc);
                uint16_t v_helper = rd_u16(&pc);
                uint16_t v_callee = rd_u16(&pc);
                uint16_t v_stores = rd_u16(&pc);
                uint16_t n_fields = rd_u16(&pc);

                _PyStackRef *fbuf = get_sr_buf(n_fields);
                for (uint16_t i = 0; i < n_fields; i++) {
                    uint16_t va = rd_u16(&pc);
                    fbuf[i] = sr_borrow_safe((_PyStackRef){(uintptr_t)(eval_val(va))});
                }

                PyObject *callee = PyStackRef_AsPyObjectBorrow(
                    (_PyStackRef){(uintptr_t)(eval_val(v_callee))}
                );
                uintptr_t stores_addr = (uintptr_t)(eval_val(v_stores));

                PyObject *made = call_mat_record_ctor(
                    (uintptr_t)(eval_val(v_helper)),
                    tstate,
                    callee,
                    fbuf,
                    (int64_t)n_fields,
                    stores_addr
                );

                if (made == NULL) {
                    deopt_oom();
                }

                temps[dst] = PyStackRef_FromPyObjectSteal(made).bits;
                break;
            }

            case OP_MAT_INT_LIST: {
                uint16_t dst = rd_u16(&pc);
                uint16_t v_hdr = rd_u16(&pc);
                uint64_t raw = eval_val(v_hdr);
                if (raw == 0ULL || raw == PyStackRef_NULL.bits) {
                    temps[dst] = PyStackRef_NULL.bits;
                    break;
                }

                const uint8_t *hdr_p = (const uint8_t *)((uintptr_t)raw);
                const int64_t *data = NULL;
                int64_t len = 0;
                memcpy(&data, hdr_p, sizeof(data));
                memcpy(&len, hdr_p + 8, sizeof(len));

                PyObject *lst = PyList_New((Py_ssize_t)len);
                if (lst == NULL) {
                    deopt_oom();
                }

                for (int64_t i = 0; i < len; i++) {
                    PyObject *item = PyLong_FromSsize_t((Py_ssize_t)data[i]);
                    if (item == NULL) {
                        deopt_oom();
                    }
                    PyList_SET_ITEM(lst, (Py_ssize_t)i, item);
                }

                temps[dst] = PyStackRef_FromPyObjectSteal(lst).bits;
                break;
            }

            case OP_MAT_FLOAT_LIST: {
                uint16_t dst = rd_u16(&pc);
                uint16_t v_hdr = rd_u16(&pc);
                uint64_t raw = eval_val(v_hdr);
                if (raw == 0ULL || raw == PyStackRef_NULL.bits) {
                    temps[dst] = PyStackRef_NULL.bits;
                    break;
                }

                const uint8_t *hdr_p = (const uint8_t *)((uintptr_t)raw);
                const uint64_t *data = NULL;
                int64_t len = 0;
                memcpy(&data, hdr_p, sizeof(data));
                memcpy(&len, hdr_p + 8, sizeof(len));

                PyObject *lst = PyList_New((Py_ssize_t)len);
                if (lst == NULL) {
                    deopt_oom();
                }

                for (int64_t i = 0; i < len; i++) {
                    double d = 0.0;
                    memcpy(&d, data + i, sizeof(d));
                    PyObject *item = PyFloat_FromDouble(d);
                    if (item == NULL) {
                        deopt_oom();
                    }
                    PyList_SET_ITEM(lst, (Py_ssize_t)i, item);
                }

                temps[dst] = PyStackRef_FromPyObjectSteal(lst).bits;
                break;
            }

            case OP_FREE_INT_LISTS: {
                uint16_t v_buf = rd_u16(&pc);
                uint16_t n_slots = rd_u16(&pc);
                uint8_t *buf = (uint8_t *)((uintptr_t)(eval_val(v_buf)));

                for (uint16_t i = 0; i < n_slots; i++) {
                    uint8_t *hdr_p = buf + (size_t)i * 536U;
                    void *data = NULL;
                    memcpy(&data, hdr_p, sizeof(data));
                    uint8_t *inline_p = hdr_p + 24U;
                    if (data != NULL && data != (void *)inline_p) {
                        void *inl_v = (void *)inline_p;
                        int64_t zero = 0;
                        int64_t cap64 = 64;
                        memcpy(hdr_p, &inl_v, sizeof(inl_v));
                        memcpy(hdr_p + 8, &zero, sizeof(zero));
                        memcpy(hdr_p + 16, &cap64, sizeof(cap64));
                        PyMem_Free(data);
                    }
                }
                break;
            }

            case OP_XCLOSE: {
                uint16_t v_sr = rd_u16(&pc);
                _PyStackRef sr = {(uintptr_t)(eval_val(v_sr))};
                PyStackRef_XCLOSE(sr);
                break;
            }

            case OP_XCLOSE_MANY: {
                uint16_t n = rd_u16(&pc);
                for (uint16_t i = 0; i < n; i++) {
                    uint16_t v_sr = rd_u16(&pc);
                    _PyStackRef sr = {(uintptr_t)(eval_val(v_sr))};
                    PyStackRef_XCLOSE(sr);
                }
                break;
            }

            case OP_CLOSE_SLOTS: {
                uint16_t start_slot = rd_u16(&pc);
                uint16_t count = rd_u16(&pc);
                close_frame_slots(frame->localsplus + start_slot, (Py_ssize_t)count);
                break;
            }

            case OP_UNLOCK_ARRAYS: {
                uint16_t v_lock_buf = rd_u16(&pc);
                uint16_t n_locks = rd_u16(&pc);
                uint16_t v_cache_buf = rd_u16(&pc);
                uint16_t n_caches = rd_u16(&pc);
                uint16_t v_clear_fn = rd_u16(&pc);

                if (n_locks > 0) {
                    PyObject **lbuf = (PyObject **)((uintptr_t)(eval_val(v_lock_buf)));
                    for (int i = (int)n_locks - 1; i >= 0; i--) {
                        PyObject *p = lbuf[i];
                        if (p != NULL) {
                            lbuf[i] = NULL;
                            PyMutex_Unlock(&p->ob_mutex);
                        }
                    }
                }

                if (n_caches > 0) {
                    uint64_t *cbuf = (uint64_t *)((uintptr_t)(eval_val(v_cache_buf)));
                    if (cbuf[0] != 0ULL) {
                        call_array_cache_clear(
                            (uintptr_t)(eval_val(v_clear_fn)),
                            cbuf,
                            0,
                            (int64_t)n_caches,
                            (uint64_t)(_Py_ThreadId())
                        );
                    }
                }
                break;
            }

            case OP_REFILL_GLOBAL: {
                uint16_t v_g = rd_u16(&pc);
                uint16_t v_b = rd_u16(&pc);
                uint16_t v_nm = rd_u16(&pc);
                uint16_t v_cell = rd_u16(&pc);

                global_watch_refill_in(
                    (PyObject *)((uintptr_t)(eval_val(v_g))),
                    (PyObject *)((uintptr_t)(eval_val(v_b))),
                    (PyObject *)((uintptr_t)(eval_val(v_nm))),
                    (GlobalCell *)((uintptr_t)(eval_val(v_cell)))
                );
                break;
            }

            case OP_CHECK_FRAME_OR_DEPS: {
                uint16_t dst = rd_u16(&pc);
                uint16_t v_dep = rd_u16(&pc);
                uint8_t flags = rd_u8(&pc);

                bool bad = false;
                if ((flags & 1U) && frame->frame_obj != NULL) {
                    bad = true;
                }

                if (!bad && (flags & 2U)) {
                    const uint64_t *dp = (const uint64_t *)((uintptr_t)(eval_val(v_dep)));
                    if (__atomic_load_n(dp, __ATOMIC_ACQUIRE) == 0ULL) {
                        bad = true;
                    }
                }

                temps[dst] = bad ? 1ULL : 0ULL;
                break;
            }

            case OP_INC_PY_REC_DEPTH: {
                tstate->py_recursion_remaining += 1;
                break;
            }

            case OP_XCLOSE_PTR: {
                uint16_t v_ptr = rd_u16(&pc);
                _PyStackRef *slot = (_PyStackRef *)((uintptr_t)(eval_val(v_ptr)));
                _PyStackRef sr = *slot;
                *slot = PyStackRef_NULL;
                PyStackRef_XCLOSE(sr);
                break;
            }

            case OP_CALL_HELPER: {
                uint16_t dst = rd_u16(&pc);
                uint16_t v_fn = rd_u16(&pc);
                uint8_t flags_nargs = rd_u8(&pc);
                uint8_t nargs = flags_nargs & 0x0FU;

                uint64_t args[6] = {};
                for (uint8_t i = 0; i < nargs; i++) {
                    args[i] = eval_val(rd_u16(&pc));
                }

                uint64_t r = call_helper_raw((uintptr_t)(eval_val(v_fn)), nargs, args);
                if ((flags_nargs & CALL_FLAG_OOM_FATAL) && r == 0ULL) {
                    deopt_oom();
                }

                if (dst != VREF_NONE) {
                    if (flags_nargs & CALL_FLAG_WRAP_SR_STEAL) {
                        temps[dst] = r == 0ULL
                            ? PyStackRef_NULL.bits
                            : PyStackRef_FromPyObjectSteal((PyObject *)((uintptr_t)r))
                                  .bits;
                    }
                    else {
                        temps[dst] = r;
                    }
                }
                break;
            }

            case OP_NOTE_RESUME: {
                uint16_t v_cs = rd_u16(&pc);
                uint32_t callee_off = rd_u32(&pc);

                hir_note_resume(
                    tstate,
                    frame,
                    (CodeState *)((uintptr_t)(eval_val(v_cs))),
                    callee_off
                );
                break;
            }

            case OP_RERUN_CALL: {
                uint16_t dst = rd_u16(&pc);
                uint8_t kind = rd_u8(&pc);
                uint16_t base_depth = rd_u16(&pc);
                uint16_t window = rd_u16(&pc);
                uint32_t oparg = rd_u32(&pc);
                uint16_t v_e0 = rd_u16(&pc);
                uint16_t v_e1 = rd_u16(&pc);
                uint16_t v_e2 = rd_u16(&pc);

                _PyStackRef *win = frame->localsplus + nlp + base_depth;
                PyObject *res = NULL;

                switch (kind) {
                    case RERUN_CALL:
                        res = call_py(tstate, frame, win, (int)oparg);
                        break;

                    case RERUN_CALL_KW:
                        res = call_kw_py(tstate, frame, win, (int)oparg);
                        break;

                    case RERUN_CALL_EX:
                        res = helpers_call_ex(tstate, frame, win);
                        close_frame_slots(win, (Py_ssize_t)window);
                        frame->stackpointer = win;
                        break;

                    case RERUN_STORE_ATTR: {
                        int rc = PyObject_SetAttr(
                            PyStackRef_AsPyObjectBorrow(win[1]),
                            (PyObject *)((uintptr_t)(eval_val(v_e0))),
                            PyStackRef_AsPyObjectBorrow(win[0])
                        );

                        close_frame_slots(win, (Py_ssize_t)window);
                        frame->stackpointer = win;
                        res = (rc == 0) ? Py_NewRef(Py_None) : NULL;
                        break;
                    }

                    case RERUN_STORE_SUBSCR: {
                        int rc = PyObject_SetItem(
                            PyStackRef_AsPyObjectBorrow(win[1]),
                            PyStackRef_AsPyObjectBorrow(win[2]),
                            PyStackRef_AsPyObjectBorrow(win[0])
                        );

                        close_frame_slots(win, (Py_ssize_t)window);
                        frame->stackpointer = win;
                        res = (rc == 0) ? Py_NewRef(Py_None) : NULL;
                        break;
                    }

                    case RERUN_BINOP_ADD:
                        res = PyNumber_Add(
                            PyStackRef_AsPyObjectBorrow(win[0]),
                            PyStackRef_AsPyObjectBorrow(win[1])
                        );
                        close_frame_slots(win, (Py_ssize_t)window);
                        frame->stackpointer = win;
                        break;

                    case RERUN_BINOP_MUL:
                        res = PyNumber_Multiply(
                            PyStackRef_AsPyObjectBorrow(win[0]),
                            PyStackRef_AsPyObjectBorrow(win[1])
                        );
                        close_frame_slots(win, (Py_ssize_t)window);
                        frame->stackpointer = win;
                        break;

                    case RERUN_BINOP_SUB:
                        res = PyNumber_Subtract(
                            PyStackRef_AsPyObjectBorrow(win[0]),
                            PyStackRef_AsPyObjectBorrow(win[1])
                        );
                        close_frame_slots(win, (Py_ssize_t)window);
                        frame->stackpointer = win;
                        break;

                    case RERUN_BINOP_TRUEDIV:
                        res = PyNumber_TrueDivide(
                            PyStackRef_AsPyObjectBorrow(win[0]),
                            PyStackRef_AsPyObjectBorrow(win[1])
                        );
                        close_frame_slots(win, (Py_ssize_t)window);
                        frame->stackpointer = win;
                        break;

                    case RERUN_BINOP_GETITEM:
                        res = PyObject_GetItem(
                            PyStackRef_AsPyObjectBorrow(win[0]),
                            PyStackRef_AsPyObjectBorrow(win[1])
                        );
                        close_frame_slots(win, (Py_ssize_t)window);
                        frame->stackpointer = win;
                        break;

                    case RERUN_COMPARE_OP: {
                        PyObject *cmp_res = PyObject_RichCompare(
                            PyStackRef_AsPyObjectBorrow(win[0]),
                            PyStackRef_AsPyObjectBorrow(win[1]),
                            (int)(oparg >> 5)
                        );
                        close_frame_slots(win, (Py_ssize_t)window);
                        frame->stackpointer = win;

                        if ((oparg & 16U) && cmp_res != NULL) {
                            int truth = PyObject_IsTrue(cmp_res);
                            Py_DECREF(cmp_res);
                            if (truth < 0) {
                                res = NULL;
                            }
                            else {
                                res = Py_NewRef(truth ? Py_True : Py_False);
                            }
                        }
                        else {
                            res = cmp_res;
                        }
                        break;
                    }

                    case RERUN_CONTAINS_OP: {
                        int present = PySequence_Contains(
                            PyStackRef_AsPyObjectBorrow(win[1]),
                            PyStackRef_AsPyObjectBorrow(win[0])
                        );
                        close_frame_slots(win, (Py_ssize_t)window);
                        frame->stackpointer = win;

                        if (present < 0) {
                            res = NULL;
                        }
                        else {
                            bool ans = (present != 0) ^ ((oparg & 1U) != 0U);
                            res = Py_NewRef(ans ? Py_True : Py_False);
                        }
                        break;
                    }

                    case RERUN_LOAD_ATTR_GETTER: {
                        if (oparg != 0U) {
                            // LOAD_SUPER_ATTR: drop [super, type] and slide receiver to win[0]
                            close_frame_slots(win, 2);
                            win[0] = win[2];
                            win[2] = PyStackRef_NULL;
                        }

                        res = call_rerun_attr_getter(
                            (uintptr_t)(eval_val(v_e0)),
                            tstate,
                            frame,
                            win,
                            (PyObject *)((uintptr_t)(eval_val(v_e1))),
                            (void *)((uintptr_t)(eval_val(v_e2)))
                        );
                        break;
                    }

                    case RERUN_LOAD_ATTR_GENERIC: {
                        PyObject *owner = PyStackRef_AsPyObjectBorrow(
                            (_PyStackRef){(uintptr_t)(eval_val(v_e1))}
                        );

                        res = call_rerun_attr_generic(
                            (uintptr_t)(eval_val(v_e0)),
                            tstate,
                            frame,
                            owner,
                            oparg
                        );

                        _PyStackRef saved = win[0];
                        win[0] = PyStackRef_NULL;
                        frame->stackpointer = win;
                        PyStackRef_XCLOSE(saved);
                        break;
                    }

                    default:
                        Py_FatalError("paal: invalid deopt VM OP_RERUN_CALL kind");
                }

                temps[dst] = (uintptr_t)res;
                break;
            }

            case OP_PUSH_CALLEE_FRAME: {
                uint16_t dst = rd_u16(&pc);
                uint16_t v_prev = rd_u16(&pc);
                uint16_t v_func = rd_u16(&pc);
                uint16_t v_shape = rd_u16(&pc);
                uint16_t n_vals = rd_u16(&pc);

                _PyStackRef *vbuf = get_sr_buf(n_vals);
                for (uint16_t i = 0; i < n_vals; i++) {
                    vbuf[i] = (_PyStackRef){(uintptr_t)(eval_val(rd_u16(&pc)))};
                }

                _PyInterpreterFrame *pushed = hir_push_callee(
                    tstate,
                    (_PyInterpreterFrame *)((uintptr_t)(eval_val(v_prev))),
                    (PyObject *)((uintptr_t)(eval_val(v_func))),
                    vbuf,
                    eval_val(v_shape)
                );
                temps[dst] = (uintptr_t)pushed;
                break;
            }

            case OP_FINISH_PUSHED: {
                uint16_t dst = rd_u16(&pc);
                uint16_t v_ck = rd_u16(&pc);
                uint16_t v_res = rd_u16(&pc);
                uint16_t pops = rd_u16(&pc);
                uint8_t flags = rd_u8(&pc);
                uint8_t n_levels = rd_u8(&pc);

                _PyInterpreterFrame *ck_frame = (_PyInterpreterFrame *)((uintptr_t)(eval_val(v_ck)));
                hir_own_pushed(frame, ck_frame);

                bool has_ctors = (flags & 2U) != 0;
                size_t stride = has_ctors ? 2U : 1U;
                int64_t offs_small[32];
                AUTO_VEC(I64Vec, i64_vec) offs_heap = {0};
                int64_t *next_offs = offs_small;
                if ((size_t)n_levels * stride > 32U) {
                    if (!i64_vec_resize(&offs_heap, (size_t)n_levels * stride)) {
                        deopt_oom();
                    }
                    next_offs = offs_heap.data;
                }

                // Read per-level next_offsets + optional ctor_insts BEFORE running drops (so bytecode stream
                // pointer advances cleanly, while still evaluating ctor_insts before drops could touch them).
                for (uint8_t lv = 0; lv < n_levels; lv++) {
                    uint16_t v_off = rd_u16(&pc);
                    uint16_t v_ci = rd_u16(&pc);
                    next_offs[(size_t)lv * stride] = (int64_t)(eval_val(v_off));
                    if (has_ctors) {
                        if (v_ci == VREF_NONE) {
                            next_offs[(size_t)lv * stride + 1U] = 0;
                        }
                        else {
                            PyObject *ci = sr_as_obj_steal_safe((_PyStackRef){(uintptr_t)(eval_val(v_ci))});
                            next_offs[(size_t)lv * stride + 1U] = (intptr_t)ci;
                        }
                    }
                }

                uint16_t n_drops = rd_u16(&pc);
                for (uint16_t i = 0; i < n_drops; i++) {
                    _PyStackRef sr = {(uintptr_t)(eval_val(rd_u16(&pc)))};
                    PyStackRef_XCLOSE(sr);
                }

                PyObject *finished = hir_finish_pushed(
                    tstate,
                    frame,
                    ck_frame,
                    (PyObject *)((uintptr_t)(eval_val(v_res))),
                    (int)pops,
                    next_offs,
                    (int)flags
                );
                temps[dst] = (uintptr_t)finished;
                break;
            }

            case OP_LEAVE_CALLEE: {
                uint16_t dst = rd_u16(&pc);
                uint16_t v_ck = rd_u16(&pc);
                uint16_t v_brk = rd_u16(&pc);
                uint8_t flags = rd_u8(&pc);

                int rc = hir_leave_callee(
                    tstate,
                    frame,
                    (_PyInterpreterFrame *)((uintptr_t)(eval_val(v_ck))),
                    (uintptr_t)(eval_val(v_brk)),
                    (int)flags
                );
                temps[dst] = (uint64_t)rc;
                break;
            }

            case OP_FL_PUSH_DEOPT: {
                uint16_t v_func = rd_u16(&pc);
                uint16_t v_shape = rd_u16(&pc);
                uint16_t v_next_off = rd_u16(&pc);
                uint16_t v_pdrop = rd_u16(&pc);
                uint16_t n_vals = rd_u16(&pc);

                _PyStackRef *vbuf = get_sr_buf(n_vals);
                for (uint16_t i = 0; i < n_vals; i++) {
                    vbuf[i] = (_PyStackRef){(uintptr_t)(eval_val(rd_u16(&pc)))};
                }

                hir_frameless_push_deopt(
                    tstate,
                    (PyObject *)((uintptr_t)(eval_val(v_func))),
                    vbuf,
                    eval_val(v_shape),
                    (int64_t)(eval_val(v_next_off)),
                    (_PyStackRef){(uintptr_t)(eval_val(v_pdrop))}
                );
                break;
            }

            default:
                Py_FatalError("paal: unknown deopt VM opcode");
        }
    }

    Py_FatalError("paal: deopt VM fell off end of bytecode without OP_RETURN");

#undef tstate
#undef frame
#undef eval_val
#undef get_sr_buf
}

RT_HELPER("hir_deopt_vm", hir_deopt_vm);
