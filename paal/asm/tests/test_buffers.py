import enum

import pytest

from ..buffers import CodeBuffer
from ..buffers import RelaxableItem
from ..errors import LabelError
from ..labels import Label
from ..lite.relocations import RelocationKind
from ..relocations import Relocation


class DummyRelocationKind(RelocationKind):
    ABS = enum.auto()


class ToyJump(RelaxableItem):
    """2-byte (op + s8) short form, 5-byte (op + s32) long form, like amd64 jmp."""

    def __init__(self, target):
        super().__init__()
        self.target = target
        self.long = False

    def size(self):
        return 5 if self.long else 2

    def relax(self, offset, resolve):
        if self.long:
            return False
        delta = resolve(self.target) - (offset + 2)
        if not -128 <= delta <= 127:
            self.long = True
            return True
        return False

    def encode(self, offset, resolve):
        delta = resolve(self.target) - (offset + self.size())
        if self.long:
            return b'\xe9' + (delta & 0xffffffff).to_bytes(4, 'little')
        assert -128 <= delta <= 127
        return b'\xeb' + bytes([delta & 0xff])


def test_put_and_labels():
    buf = CodeBuffer()
    l0 = buf.new_label('start')
    buf.bind(l0)
    buf.put(b'\x01\x02\x03')
    l1 = buf.new_label('end')
    buf.bind(l1)

    frag = buf.finish()
    assert frag.data == b'\x01\x02\x03'
    assert frag.label_offsets[l0] == 0
    assert frag.label_offsets[l1] == 3
    assert frag.named_label_offsets() == {'start': 0, 'end': 3}


def test_rebind_fails():
    buf = CodeBuffer()
    l = buf.new_label()
    buf.bind(l)
    with pytest.raises(LabelError):
        buf.bind(l)


def test_patch():
    buf = CodeBuffer()
    target = buf.new_label()
    buf.put_patch(4, lambda off, resolve: resolve(target).to_bytes(4, 'little'))
    buf.put(b'\xaa' * 3)
    buf.bind(target)

    frag = buf.finish()
    assert frag.data == (7).to_bytes(4, 'little') + b'\xaa' * 3


def test_patch_unbound_label_fails():
    buf = CodeBuffer()
    target = Label('nowhere')
    buf.put_patch(4, lambda off, resolve: resolve(target).to_bytes(4, 'little'))
    with pytest.raises(LabelError):
        buf.finish()


def test_relaxable_stays_short():
    buf = CodeBuffer()
    target = buf.new_label()
    j = ToyJump(target)
    buf.put_relaxable(j)
    buf.put(b'\x00' * 10)
    buf.bind(target)

    frag = buf.finish()
    assert not j.long
    assert frag.data[:2] == b'\xeb\x0a'
    assert len(frag.data) == 12


def test_relaxable_grows_long():
    buf = CodeBuffer()
    target = buf.new_label()
    j = ToyJump(target)
    buf.put_relaxable(j)
    buf.put(b'\x00' * 200)
    buf.bind(target)

    frag = buf.finish()
    assert j.long
    assert frag.data[0] == 0xe9
    assert int.from_bytes(frag.data[1:5], 'little') == 200
    assert len(frag.data) == 205


def test_relaxation_cascade():
    # jb's backward distance only overflows on its own; ja's forward distance only overflows once jb has grown.
    buf = CodeBuffer()
    top = buf.new_label('top')
    bottom = buf.new_label('bottom')

    buf.bind(top)
    buf.put(b'\x00' * 65)
    ja = ToyJump(bottom)
    buf.put_relaxable(ja)
    buf.put(b'\x00' * 62)
    jb = ToyJump(top)
    buf.put_relaxable(jb)
    buf.put(b'\x00' * 62)
    buf.bind(bottom)

    frag = buf.finish()
    assert jb.long  # -(65 + 2 + 62 + 2) = -131 overflows immediately
    assert ja.long  # 62 + 5 + 62 = 129 overflows only after jb grows

    # verify the encoded deltas resolve to the right offsets
    ja_off = 65
    jb_off = 65 + 5 + 62
    bottom_off = 65 + 5 + 62 + 5 + 62
    assert frag.label_offsets[bottom] == bottom_off
    ja_delta = int.from_bytes(frag.data[ja_off + 1:ja_off + 5], 'little')
    assert ja_off + 5 + ja_delta == bottom_off
    jb_delta = int.from_bytes(frag.data[jb_off + 1:jb_off + 5], 'little') - (1 << 32)
    assert jb_off + 5 + jb_delta == 0


def test_alignment():
    buf = CodeBuffer()
    buf.put(b'\x01')
    buf.align(4)
    buf.put(b'\x02')
    buf.align(4, lambda n: b'\x90' * n)
    l = buf.new_label()
    buf.bind(l)

    frag = buf.finish()
    assert frag.data == b'\x01\x00\x00\x00\x02\x90\x90\x90'
    assert frag.label_offsets[l] == 8


def test_relocations_shift():
    buf = CodeBuffer()
    buf.put(b'\x00' * 3)
    buf.put(b'\xff' * 8, [Relocation(0, DummyRelocationKind.ABS, 'somewhere', 5)])

    frag = buf.finish()
    assert len(frag.relocations) == 1
    r = frag.relocations[0]
    assert r.offset == 3
    assert r.target == 'somewhere'
    assert r.addend == 5


def test_label_targeted_relocation():
    buf = CodeBuffer()
    l = buf.new_label()
    buf.put(b'\x00' * 8, [Relocation(0, DummyRelocationKind.ABS, l, 0)])
    buf.bind(l)

    frag = buf.finish()
    assert frag.relocations[0].target is l
    assert frag.label_offsets[l] == 8


def test_label_targeted_relocation_unbound_fails():
    buf = CodeBuffer()
    l = Label()
    buf.put(b'\x00' * 8, [Relocation(0, DummyRelocationKind.ABS, l, 0)])
    with pytest.raises(LabelError):
        buf.finish()


def test_label_boundaries_survive_alignment_relaxation_and_append():
    buf = CodeBuffer()
    start, aligned, alias, tail = (buf.new_label() for _ in range(4))
    buf.bind(start)
    buf.put_relaxable(ToyJump(tail))
    buf.align(4)
    buf.bind(aligned)
    buf.bind(alias)
    buf.put(bytes(127))
    buf.bind(tail)
    first = buf.finish()
    assert first.label_offsets == {start: 0, aligned: 8, alias: 8, tail: 135}
    assert first.data == b'\xe9' + (130).to_bytes(4, 'little') + bytes(130)
    # A label on the final boundary still points there when more bytes are appended.
    buf.put(b'a')
    second = buf.finish()
    assert second.label_offsets == first.label_offsets
    assert second.data == first.data + b'a'


def test_final_relaxable_grows_before_end_label():
    buf = CodeBuffer()
    start, end = buf.new_label(), buf.new_label()
    buf.bind(start)
    buf.put(bytes(127))
    buf.put_relaxable(ToyJump(start))
    buf.bind(end)
    frag = buf.finish()
    assert frag.label_offsets[end] == len(frag.data) == 132
    assert frag.data[-5:] == b'\xe9' + (-132).to_bytes(4, 'little', signed=True)
