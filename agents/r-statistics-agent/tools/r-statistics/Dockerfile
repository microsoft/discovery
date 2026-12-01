FROM r-base:4.6.1@sha256:bf52c87f47ab45bd5f6b46b5a7cd8b381e240fd496e3b0523d0068a822de4eaf

COPY packages.csv install-packages.R /tmp/
RUN Rscript --vanilla /tmp/install-packages.R \
 && rm /tmp/packages.csv /tmp/install-packages.R

ENV HOME=/home/rworker \
    TMPDIR=/workdir \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1

RUN groupadd --gid 10001 rworker \
 && useradd --uid 10001 --gid rworker --create-home --shell /usr/sbin/nologin rworker \
 && mkdir -p /input /output /workdir \
 && chown rworker:rworker /input /output /workdir

WORKDIR /workdir
USER 10001:10001

CMD ["sleep", "infinity"]
