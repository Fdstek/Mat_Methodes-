"""Fenêtres (ContentDialog) : modales, avec voile (scrim), fermeture par Échap ou clic hors de la fenêtre.
Le focus reste dans la fenêtre tant qu'elle est ouverte (§14.7)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QPlainTextEdit,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from mat_methode.domain.texte import fmt_dt
from mat_methode.ui import theme
from mat_methode.ui.widgets import ChampTexte, Liste, bouton, champ, etiquette, ligne


class Voile(QWidget):
    def __init__(self, parent: QWidget, fermer: Callable):
        super().__init__(parent)
        self.setObjectName("scrim")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._fermer = fermer
        self.setGeometry(parent.rect())

    def mousePressEvent(self, _):
        self._fermer()


class Dialogue(QDialog):
    def __init__(self, parent: QWidget, titre: str, largeur: int = 520):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setModal(True)
        self.setAccessibleName(titre)
        self.setMinimumWidth(largeur)
        self.setStyleSheet(f"QDialog{{background:{theme.P.carte};border:1px solid {theme.P.trait};border-radius:8px;}}")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(24, 22, 24, 20)
        self.lay.setSpacing(12)
        t = etiquette(titre, "sousTitre")
        self.lay.addWidget(t)
        self.boutons = QHBoxLayout()
        self.boutons.addStretch(1)
        self._voile = None

    def finir(self):
        self.lay.addSpacing(6)
        self.lay.addLayout(self.boutons)

    def exec(self):
        fen = self.parentWidget().window()
        self._voile = Voile(fen, self.reject)
        self._voile.show()
        self.adjustSize()
        g = fen.geometry()
        self.move(g.x() + (g.width() - self.width()) // 2, g.y() + max(40, (g.height() - self.height()) // 3))
        try:
            return super().exec()
        finally:
            self._voile.deleteLater()


def confirmer(parent, titre: str, message: str, libelle: str = "Confirmer", danger=True) -> bool:
    d = Dialogue(parent, titre)
    d.lay.addWidget(etiquette(message, wrap=True))
    d.boutons.addWidget(bouton("Annuler", d.reject))
    ok = bouton(libelle, d.accept, accent=not danger, danger=danger)
    ok.setDefault(True)
    d.boutons.addWidget(ok)
    d.finir()
    return d.exec() == QDialog.DialogCode.Accepted


def informer(parent, titre: str, message: str) -> None:
    d = Dialogue(parent, titre)
    corps = etiquette(message, wrap=True)
    haut = max(200, int(parent.window().height() * 0.6))  # long texte (Nouveautés) : défilement, le bouton OK reste visible
    zone = QScrollArea()
    zone.setWidgetResizable(True)
    zone.setFrameShape(QFrame.Shape.NoFrame)
    zone.setStyleSheet("QScrollArea{background:transparent;}")
    zone.setWidget(corps)
    corps.setStyleSheet("background:transparent;")
    zone.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    d.lay.addWidget(zone)
    zone.setFixedHeight(min(haut, corps.heightForWidth(470) + 8 if corps.hasHeightForWidth() else corps.sizeHint().height() + 8))
    ok = bouton("OK", d.accept, accent=True)
    ok.setDefault(True)
    d.boutons.addWidget(ok)
    d.finir()
    d.exec()


def demander_texte(parent, titre: str, libelle: str, valeur: str = "", aide: str = "", bouton_ok: str = "Renommer") -> str | None:
    """Petite fenêtre de saisie (renommer). Retourne le texte, ou None si annulé."""
    d = Dialogue(parent, titre)
    if aide:
        d.lay.addWidget(etiquette(aide, secondaire=True, wrap=True))
    champ_ = ChampTexte(valeur)
    champ_.selectAll()
    d.lay.addWidget(champ(libelle, champ_))
    d.boutons.addWidget(bouton("Annuler", d.reject))
    ok = bouton(bouton_ok, d.accept, accent=True)
    ok.setDefault(True)
    d.boutons.addWidget(ok)
    d.finir()
    champ_.setFocus()
    if d.exec() != QDialog.DialogCode.Accepted:
        return None
    return champ_.text().strip()


def dupliquer_groupe(parent, nom: str, nb_etapes: int, nb_echantillons: int) -> tuple[int, bool] | None:
    """Combien de copies de la grande étape, et faut-il recopier ses échantillons ? None si annulé."""
    from PySide6.QtWidgets import QCheckBox
    d = Dialogue(parent, f"Dupliquer la grande étape · {nom}")
    d.lay.addWidget(etiquette(f"Les {nb_etapes} sous-étape{'s' if nb_etapes > 1 else ''} (conditions, réactifs, matériel) sont recopiées "
                              "juste après la grande étape. La numérotation des étapes suit.", secondaire=True, wrap=True))
    nb = Liste([str(k) for k in range(1, 11)], "1", vide=None)
    nb.setAccessibleName("Nombre de copies")
    d.lay.addWidget(champ("Nombre de copies", nb))
    ech = QCheckBox(f"Recopier aussi les échantillons ({nb_echantillons}), sans leurs numéros Scirius / Aramis")
    ech.setChecked(nb_echantillons > 0)
    ech.setEnabled(nb_echantillons > 0)
    d.lay.addWidget(ech)
    d.boutons.addWidget(bouton("Annuler", d.reject))
    ok = bouton("Dupliquer", d.accept, accent=True)
    ok.setDefault(True)
    d.boutons.addWidget(ok)
    d.finir()
    if d.exec() != QDialog.DialogCode.Accepted:
        return None
    return int(nb.currentData() or 1), ech.isChecked()


def demander_nombre(parent, titre: str, aide: str, libelle: str = "Nombre de copies", maxi: int = 10) -> int | None:
    """Petite fenêtre « combien ? » (1 à maxi). None si annulé."""
    d = Dialogue(parent, titre)
    if aide:
        d.lay.addWidget(etiquette(aide, secondaire=True, wrap=True))
    nb = Liste([str(k) for k in range(1, maxi + 1)], "1", vide=None)
    nb.setAccessibleName(libelle)
    d.lay.addWidget(champ(libelle, nb))
    d.boutons.addWidget(bouton("Annuler", d.reject))
    ok = bouton("Dupliquer", d.accept, accent=True)
    ok.setDefault(True)
    d.boutons.addWidget(ok)
    d.finir()
    if d.exec() != QDialog.DialogCode.Accepted:
        return None
    return int(nb.currentData() or 1)


def attendre_fil(fonction, delai: int = 180):
    """Exécute `fonction` dans un fil séparé pendant que l'écran reste vivant (la fenêtre ne se fige pas) ; retourne son résultat."""
    import threading
    import time

    from PySide6.QtWidgets import QApplication
    res: dict = {}

    def travail():
        try:
            res["v"] = fonction()
        except Exception as ex:
            res["e"] = ex
    fil = threading.Thread(target=travail, daemon=True)
    fil.start()
    limite = time.time() + delai
    while fil.is_alive() and time.time() < limite:
        QApplication.processEvents()
        time.sleep(0.05)
    if "e" in res:
        raise res["e"]
    return res.get("v")


