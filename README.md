# Fundación Manitas Unidas – Plataforma web

Plataforma web de la Fundación Manitas Unidas (Montería, Córdoba).
Hecha con **Django + PostgreSQL**. En desarrollo usa SQLite para que arranque sin instalar nada más.

## Cómo correrlo en tu PC (Windows + VS Code)

1. Abre esta carpeta en VS Code (`Archivo > Abrir carpeta…`).
2. Abre una terminal (`Ctrl + ñ`) y ejecuta:

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py datos_demo      # opcional: usuarios y preinscripciones de prueba
python manage.py runserver
```

3. Abre http://127.0.0.1:8000 para ver la página pública,
   http://127.0.0.1:8000/cuentas/ingresar/ para entrar a la plataforma
   y http://127.0.0.1:8000/admin para la administración avanzada.

> **Si ya habías corrido `migrate` con una versión anterior**, borra el archivo `db.sqlite3`
> y vuelve a correr `python manage.py migrate` y `python manage.py datos_demo`.

Páginas nuevas de la fase 3: http://127.0.0.1:8000/vitrina/ (pública) y, dentro del panel,
«Mi emprendimiento» (emprendedores) o «Emprendimientos» (equipo, con informe PDF y Excel).
Las fotos que suben los emprendedores se guardan en la carpeta `media/` (se crea sola).

### Usuarios de prueba (`datos_demo`)

Clave para todos: `Demo#2026`

| Correo | Rol |
|---|---|
| director@demo.fmu | Director(a) |
| mentora@demo.fmu / mentor@demo.fmu | Mentor(a) |
| contador@demo.fmu | Contador(a) |
| emprendedora@demo.fmu / emprendedor@demo.fmu (y emprendedora2, emprendedor3, emprendedora4) | Emprendedor(a) con emprendimiento de prueba |

Los correos (invitaciones, recuperar contraseña) se imprimen en la terminal mientras no configures un correo real en `.env`.

> Si PowerShell no deja activar el entorno: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

Extensiones recomendadas en VS Code: **Python** (Microsoft) y **Django** (Baptiste Darthenay).

## Chat en tiempo real

- `python manage.py runserver` ya arranca con **Daphne**, el servidor que maneja las conexiones en vivo (WebSockets).
  No tienes que instalar nada más para probarlo en tu PC.
- Para probar el chat en vivo abre **dos navegadores distintos** (o uno normal y otro en modo incógnito),
  entra con dos usuarios de prueba y escríbanse.
- **En producción** (servidor real con varios procesos) instala Redis y agrega en `.env`:
  `REDIS_URL=redis://localhost:6379/0`. En Windows puedes usar Memurai o Docker (`docker run -p 6379:6379 redis`).
- Si por algo el WebSocket no conecta, el chat sigue funcionando: envía por HTTP y revisa mensajes nuevos cada 5 segundos.

## Videollamadas

Flujo: el emprendedor entra a **Pedir ayuda**, elige el tema → a todo el equipo marcado como **Disponible** le suena
un aviso de "llamada entrante" en cualquier pantalla → el primero que toca **Atender** se queda con la llamada
(los demás ven que ya fue tomada) → los dos entran a la sala dentro de la plataforma → al finalizar,
el mentor guarda notas privadas y el emprendedor califica con estrellas. Las solicitudes que nadie atiende se
vencen a los 30 minutos.

Proveedor de video (en `.env`):

| Opción | Configuración | Notas |
|---|---|---|
| Jitsi (por defecto) | `VIDEO_PROVEEDOR=jitsi` y `JITSI_DOMINIO=meet.jit.si` | Sin llaves, sirve para **probar**. Ojo: el servidor público meet.jit.si corta las llamadas incrustadas en otros sitios a los **5 minutos**. Para uso real usen JaaS de 8x8 (gratis hasta 25 usuarios/mes) o un Jitsi propio. |
| Daily.co (recomendado para producción) | `VIDEO_PROVEEDOR=daily` y `DAILY_API_KEY=...` | 10.000 minutos gratis al mes. Salas privadas que se vencen solas y acceso con token por persona. |

Para probarlo: abre dos navegadores, entra con `emprendedora@demo.fmu` (pide ayuda) y `mentora@demo.fmu`
(le suena el aviso y atiende). El navegador pedirá permiso para la cámara y el micrófono.

## Talleres

- **Equipo (director/mentor):** Talleres → «Programar taller». Puede anunciarlo en la comunidad (mensaje en el chat + aviso a todos).
- **Cupos:** cuando se llenan, la gente queda en lista de espera; si alguien cancela, el primero en espera entra solo y recibe un aviso.
- **Asistencia el día del taller:** abre «Pantalla QR de asistencia» y proyéctala. Cada asistente escanea con su celular
  (debe tener sesión iniciada) y queda registrado; el contador sube en vivo. También se puede marcar a mano en la lista.
  El registro por QR abre 30 minutos antes y cierra 1 hora después.
  ⚠️ Para que los celulares abran el QR, el servidor debe ser accesible desde la red (en tu PC: `python manage.py runserver 0.0.0.0:8000`
  y agrega la IP de tu PC en `ALLOWED_HOSTS`; en producción funciona directo con el dominio).
