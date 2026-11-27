"""
Vistas relacionadas con la gestión de entradas en el Tablón de anuncios de cada dojo
"""

# Django
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import TemplateView, UpdateView, DeleteView
from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages
from django.http import JsonResponse
from django.urls import reverse_lazy
from django.template.loader import render_to_string
from django.core.exceptions import PermissionDenied

# App administracion
from administracion.models import Alumno, Cursillo, Dojo, Tablon, obtener_tablon_intercalado
from administracion.permissions import (
    InstructorOrStaffRequiredMixin,
    obtener_alumno_instructor,
    obtener_dojo_usuario,
    usuario_es_instructor_o_staff,
)

# Formularios
from administracion.forms import TablonNuevoForm, TablonEditForm

# Utilidades
from administracion.utils import enviar_correo_html, validar_cadena, is_ajax
from administracion.views.inscripciones_eventos import (
    enriquecer_eventos_con_inscripcion,
    sincronizar_opciones_evento,
)

class TablonView(InstructorOrStaffRequiredMixin, TemplateView):
    """
    Creación de información en el tablón de anuncios de cada dojo
    """
    template_name = 'administracion/home-tablon.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        dojo_alumno = obtener_dojo_usuario(user)
        es_instructor = obtener_alumno_instructor(user) is not None
        es_global = usuario_es_instructor_o_staff(user)

        dojo_param = self.request.GET.get('dojo')
        current_dojo = getattr(self.request, 'current_dojo', None)
        if not es_global and dojo_alumno is not None:
            # Los alumnos regulares solo pueden ver el tablón de su propio Dojo
            dojo = dojo_alumno
            tablon_particulares_qs = Tablon.objects.for_dojo(dojo_alumno)
        elif dojo_param and dojo_param.isdigit():
            dojo = get_object_or_404(Dojo, pk=int(dojo_param))
            tablon_particulares_qs = Tablon.objects.for_dojo(dojo)
        elif current_dojo is not None:
            dojo = current_dojo
            tablon_particulares_qs = Tablon.objects.for_dojo(current_dojo)
        elif dojo_alumno is not None:
            dojo = dojo_alumno
            tablon_particulares_qs = Tablon.objects.for_dojo(dojo_alumno)
        else:
            dojo = None
            tablon_particulares_qs = (
                Tablon.objects.select_related('dojo').all()
                if (user.is_staff or user.is_superuser)
                else Tablon.objects.none()
            )

        tablon_intercalado = obtener_tablon_intercalado(tablon_particulares_qs)
        enriquecer_eventos_con_inscripcion(tablon_intercalado, user)

        puede_gestionar = bool(
            user.is_staff
            or user.is_superuser
            or (es_instructor and dojo is not None and dojo_alumno == dojo)
            or (es_instructor and dojo is None)
        )

        context["dojo_usuario"] = dojo
        context["tablon"] = tablon_intercalado
        context["tablon_particulares"] = tablon_particulares_qs
        context["usuario_es_instructor"] = es_instructor
        context["puede_gestionar_tablon"] = puede_gestionar
        context["form"] = TablonNuevoForm()

        return context

    def post(self, request, **kwargs):
        """
        Procesa el formulario para la creación de una notificación el el Tablon de un dojo
        """

        # Obtenemos los datos del formulario
        form = TablonNuevoForm(request.POST, request.FILES)

        if form.is_valid():
            try:
                dojo_id = request.POST.get('dojo')
                fecha = form.cleaned_data['fecha']
                tipo = form.cleaned_data['tipo']
                titulo = form.cleaned_data['titulo']
                descripcion = form.cleaned_data['descripcion']
                lugar = form.cleaned_data['lugar']
                informacion = form.cleaned_data.get('informacion')

                # Obtener el Dojo
                dojo = get_object_or_404(Dojo, pk=dojo_id)

                # Verificar autorización:
                # Solo administradores o el instructor de ese dojo pueden publicar
                if not (request.user.is_staff or request.user.is_superuser):
                    try:
                        alumno = Alumno.objects.get(usuario=request.user)
                        if not (alumno.instructor and alumno.dojo == dojo):
                            raise PermissionDenied("No tienes permiso para publicar en este tablón de anuncios.")
                    except Alumno.DoesNotExist:
                        raise PermissionDenied("No tienes permiso para publicar en este tablón de anuncios.")

                # Creamos la nueva notificación
                admite_inscripcion = bool(form.cleaned_data.get('admite_inscripcion'))
                nuevo_tablon = Tablon.objects.create(
                    dojo = dojo,
                    fecha = fecha,
                    tipo = tipo,
                    titulo = titulo,
                    descripcion = descripcion,
                    lugar = lugar,
                    informacion = informacion,
                    admite_inscripcion = admite_inscripcion,
                    fecha_limite_inscripcion = form.cleaned_data.get('fecha_limite_inscripcion') if admite_inscripcion else None,
                    aforo_maximo = form.cleaned_data.get('aforo_maximo') if admite_inscripcion else None,
                    max_acompanantes = (form.cleaned_data.get('max_acompanantes') or 0) if admite_inscripcion else 0,
                    requiere_opcion = bool(form.cleaned_data.get('requiere_opcion')) if admite_inscripcion else False,
                    precio_por_persona = form.cleaned_data.get('precio_por_persona') if admite_inscripcion else None,
                )
                if admite_inscripcion:
                    sincronizar_opciones_evento(nuevo_tablon, request.POST, request=request)

                messages.success(self.request, "¡Notificación creada exitosamente!")
                next_url = request.POST.get('next')
                if next_url and next_url.startswith('/'):
                    return redirect(next_url)
                return redirect(f"{reverse_lazy('administracion:tablon')}?dojo={dojo.id}")
            except PermissionDenied as pe:
                raise pe
            except Exception as e:
                messages.error(self.request, f"Ocurrió un error al crear la notificación: {e}")
        else:
            messages.error(self.request, f'Ocurrió un error al crear la notificación: {form.errors}')

        return redirect('administracion:tablon')


