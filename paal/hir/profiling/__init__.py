"""
What this engine records of a running program, and how it is read back (docs/84).

Everything the engine learns by watching code run comes through here, and all of it is the engine's own: what is
recorded, in what form, by which tier's code, and what stops being recorded.

- `profile`: what the lifter asks - `Profile.read(probe, offset)` - whoever answers.
- `probes`: a *probe* is one kind of profiling, whole - which instructions it watches and which of their operands,
  how many words it keeps for each, the machine code that records, and what the words say when read back.
- `kinds/`: the probes there are, one module each.
- `store`: the words themselves, per code object, written by generated code and kept for as long as any code
  that writes them.
- `recording`: the one instruction of the graph that records (`Record`), its lowering, and the lifter's hook that
  puts one before every instruction a probe watches.
- `reading`: a store read back as a `Profile`, and as the readout the shared site planners take.
- `hints`: the interpreter's own specialization as a `Profile`: a guess that is there before anything is recorded.

**To add a kind of profiling:** write a module in `kinds/` with a `Probe` subclass decorated `@kind`, and name it
in `kinds/__init__.py`. That is all it takes to have it recorded: a tier records every kind unless its policy
says otherwise (runtime.tiers). Ask for what it found with `profile.read(TheProbe, offset)`.

A kind that is wanted now and then, at instructions a compile picks - a count of how often a site ran - says so
(`always = False`) and is recorded where a compile's `Recording` names it (`only`): kinds/executions.py.
"""
