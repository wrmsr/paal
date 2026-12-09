# ruff: noqa: SLF001 I001
import abc
import annotationlib
import builtins
import dataclasses as _dc
import inspect
import itertools
import reprlib
import sys
import types
import typing as ta

from dataclasses import (  # type: ignore[attr-defined]  # noqa
    FrozenInstanceError,
    _HAS_DEFAULT_FACTORY_CLASS,  # noqa
    _HAS_DEFAULT_FACTORY,  # noqa

    MISSING,

    KW_ONLY,

    _EMPTY_METADATA,  # noqa

    _FIELD_BASE,  # noqa
    _FIELD,  # noqa
    _FIELD_CLASSVAR,  # noqa
    _FIELD_INITVAR,  # noqa

    _FIELDS,  # noqa
    _PARAMS,  # noqa
    _POST_INIT_NAME,  # noqa

    _ATOMIC_TYPES,  # noqa

    _ANY_MARKER,  # noqa

    InitVar,
    _DataclassParams,  # noqa

    Field,
    field,

    _fields_in_init_order,  # noqa
    _make_annotate_function,  # noqa
    _is_kw_only,  # noqa
    _get_type_from_annotation,  # noqa
    _get_field,  # noqa
    _set_new_attribute,  # noqa
    _hash_set_none,  # noqa
    _hash_add,  # noqa
    _hash_exception,  # noqa
    _hash_action,  # noqa
    _auto_docstring,  # noqa
    _add_slots,  # noqa
    _get_slots,  # noqa
    _dataclass_getstate,  # noqa
    _dataclass_setstate,  # noqa
    _update_func_cell_for__class__,  # noqa

    fields,
    _is_dataclass_instance,  # noqa
    is_dataclass,
    asdict,
    astuple,

    make_dataclass,

    # Overwritten
    replace,
    dataclass,
)

from . import check
from .cached import cached_nullary


T = ta.TypeVar('T')


####


# https://github.com/python/cpython/blob/b703b2c5e704341d61e367b9b940b77ed11dded0/Lib/dataclasses.py
#
# PYTHON SOFTWARE FOUNDATION LICENSE VERSION 2
# --------------------------------------------
#
# 1. This LICENSE AGREEMENT is between the Python Software Foundation ("PSF"), and the Individual or Organization
# ("Licensee") accessing and otherwise using this software ("Python") in source or binary form and its associated
# documentation.
#
# 2. Subject to the terms and conditions of this License Agreement, PSF hereby grants Licensee a nonexclusive,
# royalty-free, world-wide license to reproduce, analyze, test, perform and/or display publicly, prepare derivative
# works, distribute, and otherwise use Python alone or in any derivative version, provided, however, that PSF's License
# Agreement and PSF's notice of copyright, i.e., "Copyright (c) 2001 Python Software Foundation; All Rights Reserved"
# are retained in Python alone or in any derivative version prepared by Licensee.
#
# 3. In the event Licensee prepares a derivative work that is based on or incorporates Python or any part thereof, and
# wants to make the derivative work available to others as provided herein, then Licensee hereby agrees to include in
# any such work a brief summary of the changes made to Python.
#
# 4. PSF is making Python available to Licensee on an "AS IS" basis. PSF MAKES NO REPRESENTATIONS OR WARRANTIES, EXPRESS
# OR IMPLIED. BY WAY OF EXAMPLE, BUT NOT LIMITATION, PSF MAKES NO AND DISCLAIMS ANY REPRESENTATION OR WARRANTY OF
# MERCHANTABILITY OR FITNESS FOR ANY PARTICULAR PURPOSE OR THAT THE USE OF PYTHON WILL NOT INFRINGE ANY THIRD PARTY
# RIGHTS.
#
# 5. PSF SHALL NOT BE LIABLE TO LICENSEE OR ANY OTHER USERS OF PYTHON FOR ANY INCIDENTAL, SPECIAL, OR CONSEQUENTIAL
# DAMAGES OR LOSS AS A RESULT OF MODIFYING, DISTRIBUTING, OR OTHERWISE USING PYTHON, OR ANY DERIVATIVE THEREOF, EVEN IF
# ADVISED OF THE POSSIBILITY THEREOF.
#
# 6. This License Agreement will automatically terminate upon a material breach of its terms and conditions.
#
# 7. Nothing in this License Agreement shall be deemed to create any relationship of agency, partnership, or joint
# venture between PSF and Licensee. This License Agreement does not grant permission to use PSF trademarks or trade name
# in a trademark sense to endorse or promote products or services of Licensee, or any third party.
#
# 8. By copying, installing or otherwise using Python, Licensee agrees to be bound by the terms and conditions of this
# License Agreement.


