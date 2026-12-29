// Compact bytecode mini-VM for cold HIR deopt, resuming, release, and frameless exits (docs/114).
//
// Invoked from QBE's generic `O.coldmap` (`coldexit` / `coldmap`) shared trampolines as:
//     uint64_t hir_deopt_vm(const void *table_ptr, const uint8_t *fp, const uint64_t *reg_save, uint32_t site_id)
//
// All pointer-bearing constants live exclusively in `consts[]` at the front of the flat table buffer; `sites[]`,
// `locs[]`, and `code[]` contain only indices and immediates so Vault artifacts can serialize them verbatim and
// materialize fresh `consts[]` on load.

#include "python.hh"

#include <cstdint>
#include <cstring>
#include <limits>
#include <vector>

#include "eval.hh"
#include "helpers.hh"
#include "registry.hh"
#include "rt.hh"
#include "watches.hh"

#include "internal/pycore_dict.h"      // _PyDict_NewPresized
#include "internal/pycore_lock.h"      // PyMutex_Unlock
#include "internal/pycore_stackref.h"  // _PyStackRef and ops


namespace rt {


namespace {


// === Table binary format (mirrored in paal/hir/lowering/deoptvm.py) ===


static constexpr uint32_t DEOPT_MAGIC = 0x5044564DU;  // "PDVM"
static constexpr uint32_t DEOPT_VERSION = 2U;

struct DeoptHeader {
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
};
static_assert(sizeof(DeoptHeader) == 48, "PaalDeoptHeader layout mismatch");

struct DeoptSite {
    uint32_t loc_start;
    uint32_t code_off;
    uint16_t n_locs;
    uint16_t n_temps;
};
static_assert(sizeof(DeoptSite) == 12, "PaalDeoptSite layout mismatch");

static constexpr uint8_t LOC_REG = 0;
static constexpr uint8_t LOC_SLOT = 1;
static constexpr uint8_t LOC_CONST = 2;
static constexpr uint8_t LOC_UNDEF = 3;
static constexpr uint8_t LOC_SLOT_ADDR = 4;
static constexpr uint8_t LOC_CONST_WIDE = 5;

static constexpr uint8_t CLS_W = 0;  // 32-bit int (PAAL_CLS_L = 1 is 64-bit int)
static constexpr uint8_t CLS_S = 2;  // 32-bit float (PAAL_CLS_D = 3 is 64-bit float)

// Packed 4-byte stackmap location: bits 0..1 = cls, bits 2..4 = kind, bits 5..31 = signed 27-bit value.
struct DeoptLoc {
    uint32_t word;
};
static_assert(sizeof(DeoptLoc) == 4, "PaalDeoptLoc layout mismatch");


// === ValRef encoding (16-bit: top 3 bits tag, low 13 bits index) ===


static constexpr uint16_t VREF_NONE = 0xFFFFU;

static constexpr uint16_t VREF_LOC = 0;
static constexpr uint16_t VREF_CONST = 1;
static constexpr uint16_t VREF_CONST_BORROW = 2;
static constexpr uint16_t VREF_TEMP = 3;
static constexpr uint16_t VREF_LOCAL = 4;
static constexpr uint16_t VREF_LOCAL_BORROW = 5;
static constexpr uint16_t VREF_SPECIAL = 6;
static constexpr uint16_t VREF_DEREF_LOC = 7;

static constexpr uint16_t SPEC_NULL = 0;
static constexpr uint16_t SPEC_NONE_SR = 1;
static constexpr uint16_t SPEC_TRUE_SR = 2;
static constexpr uint16_t SPEC_FALSE_SR = 3;
static constexpr uint16_t SPEC_NO_RESULT = 4;
static constexpr uint16_t SPEC_DEOPT_SENTINEL = 5;
static constexpr uint16_t SPEC_NONE_OBJ = 6;
static constexpr uint16_t SPEC_TRUE_OBJ = 7;
static constexpr uint16_t SPEC_FALSE_OBJ = 8;
static constexpr uint16_t SPEC_FL_DEOPT = 9;
static constexpr uint16_t SPEC_FL_RESUME = 10;
static constexpr uint16_t SPEC_UB_INT_RESUME = 11;
static constexpr uint16_t SPEC_UB_INT_DEOPT = 12;
static constexpr uint16_t SPEC_TSTATE = 13;
static constexpr uint16_t SPEC_FRAME = 14;
static constexpr uint16_t SPEC_TID = 15;
static constexpr uint16_t SPEC_SR_NULL = 16;


// === Bytecode opcodes ===


static constexpr uint8_t OP_SET_CTX = 1;
static constexpr uint8_t OP_MOV = 2;
static constexpr uint8_t OP_JUMP = 3;
static constexpr uint8_t OP_JUMP_IF_ZERO = 4;
static constexpr uint8_t OP_JUMP_IF_NONZERO = 5;
static constexpr uint8_t OP_JUMP_IF_EQ_I64 = 6;
static constexpr uint8_t OP_RETURN = 7;
static constexpr uint8_t OP_SET_CTX_012 = 8;
static constexpr uint8_t OP_SET_CTX_FL0 = 9;

static constexpr uint8_t OP_BOX_INT = 10;
static constexpr uint8_t OP_BOX_FLOAT = 11;
static constexpr uint8_t OP_BOX_BOOL = 12;
static constexpr uint8_t OP_SR_OP = 13;
static constexpr uint8_t OP_STORE_MEM_U64 = 14;
static constexpr uint8_t OP_STORE_MEM_I64_IMM = 15;

static constexpr uint8_t OP_FLUSH_LOCAL_INT = 20;
static constexpr uint8_t OP_FLUSH_LOCAL_FLOAT = 21;
static constexpr uint8_t OP_FLUSH_LOCAL_SR = 22;
static constexpr uint8_t OP_STORE_FRAME = 23;
static constexpr uint8_t OP_SET_SP_IP = 24;

static constexpr uint8_t OP_MAT_TUPLE = 30;
static constexpr uint8_t OP_MAT_LIST = 31;
static constexpr uint8_t OP_MAT_DICT = 32;
static constexpr uint8_t OP_MAT_BOUND_METHOD = 33;
static constexpr uint8_t OP_MAT_RECORD_ALLOC = 34;
static constexpr uint8_t OP_MAT_RECORD_CTOR = 35;
static constexpr uint8_t OP_MAT_FUNC = 36;

static constexpr uint8_t OP_XCLOSE = 40;
static constexpr uint8_t OP_XCLOSE_MANY = 41;
static constexpr uint8_t OP_CLOSE_SLOTS = 42;
static constexpr uint8_t OP_UNLOCK_ARRAYS = 43;
static constexpr uint8_t OP_REFILL_GLOBAL = 44;
static constexpr uint8_t OP_CHECK_FRAME_OR_DEPS = 45;
static constexpr uint8_t OP_INC_PY_REC_DEPTH = 46;
static constexpr uint8_t OP_XCLOSE_PTR = 47;

static constexpr uint8_t OP_CALL_HELPER = 50;

static constexpr uint8_t OP_NOTE_RESUME = 60;
static constexpr uint8_t OP_RERUN_CALL = 61;
static constexpr uint8_t OP_PUSH_CALLEE_FRAME = 62;
static constexpr uint8_t OP_FINISH_PUSHED = 63;
static constexpr uint8_t OP_LEAVE_CALLEE = 64;
static constexpr uint8_t OP_FL_PUSH_DEOPT = 65;

static constexpr uint8_t SR_SUB_BORROW = 0;
static constexpr uint8_t SR_SUB_DUP = 1;
static constexpr uint8_t SR_SUB_NEW_NULLABLE = 2;
static constexpr uint8_t SR_SUB_STEAL_OBJ = 3;
static constexpr uint8_t SR_SUB_AS_OBJ_BORROW = 4;
static constexpr uint8_t SR_SUB_AS_OBJ_STEAL = 5;

static constexpr uint8_t STORE_MODE_RAW = 0;
static constexpr uint8_t STORE_MODE_BORROW = 1;
static constexpr uint8_t STORE_MODE_DUP = 2;
static constexpr uint8_t STORE_MODE_STEAL_OBJ = 3;
static constexpr uint8_t STORE_MODE_NEW_NULLABLE = 4;

static constexpr uint8_t REC_FIELD_OBJ = 0;
static constexpr uint8_t REC_FIELD_U8 = 1;
static constexpr uint8_t REC_FIELD_U16 = 2;
static constexpr uint8_t REC_FIELD_U32 = 3;
static constexpr uint8_t REC_FIELD_U64 = 4;
static constexpr uint8_t REC_FIELD_F32 = 5;
static constexpr uint8_t REC_FIELD_INLINE_OBJ = 6;

static constexpr uint8_t RERUN_CALL = 0;
static constexpr uint8_t RERUN_CALL_KW = 1;
static constexpr uint8_t RERUN_CALL_EX = 2;
static constexpr uint8_t RERUN_STORE_ATTR = 3;
static constexpr uint8_t RERUN_STORE_SUBSCR = 4;
static constexpr uint8_t RERUN_BINOP_ADD = 5;
static constexpr uint8_t RERUN_BINOP_MUL = 6;
static constexpr uint8_t RERUN_BINOP_SUB = 7;
static constexpr uint8_t RERUN_BINOP_TRUEDIV = 8;
static constexpr uint8_t RERUN_BINOP_GETITEM = 9;
static constexpr uint8_t RERUN_COMPARE_OP = 10;
static constexpr uint8_t RERUN_LOAD_ATTR_GETTER = 11;
static constexpr uint8_t RERUN_LOAD_ATTR_GENERIC = 12;
static constexpr uint8_t RERUN_CONTAINS_OP = 13;

static constexpr uint8_t CALL_FLAG_OOM_FATAL = 0x10;
static constexpr uint8_t CALL_FLAG_WRAP_SR_STEAL = 0x20;


// === Bytecode decoding & stackref helpers ===


[[noreturn]] static inline void
deopt_oom()
{
    Py_FatalError("paal: out of memory in compiled code");
}


static inline uint8_t
rd_u8(const uint8_t *&p)
{
    return *p++;
}


static inline uint16_t
rd_u16(const uint8_t *&p)
{
    uint16_t v = 0;
    std::memcpy(&v, p, sizeof(v));
    p += sizeof(v);
    return v;
}


static inline int16_t
rd_i16(const uint8_t *&p)
{
    int16_t v = 0;
    std::memcpy(&v, p, sizeof(v));
    p += sizeof(v);
    return v;
}


static inline uint32_t
rd_u32(const uint8_t *&p)
{
    uint32_t v = 0;
    std::memcpy(&v, p, sizeof(v));
    p += sizeof(v);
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
        return nullptr;
    }
    return PyStackRef_AsPyObjectBorrow(ref);
}


static inline PyObject *
sr_as_obj_steal_safe(_PyStackRef ref)
{
    if (ref.bits == 0ULL || PyStackRef_IsNull(ref)) {
        return nullptr;
    }
    return PyStackRef_AsPyObjectSteal(ref);
}


static inline _PyStackRef
sr_from_obj_new_nullable(PyObject *obj)
{
    if (obj == nullptr) {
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
read_loc(const DeoptLoc &loc, const uint8_t *fp, const uint64_t *reg_save, const uint64_t *wide_consts)
{
    uint8_t cls = static_cast<uint8_t>(loc.word & 3U);
    uint8_t kind = static_cast<uint8_t>((loc.word >> 2) & 7U);
    int64_t sval = static_cast<int64_t>(static_cast<int32_t>(loc.word) >> 5);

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
                std::memcpy(&w, addr, sizeof(w));
                return static_cast<uint64_t>(w);
            }
            uint64_t q = 0;
            std::memcpy(&q, addr, sizeof(q));
            return q;
        }

        case LOC_CONST:
            return static_cast<uint64_t>(sval);

        case LOC_UNDEF:
            return 0ULL;

        case LOC_SLOT_ADDR:
            return reinterpret_cast<uintptr_t>(fp + sval);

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
            if (overflow == 0 && cur_val == static_cast<long long>(val)) {
                return;
            }
        }
    }
    PyObject *boxed = PyLong_FromSsize_t(static_cast<Py_ssize_t>(val));
    if (boxed == nullptr) {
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
            std::memcpy(&cur_bits, &cur_d, sizeof(cur_bits));
            if (cur_bits == f64_bits) {
                return;
            }
        }
    }
    double d = 0.0;
    std::memcpy(&d, &f64_bits, sizeof(d));
    PyObject *boxed = PyFloat_FromDouble(d);
    if (boxed == nullptr) {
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
            auto fn = reinterpret_cast<uint64_t (*)()>(fn_addr);
            return fn();
        }
        case 1: {
            auto fn = reinterpret_cast<uint64_t (*)(uint64_t)>(fn_addr);
            return fn(a[0]);
        }
        case 2: {
            auto fn = reinterpret_cast<uint64_t (*)(uint64_t, uint64_t)>(fn_addr);
            return fn(a[0], a[1]);
        }
        case 3: {
            auto fn = reinterpret_cast<uint64_t (*)(uint64_t, uint64_t, uint64_t)>(fn_addr);
            return fn(a[0], a[1], a[2]);
        }
        case 4: {
            auto fn = reinterpret_cast<uint64_t (*)(uint64_t, uint64_t, uint64_t, uint64_t)>(fn_addr);
            return fn(a[0], a[1], a[2], a[3]);
        }
        case 5: {
            auto fn = reinterpret_cast<uint64_t (*)(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t)>(fn_addr);
            return fn(a[0], a[1], a[2], a[3], a[4]);
        }
        case 6: {
            auto fn = reinterpret_cast<
                uint64_t (*)(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t)
            >(fn_addr);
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
    auto fn = reinterpret_cast<PyObject *(*)(
        PyThreadState *, PyObject *, _PyStackRef *, int64_t, uintptr_t
    )>(fn_addr);
    return fn(tstate, callee, fbuf, n_fields, stores_addr);
}


