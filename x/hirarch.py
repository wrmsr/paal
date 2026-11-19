"""hirarch.py PROGRAM [top] : hir's code for arm64 against its code for amd64, function by function, statically.

A real program is warmed natively under hir; every function hir compiled is then generated again, from the same
feedback and plans, for amd64 and for arm64 (as paal/hir/tests/test_cross_arch.py does), and both are
disassembled: instructions, bytes, and what kind of instruction they are - in particular how much of the arm64
code is 64-bit constants being put together (movz / movk / movn), which amd64 does in one instruction and arm64 in
up to four.

    ./python x/hirarch.py http_ping

This is every instruction there is, not the instructions that run: a guide to where arm64's code is fatter, for a
machine nobody here can step on (docs/81: the owner's M4, where hir was slower than the built-in tier).
"""
import collections
import sys


def main() -> None:
    name = sys.argv[1]
    top = int(sys.argv[2]) if len(sys.argv) > 2 else 12

    import gc
    import types

    import paal
    from paal.feedback import feedback_of
    from paal.hir.lifting.errors import HirUnsupportedError
    from paal.hir.profiles.sites import FeedbackProfile
    from paal.hir.runtime.compiling import generate
    from paal.hir.runtime.compiling import plan_sites
    from paal.pyasm.arches import Arch
    from paal.pyasm.disasm.sweeps import disassemble
    from paal.targets import Target
    from paal.testing import wait_jit_idle
    from paal.tools import bench

    src, arg = bench.SUITES['real'][name]
    fn, a = bench._make(src, arg)
    paal.install(threshold=20, compile_workers=4, engine='hir')
    for _ in range(30):
        for _ in range(5):
            fn(a)
        wait_jit_idle(timeout=120.0)

    def profiles(code: types.CodeType):
        fb = feedback_of(paal.get_compiled_metadata(code))
        return FeedbackProfile(fb) if fb is not None else None

    rows = []
    kinds: dict[str, collections.Counter] = {'amd64': collections.Counter(), 'arm64': collections.Counter()}
    seen: set[int] = set()
    for o in gc.get_objects():
        if not isinstance(o, types.FunctionType) or id(o.__code__) in seen:
            continue
        seen.add(id(o.__code__))
        md = paal.get_compiled_metadata(o)
        fb = feedback_of(md)
        if md is None or fb is None or md.get('kind') != 'hir':
            continue
        sizes = {}
        try:
            for arch in ('amd64', 'arm64'):
                gen = generate(
                    o.__code__, FeedbackProfile(fb), target=Target(arch, 'linux'), profiles=profiles,
                    despecialize=frozenset(md.get('despecialized', ())), observed=bool(md.get('observed')),
                    site_plans=plan_sites(
                        o.__code__, fb, callee_feedback=lambda c: feedback_of(paal.get_compiled_metadata(c))))
                decoded = disassemble(Arch(arch), gen.machine, forensic=True)
                for d in decoded:
                    kinds[arch][d.mnemonic or '?'] += 1
                sizes[arch] = (len(decoded), len(gen.machine))
        except HirUnsupportedError:
            continue
        rows.append((o.__code__.co_qualname, sizes['amd64'], sizes['arm64']))
    paal.shutdown()

    amd_i = sum(r[1][0] for r in rows)
    arm_i = sum(r[2][0] for r in rows)
    amd_b = sum(r[1][1] for r in rows)
    arm_b = sum(r[2][1] for r in rows)
    print(f'{name}: {len(rows)} functions hir compiled')
    print(f'  amd64: {amd_i:9d} instructions, {amd_b:9d} bytes')
    print(f'  arm64: {arm_i:9d} instructions, {arm_b:9d} bytes   ({arm_i / amd_i:.2f}x the instructions, '
          f'{arm_b / amd_b:.2f}x the bytes)')
    constants = sum(n for m, n in kinds['arm64'].items() if m in ('movz', 'movk', 'movn'))
    print(f'  arm64 instructions that put a constant together (movz, movk, movn): {constants} '
          f'({100 * constants / arm_i:.1f}%)')
    for arch in ('amd64', 'arm64'):
        total = sum(kinds[arch].values())
        print(f'  {arch}, by mnemonic: ' + ', '.join(
            f'{m} {100 * n / total:.1f}%' for m, n in kinds[arch].most_common(14)))
    print('  the functions, by arm64 instructions:')
    for qualname, amd, arm in sorted(rows, key=lambda r: -r[2][0])[:top]:
        print(f'    {amd[0]:7d} -> {arm[0]:7d}  ({arm[0] / max(1, amd[0]):.2f}x)  {qualname}')


if __name__ == '__main__':
    main()
