"""
A small ergonomic builder over the MIR nodes: fresh-temp allocation and current-block tracking so lowering code reads
imperatively (``b.load(addr)``, ``b.call(fn, [...])``) while still producing the plain node hierarchy.
"""
import typing as ta

from ..utils.arena import Arena
from .nodes import Add
from .nodes import Alloc
from .nodes import And
from .nodes import Arg
from .nodes import Block
from .nodes import Call
from .nodes import CasB
from .nodes import Cmp
from .nodes import ColdCall
from .nodes import ColdExit
from .nodes import Comment
from .nodes import Const
from .nodes import Conv
from .nodes import Copy
from .nodes import Div
from .nodes import Function
from .nodes import Inst
from .nodes import Jmp
from .nodes import Jnz
from .nodes import Load
from .nodes import Mul
from .nodes import Or
from .nodes import Param
from .nodes import Rem
from .nodes import Ret
from .nodes import RetAddr
from .nodes import Sar
from .nodes import Shl
from .nodes import Shr
from .nodes import Store
from .nodes import Sub
from .nodes import Temp
from .nodes import Term
from .nodes import Ty
from .nodes import Udiv
from .nodes import Urem
from .nodes import Value
from .nodes import Xor


##


def as_value(x: Value | int) -> Value:
    return Const(x) if isinstance(x, int) else x


