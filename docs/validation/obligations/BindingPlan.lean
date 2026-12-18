import Std
set_option autoImplicit false
namespace Wiring

structure Wire where
  contribution : String
  template : String
  hole : String
  identifiers : List (String × String)
  externals : List (String × String)
  build : String
  index : List String
  order : String
  path : List (String × List String)

structure Facts where
  text : String → String
  flag : String → Bool

structure Route where
  collection : String
  owner : Option String
  choose : Facts → Option Wire

def dispatch (r : Route) (classId : String) (f : Facts) : Option Wire :=
  match r.owner with
  | none => r.choose f
  | some prop => if f.text prop = classId then r.choose f else none

theorem foreignOwner (r : Route) (classId prop : String) (f : Facts)
    (owned : r.owner = some prop) (other : f.text prop ≠ classId) :
    dispatch r classId f = none := by simp [dispatch, owned, other]

-- A resolver can interpret the same source roles at any field, index or slot.
def assemble {α : Type} (routes : List Route) (classId : String)
    (rows : String → List Facts) (resolve : Facts → Wire → α) : List α :=
  routes.flatMap fun r => (rows r.collection).filterMap fun f =>
    (dispatch r classId f).map (resolve f)

def compiled_classes : Route :=
  ⟨"Classes", none, fun _ =>
    some ⟨"CoreClassDefinition", "CoreClassProduction", "function_body", [], [], "ClassDef", ["ClassOrder"], "ClassOrder", [("Root", [])]⟩⟩

def compiled_classvars : Route :=
  ⟨"ClassVarFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "classvar") then none else
    if f.flag "HasDefault" = true then some ⟨"ClassVarDefault", "ClassVarDefaultAssignment", "facade_base_body", [("classvar_name", "FieldName"), ("classvar_value_name", "DefaultValueParamName")], [], "ClassVarDefault", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    none⟩

def compiled_initvar_local_defaults : Route :=
  ⟨"InitVarFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "initvar") then none else
    if f.flag "Init" = false ∧ f.flag "HasDefault" = true ∧ f.flag "HasDefaultFactory" = false then some ⟨"InitVarLocalDefault", "InitVarLocalDefaultAssignment", "state_init_body", [("default_value_name", "DefaultValueParamName"), ("init_value_name", "FieldName")], [], "InitVarLocalDefault", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    none⟩

def compiled_plain_init_assignments : Route :=
  ⟨"PlainFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "field") then none else
    if f.flag "Init" = false ∧ f.flag "HasDefault" = true ∧ f.flag "HasDefaultFactory" = false then some ⟨"PlainDefaultAssignment", "PlainStateAssignment", "state_init_body", [("init_value_name", "DefaultValueParamName")], [("state_slot", "ValueSlotName")], "PlainDefaultAssignment", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    if f.flag "Init" = true ∧ f.flag "HasDefaultFactory" = false then some ⟨"PlainInitAssignment", "PlainStateAssignment", "state_init_body", [("init_value_name", "FieldName")], [("state_slot", "ValueSlotName")], "PlainInitAssignment", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    none⟩

def compiled_local_store_init_assignments : Route :=
  ⟨"LocalStoreFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "local_store") then none else
    if f.flag "HasDefault" = false ∧ f.flag "HasDefaultFactory" = false then some ⟨"LocalStoreNoneInitAssignment", "LocalStoreNoneAssignment", "state_init_body", [], [("state_slot", "ValueSlotName")], "LocalStoreInitAssignment", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    if f.flag "HasDefault" = true then some ⟨"LocalStoreDefaultInitAssignment", "LocalStoreDefaultAssignment", "state_init_body", [("default_value_name", "DefaultValueParamName")], [("state_slot", "ValueSlotName")], "LocalStoreInitAssignment", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    none⟩

def compiled_default_factory_evals : Route :=
  ⟨"DefaultFactoryEvaluationSteps", some "EvalOwner", fun f =>
    if f.text "EvalFieldKind" = "owned" ∧ f.text "EvalBindingShape" = "scalar" ∧ f.flag "EvalInit" = true then some ⟨"OwnedScalarDefaultFactoryEvalInitContribution", "OwnedScalarDefaultFactoryEvalInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("field_name_value", "EvalFieldName"), ("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "owned" ∧ f.text "EvalBindingShape" = "scalar" ∧ f.flag "EvalInit" = false then some ⟨"OwnedScalarDefaultFactoryEvalNoInitContribution", "OwnedScalarDefaultFactoryEvalNoInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("field_name_value", "EvalFieldName"), ("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "owned" ∧ f.text "EvalBindingShape" = "map" ∧ f.flag "EvalInit" = true then some ⟨"OwnedMapDefaultFactoryEvalInitContribution", "OwnedMapDefaultFactoryEvalInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("field_name_value", "EvalFieldName"), ("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "owned" ∧ f.text "EvalBindingShape" = "map" ∧ f.flag "EvalInit" = false then some ⟨"OwnedMapDefaultFactoryEvalNoInitContribution", "OwnedMapDefaultFactoryEvalNoInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("field_name_value", "EvalFieldName"), ("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "field" ∧ f.flag "EvalInit" = true then some ⟨"StoredDefaultFactoryEvalInitContribution", "StoredDefaultFactoryEvalInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "field" ∧ f.flag "EvalInit" = false then some ⟨"StoredDefaultFactoryEvalNoInitContribution", "StoredDefaultFactoryEvalNoInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "managed" ∧ f.flag "EvalInit" = true then some ⟨"StoredDefaultFactoryEvalInitContribution", "StoredDefaultFactoryEvalInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "managed" ∧ f.flag "EvalInit" = false then some ⟨"StoredDefaultFactoryEvalNoInitContribution", "StoredDefaultFactoryEvalNoInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "initvar" ∧ f.flag "EvalInit" = true then some ⟨"InitVarDefaultFactoryEvalInitContribution", "InitVarDefaultFactoryEvalInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "initvar" ∧ f.flag "EvalInit" = false then some ⟨"InitVarDefaultFactoryEvalNoInitContribution", "InitVarDefaultFactoryEvalNoInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "transient" ∧ f.flag "EvalInit" = true then some ⟨"StoredDefaultFactoryEvalInitContribution", "StoredDefaultFactoryEvalInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "transient" ∧ f.flag "EvalInit" = false then some ⟨"StoredDefaultFactoryEvalNoInitContribution", "StoredDefaultFactoryEvalNoInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "binding" ∧ f.flag "EvalInit" = true then some ⟨"BindingDefaultFactoryEvalInitContribution", "BindingDefaultFactoryEvalInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("property_name", "EvalFieldName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "binding" ∧ f.flag "EvalInit" = false then some ⟨"BindingDefaultFactoryEvalNoInitContribution", "BindingDefaultFactoryEvalNoInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("property_name", "EvalFieldName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "const" ∧ f.flag "EvalInit" = true then some ⟨"StoredDefaultFactoryEvalInitContribution", "StoredDefaultFactoryEvalInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "const" ∧ f.flag "EvalInit" = false then some ⟨"StoredDefaultFactoryEvalNoInitContribution", "StoredDefaultFactoryEvalNoInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "local_store" then some ⟨"StoredDefaultFactoryEvalNoInitContribution", "StoredDefaultFactoryEvalNoInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "static" then some ⟨"StaticDefaultFactoryEvalPlaceholderContribution", "StaticDefaultFactoryEvalPlaceholder", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName")], [], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    none⟩

