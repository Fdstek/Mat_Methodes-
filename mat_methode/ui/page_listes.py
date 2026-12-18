"""Liste « Protocole » : manips à réaliser (dans l'ordre de réalisation) et manips réalisées."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLineEdit, QMenu, QVBoxLayout, QWidget

from mat_methode.domain import regles as R
from mat_methode.domain.models import REALISEE, STATUTS_PROTOCOLE
from mat_methode.domain.regles import tous_les_tags
from mat_methode.domain.texte import norm
from mat_methode.ui import colonnes as C
from mat_methode.ui import theme
from mat_methode.ui.controleur import Controleur
from mat_methode.ui.glisser import Poignee, rendre_cible
from mat_methode.ui.widgets import bouton, etiquette, icone, liste_statut, numero, vider


def _cadre_liste() -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("carte")
    v = QVBoxLayout(f)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(0)
    return f, v


def _ligne_cadre(derniere: bool) -> tuple[QFrame, QGridLayout]:
    w = QFrame()
    w.setObjectName("ligneManip")
    w.setStyleSheet("" if derniere else f"QFrame#ligneManip{{border-bottom:1px solid {theme.P.trait};}}")
    g = QGridLayout(w)
    g.setContentsMargins(14, 10, 14, 10)
    g.setHorizontalSpacing(16)
    return w, g


def _rangee(cellules: list[QWidget], largeurs: list[int | None], derniere: bool, entete: bool = False) -> QFrame:
    """Une ligne du tableau : largeurs fixes (None = colonne qui prend la place restante), alignées sur l'en-tête."""
    w, g = _ligne_cadre(derniere)
    if entete:
        g.setContentsMargins(14, 8, 14, 8)
        w.setStyleSheet(f"QFrame#ligneManip{{border-bottom:1px solid {theme.P.trait};}}")
    for k, (c, lg) in enumerate(zip(cellules, largeurs)):
        if lg is None:
            g.setColumnStretch(k, 1)
        else:
            g.setColumnMinimumWidth(k, lg)
            c.setFixedWidth(lg)
        g.addWidget(c, 0, k, Qt.AlignmentFlag.AlignVCenter)
    return w


def _titre(t: str) -> QWidget:
    return etiquette(t, "etiquetteChamp")


