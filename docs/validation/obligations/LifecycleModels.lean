import Std
namespace Lifecycle

-- `none` denotes VOID. In nullable reference slots some 0 denotes Python None.
structure Store where
  required_value : Option Nat := none
  simple_value : Option Nat := none
  derived_value : Option Nat := none
  hidden_value : Option Nat := none
  locked_value : Option Nat := none
  cached_value : Option Nat := none
  local_value : Option Nat := none
  value_current : Option Nat := none
  value_working : Option Nat := none
  value_staged : Option Nat := none
  audit_current : Option Nat := none
  audit_working : Option Nat := none
  audit_staged : Option Nat := none
  scratch_current : Option Nat := none
  scratch_working : Option Nat := none
  link_value : Option Nat := none
  first_current : Option Nat := none
  first_working : Option Nat := none
  first_staged : Option Nat := none
  second_current : Option Nat := none
  second_working : Option Nat := none
  second_staged : Option Nat := none
  calls : List String := []
  accepted : List Nat := []

structure Inputs where
  required : Nat
  defaults : String → Nat
  supplied : String → Option Nat
  seed : Nat
  derive : Option Nat → Option Nat → Nat
  hide : Option Nat → Nat
  cached : Nat
  active : Nat → Bool
  accepts : Nat → Bool

structure Result where
  store : Store
  value : Option Nat
  fault : Option String

abbrev Row := String × String × Option String
abbrev Index := String × String × Nat

def resolve (ks : List String) (rows : List Index) : List Row :=
  rows.map fun (name, kind, idx) => (name, kind, ks[idx]?)

def transactional (rows : List Row) : List Row :=
  rows.filter fun (_, kind, _) => ["managed","owned","transient"].contains kind

structure Reference where
  holders : Nat
  closed : Bool
  observed : List Bool
  rejected : Bool

def keys : List String := ["default_transaction", "audit"]
def fields : List (String × String × Option String) := [
  ("Example.audit", "managed", "audit"),
  ("Example.cached", "static", none),
  ("Example.derived", "field", none),
  ("Example.first", "owned", "default_transaction"),
  ("Example.hidden", "field", none),
  ("Example.link", "binding", none),
  ("Example.local", "local_store", none),
  ("Example.locked", "const", none),
  ("Example.required", "field", none),
  ("Example.scratch", "transient", "default_transaction"),
  ("Example.second", "owned", "default_transaction"),
  ("Example.seed", "initvar", none),
  ("Example.shared", "classvar", none),
  ("Example.simple", "field", none),
  ("Example.value", "managed", "default_transaction")]
def indexed : List (String × String × Nat) := [
  ("Example.audit", "managed", 1),
  ("Example.first", "owned", 0),
  ("Example.scratch", "transient", 0),
  ("Example.second", "owned", 0),
  ("Example.value", "managed", 0)]
example : ("Example.value", "managed", some "default_transaction") ∈ resolve keys indexed := by decide
example : ("Example.audit", "managed", some "audit") ∈ resolve keys indexed := by decide
example : ("Example.scratch", "transient", some "default_transaction") ∈ resolve keys indexed := by decide
example : ("Example.first", "owned", some "default_transaction") ∈ resolve keys indexed := by decide
example : ("Example.second", "owned", some "default_transaction") ∈ resolve keys indexed := by decide

def state_apply_prepared_commit_tx_0_fields (_p : Inputs) (s : Store) : Result :=
  if s.value_staged ≠ none then
    let s := { s with value_current := s.value_staged }
    let s := { s with value_staged := none }
    let s := { s with value_working := none }
    let s := { s with scratch_working := none }
    if s.first_staged ≠ none then
      let s := { s with first_current := s.first_staged }
      let s := { s with first_staged := none }
      let s := { s with first_working := none }
      if s.second_staged ≠ none then
        let s := { s with second_current := s.second_staged }
        let s := { s with second_staged := none }
        let s := { s with second_working := none }
        ⟨s, none, none⟩
      else
        ⟨s, none, none⟩
    else
      if s.second_staged ≠ none then
        let s := { s with second_current := s.second_staged }
        let s := { s with second_staged := none }
        let s := { s with second_working := none }
        ⟨s, none, none⟩
      else
        ⟨s, none, none⟩
  else
    let s := { s with scratch_working := none }
    if s.first_staged ≠ none then
      let s := { s with first_current := s.first_staged }
      let s := { s with first_staged := none }
      let s := { s with first_working := none }
      if s.second_staged ≠ none then
        let s := { s with second_current := s.second_staged }
        let s := { s with second_staged := none }
        let s := { s with second_working := none }
        ⟨s, none, none⟩
      else
        ⟨s, none, none⟩
    else
      if s.second_staged ≠ none then
        let s := { s with second_current := s.second_staged }
        let s := { s with second_staged := none }
        let s := { s with second_working := none }
        ⟨s, none, none⟩
      else
        ⟨s, none, none⟩

