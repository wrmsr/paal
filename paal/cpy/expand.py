"""
The implementations: each runtime op in `ops`, written out in plain MIR - paal's hand-transcription of the free-threaded
3.15 inline functions it replaces. This is the last step before render; the passes have already run on the ops.

Fast paths are inline; slow paths call CPython's own exported functions directly:

    Py_INCREF   owner thread: ob_ref_local + 1 (relaxed store)      else _Py_IncRef      (the atomic shared add)
    Py_DECREF   owner thread: ob_ref_local - 1; 0 -> _Py_MergeZeroLocalRefcount   else _Py_DecRefShared

"Relaxed" atomics of an aligned word are plain loads and stores on both amd64 and arm64, which is all QBE emits; the one
true atomic (the shared add) stays behind the call. The owner check compares ob_tid with the `tid` operand, which the
eval-frame hook computes once per call (_Py_ThreadId(): QBE cannot read the thread pointer).

Where a stackref's tag bit is known statically (see passes.Tag), the tag test folds away: closing a known-borrowed
stackref emits nothing, closing a known-owned one is a bare Py_DECREF.

Inline refcounting is a tier policy (`inline_refcounts`). Each inline Py_DECREF is several blocks, and qbe's cost is
per block, so the baseline - whose job is to compile fast - keeps every refcount op as one call into C (the _rt shim
when the tag is unknown, CPython's Py_IncRef/Py_DecRef when it is known untagged). The optimizing tier inlines the
fast paths - everywhere, or under the policy 'loops' only in the blocks of a loop's body (Block.loop) that are not
cold, with calls elsewhere (docs/56: on a serving request, glue executed once or twice, calls everywhere cost 1% of
the request's time and saved 28% of the compile time and 31% of the machine code; in a loop the inline form is worth
up to 17%; codegen.INLINE_REFCOUNTS_SMALL chooses). The policy 'hot' inlines them in every block that is not cold
(the rote engine, docs/66: what it marks cold is each instruction's unspecialized form, behind the specialized one).
Everything else (tag ops, predicates, frame-state stores) is inline in all of them.

The inline form is split hot/cold (docs/53): inline is only the one case that is nearly always true in hot
single-threaded code - the object owned by this thread with a count that neither drops to zero nor is immortal - as
ONE fused test and a store; every other case (immortal, another thread's object, the last reference) is one call to
CPython's own Py_IncRef / Py_DecRef, which dispatch exactly as the inline arms did. Three blocks per refcount op
instead of six or seven, two branches on the hot path instead of four; what runs in the common case is unchanged.
"""
import typing as ta

from ..mir.nodes import CC_DEFAULT
from ..mir.nodes import CC_PRESERVE_ALL
from ..mir.nodes import CC_PRESERVE_GPR
from ..mir.nodes import Add
from ..mir.nodes import And
from ..mir.nodes import Arg
from ..mir.nodes import Bin
from ..mir.nodes import Block
from ..mir.nodes import Call
from ..mir.nodes import Cmp
from ..mir.nodes import Comment
from ..mir.nodes import Const
from ..mir.nodes import Conv
from ..mir.nodes import Copy
from ..mir.nodes import Function
from ..mir.nodes import Inst
from ..mir.nodes import Jmp
from ..mir.nodes import Jnz
from ..mir.nodes import Load
from ..mir.nodes import Macro
from ..mir.nodes import Or
from ..mir.nodes import Phi
from ..mir.nodes import Store
from ..mir.nodes import Sub
from ..mir.nodes import Temp
from ..mir.nodes import Ty
from ..mir.nodes import Value
from ..utils import check
from .layout import ObjectLayout
from .layout import object_layout
from .ops import Decref
from .ops import Incref
from .ops import SetInstrPtr
from .ops import SetStackTop
from .ops import SrAsObjBorrow
from .ops import SrAsObjSteal
from .ops import SrBorrow
from .ops import SrClose
from .ops import SrCloseFast
from .ops import SrDup
from .ops import SrIsFalse
from .ops import SrIsNone
from .ops import SrIsNotNone
from .ops import SrIsNull
from .ops import SrIsTrue
from .ops import SrNew
from .ops import SrSteal
from .ops import SrTryNewCompare
from .ops import SrTryNewCompareStrong
from .ops import SrXClose
from .passes import Tag
from .passes import definitions
from .passes import tag_states


##


def _imm32(v: int) -> int:
    """A 32-bit constant as the signed value QBE's w-class compares expect (0xFFFFFFFF -> -1)."""

    v &= 0xFFFF_FFFF
    return v - (1 << 32) if v & 0x8000_0000 else v


