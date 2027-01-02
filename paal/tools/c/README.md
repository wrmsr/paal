# `paal.tools.c` — Pure-Python C11 + GNU C Compiler & Linker on `paal.qbe` / `paal.asm`

`paal.tools.c` is a modular, pure-Python C11 + GNU C compiler and pure-Python ELF64 / Mach-O linker built on top of `paal.qbe`
and `paal.asm`. It compiles C translation units directly to relocatable objects (`.o`), static archives (`.a`),
shared libraries (`.so` / `.dylib`), and executables without shelling out to any external preprocessor, compiler,
assembler, or linker during compilation or linking.

The sole opt-in host-toolchain interaction is `paal.tools.c.probe.HostToolchainProber` (CLI: `python -m paal.tools.c probe`), which
discovers distro/SDK include and library paths once and serializes them into a portable `PlatformBundle` (`.json` or
`.zip` with an overlaid virtual filesystem) to avoid hardcoding OS- or Xcode-version-specific paths.

## Pipeline & Architecture

```
C Source + Headers (VirtualFs: HostFs / DictFs / ZipFs / OverlayFs)
  │
  ▼  paal/tools/c/preprocess/       Preprocessor ABC (`NativePreprocessor` — in-house pure-Python, zero third-party deps)
  ▼  paal/tools/c/parsing/          Native pure-Python C11+GNU recursive-descent lexer & parser (`TranslationUnit`)
  ▼  paal/tools/c/types/            LP64 type system, record/union/bitfield/anonymous-member layout, promotions
  ▼  paal/tools/c/frontend/         Decomposed AST -> typed C-IR lowering (`decls`, `inits`, `stmts`, `exprs`, `builtins`)
  ▼  paal/tools/c/ir/               Typed SSA C-IR + structural verifier + optimization passes:
  │                        `DeadGlobalStripPass` -> `InlinePass` -> `ConstantFoldingPass`
  │                        -> `SimplifyCfgPass` -> `DeadCodeElimPass` -> `DeadGlobalStripPass`
  ▼  paal/tools/c/backend/          Direct `paal.qbe.il.Record` emission (no text round-trip) -> `paal.qbe` -> `paal.asm.Module`
  ▼  paal/tools/c/link/             Pure-Python ELF64 (`ElfLinker`) & Darwin Mach-O 64-bit (`MachoLinker`) linkers
```

### Package Layout

| Subpackage / Module | Responsibility |
| --- | --- |
| `paal/tools/c/targets.py` | Target ABI specs (`amd64-linux`, `arm64-linux`, `amd64-darwin`, `arm64-darwin`) |
| `paal/tools/c/configs.py` | Decomposed, JSON/zip-serializable `PreprocessConfig`, `OptimizeConfig`, `CompileConfig`, `LinkConfig`, `PlatformBundle` |
| `paal/tools/c/vfs.py` | `VirtualFs` ABC + `HostFs`, `DictFs`, `ZipFs`, `OverlayFs` |
| `paal/tools/c/probe.py` | Opt-in host toolchain prober producing a `PlatformBundle` |
| `paal/tools/c/builtins/headers.py` | Freestanding C11 headers (`<stdarg.h>`, `<stddef.h>`, `<stdbool.h>`, `<stdint.h>`, `<limits.h>`, `<float.h>`, `<stdalign.h>`, `<stdnoreturn.h>`, `<stdckdint.h>`, `<inttypes.h>`, `<stdatomic.h>`) |
| `paal/tools/c/preprocess/` | `Preprocessor` ABC + in-house pure-Python C11+GNU `NativePreprocessor` (`native/{pptok,ppexpr,expand,driver}`) |
| `paal/tools/c/parsing/` | Native C11+GNU lexer, spans, AST dataclasses, and decomposed `decls`/`stmts`/`exprs` recursive-descent parser |
| `paal/tools/c/types/` | Canonical `CType` hierarchy (incl. `_Atomic`/`volatile` qualifiers) and SysV/AAPCS64 `LayoutCalculator` |
| `paal/tools/c/frontend/` | `ConstExprEvaluator`, `TypeResolver`, `TypeConverter`, `FunctionIrBuilder`, and `lowering/{state,decls,inits,stmts,exprs,builtins,driver}` |
| `paal/tools/c/ir/` | Mid-level typed C-IR ops (incl. atomics & `DynAlloca`), printer, `IrVerifier`, and `passes/{inline,fold,cfg,dce,strip}` |
| `paal/tools/c/backend/` | `CodeGenerator` ABC, `IrToQbeLowerer` (incl. O(log N) binary-search `switch` & 1/2/4/8B atomics), `QbeCodeGenerator` |
| `paal/tools/c/link/` | Built-in `paal.asm` CRT stubs (`crt.py`), ELF64 reader/dynamic/linker (`elfread.py`, `elfdyn.py`, `elflink.py`), Mach-O reader/linker (`machoread.py`, `macholink.py`) |
| `paal/tools/c/driver.py` | DI-ready `CompilerDriver` wiring all interfaces with explicit kwargs |
| `paal/tools/c/cli.py` | Structured CLI (`python -m paal.tools.c`) — subcommands & bundles, no legacy compiler flag soup |
| `paal/tools/c/args.py` | Isolated outer adapter translating legacy GCC/Clang command-line flags into clean `paal/tools/c` configs (never imported by core) |

