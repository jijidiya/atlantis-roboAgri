"""Vues de l'API incidents : consultation et mise à jour partielle."""
from rest_framework import mixins, viewsets
from rest_framework.permissions import IsAuthenticated

from apps.core.filtres import lire_date, lire_entier
from apps.core.pagination import PaginationStandard

from . import services
from .serializers import IncidentSerializer


class IncidentViewSet(
    mixins.UpdateModelMixin,
    viewsets.ReadOnlyModelViewSet,
):
    """Consultation des incidents et modification de leur statut."""

    serializer_class = IncidentSerializer
    pagination_class = PaginationStandard
    permission_classes = [IsAuthenticated]

    # Autorise GET et PATCH uniquement.
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        p = self.request.query_params
        qs = services.lister_incidents(
            mission=lire_entier(p, "mission"),
            type_incident=p.get("type_incident"),
            du=lire_date(p, "du"),
            au=lire_date(p, "au", fin=True),
        )
        # Restriction par rôle : un proprietaire ne voit que les incidents de ses parcelles.
        if self.request.user.role != "administrateur":
            qs = qs.filter(mission__parcelle__utilisateur=self.request.user)
        return qs
