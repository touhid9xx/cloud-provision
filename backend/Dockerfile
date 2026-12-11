# Backend image — build context is the repo root:
#   docker build -f backend/Dockerfile -t cloud-provision/backend .
# The executor shells out to terraform, so the binary (pinned + checksum
# verified) is baked into the runtime image.

FROM python:3.12.13-slim-bookworm AS builder

WORKDIR /build
COPY backend ./backend
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --upgrade pip \
    && /opt/venv/bin/pip install --no-cache-dir ./backend

# Terraform 1.17.3 (same pin as the local install; verify against
# https://releases.hashicorp.com/terraform/1.17.3/terraform_1.17.3_SHA256SUMS)
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates unzip \
    && curl -fsSL -o /tmp/terraform.zip \
        https://releases.hashicorp.com/terraform/1.17.3/terraform_1.17.3_linux_amd64.zip \
    && echo "c020da3e2b9e6ab1484119034bfe4233aa2b1669fc10e2455edded020ccd0510  /tmp/terraform.zip" \
        | sha256sum -c - \
    && unzip -q /tmp/terraform.zip terraform -d /usr/local/bin \
    && rm /tmp/terraform.zip

FROM python:3.12.13-slim-bookworm AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /usr/local/bin/terraform /usr/local/bin/terraform
COPY backend ./backend
COPY infrastructure/terraform ./infrastructure/terraform

RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"

CMD ["python", "-m", "backend"]
