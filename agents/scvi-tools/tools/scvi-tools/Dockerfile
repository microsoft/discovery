# Recovered from exampleagentsacr.azurecr.io/scvi-tools:0.1.0 (built 2026-11-01). Base image inferred from the build history.
FROM pytorch/pytorch:2.6.0-cuda12.4-cudnn9-runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app MPLBACKEND=Agg OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 JAX_PLATFORMS=cpu
RUN printf '%s\n' 'torch==2.6.0' 'torchvision==0.21.0' 'torchaudio==2.6.0' > /tmp/constraints.txt
RUN python3 -m pip install --no-cache-dir -c /tmp/constraints.txt scvi-tools==1.3.3 numpy==2.2.6 scipy==1.15.3 pandas==2.2.3 anndata==0.11.4 lightning==2.5.2 torchmetrics==1.7.1 jax==0.6.2 jaxlib==0.6.2 flax==0.10.6 optax==0.2.5 numpyro==0.18.0 chex==0.1.89 orbax-checkpoint==0.11.13 numba==0.61.2
COPY app/ /app/
RUN python3 /app/build_smoke.py
RUN groupadd --gid 1000 appuser && useradd --uid 1000 --gid 1000 --create-home --shell /bin/bash appuser && mkdir -p /input /output /workdir /cache && chown -R 1000:1000 /app /input /output /workdir /cache
USER appuser
WORKDIR /workdir
CMD ["/bin/bash"]
