# ruff: noqa: ANN001, ANN201, ANN202, S101
"""
Tests verifying `paal/hir/vault` against modern `paal` features:
- `fast_frameless_entry` (`FramelessPart`) disk caching & cross-process reload (including closures + `STORE_DEREF`)
- Pure-Python `paal/llpy` builtins (`all`, `any`, `sum`, `min`, `max`, `list.sort`, `sorted`, `map`, `filter`)
  and inline HIR ops (`IntAbs`, `FloatAbs`, `Ord`, `Chr`, `FloatSqrt`, `VirtualRecord`)
- Strict off-by-default isolation (`import paal` + `paal.install()` never imports `paal.hir.vault`)
"""
import json
import os
import struct
import tempfile
import textwrap

from ._phases import Phases
from ._phases import run_python


##


def test_codecache_off_by_default_and_no_eager_import() -> None:
    script = textwrap.dedent("""
        import sys, paal
        assert 'paal.hir.vault' not in sys.modules
        paal.install()
        try:
            def f(x):
                return x + 1
            for i in range(40):
                assert f(i) == i + 1
            assert 'paal.hir.vault' not in sys.modules
        finally:
            paal.uninstall()
    """)
    p = run_python('-c', script)  # (not one of `Phases`: saying its epoch would import the very package)
    assert p.returncode == 0, f'rc={p.returncode}\n{p.stdout}\n{p.stderr}'


def test_frameless_entry_and_store_deref_cached_cross_process() -> None:
    mod_src = textwrap.dedent("""
        import io
        import struct

        def leaf_arith(a, b):
            return (a * 3 + b) ^ (a - b)

        class StreamBox:
            __slots__ = ('_fp_read', '_fp_write')

            def __init__(self, bio):
                self._fp_read = bio.read
                self._fp_write = bio.write

            def roundtrip(self, s, *, scale=2):
                try:
                    raw = self._fp_read(2)
                    n = self._fp_write(s.encode('utf-8'))
                    return n * scale + (struct.unpack('>H', raw)[0] if len(raw) == 2 else 0)
                except struct.error:
                    return -1

        def make_counter(start):
            acc = start
            def bump(delta):
                nonlocal acc
                acc = acc + delta
                return acc
            return bump

        def drive_frameless(n):
            bump = make_counter(10)
            s = 0
            for i in range(n):
                s += leaf_arith(i, i + 1)
                s += bump(i)
            return s
    """)

    runner = textwrap.dedent("""
        import io, json, sys, time
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import fl_mod

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir-fl-cc')
        paal.install(engine='hir-fl-cc', threshold=4, direct_entries=True)
        try:
            rounds = 14 if phase == 'train' else 6
            res = None
            direct_bump = fl_mod.make_counter(0)
            for _ in range(rounds):
                # Warm leaf_arith and bump directly too so they compile to optimizing with frameless entries
                # even when drive_frameless splices them.
                for j in range(12):
                    fl_mod.leaf_arith(j, j + 1)
                    direct_bump(j)
                    sb = fl_mod.StreamBox(io.BytesIO(b'\\x01\\x02'))
                    sb.roundtrip('hi', scale=3)
                res = fl_mod.drive_frameless(25)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))
            fresh_bump = fl_mod.make_counter(0)
            sb_final = fl_mod.StreamBox(io.BytesIO(b'\\x01\\x02'))
            res = (
                fl_mod.drive_frameless(25) + fl_mod.leaf_arith(7, 3) + fresh_bump(5) + fresh_bump(9) +
                sb_final.roundtrip('ok', scale=4)
            )

            # Inspect leaf_arith, bump (inner code of make_counter), StreamBox.roundtrip, and drive_frameless
            bump_code = next(c for c in fl_mod.make_counter.__code__.co_consts if hasattr(c, 'co_code'))
            info = {}
            for name, code in (
                ('leaf_arith', fl_mod.leaf_arith.__code__),
                ('bump', bump_code),
                ('roundtrip', fl_mod.StreamBox.roundtrip.__code__),
                ('drive_frameless', fl_mod.drive_frameless.__code__),
            ):
                md = paal.get_compiled_metadata(code) or {}
                st = _rt.get_code_state(code)
                info[name] = {
                    'tier': md.get('tier'),
                    'from_cache': bool(md.get('from_disk_cache')),
                    'has_frameless': md.get('frameless_offset') is not None,
                    'deopts': st.get('deopts', 0),
                }
            print('JSON_RESULT:' + json.dumps({
                'res': res,
                'info': info,
                'stats': eng.stats.snapshot(),
                'errors': eng._cache_errors,
            }))
        finally:
            paal.uninstall()
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        with open(f'{mod_dir}/fl_mod.py', 'w', encoding='utf-8') as f:
            f.write(mod_src)

        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors']
        assert tr['info']['leaf_arith']['has_frameless'] is True
        assert tr['info']['bump']['has_frameless'] is True
        assert tr['info']['roundtrip']['has_frameless'] is True, tr['info']
        assert tr['stats']['saved'] >= 4

        rl = run('reload')
        assert not rl['errors']
        assert rl['res'] == tr['res']
        assert rl['info']['leaf_arith']['from_cache'] is True
        assert rl['info']['leaf_arith']['has_frameless'] is True
        assert rl['info']['leaf_arith']['deopts'] == 0
        assert rl['info']['bump']['from_cache'] is True
        assert rl['info']['bump']['has_frameless'] is True
        assert rl['info']['bump']['deopts'] == 0
        assert rl['info']['roundtrip']['from_cache'] is True, rl['info']
        assert rl['info']['roundtrip']['has_frameless'] is True, rl['info']
        assert rl['info']['roundtrip']['deopts'] == 0, rl['info']
        assert rl['info']['drive_frameless']['from_cache'] is True
        assert rl['info']['drive_frameless']['deopts'] == 0


def test_ll_builtins_and_virtual_record_cached_cross_process() -> None:
    mod_src = textwrap.dedent("""
        import dataclasses as dc
        import math

        @dc.dataclass
        class Pair:
            a: int
            b: float

        def use_ll_builtins(xs, s):
            ok_all = all(xs)
            ok_any = any(xs)
            tot = sum(xs, 10)
            lo = min(xs)
            hi = max(xs)
            ys = list(xs)
            ys.sort(key=lambda v: -v)
            zs = sorted(xs, reverse=True)
            mapped = list(map(lambda v: abs(v - 3), xs))
            kept = list(filter(lambda v: v > 1, xs))
            c = ord(s[0]) + len(chr(65 + (tot % 26)))
            p = Pair(tot, math.sqrt(float(abs(tot))))
            return (int(ok_all), int(ok_any), tot, lo, hi, ys[0], zs[0], sum(mapped), len(kept), c, int(p.a + p.b))
    """)

    runner = textwrap.dedent("""
        import json, sys
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import ll_mod

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir-ll-cc')
        paal.install(engine='hir-ll-cc', threshold=4, direct_entries=True, call_stats=True)
        try:
            xs = [4, 1, 5, 2, 3]
            rounds = 24 if phase == 'train' else 6
            res = None
            for _ in range(rounds):
                res = ll_mod.use_ll_builtins(xs, 'Hello')
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))
            res = ll_mod.use_ll_builtins(xs, 'Hello')
            md = paal.get_compiled_metadata(ll_mod.use_ll_builtins.__code__) or {}
            st = _rt.get_code_state(ll_mod.use_ll_builtins.__code__)
            print('JSON_RESULT:' + json.dumps({
                'res': list(res),
                'tier': md.get('tier'),
                'from_cache': bool(md.get('from_disk_cache')),
                'deopts': st.get('deopts', 0),
                'stats': eng.stats.snapshot(),
                'errors': eng._cache_errors,
            }))
        finally:
            paal.uninstall()
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        with open(f'{mod_dir}/ll_mod.py', 'w', encoding='utf-8') as f:
            f.write(mod_src)

        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors']
        assert tr['tier'] == 'optimizing'
        assert tr['stats']['saved'] >= 1

        rl = run('reload')
        assert not rl['errors']
        assert rl['res'] == tr['res']
        assert rl['from_cache'] is True
        assert rl['deopts'] == 0


