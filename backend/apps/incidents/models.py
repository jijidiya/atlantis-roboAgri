"""Modèles de l'application incidents."""
from django.db import models
from django.utils import timezone


class Incident(models.Model):
    """Problème détecté pendant une mission."""

    TYPES = [
        ("obstacle", "Obstacle"),
        ("capteur_defaillant", "Capteur défaillant"),
        ("perte_communication", "Perte de communication"),
        ("mesure_invalide", "Mesure invalide"),
    ]

    GRAVITES = [
        ("faible", "Faible"),
        ("moyenne", "Moyenne"),
        ("elevee", "Élevée"),
        ("critique", "Critique"),
    ]

    incident_id = models.AutoField(primary_key=True)

    type_incident = models.CharField(
        max_length=30,
        choices=TYPES
    )

    date_incident = models.DateTimeField(default=timezone.now)

    mission = models.ForeignKey(
        "missions.Mission",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="incidents",
    )

    traite = models.BooleanField(default=False)

    gravite = models.CharField(
        max_length=10,
        choices=GRAVITES,
        default="moyenne",
    )

    class Meta:
        db_table = "incident"
        ordering = ["-date_incident"]

    def __str__(self):
        return f"Incident {self.incident_id} ({self.type_incident})"