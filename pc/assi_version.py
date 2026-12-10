"""Versionsangaben und lokale Erkennung der Versionsfrage."""

import json
import re
from pathlib import Path

import assi_einstellungen as E


_ZIFFERN = ("null", "eins", "zwei", "drei", "vier", "fünf", "sechs",
           "sieben", "acht", "neun")
_VERSIONSFRAGE = re.compile(
    r"(?:"
    r"welche (?:version|vision|versions ?nummer)(?: hast du)?"
    r"|versions ?nummer"
    r"|(?:version|vision) (?:auf ?sagen|aus ?sagen)"
    r")"
)


def version_sprechen(version):
    """Liest Ziffern einzeln und spricht jeden Punkt aus."""
    return " ".join(
        _ZIFFERN[int(zeichen)] if zeichen in "0123456789"
        else "Punkt" if zeichen == "." else zeichen
        for zeichen in version
    )


VERSIONSNUMMER = json.loads(Path(__file__).with_name("version.json").read_text(
    encoding="utf-8"))["version"]
SCHILD = f"Version {VERSIONSNUMMER}"
ANSAGE = f"Ich bin die Assistenz, Version {version_sprechen(VERSIONSNUMMER)}"


def ist_versionsfrage(text):
    woerter = re.findall(r"\w+", E.ohne_weckwort(text).casefold())
    return bool(_VERSIONSFRAGE.fullmatch(" ".join(woerter)))
