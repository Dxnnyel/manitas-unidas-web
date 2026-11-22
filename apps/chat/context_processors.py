def no_leidos(request):
    """Número de mensajes sin leer para el contador del menú lateral."""
    u = getattr(request, "user", None)
    if not u or not u.is_authenticated or not request.path.startswith("/panel"):
        return {}
    from .models import total_no_leidos
    return {"chat_no_leidos": total_no_leidos(u)}
