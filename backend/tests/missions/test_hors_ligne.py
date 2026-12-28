"""Tests de la détection robot hors ligne (architecture §4.4, RG17)."""
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.communication.models import Message
from apps.communication.traitement import detecter_missions_hors_ligne
from apps.incidents.models import Incident
from apps.missions.models import Mission
from apps.missions.services import marquer_missions_non_confirmees


@pytest.fixture
def maintenant():
    return timezone.now()


def _mission_en_cours(utilisateur, parcelle, debut):
    return Mission.objects.create(
        utilisateur=utilisateur,
        parcelle=parcelle,
        statut="en_cours",
        date_debut=debut,
    )


def _message(mission, date_heure, message_id="0123456789abcdef"):
    return Message.objects.create(
        message_id=message_id,
        type_message="etat",
        contenu={},
        date_heure=date_heure,
        mission=mission,
    )


def test_mission_sans_activite_passe_a_non_confirmee(utilisateur, parcelle, maintenant):
    mission = _mission_en_cours(utilisateur, parcelle, maintenant - timedelta(seconds=60))

    modifiees = marquer_missions_non_confirmees(maintenant=maintenant)

    mission.refresh_from_db()
    assert [m.pk for m in modifiees] == [mission.pk]
    assert mission.statut == "non_confirmee"
    assert mission.date_fin == maintenant


def test_mission_avec_message_recent_reste_en_cours(utilisateur, parcelle, maintenant):
    mission = _mission_en_cours(utilisateur, parcelle, maintenant - timedelta(seconds=60))
    _message(mission, maintenant - timedelta(seconds=10))

    assert marquer_missions_non_confirmees(maintenant=maintenant) == []

    mission.refresh_from_db()
    assert mission.statut == "en_cours"


def test_mission_avec_message_ancien_passe_a_non_confirmee(utilisateur, parcelle, maintenant):
    mission = _mission_en_cours(utilisateur, parcelle, maintenant - timedelta(seconds=120))
    _message(mission, maintenant - timedelta(seconds=31))

    marquer_missions_non_confirmees(maintenant=maintenant)

    mission.refresh_from_db()
    assert mission.statut == "non_confirmee"


def test_mission_qui_vient_de_demarrer_reste_en_cours(utilisateur, parcelle, maintenant):
    mission = _mission_en_cours(utilisateur, parcelle, maintenant - timedelta(seconds=5))

    assert marquer_missions_non_confirmees(maintenant=maintenant) == []
    mission.refresh_from_db()
    assert mission.statut == "en_cours"


def test_missions_d_un_autre_statut_ne_changent_pas(utilisateur, parcelle, maintenant):
    debut = maintenant - timedelta(seconds=120)
    for statut in ("planifiee", "terminee", "interrompue", "non_confirmee"):
        Mission.objects.create(
            utilisateur=utilisateur,
            parcelle=parcelle,
            statut=statut,
            date_debut=debut,
        )

    assert marquer_missions_non_confirmees(maintenant=maintenant) == []


def test_delai_personnalise(utilisateur, parcelle, maintenant):
    mission = _mission_en_cours(utilisateur, parcelle, maintenant - timedelta(seconds=20))

    assert marquer_missions_non_confirmees(maintenant=maintenant, delai_secondes=60) == []
    marquer_missions_non_confirmees(maintenant=maintenant, delai_secondes=10)
    mission.refresh_from_db()
    assert mission.statut == "non_confirmee"


def test_detecter_missions_hors_ligne_cree_un_incident(utilisateur, parcelle, maintenant):
    mission = _mission_en_cours(utilisateur, parcelle, maintenant - timedelta(seconds=60))

    modifiees = detecter_missions_hors_ligne(maintenant=maintenant)

    assert [m.pk for m in modifiees] == [mission.pk]
    incident = Incident.objects.get()
    assert incident.type_incident == "perte_communication"
    assert incident.mission_id == mission.pk
    assert incident.date_incident == maintenant


def test_commande_detecter_robots_hors_ligne(utilisateur, parcelle):
    ancienne = _mission_en_cours(
        utilisateur, parcelle, timezone.now() - timedelta(seconds=60)
    )
    _mission_en_cours(utilisateur, parcelle, timezone.now())

    call_command("detecter_robots_hors_ligne")

    ancienne.refresh_from_db()
    assert ancienne.statut == "non_confirmee"
    assert Incident.objects.filter(mission=ancienne, type_incident="perte_communication").count() == 1
    assert Mission.objects.filter(statut="en_cours").count() == 1

    # Deuxième passage : rien à faire, pas de nouvel incident.
    call_command("detecter_robots_hors_ligne")
    assert Incident.objects.count() == 1
