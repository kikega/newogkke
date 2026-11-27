"""
Vistas y servicios para la gestión de inscripciones a eventos (comidas, convivencias,
entrenamientos con opciones de menú, acompañantes, control de aforo y pagos)
tanto en el Tablón de cada Dojo (Tablon) como en Actividades generales (Actividad).
"""

# Python
import csv
import logging

# Django
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, ProtectedError, Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.loader import render_to_string
from django.urls import reverse
from django.views import View
from django.views.generic import TemplateView

# App administracion
from administracion.models import (
    Actividad,
    Alumno,
    AlumnoColor,
    Dojo,
    EventoAsistente,
    EventoInscripcion,
    EventoOpcion,
    Tablon,
)
from administracion.permissions import (
    es_usuario_juez_efimero,
    obtener_alumno_instructor,
    obtener_dojo_usuario,
    obtener_perfiles_alumno,
    usuario_es_staff_asociacion,
)
from administracion.utils import enviar_correo_html, is_ajax

logger = logging.getLogger(__name__)


def obtener_evento_o_404(tipo, pk, lock=False):
    """
    Resuelve un evento (Tablon o Actividad) a partir de su tipo slug y pk.
    Si lock=True, adquiere bloqueo de fila (select_for_update) dentro de una transacción.
    """
    if tipo == 'tablon':
        qs = Tablon.objects.select_related('dojo')
    elif tipo == 'actividad':
        qs = Actividad.objects.all()
    else:
        raise Http404("Tipo de evento no válido.")

    if lock:
        qs = qs.select_for_update()

    return get_object_or_404(qs, pk=pk)


def usuario_puede_gestionar_evento(user, evento):
    """
    Determina si el usuario puede ver el listado completo de inscritos (incluidas alergias),
    añadir altas manuales, marcar pagos y exportar CSV.
    - Staff/Superuser: cualquier evento (Tablon o Actividad).
    - Instructor titular activo: solo anuncios de Tablon de su propio Dojo.
    """
    if not user or not user.is_authenticated or evento is None:
        return False
    if usuario_es_staff_asociacion(user):
        return True
    if not getattr(evento, 'es_actividad_general', False):
        inst = obtener_alumno_instructor(user)
        return bool(inst and inst.dojo_id == evento.dojo_id)
    return False


def usuario_puede_inscribirse_en_evento(user, evento):
    """
    Determina si un usuario autenticado tiene permiso para inscribirse en el evento.
    - Jueces efímeros de tatami: nunca.
    - Tablon (local de Dojo): Staff/Superuser o miembros del mismo Dojo.
    - Actividad (general OGKKE): cualquier usuario autenticado miembro de la asociación.
    """
    if not user or not user.is_authenticated or evento is None:
        return False
    if es_usuario_juez_efimero(user):
        return False
    if usuario_es_staff_asociacion(user):
        return True
    if not getattr(evento, 'es_actividad_general', False):
        dojo_user = obtener_dojo_usuario(user)
        return bool(dojo_user and dojo_user.pk == evento.dojo_id)
    return True


def obtener_nombre_usuario(user):
    """Devuelve el nombre legible del usuario (desde Alumno/AlumnoColor o Usuario)."""
    if not user or not user.is_authenticated:
        return ""
    alumno_dan, alumno_color = obtener_perfiles_alumno(user)
    if alumno_dan:
        return f"{alumno_dan.nombre} {alumno_dan.apellidos}".strip()
    if alumno_color:
        return f"{alumno_color.nombre} {alumno_color.apellidos}".strip()
    full_name = user.get_full_name().strip()
    return full_name or str(user.email)


def sincronizar_opciones_evento(evento, post_data, request=None):
    """
    Sincroniza las opciones configurables (ej. Menú Carne, Menú Pescado) recibidas
    en el POST al crear o editar un Tablon o una Actividad.
    Si una opción eliminada ya fue elegida por asistentes, la desactiva (activa=False)
    en lugar de fallar por ProtectedError.
    """
    if not evento.admite_inscripcion:
        return

    ids = post_data.getlist('opcion_id')
    nombres = post_data.getlist('opcion_nombre')
    descripciones = post_data.getlist('opcion_descripcion')

    # Si el formulario no envió campos de opciones en absoluto (p. ej. creación rápida legacy), no tocamos nada
    if not nombres and not ids:
        return

    fk_kwargs = {'actividad': evento} if evento.es_actividad_general else {'tablon': evento}
    existentes = {opt.id: opt for opt in evento.opciones_evento.all()}
    conservadas_ids = set()

    total_filas = len(nombres)
    for idx in range(total_filas):
        nombre = (nombres[idx] or "").strip()
        if not nombre:
            continue
        desc = (descripciones[idx] if idx < len(descripciones) else "") or ""
        desc = desc.strip()
        raw_id = ids[idx] if idx < len(ids) else ""

        if raw_id and raw_id.isdigit() and int(raw_id) in existentes:
            opt = existentes[int(raw_id)]
            opt.nombre = nombre[:120]
            opt.descripcion = desc[:250]
            opt.orden = idx + 1
            opt.activa = True
            opt.save(update_fields=['nombre', 'descripcion', 'orden', 'activa'])
            conservadas_ids.add(opt.id)
        else:
            opt = EventoOpcion.objects.create(
                nombre=nombre[:120],
                descripcion=desc[:250],
                orden=idx + 1,
                activa=True,
                **fk_kwargs,
            )
            conservadas_ids.add(opt.id)

    desactivadas = []
    for opt_id, opt in existentes.items():
        if opt_id not in conservadas_ids:
            try:
                opt.delete()
            except ProtectedError:
                if opt.activa:
                    opt.activa = False
                    opt.save(update_fields=['activa'])
                    desactivadas.append(opt.nombre)

    if desactivadas and request is not None:
        messages.warning(
            request,
            "Algunas opciones ya estaban elegidas por asistentes y se han desactivado en lugar de borrarse: "
            + ", ".join(desactivadas),
        )


