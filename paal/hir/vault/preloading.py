"""
Eager boot-time Vault preloader and live module code-object collector (`collect_module_codes`, `preload_modules`).

Walks already-imported modules via raw `__dict__` access (zero imports, zero `getattr`, zero heap scans), optionally
pre-seeds CPython 3.15 split-table `_ht_cached_keys` on pure `@dataclass` types without running Python code, and
validates/materializes cached Vault artifacts across ephemeral scratch worker threads.
"""
import functools
import sys
import types
import typing as ta

from ... import _rt
from ...runtime import JitRuntime
from ...utils import dataclasses as dc
from ...workers.threads import enter_scratch_thread
from ...workers.threads import exit_scratch_thread
from .keys import code_digest
from .stubs_cache import ensure_cached_entry_stubs


if ta.TYPE_CHECKING:
    from .engine import CachingHirEngine


##


_ROOT_PKG = __name__.partition('.')[0]
_VAULT_MOD_PREFIX = f'{_ROOT_PKG}.hir.vault'
_HEAPTYPE_FLAG = 1 << 9
_MISSING_ATTR: object = object()


def _try_preseed_dataclass_keys(cls: type) -> bool:
    """
    Safely pre-seed CPython 3.15's split-table `_ht_cached_keys` for a pure Python `@dataclass` at boot time
    WITHOUT executing ANY Python code (`__new__`, `__init__`, `__setattr__`, or `__del__`).

    Python's `@dataclass` attaches its generated `__init__` via `exec()` AFTER `type_new`, so CPython leaves
    `_ht_cached_keys = NULL` until the first instance is constructed. By allocating one shell instance via pure-C
    `object.__new__(cls)` and populating declared fields via pure-C `object.__setattr__(inst, name, None)` (strictly
    for pure heap types inheriting `object` with zero `__del__`, `__slots__`, or data descriptors), boot-time
    `preload_modules` can immediately validate & attach `@dataclass` methods before the first instance exists!
    """

    td = type.__dict__['__dict__'].__get__(cls)
    fields = td.get('__dataclass_fields__')
    if type(fields) is not dict or not fields:
        return False
    mro = type.__dict__['__mro__'].__get__(cls)
    if mro[-1] is not object:
        return False

    for base in mro[:-1]:
        if not (base.__flags__ & _HEAPTYPE_FLAG):
            return False
        btd = type.__dict__['__dict__'].__get__(base)
        if '__del__' in btd or '__slots__' in btd:
            return False

    field_type_marker = getattr(dc, '_FIELD', None)
    names: list[str] = []
    for fname, fobj in fields.items():
        if type(fname) is not str:
            continue
        if field_type_marker is not None and getattr(fobj, '_field_type', None) is not field_type_marker:
            continue
        is_descr = False
        for base in mro[:-1]:
            btd = type.__dict__['__dict__'].__get__(base)
            bval = btd.get(fname, _MISSING_ATTR)
            if bval is not _MISSING_ATTR and hasattr(type(bval), '__set__'):
                is_descr = True
                break

        if not is_descr:
            names.append(fname)

    if not names:
        return False
    # Skip if `_ht_cached_keys` is already populated for this class!
    if _rt.plan_instance_attr(cls, sys.intern(names[0])) is not None:
        return False

    try:
        inst: object = object.__new__(cls)
        for fname in names:
            object.__setattr__(inst, fname, None)
        del inst
    except Exception:  # noqa: BLE001
        return False

    return True


