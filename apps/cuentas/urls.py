from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views
from .forms import LoginForm, RecuperarForm

app_name = "cuentas"

urlpatterns = [
    path("ingresar/", views.IngresoSeguroView.as_view(
        template_name="cuentas/login.html", authentication_form=LoginForm, redirect_authenticated_user=True,
    ), name="login"),
    path("salir/", auth_views.LogoutView.as_view(), name="logout"),
    path("registro/", views.registro, name="registro"),
    path("perfil/", views.perfil, name="perfil"),
    path("disponibilidad/", views.cambiar_disponibilidad, name="disponibilidad"),
    path("dos-pasos/", views.dos_pasos_configurar, name="dos_pasos"),
    path("dos-pasos/verificar/", views.dos_pasos_verificar, name="dos_pasos_verificar"),

    path("contrasena/cambiar/", auth_views.PasswordChangeView.as_view(
        template_name="cuentas/form_simple.html",
        success_url=reverse_lazy("cuentas:perfil"),
        extra_context={"titulo": "Cambiar contraseña", "boton": "Guardar nueva contraseña"},
    ), name="cambiar_contrasena"),

    # Recuperar contraseña por correo
    path("contrasena/recuperar/", views.RecuperarView.as_view(
        form_class=RecuperarForm,
        template_name="cuentas/form_simple.html",
        email_template_name="cuentas/correo_recuperar.txt",
        subject_template_name="cuentas/correo_recuperar_asunto.txt",
        success_url=reverse_lazy("cuentas:recuperar_enviado"),
        extra_context={"titulo": "Recuperar contraseña", "boton": "Enviarme el enlace",
                       "intro": "Escribe tu correo y te enviaremos un enlace para crear una contraseña nueva."},
    ), name="recuperar"),
    path("contrasena/recuperar/enviado/", auth_views.PasswordResetDoneView.as_view(
        template_name="cuentas/mensaje.html",
        extra_context={"titulo": "Revisa tu correo", "texto": "Si el correo está registrado, te llegará un enlace para crear tu contraseña. Revisa también la carpeta de spam."},
    ), name="recuperar_enviado"),
    path("contrasena/nueva/<uidb64>/<token>/", views.NuevaContrasenaView.as_view(
        template_name="cuentas/form_simple.html",
        success_url=reverse_lazy("cuentas:recuperar_listo"),
        extra_context={"titulo": "Crea tu contraseña", "boton": "Guardar contraseña"},
    ), name="recuperar_confirmar"),
    path("contrasena/lista/", auth_views.PasswordResetCompleteView.as_view(
        template_name="cuentas/mensaje.html",
        extra_context={"titulo": "¡Listo!", "texto": "Tu contraseña quedó guardada. Ya puedes ingresar.", "enlace_login": True},
    ), name="recuperar_listo"),
]
