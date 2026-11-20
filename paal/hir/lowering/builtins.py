"""
Instructions on objects of the builtin types: strs compared, a dict known to be empty.
"""
from ...cpy.layout import object_layout
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import GuardEmptyDict
from ..ir.ops import StrEqual
from .rules import Emitter
from .rules import lowers


##


_OBJ = object_layout()


@lowers(StrEqual)
def _str_equal(e: Emitter, op: StrEqual) -> MirValue | None:
    # _PyUnicode_Equal: 1 where the two are the same str or hold the same text - the object first, so the one-
    # character strs the interpreter keeps one of are settled there - else 0.
    b = e.b
    equal = check.not_none(b.call(
        e.helper('_PyUnicode_Equal'), [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))], ty=Ty.W))
    return b.cmp('ceqw' if op.negate else 'cnew', equal, 0, ty=Ty.W)


@lowers(GuardEmptyDict)
def _guard_empty_dict(e: Emitter, op: GuardEmptyDict) -> MirValue | None:
    # exactly a dict (a subclass may say anything of its keys), holding nothing - read as the interpreter's own
    # merge would read it, at some moment
    b = e.b
    obj = e.obj(op.args[0])
    state = check.not_none(op.state)
    e.must(b.cmp('ceql', b.load(b.add(obj, _OBJ.ob_type_offset), ty=Ty.L), _OBJ.dict_type_addr, ty=Ty.W), state)
    e.must(b.cmp('ceql', b.load(b.add(obj, _OBJ.dict_used_offset), ty=Ty.L), 0, ty=Ty.W), state)
    return None
