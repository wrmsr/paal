#!/bin/sh
# amd64 differential test: vectorized vs unvectorized (-n) output
# usage: [QBE=path/to/qbe] [QFLAGS=-r CFLAGS=-DFAST] ./run.sh
set -e
QBE=${QBE:-../qbe}
sed 's/function \(.*\)\$\([a-z0-9]*\)(/function \1$\2_ref(/' t2.ssa > t2_ref.ssa
$QBE -n -o t2_ref.s t2_ref.ssa
$QBE $QFLAGS -o t2_vec.s t2.ssa
cc -O1 -fno-builtin $CFLAGS -o harness harness.c t2_vec.s t2_ref.s
./harness