def compiled_default_factory_args : Route :=
  ⟨"DefaultFactoryDependencies", some "DependencyOwner", fun f =>
    if f.text "ParamName" = "" then some ⟨"DefaultFactoryEmptyArgContribution", "DefaultFactoryEmptyArg", "default_factory_args", [], [], "DefaultFactoryArg", ["ConsumerEvalOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("DefaultFactoryEval", ["ConsumerEvalOrder"])]⟩ else
    if f.text "ProviderFieldKind" = "cls" then some ⟨"DefaultFactoryClsArgContribution", "DefaultFactoryClsArg", "default_factory_args", [("param_name", "ParamName")], [], "DefaultFactoryArg", ["ConsumerEvalOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("DefaultFactoryEval", ["ConsumerEvalOrder"])]⟩ else
    if f.text "ProviderFieldKind" = "self" then some ⟨"DefaultFactorySelfArgContribution", "DefaultFactorySelfArg", "default_factory_args", [("param_name", "ParamName")], [], "DefaultFactoryArg", ["ConsumerEvalOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("DefaultFactoryEval", ["ConsumerEvalOrder"])]⟩ else
    if f.text "ProviderFieldKind" = "initvar" then some ⟨"DefaultFactoryLocalArgContribution", "DefaultFactoryLocalArg", "default_factory_args", [("param_name", "ParamName"), ("provider_name", "ProviderName")], [], "DefaultFactoryArg", ["ConsumerEvalOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("DefaultFactoryEval", ["ConsumerEvalOrder"])]⟩ else
    some ⟨"DefaultFactoryStoredArgContribution", "DefaultFactoryStoredArg", "default_factory_args", [("param_name", "ParamName")], [("provider_name", "ProviderName")], "DefaultFactoryArg", ["ConsumerEvalOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("DefaultFactoryEval", ["ConsumerEvalOrder"])]⟩⟩

def compiled_plain_properties : Route :=
  ⟨"PlainFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "field") then none else
    some ⟨"PlainFieldProperty", "PlainProperty", "facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("state_slot", "ValueSlotName")], "PlainFieldProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

def compiled_const_properties : Route :=
  ⟨"ConstFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "const") then none else
    some ⟨"ConstFieldProperty", "ConstReadOnlyProperty", "facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("field_name", "FieldName"), ("state_slot", "ValueSlotName")], "ConstFieldProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

def compiled_static_properties : Route :=
  ⟨"StaticFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "static") then none else
    if f.flag "HasDefault" = false ∧ f.flag "HasDefaultFactory" = false then some ⟨"StaticUnsetFieldProperty", "StaticUnsetProperty", "facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("field_name", "FieldName"), ("state_slot", "ValueSlotName")], "StaticFieldProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    if f.flag "HasDefault" = true ∧ f.flag "HasDefaultFactory" = false then some ⟨"StaticDefaultFieldProperty", "StaticDefaultProperty", "facade_properties", [("default_value_name", "DefaultValueParamName"), ("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("field_name", "FieldName"), ("state_slot", "ValueSlotName")], "StaticFieldProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    if f.flag "HasDefaultFactory" = true then some ⟨"StaticDefaultFactoryFieldProperty", "StaticDefaultFactoryProperty", "facade_properties", [("default_factory_name", "DefaultFactoryParamName"), ("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("field_name", "FieldName"), ("state_slot", "ValueSlotName")], "StaticFieldProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    none⟩

def compiled_lazy_setters : Route :=
  ⟨"StaticFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "static") then none else
    if f.flag "Mutable" = true then some ⟨"MutableLazySetter", "MutableLazyAssignment", "lazy_setter_body", [], [("state_slot", "ValueSlotName")], "MutableLazySetter", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("StaticFieldProperty", ["FieldOrder"])]⟩ else
    none⟩

def compiled_static_default_factory_args : Route :=
  ⟨"DefaultFactoryDependencies", some "DependencyOwner", fun f =>
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ParamName" = "" then some ⟨"StaticDefaultFactoryEmptyArgContribution", "StaticDefaultFactoryEmptyArg", "static_default_factory_args", [], [], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "cls" then some ⟨"StaticDefaultFactoryClsArgContribution", "StaticDefaultFactoryClsArg", "static_default_factory_args", [("param_name", "ParamName")], [], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "self" then some ⟨"StaticDefaultFactorySelfArgContribution", "StaticDefaultFactorySelfArg", "static_default_factory_args", [("param_name", "ParamName")], [], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "field" then some ⟨"StaticDefaultFactoryStoredArgContribution", "StaticDefaultFactoryStoredArg", "static_default_factory_args", [("param_name", "ParamName")], [("provider_name", "ProviderName")], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "const" then some ⟨"StaticDefaultFactoryStoredArgContribution", "StaticDefaultFactoryStoredArg", "static_default_factory_args", [("param_name", "ParamName")], [("provider_name", "ProviderName")], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "static" then some ⟨"StaticDefaultFactoryStoredArgContribution", "StaticDefaultFactoryStoredArg", "static_default_factory_args", [("param_name", "ParamName")], [("provider_name", "ProviderName")], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "classvar" then some ⟨"StaticDefaultFactoryStoredArgContribution", "StaticDefaultFactoryStoredArg", "static_default_factory_args", [("param_name", "ParamName")], [("provider_name", "ProviderName")], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "managed" then some ⟨"StaticDefaultFactoryStoredArgContribution", "StaticDefaultFactoryStoredArg", "static_default_factory_args", [("param_name", "ParamName")], [("provider_name", "ProviderName")], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "binding" then some ⟨"StaticDefaultFactoryStoredArgContribution", "StaticDefaultFactoryStoredArg", "static_default_factory_args", [("param_name", "ParamName")], [("provider_name", "ProviderName")], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "owned" then some ⟨"StaticDefaultFactoryStoredArgContribution", "StaticDefaultFactoryStoredArg", "static_default_factory_args", [("param_name", "ParamName")], [("provider_name", "ProviderName")], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "transient" then some ⟨"StaticDefaultFactoryStoredArgContribution", "StaticDefaultFactoryStoredArg", "static_default_factory_args", [("param_name", "ParamName")], [("provider_name", "ProviderName")], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    none⟩

def compiled_local_store_properties : Route :=
  ⟨"LocalStoreFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "local_store") then none else
    some ⟨"LocalStoreProperty", "PlainProperty", "facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("state_slot", "ValueSlotName")], "LocalStoreProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

def compiled_binding_properties : Route :=
  ⟨"BindingFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "binding") then none else
    if f.text "BindingShape" = "map" then some ⟨"BindingMapFieldProperty", "BindingMapProperty", "facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("field_name", "FieldName"), ("state_slot", "ValueSlotName")], "BindingFieldProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    some ⟨"BindingFieldProperty", "BindingProperty", "facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("field_name", "FieldName"), ("state_slot", "ValueSlotName")], "BindingFieldProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

def compiled_owned_default_properties : Route :=
  ⟨"IndexedOwnedFields", some "FieldOwner", fun f =>
    if f.text "BindingShape" = "map" then some ⟨"OwnedMapDefaultFacadeProperty", "OwnedMapDefaultProperty", "default_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("field_name", "FieldName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "OwnedDefaultFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    some ⟨"OwnedDefaultFacadeProperty", "OwnedDefaultProperty", "default_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("field_name", "FieldName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "OwnedDefaultFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

def compiled_owned_default_compare_guards : Route :=
  ⟨"IndexedOwnedFields", some "FieldOwner", fun f =>
    if f.text "Compare" = "identity" then some ⟨"OwnedDefaultIdentityCompareGuard", "IdentityCompareGuard", "compare_guard", [], [], "OwnedDefaultIdentityCompareGuard", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("OwnedDefaultFacadeProperty", ["FieldOrder"])]⟩ else
    none⟩

def compiled_managed_default_properties : Route :=
  ⟨"IndexedTransactionalFields", some "FieldOwner", fun _ =>
    some ⟨"ManagedDefaultFacadeProperty", "ManagedDefaultProperty", "default_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "ManagedDefaultFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

def compiled_managed_default_compare_guards : Route :=
  ⟨"IndexedTransactionalFields", some "FieldOwner", fun f =>
    if f.text "Compare" = "identity" then some ⟨"ManagedDefaultIdentityCompareGuard", "IdentityCompareGuard", "compare_guard", [], [], "ManagedDefaultIdentityCompareGuard", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("ManagedDefaultFacadeProperty", ["FieldOrder"])]⟩ else
    none⟩

def compiled_transient_default_properties : Route :=
  ⟨"IndexedTransientFields", some "FieldOwner", fun f =>
    if f.flag "HasWorkingDefaultFactory" = true then some ⟨"TransientDefaultWorkingDefaultFactoryProperty", "TransientWorkingDefaultFactoryProperty", "default_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName"), ("working_default_factory_name", "WorkingDefaultFactoryParamName")], [("current_slot", "CurrentSlotName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "TransientDefaultFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    some ⟨"TransientDefaultFacadeProperty", "TransientFacadeProperty", "default_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "TransientDefaultFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

def compiled_managed_current_properties : Route :=
  ⟨"IndexedTransactionalFields", some "FieldOwner", fun _ =>
    some ⟨"ManagedCurrentFacadeProperty", "ManagedCurrentProperty", "current_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("field_name", "FieldName")], "ManagedCurrentFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

def compiled_transient_current_properties : Route :=
  ⟨"TransientFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "transient") then none else
    some ⟨"TransientCurrentPropertyContribution", "TransientCurrentProperty", "current_facade_properties", [("property_getter_name", "FieldName")], [("current_slot", "CurrentSlotName")], "TransientCurrentProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

def compiled_owned_current_properties : Route :=
  ⟨"IndexedOwnedFields", some "FieldOwner", fun _ =>
    some ⟨"OwnedCurrentFacadeProperty", "OwnedCurrentProperty", "current_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("field_name", "FieldName")], "OwnedCurrentFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

def compiled_managed_working_properties : Route :=
  ⟨"IndexedTransactionalFields", some "FieldOwner", fun f =>
    if f.flag "HasThaw" = true ∧ f.flag "HasOptionalNone" = true then some ⟨"ManagedOptionalThawWorkingFacadeProperty", "ManagedOptionalThawWorkingProperty", "working_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName"), ("thaw_func_name", "ThawParamName")], [("current_slot", "CurrentSlotName"), ("working_slot", "WorkingSlotName"), ("working_tx_index", "TxIndex")], "ManagedWorkingFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    if f.flag "HasThaw" = true then some ⟨"ManagedThawWorkingFacadeProperty", "ManagedThawWorkingProperty", "working_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName"), ("thaw_func_name", "ThawParamName")], [("current_slot", "CurrentSlotName"), ("working_slot", "WorkingSlotName"), ("working_tx_index", "TxIndex")], "ManagedWorkingFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    some ⟨"ManagedWorkingFacadeProperty", "ManagedWorkingProperty", "working_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "ManagedWorkingFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

def compiled_managed_working_compare_guards : Route :=
  ⟨"IndexedTransactionalFields", some "FieldOwner", fun f =>
    if f.text "Compare" = "identity" then some ⟨"ManagedWorkingIdentityCompareGuard", "IdentityCompareGuard", "compare_guard", [], [], "ManagedWorkingIdentityCompareGuard", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("ManagedWorkingFacadeProperty", ["FieldOrder"])]⟩ else
    none⟩

def compiled_owned_working_properties : Route :=
  ⟨"IndexedOwnedFields", some "FieldOwner", fun f =>
    if f.text "BindingShape" = "map" then some ⟨"OwnedMapWorkingFacadeProperty", "OwnedMapWorkingProperty", "working_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("field_name", "FieldName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "OwnedWorkingFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    some ⟨"OwnedWorkingFacadeProperty", "OwnedWorkingProperty", "working_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("field_name", "FieldName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "OwnedWorkingFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

def compiled_owned_working_compare_guards : Route :=
  ⟨"IndexedOwnedFields", some "FieldOwner", fun f =>
    if f.text "Compare" = "identity" then some ⟨"OwnedWorkingIdentityCompareGuard", "IdentityCompareGuard", "compare_guard", [], [], "OwnedWorkingIdentityCompareGuard", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("OwnedWorkingFacadeProperty", ["FieldOrder"])]⟩ else
    none⟩

def compiled_transient_working_properties : Route :=
  ⟨"IndexedTransientFields", some "FieldOwner", fun f =>
    if f.flag "HasWorkingDefaultFactory" = true then some ⟨"TransientWorkingWorkingDefaultFactoryProperty", "TransientWorkingDefaultFactoryProperty", "working_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName"), ("working_default_factory_name", "WorkingDefaultFactoryParamName")], [("current_slot", "CurrentSlotName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "TransientWorkingFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    some ⟨"TransientWorkingFacadeProperty", "TransientFacadeProperty", "working_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "TransientWorkingFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

def compiled_apply_prepared_commit_helpers : Route :=
  ⟨"TxKeys", some "TxOwner", fun _ =>
    some ⟨"ApplyPreparedCommitFields", "ApplyPreparedCommitFieldsFunction", "commit_transaction_helpers", [("apply_prepared_commit_fields_function_name", "ApplyPreparedCommitFieldsFunctionName")], [], "ApplyPreparedCommitFields", ["TxIndex"], "TxIndex", [("ClassDef", [])]⟩⟩

def compiled_prepare_commit_helpers : Route :=
  ⟨"TxKeys", some "TxOwner", fun _ =>
    some ⟨"PrepareCommitFields", "PrepareCommitFieldsFunction", "commit_transaction_helpers", [("prepare_commit_fields_function_name", "PrepareCommitFieldsFunctionName")], [], "PrepareCommitFields", ["TxIndex"], "TxIndex", [("ClassDef", [])]⟩⟩

def compiled_rollback_helpers : Route :=
  ⟨"TxKeys", some "TxOwner", fun _ =>
    some ⟨"RollbackFields", "RollbackFieldsFunction", "rollback_transaction_helpers", [("rollback_fields_function_name", "RollbackFieldsFunctionName")], [], "RollbackFields", ["TxIndex"], "TxIndex", [("ClassDef", [])]⟩⟩

def compiled_prepare_commit_dispatch : Route :=
  ⟨"TxKeys", some "TxOwner", fun _ =>
    some ⟨"PrepareCommitDispatch", "PrepareCommitDispatchBranch", "prepare_commit_transaction_dispatch_body", [], [("prepare_commit_fields_function_name", "PrepareCommitFieldsFunctionName"), ("tx_index_value", "TxIndex")], "PrepareCommitDispatch", ["TxIndex"], "TxIndex", [("ClassDef", [])]⟩⟩

def compiled_apply_prepared_commit_dispatch : Route :=
  ⟨"TxKeys", some "TxOwner", fun _ =>
    some ⟨"ApplyPreparedCommitDispatch", "ApplyPreparedCommitDispatchBranch", "commit_transaction_dispatch_body", [], [("apply_prepared_commit_fields_function_name", "ApplyPreparedCommitFieldsFunctionName"), ("tx_index_value", "TxIndex")], "ApplyPreparedCommitDispatch", ["TxIndex"], "TxIndex", [("ClassDef", [])]⟩⟩

def compiled_rollback_dispatch : Route :=
  ⟨"TxKeys", some "TxOwner", fun _ =>
    some ⟨"RollbackDispatch", "RollbackDispatchBranch", "rollback_transaction_dispatch_body", [], [("rollback_fields_function_name", "RollbackFieldsFunctionName"), ("tx_index_value", "TxIndex")], "RollbackDispatch", ["TxIndex"], "TxIndex", [("ClassDef", [])]⟩⟩

def compiled_managed_prepare_commit : Route :=
  ⟨"IndexedTransactionalFields", some "FieldOwner", fun f =>
    if f.flag "HasFreeze" = true ∧ f.flag "HasOptionalNone" = true then some ⟨"ManagedOptionalFreezePrepareCommit", "ManagedOptionalFreezePrepareBranch", "prepare_commit_fields_body", [("freeze_func_name", "FreezeParamName")], [("staged_slot", "StagedSlotName"), ("working_slot", "WorkingSlotName")], "ManagedPrepareCommit", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("PrepareCommitFields", ["TxIndex"])]⟩ else
    if f.flag "HasFreeze" = true then some ⟨"ManagedFreezePrepareCommit", "ManagedFreezePrepareBranch", "prepare_commit_fields_body", [("freeze_func_name", "FreezeParamName")], [("staged_slot", "StagedSlotName"), ("working_slot", "WorkingSlotName")], "ManagedPrepareCommit", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("PrepareCommitFields", ["TxIndex"])]⟩ else
    some ⟨"ManagedPlainPrepareCommit", "ManagedPlainPrepareBranch", "prepare_commit_fields_body", [], [("staged_slot", "StagedSlotName"), ("working_slot", "WorkingSlotName")], "ManagedPrepareCommit", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("PrepareCommitFields", ["TxIndex"])]⟩⟩

def compiled_managed_apply_prepared_commit : Route :=
  ⟨"IndexedTransactionalFields", some "FieldOwner", fun _ =>
    some ⟨"ManagedApplyPreparedCommit", "ManagedApplyPreparedCommitBranch", "apply_prepared_commit_fields_body", [], [("current_slot", "CurrentSlotName"), ("staged_slot", "StagedSlotName"), ("working_slot", "WorkingSlotName")], "ManagedApplyPreparedCommit", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("ApplyPreparedCommitFields", ["TxIndex"])]⟩⟩

