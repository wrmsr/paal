# `x.bench.apps`

Isolated application-level JIT benchmarks reproducing real-world web framework setups (Django 6.1.4 and FastAPI 0.170.1)
alongside the six-library `omcore` mix, built with zero pollution of `.venv` and structured for future graduation into
`paal.tools.bench`.

## Workloads

| Canonical name | Aliases | Venv group | Description |
| --- | --- | --- | --- |
| `django:portal` | `django`, `dj1` | `django` | 24-request Django 6.1.4 order portal (Security/Common/Clickjacking/tenant middleware, URL resolution, CBVs, inherited cached locmem templates with includes & URL reversal, JSON API, Form POST validation, 400/403/404). |
| `django:template` | `template`, `tmpl1` | `django` | Django 6.1.4 100x100 template render (`bm_django_template` parity). |
| `fastapi:asgi` | `fastapi`, `fa1` | `fastapi` | 24-request FastAPI 0.170.1 direct-ASGI order API (nested async deps, header/query/path validation, Pydantic v2 models & response filtering, 401/404/422, reused event loop). |
| `fastapi:http` | `http`, `web1` | `fastapi` | FastAPI + Uvicorn + HTTPX loopback benchmark (2x150 concurrent GETs, separate client/server vCPUs). |
| `mixed` | `mix1` | repo `.venv` | Six `omcore` workloads (`http_ping`, `sql_render`, `marshal`, `dataclasses`, `json_stream`, `cbor`) in one VM. |

## Architecture

- **Dependency quarantine:** Each framework lives in its own subpackage (`django/`, `fastapi/`) with a pinned
  `requirements.txt` loaded via `importlib.resources` and installed into an isolated virtualenv under
  `.venv-bench-apps/<group>` (gitignored via `.venv*/`), built from the exact same free-threaded CPython 3.15.3t
  interpreter as `.venv`.
- **Two measurement harnesses:**
  - `warmup` (`x.bench.apps.warmup`): uninterrupted foreground throughput + CPU trajectory from `paal.install()` to
    stable compiler idle (`cold` empty writable Vault, `restart` read-only populated Vault, `bare`, `ceval`, `ro`).
  - `paired` (`x.bench.apps.paired`): two long-lived, separately warmed processes (`py` vs `jit`) pinned to the exact
    same foreground vCPU(s), alternating execution order across `N` windows, followed by `sys.setprofile` call-event
    audits, settled per-code deopt deltas, and native SIGPROF sampling (`x/ipsampler.c`).
- **Reporting (`x.bench.apps.reporting`):** Reproduces the exact `warmup` and `paired` summary metrics as both concise
  tables and structured JSON.

## Usage

```bash
# 1. Inspect available apps and bootstrap isolated per-app virtualenvs
./python -m x.bench.apps list
./python -m x.bench.apps setup

# 2. Verify all workloads pass correctness self-checks
./python -m x.bench.apps check

# 3. (Optional) Build the portable baseline compiler Vault bundle first for preloaded self-accel
./python -m paal.hir.vault bundle --workers 6 --cpu-caps baseline

# 4. Run cold + restart warmup trajectories (pinning fg=CPU 0, compiler workers=CPUs 1-3)
./python -m x.bench.apps warmup django cold \
    --cache-dir .benchmarks/apps/cache-dj1 --cpu-mask 0-3 \
    -o .benchmarks/apps/results/dj1-cold.jsonl
./python -m x.bench.apps warmup django restart \
    --cache-dir .benchmarks/apps/cache-dj1 --cpu-mask 0-3 \
    -o .benchmarks/apps/results/dj1-restart.jsonl

# 5. Run alternating paired steady-state measurements + SIGPROF profile
./python -m x.bench.apps paired django \
    --cache-dir .benchmarks/apps/cache-dj1 --cpu-mask 0-3 \
    --reps 10 --window 0.7 \
    -o .benchmarks/apps/results/dj1-pair.ndjson

# Short-window paired comparison (74 x 90 ms, no sampler)
./python -m x.bench.apps paired fastapi \
    --cache-dir .benchmarks/apps/cache-fa1 --cpu-mask 0-3 \
    --reps 74 --window 0.09 --no-sampler \
    -o .benchmarks/apps/results/fa1-quick.ndjson

# Single-vCPU capacity stress test (reproducing shared1 vs shared3 on CPU 8)
./python -m x.bench.apps warmup fastapi restart \
    --cache-dir .benchmarks/apps/cache-fa1 --cpu-mask 8 --workers 1 --limit 48 \
    -o .benchmarks/apps/results/shared1-restart.jsonl
./python -m x.bench.apps warmup fastapi restart \
    --cache-dir .benchmarks/apps/cache-fa1 --cpu-mask 8 --workers 3 --limit 48 \
    -o .benchmarks/apps/results/shared3-restart.jsonl

# 6. Summarize results
./python -m x.bench.apps summarize .benchmarks/apps/results
./python -m x.bench.apps summarize --json .benchmarks/apps/results
```
