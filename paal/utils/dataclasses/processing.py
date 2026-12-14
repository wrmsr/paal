# ruff: noqa: SLF001 I001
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
import abc
import annotationlib
import dataclasses as dc
import reprlib
import sys
import typing as ta

from dataclasses import (  # type: ignore[attr-defined]  # noqa
    _HAS_DEFAULT_FACTORY,  # noqa

    _FIELD,  # noqa
    _FIELD_CLASSVAR,  # noqa
    _FIELD_INITVAR,  # noqa

    _FIELDS,  # noqa
    _PARAMS,  # noqa
    _POST_INIT_NAME,  # noqa

    _DataclassParams,  # noqa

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
)

from ..cached import cached_nullary
from .extras import ClassExtraOptions
from .extras import get_class_extra_options
from .fields_ import _FIELD_NAMES_ATTR
from .fields_ import _build_field_names
from .fields_ import make_field
from .inline import _GENERATED_ATTR
from .inline import _INLINE_PLANS_ATTR
from .inline import _InlineFieldPlan
from .inline import plan_inline_fields
from .inline import render_ctor_expr
from .inline import render_tuple_expr
from .misc import replace
from .slots import _add_slots
from .slots import _get_inherited_slots
from .structs import ClassStructOptions
from .structs import _StructPlan
from .structs import _make_struct_class
from .structs import _plan_struct
from .structs import field_struct_options
from .structs import get_class_struct_options


T = ta.TypeVar('T')


##


@dc.dataclass(frozen=True)
class _FuncSrc:
    params: ta.Sequence[str]
    body: ta.Sequence[str]

    _: dc.KW_ONLY

    decorator: str | None = None


NO_RETURN_TYPE = sentinel('NO_RETURN_TYPE')


@dc.dataclass(frozen=True)
class _Func:
    name: str
    src: _FuncSrc | ta.Callable[[], _FuncSrc]

    _: dc.KW_ONLY

    locals: ta.Mapping[str, ta.Any] | None = None  # noqa
    return_type: ta.Any = NO_RETURN_TYPE
    overwrite_error: bool | str = False
    unconditional_add: bool = False
    annotation_fields: ta.Sequence[str] | None = None
    setter_src: _FuncSrc | ta.Callable[[], _FuncSrc] | None = None


class _FuncBuilder:
    def __init__(
            self,
            globals: dict[str, ta.Any],  # noqa
            fns: ta.Sequence[_Func],
    ) -> None:  # noqa
        super().__init__()

        self._globals = globals
        self._fns = list(fns)

    def _build_txt(self, fn_locals: dict[str, ta.Any]) -> str:
        # txt is the entire function we're going to execute, including the bodies of the functions we're defining.
        # Here's a greatly simplified version:
        #
        # def __create_fn__():
        #     def __init__(self, x, y):
        #         self.x = x
        #         self.y = y
        #
        #     @recursive_repr
        #     def __repr__(self):
        #         return f"cls(x={self.x!r},y={self.y!r})"
        #
        #     return (
        #         __init__,
        #         __repr__,
        #     )

        src: list[str] = []

        # The locals they use.
        if not fn_locals:
            src.append('def __create_fn__():')
        else:
            src.extend([
                'def __create_fn__(',
                *[f'    {n},' for n in fn_locals],
                '):',
            ])

        for i, fn in enumerate(self._fns):
            fn_src = fn.src
            if not isinstance(fn_src, _FuncSrc):
                fn_src = fn_src()

            if i:
                src.append('')

            self._append_fn_src(src, fn.name, fn_src)

            if fn.setter_src is not None:
                setter_src = fn.setter_src
                if not isinstance(setter_src, _FuncSrc):
                    setter_src = setter_src()
                src.append('')
                self._append_fn_src(src, fn.name, setter_src)

        # The names of all of the functions, used for the return value of the outer function.  Need to handle the
        # 0-tuple specially.
        if not self._fns:
            src.append('    return ()')
        else:
            src.extend([
                '',
                '    return (',
                *[f'        {fn.name},' for fn in self._fns],
                '    )',
            ])

        return '\n'.join(src)

    @staticmethod
    def _append_fn_src(src: list[str], name: str, fn_src: _FuncSrc) -> None:
        if fn_src.decorator:
            src.append(f'    {fn_src.decorator}')

        if len(fn_src.params) < 2:
            src.append(f'    def {name}({", ".join(fn_src.params)}):')
        else:
            src.extend([
                f'    def {name}(',
                *[f'        {p},' for p in fn_src.params],
                '    ):',
            ])

        # Compute the text of the entire function, add it to the text we're generating.
        src.extend(fn_src.body)

    def add_fns_to_class(self, cls: type) -> None:
        fn_locals: dict[str, ta.Any] = {**(fn.locals or {}) for fn in self._fns}

        txt = self._build_txt(fn_locals)

        ns: dict[str, ta.Any] = {}
        exec(txt, self._globals, ns)
        cf_fns = ns['__create_fn__'](**fn_locals)

        # Now that we've generated the functions, assign them into cls.
        for fn, cf_fn in zip(self._fns, cf_fns):
            if isinstance(cf_fn, property):
                if cf_fn.fget is not None:
                    cf_fn.fget.__qualname__ = f'{cls.__qualname__}.{fn.name}'
                    setattr(cf_fn.fget, _GENERATED_ATTR, True)
                if cf_fn.fset is not None:
                    cf_fn.fset.__qualname__ = f'{cls.__qualname__}.{fn.name}'
                    setattr(cf_fn.fset, _GENERATED_ATTR, True)
            else:
                cf_fn.__qualname__ = f'{cls.__qualname__}.{cf_fn.__name__}'
                setattr(cf_fn, _GENERATED_ATTR, True)

                if fn.annotation_fields is not None:
                    return_type = fn.return_type
                    if return_type is NO_RETURN_TYPE:
                        return_type = dc.MISSING
                    annotate_fn = _make_annotate_function(cls, fn.name, fn.annotation_fields, return_type)
                    cf_fn.__annotate__ = annotate_fn

            if fn.unconditional_add:
                setattr(cls, fn.name, cf_fn)
            else:
                already_exists = _set_new_attribute(cls, fn.name, cf_fn)

                # See if it's an error to overwrite this particular function.
                if already_exists and (msg_extra := fn.overwrite_error):
                    error_msg = f'Cannot overwrite attribute {fn.name} in class {cls.__name__}'
                    if msg_extra is not True:
                        error_msg = f'{error_msg} {msg_extra}'

                    raise TypeError(error_msg)


