"""Tests de l'API d'authentification : connexion, rafraîchissement, profil et mot de passe."""

import pytest
from rest_framework.test import APIClient

CONNEXION = "/api/v1/auth/connexion/"
RAFRAICHIR = "/api/v1/auth/rafraichir/"
MOI = "/api/v1/auth/moi/"
MOT_DE_PASSE = "/api/v1/auth/mot-de-passe/"


def identifiants(email="test@exemple.cd", mot_de_passe="mdp-test"):
    return {"email": email, "mot_de_passe": mot_de_passe}


def client_avec_jeton(acces):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {acces}")
    return client


def test_connexion_valide_renvoie_les_deux_jetons(api_anonyme, utilisateur):
    reponse = api_anonyme.post(CONNEXION, identifiants(), format="json")

    assert reponse.status_code == 200
    assert reponse.data["acces"]
    assert reponse.data["rafraichissement"]
    assert reponse.data["utilisateur"] == {
        "id": utilisateur.pk,
        "email": "test@exemple.cd",
        "nom": "Test",
        "prenom": "Un",
        "role": "proprietaire",
    }


def test_connexion_avec_mot_de_passe_faux_refusee(api_anonyme, utilisateur):
    reponse = api_anonyme.post(
        CONNEXION,
        identifiants(mot_de_passe="mauvais-mdp"),
        format="json",
    )

    assert reponse.status_code == 401
    assert reponse.data["erreur"]["code"] == "IDENTIFIANTS_INVALIDES"
    assert "acces" not in reponse.data


def test_connexion_avec_email_inconnu_refusee(api_anonyme, db):
    reponse = api_anonyme.post(
        CONNEXION,
        identifiants(email="inconnu@exemple.cd"),
        format="json",
    )

    assert reponse.status_code == 401
    assert reponse.data["erreur"]["code"] == "IDENTIFIANTS_INVALIDES"


def test_connexion_champs_manquants_renvoie_400(api_anonyme, db):
    reponse = api_anonyme.post(
        CONNEXION,
        {"email": "test@exemple.cd"},
        format="json",
    )

    assert reponse.status_code == 400


@pytest.mark.django_db
def test_rafraichissement_renvoie_un_jeton_utilisable(api_anonyme, utilisateur):
    jetons = api_anonyme.post(
        CONNEXION,
        identifiants(),
        format="json",
    ).data

    reponse = api_anonyme.post(
        RAFRAICHIR,
        {"rafraichissement": jetons["rafraichissement"]},
        format="json",
    )

    assert reponse.status_code == 200
    assert reponse.data["acces"]

    profil = client_avec_jeton(reponse.data["acces"]).get(MOI)

    assert profil.status_code == 200
    assert profil.data["email"] == utilisateur.email


def test_rafraichissement_invalide_renvoie_401(api_anonyme, db):
    reponse = api_anonyme.post(
        RAFRAICHIR,
        {"rafraichissement": "pas-un-jeton"},
        format="json",
    )

    assert reponse.status_code == 401
    assert reponse.data["erreur"]["code"] == "NON_AUTHENTIFIE"


def test_rafraichissement_sans_jeton_renvoie_400(api_anonyme, db):
    reponse = api_anonyme.post(
        RAFRAICHIR,
        {},
        format="json",
    )

    assert reponse.status_code == 400


def test_moi_renvoie_le_profil_connecte(api, utilisateur):
    reponse = api.get(MOI)

    assert reponse.status_code == 200
    assert reponse.data == {
        "id": utilisateur.pk,
        "email": "test@exemple.cd",
        "nom": "Test",
        "prenom": "Un",
        "role": "proprietaire",
    }


def test_moi_sans_jeton_renvoie_401(api_anonyme, db):
    reponse = api_anonyme.get(MOI)

    assert reponse.status_code == 401


def test_changement_mot_de_passe_valide(api, utilisateur):
    nouveau_mot_de_passe = "Nouveau-Mdp-2026!RoboAgri"

    reponse = api.post(
        MOT_DE_PASSE,
        {
            "ancien_mot_de_passe": "mdp-test",
            "nouveau_mot_de_passe": nouveau_mot_de_passe,
        },
        format="json",
    )

    assert reponse.status_code == 200

    utilisateur.refresh_from_db()
    assert utilisateur.check_password(nouveau_mot_de_passe)


def test_changement_mot_de_passe_ancien_incorrect(api, utilisateur):
    reponse = api.post(
        MOT_DE_PASSE,
        {
            "ancien_mot_de_passe": "mauvais-mdp",
            "nouveau_mot_de_passe": "Nouveau-Mdp-2026!RoboAgri",
        },
        format="json",
    )

    assert reponse.status_code == 400

    utilisateur.refresh_from_db()
    assert utilisateur.check_password("mdp-test")


def test_changement_mot_de_passe_nouveau_trop_faible(api):
    reponse = api.post(
        MOT_DE_PASSE,
        {
            "ancien_mot_de_passe": "mdp-test",
            "nouveau_mot_de_passe": "123",
        },
        format="json",
    )

    assert reponse.status_code == 400


def test_changement_mot_de_passe_sans_authentification(api_anonyme):
    reponse = api_anonyme.post(
        MOT_DE_PASSE,
        {
            "ancien_mot_de_passe": "mdp-test",
            "nouveau_mot_de_passe": "Nouveau-Mdp-2026!RoboAgri",
        },
        format="json",
    )

    assert reponse.status_code == 401