def state_prepare_commit_tx_0_fields (_p : Inputs) (s : Store) : Result :=
  if s.value_working ≠ none then
    let s := { s with value_staged := s.value_working }
    if s.first_working ≠ none then
      let _v_value := s.first_working
      if _v_value ≠ some 0 then
        let ref := (_v_value).getD 0
        if _p.accepts ref = false then ⟨s, none, some "refused"⟩ else
          let s := { s with accepted := s.accepted ++ [ref] }
          let s := { s with first_staged := _v_value }
          if s.second_working ≠ none then
            let _v_value__astichi_scoped_1 := s.second_working
            if _v_value__astichi_scoped_1 ≠ some 0 then
              let ref := (_v_value__astichi_scoped_1).getD 0
              if _p.accepts ref = false then ⟨s, none, some "refused"⟩ else
                let s := { s with accepted := s.accepted ++ [ref] }
                let s := { s with second_staged := _v_value__astichi_scoped_1 }
                ⟨s, none, none⟩
            else
              let s := { s with second_staged := _v_value__astichi_scoped_1 }
              ⟨s, none, none⟩
          else
            ⟨s, none, none⟩
      else
        let s := { s with first_staged := _v_value }
        if s.second_working ≠ none then
          let _v_value__astichi_scoped_1 := s.second_working
          if _v_value__astichi_scoped_1 ≠ some 0 then
            let ref := (_v_value__astichi_scoped_1).getD 0
            if _p.accepts ref = false then ⟨s, none, some "refused"⟩ else
              let s := { s with accepted := s.accepted ++ [ref] }
              let s := { s with second_staged := _v_value__astichi_scoped_1 }
              ⟨s, none, none⟩
          else
            let s := { s with second_staged := _v_value__astichi_scoped_1 }
            ⟨s, none, none⟩
        else
          ⟨s, none, none⟩
    else
      if s.second_working ≠ none then
        let _v_value__astichi_scoped_1 := s.second_working
        if _v_value__astichi_scoped_1 ≠ some 0 then
          let ref := (_v_value__astichi_scoped_1).getD 0
          if _p.accepts ref = false then ⟨s, none, some "refused"⟩ else
            let s := { s with accepted := s.accepted ++ [ref] }
            let s := { s with second_staged := _v_value__astichi_scoped_1 }
            ⟨s, none, none⟩
        else
          let s := { s with second_staged := _v_value__astichi_scoped_1 }
          ⟨s, none, none⟩
      else
        ⟨s, none, none⟩
  else
    if s.first_working ≠ none then
      let _v_value := s.first_working
      if _v_value ≠ some 0 then
        let ref := (_v_value).getD 0
        if _p.accepts ref = false then ⟨s, none, some "refused"⟩ else
          let s := { s with accepted := s.accepted ++ [ref] }
          let s := { s with first_staged := _v_value }
          if s.second_working ≠ none then
            let _v_value__astichi_scoped_1 := s.second_working
            if _v_value__astichi_scoped_1 ≠ some 0 then
              let ref := (_v_value__astichi_scoped_1).getD 0
              if _p.accepts ref = false then ⟨s, none, some "refused"⟩ else
                let s := { s with accepted := s.accepted ++ [ref] }
                let s := { s with second_staged := _v_value__astichi_scoped_1 }
                ⟨s, none, none⟩
            else
              let s := { s with second_staged := _v_value__astichi_scoped_1 }
              ⟨s, none, none⟩
          else
            ⟨s, none, none⟩
      else
        let s := { s with first_staged := _v_value }
        if s.second_working ≠ none then
          let _v_value__astichi_scoped_1 := s.second_working
          if _v_value__astichi_scoped_1 ≠ some 0 then
            let ref := (_v_value__astichi_scoped_1).getD 0
            if _p.accepts ref = false then ⟨s, none, some "refused"⟩ else
              let s := { s with accepted := s.accepted ++ [ref] }
              let s := { s with second_staged := _v_value__astichi_scoped_1 }
              ⟨s, none, none⟩
          else
            let s := { s with second_staged := _v_value__astichi_scoped_1 }
            ⟨s, none, none⟩
        else
          ⟨s, none, none⟩
    else
      if s.second_working ≠ none then
        let _v_value__astichi_scoped_1 := s.second_working
        if _v_value__astichi_scoped_1 ≠ some 0 then
          let ref := (_v_value__astichi_scoped_1).getD 0
          if _p.accepts ref = false then ⟨s, none, some "refused"⟩ else
            let s := { s with accepted := s.accepted ++ [ref] }
            let s := { s with second_staged := _v_value__astichi_scoped_1 }
            ⟨s, none, none⟩
        else
          let s := { s with second_staged := _v_value__astichi_scoped_1 }
          ⟨s, none, none⟩
      else
        ⟨s, none, none⟩

def state_apply_prepared_commit_tx_1_fields (_p : Inputs) (s : Store) : Result :=
  if s.audit_staged ≠ none then
    let s := { s with audit_current := s.audit_staged }
    let s := { s with audit_staged := none }
    let s := { s with audit_working := none }
    ⟨s, none, none⟩
  else
    ⟨s, none, none⟩