## CLI Usage (`python -m paal.tools.c`)

```bash
# 1. Probe host include/library search paths once into a reusable PlatformBundle JSON (or .zip):
python -m paal.tools.c probe -o host.json

# 2. Build an executable from one or more C files:
python -m paal.tools.c build --bundle host.json -o app main.c util.c

# 3. Build a shared library (.so / .dylib) or static archive (.a):
python -m paal.tools.c build --bundle host.json --output-kind shared_lib --soname libfoo.so -o libfoo.so foo.c
python -m paal.tools.c build --bundle host.json --output-kind static_archive -o libfoo.a foo.c

# 4. Separate compile & link steps:
python -m paal.tools.c compile --bundle host.json -o main.o main.c
python -m paal.tools.c link --bundle host.json -o app main.o libfoo.a

# 5. Inspect intermediate representations:
python -m paal.tools.c dump-ir --bundle host.json main.c
python -m paal.tools.c dump-qbe --bundle host.json main.c
python -m paal.tools.c dump-qbe --bundle host.json --asm main.c
```

## Implemented Language, ABI & Linker Coverage

- **C11 + GNU C frontend:** Native recursive-descent parser (parses full glibc + POSIX headers and CPython 3.15t
  `<Python.h>`), structs/unions/bitfields/anonymous records, flexible array members, VLAs (`T a[n]`, `T a[n][K]`,
  runtime `sizeof(vla)`), `_Generic`, `_Static_assert`, `_Alignas`/`_Alignof`, `_Thread_local`, direct C11 `_Atomic`
  and `volatile` variable semantics (`++`, `+=`, `|=`, `setjmp`/`longjmp` safety), C11 §6.7.9 brace-elided & nested
  designated initializers, static compound literals, GNU statement expressions (`({ ... })`), computed gotos
  (`&&label` + `goto *ptr`), `typeof`, case ranges, K&R function definitions, `asm("sym")` renames, `__func__`,
  `__attribute__((cleanup(fn)))`, prioritized `__attribute__((constructor(prio)))` / `destructor(prio)` (incl.
  prototype propagation and `.init_array.<prio>` / `.fini_array.<prio>` cross-object sorting),
  `__builtin_{alloca,bswap*,clz*,ctz*,popcount*,choose_expr,expect,thread_pointer,va_*,memcpy,...}`, and `__atomic_*`.