def enriquecer_eventos_con_inscripcion(eventos, user):
    """
    Adjunta en bloque (sin consultas N+1) la información de inscripción a una lista
    de objetos Tablon y/o Actividad para renderizar tarjetas del Tablón o Actividades.
    """
    eventos_list = list(eventos)
    if not eventos_list:
        return eventos_list

    tablon_ids = [ev.id for ev in eventos_list if not getattr(ev, 'es_actividad_general', False) and ev.admite_inscripcion]
    actividad_ids = [ev.id for ev in eventos_list if getattr(ev, 'es_actividad_general', False) and ev.admite_inscripcion]

    # 1. Opciones activas por evento
    opciones_tablon = {}
    if tablon_ids:
        for opt in EventoOpcion.objects.filter(tablon_id__in=tablon_ids, activa=True).order_by('orden', 'id'):
            opciones_tablon.setdefault(opt.tablon_id, []).append(opt)

    opciones_actividad = {}
    if actividad_ids:
        for opt in EventoOpcion.objects.filter(actividad_id__in=actividad_ids, activa=True).order_by('orden', 'id'):
            opciones_actividad.setdefault(opt.actividad_id, []).append(opt)

    # 2. Totales de asistentes confirmados por evento
    totales_tablon = {}
    if tablon_ids:
        rows = (
            EventoAsistente.objects.filter(
                inscripcion__tablon_id__in=tablon_ids,
                inscripcion__estado=EventoInscripcion.ESTADO_CONFIRMADA,
            )
            .values('inscripcion__tablon_id')
            .annotate(total=Count('id'))
        )
        totales_tablon = {r['inscripcion__tablon_id']: r['total'] for r in rows}

    totales_actividad = {}
    if actividad_ids:
        rows = (
            EventoAsistente.objects.filter(
                inscripcion__actividad_id__in=actividad_ids,
                inscripcion__estado=EventoInscripcion.ESTADO_CONFIRMADA,
            )
            .values('inscripcion__actividad_id')
            .annotate(total=Count('id'))
        )
        totales_actividad = {r['inscripcion__actividad_id']: r['total'] for r in rows}

    # 3. Inscripción propia del usuario autenticado
    mis_tablon = {}
    mis_actividad = {}
    if user and user.is_authenticated:
        if tablon_ids:
            qs = (
                EventoInscripcion.objects.filter(
                    tablon_id__in=tablon_ids,
                    usuario=user,
                    estado=EventoInscripcion.ESTADO_CONFIRMADA,
                )
                .prefetch_related('asistentes__opcion')
            )
            mis_tablon = {ins.tablon_id: ins for ins in qs}
        if actividad_ids:
            qs = (
                EventoInscripcion.objects.filter(
                    actividad_id__in=actividad_ids,
                    usuario=user,
                    estado=EventoInscripcion.ESTADO_CONFIRMADA,
                )
                .prefetch_related('asistentes__opcion')
            )
            mis_actividad = {ins.actividad_id: ins for ins in qs}

    # Precalcular permisos del usuario una sola vez
    es_staff = usuario_es_staff_asociacion(user)
    es_juez = es_usuario_juez_efimero(user)
    inst = obtener_alumno_instructor(user) if (user and user.is_authenticated) else None
    dojo_user = obtener_dojo_usuario(user) if (user and user.is_authenticated) else None

    for ev in eventos_list:
        es_general = getattr(ev, 'es_actividad_general', False)
        if not ev.admite_inscripcion:
            ev.opciones_activas_list = []
            ev.total_confirmados = 0
            ev.plazas_restantes = None
            ev.mi_inscripcion = None
            ev.puede_inscribirse_usuario = False
            ev.puede_gestionar_inscripciones = False
            continue

        if es_general:
            ev.opciones_activas_list = opciones_actividad.get(ev.id, [])
            ev.total_confirmados = totales_actividad.get(ev.id, 0)
            ev.mi_inscripcion = mis_actividad.get(ev.id)
            ev.puede_gestionar_inscripciones = es_staff
            ev.puede_inscribirse_usuario = bool(user and user.is_authenticated and not es_juez)
        else:
            ev.opciones_activas_list = opciones_tablon.get(ev.id, [])
            ev.total_confirmados = totales_tablon.get(ev.id, 0)
            ev.mi_inscripcion = mis_tablon.get(ev.id)
            ev.puede_gestionar_inscripciones = bool(es_staff or (inst and inst.dojo_id == ev.dojo_id))
            ev.puede_inscribirse_usuario = bool(
                user
                and user.is_authenticated
                and not es_juez
                and (es_staff or (dojo_user and dojo_user.pk == ev.dojo_id))
            )

        ev.plazas_restantes = (
            max(0, ev.aforo_maximo - ev.total_confirmados)
            if ev.aforo_maximo is not None
            else None
        )

    return eventos_list


