"""enter.py WORKLOAD [--top N] : how the frames the optimizing tier still enters are reached, and why (docs/71).

Two passes over a `bench real` workload. Under the settled JIT: native entries of every code object, per call of
the workload (what `bench_real calls` counts). Then in the interpreter, under sys.monitoring: every Python frame
started or resumed, by what started it - the instruction its caller was at, and for a call the kind of thing called
(a function, a bound method, a class, an instance, a C function that called back). The entries are then shared out
over those kinds, each code object's by how the interpreter reached it - an estimate where a function is reached
more than one way and only some of its sites are spliced.

A call to a function or a bound method is what generated code makes directly (`paal_rt_call_py`), or splices.
Everything else reaches its Python function through C and the eval-frame hook.

Then, for the calls of functions and bound methods that are still entered: why each call site has no splice - what
the caller's compile recorded for it (`inline_refused` in its metadata), or that it is spliced there and entered
all the same (a guard that misses), or that no callee was known at the site at all.
"""
import collections
import dis
import os
import sys
import time
import types


sys.path.insert(0, os.getcwd())

_GEN = 0x20 | 0x80 | 0x200
_C_KINDS = (
    types.BuiltinFunctionType, types.MethodDescriptorType, types.WrapperDescriptorType, types.MethodWrapperType,
    types.ClassMethodDescriptorType,
)


def _opname(frame):
    return dis.opname[frame.f_code.co_code[frame.f_lasti]]


def profile(fn, a):
    """{code: Counter[kind]} for one call of the workload, interpreted."""
    mon = sys.monitoring
    tool = 3
    seen: dict = collections.defaultdict(collections.Counter)
    sites: dict = collections.defaultdict(collections.Counter)   # callee -> {(caller code, CALL offset): frames}
    calls: dict = {}   # id(frame) -> (offset of the call it is making, the callable)
    ev = mon.events

    def on_call(code, offset, callable_, arg0):
        calls[id(sys._getframe(1))] = (offset, callable_)

    def kind_of(code, resumed):
        f = sys._getframe(2)
        back = f.f_back
        if back is None:
            return None
        op = _opname(back)
        made = calls.get(id(back))
        c = made[1] if made is not None and made[0] == back.f_lasti else None
        if code.co_flags & _GEN:
            if c is not None and isinstance(c, _C_KINDS):
                return f'generator resumed by C: {getattr(c, "__name__", type(c).__name__)}'
            return f'generator resumed by {op}'
        if c is None:
            return f'{op} -> {code.co_name if code.co_name.startswith("__") else "a function"}'
        if isinstance(c, types.FunctionType):
            if c.__code__ is code:
                if op == 'CALL':
                    sites[code][(back.f_code, back.f_lasti)] += 1
                return f'{op} of a function'
            return f'{op} of a function, through it -> {code.co_name}'
        if isinstance(c, types.MethodType):
            inner = c.__func__
            if isinstance(inner, types.FunctionType) and inner.__code__ is code:
                if op == 'CALL':
                    sites[code][(back.f_code, back.f_lasti)] += 1
                return f'{op} of a bound method'
            return f'{op} of a bound method of {type(inner).__name__} -> {code.co_name}'
        if isinstance(c, type):
            return f'{op} of a class -> {code.co_name if code.co_name.startswith("__") else "other"}'
        if isinstance(c, _C_KINDS):
            return f'C: {getattr(c, "__name__", type(c).__name__)} -> ' \
                   f'{code.co_name if code.co_name.startswith("__") else "a function"}'
        return f'{op} of an instance ({type(c).__name__}) -> {code.co_name}'

    def on_start(code, offset):
        k = kind_of(code, False)
        if k is not None:
            seen[code][k] += 1

    def on_resume(code, offset):
        k = kind_of(code, True)
        if k is not None:
            seen[code][k] += 1

    mon.use_tool_id(tool, 'enter')
    try:
        mon.register_callback(tool, ev.CALL, on_call)
        mon.register_callback(tool, ev.PY_START, on_start)
        mon.register_callback(tool, ev.PY_RESUME, on_resume)
        mon.set_events(tool, ev.CALL | ev.PY_START | ev.PY_RESUME)
        fn(a)
    finally:
        mon.set_events(tool, 0)
        for e in (ev.CALL, ev.PY_START, ev.PY_RESUME):
            mon.register_callback(tool, e, None)
        mon.free_tool_id(tool)
    here = {profile.__code__, on_call.__code__, on_start.__code__, on_resume.__code__, kind_of.__code__,
            _opname.__code__}
    return {c: k for c, k in seen.items() if c not in here}, sites


