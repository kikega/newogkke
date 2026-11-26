"""
Migración de datos para sembrar la jerarquía oficial de Cinturones de Color (GradoKyu),
incluyendo grados adultos/general y grados bicolores intermedios infantiles.
"""
from django.db import migrations


GRADOS_KYU_INICIALES = [
    {
        'nombre': 'Blanco',
        'kyu_referencia': '10º Kyu',
        'orden': 10,
        'es_intermedio_infantil': False,
        'color_hex_primario': '#f8fafc',
        'color_hex_secundario': None,
    },
    {
        'nombre': 'Blanco-Amarillo',
        'kyu_referencia': '10º-9º Kyu',
        'orden': 20,
        'es_intermedio_infantil': True,
        'color_hex_primario': '#f8fafc',
        'color_hex_secundario': '#facc15',
    },
    {
        'nombre': 'Amarillo',
        'kyu_referencia': '9º Kyu',
        'orden': 30,
        'es_intermedio_infantil': False,
        'color_hex_primario': '#facc15',
        'color_hex_secundario': None,
    },
    {
        'nombre': 'Amarillo-Naranja',
        'kyu_referencia': '9º-8º Kyu',
        'orden': 40,
        'es_intermedio_infantil': True,
        'color_hex_primario': '#facc15',
        'color_hex_secundario': '#fb923c',
    },
    {
        'nombre': 'Naranja',
        'kyu_referencia': '8º Kyu',
        'orden': 50,
        'es_intermedio_infantil': False,
        'color_hex_primario': '#fb923c',
        'color_hex_secundario': None,
    },
    {
        'nombre': 'Naranja-Verde',
        'kyu_referencia': '8º-7º Kyu',
        'orden': 60,
        'es_intermedio_infantil': True,
        'color_hex_primario': '#fb923c',
        'color_hex_secundario': '#22c55e',
    },
    {
        'nombre': 'Verde',
        'kyu_referencia': '7º Kyu',
        'orden': 70,
        'es_intermedio_infantil': False,
        'color_hex_primario': '#22c55e',
        'color_hex_secundario': None,
    },
    {
        'nombre': 'Verde-Azul',
        'kyu_referencia': '7º-6º Kyu',
        'orden': 80,
        'es_intermedio_infantil': True,
        'color_hex_primario': '#22c55e',
        'color_hex_secundario': '#2563eb',
    },
    {
        'nombre': 'Azul',
        'kyu_referencia': '5º-4º Kyu',
        'orden': 90,
        'es_intermedio_infantil': False,
        'color_hex_primario': '#2563eb',
        'color_hex_secundario': None,
    },
    {
        'nombre': 'Azul-Marrón',
        'kyu_referencia': '4º-3º Kyu',
        'orden': 100,
        'es_intermedio_infantil': True,
        'color_hex_primario': '#2563eb',
        'color_hex_secundario': '#78350f',
    },
    {
        'nombre': 'Marrón',
        'kyu_referencia': '3º-1º Kyu',
        'orden': 110,
        'es_intermedio_infantil': False,
        'color_hex_primario': '#78350f',
        'color_hex_secundario': None,
    },
]


def poblar_grados_kyu(apps, schema_editor):
    GradoKyu = apps.get_model('administracion', 'GradoKyu')
    for item in GRADOS_KYU_INICIALES:
        GradoKyu.objects.update_or_create(
            orden=item['orden'],
            defaults=item,
        )


def revertir_grados_kyu(apps, schema_editor):
    GradoKyu = apps.get_model('administracion', 'GradoKyu')
    GradoKyu.objects.filter(orden__in=[g['orden'] for g in GRADOS_KYU_INICIALES]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('administracion', '0018_gradokyu_alumnocolor_historialgradokyu_and_more'),
    ]

    operations = [
        migrations.RunPython(poblar_grados_kyu, revertir_grados_kyu),
    ]
