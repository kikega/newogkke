"""
URL configuration for ogkke project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

from administracion import views as administracion_views
from administracion.views import legal as legal_views

urlpatterns = [
    path("", administracion_views.home, name='home'),
    path("dojo/<slug:slug>/", administracion_views.DojoPortalView.as_view(), name="dojo_portal_public"),
    path("aviso-legal/", legal_views.AvisoLegalView.as_view(), name="aviso_legal"),
    path("politica-de-privacidad/", legal_views.PoliticaPrivacidadView.as_view(), name="politica_privacidad"),
    path("politica-de-cookies/", legal_views.PoliticaCookiesView.as_view(), name="politica_cookies"),
    path("contacto/", legal_views.ContactoView.as_view(), name="contacto"),
    path("internal/tls-check/", administracion_views.tls_domain_check, name="tls_domain_check"),
    path("usuarios/", include("usuarios.urls")),
    path("administracion/", include("administracion.urls")),
    path("campeonatos/", include("campeonatos.urls")),
    path('admin/', admin.site.urls),
]+ static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
