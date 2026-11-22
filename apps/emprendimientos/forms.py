from django import forms

from .models import Emprendimiento, Producto

MAX_MB = 5


def validar_peso(archivo):
    if archivo and hasattr(archivo, "size") and archivo.size > MAX_MB * 1024 * 1024:
        raise forms.ValidationError(f"La imagen pesa más de {MAX_MB} MB. Prueba con una más liviana.")
    return archivo


class EmprendimientoForm(forms.ModelForm):
    class Meta:
        model = Emprendimiento
        fields = ["nombre", "categoria", "etapa", "eslogan", "descripcion", "logo", "portada",
                  "barrio", "municipio", "whatsapp", "instagram", "facebook", "publicado"]
        widgets = {
            "nombre": forms.TextInput(attrs={"placeholder": "Ej: Delicias de la Abuela"}),
            "descripcion": forms.Textarea(attrs={"rows": 4, "placeholder": "Cuéntale a la gente qué vendes, cómo lo haces y qué te hace especial."}),
            "whatsapp": forms.TextInput(attrs={"placeholder": "300 123 4567", "inputmode": "tel"}),
            "instagram": forms.TextInput(attrs={"placeholder": "delicias.abuela"}),
            "facebook": forms.URLInput(attrs={"placeholder": "https://facebook.com/..."}),
            "etapa": forms.RadioSelect,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["categoria"].choices = [("", "Elige una categoría…")] + list(Emprendimiento.Categoria.choices)

    def clean_logo(self):
        return validar_peso(self.cleaned_data.get("logo"))

    def clean_portada(self):
        return validar_peso(self.cleaned_data.get("portada"))


class ProductoForm(forms.ModelForm):
    class Meta:
        model = Producto
        fields = ["nombre", "precio", "descripcion", "imagen", "disponible", "destacado"]
        widgets = {
            "nombre": forms.TextInput(attrs={"placeholder": "Ej: Bollo de yuca x 3"}),
            "precio": forms.NumberInput(attrs={"placeholder": "5000", "min": 0, "step": 100}),
            "descripcion": forms.Textarea(attrs={"rows": 3, "placeholder": "Ingredientes, tamaño, colores disponibles…"}),
        }
        labels = {"disponible": "Disponible para la venta"}

    def clean_imagen(self):
        return validar_peso(self.cleaned_data.get("imagen"))
