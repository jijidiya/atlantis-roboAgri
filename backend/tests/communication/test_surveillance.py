"""Tests de la surveillance automatique du silence du robot (thread du serveur)."""
from datetime import timedelta

from django.utils import timezone

from apps.communication import surveillance
from apps.communication.models import Message
from apps.incidents.models import Incident
from apps.missions.models import Mission


def test_pas_de_thread_dans_les_tests():
    assert surveillance.est_processus_serveur() is False
    surveillance.demarrer()
    assert surveillance._thread is None


def test_executer_cycle_passe_les_missions_silencieuses_a_non_confirmee(utilisateur, parcelle):
    maintenant = timezone.now()
    mission = Mission.objects.create(
        utilisateur=utilisateur,
        parcelle=parcelle,
        statut="planifiee",
        date_creation=maintenant - timedelta(seconds=60),
    )

    surveillance.executer_cycle()

    mission.refresh_from_db()
    assert mission.statut == "non_confirmee"
    assert Incident.objects.filter(mission=mission, type_incident="perte_communication").count() == 1
    # Un second passage ne crée pas de doublon.
    surveillance.executer_cycle()
    assert Incident.objects.count() == 1
