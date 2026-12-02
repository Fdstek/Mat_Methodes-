"""Source Scirius « extraction de la base » : le fichier stock_items.csv du dossier DataScirius, mis à jour depuis la base STARLIMS.

Même fonctionnement que le logiciel Fractionnement (mêmes fichiers, donc les deux logiciels se partagent le même CSV) :
  - le CSV se lit en une fraction de seconde (ni Excel, ni SharePoint) ; il remplace la lecture du classeur
    « Suivi enregistrements scirius.xlsx », qui ne sert plus qu'en secours (voir scirius.SourceScirius) ;
  - « Mettre à jour depuis la base Scirius » interroge la base STARLIMS (même requête, même connexion ODBC que le script
    d'origine, sans pandas) avec les paramètres du fichier « Scirius_PROD.env » du dossier DataScirius ;
  - écriture ATOMIQUE (fichier temporaire puis remplacement) : un autre logiciel qui lit stock_items.csv ne voit jamais
    un fichier à moitié écrit ; jamais de remplacement si la base ne renvoie aucune ligne (l'ancien CSV est conservé) ;
  - verrou export.lock : une seule personne à la fois met à jour (les autres attendent, puis lisent) ;
  - ligne de commande : `MatMethode.exe --maj-scirius` met à jour SANS ouvrir la fenêtre (tâche planifiée Windows).
Fonctions sans écran : testables et utilisables dans un fil séparé.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import time
import traceback
from datetime import datetime
from pathlib import Path

from mat_methode import scirius as _scirius
from mat_methode.scirius import cle_entete, texte

EXPORT_CSV = "stock_items.csv"            # même nom que le script d'origine (Code.py)
CSV_NOMS_DEFAUT = (EXPORT_CSV, "stock_items_v.csv")  # le 1er est celui que crée la mise à jour
CSV_DOSSIER_RELATIF = ("BioHub - Pretreatement", "25-Outils", "DataScirius")  # sous le dossier OneDrive
CSV_ENCODAGES = ("utf-8-sig", "utf-8", "cp1252", "latin-1")
ENV_NOMS = ("Scirius_PROD.env", ".env")   # fichiers de connexion, dans le dossier DataScirius
VERROU = "export.lock"
VERROU_PERIME_MINUTES = 10                # verrou oublié (poste fermé brutalement) : ignoré
DEJA_A_JOUR_MINUTES = 5                   # CSV mis à jour il y a moins de 5 min : pas de nouvelle requête
MAJ_HEURES_DEFAUT = 4                     # le CSV est « trop ancien » au-delà (SCIRIUS_MAJ_HEURES)
PROPRIETAIRES_DEFAUT = ("Pierre BURGUN", "Christine LACOUX")  # SCIRIUS_PROPRIETAIRES : « Nom;Nom »

# clé interne -> en-têtes acceptés (normalisés : sans accent ni ponctuation, en minuscules)
CSV_COLONNES = {
    "date": ["date reception", "date de reception"],
    "stock_item": ["n stock item", "no stock item", "numero stock item", "stock item", "stockitem"],
    "product": ["product name", "nom du produit", "nom de produit", "nom produit"],
    "batch": ["lot", "batch lot", "n lot", "batch"],
    "supplier": ["fournisseur", "fournisseurs", "supplier"],
    "storage": ["lieu de stockage", "stockage"],
    "qty": ["quantite", "quantity"],
    "unit": ["unite", "unit"],
    "dest": ["destinataire owner", "destinataire", "owner"],
}
CSV_OBLIGATOIRES = ("date", "stock_item", "product", "batch", "dest")
CSV_TITRES = {"date": "Date réception", "stock_item": "N° Stock item", "product": "Product name",
              "batch": "Lot", "dest": "Destinataire (Owner)", "supplier": "Fournisseur",
              "storage": "Lieu de stockage", "qty": "Quantité"}
CSV_FACULTATIVES = ("supplier", "storage", "qty")  # absentes : colonne laissée vide, signalée

REQUETE = """
SELECT
    CAST(i.Y_CREATION_DATE AS date)   AS [Date réception],
    i.Y_STOCK_ITEM_ID                 AS [N° Stock item],
    m.MATNAME                         AS [Product name],
    COALESCE(b.MFG_LOTNO, CAST(i.Y_BATCHID AS nvarchar(50))) AS [Lot],
    COALESCE(s.SUPPNAM, m.Y_MANUFACTURER) AS [Fournisseur],
    COALESCE(rm.ROOM_CODE + ' >> ' + loc.LOCATION_NAME, v.LOCATION) AS [Lieu de Stockage],
    v.AMOUNTLEFT                      AS [Quantité],
    v.AMOUNT_UNIT_CODE                AS [Unité],
    i.Y_FULL_OWNER                    AS [Destinataire (Owner)]
