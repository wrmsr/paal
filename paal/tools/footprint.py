"""
What a program executes, exactly (docs/56): its main thread single-stepped through one stretch of work, every program
counter kept. Reports the instructions run and the code behind them - distinct 64-byte cache lines, 4 KB pages - by
region (generated code, libpython, paal's helpers, ...), and the generated code by function: the bytes of each that
actually ran.

    python -m paal.tools.footprint [workload] [--requests N] [--warm-s S]

A sampled profile says where time goes; this says what a request is, to the instruction: how much code (what the
instruction caches and TLB see) and which C functions the instructions outside generated code are in. docs/56: a settled
serving request ran 57% of the interpreter's instructions from five times its code - a megabyte of generated machine
code, executed about once - and 15% of them in paal's own call helpers.

How: the measured process is a fork of this one that asks to be traced (ptrace), prepares its workload - warms the JIT
up - and raises SIGUSR1 before and after the stretch to measure; between the two the parent steps it an instruction at a
time (a few microseconds each: seconds for a request). Only the main thread is traced; compile threads run free. Linux
on amd64 or arm64; the tracer is ctypes over libc's ptrace - no native code of ours.
"""
import array
import bisect
import collections
import ctypes as ct
import gc
import os
import pickle
import platform
import re
import signal
import struct
import sys
import tempfile
import time
import types
import typing as ta

from ..utils import dataclasses as dc


##


_PTRACE_TRACEME = 0
_PTRACE_PEEKUSER = 3
_PTRACE_CONT = 7
_PTRACE_SINGLESTEP = 9
_PTRACE_GETREGSET = 0x4204
_NT_PRSTATUS = 1

_AMD64_RIP_OFFSET = 16 * 8   # user_regs_struct.rip
_ARM64_PC_INDEX = 32         # user_pt_regs: regs[31], sp, pc, pstate

LINE = 64
PAGE = 4096


class Unavailable(Exception):  # noqa: N818
    """This system cannot step a process (not Linux, an architecture not handled, ptrace denied)."""


def _machine() -> str:
    m = platform.machine().lower()
    return {'x86_64': 'amd64', 'aarch64': 'arm64'}.get(m, m)


def _libc() -> ta.Any:
    if not sys.platform.startswith('linux') or _machine() not in ('amd64', 'arm64'):
        raise Unavailable(f'stepping needs Linux on amd64 or arm64, not {sys.platform} {platform.machine()}')
    libc = ct.CDLL(None, use_errno=True)  # type: ignore[unreachable,unused-ignore]
    libc.ptrace.argtypes = [ct.c_long, ct.c_long, ct.c_void_p, ct.c_void_p]
    libc.ptrace.restype = ct.c_long
    return libc


class _Iovec(ct.Structure):
    _fields_ = (('base', ct.c_void_p), ('len', ct.c_size_t))


##


@dc.dataclass(frozen=True, slots=True)
class Region:
    name: str
    instructions: int
    lines: int   # distinct 64-byte lines executed from
    pages: int   # distinct 4 KB pages executed from


@dc.dataclass(frozen=True, slots=True)
class FunctionCode:
    qualname: str
    kind: str          # 'hir' / 'hir_first' / 'rote'
    size: int          # its machine code
    instructions: int  # executed (dynamic)
    executed: int      # bytes of it that ran at least once


@dc.dataclass(frozen=True, slots=True)
class ExecutedCode:
    """One function's machine code and what of it ran (measure(detail=True)): for attributing it (x/hirlines.py)."""

    qualname: str
    kind: str
    entry: int
    code: bytes = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    counts: ta.Mapping[int, int] = (
        dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    )  # offset of an instruction that ran -> how many times


@dc.dataclass(frozen=True, slots=True)
class CFunction:
    library: str       # the region's name ('python', 'paal _rt', 'libc', ...)
    name: str          # from the file's symbol table ('?' where it has no symbol for the address: PLT stubs, mostly)
    instructions: int


@dc.dataclass(frozen=True, slots=True)
class Footprint:
    instructions: int
    # by instructions, descending
    regions: tuple[Region, ...] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    functions: tuple[FunctionCode, ...] = (
        dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    )  # generated code entered, by executed bytes, descending
    c_functions: tuple[CFunction, ...] = (
        dc.field(default=()) | dc.field_options(repr_fn='short')
    )  # the instructions outside generated code, by function, descending
    executed: tuple[ExecutedCode, ...] = (
        dc.field(default=()) | dc.field_options(repr_fn='short')
    )  # (measure(detail=True))

    def region(self, name: str) -> Region:
        return next((r for r in self.regions if r.name == name), Region(name, 0, 0, 0))

    @property
    def lines(self) -> int:
        return sum(r.lines for r in self.regions)

    @property
    def pages(self) -> int:
        return sum(r.pages for r in self.regions)


