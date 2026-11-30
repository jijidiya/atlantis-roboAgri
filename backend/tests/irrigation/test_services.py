"""Tests de la décision enregistrée (apps/irrigation/services.py, RG13)."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.analyse.services import analyser_etape
from apps.communication.models import Message
from apps.irrigation.services import evaluer_zone
from apps.mesures.models import Mesure
from apps.missions.models import Etape, Mission

DEBUT = timezone.now() - timedelta(minutes=10)


@pytest.fixture
def mission(utilisateur, parcelle):
    return Mission.objects.create(utilisateur=utilisateur, parcelle=parcelle)


@pytest.fixture
def etape(mission, zone_a):
    return Etape.objects.create(numero_ordre=1, mission=mission, zone=zone_a)


@pytest.fixture
def mesures(etape):
    """9 lectures valides à 20 %, sous le seuil minimum de la zone (30 %)."""
    message = Message.objects.create(
        message_id="b1b2c3d4e5f60718",
        type_message="mesure",
        contenu={},
        mission=etape.mission,
    )
    return [
        Mesure.objects.create(
            numero_point=position // 3 + 1,
            numero_lecture=position % 3 + 1,
            valeur_brute=2000 + position,
            valeur_humidite=20,
            date_heure_mesure=DEBUT + timedelta(seconds=position),
            statut="valide",
            etape=etape,
            message=message,
        )
        for position in range(9)
    ]


def test_decision_copie_les_seuils_de_la_zone(etape, mesures):
    analyse = analyser_etape(etape)

    decision, incident = evaluer_zone(analyse, mesures)

    assert incident is None
    assert decision.seuil_min_applique == etape.zone.humidite_minimum
    assert decision.seuil_max_applique == etape.zone.humidite_maximum
    assert decision.type_decision == "humidite_insuffisante"
    assert decision.action == "arroser"
    assert decision.statut == "recommandee"

    # RG13 : modifier la zone ensuite ne change pas les seuils de la décision.
    etape.zone.humidite_minimum = 10
    etape.zone.save(update_fields=["humidite_minimum"])
    decision.refresh_from_db()
    assert decision.seuil_min_applique == Decimal("30.00")


def test_une_lecture_invalide_refuse_l_arrosage(etape, mesures):
    invalide = mesures[0]
    invalide.statut = "invalide"
    invalide.valeur_humidite = None
    invalide.save(update_fields=["statut", "valeur_humidite"])

    analyse = analyser_etape(etape)
    decision, incident = evaluer_zone(analyse, mesures)

    assert decision.type_decision == "mesure_invalide"
    assert decision.action == "ne_pas_arroser"
    assert decision.statut == "refusee"
    assert incident is not None
    assert incident.type_incident == "mesure_invalide"
    assert incident.mission_id == etape.mission_id
