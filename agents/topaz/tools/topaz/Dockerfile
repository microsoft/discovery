# Recovered from exampleagentsacr.azurecr.io/topaz:0.1.0 (built 2026-11-01). Base image inferred from the build history.
FROM pytorch/pytorch:2.6.0-cuda12.4-cudnn9-runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app MPLBACKEND=Agg OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 HOME=/home/appuser
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
RUN git init /opt/src/topaz && cd /opt/src/topaz && git remote add origin https://github.com/tbepler/topaz.git && git fetch --depth 1 origin 58fe52370f4accb8215525df2ea8f2c7ee6d340a && git checkout --detach FETCH_HEAD
COPY constraints.txt /app/constraints.txt
RUN python3 -m pip install --no-cache-dir -c /app/constraints.txt /opt/src/topaz && python3 -m pip check
COPY app/ /app/
RUN cd / && python3 /app/build_smoke.py && python3 -c "import topaz_utils"
RUN groupadd --gid 1000 appuser && useradd --uid 1000 --gid 1000 --create-home --shell /bin/bash appuser && mkdir -p /input /output /workdir /cache && chown -R 1000:1000 /app /input /output /workdir /cache /home/appuser
USER appuser
WORKDIR /workdir
CMD ["/bin/bash"]
