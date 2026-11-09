# 45 — whole programs, small records, and the call path

This stretch started by adding a benchmark of whole programs, and used it to choose the work. The microbenchmarks
looked good (docs 43-44), but whole programs were mostly at parity with the interpreter, and four were slower. The
rest of the stretch was driven by profiling those programs:

- calls to `object.__setattr__`, `list.append` and module attributes;
- subscripts;
- the direct-call path;
- NamedTuples, as the first groundwork for escape analysis (doc 46);
- two soundness fixes: a JIT-thread crash, and stale locals seen by signal handlers.

## The composition suite

`python -m paal.tools.bench game` runs ten whole programs, each a few milliseconds in the interpreter:

- six in the style of the benchmarks game: nbody, fannkuch-redux, spectral-norm, binary-trees, fasta and a scalar
  mandelbrot;
- four shaped like glue code: a ray tracer over frozen-dataclass vectors (ray_dc) and the same over NamedTuples
  (ray_nt), frozen-dataclass money and order lines with `__post_init__` validation, and an object-oriented scheduler.

Every JIT column's result must equal the interpreter's, so a bench run is a differential test too. Workloads whose
result changes from call to call are not checked. Call counts per round adapt to each workload's speed, and each
program's namespace is built before the JIT is on: a `@dataclass` decorator runs a pile of stdlib code, which at
threshold 1 would queue ahead of the workload.

`test_bench_game.py` runs every program to the optimizing tier against the interpreter. The cross-arch test compiles
each program for arm64 and amd64, one test per program and architecture.

| game          | first run | now   |
|---------------|-----------|-------|
| nbody         | 0.99×     | 1.03× |
| fannkuch      | 1.00×     | 1.02× |
| spectral_norm | 0.84×     | 0.85× |
| binary_trees  | 1.00×     | 1.06× |
| fasta         | 1.30×     | 1.08× |
| mandelbrot    | 0.41×     | 0.42× |
| ray_dc        | 1.11×     | 0.40× |
| ray_nt        | 0.89×     | 0.31× |
| records       | 1.27×     | 0.91× |
| scheduler     | 1.26×     | 1.13× |

glue2's make_objects went from 1.04× to 0.72×. Its `Order.__init__` is hand-written but has exactly the generated
shape (`self.f = f` for each parameter, in order), so it is constructed directly too (below). filter_map 0.74× →
0.66×, from `list.append`. The rest of glue and glue2 held their doc-44 numbers within noise.

binary_trees measured 0.99–1.02× mid-stretch and 1.05–1.08× at the end. Bisected, the drift appears with the
dataclass commit. But the generated code for all three of its functions is identical before and after (the IL diffs
clean), and so are the C helpers its calls run through. Only the extension's layout moved, with functions added
elsewhere in `helpers.cc`. It is most likely alignment in a recursion-heavy call path, as with doc 44's dict_get.

## How it was steered

- **A main-thread sampler** (`sampler.gdb` restricted to thread 1) names the running code object from
  `tstate->current_frame`. The first records profile pointed at the interpreter, but those samples were the JIT
  thread compiling. On the main thread, a third of the samples were inside the dataclass-generated `__init__`.
- **`get_code_state()['deopts']`** counts native runs that handed their frame to the interpreter. It is bumped only
  on the deopt path, so the fast path costs nothing. Every hot function in these programs had zero deopts; their
  costs were elsewhere.

## Calls

- **`object.__setattr__`** is how a frozen dataclass's `__init__` stores each field. It is a slot wrapper, and it went
  through the generic call: an argument tuple, `wrapperdescr_call`, `PyArg_UnpackTuple`, then `wrap_setattr`'s
  hackcheck. `paal_call_c` now recognizes the descriptor itself and calls `PyObject_GenericSetAttr`, provided the
  hackcheck passes in its plain case: every type on the instance's `tp_base` chain sets attributes generically or
  through a Python-level `__setattr__`. CPython's `slot_tp_setattro` is static in `typeobject.c`, so it is read off a
  probe class. Anything else takes the general path, which raises.
- **`CALL_LIST_APPEND`:** the append itself under the list's lock, taken without blocking.
- **The direct entry.** A jitted caller's direct call used to run the callee's frame through `_PyEval_EvalFrame`. The
  hook's lock-free fast path is now factored out and entered directly, with the same checks: the JIT on for this
  thread, the code state, READY, monitoring, the tier-up count. An almost empty callee went from 62 to 51 ns per loop
  item, against the interpreter's 46. Link-time optimization was tried for the remaining layers and measured slower.

## Reads

- **Subscripts:** `BINARY_OP_SUBSCR_LIST_INT` and `_TUPLE_INT` inline, and `STORE_SUBSCR_LIST_INT` through a
  helper. A list is read as the free-threaded build reads it: owned or shared, size, then capacity, then
  try-incref-compare. That logic is transcribed, because `_PyList_GetItemRef` is not exported.
- **Module attributes** (`LOAD_ATTR_MODULE`): `bisect.bisect` reads the module's dict through a self-filling cell, as
  a global load reads globals. A name the module type itself defines (`__class__`, `__dict__`) is never filled. fasta:
  1.24× → 1.13×.
