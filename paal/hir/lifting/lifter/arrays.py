"""Array element type (`int` vs `float`) inference from bytecode consumers and stores."""
import typing as ta

from ....bytecode.decoding import Block as DecodedBlock
from ....bytecode.decoding import DecodedInstr
from ...ir.ops import Dup
from ...ir.ops import LoadLocal
from ...ir.values import Value
from ...profiling.kinds.callees import Callees
from ..builtins import SUBSCR
from .constants import _ARITH
from .constants import _BITWISE_OPARGS


if ta.TYPE_CHECKING:
    from .core import Lifter


##


class ArrayTypeInferrer:
    """Infers whether `array.array[i]` produces `int` or `float` from profiles and bytecode uses."""

    def __init__(self, lifter: Lifter) -> None:
        super().__init__()
        self._lf = lifter

    def array_elem_kind(self, instr: DecodedInstr, container: Value | None = None) -> type | None:
        """
        Infer whether `array.array[i]` at `instr` produces `int` or `float` (or `None` when indeterminate).
        Prefer the exact runtime typecode observed by `OperandTypes` (`ARRAY_INT` / `ARRAY_DBL`), falling back to
        consumer/store inference only when the profile recorded mixed or unspecialized array typecodes.
        """

        lf = self._lf
        prof_elem = lf._profile.operand_array_elem(instr.offset)  # noqa: SLF001
        if prof_elem in (int, float):
            return prof_elem

        site = lf._site(instr)  # noqa: SLF001
        if site is None:
            return None
        block, idx = site
        k = self._array_consumer_kind(block, idx, 0)
        if k in (int, float):
            return k

        c = container
        while isinstance(c, Dup):
            c = c.args[0]
        if isinstance(c, LoadLocal):
            sk = self._array_slot_store_kind(c.index)
            if sk is not None:
                return sk

        if k is object:
            return None

        return None

    def _consumer_kind_at(
            self,
            nxt: DecodedInstr,
            pos: int,
            visited: set[int] | None,
    ) -> type | None:
        lf = self._lf
        name = nxt.opinfo.name
        if name == 'BINARY_OP':
            if nxt.oparg == SUBSCR and pos == 1:
                return int
            if nxt.oparg in _BITWISE_OPARGS:
                return int
            if _ARITH.get(nxt.oparg) == 'div':
                return float
            prof = lf._profile.operand_types(nxt.offset)  # noqa: SLF001
            if prof is not None and len(prof) == 2:
                if float in prof:
                    return float
                if prof[pos] is int:
                    return int
            return None

        if name == 'UNARY_INVERT':
            return int

        if name == 'LOAD_ATTR':
            if lf._code.co_names[nxt.oparg >> 1] in ('bit_count', 'bit_length'):  # noqa: SLF001
                return int
            return None

        if name == 'STORE_SUBSCR':
            if pos == 2:
                return int
            if pos == 0:
                prof = lf._profile.operand_types(nxt.offset)  # noqa: SLF001
                nums = lf._profile.operand_numbers(nxt.offset)  # noqa: SLF001
                if (
                        prof is not None and
                        len(prof) >= 1 and
                        prof[0] is int and
                        not (nums and nums[0])
                ):
                    return int
            return None

        if name == 'COMPARE_OP':
            prof = lf._profile.operand_types(nxt.offset)  # noqa: SLF001
            if prof is not None and len(prof) == 2:
                if float in prof:
                    return float
                if prof[pos] is int:
                    return int
            return None

        if name == 'CALL':
            cal = lf._profile.read(Callees, nxt.offset)  # noqa: SLF001
            if cal is not None and cal.kind == 'class' and cal.cls is range:
                return int
            return None

        if name == 'STORE_FAST':
            return self._local_array_kind(nxt.oparg, visited)

        if name == 'STORE_FAST_LOAD_FAST':
            return self._local_array_kind(nxt.oparg >> 4, visited)

        if name == 'STORE_FAST_STORE_FAST':
            return self._local_array_kind((nxt.oparg >> 4) if pos == 1 else (nxt.oparg & 15), visited)

        if name == 'LIST_APPEND':
            return object

        return None

    def _array_consumer_kind(
            self,
            block: DecodedBlock,
            start_idx: int,
            init_depth: int = 0,
            visited: set[int] | None = None,
    ) -> type | None:
        """
        Infer `int` vs `float` (or `None` if indeterminate) for the value pushed at `start_idx` (with `init_depth`
        items above it) by scanning forward in `block` to its direct stack consumer.
        """

        depth = init_depth
        for nxt in block.instrs[start_idx + 1:]:
            oi = nxt.opinfo
            pops = oi.pops(nxt.oparg)
            if depth < pops:
                return self._consumer_kind_at(nxt, pops - 1 - depth, visited)
            depth = depth - pops + oi.pushes(nxt.oparg)

        return None

    def _local_array_kind(self, slot: int, visited: set[int] | None = None) -> type | None:
        """Scan `self._decoded` for typed consumers of local `slot` to distinguish `int` vs `float` array loads."""

        if visited is None:
            visited = set()
        if slot in visited:
            return None
        visited.add(slot)
        saw_int = False
        for blk in self._lf._decoded.blocks:  # noqa: SLF001
            for j, bi in enumerate(blk.instrs):
                bname = bi.opinfo.name
                if bname in ('LOAD_FAST', 'LOAD_FAST_BORROW'):
                    if bi.oparg == slot:
                        k = self._array_consumer_kind(blk, j, 0, visited)
                        if k is float:
                            return float
                        if k is int:
                            saw_int = True

                elif bname in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
                    hi, lo = bi.oparg >> 4, bi.oparg & 15
                    if hi == slot:
                        k = self._array_consumer_kind(blk, j, 1, visited)
                        if k is float:
                            return float
                        if k is int:
                            saw_int = True

                    if lo == slot:
                        k = self._array_consumer_kind(blk, j, 0, visited)
                        if k is float:
                            return float
                        if k is int:
                            saw_int = True

        return int if saw_int else None

    def _array_slot_store_kind(self, slot: int) -> type | None:
        """Check `STORE_SUBSCR` / `BINARY_OP []` sites on local `slot` for profiled `int` vs `float` element types."""

        lf = self._lf
        saw_int = False
        for blk in lf._decoded.blocks:  # noqa: SLF001
            instrs = blk.instrs
            for j, bi in enumerate(instrs):
                if bi.opinfo.name != 'STORE_SUBSCR' or j < 1:
                    continue
                # `val, arr, idx -> STORE_SUBSCR`: check if `arr` was loaded from `slot`.
                hit_slot = (
                    (
                        j >= 2 and
                        instrs[j - 2].opinfo.name in ('LOAD_FAST', 'LOAD_FAST_BORROW') and
                        instrs[j - 2].oparg == slot
                    ) or
                    (
                        instrs[j - 1].opinfo.name in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW') and
                        (instrs[j - 1].oparg >> 4) == slot
                    )
                )
                if not hit_slot:
                    continue
                prof = lf._profile.operand_types(bi.offset)  # noqa: SLF001
                nums = lf._profile.operand_numbers(bi.offset)  # noqa: SLF001
                if prof is not None and len(prof) >= 1:
                    if prof[0] is float or (nums and nums[0]):
                        return float
                    if prof[0] is int:
                        saw_int = True

        return int if saw_int else None
