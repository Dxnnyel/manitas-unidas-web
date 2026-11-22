from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def rol_requerido(*roles):
    """Permite el acceso solo a usuarios con alguno de los roles indicados.

    Uso: @rol_requerido("director", "mentor")
    El superusuario siempre tiene acceso.
    """

    def decorador(vista):
        @wraps(vista)
        @login_required
        def envoltura(request, *args, **kwargs):
            u = request.user
            if u.is_superuser or u.rol in roles:
                return vista(request, *args, **kwargs)
            raise PermissionDenied
        return envoltura

    return decorador
