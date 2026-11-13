"""LOAD_SUPER_ATTR's forms: `super().name` without the super object, when `super` is the builtin."""
from ...mir.nodes import Ty
from ..layout import L
from ..site import Site
from ..site import uop
from .attr import frame_name


##


@uop('_LOAD_SUPER_ATTR_ATTR')
def _load_super_attr_attr(s: Site) -> None:
    # (global_super, class, self -- attr): `super` is the builtin and the class a class: the lookup a super object
    # would make, and the binding it would apply, made directly (_PySuper_Lookup) - which can run a descriptor's
    # __get__, and raise
    self_ = s.peek(0)
    class_ = s.peek(1)
    global_super = s.peek(2)
    s.exit_if(s.b.cmp('cnel', s.obj(global_super), L.super_type_addr, ty=Ty.W))
    class_o = s.obj(class_)
    flags = s.b.load(s.b.add(s.type_of(class_o), L.type_flags_offset), ty=Ty.L)
    s.exit_if(s.b.cmp('ceql', s.b.and_(flags, L.tpflags_type_subclass), 0, ty=Ty.W))
    name = frame_name(s, s.oparg >> 2)
    s.sync()
    attr_o = s.lo.call('_PySuper_Lookup', [(Ty.L, class_o), (Ty.L, s.obj(self_)), (Ty.L, name), (Ty.L, 0)])
    s.pop()
    s.pop()
    s.pop()
    s.close(self_)
    s.close(class_)
    s.close(global_super)
    s.settle()
    s.error_if_null(attr_o)
    s.push(s.b.sr_steal(attr_o))


@uop('_LOAD_SUPER_ATTR_METHOD')
def _load_super_attr_method(s: Site) -> None:
    # (global_super, class, self -- attr, self_or_null): `super().name(...)`. The lookup as above, but told to say
    # whether what it found is a method not yet bound (`method_found`: only asked of a self whose type reads
    # attributes the generic way). If so, self stays on the stack as the method's - its reference moved, not closed;
    # if not, self is closed and NULL is in its place.
    self_ = s.peek(0)
    class_ = s.peek(1)
    global_super = s.peek(2)
    s.exit_if(s.b.cmp('cnel', s.obj(global_super), L.super_type_addr, ty=Ty.W))
    class_o = s.obj(class_)
    flags = s.b.load(s.b.add(s.type_of(class_o), L.type_flags_offset), ty=Ty.L)
    s.exit_if(s.b.cmp('ceql', s.b.and_(flags, L.tpflags_type_subclass), 0, ty=Ty.W))
    name = frame_name(s, s.oparg >> 2)
    self_o = s.obj(self_)
    # int method_found = 0; ... tp_getattro == PyObject_GenericGetAttr ? &method_found : NULL
    found_at = s.lo.stack_words('rote_method_found', 1)
    s.b.store(0, found_at, ty=Ty.L)
    getattro = s.b.load(s.b.add(s.type_of(self_o), L.type_getattro_offset), ty=Ty.L)
    asked = s.b.cmp('ceql', getattro, s.lo.sym_addr('PyObject_GenericGetAttr'))
    s.sync()
    attr_o = s.lo.call(
        '_PySuper_Lookup', [(Ty.L, class_o), (Ty.L, self_o), (Ty.L, name), (Ty.L, s.b.mul(asked, found_at))])
    s.error_if_null(attr_o)  # ERROR_NO_POP: the inputs are the unwinder's
    found = s.b.cmp('cnel', s.b.load(found_at, ty=Ty.L, op='loaduw'), 0)
    # self_or_null = found ? self : NULL, and the other of the two is what is closed (closing NULL closes nothing)
    null = s.b.sr_null()
    self_or_null = s.b.add(null, s.b.mul(found, s.b.sub(self_, null)))
    given_up = s.b.add(self_, s.b.mul(found, s.b.sub(null, self_)))
    s.pop()
    s.pop()
    s.pop()
    s.push(s.b.sr_steal(attr_o))
    s.push(self_or_null)
    s.xclose(given_up)
    s.xclose(class_)
    s.xclose(global_super)
