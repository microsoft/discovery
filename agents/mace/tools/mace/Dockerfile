# Recovered from exampleagentsacr.azurecr.io/mace:0.1.0 (built 2026-11-01). Base image inferred from the build history.
FROM pytorch/pytorch:2.2.2-cuda12.1-cudnn8-runtime
ENV DEBIAN_FRONTEND=noninteractive OMP_NUM_THREADS=2 PYTHONUNBUFFERED=1 TMPDIR=/workdir
ENV PYTHONPATH=/app HOME=/home/appuser XDG_CACHE_HOME=/cache TORCH_HOME=/cache/torch MPLCONFIGDIR=/cache/matplotlib
RUN mkdir -p /app /workdir /output /opt/models /opt/licenses && apt-get update && apt-get install -y --no-install-recommends git curl build-essential && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /app/requirements.txt
RUN python3 -m pip install --no-cache-dir -r /app/requirements.txt && git clone --filter=blob:none --no-checkout https://github.com/ACEsuit/mace.git /opt/mace && cd /opt/mace && git sparse-checkout set --no-cone '/*' '!/mace/calculators/foundations_models/' && git fetch --depth 1 --filter=blob:none origin 0bcbdb6b7d81cd0c121ec92cf1e6a0c3cba1a6e7 && git checkout --detach FETCH_HEAD && python3 -m pip install --no-cache-dir --no-build-isolation -c /app/requirements.txt . && cp LICENSE.md /opt/licenses/mace-MIT.txt
RUN curl --fail --location --retry 3 https://github.com/ACEsuit/mace-mp/releases/download/mace_mp_0/2023-12-10-mace-128-L0_energy_epoch-249.model --output /opt/models/mace-mp0-small.model && echo "2ddb079cee0e131eaaf6912ba581b394551ead283e95c99cfe78c605d10b5736 /opt/models/mace-mp0-small.model" | sha256sum -c - && curl --fail --location https://raw.githubusercontent.com/ACEsuit/mace-mp/16a9f178706ce053f3ca8531efbab00a305d0854/LICENSE --output /opt/licenses/mace-mp0-MIT.txt && curl --fail --location https://raw.githubusercontent.com/ACEsuit/mace-mp/16a9f178706ce053f3ca8531efbab00a305d0854/README.md --output /opt/licenses/mace-foundation-model-card.txt
COPY app/ /app/
RUN useradd --create-home --uid 10001 appuser && mkdir -p /input /output /workdir /cache && chown -R appuser:appuser /input /output /workdir /cache /home/appuser
USER appuser
WORKDIR /workdir
RUN python3 -c "import pathlib, mace_utils, runtime_utils; assert pathlib.Path.cwd() != pathlib.Path('/app'); assert pathlib.Path(mace_utils.__file__).parent == pathlib.Path('/app'); assert pathlib.Path(runtime_utils.__file__).parent == pathlib.Path('/app')"
RUN python3 /app/build_smoke.py
CMD ["/bin/bash"]
