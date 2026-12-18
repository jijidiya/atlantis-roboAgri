"""Forme de la réponse `/dashboard/synthese/` (lecture seule, pas de modèle).

Les moyennes d'humidité sont des textes, comme les autres décimaux de l'API
(README §8.6).
"""
from rest_framework import serializers


class PeriodeSerializer(serializers.Serializer):
    jours = serializers.IntegerField()
    du = serializers.DateTimeField()
    au = serializers.DateTimeField()


class ActiviteJourSerializer(serializers.Serializer):
    date = serializers.DateField()
    libelle = serializers.CharField()
    terminees = serializers.IntegerField()
    autres = serializers.IntegerField()


class MissionsAgregeesSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    terminees = serializers.IntegerField()
    taux_achevement = serializers.IntegerField()
    activite = ActiviteJourSerializer(many=True)


class PointCourbeSerializer(serializers.Serializer):
    zone_id = serializers.IntegerField()
    moyenne = serializers.CharField(allow_null=True)


class HeureCourbeSerializer(serializers.Serializer):
    heure = serializers.DateTimeField()
    libelle = serializers.CharField()
    zones = PointCourbeSerializer(many=True)


class HumiditeSerializer(serializers.Serializer):
    moyenne = serializers.CharField(allow_null=True)
    courbe = HeureCourbeSerializer(many=True)


class RecommandationsSerializer(serializers.Serializer):
    total = serializers.IntegerField()


class ZoneSyntheseSerializer(serializers.Serializer):
    zone_id = serializers.IntegerField()
    nom = serializers.CharField()
    humidite_moyenne = serializers.CharField(allow_null=True)
    recommandations = serializers.IntegerField()
    missions = serializers.IntegerField()
    etat = serializers.CharField()


class SyntheseSerializer(serializers.Serializer):
    periode = PeriodeSerializer()
    missions = MissionsAgregeesSerializer()
    humidite = HumiditeSerializer()
    recommandations = RecommandationsSerializer()
    zones = ZoneSyntheseSerializer(many=True)
