# ruff: noqa: SLF001 SIM110
"""
Pure-Python, `array.array`-backed bitsets for non-negative integers:

- `BitIntSet`: dense growable 32-bit-word (`array('I')`) bitset; O(1) membership/insert/delete and tight word-level
  bulk operations (`union_update`, `inter_update`, `diff_update`, `ior_sub`, `isdisjoint`, `equal`, `count`).
- `SparseBitIntSet`: hybrid inline 64-bit low range (`_r0` bits `0..31`, `_r1` bits `32..63`) plus a single sorted
  interleaved `array('I')` `[key0, word0, key1, word1, ...]` buffer for sparse high integers.
"""
import array
import typing as ta


##


_EMPTY_U32 = array.array('I')
_ZERO8 = bytes(32)
_ZERO16 = bytes(64)
_ZERO32 = bytes(128)
_ZERO64 = bytes(256)
_ZERO128 = bytes(512)
_ZERO256 = bytes(1024)
_ZERO512 = bytes(2048)
_U32_MASK = 0xFFFFFFFF


def _alloc_u32(cap: int) -> array.array[int]:
    if cap <= 8:
        return array.array('I', _ZERO8)
    if cap <= 16:
        return array.array('I', _ZERO16)
    if cap <= 32:
        return array.array('I', _ZERO32)
    if cap <= 64:
        return array.array('I', _ZERO64)
    if cap <= 128:
        return array.array('I', _ZERO128)
    if cap <= 256:
        return array.array('I', _ZERO256)
    if cap <= 512:
        return array.array('I', _ZERO512)
    # Round up to next power of 2 for geometric 2x capacity growth in sparse merge loops.
    pow2 = 1 << (cap - 1).bit_length()
    return array.array('I', bytes(pow2 << 2))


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

    def inter_diff_into(self, include: BitIntSet, exclude: BitIntSet, out: array.array) -> int:
        """Write `(self & include) - exclude` into `out` in increasing order; returns count written."""

        a = self._words
        b = include._words
        c = exclude._words
        na = len(a)
        nb = len(b)
        m = na if na < nb else nb
        nc = len(c)
        n_out = 0
        for i in range(m):
            w = (a[i] & b[i]) & _U32_MASK
            if w == 0:
                continue
            if i < nc:
                w &= _U32_MASK ^ (c[i] & _U32_MASK)
                if w == 0:
                    continue
            base = i << 5
            while w != 0:
                lsb = w & -w
                out[n_out] = base | (lsb.bit_length() - 1)
                n_out += 1
                w &= w - 1
        return n_out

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
        if (n := len(self)) > 16:
            return f'BitIntSet<len={n}>'
        return f'BitIntSet({self.to_list()!r})'


def _sparse_grow_insert(s: SparseBitIntSet, pos: int, w: int, val: int) -> None:
    buf = s._buf
    n = s._n
    ncap = n << 1
    nb = _alloc_u32(ncap)
    i = 0
    while i < pos:
        nb[i] = buf[i]
        i += 1
    nb[pos] = w
    nb[pos + 1] = val
    i = pos
    while i < n:
        nb[i + 2] = buf[i]
        i += 1
    s._buf = nb
    s._n = n + 2


def _sparse_union_grow_tail(
        s: SparseBitIntSet,
        bb: array.array[int],
        ib: int,
        nb: int,
) -> None:
    ab = s._buf
    na = s._n
    rem = nb - ib
    out_b = _alloc_u32(na + rem)
    i = 0
    while i < na:
        out_b[i] = ab[i]
        i += 1
    o = na
    while ib < nb:
        out_b[o] = bb[ib]
        out_b[o + 1] = bb[ib + 1]
        o += 2
        ib += 2
    s._buf = out_b
    s._n = o


def _sparse_ior_sub_grow_tail(
        s: SparseBitIntSet,
        add_src: SparseBitIntSet,
        sub_src: SparseBitIntSet,
        ib: int,
        ic: int,
) -> None:
    ab = s._buf
    na = s._n
    bb = add_src._buf
    nb = add_src._n
    cb = sub_src._buf
    nc = sub_src._n
    rem = nb - ib
    out_b = _alloc_u32(na + rem)
    i = 0
    while i < na:
        out_b[i] = ab[i]
        i += 1
    o = na
    while ib < nb:
        kb2 = bb[ib]
        vb2 = bb[ib + 1] & _U32_MASK
        while ic < nc and cb[ic] < kb2:
            ic += 2
        if ic < nc and cb[ic] == kb2:
            vb2 &= _U32_MASK ^ (cb[ic + 1] & _U32_MASK)
        if vb2 != 0:
            out_b[o] = kb2
            out_b[o + 1] = vb2
            o += 2
        ib += 2
    s._buf = out_b
    s._n = o


