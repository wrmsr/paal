# 01 — Investigation: How QBE Works

This document records a detailed reading of the entire `qbe` C codebase (the submodule at `./qbe`), with an eye
toward a faithful, near-1:1 Python translation. It covers the architecture, the central data structures, the pass
pipeline, the recurring idioms, the non-obvious algorithms, and — throughout — the implications each of these has for
the Python port.

QBE is a small optimizing compiler *backend*. It ingests a textual SSA-ish intermediate language (the "IL"), runs a
sequence of analyses and optimizations over it, performs target-specific instruction selection and register
allocation, and emits GNU-as assembly text for one of three architectures (amd64, arm64, rv64). It is deliberately
tiny: the core plus all three backends is ~16k lines of C. There are no external dependencies beyond libc.

## 1. Scope and size

Counting only what we are translating (everything except `minic/` and the OCaml tooling under `tools/mgen/`):

| Area      | Files | Lines |
|-----------|-------|-------|
| core      | `all.h ops.h util.c parse.c cfg.c mem.c ssa.c alias.c load.c copy.c fold.c gvn.c gcm.c simpl.c ifopt.c live.c spill.c rega.c emit.c abi.c main.c` | ~9,000 |
| amd64     | `all.h targ.c sysv.c winabi.c isel.c emit.c` | ~3,450 |
| arm64     | `all.h targ.c abi.c isel.c emit.c` | ~1,970 |
| rv64      | `all.h targ.c abi.c isel.c emit.c` | ~1,600 |

The README's directory map:
- `doc/` — documentation, including the authoritative IL spec `doc/il.txt`.
- `minic/` — an example C frontend (a yacc grammar). **Out of scope** (explicitly excluded).
- `tools/` — test driver (`test.sh`), fuzzers, and `mgen/` (an OCaml instruction-matcher generator). We translate the
  *output* of `mgen` as it appears in `amd64/isel.c`, not the generator itself.
- `test/` — ~80 `.ssa` test files plus a few `.qbe`. These drive our test strategy.

## 2. The big picture — `main.c`

`main()` parses CLI flags (`-d` debug, `-o` output, `-t` target, `-h` help), selects a `Target` from a static list
(`T_amd64_sysv`, `T_amd64_apple`, `T_amd64_win`, `T_arm64`, `T_arm64_apple`, `T_rv64`), and calls `parse()` on each
input file. `parse()` invokes three callbacks: `dbgfile` (for `.file` directives), `data` (for each data fragment),
and `func` (for each fully-parsed function).

`func()` is the heart — it runs the **entire optimization and lowering pipeline** on one `Fn`, in this fixed order:

```
T.abi0(fn)        # target pre-ABI (elimsb on most; apple_extsb on arm64-apple)
fillcfg           # rpo + preds + fix phis
filluse
promote           # mem.c: promote uniform stack slots to temps
filluse
ssa               # SSA construction (dominators, frontiers, phi insertion, renaming)
filluse
ssacheck
fillalias         # alias.c
loadopt           # load.c: load elimination
filluse
fillalias
coalesce          # mem.c: stack slot coalescing
filluse
filldom
ssacheck
gvn               # gvn.c: global value numbering (subsumes copy elim + folding)
fillcfg
simplcfg          # cfg.c: CFG simplification (jump threading, empty-block removal)
filluse
filldom
gcm               # gcm.c: global code motion + instruction scheduling + sinking
filluse
ssacheck
if (T.cansel) { ifconvert; fillcfg; filluse; filldom; ssacheck }   # ifopt.c (amd64 only)
T.abi1(fn)        # target ABI lowering (calls/params/returns/varargs)
simpl             # simpl.c: lower blits + div-by-pow2
fillcfg
filluse
T.isel(fn)        # target instruction selection
fillcfg
filllive          # liveness
fillloop
fillcost
spill             # spill.c
rega              # rega.c
fillcfg
simpljmp          # cfg.c: final jump simplification (adds a shared ret block)
fillcfg
# relink blocks in rpo order, then:
T.emitfn(fn, outf)
freeall()
```

The cadence of `fillcfg`/`filluse`/`filldom`/`ssacheck` between passes is essential: most passes *require* certain
invariants (rpo numbering, use lists, dominator tree, SSA) and *break* others. Each pass's header comment documents
what it "requires", "maintains", and "breaks". We must preserve this ordering exactly.

`data()` emits data definitions immediately (streaming); on `DEnd` it calls `freeall()`. `func()` likewise calls
`freeall()` at the end.

