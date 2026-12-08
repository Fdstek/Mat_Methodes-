"""Extraction Scirius de la base STARLIMS (stock_items.csv) : lecture du CSV, mise à jour depuis la base, verrou, ligne de commande.
Tout est testé avec une FAUSSE base : aucune connexion réelle."""
import json
import time
from datetime import date, datetime
from decimal import Decimal

import pytest
from openpyxl import Workbook

from mat_methode import scirius as S
from mat_methode import scirius_sql as Q

ENTETE_CSV = "Date réception,N° Stock item,Product name,Lot,Fournisseur,Lieu de Stockage,Quantité,Unité,Destinataire (Owner)"

ENV = """# connexion à la base
STARLIMS_SERVER=srv.exemple.local
STARLIMS_DB="DB_TEST"
export STARLIMS_USER=svc_user
STARLIMS_PWD='s3cr3t#!'   # mot de passe avec un dièse
SCIRIUS_PROPRIETAIRES=Pierre BURGUN;Christine LACOUX;Autre PERSONNE
SCIRIUS_MAJ_HEURES=2
"""


class FauxPyodbc:
    """Remplace pyodbc : mémorise les appels et renvoie des lignes prévues (aucune vraie base)."""

    def __init__(self, lignes=None, drivers=("ODBC Driver 18 for SQL Server",), erreur=None):
        self.appels = []
        self.lignes = lignes if lignes is not None else [
            (date(2026, 11, 20), "SI-0001", "Huile de colza", "LOT-A", "ACME", "Chambre froide 4°C", Decimal("250.000000"), "mL", "Pierre BURGUN"),
            (date(2026, 11, 21), "SI-0002", "Gazole B7", None, None, "Magasin", Decimal("1.5"), "L", "Christine LACOUX")]
        self._drivers, self._erreur = list(drivers), erreur

    def drivers(self):
        return list(self._drivers)

    def connect(self, chaine, timeout=0):
        self.appels.append(("connect", chaine, timeout))
        if self._erreur:
            raise Exception(self._erreur)
        return FausseConnexion(self)


class FausseConnexion:
    def __init__(self, parent):
        self.parent = parent

    def cursor(self):
        return FauxCurseur(self.parent)

    def close(self):
        self.parent.appels.append(("close",))


class FauxCurseur:
    description = [(nom,) for nom in ENTETE_CSV.split(",")]

    def __init__(self, parent):
        self.parent = parent

    def execute(self, sql, params):
        self.parent.appels.append(("execute", sql, params))

    def fetchall(self):
        return self.parent.lignes


@pytest.fixture
def donnees(tmp_path):
    d = tmp_path / "25-Outils" / "DataScirius"
    d.mkdir(parents=True)
    (d / "Scirius_PROD.env").write_text(ENV, encoding="utf-8")
    return d


def test_lecture_du_fichier_env(donnees, monkeypatch):
    env = Q.lire_env(donnees)
    assert (env["STARLIMS_SERVER"], env["STARLIMS_DB"], env["STARLIMS_USER"]) == ("srv.exemple.local", "DB_TEST", "svc_user")
    assert env["STARLIMS_PWD"] == "s3cr3t#!"  # guillemets retirés, # conservé
    assert Q.proprietaires(env) == ("Pierre BURGUN", "Christine LACOUX", "Autre PERSONNE")
    assert Q.maj_heures(donnees) == 2
    monkeypatch.setenv("STARLIMS_SERVER", "autre.serveur")
    assert Q.lire_env(donnees)["STARLIMS_SERVER"] == "autre.serveur"  # les variables Windows priment


def test_valeurs_par_defaut(donnees):
    (donnees / "Scirius_PROD.env").write_text("STARLIMS_SERVER=s\nSTARLIMS_USER=u\nSTARLIMS_PWD=p\n", encoding="utf-8")
    env = Q.lire_env(donnees)
    assert Q.proprietaires(env) == ("Pierre BURGUN", "Christine LACOUX") and Q.maj_heures(donnees) == 4


