# 02 — Plan: Translating QBE to Python

This is the sequenced plan for porting `qbe` (the C submodule) to pure Python (`pyqbe`). It builds on the findings in
[01_Investigation.md](01_Investigation.md). The ordering is deliberately bottom-up: each stage produces something
*testable*, and later stages depend on earlier ones. We do not force the work into rigid epics/sprints — but we do
sequence it, call out the hard parts, and define how each stage is validated.

## 0. Guiding principles

1. **Near-1:1 with the C.** One Python module per `.c` file; one subpackage per arch directory; per-package `types.py`
   for each `all.h`. Within a module, keep the C function order and the intra-function control flow. "Light"
   Pythonification only: loops→comprehensions where natural, C enums→`enum.IntEnum`, structs→`@dc.dataclass()`,
   real `list`/`dict`/`set` instead of hand-rolled containers. Function names are snake_cased (`fillcfg`→`fill_cfg`,
   `newtmp`→`new_tmp`) but kept recognizable.
2. **Pure Python, zero runtime deps.** Standard library only. No `omlish`. Tests use `pytest`. C is allowed *only* in
   test harnesses (the reference `qbe` and test drivers), compiled on-the-fly per test run — never as a repo build
   step.
3. **`make check` stays green.** `ruff` (ALL rules, with the repo's ignore list), `flake8`, and `mypy` must pass
   throughout. Notable consequences: **no bare `assert`** outside tests (ruff `S101`) — we provide an internal `check`
   helper and a `die()` analog; full type annotations; one-import-per-line; the module layout from CODESTYLE.
4. **Faithful semantics over premature optimization.** Reproduce integer wraparound, sign extension, float bit
   patterns, and ordering exactly. Optimize only if needed for test runtime.
5. **Test like QBE, then more.** Reproduce `tools/test.sh` (compile+link+run on native; cross+qemu when available),
   *plus* differential testing against the reference `qbe` binary at multiple pipeline stages.

### Deliberate, documented deviations from CODESTYLE
- **Filenames are verbs** (`parse.py`, `fold.py`, ...) to honor the explicit 1:1 `.c`↔`.py` mapping, overriding the
  "modules are nouns" guideline. We access them as `from . import parse; parse.parse(...)`, so no shadowing occurs.
- **Module-global scratch state** for the `insb`/`curi` instruction buffer and the selected target `T` (in `util`/
  a small `targ`/`gob` module). Justified in 01 §6: it is shared across nearly every pass, single-threaded, and
  one-function-at-a-time; threading a context object through every signature would destroy the 1:1 mapping. Kept
  private and encapsulated where reasonable.
- **`IntEnum` arithmetic.** `O`/`J` are `IntEnum`s but participate in the integer arithmetic/range-checks QBE relies
  on (e.g. `O.argsb + (k - Ksb)`); results are plain ints, re-narrowed to `O` where stored. This is intentional.

## 1. Repository & package layout

```
pyqbe/
  __init__.py
  check.py            # internal check/die helpers (replaces omlish.check + die_)
  bits.py             # 64-bit masking helpers, popcount, firstbit, BIT, etc.
  types.py            # <- all.h : Ref, Ins, Phi, Blk, Use, Sym, Num, Alias, Tmp, Con,
                      #            Addr/Mem, Lnk, Fn, Typ, Field, Dat, Target, Op, BSet,
                      #            enums O/J, K*, R*, Cmp*, and the Ref helpers
  ops.py              # <- ops.h : the transcribed op data table; builds optab + O enum
  util.py             # <- util.c : intern/str, emit/emiti/idup/icpy/addins, insb/curi,
                      #             BSet ops live on the BSet class, cmpop, newtmp, ...
  parse.py            # <- parse.c : lexer, parser, typecheck, printfn/printref
  cfg.py              # <- cfg.c
  mem.py              # <- mem.c
  ssa.py              # <- ssa.c
  alias.py            # <- alias.c
  load.py             # <- load.c
  copy.py             # <- copy.c (copyref/phicopyref/narrowpars helpers)
  fold.py             # <- fold.c
  gvn.py              # <- gvn.c
  gcm.py              # <- gcm.c
  simpl.py            # <- simpl.c
  ifopt.py            # <- ifopt.c
  live.py             # <- live.c
  spill.py            # <- spill.c
  rega.py             # <- rega.c
  emit.py             # <- emit.c (common emission helpers)
  abi.py              # <- abi.c (elimsb)
  main.py             # <- main.c : the CLI + per-fn pipeline driver
  amd64/
    __init__.py
    types.py          # <- amd64/all.h : Amd64Reg enum, Amd64Op
    targ.py           # <- amd64/targ.c : amd64_op[], Target instances
    sysv.py           # <- amd64/sysv.c
    winabi.py         # <- amd64/winabi.c
    isel.py           # <- amd64/isel.c (incl. mgen tables)
    emit.py           # <- amd64/emit.c
  arm64/
    __init__.py
    types.py          # <- arm64/all.h
    targ.py
    abi.py
    isel.py
    emit.py
  rv64/
    __init__.py
    types.py          # <- rv64/all.h
    targ.py
    abi.py
    isel.py
    emit.py
  tests/
    __init__.py
    conftest.py       # reference-qbe build fixture, ssa-file discovery, cc/qemu probing
    harness.py        # extract driver/output, compile, run, diff helpers
    test_roundtrip.py # parse->print round-trip (vs reference -d dumps)
    test_diff.py      # differential: our asm/-d dumps vs reference qbe, all targets
    test_exec.py      # compile+link+run on native (+cross/qemu when available)
    test_units.py     # focused integration tests for tricky helpers (bits, BSet, fold)
```

Cross-module imports follow CODESTYLE: relative within `pyqbe`, one-per-line, `import X` for stdlib (`dataclasses as
dc`, `typing as ta`, `struct`, `enum`, `sys`, ...). `types.py`/`ops.py`/`util.py` are imported by everyone; the arch
packages import the core.

## 2. Stage-by-stage sequence

Each stage lists: goal, the C it covers, the approach/landmines, and how it's validated. Stages are ordered so that we
always have a runnable, testable artifact.

### Stage A — Foundation: bits, check, core types, op table
**Covers:** parts of `all.h`, `ops.h`, the leaf helpers of `util.c`.

- `check.py`: `check(cond, msg='')`, `check_state`, `check_arg`, `die(*args)` (raises), `unreachable()`. Replaces both
  the `assert(...)` invariants and QBE's `die_()`/`err()`. (`err()` — fatal user error — gets its own exception type so
  the parser can report file/line.)
