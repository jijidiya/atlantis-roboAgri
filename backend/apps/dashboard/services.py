"""Agrégats du tableau de bord et des rapports (app `dashboard`, lecture seule).

Les chiffres sont calculés en SQL (une requête par agrégat) au lieu d'être
recalculés dans le navigateur à partir des listes paginées (voir README,
section « Suite prévue », point 4). Aucune donnée n'est écrite ici.
"""
from datetime import timedelta
from decimal import Decimal

from django.db.models import Avg, Count, Q
from django.db.models.functions import TruncDate, TruncHour
from django.utils import timezone

from apps.core.exceptions import DonneesInvalides
from apps.irrigation.models import Decision
from apps.mesures.models import Mesure
from apps.missions.models import Mission
from apps.parcelles.models import Zone

JOURS_PAR_DEFAUT = 7
JOURS_MAX = 90
ZONES_MAX_COURBE = 5  # nombre de zones affichées sur la courbe d'humidité
JOURS_SEMAINE = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]  # date.weekday()

# États affichés dans le tableau de comparaison des zones.
ETAT_SEC = "Sol sec"
ETAT_EXCES = "Exces d'eau"
ETAT_STABLE = "Stable"
ETAT_SANS_DONNEE = "Sans donnee"


def _lire_jours(jours):
    """Nombre de jours de la période : 7 par défaut, borné pour éviter un scan géant."""
    if jours is None:
        return JOURS_PAR_DEFAUT
    if not 1 <= jours <= JOURS_MAX:
        raise DonneesInvalides(
            f"Le paramètre « jours » doit être entre 1 et {JOURS_MAX}.",
            {"jours": [f"Entier entre 1 et {JOURS_MAX} attendu."]},
        )
    return jours


def _decimal_texte(valeur):
    """Décimal -> texte, comme les autres champs décimaux de l'API (§8.6)."""
    if valeur is None:
        return None
    return str(Decimal(valeur).quantize(Decimal("0.1")))


def _missions_sur_periode(utilisateur, debut, fin):
    """Missions créées pendant la période, restreintes aux parcelles du user."""
    requete = Mission.objects.filter(date_creation__gte=debut, date_creation__lt=fin)
    if utilisateur.role != "administrateur":
        requete = requete.filter(parcelle__utilisateur=utilisateur)
    return requete


def _mesures_valides(utilisateur, debut, fin):
    """Lectures valides de la période, restreintes aux parcelles du user."""
    requete = Mesure.objects.filter(
        statut="valide",
        valeur_humidite__isnull=False,
        date_heure_mesure__gte=debut,
        date_heure_mesure__lt=fin,
    )
    if utilisateur.role != "administrateur":
        requete = requete.filter(etape__zone__parcelle__utilisateur=utilisateur)
    return requete


def _missions_agregees(requete):
    """Total, missions terminées, taux d'achèvement et activité par jour."""
    lignes = (
        requete.annotate(jour=TruncDate("date_creation"))
        .values("jour")
        .annotate(
            terminees=Count("mission_id", filter=Q(statut="terminee")),
            autres=Count("mission_id", filter=~Q(statut="terminee")),
        )
        .order_by("jour")
    )
    activite = [
        {
            "date": ligne["jour"],
            "libelle": f"{JOURS_SEMAINE[ligne['jour'].weekday()]} {ligne['jour'].day:02d}",
            "terminees": ligne["terminees"],
            "autres": ligne["autres"],
        }
        for ligne in lignes
    ]
    total = sum(ligne["terminees"] + ligne["autres"] for ligne in activite)
    terminees = sum(ligne["terminees"] for ligne in activite)
    return {
        "total": total,
        "terminees": terminees,
        "taux_achevement": round(terminees * 100 / total) if total else 0,
        "activite": activite,
    }