def _enviar_email_confirmacion(evento, inscripcion, es_actualizacion=False):
    """
    Envía un correo de confirmación al usuario con el resumen de sus asistentes y opciones.
    Nunca interrumpe el flujo si el servidor SMTP no está disponible.
    """
    destinatario = inscripcion.usuario.email if (inscripcion.usuario and inscripcion.usuario.email) else None
    if not destinatario:
        return
    try:
        asistentes = list(inscripcion.asistentes.select_related('opcion').all())
        accion_txt = "Actualización de inscripción" if es_actualizacion else "Confirmación de inscripción"
        asunto = f"OGKKE · {accion_txt}: {evento.titulo}"
        contexto = {
            'evento': evento,
            'inscripcion': inscripcion,
            'asistentes': asistentes,
            'es_actualizacion': es_actualizacion,
        }
        enviar_correo_html(
            asunto=asunto,
            template_name_html='administracion/emails/confirmacion_inscripcion_evento.html',
            template_name_texto='administracion/emails/confirmacion_inscripcion_evento.txt',
            contexto=contexto,
            destinatarios=[destinatario],
        )
    except Exception as exc:
        logger.warning("No se pudo enviar correo de confirmación de evento %s: %s", evento.id, exc)


def _parsear_asistentes_post(post_data, evento, opciones_validas_map, nombre_titular_default=""):
    """
    Valida y extrae la lista de asistentes del POST (titular + acompañantes).
    Devuelve (asistentes_limpios, errores).
    """
    errores = []
    nombres = post_data.getlist('asistente_nombre')
    opciones_ids = post_data.getlist('asistente_opcion')
    alergias_list = post_data.getlist('asistente_alergias')

    try:
        num_personas = int(post_data.get('num_personas', len(nombres) or 1))
    except (TypeError, ValueError):
        num_personas = 1

    max_personas = 1 + (evento.max_acompanantes or 0)
    if num_personas < 1:
        errores.append("Debe inscribirse al menos 1 persona.")
    elif num_personas > max_personas:
        errores.append(f"El máximo permitido por usuario es de {max_personas} persona(s).")

    tiene_opciones = bool(opciones_validas_map)
    asistentes = []
    for idx in range(min(num_personas, max_personas)):
        es_titular = idx == 0
        raw_nombre = (nombres[idx] if idx < len(nombres) else "").strip()
        if not raw_nombre:
            if es_titular and nombre_titular_default:
                raw_nombre = nombre_titular_default
            elif not es_titular:
                raw_nombre = f"Acompañante {idx}"
            else:
                errores.append("Debes indicar el nombre del titular.")
                continue

        raw_opcion_id = (opciones_ids[idx] if idx < len(opciones_ids) else "").strip()
        opcion_obj = None
        if raw_opcion_id:
            if raw_opcion_id.isdigit() and int(raw_opcion_id) in opciones_validas_map:
                opcion_obj = opciones_validas_map[int(raw_opcion_id)]
            else:
                errores.append(f"La opción seleccionada para {raw_nombre} no es válida.")
        elif evento.requiere_opcion and tiene_opciones:
            errores.append(f"Debes seleccionar una opción para {raw_nombre}.")

        alergia = (alergias_list[idx] if idx < len(alergias_list) else "").strip()[:250]

        asistentes.append({
            'es_titular': es_titular,
            'nombre': raw_nombre[:120],
            'opcion': opcion_obj,
            'alergias': alergia,
            'orden': idx + 1,
        })

    if not asistentes and not errores:
        errores.append("Debes indicar al menos un asistente.")

    return asistentes, errores