class _FuncBuilder:
    def __init__(self, globals: dict[str, ta.Any]) -> None:  # noqa
        super().__init__()

        self.names: list[str] = []
        self.src: list[str] = []
        self.globals = globals
        self.locals: dict[str, ta.Any] = {}
        self.overwrite_errors: dict[str, bool | str] = {}
        self.unconditional_adds: dict[str, bool] = {}
        self.method_annotations: dict[str, tuple[ta.Sequence[str], ta.Any]] = {}

    def add_fn(
            self,
            name: str,
            params: ta.Sequence[str],
            body: ta.Sequence[str],
            *,
            locals: ta.Mapping[str, ta.Any] | None = None,  # noqa
            return_type: ta.Any = MISSING,
            overwrite_error: bool | str = False,
            unconditional_add: bool = False,
            decorator: str | None = None,
            annotation_fields: ta.Sequence[str] | None = None,
    ) -> None:
        if locals is not None:
            self.locals.update(locals)

        # Keep track if this method is allowed to be overwritten if it already exists in the class. The error is
        # method-specific, so keep it with the name. We'll use this when we generate all of the functions in the
        # add_fns_to_class call. overwrite_error is either True, in which case we'll raise an error, or it's a string,
        # in which case we'll raise an error and append this string.
        if overwrite_error:
            self.overwrite_errors[name] = overwrite_error

        # Should this function always overwrite anything that's already in the class?  The default is to not overwrite a
        # function that already exists.
        if unconditional_add:
            self.unconditional_adds[name] = True

        if self.names:
            self.src.append('')
        self.names.append(name)

        if annotation_fields is not None:
            self.method_annotations[name] = (annotation_fields, return_type)

        if len(params) < 2:
            proto_lines = [f'    def {name}({", ".join(params)}):']
        else:
            proto_lines = [
                f'    def {name}(',
                *[f'        {p},' for p in params],
                '    ):',
            ]

        # Compute the text of the entire function, add it to the text we're generating.
        self.src.append('\n'.join([
            *([f'    {decorator}'] if decorator else []),
            *proto_lines,
            *body,
        ]))

    def add_fns_to_class(self, cls: type) -> None:
        # The locals they use.
        if not self.locals:
            proto_lines = ['def __create_fn__():']
        else:
            proto_lines = [
                'def __create_fn__(',
                *[f'    {n},' for n in self.locals],
                '):',
            ]

        # The names of all of the functions, used for the return value of the outer function.  Need to handle the
        # 0-tuple specially.
        if not self.names:
            return_lines = ['    return ()']
        else:
            return_lines = [
                '    return (',
                *[f'        {n},' for n in self.names],
                '    )',
            ]

        # txt is the entire function we're going to execute, including the bodies of the functions we're defining.
        # Here's a greatly simplified version:
        # def __create_fn__():
        #     def __init__(self, x, y):
        #         self.x = x
        #         self.y = y
        #     @recursive_repr
        #     def __repr__(self):
        #         return f"cls(x={self.x!r},y={self.y!r})"
        #     return __init__,__repr__

        txt = '\n'.join([
            *proto_lines,
            *self.src,
            *([''] if self.src else []),
            *return_lines,
        ])

        ns: dict[str, ta.Any] = {}
        exec(txt, self.globals, ns)
        fns = ns['__create_fn__'](**self.locals)

        # Now that we've generated the functions, assign them into cls.
        for name, fn in zip(self.names, fns):
            fn.__qualname__ = f'{cls.__qualname__}.{fn.__name__}'

            try:
                annotation_fields, return_type = self.method_annotations[name]
            except KeyError:
                pass
            else:
                annotate_fn = _make_annotate_function(cls, name, annotation_fields, return_type)
                fn.__annotate__ = annotate_fn

            if self.unconditional_adds.get(name, False):
                setattr(cls, name, fn)
            else:
                already_exists = _set_new_attribute(cls, name, fn)

                # See if it's an error to overwrite this particular function.
                if already_exists and (msg_extra := self.overwrite_errors.get(name)):
                    error_msg = f'Cannot overwrite attribute {fn.__name__} in class {cls.__name__}'
                    if msg_extra is not True:
                        error_msg = f'{error_msg} {msg_extra}'

                    raise TypeError(error_msg)


