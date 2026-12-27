# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.
"""The page's languages: assets/languages/<code>.json maps its English texts to
translations. The page asks with the iPhone's languages, best first."""

import json
from pathlib import Path

_FOLDER = Path(__file__).resolve().parent / "assets" / "languages"
_OTHER_NAMES = {"no": "nb", "nn": "nb", "iw": "he", "in": "id", "tl": "fil", "pt": "pt-BR"}


def code(tag):
    """The file for a language tag such as "zh-TW", or None. English is "en"."""
    if tag in available():
        return tag
    parts = tag.replace("_", "-").split("-")
    base = parts[0].lower()
    if base == "en":
        return "en"
    if base == "zh":
        rest = {p.lower() for p in parts[1:]}
        traditional = "hant" in rest or ("hans" not in rest and rest & {"tw", "hk", "mo"})
        return "zh-Hant" if traditional else "zh-Hans"
    base = _OTHER_NAMES.get(base, base)
    # Looked up in the folder, so a tag never becomes a path.
    return base if base in available() else None


def available():
    return {p.stem for p in _FOLDER.glob("*.json")}


def find(tags):
    for tag in tags:
        found = code(tag)
        if found == "en":
            break
        if found:
            try:
                words = json.loads((_FOLDER / (found + ".json")).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                break
            return {"language": found, "words": words, "all": sorted(available())}
    return {"language": "en", "words": None, "all": sorted(available())}