def chercher_scirius(parent, lire, requete: str = "", pour: str = "", noms: list[str] | None = None, maj=None) -> dict | None:
    """Recherche dans l'extraction Scirius (stock_items.csv). `lire(forcer, etape)` retourne une Lecture ;
    `maj()` (facultatif) met à jour l'extraction depuis la base et retourne (texte d'état, erreur).
    Retourne la ligne choisie (dict) ou None (on saisit alors à la main)."""
    from PySide6.QtWidgets import QApplication

    from mat_methode import scirius as S
    d = Dialogue(parent, "Chercher dans Scirius" + (f" · {pour}" if pour else ""), 1000)
    etat = etiquette("Lecture des données Scirius…", secondaire=True, wrap=True)
    zone = ChampTexte(requete, "Nom du produit, lot, n° Scirius, fournisseur…")
    zone.setClearButtonEnabled(True)
    from PySide6.QtWidgets import QCheckBox
    filtre = QCheckBox(f"Seulement les réceptions de {', '.join(noms)}" if noms else "")
    filtre.setChecked(bool(noms))
    filtre.setVisible(bool(noms))
    d.lay.addWidget(champ("Rechercher", zone))
    d.lay.addWidget(filtre)
    d.lay.addWidget(etat)
    t = QTableWidget(0, len(S.COLONNES))
    t.setHorizontalHeaderLabels([titre for _, titre in S.COLONNES])
    t.verticalHeader().hide()
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    t.setMinimumHeight(380)
    t.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
    d.lay.addWidget(t)
    etat_lecture = {"lu": None, "visibles": [], "note": ""}

    def afficher():
        lu = etat_lecture["lu"]
        if lu is None:
            return
        lignes = S.chercher(lu.lignes, zone.text(), noms=noms if filtre.isChecked() else None)
        etat_lecture["visibles"] = lignes
        t.setRowCount(len(lignes))
        for i, ln in enumerate(lignes):
            for k, (cle, _) in enumerate(S.COLONNES):
                t.setItem(i, k, QTableWidgetItem(ln.get(cle, "")))
        t.resizeColumnsToContents()
        t.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        if lignes:
            t.selectRow(0)
        n = len(lu.lignes)
        etat.setText((f"{len(lignes)} ligne(s) sur {n} · {lu.origine}" if n else
                      "Données Scirius introuvables ou illisibles depuis ce poste. Vous pouvez saisir les informations à la main. "
                      + (" | ".join(lu.ecartes[:3]) if lu.ecartes else "")) + etat_lecture["note"])

    def charger(forcer=False):
        etat.setText("Lecture des données Scirius…")

        def etape(texte):
            etat.setText(texte)
            QApplication.processEvents()
        QApplication.processEvents()
        etat_lecture["lu"] = lire(forcer, etape)
        afficher()

    choix = {"ligne": None}

    def utiliser():
        i = t.currentRow()
        if 0 <= i < len(etat_lecture["visibles"]):
            choix["ligne"] = etat_lecture["visibles"][i]
            d.accept()

    zone.textChanged.connect(lambda *_: afficher())
    filtre.toggled.connect(lambda *_: afficher())
    zone.returnPressed.connect(utiliser)
    t.doubleClicked.connect(lambda *_: utiliser())
    def mettre_a_jour():
        etat_lecture["note"] = ""
        etat.setText("Mise à jour depuis la base Scirius… (interrogation de la base STARLIMS : quelques secondes)")
        QApplication.processEvents()
        try:
            texte, erreur = attendre_fil(maj)
        except Exception as ex:
            texte, erreur = "mise à jour impossible", str(ex)
        charger(True)
        etat_lecture["note"] = (f"  ⚠ Mise à jour impossible : {erreur}. Les données affichées sont celles du dernier fichier." if erreur
                                else f"  ✓ Données Scirius {texte}.")
        afficher()

    d.boutons.insertWidget(0, bouton("Relire le fichier", lambda: charger(True), tip="Relire l'extraction Scirius (stock_items.csv)"))
    if maj is not None:
        d.boutons.insertWidget(1, bouton("Mettre à jour depuis la base Scirius", mettre_a_jour,
                                         tip="Interroge la base STARLIMS et réécrit stock_items.csv (partagé avec le logiciel Fractionnement)"))
    d.boutons.addWidget(bouton("Saisir à la main", d.reject))
    ok = bouton("Utiliser cette ligne", utiliser, accent=True)
    d.boutons.addWidget(ok)
    d.finir()
    from PySide6.QtCore import QTimer
    QTimer.singleShot(50, lambda: charger(False))
    zone.setFocus()
    d.exec()
    return choix["ligne"]


