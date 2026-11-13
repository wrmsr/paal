"""Every micro-op emitter is pinned to the definition it was transcribed from (paal.rote.pins)."""
from .. import dsl
from .. import pins
from ..site import UOPS
from ..site import supported


def test_every_emitter_is_pinned_to_its_definition() -> None:
    assert not pins.stale(), (
        f'{pins.stale()}: read each of these micro-ops against its emitter, then python -m paal.rote.pins')


def test_the_forms_that_get_fast_paths() -> None:
    forms = dsl.forms()
    have = sorted(n for n, f in forms.items() if supported(f))
    assert have, 'no form has every micro-op emitted'
    # a micro-op registered that no form uses is a typo'd name, or a form's other micro-ops forgotten
    used = {p.uop for f in forms.values() for p in f.parts}
    assert set(UOPS) <= used, sorted(set(UOPS) - used)