def compiled_owned_apply_prepared_commit : Route :=
  ⟨"IndexedOwnedFields", some "FieldOwner", fun _ =>
    some ⟨"OwnedApplyPreparedCommit", "OwnedApplyPreparedCommitBranch", "apply_prepared_commit_fields_body", [], [("current_slot", "CurrentSlotName"), ("staged_slot", "StagedSlotName"), ("working_slot", "WorkingSlotName")], "OwnedApplyPreparedCommit", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("ApplyPreparedCommitFields", ["TxIndex"])]⟩⟩

def compiled_transient_apply_prepared_commit : Route :=
  ⟨"IndexedTransientFields", some "FieldOwner", fun _ =>
    some ⟨"TransientApplyPreparedCommit", "TransientClearWorkingBranch", "apply_prepared_commit_fields_body", [], [("working_slot", "WorkingSlotName")], "TransientApplyPreparedCommit", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("ApplyPreparedCommitFields", ["TxIndex"])]⟩⟩

def compiled_managed_rollback : Route :=
  ⟨"IndexedTransactionalFields", some "FieldOwner", fun _ =>
    some ⟨"ManagedRollback", "ManagedRollbackBranch", "rollback_fields_body", [], [("staged_slot", "StagedSlotName"), ("working_slot", "WorkingSlotName")], "ManagedRollback", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("RollbackFields", ["TxIndex"])]⟩⟩

