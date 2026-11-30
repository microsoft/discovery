# Build context: the complete agents/phy-thermal entry, not tools/thermal alone.
# This tag is not an immutable digest; record the actual base and image identity.
FROM docker.io/library/python:3.12-slim

LABEL org.opencontainers.image.title="phy-thermal solid heat-transfer worker"
LABEL org.opencontainers.image.description="Data-only scikit-fem 12 worker; deterministic evidence gates"
LABEL org.opencontainers.image.version="0.1.0"
# Aggregate application summary; dependency/base notices remain applicable.
LABEL org.opencontainers.image.licenses="MIT AND BSD-3-Clause"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOME=/tmp \
    TMPDIR=/tmp \
    MPLCONFIGDIR=/tmp/matplotlib \
    OPENBLAS_NUM_THREADS=1 \
    OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    NUMEXPR_NUM_THREADS=1

COPY LICENSE THIRD_PARTY_NOTICES.md /usr/share/licenses/phy-thermal/
COPY tools/thermal/pyproject.toml /opt/thermal-src/pyproject.toml
COPY tools/thermal/src /opt/thermal-src/src
COPY tools/thermal/entrypoint.sh /opt/thermal-entrypoint.sh

# Dependencies are obtained only during an operator-authorized build. Normal
# worker execution must be launched with --network none by the trusted executor.
# Install a wheel normally, never an editable package or a sibling source tree.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libstdc++6 \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --no-cache-dir --only-binary=:all: /opt/thermal-src \
    && python -m pip check \
    && python -c "import skfem, numpy, scipy, pydantic; assert skfem.__version__ == '12.0.2'" \
    && groupadd --gid 10001 thermal \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin thermal \
    && mkdir -p /input /output /workdir \
    && chown 10001:10001 /output /workdir \
    && chmod 0555 /opt/thermal-entrypoint.sh \
    && python -m pip freeze > /opt/thermal-src/sbom-python.txt \
    && dpkg-query -W -f='${Package} ${Version}\n' > /opt/thermal-src/sbom-dpkg.txt

USER 10001:10001
WORKDIR /output
ENTRYPOINT ["/bin/sh", "/opt/thermal-entrypoint.sh"]
CMD ["python", "-m", "discovery_thermal.worker", "/input", "/output"]