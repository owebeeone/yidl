-- YIDL model proof candidate. Check this file with Lean before relying on it.
-- Input SHA-256 5995fcd70e9a0635786c6e1991fb80076b486d521bfe93704ca396cb46ed7509
-- Scope: one class of managed scalars, canonical indexed rows, abstract helper semantics.
-- Class dispatch, fact harvesting and correspondence to Python remain assumptions.
import Std

structure Store where
  current : Nat
  working : Option Nat
  deriving DecidableEq, Repr

inductive Event where
  | lookup (group : Nat)
  | entered
  | write (value : Nat)
  deriving DecidableEq, Repr

structure State where
  fields : Nat → Store
  cached : Nat → Bool
  trace : List Event

inductive Exit where
  | normal
  | returned (value : Nat)
  | runtimeError
  deriving DecidableEq, Repr

abbrev Step := State → Exit × State
def skipStep : Step := fun s => (.normal, s)
def seqStep (a b : Step) : Step := fun s =>
  match a s with
  | (.normal, t) => b t
  | other => other

inductive Stmt where
  | pass
  | ret (value : Nat)
  | fail
  | write (field value : Nat)

def writeField (f v : Nat) (s : State) : State :=
  { s with fields := fun i => if i = f then { s.fields f with working := some v } else s.fields i,
           trace := s.trace ++ [.write v] }

def denote : Stmt → Step
  | .pass => skipStep
  | .ret v => fun s => (.returned v, s)
  | .fail => fun s => (.runtimeError, s)
  | .write f v => fun s => (.normal, writeField f v s)

def run (xs : List Stmt) : Step := xs.foldr (fun x => seqStep (denote x)) skipStep

-- none = absent contribution, some [] = supplied empty payload.
def selectSite {α : Type} (fallback supplied : Option (List α)) :=
  supplied.orElse (fun _ => fallback)

structure Context where
  key : Nat → Nat
  active : Nat → Bool

def looked (s : State) (g : Nat) : State :=
  { s with cached := fun i => i == g || s.cached i, trace := s.trace ++ [.lookup g] }

def enterStep (next : Step) (s : State) :=
  next { s with trace := s.trace ++ [.entered] }

def guardTx (c : Context) (index : Nat) (next : Step) : Step := fun s =>
  let g := c.key index
  let t := looked s g
  if c.active g then enterStep next t else (.runtimeError, t)

def updateStep (c : Context) (second f v : Nat) : Step := fun s =>
  let slot := s.fields f
  if slot.working.getD slot.current == v then (.returned 0, s)
  else
    let g := c.key second
    let t := looked s g
    if c.active g then (.normal, writeField f v t) else (.runtimeError, t)

def setter (c : Context) (first second f v : Nat) :=
  guardTx c first (updateStep c second f v)

def initial : State := ⟨fun _ => ⟨0, none⟩, fun _ => false, []⟩

-- A bare return and fall-through both return None to a Python caller.
def observe (f : Nat) (out : Exit × State) :=
  (out.1 == .runtimeError, out.2.fields f, out.2.trace)

theorem leftId (a : Step) : seqStep skipStep a = a := rfl

theorem rightId (a : Step) : seqStep a skipStep = a := by
  funext s
  unfold seqStep
  cases a s with | mk e t => cases e <;> rfl

theorem associativity (a b c : Step) :
    seqStep (seqStep a b) c = seqStep a (seqStep b c) := by
  funext s
  unfold seqStep
  cases a s with | mk e t => cases e <;> rfl

theorem concatRun (xs ys : List Stmt) :
    run (xs ++ ys) = seqStep (run xs) (run ys) := by
  induction xs with
  | nil => rfl
  | cons x xs ih =>
    change seqStep (denote x) (run (xs ++ ys)) = _
    rw [ih, ← associativity]
    rfl

theorem stopRun (xs ys : List Stmt) (s t : State) (e : Exit)
    (h : run xs s = (e,t)) (abrupt : e ≠ .normal) :
    run (xs ++ ys) s = (e,t) := by
  rw [concatRun]
  unfold seqStep
  rw [h]
  cases e <;> simp_all

