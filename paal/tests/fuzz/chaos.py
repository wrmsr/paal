"""
Free-threaded concurrency & chaos stress runner for compiled fuzz modules.

Runs a case module's `run_typical` and `run_adversarial` concurrently across multiple threads while a chaos thread
perturbs `sys.monitoring` events with live callbacks (returning `DISABLE`, inspecting frames, toggling local events,
and raising guarded exceptions), triggers `gc.collect()` and brief `gc.set_threshold(1, 1, 1)` bursts, invokes
`mutate_state()`, mutates module globals, and performs reversible class/callable mutations. Racy Python exceptions
are expected and ignored; crashes, deadlocks, sanitizer violations, and unexpected internal errors (`SystemError`,
`AssertionError`, etc.) fail immediately.
"""
import gc
import random
import sys
import threading
import time
import types
import typing as ta


##


class _ChaosMonitoringError(Exception):
    """Sentinel exception raised intentionally from chaos `sys.monitoring` callbacks on target module frames."""


class _ChaosMixin:
    _paal_chaos_mixin = 1


_EXPECTED_RACY_EXCS: tuple[type[Exception], ...] = (
    AttributeError,
    IndexError,
    KeyError,
    LookupError,
    NameError,
    OverflowError,
    StopIteration,
    TypeError,
    UnboundLocalError,
    ValueError,
    ZeroDivisionError,
    _ChaosMonitoringError,
)


def _collect_chaos_targets(
        mod: types.ModuleType,
) -> tuple[list[types.CodeType], list[type], list[types.FunctionType]]:
    """Collect module-owned code objects, mutable user classes, and functions with defaults for reversible chaos."""

    mod_name = mod.__name__
    codes: list[types.CodeType] = []
    seen_codes: set[int] = set()
    classes: list[type] = []
    fns_with_defaults: list[types.FunctionType] = []

    def add_code(c: types.CodeType) -> None:
        if id(c) not in seen_codes:
            seen_codes.add(id(c))
            codes.append(c)

    for val in list(vars(mod).values()):
        if isinstance(val, types.FunctionType) and val.__module__ == mod_name:
            add_code(val.__code__)
            if val.__defaults__ is not None and val.__name__ not in (
                'run_typical',
                'run_adversarial',
                'mutate_state',
                'refcount_probe',
            ):
                fns_with_defaults.append(val)
        elif isinstance(val, type) and val.__module__ == mod_name:
            # Skip enums, ABCs, dataclasses with slots, or exception types that shouldn't be mutated.
            if not issubclass(val, BaseException):
                classes.append(val)
            for member in vars(val).values():
                if isinstance(member, types.FunctionType) and member.__module__ == mod_name:
                    add_code(member.__code__)
                elif isinstance(member, (classmethod, staticmethod)):
                    inner = getattr(member, '__func__', None)
                    if isinstance(inner, types.FunctionType) and inner.__module__ == mod_name:
                        add_code(inner.__code__)
                elif isinstance(member, property):
                    for part in (member.fget, member.fset, member.fdel):
                        if isinstance(part, types.FunctionType) and part.__module__ == mod_name:
                            add_code(part.__code__)

    return codes, classes, fns_with_defaults