- `bits.py`: `BIT(n)`, `MASK64`, `lo64(x)` (mask to 64), `wrap32`/`wrap64`, sign-extension helpers, `popcnt`,
  `firstbit`, `ispow2`, `ulog2`, `bitwidth`. These centralize the pervasive bit-twiddling.
- `types.py` (first pass): `Ref` (frozen slotted dataclass + `R/UNDEF/CON_Z/TMP/CON/SLOT/TYPE/CALL/MEM/INT`,
  `req`/`rtype`/`rsval`/`isreg`), class constants `Kx/Kw/Kl/Ks/Kd` + `KWIDE`/`KBASE`, ref-type constants `RTmp..RMem`,
  comparison codes (`Cieq..`, `NCmpI`, `Cfeq..`, `NCmp`), `Sym`, `Op` dataclass, the `O` and `J` IntEnums (O derived
  from `ops.py` ordering). `Ins`, `Phi`, `Blk`, `Use`, `Num`, `Alias`, `Tmp`, `Con`, `Addr`(=`Mem`), `Lnk`, `Fn`,
  `Typ`, `Field`, `Dat`, `Target`, `BSet`.
- `ops.py`: the verbatim transcription of `ops.h` (one row per op, in order) and the builders that produce the `O`
  enum members, `optab`, and expose per-arch flag columns for `amd64`/`rv64` `targ.py` to consume.

