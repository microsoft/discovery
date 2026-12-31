# Recovered from exampleagentsacr.azurecr.io/ligandmpnn:0.1.0 (built 2026-11-01). Base image inferred from the build history.
FROM pytorch/pytorch:2.2.1-cuda12.1-cudnn8-runtime
ENV DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git wget build-essential python3-dev && rm -rf /var/lib/apt/lists/*
RUN python3 -m pip install --no-cache-dir numpy==1.23.5 scipy==1.12.0 biopython==1.79 ProDy==2.4.1 pyparsing==3.1.1 ml-collections==0.1.1 dm-tree==0.1.8
RUN git clone https://github.com/dauparas/LigandMPNN.git /opt/LigandMPNN && git -C /opt/LigandMPNN checkout --detach 26ec57ac976ade5379920dbd43c7f97a91cf82de && mkdir -p /opt/LigandMPNN/model_params /usr/share/licenses/ligandmpnn && wget --https-only https://files.ipd.uw.edu/pub/ligandmpnn/ligandmpnn_v_32_010_25.pt -O /opt/LigandMPNN/model_params/ligandmpnn_v_32_010_25.pt && echo "161cd264061fda9680cbb940255522ae42f2966c552d045d87913d9452a80970 /opt/LigandMPNN/model_params/ligandmpnn_v_32_010_25.pt" | sha256sum -c - && cp /opt/LigandMPNN/LICENSE /usr/share/licenses/ligandmpnn/
ENV PYTHONPATH=/app:/opt/LigandMPNN HOME=/home/appuser XDG_CACHE_HOME=/cache TORCH_HOME=/cache/torch
WORKDIR /app
COPY app/ /app
RUN useradd --create-home --uid 10001 --shell /bin/bash appuser && mkdir -p /input /output /workdir /cache && chown -R appuser:appuser /app /output /workdir /cache
USER appuser
RUN python3 /app/build_smoke.py
WORKDIR /workdir
RUN cd / && python3 -c "from pathlib import Path; import ligandmpnn_utils as helper; assert Path(helper.__file__).parent == Path('/app'); assert callable(helper.save_final_results); print('Root-context Discovery helper import passed')"
CMD ["/bin/bash"]