def run_module_chaos(
        mod: types.ModuleType,
        *,
        seed: int = 0,
        n_threads: int = 4,
        duration_s: float = 0.4,
        disable_chaos_thread: ta.Callable[[], None] | None = None,
        reclaim_fn: ta.Callable[[], None] | None = None,
        concurrent_gc_fn: ta.Callable[[bool], str | None] | None = None,
        expected_exc_names: frozenset[str] = frozenset(),
) -> str | None:
    """
    Exercise `mod` concurrently under `n_threads` worker threads + 1 chaos perturbation thread for `duration_s`.
    Returns an error string if an unexpected exception occurs or threads hang, else `None`.
    """

    run_typical = getattr(mod, 'run_typical', None)
    if not callable(run_typical):
        return None
    run_adversarial = getattr(mod, 'run_adversarial', None)
    mutate_state = getattr(mod, 'mutate_state', None)
    typical_steps = max(1, int(getattr(mod, 'TYPICAL_STEPS', 2)))
    adversarial_steps = max(0, int(getattr(mod, 'ADVERSARIAL_STEPS', 0)))
    mutate_phases = max(0, int(getattr(mod, 'MUTATE_PHASES', 0)))

    mod_codes, mod_classes, mod_default_fns = _collect_chaos_targets(mod)
    mod_code_set = frozenset(mod_codes)

    # Shared generator factories for concurrent same-generator hammering (probing `gen_resume` races like RT-B7).
    raw_gen_factories = getattr(mod, 'SHARED_GEN_FACTORIES', ())
    gen_factories: list[ta.Callable[[], ta.Any]] = [f for f in raw_gen_factories if callable(f)]
    shared_gens: list[ta.Any] = []
    gen_lock = threading.Lock()
    for fac in gen_factories:
        try:
            shared_gens.append(fac())
        except Exception:  # noqa: BLE001, S112
            continue

    stop = threading.Event()
    unexpected: list[str] = []
    err_lock = threading.Lock()
    worker_tids: set[int] = set()

    def _hammer_shared_gen(rng: random.Random) -> None:
        if not shared_gens:
            return
        idx = rng.randrange(len(shared_gens))
        g = shared_gens[idx]
        try:
            # Hammer `next(g)` and `g.send(None)` concurrently (probing `gen_resume` CAS races like RT-B7);
            # avoid concurrent `g.close()` which triggers an upstream CPython 3.15.3t race on shared frames.
            if rng.random() < 0.70:
                next(g)
            else:
                g.send(None)
        except (StopIteration, ValueError, RuntimeError):
            # ValueError("generator already executing") and StopIteration are expected under contention.
            if rng.random() < 0.35 and idx < len(gen_factories):
                with gen_lock:
                    try:
                        shared_gens[idx] = gen_factories[idx]()
                    except Exception:  # noqa: BLE001, S110
                        pass

    def worker(tid: int) -> None:
        worker_tids.add(threading.get_ident())
        rng = random.Random(seed + tid * 97 + 1)
        while not stop.is_set():
            if shared_gens and rng.random() < 0.35:
                try:
                    _hammer_shared_gen(rng)
                except _EXPECTED_RACY_EXCS:
                    pass
                except Exception as e:  # noqa: BLE001
                    if type(e).__name__ in expected_exc_names or type(e).__qualname__ in expected_exc_names:
                        continue
                    with err_lock:
                        if len(unexpected) < 8:
                            unexpected.append(f'worker-{tid}-gen: {type(e).__qualname__}: {e}')
                continue

            use_adv = callable(run_adversarial) and adversarial_steps > 0 and rng.random() < 0.35
            try:
                if use_adv and callable(run_adversarial):
                    run_adversarial(rng.randrange(adversarial_steps))
                else:
                    run_typical(rng.randrange(typical_steps))
            except _EXPECTED_RACY_EXCS:
                pass
            except Exception as e:  # noqa: BLE001
                if type(e).__name__ in expected_exc_names or type(e).__qualname__ in expected_exc_names:
                    continue
                with err_lock:
                    if len(unexpected) < 8:
                        unexpected.append(f'worker-{tid}: {type(e).__qualname__}: {e}')

    def chaos() -> None:
        if disable_chaos_thread is not None:
            disable_chaos_thread()
        rng = random.Random(seed + 1337)
        mon = sys.monitoring
        tool = 4
        owns_tool = False
        try:
            mon.use_tool_id(tool, 'paal-fuzz-chaos')
            owns_tool = True
        except ValueError:
            owns_tool = False

        orig_gc_thresh = gc.get_threshold()
        gc_thresh_modified = False
        junk_keys: list[str] = []
        touched_local_codes: set[types.CodeType] = set()
        registered_events: set[int] = set()
        saved_bases: dict[type, tuple[type, ...]] = {}
        added_cls_attrs: list[tuple[type, str]] = []
        saved_defaults: dict[types.FunctionType, tuple[ta.Any, ...]] = {}

        # Guarded callbacks targeting only fuzz-module frames so runtime/pytest threads are never disturbed.
        cb_ticks = 0

        def cb_disable(code: types.CodeType, _offset: int) -> ta.Any:
            if threading.get_ident() not in worker_tids or code not in mod_code_set:
                return None
            return mon.DISABLE

        def cb_inspect(code: types.CodeType, _offset: int, *_rest: ta.Any) -> ta.Any:
            nonlocal cb_ticks
            if threading.get_ident() not in worker_tids or code not in mod_code_set:
                return None
            cb_ticks += 1
            if (cb_ticks & 63) == 17:
                raise _ChaosMonitoringError('chaos monitoring callback')
            return None

        mon_ev_py_start = mon.events.PY_START
        mon_ev_call = mon.events.CALL
        mon_ev_py_return = mon.events.PY_RETURN

        try:
            while not stop.is_set():
                r = rng.random()
                if r < 0.22 and owns_tool:
                    try:
                        mode = rng.randrange(3)
                        if mode == 0:
                            mon.register_callback(tool, mon_ev_py_start, cb_disable)
                            registered_events.add(mon_ev_py_start)
                            mon.set_events(tool, mon_ev_py_start)
                            time.sleep(0.002)
                            mon.set_events(tool, 0)
                        elif mode == 1:
                            mon.register_callback(tool, mon_ev_call, cb_inspect)
                            mon.register_callback(tool, mon_ev_py_return, cb_inspect)
                            registered_events.add(mon_ev_call)
                            registered_events.add(mon_ev_py_return)
                            mon.set_events(tool, mon_ev_call | mon_ev_py_return)
                            time.sleep(0.002)
                            mon.set_events(tool, 0)
                        elif mod_codes:
                            target_code = rng.choice(mod_codes)
                            mon.register_callback(tool, mon_ev_py_start, cb_inspect)
                            registered_events.add(mon_ev_py_start)
                            mon.set_local_events(tool, target_code, mon_ev_py_start)
                            touched_local_codes.add(target_code)
                            time.sleep(0.002)
                            mon.set_local_events(tool, target_code, 0)
                    except ValueError:
                        owns_tool = False
                elif r < 0.36:
                    # Brief aggressive GC threshold burst (always restored promptly and in finally).
                    try:
                        gc.set_threshold(1, 1, 1)
                        gc_thresh_modified = True
                        time.sleep(0.003)
                    finally:
                        gc.set_threshold(*orig_gc_thresh)
                        gc_thresh_modified = False
                elif r < 0.50:
                    if concurrent_gc_fn is not None and rng.random() < 0.7:
                        gc_err = concurrent_gc_fn(rng.random() < 0.35)
                        if gc_err is not None:
                            with err_lock:
                                if len(unexpected) < 8:
                                    unexpected.append(f'chaos-gc: {gc_err}')
                    else:
                        gc.collect(0)
                elif r < 0.58 and reclaim_fn is not None:
                    reclaim_fn()
                elif r < 0.70 and callable(mutate_state) and mutate_phases > 0:
                    try:
                        mutate_state(rng.randrange(mutate_phases))
                    except _EXPECTED_RACY_EXCS:
                        pass
                    except Exception as e:  # noqa: BLE001
                        with err_lock:
                            if len(unexpected) < 8:
                                unexpected.append(f'chaos-mutate: {type(e).__qualname__}: {e}')
                elif r < 0.82 and (mod_classes or mod_default_fns):
                    # Reversible concurrent type/callable mutations (`__bases__`, class attrs, `__defaults__`).
                    if mod_classes and (not mod_default_fns or rng.random() < 0.75):
                        cls = rng.choice(mod_classes)
                        if rng.random() < 0.5:
                            attr = f'_paal_chaos_attr_{rng.randrange(8)}'
                            try:
                                if not hasattr(cls, attr):
                                    added_cls_attrs.append((cls, attr))
                                setattr(cls, attr, rng.randrange(100))
                            except (AttributeError, TypeError):
                                pass
                        elif cls.__bases__ == (object,) and '__slots__' not in cls.__dict__:
                            try:
                                saved_bases.setdefault(cls, cls.__bases__)
                                cls.__bases__ = (_ChaosMixin,)
                                time.sleep(0.001)
                                cls.__bases__ = saved_bases[cls]
                            except TypeError:
                                pass
                    elif mod_default_fns:
                        fn = rng.choice(mod_default_fns)
                        orig_d = fn.__defaults__
                        if orig_d is not None:
                            saved_defaults.setdefault(fn, orig_d)
                            try:
                                fn.__defaults__ = tuple(
                                    (x + 1 if type(x) is int else x) for x in orig_d
                                )
                            except TypeError:
                                pass
                elif r < 0.92:
                    k = f'_fuzz_chaos_{rng.randrange(32)}'
                    mod.__dict__[k] = rng.randrange(100)
                    junk_keys.append(k)
                    if len(junk_keys) > 16:
                        mod.__dict__.pop(junk_keys.pop(0), None)
                else:
                    time.sleep(0.002)
        finally:
            if gc_thresh_modified:
                gc.set_threshold(*orig_gc_thresh)
            for cls, orig_b in saved_bases.items():
                try:
                    cls.__bases__ = orig_b
                except TypeError:
                    pass
            for cls, attr in added_cls_attrs:
                try:
                    if attr in cls.__dict__:
                        delattr(cls, attr)
                except (AttributeError, TypeError):
                    pass
            for fn, orig_d in saved_defaults.items():
                try:
                    fn.__defaults__ = orig_d
                except TypeError:
                    pass
            for k in junk_keys:
                mod.__dict__.pop(k, None)
            if owns_tool:
                try:
                    mon.set_events(tool, 0)
                    for tc in touched_local_codes:
                        mon.set_local_events(tool, tc, 0)
                    for ev in registered_events:
                        mon.register_callback(tool, ev, None)
                    mon.free_tool_id(tool)
                except ValueError:
                    pass

    threads = [
        threading.Thread(target=worker, args=(i,), name=f'fuzz-mt-{i}', daemon=True)
        for i in range(n_threads)
    ]
    threads.append(threading.Thread(target=chaos, name='fuzz-chaos', daemon=True))
    for t in threads:
        t.start()

    time.sleep(duration_s)
    stop.set()

    hung: list[str] = []
    for t in threads:
        t.join(timeout=15.0)
        if t.is_alive():
            hung.append(t.name)

    if hung:
        return f'chaos threads failed to terminate: {hung}'
    if unexpected:
        return '; '.join(unexpected)
    return None
