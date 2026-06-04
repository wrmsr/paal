# 04 — Log: The Whole Middle-End, Validated

*Covers: `abi`, `live`, `ssa`, `alias`, `load`, `mem`, `fold`, `copy`, `gvn`, `gcm`, `simpl`, `ifopt`, the common
emitter (`emit`), the full amd64 System V ABI (`amd64/sysv`), the amd64 target registry, and `main` (CLI + pipeline).
Ends with the middle-end differential suite green: 354/354 stage dumps matching the reference compiler.*

## Headline

`python -m pyqbe.main -d <stage> file.ssa` now runs qbe's **entire middle-end pipeline** — parse → elimsb → cfg →
use → promote → SSA → load elimination → slot coalescing → GVN → CFG simplification → GCM → if-conversion →
SysV ABI lowering → blit/div simplification — and the `-d M/N/C/G/K/A` stderr dumps are compared against the
reference C compiler **for every corpus file and every stage**: all 354 combinations match. (350 byte-for-byte; 4
files differ *only* in generated temp-name counters because the reference's back-end — which we haven't translated
yet — consumes `newtmp` counter values between functions. Structure is identical under counter normalization, and
the diff test flips to exact equality once the back-end lands.)

The first `-d N` (SSA construction) diff on `sum.ssa` was byte-identical on the first run, which is the foundation
layers paying off: most debugging this stretch was *lint-level*, not semantic.

## Notes per pass (what needed thought beyond transcription)

- **`ssa.py`** — `fill_use` stamps `Ins.iid` (per-block index), the port's replacement for C pointer order; it
  carries the same refresh discipline as C's def/use pointers (recomputed every `fill_use`). `add_use` reproduces
  the C vec-reuse trick (`nuse=0` without clearing) by writing at index `nuse`, since GVN zeroes `nuse` on kill and
  appends later. The rename stack dropped C's free-list (`Name`/`nnew`/`nfree`) — GC does that job.
- **`live.py`** — the `goto Again` fixpoint translates to a `while True` that always runs at least two sweeps,
  matching C's `chg=1` entry exactly. Register liveness flows through `BSet.t[0]` as planned.
- **`alias.py`/`load.py`** — the C cycle (alias uses `loadsz/storesz`; load uses `getalias/escapes/alias`) is kept,
  resolved with one deferred import on the alias side. `load._def`'s failure path replicates C's *rollback* by
  truncating `fn.tmp` and the insertion log (`del` slices) — the name counter keeps advancing, as in C. The
  insertion-log sort reproduces glibc-qsort-stable behavior for same-block phis via Python's stable `sort` with a
  phi-aware key.
- **`mem.py`** — `coalesce` needed the only two genuinely pointer-flavored translations: blit companions (`*(i+1)`)
  become explicit `(blit0, blit1)` pairs (or `iid+1` lookups in the cascade-kill, valid because `fill_use` runs just
  before and the pass only mutates in place), and the def-order check `t->def < ts->def` became an `iid` comparison.
  `_Slot` is `eq=False` — its self-referential union-find field would recurse under dataclass value-equality.
- **`fold.py`** — the exactness module. C-truncating division/remainder helpers, x86-style float→int conversion
  (the "integer indefinite" 0x8000... results, matching what the gcc-built reference does), f32 arithmetic computed
  in f64 then rounded (exact for `+ - * /` since binary64 carries ≥ 2p+2 bits of binary32), float-division-by-zero
  semantics done manually (Python raises where IEEE says ±inf/nan).
- **`gvn.py`** — the dedup table is a **faithful open-addressing replica** (same `c+17*h` hashes, same probe walk),
  not a dict: entries are live instructions whose contents can be mutated by later jump-arg propagation, and C's
  find-by-current-content semantics (plus `gvndup(i,0) == i` identity checks in `rebuildcfg`) can't be reproduced
  with insert-time dict keys. `_assoccon` folds on *copies* of the constants (C copies the structs; negcon mutates).
- **`gcm.py`** — faithful to a fault: `sinkref` emits the cloned instruction *before* rewriting the clone's args, so
  recursive sink results go unreferenced — exactly what the C does (the rewrites land on a by-value local). The
  dead clones are later swept by amd64 isel's dead-code check, and keeping the quirk keeps temp counters and
  instruction streams aligned with the reference.
- **`amd64/sysv.py`** — full SysV lowering including the vastart/vaarg block-splitting machinery. The `do { b =
  b->link ? : start } while` wrap-around block walk (process start last, skip split-marked blocks) translated to an
  explicit loop; the return-pad allocations accumulate in a list replayed in reverse (C's prepend-list iteration
  order) into the start block.
- **`main.py`** — pipeline order copied verbatim from `func()`; the back-end tail (`isel`→`emitfn`) is behind a
  per-target guard that `die`s for non-debug runs until those modules land. CLI flags mirror qbe (`-d`, `-o`, `-t`,
  `-t ?`).

## Validation built this stretch

`tests/test_diff.py`: parametrized over (corpus file × stage M/N/C/G/K/A), runs `python -m pyqbe.main -d <s>` and
the reference `qbe -d <s>` as subprocesses and compares stderr. 354 cases, ~45s. Plus the existing parser
differential and unit layers: 420 tests green, `make check` green.

Debugging story worth recording: the only middle-end divergence found by the suite was the temp-counter drift on 4
files (`ifc`, `isel2`, `vararg2`, `abi8`). Chasing it through `ifc.ssa` (whose dumps differ starting at `%v.25` vs
`%v.28` between *functions*) led to the realization that it wasn't a middle-end bug at all — the reference's
**back-end** allocates `isel`/`spill` temps for the *previous* function before the next one parses, and the global
name counter (faithfully global in the port, as in C) reflects that. Normalizing `.N` suffixes shows structural
equality everywhere. This is exactly the kind of cross-checking the staged differential oracle was built for.

## Next

Back-end: `spill.py` + `rega.py` (replacing the frontier placeholders), then amd64 `isel.py`/`emit.py` — at which
point `-d` equality goes exact, full assembly diffs activate, and the native compile-link-run layer
(`tools/test.sh` equivalent) lights up.