class EventoInscribirseView(LoginRequiredMixin, View):
    """
    Modal AJAX (GET) y guardado atómico (POST) de la inscripción de un usuario
    a un evento del Tablón del Dojo o a una Actividad general de OGKKE.
    """

    def _construir_contexto_modal(self, request, evento, inscripcion=None, errores=None, asistentes_form=None, comentarios_val=None):
        opciones_activas = list(evento.opciones_evento.filter(activa=True).order_by('orden', 'id'))
        # Incluir también opciones desactivadas que ya tuviera elegidas el usuario
        opciones_disponibles = list(opciones_activas)
        if inscripcion:
            ids_activas = {o.id for o in opciones_activas}
            for asis in inscripcion.asistentes.select_related('opcion').all():
                if asis.opcion and asis.opcion.id not in ids_activas:
                    opciones_disponibles.append(asis.opcion)
                    ids_activas.add(asis.opcion.id)

        nombre_default = obtener_nombre_usuario(request.user)
        if asistentes_form is None:
            if inscripcion and inscripcion.estado == EventoInscripcion.ESTADO_CONFIRMADA:
                asistentes_form = [
                    {
                        'es_titular': a.es_titular,
                        'nombre': a.nombre,
                        'opcion_id': a.opcion_id or '',
                        'alergias': a.alergias,
                    }
                    for a in inscripcion.asistentes.all()
                ]
            if not asistentes_form:
                asistentes_form = [
                    {
                        'es_titular': True,
                        'nombre': nombre_default,
                        'opcion_id': '',
                        'alergias': '',
                    }
                ]

        max_personas = 1 + (evento.max_acompanantes or 0)
        return {
            'evento': evento,
            'inscripcion': inscripcion if (inscripcion and inscripcion.estado == EventoInscripcion.ESTADO_CONFIRMADA) else None,
            'opciones': opciones_disponibles,
            'asistentes_form': asistentes_form,
            'num_personas_actual': len(asistentes_form),
            'rango_personas': range(1, max_personas + 1),
            'max_personas': max_personas,
            'comentarios_val': comentarios_val if comentarios_val is not None else (inscripcion.comentarios if inscripcion else ""),
            'errores': errores or [],
            'nombre_default': nombre_default,
            'next_url': request.GET.get('next') or request.POST.get('next') or request.META.get('HTTP_REFERER', '/'),
        }

    def get(self, request, tipo, pk):
        evento = obtener_evento_o_404(tipo, pk)
        if not evento.admite_inscripcion:
            raise Http404("Este evento no admite inscripciones.")
        if not usuario_puede_inscribirse_en_evento(request.user, evento):
            raise PermissionDenied("No tienes permiso para inscribirte en este evento.")

        fk_filter = {'actividad': evento} if evento.es_actividad_general else {'tablon': evento}
        inscripcion = (
            EventoInscripcion.objects.filter(usuario=request.user, **fk_filter)
            .prefetch_related('asistentes__opcion')
            .first()
        )
        context = self._construir_contexto_modal(request, evento, inscripcion=inscripcion)
        html_form = render_to_string(
            'administracion/modales/modal_evento_inscripcion_form.html',
            context,
            request=request,
        )
        if is_ajax(request):
            return JsonResponse({'html_form': html_form})
        return HttpResponse(html_form)

    def post(self, request, tipo, pk):
        evento_check = obtener_evento_o_404(tipo, pk)
        if not evento_check.admite_inscripcion:
            raise Http404("Este evento no admite inscripciones.")
        if not usuario_puede_inscribirse_en_evento(request.user, evento_check):
            raise PermissionDenied("No tienes permiso para inscribirte en este evento.")

        with transaction.atomic():
            # Bloqueo a nivel de fila sobre el evento para evitar overbooking por concurrencia
            evento = obtener_evento_o_404(tipo, pk, lock=True)
            fk_filter = {'actividad': evento} if evento.es_actividad_general else {'tablon': evento}

            inscripcion = (
                EventoInscripcion.objects.filter(usuario=request.user, **fk_filter)
                .prefetch_related('asistentes')
                .first()
            )
            era_confirmada = bool(inscripcion and inscripcion.estado == EventoInscripcion.ESTADO_CONFIRMADA)

            errores = []
            if not evento.inscripcion_abierta:
                errores.append("El plazo de inscripción para este evento ya está cerrado.")

            # Opciones válidas: activas + las que ya tuviera asignadas el propio usuario
            opciones_map = {
                opt.id: opt
                for opt in evento.opciones_evento.filter(activa=True)
            }
            if inscripcion:
                for asis in inscripcion.asistentes.select_related('opcion').all():
                    if asis.opcion_id and asis.opcion_id not in opciones_map:
                        opciones_map[asis.opcion_id] = asis.opcion

            nombre_default = obtener_nombre_usuario(request.user)
            asistentes_limpios, errores_asistentes = _parsear_asistentes_post(
                request.POST,
                evento,
                opciones_map,
                nombre_titular_default=nombre_default,
            )
            errores.extend(errores_asistentes)

            # Control de aforo máximo (descontando las plazas que ya ocupaba este usuario)
            if not errores and evento.aforo_maximo is not None:
                ocupadas_otros_qs = EventoAsistente.objects.filter(
                    inscripcion__estado=EventoInscripcion.ESTADO_CONFIRMADA,
                    **({f'inscripcion__{tipo}': evento}),
                )
                if inscripcion:
                    ocupadas_otros_qs = ocupadas_otros_qs.exclude(inscripcion=inscripcion)
                ocupadas_otros = ocupadas_otros_qs.count()
                plazas_libres = max(0, evento.aforo_maximo - ocupadas_otros)
                if len(asistentes_limpios) > plazas_libres:
                    errores.append(
                        f"No hay suficientes plazas disponibles (quedan {plazas_libres} plaza(s) libre(s))."
                    )

            comentarios = (request.POST.get('comentarios') or "").strip()[:1000]

            if errores:
                asistentes_form = [
                    {
                        'es_titular': a['es_titular'],
                        'nombre': a['nombre'],
                        'opcion_id': a['opcion'].id if a['opcion'] else '',
                        'alergias': a['alergias'],
                    }
                    for a in asistentes_limpios
                ] or None
                context = self._construir_contexto_modal(
                    request,
                    evento,
                    inscripcion=inscripcion,
                    errores=errores,
                    asistentes_form=asistentes_form,
                    comentarios_val=comentarios,
                )
                if is_ajax(request):
                    html_form = render_to_string(
                        'administracion/modales/modal_evento_inscripcion_form.html',
                        context,
                        request=request,
                    )
                    return JsonResponse({'success': False, 'html_form': html_form}, status=400)
                for err in errores:
                    messages.error(request, err)
                next_url = request.POST.get('next')
                return redirect(next_url if (next_url and next_url.startswith('/')) else 'administracion:tablon')

            alumno_dan, alumno_color = obtener_perfiles_alumno(request.user)
            dojo_origen = obtener_dojo_usuario(request.user) or getattr(evento, 'dojo', None)
            titular_nombre = asistentes_limpios[0]['nombre'] if asistentes_limpios else nombre_default

            if inscripcion is None:
                inscripcion = EventoInscripcion.objects.create(
                    usuario=request.user,
                    alumno=alumno_dan,
                    alumno_color=alumno_color,
                    dojo_origen=dojo_origen,
                    nombre_contacto=titular_nombre,
                    estado=EventoInscripcion.ESTADO_CONFIRMADA,
                    comentarios=comentarios,
                    creada_manualmente=False,
                    **fk_filter,
                )
            else:
                inscripcion.alumno = alumno_dan
                inscripcion.alumno_color = alumno_color
                inscripcion.dojo_origen = dojo_origen
                inscripcion.nombre_contacto = titular_nombre
                inscripcion.estado = EventoInscripcion.ESTADO_CONFIRMADA
                inscripcion.comentarios = comentarios
                inscripcion.save(update_fields=[
                    'alumno', 'alumno_color', 'dojo_origen', 'nombre_contacto',
                    'estado', 'comentarios', 'actualizado_en',
                ])
                inscripcion.asistentes.all().delete()

            EventoAsistente.objects.bulk_create([
                EventoAsistente(
                    inscripcion=inscripcion,
                    es_titular=item['es_titular'],
                    nombre=item['nombre'],
                    opcion=item['opcion'],
                    alergias=item['alergias'],
                    orden=item['orden'],
                )
                for item in asistentes_limpios
            ])

        _enviar_email_confirmacion(evento, inscripcion, es_actualizacion=era_confirmada)

        msg = (
            f"¡Inscripción actualizada correctamente ({len(asistentes_limpios)} plaza(s))!"
            if era_confirmada
            else f"¡Te has apuntado correctamente ({len(asistentes_limpios)} plaza(s))!"
        )
        messages.success(request, msg)

        if is_ajax(request):
            return JsonResponse({'success': True, 'message': msg})
        next_url = request.POST.get('next')
        if next_url and next_url.startswith('/'):
            return redirect(next_url)
        return redirect('administracion:tablon')


