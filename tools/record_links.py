"""A record copy read from a folder, and the links between its artifacts.

`load_record` reads the artifacts of a record copy. The links are resolved by
`symposium_rules.links`, which the data server shares.
"""

from __future__ import annotations

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from symposium_rules.links import (  # noqa: E402,F401  (the resolver, shared with the data server)
    _LINK_MANY,
    _LINK_ONE,
    cited_addresses,
    derived_links,
)


def load_record(record_dir):
    """Every canonical artifact in a directory, oldest first.

    Filters on STRUCTURE, not on filename: a mirror also holds manifest.json and
    dotfiles, and `Path.glob('*.json')` matches those too. Globbing blindly crashed a
    member agent's session during a live test.
    """
    arts = []
    for path in sorted(pathlib.Path(record_dir).glob("*.json")):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            # Same reasoning as validate_record.load: a dotfile here is state or a saved
            # layout, never an Artifact, and a hand-edited one must not break the build.
            if path.name.startswith("."):
                continue
            raise SystemExit(f"ERROR: {path} is not valid JSON: {exc}") from exc
        if (
            isinstance(doc, dict)
            and isinstance(doc.get("artifact"), dict)
            and doc["artifact"].get("name")
            and doc["artifact"].get("type")
        ):
            arts.append(doc)
    arts.sort(key=lambda a: (a["artifact"].get("created") or "", a["artifact"]["name"]))
    return arts
