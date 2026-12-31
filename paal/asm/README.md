# asm

A pure-Python, zero-dependency assembly toolbox: an assembler, a disassembler, and relocatable-object-file writers
and readers for **amd64** and **arm64** (rv64 is a planned sibling), targeting **Linux (ELF)** and **Darwin
(Mach-O)** as peers. Standard library only; the sole test dependency is pytest.

It exists to be the assembly layer of a pure-Python JIT - but it goes further than a JIT strictly needs, all the way
to linkable `.o` files, because objects that gcc/clang can link are invaluable for testing, disassembly, analysis,
and storage. The same machinery serves both: a JIT resolves relocations into executable memory, an object writer
serializes them for a linker - one set of records, two consumers.

## What it does

- **Encode** instructions to machine code, from a fluent assembler or a structured `Instruction` value.
- **Decode** machine code back to instructions - a real in-house disassembler, so debugging never shells out to an
  external tool.
- **Assemble** gas-dialect assembly text (the dialect a textual compiler back end emits) into a module.
- **Write and read** ELF and Mach-O relocatable objects.
- **Link** in memory - resolve a module's relocations against an address map, the JIT seam.

Every instruction encoding is proven byte-for-byte against `llvm-mc` (and the GNU assembler) by differential sweep
tests; nothing is trusted by transcription. The whole thing **fails closed**: anything it does not positively
recognize - an unencodable operand, an unknown opcode, an unsupported relocation or object feature - raises.

## A taste

Fluent assembly, in-memory, and run:

```python
from paal.asm.arch.amd64.assembler import Amd64Assembler

asm = Amd64Assembler()
top = asm.label()
asm.emit('xorl', asm.EAX, asm.EAX)        # sum = 0
asm.emit('movl', asm.EDI, asm.ECX)        # i = n
asm.bind(top)
done = asm.label()
asm.emit('testl', asm.ECX, asm.ECX)
asm.emit('jle', done)
asm.emit('addl', asm.ECX, asm.EAX)
asm.emit('subl', 1, asm.ECX)
asm.emit('jmp', top)                       # rel8/rel32 chosen by relaxation
asm.bind(done)
asm.ret()
code = asm.finish().data                    # bytes, with branches resolved
```

Object emission:

```python
from paal.asm.arches import Arch
from paal.asm.modules import Module
from asm.objfmts.elf.writing import ElfWriter
from paal.asm.symbols import SymbolBinding

m = Module()
m.place_fragment('sum_to', asm.finish(), binding=SymbolBinding.GLOBAL)
open('sum.o', 'wb').write(ElfWriter(Arch.AMD64).write(m))   # gcc/clang can link this
```

Disassembly, from the command line:

```
python -m paal.asm dump sum.o                  # annotated listing of an ELF/Mach-O object
python -m paal.asm disasm amd64 code.bin        # disassemble a flat code blob
```

## Layout

```
asm/
  errors bits labels relocations fragments buffers     # arch-neutral core
  sections symbols modules linking dialects arches
  arch/
    amd64/ registers operands addressing forms specs encoding decoding printing assembler
    arm64/ registers operands immediates fields specs encoding decoding printing assembler
  objfmts/ elf/ macho/   (consts structs targets writing reading)
  text/    lexing amd64ops arm64ops backends datakinds parsing    # the gas-dialect frontend
  disasm/  sweeps listings objects                                # the disassembler + listings
  __main__.py                                                     # the CLI
```

The central idea is one structured `Instruction` per arch with three codecs around it (encode / decode / print),
all driven by a single declarative spec table per arch, plus relocations as the lingua franca tying the encoder, the
object writers, and the in-memory linker together.

## Scope

Supported: the instruction subset a non-mathy general-purpose JIT needs - integer and basic SSE/FP arithmetic,
moves and conversions, loads/stores and addressing modes, branches and calls, and a starter set of atomics (amd64
`lock`-prefixed RMW + fences; arm64 acquire/release, exclusives, and LSE). Deliberately **out of scope**: TLS,
privileged/IO instructions, vector/AVX-512, and Windows objects.

## Status

amd64 and arm64 encode/decode/print/assemble, with ELF and Mach-O writers/readers and the in-memory linker. The
entire qbe compiler-backend test corpus assembles, on both architectures, to objects byte-identical to `llvm-mc`'s
across the code and data sections; the amd64 objects link with gcc *and* clang and run correctly, and arm64 objects
link with the cross linker and run under qemu. ~7k lines, ~330 tests.