FROM dbo.INVENTORY AS i
LEFT JOIN dbo.V_INVENTORY     AS v ON v.INVENTORYID = i.INVENTORYID
LEFT JOIN dbo.MATERIALS       AS m ON m.MATCODE     = i.MATCODE
LEFT JOIN dbo.INVENTORY_BATCH AS b ON b.INVENTORYID = i.INVENTORYID
LEFT JOIN dbo.LOCATIONS       AS loc ON loc.LOCATIONCODE = CAST(v.LOCATIONCODE AS nvarchar(50))
LEFT JOIN dbo.ROOMS           AS rm  ON rm.ROOM_ID = loc.ROOM_ID
OUTER APPLY (SELECT TOP 1 sp.SUPPNAM
             FROM dbo.SUPPLIERS AS sp
             WHERE sp.SUPPCODE = CAST(m.Y_MANUFACTURER AS nvarchar(50))
             ORDER BY sp.SUPPNAM) AS s
WHERE i.Y_STOCK_ITEM_ID IS NOT NULL
  AND i.Y_FULL_OWNER IN ({placeholders})
"""


class ExportErreur(Exception):
    """Mise à jour impossible : le message est lisible tel quel par l'utilisateur."""


class ExportEnCours(ExportErreur):
    """Un collègue est en train de mettre à jour le CSV."""


def _igg(igg: str | None = None) -> str:
    if igg:
        return igg
    try:
        from mat_methode.storage.chemins import utilisateur
        return utilisateur()
    except Exception:
        return "u"


# --------------------------------------------------------------------------- où se trouve le CSV
def est_classeur(chemin) -> bool:
    return str(chemin or "").lower().endswith((".xlsx", ".xlsm"))


def dossiers_csv(parametre: str = "", base=None, racines: list[Path] | None = None) -> list[Path]:
    """Emplacements où chercher le CSV, du plus probable au moins probable :
    1. celui indiqué dans les Réglages (fichier .csv ou dossier) : s'il existe, il est le SEUL utilisé (un choix fait à la main
       ne doit jamais lire un autre fichier ailleurs) ;
    2. le dossier DataScirius voisin du dossier de l'application (…\\25-Outils\\Apps\\<appli> -> …\\25-Outils\\DataScirius),
       identique chez tous les collègues ;
    3. DataScirius sous chaque dossier OneDrive / SharePoint synchronisé de la personne."""
    candidats: list[Path] = []
    if parametre and not est_classeur(parametre):
        choisi = Path(parametre)
        try:
            if choisi.is_dir() or (choisi.is_file() and choisi.suffix.lower() == ".csv"):
                return [choisi]
        except OSError:
            pass
        candidats.append(choisi)  # introuvable (disque absent…) : on retombe sur la recherche automatique
    if base is not None:
        for parent in list(Path(base).resolve().parents)[:4]:
            candidats.append(parent / "DataScirius")
    for onedrive in racines if racines is not None else _scirius.racines_onedrive():
        candidats.append(onedrive.joinpath(*CSV_DOSSIER_RELATIF))
        candidats.append(onedrive / "25-Outils" / "DataScirius")
    return list(dict.fromkeys(candidats))


def trouver_csv(parametre: str = "", base=None, racines: list[Path] | None = None) -> Path | None:
    """Chemin du CSV à lire, ou None. Dans un dossier : « stock_items.csv » (créé par la mise à jour depuis la base),
    sinon « stock_items_v.csv », sinon le CSV le plus récent dont le nom contient « stock »."""
    for candidat in dossiers_csv(parametre, base, racines):
        try:
            if candidat.is_file() and candidat.suffix.lower() == ".csv":
                return candidat
            if candidat.is_dir():
                for nom in CSV_NOMS_DEFAUT:
                    if (candidat / nom).is_file():
                        return candidat / nom
                proches = sorted((p for p in candidat.glob("*.csv") if "stock" in p.name.lower()),
                                 key=lambda p: p.stat().st_mtime, reverse=True)
                if proches:
                    return proches[0]
        except OSError:
            continue
    return None


