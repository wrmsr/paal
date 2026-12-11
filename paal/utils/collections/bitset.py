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
_ZERO4 = bytes(16)
_ZERO8 = bytes(32)
_ZERO16 = bytes(64)
_U32_MASK = 0xFFFFFFFF


def _alloc_u32(cap: int) -> array.array[int]:
    if cap <= 4:
        return array.array('I', _ZERO4)
    if cap <= 8:
        return array.array('I', _ZERO8)
    if cap <= 16:
        return array.array('I', _ZERO16)
    return array.array('I', bytes(cap << 2))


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


def _sparse_grow_insert(s: SparseBitIntSet, pos: int, w: int, val: int) -> None:
    keys = s._keys
    words = s._words
    n = s._n
    ncap = n << 1
    nk = _alloc_u32(ncap)
    nw = _alloc_u32(ncap)
    for i in range(pos):
        nk[i] = keys[i]
        nw[i] = words[i]
    nk[pos] = w
    nw[pos] = val
    for i in range(pos, n):
        nk[i + 1] = keys[i]
        nw[i + 1] = words[i]
    s._keys = nk
    s._words = nw
    s._n = n + 1


def _sparse_union_grow_tail(
        s: SparseBitIntSet,
        bk: array.array[int],
        bw: array.array[int],
        ib: int,
        nb: int,
) -> None:
    ak = s._keys
    aw = s._words
    na = s._n
    rem = nb - ib
    out_k = _alloc_u32(na + rem)
    out_w = _alloc_u32(na + rem)
    for i in range(na):
        out_k[i] = ak[i]
        out_w[i] = aw[i]
    o = na
    while ib < nb:
        out_k[o] = bk[ib]
        out_w[o] = bw[ib]
        o += 1
        ib += 1
    s._keys = out_k
    s._words = out_w
    s._n = o


def _sparse_ior_sub_grow_tail(
        s: SparseBitIntSet,
        bk: array.array[int],
        bw: array.array[int],
        nb: int,
        ck: array.array[int],
        cw: array.array[int],
        nc: int,
        ib: int,
        ic: int,
        kb: int,
        vb: int,
) -> None:
    ak = s._keys
    aw = s._words
    na = s._n
    rem = nb - ib
    nk = _alloc_u32(na + rem)
    nw = _alloc_u32(na + rem)
    for i in range(na):
        nk[i] = ak[i]
        nw[i] = aw[i]
    nk[na] = kb
    nw[na] = vb
    o = na + 1
    ib += 1
    while ib < nb:
        kb2 = bk[ib]
        vb2 = bw[ib] & _U32_MASK
        while ic < nc and ck[ic] < kb2:
            ic += 1
        if ic < nc and ck[ic] == kb2:
            vb2 &= _U32_MASK ^ (cw[ic] & _U32_MASK)
        if vb2 != 0:
            nk[o] = kb2
            nw[o] = vb2
            o += 1
        ib += 1
    s._keys = nk
    s._words = nw
    s._n = o