def nouvelle_manip(parent, manips: list[tuple[str, str]]) -> tuple[str, str] | None:
    """Retourne (nom, id de la manip de départ ou "")."""
    d = Dialogue(parent, "Nouvelle manip")
    nom = ChampTexte("", "Ex. Désacidification acétone")
    d.lay.addWidget(champ("Nom", nom))
    base = Liste([i for i, _ in manips], "", vide="Une manip vide", libelles=dict(manips))
    d.lay.addWidget(champ("Partir de", base))
    d.boutons.addWidget(bouton("Annuler", d.reject))
    ok = bouton("Créer", d.accept, accent=True)
    ok.setDefault(True)
    d.boutons.addWidget(ok)
    d.finir()
    nom.setFocus()
    if d.exec() != QDialog.DialogCode.Accepted:
        return None
    return nom.text().strip() or "Nouvelle manip", base.currentData() or ""


def importer(parent, dossier: str, traiter: Callable[[dict], str]) -> bool:
    """Import d'un ancien rapport : fichier PDF (extraction), fichier JSON, ou JSON collé.
    `traiter` retourne un message d'erreur, ou "" si l'import a réussi."""
    d = Dialogue(parent, "Importer un ancien rapport", 620)
    d.lay.addWidget(etiquette("Choisis le rapport PDF (texte, pas scanné) ou le fichier JSON exporté. "
                              "Tu peux aussi coller le JSON produit par l’extraction.", secondaire=True, wrap=True))
    zone = QPlainTextEdit()
    zone.setPlaceholderText("Coller le JSON ici")
    zone.setMinimumHeight(180)
    zone.setTabChangesFocus(True)
    erreur = etiquette("", wrap=True)
    erreur.setStyleSheet(f"color:{theme.P.danger};")

    def depuis_fichier():
        f, _ = QFileDialog.getOpenFileName(d, "Choisir un ancien rapport", dossier, "Rapport PDF ou JSON (*.pdf *.json)")
        if not f:
            return
        try:
            if f.lower().endswith(".pdf"):
                from mat_methode.extraction.extract_mm import extraire
                res = extraire(f)
                if not res.get("etapes"):
                    erreur.setText("Import impossible : " + (" ".join(res.get("alertes", [])) or "aucune étape reconnue."))
                    return
                data = res
            else:
                data = json.loads(Path(f).read_text(encoding="utf-8"))
        except Exception as ex:
            erreur.setText(f"Fichier non reconnu : {ex}")
            return
        msg = traiter(data)
        if msg:
            erreur.setText(msg)
        else:
            d.accept()

    def depuis_zone():
        try:
            data = json.loads(zone.toPlainText())
        except json.JSONDecodeError as ex:
            erreur.setText(f"JSON non reconnu : {ex.msg} (ligne {ex.lineno}). Vérifie le contenu collé.")
            return
        msg = traiter(data)
        if msg:
            erreur.setText(msg)
        else:
            d.accept()

    b = bouton("Choisir un fichier PDF ou JSON…", depuis_fichier, accent=True)
    d.lay.addWidget(b)
    d.lay.addWidget(champ("Ou coller le JSON", zone))
    d.lay.addWidget(erreur)
    d.boutons.addWidget(bouton("Annuler", d.reject))
    d.boutons.addWidget(bouton("Importer le texte collé", depuis_zone))
    d.finir()
    return d.exec() == QDialog.DialogCode.Accepted