### Translation implication
The pipeline is a flat, deterministic sequence. In Python this becomes a `compile_fn(fn)`-style driver. `T` (the global
target) governs which abi0/abi1/isel/emitfn run and supplies register descriptions and callbacks. We keep the same
ordering verbatim — it is the contract the passes rely on.

## 3. Central data structures (`all.h`)

The whole compiler is built around a handful of structs. These map to the per-package `types.py`.

### `Ref` — the universal operand (a packed 32-bit value)
```c
struct Ref { uint type:3; uint val:29; };
```
A `Ref` is a tagged 29-bit payload. The tag (`type`) is one of: `RTmp` (temporary OR machine register — registers are
temporaries with index `< Tmp0`), `RCon` (constant table index), `RInt` (small signed immediate, 29-bit), `RType`
(aggregate-type table index), `RSlot` (stack slot, signed), `RCall` (ABI-encoded call descriptor), `RMem` (addressing
mode table index). Constructors are macros: `TMP(x)`, `CON(x)`, `SLOT(x)`, `TYPE(x)`, `CALL(x)`, `MEM(x)`, `INT(x)`.
Sentinels: `R = {RTmp,0}` ("no ref"), `UNDEF = {RCon,0}`, `CON_Z = {RCon,1}`.

Key helpers: `req(a,b)` (field equality), `rtype(r)` (returns `-1` for `R`, else the tag), `rsval(r)` (sign-extends the
29-bit val — used for `RSlot`/`RInt`), `isreg(r)` (`RTmp` with `val < Tmp0`).

**This is the single most pervasive type in the codebase.** It is created by the million, compared constantly, and
used as a hash key in GVN. The 29-bit field width matters: `SLOT`/`INT` mask with `& 0x1fffffff` and rely on
`rsval`'s sign extension from bit 28.

#### Translation implication
`Ref` becomes a small immutable value type. We model it as a frozen, slotted dataclass with `type` and `val` fields and
masking in construction (mirroring the bitfields exactly so equality/hash match C). `req` → `==`; `rtype`/`rsval`/
`isreg` become free functions or helpers. Because it is immutable, Python's by-reference sharing is harmless and
hashing is free. The sign-extension and 29-bit masking must be replicated precisely.

### `Ins` — a three-address instruction
```c
struct Ins { uint op:30; uint cls:2; Ref to; Ref arg[2]; };
```
`op` is an `enum O`, `cls` the result class (`Kw/Kl/Ks/Kd`), `to` the destination, `arg[0..1]` the operands. Mutated in
place constantly (`i->op = Onop`, `i->arg[0] = ...`) and copied by value (`*curi = *i`).

#### Translation implication
A mutable slotted class. Crucially, **`Ins` is copied by value in C** (`memmove`, struct assignment). In Python we must
replicate value semantics where C relies on them — see §6 on the instruction buffer. `Ins.copy()` must deep-copy the
`arg` list.

### `Blk` — a basic block
Holds: `phi` (linked list of `Phi`), `ins`/`nins` (instruction array), `jmp` (`{type, arg}`), `s1`/`s2` (successors),
`link` (the *layout* order, a linked list threading all blocks), `id` (rpo index, also reused as a transient marker —
`-1u`), `idom`/`dom`/`dlink` (dominator tree), `fron`/`nfron` (dominance frontier), `pred`/`npred`, the liveness sets
`in`/`out`/`gen` (`BSet`), `nlive[2]`, `loop` (loop weight), `visit`, `name`, `depth`.

#### Translation implication
A mutable class with object-reference links (`s1`, `idom`, `link`, etc.). The `link` field forms the iteration list
(`for (b=fn->start; b; b=b->link)`) → in Python this becomes following `.link` until `None`. The `id` field doubles as
a scratch marker in several passes (`fillrpo`, `simplcfg`, `gvn.rebuildcfg`) — we keep that overloading. Blocks are
heap-allocated and freely cross-referenced; Python object identity replaces pointer identity.

### `Phi` — an SSA phi node
`{to, cls, narg, arg[], blk[], link, visit}`. `arg[n]` is the value coming from predecessor `blk[n]`. Forms a linked
list per block via `link`. `visit` is scratch (used by copy/load/gvn).

### `Tmp` — a temporary
`{name, def, use[], ndef, nuse, bid, cost, slot, cls, hint{r,w,m}, phi, alias, width, visit, gcmbid}`. `def` points to
the defining `Ins`; `use` is the use list. `slot` = -1 unless spilled/stack-allocated. `cls` is its base class.
`hint` drives register allocation. `phi` chains phi-connected temps (union-find via `phicls`). `alias` is the
alias-analysis result. `width` records sub-word definition width (`WFull`, `Wsb`...`Wuw`). `visit`/`gcmbid` are
pass scratch.

