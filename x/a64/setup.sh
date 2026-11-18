#!/bin/bash
# Creates the whole emulated-aarch64 environment from nothing, in $A64 (env.sh; /tmp/paal-a64 unless set), in
# about 2-3 minutes: sysroot, cross-built CPython 3.14.10t, the pure-Python test dependencies. Reads the
# repository's ref/cpython; writes nothing into the repository.
set -euo pipefail
. "$(dirname -- "$0")/env.sh"

mkdir -p "$A64"
"$A64_SCRIPTS/mk_sysroot.sh"        # -> sysroot/, debs/USED.txt
"$A64_SCRIPTS/build_cpython.sh"     # -> cpython-src/, cpython-build/, py/ (py/bin/python3.14t is the qemu re-entry script)

# Pure-Python wheels only (--platform any --abi none), installed by the HOST pip, used by the emulated python.
# Versions are the repo's (requirements-dev.txt / requirements-frz.txt).
rm -rf "$A64_SITE"
"$A64_BUILD_PYTHON" -m pip install --disable-pip-version-check -q --target "$A64_SITE" \
    --only-binary=:all: --platform any --abi none --implementation py --python-version 3.14 \
    pytest==9.0.3 pytest-xdist==3.8.0 omcore==0.0.72 omdev==0.0.72 setuptools==84.2.1

echo "ready: $A64_PYTHON"
