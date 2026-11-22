from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Fundación Manitas Unidas"
admin.site.site_title = "FMU – Administración"
admin.site.index_title = "Panel de administración"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("cuentas/", include("apps.cuentas.urls")),
    path("panel/chat/", include("apps.chat.urls")),
    path("panel/videollamadas/", include("apps.videollamadas.urls")),
    path("panel/finanzas/", include("apps.finanzas.urls")),
    path("panel/", include("apps.panel.urls")),
    path("", include("apps.talleres.urls")),
    path("", include("apps.emprendimientos.urls")),
    path("", include("apps.core.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
elif settings.SERVIR_MEDIA:
    # Producción sin nginx: Django sirve las fotos públicas (nunca la carpeta privada)
    from django.urls import re_path
    from django.views.static import serve
    urlpatterns += [re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT})]
