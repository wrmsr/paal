"""
Whether the mapping merged by `DICT_MERGE 1` (`f(*args, **kwargs)`) was always an empty exact `dict`.

One word per `DICT_MERGE 1`: bit 0 marks an empty exact `dict` (`ob_type == dict && ma_used == 0`); bit 1 marks a
non-empty dict or non-exact-dict mapping. Only writes when a bit is newly set so hot multi-threaded Tier-1 sites do
not bounce cache lines.
"""
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ....cpy.layout import object_layout
from ....mir.nodes import Ty
from ...ir.values import Value
from ...lowering.assets import RuntimeAssets
from ...lowering.mirstate import MirEmitter
from ..probes import Lookup
from ..probes import Probe
from ..probes import kind


##


_OBJ = object_layout()


@kind
class EmptyDicts(Probe[int]):
    name = 'empty_dicts'

    def watches(self, instr: DecodedInstr) -> ta.Sequence[int] | None:
        if instr.opinfo.name == 'DICT_MERGE' and instr.oparg == 1:
            return (4,)  # ('callable', 'unused', 'unused', 'dict', 'update') -> update
        return None

    def words(self, instr: DecodedInstr) -> int:
        return 1

    def record(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            seen: ta.Sequence[Value],
            words: int,
    ) -> None:
        b = mir.b
        obj = mir.obj(seen[0])
        w = b.copy(words)
        cur = b.load(w, ty=Ty.L, atomic='relaxed')
        is_dict, is_empty, set_empty, non_empty, set_non, done = (
            mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(),
        )
        b.jnz(
            b.cmp('ceql', b.load(b.add(obj, _OBJ.ob_type_offset), ty=Ty.L), _OBJ.dict_type_addr, ty=Ty.W),
            is_dict,
            non_empty,
        )
        b.block(is_dict)
        b.jnz(
            b.cmp('ceql', b.load(b.add(obj, _OBJ.dict_used_offset), ty=Ty.L, atomic='relaxed'), 0, ty=Ty.W),
            is_empty,
            non_empty,
        )
        b.block(is_empty)
        b.jnz(b.cmp('cnel', b.and_(cur, 1, ty=Ty.L), 0, ty=Ty.W), done, set_empty)
        b.block(set_empty)
        b.store(b.or_(cur, 1, ty=Ty.L), w, ty=Ty.L, atomic='relaxed')
        b.jmp(done)
        b.block(non_empty)
        b.jnz(b.cmp('cnel', b.and_(cur, 2, ty=Ty.L), 0, ty=Ty.W), done, set_non)
        b.block(set_non)
        b.store(b.or_(cur, 2, ty=Ty.L), w, ty=Ty.L, atomic='relaxed')
        b.jmp(done)
        b.block(done)

    def read(self, words: ta.Sequence[int], look: Lookup) -> int:
        return int(words[0])
