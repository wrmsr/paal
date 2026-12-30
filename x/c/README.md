# `x.c` — Pure-Python C11 + GNU C Compiler & Linker on `paal.qbe` / `paal.asm`

`x.c` is a modular, pure-Python C11 + GNU C compiler and pure-Python ELF64 / Mach-O linker built on top of `paal.qbe`
and `paal.asm`. It compiles C translation units directly to relocatable objects (`.o`), static archives (`.a`),
shared libraries (`.so` / `.dylib`), and executables without shelling out to any external preprocessor, compiler,
assembler, or linker during compilation or linking.

The sole opt-in host-toolchain interaction is `x.c.probe.HostToolchainProber` (CLI: `python -m x.c probe`), which
discovers distro/SDK include and library paths once and serializes them into a portable `PlatformBundle` (`.json` or
`.zip` with an overlaid virtual filesystem) to avoid hardcoding OS- or Xcode-version-specific paths.

## Pipeline & Architecture

```
C Source + Headers (VirtualFs: HostFs / DictFs / ZipFs / OverlayFs)
  │
  ▼  x/c/preprocess/       Preprocessor ABC (`NativePreprocessor` — in-house pure-Python, zero third-party deps)
  ▼  x/c/parsing/          Native pure-Python C11+GNU recursive-descent lexer & parser (`TranslationUnit`)
  ▼  x/c/types/            LP64 type system, record/union/bitfield/anonymous-member layout, promotions
  ▼  x/c/frontend/         Decomposed AST -> typed C-IR lowering (`decls`, `inits`, `stmts`, `exprs`, `builtins`)
  ▼  x/c/ir/               Typed SSA C-IR + structural verifier + optimization passes:
  │                        `DeadGlobalStripPass` -> `InlinePass` -> `ConstantFoldingPass`
  │                        -> `SimplifyCfgPass` -> `DeadCodeElimPass` -> `DeadGlobalStripPass`
  ▼  x/c/backend/          Direct `paal.qbe.il.Record` emission (no text round-trip) -> `paal.qbe` -> `paal.asm.Module`
  ▼  x/c/link/             Pure-Python ELF64 (`ElfLinker`) & Darwin Mach-O 64-bit (`MachoLinker`) linkers
```

### Package Layout

| Subpackage / Module | Responsibility |
| --- | --- |
| `x/c/targets.py` | Target ABI specs (`amd64-linux`, `arm64-linux`, `amd64-darwin`, `arm64-darwin`) |
| `x/c/configs.py` | Decomposed, JSON/zip-serializable `PreprocessConfig`, `OptimizeConfig`, `CompileConfig`, `LinkConfig`, `PlatformBundle` |
| `x/c/vfs.py` | `VirtualFs` ABC + `HostFs`, `DictFs`, `ZipFs`, `OverlayFs` |
| `x/c/probe.py` | Opt-in host toolchain prober producing a `PlatformBundle` |
| `x/c/builtins/headers.py` | Freestanding C11 headers (`<stdarg.h>`, `<stddef.h>`, `<stdbool.h>`, `<stdint.h>`, `<limits.h>`, `<float.h>`, `<stdatomic.h>`) |
| `x/c/preprocess/` | `Preprocessor` ABC + in-house pure-Python C11+GNU `NativePreprocessor` (`native/{pptok,ppexpr,expand,driver}`) |
| `x/c/parsing/` | Native C11+GNU lexer, spans, AST dataclasses, and decomposed `decls`/`stmts`/`exprs` recursive-descent parser |
| `x/c/types/` | Canonical `CType` hierarchy (incl. `_Atomic`/`volatile` qualifiers) and SysV/AAPCS64 `LayoutCalculator` |
| `x/c/frontend/` | `ConstExprEvaluator`, `TypeResolver`, `TypeConverter`, `FunctionIrBuilder`, and `lowering/{state,decls,inits,stmts,exprs,builtins,driver}` |
| `x/c/ir/` | Mid-level typed C-IR ops (incl. atomics & `DynAlloca`), printer, `IrVerifier`, and `passes/{inline,fold,cfg,dce,strip}` |
| `x/c/backend/` | `CodeGenerator` ABC, `IrToQbeLowerer` (incl. O(log N) binary-search `switch` & 1/2/4/8B atomics), `QbeCodeGenerator` |
| `x/c/link/` | Built-in `paal.asm` CRT stubs (`crt.py`), ELF64 reader/dynamic/linker (`elfread.py`, `elfdyn.py`, `elflink.py`), Mach-O reader/linker (`machoread.py`, `macholink.py`) |
| `x/c/driver.py` | DI-ready `CompilerDriver` wiring all interfaces with explicit kwargs |
| `x/c/cli.py` | Structured CLI (`python -m x.c`) — subcommands & bundles, no legacy compiler flag soup |

