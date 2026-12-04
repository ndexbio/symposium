"""The extraction procedure, as text: "What `import_method` must say" lists the six things an
import states, the source publication first, linked by address. No container is needed."""

from suite import REPO

EXTRACTION = REPO / "tools" / "sop" / "extraction.md"
HEADING = "### What `import_method` must say"
ITEMS = [
    "Source",
    "Verification",
    "SELECTED",
    "DROPPED",
    "RENDERING",
    "IMAGES ARE NOT HERE",
]


def section() -> str:
    """The procedure's "What `import_method` must say", up to the next heading."""
    text = EXTRACTION.read_text(encoding="utf-8")
    assert text.count(f"\n{HEADING}\n") == 1
    return text.split(f"\n{HEADING}\n", 1)[1].split("\n#", 1)[0]


def test_import_method_lists_six_things_source_first():
    body = section()
    assert "Six things, all of them:" in body
    items = [
        line.split("**")[1] for line in body.splitlines() if line.startswith("- **")
    ]
    assert items == ITEMS


def test_source_is_linked_by_address():
    source = next(
        line for line in section().split("\n- ") if line.startswith("**Source**")
    )
    assert "linked by address" in source
    assert "(@<name>)" in source
