FROM python:3.12-slim@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b
LABEL com.azure.containerizationassist.createdby="containerization-assist"
WORKDIR /app
COPY LICENSE .
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --uid 10001 --no-create-home appuser
COPY app/ .
USER 10001:10001
EXPOSE 8443
HEALTHCHECK --interval=30s --timeout=10s CMD ["python", "healthcheck.py"]
CMD ["gunicorn", "--bind", "0.0.0.0:8443", "--workers", "2", "--threads", "2", "--worker-tmp-dir", "/tmp", "--certfile", "/tls/tls.crt", "--keyfile", "/tls/tls.key", "--access-logfile", "-", "server:create_app()"]
