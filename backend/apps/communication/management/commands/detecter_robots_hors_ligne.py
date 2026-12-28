"""Commande : détecte les robots hors ligne et passe les missions à `non_confirmee`.

Règle du silence (architecture §4.4) : à lancer périodiquement (tâche
planifiée plus tard, ou à la main en attendant).
"""
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.communication import traitement


class Command(BaseCommand):
    help = (
        "Passe en non_confirmee les missions en_cours sans message du robot "
        "depuis le délai de silence, et signale un incident perte_communication."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--delai",
            type=int,
            default=None,
            help="Délai de silence en secondes (défaut : DELAI_SILENCE_MISSION_SECONDES, 30 s).",
        )

    def handle(self, *args, **options):
        missions = traitement.detecter_missions_hors_ligne(
            maintenant=timezone.now(), delai_secondes=options["delai"]
        )
        if not missions:
            self.stdout.write("Aucune mission à passer à non_confirmee.")
            return
        identifiants = ", ".join(str(m.mission_id) for m in missions)
        self.stdout.write(
            self.style.SUCCESS(
                f"{len(missions)} mission(s) passée(s) à non_confirmee : {identifiants}."
            )
        )
