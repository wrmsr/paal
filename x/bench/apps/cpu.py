"""CPU affinity, mask parsing, and clock helpers (Linux `sched_setaffinity`, safe no-op fallback elsewhere)."""
import os
import time
import typing as ta


##


wall = time.perf_counter
process_cpu = time.process_time
thread_cpu = time.thread_time


def parse_cpu_mask(spec: str) -> tuple[int, ...]:
    """Parse a taskset-style CPU list (e.g. `'0-3'`, `'0,2,4-5'`) into sorted unique CPU IDs."""

    cpus: set[int] = set()
    for part in spec.split(','):
        token = part.strip()
        if not token:
            continue
        if '-' in token:
            pieces = token.split('-')
            if len(pieces) != 2 or not pieces[0] or not pieces[1]:
                raise ValueError(f'invalid CPU range: {token!r}')
            lo = int(pieces[0])
            hi = int(pieces[1])
            if lo < 0 or hi < lo:
                raise ValueError(f'invalid CPU range: {token!r}')
            cpus.update(range(lo, hi + 1))
        else:
            cpu_id = int(token)
            if cpu_id < 0:
                raise ValueError(f'invalid CPU id: {token!r}')
            cpus.add(cpu_id)
    if not cpus:
        raise ValueError(f'empty CPU mask: {spec!r}')
    return tuple(sorted(cpus))


def format_cpu_mask(cpus: ta.Sequence[int]) -> str:
    """Format a sequence of CPU IDs into a compact comma/range list."""

    ordered = sorted(set(cpus))
    if not ordered:
        return ''
    ranges: list[str] = []
    start = ordered[0]
    end = start
    for cpu_id in ordered[1:]:
        if cpu_id == end + 1:
            end = cpu_id
        else:
            ranges.append(f'{start}-{end}' if start != end else str(start))
            start = cpu_id
            end = cpu_id
    ranges.append(f'{start}-{end}' if start != end else str(start))
    return ','.join(ranges)


def get_affinity() -> tuple[int, ...]:
    """Return sorted CPU IDs currently allowed for this process (or `()` on platforms without `sched_getaffinity`)."""

    if hasattr(os, 'sched_getaffinity'):
        return tuple(sorted(os.sched_getaffinity(0)))
    return ()


def set_affinity(cpus: ta.Sequence[int]) -> None:
    """Pin the current thread/process to `cpus` when supported by the OS."""

    if cpus and hasattr(os, 'sched_setaffinity'):
        os.sched_setaffinity(0, set(cpus))


def resolve_masks(
        requested: ta.Sequence[int] | None,
        *,
        uses_server_vcpu: bool = False,
) -> tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...], tuple[int, ...]]:
    """
    Split an affinity mask into `(full_mask, fg_mask, server_mask, worker_mask)`.

    - Single-CPU masks pin foreground, server, and workers to that one vCPU (capacity stress test).
    - Multi-CPU masks give `mask[:1]` to foreground, `mask[1:2]` to the loopback server (if applicable), and the
      remaining vCPUs (`mask[2:]` or `mask[1:]`) to compiler workers.
    """

    full = tuple(sorted(set(requested))) if requested else get_affinity()
    if not full:
        return ((), (), (), ())
    fg = full[:1]
    if uses_server_vcpu:
        server = full[1:2] if len(full) >= 2 else full[:1]
        workers = full[2:] if len(full) >= 3 else (full[1:] if len(full) >= 2 else full[:1])
    else:
        server = ()
        workers = full[1:] if len(full) >= 2 else full[:1]
    return (full, fg, server, workers)
