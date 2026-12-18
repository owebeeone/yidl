"""Independent role requirements. This module never reads the Lifecycle compiler."""

from __future__ import annotations

from dataclasses import dataclass

type Tests = tuple[tuple[str, str | bool], ...]

# Relative application order within the projection, before Astichi orders inserts.
ORDER = """
classes classvars initvar_local_defaults plain_init_assignments local_store_init_assignments
default_factory_evals default_factory_args plain_properties const_properties static_properties
lazy_setters static_default_factory_args local_store_properties binding_properties
owned_default_properties owned_default_compare_guards managed_default_properties
managed_default_compare_guards transient_default_properties managed_current_properties
transient_current_properties owned_current_properties managed_working_properties
managed_working_compare_guards owned_working_properties owned_working_compare_guards
transient_working_properties apply_prepared_commit_helpers prepare_commit_helpers rollback_helpers
prepare_commit_dispatch apply_prepared_commit_dispatch rollback_dispatch managed_prepare_commit
managed_apply_prepared_commit owned_apply_prepared_commit transient_apply_prepared_commit
managed_rollback owned_rollback transient_rollback owned_prepare_commit
""".split()


@dataclass(frozen=True)
class Wire:
    name: str
    template: str
    hole: str
    # Source properties for identifier and external ports respectively.
    identifiers: dict[str, str]
    externals: dict[str, str]
    build: str
    index: tuple[str, ...]
    order: str
    path: tuple[tuple[str, tuple[str, ...]], ...]


@dataclass(frozen=True)
class Route:
    collection: str
    owner: str | None
    cases: tuple[tuple[Tests, Wire], ...]
    filter: Tests = ()


def wire(
    name: str,
    template: str,
    hole: str,
    ids: dict[str, str] | None = None,
    ext: dict[str, str] | None = None,
    *,
    build: str | None = None,
    index: tuple[str, ...] = ("FieldOrder",),
    order: str = "FieldOrder",
    parent: str | None = None,
    via: str = "FieldOrder",
) -> Wire:
    root = "Root" if name == "CoreClassDefinition" else "ClassDef"
    path = ((root, ()),) if parent is None else ((root, ()), (parent, (via,)))
    return Wire(
        name, template, hole, ids or {}, ext or {}, build or name, index, order, path
    )


def case(w: Wire, **tests: str | bool) -> tuple[Tests, Wire]:
    return tuple(tests.items()), w