**Landmines:** exact 29-bit/3-bit field masking in `Ref`; `O`/`J` ordering must match (range checks depend on it);
`Con.bits` reinterpretation via `struct`. **Validation:** `test_units.py` — round-trip `Ref` construction/`rsval`,
`BIT`/`ispow2`/`ulog2`/`firstbit`/`popcnt` against known values, the `isstore`/`isload`/`iscmp`/`Ocmpw..` range
predicates against the full op list, `clsmerge`, `cmpop`/`cmpwlneg` tables.

### Stage B — `util` and `BSet`
**Covers:** rest of `util.c`.

- `BSet` methods (`set/clr/has/zero/count/copy/union/inter/diff/equal/__iter__/iter_from`) with 64-bit word masking,
  `t[0]`-as-register-bitmap preserved.
- intern/str table (dict + list), `hash()` (the `c+17*h` rolling hash — needed identically for the lexer),
  `strf`-equivalents (Python f-strings).
- the instruction buffer: module-global `insb` (lazy `[None]*NIns`), `curi` (int index), `emit`/`emiti`/`idup`/`icpy`/
  `addins`/`addbins` with **value-copy of `Ins`** on the way into blocks.
- `new_tmp`, `ch_use`, `new_con`, `get_con`, `add_con`, `is_con_bits`, `sym_eq`, `cls_merge`, `phi_cls`, `phi_argn`,
  `phi_arg`, `arg_cls`, `is_cmp`, `i_group`, `cmpop`, `cmp_wl_neg`, `s_alloc`, `dump_ts`, `run_match` (the mgen
  bytecode VM).

**Landmines:** `run_match` (used by amd64 isel) is a little stack VM — translate the opcodes (pushsym/push/set/pop/
switch/jump) exactly. `new_tmp`'s static counter `n` → module global. **Validation:** unit tests for BSet algebra and
iteration order; intern round-trips; `get_con`/`new_con` dedup; `run_match` against a hand-built table.

### Stage C — Parser + Printer  → **first real milestone**
**Covers:** `parse.c` entirely; the data/linkage-emission half of `emit.c` enough to print.

- Lexer (`lex`/`peek`/`next`/`nextnl`/`expect`/`getint`) with the magic-hash keyword table (`lexinit`).
- Parser (`parse_ref`, `parse_cls`, `parse_refl`, `parse_line`, `parse_fn`, `parse_fields`, `parse_typ`, `parse_dat*`,
  `parse_lnk`, `parse`) producing `Fn`/`Dat`/`Typ` via the three callbacks.
- `typecheck`.
- `printfn`/`printref`/`printcon`.

**Why first:** parse→print round-trips need *no* codegen and immediately validate the whole front-end + core data
structures against the reference compiler. This is our earliest, cheapest oracle.

**Landmines:** float scanning (`s_`/`d_` via a Python equivalent of `fscanf("_%f")`), string handling (keep quotes,
escape tracking), the temp/block hash growth, fall-through jump synthesis, `blit` expansion, `INT` overflow checks,
`printfn`'s exact spacing/format (it must match QBE byte-for-byte). **Validation:** `test_roundtrip.py` parses every
`test/*.ssa`, prints, re-parses, and re-prints (idempotence); and diffs our `printfn` output against `qbe -d P`-style
dumps where feasible.

### Stage D — CFG, liveness, SSA + the `-d` differential oracle
**Covers:** `cfg.c`, `live.c`, `ssa.c`, plus `main.py` skeleton wired to run the early pipeline.

- `cfg`: `new_blk`, `fix_phis`, `fill_preds`, `porec`/`fill_rpo`/`fill_cfg`, `inter`/`fill_dom`, `sdom`/`dom`,
  `fill_fron`, `loopmark`/`loopiter`, `fill_depth`, `lca`, `fill_loop`, `simpl_jmp`, `reaches`/`reaches_not_via`,
  `if_graph`, `simpl_cfg`.
- `live`: `live_on`, `fill_live` (with the call-clobber + `t[0]` register handling — needs `T`).
- `ssa`: `add_use`, `fill_use`, `phi_ins`, the `Name` stack rename (`ren_blk`), `ssa`, `ssacheck`, `phi_check`.
- `main.py`: enough of `func()` to run `abi0→fillcfg→filluse→promote→...→ssacheck` and dump (`-d`) at each stage.

