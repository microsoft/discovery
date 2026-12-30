FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MPLCONFIGDIR=/tmp
WORKDIR /app
COPY requirements.txt ./
# Every wheel, including transitive dependencies, is pinned by hash (generated with pip-compile 7.4.1).
RUN python -m pip install --disable-pip-version-check --no-cache-dir --only-binary=:all: --require-hashes -r requirements.txt \
    && mkdir -p /input /output && chown 10001:10001 /output
COPY action.py ./
USER 10001:10001
ENTRYPOINT ["python", "/app/action.py"]
# PySCF and OpenFermion are Apache-2.0; NumPy and SciPy are BSD-3-Clause. Licences ship in the installed wheels.
