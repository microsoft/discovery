# Recovered from exampleagentsacr.azurecr.io/matgl:0.1.0 (built 2026-11-01). Base image inferred from the build history.
FROM pytorch/pytorch:2.2.0-cuda12.1-cudnn8-runtime
ENV DEBIAN_FRONTEND=noninteractive DGLBACKEND=pytorch OMP_NUM_THREADS=2 PYTHONUNBUFFERED=1 TMPDIR=/workdir
ENV PYTHONPATH=/app HOME=/home/appuser XDG_CACHE_HOME=/cache TORCH_HOME=/cache/torch MPLCONFIGDIR=/cache/matplotlib
RUN mkdir -p /app /workdir /output /opt/models /opt/licenses && apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /app/requirements.txt
RUN python3 -m pip install --no-cache-dir -r /app/requirements.txt && git clone https://github.com/materialsvirtuallab/matgl.git /opt/matgl && cd /opt/matgl && git checkout b9f2e02656fcdada7a864f2ec91662426b4431ea && python3 -m pip install --no-cache-dir --no-build-isolation -c /app/requirements.txt . && cp -r pretrained_models/M3GNet-MP-2021.2.8-PES /opt/models/M3GNet-MP-2021.2.8-PES && cp LICENSE /opt/licenses/MatGL-BSD-3-Clause.txt && cp pretrained_models/M3GNet-MP-2021.2.8-PES/README.md /opt/licenses/MatGL-model-card.txt && cp requirements.txt /opt/licenses/MatGL-1.0.0-tested-dependencies.txt && python3 -c "import urllib.request; urllib.request.urlretrieve('https://raw.githubusercontent.com/dmlc/dgl/6e2c0f489ba4cfae4614d6f07da41e0ecd36b226/LICENSE','/opt/licenses/DGL-Apache-2.0.txt')"
COPY app/ /app/
RUN useradd --create-home --uid 10001 appuser && mkdir -p /input /output /workdir /cache && chown -R appuser:appuser /input /output /workdir /cache /home/appuser
USER appuser
WORKDIR /workdir
RUN python3 -c "import pathlib, matgl_utils, runtime_utils; assert pathlib.Path.cwd() != pathlib.Path('/app'); assert pathlib.Path(matgl_utils.__file__).parent == pathlib.Path('/app'); assert pathlib.Path(runtime_utils.__file__).parent == pathlib.Path('/app')"
RUN python3 -m pip check && python3 /app/build_smoke.py
CMD ["/bin/bash"]
