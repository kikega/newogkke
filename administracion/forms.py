"""
    Formularios
"""
# Django
from django import forms
from django.core.validators import FileExtensionValidator

# Modelos
from administracion.models import Alumno, AlumnoColor, Cursillo, Dojo, GradoKyu, Tablon, Actividad

class EmailInstructoresForm(forms.Form):
    """
    Formulario para la selección de instructores y envío de comunicado por correo.
    """

    instructores = forms.ModelMultipleChoiceField(
        queryset=Alumno.objects.filter(instructor=True).select_related('usuario', 'dojo'),
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input ogkke-check-input'}),
        label="Destinatarios (Instructores)",
        required=True,
        help_text="Selecciona uno o varios instructores a los que deseas enviar el comunicado."
    )
    asunto = forms.CharField(
        label="Asunto del correo",
        max_length=200,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Ej. Convocatoria próxima reunión técnica',
            'required': True,
        })
    )
    mensaje = forms.CharField(
        label="Mensaje del correo",
        required=True,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 6,
            'placeholder': 'Escribe aquí el contenido del mensaje...',
            'required': True,
        })
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['instructores'].queryset = (
            Alumno.objects.filter(instructor=True)
            .select_related('usuario', 'dojo')
            .order_by('apellidos', 'nombre')
        )
        self.fields['instructores'].label_from_instance = (
            lambda obj: (
                f"{obj.apellidos}, {obj.nombre} · "
                f"{obj.dojo.nombre if obj.dojo else 'Sin dojo'} "
                f"({obj.usuario.email if obj.usuario and obj.usuario.email else 'Sin email'})"
            )
        )

DATETIME_LOCAL_INPUT_FORMATS = ['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M']

INSCRIPCION_FIELDS = [
    'admite_inscripcion',
    'fecha_limite_inscripcion',
    'aforo_maximo',
    'max_acompanantes',
    'requiere_opcion',
    'precio_por_persona',
]

INSCRIPCION_WIDGETS = {
    'admite_inscripcion': forms.CheckboxInput(attrs={'class': 'form-check-input js-toggle-inscripcion'}),
    'fecha_limite_inscripcion': forms.DateTimeInput(
        attrs={'class': 'form-control', 'type': 'datetime-local'},
        format='%Y-%m-%dT%H:%M',
    ),
    'aforo_maximo': forms.NumberInput(attrs={'class': 'form-control', 'min': 1, 'placeholder': 'Sin límite'}),
    'max_acompanantes': forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'max': 20}),
    'requiere_opcion': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    'precio_por_persona': forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'step': '0.01', 'placeholder': 'Ej. 25.00'}),
}


def _configurar_campos_inscripcion_form(form_fields):
    if 'fecha_limite_inscripcion' in form_fields:
        form_fields['fecha_limite_inscripcion'].input_formats = DATETIME_LOCAL_INPUT_FORMATS
    if 'max_acompanantes' in form_fields:
        form_fields['max_acompanantes'].required = False
        form_fields['max_acompanantes'].initial = 0


