"""Mises à jour : version publiée, dossier des données posé par le lanceur."""
import json

from mat_methode.mise_a_jour import est_plus_recente, lire_publication, numero, version_a_installer
from mat_methode.storage import chemins


def test_numero_et_comparaison():
    assert numero("1.12.0") == (1, 12, 0)
    assert est_plus_recente("1.13.0", "1.12.0")
    assert est_plus_recente("1.12.1", "1.12.0")
    assert est_plus_recente("2.0", "1.99.9")
    assert not est_plus_recente("1.12.0", "1.12.0")
    assert not est_plus_recente("1.9.0", "1.12.0")      # 9 < 12 : comparaison par nombre, pas par texte
    assert not est_plus_recente("", "1.0.0")
    assert not est_plus_recente("abc", "1.0.0")


def test_lire_publication(tmp_path):
    assert lire_publication(tmp_path) is None            # pas de version.json
    (tmp_path / "version.json").write_text("pas du json", encoding="utf-8")
    assert lire_publication(tmp_path) is None
    (tmp_path / "version.json").write_text(json.dumps({"version": "1.13.0", "zip": "MatMethode_1.13.0.zip"}), encoding="utf-8-sig")
    assert lire_publication(tmp_path)["zip"] == "MatMethode_1.13.0.zip"
    assert version_a_installer(tmp_path, "1.12.0") == "1.13.0"
    assert version_a_installer(tmp_path, "1.13.0") is None
    (tmp_path / "version.json").write_text(json.dumps({"zip": "x.zip"}), encoding="utf-8")
    assert lire_publication(tmp_path) is None            # sans version : ignoré


def test_dossier_pose_par_le_lanceur(tmp_path, monkeypatch):
    monkeypatch.setenv("MATMETHODE_DOSSIER", str(tmp_path))
    monkeypatch.setattr(chemins.sys, "frozen", True, raising=False)       # même installé en local, les données suivent la variable
    assert chemins.dossier_application() == tmp_path.resolve()


def test_temp_local(tmp_path, monkeypatch):
    local = tmp_path / "local_temp"
    monkeypatch.setenv("MATMETHODE_TEMP", str(local))
    ancien = (chemins.tempfile.tempdir, {v: chemins.os.environ.get(v) for v in ("TMP", "TEMP", "TMPDIR")})
    try:
        assert chemins.preparer_temp(tmp_path / "partage") == local
        assert local.is_dir() and not (tmp_path / "partage" / "temp").exists()
    finally:
        chemins.tempfile.tempdir = ancien[0]
        for k, v in ancien[1].items():
            monkeypatch.delenv(k, raising=False) if v is None else monkeypatch.setenv(k, v)
