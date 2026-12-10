# syntax=docker/dockerfile:1
##
# Build-only image producing portable (manylinux) linux wheels.
#
# Package-name agnostic: builds whatever project is at the context root, selects wheels by filename tags, and derives
# import names from each dist's own metadata.
#
# paal targets exactly one CPython - the free-threaded build of the release pinned by PAAL_PY_VERSION in
# paal/_rt/python.hh (which refuses to build against anything else) - so this builds exactly one wheel per arch,
# cp315-cp315t, and every interpreter involved is that exact release:
#   - the manylinux bases are pinned by tag + digest to a build whose /opt/python/cp315-cp315t is PYTHON_VERSION (pypa
#     publishes per-arch image repos - no multiarch manifests - so the base is selected via TARGETARCH);
#   - the smoke test installs the same release, free-threaded, with a pinned uv (no official python image is
#     free-threaded).
# Bumping the pin: set PYTHON_VERSION, then move the manylinux tags/digests and uv to releases that ship it (uv's release
# notes say "Add CPython X.Y.Z"). paal/tests/test_pin.py checks PYTHON_VERSION against the pin.

ARG PYTHON_VERSION=3.15.3

ARG TEST_IMAGE=debian:trixie-slim@sha256:a72b4433de1cf7d6bae0c4cee74d0547f58601a643b3375f070c51600d63b6b2

FROM quay.io/pypa/manylinux_2_28_x86_64:2026.12.09-1@sha256:0f9ea13290d1f6b5c77cffbade29e127b0b1905a240afa4d79a18f5276c1a08d AS base-amd64
FROM quay.io/pypa/manylinux_2_28_aarch64:2026.12.09-1@sha256:dfe4867a17a887bb249f5a293a001e063c4a2a28b063b1a3a6d72f479cada460 AS base-arm64

FROM ghcr.io/astral-sh/uv:0.13.7@sha256:96f40d3904aad8d0bd010539001d36c8e2188b981e1334471a90c4a1d93bb490 AS uv


##

FROM base-${TARGETARCH} AS build

ARG TARGETARCH
ARG PYTHON_VERSION

# The one interpreter to wheel for, as its /opt/python/ dirname: the free-threaded build.
ARG PY=cp315-cp315t

WORKDIR /src
COPY . .

# Fail fast, and legibly, if the base image's interpreter isn't the pinned release (_rt's build would refuse anyway, but
# with a compiler error).
RUN "/opt/python/${PY}/bin/python" -c "import sys, sysconfig; \
v = '.'.join(map(str, sys.version_info[:3])); \
assert v == '${PYTHON_VERSION}' and sysconfig.get_config_var('Py_GIL_DISABLED'), \
f'base image /opt/python/${PY} is {sys.version!r}, not free-threaded ${PYTHON_VERSION}'"

# `python -m build` targets whichever interpreter invokes it. The pip cache lives in a buildkit cache mount so repeat
# builds don't refetch build/setuptools/wheel.
RUN --mount=type=cache,target=/root/.cache/pip,id=pip-linux-${TARGETARCH} \
    set -eux; \
    pybin="/opt/python/${PY}/bin"; \
    "${pybin}/python" -m pip install build; \
    "${pybin}/python" -m build --wheel --outdir /tmp/wheels .

# Audit + retag linux_* -> manylinux_2_28_*, vendoring any external shared libs. This *fails the build* if a .so leaks
# symbol versions newer than the manylinux_2_28 policy allows.
RUN set -eux; \
    for whl in /tmp/wheels/*.whl; do \
        auditwheel repair "${whl}" --wheel-dir /out; \
    done; \
    ls -l /out

# Package-name-agnostic import check: reads each installed dist's top_level.txt and imports every module it declares,
# then asserts this is a free-threaded build and the imports did not silently re-enable the GIL (i.e. the exts actually
# declare Py_mod_gil).
COPY <<'CHECKEOF' /check.py
import importlib
import importlib.metadata as md
import sys
import sysconfig

expected_version = sys.argv[1]
expected_tuple = tuple(map(int, expected_version.split(".")))

if (
    sys.implementation.name != "cpython"
    or sys.version_info[:3] != expected_tuple
    or sys.version_info.releaselevel != "final"
    or not sysconfig.get_config_var("Py_GIL_DISABLED")
):
    raise RuntimeError(
        f"expected free-threaded CPython {expected_version}; "
        f"got {sys.version!r}"
    )

for dist in sys.argv[2:]:
    d = md.distribution(dist)
    mods = []
    for f in (d.files or []):
        # skip auditwheel's vendored-lib dirs and metadata - not importable
        if f.parts[0].endswith(('.libs', '.dist-info')):
            continue
        if f.name.endswith('.so'):
            mods.append('.'.join((*f.parts[:-1], f.name.split('.', 1)[0])))
    if not mods:
        mods = (d.read_text('top_level.txt') or dist.replace('-', '_')).split()
    for name in sorted(mods):
        mod = importlib.import_module(name)
        print('imported', mod.__name__, 'from', getattr(mod, '__file__', '?'))

assert sysconfig.get_config_var('Py_GIL_DISABLED') and not sys._is_gil_enabled()
CHECKEOF

# Check the repaired wheel with its own interpreter, installed by *path* so no dist name is needed; dist names for the
# import check are recovered from the filenames. `--no-deps` keeps it hermetic - drop it if a package has hard runtime
# deps needed at import time.
#
# NB: must run *outside* /src - the cwd/script dir lands on sys.path, so the copied source tree would shadow the
# installed packages.
RUN set -eux; \
    cd /tmp; \
    pybin="/opt/python/${PY}/bin"; \
    "${pybin}/python" -m pip install --no-deps /out/*-"${PY}"-*.whl; \
    dists="$(for w in /out/*-"${PY}"-*.whl; do basename "${w}" | cut -d- -f1; done | sort -u)"; \
    "${pybin}/python" /check.py "${PYTHON_VERSION}" ${dists}


##

# Smoke test on a different distro + glibc than the build env (debian vs alma8) to back up the portability claim. The
# interpreter is python-build-standalone's free-threaded build of the pinned release, installed by the pinned uv.
FROM ${TEST_IMAGE} AS test

ARG PYTHON_VERSION
ARG PY=cp315-cp315t

COPY --from=uv /uv /usr/local/bin/uv
COPY --from=build /check.py /check.py
COPY --from=build /out /wheels

ENV UV_PYTHON_INSTALL_DIR=/opt/python-ft

RUN set -eux; \
    cd /tmp; \
    uv python install --no-bin "${PYTHON_VERSION}t"; \
    uv venv --python "${PYTHON_VERSION}t" /venv; \
    uv pip install --python /venv/bin/python --no-deps /wheels/*-"${PY}"-*.whl; \
    dists="$(for w in /wheels/*-"${PY}"-*.whl; do basename "${w}" | cut -d- -f1; done | sort -u)"; \
    /venv/bin/python /check.py "${PYTHON_VERSION}" ${dists}; \
    echo 'smoke test ok'


##

# Final stage contains only the wheels; routing them through `test` forces the smoke test to run whenever `dist` is
# targeted.
FROM scratch AS dist

COPY --from=test /wheels /