def compiled_owned_rollback : Route :=
  ⟨"IndexedOwnedFields", some "FieldOwner", fun _ =>
    some ⟨"OwnedRollback", "OwnedRollbackBranch", "rollback_fields_body", [], [("staged_slot", "StagedSlotName"), ("working_slot", "WorkingSlotName")], "OwnedRollback", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("RollbackFields", ["TxIndex"])]⟩⟩

def compiled_transient_rollback : Route :=
  ⟨"IndexedTransientFields", some "FieldOwner", fun _ =>
    some ⟨"TransientRollback", "TransientClearWorkingBranch", "rollback_fields_body", [], [("working_slot", "WorkingSlotName")], "TransientRollback", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("RollbackFields", ["TxIndex"])]⟩⟩

def compiled_owned_prepare_commit : Route :=
  ⟨"IndexedOwnedFields", some "FieldOwner", fun f =>
    if f.text "BindingShape" = "map" then some ⟨"OwnedMapPrepareCommit", "OwnedMapPrepareCommitBranch", "prepare_commit_fields_body", [], [("staged_slot", "StagedSlotName"), ("working_slot", "WorkingSlotName")], "OwnedPrepareCommit", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("PrepareCommitFields", ["TxIndex"])]⟩ else
    some ⟨"OwnedPrepareCommit", "OwnedPrepareCommitBranch", "prepare_commit_fields_body", [], [("staged_slot", "StagedSlotName"), ("working_slot", "WorkingSlotName")], "OwnedPrepareCommit", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("PrepareCommitFields", ["TxIndex"])]⟩⟩

def required_classes : Route :=
  ⟨"Classes", none, fun _ =>
    some ⟨"CoreClassDefinition", "CoreClassProduction", "function_body", [], [], "ClassDef", ["ClassOrder"], "ClassOrder", [("Root", [])]⟩⟩

theorem check_classes : compiled_classes = required_classes := by rfl

def required_classvars : Route :=
  ⟨"ClassVarFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "classvar") then none else
    if f.flag "HasDefault" = true then some ⟨"ClassVarDefault", "ClassVarDefaultAssignment", "facade_base_body", [("classvar_name", "FieldName"), ("classvar_value_name", "DefaultValueParamName")], [], "ClassVarDefault", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    none⟩

theorem check_classvars : compiled_classvars = required_classvars := by rfl

def required_initvar_local_defaults : Route :=
  ⟨"InitVarFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "initvar") then none else
    if f.flag "Init" = false ∧ f.flag "HasDefault" = true ∧ f.flag "HasDefaultFactory" = false then some ⟨"InitVarLocalDefault", "InitVarLocalDefaultAssignment", "state_init_body", [("default_value_name", "DefaultValueParamName"), ("init_value_name", "FieldName")], [], "InitVarLocalDefault", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    none⟩

theorem check_initvar_local_defaults : compiled_initvar_local_defaults = required_initvar_local_defaults := by rfl

def required_plain_init_assignments : Route :=
  ⟨"PlainFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "field") then none else
    if f.flag "Init" = false ∧ f.flag "HasDefault" = true ∧ f.flag "HasDefaultFactory" = false then some ⟨"PlainDefaultAssignment", "PlainStateAssignment", "state_init_body", [("init_value_name", "DefaultValueParamName")], [("state_slot", "ValueSlotName")], "PlainDefaultAssignment", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    if f.flag "Init" = true ∧ f.flag "HasDefaultFactory" = false then some ⟨"PlainInitAssignment", "PlainStateAssignment", "state_init_body", [("init_value_name", "FieldName")], [("state_slot", "ValueSlotName")], "PlainInitAssignment", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    none⟩

theorem check_plain_init_assignments : compiled_plain_init_assignments = required_plain_init_assignments := by rfl

def required_local_store_init_assignments : Route :=
  ⟨"LocalStoreFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "local_store") then none else
    if f.flag "HasDefault" = false ∧ f.flag "HasDefaultFactory" = false then some ⟨"LocalStoreNoneInitAssignment", "LocalStoreNoneAssignment", "state_init_body", [], [("state_slot", "ValueSlotName")], "LocalStoreInitAssignment", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    if f.flag "HasDefault" = true then some ⟨"LocalStoreDefaultInitAssignment", "LocalStoreDefaultAssignment", "state_init_body", [("default_value_name", "DefaultValueParamName")], [("state_slot", "ValueSlotName")], "LocalStoreInitAssignment", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    none⟩

theorem check_local_store_init_assignments : compiled_local_store_init_assignments = required_local_store_init_assignments := by rfl

def required_default_factory_evals : Route :=
  ⟨"DefaultFactoryEvaluationSteps", some "EvalOwner", fun f =>
    if f.text "EvalFieldKind" = "owned" ∧ f.text "EvalBindingShape" = "scalar" ∧ f.flag "EvalInit" = true then some ⟨"OwnedScalarDefaultFactoryEvalInitContribution", "OwnedScalarDefaultFactoryEvalInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("field_name_value", "EvalFieldName"), ("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "owned" ∧ f.text "EvalBindingShape" = "scalar" ∧ f.flag "EvalInit" = false then some ⟨"OwnedScalarDefaultFactoryEvalNoInitContribution", "OwnedScalarDefaultFactoryEvalNoInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("field_name_value", "EvalFieldName"), ("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "owned" ∧ f.text "EvalBindingShape" = "map" ∧ f.flag "EvalInit" = true then some ⟨"OwnedMapDefaultFactoryEvalInitContribution", "OwnedMapDefaultFactoryEvalInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("field_name_value", "EvalFieldName"), ("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "owned" ∧ f.text "EvalBindingShape" = "map" ∧ f.flag "EvalInit" = false then some ⟨"OwnedMapDefaultFactoryEvalNoInitContribution", "OwnedMapDefaultFactoryEvalNoInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("field_name_value", "EvalFieldName"), ("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "field" ∧ f.flag "EvalInit" = true then some ⟨"StoredDefaultFactoryEvalInitContribution", "StoredDefaultFactoryEvalInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "field" ∧ f.flag "EvalInit" = false then some ⟨"StoredDefaultFactoryEvalNoInitContribution", "StoredDefaultFactoryEvalNoInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "managed" ∧ f.flag "EvalInit" = true then some ⟨"StoredDefaultFactoryEvalInitContribution", "StoredDefaultFactoryEvalInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "managed" ∧ f.flag "EvalInit" = false then some ⟨"StoredDefaultFactoryEvalNoInitContribution", "StoredDefaultFactoryEvalNoInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "initvar" ∧ f.flag "EvalInit" = true then some ⟨"InitVarDefaultFactoryEvalInitContribution", "InitVarDefaultFactoryEvalInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "initvar" ∧ f.flag "EvalInit" = false then some ⟨"InitVarDefaultFactoryEvalNoInitContribution", "InitVarDefaultFactoryEvalNoInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "transient" ∧ f.flag "EvalInit" = true then some ⟨"StoredDefaultFactoryEvalInitContribution", "StoredDefaultFactoryEvalInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "transient" ∧ f.flag "EvalInit" = false then some ⟨"StoredDefaultFactoryEvalNoInitContribution", "StoredDefaultFactoryEvalNoInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "binding" ∧ f.flag "EvalInit" = true then some ⟨"BindingDefaultFactoryEvalInitContribution", "BindingDefaultFactoryEvalInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("property_name", "EvalFieldName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "binding" ∧ f.flag "EvalInit" = false then some ⟨"BindingDefaultFactoryEvalNoInitContribution", "BindingDefaultFactoryEvalNoInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("property_name", "EvalFieldName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "const" ∧ f.flag "EvalInit" = true then some ⟨"StoredDefaultFactoryEvalInitContribution", "StoredDefaultFactoryEvalInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "const" ∧ f.flag "EvalInit" = false then some ⟨"StoredDefaultFactoryEvalNoInitContribution", "StoredDefaultFactoryEvalNoInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "local_store" then some ⟨"StoredDefaultFactoryEvalNoInitContribution", "StoredDefaultFactoryEvalNoInit", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName"), ("field_name", "EvalFieldName")], [("state_slot", "EvalStateSlotName")], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    if f.text "EvalFieldKind" = "static" then some ⟨"StaticDefaultFactoryEvalPlaceholderContribution", "StaticDefaultFactoryEvalPlaceholder", "state_init_body", [("default_factory_name", "EvalDefaultFactoryParamName")], [], "DefaultFactoryEval", ["EvalOrder"], "EvalStatementOrder", [("ClassDef", [])]⟩ else
    none⟩

