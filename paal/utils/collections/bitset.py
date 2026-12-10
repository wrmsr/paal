"""
Pure-Python, `array.array`-backed bitsets for non-negative integers:

- `BitIntSet`: dense growable 32-bit-word (`array('I')`) bitset; O(1) membership/insert/delete and tight word-level
  bulk operations (`union_update`, `inter_update`, `diff_update`, `ior_sub`, `isdisjoint`, `equal`, `count`).
- `SparseBitIntSet`: hybrid inline 64-bit low range (`_r0` bits `0..31`, `_r1` bits `32..63`) plus sorted parallel
  `array('I')` word-index / word-mask chunks for sparse high integers.
"""
# ruff: noqa: SLF001, SIM110  (same-class slot access & explicit unboxed loops instead of generator expressions)
import array
import typing as ta


##


_EMPTY_U32 = array.array('I')
_U32_MASK = 0xFFFFFFFF


def _grow_words(words: array.array, need_len: int) -> None:
    cur = len(words)
    if need_len <= cur:
        return
    new_len = cur if cur > 0 else 4
    while new_len < need_len:
        new_len <<= 1
    words.extend(array.array('I', [0]) * (new_len - cur))


class BitIntSet:
    """Dense growable bitset over non-negative integers backed by `array('I')` (32-bit unsigned words)."""

    __slots__ = ('_words',)
    __hash__ = None  # type: ignore[assignment]

    def __init__(self, iterable: ta.Iterable[int] | None = None, *, capacity_bits: int = 0) -> None:
        if capacity_bits > 0:
            nwords = (capacity_bits + 31) >> 5
            self._words: array.array[int] = array.array('I', [0]) * nwords
        else:
            self._words = array.array('I')
        if iterable is not None:
            for x in iterable:
                self.add(x)

    def clear(self) -> None:
        words = self._words
        n = len(words)
        for i in range(n):
            words[i] = 0

    def reset_capacity(self, capacity_bits: int) -> None:
        nwords = (capacity_bits + 31) >> 5 if capacity_bits > 0 else 0
        words = self._words
        cur = len(words)
        if nwords > cur:
            words.extend(array.array('I', [0]) * (nwords - cur))
        for i in range(len(words)):
            words[i] = 0

    def copy(self) -> BitIntSet:
        out = BitIntSet()
        out._words = array.array('I', self._words)
        return out

    def copy_from(self, other: BitIntSet) -> None:
        dst = self._words
        src = other._words
        ns = len(src)
        nd = len(dst)
        if ns > nd:
            dst.extend(array.array('I', [0]) * (ns - nd))
            nd = ns
        for i in range(ns):
            dst[i] = src[i]
        for i in range(ns, nd):
            dst[i] = 0

    def add(self, x: int) -> None:
        if x < 0:
            raise ValueError('BitIntSet requires non-negative int', x)
        w = x >> 5
        words = self._words
        if w >= len(words):
            _grow_words(words, w + 1)
        words[w] = (words[w] & _U32_MASK) | (1 << (x & 31))

    def discard(self, x: int) -> None:
        if x < 0:
            return
        w = x >> 5
        words = self._words
        if w < len(words):
            words[w] = (words[w] & _U32_MASK) & (_U32_MASK ^ (1 << (x & 31)))

    def remove(self, x: int) -> None:
        if x < 0:
            raise KeyError(x)
        w = x >> 5
        words = self._words
        if w >= len(words):
            raise KeyError(x)
        bit = 1 << (x & 31)
        old = words[w] & _U32_MASK
        if (old & bit) == 0:
            raise KeyError(x)
        words[w] = old & (_U32_MASK ^ bit)

    def __contains__(self, x: object) -> bool:
        if type(x) is not int:
            return False
        if x < 0:
            return False
        w = x >> 5
        words = self._words
        if w >= len(words):
            return False
        return ((words[w] >> (x & 31)) & 1) != 0

    def has(self, x: int) -> bool:
        if x < 0:
            return False
        w = x >> 5
        words = self._words
        if w >= len(words):
            return False
        return ((words[w] >> (x & 31)) & 1) != 0

    def __len__(self) -> int:
        words = self._words
        n = len(words)
        tot = 0
        for i in range(n):
            tot += (words[i] & _U32_MASK).bit_count()
        return tot

    def __bool__(self) -> bool:
        words = self._words
        n = len(words)
        for i in range(n):
            if words[i] != 0:
                return True
        return False

    def union_update(self, other: BitIntSet) -> None:
        src = other._words
        ns = len(src)
        if ns == 0:
            return
        dst = self._words
        if ns > len(dst):
            _grow_words(dst, ns)
        for i in range(ns):
            dst[i] = (dst[i] & _U32_MASK) | (src[i] & _U32_MASK)

    def inter_update(self, other: BitIntSet) -> None:
        dst = self._words
        src = other._words
        nd = len(dst)
        ns = len(src)
        m = nd if nd < ns else ns
        for i in range(m):
            dst[i] = (dst[i] & _U32_MASK) & (src[i] & _U32_MASK)
        if m < nd:
            for i in range(m, nd):
                dst[i] = 0

    def diff_update(self, other: BitIntSet) -> None:
        dst = self._words
        src = other._words
        nd = len(dst)
        ns = len(src)
        m = nd if nd < ns else ns
        for i in range(m):
            dst[i] = (dst[i] & _U32_MASK) & (_U32_MASK ^ (src[i] & _U32_MASK))

    def ior_sub(self, add_src: BitIntSet, sub_src: BitIntSet) -> None:
        """In-place `self |= (add_src - sub_src)` with zero temporary allocation."""

        sa = add_src._words
        na = len(sa)
        if na == 0:
            return
        sb = sub_src._words
        nb = len(sb)
        dst = self._words
        if na > len(dst):
            _grow_words(dst, na)
        m = na if na < nb else nb
        for i in range(m):
            dst[i] = (dst[i] & _U32_MASK) | ((sa[i] & _U32_MASK) & (_U32_MASK ^ (sb[i] & _U32_MASK)))
        if m < na:
            for i in range(m, na):
                dst[i] = (dst[i] & _U32_MASK) | (sa[i] & _U32_MASK)

    def isdisjoint(self, other: BitIntSet) -> bool:
        a = self._words
        b = other._words
        na = len(a)
        nb = len(b)
        m = na if na < nb else nb
        for i in range(m):
            if (a[i] & b[i]) != 0:
                return False
        return True

    def equal(self, other: BitIntSet) -> bool:
        a = self._words
        b = other._words
        na = len(a)
        nb = len(b)
        m = na if na < nb else nb
        for i in range(m):
            if a[i] != b[i]:
                return False
        if m < na:
            for i in range(m, na):
                if a[i] != 0:
                    return False
        if m < nb:
            for i in range(m, nb):
                if b[i] != 0:
                    return False
        return True

    def __eq__(self, other: object) -> bool:
        if isinstance(other, BitIntSet):
            return self.equal(other)
        return NotImplemented

    def __ior__(self, other: BitIntSet) -> ta.Self:
        self.union_update(other)
        return self

    def __iand__(self, other: BitIntSet) -> ta.Self:
        self.inter_update(other)
        return self

    def __isub__(self, other: BitIntSet) -> ta.Self:
        self.diff_update(other)
        return self

    def pop(self) -> int:
        words = self._words
        n = len(words)
        for i in range(n):
            w = words[i] & _U32_MASK
            if w != 0:
                lsb = w & -w
                words[i] = w ^ lsb
                return (i << 5) | (lsb.bit_length() - 1)
        raise KeyError('pop from an empty BitIntSet')

    def to_list(self, start: int = 0) -> list[int]:
        out: list[int] = []
        words = self._words
        n = len(words)
        if start <= 0:
            i0 = 0
            mask0 = _U32_MASK
        else:
            i0 = start >> 5
            mask0 = (_U32_MASK << (start & 31)) & _U32_MASK
        for i in range(i0, n):
            w = words[i] & _U32_MASK
            if i == i0:
                w &= mask0
            if w == 0:
                continue
            base = i << 5
            while w:
                lsb = w & -w
                out.append(base | (lsb.bit_length() - 1))
                w &= w - 1
        return out

    def __iter__(self) -> ta.Iterator[int]:
        words = self._words
        n = len(words)
        for i in range(n):
            w = words[i] & _U32_MASK
            if w == 0:
                continue
            base = i << 5
            while w:
                lsb = w & -w
                yield base | (lsb.bit_length() - 1)
                w &= w - 1

    def iter_from(self, start: int) -> ta.Iterator[int]:
        words = self._words
        n = len(words)
        if start <= 0:
            i0 = 0
            mask0 = _U32_MASK
        else:
            i0 = start >> 5
            mask0 = (_U32_MASK << (start & 31)) & _U32_MASK
        for i in range(i0, n):
            w = words[i] & _U32_MASK
            if i == i0:
                w &= mask0
            if w == 0:
                continue
            base = i << 5
            while w:
                lsb = w & -w
                yield base | (lsb.bit_length() - 1)
                w &= w - 1

    def __repr__(self) -> str:
        return f'BitIntSet({self.to_list()!r})'


