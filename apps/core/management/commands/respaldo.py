"""Copia de seguridad completa: base de datos + fotos + soportes contables.

Uso:
    python manage.py respaldo                 # crea respaldos/fmu_AAAAMMDD_HHMM.zip
    python manage.py respaldo --conservar 14  # y borra los respaldos más viejos (deja los 14 últimos)

Para restaurar en un servidor nuevo:
    python manage.py migrate
    python manage.py respaldo --restaurar respaldos/fmu_20261122_0300.zip
"""
import io
import zipfile
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

CARPETAS = {"media": lambda: Path(settings.MEDIA_ROOT), "privado": lambda: Path(settings.PRIVADO_ROOT)}


class Command(BaseCommand):
    help = "Crea (o restaura) una copia de seguridad de la base de datos y los archivos."

    def add_arguments(self, parser):
        parser.add_argument("--destino", default=str(Path(settings.BASE_DIR) / "respaldos"))
        parser.add_argument("--conservar", type=int, default=0, help="Cuántos respaldos guardar (0 = todos)")
        parser.add_argument("--restaurar", help="Ruta de un .zip para restaurar")

    def handle(self, *args, **o):
        if o["restaurar"]:
            return self.restaurar(Path(o["restaurar"]))
        destino = Path(o["destino"])
        destino.mkdir(parents=True, exist_ok=True)
        archivo = destino / f"fmu_{timezone.localtime():%Y%m%d_%H%M}.zip"

        datos = io.StringIO()
        call_command("dumpdata", "--natural-foreign", "--natural-primary", "--indent", "1",
                     "-e", "contenttypes", "-e", "auth.permission", "-e", "sessions", "-e", "admin.logentry", stdout=datos)
        with zipfile.ZipFile(archivo, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("datos.json", datos.getvalue())
            n = 0
            for nombre, ruta in CARPETAS.items():
                base = ruta()
                if base.exists():
                    for f in base.rglob("*"):
                        if f.is_file():
                            z.write(f, f"{nombre}/{f.relative_to(base)}")
                            n += 1
        self.stdout.write(self.style.SUCCESS(f"Respaldo creado: {archivo} ({archivo.stat().st_size / 1024:.0f} KB, {n} archivos)"))
        self.stdout.write("IMPORTANTE: guarda una copia FUERA del servidor (Google Drive, disco externo). Contiene datos personales: protégela.")

        if o["conservar"]:
            viejos = sorted(destino.glob("fmu_*.zip"))[:-o["conservar"]]
            for v in viejos:
                v.unlink()
            if viejos:
                self.stdout.write(f"Se borraron {len(viejos)} respaldos antiguos.")

    def restaurar(self, zip_path):
        if not zip_path.exists():
            raise CommandError(f"No existe {zip_path}")
        with zipfile.ZipFile(zip_path) as z:
            for nombre, ruta in CARPETAS.items():
                base = ruta()
                for item in z.namelist():
                    if item.startswith(f"{nombre}/") and not item.endswith("/"):
                        dest = (base / item[len(nombre) + 1:]).resolve()
                        if not str(dest).startswith(str(base.resolve())):
                            continue  # evita rutas maliciosas dentro del zip
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(z.read(item))
            tmp = Path(settings.BASE_DIR) / ".restaurar_datos.json"
            tmp.write_bytes(z.read("datos.json"))
        try:
            call_command("loaddata", str(tmp))
        finally:
            tmp.unlink(missing_ok=True)
        self.stdout.write(self.style.SUCCESS("Restauración completa."))
