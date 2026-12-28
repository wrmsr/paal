# syntax=docker/dockerfile:1
##
# Build-only image producing portable manylinux Linux wheels.
#
# Package-name agnostic: builds the project at the context root, selects wheels
# by filename tags, and derives import names from installed distribution metadata.
#
# paal requires exactly the free-threaded CPython release pinned below.
# Both the build interpreter and smoke-test interpreter are checked before
# importing any project extensions.
#
# The manylinux images pin the build interpreter and toolchain.
# The uv executable is pinned independently, while its Python download catalog
# is fetched from upstream main whenever the installation RUN executes.
#
# Bumping the Python pin:
#   - update PYTHON_VERSION;
#   - update both manylinux image tags/digests to images containing that release;
#   - ensure the live uv catalog includes that release's free-threaded builds.
#
# Changing the Python minor version also requires updating PY's ABI tags.

ARG PYTHON_VERSION=3.15.3

ARG TEST_IMAGE=debian:trixie-slim@sha256:a72b4433de1cf7d6bae0c4cee74d0547f58601a643b3375f070c51600d63b6b2

FROM quay.io/pypa/manylinux_2_28_x86_64:2026.12.09-1@sha256:0f9ea13290d1f6b5c77cffbade29e127b0b1905a240afa4d79a18f5276c1a08d AS base-amd64
FROM quay.io/pypa/manylinux_2_28_aarch64:2026.12.09-1@sha256:dfe4867a17a887bb249f5a293a001e063c4a2a28b063b1a3a6d72f479cada460 AS base-arm64

FROM ghcr.io/astral-sh/uv:0.13.7@sha256:96f40d3904aad8d0bd010539001d36c8e2188b981e1334471a90c4a1d93bb490 AS uv


##

FROM base-${TARGETARCH} AS build

ARG TARGETARCH
ARG PYTHON_VERSION
ARG PAAL_REVISION=""
ARG BUNDLE_VAULT=0

# The one interpreter to wheel for, as its /opt/python/ dirname.
ARG PY=cp315-cp315t

# Shared interpreter and import checker.
#
# Usage:
#   python /check.py EXPECTED_VERSION [DIST ...]
#
# With no distributions, this only validates the interpreter.
# With distributions, it additionally imports their extension modules and
# verifies that those imports did not enable the GIL.
COPY <<'CHECKEOF' /check.py
import importlib
import importlib.metadata as md
import sys
import sysconfig

expected_version = sys.argv[1]
expected_tuple = tuple(map(int, expected_version.split('.')))

if (
    sys.implementation.name != 'cpython' or
    sys.version_info[:3] != expected_tuple or
    sys.version_info.releaselevel != 'final' or
    not sysconfig.get_config_var('Py_GIL_DISABLED')
):
    raise RuntimeError(f'expected free-threaded CPython {expected_version}; got {sys.version!r}')

if sys._is_gil_enabled():
    raise RuntimeError('the GIL is enabled before import checks')

for dist in sys.argv[2:]:
    d = md.distribution(dist)
    mods = []
    for f in (d.files or []):
        # Skip auditwheel's vendored-lib dirs and distribution metadata.
        if f.parts[0].endswith(('.libs', '.dist-info')):
            continue
        if f.name.endswith('.so'):
            mods.append('.'.join((*f.parts[:-1], f.name.split('.', 1)[0])))

    if not mods:
        mods = (d.read_text('top_level.txt') or dist.replace('-', '_')).split()

    for name in sorted(mods):
        mod = importlib.import_module(name)
        print(
            'imported',
            mod.__name__,
            'from',
            getattr(mod, '__file__', '?'),
        )

if sys._is_gil_enabled():
    raise RuntimeError('imports enabled the GIL')
CHECKEOF

# Fail before compiling if the pinned manylinux image contains the wrong Python.
RUN "/opt/python/${PY}/bin/python" /check.py "${PYTHON_VERSION}"

WORKDIR /src
COPY . .

