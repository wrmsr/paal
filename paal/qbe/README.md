# qbe

*(the mitochondria of the paal)*

A pure-Python compiler backend that began as a translation of [qbe](https://c9x.me/compile/), the minimal C compiler
backend (upstream `e786f06`), and is now its own: it no longer tracks the C sources, and nothing here needs a clone
of them.

It compiles qbe IL to assembly for all six targets qbe supports - `amd64_sysv`, `amd64_apple`, `amd64_win`,
`arm64`, `arm64_apple`, and `rv64`. Up to the point it stopped being compared with a qbe built from source its output
was **byte-identical** to qbe's across qbe's entire test corpus, every stage; that output is kept as the suite's
golden files, so a change to what qbe emits is a visible, deliberate one.

```sh
$ python -m paal.qbe.main -t amd64_sysv file.ssa   # assembly on stdout, like `qbe`
$ python -m paal.qbe.main -d PI file.ssa           # stage debug dumps on stderr, like `qbe -d`
```

There are no runtime dependencies; only py3.15 is targeted.

## Layout

The layout is qbe's - same directory structure, one `.py` per `.c`, the same passes in the same order
(`driver.py:_func`, as `main.c`), each directory's `all.h` a `types.py` - and what each pass computes is what qbe's
computes. How it computes it is no longer qbe's line for line: the code was a near-1:1 translation, and is being
made a Python program (docs/64, docs/122, docs/124). Sparse bit sets hold live temporaries, liveness runs on
per-block summaries, passes change instructions in place and the emitters remember what an instruction assembled to.

| paal.qbe | upstream qbe |
|---|---|
| `types.py`, `ops.py`, `util.py`, `bits.py`, `check.py` | `all.h`, `ops.h`, `util.c` |
| `build.py` (+ `il.py`), `parse.py`, `dump.py`, `cfg.py`, `ssa.py`, `abi.py`, `live.py` | `parse.c`, `cfg.c`, `ssa.c`, `abi.c`, `live.c` |
| `alias.py`, `load.py`, `mem.py`, `fold.py`, `copy.py`, `gvn.py`, `gcm.py`, `simpl.py`, `ifopt.py` | same names |
| `spill.py`, `rega.py`, `emit.py` (+ `asmemit.py`), `main.py` | same names |
| `arch/amd64/`, `arch/arm64/`, `arch/rv64/` | same names (`sysv`/`winabi`/`abi`, `isel`, `emit`, `targ`) |

Each `Ref` is an integer with a 3-bit kind and a 29-bit payload. A temporary's reference is its index. Opcode
and jump enums are `IntEnum`s generated from `ops.h`. The backward instruction-emission buffer (`insb`/`curi`, on
the `Context`) is still how the spiller, the allocator and the passes that insert instructions build a block.
Some C quirks that decide the output (gcm's sink ordering, oversized ABI register arrays) are preserved and commented.

docs/65 describes function ownership, compilation-local memos, the growing instruction buffer and GVN's
dominance indices, with runtime and memory measurements on CPython 3.15.2t.

The one structural departure is `parse.c`, split into three modules that keep text parsing off the JIT path:
`build.py` (`Builder`: `il.py` records to the IR, the typecheck, the callbacks - zero parser imports), `dump.py`
(`print_con` / `print_ref` / `print_fn`, imported by the passes for `-d` dumps without cycles), and `parse.py`
(`Parser`: `parse.c`'s lexer and grammar, IL text to `il.Record` events fed to a `Builder` or any sink, lazily imported
by `Driver.parse` only when compiling text). `parse()` keeps `parse.c`'s signature; `Driver.build` feeds a `Builder`
records from a producer that never writes text (paal's MIR). Records render back to IL via `il.render` that `Parser`
reads back to the same records.

The emitters have asm twins: beside `emit.py` (and `arch/amd64/emit.py`, `arch/arm64/emit.py`), `asmemit.py` assembles each
function with asm's assemblers instead of writing asm text - the emit modules are the only place qbe imports asm.
The asm emitters subclass the text ones, reading the same `_OMAP` templates into assembler calls, and leave the
text emitters, and the asm text's match with qbe, untouched. A Target's `asmemitfn` is set where there is one (arm64,
arm64_apple, amd64_sysv, amd64_apple); `Driver` takes a text file or an `AsmOut` to collect the asm module.

## Tests

```sh
$ make check   # flake8 + ruff + mypy
$ make test    # pytest
```

Tests need only pytest, plus a C compiler at run time for the tests that link and run what qbe emits. The corpus
is `tests/cases` (qbe's `test/*.ssa` and qbe's own; `tests/cases/README.md`), and the oracle is `tests/golden`:
the assembly for every case and target and the dump of every stage, first written by the C qbe (plus `patches/`)
and since then by `python -m paal.qbe.tests.golden`, which rewrites them from what qbe does now and lists what
changed (`--check` only lists).

- `test_units.py` - foundation pieces, and the ops table against the snapshot of `ops.h` as its C macros expanded it.
- `test_lifetime.py` - graph release after success and failure, Context-local caches and concurrent compiles.
- `test_gvn.py` - dominance-indexed uses preserve order across appends and eliminated temporaries.
- `test_roundtrip.py` - parser/printer vs the golden `-d P` dump over the corpus.
- `test_asmemit.py` - the asm emitters over the corpus on the four targets that have them: each compile, assembled
  by the emitter and through the asm text and asm's text frontend, links to the same image.
- `test_il.py` - the parser/Builder split over the corpus: records render to text that reads back the same, a
  Builder fed records builds what `parse()` builds, and records compile to the same assembly; plus the record contract.
- `test_diff.py` - the dump of every stage (`-d PMNCGKAILSR`) vs the golden one, exact equality; a failure names
  the function and the stage where the two part.
- `test_targets.py` - emitted assembly vs the golden assembly for the corpus × all six targets, byte-for-byte; plus
  cross execution under qemu when an `aarch64`/`riscv64` cross gcc and qemu are installed (skipped otherwise,
  like `tools/test.sh`'s exit 77).
- `test_exec.py` - `tools/test.sh` semantics natively: compile with qbe, link against each test's embedded C
  driver, run, and compare the embedded expected output.
- `test_jitcases.py` - 43 functions captured from paal's JIT (`tests/jitcases`, 21 IL lines to 51,453),
  compiled as paal's backend compiles them for amd64 and arm64: assembly vs golden assembly, machine code vs its
  golden hash.

`python -m paal.tools.bench.bench_qbe --one-process --repeat 3` reports compile time and emitted bytes for all
43 inputs. The timed call takes IL records through the Builder, the optimizing passes and the assembler.
Use `--fast base_` to run the first-tier passes on the 32 first-tier captures or `opt_` to restrict the default
run to the 11 optimizing-tier captures. Add `--arch arm64` to target arm64 or `--profile 40` to profile the passes.

`python -m paal.qbe.tests.fuzz --target amd64 --direct --seeds 0 2000 --jobs 12` compares the results and
memory writes of generated programs with a small IL interpreter. Use `--direct --fast` for first-tier code or omit
both flags for the system assembler. On Linux with a cross compiler and QEMU, use `--target arm64` or
`--target rv64`. The RISC-V backend supports the system assembler path only.

`patches/` is the record of where qbe computed something else than upstream qbe while the two were still compared
(each patch's header says what; its input is under `tests/cases/`): the golden files come from a qbe with them
applied.

`docs/` holds the investigation, plan, and running translation logs.
