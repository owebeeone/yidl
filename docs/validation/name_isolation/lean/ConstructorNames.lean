/-!
Names in one generated function, for any package.

A template function has a fixed part, the host, and pieces that are inserted
into it. Each inserted piece carries one user-supplied field name. The model
keeps what an occurrence is meant to refer to (`Occ`) apart from how it is
spelled (`spell`), and asks when equal spelling joins two different meanings.

Nothing here mentions a package. Package files hold data only.
-/
set_option autoImplicit false

namespace ConstructorNames

/-- A name as a piece writes it: its own text, or the supplied field name. -/
inductive Name where
  | own (text : String)
  | supplied
  deriving DecidableEq, Repr

/-- The part of the function that every generated class has. -/
structure Host where
  params : List String
  locals : List String
  reads : List String
  slots : List String

/-- Code inserted into the function for one field. -/
structure Piece where
  params : List Name
  locals : List Name
  reads : List Name
  /-- Value slots the assembler fills after the supplied name is in place. -/
  slots : List String

structure Template where
  host : Host
  pieces : List Piece

/-- What an occurrence is meant to refer to. Fields are numbered. -/
inductive Occ where
  | own (text : String)
  | field (index : Nat)
  deriving DecidableEq, Repr

def Name.at (index : Nat) : Name → Occ
  | .own text => .own text
  | .supplied => .field index

/-- One piece inserted for one field. -/
abbrev Insertion := Piece × Nat

/-- `σ` gives each field its name. -/
def spell (σ : Nat → String) : Occ → String
  | .own text => text
  | .field index => σ index

def params (t : Template) (ins : List Insertion) : List Occ :=
  t.host.params.map .own ++ ins.flatMap fun e => e.1.params.map (·.at e.2)

def bound (t : Template) (ins : List Insertion) : List Occ :=
  (t.host.params ++ t.host.locals).map .own
    ++ ins.flatMap fun e => (e.1.params ++ e.1.locals).map (·.at e.2)

def reads (t : Template) (ins : List Insertion) : List Occ :=
  t.host.reads.map .own ++ ins.flatMap fun e => e.1.reads.map (·.at e.2)

/-! ## What goes wrong, as a computation

These three lists are what the experiment compares with generated Python. -/

/-- Occurrences Python joins into one variable although they mean different things. -/
def shared (t : Template) (ins : List Insertion) (σ : Nat → String) : List (Occ × Occ) :=
  (reads t ins ++ bound t ins).flatMap fun a =>
    ((bound t ins).filter fun b => spell σ a = spell σ b ∧ a ≠ b).map (a, ·)

/-- Parameters spelled alike. Python refuses to compile the function. -/
def duplicates (t : Template) (ins : List Insertion) (σ : Nat → String) : List String :=
  ((params t ins).filter fun a => (params t ins).any fun b => spell σ a = spell σ b ∧ a ≠ b).map (spell σ)

/-- Fields whose name the assembler replaces with a value, because a slot has that name. -/
def replaced (t : Template) (ins : List Insertion) (σ : Nat → String) : List Nat :=
  (ins.filter fun e => .supplied ∈ e.1.reads ∧ σ e.2 ∈ e.1.slots ++ t.host.slots).map (·.2)

/-! ## The property -/

/-- Every variable is the one the template meant, and no supplied name is lost. -/
def Isolated (t : Template) (ins : List Insertion) (σ : Nat → String) : Prop :=
  (∀ r ∈ reads t ins, ∀ b ∈ bound t ins, spell σ r = spell σ b → r = b) ∧
  (∀ a ∈ bound t ins, ∀ b ∈ bound t ins, spell σ a = spell σ b → a = b) ∧
  (∀ e ∈ ins, .supplied ∈ e.1.reads → σ e.2 ∉ e.1.slots ++ t.host.slots)

