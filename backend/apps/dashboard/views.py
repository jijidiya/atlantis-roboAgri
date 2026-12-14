"""Vue du tableau de bord : agrégats en lecture seule."""
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.filtres import lire_entier

from . import services
from .serializers import SyntheseSerializer


class SyntheseView(APIView):
    """GET /dashboard/synthese/?jours=7 : chiffres et courbes des rapports."""

    permission_classes = [IsAuthenticated]
    serializer_class = SyntheseSerializer

    def get(self, request):
        donnees = services.synthese(
            request.user, jours=lire_entier(request.query_params, "jours")
        )
        return Response(SyntheseSerializer(donnees).data)
