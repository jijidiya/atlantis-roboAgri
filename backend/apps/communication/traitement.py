"""Orchestrateur : point d'entrée UNIQUE pour tout message venant du robot.

La vue HTTP (views.py) et, plus tard, l'abonné MQTT appellent la même fonction :
le transport change, pas le traitement (architecture.pdf §4.3).
"""
from dataclasses import asdict, dataclass, field

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.analyse import services as analyse_services
from apps.core.exceptions import DonneesInvalides, RessourceIntrouvable
from apps.incidents import services as incidents_services
from apps.irrigation import services as irrigation_services
from apps.irrigation.models import Decision
from apps.mesures import services as mesures_services
from apps.mesures.models import Mesure
from apps.missions import services as missions_services
from apps.missions.models import Mission

from . import protocole
from .models import Message


@dataclass
class ResultatTraitement:
    deja_recu: bool
    message_id: str
    mesures: list = field(default_factory=list)     # identifiants des mesures créées
    incidents: list = field(default_factory=list)   # identifiants des incidents créés
    decisions: list = field(default_factory=list)   # identifiants des décisions créées
    valide: bool | None = None                      # None si le message ne porte pas de mesure
    recommandation_arrosage: str | None = None      # "arroser" | "ne_pas_arroser" | "interdite"

    def en_dict(self):
        """Corps de la réponse HTTP (protocole 4.8).

        `recommandation_arrosage` n'est présent que pour un message `mesure`.
        """
        corps = asdict(self)
        if corps["recommandation_arrosage"] is None:
            corps.pop("recommandation_arrosage")
        return corps


def traiter_message(donnees, maintenant=None) -> ResultatTraitement:
    """Traite un message du robot. Idempotent : un même message_id n'agit qu'une fois (RG10)."""
    maintenant = maintenant or timezone.now()
    try:
        message = protocole.valider(donnees)
    except protocole.ProtocoleInvalide as erreur:
        raise DonneesInvalides("Message du robot invalide.", {erreur.champ: [erreur.message]})

    mission = Mission.objects.filter(pk=message.mission).first()
    if mission is None:
        raise RessourceIntrouvable(f"La mission {message.mission} n'existe pas.", {"mission": message.mission})

    with transaction.atomic():
        # L'unicité est garantie par la clé primaire en base, pas par un test préalable :
        # deux envois simultanés du même message ne peuvent pas passer tous les deux.
        try:
            with transaction.atomic():
                enregistre = Message.objects.create(
                    message_id=message.message_id,
                    num_sequence=message.num_sequence,
                    type_message=message.type,
                    contenu=donnees,
                    date_heure=maintenant,   # heure de RÉCEPTION ; celle du robot est dans le contenu
                    mission=mission,
                )
        except IntegrityError:
            if Message.objects.filter(pk=message.message_id).exists():
                return _deja_recu(message.message_id)
            raise

        if message.type == "mesure":
            return _traiter_mesure(message, enregistre, mission, maintenant)
        if message.type == "etat":
            missions_services.appliquer_etat_robot(mission, message.etat, maintenant)
            return ResultatTraitement(False, message.message_id)
        incident = incidents_services.signaler_incident(
            message.type_incident, mission=mission, date_incident=message.horodatage
        )
        return ResultatTraitement(False, message.message_id, incidents=[incident.pk])


def detecter_missions_hors_ligne(maintenant=None, delai_secondes=None):
    """Détecte les robots hors ligne et met à jour les missions concernées.

    - une mission `planifiee` sans activité depuis le délai (30 s par défaut)
      passe à `non_confirmee` ;
    - une mission `en_cours` sans activité depuis 5 minutes passe à
      `interrompue`.
    Un incident `perte_communication` est créé pour chaque mission modifiée.
    Renvoie la liste des missions modifiées.
    """
    maintenant = maintenant or timezone.now()
    with transaction.atomic():
        missions = missions_services.marquer_missions_non_confirmees(
            maintenant=maintenant, delai_secondes=delai_secondes
        )
        missions = list(missions) + list(
            missions_services.marquer_missions_interrompues(maintenant=maintenant)
        )
        for mission in missions:
            incidents_services.signaler_incident(
                "perte_communication", mission=mission, date_incident=maintenant
            )
    return missions


def _traiter_mesure(message, enregistre, mission, maintenant):
    """Enregistrer les mesures, les analyser, puis décider (chaîne 6.1)."""
    etape = missions_services.trouver_etape(mission, message.etape)
    mesures = mesures_services.enregistrer_mesures(enregistre, etape, message.lectures, maintenant)
    missions_services.terminer_etape(etape, maintenant)
    analyse = analyse_services.analyser_etape(etape)
    decision, incident = irrigation_services.evaluer_zone(analyse, mesures, maintenant)
    return ResultatTraitement(
        deja_recu=False,
        message_id=message.message_id,
        mesures=[m.pk for m in mesures],
        incidents=[incident.pk] if incident else [],
        decisions=[decision.pk],
        valide=all(m.statut == "valide" for m in mesures),
        recommandation_arrosage=_recommandation(decision),
    )


def _recommandation(decision):
    """Consigne envoyée au robot (protocole 4.8), lue depuis la décision enregistrée.

    Une mesure invalide donne `interdite` : aucune recommandation d'arrosage.
    """
    if decision is None:
        return None
    if decision.type_decision == "mesure_invalide":
        return "interdite"
    return "arroser" if decision.action == "arroser" else "ne_pas_arroser"


def _deja_recu(message_id):
    """Message déjà connu : on renvoie les identifiants créés la première fois."""
    mesures = list(Mesure.objects.filter(message_id=message_id).order_by("mesure_id"))
    decisions = list(
        Decision.objects.filter(analyse__mesures__message_id=message_id).distinct()
    )
    premiere = min(decisions, key=lambda d: d.decision_id) if decisions else None
    return ResultatTraitement(
        deja_recu=True,
        message_id=message_id,
        mesures=[m.pk for m in mesures],
        incidents=sorted({m.incident_id for m in mesures if m.incident_id}),
        decisions=[d.decision_id for d in decisions],
        valide=all(m.statut == "valide" for m in mesures) if mesures else None,
        recommandation_arrosage=_recommandation(premiere),
    )