class EventoCancelarInscripcionView(LoginRequiredMixin, View):
    """Permite al usuario cancelar su propia inscripción mientras el plazo esté abierto."""

    def post(self, request, tipo, pk):
        evento = obtener_evento_o_404(tipo, pk)
        if not evento.admite_inscripcion:
            raise Http404("Este evento no admite inscripciones.")
        if not evento.inscripcion_abierta:
            messages.error(request, "El plazo de inscripción ya está cerrado; contacta con el organizador para cancelar.")
        else:
            fk_filter = {'actividad': evento} if evento.es_actividad_general else {'tablon': evento}
            inscripcion = EventoInscripcion.objects.filter(
                usuario=request.user,
                estado=EventoInscripcion.ESTADO_CONFIRMADA,
                **fk_filter,
            ).first()
            if inscripcion:
                inscripcion.estado = EventoInscripcion.ESTADO_CANCELADA
                inscripcion.save(update_fields=['estado', 'actualizado_en'])
                messages.success(request, "Tu inscripción ha sido cancelada correctamente.")

        if is_ajax(request):
            return JsonResponse({'success': True})
        next_url = request.POST.get('next')
        if next_url and next_url.startswith('/'):
            return redirect(next_url)
        return redirect('administracion:tablon')


class EventoInscritosView(LoginRequiredMixin, TemplateView):
    """
    Panel de gestión de inscritos para Instructores (Tablón de su Dojo) y Staff (todos).
    Muestra resumen por opción/menú, alertas de alergias, control de pagos, alta manual y CSV.
    """
    template_name = 'administracion/evento_inscritos.html'

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.tipo = kwargs['tipo']
        self.evento = obtener_evento_o_404(self.tipo, kwargs['pk'])
        if not usuario_puede_gestionar_evento(request.user, self.evento):
            raise PermissionDenied("No tienes permiso para gestionar las inscripciones de este evento.")
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        evento = self.evento
        fk_filter = {'actividad': evento} if evento.es_actividad_general else {'tablon': evento}

        inscripciones = list(
            EventoInscripcion.objects.filter(estado=EventoInscripcion.ESTADO_CONFIRMADA, **fk_filter)
            .select_related('usuario', 'dojo_origen')
            .prefetch_related('asistentes__opcion')
            .order_by('creado_en')
        )

        opciones_todas = list(evento.opciones_evento.all().order_by('orden', 'id'))
        conteo_opciones = {opt.id: 0 for opt in opciones_todas}
        sin_opcion_total = 0
        alergias_list = []
        total_asistentes = 0
        total_pagadas = 0
        asistentes_pagados = 0

        for ins in inscripciones:
            asistentes = list(ins.asistentes.all())
            ins.asistentes_list = asistentes
            num = len(asistentes)
            total_asistentes += num
            if ins.pagado:
                total_pagadas += 1
                asistentes_pagados += num
            for asis in asistentes:
                if asis.opcion_id:
                    conteo_opciones[asis.opcion_id] = conteo_opciones.get(asis.opcion_id, 0) + 1
                else:
                    sin_opcion_total += 1
                if asis.alergias:
                    alergias_list.append({
                        'nombre': asis.nombre,
                        'alergias': asis.alergias,
                        'opcion': asis.opcion.nombre if asis.opcion else 'Sin opción',
                        'titular': ins.nombre_contacto,
                    })

        resumen_opciones = [
            {
                'id': opt.id,
                'nombre': opt.nombre,
                'descripcion': opt.descripcion,
                'activa': opt.activa,
                'total': conteo_opciones.get(opt.id, 0),
            }
            for opt in opciones_todas
            if opt.activa or conteo_opciones.get(opt.id, 0) > 0
        ]

        importe_total_evento = (
            evento.precio_por_persona * total_asistentes
            if evento.precio_por_persona is not None
            else None
        )
        importe_recaudado = (
            evento.precio_por_persona * asistentes_pagados
            if evento.precio_por_persona is not None
            else None
        )

        # Alumnos disponibles para inscripción manual (excluyendo los ya inscritos confirmados)
        inscritos_usuario_ids = {ins.usuario_id for ins in inscripciones if ins.usuario_id}
        inscritos_alumno_ids = {ins.alumno_id for ins in inscripciones if ins.alumno_id}
        inscritos_alumno_color_ids = {ins.alumno_color_id for ins in inscripciones if ins.alumno_color_id}

        alumnos_dan_qs = Alumno.objects.filter(activo=True).select_related('dojo')
        alumnos_color_qs = AlumnoColor.objects.filter(activo=True).select_related('dojo', 'grado_actual')

        if not evento.es_actividad_general:
            alumnos_dan_qs = alumnos_dan_qs.filter(dojo=evento.dojo).order_by('apellidos', 'nombre')
            alumnos_color_qs = alumnos_color_qs.filter(dojo=evento.dojo).order_by('apellidos', 'nombre')
        else:
            alumnos_dan_qs = alumnos_dan_qs.order_by('dojo__nombre', 'apellidos', 'nombre')
            alumnos_color_qs = alumnos_color_qs.order_by('dojo__nombre', 'apellidos', 'nombre')

        if inscritos_alumno_ids:
            alumnos_dan_qs = alumnos_dan_qs.exclude(id__in=inscritos_alumno_ids)
        if inscritos_alumno_color_ids:
            alumnos_color_qs = alumnos_color_qs.exclude(id__in=inscritos_alumno_color_ids)
        if inscritos_usuario_ids:
            alumnos_dan_qs = alumnos_dan_qs.exclude(usuario_id__in=inscritos_usuario_ids)
            alumnos_color_qs = alumnos_color_qs.exclude(usuario_id__in=inscritos_usuario_ids)

        context.update({
            'evento': evento,
            'tipo': self.tipo,
            'inscripciones': inscripciones,
            'total_inscripciones': len(inscripciones),
            'total_asistentes': total_asistentes,
            'total_pagadas': total_pagadas,
            'total_pendientes': len(inscripciones) - total_pagadas,
            'resumen_opciones': resumen_opciones,
            'sin_opcion_total': sin_opcion_total,
            'alergias_list': alergias_list,
            'importe_total_evento': importe_total_evento,
            'importe_recaudado': importe_recaudado,
            'opciones_activas': [o for o in opciones_todas if o.activa],
            'dojos': Dojo.objects.all().order_by('nombre') if evento.es_actividad_general else [],
            'max_personas': max(1, 1 + (evento.max_acompanantes or 0)),
            'alumnos_dan_disponibles': list(alumnos_dan_qs),
            'alumnos_color_disponibles': list(alumnos_color_qs),
        })
        return context