def test_ll_stubs_disk_cached_zero_qbe_reload() -> None:
    """Verify `paal/llpy` stubs batch into LSM packfiles and cold-reload in Process 2 with 0 QBE calls."""

    script = textwrap.dedent("""
        import json, os, sys
        from paal import _rt
        from paal.hir.vault import CachingSymbolTable, DiskCacheStore
        from paal.llpy.stubs import ensure_loaded
        from paal.qbe import driver as _qd
        from paal.targets import get_native_target

        cache_dir, phase = sys.argv[1], sys.argv[2]
        qbe_calls = [0]
        orig_build = _qd.Driver.build
        def count_build(self, *a, **kw):
            qbe_calls[0] += 1
            return orig_build(self, *a, **kw)
        _qd.Driver.build = count_build

        reg = ensure_loaded()
        sample = [
            'll_int_arith',
            'll_int_bitop',
            'll_isinstance',
            'll_getattr_site',
            'll_close_sr_if_nofin',
            'll_decref_fast',
            'll_builtin_all',
            'll_builtin_list_sort',
            'll_new_dataclass',
            'll_send',
        ]
        store = DiskCacheStore(cache_dir)
        tgt = get_native_target()
        h = CachingSymbolTable(_rt.get_helper_addrs(), store=store, target=tgt, read_only=(phase == 'reload'))
        addrs = {n: h[n] for n in sample}
        usage = store.disk_usage()
        print('JSON_RESULT:' + json.dumps({
            'all_nonzero': all(v > 0 for v in addrs.values()),
            'qbe_calls': qbe_calls[0],
            'n_stubs': usage['stub_entries'],
            'n_packs': usage['pack_files'],
        }))
    """)

    with tempfile.TemporaryDirectory() as d:
        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(script, d, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert tr['all_nonzero'] is True
        assert tr['n_stubs'] >= 10
        assert 1 <= tr['n_packs'] <= 2
        assert tr['qbe_calls'] >= 10

        rl = run('reload')
        assert rl['all_nonzero'] is True
        assert rl['qbe_calls'] == 0, f'expected 0 QBE calls on ll stub reload, got {rl}'


def test_ll_stubs_relocate_all_pointers_os_independently() -> None:
    """
    Regression test for Darwin (which has no `/proc/self/maps`): `_build_ll_stub_part` must relocate every `paal/llpy`
    module pointer constant (e.g. `EMPTY_STR_ADDR`, `ABC_GEN_ADDR`, `ABSENT_KEY_CACHE_ADDR`) into `$__pt` without
    relying on `/proc/self/maps`, and pass the fail-closed constant auditor on both `amd64` and `arm64`.
    """

    from .... import _rt
    from .... import api
    from ....hir.lowering import entries as _entries
    from ....llpy.stubs import ensure_loaded
    from ....symbols import SymbolTable
    from ....targets import Target
    from ....targets import get_native_target
    from ..artifact import RuntimeAddrSlot
    from ..stubs_cache import _build_ll_stub_part

    reg = ensure_loaded()
    api.install(engine='hir', threshold=10**9, compile_workers=0)
    try:
        helpers = SymbolTable(_rt.get_helper_addrs())

        def _stub_res(sub_fn: object) -> int:
            for k, (f, _) in reg._defs.items():  # noqa: SLF001
                if f is sub_fn:
                    return helpers[k]
            sub_name = getattr(sub_fn, '__name__', None)
            if isinstance(sub_name, str) and callable(sub_fn):
                reg.register(sub_name, sub_fn)
                return helpers[sub_name]
            raise KeyError(sub_fn)

        for arch in ('amd64', 'arm64'):
            for name, must_have in (
                ('ll_build_string', 'EMPTY_STR_ADDR'),
                ('ll_isinstance', 'PLAIN_CLASS_CACHE_ADDR'),
                ('ll_getattr_site', 'STR_CLASS_ADDR'),
                ('ll_resolve_method', 'ABSENT_KEY_CACHE_ADDR'),
                ('ll_load_method_cached', 'ABSENT_KEY_CACHE_ADDR'),
                ('ll_builtin_list_sort', 'ERR_LIST_MODIFIED_ADDR'),
            ):
                fn, spec = reg._defs[name]  # noqa: SLF001
                part = _build_ll_stub_part(name, fn, spec, helpers, arch, stub_resolver=_stub_res)
                mod_slots = {
                    s.kind.rsplit(':', 1)[-1]
                    for s in part.patch_slots
                    if isinstance(s, RuntimeAddrSlot) and s.kind.startswith('mod_const:')
                }
                assert must_have in mod_slots, (arch, name, mod_slots)

        # Cross-arch `entries.stubs()` must never poison the native `_STUBS` singleton.
        other_arch = 'arm64' if get_native_target().arch == 'amd64' else 'amd64'
        before = list(_entries._STUBS)  # noqa: SLF001
        _entries.stubs(helpers, Target(other_arch, 'linux'))
        assert list(_entries._STUBS) == before  # noqa: SLF001
    finally:
        api.shutdown()


def test_waves1_to_5_ops_cached_cross_process() -> None:
    """
    Verify all Waves 1-5.5 HIR ops (`ArrayBuf`/`ArrayLen`, `BytesSliceToInt`, `StrOrdItem`, `FloatTrig`,
    `FloatToInt`, `GuardCFunction`, inline probe-0 dict, `Branches` cold-branch pruning) persist to disk
    and reload cleanly across processes with `from_cache=True` and 0 deopts.
    """

    mod_src = textwrap.dedent("""
        import array
        import bisect
        import dataclasses
        import functools
        import math

        @dataclasses.dataclass(order=True, slots=True)
        class OrderKey:
            a: int
            b: str

        class CloneBox:
            __slots__ = ('v',)

            def __init__(self, v):
                self.v = v

            def clone(self):
                c = CloneBox.__new__(CloneBox)
                c.v = self.v
                return c

        class BaseItem:
            BASE_BONUS = 5

            def __init__(self, x):
                self.x = x

            @property
            def score(self):
                return self.x * 2

        class BonusItem(BaseItem):
            @property
            def score(self):
                return super().score + super().BASE_BONUS

        @functools.cache
        def cached_weight(s):
            return len(s) * 7

        def _va_total(*xs):
            t = 0
            for x in xs:
                t += x
            return t

        def va_wrap(*xs):
            return _va_total(*xs) + len(xs)

        def apply_cfunc(fn, x):
            return fn(x)

        def waves_kernel(arr, raw, ba, tup, s, d, t2d, item, flag):
            if flag:
                return -999
            acc = 0.0
            for i in range(len(arr)):
                acc += arr[i]
            bi = int.from_bytes(raw[1:3], 'big')
            ba[0] = (ba[1] + 3) & 0xff
            bsl = ba[0:2]
            ba_v = bsl[0] + (1 if any(bsl) else 0)
            tup2 = (*tup[:1], 99, *tup[2:])
            tup3 = tup2[:2] + tup[1:3]
            tup_v = tup3[1] + len(tup3)
            rep = s * 3
            so = ord(s[0]) + ord(s[1]) + len(rep)
            dv = d['a'] + d.get('b', 0)
            t2v = t2d.get((s, 2), 0) + (1 if (s, 2) in t2d else 0)
            lru_v = cached_weight(s)
            cmp_v = 1 if OrderKey(1, s) < OrderKey(2, s) else 0
            tname_v = len(type(item).__name__)
            sup_v = item.score
            bis_v = bisect.bisect_right(tup, 25) + bisect.bisect_left(tup, 20)
            cl_v = CloneBox(4).clone().v
            comp_v = sum([x + 1 for x in tup])
            va_v = va_wrap(1, 2, 3)
            pe_v = 1 if (s == '' or s == [] or s == {} or s is None) else 2
            tf_c = 0
            try:
                tf_v = d['a']
            finally:
                tf_c += 1
            tr = math.sin(acc) + math.cos(acc) + apply_cfunc(math.sin, 0.5)
            return (
                int(acc * 2.0) + bi + ba_v + tup_v + so + dv + t2v +
                lru_v + cmp_v + tname_v + sup_v + bis_v + cl_v + comp_v + va_v + pe_v + tf_v + tf_c +
                int(tr * 100.0)
            )
    """)

    runner = textwrap.dedent("""
        import array, json, sys
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import waves_mod

        waves_mod.cached_weight('AB')
        waves_mod.cached_weight('AB')

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir-waves-cc')
        paal.install(engine='hir-waves-cc', threshold=4, direct_entries=True, call_stats=True)
        try:
            arr = array.array('d', [1.25, 2.5, 3.75, 4.0])
            raw = b'\\x00\\x01\\x02\\x03'
            ba = bytearray(b'\\x01\\x02\\x03\\x04')
            tup = (10, 20, 30, 40)
            d = {'a': 10, 'b': 20}
            t2d = {('AB', 2): 77}
            item = waves_mod.BonusItem(6)
            rounds = 16 if phase == 'train' else 6
            res = None
            for _ in range(rounds):
                res = waves_mod.waves_kernel(arr, raw, ba, tup, 'AB', d, t2d, item, False)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))
            res = waves_mod.waves_kernel(arr, raw, ba, tup, 'AB', d, t2d, item, False)
            md = paal.get_compiled_metadata(waves_mod.waves_kernel.__code__) or {}
            st = _rt.get_code_state(waves_mod.waves_kernel.__code__)
            print('JSON_RESULT:' + json.dumps({
                'res': res,
                'tier': md.get('tier'),
                'from_cache': bool(md.get('from_disk_cache')),
                'deopts': st.get('deopts', 0),
                'stats': eng.stats.snapshot(),
                'errors': eng._cache_errors,
            }))
        finally:
            paal.shutdown()
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        with open(f'{mod_dir}/waves_mod.py', 'w', encoding='utf-8') as f:
            f.write(mod_src)

        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['tier'] == 'optimizing', tr
        assert tr['stats']['saved'] >= 1, tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert rl['res'] == tr['res'], (rl, tr)
        assert rl['from_cache'] is True, rl
        assert rl['deopts'] == 0, rl


def test_primitive_member_cross_process_vault_reload() -> None:
    """
    Cross-process vault persistence & reload for `LoadMember` (`FieldPlanCheck(plan_kind='member')`) and
    `StoreMember` (`StorePlanCheck(member_kind=...)`, both `STORE_ATTR` and `object.__setattr__`), verifying
    `from_cache=True`, `has_frameless=True`, and `deopts=0` in Process 2.
    """

    mod_src = textwrap.dedent("""
        def member_kernel(zs, co, u, e, k, flag):
            s = 0.0
            for z in zs:
                s += z.real * z.real + z.imag * z.imag
            u.start = u.start + k
            object.__setattr__(u, 'end', u.end + k)
            e.__suppress_context__ = flag
            return (
                int(s * 100.0) + co.co_argcount + co.co_nlocals + (co.co_flags & 1) +
                (u.end - u.start) + (1 if e.__suppress_context__ else 0)
            )
    """)

    runner = textwrap.dedent("""
        import json, sys
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import member_mod

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir-member-cc')
        paal.install(engine='hir-member-cc', threshold=4, direct_entries=True)
        try:
            zs = [complex(i + 0.5, i + 1.25) for i in range(6)]
            co = member_mod.member_kernel.__code__
            rounds = 14 if phase == 'train' else 6
            res = None
            for idx in range(rounds):
                u = UnicodeDecodeError('utf-8', b'abcdef', 1, 5, 'bad')
                e = ValueError('x')
                res = member_mod.member_kernel(zs, co, u, e, 3, (idx & 1) == 0)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))
            u = UnicodeDecodeError('utf-8', b'abcdef', 1, 5, 'bad')
            e = ValueError('x')
            res = member_mod.member_kernel(zs, co, u, e, 3, True)
            assert u.start == 4 and u.end == 8 and e.__suppress_context__ is True
            md = paal.get_compiled_metadata(member_mod.member_kernel.__code__) or {}
            st = _rt.get_code_state(member_mod.member_kernel.__code__)
            print('JSON_RESULT:' + json.dumps({
                'res': res,
                'tier': md.get('tier'),
                'from_cache': bool(md.get('from_disk_cache')),
                'has_frameless': md.get('frameless_offset') is not None,
                'deopts': st.get('deopts', 0),
                'stats': eng.stats.snapshot(),
                'errors': eng._cache_errors,
            }))
        finally:
            paal.shutdown()
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        with open(f'{mod_dir}/member_mod.py', 'w', encoding='utf-8') as f:
            f.write(mod_src)

        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['tier'] == 'optimizing', tr
        assert tr['stats']['saved'] >= 1, tr
        assert tr['has_frameless'] is True, tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert rl['res'] == tr['res'], (rl, tr)
        assert rl['from_cache'] is True, rl
        assert rl['has_frameless'] is True, rl
        assert rl['deopts'] == 0, rl


def test_no_gc_unboxed_dataclass_cross_process_vault_reload_and_layout_invalidation() -> None:
    """
    Verify cross-process Vault reload of functions constructing & reading `@dc.no_gc(True)` + `@dc.unboxed(...)`
    dataclasses (`AllocInstance`, `StoreMember`, `LoadMember`, `CallRecord`, frameless), AND verify that shifting a
    struct field type/offset in Process 3 fails validation closed and cleanly recompiles.
    """

    mod_src_v1 = textwrap.dedent("""\
        from paal.utils import dataclasses as dc

        @dc.dataclass(frozen=True, slots=True)
        @dc.class_options(no_gc=True, unboxed='auto')
        class Point:
            x: float
            y: float
            tag: int = dc.field(default=0) | dc.field_options(unboxed='i32')
            active: bool = True

        @dc.dataclass(frozen=True, slots=True)
        @dc.class_options(no_gc=True)
        class Box:
            a: object
            b: object

        def point_kernel(xs, ys, k):
            acc = 0.0
            last = None
            for i in range(len(xs)):
                p = Point(xs[i], ys[i], k + i, (i & 1) == 0)
                acc += p.x * p.x + p.y * p.y + (p.tag if p.active else 0)
                last = p
            b = Box(last, k)
            return acc + b.b
    """)

    # V2 changes `tag` from `i32` to `i64` AND adds a leading field -> shifts member offsets & member_kind!
    mod_src_v2 = textwrap.dedent("""\
        from paal.utils import dataclasses as dc

        @dc.dataclass(frozen=True, slots=True)
        @dc.class_options(no_gc=True, unboxed='auto')
        class Point:
            x: float
            y: float
            tag: int = 0
            active: bool = True
            pad: int = 0

        @dc.dataclass(frozen=True, slots=True)
        @dc.class_options(no_gc=True)
        class Box:
            a: object
            b: object

        def point_kernel(xs, ys, k):
            acc = 0.0
            last = None
            for i in range(len(xs)):
                p = Point(xs[i], ys[i], k + i, (i & 1) == 0)
                acc += p.x * p.x + p.y * p.y + (p.tag if p.active else 0)
                last = p
            b = Box(last, k)
            return acc + b.b
    """)

    runner = textwrap.dedent("""\
        import gc, json, sys
        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle
        import struct_mod

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir_cache_struct')
        paal.install(threshold=2, engine='hir_cache_struct', direct_entries=True)
        try:
            xs = [float(i) for i in range(8)]
            ys = [float(i + 1) for i in range(8)]
            rounds = 30 if phase in ('train', 'mutated') else 10
            res = 0.0
            for _ in range(rounds):
                res = struct_mod.point_kernel(xs, ys, 5)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))
            p_check = struct_mod.Point(1.0, 2.0, 3, True)
            b_check = struct_mod.Box(p_check, 1)
            md = paal.get_compiled_metadata(struct_mod.point_kernel.__code__) or {}
            st = _rt.get_code_state(struct_mod.point_kernel.__code__)
            print('JSON_RESULT:' + json.dumps({
                'res': res,
                'point_tracked': gc.is_tracked(p_check),
                'box_tracked': gc.is_tracked(b_check),
                'tier': md.get('tier'),
                'from_cache': bool(md.get('from_disk_cache')),
                'has_frameless': md.get('frameless_offset') is not None,
                'deopts': st.get('deopts', 0),
                'stats': eng.stats.snapshot(),
                'errors': eng._cache_errors,
            }))
        finally:
            paal.shutdown()
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        mod_path = f'{mod_dir}/struct_mod.py'
        with open(mod_path, 'w', encoding='utf-8') as f:
            f.write(mod_src_v1)

        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['point_tracked'] is False and tr['box_tracked'] is False, tr
        assert tr['tier'] == 'optimizing', tr
        assert tr['stats']['saved'] >= 1, tr
        assert tr['has_frameless'] is True, tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert rl['res'] == tr['res'], (rl, tr)
        assert rl['point_tracked'] is False and rl['box_tracked'] is False, rl
        assert rl['from_cache'] is True, rl
        assert rl['has_frameless'] is True, rl
        assert rl['deopts'] == 0, rl

        # Rewrite Point layout in-place (same function bytecode for point_kernel!) -> MUST fail closed & recompile.
        with open(mod_path, 'w', encoding='utf-8') as f:
            f.write(mod_src_v2)

        mut = run('mutated')
        assert not mut['errors'], mut
        assert mut['res'] == tr['res'], (mut, tr)
        assert mut['from_cache'] is False, mut
        assert mut['tier'] == 'optimizing', mut
        assert mut['stats']['load_failures'] >= 1, mut


def test_wave3_set_ops_and_virtual_set_iter_cached_cross_process() -> None:
    mod_src = textwrap.dedent("""
        def live_step(dst, s_in, pd, f_set, n):
            for t in s_in:
                if t not in pd:
                    dst.add(t)
            dst |= s_in - pd
            cnt = len(dst & f_set)
            for i in range(n):
                if i in dst:
                    cnt += 1
                else:
                    dst.add(i)
                if (i + 100) in f_set:
                    dst.discard(i)
            tot = 0
            for v in f_set:
                tot += v
            return cnt + tot + len(dst)
    """)

    runner = textwrap.dedent("""
        import json, sys
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import set_mod

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir_cache_sets')
        paal.install(threshold=2, engine='hir_cache_sets', direct_entries=True)
        try:
            s_in = {1, 2, 3, 4, 5, 6, 7, 8}
            pd = {2, 4, 6}
            f_set = frozenset({1, 3, 5, 7, 102})
            rounds = 24 if phase == 'train' else 8
            res = 0
            for _ in range(rounds):
                res = set_mod.live_step({0, 1}, s_in, pd, f_set, 12)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))
            res = set_mod.live_step({0, 1}, s_in, pd, f_set, 12)
            md = paal.get_compiled_metadata(set_mod.live_step.__code__) or {}
            st = _rt.get_code_state(set_mod.live_step.__code__)
            print('JSON_RESULT:' + json.dumps({
                'res': res,
                'tier': md.get('tier'),
                'from_cache': bool(md.get('from_disk_cache')),
                'has_frameless': md.get('frameless_offset') is not None,
                'deopts': st.get('deopts', 0),
                'stats': eng.stats.snapshot(),
                'errors': eng._cache_errors,
            }))
        finally:
            paal.shutdown()
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        with open(f'{mod_dir}/set_mod.py', 'w', encoding='utf-8') as f:
            f.write(mod_src)

        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['tier'] == 'optimizing', tr
        assert tr['stats']['saved'] >= 1, tr
        assert tr['has_frameless'] is True, tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert rl['res'] == tr['res'], (rl, tr)
        assert rl['from_cache'] is True, rl
        assert rl['has_frameless'] is True, rl
        assert rl['deopts'] == 0, rl


