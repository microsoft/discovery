# Recovered from exampleagentsacr.azurecr.io/proteinmpnn:0.1.0 (built 2026-11-01). Base image inferred from the build history.
FROM pytorch/pytorch:2.2.1-cuda12.1-cudnn8-runtime
ENV DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git && rm -rf /var/lib/apt/lists/*
RUN python3 -m pip install --no-cache-dir numpy==1.23.5
RUN git clone https://github.com/dauparas/ProteinMPNN.git /opt/ProteinMPNN && git -C /opt/ProteinMPNN checkout --detach 8907e6671bfbfc92303b5f79c4b5e6ce47cdef57 && mkdir -p /usr/share/licenses/proteinmpnn && cp /opt/ProteinMPNN/LICENSE /usr/share/licenses/proteinmpnn/
ENV PYTHONPATH=/app:/opt/ProteinMPNN HOME=/home/appuser XDG_CACHE_HOME=/cache TORCH_HOME=/cache/torch
WORKDIR /app
COPY app/ /app
RUN useradd --create-home --uid 10001 --shell /bin/bash appuser && mkdir -p /input /output /workdir /cache && chown -R appuser:appuser /app /output /workdir /cache
USER appuser
RUN python3 /app/build_smoke.py
WORKDIR /workdir
RUN cd / && python3 -c "from pathlib import Path; import proteinmpnn_utils as helper; assert Path(helper.__file__).parent == Path('/app'); assert callable(helper.save_final_results); print('Root-context Discovery helper import passed')"
CMD ["/bin/bash"]