def _sparse_add_slow(s: SparseBitIntSet, w: int, bit: int) -> None:
    buf = s._buf
    n = s._n
    if n == 0:
        if buf is _EMPTY_U32:
            buf = array.array('I', _ZERO8)
            s._buf = buf
        buf[0] = w
        buf[1] = bit
        s._n = 2
        return
    last = n - 2
    kl = buf[last]
    if w > kl:
        _sparse_grow_insert(s, n, w, bit)
        return
    if w == buf[0]:
        buf[1] = (buf[1] & _U32_MASK) | bit
        return
    pos = _bisect_u32_pair(buf, w, n)
    if pos < n and buf[pos] == w:
        buf[pos + 1] = (buf[pos + 1] & _U32_MASK) | bit
        return
    if n < len(buf):
        i = n
        while i > pos:
            buf[i] = buf[i - 2]
            buf[i + 1] = buf[i - 1]
            i -= 2
        buf[pos] = w
        buf[pos + 1] = bit
        s._n = n + 2
        return
    _sparse_grow_insert(s, pos, w, bit)


def _sparse_union_grow(
        s: SparseBitIntSet,
        bb: array.array[int],
        nb: int,
        ia: int,
        ib: int,
        need: int,
) -> None:
    ab = s._buf
    na = s._n
    out_b = _alloc_u32(need)
    i = 0
    while i < ia:
        out_b[i] = ab[i]
        i += 1
    o = ia
    while ia < na and ib < nb:
        ka2 = ab[ia]
        kb2 = bb[ib]
        if ka2 == kb2:
            out_b[o] = ka2
            out_b[o + 1] = (ab[ia + 1] & _U32_MASK) | (bb[ib + 1] & _U32_MASK)
            ia += 2
            ib += 2
        elif ka2 < kb2:
            out_b[o] = ka2
            out_b[o + 1] = ab[ia + 1]
            ia += 2
        else:
            out_b[o] = kb2
            out_b[o + 1] = bb[ib + 1]
            ib += 2
        o += 2
    while ia < na:
        out_b[o] = ab[ia]
        out_b[o + 1] = ab[ia + 1]
        o += 2
        ia += 2
    while ib < nb:
        out_b[o] = bb[ib]
        out_b[o + 1] = bb[ib + 1]
        o += 2
        ib += 2
    s._buf = out_b
    s._n = o


def _sparse_union_merge(
        s: SparseBitIntSet,
        ab: array.array[int],
        na: int,
        bb: array.array[int],
        nb: int,
        ia: int,
        ib: int,
) -> None:
    rem = nb - ib
    shift = rem
    if na + rem > len(ab):
        # Count exact missing keys in `bb[ib:nb]` so overlapping unions stay in-place without false buffer growth.
        ja = ia
        jb = ib
        new_k = 0
        while ja < na and jb < nb:
            ka_c = ab[ja]
            kb_c = bb[jb]
            if ka_c == kb_c:
                ja += 2
                jb += 2
            elif ka_c < kb_c:
                ja += 2
            else:
                new_k += 2
                jb += 2
        new_k += nb - jb
        if na + new_k > len(ab):
            _sparse_union_grow(s, bb, nb, ia, ib, na + new_k)
            return
        shift = new_k
    # Shift `ab[ia:na]` right by `shift` so forward merge into `ab[ia:]` satisfies `o <= ra` at every step.
    idx = na - 1
    while idx >= ia:
        ab[idx + shift] = ab[idx]
        idx -= 1
    ra = ia + shift
    end_a = na + shift
    o = ia
    while ra < end_a and ib < nb:
        ka2 = ab[ra]
        kb2 = bb[ib]
        if ka2 == kb2:
            ab[o] = ka2
            ab[o + 1] = (ab[ra + 1] & _U32_MASK) | (bb[ib + 1] & _U32_MASK)
            ra += 2
            ib += 2
        elif ka2 < kb2:
            ab[o] = ka2
            ab[o + 1] = ab[ra + 1]
            ra += 2
        else:
            ab[o] = kb2
            ab[o + 1] = bb[ib + 1]
            ib += 2
        o += 2
    if o != ra:
        while ra < end_a:
            ab[o] = ab[ra]
            ab[o + 1] = ab[ra + 1]
            o += 2
            ra += 2
    else:
        o = end_a
    while ib < nb:
        ab[o] = bb[ib]
        ab[o + 1] = bb[ib + 1]
        o += 2
        ib += 2
    s._n = o


