"""Membership (`in` / `not in`) lowering across `str`, `set`/`frozenset`, `dict`/`frozendict`, and `list`."""
import typing as ta

from ....llpy.lib.dicts import dict_probe0_i64_contains_inline as _ll_dict_probe0_i64_contains_inline
from ....llpy.lib.sets import set_probe0_i64_inline as _ll_set_probe0_i64_inline
from ....llpy.lib.sets import set_probe0_int_inline as _ll_set_probe0_int_inline
from ....llpy.lib.sets import set_probe0_str_inline as _ll_set_probe0_str_inline
from ....llpy.types import MTYPES as LL_MTYPES
from ....mir.nodes import Const as MirConst
from ....mir.nodes import Phi as MirPhi
from ....mir.nodes import Ty
from ....mir.nodes import Value as MirValue
from ....utils import check
from ...ir.ops import Const
from ...ir.ops import Contains
from ...ir.ops import ContainsDictInt
from ...ir.ops import ContainsListInt
from ...ir.ops import ContainsSetInt
from ...ir.ops import Dup
from ...ir.ops import Item
from ...ir.values import Phi
from ...ir.values import Value
from ...lifting.tracking import type_in
from ..assets import RuntimeAssets
from ..guardsink import GuardDeoptSink
from ..mirstate import MirEmitter
from ..rules import lowers
from .common import OBJ
from .common import SCALAR_PURE_KEYS
from .common import call_keyed_helper
from .common import const_key_hash
from .common import emit_dict_probe0_contains
from .common import exact
from .common import i64
from .common import inline_dict_hash
from .common import is_compact_ascii


if ta.TYPE_CHECKING:
    from ..context import LowerRuleCtx


##


def _collect_ascii_frozensets(haystack_v: Value) -> list[tuple[frozenset[str], int, int]] | None:
    if (
        isinstance(haystack_v, Const) and
        type(haystack_v.obj) is frozenset and
        all(type(c) is str and len(c) == 1 and ord(c) < 128 for c in haystack_v.obj)
    ):
        fs0 = haystack_v.obj
        lo0 = sum(1 << ord(c) for c in fs0 if ord(c) < 64)
        hi0 = sum(1 << (ord(c) - 64) for c in fs0 if ord(c) >= 64)
        return [(fs0, lo0, hi0)]

    if (
        isinstance(haystack_v, Phi) and
        2 <= len(haystack_v.incoming) <= 4 and
        all(
            isinstance(inc, Const) and
            type(inc.obj) is frozenset and
            all(type(c) is str and len(c) == 1 and ord(c) < 128 for c in inc.obj)
            for inc in haystack_v.incoming
        )
    ):
        uniq_fs: list[tuple[frozenset[str], int, int]] = []
        for inc in haystack_v.incoming:
            if isinstance(inc, Const) and isinstance(inc.obj, frozenset):
                fsi = inc.obj
                if not any(fsi is u[0] for u in uniq_fs):
                    loi = sum(1 << ord(c) for c in fsi if ord(c) < 64)
                    hii = sum(1 << (ord(c) - 64) for c in fsi if ord(c) >= 64)
                    uniq_fs.append((fsi, loi, hii))
        return uniq_fs

    return None


