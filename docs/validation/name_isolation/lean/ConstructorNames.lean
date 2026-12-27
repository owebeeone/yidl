/-!
Names in one generated function, for any package.

A function is assembled from pieces: one host, which every generated class has,
and others inserted for its fields. A piece spells some names itself and is
given others. The model keeps what an occurrence is meant to refer to (`Occ`)
apart from how it is spelled (`spell`), and asks when equal spelling joins two
different meanings.

Nothing here mentions a package. Package files hold data only.
-/
set_option autoImplicit false

namespace ConstructorNames

/--
A name as a piece writes it: its own text, a field's name, or a name the package
builds, such as `_Model_x_default`. A piece can be given several of each, so
they are numbered by role.
-/
inductive Name where
  | own (text : String)
  | field (role : Nat)
  | built (role : Nat)
  deriving DecidableEq, Repr

/-- A comprehension or lambda inside a piece. It spells all its names itself. -/
structure Inner where
  binds : List String
  reads : List String

structure Piece where
  params : List Name
  locals : List Name
  reads : List Name
  inner : List Inner
  /-- Value slots filled after the names are in place, here or in a piece around this one. -/
  slots : List String
  /-- Identifier slots filled after these names are in place, here or in a piece around this one. -/
  takes : List String

structure Template where
  host : Piece
  pieces : List Piece
  /-- How every name the package builds ends. -/
  endings : List String

/-- What an occurrence is meant to refer to. Fields and built names are numbered. -/
inductive Occ where
  | own (text : String) (copy : Option Nat)
  | field (index : Nat)
  | built (index : Nat)
  deriving DecidableEq, Repr

/--
One use of a piece, with the names it is given. When two pieces bind the same
name of their own, the assembler numbers the later ones: `copy` is that number.
-/
structure Insertion where
  piece : Piece
  field : Nat → Nat
  built : Nat → Nat
  copy : Option Nat

structure Spelling where
  field : Nat → String
  built : Nat → String

/-- What the assembler puts between a name and its number. -/
def mark : String := "__astichi_scoped_"

def spell (σ : Spelling) : Occ → String
  | .own text none => text
  | .own text (some n) => text ++ mark ++ toString n
  | .field index => σ.field index
  | .built index => σ.built index

def Name.at (e : Insertion) : Name → Occ
  | .own text => .own text (if .own text ∈ e.piece.locals then e.copy else none)
  | .field role => .field (e.field role)
  | .built role => .built (e.built role)

def Occ.given : Occ → Bool
  | .own .. => false
  | _ => true

/-- Names an inner scope reads from the function around it. -/
def Piece.free (p : Piece) : List String :=
  p.inner.flatMap fun s => s.reads.filter (· ∉ s.binds)

/-- Names inner scopes bind. Python keeps them apart; the assembler does not. -/
def Piece.held (p : Piece) : List String := p.inner.flatMap (·.binds)

def Piece.allReads (p : Piece) : List Name := p.reads ++ p.free.map .own

def Piece.names (p : Piece) : List Name := p.params ++ p.locals ++ p.reads

def params (ins : List Insertion) : List Occ := ins.flatMap fun e => e.piece.params.map (·.at e)

def bound (ins : List Insertion) : List Occ :=
  ins.flatMap fun e => (e.piece.params ++ e.piece.locals).map (·.at e)

def reads (ins : List Insertion) : List Occ := ins.flatMap fun e => e.piece.allReads.map (·.at e)

def held (ins : List Insertion) : List String := ins.flatMap (·.piece.held)

/-! ## What goes wrong, as a computation

These five lists are what the experiment compares with generated Python. Pairs
of a template's own names are left out: no user can affect them. -/

/-- Occurrences Python joins into one variable although they mean different things. -/
def shared (ins : List Insertion) (σ : Spelling) : List (Occ × Occ) :=
  (reads ins ++ bound ins).flatMap fun a =>
    ((bound ins).filter fun b => (a.given || b.given) ∧ spell σ a = spell σ b ∧ a ≠ b).map (a, ·)