GENERATED = 'generated code'


def _region_name(perms: str, path: str) -> str | None:
    if 'x' not in perms:
        return None
    if not path:
        return GENERATED  # (anonymous and executable: the code arena, or a mapping per compile)
    if path.startswith('['):
        return path
    base = os.path.basename(path)
    if 'libpython' in base or base.startswith('python'):
        return 'python'
    if base.startswith('_rt.'):
        return 'paal _rt'
    if base.startswith(('libc.', 'libc-')):
        return 'libc'
    return 'other libraries'


def _read_maps(pid: int) -> tuple[list[tuple[int, int, str, str]], dict[str, int]]:
    # the executable regions (lo, hi, name, path), and where each mapped file's offset 0 is (for its symbols)
    out = []
    file_starts: dict[str, int] = {}
    with open(f'/proc/{pid}/maps') as f:
        for line in f:
            parts = line.split(None, 5)
            path = parts[5].strip() if len(parts) > 5 else ''
            lo, hi = (int(x, 16) for x in parts[0].split('-'))
            if path.startswith('/') and int(parts[2], 16) == 0:
                file_starts.setdefault(path, lo)
            name = _region_name(parts[1], path)
            if name is not None:
                out.append((lo, hi, name, path if path.startswith('/') else ''))
    out.sort()
    return out, file_starts


_EHDR = struct.Struct('<16sHHIQQQIHHHHHH')
_PHDR = struct.Struct('<IIQQQQQQ')
_SHDR = struct.Struct('<IIQQQQIIQQ')
_SYM = struct.Struct('<IBBHQQ')
_MANGLED = re.compile(r'_ZL?(\d+)')
_MANGLED_NESTED = re.compile(r'_ZN[rVKRO]*')
_MANGLED_PART = re.compile(r'L?(\d+)')


def _demangle_cpp(name: str) -> str:
    """Shorten plain or namespaced Itanium C++ function symbols (e.g. `_ZN2rt7call_pyE...` -> `rt::call_py`)."""

    m = _MANGLED.match(name)
    if m:
        return name[m.end():m.end() + int(m.group(1))]
    m = _MANGLED_NESTED.match(name)
    if not m:
        return name
    pos = m.end()
    parts: list[str] = []
    while pos < len(name):
        ch = name[pos]
        if ch == 'E':
            return '::'.join(parts) if parts else name
        if ch in 'CD' and pos + 2 < len(name) and name[pos + 1] in '0123' and name[pos + 2] == 'E' and parts:
            parts.append(('~' if ch == 'D' else '') + parts[-1])
            return '::'.join(parts)
        pm = _MANGLED_PART.match(name, pos)
        if not pm:
            return name
        n = int(pm.group(1))
        start = pm.end()
        if start + n > len(name):
            return name
        part = name[start:start + n]
        if part != '_GLOBAL__N_1':
            parts.append(part)
        pos = start + n
    return name


def _elf_functions(path: str) -> tuple[int, list[tuple[int, int, str]]] | None:
    """
    (the first loadable segment's address, the file's function symbols as (address, size, name) sorted) - from
    .symtab where the file has one, else .dynsym; None for anything that is not a readable little-endian ELF64.
    """

    try:
        with open(path, 'rb') as f:
            data = f.read()
        ident, _, _, _, _, phoff, shoff, _, _, phentsize, phnum, shentsize, shnum, _ = _EHDR.unpack_from(data)
        if ident[:6] != b'\x7fELF\x02\x01':
            return None
        first_vaddr = None
        for i in range(phnum):
            p_type, _, _, p_vaddr, *_ = _PHDR.unpack_from(data, phoff + i * phentsize)
            if p_type == 1 and first_vaddr is None:  # PT_LOAD
                first_vaddr = p_vaddr & ~0xFFF
        shdrs = [_SHDR.unpack_from(data, shoff + i * shentsize) for i in range(shnum)]
        tables = [sh for sh in shdrs if sh[1] == 2] or [sh for sh in shdrs if sh[1] == 11]  # SHT_SYMTAB / DYNSYM
        out = []
        for sh in tables:
            strtab = shdrs[sh[6]]
            for off in range(sh[4], sh[4] + sh[5], sh[9] or _SYM.size):
                st_name, st_info, _, st_shndx, st_value, st_size = _SYM.unpack_from(data, off)
                if st_info & 0xF in (2, 10) and st_shndx != 0:  # STT_FUNC / STT_GNU_IFUNC, defined
                    end = data.index(b'\x00', strtab[4] + st_name)
                    name = _demangle_cpp(data[strtab[4] + st_name:end].decode('utf-8', 'replace'))
                    out.append((st_value, st_size, name))
        out.sort()
        return (first_vaddr or 0), out
    except (OSError, struct.error, ValueError, IndexError):
        return None