theorem selection (s : State) :
    (selectSite (some [Stmt.fail]) none).map (fun xs => (run xs s).1) = some .runtimeError ∧
    (selectSite (some [Stmt.fail]) (some [.pass])).map (fun xs => (run xs s).1) = some .normal ∧
    selectSite (α := Nat) none none = none ∧
    selectSite (α := Nat) none (some []) = some [] ∧
    (run [.write 0 1, .write 0 2] s).2.trace = (s.trace ++ [.write 1]) ++ [.write 2] :=
  by repeat first | constructor | rfl

theorem discarded (nested : Option (List Stmt)) :
    selectSite nested (some [.pass]) = some [.pass] := rfl

theorem fallbackCounterexample :
    ¬ (∀ payload, (selectSite (some [Stmt.fail]) payload).map
      (fun xs => (run xs initial).1) = some .runtimeError) := by
  intro h
  have bad := h (some [.pass])
  contradiction

def rejected (field : Nat) (s : State) (out : Exit × State) : Prop :=
  out.1 = .runtimeError ∧ out.2.fields field = s.fields field ∧
  Event.entered ∉ out.2.trace.drop s.trace.length

theorem inactive (c : Context) (owner : Nat → Nat) (f i : Nat)
    (wired : c.key i = owner f) (off : c.active (owner f) = false)
    (s : State) (next : Step) : rejected f s (guardTx c i next s) := by
  simp [guardTx, wired, off, rejected, looked]

theorem authorized (c : Context) (owner : Nat → Nat) (f i : Nat)
    (wired : c.key i = owner f) (on_ : c.active (owner f) = true)
    (s : State) (next : Step) :
    guardTx c i next s = enterStep next (looked s (owner f)) := by
  simp [guardTx, wired, on_]

theorem substitution (c : Context) (owner : Nat → Nat) (f i : Nat)
    (wired : c.key i = owner f) (off : c.active (owner f) = false)
    (s : State) (j v : Nat) :
    rejected f s (guardTx c i skipStep s) ∧
    rejected f s (setter c i j f v s) ∧
    rejected f s (guardTx c i (seqStep skipStep (run [.write f v])) s) :=
  ⟨inactive c owner f i wired off s _, inactive c owner f i wired off s (updateStep c j f v),
   inactive c owner f i wired off s _⟩

def unrelated : Context := ⟨id, fun g => g == 0⟩

theorem controls :
    let intact := guardTx unrelated 1 (denote .fail) initial
    let bypass := enterStep (denote .fail) (looked initial 1)
    intact.1 = bypass.1 ∧ intact.2.fields 0 = bypass.2.fields 0 ∧
    rejected 0 initial intact ∧ ¬ rejected 0 initial bypass ∧
    (denote .fail initial).1 ≠ (guardTx unrelated 0 skipStep initial).1 ∧
    (setter unrelated 0 1 0 0 initial).1 = .returned 0 ∧
    (setter unrelated 0 0 0 2 initial).2.fields 0 = ⟨0, some 2⟩ := by
  simp [rejected, guardTx, enterStep, unrelated, initial, looked, denote, setter,
    updateStep, writeField, skipStep]


theorem wrongFirst : ¬ rejected 0 initial (setter unrelated 0 1 0 0 initial) := by
  intro h
  have bad := h.1
  contradiction

theorem wrongBoth : ¬ rejected 0 initial (setter unrelated 0 0 0 2 initial) := by
  intro h
  have bad := h.2.1
  contradiction


namespace Open

-- Structural layer. Retain syntax and sites even when execution is unsupported.
inductive Shape where
  | block | scalar | positional | named | parameter | elifClause | identifier

structure Port where
  name : String
  shape : Shape
  path : List String

structure Source where
  name : String
  text : String
  locatedSyntax : String
  demands : List Port
  limitations : List String

inductive Tree where
  | fragment (source : Source)
  | bind (base : Tree) (name value : String)
  | insert (base : Tree) (path : List String) (order occurrence : Int) (child : Tree)

-- Conservative relation for syntax without an interpreter. Never evidence of safety.
def unknown (_ : Tree) (_ : State) (_ : Exit × State) : Prop := True