def test_export_cree_un_csv_lisible_par_l_application_et_les_autres_logiciels(donnees):
    faux = FauxPyodbc()
    resultat = Q.mettre_a_jour_csv(donnees, pyodbc=faux)
    assert (resultat["etat"], resultat["lignes"]) == ("ok", 2)
    chaine = faux.appels[0][1]
    for morceau in ("DRIVER={ODBC Driver 18 for SQL Server}", "SERVER=srv.exemple.local", "DATABASE=DB_TEST", "UID=svc_user",
                    "PWD=s3cr3t#!", "TrustServerCertificate=yes"):
        assert morceau in chaine
    execute = next(a for a in faux.appels if a[0] == "execute")
    assert execute[2] == ["Pierre BURGUN", "Christine LACOUX", "Autre PERSONNE"] and execute[1].count("?") == 3
    assert ("close",) in faux.appels
    octets = (donnees / "stock_items.csv").read_bytes()
    assert octets.startswith(b"\xef\xbb\xbf")  # UTF-8 avec BOM, comme le script d'origine
    lignes = octets.decode("utf-8-sig").split("\r\n")
    assert lignes[0] == ENTETE_CSV
    assert lignes[1] == "2026-11-20,SI-0001,Huile de colza,LOT-A,ACME,Chambre froide 4°C,250.000000,mL,Pierre BURGUN"
    assert lignes[2] == "2026-11-21,SI-0002,Gazole B7,,,Magasin,1.5,L,Christine LACOUX"  # None -> vide
    lus, _ = Q.lire_csv(donnees / "stock_items.csv")
    assert (lus[0]["qty"], lus[1]["qty"], lus[1]["batch"], lus[1]["supplier"]) == ("250 mL", "1.5 L", "", "")
    assert sorted(p.name for p in donnees.iterdir()) == ["Scirius_PROD.env", "stock_items.csv"]  # ni .tmp, ni verrou


def test_aucune_ligne_ne_remplace_pas_le_csv(donnees):
    csv = donnees / "stock_items.csv"
    csv.write_text(ENTETE_CSV + "\nancien\n", encoding="utf-8")
    assert Q.mettre_a_jour_csv(donnees, force=True, pyodbc=FauxPyodbc(lignes=[]))["etat"] == "vide"
    assert csv.read_text(encoding="utf-8") == ENTETE_CSV + "\nancien\n"


def test_echec_de_connexion_garde_l_ancien_csv_et_cache_le_mot_de_passe(donnees):
    csv = donnees / "stock_items.csv"
    csv.write_text("ancien", encoding="utf-8")
    with pytest.raises(Q.ExportErreur) as erreur:
        Q.mettre_a_jour_csv(donnees, force=True, pyodbc=FauxPyodbc(erreur="Login failed for user svc_user (PWD=s3cr3t#!)"))
    assert "s3cr3t#!" not in str(erreur.value) and "***" in str(erreur.value)
    assert csv.read_text(encoding="utf-8") == "ancien"
    assert not (donnees / "export.lock").exists()  # verrou libéré même en cas d'échec


def test_parametres_manquants_et_pilote_absent(donnees, tmp_path):
    with pytest.raises(Q.ExportErreur, match="Paramètres de connexion absents"):
        Q.mettre_a_jour_csv(tmp_path, pyodbc=FauxPyodbc())  # aucun fichier .env ici
    with pytest.raises(Q.ExportErreur, match="pilote ODBC"):
        Q.mettre_a_jour_csv(donnees, force=True, pyodbc=FauxPyodbc(drivers=()))