- **NamedTuple fields by index.** A name resolving to collections' `_tuplegetter` is planned as (type version,
  index). The read guards the index against the tuple's size, because a tuple subclass instance can be shorter than
  its fields. The same entry serves an inlined method's self and argument reads, so NamedTuple methods inline.

## NamedTuples constructed directly

CALL-site feedback now records a class when one is called (metaclass exactly `type`), as well as a function's code.
A site that always called one NamedTuple class with exactly its fields is planned when two conditions hold:

- the class's `__new__` is the generated `lambda _cls, a, b: _tuple_new(_cls, (a, b))`, recognized by structure,
  not name;
- the class has no `__init__`.

The generated code guards the class's identity and version. `paal_new_tuple_record` then checks three more things:

- the function still runs the planned code;
- monitoring doesn't want that code's events;
- the function's private namespace still maps `_tuple_new` to `tuple.__new__`, read through a cell as a global load
  reads one.

Then it does `tuple_subtype_new`'s own steps. ray_nt: 0.63× → 0.31×.

## Dataclasses constructed directly

A CALL that always constructed one class with exactly its fields is also planned when the class's `__init__` has the
dataclass-generated shape, recognized by structure: each parameter stored, in order, to a field. That means either
`__dataclass_builtins_object__.__setattr__(self, 'f', f)` from a closure cell holding `object` (the frozen form), or
`self.f = f`. The class must also use object's own `__new__`, not be abstract, and have no `__post_init__`.

Each field's store is planned as `PyObject_GenericSetAttr` would make it in a fresh instance
(`_rt.plan_field_store`): a writable object member (`slots=True`), or, with no data descriptor on the name, the inline
values at the name's shared-keys index. The frozen form also needs `object.__setattr__`'s hackcheck to pass plainly.

`paal_new_dataclass` checks three things:

- the function still runs the planned code;
- monitoring doesn't want its events;
- the frozen form's cell still holds `object`.

Then it allocates and stores each field. The object is fresh, so no lock is needed, and inline values are entered in
insertion order.

The same recognition accepts hand-written `__init__`s that only store fields: arguments in any order, and code
constants (`self.link = None`, `self.count = 0`). Each planned store names its source, an argument index or the
constant itself. The scheduler's `Packet` now constructs directly: 1.22× → 1.13×. ray_dc: 0.84× → 0.40×. records keeps the ordinary path: its classes validate in `__post_init__`,
and a raising validator's traceback must keep `__init__`'s frame.

The bench segfaulted on the first try. A compiled function's keepalive, everything it bakes by address, was pinned in
its metadata only when the function had a method cache. A dataclass's planned store array in a function without one
was freed. The same gap applied to an inlined callee's code in such a function (doc 43): its guard compares the code's
address, which could have been freed and reused. The keepalive is now pinned whenever it is non-empty.

## Soundness

- **A JIT-thread crash.** A suite worker died inside `type.__subclasses__`, called by the walk that resolves recorded
  type addresses. CPython's `_PyType_GetSubclasses` iterates a subclass dict with no lock, while a class freed on
  another thread removes itself from that dict and frees it once empty. The walk now runs in C inside a
  stop-the-world pause (`_rt.live_types`). This was pre-existing; this stretch's extra readouts made it likelier. It
  did not reproduce on demand.
- **Signal handlers saw stale locals.** The back-edge's periodic check runs pending work, a signal handler handed this
  very frame, while carried locals were still in scratch. The handler read their old boxes, and a value it rebound
  was lost. The slow path now spills around the work, as FOR_ITER's generic path does. Values only, never a crash.
- **The doc-42 flake.** `test_deopt_inside_a_handler_reraises_in_the_interpreter` failed once more: its baseline
  compile ended FAILED. The assertion now carries the failure's reason and detail.
- **The refcount test's block bound** settles callees and waits for the JIT thread before measuring. A late tier-up's
  allocations had counted as leaks under load.

## Next

- **`__post_init__`.** Constructing directly and then calling it is exact until it raises: the traceback would lack
  `__init__`'s frame. Running the validator speculatively, re-running the whole construction in the interpreter if
  it raises, works only for a pure validator; doc 46 asks about it.
- **Doc 46's questions** decide phases 2 and 3.
- **nbody, fannkuch and binary_trees** sit at parity:
  - nbody boxes every float between statements;
  - fannkuch slices lists;
  - binary_trees is recursion over tuples.

  Keeping locals unboxed between statements, outside loops, is the general fix for the first.

The glue fuzzer constructs a NamedTuple and a frozen dataclass directly (12 and 10 planned sites over its first 16
seeds), and its chaos thread swaps the dataclass's `__init__`. 40 seeds and 24 chaos seeds clean.

The refcount test now measures two windows of 2000 rounds and bounds the smaller. A full-suite run once grew by 2539
blocks; alone, and under fuzz load, the growth is 1–6 blocks.

`make check` clean. Full tree (`make test-par`): 2443 passed, 130 skipped, 8 xfailed.