-- Local variables belong to one invocation, slots to shared state.
structure Frame where
  context : Context
  field : Nat
  proposed : Nat
  current : Nat
  candidate : Nat

abbrev Rest := Frame → Step
abbrev Block := Frame → Rest → Step

def finish : Rest := fun _ => skipStep
def start (c : Context) (field value : Nat) : Frame := ⟨c, field, value, 0, 0⟩
def execute (p : Block) (c : Context) (field value : Nat) : Step :=
  p (start c field value) finish

def nop : Block := fun a k => k a
def chain (p q : Block) : Block := fun a k => p a (fun b => q b k)
def choose (provided : Option Block) (fallback : Block) := provided.getD fallback
def ret : Block := fun _ _ s => (.returned 0, s)
def fail : Block := fun _ _ s => (.runtimeError, s)
def requireTx (i : Nat) : Block := fun a k => guardTx a.context i (k a)
def ensureTx (i : Nat) : Block := fun a k s =>
  let g := a.context.key i
  let t := looked s g
  if a.context.active g then k a t else (.runtimeError, t)
def readSlot : Block := fun a k s =>
  let slot := s.fields a.field
  k {a with current := slot.working.getD slot.current} s
def prepare : Block := fun a k => k {a with candidate := a.proposed}
def compareValues (yes no : Block) : Block := fun a k =>
  if a.current == a.candidate then yes a k else no a k
def store (value : Frame → Nat) : Block := fun a k s =>
  k a (writeField a.field (value a) s)

-- Contract defined independently of the generated terms.
def Protects (p : Block) (c : Context) (owner : Nat) : Prop :=
  ∀ (f v : Nat) (s : State), c.active owner = false →
    rejected f s (execute p c f v s)

theorem substitute (p : Block) (i : Nat) (c : Context) (owner : Nat)
    (wire : c.key i = owner) :
    Protects (chain (requireTx i) p) c owner :=
  fun f v s off => inactive c (fun _ => owner) f i wire off s (execute p c f v)

theorem enter (p : Block) (i : Nat) (c : Context) (owner : Nat)
    (wire : c.key i = owner) (on_ : c.active owner = true) (f v : Nat) (s : State) :
    execute (chain (requireTx i) p) c f v s =
      enterStep (execute p c f v) (looked s owner) :=
  authorized c (fun _ => owner) f i wire on_ s (execute p c f v)

theorem leftIdentity (p : Block) : chain nop p = p := rfl
theorem rightIdentity (p : Block) : chain p nop = p := rfl
theorem associate (x y z : Block) : chain (chain x y) z = chain x (chain y z) := rfl
theorem stopReturn (before after : Block) : chain before (chain ret after) = chain before ret := rfl
theorem stopError (before after : Block) : chain before (chain fail after) = chain before fail := rfl
theorem discard (p d : Block) : choose (some p) d = p := rfl

-- A required signature site cannot be closed by absence.
def signature : List (List String) → Option (List String)
  | [] => none
  | first :: rest => some (first ++ rest.flatten)

theorem signaturePresence : signature [] ≠ signature [[]] := by decide

end Open

