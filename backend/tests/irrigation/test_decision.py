"""Tests sans base de la règle de décision d'arrosage (irrigation/decision.py)."""
from decimal import Decimal

from apps.irrigation.decision import decider

SEUIL_MINIMUM = Decimal("30")
AGE_MAX_SECONDES = 1800


def test_humidite_au_dessus_du_seuil():
    verdict = decider(Decimal("45.5"), True, SEUIL_MINIMUM, 60, AGE_MAX_SECONDES)

    assert verdict.etat == "suffisante"
    assert verdict.arrosage_recommande is False
    assert verdict.incident is False


def test_humidite_egale_au_seuil():
    """La comparaison est stricte : à égalité avec le seuil, l'humidité suffit."""
    verdict = decider(SEUIL_MINIMUM, True, SEUIL_MINIMUM, 60, AGE_MAX_SECONDES)

    assert verdict.etat == "suffisante"
    assert verdict.arrosage_recommande is False


def test_humidite_juste_sous_le_seuil():
    verdict = decider(Decimal("29.99"), True, SEUIL_MINIMUM, 60, AGE_MAX_SECONDES)

    assert verdict.etat == "insuffisante"
    assert verdict.arrosage_recommande is True
    assert verdict.incident is False


def test_lecture_invalide():
    """Une lecture invalide l'emporte sur une moyenne correcte."""
    verdict = decider(Decimal("45"), False, SEUIL_MINIMUM, 60, AGE_MAX_SECONDES)

    assert verdict.etat == "invalide"
    assert verdict.arrosage_recommande is False
    assert verdict.incident is True


def test_aucune_lecture_valide():
    """Sans humidité mesurée, aucune recommandation n'est possible."""
    verdict = decider(None, True, SEUIL_MINIMUM, 60, AGE_MAX_SECONDES)

    assert verdict.etat == "invalide"
    assert verdict.arrosage_recommande is False
    assert verdict.incident is True