/-- Parameters spelled alike. Python refuses to compile the function. -/
def duplicates (ins : List Insertion) (σ : Spelling) : List String :=
  ((params ins).filter fun a => (params ins).any fun b => spell σ a = spell σ b ∧ a ≠ b).map (spell σ)

/-- Given names the assembler replaces with a value, because a slot has that name. -/
def replaced (ins : List Insertion) (σ : Spelling) : List Occ :=
  ins.flatMap fun e => (e.piece.reads.map (·.at e)).filter fun a => a.given ∧ spell σ a ∈ e.piece.slots

/-- Given names the assembler replaces with another name, because an identifier slot has that name. -/
def retargeted (ins : List Insertion) (σ : Spelling) : List Occ :=
  ins.flatMap fun e => (e.piece.names.map (·.at e)).filter fun a => a.given ∧ spell σ a ∈ e.piece.takes

/-- Given names the assembler renames where a piece binds them, and nowhere else. -/
def renamed (ins : List Insertion) (σ : Spelling) : List Occ :=
  ins.flatMap fun e => (e.piece.locals.map (·.at e)).filter fun a => a.given ∧ spell σ a ∈ held ins

/-! ## The property -/

/-- Every given name means what the template meant, and none is lost. -/
def Isolated (ins : List Insertion) (σ : Spelling) : Prop :=
  (∀ a ∈ reads ins ++ bound ins, ∀ b ∈ bound ins, (a.given || b.given) →
    spell σ a = spell σ b → a = b) ∧
  (∀ e ∈ ins, ∀ n ∈ e.piece.reads, (n.at e).given → spell σ (n.at e) ∉ e.piece.slots) ∧
  (∀ e ∈ ins, ∀ n ∈ e.piece.locals, (n.at e).given → spell σ (n.at e) ∉ held ins) ∧
  (∀ e ∈ ins, ∀ n ∈ e.piece.names, (n.at e).given → spell σ (n.at e) ∉ e.piece.takes)

/-- The property proved below is the absence of what the computation reports. -/
theorem isolated_iff (ins : List Insertion) (σ : Spelling) :
    Isolated ins σ ↔
      shared ins σ = [] ∧ replaced ins σ = [] ∧ renamed ins σ = [] ∧ retargeted ins σ = [] := by
  simp only [Isolated, shared, replaced, renamed, retargeted, List.flatMap_eq_nil_iff, List.map_eq_nil_iff,
    List.filter_eq_nil_iff, decide_eq_true_eq, not_and, Decidable.not_not, List.forall_mem_map]

/-! ## The names to refuse -/

def Name.text? : Name → Option String
  | .own text => some text
  | _ => none

def Name.isField : Name → Bool
  | .field _ => true
  | _ => false

def Template.all (t : Template) : List Piece := t.host :: t.pieces

/-- Every name of its own that a piece uses in the function's scope. -/
def Piece.texts (p : Piece) : List String := (p.params ++ p.locals ++ p.allReads).filterMap Name.text?

def Template.bindsField (t : Template) : Bool := t.all.any (·.locals.any Name.isField)

/-- Names no field may have, computed from the template alone. -/
def excluded (t : Template) : List String :=
  t.all.flatMap Piece.texts
    ++ (t.all.filter (·.reads.any Name.isField)).flatMap (·.slots)
    ++ (t.all.filter (·.names.any Name.isField)).flatMap (·.takes)
    ++ if t.bindsField then t.all.flatMap Piece.held else []

/-- No field may have a name that starts like this: the assembler makes such names itself. -/
def starts (t : Template) : List String :=
  t.pieces.flatMap fun p => (p.locals.filterMap Name.text?).map (· ++ mark)

