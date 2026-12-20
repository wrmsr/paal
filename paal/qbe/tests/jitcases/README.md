# The JIT cases

IL as paal's JIT hands it to qbe: forty-one compiles captured (2026-11) from one process running CPython's
`test.test_shlex` three times under the JIT (`paal.tools.soak`), every twentieth of its 726 compiles by size plus the
largest - baseline-tier and optimizing-tier functions of the standard library, 21 IL lines to 51,453, in the
proportions the JIT met them. `.ssa.xz`: IL text, xz-compressed.

Two additional optimized functions, `HttpParser.parse_message` and `HttpHeaders.unpack`, come from the settled
`bench_real` HTTP workload (2026-11-13, docs/67). They exercise call pressure, long-lived frame addresses and spill
storage in the code-quality work. Keep these fixed captures when comparing backend changes: a fresh runtime can
choose different inline plans and helper addresses.

They are compiled, never run: the IL calls absolute addresses of the process it was captured in. `test_jitcases.py`
compares what qbe makes of each, for amd64 and arm64, with `../golden/jit`. Run
`python -m paal.tools.bench.bench_qbe --one-process --repeat 3` to time them and count machine code bytes.
The default runs the optimizing passes on all 43 cases. Add `--fast base_` to measure first-tier compilation
on the 32 baseline captures.
