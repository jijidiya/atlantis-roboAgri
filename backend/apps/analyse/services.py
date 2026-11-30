"""Analyse des mesures d'une étape (module 5, RG12).

Une analyse résume les lectures d'une étape pour la zone visitée : statistiques
d'humidité calculées sur les mesures valides, puis rattachement de ces mesures
(`Mesure.analyse`). Les mesures invalides ou manquantes ne sont pas exploitées :
elles restent sans analyse et ne faussent ni la moyenne ni les extrêmes.
"""
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.mesures.models import Mesure

from .models import Analyse


def _moyenne(valeurs):
    """Moyenne arrondie à deux décimales, ou None sans valeur."""
    if not valeurs:
        return None
    return (sum(valeurs) / len(valeurs)).quantize(Decimal("0.01"))


@transaction.atomic
def analyser_etape(etape):
    """Crée l'analyse des mesures d'une étape et y rattache les mesures valides.

    Une étape sans lecture valide produit quand même une analyse
    (`nombre_mesures` à 0, humidités nulles) : la décision qui suit doit pouvoir
    constater l'absence de mesure au lieu de ne rien trouver.

    Args:
        etape: étape de mission dont les mesures sont déjà enregistrées.

    Returns:
        L'Analyse créée, rattachée à la zone de l'étape.
    """
    mesures = list(
        Mesure.objects.filter(etape=etape).order_by("date_heure_mesure", "mesure_id")
    )
    valides = [
        m for m in mesures if m.statut == "valide" and m.valeur_humidite is not None
    ]
    humidites = [m.valeur_humidite for m in valides]

    # La période couvre toutes les lectures reçues, valides ou non : c'est la
    # fenêtre réellement observée sur la zone.
    if mesures:
        debut = min(m.date_heure_mesure for m in mesures)
        fin = max(m.date_heure_mesure for m in mesures)
    else:
        debut = fin = etape.date_debut or timezone.now()

    if valides:
        resultat = (
            f"{len(valides)} lecture(s) valide(s) sur {len(mesures)} : "
            f"humidité moyenne {_moyenne(humidites)} %."
        )
    else:
        resultat = f"Aucune lecture valide sur {len(mesures)} : aucune statistique."

    analyse = Analyse.objects.create(
        periode_debut=debut,
        periode_fin=fin,
        humidite_moyenne=_moyenne(humidites),
        humidite_minimum=min(humidites) if humidites else None,
        humidite_maximum=max(humidites) if humidites else None,
        nombre_mesures=len(valides),
        resultat_analyse=resultat,
        zone=etape.zone,
    )
    if valides:
        Mesure.objects.filter(pk__in=[m.pk for m in valides]).update(analyse=analyse)
    return analyse