## CLI Usage (`python -m x.c`)

```bash
# 1. Probe host include/library search paths once into a reusable PlatformBundle JSON (or .zip):
python -m x.c probe -o host.json

# 2. Build an executable from one or more C files:
python -m x.c build --bundle host.json -o app main.c util.c

# 3. Build a shared library (.so / .dylib) or static archive (.a):
python -m x.c build --bundle host.json --output-kind shared_lib --soname libfoo.so -o libfoo.so foo.c
python -m x.c build --bundle host.json --output-kind static_archive -o libfoo.a foo.c

# 4. Separate compile & link steps:
python -m x.c compile --bundle host.json -o main.o main.c
python -m x.c link --bundle host.json -o app main.o libfoo.a

# 5. Inspect intermediate representations:
python -m x.c dump-ir --bundle host.json main.c
python -m x.c dump-qbe --bundle host.json main.c
python -m x.c dump-qbe --bundle host.json --asm main.c
```

## Implemented Language, ABI & Linker Coverage

- **C11 + GNU C frontend:** Native recursive-descent parser (parses full glibc + POSIX headers and CPython 3.15t
  `<Python.h>`), structs/unions/bitfields/anonymous records, flexible array members, VLAs (`T a[n]`, `T a[n][K]`,
  runtime `sizeof(vla)`), `_Generic`, `_Static_assert`, `_Alignas`/`_Alignof`, `_Thread_local`, direct C11 `_Atomic`
  and `volatile` variable semantics (`++`, `+=`, `|=`, `setjmp`/`longjmp` safety), C11 §6.7.9 brace-elided & nested
  designated initializers, static compound literals, GNU statement expressions (`({ ... })`), computed gotos
  (`&&label` + `goto *ptr`), `typeof`, case ranges, K&R function definitions, `asm("sym")` renames, `__func__`,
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

## Verified Milestones & Future Roadmap

- **Verified natively on Linux `amd64`:**
  - **Full CPython 3.15.3 (`ref/cpython`):** all 204 core `.c`/`.S` translation units compiled and linked purely in
    Python into `Programs/_freeze_module` (which self-froze all 25 frozen stdlib modules) and the standalone 5.34 MB
    `python` executable (`export_dynamic=True`), plus 22 dynamic stdlib `.so` extensions (`math`, `_math_integer`,
    `cmath`, `_json`, `_pickle`, `_struct`, `_random`, `zlib`, `binascii`, `unicodedata`, `array`, `_bisect`,
    `_heapq`, `_csv`, `select`, `fcntl`, `mmap`, `_socket`, `grp`, `resource`, `termios`, `_posixsubprocess`)
    loaded live via `dlopen()` — passing 40 official CPython `Lib/test/` suites (5,400+ tests including `test_int`,
    `test_float`, `test_math`, `test_dict`, `test_set`, `test_ast`, `test_patma`, `test_re`, `test_pickle`,
    `test_json`, `test_struct`, `test_zlib`, `test_array`, `test_weakref`, `test_coroutines`, `test_gc`).
  - Multi-file FIPS 180-4 SHA-256, recursive-descent JSON parser, FNV-1a hash table + `qsort`/`bsearch` callbacks,
    computed-goto bytecode VM + `setjmp`/`longjmp`, 36-header POSIX app (`sigaction`, `mmap`, `pipe`/`poll`,
    `dlopen`/`dlsym`), 4-thread C11 atomics & `_Thread_local` (`PT_TLS`), and free-threaded (`Py_MOD_GIL_NOT_USED`)
    CPython 3.15t C extensions compiled against `<Python.h>` + `.zip` SDK bundles.
- **Verified cross-compiled to `arm64-linux` under `qemu-aarch64`:** freestanding multi-file SHA-256 and C11 atomics.
- **Verified structurally for `arm64-darwin` & `amd64-darwin`:** `MH_EXECUTE`, `MH_DYLIB`, `.a` archives, TLV, and
  weak symbols validated via `MachoReader` and `llvm-objdump --macho` (not yet executed on live macOS hardware).
- **Next steps:**
  1. Live macOS `arm64` / `amd64` execution validation of `MachoLinker` outputs and CPython builds on Darwin.
  2. Richer DWARF `.debug_info`/`.debug_abbrev` DIEs (function/variable types) building on `.debug_line`.
  3. Enabling CPython `--with-computed-gotos`, `--disable-gil`, and remaining optional stdlib extensions.
