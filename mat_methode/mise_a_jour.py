"""Mises à jour : le lanceur (build\\lanceur) installe en local la version publiée dans `version.json` à côté des données ;
l'application, elle, compare seulement sa version à celle qui est publiée pour prévenir de relancer le lanceur."""
from __future__ import annotations

import json
import re
from pathlib import Path

FICHIER_VERSION = "version.json"


def numero(texte) -> tuple:
    """« 1.12.0 » -> (1, 12, 0) ; tout ce qui n'est pas un nombre est ignoré, vide -> ()."""
    return tuple(int(x) for x in re.findall(r"\d+", str(texte or "")))


def est_plus_recente(publiee, courante) -> bool:
    a, b = numero(publiee), numero(courante)
    return bool(a) and a > b


def lire_publication(dossier: Path) -> dict | None:
    """Contenu de `version.json` (version, zip, sha256, date) ou None si absent / illisible (jamais d'exception)."""
    try:
        data = json.loads((Path(dossier) / FICHIER_VERSION).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and numero(data.get("version")) else None


def version_a_installer(dossier: Path, courante: str) -> str | None:
    """Version publiée si elle est plus récente que `courante`, sinon None."""
    pub = lire_publication(dossier)
    return str(pub["version"]) if pub and est_plus_recente(pub["version"], courante) else None
