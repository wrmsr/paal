"""
The code arena (docs/56): compiled code comes from 2 MB chunks - one mapping, one huge page where the kernel gives
one - instead of a mapping per function. Allocations share chunks, a freed one's space is reused, one too large for
a chunk gets a mapping of its own, code written to an allocation runs, a forked child installs code into its own
address space, not its parent's, and a process that loses the means to write into the arena goes back to a mapping
per allocation.
"""
import ctypes as ct
import gc
import subprocess
import sys

import pytest

from .. import _rt


##


_RET_42 = frozendict({
    'amd64': bytes.fromhex('b82a000000c3'),         # mov eax, 42; ret
    'arm64': bytes.fromhex('400580d2c0035fd6'),     # mov x0, #42; ret
})


def _code() -> bytes:
    code = _RET_42.get(_rt.get_build_info()['machine'])
    if code is None:
        pytest.skip('no native backend for this arch')
    return code


def test_allocations_share_chunks_and_run() -> None:
    code = _code()
    chunks_before = _rt.code_arena_stats()['chunks']
    mems = [_rt.CodeMemory(len(code)) for _ in range(64)]
    stats = _rt.code_arena_stats()
    assert stats['forced'] in (True, False)
    assert stats['chunks'] >= 1
    assert stats['chunks'] <= chunks_before + 1  # (at most one new chunk for 64 small allocations)
    assert len({m.addr for m in mems}) == 64
    assert all(m.chunk_base != 0 for m in mems)
    assert len({m.chunk_base for m in mems}) <= max(2, chunks_before + 1)
    for m in mems:
        m.write(0, code)
        m.make_executable()
        assert m.executable
        assert _rt.call_u64_func(m.addr) == 42
        assert ct.string_at(m.addr, len(code)) == code
    with pytest.raises(RuntimeError, match='executable'):  # (made executable, it takes no more writes)
        mems[0].write(0, code)
    with pytest.raises(ValueError, match='bounds'):
        _rt.CodeMemory(len(code)).write(1, code)


def test_freed_space_is_reused() -> None:
    code = _code()
    gc.collect()  # (other tests' code dying inside the windows below would move the numbers)
    before = _rt.code_arena_stats()['used_bytes']
    m = _rt.CodeMemory(4096 * 3)
    held = _rt.code_arena_stats()['used_bytes']
    assert held >= before + 4096 * 3
    del m
    assert _rt.code_arena_stats()['used_bytes'] <= before
    again = _rt.CodeMemory(4096 * 3)
    assert _rt.code_arena_stats()['used_bytes'] <= held
    again.write(0, code)
    again.make_executable()
    assert _rt.call_u64_func(again.addr) == 42
    # many small allocations made and dropped: the arena does not grow
    chunks = _rt.code_arena_stats()['chunks']
    for _ in range(40_000):
        _rt.CodeMemory(200)
    assert _rt.code_arena_stats()['chunks'] <= chunks + 1


def test_an_allocation_larger_than_a_chunk() -> None:
    code = _code()
    gc.collect()
    chunk = _rt.code_arena_stats()['chunk_bytes']
    used = _rt.code_arena_stats()['used_bytes']
    big = _rt.CodeMemory(chunk + 4096)
    assert _rt.code_arena_stats()['used_bytes'] <= used  # (a mapping of its own)
    assert big.chunk_base == 0
    assert big.addr & 4095 == 0
    big.write(chunk, code)
    big.write(0, code)
    big.make_executable()
    assert _rt.call_u64_func(big.addr) == 42
    assert _rt.call_u64_func(big.addr + chunk) == 42


_FORK = r"""
import ctypes as ct, os, sys
from paal import _rt
code = bytes.fromhex(sys.argv[1])
other = bytes.fromhex(sys.argv[2])
parent = _rt.CodeMemory(64)
parent.write(0, code)
parent.make_executable()
spare = _rt.CodeMemory(64)  # allocated before the fork, written by the child only
pid = os.fork()
if pid == 0:
    spare.write(0, other)
    spare.make_executable()
    mine = _rt.CodeMemory(64)
    mine.write(0, other)
    mine.make_executable()
    ok = ct.string_at(spare.addr, len(other)) == other and ct.string_at(mine.addr, len(other)) == other
    os._exit(0 if ok and _rt.call_u64_func(parent.addr) == 42 else 3)
_, status = os.waitpid(pid, 0)
assert os.waitstatus_to_exitcode(status) == 0, status
# what the child wrote went to the child's address space: the parent's copy of that allocation is untouched
assert ct.string_at(spare.addr, len(other)) != other
assert _rt.call_u64_func(parent.addr) == 42
print('ok')
"""


