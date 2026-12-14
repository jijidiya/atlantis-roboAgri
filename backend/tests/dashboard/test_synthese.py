"""Tests de la synthèse du tableau de bord (`/dashboard/synthese/`)."""
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from apps.analyse.services import analyser_etape
from apps.communication.models import Message
from apps.irrigation.services import evaluer_zone
from apps.mesures.models import Mesure
from apps.missions.models import Etape, Mission
from apps.parcelles.models import Parcelle, Zone

URL = "/api/v1/dashboard/synthese/"
DEBUT = timezone.now() - timedelta(minutes=10)


def _creer_mesures(etape, message_id, valeur):
    """9 lectures valides (RG7) rattachées à une étape."""
    message = Message.objects.create(
        message_id=message_id, type_message="mesure", contenu={}, mission=etape.mission
    )
    return [
        Mesure.objects.create(
            numero_point=position // 3 + 1,
            numero_lecture=position % 3 + 1,
            valeur_brute=int(valeur) * 100 + position,
            valeur_humidite=valeur,
            date_heure_mesure=DEBUT + timedelta(seconds=position),
            statut="valide",
            etape=etape,
            message=message,
        )
        for position in range(9)
    ]


@pytest.fixture
def mission(utilisateur, parcelle):
    return Mission.objects.create(utilisateur=utilisateur, parcelle=parcelle)


@pytest.fixture
def etape(mission, zone_a):
    return Etape.objects.create(numero_ordre=1, mission=mission, zone=zone_a)


@pytest.fixture
def mesures(etape):
    """9 lectures à 20 %, sous le seuil minimum de la zone (30 %)."""
    return _creer_mesures(etape, "a1b2c3d4e5f60718", 20)


@pytest.fixture
def decision(etape, mesures):
    """Une décision « arroser » sur la zone A, datée d'aujourd'hui."""
    analyse = analyser_etape(etape)
    return evaluer_zone(analyse, mesures)[0]


def _jeu_de_donnees_autre_utilisateur():
    """Un second compte avec sa propre zone et ses propres mesures à 90 %."""
    autre = get_user_model().objects.create_user(
        email="autre@exemple.cd", password="mdp-test", nom="Autre", prenom="Deux"
    )
    parcelle = Parcelle.objects.create(nom="Parcelle autre", utilisateur=autre)
    zone = Zone.objects.create(
        nom="Zone autre", humidite_minimum=30, humidite_maximum=70, parcelle=parcelle
    )
    mission = Mission.objects.create(utilisateur=autre, parcelle=parcelle)
    etape = Etape.objects.create(numero_ordre=1, mission=mission, zone=zone)
    mesures = _creer_mesures(etape, "f0e1d2c3b4a59687", 90)
    evaluer_zone(analyser_etape(etape), mesures)
    return autre


def test_synthese_resume_la_periode(api, decision):
    reponse = api.get(URL)

    assert reponse.status_code == 200
    corps = reponse.json()

    assert corps["periode"]["jours"] == 7
    assert corps["missions"]["total"] == 1
    assert corps["missions"]["terminees"] == 0
    assert corps["missions"]["taux_achevement"] == 0
    assert len(corps["missions"]["activite"]) == 1
    assert corps["missions"]["activite"][0]["autres"] == 1

    assert corps["humidite"]["moyenne"] == "20.0"
    assert len(corps["humidite"]["courbe"]) == 1
    point = corps["humidite"]["courbe"][0]["zones"][0]
    assert point["moyenne"] == "20.0"

    assert corps["recommandations"]["total"] == 1

    zone = corps["zones"][0]
    assert zone["nom"] == "Zone A"
    assert zone["humidite_moyenne"] == "20.0"
    assert zone["recommandations"] == 1
    assert zone["missions"] == 1
    assert zone["etat"] == "Sol sec"


def test_synthese_exclut_les_donnees_des_autres_comptes(api, decision):
    _jeu_de_donnees_autre_utilisateur()

    corps = api.get(URL).json()

    # La moyenne resterait 55.0 si les mesures de l'autre compte entraient.
    assert corps["humidite"]["moyenne"] == "20.0"
    assert corps["missions"]["total"] == 1
    assert corps["recommandations"]["total"] == 1
    assert [z["nom"] for z in corps["zones"]] == ["Zone A"]


def test_synthese_change_de_periode(api, decision):
    corps = api.get(f"{URL}?jours=1").json()

    assert corps["periode"]["jours"] == 1


def test_synthese_refuse_une_periode_invalide(api):
    reponse = api.get(f"{URL}?jours=0")

    assert reponse.status_code == 400
    assert reponse.json()["erreur"]["code"] == "DONNEES_INVALIDES"


def test_synthese_exige_un_jeton():
    reponse = APIClient().get(URL)

    assert reponse.status_code == 401