def test_wave4_dict_int_borrowed_tuple_and_list_inline_cached_cross_process() -> None:
    mod_src = textwrap.dedent("""
        import collections

        PairNT = collections.namedtuple('PairNT', ('x', 'y'))

        def wave4_kernel(d, fd, xs, tup, nt, n):
            acc = 0
            for i in range(n):
                if i in d:
                    acc += d[i]
                if i not in fd:
                    acc += 1
                acc += d.get(i, 2) + fd.get(i, 3)
                d[i] = i + 1
            for i in range(len(xs)):
                xs[i] = xs[i] + 1
            xs.append(acc)
            a, b = tup
            return acc + a + b + tup[0] + nt.x + nt.y + len(xs)
    """)

    runner = textwrap.dedent("""
        import json, sys
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import w4_mod

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir_cache_w4')
        paal.install(threshold=2, engine='hir_cache_w4', direct_entries=True)
        try:
            fd = frozendict({0: 10, 2: 20, 4: 30})
            nt = w4_mod.PairNT(5, 7)
            rounds = 24 if phase == 'train' else 8
            res = 0
            for _ in range(rounds):
                res = w4_mod.wave4_kernel({0: 1, 1: 2}, fd, [1, 2, 3], (4, 6), nt, 8)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))
            res = w4_mod.wave4_kernel({0: 1, 1: 2}, fd, [1, 2, 3], (4, 6), nt, 8)
            md = paal.get_compiled_metadata(w4_mod.wave4_kernel.__code__) or {}
            st = _rt.get_code_state(w4_mod.wave4_kernel.__code__)
            print('JSON_RESULT:' + json.dumps({
                'res': res,
                'tier': md.get('tier'),
                'from_cache': bool(md.get('from_disk_cache')),
                'has_frameless': md.get('frameless_offset') is not None,
                'deopts': st.get('deopts', 0),
                'stats': eng.stats.snapshot(),
                'errors': eng._cache_errors,
            }))
        finally:
            paal.shutdown()
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        with open(f'{mod_dir}/w4_mod.py', 'w', encoding='utf-8') as f:
            f.write(mod_src)

        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['tier'] == 'optimizing', tr
        assert tr['stats']['saved'] >= 1, tr
        assert tr['has_frameless'] is True, tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert rl['res'] == tr['res'], (rl, tr)
        assert rl['from_cache'] is True, rl
        assert rl['has_frameless'] is True, rl
        assert rl['deopts'] == 0, rl


def test_wave5_guard_version_set_cached_cross_process() -> None:
    """
    Verify Wave 5A (`GuardVersionSet` + `SubtypeTableSpec` + `SubtypeTableSlot`) across processes:
    - Process 1 trains & saves megamorphic slot read/write, unboxed `no_gc` member read/write, inherited method,
      and empty abstract base class (`EmptyBase`) with frameless entry.
    - Process 2 reloads read-only with completely fresh `tp_version_tag`s -> `from_cache=True`, `has_frameless=True`,
      `deopts=0`, exact result.
    - Process 3 shifts `EmptyBase` subclass slot layout -> fails closed cleanly (`from_cache=False`, exact result).
    """

    mod_src_template = textwrap.dedent("""
        from paal.utils import dataclasses as dc

        @dc.dataclass(slots=True)
        @dc.class_options(no_gc=True, unboxed='auto')
        class Base:
            tag: object
            num: int = dc.field(default=0) | dc.field_options(unboxed='i32')
            mark: int = dc.field(default=0) | dc.field_options(unboxed='i32')
            note: object = None

            def score(self, k: int) -> int:
                return self.num + k

        class EmptyBase:
            __slots__ = ()

        SUBS = []
        EMPTY_SUBS = []
        for _i in range(10):
            @dc.dataclass(slots=True)
            @dc.class_options(no_gc=True)
            class _S(Base):
                extra: int = _i
            _S.__name__ = f'Sub{_i}'
            _S.__qualname__ = f'Sub{_i}'
            globals()[f'Sub{_i}'] = _S
            SUBS.append(_S)

            class _E(EmptyBase):
                __slots__ = __EMPTY_SLOTS__
                def __init__(self, val: int) -> None:
                    self.val = val
            _E.__name__ = f'ESub{_i}'
            _E.__qualname__ = f'ESub{_i}'
            globals()[f'ESub{_i}'] = _E
            EMPTY_SUBS.append(_E)

        def w5_kernel(nodes, items, k, label):
            acc = 0
            for n in nodes:
                n.mark = n.num + k
                n.note = label
                acc += len(n.tag) + n.mark + len(n.note) + n.score(k)
            for it in items:
                acc += it.val
            return acc
    """)

    runner = textwrap.dedent("""
        import json, sys
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import w5_mod

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase != 'train'))
        eng = register_engine(cfg, name='hir_cache_w5')
        paal.install(threshold=2, engine='hir_cache_w5', direct_entries=True)
        try:
            nodes = [cls(f's{i}', i + 1) for i, cls in enumerate(w5_mod.SUBS)]
            items = [cls(i * 2 + 1) for i, cls in enumerate(w5_mod.EMPTY_SUBS)]
            rounds = 24 if phase == 'train' else 8
            res = 0
            for _ in range(rounds):
                res = w5_mod.w5_kernel(nodes, items, 5, 'ok')
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))
            res = w5_mod.w5_kernel(nodes, items, 5, 'ok')
            md = paal.get_compiled_metadata(w5_mod.w5_kernel.__code__) or {}
            st = _rt.get_code_state(w5_mod.w5_kernel.__code__)
            print('JSON_RESULT:' + json.dumps({
                'res': res,
                'tier': md.get('tier'),
                'from_cache': bool(md.get('from_disk_cache')),
                'has_frameless': md.get('frameless_offset') is not None,
                'deopts': st.get('deopts', 0),
                'stats': eng.stats.snapshot(),
                'errors': eng._cache_errors,
            }))
        finally:
            paal.shutdown()
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        mod_path = f'{mod_dir}/w5_mod.py'
        with open(mod_path, 'w', encoding='utf-8') as f:
            f.write(mod_src_template.replace('__EMPTY_SLOTS__', "('val', f'e{_i}')"))

        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['tier'] == 'optimizing', tr
        assert tr['stats']['saved'] >= 1, tr
        assert tr['has_frameless'] is True, tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert rl['res'] == tr['res'], (rl, tr)
        assert rl['from_cache'] is True, rl
        assert rl['has_frameless'] is True, rl
        assert rl['deopts'] == 0, rl

        # Process 3: shift EmptyBase subclass slot offset (`pad` before `val`) while keeping w5_kernel bytecode
        # identical! Vault MUST fail closed cleanly (`from_cache=False`, zero errors, exact result).
        with open(mod_path, 'w', encoding='utf-8') as f:
            f.write(mod_src_template.replace('__EMPTY_SLOTS__', "('pad', 'val', f'e{_i}')"))
        # Remove stale pyc so Process 3 imports the modified layout cleanly.
        pycache = f'{mod_dir}/__pycache__'
        if os.path.isdir(pycache):
            for fn in os.listdir(pycache):
                os.unlink(f'{pycache}/{fn}')

        rl_mut = run('reload_mut')
        assert not rl_mut['errors'], rl_mut
        assert rl_mut['res'] == tr['res'], (rl_mut, tr)
        assert rl_mut['from_cache'] is False, rl_mut


