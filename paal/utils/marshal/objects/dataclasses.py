import annotationlib
import typing as ta

from ... import check
from ... import dataclasses as dc
from ... import reflect as rfl
from ...abstract import is_abstract_class
from ...collections.misc import unique
from ..api.configs import ConfigsGetter
from ..api.contexts import BaseFactoryContext
from ..api.contexts import MarshalFactoryContext
from ..api.contexts import UnmarshalFactoryContext
from ..api.metadata import get_class_metadata
from ..api.naming import Naming
from ..api.naming import as_naming
from ..api.naming import translate_name
from ..api.specs import Spec
from ..api.types import DuplexFactory
from ..api.types import Marshaler
from ..api.types import Unmarshaler
from .api import DEFAULT_FIELD_OPTIONS
from .api import DEFAULT_OBJECT_OPTIONS
from .api import FieldOptions
from .api import ObjectOptions
from .api import ObjectOptionsMetadata
from .infos import FieldInfo
from .infos import FieldInfos
from .specs import ObjectSpec


##


_NO_INIT_FIELD_DEFAULTS: ta.Final = FieldOptions(no_marshal=True, no_unmarshal=True)


def get_dataclass_options(
        ty: type,
        cfgs: ConfigsGetter | None = None,
) -> ObjectOptions:
    opts = DEFAULT_OBJECT_OPTIONS

    if cfgs is not None and (cfg_opts := cfgs(ty).get_all(ObjectOptions)):
        opts = opts.merge(*cfg_opts)

    if (md_opts := get_class_metadata(ty, ObjectOptionsMetadata, mro_merge=True)):
        opts = opts.merge(*(o.opts for o in md_opts))

    return opts


def _resolve_owner_annotations(
        owner_cls: type,
        localns: ta.Mapping[str, ta.Any],
) -> dict[str, ta.Any]:
    try:
        return ta.get_type_hints(owner_cls, localns=localns, include_extras=True)
    except Exception:  # noqa: BLE001
        return annotationlib.get_annotations(owner_cls, format=annotationlib.Format.FORWARDREF)


def _collect_field_owners_and_annotations(ty: type) -> tuple[dict[str, type], dict[str, ta.Any]]:
    localns = {
        cls.__name__: cls
        for cls in ty.__mro__
        if cls is not object
    }
    owners: dict[str, type] = {}
    anns: dict[str, ta.Any] = {}
    for base in reversed(ty.__mro__[:-1]):
        try:
            declared = annotationlib.get_annotations(base, format=annotationlib.Format.FORWARDREF)
        except Exception:  # noqa: BLE001
            declared = {}
        if not declared:
            continue
        resolved = _resolve_owner_annotations(base, localns)
        for fname in declared:
            owners[fname] = base
            anns[fname] = resolved.get(fname, declared[fname])
    return (owners, anns)


class _FieldInfoBuilder:
    def __init__(
            self,
            ty: type,
            configs: ConfigsGetter | None = None,
            *,
            obj_opts: ObjectOptions | None = None,
            rty: rfl.Instance | None = None,
            mirror: rfl.Mirror | None = None,
    ) -> None:
        self.ty = ty
        self.configs = configs
        self.obj_opts = obj_opts if obj_opts is not None else get_dataclass_options(ty, configs)
        self.mirror = rfl.or_global_mirror(mirror)
        self.rty = rty

        fn: Naming | None = None
        if (oo_fn := self.obj_opts.field_naming) is not None:
            fn = as_naming(oo_fn)
        if fn is None and configs is not None:
            if (cn := configs(ty).get(Naming)) is None:
                cn = configs().get(Naming)
            if cn is not None:
                fn = cn
        self.class_naming = fn

        self._owners, self._anns = _collect_field_owners_and_annotations(ty)
        self._mro: rfl.Mro | None = None

    def _get_mro(self) -> rfl.Mro:
        if (mro := self._mro) is None:
            inst = self.rty if self.rty is not None else self.mirror.reflect_type(self.ty)
            mro = self._mro = rfl.get_mro(inst)
        return mro

    def build_field_options(self, field: dc.Field[ta.Any]) -> FieldOptions:
        base = _NO_INIT_FIELD_DEFAULTS if not field.init else DEFAULT_FIELD_OPTIONS
        merged_opts = base.merge(self.obj_opts.field_defaults)

        if field.metadata and (field_opts := field.metadata.get(FieldOptions)) is not None:
            merged_opts = merged_opts.merge(field_opts)

        if (oo_fields := self.obj_opts.fields):
            if (oo_opts := oo_fields.get(field.name)) is None:
                oo_opts = oo_fields.get(None)
            if oo_opts is not None:
                merged_opts = merged_opts.merge(oo_opts)

        return merged_opts

    def _resolve_field_type(self, field: dc.Field[ta.Any], merged_opts: FieldOptions) -> rfl.Type:
        raw_ann = self._anns.get(field.name, field.type)
        f_rty = self.mirror.reflect_type(raw_ann)

        if rfl.has_type_vars(f_rty) and merged_opts.generic_replace is not False:
            owner_cls = self._owners.get(field.name, self.ty)
            owner_info = self.mirror.get_type_info(owner_cls)
            if (entry := self._get_mro().by_info.get(owner_info)) is not None:
                f_rty = entry.substitute_type(f_rty)

        return f_rty

    def build_field_info(self, field: dc.Field[ta.Any]) -> FieldInfo:
        merged_opts = self.build_field_options(field)
        f_ty = self._resolve_field_type(field, merged_opts)

        has_explicit_name = merged_opts.name is not None
        marshal_name: str | None
        unmarshal_names: list[str]

        if has_explicit_name:
            explicit_name = check.not_none(merged_opts.name)
            marshal_name = explicit_name
            unmarshal_names = unique([explicit_name, *(merged_opts.alts or ())])
        else:
            field_naming = field.metadata.get(Naming, self.class_naming) if field.metadata else self.class_naming
            if field_naming is not None:
                base_name = translate_name(field.name, as_naming(field_naming))
            else:
                base_name = field.name
            marshal_name = base_name
            unmarshal_names = unique([base_name, *(merged_opts.alts or ())])

        if merged_opts.embed and not has_explicit_name:
            marshal_name = check.not_none(marshal_name) + '_'
            unmarshal_names = [n + '_' for n in unmarshal_names]

        if merged_opts.no_marshal:
            marshal_name = None
        if merged_opts.no_unmarshal:
            unmarshal_names = []

        return FieldInfo(
            name=field.name,
            type=f_ty,
            marshal_name=marshal_name,
            unmarshal_names=tuple(unmarshal_names),
            options=merged_opts,
        )

    def build_field_infos(self) -> FieldInfos:
        return FieldInfos(tuple(
            self.build_field_info(field)
            for field in dc.fields(self.ty)
        ))


