"""Sérialiseurs de l'API d'authentification."""
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError

from rest_framework import serializers
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer

from apps.core.exceptions import NonAuthentifie


class ConnexionSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False)
    nom_utilisateur = serializers.EmailField(required=False)
    mot_de_passe = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, donnees):
        email = donnees.get("email") or donnees.get("nom_utilisateur")
        if not email:
            raise serializers.ValidationError({"email": "L'adresse e-mail est obligatoire."})
        donnees["email"] = email
        return donnees


class RafraichissementSerializer(serializers.Serializer):
    rafraichissement = serializers.CharField()

    def validate(self, donnees):
        serializer = TokenRefreshSerializer(data={"refresh": donnees["rafraichissement"]})
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError:
            raise NonAuthentifie("Jeton de rafraîchissement invalide ou expiré.")
        resultat = serializer.validated_data
        return {
            "acces": resultat["access"],
            "rafraichissement": resultat.get("refresh", donnees["rafraichissement"]),
        }


class UtilisateurConnecteSerializer(serializers.Serializer):
    id = serializers.IntegerField(source="utilisateur_id")
    email = serializers.EmailField()
    nom = serializers.CharField()
    prenom = serializers.CharField()
    role = serializers.CharField()


class ProfilModificationSerializer(serializers.ModelSerializer):
    """Modification du profil par l'utilisateur lui-même."""

    class Meta:
        from django.contrib.auth import get_user_model
        model = get_user_model()
        fields = ["prenom", "nom", "email"]

    def validate_email(self, valeur):
        qs = self.Meta.model.objects.filter(email=valeur)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Cette adresse e-mail est déjà utilisée.")
        return valeur


class ChangementMotDePasseSerializer(serializers.Serializer):
    """Validation du changement de mot de passe."""

    ancien_mot_de_passe = serializers.CharField(
        write_only=True,
        trim_whitespace=False
    )

    nouveau_mot_de_passe = serializers.CharField(
        write_only=True,
        trim_whitespace=False
    )

    def validate(self, donnees):
        utilisateur = self.context["request"].user

        if not utilisateur.check_password(donnees["ancien_mot_de_passe"]):
            raise serializers.ValidationError({
                "ancien_mot_de_passe": "L'ancien mot de passe est incorrect."
            })

        try:
            validate_password(
                donnees["nouveau_mot_de_passe"],
                user=utilisateur
            )
        except DjangoValidationError as erreur:
            raise serializers.ValidationError({
                "nouveau_mot_de_passe": erreur.messages
            })

        return donnees