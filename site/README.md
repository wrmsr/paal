# `paal` Static Website

Zero-dependency, zero-build static website for `paal` (targeting the `0.0.2` / `master` codebase).

## Preview Locally

Because the interactive visualizations use standard ES modules (`*.mjs`), serve the directory over local HTTP (browser
CORS policies block module scripts over `file://`):

```bash
python -m http.server 8080 -d site
```

Then open `http://localhost:8080/`.

## Pages

- `index.html` — Landing page: positioning, above-the-fold Python→HIR→native showcase, PGO+LTO benchmarks,
  quickstart, ecosystem overview, and VM comparison matrix.
- `tour.html` — Deep technical tour: interactive system architecture diagram, 6-example Live Compilation Lab
  (captured directly from `master`), 16-pass HIR pipeline stepper, 209-op HIR explorer, calling conventions & Deopt
  Mini-VM, `paal/llpy` → `llpy2`, pure-Python QBE/ASM backend, GNU C11 `paal/_rt`, 0.0.2 Vault prepack, supporting
  JIT machinery (`paal/tools/c`, dataclasses, `paal/gc`), and live codebase anatomy.
- `journey.html` — Development timeline (docs 00–149), hard lessons ("what we tried and dropped"), honest caveats,
  roadmap beyond `0.0.2`, and contributor quickstart.
