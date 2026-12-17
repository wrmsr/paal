"""`OpCompiler`: compiles `pre_slots` and `post_slots` `Op`s into clean Python installer source via `PyWriter`."""
import dataclasses as dc
import typing as ta

from ...pygen import GlobalRef
from ...pygen import PyWriter
from ...pygen import inline_literal
from ..names import CLS_IDENT
from ..names import CTX_IDENT
from ..names import GLOBALS_IDENT
from ..names import IDENT_PREFIX
from ..names import OWNER_CLS_IDENT
from ..names import SPEC_IDENT
from .globals import NO_RETURN_TYPE
from .globals import PROPERTY_GLOBAL
from .globals import SET_CLS_ATTR_GLOBAL
from .globals import IfAttrPresent
from .globals import all_fn_globals
from .ops import AddClassOp
from .ops import AddMethodOp
from .ops import AddPropertyOp
from .ops import Op
from .ops import OpRef
from .ops import Ref
from .ops import SetAttrOp
from .ops import add_ref
from .ops import get_op_refs
from .values import Bindings


##


@dc.dataclass(frozen=True, kw_only=True)
class CompiledInstaller:
    pre_fn_name: str
    post_fn_name: str | None

    fn_lines: tuple[str, ...]
    refs: frozenset[Ref]

    @property
    def has_post(self) -> bool:
        return self.post_fn_name is not None


