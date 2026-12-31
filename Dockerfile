# syntax=docker/dockerfile:1

# ---- Stage 1: build the Rust validator into a Python wheel --------------------
FROM python:3.12-slim-bookworm AS rust-build

ENV RUSTUP_HOME=/opt/rustup \
    CARGO_HOME=/opt/cargo \
    PATH=/opt/cargo/bin:$PATH

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl build-essential ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal \
    && pip install --no-cache-dir maturin

WORKDIR /src
COPY rust/validator/ rust/validator/
RUN maturin build --release -m rust/validator/Cargo.toml --out /wheels


# ---- Stage 2: the application image -------------------------------------------
FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    INVOICEGUARD_DATA_DIR=/data

# The OCR package needs two small system libraries. The app runs as a normal user, not root.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 invoiceguard \
    && mkdir /data \
    && chown invoiceguard /data

WORKDIR /app

COPY --from=rust-build /wheels/*.whl /tmp/wheels/
RUN pip install /tmp/wheels/*.whl && rm -rf /tmp/wheels

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY python/ python/

USER invoiceguard
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request, sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"

CMD ["python", "-m", "uvicorn", "python.invoiceguard.api:app", "--host", "0.0.0.0", "--port", "8000"]
