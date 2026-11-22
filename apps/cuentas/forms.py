from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.utils import timezone

from .models import Usuario


class LoginForm(AuthenticationForm):
    username = forms.EmailField(
        label="Correo electrónico",
        widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "email", "placeholder": "tucorreo@ejemplo.com"}),
    )
    password = forms.CharField(
        label="Contraseña", strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password", "placeholder": "••••••••"}),
    )
    error_messages = {
        "invalid_login": "Correo o contraseña incorrectos. Revisa e inténtalo de nuevo.",
        "inactive": "Esta cuenta está desactivada. Comunícate con la fundación.",
    }

    def clean_username(self):
        return self.cleaned_data["username"].lower()


class RegistroEmprendedorForm(UserCreationForm):
    """Registro público: siempre crea cuentas con rol Emprendedor."""

    acepta_datos = forms.BooleanField(
        label="Autorizo el tratamiento de mis datos personales (Ley 1581 de 2012)",
        error_messages={"required": "Necesitamos tu autorización para crear la cuenta."},
    )

    class Meta:
        model = Usuario
        fields = ["first_name", "last_name", "email", "telefono"]
        widgets = {
            "first_name": forms.TextInput(attrs={"placeholder": "María Fernanda", "autocomplete": "given-name"}),
            "last_name": forms.TextInput(attrs={"placeholder": "Ruiz Pérez", "autocomplete": "family-name"}),
            "email": forms.EmailInput(attrs={"placeholder": "tucorreo@ejemplo.com", "autocomplete": "email"}),
            "telefono": forms.TextInput(attrs={"placeholder": "300 123 4567", "inputmode": "tel"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].label = "Contraseña"
        self.fields["password1"].help_text = "Mínimo 8 caracteres. Evita contraseñas fáciles como 12345678."
        self.fields["password2"].label = "Repite la contraseña"
        self.fields["password2"].help_text = ""

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if Usuario.objects.filter(email=email).exists():
            raise forms.ValidationError("Ya existe una cuenta con este correo. ¿Olvidaste tu contraseña?")
        return email

    def save(self, commit=True):
        u = super().save(commit=False)
        u.rol = Usuario.Rol.EMPRENDEDOR
        u.acepta_datos = True
        u.fecha_autorizacion = timezone.now()
        if commit:
            u.save()
        return u


class PerfilForm(forms.ModelForm):
    class Meta:
        model = Usuario
        fields = ["first_name", "last_name", "telefono", "foto", "biografia"]
        widgets = {"biografia": forms.Textarea(attrs={"rows": 4, "placeholder": "Cuéntale a la comunidad quién eres y qué haces."})}


class MiembroForm(forms.ModelForm):
    """El director crea o edita cuentas del equipo y de emprendedores."""

    class Meta:
        model = Usuario
        fields = ["first_name", "last_name", "email", "telefono", "rol", "is_active"]
        labels = {"is_active": "Cuenta activa"}
        widgets = {"rol": forms.RadioSelect}

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        qs = Usuario.objects.filter(email=email)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("Ya existe una cuenta con este correo. Búscala en «Usuarios y equipo» y abre la cuenta y usa «Reenviar enlace de contraseña» si no le llegó el correo.")
        return email