def test_wave6_isinstance_pair_cache_and_virtual_set_cached_cross_process() -> None:
    """
    Verify Wave 6A+6B (`INST_YES_ADDR`/`INST_NO_ADDR` relocations + `set_iter_step_inline` `PyMutex_Unlock` reloc)
    across processes: Process 1 trains & saves with frameless entry, Process 2 reloads read-only with `from_cache=True`,
    `has_frameless=True`, `deopts=0`, and exact results.
    """

    mod_src = textwrap.dedent("""
        class BaseOp:
            pass

        class OtherOp:
            pass

        SUBS = [type(f'SubOp{i}', (BaseOp,), {}) for i in range(12)]
        OTHS = [type(f'OthOp{i}', (OtherOp,), {}) for i in range(6)]

        def w6_kernel(items, s_in):
            n = 0
            for x in items:
                if isinstance(x, BaseOp):
                    n += 1
            for v in s_in:
                n += v
            return n
    """)

    runner = textwrap.dedent("""
        import json, sys
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import w6_mod

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase != 'train'))
        eng = register_engine(cfg, name='hir_cache_w6')
        paal.install(threshold=2, engine='hir_cache_w6', direct_entries=True)
        try:
            items = [c() for c in w6_mod.SUBS] + [c() for c in w6_mod.OTHS] + [w6_mod.BaseOp(), 1, 'a']
            s_in = {10, 20, 30, 40, 50, 60}
            rounds = 24 if phase == 'train' else 8
            res = 0
            for _ in range(rounds):
                res = w6_mod.w6_kernel(items, s_in)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))
            res = w6_mod.w6_kernel(items, s_in)
            md = paal.get_compiled_metadata(w6_mod.w6_kernel.__code__) or {}
            st = _rt.get_code_state(w6_mod.w6_kernel.__code__)
            print('JSON_RESULT:' + json.dumps({
                'res': res,
                'tier': md.get('tier'),
                'from_cache': bool(md.get('from_disk_cache')),
                'has_frameless': md.get('frameless_offset') is not None,
                'deopts': st.get('deopts', 0),
                'stats': eng.stats.snapshot(),
                'errors': eng._cache_errors,
            }))
        finally:
            paal.shutdown()
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        with open(f'{mod_dir}/w6_mod.py', 'w', encoding='utf-8') as f:
            f.write(mod_src)

        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['tier'] == 'optimizing', tr
        assert tr['stats']['saved'] >= 1, tr
        assert tr['has_frameless'] is True, tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert rl['res'] == tr['res'], (rl, tr)
        assert rl['from_cache'] is True, rl
        assert rl['has_frameless'] is True, rl
        assert rl['deopts'] == 0, rl


def test_pure_type_callc_array_and_range_cached_cross_process() -> None:
    """
    Cross-process vault round-trip for pure `CallC` (`ll_type_call1/2/3`) on `array.array('I')`,
    `array.array('I', src)`, and escaped `range(...)` objects (verifying relocation, frameless entry, and 0 deopts).
    """

    mod_src = textwrap.dedent("""\
        import array

        def callc_kernel(src: array.array, n: int) -> tuple[int, int]:
            a0 = array.array('I')
            a1 = array.array('I', b'\\x00' * 16)
            a1[0] = src[0] + n
            a2 = array.array('I', a1)
            r = range(1, n + 1, 2)
            return len(a0) + a1[0] + a2[0], r.start + r.stop + r.step
    """)

    runner = textwrap.dedent("""\
        import array, json, sys
        sys.path.insert(0, sys.argv[1])
        cache_dir = sys.argv[2]
        phase = sys.argv[3]

        import callc_mod
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase != 'train'))
        eng = register_engine(cfg, name='hir_cache_callc')
        paal.install(threshold=2, engine='hir_cache_callc', direct_entries=True)
        try:
            src = array.array('I', [7, 11, 13])
            rounds = 24 if phase == 'train' else 8
            res = (0, 0)
            for _ in range(rounds):
                res = callc_mod.callc_kernel(src, 20)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))
            res = callc_mod.callc_kernel(src, 20)
            md = paal.get_compiled_metadata(callc_mod.callc_kernel.__code__) or {}
            st = _rt.get_code_state(callc_mod.callc_kernel.__code__)
            stats_snap = eng.stats.snapshot()
            errs = list(eng._cache_errors)
        finally:
            paal.shutdown()
        print('JSON_RESULT:' + json.dumps({
            'res': list(res),
            'tier': md.get('tier'),
            'from_cache': bool(md.get('from_disk_cache')),
            'has_frameless': md.get('frameless_offset') is not None,
            'deopts': st.get('deopts', 0),
            'stats': stats_snap,
            'errors': errs,
        }))
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        with open(f'{mod_dir}/callc_mod.py', 'w', encoding='utf-8') as f:
            f.write(mod_src)

        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['tier'] == 'optimizing', tr
        assert tr['res'] == [54, 24], tr
        assert tr['stats']['saved'] >= 1, tr
        assert tr['has_frameless'] is True, tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert rl['res'] == [54, 24], rl
        assert rl['from_cache'] is True, rl
        assert rl['has_frameless'] is True, rl
        assert rl['deopts'] == 0, rl


def test_unboxed_int_frameless_cached_cross_process() -> None:
    """
    Cross-process Vault v6 round-trip for typed unboxed-int frameless entries (`fast_unboxed_target`):
    saves `unboxed_sig` + `unboxed_offset`, reloads in a fresh process with 0 deopts, and handles `-1` returns
    cleanly.
    """

    mod_src = textwrap.dedent("""\
        def ub_find(xs: list[int], lo: int, hi: int, target: int) -> int:
            i = lo
            while i < hi:
                if xs[i] == target:
                    return i
                i += 1
            return -1


        def ub_driver(xs: list[int], q: int) -> int:
            a = ub_find(xs, 0, len(xs), q)
            b = ub_find(xs, 0, len(xs), q + 999)
            return a * 100 + b
    """)

    runner = textwrap.dedent("""\
        import json, sys
        sys.path.insert(0, sys.argv[1])
        cache_dir = sys.argv[2]
        phase = sys.argv[3]

        import ub_mod
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase != 'train'))
        eng = register_engine(cfg, name='hir_cache_ub')
        paal.install(threshold=2, engine='hir_cache_ub', direct_entries=True)
        try:
            xs = [10, 20, 30, 40, 50]
            rounds = 24 if phase == 'train' else 8
            res = 0
            for _ in range(rounds):
                res = ub_mod.ub_driver(xs, 30)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))
            res = ub_mod.ub_driver(xs, 30)
            res_miss = ub_mod.ub_driver(xs, 777)
            md_find = paal.get_compiled_metadata(ub_mod.ub_find.__code__) or {}
            md_drv = paal.get_compiled_metadata(ub_mod.ub_driver.__code__) or {}
            st_find = _rt.get_code_state(ub_mod.ub_find.__code__)
            st_drv = _rt.get_code_state(ub_mod.ub_driver.__code__)
            stats_snap = eng.stats.snapshot()
            errs = list(eng._cache_errors)
        finally:
            paal.shutdown()
        print('JSON_RESULT:' + json.dumps({
            'res': res,
            'res_miss': res_miss,
            'find_tier': md_find.get('tier'),
            'find_from_cache': bool(md_find.get('from_disk_cache')),
            'find_ub_sig': int(md_find.get('unboxed_sig') or 0),
            'drv_from_cache': bool(md_drv.get('from_disk_cache')),
            'drv_ub_sig': int(md_drv.get('unboxed_sig') or 0),
            'deopts': st_find.get('deopts', 0) + st_drv.get('deopts', 0),
            'stats': stats_snap,
            'errors': errs,
        }))
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        with open(f'{mod_dir}/ub_mod.py', 'w', encoding='utf-8') as f:
            f.write(mod_src)

        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['find_tier'] == 'optimizing', tr
        assert tr['res'] == 199 and tr['res_miss'] == -101, tr
        assert tr['find_ub_sig'] != 0 and tr['drv_ub_sig'] != 0, tr
        assert tr['stats']['saved'] >= 2, tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert rl['res'] == 199 and rl['res_miss'] == -101, rl
        assert rl['find_from_cache'] is True and rl['drv_from_cache'] is True, rl
        assert rl['find_ub_sig'] == tr['find_ub_sig'] and rl['drv_ub_sig'] == tr['drv_ub_sig'], (rl, tr)
        assert rl['deopts'] == 0, rl


def test_inline_field_virtual_record_cross_process_vault_reload_and_invalidation() -> None:
    """
    Verify cross-process Vault reload of functions using `field_options(inline=True)` + `VirtualRecord(ctor=None)`
    (both primitive `StoreMember` and boxed slot `StoreField` materialization on cold exits), AND verify that changing
    the inlined target dataclass layout in Process 3 fails validation closed and cleanly recompiles.
    """

    mod_src_v1 = textwrap.dedent("""\
        from paal.utils import dataclasses as dc

        @dc.dataclass(frozen=True, slots=True)
        @dc.class_options(no_gc=True, unboxed='auto')
        class Sym:
            type: int = dc.field(default=0) | dc.field_options(unboxed='i32')
            id: int = dc.field(default=0) | dc.field_options(unboxed='i32')

        SYM_ZERO = Sym(0, 0)

        @dc.dataclass(slots=True)
        @dc.class_options(no_gc=True, unboxed='auto')
        class Con:
            kind: int = dc.field(default=0) | dc.field_options(unboxed='i32')
            sym: Sym = dc.field(default=SYM_ZERO) | dc.field_options(inline=True)

        @dc.dataclass(frozen=True, slots=True)
        class TaggedSym:
            name: str
            id: int = dc.field(default=0) | dc.field_options(unboxed='i32')

        @dc.dataclass(slots=True)
        class NamedCon:
            ts: TaggedSym = dc.field() | dc.field_options(inline=True)

        class Sink:
            def __init__(self):
                self.sym = None
                self.ts = None

        def copy_sym(dst, src):
            dst.sym = src.sym

        def copy_named(dst, src):
            dst.ts = src.ts

        def cmp_syms(a, b):
            return a.sym == b.sym
    """)

    # V2 swaps/widens `Sym.type` to `i64` (shifting `Sym` member offsets & kind) with identical caller bytecode!
    mod_src_v2 = mod_src_v1.replace(
        "type: int = dc.field(default=0) | dc.field_options(unboxed='i32')",
        "type: int = dc.field(default=0) | dc.field_options(unboxed='i64')",
    )

    runner = textwrap.dedent("""\
        import json, sys
        sys.path.insert(0, sys.argv[1])
        cache_dir, phase = sys.argv[2], sys.argv[3]

        import inl_mod
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir_cache_inline_vr')
        paal.install(threshold=2, engine='hir_cache_inline_vr', direct_entries=True)
        try:
            c0 = inl_mod.Con(1, inl_mod.Sym(2, 3))
            c1 = inl_mod.Con(5, inl_mod.Sym(6, 7))
            nc0 = inl_mod.NamedCon(inl_mod.TaggedSym('hi', 42))
            nc1 = inl_mod.NamedCon(inl_mod.TaggedSym('lo', 9))
            rounds = 24 if phase != 'reload' else 8
            for _ in range(rounds):
                inl_mod.copy_sym(c1, c0)
                inl_mod.copy_named(nc1, nc0)
                inl_mod.cmp_syms(c0, c1)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))

            md_cs = paal.get_compiled_metadata(inl_mod.copy_sym.__code__) or {}
            md_cn = paal.get_compiled_metadata(inl_mod.copy_named.__code__) or {}
            md_cmp = paal.get_compiled_metadata(inl_mod.cmp_syms.__code__) or {}
            st_cs = _rt.get_code_state(inl_mod.copy_sym.__code__)
            st_cn = _rt.get_code_state(inl_mod.copy_named.__code__)
            st_cmp = _rt.get_code_state(inl_mod.cmp_syms.__code__)
            hot_deopts = st_cs.get('deopts', 0) + st_cn.get('deopts', 0) + st_cmp.get('deopts', 0)

            # Now exercise cold-exit VirtualRecord(ctor=None) materialization on reloaded native code!
            sink = inl_mod.Sink()
            inl_mod.copy_sym(sink, c0)
            inl_mod.copy_named(sink, nc0)
            eq_res = inl_mod.cmp_syms(c0, c1)
            errs = list(eng._cache_errors)
            stats_snap = eng.stats.snapshot()
        finally:
            paal.shutdown()

        print('JSON_RESULT:' + json.dumps({
            'sink_sym': (type(sink.sym).__name__, sink.sym.type, sink.sym.id),
            'sink_ts': (type(sink.ts).__name__, sink.ts.name, sink.ts.id),
            'eq_res': eq_res,
            'cs_cache': bool(md_cs.get('from_disk_cache')),
            'cn_cache': bool(md_cn.get('from_disk_cache')),
            'cmp_cache': bool(md_cmp.get('from_disk_cache')),
            'cs_fl': md_cs.get('frameless_offset') is not None,
            'cn_fl': md_cn.get('frameless_offset') is not None,
            'cmp_fl': md_cmp.get('frameless_offset') is not None,
            'hot_deopts': hot_deopts,
            'stats': stats_snap,
            'errors': errs,
        }))
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        mod_path = f'{mod_dir}/inl_mod.py'
        with open(mod_path, 'w', encoding='utf-8') as f:
            f.write(mod_src_v1)

        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['cs_fl'] and tr['cn_fl'] and tr['cmp_fl'], tr
        assert tr['sink_sym'] == ['Sym', 2, 3], tr
        assert tr['sink_ts'] == ['TaggedSym', 'hi', 42], tr
        assert tr['eq_res'] is True, tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert rl['cs_cache'] and rl['cn_cache'] and rl['cmp_cache'], rl
        assert rl['cs_fl'] and rl['cn_fl'] and rl['cmp_fl'], rl
        assert rl['hot_deopts'] == 0, rl
        assert rl['sink_sym'] == ['Sym', 2, 3], rl
        assert rl['sink_ts'] == ['TaggedSym', 'hi', 42], rl
        assert rl['eq_res'] is True, rl

        # Mutate `Sym` layout -> cached entries referencing `Sym` offsets must fail closed and recompile!
        with open(mod_path, 'w', encoding='utf-8') as f:
            f.write(mod_src_v2)
        v2 = run('v2')
        assert not v2['errors'], v2
        assert not v2['cs_cache'] and not v2['cmp_cache'], v2
        assert v2['sink_sym'] == ['Sym', 2, 3], v2
        assert v2['sink_ts'] == ['TaggedSym', 'hi', 42], v2
        assert v2['eq_res'] is True, v2


