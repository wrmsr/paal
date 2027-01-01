"""
Thin, fail-soft isolation layer between the fuzzer and paal internals.

Everything outside this module interacts only with serialized models, pure-Python test cases, and the public `EngineTap`
abstraction below. If paal's internal HIR/rote/vault APIs evolve or disappear, only this single module needs updating
(and degraded taps fall back gracefully without breaking core differential fuzzing).
"""
import dataclasses as dc
import hashlib
import importlib
import random
import re
import threading
import types
import typing as ta

from .introspect import ArenaSnapshot
from .introspect import collect_introspection
from .introspect import snapshot_arena
from .models import CoverageSample
from .models import EngineMode


##


_OP_LINE_RE = re.compile(r'^\s+(?:v\d+\s*=\s*)?([A-Z][A-Za-z0-9_]+)\b')


@dc.dataclass(frozen=True, slots=True)
class BuildCapabilities:
    machine: str
    platform: str
    asan: bool
    tsan: bool
    native_backend: bool
    ubsan: bool = False


def get_build_capabilities() -> BuildCapabilities:
    try:
        from ... import get_build_info

        info = get_build_info()
        machine = str(info.get('machine', 'unknown'))
        return BuildCapabilities(
            machine=machine,
            platform=str(info.get('platform', 'unknown')),
            asan=bool(info.get('asan', False)),
            tsan=bool(info.get('tsan', False)),
            ubsan=bool(info.get('ubsan', False)),
            native_backend=machine in ('amd64', 'arm64'),
        )
    except Exception:  # noqa: BLE001
        return BuildCapabilities(
            machine='unknown',
            platform='unknown',
            asan=False,
            tsan=False,
            ubsan=False,
            native_backend=False,
        )


def supported_opcodes() -> frozenset[str]:
    """Return canonical opcode names supported by paal's decoder, falling back gracefully if opinfo changes."""

    try:
        mod = importlib.import_module('paal.opinfo')
        by_name = getattr(mod, 'OP_INFO_BY_NAME', None)
        if isinstance(by_name, ta.Mapping):
            return frozenset(str(k) for k in by_name)
    except Exception:  # noqa: BLE001, S110
        pass
    return frozenset({
        'BINARY_OP',
        'BINARY_SLICE',
        'BUILD_LIST',
        'BUILD_MAP',
        'BUILD_SET',
        'BUILD_SLICE',
        'BUILD_STRING',
        'BUILD_TUPLE',
        'CALL',
        'COMPARE_OP',
        'CONTAINS_OP',
        'COPY',
        'DELETE_FAST',
        'FOR_ITER',
        'GET_ITER',
        'IS_OP',
        'JUMP_BACKWARD',
        'JUMP_FORWARD',
        'LOAD_COMMON_CONSTANT',
        'LOAD_CONST',
        'LOAD_FAST',
        'LOAD_FAST_AND_CLEAR',
        'LOAD_FAST_BORROW',
        'LOAD_FAST_CHECK',
        'LOAD_GLOBAL',
        'POP_ITER',
        'POP_JUMP_IF_FALSE',
        'POP_JUMP_IF_NONE',
        'POP_JUMP_IF_NOT_NONE',
        'POP_JUMP_IF_TRUE',
        'POP_TOP',
        'PUSH_NULL',
        'RETURN_VALUE',
        'STORE_FAST',
        'STORE_SUBSCR',
        'SWAP',
        'TO_BOOL',
        'UNARY_INVERT',
        'UNARY_NEGATIVE',
        'UNARY_NOT',
        'UNPACK_SEQUENCE',
    })


def _extract_op_pairs(graph_text: str, *, max_pairs: int = 128) -> list[str]:
    pairs: list[str] = []
    seen: set[str] = set()
    prev: str | None = None
    for line in graph_text.splitlines():
        if line.startswith('bb') and line.endswith(':'):
            prev = None
            continue
        m = _OP_LINE_RE.match(line)
        if m is None:
            continue
        op = m.group(1)
        if prev is not None:
            edge = f'{prev}->{op}'
            if edge not in seen:
                seen.add(edge)
                pairs.append(edge)
                if len(pairs) >= max_pairs:
                    break
        prev = op
    return pairs


