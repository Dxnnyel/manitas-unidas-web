from django import forms

from .models import Preinscripcion


class PreinscripcionForm(forms.ModelForm):
    etapa = forms.ChoiceField(
        label="¿En qué etapa estás?", choices=Preinscripcion.Etapa.choices, widget=forms.RadioSelect,
        error_messages={"required": "Elige una opción."},
    )

    class Meta:
        model = Preinscripcion
        fields = ["nombre", "telefono", "correo", "etapa", "tipo_negocio", "mensaje", "acepta_datos"]
        widgets = {
            "nombre": forms.TextInput(attrs={"placeholder": "Ej: María Fernanda Ruiz", "autocomplete": "name"}),
            "telefono": forms.TextInput(attrs={"placeholder": "300 123 4567", "inputmode": "tel", "autocomplete": "tel"}),
            "correo": forms.EmailInput(attrs={"placeholder": "tucorreo@ejemplo.com", "autocomplete": "email"}),
            "tipo_negocio": forms.TextInput(attrs={"placeholder": "Ej: comida típica, confección, belleza…"}),
            "mensaje": forms.Textarea(attrs={"rows": 3, "placeholder": "¿Qué te gustaría aprender o mejorar?"}),
        }

    def clean_telefono(self):
        tel = "".join(c for c in self.cleaned_data["telefono"] if c.isdigit())
        if len(tel) < 7 or len(tel) > 12:
            raise forms.ValidationError("Escribe un número válido (ej: 3001234567).")
        return tel

    def clean_acepta_datos(self):
        if not self.cleaned_data.get("acepta_datos"):
            raise forms.ValidationError("Necesitamos tu autorización para poder contactarte.")
        return True