- **Constancia PDF:** quienes asistieron la descargan cuando el taller termina.
- Página pública: http://127.0.0.1:8000/talleres/ (y una sección «Próximos talleres» en la página de inicio).

## Finanzas

- Solo **Director(a)** y **Contador(a)** ven el menú Finanzas.
- Cada movimiento recibe un consecutivo (`ING-00001`, `EGR-00001`). **No se borran**: se anulan con motivo, y queda quién y cuándo.
- Los **soportes** (facturas, recibos) se guardan en la carpeta `privado/`, fuera de `media/`, y solo se descargan con permiso.
  Haz copia de seguridad de esa carpeta junto con la base de datos.
- Reportes del mes, del año o de todo el historial en **PDF** (para la junta o la asamblea) y **Excel** (para contabilidad).
- **Constancia de donación** en PDF para donaciones y patrocinios. ⚠️ Acredita que se recibió el aporte; el certificado
  para el beneficio tributario del donante debe firmarlo el revisor fiscal o contador público según la norma vigente.

## Indicadores de impacto

Panel → **Impacto** (directora y mentores): emprendedores, emprendimientos por sector y etapa, talleres, horas de
formación, asistencia, videollamadas, satisfacción, comunidad y uso de los recursos (solo directora).
Botón **Informe de impacto (PDF)** para asamblea, junta, convocatorias y donantes.

## Subir a internet

Todo está en **[DESPLIEGUE.md](DESPLIEGUE.md)**: Render/Railway, Docker o servidor propio, variables de entorno,
HTTPS, correo, copias de seguridad (`python manage.py respaldo`) y lista de chequeo.

## Pruebas automáticas

```powershell
python manage.py test
```

81 pruebas que revisan permisos, flujos, tiempo real, reportes y seguridad.

## Pasar a PostgreSQL

1. Instala PostgreSQL y crea la base `manitas_unidas`.
2. En `.env` descomenta `DATABASE_URL=postgres://postgres:tu_clave@localhost:5432/manitas_unidas`.
3. Ejecuta `python manage.py migrate`.

## Estructura

```
config/            Configuración del proyecto (settings, urls)
apps/core/         Página pública + formulario de preinscripción
apps/cuentas/      Usuario con roles, login, registro, perfil, contraseñas
apps/panel/        Panel por rol, usuarios y equipo, preinscripciones
apps/emprendimientos/  Emprendimientos, productos, vitrina pública, informes PDF y CSV
apps/chat/         Chat en tiempo real (comunidad, mensajes directos, grupos) con historial
apps/videollamadas/  Solicitudes de ayuda por videollamada, avisos al equipo, sala, notas y calificación
apps/talleres/     Talleres, inscripciones con lista de espera, asistencia por QR y constancias PDF
apps/finanzas/     Ingresos, egresos, donantes, soportes privados, informes PDF/Excel y constancias de donación
deploy/            nginx y systemd para servidor propio · Dockerfile, docker-compose.yml y Procfile en la raíz
  templates/core/  HTML (inicio, privacidad)
  static/core/     CSS, JS e imágenes (logo de la fundación)
```

## Estado y hoja de ruta

| Fase | Módulo | Estado |
|---|---|---|
| 1 | Página pública + preinscripción con consentimiento Ley 1581 | ✅ Hecho |
| 2 | Cuentas y roles (Director, Mentor, Contador, Emprendedor), login seguro, panel por rol | ✅ Hecho |
| 3 | Emprendimientos, productos, vitrina pública, informe PDF y exportación a Excel | ✅ Hecho |
| 4 | Chat en tiempo real con historial guardado: comunidad, mensajes directos, grupos, moderación, avisos | ✅ Hecho |
| 5 | Videollamadas: solicitud → aviso en vivo al equipo → el primero que acepta atiende en la plataforma (Jitsi / Daily.co) | ✅ Hecho |
| 6 | Talleres: inscripción con cupos y lista de espera, asistencia por QR, constancias PDF, página pública | ✅ Hecho |
| 7 | Finanzas: ingresos, egresos, donantes y proveedores, soportes privados, tablero, informes PDF/Excel, constancia de donación | ✅ Hecho |
| 8 | Indicadores de impacto + informe PDF, seguridad de producción, respaldos, Docker y guía de despliegue | ✅ Hecho |

## Pendiente por confirmar con la fundación

- Fotos reales de talleres y emprendedores (con autorización) para reemplazar la imagen ilustrativa del hero.
- Historias reales con nombre y foto (con consentimiento) para la sección "Historias".
- Links de Facebook, Instagram y número de WhatsApp institucional (van en `.env`).
- Revisión de la política de tratamiento de datos por el representante legal.