class _ClassProcessor:
    def __init__(
            self,
            cls: type,
            params: _DataclassParams,
    ) -> None:
        super().__init__()

        self._cls = cls
        self._params = params

    @property
    def cls(self) -> type:
        return self._cls

    @property
    def params(self) -> _DataclassParams:
        return self._params

    ##
    # Fields

    @cached_nullary
    def fields_by_name(self) -> ta.Mapping[str, Field]:
        # Now that dicts retain insertion order, there's no reason to use an ordered dict. I am leveraging that ordering
        # here, because derived class fields overwrite base class fields, but the order is defined by the base class,
        # which is found first.
        fields: dict[str, Field] = {}
        for b in self._cls.__mro__[-1:0:-1]:
            base_fields = getattr(b, _FIELDS, None)
            if base_fields is not None:
                for f in base_fields.values():
                    fields[f.name] = f

        # Annotations defined specifically in this class (not in base classes).
        #
        # Fields are found from cls_annotations, which is guaranteed to be ordered. Default values are from class
        # attributes, if a field has a default. If the default value is a Field(), then it contains additional info
        # beyond (and possibly including) the actual default value. Pseudo-fields ClassVars and InitVars are included,
        # despite the fact that they're not real fields. That's dealt with later.
        cls = self._cls
        cls_annotations = annotationlib.get_annotations(cls, format=annotationlib.Format.FORWARDREF)

        # Now find fields in our class. While doing so, validate some things, and set the default values (as class
        # attributes) where we can.
        cls_fields: list[Field] = []
        # Get a reference to this module for the _is_kw_only() test.
        kw_only = self._params.kw_only
        kw_only_seen = False
        for name, ty in cls_annotations.items():
            # See if this is a marker to change the value of kw_only.
            if isinstance(ty, str):
                a_type_annotation = _get_type_from_annotation(ty, cls)
            else:
                a_type_annotation = ty
            if _is_kw_only(a_type_annotation, _dc):
                # Switch the default to kw_only=True, and ignore this annotation: it's not a real field.
                if kw_only_seen:
                    raise TypeError(f'{name!r} is KW_ONLY, but KW_ONLY has already been specified')
                kw_only_seen = True
                kw_only = True
            else:
                # Otherwise it's a field of some type.
                cls_fields.append(_get_field(cls, name, ty, kw_only))

        for f in cls_fields:
            fields[f.name] = f

            # If the class attribute (which is the default value for this field) exists and is of type 'Field', replace
            # it with the real default. This is so that normal class introspection sees a real default value, not a
            # Field.
            if isinstance(getattr(cls, f.name, None), Field):
                if f.default is MISSING:
                    # If there's no default, delete the class attribute. This happens if we specify field(repr=False),
                    # for example (that is, we specified a field object, but no default value). Also if we're using a
                    # default factory. The class attribute should not be set at all in the post-processed class.
                    delattr(cls, f.name)
                else:
                    setattr(cls, f.name, f.default)

        # Do we have any Field members that don't also have annotations?
        for name, value in cls.__dict__.items():
            if isinstance(value, Field) and name not in cls_annotations:
                raise TypeError(f'{name!r} is a field but has no type annotation')

        return fields

    @cached_nullary
    def all_fields(self) -> ta.Sequence[Field]:
        return list(self.fields_by_name().values())

    @cached_nullary
    def instance_fields(self) -> ta.Sequence[Field]:
        # Get the fields as a list, and include only real fields.
        return [
            f
            for f in self.fields_by_name().values()
            if f._field_type is _FIELD  # type: ignore[attr-defined]
        ]

    @cached_nullary
    def all_init_fields(self) -> ta.Sequence[Field]:
        # Include InitVars and regular fields (so, not ClassVars). This is initialized here, outside of the "if init:"
        # test, because std_init_fields is used with match_args, below.
        return [
            f
            for f in self.all_fields()
            if f._field_type in (_FIELD, _FIELD_INITVAR)  # type: ignore[attr-defined]
        ]

    class FieldsInInitOrder(ta.NamedTuple):
        std_init_fields: ta.Sequence[Field]
        kw_only_init_fields: ta.Sequence[Field]

    @cached_nullary
    def fields_in_init_order(self) -> FieldsInInitOrder:
        (std_init_fields, kw_only_init_fields) = _fields_in_init_order(self.all_init_fields())
        return _ClassProcessor.FieldsInInitOrder(
            std_init_fields,
            kw_only_init_fields,
        )

    ##
    # Funcs

    @cached_nullary
    def _func_builder(self) -> _FuncBuilder:
        if self._cls.__module__ in sys.modules:
            fn_globals = sys.modules[self._cls.__module__].__dict__
        else:
            # Theoretically this can happen if someone writes a custom string to cls.__module__. In which case such
            # dataclass won't be fully introspectable (w.r.t. typing.get_type_hints) but will still function correctly.
            fn_globals = {}

        return _FuncBuilder(fn_globals)

    def _field_assign(
            self,
            name: str,
            value: str,
            self_name: str,
    ) -> str:
        # If we're a frozen class, then assign to our fields in __init__ via object.__setattr__. Otherwise, just use a
        # simple assignment.
        #
        # self_name is what "self" is called in this function: don't hard-code "self", since that might be a field name.
        if self._params.frozen:
            return f'        __dataclass_builtins_object_setattr__({self_name}, {name!r}, {value})'
        return f'        {self_name}.{name} = {value}'

    def _field_init(
            self,
            f: Field,
            fn_locals: dict[str, ta.Any],  # noqa
            self_name: str,
    ) -> str | None:
        # Return the text of the line in the body of __init__ that will initialize this field.

        default_name = f'__dataclass_dflt_{f.name}__'
        if f.default_factory is not MISSING:
            if f.init:
                # This field has a default factory. If a parameter is given, use it. If not, call the factory.
                fn_locals[default_name] = f.default_factory
                value = (
                    f'{default_name}() '
                    f'if {f.name} is __dataclass_HAS_DEFAULT_FACTORY__ '
                    f'else {f.name}'
                )

            else:
                # This is a field that's not in the __init__ params, but has a default factory function. It needs to be
                # initialized here by calling the factory function, because there's no other way to initialize it.

                # For a field initialized with a default=defaultvalue, the class dict just has the default value
                # (cls.fieldname=defaultvalue). But that won't work for a default factory, the factory must be called in
                # __init__ and we must assign that to self.fieldname. We can't fall back to the class dict's value, both
                # because it's not set, and because it might be different per-class (which, after all, is why we have a
                # factory function!).

                fn_locals[default_name] = f.default_factory
                value = f'{default_name}()'

        else:
            # No default factory.
            if f.init:
                if f.default is MISSING:
                    # There's no default, just do an assignment.
                    value = f.name
                elif f.default is not MISSING:
                    fn_locals[default_name] = f.default
                    value = f.name
            else:
                # If the class has slots, then initialize this field.
                if self._params.slots and f.default is not MISSING:
                    fn_locals[default_name] = f.default
                    value = default_name
                else:
                    # This field does not need initialization: reading from it will just use the class attribute that
                    # contains the default. Signify that to the caller by returning None.
                    return None

        # Only test this now, so that we can create variables for the default. However, return None to signify that
        # we're not going to actually do the assignment statement for InitVars.
        if f._field_type is _FIELD_INITVAR:  # type: ignore[attr-defined]
            return None

        # Now, actually generate the field assignment.
        return self._field_assign(f.name, value, self_name)  # noqa

    def _init_param(self, f: Field) -> str:
        # Return the __init__ parameter string for this field. For example, the equivalent of 'x:int=3' (except instead
        # of 'int', reference a variable set to int, and instead of '3', reference a variable set to 3).
        if f.default is MISSING and f.default_factory is MISSING:
            # There's no default, and no default_factory, just output the variable name and type.
            default = ''

        elif f.default is not MISSING:
            # There's a default, this will be the name that's used to look it up.
            default = f'=__dataclass_dflt_{f.name}__'

        elif f.default_factory is not MISSING:
            # There's a factory function. Set a marker.
            default = '=__dataclass_HAS_DEFAULT_FACTORY__'

        return f'{f.name}{default}'  # noqa

    def _init_fn(self) -> None:
        # fields contains both real fields and InitVar pseudo-fields.
        fields = self.all_init_fields()
        std_fields, kw_only_fields = self.fields_in_init_order()

        # The name to use for the "self" param in __init__. Use "self" if possible.
        self_name = '__dataclass_self__' if 'self' in self.fields_by_name() else 'self'

        # Make sure we don't have fields without defaults following fields with defaults. This actually would be caught
        # when exec-ing the function source code, but catching it here gives a better error message, and future-proofs
        # us in case we build up the function using ast.

        seen_default: Field | None = None
        for f in std_fields:
            # Only consider the non-kw-only fields in the __init__ call.
            if f.init:
                if not (f.default is MISSING and f.default_factory is MISSING):
                    seen_default = f
                elif seen_default:
                    raise TypeError(f'non-default argument {f.name!r} follows default argument {seen_default.name!r}')

        annotation_fields = [f.name for f in fields if f.init]

        fn_locals: dict[str, ta.Any] = {
            '__dataclass_HAS_DEFAULT_FACTORY__': _HAS_DEFAULT_FACTORY,
            '__dataclass_builtins_object_setattr__': object.__setattr__,
        }

        body_lines: list[str] = []
        for f in fields:
            line = self._field_init(f, fn_locals, self_name)
            # line is None means that this field doesn't require initialization (it's a pseudo-field). Just skip it.
            if line:
                body_lines.append(line)

        # Does this class have a post-init function?
        if hasattr(self._cls, _POST_INIT_NAME):
            params_str = ', '.join(
                f.name
                for f in fields
                if f._field_type is _FIELD_INITVAR  # type: ignore[attr-defined]
            )
            body_lines.append(f'        {self_name}.{_POST_INIT_NAME}({params_str})')

        # If no body lines, use 'pass'.
        if not body_lines:
            body_lines = ['        pass']

        _init_params = [self._init_param(f) for f in std_fields]
        if kw_only_fields:
            # Add the keyword-only args. Because the * can only be added if there's at least one keyword-only arg, there
            # needs to be a test here (instead of just concatenating the lists together).
            _init_params += ['*']
            _init_params += [self._init_param(f) for f in kw_only_fields]

        self._func_builder().add_fn(
            '__init__',
            [self_name, *_init_params],
            body_lines,
            locals=fn_locals,
            return_type=None,
            annotation_fields=annotation_fields,
        )

    def _frozen_set_del_attr(self) -> None:
        fields = self.instance_fields()

        fn_locals = {
            '__class__': self._cls,
            'FrozenInstanceError': FrozenInstanceError,
            'frozen_field_names': frozenset(f.name for f in fields),
        }

        condition = 'type(self) is __class__'
        if fields:
            condition += ' or name in frozen_field_names'

        self._func_builder().add_fn(
            '__setattr__',
            ('self', 'name', 'value'),
            [
                f'        if {condition}:',
                '            raise FrozenInstanceError(f"cannot assign to field {name!r}")',
                f'        super(__class__, self).__setattr__(name, value)',
            ],
            locals=fn_locals,
            overwrite_error=True,
        )

        self._func_builder().add_fn(
            '__delattr__',
            ('self', 'name'),
            [
                f'        if {condition}:',
                '            raise FrozenInstanceError(f"cannot delete field {name!r}")',
                f'        super(__class__, self).__delattr__(name)',
            ],
            locals=fn_locals,
            overwrite_error=True,
        )

    def _repr_fn(self) -> None:
        flds = [f for f in self.instance_fields() if f.repr]
        self._func_builder().add_fn(
            '__repr__',
            ('self',),
            ['        return f"{self.__class__.__qualname__}()"'] if not flds else
            [
                '        return (',
                '            f"{self.__class__.__qualname__}("',
                *[
                    f'            f"{f.name}={{self.{f.name}!r}}{", " if i < len(flds) - 1 else ""}"'
                    for i, f in enumerate(flds)
                ],
                '            ")"',
                '        )',
            ],
            locals={'__dataclasses_recursive_repr': reprlib.recursive_repr},
            decorator='@__dataclasses_recursive_repr()',
        )

    def _eq_fn(self) -> None:
        # Create __eq__ method. There's no need for a __ne__ method, since python will call __eq__ and negate it.
        cmp_fields = [f for f in self.instance_fields() if f.compare]

        if not cmp_fields:
            field_comparisons = ['            return True']
        else:
            field_comparisons = [
                '            return (',
                *[
                    f'                self.{f.name} == other.{f.name}{" and" if i < len(cmp_fields) - 1 else ""}'
                    for i, f in enumerate(cmp_fields)
                ],
                '            )',
            ]

        self._func_builder().add_fn(
            '__eq__',
            ('self', 'other'),
            [
                '        if self is other:',
                '            return True',
                '        if other.__class__ is self.__class__:',
                *field_comparisons,
                '        return NotImplemented',
            ],
        )

    def _order_fns(self) -> None:
        # Create and set the ordering methods.
        flds = [f for f in self.instance_fields() if f.compare]

        self_tuple = [f'                self.{f.name},' for f in flds]
        other_tuple = [f'                other.{f.name},' for f in flds]

        for name, op in [
            ('__lt__', '<'),
            ('__le__', '<='),
            ('__gt__', '>'),
            ('__ge__', '>='),
        ]:
            if not flds:
                order_lines = [f'            return () {op} ()']
            else:
                order_lines = [
                    '            return (',
                    *self_tuple,
                    f'            ) {op} (',
                    *other_tuple,
                    '            )',
                ]

            # Create a comparison function. If the fields in the object are named 'x' and 'y', then self_tuple is
            # the string '(self.x,self.y)' and other_tuple is the string '(other.x,other.y)'.
            self._func_builder().add_fn(
                name,
                ('self', 'other'),
                [
                    '        if other.__class__ is self.__class__:',
                    *order_lines,
                    '        return NotImplemented',
                ],
                overwrite_error='Consider using functools.total_ordering',
            )

    def _handle_hash(self) -> None:
        cls = self._cls

        # Was this class defined with an explicit __hash__? Note that if __eq__ is defined in this class, then python
        # will automatically set __hash__ to None. This is a heuristic, as it's possible that such a __hash__ == None
        # was not auto-generated, but it's close enough.
        class_hash = cls.__dict__.get('__hash__', MISSING)
        has_explicit_hash = not (class_hash is MISSING or (class_hash is None and '__eq__' in cls.__dict__))

        # Decide if/how we're going to create a hash function.
        hash_action = _hash_action[
            bool(self._params.unsafe_hash),
            bool(self._params.eq),
            bool(self._params.frozen),
            has_explicit_hash,
        ]

        if not hash_action:
            return

        elif hash_action is _hash_set_none:
            # It's sort of a hack that I'm setting this here, instead of at func_builder.add_fns_to_class time, but
            # since this is an exceptional case (it's not setting an attribute to a function, but to a scalar value),
            # just do it directly here. I might come to regret this.
            cls.__hash__ = None  # type: ignore

        elif hash_action is _hash_add:
            flds = [f for f in self.instance_fields() if (f.compare if f.hash is None else f.hash)]
            self._func_builder().add_fn(
                '__hash__',
                ('self',),
                ['        return hash(())'] if not flds else
                [
                    '        return hash((',
                    *[f'            self.{f.name},' for f in flds],
                    '        ))',
                ],
                unconditional_add=True,
            )
            cls.__hash__ = None  # type: ignore

        elif hash_action is _hash_exception:
            # Raise an exception.
            raise TypeError(f'Cannot overwrite attribute __hash__ in class {cls.__name__}')

        else:
            raise ValueError(hash_action)

    ##
    # Process

    def _paal_class_options(self) -> tuple[bool, bool | ta.Literal['auto'] | None]:
        raw = self._cls.__dict__.get(_PAAL_ATTR)
        if raw is None:
            return (False, None)
        if not isinstance(raw, ta.Mapping):
            raise TypeError(f'{self._cls.__name__}: {_PAAL_ATTR} must be a mapping')
        unknown = set(raw) - _PAAL_CLASS_KEYS
        if unknown:
            raise TypeError(f'{self._cls.__name__}: unknown {_PAAL_ATTR} class option(s): {sorted(unknown)}')
        opt_no_gc = raw.get('no_gc', False)
        if type(opt_no_gc) is not bool:
            raise TypeError(f'{self._cls.__name__}: {_PAAL_ATTR}["no_gc"] must be a bool, got {opt_no_gc!r}')
        opt_unboxed = raw.get('unboxed', None)
        if opt_unboxed is not None and type(opt_unboxed) is not bool and opt_unboxed != 'auto':
            raise TypeError(
                f'{self._cls.__name__}: {_PAAL_ATTR}["unboxed"] must be bool or "auto", got {opt_unboxed!r}',
            )
        return (opt_no_gc, opt_unboxed)

    def _check_params(self) -> None:
        # If we're generating ordering methods, we must be generating the eq methods.
        if self._params.order and not self._params.eq:
            raise ValueError('eq must be true if order is true')

        # It's an error to specify weakref_slot if slots is False.
        if self._params.weakref_slot and not self._params.slots:
            raise TypeError('weakref_slot is True but slots is False')

        opt_no_gc, opt_unboxed = self._paal_class_options()
        if opt_no_gc and not self._params.slots:
            raise TypeError(f'{self._cls.__name__}: no_gc requires slots=True')
        if opt_unboxed in (True, 'auto') and not self._params.slots:
            raise TypeError(f'{self._cls.__name__}: unboxed requires slots=True')

    def _check_frozen(self) -> None:
        # Find our base classes in reverse MRO order, and exclude ourselves. In reversed order so that more derived
        # classes override earlier field definitions in base classes. As long as we're iterating over them, see if all
        # or any of them are frozen.
        any_frozen_base = False
        # By default `all_frozen_bases` is `None` to represent a case, where some dataclasses does not have any bases
        # with `_FIELDS`
        all_frozen_bases: bool | None = None
        has_dataclass_bases = False

        for b in self._cls.__mro__[-1:0:-1]:
            # Only process classes that have been processed by our decorator. That is, they have a _FIELDS attribute.
            base_fields = getattr(b, _FIELDS, None)
            if base_fields is not None:
                has_dataclass_bases = True
                if all_frozen_bases is None:
                    all_frozen_bases = True
                current_frozen = getattr(b, _PARAMS).frozen
                all_frozen_bases = all_frozen_bases and current_frozen
                any_frozen_base = any_frozen_base or current_frozen

        # Check rules that apply if we are derived from any dataclasses.
        if has_dataclass_bases:
            # Raise an exception if any of our bases are frozen, but we're not.
            if any_frozen_base and not self._params.frozen:
                raise TypeError('cannot inherit non-frozen dataclass from a frozen one')

            # Raise an exception if we're frozen, but none of our bases are.
            if all_frozen_bases is False and self._params.frozen:
                raise TypeError('cannot inherit frozen dataclass from a non-frozen one')

    def _process_class(self) -> type:
        self._check_params()

        self._check_frozen()

        cls = self._cls
        setattr(cls, _PARAMS, self._params)

        # Remember all of the fields on our class (including bases). This also marks this class as being a dataclass.
        fields_by_name = self.fields_by_name()
        setattr(cls, _FIELDS, fields_by_name)

        ##
        # Funcs

        func_builder = self._func_builder()

        if self._params.init:
            self._init_fn()

        if self._params.repr:
            self._repr_fn()

        if self._params.eq:
            self._eq_fn()

        if self._params.order:
            self._order_fns()

        if self._params.frozen:
            self._frozen_set_del_attr()

        self._handle_hash()

        # Generate the methods and add them to the class.
        func_builder.add_fns_to_class(cls)

        ##
        # Postprocessing

        _set_new_attribute(cls, '__replace__', _replace)

        if not getattr(cls, '__doc__'):
            # Create a class doc-string lazily via descriptor protocol.
            cls.__doc__ = _auto_docstring

        if self._params.match_args:
            # I could probably compute this once.
            match_args = tuple(f.name for f in self.fields_in_init_order().std_init_fields)
            _set_new_attribute(cls, '__match_args__', match_args)

        setattr(cls, _FIELD_NAMES, _build_field_names(cls))

        # Rebuild class if necessary.
        ret_cls = self._cls

        if self._params.slots:
            opt_no_gc, opt_unboxed = self._paal_class_options()
            struct_plan = _plan_paal_struct(
                ret_cls,
                self.fields_by_name(),
                no_gc=opt_no_gc,
                unboxed=opt_unboxed,
            )
            if struct_plan is not None:
                ret_cls = _make_struct_class(
                    ret_cls,
                    self._params.frozen,
                    self._params.weakref_slot,
                    struct_plan,
                    no_gc=opt_no_gc,
                )
            else:
                ret_cls = _add_slots(
                    ret_cls,
                    self._params.frozen,
                    self._params.weakref_slot,
                    self.fields_by_name(),
                )

        abc.update_abstractmethods(ret_cls)

        return ret_cls

    @cached_nullary
    def process_class(self) -> type:
        return self._process_class()