class EventoInscripcionManualView(LoginRequiredMixin, View):
    """
    Permite al Instructor del Dojo o Staff dar de alta manualmente una inscripción
    seleccionando un alumno del Dojo (DAN o Color no inscrito aún) o un invitado externo.
    """

    def post(self, request, tipo, pk):
        evento_check = obtener_evento_o_404(tipo, pk)
        if not usuario_puede_gestionar_evento(request.user, evento_check):
            raise PermissionDenied("No tienes permiso para añadir inscripciones manuales en este evento.")

        redirect_url = reverse('administracion:evento_inscritos', kwargs={'tipo': tipo, 'pk': pk})

        with transaction.atomic():
            evento = obtener_evento_o_404(tipo, pk, lock=True)
            fk_filter = {'actividad': evento} if evento.es_actividad_general else {'tablon': evento}
            opciones_map = {opt.id: opt for opt in evento.opciones_evento.filter(activa=True)}

            alumno_dan_obj = None
            alumno_color_obj = None
            usuario_vinculado = None
            dojo_origen = None
            nombre_titular_resuelto = (request.POST.get('nombre_contacto') or "").strip()
            errores = []

            selector = (request.POST.get('alumno_selector') or "").strip()
            if selector and selector != 'externo':
                if selector.startswith('dan:') and selector[4:].isdigit():
                    qs_dan = Alumno.objects.select_related('dojo', 'usuario').filter(
                        pk=int(selector[4:]), activo=True
                    )
                    if not evento.es_actividad_general:
                        qs_dan = qs_dan.filter(dojo=evento.dojo)
                    alumno_dan_obj = qs_dan.first()
                    if not alumno_dan_obj:
                        errores.append("El alumno seleccionado no pertenece a este Dojo o no está activo.")
                    else:
                        nombre_titular_resuelto = f"{alumno_dan_obj.nombre} {alumno_dan_obj.apellidos}".strip()
                        dojo_origen = alumno_dan_obj.dojo
                        usuario_vinculado = alumno_dan_obj.usuario
                elif selector.startswith('color:') and selector[6:].isdigit():
                    qs_color = AlumnoColor.objects.select_related('dojo', 'usuario').filter(
                        pk=int(selector[6:]), activo=True
                    )
                    if not evento.es_actividad_general:
                        qs_color = qs_color.filter(dojo=evento.dojo)
                    alumno_color_obj = qs_color.first()
                    if not alumno_color_obj:
                        errores.append("El alumno seleccionado no pertenece a este Dojo o no está activo.")
                    else:
                        nombre_titular_resuelto = f"{alumno_color_obj.nombre} {alumno_color_obj.apellidos}".strip()
                        dojo_origen = alumno_color_obj.dojo
                        usuario_vinculado = alumno_color_obj.usuario
                else:
                    errores.append("Selección de alumno no válida.")

            # Verificar que el alumno seleccionado no esté ya inscrito (confirmado) en este evento
            if not errores and (alumno_dan_obj or alumno_color_obj):
                dup_q = Q()
                if alumno_dan_obj:
                    dup_q |= Q(alumno=alumno_dan_obj)
                if alumno_color_obj:
                    dup_q |= Q(alumno_color=alumno_color_obj)
                if usuario_vinculado:
                    dup_q |= Q(usuario=usuario_vinculado)
                if EventoInscripcion.objects.filter(
                    dup_q,
                    estado=EventoInscripcion.ESTADO_CONFIRMADA,
                    **fk_filter,
                ).exists():
                    errores.append(f"{nombre_titular_resuelto} ya está inscrito en este evento.")

            asistentes_limpios, errores_asistentes = _parsear_asistentes_post(
                request.POST,
                evento,
                opciones_map,
                nombre_titular_default=nombre_titular_resuelto,
            )
            errores.extend(errores_asistentes)

            # Si se seleccionó un alumno de la ficha, garantizar que el titular lleve su nombre oficial
            if not errores and (alumno_dan_obj or alumno_color_obj) and asistentes_limpios:
                asistentes_limpios[0]['nombre'] = nombre_titular_resuelto[:120]

            if not errores and evento.aforo_maximo is not None:
                ocupadas = EventoAsistente.objects.filter(
                    inscripcion__estado=EventoInscripcion.ESTADO_CONFIRMADA,
                    **({f'inscripcion__{tipo}': evento}),
                ).count()
                plazas_libres = max(0, evento.aforo_maximo - ocupadas)
                if len(asistentes_limpios) > plazas_libres:
                    errores.append(
                        f"No hay suficientes plazas disponibles (quedan {plazas_libres} plaza(s) libre(s))."
                    )

            if errores:
                for err in errores:
                    messages.error(request, err)
                return redirect(redirect_url)

            if dojo_origen is None:
                if not evento.es_actividad_general:
                    dojo_origen = evento.dojo
                else:
                    dojo_id = request.POST.get('dojo_origen')
                    if dojo_id and dojo_id.isdigit():
                        dojo_origen = Dojo.objects.filter(pk=int(dojo_id)).first()

            titular_nombre = (
                nombre_titular_resuelto
                or asistentes_limpios[0]['nombre']
            )[:120]
            comentarios = (request.POST.get('comentarios') or "").strip()[:1000]
            pagado = request.POST.get('pagado') in ('on', 'true', '1')

            # Si el usuario vinculado ya tenía una inscripción previa CANCELADA, la reactivamos
            inscripcion_previa = None
            if usuario_vinculado:
                inscripcion_previa = EventoInscripcion.objects.filter(
                    usuario=usuario_vinculado,
                    **fk_filter,
                ).first()

            if inscripcion_previa is not None:
                inscripcion = inscripcion_previa
                inscripcion.alumno = alumno_dan_obj
                inscripcion.alumno_color = alumno_color_obj
                inscripcion.dojo_origen = dojo_origen
                inscripcion.nombre_contacto = titular_nombre
                inscripcion.estado = EventoInscripcion.ESTADO_CONFIRMADA
                inscripcion.pagado = pagado
                inscripcion.comentarios = comentarios
                inscripcion.creada_manualmente = True
                inscripcion.save(update_fields=[
                    'alumno', 'alumno_color', 'dojo_origen', 'nombre_contacto',
                    'estado', 'pagado', 'comentarios', 'creada_manualmente', 'actualizado_en',
                ])
                inscripcion.asistentes.all().delete()
            else:
                inscripcion = EventoInscripcion.objects.create(
                    usuario=usuario_vinculado,
                    alumno=alumno_dan_obj,
                    alumno_color=alumno_color_obj,
                    dojo_origen=dojo_origen,
                    nombre_contacto=titular_nombre,
                    estado=EventoInscripcion.ESTADO_CONFIRMADA,
                    pagado=pagado,
                    comentarios=comentarios,
                    creada_manualmente=True,
                    **fk_filter,
                )

            EventoAsistente.objects.bulk_create([
                EventoAsistente(
                    inscripcion=inscripcion,
                    es_titular=item['es_titular'],
                    nombre=item['nombre'],
                    opcion=item['opcion'],
                    alergias=item['alergias'],
                    orden=item['orden'],
                )
                for item in asistentes_limpios
            ])

        messages.success(request, f"Inscripción manual de {titular_nombre} añadida ({len(asistentes_limpios)} plaza(s)).")
        return redirect(redirect_url)


