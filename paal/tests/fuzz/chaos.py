"""
Free-threaded concurrency & chaos stress runner for compiled fuzz modules.

Runs a case module's `run_typical` and `run_adversarial` concurrently across multiple threads while a chaos thread
perturbs `sys.monitoring` events, triggers `gc.collect()`, invokes `mutate_state()`, and mutates module globals.
Racy Python exceptions are expected and ignored; crashes, deadlocks, sanitizer violations, and unexpected internal
errors (`SystemError`, `AssertionError`, etc.) fail immediately.
"""
import gc
import random
import sys
import threading
import time
import types
import typing as ta


##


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
)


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

    stop = threading.Event()
    unexpected: list[str] = []
    err_lock = threading.Lock()

    def worker(tid: int) -> None:
        rng = random.Random(seed + tid * 97 + 1)
        while not stop.is_set():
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

        junk_keys: list[str] = []
        try:
            while not stop.is_set():
                r = rng.random()
                if r < 0.25 and owns_tool:
                    try:
                        mon.set_events(tool, mon.events.PY_START)
                        time.sleep(0.002)
                        mon.set_events(tool, 0)
                    except ValueError:
                        owns_tool = False
                elif r < 0.45:
                    if concurrent_gc_fn is not None and rng.random() < 0.7:
                        gc_err = concurrent_gc_fn(rng.random() < 0.35)
                        if gc_err is not None:
                            with err_lock:
                                if len(unexpected) < 8:
                                    unexpected.append(f'chaos-gc: {gc_err}')
                    else:
                        gc.collect(0)
                elif r < 0.55 and reclaim_fn is not None:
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
                elif r < 0.85:
                    k = f'_fuzz_chaos_{rng.randrange(32)}'
                    mod.__dict__[k] = rng.randrange(100)
                    junk_keys.append(k)
                    if len(junk_keys) > 16:
                        mod.__dict__.pop(junk_keys.pop(0), None)
                else:
                    time.sleep(0.002)
        finally:
            for k in junk_keys:
                mod.__dict__.pop(k, None)
            if owns_tool:
                try:
                    mon.set_events(tool, 0)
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
