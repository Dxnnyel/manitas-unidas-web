from django import forms

from .models import Movimiento, Tercero

EXT_PERMITIDAS = (".pdf", ".jpg", ".jpeg", ".png", ".webp", ".heic")


class MovimientoForm(forms.ModelForm):
    tercero_nuevo = forms.CharField(label="…o registra uno nuevo", required=False, max_length=150,
                                    widget=forms.TextInput(attrs={"placeholder": "Nombre del donante o proveedor"}))

    class Meta:
        model = Movimiento
        fields = ["fecha", "categoria", "concepto", "monto", "metodo", "tercero", "proyecto", "soporte", "notas"]
        widgets = {
            "fecha": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "concepto": forms.TextInput(attrs={"placeholder": "Ej: Donación campaña de diciembre"}),
            "monto": forms.NumberInput(attrs={"min": 1, "step": 100, "placeholder": "500000"}),
            "notas": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, tipo="ingreso", **kwargs):
        super().__init__(*args, **kwargs)
        self.tipo = tipo
        cats = Movimiento.CATEGORIAS_INGRESO if tipo == "ingreso" else Movimiento.CATEGORIAS_EGRESO
        nombres = dict(Movimiento.Categoria.choices)
        self.fields["categoria"].choices = [("", "Elige una categoría…")] + [(c, nombres[c]) for c in cats]
        self.fields["tercero"].queryset = Tercero.objects.all()
        self.fields["tercero"].empty_label = "Sin tercero / anónimo"
        self.fields["tercero"].label = "Donante o aliado" if tipo == "ingreso" else "Proveedor"
        self.fields["fecha"].input_formats = ["%Y-%m-%d"]

    def clean_soporte(self):
        f = self.cleaned_data.get("soporte")
        if f and hasattr(f, "name") and hasattr(f, "size") and not getattr(f, "_committed", False):
            if not f.name.lower().endswith(EXT_PERMITIDAS):
                raise forms.ValidationError("Sube un PDF o una foto (JPG, PNG).")
            if f.size > 10 * 1024 * 1024:
                raise forms.ValidationError("El archivo pesa más de 10 MB.")
        return f

    def save(self, commit=True):
        m = super().save(commit=False)
        m.tipo = self.tipo
        nuevo = self.cleaned_data.get("tercero_nuevo", "").strip()
        if nuevo and not m.tercero:
            m.tercero, _ = Tercero.objects.get_or_create(nombre=nuevo, defaults={
                "tipo": Tercero.Tipo.PROVEEDOR if self.tipo == "egreso" else Tercero.Tipo.PERSONA})
        if commit:
            m.save()
        return m


class TerceroForm(forms.ModelForm):
    class Meta:
        model = Tercero
        fields = ["nombre", "tipo", "documento", "correo", "telefono", "notas"]
        widgets = {"notas": forms.Textarea(attrs={"rows": 3})}


class FiltroForm(forms.Form):
    q = forms.CharField(required=False)
    tipo = forms.ChoiceField(required=False, choices=[("", "Ingresos y egresos")] + list(Movimiento.Tipo.choices))
    categoria = forms.ChoiceField(required=False, choices=[("", "Todas las categorías")] + list(Movimiento.Categoria.choices))
    desde = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    hasta = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    tercero = forms.ModelChoiceField(required=False, queryset=Tercero.objects.all(), empty_label="Todos los terceros")
    anulados = forms.BooleanField(required=False, label="Ver anulados")

    def filtrar(self, qs):
        if not self.is_valid():
            return qs.filter(anulado=False)
        d = self.cleaned_data
        if not d.get("anulados"):
            qs = qs.filter(anulado=False)
        if d.get("q"):
            from django.db.models import Q
            qs = qs.filter(Q(concepto__icontains=d["q"]) | Q(numero__icontains=d["q"]) | Q(proyecto__icontains=d["q"]) | Q(tercero__nombre__icontains=d["q"]))
        for campo in ("tipo", "categoria", "tercero"):
            if d.get(campo):
                qs = qs.filter(**{campo: d[campo]})
        if d.get("desde"):
            qs = qs.filter(fecha__gte=d["desde"])
        if d.get("hasta"):
            qs = qs.filter(fecha__lte=d["hasta"])
        return qs
