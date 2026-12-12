# Recovered from exampleagentsacr.azurecr.io/geneformer:0.1.0 (built 2026-11-01). Base image inferred from the build history.
FROM pytorch/pytorch:2.6.0-cuda12.4-cudnn9-runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app MPLBACKEND=Agg OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 HOME=/home/appuser HF_HOME=/cache/huggingface HF_HUB_DISABLE_TELEMETRY=1
RUN apt-get update && apt-get install -y --no-install-recommends build-essential ca-certificates && rm -rf /var/lib/apt/lists/*
COPY app/ /app/
RUN python3 -m pip install --no-cache-dir huggingface-hub==0.29.3 && python3 /app/provision_source.py && python3 -m pip install --no-cache-dir -c /app/constraints.txt /opt/src/geneformer && python3 -m pip check
COPY app/ /app/
ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
RUN cd / && python3 /app/build_smoke.py && python3 -c "import geneformer_utils"
RUN groupadd --gid 1000 appuser && useradd --uid 1000 --gid 1000 --create-home --shell /bin/bash appuser && mkdir -p /input /output /workdir /cache && chown -R 1000:1000 /app /input /output /workdir /cache /home/appuser
USER appuser
WORKDIR /workdir
CMD ["/bin/bash"]