def _dataclass(
        cls=None,
        /,
        *,
        init=True,
        repr=True,  # noqa
        eq=True,
        order=False,
        unsafe_hash=False,
        frozen=False,
        match_args=True,
        kw_only=False,
        slots=False,
        weakref_slot=False,
):
    """
    Add dunder methods based on the fields defined in the class.

    Examines PEP 526 __annotations__ to determine fields.

    If init is true, an __init__() method is added to the class. If repr is true, a __repr__() method is added. If order
    is true, rich comparison dunder methods are added. If unsafe_hash is true, a __hash__() method is added. If frozen
    is true, fields may not be assigned to after instance creation. If match_args is true, the __match_args__ tuple is
    added. If kw_only is true, then by default all fields are keyword-only. If slots is true, a new class with a
    __slots__ attribute is returned.
    """

    def wrap(cls):
        return _ClassProcessor(
            cls,
            _DataclassParams(
                init,
                repr,
                eq,
                order,
                unsafe_hash,
                frozen,
                match_args,
                kw_only,
                slots,
                weakref_slot,
            ),
        ).process_class()

    # See if we're being called as @dataclass or @dataclass().
    if cls is None:
        # We're called with parens.
        return wrap

    # We're called as @dataclass without parens.
    return wrap(cls)


globals()['dataclass'] = _dataclass