/-- Names no built name may have. -/
def taken (t : Template) : List String := t.all.flatMap fun p => p.texts ++ (p.slots ++ p.held ++ p.takes)

def Unmarked (t : Template) (name : String) : Prop := ∀ p ∈ starts t, ¬ p.toList <+: name.toList

/-- The assembler never renames the host's own names. -/
def Known (t : Template) (e : Insertion) : Prop :=
  (e.piece = t.host ∧ e.copy = none) ∨ e.piece ∈ t.pieces

theorem Known.mem {t : Template} {e : Insertion} (h : Known t e) : e.piece ∈ t.all := by
  rcases h with ⟨h, _⟩ | h <;> simp [Template.all, h]

def Legal (t : Template) (σ : Spelling) : Occ → Prop
  | .own .. => True
  | .field i => σ.field i ∉ excluded t ∧ Unmarked t (σ.field i)
  | .built i => σ.built i ∉ taken t ∧ Unmarked t (σ.built i)

private theorem at_own {n : Name} {e : Insertion} {s : String} {c : Option Nat}
    (h : n.at e = .own s c) : n = .own s ∧ (c = none ∨ .own s ∈ e.piece.locals ∧ c = e.copy) := by
  cases n <;> simp only [Name.at, Occ.own.injEq, reduceCtorEq] at h
  obtain ⟨rfl, rfl⟩ := h
  split <;> simp_all

private theorem at_given {n : Name} {e : Insertion} (h : (n.at e).given = true) :
    n.isField = true ∧ (∃ i, n.at e = .field i) ∨ ∃ i, n.at e = .built i := by
  cases n <;> simp_all [Name.at, Occ.given, Name.isField]

private theorem occurs {ins : List Insertion} {a : Occ} (h : a ∈ reads ins ++ bound ins) :
    ∃ e ∈ ins, ∃ n ∈ e.piece.params ++ e.piece.locals ++ e.piece.allReads, n.at e = a := by
  simp only [reads, bound, List.mem_append, List.mem_flatMap, List.mem_map] at h
  rcases h with ⟨e, he, n, hn, h⟩ | ⟨e, he, n, hn, h⟩
  · exact ⟨e, he, n, List.mem_append.mpr (.inr hn), h⟩
  · exact ⟨e, he, n, List.mem_append.mpr (.inl (List.mem_append.mpr hn)), h⟩

/-- A legal name is never spelled like one of the function's own. -/
private theorem own_ne_legal {t : Template} {ins : List Insertion} {σ : Spelling}
    (known : ∀ e ∈ ins, Known t e) {s : String} {c : Option Nat} {b : Occ}
    (ha : .own s c ∈ reads ins ++ bound ins) (hg : b.given = true) (hb : Legal t σ b) :
    spell σ (.own s c) ≠ spell σ b := by
  obtain ⟨e, he, n, hn, h⟩ := occurs ha
  obtain ⟨rfl, hc⟩ := at_own h
  have text : s ∈ e.piece.texts := List.mem_filterMap.mpr ⟨_, hn, rfl⟩
  have all := (known e he).mem
  intro heq
  cases c with
  | none =>
    cases b with
    | own => simp [Occ.given] at hg
    | field i =>
      have heq : s = σ.field i := heq
      refine hb.1 (heq ▸ ?_)
      simp only [excluded, List.mem_append]
      exact .inl (.inl (.inl (List.mem_flatMap.mpr ⟨_, all, text⟩)))
    | built i =>
      have heq : s = σ.built i := heq
      exact hb.1 (heq ▸ List.mem_flatMap.mpr ⟨_, all, List.mem_append.mpr (.inl text)⟩)
  | some k =>
    rcases hc with hc | ⟨hl, hc⟩
    · cases hc
    have piece : e.piece ∈ t.pieces := by
      rcases known e he with ⟨_, h⟩ | h
      · simp [h] at hc
      · exact h
    have start : s ++ mark ∈ starts t :=
      List.mem_flatMap.mpr ⟨_, piece, List.mem_map.mpr ⟨s, List.mem_filterMap.mpr ⟨_, hl, rfl⟩, rfl⟩⟩
    have pre : (s ++ mark).toList <+: (spell σ (.own s (some k))).toList :=
      ⟨(toString k).toList, by simp [spell, String.toList_append]⟩
    rw [heq] at pre
    cases b with
    | own => simp [Occ.given] at hg
    | field i => exact hb.2 _ start pre
    | built i => exact hb.2 _ start pre