class ActividadNuevaForm(forms.Form):
    """
    Formulario para la creción de una nueva actividad
    """

    tipo = forms.CharField(
        max_length=50,
        label = "Tipo de actividad",
        widget = forms.TextInput(attrs={"class": "form-control mt-2 mb-3","id": "tipoActividad"}),
        required = True
    )
    titulo = forms.CharField(
        max_length=250,
        label = "Título",
        widget = forms.TextInput(attrs={"class": "form-control mt-2 mb-3",}),
        required = True
    )
    descripcion = forms.CharField(
        label = "Descripción",
        widget = forms.Textarea(attrs={"class": "form-control mt-2 mb-3", "rows": 5}),
        required = False
    )

    fecha = forms.DateField(
        label = "Fecha",
        widget = forms.DateInput(attrs={"class": "form-control mt-2 mb-3", "type": "date"}),
        required = True
    )
    lugar = forms.CharField(
        label="Lugar",
        max_length=100,
        widget=forms.TextInput(attrs={"class": "form-control mt-2 mb-3",}),
        required = True
    )
    ciudad = forms.CharField(
        label="Ciudad",
        max_length=50,
        widget=forms.TextInput(attrs={"class": "form-control mt-2 mb-3",}),
        required = True
    )
    provincia = forms.CharField(
        label="Provincia",
        max_length=50,
        widget=forms.TextInput(attrs={"class": "form-control mt-2 mb-3",}),
        required = False
    )
    pais = forms.CharField(
        label="País",
        max_length=50,
        widget=forms.TextInput(attrs={"class": "form-control mt-2 mb-3",}),
        required = False
    )
    admite_inscripcion = forms.BooleanField(
        label="Habilitar inscripción de asistentes",
        required=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input js-toggle-inscripcion'}),
    )
    fecha_limite_inscripcion = forms.DateTimeField(
        label="Fecha límite de inscripción",
        required=False,
        input_formats=DATETIME_LOCAL_INPUT_FORMATS,
        widget=forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
    )
    aforo_maximo = forms.IntegerField(
        label="Aforo máximo (plazas)",
        required=False,
        min_value=1,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': 1, 'placeholder': 'Sin límite'}),
    )
    max_acompanantes = forms.IntegerField(
        label="Máx. acompañantes por usuario",
        required=False,
        min_value=0,
        max_value=20,
        initial=0,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'max': 20}),
    )
    requiere_opcion = forms.BooleanField(
        label="Obligar a elegir opción por persona (ej. menú)",
        required=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )
    precio_por_persona = forms.DecimalField(
        label="Precio por persona (€)",
        required=False,
        min_value=0,
        max_digits=7,
        decimal_places=2,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'step': '0.01', 'placeholder': 'Ej. 25.00'}),
    )

class ActividadEditForm(forms.ModelForm):
    """Formulario para editar una actividad"""

    class Meta:
        model = Actividad
        fields = ['tipo', 'titulo', 'descripcion', 'lugar', 'ciudad', 'provincia', 'pais', 'fecha'] + INSCRIPCION_FIELDS
        widgets = {
            'tipo': forms.TextInput(attrs={"class": "form-control mt-2 mb-3"}),
            'titulo': forms.TextInput(attrs={"class": "form-control mt-2 mb-3",}),
            'descripcion': forms.Textarea(attrs={"class": "form-control mt-2 mb-3", "rows": 5}),
            'fecha': forms.DateInput(attrs={"class": "form-control mt-2 mb-3", "type": "date"}, format='%Y-%m-%d'),
            'lugar': forms.TextInput(attrs={"class": "form-control mt-2 mb-3",}),
            'ciudad': forms.TextInput(attrs={"class": "form-control mt-2 mb-3",}),
            'provincia': forms.TextInput(attrs={"class": "form-control mt-2 mb-3",}),
            'pais': forms.TextInput(attrs={"class": "form-control mt-2 mb-3",}),
            **INSCRIPCION_WIDGETS,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _configurar_campos_inscripcion_form(self.fields)

    def clean_max_acompanantes(self):
        return self.cleaned_data.get('max_acompanantes') or 0

class TablonNuevoForm(forms.Form):
    """
    Formulario para crear un nuevo anuncio en el tablón
    """

    tipo = forms.CharField(
        max_length=50,
        label = "Tipo de actividad",
        widget = forms.TextInput(attrs={"class": "form-control mt-2 mb-3","id": "tipoActividad"}),
        required = True
    )
    titulo = forms.CharField(
        max_length=250,
        label = "Título",
        widget = forms.TextInput(attrs={"class": "form-control mt-2 mb-3",}),
        required = True
    )
    descripcion = forms.CharField(
        label = "Descripción",
        widget = forms.Textarea(attrs={"class": "form-control mt-2 mb-3", "rows": 5}),
        required = False
    )
    fecha = forms.DateField(
        label = "Fecha",
        widget = forms.DateInput(attrs={"class": "form-control mt-2 mb-3", "type": "date"}),
        required = True
    )
    lugar = forms.CharField(
        label="Lugar",
        max_length=100,
        widget=forms.TextInput(attrs={"class": "form-control mt-2 mb-3",}),
        required = True
    )
    informacion = forms.FileField(
        label="Información (PDF)",
        widget=forms.FileInput(attrs={"class": "form-control mt-2 mb-3", "type": "file", "accept": ".pdf"}),
        validators=[FileExtensionValidator(['pdf'])],
        required = False
    )
    admite_inscripcion = forms.BooleanField(
        label="Habilitar inscripción de asistentes",
        required=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input js-toggle-inscripcion'}),
    )
    fecha_limite_inscripcion = forms.DateTimeField(
        label="Fecha límite de inscripción",
        required=False,
        input_formats=DATETIME_LOCAL_INPUT_FORMATS,
        widget=forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
    )
    aforo_maximo = forms.IntegerField(
        label="Aforo máximo (plazas)",
        required=False,
        min_value=1,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': 1, 'placeholder': 'Sin límite'}),
    )
    max_acompanantes = forms.IntegerField(
        label="Máx. acompañantes por usuario",
        required=False,
        min_value=0,
        max_value=20,
        initial=0,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'max': 20}),
    )
    requiere_opcion = forms.BooleanField(
        label="Obligar a elegir opción por persona (ej. menú)",
        required=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )
    precio_por_persona = forms.DecimalField(
        label="Precio por persona (€)",
        required=False,
        min_value=0,
        max_digits=7,
        decimal_places=2,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'step': '0.01', 'placeholder': 'Ej. 25.00'}),
    )