def test_nullable_inline_fields_and_frozen_callrecord_cached_cross_process() -> None:
    """
    Cross-process Vault round-trip for nullable `field_options(inline=True)` (`T | None`), jump-threaded
    nullable consumers, and frozen-dataclass `CallRecord` (`ctor.cell_addr != 0`) scalar replacement (`GuardCell` +
    `VirtualRecord`):
    - Trains `make_ins`, `read_ins_local`, `read_ins_attr`, and `copy_null_sym` to Tier 2 (frameless, zero temp allocs).
    - Reloads from disk in a fresh process with 0 hot deopts and exercises cold materialization on reloaded native code.
    - Mutates `Sym` layout (changing member offsets/kinds) with unchanged caller bytecode and verifies fail-closed
      invalidation and clean recompilation.
    """

    mod_src_v1 = textwrap.dedent("""\
        from paal.utils import dataclasses as dc

        @dc.dataclass(frozen=True, slots=True)
        @dc.class_options(no_gc=True)
        class Def:
            name: str
            cls: int

        @dc.dataclass(frozen=True, slots=True)
        @dc.class_options(no_gc=True)
        class Ins:
            op: int
            args: tuple[int, ...] = ()
            dst: Def | None = dc.field(default=None) | dc.field_options(inline=True)

        @dc.dataclass(frozen=True, slots=True)
        @dc.class_options(no_gc=True, unboxed='auto')
        class Sym:
            type: int = dc.field(default=0) | dc.field_options(unboxed='i32')
            id: int = dc.field(default=0) | dc.field_options(unboxed='i32')

        @dc.dataclass(slots=True)
        @dc.class_options(no_gc=True, unboxed='auto')
        class NullCon:
            sym: Sym | None = dc.field(default=None) | dc.field_options(inline=True)

        class Sink:
            def __init__(self):
                self.sym = 'unset'

        def make_ins(op, args, name, cls):
            return Ins(op, args, Def(name, cls))

        def read_ins_local(rec):
            dst = rec.dst
            if dst is None:
                return rec.op
            return len(dst.name) + dst.cls

        def read_ins_attr(rec):
            if rec.dst is not None:
                return len(rec.dst.name) + rec.dst.cls
            return rec.op

        def copy_null_sym(dst, src):
            dst.sym = src.sym
    """)

    mod_src_v2 = mod_src_v1.replace(
        "type: int = dc.field(default=0) | dc.field_options(unboxed='i32')",
        "type: int = dc.field(default=0) | dc.field_options(unboxed='i64')",
    )

    runner = textwrap.dedent("""\
        import json, sys
        sys.path.insert(0, sys.argv[1])
        cache_dir, phase = sys.argv[2], sys.argv[3]

        import null_inl_mod as m
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir_cache_null_inl')
        paal.install(threshold=2, engine='hir_cache_null_inl', direct_entries=True)
        try:
            t0 = (1, 2)
            ins_s = m.Ins(7, t0, m.Def('xy', 3))
            ins_n = m.Ins(7, t0, None)
            c_s = m.NullCon(m.Sym(2, 5))
            c_n = m.NullCon(None)
            c_m = m.NullCon(None)
            rounds = 24 if phase != 'reload' else 8
            for _ in range(rounds):
                m.make_ins(7, t0, 'xy', 3)
                m.read_ins_local(ins_s)
                m.read_ins_local(ins_n)
                m.read_ins_attr(ins_s)
                m.read_ins_attr(ins_n)
                m.copy_null_sym(c_m, c_s)
                m.copy_null_sym(c_m, c_n)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))

            fns = (m.make_ins, m.read_ins_local, m.read_ins_attr, m.copy_null_sym)
            mds = {f.__name__: (paal.get_compiled_metadata(f.__code__) or {}) for f in fns}
            hot_deopts = sum(_rt.get_code_state(f.__code__).get('deopts', 0) for f in fns)

            made = m.make_ins(9, t0, 'abcd', 4)
            r_ls = m.read_ins_local(ins_s)
            r_ln = m.read_ins_local(ins_n)
            r_as = m.read_ins_attr(ins_s)
            r_an = m.read_ins_attr(ins_n)
            sink_s = m.Sink()
            sink_n = m.Sink()
            m.copy_null_sym(sink_s, c_s)
            m.copy_null_sym(sink_n, c_n)
            errs = list(eng._cache_errors)
        finally:
            paal.shutdown()

        print('JSON_RESULT:' + json.dumps({
            'made': [made.op, made.dst.name, made.dst.cls],
            'reads': [r_ls, r_ln, r_as, r_an],
            'sink_s': [type(sink_s.sym).__name__, sink_s.sym.type, sink_s.sym.id],
            'sink_n': sink_n.sym,
            'from_cache': {k: bool(v.get('from_disk_cache')) for k, v in mds.items()},
            'frameless': {k: (v.get('frameless_offset') is not None) for k, v in mds.items()},
            'hot_deopts': hot_deopts,
            'errors': errs,
        }))
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        mod_path = f'{mod_dir}/null_inl_mod.py'
        with open(mod_path, 'w', encoding='utf-8') as f:
            f.write(mod_src_v1)

        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert all(tr['frameless'].values()), tr
        assert tr['made'] == [9, 'abcd', 4], tr
        assert tr['reads'] == [5, 7, 5, 7], tr
        assert tr['sink_s'] == ['Sym', 2, 5] and tr['sink_n'] is None, tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert all(rl['from_cache'].values()), rl
        assert all(rl['frameless'].values()), rl
        assert rl['hot_deopts'] == 0, rl
        assert rl['made'] == [9, 'abcd', 4], rl
        assert rl['reads'] == [5, 7, 5, 7], rl
        assert rl['sink_s'] == ['Sym', 2, 5] and rl['sink_n'] is None, rl

        with open(mod_path, 'w', encoding='utf-8') as f:
            f.write(mod_src_v2)
        v2 = run('v2')
        assert not v2['errors'], v2
        assert not v2['from_cache']['copy_null_sym'], v2
        assert v2['sink_s'] == ['Sym', 2, 5] and v2['sink_n'] is None, v2


def test_soa_views_and_len_dunder_cached_cross_process() -> None:
    """
    `dc.Soa[T]` (`@dc.class_options(soa=True)`) views, hoisted `ArrayBuf` loops, spliced `__len__`,
    and nested inline `Sym` fields survive cross-process Vault save/reload with zero deopts, and invalidate
    cleanly when the underlying dataclass field layout changes.
    """

    mod_src_v1 = textwrap.dedent("""\
        from paal.utils import dataclasses as dc

        @dc.dataclass(frozen=True, slots=True)
        @dc.class_options(no_gc=True, unboxed=True)
        class Sym:
            type: int = dc.field(default=0) | dc.field_options(unboxed='i32')
            id: int = dc.field(default=0) | dc.field_options(unboxed='i32')

        SYM0 = Sym()

        @dc.dataclass(slots=True)
        @dc.class_options(no_gc=True, unboxed=True, soa=True)
        class Row:
            op: int = dc.field(default=0) | dc.field_options(unboxed='i32')
            arg0: int = dc.field(default=0) | dc.field_options(unboxed='u32')
            sym: Sym = dc.field(default=SYM0) | dc.field_options(inline=True)

        def make_rows(n):
            s = dc.Soa(Row)
            for k in range(n):
                s.append(Row(k & 31, k + 1, Sym(k & 3, k * 2)))
            return s

        def sum_rows(rows):
            tot = 0
            for idx in range(len(rows)):
                r = rows[idx]
                s = r.sym
                tot += r.op + r.arg0 + s.type + s.id
            return tot

        def bump_rows(rows):
            for idx in range(len(rows)):
                r = rows[idx]
                r.op = r.op + 1
            return len(rows)
    """)

    mod_src_v2_width = mod_src_v1.replace(
        "op: int = dc.field(default=0) | dc.field_options(unboxed='i32')",
        "op: int = dc.field(default=0) | dc.field_options(unboxed='i64')",
    )

    mod_src_v3_layout = mod_src_v1.replace(
        'class Row:\n    op:',
        (
            'class Row:\n'
            "    tag: int = dc.field(default=0) | dc.field_options(unboxed='i32')\n"
            '    op:'
        ),
    ).replace(
        'Row(k & 31, k + 1, Sym(k & 3, k * 2))',
        'Row(0, k & 31, k + 1, Sym(k & 3, k * 2))',
    )

    runner = textwrap.dedent("""\
        import json, sys
        sys.path.insert(0, sys.argv[1])
        cache_dir, phase = sys.argv[2], sys.argv[3]

        import soa_vault_mod as m
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir_cache_soa')
        paal.install(threshold=2, engine='hir_cache_soa', direct_entries=True)
        try:
            rows = m.make_rows(32)
            rounds = 24 if phase != 'reload' else 8
            for _ in range(rounds):
                m.sum_rows(rows)
                m.bump_rows(rows)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))

            fns = (m.sum_rows, m.bump_rows)
            mds = {f.__name__: (paal.get_compiled_metadata(f.__code__) or {}) for f in fns}
            hot_deopts = sum(_rt.get_code_state(f.__code__).get('deopts', 0) for f in fns)

            fresh = m.make_rows(10)
            s0 = m.sum_rows(fresh)
            n0 = m.bump_rows(fresh)
            s1 = m.sum_rows(fresh)
            errs = list(eng._cache_errors)
        finally:
            paal.shutdown()

        print('JSON_RESULT:' + json.dumps({
            's0': s0,
            'n0': n0,
            's1': s1,
            'from_cache': {k: bool(v.get('from_disk_cache')) for k, v in mds.items()},
            'frameless': {k: (v.get('frameless_offset') is not None) for k, v in mds.items()},
            'hot_deopts': hot_deopts,
            'errors': errs,
        }))
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        mod_path = f'{mod_dir}/soa_vault_mod.py'
        with open(mod_path, 'w', encoding='utf-8') as f:
            f.write(mod_src_v1)

        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        exp_s0 = sum((k & 31) + (k + 1) + (k & 3) + (k * 2) for k in range(10))
        tr = run('train')
        assert not tr['errors'], tr
        assert all(tr['frameless'].values()), tr
        assert tr['s0'] == exp_s0 and tr['n0'] == 10 and tr['s1'] == exp_s0 + 10, tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert all(rl['from_cache'].values()), rl
        assert all(rl['frameless'].values()), rl
        assert rl['hot_deopts'] == 0, rl
        assert rl['s0'] == exp_s0 and rl['n0'] == 10 and rl['s1'] == exp_s0 + 10, rl

        # Changing column element width ('i32' -> 'i64') keeps identical slot layout; runtime `ArrayBuf`
        # typecode guard handles the mismatch cleanly without wrong results or errors.
        with open(mod_path, 'w', encoding='utf-8') as f:
            f.write(mod_src_v2_width)
        v2 = run('v2_width')
        assert not v2['errors'], v2
        assert v2['s0'] == exp_s0 and v2['n0'] == 10 and v2['s1'] == exp_s0 + 10, v2

        # Adding a field shifts `__dataclass_soa_storage__` column slot offsets -> must invalidate Vault entries.
        with open(mod_path, 'w', encoding='utf-8') as f:
            f.write(mod_src_v3_layout)
        v3 = run('v3_layout')
        assert not v3['errors'], v3
        assert not v3['from_cache']['sum_rows'], v3
        assert not v3['from_cache']['bump_rows'], v3
        assert v3['s0'] == exp_s0 and v3['n0'] == 10 and v3['s1'] == exp_s0 + 10, v3


