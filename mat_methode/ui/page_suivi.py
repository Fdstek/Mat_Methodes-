"""Page « Suivi » : chiffres clés, statut des manips par tag, manips réalisées par mois, manips à surveiller."""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import QEvent, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QSizePolicy, QToolTip, QVBoxLayout, QWidget

from mat_methode.domain import suivi as S
from mat_methode.domain.models import ANNULEE, ARCHIVEE, BROUILLON, ENCOURS, REALISEE, STATUTS, VALIDEE
from mat_methode.domain.reglages_ops import couleur_tag
from mat_methode.domain.regles import tous_les_tags
from mat_methode.ui import colonnes as C
from mat_methode.ui import theme
from mat_methode.ui.controleur import Controleur
from mat_methode.ui.widgets import bouton, carte, etiquette, flux_widgets, vider

COULEURS = {REALISEE: "#1B9E5A", ENCOURS: "#0067C0", VALIDEE: "#62ACF0", BROUILLON: "#D99000", ANNULEE: "#B4B4B4"}
COULEURS_SOMBRE = {REALISEE: "#1B9E5A", ENCOURS: "#2070D0", VALIDEE: "#58A4E8", BROUILLON: "#C98500", ANNULEE: "#8A8A8A"}
LARG_TAG, LARG_NOMBRES = 150, (58, 84, 70)
APERCU = 6  # manips montrées avant « Tout afficher »


def couleur(statut: str) -> str:
    return (COULEURS_SOMBRE if theme.P.sombre else COULEURS)[statut]


def libelle(statut: str) -> str:
    return STATUTS[statut][0]


def texte_jours(n: int) -> str:
    return "aujourd’hui" if n == 0 else f"{n} jour{'s' if n > 1 else ''}"


def texte_depuis(n: int, sur: bool) -> str:
    if n == 0:
        return "aujourd’hui"
    return f"depuis {'' if sur else 'au moins '}{texte_jours(n)}"


def forme(r: QRectF, arrondi: str = "") -> QPainterPath:
    """Rectangle dont seul le bout (« droite » ou « haut ») est arrondi, sans raccord visible."""
    plein = QPainterPath()
    if not arrondi:
        plein.addRect(r)
        return plein
    rond = QPainterPath()
    rond.addRoundedRect(r, 4, 4)
    plein.addRect(QRectF(r.x(), r.y(), r.width() / 2, r.height()) if arrondi == "droite" else
                  QRectF(r.x(), r.y() + r.height() / 2, r.width(), r.height() / 2))
    return rond.united(plein).simplified()


class BarreStatuts(QWidget):
    """Barre d'un tag, découpée par statut ; sa longueur dépend du nombre de manips. Le détail est aussi en infobulle."""

    def __init__(self, comptes: dict[str, int], maximum: int):
        super().__init__()
        self.comptes, self.maximum = comptes, max(1, maximum)
        self.setFixedHeight(22)
        self.setMinimumWidth(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        detail = ", ".join(f"{libelle(s)} : {n}" for s, n in comptes.items() if n)
        self.setAccessibleName(detail)
        self.setToolTip(detail)

    def morceaux(self) -> list[tuple[str, int, QRectF]]:
        pleins = [(s, n) for s, n in self.comptes.items() if n]
        total = sum(n for _, n in pleins)
        if not total:
            return []
        utile = max(1.0, self.width() * total / self.maximum - 2 * (len(pleins) - 1))
        x, out = 0.0, []
        for s, n in pleins:
            w = max(3.0, utile * n / total)
            out.append((s, n, QRectF(x, 0, w, self.height())))
            x += w + 2
        return out

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        f = self.font()
        f.setPointSizeF(9)
        f.setBold(True)
        p.setFont(f)
        ms = self.morceaux()
        for i, (s, n, r) in enumerate(ms):
            c = QColor(couleur(s))
            chemin = forme(r, "droite" if i == len(ms) - 1 else "")
            p.fillPath(chemin, c)
            if p.fontMetrics().horizontalAdvance(str(n)) + 4 <= r.width():  # sinon : infobulle
                p.setPen(QColor("#FFFFFF" if s in (REALISEE, ENCOURS) else "#1A1A1A"))
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, str(n))


