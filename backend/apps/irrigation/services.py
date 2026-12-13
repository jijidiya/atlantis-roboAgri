"""Logique métier de l'irrigation : décision après une mesure, intervention manuelle."""
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.utils import timezone

from apps.core.exceptions import ArrosageInterdit, RessourceIntrouvable
from apps.incidents import services as incidents_services
from apps.mesures.models import Mesure
from apps.parcelles.models import Zone

from . import decision as regle_decision
from . import securite
from .models import Decision, Irrigation

# état de la règle pure -> type_decision du MPD
TYPE_PAR_ETAT = {
    "suffisante": "humidite_suffisante",
    "insuffisante": "humidite_insuffisante",
    "invalide": "mesure_invalide",
}


def _age_max_mesure():
    return getattr(settings, "AGE_MAX_MESURE_SECONDES", 1800)


def _duree_max_irrigation():
    return getattr(settings, "DUREE_MAX_IRRIGATION_SECONDES", 300)


def _debit_ml_par_s():
    return getattr(settings, "DEBIT_POMPE_ML_PAR_S", 16.7)


def _duree_auto():
    """Durée d'une irrigation automatique, plafonnée par RG18."""
    return max(
        1,
        min(
            getattr(settings, "DUREE_ARROSAGE_AUTO_SECONDES", 20),
            _duree_max_irrigation(),
        ),
    )


def _volume_ml(duree_secondes):
    """Volume d'eau d'une irrigation : durée × débit de la pompe, en ml."""
    return (Decimal(duree_secondes) * Decimal(str(_debit_ml_par_s()))).quantize(
        Decimal("0.01")
    )


def _creer_irrigation_automatique(zone, decision, maintenant):
    """Arrose la zone sans utilisateur, sur la base de la décision (RG15)."""
    duree = _duree_auto()
    debut = max(maintenant, decision.date_decision)
    return Irrigation.objects.create(
        zone=zone,
        decision=decision,
        utilisateur=None,
        automatique=True,
        duree_secondes=duree,
        volume_ml=_volume_ml(duree),
        date_debut=debut,
        date_fin=debut + timedelta(seconds=duree),
        statut="terminee",
    )


def evaluer_zone(analyse, mesures, maintenant=None):
    """Crée la décision d'arrosage d'une analyse (RG13), avec incident si besoin.

    Les seuils appliqués sont copiés depuis la zone au moment de la décision :
    si la zone est modifiée ensuite, la décision garde les seuils qui ont servi.
    Une mesure invalide, ou une étape sans lecture valide, interdit la
    recommandation et crée un incident (RG17).
    Renvoie (decision, incident ou None).
    """
    maintenant = maintenant or timezone.now()
    zone = analyse.zone
    valides = [m for m in mesures if m.statut == "valide"]
    dates = [m.date_heure_mesure for m in mesures]

    # Une seule mesure douteuse suffit à invalider l'ensemble (RG17).
    tout_valide = bool(mesures) and len(valides) == len(mesures)
    age = (maintenant - max(dates)).total_seconds() if dates else None
    verdict = regle_decision.decider(
        analyse.humidite_moyenne, tout_valide, zone.humidite_minimum, age, _age_max_mesure()
    )

    # RG15 : si l'irrigation automatique de la zone est active, la décision
    # déclenche l'arrosage sans intervention de l'utilisateur.
    automatique = verdict.arrosage_recommande and zone.irrigation_auto_active
    decision = Decision.objects.create(
        type_decision=TYPE_PAR_ETAT[verdict.etat],
        action="arroser" if verdict.arrosage_recommande else "ne_pas_arroser",
        justification=verdict.motif,
        seuil_min_applique=zone.humidite_minimum,
        seuil_max_applique=zone.humidite_maximum,
        statut=(
            "autorisee"
            if automatique
            else ("recommandee" if verdict.arrosage_recommande else "refusee")
        ),
        analyse=analyse,
    )
    if automatique:
        _creer_irrigation_automatique(zone, decision, maintenant)

    incident = None
    if verdict.incident:
        concernees = [m for m in mesures if m.statut != "valide"] or list(mesures)
        mission = mesures[0].etape.mission if mesures else None
        incident = incidents_services.signaler_incident(
            "mesure_invalide", mission=mission, mesures=concernees,
            date_incident=maintenant,
        )
    return decision, incident