def dossier_donnees(parametre: str = "", base=None, racines: list[Path] | None = None) -> Path | None:
    """Dossier DataScirius (celui du CSV et du fichier de connexion .env), ou None."""
    for candidat in dossiers_csv(parametre, base, racines):
        try:
            if candidat.is_dir():
                return candidat
            if candidat.is_file() and candidat.suffix.lower() == ".csv":
                return candidat.parent
        except OSError:
            continue
    return None


# --------------------------------------------------------------------------- lecture du CSV
def _associer_colonnes(entetes) -> dict:
    """{clé: index de colonne ou None} : égalité exacte de l'en-tête, puis mots inclus (cellules courtes)."""
    normalises = [cle_entete(e) for e in entetes]
    trouvees, utilisees = {}, set()
    for cle, alias in CSV_COLONNES.items():
        index = None
        for nom in alias:
            index = next((i for i, t in enumerate(normalises) if t == nom and i not in utilisees), None)
            if index is not None:
                break
        if index is None:
            for nom in alias:
                mots = set(nom.split())
                index = next((i for i, t in enumerate(normalises)
                              if i not in utilisees and len(t.split()) <= 6 and mots <= set(t.split())), None)
                if index is not None:
                    break
        trouvees[cle] = index
        if index is not None:
            utilisees.add(index)
    return trouvees


def _date_csv(valeur) -> datetime | None:
    """« 2026-11-20 », « 20/11/2026 10:30 », « 2026-11-20T08:00:00 »… -> date, ou None."""
    t = texte(valeur)
    if not t:
        return None
    debut = re.split(r"[T ]", t)[0]
    for modele in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d", "%d.%m.%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(debut, modele)
        except ValueError:
            continue
    return None


def _quantite(valeur, unite) -> str:
    t = texte(valeur)
    try:
        nombre = float(t.replace(",", "."))
        if nombre == int(nombre):
            t = str(int(nombre))
    except ValueError:
        pass
    return f"{t} {texte(unite)}".strip()


def lire_csv(chemin) -> tuple[list[dict], list[str]]:
    """Lit le CSV. Retourne (lignes, colonnes_absentes) ; `lignes` au même format que la lecture du classeur Excel
    (clés de scirius.ALIASES, plus « excel_row »). Lève ValueError si une colonne indispensable manque ;
    OSError si le fichier est illisible."""
    brut = Path(chemin).read_bytes()
    contenu = ""
    for encodage in CSV_ENCODAGES:
        try:
            contenu = brut.decode(encodage)
            break
        except UnicodeDecodeError:
            continue
    contenu = contenu.lstrip("﻿")
    premiere = next((ligne for ligne in contenu.splitlines() if ligne.strip()), "")
    if not premiere:
        return [], []
    delimiteur = max((",", ";", "\t", "|"), key=premiere.count)  # Excel français : « ; »
    entetes, colonnes, lignes = None, None, []
    for numero, ligne in enumerate(csv.reader(io.StringIO(contenu, newline=""), delimiter=delimiteur), start=1):
        if not any(texte(c) for c in ligne):
            continue
        if entetes is None:
            entetes = ligne
            colonnes = _associer_colonnes(entetes)
            manquantes = [CSV_TITRES[k] for k in CSV_OBLIGATOIRES if colonnes[k] is None]
            if manquantes:
                trouves = ", ".join(texte(e) for e in entetes if texte(e))[:240]
                raise ValueError(f"colonnes indispensables manquantes ({', '.join(manquantes)}) ;"
                                 f" en-têtes trouvés : {trouves or 'aucun'}")
            continue

        def valeur(cle, ligne=ligne):
            index = colonnes[cle]
            return texte(ligne[index]) if index is not None and index < len(ligne) else ""
        jour = _date_csv(valeur("date"))
        element = {
            "excel_row": numero, "date": jour.strftime("%d/%m/%Y") if jour else valeur("date"),
            "supplier": valeur("supplier"), "desired": "", "stock_item": valeur("stock_item"),
            "storage": valeur("storage"), "nb": "", "qty": _quantite(valeur("qty"), valeur("unit")),
            "batch": valeur("batch"), "product": valeur("product"), "dest": valeur("dest"), "equipe": "",
        }
        if element["stock_item"] or element["batch"] or element["product"]:
            lignes.append(element)
    absentes = [CSV_TITRES[k] for k in CSV_FACULTATIVES if colonnes and colonnes[k] is None]
    return lignes, absentes


