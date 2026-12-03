#pragma once

#include <utility>

#include "python.hh"

#include "internal/pycore_lock.h"  // PyMutex_LockFlags, _Py_LOCK_DONT_DETACH

#pragma GCC visibility push(hidden)

namespace paal {


// Move-only owning smart handle for a CPython `PyObject *` reference (C++20 RAII).
// Intended for setup, introspection, and cold C-API code paths; hot JIT entry/call paths may still manipulate raw
// `_PyStackRef` / `PyObject *` directly where tight instruction scheduling matters.
class PyRef {
public:
    PyRef() noexcept = default;
    explicit PyRef(PyObject *owned) noexcept : ptr_(owned) {}

    ~PyRef()
    {
        Py_XDECREF(ptr_);
    }

    PyRef(const PyRef &) = delete;
    PyRef &operator=(const PyRef &) = delete;

    PyRef(PyRef &&other) noexcept : ptr_(std::exchange(other.ptr_, nullptr)) {}

    PyRef &operator=(PyRef &&other) noexcept
    {
        if (this != &other) {
            Py_XDECREF(ptr_);
            ptr_ = std::exchange(other.ptr_, nullptr);
        }
        return *this;
    }

    [[nodiscard]] static PyRef steal(PyObject *owned) noexcept
    {
        return PyRef(owned);
    }

    [[nodiscard]] static PyRef borrow(PyObject *borrowed) noexcept
    {
        return PyRef(Py_XNewRef(borrowed));
    }

    [[nodiscard]] PyObject *get() const noexcept { return ptr_; }
    [[nodiscard]] explicit operator bool() const noexcept { return ptr_ != nullptr; }

    [[nodiscard]] PyObject *release() noexcept
    {
        return std::exchange(ptr_, nullptr);
    }

    void reset(PyObject *owned = nullptr) noexcept
    {
        Py_XDECREF(ptr_);
        ptr_ = owned;
    }

private:
    PyObject *ptr_ = nullptr;
};


// Scoped guard around CPython's `PyMutex` (detaching on contention).
class PyMutexGuard {
public:
    explicit PyMutexGuard(PyMutex *m) noexcept : m_(m)
    {
        PyMutex_Lock(m_);
    }

    ~PyMutexGuard()
    {
        PyMutex_Unlock(m_);
    }

    PyMutexGuard(const PyMutexGuard &) = delete;
    PyMutexGuard &operator=(const PyMutexGuard &) = delete;
    PyMutexGuard(PyMutexGuard &&) = delete;
    PyMutexGuard &operator=(PyMutexGuard &&) = delete;

private:
    PyMutex *m_;
};


// Scoped guard around `PyMutex` taken without detaching the thread state (safe mid-instruction / non-safepoint).
class PyMutexNoDetachGuard {
public:
    explicit PyMutexNoDetachGuard(PyMutex *m) noexcept : m_(m)
    {
        PyMutex_LockFlags(m_, _Py_LOCK_DONT_DETACH);
    }

    ~PyMutexNoDetachGuard()
    {
        PyMutex_Unlock(m_);
    }

    PyMutexNoDetachGuard(const PyMutexNoDetachGuard &) = delete;
    PyMutexNoDetachGuard &operator=(const PyMutexNoDetachGuard &) = delete;
    PyMutexNoDetachGuard(PyMutexNoDetachGuard &&) = delete;
    PyMutexNoDetachGuard &operator=(PyMutexNoDetachGuard &&) = delete;

private:
    PyMutex *m_;
};


// Scoped guard around a `PyThread_type_lock`.
class ThreadLockGuard {
public:
    explicit ThreadLockGuard(PyThread_type_lock lock) noexcept : lock_(lock)
    {
        PyThread_acquire_lock(lock_, WAIT_LOCK);
    }

    ~ThreadLockGuard()
    {
        PyThread_release_lock(lock_);
    }

    ThreadLockGuard(const ThreadLockGuard &) = delete;
    ThreadLockGuard &operator=(const ThreadLockGuard &) = delete;
    ThreadLockGuard(ThreadLockGuard &&) = delete;
    ThreadLockGuard &operator=(ThreadLockGuard &&) = delete;

private:
    PyThread_type_lock lock_;
};


}  // namespace paal

#pragma GCC visibility pop
