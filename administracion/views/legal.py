"""
Vistas públicas de cumplimiento legal (LSSI-CE, RGPD y LOPDGDD):
- Aviso Legal (declaración expresa de ausencia de actividad económica).
- Política de Privacidad (sin tratamiento posterior ni almacenamiento de datos de contacto).
- Política de Cookies (inventario exacto y control granular de bloqueo/desactivación).
- Formulario público de Contacto / Solicitud de Información con consentimiento explícito.
"""
import logging

from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views import View
from django.views.generic import TemplateView

from administracion.forms import ContactoForm
from administracion.models import Alumno, Dojo
from administracion.utils import enviar_correo_html

logger = logging.getLogger(__name__)


COOKIES_INVENTARIO = [
    {
        "nombre": "csrftoken",
        "categoria": "Técnica / Estrictamente necesaria",
        "titularidad": "Propia (Django)",
        "finalidad": "Proteger los formularios frente a ataques de falsificación de peticiones entre sitios (CSRF).",
        "duracion": "1 año",
        "desactivable": False,
    },
    {
        "nombre": "sessionid",
        "categoria": "Técnica / Estrictamente necesaria",
        "titularidad": "Propia (Django)",
        "finalidad": "Mantener la sesión iniciada de usuarios registrados (alumnos, instructores, staff y jueces de tatami).",
        "duracion": "2 semanas o al cerrar sesión",
        "desactivable": False,
    },
    {
        "nombre": "ogkke_cookie_consent",
        "categoria": "Técnica / Gestión de consentimiento (localStorage)",
        "titularidad": "Propia",
        "finalidad": "Recordar la elección del usuario sobre la aceptación, rechazo o configuración de cookies.",
        "duracion": "12 meses",
        "desactivable": False,
    },
    {
        "nombre": "color-scheme",
        "categoria": "Preferencias de interfaz (localStorage)",
        "titularidad": "Propia",
        "finalidad": "Guardar la preferencia visual elegida por el usuario (tema claro, oscuro o automático del sistema).",
        "duracion": "Persistente hasta revocación o limpieza del navegador",
        "desactivable": True,
    },
    {
        "nombre": "ogkke_table_page_size",
        "categoria": "Preferencias de interfaz (sessionStorage)",
        "titularidad": "Propia",
        "finalidad": "Recordar temporalmente el número de filas por página seleccionado en los listados durante la sesión.",
        "duracion": "Sesión del navegador",
        "desactivable": True,
    },
]


def _legal_base_context(request):
    """Contexto común para todas las páginas legales y el formulario de contacto."""
    titular_email = (
        getattr(settings, "EMAIL_FROM", None)
        or getattr(settings, "EMAIL_HOST_USER", None)
        or "ogkke@egalvez.es"
    )
    return {
        "titular_nombre": "Okinawa Goju-Ryu Karate-Do Kyokai España (OGKKE)",
        "titular_email": titular_email,
        "dominio_actual": request.get_host(),
        "cookies_inventario": COOKIES_INVENTARIO,
    }


class AvisoLegalView(TemplateView):
    """Página pública de Aviso Legal (Art. 10 LSSI-CE)."""

    template_name = "administracion/legal/aviso_legal.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(_legal_base_context(self.request))
        return context


class PoliticaPrivacidadView(TemplateView):
    """Página pública de Política de Privacidad (RGPD y LOPDGDD)."""

    template_name = "administracion/legal/politica_privacidad.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(_legal_base_context(self.request))
        return context


class PoliticaCookiesView(TemplateView):
    """Página pública de Política de Cookies (Art. 22.2 LSSI-CE, RGPD y Guía AEPD)."""

    template_name = "administracion/legal/politica_cookies.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(_legal_base_context(self.request))
        return context