##


_SELF_LOCAL = '__dataclass_self__'

_DEFAULT_VALUE_LOCAL_PREFIX = 'dataclass_dflt'
_HAS_DEFAULT_VALUE_FACTORY_LOCAL = '__dataclass_HAS_DEFAULT_FACTORY__'

_OBJECT_SETATTR_LOCAL = '__dataclass_builtins_object_setattr__'
_BUILTIN_TYPE_LOCAL = '__dataclass_builtins_type__'
_BUILTIN_TYPE_ERROR_LOCAL = '__dataclass_builtins_TypeError__'

_RECURSIVE_REPR_LOCAL = '__dataclasses_recursive_repr'

_CACHED_HASH_ATTR = '__dataclass_cached_hash__'
_COMPUTE_HASH_ATTR = '__paal_compute_hash__'


class _ClassProcessingContext:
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

    @cached_nullary
    def class_extra_options(self) -> ClassExtraOptions:
        return get_class_extra_options(self._cls)

    @cached_nullary
    def class_struct_options(self) -> ClassStructOptions:
        return get_class_struct_options(self._cls)

    @cached_nullary
    def inline_plans(self) -> ta.Mapping[str, _InlineFieldPlan]:
        return plan_inline_fields(self._cls, self._params, self.instance_fields())

    def slot_fields(self) -> list[dc.Field]:
        plans = self.inline_plans()
        out: list[dc.Field] = []
        for f in self.instance_fields():
            if (ip := plans.get(f.name)) is not None:
                if ip.own:
                    out.extend(ip.all_slot_fields())
            else:
                out.append(f)
        return out

    @cached_nullary
    def struct_plan(self) -> _StructPlan | None:
        if not self._params.slots:
            return None
        cso = self.class_struct_options()
        return _plan_struct(
            self._cls,
            self.slot_fields(),
            no_gc=cso.no_gc or False,
            unboxed=cso.unboxed,
        )

    @cached_nullary
    def use_struct_cache_hash(self) -> bool:
        return (
            self.struct_plan() is not None and
            _CACHED_HASH_ATTR not in _get_inherited_slots(self._cls)
        )

    ##
    # Fields

    @cached_nullary
    def fields_by_name(self) -> ta.Mapping[str, dc.Field]:
        # Now that dicts retain insertion order, there's no reason to use an ordered dict. I am leveraging that ordering
        # here, because derived class fields overwrite base class fields, but the order is defined by the base class,
        # which is found first.
        fields: dict[str, dc.Field] = {}
        for b in self._cls.__mro__[-1:0:-1]:
            base_flds = getattr(b, _FIELDS, None)
            if base_flds is not None:
                for f in base_flds.values():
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
        cls_flds: list[dc.Field] = []
        # Get a reference to this module for the _is_kw_only() test.
        kw_only = self._params.kw_only
        kw_only_seen = False
        for name, ty in cls_annotations.items():
            # See if this is a marker to change the value of kw_only.
            if isinstance(ty, str):
                a_type_annotation = _get_type_from_annotation(ty, cls)
            else:
                a_type_annotation = ty
            if _is_kw_only(a_type_annotation, dc):
                # Switch the default to kw_only=True, and ignore this annotation: it's not a real field.
                if kw_only_seen:
                    raise TypeError(f'{name!r} is KW_ONLY, but KW_ONLY has already been specified')
                kw_only_seen = True
                kw_only = True
            else:
                # Otherwise it's a field of some type.
                cls_flds.append(_get_field(cls, name, ty, kw_only))

        for f in cls_flds:
            fields[f.name] = f

            # If the class attribute (which is the default value for this field) exists and is of type 'Field', replace
            # it with the real default. This is so that normal class introspection sees a real default value, not a
            # Field.
            if isinstance(getattr(cls, f.name, None), dc.Field):
                if f.default is dc.MISSING:
                    # If there's no default, delete the class attribute. This happens if we specify field(repr=False),
                    # for example (that is, we specified a field object, but no default value). Also if we're using a
                    # default factory. The class attribute should not be set at all in the post-processed class.
                    delattr(cls, f.name)
                else:
                    setattr(cls, f.name, f.default)

        # Do we have any Field members that don't also have annotations?
        for name, value in cls.__dict__.items():
            if isinstance(value, dc.Field) and name not in cls_annotations:
                raise TypeError(f'{name!r} is a field but has no type annotation')

        return fields

    @cached_nullary
    def all_fields(self) -> ta.Sequence[dc.Field]:
        return list(self.fields_by_name().values())

    @cached_nullary
    def instance_fields(self) -> ta.Sequence[dc.Field]:
        # Get the fields as a list, and include only real fields.
        return [
            f
            for f in self.fields_by_name().values()
            if f._field_type is _FIELD  # type: ignore[attr-defined]
        ]

    @cached_nullary
    def all_init_fields(self) -> ta.Sequence[dc.Field]:
        # Include InitVars and regular fields (so, not ClassVars). This is initialized here, outside of the "if init:"
        # test, because std_init_fields is used with match_args, below.
        return [
            f
            for f in self.all_fields()
            if f._field_type in (_FIELD, _FIELD_INITVAR)  # type: ignore[attr-defined]
        ]

    class FieldsInInitOrder(ta.NamedTuple):
        std_init_fields: ta.Sequence[dc.Field]
        kw_only_init_fields: ta.Sequence[dc.Field]

    @cached_nullary
    def fields_in_init_order(self) -> FieldsInInitOrder:
        (std_init_flds, kw_only_init_flds) = _fields_in_init_order(self.all_init_fields())
        return _ClassProcessingContext.FieldsInInitOrder(
            std_init_flds,
            kw_only_init_flds,
        )


