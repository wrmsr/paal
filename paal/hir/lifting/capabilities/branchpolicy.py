"""
Layer-4 lifting capability: `LandingBranchPolicy` interface and `StandardLandingBranchPolicy` implementation.

Handles exception landing discovery/elision (`find_landings`, `landing`), exception-handler classification
(`is_reraise_only_handler`, `is_cold_exc_handler`), cold-branch pruning (`cold_branch_way`), and `FOR_ITER`
iterator-kind inference (`loop_kind`).
"""
import abc
import types
import typing as ta

from .... import _rt
from ....bytecode.codeattrs import code_bytes
from ....bytecode.decoding import Block as DecodedBlock
from ....bytecode.decoding import DecodedInstr
from ....bytecode.decoding import UnsupportedError
from ....bytecode.decoding import decode
from ....sites.handlers import handler_stop_value_info
from ....sites.handlers import handler_unseen_info
from ....utils import check
from ....utils.abstract import Abstract
from ...ir.ops import Call
from ...ir.ops import CallBuiltin
from ...ir.ops import CallC
from ...ir.ops import CallKnown
from ...ir.ops import GuardGlobal
from ...ir.ops import Landing
from ...ir.reps import Rep
from ...ir.states import FrameState
from ...ir.values import Value
from ...profiling.kinds.branches import Branches
from ...profiling.kinds.operand_types import OperandTypes
from ...profiling.kinds.receivers import Receivers
from ..tracking import UNBOUND
from ..tracking import type_get
from .cfgstate import CfgState
from .constants import _COLD_BRANCH_MIN
from .constants import _COLD_CONST_RET_PRE
from .constants import _COLD_HARMFUL_OPS
from .constants import _COMMON_CONSTANTS
from .constants import _INTERPRETED
from .constants import _LOOP_KINDS
from .effects import FrameEffects
from .framemodel import FrameStateModel
from .graphemit import GraphEmitter
from .policy import CompilePolicy
from .scopes import LiftScopeStack


##


_ELIDABLE_EXCS: tuple[tuple[str, type[BaseException]], ...] = (
    ('AttributeError', AttributeError),
    ('KeyError', KeyError),
    ('IndexError', IndexError),
    ('StopIteration', StopIteration),
)
_ELIDABLE_EXC_MAP: ta.Mapping[str, type[BaseException]] = frozendict(_ELIDABLE_EXCS)


class LandingBranchPolicy(Abstract):
    """Exception-landing discovery/elision, handler classification, cold-branch pruning, and loop-kind inference."""

    @abc.abstractmethod
    def find_landings(self, order: ta.Sequence[DecodedBlock]) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def landing(self, instr: DecodedInstr, state: FrameState, exc_name: str = 'AttributeError') -> Landing | None:
        raise NotImplementedError

    @abc.abstractmethod
    def is_reraise_only_handler(self, instr: DecodedInstr) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def is_cold_exc_handler(self, instr: DecodedInstr) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def cold_branch_way(
            self,
            last: DecodedInstr,
            when_set: str,
            when_clear: str,
            by_label: ta.Mapping[str, DecodedBlock],
            *,
            in_inline: bool,
    ) -> int | None:
        raise NotImplementedError

    @abc.abstractmethod
    def loop_kind(self, for_iter: DecodedInstr) -> str | None:
        raise NotImplementedError


