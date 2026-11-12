# pyqbe

A pure-Python translation of [qbe](https://c9x.me/compile/), the minimal C compiler backend, pinned here as the
`qbe/` submodule.

It compiles qbe IL to assembly for all six targets the reference supports — `amd64_sysv`, `amd64_apple`,
`amd64_win`, `arm64`, `arm64_apple`, and `rv64` — and produces **byte-identical output** to the reference
compiler across qbe's entire test corpus.

```sh
$ python -m pyqbe.main -t amd64_sysv file.ssa   # assembly on stdout, like `qbe`
$ python -m pyqbe.main -d PI file.ssa           # stage debug dumps on stderr, like `qbe -d`
```

There are no runtime dependencies; only py3.14 is targeted.

## Layout

The translation is deliberately near-1:1 with the C — same directory structure, one `.py` per `.c`, same function
order, nearly the same logical flow — so that the two codebases can be read side by side and future upstream
changes can be ported mechanically. Each directory's `all.h` becomes a `types.py`. The pipeline (`main.py:_func`)
runs the same passes in the same order as `main.c`.

| pyqbe | qbe |
|---|---|
| `types.py`, `ops.py`, `util.py`, `bits.py`, `check.py` | `all.h`, `ops.h`, `util.c` |
| `parse.py` (+ `il.py`), `cfg.py`, `ssa.py`, `abi.py`, `live.py` | `parse.c`, `cfg.c`, `ssa.c`, `abi.c`, `live.c` |
| `alias.py`, `load.py`, `mem.py`, `fold.py`, `copy.py`, `gvn.py`, `gcm.py`, `simpl.py`, `ifopt.py` | same names |
| `spill.py`, `rega.py`, `emit.py` (+ `asmemit.py`), `main.py` | same names |
| `amd64/`, `arm64/`, `rv64/` | same names (`sysv`/`winabi`/`abi`, `isel`, `emit`, `targ`) |

Notable translation choices: C tagged refs/bitfields become a frozen `Ref` dataclass with the same bit layout;
opcode and jump enums are `IntEnum`s generated from `ops.h`; the backward instruction-emission buffer
(`insb`/`curi`) is kept as module globals in `util.py`, exactly mirroring the C's emission idiom; deliberate C
quirks (gvn's open-addressing dedup table, gcm's sink ordering, oversized ABI register arrays) are preserved and
commented rather than "fixed."

The one structural departure is `parse.py`, split in two halves that talk one way through `il.py`'s records: a parser
(parse.c's lexer and grammar, IL text to records, no Context) and a `Builder` (the rest of parse.c: records to the IR,
the typecheck, the parse callbacks). `parse()` keeps parse.c's signature; `Driver.build` feeds a Builder records from a
producer that never writes text (paal's MIR). Records render back to IL the parser reads to the same records.

The emitters have pyasm twins: beside `emit.py` (and `amd64/emit.py`, `arm64/emit.py`), `asmemit.py` assembles each
function with pyasm's assemblers instead of writing asm text - the emit modules are the only place pyqbe imports pyasm.
The pyasm emitters subclass the text ones, reading the same `_OMAP` templates into assembler calls, and leave the
text emitters, and the asm text's match with qbe, untouched. A Target's `asmemitfn` is set where there is one (arm64,
arm64_apple, amd64_sysv, amd64_apple); `Driver` takes a text file or an `AsmOut` to collect the pyasm module.

## Tests

```sh
$ make check   # flake8 + ruff + mypy
$ make test    # pytest
```

Tests need only pytest (plus a C toolchain at run time — harness C bits are compiled per test run, never as a
build step). The suite is differential against the reference: a `qbe` binary is built from the submodule once per
session (out of tree) and used as the oracle.

- `test_units.py` — foundation pieces, plus a C dumper compiled on the fly proving the ops table matches `ops.h`.
- `test_roundtrip.py` — parser/printer vs `qbe -d P` over the corpus.
- `test_asmemit.py` — the pyasm emitters over the corpus on the four targets that have them: each compile, assembled
  by the emitter and through the asm text and pyasm's text frontend, links to the same image.
- `test_il.py` — the parser/Builder split over the corpus: records render to text that reads back the same, a
  Builder fed records builds what `parse()` builds, and records compile to the same assembly; plus the record contract.
- `test_diff.py` — every middle/back-end stage dump (`-d MNCGKAILSR`) vs the reference, exact equality.
  The reference is built from the submodule plus `patches/` — fixes pyqbe carries that upstream does not have
  yet, each with the input that showed it under `tests/cases/` (run like the corpus) — so the comparison is
  against a reference that computes the same thing.
- `test_targets.py` — emitted assembly vs the reference for the corpus × all six targets, byte-for-byte; plus
  cross execution under qemu when an `aarch64`/`riscv64` cross gcc and qemu are installed (skipped otherwise,
  like `tools/test.sh`'s exit 77).
- `test_exec.py` — `tools/test.sh` semantics natively: compile with pyqbe, link against each test's embedded C
  driver, run, and compare the embedded expected output.

`docs/` holds the investigation, plan, and running translation logs.
