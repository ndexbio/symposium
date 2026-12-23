"""Where a session's folder is documented, as text: the skill's documents name a session's folder
only as the `directory` `/symposium use` lists for it, and each file in one by the field of the
command that wrote it, so no document the release zip ships spells out the layout under
`~/.symposium/`. The layout is documented once, in sessions.py, the module that keeps it. No
build and no server are needed: the shipped set is the one tools/bundle.py packs."""

import re
import sys

from suite import REPO

sys.path.insert(0, str(REPO / "tools"))
import bundle  # noqa: E402

SKILL_MD = REPO / "skills" / "symposium" / "SKILL.md"
SESSIONS_PY = REPO / "skills" / "symposium" / "scripts" / "sessions.py"
# a path into the session layout; `~/.symposium/data-server-local/` is the local data server's
# Docker volume, which its `docker run` names, not a session
LAYOUT = re.compile(r"\.symposium/(member|current|keys|gate)\b|\.symposium/admin\b")
RULE = (
    "A session's folder is the `directory` `use` gives for it, and a command opens only the "
    "folder of the user context it works as."
)


def shipped_documents() -> dict:
    """zip path -> text, for every document the release zip ships: everything but code."""
    out = {}
    for name, source in bundle.Bundle().entries().items():
        if name.endswith(".py"):
            continue
        data = source if isinstance(source, bytes) else source.read_bytes()
        try:
            out[name] = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
    return out


def test_skill_md_scopes_a_session_folder_to_its_user_context():
    text = " ".join(SKILL_MD.read_text(encoding="utf-8").split())
    assert RULE in text


def test_no_shipped_document_spells_out_the_session_layout():
    found = {
        name: sorted({m.group(0) for m in LAYOUT.finditer(text)})
        for name, text in shipped_documents().items()
        if LAYOUT.search(text)
    }
    assert not found, found


def test_sessions_py_documents_the_layout():
    doc = SESSIONS_PY.read_text(encoding="utf-8").split('"""', 2)[1]
    for path in (
        "~/.symposium/admin/admin/<handle>/",
        "~/.symposium/admin/<community>/<handle>/",
        "~/.symposium/member/<community>/<handle>/",
        "`<handle>@<host>/`",
        "~/.symposium/current/<pid>.json",
        "~/.symposium/keys/",
        "~/.symposium/gate/",
        "~/.symposium/data-server-local/",
    ):
        assert path in doc, path
    for field in ("`invite_files`", "`public_key_file`", "`key_file`"):
        assert field in doc, field


def test_the_skill_says_what_to_do_for_each_key_error():
    skill = (REPO / "skills" / "symposium" / "SKILL.md").read_text()
    section = skill.split("### A key that cannot be opened\n")[1].split("\n### ")[0]
    rows = {
        line.split("|")[1].strip(): line
        for line in section.splitlines()
        if line.startswith("| `") and "Meaning" not in line
    }
    assert set(rows) == {
        "`retry_unlock`",
        "`no_valid_passphrase`",
        "`invalid_key_file`",
    }
    assert "run the same command again" in rows["`retry_unlock`"]
    assert "do not retry" in rows["`no_valid_passphrase`"]
    assert "rebind" in rows["`no_valid_passphrase`"]
    assert "4 = the\nsession's key cannot be opened" in skill
