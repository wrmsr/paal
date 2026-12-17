# 75 - the crash: the compiler was handed the program's `len`

> **Removed the same day** (2026-11-18, docs/77). The cause below stands. The response to it - `paal/isolation.py`
> and its import hook, the private `dis`, `paal.tools.surface`, the `install()` check, section 3 and most of section
> 4 - was taken out again: a JIT written in Python shares the interpreter with the program it compiles, openly, and
> a program that patches `builtins.len` is not one it sets out to survive. The soak no longer runs
> `test.test_dynamic`. What stayed: `Enum` with the C hash (`paal/utils/enum.py`), `replace` and `field_names`
> (`paal/utils/dataclasses.py`), and the peephole pass's cheaper counting - compile time, not isolation.

2026-11-18, the first two and a half hours of a nine-hour block. docs/74 ended with one crash, reproduced and not
fixed: about once in two hundred runs of `test.test_dynamic` under the soak, an operand-stack slot of the unittest
loader's closure held `frame + 8` where an object should be. This is what it was, how it was found, and what was
changed. The rest of the block is docs/76.

## The short version

1. **It was not a code generation bug, and not hir's.** CPython's `test_dynamic` swaps `builtins.len` for
   `lambda x: 4` (and for `lambda x: 7`) for a few microseconds at a time - that is what it tests. The compiler is
   Python, running on its own thread in the same interpreter, and a bare `len` in it resolved, like any
   function's, in the one `builtins` module the process shares. A compile that asked its stack model for the
   depth during one of those windows was told 4.
