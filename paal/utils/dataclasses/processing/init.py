# ruff: noqa: SLF001 I001
import dataclasses as dc
import typing as ta

from dataclasses import (  # type: ignore[attr-defined]  # noqa
    _DataclassParams,  # noqa
    _FIELDS,  # noqa
    _FIELD_INITVAR,  # noqa
    _HAS_DEFAULT_FACTORY,  # noqa
    _PARAMS,  # noqa
    _POST_INIT_NAME,  # noqa
    _auto_docstring,  # noqa
    _hash_action,  # noqa
    _hash_add,  # noqa
    _hash_exception,  # noqa
    _hash_set_none,  # noqa
    _set_new_attribute,  # noqa
)

from ...cached import cached_nullary
from ..names import _BUILTIN_TYPE_ERROR_LOCAL
from ..names import _BUILTIN_TYPE_LOCAL
from ..names import _DEFAULT_VALUE_LOCAL_PREFIX
from ..names import _HAS_DEFAULT_VALUE_FACTORY_LOCAL
from ..names import _INLINE_VAL_ATTR_PREFIX
from ..names import _OBJECT_SETATTR_LOCAL
from ..names import _SELF_LOCAL
from .base import _AspectProcessor
from .codegen import _FuncSrc
from .codegen import _GenFunc


T = ta.TypeVar('T')


##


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
                        val_var = f'__{_INLINE_VAL_ATTR_PREFIX}__{fi.f.name}__'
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
                _GenFunc(
                    '__init__',
                    self._build_src,
                    locals=fn_locals,
                    return_type=None,
                    annotation_fields=annotation_flds,
                ),
            ],
        )
