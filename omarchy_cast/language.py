"""Read the same display language and catalogs as the Omarchy bar."""
import json
import os
from pathlib import Path

CATALOGS = Path(__file__).resolve().parent.parent / "i18n"


def language():
    home = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
    path = Path(os.getenv("OMARCHY_LANGUAGE_FILE") or home / "omarchy/language")
    try:
        code = path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        code = ""
    if not code:
        code = next((os.getenv(k) for k in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")
                     if os.getenv(k)), "en")
    base = code.split(":")[0].split(".")[0].replace("_", "-").split("-")[0]
    return "zh" if base.lower() == "zh" else "en"


def catalog(code):
    strings = {}
    for name in dict.fromkeys(("en", code)):
        if name in ("en", "zh"):
            try:
                strings.update(json.loads((CATALOGS / f"{name}.json").read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue
    return strings
