# ruff: noqa: SLF001 I001
"""
Code generation primitives (`_GenFunc`, `_GenClass`, `_FuncBuilder`) for dataclass aspect processors.

Kept clean and self-contained so generated function/class definitions remain readable and directly amenable to future
AOT/build-time dataclass codegen.
"""
import dataclasses as dc
import types
import typing as ta

from dataclasses import (  # type: ignore[attr-defined]  # noqa
    _make_annotate_function,  # noqa
    _set_new_attribute,  # noqa
)

from .inline import _GENERATED_ATTR


##


@dc.dataclass(frozen=True)
class _FuncSrc:
    params: ta.Sequence[str]
    body: ta.Sequence[str]

    _: dc.KW_ONLY

    decorator: str | None = None


NO_RETURN_TYPE = sentinel('NO_RETURN_TYPE')


@dc.dataclass(frozen=True)
class _GenFunc:
    name: str
    src: _FuncSrc | ta.Callable[[], _FuncSrc]

    _: dc.KW_ONLY

    locals: ta.Mapping[str, ta.Any] | None = None  # noqa
    return_type: ta.Any = NO_RETURN_TYPE
    overwrite_error: bool | str = False
    unconditional_add: bool = False
    annotation_fields: ta.Sequence[str] | None = None
    setter_src: _FuncSrc | ta.Callable[[], _FuncSrc] | None = None


@dc.dataclass(frozen=True)
class _ClassSrc:
    bases: ta.Sequence[str] = ()
    body: ta.Sequence[str] = ()
    funcs: ta.Sequence[_GenFunc] = ()

    _: dc.KW_ONLY

    decorator: str | None = None


@dc.dataclass(frozen=True)
class _GenClass:
    name: str
    src: _ClassSrc | ta.Callable[[], _ClassSrc]

    _: dc.KW_ONLY

    locals: ta.Mapping[str, ta.Any] | None = None  # noqa
    overwrite_error: bool | str = False
    unconditional_add: bool = False
    post_process: ta.Callable[[type, type], type] | None = None


_GenDef: ta.TypeAlias = _GenFunc | _GenClass


##


def _resolve_func_src(src: _FuncSrc | ta.Callable[[], _FuncSrc]) -> _FuncSrc:
    return src if isinstance(src, _FuncSrc) else src()


def _resolve_class_src(src: _ClassSrc | ta.Callable[[], _ClassSrc]) -> _ClassSrc:
    return src if isinstance(src, _ClassSrc) else src()


