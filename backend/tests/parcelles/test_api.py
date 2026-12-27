"""Tests de l'API des zones et des parcelles (RF01)."""
from apps.parcelles.models import Parcelle, Zone



def test_api_creer_zone_valide(api, parcelle):
    reponse = api.post("/api/v1/zones/", {
        "nom": "Zone C", "humidite_minimum": 30, "humidite_maximum": 70,
        "parcelle": parcelle.pk,
    }, format="json")
    assert reponse.status_code == 201


def test_api_zone_minimum_superieur_maximum_renvoie_400(api, parcelle):
    reponse = api.post("/api/v1/zones/", {
        "nom": "Zone C", "humidite_minimum": 80, "humidite_maximum": 60,
        "parcelle": parcelle.pk,
    }, format="json")
    assert reponse.status_code == 400


def test_creer_zone_sur_la_parcelle_d_un_autre_refusee(api, api_admin, autre_utilisateur):
    parcelle_autre = Parcelle.objects.create(nom="Autre", utilisateur=autre_utilisateur)
    reponse = api.post("/api/v1/zones/", {
        "nom": "Zone C", "humidite_minimum": 30, "humidite_maximum": 70,
        "parcelle": parcelle_autre.pk,
    }, format="json")

    assert reponse.status_code == 403
    assert not Zone.objects.filter(parcelle=parcelle_autre).exists()

    reponse_admin = api_admin.post("/api/v1/zones/", {
        "nom": "Zone admin", "humidite_minimum": 30, "humidite_maximum": 70,
        "parcelle": parcelle_autre.pk,
    }, format="json")
    assert reponse_admin.status_code == 201


def test_deplacer_sa_zone_sur_la_parcelle_d_un_autre_refusee(api, zone_a, autre_utilisateur):
    parcelle_autre = Parcelle.objects.create(nom="Autre", utilisateur=autre_utilisateur)

    reponse = api.patch(
        f"/api/v1/zones/{zone_a.pk}/", {"parcelle": parcelle_autre.pk}, format="json"
    )

    assert reponse.status_code == 403
    zone_a.refresh_from_db()
    assert zone_a.parcelle_id != parcelle_autre.pk


def test_transferer_sa_parcelle_refuse(api, api_admin, parcelle, autre_utilisateur):
    reponse = api.patch(
        f"/api/v1/parcelles/{parcelle.pk}/",
        {"utilisateur": autre_utilisateur.pk},
        format="json",
    )

    assert reponse.status_code == 403
    parcelle.refresh_from_db()
    assert parcelle.utilisateur_id != autre_utilisateur.pk

    reponse_admin = api_admin.patch(
        f"/api/v1/parcelles/{parcelle.pk}/",
        {"utilisateur": autre_utilisateur.pk},
        format="json",
    )
    assert reponse_admin.status_code == 200