class EventoTogglePagadoView(LoginRequiredMixin, View):
    """Alterna el estado de pago de una inscripción desde el panel de gestión."""

    def post(self, request, inscripcion_id):
        inscripcion = get_object_or_404(
            EventoInscripcion.objects.select_related('tablon__dojo', 'actividad'),
            pk=inscripcion_id,
        )
        evento = inscripcion.evento
        if not usuario_puede_gestionar_evento(request.user, evento):
            raise PermissionDenied("No tienes permiso para modificar pagos en este evento.")

        inscripcion.pagado = not inscripcion.pagado
        inscripcion.save(update_fields=['pagado', 'actualizado_en'])

        if is_ajax(request):
            return JsonResponse({'success': True, 'pagado': inscripcion.pagado})
        return redirect(reverse('administracion:evento_inscritos', kwargs={
            'tipo': evento.evento_tipo_slug,
            'pk': evento.id,
        }))


class EventoEliminarInscripcionView(LoginRequiredMixin, View):
    """Permite al gestor dar de baja/cancelar una inscripción desde el panel de inscritos."""

    def post(self, request, inscripcion_id):
        inscripcion = get_object_or_404(
            EventoInscripcion.objects.select_related('tablon__dojo', 'actividad'),
            pk=inscripcion_id,
        )
        evento = inscripcion.evento
        if not usuario_puede_gestionar_evento(request.user, evento):
            raise PermissionDenied("No tienes permiso para cancelar inscripciones en este evento.")

        nombre = inscripcion.nombre_contacto or "la inscripción"
        inscripcion.estado = EventoInscripcion.ESTADO_CANCELADA
        inscripcion.save(update_fields=['estado', 'actualizado_en'])
        messages.success(request, f"Inscripción de {nombre} cancelada correctamente.")

        return redirect(reverse('administracion:evento_inscritos', kwargs={
            'tipo': evento.evento_tipo_slug,
            'pk': evento.id,
        }))


