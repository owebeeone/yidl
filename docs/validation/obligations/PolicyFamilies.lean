import Std
set_option autoImplicit false
namespace Families

-- The field and transaction identifiers are supplied at use, outside the cell.
structure Store where
  cell_current : Option Nat := none
  cell_working : Option Nat := none
  cell_staged : Option Nat := none
  cell_value : Option Nat := none
  calls : List String := []
  accepted : List Nat := []

structure Inputs where
  fallback : Nat
  seed : Nat
  cached : Nat
  thaw : Option Nat → Nat
  freeze : Option Nat → Nat
  active : Nat → Bool
  accepts : Nat → Bool

structure Result where
  store : Store
  value : Option Nat
  fault : Option String

def PlainFieldProperty.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  ⟨s, s.cell_value, none⟩

def PlainFieldProperty.write (_p : Inputs) (_group : Nat) (s : Store) (_v_value : Option Nat) : Result :=
  let _v_fallback := some _p.fallback
  let s := { s with cell_value := _v_value }
  ⟨s, none, none⟩

def LocalStoreProperty.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  ⟨s, s.cell_value, none⟩

def LocalStoreProperty.write (_p : Inputs) (_group : Nat) (s : Store) (_v_value : Option Nat) : Result :=
  let _v_fallback := some _p.fallback
  let s := { s with cell_value := _v_value }
  ⟨s, none, none⟩

def BindingFieldProperty.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  ⟨s, s.cell_value, none⟩

def BindingFieldProperty.write (_p : Inputs) (_group : Nat) (s : Store) (_v_value : Option Nat) : Result :=
  let _v_fallback := some _p.fallback
  let s := { s with cell_value := _v_value }
  ⟨s, none, none⟩

def ConstFieldProperty.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  ⟨s, s.cell_value, none⟩

def ConstFieldProperty.write (_p : Inputs) (_group : Nat) (s : Store) (_v_value : Option Nat) : Result :=
  let _v_fallback := some _p.fallback
  ⟨s, none, some "AttributeError"⟩

def StaticDefaultFactoryFieldProperty.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  let _v_value := s.cell_value
  if _v_value = none then
    let s := { s with calls := s.calls ++ ["cached"] }
    let _v_value := some _p.cached
    let s := { s with cell_value := _v_value }
    ⟨s, _v_value, none⟩
  else
    ⟨s, _v_value, none⟩

def StaticDefaultFactoryFieldProperty.write (_p : Inputs) (_group : Nat) (s : Store) (_v_value : Option Nat) : Result :=
  let _v_fallback := some _p.fallback
  if s.cell_value = none then
    let s := { s with cell_value := _v_value }
    ⟨s, none, none⟩
  else
    ⟨s, none, some "AttributeError"⟩

def StaticDefaultFieldProperty.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  let _v_value := s.cell_value
  if _v_value = none then
    let _v_value := _v_fallback
    let s := { s with cell_value := _v_value }
    ⟨s, _v_value, none⟩
  else
    ⟨s, _v_value, none⟩

def StaticDefaultFieldProperty.write (_p : Inputs) (_group : Nat) (s : Store) (_v_value : Option Nat) : Result :=
  let _v_fallback := some _p.fallback
  if s.cell_value = none then
    let s := { s with cell_value := _v_value }
    ⟨s, none, none⟩
  else
    ⟨s, none, some "AttributeError"⟩

def StaticUnsetFieldProperty.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  let _v_value := s.cell_value
  if _v_value = none then
    ⟨s, none, some "AttributeError"⟩
  else
    ⟨s, _v_value, none⟩

def StaticUnsetFieldProperty.write (_p : Inputs) (_group : Nat) (s : Store) (_v_value : Option Nat) : Result :=
  let _v_fallback := some _p.fallback
  if s.cell_value = none then
    let s := { s with cell_value := _v_value }
    ⟨s, none, none⟩
  else
    ⟨s, none, some "AttributeError"⟩

def ManagedDefaultFacadeProperty.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  if s.cell_working ≠ none then
    ⟨s, s.cell_working, none⟩
  else
    ⟨s, s.cell_current, none⟩

def ManagedDefaultFacadeProperty.write (_p : Inputs) (_group : Nat) (s : Store) (_v_value : Option Nat) : Result :=
  let _v_fallback := some _p.fallback
  if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
    if s.cell_working ≠ none then
      let _v_current := s.cell_working
      let _v_next_value := _v_value
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with cell_working := _v_next_value }
          ⟨s, none, none⟩
    else
      let _v_current := s.cell_current
      let _v_next_value := _v_value
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with cell_working := _v_next_value }
          ⟨s, none, none⟩

def ManagedWorkingFacadeProperty.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  if s.cell_working ≠ none then
    ⟨s, s.cell_working, none⟩
  else
    ⟨s, s.cell_current, none⟩

def ManagedWorkingFacadeProperty.write (_p : Inputs) (_group : Nat) (s : Store) (_v_value : Option Nat) : Result :=
  let _v_fallback := some _p.fallback
  if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
    if s.cell_working ≠ none then
      let _v_current := s.cell_working
      let _v_next_value := _v_value
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with cell_working := _v_next_value }
          ⟨s, none, none⟩
    else
      let _v_current := s.cell_current
      let _v_next_value := _v_value
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with cell_working := _v_next_value }
          ⟨s, none, none⟩

def ManagedThawWorkingFacadeProperty.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  if s.cell_working ≠ none then
    ⟨s, s.cell_working, none⟩
  else
    let _v_tx_key := _group
    if _p.active _v_tx_key = false then
      ⟨s, s.cell_current, none⟩
    else
      if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
        let _v_next_value := (some (_p.thaw (s.cell_current)))
        let s := { s with cell_working := _v_next_value }
        ⟨s, _v_next_value, none⟩

def ManagedThawWorkingFacadeProperty.write (_p : Inputs) (_group : Nat) (s : Store) (_v_value : Option Nat) : Result :=
  let _v_fallback := some _p.fallback
  if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
    if s.cell_working ≠ none then
      let _v_current := s.cell_working
      let _v_next_value := _v_value
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with cell_working := _v_next_value }
          ⟨s, none, none⟩
    else
      let _v_current := (some (_p.thaw (s.cell_current)))
      let _v_next_value := _v_value
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with cell_working := _v_next_value }
          ⟨s, none, none⟩

