# Development Log

## 2026-05-29

- Milestone 0 is the first implemented target: build and import `paal._rt`, with `get_build_info()` exposed through the
  public internal runtime package.
- The active local interpreter is CPython 3.14.5 free-threading on Linux arm64. `Py_GIL_DISABLED` is enabled.
- Packaging is intentionally plain setuptools plus `setup.py`; install/build does not use CMake.
- On macOS, the extension link needs `-bundle -undefined dynamic_lookup` so Python symbols resolve from the embedding
  interpreter at import time. This is wired into both `setup.py` and the CLion-only CMake target.
- `CMakeLists.txt` exists only for CLion project support. It should not become the packaging source of truth.
- CMake is configured around `PAAL_PYTHON_EXECUTABLE`. If unset, it defaults to `.venv/bin/python` when present, then
  falls back to searching for `python3.14t`, `python3.14`, and `python3`. The selected interpreter reports its own
  `sysconfig` include paths and extension suffix, avoiding assumptions about the system `python3`.
