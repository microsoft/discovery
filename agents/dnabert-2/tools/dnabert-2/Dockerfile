# Recovered from exampleagentsacr.azurecr.io/dnabert-2:0.1.0 (built 2026-11-01). Base image inferred from the build history.
FROM pytorch/pytorch:2.6.0-cuda12.4-cudnn9-runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app OMP_NUM_THREADS=1 HOME=/home/appuser HF_HOME=/cache/huggingface HF_HUB_DISABLE_TELEMETRY=1
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
RUN git init /opt/src/dnabert-2 && cd /opt/src/dnabert-2 && git remote add origin https://github.com/MAGICS-LAB/DNABERT_2.git && git config remote.origin.promisor true && git config remote.origin.partialclonefilter blob:none && git fetch --depth 1 --filter=blob:none origin f25bed9ee20db966dff39e5c1571249d04e36404 && git sparse-checkout init --cone && git checkout --detach FETCH_HEAD
RUN python3 -m pip install --no-cache-dir transformers==4.28.1 tokenizers==0.13.3 einops==0.8.1 numpy==1.26.4 && python3 -m pip check
COPY app/ /app/
RUN python3 /app/provision_artifacts.py && python3 /app/native_adapter.py
ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
COPY app/ /app/
RUN cd / && python3 /app/build_smoke.py && python3 -c "import dnabert_2_utils"
RUN groupadd --gid 1000 appuser && useradd --uid 1000 --gid 1000 --create-home --shell /bin/bash appuser && mkdir -p /input /output /workdir /cache && chown -R 1000:1000 /app /input /output /workdir /cache /home/appuser
USER appuser
WORKDIR /workdir
CMD ["/bin/bash"]
