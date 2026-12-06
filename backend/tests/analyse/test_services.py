"""Tests de l'analyse d'une étape (apps/analyse/services.py)."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.analyse.services import analyser_etape
from apps.communication.models import Message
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
def message(mission):
    return Message.objects.create(
        message_id="a1b2c3d4e5f60718",
        type_message="mesure",
        contenu={},
        mission=mission,
    )


def _creer_mesures(etape, message, humidites):
    """Crée les lectures d'une étape (3 points x 3 lectures) ; None = invalide."""
    mesures = []
    for position, humidite in enumerate(humidites):
        mesures.append(
            Mesure.objects.create(
                numero_point=position // 3 + 1,
                numero_lecture=position % 3 + 1,
                valeur_brute=2000 + position,
                valeur_humidite=humidite,
                date_heure_mesure=DEBUT + timedelta(seconds=position),
                statut="valide" if humidite is not None else "invalide",
                etape=etape,
                message=message,
            )
        )
    return mesures


def test_neuf_lectures_valides(etape, message):
    """9 lectures valides : toutes rattachées, statistiques sur les 9."""
    _creer_mesures(etape, message, [30 + position for position in range(9)])

    analyse = analyser_etape(etape)

    assert analyse.zone_id == etape.zone_id
    assert analyse.nombre_mesures == 9
    assert analyse.humidite_minimum == 30
    assert analyse.humidite_maximum == 38
    assert analyse.humidite_moyenne == 34
    assert "9 lecture(s) valide(s)" in analyse.resultat_analyse
    assert Mesure.objects.filter(analyse=analyse).count() == 9


def test_une_lecture_invalide(etape, message):
    """Une lecture invalide n'est pas rattachée et sort des statistiques."""
    humidites = [30 + position for position in range(8)] + [None]
    _creer_mesures(etape, message, humidites)

    analyse = analyser_etape(etape)

    assert analyse.nombre_mesures == 8
    assert analyse.humidite_minimum == 30
    assert analyse.humidite_maximum == 37
    assert analyse.humidite_moyenne == Decimal("33.50")
    assert Mesure.objects.filter(analyse=analyse).count() == 8
    assert Mesure.objects.filter(etape=etape, analyse__isnull=True).count() == 1


def test_aucune_lecture_valide(etape, message):
    """Sans lecture valide, l'analyse existe mais ne porte aucune statistique."""
    _creer_mesures(etape, message, [None] * 9)

    analyse = analyser_etape(etape)

    assert analyse.nombre_mesures == 0
    assert analyse.humidite_moyenne is None
    assert analyse.humidite_minimum is None
    assert analyse.humidite_maximum is None
    assert "Aucune lecture valide" in analyse.resultat_analyse
    assert Mesure.objects.filter(analyse=analyse).count() == 0