class _AspectProcessor:
    def __init__(self, ctx: _ClassProcessingContext) -> None:
        super().__init__()

        self._ctx = ctx

    @dc.dataclass(frozen=True, kw_only=True)
    class _ProcessResult:
        funcs: ta.Sequence[_Func] | None = None
        extra_slots: ta.Sequence[dc.Field] | None = None
        use_struct_cache_hash: bool = False

    def process(self) -> _ProcessResult | None:
        raise NotImplementedError


class _InitProcessor(_AspectProcessor):
    class _FieldInit(ta.NamedTuple):
        f: dc.Field
        value: str | None
        fn_locals: dict[str, ta.Any] | None

    def _field_init(self, f: dc.Field) -> _FieldInit | None:
        # Return the text of the line in the body of __init__ that will initialize this field.

        value: str | None
        default_name = f'__{_DEFAULT_VALUE_LOCAL_PREFIX}_{f.name}__'
        fn_locals: dict[str, ta.Any] | None = None
        if f.default_factory is not dc.MISSING:
            if f.init:
                # This field has a default factory. If a parameter is given, use it. If not, call the factory.
                fn_locals = {default_name: f.default_factory}
                value = (
                    f'{default_name}() '
                    f'if {f.name} is {_HAS_DEFAULT_VALUE_FACTORY_LOCAL} '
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

                fn_locals = {default_name: f.default_factory}
                value = f'{default_name}()'

        else:
            # No default factory.
            if f.init:
                if f.default is dc.MISSING:
                    # There's no default, just do an assignment.
                    value = f.name
                elif f.default is not dc.MISSING:
                    fn_locals = {default_name: f.default}
                    value = f.name
            else:
                # If the class has slots, then initialize this field.
                if self._ctx._params.slots and f.default is not dc.MISSING:
                    fn_locals = {default_name: f.default}
                    value = default_name
                else:
                    # This field does not need initialization: reading from it will just use the class attribute that
                    # contains the default. Signify that to the caller by returning None.
                    return None

        # Signify that we're not going to actually do the assignment statement for InitVars.
        if f._field_type is _FIELD_INITVAR:  # type: ignore[attr-defined]
            value = None

        # Now, actually generate the field assignment.
        return _InitProcessor._FieldInit(
            f,
            value,  # noqa
            fn_locals,
        )

    @cached_nullary
    def _field_inits(self) -> ta.Sequence[_FieldInit]:
        flds = self._ctx.all_init_fields()

        return [fi for f in flds if (fi := self._field_init(f)) if fi is not None]

    #

    @cached_nullary
    def _self_name(self) -> str:
        # The name to use for the "self" param in __init__. Use "self" if possible.
        return _SELF_LOCAL if 'self' in self._ctx.fields_by_name() else 'self'

    def _field_assign(
            self,
            name: str,
            value: str,
            indent: str = '        ',
    ) -> str:
        # If we're a frozen class, then assign to our fields in __init__ via object.__setattr__. Otherwise, just use a
        # simple assignment.
        #
        # self_name is what "self" is called in this function: don't hard-code "self", since that might be a field name.
        if self._ctx._params.frozen:
            return f'{indent}{_OBJECT_SETATTR_LOCAL}({self._self_name()}, {name!r}, {value})'
        return f'{indent}{self._self_name()}.{name} = {value}'

    def _init_param(self, f: dc.Field) -> str:
        # Return the __init__ parameter string for this field. For example, the equivalent of 'x:int=3' (except instead
        # of 'int', reference a variable set to int, and instead of '3', reference a variable set to 3).
        if f.default is dc.MISSING and f.default_factory is dc.MISSING:
            # There's no default, and no default_factory, just output the variable name and type.
            default = ''

        elif f.default is not dc.MISSING:
            # There's a default, this will be the name that's used to look it up.
            default = f'=__{_DEFAULT_VALUE_LOCAL_PREFIX}_{f.name}__'

        elif f.default_factory is not dc.MISSING:
            # There's a factory function. Set a marker.
            default = f'={_HAS_DEFAULT_VALUE_FACTORY_LOCAL}'

        return f'{f.name}{default}'  # noqa

    def _build_src(self) -> _FuncSrc:
        flds = self._ctx.all_init_fields()
        std_flds, kw_only_flds = self._ctx.fields_in_init_order()

        inline_plans = self._ctx.inline_plans()
        body_lines: list[str] = []
        for fi in self._field_inits():
            # value is None means that this field doesn't require initialization (it's a pseudo-field). Just skip it.
            if fi_value := fi.value:
                if (ip := inline_plans.get(fi.f.name)) is not None:
                    if fi_value == fi.f.name:
                        val_var = fi.f.name
                    else:
                        val_var = f'__dataclass_inline_val_{fi.f.name}__'
                        body_lines.append(f'        {val_var} = {fi_value}')
                    if ip.nullable:
                        present_slot = ip.present_slot
                        if present_slot is None:
                            raise TypeError(f'nullable inline plan {ip.field_name!r} missing present_slot')
                        body_lines.append(f'        if {val_var} is None:')
                        body_lines.append(self._field_assign(present_slot, 'False', indent='            '))
                        for leaf in ip.leaf_slots:
                            body_lines.append(self._field_assign(leaf.slot_name, leaf.zero_expr, indent='            '))
                        body_lines.append('        else:')
                        body_lines.append(f'            if {_BUILTIN_TYPE_LOCAL}({val_var}) is not {ip.cls_local}:')
                        body_lines.append(
                            f'                raise {_BUILTIN_TYPE_ERROR_LOCAL}('
                            f'f"expected {{{ip.cls_local}.__qualname__}} or None, '
                            f'got {{{_BUILTIN_TYPE_LOCAL}({val_var}).__qualname__}}"'
                            f')',
                        )
                        body_lines.append(self._field_assign(present_slot, 'True', indent='            '))
                        for leaf in ip.leaf_slots:
                            body_lines.append(self._field_assign(
                                leaf.slot_name, f'{val_var}.{leaf.source_attr}', indent='            ',
                            ))
                    else:
                        body_lines.append(f'        if {_BUILTIN_TYPE_LOCAL}({val_var}) is not {ip.cls_local}:')
                        body_lines.append(
                            f'            raise {_BUILTIN_TYPE_ERROR_LOCAL}('
                            f'f"expected {{{ip.cls_local}.__qualname__}}, '
                            f'got {{{_BUILTIN_TYPE_LOCAL}({val_var}).__qualname__}}"'
                            f')',
                        )
                        for leaf in ip.leaf_slots:
                            body_lines.append(self._field_assign(leaf.slot_name, f'{val_var}.{leaf.source_attr}'))
                else:
                    body_lines.append(self._field_assign(fi.f.name, fi_value))

        # Does this class have a post-init function?
        if hasattr(self._ctx._cls, _POST_INIT_NAME):
            params_str = ', '.join(
                f.name
                for f in flds
                if f._field_type is _FIELD_INITVAR  # type: ignore[attr-defined]
            )
            body_lines.append(f'        {self._self_name()}.{_POST_INIT_NAME}({params_str})')

        # If no body lines, use 'pass'.
        if not body_lines:
            body_lines = ['        pass']

        _init_params = [self._init_param(f) for f in std_flds]
        if kw_only_flds:
            # Add the keyword-only args. Because the * can only be added if there's at least one keyword-only arg, there
            # needs to be a test here (instead of just concatenating the lists together).
            _init_params += ['*']
            _init_params += [self._init_param(f) for f in kw_only_flds]

        return _FuncSrc(
            [self._self_name(), *_init_params],
            body_lines,
        )

    #

    def _check_defaults(self) -> None:
        std_fields = self._ctx.fields_in_init_order().std_init_fields

        # Make sure we don't have fields without defaults following fields with defaults. This actually would be caught
        # when exec-ing the function source code, but catching it here gives a better error message, and future-proofs
        # us in case we build up the function using ast.

        seen_default: dc.Field | None = None
        for f in std_fields:
            # Only consider the non-kw-only fields in the __init__ call.
            if f.init:
                if not (f.default is dc.MISSING and f.default_factory is dc.MISSING):
                    seen_default = f
                elif seen_default:
                    raise TypeError(f'non-default argument {f.name!r} follows default argument {seen_default.name!r}')

    #

    def process(self) -> _AspectProcessor._ProcessResult:
        # fields contains both real fields and InitVar pseudo-fields.
        flds = self._ctx.all_init_fields()

        self._check_defaults()

        fn_locals: dict[str, ta.Any] = {
            _HAS_DEFAULT_VALUE_FACTORY_LOCAL: _HAS_DEFAULT_FACTORY,
            _OBJECT_SETATTR_LOCAL: object.__setattr__,
        }

        inline_plans = self._ctx.inline_plans()
        if inline_plans:
            fn_locals[_BUILTIN_TYPE_LOCAL] = type
            fn_locals[_BUILTIN_TYPE_ERROR_LOCAL] = TypeError
        for fi in self._field_inits():
            if fi_fn_locals := fi.fn_locals:
                fn_locals.update(fi_fn_locals)
            if (ip := inline_plans.get(fi.f.name)) is not None:
                fn_locals[ip.cls_local] = ip.target_cls

        annotation_flds = [f.name for f in flds if f.init]

        return _AspectProcessor._ProcessResult(
            funcs=[
                _Func(
                    '__init__',
                    self._build_src,
                    locals=fn_locals,
                    return_type=None,
                    annotation_fields=annotation_flds,
                ),
            ],
        )


class _FrozenProcessor(_AspectProcessor):
    @cached_nullary
    def _condition(self) -> str:
        flds = self._ctx.instance_fields()

        condition = 'type(self) is __class__'
        if flds:
            condition += ' or name in frozen_field_names'
        return condition

    def _build_setattr_src(self) -> _FuncSrc:
        return _FuncSrc(
            ('self', 'name', 'value'),
            [
                f'        if {self._condition()}:',
                f'            raise FrozenInstanceError(f"cannot assign to field {{name!r}}")',
                f'        super(__class__, self).__setattr__(name, value)',
            ],
        )

    def _build_delattr_src(self) -> _FuncSrc:
        return _FuncSrc(
            ('self', 'name'),
            [
                f'        if {self._condition()}:',
                f'            raise FrozenInstanceError(f"cannot delete field {{name!r}}")',
                f'        super(__class__, self).__delattr__(name)',
            ],
        )

    def process(self) -> _AspectProcessor._ProcessResult:
        flds = self._ctx.instance_fields()
        inline_slots = [
            slot_name
            for ip in self._ctx.inline_plans().values()
            for slot_name in ip.all_slot_names()
        ]

        fn_locals = {
            '__class__': self._ctx._cls,
            'FrozenInstanceError': dc.FrozenInstanceError,
            'frozen_field_names': frozenset([*(f.name for f in flds), *inline_slots]),
        }

        return _AspectProcessor._ProcessResult(
            funcs=[
                _Func(
                    '__setattr__',
                    self._build_setattr_src,
                    locals=fn_locals,
                    overwrite_error=True,
                ),

                _Func(
                    '__delattr__',
                    self._build_delattr_src,
                    locals=fn_locals,
                    overwrite_error=True,
                ),
            ],
        )


class _ReprProcessor(_AspectProcessor):
    @cached_nullary
    def repr_fields(self) -> ta.Sequence[dc.Field]:
        return [f for f in self._ctx.instance_fields() if f.repr]

    def _build_src(self) -> _FuncSrc:
        flds = self.repr_fields()

        return _FuncSrc(
            ('self',),
            [
                f'        return f"{{self.__class__.__qualname__}}()"',
            ] if not flds else
            [
                f'        return (',
                f'            f"{{self.__class__.__qualname__}}("',
                *[
                    f'            f"{f.name}={{self.{f.name}!r}}{", " if i < len(flds) - 1 else ""}"'
                    for i, f in enumerate(flds)
                ],
                f'            ")"',
                f'        )',
            ],
            decorator=f'@{_RECURSIVE_REPR_LOCAL}()',
        )

    def process(self) -> _AspectProcessor._ProcessResult:
        return _AspectProcessor._ProcessResult(
            funcs=[
                _Func(
                    '__repr__',
                    self._build_src,
                    locals={_RECURSIVE_REPR_LOCAL: reprlib.recursive_repr},
                ),
            ],
        )


class _EqProcessor(_AspectProcessor):
    @cached_nullary
    def cmp_fields(self) -> ta.Sequence[dc.Field]:
        return [f for f in self._ctx.instance_fields() if f.compare]

    def _build_src(self) -> _FuncSrc:
        flds = self.cmp_fields()
        inline_plans = self._ctx.inline_plans()
        cmp_exprs: list[str] = []
        for f in flds:
            if (ip := inline_plans.get(f.name)) is not None and ip.flat_eq_slots is not None:
                for slot in ip.flat_eq_slots:
                    cmp_exprs.append(f'self.{slot} == other.{slot}')
            else:
                cmp_exprs.append(f'self.{f.name} == other.{f.name}')

        if not cmp_exprs:
            field_comparisons = [
                f'            return True',
            ]
        else:
            field_comparisons = [
                f'            return (',
                *[
                    f'                {expr}{" and" if i < len(cmp_exprs) - 1 else ""}'
                    for i, expr in enumerate(cmp_exprs)
                ],
                f'            )',
            ]

        return _FuncSrc(
            ('self', 'other'),
            [
                f'        if self is other:',
                f'            return True',
                f'        if other.__class__ is self.__class__:',
                *field_comparisons,
                f'        return NotImplemented',
            ],
        )

    def process(self) -> _AspectProcessor._ProcessResult:
        # Create __eq__ method. There's no need for a __ne__ method, since python will call __eq__ and negate it.
        return _AspectProcessor._ProcessResult(
            funcs=[
                _Func(
                    '__eq__',
                    self._build_src,
                ),
            ],
        )


class _OrderProcessor(_AspectProcessor):
    @cached_nullary
    def order_fields(self) -> ta.Sequence[dc.Field]:
        return [f for f in self._ctx.instance_fields() if f.compare]

    def _build_src(self, op: str, zv: bool) -> _FuncSrc:
        flds = self.order_fields()
        inline_plans = self._ctx.inline_plans()

        self_tuple: list[str] = []
        other_tuple: list[str] = []
        for f in flds:
            if (ip := inline_plans.get(f.name)) is not None and ip.flat_order_tree is not None:
                self_tuple.append(f'                {render_tuple_expr(ip.flat_order_tree, "self")},')
                other_tuple.append(f'                {render_tuple_expr(ip.flat_order_tree, "other")},')
            else:
                self_tuple.append(f'                self.{f.name},')
                other_tuple.append(f'                other.{f.name},')

        if not flds:
            order_lines = [
                f'            return {zv!r}',
            ]
        else:
            order_lines = [
                f'            return (',
                *self_tuple,
                f'            ) {op} (',
                *other_tuple,
                f'            )',
            ]

        return _FuncSrc(
            ('self', 'other'),
            [
                f'        if other.__class__ is self.__class__:',
                *order_lines,
                f'        return NotImplemented',
            ],
        )

    def process(self) -> _AspectProcessor._ProcessResult:
        funcs: list[_Func] = []

        # Create and set the ordering methods.
        for name, op, zv in [
            ('__lt__', '<', False),
            ('__le__', '<=', True),
            ('__gt__', '>', False),
            ('__ge__', '>=', True),
        ]:
            # Create a comparison function. If the fields in the object are named 'x' and 'y', then self_tuple is the
            # string '(self.x,self.y)' and other_tuple is the string '(other.x,other.y)'.
            funcs.append(_Func(
                name,
                (lambda op, zv: self._build_src(op, zv))(op, zv),  # noqa
                overwrite_error='Consider using functools.total_ordering',
            ))

        return _AspectProcessor._ProcessResult(
            funcs=funcs,
        )


class _HashProcessor(_AspectProcessor):
    def _build_src(self, *, use_struct_cache: bool = False) -> _FuncSrc:
        flds = [f for f in self._ctx.instance_fields() if (f.compare if f.hash is None else f.hash)]
        inline_plans = self._ctx.inline_plans()

        hash_exprs: list[str] = []
        for f in flds:
            if (ip := inline_plans.get(f.name)) is not None and ip.flat_hash_tree is not None:
                hash_exprs.append(render_tuple_expr(ip.flat_hash_tree, 'self'))
            else:
                hash_exprs.append(f'self.{f.name}')

        if not hash_exprs:
            body = ['        return hash(())']

        elif self._ctx.class_extra_options().cache_hash and not use_struct_cache:
            body = [
                f'        try:',
                f'            return self.{_CACHED_HASH_ATTR}',
                f'        except AttributeError:',
                f'            pass',
                f'        h = hash((',
                *[f'            {expr},' for expr in hash_exprs],
                f'        ))',
                f'        {_OBJECT_SETATTR_LOCAL}(self, {_CACHED_HASH_ATTR!r}, h)',
                f'        return h',
            ]

        else:
            body = [
                '        return hash((',
                *[f'            {expr},' for expr in hash_exprs],
                '        ))',
            ]

        return _FuncSrc(
            ('self',),
            body,
        )

    def process(self) -> _AspectProcessor._ProcessResult | None:
        ctx = self._ctx
        cls = ctx._cls
        params = ctx._params

        # Was this class defined with an explicit __hash__? Note that if __eq__ is defined in this class, then python
        # will automatically set __hash__ to None. This is a heuristic, as it's possible that such a __hash__ == None
        # was not auto-generated, but it's close enough.
        class_hash = cls.__dict__.get('__hash__', dc.MISSING)
        has_explicit_hash = not (class_hash is dc.MISSING or (class_hash is None and '__eq__' in cls.__dict__))

        # Decide if/how we're going to create a hash function.
        hash_action = _hash_action[
            bool(params.unsafe_hash),
            bool(params.eq),
            bool(params.frozen),
            has_explicit_hash,
        ]

        funcs: list[_Func] = []

        if not hash_action:
            return None

        elif hash_action is _hash_set_none:
            # It's sort of a hack that I'm setting this here, instead of at func_builder.add_fns_to_class time, but
            # since this is an exceptional case (it's not setting an attribute to a function, but to a scalar value),
            # just do it directly here. I might come to regret this.
            cls.__hash__ = None  # type: ignore
            return None

        elif hash_action is _hash_exception:
            # Raise an exception.
            raise TypeError(f'Cannot overwrite attribute __hash__ in class {cls.__name__}')

        elif hash_action is not _hash_add:
            raise ValueError(hash_action)

        use_cache = bool(ctx.class_extra_options().cache_hash)
        if use_cache and ctx.use_struct_cache_hash():
            funcs.append(_Func(
                _COMPUTE_HASH_ATTR,
                lambda: self._build_src(use_struct_cache=True),
                unconditional_add=True,
            ))

            return _AspectProcessor._ProcessResult(
                funcs=funcs,
                use_struct_cache_hash=True,
            )

        funcs.append(_Func(
            '__hash__',
            self._build_src,
            locals={_OBJECT_SETATTR_LOCAL: object.__setattr__} if use_cache else None,
            unconditional_add=True,
        ))

        cls.__hash__ = None  # type: ignore

        return _AspectProcessor._ProcessResult(
            funcs=funcs,
            extra_slots=(
                [field_struct_options(unboxed=False)(make_field(_CACHED_HASH_ATTR, int))] if use_cache else None
            ),
        )


class _InlineProcessor(_AspectProcessor):
    def _build_getter_src(self, plan: _InlineFieldPlan) -> _FuncSrc:
        ctor_lines = render_ctor_expr(plan.ctor_node, 'self', '        ')
        ctor_lines[0] = f'        return {ctor_lines[0].lstrip()}'
        if plan.nullable:
            present_slot = plan.present_slot
            if present_slot is None:
                raise TypeError(f'nullable inline plan {plan.field_name!r} missing present_slot')
            body = [
                f'        if not self.{present_slot}:',
                '            return None',
                *ctor_lines,
            ]
        else:
            body = ctor_lines
        return _FuncSrc(
            ('self',),
            body,
            decorator='@property',
        )

    def _build_setter_src(self, plan: _InlineFieldPlan) -> _FuncSrc:
        if plan.nullable:
            present_slot = plan.present_slot
            if present_slot is None:
                raise TypeError(f'nullable inline plan {plan.field_name!r} missing present_slot')
            body: list[str] = [
                '        if value is None:',
                f'            self.{present_slot} = False',
                *[f'            self.{leaf.slot_name} = {leaf.zero_expr}' for leaf in plan.leaf_slots],
                '        else:',
                f'            if {_BUILTIN_TYPE_LOCAL}(value) is not {plan.cls_local}:',
                (
                    f'                raise {_BUILTIN_TYPE_ERROR_LOCAL}('
                    f'f"expected {{{plan.cls_local}.__qualname__}} or None, '
                    f'got {{{_BUILTIN_TYPE_LOCAL}(value).__qualname__}}"'
                    f')'
                ),
                f'            self.{present_slot} = True',
                *[f'            self.{leaf.slot_name} = value.{leaf.source_attr}' for leaf in plan.leaf_slots],
            ]
        else:
            body = [
                f'        if {_BUILTIN_TYPE_LOCAL}(value) is not {plan.cls_local}:',
                (
                    f'            raise {_BUILTIN_TYPE_ERROR_LOCAL}('
                    f'f"expected {{{plan.cls_local}.__qualname__}}, got {{{_BUILTIN_TYPE_LOCAL}(value).__qualname__}}"'
                    f')'
                ),
                *[f'        self.{leaf.slot_name} = value.{leaf.source_attr}' for leaf in plan.leaf_slots],
            ]
        return _FuncSrc(
            ('self', 'value'),
            body,
            decorator=f'@{plan.field_name}.setter',
        )

    def _all_physical_slot_names(self) -> list[str]:
        plans = self._ctx.inline_plans()
        out: list[str] = []
        for f in self._ctx.instance_fields():
            if (ip := plans.get(f.name)) is not None:
                out.extend(ip.all_slot_names())
            else:
                out.append(f.name)
        return out

    def _build_getstate_src(self, slots: ta.Sequence[str]) -> _FuncSrc:
        if not slots:
            body = ['        return ()']
        else:
            body = [
                '        return (',
                *[f'            self.{s},' for s in slots],
                '        )',
            ]
        return _FuncSrc(('self',), body)

    def _build_setstate_src(self, slots: ta.Sequence[str]) -> _FuncSrc:
        if not slots:
            body = ['        pass']
        else:
            body = [
                f'        {_OBJECT_SETATTR_LOCAL}(self, {s!r}, state[{i}])'
                for i, s in enumerate(slots)
            ]
        return _FuncSrc(('self', 'state'), body)

    def process(self) -> _AspectProcessor._ProcessResult | None:
        all_plans = self._ctx.inline_plans()
        if not all_plans:
            return None

        frozen = self._ctx.params.frozen
        funcs: list[_Func] = []
        for ip in all_plans.values():
            if ip.own:
                ip_locals: dict[str, ta.Any] = dict(ip.cls_locals)
                if not frozen:
                    ip_locals[_BUILTIN_TYPE_LOCAL] = type
                    ip_locals[_BUILTIN_TYPE_ERROR_LOCAL] = TypeError
                funcs.append(_Func(
                    ip.field_name,
                    lambda ip=ip: self._build_getter_src(ip),  # type: ignore[misc]
                    setter_src=None if frozen else (lambda ip=ip: self._build_setter_src(ip)),  # type: ignore[misc]
                    locals=ip_locals,
                    unconditional_add=True,
                ))

        if frozen:
            phys_slots = self._all_physical_slot_names()
            funcs.append(_Func(
                '__getstate__',
                lambda phys_slots=phys_slots: self._build_getstate_src(phys_slots),  # type: ignore[misc]
            ))
            funcs.append(_Func(
                '__setstate__',
                lambda phys_slots=phys_slots: self._build_setstate_src(phys_slots),  # type: ignore[misc]
                locals={_OBJECT_SETATTR_LOCAL: object.__setattr__},
            ))

        if not funcs:
            return None
        return _AspectProcessor._ProcessResult(funcs=funcs)


class _ClassProcessor:
    def __init__(self, ctx: _ClassProcessingContext) -> None:
        super().__init__()

        self._ctx = ctx

    ##
    # Check

    def _check_params(self) -> None:
        cls = self._ctx.cls
        params = self._ctx.params

        # If we're generating ordering methods, we must be generating the eq methods.
        if params.order and not params.eq:
            raise ValueError('eq must be true if order is true')

        # It's an error to specify weakref_slot if slots is False.
        if params.weakref_slot and not params.slots:
            raise TypeError('weakref_slot is True but slots is False')

        cso = self._ctx.class_struct_options()
        if cso.no_gc and not params.slots:
            raise TypeError(f'{cls.__name__}: no_gc requires slots=True')
        if cso.unboxed in (True, 'auto') and not params.slots:
            raise TypeError(f'{cls.__name__}: unboxed requires slots=True')
        if cso.arena and not params.slots:
            raise TypeError(f'{cls.__name__}: arena requires slots=True')
        if cso.arena and not cso.no_gc:
            raise TypeError(f'{cls.__name__}: arena requires no_gc=True')

        # Validate inline fields up front so errors fail fast even when init=False.
        self._ctx.inline_plans()

    def _check_frozen(self) -> None:
        # Find our base classes in reverse MRO order, and exclude ourselves. In reversed order so that more derived
        # classes override earlier field definitions in base classes. As long as we're iterating over them, see if all
        # or any of them are frozen.
        any_frozen_base = False
        # By default `all_frozen_bases` is `None` to represent a case, where some dataclasses does not have any bases
        # with `_FIELDS`
        all_frozen_bases: bool | None = None
        has_dataclass_bases = False

        for b in self._ctx.cls.__mro__[-1:0:-1]:
            # Only process classes that have been processed by our decorator. That is, they have a _FIELDS attribute.
            base_flds = getattr(b, _FIELDS, None)
            if base_flds is not None:
                has_dataclass_bases = True
                if all_frozen_bases is None:
                    all_frozen_bases = True
                current_frozen = getattr(b, _PARAMS).frozen
                all_frozen_bases = all_frozen_bases and current_frozen
                any_frozen_base = any_frozen_base or current_frozen

        # Check rules that apply if we are derived from any dataclasses.
        if has_dataclass_bases:
            # Raise an exception if any of our bases are frozen, but we're not.
            if any_frozen_base and not self._ctx.params.frozen:
                raise TypeError('cannot inherit non-frozen dataclass from a frozen one')

            # Raise an exception if we're frozen, but none of our bases are.
            if all_frozen_bases is False and self._ctx.params.frozen:
                raise TypeError('cannot inherit frozen dataclass from a non-frozen one')

    ##
    # Slots

    def _rebuild_for_slots(
            self,
            cls: type,
            aprs: ta.Sequence[_AspectProcessor._ProcessResult],
    ) -> type:
        ctx = self._ctx
        params = ctx.params

        cso = ctx.class_struct_options()

        use_struct_cache_hash = any(apr.use_struct_cache_hash for apr in aprs)

        slot_fields = list(ctx.slot_fields())
        for apr in aprs:
            slot_fields.extend(apr.extra_slots or ())

        struct_plan = _plan_struct(
            cls,
            slot_fields,
            no_gc=cso.no_gc or False,
            unboxed=cso.unboxed,
        )

        if struct_plan is not None:
            ret_cls = _make_struct_class(
                cls,
                slot_fields,
                struct_plan,
                is_frozen=params.frozen,
                weakref_slot=params.weakref_slot,
                no_gc=cso.no_gc or False,
                arena=cso.arena or False,
                cache_hash=use_struct_cache_hash,
            )

        else:
            ret_cls = _add_slots(
                cls,
                slot_fields,
                is_frozen=params.frozen,
                weakref_slot=params.weakref_slot,
            )

        return ret_cls

    ##
    # Process

    def _process_class(self) -> type:
        ctx = self._ctx
        cls = ctx.cls
        params = ctx.params

        self._check_params()

        self._check_frozen()

        setattr(cls, _PARAMS, params)

        # Remember all of the fields on our class (including bases). This also marks this class as being a dataclass.
        fields_by_name = self._ctx.fields_by_name()
        setattr(cls, _FIELDS, fields_by_name)

        inline_plans = self._ctx.inline_plans()
        if inline_plans:
            setattr(cls, _INLINE_PLANS_ATTR, inline_plans)

        ##
        # Aspects

        aps: list[_AspectProcessor] = []

        if inline_plans:
            aps.append(_InlineProcessor(ctx))

        if params.init:
            aps.append(_InitProcessor(ctx))

        if params.repr:
            aps.append(_ReprProcessor(ctx))

        if params.eq:
            aps.append(_EqProcessor(ctx))

        if params.order:
            aps.append(_OrderProcessor(ctx))

        if params.frozen:
            aps.append(_FrozenProcessor(ctx))

        aps.append(_HashProcessor(ctx))

        aprs = [
            apr
            for ap in aps
            if (apr := ap.process()) is not None
        ]

        if cls.__module__ in sys.modules:
            fn_globals = sys.modules[cls.__module__].__dict__
        else:
            # Theoretically this can happen if someone writes a custom string to cls.__module__. In which case such
            # dataclass won't be fully introspectable (w.r.t. typing.get_type_hints) but will still function correctly.
            fn_globals = {}

        # Generate the methods and add them to the class.
        _FuncBuilder(
            fn_globals,
            [*(apr.funcs or ()) for apr in aprs],
        ).add_fns_to_class(cls)

        ##
        # Postprocessing

        _set_new_attribute(cls, '__replace__', replace)

        if not getattr(cls, '__doc__'):
            # Create a class doc-string lazily via descriptor protocol.
            cls.__doc__ = _auto_docstring

        if params.match_args:
            # I could probably compute this once.
            match_args = tuple(f.name for f in ctx.fields_in_init_order().std_init_fields)
            _set_new_attribute(cls, '__match_args__', match_args)

        setattr(cls, _FIELD_NAMES_ATTR, _build_field_names(cls))

        # Rebuild class if necessary.
        ret_cls = cls

        if params.slots:
            ret_cls = self._rebuild_for_slots(cls, aprs)

        abc.update_abstractmethods(ret_cls)

        return ret_cls

    @cached_nullary
    def process_class(self) -> type:
        return self._process_class()


def dataclass(
        cls: T | None = None,
        /,
        *,
        init: bool = True,
        repr: bool = True,  # noqa
        eq: bool = True,
        order: bool = False,
        unsafe_hash: bool = False,
        frozen: bool = False,
        match_args: bool = True,
        kw_only: bool = False,
        slots: bool = False,
        weakref_slot: bool = False,
) -> T | ta.Callable[[T], T]:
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
        return _ClassProcessor(_ClassProcessingContext(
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
        )).process_class()

    # See if we're being called as @dataclass or @dataclass().
    if cls is None:
        # We're called with parens.
        return wrap

    # We're called as @dataclass without parens.
    return wrap(cls)
