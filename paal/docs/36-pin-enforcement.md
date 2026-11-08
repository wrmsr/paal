# 36 — enforcing the pin, and making the next bump fail loudly

Doc 35 moved the pin to 3.14.10 and left three follow-ups. All three are done, plus a test-isolation fix found along the
way. Together they turn the version policy (free-threaded only, one exact release) from a convention into something the
build, the loader, the generator and the tests all check.


## The pin has one source of truth, and is enforced

`paal/_rt/python.hh` - the only place `_rt` includes `<Python.h>` - now names the pin:

```c++
#define PAAL_PY_VERSION "3.14.10"
#define PAAL_PY_VERSION_HEX 0x030E0AF0
```

- **Build time:** an `#error` for the GIL build and a `static_assert` for any other release. Both fire before the
  internal headers are included, so a wrong interpreter gets one clear line rather than a pile of errors from
  `pycore_*.h`.
- **Load time:** the extension's filename tag (`cpython-314t`) is shared by every 3.14.x free-threaded release, whose
  internal layouts may differ, so a built `_rt` could be loaded by 3.14.11t. `paal_rt_exec` compares `Py_Version` with
  the pin and raises `ImportError` on a mismatch, before touching any internal struct.
- The `#ifdef Py_GIL_DISABLED` branches, now dead, are gone. `get_build_info()` reports `pinned_python_version` /
  `pinned_python_hexversion`.
- `pyproject.toml`: `requires-python = '==3.14.10'`.

`tests/test_pin.py` checks that everything else naming the version agrees with `python.hh`: the running interpreter,
`pyproject.toml`, the `ref/cpython` submodule's `patchlevel.h`, pyops' DSL copies (byte-identical to the submodule's),
the commit recorded in `pyops/__init__.py` (against the submodule's checked-out HEAD), and the wheel Dockerfile's
`PYTHON_VERSION`. The source-tree checks skip in an installed wheel, which ships the tests but not the tree. A bump now
starts by editing the two `python.hh` lines and letting the failures list the rest.

Negative controls run:

- `python.hh` against 3.14.10's GIL headers gives the `#error`, and against 3.15.2t's headers the `static_assert`. Both
  pyenv builds are on this machine.
- A copy of `_rt` whose load check expects a different release refuses to load: `ImportError: paal._rt is pinned to
  CPython 3.14.10 (free-threaded) but is being loaded by 3.14.10 free-threading build (...)`.
- A Dockerfile `PYTHON_VERSION` of 3.14.11 fails `test_pin`.


## Hand recipes are pinned to the DSL they transcribe

The gap doc 35 found: `_gen` validates a hand-authored recipe only against its uop's stack effect and properties, so a
changed body under an unchanged signature regenerates an identical table. 63 of the 87 compiled ops are hand recipes.

Each hand recipe now carries `dsl_fingerprint`, and `_gen` refuses to build when the DSL no longer matches it:

```
RecipeError: SET_ADD: its bytecodes.c definition changed since the hand recipe was last reviewed (recipe pins
'2054e8d35e9e', the DSL is now '5ad089f46dca'). Review the recipe against the new definition (e.g. `git diff
pyops/csrc/bytecodes.c`), then re-pin its dsl_fingerprint.
```

That is the actual output against the real 3.14.7 `bytecodes.c`, where the only instruction refused is `SET_ADD`: the
fingerprint catches exactly the change doc 35 found by reading the diff.

`opinfo/fingerprint.py` hashes the instruction's whole definition in order: each uop's name, annotations, stack
effect, cache entries and body tokens, plus the cache skips between uops. Comments and whitespace don't count (the lexer
drops comments and the tokens are joined canonically), and nor do the `_SPECIALIZE_*` uops, since recipes deliberately
ignore quickening and changes there would only be false alarms. Recognizer-derived recipes need no pin: they're
re-derived from the body on every run, so a body change either shows up in the generated table or fails recognition.

All 63 pins were taken from the 3.14.10 DSL. That counts as reviewed: since 3.14.5 the DSL changed only for `SET_ADD`,
which doc 35 reviewed, so every recipe was written against exactly this text. `opinfo/tests/test_fingerprint.py` edits
a copy of `bytecodes.c` and checks the outcomes: a body change under a hand recipe fails `_gen` naming only that op; a
comment-and-reflow edit and a change inside a `_SPECIALIZE_` uop don't; an unpinned recipe is refused.

What this doesn't cover: the opto tier's hand-written fast paths mirror CPython's C functions (`_PyLong_Add`, the
float ops, the managed-dict layout) rather than DSL bodies. No DSL text exists to pin, so a change there stays a
manual review item at each bump. Doc 35's header check covers their layout side.


## The wheel Dockerfile: free-threaded 3.14.10 only

`docker/wheel/Dockerfile` builds exactly one wheel per arch, `cp314-cp314t`. Every interpreter involved is pinned:

- **Build stage:** manylinux_2_28 pinned by tag and digest (`2026.11.07-1`), after confirming the image ships
  3.14.10t rather than assuming it. pypa bumped manylinux to 3.14.10 on 2026-10-26 and hasn't moved since. Listing
  the interpreter layer of the pinned image, for both x86_64 and aarch64, shows `/opt/python/cp314-cp314t ->
  /opt/_internal/cpython-3.14.10-nogil`. The stage also asserts the interpreter is free-threaded `PYTHON_VERSION`
  before building, so a wrong base image fails with one readable line.
- **Smoke test:** official `python` images have no free-threaded variant, so the old `python:3.14-slim` stage could
  only ever test the GIL wheel. It is now digest-pinned `debian:trixie-slim` (still a different distro and glibc from
  the AlmaLinux-based build), with digest-pinned uv 0.13.7 installing python-build-standalone's free-threaded 3.14.10.
  uv added 3.14.10 in 0.13.6 and uses its own bundled CA roots, so the slim image needs no `ca-certificates`.
- `check.py` now also asserts that the build is free-threaded and the GIL stayed off.

**Not run under docker:** this sandbox has the docker CLI but no daemon, and no capabilities to run one. Each stage's
commands were run locally with the same interpreters and the same uv. The base-image assertion passes for 3.14.10t
and fails readably for 3.15.2t and the GIL build. `python -m build --wheel` on a clean copy of the tracked sources gives
`paal-0.0.0-cp314-cp314t-linux_x86_64.whl`. uv 0.13.7 then installs `cpython-3.14.10+freethreaded`, the wheel installs
into it, `check.py` passes, and a function JIT-compiles and runs natively. That is a wheel built with one 3.14.10t
(pyenv, GCC) running under another (python-build-standalone, Clang). Still untested: `auditwheel repair` inside the
manylinux image, and the full multi-stage build.


## Found along the way: test_import only passed in the full suite

Run on its own, `tests/test_import.py` failed two tests on the committed tree. They used `threshold=1`, so in a cold
process every one-shot function that runs right after `install()` (threading internals) is queued ahead of the test's
function. Those take about 6 seconds through pyqbe, past the tests' 2-second wait. In the full suite, earlier tests had
already compiled them. The tests now use `threshold=2`, which the test function meets at once, so it heads the queue,
and wait via `testing.wait_compiled`. They pass alone, in 0.26 seconds rather than 6.


`make check` clean; full tree (`pytest paal`): 2249 passed, 130 skipped, 8 xfailed.
