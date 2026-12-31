"""
Reproducible standalone & integrated benchmark for `paal/asm` (amd64 + arm64).

Measures every layer of `paal/asm` on real QBE-emitted instruction streams (13 mixed jitcases spanning small, medium,
and large functions) plus focused micro-benchmarks, printing byte hashes to guarantee byte-identical output across runs:

    ./python x/asmbench.py [--repeat 3] [--json out.json]
"""
import argparse
import hashlib
import json
import sys
import time
import typing as ta

sys.setrecursionlimit(100000)

from paal.asm.arch.amd64.assembler import Amd64Assembler
from paal.asm.arch.amd64.decoding import decode_amd64_instruction
from paal.asm.arch.amd64.encoding import encode_amd64
from paal.asm.arch.amd64.operands import Amd64Memory
from paal.asm.arch.amd64.registers import Amd64Registers as R64
from paal.asm.arch.amd64.relocationkinds import Amd64RelocationKind
from paal.asm.arches import Arch
from paal.asm.arch.arm64.assembler import Arm64Assembler
from paal.asm.arch.arm64.decoding import decode_arm64_word
from paal.asm.arch.arm64.encoding import encode_arm64
from paal.asm.arch.arm64.immediates import encode_logical_immediate
from paal.asm.arch.arm64.lite.fields import Arm64RelocationKind
from paal.asm.arch.arm64.operands import Arm64MemOffset
from paal.asm.arch.arm64.registers import Arm64Registers as A64
from paal.asm.buffers import CodeBuffer
from paal.asm.fragments import Fragment
from paal.asm.linking import Amd64Linker
from paal.asm.linking import Arm64Linker
from paal.asm.linking import resolve_fragment
from paal.asm.objfmts.elf.writing import ElfWriter
from paal.asm.relocations import Relocation
from paal.asm.sections import SectionKind
from paal.asm.text import backends as text_backends
from paal.asm.text.parsing import assemble_text
from paal.mir import backend
from paal.qbe.arch.amd64 import asmemit as qbe_amd64_asmemit
from paal.qbe.arch.arm64 import asmemit as qbe_arm64_asmemit
from paal.qbe.emit.asm import AsmOut
from paal.tools.bench import bench_qbe
from paal.tools.interpreter import interpreter_build


def _select_corpus() -> list[tuple[str, int, list[ta.Any]]]:
    all_cases = bench_qbe.cases()
    loaded = [
        (c.name, bench_qbe.read_il(c.path).count('\n'), bench_qbe.read_records(c.path))
        for c in all_cases
    ]
    loaded.sort(key=lambda x: x[1])
    small = loaded[:6]
    mid = [x for x in loaded if 800 <= x[1] <= 3000][:4]
    large = [x for x in loaded if 3000 < x[1] <= 12000][:3]
    return small + mid + large


def _best(repeat: int, fn: ta.Callable[[], ta.Any]) -> tuple[float, ta.Any]:
    best = float('inf')
    out = None
    for _ in range(repeat):
        t0 = time.perf_counter()
        out = fn()
        best = min(best, time.perf_counter() - t0)
    return best, out


def _capture_encodes(arch: str, asm_texts: list[tuple[str, str]]) -> list[tuple[str, tuple[ta.Any, ...], bool]]:
    asm_arch = Arch.AMD64 if arch == 'amd64' else Arch.ARM64
    recorded: list[tuple[str, tuple[ta.Any, ...], bool]] = []
    if arch == 'amd64':
        orig = text_backends.encode_amd64

        def cap(mn: str, ops: ta.Sequence[ta.Any] = (), *, lock: bool = False):
            recorded.append((mn, tuple(ops), lock))
            return orig(mn, ops, lock=lock)

        text_backends.encode_amd64 = cap  # type: ignore[assignment]
        try:
            for _, s in asm_texts:
                assemble_text(s, asm_arch)
        finally:
            text_backends.encode_amd64 = orig
    else:
        orig = text_backends.encode_arm64
        orig_patch = text_backends.make_arm64_branch_patch

        def cap(mn: str, ops: ta.Sequence[ta.Any] = ()):
            recorded.append((mn, tuple(ops), False))
            return orig(mn, ops)

        def cap_patch(mn: str, head: ta.Sequence[ta.Any], target: ta.Any):
            real_patch = orig_patch(mn, head, target)
            head_t = tuple(head)

            def wrapped(offset: int, resolve: ta.Any) -> bytes:
                recorded.append((mn, (*head_t, resolve(target) - offset), False))
                return real_patch(offset, resolve)

            return wrapped

        text_backends.encode_arm64 = cap  # type: ignore[assignment]
        text_backends.make_arm64_branch_patch = cap_patch  # type: ignore[assignment]
        try:
            for _, s in asm_texts:
                assemble_text(s, asm_arch)
        finally:
            text_backends.encode_arm64 = orig
            text_backends.make_arm64_branch_patch = orig_patch
    return recorded