def _humidite(mesures):
    """Renvoie (moyenne globale, moyenne par zone, courbe horaire des 5 zones)."""
    moyenne = mesures.aggregate(valeur=Avg("valeur_humidite"))["valeur"]
    par_zone = {
        ligne["etape__zone_id"]: ligne["moyenne"]
        for ligne in mesures.values("etape__zone_id").annotate(
            moyenne=Avg("valeur_humidite")
        )
    }

    # Courbe : seulement les zones les plus mesurées, pour un graphique lisible.
    zones = [
        ligne["etape__zone_id"]
        for ligne in mesures.values("etape__zone_id")
        .annotate(nombre=Count("mesure_id"))
        .order_by("-nombre", "etape__zone_id")[:ZONES_MAX_COURBE]
    ]

    courbe = []
    if zones:
        lignes = (
            mesures.filter(etape__zone_id__in=zones)
            .annotate(heure=TruncHour("date_heure_mesure"))
            .values("heure", "etape__zone_id")
            .annotate(moyenne=Avg("valeur_humidite"))
            .order_by("heure", "etape__zone_id")
        )
        par_heure = {}
        for ligne in lignes:
            heure = timezone.localtime(ligne["heure"])
            cle = heure.strftime("%Y-%m-%dT%H:%M")
            entree = par_heure.setdefault(
                cle,
                {"heure": heure, "libelle": heure.strftime("%H:%M"), "zones": []},
            )
            entree["zones"].append(
                {
                    "zone_id": ligne["etape__zone_id"],
                    "moyenne": _decimal_texte(ligne["moyenne"]),
                }
            )
        courbe = list(par_heure.values())  # l'ordre d'insertion suit le tri SQL

    return moyenne, par_zone, courbe


def _comptes_par_zone(requete, champ_zone, champ_compte, distinct=False):
    """Nombre d'objets par zone : {zone_id: nombre}."""
    lignes = (
        requete.filter(**{f"{champ_zone}__isnull": False})
        .values(champ_zone)
        .annotate(nombre=Count(champ_compte, distinct=distinct))
    )
    return {ligne[champ_zone]: ligne["nombre"] for ligne in lignes}


def _comparaison_zones(utilisateur, par_zone, recos_par_zone, missions_par_zone):
    """Tableau par zone : humidité moyenne, recommandations, missions, état."""
    requete = Zone.objects.all()
    if utilisateur.role != "administrateur":
        requete = requete.filter(parcelle__utilisateur=utilisateur)

    zones = []
    for zone in requete.order_by("parcelle_id", "nom"):
        moyenne = par_zone.get(zone.zone_id)
        if moyenne is None:
            etat = ETAT_SANS_DONNEE
        elif moyenne < zone.humidite_minimum:
            etat = ETAT_SEC
        elif moyenne > zone.humidite_maximum:
            etat = ETAT_EXCES
        else:
            etat = ETAT_STABLE

        zones.append(
            {
                "zone_id": zone.zone_id,
                "nom": zone.nom,
                "humidite_moyenne": _decimal_texte(moyenne),
                "recommandations": recos_par_zone.get(zone.zone_id, 0),
                "missions": missions_par_zone.get(zone.zone_id, 0),
                "etat": etat,
            }
        )
    return zones


def synthese(utilisateur, jours=None, maintenant=None):
    """Agrégats des rapports pour la période demandée (7 derniers jours par défaut)."""
    jours = _lire_jours(jours)
    maintenant = maintenant or timezone.now()
    debut = maintenant - timedelta(days=jours)

    missions = _missions_sur_periode(utilisateur, debut, maintenant)
    moyenne, par_zone, courbe = _humidite(
        _mesures_valides(utilisateur, debut, maintenant)
    )

    # « Recommandation d'arrosage » = décision qui conclut qu'il faut arroser,
    # qu'elle soit encore en attente (`recommandee`) ou déjà appliquée.
    decisions = Decision.objects.filter(
        action="arroser", date_decision__gte=debut, date_decision__lt=maintenant
    )
    if utilisateur.role != "administrateur":
        decisions = decisions.filter(analyse__zone__parcelle__utilisateur=utilisateur)
    recos_par_zone = _comptes_par_zone(decisions, "analyse__zone_id", "decision_id")

    missions_par_zone = _comptes_par_zone(
        missions, "etapes__zone_id", "mission_id", distinct=True
    )

    return {
        "periode": {"jours": jours, "du": debut, "au": maintenant},
        "missions": _missions_agregees(missions),
        "humidite": {"moyenne": _decimal_texte(moyenne), "courbe": courbe},
        "recommandations": {"total": sum(recos_par_zone.values())},
        "zones": _comparaison_zones(
            utilisateur, par_zone, recos_par_zone, missions_par_zone
        ),
    }
