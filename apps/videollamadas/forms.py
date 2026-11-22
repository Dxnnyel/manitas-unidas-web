from django import forms

from .models import SolicitudVideollamada


class SolicitudForm(forms.ModelForm):
    motivo = forms.ChoiceField(label="¿Sobre qué necesitas ayuda?", choices=SolicitudVideollamada.Motivo.choices, widget=forms.RadioSelect)

    class Meta:
        model = SolicitudVideollamada
        fields = ["motivo", "descripcion"]
        widgets = {
            "descripcion": forms.Textarea(attrs={"rows": 3, "placeholder": "Ej: No sé cuánto cobrar por mis bandejas para eventos."}),
        }


class CalificacionForm(forms.Form):
    calificacion = forms.IntegerField(min_value=1, max_value=5)
    comentario = forms.CharField(max_length=300, required=False)