def importer_mm(parent, dossier: str, traiter: Callable[[dict], str]) -> bool:
    """Import d'un ancien Mat & Méthode écrit à la main : fichier Word (.docx) ou texte (.txt), ou texte collé.
    Les étapes sont reconnues par mots-clés, comme pour un ancien rapport. `traiter` retourne un message d'erreur, ou ""."""
    from mat_methode.extraction.extract_mm import extraire_texte, lire_texte
    d = Dialogue(parent, "Importer un ancien Mat & Méthode", 620)
    d.lay.addWidget(etiquette("Choisis le fichier Word (.docx), PDF ou texte (.txt) du Mat & Méthode, ou colle son texte. "
                              "Les étapes (chauffage, filtration, désacidification…) sont reconnues par mots-clés : vérifie-les ensuite.",
                              secondaire=True, wrap=True))
    zone = QPlainTextEdit()
    zone.setPlaceholderText("Coller ici le texte du Mat & Méthode (2.1 à 2.4, ou seulement les méthodes)")
    zone.setMinimumHeight(200)
    zone.setTabChangesFocus(True)
    erreur = etiquette("", wrap=True)
    erreur.setStyleSheet(f"color:{theme.P.danger};")

    def importer_texte(texte: str, source: str):
        res = extraire_texte(texte, source)
        if not res.get("etapes"):
            erreur.setText("Import impossible : " + (" ".join(res.get("alertes", [])) or "aucune étape reconnue."))
            return
        msg = traiter(res)
        if msg:
            erreur.setText(msg)
        else:
            d.accept()

    def depuis_fichier():
        f, _ = QFileDialog.getOpenFileName(d, "Choisir un ancien Mat & Méthode", dossier, "Word, PDF ou texte (*.docx *.pdf *.txt *.md)")
        if not f:
            return
        try:
            texte = lire_texte(f)
        except Exception as ex:
            erreur.setText(f"Fichier non reconnu : {ex}")
            return
        importer_texte(texte, Path(f).name)

    d.lay.addWidget(bouton("Choisir un fichier Word, PDF ou texte…", depuis_fichier, accent=True))
    d.lay.addWidget(champ("Ou coller le texte", zone))
    d.lay.addWidget(erreur)
    d.boutons.addWidget(bouton("Annuler", d.reject))
    d.boutons.addWidget(bouton("Importer le texte collé", lambda: importer_texte(zone.toPlainText(), "texte collé")))
    d.finir()
    return d.exec() == QDialog.DialogCode.Accepted


