from django import forms
from django.utils import timezone

from apps.cuentas.models import Usuario
from apps.emprendimientos.forms import validar_peso

from .models import Taller


class TallerForm(forms.ModelForm):
    anunciar = forms.BooleanField(label="Anunciar en la comunidad (mensaje en el chat y aviso a todos)", required=False, initial=True)

    class Meta:
        model = Taller
        fields = ["titulo", "tema", "descripcion", "aprenderas", "modalidad", "inicio", "duracion_min", "cupo",
                  "lugar", "enlace_virtual", "facilitador", "portada", "material", "publicado"]
        widgets = {
            "titulo": forms.TextInput(attrs={"placeholder": "Ej: Precios que sí dejan ganancia"}),
            "descripcion": forms.Textarea(attrs={"rows": 4}),
            "aprenderas": forms.Textarea(attrs={"rows": 4, "placeholder": "Calcular tus costos\nPoner un precio justo\nControlar tus ganancias"}),
            "inicio": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "modalidad": forms.RadioSelect,
            "lugar": forms.TextInput(attrs={"placeholder": "Sede de la fundación – Calle 9A #23-32"}),
            "enlace_virtual": forms.URLInput(attrs={"placeholder": "https://meet.google.com/..."}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["facilitador"].queryset = Usuario.objects.filter(is_active=True).exclude(rol="emprendedor")
        self.fields["facilitador"].empty_label = "Elige quién lo dicta…"
        self.fields["tema"].choices = [("", "Elige un tema…")] + list(Taller.Tema.choices)
        self.fields["inicio"].input_formats = ["%Y-%m-%dT%H:%M"]
        if self.instance.pk:
            self.fields["anunciar"].initial = False
            self.fields["anunciar"].label = "Volver a anunciar en la comunidad"

    def clean(self):
        datos = super().clean()
        m = datos.get("modalidad")
        if m in ("presencial", "mixta") and not datos.get("lugar"):
            self.add_error("lugar", "Indica dónde será el taller.")
        if m in ("virtual", "mixta") and not datos.get("enlace_virtual"):
            self.add_error("enlace_virtual", "Pega el enlace de conexión.")
        if not self.instance.pk and datos.get("inicio") and datos["inicio"] < timezone.now():
            self.add_error("inicio", "La fecha ya pasó.")
        cupo = datos.get("cupo")
        if self.instance.pk and cupo and cupo < self.instance.inscritos_count:
            self.add_error("cupo", f"Ya hay {self.instance.inscritos_count} inscritos; el cupo no puede ser menor.")
        return datos

    def clean_portada(self):
        return validar_peso(self.cleaned_data.get("portada"))

    def clean_material(self):
        f = self.cleaned_data.get("material")
        if f and hasattr(f, "size") and f.size > 15 * 1024 * 1024:
            raise forms.ValidationError("El archivo pesa más de 15 MB.")
        return f