static inline void _Py_NO_SANITIZE_FUNCTION
call_array_cache_clear(uintptr_t fn_addr, void *cbuf, int64_t start, int64_t count, uint64_t tid)
{
    auto clear_fn = reinterpret_cast<void (*)(void *, int64_t, int64_t, uint64_t)>(fn_addr);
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
    auto fn = reinterpret_cast<PyObject *(*)(
        PyThreadState *, _PyInterpreterFrame *, _PyStackRef *, PyObject *, void *
    )>(fn_addr);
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
    auto fn = reinterpret_cast<PyObject *(*)(
        PyThreadState *, _PyInterpreterFrame *, PyObject *, uint32_t
    )>(fn_addr);
    return fn(tstate, frame, owner, oparg);
}


}  // namespace


static uint64_t
hir_deopt_vm(
    const void *table_ptr,
    const uint8_t *fp,
    const uint64_t *reg_save,
    uint32_t site_id
) {
    const auto *base = static_cast<const uint8_t *>(table_ptr);
    const auto *hdr = reinterpret_cast<const DeoptHeader *>(base);
    if (hdr->magic != DEOPT_MAGIC || hdr->version != DEOPT_VERSION || site_id >= hdr->n_sites) {
        Py_FatalError("paal: invalid deopt table header or site_id");
    }

    const auto *consts = reinterpret_cast<const uint64_t *>(base + sizeof(DeoptHeader));
    const auto *sites = reinterpret_cast<const DeoptSite *>(base + hdr->sites_off);
    const auto *all_locs = reinterpret_cast<const DeoptLoc *>(base + hdr->locs_off);
    const uint8_t *all_code = base + hdr->code_off;
    const uint64_t *wide_consts = hdr->wide_ptr != 0ULL
        ? reinterpret_cast<const uint64_t *>(static_cast<uintptr_t>(hdr->wide_ptr))
        : (hdr->wide_off != 0U ? reinterpret_cast<const uint64_t *>(base + hdr->wide_off) : nullptr);

    const DeoptSite &site = sites[site_id];
    const DeoptLoc *site_locs = all_locs + site.loc_start;

    uint64_t temps_small[64];
    std::vector<uint64_t> temps_heap;
    uint64_t *temps = temps_small;
    if (site.n_temps > 64) {
        temps_heap.resize(site.n_temps, 0);
        temps = temps_heap.data();
    }

    _PyStackRef sr_small[64];
    std::vector<_PyStackRef> sr_heap;
    auto get_sr_buf = [&](size_t n) -> _PyStackRef * {
        if (n <= 64) {
            return sr_small;
        }
        sr_heap.resize(n);
        return sr_heap.data();
    };

    PyThreadState *tstate = nullptr;
    _PyInterpreterFrame *frame = nullptr;
    _Py_CODEUNIT *bytecode = nullptr;
    int32_t nlp = 0;

    auto eval_val = [&](uint16_t vr) __attribute__((always_inline)) -> uint64_t {
        uint16_t tag = vr >> 13;
        uint16_t idx = vr & 0x1FFFU;

        switch (tag) {
            case VREF_LOC:
                return read_loc(site_locs[idx], fp, reg_save, wide_consts);

            case VREF_CONST:
                return consts[idx];

            case VREF_CONST_BORROW:
                return PyStackRef_FromPyObjectBorrow(reinterpret_cast<PyObject *>(consts[idx])).bits;

            case VREF_TEMP:
                return temps[idx];

            case VREF_LOCAL:
                return frame->localsplus[idx].bits;

            case VREF_LOCAL_BORROW:
                return sr_borrow_safe(frame->localsplus[idx]).bits;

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
                        return reinterpret_cast<uintptr_t>(deopt_sentinel());

                    case SPEC_NONE_OBJ:
                        return reinterpret_cast<uintptr_t>(Py_None);

                    case SPEC_TRUE_OBJ:
                        return reinterpret_cast<uintptr_t>(Py_True);

                    case SPEC_FALSE_OBJ:
                        return reinterpret_cast<uintptr_t>(Py_False);

                    case SPEC_FL_DEOPT:
                        return 2ULL;

                    case SPEC_FL_RESUME:
                        return 4ULL;

                    case SPEC_UB_INT_RESUME:
                        return static_cast<uint64_t>(std::numeric_limits<int64_t>::min() + 4);

                    case SPEC_UB_INT_DEOPT:
                        return static_cast<uint64_t>(std::numeric_limits<int64_t>::min() + 2);

                    case SPEC_TSTATE:
                        return reinterpret_cast<uintptr_t>(tstate);

                    case SPEC_FRAME:
                        return reinterpret_cast<uintptr_t>(frame);

                    case SPEC_TID:
                        return static_cast<uint64_t>(_Py_ThreadId());

                    case SPEC_SR_NULL:
                        return PyStackRef_NULL.bits;

                    default:
                        Py_FatalError("paal: invalid deopt VM special ValRef");
                }

            case VREF_DEREF_LOC: {
                uintptr_t addr = static_cast<uintptr_t>(read_loc(site_locs[idx], fp, reg_save, wide_consts));
                uint64_t q = 0;
                std::memcpy(&q, reinterpret_cast<const void *>(addr), sizeof(q));
                return q;
            }

            default:
                Py_FatalError("paal: invalid deopt VM ValRef tag");
        }
    };

    const uint8_t *pc = all_code + site.code_off;
    const uint8_t *end = all_code + hdr->code_bytes;

    while (pc < end) {
        uint8_t op = rd_u8(pc);

        switch (op) {
            case OP_SET_CTX: {
                uint16_t v_ts = rd_u16(pc);
                uint16_t v_fr = rd_u16(pc);
                uint16_t v_bc = rd_u16(pc);
                uint16_t n_lp = rd_u16(pc);
                tstate = reinterpret_cast<PyThreadState *>(static_cast<uintptr_t>(eval_val(v_ts)));
                frame = reinterpret_cast<_PyInterpreterFrame *>(static_cast<uintptr_t>(eval_val(v_fr)));
                bytecode = reinterpret_cast<_Py_CODEUNIT *>(static_cast<uintptr_t>(eval_val(v_bc)));
                nlp = static_cast<int32_t>(n_lp);
                break;
            }

            case OP_SET_CTX_012: {
                uint16_t n_lp = rd_u16(pc);
                tstate = reinterpret_cast<PyThreadState *>(
                    static_cast<uintptr_t>(read_loc(site_locs[0], fp, reg_save, wide_consts)));
                frame = reinterpret_cast<_PyInterpreterFrame *>(
                    static_cast<uintptr_t>(read_loc(site_locs[1], fp, reg_save, wide_consts)));
                bytecode = reinterpret_cast<_Py_CODEUNIT *>(
                    static_cast<uintptr_t>(read_loc(site_locs[2], fp, reg_save, wide_consts)));
                nlp = static_cast<int32_t>(n_lp);
                break;
            }

            case OP_SET_CTX_FL0: {
                uint16_t n_lp = rd_u16(pc);
                tstate = reinterpret_cast<PyThreadState *>(
                    static_cast<uintptr_t>(read_loc(site_locs[0], fp, reg_save, wide_consts)));
                frame = nullptr;
                bytecode = nullptr;
                nlp = static_cast<int32_t>(n_lp);
                break;
            }

            case OP_MOV: {
                uint16_t dst = rd_u16(pc);
                uint16_t src = rd_u16(pc);
                temps[dst] = eval_val(src);
                break;
            }

            case OP_JUMP: {
                int16_t rel = rd_i16(pc);
                pc += rel;
                break;
            }

            case OP_JUMP_IF_ZERO: {
                uint16_t v_c = rd_u16(pc);
                int16_t rel = rd_i16(pc);
                if (eval_val(v_c) == 0ULL) {
                    pc += rel;
                }
                break;
            }

            case OP_JUMP_IF_NONZERO: {
                uint16_t v_c = rd_u16(pc);
                int16_t rel = rd_i16(pc);
                if (eval_val(v_c) != 0ULL) {
                    pc += rel;
                }
                break;
            }

            case OP_JUMP_IF_EQ_I64: {
                uint16_t v_a = rd_u16(pc);
                int16_t imm = rd_i16(pc);
                int16_t rel = rd_i16(pc);
                if (static_cast<int64_t>(eval_val(v_a)) == static_cast<int64_t>(imm)) {
                    pc += rel;
                }
                break;
            }

            case OP_RETURN: {
                uint16_t v_ret = rd_u16(pc);
                return eval_val(v_ret);
            }

            case OP_BOX_INT: {
                uint16_t dst = rd_u16(pc);
                uint16_t v_raw = rd_u16(pc);
                uint8_t flags = rd_u8(pc);
                int64_t raw = static_cast<int64_t>(eval_val(v_raw));
                PyObject *obj = PyLong_FromSsize_t(static_cast<Py_ssize_t>(raw));
                if (obj == nullptr) {
                    deopt_oom();
                }
                temps[dst] = (flags & 1U)
                    ? PyStackRef_FromPyObjectSteal(obj).bits
                    : reinterpret_cast<uintptr_t>(obj);
                break;
            }

            case OP_BOX_FLOAT: {
                uint16_t dst = rd_u16(pc);
                uint16_t v_raw = rd_u16(pc);
                uint8_t flags = rd_u8(pc);
                uint64_t bits = eval_val(v_raw);
                double d = 0.0;
                std::memcpy(&d, &bits, sizeof(d));
                PyObject *obj = PyFloat_FromDouble(d);
                if (obj == nullptr) {
                    deopt_oom();
                }
                temps[dst] = (flags & 1U)
                    ? PyStackRef_FromPyObjectSteal(obj).bits
                    : reinterpret_cast<uintptr_t>(obj);
                break;
            }

            case OP_BOX_BOOL: {
                uint16_t dst = rd_u16(pc);
                uint16_t v_flag = rd_u16(pc);
                uint8_t flags = rd_u8(pc);
                bool truth = eval_val(v_flag) != 0ULL;
                if (flags & 1U) {
                    temps[dst] = truth ? PyStackRef_True.bits : PyStackRef_False.bits;
                }
                else {
                    temps[dst] = reinterpret_cast<uintptr_t>(truth ? Py_True : Py_False);
                }
                break;
            }

            case OP_SR_OP: {
                uint16_t dst = rd_u16(pc);
                uint16_t v_src = rd_u16(pc);
                uint8_t sub = rd_u8(pc);
                uint64_t raw = eval_val(v_src);
                _PyStackRef sr{static_cast<uintptr_t>(raw)};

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
                            : PyStackRef_FromPyObjectSteal(reinterpret_cast<PyObject *>(static_cast<uintptr_t>(raw)))
                                  .bits;
                        break;

                    case SR_SUB_AS_OBJ_BORROW:
                        temps[dst] = reinterpret_cast<uintptr_t>(sr_as_obj_borrow_safe(sr));
                        break;

                    case SR_SUB_AS_OBJ_STEAL:
                        temps[dst] = reinterpret_cast<uintptr_t>(sr_as_obj_steal_safe(sr));
                        break;

                    default:
                        Py_FatalError("paal: invalid deopt VM OP_SR_OP subop");
                }

                break;
            }

            case OP_STORE_MEM_U64: {
                uint16_t v_addr = rd_u16(pc);
                uint16_t v_val = rd_u16(pc);
                uintptr_t addr = static_cast<uintptr_t>(eval_val(v_addr));
                uint64_t q = eval_val(v_val);
                std::memcpy(reinterpret_cast<void *>(addr), &q, sizeof(q));
                break;
            }

            case OP_STORE_MEM_I64_IMM: {
                uint16_t v_addr = rd_u16(pc);
                int16_t imm = rd_i16(pc);
                uintptr_t addr = static_cast<uintptr_t>(eval_val(v_addr));
                int64_t q = static_cast<int64_t>(imm);
                std::memcpy(reinterpret_cast<void *>(addr), &q, sizeof(q));
                break;
            }

            case OP_FLUSH_LOCAL_INT: {
                uint16_t lidx = rd_u16(pc);
                uint16_t v_raw = rd_u16(pc);
                uint16_t v_live = rd_u16(pc);
                if (v_live == VREF_NONE || eval_val(v_live) != 0ULL) {
                    flush_slot_int(&frame->localsplus[lidx], static_cast<int64_t>(eval_val(v_raw)));
                }
                break;
            }

            case OP_FLUSH_LOCAL_FLOAT: {
                uint16_t lidx = rd_u16(pc);
                uint16_t v_raw = rd_u16(pc);
                uint16_t v_live = rd_u16(pc);
                if (v_live == VREF_NONE || eval_val(v_live) != 0ULL) {
                    flush_slot_float(&frame->localsplus[lidx], eval_val(v_raw));
                }
                break;
            }

            case OP_FLUSH_LOCAL_SR: {
                uint16_t lidx = rd_u16(pc);
                uint16_t v_sr = rd_u16(pc);
                _PyStackRef old = frame->localsplus[lidx];
                frame->localsplus[lidx] = _PyStackRef{static_cast<uintptr_t>(eval_val(v_sr))};
                PyStackRef_XCLOSE(old);
                break;
            }

            case OP_STORE_FRAME: {
                uint16_t slot_idx = rd_u16(pc);
                uint16_t v_val = rd_u16(pc);
                uint8_t mode = rd_u8(pc);
                uint64_t raw = eval_val(v_val);
                _PyStackRef sr{static_cast<uintptr_t>(raw)};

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
                                  reinterpret_cast<PyObject *>(static_cast<uintptr_t>(raw)));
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
                uint16_t depth = rd_u16(pc);
                uint32_t ip_off = rd_u32(pc);
                uint8_t flags = rd_u8(pc);
                if (flags & 1U) {
                    frame->stackpointer = frame->localsplus + nlp + depth;
                }
                if (flags & 2U) {
                    frame->instr_ptr = bytecode + (ip_off / static_cast<uint32_t>(sizeof(_Py_CODEUNIT)));
                }
                break;
            }

            case OP_MAT_TUPLE: {
                uint16_t dst = rd_u16(pc);
                uint16_t n = rd_u16(pc);
                PyObject *tup = PyTuple_New(static_cast<Py_ssize_t>(n));
                if (tup == nullptr) {
                    deopt_oom();
                }
                bool track = false;
                for (uint16_t i = 0; i < n; i++) {
                    uint16_t va = rd_u16(pc);
                    _PyStackRef sr{static_cast<uintptr_t>(eval_val(va))};
                    PyObject *item = Py_NewRef(PyStackRef_AsPyObjectBorrow(sr));
                    if ((Py_TYPE(item)->tp_flags & Py_TPFLAGS_HAVE_GC) != 0) {
                        track = true;
                    }
                    PyTuple_SET_ITEM(tup, static_cast<Py_ssize_t>(i), item);
                }
                if (!track && n != 0) {
                    PyObject_GC_UnTrack(tup);
                }
                temps[dst] = PyStackRef_FromPyObjectSteal(tup).bits;
                break;
            }

            case OP_MAT_LIST: {
                uint16_t dst = rd_u16(pc);
                uint16_t n = rd_u16(pc);
                PyObject *lst = PyList_New(static_cast<Py_ssize_t>(n));
                if (lst == nullptr) {
                    deopt_oom();
                }
                for (uint16_t i = 0; i < n; i++) {
                    uint16_t va = rd_u16(pc);
                    _PyStackRef sr{static_cast<uintptr_t>(eval_val(va))};
                    PyObject *item = Py_NewRef(PyStackRef_AsPyObjectBorrow(sr));
                    PyList_SET_ITEM(lst, static_cast<Py_ssize_t>(i), item);
                }
                temps[dst] = PyStackRef_FromPyObjectSteal(lst).bits;
                break;
            }

            case OP_MAT_DICT: {
                uint16_t dst = rd_u16(pc);
                uint16_t n_pairs = rd_u16(pc);
                PyObject *d = n_pairs == 0 ? PyDict_New() : _PyDict_NewPresized(static_cast<Py_ssize_t>(n_pairs));
                if (d == nullptr) {
                    deopt_oom();
                }
                for (uint16_t i = 0; i < n_pairs; i++) {
                    uint16_t vk = rd_u16(pc);
                    uint16_t vv = rd_u16(pc);
                    PyObject *k = PyStackRef_AsPyObjectBorrow(_PyStackRef{static_cast<uintptr_t>(eval_val(vk))});
                    PyObject *v = PyStackRef_AsPyObjectBorrow(_PyStackRef{static_cast<uintptr_t>(eval_val(vv))});
                    if (PyDict_SetItem(d, k, v) < 0) {
                        deopt_oom();
                    }
                }
                temps[dst] = PyStackRef_FromPyObjectSteal(d).bits;
                break;
            }

            case OP_MAT_BOUND_METHOD: {
                uint16_t dst = rd_u16(pc);
                uint16_t v_fn = rd_u16(pc);
                uint16_t v_self = rd_u16(pc);
                PyObject *fn = PyStackRef_AsPyObjectBorrow(_PyStackRef{static_cast<uintptr_t>(eval_val(v_fn))});
                PyObject *self = PyStackRef_AsPyObjectBorrow(_PyStackRef{static_cast<uintptr_t>(eval_val(v_self))});
                PyObject *m = PyMethod_New(fn, self);
                if (m == nullptr) {
                    deopt_oom();
                }
                temps[dst] = PyStackRef_FromPyObjectSteal(m).bits;
                break;
            }

            case OP_MAT_FUNC: {
                uint16_t dst = rd_u16(pc);
                uint16_t v_code = rd_u16(pc);
                uint16_t v_fobj = rd_u16(pc);
                uint16_t n_cells = rd_u16(pc);
                PyObject *code_obj = PyStackRef_AsPyObjectBorrow(
                    _PyStackRef{static_cast<uintptr_t>(eval_val(v_code))});
                PyObject *globals = nullptr;
                if (v_fobj != VREF_NONE) {
                    auto *fobj = reinterpret_cast<PyObject *>(static_cast<uintptr_t>(eval_val(v_fobj)));
                    globals = PyFunction_GET_GLOBALS(fobj);
                }
                else if (frame != nullptr && frame->f_globals != nullptr) {
                    globals = frame->f_globals;
                }
                else {
                    globals = PyFunction_GET_GLOBALS(PyStackRef_AsPyObjectBorrow(frame->f_funcobj));
                }
                PyObject *fn = PyFunction_New(code_obj, globals);
                if (fn == nullptr) {
                    deopt_oom();
                }
                if (n_cells > 0) {
                    PyObject *closure = PyTuple_New(static_cast<Py_ssize_t>(n_cells));
                    if (closure == nullptr) {
                        deopt_oom();
                    }
                    for (uint16_t i = 0; i < n_cells; i++) {
                        uint16_t vc = rd_u16(pc);
                        PyObject *cell = Py_NewRef(
                            PyStackRef_AsPyObjectBorrow(_PyStackRef{static_cast<uintptr_t>(eval_val(vc))}));
                        PyTuple_SET_ITEM(closure, static_cast<Py_ssize_t>(i), cell);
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
                uint16_t dst = rd_u16(pc);
                uint16_t v_cls = rd_u16(pc);
                uint16_t n_fields = rd_u16(pc);
                auto *cls = reinterpret_cast<PyTypeObject *>(static_cast<uintptr_t>(eval_val(v_cls)));
                PyObject *made = cls->tp_alloc(cls, 0);
                if (made == nullptr) {
                    deopt_oom();
                }
                auto *obj_bytes = reinterpret_cast<uint8_t *>(made);

                for (uint16_t i = 0; i < n_fields; i++) {
                    uint16_t off = rd_u16(pc);
                    uint8_t kind = rd_u8(pc);
                    uint16_t va = rd_u16(pc);
                    uint64_t raw = eval_val(va);

                    switch (kind) {
                        case REC_FIELD_OBJ: {
                            PyObject *fobj = Py_NewRef(
                                PyStackRef_AsPyObjectBorrow(_PyStackRef{static_cast<uintptr_t>(raw)}));
                            std::memcpy(obj_bytes + off, &fobj, sizeof(fobj));
                            break;
                        }

                        case REC_FIELD_INLINE_OBJ: {
                            PyObject *fobj = Py_NewRef(
                                PyStackRef_AsPyObjectBorrow(_PyStackRef{static_cast<uintptr_t>(raw)}));
                            auto **slot = reinterpret_cast<PyObject **>(obj_bytes + off);
                            _Py_atomic_store_ptr_release(slot, fobj);
                            PyDictValues *values = _PyObject_InlineValues(made);
                            Py_ssize_t ix = slot - values->values;
                            _PyDictValues_AddToInsertionOrder(values, ix);
                            break;
                        }

                        case REC_FIELD_U8: {
                            uint8_t b = static_cast<uint8_t>(raw);
                            std::memcpy(obj_bytes + off, &b, sizeof(b));
                            break;
                        }

                        case REC_FIELD_U16: {
                            uint16_t h = static_cast<uint16_t>(raw);
                            std::memcpy(obj_bytes + off, &h, sizeof(h));
                            break;
                        }

                        case REC_FIELD_U32: {
                            uint32_t w = static_cast<uint32_t>(raw);
                            std::memcpy(obj_bytes + off, &w, sizeof(w));
                            break;
                        }

                        case REC_FIELD_U64: {
                            std::memcpy(obj_bytes + off, &raw, sizeof(raw));
                            break;
                        }

                        case REC_FIELD_F32: {
                            double d = 0.0;
                            std::memcpy(&d, &raw, sizeof(d));
                            float f = static_cast<float>(d);
                            std::memcpy(obj_bytes + off, &f, sizeof(f));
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
                uint16_t dst = rd_u16(pc);
                uint16_t v_helper = rd_u16(pc);
                uint16_t v_callee = rd_u16(pc);
                uint16_t v_stores = rd_u16(pc);
                uint16_t n_fields = rd_u16(pc);
                _PyStackRef *fbuf = get_sr_buf(n_fields);
                for (uint16_t i = 0; i < n_fields; i++) {
                    uint16_t va = rd_u16(pc);
                    fbuf[i] = sr_borrow_safe(_PyStackRef{static_cast<uintptr_t>(eval_val(va))});
                }
                PyObject *callee = PyStackRef_AsPyObjectBorrow(
                    _PyStackRef{static_cast<uintptr_t>(eval_val(v_callee))});
                uintptr_t stores_addr = static_cast<uintptr_t>(eval_val(v_stores));
                PyObject *made = call_mat_record_ctor(
                    static_cast<uintptr_t>(eval_val(v_helper)),
                    tstate,
                    callee,
                    fbuf,
                    static_cast<int64_t>(n_fields),
                    stores_addr
                );
                if (made == nullptr) {
                    deopt_oom();
                }
                temps[dst] = PyStackRef_FromPyObjectSteal(made).bits;
                break;
            }

            case OP_XCLOSE: {
                uint16_t v_sr = rd_u16(pc);
                _PyStackRef sr{static_cast<uintptr_t>(eval_val(v_sr))};
                PyStackRef_XCLOSE(sr);
                break;
            }

            case OP_XCLOSE_MANY: {
                uint16_t n = rd_u16(pc);
                for (uint16_t i = 0; i < n; i++) {
                    uint16_t v_sr = rd_u16(pc);
                    _PyStackRef sr{static_cast<uintptr_t>(eval_val(v_sr))};
                    PyStackRef_XCLOSE(sr);
                }
                break;
            }

            case OP_CLOSE_SLOTS: {
                uint16_t start_slot = rd_u16(pc);
                uint16_t count = rd_u16(pc);
                close_frame_slots(frame->localsplus + start_slot, static_cast<Py_ssize_t>(count));
                break;
            }

            case OP_UNLOCK_ARRAYS: {
                uint16_t v_lock_buf = rd_u16(pc);
                uint16_t n_locks = rd_u16(pc);
                uint16_t v_cache_buf = rd_u16(pc);
                uint16_t n_caches = rd_u16(pc);
                uint16_t v_clear_fn = rd_u16(pc);
                if (n_locks > 0) {
                    auto *lbuf = reinterpret_cast<PyObject **>(static_cast<uintptr_t>(eval_val(v_lock_buf)));
                    for (int i = static_cast<int>(n_locks) - 1; i >= 0; i--) {
                        PyObject *p = lbuf[i];
                        if (p != nullptr) {
                            lbuf[i] = nullptr;
                            PyMutex_Unlock(&p->ob_mutex);
                        }
                    }
                }
                if (n_caches > 0) {
                    auto *cbuf = reinterpret_cast<uint64_t *>(static_cast<uintptr_t>(eval_val(v_cache_buf)));
                    if (cbuf[0] != 0ULL) {
                        call_array_cache_clear(
                            static_cast<uintptr_t>(eval_val(v_clear_fn)),
                            cbuf,
                            0,
                            static_cast<int64_t>(n_caches),
                            static_cast<uint64_t>(_Py_ThreadId())
                        );
                    }
                }
                break;
            }

            case OP_REFILL_GLOBAL: {
                uint16_t v_g = rd_u16(pc);
                uint16_t v_b = rd_u16(pc);
                uint16_t v_nm = rd_u16(pc);
                uint16_t v_cell = rd_u16(pc);
                global_watch_refill_in(
                    reinterpret_cast<PyObject *>(static_cast<uintptr_t>(eval_val(v_g))),
                    reinterpret_cast<PyObject *>(static_cast<uintptr_t>(eval_val(v_b))),
                    reinterpret_cast<PyObject *>(static_cast<uintptr_t>(eval_val(v_nm))),
                    reinterpret_cast<GlobalCell *>(static_cast<uintptr_t>(eval_val(v_cell)))
                );
                break;
            }

            case OP_CHECK_FRAME_OR_DEPS: {
                uint16_t dst = rd_u16(pc);
                uint16_t v_dep = rd_u16(pc);
                uint8_t flags = rd_u8(pc);
                bool bad = false;
                if ((flags & 1U) && frame->frame_obj != nullptr) {
                    bad = true;
                }
                if (!bad && (flags & 2U)) {
                    const auto *dp = reinterpret_cast<const uint64_t *>(static_cast<uintptr_t>(eval_val(v_dep)));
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
                uint16_t v_ptr = rd_u16(pc);
                auto *slot = reinterpret_cast<_PyStackRef *>(static_cast<uintptr_t>(eval_val(v_ptr)));
                _PyStackRef sr = *slot;
                *slot = PyStackRef_NULL;
                PyStackRef_XCLOSE(sr);
                break;
            }

            case OP_CALL_HELPER: {
                uint16_t dst = rd_u16(pc);
                uint16_t v_fn = rd_u16(pc);
                uint8_t flags_nargs = rd_u8(pc);
                uint8_t nargs = flags_nargs & 0x0FU;
                uint64_t args[6] = {};
                for (uint8_t i = 0; i < nargs; i++) {
                    args[i] = eval_val(rd_u16(pc));
                }
                uint64_t r = call_helper_raw(static_cast<uintptr_t>(eval_val(v_fn)), nargs, args);
                if ((flags_nargs & CALL_FLAG_OOM_FATAL) && r == 0ULL) {
                    deopt_oom();
                }
                if (dst != VREF_NONE) {
                    if (flags_nargs & CALL_FLAG_WRAP_SR_STEAL) {
                        temps[dst] = r == 0ULL
                            ? PyStackRef_NULL.bits
                            : PyStackRef_FromPyObjectSteal(reinterpret_cast<PyObject *>(static_cast<uintptr_t>(r)))
                                  .bits;
                    }
                    else {
                        temps[dst] = r;
                    }
                }
                break;
            }

            case OP_NOTE_RESUME: {
                uint16_t v_cs = rd_u16(pc);
                uint32_t callee_off = rd_u32(pc);
                hir_note_resume(
                    tstate,
                    frame,
                    reinterpret_cast<CodeState *>(static_cast<uintptr_t>(eval_val(v_cs))),
                    callee_off
                );
                break;
            }

            case OP_RERUN_CALL: {
                uint16_t dst = rd_u16(pc);
                uint8_t kind = rd_u8(pc);
                uint16_t base_depth = rd_u16(pc);
                uint16_t window = rd_u16(pc);
                uint32_t oparg = rd_u32(pc);
                uint16_t v_e0 = rd_u16(pc);
                uint16_t v_e1 = rd_u16(pc);
                uint16_t v_e2 = rd_u16(pc);

                _PyStackRef *win = frame->localsplus + nlp + base_depth;
                PyObject *res = nullptr;

                switch (kind) {
                    case RERUN_CALL:
                        res = call_py(tstate, frame, win, static_cast<int>(oparg));
                        break;

                    case RERUN_CALL_KW:
                        res = call_kw_py(tstate, frame, win, static_cast<int>(oparg));
                        break;

                    case RERUN_CALL_EX:
                        res = helpers_call_ex(tstate, frame, win);
                        close_frame_slots(win, static_cast<Py_ssize_t>(window));
                        frame->stackpointer = win;
                        break;

                    case RERUN_STORE_ATTR: {
                        int rc = PyObject_SetAttr(
                            PyStackRef_AsPyObjectBorrow(win[1]),
                            reinterpret_cast<PyObject *>(static_cast<uintptr_t>(eval_val(v_e0))),
                            PyStackRef_AsPyObjectBorrow(win[0])
                        );
                        close_frame_slots(win, static_cast<Py_ssize_t>(window));
                        frame->stackpointer = win;
                        res = (rc == 0) ? Py_NewRef(Py_None) : nullptr;
                        break;
                    }

                    case RERUN_STORE_SUBSCR: {
                        int rc = PyObject_SetItem(
                            PyStackRef_AsPyObjectBorrow(win[1]),
                            PyStackRef_AsPyObjectBorrow(win[2]),
                            PyStackRef_AsPyObjectBorrow(win[0])
                        );
                        close_frame_slots(win, static_cast<Py_ssize_t>(window));
                        frame->stackpointer = win;
                        res = (rc == 0) ? Py_NewRef(Py_None) : nullptr;
                        break;
                    }

                    case RERUN_BINOP_ADD:
                        res = PyNumber_Add(
                            PyStackRef_AsPyObjectBorrow(win[0]), PyStackRef_AsPyObjectBorrow(win[1]));
                        close_frame_slots(win, static_cast<Py_ssize_t>(window));
                        frame->stackpointer = win;
                        break;

                    case RERUN_BINOP_MUL:
                        res = PyNumber_Multiply(
                            PyStackRef_AsPyObjectBorrow(win[0]), PyStackRef_AsPyObjectBorrow(win[1]));
                        close_frame_slots(win, static_cast<Py_ssize_t>(window));
                        frame->stackpointer = win;
                        break;

                    case RERUN_BINOP_SUB:
                        res = PyNumber_Subtract(
                            PyStackRef_AsPyObjectBorrow(win[0]), PyStackRef_AsPyObjectBorrow(win[1]));
                        close_frame_slots(win, static_cast<Py_ssize_t>(window));
                        frame->stackpointer = win;
                        break;

                    case RERUN_BINOP_TRUEDIV:
                        res = PyNumber_TrueDivide(
                            PyStackRef_AsPyObjectBorrow(win[0]), PyStackRef_AsPyObjectBorrow(win[1]));
                        close_frame_slots(win, static_cast<Py_ssize_t>(window));
                        frame->stackpointer = win;
                        break;

                    case RERUN_BINOP_GETITEM:
                        res = PyObject_GetItem(
                            PyStackRef_AsPyObjectBorrow(win[0]), PyStackRef_AsPyObjectBorrow(win[1]));
                        close_frame_slots(win, static_cast<Py_ssize_t>(window));
                        frame->stackpointer = win;
                        break;

                    case RERUN_COMPARE_OP: {
                        PyObject *cmp_res = PyObject_RichCompare(
                            PyStackRef_AsPyObjectBorrow(win[0]),
                            PyStackRef_AsPyObjectBorrow(win[1]),
                            static_cast<int>(oparg >> 5)
                        );
                        close_frame_slots(win, static_cast<Py_ssize_t>(window));
                        frame->stackpointer = win;
                        if ((oparg & 16U) && cmp_res != nullptr) {
                            int truth = PyObject_IsTrue(cmp_res);
                            Py_DECREF(cmp_res);
                            if (truth < 0) {
                                res = nullptr;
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
                        close_frame_slots(win, static_cast<Py_ssize_t>(window));
                        frame->stackpointer = win;
                        if (present < 0) {
                            res = nullptr;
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
                            static_cast<uintptr_t>(eval_val(v_e0)),
                            tstate,
                            frame,
                            win,
                            reinterpret_cast<PyObject *>(static_cast<uintptr_t>(eval_val(v_e1))),
                            reinterpret_cast<void *>(static_cast<uintptr_t>(eval_val(v_e2)))
                        );
                        break;
                    }

                    case RERUN_LOAD_ATTR_GENERIC: {
                        PyObject *owner = PyStackRef_AsPyObjectBorrow(
                            _PyStackRef{static_cast<uintptr_t>(eval_val(v_e1))});
                        res = call_rerun_attr_generic(
                            static_cast<uintptr_t>(eval_val(v_e0)),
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

                temps[dst] = reinterpret_cast<uintptr_t>(res);
                break;
            }

            case OP_PUSH_CALLEE_FRAME: {
                uint16_t dst = rd_u16(pc);
                uint16_t v_prev = rd_u16(pc);
                uint16_t v_func = rd_u16(pc);
                uint16_t v_shape = rd_u16(pc);
                uint16_t n_vals = rd_u16(pc);
                _PyStackRef *vbuf = get_sr_buf(n_vals);
                for (uint16_t i = 0; i < n_vals; i++) {
                    vbuf[i] = _PyStackRef{static_cast<uintptr_t>(eval_val(rd_u16(pc)))};
                }
                _PyInterpreterFrame *pushed = hir_push_callee(
                    tstate,
                    reinterpret_cast<_PyInterpreterFrame *>(static_cast<uintptr_t>(eval_val(v_prev))),
                    reinterpret_cast<PyObject *>(static_cast<uintptr_t>(eval_val(v_func))),
                    vbuf,
                    eval_val(v_shape)
                );
                temps[dst] = reinterpret_cast<uintptr_t>(pushed);
                break;
            }

            case OP_FINISH_PUSHED: {
                uint16_t dst = rd_u16(pc);
                uint16_t v_ck = rd_u16(pc);
                uint16_t v_res = rd_u16(pc);
                uint16_t pops = rd_u16(pc);
                uint8_t flags = rd_u8(pc);
                uint8_t n_levels = rd_u8(pc);

                auto *ck_frame = reinterpret_cast<_PyInterpreterFrame *>(static_cast<uintptr_t>(eval_val(v_ck)));
                hir_own_pushed(frame, ck_frame);

                bool has_ctors = (flags & 2U) != 0;
                size_t stride = has_ctors ? 2U : 1U;
                int64_t offs_small[32];
                std::vector<int64_t> offs_heap;
                int64_t *next_offs = offs_small;
                if (static_cast<size_t>(n_levels) * stride > 32U) {
                    offs_heap.resize(static_cast<size_t>(n_levels) * stride, 0);
                    next_offs = offs_heap.data();
                }

                // Read per-level next_offsets + optional ctor_insts BEFORE running drops (so bytecode stream
                // pointer advances cleanly, while still evaluating ctor_insts before drops could touch them).
                for (uint8_t lv = 0; lv < n_levels; lv++) {
                    uint16_t v_off = rd_u16(pc);
                    uint16_t v_ci = rd_u16(pc);
                    next_offs[static_cast<size_t>(lv) * stride] = static_cast<int64_t>(eval_val(v_off));
                    if (has_ctors) {
                        if (v_ci == VREF_NONE) {
                            next_offs[static_cast<size_t>(lv) * stride + 1U] = 0;
                        }
                        else {
                            PyObject *ci = sr_as_obj_steal_safe(_PyStackRef{static_cast<uintptr_t>(eval_val(v_ci))});
                            next_offs[static_cast<size_t>(lv) * stride + 1U] = reinterpret_cast<intptr_t>(ci);
                        }
                    }
                }

                uint16_t n_drops = rd_u16(pc);
                for (uint16_t i = 0; i < n_drops; i++) {
                    _PyStackRef sr{static_cast<uintptr_t>(eval_val(rd_u16(pc)))};
                    PyStackRef_XCLOSE(sr);
                }

                PyObject *finished = hir_finish_pushed(
                    tstate,
                    frame,
                    ck_frame,
                    reinterpret_cast<PyObject *>(static_cast<uintptr_t>(eval_val(v_res))),
                    static_cast<int>(pops),
                    next_offs,
                    static_cast<int>(flags)
                );
                temps[dst] = reinterpret_cast<uintptr_t>(finished);
                break;
            }

            case OP_LEAVE_CALLEE: {
                uint16_t dst = rd_u16(pc);
                uint16_t v_ck = rd_u16(pc);
                uint16_t v_brk = rd_u16(pc);
                uint8_t flags = rd_u8(pc);
                int rc = hir_leave_callee(
                    tstate,
                    frame,
                    reinterpret_cast<_PyInterpreterFrame *>(static_cast<uintptr_t>(eval_val(v_ck))),
                    static_cast<uintptr_t>(eval_val(v_brk)),
                    static_cast<int>(flags)
                );
                temps[dst] = static_cast<uint64_t>(rc);
                break;
            }

            case OP_FL_PUSH_DEOPT: {
                uint16_t v_func = rd_u16(pc);
                uint16_t v_shape = rd_u16(pc);
                uint16_t v_next_off = rd_u16(pc);
                uint16_t v_pdrop = rd_u16(pc);
                uint16_t n_vals = rd_u16(pc);
                _PyStackRef *vbuf = get_sr_buf(n_vals);
                for (uint16_t i = 0; i < n_vals; i++) {
                    vbuf[i] = _PyStackRef{static_cast<uintptr_t>(eval_val(rd_u16(pc)))};
                }
                hir_frameless_push_deopt(
                    tstate,
                    reinterpret_cast<PyObject *>(static_cast<uintptr_t>(eval_val(v_func))),
                    vbuf,
                    eval_val(v_shape),
                    static_cast<int64_t>(eval_val(v_next_off)),
                    _PyStackRef{static_cast<uintptr_t>(eval_val(v_pdrop))}
                );
                break;
            }

            default:
                Py_FatalError("paal: unknown deopt VM opcode");
        }
    }

    Py_FatalError("paal: deopt VM fell off end of bytecode without OP_RETURN");
}
RT_HELPER("hir_deopt_vm", hir_deopt_vm);


}  // namespace rt