def _bisect_u32(keys: array.array, key: int, hi: int) -> int:
    lo = 0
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
      non-zero words stored; `_n` tracks the logical chunk count `<= len(_keys)` so growth, clear, and bulk merges
      avoid repeated `append`/`pop` resizes).
    """

    __slots__ = (
        '_r0',
        '_r1',
        '_n',
        '_keys',
        '_words',
    )
    __hash__ = None  # type: ignore[assignment]

    def __init__(self, iterable: ta.Iterable[int] | None = None) -> None:
        self._r0: int = 0
        self._r1: int = 0
        self._n: int = 0
        # Copy-on-write empty sentinel: never mutated in place; avoids 2 `array('I')` allocations for sets <= 63.
        self._keys: array.array[int] = _EMPTY_U32
        self._words: array.array[int] = _EMPTY_U32
        if iterable is not None:
            for x in iterable:
                self.add(x)

    def clear(self) -> None:
        self._r0 = 0
        self._r1 = 0
        self._n = 0

    def copy(self) -> SparseBitIntSet:
        out = SparseBitIntSet()
        out._r0 = self._r0
        out._r1 = self._r1
        n = self._n
        if n != 0:
            sk = self._keys
            sw = self._words
            if len(sk) >= n and len(sw) >= n:
                dk = _alloc_u32(n)
                dw = _alloc_u32(n)
                for i in range(n):
                    dk[i] = sk[i]
                    dw[i] = sw[i]
                out._keys = dk
                out._words = dw
                out._n = n
        return out

    def copy_from(self, other: SparseBitIntSet) -> None:
        self._r0 = other._r0
        self._r1 = other._r1
        ns = other._n
        if ns == 0:
            self._n = 0
            return
        sk = other._keys
        sw = other._words
        dk = self._keys
        dw = self._words
        if len(dk) < ns:
            dk = _alloc_u32(ns)
            dw = _alloc_u32(ns)
            self._keys = dk
            self._words = dw
        for i in range(ns):
            dk[i] = sk[i]
            dw[i] = sw[i]
        self._n = ns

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
        n = self._n
        if n == 0:
            if keys is _EMPTY_U32:
                keys = array.array('I', _ZERO4)
                words = array.array('I', _ZERO4)
                self._keys = keys
                self._words = words
            keys[0] = w
            words[0] = bit
            self._n = 1
            return
        last = n - 1
        kl = keys[last]
        if w == kl:
            words[last] = (words[last] & _U32_MASK) | bit
            return
        if w > kl:
            if n < len(keys):
                keys[n] = w
                words[n] = bit
                self._n = n + 1
                return
            _sparse_grow_insert(self, n, w, bit)
            return
        if w == keys[0]:
            words[0] = (words[0] & _U32_MASK) | bit
            return
        pos = _bisect_u32(keys, w, n)
        if pos < n and keys[pos] == w:
            words[pos] = (words[pos] & _U32_MASK) | bit
            return
        if n < len(keys):
            i = n
            while i > pos:
                keys[i] = keys[i - 1]
                words[i] = words[i - 1]
                i -= 1
            keys[pos] = w
            words[pos] = bit
            self._n = n + 1
            return
        _sparse_grow_insert(self, pos, w, bit)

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
        n = self._n
        if n == 0:
            return
        keys = self._keys
        pos = _bisect_u32(keys, w, n)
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
        self._n = last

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
        n = self._n
        if n == 0:
            return False
        keys = self._keys
        pos = _bisect_u32(keys, w, n)
        if pos >= n or keys[pos] != w:
            return False
        return ((self._words[pos] >> (x & 31)) & 1) != 0

    def __contains__(self, x: object) -> bool:
        if type(x) is not int:
            return False
        return self.has(x)

    def __len__(self) -> int:
        tot = (self._r0 & _U32_MASK).bit_count() + (self._r1 & _U32_MASK).bit_count()
        n = self._n
        if n != 0:
            words = self._words
            for i in range(n):
                tot += (words[i] & _U32_MASK).bit_count()
        return tot

    def __bool__(self) -> bool:
        return self._r0 != 0 or self._r1 != 0 or self._n != 0

    def union_update(self, other: SparseBitIntSet) -> None:
        self._r0 = (self._r0 & _U32_MASK) | (other._r0 & _U32_MASK)
        self._r1 = (self._r1 & _U32_MASK) | (other._r1 & _U32_MASK)
        nb = other._n
        if nb == 0:
            return
        bk = other._keys
        bw = other._words
        na = self._n
        ak = self._keys
        aw = self._words
        if na == 0:
            if len(ak) < nb:
                ak = _alloc_u32(nb)
                aw = _alloc_u32(nb)
                self._keys = ak
                self._words = aw
            for i in range(nb):
                ak[i] = bk[i]
                aw[i] = bw[i]
            self._n = nb
            return
        ia = 0
        ib = 0
        while ia < na and ib < nb:
            ka = ak[ia]
            kb = bk[ib]
            if ka == kb:
                aw[ia] = (aw[ia] & _U32_MASK) | (bw[ib] & _U32_MASK)
                ia += 1
                ib += 1
            elif ka < kb:
                ia += 1
            else:
                break
        if ib == nb:
            return
        if ia == na:
            rem = nb - ib
            if na + rem <= len(ak):
                o = na
                while ib < nb:
                    ak[o] = bk[ib]
                    aw[o] = bw[ib]
                    o += 1
                    ib += 1
                self._n = o
                return
            _sparse_union_grow_tail(self, bk, bw, ib, nb)
            return
        out_k = _alloc_u32(na + nb)
        out_w = _alloc_u32(na + nb)
        for i in range(ia):
            out_k[i] = ak[i]
            out_w[i] = aw[i]
        o = ia
        while ia < na and ib < nb:
            ka2 = ak[ia]
            kb2 = bk[ib]
            if ka2 == kb2:
                out_k[o] = ka2
                out_w[o] = (aw[ia] & _U32_MASK) | (bw[ib] & _U32_MASK)
                ia += 1
                ib += 1
            elif ka2 < kb2:
                out_k[o] = ka2
                out_w[o] = aw[ia]
                ia += 1
            else:
                out_k[o] = kb2
                out_w[o] = bw[ib]
                ib += 1
            o += 1
        while ia < na:
            out_k[o] = ak[ia]
            out_w[o] = aw[ia]
            o += 1
            ia += 1
        while ib < nb:
            out_k[o] = bk[ib]
            out_w[o] = bw[ib]
            o += 1
            ib += 1
        self._keys = out_k
        self._words = out_w
        self._n = o

    def union_update_changed(self, other: SparseBitIntSet) -> bool:
        """In-place `self |= other`, returning True iff at least one new bit was set."""

        old0 = self._r0 & _U32_MASK
        nr0 = old0 | (other._r0 & _U32_MASK)
        chg = nr0 != old0
        if chg:
            self._r0 = nr0
        old1 = self._r1 & _U32_MASK
        nr1 = old1 | (other._r1 & _U32_MASK)
        if nr1 != old1:
            self._r1 = nr1
            chg = True
        nb = other._n
        if nb == 0:
            return chg
        bk = other._keys
        bw = other._words
        na = self._n
        ak = self._keys
        aw = self._words
        if na == 0:
            if len(ak) < nb:
                ak = _alloc_u32(nb)
                aw = _alloc_u32(nb)
                self._keys = ak
                self._words = aw
            for i in range(nb):
                ak[i] = bk[i]
                aw[i] = bw[i]
            self._n = nb
            return True
        ia = 0
        ib = 0
        while ia < na and ib < nb:
            ka = ak[ia]
            kb = bk[ib]
            if ka == kb:
                old = aw[ia] & _U32_MASK
                nv = old | (bw[ib] & _U32_MASK)
                if nv != old:
                    aw[ia] = nv
                    chg = True
                ia += 1
                ib += 1
            elif ka < kb:
                ia += 1
            else:
                break
        if ib == nb:
            return chg
        if ia == na:
            rem = nb - ib
            if na + rem <= len(ak):
                o = na
                while ib < nb:
                    ak[o] = bk[ib]
                    aw[o] = bw[ib]
                    o += 1
                    ib += 1
                self._n = o
                return True
            _sparse_union_grow_tail(self, bk, bw, ib, nb)
            return True
        out_k = _alloc_u32(na + nb)
        out_w = _alloc_u32(na + nb)
        for i in range(ia):
            out_k[i] = ak[i]
            out_w[i] = aw[i]
        o = ia
        while ia < na and ib < nb:
            ka2 = ak[ia]
            kb2 = bk[ib]
            if ka2 == kb2:
                out_k[o] = ka2
                out_w[o] = (aw[ia] & _U32_MASK) | (bw[ib] & _U32_MASK)
                ia += 1
                ib += 1
            elif ka2 < kb2:
                out_k[o] = ka2
                out_w[o] = aw[ia]
                ia += 1
            else:
                out_k[o] = kb2
                out_w[o] = bw[ib]
                ib += 1
            o += 1
        while ia < na:
            out_k[o] = ak[ia]
            out_w[o] = aw[ia]
            o += 1
            ia += 1
        while ib < nb:
            out_k[o] = bk[ib]
            out_w[o] = bw[ib]
            o += 1
            ib += 1
        self._keys = out_k
        self._words = out_w
        self._n = o
        return True

    def inter_update(self, other: SparseBitIntSet) -> None:
        self._r0 = (self._r0 & _U32_MASK) & (other._r0 & _U32_MASK)
        self._r1 = (self._r1 & _U32_MASK) & (other._r1 & _U32_MASK)
        na = self._n
        if na == 0:
            return
        nb = other._n
        if nb == 0:
            self._n = 0
            return
        ak = self._keys
        aw = self._words
        bk = other._keys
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
        self._n = out

    def diff_update(self, other: SparseBitIntSet) -> None:
        self._r0 = (self._r0 & _U32_MASK) & (_U32_MASK ^ (other._r0 & _U32_MASK))
        self._r1 = (self._r1 & _U32_MASK) & (_U32_MASK ^ (other._r1 & _U32_MASK))
        na = self._n
        nb = other._n
        if na == 0 or nb == 0:
            return
        ak = self._keys
        bk = other._keys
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
        self._n = out

    def _ior_sub_empty(
            self,
            bk: array.array[int],
            bw: array.array[int],
            nb: int,
            ck: array.array[int],
            cw: array.array[int],
            nc: int,
    ) -> bool:
        ib = 0
        ic = 0
        while ib < nb:
            kb = bk[ib]
            vb = bw[ib] & _U32_MASK
            while ic < nc and ck[ic] < kb:
                ic += 1
            if ic < nc and ck[ic] == kb:
                vb &= _U32_MASK ^ (cw[ic] & _U32_MASK)
            if vb != 0:
                break
            ib += 1
        if ib == nb:
            return False
        rem = nb - ib
        dk = self._keys
        dw = self._words
        if len(dk) < rem:
            dk = _alloc_u32(rem)
            dw = _alloc_u32(rem)
            self._keys = dk
            self._words = dw
        o = 0
        while ib < nb:
            kb2 = bk[ib]
            vb2 = bw[ib] & _U32_MASK
            while ic < nc and ck[ic] < kb2:
                ic += 1
            if ic < nc and ck[ic] == kb2:
                vb2 &= _U32_MASK ^ (cw[ic] & _U32_MASK)
            if vb2 != 0:
                dk[o] = kb2
                dw[o] = vb2
                o += 1
            ib += 1
        self._n = o
        return True

    def _ior_sub_merge(
            self,
            ak: array.array[int],
            aw: array.array[int],
            na: int,
            bk: array.array[int],
            bw: array.array[int],
            nb: int,
            ck: array.array[int],
            cw: array.array[int],
            nc: int,
            ia: int,
            ib: int,
            ic: int,
            kb: int,
            vb: int,
    ) -> None:
        out_k = _alloc_u32(na + nb)
        out_w = _alloc_u32(na + nb)
        for i in range(ia):
            out_k[i] = ak[i]
            out_w[i] = aw[i]
        out_k[ia] = kb
        out_w[ia] = vb
        o = ia + 1
        ib += 1
        while ia < na and ib < nb:
            kb2 = bk[ib]
            vb2 = bw[ib] & _U32_MASK
            while ic < nc and ck[ic] < kb2:
                ic += 1
            if ic < nc and ck[ic] == kb2:
                vb2 &= _U32_MASK ^ (cw[ic] & _U32_MASK)
            if vb2 == 0:
                ib += 1
                continue
            ka2 = ak[ia]
            if ka2 == kb2:
                out_k[o] = ka2
                out_w[o] = (aw[ia] & _U32_MASK) | vb2
                ia += 1
                ib += 1
            elif ka2 < kb2:
                out_k[o] = ka2
                out_w[o] = aw[ia]
                ia += 1
            else:
                out_k[o] = kb2
                out_w[o] = vb2
                ib += 1
            o += 1
        while ia < na:
            out_k[o] = ak[ia]
            out_w[o] = aw[ia]
            o += 1
            ia += 1
        while ib < nb:
            kb3 = bk[ib]
            vb3 = bw[ib] & _U32_MASK
            while ic < nc and ck[ic] < kb3:
                ic += 1
            if ic < nc and ck[ic] == kb3:
                vb3 &= _U32_MASK ^ (cw[ic] & _U32_MASK)
            if vb3 != 0:
                out_k[o] = kb3
                out_w[o] = vb3
                o += 1
            ib += 1
        self._keys = out_k
        self._words = out_w
        self._n = o

    def ior_sub_changed(self, add_src: SparseBitIntSet, sub_src: SparseBitIntSet) -> bool:
        """Single-pass in-place `self |= (add_src - sub_src)`, returning True iff any new bit was set."""

        old0 = self._r0 & _U32_MASK
        nr0 = old0 | ((add_src._r0 & _U32_MASK) & (_U32_MASK ^ (sub_src._r0 & _U32_MASK)))
        chg = nr0 != old0
        if chg:
            self._r0 = nr0
        old1 = self._r1 & _U32_MASK
        nr1 = old1 | ((add_src._r1 & _U32_MASK) & (_U32_MASK ^ (sub_src._r1 & _U32_MASK)))
        if nr1 != old1:
            self._r1 = nr1
            chg = True
        nb = add_src._n
        if nb == 0:
            return chg
        bk = add_src._keys
        bw = add_src._words
        ck = sub_src._keys
        cw = sub_src._words
        nc = sub_src._n
        ak = self._keys
        na = self._n
        if na == 0:
            if self._ior_sub_empty(bk, bw, nb, ck, cw, nc):
                return True
            return chg

        aw = self._words
        ia = 0
        ib = 0
        ic = 0
        kb = 0
        vb = 0
        need_insert = False
        while ib < nb:
            kb = bk[ib]
            vb = bw[ib] & _U32_MASK
            while ic < nc and ck[ic] < kb:
                ic += 1
            if ic < nc and ck[ic] == kb:
                vb &= _U32_MASK ^ (cw[ic] & _U32_MASK)
            if vb == 0:
                ib += 1
                continue
            while ia < na and ak[ia] < kb:
                ia += 1
            if ia < na and ak[ia] == kb:
                old = aw[ia] & _U32_MASK
                nv = old | vb
                if nv != old:
                    aw[ia] = nv
                    chg = True
                ia += 1
                ib += 1
            else:
                need_insert = True
                break
        if not need_insert:
            return chg
        if ia == na:
            rem = nb - ib
            if na + rem > len(ak):
                _sparse_ior_sub_grow_tail(self, bk, bw, nb, ck, cw, nc, ib, ic, kb, vb)
                return True
            ak[na] = kb
            aw[na] = vb
            o = na + 1
            ib += 1
            while ib < nb:
                kb2 = bk[ib]
                vb2 = bw[ib] & _U32_MASK
                while ic < nc and ck[ic] < kb2:
                    ic += 1
                if ic < nc and ck[ic] == kb2:
                    vb2 &= _U32_MASK ^ (cw[ic] & _U32_MASK)
                if vb2 != 0:
                    ak[o] = kb2
                    aw[o] = vb2
                    o += 1
                ib += 1
            self._n = o
            return True
        self._ior_sub_merge(ak, aw, na, bk, bw, nb, ck, cw, nc, ia, ib, ic, kb, vb)
        return True

    def ior_sub(self, add_src: SparseBitIntSet, sub_src: SparseBitIntSet) -> None:
        self.ior_sub_changed(add_src, sub_src)

    def word32(self, w: int) -> int:
        """Return 32-bit word `w` (`0` = bits `0..31`, `1` = bits `32..63`, `>=2` = sparse chunk)."""

        if w < 0:
            return 0
        if w == 0:
            return self._r0 & _U32_MASK
        if w == 1:
            return self._r1 & _U32_MASK
        n = self._n
        if n == 0:
            return 0
        keys = self._keys
        pos = _bisect_u32(keys, w, n)
        if pos < n and keys[pos] == w:
            return self._words[pos] & _U32_MASK
        return 0

    def set_word32(self, w: int, val: int) -> None:
        """Set 32-bit word `w` to `val & 0xFFFFFFFF`."""

        if w < 0:
            raise ValueError('SparseBitIntSet word index must be non-negative', w)
        v = val & _U32_MASK
        if w == 0:
            self._r0 = v
            return
        if w == 1:
            self._r1 = v
            return
        if w > _U32_MASK:
            raise OverflowError('SparseBitIntSet word index too large', w)
        keys = self._keys
        n = self._n
        if v == 0:
            if n == 0:
                return
            pos = _bisect_u32(keys, w, n)
            if pos >= n or keys[pos] != w:
                return
            words = self._words
            last = n - 1
            for i in range(pos, last):
                keys[i] = keys[i + 1]
                words[i] = words[i + 1]
            self._n = last
            return
        if n == 0:
            words = self._words
            if keys is _EMPTY_U32:
                keys = array.array('I', _ZERO4)
                words = array.array('I', _ZERO4)
                self._keys = keys
                self._words = words
            keys[0] = w
            words[0] = v
            self._n = 1
            return
        words = self._words
        pos = _bisect_u32(keys, w, n)
        if pos < n and keys[pos] == w:
            words[pos] = v
            return
        if n < len(keys):
            i = n
            while i > pos:
                keys[i] = keys[i - 1]
                words[i] = words[i - 1]
                i -= 1
            keys[pos] = w
            words[pos] = v
            self._n = n + 1
            return
        _sparse_grow_insert(self, pos, w, v)

    def load_u32_slice(self, src: array.array, base: int, nw: int) -> None:
        """Replace contents directly from `nw` dense 32-bit words starting at `src[base]`."""

        self._r0 = (src[base] & _U32_MASK) if nw > 0 else 0
        self._r1 = (src[base + 1] & _U32_MASK) if nw > 1 else 0
        if nw <= 2:
            self._n = 0
            return
        cnt = 0
        k0 = nw
        for k in range(2, nw):
            if (src[base + k] & _U32_MASK) != 0:
                if cnt == 0:
                    k0 = k
                cnt += 1
        if cnt == 0:
            self._n = 0
            return
        dk = self._keys
        dw = self._words
        if len(dk) < cnt:
            dk = _alloc_u32(cnt)
            dw = _alloc_u32(cnt)
            self._keys = dk
            self._words = dw
        o = 0
        for k in range(k0, nw):
            w = src[base + k] & _U32_MASK
            if w != 0:
                dk[o] = k
                dw[o] = w
                o += 1
        self._n = o

    def issubset(self, other: SparseBitIntSet) -> bool:
        """True iff every element of `self` is in `other` (zero allocation)."""

        if ((self._r0 & _U32_MASK) & (_U32_MASK ^ (other._r0 & _U32_MASK))) != 0:
            return False
        if ((self._r1 & _U32_MASK) & (_U32_MASK ^ (other._r1 & _U32_MASK))) != 0:
            return False
        na = self._n
        if na == 0:
            return True
        nb = other._n
        if na > nb:
            return False
        ak = self._keys
        bk = other._keys
        aw = self._words
        bw = other._words
        ia = 0
        ib = 0
        while ia < na:
            ka = ak[ia]
            while ib < nb and bk[ib] < ka:
                ib += 1
            if ib >= nb or bk[ib] != ka:
                return False
            if ((aw[ia] & _U32_MASK) & (_U32_MASK ^ (bw[ib] & _U32_MASK))) != 0:
                return False
            ia += 1
            ib += 1
        return True

    def issubset_bitset(self, other: BitIntSet) -> bool:
        """True iff every element of `self` is in dense `BitIntSet` `other` (zero allocation)."""

        ow = other._words
        no = len(ow)
        r0 = self._r0 & _U32_MASK
        if r0 != 0:
            if no == 0 or (r0 & (_U32_MASK ^ (ow[0] & _U32_MASK))) != 0:
                return False
        r1 = self._r1 & _U32_MASK
        if r1 != 0:
            if no <= 1 or (r1 & (_U32_MASK ^ (ow[1] & _U32_MASK))) != 0:
                return False
        na = self._n
        if na == 0:
            return True
        ak = self._keys
        aw = self._words
        for i in range(na):
            k = ak[i]
            if k >= no:
                return False
            if ((aw[i] & _U32_MASK) & (_U32_MASK ^ (ow[k] & _U32_MASK))) != 0:
                return False
        return True

    def isdisjoint_bitset(self, other: BitIntSet) -> bool:
        """True iff `self` and dense `BitIntSet` `other` have no common elements (zero allocation)."""

        ow = other._words
        no = len(ow)
        if no == 0:
            return True
        if (self._r0 & ow[0]) != 0:
            return False
        if no > 1 and (self._r1 & ow[1]) != 0:
            return False
        na = self._n
        if na == 0:
            return True
        ak = self._keys
        aw = self._words
        for i in range(na):
            k = ak[i]
            if k >= no:
                break
            if (aw[i] & ow[k]) != 0:
                return False
        return True

    def inter_count_bitset(self, other: BitIntSet) -> int:
        """Return `len(self & other)` against dense `BitIntSet` `other` (zero allocation)."""

        ow = other._words
        no = len(ow)
        if no == 0:
            return 0
        tot = ((self._r0 & _U32_MASK) & (ow[0] & _U32_MASK)).bit_count()
        if no > 1:
            tot += ((self._r1 & _U32_MASK) & (ow[1] & _U32_MASK)).bit_count()
        na = self._n
        if na == 0:
            return tot
        ak = self._keys
        aw = self._words
        for i in range(na):
            k = ak[i]
            if k >= no:
                break
            w = (aw[i] & _U32_MASK) & (ow[k] & _U32_MASK)
            if w != 0:
                tot += w.bit_count()
        return tot

    def copy_inter_bitset(self, other: BitIntSet) -> SparseBitIntSet:
        """Return a new `SparseBitIntSet` containing `self & other`."""

        out = SparseBitIntSet()
        ow = other._words
        no = len(ow)
        if no == 0:
            return out
        out._r0 = (self._r0 & _U32_MASK) & (ow[0] & _U32_MASK)
        if no > 1:
            out._r1 = (self._r1 & _U32_MASK) & (ow[1] & _U32_MASK)
        na = self._n
        if na == 0:
            return out
        ak = self._keys
        aw = self._words
        i0 = 0
        while i0 < na:
            k = ak[i0]
            if k >= no:
                return out
            if ((aw[i0] & _U32_MASK) & (ow[k] & _U32_MASK)) != 0:
                break
            i0 += 1
        if i0 == na:
            return out
        ok = _alloc_u32(na - i0)
        ow_out = _alloc_u32(na - i0)
        o = 0
        for i in range(i0, na):
            k = ak[i]
            if k >= no:
                break
            v = (aw[i] & _U32_MASK) & (ow[k] & _U32_MASK)
            if v != 0:
                ok[o] = k
                ow_out[o] = v
                o += 1
        out._keys = ok
        out._words = ow_out
        out._n = o
        return out

    def inter_update_bitset(self, other: BitIntSet) -> None:
        """In-place `self &= other` against dense `BitIntSet` `other`."""

        ow = other._words
        no = len(ow)
        if no == 0:
            self.clear()
            return
        self._r0 = (self._r0 & _U32_MASK) & (ow[0] & _U32_MASK)
        self._r1 = ((self._r1 & _U32_MASK) & (ow[1] & _U32_MASK)) if no > 1 else 0
        na = self._n
        if na == 0:
            return
        ak = self._keys
        aw = self._words
        out = 0
        for i in range(na):
            k = ak[i]
            if k >= no:
                break
            v = (aw[i] & _U32_MASK) & (ow[k] & _U32_MASK)
            if v != 0:
                ak[out] = k
                aw[out] = v
                out += 1
        self._n = out

    def diff_update_bitset(self, other: BitIntSet) -> None:
        """In-place `self -= other` against dense `BitIntSet` `other`."""

        ow = other._words
        no = len(ow)
        if no == 0:
            return
        self._r0 = (self._r0 & _U32_MASK) & (_U32_MASK ^ (ow[0] & _U32_MASK))
        if no > 1:
            self._r1 = (self._r1 & _U32_MASK) & (_U32_MASK ^ (ow[1] & _U32_MASK))
        na = self._n
        if na == 0:
            return
        ak = self._keys
        aw = self._words
        out = 0
        for i in range(na):
            k = ak[i]
            if k >= no:
                ak[out] = k
                aw[out] = aw[i]
                out += 1
            else:
                v = (aw[i] & _U32_MASK) & (_U32_MASK ^ (ow[k] & _U32_MASK))
                if v != 0:
                    ak[out] = k
                    aw[out] = v
                    out += 1
        self._n = out

    def diff_to_list(self, other: SparseBitIntSet, offset: int = 0) -> list[int]:
        """Return sorted `[x + offset for x in self - other]` in a single pass."""

        out: list[int] = []
        w0 = (self._r0 & _U32_MASK) & (_U32_MASK ^ (other._r0 & _U32_MASK))
        while w0:
            lsb = w0 & -w0
            out.append(offset + (lsb.bit_length() - 1))
            w0 &= w0 - 1
        w1 = (self._r1 & _U32_MASK) & (_U32_MASK ^ (other._r1 & _U32_MASK))
        if w1:
            base1 = offset + 32
            while w1:
                lsb = w1 & -w1
                out.append(base1 + (lsb.bit_length() - 1))
                w1 &= w1 - 1
        na = self._n
        if na == 0:
            return out
        ak = self._keys
        aw = self._words
        bk = other._keys
        bw = other._words
        nb = other._n
        ib = 0
        for ia in range(na):
            ka = ak[ia]
            w = aw[ia] & _U32_MASK
            while ib < nb and bk[ib] < ka:
                ib += 1
            if ib < nb and bk[ib] == ka:
                w &= _U32_MASK ^ (bw[ib] & _U32_MASK)
                ib += 1
            if w != 0:
                base = offset + (ka << 5)
                while w:
                    lsb = w & -w
                    out.append(base + (lsb.bit_length() - 1))
                    w &= w - 1
        return out

    def diff_bitset_to_list(self, other_sparse: SparseBitIntSet, other_bitset: BitIntSet, offset: int = 0) -> list[int]:
        """Return sorted `[x + offset for x in self if x not in other_sparse and x not in other_bitset]`."""

        out: list[int] = []
        ow = other_bitset._words
        no = len(ow)
        m0 = other_sparse._r0 & _U32_MASK
        if no > 0:
            m0 |= ow[0] & _U32_MASK
        w0 = (self._r0 & _U32_MASK) & (_U32_MASK ^ m0)
        while w0:
            lsb = w0 & -w0
            out.append(offset + (lsb.bit_length() - 1))
            w0 &= w0 - 1
        m1 = other_sparse._r1 & _U32_MASK
        if no > 1:
            m1 |= ow[1] & _U32_MASK
        w1 = (self._r1 & _U32_MASK) & (_U32_MASK ^ m1)
        if w1:
            base1 = offset + 32
            while w1:
                lsb = w1 & -w1
                out.append(base1 + (lsb.bit_length() - 1))
                w1 &= w1 - 1
        na = self._n
        if na == 0:
            return out
        ak = self._keys
        aw = self._words
        bk = other_sparse._keys
        bw = other_sparse._words
        nb = other_sparse._n
        ib = 0
        for ia in range(na):
            ka = ak[ia]
            w = aw[ia] & _U32_MASK
            while ib < nb and bk[ib] < ka:
                ib += 1
            if ib < nb and bk[ib] == ka:
                w &= _U32_MASK ^ (bw[ib] & _U32_MASK)
                ib += 1
            if ka < no:
                w &= _U32_MASK ^ (ow[ka] & _U32_MASK)
            if w != 0:
                base = offset + (ka << 5)
                while w:
                    lsb = w & -w
                    out.append(base + (lsb.bit_length() - 1))
                    w &= w - 1
        return out

    def diff_and_add_to_bitset(self, dst: BitIntSet, offset: int = 0) -> list[int]:
        """
        Compute `diff = self - dst`, add `self` into `dst` in place, and return sorted `[x + offset for x in diff]`.
        """

        ak = self._keys
        na = self._n
        r0 = self._r0 & _U32_MASK
        r1 = self._r1 & _U32_MASK
        if na > 0:
            need = ak[na - 1] + 1
        elif r1 != 0:
            need = 2
        elif r0 != 0:
            need = 1
        else:
            return []
        dw = dst._words
        if need > len(dw):
            _grow_words(dw, need)
        out: list[int] = []
        if r0 != 0:
            old0 = dw[0] & _U32_MASK
            d0 = r0 & (_U32_MASK ^ old0)
            if d0 != 0:
                dw[0] = old0 | d0
                while d0:
                    lsb = d0 & -d0
                    out.append(offset + (lsb.bit_length() - 1))
                    d0 &= d0 - 1
        if r1 != 0:
            old1 = dw[1] & _U32_MASK
            d1 = r1 & (_U32_MASK ^ old1)
            if d1 != 0:
                dw[1] = old1 | d1
                base1 = offset + 32
                while d1:
                    lsb = d1 & -d1
                    out.append(base1 + (lsb.bit_length() - 1))
                    d1 &= d1 - 1
        if na > 0:
            aw = self._words
            for i in range(na):
                k = ak[i]
                old = dw[k] & _U32_MASK
                d = (aw[i] & _U32_MASK) & (_U32_MASK ^ old)
                if d != 0:
                    dw[k] = old | d
                    base = offset + (k << 5)
                    while d:
                        lsb = d & -d
                        out.append(base + (lsb.bit_length() - 1))
                        d &= d - 1
        return out

    def isdisjoint(self, other: SparseBitIntSet) -> bool:
        if (self._r0 & other._r0) != 0 or (self._r1 & other._r1) != 0:
            return False
        na = self._n
        nb = other._n
        if na == 0 or nb == 0:
            return True
        ak = self._keys
        bk = other._keys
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
        na = self._n
        if na != other._n:
            return False
        if na == 0:
            return True
        ak = self._keys
        bk = other._keys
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
        n = self._n
        if n == 0:
            raise KeyError('pop from an empty SparseBitIntSet')
        keys = self._keys
        words = self._words
        last = n - 1
        k = keys[last]
        w = words[last] & _U32_MASK
        lsb = w & -w
        rem = w ^ lsb
        if rem != 0:
            words[last] = rem
        else:
            self._n = last
        return (k << 5) | (lsb.bit_length() - 1)

    def extend_list(self, out: list[int], start: int = 0, offset: int = 0) -> None:
        if start < 32:
            w0 = self._r0 & _U32_MASK
            if start > 0:
                w0 &= (_U32_MASK << start) & _U32_MASK
            while w0:
                lsb = w0 & -w0
                out.append(offset + (lsb.bit_length() - 1))
                w0 &= w0 - 1
        if start < 64:
            w1 = self._r1 & _U32_MASK
            if start > 32:
                w1 &= (_U32_MASK << (start - 32)) & _U32_MASK
            if w1:
                base1 = offset + 32
                while w1:
                    lsb = w1 & -w1
                    out.append(base1 + (lsb.bit_length() - 1))
                    w1 &= w1 - 1
        n = self._n
        if n == 0:
            return
        keys = self._keys
        words = self._words
        if start <= 64:
            i0 = 0
            start_w = 0
            mask0 = _U32_MASK
        else:
            start_w = start >> 5
            i0 = _bisect_u32(keys, start_w, n)
            mask0 = (_U32_MASK << (start & 31)) & _U32_MASK
        for i in range(i0, n):
            k = keys[i]
            w = words[i] & _U32_MASK
            if k == start_w:
                w &= mask0
            if w == 0:
                continue
            base = offset + (k << 5)
            while w:
                lsb = w & -w
                out.append(base + (lsb.bit_length() - 1))
                w &= w - 1

    def to_list(self, start: int = 0, offset: int = 0) -> list[int]:
        out: list[int] = []
        self.extend_list(out, start, offset)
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
        n = self._n
        keys = self._keys
        words = self._words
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
        n = self._n
        if n == 0:
            return
        keys = self._keys
        words = self._words
        if start <= 64:
            i0 = 0
            start_w = 0
            mask0 = _U32_MASK
        else:
            start_w = start >> 5
            i0 = _bisect_u32(keys, start_w, n)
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
