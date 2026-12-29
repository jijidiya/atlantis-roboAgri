"""Vues de l'API d'authentification : connexion, rafraîchissement, utilisateur courant."""
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .serializers import (
    ChangementMotDePasseSerializer,
    ConnexionSerializer,
    ProfilModificationSerializer,
    RafraichissementSerializer,
    UtilisateurConnecteSerializer,
)


class ConnexionAPIView(APIView):
    """POST /auth/connexion/ -> jetons d'accès et de rafraîchissement."""

    serializer_class = ConnexionSerializer
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        entree = ConnexionSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        utilisateur, acces, rafraichissement = services.connecter(
            request, entree.validated_data["email"], entree.validated_data["mot_de_passe"]
        )
        return Response(
            {
                "acces": acces,
                "rafraichissement": rafraichissement,
                "utilisateur": UtilisateurConnecteSerializer(utilisateur).data,
            },
            status=status.HTTP_200_OK,
        )


class RafraichissementAPIView(APIView):
    """POST /auth/rafraichir/ -> nouveau jeton d'accès."""

    serializer_class = RafraichissementSerializer
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        entree = RafraichissementSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        return Response(entree.validated_data, status=status.HTTP_200_OK)


class MoiAPIView(APIView):
    """GET/PATCH /auth/moi/ : consulter ou modifier le profil courant."""

    serializer_class = UtilisateurConnecteSerializer
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UtilisateurConnecteSerializer(request.user).data)

    def patch(self, request):
        serializer = ProfilModificationSerializer(
            request.user, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UtilisateurConnecteSerializer(request.user).data)


class ChangementMotDePasseAPIView(APIView):
    """POST /auth/mot-de-passe/ : changer le mot de passe."""

    serializer_class = ChangementMotDePasseSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangementMotDePasseSerializer(
            data=request.data,
            context={"request": request}
        )
        serializer.is_valid(raise_exception=True)

        request.user.set_password(
            serializer.validated_data["nouveau_mot_de_passe"]
        )
        request.user.save()

        return Response(
            {"message": "Mot de passe modifié avec succès."},
            status=status.HTTP_200_OK
        )