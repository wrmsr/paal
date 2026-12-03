#!/bin/sh
# amd64 timing of the safepoint schemes; SIZES="1000 4096" to vary n
set -e
QBE=${QBE:-../qbe}
sed 's/function \(.*\)\$\([a-z0-9_]*\)(/function \1$\2_ref(/' bench.ssa > bench_ref.ssa
$QBE -n -o bench_ref.s bench_ref.ssa
$QBE $QFLAGS -o bench_vec.s bench.ssa
for n in ${SIZES:-1000}; do
	cc -O1 -fno-builtin -DNELEM=$n -o bench bench.c bench_vec.s bench_ref.s
	./bench
done
