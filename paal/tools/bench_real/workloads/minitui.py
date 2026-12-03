"""Replay an editing session through the control, Vim bindings, viewport and screen-cell model."""
from omdev.minitui.controls.textarea import TextArea
from omdev.minitui.events.keys import Key
from omdev.minitui.events.keys import key_text
from omdev.minitui.events.types import KeyEvent
from omdev.minitui.events.types import PasteEvent
from omdev.minitui.screens.cells import Frame
from omdev.minitui.screens.cells import line_from_segments
from omdev.minitui.screens.diffs import FrameDiff
from omdev.minitui.screens.diffs import diff_frames
from omdev.minitui.text.styles import EMPTY_THEME


def _edit(width: int) -> tuple[str, list[FrameDiff]]:
    area = TextArea(prompt='> ', max_height=6)
    area.handle_event(PasteEvent('\n'.join(f'job {i}: waiting for the build to finish' for i in range(16))))
    previous = Frame(())
    updates = []
    for name in ('escape', 'g', 'g', 'w', 'd', 'w', 'u', '/', 'j', 'o', 'b', 'enter', 'n', 'j', 'A', '!'):
        key = Key(name)
        area.handle_event(KeyEvent(key, text=key_text(key)))
        lines = tuple(line_from_segments(row, EMPTY_THEME) for row in area.render(width))
        cursor = area.cursor(width)
        current = Frame(lines, cursor=cursor or (0, 0), cursor_visible=cursor is not None)
        updates.append(diff_frames(previous, current))
        previous = current
    return area.doc.text(), updates


def work(n: int) -> list[tuple[str, list[FrameDiff]]]:
    return [_edit(28 + i % 6) for i in range(n)]