class Expander:
    """Rebuilds a function's blocks, splitting them wherever an expansion needs control flow."""

    def __init__(
            self,
            fn: Function,
            syms: ta.Mapping[str, int],
            tags: ta.Mapping[Temp, Tag],
            *,
            inline_refcounts: bool | ta.Literal['loops', 'hot'] = True,
            keep_frame_stores: bool = False,
    ) -> None:
        super().__init__()
        self._keep_frame_stores = keep_frame_stores

        self._fn = fn
        self._syms = syms
        self._tags = tags
        self._inline_policy = inline_refcounts
        self.lay: ObjectLayout = object_layout()
        # objects the lowering declared immortal (FrameFunctionBuilder.note_immortal), and each temp's definition, to
        # see such a constant through the copies the passes leave
        self._immortal: ta.Collection[int] = fn.meta.get('immortal', ())
        self._defs: ta.Mapping[Temp, Inst] = definitions(fn) if self._immortal else {}

        self._blocks: list[Block] = []
        self._cur: Block | None = None
        self._n = 0
        # the heading the instruction being expanded stands under (Comment.heading): said again in each block its
        # expansion opens
        self._heading: Comment | None = None
        self._tstate_param: Temp | None = (
            fn.params[0].temp
            if (
                fn.params and fn.params[0].temp.name == 'tstate' and
                fn.name != 'll_decref_fast' and
                hasattr(syms, '__missing__')
            )
            else None
        )

    # plumbing

    def _v(self, x: Value | int) -> Value:
        return Const(x) if isinstance(x, int) else x

    def const(self, x: int) -> Const:
        return Const(x)

    def jmp(self, target: str) -> None:
        self.cur.term = Jmp(target)

    def jnz(self, cond: Value, if_true: str, if_false: str) -> None:
        self.cur.term = Jnz(cond, if_true, if_false)

    def tmp(self) -> Temp:
        self._n += 1
        return Temp(f'x{self._n}')

    def label(self) -> str:
        self._n += 1
        return f'x{self._n}'

    def open(self, label: str, *, cold: bool | None = None, loop: bool | None = None) -> None:
        # a block opened for an expansion's own branch inherits the coldness of the block being expanded (docs/54),
        # and its place in a loop
        prev = self._cur
        self._cur = Block(
            label,
            cold=(prev.cold if prev is not None else False) if cold is None else cold,
            loop=(prev.loop if prev is not None else False) if loop is None else loop,
        )
        self._blocks.append(self._cur)
        if self._heading is not None:
            self._cur.insts.append(self._heading)

    @property
    def inline_refcounts(self) -> bool:
        """Whether a refcount op expanded in the current block gets its inline fast path (the policy, see above)."""

        if self._inline_policy == 'loops':
            return self.cur.loop and not self.cur.cold
        if self._inline_policy == 'hot':
            return not self.cur.cold
        return bool(self._inline_policy)

    @property
    def cur(self) -> Block:
        if self._cur is None:
            raise RuntimeError('no current block')
        return self._cur

    def emit(self, inst: Inst) -> None:
        self.cur.insts.append(inst)

    def tag(self, v: Value) -> Tag:
        if isinstance(v, Const):
            return Tag.TAGGED if v.value & self.lay.stackref_tag_refcnt else Tag.UNTAGGED
        return self._tags.get(v, Tag.UNKNOWN) if isinstance(v, Temp) else Tag.UNKNOWN

    def immortal_const(self, v: Value) -> int | None:
        """
        The object's address when `v` is - through copies and the ops that only re-spell a reference - a constant naming
        an object declared immortal: no refcount op on it does anything (docs/56). Works on a stackref (tagged or not)
        and on an object pointer.
        """

        if not self._immortal:
            return None
        for _ in range(64):
            if not isinstance(v, Temp):
                break
            d = self._defs.get(v)
            if isinstance(d, Copy):
                v = d.src
            elif isinstance(d, (SrDup, SrBorrow, SrSteal, SrAsObjBorrow, SrAsObjSteal)):
                v = d.args[0]  # (the same object, as a stackref or as a pointer)
            else:
                return None
        if isinstance(v, Const):
            addr = v.value & self.lay.stackref_obj_mask
            if addr in self._immortal:
                return addr
        return None

    # instruction helpers

    def bin(self, cls: type[Bin], a: Value | int, b: Value | int, ty: Ty = Ty.L) -> Temp:
        d = self.tmp()
        self.emit(cls(d, ty, self._v(a), self._v(b)))
        return d

    def addr(self, base: Value, off: int) -> Value:
        return base if off == 0 else self.bin(Add, base, off)

    def cmp(self, op: str, a: Value | int, b: Value | int, ty: Ty = Ty.W) -> Temp:
        d = self.tmp()
        self.emit(Cmp(d, ty, op, self._v(a), self._v(b)))
        return d

    def load(
            self,
            addr: Value,
            ty: Ty = Ty.L,
            op: str | None = None,
            *,
            atomic: ta.Literal['relaxed', 'acquire'] | None = None,
    ) -> Temp:
        d = self.tmp()
        self.emit(Load(d, ty, addr, op, atomic))
        return d

    def store(
            self,
            val: Value | int,
            addr: Value,
            ty: Ty = Ty.L,
            *,
            atomic: ta.Literal['relaxed', 'release'] | None = None,
    ) -> None:
        self.emit(Store(ty, self._v(val), addr, None, atomic))

    def copy(self, dst: Temp, src: Value) -> None:
        self.emit(Copy(dst, Ty.L, src))

    def call(
            self,
            sym: str,
            args: ta.Sequence[Value],
            dst: Temp | None = None,
            *,
            cc: int = CC_DEFAULT,
    ) -> None:
        ty = Ty.L if dst is not None else None
        self.emit(Call(dst, ty, Const(self._syms[sym]), tuple(Arg(Ty.L, x) for x in args), cc=cc))

    def call_preserved(
            self,
            pm_sym: str,
            fallback_sym: str,
            cc: int,
            args: ta.Sequence[Value],
            dst: Temp | None = None,
    ) -> None:
        if pm_sym in self._syms or hasattr(self._syms, '__missing__'):
            self.call(pm_sym, args, dst, cc=cc)
        else:
            self.call(fallback_sym, args, dst)

    # structured control flow

    def if_(
            self,
            cond: Value,
            then: ta.Callable[[], None],
            orelse: ta.Callable[[], None] | None = None,
            *,
            cold_then: bool = False,
    ) -> None:
        # (`cold_then`: the then-arm is laid out with the cold blocks - a slow path that almost never runs, docs/55)
        hot = self.cur.cold
        t, cont = self.label(), self.label()
        f = self.label() if orelse is not None else cont
        self.jnz(cond, t, f)
        self.open(t, cold=True if cold_then else None)
        then()
        self.jmp(cont)
        if orelse is not None:
            self.open(f, cold=hot)
            orelse()
            self.jmp(cont)
        self.open(cont, cold=hot)

    def select(
            self,
            cond: Value,
            then: ta.Callable[[], Value],
            orelse: ta.Callable[[], Value],
            ty: Ty = Ty.L,
            *,
            cold_then: bool = False,
    ) -> Temp:
        """A value computed differently on each arm of `cond`, joined by a phi (each arm may itself branch)."""

        hot = self.cur.cold
        t, f, cont = self.label(), self.label(), self.label()
        self.jnz(cond, t, f)
        self.open(t, cold=True if cold_then else hot)
        vt = then()
        lt = self.cur.label
        self.jmp(cont)
        self.open(f, cold=hot)
        vf = orelse()
        lf = self.cur.label
        self.jmp(cont)
        self.open(cont, cold=hot)
        d = self.tmp()
        self.emit(Phi(d, ty, ((lt, vt), (lf, vf))))
        return d

    def if_tag_clear(self, ref: Value, then: ta.Callable[[], None]) -> None:
        """Run `then` iff the stackref's tag bit is clear - folded statically when the tag is known."""

        tag = self.tag(ref)
        if tag is Tag.UNTAGGED:
            then()
        elif tag is Tag.UNKNOWN:
            bit = self.bin(And, ref, self.lay.stackref_tag_refcnt)
            t, cont = self.label(), self.label()
            self.jnz(bit, cont, t)
            self.open(t)
            then()
            self.jmp(cont)
            self.open(cont)

    def if_tag_set(self, ref: Value, then: ta.Callable[[], None]) -> None:
        tag = self.tag(ref)
        if tag is Tag.TAGGED:
            then()
        elif tag is Tag.UNKNOWN:
            bit = self.bin(And, ref, self.lay.stackref_tag_refcnt)
            self.if_(bit, then)

    # Py_INCREF / Py_DECREF (refcount.h, Py_GIL_DISABLED)

    def owned_hot(
            self,
            obj: Value,
            tid: Value,
            local: Value,
            *,
            closing: bool,
            then: ta.Callable[[], Value | None],
            orelse: ta.Callable[[], Value | None],
    ) -> Temp | None:
        """
        The hot test (docs/53): the object is this thread's (ob_tid == tid) and its local count is one the inline path
        may change alone - not immortal, and for a close not the last one either: `1 < local < immortal` as the
        unsigned range test `local - 2 <u immortal - 2`; for an open just `local != immortal`. `then` where both
        hold, `orelse` - one copy of it - where either does not; the two arms' values, where they have them, joined.

        Two tests, two branches (docs/69). As one word - the two compares made 0 or 1 and and-ed, for a single branch
        - it was four instructions more on every reference count the inline path handles, which is most of them.
        """

        lay = self.lay
        hot = self.cur.cold
        mine, fast, other, cont = self.label(), self.label(), self.label(), self.label()
        owner = self.load(self.addr(obj, lay.ob_tid_offset), atomic='relaxed')
        self.jnz(self.cmp('ceql', owner, tid), mine, other)
        self.open(mine, cold=hot)
        if closing:
            in_range = self.cmp('cultw', self.bin(Sub, local, 2, Ty.W), _imm32(lay.immortal_refcnt_local - 2))
        else:
            in_range = self.cmp('cnew', local, _imm32(lay.immortal_refcnt_local))
        self.jnz(in_range, fast, other)
        self.open(fast, cold=hot)
        vt = then()
        lt = self.cur.label
        self.jmp(cont)
        self.open(other, cold=hot)
        vf = orelse()
        lf = self.cur.label
        self.jmp(cont)
        self.open(cont, cold=hot)
        if vt is None or vf is None:
            return None
        d = self.tmp()
        self.emit(Phi(d, Ty.L, ((lt, vt), (lf, vf))))
        return d

    def unless_immortal(self, local: Value, slow: ta.Callable[[], None]) -> None:
        # The hot test's other side (docs/55): an immortal object - None, True, a small int, an interned str, which
        # values very often are - needs nothing done, and is told by the local count already in hand (_Py_IsImmortal:
        # ob_ref_local == _Py_IMMORTAL_REFCNT_LOCAL); it used to take the call into CPython that found the same thing
        # out. What is left - another thread's object, the last reference - is the call, laid out with the cold blocks.
        mortal = self.cmp('cnew', local, _imm32(self.lay.immortal_refcnt_local))
        self.if_(mortal, slow, cold_then=True)

    def count_inline(
            self,
            obj: Value,
            tid: Value,
            local: Value,
            *,
            closing: bool,
            fast: ta.Callable[[], None],
            slow: ta.Callable[[], None],
    ) -> None:
        """
        A reference count changed in line, laid out so that the two common cases take no branch and one (docs/70):

            local == immortal?       -> done           (taken for an immortal object: nothing to do)
            ob_tid != tid?           -> slow, cold     (another thread's object)
            closing and local < 2?   -> slow, cold     (the last local reference: the merge, which may deallocate)
            fast                                       (falls through, and into what follows)

        The same three-way split as `owned_hot` with `unless_immortal` in its other arm - immortal: nothing; this
        thread's with a count the inline path may change alone: `fast`; anything else: `slow` - in a different order.
        There the commonest case, this thread's mortal object, jumped over the immortal test to reach its store, and
        an immortal object took two jumps. Code that runs twice a request is not in the branch target buffer when it
        runs, and a taken branch the predictor has no entry for is a mispredict where a not-taken one is free: what
        counts in such code is the taken branches on the path, not the instructions. A close pays one compare more
        than the fused range test did.

        qbe lays a jnz's false target directly after it (reverse postorder), which is why each test is phrased as
        the uncommon outcome.
        """

        lay = self.lay
        hot = self.cur.cold
        mortal, mine, fast_label, slow_label, cont = (self.label() for _ in range(5))
        self.jnz(self.cmp('ceqw', local, _imm32(lay.immortal_refcnt_local)), cont, mortal)
        self.open(mortal, cold=hot)
        owner = self.load(self.addr(obj, lay.ob_tid_offset), atomic='relaxed')
        self.jnz(self.cmp('cnel', owner, tid), slow_label, mine if closing else fast_label)
        if closing:
            self.open(mine, cold=hot)
            self.jnz(self.cmp('cultw', local, 2), slow_label, fast_label)
        self.open(fast_label, cold=hot)
        fast()
        self.jmp(cont)
        self.open(slow_label, cold=True)
        slow()
        self.jmp(cont)
        self.open(cont, cold=hot)

    def incref(self, obj: Value, tid: Value) -> None:
        if not self.inline_refcounts:
            self.call('Py_IncRef', [obj])
            return
        local_addr = self.addr(obj, self.lay.ob_ref_local_offset)
        local = self.load(local_addr, Ty.W, 'loaduw', atomic='relaxed')
        self.count_inline(
            obj,
            tid,
            local,
            closing=False,
            fast=lambda: self.store(self.bin(Add, local, 1, Ty.W), local_addr, Ty.W, atomic='relaxed'),
            # another thread's: the shared add
            slow=lambda: self.call_preserved('pm_all_Py_IncRef', 'Py_IncRef', CC_PRESERVE_ALL, [obj]),
        )

    def decref(self, obj: Value, tid: Value) -> None:
        if not self.inline_refcounts:
            self.call('Py_DecRef', [obj])
            return
        local_addr = self.addr(obj, self.lay.ob_ref_local_offset)
        local = self.load(local_addr, Ty.W, 'loaduw', atomic='relaxed')
        tstate = self._tstate_param
        self.count_inline(
            obj,
            tid,
            local,
            closing=True,
            fast=lambda: self.store(self.bin(Sub, local, 1, Ty.W), local_addr, Ty.W, atomic='relaxed'),
            # another thread's (the shared decrement), or the last local reference (the merge, which may deallocate -
            # fast-paths float/int freelist recycling via `tstate->freelists` without __tls_get_addr)
            slow=(
                (lambda: self.call_preserved(
                    'pm_gpr_ll_decref_fast', 'll_decref_fast', CC_PRESERVE_GPR, [tstate, obj, tid],
                ))
                if tstate is not None else
                (lambda: self.call('Py_DecRef', [obj]))
            ),
        )

    # the driver

    def run(self) -> Function:
        out = Function(
            self._fn.name,
            self._fn.ret,
            list(self._fn.params),
            meta=dict(self._fn.meta),
        )
        # Track which expanded sub-blocks belong to each original block so incoming Phi predecessor labels stay exact
        # whenever a Macro expansion splits a predecessor block.
        orig_spans: list[tuple[str, int, int]] = []
        for blk in self._fn.blocks:
            span_start = len(self._blocks)
            self._heading = None
            self.open(blk.label, cold=blk.cold, loop=blk.loop)
            term = blk.term
            n = len(blk.insts)
            skip_last = False
            if (
                    n >= 2 and
                    type(blk.insts[-2]) is SrTryNewCompareStrong and
                    type(blk.insts[-1]) is Cmp and
                    isinstance(term, Jnz) and
                    blk.insts[-1].op == 'cnel' and
                    blk.insts[-1].lhs == blk.insts[-2].dst and
                    isinstance(blk.insts[-1].rhs, Const) and
                    blk.insts[-1].rhs.value == 0 and
                    term.cond == blk.insts[-1].dst
            ):
                skip_last = True
            last = blk.insts[-1] if blk.insts else None
            for idx, inst in enumerate(blk.insts):
                if skip_last and idx == n - 2:
                    _sr_try_new_compare_strong_branch(
                        self, check.isinstance(inst, Macro),
                        check.isinstance(term, Jnz).if_true, check.isinstance(term, Jnz).if_false,
                    )
                    term = None
                    break
                if self._keep_frame_stores and isinstance(inst, (SetStackTop, SetInstrPtr)):
                    self.emit(inst)
                elif isinstance(inst, Macro):
                    if inst is last and type(inst) is SrCloseFast and isinstance(term, Jnz) and term.cond == inst.dst:
                        # (its result is the block's branch: SrCloseFast's contract)
                        _sr_close_fast_branch(self, inst, term.if_true, term.if_false)
                        term = None
                        continue
                    impl = _IMPLS.get(type(inst))
                    if impl is None:
                        raise TypeError(f'no expansion for macro {type(inst).__name__}')
                    impl(self, inst)
                else:
                    if isinstance(inst, Comment) and inst.heading:
                        self._heading = inst
                    self.emit(inst)
            if term is not None:
                self.cur.term = term
            orig_spans.append((blk.label, span_start, len(self._blocks)))

        # Rewrite any pre-existing Phi incoming labels whose predecessor block was split during expansion.
        orig_phi_ids = {id(inst) for blk in self._fn.blocks for inst in blk.insts if isinstance(inst, Phi)}
        orig_labels = {blk.label for blk in self._fn.blocks}
        split_edges: dict[tuple[str, str], list[str]] = {}
        for orig_lbl, s, e in orig_spans:
            if e - s <= 1:
                continue
            for sb in self._blocks[s:e]:
                t = sb.term
                if isinstance(t, Jmp):
                    if t.target in orig_labels:
                        split_edges.setdefault((orig_lbl, t.target), []).append(sb.label)
                elif isinstance(t, Jnz):
                    if t.if_true in orig_labels:
                        split_edges.setdefault((orig_lbl, t.if_true), []).append(sb.label)
                    if t.if_false != t.if_true and t.if_false in orig_labels:
                        split_edges.setdefault((orig_lbl, t.if_false), []).append(sb.label)
        if split_edges and orig_phi_ids:
            for sb in self._blocks:
                if sb.label not in orig_labels:
                    continue
                for i, inst in enumerate(sb.insts):
                    if isinstance(inst, Comment):
                        continue
                    if not isinstance(inst, Phi):
                        break
                    if id(inst) not in orig_phi_ids:
                        continue
                    changed = False
                    new_inc: list[tuple[str, Value]] = []
                    for pred_lbl, val in inst.incoming:
                        repl = split_edges.get((pred_lbl, sb.label))
                        if repl is not None:
                            changed = True
                            for rl in repl:
                                new_inc.append((rl, val))
                        else:
                            new_inc.append((pred_lbl, val))
                    if changed:
                        sb.insts[i] = Phi(inst.dst, inst.ty, tuple(new_inc))

        out.blocks = self._blocks
        return out


