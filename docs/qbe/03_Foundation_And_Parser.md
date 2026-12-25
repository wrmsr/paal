# 03 — Log: Foundation and Parser Milestone

*Covers: package scaffolding, `check`/`bits`/`types`/`ops`/`util`, `cfg`, `parse` (+printers), the amd64 register
constants, and the first two test layers. Ends at the "parser milestone" from the plan (Stage C complete, Stage D's
`cfg.c` already done as a dependency).*

## Where we are

`pyqbe` now parses the **entire qbe test corpus** (59 `.ssa` files) and prints every function **byte-identically** to
the reference C compiler's `-d P` dump. The reference `qbe` binary is built from the submodule sources per test
session (out-of-tree, in a pytest tmp dir — no repo build step), and `tests/test_roundtrip.py` diffs our `print_fn`
against it per file. The foundation layers carry their own validation, the most interesting being a C-compiled
differential of the op table (below). `make check` (ruff ALL + flake8 + mypy) is green and has been kept green
throughout.

## What was built, and the decisions that mattered

### `check.py` / `bits.py`
- The codestyle bans bare `assert` outside tests (ruff S101), so C's pervasive `assert(...)` becomes `check(...)`,
  `die(...)` raises `QbeDieError` (internal invariant), `err(...)` raises `QbeParseError` carrying the current
  `path:line` (the lexer feeds position via `set_inpath`/`set_lnum`). A small `nn(x)` ("not-None") helper stands in
  for C's blind pointer dereference in the Optional-heavy dom-tree/CFG walks — it satisfies mypy *and* adds a real
  runtime check. qbe ships with asserts enabled, so the checks being always-on matches reference behavior.
- `bits.py` centralizes the 64/32-bit masking that unbounded Python ints make explicit: `wrap32`/`wrap64`
  (reinterpret-as-signed), `bit`, `popcnt`, `firstbit`, `ispow2`, `ulog2` (the magic-constant table from `simpl.c`),
  `bitwidth` (which turns out to be exactly `int.bit_length`).

### `types.py` (≈ `all.h`)
- `Ref` is a frozen, slotted dataclass mirroring the C bitfields exactly: 29-bit `val` with `SLOT`/`INT` masking on
  construction and `rsval` sign-extending from bit 28. Frozen ⇒ free equality/hash, safe sharing.
- All the small C enums became plain int module constants (`KW/KL/KS/KD`, `RTMP..RMEM`, `CIEQ..`, `SGLO..`, alias
  kinds, `Con`/`Dat`/`Field` kinds, widths). They are bit-twiddled and used in arithmetic far too much for
  `enum.Enum` to pay its way. The two big enums — ops and jumps — *did* get `IntEnum`s (see `ops.py`).
- `Con.bits` models the C union `{int64 i; double d; float s;}` as a single int payload with `f32/f64↔bits`
  reinterpretation helpers (via `struct`). **Invariant adopted: `bits` is always stored wrapped to signed int64**
  (`wrap64`), because `newcon` dedups constants by comparing `bits.i` — a float NaN pattern and an int `-1` must
  compare equal exactly as they do in C. `new_con`/`get_con` normalize defensively.
- One deliberate pythonization: the C `vec`+count pairs (`nins`, `narg`, `npred`, `nfron`, `ntmp`, `ncon`, `nmem`,
  `nunion`, `BSet.nt`) became **read-only length properties** over the underlying lists. Every C site that assigns
  the count is translated as a list operation, eliminating count/list desync as a bug class. `Tmp.nuse`/`ndef`
  deliberately stay plain fields — `fillcost` re-uses them as pure counters decoupled from the use list.
- `BSet` keeps the word-array representation (`t[0]` doubles as the register bitmap — that coupling is used hard by
  live/spill/rega), with an `iter_from` generator that re-reads the words each step so mutation-during-iteration
  behaves exactly like C's `bsiter`.
- `Ins` got one port-specific extra field planned in: `iid` (per-block index, stamped by `filluse`) will stand in for
  C's *pointer-order comparisons* between instructions (`ssacheck`'s use-after-def check, `coalesce`'s def-order
  check, `gcm`'s `igroup` scanning). Pointers don't have order in Python; a filluse-refreshed index does.
  *(Field lands with `ssa.py` in the next stretch.)*

### `ops.py` (≈ `ops.h`)
- The X-macro table was extracted **mechanically** from `ops.h` (regex over the source) and baked in as a literal
  table `OPS`; `O`/`J` are `IntEnum`s whose member order is verified against `OPS` at import. The C names `and`/`or`
  are Python keywords, so the members are `and_`/`or_` while `optab[...].name` keeps the C spelling (needed for
  lexing/printing).
- **Validation:** `test_ops_table_matches_c` compiles a small C dumper that `#include`s the *real* `ops.h` with
  dump-oriented `O/F/X/V` macro definitions, runs it, and diffs all 157 rows (argcls, all 10 flags, amd64 X-columns,
  rv64 V-column) against `OPS`. The table is now provably in sync with the source of truth, through an actual C
  compiler.

### `util.py` (≈ `util.c` + `main.c` globals)
- The deliberate module-global scratch state lives here, as planned: `insb` (the 2^20-slot instruction buffer; one
  shared zero-`Ins` fills unused slots, mirroring C's zero-initialized static array — slots are only ever written by
  whole-object reassignment), `curi` (an int cursor; backward `emit` decrements from `NINS`), the `typ` table
  (mutated in place only), the selected `Target` `T`, and the `debug` flag map.
