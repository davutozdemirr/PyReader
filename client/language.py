"""Language preferences are independent of bot profiles and user-created names."""
import os
from pathlib import Path

OPTIONS = {"English": "en", "Türkçe": "tr"}


def location():
    base = os.environ.get("LOCALAPPDATA")
    folder = Path(base) / "PyReader" if base else Path.home() / ".pyreader"
    return folder / "language.txt"


def read_language():
    try:
        value = location().read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return "en"
    return value if value in OPTIONS.values() else "en"


def save_language(value):
    if value not in OPTIONS.values():
        raise ValueError("Unsupported language")
    path = location()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(value, encoding="ascii")
    temp.replace(path)


LANGUAGE = read_language()


def tr(english, turkish):
    return english if LANGUAGE == "en" else turkish