### `Con` — a constant
`{type (CUndef/CBits/CAddr), sym, bits{i/d/s}, flt}`. `CAddr` constants carry a `Sym` (symbol id + type:
`SGlo/SThr/SExt/SExtThr`). `flt` marks float printing (1=single, 2=double). `bits` is a union read as int64/double/
float.

#### Translation implication
`Con` carries a C union (`int64`, `double`, `float`). In Python we store the raw 64-bit integer payload and reinterpret
via `struct.pack/unpack` when float semantics are needed (folding, emission). This matters because QBE treats
constants as untyped 64-bit blobs and only the context decides interpretation.

### `Fn` — a function
`{start, tmp[], con[], mem[], ntmp/ncon/nmem, nblk, retty, retr, rpo[], reg, slot, salign, vararg, dynalloc, leaf,
name, lnk}`. `tmp[0..Tmp0)` are the machine registers (pre-seeded by the parser); user temps start at `Tmp0`. `con[0]`
is UNDEF-bits, `con[1]` is the constant 0. `rpo[]` is the reverse-postorder block array indexed by `Blk.id`.

### `Typ` — an aggregate type
`{name, isdark, isunion, align, size, nunion, fields}`. `fields` is `(*fields)[NField+1]` — an array (one per union
variant) of field arrays terminated by `FEnd`. Each `Field` is `{type (FEnd/Fb/Fh/Fw/Fl/Fs/Fd/FPad/FTyp), len}`. For
`FTyp`, `len` is an index into the global `typ[]` table.

### `Dat` — a data fragment (streamed)
`{type (DStart/DEnd/DB/DH/DW/DL/DZ), name, lnk, u, isref, isstr}`. The parser emits a `DStart`, a sequence of
field `Dat`s, and a `DEnd` for each `data` definition; the backend's `emitdat` consumes them statefully.

### `Target` — the backend descriptor
A struct of register info (`gpr0/ngpr/fpr0/nfpr/rglob/nrglob/rsave/nrsave`) and function pointers
(`retregs/argregs/memargs/abi0/abi1/isel/emitfn/emitfin`), plus `name`, `apple`/`windows` flags, `asloc`/`assym`
(assembler symbol prefixes), and `cansel` (whether if-conversion runs).

#### Translation implication
`Target` becomes a frozen dataclass holding callables. Each backend module constructs its `Target` instance(s).
`T` is the currently-selected target (effectively a global, set once per run).

### `BSet` — a bitset over temp/register indices
`{nt, t[]}` — `nt` 64-bit words. Bit `e` lives in word `e/64`, bit `e%64`. Operations: `bsset/bsclr/bshas/bszero/
bscount/bscopy/bsunion/bsinter/bsdiff/bsequal/bsiter`. `bsiter(bs,&i)` finds the next set bit `>= i` (ascending). The
**low word `t[0]` doubles as a register bitmap**: registers are indices `0..63`, so `b->out->t[0] |= T.rglob` and
`v->t[0] == T.rglob` perform raw register-set arithmetic on the same structure used for temp liveness. This coupling
appears throughout `live.c`, `spill.c`, `rega.c`.

#### Translation implication
A bitset is a legitimately distinct data structure (not "rolling our own list/dict/set"). We implement `BSet` as a
class backed by a Python list of 64-bit ints, masking to 64 bits on mutation so `bs.t[0]` keeps working as a register
bitmap. We give it Pythonic methods and `__iter__` / an `iter_from(start)` generator to reproduce the
`for(t=Tmp0; bsiter(...); t++)` idiom. Using a plain `set[int]` would lose the `t[0]`-as-register-bitmap coupling and
the precise ascending-iteration contract, so we keep the word-based representation.

## 4. The operation table (`ops.h`) — X-macros

`ops.h` is a classic X-macro file. It defines, per operation, a row:
```c
O(name, T(argcls...), F(canfold, hasid, idval, commutes, assoc, idemp, cmpeqwl, cmplgtewl, eqval, pinned))
  X(nmem, zflag, lflag)   /* amd64-specific */
  V(imm)                  /* rv64-specific  */
```
`T(a,b,c,d, e,f,g,h)` expands to a 2×4 table `argcls[arg][cls]` giving the required class of each argument for each
result class (`Kw/Kl/Ks/Kd`); `x` means "no operand", `e` means "erroneous/invalid in this class". The file is
`#include`d several times with different `O`/`X`/`V`/`F`/`T` definitions to generate: the `enum O` (in `all.h`), the
`optab[]` (in `parse.c`), the amd64 `amd64_op[]` (in `amd64/targ.c`), and the rv64 `rv64_op[]` (in `rv64/targ.c`).