class TablonEditForm(forms.ModelForm):
    """Formulario para editar un anuncio en el tablón de anuncios de un dojo"""

    class Meta:
        model = Tablon
        fields = ['tipo', 'titulo', 'descripcion', 'fecha', 'lugar', 'informacion'] + INSCRIPCION_FIELDS
        widgets = {
            'tipo': forms.TextInput(attrs={"class": "form-control mt-2 mb-3",}),
            'titulo': forms.TextInput(attrs={"class": "form-control mt-2 mb-3",}),
            'descripcion': forms.Textarea(attrs={"class": "form-control mt-2 mb-3", "rows": 5}),
            'fecha': forms.DateInput(attrs={"class": "form-control mt-2 mb-3", "type": "date"}, format='%Y-%m-%d'),
            'lugar': forms.TextInput(attrs={"class": "form-control mt-2 mb-3",}),
            'informacion': forms.FileInput(attrs={"class": "form-control mt-2 mb-3", "type": "file", "accept": ".pdf"}),
            **INSCRIPCION_WIDGETS,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _configurar_campos_inscripcion_form(self.fields)

    def clean_max_acompanantes(self):
        return self.cleaned_data.get('max_acompanantes') or 0


class CursoForm(forms.ModelForm):
    """Formulario para crear/editar un cursillo"""

    class Meta:
        model = Cursillo
        fields = [
            'evento',
            'descripcion',
            'lugar',
            'ciudad',
            'pais',
            'fecha',
            'internacional',
            'examenes',
            'abierto_cintos_color',
            'circular',
        ]
        widgets = {
            'evento': forms.TextInput(attrs={"class": "form-control mt-2 mb-3"}),
            'descripcion': forms.Textarea(attrs={"class": "form-control mt-2 mb-3", "rows": 4}),
            'lugar': forms.TextInput(attrs={"class": "form-control mt-2 mb-3"}),
            'ciudad': forms.TextInput(attrs={"class": "form-control mt-2 mb-3"}),
            'pais': forms.TextInput(attrs={"class": "form-control mt-2 mb-3"}),
            'fecha': forms.DateInput(attrs={"class": "form-control mt-2 mb-3", "type": "date"}),
            'internacional': forms.CheckboxInput(attrs={"class": "form-check-input"}),
            'examenes': forms.CheckboxInput(attrs={"class": "form-check-input"}),
            'abierto_cintos_color': forms.CheckboxInput(attrs={"class": "form-check-input"}),
            'circular': forms.FileInput(attrs={"class": "form-control mt-2 mb-3", "accept": ".pdf"}),
        }
        labels = {
            'evento': 'Nombre del evento',
            'descripcion': 'Descripción',
            'lugar': 'Lugar',
            'ciudad': 'Ciudad',
            'pais': 'País',
            'fecha': 'Fecha',
            'internacional': '¿Es internacional?',
            'examenes': '¿Hay exámenes?',
            'abierto_cintos_color': '¿Abierto también a Cinturones de Color (Kyu)?',
            'circular': 'Circular (PDF)',
        }


class InscripcionAlumnosForm(forms.Form):
    """
    Formulario para la inscripción de alumnos a un cursillo por parte de un instructor.
    Soporta Cinturones Negros (Alumno) y, cuando el cursillo está abierto a todos los grados,
    también Cinturones de Color (AlumnoColor).
    """

    alumnos = forms.ModelMultipleChoiceField(
        queryset=Alumno.objects.none(),
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input ogkke-check-input'}),
        label="Cinturones Negros (DAN) inscritos",
        required=False,
        help_text="Marca los cinturones negros que asistirán al cursillo y desmarca quienes causen baja."
    )
    alumnos_color = forms.ModelMultipleChoiceField(
        queryset=AlumnoColor.objects.none(),
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input ogkke-check-input'}),
        label="Cinturones de Color (Kyu) inscritos",
        required=False,
        help_text="Marca los alumnos de cinturón de color (incluidos menores gestionados por el Dojo) que asistirán al cursillo."
    )

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        cursillo = kwargs.pop('cursillo', None)
        super().__init__(*args, **kwargs)

        if user and user.is_authenticated and cursillo is not None:
            if user.is_staff or user.is_superuser:
                alumnos_queryset = Alumno.objects.filter(
                    instructor=False,
                    activo=True
                ).select_related('dojo').order_by('dojo__nombre', 'apellidos', 'nombre')

                self.fields['alumnos'].queryset = alumnos_queryset
                inscritos_ids = cursillo.alumnos.values_list('id', flat=True)
                self.fields['alumnos'].initial = alumnos_queryset.filter(id__in=inscritos_ids)
                self.fields['alumnos'].label_from_instance = (
                    lambda obj: (
                        f"[{obj.dojo.nombre}] {obj.apellidos}, {obj.nombre}"
                        + (f" · {obj.grado}º DAN" if obj.grado else "")
                    )
                )

                if cursillo.abierto_cintos_color:
                    color_qs = (
                        AlumnoColor.objects.filter(activo=True)
                        .select_related('dojo', 'grado_actual')
                        .order_by('dojo__nombre', 'apellidos', 'nombre')
                    )
                    self.fields['alumnos_color'].queryset = color_qs
                    inscritos_color_ids = cursillo.alumnos_color.values_list('id', flat=True)
                    self.fields['alumnos_color'].initial = color_qs.filter(id__in=inscritos_color_ids)
                    self.fields['alumnos_color'].label_from_instance = (
                        lambda obj: f"[{obj.dojo.nombre}] {obj.apellidos}, {obj.nombre} · Cinturón {obj.grado_actual.nombre}"
                    )
            else:
                try:
                    instructor = Alumno.objects.get(usuario=user, instructor=True)
                    dojo_instructor = instructor.dojo
                    alumnos_queryset = Alumno.objects.filter(
                        dojo=dojo_instructor,
                        instructor=False,
                        activo=True
                    ).order_by('apellidos', 'nombre')

                    self.fields['alumnos'].queryset = alumnos_queryset
                    inscritos_ids = cursillo.alumnos.values_list('id', flat=True)
                    self.fields['alumnos'].initial = alumnos_queryset.filter(id__in=inscritos_ids)
                    self.fields['alumnos'].label_from_instance = (
                        lambda obj: (
                            f"{obj.apellidos}, {obj.nombre}"
                            + (f" · {obj.grado}º DAN" if obj.grado else "")
                        )
                    )

                    if cursillo.abierto_cintos_color:
                        color_qs = (
                            AlumnoColor.objects.filter(dojo=dojo_instructor, activo=True)
                            .select_related('grado_actual')
                            .order_by('apellidos', 'nombre')
                        )
                        self.fields['alumnos_color'].queryset = color_qs
                        inscritos_color_ids = cursillo.alumnos_color.values_list('id', flat=True)
                        self.fields['alumnos_color'].initial = color_qs.filter(id__in=inscritos_color_ids)
                        self.fields['alumnos_color'].label_from_instance = (
                            lambda obj: f"{obj.apellidos}, {obj.nombre} · Cinturón {obj.grado_actual.nombre}"
                        )
                except Alumno.DoesNotExist:
                    self.fields['alumnos'].queryset = Alumno.objects.none()
                    self.fields['alumnos_color'].queryset = AlumnoColor.objects.none()

        if not cursillo or not cursillo.abierto_cintos_color:
            self.fields.pop('alumnos_color', None)


class DojoPortalConfigForm(forms.ModelForm):
    """
    Formulario para que el instructor titular o el staff configuren la identidad visual,
    los datos públicos y el dominio propio de su Dojo.
    """

    class Meta:
        model = Dojo
        fields = [
            'sitio_activo',
            'dominio_personalizado',
            'color_primario',
            'logo',
            'lema',
            'descripcion_publica',
            'horario_resumen',
            'telefono_contacto',
            'email_contacto',
        ]
        widgets = {
            'sitio_activo': forms.CheckboxInput(attrs={
                'class': 'form-check-input',
            }),
            'dominio_personalizado': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'ej. karatebudokan.es',
                'autocorrect': 'off',
                'autocapitalize': 'off',
                'spellcheck': 'false',
                'autocomplete': 'off',
            }),
            'color_primario': forms.TextInput(attrs={
                'type': 'color',
                'class': 'form-control form-control-color w-100',
            }),
            'logo': forms.FileInput(attrs={
                'class': 'form-control',
                'accept': '.jpg,.jpeg,.png,.gif,.webp',
            }),
            'lema': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej. Okinawa Goju-Ryu Karate-Do Tradicional',
            }),
            'descripcion_publica': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Presentación del Dojo, historia y metodología de enseñanza...',
            }),
            'horario_resumen': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Ej. Lunes, Miércoles y Viernes: Infantil 18:00–19:00 · Adultos 20:00–21:30',
            }),
            'telefono_contacto': forms.TextInput(attrs={
                'type': 'tel',
                'class': 'form-control',
                'placeholder': '+34 600 000 000',
                'autocomplete': 'tel',
            }),
            'email_contacto': forms.EmailInput(attrs={
                'class': 'form-control',
                'placeholder': 'info@midojo.es',
                'autocorrect': 'off',
                'autocapitalize': 'off',
                'spellcheck': 'false',
                'autocomplete': 'email',
            }),
        }


