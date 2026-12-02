FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
# pg_dump/pg_restore/psql are required for an operator-run PostgreSQL recovery.
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-client && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN useradd --create-home --uid 10001 aiceo
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY aiceo /app/aiceo
COPY static /app/static
COPY database /app/database
RUN mkdir -p /app/data/artifacts && chown -R aiceo:aiceo /app/data
USER aiceo
EXPOSE 8000
CMD ["uvicorn", "aiceo.api:app", "--host", "0.0.0.0", "--port", "8000"]
