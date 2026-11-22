from django.conf import settings


def fundacion(request):
    """Datos públicos de la fundación disponibles en todas las plantillas como {{ fmu }}."""
    return {"fmu": settings.FUNDACION}