class AlumnoColorForm(forms.ModelForm):
    """
    Formulario para el alta y edición de alumnos de Cinturón de Color (Kyu) y Menores.
    Aplica minimización de datos (RGPD) y control de autorización paterna (LOPDGDD Art. 7).
    """

    class Meta:
        model = AlumnoColor
        fields = [
            'dojo',
            'nombre',
            'apellidos',
            'fecha_nacimiento',
            'genero',
            'grado_actual',
            'fecha_ultimo_grado',
            'consentimiento_firmado',
            'consentimiento_campeonatos',
            'fecha_firma_consentimiento',
            'referencia_consentimiento',
            'documento_consentimiento',
            'activo',
        ]
        widgets = {
            'dojo': forms.Select(attrs={'class': 'form-select'}),
            'nombre': forms.TextInput(attrs={'class': 'form-control', 'required': True}),
            'apellidos': forms.TextInput(attrs={'class': 'form-control', 'required': True}),
            'fecha_nacimiento': forms.DateInput(
                attrs={'class': 'form-control', 'type': 'date', 'required': True},
                format='%Y-%m-%d',
            ),
            'genero': forms.Select(attrs={'class': 'form-select'}),
            'grado_actual': forms.Select(attrs={'class': 'form-select', 'required': True}),
            'fecha_ultimo_grado': forms.DateInput(
                attrs={'class': 'form-control', 'type': 'date'},
                format='%Y-%m-%d',
            ),
            'consentimiento_firmado': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'consentimiento_campeonatos': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'fecha_firma_consentimiento': forms.DateInput(
                attrs={'class': 'form-control', 'type': 'date'},
                format='%Y-%m-%d',
            ),
            'referencia_consentimiento': forms.TextInput(
                attrs={'class': 'form-control', 'placeholder': 'Ej. Exp. RGPD-2026-042'}
            ),
            'documento_consentimiento': forms.FileInput(
                attrs={'class': 'form-control', 'accept': '.pdf'}
            ),
            'activo': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        self.fields['grado_actual'].queryset = GradoKyu.objects.all().order_by('orden')

        if self.user and not (self.user.is_staff or self.user.is_superuser):
            instructor = (
                Alumno.objects.select_related('dojo')
                .filter(usuario=self.user, instructor=True, activo=True)
                .first()
            )
            if instructor:
                self.fields['dojo'].queryset = Dojo.objects.filter(pk=instructor.dojo_id)
                self.fields['dojo'].initial = instructor.dojo
            else:
                self.fields['dojo'].queryset = Dojo.objects.none()


class AscensoGradoKyuForm(forms.Form):
    """Formulario rápido para registrar un ascenso de grado Kyu de un alumno de color."""

    nuevo_grado = forms.ModelChoiceField(
        queryset=GradoKyu.objects.all().order_by('orden'),
        widget=forms.Select(attrs={'class': 'form-select'}),
        label="Nuevo Cinturón de Color (Kyu)",
        required=True,
    )
    fecha_examen = forms.DateField(
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'),
        label="Fecha de pase de grado",
        required=True,
    )
    observaciones = forms.CharField(
        max_length=250,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Ej. Examen trimestral en el Dojo',
        }),
        label="Observaciones",
    )


