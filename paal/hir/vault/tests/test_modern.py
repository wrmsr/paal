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
            rounds = 16 if phase == 'train' else 6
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
    """Verify `paal/llpy` stubs persist to `<epoch>/ll_<arch>/*.pcc` and cold-reload in Process 2 with 0 QBE calls."""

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
            'paal_int_arith',
            'paal_int_bitop',
            'paal_isinstance',
            'paal_getattr_site',
            'll_close_sr_if_nofin',
            'll_decref_fast',
            'paal_builtin_all',
            'paal_builtin_list_sort',
            'paal_new_dataclass',
            'paal_send',
        ]
        store = DiskCacheStore(cache_dir)
        tgt = get_native_target()
        h = CachingSymbolTable(_rt.get_helper_addrs(), store=store, target=tgt, read_only=(phase == 'reload'))
        addrs = {n: h[n] for n in sample}
        ll_dir = os.path.join(store.epoch_dir, f'll_{tgt.arch}')
        n_files = len(os.listdir(ll_dir)) if os.path.isdir(ll_dir) else 0
        print('JSON_RESULT:' + json.dumps({
            'all_nonzero': all(v > 0 for v in addrs.values()),
            'qbe_calls': qbe_calls[0],
            'n_files': n_files,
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
        assert tr['n_files'] >= 10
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
                ('paal_build_string', 'EMPTY_STR_ADDR'),
                ('paal_isinstance', 'PLAIN_CLASS_CACHE_ADDR'),
                ('paal_getattr_site', 'STR_CLASS_ADDR'),
                ('ll_resolve_method', 'ABSENT_KEY_CACHE_ADDR'),
                ('paal_builtin_list_sort', 'ERR_LIST_MODIFIED_ADDR'),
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
        @dc.no_gc(True)
        @dc.unboxed('auto')
        class Point:
            x: float
            y: float
            tag: int = dc.field(default=0) | dc.unboxed_as('i32')
            active: bool = True

        @dc.dataclass(frozen=True, slots=True)
        @dc.no_gc(True)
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
        @dc.no_gc(True)
        @dc.unboxed('auto')
        class Point:
            x: float
            y: float
            tag: int = 0
            active: bool = True
            pad: int = 0

        @dc.dataclass(frozen=True, slots=True)
        @dc.no_gc(True)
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