def _dst(m: Macro) -> Temp:
    if m.dst is None:
        raise TypeError(f'{type(m).__name__} needs a result')
    return m.dst


##
# per-op implementations


def _sr_borrow(e: Expander, m: Macro) -> None:
    (ref,) = m.args
    e.emit(Or(_dst(m), Ty.L, ref, e.const(e.lay.stackref_tag_refcnt)))


def _sr_steal(e: Expander, m: Macro) -> None:
    (obj,) = m.args
    e.copy(_dst(m), obj)


def _sr_dup(e: Expander, m: Macro) -> None:
    ref, tid = m.args
    if e.immortal_const(ref) is not None:
        e.copy(_dst(m), ref)
        return
    if not e.inline_refcounts and e.tag(ref) is Tag.UNKNOWN:
        e.call('ll_sr_dup', [ref], _dst(m))
        return
    e.copy(_dst(m), ref)
    e.if_tag_clear(ref, lambda: e.incref(ref, tid))  # an untagged ref's bits are the object pointer


def _sr_new(e: Expander, m: Macro) -> None:
    # PyStackRef_FromPyObjectNew: an object with deferred refcounting is pushed tagged and NOT incref'd; anything else
    # is incref'd and pushed untagged. Branch-free result: obj | (deferred ? TAG : 0) - relies on TAG == 1, which the
    # layout states (asserted).
    obj, tid = m.args
    if not e.inline_refcounts:
        e.call('ll_sr_new', [obj], _dst(m))
        return
    lay = e.lay
    if lay.stackref_tag_refcnt != 1:  # pragma: no cover - a layout change on a pin bump
        raise RuntimeError('SrNew expansion assumes Py_TAG_REFCNT == 1')
    bits = e.load(e.addr(obj, lay.ob_gc_bits_offset), Ty.W, 'loadub', atomic='relaxed')
    deferred = e.cmp('cnew', e.bin(And, bits, lay.gc_bits_deferred, Ty.W), 0, Ty.L)
    e.emit(Or(_dst(m), Ty.L, obj, deferred))
    t, cont = e.label(), e.label()
    e.jnz(deferred, cont, t)
    e.open(t)
    e.incref(obj, tid)
    e.jmp(cont)
    e.open(cont)


