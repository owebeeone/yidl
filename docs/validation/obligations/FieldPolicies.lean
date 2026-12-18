import Std

def observed : List (String × List Nat) := [
  ("field", [1, 13, 4, 1, 0, 20, 99, 1, 1, 6, 7]),
  ("const", [2, 1, 1, 2]),
  ("lazy", [0, 12, 12, 1, 1]),
  ("managed", [1, 1, 2, 1, 3]),
  ("transient", [4, 8, 4, 4]),
  ("owned", [1, 1, 1, 1]),
  ("binding", [1, 1]),
  ("local_store", [0, 7, 9, 7]),
  ("initvar", [0, 1, 15, 10, 1]),
  ("classvar", [0, 10, 10, 15])]


namespace Fields
abbrev Row := String × List Nat
def Valid (r : Row) := r ∈ observed
def FieldId (r : Row) := r.1
def FieldKind (r : Row) := r.1
end Fields

def expected : List Fields.Row := [
  ("field", [1,13,4,1,0,20,99,1,1,6,7]),
  ("const", [2,1,1,2]),
  ("lazy", [0,12,12,1,1]),
  ("managed", [1,1,2,1,3]),
  ("transient", [4,8,4,4]),
  ("owned", [1,1,1,1]),
  ("binding", [1,1]),
  ("local_store", [0,7,9,7]),
  ("initvar", [0,1,15,10,1]),
  ("classvar", [0,10,10,15])]

def Trace (row : Fields.Row) (name : String) := (name,row.2)
def MatchesPolicy (trace : Fields.Row) := trace ∈ expected

-- An omitted sample must fail even when all remaining rows are correct.
theorem population : observed.map Prod.fst = expected.map Prod.fst := by decide

theorem CheckTrace.MatchesPolicy (r : Fields.Row) (valid : Fields.Valid r) :
    MatchesPolicy (Trace r (Fields.FieldId r)) := by
  have allRows : observed.all (fun x => expected.contains x) = true := by decide
  have found := List.all_eq_true.mp allRows r valid
  exact List.contains_iff_mem.mp found
#print axioms population

-- Fields obligation PlainInitialisation, declared on line 63.
-- RegisterSample offers CheckTrace when True.
theorem verify_PlainInitialisation (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "field")) :
    (((True))) ∧
    ((MatchesPolicy (Trace row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply CheckTrace.MatchesPolicy row valid <;> grind
#print axioms verify_PlainInitialisation

-- Fields obligation ConstantReference, declared on line 67.
-- RegisterSample offers CheckTrace when True.
theorem verify_ConstantReference (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "const")) :
    (((True))) ∧
    ((MatchesPolicy (Trace row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply CheckTrace.MatchesPolicy row valid <;> grind
#print axioms verify_ConstantReference

-- Fields obligation LazyOnce, declared on line 71.
-- RegisterSample offers CheckTrace when True.
theorem verify_LazyOnce (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "lazy")) :
    (((True))) ∧
    ((MatchesPolicy (Trace row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply CheckTrace.MatchesPolicy row valid <;> grind
#print axioms verify_LazyOnce

-- Fields obligation GuardAndPublish, declared on line 75.
-- RegisterSample offers CheckTrace when True.
theorem verify_GuardAndPublish (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "managed")) :
    (((True))) ∧
    ((MatchesPolicy (Trace row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply CheckTrace.MatchesPolicy row valid <;> grind
#print axioms verify_GuardAndPublish

-- Fields obligation DiscardOverlay, declared on line 79.
-- RegisterSample offers CheckTrace when True.
theorem verify_DiscardOverlay (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "transient")) :
    (((True))) ∧
    ((MatchesPolicy (Trace row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply CheckTrace.MatchesPolicy row valid <;> grind
#print axioms verify_DiscardOverlay

-- Fields obligation TransactionalReference, declared on line 83.
-- RegisterSample offers CheckTrace when True.
theorem verify_TransactionalReference (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "owned")) :
    (((True))) ∧
    ((MatchesPolicy (Trace row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply CheckTrace.MatchesPolicy row valid <;> grind
#print axioms verify_TransactionalReference

-- Fields obligation ImmediateReference, declared on line 87.
-- RegisterSample offers CheckTrace when True.
theorem verify_ImmediateReference (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "binding")) :
    (((True))) ∧
    ((MatchesPolicy (Trace row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply CheckTrace.MatchesPolicy row valid <;> grind
#print axioms verify_ImmediateReference

-- Fields obligation InstanceLocal, declared on line 91.
-- RegisterSample offers CheckTrace when True.
theorem verify_InstanceLocal (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "local_store")) :
    (((True))) ∧
    ((MatchesPolicy (Trace row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply CheckTrace.MatchesPolicy row valid <;> grind
#print axioms verify_InstanceLocal

-- Fields obligation InternalProvider, declared on line 95.
-- RegisterSample offers CheckTrace when True.
theorem verify_InternalProvider (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "initvar")) :
    (((True))) ∧
    ((MatchesPolicy (Trace row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply CheckTrace.MatchesPolicy row valid <;> grind
#print axioms verify_InternalProvider

-- Fields obligation SharedProvider, declared on line 99.
-- RegisterSample offers CheckTrace when True.
theorem verify_SharedProvider (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "classvar")) :
    (((True))) ∧
    ((MatchesPolicy (Trace row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply CheckTrace.MatchesPolicy row valid <;> grind
#print axioms verify_SharedProvider
