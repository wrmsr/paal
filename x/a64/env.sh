# Sourced by the other scripts in this directory: where everything lives.
# (POSIX sh; no side effects beyond setting variables.)

A64_SCRIPTS=$(cd -- "$(dirname -- "${BASH_SOURCE:-$0}")" && pwd)   # this directory: the scripts and the plugin
A64_REPO=${A64_REPO:-$(cd -- "$A64_SCRIPTS/../.." && pwd)}          # the repository (ref/cpython is read from it)

# Everything that is built or downloaded goes here - outside the repository. About 1.5 GB.
A64=${A64:-${TMPDIR:-/tmp}/paal-a64}

A64_SYSROOT=$A64/sysroot            # Ubuntu noble arm64 .debs, unpacked
A64_DEBS=$A64/debs                  # the .debs themselves
A64_CPYTHON_SRC=$A64/cpython-src    # a copy of the repository's ref/cpython
A64_CPYTHON_BUILD=$A64/cpython-build
A64_PREFIX=$A64/py                  # the aarch64 CPython's install prefix
A64_SITE=$A64/site                  # pip install --target: pytest, xdist, omcore, setuptools...
A64_PLUGINS=$A64_SCRIPTS/plugins    # a64_patience.py
A64_PYTHON=$A64_PREFIX/bin/python3.14t          # the shell script that re-enters qemu (sys.executable)
A64_PYTHON_ELF=$A64_PREFIX/bin/python3.14t.elf  # the real aarch64 ELF

# the host (x86-64) 3.14.10t that cross-builds: any build of the pinned version
A64_BUILD_PYTHON=${A64_BUILD_PYTHON:-/om/.pyenv/versions/3.14.10t-pgo-lto/bin/python3.14t}

A64_TARGET=aarch64-linux-gnu
A64_CC="clang --target=$A64_TARGET --sysroot=$A64_SYSROOT"
A64_CXX="clang++ --target=$A64_TARGET --sysroot=$A64_SYSROOT"

A64_JOBS=${A64_JOBS:-12}