def ManagedOptionalThawWorkingFacadeProperty.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  if s.cell_working ≠ none then
    ⟨s, s.cell_working, none⟩
  else
    let _v_tx_key := _group
    if _p.active _v_tx_key = false then
      ⟨s, s.cell_current, none⟩
    else
      if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
        let _v_current_value := s.cell_current
        let _v_next_value := (if _v_current_value = some 0 then (some 0) else (some (_p.thaw (_v_current_value))))
        let s := { s with cell_working := _v_next_value }
        ⟨s, _v_next_value, none⟩

def ManagedOptionalThawWorkingFacadeProperty.write (_p : Inputs) (_group : Nat) (s : Store) (_v_value : Option Nat) : Result :=
  let _v_fallback := some _p.fallback
  if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
    if s.cell_working ≠ none then
      let _v_current := s.cell_working
      let _v_next_value := _v_value
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with cell_working := _v_next_value }
          ⟨s, none, none⟩
    else
      if s.cell_current = some 0 then
        let _v_current := (some 0)
        let _v_next_value := _v_value
        if _v_current = _v_next_value then
          ⟨s, none, none⟩
        else
          if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
            let s := { s with cell_working := _v_next_value }
            ⟨s, none, none⟩
      else
        let _v_current := (some (_p.thaw (s.cell_current)))
        let _v_next_value := _v_value
        if _v_current = _v_next_value then
          ⟨s, none, none⟩
        else
          if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
            let s := { s with cell_working := _v_next_value }
            ⟨s, none, none⟩

def ManagedCurrentFacadeProperty.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  ⟨s, s.cell_current, none⟩

def ManagedCurrentFacadeProperty.write (_p : Inputs) (_group : Nat) (s : Store) (_v_value : Option Nat) : Result :=
  let _v_fallback := some _p.fallback
  ⟨s, none, some "AttributeError"⟩

def OwnedDefaultFacadeProperty.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  if s.cell_working ≠ none then
    ⟨s, s.cell_working, none⟩
  else
    ⟨s, s.cell_current, none⟩

def OwnedDefaultFacadeProperty.write (_p : Inputs) (_group : Nat) (s : Store) (_v_value : Option Nat) : Result :=
  let _v_fallback := some _p.fallback
  if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
    let _v_next_value := _v_value
    if s.cell_working ≠ none then
      let _v_current := s.cell_working
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with cell_working := _v_next_value }
          ⟨s, none, none⟩
    else
      let _v_current := s.cell_current
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with cell_working := _v_next_value }
          ⟨s, none, none⟩

def OwnedWorkingFacadeProperty.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  if s.cell_working ≠ none then
    ⟨s, s.cell_working, none⟩
  else
    ⟨s, s.cell_current, none⟩

def OwnedWorkingFacadeProperty.write (_p : Inputs) (_group : Nat) (s : Store) (_v_value : Option Nat) : Result :=
  let _v_fallback := some _p.fallback
  if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
    let _v_next_value := _v_value
    if s.cell_working ≠ none then
      let _v_current := s.cell_working
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with cell_working := _v_next_value }
          ⟨s, none, none⟩
    else
      let _v_current := s.cell_current
      if _v_current = _v_next_value then
        ⟨s, none, none⟩
      else
        if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
          let s := { s with cell_working := _v_next_value }
          ⟨s, none, none⟩

def OwnedCurrentFacadeProperty.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  ⟨s, s.cell_current, none⟩

def OwnedCurrentFacadeProperty.write (_p : Inputs) (_group : Nat) (s : Store) (_v_value : Option Nat) : Result :=
  let _v_fallback := some _p.fallback
  ⟨s, none, some "AttributeError"⟩

def TransientDefaultFacadeProperty.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  if s.cell_working ≠ none then
    ⟨s, s.cell_working, none⟩
  else
    let _v_tx_key := _group
    if _p.active _v_tx_key = false then
      ⟨s, s.cell_current, none⟩
    else
      if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
        let s := { s with cell_working := s.cell_current }
        ⟨s, s.cell_working, none⟩

def TransientDefaultFacadeProperty.write (_p : Inputs) (_group : Nat) (s : Store) (_v_value : Option Nat) : Result :=
  let _v_fallback := some _p.fallback
  if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
    let s := { s with cell_working := _v_value }
    ⟨s, none, none⟩

def TransientWorkingFacadeProperty.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  if s.cell_working ≠ none then
    ⟨s, s.cell_working, none⟩
  else
    let _v_tx_key := _group
    if _p.active _v_tx_key = false then
      ⟨s, s.cell_current, none⟩
    else
      if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
        let s := { s with cell_working := s.cell_current }
        ⟨s, s.cell_working, none⟩

def TransientWorkingFacadeProperty.write (_p : Inputs) (_group : Nat) (s : Store) (_v_value : Option Nat) : Result :=
  let _v_fallback := some _p.fallback
  if _p.active _group = false then ⟨s, none, some "RuntimeError"⟩ else
    let s := { s with cell_working := _v_value }
    ⟨s, none, none⟩

def TransientCurrentPropertyContribution.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  ⟨s, s.cell_current, none⟩