def test_verrou_une_seule_mise_a_jour_a_la_fois(donnees):
    faux = FauxPyodbc()
    verrou = donnees / "export.lock"
    verrou.write_text(json.dumps({"igg": "COLLEGUE", "t": time.time()}), encoding="utf-8")
    with pytest.raises(Q.ExportEnCours):
        Q.mettre_a_jour_csv(donnees, force=True, pyodbc=faux)
    assert faux.appels == [] and Q.verrou_actif(donnees) is not None  # la base n'est pas interrogée
    verrou.write_text(json.dumps({"igg": "COLLEGUE", "t": time.time() - 3600}), encoding="utf-8")  # oublié
    assert Q.verrou_actif(donnees) is None
    assert Q.mettre_a_jour_csv(donnees, force=True, pyodbc=faux)["etat"] == "ok" and not verrou.exists()


def test_deja_mis_a_jour_il_y_a_peu_de_temps(donnees):
    faux = FauxPyodbc()
    assert Q.mettre_a_jour_csv(donnees, pyodbc=faux)["etat"] == "ok"
    avant = len(faux.appels)
    assert Q.mettre_a_jour_csv(donnees, pyodbc=faux)["etat"] == "deja_a_jour" and len(faux.appels) == avant  # pas de nouvelle requête
    assert Q.mettre_a_jour_csv(donnees, force=True, pyodbc=faux)["etat"] == "ok"


def test_le_csv_de_la_mise_a_jour_prime_sur_l_ancien_nom_et_le_dossier_est_retrouve(donnees, tmp_path):
    ancien = donnees / "stock_items_v.csv"
    ancien.write_text(ENTETE_CSV + "\n", encoding="utf-8")
    assert Q.trouver_csv(str(donnees), racines=[]) == ancien
    Q.mettre_a_jour_csv(donnees, pyodbc=FauxPyodbc())
    assert Q.trouver_csv(str(donnees), racines=[]).name == "stock_items.csv"
    assert Q.dossier_donnees(str(donnees / "stock_items.csv"), racines=[]) == donnees
    assert Q.dossier_donnees(str(tmp_path / "Suivi.xlsx"), racines=[]) is None  # un classeur n'est pas un dossier DataScirius
    # dossier voisin de l'application : …\25-Outils\Apps\<appli> -> …\25-Outils\DataScirius
    appli = tmp_path / "25-Outils" / "Apps" / "MatMethode_1.0"
    appli.mkdir(parents=True)
    assert Q.dossier_donnees("", appli, racines=[]) == donnees
    # sous le OneDrive de la personne
    onedrive = tmp_path / "OneDrive - TotalEnergies"
    cible = onedrive.joinpath(*Q.CSV_DOSSIER_RELATIF)
    cible.mkdir(parents=True)
    (cible / "stock_items.csv").write_text(ENTETE_CSV + "\n", encoding="utf-8")
    assert Q.trouver_csv("", None, racines=[onedrive]) == cible / "stock_items.csv"


def test_un_dossier_choisi_a_la_main_n_est_jamais_complete_par_un_autre_emplacement(donnees, tmp_path):
    """Poste réel : un vrai DataScirius récent existe dans le OneDrive ; le dossier choisi (sans CSV) ne doit pas le « voir »."""
    onedrive = tmp_path / "OneDrive - TotalEnergies"
    ailleurs = onedrive.joinpath(*Q.CSV_DOSSIER_RELATIF)
    ailleurs.mkdir(parents=True)
    (ailleurs / "stock_items.csv").write_text(ENTETE_CSV + "\n2026-12-01,X,Y,Z,,,1,L,P\n", encoding="utf-8")
    choisi = tmp_path / "choisi"
    choisi.mkdir()
    (choisi / "Scirius_PROD.env").write_text(ENV, encoding="utf-8")
    assert Q.dossiers_csv(str(choisi), None, [onedrive]) == [choisi]
    assert Q.trouver_csv(str(choisi), None, [onedrive]) is None and Q.dossier_donnees(str(choisi), None, [onedrive]) == choisi
    assert Q.maj_necessaire(choisi) is True  # pas de CSV dans CE dossier : mise à jour nécessaire
    # sans choix manuel (ou choix introuvable) : recherche automatique, y compris sous le OneDrive
    assert Q.trouver_csv("", None, [onedrive]) == ailleurs / "stock_items.csv"
    assert Q.trouver_csv(str(tmp_path / "disque absent"), None, [onedrive]) == ailleurs / "stock_items.csv"