- Value-copy fidelity rule implemented: anything moving from the scratch buffer into a block (`idup`, `add_ins`,
  `emiti`) copies the `Ins` (including its `arg` list). C copies structs by value there; sharing would corrupt.
- `iscmp`/`clsmerge` turned out-params into tuples; `igroup` works on index ranges; `runmatch` — the mgen matcher
  bytecode VM for amd64 isel — is translated opcode-for-opcode (pushsym/push/set/pop/switch/jump).
- The intern table is a dict+list (ids are opaque handles in C too); the lexer hash `h=c+17h` is kept (`strhash`)
  since keyword recognition... actually ended up a plain dict — see parser notes.

### `cfg.py` (≈ `cfg.c`)
- Complete: rpo (recursive postorder + renumber + unreachable-block unlinking), preds, CHK dominators, frontiers,
  `loopiter`/`fill_loop`, `fill_depth`/`lca`, `reaches`/`reachesnotvia`, `if_graph` (Optional-returning instead of
  out-params; the output-pointer swap trick translated as a swapped-tuple return), `simpl_jmp` (union-find), and
  `simpl_cfg` (jump threading with the local `_Jmp` snapshot array).
- `-1` on `Blk.id` is the C `-1u` dead/unvisited marker.
- parse↔cfg form a genuine dependency cycle (just like the C translation units): `parse.typecheck` needs
  `fill_preds`, `simpl_cfg`'s debug dump needs `print_fn`. Runtime handles module-object cycles fine; mypy did not —
  resolved with a function-local `from . import parse` at the two debug-dump sites (sanctioned: `PLC0415` is in the
  repo's ignore list).

### `parse.py` (≈ `parse.c`, the largest module)
- The lexer scans an in-memory string with a 1-char pushback, mirroring `fgetc`/`ungetc`; `getint` reproduces C's
  unsigned wraparound + `1+~n` negation; the `s_`/`d_` float scan reproduces `fscanf("_%f")` including inf/nan/hex
  floats (`float.fromhex`) and saturate-to-±inf on f32 overflow. Keyword recognition is a plain dict — C's offline
  perfect hash is an implementation detail with identical observable behavior (C strcmp-verifies after hashing
  anyway); the dict builder also checks the no-clash invariant `lexinit` asserts.
- **Tokens share their numeric space with ops exactly like C**: op keywords lex to their `O` value; parser-only
  tokens start at `NPUBOP`. `parseline`'s trick of `case Ovastart:`/`case Odbgloc:` inside a token switch ports
  directly because of this.
- C's pointer-to-slot append idioms (`Blk **blink`, `Phi **plink`) became "last node" variables with tiny append
  helpers — same semantics, no pointers-to-fields.
- `Dat` keeps union semantics: float data items are stored into `num` *as their bit patterns*, because `emitdat`
  reads `u.num` through the union in C. (The separate `flts`/`fltd` fields were dropped entirely.)
- The printers (`print_fn`/`print_ref`/`print_con`) match C's `printf` formats — `%f` ⇒ `:f` (6 decimals, same
  inf/nan spelling), `%+d` offsets, `%04x` for call descriptors, the special "class letter suffix" op list, and the
  `jmp` elision when the successor is the layout successor.
- `typecheck` is a full translation (class merging, phi-pred bitset matching, per-op argcls validation, jump arg
  checks) and runs on every parsed function, same as C.

## Testing posture so far

- `test_units.py`: bits/Ref/BSet behavior (including mutation-under-iteration), cmp-table spot checks, range
  predicates, and the **C-differential op table dump**.
- `test_roundtrip.py`: per-corpus-file **parser differential** against the reference binary (`-d P`), byte-for-byte.
  An idempotence (re-parse the dump) test was briefly added and removed on purpose: `print_fn` is a *debug* format
  containing internal ops (`par`, `retw`) — not re-parseable in C qbe either. The reference differential strictly
  subsumes it.
- A note for later stages: `qbe -d <flag>` interleaves dumps per function on stderr; the extraction helper for that
  is in place and will be generalized as more `-d` stages come online (`N`, `M`, `C`, `G`, ...).

## Friction log (things that bit, and their resolutions)

- **ruff/mypy vs. C idioms**: trailing `die(...)`/`err(...)` trips RET503 (ruff can't see cross-module `NoReturn`) —
  resolved per-site by restructuring to `check(...)+return` or `return err(...)` (NoReturn is a bottom type, mypy is
  happy). mypy's aggressive narrowing of module globals (`curb = None` ⇒ "unreachable" later) needed one explicit
  `ta.cast`.
- **E241 vs. aligned tables**: flake8 rejects column-aligned literal tables; the `OPS` rows are single-spaced.
- **`type`/`id` as field names are fine** under this config (probed before committing to C-style names) — that kept
  `con.type`, `sym.id`, `blk.id` readable instead of `type_` everywhere. `def`/`in` are keywords, so `Tmp.def_` and
  `Blk.in_` are the two unavoidable renames; `Dat.str_` avoids shadowing `str`.

## Next

Stage D per the plan: `ssa.py` (`fill_use` + SSA construction + `ssacheck`), `live.py`, then `main.py`'s progressive
pipeline driver so the `-d` differential layer can come online (`-d N`/`-d L` first), then the middle-end passes in
dependency order (`fold` → `alias` → `mem` → `copy` → `gvn` → `load` → `gcm` → `simpl`/`ifopt`).
