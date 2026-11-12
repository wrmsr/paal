# 56. IL as records

*2026-11-12. paal has handed pyqbe its functions as QBE IL text since doc 05, a wall kept on purpose: paal renders,
pyqbe parses, neither knows the other's insides. This chunk opens a second door in the same wall - IL as data - and
keeps the text door exactly as it was.*

## The split

pyqbe's `parse.py` was parse.c: one stateful class that lexed, parsed, and in the same breath built the IR against a
Context - interning names into temporaries and blocks, filling the instruction buffer, typechecking, calling back. It
is two classes now, and they talk one way:

- `_Parser` - parse.c's lexer and grammar. IL text in, records (`pyqbe/il.py`) out to a sink, one per statement as soon
  as it is read. No Context. It de-strings: ops are `O` values (`loadw` reads as `loadsw`, `loadl`/`loads`/`loadd` as
  `load`, `alloc1`/`alloc2` as `alloc4`), classes are `il.Cls`/`il.Agg`, numbers are numbers.
- `Builder` - the rest of parse.c. Records in (`feed`), and what parse.c did with what it read: names resolved against
  the Context, the Fn built and typechecked, `dbgfile`/`data`/`func` called back - the same callbacks, called the same
  way (`data` still gets parse.c's one `Dat`, refilled per item).

`parse()` keeps parse.c's signature and wires a parser to a Builder; `Driver.build(records, path)` is `Driver.parse`
without the text. Nothing else in pyqbe changed.

Order is the contract. The Builder numbers temporaries, blocks and constants by first appearance and the passes'
tie-breaks see those numbers, so it resolves each statement's names in the order parse.c read them - result, class,
operands left to right - and the parser emits records in source order: a statement's record goes out before its newline
is read, a comment goes out when its newline is read, so a trailing comment follows its statement. That is also the
order a producer writing records directly uses.

The checks parse.c made by where it read - a label first, phis at a block's head, only a label after a terminator, one
environment, one `...`, the operand limit - are the Builder's now, so a record stream from anywhere gets them, along
with the names the lexer could read and single-line comments. Two consequences on malformed input only: which of two
errors is reported first can differ, and a Builder error carries the line its statement starts on (the few parse.c
raised after reading the newline said the next line). `blit` is read strictly - three operands, no result - where
parse.c ignored extras. pyqbe's differential suite gives the same results as before the split, every stage over the
corpus.

## Rendering

Every record renders itself to IL with `render()`, and `il.render(records)` a stream (`__str__`/`__repr__` stay the
dataclass defaults). For any stream the Builder accepts, the parser reads the rendering back to equal records - so a
rendering is a reproducer: fed back as text, the same compile. It is not the producer's text: comments always get a
line of their own, the parser's spellings replace the producer's (`load`, not `loadl`), floats print with `repr`
(exact for every double; NaN payloads have no IL spelling at all). `test_il` holds the round trip over the whole qbe
corpus, the Builder against `parse()` dump for dump, and the assembly of records, text and rendering byte for byte.

## paal's side

`mir/render.py` grows `render_records` beside `render_function`: the same walk, statement for statement - layout,
`.cold` label spellings, comments and the named-address notes in the same places, constants read as the lexer reads
them. So the records are exactly what the parser reads from `render_function`'s text, and `test_records` holds that for
real compiles of every bench program, both tiers, both arches, comments on and off, down to the asm.

`assemble` now hands pyqbe records in-process (`records_to_asm`), and the IL text when asked (`via_text=True`, or the
`il_text` diagnostic) or when the compile thread has a worker (doc 54): a pipe carries text far more cheaply than
pickled records (12k instructions: 0.8 MB and 64 ms to pickle and unpickle, against nothing for the string), and the
compile thread would pay for the pickling. The IL dump in the records path is `il.render(records)` - what pyqbe was
given. The asm between pyqbe and pyasm is still text either way.

## What it buys

Not much time, by design of where the time is: lexing and parsing were a small slice of pyqbe, and the Builder still
does the Context half of it. On baseline-tier MIR of real functions (arm64), MIR to asm:

| function                            | IL lines |    text | records |
|-------------------------------------|---------:|--------:|--------:|
| `ArgumentParser._parse_known_args`  |    9,684 | 1022 ms |  963 ms |
| `TextWrapper._wrap_chunks`          |    5,390 |  499 ms |  464 ms |
| `HelpFormatter._format_usage`       |    4,282 |  350 ms |  323 ms |
| `inspect.getsourcelines`            |      842 |   61 ms |   56 ms |

6-9% a compile. The rest of the value is the door itself: IL that is data on both sides of the wall, comparable and
renderable - which is what the parity tests above stand on.