The op ordering is load-bearing: dozens of range checks rely on it (`isstore`, `isload`, `isalloc`, `isext`, `ispar`,
`isarg`, `iscmp`, `Ocmpw..Ocmpw1`, `Oalloc..Oalloc1`, `Oflag..Oflag1`, `Oxsel..Oxsel1`, and arithmetic like
`Oargsb+(k-Ksb)`, `Oextsb+(i->op-Oloadsb)`). `NPubOp = Onop` separates public IL ops from internal ones.

#### Translation implication
We transcribe `ops.h` once into a single Python data table (`ops.py`) — a list of rows in the exact source order.
From it we *derive* the `O` IntEnum (so `O.add`, `O.call` etc. retain names for debugging and `printfn`), the core
`optab` (list of `Op` dataclasses), and the per-arch op-info tables. IntEnum is the right choice for `O`/`J` because
they are large, named, used in `printfn`, and still participate in the integer arithmetic and range checks QBE relies
on. The class codes (`K*`), ref-types (`R*`), comparison codes, etc. stay as plain module-level int constants because
they are tiny and heavily bit-twiddled.

## 5. The parser/printer (`parse.c`)

- **Lexer**: a hand-written character lexer over a `FILE*`. Keywords are recognized via a *perfect hash*: `lexh[]` is a
  table indexed by `hash(s)*K >> M` with magic constants `K=11183273`, `M=23` (found offline by `tools/lexh.c`). The
  op names double as keywords (folded into `kwmap` from `optab`). Floats are read with `fscanf("_%f"/"_%lf")` after a
  leading `s`/`d`. Integers via a custom `getint`. Strings keep their quotes.
- **Parser**: recursive-descent producing `Fn`/`Dat`/`Typ`. Temps are interned per-function via an open-addressing
  hash `tmph`. Blocks via `blkh` (chained hash on name). Phis/instructions are appended to the global `insb` scratch
  and `idup`'d into the current block at block close. Jump fall-through is synthesized (`@a` followed by `@b` inserts
  `jmp @b`). `parserefl` parses parameter/argument lists, expanding sub-word/aggregate/env/variadic markers into the
  internal `Opar*/Oarg*/Oarge/Oargv/Oargc/Oparc` ops. `blit` parses into `Oblit0`+`Oblit1` pairs. The global
  string-interning table (`intern`/`str`) backs symbol ids.
- **Typecheck** (`typecheck`): after parsing a function, verifies temp class consistency (`clsmerge`), phi
  predecessor matching, per-op argument classes (`optab[].argcls`), and jump argument types. Emits `err()` (fatal).
- **Printer** (`printfn`/`printref`/`printcon`): the textual dump used by `-d` debug output and the round-trip tests.
  Prints registers as `Rn`, slots as `Sn`, mem as `[...]`. This is also our primary near-term oracle: parse → print
  must round-trip, and `-d` dumps must match QBE's at each stage.