theorem check_default_factory_evals : compiled_default_factory_evals = required_default_factory_evals := by rfl

def required_default_factory_args : Route :=
  ⟨"DefaultFactoryDependencies", some "DependencyOwner", fun f =>
    if f.text "ParamName" = "" then some ⟨"DefaultFactoryEmptyArgContribution", "DefaultFactoryEmptyArg", "default_factory_args", [], [], "DefaultFactoryArg", ["ConsumerEvalOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("DefaultFactoryEval", ["ConsumerEvalOrder"])]⟩ else
    if f.text "ProviderFieldKind" = "cls" then some ⟨"DefaultFactoryClsArgContribution", "DefaultFactoryClsArg", "default_factory_args", [("param_name", "ParamName")], [], "DefaultFactoryArg", ["ConsumerEvalOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("DefaultFactoryEval", ["ConsumerEvalOrder"])]⟩ else
    if f.text "ProviderFieldKind" = "self" then some ⟨"DefaultFactorySelfArgContribution", "DefaultFactorySelfArg", "default_factory_args", [("param_name", "ParamName")], [], "DefaultFactoryArg", ["ConsumerEvalOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("DefaultFactoryEval", ["ConsumerEvalOrder"])]⟩ else
    if f.text "ProviderFieldKind" = "initvar" then some ⟨"DefaultFactoryLocalArgContribution", "DefaultFactoryLocalArg", "default_factory_args", [("param_name", "ParamName"), ("provider_name", "ProviderName")], [], "DefaultFactoryArg", ["ConsumerEvalOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("DefaultFactoryEval", ["ConsumerEvalOrder"])]⟩ else
    some ⟨"DefaultFactoryStoredArgContribution", "DefaultFactoryStoredArg", "default_factory_args", [("param_name", "ParamName")], [("provider_name", "ProviderName")], "DefaultFactoryArg", ["ConsumerEvalOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("DefaultFactoryEval", ["ConsumerEvalOrder"])]⟩⟩

theorem check_default_factory_args : compiled_default_factory_args = required_default_factory_args := by rfl

def required_plain_properties : Route :=
  ⟨"PlainFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "field") then none else
    some ⟨"PlainFieldProperty", "PlainProperty", "facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("state_slot", "ValueSlotName")], "PlainFieldProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

theorem check_plain_properties : compiled_plain_properties = required_plain_properties := by rfl

def required_const_properties : Route :=
  ⟨"ConstFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "const") then none else
    some ⟨"ConstFieldProperty", "ConstReadOnlyProperty", "facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("field_name", "FieldName"), ("state_slot", "ValueSlotName")], "ConstFieldProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

theorem check_const_properties : compiled_const_properties = required_const_properties := by rfl

def required_static_properties : Route :=
  ⟨"StaticFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "static") then none else
    if f.flag "HasDefault" = false ∧ f.flag "HasDefaultFactory" = false then some ⟨"StaticUnsetFieldProperty", "StaticUnsetProperty", "facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("field_name", "FieldName"), ("state_slot", "ValueSlotName")], "StaticFieldProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    if f.flag "HasDefault" = true ∧ f.flag "HasDefaultFactory" = false then some ⟨"StaticDefaultFieldProperty", "StaticDefaultProperty", "facade_properties", [("default_value_name", "DefaultValueParamName"), ("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("field_name", "FieldName"), ("state_slot", "ValueSlotName")], "StaticFieldProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    if f.flag "HasDefaultFactory" = true then some ⟨"StaticDefaultFactoryFieldProperty", "StaticDefaultFactoryProperty", "facade_properties", [("default_factory_name", "DefaultFactoryParamName"), ("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("field_name", "FieldName"), ("state_slot", "ValueSlotName")], "StaticFieldProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    none⟩

theorem check_static_properties : compiled_static_properties = required_static_properties := by rfl

def required_lazy_setters : Route :=
  ⟨"StaticFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "static") then none else
    if f.flag "Mutable" = true then some ⟨"MutableLazySetter", "MutableLazyAssignment", "lazy_setter_body", [], [("state_slot", "ValueSlotName")], "MutableLazySetter", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("StaticFieldProperty", ["FieldOrder"])]⟩ else
    none⟩

theorem check_lazy_setters : compiled_lazy_setters = required_lazy_setters := by rfl

def required_static_default_factory_args : Route :=
  ⟨"DefaultFactoryDependencies", some "DependencyOwner", fun f =>
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ParamName" = "" then some ⟨"StaticDefaultFactoryEmptyArgContribution", "StaticDefaultFactoryEmptyArg", "static_default_factory_args", [], [], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "cls" then some ⟨"StaticDefaultFactoryClsArgContribution", "StaticDefaultFactoryClsArg", "static_default_factory_args", [("param_name", "ParamName")], [], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "self" then some ⟨"StaticDefaultFactorySelfArgContribution", "StaticDefaultFactorySelfArg", "static_default_factory_args", [("param_name", "ParamName")], [], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "field" then some ⟨"StaticDefaultFactoryStoredArgContribution", "StaticDefaultFactoryStoredArg", "static_default_factory_args", [("param_name", "ParamName")], [("provider_name", "ProviderName")], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "const" then some ⟨"StaticDefaultFactoryStoredArgContribution", "StaticDefaultFactoryStoredArg", "static_default_factory_args", [("param_name", "ParamName")], [("provider_name", "ProviderName")], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "static" then some ⟨"StaticDefaultFactoryStoredArgContribution", "StaticDefaultFactoryStoredArg", "static_default_factory_args", [("param_name", "ParamName")], [("provider_name", "ProviderName")], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "classvar" then some ⟨"StaticDefaultFactoryStoredArgContribution", "StaticDefaultFactoryStoredArg", "static_default_factory_args", [("param_name", "ParamName")], [("provider_name", "ProviderName")], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "managed" then some ⟨"StaticDefaultFactoryStoredArgContribution", "StaticDefaultFactoryStoredArg", "static_default_factory_args", [("param_name", "ParamName")], [("provider_name", "ProviderName")], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "binding" then some ⟨"StaticDefaultFactoryStoredArgContribution", "StaticDefaultFactoryStoredArg", "static_default_factory_args", [("param_name", "ParamName")], [("provider_name", "ProviderName")], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "owned" then some ⟨"StaticDefaultFactoryStoredArgContribution", "StaticDefaultFactoryStoredArg", "static_default_factory_args", [("param_name", "ParamName")], [("provider_name", "ProviderName")], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    if f.text "ConsumerFieldKind" = "static" ∧ f.text "ProviderFieldKind" = "transient" then some ⟨"StaticDefaultFactoryStoredArgContribution", "StaticDefaultFactoryStoredArg", "static_default_factory_args", [("param_name", "ParamName")], [("provider_name", "ProviderName")], "StaticDefaultFactoryArg", ["ConsumerFieldOrder", "ParamOrder"], "ParamOrder", [("ClassDef", []), ("StaticFieldProperty", ["ConsumerFieldOrder"])]⟩ else
    none⟩

theorem check_static_default_factory_args : compiled_static_default_factory_args = required_static_default_factory_args := by rfl

def required_local_store_properties : Route :=
  ⟨"LocalStoreFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "local_store") then none else
    some ⟨"LocalStoreProperty", "PlainProperty", "facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("state_slot", "ValueSlotName")], "LocalStoreProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

theorem check_local_store_properties : compiled_local_store_properties = required_local_store_properties := by rfl

def required_binding_properties : Route :=
  ⟨"BindingFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "binding") then none else
    if f.text "BindingShape" = "map" then some ⟨"BindingMapFieldProperty", "BindingMapProperty", "facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("field_name", "FieldName"), ("state_slot", "ValueSlotName")], "BindingFieldProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    some ⟨"BindingFieldProperty", "BindingProperty", "facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("field_name", "FieldName"), ("state_slot", "ValueSlotName")], "BindingFieldProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

theorem check_binding_properties : compiled_binding_properties = required_binding_properties := by rfl

def required_owned_default_properties : Route :=
  ⟨"IndexedOwnedFields", some "FieldOwner", fun f =>
    if f.text "BindingShape" = "map" then some ⟨"OwnedMapDefaultFacadeProperty", "OwnedMapDefaultProperty", "default_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("field_name", "FieldName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "OwnedDefaultFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    some ⟨"OwnedDefaultFacadeProperty", "OwnedDefaultProperty", "default_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("field_name", "FieldName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "OwnedDefaultFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

theorem check_owned_default_properties : compiled_owned_default_properties = required_owned_default_properties := by rfl

def required_owned_default_compare_guards : Route :=
  ⟨"IndexedOwnedFields", some "FieldOwner", fun f =>
    if f.text "Compare" = "identity" then some ⟨"OwnedDefaultIdentityCompareGuard", "IdentityCompareGuard", "compare_guard", [], [], "OwnedDefaultIdentityCompareGuard", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("OwnedDefaultFacadeProperty", ["FieldOrder"])]⟩ else
    none⟩

theorem check_owned_default_compare_guards : compiled_owned_default_compare_guards = required_owned_default_compare_guards := by rfl

def required_managed_default_properties : Route :=
  ⟨"IndexedTransactionalFields", some "FieldOwner", fun _ =>
    some ⟨"ManagedDefaultFacadeProperty", "ManagedDefaultProperty", "default_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "ManagedDefaultFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

theorem check_managed_default_properties : compiled_managed_default_properties = required_managed_default_properties := by rfl

def required_managed_default_compare_guards : Route :=
  ⟨"IndexedTransactionalFields", some "FieldOwner", fun f =>
    if f.text "Compare" = "identity" then some ⟨"ManagedDefaultIdentityCompareGuard", "IdentityCompareGuard", "compare_guard", [], [], "ManagedDefaultIdentityCompareGuard", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("ManagedDefaultFacadeProperty", ["FieldOrder"])]⟩ else
    none⟩

theorem check_managed_default_compare_guards : compiled_managed_default_compare_guards = required_managed_default_compare_guards := by rfl

def required_transient_default_properties : Route :=
  ⟨"IndexedTransientFields", some "FieldOwner", fun f =>
    if f.flag "HasWorkingDefaultFactory" = true then some ⟨"TransientDefaultWorkingDefaultFactoryProperty", "TransientWorkingDefaultFactoryProperty", "default_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName"), ("working_default_factory_name", "WorkingDefaultFactoryParamName")], [("current_slot", "CurrentSlotName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "TransientDefaultFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    some ⟨"TransientDefaultFacadeProperty", "TransientFacadeProperty", "default_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "TransientDefaultFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

theorem check_transient_default_properties : compiled_transient_default_properties = required_transient_default_properties := by rfl

def required_managed_current_properties : Route :=
  ⟨"IndexedTransactionalFields", some "FieldOwner", fun _ =>
    some ⟨"ManagedCurrentFacadeProperty", "ManagedCurrentProperty", "current_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("field_name", "FieldName")], "ManagedCurrentFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

theorem check_managed_current_properties : compiled_managed_current_properties = required_managed_current_properties := by rfl

def required_transient_current_properties : Route :=
  ⟨"TransientFields", some "FieldOwner", fun f =>
    if ¬ (f.text "FieldKind" = "transient") then none else
    some ⟨"TransientCurrentPropertyContribution", "TransientCurrentProperty", "current_facade_properties", [("property_getter_name", "FieldName")], [("current_slot", "CurrentSlotName")], "TransientCurrentProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

theorem check_transient_current_properties : compiled_transient_current_properties = required_transient_current_properties := by rfl

def required_owned_current_properties : Route :=
  ⟨"IndexedOwnedFields", some "FieldOwner", fun _ =>
    some ⟨"OwnedCurrentFacadeProperty", "OwnedCurrentProperty", "current_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("field_name", "FieldName")], "OwnedCurrentFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

theorem check_owned_current_properties : compiled_owned_current_properties = required_owned_current_properties := by rfl

def required_managed_working_properties : Route :=
  ⟨"IndexedTransactionalFields", some "FieldOwner", fun f =>
    if f.flag "HasThaw" = true ∧ f.flag "HasOptionalNone" = true then some ⟨"ManagedOptionalThawWorkingFacadeProperty", "ManagedOptionalThawWorkingProperty", "working_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName"), ("thaw_func_name", "ThawParamName")], [("current_slot", "CurrentSlotName"), ("working_slot", "WorkingSlotName"), ("working_tx_index", "TxIndex")], "ManagedWorkingFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    if f.flag "HasThaw" = true then some ⟨"ManagedThawWorkingFacadeProperty", "ManagedThawWorkingProperty", "working_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName"), ("thaw_func_name", "ThawParamName")], [("current_slot", "CurrentSlotName"), ("working_slot", "WorkingSlotName"), ("working_tx_index", "TxIndex")], "ManagedWorkingFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    some ⟨"ManagedWorkingFacadeProperty", "ManagedWorkingProperty", "working_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "ManagedWorkingFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

theorem check_managed_working_properties : compiled_managed_working_properties = required_managed_working_properties := by rfl

def required_managed_working_compare_guards : Route :=
  ⟨"IndexedTransactionalFields", some "FieldOwner", fun f =>
    if f.text "Compare" = "identity" then some ⟨"ManagedWorkingIdentityCompareGuard", "IdentityCompareGuard", "compare_guard", [], [], "ManagedWorkingIdentityCompareGuard", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("ManagedWorkingFacadeProperty", ["FieldOrder"])]⟩ else
    none⟩

theorem check_managed_working_compare_guards : compiled_managed_working_compare_guards = required_managed_working_compare_guards := by rfl

def required_owned_working_properties : Route :=
  ⟨"IndexedOwnedFields", some "FieldOwner", fun f =>
    if f.text "BindingShape" = "map" then some ⟨"OwnedMapWorkingFacadeProperty", "OwnedMapWorkingProperty", "working_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("field_name", "FieldName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "OwnedWorkingFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    some ⟨"OwnedWorkingFacadeProperty", "OwnedWorkingProperty", "working_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("field_name", "FieldName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "OwnedWorkingFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

theorem check_owned_working_properties : compiled_owned_working_properties = required_owned_working_properties := by rfl

def required_owned_working_compare_guards : Route :=
  ⟨"IndexedOwnedFields", some "FieldOwner", fun f =>
    if f.text "Compare" = "identity" then some ⟨"OwnedWorkingIdentityCompareGuard", "IdentityCompareGuard", "compare_guard", [], [], "OwnedWorkingIdentityCompareGuard", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("OwnedWorkingFacadeProperty", ["FieldOrder"])]⟩ else
    none⟩

theorem check_owned_working_compare_guards : compiled_owned_working_compare_guards = required_owned_working_compare_guards := by rfl

def required_transient_working_properties : Route :=
  ⟨"IndexedTransientFields", some "FieldOwner", fun f =>
    if f.flag "HasWorkingDefaultFactory" = true then some ⟨"TransientWorkingWorkingDefaultFactoryProperty", "TransientWorkingDefaultFactoryProperty", "working_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName"), ("working_default_factory_name", "WorkingDefaultFactoryParamName")], [("current_slot", "CurrentSlotName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "TransientWorkingFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩ else
    some ⟨"TransientWorkingFacadeProperty", "TransientFacadeProperty", "working_facade_properties", [("property_getter_name", "FieldName"), ("property_setter_name", "FieldName"), ("property_setter_target_name", "FieldName")], [("current_slot", "CurrentSlotName"), ("tx_index", "TxIndex"), ("working_slot", "WorkingSlotName")], "TransientWorkingFacadeProperty", ["FieldOrder"], "FieldOrder", [("ClassDef", [])]⟩⟩

theorem check_transient_working_properties : compiled_transient_working_properties = required_transient_working_properties := by rfl

def required_apply_prepared_commit_helpers : Route :=
  ⟨"TxKeys", some "TxOwner", fun _ =>
    some ⟨"ApplyPreparedCommitFields", "ApplyPreparedCommitFieldsFunction", "commit_transaction_helpers", [("apply_prepared_commit_fields_function_name", "ApplyPreparedCommitFieldsFunctionName")], [], "ApplyPreparedCommitFields", ["TxIndex"], "TxIndex", [("ClassDef", [])]⟩⟩

theorem check_apply_prepared_commit_helpers : compiled_apply_prepared_commit_helpers = required_apply_prepared_commit_helpers := by rfl

def required_prepare_commit_helpers : Route :=
  ⟨"TxKeys", some "TxOwner", fun _ =>
    some ⟨"PrepareCommitFields", "PrepareCommitFieldsFunction", "commit_transaction_helpers", [("prepare_commit_fields_function_name", "PrepareCommitFieldsFunctionName")], [], "PrepareCommitFields", ["TxIndex"], "TxIndex", [("ClassDef", [])]⟩⟩

theorem check_prepare_commit_helpers : compiled_prepare_commit_helpers = required_prepare_commit_helpers := by rfl

def required_rollback_helpers : Route :=
  ⟨"TxKeys", some "TxOwner", fun _ =>
    some ⟨"RollbackFields", "RollbackFieldsFunction", "rollback_transaction_helpers", [("rollback_fields_function_name", "RollbackFieldsFunctionName")], [], "RollbackFields", ["TxIndex"], "TxIndex", [("ClassDef", [])]⟩⟩

theorem check_rollback_helpers : compiled_rollback_helpers = required_rollback_helpers := by rfl

def required_prepare_commit_dispatch : Route :=
  ⟨"TxKeys", some "TxOwner", fun _ =>
    some ⟨"PrepareCommitDispatch", "PrepareCommitDispatchBranch", "prepare_commit_transaction_dispatch_body", [], [("prepare_commit_fields_function_name", "PrepareCommitFieldsFunctionName"), ("tx_index_value", "TxIndex")], "PrepareCommitDispatch", ["TxIndex"], "TxIndex", [("ClassDef", [])]⟩⟩

theorem check_prepare_commit_dispatch : compiled_prepare_commit_dispatch = required_prepare_commit_dispatch := by rfl

def required_apply_prepared_commit_dispatch : Route :=
  ⟨"TxKeys", some "TxOwner", fun _ =>
    some ⟨"ApplyPreparedCommitDispatch", "ApplyPreparedCommitDispatchBranch", "commit_transaction_dispatch_body", [], [("apply_prepared_commit_fields_function_name", "ApplyPreparedCommitFieldsFunctionName"), ("tx_index_value", "TxIndex")], "ApplyPreparedCommitDispatch", ["TxIndex"], "TxIndex", [("ClassDef", [])]⟩⟩

theorem check_apply_prepared_commit_dispatch : compiled_apply_prepared_commit_dispatch = required_apply_prepared_commit_dispatch := by rfl

def required_rollback_dispatch : Route :=
  ⟨"TxKeys", some "TxOwner", fun _ =>
    some ⟨"RollbackDispatch", "RollbackDispatchBranch", "rollback_transaction_dispatch_body", [], [("rollback_fields_function_name", "RollbackFieldsFunctionName"), ("tx_index_value", "TxIndex")], "RollbackDispatch", ["TxIndex"], "TxIndex", [("ClassDef", [])]⟩⟩

theorem check_rollback_dispatch : compiled_rollback_dispatch = required_rollback_dispatch := by rfl

def required_managed_prepare_commit : Route :=
  ⟨"IndexedTransactionalFields", some "FieldOwner", fun f =>
    if f.flag "HasFreeze" = true ∧ f.flag "HasOptionalNone" = true then some ⟨"ManagedOptionalFreezePrepareCommit", "ManagedOptionalFreezePrepareBranch", "prepare_commit_fields_body", [("freeze_func_name", "FreezeParamName")], [("staged_slot", "StagedSlotName"), ("working_slot", "WorkingSlotName")], "ManagedPrepareCommit", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("PrepareCommitFields", ["TxIndex"])]⟩ else
    if f.flag "HasFreeze" = true then some ⟨"ManagedFreezePrepareCommit", "ManagedFreezePrepareBranch", "prepare_commit_fields_body", [("freeze_func_name", "FreezeParamName")], [("staged_slot", "StagedSlotName"), ("working_slot", "WorkingSlotName")], "ManagedPrepareCommit", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("PrepareCommitFields", ["TxIndex"])]⟩ else
    some ⟨"ManagedPlainPrepareCommit", "ManagedPlainPrepareBranch", "prepare_commit_fields_body", [], [("staged_slot", "StagedSlotName"), ("working_slot", "WorkingSlotName")], "ManagedPrepareCommit", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("PrepareCommitFields", ["TxIndex"])]⟩⟩

theorem check_managed_prepare_commit : compiled_managed_prepare_commit = required_managed_prepare_commit := by rfl

def required_managed_apply_prepared_commit : Route :=
  ⟨"IndexedTransactionalFields", some "FieldOwner", fun _ =>
    some ⟨"ManagedApplyPreparedCommit", "ManagedApplyPreparedCommitBranch", "apply_prepared_commit_fields_body", [], [("current_slot", "CurrentSlotName"), ("staged_slot", "StagedSlotName"), ("working_slot", "WorkingSlotName")], "ManagedApplyPreparedCommit", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("ApplyPreparedCommitFields", ["TxIndex"])]⟩⟩