def _bench_arch(arch: str, corpus: list[tuple[str, int, list[ta.Any]]], repeat: int) -> dict[str, ta.Any]:
    asm_arch = Arch.AMD64 if arch == 'amd64' else Arch.ARM64
    asm_texts = [(name, backend.records_to_asm(recs, arch)) for name, _, recs in corpus]

    # Warm
    assemble_text(asm_texts[0][1], asm_arch)
    recorded = _capture_encodes(arch, asm_texts)
    n_enc = len(recorded)

    # 1. Text frontend: assemble_text
    def run_text():
        mods = [assemble_text(s, asm_arch) for _, s in asm_texts]
        h = hashlib.sha256()
        total_b = 0
        for m in mods:
            d = m.section(SectionKind.TEXT).data
            total_b += len(d)
            h.update(d)
        return mods, total_b, h.hexdigest()[:16]

    dt_text, (mods, total_bytes, text_hash) = _best(repeat, run_text)

    # 2. Raw encode_* (no memo, no buffer)
    def run_encode():
        h = hashlib.sha256()
        if arch == 'amd64':
            for mn, ops, lock in recorded:
                h.update(encode_amd64(mn, ops, lock=lock)[0])
        else:
            for mn, ops, _ in recorded:
                h.update(encode_arm64(mn, ops)[0])
        return h.hexdigest()[:16]

    dt_enc, enc_hash = _best(repeat, run_encode)

    # 3. Disassembly (decode_*)
    if arch == 'amd64':
        blobs = [m.section(SectionKind.TEXT).data for m in mods]

        def run_decode():
            cnt = 0
            for blob in blobs:
                pos = 0
                n = len(blob)
                while pos < n:
                    d = decode_amd64_instruction(blob, pos)
                    pos += d.length
                    cnt += 1
            return cnt

        dt_dec, n_dec = _best(repeat, run_decode)
    else:
        words = [int.from_bytes(encode_arm64(mn, ops)[0], 'little') for mn, ops, _ in recorded]

        def run_decode():
            for w in words:
                decode_arm64_word(w)
            return len(words)

        dt_dec, n_dec = _best(repeat, run_decode)

    # 4. Integrated direct emit + finish (inside records_to_code, with QBE memo)
    backend.records_to_code(corpus[0][2], arch)
    orig_out_finish = AsmOut.finish
    orig_buf_layout = CodeBuffer._lay_out
    if arch == 'amd64':
        orig_emitfn = qbe_amd64_asmemit._Amd64SysvAsmEmitfn.amd64_sysv_asmemitfn
    else:
        orig_emitfn = qbe_arm64_asmemit._Arm64AsmEmitfn.arm64_asmemitfn

    def run_integrated():
        t_emit = [0.0]
        t_fin = [0.0]
        t_lay = [0.0]

        def w_emit(self, fn):
            t0 = time.perf_counter()
            orig_emitfn(self, fn)
            t_emit[0] += time.perf_counter() - t0

        def w_fin(self, ctx):
            t0 = time.perf_counter()
            r = orig_out_finish(self, ctx)
            t_fin[0] += time.perf_counter() - t0
            return r

        def w_lay(self):
            t0 = time.perf_counter()
            r = orig_buf_layout(self)
            t_lay[0] += time.perf_counter() - t0
            return r

        AsmOut.finish = w_fin  # type: ignore[method-assign]
        CodeBuffer._lay_out = w_lay  # type: ignore[method-assign]
        if arch == 'amd64':
            qbe_amd64_asmemit._Amd64SysvAsmEmitfn.amd64_sysv_asmemitfn = w_emit  # type: ignore[method-assign]
        else:
            qbe_arm64_asmemit._Arm64AsmEmitfn.arm64_asmemitfn = w_emit  # type: ignore[method-assign]

        h = hashlib.sha256()
        try:
            for _, _, recs in corpus:
                h.update(backend.records_to_code(recs, arch))
        finally:
            AsmOut.finish = orig_out_finish  # type: ignore[method-assign]
            CodeBuffer._lay_out = orig_buf_layout  # type: ignore[method-assign]
            if arch == 'amd64':
                qbe_amd64_asmemit._Amd64SysvAsmEmitfn.amd64_sysv_asmemitfn = orig_emitfn  # type: ignore[method-assign]
            else:
                qbe_arm64_asmemit._Arm64AsmEmitfn.arm64_asmemitfn = orig_emitfn  # type: ignore[method-assign]
        return t_emit[0], t_fin[0], t_lay[0], h.hexdigest()[:16]

    best_ef = float('inf')
    best_parts = (0.0, 0.0, 0.0, '')
    for _ in range(repeat):
        parts = run_integrated()
        if parts[0] + parts[1] < best_ef:
            best_ef = parts[0] + parts[1]
            best_parts = parts

    # 5. ELF writer
    writer = ElfWriter(asm_arch)

    def run_elf():
        h = hashlib.sha256()
        for m in mods:
            h.update(writer.write(m))
        return h.hexdigest()[:16]

    dt_elf, elf_hash = _best(repeat, run_elf)

    return {
        'n_enc': n_enc,
        'n_dec': n_dec,
        'code_bytes': total_bytes,
        'text_s': dt_text,
        'text_us': 1e6 * dt_text / n_enc,
        'text_hash': text_hash,
        'enc_s': dt_enc,
        'enc_us': 1e6 * dt_enc / n_enc,
        'enc_hash': enc_hash,
        'dec_s': dt_dec,
        'dec_us': 1e6 * dt_dec / n_dec,
        'elf_s': dt_elf,
        'elf_hash': elf_hash,
        'qbe_emit_s': best_parts[0],
        'qbe_finish_s': best_parts[1],
        'qbe_layout_s': best_parts[2],
        'qbe_hash': best_parts[3],
    }