#### Translation implication
The lexer needs the same `hash()` (a simple `h = c + 17*h` rolling hash over bytes) and the same magic-hash keyword
table — we replicate `lexinit()` exactly so token disambiguation is identical. Interning maps to a `dict[str,int]` +
list. The temp/block hashes can become plain Python dicts (they are just name→object maps; this is the "use real
dicts" case). `printfn` must match QBE byte-for-byte to enable the `-d` differential tests.

## 6. The instruction buffer and "memory management" idioms (`util.c`)

This is the most important idiom to get right.

- **`insb[NIns]` + `curi`**: a single global scratch array of `Ins` (NIns = 2^20) and a cursor. Two usage modes:
  1. *Forward*: `curi = insb; ...; *curi++ = ins; ...; idup(b, insb, curi-insb)` (the parser).
  2. *Backward*: `curi = &insb[NIns]; emit(...) does *--curi = ins; ...; idup(b, curi, &insb[NIns]-curi)` (isel, abi,
     spill, rega, simpl, gcm-sink). Backward emission means passes write instructions in reverse, which is natural
     when lowering one instruction into several.
- **`emit(op,k,to,a0,a1)`** writes one `Ins` backward into `insb`; **`emiti(i)`** emits a copy of an existing `Ins`.
- **`idup(b, src, n)`** = `vgrow(&b->ins, n); icpy(b->ins, src, n); b->nins = n` — replaces a block's instructions with
  copies of `n` instructions from `src`.
- **`addins`/`addbins`** append (forward) with `Onop` filtering.
- **Pools**: `alloc()` bump-allocates from a pool freed wholesale by `freeall()` at end-of-function; `emalloc` is
  permanent (`PHeap`). `vnew/vgrow/vfree` implement geometric-growth vectors carrying a magic word and pool tag.

#### Translation implication — this is the crux
- Python has GC, so the pools collapse: `alloc` → just construct objects; `emalloc`/`PHeap` → also just construct;
  `freeall` → effectively a no-op (drop references). `vnew/vgrow` → Python `list`s (append/extend); the magic-word and
  pool machinery disappear. Many of QBE's realloc-invalidation hazards simply *vanish* because Python "pointers" are
  object references that survive list growth.
- The `insb`/`curi` scratch buffer is genuinely shared global state used across many modules, so we keep it as
  module-level state in the `util` module, with `curi` as an **integer index** (mirroring pointer arithmetic:
  `curi = NIns` is empty, `emit` does `curi -= 1; insb[curi] = ...`, count emitted = `NIns - curi`, copy-out =
  `insb[curi:NIns]`). `insb` is a lazily-allocated list of `NIns` slots. This is a deliberate, documented deviation
  from "avoid global mutable state": threading a context object through every pass signature would destroy the 1:1
  correspondence the project requires. The buffer's single-threaded, one-function-at-a-time use makes this safe.
- **Value-copy fidelity**: wherever C copies `Ins` structs by value out of the scratch buffer into a block
  (`idup`/`icpy`/`addins`/`emiti`), the Python code must copy the `Ins` object (and its `arg` list), because the
  scratch buffer is reused. Pointers QBE keeps into block instruction arrays (`Tmp.def`, `Use.u.ins`, the GVN hash
  table) are always refreshed by a subsequent `filluse`, so the change of object identity across `idup` is harmless —
  exactly as in C, where those pointers are re-derived after structural edits.

## 7. The analysis/optimization passes

### CFG (`cfg.c`)
`fillrpo` (recursive postorder honoring loop ordering, then renumber to rpo, prune unreachable blocks), `fillpreds`,
`fixphis` (drop phi args from pruned/non-predecessor blocks). `filldom` (Cooper-Harvey-Kennedy iterative dominators
using rpo), `sdom`/`dom`, `fillfron` (dominance frontiers), `filldepth` (dom-tree depth), `lca`, `fillloop`
(loop nesting weight via `loopiter`/`loopmark` — each loop multiplies a block's `loop` by 10), `simpljmp` (final pass:
collapse empty `jmp`-only blocks via union-find, add a shared `ret` block), `reaches`/`reachesnotvia` (DFS
reachability, used by GVN), `ifgraph` (recognize if-then[-else] diamond shapes for ifopt), `simplcfg` (jump threading,
merging single-pred blocks, collapsing redundant `jnz`).

### Liveness (`live.c`)
Standard backward dataflow to a fixpoint over rpo. `in`/`out`/`gen` bitsets. Tracks `nlive[2]` (max simultaneous live
gpr/fpr) for spill heuristics. Handles call clobbers specially via `T.retregs`/`T.argregs`/`T.nrsave` and folds the
global-register bitmap into `t[0]`. `liveon(v,b,s)` computes the live-in of edge `b→s` accounting for phis.

### SSA construction (`ssa.c`)
`filluse` fills def/use/width/phi/cls for every temp. `phiins` inserts phis using dominance frontiers and liveness (the
classic algorithm with a worklist). `renblk` renames via a dominator-tree DFS with per-temp name stacks (`Name`
freelist). `ssacheck` verifies SSA invariants. `phicls` is union-find over phi-connected temps.

### Alias analysis (`alias.c`)
`fillalias` classifies each temp's pointer provenance: `ALoc` (stack local), `AEsc` (escaped local), `ACon`/`ASym`
(constant/symbol), `AUnk` (unknown). Tracks base+offset. `alias(p,sp,q,sq)` returns `NoAlias/MayAlias/MustAlias` plus a
delta. `escapes` and `esc` propagate escape. Stack-slot masks (`u.loc.m`) record which bytes are touched. This feeds
load-elimination and slot coalescing.

### Load optimization (`load.c`)
The most intricate analysis. For each load, `def()` walks backward (and across the CFG, inserting phis as needed)
trying to satisfy the loaded slice from prior stores/loads — splitting masks, shifting, casting, OR-ing partial
results. Builds an *insertion log* (`ilog`) of new instructions/phis, sorts it, then splices results back into the
blocks. Helpers `loadsz`/`storesz`, `mask`/`cast`, `rebase`/`killsl`. Heavy use of byte masks (`MASK(w)`).

### Memory (`mem.c`)
`promote` turns uniform single-def stack slots (`alloc`) into temporaries (loads→copies/casts/exts, stores→copies).
`coalesce` does a one-pass liveness over stack slots, kills dead stores, kills empty-range slots (cascading), and
fuses non-overlapping slots by decreasing size (`scmp`/`qsort`), then rewrites references and fixes overlapping blits.

### Folding (`fold.c`)
`foldint`/`foldflt` constant-fold one operation (all arithmetic, comparisons, conversions, casts; handles `CAddr`
operands for add/sub/cast). `foldref` is the GVN entry point. Note: in this QBE version folding is *not* a standalone
pass — it is a helper consumed by GVN.

### GVN (`gvn.c`)
Global value numbering, which **subsumes copy elimination and constant folding**. For each instruction in rpo:
`normins` (canonicalize: truncate constants, order commutative args), `assoccon` (reassociate constant add/sub),
`copyref` (from `copy.c` — detect copies, identities, redundant masks/extensions), `foldref` (constant fold), then a
hash-table dedup (`gvndup`, linear probing). Phis are deduped (`dedupphi`/`phicopyref`). Jumps are simplified
(`dedupjmp`) using dominating-branch value inference (`zeroval`, `cmpeqz`, `branchdom`, `propjnz0`). `rebuildcfg`
re-runs the CFG and rescues still-needed instructions from now-dead blocks into `start`. `con01[]` holds the refs for
0 and 1.

### Copy helpers (`copy.c`)
Not a standalone pass anymore — exports `copyref`/`phicopyref` (used by GVN) and `narrowpars` (insert early
`extub`/`extuh` for narrowly-used loop params). Uses forward (`usewidthle`) and backward (`defwidthle`) bit-width
analyses with the `visit` bit on phis.

### GCM (`gcm.c`)
Global code motion. `schedearly`/`schedlate` compute, for each value, the earliest (dominator-constrained) and latest
(use-constrained) legal block, then `bestbid` picks the shallowest-loop block between them. `gcmmove` relocates
instructions; `sink` re-distributes cheap ops to point-of-use to cut register pressure; `schedblk` topologically
orders instructions within each block (`schedins` honoring `igroup` instruction groups). Dead pinned-but-eliminable
instructions (loads/allocs/divs) are removed when unused.

### simpl/ifopt
`simpl` lowers `blit` into load/store sequences (`Oblit0`/`Oblit1` → real loads/stores, forward or backward depending
on overlap) and turns `udiv`/`urem` by powers of two into shifts/masks. `ifconvert` (amd64 only, `T.cansel`) replaces
small if-then[-else] diamonds with `sel` (conditional-move) instructions via `ifgraph`/`okgraph`/`convert`.

#### Translation implication for all passes
These are pure algorithms over the data structures. The translation is mechanical *given* faithful data structures and
the `insb`/`curi`/`emit` machinery. The bit-twiddling (masks, `KWIDE`/`KBASE`, sign extension, 32/64-bit wraparound)
must be reproduced exactly with explicit masking, because Python ints are unbounded. `qsort` calls become
`list.sort(key=...)` with care to reproduce the comparator's ordering (some comparators are not simple key functions —
e.g. `scmp` sorts by size desc then range; `icmp` is multi-key; these become `functools.cmp_to_key`). The recursive
DFS routines (`porec`, `renblk`, `reachrec`, `schedins`) need Python's recursion limit raised for large inputs.