def _bisect_u32(keys: array.array, key: int) -> int:
    lo = 0
    hi = len(keys)
    while lo < hi:
        mid = (lo + hi) >> 1
        if keys[mid] < key:
            lo = mid + 1
        else:
            hi = mid
    return lo


class SparseBitIntSet:
    """
    Sparse bitset over non-negative integers:
    - Bits `0..31` live in `_r0` and bits `32..63` live in `_r1` (zero array touches, always in `[0, 0xFFFFFFFF]`).
    - Higher words (`w = x >> 5 >= 2`) live in sorted parallel `array('I')` arrays `_keys` and `_words` (only
      non-zero words stored).
    """

    __slots__ = (
        '_r0',
        '_r1',
        '_keys',
        '_words',
    )
    __hash__ = None  # type: ignore[assignment]

    def __init__(self, iterable: ta.Iterable[int] | None = None) -> None:
        self._r0: int = 0
        self._r1: int = 0
        self._keys: array.array[int] = array.array('I')
        self._words: array.array[int] = array.array('I')
        if iterable is not None:
            for x in iterable:
                self.add(x)

    def clear(self) -> None:
        self._r0 = 0
        self._r1 = 0
        if len(self._keys) != 0:
            del self._keys[:]
            del self._words[:]

    def copy(self) -> SparseBitIntSet:
        out = SparseBitIntSet()
        out._r0 = self._r0
        out._r1 = self._r1
        if len(self._keys) != 0:
            out._keys = array.array('I', self._keys)
            out._words = array.array('I', self._words)
        return out

    def copy_from(self, other: SparseBitIntSet) -> None:
        self._r0 = other._r0
        self._r1 = other._r1
        sk = other._keys
        sw = other._words
        dk = self._keys
        dw = self._words
        ns = len(sk)
        nd = len(dk)
        if ns == 0:
            if nd != 0:
                del dk[:]
                del dw[:]
            return
        if nd > ns:
            del dk[ns:]
            del dw[ns:]
            nd = ns
        for i in range(nd):
            dk[i] = sk[i]
            dw[i] = sw[i]
        for i in range(nd, ns):
            dk.append(sk[i])
            dw.append(sw[i])

    def add(self, x: int) -> None:
        if x < 0:
            raise ValueError('SparseBitIntSet requires non-negative int', x)
        if x < 32:
            self._r0 = (self._r0 & _U32_MASK) | (1 << x)
            return
        if x < 64:
            self._r1 = (self._r1 & _U32_MASK) | (1 << (x - 32))
            return
        w = x >> 5
        if w > _U32_MASK:
            raise OverflowError('SparseBitIntSet element too large', x)
        bit = 1 << (x & 31)
        keys = self._keys
        words = self._words
        n = len(keys)
        pos = _bisect_u32(keys, w)
        if pos < n and keys[pos] == w:
            words[pos] = (words[pos] & _U32_MASK) | bit
            return
        keys.append(0)
        words.append(0)
        i = n
        while i > pos:
            keys[i] = keys[i - 1]
            words[i] = words[i - 1]
            i -= 1
        keys[pos] = w
        words[pos] = bit

    def discard(self, x: int) -> None:
        if x < 0:
            return
        if x < 32:
            self._r0 = (self._r0 & _U32_MASK) & (_U32_MASK ^ (1 << x))
            return
        if x < 64:
            self._r1 = (self._r1 & _U32_MASK) & (_U32_MASK ^ (1 << (x - 32)))
            return
        w = x >> 5
        if w > _U32_MASK:
            return
        keys = self._keys
        n = len(keys)
        if n == 0:
            return
        pos = _bisect_u32(keys, w)
        if pos >= n or keys[pos] != w:
            return
        words = self._words
        nv = (words[pos] & _U32_MASK) & (_U32_MASK ^ (1 << (x & 31)))
        if nv != 0:
            words[pos] = nv
            return
        last = n - 1
        for i in range(pos, last):
            keys[i] = keys[i + 1]
            words[i] = words[i + 1]
        keys.pop()
        words.pop()

    def remove(self, x: int) -> None:
        if not self.has(x):
            raise KeyError(x)
        self.discard(x)

    def has(self, x: int) -> bool:
        if x < 0:
            return False
        if x < 32:
            return ((self._r0 >> x) & 1) != 0
        if x < 64:
            return ((self._r1 >> (x - 32)) & 1) != 0
        w = x >> 5
        if w > _U32_MASK:
            return False
        keys = self._keys
        n = len(keys)
        if n == 0:
            return False
        pos = _bisect_u32(keys, w)
        if pos >= n or keys[pos] != w:
            return False
        return ((self._words[pos] >> (x & 31)) & 1) != 0

    def __contains__(self, x: object) -> bool:
        if type(x) is not int:
            return False
        return self.has(x)

    def __len__(self) -> int:
        tot = (self._r0 & _U32_MASK).bit_count() + (self._r1 & _U32_MASK).bit_count()
        words = self._words
        n = len(words)
        for i in range(n):
            tot += (words[i] & _U32_MASK).bit_count()
        return tot

    def __bool__(self) -> bool:
        return self._r0 != 0 or self._r1 != 0 or len(self._keys) != 0

    def union_update(self, other: SparseBitIntSet) -> None:
        self._r0 = (self._r0 & _U32_MASK) | (other._r0 & _U32_MASK)
        self._r1 = (self._r1 & _U32_MASK) | (other._r1 & _U32_MASK)
        bk = other._keys
        nb = len(bk)
        if nb == 0:
            return
        ak = self._keys
        aw = self._words
        bw = other._words
        na = len(ak)
        if na == 0:
            self._keys = array.array('I', bk)
            self._words = array.array('I', bw)
            return
        out_k: array.array[int] = array.array('I')
        out_w: array.array[int] = array.array('I')
        ia = 0
        ib = 0
        while ia < na and ib < nb:
            ka = ak[ia]
            kb = bk[ib]
            if ka == kb:
                out_k.append(ka)
                out_w.append((aw[ia] & _U32_MASK) | (bw[ib] & _U32_MASK))
                ia += 1
                ib += 1
            elif ka < kb:
                out_k.append(ka)
                out_w.append(aw[ia])
                ia += 1
            else:
                out_k.append(kb)
                out_w.append(bw[ib])
                ib += 1
        while ia < na:
            out_k.append(ak[ia])
            out_w.append(aw[ia])
            ia += 1
        while ib < nb:
            out_k.append(bk[ib])
            out_w.append(bw[ib])
            ib += 1
        self._keys = out_k
        self._words = out_w

    def inter_update(self, other: SparseBitIntSet) -> None:
        self._r0 = (self._r0 & _U32_MASK) & (other._r0 & _U32_MASK)
        self._r1 = (self._r1 & _U32_MASK) & (other._r1 & _U32_MASK)
        ak = self._keys
        na = len(ak)
        if na == 0:
            return
        bk = other._keys
        nb = len(bk)
        aw = self._words
        if nb == 0:
            del ak[:]
            del aw[:]
            return
        bw = other._words
        ia = 0
        ib = 0
        out = 0
        while ia < na and ib < nb:
            ka = ak[ia]
            kb = bk[ib]
            if ka == kb:
                v = (aw[ia] & _U32_MASK) & (bw[ib] & _U32_MASK)
                if v != 0:
                    ak[out] = ka
                    aw[out] = v
                    out += 1
                ia += 1
                ib += 1
            elif ka < kb:
                ia += 1
            else:
                ib += 1
        if out < na:
            del ak[out:]
            del aw[out:]

    def diff_update(self, other: SparseBitIntSet) -> None:
        self._r0 = (self._r0 & _U32_MASK) & (_U32_MASK ^ (other._r0 & _U32_MASK))
        self._r1 = (self._r1 & _U32_MASK) & (_U32_MASK ^ (other._r1 & _U32_MASK))
        ak = self._keys
        bk = other._keys
        na = len(ak)
        nb = len(bk)
        if na == 0 or nb == 0:
            return
        aw = self._words
        bw = other._words
        ia = 0
        ib = 0
        out = 0
        while ia < na and ib < nb:
            ka = ak[ia]
            kb = bk[ib]
            if ka == kb:
                v = (aw[ia] & _U32_MASK) & (_U32_MASK ^ (bw[ib] & _U32_MASK))
                if v != 0:
                    ak[out] = ka
                    aw[out] = v
                    out += 1
                ia += 1
                ib += 1
            elif ka < kb:
                ak[out] = ka
                aw[out] = aw[ia]
                out += 1
                ia += 1
            else:
                ib += 1
        while ia < na:
            ak[out] = ak[ia]
            aw[out] = aw[ia]
            out += 1
            ia += 1
        if out < na:
            del ak[out:]
            del aw[out:]

    def ior_sub(self, add_src: SparseBitIntSet, sub_src: SparseBitIntSet) -> None:
        self._r0 = (self._r0 & _U32_MASK) | ((add_src._r0 & _U32_MASK) & (_U32_MASK ^ (sub_src._r0 & _U32_MASK)))
        self._r1 = (self._r1 & _U32_MASK) | ((add_src._r1 & _U32_MASK) & (_U32_MASK ^ (sub_src._r1 & _U32_MASK)))
        if len(add_src._keys) == 0:
            return
        tmp = add_src.copy()
        tmp.diff_update(sub_src)
        self.union_update(tmp)

    def isdisjoint(self, other: SparseBitIntSet) -> bool:
        if (self._r0 & other._r0) != 0 or (self._r1 & other._r1) != 0:
            return False
        ak = self._keys
        bk = other._keys
        na = len(ak)
        nb = len(bk)
        if na == 0 or nb == 0:
            return True
        aw = self._words
        bw = other._words
        ia = 0
        ib = 0
        while ia < na and ib < nb:
            ka = ak[ia]
            kb = bk[ib]
            if ka == kb:
                if (aw[ia] & bw[ib]) != 0:
                    return False
                ia += 1
                ib += 1
            elif ka < kb:
                ia += 1
            else:
                ib += 1
        return True

    def equal(self, other: SparseBitIntSet) -> bool:
        if self._r0 != other._r0 or self._r1 != other._r1:
            return False
        ak = self._keys
        bk = other._keys
        na = len(ak)
        if na != len(bk):
            return False
        aw = self._words
        bw = other._words
        for i in range(na):
            if ak[i] != bk[i] or aw[i] != bw[i]:
                return False
        return True

    def __eq__(self, other: object) -> bool:
        if isinstance(other, SparseBitIntSet):
            return self.equal(other)
        return NotImplemented

    def __ior__(self, other: SparseBitIntSet) -> ta.Self:
        self.union_update(other)
        return self

    def __iand__(self, other: SparseBitIntSet) -> ta.Self:
        self.inter_update(other)
        return self

    def __isub__(self, other: SparseBitIntSet) -> ta.Self:
        self.diff_update(other)
        return self

    def pop(self) -> int:
        w0 = self._r0 & _U32_MASK
        if w0 != 0:
            lsb = w0 & -w0
            self._r0 = w0 ^ lsb
            return lsb.bit_length() - 1
        w1 = self._r1 & _U32_MASK
        if w1 != 0:
            lsb = w1 & -w1
            self._r1 = w1 ^ lsb
            return 32 | (lsb.bit_length() - 1)
        keys = self._keys
        if len(keys) == 0:
            raise KeyError('pop from an empty SparseBitIntSet')
        words = self._words
        last = len(keys) - 1
        k = keys[last]
        w = words[last] & _U32_MASK
        lsb = w & -w
        rem = w ^ lsb
        if rem != 0:
            words[last] = rem
        else:
            keys.pop()
            words.pop()
        return (k << 5) | (lsb.bit_length() - 1)

    def to_list(self, start: int = 0) -> list[int]:
        out: list[int] = []
        if start < 32:
            w0 = self._r0 & _U32_MASK
            if start > 0:
                w0 &= (_U32_MASK << start) & _U32_MASK
            while w0:
                lsb = w0 & -w0
                out.append(lsb.bit_length() - 1)
                w0 &= w0 - 1
        if start < 64:
            w1 = self._r1 & _U32_MASK
            if start > 32:
                w1 &= (_U32_MASK << (start - 32)) & _U32_MASK
            while w1:
                lsb = w1 & -w1
                out.append(32 | (lsb.bit_length() - 1))
                w1 &= w1 - 1
        keys = self._keys
        n = len(keys)
        if n == 0:
            return out
        words = self._words
        if start <= 64:
            i0 = 0
            start_w = 0
            mask0 = _U32_MASK
        else:
            start_w = start >> 5
            i0 = _bisect_u32(keys, start_w)
            mask0 = (_U32_MASK << (start & 31)) & _U32_MASK
        for i in range(i0, n):
            k = keys[i]
            w = words[i] & _U32_MASK
            if k == start_w:
                w &= mask0
            if w == 0:
                continue
            base = k << 5
            while w:
                lsb = w & -w
                out.append(base | (lsb.bit_length() - 1))
                w &= w - 1
        return out

    def __iter__(self) -> ta.Iterator[int]:
        w0 = self._r0 & _U32_MASK
        while w0:
            lsb = w0 & -w0
            yield lsb.bit_length() - 1
            w0 &= w0 - 1
        w1 = self._r1 & _U32_MASK
        while w1:
            lsb = w1 & -w1
            yield 32 | (lsb.bit_length() - 1)
            w1 &= w1 - 1
        keys = self._keys
        words = self._words
        n = len(keys)
        for i in range(n):
            base = keys[i] << 5
            w = words[i] & _U32_MASK
            while w:
                lsb = w & -w
                yield base | (lsb.bit_length() - 1)
                w &= w - 1

    def iter_from(self, start: int) -> ta.Iterator[int]:
        if start < 32:
            w0 = self._r0 & _U32_MASK
            if start > 0:
                w0 &= (_U32_MASK << start) & _U32_MASK
            while w0:
                lsb = w0 & -w0
                yield lsb.bit_length() - 1
                w0 &= w0 - 1
        if start < 64:
            w1 = self._r1 & _U32_MASK
            if start > 32:
                w1 &= (_U32_MASK << (start - 32)) & _U32_MASK
            while w1:
                lsb = w1 & -w1
                yield 32 | (lsb.bit_length() - 1)
                w1 &= w1 - 1
        keys = self._keys
        n = len(keys)
        if n == 0:
            return
        words = self._words
        if start <= 64:
            i0 = 0
            start_w = 0
            mask0 = _U32_MASK
        else:
            start_w = start >> 5
            i0 = _bisect_u32(keys, start_w)
            mask0 = (_U32_MASK << (start & 31)) & _U32_MASK
        for i in range(i0, n):
            k = keys[i]
            w = words[i] & _U32_MASK
            if k == start_w:
                w &= mask0
            if w == 0:
                continue
            base = k << 5
            while w:
                lsb = w & -w
                yield base | (lsb.bit_length() - 1)
                w &= w - 1

    def __repr__(self) -> str:
        return f'SparseBitIntSet({self.to_list()!r})'