def collect_module_codes(
        module_prefixes: ta.Sequence[str],
        *,
        warm_dataclasses: bool = False,
) -> list[tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]]]]:
    """
    Walk already-imported modules matching `module_prefixes` via raw `__dict__` access ONLY (zero imports,
    zero `getattr`, zero heap scans!) and return `(code, (globals_dict, builtins_dict))` pairs.
    """

    import builtins  # noqa: PLC0415

    bdict = builtins.__dict__
    seen: set[int] = set()
    out: list[tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]]]] = []

    def visit_func(fn: types.FunctionType) -> None:
        c = fn.__code__
        if id(c) in seen:
            return
        seen.add(id(c))
        g = fn.__globals__
        if type(g) is dict:
            out.append((c, (g, bdict)))

    def visit_class(root_cls: type, mod_name: str) -> None:
        stack: list[tuple[type, int]] = [(root_cls, 0)]
        while stack:
            cls, depth = stack.pop()
            if depth > 4:
                continue
            # Only walk classes defined in this module to avoid revisiting imported stdlib classes repeatedly.
            if type.__dict__['__module__'].__get__(cls) != mod_name:
                continue
            if warm_dataclasses:
                _try_preseed_dataclass_keys(cls)
            td = type.__dict__['__dict__'].__get__(cls)
            for val in td.copy().values():
                vtp = type(val)
                if vtp is types.FunctionType:
                    visit_func(val)

                elif vtp is classmethod:
                    inner = classmethod.__dict__['__func__'].__get__(val)
                    if type(inner) is types.FunctionType:
                        visit_func(inner)

                elif vtp is staticmethod:
                    inner = staticmethod.__dict__['__func__'].__get__(val)
                    if type(inner) is types.FunctionType:
                        visit_func(inner)

                elif vtp is property or issubclass(vtp, property):
                    fget = property.fget.__get__(val)  # type: ignore[union-attr]
                    fset = property.fset.__get__(val)  # type: ignore[union-attr]
                    if type(fget) is types.FunctionType:
                        visit_func(fget)
                    if type(fset) is types.FunctionType:
                        visit_func(fset)

                elif vtp is functools.cached_property or issubclass(vtp, functools.cached_property):
                    od = object.__getattribute__(val, '__dict__')
                    if type(od) is dict and type(od.get('func')) is types.FunctionType:
                        visit_func(od['func'])

                elif issubclass(vtp, type):
                    stack.append((val, depth + 1))

    for mname, mod in list(sys.modules.items()):
        if type(mod) is not types.ModuleType:
            continue
        if not any(mname == p or mname.startswith(p + '.') for p in module_prefixes):
            continue
        md = mod.__dict__
        if type(md) is not dict:
            continue

        for val in list(md.values()):
            vtp = type(val)
            if vtp is types.FunctionType:
                if val.__module__ == mname:
                    visit_func(val)

            elif issubclass(vtp, type):
                visit_class(val, mname)

    return out


