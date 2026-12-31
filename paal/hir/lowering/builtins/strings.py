"""
String operation lowering (`StrSlice`, `StrConcat`, `IntToStr`, `StrOrdItem`, `StrEqual`, `StrRepeat`, `Ord`, `Chr`).
"""
import typing as ta

from ....llpy.lib.bytes_ import str_ord_item_inline as _ll_str_ord_item_inline
from ....llpy.lib.strbuiltins import ord_fast_inline as _ll_ord_fast_inline
from ....llpy.types import MTYPES as LL_MTYPES
from ....mir.nodes import Const as MirConst
from ....mir.nodes import Phi as MirPhi
from ....mir.nodes import ScalarConst
from ....mir.nodes import Ty
from ....mir.nodes import Value as MirValue
from ....utils import check
from ...ir.ops import Chr
from ...ir.ops import Const
from ...ir.ops import Dup
from ...ir.ops import IntToStr
from ...ir.ops import Item
from ...ir.ops import Ord
from ...ir.ops import StrConcat
from ...ir.ops import StrEqual
from ...ir.ops import StrOrdItem
from ...ir.ops import StrRepeat
from ...ir.ops import StrSlice
from ...ir.reps import Rep
from ..assets import RuntimeAssets
from ..guardsink import GuardDeoptSink
from ..mirstate import MirEmitter
from ..rules import lowers
from .common import OBJ
from .common import exact
from .common import is_compact_ascii


if ta.TYPE_CHECKING:
    from ..context import LowerRuleCtx


##


