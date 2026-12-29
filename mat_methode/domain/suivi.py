"""Suivi : nombre de manips par statut et par tag, délais, manips réalisées par mois, manips à surveiller.

Tout vient de ce qui est déjà enregistré (tags, statut, historique des statuts) : rien de plus à saisir.
- Une manip archivée compte avec le statut qu'elle avait avant l'archivage ; sans historique, ce statut est inconnu et elle n'est pas comptée.
- Une manip à plusieurs tags compte dans chacun d'eux.
- La période ne concerne que les manips finies (Réalisée, Annulée) ; les autres sont toujours montrées, puisqu'elles sont encore à faire."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from statistics import median

from mat_methode.domain.models import ANNULEE, ARCHIVEE, BROUILLON, ENCOURS, REALISEE, STATUTS, VALIDEE, Manip
from mat_methode.domain.regles import tous_les_tags
from mat_methode.domain.texte import norm

ORDRE_BARRE = (REALISEE, ENCOURS, VALIDEE, BROUILLON, ANNULEE)  # ordre des morceaux de la barre
ORDRE_LISTE = (ENCOURS, VALIDEE, BROUILLON, REALISEE, ANNULEE)  # ce qui reste à faire d'abord
JOURS_SURVEILLER = 14
PERIODES = ((3, "3 derniers mois"), (6, "6 derniers mois"), (12, "12 derniers mois"), (0, "Depuis le début"))  # 0 = sans limite
SANS_TAG = "Sans tag"
MOIS = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")


def jour(iso: str) -> date | None:
    """Jour (heure du poste) d'une date-heure enregistrée en UTC."""
    try:
        d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None
    return d.astimezone().date()


def statut_effectif(m: Manip) -> str | None:
    """Statut de la manip ; pour une archivée, celui d'avant l'archivage (None s'il n'est pas connu)."""
    if m.etat != ARCHIVEE:
        return m.etat
    return next((c.de for c in reversed(m.statuts) if c.vers == ARCHIVEE and c.de in STATUTS), None)


def _changements(m: Manip) -> list:
    return [c for c in m.statuts if ARCHIVEE not in (c.de, c.vers)]  # archiver puis restaurer ne change pas la date du statut


def date_statut(m: Manip) -> tuple[date | None, bool]:
    """(jour où la manip a pris son statut, date sûre ?). Sans historique : dernière modification, donc « au moins » depuis ce jour."""
    s = statut_effectif(m)
    c = next(iter(reversed(_changements(m))), None)
    if c is not None and c.vers == s and jour(c.t):
        return jour(c.t), True
    return jour(m.maj), False


def anciennete(m: Manip, auj: date) -> tuple[int, bool]:
    """(nombre de jours dans le statut actuel, nombre exact ?)."""
    d, sur = date_statut(m)
    return (max(0, (auj - d).days) if d else 0), sur


def delai(m: Manip) -> int | None:
    """Jours entre la première validation et la réalisation ; None si l'une des deux dates n'est pas connue."""
    if statut_effectif(m) != REALISEE:
        return None
    fin, sur = date_statut(m)
    debut = next((jour(c.t) for c in _changements(m) if c.vers == VALIDEE), None)
    return (fin - debut).days if sur and fin and debut and fin >= debut else None


def debut_periode(mois: int, auj: date) -> date | None:
    """1er jour de la période : le mois en cours compte pour un mois entier."""
    if not mois:
        return None
    k = auj.year * 12 + auj.month - mois
    return date(k // 12, k % 12 + 1, 1)


@dataclass
class Ligne:
    """Une ligne du tableau par tag (ou l'ensemble des manips)."""
    tag: str
    manips: list[Manip] = field(default_factory=list)

    @property
    def comptes(self) -> dict[str, int]:
        return {s: sum(statut_effectif(m) == s for m in self.manips) for s in ORDRE_BARRE}

    @property
    def pourcentage(self) -> int | None:
        """Part de manips réalisées, sans compter les annulées."""
        c = self.comptes
        base = len(self.manips) - c[ANNULEE]
        return round(100 * c[REALISEE] / base) if base else None

    @property
    def delai(self) -> int | None:
        """Délai habituel (médiane) de Validée à Réalisée, en jours."""
        v = [d for d in (delai(m) for m in self.manips) if d is not None]
        return round(median(v)) if v else None


def retenues(manips: list[Manip], mois: int, auj: date) -> list[Manip]:
    debut = debut_periode(mois, auj)
    out = []
    for m in manips:
        s = statut_effectif(m)
        if s is None:
            continue
        if debut and s in (REALISEE, ANNULEE):
            d = date_statut(m)[0]
            if d is None or d < debut:
                continue
        out.append(m)
    return out


def par_tag(manips: list[Manip], ordre: list[str], choisis: set[str] | None = None) -> list[Ligne]:
    """Une ligne par tag utilisé (le plus de manips d'abord), puis « Sans tag ». `choisis` : seulement ces tags."""
    voulus = {norm(t) for t in choisis or ()}
    lignes = [Ligne(t, [m for m in manips if norm(t) in {norm(x) for x in m.tags}])
              for t in tous_les_tags(manips, ordre) if not voulus or norm(t) in voulus]
    lignes = sorted((x for x in lignes if x.manips), key=lambda x: -len(x.manips))
    sans = [m for m in manips if not any(t.strip() for t in m.tags)]
    return lignes + ([Ligne(SANS_TAG, sans)] if sans and not voulus else [])


def trier_liste(manips: list[Manip], auj: date) -> list[Manip]:
    """Manips d'un tag : ce qui reste à faire d'abord ; le plus ancien en tête pour celles-ci, le plus récent en tête pour les finies."""
    def cle(m):
        s, n = statut_effectif(m), anciennete(m, auj)[0]
        return ORDRE_LISTE.index(s), n if s in (REALISEE, ANNULEE) else -n
    return sorted(manips, key=cle)


def a_surveiller(manips: list[Manip], auj: date, jours: int = JOURS_SURVEILLER) -> list[Manip]:
    """Validées ou En cours (non archivées) dont le statut n'a pas changé depuis plus de `jours` jours, la plus ancienne d'abord."""
    ms = [m for m in manips if m.etat in (VALIDEE, ENCOURS) and anciennete(m, auj)[0] > jours]
    return sorted(ms, key=lambda m: -anciennete(m, auj)[0])


def realisees_par_mois(manips: list[Manip], mois: int, auj: date) -> list[tuple[str, int]]:
    """[(« déc. 2026 », nombre)] pour chaque mois de la période (12 au plus)."""
    n = mois or 12
    fin = auj.year * 12 + auj.month - 1
    compte: dict[int, int] = {}
    for m in manips:
        if statut_effectif(m) == REALISEE and (d := date_statut(m)[0]):
            compte[d.year * 12 + d.month - 1] = compte.get(d.year * 12 + d.month - 1, 0) + 1
    return [(f"{MOIS[k % 12]} {k // 12}", compte.get(k, 0)) for k in range(fin - n + 1, fin + 1)]