def _sr_try_new_compare(e: Expander, m: Macro) -> None:
    # _Py_TryIncrefCompareStackRef (pycore_stackref.h, Py_GIL_DISABLED): a deferred object is pushed tagged with no
    # refcount; otherwise _Py_TryIncrefFast - immortal (local + 1 wraps to 0): nothing to do; owned by this thread:
    # local + 1. Anything else is the shared case - an atomic add and a re-check that `src` still holds obj - in C.
    src, obj, tid = m.args
    lay = e.lay
    if lay.stackref_tag_refcnt != 1:  # pragma: no cover - a layout change on a pin bump
        raise RuntimeError('SrTryNewCompare expansion assumes Py_TAG_REFCNT == 1')

    def not_deferred() -> Value:
        local_addr = e.addr(obj, lay.ob_ref_local_offset)
        local = e.load(local_addr, Ty.W, 'loaduw', atomic='relaxed')

        def owned() -> Value:
            e.store(e.bin(Add, local, 1, Ty.W), local_addr, Ty.W, atomic='relaxed')
            return obj

        def cold() -> Value:  # another thread's: the shared add and re-check
            d = e.tmp()
            e.call_preserved(
                'pm_all_rt_try_incref_compare', 'rt_try_incref_compare', CC_PRESERVE_ALL, [src, obj], d,
            )
            return d

        def not_owned() -> Value:
            # an immortal needs no count (docs/55; _Py_TryIncrefFast's first case): the object as it stands, owned
            # in name only - its close is a no-op too
            return e.select(
                e.cmp('cnew', local, _imm32(lay.immortal_refcnt_local)), cold, lambda: obj, cold_then=True)

        return check.not_none(e.owned_hot(obj, tid, local, closing=False, then=owned, orelse=not_owned))

    bits = e.load(e.addr(obj, lay.ob_gc_bits_offset), Ty.W, 'loadub', atomic='relaxed')
    deferred = e.cmp('cnew', e.bin(And, bits, lay.gc_bits_deferred, Ty.W), 0)
    res = e.select(deferred, lambda: e.bin(Or, obj, lay.stackref_tag_refcnt), not_deferred)
    e.copy(_dst(m), res)


