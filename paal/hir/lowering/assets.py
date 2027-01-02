"""
Layer-2 lowering capability: `RuntimeAssets` interface and `StandardRuntimeAssets` implementation.

Owns helper symbol lookup, pinned/deferred constants, per-compile `SiteWords` & subtype version tables, cached
`state_unboxed_sig` snapshots, and the `DeoptTableBuilder`. Invokes `LowerHooks` on site-word and subtype-table
allocation so vault relocation composes cleanly without subclassing `Lowerer`.
"""
import abc
import struct
import sys
import typing as ta

from ... import _rt
from ...mir.nodes import ColdCall
from ...mir.nodes import ColdExit
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import dataclasses as dc
from ...utils.abstract import Abstract
from ..ir.graphs import is_portably_immortal
from ..ir.ops import GuardVersionSet
from ..lifting.subtypes import populate_version_table
from .deoptvm import DEOPT_TABLE_PLACEHOLDER
from .deoptvm import DeoptTableBuilder
from .inputs import DEFAULT_LOWER_FEEDBACK
from .inputs import NO_LOWER_HOOKS
from .inputs import LowerFeedback
from .inputs import LowerHooks
from .mirstate import MirEmitter
from .sitewords import SiteWords


##


# sys._is_immortal (3.15): is the object immortal now - and so for good.
_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)


