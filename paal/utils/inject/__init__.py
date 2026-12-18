# ruff: noqa: I001
from .. import dataclasses as _dc

lazy from .binder import (
    bind as bind,
    bind_as_fn as bind_as_fn,
)
lazy from .bindings import (
    Binding as Binding,
)
lazy from .eagers import (
    Eager as Eager,
)
lazy from .elements import (
    CollectedElements as CollectedElements,
    Element as Element,
    ElementGenerator as ElementGenerator,
    Elemental as Elemental,
    Elements as Elements,
    ElementsRewriter as ElementsRewriter,
    as_elements as as_elements,
    collect_elements as collect_elements,
    iter_elements as iter_elements,
)
lazy from .errors import (
    BaseKeyError as BaseKeyError,
    ConflictingKeyError as ConflictingKeyError,
    CyclicDependencyError as CyclicDependencyError,
    DeadInjectorError as DeadInjectorError,
    DuplicateMapKeyError as DuplicateMapKeyError,
    UnboundKeyError as UnboundKeyError,
)
lazy from .helpers.id import (
    Id as Id,
)
lazy from .helpers.late import (
    Late as Late,
    bind_late as bind_late,
)
lazy from .helpers.multis import (
    ItemsBinderHelper as ItemsBinderHelper,
    bind_map_entry_const as bind_map_entry_const,
    bind_set_entry_const as bind_set_entry_const,
    items_binder_helper as items_binder_helper,
)
lazy from .injector import (
    Injector as Injector,
    create_injector as create_injector,
)
lazy from .inspect import (
    Kwarg as Kwarg,
    Kwargs as Kwargs,
    KwargsTarget as KwargsTarget,
    build_kwargs_target as build_kwargs_target,
    tag as tag,
    tags as tags,
    target as target,
)
lazy from .keychain import (
    KeyChain as KeyChain,
    KeyChainEntry as KeyChainEntry,
)
lazy from .keys import (
    Key as Key,
    as_key as as_key,
)
lazy from .multis import (
    MapBinder as MapBinder,
    MapBinding as MapBinding,
    MapProvider as MapProvider,
    SetBinder as SetBinder,
    SetBinding as SetBinding,
    SetProvider as SetProvider,
    is_map_multi_key as is_map_multi_key,
    is_set_multi_key as is_set_multi_key,
    map_binder as map_binder,
    set_binder as set_binder,
)
lazy from .overrides import (
    Overrider as Overrider,
    Overrides as Overrides,
    override as override,
    override_ as override_,
    overrider as overrider,
)
lazy from .privates import (
    Expose as Expose,
    Private as Private,
    expose as expose,
    private as private,
)
lazy from .providers import (
    ConstProvider as ConstProvider,
    CtorProvider as CtorProvider,
    FnProvider as FnProvider,
    LinkProvider as LinkProvider,
    Provider as Provider,
)
lazy from .types import (
    Tag as Tag,
)


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)