def _tag_owner_for_locks(e: Expander, owner_arg: Value, lock_buf: Value, lock_count: int) -> Value:
    # Emitted ONLY inside the cold cross-thread path when the enclosing function has active `ObjectLock`/`ArrayBuf`
    # lock slots: checks whether `owner_arg` is already held in `lock_buf` (`owner | 1`, skip re-lock) or not
    # (`owner | 2`, non-blocking `PyMutex_LockFast` only).
    matched: Value | None = None
    for j in range(lock_count):
        slot_addr = lock_buf if j == 0 else e.addr(lock_buf, 8 * j)
        held = e.load(slot_addr, Ty.L)
        eq = e.cmp('ceql', held, owner_arg)
        matched = eq if matched is None else e.bin(Or, matched, eq, Ty.W)
    check.not_none(matched)
    m64 = e.tmp()
    e.emit(Conv(m64, Ty.L, 'extuw', check.not_none(matched)))
    tag = e.bin(Sub, e.const(2), m64, Ty.L)
    return e.bin(Or, owner_arg, tag, Ty.L)


def _sr_try_new_compare_strong(e: Expander, m: Macro) -> None:
    # _Py_TryIncrefCompare (pycore_object.h), laid out like count_inline (docs/70, docs/81):
    #   local == immortal? -> cont (obj)      (1 short branch for immortals)
    #   ob_tid != tid?     -> cold (C helper) (out-of-line cold block)
    #   local += 1; fall through into cont    (ZERO taken branches on mortal hit)
    lock_buf: Value | None = None
    lock_count = 0
    if len(m.args) == 6:
        src, obj, tid, owner_arg, lock_buf, lock_count_v = m.args
        lock_count = check.isinstance(lock_count_v, Const).value
    elif len(m.args) == 4:
        src, obj, tid, owner_arg = m.args
    else:
        src, obj, tid = m.args
        owner_arg = e.const(0)
    lay = e.lay
    hot = e.cur.cold
    mortal, fast, cold, cont = e.label(), e.label(), e.label(), e.label()
    local_addr = e.addr(obj, lay.ob_ref_local_offset)
    local = e.load(local_addr, Ty.W, 'loaduw', atomic='relaxed')
    e.jnz(e.cmp('ceqw', local, _imm32(lay.immortal_refcnt_local)), cont, mortal)
    imm_lbl = e.cur.label
    e.open(mortal, cold=hot)
    owner = e.load(e.addr(obj, lay.ob_tid_offset), atomic='relaxed')
    e.jnz(e.cmp('cnel', owner, tid), cold, fast)
    e.open(fast, cold=hot)
    e.store(e.bin(Add, local, 1, Ty.W), local_addr, Ty.W, atomic='relaxed')
    fast_lbl = e.cur.label
    e.jmp(cont)
    e.open(cold, cold=True)
    call_owner = (
        _tag_owner_for_locks(e, owner_arg, lock_buf, lock_count)
        if lock_buf is not None and lock_count > 0
        else owner_arg
    )
    d = e.tmp()
    e.call_preserved(
        'pm_all_rt_try_incref_compare_strong',
        'rt_try_incref_compare_strong',
        CC_PRESERVE_ALL,
        [src, obj, call_owner],
        d,
    )
    cold_lbl = e.cur.label
    e.jmp(cont)
    e.open(cont, cold=hot)
    e.emit(Phi(_dst(m), Ty.L, ((imm_lbl, obj), (fast_lbl, obj), (cold_lbl, d))))


