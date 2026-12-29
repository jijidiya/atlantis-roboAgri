from django.urls import path

from .views import (
    ChangementMotDePasseAPIView,
    ConnexionAPIView,
    RafraichissementAPIView,
    MoiAPIView,
)

urlpatterns = [
    path(
        "connexion/",
        ConnexionAPIView.as_view(),
        name="auth-connexion"
    ),
    path(
        "rafraichir/",
        RafraichissementAPIView.as_view(),
        name="auth-rafraichir"
    ),
    path(
        "moi/",
        MoiAPIView.as_view(),
        name="auth-moi"
    ),
    path(
        "mot-de-passe/",
        ChangementMotDePasseAPIView.as_view(),
        name="auth-mot-de-passe"
    ),
]