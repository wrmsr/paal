#!/bin/bash
# run.sh <tree> <pytest arguments...>
#
# Runs pytest under qemu-aarch64 in <tree>: a copy/worktree of the repo whose _rt was built by build_rt.sh.
#
#   run.sh /tmp/paal-a64/tree paal/hir/tests -q -n 8
#
# Adds `-p no:cacheprovider -p a64_patience` (the tests' deadlines stretched 30x; A64_PATIENCE=<n> changes that,
# A64_PATIENCE=1 turns it off). `run.sh <tree> --python <args...>` runs the emulated interpreter itself instead of
# pytest, with the same environment (e.g. `--python -c "import paal"`).
#
# SIGINT: a shell's background jobs start with SIGINT ignored, and Python then installs no KeyboardInterrupt
# handler - which fails the tests that interrupt a subprocess. When that is the case this re-executes itself under
# `setsid timeout` (GNU timeout resets the disposition for its child), so the script can be launched with `&`.
set -euo pipefail
. "$(dirname -- "$0")/env.sh"

if [ "${1-}" = "--unfinished" ]; then
    # run.sh --unfinished <progress log>: started and not finished, with how long ago each started
    exec awk -v now="$(date +%s)" '
        $3 == "start" { at[$4] = $1; who[$4] = $2 }
        $3 == "finish" { delete at[$4] }
        END { for (t in at) printf "%6ds %s %s\n", now - at[t], who[t], t }' "${2:?usage: run.sh --unfinished <progress log>}"
fi

TREE=${1:?usage: run.sh <paal tree> <pytest arguments...>}
shift
TREE=$(cd -- "$TREE" && pwd)

if ! ls "$TREE"/paal/_rt.cpython-314t-aarch64-linux-gnu.so >/dev/null 2>&1; then
    echo "run.sh: $TREE has no aarch64 _rt: run $A64_SCRIPTS/build_rt.sh $TREE first" >&2
    exit 2
fi

export PYTHONPATH="$TREE:$A64_SITE:$A64_PLUGINS"
unset PYTHONHOME || true

cd "$TREE"

if [ "${1-}" = "--python" ]; then
    shift
    exec "$A64_PYTHON" "$@"
fi

# every test's start and finish, as it happens (the plugin writes it): `run.sh --unfinished <file>` lists the tests
# that started and have not finished - the ones running now, or the one a dead worker was in
mkdir -p "$A64/progress"
export A64_PROGRESS=${A64_PROGRESS:-$A64/progress/$(date +%Y%m%d-%H%M%S)-$$.log}
echo "run.sh: progress log $A64_PROGRESS" >&2

exec timeout --foreground "${A64_TIMEOUT:-4h}" "$A64_PYTHON" -m pytest -p no:cacheprovider -p a64_patience "$@"