theorem check_managed_apply_prepared_commit : compiled_managed_apply_prepared_commit = required_managed_apply_prepared_commit := by rfl

def required_owned_apply_prepared_commit : Route :=
  ⟨"IndexedOwnedFields", some "FieldOwner", fun _ =>
    some ⟨"OwnedApplyPreparedCommit", "OwnedApplyPreparedCommitBranch", "apply_prepared_commit_fields_body", [], [("current_slot", "CurrentSlotName"), ("staged_slot", "StagedSlotName"), ("working_slot", "WorkingSlotName")], "OwnedApplyPreparedCommit", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("ApplyPreparedCommitFields", ["TxIndex"])]⟩⟩

theorem check_owned_apply_prepared_commit : compiled_owned_apply_prepared_commit = required_owned_apply_prepared_commit := by rfl

def required_transient_apply_prepared_commit : Route :=
  ⟨"IndexedTransientFields", some "FieldOwner", fun _ =>
    some ⟨"TransientApplyPreparedCommit", "TransientClearWorkingBranch", "apply_prepared_commit_fields_body", [], [("working_slot", "WorkingSlotName")], "TransientApplyPreparedCommit", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("ApplyPreparedCommitFields", ["TxIndex"])]⟩⟩

theorem check_transient_apply_prepared_commit : compiled_transient_apply_prepared_commit = required_transient_apply_prepared_commit := by rfl

