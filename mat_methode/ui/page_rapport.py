"""Cartes de la page Protocole › Édition : résultats d'analyses (ana explorer), figures envoyées par ana explorer, photos SamplesTEK,
documents émis. (La page « Rapport » n'existe plus : le rapport est supprimé, il reste le protocole.)"""
from __future__ import annotations

from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from mat_methode.domain import regles as R
from mat_methode.domain.reglages_ops import auteur
from mat_methode.domain.texte import fmt_dt
from mat_methode.ui import theme
from mat_methode.ui.controleur import Controleur
from mat_methode.ui.widgets import bouton, etiquette, ligne


def table(entetes: list[str], lignes: list[list[str]]) -> QTableWidget:
    t = QTableWidget(len(lignes), len(entetes))
    t.setHorizontalHeaderLabels([h.upper() for h in entetes])
    t.verticalHeader().hide()
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setFocusPolicy(Qt.FocusPolicy.TabFocus)
    t.setWordWrap(True)
    for i, ln in enumerate(lignes):
        for k, v in enumerate(ln):
            it = QTableWidgetItem(v if v else "à saisir")
            if not v:
                it.setForeground(Qt.GlobalColor.darkYellow if not theme.P.sombre else Qt.GlobalColor.yellow)
            t.setItem(i, k, it)
    t.resizeColumnsToContents()
    t.horizontalHeader().setSectionResizeMode(len(entetes) - 1, QHeaderView.ResizeMode.Stretch)
    t.resizeRowsToContents()
    t.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    t.setFixedHeight(t.horizontalHeader().height() + sum(t.rowHeight(i) for i in range(len(lignes))) + 4)
    return t


LIBELLES_EMIS = {"rapport": "Rapport", "protocole": "Protocole", "ordre": "Protocole"}  # « ordre » : ancien nom du protocole


def ligne_emis(m, types: tuple[str, ...], ouvrir, fin: list, vide: str = "Aucun document émis pour l’instant.") -> QWidget:
    """« Ouvrir le dernier … émis » + menu « Tous » des documents émis de ces types (le plus récent d'abord)."""
    from PySide6.QtWidgets import QMenu
    emis = [r for r in reversed(m.rapports) if r.type in types]
    if not emis:
        return ligne(etiquette(vide, secondaire=True), "stretch", *fin)
    d = emis[0]
    quoi = LIBELLES_EMIS.get(d.type, d.type).lower()
    dernier = bouton(f"Ouvrir le dernier {quoi} émis", lambda: ouvrir(d.chemin), tip=d.chemin)
    tous = bouton("Tous  ▾", tip="Documents émis pour cette manip")
    menu = QMenu(tous)
    for r in emis[:15]:
        menu.addAction(f"{LIBELLES_EMIS.get(r.type, r.type)} {r.fmt.upper()} · {fmt_dt(r.le)} · {r.par}", lambda c=r.chemin: ouvrir(c))
    tous.setMenu(menu)
    tous.setStyleSheet("QPushButton::menu-indicator{width:0;}")
    info = etiquette(f"{d.fmt.upper()} · {fmt_dt(d.le)[:10]} · {d.par}", secondaire=True)
    info.setToolTip(f"{LIBELLES_EMIS.get(d.type, d.type)} {d.fmt.upper()} émis le {fmt_dt(d.le)} par {d.par}")
    return ligne(dernier, tous, info, "stretch", *fin)


def prelevements_manip(m) -> list[dict]:
    """Échantillons de la manip (étiquette, n° Aramis, n° Scirius), dans l'ordre du flux."""
    lab = R.etiquettes(m)
    return [{"id": lab[p.id], "aramis": p.aramis, "scirius": p.scirius} for p in R.echantillons_tries(m)]