class _CodeBuilder:
    def __init__(
            self,
            globals: dict[str, ta.Any],  # noqa
            defs: ta.Sequence[_GenDef],
    ) -> None:
        super().__init__()

        self._globals = globals
        self._defs = list(defs)

    def _build_txt(
            self,
            fn_locals: dict[str, ta.Any],
            resolved: ta.Sequence[_FuncSrc | _ClassSrc],
    ) -> str:
        # txt is the entire function we're going to execute, including the bodies of all functions and classes we're
        # defining. Here's a greatly simplified version:
        #
        # def __create_fn__():
        #     def __init__(self, x, y):
        #         self.x = x
        #         self.y = y
        #
        #     class __dataclass_soa_view__:
        #         __final__ = True
        #         __slots__ = ('_soa', '_idx')
        #         ...
        #
        #     return (
        #         __init__,
        #         __dataclass_soa_view__,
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

        for i, (item, item_src) in enumerate(zip(self._defs, resolved)):
            if i:
                src.append('')

            if isinstance(item, _GenFunc):
                fn_src = ta.cast(_FuncSrc, item_src)
                self._append_fn_src(src, item.name, fn_src, indent=4)

                if item.setter_src is not None:
                    setter_src = _resolve_func_src(item.setter_src)
                    src.append('')
                    self._append_fn_src(src, item.name, setter_src, indent=4)
            else:
                cls_src = ta.cast(_ClassSrc, item_src)
                self._append_cls_src(src, item.name, cls_src, indent=4)

        # The names of all of the definitions, used for the return value of the outer function. Need to handle the
        # 0-tuple specially.
        if not self._defs:
            src.append('    return ()')
        else:
            src.extend([
                '',
                '    return (',
                *[f'        {d.name},' for d in self._defs],
                '    )',
            ])

        return '\n'.join(src)

    @staticmethod
    def _append_fn_src(src: list[str], name: str, fn_src: _FuncSrc, *, indent: int = 4) -> None:
        pad = ' ' * indent
        body_shift = ' ' * (indent - 4)

        if fn_src.decorator:
            src.append(f'{pad}{fn_src.decorator}')

        if len(fn_src.params) < 2:
            src.append(f'{pad}def {name}({", ".join(fn_src.params)}):')
        else:
            src.extend([
                f'{pad}def {name}(',
                *[f'{pad}    {p},' for p in fn_src.params],
                f'{pad}):',
            ])

        # Compute the text of the entire function, add it to the text we're generating.
        if body_shift:
            src.extend(f'{body_shift}{ln}' if ln else '' for ln in fn_src.body)
        else:
            src.extend(fn_src.body)

    @classmethod
    def _append_cls_src(cls, src: list[str], name: str, cls_src: _ClassSrc, *, indent: int = 4) -> None:
        pad = ' ' * indent
        inner_pad = ' ' * (indent + 4)

        if cls_src.decorator:
            src.append(f'{pad}{cls_src.decorator}')

        if cls_src.bases:
            src.append(f'{pad}class {name}({", ".join(cls_src.bases)}):')
        else:
            src.append(f'{pad}class {name}:')

        has_content = False
        if cls_src.body:
            has_content = True
            src.extend(f'{inner_pad}{ln}' if ln else '' for ln in cls_src.body)

        for fn in cls_src.funcs:
            if has_content:
                src.append('')
            has_content = True
            fn_src = _resolve_func_src(fn.src)
            cls._append_fn_src(src, fn.name, fn_src, indent=indent + 4)

            if fn.setter_src is not None:
                setter_src = _resolve_func_src(fn.setter_src)
                src.append('')
                cls._append_fn_src(src, fn.name, setter_src, indent=indent + 4)

        if not has_content:
            src.append(f'{inner_pad}pass')

    @staticmethod
    def _collect_locals(
            defs: ta.Sequence[_GenDef],
            resolved: ta.Sequence[_FuncSrc | _ClassSrc],
    ) -> dict[str, ta.Any]:
        fn_locals: dict[str, ta.Any] = {}
        for item, item_src in zip(defs, resolved):
            if item.locals:
                fn_locals.update(item.locals)
            if isinstance(item, _GenClass):
                cls_src = ta.cast(_ClassSrc, item_src)
                for m in cls_src.funcs:
                    if m.locals:
                        fn_locals.update(m.locals)
        return fn_locals

    def _add_item_to_class(
            self,
            cls: type,
            item: _GenDef,
            cf_obj: ta.Any,
    ) -> None:
        if isinstance(item, _GenClass):
            cf_cls = ta.cast(type, cf_obj)
            cf_cls.__qualname__ = f'{cls.__qualname__}.{item.name}'
            cf_cls.__module__ = cls.__module__

            for mname, mval in cf_cls.__dict__.items():
                if isinstance(mval, property):
                    if mval.fget is not None:
                        mval.fget.__qualname__ = f'{cf_cls.__qualname__}.{mname}'
                        setattr(mval.fget, _GENERATED_ATTR, True)

                    if mval.fset is not None:
                        mval.fset.__qualname__ = f'{cf_cls.__qualname__}.{mname}'
                        setattr(mval.fset, _GENERATED_ATTR, True)

                elif isinstance(mval, types.FunctionType):
                    mval.__qualname__ = f'{cf_cls.__qualname__}.{mname}'
                    setattr(mval, _GENERATED_ATTR, True)

                elif (
                        isinstance(mval, (classmethod, staticmethod)) and
                        isinstance(mval.__func__, types.FunctionType)
                ):
                    mval.__func__.__qualname__ = f'{cf_cls.__qualname__}.{mname}'
                    setattr(mval.__func__, _GENERATED_ATTR, True)

            if item.post_process is not None:
                cf_cls = item.post_process(cls, cf_cls)
            cf_obj = cf_cls

        elif isinstance(item, _GenFunc):
            if isinstance(cf_obj, property):
                if cf_obj.fget is not None:
                    cf_obj.fget.__qualname__ = f'{cls.__qualname__}.{item.name}'
                    setattr(cf_obj.fget, _GENERATED_ATTR, True)

                if cf_obj.fset is not None:
                    cf_obj.fset.__qualname__ = f'{cls.__qualname__}.{item.name}'
                    setattr(cf_obj.fset, _GENERATED_ATTR, True)

            else:
                cf_obj.__qualname__ = f'{cls.__qualname__}.{cf_obj.__name__}'
                setattr(cf_obj, _GENERATED_ATTR, True)

                if item.annotation_fields is not None:
                    return_type = item.return_type
                    if return_type is NO_RETURN_TYPE:
                        return_type = dc.MISSING
                    annotate_fn = _make_annotate_function(cls, item.name, item.annotation_fields, return_type)
                    cf_obj.__annotate__ = annotate_fn

        else:
            raise TypeError(item)

        if item.unconditional_add:
            setattr(cls, item.name, cf_obj)

        else:
            already_exists = _set_new_attribute(cls, item.name, cf_obj)

            # See if it's an error to overwrite this particular attribute.
            if already_exists and (msg_extra := item.overwrite_error):
                error_msg = f'Cannot overwrite attribute {item.name} in class {cls.__name__}'
                if msg_extra is not True:
                    error_msg = f'{error_msg} {msg_extra}'

                raise TypeError(error_msg)

    def add_items_to_class(self, cls: type) -> None:
        resolved: list[_FuncSrc | _ClassSrc] = [
            _resolve_func_src(d.src) if isinstance(d, _GenFunc) else _resolve_class_src(d.src)
            for d in self._defs
        ]
        fn_locals = self._collect_locals(self._defs, resolved)

        txt = self._build_txt(fn_locals, resolved)

        ns: dict[str, ta.Any] = {}
        exec(txt, self._globals, ns)  # noqa: S102
        cf_objs = ns['__create_fn__'](**fn_locals)

        # Now that we've generated the functions/classes, assign them into cls.
        for item, cf_obj in zip(self._defs, cf_objs):
            self._add_item_to_class(cls, item, cf_obj)
