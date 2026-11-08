You are in the repo of paal, what intends to be a near-pure-python pep523 cpython jit, aimed not at mathy/vectory code
but at regular, appy bread-and-butter code like hotspot. It's zero-dep - everything's in-house.

It's currently comprised of the following root packages:
- paal - The jit itself - which will eventually absorb the other dirs. It contains the minimal c++ _rt runtime
  extension, as well as all of the currently running machinery and tests.
- pyqbe - A direct pure-python translation of the c-language qbe compiler backend - this is our chosen mir /
  optimization layer. It was chosen for its extremely small size (relative to other options). Later, as part of its
  integration into paal proper, it will be heavily refactored into 'proper' python - it current inherits a huge amount
  of design decisions that make great sense in c but make no sense in py (even *after* hypothetical jitting) - like bit
  packing fields into ints and such. Ignore this for now!
- pyasm - A greenfield little pure python assembly toolbox. It's intentionally *not* just a unidirectional
  asm-dsl-for-jits - it's a toolbox, containing instr emission, disassembly, asm parsing/rendering, and partial
  elf/macho writing. Even after being absorbed into paal this will remain a capable in-house toolbox for things like
  debugging and persisted-to-disk caching and such.
- pyops - An extraction and refactor of code from cpy itself, pertaining to the modern incarnation of its ceval
  interpreter guts. The c files in pyops/csrc/ are directly from cpy, and as in cpy they aren't *really* c - they're fed
  to various analyzers and transformers as part of cpy's build process to build the various 'species' of ceval switches:
  gil, freethreaded, tracing, optimizing, etc. They're also (I believe) used to build cpy's built-in 'stencil' jit
  (which we make no use of in paal).
- pyssa - An (I believe currently unreferenced) exploration of lifting cpy's bytecode into ssa. This work may or may not
  have kinda been folded into paal proper already, I frankly forget.

Additionally there are a few git submodules under the ref/ dir for reference:
- cpython@v3.14.10 - for direct source reference. This is also the one exact CPython paal targets: the free-threaded
  build (3.14.10t) only, pinned to this single patch release, and bumped deliberately. PAAL_PY_VERSION in
  paal/_rt/python.hh is the source of truth; paal/tests/test_pin.py checks everything else agrees (paal/docs/35, 36).
- qbe - the original qbe cut the python translation happened against
- pypy - full of good ideas and MIT licensed, but *not* otherwise directly referenced or used
- cinderx - meta's current cpy jit cext, also MIT licensed - similarly full of good ideas, but *not* being 'cloned' or
  otherwise directly engineered against. In general, *do not* look to this as a 'template' to copy - we are building
  greenfield and are different enough from it that almost nothing in there will probably apply, and will probably
  mislead from a better solution to any given problem.

Also, very notably and related to pyqbe's extreme c-ism: there's currently like an iron curtain between
paal/pyqbe/pyasm: paal whips up *text* that's *parsed* by pyqbe, which then generates *text* that's *parsed* by pyasm,
which *then* emits instruction bytes - all within the same cpy process, despite having direct access to each other's
code. This is hilariously inefficient, and *that is FINE for now*. This firewall is fending off scope creep: while paal
proper is under its early development and changing a lot, pyqbe (really, qbe itself) is mature and tested, and pyasm is
even further back in the stack. Eventually these will all be unified and talk directly to each other, but for now paal
will continue to produce text for pyqbe via its little mir/nodes.py and rendering.py directly mirroring what pyqbe
wants. We're only working on paal/ for the foreseeable future!

This is usually developed in sandboxes without great git integration, so most of the dev history is kept in running docs
in docs/ dirs under the toplevel packages. First, read all of those in order for history and context!