# --------------------------------------------------------------------------- paramètres de connexion
def lire_env(dossier) -> dict:
    """Variables du dossier DataScirius : variables Windows > Scirius_PROD.env > .env.
    (Lecture simple « CLE=valeur » : commentaires #, guillemets, « export » acceptés.)"""
    valeurs: dict[str, str] = {}
    for nom in reversed(ENV_NOMS):
        chemin = Path(dossier) / nom
        try:
            lignes = chemin.read_text(encoding="utf-8-sig").splitlines()
        except OSError:
            continue
        for ligne in lignes:
            ligne = ligne.strip()
            if not ligne or ligne.startswith("#") or "=" not in ligne:
                continue
            cle, _, valeur = ligne.partition("=")
            cle = cle.strip()
            if cle.lower().startswith("export "):
                cle = cle[7:].strip()
            valeur = valeur.strip()
            if valeur[:1] in ("\"", "'") and valeur.find(valeur[0], 1) > 0:
                valeur = valeur[1:valeur.find(valeur[0], 1)]  # entre guillemets : le reste de la ligne est ignoré
            else:
                valeur = re.split(r"\s+#", valeur, maxsplit=1)[0].strip()
            if cle:
                valeurs[cle] = valeur
    for cle in list(valeurs) + ["STARLIMS_SERVER", "STARLIMS_DB", "STARLIMS_USER", "STARLIMS_PWD",
                                "STARLIMS_ODBC_DRIVER", "SCIRIUS_PROPRIETAIRES", "SCIRIUS_MAJ_HEURES"]:
        if os.environ.get(cle):
            valeurs[cle] = os.environ[cle]
    return valeurs


def env_present(dossier) -> bool:
    return bool(dossier) and any((Path(dossier) / nom).exists() for nom in ENV_NOMS)


def maj_heures(dossier) -> float:
    """Délai (heures) au-delà duquel le CSV est « trop ancien » : SCIRIUS_MAJ_HEURES du fichier .env."""
    try:
        heures = float(str(lire_env(dossier).get("SCIRIUS_MAJ_HEURES") or "").replace(",", "."))
        return heures if heures > 0 else MAJ_HEURES_DEFAUT
    except ValueError:
        return MAJ_HEURES_DEFAUT


def proprietaires(env: dict) -> tuple[str, ...]:
    liste = tuple(p.strip() for p in (env.get("SCIRIUS_PROPRIETAIRES") or "").split(";") if p.strip())
    return liste or PROPRIETAIRES_DEFAUT


# --------------------------------------------------------------------------- base STARLIMS
def _masquer(message: str, env: dict) -> str:
    mot_de_passe = env.get("STARLIMS_PWD") or ""
    return message.replace(mot_de_passe, "***") if mot_de_passe else message


def choisir_driver(pyodbc, env: dict) -> str:
    if env.get("STARLIMS_ODBC_DRIVER"):
        return env["STARLIMS_ODBC_DRIVER"]
    installes = pyodbc.drivers()
    for nom in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server", "SQL Server"):
        if nom in installes:
            return nom
    raise ExportErreur("Aucun pilote ODBC pour SQL Server (ODBC Driver 17 ou 18) n'est installé sur ce poste : "
                       "la mise à jour depuis la base est impossible ici. Le CSV existant reste utilisé.")


def interroger(env: dict, noms, pyodbc=None) -> tuple[list[str], list[list]]:
    """Exécute la requête. Retourne (colonnes, lignes). `pyodbc` : module de remplacement (tests)."""
    if pyodbc is None:
        try:
            import pyodbc
        except ImportError:
            raise ExportErreur("Le module de connexion à la base (pyodbc) n'est pas inclus dans cette version "
                               "du logiciel.") from None
    driver = choisir_driver(pyodbc, env)
    chaine = (f"DRIVER={{{driver}}};SERVER={env['STARLIMS_SERVER']};"
              f"DATABASE={env.get('STARLIMS_DB') or 'STARLIMS_DATA_PROD'};"
              f"UID={env['STARLIMS_USER']};PWD={env['STARLIMS_PWD']};TrustServerCertificate=yes")
    sql = REQUETE.format(placeholders=", ".join("?" * len(noms)))
    connexion = None
    try:
        connexion = pyodbc.connect(chaine, timeout=30)
        curseur = connexion.cursor()
        curseur.execute(sql, list(noms))
        colonnes = [c[0] for c in curseur.description]
        lignes = [list(r) for r in curseur.fetchall()]
    except Exception as exc:
        raise ExportErreur("Connexion ou requête impossible (réseau / VPN, serveur ou identifiants) : "
                           + _masquer(str(exc), env)[:300]) from None
    finally:
        if connexion is not None:
            try:
                connexion.close()
            except Exception:
                pass
    return colonnes, lignes


