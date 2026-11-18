paal's tests on EMULATED aarch64 Linux (qemu user mode) in an x86-64 container. DEVELOPING.md, section 7, says how
and why; the scripts say the rest in their headers.

    x/a64/setup.sh                    once per container: sysroot, cross-built CPython 3.14.10t, test dependencies
                                      (2-3 minutes; everything goes to $A64, /tmp/paal-a64 unless set)
    x/a64/build_rt.sh <tree>          paal's extension for aarch64, in a worktree or copy of the repository
    x/a64/run.sh <tree> <pytest args> pytest under qemu, the tests' clocks slowed 30x (plugins/a64_patience.py)
    x/a64/run.sh --unfinished <log>   which tests are running, and since when

Needs on the host: qemu-aarch64, clang + lld + llvm-ar, dpkg-deb, curl, and a host build of the pinned CPython
(A64_BUILD_PYTHON in env.sh).