def test_a_forked_child_writes_to_its_own_memory() -> None:
    code = _code()
    other = bytes(reversed(code)) + b'\x90' * 4
    out = subprocess.run(  # noqa: S603
        [sys.executable, '-W', 'ignore', '-c', _FORK, code.hex(), other.hex()],
        capture_output=True, text=True, timeout=120, check=False)
    assert out.returncode == 0 and out.stdout.strip() == 'ok', (out.returncode, out.stdout, out.stderr[-2000:])


_NO_MORE_FILES = r"""
import resource, sys
from paal import _rt
code = bytes.fromhex(sys.argv[1])
first = _rt.CodeMemory(64)
first.write(0, code)
first.make_executable()
if not _rt.code_arena_stats()['forced']:
    print('skip')
    raise SystemExit(0)
# no descriptor can be opened any more: the forced write has lost its file
half = _rt.CodeMemory(8192)
half.write(4096, code)              # (written to the arena ...)
resource.setrlimit(resource.RLIMIT_NOFILE, (0, resource.getrlimit(resource.RLIMIT_NOFILE)[1]))
half.write(0, code)                 # ... and moved out of it, with what it held
half.make_executable()
stats = _rt.code_arena_stats()
later = _rt.CodeMemory(64)
later.write(0, code)
later.make_executable()
ok = (
    stats['off'] is True
    and _rt.code_arena_stats()['used_bytes'] == stats['used_bytes']
    and [_rt.call_u64_func(a) for a in (first.addr, half.addr, half.addr + 4096, later.addr)] == [42] * 4
)
print('ok' if ok else ('bad', stats))
"""


def test_a_process_that_can_no_longer_write_to_the_arena() -> None:
    out = subprocess.run(  # noqa: S603
        [sys.executable, '-W', 'ignore', '-c', _NO_MORE_FILES, _code().hex()],
        capture_output=True, text=True, timeout=120, check=False)
    assert out.returncode == 0, (out.returncode, out.stdout, out.stderr[-2000:])
    assert out.stdout.strip() in ('ok', 'skip'), out.stdout


_FALLBACK = r"""
import gc, resource, sys
from paal import _rt
from paal.testing import drive_to_optimized, jit_session, native_backend
code = bytes.fromhex(sys.argv[1])
# the arena's first chunk is mapped with no descriptor to be had: the probe cannot open its file. (Only where
# there is a probe to defeat: elsewhere - macOS - the arena is this path by construction, and its limits are
# better left alone.)
if sys.platform.startswith('linux'):
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    resource.setrlimit(resource.RLIMIT_NOFILE, (0, hard))
    first = _rt.CodeMemory(64)
    resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))
else:
    first = _rt.CodeMemory(64)
stats = _rt.code_arena_stats()
assert stats['forced'] is False and stats['off'] is False and stats['chunks'] == 1, stats
if stats['map_jit']:
    assert stats['unit_bytes'] == 64
    align_mask = 63
    min_unit = 64
else:
    assert stats['unit_bytes'] >= 4096
    align_mask = 4095
    min_unit = 4096
mems = [first] + [_rt.CodeMemory(64) for _ in range(31)]
assert len({m.addr for m in mems}) == 32 and all(m.addr & align_mask == 0 for m in mems)
assert first.chunk_base != 0 and len({m.chunk_base for m in mems}) == 1
for i, m in enumerate(mems):
    m.write(0, code)
    if i % 2:
        m.make_executable()
        assert _rt.call_u64_func(m.addr) == 42
for i, m in enumerate(mems):  # (the others, written while their neighbours ran)
    if not i % 2:
        m.make_executable()
    assert _rt.call_u64_func(m.addr) == 42
used = _rt.code_arena_stats()['used_bytes']
assert used >= 32 * min_unit
addr = mems[7].addr
del mems[7]
again = _rt.CodeMemory(min_unit)
assert again.addr == addr  # (coalescing free-list reuses the slot just freed)
again.write(0, code)
again.make_executable()
assert _rt.call_u64_func(again.addr) == 42
assert _rt.call_u64_func(mems[6].addr) == 42 and _rt.call_u64_func(mems[7].addr) == 42
# and the JIT itself on such an arena
if native_backend():
    ns = {}
    exec('def f(a, b):\n    t = 0\n    for i in range(a):\n        t += i * b\n    return t\n', ns)
    with jit_session(threshold=1):
        md = drive_to_optimized(ns['f'], 10, 3)
        assert md.get('kind') == 'hir', md.get('kind')
        assert [ns['f'](n, 2) for n in (0, 1, 5, 100)] == [0, 0, 20, 9900]
    assert _rt.code_arena_stats()['forced'] is False
print('ok')
"""