def _bench_micros(repeat: int) -> dict[str, ta.Any]:
    out: dict[str, ta.Any] = {}

    # 1. Amd64Memory ctor (50k)
    n_mem = 50_000
    dt, _ = _best(repeat, lambda: [Amd64Memory(R64.RBP, None, 1, -16) for _ in range(n_mem)])
    out['amd64_mem_us'] = 1e6 * dt / n_mem

    # 2. encode_logical_immediate (valid + invalid mix, 20k calls)
    sample_imms = [
        0x1, 0x3, 0x7, 0xff, 0xffff, 0x00ff_00ff_00ff_00ff, 0x5555_5555_5555_5555,
        0xffff_ffff_ffff_fff8, 0x8000_0000_0000_0000, 0x7fff_ffff_ffff_ffff,
        0x1234_5678, 0xdead_beef_cafe_babe, 0x0, 0xffff_ffff_ffff_ffff,
        0x0000_00ff_ffff_ff00, 0xf000_0000_0000_000f,
    ]
    n_log = len(sample_imms) * 1000

    def run_logimm():
        s = 0
        for _ in range(1000):
            for v in sample_imms:
                r = encode_logical_immediate(v, width=64)
                if r is not None:
                    s += r
        return s

    dt, log_sum = _best(repeat, run_logimm)
    out['arm64_logimm_us'] = 1e6 * dt / n_log
    out['arm64_logimm_sum'] = log_sum

    # 3. CodeBuffer.finish on realistic 1000-block CFG (amd64 + arm64)
    def run_buf_amd64():
        asm = Amd64Assembler()
        n_blocks = 1000
        hot_n = 600
        cold_n = 400
        labels = [asm.label() for _ in range(n_blocks)]
        body = b'\x48\x8b\x45\xf8' * 7
        for i in range(hot_n):
            asm.bind(labels[i])
            asm.put_bytes(body)
            asm.emit('jne', labels[hot_n + (i % cold_n)])
            if i + 2 < hot_n and (i % 3 == 0):
                asm.emit('je', labels[i + 2])
            if i + 1 < hot_n and (i % 7 == 0):
                asm.align(16)
        for j in range(cold_n):
            asm.bind(labels[hot_n + j])
            asm.put_bytes(body[:16])
            asm.emit('jmp', labels[min(hot_n - 1, j)])
        t0 = time.perf_counter()
        frag = asm.finish()
        return time.perf_counter() - t0, hashlib.sha256(frag.data).hexdigest()[:16]

    best_t = float('inf')
    h_amd = ''
    for _ in range(repeat):
        dt_f, h_amd = run_buf_amd64()
        best_t = min(best_t, dt_f)
    out['buf_1000blk_amd64_ms'] = best_t * 1e3
    out['buf_1000blk_amd64_hash'] = h_amd

    def run_buf_arm64():
        asm = Arm64Assembler()
        n_blocks = 1000
        hot_n = 600
        cold_n = 400
        labels = [asm.label() for _ in range(n_blocks)]
        body = b'\x1f\x20\x03\xd5' * 7
        for i in range(hot_n):
            asm.bind(labels[i])
            asm.put_bytes(body)
            asm.emit('cbnz', A64.X0, labels[hot_n + (i % cold_n)])
            if i + 2 < hot_n and (i % 3 == 0):
                asm.emit('b.eq', labels[i + 2])
        for j in range(cold_n):
            asm.bind(labels[hot_n + j])
            asm.put_bytes(body[:16])
            asm.emit('b', labels[min(hot_n - 1, j)])
        t0 = time.perf_counter()
        frag = asm.finish()
        return time.perf_counter() - t0, hashlib.sha256(frag.data).hexdigest()[:16]

    best_t = float('inf')
    h_arm = ''
    for _ in range(repeat):
        dt_f, h_arm = run_buf_arm64()
        best_t = min(best_t, dt_f)
    out['buf_1000blk_arm64_ms'] = best_t * 1e3
    out['buf_1000blk_arm64_hash'] = h_arm

    # 4. Cascading relaxation chain (n=200, amd64)
    def run_cascade():
        n = 200
        asm = Amd64Assembler()
        lbls = [asm.label() for _ in range(n + 2)]
        body = b'\x90' * 23
        end_lbl = asm.label()
        for i in range(n):
            asm.bind(lbls[i])
            asm.put_bytes(body)
            asm.emit('jne', lbls[i + 6] if i + 6 < n else end_lbl)
        asm.bind(lbls[n])
        asm.put_bytes(b'\x90' * 200)
        asm.bind(end_lbl)
        t0 = time.perf_counter()
        frag = asm.finish()
        return time.perf_counter() - t0, hashlib.sha256(frag.data).hexdigest()[:16]

    best_t = float('inf')
    h_cas = ''
    for _ in range(repeat):
        dt_f, h_cas = run_cascade()
        best_t = min(best_t, dt_f)
    out['buf_cascade200_ms'] = best_t * 1e3
    out['buf_cascade200_hash'] = h_cas

    # 5. In-memory linkers (10,000 relocations)
    n_rel = 10_000
    syms = {'sym': 0x7f00_0001_0000}
    buf = bytes(n_rel * 8)
    rels_amd = tuple(Relocation(i * 8, Amd64RelocationKind.PC32, 'sym', -4) for i in range(n_rel))
    frag_amd = Fragment(buf, rels_amd, {}, 1)
    lnk_amd = Amd64Linker()
    dt, res_amd = _best(repeat, lambda: resolve_fragment(lnk_amd, frag_amd, base=0x7f00_0000_0000, symbols=syms))
    out['linker_amd64_us'] = 1e6 * dt / n_rel
    out['linker_amd64_hash'] = hashlib.sha256(res_amd).hexdigest()[:16]

    rels_arm = tuple(Relocation(i * 8, Arm64RelocationKind.CALL26, 'sym', 0) for i in range(n_rel))
    frag_arm = Fragment(buf, rels_arm, {}, 4)
    lnk_arm = Arm64Linker()
    dt, res_arm = _best(repeat, lambda: resolve_fragment(lnk_arm, frag_arm, base=0x7f00_0000_0000, symbols=syms))
    out['linker_arm64_us'] = 1e6 * dt / n_rel
    out['linker_arm64_hash'] = hashlib.sha256(res_arm).hexdigest()[:16]

    return out


