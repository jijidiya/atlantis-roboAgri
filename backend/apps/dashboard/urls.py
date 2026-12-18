from django.urls import path

from .views import SyntheseView

urlpatterns = [
    path("dashboard/synthese/", SyntheseView.as_view(), name="dashboard-synthese"),
]