class FunctionBuilder:
    def __init__(self, name: str, *, ret: Ty | None, params: list[tuple[Ty, str]]) -> None:
        super().__init__()

        arena = Arena()
        self._arena = arena
        self._params = {n: arena.alloc(Temp, n) for _, n in params}
        self._fn = Function(name, ret, [arena.alloc(Param, ty, self._params[n]) for ty, n in params], arena=arena)
        self._n = 0
        self._cur: Block | None = None
        self._cold_labels: set[str] = set()
        # the heading every block opened from here on starts with (Comment.heading) - nothing unless comments are on
        self._block_note: str | None = None
        self._headings = 0
        # whether the blocks opened from now on belong to a loop's body (Block.loop, docs/56): set by the producer
        self.in_loop = False

    @property
    def arena(self) -> Arena:
        return self._arena

    def _as_value(self, x: Value | int) -> Value:
        return self._arena.alloc(Const, x) if isinstance(x, int) else x

    @property
    def fn(self) -> Function:
        return self._fn

    @property
    def cur_block(self) -> Block | None:
        return self._cur

    def param(self, name: str) -> Temp:
        return self._params[name]

    def tmp(self) -> Temp:
        self._n += 1
        return self._arena.alloc(Temp, f't{self._n}')

    def block(self, label: str, *, cold: bool = False) -> Block:
        b = self._arena.alloc(Block, label, cold=cold or label in self._cold_labels, loop=self.in_loop)
        self._fn.blocks.append(b)
        self._cur = b
        if self._block_note is not None:
            self._emit(self._arena.alloc(Comment, self._block_note, heading=True))
        return b

    def mark_cold(self, label: str) -> None:
        # the block opened later under this label is cold (docs/54): laid out after the hot blocks
        self._cold_labels.add(label)

    @property
    def cur_cold(self) -> bool:
        return self._cur is not None and self._cur.cold

    def _emit(self, inst: Inst) -> None:
        if self._cur is None:
            raise RuntimeError('no current block')
        if self._cur.term is not None:
            raise RuntimeError(f'block @{self._cur.label} already ends in {type(self._cur.term).__name__}')
        self._cur.insts.append(inst)

    def emit(self, inst: Inst) -> None:
        """Append an already-built instruction (e.g. a Macro) to the current block."""

        self._emit(inst)

    def comment(self, text: str) -> None:
        """A diagnostic note (docs/47) - only when the function was built with comments on; nothing otherwise."""

        if self._fn.meta.get('comments'):
            self._emit(self._arena.alloc(Comment, text))

    def heading(self, text: str, *, here: bool = True) -> None:
        """
        What the code from here on is part of (Comment.heading; nothing unless comments are on): a note `text #n` -
        numbered, so two of a kind in a row are told apart - at the top of each block opened under it and, with
        `here`, at this point of the current one.
        """

        if not self._fn.meta.get('comments'):
            return
        self._headings += 1
        self._block_note = f'{text} #{self._headings}'
        if here:
            self._emit(self._arena.alloc(Comment, self._block_note, heading=True))

    # value-producing instructions return their result temp

    def copy(self, src: Value | int, *, ty: Ty = Ty.L) -> Temp:
        d = self.tmp()
        self._emit(self._arena.alloc(Copy, d, ty, self._as_value(src)))
        return d

    def add(self, lhs: Value | int, rhs: Value | int, *, ty: Ty = Ty.L) -> Temp:
        d = self.tmp()
        self._emit(self._arena.alloc(Add, d, ty, self._as_value(lhs), self._as_value(rhs)))
        return d

    def sub(self, lhs: Value | int, rhs: Value | int, *, ty: Ty = Ty.L) -> Temp:
        d = self.tmp()
        self._emit(self._arena.alloc(Sub, d, ty, self._as_value(lhs), self._as_value(rhs)))
        return d

    def mul(self, lhs: Value | int, rhs: Value | int, *, ty: Ty = Ty.L) -> Temp:
        d = self.tmp()
        self._emit(self._arena.alloc(Mul, d, ty, self._as_value(lhs), self._as_value(rhs)))
        return d

    def div(self, lhs: Value | int, rhs: Value | int, *, ty: Ty = Ty.L) -> Temp:
        d = self.tmp()
        self._emit(self._arena.alloc(Div, d, ty, self._as_value(lhs), self._as_value(rhs)))
        return d

    def udiv(self, lhs: Value | int, rhs: Value | int, *, ty: Ty = Ty.L) -> Temp:
        d = self.tmp()
        self._emit(self._arena.alloc(Udiv, d, ty, self._as_value(lhs), self._as_value(rhs)))
        return d

    def rem(self, lhs: Value | int, rhs: Value | int, *, ty: Ty = Ty.L) -> Temp:
        d = self.tmp()
        self._emit(self._arena.alloc(Rem, d, ty, self._as_value(lhs), self._as_value(rhs)))
        return d

    def urem(self, lhs: Value | int, rhs: Value | int, *, ty: Ty = Ty.L) -> Temp:
        d = self.tmp()
        self._emit(self._arena.alloc(Urem, d, ty, self._as_value(lhs), self._as_value(rhs)))
        return d

    def and_(self, lhs: Value | int, rhs: Value | int, *, ty: Ty = Ty.L) -> Temp:
        d = self.tmp()
        self._emit(self._arena.alloc(And, d, ty, self._as_value(lhs), self._as_value(rhs)))
        return d

    def or_(self, lhs: Value | int, rhs: Value | int, *, ty: Ty = Ty.L) -> Temp:
        d = self.tmp()
        self._emit(self._arena.alloc(Or, d, ty, self._as_value(lhs), self._as_value(rhs)))
        return d

    def xor(self, lhs: Value | int, rhs: Value | int, *, ty: Ty = Ty.L) -> Temp:
        d = self.tmp()
        self._emit(self._arena.alloc(Xor, d, ty, self._as_value(lhs), self._as_value(rhs)))
        return d

    def shl(self, lhs: Value | int, rhs: Value | int, *, ty: Ty = Ty.L) -> Temp:
        d = self.tmp()
        self._emit(self._arena.alloc(Shl, d, ty, self._as_value(lhs), self._as_value(rhs)))
        return d

    def sar(self, lhs: Value | int, rhs: Value | int, *, ty: Ty = Ty.L) -> Temp:
        d = self.tmp()
        self._emit(self._arena.alloc(Sar, d, ty, self._as_value(lhs), self._as_value(rhs)))
        return d

    def shr(self, lhs: Value | int, rhs: Value | int, *, ty: Ty = Ty.L) -> Temp:
        d = self.tmp()
        self._emit(self._arena.alloc(Shr, d, ty, self._as_value(lhs), self._as_value(rhs)))
        return d

    def cmp(self, op: str, lhs: Value | int, rhs: Value | int, *, ty: Ty = Ty.L) -> Temp:
        # op is a full QBE compare mnemonic (operand width baked in): 'cnew'/'ceqw'/'ceql'/'csltw'/... ; ty is the 0/1
        # result width. e.g. cmp('csltw', x, 0) -> 1 if word x < 0; cmp('ceql', a, b) -> 1 if the pointers are equal.
        d = self.tmp()
        self._emit(self._arena.alloc(Cmp, d, ty, op, self._as_value(lhs), self._as_value(rhs)))
        return d

    def load(
            self,
            addr: Value | int,
            *,
            ty: Ty = Ty.L,
            op: str | None = None,
            atomic: ta.Literal['relaxed', 'acquire'] | None = None,
    ) -> Temp:
        d = self.tmp()
        self._emit(self._arena.alloc(Load, d, ty, self._as_value(addr), op, atomic))
        return d

    def load_u32(
            self,
            addr: Value | int,
            *,
            atomic: ta.Literal['relaxed', 'acquire'] | None = None,
    ) -> Temp:
        # a 32-bit unsigned load zero-extended into a 64-bit temp (QBE loaduw): unbox a PyLong digit without the 4-byte
        # over-read a full `loadl` would do at a single-digit int's tail.
        return self.load(addr, ty=Ty.L, op='loaduw', atomic=atomic)

    def store(
            self,
            val: Value | int,
            addr: Value | int,
            *,
            ty: Ty = Ty.L,
            op: str | None = None,
            atomic: ta.Literal['relaxed', 'release'] | None = None,
    ) -> None:
        self._emit(self._arena.alloc(Store, ty, self._as_value(val), self._as_value(addr), op, atomic))

    def retaddr(self) -> Temp:
        d = self.tmp()
        self._emit(self._arena.alloc(RetAddr, d))
        return d

    def casb(self, addr: Value | int, expected: int, desired: int) -> Temp:
        d = self.tmp()
        self._emit(self._arena.alloc(
            CasB, d, self._as_value(addr), self._arena.alloc(Const, ((desired & 0xFF) << 8) | (expected & 0xFF)),
        ))
        return d

    def sltof(self, src: Value | int) -> Temp:
        # signed 64-bit int -> IEEE double (QBE sltof). For a mixed int-OP-float that coerces its integer operand.
        d = self.tmp()
        self._emit(self._arena.alloc(Conv, d, Ty.D, 'sltof', self._as_value(src)))
        return d

    def dtosi(self, src: Value) -> Temp:
        # IEEE double -> signed 64-bit int truncating toward zero (amd64 cvttsd2si, arm64 fcvtzs).
        d = self.tmp()
        self._emit(self._arena.alloc(Conv, d, Ty.L, 'dtosi', self._as_value(src)))
        return d

    def exts(self, src: Value) -> Temp:
        # IEEE single -> double (amd64 cvtss2sd, arm64 fcvt).
        d = self.tmp()
        self._emit(self._arena.alloc(Conv, d, Ty.D, 'exts', self._as_value(src)))
        return d

    def truncd(self, src: Value) -> Temp:
        # IEEE double -> single (amd64 cvtsd2ss, arm64 fcvt).
        d = self.tmp()
        self._emit(self._arena.alloc(Conv, d, Ty.S, 'truncd', self._as_value(src)))
        return d

    def sqrtd(self, src: Value) -> Temp:
        # IEEE double square root (amd64 sqrtsd, arm64 fsqrt).
        d = self.tmp()
        self._emit(self._arena.alloc(Conv, d, Ty.D, 'sqrtd', self._as_value(src)))
        return d

    def bits(self, src: Value) -> Temp:
        # an IEEE double's bit pattern as a 64-bit int (QBE cast) - for testing it without a float constant, which
        # would need a data section the jitted code cannot carry
        d = self.tmp()
        self._emit(self._arena.alloc(Conv, d, Ty.L, 'cast', src))
        return d

    def from_bits(self, src: Value) -> Temp:
        # a 64-bit integer bit pattern as an IEEE double (QBE cast) - e.g. sign-bit flip for relocation-free negation
        d = self.tmp()
        self._emit(self._arena.alloc(Conv, d, Ty.D, 'cast', src))
        return d

    def bits32(self, src: Value) -> Temp:
        # an IEEE single's bit pattern as a 32-bit int (QBE cast)
        d = self.tmp()
        self._emit(self._arena.alloc(Conv, d, Ty.W, 'cast', src))
        return d

    def from_bits32(self, src: Value) -> Temp:
        # a 32-bit integer bit pattern as an IEEE single (QBE cast)
        d = self.tmp()
        self._emit(self._arena.alloc(Conv, d, Ty.S, 'cast', src))
        return d

    def extuw(self, src: Value | int) -> Temp:
        # zero-extend a 32-bit word (`Ty.W`, e.g. Rep.BOOL 0/1) to a 64-bit integer (`Ty.L`, QBE extuw)
        d = self.tmp()
        self._emit(self._arena.alloc(Conv, d, Ty.L, 'extuw', self._as_value(src)))
        return d

    def alloc8(self, size: int = 8) -> Temp:
        # stack-allocate `size` bytes (8-aligned); returns a pointer temp. Emit only into the start block (QBE rule).
        d = self.tmp()
        self._emit(self._arena.alloc(Alloc, d, size))
        return d

    def call(
            self,
            fn: Value | int,
            args: ta.Sequence[tuple[Ty, Value | int]],
            *,
            ty: Ty | None = Ty.L,
    ) -> Temp | None:
        d = self.tmp() if ty is not None else None
        a = self._arena
        self._emit(a.alloc(
            Call, d, ty, self._as_value(fn), tuple(a.alloc(Arg, t, self._as_value(v)) for t, v in args),
        ))
        return d

    def cold_call(
            self,
            site_id: int,
            handler: int,
            ctx: int,
            vals: ta.Sequence[Value | int],
            *,
            has_result: bool = True,
            handler_sym: str | None = None,
            handler_off: int = 0,
            handler_indirect: bool = False,
            ctx_sym: str | None = None,
            ctx_off: int = 0,
            ctx_indirect: bool = False,
    ) -> Temp | None:
        d = self.tmp() if has_result else None
        self._emit(self._arena.alloc(
            ColdCall,
            d,
            site_id,
            handler,
            ctx,
            tuple(self._as_value(v) for v in vals),
            handler_sym,
            handler_off,
            handler_indirect,
            ctx_sym,
            ctx_off,
            ctx_indirect,
        ))
        return d

    # terminators

    def ret(self, val: Value | int | None = None) -> None:
        self._term(self._arena.alloc(Ret, self._as_value(val) if val is not None else None))

    def cold_exit(
            self,
            site_id: int,
            handler: int,
            ctx: int,
            vals: ta.Sequence[Value | int],
            *,
            handler_sym: str | None = None,
            handler_off: int = 0,
            handler_indirect: bool = False,
            ctx_sym: str | None = None,
            ctx_off: int = 0,
            ctx_indirect: bool = False,
    ) -> None:
        self._term(self._arena.alloc(
            ColdExit,
            site_id,
            handler,
            ctx,
            tuple(self._as_value(v) for v in vals),
            handler_sym,
            handler_off,
            handler_indirect,
            ctx_sym,
            ctx_off,
            ctx_indirect,
        ))

    def jmp(self, target: str) -> None:
        self._term(self._arena.alloc(Jmp, target))

    def jnz(self, cond: Value | int, if_true: str, if_false: str) -> None:
        self._term(self._arena.alloc(Jnz, self._as_value(cond), if_true, if_false))

    def jnz_nonnull(self, ptr: Value, if_nonnull: str, if_null: str) -> None:
        # QBE's jnz tests a *word*: given a long it compares only the low 32 bits with 0, so a valid pointer whose low
        # 32 bits happen to be zero (a 4 GiB-aligned object) would read as NULL. Pointers get a full 64-bit compare.
        self.jnz(self.cmp('cnel', ptr, 0, ty=Ty.W), if_nonnull, if_null)

    def _term(self, term: Term) -> None:
        if self._cur is None:
            raise RuntimeError('no current block')
        if self._cur.term is not None:
            # a second terminator would silently replace the first - a deopt's `ret` by a `jmp` past it, say (docs/48's
            # miscompile). Refusing aborts the compile; the code that was running keeps running.
            raise RuntimeError(f'block @{self._cur.label} already ends in {type(self._cur.term).__name__}')
        self._cur.term = term
