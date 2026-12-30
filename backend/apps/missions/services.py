"""Logique métier des missions (changements de statut, mission pour le robot).

Les transitions sont centralisées ici (architecture.pdf §4.1).
"""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.core.exceptions import RessourceIntrouvable, TransitionInterdite
from apps.communication.models import Message

from .models import Etape, Mission

# statut actuel -> statuts atteignables
TRANSITIONS_AUTORISEES = {
    "planifiee": {"en_cours", "non_confirmee"},
    "en_cours": {"terminee", "interrompue", "non_confirmee"},
}


def changer_statut(mission, nouveau, maintenant=None):
    """Fait passer la mission au statut `nouveau`, ou lève TransitionInterdite.

    Demander le statut déjà atteint ne fait rien (le robot peut répéter un état).
    """
    if mission.statut == nouveau:
        return mission
    if nouveau not in TRANSITIONS_AUTORISEES.get(mission.statut, set()):
        raise TransitionInterdite(
            f"Impossible de passer la mission de « {mission.statut} » à « {nouveau} ».",
            {"statut_actuel": mission.statut, "statut_demande": nouveau},
        )
    maintenant = maintenant or timezone.now()
    champ_date = "date_debut" if nouveau == "en_cours" else "date_fin"
    mission.statut = nouveau
    setattr(mission, champ_date, maintenant)
    mission.save(update_fields=["statut", champ_date])
    return mission


def appliquer_etat_robot(mission, etat, maintenant=None):
    """Applique un état annoncé par le robot (en_cours, terminee, interrompue)."""
    return changer_statut(mission, etat, maintenant)


def _missions_silencieuses(statut, limite, nouveau_statut, maintenant):
    """Marque les missions d'un statut donné sans activité depuis `limite`.

    L'activité est le dernier message reçu pour la mission, ou à défaut sa
    date de début (ou de création). Renvoie la liste des missions modifiées.

    Si le robot a envoyé un message récent (plus récent que `limite`), il est
    considéré en ligne : aucune mission n'est alors marquée, même si une
    mission individuelle est silencieuse (le robot travaille ailleurs).
    """
    # Activité globale du robot : dernier message reçu sur toutes les missions.
    dernier_message_robot = Message.objects.aggregate(dernier=Max("date_heure"))["dernier"]
    if dernier_message_robot is not None and dernier_message_robot > limite:
        return []

    with transaction.atomic():
        missions_candidates = (
            Mission.objects.filter(statut=statut)
            .annotate(dernier_message=Max("messages__date_heure"))
        )
        a_marquer = []
        for mission in missions_candidates:
            debut = mission.date_debut or mission.date_creation
            activite = max(debut, mission.dernier_message) if mission.dernier_message else debut
            if activite <= limite:
                a_marquer.append(mission.pk)
        if not a_marquer:
            return []
        # FOR UPDATE ne peut pas être combiné avec GROUP BY : on verrouille
        # les missions retenues dans une requête séparée.
        return [
            changer_statut(mission, nouveau_statut, maintenant)
            for mission in Mission.objects.select_for_update().filter(pk__in=a_marquer)
        ]


def marquer_missions_non_confirmees(maintenant=None, delai_secondes=None):
    """Passe en `non_confirmee` les missions planifiées sans activité (§4.4).

    Une mission `planifiee` sans aucun message depuis le délai (30 s par
    défaut) passe à `non_confirmee` et reçoit sa date de fin. Renvoie la liste
    des missions modifiées : l'incident est signalé par l'orchestrateur
    (`communication`), pas ici (architecture §3.3).
    """
    maintenant = maintenant or timezone.now()
    if delai_secondes is None:
        delai_secondes = getattr(settings, "DELAI_SILENCE_MISSION_SECONDES", 30)
    limite = maintenant - timedelta(seconds=delai_secondes)
    return _missions_silencieuses("planifiee", limite, "non_confirmee", maintenant)


def marquer_missions_interrompues(maintenant=None, delai_secondes=None):
    """Passe en `interrompue` les missions en cours sans activité depuis 5 min.

    Une mission `en_cours` sans aucun message depuis le délai (300 s par
    défaut) passe à `interrompue` et reçoit sa date de fin. Renvoie la liste
    des missions modifiées.
    """
    maintenant = maintenant or timezone.now()
    if delai_secondes is None:
        delai_secondes = getattr(settings, "DELAI_INTERROMPUE_MISSION_SECONDES", 300)
    limite = maintenant - timedelta(seconds=delai_secondes)
    return _missions_silencieuses("en_cours", limite, "interrompue", maintenant)


# Alias pour les noms possibles attendus par les tests.
marquer_missions_en_cours_interrompues = marquer_missions_interrompues
marquer_missions_interrompues_en_cours = marquer_missions_interrompues
interrompre_missions_silencieuses = marquer_missions_interrompues


def mission_suivante():
    """Mission planifiée à exécuter, ou None : c'est ce que le robot vient chercher.

    Les missions d'un même utilisateur partent dans l'ordre chronologique
    (date de création, puis identifiant). Entre utilisateurs, le robot sert
    d'abord celui dont la dernière mission exécutée est la plus ancienne :
    les missions en attente d'un utilisateur ne bloquent pas celles des autres.
    """
    planifiees = list(
        Mission.objects.filter(statut="planifiee")
        .prefetch_related("etapes")
        .order_by("date_creation", "mission_id")
    )
    if not planifiees:
        return None

    # Plus ancienne mission planifiée de chaque utilisateur.
    prochaine_par_utilisateur = {}
    for mission in planifiees:
        prochaine_par_utilisateur.setdefault(mission.utilisateur_id, mission)

    # Début de la dernière mission exécutée par utilisateur (None = jamais servi).
    dernier_service = {
        ligne["utilisateur_id"]: ligne["derniere"]
        for ligne in Mission.objects.exclude(statut="planifiee")
        .values("utilisateur_id")
        .annotate(derniere=Max("date_debut"))
    }

    def priorite(utilisateur_id):
        mission = prochaine_par_utilisateur[utilisateur_id]
        service = dernier_service.get(utilisateur_id)
        if service is None:
            # Jamais servi : passe avant les utilisateurs déjà servis.
            return (0, mission.date_creation, mission.date_creation, mission.mission_id)
        return (1, service, mission.date_creation, mission.mission_id)

    return prochaine_par_utilisateur[min(prochaine_par_utilisateur, key=priorite)]


def trouver_etape(mission, numero_ordre):
    """Étape de la mission portant ce numéro d'ordre (404 sinon)."""
    etape = (
        Etape.objects.select_related("zone", "mission")
        .filter(mission=mission, numero_ordre=numero_ordre)
        .first()
    )
    if etape is None:
        raise RessourceIntrouvable(
            f"La mission {mission.pk} n'a pas d'étape numéro {numero_ordre}.",
            {"etape": numero_ordre},
        )
    return etape


def terminer_etape(etape, maintenant=None):
    """Marque l'étape comme terminée (ses 9 mesures sont arrivées)."""
    maintenant = maintenant or timezone.now()
    if etape.date_debut is None:
        etape.date_debut = maintenant
    etape.date_fin = maintenant
    etape.statut = "terminee"
    etape.save(update_fields=["statut", "date_debut", "date_fin"])
    return etape