def get_dataclass_field_infos(
        ty: type,
        configs: ConfigsGetter | None = None,
        *,
        rty: rfl.Instance | None = None,
        mirror: rfl.Mirror | None = None,
) -> FieldInfos:
    return _FieldInfoBuilder(ty, configs, rty=rty, mirror=mirror).build_field_infos()


def get_dataclass_object_spec(
        ty: type,
        cfgs: ConfigsGetter | None = None,
        *,
        rty: rfl.Instance | None = None,
        mirror: rfl.Mirror | None = None,
) -> ObjectSpec:
    check.state(dc.is_dataclass(ty))
    check.state(not is_abstract_class(ty))

    obj_opts = get_dataclass_options(ty, cfgs)
    fib = _FieldInfoBuilder(ty, cfgs, obj_opts=obj_opts, rty=rty, mirror=mirror)
    fis = fib.build_field_infos()

    embeds: dict[str, ObjectSpec] = {}
    for fi in fis:
        if not fi.options.embed:
            continue

        e_rty = check.isinstance(fi.type, rfl.Instance)
        e_ty = rfl.get_runtime_type(e_rty)
        check.state(dc.is_dataclass(e_ty))
        e_spec = get_dataclass_object_spec(e_ty, cfgs, rty=e_rty, mirror=mirror)
        if e_spec.specials.set:
            raise ValueError(f'Embedded fields cannot have specials: {e_ty}')
        embeds[fi.name] = e_spec

    return ObjectSpec(
        ty=ty,
        fields=fis,
        specials=obj_opts.specials,
        ignore_unknown=bool(obj_opts.ignore_unknown),
        unwrap_if_single_field=obj_opts.unwrap_if_single_field,
        embeds=embeds,
    )


##


@ta.final
class DataclassFactory(DuplexFactory):
    """Derives ObjectSpecs from concrete dataclass types (including generic subclasses and parameterized aliases)."""

    def _derive_spec(self, ctx: BaseFactoryContext, spec: Spec) -> ObjectSpec | None:
        if not isinstance(spec, rfl.Instance):
            return None

        ty = rfl.get_runtime_type_or_none(spec)
        if ty is None or not dc.is_dataclass(ty) or is_abstract_class(ty):
            return None

        return get_dataclass_object_spec(
            ty,
            ctx.get_configs,
            rty=spec,
            mirror=ctx.get_mirror(),
        )

    def make_marshaler(self, ctx: MarshalFactoryContext, spec: Spec) -> ta.Callable[[], Marshaler] | None:
        if (osp := self._derive_spec(ctx, spec)) is None:
            return None
        return lambda: ctx.make_marshaler(osp)

    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, spec: Spec) -> ta.Callable[[], Unmarshaler] | None:
        if (osp := self._derive_spec(ctx, spec)) is None:
            return None
        return lambda: ctx.make_unmarshaler(osp)


DataclassMarshalerFactory = DataclassFactory
DataclassUnmarshalerFactory = DataclassFactory