class OpCompiler:
    PRE_FN_NAME: ta.ClassVar[str] = '_process_dataclass'
    POST_FN_NAME: ta.ClassVar[str] = '_process_dataclass_post'

    def _emit_set_cls_attr(
            self,
            w: PyWriter,
            attr_name: str,
            value_src: str,
            if_present: IfAttrPresent,
            *,
            overwrite_error_suffix: str | None = None,
            set_qualname: bool = False,
            annotation_fields: tuple[str, ...] | None = None,
            return_type: ta.Any = NO_RETURN_TYPE,
            refs: set[Ref],
    ) -> None:
        args: list[str | tuple[str, tuple[str, ...]]] = [
            CLS_IDENT,
            repr(attr_name),
            value_src,
            repr(if_present),
        ]
        if overwrite_error_suffix is not None:
            args.append(f'overwrite_error_suffix={overwrite_error_suffix!r}')
        if set_qualname:
            args.append('set_qualname=True')
        has_multiline_ann = bool(annotation_fields)
        if annotation_fields is not None:
            if has_multiline_ann:
                args.append(('annotation_fields', annotation_fields))
            else:
                args.append('annotation_fields=()')
        if return_type is not NO_RETURN_TYPE:
            lit = inline_literal(return_type)
            if lit is None:
                raise TypeError(f'Unsupported return_type literal: {return_type!r}')
            args.append(f'return_type={lit}')

        fn_ident = add_ref(SET_CLS_ATTR_GLOBAL, refs).ident
        if not has_multiline_ann:
            str_args = ta.cast('list[str]', args)
            single = f'{fn_ident}({", ".join(str_args)})'
            if len(single) + w.level * 4 <= 120:
                w.line(single)
                return

        with w.parens(f'{fn_ident}(', ')'):
            for a in args:
                if isinstance(a, tuple):
                    kw, items = a
                    with w.parens(f'{kw}=(', '),'):
                        for item in items:
                            w.line(f'{item!r},')
                else:
                    w.line(f'{a},')

    def _compile_stage(
            self,
            w: PyWriter,
            fn_name: str,
            ops: ta.Sequence[Op],
            bindings: Bindings,
    ) -> set[Ref]:
        body_w = PyWriter()
        refs: set[Ref] = set()

        for i, op in enumerate(ops):
            if i:
                body_w.blank()

            if isinstance(op, SetAttrOp):
                if isinstance(v := op.value, OpRef):
                    vs = v.ident()
                elif isinstance(v, GlobalRef):
                    vs = v.ident
                else:
                    lit = inline_literal(v)
                    if lit is None:
                        raise TypeError(f'Non-literal SetAttrOp value: {v!r}')
                    vs = lit

                self._emit_set_cls_attr(
                    body_w,
                    op.name,
                    vs,
                    op.if_present,
                    overwrite_error_suffix=op.overwrite_error_suffix,
                    refs=refs,
                )

            elif isinstance(op, AddMethodOp):
                if op.preamble_lines:
                    body_w.embed(op.preamble_lines)
                    body_w.blank()

                body_w.embed(op.lines)
                body_w.blank()
                self._emit_set_cls_attr(
                    body_w,
                    op.name,
                    op.name,
                    op.if_present,
                    overwrite_error_suffix=op.overwrite_error_suffix,
                    set_qualname=True,
                    annotation_fields=op.annotation_fields,
                    return_type=op.return_type,
                    refs=refs,
                )

            elif isinstance(op, AddPropertyOp):
                gen_ident = f'{IDENT_PREFIX}property__{op.name}__'
                prop_ident = add_ref(PROPERTY_GLOBAL, refs).ident

                with body_w.def_(gen_ident):
                    body_w.line(f'@{prop_ident}')
                    body_w.embed(op.get_lines)

                    if op.set_lines is not None:
                        body_w.blank()
                        body_w.line(f'@{op.name}.setter')
                        body_w.embed(op.set_lines)

                    if op.del_lines is not None:
                        body_w.blank()
                        body_w.line(f'@{op.name}.deleter')
                        body_w.embed(op.del_lines)

                    body_w.blank()
                    body_w.line(f'return {op.name}')

                body_w.blank()
                self._emit_set_cls_attr(
                    body_w,
                    op.name,
                    f'{gen_ident}()',
                    op.if_present,
                    set_qualname=True,
                    refs=refs,
                )

            elif isinstance(op, AddClassOp):
                body_w.embed(op.lines)
                body_w.blank()

                self._emit_set_cls_attr(
                    body_w,
                    op.name,
                    op.name,
                    op.if_present,
                    set_qualname=True,
                    refs=refs,
                )

                if op.finalize_hook is not None:
                    hook_ident = add_ref(op.finalize_hook, refs).ident
                    call_args = ', '.join((CLS_IDENT, op.name, CTX_IDENT, *op.finalize_extra_args))
                    if op.reassign_local_from_finalize:
                        body_w.line(f'{op.name} = {hook_ident}({call_args})')
                    else:
                        body_w.line(f'{hook_ident}({call_args})')

            else:
                raise TypeError(op)

        for op in ops:
            refs.update(get_op_refs(op))

        known_globals = all_fn_globals()
        params = (
            CLS_IDENT,
            SPEC_IDENT,
            CTX_IDENT,
            GLOBALS_IDENT,
        )

        with w.def_(fn_name, params):
            has_bindings = False
            if any(isinstance(op, AddClassOp) for op in ops):
                w.line(f'{OWNER_CLS_IDENT} = {CLS_IDENT}')
                has_bindings = True
            for r, v in sorted(bindings.items(), key=lambda kv: kv[0].name):
                w.line(f'{r.ident()} = {v.src()}')
                has_bindings = True

            for g in sorted((r for r in refs if isinstance(r, GlobalRef)), key=lambda r: r.ident):
                if g not in known_globals:
                    raise KeyError(f'Unregistered FnGlobal: {g!r}')
                w.line(f'{g.ident} = {GLOBALS_IDENT}[{g.ident!r}]')
                has_bindings = True

            body_lines = body_w.get_lines()
            if has_bindings and body_lines:
                w.blank()
            if body_lines:
                w.embed(body_lines)

        return refs

    def compile(
            self,
            pre_ops: ta.Sequence[Op],
            *,
            pre_bindings: Bindings | None = None,
            post_ops: ta.Sequence[Op] = (),
            post_bindings: Bindings | None = None,
    ) -> CompiledInstaller:
        w = PyWriter()
        refs = self._compile_stage(
            w,
            self.PRE_FN_NAME,
            pre_ops,
            pre_bindings or {},
        )

        post_fn_name: str | None = None
        if post_ops:
            post_fn_name = self.POST_FN_NAME
            w.blank()
            post_refs = self._compile_stage(
                w,
                post_fn_name,
                post_ops,
                post_bindings or {},
            )
            refs.update(post_refs)

        return CompiledInstaller(
            pre_fn_name=self.PRE_FN_NAME,
            post_fn_name=post_fn_name,
            fn_lines=tuple(w.get_lines()),
            refs=frozenset(refs),
        )
