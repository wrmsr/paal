# 150 · A static site and application measurements for the 0.0.2 development tree

2026-12-31. The site in [website/](../website/) is plain HTML, CSS and browser JavaScript. Open
`website/index.html` on disk, or serve the directory with
`python3 -m http.server --bind 127.0.0.1 --directory website`. All asset and page URLs are relative.
There is no frontend build or remote dependency. The older root `tour.html` is separate.

## What the example measures

[cart.py](../website/data/cart.py) runs an ordinary dataclass method in a loop. In the observed Linux amd64 run,
12 batches of 100 calls with a wait for idle after each produced 1,100 native entries into `subtotal` across both
tiers. The counter was enabled just for inspection, so direct entries were off. The optimizing HIR includes the
two unboxes, multiply and add. A float price gave 29.5 and one exit at offset 42. A separate run with an instance
method override gave 123 and one exit at 22. Both kept the 24 from the first item.

To refresh the example, run `./python website/data/cart.py` and `./python website/data/cart.py shadow`. Compare
the trace snapshots with the printed offsets. The checked-in inspector captures the integer profile before the
float call and includes the later event in the trace. Its local path prefixes were stripped. It has small-screen
and keyboard adaptations in the report itself. Preserve those when replacing the snapshot. Recheck the HIR,
assembly and sample counters on both the overview and the compiler tour. The inspector reconstructs code from
the profile, so temporary names, layout and registers are specific to this capture.

## Measurements

Compiler source was master at `cef24bcd`. Built a separate shared CPython 3.15.3t with
`--disable-gil --enable-optimizations --with-lto` and GCC 13.3.0, including the profile training run.
Host was a shared Linux x86-64 Threadripper 3960X. The session used CPUs 12–19 at most. App measurements used
12–15, with foreground work on 12, the loopback server on 13 when used, and three compiler workers sharing the rest.

The app warmup logger still read `_RUNTIME._busy` after worker state moved. The first baseline window raised
`AttributeError`. Updated the logging field to `_RUNTIME._pool._busy`, discarded the incomplete output, and ran
all ten cold and restart trajectories with that change. The settle rule uses `is_idle()` and compile counts.
No changes to the runtime, compiler, workload or statistics.

[benchmarks.html](../website/benchmarks.html) has the exact harness commands. Its timing tables are deliberately
separate. Warm results use 12 alternating pairs per workload. The startup comparison uses a single trajectory
per workload and cache condition. The 18-program `hirbench.py real` comparison runs the in-process checkout
configuration and prints the inverse of the site's ratios. It takes the best of seven rounds.

To audit the app results from the checkout, after installing the development requirements and building the extension,
run the following commands.

```bash
out=$(mktemp -d)
unzip -q website/data/measurements.zip -d "$out"
./python -m x.bench.apps summarize --idle-streak 35 "$out"
```

The ZIP contains the original window rows, summary and library log. Colons in workload filenames became hyphens
for portability. Each chart line plots total cycles through a completed window times median baseline seconds per
cycle, divided by that window's elapsed time since installation. The first baseline window is excluded. When
updating the results, refresh both copies of the overview chart, the five startup plots, tables, text and ZIP.

## Verification

- A clean editable checkout produced the demo inspector and both expected cart results. The same source built
  a stamped wheel with `make -j1 package BUNDLE_WORKERS=6` in isolation. In a fresh environment its default install
  selected prepack, deferred the compiler, reached optimizing HIR and recorded the float exit. No wheel was released.
- The local baseline pack contained 442 artifacts, 269 low-level stubs and one entry stub. Seven candidates were
  uncacheable. The homepage squares count candidates, not code bytes or measured speedup.
- 80 targeted HIR tests passed with `--hir-refs 8`, including inlined calls and loops, deoptimization, exit
  storms, profitability, inlining priority and the escape garden. Six app harness tests and all five app
  correctness checks passed. `make fix` and `make check` passed.
- Re-summarized the extracted archive and compared it with the original summary. Checked the JavaScript with
  `tsc --allowJs --checkJs --noEmit --strict --target es2022`. Chromium checks exercised the pages over local HTTP
  and from disk, navigation, code and data downloads, clipboard actions, chart values, inspection tabs and JSON
  export. Checked internal links and source references against the checkout and ran axe on desktop and mobile.
- [Geist and Geist Mono](https://github.com/vercel/geist-font) are bundled locally with their SIL Open Font
  License. The homepage uses an original generated illustration and a separate SVG logo.
