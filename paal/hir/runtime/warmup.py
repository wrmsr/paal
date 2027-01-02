"""
One-shot HIR compiler module import and clean-heap warmup (`ensure_compiling_imported`, `warm_compiler`).

Kept free of eager heavy compiler imports at module top level so `HirEngine` / warm Vault boots can import
`ensure_compiling_imported` without loading `hir.runtime.compiling`, `hir.ir`, `mir`, `qbe`, or `asm`.
"""
import struct
import threading
import typing as ta

from ... import _rt
from ...clean import clone_clean
from ...symbols import SymbolTable
from ...targets import get_native_target
from ...utils import dataclasses as dc
from ...workers.base import check_compile_cancelled


##


class _CompilerWarmer:
    """Thread-safe one-shot coordinator for clean-heap HIR compiler imports, matcher tables, layouts, and stubs."""

    def __init__(self) -> None:
        super().__init__()

        self._import_lock = threading.Lock()
        self._imported = threading.Event()

        self._warm_lock = threading.Lock()
        self._warmed_base = False
        self._warmed_backend = False
        self._warmed_layout = False
        self._warmed_stubs = False

    def ensure_compiling_imported(
            self,
            run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
    ) -> None:
        """
        Import HIR compiler modules on the clean coordinator thread (`run_clean`) once before any `jit-worker` or
        `jit-scratch` thread touches them, preventing module/type/global allocations from landing in scratch segments.
        """

        if self._imported.is_set():
            return
        with self._import_lock:
            if self._imported.is_set():
                return

            def _do_import() -> None:
                from ..lifting import tracking as _tracking  # noqa: F401, PLC0415
                from ..profiling import hints as _hints  # noqa: F401, PLC0415
                from ..profiling import profile as _profile  # noqa: F401, PLC0415
                from ..profiling import reading as _reading  # noqa: F401, PLC0415
                from ..profiling import recording as _recording  # noqa: F401, PLC0415
                from . import compiling as _compiling  # noqa: F401, PLC0415

            if run_clean is not None:
                run_clean(_do_import)
            else:
                _do_import()
            self._imported.set()

    def warm_compiler(
            self,
            *,
            direct_entries: bool = False,
            run_scratch: ta.Callable[..., ta.Any] | None = None,
            run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
            check_stop: ta.Callable[[], bool] | None = None,
            include_backend: bool = True,
    ) -> None:
        """
        Eagerly load one-shot compiler modules and global tables (`qbe`, `asm`, `llpy`, `entries`) on the clean
        `paal-jit` coordinator thread (or shared `paal-clean` committer thread) before dispatching scratch compiles so
        those permanent objects never land in scratch or per-worker dispatcher segments. When `run_scratch` is
        provided, the 6 direct-entry stubs are compiled on the ephemeral scratch thread and only the tiny `Stubs`
        namedtuple is committed onto the clean heap, keeping the clean coordinator's mimalloc heap dense.
        """

        installed = _rt.is_installed()
        if (
            self._warmed_base and
            (not include_backend or self._warmed_backend) and
            (not installed or (self._warmed_layout and (not direct_entries or self._warmed_stubs)))
        ):
            return

        with self._warm_lock:
            if (
                not self._warmed_base or
                (include_backend and not self._warmed_backend) or
                (installed and not self._warmed_layout)
            ):
                def _warm_imports_and_layouts() -> None:
                    if not self._warmed_base:
                        import codecs  # noqa: PLC0415
                        import tokenize as _tokenize  # noqa: F401, PLC0415
                        import traceback as _traceback  # noqa: F401, PLC0415

                        from ...cpy.layout import array_layout as _array_layout  # noqa: PLC0415
                        from ...cpy.layout import bytearray_layout as _bytearray_layout  # noqa: PLC0415
                        from ...cpy.layout import lru_cache_layout as _lru_cache_layout  # noqa: PLC0415
                        from ...cpy.layout import object_layout as _object_layout  # noqa: PLC0415
                        from ...llpy.stubs import ensure_loaded as _ensure_ll_loaded  # noqa: PLC0415
                        from ...mir.asan import asan_addrs as _asan_addrs  # noqa: PLC0415
                        from ...mir.backend import _ensure_backend_loaded  # noqa: PLC0415
                        from ...mir.tsan import tsan_addrs as _tsan_addrs  # noqa: PLC0415
                        from ...symbols import _get_resolve_preserve  # noqa: PLC0415
                        from ...symbols import _get_resolve_stub  # noqa: PLC0415
                        from ..ir.verifyrules import default_verify_op_matcher as _default_verify_op_matcher  # noqa: E501, PLC0415
                        from ..lifting.calls import _ensure_abc_setup  # noqa: PLC0415
                        from ..lifting.calls import default_builtin_method_matcher as _default_builtin_method_matcher  # noqa: E501, PLC0415
                        from ..lifting.calls import default_builtin_plain_matcher as _default_builtin_plain_matcher  # noqa: E501, PLC0415
                        from ..lifting.lifter import default_control_matcher as _control_matcher  # noqa: PLC0415
                        from ..lifting.lifter import default_instr_matcher as _default_instr_matcher  # noqa: PLC0415
                        from ..lowering import deoptemit as _deoptemit  # noqa: F401, PLC0415
                        from ..lowering import deoptvm as _deoptvm  # noqa: F401, PLC0415
                        from ..lowering.builtinlower import (
                            default_framed_builtin_matcher as _default_framed_builtin_matcher,  # noqa: E501, PLC0415
                        )
                        from ..lowering.builtinlower import (
                            default_frameless_builtin_matcher as _default_frameless_builtin_matcher,  # noqa: E501, PLC0415
                        )
                        from ..lowering.callframeless import ensure_partial_setup as _partial_setup  # noqa: PLC0415
                        from ..lowering.corerules import default_lower_table as _default_lower_table  # noqa: PLC0415
                        from ..lowering.framelessrules import (
                            default_frameless_allow_matcher as _default_frameless_allow_matcher,  # noqa: E501, PLC0415
                        )
                        from ..lowering.termrules import default_term_matcher as _default_term_matcher  # noqa: PLC0415
                        from ..lowering.termrules import default_viter_lower_matcher as _default_viter_lower_matcher  # noqa: E501, PLC0415
                        from ..passes.escape.fusions import default_container_fusions as _default_container_fusions  # noqa: E501, PLC0415
                        from ..passes.escape.fusions import (
                            default_tuple_splice_fusions as _default_tuple_splice_fusions,  # noqa: E501, PLC0415
                        )
                        from ..passes.escape.pea.foldoprules import default_fold_op_matcher as _default_fold_op_matcher  # noqa: E501, PLC0415
                        from ..passes.escape.pea.steprules import default_pea_step_matcher as _default_pea_step_matcher  # noqa: E501, PLC0415
                        from ..passes.foldrules import default_fold_fusions as _default_fold_fusions  # noqa: PLC0415
                        from ..passes.foldrules import default_fold_matcher as _default_fold_matcher  # noqa: PLC0415
                        from ..passes.guardrules import default_imm_guard_matcher as _default_imm_guard_matcher  # noqa: E501, PLC0415
                        from ..passes.hoisting import default_entry_fact_matcher as _default_entry_fact_matcher  # noqa: E501, PLC0415
                        from ..passes.hoisting import default_hoist_op_matcher as _default_hoist_op_matcher  # noqa: E501, PLC0415
                        from ..passes.loadrules import default_mut_effect_matcher as _default_mut_effect_matcher  # noqa: E501, PLC0415
                        from ..passes.loadrules import default_mut_read_matcher as _default_mut_read_matcher  # noqa: E501, PLC0415
                        from ..passes.rangerules import default_range_matcher as _default_range_matcher  # noqa: PLC0415
                        from ..passes.refcounts import default_quiet_effect_matcher as _default_quiet_effect_matcher  # noqa: E501, PLC0415
                        from .compiling import Inputs  # noqa: PLC0415

                        arch = get_native_target().arch
                        if include_backend and not self._warmed_backend:
                            from ...llpy.preserve import warm_preserve as _warm_preserve  # noqa: PLC0415

                            if arch in ('amd64', 'arm64'):
                                _ensure_backend_loaded(arch)
                            _warm_preserve(arch)
                            self._warmed_backend = True
                        dc.replace(Inputs())
                        _object_layout()
                        _array_layout()
                        _bytearray_layout()
                        _lru_cache_layout()
                        _get_resolve_preserve()
                        _get_resolve_stub()
                        _asan_addrs()
                        _tsan_addrs()
                        _default_verify_op_matcher()
                        _ensure_abc_setup()
                        _default_builtin_method_matcher()
                        _default_builtin_plain_matcher()
                        _default_instr_matcher()
                        _control_matcher()
                        _partial_setup()
                        _ensure_ll_loaded()
                        _default_lower_table()
                        _default_framed_builtin_matcher()
                        _default_frameless_builtin_matcher()
                        _default_frameless_allow_matcher()
                        _default_term_matcher()
                        _default_viter_lower_matcher()
                        _default_fold_matcher()
                        _default_fold_fusions()
                        _default_imm_guard_matcher()
                        _default_entry_fact_matcher()
                        _default_hoist_op_matcher()
                        _default_mut_read_matcher()
                        _default_mut_effect_matcher()
                        _default_quiet_effect_matcher()
                        _default_range_matcher()
                        _default_container_fusions()
                        _default_tuple_splice_fusions()
                        _default_fold_op_matcher()
                        _default_pea_step_matcher()
                        codecs.lookup('ascii')
                        codecs.lookup('utf-8')
                        for _fmt in ('<I', '<II', '<d', '<q', '<Q', '<BBI'):
                            struct.calcsize(_fmt)
                        self._warmed_base = True
                    if include_backend and not self._warmed_backend:
                        from ...llpy.preserve import warm_preserve as _warm_preserve  # noqa: PLC0415
                        from ...mir.backend import _ensure_backend_loaded as _ensure_be  # noqa: PLC0415

                        arch = get_native_target().arch
                        if arch in ('amd64', 'arm64'):
                            _ensure_be(arch)
                        _warm_preserve(arch)
                        self._warmed_backend = True
                    if installed and not self._warmed_layout:
                        from ..lowering.entrymeta import layout as _entry_layout  # noqa: PLC0415

                        _entry_layout()
                        self._warmed_layout = True

                if run_clean is not None:
                    run_clean(_warm_imports_and_layouts)
                else:
                    _warm_imports_and_layouts()

            check_compile_cancelled()
            if check_stop is not None and check_stop():
                return

            if installed and direct_entries and not self._warmed_stubs:
                from ..lowering import entries as _entries  # noqa: PLC0415

                tgt = get_native_target()
                if not _entries._STUBS:  # noqa: SLF001
                    lay = _entries.layout()
                    if run_scratch is not None and lay.code_extra_index < (1 << 63):
                        def _build() -> _entries.Stubs:
                            return _entries.build_stubs_uninstalled(SymbolTable(_rt.get_helper_addrs()), tgt)

                        def _commit(built: _entries.Stubs) -> _entries.Stubs:
                            # Acquire `_STUBS_LOCK` inside the clean-thread commit (never across `run_scratch`/
                            # `run_clean`) so `try_load_cached_entry_stubs` on the clean thread cannot deadlock.
                            with _entries._STUBS_LOCK:  # noqa: SLF001
                                if _entries._STUBS:  # noqa: SLF001
                                    return _entries._STUBS[0]  # noqa: SLF001
                                clean_built = clone_clean(built)
                                _entries._STUBS.append(clean_built)  # noqa: SLF001
                                return clean_built

                        run_scratch(_build, _commit)
                    else:
                        with _entries._STUBS_LOCK:  # noqa: SLF001
                            if not _entries._STUBS:  # noqa: SLF001
                                built = _entries.build_stubs_uninstalled(SymbolTable(_rt.get_helper_addrs()), tgt)
                                if lay.code_extra_index < (1 << 63):
                                    _entries._STUBS.append(built)  # noqa: SLF001
                self._warmed_stubs = True


_COMPILER_WARMER = _CompilerWarmer()


def ensure_compiling_imported(
        run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
) -> None:
    _COMPILER_WARMER.ensure_compiling_imported(run_clean=run_clean)


def warm_compiler(
        *,
        direct_entries: bool = False,
        run_scratch: ta.Callable[..., ta.Any] | None = None,
        run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
        check_stop: ta.Callable[[], bool] | None = None,
        include_backend: bool = True,
) -> None:
    _COMPILER_WARMER.warm_compiler(
        direct_entries=direct_entries,
        run_scratch=run_scratch,
        run_clean=run_clean,
        check_stop=check_stop,
        include_backend=include_backend,
    )
