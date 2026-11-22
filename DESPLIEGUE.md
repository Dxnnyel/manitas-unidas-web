# Guía para subir la plataforma a internet

Esta guía explica cómo poner en línea la plataforma de la Fundación Manitas Unidas.
Hay tres caminos. Si es la primera vez, el **Camino A** es el más sencillo.

| | Camino A · Render / Railway | Camino B · Docker | Camino C · Servidor propio (VPS) |
|---|---|---|---|
| Dificultad | Baja | Media | Media-alta |
| Costo aprox. | ~13,5 USD/mes | lo que cueste el servidor | 5–12 USD/mes (DigitalOcean, Hetzner, Contabo) |
| Ideal para | Empezar rápido | Quien ya usa Docker | Control total y fotos ilimitadas |

---

## Antes de empezar (todos los caminos)

1. **Dominio**: por ejemplo `manitasunidas.org` (se compra en Namecheap, GoDaddy o en un registrador `.co`).
2. **Correo para invitaciones**: en la cuenta Gmail de la fundación activa la verificación en dos pasos y crea una
   **contraseña de aplicación** (Cuenta de Google → Seguridad → Contraseñas de aplicaciones).
3. **Videollamadas**: crea una cuenta gratis en https://www.daily.co y copia la *API key* del panel.
   (Jitsi público sirve para pruebas, pero corta las llamadas a los 5 minutos).
4. **Genera una SECRET_KEY** nueva y guárdala en un lugar seguro:

   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(50))"
   ```

### Variables de entorno de producción (`.env`)

```ini
DEBUG=False
SECRET_KEY=pega-aqui-la-clave-generada
ALLOWED_HOSTS=manitasunidas.org,www.manitasunidas.org
CSRF_TRUSTED_ORIGINS=https://manitasunidas.org,https://www.manitasunidas.org

DATABASE_URL=postgres://usuario:clave@servidor:5432/manitas_unidas
REDIS_URL=redis://servidor:6379/0

EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST_USER=f.manitasunidas@gmail.com
EMAIL_HOST_PASSWORD=contraseña-de-aplicacion
DEFAULT_FROM_EMAIL=Fundación Manitas Unidas <f.manitasunidas@gmail.com>
ADMINS=correo-de-soporte@ejemplo.com

VIDEO_PROVEEDOR=daily
DAILY_API_KEY=tu-llave-de-daily

FUNDACION_FACEBOOK=https://facebook.com/...
FUNDACION_INSTAGRAM=https://instagram.com/...
FUNDACION_WHATSAPP=573001234567
```

> ⚠️ El archivo `.env` **nunca** se sube a GitHub (ya está en `.gitignore`).
> Si `SECRET_KEY` falta o es débil, la plataforma no arranca con `DEBUG=False`: es a propósito.

---

## Camino A · Render con Blueprint (recomendado)

El archivo `render.yaml` ya define todo: la web, la base de datos PostgreSQL, el Redis del tiempo real
y un disco de 2 GB para fotos y soportes. Render lo lee y crea todo junto.

1. Sube el proyecto a un repositorio **privado** de GitHub (ver "Subir a GitHub" abajo).
2. Entra a https://dashboard.render.com, regístrate **con tu cuenta de GitHub** y agrega una tarjeta.
3. **New → Blueprint** → elige el repositorio → Render muestra los 3 recursos que va a crear.
4. Llena las variables que pide (las marcadas en `render.yaml` con `sync: false`):

   | Variable | Qué poner |
   |---|---|
   | `DIRECTOR_EMAIL` | correo de la directora (será la primera cuenta) |
   | `DIRECTOR_PASSWORD` | contraseña inicial, mínimo 10 caracteres (se cambia al entrar) |
   | `ALLOWED_HOSTS` | déjalo vacío al inicio; luego `manitasunidas.org,www.manitasunidas.org` |
   | `EMAIL_HOST_USER` / `EMAIL_HOST_PASSWORD` | Gmail de la fundación + contraseña de aplicación |
   | `DEFAULT_FROM_EMAIL` | `Fundación Manitas Unidas <correo@gmail.com>` |
   | `ADMINS` | correo que recibe avisos de errores |
   | `DAILY_API_KEY` | llave de Daily.co (si la pones, cambia `VIDEO_PROVEEDOR` a `daily`) |

   Si no tienes aún el correo, déjalo vacío: la plataforma funciona y solo no envía invitaciones.
5. **Apply**. En 5–10 minutos queda en `https://fmu-plataforma.onrender.com`.
   - Prueba `https://fmu-plataforma.onrender.com/salud/` → debe decir `"estado": "ok"`.
   - Entra con `DIRECTOR_EMAIL` / `DIRECTOR_PASSWORD`, cambia la contraseña e invita al equipo.