def requirements() -> dict[str, Route]:
    result: dict[str, Route] = {}
    kinds = {
        "ClassVarFields": "classvar",
        "InitVarFields": "initvar",
        "PlainFields": "field",
        "ConstFields": "const",
        "LocalStoreFields": "local_store",
        "StaticFields": "static",
        "BindingFields": "binding",
        "TransientFields": "transient",
    }

    def add(
        edge: str,
        collection: str,
        *choices: tuple[Tests, Wire],
        owner: str | None = "FieldOwner",
    ) -> None:
        if edge in result:
            raise ValueError(edge)
        where = (("FieldKind", kinds[collection]),) if collection in kinds else ()
        result[edge] = Route(collection, owner, choices, where)

    add(
        "classes",
        "Classes",
        case(
            wire(
                "CoreClassDefinition",
                "CoreClassProduction",
                "function_body",
                build="ClassDef",
                index=("ClassOrder",),
                order="ClassOrder",
            )
        ),
        owner=None,
    )
    base = "facade_properties"
    slot = {"state_slot": "ValueSlotName"}
    named = dict(slot, field_name="FieldName")
    getter = {"property_getter_name": "FieldName"}
    prop = dict(
        getter,
        property_setter_name="FieldName",
        property_setter_target_name="FieldName",
    )
    for prefix, collection, name in (
        ("plain", "PlainFields", "PlainFieldProperty"),
        ("local_store", "LocalStoreFields", "LocalStoreProperty"),
    ):
        add(
            prefix + "_properties",
            collection,
            case(wire(name, "PlainProperty", base, prop, slot)),
        )
    add(
        "const_properties",
        "ConstFields",
        case(wire("ConstFieldProperty", "ConstReadOnlyProperty", base, prop, named)),
    )
    add(
        "binding_properties",
        "BindingFields",
        case(
            wire(
                "BindingMapFieldProperty",
                "BindingMapProperty",
                base,
                prop,
                named,
                build="BindingFieldProperty",
            ),
            BindingShape="map",
        ),
        case(wire("BindingFieldProperty", "BindingProperty", base, prop, named)),
    )
    add(
        "static_properties",
        "StaticFields",
        case(
            wire(
                "StaticUnsetFieldProperty",
                "StaticUnsetProperty",
                base,
                prop,
                named,
                build="StaticFieldProperty",
            ),
            HasDefault=False,
            HasDefaultFactory=False,
        ),
        case(
            wire(
                "StaticDefaultFieldProperty",
                "StaticDefaultProperty",
                base,
                dict(prop, default_value_name="DefaultValueParamName"),
                named,
                build="StaticFieldProperty",
            ),
            HasDefault=True,
            HasDefaultFactory=False,
        ),
        case(
            wire(
                "StaticDefaultFactoryFieldProperty",
                "StaticDefaultFactoryProperty",
                base,
                dict(prop, default_factory_name="DefaultFactoryParamName"),
                named,
                build="StaticFieldProperty",
            ),
            HasDefaultFactory=True,
        ),
    )
    add(
        "lazy_setters",
        "StaticFields",
        case(
            wire(
                "MutableLazySetter",
                "MutableLazyAssignment",
                "lazy_setter_body",
                ext=slot,
                parent="StaticFieldProperty",
            ),
            Mutable=True,
        ),
    )

    current = {"current_slot": "CurrentSlotName"}
    working = {"working_slot": "WorkingSlotName"}
    staged = {"staged_slot": "StagedSlotName"}
    edit = dict(current, **working, tx_index="TxIndex")
    for family, collection in (
        ("managed", "IndexedTransactionalFields"),
        ("owned", "IndexedOwnedFields"),
        ("transient", "IndexedTransientFields"),
    ):
        title = family.title()
        if family == "transient":
            read = wire(
                "TransientCurrentPropertyContribution",
                "TransientCurrentProperty",
                "current_facade_properties",
                getter,
                current,
                build="TransientCurrentProperty",
            )
            add("transient_current_properties", "TransientFields", case(read))
        else:
            read = wire(
                title + "CurrentFacadeProperty",
                title + "CurrentProperty",
                "current_facade_properties",
                prop,
                dict(current, field_name="FieldName"),
            )
            add(family + "_current_properties", collection, case(read))
        for view in ("default", "working"):
            name = title + view.title() + "FacadeProperty"
            target = view + "_facade_properties"
            key = family + "_" + view
            if family == "owned":
                ref = dict(edit, field_name="FieldName")
                add(
                    key + "_properties",
                    collection,
                    case(
                        wire(
                            "OwnedMap" + view.title() + "FacadeProperty",
                            "OwnedMap" + view.title() + "Property",
                            target,
                            prop,
                            ref,
                            build=name,
                        ),
                        BindingShape="map",
                    ),
                    case(
                        wire(
                            name, "Owned" + view.title() + "Property", target, prop, ref
                        )
                    ),
                )
            elif family == "transient":
                add(
                    key + "_properties",
                    collection,
                    case(
                        wire(
                            "Transient"
                            + view.title()
                            + "WorkingDefaultFactoryProperty",
                            "TransientWorkingDefaultFactoryProperty",
                            target,
                            dict(
                                prop,
                                working_default_factory_name="WorkingDefaultFactoryParamName",
                            ),
                            edit,
                            build=name,
                        ),
                        HasWorkingDefaultFactory=True,
                    ),
                    case(wire(name, "TransientFacadeProperty", target, prop, edit)),
                )
            elif view == "working":
                thaw = dict(prop, thaw_func_name="ThawParamName")
                slots = dict(current, **working, working_tx_index="TxIndex")
                add(
                    key + "_properties",
                    collection,
                    case(
                        wire(
                            "ManagedOptionalThawWorkingFacadeProperty",
                            "ManagedOptionalThawWorkingProperty",
                            target,
                            thaw,
                            slots,
                            build=name,
                        ),
                        HasThaw=True,
                        HasOptionalNone=True,
                    ),
                    case(
                        wire(
                            "ManagedThawWorkingFacadeProperty",
                            "ManagedThawWorkingProperty",
                            target,
                            thaw,
                            slots,
                            build=name,
                        ),
                        HasThaw=True,
                    ),
                    case(wire(name, "ManagedWorkingProperty", target, prop, edit)),
                )
            else:
                add(
                    key + "_properties",
                    collection,
                    case(wire(name, "ManagedDefaultProperty", target, prop, edit)),
                )
            if family != "transient":
                add(
                    key + "_compare_guards",
                    collection,
                    case(
                        wire(
                            title + view.title() + "IdentityCompareGuard",
                            "IdentityCompareGuard",
                            "compare_guard",
                            parent=name,
                        ),
                        Compare="identity",
                    ),
                )
        for phase in ("Rollback", "ApplyPreparedCommit"):
            label = "rollback" if phase == "Rollback" else "apply_prepared_commit"
            ports = working if family == "transient" else working | staged
            if family != "transient" and phase != "Rollback":
                ports = ports | current
            template = (
                "TransientClearWorkingBranch"
                if family == "transient"
                else title + phase + "Branch"
            )
            add(
                family + "_" + label,
                collection,
                case(
                    wire(
                        title + phase,
                        template,
                        label + "_fields_body",
                        ext=ports,
                        parent=phase + "Fields",
                        via="TxIndex",
                    )
                ),
            )

    def prepare(name: str, root: str, freeze: bool = False) -> Wire:
        template = name + ("CommitBranch" if name.startswith("Owned") else "Branch")
        return wire(
            name + "Commit",
            template,
            "prepare_commit_fields_body",
            {"freeze_func_name": "FreezeParamName"} if freeze else {},
            working | staged,
            build=root,
            parent="PrepareCommitFields",
            via="TxIndex",
        )

    add(
        "managed_prepare_commit",
        "IndexedTransactionalFields",
        case(
            prepare("ManagedOptionalFreezePrepare", "ManagedPrepareCommit", True),
            HasFreeze=True,
            HasOptionalNone=True,
        ),
        case(
            prepare("ManagedFreezePrepare", "ManagedPrepareCommit", True),
            HasFreeze=True,
        ),
        case(prepare("ManagedPlainPrepare", "ManagedPrepareCommit")),
    )
    add(
        "owned_prepare_commit",
        "IndexedOwnedFields",
        case(prepare("OwnedMapPrepare", "OwnedPrepareCommit"), BindingShape="map"),
        case(prepare("OwnedPrepare", "OwnedPrepareCommit")),
    )
    for phase, label, dispatch in (
        ("PrepareCommit", "prepare_commit", "prepare_commit"),
        ("ApplyPreparedCommit", "apply_prepared_commit", "commit"),
        ("Rollback", "rollback", "rollback"),
    ):
        key = label + "_fields_function_name"
        fn = {key: phase + "FieldsFunctionName"}
        target = (
            "rollback" if phase == "Rollback" else "commit"
        ) + "_transaction_helpers"
        add(
            label + "_helpers",
            "TxKeys",
            case(
                wire(
                    phase + "Fields",
                    phase + "FieldsFunction",
                    target,
                    fn,
                    index=("TxIndex",),
                    order="TxIndex",
                )
            ),
            owner="TxOwner",
        )
        add(
            label + "_dispatch",
            "TxKeys",
            case(
                wire(
                    phase + "Dispatch",
                    phase + "DispatchBranch",
                    dispatch + "_transaction_dispatch_body",
                    ext=dict(fn, tx_index_value="TxIndex"),
                    index=("TxIndex",),
                    order="TxIndex",
                )
            ),
            owner="TxOwner",
        )
    init = "state_init_body"
    add(
        "classvars",
        "ClassVarFields",
        case(
            wire(
                "ClassVarDefault",
                "ClassVarDefaultAssignment",
                "facade_base_body",
                dict(
                    classvar_name="FieldName",
                    classvar_value_name="DefaultValueParamName",
                ),
            ),
            HasDefault=True,
        ),
    )
    add(
        "initvar_local_defaults",
        "InitVarFields",
        case(
            wire(
                "InitVarLocalDefault",
                "InitVarLocalDefaultAssignment",
                init,
                dict(
                    init_value_name="FieldName",
                    default_value_name="DefaultValueParamName",
                ),
            ),
            Init=False,
            HasDefault=True,
            HasDefaultFactory=False,
        ),
    )
    add(
        "plain_init_assignments",
        "PlainFields",
        case(
            wire(
                "PlainDefaultAssignment",
                "PlainStateAssignment",
                init,
                dict(init_value_name="DefaultValueParamName"),
                slot,
            ),
            Init=False,
            HasDefault=True,
            HasDefaultFactory=False,
        ),
        case(
            wire(
                "PlainInitAssignment",
                "PlainStateAssignment",
                init,
                dict(init_value_name="FieldName"),
                slot,
            ),
            Init=True,
            HasDefaultFactory=False,
        ),
    )
    add(
        "local_store_init_assignments",
        "LocalStoreFields",
        case(
            wire(
                "LocalStoreNoneInitAssignment",
                "LocalStoreNoneAssignment",
                init,
                ext=slot,
                build="LocalStoreInitAssignment",
            ),
            HasDefault=False,
            HasDefaultFactory=False,
        ),
        case(
            wire(
                "LocalStoreDefaultInitAssignment",
                "LocalStoreDefaultAssignment",
                init,
                dict(default_value_name="DefaultValueParamName"),
                slot,
                build="LocalStoreInitAssignment",
            ),
            HasDefault=True,
        ),
    )
    for edge, route in factory_contracts().items():
        result[edge] = route
    return result