/-- The property proved below is the absence of what the computation reports. -/
theorem isolated_iff (t : Template) (ins : List Insertion) (σ : Nat → String) :
    Isolated t ins σ ↔ shared t ins σ = [] ∧ replaced t ins σ = [] := by
  unfold Isolated shared replaced
  simp only [List.flatMap_eq_nil_iff, List.map_eq_nil_iff, List.filter_eq_nil_iff,
    List.mem_append, decide_eq_true_eq, not_and, Decidable.not_not]
  constructor
  · rintro ⟨hr, hb, hs⟩
    exact ⟨fun a ha b hb' he => ha.elim (fun h => hr a h b hb' he) (fun h => hb a h b hb' he), hs⟩
  · rintro ⟨h, hs⟩
    exact ⟨fun r hr b hb he => h r (.inl hr) b hb he, fun a ha b hb he => h a (.inr ha) b hb he, hs⟩

/-! ## The names to refuse -/

def Name.text? : Name → Option String
  | .own text => some text
  | .supplied => none

def Piece.excluded (p : Piece) (hostSlots : List String) : List String :=
  (p.params ++ p.locals ++ p.reads).filterMap Name.text?
    ++ if .supplied ∈ p.reads then p.slots ++ hostSlots else []

/-- Computed from the template alone. -/
def excluded (t : Template) : List String :=
  t.host.params ++ t.host.locals ++ t.host.reads
    ++ t.pieces.flatMap (·.excluded t.host.slots)

private theorem text_of_own {n : Name} {i : Nat} {s : String} (h : n.at i = .own s) : n = .own s := by
  cases n <;> simp_all [Name.at]

private theorem index_of_field {n : Name} {i j : Nat} (h : n.at i = .field j) : i = j := by
  cases n <;> simp_all [Name.at]

private theorem mem_excluded_of_piece {t : Template} {p : Piece} (hp : p ∈ t.pieces) {s : String}
    (hs : s ∈ p.excluded t.host.slots) : s ∈ excluded t := by
  unfold excluded
  exact List.mem_append.mpr (.inr (List.mem_flatMap.mpr ⟨p, hp, hs⟩))

/-- Any spelling the function's own text uses is excluded. -/
private theorem own_excluded {t : Template} {ins : List Insertion}
    (known : ∀ e ∈ ins, e.1 ∈ t.pieces) {s : String}
    (h : Occ.own s ∈ reads t ins ∨ Occ.own s ∈ bound t ins) : s ∈ excluded t := by
  have piece : ∀ e ∈ ins, ∀ n ∈ e.1.params ++ e.1.locals ++ e.1.reads, n.at e.2 = .own s →
      s ∈ excluded t := by
    intro e he n hn hs
    have := text_of_own hs
    subst this
    refine mem_excluded_of_piece (known e he) (List.mem_append.mpr (.inl ?_))
    exact List.mem_filterMap.mpr ⟨_, hn, rfl⟩
  rcases h with h | h
  · rcases List.mem_append.mp h with h | h
    · simp only [List.mem_map, Occ.own.injEq, exists_eq_right] at h
      simp [excluded, h]
    · obtain ⟨e, he, h⟩ := List.mem_flatMap.mp h
      obtain ⟨n, hn, hs⟩ := List.mem_map.mp h
      exact piece e he n (List.mem_append.mpr (.inr hn)) hs
  · rcases List.mem_append.mp h with h | h
    · simp only [List.mem_map, Occ.own.injEq, exists_eq_right, List.mem_append] at h
      rcases h with h | h <;> simp [excluded, h]
    · obtain ⟨e, he, h⟩ := List.mem_flatMap.mp h
      obtain ⟨n, hn, hs⟩ := List.mem_map.mp h
      exact piece e he n (List.mem_append.mpr (.inl hn)) hs

/-- Any numbered occurrence comes from an inserted piece. -/
private theorem field_inserted {t : Template} {ins : List Insertion} {i : Nat}
    (h : Occ.field i ∈ reads t ins ∨ Occ.field i ∈ bound t ins) : ∃ e ∈ ins, e.2 = i := by
  rcases h with h | h <;> rcases List.mem_append.mp h with h | h
  · simp at h
  · obtain ⟨e, he, h⟩ := List.mem_flatMap.mp h
    obtain ⟨n, _, hs⟩ := List.mem_map.mp h
    exact ⟨e, he, index_of_field hs⟩
  · simp at h
  · obtain ⟨e, he, h⟩ := List.mem_flatMap.mp h
    obtain ⟨n, _, hs⟩ := List.mem_map.mp h
    exact ⟨e, he, index_of_field hs⟩

/--
No name outside the list can change what the function means: for any selection
of the template's pieces, any number of fields, and any different names.
-/
theorem isolated (t : Template) (ins : List Insertion) (σ : Nat → String)
    (known : ∀ e ∈ ins, e.1 ∈ t.pieces)
    (distinct : ∀ e ∈ ins, ∀ f ∈ ins, σ e.2 = σ f.2 → e.2 = f.2)
    (legal : ∀ e ∈ ins, σ e.2 ∉ excluded t) :
    Isolated t ins σ := by
  have key : ∀ a b : Occ, (a ∈ reads t ins ∨ a ∈ bound t ins) → b ∈ bound t ins →
      spell σ a = spell σ b → a = b := by
    intro a b ha hb h
    match a, b with
    | .own s, .own u => exact congrArg Occ.own h
    | .own s, .field i =>
      obtain ⟨e, he, rfl⟩ := field_inserted (.inr hb)
      exact absurd (own_excluded known ha) (by have := legal e he; simp only [spell] at h; rwa [h])
    | .field i, .own s =>
      obtain ⟨e, he, rfl⟩ := field_inserted ha
      exact absurd (own_excluded known (.inr hb)) (by have := legal e he; simp only [spell] at h; rwa [← h])
    | .field i, .field j =>
      obtain ⟨e, he, rfl⟩ := field_inserted ha
      obtain ⟨f, hf, rfl⟩ := field_inserted (.inr hb)
      exact congrArg Occ.field (distinct e he f hf h)
  refine ⟨fun r hr b hb => key r b (.inl hr) hb, fun a ha b hb => key a b (.inr ha) hb, ?_⟩
  intro e he hread hslot
  refine legal e he (mem_excluded_of_piece (known e he) (List.mem_append.mpr (.inr ?_)))
  rwa [ite_eq_left hread]

/--
No entry is there needlessly. Each one, used as a field name, breaks some class
with a single field, as long as some piece binds the field's name.
-/
theorem tight (t : Template) (binder : Piece) (hbinder : binder ∈ t.pieces)
    (binds : .supplied ∈ binder.params ++ binder.locals) (x : String) (hx : x ∈ excluded t) :
    ∃ ins : List Insertion, (∀ e ∈ ins, e.1 ∈ t.pieces ∧ e.2 = 0) ∧ ¬ Isolated t ins fun _ => x := by
  have clash : ∀ ins : List Insertion, (binder, 0) ∈ ins →
      (Occ.own x ∈ reads t ins ∨ Occ.own x ∈ bound t ins) → ¬ Isolated t ins fun _ => x := by
    intro ins hin h ⟨hr, hb, _⟩
    have hfield : Occ.field 0 ∈ bound t ins :=
      List.mem_append.mpr (.inr (List.mem_flatMap.mpr ⟨_, hin, List.mem_map.mpr ⟨_, binds, rfl⟩⟩))
    rcases h with h | h
    · exact Occ.noConfusion (hr _ h _ hfield rfl)
    · exact Occ.noConfusion (hb _ h _ hfield rfl)
  rcases List.mem_append.mp hx with h | h
  · refine ⟨[(binder, 0)], by simp [hbinder], clash _ (by simp) ?_⟩
    simp only [List.mem_append] at h
    rcases h with (h | h) | h
    · exact .inr (List.mem_append.mpr (.inl (by simp [h])))
    · exact .inr (List.mem_append.mpr (.inl (by simp [h])))
    · exact .inl (List.mem_append.mpr (.inl (by simp [h])))
  · obtain ⟨p, hp, h⟩ := List.mem_flatMap.mp h
    refine ⟨[(binder, 0), (p, 0)], by simp [hbinder, hp], ?_⟩
    rcases List.mem_append.mp h with h | h
    · obtain ⟨n, hn, hs⟩ := List.mem_filterMap.mp h
      have : n = .own x := by cases n <;> simp_all [Name.text?]
      subst this
      refine clash _ (by simp) ?_
      rcases List.mem_append.mp hn with hn | hn
      · exact .inr (List.mem_append.mpr (.inr (List.mem_flatMap.mpr
          ⟨(p, 0), by simp, List.mem_map.mpr ⟨_, hn, rfl⟩⟩)))
      · exact .inl (List.mem_append.mpr (.inr (List.mem_flatMap.mpr
          ⟨(p, 0), by simp, List.mem_map.mpr ⟨_, hn, rfl⟩⟩)))
    · split at h
      · rename_i hread
        exact fun ⟨_, _, hs⟩ => hs (p, 0) (by simp) hread h
      · simp at h

/-! ## A package's refusals -/

/-- The rule a package applies to field names before it generates anything. -/
structure Refusals where
  names : List String
  prefixes : List String

def Refusals.covers (r : Refusals) (name : String) : Bool :=
  r.names.contains name || r.prefixes.any fun start => start.toList.isPrefixOf name.toList

/-- Names the package still accepts although they can break the function. -/
def uncovered (t : Template) (r : Refusals) : List String :=
  (excluded t).filter fun name => !r.covers name

/-- What a package file proves by evaluating `uncovered`. -/
theorem isolated_of_covered (t : Template) (r : Refusals) (covered : uncovered t r = [])
    (ins : List Insertion) (σ : Nat → String)
    (known : ∀ e ∈ ins, e.1 ∈ t.pieces)
    (distinct : ∀ e ∈ ins, ∀ f ∈ ins, σ e.2 = σ f.2 → e.2 = f.2)
    (accepted : ∀ e ∈ ins, r.covers (σ e.2) = false) :
    Isolated t ins σ := by
  refine isolated t ins σ known distinct fun e he hx => ?_
  have := List.filter_eq_nil_iff.mp covered _ hx
  simp [accepted e he] at this

end ConstructorNames