####


def fields_by_name(class_or_instance: ta.Any) -> ta.Mapping[str, Field]:
    try:
        return getattr(class_or_instance, _FIELDS)
    except AttributeError:
        raise TypeError('must be called with a dataclass type or instance') from None


##
# Field modifiers


class field_modifier:  # noqa
    def __init__(self, fn: ta.Callable[[Field], Field]) -> None:
        super().__init__()

        self.fn = fn

    def __ror__(self, other: T) -> T:
        return self(other)

    def __call__(self, f: T) -> T:
        return check.isinstance(self.fn(check.isinstance(f, Field)), Field)  # type: ignore


##
# Extensions


_PAAL_ATTR = '__paal__'
_PAAL_CLASS_KEYS = frozenset({'no_gc', 'unboxed'})
_PAAL_FIELD_KEYS = frozenset({'unboxed'})

UnboxedType: ta.TypeAlias = ta.Literal[
    'i8', 'u8', 'i16', 'u16', 'i32', 'u32', 'i64', 'u64',
    'f32', 'f64',
    'bool',
]

UNBOXED_TYPES: frozenset[str] = frozenset({
    'i8', 'u8', 'i16', 'u16', 'i32', 'u32', 'i64', 'u64',
    'f32', 'f64',
    'bool',
})

