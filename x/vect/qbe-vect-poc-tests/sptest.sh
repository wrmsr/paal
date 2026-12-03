#!/bin/sh
# safepoint schemes with the poll always firing and a safepoint() that
# destroys every caller-saved register; amd64 natively, arm64 emulated
set -e
QBE=${QBE:-../qbe}
sed 's/function \(.*\)\$\([a-z0-9_]*\)(/function \1$\2_ref(/' bench.ssa > bench_ref.ssa
$QBE -n -o bench_ref.s bench_ref.ssa
$QBE -o bench_vec.s bench.ssa
cc -O1 -fno-builtin -o sptest sptest.c bench_vec.s bench_ref.s trash_amd64.s
./sptest
$QBE -t arm64 -n -o bench_ref_a64.s bench_ref.ssa
$QBE -t arm64 -o bench_vec_a64.s bench.ssa
python3 -m ziglang cc -target aarch64-linux-musl -nostdlib -static -Wl,-e,safepoint -o bench_a64.elf bench_vec_a64.s bench_ref_a64.s trash_arm64.s
python3 a64_sptest.py bench_a64.elf