def _sr_try_new_compare_strong_branch(e: Expander, m: Macro, ok: str, miss: str) -> None:
    """
    Fused `dst = SrTryNewCompareStrong(src, obj, tid[, owner[, lock_buf, lock_count]]); jnz (dst != 0), ok, miss`:
    `rt_try_incref_compare_strong` returns either `obj` or 0, and `obj` is already known non-null, so the hot
    immortal and mortal-owned paths jump/fall directly into `ok` with ZERO `dst != 0` test and ZERO phi; only the cold
    cross-thread helper checks its return value against 0.
    """

    lock_buf: Value | None = None
    lock_count = 0
    if len(m.args) == 6:
        src, obj, tid, owner_arg, lock_buf, lock_count_v = m.args
        lock_count = check.isinstance(lock_count_v, Const).value
    elif len(m.args) == 4:
        src, obj, tid, owner_arg = m.args
    else:
        src, obj, tid = m.args
        owner_arg = e.const(0)
    lay = e.lay
    hot = e.cur.cold
    e.copy(_dst(m), obj)
    mortal, fast, cold = e.label(), e.label(), e.label()
    local_addr = e.addr(obj, lay.ob_ref_local_offset)
    local = e.load(local_addr, Ty.W, 'loaduw', atomic='relaxed')
    e.jnz(e.cmp('ceqw', local, _imm32(lay.immortal_refcnt_local)), ok, mortal)
    e.open(mortal, cold=hot)
    owner = e.load(e.addr(obj, lay.ob_tid_offset), atomic='relaxed')
    e.jnz(e.cmp('cnel', owner, tid), cold, fast)
    e.open(fast, cold=hot)
    e.store(e.bin(Add, local, 1, Ty.W), local_addr, Ty.W, atomic='relaxed')
    e.jmp(ok)
    e.open(cold, cold=True)
    call_owner = (
        _tag_owner_for_locks(e, owner_arg, lock_buf, lock_count)
        if lock_buf is not None and lock_count > 0
        else owner_arg
    )
    d = e.tmp()
    e.call_preserved(
        'pm_all_rt_try_incref_compare_strong',
        'rt_try_incref_compare_strong',
        CC_PRESERVE_ALL,
        [src, obj, call_owner],
        d,
    )
    e.jnz(e.cmp('cnel', d, 0), ok, miss)


