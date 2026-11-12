# 60. An ABC's answers, remembered

*2026-11-12. `isinstance(x, SomeABC)` asked CPython's `_abc` module every time (docs/54 removed the Python frame
around it, not the question). It now remembers the answer, guarded - at the user's suggestion - by the module's own
invalidation counter. 4.5x on a loop of ABC checks; one documented gap.*

## What the question costs

`_abc._abc_instancecheck(cls, inst)` answers from the class's two sets of weak references - types it has said yes
to, types it has said no to, the second valid while `abc_invalidation_counter` is what it was when that set was last
emptied. Getting to them: `cls._abc_impl` (an attribute lookup), `inst.__class__` (another), a weak reference to the
type, a set probe - each with its reference counts and critical sections, on objects every thread shares. 250 ns and
up; and a tuple with an ABC in it (`isinstance(x, (str, Sequence))`) still went to `PyObject_IsInstance`, Python
frame and all.

## What the answer depends on

For an instance whose `__class__` is its type (object's own descriptor, the generic lookup - the test docs/50's
table already makes), the C function's answer is: yes if the type is in the positive set; no if it is in the
negative set and that set is current; otherwise `cls.__subclasscheck__(type)`, which fills one of them. So an answer
once given stands while

- the instance's type is what it was - its version: its bases, its dict, its `__class__`;
- the class is what it was - its version: its `__subclasshook__`, its `_abc_impl`;
- the class's type is exactly `abc.ABCMeta`, at the version whose `__instancecheck__` and `__subclasscheck__` are
  the standard library's (docs/54's pin, now checking both);
- and, for a no, the counter stands. (A yes survives the counter in CPython; here both go when it moves - one
  re-ask each.)

A type's version names one state of one type and is never reused, so the pair of versions *is* the key: nothing in
an entry points at an object that could be gone.

## The counter

`_abcmodule_state` is two fields, the second the counter; the state is `PyModule_GetState(_abc)`. Nothing exports
that layout, so `paal_abc_setup` is handed what the module says of itself - the type of an `_abc_impl` and
`abc.get_cache_token()` - and uses the address only if both fields read as those. No match, no memory: the shortcut
of docs/54 goes on as it was.

## The table

Two direct-mapped tables of keys, one for yes and one for no: an entry is one word and cannot tear. What makes an
entry current is `paal_abc_generation`, the counter's value its table was filled under. A writer holds a mutex,
stores only if the counter is still what it read before asking, and - if the tables are another generation's -
empties both *before* publishing the new generation with a release store. The reader's acquire load of the
generation orders that: having seen it equal to the counter, it sees no entry of an older one. That needs an
acquire load, which generated code does not have on arm64; so the lookup is in the helper, not inline. It is
twenty-odd instructions there, against the several hundred it replaces.

The helper also takes a tuple apart itself now: an item that is an ABC is its remembered answer or its C check,
plain classes as before, and from the first item of any other kind the rest go to `PyObject_IsInstance` one by one
in order - which is what it does with the tuple.

## The gap

`SomeABC._abc_caches_clear()` and `SomeABC._abc_registry_clear()` - abc's debugging helpers - empty the sets and
move no counter. After one, CPython computes the answer afresh; this still has the old one, until the next `register`
anywhere. They differ only if the answer's grounds changed with neither a version nor the counter moving: the
registry emptied by the second helper, or a `__subclasshook__` reading state of its own. CAVEATS.md, under a new
heading for it - it is the second entry there that can change a result. Closing it would take a signal from those
two functions that CPython does not give (the sets are cleared in place; nothing counts it).

## Numbers

`python -m paal.tools.bench glue2 abc_checks` (new: a real subclass, registered classes, a tuple with an ABC in
it; 200 items): 232.7 µs interpreted, 37.2 µs optimized - 0.16x. The same loop on the commit before: 0.71x (776 ns
an item against 172 now).

Tests (`test_isinstance_abc.py`): remembered by type and class; a `register` - on that ABC or any other - asks
again; a changed type asks again *and gets the interpreter's answer* (which, for a class that grew a `__len__`
after `Sized` said no, is still no, until some register); a type with its own `__class__` is never remembered; a
tuple's items in order, each asked once; the helpers' gap closed by the next register; four threads asking while
forty classes are registered.