class EngineTap:
    """Per-session adapter around a single installed paal engine (or plain ceval)."""

    def __init__(self, mode: EngineMode, *, vault_dir: str | None = None) -> None:
        super().__init__()

        self._mode = mode
        self._vault_dir = vault_dir
        self._installed = False
        self._registered_engine_name: str | None = None
        self._engine_obj: ta.Any = None
        self._prev_on_compile: ta.Any = None
        self._prev_profitability: ta.Any = None
        self._lock = threading.Lock()
        self._hir_ops: set[str] = set()
        self._hir_pairs: set[str] = set()
        self._hir_tiers: set[str] = set()
        self._pass_chains: set[str] = set()
        self._frameless_count = 0
        self._graph_dumps: list[str] = []
        self._errors_baseline: int = 0
        self._vault_errors_baseline: int = 0
        self._vault_hits_baseline: int = 0
        self._vault_saves_baseline: int = 0
        self._arena_baseline: ArenaSnapshot = ArenaSnapshot()

    @property
    def mode(self) -> EngineMode:
        return self._mode

    @property
    def is_jit(self) -> bool:
        return self._mode.engine is not None and not self._mode.malformed_only

    def _on_compile(self, code: types.CodeType, report: ta.Any) -> None:
        ops: list[str] = []
        for name, _cnt in getattr(report, 'op_counts', ()) or ():
            ops.append(str(name))
        tier = str(getattr(report, 'tier', ''))
        frameless = bool(getattr(report, 'frameless', False))
        gtext = str(getattr(report, 'graph_text', '') or '')
        pairs = _extract_op_pairs(gtext) if gtext else []
        changed = tuple(str(p) for p in (getattr(report, 'changed_passes', ()) or ()))
        p_feats: list[str] = []
        if changed:
            for pname in changed:
                p_feats.append(f'pass:{pname}')
            for idx in range(len(changed) - 1):
                p_feats.append(f'ppair:{changed[idx]}->{changed[idx + 1]}')
            digest = hashlib.sha256(','.join(changed).encode('ascii', errors='replace')).hexdigest()[:10]
            p_feats.append(f'pchain:{digest}')
        with self._lock:
            self._hir_ops.update(ops)
            self._hir_pairs.update(pairs)
            self._pass_chains.update(p_feats)
            if tier:
                self._hir_tiers.add(tier)
            if frameless:
                self._frameless_count += 1
            if gtext and len(self._graph_dumps) < 4:
                self._graph_dumps.append(f'=== {getattr(report, "qualname", code.co_qualname)} ({tier}) ===\n{gtext}')

    def install(self) -> None:
        if not self.is_jit:
            return
        from ... import _rt
        from ... import install as paal_install
        from ...config import CodeReclaimConfig
        from ...config import DebugConfig
        from ...config import VaultConfig
        from ...engines import get_engine
        from ...runtime import _RUNTIME

        eng_name = self._mode.engine
        if eng_name is None:
            return

        vault_cfg: VaultConfig | None = None
        if self._mode.vault:
            if not self._vault_dir:
                raise ValueError('vault mode requires a vault_dir')
            vault_cfg = VaultConfig(
                cache_dir=self._vault_dir,
                single_pass=True,
                use_profiles=True,
                use_reloc_worker=self._mode.use_reloc_worker,
                worker_preload_cache=False,
                lazy_compiler=bool(self._mode.use_reloc_worker),
                flush_entries=8,
                compact_threshold=4,
            )

        reclaim_cfg: CodeReclaimConfig | None = None
        if self._mode.reclaim_code:
            max_b = self._mode.max_code_bytes
            hi_b = (max_b * 3) // 4 if max_b > 0 else None
            lo_b = max_b // 2 if max_b > 0 else None
            reclaim_cfg = CodeReclaimConfig(
                enabled=True,
                max_code_bytes=max_b if max_b > 0 else None,
                high_watermark_bytes=hi_b,
                low_watermark_bytes=lo_b,
                evict_idle_s=0.05 if max_b > 0 else None,
            )

        debug_cfg: DebugConfig | None = None
        if self._mode.sync_debug:
            debug_cfg = DebugConfig(sync=True, raise_on_error=True)

        install_kwargs: dict[str, ta.Any] = {}
        if eng_name == 'hir':
            install_kwargs['memory_model'] = self._mode.memory_model

        paal_install(
            threshold=self._mode.threshold,
            engine=eng_name,
            hookless=self._mode.hookless,
            direct_entries=self._mode.direct_entries if self._mode.engine == 'hir' else False,
            compile_workers=self._mode.compile_workers,
            self_accel=self._mode.self_accel,
            reclaim=reclaim_cfg,
            debug=debug_cfg,
            vault=vault_cfg,
            **install_kwargs,
        )
        self._installed = True
        # Disable JIT on this thread BEFORE resolving the lazily-loaded engine so `import paal.hir` never
        # JIT-compiles itself on the harness thread (fixes lazy-engine import timeouts).
        _rt.set_thread_disabled(True)
        try:
            rt_eng = _RUNTIME._engine  # noqa: SLF001
            self._engine_obj = rt_eng if rt_eng is not None else get_engine(eng_name)
            inner = getattr(self._engine_obj, '_inner', self._engine_obj)
            if hasattr(inner, 'on_compile'):
                self._prev_on_compile = inner.on_compile
                inner.on_compile = self._on_compile
            if hasattr(inner, 'profitability_config'):
                self._prev_profitability = inner.profitability_config
                if not self._mode.profitability:
                    from ...hir.runtime.profitconfig import DISABLED_PROFITABILITY_CONFIG

                    inner.profitability_config = DISABLED_PROFITABILITY_CONFIG
                else:
                    from ...hir.runtime.profitconfig import DEFAULT_PROFITABILITY_CONFIG

                    inner.profitability_config = DEFAULT_PROFITABILITY_CONFIG
        except Exception:  # noqa: BLE001
            self._engine_obj = None
        finally:
            _rt.set_thread_disabled(False)

    def shutdown(self) -> None:
        if not self._installed:
            return
        try:
            if self._engine_obj is not None:
                inner = getattr(self._engine_obj, '_inner', self._engine_obj)
                if hasattr(inner, 'on_compile'):
                    inner.on_compile = self._prev_on_compile
                if hasattr(inner, 'profitability_config') and self._prev_profitability is not None:
                    inner.profitability_config = self._prev_profitability
            close_fn = getattr(self._engine_obj, 'close', None)
            if callable(close_fn):
                close_fn()
        except Exception:  # noqa: BLE001, S110
            pass
        from ... import shutdown as paal_shutdown

        paal_shutdown()
        self._installed = False
        self._engine_obj = None

    def begin_case(self) -> None:
        with self._lock:
            self._hir_ops.clear()
            self._hir_pairs.clear()
            self._hir_tiers.clear()
            self._pass_chains.clear()
            self._frameless_count = 0
            self._graph_dumps.clear()
        self._arena_baseline = snapshot_arena() if self._installed else ArenaSnapshot()
        if self._engine_obj is not None:
            inner = getattr(self._engine_obj, '_inner', self._engine_obj)
            errs = getattr(inner, 'errors', None)
            if isinstance(errs, list):
                errs.clear()
                self._errors_baseline = 0
            cerrs = getattr(self._engine_obj, '_cache_errors', None)
            if isinstance(cerrs, list):
                cerrs.clear()
                self._vault_errors_baseline = 0
            stats = getattr(self._engine_obj, 'stats', None)
            if stats is not None:
                self._vault_hits_baseline = int(getattr(stats, 'hits', 0))
                self._vault_saves_baseline = int(getattr(stats, 'saved', 0))

    def wait_idle(self, *, timeout: float = 15.0) -> bool:
        if not self._installed:
            return True
        from ...testing import wait_jit_idle

        return wait_jit_idle(timeout=timeout)

    def wait_targets_or_idle(self, targets: ta.Sequence[ta.Any], *, timeout: float = 15.0) -> bool:
        """
        Wait until either every target is compiled/refused OR the user JIT queue becomes idle.
        Avoids stalling on background `self_compile_queue` work under `self_accel=True`.
        """

        if not self._installed:
            return True
        import time

        from ... import _rt
        from ...runtime import is_runtime_idle

        deadline = time.monotonic() + timeout
        calm = 0
        while time.monotonic() < deadline:
            if targets and all(self.is_target_settled(t) for t in targets):
                return True
            if self._mode.self_accel:
                qs = _rt.get_queue_stats()
                user_idle = int(qs.get('user_compile', 0)) == 0 and int(qs.get('user_tier_up', 0)) == 0
                calm = calm + 1 if user_idle else 0
                if calm >= 4:
                    return True
            else:
                calm = calm + 1 if is_runtime_idle() else 0
                if calm >= 2:
                    return True
            if self._mode.reclaim_code and self._mode.max_code_bytes > 0:
                self.trigger_reclaim(force_evict=False)
            time.sleep(0.02)
        return False

    def set_thread_disabled(self, disabled: bool) -> None:
        if not self._installed:
            return
        try:
            from ... import _rt

            _rt.set_thread_disabled(disabled)
        except Exception:  # noqa: BLE001, S110
            pass

    def trigger_reclaim(self, *, force_evict: bool = False) -> None:
        if not self._installed or not self._mode.reclaim_code:
            return
        try:
            from ... import _rt
            from ... import reclaim_code_memory

            if force_evict and self._mode.max_code_bytes > 0:
                _rt.sweep_code_cache(force=True)
            reclaim_code_memory(force_poll=True)
        except Exception:  # noqa: BLE001, S110
            pass

    def trigger_concurrent_gc(self, *, active_only: bool = False, force_fallback: bool = False) -> str | None:
        if not self._mode.concurrent_gc:
            return None
        try:
            gc_mod = importlib.import_module('paal.gc')
            res = gc_mod.collect(
                abandoned='active_only' if active_only else 'fallback',
                force_fallback=force_fallback,
            )
            if not res.reentrant_skipped and res.collected < 0:
                return f'invalid paal.gc.collect() result: {res}'
            return None
        except Exception as e:  # noqa: BLE001
            return f'paal.gc.collect() failed: {type(e).__name__}: {e}'

    def check_compact_reprs(self, targets: ta.Sequence[ta.Any], *, max_chars: int = 256_000) -> str | None:
        if not self._installed or not self._mode.sync_debug:
            return None
        from ... import get_compiled_metadata

        for fn in targets[:4]:
            code = fn if isinstance(fn, types.CodeType) else getattr(fn, '__code__', None)
            if not isinstance(code, types.CodeType):
                continue
            md = get_compiled_metadata(code)
            if md is None:
                continue
            try:
                s = repr(md)
            except Exception as e:  # noqa: BLE001
                return f'repr(compiled_metadata) raised on {code.co_qualname}: {type(e).__name__}: {e}'
            if len(s) > max_chars:
                return f'repr(compiled_metadata) blew up ({len(s)} chars > {max_chars}) on {code.co_qualname}'
        return None

    def is_target_settled(self, fn: ta.Any) -> bool:
        if not self._installed:
            return True
        import inspect

        from ... import get_compile_failure
        from ... import get_compiled_metadata

        code = fn if isinstance(fn, types.CodeType) else getattr(fn, '__code__', None)
        if self._mode.hookless and isinstance(code, types.CodeType):
            # Hookless mode leaves generators/coroutines in the interpreter (CAVEATS.md).
            gen_flags = (
                inspect.CO_GENERATOR |
                inspect.CO_COROUTINE |
                inspect.CO_ASYNC_GENERATOR |
                inspect.CO_ITERABLE_COROUTINE
            )
            if code.co_flags & gen_flags:
                return True
        if get_compile_failure(fn) is not None:
            return True
        md = get_compiled_metadata(fn)
        if md is None:
            return False
        kind = md.get('kind')
        if self._mode.engine == 'hir':
            return kind == 'hir'
        if self._mode.engine == 'rote':
            return kind == 'rote'
        return True

    def collect_errors(self) -> tuple[str, ...]:
        if not self._installed or self._engine_obj is None:
            return ()
        out: list[str] = []
        inner = getattr(self._engine_obj, '_inner', self._engine_obj)
        errs = getattr(inner, 'errors', None)
        if isinstance(errs, list):
            for e in errs[self._errors_baseline:]:
                qn = getattr(e, 'qualname', '')
                tb = getattr(e, 'traceback', str(e))
                out.append(f'HirError({qn}):\n{tb}')
        cerrs = getattr(self._engine_obj, '_cache_errors', None)
        if isinstance(cerrs, list):
            for key, msg in cerrs[self._vault_errors_baseline:]:
                out.append(f'VaultError({key}): {msg}')
        return tuple(out)

    def collect_coverage(self, targets: ta.Sequence[ta.Any], bytecodes: ta.AbstractSet[str]) -> CoverageSample:
        from ... import get_code_state
        from ... import get_compile_failure
        from ... import get_compiled_metadata

        deopt_total = 0
        compiled_count = 0
        unboxed_count = 0
        rote_forms: set[str] = set()
        refused: set[str] = set()

        if self._installed:
            for fn in targets:
                code = fn if isinstance(fn, types.CodeType) else getattr(fn, '__code__', None)
                if not isinstance(code, types.CodeType):
                    continue
                try:
                    st = get_code_state(code)
                    deopt_total += int(st.get('deopts', 0))
                    if st.get('state') == 'READY':
                        compiled_count += 1
                    if int(st.get('unboxed_sig', 0) or 0) != 0:
                        unboxed_count += 1
                except Exception:  # noqa: BLE001, S110
                    pass
                try:
                    md = get_compiled_metadata(code)
                    if md is not None:
                        sites = md.get('sites')
                        if isinstance(sites, ta.Mapping):
                            for site_st in sites.values():
                                for form in getattr(site_st, 'forms', ()) or ():
                                    rote_forms.add(str(form))
                        if md.get('unboxed_sig'):
                            unboxed_count += 1
                except Exception:  # noqa: BLE001, S110
                    pass
                try:
                    fail = get_compile_failure(code)
                    if fail is not None:
                        reason = getattr(fail, 'reason', None) or str(fail)
                        refused.add(str(reason))
                except Exception:  # noqa: BLE001, S110
                    pass

        vault_hits = 0
        vault_saves = 0
        stats = getattr(self._engine_obj, 'stats', None)
        if stats is not None:
            vault_hits = max(0, int(getattr(stats, 'hits', 0)) - self._vault_hits_baseline)
            vault_saves = max(0, int(getattr(stats, 'saved', 0)) - self._vault_saves_baseline)

        with self._lock:
            hir_ops = tuple(sorted(self._hir_ops))
            hir_pairs = tuple(sorted(self._hir_pairs))
            hir_tiers = tuple(sorted(self._hir_tiers))
            pass_chains = tuple(sorted(self._pass_chains))
            frameless_count = self._frameless_count

        intro = collect_introspection(targets, arena_before=self._arena_baseline) if self._installed else None
        return CoverageSample(
            hir_ops=hir_ops,
            hir_op_pairs=hir_pairs,
            hir_tiers=hir_tiers,
            frameless_count=frameless_count,
            unboxed_count=unboxed_count,
            compiled_count=compiled_count,
            refused_reasons=tuple(sorted(refused)),
            deopt_total=deopt_total,
            rote_forms=tuple(sorted(rote_forms)),
            bytecodes=tuple(sorted(bytecodes)),
            vault_hits=vault_hits,
            vault_saves=vault_saves,
            pass_chains=pass_chains,
            introspection=intro if intro is not None else collect_introspection(()),
        )

    def graph_dump(self) -> str:
        with self._lock:
            return '\n\n'.join(self._graph_dumps)

    def run_forcing_sweep(
            self,
            targets: ta.Sequence[types.FunctionType],
            check_fn: ta.Callable[[str], str | None],
            *,
            max_sites: int = 12,
            seed: int = 0,
    ) -> str | None:
        """
        Sampled Forcing(leave/side) + observed=True sweep over compiled HIR targets.

        Returns an error description string on mismatch/error, or None if all forced compiles matched. Degrades
        gracefully (returns None) if internal HIR forcing APIs are unavailable.
        """

        if not self._installed or self._mode.engine != 'hir' or self._mode.hookless:
            return None
        try:
            from ... import _rt
            from ... import get_compiled_metadata
            from ...runtime import _RUNTIME

            compiling = importlib.import_module('paal.hir.runtime.compiling')
            hir_errors = importlib.import_module('paal.hir.lifting.errors')
            forcing_cls = compiling.Forcing
            compile_code = compiling.compile_code
            made_from = compiling.made_from
            hir_kind = compiling.KIND
            hir_unsup = hir_errors.HirUnsupportedError
        except Exception:  # noqa: BLE001
            return None

        rng = random.Random(seed)
        direct = bool(self._mode.direct_entries)
        ordered = list(targets)
        rng.shuffle(ordered)
        budget = max(1, max_sites)
        used = 0
        obs_checked = 0

        for fn in ordered:
            if used >= budget and obs_checked >= 1:
                break
            code = getattr(fn, '__code__', None)
            if not isinstance(code, types.CodeType):
                continue
            md = get_compiled_metadata(code)
            if md is None or md.get('kind') != hir_kind:
                continue
            dicts = (fn.__globals__, getattr(fn, '__builtins__', __builtins__))
            self.set_thread_disabled(True)
            try:
                made = made_from(md, dicts=dicts, resolve_code=_RUNTIME.resolve_code)
                kept = {'profile': md['profile'], 'callee_profiles': md.get('callee_profiles', {})}
                plain = compile_code(code, made, metadata=kept, direct_entries=direct)
                n_leaves = int(plain.metadata.get('leaves', 0))
                n_sides = int(plain.metadata.get('sides', 0))
                forcings: list[ta.Any] = [forcing_cls(leave=i) for i in range(n_leaves)]
                forcings.extend(forcing_cls(side=i) for i in range(n_sides))
                rem = max(0, budget - used)
                if len(forcings) > rem:
                    forcings = rng.sample(forcings, rem) if rem > 0 else []
            except hir_unsup:
                continue
            except Exception as e:  # noqa: BLE001
                return f'forcing setup failed on {fn.__qualname__}: {type(e).__name__}: {e}'

            try:
                for force in forcings:
                    self.set_thread_disabled(True)
                    try:
                        forced = compile_code(code, made, metadata=kept, force=force, direct_entries=direct)
                        _rt.attach_code(code, forced.mem, 0, forced.metadata, 0, False)
                    except hir_unsup:
                        continue
                    except Exception as e:  # noqa: BLE001
                        return f'forcing compile failed ({fn.__qualname__}, {force}): {type(e).__name__}: {e}'

                    used += 1
                    err = check_fn(f'{fn.__qualname__} {force}')
                    if err is not None:
                        return err

                # Also test observed=True compilation mode (up to 2 targets per case).
                if obs_checked < 2:
                    self.set_thread_disabled(True)
                    try:
                        obs_made = dc.replace(made, observed=True)
                        obs = compile_code(code, obs_made, metadata=kept, direct_entries=direct)
                        _rt.attach_code(code, obs.mem, 0, obs.metadata, 0, False)
                    except hir_unsup:
                        continue
                    except Exception as e:  # noqa: BLE001
                        return f'observed compile failed ({fn.__qualname__}): {type(e).__name__}: {e}'

                    obs_checked += 1
                    err = check_fn(f'{fn.__qualname__} observed=True')
                    if err is not None:
                        return err
            finally:
                # Restore the unforced compiled code so subsequent phases stay clean.
                self.set_thread_disabled(True)
                try:
                    _rt.attach_code(code, plain.mem, 0, plain.metadata, 0, False)
                except Exception:  # noqa: BLE001, S110
                    pass

        return None

    def run_cross_arch_check(
            self,
            targets: ta.Sequence[types.FunctionType],
            *,
            max_targets: int = 3,
            seed: int = 0,
    ) -> str | None:
        """Assemble profiled HIR targets for the non-host arch (arm64 on amd64, etc.) to catch backend bugs."""

        if not self._installed or self._mode.engine != 'hir':
            return None
        try:
            from ... import _rt
            from ... import get_compiled_metadata
            from ...targets import Target

            compiling = importlib.import_module('paal.hir.runtime.compiling')
            hir_errors = importlib.import_module('paal.hir.lifting.errors')
            generate = compiling.generate
            made_from = compiling.made_from
            plan_sites = compiling.plan_sites
            hir_kind = compiling.KIND
            hir_unsup = hir_errors.HirUnsupportedError
            host_arch = str(_rt.get_build_info().get('machine', 'amd64'))
        except Exception:  # noqa: BLE001
            return None

        arches = ('arm64',) if host_arch == 'amd64' else ('amd64',)
        ordered = list(targets)
        if len(ordered) > max_targets:
            ordered = random.Random(seed).sample(ordered, max_targets)

        self.set_thread_disabled(True)
        for fn in ordered:
            code = getattr(fn, '__code__', None)
            if not isinstance(code, types.CodeType):
                continue
            md = get_compiled_metadata(code)
            if md is None or md.get('kind') != hir_kind:
                continue
            try:
                made = made_from(md)
                made = dc.replace(made, site_plans=plan_sites(code, made.profile))
            except Exception:  # noqa: BLE001, S112
                continue
            for arch in arches:
                try:
                    gen = generate(
                        code,
                        made,
                        target=Target(arch, 'linux'),
                        direct_entries=self._mode.direct_entries,
                    )
                    if not gen.machine:
                        return f'cross-arch {arch} produced empty machine code for {fn.__qualname__}'
                except hir_unsup:
                    continue
                except Exception as e:  # noqa: BLE001
                    return f'cross-arch {arch} error on {fn.__qualname__}: {type(e).__name__}: {e}'
        return None

    def run_pass_bisect_check(
            self,
            targets: ta.Sequence[types.FunctionType],
            check_fn: ta.Callable[[str], str | None],
            *,
            max_targets: int = 4,
            bisect_on_fail: bool = True,
    ) -> str | None:
        """
        White-box HIR pass-bisection oracle: recompiles each target with 0 optimization passes (`passes=()`)
        and verifies parity with `ceval`. If `check_fn` fails on the full pipeline while 0-pass matches (or
        vice versa), optionally binary-searches `default_passes()` to identify the exact offending pass.
        """

        if not self._installed or self._mode.engine != 'hir' or self._mode.hookless:
            return None
        try:
            from ... import _rt
            from ... import get_compiled_metadata
            from ...runtime import _RUNTIME

            compiling = importlib.import_module('paal.hir.runtime.compiling')
            pipelines = importlib.import_module('paal.hir.passes.pipelines')
            hir_errors = importlib.import_module('paal.hir.lifting.errors')
            compile_code = compiling.compile_code
            made_from = compiling.made_from
            hir_kind = compiling.KIND
            hir_unsup = hir_errors.HirUnsupportedError
            all_passes = tuple(pipelines.default_passes())
        except Exception:  # noqa: BLE001
            return None

        direct = bool(self._mode.direct_entries)
        checked = 0
        for fn in targets:
            if checked >= max_targets:
                break
            code = getattr(fn, '__code__', None)
            if not isinstance(code, types.CodeType):
                continue
            md = get_compiled_metadata(code)
            if md is None or md.get('kind') != hir_kind:
                continue
            dicts = (fn.__globals__, getattr(fn, '__builtins__', __builtins__))
            self.set_thread_disabled(True)
            try:
                made = made_from(md, dicts=dicts, resolve_code=_RUNTIME.resolve_code)
                kept = {'profile': md['profile'], 'callee_profiles': md.get('callee_profiles', {})}
                full = compile_code(code, made, metadata=kept, direct_entries=direct)
            except hir_unsup:
                continue
            except Exception as e:  # noqa: BLE001
                return f'pass-oracle setup failed on {fn.__qualname__}: {type(e).__name__}: {e}'

            checked += 1
            try:
                # 1. Check 0-pass raw lifted HIR.
                self.set_thread_disabled(True)
                try:
                    raw = compile_code(code, made, metadata=kept, passes=(), direct_entries=direct)
                    _rt.attach_code(code, raw.mem, 0, raw.metadata, 0, False)
                except hir_unsup:
                    continue
                except Exception as e:  # noqa: BLE001
                    return f'pass-oracle passes=() compile failed on {fn.__qualname__}: {type(e).__name__}: {e}'

                err_zero = check_fn(f'{fn.__qualname__} passes=()')
                if err_zero is not None:
                    return f'pass-oracle (0-pass lifter/lowerer divergence): {err_zero}'

                # 2. Check full default_passes() pipeline; if it diverges while 0-pass matched, bisect!
                self.set_thread_disabled(True)
                _rt.attach_code(code, full.mem, 0, full.metadata, 0, False)
                err_full = check_fn(f'{fn.__qualname__} passes=full')
                if err_full is not None:
                    if not bisect_on_fail or not all_passes:
                        return f'pass-oracle (full pipeline divergence): {err_full}'
                    lo, hi = 0, len(all_passes)
                    culprit_err = err_full
                    while lo + 1 < hi:
                        mid = (lo + hi) // 2
                        self.set_thread_disabled(True)
                        try:
                            part = compile_code(
                                code,
                                made,
                                metadata=kept,
                                passes=all_passes[:mid],
                                direct_entries=direct,
                            )
                            _rt.attach_code(code, part.mem, 0, part.metadata, 0, False)
                        except hir_unsup:
                            lo = mid
                            continue
                        except Exception as e:  # noqa: BLE001
                            culprit_err = f'{type(e).__name__}: {e}'
                            hi = mid
                            continue
                        err_mid = check_fn(f'{fn.__qualname__} passes[:{mid}]')
                        if err_mid is None:
                            lo = mid
                        else:
                            culprit_err = err_mid
                            hi = mid
                    offender = type(all_passes[hi - 1]).__name__
                    return (
                        f'pass-oracle bisected culprit pass[{hi - 1}]={offender} '
                        f'on {fn.__qualname__}: {culprit_err}'
                    )
            finally:
                self.set_thread_disabled(True)
                try:
                    _rt.attach_code(code, full.mem, 0, full.metadata, 0, False)
                except Exception:  # noqa: BLE001, S110
                    pass

        return None