def preload_modules(
        engine: CachingHirEngine,
        module_prefixes: ta.Sequence[str],
        *,
        runtime: JitRuntime | None = None,
        workers: int = 1,
        warm_dataclasses: bool = True,
        self_accel: bool = False,
        bootstrap_vault: bool = False,
        compiler_prefixes: ta.Sequence[str] = (),
) -> dict[str, int]:
    """
    Eagerly load, validate, materialize, and attach all cached artifacts for already-imported modules matching
    `module_prefixes`. Ideal for boot-time pre-warming of `paal`'s own compiler (`('paal.qbe', 'paal.asm',
    'paal.mir', 'paal.hir', 'paal.cpy', 'paal.bytecode', 'paal.sites')`) right after `paal.install()`.

    When `bootstrap_vault=True`, first loads `<root>.hir.vault` interpreted so Vault's own decode/validate/materialize
    functions attach as `CODE_READY`, then runs the remaining `module_prefixes` with `self_accel=True`
    (`set_thread_self_accel(True, enqueue=False)`) so Vault uses its own compiled code to load the rest.

    On free-threaded CPython 3.15t, passing `workers=4` parallelizes SHA-256 hashing, decompression, validation,
    and `CodeMemory` materialization across threads with no GIL contention!
    """

    if runtime is None:
        from ... import runtime as _paal_runtime  # noqa: PLC0415

        runtime = _paal_runtime._RUNTIME  # noqa: SLF001

    # Disable JIT hook on the calling thread while setting up preload (preserving any outer disabled state so
    # callers like `paal.install()` keep their own disabled boundary intact).
    prev_disabled = _rt.is_thread_disabled()
    if not prev_disabled:
        _rt.set_thread_disabled(True)
    try:
        vault_bootstrapped = 0
        boot_stubs_from_cache = 0
        boot_loaded_ids: set[int] = set()
        if bootstrap_vault:
            vault_pairs = collect_module_codes((_VAULT_MOD_PREFIX,), warm_dataclasses=warm_dataclasses)
            pre_ready = {id(c) for c, _ in vault_pairs if _rt.get_code_state(c)['state'] == 'READY'}
            boot_res = preload_modules(
                engine,
                (_VAULT_MOD_PREFIX,),
                runtime=runtime,
                workers=1,
                warm_dataclasses=warm_dataclasses,
                self_accel=False,
                bootstrap_vault=False,
            )
            vault_bootstrapped = boot_res['loaded']
            boot_stubs_from_cache = boot_res['stubs_from_cache']
            if vault_bootstrapped > 0:
                boot_loaded_ids = {
                    id(c) for c, _ in vault_pairs
                    if id(c) not in pre_ready and _rt.get_code_state(c)['state'] == 'READY'
                }
            if vault_bootstrapped > 0 or pre_ready:
                self_accel = True

        tgt = engine._target()  # noqa: SLF001
        stubs_from_cache = bool(boot_stubs_from_cache)
        if engine.direct_entries:
            _, hit_stubs = ensure_cached_entry_stubs(
                engine.router,
                target=tgt,
                read_only=engine.config.read_only,
                worker=engine._worker_pool,  # noqa: SLF001
            )
            stubs_from_cache = stubs_from_cache or hit_stubs
            engine.helpers_cache.get(
                tgt,
                direct_entries=True,
                store=engine.router,
                read_only=engine.config.read_only,
                worker=engine._worker_pool,  # noqa: SLF001
            )
        else:
            engine.helpers_cache.get(
                tgt,
                direct_entries=False,
                store=engine.router,
                read_only=engine.config.read_only,
                worker=engine._worker_pool,  # noqa: SLF001
            )

        pairs = collect_module_codes(module_prefixes, warm_dataclasses=warm_dataclasses)
        info_by_pack_dir: dict[str, tuple[set[str], set[str] | None]] = {}
        union_by_dirs: dict[tuple[str, ...], tuple[set[str], set[str] | None]] = {}
        stores_by_root_pkg: dict[str, tuple[ta.Any, ...]] = {}
        pair_stores: list[
            tuple[types.CodeType, tuple[dict[str, ta.Any], dict[str, ta.Any]], set[str] | None, set[str] | None]
        ] = []
        boot_overlap = 0
        for code, dicts in pairs:
            if _rt.get_code_state(code)['state'] == 'READY':
                if id(code) in boot_loaded_ids:
                    boot_overlap += 1
                continue
            mname = dicts[0].get('__name__') if type(dicts[0]) is dict else None
            if type(mname) is str and mname and mname != '__main__':
                rpkg = mname.partition('.')[0]
                sts = stores_by_root_pkg.get(rpkg)
                if sts is None:
                    sts = engine.router.read_stores_for_code(code, dicts)
                    stores_by_root_pkg[rpkg] = sts
            else:
                sts = engine.router.read_stores_for_code(code, dicts)
            if not sts:
                pair_stores.append((code, dicts, None, None))
                continue
            dir_key = tuple(s.pack_dir for s in sts)
            uinfo = union_by_dirs.get(dir_key)
            if uinfo is None:
                ukeys: set[str] = set()
                uqnames: set[str] | None = set()
                for s in sts:
                    sinfo = info_by_pack_dir.get(s.pack_dir)
                    if sinfo is None:
                        sinfo = s.list_code_keys_and_qualnames(cpu_caps=tgt.effective_cpu_caps)
                        info_by_pack_dir[s.pack_dir] = sinfo
                    ukeys.update(sinfo[0])
                    if uqnames is not None:
                        if sinfo[1] is None:
                            uqnames = None
                        else:
                            uqnames.update(sinfo[1])
                uinfo = (ukeys, uqnames)
                union_by_dirs[dir_key] = uinfo
            pair_stores.append((code, dicts, uinfo[0], uinfo[1]))

        use_self_accel = bool(self_accel) and _rt.is_installed()

        def compiler_hit(globs: dict[str, ta.Any]) -> bool:
            mod = globs.get('__name__') if type(globs) is dict else None
            if type(mod) is not str or mod == _VAULT_MOD_PREFIX or mod.startswith(_VAULT_MOD_PREFIX + '.'):
                return False
            return any(mod == p or mod.startswith(p + '.') for p in compiler_prefixes)

        prime_loaded = prime_skipped = prime_missing = prime_compiler = 0
        if use_self_accel and runtime.hookless_session.is_active() and pair_stores:
            # In hookless mode, bootstrapped vault functions need one `PY_START` encounter + `swap_vectorcalls()`
            # before they dispatch natively via `vectorcall_entry`. Prime on the first cache hit and swap once so
            # every remaining artifact (and every preload worker thread) executes Vault's native code immediately.
            split_idx = 0
            _rt.set_thread_self_accel(True, enqueue=False)
            _rt.set_thread_disabled(False)
            try:
                for i, (code, dicts, kset, qset) in enumerate(pair_stores):
                    split_idx = i + 1
                    if not kset or (qset is not None and code.co_qualname not in qset):
                        prime_missing += 1
                        continue
                    digest = code_digest(code)
                    key = digest.hex()
                    if key not in kset:
                        prime_missing += 1
                        continue
                    if engine.try_load_code(code, dicts, runtime=runtime, is_preload=True, digest=digest, key=key):
                        prime_loaded += 1
                        prime_compiler += compiler_hit(dicts[0])
                        break
                    prime_skipped += 1
            finally:
                _rt.set_thread_disabled(True)
                _rt.set_thread_self_accel(False)
            if prime_loaded > 0 and _rt.pending_swaps() > 0:
                runtime.flush_swaps()
            pair_stores = pair_stores[split_idx:]

        def load_chunk(
                chunk: list[
                    tuple[
                        types.CodeType,
                        tuple[dict[str, ta.Any], dict[str, ta.Any]],
                        set[str] | None,
                        set[str] | None,
                    ]
                ],
                *,
                accel: bool,
                commit_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
        ) -> tuple[int, int, int, int]:
            if accel:
                _rt.set_thread_self_accel(True, enqueue=False)
                _rt.set_thread_disabled(False)

            try:
                loc_loaded = loc_skipped = loc_missing = loc_compiler = 0
                for code, dicts, kset, qset in chunk:
                    if not kset or (qset is not None and code.co_qualname not in qset):
                        loc_missing += 1
                        continue
                    digest = code_digest(code)
                    key = digest.hex()
                    if key not in kset:
                        loc_missing += 1
                        continue

                    if engine.try_load_code(
                            code,
                            dicts,
                            runtime=runtime,
                            is_preload=True,
                            digest=digest,
                            key=key,
                            commit_clean=commit_clean,
                    ):
                        loc_loaded += 1
                        loc_compiler += compiler_hit(dicts[0])
                    else:
                        loc_skipped += 1

                return loc_loaded, loc_skipped, loc_missing, loc_compiler
            finally:
                if accel:
                    _rt.set_thread_disabled(True)
                    _rt.set_thread_self_accel(False)

        n_workers = max(1, min(workers, 8))
        if not pair_stores:
            loaded = skipped = missing = compiler = 0
        else:
            # Always isolate artifact decompression, unmarshaling, and validation onto ephemeral scratch `_thread`
            # workers that clone only surviving metadata onto `paal-clean` (or the calling main thread when
            # `compile_workers <= 1`) and call `exit_scratch_thread()` before exit, so peak unmarshal mimalloc GC
            # segments are returned to the OS rather than pinned across preload worker heaps forever.
            import _thread  # noqa: PLC0415

            n_spawn = 1 if (n_workers <= 1 or len(pair_stores) < 64) else n_workers
            step = (len(pair_stores) + n_spawn - 1) // n_spawn
            chunks = [pair_stores[i:i + step] for i in range(0, len(pair_stores), step)]
            results: list[tuple[int, int, int, int] | None] = [None] * len(chunks)
            errors: list[BaseException] = []
            clean_runner = runtime.clean_runner
            if clean_runner is not None:
                dones = [_thread.allocate_lock() for _ in chunks]
                for lk in dones:
                    lk.acquire()

                def _worker_entry(
                        idx: int,
                        ch: list[
                            tuple[
                                types.CodeType,
                                tuple[dict[str, ta.Any], dict[str, ta.Any]],
                                set[str] | None,
                                set[str] | None,
                            ]
                        ],
                        done_lk: ta.Any,
                ) -> None:
                    _rt.set_thread_disabled(True)
                    enter_scratch_thread()
                    try:
                        results[idx] = load_chunk(ch, accel=use_self_accel, commit_clean=clean_runner.run)
                    except BaseException as exc:  # noqa: BLE001
                        errors.append(exc)
                    finally:
                        ch = []  # noqa: F841
                        exit_scratch_thread()
                        done_lk.release()

                _rt.disable_code(_worker_entry.__code__)
                for i, ch in enumerate(chunks):
                    _thread.start_new_thread(_worker_entry, (i, ch, dones[i]))
                for lk in dones:
                    lk.acquire()
                    lk.release()
            else:
                # No dedicated `paal-clean` thread (`compile_workers <= 1`): service clean-heap metadata clones on
                # the calling main thread while ephemeral scratch workers decompress/unmarshal/materialize.
                req_mu = _thread.allocate_lock()
                wake = _thread.allocate_lock()
                wake.acquire()
                pending: list[tuple[ta.Callable[[], ta.Any], list[ta.Any], ta.Any]] = []
                remaining = len(chunks)

                def _main_commit(fn: ta.Callable[[], ta.Any]) -> ta.Any:
                    reply_lk = _thread.allocate_lock()
                    reply_lk.acquire()
                    box: list[ta.Any] = [None, None]
                    req_mu.acquire()
                    pending.append((fn, box, reply_lk))
                    if wake.locked():
                        wake.release()
                    req_mu.release()
                    reply_lk.acquire()
                    reply_lk.release()
                    res_val, err_val = box[0], box[1]
                    box[0] = None
                    box[1] = None
                    if err_val is not None:
                        raise err_val
                    return res_val

                def _worker_entry_local(
                        idx: int,
                        ch: list[
                            tuple[
                                types.CodeType,
                                tuple[dict[str, ta.Any], dict[str, ta.Any]],
                                set[str] | None,
                                set[str] | None,
                            ]
                        ],
                ) -> None:
                    nonlocal remaining
                    _rt.set_thread_disabled(True)
                    enter_scratch_thread()
                    try:
                        results[idx] = load_chunk(ch, accel=use_self_accel, commit_clean=_main_commit)
                    except BaseException as exc:  # noqa: BLE001
                        errors.append(exc)
                    finally:
                        ch = []  # noqa: F841
                        exit_scratch_thread()
                        req_mu.acquire()
                        remaining -= 1
                        if wake.locked():
                            wake.release()
                        req_mu.release()

                _rt.disable_code(_main_commit.__code__)
                _rt.disable_code(_worker_entry_local.__code__)
                for i, ch in enumerate(chunks):
                    _thread.start_new_thread(_worker_entry_local, (i, ch))

                while True:
                    req_mu.acquire()
                    batch = pending[:]
                    pending.clear()
                    done_all = remaining == 0 and not batch
                    req_mu.release()
                    for cfn, cbox, rlk in batch:
                        try:
                            cbox[0] = cfn()
                        except BaseException as exc:  # noqa: BLE001
                            cbox[1] = exc
                        finally:
                            rlk.release()
                    if done_all:
                        break
                    if not batch:
                        wake.acquire()

            if errors:
                raise errors[0]
            loaded = sum(r[0] for r in results if r is not None)
            skipped = sum(r[1] for r in results if r is not None)
            missing = sum(r[2] for r in results if r is not None)
            compiler = sum(r[3] for r in results if r is not None)

        if use_self_accel and runtime.hookless_session.is_active() and _rt.pending_swaps() > 0:
            runtime.flush_swaps()

        return {
            'total_codes': len(pairs),
            'loaded': boot_overlap + prime_loaded + loaded,
            'skipped': prime_skipped + skipped,
            'missing': prime_missing + missing,
            'stubs_from_cache': int(stubs_from_cache),
            'vault_bootstrapped': vault_bootstrapped,
            'compiler_loaded': prime_compiler + compiler,
        }
    finally:
        if not prev_disabled:
            _rt.set_thread_disabled(False)
