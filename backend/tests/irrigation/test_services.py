"""Tests de la décision enregistrée (apps/irrigation/services.py, RG13)."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.conf import settings
from django.utils import timezone

from apps.analyse.services import analyser_etape
from apps.communication.models import Message
from apps.irrigation.models import Irrigation
from apps.irrigation.services import (
    activer_automatique_zone,
    creer_irrigation_manuelle,
    evaluer_zone,
)
from apps.mesures.models import Mesure
from apps.missions.models import Etape, Mission
from apps.parcelles.models import Parcelle, Zone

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


def _volume_attendu(duree_secondes):
    return (
        Decimal(str(duree_secondes)) * Decimal(str(settings.DEBIT_POMPE_ML_PAR_S))
    ).quantize(Decimal("0.01"))


def test_zone_automatique_declenche_l_arrosage(etape, mesures):
    etape.zone.irrigation_auto_active = True
    etape.zone.save(update_fields=["irrigation_auto_active"])
    analyse = analyser_etape(etape)

    decision, incident = evaluer_zone(analyse, mesures)

    assert incident is None
    assert decision.statut == "autorisee"
    irrigation = Irrigation.objects.get(decision=decision)
    assert irrigation.automatique is True
    assert irrigation.utilisateur is None
    assert irrigation.zone_id == etape.zone_id
    assert irrigation.duree_secondes == settings.DUREE_ARROSAGE_AUTO_SECONDES
    assert irrigation.volume_ml == _volume_attendu(irrigation.duree_secondes)


def test_activer_automatique_arrose_la_decision_en_attente(etape, mesures):
    analyse = analyser_etape(etape)
    decision, _ = evaluer_zone(analyse, mesures)
    assert decision.statut == "recommandee"

    zone = etape.zone
    zone.irrigation_auto_active = True
    zone.save(update_fields=["irrigation_auto_active"])
    irrigation = activer_automatique_zone(zone)

    assert irrigation is not None
    assert irrigation.automatique is True
    assert irrigation.decision_id == decision.decision_id
    assert irrigation.volume_ml == _volume_attendu(irrigation.duree_secondes)
    decision.refresh_from_db()
    assert decision.statut == "autorisee"
    # Un second appel ne crée pas de doublon.
    assert activer_automatique_zone(zone) is None


def test_irrigation_manuelle_calcule_le_volume(zone_a, utilisateur):
    irrigation = creer_irrigation_manuelle(zone_a, utilisateur, 30)

    assert irrigation.volume_ml == _volume_attendu(30)


def test_api_passage_en_auto_declenche_l_arrosage(api, etape, mesures):
    analyse = analyser_etape(etape)
    evaluer_zone(analyse, mesures)

    reponse = api.patch(
        f"/api/v1/zones/{etape.zone_id}/", {"irrigation_auto_active": True}, format="json"
    )

    assert reponse.status_code == 200
    irrigation = Irrigation.objects.get(zone=etape.zone)
    assert irrigation.automatique is True
    assert irrigation.volume_ml == _volume_attendu(irrigation.duree_secondes)


def test_api_irrigation_manuelle_sur_la_zone_d_un_autre_refusee(
    api, api_admin, autre_utilisateur
):
    parcelle_autre = Parcelle.objects.create(nom="Autre", utilisateur=autre_utilisateur)
    zone_autre = Zone.objects.create(
        nom="Zone autre", humidite_minimum=30, humidite_maximum=70,
        parcelle=parcelle_autre,
    )

    reponse = api.post(
        "/api/v1/irrigations/",
        {"zone": zone_autre.pk, "duree_secondes": 30},
        format="json",
    )

    assert reponse.status_code == 404
    assert not Irrigation.objects.filter(zone=zone_autre).exists()

    reponse_admin = api_admin.post(
        "/api/v1/irrigations/",
        {"zone": zone_autre.pk, "duree_secondes": 30},
        format="json",
    )
    assert reponse_admin.status_code == 201


def test_api_irrigation_manuelle_sur_sa_zone(api, zone_a):
    reponse = api.post(
        "/api/v1/irrigations/",
        {"zone": zone_a.pk, "duree_secondes": 30},
        format="json",
    )

    assert reponse.status_code == 201
    assert Irrigation.objects.filter(zone=zone_a).exists()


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
