"""Tests de la réponse au robot (apps/communication/traitement.py, protocole 4.8)."""
from datetime import datetime, timezone as tz

import pytest
from rest_framework.test import APIClient

from apps.irrigation.models import Decision
from apps.missions.models import Etape, Mission

CLE = "cle-robot-de-test"


@pytest.fixture
def mission(utilisateur, parcelle):
    return Mission.objects.create(utilisateur=utilisateur, parcelle=parcelle)


@pytest.fixture
def etape(mission, zone_a):
    return Etape.objects.create(numero_ordre=1, mission=mission, zone=zone_a)


@pytest.fixture
def robot(settings):
    """Client du robot : la clé attendue par EstRobot est fixée pour le test."""
    settings.CLE_ROBOT = CLE
    client = APIClient()
    client.credentials(HTTP_X_CLE_ROBOT=CLE)
    return client


def _message(mission, humidites):
    """Message mesure de 9 lectures ; `humidites` donne le pourcentage de chacune."""
    return {
        "type": "mesure",
        "message_id": "0a1b2c3d4e5f6071",
        "num_sequence": 1,
        "mission": mission.mission_id,
        "etape": 1,
        "horodatage": datetime.now(tz.utc).isoformat(),
        "lectures": [
            {
                "numero_point": position // 3 + 1,
                "numero_lecture": position % 3 + 1,
                "valeur_brute": 2000,
                "humidite_pct": humidites[position],
            }
            for position in range(9)
        ],
    }


def test_sol_sec_repond_arroser(robot, mission, etape):
    reponse = robot.post(
        "/api/v1/robot/messages/", _message(mission, [20] * 9), format="json"
    )

    assert reponse.status_code == 201
    assert reponse.data["recommandation_arrosage"] == "arroser"
    assert Decision.objects.get().action == "arroser"


def test_sol_humide_repond_ne_pas_arroser(robot, mission, etape):
    reponse = robot.post(
        "/api/v1/robot/messages/", _message(mission, [80] * 9), format="json"
    )

    assert reponse.status_code == 201
    assert reponse.data["recommandation_arrosage"] == "ne_pas_arroser"


def test_une_lecture_invalide_repond_interdite(robot, mission, etape):
    reponse = robot.post(
        "/api/v1/robot/messages/", _message(mission, [None] + [20] * 8), format="json"
    )

    assert reponse.status_code == 201
    assert reponse.data["recommandation_arrosage"] == "interdite"
    assert reponse.data["incidents"]


def test_un_doublon_repete_la_meme_recommandation(robot, mission, etape):
    message = _message(mission, [20] * 9)

    premiere = robot.post("/api/v1/robot/messages/", message, format="json")
    seconde = robot.post("/api/v1/robot/messages/", message, format="json")

    assert seconde.status_code == 200
    assert seconde.data["deja_recu"] is True
    assert seconde.data["recommandation_arrosage"] == premiere.data["recommandation_arrosage"]