class ContainsLowering:
    """Narrow capability-injected lowering for `in` / `not in` membership checks."""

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

    def _contains_str_const_mask(
            self,
            op: Contains,
            needle: MirValue,
            haystack: MirValue,
            hs: str,
    ) -> MirValue:
        """128-bit compile-time ASCII bitmask fast path for 1-char compact-ASCII needle in constant `str`."""

        mir = self._mir
        b = mir.b
        lo_mask = 0
        hi_mask = 0
        for c in hs:
            oc = ord(c)
            if oc < 64:
                lo_mask |= 1 << oc
            elif oc < 128:
                hi_mask |= 1 << (oc - 64)

        home = mir.meet_w
        check_ascii, fast, slow, done = mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont()
        nlen = b.load(b.add(needle, OBJ.unicode_length_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', nlen, 1, ty=Ty.W), check_ascii, slow)
        b.block(check_ascii)
        b.jnz(is_compact_ascii(mir, needle), fast, slow)
        b.block(fast)

        if lo_mask == 0 and hi_mask == 0:
            b.store(MirConst(1 if op.negate else 0), home, ty=Ty.W)
            b.jmp(done)
        else:
            ch = b.load(b.add(needle, OBJ.ascii_object_size), ty=Ty.W, op='loadub')
            if hi_mask == 0:
                in_lo = mir.cont()
                b.store(MirConst(1 if op.negate else 0), home, ty=Ty.W)
                b.jnz(b.cmp('cultw', ch, 64, ty=Ty.W), in_lo, done)
                b.block(in_lo)
                bit = b.and_(b.shr(b.copy(i64(lo_mask)), ch), 1)
                b.store(b.cmp('ceql' if op.negate else 'cnel', bit, 0, ty=Ty.W), home, ty=Ty.W)
                b.jmp(done)
            elif lo_mask == 0:
                in_hi = mir.cont()
                b.store(MirConst(1 if op.negate else 0), home, ty=Ty.W)
                b.jnz(b.cmp('cugew', ch, 64, ty=Ty.W), in_hi, done)
                b.block(in_hi)
                bit = b.and_(b.shr(b.copy(i64(hi_mask)), b.sub(ch, 64, ty=Ty.W)), 1)
                b.store(b.cmp('ceql' if op.negate else 'cnel', bit, 0, ty=Ty.W), home, ty=Ty.W)
                b.jmp(done)
            else:
                in_lo, in_hi = mir.cont(), mir.cont()
                b.jnz(b.cmp('cultw', ch, 64, ty=Ty.W), in_lo, in_hi)
                b.block(in_lo)
                bit_lo = b.and_(b.shr(b.copy(i64(lo_mask)), ch), 1)
                b.store(b.cmp('ceql' if op.negate else 'cnel', bit_lo, 0, ty=Ty.W), home, ty=Ty.W)
                b.jmp(done)
                b.block(in_hi)
                bit_hi = b.and_(b.shr(b.copy(i64(hi_mask)), b.sub(ch, 64, ty=Ty.W)), 1)
                b.store(b.cmp('ceql' if op.negate else 'cnel', bit_hi, 0, ty=Ty.W), home, ty=Ty.W)
                b.jmp(done)

        b.block(slow, cold=True)
        rc = check.not_none(b.call(self._assets.helper('ll_contains_str'), [(Ty.L, haystack), (Ty.L, needle)], ty=Ty.W))
        b.store(b.cmp('ceqw' if op.negate else 'cnew', rc, 0, ty=Ty.W), home, ty=Ty.W)
        b.jmp(done)
        b.block(done)
        return b.load(home, ty=Ty.W)

    def _contains_frozenset_ascii_mask(
            self,
            op: Contains,
            needle_v: Value,
            needle: MirValue,
            haystack: MirValue,
            ascii_fsets: list[tuple[frozenset[str], int, int]],
    ) -> MirValue:
        """128-bit compile-time ASCII bitmask for constant (or Phi of constant) frozenset(s) of 1-char ASCII strings."""

        mir = self._mir
        b = mir.b
        home = mir.meet_w
        src_needle = needle_v.args[0] if isinstance(needle_v, Dup) else needle_v
        known_len1_str = isinstance(src_needle, Item) and src_needle.kind is str
        check_ascii, fast, done = mir.cont(), mir.cont(), mir.cont()
        b.store(MirConst(1 if op.negate else 0), home, ty=Ty.W)

        if known_len1_str:
            b.jmp(check_ascii)
        else:
            check_len = mir.cont()
            if op.key_type is str or needle_v.type is str:
                b.jmp(check_len)
            else:
                slow = mir.cont(cold=True)
                ntp = b.load(b.add(needle, OBJ.ob_type_offset), ty=Ty.L)
                b.jnz(b.cmp('ceql', ntp, OBJ.unicode_type_addr, ty=Ty.W), check_len, slow)
                b.block(slow, cold=True)
                rc_s = check.not_none(b.call(
                    self._assets.helper('PySet_Contains'),
                    [(Ty.L, haystack), (Ty.L, needle)],
                    ty=Ty.W,
                ))
                b.store(b.cmp('ceqw' if op.negate else 'cnew', rc_s, 0, ty=Ty.W), home, ty=Ty.W)
                b.jmp(done)

            b.block(check_len)
            nlen = b.load(b.add(needle, OBJ.unicode_length_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', nlen, 1, ty=Ty.W), check_ascii, done)

        b.block(check_ascii)
        b.jnz(is_compact_ascii(mir, needle), fast, done)
        b.block(fast)

        any_lo = any(m[1] != 0 for m in ascii_fsets)
        any_hi = any(m[2] != 0 for m in ascii_fsets)
        if not any_lo and not any_hi:
            b.jmp(done)
        else:
            ch = b.load(b.add(needle, OBJ.ascii_object_size), ty=Ty.W, op='loadub')

            def _emit_half_mask(is_hi: bool) -> None:
                half_masks = [(fs_o, hi_m if is_hi else lo_m) for fs_o, lo_m, hi_m in ascii_fsets]
                uniq_m = {m for _, m in half_masks}
                if len(uniq_m) == 1:
                    m0 = half_masks[0][1]
                    if m0 == 0:
                        b.jmp(done)
                        return
                    if m0 & (m0 - 1) == 0:
                        target_ch = (64 if is_hi else 0) + m0.bit_length() - 1
                        b.store(b.cmp('cnew' if op.negate else 'ceqw', ch, target_ch, ty=Ty.W), home, ty=Ty.W)
                        b.jmp(done)
                        return
                    shift_s = b.sub(ch, 64, ty=Ty.W) if is_hi else ch
                    bit_s = b.and_(b.shr(b.copy(i64(m0)), shift_s), 1)
                    b.store(b.cmp('ceql' if op.negate else 'cnel', bit_s, 0, ty=Ty.W), home, ty=Ty.W)
                    b.jmp(done)
                    return

                shift_p = b.sub(ch, 64, ty=Ty.W) if is_hi else ch
                mask_in: list[tuple[str, MirValue]] = []
                test_lbl = mir.cont()
                for idx_f, (fs_obj, m_val) in enumerate(half_masks):
                    if idx_f < len(half_masks) - 1:
                        hit_l, nxt_l = mir.cont(), mir.cont()
                        b.jnz(b.cmp('ceql', haystack, b.copy(id(fs_obj)), ty=Ty.W), hit_l, nxt_l)
                        b.block(hit_l)
                        mask_in.append((hit_l, b.copy(i64(m_val))))
                        b.jmp(test_lbl)
                        b.block(nxt_l)
                    else:
                        cur_l = check.not_none(b.cur_block).label
                        mask_in.append((cur_l, b.copy(i64(m_val))))
                        b.jmp(test_lbl)
                b.block(test_lbl)
                sel_m = b.tmp()
                b.emit(MirPhi(sel_m, Ty.L, tuple(mask_in)))
                bit_p = b.and_(b.shr(sel_m, shift_p), 1)
                b.store(b.cmp('ceql' if op.negate else 'cnel', bit_p, 0, ty=Ty.W), home, ty=Ty.W)
                b.jmp(done)

            if not any_hi:
                in_lo = mir.cont()
                b.jnz(b.cmp('cultw', ch, 64, ty=Ty.W), in_lo, done)
                b.block(in_lo)
                _emit_half_mask(False)
            elif not any_lo:
                in_hi = mir.cont()
                b.jnz(b.cmp('cugew', ch, 64, ty=Ty.W), in_hi, done)
                b.block(in_hi)
                _emit_half_mask(True)
            else:
                in_lo, in_hi = mir.cont(), mir.cont()
                b.jnz(b.cmp('cultw', ch, 64, ty=Ty.W), in_lo, in_hi)
                b.block(in_lo)
                _emit_half_mask(False)
                b.block(in_hi)
                _emit_half_mask(True)

        b.block(done)
        return b.load(home, ty=Ty.W)

    def _contains_set(
            self,
            op: Contains,
            needle_v: Value,
            needle: MirValue,
            haystack: MirValue,
            haystack_v: Value,
    ) -> MirValue:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        if op.kind is frozenset:
            ascii_fsets = _collect_ascii_frozensets(haystack_v)
            if ascii_fsets is not None:
                return self._contains_frozenset_ascii_mask(op, needle_v, needle, haystack, ascii_fsets)

        kh_s = const_key_hash(mir, needle_v)
        ktp_s = type(needle_v.obj) if isinstance(needle_v, Const) else (op.key_type or needle_v.type)

        if (
            mir.inline_fast and
            (ih_s := inline_dict_hash(mir, needle_v, needle, op.key_type)) is not None and
            (ih_s[1] or ih_s[2])
        ):
            h_v, is_str_s, _ = ih_s
            probe_fn = _ll_set_probe0_str_inline if is_str_s else _ll_set_probe0_int_inline
            fast_rc = check.not_none(mir.emit_ll(
                probe_fn,
                [
                    (haystack, LL_MTYPES['ptr']),
                    (needle, LL_MTYPES['ptr']),
                    (h_v, LL_MTYPES['i64']),
                    (MirConst(1 if op.kind is frozenset else 0), LL_MTYPES['i32']),
                    (mir.tid, LL_MTYPES['u64']),
                ],
                syms={'PyMutex_Unlock': assets.address('PyMutex_Unlock')},
            ))
            fast_blk = check.not_none(b.cur_block).label
            done_p, slow_p = mir.cont(), mir.cont(cold=True)
            b.jnz(b.cmp('csgew', fast_rc, 0, ty=Ty.W), done_p, slow_p)
            b.block(slow_p, cold=True)
            slow_rc = call_keyed_helper(
                mir,
                assets,
                'll_set_probe_pure',
                haystack,
                needle_v,
                needle,
                op.key_type,
                ty=Ty.W,
                kh=kh_s,
            )
            guards.must(b.cmp('csgew', slow_rc, 0, ty=Ty.W), check.not_none(op.state))
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done_p)
            b.block(done_p)
            rc = b.tmp()
            b.emit(MirPhi(rc, Ty.W, ((fast_blk, fast_rc), (slow_blk, slow_rc))))
            return b.cmp('ceqw' if op.negate else 'cnew', rc, 0, ty=Ty.W)

        if type_in(ktp_s, SCALAR_PURE_KEYS):
            home_s = mir.meet_w
            probe_s, done_s = mir.cont(), mir.cont()
            b.store(MirConst(1 if op.negate else 0), home_s, ty=Ty.W)
            used_s = b.load(b.add(haystack, OBJ.set_used_offset), ty=Ty.L, atomic='relaxed')
            b.jnz(b.cmp('cnel', used_s, 0, ty=Ty.W), probe_s, done_s)
            b.block(probe_s)
            rc_p = call_keyed_helper(
                mir,
                assets,
                'll_set_probe_pure',
                haystack,
                needle_v,
                needle,
                op.key_type,
                ty=Ty.W,
                kh=kh_s,
            )
            guards.must(b.cmp('csgew', rc_p, 0, ty=Ty.W), check.not_none(op.state))
            b.store(b.cmp('ceqw' if op.negate else 'cnew', rc_p, 0, ty=Ty.W), home_s, ty=Ty.W)
            b.jmp(done_s)
            b.block(done_s)
            return b.load(home_s, ty=Ty.W)

        rc_u = call_keyed_helper(
            mir,
            assets,
            'll_set_probe_pure',
            haystack,
            needle_v,
            needle,
            op.key_type,
            ty=Ty.W,
            kh=kh_s,
        )
        guards.must(b.cmp('csgew', rc_u, 0, ty=Ty.W), check.not_none(op.state))
        return b.cmp('ceqw' if op.negate else 'cnew', rc_u, 0, ty=Ty.W)

    def _contains_dict(
            self,
            op: Contains,
            needle_v: Value,
            needle: MirValue,
            haystack: MirValue,
    ) -> MirValue:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        kh = const_key_hash(mir, needle_v)
        if mir.inline_fast and (ih := inline_dict_hash(mir, needle_v, needle, op.key_type)) is not None:
            fast_rc = emit_dict_probe0_contains(mir, check.not_none(op.kind), haystack, needle, *ih)
            fast_blk = check.not_none(b.cur_block).label
            done, slow = mir.cont(), mir.cont(cold=True)
            b.jnz(b.cmp('csgew', fast_rc, 0, ty=Ty.W), done, slow)
            b.block(slow, cold=True)
            slow_rc = call_keyed_helper(
                mir,
                assets,
                'll_contains_dict_exact',
                haystack,
                needle_v,
                needle,
                op.key_type,
                ty=Ty.W,
                kh=kh,
            )
            guards.must(b.cmp('csgew', slow_rc, 0, ty=Ty.W), check.not_none(op.state))
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            rc = b.tmp()
            b.emit(MirPhi(rc, Ty.W, ((fast_blk, fast_rc), (slow_blk, slow_rc))))
            return b.cmp('ceqw' if op.negate else 'cnew', rc, 0, ty=Ty.W)

        rc = call_keyed_helper(
            mir,
            assets,
            'll_contains_dict_exact',
            haystack,
            needle_v,
            needle,
            op.key_type,
            ty=Ty.W,
            kh=kh,
        )
        guards.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))
        return b.cmp('ceqw' if op.negate else 'cnew', rc, 0, ty=Ty.W)

    def contains(self, op: Contains) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        needle_v, haystack_v = op.args[0], op.args[1]
        needle, haystack = mir.obj(needle_v), mir.obj(haystack_v)

        if op.kind is str:
            if isinstance(haystack_v, Const) and type(haystack_v.obj) is str:
                return self._contains_str_const_mask(op, needle, haystack, haystack_v.obj)
            rc = check.not_none(b.call(assets.helper('ll_contains_str'), [(Ty.L, haystack), (Ty.L, needle)], ty=Ty.W))
            return b.cmp('ceqw' if op.negate else 'cnew', rc, 0, ty=Ty.W)

        if op.kind is set or op.kind is frozenset:
            return self._contains_set(op, needle_v, needle, haystack, haystack_v)

        if op.kind is list:
            rc = check.not_none(b.call(
                assets.helper('ll_contains_list_pure'),
                [(Ty.L, haystack), (Ty.L, needle), (Ty.L, mir.tid)],
                ty=Ty.W,
            ))
            guards.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))
            return b.cmp('ceqw' if op.negate else 'cnew', rc, 0, ty=Ty.W)

        if op.kind is dict or op.kind is frozendict:
            return self._contains_dict(op, needle_v, needle, haystack)

        check.state(op.kind is None)
        rc = check.not_none(b.call(
            assets.helper('ll_contains_pure'),
            [(Ty.L, haystack), (Ty.L, needle), (Ty.L, mir.tid)],
            ty=Ty.W,
        ))
        guards.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))
        return b.cmp('ceqw' if op.negate else 'cnew', rc, 0, ty=Ty.W)

    def contains_list_int(self, op: ContainsListInt) -> MirValue | None:
        mir = self._mir
        b = mir.b
        rc = check.not_none(b.call(
            self._assets.helper('ll_contains_list_int'),
            [(Ty.L, mir.obj(op.args[1])), (Ty.L, mir.val(op.args[0])), (Ty.L, mir.tid)],
            ty=Ty.W,
        ))
        self._guards.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))
        return b.cmp('ceqw' if op.negate else 'cnew', rc, 0, ty=Ty.W)

    def contains_set_int(self, op: ContainsSetInt) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        haystack = mir.obj(op.args[1])
        k = mir.val(op.args[0])
        if mir.inline_fast:
            fast_rc = check.not_none(mir.emit_ll(
                _ll_set_probe0_i64_inline,
                [
                    (haystack, LL_MTYPES['ptr']),
                    (k, LL_MTYPES['i64']),
                    (MirConst(1 if op.frozen else 0), LL_MTYPES['i32']),
                    (mir.tid, LL_MTYPES['u64']),
                ],
                syms={'PyMutex_Unlock': assets.address('PyMutex_Unlock')},
            ))
            fast_blk = check.not_none(b.cur_block).label
            done, slow = mir.cont(), mir.cont(cold=True)
            b.jnz(b.cmp('csgew', fast_rc, 0, ty=Ty.W), done, slow)
            b.block(slow, cold=True)
            slow_rc = check.not_none(b.call(
                assets.helper('ll_contains_set_int'),
                [(Ty.L, haystack), (Ty.L, k), (Ty.L, mir.tid)],
                ty=Ty.W,
            ))
            guards.must(b.cmp('csgew', slow_rc, 0, ty=Ty.W), check.not_none(op.state))
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            rc = b.tmp()
            b.emit(MirPhi(rc, Ty.W, ((fast_blk, fast_rc), (slow_blk, slow_rc))))
        else:
            rc = check.not_none(b.call(
                assets.helper('ll_contains_set_int'),
                [(Ty.L, haystack), (Ty.L, k), (Ty.L, mir.tid)],
                ty=Ty.W,
            ))
            guards.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))

        return b.cmp('ceqw' if op.negate else 'cnew', rc, 0, ty=Ty.W)

    def contains_dict_int(self, op: ContainsDictInt) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        haystack = mir.obj(op.args[1])
        k = mir.val(op.args[0])
        dict_cls: type = frozendict if op.frozen else dict
        if mir.inline_fast:
            fast_rc = check.not_none(mir.emit_ll(
                _ll_dict_probe0_i64_contains_inline,
                [(haystack, LL_MTYPES['ptr']), (k, LL_MTYPES['i64']), (mir.tid, LL_MTYPES['u64'])],
                exact=exact(dict_obj=dict_cls),
            ))
            fast_blk = check.not_none(b.cur_block).label
            done, slow = mir.cont(), mir.cont(cold=True)
            b.jnz(b.cmp('csgew', fast_rc, 0, ty=Ty.W), done, slow)
            b.block(slow, cold=True)
            slow_rc = check.not_none(b.call(
                assets.helper('ll_contains_dict_int'),
                [(Ty.L, haystack), (Ty.L, k), (Ty.L, mir.tid)],
                ty=Ty.W,
            ))
            guards.must(b.cmp('csgew', slow_rc, 0, ty=Ty.W), check.not_none(op.state))
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            rc = b.tmp()
            b.emit(MirPhi(rc, Ty.W, ((fast_blk, fast_rc), (slow_blk, slow_rc))))
        else:
            rc = check.not_none(b.call(
                assets.helper('ll_contains_dict_int'),
                [(Ty.L, haystack), (Ty.L, k), (Ty.L, mir.tid)],
                ty=Ty.W,
            ))
            guards.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))

        return b.cmp('ceqw' if op.negate else 'cnew', rc, 0, ty=Ty.W)


##


@lowers(Contains)
def _contains(lo: LowerRuleCtx, op: Contains) -> MirValue | None:
    return lo.builtins.contains.contains(op)


@lowers(ContainsListInt)
def _contains_list_int(lo: LowerRuleCtx, op: ContainsListInt) -> MirValue | None:
    return lo.builtins.contains.contains_list_int(op)


@lowers(ContainsSetInt)
def _contains_set_int(lo: LowerRuleCtx, op: ContainsSetInt) -> MirValue | None:
    return lo.builtins.contains.contains_set_int(op)


@lowers(ContainsDictInt)
def _contains_dict_int(lo: LowerRuleCtx, op: ContainsDictInt) -> MirValue | None:
    return lo.builtins.contains.contains_dict_int(op)
