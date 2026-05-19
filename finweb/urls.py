from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView

urlpatterns = [
    # Redirect root "/" to the app so users don't hit a 404 on landing
    path("", RedirectView.as_view(url="/finreports/", permanent=False)),
    path("finreports/", include("finreports.urls")),
    path("admin/", admin.site.urls),
]