def _sr_as_obj_borrow(e: Expander, m: Macro) -> None:
    (ref,) = m.args
    if e.tag(ref) is Tag.UNTAGGED:
        e.copy(_dst(m), ref)
    else:
        e.emit(And(_dst(m), Ty.L, ref, e.const(e.lay.stackref_obj_mask)))


def _sr_as_obj_steal(e: Expander, m: Macro) -> None:
    # PyStackRef_AsPyObjectSteal: a tagged (non-owning) ref must become an owned object -> Py_NewRef.
    ref, tid = m.args
    dst = _dst(m)
    if e.tag(ref) is Tag.UNTAGGED:
        e.copy(dst, ref)
        return
    known = e.immortal_const(ref)
    if known is not None:
        e.copy(dst, e.const(known))  # (Py_NewRef of an immortal: the object)
        return
    if not e.inline_refcounts and e.tag(ref) is Tag.UNKNOWN:
        e.call('ll_sr_as_object_steal', [ref], dst)
        return
    e.emit(And(dst, Ty.L, ref, e.const(e.lay.stackref_obj_mask)))
    e.if_tag_set(ref, lambda: e.incref(dst, tid))


def _sr_close(e: Expander, m: Macro) -> None:
    # PyStackRef_CLOSE / XCLOSE (identical in this build: NULL carries the tag bit, so its close is already a no-op)
    ref, tid = m.args
    if e.immortal_const(ref) is not None:
        return
    if not e.inline_refcounts and e.tag(ref) is Tag.UNKNOWN:
        e.call('ll_sr_close', [ref])
        return
    e.if_tag_clear(ref, lambda: e.decref(ref, tid))


def _sr_close_fast(e: Expander, m: Macro) -> None:
    # SrCloseFast: the arms of a close that run nothing, done; the rest - another thread's object, the last local
    # reference - told to the caller
    ref, tid = m.args
    dst = _dst(m)
    lay = e.lay
    if e.immortal_const(ref) is not None or e.tag(ref) is Tag.TAGGED:
        e.copy(dst, e.const(0))
        return

    def counted() -> Value:
        local_addr = e.addr(ref, lay.ob_ref_local_offset)
        local = e.load(local_addr, Ty.W, 'loaduw', atomic='relaxed')

        def mine() -> Value:
            e.store(e.bin(Sub, local, 1, Ty.W), local_addr, Ty.W, atomic='relaxed')
            return e.const(0)

        def other() -> Value:
            # immortal: nothing to do. Another thread's, or this thread's at its last local reference: the caller's
            # (ll_close_sr_if_nofin handles the quiet shared-refcount decrement on the common slow path, docs/137 §5.1).
            return e.select(
                e.cmp('cnew', local, _imm32(lay.immortal_refcnt_local)),
                lambda: e.const(1),
                lambda: e.const(0),
            )

        return check.not_none(e.owned_hot(ref, tid, local, closing=True, then=mine, orelse=other))

    if e.tag(ref) is Tag.UNTAGGED:
        e.copy(dst, counted())
    else:
        e.copy(dst, e.select(e.bin(And, ref, lay.stackref_tag_refcnt), lambda: e.const(0), counted))