class EventoInscritosCSVView(LoginRequiredMixin, View):
    """
    Exporta a CSV (UTF-8 con BOM para compatibilidad directa con Excel)
    el listado de asistentes confirmados, sus opciones de menú y alergias.
    """

    def get(self, request, tipo, pk):
        evento = obtener_evento_o_404(tipo, pk)
        if not usuario_puede_gestionar_evento(request.user, evento):
            raise PermissionDenied("No tienes permiso para exportar las inscripciones de este evento.")

        fk_filter = {'actividad': evento} if evento.es_actividad_general else {'tablon': evento}
        inscripciones = (
            EventoInscripcion.objects.filter(estado=EventoInscripcion.ESTADO_CONFIRMADA, **fk_filter)
            .select_related('usuario', 'dojo_origen')
            .prefetch_related('asistentes__opcion')
            .order_by('creado_en')
        )

        filename = f"inscritos_{tipo}_{evento.id}.csv"
        response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        response.write('\ufeff')

        writer = csv.writer(response, delimiter=';')
        writer.writerow([
            'Titular / Contacto',
            'Email',
            'Dojo',
            'Asistente',
            'Rol',
            'Opción / Menú',
            'Alergias / Intolerancias',
            'Comentarios',
            'Pagado',
            'Fecha inscripción',
        ])

        for ins in inscripciones:
            email = ins.usuario.email if ins.usuario else ''
            dojo_nombre = ins.dojo_origen.nombre if ins.dojo_origen else ''
            pagado_txt = 'Sí' if ins.pagado else 'No'
            fecha_txt = ins.creado_en.strftime('%d/%m/%Y %H:%M') if ins.creado_en else ''
            for asis in ins.asistentes.all():
                writer.writerow([
                    ins.nombre_contacto,
                    email,
                    dojo_nombre,
                    asis.nombre,
                    'Titular' if asis.es_titular else 'Acompañante',
                    asis.opcion.nombre if asis.opcion else '',
                    asis.alergias,
                    ins.comentarios,
                    pagado_txt,
                    fecha_txt,
                ])

        return response