FORMATS = [("pdf", "PDF avec le schéma du flux (.pdf)"), ("docx", "Word (.docx)"), ("protocole", "Protocole de paillasse (.pdf)"), ("md", "Texte (Markdown)"),
           ("html", "Rapport imprimable (HTML)"), ("json", "Données (JSON)")]


def exporter(parent, titre: str, contenu: Callable[[str], str], enregistrer: Callable[[str], None]) -> None:
    """Fenêtre « Autres formats » (W07). `contenu(fmt)` donne le texte des formats texte ;
    `enregistrer(fmt)` ouvre « Enregistrer sous »."""
    d = Dialogue(parent, titre, 640)
    fmt = Liste([k for k, _ in FORMATS], "pdf", vide=None, libelles=dict(FORMATS))
    d.lay.addWidget(champ("Format", fmt))
    info = etiquette("", secondaire=True, wrap=True)
    apercu = QPlainTextEdit()
    apercu.setReadOnly(True)
    apercu.setMinimumHeight(240)
    apercu.setProperty("mono", True)
    d.lay.addWidget(info)
    d.lay.addWidget(apercu)
    copier = bouton("Copier", lambda: (QGuiApplication.clipboard().setText(apercu.toPlainText()), copier.setText("Copié")))
    ok = bouton("Enregistrer…", lambda: (enregistrer(fmt.currentData()), d.accept()), accent=True)

    def maj():
        f = fmt.currentData()
        binaire = f in ("pdf", "docx", "protocole")
        apercu.setVisible(not binaire)
        copier.setVisible(not binaire)
        copier.setText("Copier")
        info.setText("Le rapport complet : flux avec les prélèvements, texte Matériel et méthodes, détail par phase, tableaux. "
                     "Les valeurs manquantes sont signalées « à saisir »." if binaire else "")
        info.setVisible(binaire)
        if not binaire:
            apercu.setPlainText(contenu(f))
        ok.setText({"pdf": "Enregistrer le PDF…", "docx": "Enregistrer le document Word…", "ordre": "Enregistrer l’ordre de manipulation…"}
                   .get(f, "Enregistrer…"))
        d.adjustSize()

    fmt.currentIndexChanged.connect(lambda *_: maj())
    d.boutons.addWidget(bouton("Fermer", d.reject))
    d.boutons.addWidget(copier)
    d.boutons.addWidget(ok)
    d.finir()
    maj()
    d.exec()