def carte_resultats(ctrl: Controleur, m, rafraichir, ouvert: bool = True) -> QWidget | None:
    """Carte « Résultats d'analyses » : lignes du classeur d'ana explorer qui portent le n° d'expérience de la manip (et seulement lui).
    Rien sans n° d'expérience ; lecture lancée en arrière-plan si les résultats ne sont pas encore chargés ; mise à jour automatique."""
    from mat_methode.analyses_ptt import libelle
    from mat_methode.ui.widgets import Expander
    pre = prelevements_manip(m)
    experience = m.contexte.experience.strip()
    x = Expander("Résultats d’analyses", "(ana explorer)", ouvert=ouvert)
    if not experience:
        x.ajouter(etiquette("Renseigne le n° d’expérience de la manip (Mat & Méthode › Édition) : ses résultats seront cherchés tout seuls dans ana explorer.",
                            secondaire=True, wrap=True))
        return x

    def actualiser():
        from PySide6.QtWidgets import QApplication
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            ctrl.lire_analyses(forcer=True)
        finally:
            QApplication.restoreOverrideCursor()
        rafraichir()

    lu = ctrl._analyses
    if lu is None:
        ctrl.precharger_analyses()
        x.ajouter(ligne(etiquette("Lecture du classeur des analyses en cours…", secondaire=True), "stretch",
                        bouton("Lire maintenant", actualiser)))
        return x
    res = lu.pour_export(experience, pre)
    if not res:
        txt = (f"Aucun résultat pour l’instant dans ana explorer pour le n° d’expérience {experience} (la page se met à jour toute seule dès qu’il y en a)." if not lu.vide else
               "Classeur des analyses introuvable : " + (" | ".join(lu.ecartes[:2]) or "aucune source") + " (Réglages › Résultats d’analyses).")
        x.ajouter(ligne(etiquette(txt, secondaire=True, wrap=True), "stretch", bouton("Actualiser", actualiser)))
        return x
    n = len(res["echantillons"])
    x.changer_note(f"{n} échantillon{'s' if n > 1 else ''}")
    x.ajouter(ligne(etiquette(f"Retrouvés par le n° d’expérience {experience} · {lu.origine}. Repris dans le PDF Protocole. "
                              "Mise à jour automatique quand le classeur change.", secondaire=True, wrap=True), "stretch",
                    bouton("Actualiser", actualiser, tip="Relire le classeur des analyses tout de suite")))
    echs, analyses = res["echantillons"], res["analyses"]
    entetes = ["Éch.", "N° Aramis", "Labos"] + [libelle(a) for a in analyses]
    lignes = [[e["id"], e.get("aramis") or "", ", ".join(e.get("labos", [])) or "—"] + [e["valeurs"].get(a["nom"], "—") for a in analyses]
              for e in echs]
    t = table(entetes, lignes)
    t.horizontalHeader().setSectionResizeMode(len(entetes) - 1, QHeaderView.ResizeMode.ResizeToContents)
    t.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)  # beaucoup d'analyses : défilement horizontal
    t.setFixedHeight(t.height() + t.horizontalScrollBar().sizeHint().height())
    for i, e in enumerate(echs):
        for k, a in enumerate(analyses):
            it = t.item(i, k + 3)
            if it is not None and e["sources"].get(a["nom"]):
                it.setToolTip(f"{a['nom']} : {e['valeurs'].get(a['nom'], '')} {a.get('unite', '')} — {e['sources'][a['nom']]}")
    x.ajouter(t)
    return x


def carte_figures(ctrl: Controleur, m, rafraichir, ouvrir_fichier, ouvert: bool = True) -> QWidget | None:
    """Carte « Tableaux et graphiques d'ana explorer » : images envoyées par le bouton « → Mat & Méthode » d'ana explorer,
    reprises dans le PDF du rapport, le Word et le Protocole. Rien tant qu'aucune image n'a été envoyée."""
    from PySide6.QtGui import QPixmap

    from mat_methode import lien_ana
    from mat_methode.ui import dialogues as D
    from mat_methode.ui.widgets import Expander
    figs = ctrl.figures_ana(m)
    if not figs:
        return None
    x = Expander("Tableaux et graphiques d’ana explorer", f"{len(figs)}", ouvert=ouvert)
    x.ajouter(etiquette("Envoyés depuis ana explorer (bouton « → Mat & Méthode »). Repris dans le PDF du rapport, le Word et le Protocole.",
                        secondaire=True, wrap=True))

    def retirer(f):
        if D.confirmer(x, "Retirer cette image ?", f"« {f['libelle']} » du {f['le']} ne sera plus dans les documents "
                       "(elle est rangée dans le dossier « retirees », pas effacée).", "Retirer"):
            lien_ana.retirer(f["chemin"])
            rafraichir()

    for f in figs:
        img = QLabel()
        pm = QPixmap(f["chemin"])
        if not pm.isNull():
            img.setPixmap(pm.scaledToWidth(min(760, pm.width()), Qt.TransformationMode.SmoothTransformation))
        img.setToolTip(f["chemin"])
        titre = f"<b>{escape(f['libelle'])}</b>" + (f" · {escape(f['titre'])}" if f["titre"] else "")
        info = etiquette(f"{titre}<br><span style='color:{theme.P.texte2}'>{escape(f['le'])}" + (f" · {escape(auteur(ctrl.reglages, f['par']))}" if f["par"] else "") + "</span>",
                         wrap=True)
        x.ajouter(ligne(info, "stretch", bouton("Ouvrir", lambda c=f["chemin"]: ouvrir_fichier(c), tip="Ouvrir l’image en grand"),
                        bouton("Retirer", lambda f=f: retirer(f), tip="Ne plus mettre cette image dans les documents")))
        x.ajouter(img)
    return x


