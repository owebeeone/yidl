"""Proof declarations live on the concept, separately from executable resources."""

import pytest

from yidl.concept_parser import YidlSymbolError, compile_yidl_files

SOURCE = """
concept Rules {
    property Key: str
    property Kind: str
    record Item { Key Kind }
    collection Items: Item identity Key many
    resource Piece = template "pass"
    contribution AddItem = Piece {
        target body { build /Root }
        prove Special[Key] using Required[Key]
        prove Required[Key] using MyLibrary.ByConstruction
    }
    obligation Special(item: Items) where Kind == "special" {
        subject MyLibrary.Subject(item.Key)
        require Matches(item.Kind, True)
    }
    obligation Required(row: Items) {
        subject MyLibrary.Subject(row.Key)
        require Matches(row.Kind, True)
        require IsTotal()
    }
}
"""


def compile_rules(source: str = SOURCE):
    return compile_yidl_files({"rules.yidl": source}, "rules.yidl").concepts["Rules"]


def test_inheritance_and_proof_order() -> None:
    module = compile_yidl_files(
        {"rules.yidl": SOURCE + "concept Derived extends Rules {}"}, "rules.yidl"
    )
    concept = module.concepts["Derived"]
    assert [goal.name for goal in concept.proofs.ordered()] == ["Required", "Special"]
    assert len(concept.proofs.offers) == 2
    assert concept.proofs.obligations["Special"].conditions
    assert concept.proofs.obligations["Required"].subject.name == "MyLibrary.Subject"
    assert len(concept.proofs.obligations["Required"].requirements) == 2


@pytest.mark.parametrize(
    "before,after,message",
    [
        ("using Required[Key]", "using Special[Key]", "cycle"),
        ("using Required[Key]", "using Unknown[Key]", "Unknown"),
        ("prove Required[Key]", "prove Required[Kind]", "Key"),
        ("item.Key", "item.Missing", "Missing"),
        ("item.Key", "absent.Key", "absent"),
        ("where Kind ==", "where Bad ==", "Bad"),
        ("obligation Special", "obligation Required", "duplicate"),
        (
            "prove Special[Key]",
            "prove Special[Key] using Rule prove Special[Key]",
            "duplicate",
        ),
        ("subject MyLibrary.Subject(item.Key)", "subject Wrong(item.Key)", "subject"),
        ("require Matches(item.Kind, True)", "require Unrelated()", "entail"),
    ],
)
def test_invalid_obligation(before: str, after: str, message: str) -> None:
    with pytest.raises(YidlSymbolError, match=message):
        compile_rules(SOURCE.replace(before, after))


def test_unmet_requirement_is_retained_without_offer() -> None:
    concept = compile_rules(
        SOURCE.replace("prove Required[Key] using MyLibrary.ByConstruction", "")
    )
    assert "Required" in concept.proofs.obligations
    assert not concept.proofs.for_goal("Required")


def test_lean_production_composition_across_yidl_imports() -> None:
    module = compile_yidl_files(
        {
            "base.yidl": """export concept Library
        concept Library {
            production Numbers -> lean { emit "def n : Nat := 2" }
            production Left -> lean { apply Numbers emit "def left := n" }
            production Right -> lean { apply Numbers emit "def right := n" }
        }""",
            "app.yidl": """import "base.yidl" as lib
        concept Example extends lib.Library {
            production Combined -> lean {
                apply Left
                apply Right
                emit "example : left = right := rfl"
            }
        }""",
        },
        "app.yidl",
    )
    lean = module.concepts["Example"].proofs.render("Combined")
    assert lean.count("def n : Nat") == 1
    assert (
        lean.index("def n")
        < lean.index("def left")
        < lean.index("def right")
        < lean.index("example")
    )


def test_circular_lean_productions_rejected() -> None:
    with pytest.raises(YidlSymbolError, match="cycle"):
        compile_rules(
            "concept Rules { production A -> lean { apply B } production B -> lean { apply A } }"
        )


def test_declaration_drives_goals_even_if_an_offer_is_missing() -> None:
    from yidl.lean import emit_lean

    empty = compile_rules(
        SOURCE.replace("prove Required[Key] using MyLibrary.ByConstruction", "")
    )
    with pytest.raises(ValueError, match="proof offer"):
        emit_lean(empty)