def _main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--repeat', type=int, default=3)
    ap.add_argument('--json', type=str, default='')
    args = ap.parse_args()

    print(interpreter_build())
    corpus = _select_corpus()
    res = {
        'amd64': _bench_arch('amd64', corpus, args.repeat),
        'arm64': _bench_arch('arm64', corpus, args.repeat),
        'micro': _bench_micros(args.repeat),
    }

    for arch in ('amd64', 'arm64'):
        r = res[arch]
        print(f'\n=== {arch} ({r["n_enc"]:,} insns, {r["code_bytes"]:,} B, best of {args.repeat}) ===')
        print(f'  assemble_text : {r["text_s"]*1e3:7.2f} ms | {r["text_us"]:6.2f} us/insn | {r["code_bytes"]/r["text_s"]/1e6:5.2f} MB/s | sha={r["text_hash"]}')
        print(f'  raw encode    : {r["enc_s"]*1e3:7.2f} ms | {r["enc_us"]:6.2f} us/insn | {r["n_enc"]/r["enc_s"]:10,.0f}/s | sha={r["enc_hash"]}')
        print(f'  raw decode    : {r["dec_s"]*1e3:7.2f} ms | {r["dec_us"]:6.2f} us/insn | {r["n_dec"]/r["dec_s"]:10,.0f}/s')
        print(f'  qbe emit+fin  : {(r["qbe_emit_s"]+r["qbe_finish_s"])*1e3:7.2f} ms (emit={r["qbe_emit_s"]*1e3:.2f}, fin={r["qbe_finish_s"]*1e3:.2f}, lay={r["qbe_layout_s"]*1e3:.2f}) | sha={r["qbe_hash"]}')
        print(f'  elf write     : {r["elf_s"]*1e3:7.2f} ms | sha={r["elf_hash"]}')

    m = res['micro']
    print(f'\n=== micro (best of {args.repeat}) ===')
    print(f'  Amd64Memory ctor       : {m["amd64_mem_us"]:6.3f} us/obj')
    print(f'  encode_logical_imm 64  : {m["arm64_logimm_us"]:6.3f} us/call (sum={m["arm64_logimm_sum"]})')
    print(f'  CodeBuf finish 1k amd64: {m["buf_1000blk_amd64_ms"]:6.2f} ms | sha={m["buf_1000blk_amd64_hash"]}')
    print(f'  CodeBuf finish 1k arm64: {m["buf_1000blk_arm64_ms"]:6.2f} ms | sha={m["buf_1000blk_arm64_hash"]}')
    print(f'  CodeBuf cascade200     : {m["buf_cascade200_ms"]:6.2f} ms | sha={m["buf_cascade200_hash"]}')
    print(f'  Amd64Linker.apply      : {m["linker_amd64_us"]:6.3f} us/reloc | sha={m["linker_amd64_hash"]}')
    print(f'  Arm64Linker.apply      : {m["linker_arm64_us"]:6.3f} us/reloc | sha={m["linker_arm64_hash"]}')

    if args.json:
        with open(args.json, 'w') as f:
            json.dump(res, f, indent=2)


if __name__ == '__main__':
    _main()
