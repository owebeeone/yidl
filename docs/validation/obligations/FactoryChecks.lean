import Std
namespace Factory

-- Effective declarations for a single class. A factory with no
-- arguments has some [], distinct from no factory.
structure Field where
  name : String
  args : Option (List String) := none
  init : Bool := true
  hasDefault : Bool := false
  initVar : Bool := false
  staticField : Bool := false
  allowSelf : Bool := false

def available (consumer provider : Field) : Bool :=
  (provider.init || provider.hasDefault || provider.args.isSome) &&
  !(consumer.staticField && provider.initVar)

def injection (c : Field) (p : String) : Bool :=
  p == "cls" || (p == "self" && c.allowSelf)

def ordinary (p : String) : Bool :=
  !["cls", "self", "current", "working"].contains p

def known (fields : List Field) (c : Field) (p : String) : Bool :=
  injection c p || (ordinary p && fields.any fun d =>
    d.name == p && available c d)

def checked (fields : List Field) (rank : String → Nat) : Bool :=
  (fields.all fun d => !d.initVar || d.init || d.hasDefault || d.args.isSome) &&
  (fields.map Field.name).eraseDups.length == fields.length &&
  fields.all fun c => (c.args.getD []).all fun p =>
    known fields c p && fields.all fun d =>
      !(ordinary p && d.name == p && d.args.isSome) || rank p < rank c.name

def Edge (fields : List Field) (a b : String) : Prop :=
  ∃ c ∈ fields, c.name = b ∧ a ∈ c.args.getD [] ∧ ordinary a = true ∧
    ∃ d ∈ fields, d.name = a ∧ d.args.isSome = true

inductive Path (fields : List Field) : String → String → Prop where
  | step {a b} : Edge fields a b → Path fields a b
  | join {a b c} : Path fields a b → Path fields b c → Path fields a c
end Factory

namespace Factory
variable {fields : List Field} {rank : String → Nat}

theorem initOnly (ok : checked fields rank = true)
    (d : Field) (hd : d ∈ fields) (input : d.initVar = true) (hidden : d.init = false) :
    d.hasDefault = true ∨ d.args.isSome = true := by
  simp only [checked, Bool.and_eq_true, List.all_eq_true] at ok
  simpa [input, hidden] using ok.1.1 d hd

theorem resolves (ok : checked fields rank = true)
    (c : Field) (hc : c ∈ fields) (p : String) (hp : p ∈ c.args.getD []) :
    injection c p = true ∨
    (ordinary p = true ∧ ∃ d ∈ fields, d.name = p ∧ available c d = true) := by
  simp only [checked, Bool.and_eq_true, List.all_eq_true] at ok
  have h := (ok.2 c hc p hp).1
  simpa [known] using h
end Factory

namespace Factory
variable {fields : List Field} {rank : String → Nat}

theorem increases (ok : checked fields rank = true) {a b : String}
    (path : Path fields a b) : rank a < rank b := by
  induction path with
  | step edge =>
    obtain ⟨c,hc,rfl,hp,ordinaryName,d,hd,eq,hasFactory⟩ := edge
    simp only [checked, Bool.and_eq_true, List.all_eq_true] at ok
    have order := (ok.2 c hc _ hp).2 d hd
    simpa [ordinaryName, eq, hasFactory] using order
  | join _ _ left right => exact Nat.lt_trans left right

theorem noCycle (ok : checked fields rank = true) (a : String) :
    ¬ Path fields a a :=
  fun path => Nat.lt_irrefl _ (increases ok path)
end Factory

open Factory
def rank (name : String) : Nat := ["height", "volume"].idxOf name
def input : Field := { name := "area", initVar := true }
def height : Field := { name := "height", args := some ["area", "cls"] }
def volume : Field := { name := "volume", args := some ["height"] }

example : checked [{input with init := false}] rank = false := by decide
example : checked [{input with init := false, hasDefault := true}] rank = true := by decide
example : checked [{input with init := false, args := some []}] rank = true := by decide
example : checked [volume, height, input] rank = true := by decide
example : checked [volume, input] rank = false := by decide
example : checked [volume, {height with args := some ["volume"]}] rank = false := by decide
example : checked [{height with args := some ["height"]}] rank = false := by decide
example : checked [height, {input with init := false}] rank = false := by decide
example : checked [{height with staticField := true}, input] rank = false := by decide
example : checked [{height with args := some ["self"]}] rank = false := by decide
example : checked [{height with args := some ["self"], allowSelf := true}] rank = true := by decide
example : checked [{height with args := some ["current"]}] rank = false := by decide
#print axioms Factory.initOnly
#print axioms Factory.resolves
#print axioms Factory.noCycle