namespace Yidl
open Open
def source_Root : Tree := .fragment ⟨"Root", "astichi_keep(VOID)\x0a@property\x0adef property_getter_name__astichi_arg__(self):\x0a    state = self._y_state\x0a    if state.astichi_ref(external=working_slot) is not VOID:\x0a        return state.astichi_ref(external=working_slot)\x0a    return state.astichi_ref(external=current_slot)\x0a\x0a@property_setter_target_name__astichi_arg__.setter\x0adef property_setter_name__astichi_arg__(self, value):\x0a    state = self._y_state\x0a    state._y_require_active_transaction(astichi_bind_external(tx_index))\x0a    if state.astichi_ref(external=working_slot) is not VOID:\x0a        current = state.astichi_ref(external=working_slot)\x0a    else:\x0a        current = state.astichi_ref(external=current_slot)\x0a    next_value = value\x0a    with astichi_hole(compare_guard) as astichi_fallback:\x0a        if current == next_value:\x0a            return\x0a    state._y_ensure_working_transaction(astichi_bind_external(tx_index))\x0a    state.astichi_ref(external=working_slot)._ = next_value", "Module(body=[Expr(value=Call(func=Name(id='astichi_keep', ctx=Load(), lineno=1, col_offset=0, end_lineno=1, end_col_offset=12), args=[Name(id='VOID', ctx=Load(), lineno=1, col_offset=13, end_lineno=1, end_col_offset=17)], keywords=[], lineno=1, col_offset=0, end_lineno=1, end_col_offset=18), lineno=1, col_offset=0, end_lineno=1, end_col_offset=18), FunctionDef(name='property_getter_name__astichi_arg__', args=arguments(posonlyargs=[], args=[arg(arg='self', lineno=3, col_offset=40, end_lineno=3, end_col_offset=44)], kwonlyargs=[], kw_defaults=[], defaults=[]), body=[Assign(targets=[Name(id='state', ctx=Store(), lineno=4, col_offset=4, end_lineno=4, end_col_offset=9)], value=Attribute(value=Name(id='self', ctx=Load(), lineno=4, col_offset=12, end_lineno=4, end_col_offset=16), attr='_y_state', ctx=Load(), lineno=4, col_offset=12, end_lineno=4, end_col_offset=25), lineno=4, col_offset=4, end_lineno=4, end_col_offset=25), If(test=Compare(left=Call(func=Attribute(value=Name(id='state', ctx=Load(), lineno=5, col_offset=7, end_lineno=5, end_col_offset=12), attr='astichi_ref', ctx=Load(), lineno=5, col_offset=7, end_lineno=5, end_col_offset=24), args=[], keywords=[keyword(arg='external', value=Name(id='working_slot', ctx=Load(), lineno=5, col_offset=34, end_lineno=5, end_col_offset=46), lineno=5, col_offset=25, end_lineno=5, end_col_offset=46)], lineno=5, col_offset=7, end_lineno=5, end_col_offset=47), ops=[IsNot()], comparators=[Name(id='VOID', ctx=Load(), lineno=5, col_offset=55, end_lineno=5, end_col_offset=59)], lineno=5, col_offset=7, end_lineno=5, end_col_offset=59), body=[Return(value=Call(func=Attribute(value=Name(id='state', ctx=Load(), lineno=6, col_offset=15, end_lineno=6, end_col_offset=20), attr='astichi_ref', ctx=Load(), lineno=6, col_offset=15, end_lineno=6, end_col_offset=32), args=[], keywords=[keyword(arg='external', value=Name(id='working_slot', ctx=Load(), lineno=6, col_offset=42, end_lineno=6, end_col_offset=54), lineno=6, col_offset=33, end_lineno=6, end_col_offset=54)], lineno=6, col_offset=15, end_lineno=6, end_col_offset=55), lineno=6, col_offset=8, end_lineno=6, end_col_offset=55)], orelse=[], lineno=5, col_offset=4, end_lineno=6, end_col_offset=55), Return(value=Call(func=Attribute(value=Name(id='state', ctx=Load(), lineno=7, col_offset=11, end_lineno=7, end_col_offset=16), attr='astichi_ref', ctx=Load(), lineno=7, col_offset=11, end_lineno=7, end_col_offset=28), args=[], keywords=[keyword(arg='external', value=Name(id='current_slot', ctx=Load(), lineno=7, col_offset=38, end_lineno=7, end_col_offset=50), lineno=7, col_offset=29, end_lineno=7, end_col_offset=50)], lineno=7, col_offset=11, end_lineno=7, end_col_offset=51), lineno=7, col_offset=4, end_lineno=7, end_col_offset=51)], decorator_list=[Name(id='property', ctx=Load(), lineno=2, col_offset=1, end_lineno=2, end_col_offset=9)], type_params=[], lineno=3, col_offset=0, end_lineno=7, end_col_offset=51), FunctionDef(name='property_setter_name__astichi_arg__', args=arguments(posonlyargs=[], args=[arg(arg='self', lineno=10, col_offset=40, end_lineno=10, end_col_offset=44), arg(arg='value', lineno=10, col_offset=46, end_lineno=10, end_col_offset=51)], kwonlyargs=[], kw_defaults=[], defaults=[]), body=[Assign(targets=[Name(id='state', ctx=Store(), lineno=11, col_offset=4, end_lineno=11, end_col_offset=9)], value=Attribute(value=Name(id='self', ctx=Load(), lineno=11, col_offset=12, end_lineno=11, end_col_offset=16), attr='_y_state', ctx=Load(), lineno=11, col_offset=12, end_lineno=11, end_col_offset=25), lineno=11, col_offset=4, end_lineno=11, end_col_offset=25), Expr(value=Call(func=Attribute(value=Name(id='state', ctx=Load(), lineno=12, col_offset=4, end_lineno=12, end_col_offset=9), attr='_y_require_active_transaction', ctx=Load(), lineno=12, col_offset=4, end_lineno=12, end_col_offset=39), args=[Call(func=Name(id='astichi_bind_external', ctx=Load(), lineno=12, col_offset=40, end_lineno=12, end_col_offset=61), args=[Name(id='tx_index', ctx=Load(), lineno=12, col_offset=62, end_lineno=12, end_col_offset=70)], keywords=[], lineno=12, col_offset=40, end_lineno=12, end_col_offset=71)], keywords=[], lineno=12, col_offset=4, end_lineno=12, end_col_offset=72), lineno=12, col_offset=4, end_lineno=12, end_col_offset=72), If(test=Compare(left=Call(func=Attribute(value=Name(id='state', ctx=Load(), lineno=13, col_offset=7, end_lineno=13, end_col_offset=12), attr='astichi_ref', ctx=Load(), lineno=13, col_offset=7, end_lineno=13, end_col_offset=24), args=[], keywords=[keyword(arg='external', value=Name(id='working_slot', ctx=Load(), lineno=13, col_offset=34, end_lineno=13, end_col_offset=46), lineno=13, col_offset=25, end_lineno=13, end_col_offset=46)], lineno=13, col_offset=7, end_lineno=13, end_col_offset=47), ops=[IsNot()], comparators=[Name(id='VOID', ctx=Load(), lineno=13, col_offset=55, end_lineno=13, end_col_offset=59)], lineno=13, col_offset=7, end_lineno=13, end_col_offset=59), body=[Assign(targets=[Name(id='current', ctx=Store(), lineno=14, col_offset=8, end_lineno=14, end_col_offset=15)], value=Call(func=Attribute(value=Name(id='state', ctx=Load(), lineno=14, col_offset=18, end_lineno=14, end_col_offset=23), attr='astichi_ref', ctx=Load(), lineno=14, col_offset=18, end_lineno=14, end_col_offset=35), args=[], keywords=[keyword(arg='external', value=Name(id='working_slot', ctx=Load(), lineno=14, col_offset=45, end_lineno=14, end_col_offset=57), lineno=14, col_offset=36, end_lineno=14, end_col_offset=57)], lineno=14, col_offset=18, end_lineno=14, end_col_offset=58), lineno=14, col_offset=8, end_lineno=14, end_col_offset=58)], orelse=[Assign(targets=[Name(id='current', ctx=Store(), lineno=16, col_offset=8, end_lineno=16, end_col_offset=15)], value=Call(func=Attribute(value=Name(id='state', ctx=Load(), lineno=16, col_offset=18, end_lineno=16, end_col_offset=23), attr='astichi_ref', ctx=Load(), lineno=16, col_offset=18, end_lineno=16, end_col_offset=35), args=[], keywords=[keyword(arg='external', value=Name(id='current_slot', ctx=Load(), lineno=16, col_offset=45, end_lineno=16, end_col_offset=57), lineno=16, col_offset=36, end_lineno=16, end_col_offset=57)], lineno=16, col_offset=18, end_lineno=16, end_col_offset=58), lineno=16, col_offset=8, end_lineno=16, end_col_offset=58)], lineno=13, col_offset=4, end_lineno=16, end_col_offset=58), Assign(targets=[Name(id='next_value', ctx=Store(), lineno=17, col_offset=4, end_lineno=17, end_col_offset=14)], value=Name(id='value', ctx=Load(), lineno=17, col_offset=17, end_lineno=17, end_col_offset=22), lineno=17, col_offset=4, end_lineno=17, end_col_offset=22), With(items=[withitem(context_expr=Call(func=Name(id='astichi_hole', ctx=Load(), lineno=18, col_offset=9, end_lineno=18, end_col_offset=21), args=[Name(id='compare_guard', ctx=Load(), lineno=18, col_offset=22, end_lineno=18, end_col_offset=35)], keywords=[], lineno=18, col_offset=9, end_lineno=18, end_col_offset=36), optional_vars=Name(id='astichi_fallback', ctx=Store(), lineno=18, col_offset=40, end_lineno=18, end_col_offset=56))], body=[If(test=Compare(left=Name(id='current', ctx=Load(), lineno=19, col_offset=11, end_lineno=19, end_col_offset=18), ops=[Eq()], comparators=[Name(id='next_value', ctx=Load(), lineno=19, col_offset=22, end_lineno=19, end_col_offset=32)], lineno=19, col_offset=11, end_lineno=19, end_col_offset=32), body=[Return(lineno=20, col_offset=12, end_lineno=20, end_col_offset=18)], orelse=[], lineno=19, col_offset=8, end_lineno=20, end_col_offset=18)], lineno=18, col_offset=4, end_lineno=20, end_col_offset=18), Expr(value=Call(func=Attribute(value=Name(id='state', ctx=Load(), lineno=21, col_offset=4, end_lineno=21, end_col_offset=9), attr='_y_ensure_working_transaction', ctx=Load(), lineno=21, col_offset=4, end_lineno=21, end_col_offset=39), args=[Call(func=Name(id='astichi_bind_external', ctx=Load(), lineno=21, col_offset=40, end_lineno=21, end_col_offset=61), args=[Name(id='tx_index', ctx=Load(), lineno=21, col_offset=62, end_lineno=21, end_col_offset=70)], keywords=[], lineno=21, col_offset=40, end_lineno=21, end_col_offset=71)], keywords=[], lineno=21, col_offset=4, end_lineno=21, end_col_offset=72), lineno=21, col_offset=4, end_lineno=21, end_col_offset=72), Assign(targets=[Attribute(value=Call(func=Attribute(value=Name(id='state', ctx=Load(), lineno=22, col_offset=4, end_lineno=22, end_col_offset=9), attr='astichi_ref', ctx=Load(), lineno=22, col_offset=4, end_lineno=22, end_col_offset=21), args=[], keywords=[keyword(arg='external', value=Name(id='working_slot', ctx=Load(), lineno=22, col_offset=31, end_lineno=22, end_col_offset=43), lineno=22, col_offset=22, end_lineno=22, end_col_offset=43)], lineno=22, col_offset=4, end_lineno=22, end_col_offset=44), attr='_', ctx=Store(), lineno=22, col_offset=4, end_lineno=22, end_col_offset=46)], value=Name(id='next_value', ctx=Load(), lineno=22, col_offset=49, end_lineno=22, end_col_offset=59), lineno=22, col_offset=4, end_lineno=22, end_col_offset=59)], decorator_list=[Attribute(value=Name(id='property_setter_target_name__astichi_arg__', ctx=Load(), lineno=9, col_offset=1, end_lineno=9, end_col_offset=43), attr='setter', ctx=Load(), lineno=9, col_offset=1, end_lineno=9, end_col_offset=50)], type_params=[], lineno=10, col_offset=0, end_lineno=22, end_col_offset=59)], type_ignores=[])", [⟨"compare_guard", .block, []⟩, ⟨"current_slot", .scalar, []⟩, ⟨"property_getter_name", .identifier, []⟩, ⟨"property_setter_name", .identifier, []⟩, ⟨"property_setter_target_name", .identifier, []⟩, ⟨"tx_index", .scalar, []⟩, ⟨"working_slot", .scalar, []⟩], ["setter body only, getter and property dispatch are external"]⟩
def piece_Root (key_tx_index : Nat) (hole_compare_guard : Option Block) : Block :=
  (chain (requireTx key_tx_index) (chain readSlot (chain prepare (chain (choose hole_compare_guard (chain (compareValues (chain ret nop) nop) nop)) (chain (ensureTx key_tx_index) (chain (store Frame.candidate) nop))))))
