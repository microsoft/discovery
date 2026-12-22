# Recovered from exampleagentsacr.azurecr.io/cellpose:0.1.0 (built 2026-11-01). Base image inferred from the build history.
FROM pytorch/pytorch:2.6.0-cuda12.4-cudnn9-runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app MPLBACKEND=Agg OMP_NUM_THREADS=1 HOME=/home/appuser CELLPOSE_LOCAL_MODELS_PATH=/opt/models/cellpose
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates libglib2.0-0 && rm -rf /var/lib/apt/lists/*
RUN git init /opt/src/cellpose && cd /opt/src/cellpose && git remote add origin https://github.com/MouseLand/cellpose.git && git config remote.origin.promisor true && git config remote.origin.partialclonefilter blob:none && git fetch --depth 1 --filter=blob:none origin a54cb48849b7e225a81e8e43dcb042d42427f543 && git sparse-checkout init --cone && git sparse-checkout set cellpose && git checkout --detach FETCH_HEAD
COPY constraints.txt /app/constraints.txt
RUN python3 -m pip install --no-cache-dir -c /app/constraints.txt cellpose==4.2.1.1 && python3 -m pip check
COPY app/ /app/
RUN python3 /app/provision_model.py
COPY app/ /app/
RUN cd / && python3 /app/build_smoke.py && python3 -c "import cellpose_utils"
RUN groupadd --gid 1000 appuser && useradd --uid 1000 --gid 1000 --create-home --shell /bin/bash appuser && mkdir -p /input /output /workdir /cache && chown -R 1000:1000 /app /input /output /workdir /cache /home/appuser
USER appuser
WORKDIR /workdir
CMD ["/bin/bash"]