class ContactoView(View):
    """
    Formulario público de contacto y solicitud de información.
    - Exige consentimiento explícito mediante checkbox obligatorio (validado en cliente y servidor).
    - No persiste datos personales en base de datos; únicamente remite la consulta por correo
      al destinatario correspondiente (Dojo o OGKKE) para poder contestar al interesado.
    """

    template_name = "administracion/legal/contacto.html"

    def _resolve_target_dojo(self, request):
        dojo = getattr(request, "current_dojo", None)
        if dojo is not None:
            return dojo
        slug = (request.GET.get("dojo") or request.POST.get("dojo_slug") or "").strip()
        if slug:
            return Dojo.objects.filter(slug=slug, sitio_activo=True).first()
        return None

    def _resolve_recipients(self, dojo):
        if dojo is not None:
            if dojo.email_contacto:
                return [dojo.email_contacto]
            instructor = (
                Alumno.objects.select_related("usuario")
                .filter(dojo=dojo, instructor=True)
                .first()
            )
            if instructor and instructor.usuario and instructor.usuario.email:
                return [instructor.usuario.email]

        staff_emails = list(getattr(settings, "EMAIL_DEFAULT_STAFF", []) or [])
        if staff_emails:
            return staff_emails
        fallback = getattr(settings, "EMAIL_FROM", None) or getattr(settings, "EMAIL_HOST_USER", None)
        return [fallback] if fallback else []

    def get(self, request):
        dojo = self._resolve_target_dojo(request)
        form = ContactoForm()
        context = _legal_base_context(request)
        context.update({
            "form": form,
            "dojo_destino": dojo,
        })
        return render(request, self.template_name, context)

    def post(self, request):
        dojo = self._resolve_target_dojo(request)
        form = ContactoForm(request.POST)

        if form.is_valid():
            # Si el campo honeypot fue rellenado por un bot, respondemos silenciosamente sin enviar correo
            if form.cleaned_data.get("website"):
                logger.info("Envío de formulario de contacto descartado por honeypot.")
                messages.success(
                    request,
                    "Tu solicitud de información ha sido enviada correctamente.",
                )
                return self._redirect_self(dojo)

            destinatarios = self._resolve_recipients(dojo)
            nombre = form.cleaned_data["nombre"].strip()
            email_remitente = form.cleaned_data["email"].strip()
            asunto_usuario = form.cleaned_data["asunto"].strip()
            mensaje_usuario = form.cleaned_data["mensaje"].strip()

            prefijo = f"[Contacto Dojo {dojo.nombre}]" if dojo else "[Contacto Web OGKKE]"
            asunto_correo = f"{prefijo} {asunto_usuario}"

            enviado, detalle = enviar_correo_html(
                asunto=asunto_correo,
                template_name_html="administracion/emails/contacto_consulta.html",
                template_name_texto="administracion/emails/contacto_consulta.txt",
                contexto={
                    "nombre": nombre,
                    "email_remitente": email_remitente,
                    "asunto": asunto_usuario,
                    "mensaje": mensaje_usuario,
                    "dojo": dojo,
                    "dominio": request.get_host(),
                },
                destinatarios=destinatarios,
            )

            if enviado:
                messages.success(
                    request,
                    "Tu consulta se ha enviado correctamente. Tus datos no han sido almacenados en ninguna base de datos y solo se utilizarán para responderte.",
                )
                return self._redirect_self(dojo)

            logger.error("Error enviando consulta de contacto: %s", detalle)
            messages.error(
                request,
                "No se pudo enviar tu consulta en este momento. Por favor, inténtalo de nuevo más tarde o escribe directamente al correo de contacto.",
            )

        context = _legal_base_context(request)
        context.update({
            "form": form,
            "dojo_destino": dojo,
        })
        return render(request, self.template_name, context, status=400 if not form.is_valid() else 200)

    def _redirect_self(self, dojo):
        url = reverse("contacto")
        if dojo and dojo.slug:
            return redirect(f"{url}?dojo={dojo.slug}")
        return redirect(url)
