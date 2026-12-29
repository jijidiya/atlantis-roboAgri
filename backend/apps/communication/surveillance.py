"""Surveillance automatique du silence du robot (architecture §4.4).

Un thread d'arrière-plan du serveur Django appelle régulièrement
`detecter_missions_hors_ligne` : pas de tâche planifiée ni de script séparé.
Le thread démarre au premier chargement de l'application, uniquement dans le
processus qui sert les requêtes (pas dans migrate, shell, tests, etc.).
"""
import logging
import os
import sys
import threading

from django.conf import settings
from django.db import close_old_connections

logger = logging.getLogger(__name__)

_thread = None
_verrou = threading.Lock()


def est_processus_serveur():
    """Vrai seulement pour le processus qui répond aux requêtes HTTP."""
    if "pytest" in sys.modules:
        return False
    if os.path.basename(sys.argv[0]) == "manage.py":
        if "runserver" not in sys.argv:
            return False
        # Avec l'auto-rechargement, seul le processus fils (RUN_MAIN=true) sert les requêtes.
        # Avec --noreload, il n'y a pas de processus fils.
        return "--noreload" in sys.argv or os.environ.get("RUN_MAIN") == "true"
    return True


def demarrer():
    """Lance le thread de surveillance s'il n'est pas déjà actif."""
    global _thread
    if not getattr(settings, "DETECTION_HORS_LIGNE_AUTOMATIQUE", True):
        return
    if not est_processus_serveur():
        return
    with _verrou:
        if _thread is not None and _thread.is_alive():
            return
        _thread = threading.Thread(
            target=_boucle, name="detection-robots-hors-ligne", daemon=True
        )
        _thread.start()
        intervalle = getattr(settings, "INTERVALLE_DETECTION_HORS_LIGNE_SECONDES", 10)
        logger.info("Surveillance des missions démarrée (toutes les %d s).", intervalle)


def _boucle():
    intervalle = getattr(settings, "INTERVALLE_DETECTION_HORS_LIGNE_SECONDES", 10)
    arret = threading.Event()
    while not arret.wait(intervalle):
        # Connexion propre à ce thread : on la ferme entre deux passages.
        close_old_connections()
        try:
            executer_cycle()
        finally:
            close_old_connections()


def executer_cycle():
    """Un passage de détection ; une erreur est journalisée sans arrêter la boucle."""
    from . import traitement

    try:
        missions = traitement.detecter_missions_hors_ligne()
        if missions:
            identifiants = ", ".join(str(m.mission_id) for m in missions)
            logger.info(
                "%d mission(s) mise(s) à jour (robot hors ligne) : %s.",
                len(missions),
                identifiants,
            )
    except Exception:
        logger.exception("Échec de la détection des robots hors ligne.")