def entries(fn, a, rounds=20):
    """{code: native entries a call of the workload} under the settled optimizing tier."""
    import gc

    from paal import get_code_state
    from paal import get_compiled_metadata
    from paal.runtime import _RUNTIME
    from paal.testing import jit_session
    from paal.testing import wait_jit_idle

    def codes():
        return [o for o in gc.get_objects() if isinstance(o, types.CodeType)]

    with jit_session(threshold=1, specialize=True, call_stats=True, compile_workers=4):
        quiet = 0
        t0 = time.monotonic()
        while quiet < 4 and time.monotonic() - t0 < 900:
            c0 = _RUNTIME.compiles
            w0 = time.monotonic()
            while time.monotonic() - w0 < 2.0:
                fn(a)
            wait_jit_idle()
            quiet = quiet + 1 if _RUNTIME.compiles == c0 else 0
        all_codes = codes()
        before = {id(c): get_code_state(c)['native_calls'] for c in all_codes}
        for _ in range(rounds):
            fn(a)
        out = {}
        for c in all_codes:
            n = (get_code_state(c)['native_calls'] - before[id(c)]) / rounds
            if n > 0:
                out[c] = n
        keep = ('kind', 'inlined', 'despecialized', 'inline_refused', 'known_calls', 'storms')
        mds = {}
        for c in all_codes:
            md = get_compiled_metadata(c)
            if md is not None:
                mds[c] = {k: md.get(k) for k in keep}
        return out, round(time.monotonic() - t0, 1), mds


def main(argv):
    top = 12
    if '--top' in argv:
        i = argv.index('--top')
        top = int(argv[i + 1])
        del argv[i:i + 2]
    name = argv[0]
    from paal.tools import bench
    from paal.tools.bench_real import REAL_WORKLOADS
    src, arg = REAL_WORKLOADS[name]
    fn, a = bench._make(src, arg)
    for _ in range(20):
        fn(a)
    entered, settle_s, mds = entries(fn, a)
    seen, sites = profile(fn, a)

    frames = collections.Counter()          # kind -> interpreted frames
    still = collections.Counter()           # kind -> entries under the JIT, shared out
    by_kind: dict = collections.defaultdict(list)
    for code, kinds in seen.items():
        total = sum(kinds.values())
        n = entered.get(code, 0.0)
        for k, c in kinds.items():
            frames[k] += c
            still[k] += n * c / total
            if n * c / total >= 0.5:
                by_kind[k].append((n * c / total, c, code))
    unseen = sum(n for c, n in entered.items() if c not in seen)
    all_frames = sum(frames.values())
    all_still = sum(still.values()) + unseen
    print(f'{name}: {all_frames:,} frames started or resumed a call of the workload interpreted; '
          f'{all_still:,.0f} native entries under the settled optimizing tier ({settle_s} s)')
    print(f'{"how the frame is reached":58} {"interpreted":>12} {"still entered":>14} {"of entries":>11}')
    for k, n in sorted(still.items(), key=lambda kv: -kv[1]):
        if frames[k] < all_frames * 0.002 and n < all_still * 0.002:
            continue
        print(f'{k[:58]:58} {frames[k]:12,} {n:14,.0f} {n / all_still:10.1%}')
    if unseen >= 0.5:
        print(f'{"(entered, never started in the profile: a generator made)":58} {"":12} {unseen:14,.0f} '
              f'{unseen / all_still:10.1%}')
    print()
    for k, n in sorted(still.items(), key=lambda kv: -kv[1])[:top]:
        if n < all_still * 0.01:
            continue
        print(f'{k}: {n:,.0f}')
        for share, c, code in sorted(by_kind[k], key=lambda t: -t[0])[:6]:
            where = f'{code.co_filename.rsplit("/", 1)[-1]}:{code.co_firstlineno}'
            print(f'   {share:9,.0f} of {c:6,}  {code.co_qualname} ({where})')

    # the plain calls still entered, by why their site has no splice
    why = collections.Counter()
    examples: dict = collections.defaultdict(collections.Counter)
    for callee, by_site in sites.items():
        n = entered.get(callee, 0.0)
        kinds = seen.get(callee)
        if not n or not kinds:
            continue
        total = sum(kinds.values())
        for (caller, offset), c in by_site.items():
            share = n * c / total
            md = mds.get(caller)
            if md is None:
                r = 'the caller is not compiled'
            elif md['kind'] != 'optimized':
                r = f"the caller is at the {md['kind']} tier"
            elif offset in (md['inlined'] or ()):
                r = 'spliced there, and entered all the same'
            elif offset in (md['despecialized'] or ()):
                r = 'dropped after a deopt storm'
            elif offset in (md['inline_refused'] or {}):
                r = md['inline_refused'][offset]
            elif offset in (md['known_calls'] or ()):
                r = 'called directly, no body considered'
            else:
                r = 'no one callee known at the site'
            why[r] += share
            examples[r][f'{callee.co_qualname} <- {caller.co_qualname}+{offset}'] += share
    all_why = sum(why.values())
    if all_why:
        print()
        print(f'CALL of a function or bound method, still entered ({all_why:,.0f}): why the site has no splice')
        for r, n in why.most_common():
            print(f'{n:10,.0f} {n / all_why:6.1%}  {r}')
            for ex, m in examples[r].most_common(3):
                print(f'{"":19}{m:8,.0f}  {ex}')


if __name__ == '__main__':
    main(sys.argv[1:])
