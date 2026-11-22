# Imagen de producción – Fundación Manitas Unidas
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends libjpeg62-turbo zlib1g && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
# collectstatic necesita una SECRET_KEY de mentiras solo para construir
RUN DEBUG=False SECRET_KEY=solo-para-construir-la-imagen-xxxxxxxxxxxxxxxxxxxxxxxx python manage.py collectstatic --noinput

RUN useradd --create-home fmu && mkdir -p /app/media /app/privado && chown -R fmu /app/media /app/privado
USER fmu

EXPOSE 8000
CMD ["sh", "-c", "python manage.py migrate --noinput && daphne -b 0.0.0.0 -p 8000 config.asgi:application"]