_MEMBER_ALIGNS: ta.Mapping[str, int] = {
    'obj': 8,
    'i64': 8,
    'u64': 8,
    'f64': 8,
    'i32': 4,
    'u32': 4,
    'f32': 4,
    'i16': 2,
    'u16': 2,
    'i8': 1,
    'u8': 1,
    'bool': 1,
}

_AUTO_UNBOXED_BY_NAME: ta.Mapping[str, UnboxedType] = {
    'bool': 'bool',
    'int': 'i64',
    'float': 'f64',
}


class PaalClassOptions(ta.TypedDict, total=False):
    no_gc: bool
    unboxed: bool | ta.Literal['auto']


class PaalFieldOptions(ta.TypedDict, total=False):
    unboxed: UnboxedType | ta.Literal[False]


def no_gc(v: bool = True) -> ta.Callable[[T], T]:
    def inner(cls):
        check.isinstance(cls, type)
        setattr(cls, _PAAL_ATTR, {
            **cls.__dict__.get(_PAAL_ATTR, {}),
            'no_gc': v,
        })
        return cls
    return inner


def unboxed(v: bool | ta.Literal['auto'] = True) -> ta.Callable[[T], T]:
    def inner(cls):
        check.isinstance(cls, type)
        setattr(cls, _PAAL_ATTR, {
            **cls.__dict__.get(_PAAL_ATTR, {}),
            'unboxed': v,
        })
        return cls
    return inner


def unboxed_as(uty: UnboxedType | ta.Literal[False]) -> field_modifier:
    if uty is not False and uty not in UNBOXED_TYPES:
        raise ValueError(f'unknown unboxed type: {uty!r}')

    @field_modifier
    def inner(f: Field) -> Field:
        f.metadata = types.MappingProxyType({
            **f.metadata,
            _PAAL_ATTR: {
                **f.metadata.get(_PAAL_ATTR, {}),
                'unboxed': uty,
            },
        })
        return f
    return inner


def _infer_auto_unboxed(cls: type, f: Field) -> str:
    ann = f.type
    if ann is bool:
        return 'bool'
    if ann is int:
        return 'i64'
    if ann is float:
        return 'f64'
    if isinstance(ann, str):
        s = ann.strip()
        if (inferred := _AUTO_UNBOXED_BY_NAME.get(s)) is not None:
            mod = sys.modules.get(cls.__module__)
            if mod is None or s not in mod.__dict__ or mod.__dict__[s] is getattr(builtins, s):
                return inferred
    return 'obj'


def _field_unboxed_option(cls: type, f: Field) -> str | bool | None:
    raw = f.metadata.get(_PAAL_ATTR)
    if raw is None:
        return None
    if not isinstance(raw, ta.Mapping):
        raise TypeError(f'{cls.__name__}.{f.name}: metadata[{_PAAL_ATTR!r}] must be a mapping')
    unknown = set(raw) - _PAAL_FIELD_KEYS
    if unknown:
        raise TypeError(f'{cls.__name__}.{f.name}: unknown {_PAAL_ATTR} field option(s): {sorted(unknown)}')
    val = raw.get('unboxed', None)
    if val is None or val is False:
        return val
    if isinstance(val, str) and val in UNBOXED_TYPES:
        return val
    raise TypeError(f'{cls.__name__}.{f.name}: invalid unboxed field type {val!r}')