def test_array_cache_cached_cross_process() -> None:
    """
    Cross-process vault round-trip for clobber-aware `ArrayCacheLoad` / `ArrayCacheSuspend` (both slotted `owner_cls`
    relocation and direct `array.array` in loops with cold Python calls):
    - Process 1 trains & saves `ArrayCacheLoad`-bearing code (`owner_cls` relocated via class symbol).
    - Process 2 reloads from vault with `from_cache=True`, `hot_deopts == 0`, and exact behavior even when the cold
      callback resizes the array mid-loop.
    - Process 3 shifts the holder's `__slots__` layout -> vault fails closed cleanly (`from_cache=False`, 0 errors).
    """

    mod_src_v1 = textwrap.dedent("""\
        import array

        class Holder:
            __slots__ = ('z',)
            def __init__(self, a: array.array) -> None:
                self.z = a
            def get(self, idx: int) -> int:
                return self.z[idx]
            def set(self, idx: int, val: int) -> None:
                self.z[idx] = val

        def cold_cb(v: int) -> int:
            return v + 3

        def cold_cb2(v: int) -> int:
            return v + 5

        def cache_kernel(h: Holder, direct: array.array, n: int, cb, trig: int) -> int:
            tot = 0
            for i in range(n):
                v = h.get(i) + direct[i]
                if (i & 15) == trig:
                    v = cb(v)
                h.set(i, v)
                direct[i] = direct[i] + 1
                tot += h.get(i)
            return tot
    """)

    mod_src_v2_layout = mod_src_v1.replace(
        "__slots__ = ('z',)",
        "__slots__ = ('a', 'z')",
    ).replace(
        '        self.z = a',
        '        self.a = 0\n        self.z = a',
    )

    runner = textwrap.dedent("""\
        import array, json, sys
        sys.path.insert(0, sys.argv[1])
        cache_dir, phase = sys.argv[2], sys.argv[3]

        import acache_vault_mod as m
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir_cache_acache')
        paal.install(threshold=2, engine='hir_cache_acache', direct_entries=True)
        try:
            rounds = 24 if phase != 'reload' else 8
            for r_i in range(rounds):
                h = m.Holder(array.array('i', range(32)))
                d = array.array('i', range(32))
                m.cache_kernel(h, d, 32, m.cold_cb if (r_i & 1) == 0 else m.cold_cb2, 15)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))

            md = paal.get_compiled_metadata(m.cache_kernel.__code__) or {}
            st = _rt.get_code_state(m.cache_kernel.__code__)
            hot_deopts = st.get('deopts', 0)

            # Verify hot path AND mid-loop resize callback on reloaded code!
            h1 = m.Holder(array.array('i', range(10)))
            d1 = array.array('i', range(10))
            res_hot = m.cache_kernel(h1, d1, 10, m.cold_cb, -1)

            h2 = m.Holder(array.array('i', range(10)))
            d2 = array.array('i', range(10))
            def _resize_cb(v: int) -> int:
                h2.z.extend([50] * 64)
                d2.extend([60] * 64)
                h2.z[9] = 100
                return v + 7
            res_resize = m.cache_kernel(h2, d2, 10, _resize_cb, 3)
            errs = list(eng._cache_errors)
        finally:
            paal.shutdown()

        print('JSON_RESULT:' + json.dumps({
            'res_hot': res_hot,
            'res_resize': res_resize,
            'from_cache': bool(md.get('from_disk_cache')),
            'tier': md.get('tier'),
            'hot_deopts': hot_deopts,
            'errors': errs,
        }))
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        mod_path = f'{mod_dir}/acache_vault_mod.py'
        with open(mod_path, 'w', encoding='utf-8') as f:
            f.write(mod_src_v1)

        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        exp_hot = sum(2 * i for i in range(10))
        # At i=3: v = 6 + 7 = 13 (+7); at i=9: h2.a[9] was overwritten to 100 instead of 9 (+91).
        exp_resize = exp_hot + 7 + 91

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['tier'] == 'optimizing', tr
        assert tr['res_hot'] == exp_hot and tr['res_resize'] == exp_resize, tr
        # Confirm the saved `.pvpack` vault artifact actually serialized `ll_array_cache_load_batch` + `Holder` relocs!
        from ..artifact import ArtifactFormatError  # noqa: PLC0415
        from ..artifact import decode_artifact  # noqa: PLC0415
        from ..pack import EntryKind  # noqa: PLC0415
        from ..pack import PackReader  # noqa: PLC0415
        reloc_dump = []
        for root, _dirs, files in os.walk(cache_dir):
            for fn in files:
                if fn.endswith('.pvpack'):
                    rdr = PackReader(os.path.join(root, fn))
                    try:
                        for meta in rdr.entries:
                            if meta.kind != EntryKind.ARTIFACT:
                                continue
                            try:
                                art = decode_artifact(rdr.read_payload(meta))
                            except ArtifactFormatError:
                                continue
                            reloc_dump.append(repr(art))
                    finally:
                        rdr.close()
        joined = '\n'.join(reloc_dump)
        assert 'll_array_cache_load_batch' in joined, f'ArrayCacheLoad was not emitted/cached:\n{joined[:800]}'
        assert 'Holder' in joined, f'Holder owner_cls relocation missing from vault cache:\n{joined[:800]}'

        rl = run('reload')
        assert not rl['errors'], rl
        assert rl['from_cache'] is True, rl
        assert rl['hot_deopts'] == 0, rl
        assert rl['res_hot'] == exp_hot and rl['res_resize'] == exp_resize, rl

        # Shifting Holder.__slots__ changes slot offset for `h.z` (+32 -> +40) -> must invalidate Vault entry cleanly.
        with open(mod_path, 'w', encoding='utf-8') as f:
            f.write(mod_src_v2_layout)
        pycache = f'{mod_dir}/__pycache__'
        if os.path.isdir(pycache):
            for fn in os.listdir(pycache):
                os.unlink(f'{pycache}/{fn}')
        v2 = run('v2_layout')
        assert not v2['errors'], v2
        assert v2['from_cache'] is False, v2
        assert v2['res_hot'] == exp_hot and v2['res_resize'] == exp_resize, v2


def test_struct_ops_cross_process_vault() -> None:
    """
    Verify cross-process Vault save & reload for all constant-format `struct` HIR ops (`StructPack`,
    `StructPackInto`, `StructCheckOffset`, `StructUnpackBytes`, `StructUnpackByteArray`), including big-endian
    byte-swaps (`0x00FF_00FF`), `f32` overflow checks (`0x7F80_0000`), wide 64-bit `u64`, bound `Struct` methods,
    and module-global `Const(Struct)` objects.
    """

    mod_src = textwrap.dedent("""
        import struct

        _ST_BE = struct.Struct('>BQfd?')
        _PACK_BE = _ST_BE.pack
        _UNPACK_BE = _ST_BE.unpack
        _ST_U32 = struct.Struct('<I')
        _PACK_U32_INTO = _ST_U32.pack_into
        _UNPACK_U32_FROM = _ST_U32.unpack_from

        def pack_be(tag, q, f, d, flag):
            return _PACK_BE(tag, q, f, d, flag)

        def pack_struct_attr(x):
            return _ST_U32.pack(x)

        def unpack_be(raw):
            tag, q, f, d, flag = _UNPACK_BE(raw)
            return tag + q + int(flag) + int(f * 4.0) + int(d * 4.0)

        def patch_ba(buf, off, delta):
            w = _UNPACK_U32_FROM(buf, off)[0]
            _PACK_U32_INTO(buf, off, (w + delta) & 0xFFFFFFFF)
            return _UNPACK_U32_FROM(buf, off)[0]
    """)

    runner = textwrap.dedent("""
        import json, struct, sys
        sys.path.insert(0, sys.argv[1])
        cache_dir, phase = sys.argv[2], sys.argv[3]

        import struct_ops_mod as m
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir_cache_struct_ops')
        paal.install(threshold=2, engine='hir_cache_struct_ops', direct_entries=True)
        try:
            sample_raw = struct.pack('>BQfd?', 7, 123456, 1.5, -2.25, True)
            rounds = 24 if phase != 'reload' else 8
            for _ in range(rounds):
                m.pack_be(7, (1 << 63) + 5, 1.5, -2.25, True)
                m.pack_struct_attr(0x12345678)
                m.unpack_be(sample_raw)
                ba = bytearray(b'\\x01\\x00\\x00\\x00\\x02\\x00\\x00\\x00')
                m.patch_ba(ba, 4, 10)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))

            fns = (m.pack_be, m.pack_struct_attr, m.unpack_be, m.patch_ba)
            mds = {f.__name__: (paal.get_compiled_metadata(f.__code__) or {}) for f in fns}
            hot_deopts = sum(_rt.get_code_state(f.__code__).get('deopts', 0) for f in fns)

            out_pack = m.pack_be(3, (1 << 63) + 9, -0.5, 3.25, False).hex()
            out_attr = m.pack_struct_attr(0xDEADBEEF).hex()
            out_unpack = m.unpack_be(sample_raw)
            ba2 = bytearray(struct.pack('<II', 100, 200))
            out_patch = m.patch_ba(ba2, 4, 55)
            errs = list(eng._cache_errors)
        finally:
            paal.shutdown()

        print('JSON_RESULT:' + json.dumps({
            'out_pack': out_pack,
            'out_attr': out_attr,
            'out_unpack': out_unpack,
            'out_patch': out_patch,
            'from_cache': {k: bool(v.get('from_disk_cache')) for k, v in mds.items()},
            'hot_deopts': hot_deopts,
            'errors': errs,
        }))
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        with open(f'{mod_dir}/struct_ops_mod.py', 'w', encoding='utf-8') as f:
            f.write(mod_src)
        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        want_pack = struct.pack('>BQfd?', 3, (1 << 63) + 9, -0.5, 3.25, False).hex()
        want_attr = struct.pack('<I', 0xDEADBEEF).hex()
        want_unpack = 7 + 123456 + 1 + int(1.5 * 4.0) + int(-2.25 * 4.0)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['out_pack'] == want_pack, tr
        assert tr['out_attr'] == want_attr, tr
        assert tr['out_unpack'] == want_unpack, tr
        assert tr['out_patch'] == 255, tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert all(rl['from_cache'].values()), rl
        assert rl['hot_deopts'] == 0, rl
        assert rl['out_pack'] == want_pack, rl
        assert rl['out_attr'] == want_attr, rl
        assert rl['out_unpack'] == want_unpack, rl
        assert rl['out_patch'] == 255, rl


