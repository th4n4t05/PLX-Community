FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN groupadd --gid 10001 plx && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin plx
COPY requirements.txt requirements.lock ./
RUN python -m pip install --upgrade pip==26.3 && python -m pip install --no-cache-dir -r requirements.txt -r requirements.lock && python -m pip check
COPY manage.py .
COPY plx/ plx/
COPY portal/ portal/
COPY templates/ templates/
COPY static/ static/
COPY scripts/db_tools.py scripts/daily_backup.py scripts/test_avatar_local.py scripts/migration_rehearsal.py scripts/
RUN apt-get update && apt-get install -y --no-install-recommends gettext \
    && PLX_BUILD_STATIC=1 python manage.py compilemessages -l en \
    && apt-get purge -y --auto-remove gettext && rm -rf /var/lib/apt/lists/*
RUN PLX_BUILD_STATIC=1 python manage.py collectstatic --noinput
USER 10001:10001
EXPOSE 8000
CMD ["gunicorn", "plx.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "2", "--timeout", "30", "--access-logfile", "-", "--error-logfile", "-", "--access-logformat", "%(m)s %(U)s %(s)s %(D)s"]