def _compiled_functions() -> list[tuple[int, int, str, str]]:
    # (entry, size, kind, qualname) of every function with native code attached - in the measured process
    from .. import get_code_state  # noqa: PLC0415
    from .. import get_compiled_metadata  # noqa: PLC0415

    out = []
    seen: set[int] = set()
    for o in gc.get_objects():
        if isinstance(o, types.FunctionType) and id(o.__code__) not in seen:
            seen.add(id(o.__code__))
            md = get_compiled_metadata(o)
            st = get_code_state(o.__code__) or {}
            if md and st.get('entry') and md.get('code_bytes'):
                out.append((st['entry'], md['code_bytes'], str(md.get('kind')), o.__code__.co_qualname))
    return out


def _instruction_starts(code: bytes) -> list[int]:
    from ..asm.arches import Arch  # noqa: PLC0415
    from ..asm.disasm.sweeps import disassemble  # noqa: PLC0415

    arch = Arch.AMD64 if _machine() == 'amd64' else Arch.ARM64
    return [d.address for d in disassemble(arch, code, forensic=True)]


def measure(
        prepare: ta.Callable[[], ta.Callable[[], ta.Any]],
        *,
        max_instructions: int = 200_000_000,
        detail: bool = False,
) -> Footprint:
    """
    Step `prepare()()`: in a forked child, `prepare` readies the work (installs the JIT, warms up - it may start
    threads; the session it installs is left running) and returns the callable whose one call is then stepped.
    Call from a process with no other threads (it forks). Raises Unavailable where a process cannot be traced.
    """

    libc = _libc()
    amd64 = _machine() == 'amd64'
    fd, table_path = tempfile.mkstemp(prefix='paal-footprint-')
    os.close(fd)

    pid = os.fork()
    if pid == 0:
        try:
            if libc.ptrace(_PTRACE_TRACEME, 0, None, None) != 0:
                os._exit(97)  # noqa: SLF001
            os.kill(os.getpid(), signal.SIGSTOP)
            run = prepare()
            root_pkg = __name__.partition('.')[0]
            rt_mod = sys.modules.get(f'{root_pkg}._rt')
            if rt_mod is not None:
                rt_mod.set_thread_disabled(True)
            try:
                # Let any ephemeral scratch compile thread retire before single-stepping begins: its exit under
                # free-threaded CPython sets _PY_EVAL_EXPLICIT_MERGE_BIT on the main thread, which would otherwise
                # land mid-step (PTRACE_SINGLESTEP stretches a 1us loop past the 150ms idle retire window) and trigger
                # a spurious periodic-check handover.
                jit_rt = sys.modules.get(f'{root_pkg}.runtime')
                if jit_rt is not None:
                    rt_obj = getattr(jit_rt, '_RUNTIME', None)
                    runners = getattr(rt_obj, '_runners', ()) if rt_obj is not None else ()
                    if runners and getattr(rt_obj, 'is_idle', lambda: False)():
                        dl = time.monotonic() + 1.0
                        waited = False
                        while any(r.alive for r in runners) and time.monotonic() < dl:
                            waited = True
                            time.sleep(0.01)
                        if waited:
                            time.sleep(0.01)
                with open(table_path, 'wb') as f:
                    pickle.dump(_compiled_functions(), f)
            finally:
                if rt_mod is not None:
                    rt_mod.set_thread_disabled(False)
            signal.raise_signal(signal.SIGUSR1)
            run()
            signal.raise_signal(signal.SIGUSR1)
        finally:
            os._exit(0)  # noqa: SLF001

    pcs = array.array('Q')
    maps: list[tuple[int, int, str, str]] = []
    file_starts: dict[str, int] = {}
    functions: list[tuple[int, int, str, str]] = []
    code: dict[int, bytes] = {}
    try:
        _, status = os.waitpid(pid, 0)
        if os.WIFEXITED(status):
            raise Unavailable(f'the measured process could not be traced (exit {os.WEXITSTATUS(status)})')
        ptrace = libc.ptrace
        waitpid = os.waitpid
        regs = (ct.c_uint64 * 34)()
        iov = _Iovec(ct.addressof(regs), ct.sizeof(regs))
        iov_ref = ct.byref(iov)

        def pc() -> int:
            if amd64:
                return ptrace(_PTRACE_PEEKUSER, pid, _AMD64_RIP_OFFSET, None) & 0xFFFF_FFFF_FFFF_FFFF
            iov.len = ct.sizeof(regs)
            ptrace(_PTRACE_GETREGSET, pid, _NT_PRSTATUS, iov_ref)
            return regs[_ARM64_PC_INDEX]

        phase = 0
        sig = 0  # (the SIGSTOP the child sent itself is not delivered)
        ptrace(_PTRACE_CONT, pid, None, None)
        while True:
            _, status = waitpid(pid, 0)
            if os.WIFEXITED(status) or os.WIFSIGNALED(status):
                break
            sig = os.WSTOPSIG(status)
            if sig == signal.SIGUSR1:  # a marker: never delivered
                phase += 1
                sig = 0
                if phase == 1:
                    maps, file_starts = _read_maps(pid)
                    with open(table_path, 'rb') as table:
                        functions = pickle.load(table)  # noqa: S301
                    with open(f'/proc/{pid}/mem', 'rb', buffering=0) as mem:
                        for entry, size, _, _ in functions:
                            mem.seek(entry)
                            code[entry] = mem.read(size)
            elif sig == signal.SIGTRAP and phase == 1:
                sig = 0
            if phase == 1:
                if len(pcs) >= max_instructions:
                    raise RuntimeError(f'more than {max_instructions} instructions: not a stretch to step')
                pcs.append(pc())
                ptrace(_PTRACE_SINGLESTEP, pid, None, sig)
            else:
                ptrace(_PTRACE_CONT, pid, None, sig)
    finally:
        try:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        except (ProcessLookupError, ChildProcessError):
            pass
        try:
            os.unlink(table_path)
        except OSError:
            pass

    return _report(pcs, maps, file_starts, functions, code, detail=detail)


