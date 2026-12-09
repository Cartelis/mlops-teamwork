FROM python:3.12-slim-trixie@sha256:a6e34c598f2467ed0e9a8d349809fcd8b5c603269512df273a0bb1784edc11b1 AS base
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*

FROM base AS builder
COPY docker/requirements-inference.txt /tmp/requirements.txt
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --no-compile -r /tmp/requirements.txt \
    && /opt/venv/bin/pip uninstall -y pip

FROM base AS runtime
ARG GIT_COMMIT=uncommitted
ARG SOURCE_SHA256
LABEL org.opencontainers.image.revision=$GIT_COMMIT
LABEL org.opencontainers.image.source="https://github.com/mlops-team-pnd/mlops-teamwork"
LABEL lt.vu.propaganda.source-sha256=$SOURCE_SHA256
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY src/predict.py /app/src/predict.py
COPY src/serve.py /app/src/serve.py
COPY src/common.py /app/src/common.py
COPY src/limits.py /app/src/limits.py
COPY examples/propaganda.json /app/examples/propaganda.json
RUN /usr/local/bin/python -m pip uninstall -y pip \
    && rm -rf /usr/local/lib/python3.12/ensurepip \
    && useradd --uid 10001 --create-home appuser
USER 10001:10001
ENTRYPOINT ["uvicorn", "--host", "0.0.0.0", "--port", "8000", "serve:app", "--app-dir", "/app/src"]
