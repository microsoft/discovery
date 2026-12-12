# Recovered from exampleagentsacr.azurecr.io/deepmd-kit:0.1.0 (built 2026-11-01). Base image inferred from the build history.
FROM pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime
ENV DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1 TMPDIR=/workdir OMP_NUM_THREADS=2 DP_INTRA_OP_PARALLELISM_THREADS=2 DP_INTER_OP_PARALLELISM_THREADS=1 NUM_WORKERS=0 DP_VARIANT=cuda DP_ENABLE_TENSORFLOW=0 DP_ENABLE_PYTORCH=1 CUDAToolkit_ROOT=/usr/local/cuda CMAKE_CUDA_ARCHITECTURES=90
ENV PYTHONPATH=/app HOME=/home/appuser XDG_CACHE_HOME=/cache TORCH_HOME=/cache/torch MPLCONFIGDIR=/cache/matplotlib
RUN mkdir -p /app /workdir /output /opt/licenses && apt-get update && apt-get install -y --no-install-recommends git build-essential && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /app/requirements.txt
RUN python3 -m pip install --no-cache-dir -r /app/requirements.txt && git clone https://github.com/deepmodeling/deepmd-kit.git /opt/deepmd-kit && cd /opt/deepmd-kit && git checkout e695a91ca6f7a1c9c830ab1c58b7b7a05db3da23 && git submodule update --init --recursive && python3 -m pip install --no-cache-dir --no-build-isolation --config-settings=cmake.define.CMAKE_CUDA_ARCHITECTURES=90 -c /app/requirements.txt . && cp LICENSE /opt/licenses/DeePMD-kit-LGPL-3.0.txt
COPY app/ /app/
RUN useradd --create-home --uid 10001 appuser && mkdir -p /input /output /workdir /cache && chown -R appuser:appuser /input /output /workdir /cache /home/appuser
USER appuser
WORKDIR /workdir
RUN python3 -c "import pathlib, deepmd_kit_utils, runtime_utils; assert pathlib.Path.cwd() != pathlib.Path('/app'); assert pathlib.Path(deepmd_kit_utils.__file__).parent == pathlib.Path('/app'); assert pathlib.Path(runtime_utils.__file__).parent == pathlib.Path('/app')"
RUN python3 /app/build_smoke.py
CMD ["/bin/bash"]