def state_prepare_commit_tx_1_fields (_p : Inputs) (s : Store) : Result :=
  if s.audit_working ≠ none then
    let s := { s with audit_staged := s.audit_working }
    ⟨s, none, none⟩
  else
    ⟨s, none, none⟩

def state_rollback_tx_0_fields (_p : Inputs) (s : Store) : Result :=
  let s := { s with value_staged := none }
  let s := { s with value_working := none }
  let s := { s with scratch_working := none }
  let s := { s with first_staged := none }
  let s := { s with first_working := none }
  let s := { s with second_staged := none }
  let s := { s with second_working := none }
  ⟨s, none, none⟩

def state_rollback_tx_1_fields (_p : Inputs) (s : Store) : Result :=
  let s := { s with audit_staged := none }
  let s := { s with audit_working := none }
  ⟨s, none, none⟩

def sharedValue (_p : Inputs) : Option Nat := (some (_p.defaults "shared"))

def base_read_required (_p : Inputs) (s : Store) : Result :=
  ⟨s, s.required_value, none⟩

def base_write_required (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  let s := { s with required_value := _v_value }
  ⟨s, none, none⟩

def base_read_simple (_p : Inputs) (s : Store) : Result :=
  ⟨s, s.simple_value, none⟩

def base_write_simple (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  let s := { s with simple_value := _v_value }
  ⟨s, none, none⟩

def base_read_derived (_p : Inputs) (s : Store) : Result :=
  ⟨s, s.derived_value, none⟩

def base_write_derived (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  let s := { s with derived_value := _v_value }
  ⟨s, none, none⟩

def base_read_hidden (_p : Inputs) (s : Store) : Result :=
  ⟨s, s.hidden_value, none⟩

def base_write_hidden (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  let s := { s with hidden_value := _v_value }
  ⟨s, none, none⟩

def base_read_locked (_p : Inputs) (s : Store) : Result :=
  ⟨s, s.locked_value, none⟩

def base_write_locked (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  ⟨s, none, some "AttributeError"⟩

def base_read_cached (_p : Inputs) (s : Store) : Result :=
  let _v_value := s.cached_value
  if _v_value = none then
    let s := { s with calls := s.calls ++ ["cached"] }
    let _v_value := some _p.cached
    let s := { s with cached_value := _v_value }
    ⟨s, _v_value, none⟩
  else
    ⟨s, _v_value, none⟩

def base_write_cached (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  if s.cached_value = none then
    let s := { s with cached_value := _v_value }
    ⟨s, none, none⟩
  else
    ⟨s, none, some "AttributeError"⟩

def base_read_local (_p : Inputs) (s : Store) : Result :=
  ⟨s, s.local_value, none⟩

def base_write_local (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  let s := { s with local_value := _v_value }
  ⟨s, none, none⟩

def base_read_link (_p : Inputs) (s : Store) : Result :=
  ⟨s, s.link_value, none⟩

def base_write_link (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  let s := { s with link_value := _v_value }
  ⟨s, none, none⟩

def general_read_value (_p : Inputs) (s : Store) : Result :=
  if s.value_working ≠ none then
    ⟨s, s.value_working, none⟩
  else
    ⟨s, s.value_current, none⟩

def general_write_value (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
    if s.value_working ≠ none then
      let _v_current := s.value_working
      let _v_next_value := _v_value
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with value_working := _v_next_value }
          ⟨s, none, none⟩
    else
      let _v_current := s.value_current
      let _v_next_value := _v_value
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with value_working := _v_next_value }
          ⟨s, none, none⟩

def general_read_audit (_p : Inputs) (s : Store) : Result :=
  if s.audit_working ≠ none then
    ⟨s, s.audit_working, none⟩
  else
    ⟨s, s.audit_current, none⟩

def general_write_audit (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  if _p.active 1 = false then ⟨s, none, some "RuntimeError"⟩ else
    if s.audit_working ≠ none then
      let _v_current := s.audit_working
      let _v_next_value := _v_value
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active 1 = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with audit_working := _v_next_value }
          ⟨s, none, none⟩
    else
      let _v_current := s.audit_current
      let _v_next_value := _v_value
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active 1 = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with audit_working := _v_next_value }
          ⟨s, none, none⟩

def general_read_scratch (_p : Inputs) (s : Store) : Result :=
  if s.scratch_working ≠ none then
    ⟨s, s.scratch_working, none⟩
  else
    let _v_tx_key := 0
    if _p.active _v_tx_key = false then
      ⟨s, s.scratch_current, none⟩
    else
      if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
        let s := { s with scratch_working := s.scratch_current }
        ⟨s, s.scratch_working, none⟩

def general_write_scratch (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
    let s := { s with scratch_working := _v_value }
    ⟨s, none, none⟩

def general_read_first (_p : Inputs) (s : Store) : Result :=
  if s.first_working ≠ none then
    ⟨s, s.first_working, none⟩
  else
    ⟨s, s.first_current, none⟩

def general_write_first (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
    let _v_next_value := _v_value
    if s.first_working ≠ none then
      let _v_current := s.first_working
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with first_working := _v_next_value }
          ⟨s, none, none⟩
    else
      let _v_current := s.first_current
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with first_working := _v_next_value }
          ⟨s, none, none⟩

def general_read_second (_p : Inputs) (s : Store) : Result :=
  if s.second_working ≠ none then
    ⟨s, s.second_working, none⟩
  else
    ⟨s, s.second_current, none⟩

def general_write_second (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
    let _v_next_value := _v_value
    if s.second_working ≠ none then
      let _v_current := s.second_working
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with second_working := _v_next_value }
          ⟨s, none, none⟩
    else
      let _v_current := s.second_current
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with second_working := _v_next_value }
          ⟨s, none, none⟩

def parameters : List String := ["required", "simple", "derived", "locked", "cached", "value", "audit", "scratch", "link", "first", "second"]
def construct (_p : Inputs) : Result :=
  let s : Store := {}
  let _v_required := some _p.required
  let _v_simple := ((_p.supplied "simple").orElse fun _ => (some (_p.defaults "simple")))
  let _v_derived := (_p.supplied "derived")
  let _v_locked := ((_p.supplied "locked").orElse fun _ => (some (_p.defaults "locked")))
  let _v_cached := (_p.supplied "cached")
  let _v_value := ((_p.supplied "value").orElse fun _ => (some (_p.defaults "value")))
  let _v_audit := ((_p.supplied "audit").orElse fun _ => (some (_p.defaults "audit")))
  let _v_scratch := ((_p.supplied "scratch").orElse fun _ => (some (_p.defaults "scratch")))
  let _v_link := ((_p.supplied "link").orElse fun _ => (some (_p.defaults "link")))
  let _v_first := ((_p.supplied "first").orElse fun _ => (some (_p.defaults "first")))
  let _v_second := ((_p.supplied "second").orElse fun _ => (some (_p.defaults "second")))
  let s := { s with required_value := _v_required }
  let s := { s with simple_value := _v_simple }
  let s := { s with locked_value := _v_locked }
  if _v_cached = none then
    let s := { s with cached_value := none }
    let s := { s with local_value := (some (_p.defaults "local")) }
    let s := { s with value_current := _v_value }
    let s := { s with value_working := none }
    let s := { s with value_staged := none }
    let s := { s with audit_current := _v_audit }
    let s := { s with audit_working := none }
    let s := { s with audit_staged := none }
    let s := { s with scratch_current := _v_scratch }
    let s := { s with scratch_working := none }
    let _v_value := _v_link
    let s := { s with link_value := _v_value }
    let _v_value__astichi_scoped_1 := _v_first
    let s := { s with first_current := _v_value__astichi_scoped_1 }
    let s := { s with first_working := none }
    let s := { s with first_staged := none }
    let _v_value__astichi_scoped_2 := _v_second
    let s := { s with second_current := _v_value__astichi_scoped_2 }
    let s := { s with second_working := none }
    let s := { s with second_staged := none }
    let s := { s with calls := s.calls ++ ["seed"] }
    let _v_seed := some _p.seed
    if _v_derived = none then
      let s := { s with calls := s.calls ++ ["derived"] }
      let _v_derived := some (_p.derive (_v_seed) (sharedValue _p))
      let s := { s with derived_value := _v_derived }
      let s := { s with calls := s.calls ++ ["hidden"] }
      let _v_hidden := some (_p.hide (_v_seed))
      let s := { s with hidden_value := _v_hidden }
      ⟨s, none, none⟩
    else
      let s := { s with derived_value := _v_derived }
      let s := { s with calls := s.calls ++ ["hidden"] }
      let _v_hidden := some (_p.hide (_v_seed))
      let s := { s with hidden_value := _v_hidden }
      ⟨s, none, none⟩
  else
    let s := { s with cached_value := _v_cached }
    let s := { s with local_value := (some (_p.defaults "local")) }
    let s := { s with value_current := _v_value }
    let s := { s with value_working := none }
    let s := { s with value_staged := none }
    let s := { s with audit_current := _v_audit }
    let s := { s with audit_working := none }
    let s := { s with audit_staged := none }
    let s := { s with scratch_current := _v_scratch }
    let s := { s with scratch_working := none }
    let _v_value := _v_link
    let s := { s with link_value := _v_value }
    let _v_value__astichi_scoped_1 := _v_first
    let s := { s with first_current := _v_value__astichi_scoped_1 }
    let s := { s with first_working := none }
    let s := { s with first_staged := none }
    let _v_value__astichi_scoped_2 := _v_second
    let s := { s with second_current := _v_value__astichi_scoped_2 }
    let s := { s with second_working := none }
    let s := { s with second_staged := none }
    let s := { s with calls := s.calls ++ ["seed"] }
    let _v_seed := some _p.seed
    if _v_derived = none then
      let s := { s with calls := s.calls ++ ["derived"] }
      let _v_derived := some (_p.derive (_v_seed) (sharedValue _p))
      let s := { s with derived_value := _v_derived }
      let s := { s with calls := s.calls ++ ["hidden"] }
      let _v_hidden := some (_p.hide (_v_seed))
      let s := { s with hidden_value := _v_hidden }
      ⟨s, none, none⟩
    else
      let s := { s with derived_value := _v_derived }
      let s := { s with calls := s.calls ++ ["hidden"] }
      let _v_hidden := some (_p.hide (_v_seed))
      let s := { s with hidden_value := _v_hidden }
      ⟨s, none, none⟩

def current_read_value (_p : Inputs) (s : Store) : Result :=
  ⟨s, s.value_current, none⟩

def current_write_value (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  ⟨s, none, some "AttributeError"⟩

def current_read_audit (_p : Inputs) (s : Store) : Result :=
  ⟨s, s.audit_current, none⟩

def current_write_audit (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  ⟨s, none, some "AttributeError"⟩

def current_read_scratch (_p : Inputs) (s : Store) : Result :=
  ⟨s, s.scratch_current, none⟩

def current_read_first (_p : Inputs) (s : Store) : Result :=
  ⟨s, s.first_current, none⟩

def current_write_first (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  ⟨s, none, some "AttributeError"⟩

def current_read_second (_p : Inputs) (s : Store) : Result :=
  ⟨s, s.second_current, none⟩

def current_write_second (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  ⟨s, none, some "AttributeError"⟩

def working_read_value (_p : Inputs) (s : Store) : Result :=
  if s.value_working ≠ none then
    ⟨s, s.value_working, none⟩
  else
    ⟨s, s.value_current, none⟩

def working_write_value (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
    if s.value_working ≠ none then
      let _v_current := s.value_working
      let _v_next_value := _v_value
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with value_working := _v_next_value }
          ⟨s, none, none⟩
    else
      let _v_current := s.value_current
      let _v_next_value := _v_value
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with value_working := _v_next_value }
          ⟨s, none, none⟩

def working_read_audit (_p : Inputs) (s : Store) : Result :=
  if s.audit_working ≠ none then
    ⟨s, s.audit_working, none⟩
  else
    ⟨s, s.audit_current, none⟩

def working_write_audit (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  if _p.active 1 = false then ⟨s, none, some "RuntimeError"⟩ else
    if s.audit_working ≠ none then
      let _v_current := s.audit_working
      let _v_next_value := _v_value
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active 1 = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with audit_working := _v_next_value }
          ⟨s, none, none⟩
    else
      let _v_current := s.audit_current
      let _v_next_value := _v_value
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active 1 = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with audit_working := _v_next_value }
          ⟨s, none, none⟩

def working_read_scratch (_p : Inputs) (s : Store) : Result :=
  if s.scratch_working ≠ none then
    ⟨s, s.scratch_working, none⟩
  else
    let _v_tx_key := 0
    if _p.active _v_tx_key = false then
      ⟨s, s.scratch_current, none⟩
    else
      if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
        let s := { s with scratch_working := s.scratch_current }
        ⟨s, s.scratch_working, none⟩

def working_write_scratch (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
    let s := { s with scratch_working := _v_value }
    ⟨s, none, none⟩

def working_read_first (_p : Inputs) (s : Store) : Result :=
  if s.first_working ≠ none then
    ⟨s, s.first_working, none⟩
  else
    ⟨s, s.first_current, none⟩

def working_write_first (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
    let _v_next_value := _v_value
    if s.first_working ≠ none then
      let _v_current := s.first_working
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with first_working := _v_next_value }
          ⟨s, none, none⟩
    else
      let _v_current := s.first_current
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with first_working := _v_next_value }
          ⟨s, none, none⟩

def working_read_second (_p : Inputs) (s : Store) : Result :=
  if s.second_working ≠ none then
    ⟨s, s.second_working, none⟩
  else
    ⟨s, s.second_current, none⟩

def working_write_second (_p : Inputs) (s : Store) (_v_value : Option Nat) : Result :=
  if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
    let _v_next_value := _v_value
    if s.second_working ≠ none then
      let _v_current := s.second_working
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with second_working := _v_next_value }
          ⟨s, none, none⟩
    else
      let _v_current := s.second_current
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active 0 = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with second_working := _v_next_value }
          ⟨s, none, none⟩

def finalizeBinding (b : Reference) : Reference :=
  if b.closed = false then
    let b := { b with closed := true }
    let b := { b with observed := b.observed ++ [b.closed] }
    b
  else
    b

def releaseBinding (b : Reference) : Reference :=
  if b.holders ≤ 0 then
    { b with rejected := true }
  else
    let b := { b with holders := b.holders - 1 }
    if b.holders = 0 then
      if b.closed = true then
        { b with rejected := true }
      else
        let b := { b with closed := true }
        let b := { b with observed := b.observed ++ [b.closed] }
        b
    else
      b

theorem coverage : transactional fields = resolve keys indexed ∧
    keys = ["default_transaction", "audit"] ∧
    (indexed.map Prod.fst).Nodup := by decide

theorem everyDeclaration (decl : List Row) (entries : List Index) (ks : List String)
    (complete : transactional decl = resolve ks entries)
    (d : Row) (member : d ∈ transactional decl) :
    ∃ e ∈ entries, (e.1, e.2.1, ks[e.2.2]?) = d := by
  rw [complete] at member
  exact List.mem_map.mp member

#print axioms coverage
#print axioms everyDeclaration

theorem rollbackDefault (p : Inputs) (s : Store) :
    state_rollback_tx_0_fields p s =
      ⟨{s with
         value_working := none, value_staged := none, scratch_working := none,
         first_working := none, first_staged := none, second_working := none,
         second_staged := none}, none, none⟩ := rfl

theorem rollbackAudit (p : Inputs) (s : Store) :
    state_rollback_tx_1_fields p s =
      ⟨{s with audit_working := none, audit_staged := none}, none, none⟩ := rfl

-- The publication phase runs after successful preparation.
theorem commitDefault (p : Inputs) (s : Store) (v a b : Option Nat) :
    let ready := {s with
      value_working := v, value_staged := v
      first_working := a, first_staged := a
      second_working := b, second_staged := b}
    state_apply_prepared_commit_tx_0_fields p ready =
      ⟨{s with
         value_current := v.orElse (fun _ => s.value_current)
         first_current := a.orElse (fun _ => s.first_current)
         second_current := b.orElse (fun _ => s.second_current)
         value_working := none, value_staged := none, scratch_working := none
         first_working := none, first_staged := none
         second_working := none, second_staged := none}, none, none⟩ := by
  cases v <;> cases a <;> cases b <;> rfl

theorem commitAudit (p : Inputs) (s : Store) (v : Option Nat) :
    let fresh := {s with audit_working := v, audit_staged := none}
    state_apply_prepared_commit_tx_1_fields p (state_prepare_commit_tx_1_fields p fresh).store =
      ⟨{s with
         audit_current := v.orElse (fun _ => s.audit_current)
         audit_working := none, audit_staged := none}, none, none⟩ := by
  cases v <;> rfl

-- The first callback succeeds, the second refuses. Only local slots roll back.
theorem laterRefusal (p : Inputs) (s : Store) (a b : Nat)
    (first : s.first_working = some (a+1)) (second : s.second_working = some (b+1))
    (yes : p.accepts (a+1) = true) (no : p.accepts (b+1) = false) :
    let attempt := state_prepare_commit_tx_0_fields p s
    attempt.fault = some "refused" ∧
    state_rollback_tx_0_fields p attempt.store =
      state_rollback_tx_0_fields p {s with accepted := s.accepted ++ [a+1]} := by
  cases w : s.value_working <;>
    simp [state_prepare_commit_tx_0_fields, state_rollback_tx_0_fields,
          w, first, second, yes, no]

#print axioms rollbackDefault
#print axioms rollbackAudit
#print axioms commitDefault
#print axioms commitAudit
#print axioms laterRefusal

def acceptedIds : Option Nat → List Nat
  | some (n+1) => [n+1]
  | _ => []

theorem prepareDefault (p : Inputs) (s : Store) (v a b : Option Nat) :
    let fresh := {s with
      value_working := v, value_staged := none
      first_working := a, first_staged := none
      second_working := b, second_staged := none}
    state_prepare_commit_tx_0_fields {p with accepts := fun _ => true} fresh =
      ⟨{fresh with
         value_staged := v, first_staged := a, second_staged := b
         accepted := s.accepted ++ acceptedIds a ++ acceptedIds b}, none, none⟩ := by
  cases v <;> rcases a with _ | (_ | a) <;> rcases b with _ | (_ | b) <;>
    simp only [acceptedIds, List.append_nil] <;> rfl

#print axioms prepareDefault

-- Supplied arguments, default values, and total factory functions are arbitrary.
theorem constructorSurface : parameters =
    ["required", "simple", "derived", "locked", "cached", "value",
     "audit", "scratch", "link", "first", "second"] := rfl

theorem overrideFactory (p : Inputs) (given : Nat) (supplied : p.supplied "derived" = some given) :
    (construct p).store.derived_value = some given ∧
    (construct p).store.calls = ["seed","hidden"] := by
  by_cases h : p.supplied "cached" = none <;> simp [construct, supplied, h]

theorem hiddenProvider (p : Inputs) (missing : p.supplied "derived" = none) :
    let s := (construct p).store
    s.calls = ["seed","derived","hidden"] ∧
    s.derived_value = some (p.derive (some p.seed) (some (p.defaults "shared"))) ∧
    s.hidden_value = some (p.hide (some p.seed)) := by
  by_cases h : p.supplied "cached" = none <;> simp [construct, sharedValue, missing, h]

theorem initialValues (p : Inputs) :
    let s := (construct p).store
    (construct p).fault = none ∧
    s.required_value = some p.required ∧
    s.simple_value = (p.supplied "simple").orElse (fun _ => some (p.defaults "simple")) ∧
    s.local_value = some (p.defaults "local") ∧
    s.cached_value = p.supplied "cached" ∧
    s.hidden_value = some (p.hide (some p.seed)) := by
  by_cases h : p.supplied "cached" = none <;>
    by_cases d : p.supplied "derived" = none <;> simp [construct, h, d]

#print axioms constructorSurface
#print axioms overrideFactory
#print axioms hiddenProvider
#print axioms initialValues

theorem constantReference (p : Inputs) (s : Store) (v : Nat) :
    base_read_locked p s = ⟨s, s.locked_value, none⟩ ∧
    base_write_locked p s (some v) = ⟨s, none, some "AttributeError"⟩ := ⟨rfl, rfl⟩

theorem lazyTwice (p : Inputs) (s : Store) :
    let first := base_read_cached p {s with cached_value := none}
    let second := base_read_cached p first.store
    first = ⟨{s with cached_value := some p.cached, calls := s.calls ++ ["cached"]}, some p.cached, none⟩ ∧
    second = first ∧
    ∀ v, base_write_cached p second.store (some v) =
      ⟨second.store, none, some "AttributeError"⟩ := ⟨rfl, rfl, fun _ => rfl⟩

theorem lazyAssignment (p : Inputs) (s : Store) (v : Nat) :
    let first := base_write_cached p {s with cached_value := none} (some v)
    first = ⟨{s with cached_value := some v}, none, none⟩ ∧
    base_read_cached p first.store = ⟨first.store, some v, none⟩ := ⟨rfl,rfl⟩

-- Each receiver has its own storage. Aliases have the same receiver ID.
def writeLocal (p : Inputs) (heap : Nat → Store) (target v : Nat) : Nat → Store :=
  fun i => if i = target then (base_write_local p (heap i) (some v)).store else heap i

theorem instanceIsolation (p : Inputs) (heap : Nat → Store) (i j v : Nat) (distinct : j ≠ i) :
    let after := writeLocal p heap i v
    after i = {(heap i) with local_value := some v} ∧
    (base_read_local p (after i)).value = some v ∧
    after j = heap j := by
  simp [writeLocal, base_write_local, base_read_local, distinct]

theorem immediateBinding (p : Inputs) (s : Store) (v : Nat) :
    let written := base_write_link p s (some v)
    written = ⟨{s with link_value := some v}, none, none⟩ ∧
    (base_read_link p (state_rollback_tx_0_fields p written.store).store).value = some v ∧
    (state_rollback_tx_0_fields p written.store).store.first_current = s.first_current :=
  ⟨rfl, rfl, rfl⟩

theorem sharedReference (p : Inputs) (s : Store) (old proposed : Nat) :
    let before := {s with
                   first_current := some old, second_current := some old,
                   first_working := some proposed}
    let after := (state_rollback_tx_0_fields p before).store
    after.first_current = some old ∧ after.second_current = some old ∧
    after.first_working = none ∧ after.accepted = s.accepted := ⟨rfl,rfl,rfl,rfl⟩

#print axioms constantReference
#print axioms lazyTwice
#print axioms lazyAssignment
#print axioms instanceIsolation
#print axioms immediateBinding
#print axioms sharedReference

theorem noWriteWhenInactive (p : Inputs) (s : Store) (v : Nat) :
    (p.active 0 = false → general_write_value p s (some v) = ⟨s, none, some "RuntimeError"⟩) ∧
    (p.active 0 = false → working_write_value p s (some v) = ⟨s, none, some "RuntimeError"⟩) ∧
    (p.active 1 = false → general_write_audit p s (some v) = ⟨s, none, some "RuntimeError"⟩) ∧
    (p.active 1 = false → working_write_audit p s (some v) = ⟨s, none, some "RuntimeError"⟩) ∧
    (p.active 0 = false → general_write_first p s (some v) = ⟨s, none, some "RuntimeError"⟩) ∧
    (p.active 0 = false → working_write_first p s (some v) = ⟨s, none, some "RuntimeError"⟩) ∧
    (p.active 0 = false → general_write_second p s (some v) = ⟨s, none, some "RuntimeError"⟩) ∧
    (p.active 0 = false → working_write_second p s (some v) = ⟨s, none, some "RuntimeError"⟩) ∧
    (p.active 0 = false → general_write_scratch p s (some v) = ⟨s, none, some "RuntimeError"⟩) ∧
    (p.active 0 = false → working_write_scratch p s (some v) = ⟨s, none, some "RuntimeError"⟩) := by
  refine ⟨?_general_value, ?_working_value, ?_general_audit, ?_working_audit, ?_general_first, ?_working_first, ?_general_second, ?_working_second, ?_general_scratch, ?_working_scratch⟩
  · intro h
    simp [general_write_value, h]
  · intro h
    simp [working_write_value, h]
  · intro h
    simp [general_write_audit, h]
  · intro h
    simp [working_write_audit, h]
  · intro h
    simp [general_write_first, h]
  · intro h
    simp [working_write_first, h]
  · intro h
    simp [general_write_second, h]
  · intro h
    simp [working_write_second, h]
  · intro h
    simp [general_write_scratch, h]
  · intro h
    simp [working_write_scratch, h]

#print axioms noWriteWhenInactive

theorem readOnlyCurrent (p : Inputs) (s : Store) (v : Nat) :
    current_read_value p s = ⟨s, s.value_current, none⟩ ∧
    current_read_audit p s = ⟨s, s.audit_current, none⟩ ∧
    current_read_first p s = ⟨s, s.first_current, none⟩ ∧
    current_read_second p s = ⟨s, s.second_current, none⟩ ∧
    current_read_scratch p s = ⟨s, s.scratch_current, none⟩ ∧
    current_write_value p s (some v) = ⟨s, none, some "AttributeError"⟩ ∧
    current_write_audit p s (some v) = ⟨s, none, some "AttributeError"⟩ ∧
    current_write_first p s (some v) = ⟨s, none, some "AttributeError"⟩ ∧
    current_write_second p s (some v) = ⟨s, none, some "AttributeError"⟩ := ⟨rfl, rfl, rfl, rfl, rfl, rfl, rfl, rfl, rfl⟩

#print axioms readOnlyCurrent

theorem authorisedChanges (p : Inputs) (s : Store) (v : Nat) :
    (p.active 0 = true → s.value_working = none → s.value_current ≠ some v →
      general_write_value p s (some v) = ⟨{s with value_working := some v}, none, none⟩) ∧
    (p.active 0 = true → s.value_working = none → s.value_current ≠ some v →
      working_write_value p s (some v) = ⟨{s with value_working := some v}, none, none⟩) ∧
    (p.active 1 = true → s.audit_working = none → s.audit_current ≠ some v →
      general_write_audit p s (some v) = ⟨{s with audit_working := some v}, none, none⟩) ∧
    (p.active 1 = true → s.audit_working = none → s.audit_current ≠ some v →
      working_write_audit p s (some v) = ⟨{s with audit_working := some v}, none, none⟩) ∧
    (p.active 0 = true → s.first_working = none → s.first_current ≠ some v →
      general_write_first p s (some v) = ⟨{s with first_working := some v}, none, none⟩) ∧
    (p.active 0 = true → s.first_working = none → s.first_current ≠ some v →
      working_write_first p s (some v) = ⟨{s with first_working := some v}, none, none⟩) ∧
    (p.active 0 = true → s.second_working = none → s.second_current ≠ some v →
      general_write_second p s (some v) = ⟨{s with second_working := some v}, none, none⟩) ∧
    (p.active 0 = true → s.second_working = none → s.second_current ≠ some v →
      working_write_second p s (some v) = ⟨{s with second_working := some v}, none, none⟩) ∧
    (p.active 0 = true → s.scratch_working = none → s.scratch_current ≠ some v →
      general_write_scratch p s (some v) = ⟨{s with scratch_working := some v}, none, none⟩) ∧
    (p.active 0 = true → s.scratch_working = none → s.scratch_current ≠ some v →
      working_write_scratch p s (some v) = ⟨{s with scratch_working := some v}, none, none⟩) := by
  refine ⟨?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_⟩
  · intro h empty changed
    simp [general_write_value, h, empty, changed]
  · intro h empty changed
    simp [working_write_value, h, empty, changed]
  · intro h empty changed
    simp [general_write_audit, h, empty, changed]
  · intro h empty changed
    simp [working_write_audit, h, empty, changed]
  · intro h empty changed
    simp [general_write_first, h, empty, changed]
  · intro h empty changed
    simp [working_write_first, h, empty, changed]
  · intro h empty changed
    simp [general_write_second, h, empty, changed]
  · intro h empty changed
    simp [working_write_second, h, empty, changed]
  · intro h _ _
    simp [general_write_scratch, h]
  · intro h _ _
    simp [working_write_scratch, h]

#print axioms authorisedChanges

-- A callback event records which flag the hook can see, assuming it runs.
theorem closeOrder (n : Nat) (history : List Bool) :
    let closed := finalizeBinding ⟨n,false,history,false⟩
    closed = ⟨n,true,history ++ [true],false⟩ ∧
    finalizeBinding closed = closed := ⟨rfl,rfl⟩

theorem releaseShared (n : Nat) (history : List Bool) :
    releaseBinding ⟨n+2,false,history,false⟩ =
      ⟨n+1,false,history,false⟩ := rfl

theorem lastRelease (history : List Bool) :
    releaseBinding ⟨1,false,history,false⟩ =
      ⟨0,true,history ++ [true],false⟩ := rfl

theorem underflow (closed : Bool) (history : List Bool) :
    releaseBinding ⟨0,closed,history,false⟩ =
      ⟨0,closed,history,true⟩ := rfl

#print axioms closeOrder
#print axioms releaseShared
#print axioms lastRelease
#print axioms underflow

end Lifecycle