/--
No legal name can change what the function means: for any selection of the
template's pieces, any number of fields, and any names that differ.
-/
theorem isolated (t : Template) (ins : List Insertion) (σ : Spelling)
    (known : ∀ e ∈ ins, Known t e)
    (distinct : ∀ a ∈ reads ins ++ bound ins, ∀ b ∈ reads ins ++ bound ins,
      a.given → b.given → spell σ a = spell σ b → a = b)
    (legal : ∀ a ∈ reads ins ++ bound ins, Legal t σ a) :
    Isolated ins σ := by
  have here : ∀ e ∈ ins, ∀ n ∈ e.piece.names, n.at e ∈ reads ins ++ bound ins := by
    intro e he n hn
    simp only [Piece.names, reads, bound, Piece.allReads, List.mem_append, List.mem_flatMap,
      List.mem_map] at hn ⊢
    rcases hn with hn | hn
    · exact .inr ⟨e, he, n, hn, rfl⟩
    · exact .inl ⟨e, he, n, .inl hn, rfl⟩
  refine ⟨fun a ha b hb hg h => ?_, fun e he n hn hg hs => ?_, fun e he n hn hg hs => ?_,
    fun e he n hn hg hs => ?_⟩
  · have hb' := List.mem_append.mpr (.inr hb : b ∈ reads ins ∨ _)
    cases ga : a.given with
    | false =>
      cases a with
      | own s c => exact absurd h (own_ne_legal known ha (by simpa [Occ.given] using hg) (legal b hb'))
      | field | built => simp [Occ.given] at ga
    | true =>
      cases gb : b.given with
      | false =>
        cases b with
        | own s c => exact absurd h.symm (own_ne_legal known hb' ga (legal a ha))
        | field | built => simp [Occ.given] at gb
      | true => exact distinct a ha b hb' ga gb h
  · have ok := legal _ (here e he n (by simp [Piece.names, hn]))
    have all := (known e he).mem
    rcases at_given hg with ⟨hf, i, hi⟩ | ⟨i, hi⟩ <;> rw [hi] at ok hs
    · refine ok.1 ?_
      simp only [excluded, List.mem_append]
      exact .inl (.inl (.inr (List.mem_flatMap.mpr
        ⟨_, List.mem_filter.mpr ⟨all, List.any_eq_true.mpr ⟨n, hn, hf⟩⟩, hs⟩)))
    · exact ok.1 (List.mem_flatMap.mpr ⟨_, all, by
        simp only [List.mem_append]; exact .inr (.inl (.inl hs))⟩)
  · have ok := legal _ (here e he n (by simp [Piece.names, hn]))
    have all := (known e he).mem
    obtain ⟨f, hf', hheld⟩ := List.mem_flatMap.mp hs
    have allf := (known f hf').mem
    rcases at_given hg with ⟨hf, i, hi⟩ | ⟨i, hi⟩ <;> rw [hi] at ok hheld
    · have : t.bindsField = true :=
        List.any_eq_true.mpr ⟨_, all, List.any_eq_true.mpr ⟨n, hn, hf⟩⟩
      refine ok.1 (List.mem_append.mpr (.inr ?_))
      rw [ite_eq_left this]
      exact List.mem_flatMap.mpr ⟨_, allf, hheld⟩
    · exact ok.1 (List.mem_flatMap.mpr ⟨_, allf, by
        simp only [List.mem_append]; exact .inr (.inl (.inr hheld))⟩)
  · have ok := legal _ (here e he n hn)
    have all := (known e he).mem
    rcases at_given hg with ⟨hf, i, hi⟩ | ⟨i, hi⟩ <;> rw [hi] at ok hs
    · refine ok.1 ?_
      simp only [excluded, List.mem_append]
      exact .inl (.inr (List.mem_flatMap.mpr
        ⟨_, List.mem_filter.mpr ⟨all, List.any_eq_true.mpr ⟨n, hn, hf⟩⟩, hs⟩))
    · exact ok.1 (List.mem_flatMap.mpr ⟨_, all, by simp only [List.mem_append]; exact .inr (.inr hs)⟩)

/-! ## Nothing is refused needlessly -/

/-- A class with the host and one field called `x`, whose built names all differ from it. -/
structure Breaks (t : Template) (x : String) (ins : List Insertion) (σ : Spelling) : Prop where
  host : ∃ e ∈ ins, e.piece = t.host
  known : ∀ e ∈ ins, Known t e
  one : ∀ e ∈ ins, ∀ r, σ.field (e.field r) = x ∧ e.field r = 0
  apart : ∀ i, σ.built i ≠ x
  broken : ¬ Isolated ins σ

private def use (p : Piece) (copy : Option Nat := none) : Insertion := ⟨p, fun _ => 0, fun _ => 0, copy⟩

private def named (x : String) : Spelling := ⟨fun _ => x, fun _ => x ++ "_"⟩

private theorem breaks_of {t : Template} {x : String} (ins : List Insertion)
    (known : ∀ e ∈ ins, Known t e) (one : ∀ e ∈ ins, ∀ r, e.field r = 0)
    (broken : ¬ Isolated (use t.host :: ins) (named x)) :
    Breaks t x (use t.host :: ins) (named x) where
  host := ⟨_, List.mem_cons_self, rfl⟩
  known := by
    intro e he
    rcases List.mem_cons.mp he with rfl | he
    · exact .inl ⟨rfl, rfl⟩
    · exact known e he
  one := by
    intro e he r
    rcases List.mem_cons.mp he with rfl | he
    · exact ⟨rfl, rfl⟩
    · exact ⟨rfl, one e he r⟩
  apart := by
    intro i h
    have := congrArg String.length h
    simp [named, String.length_append] at this
  broken := broken

private theorem known_use {t : Template} {p : Piece} (hp : p ∈ t.all) : Known t (use p) := by
  rcases List.mem_cons.mp hp with rfl | hp
  · exact .inl ⟨rfl, rfl⟩
  · exact .inr hp

private theorem clash {ins : List Insertion} {x s : String} {c : Option Nat} {binder : Piece} {r : Nat}
    (binds : .field r ∈ binder.params ++ binder.locals) (hin : use binder ∈ ins)
    (h : .own s c ∈ reads ins ++ bound ins) (hs : spell (named x) (.own s c) = x) :
    ¬ Isolated ins (named x) := by
  intro iso
  have hb : Occ.field 0 ∈ bound ins :=
    List.mem_flatMap.mpr ⟨_, hin, List.mem_map.mpr ⟨_, binds, rfl⟩⟩
  exact Occ.noConfusion (iso.1 _ h _ hb (by simp [Occ.given]) hs)

private theorem at_uncopied {e : Insertion} {x : String} (h : e.copy = none) :
    Name.at e (.own x) = .own x none := by
  simp only [Name.at, h, ite_self]

/-- Each excluded name breaks some class with one field, if some piece binds a field's name. -/
theorem tight (t : Template) (binder : Piece) (hbinder : binder ∈ t.pieces) (r : Nat)
    (binds : .field r ∈ binder.params ++ binder.locals) (x : String) (hx : x ∈ excluded t) :
    ∃ ins σ, Breaks t x ins σ := by
  have hb : binder ∈ t.all := List.mem_cons_of_mem _ hbinder
  have two : ∀ p ∈ t.all, ∀ q ∈ t.all, ¬ Isolated [use t.host, use p, use q] (named x) →
      ∃ ins σ, Breaks t x ins σ := fun p hp q hq h =>
    ⟨_, _, breaks_of [use p, use q] (by simp [known_use hp, known_use hq]) (by simp [use]) h⟩
  rcases List.mem_append.mp hx with hx | hx
  · rcases List.mem_append.mp hx with hx | hx
    rcases List.mem_append.mp hx with hx | hx
    · obtain ⟨p, hp, hx⟩ := List.mem_flatMap.mp hx
      obtain ⟨n, hn, hs⟩ := List.mem_filterMap.mp hx
      have : n = .own x := by cases n <;> simp_all [Name.text?]
      subst this
      refine two binder hb p hp (clash (s := x) (c := none) binds (by simp) ?_ rfl)
      have hat : Name.at (use p) (.own x) = .own x none := at_uncopied rfl
      simp only [reads, bound, List.mem_append, List.mem_flatMap, List.mem_map] at hn ⊢
      rcases hn with hn | hn
      · exact .inr ⟨use p, by simp, _, hn, hat⟩
      · exact .inl ⟨use p, by simp, _, hn, hat⟩
    · obtain ⟨p, hp, hx⟩ := List.mem_flatMap.mp hx
      obtain ⟨hp, hr⟩ := List.mem_filter.mp hp
      obtain ⟨n, hn, hf⟩ := List.any_eq_true.mp hr
      refine two binder hb p hp fun iso => iso.2.1 (use p) (by simp) n hn ?_ ?_
      · cases n <;> simp_all [Name.isField, Name.at, Occ.given]
      · cases n <;> simp_all [Name.isField, Name.at, spell, named, use]
    · obtain ⟨p, hp, hx⟩ := List.mem_flatMap.mp hx
      obtain ⟨hp, hr⟩ := List.mem_filter.mp hp
      obtain ⟨n, hn, hf⟩ := List.any_eq_true.mp hr
      refine two binder hb p hp fun iso => iso.2.2.2 (use p) (by simp) n hn ?_ ?_
      · cases n <;> simp_all [Name.isField, Name.at, Occ.given]
      · cases n <;> simp_all [Name.isField, Name.at, spell, named, use]
  · split at hx
    · rename_i hbf
      obtain ⟨q, hq, hf⟩ := List.any_eq_true.mp hbf
      obtain ⟨n, hn, hf⟩ := List.any_eq_true.mp hf
      obtain ⟨p, hp, hx⟩ := List.mem_flatMap.mp hx
      refine two q hq p hp fun iso => iso.2.2.1 (use q) (by simp) n hn ?_ ?_
      · cases n <;> simp_all [Name.isField, Name.at, Occ.given]
      · have : spell (named x) (n.at (use q)) = x := by
          cases n <;> simp_all [Name.isField, Name.at, spell, named]
        rw [this]
        exact List.mem_flatMap.mpr ⟨use p, by simp, hx⟩
    · simp at hx

/-- Each excluded start begins some name that breaks a class with one field. -/
theorem tight_starts (t : Template) (binder : Piece) (hbinder : binder ∈ t.pieces) (r : Nat)
    (binds : .field r ∈ binder.params ++ binder.locals) (p : String) (hp : p ∈ starts t) :
    ∃ x ins σ, p.toList <+: x.toList ∧ Breaks t x ins σ := by
  obtain ⟨q, hq, hp⟩ := List.mem_flatMap.mp hp
  obtain ⟨s, hs, rfl⟩ := List.mem_map.mp hp
  obtain ⟨n, hn, hs⟩ := List.mem_filterMap.mp hs
  have : n = .own s := by cases n <;> simp_all [Name.text?]
  subst this
  refine ⟨spell (named "") (.own s (some 1)), _, _, ⟨(toString 1).toList, ?_⟩,
    breaks_of [use binder, use q (some 1)] ?_ (by simp [use])
      (clash (s := s) (c := some 1) binds (by simp) ?_ rfl)⟩
  · simp [spell, String.toList_append]
  · intro e he
    simp only [List.mem_cons, List.not_mem_nil, or_false] at he
    rcases he with rfl | rfl
    · exact .inr hbinder
    · exact .inr hq
  · refine List.mem_append.mpr (.inr (List.mem_flatMap.mpr ⟨use q (some 1), by simp, ?_⟩))
    exact List.mem_map.mpr ⟨_, List.mem_append.mpr (.inr hn), by simp [Name.at, use, hn]⟩

/-! ## A package's refusals -/

/-- The rule a package applies to field names before it generates anything. -/
structure Refusals where
  names : List String
  prefixes : List String

def Refusals.starts (r : Refusals) (name : String) : Bool :=
  r.prefixes.any fun start => start.toList.isPrefixOf name.toList

def Refusals.covers (r : Refusals) (name : String) : Bool := r.names.contains name || r.starts name

/-- Names the package still accepts although they can break the function. -/
def uncovered (t : Template) (r : Refusals) : List String :=
  (excluded t).filter fun name => !r.covers name

/-- Starts of such names. -/
def uncoveredStarts (t : Template) (r : Refusals) : List String :=
  (starts t).filter fun start => !r.starts start

/-- Names a template uses that end like a built one. -/
def endingClashes (t : Template) : List String :=
  (taken t).filter fun name => t.endings.any fun ending => ending.toList.isSuffixOf name.toList

/-- What a package file proves by evaluating the three lists above. -/
theorem isolated_of_covered (t : Template) (r : Refusals)
    (names : uncovered t r = []) (begins : uncoveredStarts t r = []) (ends : endingClashes t = [])
    (ins : List Insertion) (σ : Spelling)
    (known : ∀ e ∈ ins, Known t e)
    (distinct : ∀ a ∈ reads ins ++ bound ins, ∀ b ∈ reads ins ++ bound ins,
      a.given → b.given → spell σ a = spell σ b → a = b)
    (accepted : ∀ i, .field i ∈ reads ins ++ bound ins → r.covers (σ.field i) = false)
    (built : ∀ i, .built i ∈ reads ins ++ bound ins →
      (∃ ending ∈ t.endings, ending.toList <:+ (σ.built i).toList) ∧ Unmarked t (σ.built i)) :
    Isolated ins σ := by
  refine isolated t ins σ known distinct fun a ha => ?_
  cases a with
  | own => trivial
  | field i =>
    have ok := accepted i ha
    refine ⟨fun hx => ?_, fun p hp hpre => ?_⟩
    · have := List.filter_eq_nil_iff.mp names _ hx
      simp [ok] at this
    · have := List.filter_eq_nil_iff.mp begins _ hp
      simp only [Refusals.starts, Bool.not_eq_true', Bool.not_eq_false, List.any_eq_true,
        List.isPrefixOf_iff_prefix] at this
      obtain ⟨start, hs, h⟩ := this
      simp only [Refusals.covers, Bool.or_eq_false_iff] at ok
      have no := List.any_eq_false.mp ok.2 start hs
      exact no (List.isPrefixOf_iff_prefix.mpr (h.trans hpre))
  | built i =>
    obtain ⟨⟨ending, he, h⟩, unmarked⟩ := built i ha
    refine ⟨fun hx => ?_, unmarked⟩
    refine List.filter_eq_nil_iff.mp ends _ hx (List.any_eq_true.mpr ⟨ending, he, ?_⟩)
    exact List.isSuffixOf_iff_suffix.mpr h

end ConstructorNames
