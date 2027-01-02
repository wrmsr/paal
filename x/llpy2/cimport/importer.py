"""
Pure-Python C header introspector (`CHeaderImporter`) built directly on `paal.tools.c.{preprocess,parsing,frontend}`.
"""
import typing as ta

from paal.tools.c.configs import PreprocessConfig
from paal.tools.c.frontend.constexpr import ConstExprEvaluator
from paal.tools.c.frontend.scopes import ScopeStack
from paal.tools.c.frontend.scopes import SymKind
from paal.tools.c.frontend.typeresolve import TypeResolver
from paal.tools.c.parsing import DeclGroup
from paal.tools.c.parsing import FuncDefNode
from paal.tools.c.parsing import NativeCParser
from paal.tools.c.parsing import declarator_name
from paal.tools.c.preprocess import NativePreprocessor
from paal.tools.c.targets import TargetSpec
from paal.tools.c.targets import host_target
from paal.tools.c.types import CType
from paal.tools.c.types import FuncType
from paal.tools.c.types import LayoutCalculator
from paal.tools.c.types import RecordRefType
from paal.tools.c.types import RecordRegistry
from paal.tools.c.vfs import HostFs
from paal.tools.c.vfs import VirtualFs

from .module import CHeaderModule


##


class CHeaderImporter:
    """Introspects C headers into a `CHeaderModule` using `paal.tools.c`'s pure-Python frontend."""

    def __init__(
            self,
            *,
            preprocessor: NativePreprocessor | None = None,
            parser: NativeCParser | None = None,
    ) -> None:
        super().__init__()

        self._pp = preprocessor if preprocessor is not None else NativePreprocessor()
        self._parser = parser if parser is not None else NativeCParser()

    def load_header(
            self,
            source: str,
            *,
            target: TargetSpec | None = None,
            preprocess: PreprocessConfig | None = None,
            vfs: VirtualFs | None = None,
            filename: str = '<cimport.h>',
            const_macros: ta.Sequence[str] = (),
    ) -> CHeaderModule:
        """
        Preprocess and parse `source` for `target`, resolving all typedefs, structs/unions, enums, function
        prototypes, and any requested integer/pointer `#define` macros listed in `const_macros`.
        """

        eff_target = target if target is not None else host_target()
        eff_pp = preprocess if preprocess is not None else PreprocessConfig()
        eff_vfs = vfs if vfs is not None else HostFs()

        probe_lines: list[str] = []
        macro_prefix = '__llpy2_macro_'
        if const_macros:
            probe_lines.append('enum __llpy2_macro_probes {')
            for m in const_macros:
                probe_lines.append(f'#ifdef {m}')
                probe_lines.append(f'    {macro_prefix}{m} = (long)({m}),')
                probe_lines.append('#endif')
            probe_lines.append('    __llpy2_macro_sentinel = 0')
            probe_lines.append('};')
        full_src = source + ('\n' + '\n'.join(probe_lines) + '\n' if probe_lines else '')

        pp_res = self._pp.preprocess(
            full_src,
            filename=filename,
            target=eff_target,
            config=eff_pp,
            vfs=eff_vfs,
        )
        tu = self._parser.parse(pp_res.source, filename=filename)

        records = RecordRegistry()
        layout = LayoutCalculator(eff_target, records)
        scopes = ScopeStack()
        type_resolver: TypeResolver
        const_eval = ConstExprEvaluator(
            layout=layout,
            scopes=scopes,
            resolve_type_name=lambda tn: type_resolver.resolve_type_name(tn),
        )
        type_resolver = TypeResolver(
            layout=layout,
            records=records,
            scopes=scopes,
            eval_const=const_eval.eval_int,
        )

        typedefs: dict[str, CType] = {}
        functions: dict[str, FuncType] = {}

        for decl in tu.decls:
            if isinstance(decl, DeclGroup):
                base_ty = type_resolver.resolve_specs(decl.specs)
                is_typedef = 'typedef' in decl.specs.storage

                for item in decl.declarators:
                    ty = type_resolver.apply_declarator(base_ty, item.declarator)

                    name = declarator_name(item.declarator)
                    if not name:
                        continue

                    if is_typedef:
                        scopes.define_typedef(name, ty)
                        typedefs[name] = ty
                    elif isinstance(ty, FuncType):
                        functions[item.asm_label or name] = ty

            elif isinstance(decl, FuncDefNode):
                base_ty = type_resolver.resolve_specs(decl.specs)
                ty = type_resolver.apply_declarator(base_ty, decl.declarator)
                name = declarator_name(decl.declarator)
                if name and isinstance(ty, FuncType):
                    functions[name] = ty

        constants: dict[str, int] = {}
        for sname, entry in scopes.global_scope._symbols.items():  # noqa: SLF001
            if entry.kind is SymKind.ENUM_CONST and entry.enum_value is not None:
                if sname.startswith(macro_prefix):
                    constants[sname[len(macro_prefix):]] = entry.enum_value
                elif sname != '__llpy2_macro_sentinel':
                    constants[sname] = entry.enum_value

        struct_tags: dict[str, RecordRefType] = {
            tname: ref
            for tname, ref in scopes.global_scope._tags.items()  # noqa: SLF001
            if isinstance(ref, RecordRefType)
        }

        return CHeaderModule(
            target=eff_target,
            records=records,
            layout=layout,
            typedefs=typedefs,
            struct_tags=struct_tags,
            functions=functions,
            constants=constants,
        )
