# Recovered from exampleagentsacr.azurecr.io/torchani:0.1.0 (built 2026-11-01). Base image inferred from the build history.
FROM pytorch/pytorch:2.2.2-cuda12.1-cudnn8-runtime
ENV DEBIAN_FRONTEND=noninteractive OMP_NUM_THREADS=2 PYTHONUNBUFFERED=1 TMPDIR=/workdir
ENV PYTHONPATH=/app HOME=/home/appuser XDG_CACHE_HOME=/cache TORCH_HOME=/cache/torch MPLCONFIGDIR=/cache/matplotlib
RUN mkdir -p /app /workdir /output /opt/licenses && apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /app/requirements.txt
RUN python3 -m pip install --no-cache-dir -r /app/requirements.txt && git clone https://github.com/aiqm/torchani.git /opt/torchani && cd /opt/torchani && git checkout 17204c6dccf6210753bc8c0ca4c92278b60719c9 && python3 -m pip install --no-cache-dir --no-build-isolation -c /app/requirements.txt . && cp LICENSE /opt/licenses/torchani-MIT.txt && git clone https://github.com/aiqm/ani-model-zoo.git /opt/ani-model-zoo && cd /opt/ani-model-zoo && git checkout 3a3368bb1b6d3ae707235f7f1dedcbb7b8b8cbc2 && cp LICENSE /opt/licenses/ANI-model-zoo-MIT.txt && python3 -c "import pathlib,shutil,torchani; target=pathlib.Path(torchani.__file__).parent/'resources'; shutil.rmtree(target); shutil.copytree('/opt/ani-model-zoo/resources',target)"
COPY app/ /app/
RUN useradd --create-home --uid 10001 appuser && mkdir -p /input /output /workdir /cache && chown -R appuser:appuser /input /output /workdir /cache /home/appuser
USER appuser
WORKDIR /workdir
RUN python3 -c "import pathlib, torchani_utils, runtime_utils; assert pathlib.Path.cwd() != pathlib.Path('/app'); assert pathlib.Path(torchani_utils.__file__).parent == pathlib.Path('/app'); assert pathlib.Path(runtime_utils.__file__).parent == pathlib.Path('/app')"
RUN python3 /app/build_smoke.py
CMD ["/bin/bash"]
