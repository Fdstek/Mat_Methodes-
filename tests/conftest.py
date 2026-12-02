import os
import time
from pathlib import Path

import pytest

os.environ["TZ"] = "Europe/Paris"  # les références sont en heure de Paris (§10)
if hasattr(time, "tzset"):  # absent sous Windows : on y suppose un PC réglé sur l'heure de Paris
    time.tzset()
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["MATMETHODE_SANS_SCIRIUS"] = "1"  # pas de lecture Scirius en arrière-plan (ni d'Excel) pendant les tests
os.environ["MATMETHODE_SANS_PHOTOS"] = "1"  # pas de lecture de C:\\PhotosEchantillons (SamplesTEK) pendant les tests, sauf dossier choisi
os.environ["MATMETHODE_SANS_ANALYSES"] = "1"  # pas de lecture du classeur des analyses (ana explorer) pendant les tests

EXEMPLES = Path(__file__).resolve().parents[1] / "docs" / "cahier_des_charges" / "exemples"


@pytest.fixture
def exemples():
    from mat_methode.domain.prototype import exemples as ex
    return ex()


@pytest.fixture
def reglages(exemples):
    return exemples[0]


@pytest.fixture
def ethanol(exemples):
    """La manip d'exemple « Désacidification éthanol »."""
    return exemples[1][0]


@pytest.fixture(autouse=True)
def sans_onedrive_reel(monkeypatch):
    """Les tests ne lisent jamais le vrai OneDrive du poste (vrai dossier DataScirius, vrai classeur Scirius) : un test peut
    toujours fournir ses propres dossiers (paramètre `racines` ou monkeypatch dans le test)."""
    monkeypatch.setattr("mat_methode.scirius.racines_onedrive", lambda: [])