6. Dominio propio: en el servicio web → *Settings → Custom Domains* → agrega el dominio, copia los
   registros DNS en tu registrador y luego pon el dominio en `ALLOWED_HOSTS`. El HTTPS es automático.

**Costo aproximado:** web 7 USD + disco 0,50 USD + PostgreSQL 6 USD + Redis gratis ≈ **13,5 USD/mes**.
Cada `git push` a la rama principal vuelve a desplegar solo (las migraciones corren antes de arrancar).

> No ejecutes `datos_demo` en producción: crea cuentas con contraseña pública.

### Subir a GitHub (desde la carpeta del proyecto)

Con **GitHub Desktop**: *File → Add local repository* → elige la carpeta → *create a repository* →
*Publish repository* con **"Keep this code private"** marcado.

Con la terminal:

```bash
git init -b main
git add .
git commit -m "Plataforma Fundación Manitas Unidas"
git remote add origin https://github.com/TU_USUARIO/manitas-unidas-web.git
git push -u origin main
```

### Railway (alternativa)

Un servicio de Postgres, uno de Redis y uno web desde el repositorio; el `Procfile` trae los comandos.
Agrega un volumen montado en `/var/data` y las mismas variables (`MEDIA_ROOT=/var/data/media`,
`PRIVADO_ROOT=/var/data/privado`), y ejecuta `python manage.py crear_director` una vez.

---

## Camino B · Docker (cualquier servidor con Docker)

```bash
# en el servidor, dentro de la carpeta del proyecto
cp .env.example .env          # y completa los valores de producción
echo "POSTGRES_PASSWORD=una-clave-larga" >> .env
docker compose up -d --build
docker compose exec web python manage.py createsuperuser
```

Esto levanta PostgreSQL, Redis y la plataforma en el puerto 8000. Pon delante el nginx de `deploy/nginx.conf`
(o Caddy) para tener HTTPS y servir las fotos.

---

## Camino C · Servidor propio (Ubuntu 24.04)

```bash
# 1. Paquetes
sudo apt update && sudo apt install -y python3-venv python3-dev postgresql redis-server nginx certbot python3-certbot-nginx

# 2. Base de datos
sudo -u postgres createuser fmu -P          # te pide una contraseña
sudo -u postgres createdb manitas_unidas -O fmu

# 3. Código
sudo useradd -m fmu
sudo mkdir -p /srv/manitas-unidas-web && sudo chown fmu /srv/manitas-unidas-web
# copia el proyecto a /srv/manitas-unidas-web (git clone, scp o WinSCP)
cd /srv/manitas-unidas-web
sudo -u fmu python3 -m venv venv
sudo -u fmu venv/bin/pip install -r requirements.txt
sudo -u fmu nano .env                       # variables de producción (DATABASE_URL=postgres://fmu:clave@localhost:5432/manitas_unidas, REDIS_URL=redis://localhost:6379/0)
sudo -u fmu venv/bin/python manage.py migrate
sudo -u fmu venv/bin/python manage.py collectstatic --noinput
sudo -u fmu venv/bin/python manage.py createsuperuser

# 4. Servicio que arranca solo
sudo cp deploy/fmu.service /etc/systemd/system/ && sudo systemctl enable --now fmu

# 5. nginx + HTTPS
sudo cp deploy/nginx.conf /etc/nginx/sites-available/manitasunidas
sudo ln -s /etc/nginx/sites-available/manitasunidas /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d manitasunidas.org -d www.manitasunidas.org
```

