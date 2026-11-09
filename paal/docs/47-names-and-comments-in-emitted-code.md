# 47 — names and comments in the emitted code

Two diagnostics conveniences. Neither changes what the JIT compiles.

## Names

A compiled function's symbol now says what it is: the tier, the qualname, the file's stem and the first line.

    paal_opt_Vec_scale__ray_L17
    paal_base_Event_init__threading_L603

It is not unique and is never parsed back. It is the IL function's name and the asm label, so a dump can be grepped.

## Comments

`PAAL_COMMENTS=1` annotates the IL. It writes:

- a header: tier, qualname, file, line and target arch;
- a note ahead of each bytecode instruction's code, with its offset, opname, argument and source line
  (`# 10 FOR_ITER to L2  (line 5)`);
- inlined bodies' notes prefixed `[inline leaf]`;
- calls and copies of known addresses tagged with the helper's or CPython function's name (`# _Py_DecRefShared`).

pyqbe carries the comments into the asm through an opt-in extension (`options['comments']`). Each comment stays on
the block it appears in and is written after that block's label, as `#` on amd64 and rv64 and `//` on arm64. When
`simpl_cfg` merges a block into its predecessor, the merged block's comments move with it. Notes within a block end
up together at its top, so the mapping is rough, but it covers most of the code.

`PAAL_DUMP` (1 for the IL, 2 for the asm, 3 for both) prints them to stderr.

Comments never change the code:

- **MIR:** they are a `Comment` instruction that every MIR pass passes through.
- **pyqbe:** they never enter its IR. The extension keeps them on the `Blk`, outside the instruction list, and only
  the emitters read them.

`test_comments.py` checks this on every composition program for both arches, in two parts, because two separate
compiles never match byte for byte (each bakes its own cache cells' addresses):

- the IL with comments stripped and addresses normalized is identical with the switch on or off;
- the same MIR assembles to the same bytes with its comments or without them.

A negative control, where a comment clears the redundant-load pass's knowledge, fails all ten.

The environment variables are diagnostics only. PAAL_DUMP and PAAL_COMMENTS affect output text, never compiled
behavior, and no others are added unless asked for.

## Also

The whole-program cross-arch tests were the slowest in the suite, and twice under full load a JIT thread was still
compiling at shutdown. They now warm each program once for both arches, at threshold 20, so only the programs' own
functions compile rather than every stdlib function they touch. The two cross-arch tests went from 85 and 124 s to
about 45 s.

`make check` clean. Full tree (`make test-par`): 2446 passed, 130 skipped, 8 xfailed.