def required_managed_rollback : Route :=
  ⟨"IndexedTransactionalFields", some "FieldOwner", fun _ =>
    some ⟨"ManagedRollback", "ManagedRollbackBranch", "rollback_fields_body", [], [("staged_slot", "StagedSlotName"), ("working_slot", "WorkingSlotName")], "ManagedRollback", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("RollbackFields", ["TxIndex"])]⟩⟩

theorem check_managed_rollback : compiled_managed_rollback = required_managed_rollback := by rfl

def required_owned_rollback : Route :=
  ⟨"IndexedOwnedFields", some "FieldOwner", fun _ =>
    some ⟨"OwnedRollback", "OwnedRollbackBranch", "rollback_fields_body", [], [("staged_slot", "StagedSlotName"), ("working_slot", "WorkingSlotName")], "OwnedRollback", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("RollbackFields", ["TxIndex"])]⟩⟩

theorem check_owned_rollback : compiled_owned_rollback = required_owned_rollback := by rfl

def required_transient_rollback : Route :=
  ⟨"IndexedTransientFields", some "FieldOwner", fun _ =>
    some ⟨"TransientRollback", "TransientClearWorkingBranch", "rollback_fields_body", [], [("working_slot", "WorkingSlotName")], "TransientRollback", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("RollbackFields", ["TxIndex"])]⟩⟩

theorem check_transient_rollback : compiled_transient_rollback = required_transient_rollback := by rfl

