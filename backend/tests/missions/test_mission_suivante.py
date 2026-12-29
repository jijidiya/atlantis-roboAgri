"""Tests du choix de la mission suivante par le robot (par utilisateur, chronologique)."""
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.missions.models import Mission
from apps.missions.services import mission_suivante
from apps.parcelles.models import Parcelle


@pytest.fixture
def parcelle_autre(autre_utilisateur):
    return Parcelle.objects.create(nom="Parcelle autre", utilisateur=autre_utilisateur)


def _mission(utilisateur, parcelle, cree, statut="planifiee", debut=None):
    return Mission.objects.create(
        utilisateur=utilisateur,
        parcelle=parcelle,
        statut=statut,
        date_creation=cree,
        date_debut=debut,
    )


def _servir(mission, maintenant):
    mission.statut = "en_cours"
    mission.date_debut = maintenant
    mission.save(update_fields=["statut", "date_debut"])


def test_sans_mission_planifiee_renvoie_none(utilisateur, parcelle):
    _mission(utilisateur, parcelle, timezone.now(), statut="terminee")

    assert mission_suivante() is None


def test_missions_d_un_utilisateur_dans_l_ordre_chronologique(utilisateur, parcelle):
    maintenant = timezone.now()
    recente = _mission(utilisateur, parcelle, maintenant - timedelta(minutes=1))
    ancienne = _mission(utilisateur, parcelle, maintenant - timedelta(minutes=5))

    assert mission_suivante() == ancienne
    assert mission_suivante() == ancienne

    _servir(ancienne, maintenant)
    assert mission_suivante() == recente


def test_un_utilisateur_avec_plusieurs_missions_ne_bloque_pas_les_autres(
    utilisateur, parcelle, autre_utilisateur, parcelle_autre
):
    maintenant = timezone.now()
    junior_1 = _mission(utilisateur, parcelle, maintenant - timedelta(minutes=30))
    junior_2 = _mission(utilisateur, parcelle, maintenant - timedelta(minutes=20))
    sabin = _mission(autre_utilisateur, parcelle_autre, maintenant - timedelta(minutes=10))

    # Le plus ancien utilisateur passe d'abord.
    assert mission_suivante() == junior_1

    # Dès qu'il a été servi, l'autre utilisateur passe avant sa deuxième mission.
    _servir(junior_1, maintenant)
    assert mission_suivante() == sabin

    _servir(sabin, maintenant + timedelta(seconds=1))
    assert mission_suivante() == junior_2


def test_mission_en_cours_non_terminee_ne_bloque_pas_les_autres(
    utilisateur, parcelle, autre_utilisateur, parcelle_autre
):
    maintenant = timezone.now()
    _mission(
        utilisateur, parcelle, maintenant - timedelta(minutes=30),
        statut="en_cours", debut=maintenant,
    )
    junior = _mission(utilisateur, parcelle, maintenant - timedelta(minutes=20))
    sabin = _mission(autre_utilisateur, parcelle_autre, maintenant - timedelta(minutes=10))

    # L'utilisateur qui vient d'être servi laisse la place, même si sa mission n'est pas finie.
    assert mission_suivante() == sabin

    _servir(sabin, maintenant + timedelta(seconds=1))
    assert mission_suivante() == junior