class Histogramme(QWidget):
    """Manips réalisées par mois."""
    HAUT, BAS = 22, 24

    def __init__(self, valeurs: list[tuple[str, int]]):
        super().__init__()
        self.valeurs = valeurs
        self.setMinimumHeight(170)
        self.setMinimumWidth(240)
        self.setAccessibleName("Manips réalisées par mois : " + ", ".join(f"{m} : {n}" for m, n in valeurs))

    def _pas(self) -> float:
        return self.width() / max(1, len(self.valeurs))

    def event(self, e):
        if e.type() == QEvent.Type.ToolTip:
            k = int(e.pos().x() / self._pas())
            if 0 <= k < len(self.valeurs):
                m, n = self.valeurs[k]
                QToolTip.showText(e.globalPos(), f"{m} : {n} réalisée{'s' if n > 1 else ''}", self)
            return True
        return super().event(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        f = self.font()
        f.setPointSizeF(9)
        p.setFont(f)
        pas, base = self._pas(), self.height() - self.BAS
        haut = max([n for _, n in self.valeurs] + [1])
        for k, (mois, n) in enumerate(self.valeurs):
            h = (base - self.HAUT) * n / haut
            lg = min(32.0, pas * 0.6)
            r = QRectF(k * pas + (pas - lg) / 2, base - h, lg, h)
            if n:
                p.fillPath(forme(r, "haut"), QColor(couleur(REALISEE)))
            p.setPen(QColor(theme.P.texte))
            p.drawText(QRectF(k * pas, base - h - 20, pas, 18), Qt.AlignmentFlag.AlignCenter, str(n))
            p.setPen(QColor(theme.P.texte2))
            p.drawText(QRectF(k * pas, base + 3, pas, self.BAS - 3), Qt.AlignmentFlag.AlignCenter, mois.split(" ")[0])
        p.setPen(QColor(theme.P.trait))
        p.drawLine(0, int(base), self.width(), int(base))


def marque_statut(statut: str) -> QWidget:
    """Carré de couleur et nom du statut."""
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(6)
    carre = QFrame()
    carre.setObjectName("carreStatut")
    carre.setFixedSize(10, 10)
    carre.setStyleSheet(f"QFrame#carreStatut{{background:{couleur(statut)};border-radius:3px;}}")
    lay.addWidget(carre)
    lay.addWidget(etiquette(libelle(statut)))
    lay.addStretch(1)
    return w


class PageSuivi(QWidget):
    ouvrir = Signal(str)

    def __init__(self, ctrl: Controleur):
        super().__init__()
        self.ctrl = ctrl
        self.filtres = C.Filtres()
        self.mois = 6
        self.deplies: set[str] = set()  # tags dépliés
        self.complets: set[str] = set()  # listes entièrement affichées
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(14)

    def _actualiser(self):
        f = getattr(self, "sur_place", None)
        f() if f else self.rafraichir()

    def _periode(self, mois: int):
        self.mois = mois
        self._actualiser()

    def _basculer(self, ensemble: set[str], cle: str):
        (ensemble.discard if cle in ensemble else ensemble.add)(cle)
        self._actualiser()

    # ------------------------------------------------------------ page
    def rafraichir(self):
        ctrl, r, auj = self.ctrl, self.ctrl.reglages, date.today()
        vider(self.lay)
        base = S.retenues(ctrl.manips, self.mois, auj)
        chips: list[QWidget] = [etiquette("Période", secondaire=True)]
        for n, texte in S.PERIODES:
            b = bouton(texte, lambda n=n: self._periode(n))
            b.setProperty("chip", True)
            b.setCheckable(True)
            b.setChecked(self.mois == n)
            chips.append(b)
        self.lay.addWidget(flux_widgets(chips))
        self.lay.addWidget(self.filtres.barre(base, r, self._actualiser, tous_les_tags(base, r.ordre_tags), statuts=False))
        note = "La période concerne les manips réalisées ou annulées ; celles qui restent à faire sont toujours comptées."
        inconnues = sum(S.statut_effectif(m) is None for m in ctrl.manips)
        if inconnues:
            note += f" {inconnues} manip(s) archivée(s) sans historique de statut : non comptée(s)."
        self.lay.addWidget(etiquette(note, secondaire=True, wrap=True))
        manips = self.filtres.appliquer(base)
        surveiller = S.a_surveiller(manips, auj)
        self.lay.addWidget(self._chiffres(S.Ligne("", manips), len(surveiller)))
        self.lay.addWidget(self._carte_tags(manips, auj))
        bas = QWidget()
        h = QHBoxLayout(bas)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(14)
        f, v = carte()
        v.addWidget(etiquette("Manips réalisées par mois" + ("" if self.mois else " (12 derniers mois)"), "titreCarte", wrap=True))
        v.addWidget(Histogramme(S.realisees_par_mois(manips, self.mois, auj)), 1)
        h.addWidget(f, 1)
        h.addWidget(self._carte_surveiller(surveiller, auj), 1)
        self.lay.addWidget(bas)
        self.lay.addStretch(1)

    def _chiffres(self, tout: S.Ligne, n_surveiller: int) -> QWidget:
        c, d = tout.comptes, tout.delai
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        periode = "depuis le début" if not self.mois else f"sur les {self.mois} derniers mois"
        for titre, valeur, note in (("À réaliser", str(c[VALIDEE]), "validées, pas commencées"),
                                    ("En cours", str(c[ENCOURS]), "commencées"),
                                    ("Réalisées", str(c[REALISEE]), periode),
                                    ("Délai habituel", "—" if d is None else f"{d} j", "de Validée à Réalisée"),
                                    ("À surveiller", str(n_surveiller), f"même statut depuis plus de {S.JOURS_SURVEILLER} jours")):
            f, v = carte()
            v.setSpacing(2)
            v.addWidget(etiquette(titre, secondaire=True))
            e = etiquette(valeur, "titrePage")
            e.setAccessibleName(f"{titre} : {valeur}")
            v.addWidget(e)
            v.addWidget(etiquette(note, "etiquetteChamp", wrap=True))
            v.addStretch(1)
            h.addWidget(f, 1)
        return w

    # ------------------------------------------------------------ par tag
    def _grille(self, w: QWidget) -> QGridLayout:
        g = QGridLayout(w)
        g.setContentsMargins(4, 8, 4, 8)
        g.setHorizontalSpacing(12)
        g.setColumnMinimumWidth(0, LARG_TAG)
        g.setColumnStretch(1, 1)
        for k, lg in enumerate(LARG_NOMBRES):
            g.setColumnMinimumWidth(2 + k, lg)
        return g

    def _carte_tags(self, manips: list, auj: date) -> QWidget:
        f, v = carte()
        v.addWidget(etiquette("Statut des manips par tag", "titreCarte"))
        v.addWidget(etiquette("Clique un tag pour voir ses manips. Une manip à plusieurs tags compte dans chacun. "
                              "Les annulées ne comptent pas dans le % de réalisées.", secondaire=True, wrap=True))
        v.addWidget(flux_widgets([marque_statut(s) for s in S.ORDRE_BARRE]))
        lignes = S.par_tag(manips, self.ctrl.reglages.ordre_tags, self.filtres.tag)
        if not lignes:
            v.addWidget(etiquette("Aucune manip pour ces filtres.", secondaire=True))
            return f
        corps = QVBoxLayout()
        corps.setSpacing(0)
        v.addLayout(corps)
        tete = QWidget()
        g = self._grille(tete)
        for k, t in enumerate(("TAG", "MANIPS PAR STATUT", "TOTAL", "RÉALISÉES", "DÉLAI")):
            g.addWidget(etiquette(t, "etiquetteChamp"), 0, k, Qt.AlignmentFlag.AlignRight if k > 1 else Qt.AlignmentFlag.AlignLeft)
        corps.addWidget(tete)
        maximum = max(len(x.manips) for x in lignes)
        for x in lignes:
            corps.addWidget(self._ligne_tag(x, maximum, auj))
        return f

    def _ligne_tag(self, x: S.Ligne, maximum: int, auj: date) -> QWidget:
        ouvert = x.tag in self.deplies
        cadre = QFrame()
        cadre.setObjectName("ligneSuivi")
        cadre.setStyleSheet(f"QFrame#ligneSuivi{{border-top:1px solid {theme.P.trait};}}")
        v = QVBoxLayout(cadre)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        w = QWidget()
        g = self._grille(w)
        sans = x.tag == S.SANS_TAG
        b = C.pilule(("▾ " if ouvert else "▸ ") + (x.tag if sans else f"#{x.tag}"), theme.P.texte2 if sans else couleur_tag(self.ctrl.reglages, x.tag),
                     lambda: self._basculer(self.deplies, x.tag), f"{'Masquer' if ouvert else 'Voir'} les manips : {x.tag}")
        g.addWidget(b, 0, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        g.addWidget(BarreStatuts(x.comptes, maximum), 0, 1)
        pc, d = x.pourcentage, x.delai
        for k, t in enumerate((str(len(x.manips)), "—" if pc is None else f"{pc} %", "—" if d is None else f"{d} j")):
            g.addWidget(etiquette(t), 0, 2 + k, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        v.addWidget(w)
        if ouvert:
            v.addWidget(self._liste(S.trier_liste(x.manips, auj), auj, "tag:" + x.tag, LARG_TAG + 16))
        return cadre

    def _liste(self, manips: list, auj: date, cle: str, marge: int = 0) -> QWidget:
        """Manips avec leur statut, depuis combien de temps, et « Ouvrir » ; les premières seulement, puis « Tout afficher »."""
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(marge, 0, 4, 10)
        g.setHorizontalSpacing(12)
        g.setColumnStretch(0, 3)
        g.setColumnStretch(2, 1)
        tout = cle in self.complets
        for i, m in enumerate(manips if tout else manips[:APERCU]):
            nom = etiquette(m.nom + (" (archivée)" if m.etat == ARCHIVEE else ""), wrap=True)
            nom.setMinimumWidth(90)
            g.addWidget(nom, i, 0)
            g.addWidget(marque_statut(S.statut_effectif(m)), i, 1)
            n, sur = S.anciennete(m, auj)
            g.addWidget(etiquette(texte_depuis(n, sur), secondaire=True), i, 2)
            g.addWidget(bouton("Ouvrir", lambda m=m: self.ouvrir.emit(m.id), lien=True, tip=f"Ouvrir {m.nom}"), i, 3)
        if len(manips) > APERCU:
            g.addWidget(bouton("Réduire la liste" if tout else f"Tout afficher ({len(manips)})", lambda: self._basculer(self.complets, cle), lien=True),
                        g.rowCount(), 0, 1, 4, Qt.AlignmentFlag.AlignLeft)
        return w

    def _carte_surveiller(self, manips: list, auj: date) -> QWidget:
        f, v = carte()
        v.addWidget(etiquette("À surveiller", "titreCarte"))
        v.addWidget(etiquette(f"Validées ou en cours, sans changement de statut depuis plus de {S.JOURS_SURVEILLER} jours", secondaire=True, wrap=True))
        if manips:
            v.addWidget(self._liste(manips, auj, "surveiller"))
        else:
            v.addWidget(etiquette("Rien à signaler.", secondaire=True))
        v.addStretch(1)
        return f
