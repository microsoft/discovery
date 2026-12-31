# Recovered from exampleagentsacr.azurecr.io/cryodrgn:0.1.0 (built 2026-11-01). Base image inferred from the build history.
FROM pytorch/pytorch:2.6.0-cuda12.4-cudnn9-runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app MPLBACKEND=Agg OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 HOME=/home/appuser
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
RUN git init /opt/src/cryodrgn && cd /opt/src/cryodrgn && git remote add origin https://github.com/ml-struct-bio/cryodrgn.git && git fetch --depth 1 origin refs/tags/4.3.1:refs/tags/4.3.1 && test "$(git rev-parse 4.3.1)" = 1a9d9d5e45600b612cc5f57dee67bc3840d43494 && test "$(git rev-parse '4.3.1^{}')" = 6273c8f3b6c2b76f68a721e465e9f7ef1b69610e && git checkout --detach 6273c8f3b6c2b76f68a721e465e9f7ef1b69610e
COPY constraints.txt /app/constraints.txt
RUN python3 -m pip install --no-cache-dir -c /app/constraints.txt /opt/src/cryodrgn && python3 -m pip check
COPY app/ /app/
RUN cd / && python3 /app/build_smoke.py && python3 -c "import cryodrgn_utils"
RUN groupadd --gid 1000 appuser && useradd --uid 1000 --gid 1000 --create-home --shell /bin/bash appuser && mkdir -p /input /output /workdir /cache && chown -R 1000:1000 /app /input /output /workdir /cache /home/appuser
USER appuser
WORKDIR /workdir
CMD ["/bin/bash"]
