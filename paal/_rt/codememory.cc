#include <sys/mman.h>

#include "codememory.hh"
#include "python.hh"


#ifndef MAP_ANONYMOUS
#define MAP_ANONYMOUS MAP_ANON
#endif


//


static long
paal_rt_page_size()
{
    long page_size = sysconf(_SC_PAGESIZE);
    if (page_size <= 0) {
        return 4096;
    }

    return page_size;
}


static int
paal_rt_flush_icache(void *addr, size_t size)
{
    if (size == 0) {
        return 0;
    }

    char *start = static_cast<char *>(addr);
    char *end = start + size;
    __builtin___clear_cache(start, end);
    return 0;
}


//


static PyObject *
paal_code_memory_new(PyTypeObject *type, PyObject *args, PyObject *kwargs)
{
    static char *kwlist[] = {
        const_cast<char *>("size"),
        nullptr,
    };
    unsigned long long requested_size = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "K:CodeMemory", kwlist, &requested_size)) {
        return nullptr;
    }
    if (requested_size == 0) {
        PyErr_SetString(PyExc_ValueError, "CodeMemory size must be positive");
        return nullptr;
    }

    long page_size = paal_rt_page_size();
    size_t size = static_cast<size_t>(requested_size);
    size_t map_size = (size + static_cast<size_t>(page_size) - 1) & ~(static_cast<size_t>(page_size) - 1);

    void *addr = mmap(
        nullptr,
        map_size,
        PROT_READ | PROT_WRITE,
        MAP_PRIVATE | MAP_ANONYMOUS,
        -1,
        0
    );
    if (addr == MAP_FAILED) {
        return PyErr_SetFromErrno(PyExc_OSError);
    }

    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(type->tp_alloc(type, 0));
    if (self == nullptr) {
        munmap(addr, map_size);
        return nullptr;
    }

    self->addr = addr;
    self->size = size;
    self->map_size = map_size;
    self->executable = 0;
    return reinterpret_cast<PyObject *>(self);
}


static void
paal_code_memory_dealloc(PyObject *obj)
{
    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(obj);
    if (self->addr != nullptr) {
        munmap(self->addr, self->map_size);
        self->addr = nullptr;
    }

    Py_TYPE(obj)->tp_free(obj);
}


static PyObject *
paal_code_memory_write(PyObject *obj, PyObject *args)
{
    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(obj);
    Py_ssize_t offset = 0;
    Py_buffer data;
    if (!PyArg_ParseTuple(args, "ny*:write", &offset, &data)) {
        return nullptr;
    }

    if (self->executable) {
        PyBuffer_Release(&data);
        PyErr_SetString(PyExc_RuntimeError, "cannot write to executable CodeMemory");
        return nullptr;
    }
    if (
        offset < 0 ||
        static_cast<size_t>(offset) > self->size ||
        static_cast<size_t>(data.len) > self->size - static_cast<size_t>(offset)
    ) {
        PyBuffer_Release(&data);
        PyErr_SetString(PyExc_ValueError, "write exceeds CodeMemory bounds");
        return nullptr;
    }

    memcpy(
        static_cast<char *>(self->addr) + offset,
        data.buf,
        static_cast<size_t>(data.len)
    );
    PyBuffer_Release(&data);
    Py_RETURN_NONE;
}


static PyObject *
paal_code_memory_make_executable(PyObject *obj, PyObject *Py_UNUSED(args))
{
    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(obj);
    if (!self->executable) {
        if (mprotect(self->addr, self->map_size, PROT_READ | PROT_EXEC) != 0) {
            return PyErr_SetFromErrno(PyExc_OSError);
        }
        if (paal_rt_flush_icache(self->addr, self->size) < 0) {
            return nullptr;
        }
        self->executable = 1;
    }

    Py_RETURN_NONE;
}


static PyObject *
paal_code_memory_get_addr(PyObject *obj, void *Py_UNUSED(closure))
{
    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(obj);
    return PyLong_FromUnsignedLongLong(
        static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(self->addr))
    );
}


static PyObject *
paal_code_memory_get_size(PyObject *obj, void *Py_UNUSED(closure))
{
    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(obj);
    return PyLong_FromSize_t(self->size);
}


static PyObject *
paal_code_memory_get_executable(PyObject *obj, void *Py_UNUSED(closure))
{
    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(obj);
    if (self->executable) {
        Py_RETURN_TRUE;
    }

    Py_RETURN_FALSE;
}


static PyMethodDef paal_code_memory_methods[] = {
    {
        "write",
        paal_code_memory_write,
        METH_VARARGS,
        PyDoc_STR("Write bytes into this code-memory allocation."),
    },
    {
        "make_executable",
        paal_code_memory_make_executable,
        METH_NOARGS,
        PyDoc_STR("Protect this code-memory allocation as executable."),
    },
    {nullptr, nullptr, 0, nullptr},
};


static PyGetSetDef paal_code_memory_getsets[] = {
    {
        const_cast<char *>("addr"),
        paal_code_memory_get_addr,
        nullptr,
        const_cast<char *>("Base address as an integer."),
        nullptr,
    },
    {
        const_cast<char *>("size"),
        paal_code_memory_get_size,
        nullptr,
        const_cast<char *>("Requested allocation size."),
        nullptr,
    },
    {
        const_cast<char *>("executable"),
        paal_code_memory_get_executable,
        nullptr,
        const_cast<char *>("Whether the allocation has been made executable."),
        nullptr,
    },
    {nullptr, nullptr, nullptr, nullptr, nullptr},
};


static PyType_Slot paal_code_memory_slots[] = {
    {
        .slot = Py_tp_new,
        .pfunc = reinterpret_cast<void *>(paal_code_memory_new),
    },
    {
        .slot = Py_tp_dealloc,
        .pfunc = reinterpret_cast<void *>(paal_code_memory_dealloc),
    },
    {
        .slot = Py_tp_methods,
        .pfunc = paal_code_memory_methods,
    },
    {
        .slot = Py_tp_getset,
        .pfunc = paal_code_memory_getsets,
    },
    {
        .slot = 0,
        .pfunc = nullptr,
    },
};


PyType_Spec paal_code_memory_spec = {
    .name = "paal._rt.CodeMemory",
    .basicsize = sizeof(PaalCodeMemory),
    .itemsize = 0,
    .flags = Py_TPFLAGS_DEFAULT,
    .slots = paal_code_memory_slots,
};
