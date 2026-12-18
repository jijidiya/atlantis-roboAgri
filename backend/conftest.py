"""Données de départ réutilisées par tous les tests."""
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from apps.communication.models import Message
from apps.mesures.models import Mesure
from apps.missions.models import Etape, Mission
from apps.parcelles.models import Parcelle, Zone


def client_authentifie(utilisateur):
    """Client API qui agit au nom de `utilisateur`, sans passer par la connexion."""
    client = APIClient()
    client.force_authenticate(user=utilisateur)
    return client


@pytest.fixture
def api(utilisateur):
    """Client API authentifié : toutes les routes exigent un jeton (IsAuthenticated)."""
    return client_authentifie(utilisateur)


@pytest.fixture
def api_anonyme():
    """Client API sans jeton : sert aux routes publiques et aux refus 401."""
    return APIClient()


@pytest.fixture
def api_autre(autre_utilisateur):
    """Client API du second propriétaire : vérifie l'isolation des données."""
    return client_authentifie(autre_utilisateur)


@pytest.fixture
def api_admin(db):
    """Client API d'un administrateur, qui peut n'avoir aucune parcelle (RG1)."""
    administrateur = get_user_model().objects.create_user(
        email="admin@exemple.cd",
        password="mdp-test",
        nom="Admin",
        prenom="Un",
        role="administrateur",
    )
    return client_authentifie(administrateur)


@pytest.fixture
def utilisateur(db):
    return get_user_model().objects.create_user(
        email="test@exemple.cd", password="mdp-test", nom="Test", prenom="Un"
    )


@pytest.fixture
def parcelle(utilisateur):
    return Parcelle.objects.create(nom="Parcelle test", utilisateur=utilisateur)


@pytest.fixture
def zone_a(parcelle):
    return Zone.objects.create(
        nom="Zone A", humidite_minimum=30, humidite_maximum=70, parcelle=parcelle
    )


@pytest.fixture
def zone_b(parcelle):
    return Zone.objects.create(
        nom="Zone B", humidite_minimum=30, humidite_maximum=70, parcelle=parcelle
    )


@pytest.fixture
def autre_utilisateur(db):
    """Second propriétaire, sans lien avec le premier."""
    return get_user_model().objects.create_user(
        email="autre@exemple.cd", password="mdp-test", nom="Autre", prenom="Deux"
    )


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


@pytest.fixture
def mesure(etape, message):
    return Mesure.objects.create(
        numero_point=1,
        numero_lecture=1,
        valeur_brute=2000,
        valeur_humidite=Decimal("40.00"),
        date_heure_mesure=timezone.now(),
        statut="valide",
        etape=etape,
        message=message,
    )