2. **The evidence is one line of IL.** The same function, compiled in six runs; five clean, one crashed:

   ```
   clean (five runs)                     crashed
   @k50                                  @k50
       %t169 =l add %t1, 56                  %t169 =l add %t1, 72      <- slot 4 of a 4-slot stack
       %t170 =l loadl %t169                  %t170 =l loadl %t169
       %t171 =l or %t15, 1                   %t171 =l add %t1, 56
       %t172 =l add %t1, 64                  storel %t170, %t171       <- ... moved into slot 2: the receiver
       storel %t171, %t172                   %t172 =l or %t15, 1
       ...                                   ...
   ```

   Slot 4 of a frame with four stack slots is the first word past the frame: whatever the last frame to live
   there left. That is the `frame + 8` of docs/74 (an older frame's `previous` field), in the slot and "one past
   anything the bytecode's stack reaches", exactly as the dumps had it.
3. **It explains every dump.** Any tier, any engine (the default engine crashed too, twice, on the same tree);
   garbage registers in first-tier code; a compile thread dying on a "type" that was not one; a different
   instruction each time. A `len` that is wrong for a few microseconds, anywhere in a compiler written in Python,
   is a different miscompile every time.
4. **The fix is isolation, not a patch.** Every module of the package now runs with a private copy of the
   builtins (`paal/isolation.py`); the standard library's *Python* functions that compile threads called - `dis`,
   `dataclasses.fields` / `replace`, `Enum.__hash__`, `os.environ`, `os.path`, the import system - are no longer
   called from them; a tool lists any that are (`./python -m paal.tools.surface`: nothing, now), and a test holds
   it there. Section 3.
5. **Deterministic now.** `paal/tests/test_isolation.py` makes `len` wrong on the compile thread *only* (it
   answers 4 whatever it is asked) while the program asks only for the len of four-element lists. Before: not one
   function compiled. After: everything compiles, results right.

## 1. What the search looked like, and what found it

Most of two blocks went to treating this as what it looked like: a miscompile, or a lifetime bug, in generated
code or the runtime. What was ruled out on the way, each by experiment (docs/74 section 8 has the first half):
reference-count drift on forced paths; `PYTHONMALLOC=debug`; the `LOAD_DEREF` slow path forced everywhere; values
owned by another thread; callee-saved registers lost across a native entry (an assembly canary around every entry)
or across any call out of generated code (a second canary, every call routed through it: 3166 calls, none
changed a register); reads of an unwritten spill slot (a verifier run on every compile's allocation, 8 hash seeds);
reads of an unwritten register (a must-analysis over the machine code of all 374 functions one crashed run had
attached: none - it is `x/regcheck.py` now); a collector running at an unexpected moment (a thread collecting
continuously through 44 runs: none died).

Every one of those asked "is this code wrong?" of code I had regenerated, or of code from runs that had not
crashed. The compiler was deterministic whenever I looked. **What found it was recording, in the runs
themselves, the IL and the machine code of every compile, and then having a run crash**: the crashed run's own
compile of the function, beside the same compile from the five runs that survived. One `diff`.

Then: why would the same function, the same feedback, the same tree give IL with a 4 where a 2 belongs - in a
module whose tests replace `len` with `lambda x: 4`.

What I would do differently: record what the compiler *produced* in the failing run before reasoning about what
it would produce. The diagnostics switch for it exists (`PAAL_DIAG=dump=il`); under the soak it is a file per
child and a `diff` away.

## 2. Why it is a hole in the design and not an accident of one test

A program may change `builtins` whenever it likes. `mock.patch('builtins.open')` is ordinary; `len`, `isinstance`,
`getattr` rarer but legal, and one of CPython's own test modules does it on purpose. A JIT in C never notices. A
JIT that is a Python program in the same interpreter has, by default, the same builtins the program is editing -
and the same standard library: `dis.get_instructions`, which every compile began with, is a Python function of
`dis` that resolves *its* `len` in the shared module wherever it is called from.

So the rule the code now follows: **what a compile thread runs resolves nothing where the program can change
it.** Three parts to that, in decreasing order of how well they are covered:

- the package's own code: covered, structurally (section 3);
- the standard library's Python code: not called from compile threads, as measured (section 3) - held by a test,
  not by construction;
- attributes of modules the program might replace outright (`time.sleep`): the compile loop's own are bound at
  import; the rest is section 4.

## 3. What was changed

**`paal/isolation.py`.** A private copy of the builtins dict, taken when the package is first imported, and an
import hook - for `paal.*` only, placed just ahead of the path finder - that puts it in each module's globals as
`__builtins__` before the module runs. A function's builtins are taken from its module's globals when the
function is made, so every function, class body and dataclass-generated method of the package is bound to the
copy (976 dataclasses checked by the test). pytest's assertion rewriter keeps the test modules, which is right:
tests are the program. `install()` raises if any other module of the package was loaded without the copy
(`isolation.unisolated()`): an import hook that got there first would otherwise bring the bug back silently.

**`paal/utils/stdlib.py`.** `isolation.private('dis')`: the standard library's own `dis.py`, run a second time as
`paal.stdlib.dis` with the private builtins. Same source, same behaviour, not the program's to disturb. The five
modules that decode bytecode import this one.

**`paal/utils/own.py`.** `Enum` - `enum.Enum` with `object.__hash__`, so a dict keyed by members hashes in C
(`Enum.__hash__` is a Python function hashing the name: 94,000 calls in the tool's small workload); `replace` and
`field_names`, for `dataclasses.replace` and `dataclasses.fields`, both Python in the standard library. The
package's 17 plain enums and 26 `dc.replace` calls use them.

**The rest of what the tool found**, each a standard library Python function on a compile thread:

| was | from | now |
| --- | --- | --- |
| `dataclasses.fields`, `Counter.update`, 80,000 calls each | `mir/peephole.py` | field names cached per class; a dict |
| `os.environ.get` x3 per compile | `diag.read` | the dict `os.environ` keeps, read directly |
| `os.path.splitext`, `basename` per compile | `codegen.sym_name` | `str.rpartition` |
| `ctypes.pythonapi.<name>` | `symbols.py` | `_ctypes.dlsym` |
| a `ta.Mapping[...]` subscription at run time | `pyasm/amd64/encoding.py` | quoted |
| `from . import _rt` in a function (the import system's `_handle_fromlist`, every call) | `feedback.py`, `baseline/inline.py` | module level / `sys.modules` |
| first import of `pyqbe.amd64.isel`, on the compile thread | `pyqbe/amd64/targ.py` | `mir.backend.preload` when the threads start |
| `time.sleep`, `time.monotonic` looked up per use | the compile loop | bound at import |

**`paal/tools/surface.py`.** Replaces every builtin *function* of the shared module with one that notes its
caller when the caller is on a compile thread - and the nearest frame of the package's own under it, which is who
to go and see:

```
./python -m paal.tools.surface            its own workload, under each engine: nothing listed
./python -m paal.tools.surface prog.py    a program of yours
```

Under hir it also came back empty for a soak child of each of `test.test_dynamic`, `test_dataclasses`, `test_json`
and `test_generators` (359 to 465 compiles each). It cannot wrap a builtin *type* (`range`, `tuple`): the
package's own uses of those are covered by the private builtins, a standard library function's would not be seen.

**Compile cost.** Hoped for more than it gave: `./python x/hircensus.py` on a quiet machine, the bench suites'
hot functions - hir's compiles 13.9 s before and 13.6 s after; `--builtin`, the optimizing tier's, 12.6 s and
12.2 s. Two or three per cent. (docs/74's 25 s and 20 s for the same were taken on a busy machine.)

## 4. What is still exposed

- **A builtin replaced before the package is imported** is in the private copy for good. The copy is a snapshot.
- **Standard library Python on a compile thread that the tool's workloads do not reach.** The test covers a
  little of everything through every tier; a compile path it does not exercise could still call, say,
  `copy.copy`. The tool on a real program is the check.
- **Module attributes the program replaces** (`time.perf_counter` with a mock): the compile loop's sleep and
  clock are bound; other uses in compile paths are not, and a replacement that raises fails that compile (the
  function stays as it was; nothing unsound).
- **Finalizers.** A collection that happens on a compile thread runs the program's finalizers there, with the JIT
  off for that thread. They are the program's code and see the program's builtins; nothing new.
- **A thread's own start-up** in `threading.py` (one `len`, once per compile thread, before any of the package's
  code runs on it).

One more of the same family turned up the same afternoon and is in docs/76 section 7: the compiler *handling*
the program's objects - a `repr()` in the graph printer, `isinstance` asked of an object that answers for its own
`__class__` - which the surface test here caught the first time a module was printed.

The thorough answer to all of these is a compiler that does not share an interpreter with the program - a
subinterpreter with its own modules, or a process. That is a design conversation (it is the same conversation as
"the background threads in general"), and what is here does not prejudice it.

## 5. What was run

- The whole tree: `./python -m pytest paal -q -n 30`: 3364 passed, 167 skipped, 8 xfailed.
- `paal/tests/test_isolation.py`: 18 passed (the wrong-`len` reproduction under the built-in engine and hir; the
  empty surface under both).
- Reruns of the module that crashed, from a767c65, each under gdb (`x/soakrerun.py test.test_dynamic -n 40
  --batches 8`, then `--engine builtin`): 320 runs under hir and 320 under the built-in engine, none died. At the
  old rate - about one in two hundred, either engine - three would have.