def test_etat_source_et_maj_necessaire(donnees):
    assert Q.maj_necessaire(donnees) is True  # CSV absent et fichier de connexion présent
    Q.mettre_a_jour_csv(donnees, pyodbc=FauxPyodbc())
    assert Q.maj_necessaire(donnees) is False
    vieux = time.time() - 3 * 3600  # plus de 2 h (SCIRIUS_MAJ_HEURES de l'exemple)
    import os
    os.utime(donnees / "stock_items.csv", (vieux, vieux))
    assert Q.maj_necessaire(donnees) is True
    e = Q.etat_source(str(donnees), racines=[])
    assert e["dossier"] == donnees and e["csv"].name == "stock_items.csv" and e["env"] and 2.9 < e["age_heures"] < 3.1
    (donnees / "Scirius_PROD.env").unlink()
    assert Q.maj_necessaire(donnees) is False  # sans fichier de connexion, pas de mise à jour automatique


def test_mise_a_jour_en_ligne_de_commande(donnees, tmp_path):
    appli = tmp_path / "appli"
    (appli / "donnees").mkdir(parents=True)
    (appli / "donnees" / "reglages.json").write_text(json.dumps({"scirius_fichier": str(donnees)}), encoding="utf-8")
    assert Q.maj_ligne_de_commande(appli, pyodbc=FauxPyodbc()) == 0
    assert len((donnees / "stock_items.csv").read_text(encoding="utf-8-sig").splitlines()) == 3
    assert "mis à jour (2 lignes)" in (donnees / "maj_scirius.log").read_text(encoding="utf-8")
    assert Q.maj_ligne_de_commande(appli, pyodbc=FauxPyodbc(erreur="serveur injoignable")) == 1
    assert len((donnees / "maj_scirius.log").read_text(encoding="utf-8").splitlines()) == 2


# ------------------------------------------------------------------ lecture du CSV
def test_lecture_du_csv_formats_varies(tmp_path):
    f = tmp_path / "stock_items_v.csv"
    f.write_bytes(("Date de réception;Stock Item;Nom du produit;Batch/Lot;Fournisseur;Stockage;Quantité;Unité;Owner\r\n"
                   "20/11/2026 10:30;SI-9;Éthanol 96 %;K55;Merck;Armoire 2;2,5;L;Pierre BURGUN\r\n"
                   ";;;;;;;;\r\n"
                   "2026-11-21T08:00:00;SI-10;Acétone;;;;1;kg;Christine LACOUX\r\n").encode("cp1252"))
    lignes, absentes = Q.lire_csv(f)
    assert absentes == [] and len(lignes) == 2
    assert (lignes[0]["date"], lignes[0]["stock_item"], lignes[0]["product"], lignes[0]["batch"]) == ("20/11/2026", "SI-9", "Éthanol 96 %", "K55")
    assert (lignes[0]["qty"], lignes[0]["dest"], lignes[0]["storage"]) == ("2,5 L", "Pierre BURGUN", "Armoire 2")
    assert (lignes[1]["date"], lignes[1]["qty"]) == ("21/11/2026", "1 kg")


def test_colonne_indispensable_manquante_et_facultatives_absentes(tmp_path):
    f = tmp_path / "x.csv"
    f.write_text("Date réception,N° Stock item,Product name,Destinataire (Owner)\n2026-11-20,1,A,P\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Lot"):
        Q.lire_csv(f)
    f.write_text("Date réception,N° Stock item,Product name,Lot,Destinataire (Owner)\n2026-11-20,1,A,L,P\n", encoding="utf-8")
    lignes, absentes = Q.lire_csv(f)
    assert len(lignes) == 1 and absentes == ["Fournisseur", "Lieu de stockage", "Quantité"]
    f.write_text("", encoding="utf-8")
    assert Q.lire_csv(f) == ([], [])