def journal(parent, m, reglages=None) -> None:
    from mat_methode.domain.reglages_ops import auteur, journal_complet
    d = Dialogue(parent, "Journal des modifications", 720)
    lance = f"Manip lancée le {fmt_dt(m.lancee.le)} par {auteur(reglages, m.lancee.par)}. " if m.lancee else "Manip pas encore lancée. "
    d.lay.addWidget(etiquette(lance + f"Version {m.rev}, enregistrée le {fmt_dt(m.maj)}. Changements de statut et modifications après "
                              "lancement ; le journal ne peut être ni modifié ni effacé.", secondaire=True, wrap=True))
    lignes = journal_complet(reglages, m)
    if lignes:
        t = QTableWidget(len(lignes), 3)
        t.setHorizontalHeaderLabels(["Date et heure", "Par", "Modification"])
        t.verticalHeader().hide()
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        t.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        for i, j in enumerate(lignes):
            for k, v in enumerate((fmt_dt(j[0]), j[1], j[2])):
                t.setItem(i, k, QTableWidgetItem(v))
        t.resizeColumnsToContents()
        t.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        t.setMinimumHeight(min(420, 40 + 32 * len(lignes)))
        d.lay.addWidget(t)
    else:
        d.lay.addWidget(etiquette("Aucun changement de statut ni modification après lancement."))
    f = bouton("Fermer", d.accept, accent=True)
    f.setDefault(True)
    d.boutons.addWidget(f)
    d.finir()
    d.exec()


def conflit(parent, autre: str) -> str:
    """Retourne « recharger » ou « copie »."""
    d = Dialogue(parent, "Cette manip a été modifiée ailleurs", 560)
    d.lay.addWidget(etiquette(f"{autre} a enregistré une autre version pendant que tu travaillais. Rien n’a été écrasé. "
                              "Que veux-tu faire de tes modifications ?", wrap=True))
    choix = {"v": "copie"}
    d.boutons.addWidget(bouton(f"Recharger la version de {autre}", lambda: (choix.update(v="recharger"), d.accept())))
    c = bouton("Enregistrer ma version comme copie", lambda: (choix.update(v="copie"), d.accept()), accent=True)
    c.setDefault(True)
    d.boutons.addWidget(c)
    d.finir()
    d.exec()  # Échap = garder ma version en copie (aucune perte)
    return choix["v"]