def factory_contracts() -> dict[str, Route]:
    evaluations = []
    for kind, shape, template in [
        ("owned", "scalar", "OwnedScalar"),
        ("owned", "map", "OwnedMap"),
        ("field", None, "Stored"),
        ("managed", None, "Stored"),
        ("initvar", None, "InitVar"),
        ("transient", None, "Stored"),
        ("binding", None, "Binding"),
        ("const", None, "Stored"),
        ("local_store", None, "Stored"),
        ("static", None, "Static"),
    ]:
        for init in (
            [True, False] if kind not in ("local_store", "static") else [None]
        ):
            tests: dict[str, str | bool] = {"EvalFieldKind": kind}
            if shape:
                tests["EvalBindingShape"] = shape
            if init is not None:
                tests["EvalInit"] = init
            term = "Placeholder" if kind == "static" else ("Init" if init else "NoInit")
            resource = template + "DefaultFactoryEval" + term
            ident = {"default_factory_name": "EvalDefaultFactoryParamName"}
            if kind != "static":
                ident["field_name"] = "EvalFieldName"
            ext = {}
            if kind == "binding":
                ext["property_name"] = "EvalFieldName"
            if kind == "owned":
                ext["field_name_value"] = "EvalFieldName"
            if kind == "owned" or template == "Stored":
                ext["state_slot"] = "EvalStateSlotName"
            evaluations.append(
                case(
                    wire(
                        resource + "Contribution",
                        resource,
                        "state_init_body",
                        ident,
                        ext,
                        build="DefaultFactoryEval",
                        index=("EvalOrder",),
                        order="EvalStatementOrder",
                    ),
                    **tests,
                )
            )
    result = {
        "default_factory_evals": Route(
            "DefaultFactoryEvaluationSteps", "EvalOwner", tuple(evaluations)
        )
    }
    for static in (False, True):
        consumer = "ConsumerFieldOrder" if static else "ConsumerEvalOrder"
        parent = "StaticFieldProperty" if static else "DefaultFactoryEval"
        prefix = "StaticDefaultFactory" if static else "DefaultFactory"
        hole = "static_default_factory_args" if static else "default_factory_args"
        cases = []

        def arg(variant: str, **tests: str) -> None:
            resource = prefix + variant + "Arg"
            ids = {} if variant == "Empty" else {"param_name": "ParamName"}
            if variant == "Local":
                ids["provider_name"] = "ProviderName"
            ext = {"provider_name": "ProviderName"} if variant == "Stored" else {}
            if static:
                tests = {"ConsumerFieldKind": "static", **tests}
            cases.append(
                case(
                    wire(
                        resource + "Contribution",
                        resource,
                        hole,
                        ids,
                        ext,
                        build=prefix + "Arg",
                        index=(consumer, "ParamOrder"),
                        order="ParamOrder",
                        parent=parent,
                        via=consumer,
                    ),
                    **tests,
                )
            )

        arg("Empty", ParamName="")
        arg("Cls", ProviderFieldKind="cls")
        arg("Self", ProviderFieldKind="self")
        if static:
            for provider in (
                "field",
                "const",
                "static",
                "classvar",
                "managed",
                "binding",
                "owned",
                "transient",
            ):
                arg("Stored", ProviderFieldKind=provider)
        else:
            arg("Local", ProviderFieldKind="initvar")
            arg("Stored")
        result[hole] = Route(
            "DefaultFactoryDependencies", "DependencyOwner", tuple(cases)
        )
    return result