def _sparse_ior_sub_grow(
        s: SparseBitIntSet,
        add_src: SparseBitIntSet,
        sub_src: SparseBitIntSet,
        ia: int,
        ib: int,
        ic: int,
        need: int,
) -> None:
    ab = s._buf
    na = s._n
    bb = add_src._buf
    nb = add_src._n
    cb = sub_src._buf
    nc = sub_src._n
    out_b = _alloc_u32(need)
    i = 0
    while i < ia:
        out_b[i] = ab[i]
        i += 1
    o = ia
    while ia < na and ib < nb:
        kb2 = bb[ib]
        vb2 = bb[ib + 1] & _U32_MASK
        while ic < nc and cb[ic] < kb2:
            ic += 2
        if ic < nc and cb[ic] == kb2:
            vb2 &= _U32_MASK ^ (cb[ic + 1] & _U32_MASK)
        if vb2 == 0:
            ib += 2
            continue
        ka2 = ab[ia]
        if ka2 == kb2:
            out_b[o] = ka2
            out_b[o + 1] = (ab[ia + 1] & _U32_MASK) | vb2
            ia += 2
            ib += 2
        elif ka2 < kb2:
            out_b[o] = ka2
            out_b[o + 1] = ab[ia + 1]
            ia += 2
        else:
            out_b[o] = kb2
            out_b[o + 1] = vb2
            ib += 2
        o += 2
    while ia < na:
        out_b[o] = ab[ia]
        out_b[o + 1] = ab[ia + 1]
        o += 2
        ia += 2
    while ib < nb:
        kb3 = bb[ib]
        vb3 = bb[ib + 1] & _U32_MASK
        while ic < nc and cb[ic] < kb3:
            ic += 2
        if ic < nc and cb[ic] == kb3:
            vb3 &= _U32_MASK ^ (cb[ic + 1] & _U32_MASK)
        if vb3 != 0:
            out_b[o] = kb3
            out_b[o + 1] = vb3
            o += 2
        ib += 2
    s._buf = out_b
    s._n = o


def _bisect_u32_pair(buf: array.array, key: int, n_u32: int) -> int:
    lo = 0
    hi = n_u32 >> 1
    while lo < hi:
        mid = (lo + hi) >> 1
        if buf[mid << 1] < key:
            lo = mid + 1
        else:
            hi = mid
    return lo << 1


