#!/bin/sh
# arm64 differential test. Needs: pip install ziglang unicorn pyelftools
# (zig cc cross-assembles and links, Unicorn emulates the CPU)
# usage: [QBE=path/to/qbe] [QFLAGS=-r MODE=fast] ./run_a64.sh
set -e
QBE=${QBE:-../qbe}
sed 's/function \(.*\)\$\([a-z0-9]*\)(/function \1$\2_ref(/' t2.ssa > t2_ref.ssa
$QBE -t arm64 -n -o t2_ref_a64.s t2_ref.ssa
$QBE -t arm64 $QFLAGS -o t2_vec_a64.s t2.ssa
python3 -m ziglang cc -target aarch64-linux-musl -nostdlib -static -Wl,-e,fma -o t2_a64.elf t2_vec_a64.s t2_ref_a64.s
python3 a64_harness.py t2_a64.elf $MODE