Para actualizar después de un cambio:

```bash
cd /srv/manitas-unidas-web && git pull   # o copia los archivos nuevos
sudo -u fmu venv/bin/pip install -r requirements.txt
sudo -u fmu venv/bin/python manage.py migrate
sudo -u fmu venv/bin/python manage.py collectstatic --noinput
sudo systemctl restart fmu
```

---

## Después de subirla: lista de chequeo

- [ ] `https://tu-dominio/salud/` responde `{"estado": "ok", ...}`
- [ ] Entra a `/admin`, revisa que la directora tenga rol **Director(a)**.
- [ ] Desde **Usuarios y equipo** invita a los mentores y al contador (¿llega el correo?).
- [ ] Prueba el chat y una videollamada entre dos celulares.
- [ ] Prueba el QR de asistencia con un celular.
- [ ] Revisa la **política de datos** (`/privacidad/`) con la representante legal.
- [ ] **No** ejecutes `datos_demo` en producción (crea usuarios con clave pública).
- [ ] Programa los respaldos (abajo).

## Copias de seguridad

```bash
python manage.py respaldo --conservar 14
```

Genera `respaldos/fmu_AAAAMMDD_HHMM.zip` con la base de datos, las fotos y los soportes contables.
En el servidor propio, prográmalo todas las noches con `sudo crontab -u fmu -e`:

```
30 2 * * * cd /srv/manitas-unidas-web && venv/bin/python manage.py respaldo --conservar 14
```

**Copia esos .zip fuera del servidor** (Google Drive de la fundación o un disco externo) al menos una vez por semana.
Contienen datos personales: guárdalos con acceso restringido.

Para restaurar en un servidor nuevo: `python manage.py migrate` y luego
`python manage.py respaldo --restaurar respaldos/fmu_XXXX.zip`.

## Seguridad incluida

- HTTPS obligatorio, HSTS y cookies seguras cuando `DEBUG=False`.
- Contraseñas cifradas (PBKDF2) y bloqueo de 15 minutos tras 5 intentos fallidos de ingreso.
- Permisos por rol en cada pantalla; los soportes contables están en una carpeta privada que nunca se publica.
- Protección CSRF, contra clickjacking y contra la inyección de código en el chat.
- Los errores de servidor llegan por correo a `ADMINS`.

## Seguridad adicional (noviembre 2026)

| Qué | Cómo funciona | Variable para ajustarlo |
|---|---|---|
| Anti-robots en formularios públicos | Trampa invisible + tiempo mínimo de 3 s + máximo 5 envíos por hora por conexión (preinscripción, registro, recuperar contraseña) | `ANTISPAM_ACTIVO` (True) |
| Aprobación de cuentas nuevas | Quien se registra solo queda "en revisión": puede escribirle al equipo, pero no a la comunidad, y su emprendimiento no sale en la vitrina hasta que la Directora lo aprueba en **Usuarios y equipo → Por aprobar** | `REGISTRO_REQUIERE_APROBACION` (True) |
| Límite del chat | 8 mensajes cada 10 s y 30 por minuto por persona | — |
| Sesiones cortas | Directora y Contador: la sesión se cierra tras 2 h sin uso (los demás, 2 semanas) | `SESION_SENSIBLE_SEGUNDOS` (7200) |
| Verificación en dos pasos | Opcional para el equipo, en **Mi perfil**. Si alguien pierde el celular: la Directora la quita desde su cuenta, o en la consola `python manage.py quitar_dos_pasos correo@...` | — |
| Auditoría | **Auditoría** (solo Directora): cambios de rol, cuentas, aprobaciones, movimientos financieros, mensajes retirados, bloqueos de ingreso | — |
| Política de contenido (CSP) y permisos | El navegador solo ejecuta scripts de la propia plataforma; cámara y micrófono solo para ella | — |
| Pruebas automáticas | `.github/workflows/pruebas.yml`: en cada `git push` GitHub corre las 100 pruebas con PostgreSQL y Redis | — |