def test_the_arena_without_forced_writes() -> None:
    # (the path of a system with no /proc/self/mem, or one that denies writing through it)
    out = subprocess.run(  # noqa: S603
        [sys.executable, '-W', 'ignore', '-c', _FALLBACK, _code().hex()],
        capture_output=True, text=True, timeout=300, check=False)
    assert out.returncode == 0, (out.returncode, out.stdout, out.stderr[-2000:])
    assert out.stdout.strip() == 'ok', out.stdout


def test_segregated_pools_coalescing_unmap_and_poisoning() -> None:
    code = _code()
    with pytest.raises(ValueError, match='pool'):
        _rt.CodeMemory(64, pool='bogus')

    s = _rt.CodeMemory(128, pool='stubs')
    t = _rt.CodeMemory(128, pool='transient')
    o = _rt.CodeMemory(128, pool='optimized')
    chunk_bytes = _rt.code_arena_stats()['chunk_bytes']
    assert (s.pool, t.pool, o.pool) == ('stubs', 'transient', 'optimized')
    assert all(m.chunk_base != 0 and m.chunk_base <= m.addr < m.chunk_base + chunk_bytes for m in (s, t, o))
    # MAP_JIT chunks on macOS are page-aligned (16 KiB), not 2 MiB-aligned, so compare actual owning chunk bases.
    assert len({s.chunk_base, t.chunk_base, o.chunk_base}) == 3
    del s, t, o

    # Coalescing: three adjacent allocations in `transient`, freed out of order, merge back into one contiguous run.
    u = max(4096, _rt.code_arena_stats()['unit_bytes'])
    a = _rt.CodeMemory(u * 2, pool='transient')
    b = _rt.CodeMemory(u * 2, pool='transient')
    c = _rt.CodeMemory(u * 2, pool='transient')
    if b.addr == a.addr + a.map_size and c.addr == b.addr + b.map_size:
        base_addr = a.addr
        del a
        del c
        del b
        merged = _rt.CodeMemory(u * 6, pool='transient')
        assert merged.addr == base_addr
        sc_before = _rt.code_arena_stats()['reclamation']['sync_core_barriers']
        merged.write(0, code)
        merged.make_executable()
        if sys.platform == 'linux':
            assert _rt.code_arena_stats()['reclamation']['sync_core_barriers'] > sc_before
        assert _rt.call_u64_func(merged.addr) == 42
        del merged
    else:
        del a, b, c

    # Empty chunk unmapping: allocate 3 chunks' worth in `transient`, then drop them all -> excess chunks munmapped.
    before_unmapped = _rt.code_arena_stats()['pools']['transient']['unmapped_chunks']
    big_list = [_rt.CodeMemory(256 * 1024, pool='transient') for _ in range(20)]
    del big_list
    gc.collect()
    after_stats = _rt.code_arena_stats()['pools']['transient']
    assert after_stats['unmapped_chunks'] > before_unmapped
    assert after_stats['empty_chunks'] <= 1
    _rt.reclaim_code_memory(force_poll=True, release_reserve=True)
    assert _rt.code_arena_stats()['pools']['transient']['empty_chunks'] == 0

    # Poisoning freed code overwrites the slot with trap instructions and bumps `poisoned_frees`.
    prev_poison = _rt.set_poison_freed_code(True)
    try:
        # Hold one allocation in `transient` so the chunk stays mapped and readable when inspecting poisoned bytes.
        anchor = _rt.CodeMemory(4096, pool='transient')
        anchor.write(0, code)
        anchor.make_executable()
        victim = _rt.CodeMemory(256, pool='transient')
        victim.write(0, code)
        victim.make_executable()
        assert _rt.call_u64_func(victim.addr) == 42
        vaddr = victim.addr
        p_before = _rt.code_arena_stats()['reclamation']['poisoned_frees']
        del victim
        p_after = _rt.code_arena_stats()['reclamation']['poisoned_frees']
        assert p_after > p_before
        if _rt.code_arena_stats()['forced']:
            expected = (
                b'\x00\x00\x20\xd4' if _rt.get_build_info()['machine'] == 'arm64' else b'\xcc\xcc\xcc\xcc'
            )
            assert ct.string_at(vaddr, 4) == expected
        del anchor
    finally:
        _rt.set_poison_freed_code(prev_poison)