def _sr_close_fast_branch(e: Expander, m: Macro, undone: str, done: str) -> None:
    """
    SrCloseFast where its result is its block's branch (`jnz result, undone, done`): no result is made - each arm
    goes where the branch would have sent it. The same outcomes as _sr_close_fast, decided by the same facts.

    Laid out for the reference that is this thread's and not its last (docs/81: a close is the commonest thing in
    generated code a request passes through, and what costs there is the lines it lies on and the branches it
    takes): three tests fall through to the decrement, and the decrement into what comes after the close. The
    backend lays a branch's second target out next, so each test is written with the rare arm first.
    """

    ref, tid = m.args
    lay = e.lay
    if e.immortal_const(ref) is not None or e.tag(ref) is Tag.TAGGED:
        e.jmp(done)
        return
    hot = e.cur.cold
    if e.tag(ref) is not Tag.UNTAGGED:
        counted = e.label()
        e.jnz(e.bin(And, ref, lay.stackref_tag_refcnt), done, counted)
        e.open(counted, cold=hot)
    local_addr = e.addr(ref, lay.ob_ref_local_offset)
    local = e.load(local_addr, Ty.W, 'loaduw', atomic='relaxed')
    # count_inline's order (docs/70): the immortal object leaves by one short branch, everything else that is not
    # the decrement is out of line, and the decrement falls into what follows the close. One compare more than a
    # range test for "not the last, not immortal" after the owner's; nothing to jump over (docs/81: 3.5% of a
    # request of http_ping against that form). Foreign-owner quiet close is fused into `ll_close_sr_if_nofin`
    # (docs/137 §5.1) so each Release emits one returning cold call site instead of two.
    mortal, mine, fast = e.label(), e.label(), e.label()
    e.jnz(e.cmp('ceqw', local, _imm32(lay.immortal_refcnt_local)), done, mortal)
    e.open(mortal, cold=hot)
    owner = e.load(e.addr(ref, lay.ob_tid_offset), atomic='relaxed')
    e.jnz(e.cmp('cnel', owner, tid), undone, mine)
    e.open(mine, cold=hot)
    # this thread's, at its last local reference: the caller's
    e.jnz(e.cmp('cultw', local, 2), undone, fast)
    e.open(fast, cold=hot)
    e.store(e.bin(Sub, local, 1, Ty.W), local_addr, Ty.W, atomic='relaxed')
    e.jmp(done)


def _sr_predicate(addr: ta.Callable[[], int], op: str) -> ta.Callable[[Expander, Macro], None]:
    def impl(e: Expander, m: Macro) -> None:
        (ref,) = m.args
        obj = ref if e.tag(ref) is Tag.UNTAGGED else e.bin(And, ref, e.lay.stackref_obj_mask)
        e.emit(Cmp(_dst(m), Ty.W, op, obj, e.const(addr())))
    return impl


def _sr_is_null(e: Expander, m: Macro) -> None:
    (ref,) = m.args
    e.emit(Cmp(_dst(m), Ty.W, 'ceql', ref, e.const(e.lay.stackref_null)))


def _incref(e: Expander, m: Macro) -> None:
    obj, tid = m.args
    if e.immortal_const(obj) is None:
        e.incref(obj, tid)


def _decref(e: Expander, m: Macro) -> None:
    obj, tid = m.args
    if e.immortal_const(obj) is None:
        e.decref(obj, tid)


def _set_stacktop(e: Expander, m: Macro) -> None:
    frame, depth = m.args
    if not isinstance(depth, Const):
        raise TypeError('SetStackTop depth must be a constant')
    lay = e.lay
    top = e.addr(frame, lay.frame_localsplus_offset + depth.value * lay.stackref_size)
    e.store(top, e.addr(frame, lay.frame_stackpointer_offset))


def _set_instr_ptr(e: Expander, m: Macro) -> None:
    frame, bytecode, offset = m.args
    if not isinstance(offset, Const):
        raise TypeError('SetInstrPtr offset must be a constant')
    e.store(e.addr(bytecode, offset.value), e.addr(frame, e.lay.frame_instr_ptr_offset))


_IMPLS: ta.Mapping[type[Macro], ta.Callable[[Expander, Macro], None]] = frozendict({
    SrBorrow: _sr_borrow,
    SrSteal: _sr_steal,
    SrDup: _sr_dup,
    SrNew: _sr_new,
    SrAsObjBorrow: _sr_as_obj_borrow,
    SrTryNewCompare: _sr_try_new_compare,
    SrTryNewCompareStrong: _sr_try_new_compare_strong,
    SrAsObjSteal: _sr_as_obj_steal,
    SrClose: _sr_close,
    SrXClose: _sr_close,
    SrCloseFast: _sr_close_fast,
    SrIsNull: _sr_is_null,
    SrIsNone: _sr_predicate(lambda: id(None), 'ceql'),
    SrIsNotNone: _sr_predicate(lambda: id(None), 'cnel'),
    SrIsTrue: _sr_predicate(lambda: id(True), 'ceql'),
    SrIsFalse: _sr_predicate(lambda: id(False), 'ceql'),
    Incref: _incref,
    Decref: _decref,
    SetStackTop: _set_stacktop,
    SetInstrPtr: _set_instr_ptr,
})


def expand(
        fn: Function,
        syms: ta.Mapping[str, int],
        *,
        inline_refcounts: bool | ta.Literal['loops', 'hot'] = True,
        keep_frame_stores: bool = False,
) -> Function:
    """
    Expand every runtime op in `fn` into plain, renderable MIR - but for SetStackTop / SetInstrPtr when asked to keep
    them, for passes.sink_frame_stores to place among the expansions (passes.expand_frame_stores then finishes).
    """

    return Expander(
        fn,
        syms,
        tag_states(fn),
        inline_refcounts=inline_refcounts,
        keep_frame_stores=keep_frame_stores,
    ).run()
