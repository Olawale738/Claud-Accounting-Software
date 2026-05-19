from django.contrib import admin
from django.urls import path, include
from django.contrib.auth import views as auth_views

urlpatterns = [
    path('finreports/', include('finreports.urls')),
    path('admin/',      admin.site.urls),
    # Django built-in auth — login/logout handled in finreports.urls
]