class InvitarUsuarioAlumnoForm(forms.Form):
    """
    Formulario para que el Instructor del Dojo o el Staff activen/inviten a un alumno
    mayor de edad (>= 18 años) al Portal de su Dojo enviándole el correo de creación de contraseña.
    """

    email = forms.EmailField(
        label="Correo electrónico del alumno",
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'alumno@ejemplo.com',
            'autocomplete': 'email',
            'autocorrect': 'off',
            'autocapitalize': 'off',
            'spellcheck': 'false',
            'required': True,
        }),
    )


class PromocionPrimerDanForm(forms.Form):
    """
    Formulario para promocionar a un Alumno de Cinturón de Color (Marrón) a Cinturón Negro 1º DAN (Alumno),
    traspasando su cuenta de Usuario y su historial de cursillos asistidos.
    """

    cursillo_examen = forms.ModelChoiceField(
        queryset=Cursillo.objects.filter(examenes=True).order_by('-fecha'),
        required=False,
        empty_label="-- Sin cursillo asociado (registrar solo alta en 1º DAN) --",
        widget=forms.Select(attrs={'class': 'form-select'}),
        label="Cursillo oficial donde aprobó 1º DAN",
        help_text="Si seleccionas el cursillo con exámenes, se creará automáticamente su acta de Examen de 1º DAN.",
    )
    foto = forms.ImageField(
        required=False,
        validators=[FileExtensionValidator(['jpg', 'jpeg', 'png', 'gif', 'webp'])],
        widget=forms.FileInput(attrs={
            'class': 'form-control',
            'accept': '.jpg,.jpeg,.png,.gif,.webp',
        }),
        label="Fotografía para ficha de Cinturón Negro (opcional)",
    )