def conditions_operation(parent, operation: str, defauts: dict) -> dict | None:
    """Conditions activées d'office (avec leur valeur) quand on ajoute cette opération à un flux. None si annulé."""
    from mat_methode.domain.models import CONDITIONS_OPERATION
    from mat_methode.ui.widgets import NumberBox, ToggleSwitch
    d = Dialogue(parent, f"Conditions par défaut : {operation}")
    d.lay.addWidget(etiquette("Ces conditions sont activées d’office quand tu ajoutes cette opération à un flux ; tu peux toujours les changer dans l’étape. "
                              "Sous vide : laisse la pression vide pour « sous vide » sans valeur.", secondaire=True, wrap=True))
    lignes = {}
    for cle, libelle, unite in CONDITIONS_OPERATION:
        on = cle in defauts
        interrupteur = ToggleSwitch(libelle, on)
        valeur = NumberBox(defauts.get(cle) or None, unite, "")
        valeur.setMaximumWidth(150)
        valeur.setEnabled(on)
        interrupteur.toggled.connect(valeur.setEnabled)
        d.lay.addWidget(ligne(interrupteur, "stretch", valeur))
        lignes[cle] = (interrupteur, valeur)
    d.boutons.addWidget(bouton("Annuler", d.reject))
    ok = bouton("Enregistrer", d.accept, accent=True)
    ok.setDefault(True)
    d.boutons.addWidget(ok)
    d.finir()
    if d.exec() != QDialog.DialogCode.Accepted:
        return None
    return {cle: (v.lire() or 0.0) for cle, (t, v) in lignes.items() if t.isChecked() and (cle == "vide" or v.lire())}


def choisir_version(parent, nom_manip: str, versions: list, nom_de, nom_statut=lambda e: e) -> tuple[str, bool] | None:
    """Deux postes ont enregistré une manip en même temps : les versions côte à côte, les différences en gras.
    Retourne (fichier à garder, conserver aussi les autres comme nouvelles manips) ou None si annulé."""
    from PySide6.QtWidgets import QFrame, QHBoxLayout

    from mat_methode.domain.texte import fmt_dt
    d = Dialogue(parent, f"Deux versions de « {nom_manip} »", largeur=860)
    d.lay.addWidget(etiquette("Deux postes ont enregistré en même temps. Rien n’est perdu : choisis la version à garder ; l’autre reste dans l’historique "
                              "et peut aussi devenir une nouvelle manip. Les différences sont en gras.", secondaire=True, wrap=True))
    lignes = []
    for v, m in versions:
        lignes.append([("Nom", m.nom), ("Statut", nom_statut(m.etat)), ("Version n°", str(m.rev)), ("Enregistrée le", fmt_dt(m.maj)),
                       ("Par", nom_de(m.modifie_par) if m.modifie_par else "—"), ("Poste", v.poste.split("_")[0]),
                       ("Étapes", str(len(m.etapes))), ("Échantillons", str(len(m.prelevements))), ("Objectif", m.contexte.objectif or "—"),
                       ("Journal", f"{len(m.journal)} modification(s)")])
    choix: dict = {}
    cartes = QHBoxLayout()
    cartes.setSpacing(12)
    for k, ((v, m), champs) in enumerate(zip(versions, lignes)):
        f = QFrame()
        f.setObjectName("sousCarte")
        lv = QVBoxLayout(f)
        lv.setContentsMargins(12, 10, 12, 10)
        lv.setSpacing(4)
        lv.addWidget(etiquette(f"Version {k + 1}" + (" · la plus récente" if k == 0 else ""), "titreCarte"))
        for j, (lib, val) in enumerate(champs):
            diff = len({lignes[i][j][1] for i in range(len(lignes))}) > 1
            lv.addWidget(etiquette(f"{lib} : <b>{val}</b>" if diff else f"{lib} : {val}", wrap=True))
        lv.addStretch(1)
        lv.addWidget(bouton("Garder cette version", lambda f=v.fichier: (choix.update(fichier=f, copier=False), d.accept()), accent=True))
        lv.addWidget(bouton("Garder celle-ci et l’autre en nouvelle manip", lambda f=v.fichier: (choix.update(fichier=f, copier=True), d.accept()),
                            tip="La version non choisie devient une nouvelle manip « (version de <poste>) »"))
        cartes.addWidget(f, 1)
    d.lay.addLayout(cartes)
    d.boutons.addWidget(bouton("Plus tard", d.reject))
    d.finir()
    if d.exec() != QDialog.DialogCode.Accepted or not choix:
        return None
    return choix["fichier"], choix["copier"]
