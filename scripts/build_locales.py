"""Compile checked-in gettext catalogs for every supported language.

The `.po` files are the source of truth and are safe to edit with Poedit or
polib. This script never replaces their contents.
"""
from __future__ import annotations

from pathlib import Path
import sys

import polib

BASE_DIR = Path(__file__).resolve().parent.parent
LANGUAGES = ["en", "ru"]
ALIASES: dict[str, str] = {}


def compile_catalog(code: str) -> tuple[int, int]:
    folder = BASE_DIR / "locale" / code / "LC_MESSAGES"
    po_path = folder / "django.po"
    if not po_path.exists():
        raise FileNotFoundError(f"Missing translation catalog: {po_path}")
    po = polib.pofile(str(po_path))
    entries = [entry for entry in po if entry.msgid]
    missing = [entry.msgid for entry in entries if entry.msgid and not entry.msgstr]
    po.save_as_mofile(str(folder / "django.mo"))
    alias = ALIASES.get(code)
    if alias:
        alias_folder = BASE_DIR / "locale" / alias / "LC_MESSAGES"
        alias_folder.mkdir(parents=True, exist_ok=True)
        po.save(str(alias_folder / "django.po"))
        po.save_as_mofile(str(alias_folder / "django.mo"))
    return len(entries), len(missing)


def build() -> int:
    problems = 0
    for code in LANGUAGES:
        entries, missing = compile_catalog(code)
        status = "OK" if not missing else f"{missing} untranslated"
        print(f"compiled {code:8} entries={entries:4} {status}")
        if missing:
            problems += missing
    if problems:
        print(f"WARNING: {problems} empty translations remain", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(build())