def required_owned_prepare_commit : Route :=
  ⟨"IndexedOwnedFields", some "FieldOwner", fun f =>
    if f.text "BindingShape" = "map" then some ⟨"OwnedMapPrepareCommit", "OwnedMapPrepareCommitBranch", "prepare_commit_fields_body", [], [("staged_slot", "StagedSlotName"), ("working_slot", "WorkingSlotName")], "OwnedPrepareCommit", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("PrepareCommitFields", ["TxIndex"])]⟩ else
    some ⟨"OwnedPrepareCommit", "OwnedPrepareCommitBranch", "prepare_commit_fields_body", [], [("staged_slot", "StagedSlotName"), ("working_slot", "WorkingSlotName")], "OwnedPrepareCommit", ["FieldOrder"], "FieldOrder", [("ClassDef", []), ("PrepareCommitFields", ["TxIndex"])]⟩⟩

theorem check_owned_prepare_commit : compiled_owned_prepare_commit = required_owned_prepare_commit := by rfl

def compiled : List Route := [
  compiled_classes,
  compiled_classvars,
  compiled_initvar_local_defaults,
  compiled_plain_init_assignments,
  compiled_local_store_init_assignments,
  compiled_default_factory_evals,
  compiled_default_factory_args,
  compiled_plain_properties,
  compiled_const_properties,
  compiled_static_properties,
  compiled_lazy_setters,
  compiled_static_default_factory_args,
  compiled_local_store_properties,
  compiled_binding_properties,
  compiled_owned_default_properties,
  compiled_owned_default_compare_guards,
  compiled_managed_default_properties,
  compiled_managed_default_compare_guards,
  compiled_transient_default_properties,
  compiled_managed_current_properties,
  compiled_transient_current_properties,
  compiled_owned_current_properties,
  compiled_managed_working_properties,
  compiled_managed_working_compare_guards,
  compiled_owned_working_properties,
  compiled_owned_working_compare_guards,
  compiled_transient_working_properties,
  compiled_apply_prepared_commit_helpers,
  compiled_prepare_commit_helpers,
  compiled_rollback_helpers,
  compiled_prepare_commit_dispatch,
  compiled_apply_prepared_commit_dispatch,
  compiled_rollback_dispatch,
  compiled_managed_prepare_commit,
  compiled_managed_apply_prepared_commit,
  compiled_owned_apply_prepared_commit,
  compiled_transient_apply_prepared_commit,
  compiled_managed_rollback,
  compiled_owned_rollback,
  compiled_transient_rollback,
  compiled_owned_prepare_commit]

def required : List Route := [
  required_classes,
  required_classvars,
  required_initvar_local_defaults,
  required_plain_init_assignments,
  required_local_store_init_assignments,
  required_default_factory_evals,
  required_default_factory_args,
  required_plain_properties,
  required_const_properties,
  required_static_properties,
  required_lazy_setters,
  required_static_default_factory_args,
  required_local_store_properties,
  required_binding_properties,
  required_owned_default_properties,
  required_owned_default_compare_guards,
  required_managed_default_properties,
  required_managed_default_compare_guards,
  required_transient_default_properties,
  required_managed_current_properties,
  required_transient_current_properties,
  required_owned_current_properties,
  required_managed_working_properties,
  required_managed_working_compare_guards,
  required_owned_working_properties,
  required_owned_working_compare_guards,
  required_transient_working_properties,
  required_apply_prepared_commit_helpers,
  required_prepare_commit_helpers,
  required_rollback_helpers,
  required_prepare_commit_dispatch,
  required_apply_prepared_commit_dispatch,
  required_rollback_dispatch,
  required_managed_prepare_commit,
  required_managed_apply_prepared_commit,
  required_owned_apply_prepared_commit,
  required_transient_apply_prepared_commit,
  required_managed_rollback,
  required_owned_rollback,
  required_transient_rollback,
  required_owned_prepare_commit]

theorem planEq : compiled = required := by
  unfold compiled required
  rw [check_classes,
      check_classvars,
      check_initvar_local_defaults,
      check_plain_init_assignments,
      check_local_store_init_assignments,
      check_default_factory_evals,
      check_default_factory_args,
      check_plain_properties,
      check_const_properties,
      check_static_properties,
      check_lazy_setters,
      check_static_default_factory_args,
      check_local_store_properties,
      check_binding_properties,
      check_owned_default_properties,
      check_owned_default_compare_guards,
      check_managed_default_properties,
      check_managed_default_compare_guards,
      check_transient_default_properties,
      check_managed_current_properties,
      check_transient_current_properties,
      check_owned_current_properties,
      check_managed_working_properties,
      check_managed_working_compare_guards,
      check_owned_working_properties,
      check_owned_working_compare_guards,
      check_transient_working_properties,
      check_apply_prepared_commit_helpers,
      check_prepare_commit_helpers,
      check_rollback_helpers,
      check_prepare_commit_dispatch,
      check_apply_prepared_commit_dispatch,
      check_rollback_dispatch,
      check_managed_prepare_commit,
      check_managed_apply_prepared_commit,
      check_owned_apply_prepared_commit,
      check_transient_apply_prepared_commit,
      check_managed_rollback,
      check_owned_rollback,
      check_transient_rollback,
      check_owned_prepare_commit]

-- Per class, the insertion-ordered table starts with the default at zero.
def extend (seen : List String) (key : String) : List String :=
  if key ∈ seen then seen else seen ++ [key]

def table (defaultKey : String) (keys : List String) : List String :=
  keys.foldl extend [defaultKey]

theorem stable (more seen : List String) (i : Nat) (key : String) (bound : seen[i]? = some key) :
    (more.foldl extend seen)[i]? = some key := by
  induction more generalizing seen with
  | nil => exact bound
  | cons k rest ih =>
    rw [List.foldl_cons]
    apply ih
    unfold extend
    split
    · exact bound
    · obtain ⟨lt, _⟩ := List.getElem?_eq_some_iff.mp bound
      rwa [List.getElem?_append_left lt]

theorem defaultIndex (defaultKey : String) (keys : List String) :
    (table defaultKey keys)[0]? = some defaultKey :=
  stable keys [defaultKey] 0 defaultKey rfl

theorem assignedKey (defaultKey key : String) (pre post : List String) :
    (table defaultKey (pre ++ key :: post))[(table defaultKey pre).idxOf key]? = some key := by
  unfold table
  rw [List.foldl_append, List.foldl_cons]
  apply stable
  generalize List.foldl extend [defaultKey] pre = seen
  unfold extend
  split
  · next h =>
      have lt := List.idxOf_lt_length_iff.mpr h
      exact List.getElem?_eq_some_iff.mpr ⟨lt, List.getElem_idxOf lt⟩
  · next h => simp [List.idxOf_eq_length h]

theorem noCollision (keys : List String) (a b : String) (i j : Nat)
    (ha : keys[i]? = some a) (hb : keys[j]? = some b) (diff : a ≠ b) : i ≠ j := by
  intro same
  subst j
  exact diff (Option.some.inj (ha.symm.trans hb))

#print axioms assignedKey
#print axioms defaultIndex
#print axioms noCollision

def modulePlan {α : Type} (plan : List Route) (rows : String → List Facts)
    (resolve : Facts → Wire → α) : List (α × List α) :=
  match plan with
  | [] => []
  | root :: children => (rows root.collection).filterMap fun c =>
      let id := c.text "ClassId"
      (dispatch root id c).map fun w => (resolve c w, assemble children id rows resolve)

theorem allClasses {α : Type} (rows : String → List Facts) (resolve : Facts → Wire → α) :
    modulePlan compiled rows resolve = modulePlan required rows resolve := by
  rw [planEq]

theorem managedSetter (f : Facts) (id : String) (own : f.text "FieldOwner" = id) :
    (dispatch compiled_managed_default_properties id f).map Wire.externals =
    some [("current_slot", "CurrentSlotName"), ("tx_index", "TxIndex"),
          ("working_slot", "WorkingSlotName")] := by
  simp [dispatch, compiled_managed_default_properties, own]

-- Resolve the selected port against the actual field's index role, then
-- read the corresponding key from the final class table.
theorem managedGroup (f : Facts) (id defaultKey key : String)
    (pre post : List String) (numeric : String → Nat)
    (own : f.text "FieldOwner" = id)
    (indexed : numeric "TxIndex" = (table defaultKey pre).idxOf key) :
    (((dispatch compiled_managed_default_properties id f).map Wire.externals).bind
      (fun ports => ports.lookup "tx_index")).bind
      (fun role => (table defaultKey (pre ++ key :: post))[numeric role]?) = some key := by
  rw [managedSetter f id own]
  change (table defaultKey (pre ++ key :: post))[numeric "TxIndex"]? = some key
  rw [indexed]
  exact assignedKey defaultKey key pre post

#print axioms managedGroup
#print axioms allClasses
#print axioms foreignOwner
#print axioms managedSetter
end Wiring
