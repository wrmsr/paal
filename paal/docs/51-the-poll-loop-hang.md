# 51 — the poll-loop hang: a word named as a long

The HTTP server's hang (doc 50, "A hang in the poll loop") is found and fixed. It was never a loop in jitted code: the
optimizing compile of the sync driver's `_wait_for_io` returned `writable = False` for a socket that was writable, and
its caller's `while True` - wait, nothing ready, wait again - polled forever. The wrong answer came from a bug in qbe's
copy propagation that pyqbe carries faithfully, met here because this one function has enough live state to spill the
value it mishandles. This entry is the hunt, the bug, the fix and its gates; the rest of the chunk follows in doc 52.

## The hunt

Doc 50's reproduction took three minutes and left a dead process. Two changes made it a minute and a live one:

- **Force the tier-up.** `_rt.request_tier_up(code)` once the baseline compile has landed, and
  `enqueue_compile_request(code)` before the queue fills so that landing takes a second rather than two minutes. The
  stall followed the optimized compile by seconds, every time - the function was the suspect, and this made it the
  only variable.
- **Attach a debugger to the stuck process.** `prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY)` at start lets a child
  `gdb -p` attach despite `ptrace_scope 1`; a watchdog thread does it when requests stop counting, prints the main
  thread's registers and backtrace, and the compile's IL (with comments) and code bytes, captured by wrapping
  `build_compiled`. pyasm's module keeps the block labels' offsets, so a PC maps to a block.

The first sample sat in `PyObject_RichCompare(v, w, Py_EQ)` with both operands the same small int - the `fd ==
write_fd` compare on line 570. The second sample, in the same stuck state, was in `events.items()` on line 559, which
no backward jump in that function can reach from 570. So the "spin" was the whole function being called again and
again: `_wait_for_io_or_timer`'s loop retries when neither side is ready. Running the function alone on a socket
pair, optimized against the interpreter, on the shapes the server gives it (one socket as both descriptors):
`readable` right every time, `writable` always False, zero deopts. The earlier isolated run (doc 50) had checked only
that it did not hang.

The IL for `writable = True` and for the final read of both locals was right. So was the block that branches to it.
The asm was not: pyqbe had spilled the flag the specialized TO_BOOL computes with a four-byte `movl` and read it back
with an eight-byte `imulq -1484(%rbp), %r11` - the upper half of that product is whatever lives in the next slot.
The `readable` path kept the same value in a register and worked.

## The bug

The lowering computes a bool object's address from TO_BOOL_INT's flag:

    %f =w cnel %tag, 1          # the int is non-zero: a 0/1 word
    %g =l cnew %f, 0            # widened to a long
    %m =l mul %g, -64           # Py_False - 64 * flag = Py_True / Py_False

qbe's copy pass has an identity rule: `cnew x, 0` is `x` when `x` is already known to be 0 or 1 (`isw1`, a width
analysis). It applies that rule across classes: `%g`, a long, becomes the word temp `%f`, and `%m`'s multiply now
takes a word temp as a long operand - something qbe's own parser refuses on input ("invalid type for operand"). In a
register that is harmless, since `movzbl` zero-extends. Spilled, a word temp gets a four-byte slot, packed beside
another word's; a long instruction that reloads it with `movq`, or takes the slot as its memory operand, reads the
neighbour's bits above it.

The reference `qbe` binary built from the submodule emits the same `movl`/`imulq` pair on the same IL (line 10786 of
its output against pyqbe's 10884), so this is upstream's, not the port's. `tests/cases/cnew_long.ssa` is a 70-line
IL that shows it: two 0/1 words spilled around a register-hungry loop, one widened with `cnew` and multiplied after
it. The unpatched reference prints 21474836552 for a function whose answer is 72.

## The fix

The guard the pass already has for its extension rule - "do not break typing by returning a narrower temp" - applied
to the identity rule: a copy may not name a temp of a narrower class than the instruction's result. One condition in
`copyref` (`paal/pyqbe/copy.py`), and the same in C as `paal/pyqbe/patches/copy-identity-class.patch`, which the test
configuration now applies to the reference's sources when it builds the comparison binary. The differential suite
stays byte-exact - against a reference that computes the right value - and the patch file's header says why it
exists and that it is not upstream yet. `tests/cases/*.ssa` run like the corpus: exec, every stage dump, every
target.

With it, `%g` stays a long: `movzbq` into an eight-byte slot, and the multiply reads what was stored. The pyqbe suite
against the patched reference: 1371 passed, 126 skipped. The real function's optimized compile matches the
interpreter on all eight shapes; the plain-Python copy of its loop (`test_truthiness.py`, the new test) too. The
HTTP server ran 200 seconds and 344,190 requests with `_wait_for_io` optimized from the eleventh second - every
earlier run stalled within seconds of that compile landing. The full tree: 2533 passed, 132 skipped, 8 xfailed;
`make check` clean.

## What it says

- **An "obvious bug" in the walls, found the hard way.** The rule is sound inside one class and the width analysis
  that gates it is careful; it just never looked at the result class. It needed a function with more live longs than
  registers at that instruction - the real program's, with `fd`, `ev`, `read_fd`, `write_fd`, the iterator, the
  frame, the thread id, the entry version and the periodic countdown all live - to show. The corpus has nothing like
  it, which is why a cases directory of our own now sits beside it.
- **A hang is a wrong value until proven otherwise.** The faulthandler line, the PC in native code, the 100% CPU all
  said "loop in jitted code"; two PC samples apart said "the caller is looping". Checking the function's *results*
  in isolation would have found this in doc 50's hour.
- **The reproduction kit is worth keeping.** Forcing a tier-up, enqueueing a first compile, attaching gdb to a live
  process, capturing a compile's IL and bytes and label offsets: `hang3.py` in the session scratchpad is the shape;
  the pieces it used are all public API or pyasm's module symbols. A `paal.tools` version is a reasonable next step
  if the real program shows another one.
