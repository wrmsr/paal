#!/bin/bash
# build_rt.sh <tree>
#
# Builds paal's C extension (paal/_rt.cpython-314t-aarch64-linux-gnu.so) in <tree> - a COPY or worktree of the repo,
# never the repository itself - with the repo's own `setup.py build_ext --inplace`, run by the emulated aarch64 python.
# The emulated python's sysconfig already names the cross compiler (clang --target=aarch64-linux-gnu --sysroot=...,
# linking with lld), and the compiler processes it starts are ordinary host processes.
set -euo pipefail
. "$(dirname -- "$0")/env.sh"

TREE=${1:?usage: build_rt.sh <paal tree>}
TREE=$(cd -- "$TREE" && pwd)
case "$TREE" in
    "$A64_REPO") echo "refusing to build inside $A64_REPO: use a copy or a worktree" >&2; exit 2 ;;
esac

cd "$TREE"
# (-j: the extension is a handful of .cc files; --build-temp/--build-lib default to <tree>/build)
PYTHONPATH="$A64_SITE" "$A64_PYTHON" setup.py -q build_ext --inplace -j "${A64_JOBS}"
ls -la "$TREE"/paal/_rt.*.so
PYTHONPATH="$TREE:$A64_SITE" "$A64_PYTHON" -c "
import platform, sysconfig
import paal
from paal import _rt
print('ok:', platform.machine(), sysconfig.get_config_var('Py_GIL_DISABLED'), _rt.__file__)
"