class PageProtocoles(QWidget):
    """Liste des protocoles : « À réaliser » (Validée, En cours) dans l'ordre de réalisation, et « Réalisés » (statut Réalisée)."""
    ouvrir = Signal(str)

    def _actualiser(self):
        """Reconstruit la page sans la faire remonter (position gardée par la fenêtre)."""
        f = getattr(self, "sur_place", None)
        f() if f else self.rafraichir()

    def __init__(self, ctrl: Controleur):
        super().__init__()
        self.ctrl = ctrl
        self.realises = False
        self.tri = None  # tri par donneur d'ordre ou type (clic sur l'en-tête)
        self.filtres = C.Filtres()
        self.recherche = QLineEdit()  # à droite des onglets, comme dans Mat & Méthode ; sert aux deux onglets
        self.recherche.setPlaceholderText("Rechercher un protocole, un tag, un objectif…")
        self.recherche.setAccessibleName("Rechercher un protocole")
        self.recherche.setClearButtonEnabled(True)
        self.recherche.setMinimumWidth(180)
        self.recherche.textChanged.connect(lambda *_: self._actualiser())
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(14)

    def _onglet(self, realises: bool):
        self.realises = realises
        self.rafraichir()

    def rafraichir(self):
        ctrl, r = self.ctrl, self.ctrl.reglages
        avait_le_focus = self.recherche.hasFocus()
        self.recherche.setParent(None)  # la zone de saisie survit à la reconstruction de la page
        vider(self.lay)
        a_faire = R.protocoles(ctrl.manips, r.ordre_protocoles)
        realises = R.protocoles(ctrl.manips, r.ordre_protocoles, (REALISEE,))
        piv = QHBoxLayout()
        for texte, val in ((f"À réaliser ({len(a_faire)})", False), (f"Réalisés ({len(realises)})", True)):
            b = bouton(texte, lambda v=val: self._onglet(v))
            b.setProperty("pivot", True)
            b.setProperty("actif", self.realises == val)
            piv.addWidget(b)
        piv.addStretch(1)
        if not self.realises:
            piv.addWidget(self._bouton_trier())
        piv.addWidget(self.recherche)
        w = QWidget()
        w.setLayout(piv)
        self.lay.addWidget(w)
        if avait_le_focus:
            self.recherche.setFocus()
        self.lay.addWidget(etiquette(
            "Les manips réalisées (n° d’expérience renseigné). Elles se retrouvent aussi dans l’onglet Réalisés de Mat & Méthode, "
            "où elles peuvent être archivées." if self.realises else
            "Les manips validées dans « Mat & Méthode », dans l’ordre de réalisation (glisser la poignée ⠿, ↑ ↓ ou « Trier » pour le changer). "
            "Passe le statut à « En cours » au démarrage, puis à « Réalisée » (le n° d’expérience doit être renseigné).", secondaire=True, wrap=True))
        base = realises if self.realises else a_faire
        self.lay.addWidget(self.filtres.barre(base, r, self._actualiser, tous_les_tags(base, r.ordre_tags)))
        liste = C.trier_manips(self.filtres_et_recherche(base), self.tri)
        if self.tri and not self.realises and liste:
            self.lay.addWidget(etiquette("Tableau trié : ⠿ et ↑ ↓ (ordre de réalisation) sont désactivés. Clique de nouveau l’en-tête "
                                         "pour revenir à l’ordre de réalisation.", secondaire=True, wrap=True))
        f, v = _cadre_liste()
        if not liste:
            vide = etiquette("Aucun protocole ne correspond aux filtres." if base else "Aucun protocole réalisé." if self.realises else
                             "Aucun protocole à réaliser : valide une manip dans « Mat & Méthode ».", secondaire=True)
            vide.setContentsMargins(16, 24, 16, 24)
            v.addWidget(vide)
        else:
            v.addWidget(self._entete())
        for i, m in enumerate(liste):
            v.addWidget(self._ligne(m, i, len(liste)))
        self.lay.addWidget(f)
        self.lay.addStretch(1)

    def filtres_et_recherche(self, base: list) -> list:
        q = norm(self.recherche.text())
        liste = self.filtres.appliquer(base)
        if not q:
            return liste
        return [m for m in liste if q in norm(" ".join([m.nom, m.contexte.donneur, m.contexte.attribue, m.contexte.experience, m.contexte.ref,
                                                         m.contexte.type, m.contexte.objectif, m.contexte.idee, " ".join(m.tags)]))]

    def focus_recherche(self):
        self.recherche.setFocus()
        self.recherche.selectAll()

    def _bouton_trier(self) -> QWidget:
        b = bouton("Trier ▾", None, tip="Ordonne toute la liste « À réaliser » d’un coup ; tu ajustes ensuite à la main (⠿, ↑ ↓)")
        menu = QMenu(b)
        for cle, texte in R.CRITERES_TRI_PROTOCOLES.items():
            menu.addAction(texte, lambda c=cle: self._trier_tout(c))
        b.clicked.connect(lambda: menu.exec(b.mapToGlobal(b.rect().bottomLeft())))
        return b

    def _trier_tout(self, critere: str):
        self.tri = None
        self.ctrl.trier_protocoles(critere)
        self.ctrl.toast.emit(f"Liste ordonnée par « {R.CRITERES_TRI_PROTOCOLES[critere]} » : ajuste-la à la main si besoin")
        self._actualiser()

    def _image_glisse(self, nom: str) -> QWidget:
        """Ce qui suit la souris pendant le glisser : juste le nom du protocole, dans une petite carte."""
        p = theme.P
        e = etiquette(nom)
        e.setStyleSheet(f"background:{p.accent};color:white;border-radius:6px;padding:6px 14px;font-weight:600;")
        e.adjustSize()
        return e

    def _deposer(self, genre: str, ident: str, avant: bool, cible: str):
        self.ctrl.deplacer_protocole_vers(ident, cible, avant)
        self._actualiser()

    def _largeurs(self) -> list[int | None]:
        debut = [] if self.realises else [26, 30]
        fin = [125] + ([] if self.realises else [34, 34]) + [75]
        return debut + [None] + [lg for _, lg in C.COMMUNES] + fin

    def _entete(self) -> QWidget:
        cel = ([] if self.realises else [QWidget(), _titre("N°")]) + [_titre("PROTOCOLE")] + C.entetes_communes(self.tri, self._trier) + [_titre("STATUT")]
        cel += ([] if self.realises else [QWidget(), QWidget()]) + [QWidget()]
        return _rangee(cel, self._largeurs(), False, entete=True)

    def _ligne(self, m, i: int, n: int) -> QWidget:
        cel = []
        if not self.realises:
            if self.tri:
                poignee = QWidget()
            else:
                poignee = Poignee("protocole", m.id, m.nom, apercu=self._image_glisse(m.nom))
            cel += [poignee, C.boite(numero(i + 1), 30)]
        cel.append(C.resume_manip(self.ctrl, m))  # même visuel que la liste Mat & Méthode
        cel += C.cellules_communes(m, self.ctrl.reglages, trier=self._trier)
        st = liste_statut(m, STATUTS_PROTOCOLE)
        st.setMinimumWidth(0)
        st.setMinimumContentsLength(6)
        st.choisi.connect(lambda val, m=m: self._statut(m, val))
        if m.statuts:
            from mat_methode.domain.reglages_ops import texte_statut
            st.setToolTip(texte_statut(self.ctrl.reglages, m.statuts[-1]))
        cel.append(st)
        if not self.realises:
            haut = icone("↑", f"Réaliser avant : {m.nom}", lambda m=m: self.ctrl.deplacer_protocole(m, -1))
            haut.setEnabled(i > 0 and not self.tri)
            bas = icone("↓", f"Réaliser après : {m.nom}", lambda m=m: self.ctrl.deplacer_protocole(m, 1))
            bas.setEnabled(i < n - 1 and not self.tri)
            cel += [haut, bas]
        cel.append(bouton("Ouvrir", lambda m=m: self.ouvrir.emit(m.id), accent=True, tip=f"Voir et modifier le protocole de {m.nom}"))
        rangee = _rangee(cel, self._largeurs(), i == n - 1)
        if not self.realises and not self.tri:
            rendre_cible(rangee, {"protocole": "avant"}, lambda g, ident, avant, c=m.id: self._deposer(g, ident, avant, c))
        return rangee

    def _trier(self, cle: str):
        self.tri = C.basculer_tri(self.tri, cle)
        self._actualiser()

    def _statut(self, m, statut: str):
        msg = self.ctrl.changer_statut(m, statut)
        if msg:
            self.ctrl.toast.emit(msg)
        elif statut == REALISEE:
            self.ctrl.toast.emit("Réalisée : elle est maintenant dans l’onglet Réalisés")
        self._actualiser()