class StringLowering:
    """Narrow capability-injected lowering for `str` operations."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            guards: GuardDeoptSink,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._guards = guards

    def str_slice(self, op: StrSlice) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper('ll_str_slice'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.val(op.args[1])), (Ty.L, mir.val(op.args[2]))],
            ty=Ty.L,
        ))
        ok = mir.cont()
        b.jnz_nonnull(res, ok, mir.oom())
        b.block(ok)
        return b.sr_steal(res)

    def str_concat(self, op: StrConcat) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        b = mir.b
        n = len(op.args)
        if n == 2:
            res = check.not_none(b.call(
                assets.helper('ll_str_concat2'),
                [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1]))],
                ty=Ty.L,
            ))
        elif n == 3:
            res = check.not_none(b.call(
                assets.helper('ll_str_concat3'),
                [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1])), (Ty.L, mir.obj(op.args[2]))],
                ty=Ty.L,
            ))
        else:
            scratch = mir.scratch
            for k, a in enumerate(op.args):
                b.store(mir.obj(a), b.add(scratch, 8 * k), ty=Ty.L)
            res = check.not_none(b.call(
                assets.helper('ll_str_join_arr'),
                [(Ty.L, scratch), (Ty.L, MirConst(n))],
                ty=Ty.L,
            ))

        ok = mir.cont()
        b.jnz_nonnull(res, ok, mir.oom())
        b.block(ok)
        return b.sr_steal(res)

    def int_to_str(self, op: IntToStr) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        b = mir.b
        a = op.args[0]
        if a.rep is Rep.INT:
            res = check.not_none(b.call(assets.helper('ll_i64_to_str'), [(Ty.L, mir.val(a))], ty=Ty.L))
        else:
            res = check.not_none(b.call(assets.helper('ll_int_to_str'), [(Ty.L, mir.obj(a))], ty=Ty.L))

        ok = mir.cont()
        b.jnz_nonnull(res, ok, mir.oom())
        b.block(ok)
        return b.sr_steal(res)

    def str_ord_item(self, op: StrOrdItem) -> MirValue | None:
        mir = self._mir
        b = mir.b
        ch = check.not_none(mir.emit_ll(
            _ll_str_ord_item_inline,
            [(mir.obj(op.args[0]), LL_MTYPES['ptr']), (mir.val(op.args[1]), LL_MTYPES['i64'])],
        ))
        self._guards.must(b.cmp('csgel', ch, 0, ty=Ty.W), check.not_none(op.state))
        return ch

    def _str_equal_const(
            self,
            op: StrEqual,
            a0: object,
            lhs: MirValue,
            rhs: MirValue,
            s: str,
    ) -> MirValue:
        mir = self._mir
        b = mir.b
        if not s:
            length = b.load(b.add(lhs, OBJ.unicode_length_offset), ty=Ty.L)
            return b.cmp('cnel' if op.negate else 'ceql', length, 0, ty=Ty.W)

        if len(s) == 1 and ord(s) < 128:
            src_a0 = a0.args[0] if isinstance(a0, Dup) else a0
            if (
                isinstance(src_a0, Item) and
                src_a0.kind is str and
                id(s) == OBJ.ascii_strings_addr + ord(s) * OBJ.ascii_strings_stride
            ):
                return b.cmp('cnel' if op.negate else 'ceql', lhs, rhs, ty=Ty.W)

            home = mir.meet_w
            check_ascii, check_byte, done = mir.cont(), mir.cont(), mir.cont()
            b.store(MirConst(1 if op.negate else 0), home, ty=Ty.W)
            length = b.load(b.add(lhs, OBJ.unicode_length_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', length, 1, ty=Ty.W), check_ascii, done)
            b.block(check_ascii)
            b.jnz(is_compact_ascii(mir, lhs), check_byte, done)
            b.block(check_byte)
            ch = b.load(b.add(lhs, OBJ.ascii_object_size), ty=Ty.W, op='loadub')
            b.store(b.cmp('cnew' if op.negate else 'ceqw', ch, ord(s), ty=Ty.W), home, ty=Ty.W)
            b.jmp(done)
            b.block(done)
            return b.load(home, ty=Ty.W)

        home = mir.meet_w
        not_same, slow, done = mir.cont(), mir.cont(cold=True), mir.cont()
        b.store(MirConst(0 if op.negate else 1), home, ty=Ty.W)
        b.jnz(b.cmp('ceql', lhs, rhs, ty=Ty.W), done, not_same)
        b.block(not_same)
        b.store(MirConst(1 if op.negate else 0), home, ty=Ty.W)
        length = b.load(b.add(lhs, OBJ.unicode_length_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', length, len(s), ty=Ty.W), slow, done)
        b.block(slow, cold=True)
        equal = check.not_none(b.call(self._assets.helper('_PyUnicode_Equal'), [(Ty.L, lhs), (Ty.L, rhs)], ty=Ty.W))
        b.store(b.cmp('ceqw' if op.negate else 'cnew', equal, 0, ty=Ty.W), home, ty=Ty.W)
        b.jmp(done)
        b.block(done)
        return b.load(home, ty=Ty.W)

    def str_equal(self, op: StrEqual) -> MirValue | None:
        mir = self._mir
        b = mir.b
        a0, a1 = op.args[0], op.args[1]
        if isinstance(a0, Const) and not isinstance(a1, Const):
            a0, a1 = a1, a0
        lhs, rhs = mir.obj(a0), mir.obj(a1)

        if isinstance(a1, Const) and type(a1.obj) is str:
            return self._str_equal_const(op, a0, lhs, rhs, a1.obj)

        home = mir.meet_w
        not_same, slow, done = mir.cont(), mir.cont(cold=True), mir.cont()
        b.store(MirConst(0 if op.negate else 1), home, ty=Ty.W)
        b.jnz(b.cmp('ceql', lhs, rhs, ty=Ty.W), done, not_same)
        b.block(not_same)
        b.store(MirConst(1 if op.negate else 0), home, ty=Ty.W)
        l0 = b.load(b.add(lhs, OBJ.unicode_length_offset), ty=Ty.L)
        l1 = b.load(b.add(rhs, OBJ.unicode_length_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', l0, l1, ty=Ty.W), slow, done)
        b.block(slow, cold=True)
        equal = check.not_none(b.call(self._assets.helper('_PyUnicode_Equal'), [(Ty.L, lhs), (Ty.L, rhs)], ty=Ty.W))
        b.store(b.cmp('ceqw' if op.negate else 'cnew', equal, 0, ty=Ty.W), home, ty=Ty.W)
        b.jmp(done)
        b.block(done)
        return b.load(home, ty=Ty.W)

    def str_repeat(self, op: StrRepeat) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper('ll_str_repeat'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.val(op.args[1]))],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(res)

    def ord_(self, op: Ord) -> MirValue | None:
        mir = self._mir
        b = mir.b
        ch = check.not_none(mir.emit_ll(
            _ll_ord_fast_inline,
            [(mir.obj(op.args[0]), LL_MTYPES['ptr'])],
            exact=exact(obj=op.kind),
        ))
        self._guards.must(b.cmp('csgel', ch, 0, ty=Ty.W), check.not_none(op.state))
        return ch

    def chr_(self, op: Chr) -> MirValue | None:
        mir = self._mir
        guards = self._guards
        b = mir.b
        state = check.not_none(op.state)
        v = mir.val(op.args[0])
        fast, slow, done = mir.cont(), mir.cont(cold=True), mir.cont()
        b.jnz(b.cmp('cultl', v, 128, ty=Ty.W), fast, slow)
        b.block(fast)
        fast_obj = b.add(OBJ.ascii_strings_addr, b.mul(v, OBJ.ascii_strings_stride, ty=Ty.L))
        fast_sr = b.or_(fast_obj, OBJ.stackref_tag_refcnt)
        fast_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(slow, cold=True)
        if mir.fl_state is not None:
            b.jmp(guards.leave(state))
            b.block(done)
            return fast_sr

        guards.must(b.cmp('cultl', v, ScalarConst(0x110000), ty=Ty.W), state)
        slow_obj = check.not_none(b.call(
            self._assets.helper('PyUnicode_FromOrdinal'),
            [(Ty.W, b.copy(v, ty=Ty.W))],
            ty=Ty.L,
        ))
        guards.must(b.cmp('cnel', slow_obj, 0, ty=Ty.W), state)
        slow_sr = b.sr_steal(slow_obj)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
        return out


##


@lowers(StrSlice)
def _str_slice(lo: LowerRuleCtx, op: StrSlice) -> MirValue | None:
    return lo.builtins.strings.str_slice(op)


@lowers(StrConcat)
def _str_concat(lo: LowerRuleCtx, op: StrConcat) -> MirValue | None:
    return lo.builtins.strings.str_concat(op)


@lowers(IntToStr)
def _int_to_str(lo: LowerRuleCtx, op: IntToStr) -> MirValue | None:
    return lo.builtins.strings.int_to_str(op)


@lowers(StrOrdItem)
def _str_ord_item(lo: LowerRuleCtx, op: StrOrdItem) -> MirValue | None:
    return lo.builtins.strings.str_ord_item(op)


@lowers(StrEqual)
def _str_equal(lo: LowerRuleCtx, op: StrEqual) -> MirValue | None:
    return lo.builtins.strings.str_equal(op)


@lowers(StrRepeat)
def _str_repeat(lo: LowerRuleCtx, op: StrRepeat) -> MirValue | None:
    return lo.builtins.strings.str_repeat(op)


@lowers(Ord)
def _ord(lo: LowerRuleCtx, op: Ord) -> MirValue | None:
    return lo.builtins.strings.ord_(op)


@lowers(Chr)
def _chr(lo: LowerRuleCtx, op: Chr) -> MirValue | None:
    return lo.builtins.strings.chr_(op)