**Landmines:** recursion depth (`porec`, `ren_blk`) — bump `sys.setrecursionlimit`; the `Blk.id == -1u` marker reuse;
`fill_live` needs the target's register data, so a minimal `Target` (even a stub) is required here — we bring up the
real amd64 `targ`/registers in Stage H but can use amd64's register constants early. Liveness/`fill_live` is the first
place `T` is genuinely needed.

**Validation:** extend `test_diff.py` to diff our `-d` stage dumps (`N` for SSA, `L` for liveness, etc.) against the
reference `qbe`'s, per `.ssa` file. This pinpoints divergence to a specific pass.

### Stage E — Middle-end optimizations
**Covers:** `alias.c`, `load.c`, `mem.c`, `fold.c`, `copy.c`, `gvn.c`, `gcm.c`, `simpl.c`, `ifopt.c`.

Order within the stage (respecting dependencies and difficulty):
1. `fold` (pure, self-contained, well unit-testable).
2. `alias` (feeds load/coalesce).
3. `mem.promote` then `mem.coalesce`.
4. `copy` helpers (`copyref`/`phicopyref`/`narrowpars`).
5. `gvn` (depends on fold + copy).
6. `load.loadopt` — **the hardest single function** (`def`). Budget extra care + targeted tests.
7. `gcm`.
8. `simpl`, `ifopt`.

**Landmines:** `load.def`'s recursion and insertion-log splicing; `gvn`'s hash-table dedup + dead-block rescue;
`gcm`'s schedule recursion and `igroup` interaction; `mem.coalesce`'s `qsort` comparator and slot fusion; the float/int
exactness in `fold`. **Validation:** `-d M`/`-d G`/`-d C`/`-d K` differential dumps per file; the round-trip + exec
tests start passing for more programs as each opt lands.

### Stage F — Back-end: spill, rega
**Covers:** `spill.c`, `rega.c`.

- `fill_cost`, `spill` (with `limit`/`limit2`/`reloads`/`store`/`dopm`/`merge`/`slot`).
- `rega`: `RMap`, `ralloc*`/`rfree`/`radd`/`rref`, the parallel-move engine (`pmadd`/`pmgen`/`pmrec`), `doblk`, edge
  copies, new-block insertion.

**Landmines:** `RMap`'s fixed arrays + `rcopy` deep-copy; `pmrec` cycle handling; hint propagation; the `t[0]`
register-bitmap assertions. Needs the real target register sets. **Validation:** `-d S`/`-d R` differential dumps;
exec tests.

### Stage G — Common emission
**Covers:** the rest of `emit.c` (data, linkage, float stash, dbg) — finish what Stage C started.

Already partially needed for printing data in Stage C; here we complete `emitdat`/`emitlnk`/`stashbits`/`emitfin`
variants (elf/macho/pe) and `emitdbg*`.

### Stage H — amd64 backend  → **second major milestone (native exec)**
**Covers:** `amd64/all.h`, `amd64/targ.c`, `amd64/sysv.c`, `amd64/isel.c`, `amd64/emit.c`, `amd64/winabi.c`.

Order: `types`(regs) → `targ`(`amd64_op`, `Target`s) → `emit` (table interpreter + `emitfn`) → `sysv` → `isel`
(incl. mgen tables) → `winabi`.

**Why this unlocks the most:** once amd64-sysv `isel`+`emit`+`sysv` work, the **native compile-link-run** tests
(`test_exec.py`) light up on this x86-64 box — the strongest mock-free signal. This is the milestone where pyqbe
actually produces working programs.

**Landmines:** `fixarg`/`seladdr`/`amatch`/`runmatch` (addressing modes + the mgen tables transcribed verbatim);
`sel`'s big `switch` (div/shift/u-to-f/f-to-u expansions); `selsel`/`seljmp` flag logic; `emitf` format escapes and
the float printing; frame-size math; `winabi`'s distinct style and varargs duplication; byte-exact asm for the
differential tests.

