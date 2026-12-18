import Std

structure Slots where
  current : Nat
  working : Option Nat
  staged : Option Nat

namespace Fields
structure Row where
  id : Nat
  audit : Bool
  before : Slots

def Valid (_ : Row) : Prop := True
def FieldId (r : Row) := r.id
def IsAudit (r : Row) := r.audit
end Fields

-- Explicit semantics of the two reset implementations.
def resetSlots (r : Fields.Row) : Slots :=
  if r.audit then { r.before with working := none, staged := none }
  else { r.before with staged := none, working := none }

structure Transition where
  before : Slots
  after : Slots

def Change (r : Fields.Row) (i : Nat) : Transition :=
  ⟨r.before, if i = r.id then resetSlots r else r.before⟩
def PreservesCurrent (t : Transition) := t.after.current = t.before.current
def ClearsPending (t : Transition) :=
  t.after.working = none ∧ t.after.staged = none

theorem RestoreSlots.PreservesCurrent (r : Fields.Row) (_ : Fields.Valid r) :
    PreservesCurrent (Change r r.id) := by
  cases h : r.audit <;> simp [_root_.PreservesCurrent, Change, resetSlots, h]

theorem RestoreSlots.ClearsPending (r : Fields.Row) (_ : Fields.Valid r) :
    ClearsPending (Change r r.id) := by
  cases h : r.audit <;> simp [_root_.ClearsPending, Change, resetSlots, h]

-- Fields obligation Restore, declared on line 11.
-- AuditReset offers RestoreSlots when ((Fields.IsAudit row) = true).
-- NormalReset offers RestoreSlots when ¬ ((Fields.IsAudit row) = true).
theorem verify_Restore (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : True) :
    (((((Fields.IsAudit row) = true)) ∧ (¬ (¬ ((Fields.IsAudit row) = true)))) ∨ ((¬ (((Fields.IsAudit row) = true))) ∧ (¬ ((Fields.IsAudit row) = true)))) ∧
    ((PreservesCurrent (Change row (Fields.FieldId row))) ∧ (ClearsPending (Change row (Fields.FieldId row)))) := by
  have coverage : ((((Fields.IsAudit row) = true)) ∧ (¬ (¬ ((Fields.IsAudit row) = true)))) ∨ ((¬ (((Fields.IsAudit row) = true))) ∧ (¬ ((Fields.IsAudit row) = true))) := by grind
  refine ⟨coverage, ?_⟩
  rcases coverage with selected0 | selected1
  · exact ⟨by apply RestoreSlots.PreservesCurrent row valid <;> grind, by apply RestoreSlots.ClearsPending row valid <;> grind⟩
  · exact ⟨by apply RestoreSlots.PreservesCurrent row valid <;> grind, by apply RestoreSlots.ClearsPending row valid <;> grind⟩
#print axioms verify_Restore

-- Fields obligation ClearAudit, declared on line 17.
-- AuditReset offers Restore when ((Fields.IsAudit row) = true).
theorem verify_ClearAudit (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.IsAudit row) = true)) :
    (((((Fields.IsAudit row) = true)))) ∧
    ((ClearsPending (Change row (Fields.FieldId row)))) := by
  have coverage : ((((Fields.IsAudit row) = true))) := by grind
  refine ⟨coverage, ?_⟩
  have previous := (verify_Restore row valid (by grind)).2
  exact previous.2
#print axioms verify_ClearAudit

-- Generated from single-field rollback functions with field ID zero.
def assembledReset (audit : Bool) (s : Slots) : Slots :=
  if audit then ({ ({ s with working := none }) with staged := none })
  else ({ ({ s with staged := none }) with working := none })

theorem matchesReset (audit : Bool) (s : Slots) :
    assembledReset audit s = resetSlots ⟨0, audit, s⟩ := by
  cases audit <;> rfl

theorem verifiedReset (audit : Bool) (s : Slots) :
    PreservesCurrent ⟨s, assembledReset audit s⟩ ∧
    ClearsPending ⟨s, assembledReset audit s⟩ := by
  rw [matchesReset]
  simpa [Fields.FieldId, Change] using
    (verify_Restore ⟨0, audit, s⟩ True.intro True.intro).2
#print axioms verifiedReset