## 8. Register allocation backend

### Spilling (`spill.c`)
`fillcost` computes per-temp spill costs (uses × loop weight). `spill` walks blocks in reverse-rpo, maintaining the set
of temps that must be in registers, `limit`/`limit2` evict the cheapest temps to stack slots when register pressure
exceeds `T.ngpr`/`T.nfpr`, inserting reloads (`reloads`) and stores (`store`). Parallel-move copy blocks from calls are
handled by `dopm`. Slot allocation (`slot`) packs 4/8-byte slots. Replaces `in`/`out` liveness with "must be in
registers at block borders".

### Register assignment (`rega.c`)
Assigns physical registers. `RMap` maps temp↔register. Blocks are processed in a loop-nest order (`carve`). `doblk`
walks instructions backward, freeing/allocating registers (`rfree`/`ralloc`/`ralloctry`) with hint propagation
(`sethint`/`hint`). Parallel moves at edges are resolved into copy/swap chains (`pmadd`/`pmgen`/`pmrec` — a classic
parallel-move-with-cycles algorithm using swaps). New blocks are inserted on edges to carry edge copies.

#### Translation implication
`RMap` has fixed-size arrays `t[Tmp0]`/`r[Tmp0]`/`w[Tmp0]` and a `BSet b`. We keep these as Python lists of length
`Tmp0` plus a `BSet`. `rcopy` must deep-copy them. The parallel-move recursion (`pmrec`) and the cycle detection are
delicate; we translate them line-for-line.