def test_int_mask_and_classmethod_descriptor_cached_cross_process() -> None:
    """
    Cross-process Vault train + read-only reload for `IntMask` (`ll_int_and_u59` stub reloc) and
    `types.ClassMethodDescriptorType` (`int.from_bytes` -> `BytesSliceToInt`, `SubInt.from_bytes`, `dict.fromkeys`,
    `bytes.fromhex` via `CTargetSlot`), verifying `from_cache=True` and `hot_deopts == 0`.
    """

    mod_src = textwrap.dedent("""
        class SubInt(int):
            pass

        def sha_chunk_kernel(buf, seed):
            mask = 0xFFFFFFFF
            w = [int.from_bytes(buf[i:i + 4], 'big') for i in range(0, len(buf), 4)]
            a = seed
            b = 0x12345678
            for x in w:
                s0 = (a << 30) | (a >> 2)
                a, b = (s0 + x + b) & mask, a
            return (a + b) & mask

        def classmethod_kernel(ks, hx, raw):
            d = dict.fromkeys(ks, 3)
            b = bytes.fromhex(hx)
            s = SubInt.from_bytes(raw, 'big')
            return len(d) + d[ks[0]] + len(b) + int(s) + (1 if type(s) is SubInt else 0)
    """)

    runner = textwrap.dedent("""
        import json, sys
        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle
        import cm_mask_mod as m

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir_cache_cm_mask')
        paal.install(threshold=2, engine='hir_cache_cm_mask', direct_entries=True)
        try:
            buf = bytes(range(32))
            rounds = 24 if phase != 'reload' else 8
            for _ in range(rounds):
                m.sha_chunk_kernel(buf, 0x80000001)
                m.classmethod_kernel(('a', 'b'), 'deadbeef', b'\\x01\\x02')
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))

            fns = (m.sha_chunk_kernel, m.classmethod_kernel)
            mds = {f.__name__: (paal.get_compiled_metadata(f.__code__) or {}) for f in fns}
            hot_deopts = sum(_rt.get_code_state(f.__code__).get('deopts', 0) for f in fns)
            out_sha = m.sha_chunk_kernel(buf, 0xCAFEBABE)
            out_cm = m.classmethod_kernel(('x', 'y', 'z'), '0a0b0c', b'\\x00\\x10')
            errs = list(eng._cache_errors)
        finally:
            paal.shutdown()

        print('JSON_RESULT:' + json.dumps({
            'out_sha': out_sha,
            'out_cm': out_cm,
            'tiers': {k: v.get('tier') for k, v in mds.items()},
            'from_cache': {k: bool(v.get('from_disk_cache')) for k, v in mds.items()},
            'hot_deopts': hot_deopts,
            'errors': errs,
        }))
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        with open(f'{mod_dir}/cm_mask_mod.py', 'w', encoding='utf-8') as f:
            f.write(mod_src)
        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert all(t == 'optimizing' for t in tr['tiers'].values()), tr
        assert tr['hot_deopts'] == 0, tr
        assert tr['out_cm'] == 3 + 3 + 3 + 16 + 1, tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert all(rl['from_cache'].values()), rl
        assert rl['hot_deopts'] == 0, rl
        assert rl['out_sha'] == tr['out_sha'], (rl, tr)
        assert rl['out_cm'] == tr['out_cm'], (rl, tr)


def test_packed_and_bytearray_ops_cross_process_vault() -> None:
    """
    Verify cross-process Vault save & reload for `ByteArrayNew`, `BytesNew`, `ByteArrayExtendZero`, and
    `dc.Packed` AoS view loops (0 deopts on reload, exact output parity).
    """

    mod_src = textwrap.dedent("""
        from paal.utils import dataclasses as dc

        @dc.dataclass(slots=True)
        @dc.class_options(unboxed=True, packed=True)
        class VRow:
            a: int = dc.field(default=0) | dc.field_options(unboxed='i32')
            b: int = dc.field(default=0) | dc.field_options(unboxed='u32')

        def make_bufs(n, extra):
            ba = bytearray(n)
            bs = bytes(n)
            ba.extend(bytes(extra))
            return len(ba) + len(bs)

        def append_and_sum(rows, n):
            for k in range(n):
                rows.append(VRow(k, k * 3))
            acc = 0
            for i in range(len(rows)):
                r = rows[i]
                acc += r.a + r.b
            return acc
    """)

    runner = textwrap.dedent("""
        import json, sys
        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle
        from paal.utils import dataclasses as dc
        import packed_ba_mod as m

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        eng = register_engine(cfg, name='hir_cache_packed_ba')
        paal.install(threshold=2, engine='hir_cache_packed_ba', direct_entries=True)
        try:
            rounds = 24 if phase != 'reload' else 8
            for _ in range(rounds):
                m.make_bufs(8, 12)
                m.append_and_sum(dc.Packed(m.VRow), 10)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))

            fns = (m.make_bufs, m.append_and_sum)
            mds = {f.__name__: (paal.get_compiled_metadata(f.__code__) or {}) for f in fns}
            hot_deopts = sum(_rt.get_code_state(f.__code__).get('deopts', 0) for f in fns)
            out_buf = m.make_bufs(16, 24)
            out_pk = m.append_and_sum(dc.Packed(m.VRow), 12)
            errs = list(eng._cache_errors)
        finally:
            paal.shutdown()

        print('JSON_RESULT:' + json.dumps({
            'out_buf': out_buf,
            'out_pk': out_pk,
            'from_cache': {k: bool(v.get('from_disk_cache')) for k, v in mds.items()},
            'hot_deopts': hot_deopts,
            'errors': errs,
        }))
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        with open(f'{mod_dir}/packed_ba_mod.py', 'w', encoding='utf-8') as f:
            f.write(mod_src)
        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['out_buf'] == 16 + 24 + 16, tr
        assert tr['out_pk'] == sum(k + k * 3 for k in range(12)), tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert all(rl['from_cache'].values()), rl
        assert rl['hot_deopts'] == 0, rl
        assert rl['out_buf'] == tr['out_buf'], (rl, tr)
        assert rl['out_pk'] == tr['out_pk'], (rl, tr)


def test_tier1_and_read_only_compiles_reuse_cached_llpy_and_entry_stubs() -> None:
    """
    Tier-1 (`first`) and `read_only=True` optimizing compiles under `CachingHirEngine` must resolve `paal/llpy`
    stubs and direct-entry stubs from the Vault pack store instead of cold-compiling them through QBE.
    """

    mod_src = textwrap.dedent("""
        def train_fn(xs):
            tot = sum(xs, 1)
            lo = min(xs)
            hi = max(xs)
            ys = sorted(xs, reverse=True)
            return tot + lo + hi + ys[0]

        def uncached_ro_fn(xs):
            tot = sum(xs, 2)
            lo = min(xs)
            hi = max(xs)
            ys = sorted(xs, reverse=True)
            return tot + lo + hi + ys[0] + 1
    """)

    runner = textwrap.dedent("""
        import json, sys
        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import paal
        from paal.hir.lowering import entries as _entries
        from paal.hir.vault import CacheConfig, register_engine
        from paal.hir.vault import stubs_cache as _sc
        from paal.llpy import compiler as _llcomp
        from paal.llpy import stubs as _llstubs
        from paal.testing import wait_jit_idle
        import ro_stubs_mod as m

        cold_ll = []
        cold_entry = []
        if phase == 'reload_ro':
            orig_compile_stub = _llcomp.compile_stub
            orig_build_ll = _sc._build_ll_stub_part
            orig_build_entry_reloc = _sc.build_relocatable_stubs
            orig_build_entry_uninst = _entries.build_stubs_uninstalled

            def _wrap_compile_stub(*a, **kw):
                cold_ll.append(('compile_stub', kw.get('name')))
                return orig_compile_stub(*a, **kw)

            def _wrap_build_ll(name, *a, **kw):
                cold_ll.append(('build_ll_part', name))
                return orig_build_ll(name, *a, **kw)

            def _wrap_entry_reloc(*a, **kw):
                cold_entry.append('reloc')
                return orig_build_entry_reloc(*a, **kw)

            def _wrap_entry_uninst(*a, **kw):
                cold_entry.append('uninst')
                return orig_build_entry_uninst(*a, **kw)

            _llcomp.compile_stub = _wrap_compile_stub
            _sc._build_ll_stub_part = _wrap_build_ll
            _sc.build_relocatable_stubs = _wrap_entry_reloc
            _entries.build_stubs_uninstalled = _wrap_entry_uninst

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload_ro'))
        eng = register_engine(cfg, name='hir_cache_ro_stubs')
        paal.install(threshold=2, engine='hir_cache_ro_stubs', direct_entries=True)
        try:
            xs = [5, 2, 9, 1, 7]
            fn = m.train_fn if phase == 'train' else m.uncached_ro_fn
            out = 0
            for _ in range(20):
                out = fn(xs)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))
            out = fn(xs)
            md = paal.get_compiled_metadata(fn.__code__) or {}
            compiled_ll = sorted(_llstubs.STUBS._compiled_mems.keys())
            errs = list(eng._cache_errors)
            by_tier = dict(eng.by_tier)
        finally:
            paal.shutdown()

        print('JSON_RESULT:' + json.dumps({
            'out': out,
            'tier': md.get('tier'),
            'from_cache': bool(md.get('from_disk_cache')),
            'by_tier': by_tier,
            'compiled_ll_count': len(compiled_ll),
            'cold_ll': cold_ll,
            'cold_entry': cold_entry,
            'errors': errs,
        }))
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        with open(f'{mod_dir}/ro_stubs_mod.py', 'w', encoding='utf-8') as f:
            f.write(mod_src)
        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['tier'] == 'optimizing', tr
        assert tr['out'] == sum([5, 2, 9, 1, 7], 1) + 1 + 9 + 9, tr

        rl = run('reload_ro')
        assert not rl['errors'], rl
        assert rl['out'] == sum([5, 2, 9, 1, 7], 2) + 1 + 9 + 9 + 1, rl
        assert rl['tier'] == 'optimizing', rl
        assert rl['from_cache'] is False, rl
        assert rl['by_tier'].get('first', 0) >= 1, rl
        assert rl['compiled_ll_count'] >= 4, rl
        assert rl['cold_ll'] == [], rl
        assert rl['cold_entry'] == [], rl


def test_s1_frameless_widening_and_contains_dunder_cached_cross_process() -> None:
    """
    Cross-process Vault round-trip for S1 frameless widening features:
    - `__contains__` dunder splicing (`in` / `not in`) with `ClassAttrCheck('dunder', ...)` invalidation;
    - 2-arg `bytes.decode('utf-8', errors)` (`ll_bytes_decode_utf8_2`);
    - Frameless megamorphic plain `Generic:LOAD_ATTR` (`SiteWords(25)` + `ll_getattr_site_frameless`);
    - Frameless dynamic `Call` (`ll_resolve_frameless_call`) and `CallBound(ctor=True)`.
    """

    mod_src_v1 = textwrap.dedent("""\
        class BoxHdr:
            __slots__ = ('_d',)
            def __init__(self, items):
                self._d = {k.lower(): v for k, v in items}
            def __contains__(self, key):
                return key.lower() in self._d

        def check_hdr(h, k):
            return (k in h, k not in h)

        def decode_utf8(b, errs):
            return b.decode('utf-8', errs)

        def read_v(o):
            return o.v

        def fa(d, x):
            return x + 1
        def fb(d, x):
            return x * 2
        def fc(d, x):
            return x - 3
        def fd(d, x):
            return x ^ 5
        def fe(d, x):
            return x + 9

        TBL = {'a': fa, 'b': fb, 'c': fc, 'd': fd, 'e': fe}

        def dyn_call(d, k, x):
            fn = d[k]
            return fn(d, x)
    """)

    mod_src_v2 = mod_src_v1.replace('return key.lower() in self._d', 'return False')

    runner = textwrap.dedent("""\
        import json, sys
        sys.path.insert(0, sys.argv[1])
        cache_dir, phase = sys.argv[2], sys.argv[3]

        import s1_vault_mod as m
        import paal
        from paal import _rt
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        mega = []
        for i in range(9):
            c = type(f'M{i}', (), {'__slots__': ('v',)} if i % 2 else {})
            inst = c()
            inst.v = i + 10
            mega.append(inst)

        hdr = m.BoxHdr([('Host', 'x'), ('Accept', '*/*')])
        cfg = CacheConfig(cache_dir=cache_dir)
        eng = register_engine(cfg, name='hir_cache_s1')
        paal.install(threshold=2, engine='hir_cache_s1', direct_entries=True)
        try:
            for _ in range(30):
                for _ in range(4):
                    m.check_hdr(hdr, 'HOST')
                    m.check_hdr(hdr, 'missing')
                    m.decode_utf8(b'hello world 12345', 'strict')
                    for o in mega:
                        m.read_v(o)
                    for k in ('a', 'b', 'c', 'd', 'e'):
                        m.dyn_call(m.TBL, k, 5)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))
                if all(
                    (paal.get_compiled_metadata(fn.__code__) or {}).get('tier') == 'optimizing'
                    for fn in (m.check_hdr, m.decode_utf8, m.read_v, m.dyn_call)
                ):
                    break
            # Re-run to verify reloaded native code produces exact outputs
            r_hdr = (m.check_hdr(hdr, 'host'), m.check_hdr(hdr, 'nope'))
            r_dec = (m.decode_utf8(b'ascii', 'strict'), m.decode_utf8('é😀'.encode(), 'strict'))
            r_v = [m.read_v(o) for o in mega]
            r_dyn = [m.dyn_call(m.TBL, k, 5) for k in ('a', 'b', 'c', 'd', 'e')]
            meta = {}
            for fn in (m.check_hdr, m.decode_utf8, m.read_v, m.dyn_call):
                md = paal.get_compiled_metadata(fn.__code__) or {}
                meta[fn.__name__] = {
                    'tier': md.get('tier'),
                    'from_cache': bool(md.get('from_disk_cache')),
                    'fl': _rt.state_frameless_status(_rt.code_state_addr(fn.__code__)),
                }
            errs = list(eng._cache_errors)
        finally:
            paal.shutdown()

        print('JSON_RESULT:' + json.dumps({
            'r_hdr': r_hdr, 'r_dec': r_dec, 'r_v': r_v, 'r_dyn': r_dyn, 'meta': meta, 'errors': errs,
        }))
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        mod_path = f'{mod_dir}/s1_vault_mod.py'
        with open(mod_path, 'w', encoding='utf-8') as f:
            f.write(mod_src_v1)
        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['r_hdr'] == [[True, False], [False, True]], tr
        assert tr['r_dec'] == ['ascii', 'é😀'], tr
        assert tr['r_v'] == list(range(10, 19)), tr
        assert tr['r_dyn'] == [6, 10, 2, 0, 14], tr
        for nm in ('check_hdr', 'decode_utf8', 'read_v', 'dyn_call'):
            assert tr['meta'][nm]['fl'] == 1, tr['meta']

        rl = run('reload')
        assert not rl['errors'], rl
        assert rl['r_hdr'] == tr['r_hdr'], rl
        assert rl['r_dec'] == tr['r_dec'], rl
        assert rl['r_v'] == tr['r_v'], rl
        assert rl['r_dyn'] == tr['r_dyn'], rl
        for nm in ('check_hdr', 'decode_utf8', 'read_v', 'dyn_call'):
            assert rl['meta'][nm]['from_cache'] is True, rl['meta']
            assert rl['meta'][nm]['fl'] == 1, rl['meta']

        # Mutate BoxHdr.__contains__ and verify fail-closed invalidation of check_hdr!
        with open(mod_path, 'w', encoding='utf-8') as f:
            f.write(mod_src_v2)
        inv = run('invalidate')
        assert not inv['errors'], inv
        assert inv['r_hdr'] == [[False, True], [False, True]], inv
        assert inv['meta']['check_hdr']['from_cache'] is False, inv['meta']


