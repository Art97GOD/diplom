FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Системные библиотеки для WeasyPrint (PDF-экспорт) и шрифты кириллицы
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libcairo2 \
    libgdk-pixbuf-2.0-0 \
    libffi-dev \
    shared-mime-info \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Статика собирается на этапе сборки образа
RUN SECRET_KEY=docker-build-key python manage.py collectstatic --noinput

RUN mkdir -p /app/data /app/media
ENV DB_ENGINE=sqlite \
    DB_NAME=/app/data/db.sqlite3 \
    ALLOWED_HOSTS=* \
    DEBUG=True \
    SECRET_KEY=docker-insecure-change-me

EXPOSE 8000

CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py seed_demo && python manage.py runserver 0.0.0.0:8000"]