class TablonEditarView(LoginRequiredMixin, UpdateView):
    """
        Editamos el contenido de una entrada en el Tablón de anuncios de l dojo
    """

    model = Tablon
    form_class = TablonEditForm
    template_name = 'administracion/home-tablon.html'
    success_url = reverse_lazy("administracion:tablon")

    def get_success_url(self):
        next_url = self.request.POST.get('next')
        if next_url and next_url.startswith('/'):
            return next_url
        if self.object and self.object.dojo_id:
            return f"{reverse_lazy('administracion:tablon')}?dojo={self.object.dojo_id}"
        return str(self.success_url)

    def dispatch(self, request, *args, **kwargs):
        self.object = self.get_object()
        
        # Verificar autorización:
        if not (request.user.is_staff or request.user.is_superuser):
            try:
                alumno = Alumno.objects.get(usuario=request.user)
                if not (alumno.instructor and alumno.dojo == self.object.dojo):
                    raise PermissionDenied("No tienes permiso para editar este anuncio.")
            except Alumno.DoesNotExist:
                raise PermissionDenied("No tienes permiso para editar este anuncio.")
                
        return super().dispatch(request, *args, **kwargs)

    # Sobrescribimos el método GET
    def get(self, request, *args, **kwargs):
        # Si la petición es AJAX, no devolvemos la página completa.
        if is_ajax(request):
            # Obtenemos el objeto que se está editando (UpdateView lo hace por nosotros)
            self.object = self.get_object()
            form = self.get_form()
            context = {
                'form': form,
                'tablon': self.object,
                'opciones_evento': list(self.object.opciones_evento.filter(activa=True).order_by('orden', 'id')),
            }
            
            # Renderizamos solo el formulario parcial y lo devolvemos en un JSON
            html_form = render_to_string(
                'administracion/modales/modal_tablon_edit_form.html',
                context,
                request=request
            )
            return JsonResponse({'html_form': html_form})
        else:
            # Si no es AJAX, dejamos que UpdateView haga su trabajo normal
            return super().get(request, *args, **kwargs)
        
    # Sobrescribimos el método que se llama cuando el formulario es válido
    def form_valid(self, form):
        # Guardamos el objeto
        self.object = form.save()
        sincronizar_opciones_evento(self.object, self.request.POST, request=self.request)
        
        if is_ajax(self.request):
            # Si es AJAX, devolvemos un JSON indicando que todo fue bien
            return JsonResponse({'success': True, 'message': 'Anuncio actualizado correctamente.'})
        else:
            # Si no, hacemos la redirección normal
            return super().form_valid(form)
        
    # Sobrescribimos el método que se llama cuando el formulario tiene errores
    def form_invalid(self, form):
        if is_ajax(self.request):
            # Si es AJAX, renderizamos de nuevo el formulario con los errores
            # y lo devolvemos en un JSON para que el cliente lo muestre.
            obj = self.get_object()
            context = {
                'form': form,
                'tablon': obj,
                'opciones_evento': list(obj.opciones_evento.filter(activa=True).order_by('orden', 'id')),
            }
            html_form = render_to_string(
                'administracion/modales/modal_tablon_edit_form.html',
                context,
                request=self.request
            )
            return JsonResponse({'success': False, 'html_form': html_form}, status=400)
        else:
            # Si no, dejamos que se renderice la página con los errores del formulario
            return super().form_invalid(form)

 
class TablonEliminarView(LoginRequiredMixin, DeleteView):
    """
    Eliminación de un tablón de anuncios
    """
    model = Tablon
    # URL a la que se redirigirá después de una eliminación exitosa.
    # Usamos reverse_lazy para que la URL se resuelva cuando sea necesario.
    success_url = reverse_lazy('administracion:tablon')

    def get_success_url(self):
        next_url = self.request.POST.get('next')
        if next_url and next_url.startswith('/'):
            return next_url
        if self.object and self.object.dojo_id:
            return f"{reverse_lazy('administracion:tablon')}?dojo={self.object.dojo_id}"
        return str(self.success_url)

    def dispatch(self, request, *args, **kwargs):
        self.object = self.get_object()
        
        # Verificar autorización:
        if not (request.user.is_staff or request.user.is_superuser):
            try:
                alumno = Alumno.objects.get(usuario=request.user)
                if not (alumno.instructor and alumno.dojo == self.object.dojo):
                    raise PermissionDenied("No tienes permiso para eliminar este anuncio.")
            except Alumno.DoesNotExist:
                raise PermissionDenied("No tienes permiso para eliminar este anuncio.")
                
        return super().dispatch(request, *args, **kwargs)
 