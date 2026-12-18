"""Dossier de l'application et fichiers temporaires (§9.1).

Tout reste dans le dossier de l'application : rien dans %APPDATA%, %TEMP% ni le registre.
"""
from __future__ import annotations

import getpass
import os
import shutil
import socket
import sys
import tempfile
from pathlib import Path


def dossier_application() -> Path:
    """Dossier qui contient `donnees\\` (et les autres dossiers partagés).
    1) la variable MATMETHODE_DOSSIER : posée par le lanceur, qui installe l'exe en local mais garde les données sur SharePoint ;
    2) en .exe : le dossier de l'exécutable (jamais __file__ ni le dossier courant) ;
    3) en développement : la racine du dépôt."""
    if os.environ.get("MATMETHODE_DOSSIER"):
        return Path(os.environ["MATMETHODE_DOSSIER"]).resolve()
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def preparer_temp(racine: Path) -> Path:
    """À appeler au tout début, avant les imports qui écrivent : TMP, TEMP et tempfile -> <app>\\temp
    (ou le dossier local MATMETHODE_TEMP posé par le lanceur : pas de fichiers temporaires dans SharePoint)."""
    temp = Path(os.environ["MATMETHODE_TEMP"]) if os.environ.get("MATMETHODE_TEMP") else racine / "temp"
    try:
        temp.mkdir(parents=True, exist_ok=True)
        vider_temp(temp)
    except OSError:
        return temp  # dossier en lecture seule : on ne peut rien y faire
    for var in ("TMP", "TEMP", "TMPDIR"):
        os.environ[var] = str(temp)
    tempfile.tempdir = str(temp)
    return temp


def vider_temp(temp: Path) -> None:
    if not temp.exists():
        return
    for p in temp.iterdir():
        try:
            shutil.rmtree(p) if p.is_dir() else p.unlink()
        except OSError:
            pass  # fichier encore ouvert par une autre instance


def utilisateur() -> str:
    """IGG de la personne connectée sur ce poste (comme le projet Fractionnement) :
    dossier du profil dans le chemin OneDrive (C:\\Users\\<IGG>\\OneDrive - …), profil Windows,
    variable USERNAME, puis getpass. En majuscules."""
    candidats = []
    for var in ("OneDriveCommercial", "OneDrive", "USERPROFILE"):
        valeur = os.environ.get(var, "")
        if valeur:
            parts = Path(valeur).parts
            bas = [x.lower() for x in parts]
            if "users" in bas and bas.index("users") + 1 < len(parts):
                candidats.append(parts[bas.index("users") + 1])
    candidats.append(os.environ.get("USERNAME", ""))
    try:
        candidats.append(getpass.getuser())
    except Exception:
        pass
    for v in candidats:
        v = str(v or "").strip().upper()
        if v:
            return v
    return "INCONNU"


def poste() -> str:
    return os.environ.get("COMPUTERNAME") or socket.gethostname() or "PC"
