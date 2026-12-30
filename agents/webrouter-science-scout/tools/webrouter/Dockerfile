FROM mcr.microsoft.com/azurelinux/base/python:3.12

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

RUN tdnf -y update && \
    tdnf -y install ca-certificates shadow-utils && \
    update-ca-trust && \
    tdnf clean all

RUN pip3 install --no-cache-dir webrouter==0.17.0

RUN mkdir -p /app /input /output /home/appuser && \
    chmod 755 /app /input /output

COPY webrouter_tool.py /app/webrouter_tool.py

RUN groupadd -r appuser && useradd -r -g appuser -d /home/appuser appuser && \
    chown -R appuser:appuser /app /input /output /home/appuser

USER appuser
ENV HOME=/home/appuser
WORKDIR /app

CMD ["/bin/bash"]