def tree0 : Tree := source_Root
def model_stage0 (index_root_tx_index : Nat) (fill_root_compare_guard : Option Block) : Block := (piece_Root index_root_tx_index fill_root_compare_guard)

def remainder (key_tx_index : Nat) (hole_compare_guard : Option Block) : Block :=
  (chain readSlot (chain prepare (chain (choose hole_compare_guard (chain (compareValues (chain ret nop) nop) nop)) (chain (ensureTx key_tx_index) (chain (store Frame.candidate) nop)))))

theorem openGuard (i : Nat) (h : Option Block) (c : Context) (g : Nat)
    (wire : c.key i = g) : Protects (model_stage0 i h) c g :=
  substitute (remainder i h) i c g wire

theorem activeGuard (i : Nat) (h : Option Block) (c : Context) (g : Nat)
    (wire : c.key i = g) (on_ : c.active g = true) (f v : Nat) (s : State) :
    execute (model_stage0 i h) c f v s =
      enterStep (execute (remainder i h) c f v) (looked s g) :=
  enter (remainder i h) i c g wire on_ f v s

def source_Identity : Tree := .fragment ⟨"Identity", "if astichi_pass(current, outer_bind=True) is astichi_pass(\x0a    next_value,\x0a    outer_bind=True,\x0a):\x0a    return", "Module(body=[If(test=Compare(left=Call(func=Name(id='astichi_pass', ctx=Load(), lineno=1, col_offset=3, end_lineno=1, end_col_offset=15), args=[Name(id='current', ctx=Load(), lineno=1, col_offset=16, end_lineno=1, end_col_offset=23)], keywords=[keyword(arg='outer_bind', value=Constant(value=True, lineno=1, col_offset=36, end_lineno=1, end_col_offset=40), lineno=1, col_offset=25, end_lineno=1, end_col_offset=40)], lineno=1, col_offset=3, end_lineno=1, end_col_offset=41), ops=[Is()], comparators=[Call(func=Name(id='astichi_pass', ctx=Load(), lineno=1, col_offset=45, end_lineno=1, end_col_offset=57), args=[Name(id='next_value', ctx=Load(), lineno=2, col_offset=4, end_lineno=2, end_col_offset=14)], keywords=[keyword(arg='outer_bind', value=Constant(value=True, lineno=3, col_offset=15, end_lineno=3, end_col_offset=19), lineno=3, col_offset=4, end_lineno=3, end_col_offset=19)], lineno=1, col_offset=45, end_lineno=4, end_col_offset=1)], lineno=1, col_offset=3, end_lineno=4, end_col_offset=1), body=[Return(lineno=5, col_offset=4, end_lineno=5, end_col_offset=10)], orelse=[], lineno=1, col_offset=0, end_lineno=5, end_col_offset=10)], type_ignores=[])", [⟨"current", .identifier, []⟩, ⟨"next_value", .identifier, []⟩], ["line 1: unsupported effect or binding if astichi_pass(current, outer_bind=True) is astichi_pass(next_value, outer_bind=True):\x0a    return"]⟩
def effects_Identity := unknown source_Identity