def creer_irrigation_manuelle(
    zone, utilisateur, duree_secondes, volume_ml=None, date_debut=None, maintenant=None
):
    """Enregistre une intervention saisie par l'utilisateur (RG16 : pas de décision).

    Refuse (ARROSAGE_INTERDIT) si la durée dépasse le maximum (RG18) ou si la
    dernière mesure de la zone n'est pas valide (RG17).
    """
    maintenant = maintenant or timezone.now()
    derniere = (
        Mesure.objects.filter(etape__zone=zone).order_by("-date_heure_mesure").first()
    )
    verification = securite.verifier_intervention(
        duree_secondes,
        _duree_max_irrigation(),
        None if derniere is None else derniere.statut == "valide",
    )
    if not verification.autorisee:
        details = {"raison": verification.code}
        if derniere is not None:
            details["statut_mesure"] = derniere.statut
        raise ArrosageInterdit(verification.motif, details)

    debut = date_debut or maintenant
    if volume_ml is None:
        volume_ml = _volume_ml(duree_secondes)
    return Irrigation.objects.create(
        zone=zone,
        utilisateur=utilisateur,
        automatique=False,
        decision=None,
        duree_secondes=duree_secondes,
        volume_ml=volume_ml,
        date_debut=debut,
        date_fin=debut + timedelta(seconds=duree_secondes),
        statut="terminee",
    )


def activer_automatique_zone(zone, maintenant=None):
    """Arrose la zone si sa dernière décision recommande encore l'arrosage.

    Appelée quand l'utilisateur active l'irrigation automatique d'une zone
    (RG15). Crée l'irrigation automatique et passe la décision à `autorisee`.
    Renvoie l'irrigation créée, ou None si rien n'est à faire.
    """
    maintenant = maintenant or timezone.now()
    decision = (
        Decision.objects.filter(analyse__zone=zone)
        .order_by("-date_decision", "-decision_id")
        .first()
    )
    if decision is None or decision.action != "arroser" or decision.statut != "recommandee":
        return None
    deja_arrose = Irrigation.objects.filter(
        zone=zone, date_debut__gte=decision.date_decision
    ).exists()
    if deja_arrose:
        return None

    irrigation = _creer_irrigation_automatique(zone, decision, maintenant)
    Decision.objects.filter(pk=decision.pk).update(statut="autorisee")
    decision.statut = "autorisee"
    return irrigation


def lister_irrigations(zone=None, automatique=None, statut=None, du=None, au=None):
    requete = Irrigation.objects.all()
    if zone is not None:
        requete = requete.filter(zone_id=zone)
    if automatique is not None:
        requete = requete.filter(automatique=automatique)
    if statut:
        requete = requete.filter(statut=statut)
    if du is not None:
        requete = requete.filter(date_debut__gte=du)
    if au is not None:
        requete = requete.filter(date_debut__lt=au)
    return requete


def lister_decisions(zone=None, statut=None, du=None, au=None):
    requete = Decision.objects.select_related("analyse")
    if zone is not None:
        requete = requete.filter(analyse__zone_id=zone)
    if statut:
        requete = requete.filter(statut=statut)
    if du is not None:
        requete = requete.filter(date_decision__gte=du)
    if au is not None:
        requete = requete.filter(date_decision__lt=au)
    return requete


def derniere_decision(zone_id):
    """Dernière décision d'une zone (404 si la zone ou la décision n'existe pas)."""
    if not Zone.objects.filter(pk=zone_id).exists():
        raise RessourceIntrouvable(f"La zone {zone_id} n'existe pas.", {"zone": zone_id})
    decision = (
        Decision.objects.select_related("analyse")
        .filter(analyse__zone_id=zone_id)
        .order_by("-date_decision", "-decision_id")
        .first()
    )
    if decision is None:
        raise RessourceIntrouvable("Aucune décision pour cette zone.", {"zone": zone_id})
    return decision


def seuils_par_zone():
    """Seuils d'humidité configurés pour chaque zone."""
    return Zone.objects.order_by("parcelle_id", "nom")