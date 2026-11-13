"""LOAD_GLOBAL's forms: a global or a builtin read from the dict entry the interpreter found it in."""
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value
from ..layout import L
from ..site import Site
from ..site import uop
from .attr import guard_shared
from .attr import keys_at_version
from .attr import new_ref_from
from .attr import unicode_entry


##


def _frame_dict(s: Site, offset: int) -> Temp:
    # GLOBALS() / BUILTINS(): the running frame's
    return s.b.load(s.b.add(s.lo.frame, offset), ty=Ty.L)


def _keys(s: Site, dict_o: Value, version: Value) -> Temp:
    # the dict exactly a dict (and marked shared: attr.guard_shared), its keys at the version the specializer saw -
    # with it, every name the keys had then is at the entry it had
    s.exit_if(s.b.cmp('cnel', s.type_of(dict_o), L.dict_type_addr, ty=Ty.W))
    guard_shared(s, dict_o)
    return keys_at_version(s, dict_o, version)


def _push_entry(s: Site, keys: Value, index: Value) -> None:
    # (-- res): a new reference to the value of entry `index`, if it still has one
    s.push(new_ref_from(s, s.b.add(unicode_entry(s, keys, index), L.unicode_entry_value_offset)))


@uop('_NOP')
def _nop(s: Site) -> None:
    pass


@uop('_LOAD_GLOBAL_MODULE')
def _load_global_module(s: Site, version: Temp, index: Temp) -> None:
    _push_entry(s, _keys(s, _frame_dict(s, L.frame_globals_offset), version), index)


@uop('_GUARD_GLOBALS_VERSION')
def _guard_globals_version(s: Site, version: Temp) -> None:
    # (--): the globals as they were when the name was not among them
    _keys(s, _frame_dict(s, L.frame_globals_offset), version)


@uop('_LOAD_GLOBAL_BUILTINS')
def _load_global_builtins(s: Site, version: Temp, index: Temp) -> None:
    _push_entry(s, _keys(s, _frame_dict(s, L.frame_builtins_offset), version), index)