### Stage I — arm64 backend
**Covers:** `arm64/*`. Order: `types`→`targ`→`abi`→`isel`→`emit`. Includes `apple_extsb`, HFA classification,
`arm64_logimm`, the apple/non-apple varargs split, `loadaddr`/`loadcon`.

### Stage J — rv64 backend
**Covers:** `rv64/*`. Order: `types`→`targ`→`abi`→`isel`→`emit`. Includes `fpstruct`, the `Cfpint/Cstk*/Cptr`
classes, the comparison lowering, `li`/`la` materialization.

**Validation for I/J:** primarily the **assembly differential** against the reference `qbe -t arm64`/`-t rv64` (works
without cross-toolchains), plus compile-link-run under `qemu-aarch64`/`qemu-riscv64` + cross-`cc` when present
(skipped gracefully otherwise).

### Stage K — Harden, cross-check, polish
- Full `make check` clean (ruff/flake8/mypy).
- Run the entire `test/*.ssa` corpus across all four targets (sysv/win/arm64/rv64) differentially; native exec for
  amd64-sysv; qemu for the rest when available.
- Address any remaining `_`-prefixed/edge tests as feasible; document any intentional skips.
- README for `pyqbe`.

## 3. Testing architecture (mock-free, integration-first)

Three layers, in increasing cost:

1. **Round-trip / idempotence** (`test_roundtrip.py`): parse→print→parse→print is stable for every `.ssa`. No external
   tools. Fast. Catches parser/printer/data-structure bugs.
2. **Differential vs. reference `qbe`** (`test_diff.py`): a session-scoped fixture compiles the C `qbe` from the
   submodule (per the brief: compiled in the test run, not a repo build step) into a temp dir. For every `.ssa` and
   every target, diff (a) the final emitted assembly and (b) selected `-d` stage dumps (`P/N/M/C/G/A/I/L/S/R`) between
   pyqbe and reference qbe. Because both are deterministic, these should match byte-for-byte; mismatches localize the
   failing pass. This is what gives arm64/rv64 real coverage without cross-toolchains.
3. **Compile-link-run** (`test_exec.py`): mirror `tools/test.sh`. Extract the embedded driver `.c` + expected output,
   assemble pyqbe's output with `cc`, link, run (argv `a b c`), compare stdout / exit code. Native target runs
   directly; cross targets use cross-`cc`+`qemu` and **skip** (not fail) when the toolchain is absent — exactly
   mirroring `test.sh`'s exit-77.

Principles honored: **no mocks, no patches, no monkeypatching**; real subprocess invocations of real `cc`/`qemu`/
reference `qbe`; tests parametrized over the `.ssa` corpus so each file is an independent case; designed to run in
parallel. The C bits (reference qbe, the per-test drivers) are compiled *during the test run*.

At minimum we do "whatever qbe does" (layer 3); layers 1–2 are strictly additional, earlier-signal coverage.

## 4. Milestone summary (the sequence at a glance)

| # | Milestone | Unlocks |
|---|-----------|---------|
| C | Parser + printer | round-trip tests; the front-end is trustworthy |
| D | CFG/live/SSA + `-d` oracle | per-pass differential dumps; pinpointed debugging |
| E | Middle-end opts | optimized IL matches reference at every stage |
| F | spill + rega | register-allocated IL matches reference |
| H | amd64 backend | **native compile-link-run works** (primary exec signal) |
| I/J | arm64 + rv64 | full multi-target asm differential (+ qemu exec when present) |
| K | harden | green `make check`, full corpus across all targets |

## 5. Process / cadence

- Commit at meaningful boundaries (end of a stage, or ~every ~1k translated lines), with running narrative docs in
  `docs/<n>_<name>.md` written at mid-term boundaries and roughly every ~1k lines — "team-meeting" depth, not
  line-by-line.
- Run `make check` (ruff/flake8/mypy) frequently — keep it green as we go, not as a cleanup at the end.
- Run the relevant test layer after each module: units after A/B, round-trip after C, differential dumps after each
  pass in D/E/F, exec after H.
- Keep the C reference (`qbe/`) building and runnable as the oracle throughout.

Now: execute, starting at Stage A, and continue until the translation is complete.