def test_s2_inline_values_virtual_record_cached_cross_process() -> None:
    """
    Cross-process Vault round-trip for S2 inline-values `VirtualRecord` (`alloc_stores` with `'inline_obj'`):
    trains a function that keeps a non-slotted inline-values instance virtual across a cold deopt, then reloads
    in a fresh process BEFORE instantiating the class (verifying `InlineKeysPreseed` + `StorePlanCheck(slot=False)`
    + exact `list(o.__dict__.keys())` insertion-order preservation on cold deopt).
    """

    mod_src = textwrap.dedent("""\
        class Item:
            def __init__(self, a, b, c):
                self.a = a
                self.b = b
                self.c = c

            def total(self):
                return self.a + self.b + self.c

        def run_item(a, b, c, extra, ret_obj):
            it = Item.__new__(Item)
            it.c = c
            it.a = a
            it.b = b
            if ret_obj:
                return it
            return it.total() + (extra + 1)

        def tuple_in_check(x, p, q):
            return x in (p, q, 'sentinel')
    """)

    runner = textwrap.dedent("""\
        import json, sys
        sys.path.insert(0, sys.argv[1])
        cache_dir, phase = sys.argv[2], sys.argv[3]

        import s2_vault_mod as m
        import paal
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        if phase == 'train':
            # Seed split keys in canonical `('a', 'b', 'c')` order ONLY during training!
            _s = m.Item(1, 2, 3)
            assert list(_s.__dict__.keys()) == ['a', 'b', 'c']

        cfg = CacheConfig(cache_dir=cache_dir)
        eng = register_engine(cfg, name='hir_cache_s2')
        paal.install(threshold=2, engine='hir_cache_s2', direct_entries=True)
        try:
            for _ in range(30):
                for _ in range(4):
                    m.run_item(1, 2, 3, 10, False)
                    m.tuple_in_check('p', 'p', 'q')
                    m.tuple_in_check('z', 'p', 'q')
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))
                if all(
                    (paal.get_compiled_metadata(fn.__code__) or {}).get('tier') == 'optimizing'
                    for fn in (m.run_item, m.tuple_in_check)
                ):
                    break

            hot_val = m.run_item(4, 5, 6, 10, False)
            cold_obj = m.run_item(4, 5, 6, 10, True)
            cold_keys = list(cold_obj.__dict__.keys())
            cold_vals = [cold_obj.a, cold_obj.b, cold_obj.c]
            tin = [
                m.tuple_in_check('q', 'p', 'q'),
                m.tuple_in_check('sentinel', 'p', 'q'),
                m.tuple_in_check('x', 'p', 'q'),
            ]
            meta = {}
            for fn in (m.run_item, m.tuple_in_check):
                md = paal.get_compiled_metadata(fn.__code__) or {}
                meta[fn.__name__] = {
                    'tier': md.get('tier'),
                    'from_cache': bool(md.get('from_disk_cache')),
                }
            errs = list(eng._cache_errors)
        finally:
            paal.shutdown()

        print('JSON_RESULT:' + json.dumps({
            'hot_val': hot_val,
            'cold_keys': cold_keys,
            'cold_vals': cold_vals,
            'tin': tin,
            'meta': meta,
            'errors': errs,
        }))
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        with open(f'{mod_dir}/s2_vault_mod.py', 'w', encoding='utf-8') as f:
            f.write(mod_src)
        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['hot_val'] == 26, tr
        assert tr['cold_keys'] == ['c', 'a', 'b'], tr
        assert tr['cold_vals'] == [4, 5, 6], tr
        assert tr['tin'] == [True, True, False], tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert rl['hot_val'] == 26, rl
        assert rl['cold_keys'] == ['c', 'a', 'b'], rl
        assert rl['cold_vals'] == [4, 5, 6], rl
        assert rl['tin'] == [True, True, False], rl
        for nm in ('run_item', 'tuple_in_check'):
            assert rl['meta'][nm]['from_cache'] is True, rl['meta']


def test_s4_close_unique_relocations_cached_cross_process() -> None:
    """
    Cross-process vault + stubs_cache round-trip exercising S4 `ll_close_sr_if_nofin` / `ll_close_unique_if_nofin` /
    `ll_close_subtype_if_nofin` / `ll_close_extra_if_nofin` relocations (`ACCUMULATE_TYPE_ADDR`, `CHAIN_TYPE_ADDR`,
    `DEQUE_ITER_TYPE_ADDR`, `CALLITER_TYPE_ADDR`, `LISTREVITER_TYPE_ADDR`, `WEAKREF_TYPE_ADDR`).
    """

    mod_src = textwrap.dedent("""\
        import collections
        import itertools
        import weakref

        Pair = collections.namedtuple('Pair', ('a', 'b'))

        class ListSub(list):
            def __init__(self, xs, tag):
                super().__init__(xs)
                self.tag = tag

        class Obj:
            def __init__(self, v):
                self.v = v

        def s4_kernel(xs, dq):
            total = 0
            box = [None]
            for i in range(4):
                box[0] = itertools.accumulate(xs)
                total += next(box[0])
                box[0] = itertools.chain(xs, (i,))
                total += next(box[0])
                box[0] = iter(dq)
                total += next(box[0])
                box[0] = enumerate(xs)
                total += next(box[0])[0]
                box[0] = reversed(xs)
                total += next(box[0])
                o = Obj(i)
                _ = o.__dict__
                box[0] = weakref.ref(o)
                box[0] = o
                box[0] = Pair(i, i + 1)
                box[0] = ListSub([i, i + 1], 'ok')
                box[0] = None
            return total
    """)

    runner = textwrap.dedent("""\
        import collections, json, sys
        sys.path.insert(0, sys.argv[1])
        cache_dir, phase = sys.argv[2], sys.argv[3]

        import s4_vault_mod as m
        import paal
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase != 'train'))
        eng = register_engine(cfg, name='hir_cache_s4')
        paal.install(threshold=2, engine='hir_cache_s4', direct_entries=True)
        try:
            xs = [10, 20, 30]
            dq = collections.deque([5, 6])
            res = 0
            for _ in range(30):
                for _ in range(4):
                    res = m.s4_kernel(xs, dq)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))
                if (paal.get_compiled_metadata(m.s4_kernel.__code__) or {}).get('tier') == 'optimizing':
                    break
            res = m.s4_kernel(xs, dq)
            md = paal.get_compiled_metadata(m.s4_kernel.__code__) or {}
            errs = list(eng._cache_errors)
        finally:
            paal.shutdown()

        print('JSON_RESULT:' + json.dumps({
            'res': res,
            'tier': md.get('tier'),
            'from_cache': bool(md.get('from_disk_cache')),
            'errors': errs,
        }))
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        with open(f'{mod_dir}/s4_vault_mod.py', 'w', encoding='utf-8') as f:
            f.write(mod_src)
        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['tier'] == 'optimizing', tr
        assert tr['res'] == 220, tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert rl['res'] == tr['res'], (rl, tr)
        assert rl['from_cache'] is True, rl


def test_s3_call_ex_kw_and_load_method_cached_cross_process() -> None:
    """
    Verify S3 (`ll_load_method_cached` via `ABSENT_KEY_CACHE_ADDR` + `_Py_LoadAttr_StackRefSteal`, `call_ex` with
    kwargs & plain class ctors, `call_kw_py` with plain class ctors, `call_map_ctor` with frameless `partial`)
    persists cleanly across processes with `from_cache=True` and zero cache errors.
    """

    mod_src = textwrap.dedent("""\
        import functools


        class Item:
            def __init__(self, x, y=2, *, z=3):
                self.x = x
                self.y = y
                self.z = z


        class M1:
            def __init__(self, v):
                self.v = v

            def score(self, k):
                return self.v + k


        class M2:
            __slots__ = ('v',)

            def __init__(self, v):
                self.v = v

            def score(self, k):
                return self.v * 2 + k


        class M3:
            def __init__(self, v):
                self.v = v

            def score(self, k):
                return self.v * 3 + k


        class M4:
            def __init__(self, v):
                self.v = v

            def score(self, k):
                return self.v * 4 + k


        class M5:
            def __init__(self, v):
                self.v = v

            def score(self, k):
                return self.v * 5 + k


        class M6:
            def __init__(self, v):
                self.v = v

            def score(self, k):
                return self.v * 6 + k


        def scale_add(s, b, x):
            return x * s + b


        def s3_kernel(objs, cls, xs, kw):
            tot = 0
            for o in objs:
                tot += o.score(1)
            a = cls(3, z=10)
            b = cls(*xs[:1], **kw)
            part = functools.partial(scale_add, 2, 1)
            mapped = tuple(map(part, xs))
            return tot + a.x + a.y + a.z + b.x + b.y + b.z + sum(mapped)
    """)

    runner = textwrap.dedent("""\
        import json, sys
        sys.path.insert(0, sys.argv[1])
        cache_dir, phase = sys.argv[2], sys.argv[3]

        import s3_vault_mod as m
        import paal
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase != 'train'))
        eng = register_engine(cfg, name='hir_cache_s3')
        paal.install(threshold=2, engine='hir_cache_s3', direct_entries=True)
        try:
            objs = [m.M1(1), m.M2(1), m.M3(1), m.M4(1), m.M5(1), m.M6(1)]
            xs = [2, 3, 4]
            kw = {'y': 5, 'z': 6}
            res = 0
            for _ in range(30):
                for _ in range(4):
                    res = m.s3_kernel(objs, m.Item, xs, kw)
                assert wait_jit_idle(timeout=120.0 * float(__import__("os").environ.get("A64_PATIENCE", "1.0")))
                if (paal.get_compiled_metadata(m.s3_kernel.__code__) or {}).get('tier') == 'optimizing':
                    break
            res = m.s3_kernel(objs, m.Item, xs, kw)
            md = paal.get_compiled_metadata(m.s3_kernel.__code__) or {}
            errs = list(eng._cache_errors)
        finally:
            paal.shutdown()

        print('JSON_RESULT:' + json.dumps({
            'res': res,
            'tier': md.get('tier'),
            'from_cache': bool(md.get('from_disk_cache')),
            'errors': errs,
        }))
    """)

    with tempfile.TemporaryDirectory() as d:
        mod_dir = f'{d}/mod'
        cache_dir = f'{d}/cache'
        os.makedirs(mod_dir)
        with open(f'{mod_dir}/s3_vault_mod.py', 'w', encoding='utf-8') as f:
            f.write(mod_src)
        phases = Phases()

        def run(phase: str) -> dict:
            p = phases.run(runner, mod_dir, cache_dir, phase, label=phase)
            assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
            for ln in p.stdout.splitlines():
                if ln.startswith('JSON_RESULT:'):
                    return json.loads(ln[len('JSON_RESULT:'):])
            raise AssertionError(p.stdout + p.stderr)

        tr = run('train')
        assert not tr['errors'], tr
        assert tr['tier'] == 'optimizing', tr
        assert tr['res'] == 76, tr

        rl = run('reload')
        assert not rl['errors'], rl
        assert rl['res'] == tr['res'], (rl, tr)
        assert rl['from_cache'] is True, rl