class SparseBitIntSet:
    """
    Sparse bitset over non-negative integers:
    - Bits `0..31` live in `_r0` and bits `32..63` live in `_r1` (zero array touches, always in `[0, 0xFFFFFFFF]`).
    - Higher words (`w = x >> 5 >= 2`) live in a single sorted interleaved `array('I')` buffer `_buf` laid out as
      `[key0, word0, key1, word1, ...]` (only non-zero words stored; `_n` tracks `2 * chunk_count <= len(_buf)`).
    """

    __slots__ = (
        '_r0',
        '_r1',
        '_n',
        '_buf',
    )
    __hash__ = None  # type: ignore[assignment]

    def __init__(self, iterable: ta.Iterable[int] | None = None) -> None:
        self._r0: int = 0
        self._r1: int = 0
        self._n: int = 0
        # Copy-on-write empty sentinel: never mutated in place; avoids an `array('I')` allocation for sets <= 63.
        self._buf: array.array[int] = _EMPTY_U32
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
            sb = self._buf
            if len(sb) >= n:
                db = _alloc_u32(n)
                for i in range(n):
                    db[i] = sb[i]
                out._buf = db
                out._n = n
        return out

    def copy_from(self, other: SparseBitIntSet) -> None:
        self._r0 = other._r0
        self._r1 = other._r1
        ns = other._n
        if ns == 0:
            self._n = 0
            return
        sb = other._buf
        db = self._buf
        if len(db) < ns:
            db = _alloc_u32(ns)
            self._buf = db
        i = 0
        while i < ns:
            db[i] = sb[i]
            i += 1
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
        buf = self._buf
        n = self._n
        if n != 0:
            last = n - 2
            kl = buf[last]
            if w == kl:
                buf[last + 1] = (buf[last + 1] & _U32_MASK) | bit
                return
            if w > kl and n < len(buf):
                buf[n] = w
                buf[n + 1] = bit
                self._n = n + 2
                return
        _sparse_add_slow(self, w, bit)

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
        buf = self._buf
        pos = _bisect_u32_pair(buf, w, n)
        if pos >= n or buf[pos] != w:
            return
        nv = (buf[pos + 1] & _U32_MASK) & (_U32_MASK ^ (1 << (x & 31)))
        if nv != 0:
            buf[pos + 1] = nv
            return
        last = n - 2
        i = pos
        while i < last:
            buf[i] = buf[i + 2]
            i += 1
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
        buf = self._buf
        pos = _bisect_u32_pair(buf, w, n)
        if pos >= n or buf[pos] != w:
            return False
        return ((buf[pos + 1] >> (x & 31)) & 1) != 0

    def __contains__(self, x: object) -> bool:
        if type(x) is not int:
            return False
        return self.has(x)

    def __len__(self) -> int:
        tot = (self._r0 & _U32_MASK).bit_count() + (self._r1 & _U32_MASK).bit_count()
        n = self._n
        if n != 0:
            buf = self._buf
            i = 1
            while i < n:
                tot += (buf[i] & _U32_MASK).bit_count()
                i += 2
        return tot

    def __bool__(self) -> bool:
        return self._r0 != 0 or self._r1 != 0 or self._n != 0

    def is_empty(self) -> bool:
        return self._r0 == 0 and self._r1 == 0 and self._n == 0

    def union_update(self, other: SparseBitIntSet) -> None:
        self._r0 = (self._r0 & _U32_MASK) | (other._r0 & _U32_MASK)
        self._r1 = (self._r1 & _U32_MASK) | (other._r1 & _U32_MASK)
        nb = other._n
        if nb == 0:
            return
        bb = other._buf
        na = self._n
        ab = self._buf
        if na == 0:
            if len(ab) < nb:
                ab = _alloc_u32(nb)
                self._buf = ab
            i = 0
            while i < nb:
                ab[i] = bb[i]
                i += 1
            self._n = nb
            return
        ia = 0
        ib = 0
        while ia < na and ib < nb:
            ka = ab[ia]
            kb = bb[ib]
            if ka == kb:
                ab[ia + 1] = (ab[ia + 1] & _U32_MASK) | (bb[ib + 1] & _U32_MASK)
                ia += 2
                ib += 2
            elif ka < kb:
                ia += 2
            else:
                break
        if ib == nb:
            return
        if ia == na:
            rem = nb - ib
            if na + rem <= len(ab):
                o = na
                while ib < nb:
                    ab[o] = bb[ib]
                    ab[o + 1] = bb[ib + 1]
                    o += 2
                    ib += 2
                self._n = o
                return
            _sparse_union_grow_tail(self, bb, ib, nb)
            return
        _sparse_union_merge(self, ab, na, bb, nb, ia, ib)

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
        bb = other._buf
        na = self._n
        ab = self._buf
        if na == 0:
            if len(ab) < nb:
                ab = _alloc_u32(nb)
                self._buf = ab
            i = 0
            while i < nb:
                ab[i] = bb[i]
                i += 1
            self._n = nb
            return True
        ia = 0
        ib = 0
        while ia < na and ib < nb:
            ka = ab[ia]
            kb = bb[ib]
            if ka == kb:
                old = ab[ia + 1] & _U32_MASK
                nv = old | (bb[ib + 1] & _U32_MASK)
                if nv != old:
                    ab[ia + 1] = nv
                    chg = True
                ia += 2
                ib += 2
            elif ka < kb:
                ia += 2
            else:
                break
        if ib == nb:
            return chg
        if ia == na:
            rem = nb - ib
            if na + rem <= len(ab):
                o = na
                while ib < nb:
                    ab[o] = bb[ib]
                    ab[o + 1] = bb[ib + 1]
                    o += 2
                    ib += 2
                self._n = o
                return True
            _sparse_union_grow_tail(self, bb, ib, nb)
            return True
        _sparse_union_merge(self, ab, na, bb, nb, ia, ib)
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
        ab = self._buf
        bb = other._buf
        ia = 0
        ib = 0
        out = 0
        while ia < na and ib < nb:
            ka = ab[ia]
            kb = bb[ib]
            if ka == kb:
                v = (ab[ia + 1] & _U32_MASK) & (bb[ib + 1] & _U32_MASK)
                if v != 0:
                    ab[out] = ka
                    ab[out + 1] = v
                    out += 2
                ia += 2
                ib += 2
            elif ka < kb:
                ia += 2
            else:
                ib += 2
        self._n = out

    def diff_update(self, other: SparseBitIntSet) -> None:
        self._r0 = (self._r0 & _U32_MASK) & (_U32_MASK ^ (other._r0 & _U32_MASK))
        self._r1 = (self._r1 & _U32_MASK) & (_U32_MASK ^ (other._r1 & _U32_MASK))
        na = self._n
        nb = other._n
        if na == 0 or nb == 0:
            return
        ab = self._buf
        bb = other._buf
        ia = 0
        ib = 0
        out = 0
        while ia < na and ib < nb:
            ka = ab[ia]
            kb = bb[ib]
            if ka == kb:
                v = (ab[ia + 1] & _U32_MASK) & (_U32_MASK ^ (bb[ib + 1] & _U32_MASK))
                if v != 0:
                    ab[out] = ka
                    ab[out + 1] = v
                    out += 2
                ia += 2
                ib += 2
            elif ka < kb:
                ab[out] = ka
                ab[out + 1] = ab[ia + 1]
                out += 2
                ia += 2
            else:
                ib += 2
        while ia < na:
            ab[out] = ab[ia]
            ab[out + 1] = ab[ia + 1]
            out += 2
            ia += 2
        self._n = out

    def _ior_sub_empty(
            self,
            bb: array.array[int],
            nb: int,
            cb: array.array[int],
            nc: int,
    ) -> bool:
        ib = 0
        ic = 0
        while ib < nb:
            kb = bb[ib]
            vb = bb[ib + 1] & _U32_MASK
            while ic < nc and cb[ic] < kb:
                ic += 2
            if ic < nc and cb[ic] == kb:
                vb &= _U32_MASK ^ (cb[ic + 1] & _U32_MASK)
            if vb != 0:
                break
            ib += 2
        if ib == nb:
            return False
        rem = nb - ib
        db = self._buf
        if len(db) < rem:
            db = _alloc_u32(rem)
            self._buf = db
        o = 0
        while ib < nb:
            kb2 = bb[ib]
            vb2 = bb[ib + 1] & _U32_MASK
            while ic < nc and cb[ic] < kb2:
                ic += 2
            if ic < nc and cb[ic] == kb2:
                vb2 &= _U32_MASK ^ (cb[ic + 1] & _U32_MASK)
            if vb2 != 0:
                db[o] = kb2
                db[o + 1] = vb2
                o += 2
            ib += 2
        self._n = o
        return True

    def _ior_sub_merge(
            self,
            add_src: SparseBitIntSet,
            sub_src: SparseBitIntSet,
            ia: int,
            ib: int,
            ic: int,
    ) -> None:
        ab = self._buf
        na = self._n
        bb = add_src._buf
        nb = add_src._n
        cb = sub_src._buf
        nc = sub_src._n
        rem = nb - ib
        if ab is cb:
            _sparse_ior_sub_grow(self, add_src, sub_src, ia, ib, ic, na + rem)
            return
        shift = rem
        if na + rem > len(ab):
            # The prefix up to ia survives. Each remaining subtraction key can eliminate at most one incoming
            # word. If even this lower bound forces growth to the same size class as the upper bound, merge
            # directly into the new buffer without walking the suffix twice.
            lower = ia + rem - (nc - ic)
            if lower > len(ab) and (lower - 1).bit_length() == (na + rem - 1).bit_length():
                _sparse_ior_sub_grow(self, add_src, sub_src, ia, ib, ic, na + rem)
                return

            # Count exact surviving missing keys in `(add_src - sub_src)[ib:nb]` to avoid false buffer growth.
            ja = ia
            jb = ib
            jc = ic
            new_k = 0
            while jb < nb:
                kb_c = bb[jb]
                vb_c = bb[jb + 1] & _U32_MASK
                while jc < nc and cb[jc] < kb_c:
                    jc += 2
                if jc < nc and cb[jc] == kb_c:
                    vb_c &= _U32_MASK ^ (cb[jc + 1] & _U32_MASK)
                if vb_c != 0:
                    while ja < na and ab[ja] < kb_c:
                        ja += 2
                    if ja < na and ab[ja] == kb_c:
                        ja += 2
                    else:
                        new_k += 2
                jb += 2
            if na + new_k > len(ab):
                _sparse_ior_sub_grow(self, add_src, sub_src, ia, ib, ic, na + new_k)
                return
            shift = new_k
        # Shift `ab[ia:na]` right by `shift` so forward merge into `ab[ia:]` satisfies `o <= ra` at every step.
        idx = na - 1
        while idx >= ia:
            ab[idx + shift] = ab[idx]
            idx -= 1
        ra = ia + shift
        end_a = na + shift
        o = ia
        while ra < end_a and ib < nb:
            kb2 = bb[ib]
            vb2 = bb[ib + 1] & _U32_MASK
            while ic < nc and cb[ic] < kb2:
                ic += 2
            if ic < nc and cb[ic] == kb2:
                vb2 &= _U32_MASK ^ (cb[ic + 1] & _U32_MASK)
            if vb2 == 0:
                ib += 2
                continue
            ka2 = ab[ra]
            if ka2 == kb2:
                ab[o] = ka2
                ab[o + 1] = (ab[ra + 1] & _U32_MASK) | vb2
                ra += 2
                ib += 2
            elif ka2 < kb2:
                ab[o] = ka2
                ab[o + 1] = ab[ra + 1]
                ra += 2
            else:
                ab[o] = kb2
                ab[o + 1] = vb2
                ib += 2
            o += 2
        if o != ra:
            while ra < end_a:
                ab[o] = ab[ra]
                ab[o + 1] = ab[ra + 1]
                o += 2
                ra += 2
        else:
            o = end_a
        while ib < nb:
            kb3 = bb[ib]
            vb3 = bb[ib + 1] & _U32_MASK
            while ic < nc and cb[ic] < kb3:
                ic += 2
            if ic < nc and cb[ic] == kb3:
                vb3 &= _U32_MASK ^ (cb[ic + 1] & _U32_MASK)
            if vb3 != 0:
                ab[o] = kb3
                ab[o + 1] = vb3
                o += 2
            ib += 2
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
        bb = add_src._buf
        cb = sub_src._buf
        nc = sub_src._n
        ab = self._buf
        na = self._n
        if na == 0:
            if self._ior_sub_empty(bb, nb, cb, nc):
                return True
            return chg

        ia = 0
        ib = 0
        ic = 0
        kb = 0
        vb = 0
        need_insert = False
        while ib < nb:
            kb = bb[ib]
            vb = bb[ib + 1] & _U32_MASK
            while ic < nc and cb[ic] < kb:
                ic += 2
            if ic < nc and cb[ic] == kb:
                vb &= _U32_MASK ^ (cb[ic + 1] & _U32_MASK)
            if vb == 0:
                ib += 2
                continue
            while ia < na and ab[ia] < kb:
                ia += 2
            if ia < na and ab[ia] == kb:
                old = ab[ia + 1] & _U32_MASK
                nv = old | vb
                if nv != old:
                    ab[ia + 1] = nv
                    chg = True
                ia += 2
                ib += 2
            else:
                need_insert = True
                break
        if not need_insert:
            return chg
        if ia == na:
            rem = nb - ib
            if na + rem > len(ab):
                _sparse_ior_sub_grow_tail(self, add_src, sub_src, ib, ic)
                return True
            ab[na] = kb
            ab[na + 1] = vb
            o = na + 2
            ib += 2
            while ib < nb:
                kb2 = bb[ib]
                vb2 = bb[ib + 1] & _U32_MASK
                while ic < nc and cb[ic] < kb2:
                    ic += 2
                if ic < nc and cb[ic] == kb2:
                    vb2 &= _U32_MASK ^ (cb[ic + 1] & _U32_MASK)
                if vb2 != 0:
                    ab[o] = kb2
                    ab[o + 1] = vb2
                    o += 2
                ib += 2
            self._n = o
            return True
        self._ior_sub_merge(add_src, sub_src, ia, ib, ic)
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
        buf = self._buf
        pos = _bisect_u32_pair(buf, w, n)
        if pos < n and buf[pos] == w:
            return buf[pos + 1] & _U32_MASK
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
        buf = self._buf
        n = self._n
        if v == 0:
            if n == 0:
                return
            pos = _bisect_u32_pair(buf, w, n)
            if pos >= n or buf[pos] != w:
                return
            last = n - 2
            for i in range(pos, last):
                buf[i] = buf[i + 2]
            self._n = last
            return
        if n == 0:
            if buf is _EMPTY_U32:
                buf = array.array('I', _ZERO8)
                self._buf = buf
            buf[0] = w
            buf[1] = v
            self._n = 2
            return
        pos = _bisect_u32_pair(buf, w, n)
        if pos < n and buf[pos] == w:
            buf[pos + 1] = v
            return
        if n < len(buf):
            i = n
            while i > pos:
                buf[i] = buf[i - 2]
                buf[i + 1] = buf[i - 1]
                i -= 2
            buf[pos] = w
            buf[pos + 1] = v
            self._n = n + 2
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
        k = 2
        while k < nw:
            if (src[base + k] & _U32_MASK) != 0:
                if cnt == 0:
                    k0 = k
                cnt += 2
            k += 1
        if cnt == 0:
            self._n = 0
            return
        db = self._buf
        if len(db) < cnt:
            db = _alloc_u32(cnt)
            self._buf = db
        o = 0
        k = k0
        while k < nw:
            w = src[base + k] & _U32_MASK
            if w != 0:
                db[o] = k
                db[o + 1] = w
                o += 2
            k += 1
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
        ab = self._buf
        bb = other._buf
        ia = 0
        ib = 0
        while ia < na:
            ka = ab[ia]
            while ib < nb and bb[ib] < ka:
                ib += 2
            if ib >= nb or bb[ib] != ka:
                return False
            if ((ab[ia + 1] & _U32_MASK) & (_U32_MASK ^ (bb[ib + 1] & _U32_MASK))) != 0:
                return False
            ia += 2
            ib += 2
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
        ab = self._buf
        i = 0
        while i < na:
            k = ab[i]
            if k >= no:
                return False
            if ((ab[i + 1] & _U32_MASK) & (_U32_MASK ^ (ow[k] & _U32_MASK))) != 0:
                return False
            i += 2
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
        ab = self._buf
        i = 0
        while i < na:
            k = ab[i]
            if k >= no:
                break
            if (ab[i + 1] & ow[k]) != 0:
                return False
            i += 2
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
        ab = self._buf
        i = 0
        while i < na:
            k = ab[i]
            if k >= no:
                break
            w = (ab[i + 1] & _U32_MASK) & (ow[k] & _U32_MASK)
            if w != 0:
                tot += w.bit_count()
            i += 2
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
        ab = self._buf
        i0 = 0
        while i0 < na:
            k = ab[i0]
            if k >= no:
                return out
            if ((ab[i0 + 1] & _U32_MASK) & (ow[k] & _U32_MASK)) != 0:
                break
            i0 += 2
        if i0 == na:
            return out
        ob = _alloc_u32(na - i0)
        o = 0
        i = i0
        while i < na:
            k = ab[i]
            if k >= no:
                break
            v = (ab[i + 1] & _U32_MASK) & (ow[k] & _U32_MASK)
            if v != 0:
                ob[o] = k
                ob[o + 1] = v
                o += 2
            i += 2
        out._buf = ob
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
        ab = self._buf
        out = 0
        i = 0
        while i < na:
            k = ab[i]
            if k >= no:
                break
            v = (ab[i + 1] & _U32_MASK) & (ow[k] & _U32_MASK)
            if v != 0:
                ab[out] = k
                ab[out + 1] = v
                out += 2
            i += 2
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
        ab = self._buf
        out = 0
        i = 0
        while i < na:
            k = ab[i]
            if k >= no:
                ab[out] = k
                ab[out + 1] = ab[i + 1]
                out += 2
            else:
                v = (ab[i + 1] & _U32_MASK) & (_U32_MASK ^ (ow[k] & _U32_MASK))
                if v != 0:
                    ab[out] = k
                    ab[out + 1] = v
                    out += 2
            i += 2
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
        ab = self._buf
        bb = other._buf
        nb = other._n
        ib = 0
        ia = 0
        while ia < na:
            ka = ab[ia]
            w = ab[ia + 1] & _U32_MASK
            while ib < nb and bb[ib] < ka:
                ib += 2
            if ib < nb and bb[ib] == ka:
                w &= _U32_MASK ^ (bb[ib + 1] & _U32_MASK)
                ib += 2
            if w != 0:
                base = offset + (ka << 5)
                while w:
                    lsb = w & -w
                    out.append(base + (lsb.bit_length() - 1))
                    w &= w - 1
            ia += 2
        return out

    def diff_bitset_into(
            self,
            other_sparse: SparseBitIntSet,
            other_bitset: BitIntSet,
            out: array.array[int],
            offset: int = 0,
    ) -> int:
        """
        Write sorted `[x + offset for x in self if x not in other_sparse and x not in other_bitset]` into `out[0:cnt]`
        (caller guarantees `len(out)` suffices) and return `cnt`. Zero allocations and zero int boxing.
        """

        if len(out) == 0:
            return 0
        cnt = 0
        ow = other_bitset._words
        no = len(ow)
        m0 = other_sparse._r0 & _U32_MASK
        if no > 0:
            m0 |= ow[0] & _U32_MASK
        w = (self._r0 & _U32_MASK) & (_U32_MASK ^ m0)
        while w:
            out[cnt] = offset + ((w & -w).bit_length() - 1)
            cnt += 1
            w &= w - 1
        m1 = other_sparse._r1 & _U32_MASK
        if no > 1:
            m1 |= ow[1] & _U32_MASK
        w = (self._r1 & _U32_MASK) & (_U32_MASK ^ m1)
        if w:
            base = offset + 32
            while w:
                out[cnt] = base + ((w & -w).bit_length() - 1)
                cnt += 1
                w &= w - 1
        na = self._n
        if na == 0:
            return cnt
        ab = self._buf
        bb = other_sparse._buf
        nb = other_sparse._n
        ib = 0
        ia = 0
        while ia < na:
            ka = ab[ia]
            w = ab[ia + 1] & _U32_MASK
            while ib < nb and bb[ib] < ka:
                ib += 2
            if ib < nb and bb[ib] == ka:
                w &= _U32_MASK ^ (bb[ib + 1] & _U32_MASK)
                ib += 2
            if ka < no:
                w &= _U32_MASK ^ (ow[ka] & _U32_MASK)
            if w != 0:
                base = offset + (ka << 5)
                while w:
                    out[cnt] = base + ((w & -w).bit_length() - 1)
                    cnt += 1
                    w &= w - 1
            ia += 2
        return cnt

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
        ab = self._buf
        bb = other_sparse._buf
        nb = other_sparse._n
        ib = 0
        ia = 0
        while ia < na:
            ka = ab[ia]
            w = ab[ia + 1] & _U32_MASK
            while ib < nb and bb[ib] < ka:
                ib += 2
            if ib < nb and bb[ib] == ka:
                w &= _U32_MASK ^ (bb[ib + 1] & _U32_MASK)
                ib += 2
            if ka < no:
                w &= _U32_MASK ^ (ow[ka] & _U32_MASK)
            if w != 0:
                base = offset + (ka << 5)
                while w:
                    lsb = w & -w
                    out.append(base + (lsb.bit_length() - 1))
                    w &= w - 1
            ia += 2
        return out

    def diff_and_add_to_bitset(self, dst: BitIntSet, offset: int = 0) -> list[int]:
        """
        Compute `diff = self - dst`, add `self` into `dst` in place, and return sorted `[x + offset for x in diff]`.
        """

        ab = self._buf
        na = self._n
        r0 = self._r0 & _U32_MASK
        r1 = self._r1 & _U32_MASK
        if na > 0:
            need = ab[na - 2] + 1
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
            i = 0
            while i < na:
                k = ab[i]
                old = dw[k] & _U32_MASK
                d = (ab[i + 1] & _U32_MASK) & (_U32_MASK ^ old)
                if d != 0:
                    dw[k] = old | d
                    base = offset + (k << 5)
                    while d:
                        lsb = d & -d
                        out.append(base + (lsb.bit_length() - 1))
                        d &= d - 1
                i += 2
        return out

    def isdisjoint(self, other: SparseBitIntSet) -> bool:
        if (self._r0 & other._r0) != 0 or (self._r1 & other._r1) != 0:
            return False
        na = self._n
        nb = other._n
        if na == 0 or nb == 0:
            return True
        ab = self._buf
        bb = other._buf
        ia = 0
        ib = 0
        while ia < na and ib < nb:
            ka = ab[ia]
            kb = bb[ib]
            if ka == kb:
                if (ab[ia + 1] & bb[ib + 1]) != 0:
                    return False
                ia += 2
                ib += 2
            elif ka < kb:
                ia += 2
            else:
                ib += 2
        return True

    def equal(self, other: SparseBitIntSet) -> bool:
        if self._r0 != other._r0 or self._r1 != other._r1:
            return False
        na = self._n
        if na != other._n:
            return False
        if na == 0:
            return True
        ab = self._buf
        bb = other._buf
        for i in range(na):
            if ab[i] != bb[i]:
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
        buf = self._buf
        last = n - 2
        k = buf[last]
        w = buf[last + 1] & _U32_MASK
        lsb = w & -w
        rem = w ^ lsb
        if rem != 0:
            buf[last + 1] = rem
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
        buf = self._buf
        if start <= 64:
            i = 0
            start_w = 0
            mask0 = _U32_MASK
        else:
            start_w = start >> 5
            i = _bisect_u32_pair(buf, start_w, n)
            mask0 = (_U32_MASK << (start & 31)) & _U32_MASK
        while i < n:
            k = buf[i]
            w = buf[i + 1] & _U32_MASK
            if k == start_w:
                w &= mask0
            if w != 0:
                base = offset + (k << 5)
                while w:
                    lsb = w & -w
                    out.append(base + (lsb.bit_length() - 1))
                    w &= w - 1
            i += 2

    def to_list(self, start: int = 0, offset: int = 0) -> list[int]:
        out: list[int] = []
        self.extend_list(out, start, offset)
        return out

    def to_array_into(self, out: array.array[int], offset: int = 0) -> int:
        """
        Write sorted `[x + offset for x in self]` into `out[0:cnt]` and return `cnt`, or `-1` if `len(out)` is
        insufficient. Zero allocations and zero int boxing.
        """

        cap = len(out)
        cnt = 0
        w = self._r0 & _U32_MASK
        while w:
            if cnt >= cap:
                return -1
            out[cnt] = offset + ((w & -w).bit_length() - 1)
            cnt += 1
            w &= w - 1
        w = self._r1 & _U32_MASK
        if w:
            base = offset + 32
            while w:
                if cnt >= cap:
                    return -1
                out[cnt] = base + ((w & -w).bit_length() - 1)
                cnt += 1
                w &= w - 1
        n = self._n
        if n == 0:
            return cnt
        buf = self._buf
        i = 0
        while i < n:
            base = offset + (buf[i] << 5)
            w = buf[i + 1] & _U32_MASK
            while w:
                if cnt >= cap:
                    return -1
                out[cnt] = base + ((w & -w).bit_length() - 1)
                cnt += 1
                w &= w - 1
            i += 2
        return cnt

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
        buf = self._buf
        i = 0
        while i < n:
            base = buf[i] << 5
            w = buf[i + 1] & _U32_MASK
            while w:
                lsb = w & -w
                yield base | (lsb.bit_length() - 1)
                w &= w - 1
            i += 2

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
        buf = self._buf
        if start <= 64:
            i = 0
            start_w = 0
            mask0 = _U32_MASK
        else:
            start_w = start >> 5
            i = _bisect_u32_pair(buf, start_w, n)
            mask0 = (_U32_MASK << (start & 31)) & _U32_MASK
        while i < n:
            k = buf[i]
            w = buf[i + 1] & _U32_MASK
            if k == start_w:
                w &= mask0
            if w != 0:
                base = k << 5
                while w:
                    lsb = w & -w
                    yield base | (lsb.bit_length() - 1)
                    w &= w - 1
            i += 2

    def __repr__(self) -> str:
        if (n := len(self)) > 16:
            return f'SparseBitIntSet<len={n}>'
        return f'SparseBitIntSet({self.to_list()!r})'