def _plan_paal_struct(
        cls: type,
        defined_fields: ta.Mapping[str, Field],
        *,
        no_gc: bool,
        unboxed: bool | ta.Literal['auto'] | None,
) -> tuple[tuple[str, ...], tuple[tuple[str, str], ...]] | None:
    field_names = tuple(f.name for f in fields(cls))
    inherited_slots = set(
        itertools.chain.from_iterable(map(_get_slots, cls.__mro__[1:-1])),
    )
    own_names = tuple(n for n in field_names if n not in inherited_slots)

    own_specs: list[tuple[str, str]] = []
    has_unboxed = False
    for name in own_names:
        f = defined_fields[name]
        f_opt = _field_unboxed_option(cls, f)
        if unboxed is False or f_opt is False:
            kind = 'obj'
        elif isinstance(f_opt, str):
            kind = f_opt
        elif unboxed == 'auto':
            kind = _infer_auto_unboxed(cls, f)
        else:
            kind = 'obj'
        if kind != 'obj':
            has_unboxed = True
        own_specs.append((name, kind))

    if not no_gc and not has_unboxed:
        return None

    # Pack fields stably by descending natural alignment (8 -> 4 -> 2 -> 1) to eliminate padding waste while keeping
    # layout 100% deterministic across processes for Vault reload.
    packed_specs = tuple(sorted(own_specs, key=lambda kv: _MEMBER_ALIGNS[kv[1]], reverse=True))
    return (own_names, packed_specs)


def _make_struct_class(
        cls: type,
        is_frozen: bool,
        weakref_slot: bool,
        plan: tuple[tuple[str, ...], tuple[tuple[str, str], ...]],
        *,
        no_gc: bool,
) -> type:
    from .. import _rt  # noqa: PLC0415

    if '__slots__' in cls.__dict__:
        raise TypeError(f'{cls.__name__} already specifies __slots__')

    own_names, packed_specs = plan
    inherited_slots = set(
        itertools.chain.from_iterable(map(_get_slots, cls.__mro__[1:-1])),
    )
    add_weakref = weakref_slot and '__weakref__' not in inherited_slots

    cls_dict = dict(cls.__dict__)
    for field_name in tuple(f.name for f in fields(cls)):
        cls_dict.pop(field_name, None)
    cls_dict.pop('__dict__', None)
    cls_dict.pop('__weakref__', None)
    cls_dict.pop('__slots__', None)

    module = cls_dict.pop('__module__', None)
    qualname = cls.__qualname__
    spec_name = f'{module}.{cls.__name__}' if isinstance(module, str) and module else cls.__name__

    newcls = _rt.make_struct_type(
        spec_name,
        cls.__bases__,
        type(cls),
        packed_specs,
        no_gc=no_gc,
        weakref=add_weakref,
    )

    if module is not None:
        newcls.__module__ = module
    if qualname is not None:
        newcls.__qualname__ = qualname

    setattr(newcls, '__slots__', (*own_names, *(('__weakref__',) if add_weakref else ())))

    for k, v in cls_dict.items():
        setattr(newcls, k, v)
        if k != '__doc__' and (set_name := getattr(type(v), '__set_name__', None)) is not None:
            set_name(v, newcls, k)

    if is_frozen:
        if '__getstate__' not in cls_dict:
            setattr(newcls, '__getstate__', _dataclass_getstate)
        if '__setstate__' not in cls_dict:
            setattr(newcls, '__setstate__', _dataclass_setstate)

    for member in newcls.__dict__.values():
        if isinstance(member, (classmethod, staticmethod)):
            member = member.__func__
        if not isinstance(member, type) and hasattr(member, '__wrapped__'):
            member = inspect.unwrap(member)
        if isinstance(member, types.FunctionType):
            if _update_func_cell_for__class__(member, cls, newcls):
                break
        elif isinstance(member, property):
            if (
                    _update_func_cell_for__class__(member.fget, cls, newcls) or
                    _update_func_cell_for__class__(member.fset, cls, newcls) or
                    _update_func_cell_for__class__(member.fdel, cls, newcls)
            ):
                break

    newcls_ann = annotationlib.get_annotations(newcls, format=annotationlib.Format.FORWARDREF)
    for f in getattr(newcls, _FIELDS).values():
        try:
            ann = newcls_ann[f.name]
        except KeyError:
            pass
        else:
            f.type = ann

    init = getattr(newcls, '__init__', None)
    if (init_annotate := getattr(init, '__annotate__', None)) is not None:
        if getattr(init_annotate, '__generated_by_dataclasses__', False):
            _update_func_cell_for__class__(init_annotate, cls, newcls)

    return newcls


##
# `dataclasses.fields` and `dataclasses.replace` without their per-call work (each walks and checks every Field object,
# in Python): the field names of a class are worked out once.


class _FieldNames(ta.NamedTuple):
    init: tuple[str, ...]  # the fields `__init__` takes
    no_init: frozenset[str]  # the fields it does not (init=False)
    all: tuple[str, ...]  # both, in order


def _build_field_names(cls: type) -> _FieldNames:
    init: list[str] = []
    no_init: list[str] = []
    all_names: list[str] = []

    for f in cls.__dataclass_fields__.values():  # type: ignore[attr-defined]
        kind = f._field_type  # noqa: SLF001
        if kind is _FIELD_CLASSVAR:
            continue
        (init if f.init else no_init).append(f.name)
        all_names.append(f.name)

    return _FieldNames(
        init=tuple(init),
        no_init=frozenset(no_init),
        all=tuple(all_names),
    )


_FIELD_NAMES = '__paal_dataclass_field_names__'


def _field_names(cls: type) -> _FieldNames:
    try:
        return getattr(cls, _FIELD_NAMES)
    except AttributeError:
        return _build_field_names(cls)