class RuntimeAssets(Abstract):
    """Runtime symbols, pinned/deferred constants, site caches, subtype tables, and deopt table ownership."""

    @abc.abstractmethod
    def helper(self, name: str) -> Temp:
        """The address of a runtime helper or an interpreter function, to call."""

        raise NotImplementedError

    @abc.abstractmethod
    def has_helper(self, name: str) -> bool:
        """Whether this compile was given a helper of that name directly."""

        raise NotImplementedError

    @abc.abstractmethod
    def can_resolve_helper(self, name: str) -> bool:
        """Whether `name` is available directly or via `SymbolTable` / `__missing__`."""

        raise NotImplementedError

    @abc.abstractmethod
    def fn(self, addr: int) -> Temp:
        """A C function known by its address, to call."""

        raise NotImplementedError

    @abc.abstractmethod
    def address(self, name: str) -> int:
        """Where a table or helper of the runtime's or interpreter's is, by its name."""

        raise NotImplementedError

    @abc.abstractmethod
    def const(self, obj: object) -> MirValue:
        """A stack reference to an object the code keeps alive, or one that lives as long as the interpreter."""

        raise NotImplementedError

    @abc.abstractmethod
    def site_words(self, count: int = 1, initial: int = 0) -> int:
        """Allocate `count` compile-owned 64-bit site words initialized to `initial`."""

        raise NotImplementedError

    @abc.abstractmethod
    def int_table(self, values: tuple[int, ...]) -> int:
        """Allocate or reuse a compile-owned read-only `int64_t[]` table populated from `values`."""

        raise NotImplementedError

    def float_table(self, values: tuple[float, ...]) -> int:
        """Allocate or reuse a compile-owned read-only `double[]` table populated from `values`."""

        return self.int_table(tuple(struct.unpack('<q', struct.pack('<d', x))[0] for x in values))

    @abc.abstractmethod
    def subtype_table(self, op: GuardVersionSet) -> int:
        """Allocate or reuse the direct-mapped `uint32_t` `tp_version_tag` table for `op`."""

        raise NotImplementedError

    @abc.abstractmethod
    def state_unboxed_sig(self, state_addr: int) -> int:
        """Cached `_rt.state_unboxed_sig(state_addr)` snapshot for this compile."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def words(self) -> SiteWords:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def subtype_tables(self) -> dict[tuple[ta.Any, ...], int]:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def deferred_tuples(self) -> list[tuple[_rt.RawWords, tuple[ta.Any, ...]]]:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def use_deopt_vm(self) -> bool:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def deopt_table(self) -> DeoptTableBuilder:
        raise NotImplementedError


class StandardRuntimeAssets(RuntimeAssets):
    """Concrete Layer-2 `RuntimeAssets` implementation depending strictly downward on `MirEmitter`."""

    def __init__(
            self,
            mir: MirEmitter,
            helpers: dict[str, int],
            feedback: LowerFeedback = DEFAULT_LOWER_FEEDBACK,
            *,
            hooks: LowerHooks = NO_LOWER_HOOKS,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._helpers = helpers
        self._unboxed_sig_cache = feedback.unboxed_sig_cache
        self._hooks = hooks
        self._words = SiteWords()
        self._subtype_tables: dict[tuple[ta.Any, ...], int] = {}
        self._int_tables: dict[int, int] = {}
        self._float_tables: dict[int, int] = {}
        self._synth_tuples: frozenset[int] = frozenset(mir.graph.synth_tuples)
        self._deferred_tuples: list[tuple[_rt.RawWords, tuple[ta.Any, ...]]] = []
        self._deferred_tuple_cells: dict[int, int] = {}
        self._deopt_table = DeoptTableBuilder()
        self._use_deopt_vm = self._can_resolve_in(helpers, 'hir_deopt_vm')

    @staticmethod
    def _can_resolve_in(helpers: dict[str, int], name: str) -> bool:
        if name in helpers:
            return True

        if type(helpers) is dict:
            return False

        try:
            _ = helpers[name]
            return True
        except (KeyError, AttributeError):
            return False

    @property
    def words(self) -> SiteWords:
        return self._words

    @property
    def subtype_tables(self) -> dict[tuple[ta.Any, ...], int]:
        return self._subtype_tables

    @property
    def deferred_tuples(self) -> list[tuple[_rt.RawWords, tuple[ta.Any, ...]]]:
        return self._deferred_tuples

    @property
    def use_deopt_vm(self) -> bool:
        return self._use_deopt_vm

    @property
    def deopt_table(self) -> DeoptTableBuilder:
        return self._deopt_table

    def helper(self, name: str) -> Temp:
        return self._mir.b.copy(self._helpers[name])

    def has_helper(self, name: str) -> bool:
        return name in self._helpers

    def can_resolve_helper(self, name: str) -> bool:
        return self._can_resolve_in(self._helpers, name)

    def fn(self, addr: int) -> Temp:
        return self._mir.b.copy(addr)

    def address(self, name: str) -> int:
        return self._helpers[name]

    def _deferred_tuple_cell(self, tup: tuple[ta.Any, ...]) -> int:
        key = id(tup)
        addr = self._deferred_tuple_cells.get(key)
        if addr is None:
            cell = _rt.RawWords(1)
            addr = cell.addr
            self._deferred_tuple_cells[key] = addr
            self._deferred_tuples.append((cell, tup))
        return addr

    def const(self, obj: ta.Any) -> MirValue:
        mir = self._mir
        if self._synth_tuples and id(obj) in self._synth_tuples and not mir.relocating:
            cell_addr = self._deferred_tuple_cell(obj)
            return mir.b.sr_borrow(mir.b.load(mir.b.copy(cell_addr), ty=Ty.L))

        imm = is_portably_immortal(obj) if mir.relocating else _is_immortal(obj)
        return mir.b.sr_pinned(id(obj), immortal=imm)

    def site_words(self, count: int = 1, initial: int = 0) -> int:
        addr = self._words.words(count, initial)
        self._hooks.on_site_words(addr, count, initial)
        return addr

    def int_table(self, values: tuple[int, ...]) -> int:
        key = id(values)
        addr = self._int_tables.get(key)
        if addr is None:
            addr = self._words.words_from(values)
            self._int_tables[key] = addr
            self._hooks.on_int_table(addr, values)
        return addr

    def float_table(self, values: tuple[float, ...]) -> int:
        key = id(values)
        addr = self._float_tables.get(key)
        if addr is None:
            bits = tuple(struct.unpack('<q', struct.pack('<d', x))[0] for x in values)
            addr = self._words.words_from(bits)
            self._float_tables[key] = addr
            self._hooks.on_int_table(addr, bits)
        return addr

    def subtype_table(self, op: GuardVersionSet) -> int:
        key = (
            id(op.base),
            op.attr,
            op.kind,
            op.offset,
            op.member_kind,
            id(op.method_func),
            op.mask,
            op.extra_checks,
        )
        addr = self._subtype_tables.get(key)
        if addr is None:
            addr = self._words.words((op.mask + 1) // 2, 0)
            populate_version_table(addr, op.versions, op.mask)
            self._subtype_tables[key] = addr
            self._hooks.on_subtype_table(op, addr)
        return addr

    def state_unboxed_sig(self, state_addr: int) -> int:
        cache = self._unboxed_sig_cache
        if cache is not None:
            cached = cache.get(state_addr)
            if cached is not None:
                return cached

            res = _rt.state_unboxed_sig(state_addr)
            cache[state_addr] = res
            return res

        return _rt.state_unboxed_sig(state_addr)

    def finalize_deopt_table(self) -> None:
        if not self._deopt_table.has_sites or self._mir.relocating:
            return

        rw = self._deopt_table.allocate_raw_words()
        tbl_addr = rw.addr
        for blk in self._mir.b.fn.blocks:
            for idx_i, inst in enumerate(blk.insts):
                if isinstance(inst, ColdCall) and inst.ctx == DEOPT_TABLE_PLACEHOLDER:
                    blk.insts[idx_i] = dc.replace(inst, ctx=tbl_addr)
            if isinstance(blk.term, ColdExit) and blk.term.ctx == DEOPT_TABLE_PLACEHOLDER:
                blk.term = dc.replace(blk.term, ctx=tbl_addr)
