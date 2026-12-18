import Std
namespace Lifetime
structure Slots where
  current : Nat
  working : Option Nat
  staged : Option Nat

inductive Policy where
  | managed | transient | owned

def clear (s : Slots) : Slots := {s with working := none, staged := none}

-- Successful completion only. Values here are scalar IDs, never heap snapshots.
def finish (kind : Policy) (commit : Bool) (s : Slots) : Slots :=
  match kind, commit with
  | .transient, _ | _, false => clear s
  | _, true => clear {s with current := s.staged.getD s.current}

def read (s : Slots) := s.working.getD s.current

inductive View where
  | general | working | current

def replaceConst (_ : View) (_active : Bool) (s : Slots) (_new : Nat) :
    Except String Unit × Slots := (.error "AttributeError", s)
end Lifetime

namespace Lifetime
theorem transientReset (commit : Bool) (s : Slots) :
    read (finish .transient commit s) = s.current ∧
    (finish .transient commit s).working = none := by
  cases commit <;> exact ⟨rfl,rfl⟩

theorem rollback (kind : Policy) (s : Slots) :
    finish kind false s = ⟨s.current,none,none⟩ := by cases kind <;> rfl

theorem publish (s : Slots) (value : Nat) (prepared : s.staged = some value) :
    finish .managed true s = ⟨value,none,none⟩ := by
  simp [finish,clear,prepared]

-- Acceptance is an external observation that rollback cannot undo.
def prepared (before candidate : Nat) : Slots × Bool :=
  (⟨before, some candidate, some candidate⟩, true)

theorem laterFailure (before candidate : Nat) :
    let result := prepared before candidate
    finish .owned false result.1 = ⟨before, none, none⟩ ∧ result.2 = true :=
  ⟨rfl, rfl⟩

theorem constantReference (view : View) (active : Bool) (s : Slots) (v : Nat) :
    (replaceConst view active s v).1 = .error "AttributeError" ∧
    (replaceConst view active s v).2.current = s.current := ⟨rfl,rfl⟩
end Lifetime

namespace Lifetime
-- Explicit reference-count model. The finalizer event assumes the runtime calls it.
structure Binding where
  holders : Nat
  closed : Bool
  attempts : Nat

def finalize (s : Binding) : Binding :=
  if s.closed then s else {s with closed := true, attempts := s.attempts + 1}

def release (s : Binding) : Option Binding :=
  match s.holders with
  | 0 => none
  | 1 => some (finalize {s with holders := 0})
  | n+2 => some {s with holders := n+1}

theorem closeOnce (s : Binding) : finalize (finalize s) = finalize s := by
  cases h : s.closed <;> simp [finalize,h]

theorem lastHolder (n : Nat) :
    release ⟨1,false,n⟩ = some ⟨0,true,n+1⟩ ∧
    release ⟨0,true,n+1⟩ = none := ⟨rfl,rfl⟩

theorem shared (n k : Nat) :
    release ⟨n+2,false,k⟩ = some ⟨n+1,false,k⟩ := rfl
end Lifetime

#print axioms Lifetime.transientReset
#print axioms Lifetime.rollback
#print axioms Lifetime.publish
#print axioms Lifetime.laterFailure
#print axioms Lifetime.constantReference
#print axioms Lifetime.closeOnce
#print axioms Lifetime.lastHolder
#print axioms Lifetime.shared