def field_names(cls: type) -> tuple[str, ...]:
    """The names of a dataclass's fields, in order (`dataclasses.fields`, less the Field objects)."""

    return _field_names(cls).all


def _replace(obj: T, /, **changes: ta.Any) -> T:
    """`dataclasses.replace`: a new object of the same class, the named fields changed."""

    if not _is_dataclass_instance(obj):
        raise TypeError('replace() should be called on dataclass instances')

    cls = type(obj)
    fns = _field_names(cls)
    if fns.no_init:
        for name in changes:
            if name in fns.no_init:
                raise TypeError(f'field {name} is declared with init=False, it cannot be specified with replace()')
    for name in fns.init:
        if name not in changes:
            f = cls.__dataclass_fields__[name]  # type: ignore[attr-defined]
            if f._field_type is _FIELD_INITVAR and f.default is MISSING:
                raise TypeError(f'InitVar {name!r} must be specified with replace()')
            changes[name] = getattr(obj, name)
    return cls(**changes)


def replace_(obj: T, /, **changes: ta.Any) -> T:
    """Just `replace` but bypassing static checks for `obj` being a dataclass."""

    return _replace(obj, **changes)


globals()['replace'] = _replace


##


def shallow_astuple(o: ta.Any) -> tuple[ta.Any, ...]:
    return tuple(getattr(o, f.name) for f in fields(o))


def shallow_asdict(o: ta.Any) -> dict[str, ta.Any]:
    return {f.name: getattr(o, f.name) for f in fields(o)}


##


def is_immediate_dataclass(cls: type) -> bool:
    if not isinstance(cls, type):
        raise TypeError(cls)
    return _FIELDS in cls.__dict__


##


def _install_dataclass_fn(cls: type, fn: ta.Any, fn_name: str | None = None) -> None:
    if fn_name is None:
        fn_name = str(fn.__name__)
    setattr(cls, fn_name, fn)
    fn.__qualname__ = f'{cls.__qualname__}.{fn_name}'


##


def install_cache_hash(
        *,
        cached_hash_attr: str = '__dataclass_hash__',
) -> ta.Callable[[type[T]], type[T]]:
    def inner(cls: type[T]) -> type[T]:
        if not (isinstance(cls, type) and is_dataclass(cls)):
            raise TypeError(cls)

        # dict lookup, not attribute - an eq=True/frozen=False dataclass sets __hash__ to None in the class dict, which
        # is just as unusable here as an absent or inherited one.
        if (
                (real_hash := cls.__dict__.get('__hash__')) is None or
                real_hash is object.__hash__
        ):
            raise TypeError(cls)

        def cached_hash(self) -> int:
            try:
                return object.__getattribute__(self, cached_hash_attr)
            except AttributeError:
                object.__setattr__(self, cached_hash_attr, h := real_hash(self))
            return h

        _install_dataclass_fn(cls, cached_hash, '__hash__')

        return cls

    return inner


##


def maybe_post_init(sup: ta.Any) -> bool:
    if not isinstance(sup, super):
        raise TypeError(sup)
    try:
        fn = sup.__post_init__  # type: ignore
    except AttributeError:
        return False
    fn()
    return True


##


def dataclass_repr(
        obj: ta.Any,
        *,
        terse: bool = False,
        filter: ta.Union[  # noqa
            ta.Callable[[ta.Any, Field, ta.Any], bool],
            ta.Literal['omit_none', 'omit_falsey'],
            None,
        ] = None,
) -> str:
    if filter == 'omit_none':
        filter = lambda o, f, v: v is not None  # noqa
    elif filter == 'omit_falsey':
        filter = lambda o, f, v: bool(v)  # noqa

    lst: list[str] = [
        f'{obj.__class__.__qualname__}(',
    ]

    i = 0
    for f in fields(obj):
        if not f.repr:
            continue

        v = getattr(obj, f.name)

        if filter is not None and not filter(obj, f, v):
            continue

        if i:
            lst.append(', ')
        i += 1

        if not terse:
            lst.append(f.name)
            lst.append('=')

        lst.append(repr(v))

    lst.append(')')

    return ''.join(lst)


def dataclass_repr_omit_none(obj: ta.Any) -> str:
    return dataclass_repr(obj, filter='omit_none')


def dataclass_repr_omit_falsey(obj: ta.Any) -> str:
    return dataclass_repr(obj, filter='omit_falsey')


def install_repr(
        *,
        terse: bool = False,
        filter: ta.Union[  # noqa
            ta.Callable[[ta.Any, Field, ta.Any], bool],
            ta.Literal['omit_none', 'omit_falsey'],
            None,
        ] = None,
) -> ta.Callable[[type[T]], type[T]]:
    def inner(cls: type[T]) -> type[T]:
        if not (isinstance(cls, type) and is_dataclass(cls)):
            raise TypeError(cls)

        def repr_impl(self) -> str:
            return dataclass_repr(
                self,
                terse=terse,
                filter=filter,
            )

        _install_dataclass_fn(cls, repr_impl, '__repr__')

        return cls

    return inner


##


def dataclass_descriptor_method(*bind_attrs: str, bind_owner: bool = False) -> ta.Callable:
    if not bind_attrs:
        def __get__(self, instance, owner=None):  # noqa
            return self

    elif bind_owner:
        def __get__(self, instance, owner=None):  # noqa
            # Guaranteed to return a new instance even with no attrs
            return replace(self, **{
                a: v.__get__(instance, owner) if (v := getattr(self, a)) is not None else None
                for a in bind_attrs
            })

    else:
        def __get__(self, instance, owner=None):  # noqa
            if instance is None:
                return self

            # Guaranteed to return a new instance even with no attrs
            return replace(self, **{
                a: v.__get__(instance, owner) if (v := getattr(self, a)) is not None else None
                for a in bind_attrs
            })

    return __get__


##


class DataclassFieldRequiredError(Exception):
    pass


def dataclass_field_required(name: str) -> ta.Callable[[], ta.Any]:
    def inner() -> ta.NoReturn:
        raise DataclassFieldRequiredError(name)
    return inner
