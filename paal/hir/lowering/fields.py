"""Instance field load (`LoadField`) and watched global read (`ReadGlobal`) lowering."""
from ...cpy.conventions import DEOPT_SENTINEL
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import GetAttrDefault
from ..ir.ops import LoadField
from ..ir.ops import ObjectGetAttr
from ..ir.ops import ReadGlobal
from ..ir.states import FrameState
from .arraylocks import ArrayLocks
from .assets import RuntimeAssets
from .callouts import CallOutCoordinator
from .depstracker import DepsTracker
from .excpads import ExceptionPads
from .frameaddr import FrameAddressing
from .framesync import FrameSync
from .guardsink import GuardDeoptSink
from .lowerrecords import WATCHED_WORD
from .materializer import ValueMaterializer
from .mirstate import MirEmitter


##


_OBJ = object_layout()


class FieldLowering:
    """Capability-injected lowering collaborator for `LoadField` and `ReadGlobal`."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            addr: FrameAddressing,
            deps: DepsTracker,
            locks: ArrayLocks,
            mat: ValueMaterializer,
            frames: FrameSync,
            guards: GuardDeoptSink,
            exc: ExceptionPads,
            callouts: CallOutCoordinator,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._addr = addr
        self._deps = deps
        self._locks = locks
        self._mat = mat
        self._frames = frames
        self._guards = guards
        self._exc = exc
        self._callouts = callouts

    def _emit_managed_dict_fallback(
            self,
            op: LoadField,
            obj: MirValue,
            state: FrameState,
            home: Temp,
            done: str,
            absent_lbl: str,
            empty_lbl: str,
    ) -> MirValue | None:
        mir = self._mir
        guards = self._guards
        b = mir.b
        valid = b.load(b.add(obj, op.valid_offset), ty=Ty.W, op='loadub', atomic='relaxed')
        if self._locks.has_raw_locks:
            # Never invoke `ll_load_managed_dict` (which can call blocking `ll_dict_probe_locked`) while a loop-scoped
            # `ObjectLock`/`ArrayBuf`/`ArrayCache` lock slot exists on this frame: deopt cleanly so locks release first.
            guards.must(valid, state)
        else:
            inline_ok = mir.cont()
            slow_dict = mir.cont(cold=True)
            b.jnz(valid, inline_ok, slow_dict)
            b.block(slow_dict, cold=True)
            fb_arg: MirValue = b.copy(id(op.default)) if op.has_default else MirConst(0)
            dres = check.not_none(b.call(
                self._assets.helper('ll_load_managed_dict'),
                [(Ty.L, obj), (Ty.L, b.copy(id(op.attr))), (Ty.L, fb_arg), (Ty.L, b.tid)],
                ty=Ty.L,
            ))
            miss_lbl = guards.leave(state)
            dres_ok = mir.cont(cold=True)
            b.jnz_nonnull(dres, dres_ok, miss_lbl)
            b.block(dres_ok, cold=True)
            if op.has_default:
                b.store(b.sr_steal(dres), home, ty=Ty.L)
                b.jmp(done)
            else:
                dict_hit = mir.cont(cold=True)
                absent_tgt = (
                    absent_lbl if op.landing is not None else
                    (empty_lbl if (op.cold_attr and self._callouts.frameless is None) else miss_lbl)
                )
                b.jnz(b.cmp('ceql', dres, 1, ty=Ty.W), absent_tgt, dict_hit)
                b.block(dict_hit, cold=True)
                b.store(b.sr_steal(dres), home, ty=Ty.L)
                b.jmp(done)

            b.block(inline_ok)
        if op.keys_version and op.cls is not None:
            keys = b.load(b.copy(id(op.cls) + _OBJ.heaptype_cached_keys_offset), ty=Ty.L)
            keys_version = b.load_u32(b.add(keys, _OBJ.dictkeys_version_offset), atomic='relaxed')
            guards.must(b.cmp('ceqw', keys_version, op.keys_version, ty=Ty.W), state)
            b.store(b.sr_new(b.copy(id(op.default))), home, ty=Ty.L)
            b.jmp(done)
            b.block(done)
            return b.load(home, ty=Ty.L)

        return None

    def _emit_load_field_cold_attr(
            self,
            op: LoadField,
            obj: MirValue,
            slot: MirValue,
            value: MirValue,
            state: FrameState,
            home: Temp,
            done: str,
            empty_lbl: str,
    ) -> MirValue:
        # Non-data descriptor caching into this inline slot (e.g. @cached_property, @dispatch.method):
        # fast path hits populated slot; cold empty-slot miss runs PyObject_GetAttr without deopting.
        mir = self._mir
        addr = self._addr
        mat = self._mat
        b = mir.b
        cold_instr = check.not_none(op.cold_instr)
        there = mir.cont()
        b.jnz(b.cmp('cnel', value, 0, ty=Ty.W), there, empty_lbl)
        b.block(empty_lbl, cold=True)
        made = self._frames.order_frame(state)
        b.set_instr_ptr(cold_instr.offset)
        got = check.not_none(b.call(
            self._assets.helper('PyObject_GetAttr'),
            [(Ty.L, obj), (Ty.L, b.copy(id(op.cold_attr)))],
            ty=Ty.L,
        ))
        got_ok = mir.cont(cold=True)
        b.jnz_nonnull(got, got_ok, self._exc.raised(cold_instr, state))
        b.block(got_ok, cold=True)
        left, chk_brk, back = mir.cont(cold=True), mir.cont(cold=True), mir.cont(cold=True)
        frame_obj = b.load(b.add(b.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
        b.jnz_nonnull(frame_obj, left, chk_brk)
        b.block(chk_brk, cold=True)
        breaker = b.load(b.add(mir.tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed')
        b.jnz(b.cmp('cnel', breaker, mir.entry_breaker, ty=Ty.W), left, back)
        b.block(left, cold=True)
        self._locks.emit_unlock_all_array_locks()
        mat.materialize_viter_slots(state)
        mat.close_owned_vrs(state)
        for v in state.drops:
            b.sr_xclose(mir.val(v))
        top_depth = len(state.stack) - 1
        top_slot = addr.slot(mir.nlp + top_depth)
        b.sr_xclose(b.load(top_slot, ty=Ty.L))
        b.store(b.sr_steal(got), top_slot, ty=Ty.L)
        if op.cold_method_form:
            b.store(b.sr_null(), addr.slot(mir.nlp + top_depth + 1), ty=Ty.L)
            addr.set_frame_sp(top_depth + 2)
        else:
            addr.set_frame_sp(top_depth + 1)

        b.set_instr_ptr(op.cold_next_offset)
        self._locks.emit_free_all_int_lists()
        b.ret(DEOPT_SENTINEL)
        b.block(back, cold=True)
        self._deps.emit_deps_cold_check(left)
        for form in made:
            b.sr_close(form)
        b.store(b.sr_steal(got), home, ty=Ty.L)
        b.jmp(done)
        b.block(there)
        found = b.sr_try_new_compare(
            slot,
            value,
            strong=True,
            owner=None if (self._locks.array_cache_count > 0 and self._locks.array_lock_count == 0) else obj,
            lock_buf=self._locks.array_lock_buf,
            lock_count=self._locks.array_lock_count,
        )
        self._guards.must(b.cmp('cnel', found, 0, ty=Ty.W), state)
        b.store(found, home, ty=Ty.L)
        b.jmp(done)
        b.block(done)
        return b.load(home, ty=Ty.L)

    def emit_load_field(self, op: LoadField) -> MirValue:
        """
        CPython's LOAD_ATTR_INSTANCE_VALUE / LOAD_ATTR_SLOT past the type's guard: the values inline still,
        the value there, and a reference to it taken unless another thread replaced it meanwhile. When inline
        values overflowed to a materialized managed dict (`valid == 0`), probe it cold via pure C without deopt.
        """

        mir = self._mir
        guards = self._guards
        b = mir.b
        state = check.not_none(op.state)
        obj = mir.obj(op.args[0])
        use_managed_fb = (
            op.managed_dict and
            op.valid_offset > 0 and
            bool(op.attr) and
            (not self._locks.has_raw_locks or bool(op.keys_version))
        )
        absent_lbl = mir.cont(cold=True) if op.landing is not None else ''
        empty_lbl = mir.cont(cold=True) if op.cold_attr else ''
        done = ''
        home: Temp | None = None

        if use_managed_fb:
            home = mir.meet
            done = mir.cont()
            early = self._emit_managed_dict_fallback(op, obj, state, home, done, absent_lbl, empty_lbl)
            if early is not None:
                return early
        elif op.valid_offset:
            guards.must(b.load(b.add(obj, op.valid_offset), ty=Ty.W, op='loadub', atomic='relaxed'), state)

        slot = b.add(obj, op.offset)
        value = b.load(slot, ty=Ty.L, op='ldarl')
        if op.landing is not None:
            # the slot empty, under a handler whose body is all an absent attribute comes to: gone on with there
            there = mir.cont()
            b.jnz(b.cmp('cnel', value, 0, ty=Ty.W), there, absent_lbl)
            b.block(absent_lbl, cold=True)
            self._callouts.land(op.landing, state)
            b.block(there)

        if op.has_default:
            # the slot empty: this instance never set the attribute, and the class's plain value of the name -
            # its place on the type held by the type's guard - is the read's answer (docs/52)
            home = mir.meet
            if not use_managed_fb:
                done = mir.cont()
            there, empty = mir.cont(), mir.cont(cold=True)
            b.jnz(b.cmp('cnel', value, 0, ty=Ty.W), there, empty)
            b.block(empty, cold=True)
            b.store(b.sr_new(b.copy(id(op.default))), home, ty=Ty.L)
            b.jmp(done)
            b.block(there)
            found = b.sr_try_new_compare(
                slot,
                value,
                strong=True,
                owner=obj,
                lock_buf=self._locks.array_lock_buf,
                lock_count=self._locks.array_lock_count,
            )
            guards.must(b.cmp('cnel', found, 0, ty=Ty.W), state)
            b.store(found, home, ty=Ty.L)
            b.jmp(done)
            b.block(done)
            return b.load(home, ty=Ty.L)

        if op.cold_attr and self._callouts.frameless is None:
            home = mir.meet
            if not use_managed_fb:
                done = mir.cont()
            return self._emit_load_field_cold_attr(op, obj, slot, value, state, home, done, empty_lbl)

        if op.landing is None:
            guards.must(b.cmp('cnel', value, 0, ty=Ty.W), state)
        # (a counted reference always: the value is held where no collector looks)
        found = b.sr_try_new_compare(
            slot,
            value,
            strong=True,
            owner=None if (self._locks.array_cache_count > 0 and self._locks.array_lock_count == 0) else obj,
            lock_buf=self._locks.array_lock_buf,
            lock_count=self._locks.array_lock_count,
        )
        guards.must(b.cmp('cnel', found, 0, ty=Ty.W), state)
        if use_managed_fb:
            b.store(found, check.not_none(home), ty=Ty.L)
            b.jmp(done)
            b.block(done)
            return b.load(check.not_none(home), ty=Ty.L)
        return found

    def _emit_inline_refill(
            self,
            op: ReadGlobal,
            state: FrameState,
            cell: int,
            empty: str,
            read: str,
            miss: str,
    ) -> None:
        b = self._mir.b
        b.block(empty, cold=True)
        made = self._frames.order_frame(state)
        b.call(
            self._assets.helper('rt_global_watch_refill_in'),
            [
                (Ty.L, b.copy(id(op.globals))),
                (Ty.L, b.copy(id(op.builtins))),
                (Ty.L, MirConst(id(op.global_name))),
                (Ty.L, MirConst(cell)),
            ],
            ty=None,
        )
        for form in made:
            b.sr_close(form)  # (the stack's machine numbers stay machine numbers)
        b.jnz(b.cmp('cnel', b.load(b.copy(cell + WATCHED_WORD), ty=Ty.L, op='ldarl'), 0, ty=Ty.W), read, miss)

    def _read_global_compact(
            self,
            op: ReadGlobal,
            state: FrameState,
            cell: int,
            miss: str,
    ) -> MirValue:
        # Fast-path immortal globals (small ints, None, True, False, interned strings) inline in 2 instructions
        # with zero stack home; delegate deferred/counted reads to compact `ll_read_global_cell`.
        mir = self._mir
        b = mir.b
        inline_refill = (
            state.callee is None and
            self._callouts.frameless is None and
            mir.is_compact and
            not self._locks.has_raw_locks
        )
        read = mir.cont() if inline_refill else ''
        fast_imm, slow_cell, chk_nz, taken, done = (
            mir.cont(), mir.cont(cold=True), mir.cont(cold=True), mir.cont(cold=True), mir.cont(),
        )
        if inline_refill:
            b.jmp(read)
            b.block(read)
        word_addr = b.copy(cell + WATCHED_WORD)
        word = b.load(word_addr, ty=Ty.L, op='ldarl')
        b.jnz(b.cmp('ceql', b.and_(word, 3), 1, ty=Ty.W), fast_imm, slow_cell)
        b.block(fast_imm)
        imm_ref = b.sub(word, 1)
        b.jmp(done)
        b.block(slow_cell, cold=True)
        if inline_refill:
            empty = mir.cont(cold=True)
            b.jnz(b.cmp('cnel', word, 0, ty=Ty.W), chk_nz, empty)
            self._emit_inline_refill(op, state, cell, empty, read, miss)
        else:
            b.jnz(b.cmp('cnel', word, 0, ty=Ty.W), chk_nz, miss)
        b.block(chk_nz, cold=True)
        slow_ref = check.not_none(b.call(
            self._assets.helper('ll_read_global_cell'),
            [(Ty.L, word_addr), (Ty.L, word), (Ty.L, b.tid)],
            ty=Ty.L,
        ))
        b.jnz_nonnull(slow_ref, taken, miss)
        b.block(taken, cold=True)
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_imm, imm_ref), (taken, slow_ref))))
        return out

    def emit_read_global(self, op: ReadGlobal) -> MirValue:
        """
        The cell's watched word (docs/55): the name's value, with its kind in the two low bits from when the cell
        filled. A reference that is this code's own is taken whichever kind - the value is held where no collector
        looks. Deferred (3: a function, a class, a module): counted, once its deferred bit is seen to stand (the
        interpreter's shutdown clears it). Immortal (1): nothing to count. Any other object (0): try-incref-compare
        against the word itself, which fails if the name was rebound under the increment. Anything else - the word
        empty, most of all - is the interpreter's read, with the word refilled on the way out.
        """

        mir = self._mir
        assets = self._assets
        b = mir.b
        cell = self._deps.body_cell[op]
        state = check.not_none(op.state)
        miss = self._guards.leave_with_refill(state, id(op.globals), id(op.builtins), id(op.global_name), cell)

        if assets.can_resolve_helper('ll_read_global_cell'):
            return self._read_global_compact(op, state, cell, miss)

        home = mir.meet
        read, filled, deferred, other, still, immortal, counted, taken, done = (mir.cont() for _ in range(9))
        allow_inline_refill = (
            state.callee is None and
            self._callouts.frameless is None and
            not self._locks.has_raw_locks
        )
        empty = mir.cont(cold=True) if allow_inline_refill else miss
        b.jmp(read)
        b.block(read)
        word = b.load(b.copy(cell + WATCHED_WORD), ty=Ty.L, op='ldarl')
        b.jnz(b.cmp('cnel', word, 0, ty=Ty.W), filled, empty)
        if allow_inline_refill:
            # The word empty: the name was rebound since it filled (a global the program keeps assigning empties it each
            # time). Filled again here - a call that runs no Python, but may wait for a dict's lock: the frame's stack
            # in its slots first - and read again; a name the watcher will not take stays empty, and that is a leave.
            self._emit_inline_refill(op, state, cell, empty, read, miss)

        b.block(filled)
        kind = b.and_(word, 3)
        b.jnz(b.cmp('cnel', kind, 3, ty=Ty.W), other, deferred)
        b.block(deferred)
        obj = b.sub(word, 3)
        bits = b.load(b.add(obj, _OBJ.ob_gc_bits_offset), ty=Ty.W, op='loadub', atomic='relaxed')
        b.jnz(b.and_(bits, _OBJ.gc_bits_deferred, ty=Ty.W), still, miss)
        b.block(still)
        b.incref(obj)
        b.store(obj, home, ty=Ty.L)
        b.jmp(done)
        b.block(other)
        b.jnz(b.cmp('ceql', kind, 1, ty=Ty.W), immortal, counted)
        b.block(immortal)
        b.store(b.sub(word, 1), home, ty=Ty.L)
        b.jmp(done)
        b.block(counted)
        ref = b.sr_try_new_compare(b.copy(cell + WATCHED_WORD), word, strong=True)
        b.jnz_nonnull(ref, taken, miss)
        b.block(taken)
        b.store(ref, home, ty=Ty.L)
        b.jmp(done)
        b.block(done)
        return b.load(home, ty=Ty.L)

    def _emit_site_getattr(
            self,
            op: ObjectGetAttr | GetAttrDefault,
            fast_sym: str,
            fast_args: list[tuple[Ty, MirValue]],
            slow_sym: str,
            slow_args: list[tuple[Ty, MirValue]],
    ) -> MirValue:
        mir = self._mir
        assets = self._assets
        addr = self._addr
        mat = self._mat
        b = mir.b
        fl = self._callouts.frameless
        state = check.not_none(op.state)
        base = len(state.stack) - op.window_size

        if fl is not None:
            res = check.not_none(b.call(assets.helper(fast_sym), fast_args, ty=Ty.L))
            ok_fl, miss_fl = mir.cont(), mir.cont(cold=True)
            b.jnz_nonnull(res, ok_fl, miss_fl)
            b.block(miss_fl, cold=True)
            fl.emit_resume_exit(state, offset=op.instr.offset, is_leaf=True)
            b.block(ok_fl)
            return b.sr_steal(res)

        if self._frames.has_held_from(base):
            addr.set_sp(base)
            self._frames.forget_from(base)

        home = mir.meet
        hit, slow, done = mir.cont(), mir.cont(cold=True), mir.cont()
        res = check.not_none(b.call(assets.helper(fast_sym), fast_args, ty=Ty.L))
        b.jnz_nonnull(res, hit, slow)

        b.block(hit)
        b.store(b.sr_steal(res), home, ty=Ty.L)
        b.jmp(done)

        b.block(slow, cold=True)
        made = self._frames.order_frame(state)
        b.set_instr_ptr(op.instr.offset)
        got = check.not_none(b.call(assets.helper(slow_sym), slow_args, ty=Ty.L))
        got_ok = mir.cont(cold=True)
        b.jnz_nonnull(got, got_ok, self._exc.raised(op.instr, state))

        b.block(got_ok, cold=True)
        left, chk_brk, back = mir.cont(cold=True), mir.cont(cold=True), mir.cont(cold=True)
        frame_obj = b.load(b.add(b.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
        b.jnz_nonnull(frame_obj, left, chk_brk)

        b.block(chk_brk, cold=True)
        breaker = b.load(b.add(mir.tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed')
        b.jnz(b.cmp('cnel', breaker, mir.entry_breaker, ty=Ty.W), left, back)

        b.block(left, cold=True)
        self._locks.emit_unlock_all_array_locks()
        mat.materialize_viter_slots(state)
        mat.close_owned_vrs(state)
        for v in state.drops:
            b.sr_xclose(mir.val(v))
        consumed = [b.load(addr.slot(mir.nlp + base + k), ty=Ty.L) for k in range(op.window_size)]
        b.store(b.sr_steal(got), addr.slot(mir.nlp + base), ty=Ty.L)
        for k in range(1, op.window_size):
            b.store(b.sr_null(), addr.slot(mir.nlp + base + k), ty=Ty.L)
        addr.set_frame_sp(base + 1)
        b.set_instr_ptr(op.next_offset)
        for ref in consumed:
            b.sr_xclose(ref)
        self._locks.emit_free_all_int_lists()
        b.ret(DEOPT_SENTINEL)

        b.block(back, cold=True)
        self._deps.emit_deps_cold_check(left)
        held = self._frames.held
        restore_sp = (max(held) - mir.nlp + 1) if held else 0
        addr.set_frame_sp(restore_sp)
        for form in made:
            b.sr_close(form)
        b.store(b.sr_steal(got), home, ty=Ty.L)
        b.jmp(done)

        b.block(done)
        return b.load(home, ty=Ty.L)

    def emit_object_getattribute(self, op: ObjectGetAttr) -> MirValue:
        mir = self._mir
        b = mir.b
        owner = mir.obj(op.args[0])
        name = mir.obj(op.args[1])
        words = self._assets.site_words(33)
        return self._emit_site_getattr(
            op,
            'll_object_getattribute_fast',
            [(Ty.L, owner), (Ty.L, name), (Ty.L, b.copy(words)), (Ty.L, b.tid)],
            'PyObject_GenericGetAttr',
            [(Ty.L, owner), (Ty.L, name)],
        )

    def emit_getattr_default(self, op: GetAttrDefault) -> MirValue:
        mir = self._mir
        b = mir.b
        owner = mir.obj(op.args[0])
        default_obj = mir.obj(op.args[1])
        name_val = b.copy(id(op.attr))
        words = self._assets.site_words(25)
        return self._emit_site_getattr(
            op,
            'll_getattr3_fast',
            [(Ty.L, owner), (Ty.L, name_val), (Ty.L, default_obj), (Ty.L, b.copy(words)), (Ty.L, b.tid)],
            'll_getattr3_slow',
            [(Ty.L, owner), (Ty.L, name_val), (Ty.L, default_obj), (Ty.L, b.tid)],
        )