class ContactoForm(forms.Form):
    """
    Formulario público de contacto / solicitud de información.
    Cumple con RGPD y LOPDGDD mediante casilla de consentimiento explícito obligatoria
    y campo honeypot accesible contra envíos automatizados (sin cookies de terceros).
    Los datos se remiten únicamente por correo para atender la consulta y no se almacenan en base de datos.
    """

    nombre = forms.CharField(
        label="Nombre y apellidos",
        max_length=120,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Tu nombre completo',
            'autocomplete': 'name',
            'enterkeyhint': 'next',
            'required': True,
        }),
    )
    email = forms.EmailField(
        label="Correo electrónico",
        max_length=160,
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'nombre@ejemplo.com',
            'autocomplete': 'email',
            'autocorrect': 'off',
            'autocapitalize': 'none',
            'spellcheck': 'false',
            'enterkeyhint': 'next',
            'required': True,
        }),
    )
    asunto = forms.CharField(
        label="Asunto",
        max_length=160,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Ej. Información sobre entrenamientos u horarios',
            'enterkeyhint': 'next',
            'required': True,
        }),
    )
    mensaje = forms.CharField(
        label="Mensaje o solicitud de información",
        max_length=3000,
        required=True,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 5,
            'placeholder': 'Escribe aquí tu consulta...',
            'required': True,
        }),
    )
    consentimiento_privacidad = forms.BooleanField(
        label="He leído y acepto la Política de Privacidad y consiento el uso puntual de mis datos únicamente para responder a esta solicitud de información.",
        required=True,
        error_messages={
            'required': "Debes marcar la casilla de consentimiento y aceptar la Política de Privacidad para enviar el formulario.",
        },
        widget=forms.CheckboxInput(attrs={
            'class': 'form-check-input',
            'required': True,
        }),
    )
    # Campo honeypot antispam invisible para usuarios y lectores de pantalla
    website = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            'tabindex': '-1',
            'autocomplete': 'off',
            'aria-hidden': 'true',
        }),
    )