def test_filtre_des_destinataires_accepte_les_noms_complets_de_la_base():
    lignes = [{"dest": "Pierre BURGUN", "product": "Éthanol", "stock_item": "1"},
              {"dest": "BURGUN Pierre", "product": "Éthanol bis", "stock_item": "2"},
              {"dest": "C.LACOUX", "product": "Éthanol ter", "stock_item": "3"},
              {"dest": "Paul BURGUNDY", "product": "Éthanol quater", "stock_item": "4"},
              {"dest": "Alice DUPONT", "product": "Éthanol quinto", "stock_item": "5"}]
    trouves = S.chercher(lignes, "éthanol", noms=["P.BURGUN", "C.LACOUX"])
    assert sorted(ln["stock_item"] for ln in trouves) == ["1", "2", "3"]
    assert S.dest_correspond("Christine LACOUX", {"C.LACOUX"}) and not S.dest_correspond("Marc LACOUX", {"C.LACOUX"})
    assert S.dest_correspond("n'importe", set()) is False


# ------------------------------------------------------------------ la source : extraction d'abord, Excel en secours
def classeur(chemin):
    wb = Workbook()
    ws = wb.active
    ws.title = "Suivi General"
    entete = ["Date réception", "Fournisseur", "Product Name souhaité", "Stock Item", "Stockage", "Nb", "Quantité", "Batch/Lot",
              "Nom du produit", "Destinataire", "Équipe"]
    for i, h in enumerate(entete, start=1):
        ws.cell(8, i, h)
    for i, v in enumerate([datetime(2026, 9, 12), "Sigma", "", "001245", "Armoire", 1, "2,5 L", "SHBQ1234", "Éthanol 96 %", "P.BURGUN", ""], start=1):
        ws.cell(9, i, v)
    wb.save(chemin)
    return chemin


def test_la_source_lit_d_abord_l_extraction_puis_se_rabat_sur_le_classeur(donnees, tmp_path):
    Q.mettre_a_jour_csv(donnees, pyodbc=FauxPyodbc())
    classeur(donnees.parent / S.FICHIER)
    appels = []
    src = S.SourceScirius(tmp_path / "cache", fichier_choisi=str(donnees), racines=[], excel=lambda u, c: (appels.append(u), (None, ""))[1])
    lu = src.lire()
    assert len(lu.lignes) == 2 and lu.origine.startswith("extraction de la base Scirius (stock_items.csv du ") and not appels
    assert lu.lignes[0]["stock_item"] == "SI-0001" and src.f_lignes.exists()
    assert "lu le" in src.lire().origine  # 2e lecture : depuis la mémoire
    # le CSV est réécrit : la mémoire est invalidée (signature du fichier)
    Q.mettre_a_jour_csv(donnees, force=True, pyodbc=FauxPyodbc(lignes=[(date(2026, 11, 22), "SI-3", "Hexane", "L1", "X", "Z", 1, "L", "P")]))
    assert [ln["stock_item"] for ln in src.lire().lignes] == ["SI-3"]
    # CSV vide : on retombe sur le classeur choisi
    (donnees / "stock_items.csv").write_text(ENTETE_CSV + "\n", encoding="utf-8")
    secours = S.SourceScirius(tmp_path / "cache2", fichier_choisi=str(classeur(tmp_path / "choisi.xlsx")), racines=[],
                              base=tmp_path / "vide" / "Apps" / "x", excel=lambda u, c: (None, ""))
    lu = secours.lire()
    assert lu.origine.startswith("fichier choisi") and len(lu.lignes) == 1
    sans = S.SourceScirius(tmp_path / "cache3", fichier_choisi=str(donnees), racines=[], excel=lambda u, c: (None, "pas d’Excel")).lire()
    assert sans.lignes == [] and any("aucune ligne" in e for e in sans.ecartes)