def _report(
        pcs: ta.Sequence[int],
        maps: list[tuple[int, int, str, str]],
        file_starts: ta.Mapping[str, int],
        functions: list[tuple[int, int, str, str]],
        code: ta.Mapping[int, bytes],
        *,
        detail: bool = False,
) -> Footprint:
    starts = [m[0] for m in maps]
    n: collections.Counter[str] = collections.Counter()
    lines: dict[str, set[int]] = collections.defaultdict(set)
    functions = sorted(functions)
    fstarts = [f[0] for f in functions]
    fpcs: dict[int, collections.Counter[int]] = collections.defaultdict(collections.Counter)
    # each mapped file's symbols, read when first executed from: (bias, [(address, size, name)], [address])
    symbols: dict[str, tuple[int, list[tuple[int, int, str]], list[int]] | None] = {}
    cfn: collections.Counter[tuple[str, str]] = collections.Counter()
    for pc in pcs:
        i = bisect.bisect_right(starts, pc) - 1
        name = maps[i][2] if i >= 0 and pc < maps[i][1] else 'elsewhere'
        n[name] += 1
        lines[name].add(pc // LINE)
        if name == GENERATED:
            j = bisect.bisect_right(fstarts, pc) - 1
            if j >= 0 and pc < functions[j][0] + functions[j][1]:
                fpcs[j][pc - functions[j][0]] += 1
        else:
            path = maps[i][3] if name != 'elsewhere' else ''
            if path and path not in symbols:
                elf = _elf_functions(path) if path in file_starts else None
                symbols[path] = None if elf is None else (
                    file_starts[path] - elf[0], elf[1], [sym[0] for sym in elf[1]])
            table = symbols.get(path)
            sym_name = '?'
            if table is not None:
                addr = pc - table[0]
                k = bisect.bisect_right(table[2], addr) - 1
                if k >= 0 and addr < table[1][k][0] + max(1, table[1][k][1]):
                    sym_name = table[1][k][2]
            cfn[(name, sym_name)] += 1

    regions = tuple(
        Region(name, count, len(lines[name]), len({ln * LINE // PAGE for ln in lines[name]}))
        for name, count in n.most_common()
    )

    fns = []
    for j, offs in fpcs.items():
        entry, size, kind, qualname = functions[j]
        ins = _instruction_starts(code[entry]) if entry in code else []
        executed = 0
        for off in offs:
            k = bisect.bisect_right(ins, off) - 1
            if k >= 0 and ins[k] == off:
                executed += (ins[k + 1] if k + 1 < len(ins) else size) - off
        fns.append(FunctionCode(qualname, kind, size, sum(offs.values()), executed))
    fns.sort(key=lambda f: -f.executed)
    c_functions = tuple(CFunction(lib, sym, count) for (lib, sym), count in cfn.most_common())
    ran = tuple(
        ExecutedCode(functions[j][3], functions[j][2], functions[j][0], code[functions[j][0]], dict(offs))
        for j, offs in fpcs.items() if functions[j][0] in code
    ) if detail else ()
    return Footprint(len(pcs), regions, tuple(fns), c_functions, ran)


def render(fp: Footprint, *, top: int = 12) -> str:
    out = [
        f'{fp.instructions} instructions from {fp.lines} cache lines ({fp.lines * LINE // 1024} KB), {fp.pages} pages',
        f'  {"region":18} {"instructions":>12} {"share":>6} {"lines":>7} {"KB":>6} {"pages":>6}',
    ]
    out.extend(
        f'  {r.name:18} {r.instructions:12d} {100 * r.instructions / max(1, fp.instructions):5.1f}% '
        f'{r.lines:7d} {r.lines * LINE // 1024:6d} {r.pages:6d}'
        for r in fp.regions
    )
    if fp.functions:
        executed = sum(f.executed for f in fp.functions)
        gen = fp.region(GENERATED)
        out.append(
            f'  generated code: {len(fp.functions)} functions entered, {sum(f.size for f in fp.functions) // 1024} KB '
            f'of machine code; {executed // 1024} KB of it executed, on {gen.lines * LINE // 1024} KB of cache lines')
        out.extend(
            f'    {f.executed:7d} B of {f.size:7d}  {f.instructions:8d} instructions  {f.kind:9} {f.qualname}'
            for f in fp.functions[:top]
        )
    if fp.c_functions:
        out.append('  outside generated code, by function:')
        out.extend(
            f'    {c.instructions:8d} {100 * c.instructions / max(1, fp.instructions):5.1f}%  {c.library:16} {c.name}'
            for c in fp.c_functions[:top]
        )
    return '\n'.join(out)


##


def _prepare_workload(name: str, requests: int, warm_s: float, jit: bool) -> ta.Callable[[], ta.Callable[[], ta.Any]]:
    def prepare() -> ta.Callable[[], ta.Any]:
        from .. import install  # noqa: PLC0415
        from ..testing import wait_jit_idle  # noqa: PLC0415
        from .bench import bench  # noqa: PLC0415
        from .bench.bench_real import REAL_WORKLOADS  # noqa: PLC0415

        src, arg = REAL_WORKLOADS[name]
        fn, a = bench._make(src, arg)  # noqa: SLF001
        if jit:
            install(threshold=20, compile_workers=4)
            end = time.monotonic() + warm_s
            while time.monotonic() < end:
                fn(a)
            for _ in range(3):
                wait_jit_idle()
                for _ in range(300):
                    fn(a)
            wait_jit_idle()
        else:
            for _ in range(200):
                fn(a)
        for _ in range(20):
            fn(requests)
        return lambda: fn(requests)

    return prepare


def _main(argv: list[str]) -> None:
    import argparse  # noqa: PLC0415

    from .bench.bench_real import REAL_WORKLOADS  # noqa: PLC0415

    ap = argparse.ArgumentParser(prog='python -m paal.tools.footprint', description=(__doc__ or '').split('\n\n')[0])
    ap.add_argument('workload', nargs='?', default='http_ping', choices=sorted(REAL_WORKLOADS) or None)
    ap.add_argument('--requests', type=int, default=1, help='units of work in the stepped stretch (default 1)')
    ap.add_argument('--warm-s', type=float, default=150.0, help='seconds of warm-up under the JIT (default 150)')
    ap.add_argument('--top', type=int, default=12, help='functions listed (default 12)')
    args = ap.parse_args(argv)
    for jit in (False, True):
        print(f'== {args.workload}, {"paal" if jit else "the interpreter"}: {args.requests} request(s)', flush=True)
        fp = measure(_prepare_workload(args.workload, args.requests, args.warm_s, jit))
        print(render(fp, top=args.top), flush=True)


if __name__ == '__main__':
    _main(sys.argv[1:])