def ManagedPlainPrepareCommit (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  if s.cell_working ≠ none then
    let s := { s with cell_staged := s.cell_working }
    ⟨s, none, none⟩
  else
    ⟨s, none, none⟩

def ManagedFreezePrepareCommit (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  if s.cell_working ≠ none then
    let s := { s with cell_staged := (some (_p.freeze (s.cell_working))) }
    ⟨s, none, none⟩
  else
    ⟨s, none, none⟩

def ManagedOptionalFreezePrepareCommit (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  if s.cell_working ≠ none then
    let s := { s with cell_staged := (if s.cell_working = some 0 then (some 0) else (some (_p.freeze (s.cell_working)))) }
    ⟨s, none, none⟩
  else
    ⟨s, none, none⟩

def ManagedApplyPreparedCommit (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  if s.cell_staged ≠ none then
    let s := { s with cell_current := s.cell_staged }
    let s := { s with cell_staged := none }
    let s := { s with cell_working := none }
    ⟨s, none, none⟩
  else
    ⟨s, none, none⟩

def ManagedRollback (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let s := { s with cell_staged := none }
  let s := { s with cell_working := none }
  ⟨s, none, none⟩

def OwnedPrepareCommit (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  if s.cell_working ≠ none then
    let _v_value := s.cell_working
    if _v_value ≠ some 0 then
      let ref := (_v_value).getD 0
      if _p.accepts ref = false then ⟨s, none, some "refused"⟩ else
        let s := { s with accepted := s.accepted ++ [ref] }
        let s := { s with cell_staged := _v_value }
        ⟨s, none, none⟩
    else
      let s := { s with cell_staged := _v_value }
      ⟨s, none, none⟩
  else
    ⟨s, none, none⟩

def OwnedApplyPreparedCommit (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  if s.cell_staged ≠ none then
    let s := { s with cell_current := s.cell_staged }
    let s := { s with cell_staged := none }
    let s := { s with cell_working := none }
    ⟨s, none, none⟩
  else
    ⟨s, none, none⟩

def OwnedRollback (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let s := { s with cell_staged := none }
  let s := { s with cell_working := none }
  ⟨s, none, none⟩

def TransientApplyPreparedCommit (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let s := { s with cell_working := none }
  ⟨s, none, none⟩

def TransientRollback (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let s := { s with cell_working := none }
  ⟨s, none, none⟩

def StoredDefaultFactoryEvalInitContribution (_p : Inputs) (_group : Nat) (s : Store) (_v_cell _v_fallback : Option Nat) : Result :=
  if _v_cell = none then
    let s := { s with calls := s.calls ++ ["seed"] }
    let _v_cell := some _p.seed
    let s := { s with cell_value := _v_cell }
    ⟨s, none, none⟩
  else
    let s := { s with cell_value := _v_cell }
    ⟨s, none, none⟩

def StoredDefaultFactoryEvalNoInitContribution (_p : Inputs) (_group : Nat) (s : Store) (_v_cell _v_fallback : Option Nat) : Result :=
  let s := { s with calls := s.calls ++ ["seed"] }
  let _v_cell := some _p.seed
  let s := { s with cell_value := _v_cell }
  ⟨s, none, none⟩

def LocalStoreDefaultInitAssignment (_p : Inputs) (_group : Nat) (s : Store) (_v_cell _v_fallback : Option Nat) : Result :=
  let s := { s with cell_value := _v_fallback }
  ⟨s, none, none⟩

def LocalStoreNoneInitAssignment (_p : Inputs) (_group : Nat) (s : Store) (_v_cell _v_fallback : Option Nat) : Result :=
  let s := { s with cell_value := (some 0) }
  ⟨s, none, none⟩

def PlainInitAssignment (_p : Inputs) (_group : Nat) (s : Store) (_v_cell _v_fallback : Option Nat) : Result :=
  let s := { s with cell_value := _v_cell }
  ⟨s, none, none⟩

def PlainDefaultAssignment (_p : Inputs) (_group : Nat) (s : Store) (_v_cell _v_fallback : Option Nat) : Result :=
  let s := { s with cell_value := _v_fallback }
  ⟨s, none, none⟩

def InitVarDefaultFactoryEvalInitContribution (_p : Inputs) (_group : Nat) (s : Store) (_v_cell _v_fallback : Option Nat) : Result :=
  if _v_cell = none then
    let s := { s with calls := s.calls ++ ["seed"] }
    let _v_cell := some _p.seed
    ⟨s, _v_cell, none⟩
  else
    ⟨s, _v_cell, none⟩

def InitVarDefaultFactoryEvalNoInitContribution (_p : Inputs) (_group : Nat) (s : Store) (_v_cell _v_fallback : Option Nat) : Result :=
  let s := { s with calls := s.calls ++ ["seed"] }
  let _v_cell := some _p.seed
  ⟨s, _v_cell, none⟩

def InitVarLocalDefault (_p : Inputs) (_group : Nat) (s : Store) (_v_cell _v_fallback : Option Nat) : Result :=
  let _v_cell := _v_fallback
  ⟨s, _v_cell, none⟩

def ClassVarDefault (_p : Inputs) (_group : Nat) (s : Store) (_v_cell _v_fallback : Option Nat) : Result :=
  let _v_cell := _v_fallback
  ⟨s, _v_cell, none⟩

def MutableLazy.read (_p : Inputs) (_group : Nat) (s : Store) : Result :=
  let _v_fallback := some _p.fallback
  let _v_value := s.cell_value
  if _v_value = none then
    let _v_value := _v_fallback
    let s := { s with cell_value := _v_value }
    ⟨s, _v_value, none⟩
  else
    ⟨s, _v_value, none⟩

def MutableLazy.write (_p : Inputs) (_group : Nat) (s : Store) (_v_value : Option Nat) : Result :=
  let _v_fallback := some _p.fallback
  let s := { s with cell_value := _v_value }
  ⟨s, none, none⟩

variable (p : Inputs) (i : Nat) (s : Store) (v : Nat)

theorem plainStorage :
    let expected : Result := ⟨{s with cell_value := some v}, none, none⟩
    PlainFieldProperty.write p i s (some v) = expected ∧
    BindingFieldProperty.write p i s (some v) = expected ∧
    LocalStoreProperty.write p i s (some v) = expected ∧
    PlainFieldProperty.read p i expected.store = ⟨expected.store, some v, none⟩ ∧
    BindingFieldProperty.read p i expected.store = ⟨expected.store, some v, none⟩ ∧
    LocalStoreProperty.read p i expected.store = ⟨expected.store, some v, none⟩ :=
  ⟨rfl,rfl,rfl,rfl,rfl,rfl⟩

theorem immutable :
    ConstFieldProperty.write p i s (some v) = ⟨s, none, some "AttributeError"⟩ ∧
    ConstFieldProperty.read p i s = ⟨s,s.cell_value,none⟩ :=
  ⟨rfl,rfl⟩

theorem lazyPolicy :
    let fresh := {s with cell_value := none}
    let first := StaticDefaultFactoryFieldProperty.read p i fresh
    first = ⟨{s with cell_value := some p.cached, calls := s.calls ++ ["cached"]}, some p.cached, none⟩ ∧
    StaticDefaultFactoryFieldProperty.read p i first.store = first ∧
    StaticDefaultFactoryFieldProperty.write p i first.store (some v) =
        ⟨first.store,none,some "AttributeError"⟩ ∧
    StaticDefaultFieldProperty.read p i fresh =
        ⟨{s with cell_value := some p.fallback}, some p.fallback, none⟩ ∧
    StaticUnsetFieldProperty.read p i fresh = ⟨fresh, none, some "AttributeError"⟩ ∧
    MutableLazy.write p i s (some v) = ⟨{s with cell_value := some v},none,none⟩ :=
  ⟨rfl,rfl,rfl,rfl,rfl,rfl⟩

#print axioms plainStorage
#print axioms immutable
#print axioms lazyPolicy

theorem override (defaultValue : Option Nat) :
    StoredDefaultFactoryEvalInitContribution p i s (some v) defaultValue =
      ⟨{s with cell_value := some v},none,none⟩ ∧
    InitVarDefaultFactoryEvalInitContribution p i s (some v) defaultValue =
      ⟨s,some v,none⟩ ∧
    PlainInitAssignment p i s (some v) defaultValue =
      ⟨{s with cell_value := some v},none,none⟩ := ⟨rfl,rfl,rfl⟩

theorem hiddenSeed (arg defaultValue : Option Nat) :
    let called := {s with calls := s.calls ++ ["seed"]}
    let hidden : Result := ⟨called,some p.seed,none⟩
    let stored : Result := ⟨{called with cell_value := some p.seed},none,none⟩
    InitVarDefaultFactoryEvalNoInitContribution p i s arg defaultValue = hidden ∧
    InitVarDefaultFactoryEvalInitContribution p i s none defaultValue = hidden ∧
    StoredDefaultFactoryEvalNoInitContribution p i s arg defaultValue = stored ∧
    StoredDefaultFactoryEvalInitContribution p i s none defaultValue = stored :=
  ⟨rfl,rfl,rfl,rfl⟩

theorem sharedDefault (arg : Option Nat) :
    let d := some p.fallback
    ClassVarDefault p i s arg d = ⟨s,d,none⟩ ∧
    InitVarLocalDefault p i s arg d = ⟨s,d,none⟩ ∧
    LocalStoreDefaultInitAssignment p i s arg d = ⟨{s with cell_value := d},none,none⟩ ∧
    PlainDefaultAssignment p i s arg d = ⟨{s with cell_value := d},none,none⟩ :=
  ⟨rfl,rfl,rfl,rfl⟩

#print axioms override
#print axioms hiddenSeed
#print axioms sharedDefault

theorem transactionAccess (inactive : p.active i = false) :
    let blocked : Result := ⟨s,none,some "RuntimeError"⟩
    ManagedDefaultFacadeProperty.write p i s (some v) = blocked ∧
    ManagedWorkingFacadeProperty.write p i s (some v) = blocked ∧
    OwnedDefaultFacadeProperty.write p i s (some v) = blocked ∧
    OwnedWorkingFacadeProperty.write p i s (some v) = blocked ∧
    TransientDefaultFacadeProperty.write p i s (some v) = blocked ∧
    TransientWorkingFacadeProperty.write p i s (some v) = blocked := by
  simp [ManagedDefaultFacadeProperty.write, ManagedWorkingFacadeProperty.write,
        OwnedDefaultFacadeProperty.write, OwnedWorkingFacadeProperty.write,
        TransientDefaultFacadeProperty.write, TransientWorkingFacadeProperty.write, inactive]

theorem permitted (active : p.active i = true) (w : Option Nat)
    (changed : w.orElse (fun _ => s.cell_current) ≠ some v) :
    let before := {s with cell_working := w}
    let edited : Result := ⟨{s with cell_working := some v},none,none⟩
    ManagedDefaultFacadeProperty.write p i before (some v) = edited ∧
    ManagedWorkingFacadeProperty.write p i before (some v) = edited ∧
    OwnedDefaultFacadeProperty.write p i before (some v) = edited ∧
    OwnedWorkingFacadeProperty.write p i before (some v) = edited ∧
    TransientDefaultFacadeProperty.write p i before (some v) = edited ∧
    TransientWorkingFacadeProperty.write p i before (some v) = edited := by
  cases w <;> simp [Option.orElse] at changed <;>
    simp [ManagedDefaultFacadeProperty.write, ManagedWorkingFacadeProperty.write,
          OwnedDefaultFacadeProperty.write, OwnedWorkingFacadeProperty.write,
          TransientDefaultFacadeProperty.write, TransientWorkingFacadeProperty.write, active, changed]

theorem committedView :
    let blocked : Result := ⟨s, none, some "AttributeError"⟩
    ManagedCurrentFacadeProperty.write p i s (some v) = blocked ∧
    OwnedCurrentFacadeProperty.write p i s (some v) = blocked ∧
    ManagedCurrentFacadeProperty.read p i s = ⟨s,s.cell_current,none⟩ ∧
    OwnedCurrentFacadeProperty.read p i s = ⟨s,s.cell_current,none⟩ ∧
    TransientCurrentPropertyContribution.read p i s = ⟨s,s.cell_current,none⟩ :=
  ⟨rfl,rfl,rfl,rfl,rfl⟩

theorem visibleValue (w : Option Nat) :
    let before := {s with cell_working := w}
    let visible : Result := ⟨before,w.orElse (fun _ => s.cell_current),none⟩
    ManagedDefaultFacadeProperty.read p i before = visible ∧
    ManagedWorkingFacadeProperty.read p i before = visible ∧
    OwnedDefaultFacadeProperty.read p i before = visible ∧
    OwnedWorkingFacadeProperty.read p i before = visible := by
  cases w <;> exact ⟨rfl,rfl,rfl,rfl⟩

theorem transientRead (active : p.active i = true) :
    let before := {s with cell_working := none}
    let marked : Result := ⟨{s with cell_working := s.cell_current},s.cell_current,none⟩
    TransientDefaultFacadeProperty.read p i before = marked ∧
    TransientWorkingFacadeProperty.read p i before = marked := by
  simp [TransientDefaultFacadeProperty.read, TransientWorkingFacadeProperty.read, active]

#print axioms transactionAccess
#print axioms permitted
#print axioms committedView
#print axioms visibleValue
#print axioms transientRead

def clear (before : Store) : Store :=
  {before with cell_working := none, cell_staged := none}

theorem rollback :
    ManagedRollback p i s = ⟨clear s,none,none⟩ ∧
    OwnedRollback p i s = ⟨clear s,none,none⟩ ∧
    TransientRollback p i s = ⟨{s with cell_working := none},none,none⟩ ∧
    TransientApplyPreparedCommit p i s = TransientRollback p i s :=
  ⟨rfl,rfl,rfl,rfl⟩

def publish (before : Store) (w : Option Nat) : Store :=
  {clear before with cell_current := w.orElse (fun _ => before.cell_current)}

def callbacks : Option Nat → List Nat
  | some (n+1) => [n+1]
  | _ => []

theorem success (w : Option Nat) :
    let clean := {s with cell_working := w, cell_staged := none}
    let managed := ManagedPlainPrepareCommit p i clean
    let owned := OwnedPrepareCommit {p with accepts := fun _ => true} i clean
    managed.fault = none ∧ owned.fault = none ∧
    ManagedApplyPreparedCommit p i managed.store = ⟨publish s w,none,none⟩ ∧
    OwnedApplyPreparedCommit p i owned.store =
      ⟨{publish s w with accepted := s.accepted ++ callbacks w},none,none⟩ := by
  rcases w with _ | (_ | n) <;>
    simp only [callbacks, List.append_nil] <;> exact ⟨rfl,rfl,rfl,rfl⟩

theorem refused (no : p.accepts (v+1) = false) :
    let attempted := OwnedPrepareCommit p i {s with cell_working := some (v+1)}
    attempted.fault = some "refused" ∧
    OwnedRollback p i attempted.store = ⟨clear s,none,none⟩ := by
  simp [OwnedPrepareCommit, no, OwnedRollback, clear]

#print axioms rollback
#print axioms success
#print axioms refused

structure Entry where
  field : Nat
  group : Nat

abbrev Heap := Nat → Store
abbrev Action := Entry → Store → Store

def put (h : Heap) (key : Nat) (after : Store) : Heap :=
  fun k => if k = key then after else h k

def run (f : Action) : List Entry → Heap → Heap
  | [], h => h
  | row :: rest, h =>
      run f rest (put h row.field (f row (h row.field)))

theorem outside (f : Action) (rows : List Entry) (h : Heap) (k : Nat)
    (missing : k ∉ rows.map Entry.field) : run f rows h k = h k := by
  induction rows generalizing h with
  | nil => rfl
  | cons row rest ih =>
    simp only [List.map, List.mem_cons, not_or] at missing
    rw [run, ih _ missing.2]
    simp [put, missing.1]

theorem oneVisit (f : Action) (rows : List Entry) (h : Heap) (e : Entry)
    (unique : (rows.map Entry.field).Nodup) (present : e ∈ rows) :
    run f rows h e.field = f e (h e.field) := by
  induction rows generalizing h with
  | nil => simp at present
  | cons row rest ih =>
    simp only [List.map, List.nodup_cons] at unique
    rcases List.mem_cons.mp present with same | later
    · subst e
      rw [run, outside _ _ _ _ unique.1]
      simp [put]
    · have distinct : e.field ≠ row.field := by
        intro eq
        exact unique.1 (eq ▸ List.mem_map_of_mem later)
      rw [run, ih _ unique.2 later]
      simp [put, distinct]

def forGroup (key : Nat) (action : Action) : Action :=
  fun row cell => if row.group = key then action row cell else cell

theorem groupIsolation (f : Action) (rows : List Entry) (h : Heap) (e : Entry)
    (unique : (rows.map Entry.field).Nodup) (present : e ∈ rows)
    (different : e.group ≠ i) :
    run (forGroup i f) rows h e.field = h e.field := by
  rw [oneVisit _ _ _ _ unique present]
  simp [forGroup, different]

-- The same proof of sequencing works for any mix of owned and managed rows.
def roll (p : Inputs) (owned : Nat → Bool) : Action :=
  fun e cell => if owned e.field then (OwnedRollback p e.group cell).store
                else (ManagedRollback p e.group cell).store

theorem classRollback (owned : Nat → Bool) (rows : List Entry) (h : Heap) (e : Entry)
    (unique : (rows.map Entry.field).Nodup) (present : e ∈ rows) :
    run (forGroup i (roll p owned)) rows h e.field =
      if e.group = i then clear (h e.field) else h e.field := by
  rw [oneVisit _ _ _ _ unique present]
  simp only [forGroup, roll, (rollback p e.group (h e.field)).1,
             (rollback p e.group (h e.field)).2.1, ite_self]

-- Resolve the guard from an independent key table in any order.
theorem groupLookup (keys : List Nat) (key : Nat) (active : Nat → Bool)
    (present : key ∈ keys) (off : active key = false) :
    let routed := {p with active := fun idx => active (keys[idx]?.getD 0)}
    ManagedDefaultFacadeProperty.write routed (keys.idxOf key) s (some v) =
      ⟨s,none,some "RuntimeError"⟩ := by
  have hit : keys[keys.idxOf key]? = some key := by
    simp [List.getElem?_eq_getElem (List.idxOf_lt_length_of_mem present), List.getElem_idxOf]
  exact (transactionAccess _ _ _ _ (by simp [hit,off])).1

#print axioms outside
#print axioms oneVisit
#print axioms groupIsolation
#print axioms classRollback
#print axioms groupLookup

-- Successful publication assumes successful preparation of every owned value.
def finishCell (p : Inputs) (temporary owned : Nat → Bool) : Action :=
  fun e cell =>
    if temporary e.field then (TransientApplyPreparedCommit p e.group cell).store
    else if owned e.field then
      let prepared := OwnedPrepareCommit {p with accepts := fun _ => true} e.group cell
      (OwnedApplyPreparedCommit p e.group prepared.store).store
    else
      let prepared := ManagedPlainPrepareCommit p e.group cell
      (ManagedApplyPreparedCommit p e.group prepared.store).store

theorem classPublish (temporary owned : Nat → Bool) (rows : List Entry) (h : Heap) (e : Entry)
    (unique : (rows.map Entry.field).Nodup) (present : e ∈ rows)
    (fresh : (h e.field).cell_staged = none) :
    let before := h e.field
    let after := run (forGroup i (finishCell p temporary owned)) rows h e.field
    after.cell_current =
      if e.group = i ∧ temporary e.field = false then
        before.cell_working.orElse (fun _ => before.cell_current)
      else before.cell_current := by
  dsimp only
  rw [oneVisit _ _ _ _ unique present]
  have laws := success p e.group (h e.field) (h e.field).cell_working
  have clean : {h e.field with cell_working := (h e.field).cell_working, cell_staged := none}
      = h e.field := by rw [← fresh]
  dsimp only at laws
  rw [clean] at laws
  by_cases target : e.group = i
  · rw [target] at laws
    cases t : temporary e.field <;> cases o : owned e.field <;>
      simp [forGroup, finishCell, target, t, o, laws.2.2.1, laws.2.2.2,
            TransientApplyPreparedCommit, publish, clear]
  · simp [forGroup, target]

#print axioms classPublish

-- Each list entry n denotes a non-null reference n+1. Repeated IDs are allowed.
def acceptBatch (p : Inputs) (group : Nat) : List Nat → List Nat × Bool
  | [] => ([], true)
  | a :: rest =>
      let r := OwnedPrepareCommit p group {cell_working := some (a+1)}
      if r.fault.isSome then ([],false)
      else
        let tail := acceptBatch p group rest
        (r.store.accepted ++ tail.1,tail.2)

theorem releasePrefix (good tail : List Nat) (bad : Nat)
    (ok : ∀ x ∈ good, p.accepts (x+1) = true)
    (reject : p.accepts (bad+1) = false) :
    acceptBatch p i (good ++ bad :: tail) = (good.map Nat.succ,false) := by
  induction good with
  | nil => simp [acceptBatch, OwnedPrepareCommit, reject]
  | cons a more ih =>
    have permitted := ok a (by simp)
    have rest := ih (fun x hx => ok x (by simp [hx]))
    simp [acceptBatch, OwnedPrepareCommit, permitted, rest]

theorem allAccepted (refs : List Nat) (ok : ∀ x ∈ refs, p.accepts (x+1) = true) :
    acceptBatch p i refs = (refs.map Nat.succ,true) := by
  induction refs with
  | nil => rfl
  | cons a more ih =>
    have permitted := ok a (by simp)
    have rest := ih (fun x hx => ok x (by simp [hx]))
    simp [acceptBatch, OwnedPrepareCommit, permitted, rest]

#print axioms releasePrefix
#print axioms allAccepted

-- During construction the environment also holds temporary init-only values.
-- A factory may compute its result from any of the providers in the prefix.
abbrev Factory := Entry → Heap → Inputs

def evalProvider (factory : Factory) (temps : Nat → Bool) (supplied : Nat → Option Nat)
    (e : Entry) (h : Heap) : Store :=
  let arg := supplied e.field
  let context := factory e h
  if temps e.field then
    let answer := InitVarDefaultFactoryEvalInitContribution context e.group (h e.field) arg none
    {answer.store with cell_value := answer.value}
  else
    (StoredDefaultFactoryEvalInitContribution context e.group (h e.field) arg none).store

def schedule (step : Entry → Heap → Store) : List Entry → Heap → Heap
  | [], h => h
  | e :: rest, h => schedule step rest (put h e.field (step e h))

theorem keepProvider (step : Entry → Heap → Store) (rows : List Entry) (h : Heap)
    (k : Nat) (absent : k ∉ rows.map Entry.field) : schedule step rows h k = h k := by
  induction rows generalizing h with
  | nil => rfl
  | cons a more ih =>
    simp only [List.map,List.mem_cons,not_or] at absent
    rw [schedule, ih _ absent.2]
    simp [put, absent.1]

theorem scheduledOnce (factory : Factory) (temporary : Nat → Bool)
    (supplied : Nat → Option Nat) (prior later : List Entry) (h : Heap) (e : Entry)
    (unique : ((prior ++ e :: later).map Entry.field).Nodup) :
    let step := evalProvider factory temporary supplied
    let available := schedule step prior h
    let outcome := schedule step (prior ++ e :: later) h e.field
    outcome.cell_value = (supplied e.field).orElse (fun _ => some (factory e available).seed) ∧
    outcome.calls = (h e.field).calls ++ (if supplied e.field = none then ["seed"] else []) := by
  rw [List.map_append] at unique
  have disjoint := List.nodup_append.mp unique
  have absent : e.field ∉ prior.map Entry.field := by
    intro mem
    exact disjoint.2.2 _ mem e.field (by simp) rfl
  have future : e.field ∉ later.map Entry.field := by
    exact (List.nodup_cons.mp disjoint.2.1).1
  let step := evalProvider factory temporary supplied
  have append (xs ys : List Entry) (start : Heap) :
      schedule step (xs ++ ys) start = schedule step ys (schedule step xs start) := by
    induction xs generalizing start with
    | nil => rfl
    | cons _ _ ih => simp only [List.cons_append,schedule,ih]
  have before := keepProvider step prior h e.field absent
  dsimp only
  rw [append, schedule, keepProvider _ _ _ _ future]
  simp only [put, ite_true]
  unfold step at *
  cases present : supplied e.field <;> cases temp : temporary e.field <;>
    simp [evalProvider, present, temp, InitVarDefaultFactoryEvalInitContribution,
          StoredDefaultFactoryEvalInitContribution, before, Option.orElse]

#print axioms keepProvider
#print axioms scheduledOnce

theorem conversionRoundTrip (active : p.active i = true)
    (inverse : p.freeze (some (p.thaw (some v))) = v) :
    let before := {s with cell_current := some v, cell_working := none, cell_staged := none}
    let edit := ManagedThawWorkingFacadeProperty.read p i before
    let prepared := ManagedFreezePrepareCommit p i edit.store
    edit.value = some (p.thaw (some v)) ∧
      ManagedApplyPreparedCommit p i prepared.store = ⟨before,none,none⟩ ∧
      ManagedRollback p i edit.store = ⟨before,none,none⟩ := by
  simp [ManagedThawWorkingFacadeProperty.read, ManagedFreezePrepareCommit,
        ManagedApplyPreparedCommit, ManagedRollback, active, inverse]

theorem optionalNone (active : p.active i = true) :
    let before := {s with cell_current := some 0, cell_working := none, cell_staged := none}
    let edit := ManagedOptionalThawWorkingFacadeProperty.read p i before
    let prepared := ManagedOptionalFreezePrepareCommit p i edit.store
    edit.value = some 0 ∧ prepared.store.cell_staged = some 0 ∧
      ManagedApplyPreparedCommit p i prepared.store = ⟨before,none,none⟩ := by
  simp [ManagedOptionalThawWorkingFacadeProperty.read, ManagedOptionalFreezePrepareCommit,
        ManagedApplyPreparedCommit, active]

theorem convertedAccess (inactive : p.active i = false) :
    let blocked : Result := ⟨s,none,some "RuntimeError"⟩
    ManagedOptionalThawWorkingFacadeProperty.write p i s (some v) = blocked ∧
    ManagedThawWorkingFacadeProperty.write p i s (some v) = blocked := by
  simp [ManagedOptionalThawWorkingFacadeProperty.write, ManagedThawWorkingFacadeProperty.write, inactive]

theorem localDefaultNone (arg d : Option Nat) :
    LocalStoreNoneInitAssignment p i s arg d = ⟨{s with cell_value := some 0},none,none⟩ := rfl

#print axioms conversionRoundTrip
#print axioms optionalNone
#print axioms convertedAccess
#print axioms localDefaultNone

end Families

namespace Families
namespace Fields
structure Row where
  id : Nat
  kind : String
  group : Nat
  heap : Heap
  inputs : Inputs
  proposed : Nat

def FieldId (r : Row) := r.id
def FieldKind (r : Row) := r.kind
def Valid (_ : Row) : Prop := True
end Fields

structure Subject where
  p : Inputs
  i : Nat
  s : Store
  v : Nat

def Selected (r : Fields.Row) (id : Nat) : Subject :=
  ⟨r.inputs, r.group, r.heap id, r.proposed⟩

def SuppliedSkipsFactory (x : Subject) : Prop :=
  StoredDefaultFactoryEvalInitContribution x.p x.i x.s (some x.v) none =
    ⟨{x.s with cell_value := some x.v},none,none⟩

theorem Policies.SuppliedSkipsFactory (r : Fields.Row) (_ : Fields.Valid r)
    (_ : Fields.FieldKind r = "field") : SuppliedSkipsFactory (Selected r (Fields.FieldId r)) :=
  let x := Selected r (Fields.FieldId r)
  (override x.p x.i x.s x.v none).1

def RejectsReplacement (x : Subject) : Prop :=
  ConstFieldProperty.write x.p x.i x.s (some x.v) = ⟨x.s,none,some "AttributeError"⟩

theorem Policies.RejectsReplacement (r : Fields.Row) (_ : Fields.Valid r)
    (_ : Fields.FieldKind r = "const") : RejectsReplacement (Selected r (Fields.FieldId r)) :=
  let x := Selected r (Fields.FieldId r)
  (immutable x.p x.i x.s x.v).1

def FirstReadCaches (x : Subject) : Prop :=
  let fresh := {x.s with cell_value := none}
  let first := StaticDefaultFactoryFieldProperty.read x.p x.i fresh
  first = ⟨{x.s with cell_value := some x.p.cached, calls := x.s.calls ++ ["cached"]}, some x.p.cached,none⟩ ∧
    StaticDefaultFactoryFieldProperty.read x.p x.i first.store = first

theorem Policies.FirstReadCaches (r : Fields.Row) (_ : Fields.Valid r)
    (_ : Fields.FieldKind r = "static") : FirstReadCaches (Selected r (Fields.FieldId r)) :=
  let x := Selected r (Fields.FieldId r)
  ⟨(lazyPolicy x.p x.i x.s x.v).1,(lazyPolicy x.p x.i x.s x.v).2.1⟩

def GuardedEdit (x : Subject) : Prop :=
  (x.p.active x.i = false → ManagedDefaultFacadeProperty.write x.p x.i x.s (some x.v) =
    ⟨x.s,none,some "RuntimeError"⟩) ∧
  ManagedRollback x.p x.i x.s = ⟨clear x.s,none,none⟩

theorem Policies.GuardedEdit (r : Fields.Row) (_ : Fields.Valid r)
    (_ : Fields.FieldKind r = "managed") : GuardedEdit (Selected r (Fields.FieldId r)) :=
  let x := Selected r (Fields.FieldId r)
  ⟨fun off => (transactionAccess x.p x.i x.s x.v off).1, (rollback x.p x.i x.s).1⟩

def NeitherPublishes (x : Subject) : Prop :=
  let cleared : Result := ⟨{x.s with cell_working := none},none,none⟩
  TransientRollback x.p x.i x.s = cleared ∧ TransientApplyPreparedCommit x.p x.i x.s = cleared

theorem Policies.NeitherPublishes (r : Fields.Row) (_ : Fields.Valid r)
    (_ : Fields.FieldKind r = "transient") : NeitherPublishes (Selected r (Fields.FieldId r)) :=
  let x := Selected r (Fields.FieldId r)
  ⟨(rollback x.p x.i x.s).2.2.1, (rollback x.p x.i x.s).2.2.2.trans (rollback x.p x.i x.s).2.2.1⟩

def RejectAndRestore (x : Subject) : Prop :=
  (x.p.active x.i = false → OwnedDefaultFacadeProperty.write x.p x.i x.s (some x.v) =
    ⟨x.s,none,some "RuntimeError"⟩) ∧
  OwnedRollback x.p x.i x.s = ⟨clear x.s,none,none⟩

theorem Policies.RejectAndRestore (r : Fields.Row) (_ : Fields.Valid r)
    (_ : Fields.FieldKind r = "owned") : RejectAndRestore (Selected r (Fields.FieldId r)) :=
  let x := Selected r (Fields.FieldId r)
  ⟨fun off => (transactionAccess x.p x.i x.s x.v off).2.2.1, (rollback x.p x.i x.s).2.1⟩

def InstallsReference (x : Subject) : Prop :=
  BindingFieldProperty.write x.p x.i x.s (some x.v) =
    ⟨{x.s with cell_value := some x.v},none,none⟩

theorem Policies.InstallsReference (r : Fields.Row) (_ : Fields.Valid r)
    (_ : Fields.FieldKind r = "binding") : InstallsReference (Selected r (Fields.FieldId r)) :=
  let x := Selected r (Fields.FieldId r)
  (plainStorage x.p x.i x.s x.v).2.1

def InstanceWrite (x : Subject) : Prop :=
  LocalStoreProperty.write x.p x.i x.s (some x.v) =
    ⟨{x.s with cell_value := some x.v},none,none⟩

theorem Policies.InstanceWrite (r : Fields.Row) (_ : Fields.Valid r)
    (_ : Fields.FieldKind r = "local_store") : InstanceWrite (Selected r (Fields.FieldId r)) :=
  let x := Selected r (Fields.FieldId r)
  (plainStorage x.p x.i x.s x.v).2.2.1

def HiddenOnce (x : Subject) : Prop :=
  InitVarDefaultFactoryEvalNoInitContribution x.p x.i x.s none none =
    ⟨{x.s with calls := x.s.calls ++ ["seed"]},some x.p.seed,none⟩

theorem Policies.HiddenOnce (r : Fields.Row) (_ : Fields.Valid r)
    (_ : Fields.FieldKind r = "initvar") : HiddenOnce (Selected r (Fields.FieldId r)) :=
  let x := Selected r (Fields.FieldId r)
  (hiddenSeed x.p x.i x.s none none).1

def SharedValue (x : Subject) : Prop :=
  ClassVarDefault x.p x.i x.s none (some x.p.fallback) =
    ⟨x.s,some x.p.fallback,none⟩

theorem Policies.SharedValue (r : Fields.Row) (_ : Fields.Valid r)
    (_ : Fields.FieldKind r = "classvar") : SharedValue (Selected r (Fields.FieldId r)) :=
  let x := Selected r (Fields.FieldId r)
  (sharedDefault x.p x.i x.s none).1

-- Fields obligation PlainOverride, declared on line 11.
-- Report offers Policies when True.
theorem verify_PlainOverride (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "field")) :
    (((True))) ∧
    ((SuppliedSkipsFactory (Selected row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply Policies.SuppliedSkipsFactory row valid <;> grind
#print axioms verify_PlainOverride

-- Fields obligation ReadOnly, declared on line 16.
-- Report offers Policies when True.
theorem verify_ReadOnly (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "const")) :
    (((True))) ∧
    ((RejectsReplacement (Selected row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply Policies.RejectsReplacement row valid <;> grind
#print axioms verify_ReadOnly

-- Fields obligation Lazy, declared on line 21.
-- Report offers Policies when True.
theorem verify_Lazy (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "static")) :
    (((True))) ∧
    ((FirstReadCaches (Selected row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply Policies.FirstReadCaches row valid <;> grind
#print axioms verify_Lazy

-- Fields obligation ManagedWrite, declared on line 26.
-- Report offers Policies when True.
theorem verify_ManagedWrite (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "managed")) :
    (((True))) ∧
    ((GuardedEdit (Selected row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply Policies.GuardedEdit row valid <;> grind
#print axioms verify_ManagedWrite

-- Fields obligation Temporary, declared on line 31.
-- Report offers Policies when True.
theorem verify_Temporary (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "transient")) :
    (((True))) ∧
    ((NeitherPublishes (Selected row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply Policies.NeitherPublishes row valid <;> grind
#print axioms verify_Temporary

-- Fields obligation TransactionalOwner, declared on line 36.
-- Report offers Policies when True.
theorem verify_TransactionalOwner (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "owned")) :
    (((True))) ∧
    ((RejectAndRestore (Selected row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply Policies.RejectAndRestore row valid <;> grind
#print axioms verify_TransactionalOwner

-- Fields obligation Immediate, declared on line 41.
-- Report offers Policies when True.
theorem verify_Immediate (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "binding")) :
    (((True))) ∧
    ((InstallsReference (Selected row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply Policies.InstallsReference row valid <;> grind
#print axioms verify_Immediate

-- Fields obligation Local, declared on line 46.
-- Report offers Policies when True.
theorem verify_Local (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "local_store")) :
    (((True))) ∧
    ((InstanceWrite (Selected row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply Policies.InstanceWrite row valid <;> grind
#print axioms verify_Local

-- Fields obligation InternalInput, declared on line 51.
-- Report offers Policies when True.
theorem verify_InternalInput (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "initvar")) :
    (((True))) ∧
    ((HiddenOnce (Selected row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply Policies.HiddenOnce row valid <;> grind
#print axioms verify_InternalInput

-- Fields obligation ClassInput, declared on line 56.
-- Report offers Policies when True.
theorem verify_ClassInput (row : Fields.Row)
    (valid : Fields.Valid row) (_applies : ((Fields.FieldKind row) = "classvar")) :
    (((True))) ∧
    ((SharedValue (Selected row (Fields.FieldId row)))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact by apply Policies.SharedValue row valid <;> grind
#print axioms verify_ClassInput
end Families