## 9. Emission (`emit.c` + per-arch `emit.c`)

Common `emit.c`: linkage directives (`emitlnk`/`emitfnlnk`), data emission (`emitdat`, a small state machine over
`Dat` fragments tracking trailing zero runs → `.bss`/`.comm`/`.fill`), the float-constant stash (`stashbits`/
`emitfin` → `.rodata`/macho/PE literal sections), and dwarf `.file`/`.loc` (`emitdbgfile`/`emitdbgloc`).

Per-arch `emit.c`: a table `omap[]` of `{op, cls, fmt}` where `fmt` is a printf-like template with custom escapes
(`%k` class suffix, `%0/%1/%=` operands, `%L/%W/%H/%B/%S/%D` sized operands, `%M` memory). `emitf` interprets the
template; `emitins` dispatches per-op with many special cases (3-address→2-address conversion via leading `+`/`-`,
multiply/sub/div/neg/copy/addr/call/salloc/swap quirks, conditional moves). `emitfn` writes the prologue (frame setup,
callee-save spills, varargs save area), each block's instructions and jump, and the epilogue. Frame layout differs per
arch (and per sysv/win/apple).

#### Translation implication
`omap` becomes a Python list of tuples; `emitf` becomes a small string interpreter writing to a file-like object. The
`printf` format specifiers (`%d`, `%PRId64`, `%+d`, `%f`, `%x`) map to Python `%`/f-strings/`format` — float printing
in particular (`%f`, `%lf`) must match C's `printf` formatting for the `.ssa` tests' floating output to compare equal.
Output goes to a text stream (we'll use a writable file object / `io.StringIO`).

## 10. Targets

- **amd64** (`amd64/`): the most complete. `targ.c` defines `T_amd64_sysv/_apple/_win` sharing `AMD64_COMMON`.
  `sysv.c` is the System V ABI (argument classification into INTEGER/SSE eightbytes, struct splitting, return-pad
  allocation, varargs `selvastart`/`selvaarg` with the register-save area). `winabi.c` is the Windows x64 ABI (written
  in a noticeably different, Google-ish C style — 4 register slots, by-pointer large structs, shadow space, float→int
  register duplication for varargs). `isel.c` includes the **mgen-generated addressing-mode matcher** (a small
  bytecode interpreter `runmatch` driven by tables `match[]`/`matcher[]`/`Oaddtbl`, with `anumber`/`amatch`/`adisp`)
  plus `sel`/`selcmp`/`seljmp`/`selsel` and the complex `fixarg` constant/addressing fixups. `cansel = 1`.
- **arm64** (`arm64/`): `T_arm64`/`T_arm64_apple`. AAPCS ABI (`abi.c`) with HFA detection (`isfloatv`), the apple
  variant's sub-word extension pass (`apple_extsb`) and apple-specific varargs. `isel.c` with `arm64_logimm` (logical
  immediate encoding), `imm` classification, `selcmp`/`seljmp`. `emit.c` with the load-address sequences (`loadaddr`),
  constant materialization (`loadcon`), and the AArch64 frame layout.
- **rv64** (`rv64/`): `T_rv64`. The RISC-V LP64D ABI (`abi.c`) with float-struct flattening (`fpstruct`), the
  `Cfpint`/`Cstk1`/`Cstk2`/`Cptr` argument classes. `isel.c` lowering comparisons into RISC-V primitives
  (`slt`/`sltu`/`seqz`/`snez` + xor tricks), `fixarg` with sign-extension for `w`-used `l` temps. `emit.c` with
  `li`/`la` constant materialization and the RISC-V frame layout.

#### Translation implication
Each arch is a Python subpackage mirroring the C directory (`pyqbe/amd64/`, `pyqbe/arm64/`, `pyqbe/rv64/`) with the
same file split. The per-arch `all.h` register enums become module constants. The mgen tables in `amd64/isel.py` are
transcribed verbatim (raw `bytes`/lists). The `Target` instances are constructed in each `targ.py`.

## 11. Testing strategy (`tools/test.sh`)