# --------------------------------------------------------------------------- fichier CSV
def ecrire_csv_atomique(chemin, colonnes, lignes, igg: str | None = None) -> None:
    """Écrit le CSV (UTF-8 avec BOM, comme le script d'origine) dans un fichier temporaire puis le remplace
    d'un coup : aucun lecteur ne voit un fichier incomplet."""
    chemin = Path(chemin)
    temporaire = chemin.with_name(f"{chemin.name}.{_igg(igg)}_{os.getpid()}.tmp")
    try:
        with open(temporaire, "w", encoding="utf-8-sig", newline="") as fichier:
            ecrivain = csv.writer(fichier, lineterminator="\r\n")
            ecrivain.writerow(colonnes)
            for ligne in lignes:
                ecrivain.writerow(["" if v is None else str(v) for v in ligne])
        os.replace(temporaire, chemin)
    finally:
        try:
            if temporaire.exists():
                temporaire.unlink()
        except OSError:
            pass


def age_minutes(chemin) -> float | None:
    try:
        return (time.time() - Path(chemin).stat().st_mtime) / 60
    except (OSError, TypeError):
        return None


# --------------------------------------------------------------------------- verrou
def _lire_verrou(chemin) -> dict:
    try:
        info = json.loads(Path(chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return info if isinstance(info, dict) else {}


def verrou_actif(dossier) -> dict | None:
    """Infos du verrou d'une mise à jour en cours (non périmé), sinon None."""
    chemin = Path(dossier) / VERROU
    if not chemin.exists():
        return None
    info = _lire_verrou(chemin)
    debut = info.get("t")
    if not isinstance(debut, (int, float)):
        try:
            debut = chemin.stat().st_mtime
        except OSError:
            debut = 0
    if time.time() - debut < VERROU_PERIME_MINUTES * 60:
        return info or {"igg": "?"}
    return None


def prendre_verrou(dossier, igg: str | None = None) -> Path:
    chemin = Path(dossier) / VERROU
    for _ in range(2):
        try:
            descripteur = os.open(str(chemin), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            actif = verrou_actif(dossier)
            if actif:
                raise ExportEnCours(f"Une mise à jour est déjà en cours (lancée par {actif.get('igg') or 'un collègue'}).") from None
            try:
                chemin.unlink()  # verrou oublié : repris
            except OSError:
                pass
            continue
        with os.fdopen(descripteur, "w", encoding="utf-8") as fichier:
            json.dump({"igg": _igg(igg), "t": time.time()}, fichier)
        return chemin
    raise ExportEnCours("Une mise à jour est déjà en cours.")


# --------------------------------------------------------------------------- mise à jour
def mettre_a_jour_csv(dossier, force: bool = False, pyodbc=None, igg: str | None = None) -> dict:
    """Met à jour stock_items.csv depuis la base. Retourne {"etat", "lignes", "chemin"} avec etat :
      "ok"           CSV remplacé ;
      "deja_a_jour"  mis à jour il y a moins de 5 min par un collègue (sauf force=True) ;
      "vide"         la base n'a renvoyé aucune ligne : l'ancien CSV est conservé.
    Lève ExportEnCours (un collègue la fait) ou ExportErreur (message lisible)."""
    dossier = Path(dossier)
    env = lire_env(dossier)
    manquantes = [c for c in ("STARLIMS_SERVER", "STARLIMS_USER", "STARLIMS_PWD") if not env.get(c)]
    if manquantes:
        raise ExportErreur(f"Paramètres de connexion absents ({', '.join(manquantes)}) : vérifiez le fichier "
                           f"{ENV_NOMS[0]} du dossier {dossier}.")
    cible = dossier / EXPORT_CSV
    verrou = prendre_verrou(dossier, igg)
    try:
        if not force:
            age = age_minutes(cible)
            if age is not None and age < DEJA_A_JOUR_MINUTES:
                return {"etat": "deja_a_jour", "lignes": 0, "chemin": cible}
        colonnes, lignes = interroger(env, proprietaires(env), pyodbc)
        if not lignes:
            return {"etat": "vide", "lignes": 0, "chemin": cible}
        try:
            ecrire_csv_atomique(cible, colonnes, lignes, igg)
        except OSError as exc:
            raise ExportErreur(f"Écriture impossible dans {dossier} : {exc}") from None
        return {"etat": "ok", "lignes": len(lignes), "chemin": cible}
    finally:
        try:
            verrou.unlink()
        except OSError:
            pass


def maj_necessaire(dossier, csv_path=None) -> bool:
    """True si la mise à jour automatique est possible (fichier de connexion présent) et si le CSV est absent
    ou plus ancien que SCIRIUS_MAJ_HEURES."""
    if not dossier or not env_present(dossier):
        return False
    age = age_minutes(csv_path if csv_path is not None else Path(dossier) / EXPORT_CSV)
    return age is None or age >= maj_heures(dossier) * 60


def etat_source(parametre: str = "", base=None, racines: list[Path] | None = None) -> dict:
    """Résumé pour les Réglages : dossier DataScirius, CSV trouvé, âge en heures, fichier de connexion présent."""
    dossier = dossier_donnees(parametre, base, racines)
    fichier = trouver_csv(parametre, base, racines)
    minutes = age_minutes(fichier) if fichier else None
    return {"dossier": dossier, "csv": fichier, "age_heures": None if minutes is None else minutes / 60,
            "env": env_present(dossier)}


def ecrire_journal_maj(dossier, message: str, igg: str | None = None) -> None:
    """Une ligne par mise à jour dans maj_scirius.log (200 dernières lignes) : de quoi vérifier une tâche planifiée."""
    chemin = Path(dossier) / "maj_scirius.log"
    ligne = f"{datetime.now():%Y-%m-%d %H:%M:%S} | {_igg(igg)} | {message}"
    try:
        anciennes = chemin.read_text(encoding="utf-8").splitlines()[-199:] if chemin.exists() else []
        chemin.write_text("\n".join(anciennes + [ligne]) + "\n", encoding="utf-8")
    except OSError:
        pass


def texte_resultat(resultat: dict) -> str:
    textes = {"ok": f"mis à jour depuis la base à {datetime.now():%H:%M} ({resultat['lignes']} lignes)",
              "deja_a_jour": "déjà mis à jour par un collègue il y a quelques minutes",
              "vide": "la base n'a renvoyé aucune ligne : le CSV existant est conservé"}
    return textes.get(resultat["etat"], resultat["etat"])


def maj_ligne_de_commande(racine, pyodbc=None) -> int:
    """`MatMethode.exe --maj-scirius` : met à jour le CSV SANS ouvrir la fenêtre (tâche planifiée Windows, pour que
    les autres logiciels aient toujours un CSV à jour même si personne n'ouvre celui-ci).
    Code de sortie : 0 = mis à jour (ou fait par un collègue), 1 = échec."""
    racine = Path(racine)
    parametre = ""
    try:
        d = json.loads((racine / "donnees" / "reglages.json").read_text(encoding="utf-8"))
        parametre = str(d.get("scirius_fichier") or "") if isinstance(d, dict) else ""
    except (OSError, ValueError):
        pass
    dossier = dossier_donnees(parametre, racine)
    if not dossier:
        return 1
    try:
        resultat = mettre_a_jour_csv(dossier, force=True, pyodbc=pyodbc)
    except ExportEnCours:
        ecrire_journal_maj(dossier, "mise à jour déjà en cours par un collègue")
        return 0
    except ExportErreur as exc:
        ecrire_journal_maj(dossier, f"ÉCHEC : {exc}")
        return 1
    except Exception:
        ecrire_journal_maj(dossier, "ÉCHEC : erreur inattendue : " + traceback.format_exc().strip().splitlines()[-1][:200])
        return 1
    ecrire_journal_maj(dossier, {"ok": f"mis à jour ({resultat['lignes']} lignes)", "deja_a_jour": "déjà à jour",
                                 "vide": "la base n'a renvoyé aucune ligne : CSV conservé"}.get(resultat["etat"], resultat["etat"]))
    return 0