def check_malformed_code(code: types.CodeType) -> str | None:
    """
    Feed a deliberately malformed `CodeType` through paal's bytecode decoder and HIR/rote compile frontends
    WITHOUT executing it in ceval. Returns an error message only on unexpected internal crashes (expected
    UnsupportedError / ExceptionTableError / HirUnsupportedError are treated as clean fail-closed refusals).
    """

    expected_excs: list[type[BaseException]] = [ValueError]
    try:
        dec_mod = importlib.import_module('paal.bytecode.decoding')
        exct_mod = importlib.import_module('paal.bytecode.exceptiontable')
        expected_excs.append(dec_mod.UnsupportedError)
        expected_excs.append(exct_mod.ExceptionTableError)
        decode_fn = dec_mod.decode
    except Exception:  # noqa: BLE001
        return None

    expected_tuple = tuple(expected_excs)
    try:
        decode_fn(code, refuse_instrumented=False)
    except expected_tuple:
        return None
    except Exception as e:  # noqa: BLE001
        return f'decode() crashed on malformed bytecode: {type(e).__name__}: {e}'

    # If decode() accepted it as structurally valid, also check HIR graph building + rote compilation fail-closed.
    try:
        hir_comp = importlib.import_module('paal.hir.runtime.compiling')
        hir_errs = importlib.import_module('paal.hir.lifting.errors')
        hir_tiers = importlib.import_module('paal.hir.runtime.tiers')
        try:
            g = hir_comp.build_graph(code, hir_comp.Inputs(tier=hir_tiers.FIRST))
            if hasattr(g, 'dispose'):
                g.dispose()
        except (*expected_tuple, hir_errs.HirUnsupportedError):
            pass
        except Exception as e:  # noqa: BLE001
            return f'hir.build_graph() crashed on malformed bytecode: {type(e).__name__}: {e}'
    except ImportError:
        pass

    return None