class StandardLandingBranchPolicy(LandingBranchPolicy):
    """Concrete Layer-4 `LandingBranchPolicy` depending strictly downward on Layers 0-3 capabilities."""

    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            frames: FrameStateModel,
            effects: FrameEffects,
            cfg: CfgState,
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._frames = frames
        self._effects = effects
        self._cfg = cfg

    def find_landings(self, order: ta.Sequence[DecodedBlock]) -> None:
        if not self._policy.watched or self._policy.dicts is None or not _rt.global_watch_available():
            return
        globals_, builtins_ = self._policy.dicts
        if type(globals_) is not dict or type(builtins_) is not dict:
            return

        avail = [
            exc_name
            for exc_name, exc_cls in _ELIDABLE_EXCS
            if globals_.get(exc_name, builtins_.get(exc_name)) is exc_cls
        ]
        if not avail:
            return
        avail_set = frozenset(avail)

        cfg = self._cfg
        scopes = self._scopes
        code = scopes.code
        decoded = scopes.decoded
        argcount = (
            code.co_argcount +
            code.co_kwonlyargcount +
            bool(code.co_flags & 0x04) +
            bool(code.co_flags & 0x08)
        )
        seen: set[int] = set()
        for block in order:
            for instr in block.instrs:
                h = instr.handler
                if h is None or h.target in seen:
                    continue
                seen.add(h.target)
                entry = cfg.by_label.get(f'bb{h.target}')
                if entry is None or len(entry.successors) != 2:
                    continue

                matched_unseen = False
                for exc_name in avail:
                    info = handler_unseen_info(
                        decoded,
                        h,
                        code.co_names,
                        code.co_consts,
                        exc_name,
                    )
                    if info is None or not all(g in globals_ or g in builtins_ for g in info.globals_read):
                        continue
                    exc_names = info.exc_names or (exc_name,)
                    all_valid_excs = True
                    for ename in exc_names:
                        if ename in globals_:
                            ev = globals_[ename]
                        elif ename in builtins_:
                            ev = builtins_[ename]
                        else:
                            all_valid_excs = False
                            break
                        if (
                                type(ev) is types.LazyImportType or
                                not (isinstance(ev, type) and issubclass(ev, BaseException))
                        ):
                            all_valid_excs = False
                            break
                    if not all_valid_excs:
                        continue
                    matched = frozenset(en for en in exc_names if en in avail_set)
                    cfg.landings[h.target] = (entry.successors[1], matched, info)
                    if info.pop_except_offset >= 0:
                        cfg.landing_pop_except_offsets.add(info.pop_except_offset)
                    matched_unseen = True
                    break

                if not matched_unseen and 'StopIteration' in avail_set and not self._policy.observed:
                    body_blk = cfg.by_label.get(entry.successors[1])
                    if body_blk is not None and cfg.cut(body_blk) is None:
                        sinfo = handler_stop_value_info(
                            decoded,
                            h,
                            code.co_names,
                            code.co_consts,
                            argcount=argcount,
                            nlocals=code.co_nlocals,
                        )
                        if sinfo is not None and all(g in globals_ or g in builtins_ for g in sinfo.globals_read):
                            cfg.landings[h.target] = (
                                f'stopval@{h.target}:{entry.successors[1]}',
                                frozenset({'StopIteration'}),
                                sinfo,
                            )

    def landing(self, instr: DecodedInstr, state: FrameState, exc_name: str = 'AttributeError') -> Landing | None:
        cfg = self._cfg
        inline = self._scopes.inline
        if inline is not None:
            if inline.parent_frame is not None or instr.handler is not None:
                return None
            caller_instr = inline.call_state.instr
            h = caller_instr.handler
            lasti_off = caller_instr.offset
        else:
            h = instr.handler
            lasti_off = instr.offset

        if h is None:
            return None
        found = cfg.landings.get(h.target)
        if found is None or exc_name not in found[1]:
            return None

        info = found[2]
        is_stop_val = info.stop_exc_local >= 0
        if is_stop_val and (inline is not None or self._policy.observed):
            return None

        if info.int_locals or info.scalar_locals:
            if inline is not None:
                return None
            st = self._frames.state
            st_locals = st.locals
            for idx in info.int_locals:
                lv = st_locals[idx]
                if not (isinstance(lv, Value) and (lv.rep is Rep.INT or self._frames.known_type(lv) is int)):
                    return None

            for idx in info.scalar_locals:
                lv = st_locals[idx]
                if lv is UNBOUND:
                    continue
                if not (
                        isinstance(lv, Value) and
                        (
                            lv.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL) or
                            (
                                type(lv_kt := self._frames.known_type(lv)) is type and
                                lv_kt in (int, float, str, bytes, bool, type(None))
                            )
                        )
                ):
                    return None
            if (
                    not is_stop_val and
                    any((st.needs_frame_guard_mask >> idx) & 1 for idx in (*info.int_locals, *info.scalar_locals))
            ):
                self._effects.flush_frame_guard(instr)

        exc_cls = _ELIDABLE_EXC_MAP[exc_name]
        globals_, builtins_ = check.not_none(self._policy.dicts)
        exc_names = info.exc_names or (exc_name,)
        resolved_excs: list[tuple[str, object]] = []
        for ename in exc_names:
            if ename == exc_name:
                if ename in globals_ and type(globals_[ename]) is types.LazyImportType:
                    return None
                resolved_excs.append((ename, exc_cls))
            else:
                if ename in globals_:
                    ev = globals_[ename]
                elif ename in builtins_:
                    ev = builtins_[ename]
                else:
                    return None
                if type(ev) is types.LazyImportType or not (isinstance(ev, type) and issubclass(ev, BaseException)):
                    return None
                resolved_excs.append((ename, ev))

        resolved_globals: list[tuple[str, object]] = []
        for gname in info.globals_read:
            if gname in globals_:
                gval = globals_[gname]
            elif gname in builtins_:
                gval = builtins_[gname]
            else:
                return None

            if type(gval) is types.LazyImportType:
                return None
            resolved_globals.append((gname, gval))

        for ename, eobj in resolved_excs:
            if eobj is not exc_cls:
                self._graph.pin(eobj)
            self._graph.emit_at(GuardGlobal(
                global_name=ename,
                obj=eobj,
                globals=globals_,
                builtins=builtins_,
                own=True,
                state=state,
            ))
        for gname, gval in resolved_globals:
            self._graph.pin(gval)
            self._graph.emit_at(GuardGlobal(
                global_name=gname,
                obj=gval,
                globals=globals_,
                builtins=builtins_,
                own=True,
                state=state,
            ))

        return Landing(
            entry=cfg.landing_entries[found[0]],
            level=h.level,
            lasti=lasti_off if h.lasti else None,
            exc_value=is_stop_val,
            exc_needs_int=info.stop_val_needs_int,
        )

    @staticmethod
    def _is_const_return_block(blk: DecodedBlock) -> bool:
        if not blk.instrs:
            return False
        if blk.instrs[-1].opinfo.control != 'return':
            return False
        return all(i.opinfo.name in _COLD_CONST_RET_PRE for i in blk.instrs[:-1])

    def _is_always_raising_call_block(self, blk: DecodedBlock) -> bool:
        if self._policy.dicts is None or not blk.instrs or len(blk.instrs) > 8:
            return False
        first = blk.instrs[0]
        if first.opinfo.name != 'LOAD_GLOBAL':
            return False
        cur_code = self._scopes.code
        gname = cur_code.co_names[first.oparg >> 1]
        globals_, builtins_ = self._policy.dicts
        if type(globals_) is not dict or type(builtins_) is not dict:
            return False

        fn = globals_.get(gname)
        if fn is None and gname not in globals_:
            fn = builtins_.get(gname)
        if type(fn) is not types.FunctionType:
            return False
        code = fn.__code__
        if len(code_bytes(code)) > 160:
            return False

        try:
            dec = decode(code, refuse_instrumented=not self._policy.allow_instrumented)
        except UnsupportedError:
            return False

        if any(i.handler is not None for i in dec.instrs):
            return False
        if not any(b.instrs and b.instrs[-1].opinfo.control in ('raise', 'reraise') for b in dec.blocks):
            return False
        if not any(b.instrs and b.instrs[-1].opinfo.control == 'return' for b in dec.blocks):
            return True

        if len(blk.instrs) < 3:
            return False
        a0 = blk.instrs[1]
        falsey_arg0 = False
        if a0.opinfo.name == 'LOAD_CONST':
            c = cur_code.co_consts[a0.oparg]
            falsey_arg0 = c is False or c is None or (type(c) is int and c == 0)
        elif a0.opinfo.name == 'LOAD_SMALL_INT':
            falsey_arg0 = a0.oparg == 0
        elif a0.opinfo.name == 'LOAD_COMMON_CONSTANT':
            c = _COMMON_CONSTANTS[a0.oparg]
            falsey_arg0 = c is False or c is None
        if not falsey_arg0:
            return False

        by_lbl = {b.label: b for b in dec.blocks}
        eb = by_lbl.get(dec.entry_label)
        if eb is None or len(eb.successors) != 2:
            return False
        e_ins = [i for i in eb.instrs if i.opinfo.name != 'RESUME']
        if not (
                len(e_ins) in (2, 3) and
                e_ins[0].opinfo.name in ('LOAD_FAST', 'LOAD_FAST_BORROW') and
                e_ins[0].oparg == 0 and
                e_ins[-1].opinfo.name == 'POP_JUMP_IF_TRUE' and
                (len(e_ins) == 2 or e_ins[1].opinfo.name == 'TO_BOOL')
        ):
            return False

        seen: set[str] = set()
        work = [eb.successors[1]]
        saw_raise = False
        while work:
            lbl = work.pop()
            if lbl in seen:
                continue
            seen.add(lbl)
            b = by_lbl.get(lbl)
            if b is None or not b.instrs:
                return False
            ctrl = b.instrs[-1].opinfo.control
            if ctrl == 'return':
                return False
            if ctrl in ('raise', 'reraise'):
                saw_raise = True
                continue
            if not b.successors:
                return False
            work.extend(b.successors)
        return saw_raise

    def _cold_arm_worth_pruning(
            self,
            cold_lbl: str,
            hot_lbl: str,
            by_label: ta.Mapping[str, DecodedBlock],
            *,
            in_inline: bool,
    ) -> bool:
        if cold_lbl == hot_lbl:
            return False
        blk = by_label.get(cold_lbl)
        if blk is None:
            return False

        if (
                len(blk.instrs) == 1 and
                blk.instrs[0].opinfo.control == 'jump' and
                len(blk.successors) == 1 and
                blk.successors[0] != hot_lbl
        ):
            nxt = by_label.get(blk.successors[0])
            if nxt is not None:
                blk = nxt

        if not in_inline and self._is_always_raising_call_block(blk):
            return True

        if not in_inline and len(self._scopes.code.co_code) > 512:
            if not blk.instrs or blk.instrs[-1].opinfo.control not in ('return', 'raise', 'reraise'):
                return False

        prof = self._scopes.profile
        for instr in blk.instrs:
            name = instr.opinfo.name
            if name in _COLD_HARMFUL_OPS or name in _INTERPRETED:
                return True
            if name in ('LOAD_ATTR', 'STORE_ATTR') and prof.read(Receivers, instr.offset) is None:
                return True
            if (
                    name in ('BINARY_OP', 'BINARY_SUBSCR', 'STORE_SUBSCR') and
                    prof.read(OperandTypes, instr.offset) is None
            ):
                return True

        if in_inline and self._is_const_return_block(blk):
            hot_blk = by_label.get(hot_lbl)
            if hot_blk is not None and not self._is_const_return_block(hot_blk):
                return True

        return False

    def is_reraise_only_handler(self, instr: DecodedInstr) -> bool:
        if instr.handler is None:
            return False
        by_label = self._cfg.by_label
        start = f'bb{instr.handler.target}'
        if start not in by_label:
            return False

        seen: set[str] = set()
        work = [start]
        while work:
            lbl = work.pop()
            if lbl in seen:
                continue
            seen.add(lbl)
            if len(seen) > 16:
                return False
            blk = by_label.get(lbl)
            if blk is None or not blk.instrs:
                return False
            for ins in blk.instrs:
                if ins.opinfo.name in ('CHECK_EXC_MATCH', 'POP_EXCEPT', 'CLEANUP_THROW'):
                    return False
            ctrl = blk.instrs[-1].opinfo.control
            if ctrl == 'reraise':
                continue
            if ctrl in ('return', 'yield', 'send'):
                return False
            for s in blk.successors:
                if s not in seen:
                    work.append(s)

        return bool(seen)

    def is_cold_exc_handler(self, instr: DecodedInstr) -> bool:
        if instr.handler is None or not self._policy.speculates:
            return False
        scopes = self._scopes
        lbl = f'bb{instr.handler.target}'
        if scopes.inline is None:
            blk = self._cfg.by_label.get(lbl)
        else:
            blk = next((b for b in scopes.decoded.blocks if b.label == lbl), None)
        if blk is None or not blk.instrs:
            return False
        last = blk.instrs[-1]
        if last.opinfo.name != 'POP_JUMP_IF_FALSE':
            return False
        if not any(i.opinfo.name == 'CHECK_EXC_MATCH' for i in blk.instrs):
            return False
        counts = scopes.profile.read(Branches, last.offset)
        return counts is not None and sum(counts) == 0

    def cold_branch_way(
            self,
            last: DecodedInstr,
            when_set: str,
            when_clear: str,
            by_label: ta.Mapping[str, DecodedBlock],
            *,
            in_inline: bool,
    ) -> int | None:
        if self._policy.is_recording or self._policy.observed:
            return None
        scopes = self._scopes
        if last.offset in scopes.despecialized:
            return None
        counts = scopes.profile.read(Branches, last.offset)
        if counts is None:
            return None

        name = last.opinfo.name
        if name in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE'):
            if counts[0] != 0 or counts[3] != 0:
                return None
            c0, c1 = counts[2], counts[1]
        elif name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE'):
            c0, c1 = counts[0], counts[1] + counts[2] + counts[3]
        else:
            return None

        if c0 == 0 and c1 >= _COLD_BRANCH_MIN:
            cold, cold_lbl, hot_lbl = 0, when_set, when_clear
        elif c1 == 0 and c0 >= _COLD_BRANCH_MIN:
            cold, cold_lbl, hot_lbl = 1, when_clear, when_set
        else:
            return None

        if not self._cold_arm_worth_pruning(cold_lbl, hot_lbl, by_label, in_inline=in_inline):
            return None

        if not in_inline:
            cfg = self._cfg
            cur_site = scopes.site(last)
            cur_label = cur_site[0].label if cur_site is not None else ''
            seen: set[str] = set()
            work = [cold_lbl]
            while work:
                lbl = work.pop()
                if lbl in seen or lbl == hot_lbl:
                    continue
                seen.add(lbl)
                if lbl in cfg.loops:
                    if (
                            lbl in cfg.joins and
                            cfg.joins[lbl].opened and
                            cur_label in cfg.loop_members.get(lbl, ())
                    ):
                        continue
                    return None
                if lbl in cfg.handlers or lbl in cfg.landing_entries:
                    return None
                blk = by_label.get(lbl)
                if blk is not None:
                    if blk.instrs and blk.instrs[-1].opinfo.control in ('yield', 'send'):
                        return None
                    for s in cfg.block_ways(blk):
                        if s not in seen:
                            work.append(s)

        return cold

    def loop_kind(self, for_iter: DecodedInstr) -> str | None:
        st = self._frames.state
        if st is not None and len(st.stack) >= 2:
            top_v = st.stack[-2].value
            if isinstance(top_v, CallKnown) and top_v.is_generator:
                return 'generator'
            if isinstance(top_v, Call) and not isinstance(top_v, (CallC, CallBuiltin)):
                return 'generator'
            if top_v.type is types.GeneratorType:
                return 'generator'

        scopes = self._scopes
        before = [i for i in scopes.decoded.instrs if i.offset < for_iter.offset and i.opinfo.name == 'GET_ITER']
        if not before:
            return None
        seen = scopes.profile.operand_types(before[-1].offset)
        if seen is None or len(seen) != 1 or seen[0] is None:
            return None
        return type_get(_LOOP_KINDS, seen[0])
