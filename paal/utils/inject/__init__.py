# ruff: noqa: I001
# flake8: noqa: E402
# @paal-recommended-import-alias "inj"
from .. import dataclasses as _dc


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)


##


lazy from .helpers.id import (
    Id,
)

lazy from .helpers.late import (
    Late,
    bind_late,
)

lazy from .helpers.managed import (
    create_managed_injector,
    make_managed_provider,
)

lazy from .helpers.multis import (
    ItemsBinderHelper,
    bind_map_entry_const,
    bind_set_entry_const,
    items_binder_helper,
)

lazy from .binder import (
    bind,
    bind_as_fn,
)

lazy from .bindings import (
    Binding,
)

lazy from .eagers import (
    Eager,
)

lazy from .elements import (
    CollectedElements,
    Element,
    ElementGenerator,
    Elemental,
    Elements,
    ElementsRewriter,
    as_elements,
    collect_elements,
    iter_elements,
)

lazy from .errors import (
    BaseKeyError,
    ConflictingKeyError,
    CyclicDependencyError,
    DeadInjectorError,
    DuplicateMapKeyError,
    UnboundKeyError,
)

lazy from .injector import (
    Injector,
    create_injector,
)

lazy from .inspect import (
    Kwarg,
    Kwargs,
    KwargsTarget,
    build_kwargs_target,
    tag,
    tags,
    target,
)

lazy from .keychain import (
    KeyChain,
    KeyChainEntry,
)

lazy from .keys import (
    Key,
    as_key,
)

lazy from .multis import (
    MapBinder,
    MapBinding,
    MapProvider,
    SetBinder,
    SetBinding,
    SetProvider,
    is_map_multi_key,
    is_set_multi_key,
    map_binder,
    set_binder,
)

lazy from .overrides import (
    Overrider,
    Overrides,
    override,
    override_,
    overrider,
)

lazy from .privates import (
    Expose,
    Private,
    expose,
    private,
)

lazy from .providers import (
    ConstProvider,
    CtorProvider,
    FnProvider,
    LinkProvider,
    Provider,
)

lazy from .types import (
    Tag,
)