# `python -m build` targets whichever interpreter invokes it.
# Keep pip's download cache across builds.
RUN --mount=type=cache,target=/root/.cache/pip,id=pip-linux-${TARGETARCH} \
    set -eux; \
    \
    pybin="/opt/python/${PY}/bin"; \
    "${pybin}/python" -m pip install build; \
    "${pybin}/python" -m build --wheel --outdir /tmp/wheels .

# Audit and repair the wheels using the manylinux image's platform policy, stamp `__revision__` if provided,
# and optionally build + inject portable baseline hot-set vault packs directly into the repaired wheel.
RUN set -eux; \
    for whl in /tmp/wheels/*.whl; do \
        auditwheel repair "${whl}" --wheel-dir /out; \
    done; \
    if [ -n "${PAAL_REVISION}" ]; then \
        "/opt/python/${PY}/bin/python" -m paal.tools.stampdist -d /out "paal.__about__:__revision__=${PAAL_REVISION}"; \
    fi; \
    ls -l /out

# Install and check the repaired wheels with the build interpreter (and inject bundled vault pack when enabled).
#
# Run outside /src so the source tree cannot shadow installed packages.
# --no-deps assumes no additional runtime dependencies are needed for imports.
RUN set -eux; \
    cd /tmp; \
    \
    pybin="/opt/python/${PY}/bin"; \
    "${pybin}/python" -m pip install --no-deps /out/*-"${PY}"-*.whl; \
    \
    dists="$(for w in /out/*-"${PY}"-*.whl; do basename "${w}" | cut -d- -f1; done | sort -u)"; \
    "${pybin}/python" /check.py "${PYTHON_VERSION}" ${dists}; \
    if [ "${BUNDLE_VAULT}" = "1" ]; then \
        for whl in /out/*-"${PY}"-*.whl; do \
            "${pybin}/python" -m paal.hir.vault bundle --into-wheel "${whl}"; \
        done; \
        ls -l /out; \
    fi


##

# Smoke test on a different distro and glibc than the build environment.
#
# uv installs Python Build Standalone's free-threaded build of exactly
# PYTHON_VERSION, using the current upstream download catalog.
FROM ${TEST_IMAGE} AS test

ARG PYTHON_VERSION
ARG PY=cp315-cp315t
ARG BUNDLE_VAULT=0

COPY --from=uv /uv /usr/local/bin/uv
COPY --from=build /check.py /check.py
COPY --from=build /out /wheels

ENV UV_PYTHON_INSTALL_DIR=/opt/python-ft
ENV UV_PYTHON_DOWNLOADS_JSON_URL=https://raw.githubusercontent.com/astral-sh/uv/main/crates/uv-python-managed/download-metadata.json

RUN \
    set -eux; \
    \
    cd /tmp; \
    \
    uv python install --no-bin "${PYTHON_VERSION}t"; \
    uv venv --python "${PYTHON_VERSION}t" /venv; \
    /venv/bin/python /check.py "${PYTHON_VERSION}"; \
    \
    uv pip install --python /venv/bin/python --no-deps /wheels/*-"${PY}"-*.whl; \
    dists="$(for w in /wheels/*-"${PY}"-*.whl; do basename "${w}" | cut -d- -f1; done | sort -u)"; \
    /venv/bin/python /check.py "${PYTHON_VERSION}" ${dists}; \
    if [ "${BUNDLE_VAULT}" = "1" ]; then \
        /venv/bin/python -c "import paal, paal.runtime as rt; paal.install(self_accel=True, vault=paal.VaultConfig(preload_self=True, read_only=True)); eng = rt._RUNTIME._engine; lp = eng.last_preload; lfr = dict(eng.stats.load_failure_reasons); print('bundled preload:', lp, 'load_failure_reasons:', lfr); assert lp['loaded'] > 0 and lp['skipped'] == 0 and lp['stubs_from_cache'] == 1 and not lfr, (lp, lfr); paal.shutdown()"; \
    fi; \
    \
    echo 'smoke test ok'


##

# Export only the wheels. Routing through `test` forces the smoke test to
# complete whenever `dist` is targeted.
FROM scratch AS dist

COPY --from=test /wheels /