-- A class has an ordered table of group identifiers. Slot and field identities
-- are abstract. A field's declared group is independent of its contribution.
structure Field where
  id : Nat
  group : Nat
  compare : String

def context (keys : List Nat) (active : Nat → Bool) : Context :=
  ⟨fun i => keys[i]?.getD 0, active⟩

-- Lowered from the selected contribution and comparison matcher.
def txIndex (keys : List Nat) (field : Field) : Nat := keys.idxOf field.group

def comparison (field : Field) (inserted : Block) : Option Block :=
  if field.compare == "identity" then some inserted else none

def produce (keys : List Nat) (field : Field) (inserted : Block) : Block :=
  model_stage0 (txIndex keys field) (comparison field inserted)

def assemble (keys : List Nat) (fields : List Field) (inserted : Field → Block) :=
  fields.map fun f => (f.id, produce keys f (inserted f))

-- Derived from the declaration, not from txIndex or produce.
def rejects (p : Block) (c : Context) (f : Field) : Prop :=
  ∀ v s, c.active f.group = false → rejected f.id s (execute p c f.id v s)

def enters (p rest : Block) (c : Context) (f : Field) : Prop :=
  ∀ v s, c.active f.group = true →
    execute p c f.id v s = enterStep (execute rest c f.id v) (looked s f.group)


