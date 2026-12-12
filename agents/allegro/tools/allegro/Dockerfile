# Recovered from exampleagentsacr.azurecr.io/allegro:0.1.0 (built 2026-11-01). Base image inferred from the build history.
FROM pytorch/pytorch:2.2.2-cuda12.1-cudnn8-runtime
ENV DEBIAN_FRONTEND=noninteractive OMP_NUM_THREADS=2 PYTHONUNBUFFERED=1 TMPDIR=/workdir
ENV PYTHONPATH=/app HOME=/home/appuser XDG_CACHE_HOME=/cache TORCH_HOME=/cache/torch MPLCONFIGDIR=/cache/matplotlib
RUN mkdir -p /app /workdir /output /opt/licenses && apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /app/requirements.txt
RUN python3 -m pip install --no-cache-dir -r /app/requirements.txt && git clone https://github.com/mir-group/nequip.git /opt/nequip && cd /opt/nequip && git checkout d3a7763228baf89c28506098d06254011440fc9b && python3 -m pip install --no-cache-dir --no-build-isolation -c /app/requirements.txt . && cp LICENSE /opt/licenses/NequIP-MIT.txt && git clone https://github.com/mir-group/allegro.git /opt/allegro && cd /opt/allegro && git checkout 0cb3ec86a5850d105b95f36171460d9cadbdf401 && python3 -m pip install --no-cache-dir --no-build-isolation -c /app/requirements.txt . && cp LICENSE /opt/licenses/Allegro-MIT.txt
COPY app/ /app/
RUN useradd --create-home --uid 10001 appuser && mkdir -p /input /output /workdir /cache && chown -R appuser:appuser /input /output /workdir /cache /home/appuser
USER appuser
WORKDIR /workdir
RUN python3 -c "import pathlib, allegro_utils, runtime_utils; assert pathlib.Path.cwd() != pathlib.Path('/app'); assert pathlib.Path(allegro_utils.__file__).parent == pathlib.Path('/app'); assert pathlib.Path(runtime_utils.__file__).parent == pathlib.Path('/app')"
RUN python3 /app/build_smoke.py
CMD ["/bin/bash"]
