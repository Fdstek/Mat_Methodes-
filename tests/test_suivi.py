"""Page Suivi : calculs (domain/suivi.py) et affichage."""
from datetime import date

from mat_methode.domain import suivi as S
from mat_methode.domain.models import ANNULEE, ARCHIVEE, BROUILLON, ENCOURS, REALISEE, VALIDEE, ChangementStatut, Manip

AUJ = date(2026, 12, 29)


def manip(nom, etat, tags=(), hist=(), maj="2026-12-28T12:00:00Z"):
    m = Manip(nom=nom, etat=etat, tags=list(tags), maj=maj)
    m.statuts = [ChangementStatut(t=f"{j}T12:00:00Z", par="X", de=a, vers=b) for j, a, b in hist]
    return m


def realisee(nom, valide, fini, tags=(), etat=REALISEE, suite=()):
    return manip(nom, etat, tags, [(valide, BROUILLON, VALIDEE), (fini, VALIDEE, REALISEE), *suite])


def test_archivee_garde_son_statut_et_sa_date():
    m = realisee("a", "2026-11-01", "2026-11-11", etat=ARCHIVEE, suite=[("2026-12-20", REALISEE, ARCHIVEE)])
    assert S.statut_effectif(m) == REALISEE and S.date_statut(m) == (date(2026, 11, 11), True) and S.delai(m) == 10
    restauree = realisee("b", "2026-11-01", "2026-11-11", suite=[("2026-12-20", REALISEE, ARCHIVEE), ("2026-12-21", ARCHIVEE, REALISEE)])
    assert S.date_statut(restauree)[0] == date(2026, 11, 11)
    assert S.statut_effectif(manip("c", ARCHIVEE)) is None and S.retenues([manip("c", ARCHIVEE)], 0, AUJ) == []


def test_periode_seulement_pour_les_manips_finies():
    assert S.debut_periode(6, AUJ) == date(2026, 7, 1) and S.debut_periode(12, date(2026, 12, 1)) == date(2026, 1, 1)
    assert S.debut_periode(3, date(2027, 1, 15)) == date(2026, 11, 1) and S.debut_periode(0, AUJ) is None
    vieille = realisee("vieille", "2026-05-01", "2026-06-15")
    recente = realisee("recente", "2026-06-20", "2026-07-02")
    ouverte = manip("ouverte", VALIDEE, hist=[("2026-01-05", BROUILLON, VALIDEE)])
    assert [m.nom for m in S.retenues([vieille, recente, ouverte], 6, AUJ)] == ["recente", "ouverte"]
    assert len(S.retenues([vieille, recente, ouverte], 0, AUJ)) == 3


def test_par_tag_pourcentage_delai_et_sans_tag():
    ms = [realisee("a", "2026-11-01", "2026-11-11", ["Graisse"]), realisee("b", "2026-11-01", "2026-11-21", ["graisse", "huile"]),
          manip("c", ANNULEE, ["graisse"]), manip("d", ENCOURS, ["graisse"]), manip("e", BROUILLON)]
    lignes = S.par_tag(ms, [])
    assert [(x.tag.lower(), len(x.manips)) for x in lignes] == [("graisse", 4), ("huile", 1), (S.SANS_TAG.lower(), 1)]
    g = lignes[0]
    assert g.comptes == {REALISEE: 2, ENCOURS: 1, VALIDEE: 0, BROUILLON: 0, ANNULEE: 1}
    assert g.pourcentage == 67 and g.delai == 15  # 2 sur 3 : l'annulée ne compte pas
    assert lignes[2].pourcentage == 0 and lignes[2].delai is None
    assert [x.tag for x in S.par_tag(ms, [], {"huile"})] == ["huile"]
    assert S.Ligne("x", [ms[2]]).pourcentage is None
    assert [m.nom for m in S.trier_liste(g.manips, AUJ)] == ["d", "b", "a", "c"]


def test_a_surveiller_plus_de_14_jours():
    ms = [manip("14 j", VALIDEE, hist=[("2026-12-15", BROUILLON, VALIDEE)]), manip("15 j", ENCOURS, hist=[("2026-12-14", VALIDEE, ENCOURS)]),
          manip("brouillon", BROUILLON, maj="2026-01-01T12:00:00Z"), manip("sans historique", VALIDEE, maj="2026-11-29T12:00:00Z")]
    assert [m.nom for m in S.a_surveiller(ms, AUJ)] == ["sans historique", "15 j"]
    assert S.anciennete(ms[3], AUJ) == (30, False) and S.anciennete(ms[1], AUJ) == (15, True)


def test_realisees_par_mois():
    ms = [realisee("a", "2026-11-01", "2026-11-11"), realisee("b", "2026-11-01", "2026-12-02"), realisee("c", "2026-11-01", "2026-12-03")]
    assert S.realisees_par_mois(ms, 3, AUJ) == [("oct. 2026", 0), ("nov. 2026", 1), ("déc. 2026", 2)]
    assert len(S.realisees_par_mois(ms, 0, AUJ)) == 12


def test_page_suivi(qtbot, tmp_path, qapp):
    from PySide6.QtWidgets import QPushButton

    from mat_methode.storage.stockage import Stockage
    from mat_methode.ui.controleur import Controleur
    from mat_methode.ui.fenetre import Fenetre
    from mat_methode.ui.page_suivi import BarreStatuts, Histogramme
    f = Fenetre(Controleur(Stockage(tmp_path, "pierre", "PC1")))
    qtbot.addWidget(f)
    f.show()
    ids = {}
    for nom, etat in (("Alpha", VALIDEE), ("Bravo", BROUILLON)):
        m = f.ctrl.nouvelle(nom)
        m.tags = ["essai suivi"]
        if etat != BROUILLON:
            f.ctrl.changer_statut(m, etat)
        ids[nom] = m.id
    f.nav["suivi"].click()
    p = f.p_suivi
    assert f.page == "suivi" and f.titre.text() == "Suivi" and p.findChildren(Histogramme)

    def boutons(texte):
        return [b for b in p.findChildren(QPushButton) if b.text() == texte]
    assert any(b.accessibleName() == "Validée : 1, Brouillon : 1" for b in p.findChildren(BarreStatuts))
    avant = len(boutons("Ouvrir"))
    boutons("▸ #essai suivi")[0].click()
    assert boutons("▾ #essai suivi") and len(boutons("Ouvrir")) == avant + 2
    p._periode(0)
    assert p.mois == 0 and boutons("▾ #essai suivi")  # le tag reste déplié
    p.ouvrir.emit(ids["Alpha"])
    assert f.page == "protocole" and f.ctrl.courante_id == ids["Alpha"]
    p.ouvrir.emit(ids["Bravo"])
    assert f.page == "flux" and f.ctrl.courante_id == ids["Bravo"]