-- Prove index resolution for any ordering of a table containing this group.
theorem indexOf_declared (keys : List Nat) (active : Nat → Bool) (g : Nat)
    (present : g ∈ keys) :
    (context keys active).key (keys.idxOf g) = g := by
  have h := List.idxOf_lt_length_of_mem present
  simp [context, List.getElem?_eq_getElem h, List.getElem_idxOf h]

-- The selected external binding must discharge this premise without assuming it.
theorem wired (keys : List Nat) (active : Nat → Bool) (f : Field)
    (present : f.group ∈ keys) :
    (context keys active).key (txIndex keys f) = f.group :=
  indexOf_declared keys active f.group present

theorem covers (keys : List Nat) (fields : List Field) (inserted : Field → Block) :
    (assemble keys fields inserted).map Prod.fst = fields.map Field.id := by
  simp [assemble, Function.comp_def]

#print axioms covers


namespace ManagedFields
structure Row where
  field : Field
  keys : List Nat
  active : Nat → Bool
  inserted : Block

def Valid (r : Row) := r.field.group ∈ r.keys
def FieldId (r : Row) := r.field.id
def FieldOwner (r : Row) := context r.keys r.active
def TxKeyKey (r : Row) := r.field.group
def Compare (r : Row) := r.field.compare
end ManagedFields