def vignette(fichier: str, cote: int = 170) -> QLabel:
    """Miniature d'une photo (lecture réduite : rapide même pour une photo 4K)."""
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QImageReader, QPixmap
    lab = QLabel()
    r = QImageReader(fichier)
    r.setAutoTransform(True)
    t = r.size()
    if t.isValid() and t.width() > 0:
        k = cote / max(t.width(), t.height())
        r.setScaledSize(QSize(max(1, int(t.width() * k)), max(1, int(t.height() * k))))
    img = r.read()
    if not img.isNull():
        lab.setPixmap(QPixmap.fromImage(img))
    else:
        lab.setText("photo illisible")
    lab.setFixedSize(cote, cote)
    lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lab.setStyleSheet(f"QLabel{{background:{theme.P.fond};border-radius:6px;}}")
    return lab


def carte_photos(ctrl: Controleur, m, ouvrir_fichier, ouvert: bool = True) -> QWidget | None:
    """Carte « Photos des échantillons (SamplesTEK) » : photos prises avec SamplesTEK, retrouvées par le n° Aramis de chaque
    échantillon. Un clic sur une photo l'ouvre en grand. Rien quand aucun échantillon n'a de n° Aramis."""
    from mat_methode.ui.widgets import Expander, flux_widgets
    pre = prelevements_manip(m)
    if not any(p["aramis"] for p in pre):
        return None
    bloc, lu = ctrl.photos_samplestek(pre)
    n = sum(len(e["photos"]) for e in bloc)
    x = Expander("Photos des échantillons (SamplesTEK)", f"{n} photo{'s' if n > 1 else ''}" if n else "", ouvert=ouvert and bool(n))
    if not bloc:
        x.ajouter(etiquette("Aucune photo SamplesTEK pour les n° Aramis de cette manip." if not lu.erreur else
                            f"{lu.erreur} (Réglages › Photos SamplesTEK).", secondaire=True, wrap=True))
        return x
    x.ajouter(etiquette(f"Retrouvées par le n° Aramis dans {lu.dossier}. Clique une photo pour l’ouvrir en grand. "
                        "Reprises dans le PDF du rapport, le Word et le Protocole.", secondaire=True, wrap=True))
    for e in bloc:
        x.ajouter(etiquette(f"<b>{escape(e['id'])}</b> · n° Aramis {escape(e['aramis'])} · {len(e['photos'])} photo{'s' if len(e['photos']) > 1 else ''}",
                            "titreCarte"))
        cases = []
        for ph in e["photos"]:
            w = QWidget()
            v = QVBoxLayout(w)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(2)
            img = vignette(ph["fichier"])
            img.setCursor(Qt.CursorShape.PointingHandCursor)
            img.setToolTip(ph["fichier"] + (f"\n{ph['commentaire']}" if ph["commentaire"] else ""))
            img.mousePressEvent = lambda _e, c=ph["fichier"]: ouvrir_fichier(c)
            v.addWidget(img)
            # légende sur des lignes courtes (température et culot / incident, date, commentaire) : jamais coupée
            morceaux = ph["legende"].split(" · ")
            quand = next((x for x in morceaux if "/" in x and ":" in x), "")
            haut = " · ".join(x for x in morceaux if x != quand)
            lignes_leg = [(t, i) for t, i in ((haut, False), (quand, False), (ph["commentaire"], True)) if t]
            for txt, ital in lignes_leg:
                lg = etiquette(f"<i>{escape(txt)}</i>" if ital else escape(txt), secondaire=True)
                lg.setFixedWidth(170)
                lg.setToolTip(txt)
                v.addWidget(lg)
            v.addStretch(1)
            # taille explicite : la rangée de photos est mesurée avant que la police (feuille de style) soit appliquée
            w.setFixedSize(170, 170 + 4 + len(lignes_leg) * (img.fontMetrics().height() + 6))
            cases.append(w)
        x.ajouter(flux_widgets(cases))
    return x