# ------------------------------------------------------------------ contrôleur et écrans
def test_maj_scirius_du_controleur_et_carte_des_reglages(tmp_path, monkeypatch, qtbot, qapp):
    from mat_methode.storage.stockage import Stockage
    from mat_methode.ui import theme
    from mat_methode.ui.controleur import Controleur
    from mat_methode.ui.fenetre import Fenetre
    theme.appliquer(qapp, "clair")
    d = tmp_path / "DataScirius"
    d.mkdir()
    ctrl = Controleur(Stockage(tmp_path / "appli", "pierre", "PC1"))
    fen = Fenetre(ctrl)
    qtbot.addWidget(fen)
    ctrl.demarrer()
    ctrl.reglages.scirius_fichier = str(d)
    # comme sur un vrai poste : un DataScirius récent existe dans le OneDrive de la personne (il ne doit jamais être lu ici)
    onedrive = tmp_path / "OneDrive - TotalEnergies"
    reel = onedrive.joinpath(*Q.CSV_DOSSIER_RELATIF)
    reel.mkdir(parents=True)
    (reel / "stock_items.csv").write_text(ENTETE_CSV + "\n2026-12-01,REEL-1,Produit réel,L9,,,1,L,Pierre BURGUN\n", encoding="utf-8")
    monkeypatch.setattr("mat_methode.scirius.racines_onedrive", lambda: [onedrive])
    texte, erreur = ctrl.maj_scirius()
    assert texte == "mise à jour impossible" and "Scirius_PROD.env" in erreur  # pas de fichier de connexion
    (d / "Scirius_PROD.env").write_text(ENV, encoding="utf-8")
    assert ctrl.scirius_maj_necessaire() is True
    faux = FauxPyodbc()
    vrai_interroger = Q.interroger
    monkeypatch.setattr(Q, "interroger", lambda env, noms, pyodbc=None: vrai_interroger(env, noms, faux))
    texte, erreur = ctrl.maj_scirius()
    assert erreur == "" and "2 lignes" in texte and (d / "stock_items.csv").exists()
    assert ctrl.scirius_maj_necessaire() is False
    lu = ctrl.lire_scirius(True)
    assert len(lu.lignes) == 2 and lu.origine.startswith("extraction de la base Scirius")
    # la base ne répond pas : message lisible, ancien CSV gardé
    monkeypatch.setattr(Q, "interroger", lambda env, noms, pyodbc=None: vrai_interroger(env, noms, FauxPyodbc(erreur="serveur injoignable")))
    texte, erreur = ctrl.maj_scirius()
    assert texte == "mise à jour impossible" and "serveur injoignable" in erreur and len(ctrl.lire_scirius(True).lignes) == 2
    # la carte des Réglages propose la mise à jour et résume l'état de la source
    from PySide6.QtWidgets import QLabel, QPushButton
    monkeypatch.setattr(Q, "interroger", lambda env, noms, pyodbc=None: vrai_interroger(env, noms, FauxPyodbc()))
    fen.aller("reglages")
    fen.p_reglages.ouvrir("scirius")
    etiquettes = [lb.text() for lb in fen.p_reglages.findChildren(QLabel)]
    assert any(t.startswith("Dossier DataScirius : ") and "stock_items.csv : mis à jour le" in t and "présent" in t for t in etiquettes)
    bouton = next(b for b in fen.p_reglages.findChildren(QPushButton) if b.text() == "Mettre à jour depuis la base Scirius")
    bouton.click()
    assert any(lb.text().startswith("✓ Données Scirius mis à jour depuis la base") for lb in fen.p_reglages.findChildren(QLabel))
    assert any(b.text() == "Choisir le dossier…" for b in fen.p_reglages.findChildren(QPushButton))
    ctrl.fermer()