- **Backends (`paal.qbe` + `paal.asm`):**
  - Targets: `amd64-linux`, `arm64-linux`, `amd64-darwin`, `arm64-darwin`.
  - Full 1/2/4/8-byte C11 atomics (`ldar*`, `stlr*`, `xchg*`, `xadd*`, `cmpxchg*`, `fence`) across amd64 (`lock`) and
    arm64 (both ARMv8.0 LL/SC and ARMv8.1 LSE), local-exec / initial-exec / Darwin TLV thread-local storage, and
    DWARF v4 `.debug_line` emission (`-g` / `CompileConfig(debug_info=True)`) validated by `llvm-dwarfdump --debug-line`.
  - Balanced O(log N) binary-search `switch` lowering for large switches (`>= 8` cases).
- **Pure-Python linkers:**
  - **ELF64 (`ElfLinker`):** `ET_EXEC`, `ET_DYN` (`.so` with `.dynsym`, SysV `.hash`, `R_*_RELATIVE`, `DT_SONAME`,
    `allow_undefined`, `export_dynamic` / `-rdynamic`), GNU symbol versioning (`.gnu.version` / `.gnu.version_r` /
    `DT_VERSYM` / `DT_VERNEED` parsed from shared libraries' `SHT_GNU_VERDEF`), `.a` static archives with selective
    fixpoint extraction, `PT_TLS`, `.init_array`/`.fini_array`, weak/common/per-object local symbol resolution, GNU ld
    script (`GROUP`/`INPUT`) parsing.
  - **Mach-O 64-bit (`MachoLinker`):** `MH_EXECUTE`, `MH_DYLIB`, `.a` static archives with selective extraction,
    `MachoReader`-based `.o` loading, `__stubs`/`__got`, `LC_DYLD_CHAINED_FIXUPS`, `LC_DYLD_EXPORTS_TRIE`,
    `__mod_init_func`/`__mod_term_func`, `__thread_vars`/`__thread_data`/`__thread_bss` TLV sections, and ad-hoc
    SHA-256 `LC_CODE_SIGNATURE` hashing every 4 KiB page.

## Known Limitations & Unsupported Features

- **VLAs beyond 1D locals (`__STDC_NO_VLA__=1`):** C11 §6.10.8.3 optional feature. Local single-dynamic-dimension arrays
  (`T a[n]`, `T a[n][K]`) and `sizeof(vla_var)` work, while VLA function-prototype parameters (`void f(int n, int a[n])`),
  multi-dimensional runtime VLAs (`T a[n][m]`), `sizeof` on arbitrary VLA type names (`sizeof(int[n++])`), and VLA
  `typedef`s are not yet supported.
- **Complex numbers (`_Complex` / `<complex.h>`, `__STDC_NO_COMPLEX__=1`):** C11 §6.10.8.3 optional feature. Complex
  types, imaginary floating-point literals (`1.0iF`), `<complex.h>`, and complex arithmetic/ABI lowering are not
  implemented.
- **16-byte `long double` & `__int128`:** `paal.qbe` has no 80-bit x87, IEEE binary128, or 128-bit integer value types:
  - `long double` lowers to IEEE binary64 on `arm64-darwin` (`sizeof(long double) == 8`), and compile-time `long double`
    literals converted directly to `float`/`double` (e.g. `Py_MATH_TAU`) are folded at compile time. On 16-byte
    `long double` targets (`amd64-linux`, `arm64-linux`, `amd64-darwin`), runtime value lowering, static initializers,
    and by-value aggregates fail closed (`LowerError`).
  - `__int128` / `unsigned __int128` has accurate 16-byte layout/alignment (so system headers parse), while runtime value
    lowering and by-value aggregates fail closed (`LowerError`).
- **Trigraphs (C11 translation phase 1):** Not implemented (`-trigraphs` is accepted and ignored by `args.py`; removed
  in C23 and disabled by default in GCC `-std=gnu11`).
- **General inline assembly:** Only specific recognized `asm` templates (memory barriers, TLS `%fs:`/`%gs:` accesses,
  `bswap`, x87 `fnstcw`/`fldcw`) are lowered; arbitrary inline assembly fails closed (`LowerError`).
- **Darwin execution:** `MachoLinker` outputs have only been validated structurally (not yet executed on live macOS
  hardware).

## Verified Milestones & Future Roadmap

- **Verified natively on Linux `amd64`:**
  - **Full CPython 3.15.3 (`ref/cpython`) — both standard-GIL and free-threaded (`--disable-gil` + `mimalloc`):**
    - Standard-GIL: all 204 core `.c`/`.S` translation units compiled and linked purely in Python into
      `Programs/_freeze_module` (self-freezing all 25 frozen stdlib modules) and the standalone 5.34 MB `python`
      executable (`export_dynamic=True`), plus 22 dynamic stdlib `.so` extensions loaded live via `dlopen()`, passing
      40 official CPython `Lib/test/` suites (5,400+ tests).
    - Free-threaded (`--disable-gil`, `Py_GIL_DISABLED=1`, `WITH_MIMALLOC=1`): all 204 core units (including the full
      `mimalloc` allocator, C11 atomics, `_Thread_local` / `PT_TLS`, QSBR, and critical sections) + all 22 `3.15t`
      dynamic `.so` extensions compiled and linked purely in Python (`sys._is_gil_enabled() == False`, 2.27x 4-thread
      CPU-bound speedup), passing 63 official CPython + `test_free_threading.*` suites (6,200+ tests, zero failures).
  - Multi-file FIPS 180-4 SHA-256, recursive-descent JSON parser, FNV-1a hash table + `qsort`/`bsearch` callbacks,
    computed-goto bytecode VM + `setjmp`/`longjmp`, 36-header POSIX app (`sigaction`, `mmap`, `pipe`/`poll`,
    `dlopen`/`dlsym`), 4-thread C11 atomics & `_Thread_local` (`PT_TLS`), and free-threaded (`Py_MOD_GIL_NOT_USED`)
    CPython 3.15t C extensions compiled against `<Python.h>` + `.zip` SDK bundles.
- **Verified cross-compiled to `arm64-linux` (`aarch64-linux-musl`) under `qemu-aarch64`:**
  - **Full CPython 3.15.3 (`ref/cpython`) — both standard-GIL and free-threaded (`--disable-gil` + `mimalloc`):**
    - Standard-GIL: all 221 translation units (core + 21 static stdlib modules) cross-compiled from `amd64-linux` and
      statically linked purely in Python into a 7.05 MB `EM_AARCH64` executable in 2.20s, booting under `qemu-aarch64`
      (`platform.machine() == 'aarch64'`) and passing 27/27 non-musl-quirk official `Lib/test/` suites (5,978/5,982
      tests; the only 4 diffs are musl's missing ISO-8859-1 locale and musl/Zig `log2` subnormal precision).
    - Free-threaded (`--disable-gil`, `Py_GIL_DISABLED=1`, `WITH_MIMALLOC=1`): all 221 units (including `mimalloc`,
      ARMv8 LL/SC atomics, Variant I `PT_TLS`, and `mrs tpidr_el0`) cross-compiled and statically linked into a
      7.49 MB `EM_AARCH64` executable in 2.36s (`sys._is_gil_enabled() == False`), passing 18/18 official
      `test_free_threading.*` suites (126 tests) under `qemu-aarch64`.
  - Freestanding multi-file SHA-256, C11 atomics, `va_list` forwarding, unsigned `wchar_t`, weak externs, and
    `.init_array` constructors.
- **Verified structurally for `arm64-darwin` & `amd64-darwin`:** `MH_EXECUTE`, `MH_DYLIB`, `.a` archives, TLV, and
  weak symbols validated via `MachoReader` and `llvm-objdump --macho` (not yet executed on live macOS hardware).
- **Next steps:**
  1. Live macOS `arm64` / `amd64` execution validation of `MachoLinker` outputs and CPython builds on Darwin.
  2. Richer DWARF `.debug_info`/`.debug_abbrev` DIEs (function/variable types) building on `.debug_line`.
  3. Enabling CPython `--with-computed-gotos` and remaining optional stdlib extensions.