Each `test/*.ssa` file optionally embeds, in comments, a C `driver` and an expected `output`, delimited by
`# >>> driver` / `# <<<` and `# >>> output` / `# <<<`. The harness:
1. runs `qbe -o out.s test.ssa` (target-selected);
2. extracts the driver `.c` and expected output;
3. compiles `driver.c + out.s` with `cc` (cross-compiler + qemu for non-native arches);
4. runs the executable (passing `a b c` argv); compares stdout to expected output, else checks exit code 0.

Files beginning with `_` are excluded (`test/[!_]*.ssa`). A first-line `# skip ... TARGET` directive skips a test on a
target.

#### Translation implication
We reproduce this in pytest. For the **native** architecture (here amd64 sysv on x86-64 Linux) we can compile + run
directly with the system `cc` — this is the highest-value, mock-free integration test ("actually exercise the
machinery"). For non-native arches we attempt cross-`cc`+`qemu` and *skip* gracefully when toolchains are absent
(mirroring `test.sh`'s exit-77 behavior), so the suite stays green on a bare box while still exercising those backends
when tooling exists. We additionally get strong coverage for free by **differential testing against the reference
`qbe` binary**: build the C `qbe` from the submodule at test time (compiled per-run, not as a repo build step, per the
brief) and diff our emitted assembly / `-d` stage dumps against it for every `.ssa` file and every target. This
exercises arm64/rv64 code paths even without cross-toolchains. No mocks, no patches — real compilation, real
assembly diffs, real execution.

## 12. Idioms inventory (cheat-sheet for the port)

- **Linked-list iteration**: `for (b=fn->start; b; b=b->link)` → `b = fn.start; while b is not None: ...; b = b.link`.
- **`-1u` sentinel on `Blk.id`/`Tmp.bid`/`gcmbid`**: use a `NOBID`/`-1` constant; `id == -1u` checks.
- **Backward instruction emission** + `idup`: the §6 buffer.
- **`igroup`**: groups of instructions that must move together (blit pairs, par/arg runs, call+args, sel runs).
- **`req(r, R)`** everywhere: `r == R`.
- **Bit tricks**: `KWIDE(k)=k&1`, `KBASE(k)=k>>1`, `BIT(n)=1<<n`, `(x+a-1)&-a` alignment, sign extension, `& 0xffffffff`
  for word truncation. All need explicit masking in Python.
- **`(Blk*[]){a, b, 0}` successor arrays**: iterate `[b.s1, b.s2]` skipping `None`/duplicates as the code does.
- **`switch` with fallthrough and computed `goto`** (e.g. `case_Oload:`): translate to `if/elif` chains, helper
  functions, or careful structuring; the `fixarg`/`sel`/`emitins` dispatchers need attention.
- **C unions** (`Con.bits`, `Dat.u`, `Alias.u`): represent with explicit fields + reinterpretation helpers.
- **`qsort` with C comparators**: `functools.cmp_to_key`, preserving the exact comparison (including tie-break order;
  note QBE's comparators are not all stable-friendly, but the algorithms tolerate it).
- **printf formatting**: must match C for float/int output where tests compare text.

## 13. Risk assessment — what will be easy vs. hard

**Straightforward** (mechanical, low risk): `ops` table, `util` (BSet/intern/emit), `cfg`, `live`, `fold`, `simpl`,
`ifopt`, `abi.c` (elimsb), `targ.c` files, `emit.c` data/linkage, the per-arch `emit.c` table interpreters, most of
`spill`/`rega` (long but rote).

**Moderate**: the parser/printer (lexer hash, format fidelity), `ssa` (recursion + freelist + worklists), `alias`,
`gcm`, `gvn` (many interacting helpers), `mem.coalesce`.

**Hard / highest-attention**:
- `load.c` `def()` — the recursive, CFG-crossing, mask/shift/cast load resolver with the insertion log. Densest logic
  in the codebase.
- `amd64/isel.c` — the mgen bytecode matcher (`runmatch` + tables) and the layered `fixarg`/`sel`/`selsel`/`seljmp`
  with addressing-mode synthesis; plus `amd64/sysv.c` and especially `winabi.c` ABI lowering with their block
  splitting for varargs.
- Exact reproduction of integer wraparound / float bit semantics in `fold` and constant emission.
- Matching the reference compiler's assembly *byte-for-byte* (for differential tests) — achievable because the
  algorithms are deterministic, but it forces format-fidelity discipline (register names, immediates, label numbering
  `id0`, the `.p2align`/`endbr64`/frame-size computations).

**Validation backbone**: the parse→print round-trip first (no codegen needed), then `-d` stage-dump differential
tests against the reference `qbe` (catches divergence at the *earliest* pass), then full compile-link-run on the
native target, then cross-arch under qemu when available. This staged oracle lets us localize bugs to a specific pass.
