"""Construct a checked witness against an intentionally misbound YIDL contribution."""

from generate import HERE, definitions
from production import Production, require


def wrong_group(source: str) -> str:
    original = "external tx_index = TxIndex"
    require(source.count(original) == 1, "expected one index binding")
    return source.replace(original, "external tx_index = 0")


def witness(source: str) -> str:
    plan = Production.resolve(source)
    return definitions(plan, source) + """
-- Deliberately faulty contribution. Field 1 belongs to audit (group 1).
-- Only the default transaction (group 0) is active.
def auditField : Field := ⟨1, 1, "equality"⟩
def wrongContext : Context := context [0, 1] (fun g => g == 0)
def auditSetter := produce [0, 1] auditField nop

theorem wrongGroup :
    wrongContext.active auditField.group = false ∧
    ¬ rejects auditSetter wrongContext auditField ∧
    (execute auditSetter wrongContext 1 0 initial).1 = .returned 0 ∧
    (execute auditSetter wrongContext 1 7 initial).2.fields 1 = ⟨0, some 7⟩ := by
  refine ⟨rfl, ?_, rfl, rfl⟩
  intro protects
  have bad := (protects 0 initial rfl).1
  contradiction

#print axioms wrongGroup
end Yidl
"""


if __name__ == "__main__":
    source = wrong_group((HERE / "Managed.yidl").read_text())
    (HERE / "WrongGroup.lean").write_text(witness(source))
