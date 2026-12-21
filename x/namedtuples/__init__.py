globals()['NamedTuple'] = _self_patching_global_proxy('NamedTuple', 'make_namedtuple')
globals()['NamedTuple'].__mro_entries__ = lambda bases: _namedtuple_mro_entries(bases)
