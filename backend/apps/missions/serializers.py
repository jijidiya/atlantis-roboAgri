"""Sérialiseurs de l'application « missions » : conversion modèle <-> JSON."""
from django.db import transaction
from rest_framework import serializers

from apps.core.exceptions import AccesRefuse

from .models import Etape, Mission


class EtapeSerializer(serializers.ModelSerializer):
    # Le numero_ordre >= 1 : on l'applique ici pour renvoyer
    # une erreur 400 lisible plutôt qu'une erreur de base de données (500).
    numero_ordre = serializers.IntegerField(min_value=1)

    class Meta:
        model = Etape
        fields = ["etape_id", "numero_ordre", "zone", "statut", "date_debut", "date_fin"]
        # Le statut et les dates sont gérés par le système, pas par le frontend.
        read_only_fields = ["etape_id", "statut", "date_debut", "date_fin"]


class MissionSerializer(serializers.ModelSerializer):
    etapes = EtapeSerializer(many=True)

    class Meta:
        model = Mission
        fields = [
            "mission_id", "statut", "date_creation", "date_debut", "date_fin",
            "utilisateur", "parcelle", "etapes",
        ]
        read_only_fields = ["mission_id", "statut", "date_creation", "date_debut", "date_fin"]
        extra_kwargs = {
            # Le front n'a pas à fournir utilisateur : perform_create le force
            # à self.request.user pour les non-administrateurs.
            "utilisateur": {"required": False, "allow_null": True},
        }

    def validate_etapes(self, etapes):
        """RG5 : au moins une étape, et des numéros d'ordre sans doublon."""
        if not etapes:
            raise serializers.ValidationError("Une mission doit comporter au moins une étape.")
        ordres = [etape["numero_ordre"] for etape in etapes]
        if len(ordres) != len(set(ordres)):
            raise serializers.ValidationError("Deux étapes ont le même numero_ordre.")
        return etapes

    def validate(self, donnees):
        """Contrôle de propriété de la parcelle, puis RG5.

        Un propriétaire ne peut créer une mission que sur ses parcelles ;
        un administrateur peut cibler n'importe quelle parcelle.
        La base ne peut pas contrôler ces règles (elles croisent deux tables).
        """
        parcelle = donnees["parcelle"]
        utilisateur = self.context["request"].user
        if (
            utilisateur.role != "administrateur"
            and parcelle.utilisateur_id != utilisateur.pk
        ):
            raise AccesRefuse("Cette parcelle n'appartient pas à l'utilisateur connecté.")

        for etape in donnees["etapes"]:
            if etape["zone"].parcelle_id != parcelle.pk:
                raise serializers.ValidationError(
                    f"La zone {etape['zone'].pk} n'appartient pas à la parcelle {parcelle.pk}."
                )
        return donnees

    @transaction.atomic
    def create(self, donnees):
        """Crée la mission et ses étapes ensemble : si une étape échoue, rien n'est créé."""
        etapes = donnees.pop("etapes")
        # Si utilisateur est absent (null), on garde la valeur par défaut du modèle
        # s'il y en a une ; sinon perform_create l'écrasera avec self.request.user.
        mission = Mission.objects.create(**donnees)
        Etape.objects.bulk_create(Etape(mission=mission, **etape) for etape in etapes)
        return mission