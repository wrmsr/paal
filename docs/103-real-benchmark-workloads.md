# 103 – The real benchmark suite

`paal.tools.bench_real.workloads` has one importable module per benchmark. The registry selects a module by name
and records the number of units in one timed call. A module can define `work(n)` directly or provide `make_work()`
to prepare reusable inputs before timing and JIT installation. Importing the benchmark harness does not load the
workloads or their optional dependencies. The existing `real` suite and profiling commands use the same registry.

## New workloads

| Name | Work measured |
| --- | --- |
| `http_sha1` | Upload 100 MiB to the SHA-1 demo's asynchronous HTTP pipeline over a socket pair. Each response must contain the pinned digest `710ef2d3c1819a7ee1184742aa3b199766efec92`. The demo's handler and pipeline specification are included because the wheel omits test demos. |
| `minitui_pdcmark` | Feed 32 KiB of Markdown to the pdcmark streaming backend in 292 seeded chunks. Collect settled blocks after each feed and finalize the tail. A separate test compares all 744 blocks to a one-shot parse. |
| `minitui` | Replay paste, motion, search, deletion, undo and insertion through a text area. Lay out the viewport, resolve styled cells and diff successive frames after each key. |
| `qr` | Encode numeric, alphanumeric and URL payloads and write their QR matrices in the compact terminal format. |
| `dataclasses` | Build inventory batches using the in-house dataclasses, including coercion, validation, subclass properties, replacement, mutable default factories, ordering and cached hashes. The module defines the classes once per process. Each batch receives 96 line items and 96 adjusted copies. |
| `docwrap` | Parse, wrap and render nested documentation at several widths. |
| `abnf` | Parse access-log records using the standard grammar interpreter and extract the named fields. |
| `jmespath` | Filter, sort and project service metrics with a compiled query. |
| `jq` | Evaluate a compiled filter over nested orders and collect one result per billable line. |
| `btreeseq` | Splice, replace and delete across a persistent sequence, then read the original and edited revisions. |
| `btreemap` | Insert an index out of order, update and delete keys, scan a range of the original and traverse the edited map in reverse. |
| `cbor` | Round-trip nested binary telemetry through the Python encoder and decoder. |
| `goyaml` | Decode a service manifest with anchors, merge keys, flow collections and block scalars. |
| `reflect` | Compare nested containers, callables and unions in both subtype directions, compute joins and meets, solve generic constraints and inspect inherited method signatures after substitution. |

## Running and checking

```sh
./python -m paal.tools.bench real http_sha1 minitui_pdcmark
./python -m paal.tools.bench_real picture dataclasses
make fix && make check
./python -m pytest -q -n 20 paal/tests/test_bench_real.py paal/tests/test_bench_game.py
```

Validation used the workload expansion on top of `33b6752`, with `omcore` and `omdev` 0.0.75 on CPython 3.15.2t,
amd64 Linux. The tree workloads used the packages' Python backends.
The local interpreter was built without PGO or LTO. Validation focused on workload results and harness integration.