structure Subject where
  id : Nat
  body : Block
  rest : Block

def DefaultSetter (r : ManagedFields.Row) (id : Nat) : Subject :=
  ⟨id, produce r.keys r.field r.inserted,
   remainder (txIndex r.keys r.field) (comparison r.field r.inserted)⟩

def RuntimeError := Exit.runtimeError
def RejectsWithoutTransaction (s : Subject) (c : Context) (g : Nat) (err : Exit) :=
  err = Exit.runtimeError ∧ rejects s.body c ⟨s.id, g, ""⟩
def ReachesEditWhenAuthorised (s : Subject) (c : Context) (g : Nat) :=
  enters s.body s.rest c ⟨s.id, g, ""⟩

theorem GuardedSetter.RejectsWithoutTransaction
    (r : ManagedFields.Row) (h : ManagedFields.Valid r) :
    RejectsWithoutTransaction (DefaultSetter r r.field.id)
      (context r.keys r.active) r.field.group RuntimeError :=
  ⟨rfl, openGuard _ (comparison r.field r.inserted) _ _
    (wired r.keys r.active r.field h) r.field.id⟩

theorem GuardedSetter.ReachesEditWhenAuthorised
    (r : ManagedFields.Row) (h : ManagedFields.Valid r) :
    ReachesEditWhenAuthorised (DefaultSetter r r.field.id)
      (context r.keys r.active) r.field.group :=
  fun v s granted => activeGuard _ (comparison r.field r.inserted) _ _
    (wired r.keys r.active r.field h) granted r.field.id v s

-- ManagedFields obligation RejectInactiveWrite, declared on line 29.
-- ManagedDefaultFacadeProperty offers GuardedSetter when True.
theorem verify_RejectInactiveWrite (row : ManagedFields.Row)
    (valid : ManagedFields.Valid row) (_applies : True) :
    (((True))) ∧
    ((RejectsWithoutTransaction (DefaultSetter row (ManagedFields.FieldId row)) (ManagedFields.FieldOwner row) (ManagedFields.TxKeyKey row) RuntimeError) ∧ (ReachesEditWhenAuthorised (DefaultSetter row (ManagedFields.FieldId row)) (ManagedFields.FieldOwner row) (ManagedFields.TxKeyKey row))) := by
  have coverage : ((True)) := by grind
  refine ⟨coverage, ?_⟩
  exact ⟨by apply GuardedSetter.RejectsWithoutTransaction row valid <;> grind, by apply GuardedSetter.ReachesEditWhenAuthorised row valid <;> grind⟩
#print axioms verify_RejectInactiveWrite
end Yidl
